"""
api-basketball adapter (ARCHITECT 2026-11-06 12:35 ET, addendum 271 item 3; lane basketball-market-only, #839) —
cloned from api_hockey's proven shape (itself cloned from the american-football adapter), with the receipt's
differences ruled in 271 item 3(a)-(g). The NBA (#848; addendum 272 item 5: "The wiring PR of 11-19 is NBA-only
[...]; NCAA men's follows it at 12-05 on the same adapter") and NCAA men's, NCAAMB (ARCHITECT 2026-11-12, addendum 352
item 2, the plan approved; the same adapter, nothing else in it changes).

  (a) source_name 'api_basketball', Sport.BASKETBALL, base v1.basketball.api-sports.io, the x-apisports-key header.
      THE KEY (271 item 2): "API_BASKETBALL_KEY first, API_FOOTBALL_KEY as the fallback — exactly the hockey adapter's
      pattern and exactly what the probe did". `key_name` says which NAME was read; the value is never printed.
  THE LEAGUE: the code -> provider league id map, each READ by exact name on #839's receipt: NBA, id 12 (2026-11-06
      17:14Z: "NBA: id 12 read by exact name 'NBA'"); NCAAMB, id 116 (17:18Z: "NCAA men's Division I: id 116 read by
      exact name 'NCAA'"). Every /leagues read re-checks that the served league with that id carries exactly the
      map's name; any other competition code is REFUSED (never served one league's games under another code, which
      api_hockey's ignored competition_code would do).
  (b) THE SEASON: "the provider serves NBA and NCAA seasons as STRINGS '2026-2027' [...] the hockey adapter's
      int(season) does NOT carry over. Our season string stays int-style "2026" [...]; the adapter picks the
      provider's season by reading /leagues for the league and taking the served season that STARTS with our year
      ('2026-2027' for "2026"); none served → refuse, never compute one." /leagues is read with NO parameter (the
      probe's call, 428 items: no filter vocabulary is read, law 1), once per adapter instance. A missing season is a
      refusal too (api_hockey's utc-year default computes one). The stored season is OURS ("2026"), never the
      provider's string.
  (c) THE STATUS MAP, by SHORT code (_STATUS): NS, FT, AOT (FINISHED; the overtime flag is status_raw 'AOT', the
      hockey AOT precedent), CANC (both long forms), POST. Every other code stays SCHEDULED with its code kept in
      status_raw (counted on the certification receipt); NO live code is mapped; an absent status stays SCHEDULED
      with status_raw None, and no score-presence inference is made (it is not in 3(c)).
  (d) THE DATE: the kickoff is the served top-level `timestamp` (UTC), else the served ISO date with its offset; a
      date with no offset is never given a zone (the listing is dropped and counted). A range (date_from ≠ date_to)
      is never sent upstream: the whole season's listing is read, and a RANGE line says so before the fetch.
  (g) THE SCORES: home/away_score = scores.<side>.total as served (a 0 stays 0: api_hockey's falsy-zero lesson).
      THE QUARTERS ARE NOT KEPT (ARCHITECT 2026-11-06, addendum 274 item 2(10): "the transient reading STANDS;
      nothing is kept, no file under exports/, no column"; 271 item 3(g) CORRECTED to "not persisted"):
      quarter_1..4 and over_time are read nowhere and written nowhere; the served item rides NormalizedMatch.raw
      for the sync's life only and is gone when it exits.
  THE NBA CUP (ARCHITECT 2026-12-04, addendum 649 item 2): our competition NBA reads TWO provider leagues, 12 as now
      and 422 ('NBA Cup', its knockout games; EXTRA_LEAGUES). 422 is re-checked by id and exact served name on every
      /leagues read, as 12's is (271); its season is picked by the same rule (pick_season), never computed. THE CUP
      READ NEVER COSTS THE NBA's (2(c)): league 12 is read and refused exactly as before; the Cup branch runs after it
      inside one fence that never raises, and on any failure prints one NOT READ line and returns league 12's list
      unchanged. A Cup game on the same UTC day with the same two team ids, either way round, as a league-12 game of
      the same ask is a TWIN: refused, counted and named (2(d)). A kept Cup game carries the served week label in
      extra_ids (2(e)); matchday is unchanged.
  METERING (3(f)): each call prints one line with the provider's x-ratelimit-requests-remaining as served.
  NO /odds: list_odds is NOT overridden (base: [] with no call); /odds for basketball was never probed.
"""
from __future__ import annotations

