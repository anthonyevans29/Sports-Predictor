"""
THE NHL PILOT'S INPUTS FROM sports.db, READ ONLY (lane inferred-layer, PR 2; ARCHITECT 2026-12-03, addendum 634 items
2(d) and 2(f); docs/specs/inferred-layer.md sections 1.3, 5 and 7.1): the stored games a read may be made for, and the
two clubs' goalie pool, by which the trim keeps a paragraph. It lives beside the availability record because a test
(tests/test_private_store.py) keeps src.db out of src/private.

- READ ONLY, ON THE CALLER'S SESSION. The caller opens src.db.database.readonly_scope() (mode=ro) and hands its
  session in. Every statement here is a SELECT, and nothing is committed. Stored, at the end, is that caller for the
  timed reader and the bench: it is what the commands hand to them.
- A GAME IS NAMED BY THE PROVIDER'S ID. Spec 1.3: "A row links to a game by provider ids: the league's own ids, and
  the stored match's `external_ids`. It never links by sports.db's own row ids, which are machine-local." So no row id
  leaves this module, and Game.key is the id the calls ledger keeps.
- ONE ID, ONE ROW. A provider can use a game id again in another season (#902), and the ledger's key carries no season.
  So an id that two stored NHL rows hold, of whatever season, names no game here: neither row is chosen.
- ONE GAME, ONE ROW. Two stored rows of one pair of clubs within twelve hours are one game (match_dedupe.py's duplicate
  pair, the swapped one included): no two clubs meet twice in twelve hours. Which row is the live one is not known here,
  so neither is read: two reads would pay twice and claim twice for one game.
- NEVER THE LANDING PROJECTION (634 item 2(f): "the landing projection kept out of the model's inputs"). The pool is
  read from nhl_goalie_appearances, which holds played games alone. Nothing here reads the availability tables.
- WHAT IS LEFT OUT IS COUNTED BY ITS CAUSE, and a goalie's name is in no message and no repr (375 item 1(ii)).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import aliased

from src.db.database import ReadOnlyRefused, readonly_scope
from src.db.schema import Competition, Match, MatchStatus, NHLGoalieAppearance, Sport, Team
from src.ingestion.match_dedupe import WINDOW_H
from src.ingestion.nhl_goalies import season_label
from src.ingestion.score_orientation import provider_mismatch, provider_reversed
from src.private import store
from src.private.register import utc_stamp

ELEMENT = "nhl_starting_goalie"                        # 634 item 4(a)
PROMPT_FILE = "prompts/nhl_goalie/v1.md"               # the timed reader's; a bench run names its own

PROVIDER = "api_hockey"                                # the key api_hockey.py's ids are stored under in external_ids
ET = ZoneInfo("America/New_York")
SEASON_SPAN = timedelta(days=366)                      # two starts of one season are nearer to each other than this

# Why a stored game is left out, besides its status
SIDES_UNCONFIRMED = "sides unconfirmed"
NO_GAME_ID = "no provider id on the game"
NO_CLUB_ID = "no provider id on a club"
SHARED_ID = "two stored rows with one id"
TWO_ROWS = "two stored rows for one game"
# The status of a row that holds no game at its stored start, so it is no second row of one that is played then
OFF = (MatchStatus.POSTPONED, MatchStatus.CANCELLED, MatchStatus.STALE_ORPHAN)
# Why a stored appearance is left out of a pool
NO_CLUB = "tied to no club"
NO_NAME = "no name"


@dataclass(frozen=True)
class Game:
    """One stored NHL game that is still to play."""
    key: str                                           # "api_hockey:<id>", the calls ledger's game key
    home: str                                          # the clubs' stored full names
    away: str
    home_provider_id: str                              # the clubs' api_hockey ids, as text
    away_provider_id: str
    start: datetime                                    # aware, UTC
    start_utc: str                                     # the same instant, "YYYY-MM-DDTHH:MM:SSZ"
    date_et: date                                      # its US Eastern date: an evening game's UTC date is the next day
    provider_ids: dict                                 # {"api_hockey": "<id>"}
    external_ids: dict                                 # the match's, as stored


@dataclass(frozen=True)
class LeftOut:
    """One stored NHL game that no read is made for, so that it can be told from another one later: the mark or the
    status it was left out for may have changed by then."""
    key: str | None                                    # None where the row holds no api_hockey id
    start_utc: str
    cause: str


@dataclass(frozen=True)
class Pool:
    """The goalies who have a stored game for either club this season."""
    names: tuple[str, ...] = field(repr=False)         # as stored, each once, sorted
    left_out: Counter                                  # rows by cause, NO_CLUB or NO_NAME; see pool()


def _naive_utc(at) -> datetime:
    """An instant as sports.db stores one. A time with no offset is Refused, never read as UTC (law 4)."""
    if not isinstance(at, datetime) or at.utcoffset() is None:
        raise store.Refused("a time that games are read by must carry its offset")
    return at.astimezone(timezone.utc).replace(tzinfo=None)


def _provider_id(external_ids) -> str | None:
    """The api_hockey id as text, or None. Anything stored but an object of ids (null, a text, a list) holds none."""
    v = external_ids.get(PROVIDER) if isinstance(external_ids, dict) else None
    return None if v is None else str(v).strip() or None


def _stored_games(session) -> list:
    """Every stored NHL match with its two clubs. The teams are outer-joined, so a match whose club has no row is still
    here to be counted."""
    home, away = aliased(Team), aliased(Team)
    return session.execute(
        select(Match.utc_date, Match.status, Match.external_ids, home.name.label("home"), away.name.label("away"),
               home.external_ids.label("home_ids"), away.external_ids.label("away_ids"))
        .select_from(Match).join(Competition, Match.competition_id == Competition.id)
        .outerjoin(home, Match.home_team_id == home.id).outerjoin(away, Match.away_team_id == away.id)
        .where(Match.sport == Sport.NHL, Competition.code == "NHL")).all()


def _clubs(row) -> set:
    return {_provider_id(row.home_ids), _provider_id(row.away_ids)}


def _why_not(row, stored: list) -> str | None:
    """Why no read is made for this one of the `stored` games, or None. The first cause that applies, so a game is
    counted once.

    SCHEDULED alone is still to play. A status code the adapter does not know is stored as SCHEDULED (law 4), so such a
    game stays in. The sides are unconfirmed where the provider's own listing of this id last named the reverse of the
    stored pair, or another pair (score_orientation's mark): a claim is made by side and linked by this id."""
    if row.status is not MatchStatus.SCHEDULED:
        return f"status {row.status.value}"
    if _provider_id(row.external_ids) is None:
        return NO_GAME_ID
    if provider_reversed(row.external_ids) or provider_mismatch(row.external_ids):
        return SIDES_UNCONFIRMED
    if None in _clubs(row):
        return NO_CLUB_ID
    others = [o for o in stored if o is not row]
    if any(_provider_id(o.external_ids) == _provider_id(row.external_ids) for o in others):
        return SHARED_ID
    if any(o.status not in OFF and abs(o.utc_date - row.utc_date) <= timedelta(hours=WINDOW_H)
           and _clubs(o) == _clubs(row) for o in others):
        return TWO_ROWS
    return None


def _key(row) -> str | None:
    game_id = _provider_id(row.external_ids)
    return None if game_id is None else f"{PROVIDER}:{game_id}"


def _start(row) -> str:
    return utc_stamp(row.utc_date.replace(tzinfo=timezone.utc), "the stored start")


def _game(row) -> Game:
    start = row.utc_date.replace(tzinfo=timezone.utc)
    return Game(key=_key(row), home=row.home, away=row.away,
                home_provider_id=_provider_id(row.home_ids), away_provider_id=_provider_id(row.away_ids),
                start=start, start_utc=_start(row), date_et=start.astimezone(ET).date(),
                provider_ids={PROVIDER: _provider_id(row.external_ids)}, external_ids=dict(row.external_ids))


def games_between(session, first: datetime, last: datetime) -> tuple[tuple[Game, ...], tuple[LeftOut, ...]]:
    """(the NHL games whose stored start is from `first` to `last`, both included; the stored games of that window that
    are left out), each in start order. The status decides whether a game is still to play, not the clock: a caller who
    wants no started game gives a `first` that has not passed."""
    first, last = _naive_utc(first), _naive_utc(last)
    stored = _stored_games(session)
    games, left_out = [], []
    for r in stored:
        if not first <= r.utc_date <= last:
            continue
        why = _why_not(r, stored)
        if why:
            left_out.append(LeftOut(_key(r), _start(r), why))
        else:
            games.append(_game(r))
    return (tuple(sorted(games, key=lambda g: (g.start, g.key))),
            tuple(sorted(left_out, key=lambda g: (g.start_utc, g.key or "", g.cause))))


def game_by_id(session, api_hockey_id) -> Game:
    """The one stored NHL game with this api_hockey id. Refused when no stored row holds the id, when two do, or for
    any cause games_between leaves a game out by. Whether its start has passed is the caller's to read."""
    wanted = str(api_hockey_id).strip()
    stored = _stored_games(session)
    rows = [r for r in stored if _provider_id(r.external_ids) == wanted]
    if not rows:
        raise store.Refused(f"no stored NHL game holds the {PROVIDER} id {wanted!r}")
    why = SHARED_ID if len(rows) > 1 else _why_not(rows[0], stored)
    if why:
        raise store.Refused(f"the game with the {PROVIDER} id {wanted!r} is not read: {why}")
    return _game(rows[0])


def pool(session, game: Game, before: datetime) -> Pool:
    """The goalies with a stored game for either of this game's clubs, this season, that started before `before`.

    A row's club is its side of the match it is linked to, so no NHL abbreviation is needed (none is stored for a game
    before it is played). The season is nhl_goalies.season_label of the two starts, never matches.season (spec 7.1).

    Left out and counted: a row with no name; and a row that is tied to no club, because it has no match_id, or its
    match, that side's club or the club's id is not stored. The second count is over every club's rows of the season,
    since whose row it is is what cannot be read. A club's pool is empty until its first game of a season is synced."""
    home, away = aliased(Team), aliased(Team)
    a = NHLGoalieAppearance
    clubs = {game.home_provider_id, game.away_provider_id}
    names, left_out = set(), Counter()
    rows = session.execute(
        select(a.game_start, a.side, a.goalie_name, home.external_ids.label("home"), away.external_ids.label("away"))
        .select_from(a).outerjoin(Match, a.match_id == Match.id)
        .outerjoin(home, Match.home_team_id == home.id).outerjoin(away, Match.away_team_id == away.id)
        .where(a.game_start < _naive_utc(before), a.game_start > _naive_utc(game.start) - SEASON_SPAN))
    for r in rows:
        if season_label(r.game_start) != season_label(game.start):
            continue
        club = _provider_id({"home": r.home, "away": r.away}.get(r.side))
        if club is None:
            left_out[NO_CLUB] += 1
        elif club not in clubs:
            continue
        elif not (r.goalie_name or "").strip():
            left_out[NO_NAME] += 1
        else:
            names.add(r.goalie_name)
    return Pool(tuple(sorted(names)), left_out)


class Stored:
    """The element's plug: what the reader and the bench ask of sports.db (375 item 2(j)). They live in src/private,
    which imports nothing of src.db, so the command hands them this. Each question opens a read-only session of its own
    and closes it, so none is held while pages are fetched and calls are made. Where the database cannot be opened
    read-only the question is store.Refused, as a run's other refusals are."""
    element = ELEMENT
    prompt_file = PROMPT_FILE

    @staticmethod
    def _ask(question, *args):
        try:
            with readonly_scope() as session:
                return question(session, *args)
        except ReadOnlyRefused as e:
            raise store.Refused(str(e).removeprefix("REFUSED: ")) from None

    def games_between(self, first: datetime, last: datetime) -> tuple[tuple[Game, ...], tuple[LeftOut, ...]]:
        return self._ask(games_between, first, last)

    def game_by_id(self, api_hockey_id) -> Game:
        return self._ask(game_by_id, api_hockey_id)

    def pool(self, game: Game, before: datetime) -> Pool:
        return self._ask(pool, game, before)
