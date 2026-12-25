"""
THE NHL PILOT'S ANSWERS FROM A COPY OF sports.db (lane inferred-layer, PR 3; ARCHITECT 2026-12-03, addendum 634 items
2(f) and 4; docs/specs/inferred-layer.md sections 7.1 to 7.3): who started, whom a claim's name is, what the two free
baselines said, and which games there were to ask about. It lives beside the availability record because a test
(tests/test_private_store.py) keeps src.db out of src/private, and is handed to src/private/score.py by the command.

- THE TRUTH (7.1), of a side of a played game: the one goalie whose is_starter is TRUE in nhl_goalie_appearances, else
  the side's single eventual_starter of the landing watch, else none. A reliever is never the truth.
- THE RESOLVER (7.1): the answer's initial and surname against the names of that club's goalies in that season's games
  that started before the claim, exactly equal once both are normalised. One goalie: his NHL player id. None, or two:
  no id, and the claim is counted by that cause. No fuzzy match, no initials rule and no guess.
- THE BASELINES (7.2), each as of the claim: the starter of the club's last game, and the landing page's projected
  starter as the last poll before the claim read it. The first has no value where the club's schedule holds a later
  game whose goalies are not stored: the game before that one was not its last. The watch polls from two hours before
  the start, so a morning claim has no second one.
- WHEN A CLAIM IS SETTLED. Its game's goalies are stored: at once. They are not: only when those of a game that started
  WAIT later are, because the daily sync has then long passed it by. Until then the claim waits (law 4).
- A GAME PLAYED AT ANOTHER TIME THAN THE CLAIM WAS MADE FOR gives that claim no truth: it named the starter of a game
  that was not played then. So does a game that never was. The nearness is match_dedupe.py's twelve hours.

Every id is the league's own. No goalie's name is in a message, a repr or anything this module returns.

The copy is opened by read_copy alone: mlb_pitchers_gate's fence (an existing file, never one under data/ and never the
app's own database) and its mode=ro + immutable=1 session (198 item 6(ii)).
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.availability import nhl_landing
from src.availability.inferred_nhl import ELEMENT, OFF, PROVIDER, _clubs, _provider_id, _stored_games
from src.db.schema import AvailabilityAssertion, AvailabilityObservation, Match, NHLGoalieAppearance, Sport
from src.ingestion.match_dedupe import WINDOW_H
from src.ingestion.nhl_goalies import season_label
from src.private import store

RULES = {"truth": 1, "resolver": 1, "baselines": 1}    # a report carries them; a rule that changes takes the next one

LAST_GAME = "the starter of the club's last game"
LISTING = "the landing page's projected starter"
BASELINES = (LAST_GAME, LISTING)

NEAR = timedelta(hours=WINDOW_H)
WAIT = timedelta(days=7)
PLAYOFFS = 3                                           # nhl_goalie_appearances.game_type
POLLED = ("complete", "partial", "empty")              # a poll that read the page: "empty", it named nobody

# Why a claim of a finished game is not scored (634 item 4(g): "no truth, not in the pool, ambiguous")
NOT_STORED = "no truth: no goalies are stored under the game's row"
MOVED = "no truth: the game was played at another time"
NO_STARTER = "no truth: no one starter is stored"
NO_CLUB = "no truth: the club's abbreviation is not stored"
NOT_IN_POOL = "not in the pool"
AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class Answer:
    """What is stored about one claim's side. Not settled: nothing else of it is to be read."""
    settled: bool
    cause: str | None = None                           # why it is not scored; None: it is
    goalie_id: int | None = None                       # the claim's own goalie
    truth_id: int | None = None
    baselines: dict = field(default_factory=dict)      # {name: goalie id, or None where it has no value}
    game: int | None = None                            # the league's own id of the game, however often it is listed


@dataclass(frozen=True)
class Offered:
    """One game there was to ask about: every ledger key it is or was stored under, and its start."""
    keys: tuple[str, ...]
    start: datetime                                    # aware