import logging
import os
import re
import time
from collections import Counter
from datetime import datetime, timezone
from typing import Any

import requests

from src.adapters.base import DataAdapter, report_dropped
from src.adapters.normalized import (
    NormalizedCompetition,
    NormalizedMatch,
    NormalizedMatchStats,
    NormalizedTeam,
)
from src.db.schema import MatchStatus, Sport

log = logging.getLogger(__name__)

DIRECT_BASE = "https://v1.basketball.api-sports.io"
KEY_NAMES = ("API_BASKETBALL_KEY", "API_FOOTBALL_KEY")      # 271 item 2: the product key, then the shared key
KEY_HEADER = "x-apisports-key"
REMAINING_HEADER = "x-ratelimit-requests-remaining"

#: Our competition code -> (the provider's league id, its served name). READ on #839's receipt by exact name
#: (2026-11-06 17:14Z, "NBA: id 12 read by exact name 'NBA'"), re-checked on every /leagues read.
#: NCAAMB (ARCHITECT 2026-11-05, addendum 261 item 1(c): "competition code NCAAMB (never "NCAA", which is football),
#: the same adapter"; 2026-11-12, addendum 352 item 2, the plan approved): league 116, READ on #839's receipt by exact
#: served name (2026-11-06 17:18Z, "NCAA men's Division I: id 116 read by exact name 'NCAA'"; 'NCAA Women' is league
#: 423 and not ours). The served name is 'NCAA'; our code is NCAAMB, so nothing keyed on the football code "NCAA"
#: reads it (every check on that code is an exact match).
LEAGUES: dict[str, tuple[int, str]] = {"NBA": (12, "NBA"), "NCAAMB": (116, "NCAA")}
#: THE NBA CUP (ARCHITECT 2026-12-04, addendum 649 item 2(a): "our competition NBA reads TWO provider leagues: 12 as
#: now, and 422. 422 is held in the map by its id and its exact served name, re-checked on every /leagues read, as
#: 12's is (271)"). Our code -> the further (provider league id, exact served name) pairs read under it, AFTER the code's
#: own LEAGUES league and never in its place: LEAGUES stays the one league a code IS (league_id, provider_season,
#: list_teams and list_competitions read it alone; 649 item 1(c): the Cup's 8 team ids are all in league 12's listing,
#: so no /teams read is made for 422). NCAAMB has no entry: its path is untouched (649 item 2(i)).
EXTRA_LEAGUES: dict[str, tuple[tuple[int, str], ...]] = {"NBA": ((422, "NBA Cup"),)}
#: The external_ids key a kept Cup row carries its served week label under, as served (null included): 649 item 2(e),
#: "A CUP GAME IS TOLD FROM A LEAGUE GAME ON ITS ROW: the served week label is kept as served". Set by the Cup branch
#: alone (NormalizedMatch.extra_ids); a league-12 row carries no such key.
WEEK_KEY = "api_basketball_week"
#: The competition rows list_competitions emits, by our code: (name, area), the area as /leagues serves it.
_COMPETITIONS = {"NBA": ("National Basketball Association", "USA"),
                 "NCAAMB": ("NCAA Men's Basketball (Division I)", "USA")}

#: THE STATUS MAP (271 item 3(c)), by the served SHORT code. Conservative: every other code stays SCHEDULED (law 4);
#: no live code is mapped until a live-day receipt names them.
_STATUS = {
    "NS": MatchStatus.SCHEDULED,       # Not Started
    "FT": MatchStatus.FINISHED,        # Game Finished
    "AOT": MatchStatus.FINISHED,       # After Over Time: the overtime flag is status_raw 'AOT' (the hockey precedent)
    "CANC": MatchStatus.CANCELLED,     # both long forms served ('Cancelled', 'Game Cancelled'); keyed on the short
    "POST": MatchStatus.POSTPONED,     # Game Postponed (the NCAA receipt's code)
}

