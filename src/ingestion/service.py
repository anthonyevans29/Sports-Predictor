"""
Ingestion service.

Pulls data from adapters and persists it via SQLAlchemy.
Handles upserts on (source, source_id) so re-running a sync doesn't duplicate.

Design:
  - Service takes ONE adapter at a time. Multi-source orchestration is the
    caller's job (CLI / scheduler).
  - Idempotent: matches/teams/competitions are matched by external_ids[source].
  - Returns counts (created, updated) for visibility.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.adapters.base import DataAdapter
from src.adapters.normalized import (
    NormalizedCompetition,
    NormalizedMatch,
    NormalizedMatchStats,
    NormalizedTeam,
)
from src.db.database import session_scope
from src.db.schema import (
    Competition,
    CompetitionTeam,
    Injury,
    Lineup,
    Match,
    MatchParticipant,
    MatchStats,
    MatchStatus,
    Sport,
    Team,
)
from src.timeutil import utc_now_naive

log = logging.getLogger(__name__)


# RE-KEY FALLBACK (ARCHITECT 2026-10-03, priority): an NCAA resync created
# 1006 rows — the provider listed known fixtures under NEW game ids, the
# source-id lookup missed, and each became a duplicate (a stale scheduled
# row beside a fresh finished one). For these sources a miss falls back to the
# NATURAL KEY: same competition, same home AND away team, kickoff within
# REKEY_WINDOW, and the stored row's own id ABSENT from this listing (it was
# re-keyed, not a second game). Exactly one candidate -> UPDATE it and record
# the new id (the old one kept under "<source>_prev"); more than one, or the
# pair only matches home/away SWAPPED -> refused (skipped, receipted), never
# created. Scoped to the american-football family, where the same pair twice
# within hours does not happen; MLB doubleheaders / series keep source-id
# matching only (a ruling would widen it).
#
# SECOND RE-KEY (ARCHITECT 2026-10-05): the provider re-keyed Abilene Christian@
# West Florida a SECOND time (24146 -> 24111) after Saturday's dedupe and the
# resync created a twin again. Ruled: "match by natural key (home, away, kickoff
# ±12h) when the incoming id is unknown, before creating a row." So an unknown id
# is CREATED only when no live stored row holds its natural key. One free
# candidate is re-keyed (as before); a candidate that cannot be re-keyed — its
# own id still in this listing (the provider serving both ids), already
# re-keyed by another listing this run, or several candidates — is REFUSED
# (skipped, receipted), never created. An incoming id found in a row's
# "<source>_prev" history goes back to that row. Retired rows (cancelled,
# stale_orphan) are never candidates.
#
# PLACEHOLDER RE-KEY (ARCHITECT 2026-10-09, addendum 30 item 3, amending the second re-key ruling): "For
# NCAA, a stored SCHEDULED row at the provider's TBD kickoff holds its natural key for its whole game day. An
# unknown incoming id for the same home and away team, at a real kickoff within 24 hours of that placeholder,
# re-keys that row. Every refusal of the 12-hour rule applies as it stands: the stored id still in the
# listing, a row already claimed in the run, more than one candidate, the pair swapped. A row at a real
# kickoff keeps the 12-hour window." AMENDED (addendum 33 item 1): "The placeholder window is consulted only
# where the 12-hour rule would create a row: no candidate within 12 hours, same pair or swapped. It never takes
# a match away from the 12-hour rule. There the same refusals apply among placeholder rows: the stored id still
# in the listing, a row already claimed in the run, more than one placeholder candidate, the pair swapped."
# What a placeholder is and what resolves one is the ONE shared
# definition (src/ingestion/placeholder.py, also the receipt script's). NFL is untouched: no receipt for how
# the provider marks an unannounced NFL time.
REKEY_SOURCES = frozenset({"api_american_football"})
# The sources whose upsert looks a provider id up across the sport's rows, not the competition's (#569 RULED,
# ARCHITECT 2026-10-21, addendum 153 item 2: "The statsapi upsert looks a gamePk up across the sport's rows, not the
# competition's"): a gamePk is one game whatever competition row holds it, so a sync never creates a second row for it.
SPORT_WIDE_SOURCES = frozenset({"mlb_stats_api"})
# The external_ids key a tennis row keeps Kalshi's settlement under, verbatim as served (ARCHITECT 2026-11-06, addendum
# 269 item 3(b): "the fraction kept as the settlement value"; NormalizedMatch.settlement, kalshi_tennis only).
SETTLEMENT_KEY = "kalshi_settlement"
# The external_ids key a tennis row keeps its kickoff's source under (ARCHITECT 2026-11-08, addendum 288 item 1;
# NormalizedMatch.kickoff_source, kalshi_tennis only): one of kalshi_tennis.KICKOFF_SOURCES, rewritten on every sync.
KICKOFF_KEY = "kalshi_kickoff"
# The external_ids key an NBA Cup row (api_basketball, provider league 422) keeps its served week label under, as served,
# null included (ARCHITECT 2026-12-04, addendum 649 item 2(e): "A CUP GAME IS TOLD FROM A LEAGUE GAME ON ITS ROW: the
# served week label is kept as served"; NormalizedMatch.extra_ids, api_basketball's Cup branch only; the adapter's own
# api_basketball.WEEK_KEY is the same string). The key's presence marks a Cup row; nothing keys on its value yet.
WEEK_KEY = "api_basketball_week"
# THE RETRACTION FIX (ARCHITECT 2026-11-07, addendum 287 item 2(1); 2026-11-08, addendum 288 item 5(b), verbatim: "an
# incoming unsettled or changed result clears full_time_result and returns the row to its served state", law 4). For
# these sources ONLY, the update path writes the row as served: full_time_result takes the incoming value (None
# included), status_raw the incoming status words (a blank word included), and the stored settlement receipt
# (SETTLEMENT_KEY) is replaced by the incoming one, or removed when none is served. Every other source keeps "never
# blank a stored value with an absent one" unchanged.
SERVED_STATE_SOURCES = frozenset({"kalshi_tennis"})


def _db_lock():
    """The chains' DB lock around a sync's writes (#569 RULED, ARCHITECT 2026-10-21, addendum 153 item 2: "a run
    holds the DB lock the host's chains hold"), at the service, the boundary every sync entry shares: the cli's
    sync-teams / sync-matches and the admin UI's job threads (Codex P1 on #650). sp_common.sync_lock: a no-op when the
    caller already holds it (the cli command, or a chain step whose run holds it). The provider fetch runs before it;
    the prefetch and every write run under it, so two syncs never prefetch before each other's commit."""
    import sys
    from pathlib import Path
    hosting = str(Path(__file__).resolve().parents[2] / "deploy" / "hosting")
    if hosting not in sys.path:
        sys.path.insert(0, hosting)
    import sp_common
    return sp_common.sync_lock(on_wait=lambda p: log.warning("sync: waiting for the DB lock %s (a chain or "
                                                             "closing run holds it)", p))
REKEY_WINDOW_H = 12
PLACEHOLDER_REKEY_COMPETITIONS = frozenset({"NCAA"})
# sync_teams' own lookup not made for a listing (addendum 542 item 1(a)): _upsert_team looks the team up itself.
_NOT_LOOKED_UP = object()


@dataclass
class SyncResult:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    rekeyed: int = 0
    rekey_refused: int = 0
    # STRICT MODE (ARCHITECT 2026-10-09, addendum 22, 380.1): the reads a sync needed and could not make, one line
    # each. Recorded always, read only by a command's --strict; never printed by __str__ (default output unchanged).
    failed_reads: list = field(default_factory=list)
    # AN EMPTY INJURY LIST IS UNREAD (ARCHITECT 2026-10-11, addendum 40 item 4): "The sync names every team whose
    # answer was empty, in its console and in the run's receipt, and --strict does not fail on it: the provider
    # answered." The team names, one per team whose injury read answered no entry. Never a failed read.
    empty_answers: list = field(default_factory=list)
    # THE POSITION LOOKUP (ARCHITECT 2026-10-12, addendum 44 item 4): summed over the teams read. {asked,
    # answered_position, answered_none, from_kept, kept, failed: [..]}; empty when no listed player
    # lacked a roster position. A failed lookup is also a failed read (--strict); an answer with no position is not.
    position_lookups: dict = field(default_factory=dict)
    # THE PROVIDER'S ANSWER WHEN BOOKS ARE 0 (ARCHITECT 2026-10-16, addendum 97 item 2(a), #550/#514): every game
    # sync_odds_mlb left with no complete book (the per-game fallback's games, and a bulk-matched game stored with
    # none), with the provider's answer for it. {match_id, game, game_id, answer}; answer in NO_BOOK_ODDS_WHY.
    # no_book_odds_run: the run's own answer when the fallback never ran (NO_BOOK_ODDS_RUN_WHY), else None. Never
    # printed by __str__ (the CLI prints its own line).
    no_book_odds: list = field(default_factory=list)
    no_book_odds_run: str | None = None
    # NEVER SILENT AGAIN (ARCHITECT 2026-11-01, addendum 204 item 3(c); #728, #765): the provider id of every listing
    # sync_matches skipped because its home or away club is not in the DB, in listing order. The sync-matches command
    # prints them on their own line (skipped_listings_line), which a chain's step receipt and summary line carry. Not
    # printed by __str__ (default output unchanged); `skipped` still counts them, with any other skip.
    skipped_ids: list = field(default_factory=list)
    # A HISTORICAL-SEASON LISTING NEVER RENAMES (ARCHITECT 2026-11-01, addendum 204 item 2, #764): one entry per
    # existing team whose rename an older season's listing withheld, (team id, the name kept, the name listed).
    # Never silent: sync_teams' log line, the sync-teams command (on its own line, unwrapped) and the admin job each
    # carry "names kept: N (a historical-season listing)". Not printed by __str__ (the CLI prints its own line, once).
    names_kept: list = field(default_factory=list)
    # SCORES BY TEAM (ARCHITECT 2026-11-08, addendum 292 item 3(c), #876): "two new counts on the sync result and its
    # printed receipt, each with the match ids LISTED: `orientation_reversed` and `teams_mismatch_refused`". The stored
    # match id of every row a listing updated with its pair REVERSED (the scores written by team, the orientation kept,
    # item 3(d)), and of every row whose update was REFUSED because the listing's pair is neither the stored pair nor
    # its reverse (the row untouched; also counted in `skipped`). Not printed by __str__ (default output unchanged):
    # the sync-matches command prints scores_by_team_line on its own line.
    orientation_reversed: list = field(default_factory=list)
    teams_mismatch_refused: list = field(default_factory=list)
    # THE PRICE BELONGS TO THE TEAM (ARCHITECT 2026-11-08, addendum 295 item 5(b), #885): the stored match id of every
    # row sync_odds priced with its HOME and AWAY selections swapped into the stored orientation (the row carries
    # external_ids["provider_orientation"] = "reversed"). Not printed by __str__: the sync-odds command prints
    # odds_by_team_line on its own line.
    orientation_swapped: list = field(default_factory=list)
    # ADDENDUM 297 C(ii) (ARCHITECT 2026-11-08 13:05 ET): the stored match id of every row sync_odds REFUSED to price
    # because its external_ids["provider_orientation"] reads "mismatch" (the provider's last listing of its id named
    # neither its pair nor the reverse): no fetch, no odds row or snapshot written, its stored prices as they were. Not
    # printed by __str__: the sync-odds command prints odds_mismatch_line on its own line.
    orientation_mismatch_unpriced: list = field(default_factory=list)
    # THE PROVIDER ID IS THE SEASON'S (ARCHITECT 2026-11-09, addendum 310 item 3(b), #902), verbatim: "a stored row of
    # ANOTHER season carrying the listed id is counted and listed on the receipt as `provider_id_collision N: <stored
    # id (season) ← listing id>` — the listing creates its own row (the id is the provider's, the season is the
    # listing's) and the older row is never touched (law 4)". Addendum 312 item 2: the line counts CREATIONS, one
    # entry per NEW row created because the listed id was held only by rows of other seasons: (((stored id, its
    # season), ...), the listing's id), in listing order. Not printed by __str__: the sync-matches command prints
    # provider_id_collision_line on its own line when N > 0.
    provider_id_collision: list = field(default_factory=list)
    # The listing ids refused because the season cannot be compared (the listing names none, or the stored row
    # carrying the id has none; law 4): nothing written, counted in `skipped`. Also (addendum 313 item 1(4)) a listing
    # whose own-season row was updated while a stored row of no season year carries its id too: counted, not skipped
    # (that row never matched, never touched). Printed by sync-matches only when N > 0.
    provider_id_season_unknown: list = field(default_factory=list)
    # THE PLACEHOLDER FILL (ARCHITECT 2026-11-24, addendum 500 Q1, verbatim: "The fill is never silent: its own receipt
    # line with the match ids."): the stored match id of every row whose placeholder side(s) the upsert filled with the
    # listed team(s), in listing order. Not printed by __str__: sync-matches prints placeholder_filled_line on its own
    # line when N > 0.
    placeholder_filled: list = field(default_factory=list)
    # THE NFL-TEAM REFUSAL (ARCHITECT 2026-11-24, addendum 500 Q9), verbatim: "in the college competition, a listing
    # either of whose teams holds a membership of the NFL competition is refused at create and at update, counted with
    # its id, never stored." The listing's provider id of every such listing, in listing order: nothing of the listing
    # is written (no score, status, kickoff, team, cache entry or re-key claim), also counted in `skipped` once. Not
    # printed by __str__: the sync-matches command prints nfl_team_refused_line on its own line when N > 0. Addendum 527
    # item 1 (1 and 10), verbatim: "WRITE THE KEY, FOR mismatch ONLY": a stored row of the listing's season carrying its
    # id whose pair the listing names neither way takes 297 C(ii)'s mismatch key and is listed on
    # teams_mismatch_refused (_nfl_refused_row); the same pair or its reverse leaves the key as it is.
    nfl_team_refused: list = field(default_factory=list)
    # Addendum 527 item 1 (3), verbatim: "YES, add it: the listing's id, and the stored match id beside it where a row
    # carries it." Beside each entry of nfl_team_refused (same index, same length): the stored match id of the row of
    # the listing's season carrying its id (_same_season_row), or None where no such row exists. Read by
    # nfl_team_refused_line, which prints " (match <id>)" beside the listing id.
    nfl_team_refused_match: list = field(default_factory=list)
    # The stored match id of the row of the listing's season carrying a refused listing's id (the upsert's own lookup,
    # _same_season_row), whatever its pair (#1123 review, Codex P2): read by sync-matches --match-ids STRICT only, so
    # such a named row is reported as refused, never as absent from the provider's answer. A row the re-keys would have
    # claimed (by its id history or its natural key) is not looked up and not named here. Not a count; not printed.
    nfl_team_refused_rows: list = field(default_factory=list)
    # THE NFL MEMBER AT THE TEAM LISTING (ARCHITECT 2026-11-25, addendum 542 item 1(a)), verbatim: "in the college
    # competition, sync-teams does not link a team that holds a membership of the NFL competition. The listing is
    # refused, counted on its own receipt line with the provider's team id, and no membership is stored. The team's own
    # row is not touched: it is the NFL's club and stays so." The listing's provider team id of every such listing, in
    # listing order: no membership added, no team created, nothing of the team's row written; also counted in
    # `skipped` once. Item 1(b): a membership already stored is never taken away by sync-teams. Not printed by
    # __str__: the sync-teams command prints nfl_member_team_refused_line on its own line when N > 0.
    nfl_member_team_refused: list = field(default_factory=list)
    # COUNT FIRST (ARCHITECT 2026-11-24, addendum 497 Q7; addendum 502 Q7, verbatim: "sync-odds' uncounted drops and
    # sync-odds-football's skips get a printed count first, with 497's step (0); no exit changes with it."): reason ->
    # [ids] for every game an odds sync did not read. sync_odds: stored match ids ("no provider id"; with match_ids,
    # each named id that is no candidate: "not stored", "other competition", "other season", "not scheduled",
    # "kickoff passed"). sync_odds_mlb: the client's whole-game drops, by provider game id ("no game id", "unreadable
    # date", "no team name"), and "started", by stored match id. Not printed by __str__: the sync-odds command prints
    # odds_not_read_line on its own line, before its summary.
    odds_not_read: dict = field(default_factory=dict)

    def __str__(self) -> str:
        out = f"created={self.created} updated={self.updated} skipped={self.skipped}"
        if self.rekeyed or self.rekey_refused:
            out += f" rekeyed={self.rekeyed} rekey_refused={self.rekey_refused}"
        return out


def skipped_listings_line(ids) -> str:
    """The ruled line (ARCHITECT 2026-11-01, addendum 204 item 3(c)), verbatim: "skipped N listing(s) of clubs not in
    the DB: <ids>", the ids comma-separated in listing order. sp_run reads it back (SKIPPED_LISTINGS_LINE)."""
    ids = [str(i) for i in ids]
    return f"skipped {len(ids)} listing(s) of clubs not in the DB: {', '.join(ids)}"


def scores_by_team_line(result) -> str:
    """Addendum 292 item 3(c): the two counts, each with its match ids listed, on one plain line, always printed:
    "orientation_reversed N: <ids> · teams_mismatch_refused M: <ids>" (a count of 0 prints no ids)."""
    return scores_by_team_text(result.orientation_reversed, result.teams_mismatch_refused)


def scores_by_team_text(reversed_ids, refused_ids) -> str:
    """scores_by_team_line's text from the two id lists (the MLB api-sports fallback's receipt prints it too, addendum
    295 item 2). sp_run.SCORES_BY_TEAM_LINE reads it back (addendum 295 item 4)."""
    def part(name, ids):
        return f"{name} {len(ids)}" + (f": {', '.join(str(i) for i in ids)}" if ids else "")
    return f"{part('orientation_reversed', reversed_ids)} · {part('teams_mismatch_refused', refused_ids)}"


def odds_by_team_line(ids) -> str:
    """Addendum 295 item 5(b): "counted on the receipt with the match ids". One plain line, always printed by the odds
    commands: "orientation_swapped N: <ids>" (a count of 0 prints no ids)."""
    ids = [str(i) for i in ids]
    return f"orientation_swapped {len(ids)}" + (f": {', '.join(ids)}" if ids else "")


def odds_mismatch_line(ids) -> str:
    """Addendum 297 C(ii), verbatim: "counted `orientation_mismatch_unpriced N: <ids>` on the receipt". One plain line,
    always printed by the odds commands right after odds_by_team_line: "orientation_mismatch_unpriced N: <ids>" (a
    count of 0 prints no ids). sp_run.ODDS_MISMATCH_LINE reads it back (C(iii))."""
    ids = [str(i) for i in ids]
    return f"orientation_mismatch_unpriced {len(ids)}" + (f": {', '.join(ids)}" if ids else "")


def _reasons_line(name: str, reasons: dict) -> str:
    """"<name> N" when nothing is in `reasons`, else "<name> N (reason n: ids · reason n: ids)"; an id of None is
    counted, not listed."""
    reasons = {k: list(v) for k, v in (reasons or {}).items() if v}
    n = sum(len(v) for v in reasons.values())
    if not n:
        return f"{name} 0"
    def part(why, ids):
        shown = [str(i) for i in ids if i is not None]
        return f"{why} {len(ids)}" + (f": {', '.join(shown)}" if shown else "")
    return f"{name} {n} (" + " · ".join(part(k, v) for k, v in reasons.items()) + ")"


def odds_not_read_line(d) -> str:
    """Addendum 497 Q7 / 502 Q7: the games an odds sync did not read, by cause, on one plain line, always printed by
    sync-odds (zero included) before its summary: "odds_not_read N" or "odds_not_read N (reason n: ids · ...)"."""
    return _reasons_line("odds_not_read", d)


def football_not_priced_line(d) -> str:
    """Addendum 502 Q7: sync-odds-football's skips, by cause, on one plain line, always printed (zero included) before
    its summary: "football_not_priced N" or "football_not_priced N (reason n: ids · ...)"."""
    return _reasons_line("football_not_priced", d)


def names_kept_line(n: int) -> str:
    """The ruled line (addendum 204 item 2), verbatim."""
    return f"names kept: {n} (a historical-season listing)"


_SEASON_YEAR = re.compile(r"(\d{4})(?!\d)")


def season_year(season) -> int | None:
    """The leading four-digit year of a stored season string (ARCHITECT 2026-11-01, addendum 204 item 2):
    "2026/27" and "2026" both read 2026 ("2026-27" too); a string with no leading year ("abc", "", None, "26/27",
    "20261") reads unknown (None)."""
    if season is None:
        return None
    m = _SEASON_YEAR.match(str(season).strip())
    return int(m.group(1)) if m else None


# THE PROVIDER ID IS THE SEASON'S (ARCHITECT 2026-11-09, addendum 310 item 3(a)-(c), #902): "for api_american_football
# — and for every source that is not SPORT_WIDE — the upsert's lookup is scoped to the competition AND the season of
# the listing (`Match.season == <the sync's season>`), so a provider id reused across seasons never finds last season's
# row". THE KEY IS THE SEASON YEAR (ARCHITECT 2026-11-09, addendum 312 item 1), verbatim: "the lookup's season key is
# `season_year(season)` (service.py:226, addendum 204 item 2), on BOTH sides — the stored row's season and the listed
# game's — so "2026/27", "2026-27" and "2026" read one season and two seasons never share a start year within a
# competition; the cache key is (provider id, season_year), the re-key index (season_year, home, away), `_prev` ids
# (old id, season_year). A row or a listing whose season_year is None is refused and counted
# (`provider_id_season_unknown`), never matched, never created. No canonical-spelling table, no `--season` dependence."
# The prefetch cache keys a lookup (source id, season_year) for these sources; a SPORT_WIDE_SOURCES id keeps its plain
# source-id key (#569).


def _extra_ids_for_create(extra: dict | None, source: str) -> dict:
    """The further external_ids keys a NEW row takes from NormalizedMatch.extra_ids (ARCHITECT 2026-12-04, addendum
    649 item 2(e)), every value as served, null included (WEEK_KEY present with null still marks an NBA Cup row).
    None (every adapter but api_basketball's Cup branch) gives {}: nothing is added and the row is written exactly as
    before. The row's own provider key (`source`) is never taken from here."""
    return {k: v for k, v in (extra or {}).items() if k != source}


def _merge_extra_ids(ext: dict, extra: dict, source: str) -> None:
    """Write NormalizedMatch.extra_ids into a stored row's external_ids on update (addendum 649 item 2(e)), in place.
    THE NEVER-BLANK RULE (the update path's own, as status_raw, matchday and stage keep a stored value an absent one
    would blank): an incoming null never replaces a stored non-null value; an incoming null for an absent key is
    written (the key's presence is the mark). The row's own provider key (`source`) is never written from here."""
    for k, v in extra.items():
        if k == source or (v is None and ext.get(k) is not None):
            continue
        ext[k] = v


def _cache_key(source: str, sid, season):
    """The prefetch cache's key for a provider id: (str id, season_year) for every source that is not SPORT_WIDE
    (addendum 310 item 3(a), addendum 312 item 1); the plain id for a SPORT_WIDE_SOURCES source (unchanged, #569)."""
    return sid if source in SPORT_WIDE_SOURCES else (str(sid), season_year(season))


def cache_put(cache: dict, source: str, sid, m: Match) -> None:
    """Record row `m` under provider id `sid` in a sync's prefetch cache: its (id, season_year) key, and, for a source
    that is not SPORT_WIDE, the id's rows of every season under "__by_sid__" (read to name a collision, item 3(b), and
    to refuse an id an unknown-season row carries, law 4)."""
    cache[_cache_key(source, sid, m.season)] = m
    if source not in SPORT_WIDE_SOURCES:
        rows = cache.setdefault("__by_sid__", {}).setdefault(str(sid), [])
        if not any(r is m for r in rows):
            rows.append(m)


def cache_drop(cache: dict, source: str, sid, m: Match) -> None:
    """Forget row `m` under provider id `sid` (a re-key moved it off that id)."""
    key = _cache_key(source, sid, m.season)
    if cache.get(key) is m:
        cache.pop(key, None)
    if source not in SPORT_WIDE_SOURCES:
        rows = cache.get("__by_sid__", {}).get(str(sid))
        if rows is not None:
            rows[:] = [r for r in rows if r is not m]


def match_cache(rows: Iterable[Match], source: str) -> dict:
    """The prefetch cache (the 2026-09-23 O(1) fix) over `rows` for `source`: each row that carries the source's id,
    under cache_put's key."""
    cache: dict = {}
    for m in rows:
        sid = (m.external_ids or {}).get(source)
        if sid:
            cache_put(cache, source, sid, m)
    return cache


# A re-key refusal whose candidate row has no season year (addendum 312 item 1: "A row or a listing whose season_year
# is None is refused and counted (`provider_id_season_unknown`), never matched, never created"): counted with the
# season-unknown refusals, not the re-key refusals.
SEASON_UNKNOWN_REKEY = "season unknown: "


def provider_id_collision_line(entries) -> str:
    """Addendum 310 item 3(b), verbatim: "listed on the receipt as `provider_id_collision N: <stored id (season) ←
    listing id>`". THE LINE COUNTS CREATIONS (ARCHITECT 2026-11-09, addendum 312 item 2), verbatim:
    "`provider_id_collision N` is the number of NEW rows this run created because the listed id was held only by a row
    of another season; once the listing's own season has a row with that id, the sync finds it by (id, season_year)
    and updates it — nothing printed, nothing counted. After the restore, steady NCAA runs print nothing". One entry per
    row created: "provider_id_collision N: <stored id> (<season>) ← <listing id>, ..." (two stored rows of other seasons
    holding one id read "<id> (<season>) + <id> (<season>) ← <listing id>"). Printed by sync-matches only when N > 0.
    `entries`: SyncResult.provider_id_collision, each (((stored id, its season), ...), the listing's id)."""
    entries = list(entries)
    return f"provider_id_collision {len(entries)}" + (
        ": " + ", ".join(" + ".join(f"{mid} ({season})" for mid, season in held) + f" ← {sid}"
                         for held, sid in entries) if entries else "")


def placeholder_filled_line(ids) -> str:
    """Addendum 500 Q1: "its own receipt line with the match ids". One plain line, printed by sync-matches only when
    N > 0: "placeholder_filled N: <match ids>"."""
    ids = [str(i) for i in ids]
    return f"placeholder_filled {len(ids)}" + (f": {', '.join(ids)}" if ids else "")


def season_unknown_line(ids) -> str:
    """The listings refused because their season, or the season of the stored row carrying their id, is unknown
    (addendum 310 item 3(a) and law 4: the lookup is scoped to a season, and an unknown one cannot be compared), and
    the listings whose own-season row was updated beside a stored row of no season year carrying the same id (addendum
    313 item 1(4): "it IS counted under `provider_id_season_unknown` so the line is visible when N > 0"). One
    plain line, printed by sync-matches only when N > 0: "provider_id_season_unknown N: <listing ids>"."""
    ids = [str(i) for i in ids]
    return f"provider_id_season_unknown {len(ids)}" + (f": {', '.join(ids)}" if ids else "")


def nfl_team_refused_line(ids, matches=None) -> str:
    """Addendum 500 item 3(a), verbatim: "THE NFL-TEAM REFUSAL of Q9, with its count line". The listings of the college
    competition refused because either of their teams holds a membership of the NFL competition (Q9). One plain line,
    printed by sync-matches only when N > 0: "nfl_team_refused N: <listing id> (match <stored id>), <listing id>, ...".
    Addendum 527 item 1 (3), verbatim: "YES, add it: the listing's id, and the stored match id beside it where a row
    carries it." `matches` is SyncResult.nfl_team_refused_match, beside `ids` (same index; None, or a shorter list, where
    no stored row carries the listing's id). N counts the listings. sp_run.NFL_TEAM_REFUSED_LINE reads it back."""
    ids = [str(i) for i in ids]
    matches = list(matches or [])
    parts = [sid + (f" (match {matches[i]})" if i < len(matches) and matches[i] is not None else "")
             for i, sid in enumerate(ids)]
    return f"nfl_team_refused {len(ids)}" + (f": {', '.join(parts)}" if parts else "")


def nfl_member_team_refused_line(ids) -> str:
    """Addendum 542 item 1(a), verbatim: "The listing is refused, counted on its own receipt line with the provider's
    team id". The college competition's team listings refused because the stored team they name holds a membership of
    the NFL competition (SyncResult.nfl_member_team_refused). One plain line, printed by sync-teams only when N > 0:
    "nfl_member_team_refused N: <provider team id>, <provider team id>, ...", in listing order. N counts the listings.
    sp_run.NFL_MEMBER_TEAM_REFUSED_LINE reads it back."""
    ids = [str(i) for i in ids]
    return f"nfl_member_team_refused {len(ids)}" + (f": {', '.join(ids)}" if ids else "")


def newest_membership_years(s: Session, sport, team_ids=None) -> dict[int, int]:
    """team id -> the newest year (season_year) over the team's stored competition_teams rows, across every
    competition of `sport` (addendum 204 item 2: "the team's NEWEST stored membership season across every
    competition of the same sport"). A row whose season reads unknown is left out; a team with none is absent.
    One query: sync_teams reads it once per sync (the per-sync prefetch pattern), never per team."""
    q = (select(CompetitionTeam.team_id, CompetitionTeam.season)
         .join(Competition, Competition.id == CompetitionTeam.competition_id)
         .join(Team, Team.id == CompetitionTeam.team_id)
         .where(Competition.sport == sport, Team.sport == sport))
    if team_ids is not None:
        q = q.where(CompetitionTeam.team_id.in_(list(team_ids)))
    out: dict[int, int] = {}
    for tid, season in s.execute(q).all():
        y = season_year(season)
        if y is not None and (tid not in out or y > out[tid]):
            out[tid] = y
    return out


# THE PROVIDER'S ANSWER WHEN BOOKS ARE 0 (ARCHITECT 2026-10-16, addendum 97 item 2(a)): what sync_odds_mlb's per-game
# fallback was told for a game it left with no complete book. "listed" is the ruling's own words.
NO_BOOK_ODDS_WHY = {
    "listed": "provider listed the game, no odds",
    "unmatched": "no game in the provider's listing matched it",
    "listing_failed": "the provider's games listing read failed",
    "claimed": "provider game id already taken by another game (doubleheader guard)",
    "failed": "the provider's odds read failed",
    "started": "the game had started, nothing stored",
    "incomplete": "provider odds stored, no complete book",
}
# The run-level answer when the per-game fallback never ran (review before #563): it names no game, so the closing
# run gives it to every covered row with no book and no per-game answer.
NO_BOOK_ODDS_RUN_WHY = {
    "no_key": "no provider key, no odds read made",
    "window_failed": "the provider's odds window read failed, no per-game read made",
    "window_empty": "the provider's odds window was empty, no per-game read made",
}


def _mlb_store_odds(s, match, rows) -> tuple[int, bool] | None:
    """MLB ODDS HISTORY (ARCHITECT 2026-10-02, priority; PHI@ATL game 3 was
    graded unpriceable after the morning sync replaced its 22:55Z 8-book
    pre-game capture). Per game, at one capture stamp:
      * a game at/after first pitch (our utc_date) is NEVER touched: no wipe,
        no insert — the last pre-first-pitch session stays the close and an
        in-game price is never stored (returns None);
      * otherwise the api_baseball rows are replaced (the odds table holds
        the CURRENT board) and ONE book-consensus OddsSnapshot per outcome is
        APPENDED (market 1X2, source api_baseball, n_books = complete books),
        de-vigged under the #207 contract — the history the close falls back
        to (src/walters/close.py grading_close), as sync-odds-football does
        for NFL and college from #1141's PR on (addendum 763). Before it that
        sync pooled every 1X2 offer, a one-sided book's among them, and its
        n_books counted the offers on the fuller side, not complete books.
        An incomplete board (no book with both sides) appends nothing.
    Returns (odds rows written, snapshot appended)."""
    from src.db.schema import Odds, OddsSnapshot
    from src.walters.close import BINARY, close_1x2, priced

    now = utc_now_naive()
    if match.utc_date is not None and match.utc_date <= now:
        return None
    s.flush()        # a bulk delete does not see rows still pending in this session
    s.query(Odds).filter(Odds.match_id == match.id, Odds.source == "api_baseball").delete()
    fresh = []
    for ow in rows:
        o = Odds(match_id=match.id, market=ow.market, selection=ow.selection,
                 bookmaker=ow.bookmaker, price_decimal=ow.price_decimal, line=ow.line,
                 source="api_baseball", captured_at=now)
        o.source_updated_at = getattr(ow, "source_updated_at", None)   # the provider's own time (#615); None = unknown
        s.add(o)
        fresh.append(o)
    cl = close_1x2(fresh, None, BINARY)
    snap_rows = []
    if priced(cl):
        for sel, prob in cl["fair"].items():
            sn = OddsSnapshot(match_id=match.id, market="1X2", selection=sel, devig_prob=prob,
                              line=None, n_books=cl["books"], captured_at=now, source="api_baseball")
            s.add(sn)
            snap_rows.append(sn)
    _write_book_source_times(s, fresh, snap_rows, cl)
    return len(fresh), priced(cl)


def _write_book_source_times(s, fresh, snap_rows, cl) -> None:
    """SOURCE TIME on a book sync's rows (ARCHITECT 2026-10-19, addendum 137 item 4, #615: "both syncs write
    `source_updated_at` from the provider's own update field, as `sync-odds-football` does, no backfill"). Each odds
    row gets the time its own provider row carries (the plain attribute set at construction; None = unknown); each
    appended snapshot gets the oldest over the rows the close priced (close.priced_rows, the set book_stamp reads; one
    unknown row makes it unknown). Written by guarded Core SQL after a flush (addendum 35 item 2): the columns are
    unmapped, so a database that has not run migrate_odds_source_updated_at.py writes nothing to the field."""
    from src.db.database import write_source_times
    from src.timeutil import oldest_source_time
    from src.walters.close import priced_rows
    src_upd = oldest_source_time(priced_rows(cl)) if snap_rows else None
    s.flush()
    write_source_times(s, "odds", [(o.id, getattr(o, "source_updated_at", None)) for o in fresh])
    write_source_times(s, "odds_snapshots", [(sn.id, src_upd) for sn in snap_rows])


class IngestionService:
    def __init__(self, adapter: DataAdapter):
        self.adapter = adapter
        self.source = adapter.source_name

    # ------------------------------------------------------------------
    # Competitions
    # ------------------------------------------------------------------

    def sync_competitions(self, sport: Sport) -> SyncResult:
        comps = self.adapter.list_competitions(sport)
        result = SyncResult()
        with session_scope() as s:
            for nc in comps:
                self._upsert_competition(s, nc, result)
        log.info("sync_competitions: %s", result)
        return result

    def _upsert_competition(
        self, s: Session, nc: NormalizedCompetition, result: SyncResult
    ) -> Competition:
        # Match by (sport, code) — competitions are stable globally
        stmt = select(Competition).where(
            Competition.sport == nc.sport, Competition.code == nc.code
        )
        existing = s.execute(stmt).scalar_one_or_none()

        if existing:
            existing.name = nc.name
            existing.area = nc.area
            existing.type = nc.type
            ext = dict(existing.external_ids or {})
            ext[nc.source] = nc.source_id
            existing.external_ids = ext
            result.updated += 1
            return existing

        comp = Competition(
            sport=nc.sport,
            code=nc.code,
            name=nc.name,
            area=nc.area,
            type=nc.type,
            external_ids={nc.source: nc.source_id},
        )
        s.add(comp)
        s.flush()  # populate ID for downstream FKs in same transaction
        result.created += 1
        return comp

    # ------------------------------------------------------------------
    # Teams
    # ------------------------------------------------------------------

    def sync_teams(self, competition_code: str, season: str | None = None) -> SyncResult:
        teams = self.adapter.list_teams(competition_code, season)
        result = SyncResult()
        with _db_lock(), session_scope() as s:
            comp = self._get_competition(s, competition_code)
            if not comp:
                log.warning(
                    "Competition %s not in DB; run sync_competitions first.", competition_code
                )
                result.skipped = len(teams)
                return result

            # #764: the newest stored membership year per team of this sport, read ONCE before any write of this
            # sync (so a listing's own membership never counts as its team's newest)
            newest = newest_membership_years(s, comp.sport) if season_year(season) is not None else {}
            # addendum 542 item 1(a): the NFL competition's members, read ONCE per run (sync_teams adds memberships of
            # this competition only, never of the NFL's, so the set is exact for the whole run); empty, with no query,
            # outside the college competition (_nfl_members), and then no listing is looked up twice
            nfl = self._nfl_members(s, comp)
            for nt in teams:
                found = _NOT_LOOKED_UP
                if nfl:
                    found = self._find_team_by_source(s, nt.sport, nt.source, nt.source_id)
                    if self._nfl_member_listed(nt, found, nfl, comp, result):
                        continue
                team = self._upsert_team(s, nt, result, season=season, newest_years=newest, found=found)
                if season:
                    self._link_team_to_competition(s, team, comp, season)
        log.info("sync_teams(%s): %s%s%s", competition_code, result,
                 f" {names_kept_line(len(result.names_kept))}" if result.names_kept else "",
                 f" {nfl_member_team_refused_line(result.nfl_member_team_refused)}"
                 if result.nfl_member_team_refused else "")
        return result

    @staticmethod
    def _nfl_member_listed(nt: NormalizedTeam, team: Team | None, nfl: frozenset, comp: Competition,
                           result: SyncResult) -> bool:
        """THE NFL MEMBER AT THE TEAM LISTING (ARCHITECT 2026-11-25, addendum 542 item 1(a)), verbatim: "in the college
        competition, sync-teams does not link a team that holds a membership of the NFL competition. The listing is
        refused, counted on its own receipt line with the provider's team id, and no membership is stored. The team's
        own row is not touched: it is the NFL's club and stays so." `team` is the stored team the listing names
        (_find_team_by_source), None when none is stored: a team not stored yet holds no membership and goes on as
        today. `nfl` is _nfl_members' set, any season (500 Q9 names none). Addendum 545 item 1 Q6, verbatim: "YES: the
        placeholder is exempt, by its primary id, in PR-A and in the command's set": the team's own provider id of the
        listing's source (external_ids[source], never an id a merge recorded), through is_placeholder_team, as #1123's
        refusal and #1119's fill read it. True when refused: the listing's provider team id is appended to
        result.nfl_member_team_refused and counted in `skipped` once, and the caller writes nothing for it. Item 1(b):
        nothing is removed, a stored membership of the college competition included."""
        from src.ingestion.placeholder import is_placeholder_team

        if team is None or team.id not in nfl or is_placeholder_team((team.external_ids or {}).get(nt.source)):
            return False
        log.warning("sync_teams(%s): %s team id %s REFUSED — team %s holds a membership of the NFL competition; "
                    "not linked, its row not touched (addendum 542 item 1(a))", comp.code, nt.source, nt.source_id,
                    team.id)
        result.nfl_member_team_refused.append(str(nt.source_id))
        result.skipped += 1
        return True

    def _upsert_team(self, s: Session, nt: NormalizedTeam, result: SyncResult, season: str | None = None,
                     newest_years: dict | None = None, found=_NOT_LOOKED_UP) -> Team:
        """`season` (#764, ARCHITECT 2026-11-01, addendum 204 item 2): the listing's season. An EXISTING team on a
        listing whose season_year is OLDER than the team's newest stored membership year (any competition of the
        same sport) keeps its name and short_name; external_ids are written as always, and a withheld rename is
        recorded on result.names_kept. Equal, newer, an unknown year on either side, no membership yet, or no
        season: renames as today. `newest_years` is sync_teams' one-query map; without it the team's own is read.
        `found` (addendum 542 item 1(a)): the stored team sync_teams' own lookup already resolved for this listing (a
        Team, or None for none stored), so the college competition's listing is not looked up twice; left at
        _NOT_LOOKED_UP (every other caller), the lookup runs here as before."""
        team = self._find_team_by_source(s, nt.sport, nt.source, nt.source_id) if found is _NOT_LOOKED_UP else found

        if team:
            if self._historical_listing(s, team, season, newest_years):
                new_short = nt.short_name or team.short_name
                if nt.name != team.name or new_short != team.short_name:
                    kept, listed = team.name, nt.name
                    if new_short != team.short_name:        # a withheld short_name change is named too
                        kept, listed = f"{kept} [short: {team.short_name}]", f"{listed} [short: {new_short}]"
                    result.names_kept.append((team.id, kept, listed))
            else:
                team.name = nt.name
                team.short_name = nt.short_name or team.short_name
            team.tla = nt.tla or team.tla
            team.area = nt.area or team.area
            team.founded = nt.founded or team.founded
            team.venue = nt.venue or team.venue
            ext = dict(team.external_ids or {})
            # Codex on #465 (P1): a listing found by an id a merge recorded never displaces the row's own id, or
            # a later listing carrying that own id would make a new row and undo the merge
            own = ext.get(nt.source)
            if own is None or str(own) == str(nt.source_id) or \
                    str(nt.source_id) not in {str(x) for x in (ext.get(f"{nt.source}_also") or [])}:
                ext[nt.source] = nt.source_id
            team.external_ids = ext
            result.updated += 1
            return team

        team = Team(
            sport=nt.sport,
            name=nt.name,
            short_name=nt.short_name,
            tla=nt.tla,
            area=nt.area,
            founded=nt.founded,
            venue=nt.venue,
            external_ids={nt.source: nt.source_id},
        )
        s.add(team)
        s.flush()
        result.created += 1
        return team

    @staticmethod
    def _historical_listing(s: Session, team: Team, season, newest_years) -> bool:
        """True when the listing's season year is known and older than the team's newest known membership year."""
        year = season_year(season)
        if year is None or team.id is None:
            return False
        if newest_years is None:
            newest_years = newest_membership_years(s, team.sport, [team.id])
        newest = newest_years.get(team.id)
        return newest is not None and year < newest

    @staticmethod
    def _find_team_by_source(
        s: Session, sport: Sport, source: str, source_id: str
    ) -> Team | None:
        # JSON containment on SQLite is limited — fetch all teams of this sport and filter.
        # Fine for now (hundreds of teams); revisit if it gets slow.
        # A merged row answers to every provider id recorded on it (addendum 44 item 3: "a listing carrying
        # either id finds it"); its own id first, so an unmerged row is found exactly as before.
        from src.ingestion.team_merge import source_ids
        stmt = select(Team).where(Team.sport == sport)
        also = None
        for team in s.execute(stmt).scalars():
            if (team.external_ids or {}).get(source) == source_id:
                return team
            if also is None and str(source_id) in source_ids(team.external_ids, source):
                also = team
        return also

    @staticmethod
    def _link_team_to_competition(
        s: Session, team: Team, comp: Competition, season: str
    ) -> None:
        existing = s.get(CompetitionTeam, {"competition_id": comp.id, "team_id": team.id, "season": season})
        if not existing:
            s.add(CompetitionTeam(competition_id=comp.id, team_id=team.id, season=season))
            # #585 (ARCHITECT 2026-11-01, addendum 200 item 3): SessionLocal runs autoflush=False, so without this
            # flush the next s.get in the same sync misses the add; a merged row a listing names by both of its
            # provider ids (59 and 901 on 1385) would be added twice and the unique key rolls the whole sync back.
            s.flush()

    # ------------------------------------------------------------------
    # Matches
    # ------------------------------------------------------------------

    def sync_matches(
        self,
        competition_code: str,
        season: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        progress=None,
        held_ids: set | None = None,
    ) -> SyncResult:
        """`held_ids` (opt-in, ARCHITECT 2026-10-09 addendum 23 A1): a set the stored match id of every listing
        written to a stored row is added to, so a caller can tell which games the provider's answer held. Default
        None: nothing changes."""
        def _report(msg):
            if progress is not None:
                progress(msg)

        _report(f"Fetching match list for {competition_code} "
                f"({season or 'all'})… (this is the slow part — one API call)")
        matches = self.adapter.list_matches(competition_code, season, date_from, date_to)
        _report(f"Fetched {len(matches)} matches. Writing to DB…")

        result = SyncResult()
        with _db_lock(), session_scope() as s:
            comp = self._get_competition(s, competition_code)
            if not comp:
                log.warning(
                    "Competition %s not in DB; run sync_competitions first.", competition_code
                )
                result.skipped = len(matches)
                return result

            # 2026-09-23 perf: _find_match_by_source full-scans the table's
            # JSON per row — O(n^2) that "fine for now" outgrew when the
            # expansion doubled the table. Prefetch this competition's
            # matches ONCE into a source_id map; lookups become O(1).
            # Addendum 310 item 3(a) (#902): for every source that is not SPORT_WIDE a lookup is keyed (source id,
            # season), each listed row by its own season (a sync without --season can list several), so a reused id
            # never finds another season's row (match_cache / cache_put).
            _src = matches[0].source if matches else ""
            _pairs: dict[tuple, list[Match]] = {}
            # a SPORT_WIDE_SOURCES id is looked up across the sport's rows (#569); the re-key index stays the
            # competition's own
            _scope = (Match.sport == comp.sport) if _src in SPORT_WIDE_SOURCES else (Match.competition_id == comp.id)
            _rows = list(s.execute(select(Match).where(_scope)).scalars())
            _cache: dict = match_cache(_rows, _src)
            for _m in _rows:
                if _src in REKEY_SOURCES and _m.competition_id == comp.id:
                    # addendum 310 item 3(c): the re-key index (the natural-key pairs and the "<source>_prev" map) is
                    # scoped to the season the same way, so an annual rematch is never a re-key target
                    _pairs.setdefault((season_year(_m.season), _m.home_team_id, _m.away_team_id), []).append(_m)
                    for _old in ((_m.external_ids or {}).get(f"{_src}_prev") or []):
                        _cache.setdefault("__prev__", {}).setdefault((str(_old), season_year(_m.season)),
                                                                     []).append(_m)
            if _src in REKEY_SOURCES:
                # the natural-key index + the ids this listing carries (a stored
                # id still listed is a different game, never a re-key target)
                _cache["__pairs__"] = _pairs
                # #906 review (Codex, the re-key guards): the ids this listing carries are (id, season) pairs, and the
                # run's claims below are too, so an id the provider reuses in another listed season neither blocks nor
                # claims this season's re-key (a sync without --season lists several)
                _cache["__listed__"] = {(str(nm.source_id), season_year(nm.season)) for nm in matches}
                _cache["__placeholder_window__"] = comp.code in PLACEHOLDER_REKEY_COMPETITIONS
            # addendum 500 Q9: the NFL competition's members, read ONCE per run (sync_matches creates no team and no
            # membership, so the set is exact for the whole run); empty, with no query, outside the college competition
            _cache["__nfl_members__"] = self._nfl_members(s, comp)
            total = len(matches)
            step = max(1, total // 10)  # report ~10 times through the loop
            series_rows = []            # (the row written, that listing entry's own series fields)
            for i, nm in enumerate(matches, 1):
                _m = self._upsert_match(s, nm, comp, result, cache=_cache)
                if held_ids is not None and _m is not None and _m.id is not None:
                    held_ids.add(_m.id)
                if _m is not None and nm.series is not None:
                    series_rows.append((_m, nm.series))
                if i % step == 0 or i == total:
                    pct = int(i / total * 100) if total else 100
                    _report(f"  …{i}/{total} ({pct}%) — "
                            f"created {result.created}, updated {result.updated}, "
                            f"skipped {result.skipped}")
            # THE SERIES FIELDS (ARCHITECT 2026-10-18, addendum 130 item 2(b)): "the laptop's statsapi sync stores
            # `seriesGameNumber`, `gamesInSeries`, `seriesDescription` and `rescheduledFrom` on the match row". Only
            # the statsapi adapter fills nm.series (the api-sports fallback never reaches this method). The columns
            # are unmapped (the ORDER LINE note): stored by guarded Core SQL after the flush, each row from its own
            # entry, a no-op until migrate_match_series_fields.py has run. Data only here: the one reader is
            # retire-orphans' receipt (2) (addendum 146 item 3(a)(2); src.db.database.read_match_series).
            if series_rows:
                from src.db.database import write_match_series
                s.flush()
                n = write_match_series(s, [(m.id, f) for m, f in series_rows])
                log.info("sync_matches(%s): series fields stored on %d row(s)%s", competition_code, n,
                         "" if n else " (none: migrate_match_series_fields.py not run)")
        _sk = result.skipped_ids
        if _sk:
            log.warning(
                "sync_matches(%s): skipped %d listing(s) whose team(s) are not "
                "in DB (ids %s..%s). Run sync-teams for %s if these are real "
                "fixtures; recurring identical skips are an upstream listing "
                "quirk (see backlog M12).",
                competition_code, len(_sk), min(_sk), max(_sk), competition_code)
        log.info("sync_matches(%s): %s", competition_code, result)
        _report("Done.")
        return result

    def _upsert_match(
        self, s: Session, nm: NormalizedMatch, comp: Competition, result: SyncResult,
        cache: dict | None = None,
    ) -> Match | None:
        home = self._find_team_by_source(s, nm.sport, nm.source, nm.home_team_source_id)
        away = self._find_team_by_source(s, nm.sport, nm.source, nm.away_team_source_id)
        if not home or not away:
            # M12 aggregation (2026-09-01): the same 53 MLB listings warned
            # individually every morning for two weeks. Per-match detail goes
            # to DEBUG; the caller emits ONE summary line with the id range.
            log.debug("Skipping match %s: team(s) not in DB (comp %s).",
                      nm.source_id, comp.code)
            result.skipped_ids.append(str(nm.source_id))
            result.skipped += 1
            self._mismatch_on_unknown_team(s, nm, comp, result, cache)
            return None

        if cache is None:
            cache = self._match_cache_for(s, comp, nm.source)
        # THE NFL-TEAM REFUSAL (ARCHITECT 2026-11-24, addendum 500 Q9), verbatim: "in the college competition, a listing
        # either of whose teams holds a membership of the NFL competition is refused at create and at update, counted
        # with its id, never stored." Before every write path below (update by id, both re-keys, create): nothing of
        # the listing is written, cached or claimed (_nfl_refused_row reads only the same-season row, and writes 297
        # C(ii)'s mismatch key on it alone, addendum 527 item 1 (1 and 10)). Addendum 527 item 1 (7), verbatim: "THE
        # PLACEHOLDER TEAM IS EXEMPT: the refusal never reads the placeholder team's own memberships. A listing is
        # refused for a real team's NFL membership and for nothing else." The placeholder is identified as #1119's
        # fill identifies it: the team's own provider id of the listing's source, through is_placeholder_team.
        from src.ingestion.placeholder import is_placeholder_team

        nfl = cache.get("__nfl_members__")
        if nfl is None:
            nfl = cache["__nfl_members__"] = self._nfl_members(s, comp)
        members = [t for t in (home, away)
                   if not is_placeholder_team((t.external_ids or {}).get(nm.source)) and t.id in nfl]
        if members:
            log.warning("sync_matches(%s): %s id %s REFUSED — team(s) %s hold a membership of the NFL competition; "
                        "nothing of the listing written (addendum 500 Q9)", comp.code, nm.source, nm.source_id,
                        ", ".join(str(t.id) for t in members))
            result.nfl_team_refused.append(str(nm.source_id))
            result.skipped += 1
            self._nfl_refused_row(s, nm, home.id, away.id, comp, result, cache)
            return None
        match, refusal = self._match_by_source(s, nm, comp, result, cache)
        if refusal:
            return None
        if match is None and nm.source in REKEY_SOURCES and "__pairs__" in cache:
            match, refused = self._rekey_candidate(nm, home.id, away.id, cache)
            if refused:
                log.warning("sync_matches(%s): %s id %s NOT created — %s", comp.code, nm.source,
                            nm.source_id, refused)
                result.skipped += 1
                if refused.startswith(SEASON_UNKNOWN_REKEY):
                    result.provider_id_season_unknown.append(str(nm.source_id))      # addendum 312 item 1
                else:
                    result.rekey_refused += 1
                return None
            if match is not None:
                from src.ingestion.match_dedupe import stamp_rekey

                claimed_sid = (match.external_ids or {}).get(nm.source)
                nm = self._scores_by_team(match, home.id, away.id, nm, result, comp, rekey=True)
                if nm is None:                     # neither pair: refused, the row untouched (not re-keyed either)
                    # #884 review (Codex round 1): _rekey_candidate claimed the row's current id; nothing was re-keyed,
                    # so the claim is released and a later valid listing for this row in the same run can take it
                    if claimed_sid:
                        cache.get("__claimed__", set()).discard((str(claimed_sid), season_year(match.season)))
                    return None
                ext = dict(match.external_ids or {})
                old = ext.get(nm.source)
                stamp_rekey(ext, nm.source, old, nm.source_id, "sync")
                ext[nm.source] = nm.source_id
                match.external_ids = ext
                if old:
                    cache_drop(cache, nm.source, old, match)
                self._apply_match_updates(match, nm)
                cache_put(cache, nm.source, nm.source_id, match)
                result.updated += 1
                result.rekeyed += 1
                log.info("sync_matches(%s): re-keyed match %s: %s %s -> %s", comp.code, match.id,
                         nm.source, old, nm.source_id)
                return match

        if match:
            self._fill_placeholder(s, match, home.id, away.id, nm, result, comp, cache)   # addendum 500 Q1-Q5
            nm = self._scores_by_team(match, home.id, away.id, nm, result, comp)
            if nm is None:                         # neither pair: refused, only the key written ("mismatch", 297 C(ii))
                return None
            self._apply_match_updates(match, nm)
            ext = dict(match.external_ids or {})
            ext[nm.source] = nm.source_id
            if nm.settlement is not None:          # kalshi_tennis only (addendum 269 item 3(b)); None elsewhere
                ext[SETTLEMENT_KEY] = nm.settlement
            elif nm.source in SERVED_STATE_SOURCES:
                ext.pop(SETTLEMENT_KEY, None)      # addendum 288 item 5(b): no settlement served, none kept
            if nm.kickoff_source is not None:      # kalshi_tennis only (addendum 288 item 1): re-read every sync
                ext[KICKOFF_KEY] = nm.kickoff_source
            if nm.extra_ids:                       # api_basketball's NBA Cup rows only (addendum 649 item 2(e))
                _merge_extra_ids(ext, nm.extra_ids, nm.source)
            match.external_ids = ext
            result.updated += 1
            self._count_no_year_beside(nm, comp, result, cache, match)      # addendum 313 item 1(4), after the update
            return match

        match = Match(
            sport=nm.sport,
            competition_id=comp.id,
            season=nm.season,
            matchday=nm.matchday,
            stage=nm.stage,
            utc_date=nm.utc_date,
            status=nm.status,
            status_raw=nm.status_raw,
            home_team_id=home.id,
            away_team_id=away.id,
            home_score=nm.home_score,
            away_score=nm.away_score,
            home_score_ht=nm.home_score_ht,
            away_score_ht=nm.away_score_ht,
            home_score_90=nm.home_score_90,
            away_score_90=nm.away_score_90,
            full_time_result=nm.full_time_result,
            venue=nm.venue,
            referee=nm.referee,
            external_ids={nm.source: nm.source_id,
                          **({SETTLEMENT_KEY: nm.settlement} if nm.settlement is not None else {}),
                          **({KICKOFF_KEY: nm.kickoff_source} if nm.kickoff_source is not None else {}),
                          # api_basketball's NBA Cup rows only (addendum 649 item 2(e)); None elsewhere adds nothing
                          **_extra_ids_for_create(nm.extra_ids, nm.source)},
        )
        held = self._collision_held(s, nm, cache)
        s.add(match)
        if held:
            # addendum 312 item 2: a NEW row created because the listed id was held only by rows of other seasons
            result.provider_id_collision.append((tuple(held), str(nm.source_id)))
            log.warning("sync_matches(%s): %s id %s is carried by %s — another season's game, not this listing's "
                        "(season %s): a new row created, the stored row(s) untouched (addendum 310 item 3(b), "
                        "addendum 312 item 2)", comp.code, nm.source, nm.source_id,
                        ", ".join(f"match {mid} of season {season}" for mid, season in held), nm.season)
        if nm.source_id:
            cache_put(cache, nm.source, nm.source_id, match)
        if "__pairs__" in cache:
            # #279 review (Codex P1): a row created in THIS run holds its natural key too — a second
            # unseen id for the same fixture in the same listing must find it (and be refused), not twin it
            # (keyed by its season, addendum 310 item 3(c))
            cache["__pairs__"].setdefault((season_year(nm.season), home.id, away.id), []).append(match)
        result.created += 1
        return match

    def _mismatch_on_unknown_team(self, s: Session, nm: NormalizedMatch, comp: Competition, result: SyncResult,
                                  cache: dict | None) -> None:
        """A listing whose team is not in the DB, for an id a stored row already carries (ARCHITECT 2026-11-08,
        addendum 297 C(i): "every path that reads a listing against the stored pair may write it"; C(ii): "the key
        records what the provider's current listing says about our row"). The stored row's teams are in the DB
        (_find_team_by_source reads merged ids too), so the listing names neither its pair nor the reverse: a
        MISMATCH. The key reads "mismatch" and the odds writers refuse the row, which would otherwise be priced from
        the fixture the provider re-pointed the id to. Nothing else of the row is written; the skip and its count are
        as before; the row is listed in teams_mismatch_refused. Not for the served-state sources (tennis): addendum
        297 B.14 rules a lookback event naming an unstored player "named, not written"."""
        if nm.source in SERVED_STATE_SOURCES:
            return
        from src.ingestion.score_orientation import MISMATCH, with_orientation_key

        if cache is None:
            cache = self._match_cache_for(s, comp, nm.source)
        # addendum 310 item 3(a): only a stored row of the listing's own season is read against it; a row of another
        # season (or of an unknown one) carrying the id is another game and is never written here. The lookup is the
        # upsert's own, so a cross-season collision or an unknown-season refusal is counted here too (Codex on #906);
        # the skip is the caller's, counted once
        match, refused = self._match_by_source(s, nm, comp, result, cache, count_skip=False)
        if refused or match is None or match.id is None:
            return
        ext = with_orientation_key(match.external_ids, MISMATCH)
        if ext is not None:
            match.external_ids = ext
        log.warning("sync_matches(%s): %s id %s REFUSED for match %s — the listing names a team not in the DB, so "
                    "neither the stored pair nor its reverse; provider_orientation reads mismatch, scores, kickoff and "
                    "status unwritten", comp.code, nm.source, nm.source_id, match.id)
        result.teams_mismatch_refused.append(match.id)

    def _nfl_refused_row(self, s: Session, nm: NormalizedMatch, home_id: int, away_id: int, comp: Competition,
                         result: SyncResult, cache: dict) -> None:
        """A listing refused by addendum 500 Q9, read against the stored row of the listing's own season carrying its
        provider id (the upsert's own lookup, _same_season_row, addendum 310 item 3(a)): a row of another season
        carrying the id is another game and never read here, and no row the re-keys would claim (by its id history or
        its natural key) is reached. With no such row: None beside the listing id on result.nfl_team_refused_match.
        With one: its id beside the listing id (addendum 527 item 1 (3), verbatim: "YES, add it: the listing's id, and
        the stored match id beside it where a row carries it.") and on result.nfl_team_refused_rows (--match-ids STRICT,
        #1123 review, Codex P2). Addendum 527 item 1 (1 and 10), verbatim: "WRITE THE KEY, FOR mismatch ONLY. Q9's
        "never stored" is about the listing. 297 C(ii)'s key is a fact about OUR row: its id no longer serves its
        pair." A row whose pair the listing names neither way takes the mismatch key (score_orientation.
        with_orientation_key, the one write main's MISMATCH path makes) and is listed on result.teams_mismatch_refused,
        as main does; nothing of the listing is written and `skipped` is not counted again (the caller counted the
        refusal once). "A refused listing naming the stored pair or its reverse leaves the key as it is", as built."""
        from src.ingestion.score_orientation import MISMATCH, orientation, with_orientation_key

        match = self._same_season_row(nm, cache)
        if match is None:
            result.nfl_team_refused_match.append(None)
            return
        if match.id is None:
            s.flush()              # a row created earlier in this run (autoflush=False): the receipt names its id
        result.nfl_team_refused_match.append(match.id)
        result.nfl_team_refused_rows.append(match.id)
        if orientation((match.home_team_id, match.away_team_id), (home_id, away_id)) != MISMATCH:
            return                 # the stored pair or its reverse: the key as it is (527 item 1, 1 and 10)
        ext = with_orientation_key(match.external_ids, MISMATCH)
        if ext is not None:
            match.external_ids = ext
        log.warning("sync_matches(%s): %s id %s REFUSED for match %s — the listing's teams %s/%s are neither the stored "
                    "pair %s/%s nor its reverse; provider_orientation mismatch written, nothing of the listing written "
                    "(addendum 500 Q9, addendum 527 item 1)", comp.code, nm.source, nm.source_id, match.id, home_id,
                    away_id, match.home_team_id, match.away_team_id)
        result.teams_mismatch_refused.append(match.id)

    @staticmethod
    def _fill_placeholder(s: Session, match: Match, home_id: int, away_id: int, nm: NormalizedMatch,
                          result: SyncResult, comp: Competition, cache: dict) -> None:
        """THE PLACEHOLDER FILL (ARCHITECT 2026-11-24, addendum 500 Q1 to Q5), the upsert's update-by-id branch only
        (Q4: "THE UPSERT ALONE. refresh-by-id is not touched and keeps refusing until the sync fills"). Q1, verbatim:
        "position by position, every side that differs is the stored placeholder, the other side is equal, each filled
        team is stored, is not the placeholder and is not the row's other team" (score_orientation.placeholder_fill).
        The placeholder is the stored side whose provider id is placeholder.PLACEHOLDER_TEAM_ID (Q2: "never matched by
        name"): the provider that id is of is api_american_football (item 1(a)), the one REKEY_SOURCES source, so the
        fill runs where the run built its pair index (the re-key's own condition), and only in the college competition
        (the college set the re-key already holds, PLACEHOLDER_REKEY_COMPETITIONS, {"NCAA"}; ARCHITECT 2026-11-25,
        addendum 527 item 2 answer 2, verbatim: "THE COLLEGE COMPETITION ONLY, for now: the narrower one line."): a row
        of another competition of the source is refused as today. Q5, verbatim:
        "NO NEW CONSTANT: the kickoff window is the placeholder's own (PLACEHOLDER_RESOLVE_H ...); the
        pair-collision window is the dry run's 48 (TWIN_H)": a served kickoff more than PLACEHOLDER_RESOLVE_H from the
        stored one, or a live row of the season holding the filled pair OR ITS REVERSE within TWIN_H of the served
        kickoff (527 item 2 answer 3, verbatim: "REFUSE ON THE SWAPPED PAIR TOO, as the re-key does."), writes
        nothing here. Writes only the differing side(s) and re-indexes the run's pair index; the fill is listed on
        result.placeholder_filled. Q3, verbatim: "THE SAME PASS: after the fill the pair reads SAME and the unchanged
        SAME path writes what it writes today": the caller's _scores_by_team then reads SAME. Anything that does not
        fill returns with the row untouched, and the caller's unchanged MISMATCH path refuses it."""
        if nm.source not in REKEY_SOURCES or "__pairs__" not in cache:
            return
        if comp.code not in PLACEHOLDER_REKEY_COMPETITIONS:     # 527 item 2 answer 2: the college competition only
            return
        from datetime import timedelta

        from sqlalchemy.orm import object_session

        from src.ingestion.match_dedupe import TWIN_H
        from src.ingestion.placeholder import PLACEHOLDER_RESOLVE_H, PLACEHOLDER_TEAM_ID, is_placeholder_team
        from src.ingestion.score_orientation import placeholder_fill

        old_h, old_a = match.home_team_id, match.away_team_id
        placeholder = None
        for tid in (old_h, old_a):
            team = s.get(Team, tid) if tid is not None else None
            if team is not None and is_placeholder_team((team.external_ids or {}).get(nm.source)):
                placeholder = tid
                break
        if placeholder is None or not placeholder_fill((old_h, old_a), (home_id, away_id), placeholder):
            return
        if match.utc_date is None or nm.utc_date is None or \
                abs(nm.utc_date - match.utc_date) > timedelta(hours=PLACEHOLDER_RESOLVE_H):
            log.warning("sync_matches(%s): %s id %s NOT filled for match %s — the served kickoff %s is more than "
                        "PLACEHOLDER_RESOLVE_H (%dh) from the stored %s (addendum 500 Q5); refused as a mismatch",
                        comp.code, nm.source, nm.source_id, match.id, nm.utc_date, PLACEHOLDER_RESOLVE_H,
                        match.utc_date)
            return
        pairs = cache["__pairs__"]
        season = season_year(match.season)
        # 527 item 2 answer 3: the filled pair and its swap, as the re-key reads both (`same` and `swapped`)
        held = [m for m in pairs.get((season, home_id, away_id), []) + pairs.get((season, away_id, home_id), [])
                if m is not match and m.status not in (MatchStatus.CANCELLED, MatchStatus.STALE_ORPHAN)
                and m.utc_date is not None and abs(m.utc_date - nm.utc_date) <= timedelta(hours=TWIN_H)]
        if held:
            if any(m.id is None for m in held) or match.id is None:
                object_session(match).flush()      # the #884 pattern: a row created in this run lists its id
            log.warning("sync_matches(%s): %s id %s NOT filled for match %s — stored row(s) %s hold the filled pair "
                        "%s/%s or its reverse within TWIN_H (%dh) (addendum 500 Q5; 527 item 2 answer 3); refused as a "
                        "mismatch", comp.code, nm.source, nm.source_id, match.id, [m.id for m in held], home_id,
                        away_id, TWIN_H)
            return
        if match.id is None:
            object_session(match).flush()          # the #884 pattern: the receipt never lists None
        old_key = (season, old_h, old_a)
        if old_key in pairs:
            pairs[old_key][:] = [m for m in pairs[old_key] if m is not match]
        if old_h != home_id:
            match.home_team_id = home_id
        if old_a != away_id:
            match.away_team_id = away_id
        pairs.setdefault((season, home_id, away_id), []).append(match)
        result.placeholder_filled.append(match.id)
        log.warning("sync_matches(%s): %s id %s FILLED match %s — the stored placeholder team %s (provider id %s) "
                    "takes the listed %s/%s (the stored pair %s/%s), the other side equal; written as the same pair "
                    "(addendum 500 Q1)", comp.code, nm.source, nm.source_id, match.id, placeholder,
                    PLACEHOLDER_TEAM_ID, home_id, away_id, old_h, old_a)

    @staticmethod
    def _scores_by_team(match: Match, home_id: int, away_id: int, nm: NormalizedMatch, result: SyncResult,
                        comp: Competition, rekey: bool = False) -> NormalizedMatch | None:
        """SCORES BY TEAM (ARCHITECT 2026-11-08, addendum 292 item 3(a)-(d); #876): the listing `nm` as the update
        writes it onto the stored `match`, through the one shared helper (src/ingestion/score_orientation.py). The
        same pair: `nm` itself (today's writes, exactly). The REVERSED pair: a copy with every score field swapped
        into the stored orientation and full_time_result H<->A, the kickoff and status as served; listed in
        result.orientation_reversed. NEITHER: None, the caller writes nothing; listed in
        result.teams_mismatch_refused and counted in `skipped`. The stored home/away is never flipped (item 3(d)).
        Addendum 295 item 5(a) (#885), amended by addendum 297 C(ii): the verdict is also recorded on the row
        (REVERSED writes external_ids["provider_orientation"] = "reversed", SAME removes it, NEITHER writes "mismatch"
        and nothing else), through score_orientation.with_orientation_key. `rekey`: the re-key branch, whose NEITHER
        re-keys nothing, so the row's key, which describes the id it still carries, is left as it is."""
        from dataclasses import replace

        from sqlalchemy.orm import object_session

        from src.ingestion.score_orientation import (MISMATCH, RESULT_FIELD, REVERSED, SAME, SCORE_PAIRS,
                                                     scores_by_team, with_orientation_key)

        fields = [f for pair in SCORE_PAIRS for f in pair] + [RESULT_FIELD]
        verdict, values = scores_by_team((match.home_team_id, match.away_team_id), (home_id, away_id),
                                         {f: getattr(nm, f) for f in fields})
        if verdict != SAME and match.id is None:
            # #884 review (Codex round 1): a row created earlier in this listing (the same id served twice) is cached
            # unflushed (autoflush=False); flushed here so the receipt lists its id, never None. The create path and
            # the same-pair path flush nothing new.
            object_session(match).flush()
        # THE PROVIDER'S ORIENTATION (ARCHITECT 2026-11-08, addendum 295 item 5(a), #885; addendum 297 C(ii)): REVERSED
        # writes external_ids["provider_orientation"] = "reversed", SAME removes it, MISMATCH writes "mismatch" (and no
        # score, kickoff or status: the scores path is unchanged). The odds writers read it
        # (score_orientation.provider_reversed / provider_mismatch). Reassigned only when it changes (a same-pair row
        # without the key is not touched here). The re-key branch's MISMATCH re-keys nothing: the key keeps describing
        # the id the row still carries (addendum 297 C, item 15), so it is not written there.
        if not (rekey and verdict == MISMATCH):
            ext = with_orientation_key(match.external_ids, verdict)
            if ext is not None:
                match.external_ids = ext
        if verdict == MISMATCH:
            # addendum 298 A item 3 (law 2): the warning says what was written; the re-key branch writes no key
            log.warning("sync_matches(%s): %s id %s REFUSED for match %s — the listing's teams %s/%s are neither the "
                        "stored pair %s/%s nor its reverse; scores, kickoff and status untouched; %s", comp.code,
                        nm.source, nm.source_id, match.id, home_id, away_id, match.home_team_id, match.away_team_id,
                        "provider_orientation unchanged (re-key branch)" if rekey else
                        "provider_orientation mismatch written")
            result.teams_mismatch_refused.append(match.id)
            result.skipped += 1
            return None
        if verdict == REVERSED:
            log.warning("sync_matches(%s): %s id %s lists match %s with home/away REVERSED; scores written by team, "
                        "the stored orientation kept", comp.code, nm.source, nm.source_id, match.id)
            result.orientation_reversed.append(match.id)
            return replace(nm, **values)
        return nm

    @staticmethod
    def _apply_match_updates(match: Match, nm: NormalizedMatch) -> None:
        served_state = nm.source in SERVED_STATE_SOURCES       # addendum 288 item 5(b): the row as served (tennis)
        match.status = nm.status
        if nm.status_raw or served_state:  # never blank a stored code with an absent one (the served state excepted)
            match.status_raw = nm.status_raw
        # Correct the season if the adapter now reports a different one. This
        # matters for re-syncs that fix a previously mis-stamped season (e.g.
        # the single-year-tournament fix: "2026/27" → "2026"). Guard against
        # blanking it if the adapter returns an empty season.
        if nm.season and nm.season != match.season:
            match.season = nm.season
        match.matchday = nm.matchday or match.matchday
        match.stage = nm.stage or match.stage
        match.utc_date = nm.utc_date
        # Only overwrite scores when present (don't blank a finished match)
        if nm.home_score is not None:
            match.home_score = nm.home_score
        if nm.away_score is not None:
            match.away_score = nm.away_score
        if nm.home_score_ht is not None:
            match.home_score_ht = nm.home_score_ht
        if nm.away_score_ht is not None:
            match.away_score_ht = nm.away_score_ht
        if nm.home_score_90 is not None:
            match.home_score_90 = nm.home_score_90
        if nm.away_score_90 is not None:
            match.away_score_90 = nm.away_score_90
        if nm.full_time_result is not None or served_state:
            # SERVED_STATE_SOURCES: an incoming unsettled or changed result replaces the stored one, None included
            # (addendum 288 item 5(b); 287 item 2(1)): a retracted settlement never keeps its old winner
            match.full_time_result = nm.full_time_result
        # ARCHITECT 2026-11-07, addendum 286 item 4(c): "on the update path, an incoming SETTLED_SCALAR clears
        # full_time_result explicitly — a SETTLED_SCALAR row carries no winner, ever" (a FINISHED row corrected to a
        # scalar settlement). Keyed on the incoming status, which only kalshi_tennis emits: every other source's update
        # keeps the never-blank rule above unchanged.
        if nm.status == MatchStatus.SETTLED_SCALAR:
            match.full_time_result = None
        if nm.referee:
            match.referee = nm.referee

    @staticmethod
    def _rekey_candidate(nm: NormalizedMatch, home_id: int, away_id: int, cache: dict):
        """(match | None, refusal | None) under the natural key (REKEY_SOURCES).
        (None, None) = no live stored row holds the natural key: a genuinely new
        game, created by the caller. A match that cannot be re-keyed is a refusal,
        never a creation (ARCHITECT 2026-10-05, second re-key)."""
        from datetime import timedelta

        from src.db.schema import MatchStatus
        from src.ingestion.placeholder import placeholder_resolved

        win = timedelta(hours=REKEY_WINDOW_H)
        placeholder_window = bool(cache.get("__placeholder_window__"))
        listed = cache["__listed__"]
        claimed = cache.setdefault("__claimed__", set())
        retired = (MatchStatus.CANCELLED, MatchStatus.STALE_ORPHAN)

        def sid_of(m):
            return (m.external_ids or {}).get(nm.source)

        # #906 review (Codex, the re-key guards): "still listed" and "already claimed" are the row's own season's
        # (listed and claimed hold (id, season) pairs), the same scope as the indexes above them (addendum 310 3(c))
        def blocked(m):
            sid = sid_of(m)
            key = (str(sid), season_year(m.season))
            if sid and key in listed:
                return f"its id {sid} is still in this listing (the provider lists both {sid} and {nm.source_id})"
            if sid and key in claimed:
                return f"it was already re-keyed from {sid} by another listing in this run"
            return None

        def claim(m):
            sid = sid_of(m)
            if sid:
                claimed.add((str(sid), season_year(m.season)))
            return m, None

        # an id the provider used before for a stored row: that row, by its own history
        # addendum 310 item 3(c): the history and the natural-key index are the listing's season's only
        season = season_year(nm.season)
        # addendum 312 item 1: a row whose season_year is None is "refused and counted, never matched, never created".
        # A live row of no season year that would be this listing's re-key target (the id in its history, or the
        # natural key within the windows below) cannot be told from this season's game: the listing is refused, not
        # twinned beside it (#906 review)
        def season_unknown(rows, what):
            return None, (f"{SEASON_UNKNOWN_REKEY}stored row(s) {sorted(m.id for m in rows)} of no season year hold "
                          f"{what} (addendum 312 item 1, law 4)")

        unknown = [m for m in cache.get("__prev__", {}).get((str(nm.source_id), None), []) if m.status not in retired]
        if unknown:
            return season_unknown(unknown, f"{nm.source_id} in their history")
        back = [m for m in cache.get("__prev__", {}).get((str(nm.source_id), season), []) if m.status not in retired]
        if len(back) == 1:
            why = blocked(back[0])
            return (None, f"row {back[0].id} carries {nm.source_id} in its history but {why}") if why \
                else claim(back[0])
        if len(back) > 1:
            return None, f"{len(back)} stored rows carry {nm.source_id} in their history ({[m.id for m in back]})"

        def twelve_hours(m):
            return abs(m.utc_date - nm.utc_date) <= win

        def placeholder_row(m):
            # NCAA: a SCHEDULED row at the placeholder kickoff, resolved by a real kickoff within 24h of it
            return m.status == MatchStatus.SCHEDULED and placeholder_resolved(m.utc_date, nm.utc_date)

        def near(rows, holds):
            return [m for m in rows if m.status not in retired and m.utc_date is not None
                    and nm.utc_date is not None and holds(m)]

        # #1132 (ARCHITECT 2026-11-30, addendum 601 item 5; 2026-12-03, addendum 638 item 4(b)). Q2, verbatim: "(P,P)
        # ONLY. A named side ties a listing to one game; the (X,P) re-key stays as ruled." Q3, verbatim: "BOTH PASSES.
        # A listing that names the placeholder on both sides names no team, so it is no natural key in either window.
        # This adds one refusal to the 12-hour rule and to the placeholder window; the order of the two passes (33 item
        # 1) stands." Q4: an id in a stored row's own history is read before the natural key, as today (above). Q5:
        # "The refused listing is counted and named on each run's console" (rekey_refused; the caller's warning names
        # its id); the stored row is untouched. P is the provider's TBD team by its own id (addendum 500 Q2), through
        # the shared definition. The college competition only (the placeholder window's set, as the placeholder fill's,
        # 527 item 2 answer 2): #1132 is the college finding and no ruling names the NFL, whose 12-hour pass reads
        # as on main (named on the PR for the architect). A row created earlier in this run has no id yet (no
        # autoflush): it is named as such, never sorted against a stored id.
        from src.ingestion.placeholder import is_placeholder_team

        pp = placeholder_window and is_placeholder_team(nm.home_team_source_id) \
            and is_placeholder_team(nm.away_team_source_id)

        def decide(same, swapped, what):
            if pp:
                rows = list({id(m): m for m in same + swapped}.values())
                named = ", ".join(str(m.id) if m.id is not None else "a row created in this run" for m in rows)
                return None, (f"it names the placeholder team on both sides, so it is no natural key{what}: row(s) "
                              f"{named} not claimed (#1132, addendum 601 item 5 Q2/Q3)")
            if len(same) > 1:
                return None, f"{len(same)} stored rows match its natural key{what} (ambiguous: {[m.id for m in same]})"
            if same:
                why = blocked(same[0])
                return (None, f"stored row {same[0].id} holds its natural key{what} but {why} — not created") \
                    if why else claim(same[0])
            return None, f"stored row(s) {[m.id for m in swapped]} hold the pair home/away SWAPPED{what}"

        pairs = cache["__pairs__"]
        unknown = near(pairs.get((None, home_id, away_id), []) + pairs.get((None, away_id, home_id), []),
                       lambda m: twelve_hours(m) or (placeholder_window and placeholder_row(m)))
        if unknown:
            return season_unknown(unknown, "its natural key")
        same = near(pairs.get((season, home_id, away_id), []), twelve_hours)
        swapped = near(pairs.get((season, away_id, home_id), []), twelve_hours)
        if same or swapped:
            return decide(same, swapped, "")
        # AMENDED (ARCHITECT 2026-10-09, addendum 33 item 1): "The placeholder window is consulted only where the
        # 12-hour rule would create a row: no candidate within 12 hours, same pair or swapped. It never takes a
        # match away from the 12-hour rule. There the same refusals apply among placeholder rows: the stored id
        # still in the listing, a row already claimed in the run, more than one placeholder candidate, the pair
        # swapped."
        if placeholder_window:
            same = near(pairs.get((season, home_id, away_id), []), placeholder_row)
            swapped = near(pairs.get((season, away_id, home_id), []), placeholder_row)
            if same or swapped:
                return decide(same, swapped, " (placeholder window)")
        return None, None

    @staticmethod
    def _nfl_members(s: Session, comp: Competition) -> frozenset:
        """Addendum 500 Q9: "in the college competition, a listing either of whose teams holds a membership of the NFL
        competition is refused". The team ids holding a competition_teams row of the NFL competition (code "NFL", the
        college competition's sport), in ANY season: Q9 names no season. For any competition but the college one
        ("NCAA") the set is empty and no query runs. One query; sync_matches reads it once per run."""
        if comp.code != "NCAA":
            return frozenset()
        return frozenset(s.execute(
            select(CompetitionTeam.team_id)
            .join(Competition, Competition.id == CompetitionTeam.competition_id)
            .where(Competition.sport == comp.sport, Competition.code == "NFL")).scalars())

    @staticmethod
    def _match_cache_for(s: Session, comp: Competition, source: str) -> dict:
        """The prefetch cache for a caller that passed none (sync_matches always passes its own): the competition's
        rows (the sport's for a SPORT_WIDE_SOURCES source, #569), keyed as sync_matches keys them. Replaces the
        source-id-only full scan (_find_match_by_source), which found a provider id in ANY season (addendum 310 item
        3(a), #902)."""
        scope = (Match.sport == comp.sport) if source in SPORT_WIDE_SOURCES else (Match.competition_id == comp.id)
        return match_cache(s.execute(select(Match).where(scope)).scalars(), source)

    @staticmethod
    def _same_season_row(nm: NormalizedMatch, cache: dict) -> Match | None:
        """The stored row carrying the listing's provider id IN THE LISTING'S SEASON (addendum 310 item 3(a)), or None.
        A SPORT_WIDE_SOURCES id: the row carrying it, whatever its season (unchanged, #569). A listing whose season is
        unknown finds nothing (law 4)."""
        if nm.source in SPORT_WIDE_SOURCES:
            return cache.get(nm.source_id)
        if season_year(nm.season) is None:
            return None
        return cache.get(_cache_key(nm.source, nm.source_id, nm.season))

    def _match_by_source(self, s: Session, nm: NormalizedMatch, comp: Competition, result: SyncResult,
                         cache: dict, count_skip: bool = True) -> tuple[Match | None, bool]:
        """(the stored row of the listing's season carrying its provider id, or None; refused). THE PROVIDER ID IS
        THE SEASON'S (ARCHITECT 2026-11-09, addendum 310 item 3(a)-(b), #902): for every source that is not
        SPORT_WIDE the lookup is scoped to the competition (the cache's rows) AND the listing's own season, compared by
        season_year on both sides (addendum 312 item 1). A stored row of ANOTHER season carrying the id is never
        touched; the listing goes on to the re-key fallback (its own season's) or creates its own row, and only that
        creation is counted (_collision_held, addendum 312 item 2). Where the season cannot be compared nothing is
        written (neither an update nor a new row): a listing whose season_year is None (it cannot be scoped to one), or
        one whose season finds no row while a row whose season_year is None carries the id. Refused, counted in
        `skipped`, listed on result.provider_id_season_unknown (law 4). A SPORT_WIDE_SOURCES id is unchanged (#569)."""
        if nm.source in SPORT_WIDE_SOURCES:
            return cache.get(nm.source_id), False
        listed = season_year(nm.season)
        match = self._same_season_row(nm, cache)
        others = [m for m in cache.get("__by_sid__", {}).get(str(nm.source_id), []) if m is not match]
        unknown = [m for m in others if season_year(m.season) is None]
        if listed is None or (match is None and unknown):
            log.warning("sync_matches(%s): %s id %s REFUSED — %s; stored row(s) carrying the id: %s; nothing written "
                        "(addendum 310 item 3(a), law 4)", comp.code, nm.source, nm.source_id,
                        "the listing names no season" if listed is None else "a stored row's season is unknown",
                        [m.id for m in others] or "none")
            result.provider_id_season_unknown.append(str(nm.source_id))
            if count_skip:          # the unknown-team branch has counted its own skip (Codex on #906)
                result.skipped += 1
            return None, True
        return match, False

    @staticmethod
    def _count_no_year_beside(nm: NormalizedMatch, comp: Competition, result: SyncResult, cache: dict,
                              match: Match) -> None:
        """ARCHITECT 2026-11-09 16:05 ET, addendum 313 item 1(4), verbatim: "the listing's own-season row is matched
        and updated; the no-year row is never matched and never touched; it IS counted under
        `provider_id_season_unknown` so the line is visible when N > 0." Called only AFTER the own-season row's update
        succeeded (#912 review: a listing refused later, by an unknown team or a pair that is neither the stored one
        nor its reverse, is not counted). Not a refusal: no skip is counted. A SPORT_WIDE_SOURCES id: nothing."""
        if nm.source in SPORT_WIDE_SOURCES or not nm.source_id:
            return
        unknown = [m for m in cache.get("__by_sid__", {}).get(str(nm.source_id), [])
                   if m is not match and season_year(m.season) is None]
        if unknown:
            log.warning("sync_matches(%s): %s id %s also carried by stored row(s) %s of no season year — never matched, "
                        "never touched; the listing's own-season row %s was updated (addendum 313 item 1(4))",
                        comp.code, nm.source, nm.source_id, [m.id for m in unknown], match.id)
            result.provider_id_season_unknown.append(str(nm.source_id))

    @staticmethod
    def _collision_held(s: Session, nm: NormalizedMatch, cache: dict) -> list[tuple]:
        """The stored rows of OTHER seasons carrying the listing's provider id, as ((stored id, its season), ...), read
        when the listing is about to CREATE its own row (ARCHITECT 2026-11-09, addendum 312 item 2: "`provider_id_
        collision N` is the number of NEW rows this run created because the listed id was held only by a row of
        another season"). Empty for a SPORT_WIDE_SOURCES id (#569) and when no other season holds the id."""
        if nm.source in SPORT_WIDE_SOURCES or not nm.source_id:
            return []
        listed = season_year(nm.season)
        held = [m for m in cache.get("__by_sid__", {}).get(str(nm.source_id), [])
                if season_year(m.season) not in (None, listed)]
        if any(m.id is None for m in held):
            s.flush()              # a row created earlier in this run (autoflush=False): the receipt names its id
        return [(m.id, m.season) for m in held]

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_competition(s: Session, code: str) -> Competition | None:
        return s.execute(select(Competition).where(Competition.code == code)).scalar_one_or_none()

    # ------------------------------------------------------------------
    # Match stats
    # ------------------------------------------------------------------

    def persist_match_stats(
        self,
        s: Session,
        match_id: int,
        stats_list: list[NormalizedMatchStats],
        source: str,
    ) -> int:
        """
        Write per-team stats for a match. Upserts on (match_id, team_id).
        Returns the number of stats rows written/updated.
        """
        written = 0
        match = s.get(Match, match_id)
        if not match:
            log.warning("Match %d not found; skipping stats.", match_id)
            return 0

        for ns in stats_list:
            # Resolve team via its external source id
            team = self._find_team_by_source(s, match.sport, source, ns.team_source_id)
            if not team:
                log.warning(
                    "Stats for unknown team (source=%s source_id=%s); skipping.",
                    source, ns.team_source_id,
                )
                continue

            # Find existing stats row for this match/team
            existing = s.execute(
                select(MatchStats).where(
                    MatchStats.match_id == match_id,
                    MatchStats.team_id == team.id,
                )
            ).scalar_one_or_none()

            if existing:
                # Overwrite known fields; merge extra_stats
                for col in (
                    "shots", "shots_on_target", "possession_pct", "corners",
                    "fouls", "yellow_cards", "red_cards", "xg",
                ):
                    val = getattr(ns, col)
                    if val is not None:
                        setattr(existing, col, val)
                merged = dict(existing.extra_stats or {})
                merged.update(ns.extra_stats or {})
                existing.extra_stats = merged
            else:
                s.add(MatchStats(
                    match_id=match_id,
                    team_id=team.id,
                    shots=ns.shots,
                    shots_on_target=ns.shots_on_target,
                    possession_pct=ns.possession_pct,
                    corners=ns.corners,
                    fouls=ns.fouls,
                    yellow_cards=ns.yellow_cards,
                    red_cards=ns.red_cards,
                    xg=ns.xg,
                    extra_stats=ns.extra_stats or {},
                ))
            written += 1
        return written

    def sync_match_stats(
        self,
        competition_code: str,
        season: str | None = None,
        limit: int | None = None,
    ) -> SyncResult:
        """
        Fetch per-team match stats from this adapter for finished matches
        in the given competition+season. Only fetches stats for matches that
        already have a source_id from this adapter (i.e. that have been
        loaded via this source). Useful for stats-enrichment runs.

        `limit` caps the number of fixtures hit — important on the API-Football
        free tier (100 req/day).
        """
        result = SyncResult()
        with session_scope() as s:
            comp = self._get_competition(s, competition_code)
            if not comp:
                log.warning("Competition %s not in DB.", competition_code)
                return result

            # Find finished matches in this competition/season that have a
            # source_id from this adapter AND don't yet have stats in DB.
            stmt = select(Match).where(
                Match.competition_id == comp.id,
                Match.status == MatchStatus.FINISHED,
            )
            if season:
                stmt = stmt.where(Match.season == season)

            candidates: list[Match] = []
            for match in s.execute(stmt).scalars():
                source_id = (match.external_ids or {}).get(self.source)
                if not source_id:
                    continue
                # Skip if we already have stats from any source
                existing = s.execute(
                    select(MatchStats).where(MatchStats.match_id == match.id)
                ).first()
                if existing:
                    continue
                candidates.append(match)

            if limit:
                candidates = candidates[:limit]

            log.info(
                "sync_match_stats: %d matches to enrich (competition=%s, season=%s)",
                len(candidates), competition_code, season,
            )

            for match in candidates:
                source_id = match.external_ids[self.source]
                try:
                    stats_list = self.adapter.get_match_stats(source_id)
                except Exception as e:
                    log.warning("Stats fetch failed for match %d (%s): %s", match.id, source_id, e)
                    result.skipped += 1
                    continue
                if not stats_list:
                    result.skipped += 1
                    continue
                written = self.persist_match_stats(s, match.id, stats_list, self.source)
                if written:
                    result.created += 1
                else:
                    result.skipped += 1
        log.info("sync_match_stats(%s): %s", competition_code, result)
        return result

    def sync_odds(
        self,
        competition_code: str,
        season: str | None = None,
        limit: int | None = None,
        upcoming_only: bool = True,
        match_ids: set[int] | None = None,
    ) -> SyncResult:
        """
        Pull bookmaker odds for fixtures from this adapter.

        match_ids (closing runs, ARCHITECT 2026-10-09 addendum 21 item 3 C3): when given, only these stored matches
        are priced ("a run prices the games it covers, not the whole league"). None = unchanged.

        upcoming_only=True (default) limits to SCHEDULED matches — odds for
        finished matches are still useful for backtesting but cost API budget
        we usually don't want to spend.

        #167 (ruled 2026-10-01): SNAPSHOT semantics, like the MLB and NFL
        paths. This path used to APPEND a full book set on every run (hourly
        from the window job) and dropped the totals/spread `line`. Now, per
        match with a non-empty fetch: this source's `odds` rows are REPLACED by
        the fresh set (a failed or empty fetch never wipes), `line` is stored,
        and the de-vigged 1X2 consensus is APPENDED to `odds_snapshots`
        (source = this adapter's source) so the capture history lives where
        history belongs. Readers take the last pre-kickoff session
        (src/walters/close.py), so legacy accumulated rows grade correctly too.

        THE PRICE BELONGS TO THE TEAM (ARCHITECT 2026-11-08, addendum 295 item 5(b), #885): the odds payload carries no
        team ids, so a row whose external_ids["provider_orientation"] is "reversed" (written by the upsert, item 5(a))
        stores the provider's HOME selection as AWAY and the mirror; DRAW / OVER / UNDER as served; the devig follows
        the stored rows. Each such row's id is listed in result.orientation_swapped.

        ADDENDUM 297 C(ii): a row whose key reads "mismatch" is REFUSED: never fetched, no odds row or snapshot written,
        its stored prices as they were (law 4); its id is listed in result.orientation_mismatch_unpriced (not counted in
        `skipped`, which stays the failed or empty fetches).
        """
        from datetime import datetime
        from src.db.schema import Odds, OddsSnapshot
        from src.ingestion.score_orientation import provider_mismatch, provider_reversed, selection_by_team
        from src.walters.close import close_1x2, outcomes_for, priced

        result = SyncResult()
        with session_scope() as s:
            comp = self._get_competition(s, competition_code)
            if not comp:
                log.warning("Competition %s not in DB.", competition_code)
                if match_ids:
                    # addendum 502 Q7: a named game is never silent, the competition missing included
                    result.odds_not_read["competition not in the DB"] = sorted(match_ids)
                return result

            stmt = select(Match).where(Match.competition_id == comp.id)
            if season:
                stmt = stmt.where(Match.season == season)
            if upcoming_only:
                stmt = stmt.where(
                    Match.status == MatchStatus.SCHEDULED,
                    Match.utc_date >= utc_now_naive(),
                )
            # #387 (ARCHITECT addendum 31 item 1, AMENDED by addendum 33 item 2):
            # "A named game is never dropped by the limit. With --match-ids every
            # named game is priced and --limit does not apply. The order is
            # kickoff, then id, in both modes." Until #402 the limit (CLI default
            # 20) cut a named list, silently.
            stmt = stmt.order_by(Match.utc_date, Match.id)
            candidates: list[Match] = []
            seen: set[int] = set()
            for match in s.execute(stmt).scalars():
                seen.add(match.id)
                source_id = (match.external_ids or {}).get(self.source)
                if not source_id:
                    # addendum 502 Q7: counted (league mode: every such match, dropped before the limit; with
                    # match_ids: the named ones only)
                    if match_ids is None or match.id in match_ids:
                        result.odds_not_read.setdefault("no provider id", []).append(match.id)
                    continue
                candidates.append(match)

            if match_ids is not None:
                candidates = [m for m in candidates if m.id in match_ids]
                # addendum 502 Q7: a named id the filter above left out, classified by one read of its stored row
                for mid in sorted(set(match_ids) - seen):
                    row = s.get(Match, mid)
                    if row is None:
                        why = "not stored"
                    elif row.competition_id != comp.id:
                        why = "other competition"
                    elif season and row.season != season:
                        why = "other season"
                    elif upcoming_only and row.status != MatchStatus.SCHEDULED:
                        why = "not scheduled"
                    elif upcoming_only and (row.utc_date is None or row.utc_date < utc_now_naive()):
                        why = "kickoff passed"
                    else:
                        why = "not a candidate"          # unreachable by the filter above; never silent if it is
                    result.odds_not_read.setdefault(why, []).append(mid)
            elif limit:
                candidates = candidates[:limit]

            log.info("sync_odds: %d matches (competition=%s, season=%s)",
                     len(candidates), competition_code, season)

            for match in candidates:
                source_id = match.external_ids[self.source]
                if provider_mismatch(match.external_ids):
                    # ADDENDUM 297 C(ii): the provider's last listing of this id named neither our pair nor its
                    # reverse, so no side of its price is known to be ours: not priced, the stored prices untouched
                    result.orientation_mismatch_unpriced.append(match.id)
                    continue
                try:
                    odds_list = self.adapter.list_odds(source_id)
                except Exception as e:
                    log.warning("Odds fetch failed for match %d: %s", match.id, e)
                    result.skipped += 1
                    continue
                if not odds_list:
                    result.skipped += 1
                    continue
                s.query(Odds).filter(Odds.match_id == match.id,
                                     Odds.source == self.source).delete()
                # THE PRICE BELONGS TO THE TEAM (addendum 295 item 5(b), #885): a row the upsert lists as reversed
                # takes the provider's HOME price as OUR AWAY selection (and the mirror); the devig below reads the
                # rows as stored, so the 1X2 snapshot follows the stored orientation (a draw price stays the draw)
                swap = provider_reversed(match.external_ids)
                if swap:
                    result.orientation_swapped.append(match.id)
                fresh = []
                for no in odds_list:
                    o = Odds(
                        match_id=match.id,
                        bookmaker=no.bookmaker,
                        market=no.market,
                        selection=selection_by_team(no.selection, swap),
                        price_decimal=no.price_decimal,
                        line=no.line,
                        captured_at=no.captured_at,
                        source=self.source,
                    )
                    o.source_updated_at = getattr(no, "source_updated_at", None)   # the provider's own time (#615)
                    s.add(o)
                    fresh.append(o)
                cl = close_1x2(fresh, None, outcomes_for(match.sport))   # #207: complete books only
                snap_rows = []
                if priced(cl):
                    stamp = cl["captured_at"]
                    for sel, prob in cl["fair"].items():
                        sn = OddsSnapshot(match_id=match.id, market="1X2", selection=sel,
                                          devig_prob=prob, line=None, n_books=cl["books"],
                                          captured_at=stamp, source=self.source)
                        s.add(sn)
                        snap_rows.append(sn)
                _write_book_source_times(s, fresh, snap_rows, cl)
                result.created += 1
        log.info("sync_odds(%s): %s", competition_code, result)
        return result

    def sync_injuries(
        self,
        competition_code: str,
        season: str,
    ) -> SyncResult:
        """
        Refresh the injuries table for every team in a competition+season.

        Costs 1 API request per team (so ~20 for the PL). Old rows for each
        team are deleted and replaced — we treat the upstream feed as source
        of truth and don't track injury history.
        """
        from datetime import datetime
        from src.db.schema import CompetitionTeam, Injury

        result, reads = SyncResult(), []
        with session_scope() as s:
            comp = self._get_competition(s, competition_code)
            if not comp:
                log.warning("Competition %s not in DB.", competition_code)
                result.failed_reads.append(f"competition {competition_code} not in DB")
                return result

            # Teams active in this competition/season
            teams_q = (
                select(Team)
                .join(CompetitionTeam, CompetitionTeam.team_id == Team.id)
                .where(
                    CompetitionTeam.competition_id == comp.id,
                    CompetitionTeam.season == season,
                )
            )
            teams = list(s.execute(teams_q).scalars())

            now = utc_now_naive()
            for team in teams:
                self._sync_injuries_for_team(s, team, season, now, result, reads)

        self._record_injuries(reads)             # after the commit, never fatal (addendum 762 item 3(g))
        log.info("sync_injuries(%s): %s", competition_code, result)
        return result

    def sync_injuries_for_teams(
        self,
        team_ids: list[int],
        season: str,
    ) -> SyncResult:
        """
        Targeted version: refresh injuries for specific teams only.
        Used by the per-match refresh button — when only 2 teams are
        playing, hitting the API for all 20 PL teams is wasteful.
        """
        from datetime import datetime
        result, reads = SyncResult(), []
        if not team_ids:
            return result
        with session_scope() as s:
            teams = list(s.execute(
                select(Team).where(Team.id.in_(team_ids))
            ).scalars())
            for tid in sorted(set(team_ids) - {t.id for t in teams}):
                result.failed_reads.append(f"team {tid}: not in DB, no read made")
            now = utc_now_naive()
            for team in teams:
                self._sync_injuries_for_team(s, team, season, now, result, reads)
        self._record_injuries(reads)             # after the commit, never fatal (addendum 762 item 3(g))
        log.info("sync_injuries_for_teams(%s): %s", team_ids, result)
        return result

    def _note_injuries_read(self, reads, team, source_id, status: str, entries=(), error=None) -> None:
        """One team's read for the availability record (addendum 762 item 3): only the soccer adapter keeps its raw
        answer (api_football.RawAnswer), so no other sport's read is noted. It never raises."""
        answer = getattr(self.adapter, "last_injuries_answer", None)
        if reads is None or self.source != "api_football" or answer is None:
            return
        try:
            from src.availability.soccer_injuries import TeamRead
            reads.append(TeamRead(team_id=team.id, source_team=str(source_id), answer=answer, status=status,
                                  entries=[dict(e) for e in entries], at=utc_now_naive(),
                                  error=f"{type(error).__name__}: {error}" if error is not None else None))
        except Exception as e:  # noqa: BLE001 - the sync's rows and exit never depend on the record
            log.warning("availability record: team %s not noted: %s", getattr(team, "id", None), type(e).__name__)

    def _record_injuries(self, reads) -> None:
        """THE HOOK (ARCHITECT 2026-12-23, addendum 762 item 3(g)), verbatim: "after the sync's commit, non-fatal, no
        provider call added, the sync's exit and --strict as they are." One plain line, printed before the command's
        own summary; whatever goes wrong here is that line's and the log's to say, never the sync's."""
        if not reads:
            return
        try:
            from src.availability import soccer_injuries
            line = soccer_injuries.record_reads(reads).line()
        except Exception as e:  # noqa: BLE001 - non-fatal, by the ruling
            log.warning("availability record: the injuries hook failed: %s", type(e).__name__)
            line = (f"  availability record (api_football_injuries): NOT RECORDED, the hook failed "
                    f"({type(e).__name__}); the injuries sync stands")
        try:
            print(line, flush=True)
        except Exception as e:  # noqa: BLE001 - a stream that cannot be written is not the sync's failure
            log.warning("availability record: its line could not be printed: %s", type(e).__name__)

    def _sync_injuries_for_team(
        self, s, team, season: str, now, result: SyncResult, reads: list | None = None,
    ) -> None:
        """Fetch and write injuries for a single team. Mutates `result`.

        Filters to *currently active* injuries: keep only the latest entry
        per player (adapter already dedupes), and drop entries whose fixture
        date is more than 14 days old (the player has presumably recovered
        and the API just hasn't dropped the historical record).
        """
        from datetime import datetime as _dt, timedelta as _td
        from src.db.schema import Injury

        source_id = (team.external_ids or {}).get(self.source)
        if not source_id:
            result.skipped += 1
            result.failed_reads.append(f"team {team.id} ({team.name}): no {self.source} id, no read made")
            return
        lookup_ready = bool(getattr(self.adapter, "look_up_positions", False))   # addendum 44 item 4 (NFL reads)
        if lookup_ready:
            from src.walters.player_positions import known_answers
            self.adapter.known_positions = known_answers(s, self.source)
        try:
            injuries = self.adapter.list_injuries(source_id, season)
        except Exception as e:
            log.warning("Injury fetch failed for team %d: %s", team.id, e)
            result.skipped += 1
            result.failed_reads.append(f"team {team.id} ({team.name}): fetch failed: {type(e).__name__}")
            self._note_injuries_read(reads, team, source_id, "failed", error=e)
            return
        if not injuries:              # addendum 40 item 4: the provider answered, with no entry (named, not failed)
            result.empty_answers.append(team.name)
        # A2 (addendum 23): the adapter's own record of a failed roster read (NFL: positions for qb_listed).
        # failed_reads only: a command's --strict reads it; counts and output stay as they were.
        rf = getattr(self.adapter, "last_roster_failure", None)
        if isinstance(rf, str) and rf:
            result.failed_reads.append(f"team {team.id} ({team.name}): {rf} (positions unresolved: qb_listed "
                                       "cannot see a QB)")
        look = getattr(self.adapter, "last_position_lookup", None) if lookup_ready else None
        if isinstance(look, dict):
            from src.walters.player_positions import keep_answers
            kept = keep_answers(s, self.source, look.get("new_answers") or [])
            agg = result.position_lookups
            for k in ("asked", "answered_position", "answered_none", "from_kept"):
                agg[k] = agg.get(k, 0) + int(look.get(k) or 0)
            agg["kept"] = agg.get("kept", 0) + kept
            for k in ("failed", "resolved_by_lookup"):
                agg.setdefault(k, []).extend(f"{team.name}: {x}" for x in look.get(k) or [])
            for f in look.get("failed") or []:  # "Under --strict a lookup that fails is a failed read"
                result.failed_reads.append(f"team {team.id} ({team.name}): position lookup failed: {f}")

        # Cutoff for "still active" — only keep injuries from the past 14 days
        # or fixtures still in the future. Injuries with no fixture_date keep
        # by default (defensive — we'd rather over-include than silently drop).
        STALE_INJURY_DAYS = 14
        cutoff = now - _td(days=STALE_INJURY_DAYS)

        # Wipe and replace this team's injuries
        s.query(Injury).filter(Injury.team_id == team.id).delete()
        kept = 0
        player_ids: list = []         # #458: (row, provider player id), written after the flush
        stored: list = []             # the entries the table is given, as the adapter returned them (762 item 3(a))
        for inj in injuries:
            pname = inj.get("player_name")
            if not pname or not str(pname).strip():
                result.skipped += 1
                continue

            # Filter stale — fixture-HISTORY feeds only (soccer). A
            # current-status feed (NFL, current_status=True) lists who is out
            # NOW; an old report date there means a long absence, not a
            # recovered player (QB audit, architect 2026-09-29).
            fixture_date_str = inj.get("fixture_date")
            if fixture_date_str and not inj.get("current_status"):
                try:
                    fdate = _dt.fromisoformat(fixture_date_str.replace("Z", "+00:00"))
                    # Make naive (drop tz) so we can compare to `now`, which is naive
                    fdate = fdate.replace(tzinfo=None)
                    if fdate < cutoff:
                        # Stale record — player is most likely back. Skip.
                        result.skipped += 1
                        continue
                except (ValueError, AttributeError):
                    pass  # keep on parse failure

            row = Injury(
                team_id=team.id,
                player_name=str(pname).strip(),
                player_position=inj.get("player_position"),
                reason=inj.get("reason"),
                type=inj.get("type"),
                fixture_source_id=inj.get("fixture_source_id"),
                source=self.source,
                refreshed_at=now,
            )
            s.add(row)
            if inj.get("player_source_id") is not None:
                player_ids.append((row, inj["player_source_id"]))
            stored.append(inj)
            result.created += 1
            kept += 1
        self._note_injuries_read(reads, team, source_id, "complete" if injuries else "empty", stored)
        # THE PROVIDER PLAYER ID (ARCHITECT 2026-10-17, addendum 112 item 10, #458): "key by provider player id,
        # name as display only". The column is unmapped (the ORDER LINE note): stored by guarded Core SQL after the
        # flush, a no-op until migrate_injury_player_source_id.py has run.
        if player_ids:
            from src.db.database import write_injury_player_ids
            s.flush()
            write_injury_player_ids(s, [(r.id, pid) for r, pid in player_ids])
        log.debug("team %d (%s): kept %d active injuries", team.id, team.name, kept)

    def sync_lineups(
        self,
        competition_code: str,
        season: str,
        limit: int = 30,
        on_log=None,
        only_match_id: int | None = None,
    ) -> SyncResult:
        """
        Pull lineups for upcoming matches in the given competition/season.

        Per-match logic:
          - If kickoff is within `CONFIRMED_LINEUP_WINDOW_MINUTES`, try to
            pull the confirmed lineup. If API has no data yet, fall back to projected.
          - Otherwise, build a projected lineup from each team's recent starters.

        If `only_match_id` is set, syncs that single match and ignores `limit`.
        Used by the per-match refresh button.

        result counts use a slight reinterpretation:
          - created  = projected lineups written
          - updated  = confirmed lineups written (overwrote projection)
          - skipped  = matches we couldn't process (no source_id, API error, etc.)
        """
        from datetime import datetime, timedelta
        from src.db.schema import Lineup

        CONFIRMED_LINEUP_WINDOW_MINUTES = 60  # API populates ~1hr pre-kickoff
        PROJECTED_LINEUP_LOOKAHEAD_DAYS = 7

        def _log(msg: str) -> None:
            log.info(msg)
            if on_log:
                on_log(msg)

        result = SyncResult()
        with session_scope() as s:
            comp = self._get_competition(s, competition_code)
            if not comp:
                _log(f"competition {competition_code} not in DB")
                return result

            now = utc_now_naive()
            window_end = now + timedelta(days=PROJECTED_LINEUP_LOOKAHEAD_DAYS)
            confirmed_cutoff = now + timedelta(minutes=CONFIRMED_LINEUP_WINDOW_MINUTES)

            match_q = (
                select(Match)
                .where(
                    Match.competition_id == comp.id,
                    Match.season == season,
                    Match.status == MatchStatus.SCHEDULED,
                    Match.utc_date >= now,
                    Match.utc_date <= window_end,
                )
                .order_by(Match.utc_date.asc())
                .limit(limit)
            )
            matches = list(s.execute(match_q).scalars())

            if only_match_id is not None:
                # Re-run with single-match filter, ignoring the window/limit.
                # A user manually refreshing wants to refresh THIS match even
                # if it's outside the default lookahead window.
                matches = list(s.execute(
                    select(Match).where(
                        Match.id == only_match_id,
                        Match.status == MatchStatus.SCHEDULED,
                    )
                ).scalars())

            if not matches:
                _log("no upcoming matches in window")
                return result

            _log(f"processing {len(matches)} upcoming matches")

            for match in matches:
                fixture_source_id = (match.external_ids or {}).get(self.source)
                if not fixture_source_id:
                    result.skipped += 1
                    continue

                kickoff_soon = match.utc_date <= confirmed_cutoff

                # Try confirmed lineup first if kickoff is close
                lineup_data: list[dict] = []
                lineup_kind = "projected"
                if kickoff_soon:
                    try:
                        lineup_data = self.adapter.list_lineup_confirmed(fixture_source_id)
                        if lineup_data:
                            lineup_kind = "confirmed"
                    except Exception as e:
                        _log(f"  ✗ confirmed lineup fetch failed for match {match.id}: {e}")

                # Fall back to projected
                if not lineup_data:
                    for team in (match.home_team, match.away_team):
                        if not team:
                            continue
                        team_source_id = (team.external_ids or {}).get(self.source)
                        if not team_source_id:
                            continue
                        try:
                            recent = self.adapter.list_recent_starters(
                                team_source_id, season, n=5
                            )
                            lineup_data.extend(recent)
                        except Exception as e:
                            _log(f"  ✗ projected lineup failed for team {team.id}: {e}")
                    lineup_kind = "projected"

                if not lineup_data:
                    result.skipped += 1
                    continue

                # Wipe old lineups for this match and re-insert
                s.query(Lineup).filter(Lineup.match_id == match.id).delete()
                # Resolve team_source_id → team_id: every provider id a row answers to, its own first, so a merged
                # row's recorded id never loses that side's lineup after the wipe above (#467, Codex on #465)
                from src.ingestion.team_merge import source_ids
                source_to_team_id: dict[str, int] = {}
                for team in (match.home_team, match.away_team):
                    if team is None:
                        continue
                    sid = (team.external_ids or {}).get(self.source)
                    if sid:
                        source_to_team_id[str(sid)] = team.id
                for team in (match.home_team, match.away_team):
                    if team is not None:
                        for sid in source_ids(team.external_ids, self.source):
                            source_to_team_id.setdefault(sid, team.id)

                written_this_match = 0
                for row in lineup_data:
                    team_id = source_to_team_id.get(row["team_source_id"])
                    if team_id is None:
                        continue
                    pname = row.get("player_name")
                    if not pname or not str(pname).strip():
                        # Skip malformed slots — Lineup.player_name is NOT NULL
                        continue
                    s.add(Lineup(
                        match_id=match.id,
                        team_id=team_id,
                        kind=lineup_kind,
                        formation=row.get("formation"),
                        is_starter=row.get("is_starter", True),
                        player_name=str(pname).strip(),
                        player_position=row.get("player_position"),
                        shirt_number=row.get("shirt_number"),
                        source=self.source,
                        refreshed_at=utc_now_naive(),
                    ))
                    written_this_match += 1

                if written_this_match > 0:
                    if lineup_kind == "confirmed":
                        result.updated += 1
                    else:
                        result.created += 1
                    _log(f"  ✓ match {match.id}: {lineup_kind} ({written_this_match} players)")
                else:
                    result.skipped += 1

        _log(f"sync_lineups: created={result.created} updated={result.updated} skipped={result.skipped}")
        return result

    # ------------------------------------------------------------------
    # Pitchers (Phase 5 — MLB starting pitchers)
    # ------------------------------------------------------------------

    def sync_pitchers(
        self,
        competition_code: str,
        season: str,
        limit: int = 30,
        on_log=None,
        only_match_id: int | None = None,
    ) -> SyncResult:
        """
        Pull probable starting pitchers for upcoming MLB games.

        Iterates SCHEDULED games for (competition, season), in chronological
        order, and asks the adapter for probable pitchers.

        DATE HANDLING — everything here runs on MLB's BUSINESS DATE, not UTC.
        MLB's schedule API interprets dates as local game dates, and a West
        Coast night game (e.g. 02:38 UTC) belongs to the PREVIOUS day's slate.
        Business date = UTC minus 8h: no MLB game starts between 00:00 and
        08:00 UTC, so the subtraction cleanly folds post-midnight-UTC starts
        back onto their real slate. Bucketing by raw UTC date used to query
        the API for the wrong day and only worked because merged batch results
        papered over it (log lines like "15/9 games" were the tell).

        confirmed vs projected is a SLATE distinction, not a countdown:
        a probable for a game on TODAY'S business date is "confirmed" (MLB
        day-of probables are effectively announcements), while future dates
        stay "projected". This replaces the old <=4h-to-first-pitch rule,
        which permanently branded West Coast games projected on any afternoon
        run and biased anything downstream that reads the label.

        Stores results as MatchParticipant rows with role="starting_pitcher",
        kind in {"projected", "confirmed"}. Idempotent on
        (match_id, team_id, role): re-running upgrades projected → confirmed
        as the slate day arrives.
        """
        def _log(msg: str) -> None:
            log.info(msg)
            if on_log:
                on_log(msg)

        if not hasattr(self.adapter, "get_probable_pitchers"):
            _log(f"Adapter {self.adapter.source_name} doesn't expose probable pitchers.")
            return SyncResult()

        result = SyncResult()
        from datetime import datetime, timedelta

        with session_scope() as s:
            comp = self._get_competition(s, competition_code)
            if not comp:
                _log(f"Competition {competition_code} not in DB.")
                return result

            now = utc_now_naive()
            horizon = now + timedelta(days=14)

            stmt = (
                select(Match)
                .where(
                    Match.competition_id == comp.id,
                    Match.season == season,
                    Match.status == MatchStatus.SCHEDULED,
                    Match.utc_date >= now,
                    Match.utc_date <= horizon,
                )
                .order_by(Match.utc_date.asc())
                .limit(limit)
            )
            matches = list(s.execute(stmt).scalars())
            if only_match_id is not None:
                matches = [m for m in matches if m.id == only_match_id]
                if not matches:
                    # Fallback: load even if outside the default horizon
                    matches = list(s.execute(
                        select(Match).where(
                            Match.id == only_match_id,
                            Match.status == MatchStatus.SCHEDULED,
                        )
                    ).scalars())
            _log(f"Found {len(matches)} upcoming games to check for pitchers.")

            # Group matches by MLB BUSINESS date (UTC - 8h), because that is
            # the calendar the schedule API speaks. One batch call per unique
            # date — far cheaper than per-match (~30 games on a day = 1 call
            # instead of 30).
            from collections import defaultdict

            def business_date(dt) -> str:
                return (dt - timedelta(hours=8)).strftime("%Y-%m-%d")

            matches_by_date: dict[str, list[Match]] = defaultdict(list)
            for m in matches:
                matches_by_date[business_date(m.utc_date)].append(m)

            # For each date, fetch probables once. Index by source_id for lookup.
            probables_by_source_id: dict[str, dict[str, dict]] = {}
            use_batch = hasattr(self.adapter, "get_probable_pitchers_for_date")
            if use_batch:
                for date_iso, group in matches_by_date.items():
                    try:
                        batch = self.adapter.get_probable_pitchers_for_date(date_iso)
                    except Exception as e:
                        _log(f"  ✗ batch fetch {date_iso}: {e}")
                        continue
                    probables_by_source_id.update(batch)
                    # Numerator and denominator are the SAME set: this run's
                    # upcoming games. The batch covers the whole date (started
                    # games too), so len(batch) printed "4/3" (ARCHITECT
                    # 2026-10-07). The batch holds only games WITH a probable,
                    # so it is shown apart as the date-wide probable count.
                    with_p = sum(
                        1 for g in group
                        if str((g.external_ids or {}).get(self.adapter.source_name)) in batch
                    )
                    _log(f"  ✓ {date_iso}: {with_p}/{len(group)} upcoming games "
                         f"with probable pitchers ({len(batch)} date-wide, started games included)")

            for m in matches:
                ext = m.external_ids or {}
                source_id = ext.get(self.adapter.source_name)
                if not source_id:
                    _log(f"  · match {m.id} ({m.utc_date:%a %d %b}): no {self.adapter.source_name} source_id")
                    result.skipped += 1
                    continue

                # Try batch result first, fall back to per-game call
                probable = probables_by_source_id.get(str(source_id))
                if probable is None and not use_batch:
                    try:
                        probable = self.adapter.get_probable_pitchers(source_id)
                    except Exception as e:
                        _log(f"  ✗ match {m.id}: {e}")
                        result.skipped += 1
                        continue

                if not probable:
                    result.skipped += 1
                    continue

                # Slate day determines confirmed vs projected: a probable on
                # the game's own business date is day-of information —
                # "confirmed" — regardless of how many hours to first pitch.
                # (The old <=4h rule made afternoon runs permanently brand
                # West Coast games projected.)
                kind = ("confirmed"
                        if business_date(m.utc_date) <= business_date(now)
                        else "projected")

                wrote_this_match = 0
                for side, info in probable.items():
                    team_id = m.home_team_id if side == "home" else m.away_team_id
                    player_id = info.get("player_id") or ""
                    name = info.get("name") or "Unknown"
                    if not name or name == "Unknown":
                        continue

                    # Upsert on (match_id, team_id, role)
                    existing = s.execute(
                        select(MatchParticipant).where(
                            MatchParticipant.match_id == m.id,
                            MatchParticipant.team_id == team_id,
                            MatchParticipant.role == "starting_pitcher",
                        )
                    ).scalar_one_or_none()

                    if existing:
                        existing.player_name = name
                        existing.player_source_id = player_id
                        existing.kind = kind
                        existing.refreshed_at = now
                        result.updated += 1
                    else:
                        s.add(MatchParticipant(
                            match_id=m.id,
                            team_id=team_id,
                            role="starting_pitcher",
                            kind=kind,
                            player_source_id=player_id,
                            player_name=name,
                            source=self.adapter.source_name,
                            refreshed_at=now,
                        ))
                        result.created += 1
                    wrote_this_match += 1

                if wrote_this_match:
                    _log(f"  ✓ match {m.id} ({m.utc_date:%a %d %b}): {kind} ({wrote_this_match} pitchers)")
                else:
                    _log(f"  · match {m.id} ({m.utc_date:%a %d %b}): probables returned but all were Unknown/empty")
                    result.skipped += 1

        _log(f"sync_pitchers: created={result.created} updated={result.updated} skipped={result.skipped}")
        return result

    # ------------------------------------------------------------------
    # Players (Phase 6a — player power ratings foundation)
    # ------------------------------------------------------------------

    def sync_players(
        self,
        competition_code: str,
        season: str,
        on_log=None,
    ) -> SyncResult:
        """
        For every team in (competition, season), pull the full squad and
        season-to-date stats. Upserts on (player_source_id) for Player rows
        and (player, team, season) for PlayerSeasonStats.

        Cost: 1-2 API requests per team (pagination), so ~30-40 calls for
        a full PL squad refresh. Cheap.
        """
        from datetime import datetime as _dt
        from src.db.schema import (
            CompetitionTeam, Player, PlayerSeasonStats,
        )

        def _log(msg: str) -> None:
            log.info(msg)
            if on_log:
                on_log(msg)

        if not hasattr(self.adapter, "list_players"):
            _log(f"Adapter {self.source} doesn't expose list_players.")
            return SyncResult()

        result = SyncResult()
        with session_scope() as s:
            comp = self._get_competition(s, competition_code)
            if not comp:
                _log(f"Competition {competition_code} not in DB.")
                return result

            teams_q = (
                select(Team)
                .join(CompetitionTeam, CompetitionTeam.team_id == Team.id)
                .where(
                    CompetitionTeam.competition_id == comp.id,
                    CompetitionTeam.season == season,
                )
            )
            teams = list(s.execute(teams_q).scalars())
            _log(f"Will fetch players for {len(teams)} teams ({competition_code} {season}).")

            now = utc_now_naive()
            for team in teams:
                team_source_id = (team.external_ids or {}).get(self.source)
                if not team_source_id:
                    _log(f"  ✗ {team.name}: no source_id, skipping")
                    result.skipped += 1
                    continue

                try:
                    players = self.adapter.list_players(team_source_id, season)
                except Exception as e:
                    _log(f"  ✗ {team.name}: {e}")
                    result.skipped += 1
                    continue

                written_this_team = 0
                for entry in players:
                    sid = entry.get("source_id")
                    name = entry.get("name")
                    if not sid or not name:
                        continue

                    # Find existing player by (sport, source_id)
                    existing_player = s.execute(
                        select(Player).where(
                            Player.sport == Sport.SOCCER,
                            Player.external_ids[self.source].as_string() == sid,
                        )
                    ).scalar_one_or_none()

                    # Fallback: SQLite JSON operator doesn't always behave —
                    # do a Python-side filter when above fails to find. Cheap
                    # for the volume we're at.
                    if existing_player is None:
                        candidates = s.execute(
                            select(Player).where(
                                Player.sport == Sport.SOCCER,
                                Player.name == name,
                            )
                        ).scalars()
                        for cand in candidates:
                            if (cand.external_ids or {}).get(self.source) == sid:
                                existing_player = cand
                                break

                    # Parse DOB
                    dob = None
                    dob_str = entry.get("date_of_birth")
                    if dob_str:
                        try:
                            dob = _dt.strptime(dob_str, "%Y-%m-%d")
                        except ValueError:
                            dob = None

                    if existing_player is None:
                        existing_player = Player(
                            sport=Sport.SOCCER,
                            name=name,
                            position=entry.get("position"),
                            date_of_birth=dob,
                            nationality=entry.get("nationality"),
                            team_id=team.id,
                            external_ids={self.source: sid},
                        )
                        s.add(existing_player)
                        s.flush()
                        result.created += 1
                    else:
                        existing_player.name = name
                        existing_player.position = entry.get("position") or existing_player.position
                        if dob and not existing_player.date_of_birth:
                            existing_player.date_of_birth = dob
                        existing_player.nationality = (
                            entry.get("nationality") or existing_player.nationality
                        )
                        # Track current team
                        existing_player.team_id = team.id
                        ext = dict(existing_player.external_ids or {})
                        ext[self.source] = sid
                        existing_player.external_ids = ext

                    # Upsert season stats
                    stats = entry.get("stats") or {}
                    pass_accuracy = entry.get("pass_accuracy")
                    existing_stats = s.execute(
                        select(PlayerSeasonStats).where(
                            PlayerSeasonStats.player_id == existing_player.id,
                            PlayerSeasonStats.team_id == team.id,
                            PlayerSeasonStats.season == season,
                        )
                    ).scalar_one_or_none()

                    if existing_stats:
                        # Replace counters with latest snapshot
                        for k, v in stats.items():
                            if hasattr(existing_stats, k):
                                setattr(existing_stats, k, v)
                        existing_stats.pass_accuracy = pass_accuracy
                        existing_stats.rating_avg = entry.get("rating_avg")
                        existing_stats.refreshed_at = now
                        # Recompute clean_sheets later if needed; API doesn't expose
                    else:
                        s.add(PlayerSeasonStats(
                            player_id=existing_player.id,
                            team_id=team.id,
                            season=season,
                            competition_code=None,
                            **{k: v for k, v in stats.items()
                               if k != "clean_sheets"},  # clean_sheets default 0/None already
                            pass_accuracy=pass_accuracy,
                            rating_avg=entry.get("rating_avg"),
                            source=self.source,
                            refreshed_at=now,
                        ))
                    written_this_team += 1

                if written_this_team:
                    _log(f"  ✓ {team.name}: {written_this_team} players")
                    result.updated += 1
                else:
                    result.skipped += 1

        _log(f"sync_players: created={result.created} updated={result.updated} skipped={result.skipped}")
        return result

    # ------------------------------------------------------------------
    # MLB odds (via API-Baseball — complement to MLB Stats API)
    # ------------------------------------------------------------------

    def sync_odds_mlb(
        self,
        season: int,
        days_ahead: int = 7,  # kept for signature compat; ignored
        on_log=None,
    ) -> SyncResult:
        """
        Pull MLB odds from API-Baseball and write them as Odds rows tagged
        source='api_baseball'.

        Uses the league/season-windowed /odds endpoint which returns all
        currently-available pre-match odds in one paginated walk. API-Baseball
        publishes odds 1-7 days before game time, so this naturally covers
        a week of upcoming fixtures.

        Doesn't touch matches/scores — those come from MLB Stats API. We
        only match odds to existing Match rows by (date, team names).

        API budget: typically 2-8 paginated requests total (not per-day).
        `days_ahead` is accepted but ignored, kept in the signature for
        backwards-compat with callers.

        Returns SyncResult with counts; logs unmatched events.
        """
        from datetime import datetime
        from src.adapters.api_baseball import APIBaseballClient, APIBaseballError
        from src.db.schema import Match, MatchStatus, Odds, Sport
        from src.ingestion.match_lookup import find_match

        def _log(msg: str) -> None:
            log.info(msg)
            if on_log:
                on_log(msg)

        client = APIBaseballClient.from_env()
        if client is None:
            _log("Skipping odds sync: no API_BASEBALL_KEY in env.")
            return SyncResult(no_book_odds_run="no_key")

        result = SyncResult()
        unmatched_events: list[str] = []

        # addendum 502 Q7: the whole games the client's odds reads dropped, by provider game id, once per game over
        # the run (the rollover's per-game read is a retry of the same game, never a second count), and a game some
        # read did return rows for is taken off at the end (it was read)
        client_reasons: set[str] = set()
        listed_gids: set = set()
        read_gids: set = set()

        def _not_read(read=()):
            read_gids.update(read)          # the provider game ids this read returned rows for
            for why, gids in (getattr(client, "last_dropped", None) or {}).items():
                client_reasons.add(why)
                bucket = result.odds_not_read.setdefault(why, [])
                for gid in gids:
                    if gid is not None:
                        if gid in listed_gids:
                            continue
                        listed_gids.add(gid)
                    bucket.append(gid)      # a None id cannot be matched across reads: counted per read

        def _not_read_final():
            for why in client_reasons:
                kept = [g for g in result.odds_not_read.get(why, []) if g is None or g not in read_gids]
                if kept:
                    result.odds_not_read[why] = kept
                else:
                    result.odds_not_read.pop(why, None)

        def _none(m, answer, game_id=None):
            result.no_book_odds.append({"match_id": m.id, "game": f"{m.away_team.name} @ {m.home_team.name}",
                                        "game_id": game_id, "answer": answer})

        try:
            odds_rows = client.list_odds_window(season=season)
        except APIBaseballError as e:
            _log(f"✗ odds fetch: {e}")
            return SyncResult(skipped=1, no_book_odds_run="window_failed")
        _not_read(ow.api_baseball_game_id for ow in odds_rows or ())

        if not odds_rows:
            _log(f"  · no odds returned for season {season} (window may be empty right now)")
            result.no_book_odds_run = "window_empty"
            return result

        _log(f"Pulled {len(odds_rows)} odds rows, "
             f"{client.requests_remaining} requests remaining")

        post_first_pitch = snapshots = 0
        with session_scope() as s:
            # Group by api_baseball_game_id so we delete-then-insert per game atomically
            by_game: dict[int, list] = {}
            for ow in odds_rows:
                by_game.setdefault(ow.api_baseball_game_id, []).append(ow)

            for game_id, rows in by_game.items():
                first = rows[0]
                match = find_match(
                    s, sport=Sport.MLB,
                    home_name=first.home_team,
                    away_name=first.away_team,
                    commence_time=first.commence_time,
                )
                if match is None:
                    unmatched_events.append(
                        f"{first.commence_time:%Y-%m-%d %H:%M} "
                        f"{first.home_team} vs {first.away_team}"
                    )
                    result.skipped += 1
                    continue

                stored = _mlb_store_odds(s, match, rows)
                if stored is None:
                    post_first_pitch += 1
                    result.odds_not_read.setdefault("started", []).append(match.id)     # addendum 502 Q7
                    continue
                if not stored[1]:            # stored, but no complete book: the fallback never asks it again
                    _none(match, "incomplete", game_id)
                result.created += stored[0]
                snapshots += stored[1]
                result.updated += 1

        _log(f"Matched {result.updated} games / "
             f"unmatched {len(unmatched_events)} · book-consensus snapshots {snapshots} · "
             f"post-first-pitch kept (pre-game session never replaced) {post_first_pitch}")
        if unmatched_events:
            for ev in unmatched_events[:5]:
                _log(f"    - {ev}")
            if len(unmatched_events) > 5:
                _log(f"    ... and {len(unmatched_events) - 5} more")

        # M11a (2026-08-25): UTC-rollover fallback. The bulk /odds window
        # omits games whose provider-side date hasn't arrived (confirmed:
        # every book_odds=0 export row ever crossed UTC midnight; the bulk
        # request has no date param to widen). For upcoming matches that
        # still have zero api_baseball odds, resolve their provider game id
        # via the per-date games listing and request odds per game. If the
        # per-game endpoint also returns nothing, the provider simply has
        # not published yet — logged either way; tonight's console is the
        # experiment.
        from datetime import timedelta, timezone
        from src.ingestion.match_lookup import normalize_team_name

        with session_scope() as s:
            now = utc_now_naive()
            missing = list(s.execute(
                select(Match).where(
                    Match.sport == Sport.MLB,
                    Match.status == MatchStatus.SCHEDULED,
                    Match.utc_date >= now,
                    Match.utc_date <= now + timedelta(hours=12),
                    ~Match.id.in_(
                        select(Odds.match_id).where(
                            Odds.source == "api_baseball")
                    ),
                )
            ).scalars())
            if missing:
                _log(f"  rollover fallback: {len(missing)} upcoming games "
                     f"with no odds — trying per-game requests…")
                dates = sorted({m.utc_date.strftime("%Y-%m-%d")
                                for m in missing})
                provider_games: list[dict] = []
                listing_failed: set[str] = set()
                for d in dates:
                    try:
                        provider_games.extend(
                            client.list_games_on_date(season=season,
                                                      date_str=d))
                    except APIBaseballError as e:
                        _log(f"    ✗ games listing {d}: {e}")
                        listing_failed.add(d)
                filled = 0
                claimed_gids: set[int] = set()
                for m in missing:
                    m_home = normalize_team_name(m.home_team.name)
                    m_away = normalize_team_name(m.away_team.name)
                    gid, gid_delta = None, None
                    for g in provider_games:
                        teams = g.get("teams") or {}
                        gh = normalize_team_name(
                            (teams.get("home") or {}).get("name") or "")
                        ga = normalize_team_name(
                            (teams.get("away") or {}).get("name") or "")
                        if gh != m_home or ga != m_away:
                            continue
                        # Patch (2026-08-25 evening): name-only matching let
                        # tomorrow's series game match tonight's provider id
                        # (game 179999 queried twice in the first live run).
                        # Require the provider's start time within 12h of
                        # our match so series neighbors can't cross-attach.
                        g_date = g.get("date")
                        # Doubleheader guard (2026-08-29): twin games sit
                        # ~6h apart, inside the 12h window — pick the
                        # NEAREST-time provider entry, and never let two of
                        # our matches claim the same provider id (first
                        # live doubleheader queried 180062 twice).
                        if g_date:
                            try:
                                g_dt = datetime.fromisoformat(
                                    g_date.replace("Z", "+00:00"))
                                if g_dt.tzinfo is not None:
                                    g_dt = g_dt.astimezone(
                                        timezone.utc).replace(tzinfo=None)
                                delta = abs((g_dt - m.utc_date).total_seconds())
                                if delta > 12 * 3600:
                                    continue
                            except ValueError:
                                continue
                        else:
                            delta = 0.0
                        if gid is None or delta < gid_delta:
                            gid, gid_delta = g.get("id"), delta
                    if gid in claimed_gids:
                        _log(f"    · provider id {gid} already claimed — "
                             f"skipping {m.away_team.name} @ "
                             f"{m.home_team.name} (doubleheader guard)")
                        _none(m, "claimed", gid)
                        continue
                    if gid is not None:
                        claimed_gids.add(gid)
                    if gid is None:
                        _log(f"    · no provider game id for "
                             f"{m.away_team.name} @ {m.home_team.name}")
                        _none(m, "listing_failed" if m.utc_date.strftime("%Y-%m-%d") in listing_failed
                              else "unmatched")
                        continue
                    try:
                        rows = client.list_odds_for_game(season=season,
                                                         game_id=gid)
                    except APIBaseballError as e:
                        _log(f"    ✗ per-game odds {gid}: {e}")
                        _none(m, "failed", gid)
                        continue
                    _not_read([gid] if rows else ())
                    if not rows:
                        _log(f"    · provider has no odds yet for "
                             f"{m.away_team.name} @ {m.home_team.name} "
                             f"(game {gid})")
                        _none(m, "listed", gid)
                        continue
                    stored = _mlb_store_odds(s, m, rows)
                    if stored is None:
                        _none(m, "started", gid)
                        # addendum 502 Q7: a game that started while its own read was in flight stored no odds;
                        # counted as the bulk branch counts it (#1128 review, Codex P2)
                        result.odds_not_read.setdefault("started", []).append(m.id)
                        continue
                    if not stored[1]:
                        _none(m, "incomplete", gid)
                    result.created += stored[0]
                    filled += 1
                    result.updated += 1
                _log(f"  rollover fallback: filled {filled}/{len(missing)}")

        _not_read_final()
        _log(f"sync_odds_mlb: created={result.created} "
             f"games={result.updated} skipped={result.skipped}")
        return result

    def sync_pitcher_stats(
        self,
        season: int,
        on_log=None,
    ) -> SyncResult:
        """
        Refresh season-to-date pitching stats for all probable starting
        pitchers currently in MatchParticipant for upcoming MLB games.

        Pull strategy: targets only pitchers we care about (those scheduled
        to start in upcoming games). Typically ~30 pitchers across today's
        slate, not all 450 active arms. Cheap and current.

        One API call per pitcher. Updates PitcherSeasonStats in-place.
        Returns SyncResult.
        """
        from datetime import datetime as _dt
        from src.db.schema import MatchParticipant, MatchStatus, PitcherSeasonStats

        def _log(msg: str) -> None:
            log.info(msg)
            if on_log:
                on_log(msg)

        if not hasattr(self.adapter, "get_pitcher_season_stats"):
            _log(f"Adapter {self.source} doesn't expose get_pitcher_season_stats.")
            return SyncResult()

        result = SyncResult()
        with session_scope() as s:
            # Find all unique pitcher source_ids in MatchParticipant for upcoming games
            now = utc_now_naive()
            pitcher_rows = list(s.execute(
                select(MatchParticipant)
                .join(Match, Match.id == MatchParticipant.match_id)
                .where(
                    MatchParticipant.role == "starting_pitcher",
                    Match.status == MatchStatus.SCHEDULED,
                    Match.utc_date >= now,
                )
            ).scalars())

            unique_pitchers: dict[str, MatchParticipant] = {}
            for mp in pitcher_rows:
                if mp.player_source_id and mp.player_source_id not in unique_pitchers:
                    unique_pitchers[mp.player_source_id] = mp

            _log(f"Pulling stats for {len(unique_pitchers)} unique starting pitchers.")

            for source_id, mp in unique_pitchers.items():
                try:
                    parsed = self.adapter.get_pitcher_season_stats(source_id, season)
                except Exception as e:
                    _log(f"  ✗ {mp.player_name}: {e}")
                    result.skipped += 1
                    continue
                if parsed is None:
                    _log(f"  · {mp.player_name}: no season data yet")
                    result.skipped += 1
                    continue

                # Match team_id if API gave us one
                team_id = mp.team_id
                if parsed.get("team_source_id"):
                    matched = s.execute(
                        select(Team).where(
                            Team.sport == Sport.MLB,
                            Team.external_ids[self.source].as_string() == parsed["team_source_id"],
                        )
                    ).scalar_one_or_none()
                    if matched:
                        team_id = matched.id

                existing = s.execute(
                    select(PitcherSeasonStats).where(
                        PitcherSeasonStats.player_source_id == source_id,
                        PitcherSeasonStats.season == str(season),
                    )
                ).scalar_one_or_none()

                fields = {
                    "player_source_id": source_id,
                    "player_name": parsed.get("player_name") or mp.player_name,
                    "team_id": team_id,
                    "season": str(season),
                    "games": parsed["games"],
                    "games_started": parsed["games_started"],
                    "innings_pitched": parsed["innings_pitched"],
                    "earned_runs": parsed["earned_runs"],
                    "runs_allowed": parsed["runs_allowed"],
                    "hits_allowed": parsed["hits_allowed"],
                    "walks": parsed["walks"],
                    "strikeouts": parsed["strikeouts"],
                    "home_runs_allowed": parsed["home_runs_allowed"],
                    "era": parsed["era"],
                    "whip": parsed["whip"],
                    "k_per_9": parsed["k_per_9"],
                    "bb_per_9": parsed["bb_per_9"],
                    "refreshed_at": utc_now_naive(),
                }

                if existing:
                    for k, v in fields.items():
                        setattr(existing, k, v)
                    result.updated += 1
                else:
                    s.add(PitcherSeasonStats(**fields))
                    result.created += 1

        _log(f"sync_pitcher_stats: created={result.created} updated={result.updated} skipped={result.skipped}")
        return result

    # ------------------------------------------------------------------
    # MLB bullpen stats (Phase 12.2 — late-game pitching signal)
    # ------------------------------------------------------------------

    def sync_bullpen_stats(
        self,
        season: int,
        on_log=None,
        recent_window_days: int = 10,
        recent_min_ip: float = 10.0,
    ) -> SyncResult:
        """
        Refresh bullpen aggregate stats for all MLB teams.

        Pulls BOTH season-to-date and a recent rolling window (default last
        10 days) of relief pitching. The recent window captures a bullpen
        that's caving or locking in — the season aggregate is too slow to
        reflect a week-long collapse. Blended 70/30 at predict time.

        ~2 API calls per team (season + recent) = ~60 total. Free.
        Worth running DAILY now that there's a recent component — the
        recent window moves every day even though the season number is
        stable.

        Args:
          recent_window_days: rolling window length in days (default 10)
          recent_min_ip: skip recent weighting below this many IP (default 10)

        Returns SyncResult.
        """
        from datetime import datetime as _dt, timedelta as _td
        from src.db.schema import BullpenSeasonStats

        def _log(msg: str) -> None:
            log.info(msg)
            if on_log:
                on_log(msg)

        if not hasattr(self.adapter, "get_team_bullpen_stats"):
            _log(f"Adapter {self.source} doesn't expose get_team_bullpen_stats.")
            return SyncResult()

        has_recent = hasattr(self.adapter, "get_team_bullpen_recent")
        # Recent window bounds
        today = utc_now_naive().date()
        start_date = (today - _td(days=recent_window_days)).strftime("%Y-%m-%d")
        end_date = today.strftime("%Y-%m-%d")

        result = SyncResult()
        recent_count = 0
        with session_scope() as s:
            mlb_teams = list(s.execute(
                select(Team).where(Team.sport == Sport.MLB)
            ).scalars())

            _log(f"Pulling bullpen stats for {len(mlb_teams)} MLB teams "
                 f"(season + last {recent_window_days}d).")

            for team in mlb_teams:
                ext = team.external_ids or {}
                source_id = ext.get(self.source)
                if not source_id:
                    _log(f"  · {team.name}: no {self.source} source_id")
                    result.skipped += 1
                    continue

                try:
                    parsed = self.adapter.get_team_bullpen_stats(source_id, season)
                except Exception as e:
                    _log(f"  ✗ {team.name}: {e}")
                    result.skipped += 1
                    continue
                if parsed is None:
                    _log(f"  · {team.name}: no bullpen data yet")
                    result.skipped += 1
                    continue

                # Recent window (best-effort — failure here doesn't fail the row)
                recent_era = None
                recent_ip = None
                if has_recent:
                    try:
                        rec = self.adapter.get_team_bullpen_recent(
                            source_id, season, start_date, end_date,
                        )
                    except Exception as e:
                        rec = None
                        log.debug("recent bullpen fetch failed for %s: %s", team.name, e)
                    if rec and rec.get("innings_pitched", 0) >= recent_min_ip:
                        recent_era = rec.get("era")
                        recent_ip = rec.get("innings_pitched")
                        if recent_era is not None:
                            recent_count += 1
                            # Flag notable divergence in the log
                            season_era = parsed.get("era")
                            if season_era and abs(recent_era - season_era) >= 1.0:
                                direction = "caving" if recent_era > season_era else "locked in"
                                _log(f"  ⚠ {team.name} bullpen {direction}: "
                                     f"recent {recent_era:.2f} vs season {season_era:.2f}")

                existing = s.execute(
                    select(BullpenSeasonStats).where(
                        BullpenSeasonStats.team_id == team.id,
                        BullpenSeasonStats.season == str(season),
                    )
                ).scalar_one_or_none()

                fields = {
                    "team_id": team.id,
                    "season": str(season),
                    "games": parsed["games"],
                    "innings_pitched": parsed["innings_pitched"],
                    "earned_runs": parsed["earned_runs"],
                    "runs_allowed": parsed["runs_allowed"],
                    "hits_allowed": parsed["hits_allowed"],
                    "walks": parsed["walks"],
                    "strikeouts": parsed["strikeouts"],
                    "home_runs_allowed": parsed["home_runs_allowed"],
                    "saves": parsed["saves"],
                    "blown_saves": parsed["blown_saves"],
                    "era": parsed["era"],
                    "whip": parsed["whip"],
                    "k_per_9": parsed["k_per_9"],
                    "bb_per_9": parsed["bb_per_9"],
                    "recent_era": recent_era,
                    "recent_innings_pitched": recent_ip,
                    "recent_window_days": recent_window_days if recent_era is not None else None,
                    "recent_refreshed_at": utc_now_naive() if recent_era is not None else None,
                    "refreshed_at": utc_now_naive(),
                }

                if existing:
                    for k, v in fields.items():
                        setattr(existing, k, v)
                    result.updated += 1
                else:
                    s.add(BullpenSeasonStats(**fields))
                    result.created += 1

        _log(f"sync_bullpen_stats: created={result.created} updated={result.updated} "
             f"skipped={result.skipped} (recent form: {recent_count} teams)")
        return result

    # ------------------------------------------------------------------
    # MLB injuries (via API-Baseball — fills the MLB Stats API gap)
    # ------------------------------------------------------------------

    def sync_injuries_mlb(
        self,
        season: int,
        on_log=None,
    ) -> SyncResult:
        """
        MLB injuries are NOT supported by API-Baseball.

        API-Baseball (api-sports.io) doesn't expose an /injuries endpoint
        for their baseball product, only for football/NFL/etc. We verified
        this against their endpoint catalogue. Calls return:
            {"endpoint": "This endpoint do not exist."}

        Rather than silently fail with a misleading per-team loop, we log
        an honest "not supported" message and return an empty SyncResult.

        If/when API-Baseball adds the endpoint, we restore the per-team
        fetch logic that was here previously (see git history).

        Alternative sources we could wire later if desired:
          - MLB Stats API roster moves with `statusCode=IL10/IL15/IL60`
            (would mean parsing roster transactions, not a direct endpoint)
          - Scraping MLB.com injury report
          - Paid feed like SportsDataIO
        """
        def _log(msg: str) -> None:
            log.info(msg)
            if on_log:
                on_log(msg)

        _log("MLB injuries: API-Baseball doesn't expose an /injuries endpoint.")
        _log("  No alternative source wired yet. Skipping.")
        return SyncResult()


ODDS_RETRY_ROUNDS = 2


def _odds_sleep(s: float) -> None:      # seams for tests
    import time
    time.sleep(s)


def _odds_clock() -> float:
    import time
    return time.monotonic()


def sync_odds_nfl(progress=None, match_ids: set[int] | None = None) -> dict:
    """
    NFL book-odds capture (2026-09-09, closing the Week-1 tracking gap).
    Loops upcoming NFL games (next 8 days) and pulls per-game odds via the
    adapter — the provider's NFL odds endpoint is per-game, so this is the
    designed shape, not a fallback. Wipe-and-replace per match, same as
    every other odds path. ~16 requests per weekly slate.

    Each sync also APPENDS the de-vigged 1X2 book consensus to odds_snapshots
    (architect 2026-09-29, value-side grading): the Odds rows are replaced
    every sync, so without this NFL kept no call-time book market to anchor
    a value side against. Every Kalshi reader filters source == "kalshi", so
    these rows never mix in.

    THE SESSION IS THE CLOSE'S OWN RULE (ARCHITECT 2026-12-18, addendum 731 item 2; 2026-12-23, addendum 763; #1141):
    close_1x2 over the fetch's Odds rows as stored, the rule sync_odds and _mlb_store_odds already write under and the
    page's close reads. Each complete book (HOME and AWAY, each above 1.0) is de-vigged on its own and the books are
    averaged; n_books counts those books; one book's two bets count once; no books floor. The session's source time is
    the oldest over the rows the close priced. NO SESSION is written where no book is complete, or where the fetch is
    stamped at or after our kickoff ("An in-game price is never a close"): the Odds rows are replaced all the same, one
    progress line names the competition and the teams and never a book, and the ids are returned under "no_session" by
    cause. Sessions stored before this rule pooled every offer (average, then normalise) and stay as they are.

    A SERVED PRICE AT OR BELOW ZERO IS NO PRICE (ARCHITECT 2026-12-31, addendum 844 item 2(a), law 4; #1141): "A SERVED
    PRICE AT OR BELOW ZERO IS NO PRICE AND IS NOT STORED." Its row is left out, whatever its market; the game's other
    rows are written. One progress line names the competition and the teams and never a book, and the ids are returned
    under "not_a_price". An answer that holds no other row is an answer with no rows: the stored board stays, and the
    game is under "not_priced" ("no rows").

    THE PRICE BELONGS TO THE TEAM (ARCHITECT 2026-11-08, addendum 295 item 5(b), #885): on a row whose
    external_ids["provider_orientation"] is "reversed" (the upsert's record, item 5(a)) the provider's HOME selection
    is stored as AWAY and the mirror (moneyline and spread; a spread's line travels with its price; totals as served),
    and the 1X2 devig follows the stored selections. The ids are returned under "orientation_swapped".

    ADDENDUM 297 C(ii): a row whose key reads "mismatch" is REFUSED: never fetched, no odds row or snapshot written,
    its stored prices as they were (law 4); the ids are returned under "orientation_mismatch_unpriced". The window
    counts (window_by_competition) still count it: it is in the window, unpriced.
    """
    from datetime import datetime, timedelta

    from sqlalchemy import select

    import os

    from src.adapters.api_american_football import APIAmericanFootballAdapter, RateLimited
    from src.db.database import session_scope
    from src.db.schema import Match, MatchStatus, Odds, OddsSnapshot, Sport
    from src.ingestion.score_orientation import provider_mismatch, provider_reversed, selection_by_team
    from src.walters.close import close_1x2, outcomes_for, priced

    def report(msg):
        if progress:
            progress(msg)

    # RATE (ARCHITECT 2026-10-03): 431 games in the window hit the provider's
    # 300/min limit — 60 games went unpriced. Calls are PACED below the limit
    # (SP_ODDS_FOOTBALL_RPM, default 280/min), and a game that still meets a
    # 429 is DEFERRED and retried after the window (Retry-After, else 60s), up
    # to ODDS_RETRY_ROUNDS rounds, instead of being skipped.
    rpm = max(1, int(os.environ.get("SP_ODDS_FOOTBALL_RPM") or 280))
    gap, last = 60.0 / rpm, [None]

    def paced(gid):
        if last[0] is not None:
            wait = gap - (_odds_clock() - last[0])
            if wait > 0:
                _odds_sleep(wait)
        last[0] = _odds_clock()
        return ad.list_odds(gid)

    ad = APIAmericanFootballAdapter()
    swapped: list[int] = []         # addendum 295 item 5(b): the ids priced into the stored orientation
    mismatch_unpriced: list[int] = []   # addendum 297 C(ii): the ids refused (key "mismatch"), never fetched
    # addendum 502 Q7: reason -> [stored match ids] of every game the run left unpriced, counted (no exit change)
    not_priced: dict[str, list] = {}
    # addendum 763 item 2 points 1 and 2: reason -> [stored match ids] of every game whose rows were stored and whose
    # fetch wrote no 1X2 session (such a game is priced, so it is never in not_priced)
    no_session: dict[str, list] = {}
    not_a_price: list[int] = []     # addendum 844 item 2(a): the ids served a price at or below zero, that row left out
    created = games = snapshots = 0
    deferred_total = recovered = 0
    games_by_comp: dict[str, int] = {}
    with session_scope() as s:
        now = utc_now_naive()
        upcoming = list(s.execute(select(Match).where(
            Match.sport == Sport.NFL,
            Match.status == MatchStatus.SCHEDULED,
            Match.utc_date >= now,
            Match.utc_date <= now + timedelta(days=8),
        ).order_by(Match.utc_date)).scalars())
        if match_ids is not None:      # closing runs (addendum 21 item 3, C3): the covered games only
            window_ids = {m.id for m in upcoming}
            upcoming = [m for m in upcoming if m.id in match_ids]
            outside = sorted(set(match_ids) - window_ids)
            if outside:                # addendum 502 Q7: a named id the 8-day SCHEDULED window does not hold
                not_priced["named, not in the window"] = outside
        # DELINEATION (ARCHITECT 2026-10-07): the window is NFL + NCAA (college
        # rides Sport.NFL); the line names each competition it covers, from the data
        def comp_of(m):
            return m.competition.code if m.competition else "?"
        upcoming_by_comp: dict[str, int] = {}
        for m in upcoming:
            upcoming_by_comp[comp_of(m)] = upcoming_by_comp.get(comp_of(m), 0) + 1
        covered = " · ".join(f"{c} odds: {n} upcoming games"
                             for c, n in sorted(upcoming_by_comp.items()))
        report(f"  {covered or 'Football odds: 0 upcoming games'} in window · paced at {rpm}/min")
        def by_comp(ms) -> str:          # "NCAA 3 · NFL 1" (DELINEATION: every line names the competition)
            n: dict[str, int] = {}
            for x in ms:
                n[comp_of(x)] = n.get(comp_of(x), 0) + 1
            return " · ".join(f"{c} {k}" for c, k in sorted(n.items()))
        deferred_first: list = []
        # ADDENDUM 297 C(ii): a row whose key reads "mismatch" is refused before any fetch, its stored prices untouched
        mismatch_unpriced.extend(m.id for m in upcoming if provider_mismatch(m.external_ids))
        queue, rnd, fetched = [m for m in upcoming if not provider_mismatch(m.external_ids)], 0, []
        while queue:
            deferred, wait = [], 0.0
            for m in queue:
                gid = (m.external_ids or {}).get("api_american_football")
                if not gid:
                    report(f"    · {comp_of(m)}: no provider id for {m.away_team.name} @ {m.home_team.name}")
                    not_priced.setdefault("no provider id", []).append(m.id)
                    continue
                try:
                    fetched.append((m, paced(gid), rnd, utc_now_naive()))   # stamped at FETCH time
                except RateLimited as e:       # deferred, never dropped
                    deferred.append(m)
                    wait = max(wait, e.retry_after)
                except Exception as e:  # provider hiccup: skip, don't wipe
                    report(f"    ✗ {comp_of(m)} odds fetch {gid}: {e}")
                    not_priced.setdefault("fetch error", []).append(m.id)
            if not deferred:
                break
            deferred_total += len(deferred) if rnd == 0 else 0
            if rnd == 0:
                deferred_first = list(deferred)
            if rnd >= ODDS_RETRY_ROUNDS:
                report(f"    ✗ still rate limited after {rnd} retry round(s): {len(deferred)} game(s) unpriced "
                       f"({by_comp(deferred)})")
                not_priced.setdefault("still rate limited", []).extend(m.id for m in deferred)
                break
            rnd += 1
            report(f"    ↻ {len(deferred)} game(s) rate limited ({by_comp(deferred)}) — retrying after {wait:.0f}s "
                   f"(round {rnd})")
            _odds_sleep(wait)
            last[0] = None
            queue = deferred
        recovered = sum(1 for _, _, r, _ in fetched if r > 0)
        recovered_label = by_comp([x for x, _, r, _ in fetched if r > 0])
        deferred_label = by_comp(deferred_first)
        for m, served, _, fetched_at in fetched:
            # A SERVED PRICE AT OR BELOW ZERO IS NO PRICE AND IS NOT STORED (addendum 844 item 2(a), law 4): readers
            # outside this writer divide by every stored price
            rows = [ow for ow in served if ow.price_decimal > 0]
            if len(rows) < len(served):
                not_a_price.append(m.id)
                report(f"    · {comp_of(m)}: {len(served) - len(rows)} served price(s) at or below zero not stored "
                       f"for {m.away_team.name} @ {m.home_team.name}")
            if not rows:
                report(f"    · {comp_of(m)}: no odds yet for {m.away_team.name} @ {m.home_team.name}")
                not_priced.setdefault("no rows", []).append(m.id)
                continue
            s.query(Odds).filter(Odds.match_id == m.id,
                                 Odds.source == ad.source_name).delete()
            # THE PRICE BELONGS TO THE TEAM (addendum 295 item 5(b), #885): on a row the upsert lists as reversed the
            # provider's HOME price is OUR AWAY selection (and the mirror); the close below reads the rows as stored,
            # so the snapshot follows the stored orientation
            swap = provider_reversed(m.external_ids)
            if swap:
                swapped.append(m.id)
            fresh = []
            for ow in rows:
                o = Odds(match_id=m.id, market=ow.market,
                         selection=selection_by_team(ow.selection, swap), bookmaker=ow.bookmaker,
                         price_decimal=ow.price_decimal, line=ow.line,
                         source=ad.source_name,
                         captured_at=fetched_at)
                o.source_updated_at = ow.source_updated_at   # the provider's own time (addendum 32 item 4)
                s.add(o)
                fresh.append(o)
                created += 1
            games += 1
            games_by_comp[comp_of(m)] = games_by_comp.get(comp_of(m), 0) + 1
            # THE CLOSE'S OWN RULE (addendum 763; #1141), strictly before our kickoff as the page's close reads
            # (nfl_predict): a rate-limited game is fetched again in the same run, so a fetch can come after it
            cl = close_1x2(fresh, m.utc_date, outcomes_for(m.sport))
            snap_rows = []
            if priced(cl):
                for sel, prob in cl["fair"].items():
                    sn = OddsSnapshot(match_id=m.id, market="1X2", selection=sel,
                                      devig_prob=prob, line=None, n_books=cl["books"],
                                      captured_at=cl["captured_at"], source=ad.source_name)
                    s.add(sn)
                    snap_rows.append(sn)
                    snapshots += 1
            else:
                why = "fetched at or after kickoff" if fetched_at >= m.utc_date else "no complete book"
                no_session.setdefault(why, []).append(m.id)
                report(f"    · {comp_of(m)}: no 1X2 session for {m.away_team.name} @ {m.home_team.name} "
                       f"({why}; its odds rows are stored)")
            _write_book_source_times(s, fresh, snap_rows, cl)
    if deferred_total:
        report(f"  rate limit: {deferred_total} game(s) deferred ({deferred_label}) · {recovered} recovered after the "
               f"window" + (f" ({recovered_label})" if recovered else ""))
    return {"created": created, "games": games, "snapshots": snapshots,
            "rate_limited": deferred_total, "recovered": recovered,
            "games_by_competition": dict(sorted(games_by_comp.items())),
            # Codex on #346: the window's competitions, so a run that priced nothing still names them
            "window_by_competition": dict(sorted(upcoming_by_comp.items())),
            # addendum 295 item 5(b): every row priced with HOME and AWAY swapped into the stored orientation
            "orientation_swapped": swapped,
            # addendum 297 C(ii): every row refused because its key reads "mismatch" (not fetched, not priced)
            "orientation_mismatch_unpriced": mismatch_unpriced,
            # addendum 502 Q7: every game left unpriced, by cause (football_not_priced_line)
            "not_priced": not_priced,
            # addendum 763: every game whose rows were stored and whose fetch wrote no 1X2 session, by cause
            "no_session": no_session,
            # addendum 844 item 2(a): every game served a price at or below zero (that row is not stored)
            "not_a_price": not_a_price}