def normalised(name: str | None) -> str:
    """7.1: "Unicode NFKD, accents stripped, case-folded, every character that is not a letter turned into one space,
    and spaces collapsed"."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name or "") if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[\W\d_]", " ", plain).split())


def _naive(at: datetime) -> datetime:
    return at.astimezone(timezone.utc).replace(tzinfo=None)


def _ids(external_ids) -> set[str]:
    """Every api_hockey id a match row has or had: match_dedupe.merge keeps a retired one under "<source>_prev"."""
    before = external_ids.get(f"{PROVIDER}_prev") if isinstance(external_ids, dict) else None
    return ({_provider_id(external_ids)} - {None}) | {str(i) for i in before or ()}


def read_copy(path) -> tuple["Copy", dict]:
    """(what the score asks, {"path", "sha256"} of the file it was read from). Refused: a path the fence refuses, a
    copy with a -wal, -shm or -journal file beside it, one that lacks a table, and one that changed while it was
    read."""
    from src.walters import intl_shadow
    from src.walters import mlb_pitchers_gate as fence
    try:
        file = fence.check_db(path)
        beside = intl_shadow.copy_sidecars(file)
        if beside:
            raise store.Refused(f"the sports copy {file} has {beside[0]} beside it: it is not a fresh .backup copy")
        sha256 = intl_shadow.copy_sha256(file)
        with fence.readonly_session(file) as session:
            copy = Copy(session)
        if intl_shadow.copy_sidecars(file) or intl_shadow.copy_sha256(file) != sha256:
            raise store.Refused(f"the sports copy {file} changed while it was read")
    except fence.GateRefused as e:
        raise store.Refused(str(e).replace("--db", "--sports-copy")) from None
    except (OSError, SQLAlchemyError) as e:
        raise store.Refused(f"the sports copy {path} cannot be read ({type(e).__name__})") from None
    return copy, {"path": str(file), "sha256": sha256}


def _whole(text) -> int | None:
    """An id that is stored as text, or None where it is not one (7.1)."""
    return int(text) if isinstance(text, str) and re.fullmatch(r"[0-9]{1,18}", text) else None


def _one(ids) -> int | None:
    """The one id there is, else None."""
    ids = set(ids)
    return ids.pop() if len(ids) == 1 else None


def _one_game(a, b) -> bool:
    """Whether two stored match rows are one game listed twice: the same clubs, home and away, within twelve hours."""
    return ((a.home_team_id, a.away_team_id) == (b.home_team_id, b.away_team_id)
            and abs(a.utc_date - b.utc_date) <= NEAR)


class Copy:
    """A copy of sports.db as the score asks it. Everything is read once, when it is made, with SELECTs alone."""
    element = ELEMENT
    rules = RULES
    baselines = BASELINES

    def __init__(self, session):
        self._games = _stored_games(session)
        self._matches = defaultdict(list)              # {(api_hockey id, season): [match rows]}
        self._schedule = defaultdict(list)             # {club's row id: [match rows], those called off left out}
        for m in session.execute(select(Match.id, Match.utc_date, Match.status, Match.home_team_id, Match.away_team_id,
                                        Match.external_ids).where(Match.sport == Sport.NHL)):
            for i in _ids(m.external_ids):
                self._matches[i, season_label(m.utc_date)].append(m)
            if m.status not in OFF:
                for club in {m.home_team_id, m.away_team_id} - {None}:
                    self._schedule[club].append(m)
        a = NHLGoalieAppearance
        self._of_match, self._of_club = defaultdict(list), defaultdict(list)
        self._latest, self._playoffs = None, {}
        for r in session.execute(
                select(a.nhl_game_id, a.match_id, a.game_start, a.game_type, a.side, a.team_abbrev, a.goalie_id,
                       a.goalie_name, a.is_starter).order_by(a.game_start, a.nhl_game_id)):
            season = season_label(r.game_start)
            self._of_match[r.match_id, r.side].append(r)
            self._of_club[r.team_abbrev, season].append(r)
            self._latest = r.game_start
            if r.game_type == PLAYOFFS:
                self._playoffs.setdefault(season, r.game_start)
        self._watched = self._read_watch(session)

    @staticmethod
    def _read_watch(session) -> dict:
        """{(the league's game id, assertion kind): [(poll's fetch time, its stored start, {side: [goalie ids]})]}, in
        the order the polls were made. A poll is found by the game id in its address: its match_id is null where the
        watch could not map the game, and is never moved when two match rows are merged."""
        o, s = AvailabilityObservation, AvailabilityAssertion
        found = defaultdict(list)
        polls = {}
        for r in session.execute(select(o.id, o.endpoint, o.poll_label, o.kickoff_at, o.fetched_at).where(
                o.source == nhl_landing.SOURCE, o.kickoff_at.is_not(None), o.poll_label.is_not(None),
                o.status.in_(POLLED)).order_by(o.fetched_at, o.id)):
            game = re.search(r"/gamecenter/([0-9]{1,10})/", r.endpoint)
            if game:
                kind = "eventual_starter" if r.poll_label == nhl_landing.EVENTUAL[0] else "projected_starter"
                polls[r.id] = (kind, defaultdict(list))
                found[int(game[1]), kind].append((r.fetched_at, r.kickoff_at, polls[r.id][1]))
        for r in session.execute(select(s.observation_id, s.kind, s.source_player_id, s.attrs).order_by(s.id)):
            kind, sides = polls.get(r.observation_id, (None, None))
            if r.kind == kind:
                sides[(r.attrs or {}).get("side")].append(_whole(r.source_player_id))
        return found

    def season_over(self, season: str) -> datetime | None:
        """When the season's first playoff game that is stored started, or None: the regular season is over then."""
        start = self._playoffs.get(season)
        return None if start is None else start.replace(tzinfo=timezone.utc)

    @staticmethod
    def key(provider_ids: dict) -> str | None:
        """The calls ledger's key of the game a claim names, or None."""
        game_id = _provider_id(provider_ids)
        return None if game_id is None else f"{PROVIDER}:{game_id}"

    def settle(self, provider_ids: dict, side: str, name: str | None, start: datetime, fetched_at: datetime) -> Answer:
        """What is stored about one claim: the game it names, its side, the initial and surname it answered, the start
        its call was handed and its fetch time (both aware)."""
        start, fetched = _naive(start), _naive(fetched_at)
        season = season_label(start)
        found = self._matches.get((_provider_id(provider_ids), season), ())        # two: a merged id that came back
        match = found[0] if found and all(_one_game(found[0], m) for m in found) else None
        rows = [r for m in self._same(match) for r in self._of_match.get((m.id, side), ())]
        if not rows:
            waits = self._latest is None or self._latest < start + WAIT
            return Answer(settled=False) if waits else Answer(True, NOT_STORED)
        rows = [r for r in rows if abs(r.game_start - start) <= NEAR]
        if not rows:
            return Answer(True, MOVED)
        nhl_id = _one(r.nhl_game_id for r in rows)
        truth = _one(r.goalie_id for r in rows if r.is_starter)
        if truth is None:
            truth = _one(g for _at, sides in self._polls(nhl_id, "eventual_starter", start) for g in sides[side])
        if truth is None:
            return Answer(True, NO_STARTER, game=nhl_id)
        clubs = {r.team_abbrev for r in rows if r.team_abbrev}
        if len(clubs) != 1:
            return Answer(True, NO_CLUB, truth_id=truth, game=nhl_id)
        # the claimed game itself can have begun before the claim, where the stored start was no longer the league's
        before = [r for r in self._of_club[clubs.pop(), season] if r.game_start < fetched and r.nhl_game_id != nhl_id]
        wanted = normalised(name)
        named = {r.goalie_id for r in before if wanted and normalised(r.goalie_name) == wanted}
        if len(named) != 1:
            return Answer(True, AMBIGUOUS if named else NOT_IN_POOL, truth_id=truth, game=nhl_id)
        return Answer(True, game=nhl_id, goalie_id=named.pop(), truth_id=truth, baselines={
            LAST_GAME: self._last_starter(match, side, before, fetched),
            LISTING: self._listed(nhl_id, side, start, fetched)})

    def _same(self, match) -> list:
        """The claimed match's row, and any other stored row of its game: one listed again under a new id, whose goalies
        are linked to one of the two. (Where the two start within the hour the goalie sync links them to neither, and
        the claim has no truth.)"""
        if match is None:
            return []
        return [match, *(m for m in self._schedule.get(match.home_team_id, ())
                         if m.id != match.id and _one_game(match, m))]

    def _last_starter(self, match, side: str, before: list, fetched: datetime) -> int | None:
        """The starter of the club's last game before the claim, or None where a later one's goalies are not stored."""
        last, own = before[-1], {m.id for m in self._same(match)}
        club = match.home_team_id if side == "home" else match.away_team_id
        if any(last.game_start + NEAR < m.utc_date < fetched and m.id not in own for m in self._schedule.get(club, ())):
            return None
        return _one(r.goalie_id for r in before if r.nhl_game_id == last.nhl_game_id and r.is_starter)

    def _polls(self, nhl_id: int | None, kind: str, start: datetime) -> list:
        """[(fetch time, {side: goalie ids})] of the polls that were made for this start."""
        return [(at, sides) for at, kickoff, sides in self._watched.get((nhl_id, kind), ())
                if abs(kickoff - start) <= NEAR]

    def _listed(self, nhl_id: int | None, side: str, start: datetime, fetched: datetime) -> int | None:
        """The projected starter of the last poll that read the page before the claim's own fetch, or at it."""
        polls = [sides for at, sides in self._polls(nhl_id, "projected_starter", start) if at <= fetched]
        return _one(polls[-1][side]) if polls else None

    def offered(self, first: datetime, last: datetime) -> tuple[Offered, ...]:
        """The stored games that start from `first` to before `last`, those called off left out, in start order. Two
        stored rows of one game (one pair of clubs within twelve hours) are one game with both keys."""
        games = []
        for r in sorted(self._games, key=lambda r: r.utc_date):
            if r.status in OFF or not _naive(first) <= r.utc_date < _naive(last):
                continue
            key, clubs = {f"{PROVIDER}:{i}" for i in _ids(r.external_ids)}, _clubs(r)
            twin = next((g for g in games if None not in clubs and g[1] == clubs and r.utc_date - g[2] <= NEAR), None)
            if twin:
                twin[0].update(key)
            else:
                games.append((key, clubs, r.utc_date))
        return tuple(Offered(tuple(sorted(keys)), start.replace(tzinfo=timezone.utc)) for keys, _clubs_, start in games)