OUR_SEASON = re.compile(r"^\d{4}$")


class Refused(RuntimeError):
    """A read the adapter will not make or cannot place (a competition it does not serve, a season it will not
    compute, a league whose served name does not match). The message starts REFUSED and names why."""


def map_status(short: str | None) -> MatchStatus:
    """The ruled map (271 item 3(c)): the served short code -> our status; anything else (absent included) SCHEDULED."""
    return _STATUS.get(short, MatchStatus.SCHEDULED) if short else MatchStatus.SCHEDULED


def served_short(item: dict) -> str | None:
    """The served status SHORT code verbatim, None when absent (read before any default: an absent status stays
    absent in status_raw)."""
    game = item.get("game") if isinstance(item.get("game"), dict) else item
    st = game.get("status")
    raw = st.get("short") if isinstance(st, dict) else (str(st) if st not in (None, "") else None)
    return None if raw in (None, "", "None") else str(raw)


def kickoff_utc(item: dict) -> datetime | None:
    """271 item 3(d): the served top-level `timestamp` (seconds, UTC) first; else the served ISO date carrying its
    offset, converted to UTC. Naive UTC out (the matches column's convention). None when neither is readable: a date
    with no offset is never given a zone by assumption."""
    game = item.get("game") if isinstance(item.get("game"), dict) else item
    ts = game.get("timestamp")
    d = game.get("date")
    if ts is None and isinstance(d, dict):            # tolerated: a nested date block (api_hockey's shape)
        ts = d.get("timestamp")
    if ts is not None and not isinstance(ts, bool):
        try:
            return datetime.fromtimestamp(int(ts), tz=timezone.utc).replace(tzinfo=None)
        except (TypeError, ValueError, OverflowError, OSError):
            pass
    raw = d.get("date") if isinstance(d, dict) else d
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def side_total(scores: Any, side: str):
    """scores.<side>.total as served (a bare value tolerated); no falsy default: a 0 stays 0."""
    x = scores.get(side) if isinstance(scores, dict) else None
    return x.get("total") if isinstance(x, dict) else x


def _twin_key(m: NormalizedMatch) -> tuple:
    """649 item 2(d)'s twin key: the UTC day (utc_date is naive UTC) and the two team ids, either way round."""
    return m.utc_date.date(), frozenset((m.home_team_source_id, m.away_team_source_id))


def league_parts(item: dict) -> tuple[dict, list]:
    """(league, seasons) of a /leagues item, flat or nested under "league" (the probe's league_parts); each season
    as served, read from a {"season": ...} item or a bare value."""
    lg = item.get("league") if isinstance(item.get("league"), dict) else item
    seasons = item.get("seasons") or lg.get("seasons") or []
    if not isinstance(seasons, list):
        seasons = []
    return lg, [s.get("season") if isinstance(s, dict) else s for s in seasons]


def pick_season(served: list, ours: str) -> Any:
    """271 item 3(b): the ONE served season that STARTS with our year ('2026-2027' for "2026"; a served 2026 too),
    the next character, if any, not a digit. As served (never re-typed). None served, or several: Refused, the served
    list in the message. Never computed."""
    hits = [s for s in served if s is not None and str(s).startswith(ours)
            and (len(str(s)) == len(ours) or not str(s)[len(ours)].isdigit())]
    if len(hits) == 1:
        return hits[0]
    listed = ", ".join(repr(s) for s in served) or "none"
    if not hits:
        raise Refused(f"REFUSED: no served season starts with {ours!r} (served: {listed}); the adapter never computes "
                      "one (addendum 271 item 3(b))")
    raise Refused(f"REFUSED: {len(hits)} served seasons start with {ours!r} ({', '.join(repr(s) for s in hits)}); "
                  "exactly one required (addendum 271 item 3(b))")


