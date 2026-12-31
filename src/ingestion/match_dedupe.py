"""
MATCH DEDUPE (ARCHITECT 2026-10-03, priority): "sync-matches NCAA (2026-10-03
07:51) created 1006 rows and the fixtures export now holds DUPLICATE games —
a scheduled row (old provider id?) and a finished row for the same fixture
... Receipt: how the two rows differ (ext ids, team ids, utc_date); fix the
matcher so a resync UPDATES; dedupe the 1006 with a receipt (never delete the
row the ledger or odds reference — merge into it)."

A DUPLICATE PAIR: two rows of one competition with the same home AND away team,
kickoffs within WINDOW_H, and DIFFERENT ids under the source. Clusters of three
or more, and pairs that only match home/away SWAPPED, are reported, never
merged. THE TWIN GUARD (#1108, addendum 533 item 1): a pair with the provider's
placeholder team on a side, and a pair whose two rows both hold a score and the
scores differ, are reported under their own counts, never merged.

MERGE (per pair): the KEEPER is the OLDER row (lower id) — the one the ledger,
odds, Kalshi snapshots and predictions were written against before the resync.
The newer row (the resync's) carries the provider's latest state:
  * status / status_raw / utc_date / matchday / stage / scores / result /
    venue copy from it, never blanking a value and never regressing a
    FINISHED keeper to non-finished;
  * the keeper takes its source id; the keeper's old id moves to
    "<source>_prev"; other ids it lacks are added;
  * every row in every table referencing matches.id is re-pointed to the
    keeper (discovered from the schema, not listed by hand); a table where
    match_id is unique and BOTH rows hold an entry refuses the pair (no child
    row is ever deleted), and so does the live line-up store where both rows
    hold a poll of one kickoff (#1408, addendum 842 item 4(d));
  * then the newer row — now referenced by nothing — is deleted.
Dry-run by default; --apply needs a verified .backup (CLI).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta, timezone

WINDOW_H = 12
FIELDS = ("status", "status_raw", "utc_date", "matchday", "stage", "home_score", "away_score",
          "home_score_ht", "away_score_ht", "home_score_90", "away_score_90", "full_time_result", "venue")


SKIPPED_ABSENT: set = set()     # reference tables the ORM maps but the live DB lacks (receipt)


def _live_tables(s) -> set | None:
    """Table names in the live DB (None when the session cannot be inspected)."""
    try:
        from sqlalchemy import inspect

        return set(inspect(s.get_bind()).get_table_names())
    except Exception:
        return None


def _fk_tables(s=None):
    """(table, column, unique_with_match_id) for every column referencing matches.id.
    With a session: tables ABSENT from the live DB are skipped (ARCHITECT 2026-10-05:
    `dedupe --apply` crashed "no such table: intl_venue_resolved" — a table the code maps
    but init_db has not created yet holds no references) and named in SKIPPED_ABSENT."""
    from src.db.schema import Base

    live = _live_tables(s) if s is not None else None
    out = []
    for t in Base.metadata.sorted_tables:
        if live is not None and t.name not in live:
            SKIPPED_ABSENT.add(t.name)
            continue
        for c in t.columns:
            if any(fk.target_fullname == "matches.id" for fk in c.foreign_keys):
                uniq = any(c.name in [x.name for x in con.columns] and len(con.columns) <= 2
                           for con in t.constraints
                           if con.__class__.__name__ in ("UniqueConstraint", "PrimaryKeyConstraint")
                           and [x.name for x in con.columns] != ["id"])
                out.append((t, c, uniq))
    return out


# THE RECORD ON A RETIRED ID (ARCHITECT 2026-11-04 15:45 ET, addendum 254 item 2(4)), verbatim: "our match_id is
# read as recorded; dedupe-matches prints one receipt line, "record rows on retired match ids: N", and rewrites
# nothing in the record." Both record tables carry our match_id as a plain integer with no foreign key
# (src/db/schema.py), so _fk_tables never lists them and merge() never re-points them: the rows stay on the retired id
# as recorded, and a per-game fact keeps the source's own game id in attrs (record.SOURCE_MATCH_IDS). N counts the rows
# of both tables whose match_id is the newer row of a merge the run made (apply: a refused merge retires nothing and is
# left out) or, on a dry run, of every planned merge (a refusal at apply is not known on a dry run, so the dry run's N
# can exceed the apply's). Read-only: SELECT COUNT only. A database without the record's tables (pre-migration) prints
# RECORD_ABSENT; one whose tables cannot be inspected prints RECORD_UNREADABLE; never a 0 it did not count (law 4).
RECORD_TABLES = ("availability_observations", "availability_assertions")
RECORD_LINE = "record rows on retired match ids"
RECORD_ABSENT = "n/a (availability tables absent)"
RECORD_UNREADABLE = "n/a (the live DB's tables could not be read)"
_IN_CHUNK = 500                       # SQLite's bound-variable limit is 999 on older builds


def record_rows_on(s, ids) -> int | str:
    """The record's rows (both tables) whose match_id is among `ids`: an int, or the n/a label when the record's tables
    are absent from the live DB or the DB cannot be inspected. Read-only (SELECT COUNT)."""
    from sqlalchemy import func, select

    from src.db.schema import AvailabilityAssertion, AvailabilityObservation

    live = _live_tables(s)
    if live is None:
        return RECORD_UNREADABLE
    if any(t not in live for t in RECORD_TABLES):
        return RECORD_ABSENT
    ids = sorted({int(i) for i in ids})
    n = 0
    for model in (AvailabilityObservation, AvailabilityAssertion):
        for k in range(0, len(ids), _IN_CHUNK):
            n += s.execute(select(func.count()).select_from(model)
                           .where(model.match_id.in_(ids[k:k + _IN_CHUNK]))).scalar()
    return n


def record_line(n) -> str:
    """The one receipt line, exactly as ruled: "record rows on retired match ids: N"."""
    return f"{RECORD_LINE}: {n}"


# THE TWIN GUARD (#1108; ARCHITECT 2026-11-25 11:01 ET, addendum 533 item 1, ruling DEV 3's plan, #1108 comment
# 7165446448, "as planned"): a row with the provider's placeholder team on a side (P, the TBD team; placeholder.py) is
# never merged as a twin, never relinked and never marked an orphan by a date search, because neither its kickoff nor its
# pair can identify the game. 533 Q1: "any side that is the placeholder, and refused where no id of the set is live." Q2:
# "THE PRIMARY ID, as the fill reads it" (service.py's _fill_placeholder). Q3: "NO competition gate: it only refuses, and
# a refusal is the safe direction (law 4)." Q5: "find_pairs' merge of two placeholder rows is the same hazard; one skip,
# its own count." The plan's (b): P is read by id, never by name or kickoff, and only where the source is one the fill
# serves (service.REKEY_SOURCES), "the fill's gate".
PLACEHOLDER_REFUSAL = "placeholder team on a side: a date search cannot identify the game"


def placeholder_team_ids(s, sport, source: str) -> frozenset:
    """The team ids of `sport` whose PRIMARY provider id under `source` is the placeholder (addendum 533 Q2): one query by
    sport. Empty when `source` is not one the fill serves (the plan's (b), service.REKEY_SOURCES)."""
    from sqlalchemy import select

    from src.db.schema import Team
    from src.ingestion.placeholder import is_placeholder_team
    from src.ingestion.service import REKEY_SOURCES

    if source not in REKEY_SOURCES:
        return frozenset()
    return frozenset(t.id for t in s.execute(select(Team).where(Team.sport == sport)).scalars()
                     if is_placeholder_team((t.external_ids or {}).get(source)))


def _has_placeholder_side(m, p_ids) -> bool:
    return m.home_team_id in p_ids or m.away_team_id in p_ids


def _scores_contradict(a, b) -> bool:
    """Both rows hold a full score and the scores differ (addendum 703 item 5: rows 33278 and 58560, "the same kickoff,
    the same sides, both played, and THE TWO SCORES DIFFER")."""
    sa, sb = (a.home_score, a.away_score), (b.home_score, b.away_score)
    return None not in sa and None not in sb and sa != sb


def find_pairs(s, competition_code: str, source: str):
    """(pairs, report): pairs = [(keeper, newer)]; report counts the rest. Two refusals of the twin guard (#1108), each its
    own count: a cluster with the placeholder team on a side ("refused_placeholder_team", addendum 533 Q5), and a pair
    whose two rows both hold a score and the scores differ ("refused_contradicting_scores", the case of addendum 703
    item 5 and 711 item 7(d)): nothing of either is merged, and which row is right is not the code's to choose (law 4)."""
    from sqlalchemy import select

    from src.db.schema import Competition, Match

    comp = s.execute(select(Competition).where(Competition.code == competition_code)).scalar_one_or_none()
    if comp is None:
        raise ValueError(f"competition {competition_code} not in DB")
    p_ids = placeholder_team_ids(s, comp.sport, source)
    by_pair = defaultdict(list)
    for m in s.execute(select(Match).where(Match.competition_id == comp.id)).scalars():
        by_pair[(m.home_team_id, m.away_team_id)].append(m)
    win = timedelta(hours=WINDOW_H)
    pairs, rc, seen = [], Counter(), set()
    for (h, a), rows in by_pair.items():
        rows.sort(key=lambda m: (m.utc_date, m.id))
        for i, m in enumerate(rows):
            if m.id in seen:
                continue
            cluster = [x for x in rows if x.utc_date and m.utc_date and abs(x.utc_date - m.utc_date) <= win]
            if len(cluster) < 2:
                continue
            seen.update(x.id for x in cluster)
            if _has_placeholder_side(m, p_ids):          # the twin guard, 533 Q5: one skip, its own count
                rc["refused_placeholder_team"] += 1
                continue
            ids = {(x.external_ids or {}).get(source) for x in cluster}
            if len(cluster) > 2:
                rc["refused_cluster_gt2"] += 1
                continue
            if None in ids or len(ids) < 2:
                rc["refused_same_or_missing_source_id"] += 1
                continue
            keeper, newer = sorted(cluster, key=lambda x: x.id)
            if _scores_contradict(keeper, newer):         # the twin guard, 703 item 5: neither score is chosen
                rc["refused_contradicting_scores"] += 1
                continue
            pairs.append((keeper, newer))
        for m in rows:                                   # swapped near-pairs: report only
            for x in by_pair.get((a, h), []):
                if h < a and x.utc_date and m.utc_date and abs(x.utc_date - m.utc_date) <= win:
                    rc["swapped_near_pairs_not_merged"] += 1
    return pairs, rc


def describe(keeper, newer, source: str) -> dict:
    """How the two rows differ (the receipt the ruling asks for)."""
    def row(m):
        return {"id": m.id, "ext": (m.external_ids or {}).get(source), "home": m.home_team_id,
                "away": m.away_team_id, "utc": m.utc_date.isoformat() if m.utc_date else None,
                "status": getattr(m.status, "value", m.status), "status_raw": m.status_raw,
                "score": f"{m.home_score}-{m.away_score}" if m.home_score is not None else None,
                "season": m.season}
    k, n = row(keeper), row(newer)
    return {"keeper": k, "newer": n, "differs": sorted(f for f in k if f != "id" and k[f] != n[f])}


def stamp_rekey(ext: dict, source: str, old, new, via: str) -> None:
    """Provenance for a re-key (ARCHITECT 2026-10-03: an apply that re-keyed 962
    rows printed "merged 0" — who re-keyed must be readable from the row):
    the old id joins "<source>_prev" and {"from","to","via","at"} joins
    "<source>_rekeys". via: "dedupe-merge" | "orphan-merge" | "orphan-relink" | "sync"."""
    from src.timeutil import utc_now_naive

    prev = list(ext.get(f"{source}_prev") or [])
    if old and old not in prev:
        prev.append(old)
    ext[f"{source}_prev"] = prev
    if old != new:
        log = list(ext.get(f"{source}_rekeys") or [])
        log.append({"from": old, "to": new, "via": via, "at": utc_now_naive().isoformat(timespec="seconds")})
        ext[f"{source}_rekeys"] = log


# THE LIVE LINE-UP STORE (ARCHITECT 2026-12-31, addendum 842 item 4(d), #1408): "a pair whose two rows both hold a poll
# of the same kickoff is REFUSED in one line, by cause, as the command's other refusals are; nothing of the store is
# re-pointed or deleted, since the store only appends". Its key is (match, kickoff, poll), which _fk_tables does not
# read as one entry a match, so the re-point used to meet that key and end the run in a traceback. Any poll of the
# kickoff counts, not the same poll alone: two rows' polls joined under one kickoff could hold two "first complete" ones.
LINEUP_STORE = "cup_lineup_observations"


def _polled_twice(s, tables, keeper_id: int, newer_id: int) -> str | None:
    """The refusal's cause when both rows hold a poll of one stored kickoff in the live line-up store, else None (a
    store the live DB lacks holds no poll). A SELECT only."""
    from sqlalchemy import select

    store = next((t for t, _c, _uniq in tables if t.name == LINEUP_STORE), None)
    if store is None:
        return None
    k, n = (set(s.execute(select(store.c.kickoff_at).where(store.c.match_id == mid)).scalars())
            for mid in (keeper_id, newer_id))
    if not k & n:
        return None
    at = ", ".join(f"{ko:%Y-%m-%d %H:%M}Z" for ko in sorted(k & n))
    return f"{LINEUP_STORE}: both rows hold a line-up poll of the kickoff {at} — nothing re-pointed or deleted"


def merge(s, keeper, newer, source: str, take_state: bool = True, via: str = "dedupe-merge") -> dict:
    """Merge `newer` into `keeper` (see module doc). Returns {table: re-pointed} or
    {"refused": reason}. Caller owns the transaction. take_state=False (the
    orphan path, when the STALE row is the newer one): the keeper keeps its own
    state and id, the stale row's id joins its "<source>_prev"."""
    from sqlalchemy import func, select, update

    from src.db.schema import MatchStatus

    tables = _fk_tables(s)
    for t, c, uniq in tables:
        if uniq:
            both = [s.execute(select(func.count()).select_from(t).where(c == mid)).scalar()
                    for mid in (keeper.id, newer.id)]
            if all(both):
                return {"refused": f"{t.name}: both rows hold an entry ({both}) — nothing deleted"}
    if why := _polled_twice(s, tables, keeper.id, newer.id):
        return {"refused": why}
    finished = keeper.status == MatchStatus.FINISHED
    for f in (FIELDS if take_state else ()):
        v = getattr(newer, f)
        if v is None:
            continue
        if f == "status" and finished and v != MatchStatus.FINISHED:
            continue
        setattr(keeper, f, v)
    ext, new_ext = dict(keeper.external_ids or {}), dict(newer.external_ids or {})
    if take_state:
        stamp_rekey(ext, source, ext.get(source), new_ext.get(source), via)
        ext[source] = new_ext.get(source)
    else:                                   # keeper keeps its id; the stale id is history, with provenance
        stamp_rekey(ext, source, new_ext.get(source), ext.get(source), via)
    for k, v in new_ext.items():
        ext.setdefault(k, v)
    # THE PROVIDER'S ORIENTATION (ARCHITECT 2026-11-08, addendum 295 item 5(a), #885): the key records what the listing
    # of the row's provider id says about it, and the odds writers price by it. The keeper's id is the newer row's
    # (take_state) or its own, so the key is that id's row's, never the other row's (none when that row had none).
    from src.ingestion.score_orientation import PROVIDER_ORIENTATION_KEY
    own = new_ext if take_state else dict(keeper.external_ids or {})
    if PROVIDER_ORIENTATION_KEY in own:
        ext[PROVIDER_ORIENTATION_KEY] = own[PROVIDER_ORIENTATION_KEY]
    else:
        ext.pop(PROVIDER_ORIENTATION_KEY, None)
    moved = {}
    for t, c, _ in tables:
        n = s.execute(update(t).where(c == newer.id).values({c.name: keeper.id})).rowcount
        if n:
            moved[t.name] = n
    keeper.external_ids = ext
    s.flush()
    s.delete(newer)
    s.flush()
    return moved


def run(competition_code: str, source: str = "api_american_football", apply: bool = False,
        sample: int = 8) -> dict:
    from src.db.database import session_scope

    out = {"competition": competition_code, "source": source, "applied": apply}
    with session_scope() as s:
        out["before"] = state(s, competition_code, source)
        pairs, rc = find_pairs(s, competition_code, source)
        out["pairs"] = len(pairs)
        out["report"] = dict(rc)
        out["differs"] = dict(Counter(f for k, n in pairs for f in describe(k, n, source)["differs"]))
        out["sample"] = [describe(k, n, source) for k, n in pairs[:sample]]
        moved, refused, merged = Counter(), [], 0
        retired = []                     # the newer rows' ids: merged (apply) or every planned pair's (dry run)
        if apply:
            for k, n in pairs:
                nid = n.id
                r = merge(s, k, n, source)
                if "refused" in r:
                    refused.append({"keeper": k.id, "newer": nid, "why": r["refused"]})
                    continue
                merged += 1
                retired.append(nid)
                moved.update(r)
        else:
            retired = [n.id for _k, n in pairs]
            s.rollback()
        out.update(merged=merged, refused=refused, repointed=dict(moved), retired_ids=sorted(retired))
        out["record_rows_on_retired"] = record_rows_on(s, retired)       # addendum 254 item 2(4): a SELECT only
        s.flush()
        out["after"] = state(s, competition_code, source)
    return out


def state(s, competition_code: str, source: str) -> dict:
    """The competition's re-key state — what a summary must report besides this
    run's merges (ARCHITECT 2026-10-03: "merged 0" on a table 962 rows of which
    were already re-keyed in place). rekeys_by_via counts the provenance log."""
    from sqlalchemy import select

    from src.db.schema import Competition, Match, MatchStatus

    comp = s.execute(select(Competition).where(Competition.code == competition_code)).scalar_one_or_none()
    if comp is None:
        raise ValueError(f"competition {competition_code} not in DB")
    rows = list(s.execute(select(Match).where(Match.competition_id == comp.id)).scalars())
    via = Counter(r.get("via") for m in rows for r in ((m.external_ids or {}).get(f"{source}_rekeys") or []))
    return {"rows": len(rows),
            "carry_prev": sum(1 for m in rows if (m.external_ids or {}).get(f"{source}_prev")),
            "stale_orphans": sum(1 for m in rows if m.status == MatchStatus.STALE_ORPHAN),
            "rekeys_by_via": dict(via)}


# ---------------------------------------------------------------------------
# ORPHANS (ARCHITECT 2026-10-03): "13 window duplicates where the kickoff moved
# >12h (twin test too tight for provider time corrections: widen to same
# home+away within 48h when one row is stale-scheduled and the other has a live
# id), and 142 stale SCHEDULED rows >6h past kickoff with no result — orphans
# under retired ids ... Add `dedupe-matches --orphans` dry-run/apply: resolve
# each stale row's sid at the provider; NOT FOUND + a live twin → merge; NOT
# FOUND + no twin → mark status=stale_orphan (never delete). Receipt first.
# Georgia@Alabama must resolve to its live id before next Saturday."
#
# Candidates: SCHEDULED rows with no score and a source id that are either
# STALE (kickoff more than STALE_H past) or have a TWIN (same home AND away,
# kickoffs within TWIN_H, a different source id). Each candidate's id is
# resolved at the provider (GET /games?id=):
#   * found               -> live: untouched. A stale one is "live, resync
#                            needed" only for a change of STATE the provider
#                            serves and our row lacks (#945, #1001; ARCHITECT,
#                            addenda 365 item 3(b) and 382 item 4): the status,
#                            a score, the kickoff, or the provider_orientation
#                            key a resync would write or remove (served_diff);
#                            status_raw, matchday and stage are annotations
#                            (named, never counted); one whose served state
#                            equals the stored one is "live", nothing to do.
#                            An id that serves ANOTHER GAME, stale or not, is
#                            "live, the id serves another game" (382 item 4(c),
#                            renamed by 383 item 4(a)): another pair (neither
#                            the stored one nor its reverse), or the same pair
#                            under another season (a resync writes another row);
#   * lookup error        -> UNRESOLVED: untouched (never read as absent); the run exits 1 after printing
#                            (addendum 497 step (1); outcome(), at the end of this module);
#   * the provider's placeholder team on a side (THE TWIN GUARD, #1108, addendum 533 item 1) -> the row is no twin of any
#     row (it stands alone in its set), and with no live id it is REFUSED before any date search: no merge, relink or
#     orphan mark, it stays SCHEDULED; a found placeholder row keeps its by-id path below;
#   * NOT FOUND + exactly one twin whose id IS found -> MERGE (keeper = the older
#     row; when the stale row is the keeper it takes the twin's id and state,
#     else the twin keeps its own and the stale id joins its _prev);
#   * NOT FOUND, no twin  -> the provider's games on the row's date ±2 days are
#     searched for the same home AND away team: exactly one, its id held by no
#     row -> RELINK (re-key in place, provider state applied); held by a row
#     outside the twin window, two games, or only home/away swapped -> REFUSED
#     (reported); none -> STALE_ORPHAN (never deleted). A row whose home or away team has no provider id can
#     match nothing in the search, so it plans STALE_ORPHAN too: a classification, counted on its own line, exit 0
#     (497 Q8). One failed search day leaves the set UNRESOLVED (exit 1).
# Dry-run by default; --apply needs a verified .backup (CLI).
STALE_H = 6
TWIN_H = 48
SEARCH_DAYS = 2


def _team_sids(s, source: str, team_ids) -> dict:
    from sqlalchemy import select

    from src.db.schema import Team

    from src.ingestion.team_merge import source_ids

    # every provider id a row answers to: a merged row holds more than one (addendum 44 item 3)
    return {t.id: source_ids(t.external_ids, source)
            for t in s.execute(select(Team).where(Team.id.in_(set(team_ids)))).scalars()}


def _check_allows_orphan(s) -> str | None:
    """SQLite DDL guard: a table created with a CHECK on the status column that
    predates STALE_ORPHAN would reject the mark — refuse it cleanly instead."""
    from sqlalchemy import text

    if s.get_bind().dialect.name != "sqlite":
        return None
    ddl = s.execute(text("SELECT sql FROM sqlite_master WHERE type='table' AND name='matches'")).scalar() or ""
    if "CHECK" in ddl.upper() and "SCHEDULED" in ddl and "STALE_ORPHAN" not in ddl:
        return "the matches table carries a status CHECK constraint without STALE_ORPHAN"
    return None


def orphans(competition_code: str, adapter, source: str = "api_american_football", apply: bool = False,
            now=None, pace=None) -> dict:
    """Plan (and with apply, perform) the orphan actions. Returns the receipt."""
    from sqlalchemy import select

    from src.db.database import session_scope
    from src.db.schema import Competition, Match, MatchStatus
    from src.ingestion.service import IngestionService
    from src.timeutil import utc_now_naive

    now = now or utc_now_naive()
    pace = pace or (lambda: None)
    cache: dict = {}

    def resolve(sid):
        if sid not in cache:
            pace()
            try:
                exists, nm = adapter.get_game(str(sid), competition_code)
                cache[sid] = ("found", nm) if exists else ("absent", None)
            except Exception as e:  # noqa: BLE001 — UNRESOLVED, never absent
                cache[sid] = ("error", f"{type(e).__name__}: {str(e)[:120]}")
        return cache[sid]

    day_cache: dict = {}

    def games_on(day: str):
        if day not in day_cache:
            pace()
            try:
                day_cache[day] = adapter.list_matches(competition_code, date_from=day, date_to=day)
            except Exception as e:  # noqa: BLE001
                day_cache[day] = e
        return day_cache[day]

    out = {"competition": competition_code, "source": source, "applied": apply, "now": now.isoformat()}
    with session_scope() as s:
        out["before"] = state(s, competition_code, source)
        comp = s.execute(select(Competition).where(Competition.code == competition_code)).scalar_one()
        rows = list(s.execute(select(Match).where(Match.competition_id == comp.id)).scalars())
        sid_of = lambda m: (m.external_ids or {}).get(source)  # noqa: E731
        holder = {}
        for m in rows:
            if sid_of(m):
                holder.setdefault(str(sid_of(m)), []).append(m)
        by_pair = defaultdict(list)
        for m in rows:
            if m.status not in (MatchStatus.CANCELLED, MatchStatus.STALE_ORPHAN):
                by_pair[(m.home_team_id, m.away_team_id)].append(m)

        def unplayed(m):
            return m.status == MatchStatus.SCHEDULED and m.home_score is None and m.away_score is None

        def twins(m):
            return [x for x in by_pair[(m.home_team_id, m.away_team_id)]
                    if x.id != m.id and x.utc_date and m.utc_date and sid_of(x) and sid_of(x) != sid_of(m)
                    and abs(x.utc_date - m.utc_date) <= timedelta(hours=TWIN_H)]

        p_ids = placeholder_team_ids(s, comp.sport, source)   # the twin guard (#1108, addendum 533 item 1)

        def edge_twins(m):
            """The component walk's twins: none for a row with the placeholder team on a side, so each such row stands
            alone and no game's two placeholder rows merge (the plan's (b); candidacy keeps twins())."""
            return [] if _has_placeholder_side(m, p_ids) else twins(m)

        stale_cut = now - timedelta(hours=STALE_H)
        cands = sorted((m for m in rows if unplayed(m) and sid_of(m) and m.utc_date
                        and (m.utc_date < stale_cut or twins(m))), key=lambda m: m.id)
        tsid = _team_sids(s, source, [t for m in cands for t in (m.home_team_id, m.away_team_id)])
        plan, claimed = [], set()                        # claimed: live ids a relink already takes
        no_team_sid = []                                 # orphan plans whose home or away team has no provider id

        # PR #270 review 2 (Anthony): uniqueness is decided per CONNECTED COMPONENT of the twin graph
        # (same home+away, kickoffs within TWIN_H, different ids), never candidate by candidate — so no
        # insertion or id order can let one candidate's set hide a competing twin from another.
        comp_of: dict = {}
        for r in sorted((x for grp in by_pair.values() for x in grp if sid_of(x) and x.utc_date), key=lambda x: x.id):
            if r.id in comp_of:
                continue
            comp, stack = [], [r]
            comp_of[r.id] = comp
            while stack:
                x = stack.pop()
                comp.append(x)
                for y in edge_twins(x):
                    if y.id not in comp_of:
                        comp_of[y.id] = comp
                        stack.append(y)
        cand_ids = {m.id for m in cands}

        def entry(x, action, **kw):
            return {"id": x.id, "sid": sid_of(x), "utc": x.utc_date.isoformat(), "home": x.home_team_id,
                    "away": x.away_team_id, "stale": x.utc_date < stale_cut, "action": action, **kw}

        def served(nm):
            """What the provider serves for a live id, from the by-id answer already read (#945; ARCHITECT 2026-11-12,
            addendum 348 item 2: "say what the provider serves for each"): its status as our map reads it, its status
            code verbatim, its score and its kickoff. No further call. An id that answers with no game the adapter
            keeps (non-competitive, or served with no date or no team ids) says so, without claiming which."""
            if nm is None:
                return "the id answers; the adapter kept no game (non-competitive, or no date or team ids)"
            score = None if nm.home_score is None and nm.away_score is None else f"{nm.home_score}-{nm.away_score}"
            return {"status": nm.status.name, "status_raw": nm.status_raw, "score": score,
                    "utc": nm.utc_date.isoformat()}

        def served_diff(x, nm):
            """(state, annotation): what a resync would write on a live row, as the upsert writes it
            (IngestionService._apply_match_updates; the orientation check _scores_by_team), split by ARCHITECT
            2026-11-14 13:38 ET, addendum 382 item 4, verbatim: "THE LABEL "live, resync needed" IS FOR A CHANGE OF
            STATE THE PROVIDER SERVES AND OUR ROW LACKS. (a) What counts, each named when it does: the status, a
            score, the kickoff, and a stored provider_orientation key the upsert would remove on the same pair [...]
            (b) What does NOT count, alone or together: status_raw, matchday and stage. They are annotations of a
            state we already hold; a row that differs only in them reads `live`, and under --sample its line names
            each one that differs ("annotation: status_raw None -> NS"), so nothing is hidden." State: the status and
            the kickoff (always written), a score side (when served), the provider_orientation key (removed on the same
            pair; written on a reversal not yet recorded). Annotation: a served, non-empty status code, matchday or
            stage the row lacks (the writer never blanks a stored one). A REVERSED pair is the same game: its served
            scores are compared in the stored orientation (score_orientation.scores_by_team swaps them so). Returns
            None for a pair that is neither the stored one nor its reverse (382 item 4(c): its own label)."""
            from src.ingestion.score_orientation import PROVIDER_ORIENTATION_KEY, REVERSED
            from src.ingestion.service import SPORT_WIDE_SOURCES, season_year
            hs, as_ = tsid.get(x.home_team_id) or set(), tsid.get(x.away_team_id) or set()
            h_, a_ = str(nm.home_team_source_id), str(nm.away_team_source_id)
            # as score_orientation.orientation decides: SAME first; never REVERSED when one team plays both sides
            same = h_ in hs and a_ in as_
            rev = not same and h_ in as_ and a_ in hs and x.home_team_id != x.away_team_id
            if not (same or rev):
                return None
            state, note = {}, {}
            sy, ny = season_year(x.season), season_year(nm.season)
            if source not in SPORT_WIDE_SOURCES and sy is not None and ny is not None and sy != ny:
                # the upsert updates a stored row of the listing's OWN season only (_match_by_source, addendum 310
                # item 3(b)): an id served under another season writes a new row and leaves this one as it is, so no
                # field of this row is what a resync writes; the id serves another game (383 item 4(a): other_game)
                return {"season": f"{x.season} -> {nm.season}"}, note
            held = (x.external_ids or {}).get(PROVIDER_ORIENTATION_KEY)
            if same and held is not None:          # the upsert REMOVES it (SAME); the odds writers read it (#997)
                state[PROVIDER_ORIENTATION_KEY] = f"{held} -> (removed: the served pair is the stored one)"
            if rev and held != REVERSED:           # a reversal not yet recorded: the upsert writes the key
                state[PROVIDER_ORIENTATION_KEY] = f"{held} -> {REVERSED}"
            if nm.status != x.status:
                state["status"] = f"{x.status.name} -> {nm.status.name}"
            served_sides = ({"home_score": nm.home_score, "away_score": nm.away_score} if same
                            else {"home_score": nm.away_score, "away_score": nm.home_score})   # stored orientation
            for side, v in served_sides.items():
                if v is not None and v != getattr(x, side):
                    state[side] = f"{getattr(x, side)} -> {v}"
            served_utc = (nm.utc_date.astimezone(timezone.utc).replace(tzinfo=None) if nm.utc_date.tzinfo
                          else nm.utc_date)
            if served_utc != x.utc_date:
                state["kickoff"] = f"{x.utc_date.isoformat()} -> {served_utc.isoformat()}"
            for f in ("status_raw", "matchday", "stage"):
                v = getattr(nm, f, None)
                if v not in (None, "") and v != getattr(x, f, None):
                    note[f] = f"{getattr(x, f, None)} -> {v}"
            return state, note

        sport_sids: dict = {}                            # sport -> {team id: provider ids}, read once when needed

        def other_pair(x, nm):
            """382 item 4(c): the stored pair and the served pair, by team id; whether the row records the mismatch.
            The served side is resolved against EVERY team of the sport (the upsert's own _find_team_by_source reads
            them all), never only the candidates' teams: "not stored" means no team carries the id."""
            from sqlalchemy import select

            from src.db.schema import Team
            from src.ingestion.score_orientation import PROVIDER_ORIENTATION_KEY
            if x.sport not in sport_sids:            # one query by sport, never an IN of every team id (Codex)
                from src.ingestion.team_merge import source_ids
                sport_sids[x.sport] = {t.id: source_ids(t.external_ids, source) for t in s.execute(
                    select(Team).where(Team.sport == x.sport)).scalars()}
            every = sport_sids[x.sport]
            ours = lambda sid: sorted(t for t, ss in every.items() if sid in ss) or "not stored"   # noqa: E731
            h_, a_ = str(nm.home_team_source_id), str(nm.away_team_source_id)
            held = (x.external_ids or {}).get(PROVIDER_ORIENTATION_KEY)
            return {"pair": f"stored teams {x.home_team_id} v {x.away_team_id} -> served provider teams {h_} v {a_} "
                            f"(our teams {ours(h_)} v {ours(a_)})",
                    "recorded": f"{PROVIDER_ORIENTATION_KEY} = {held}" if held else "the mismatch is not recorded"}

        def other_game(x, nm):
            """ARCHITECT 2026-11-14 16:29 ET, addendum 383 item 4(a): "live, the id serves another game", one label for
            the #902 class (the provider's id answering for a different game), each line saying which it is: "another
            pair: ..." with both pairs by team id, or "the same pair, season 2026 -> 2027" (a resync writes another row
            and leaves this one, so `live, resync needed` would be false). None when the id serves this row's game."""
            if nm is None:
                return None
            d = served_diff(x, nm)
            if d is None:
                op = other_pair(x, nm)
                return {"game": f"another pair: {op['pair']}", "recorded": op["recorded"]}
            if "season" in d[0]:
                return {"game": f"the same pair, season {x.season} -> {nm.season}"}
            return None

        def live_entry(x, nm):
            g = other_game(x, nm)
            if g:                                        # stale or not (382 item 4(c) and 383 item 4(a) name none)
                return entry(x, "live_other_game", served=served(nm), **g)
            if x.utc_date >= stale_cut:                  # not stale: live, as before (365 item 3(b) splits the stale);
                note = served_diff(x, nm)[1] if nm is not None else {}   # its annotations named too (382 item 4(b)
                return entry(x, "live", served=served(nm), **({"annotation": note} if note else {}))   # names none)
            if nm is None:                               # nothing to compare: never read as equal (law 4)
                return entry(x, "live_resync", served=served(nm),
                             differs={"served": "unknown: the id answers and the adapter kept no game"})
            state, note = served_diff(x, nm)
            extra = {"annotation": note} if note else {}
            if state:
                return entry(x, "live_resync", served=served(nm), differs=state, **extra)
            return entry(x, "live", served=served(nm), **extra)

        def date_search(m):
            hs, as_ = tsid.get(m.home_team_id), tsid.get(m.away_team_id)
            found, swapped, err = [], [], None
            for d in range(-SEARCH_DAYS, SEARCH_DAYS + 1):
                g = games_on((m.utc_date + timedelta(days=d)).strftime("%Y-%m-%d"))
                if isinstance(g, Exception):
                    err = f"{type(g).__name__}: {str(g)[:120]}"
                    continue
                for nm in g:
                    h_, a_ = str(nm.home_team_source_id), str(nm.away_team_source_id)
                    if hs and as_ and h_ in hs and a_ in as_:
                        found.append(nm)
                    elif hs and as_ and h_ in as_ and a_ in hs:
                        swapped.append(nm)
            return list({nm.source_id: nm for nm in found}.values()), swapped, err

        seen_comps = set()
        for m0 in cands:
            comp = comp_of.get(m0.id, [m0])
            if id(comp) in seen_comps:
                continue
            seen_comps.add(id(comp))
            comp = sorted(comp, key=lambda x: x.id)
            ids = [x.id for x in comp]
            cc = [x for x in comp if x.id in cand_ids]
            st_of = {x.id: resolve(sid_of(x)) for x in comp}            # every lookup in the set, first
            errs = [x.id for x in comp if st_of[x.id][0] == "error"]
            if errs:                                                     # incomplete coverage: nobody moves
                why = f"lookup failed for {errs} in candidate set {ids}: {st_of[errs[0]][1]}"
                plan.extend(entry(x, "unresolved", why=why) for x in cc)
                continue
            found = [x for x in comp if st_of[x.id][0] == "found"]
            absent = [x for x in cc if st_of[x.id][0] == "absent"]
            plan.extend(live_entry(x, st_of[x.id][1]) for x in cc if st_of[x.id][0] == "found")
            if not absent:
                continue
            def not_this_game(x):
                """A live twin whose id serves ANOTHER GAME (383 item 4(a), the #902 class): another pair, or the pair
                under another season (Codex on #1005, P1): never a twin to merge into."""
                g = other_game(x, st_of[x.id][1])
                return f"serves another game ({g['game'].split(':')[0]})" if g else None
            other = [(x, why) for x in found for why in [not_this_game(x)] if why]
            if found and other:
                why = (f"the live twin's id {'; '.join(f'{sid_of(x)} {w}' for x, w in other)}: no merge in "
                       f"candidate set {ids} — review")              # each id with its own reason
                plan.extend(entry(x, "refused", why=why) for x in absent)
                continue
            if found:
                if len(comp) == 2 and len(found) == 1 and len(absent) == 1:
                    m, t = absent[0], found[0]
                    plan.append(entry(m, "merge", twin=t.id, twin_sid=sid_of(t), keeper=min(m.id, t.id),
                                      _rows=(m, t)))
                else:
                    why = (f"overlapping candidate set {ids}: {len(comp)} rows, {len(found)} live id(s) "
                           f"{[sid_of(x) for x in found]} — uniqueness not established, review")
                    plan.extend(entry(x, "refused", why=why) for x in absent)
                continue
            # THE TWIN GUARD's date-search half (#1108; 533 Q1): with no live id in the set, an absent candidate with the
            # placeholder team on a side is refused before any search: no relink, no orphan mark, it stays SCHEDULED
            # (law 4), and its other side is never searched alone
            plan.extend(entry(x, "refused", why=PLACEHOLDER_REFUSAL) for x in absent if _has_placeholder_side(x, p_ids))
            absent = [x for x in absent if not _has_placeholder_side(x, p_ids)]
            if not absent:
                continue
            # no live id anywhere in the set: each absent candidate is searched at the provider; one
            # failed search day leaves the WHOLE set unresolved
            searched = [(m, *date_search(m)) for m in absent]
            bad = [(m.id, err) for m, _f, _s, err in searched if err]
            if bad:
                why = (f"provider search incomplete for {[b[0] for b in bad]} in candidate set {ids}: {bad[0][1]}")
                plan.extend(entry(x, "unresolved", why=why) for x in absent)
                continue
            for m, fnd, swapped, _ in searched:
                if len(fnd) > 1:
                    plan.append(entry(m, "refused", why=f"{len(fnd)} provider games for the pair within "
                                f"±{SEARCH_DAYS}d {[n.source_id for n in fnd]}"))
                elif fnd:
                    nm = fnd[0]
                    held = [x.id for x in holder.get(str(nm.source_id), []) if x.id != m.id]
                    if str(nm.source_id) in claimed:
                        plan.append(entry(m, "refused", live_sid=nm.source_id,
                                          why=f"live id {nm.source_id} already taken by another relink in this run"))
                    elif held:
                        plan.append(entry(m, "refused", live_sid=nm.source_id,
                                          why=f"live id {nm.source_id} held by row(s) {held} outside the "
                                              f"{TWIN_H}h twin window — review"))
                    else:
                        claimed.add(str(nm.source_id))
                        plan.append(entry(m, "relink", live_sid=nm.source_id, live_utc=nm.utc_date.isoformat(),
                                          _nm=nm, _row=m))
                elif swapped:
                    plan.append(entry(m, "refused", why=f"provider holds the pair home/away SWAPPED "
                                f"{[n.source_id for n in swapped]}"))
                else:
                    plan.append(entry(m, "orphan", _row=m))
                    if not (tsid.get(m.home_team_id) and tsid.get(m.away_team_id)):
                        no_team_sid.append(m.id)         # 497 Q8: date_search could match nothing; a classification
        out["counts"] = dict(Counter(p["action"] for p in plan))
        out["orphan_no_provider_team_id"] = sorted(no_team_sid)
        out["provider_lookups"] = {"games_by_id": len(cache), "dates_searched": len(day_cache)}
        applied, refused = Counter(), []
        # the merges' newer rows are the ids retired (relink and orphan retire none: the row stays, re-keyed or marked)
        retired = [] if apply else [max(p["id"], p["twin"]) for p in plan if p["action"] == "merge"]
        if apply:
            guard = _check_allows_orphan(s)
            for p in plan:
                if p["action"] == "merge":
                    m, t = p["_rows"]
                    keeper, newer = (m, t) if m.id < t.id else (t, m)
                    nid = newer.id
                    r = merge(s, keeper, newer, source, take_state=(keeper is m), via="orphan-merge")
                    if "refused" in r:
                        refused.append({"id": p["id"], "why": r["refused"]})
                    else:
                        applied["merge"] += 1
                        retired.append(nid)
                elif p["action"] == "relink":
                    m, nm = p["_row"], p["_nm"]
                    ext = dict(m.external_ids or {})
                    stamp_rekey(ext, source, sid_of(m), str(nm.source_id), "orphan-relink")
                    ext[source] = str(nm.source_id)
                    # addendum 295 item 5(a) (#885): the live id lists the pair the SAME (date_search's `found`; a
                    # swapped pair is refused above), so the old id's orientation key goes, as a same listing removes it
                    from src.ingestion.score_orientation import PROVIDER_ORIENTATION_KEY
                    ext.pop(PROVIDER_ORIENTATION_KEY, None)
                    m.external_ids = ext
                    IngestionService._apply_match_updates(m, nm)
                    applied["relink"] += 1
                elif p["action"] == "orphan":
                    if guard:
                        refused.append({"id": p["id"], "why": f"orphan mark refused: {guard}"})
                        continue
                    m = p["_row"]
                    ext = dict(m.external_ids or {})
                    ext[f"{source}_orphaned_at"] = now.isoformat(timespec="seconds")
                    m.external_ids = ext
                    m.status = MatchStatus.STALE_ORPHAN
                    applied["orphan"] += 1
            s.flush()
        else:
            s.rollback()
        out["applied_counts"] = dict(applied)
        out["refused_at_apply"] = refused
        out["retired_ids"] = sorted(retired)
        out["record_rows_on_retired"] = record_rows_on(s, retired)       # addendum 254 item 2(4): a SELECT only
        out["plan"] = [{k: v for k, v in p.items() if not k.startswith("_")} for p in plan]
        out["after"] = state(s, competition_code, source) if apply else out["before"]
    return out


# ---------------------------------------------------------------------------
# THE EXIT (ARCHITECT 2026-11-24 10:03 ET, addendum 497 item 2 step (1), Q1 and Q8; DEV 3's map on #1102, row 8).
# Q8, verbatim: "A dedupe-matches team with no provider id, planned "orphan", is a classification: exit 0, printed and
# counted." Q1, verbatim: "A ROUTINE STATE EXITS 0 AND PRINTS ONE LINE THAT NAMES IT [...] No code of its own [...]
# The line's words are pinned by a test." The failure is the map's: a provider read that raised, planned "unresolved"
# ("UNRESOLVED, never absent"), whether a by-id lookup in the candidate set (orphans' resolve) or a day of the date
# search (games_on). The command prints everything it printed before and plans and writes exactly what it did, then
# prints the outcome lines below, last, and exits 1 when anything is unresolved (refresh-by-id's rule: "Exits 1 when a
# game stayed unresolved (a lookup error ...)"; NOT FOUND is not a failure). The pair path reads no provider: it has
# no unresolved state and exits as before. A merge or an orphan mark refused at apply is reported as before and keeps
# exit 0: neither is a provider read.
EXIT_UNRESOLVED = 1
NOTHING_TO_MERGE_LINE = "dedupe-matches: nothing to merge (no duplicate pairs)"
NO_CANDIDATES_LINE = "dedupe-matches --orphans: nothing to do (no candidates)"


def _ids_text(ids) -> str:
    return ", ".join(str(i) for i in ids)


def unresolved_ids(r) -> list:
    """The stored match ids an --orphans run planned "unresolved" (a provider read failed), sorted."""
    return sorted(p["id"] for p in r.get("plan") or [] if p["action"] == "unresolved")


def unresolved_line(ids) -> str:
    """"dedupe-matches: N unresolved (provider read failed): <ids>", printed only when N > 0."""
    return f"dedupe-matches: {len(ids)} unresolved (provider read failed): {_ids_text(ids)}"


def no_team_id_line(ids) -> str:
    """Q8's classification, printed on every --orphans run, zero included: "dedupe-matches: N stale_orphan planned for a
    team with no provider id (a classification, not a failure)", then ": <ids>" when N > 0."""
    ids = list(ids)
    return (f"dedupe-matches: {len(ids)} stale_orphan planned for a team with no provider id (a classification, "
            f"not a failure)" + (f": {_ids_text(ids)}" if ids else ""))


def every_live_line(n: int) -> str:
    """Q1's routine state where every candidate is `live` (the code's own "nothing to do", addendum 365 item 3(b))."""
    return f"dedupe-matches --orphans: nothing to do (every candidate live: {n})"


def outcome(r, orphans: bool) -> tuple[list, int]:
    """(lines, exit): the run's last lines and its exit. Pair path: the routine line when no pair was found AND nothing
    was refused at detection (find_pairs' report is empty: no 3+ cluster, no same-or-missing-id pair, no swapped
    near-pair, no placeholder pair and no pair whose scores contradict (the twin guard, #1108); a refused duplicate is
    reported for review, not a routine state), exit 0 either way.
    --orphans: the classification line always; the routine line when there was no candidate or every candidate is
    live; the unresolved line LAST when any is unresolved (so a runner's last-line read names it), exit 1."""
    if not orphans:
        return ([NOTHING_TO_MERGE_LINE] if not r.get("pairs") and not r.get("report") else []), 0
    plan = r.get("plan") or []
    lines = [no_team_id_line(r.get("orphan_no_provider_team_id") or [])]
    if not plan:
        lines.append(NO_CANDIDATES_LINE)
    elif all(p["action"] == "live" for p in plan):
        lines.append(every_live_line(len(plan)))
    bad = unresolved_ids(r)
    if bad:
        lines.append(unresolved_line(bad))
    return lines, (EXIT_UNRESOLVED if bad else 0)