class APIBasketballAdapter(DataAdapter):
    source_name = "api_basketball"
    supported_sports = frozenset({Sport.BASKETBALL})

    #: Whether this instance's listings are written (sync-matches) or only read: the range note says which (the
    #: american-football adapter's #570 note).
    listing_writes = True

    def __init__(self) -> None:
        self.key_name: str | None = next((n for n in KEY_NAMES if (os.getenv(n) or "").strip()), None)
        key = (os.getenv(self.key_name) or "").strip() if self.key_name else ""
        self._headers = {KEY_HEADER: key}
        self._requests_remaining: int | None = None
        self._leagues: list | None = None
        self.calls = 0
        #: the last list_teams / list_matches read's dropped listings: reason -> [provider ids] (law 4: counted)
        self.last_dropped: dict[str, list] = {}
        #: the last list_matches read's further leagues (649 item 2): league id -> what was read, or why not
        self.last_extra: dict[int, dict] = {}

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------

    def _get(self, path: str, params: dict | None = None) -> dict:
        url = f"{DIRECT_BASE}/{path}"
        resp = requests.get(url, headers=self._headers, params=params or {}, timeout=30)
        self.calls += 1
        if resp.status_code == 429:
            # 3(f): the rate-limited answer is a provider request too: counted above, and metered on its own line
            rem429 = resp.headers.get(REMAINING_HEADER)
            print(f"api_basketball /{path} {params or {}} · HTTP 429 · rate limited, one retry in 5s · "
                  f"{REMAINING_HEADER} {rem429 if rem429 is not None else 'not served'}", flush=True)
            log.warning("api_basketball rate limited; sleeping 5s")
            time.sleep(5)
            resp = requests.get(url, headers=self._headers, params=params or {}, timeout=30)
            self.calls += 1
        resp.raise_for_status()
        rem = resp.headers.get(REMAINING_HEADER)
        if rem is not None:
            try:
                self._requests_remaining = int(rem)
            except ValueError:
                pass
        data = resp.json()
        items = data.get("response") if isinstance(data, dict) else None
        n = len(items) if isinstance(items, list) else "?"
        # 3(f): every API-Sports run prints the day's remaining requests, as served
        print(f"api_basketball /{path} {params or {}} · HTTP {resp.status_code} · {n} items · "
              f"{REMAINING_HEADER} {rem if rem is not None else 'not served'}", flush=True)
        errs = data.get("errors") if isinstance(data, dict) else None
        if errs and (errs if isinstance(errs, list) else list(errs.values())):
            raise RuntimeError(f"api_basketball {path}: {errs}")
        return data

    # ------------------------------------------------------------------
    # The league and the season (271 item 3(b))
    # ------------------------------------------------------------------

    @staticmethod
    def league_id(competition_code: str) -> int:
        hit = LEAGUES.get(str(competition_code or "").upper())
        if hit is None:
            raise Refused(f"REFUSED: competition {competition_code!r} is not served by api_basketball (the map holds "
                          f"{', '.join(LEAGUES)} only; NCAA men's basketball is NCAAMB, never NCAA)")
        return hit[0]

    def leagues(self) -> list:
        """/leagues, no parameter (the probe's call), read once per instance."""
        if self._leagues is None:
            items = self._get("leagues").get("response")
            self._leagues = items if isinstance(items, list) else []
        return self._leagues

    def _league_hits(self, lid: int) -> list:
        """Every /leagues item whose served id is `lid`, as (league, seasons) as served and in served order: the scan
        served_seasons always made, factored out unchanged so the NBA Cup's re-check (649 item 2(a)) reads the same."""
        hits = []
        for it in self.leagues():
            if isinstance(it, dict):
                lg, seasons = league_parts(it)
                if lg.get("id") == lid:
                    hits.append((lg, seasons))
        return hits

    def served_seasons(self, competition_code: str) -> list:
        """The seasons /leagues serves for the competition's league, as served and in served order. Refused unless
        exactly one served league carries the id and its served name is exactly the map's."""
        self.league_id(competition_code)                     # refuses a code the map does not hold
        lid, name = LEAGUES[str(competition_code).upper()]
        hits = self._league_hits(lid)
        if len(hits) != 1:
            raise Refused(f"REFUSED: /leagues serves {len(hits)} leagues with id {lid} (exactly one required)")
        lg, seasons = hits[0]
        if str(lg.get("name") or "") != name:
            raise Refused(f"REFUSED: /leagues names league {lid} {lg.get('name')!r}, not {name!r} (the id was read by "
                          "exact name on #839's receipt; a different name is not guessed through)")
        return seasons

    def provider_season(self, competition_code: str, season: str | None) -> Any:
        """Our int-style season ("2026") -> the provider's served season ('2026-2027'), by 271 item 3(b)."""
        self.league_id(competition_code)
        ours = str(season).strip() if season is not None else ""
        if not ours:
            raise Refused("REFUSED: a season is required (int-style, e.g. --season 2026); the adapter never computes "
                          "one (addendum 271 item 3(b))")
        if not OUR_SEASON.match(ours):
            raise Refused(f"REFUSED: season {season!r} is not int-style (our NBA season string is the start year, "
                          "e.g. \"2026\" for 2026-27; addendum 261 item 1(b))")
        return pick_season(self.served_seasons(competition_code), ours)

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------

    def list_competitions(self, sport: Sport) -> list[NormalizedCompetition]:
        if sport != Sport.BASKETBALL:
            return []
        # area: /leagues serves the country as 'USA' (#839's receipt), for the NBA and for NCAA men's
        return [NormalizedCompetition(
            sport=Sport.BASKETBALL, code=code, name=_COMPETITIONS[code][0], area=_COMPETITIONS[code][1],
            type="LEAGUE", source=self.source_name, source_id=str(LEAGUES[code][0]),
        ) for code in LEAGUES]

    def list_teams(self, competition_code: str,
                   season: str | None = None) -> list[NormalizedTeam]:
        served = self.provider_season(competition_code, season)
        data = self._get("teams", params={"league": self.league_id(competition_code), "season": served})
        out: list[NormalizedTeam] = []
        dropped: dict[str, list] = {}
        for item in data.get("response") or []:
            if not isinstance(item, dict):
                dropped.setdefault("not an object", []).append(None)
                continue
            t = item.get("team") if isinstance(item.get("team"), dict) else item
            tid, name = t.get("id"), t.get("name")
            if tid is None or not name:
                dropped.setdefault("no id or name", []).append(tid)
                continue
            country = t.get("country")
            out.append(NormalizedTeam(
                sport=Sport.BASKETBALL, name=name, source=self.source_name,
                source_id=str(tid), short_name=t.get("code"), tla=t.get("code"),
                # the served country's name (a Canadian franchise is not typed 'USA'), else unknown
                area=(country.get("name") if isinstance(country, dict) else None) or None,
            ))
        self._report_dropped("teams", dropped)
        return out

    # ------------------------------------------------------------------
    # Matches
    # ------------------------------------------------------------------

    def range_note(self, season: str | None, date_from: str | None, date_to: str | None) -> str | None:
        """The american-football adapter's #570 note: /games takes one `date`, so a range is never sent; the whole
        season's listing is read (and, under sync-matches, written). None when no range was asked."""
        if not (date_from or date_to) or date_from == date_to:
            return None
        what = "reading and writing" if self.listing_writes else "reading"
        return (f"RANGE {date_from or ''}..{date_to or ''} is not supported by this provider: {what} the whole "
                f"{season} listing")

    def list_matches(self, competition_code: str, season: str | None = None,
                     date_from: str | None = None,
                     date_to: str | None = None) -> list[NormalizedMatch]:
        self.last_extra = {}                 # first: a call that refuses or raises leaves no earlier call's Cup result
        served = self.provider_season(competition_code, season)
        code = str(competition_code).upper()
        ours = str(season).strip()
        note = self.range_note(ours, date_from, date_to)
        if note:
            print(note, flush=True)
        params: dict[str, Any] = {"league": self.league_id(code), "season": served}
        if date_from and date_from == date_to:
            params["date"] = date_from
        data = self._get("games", params=params)
        dropped: dict[str, list] = {}
        out = self._games(data.get("response") or [], code, ours, dropped)
        self._report_dropped("games", dropped)
        for lid, name in EXTRA_LEAGUES.get(code, ()):
            out = self._read_extra(lid, name, code, ours, date_from, date_to, out)
        return out

    def _games(self, items: list, code: str, ours: str, dropped: dict[str, list],
               week_key: str | None = None) -> list[NormalizedMatch]:
        """A /games listing's items -> normalized matches under OUR code and season (271 item 3(c)-(g)); a listing that
        cannot be placed lands in `dropped` (law 4). `week_key` is set by the NBA Cup branch alone (649 item 2(e)):
        league 12's rows carry no extra_ids, exactly as before."""
        out: list[NormalizedMatch] = []
        for g in items:
            if not isinstance(g, dict):
                dropped.setdefault("not an object", []).append(None)
                continue
            game = g.get("game") if isinstance(g.get("game"), dict) else g
            teams = g.get("teams") if isinstance(g.get("teams"), dict) else {}
            scores = g.get("scores") if isinstance(g.get("scores"), dict) else {}
            gid = game.get("id")
            home = teams.get("home") if isinstance(teams.get("home"), dict) else {}
            away = teams.get("away") if isinstance(teams.get("away"), dict) else {}
            if gid is None:
                dropped.setdefault("no id", []).append(None)
                continue
            if home.get("id") is None or away.get("id") is None:
                dropped.setdefault("no team id", []).append(gid)
                continue
            utc = kickoff_utc(g)
            if utc is None:
                dropped.setdefault("no readable kickoff", []).append(gid)
                continue
            short = served_short(g)
            week = game.get("week")
            stage = game.get("stage")
            out.append(NormalizedMatch(
                sport=Sport.BASKETBALL, competition_code=code,
                season=ours,                                   # OUR string ("2026"), never the provider's
                utc_date=utc,
                status=map_status(short),
                home_team_source_id=str(home["id"]),
                away_team_source_id=str(away["id"]),
                source=self.source_name, source_id=str(gid),
                # a served week stored as a matchday only when it is a whole number as served (never digit-mined)
                matchday=(week if isinstance(week, int) and not isinstance(week, bool)
                          else int(week) if isinstance(week, str) and week.isdigit() else None),
                stage=str(stage) if stage not in (None, "") else None,     # as served
                status_raw=short,                              # 'AOT' is the overtime flag (the hockey precedent)
                home_score=side_total(scores, "home"),
                away_score=side_total(scores, "away"),
                raw=g,                                         # transient: NOT KEPT (274 item 2(10)), read nowhere
                # 649 item 2(e): the Cup branch's rows alone carry the served week label, as served (null included)
                extra_ids={week_key: week} if week_key else None,
            ))
        return out

    def _cup_season(self, lid: int, name: str, ours: str) -> tuple[Any, tuple[str, str] | None]:
        """649 item 2(a)-(b): (the served season of league `lid` for our year, None), or (None, (which, detail)) when
        it cannot be read: /leagues serves no league `lid` ('absent'), several ('several leagues'), or one under a
        name other than exactly `name` ('renamed'); or the adapter's own rule (pick_season, unchanged) finds no
        season, or several, that starts with our year. Never computed; the served order is not relied on."""
        hits = self._league_hits(lid)
        if not hits:
            return None, ("absent", f"/leagues serves 0 leagues with id {lid}")
        if len(hits) > 1:
            return None, ("several leagues", f"/leagues serves {len(hits)} leagues with id {lid}")
        lg, seasons = hits[0]
        if str(lg.get("name") or "") != name:
            return None, ("renamed", repr(lg.get("name")))
        try:
            return pick_season(seasons, ours), None
        except Refused as e:
            which = (f"no season for {ours}" if "no served season starts" in str(e)
                     else f"several seasons for {ours}" if "served seasons start" in str(e) else "read failed")
            return None, (which, str(e))

    def _read_extra(self, lid: int, name: str, code: str, ours: str, date_from: str | None, date_to: str | None,
                    base: list[NormalizedMatch]) -> list[NormalizedMatch]:
        """THE NBA CUP READ (ARCHITECT 2026-12-04, addendum 649 item 2(c)-(e)): league `lid` read for the same ask as
        the code's own league, AFTER it. "THE CUP READ NEVER COSTS THE NBA's": the whole body is one fence that never
        raises; on any failure one NOT READ line says which and `base` (league 12's list) comes back unchanged.
        A Cup game with the same UTC day and the same two team ids, either way round, as a game of `base` is a TWIN:
        dropped, counted and named by every league-12 id of that key (an FT game and its CANC twin both, 272 item 3)
        (2(d)). A Cup game that is no twin but carries a provider id of `base` is REFUSED too, counted and named: the
        service finds a row by (provider id, season), so it would rewrite or mismatch-stamp league 12's row of that id,
        which 2(c) says is written as today (the ledger's Q2 asks the architect whether this stands). Kept rows are
        stamped with OUR code and season and carry the served week label under extra_ids[WEEK_KEY] (2(e)). A one-day
        ask sends the same date (2(f))."""
        lid12 = LEAGUES[code][0]
        stage = "read failed"
        try:
            served, why = self._cup_season(lid, name, ours)
            if why is not None:
                self._not_read(lid, name, lid12, *why)
                return base
            params: dict[str, Any] = {"league": lid, "season": served}       # as served, never re-typed
            if date_from and date_from == date_to:
                params["date"] = date_from
            stage = "listing failed"
            data = self._get("games", params=params)
            stage = "read failed"
            items = data.get("response") or []
            dropped: dict[str, list] = {}
            cup = self._games(items, code, ours, dropped, week_key=WEEK_KEY)
            # 2(d): the twin key (the UTC day, the two team ids either way round), against league 12's normalized
            # list of THIS ask; every league-12 id of a key is kept, in served order, so none is overwritten
            seen: dict[tuple, list[str]] = {}
            for m in base:
                seen.setdefault(_twin_key(m), []).append(m.source_id)
            ids12 = {m.source_id for m in base}
            kept: list[NormalizedMatch] = []
            twins: list[tuple[str, list[str]]] = []
            shared: list[str] = []
            for m in cup:
                twin = seen.get(_twin_key(m))
                if twin:
                    twins.append((m.source_id, list(twin)))
                elif m.source_id in ids12:      # no twin, but league 12's row of this id would take it: refused
                    shared.append(m.source_id)
                else:
                    kept.append(m)
            not_read = [str(i) for v in dropped.values() for i in v if i is not None]
            n_drop = sum(len(v) for v in dropped.values())
            print(f"api_basketball {name} (league {lid}, season {served}): {len(items)} listed · {len(kept)} added "
                  f"under {code} · twins of league {lid12} refused {len(twins)}"
                  + (": " + ", ".join(f"{c} (twin of {' and '.join(t)})" for c, t in twins) if twins else "")
                  + f" · ids shared with league {lid12} refused {len(shared)}"
                  + (": " + ", ".join(shared) if shared else "")
                  + f" · not read {n_drop}" + (": " + ", ".join(not_read) if not_read else ""), flush=True)
            self.last_extra[lid] = {"season": served, "listed": len(items), "added": [m.source_id for m in kept],
                                    "twins": twins, "shared": shared, "not_read": dropped}
            return base + kept
        except Exception as e:  # noqa: BLE001 -- 649 item 2(c): the Cup read never costs the NBA's
            try:
                self._not_read(lid, name, lid12, stage, f"{type(e).__name__}: {e}")
            except Exception:  # noqa: BLE001 -- even the line cannot cost league 12's read
                pass
            return base

    def _not_read(self, lid: int, name: str, lid12: int, which: str, detail: str) -> None:
        """649 item 2(c): "the adapter prints one line that says which, counts it, and the league-12 read goes on and
        is written as today"."""
        self.last_extra[lid] = {"not_read": which, "detail": detail}
        print(f"api_basketball {name} (league {lid}): NOT READ: {which} ({detail}) · Cup listings not read 1; "
              f"the league-{lid12} read goes on and is written as today", flush=True)

    def _report_dropped(self, what: str, dropped: dict[str, list]) -> None:
        """Law 4: a listing the adapter cannot place is counted on a printed line, never silent."""
        report_dropped(self, what, dropped)          # the shared line (base.dropped_line), byte for byte as before

    def get_match_stats(self, match_source_id: str) -> list[NormalizedMatchStats]:
        return []

    @property
    def requests_remaining(self) -> int | None:
        return self._requests_remaining


def status_counts(items: list) -> Counter:
    """short code (None for absent) -> count, over a /games response's items."""
    return Counter(served_short(g) for g in items if isinstance(g, dict))
