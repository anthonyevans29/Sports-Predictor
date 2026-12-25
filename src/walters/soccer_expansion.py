"""
SOCCER EXPANSION v1 — ONE registered experiment (ARCHITECT 2026-10-07, item 1; GATE-CLASS).
The ruling, verbatim, and the operational definitions: docs/specs/soccer-expansion-v1.md. Registry id
`soccer-expansion-v1` (docs/registry/experiments.json).

    soccer-expansion-gate --preflight   stream receipts only (matches per league-season, the 2023/24 naive
                                        frequencies, stage labels + placement, closing-odds coverage); scores NOTHING
    soccer-expansion-gate               the ONE run: refused unless the registry holds the experiment declared and
                                        unrun AND the spec's open findings are ruled; per-league lines, the
                                        surviving set, the scored-ids sidecar (registry.record_run)
    export-soccer-expansion-shadow      the HOST's shadow export (addendum 178 R6): PD and each DECLARED league of
                                        the four, priced by leagues_candidate.predict_as_of at the run record's frozen
                                        constants (164 item 3; R5: a league not declared has no rows); engine
                                        model_shadow (no Desk call, no order line, no prediction row); the LAST step
                                        of the soccer sync chains (soccer-morning-after: last but for results-tally
                                        --host-export, addendum 230 item 2(b); after every sync), its rows until the
                                        next chain's export (addendum 185 D2; the next fire + EXPORT_WINDOW_MARGIN,
                                        188 item 4); one new file per run, never a row rewritten
    soccer-expansion-shadow-grade       read-only: the shadow's top pick vs the three-way book close
    soccer-expansion-confirm            the confirmation window (ARCHITECT 2026-10-08, addendum 11, item 4): freeze,
                                        substitute, progress, record, on the intl-elo-confirm pattern (section at the
                                        end of this module)

- CANDIDATE: the PRODUCTION soccer model exactly as shipped. Its params (dixon_coles_rho, elo_goal_coeff) are
  resolved at run time from the production model version; no refit, no per-league tuning. The walk is the existing
  leakage-free harness, soccer_backtest.run_soccer_backtest, per league-season from a cold start, at its default
  min_prior, the two test seasons pooled per league (F2); regular-season rounds only (F3); fixtures sharing a kickoff
  predicted before any of them updates the state (F5). A league without a complete stored 2023/24 season is dropped
  before the run (F1).
- GATE, PER LEAGUE: log-loss < naive − 0.010 on the same matches, unrounded, ties reject (F4; crit_ll) AND the
  intl-elo-v2 calibration bands (10pp bands, gated at n >= 100, ±5pp, three pairs per match:
  nhl_backtest.calibration_bands). RPS reported. Naive = that league's OWN H/D/A frequencies over its 2023/24
  season (frozen; never the test seasons).
- A league that misses its own gate is DROPPED. Verdict PASS iff at least one league survives; it names the set.
- Reported beside the gate, NEVER gated: the same matches against stored closing odds (bookmaker fdcuk_close,
  soccer-odds-history) where held: market log-loss and the >= +5pp positive-edge cohort.
- Nothing here touches PL: PL is not a league of this experiment, the shadow writes no prediction row, and
  nothing enters evaluate / improve / the results tally / the n=30 read.
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from src.timeutil import utc_now_naive

EID = "soccer-expansion-v1"
LEAGUES = ("PD", "SA", "BL1", "FL1", "ELC")
TEST_SEASONS = ("2024/25", "2025/26")
NAIVE_SEASON = "2023/24"
CURRENT_SEASON = "2026/27"
LL_MARGIN = 0.010
MIN_PRIOR = 40                      # the harness default (soccer-backtest --min-prior; run_soccer_backtest)
EDGE_COHORT_PP = 5.0                # reported only: the positive-edge cohort (>= +5pp vs the close)
CLOSE_BOOKMAKER = "fdcuk_close"
ENGINE = "model_shadow"
FILE_PREFIX = "soccer_expansion_shadow_"
# The run file's stamp, to the second (pass-4 findings 0/4): exports_mirror.STAMP, and compare_exports._STAMP, its
# copy, strip `_%Y-%m-%d_%H%M%S` from a name to find its kind (ncaa_shadow's name is stamped so); a finer stamp would
# leave its tail in the kind and break the mirror's newest-per-kind host/latest. Two runs in one second share the
# name: the second refuses (export_shadow's exclusive publish), never an overwrite.
FILE_STAMP = "%Y-%m-%d_%H%M%S"
SHADOW_NOTE = ("SHADOW — soccer-expansion-v1's PD and each declared league of SA, BL1, FL1, ELC (none before its "
               "declaration, addendum 178 R5), priced by leagues_candidate.predict_as_of at the run record's frozen "
               "constants, never the production model (164 item 3). Until CONFIRMED every one of these leagues is "
               "SHADOW: never a Desk call, never an order line, never a prediction row; nothing enters PL's "
               "evaluate / improve / results tally / n=30 read.")

# Points the ruling leaves undefined are FINDINGS for a ruling, listed in the spec (section 7). The one run
# REFUSES while any is open; a ruling closes them by editing this tuple and the spec in a reviewed PR.
# F1-F5 RULED (ARCHITECT 2026-10-07, addendum 3, item B; spec section 7a). F6 RULED (ARCHITECT 2026-10-08,
# addendum 7, item 1; spec section 7b): a league with no gated band is DROPPED, "no gated band".
# R1 RULED (ARCHITECT 2026-10-08, addendum 8, item 1; spec 7b): no new field or schema; the reading of record is the
# entry's `ratified` annotation beside the untouched gate text (F4: the gate's <= is read as strict). Nothing is open.
OPEN_FINDINGS: tuple = ()

# F5 (ruled): for THIS gate the walk predicts every fixture sharing a kickoff timestamp before any of them updates
# the state (run_soccer_backtest batch_same_kickoff; the harness default stays the row-by-row walk).
BATCH_SAME_KICKOFF = True

# F3 (ruled): only regular-season rounds are scored and walked, in the test seasons and in the 2023/24 baseline.
# Match.stage stores api-football's fixture `league.round` verbatim (adapters/api_football.py), e.g.
# "Regular Season - 14". A label the code cannot place refuses the run (never guessed); the architect confirms the
# placement from --preflight before the run.
REGULAR_ROUND = re.compile(r"Regular Season - \d+")                 # full match, case-sensitive, as stored
PLAYOFF_ROUND = re.compile(r"\b(play-?offs?|play offs?|relegation|promotion|championship round|quarter-finals?"
                           r"|semi-finals?|finals?)\b", re.IGNORECASE)


def placement(label: str | None) -> str | None:
    """A stored stage / round label -> "regular" | "playoff" | None (cannot place: the run refuses). Pure.
    "regular" only for the exact api-football league-round form "Regular Season - <n>"; "playoff" only for a label
    naming a play-off, relegation / promotion / championship round or a (quarter- / semi-) final; anything else,
    NULL or empty included, is None."""
    if not label:
        return None
    if REGULAR_ROUND.fullmatch(label):
        return "regular"
    if PLAYOFF_ROUND.search(label):
        return "playoff"
    return None


def is_regular(label: str | None) -> bool:
    """The walk's stage filter for this gate (run_soccer_backtest stage_filter)."""
    return placement(label) == "regular"


class ExpansionRefused(RuntimeError):
    pass


def _reservation_default() -> str:
    from src.walters import registry as reg
    return os.path.join(os.path.dirname(reg.LEDGER), f"{EID}.started.json")


# Codex on #326: the one run RESERVES the gate (an exclusive create) after its pre-checks and before the first
# test-season read, so an interrupted, failed or concurrent run cannot read the sealed seasons a second time. A
# reservation without a recorded run refuses every later attempt until the architect rules (fails closed).
RESERVATION = None                  # None = docs/registry/<EID>.started.json (tests point it at a tmp path)


def reservation_path() -> str:
    return RESERVATION or _reservation_default()


def reserve(meta: dict | None = None, no_fetch: bool = False, echo=None) -> str:
    """The exclusive create, after the cross-ref guard (#329 RULED 2026-10-08): a cohort, run record or reservation
    of this experiment on any ref the clone knows refuses, naming the ref and the commit."""
    from src.walters import registry as reg
    p = reservation_path()
    if os.path.exists(p):
        raise ExpansionRefused(_reserved_why(p))
    try:
        receipt = reg.cross_ref_guard(EID, no_fetch=no_fetch)
    except reg.RegistryError as e:
        raise ExpansionRefused(str(e))
    if echo:
        echo(receipt)
    try:
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ExpansionRefused(_reserved_why(p))
    with os.fdopen(fd, "w") as f:
        json.dump({"id": EID, "started_at": utc_now_naive().strftime("%Y-%m-%dT%H:%M:%SZ"), **(meta or {})}, f)
        f.write("\n")
    return p


def _reserved_why(p: str) -> str:
    try:
        with open(p) as f:
            at = json.load(f).get("started_at", "?")
    except (OSError, ValueError):
        at = "?"
    return (f"{EID}: a run was started at {at} ({os.path.relpath(p)}) and the test seasons may have been read; "
            "it is the one run, recorded or not. Nothing reruns without an architect ruling")


# ------------------------------------------------------------------ pure --

def ll3(p: float) -> float:
    return -math.log(max(p, 1e-12))


def naive_from(outcomes) -> dict | None:
    """H/D/A frequencies from a 2023/24 outcome list ("H"/"D"/"A"). None when empty (finding F1)."""
    c = Counter(outcomes)
    n = sum(c.values())
    if not n:
        return None
    return {"H": c["H"] / n, "D": c["D"] / n, "A": c["A"] / n, "n": n}


def league_gate(results: list[dict], naive: dict) -> dict:
    """One league's gate over its scored test matches (soccer_backtest result rows). Pure.
    F4 (ruled, TIES REJECT): crit_ll iff ll_model < ll_naive - LL_MARGIN on unrounded values; equality fails."""
    from src.walters.evaluation import rps_1x2
    from src.walters.nhl_backtest import calibration_bands

    n = len(results)
    if not n:
        return {"n": 0, "verdict": "DROPPED — no scored matches", "survives": False}
    key = {"H": "p_home", "D": "p_draw", "A": "p_away"}
    ll_m = sum(ll3(r[key[r["actual"]]]) for r in results) / n
    ll_n = sum(ll3(naive[r["actual"]]) for r in results) / n
    rps_m = sum(rps_1x2(r["p_home"], r["p_draw"], r["p_away"], r["actual"]) for r in results) / n
    rps_n = sum(rps_1x2(naive["H"], naive["D"], naive["A"], r["actual"]) for r in results) / n
    pairs = [(r[key[o]], int(r["actual"] == o)) for r in results for o in "HDA"]
    bands = calibration_bands(pairs)
    crit_ll = ll_m < ll_n - LL_MARGIN                     # F4: strict, no tolerance; a tie rejects
    gated = [b for b in bands if b["gated"]]
    # F6 (ruled 2026-10-08): no band at >= 100 observations FAILS the bands criterion (DROPPED, "no gated band");
    # a league never passes on log-loss alone. The intl, NHL and NCAA gates keep their recorded rule.
    crit_bands = bool(gated) and all(b["ok"] for b in gated)
    ok = crit_ll and crit_bands
    why = [w for w, good in (("log-loss margin", crit_ll),
                             ("no gated band" if not gated else "calibration", crit_bands)) if not good]
    return {"n": n, "ll_model": ll_m, "ll_naive": ll_n, "bar": ll_n - LL_MARGIN, "rps_model": rps_m,
            "rps_naive": rps_n, "bands": bands, "crit_ll": crit_ll, "crit_bands": crit_bands,
            "survives": ok, "verdict": "PASS" if ok else "DROPPED — " + ", ".join(why)}


def overall(per_league: dict, dropped_before_run: dict | None = None) -> dict:
    """PASS iff at least one league survives its own gate; the verdict names the surviving set. Pure.
    `dropped` = leagues that ran and missed their own gate; `dropped_before_run` (F1) = code -> reason for leagues
    with no complete stored 2023/24 baseline, never read, never a FAIL, named separately in the verdict text."""
    pre = dict(dropped_before_run or {})
    surv = [c for c in LEAGUES if c not in pre and (per_league.get(c) or {}).get("survives")]
    verdict = ("PASS — surviving set " + ", ".join(surv)) if surv else "FAIL — no league survives"
    if pre:
        verdict += (f" · dropped before the run (no complete stored {NAIVE_SEASON} baseline; not gated): "
                    + "; ".join(f"{c} ({pre[c]})" for c in LEAGUES if c in pre))
    return {"surviving": surv, "dropped": [c for c in LEAGUES if c not in surv and c not in pre],
            "dropped_before_run": pre, "verdict": verdict}


def market_side(results: list[dict], closes: dict[int, dict]) -> dict | None:
    """REPORTED, NEVER GATED: the same scored matches against de-vigged closing odds where held.
    closes: match_id -> {"HOME", "DRAW", "AWAY"} decimal prices. Pure."""
    key = {"H": ("p_home", "HOME"), "D": ("p_draw", "DRAW"), "A": ("p_away", "AWAY")}
    j = []
    for r in results:
        p = closes.get(r["match_id"])
        if not p or not {"HOME", "DRAW", "AWAY"} <= set(p):
            continue
        inv = {k: 1.0 / p[k] for k in ("HOME", "DRAW", "AWAY")}
        t = sum(inv.values())
        j.append((r, {k: v / t for k, v in inv.items()}))
    if not j:
        return None
    n = len(j)
    cohort = []
    for r, mk in j:
        rk, sel = max((key["H"], key["D"], key["A"]), key=lambda x: r[x[0]])
        edge = (r[rk] - mk[sel]) * 100
        if edge >= EDGE_COHORT_PP - 1e-9:
            cohort.append((edge, key[r["actual"]][1] == sel))
    return {"n_priced": n, "n_unpriced": len(results) - n,
            "ll_model": sum(ll3(r[key[r["actual"]][0]]) for r, _ in j) / n,
            "ll_market": sum(ll3(mk[key[r["actual"]][1]]) for r, mk in j) / n,
            "edge_cohort": {"min_edge_pp": EDGE_COHORT_PP, "n": len(cohort),
                            "hits": sum(1 for _, h in cohort if h),
                            "mean_edge_pp": (sum(e for e, _ in cohort) / len(cohort)) if cohort else None}}


# ------------------------------------------------------------ registry --

def declared_unrun():
    """The registry entry, refusing unless declared and unrun (the test seasons are read ONCE)."""
    from src.walters import registry as reg
    e = reg.get(EID)
    if e is None or e.get("status") != "declared" or e.get("run") is not None:
        raise ExpansionRefused(f"{EID} must be declared and unrun in the registry "
                               f"(status {e.get('status') if e else 'absent'}): the test seasons are read once")
    if os.path.exists(reservation_path()):
        raise ExpansionRefused(_reserved_why(reservation_path()))
    return e


def guards_backtest(competition_code: str, season=None, through: datetime | None = None) -> str | None:
    """soccer-backtest on a league of this experiment is refused while it is declared and unrun: an ad-hoc
    read would spend the test seasons outside the one run. None = allowed.
    THE LEAGUES' WINDOW FENCE (ARCHITECT 2026-10-30 09:30 ET, addendum 178 R8, verbatim: "FENCED: after a declaration
    the window's outcomes have one reader, the cohort reader; guards_backtest refuses any other read of them until
    the verdict is recorded (the NCAA fence's precedent)."): for PD, SA, BL1, FL1 or ELC (leagues_window.DECLARATION_IDS;
    PD by ARCHITECT 2026-11-02, addendum 222 item 4(b)) with no verdict recorded, a walk of `season` 2026/27, or of every season (None), is refused naming the cohort
    reader, unless it is cut at `through` at or before the league's cut: its entry's declared_at, or with no entry
    leagues_window.PRE_DECLARATION_CUT, 2026-10-30T15:00:00Z (the pre-declaration fence, addendum 181 item 1(b)).
    The fence bars any figure of either arm on a window game (a log-loss, a hit, a pick or probability set against
    an outcome) and never bars reading a result as data (ARCHITECT 2026-10-30, addendum 181 item 4)."""
    from src.walters import registry as reg
    if (competition_code or "").upper() not in LEAGUES:
        return None
    e = reg.get(EID)
    if e is not None and e.get("run") is None:
        return (f"{competition_code} is a {EID} league, declared and unrun: its test seasons are read once, by "
                "soccer-expansion-gate (docs/specs/soccer-expansion-v1.md)")
    from src.walters.leagues_window import fence_refusal
    return fence_refusal(competition_code, season, through)


# ------------------------------------------------------------- the DB --

def _comp(s, code):
    from sqlalchemy import select
    from src.db.schema import Competition
    return s.execute(select(Competition).where(Competition.code == code)).scalar_one_or_none()


def _outcome(m) -> str | None:
    if m.home_score is None or m.away_score is None:
        return None
    return "H" if m.home_score > m.away_score else "A" if m.home_score < m.away_score else "D"


def _season_rows(s, code: str, season: str, *cols):
    """(competition stored?, rows) for a league-season, STALE_ORPHAN rows excluded (never a fixture, ARCHITECT
    2026-10-03). Only the requested columns are selected."""
    from sqlalchemy import select
    from src.db.schema import Match, MatchStatus
    c = _comp(s, code)
    if c is None:
        return False, []
    return True, s.execute(select(*cols).where(Match.competition_id == c.id, Match.season == season,
                                               Match.status != MatchStatus.STALE_ORPHAN)).all()


def stage_census(s, code: str, season: str) -> list[tuple[str | None, int, str | None]]:
    """F3: every distinct stored stage / round label of a league-season (STALE_ORPHAN excluded) with its count and
    its placement, sorted by label. Labels and counts only: no score or outcome is read."""
    from src.db.schema import Match
    _, rows = _season_rows(s, code, season, Match.stage)
    cnt = Counter(r.stage for r in rows)
    return [(lab, n, placement(lab)) for lab, n in sorted(cnt.items(), key=lambda kv: (kv[0] is None, kv[0] or ""))]


def unplaced(s) -> list[str]:
    """F3: every label of the five leagues' 2023/24 and test seasons the code cannot place. Any one refuses the run."""
    return [f"{c} {se} {lab!r} ({n})" for c in LEAGUES for se in (NAIVE_SEASON, *TEST_SEASONS)
            for lab, n, pl in stage_census(s, c, se) if pl is None]


def baseline_complete(s, code: str) -> tuple[bool, str]:
    """F1: is the league's 2023/24 season COMPLETELY stored? Operational definition (a reading, spec section 7a):
    over the season's stored regular-season rows (STALE_ORPHAN excluded), at least one exists, every one is
    FINISHED with both scores, and they form a full double round-robin: T distinct clubs, exactly T*(T-1) rows,
    every ordered (home, away) pair once. Returns (complete, reason). Whether a score is stored is checked; no
    score or outcome is read."""
    from src.db.schema import Match, MatchStatus
    stored, rows = _season_rows(s, code, NAIVE_SEASON, Match.stage, Match.status, Match.home_team_id,
                                Match.away_team_id, Match.home_score.isnot(None).label("hs"),
                                Match.away_score.isnot(None).label("as_"))
    if not stored:
        return False, "competition not stored"
    reg = [r for r in rows if is_regular(r.stage)]
    if not reg:
        return False, f"no regular-season row stored for {NAIVE_SEASON}"
    teams = {r.home_team_id for r in reg} | {r.away_team_id for r in reg}
    t, n = len(teams), len(reg)
    unfinished = sum(1 for r in reg if r.status != MatchStatus.FINISHED or not (r.hs and r.as_))
    pairs = len({(r.home_team_id, r.away_team_id) for r in reg})
    if unfinished or n != t * (t - 1) or pairs != n:
        return False, (f"{NAIVE_SEASON} incomplete: {n} regular-season rows, {t} clubs (a double round-robin is "
                       f"{t * (t - 1)}), {pairs} distinct home/away pairs, {unfinished} not finished with both scores")
    return True, f"{NAIVE_SEASON} complete: {n} regular-season rows, {t} clubs, all finished with both scores"


def naive_for(s, code: str) -> dict | None:
    """That league's own 2023/24 H/D/A frequencies over its REGULAR-SEASON rows (F3), finished and scored. None =
    nothing stored. The run only uses it for a league whose 2023/24 is complete (F1)."""
    from sqlalchemy import select
    from src.db.schema import Match, MatchStatus
    c = _comp(s, code)
    if c is None:
        return None
    ms = s.execute(select(Match).where(Match.competition_id == c.id, Match.season == NAIVE_SEASON,
                                       Match.status == MatchStatus.FINISHED)).scalars()
    return naive_from([o for o in (_outcome(m) for m in ms if is_regular(m.stage)) if o])


def _walk_rows(s, code: str, season: str):
    """The rows the gate's walk reads, from fixture order and team ids only: FINISHED, both scores stored, a
    kickoff, regular-season (F3). Sorted by kickoff exactly as the walk sorts them. No score is read."""
    from sqlalchemy import select
    from src.db.schema import Match, MatchStatus
    c = _comp(s, code)
    if c is None:
        return []
    rows = s.execute(select(Match.id, Match.utc_date, Match.stage, Match.home_team_id, Match.away_team_id).where(
        Match.competition_id == c.id, Match.season == season, Match.status == MatchStatus.FINISHED,
        Match.home_score.isnot(None), Match.away_score.isnot(None), Match.utc_date.isnot(None))).all()
    rows = [r for r in rows if is_regular(r.stage)]
    rows.sort(key=lambda r: r.utc_date)
    return rows


def finished_count(s, code: str, season: str) -> int:
    """Regular-season (F3) finished matches with both scores stored for a league-season (a count; no outcome is
    read)."""
    return len(_walk_rows(s, code, season))


def scoreable_count(s, code: str, season: str, min_prior: int = MIN_PRIOR,
                    batch_same_kickoff: bool = BATCH_SAME_KICKOFF) -> int:
    """How many matches the gate's walk WOULD score for a league-season, from fixture order and team ids only (Codex
    on #326). It mirrors run_soccer_backtest's predicate on the same rows (finished, both scores, regular-season,
    sorted by kickoff): row-by-row, a row is scored once >= min_prior rows precede it and both its teams appear
    among them; batched (F5, the gate's mode), "precede" means a strictly earlier kickoff. No score is read."""
    rows = _walk_rows(s, code, season)
    seen, n, i = set(), 0, 0
    while i < len(rows):
        j = i + 1
        if batch_same_kickoff:
            while j < len(rows) and rows[j].utc_date == rows[i].utc_date:
                j += 1
        for r in rows[i:j]:
            if i >= min_prior and r.home_team_id in seen and r.away_team_id in seen:
                n += 1
        for r in rows[i:j]:
            seen.update((r.home_team_id, r.away_team_id))
        i = j
    return n


def preflight(s) -> dict:
    """Stream receipts, scoring NOTHING: per league, stored matches per season and status, every stage / round label
    per league-season with its count and placement (F3), the 2023/24 completeness verdict (F1), the 2023/24 naive
    frequencies, and closing-odds coverage on the test seasons. Counts only: no test-season OUTCOME is read."""
    from sqlalchemy import func, select
    from src.db.schema import Match, Odds
    out = {}
    for code in LEAGUES:
        c = _comp(s, code)
        if c is None:
            out[code] = {"stored": False, "baseline": (False, "competition not stored")}
            continue
        seasons = {}
        for season in (NAIVE_SEASON, *TEST_SEASONS, CURRENT_SEASON):
            rows = s.execute(select(Match.status, func.count()).where(
                Match.competition_id == c.id, Match.season == season).group_by(Match.status)).all()
            seasons[season] = {getattr(st, "value", str(st)): n for st, n in rows}
        stages = {se: stage_census(s, code, se) for se in (NAIVE_SEASON, *TEST_SEASONS)}
        test_ids = select(Match.id).where(Match.competition_id == c.id, Match.season.in_(TEST_SEASONS))
        closes = s.execute(select(func.count(func.distinct(Odds.match_id))).where(
            Odds.match_id.in_(test_ids), Odds.bookmaker == CLOSE_BOOKMAKER, Odds.market == "1X2")).scalar()
        out[code] = {"stored": True, "seasons": seasons, "stages": stages, "baseline": baseline_complete(s, code),
                     "naive": naive_for(s, code), "close_matches": closes}
    return out


def _closes(s, ids) -> dict[int, dict]:
    from sqlalchemy import select
    from src.db.schema import Odds
    out: dict[int, dict] = {}
    if not ids:
        return out
    for o in s.execute(select(Odds).where(Odds.match_id.in_(list(ids)), Odds.bookmaker == CLOSE_BOOKMAKER,
                                          Odds.market == "1X2")).scalars():
        out.setdefault(o.match_id, {})[o.selection] = o.price_decimal
    return out


def run(rho: float, coeff: float, progress=None, meta: dict | None = None, no_fetch: bool = False,
        echo=None) -> dict:
    """The ONE run's computation (the CLI records it). Every pre-check runs BEFORE the reservation and before any
    test-season read, so a refusal never follows a read: open findings; any stage / round label the code cannot
    place (F3); the F1 pre-run drops (a league without a complete stored 2023/24 is dropped, never read; all five
    dropped refuses: nothing to test); a kept league's test season the walk would score nothing in. Then it
    reserves the gate (after the cross-ref guard, #329; no_fetch skips its fetch and says so through `echo`) and
    walks the kept leagues (regular-season rows only, same-kickoff fixtures batched)."""
    if OPEN_FINDINGS:
        raise ExpansionRefused("open findings need a ruling before the run: " + "; ".join(OPEN_FINDINGS))
    from src.db.database import session_scope
    from src.walters.soccer_backtest import run_soccer_backtest

    with session_scope() as s:
        bad = unplaced(s)
        base = {c: baseline_complete(s, c) for c in LEAGUES}
        pre = {c: why for c, (ok, why) in base.items() if not ok}
        kept = [c for c in LEAGUES if c not in pre]
        naives = {c: naive_for(s, c) for c in kept}
        # Codex on #326: a season the walk would score nothing in is refused here, before any read. The predicate
        # is the walk's own (>= MIN_PRIOR earlier rows AND both teams among them), from fixture order and team ids
        empty = [f"{c} {se} ({finished_count(s, c, se)} finished regular-season, 0 scoreable at min_prior "
                 f"{MIN_PRIOR})" for c in kept for se in TEST_SEASONS if scoreable_count(s, c, se) == 0]
        s.rollback()
    if bad:                          # F3: never guessed
        raise ExpansionRefused("stage / round labels the code cannot place (F3; run --preflight, the architect "
                               "confirms placement): " + "; ".join(bad))
    if not kept:
        raise ExpansionRefused(f"every league is dropped before the run (no complete stored {NAIVE_SEASON}, F1): "
                               + "; ".join(f"{c} ({pre[c]})" for c in LEAGUES) + " — nothing to test")
    if empty:                        # checked BEFORE any league is scored: a refusal never follows a read
        raise ExpansionRefused(f"too few finished matches stored for {', '.join(empty)} (or the season string differs "
                               "from the stored one): run --preflight; missing data is never a silent DROP")
    missing = [c for c in kept if naives[c] is None]
    if missing:                      # unreachable for a complete season; kept as a law-4 guard, still pre-read
        raise ExpansionRefused(f"no stored {NAIVE_SEASON} outcomes for {', '.join(missing)}: naive undefined")
    reserve({"rho": rho, "elo_goal_coeff": coeff, "dropped_before_run": pre, **(meta or {})}, no_fetch=no_fetch,
            echo=echo)
    # from here on, the one read is spent
    per, scored = {}, []
    for code in kept:
        res = []
        for season in TEST_SEASONS:
            got = run_soccer_backtest(code, season, MIN_PRIOR, dixon_coles_rho=rho, elo_goal_coeff=coeff,
                                      sealed_read=True, stage_filter=is_regular,
                                      batch_same_kickoff=BATCH_SAME_KICKOFF) or []
            if not got:              # law 4: missing data is never a silent DROP
                raise ExpansionRefused(f"{code} {season}: no scored matches (not stored, or season string differs "
                                       "from the stored one); run --preflight")
            res += got
        g = league_gate(res, naives[code])
        with session_scope() as s:
            g["market"] = market_side(res, _closes(s, [r["match_id"] for r in res]))
            s.rollback()
        g["naive_freq"] = naives[code]
        per[code] = g
        scored += [r["match_id"] for r in res]
        if progress:
            progress(code, g)
    return {"per_league": per, **overall(per, pre), "scored_ids": scored}


# ------------------------------------------------------------- shadow --

def _status_label(e: dict | None, code: str) -> str:
    if e is None:
        return "NOT DECLARED"
    if not e.get("run"):
        return "DECLARED — gate not run"
    res = e["run"].get("result") or {}
    pre = res.get("dropped_before_run") or {}
    if code in pre:   # F1: dropped before the run, no per_league entry (Codex on #395)
        return f"DROPPED before the run — {pre[code]}"
    pl = (res.get("per_league") or {}).get(code) or {}
    v = (e.get("verdict") or {}).get("verdict")
    league = pl.get("verdict", "?")
    if league != "PASS":   # addendum 24 item 5: a dropped league's row ends at its own outcome (#391)
        return league
    return f"{league} · verdict {v or 'pending'}" + (" · confirmation open" if e.get("status") == "confirming" else "")


# THE EXPORT SWITCH (lane leagues, #322). The shadow's rows are the candidate's, bound to the run record, never the
# production model's:
# - ARCHITECT 2026-10-24, addendum 164 item 3, verbatim in part: "the prospective predictions for SA/BL1/FL1/ELC —
#   and for PD (159 item 6(a)) — are produced by leagues_candidate.predict_as_of from the declaration on, bound to
#   the run record's frozen parameters, never by price_upcoming. Code: the export path switch in the same PR as the
#   daily shadow export (159 item 6(a)), before 11-06."
# - Addendum 159 item 6(a), verbatim: "a daily PD shadow export bound to the candidate (experiment id, the run
#   record's frozen parameters — never the current production parameters — the input cutoff, the prediction stamp,
#   the full three-way distribution, explicit reasons for a missing row), in the chains on both machines".
# - ARCHITECT 2026-10-30 09:30 ET, addendum 178 R5, verbatim: "BEFORE THE DECLARATION the four leagues get no
#   prospective rows (nothing is a shadow before it is declared); after it, predict_as_of rows labelled with the
#   league's declared_at." R6, verbatim in part: "THE EXPORT runs on the HOST only (the writer of record
#   ...) — the laptop never exports a league." (the refusal is the command's, cli.py)
# - 158 item 2(a): "Every row keeps the candidate id, the code sha, the input cutoff and the prediction stamp."
# - 184 item 1: a stage label the code cannot place refuses the league, never a skipped row.
# - ARCHITECT 2026-10-30 12:45 ET, addendum 185 (the export switch's D1-D7 ruled), the points this module carries,
#   each verbatim beside the code it governs: D1 (shadow_bindings), D2 (SYNC_CHAIN_TIMERS, next_chain_run), D4
#   (export_shadow; leagues_window.audit), D6 (shadow_bindings); D7 is the command's (cli.py).
# R1: the stored rows are the cohort reader's AUDIT RECEIPT (leagues_window.stored_rows / audit), read on the file
# prefix, `exported_at`, the row's `competition`, `declared_at`, `match_id`, `utc_date` and the three probabilities.
SHADOW_EXPORTING = "exporting"
SHADOW_NOT_DECLARED = "not declared"
SHADOW_REFUSED = "refused: "
# A bound league whose competition, or whose CURRENT_SEASON, this DB does not store is refused with this cause (law 4:
# "missing data stays null and labeled"; never an exporting league with 0 rows that reads as a quiet window).
SHADOW_NOT_STORED = "not stored: "

# D2, ARCHITECT 2026-10-30 12:45 ET, addendum 185, verbatim: "THE EXPORT RUNS AS THE LAST STEP OF EVERY EXISTING SOCCER
# SYNC CHAIN (soccer-friday 14:00Z, soccer-saturday 10:30 London, soccer-morning-after Sun/Mon/Tue 09:50Z, and
# intl-daily's tail only if a league sync precedes it there — it does not, so not intl-daily): rows for the league's
# fixtures kicking off after that run and before the next chain's, computed on the results the DB holds at that
# moment. No new timer, no daily league sync (declined: a metered provider call for a receipt, and R1 makes the
# recompute the verdict, the rows only its audit). A midweek game no chain precedes gets no row and the reader counts
# it "row missing" (R2's "rows present or missing") — accepted, not a finding."
# 185 D2 IS AMENDED FOR THE WAVE ALONE (ARCHITECT 2026-12-18, addendum 731 item 4(a), verbatim: "Q4: 185 D2 IS AMENDED
# FOR THE WAVE ALONE: six lines on intl-daily, no new timer; no shadow export follows them."): the second wave's six
# sync-matches lines on intl-daily (deploy/hosting/chains.py WAVE_CODES) start no export, and the three timers below
# are unchanged.
# The three timers that start those chains (deploy/hosting/systemd; sp-soccer-friday and sp-soccer-saturday both run
# the soccer-prematch chain), each (timer, chain, its OnCalendar line exactly as the timer file holds it): declared
# once here, pinned to the files by tests/test_leagues_export.py. The chain step (deploy/hosting/chains.py) runs the
# command bare, so its window is strictly after the run and before the next chain's EXPORT: (the run, the next of
# these fires + EXPORT_WINDOW_MARGIN), next_chain_run.
SYNC_CHAIN_TIMERS = (
    ("sp-soccer-friday.timer", "soccer-prematch", "Fri *-*-* 14:00:00 UTC"),
    ("sp-soccer-saturday.timer", "soccer-prematch", "Sat *-*-* 10:30:00 Europe/London"),
    ("sp-soccer-morning-after.timer", "soccer-morning-after", "Sun,Mon,Tue *-*-* 09:50:00 UTC"),
)
# ARCHITECT 2026-10-30 14:50 ET, addendum 188 item 4, verbatim: "THE EXPORT SWITCH — the chain-boundary gap, ruled:
# Code's reading of D2 stands (the window runs to the next chain's EXPORT step, not its fire), the margin a named
# constant EXPORT_WINDOW_MARGIN = 2 h past the next chain's fire, overlaps allowed. And one rule that makes overlaps
# free: NO ROW IS EVER REWRITTEN — each run writes its own dated file (one per run); a fixture covered by two runs has
# two rows; the audit's row for a fixture is the LAST row whose export time is before its kickoff (the lowest
# pending_before by construction), the earlier rows counted as superseded on the audit's line. A run never reads or
# edits another run's file."
# So the chain step's window is (the run, the next of these fires + EXPORT_WINDOW_MARGIN): the next chain's export runs
# after every sync step of its chain (chains.py; the LAST step, but on soccer-morning-after the host's results-tally
# follows it, addendum 230 item 2(b)). The value is the ruling's, not derived here
# from the unit files: a chain whose export runs more than 2 h after its fire leaves the games kicking off between its
# fire + 2 h and its export without a row (the reader's "row missing"; accepted under the ruling, the ledger says so).
# The same `end` bounds the F3 unplaced-label scope (shadow_unplaced). Overlapping rows are free: each run its own
# file (export_shadow), and last_calls and leagues_window.stored_rows take the LAST row before kickoff by exported_at.
# Not covered: a fire systemd runs late on boot (Persistent=true after host downtime) - its gap is "row missing".
EXPORT_WINDOW_MARGIN = timedelta(hours=2)
_ON_CALENDAR = re.compile(r"([A-Za-z]{3}(?:,[A-Za-z]{3})*) \*-\*-\* (\d\d):(\d\d):00 (\S+)")
_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def next_chain_run(now: datetime) -> dict:
    """The next soccer sync chain's run strictly after `now` (naive UTC): {at (naive UTC), timer, chain}, the earliest
    next fire of SYNC_CHAIN_TIMERS. Each OnCalendar line is read in its own zone (zoneinfo: Europe/London's 10:30 is
    09:30Z in summer time and 10:30Z in winter, so a clock change moves it, as systemd moves it). A line this parser
    does not read refuses (ExpansionRefused), never a guessed window."""
    from datetime import timezone
    from zoneinfo import ZoneInfo
    best = None
    for timer, chain, cal in SYNC_CHAIN_TIMERS:
        m = _ON_CALENDAR.fullmatch(cal)
        if m is None or any(d not in _WEEKDAYS for d in m.group(1).split(",")):
            raise ExpansionRefused(f"{timer}: OnCalendar {cal!r} is not a form next_chain_run reads (never guessed)")
        days = {_WEEKDAYS.index(d) for d in m.group(1).split(",")}
        tz = timezone.utc if m.group(4) == "UTC" else ZoneInfo(m.group(4))
        local = now.replace(tzinfo=timezone.utc).astimezone(tz).date()
        for k in range(8):
            d = local + timedelta(days=k)
            if d.weekday() not in days:
                continue
            at = datetime(d.year, d.month, d.day, int(m.group(2)), int(m.group(3)), tzinfo=tz).astimezone(
                timezone.utc).replace(tzinfo=None)
            if at > now:
                if best is None or at < best["at"]:
                    best = {"at": at, "timer": timer, "chain": chain}
                break
    return best


# The reasons a fixture in the window has no row (159 item 6(a): "explicit reasons for a missing row"), each listed
# in the file's `missing` with its match id and kickoff. A league that is not declared or is refused has no fixture
# reasons: its one reason is its binding's state.
MISSING_REASONS = (("before_declared_at", "kicks off at or before the binding's window_opens_at (a declared league: "
                                          "its declared_at, R5, PD's leagues-pd-v1 included, addendum 222 item 4(b); "
                                          "PD with no such entry: the verdict's at; D1)"),
                   ("status_live", "LIVE"), ("status_finished", "finished"), ("status_postponed", "postponed"),
                   ("status_cancelled", "cancelled"), ("status_stale_orphan", "stale orphan (never a fixture)"),
                   ("not_regular", "a play-off round (F3: the candidate walks regular rounds only)"),
                   ("below_min_prior", f"below MIN_PRIOR ({MIN_PRIOR}) finished regular-round games before it"),
                   ("no_strength", "a team with no strength"),
                   # THE ORIENTATION GUARD (#1074; ARCHITECT 2026-12-03, addendum 636 item 2: "the shadow file lists it
                   # as missing with that reason"; addendum 642 item 1 Q5: one reason per mark)
                   ("orientation_reversed", "the provider's listing of the game's id names its pair reversed "
                                            "(provider_orientation reversed): not priced, the row untouched"),
                   ("orientation_mismatch", "the provider's listing of the game's id names neither its pair nor the "
                                            "reverse (provider_orientation mismatch): not priced, the row untouched"))
# the guard's two, printed by id (#1074); the same names as src/walters/training.ORIENTATION_REASONS (a test pins it)
ORIENTATION_REASONS = ("orientation_reversed", "orientation_mismatch")


def shadow_bindings() -> dict[str, dict]:
    """{code: binding} for the five leagues, read from the registry at call time (_reg_paths, leagues_window.
    declaration; never the path registry.get bound when it was defined). A binding: `state` (SHADOW_EXPORTING,
    SHADOW_NOT_DECLARED or SHADOW_REFUSED + why), `candidate`, `declared_at` (the entry's text, verbatim),
    `frozen_constants`, `window_opens_at` (the entry's text, verbatim: the instant a fixture must kick off strictly
    after), `opens_at` (the same instant, naive UTC) and `gate_verdict` (the rows' label). The current production
    model is never read.
    - PD WITH its leagues-pd-v1 entry in the registry (ARCHITECT 2026-11-02 16:35 ET, addendum 222 item 4(b),
      verbatim: "PD gets the window reader and the fence in the SAME PR, on the same code path and the same stamp"):
      bound as the four are (below), through leagues_window.declaration and checked (SURVIVING_RULED lets PD pass),
      so its rows carry candidate leagues-pd-v1, declared_at = window_opens_at = the entry's text (2026-11-02T18:10:00Z)
      and gate_verdict "leagues-pd-v1 · declared <declared_at>": the rows the cohort reader's stored_rows reads for
      PD's window (addendum 222 item 4(a)). The prediction is unchanged (the same predict_as_of at the same run-record
      constants); only the labels are leagues-pd-v1's, and soccer-expansion-v1's confirmation reads no row.
    - PD WITHOUT that entry (a registry from before addendum 220; 159 item 6(a)): soccer-expansion-v1 through
      confirming() (its run record, a PASS verdict, a surviving set holding PD); the constants are the run record's,
      asserted equal to leagues_window.run_record_constants() (one record; a drift is a refusal, never a silent
      difference), read FIRST so a constant that is not a number refuses with run_record_constants' text, never a
      traceback out of confirming()'s float().
    - PD with neither entry in the registry -> SHADOW_NOT_DECLARED, no rows (pass-4 finding 6: the label coverage
      prints, "not declared", never a run-record refusal).
    - SA, BL1, FL1, ELC (R5): no entry -> SHADOW_NOT_DECLARED, no rows; an entry leagues_window.checked refuses (its
      league field, its instant, a surviving league, its constants) -> SHADOW_REFUSED with checked's text, no rows.
    D1 (for PD bound to soccer-expansion-v1, i.e. without its leagues-pd-v1 entry), ARCHITECT 2026-10-30 12:45 ET,
    addendum 185, verbatim: "PD's rows carry BOTH fields, as Code's default:
    declared_at = soccer-expansion-v1's own declaration (2026-10-07T15:17:38Z) and window_opens_at = the verdict's `at`
    (2026-10-09T12:47:39Z), the confirmation rule's own instant ("kickoff strictly after the verdict's at"). The four
    leagues' rows carry declared_at = the entry's and window_opens_at = the same instant (one schema). Any reader that
    ever filters PD rows for membership filters on window_opens_at; none does today."
    D6, verbatim: "ROWS CONTINUE while the declaration checks out, after a verdict either way, Code's default; after a
    REJECT they are the shadow's rows and never a call (the Cockpit's lane as now); a later PR labels them with the
    verdict when one exists." So a recorded verdict for one of the four, or PD's confirmation recorded, changes
    nothing here, and the four's rows carry no verdict label: their gate_verdict is "<id> · declared <declared_at>"
    (the verdict label is that later PR's)."""
    return {code: shadow_binding(code) for code in LEAGUES}


def shadow_binding(code: str) -> dict:
    """One league's binding (shadow_bindings, above): the one function the export binds with and coverage's
    SHADOW_BINDS reads (deploy/hosting/coverage_map.py), so coverage never calls a league SHADOW whose BINDING the
    export refuses (the registry stage: its entry, its instants, the surviving set, the constants). What coverage
    cannot see (pass-3 findings 2/7): export_shadow's two DB-stage refusals, made per run after this binding passes,
    SHADOW_NOT_STORED (no competition or no CURRENT_SEASON game in the DB) and F3 (shadow_unplaced: a label it cannot
    place before the window's end). Neither reads here: this never opens the DB, and coverage reads no export's
    outcome. On a day the export refuses a league at that stage, coverage still prints the league's shadow; the
    command's REFUSED line and exit 2 (the chain's failure page, D7) are that day's signal."""
    from src.walters import leagues_window as lw
    b = {"code": code, "state": None, "candidate": None, "declared_at": None, "window_opens_at": None,
         "frozen_constants": None, "opens_at": None, "gate_verdict": None}
    try:
        # pass-5 review: "not declared" is a fact read from a registry that exists and parses; a missing or
        # unreadable registry file refuses (law 4), never a green, empty chain step
        path = _reg_paths()[0]
        if not os.path.isfile(path):
            raise ExpansionRefused(f"the registry {path} is missing: no binding is read (law 4)")
        try:
            from src.walters import registry as reg
            reg.load(path)
        except (OSError, ValueError) as err:
            raise ExpansionRefused(f"the registry {path} is unreadable ({err.__class__.__name__}): no binding is "
                                   "read (law 4)") from None
        if code == "PD" and lw.declaration(code) is None:     # no leagues-pd-v1 entry: the binding before 222 4(b)
            pe = reg.get(EID, path)
            if not isinstance(pe, dict) or pe.get("id") != EID:  # pass-4 finding 6: no entry is NOT DECLARED (R5),
                b["state"] = SHADOW_NOT_DECLARED                 # as for the four, never a run-record refusal
                return b
            want = lw.run_record_constants()          # first: a non-number refuses here (WindowRefused)
            e, surv, params = confirming()
            if code not in surv:
                raise ExpansionRefused(f"{EID}: the run record's surviving set {surv!r} does not hold {code}")
            mine = {"production_version": str(params["production_version"]), "rho": params["rho"],
                    "elo_goal_coeff": params["elo_goal_coeff"]}
            if mine != want:
                raise ExpansionRefused(f"{EID}: confirming()'s constants {mine!r} differ from "
                                       f"leagues_window.run_record_constants() {want!r}")
            # D1 (above): declared_at = the soccer-expansion-v1 entry's own "declared_at", verbatim, and
            # window_opens_at = its verdict's "at", verbatim. Both must read as UTC instants (law 4); the fixtures
            # must kick off strictly after window_opens_at.
            opens = (e.get("verdict") or {}).get("at")
            if lw.parse_instant(e.get("declared_at")) is None or lw.parse_instant(opens) is None:
                raise ExpansionRefused(f"{EID}: declared_at {e.get('declared_at')!r} or verdict.at {opens!r} "
                                       "is not a UTC instant")
            b.update(candidate=EID, declared_at=e["declared_at"], window_opens_at=opens, frozen_constants=mine,
                     opens_at=lw.parse_instant(opens), gate_verdict=_status_label(e, code))
        else:
            e = lw.declaration(code)
            if e is None:
                b["state"] = SHADOW_NOT_DECLARED
                return b
            at, mine = lw.checked(code, e)
            # D1 (above): window_opens_at = declared_at, the same verbatim text (one schema with PD's)
            b.update(candidate=e["id"], declared_at=e["declared_at"], window_opens_at=e["declared_at"],
                     frozen_constants=mine, opens_at=at,
                     gate_verdict=f"{e['id']} · declared {e['declared_at']}")   # D6: no verdict label yet
    except ExpansionRefused as err:          # leagues_window.WindowRefused included
        b["state"] = SHADOW_REFUSED + str(err)
        return b
    b["state"] = SHADOW_EXPORTING
    return b


def shadow_entry(rows, fixture, constants: dict, opens_at: datetime | None, games=(), prospective: bool = True):
    """One fixture of the shadow export: (prediction, inputs_read) or (None, reason). Pure.
    `rows`: the league-season's finished rows (leagues_candidate._season_rows); `games`: every stored game of the
    league-season (for pending_before); `constants`: the binding's frozen rho and elo_goal_coeff.
    In order: kickoff at or before `opens_at` -> before_declared_at; a status other than SCHEDULED -> status_<value>;
    the provider's mark on the row (#1074: addendum 636 item 2, a game still to play that carries it is not priced;
    read by src/walters/training.orientation_reason, on score_orientation's own readers) -> orientation_reversed /
    orientation_mismatch;
    a play-off round -> not_regular (predict_as_of never checks the fixture's own stage); a label the code cannot
    place REFUSES (ExpansionRefused; 184 item 1: never a skipped row; the export refuses the league before it gets
    here); then leagues_candidate.predict_as_of at the constants -> below_min_prior / no_strength, or the prediction.
    inputs_read: n_prior (the rows walked, leagues_candidate.priors), last_prior_kickoff (formatted as utc_date is)
    and pending_before, D4's count (ARCHITECT 2026-10-30 12:45 ET, addendum 185 D4: "the count of earlier-kickoff games
    of that league not FINISHED at export"), ruled by status, not by time (ARCHITECT 2026-10-30 15:15 ET, addendum
    189 item 3, verbatim: "pending_before counts the league's games with a STORED kickoff strictly earlier than the
    fixture's that are not yet final AND will enter the walk once final: SCHEDULED, LIVE, or FINISHED without a
    result. A POSTPONED game with no new kickoff and a CANCELLED game are NOT counted (R4: a postponed game is not
    placed until re-dated; a cancelled one is excluded by cause — neither is in the walk, so neither makes a later
    row's difference expected). A re-dated game counts by its new kickoff if that is earlier than the fixture's."):
    every regular-round game of `games` with a stored kickoff strictly before the fixture's that leagues_window.
    not_final reads as not final: SCHEDULED, LIVE, or FINISHED with no usable 90-minute result. A re-dated game is
    read by the kickoff the DB stores for it (its new one), so it counts when that is earlier and not when it is
    later. Never counted: a POSTPONED game (its status says it is not placed; R4), a CANCELLED or STALE_ORPHAN game
    (never a fixture or a prior, so it cannot move the recompute), an AWD / WO row (final and released, 181 item 2),
    a play-off round (never walked, F3), and a FINISHED FT / no-raw-code row whose 90-minute score disagrees with its
    stored score (leagues_window.disagrees, #737: PENDING in membership, but FINISHED, and D4 counts games "not
    FINISHED at export"; Code's reading, for the architect). A row with pending_before > 0 may differ from the
    read's recompute: leagues_window.audit lists that difference as EXPECTED, a difference at 0 as a FINDING.
    prospective=False (the parity receipt, leagues_candidate.parity): a finished game, priced as of its kickoff; the
    window, status and mark checks are skipped, the pricing is the same function."""
    from src.walters import leagues_candidate as lc
    from src.walters.leagues_window import not_final
    if prospective:
        if opens_at is not None and fixture.utc_date <= opens_at:
            return None, "before_declared_at"
        st = str(getattr(fixture.status, "value", fixture.status) or "").lower()
        if st != "scheduled":
            return None, f"status_{st}"
        from src.walters.training import orientation_reason     # #1074 (636 item 2): the predict's own reader
        why = orientation_reason(getattr(fixture, "external_ids", None))     # read, never written
        if why is not None:
            return None, why
    pl = placement(fixture.stage)
    if pl == "playoff":
        return None, "not_regular"
    if pl is None:
        raise ExpansionRefused(f"{fixture.id}: stage / round label {fixture.stage!r} the code cannot place (F3; "
                               "addendum 184 item 1: the league refuses, never a skipped row)")
    pred, why = lc.predict_as_of(rows, fixture, constants["rho"], constants["elo_goal_coeff"])
    if pred is None:
        return None, why
    prior = lc.priors(rows, fixture)
    # addendum 189 item 3 (above): by status, by the stored kickoff; not_final never reads POSTPONED or CANCELLED
    pending = sum(1 for g in games if g.id != fixture.id and g.utc_date is not None
                  and g.utc_date < fixture.utc_date and is_regular(g.stage) and not_final(g))
    return pred, {"n_prior": len(prior), "last_prior_kickoff": prior[-1].utc_date.isoformat() if prior else None,
                  "pending_before": pending}


def shadow_unplaced(games, code: str, end: datetime) -> list[str]:
    """F3 for the export (184 item 1): every row that could be a prior or a fixture of this export, kicking off before
    the window's end (or with no kickoff), not stale / cancelled / postponed (never a fixture or a prior), whose
    label placement() cannot place. Membership's "at or before the read clock" rule (leagues_window.membership), not
    the whole-season census leagues_candidate.parity reads. Any one refuses the league."""
    return [f"{code} {CURRENT_SEASON} {m.id} {m.stage!r} "
            + (f"{m.utc_date:%Y-%m-%dT%H:%MZ}" if m.utc_date is not None else "no kickoff")
            for m in games
            if str(getattr(m.status, "value", m.status) or "").lower() not in ("stale_orphan", "cancelled",
                                                                                 "postponed")
            and placement(m.stage) is None and (m.utc_date is None or m.utc_date < end)]


def shadow_prob(p: float) -> float:
    """The shadow export's rounding of a probability (4 places): the one function shadow_row writes with and the
    cohort reader's audit rounds the recompute with (ARCHITECT 2026-10-30, addendum 181 item 5: no tolerance)."""
    return round(p, 4)


def shadow_row(fixture_row: dict, pred, model_version: str, label: str, code: str) -> dict:
    """A greyed shadow row. Pure. No desk, no order, never a prediction."""
    probs = {"home_win": pred.p_home, "draw": pred.p_draw, "away_win": pred.p_away}
    top = max(probs.items(), key=lambda kv: kv[1])
    return {**fixture_row, "competition": code, "engine": ENGINE, "model_version": model_version,
            "gate_verdict": label,
            "prediction": {"home_win_prob": shadow_prob(pred.p_home), "draw_prob": shadow_prob(pred.p_draw),
                           "away_win_prob": shadow_prob(pred.p_away), "top_pick": top[0],
                           "top_pick_prob": shadow_prob(top[1])}}


BINDING_KEYS = ("state", "candidate", "declared_at", "window_opens_at", "frozen_constants")


def export_shadow(now: datetime | None = None, hours: int | None = None,
                  out_dir: str = "exports") -> tuple[str, dict]:
    """The shadow export (the export switch, above): per league, its binding (shadow_bindings); for a binding that
    exports, every stored game of the league-season kicking off in the window, ANY status, through shadow_entry at
    the binding's frozen constants, a row or a `missing` entry with its reason (rows + missing = every in-window
    fixture of an exporting league). A league with a label the code cannot place before the window's end is refused
    (F3, shadow_unplaced; 184 item 1), and so is a bound league this DB does not store (SHADOW_NOT_STORED: its
    competition, or any CURRENT_SEASON game; law 4); the other leagues are still written. Never the production model,
    never a prediction row.
    THE FILE (addendum 188 item 4, EXPORT_WINDOW_MARGIN above: "NO ROW IS EVER REWRITTEN — each run writes its own
    dated file"): exports/soccer_expansion_shadow_<%Y-%m-%d_%H%M%S>.json (FILE_STAMP: to the second of `now`, the
    form the mirror's kind rule strips), published atomically and EXCLUSIVELY (_publish: a temp file, then os.link):
    a name that exists is never overwritten and never edited, a failed write leaves no file under the name; the run
    refuses (ExpansionRefused: the command's REFUSED line, exit 2) and writes nothing. A run never reads another run's
    file.
    THE WINDOW is (now, end), strictly after the stamp (a fixture kicking off at the stamp itself has no row: last_calls
    and leagues_window.stored_rows never read a row stamped at or after its kickoff). end: `hours` given (a manual
    run's explicit override, cli --hours) -> now + hours; else (the chain step, D2 above) the next soccer sync chain's
    fire, next_chain_run(now), plus EXPORT_WINDOW_MARGIN, so a chain run's rows cover the fixtures "kicking off after
    that run and before the next chain's" export (Code's reading, ruled by addendum 188 item 4, above: a kickoff
    between the next fire and the next chain's export step, run within the margin, is in this file, never in neither).
    The header's `window` says which.
    The stamp: `exported_at` = `prediction_stamp` = `input_cutoff` = now.isoformat() (naive UTC), the same form as
    `utc_date` (Match.utc_date.isoformat()), so last_calls and leagues_window.stored_rows compare them as strings.
    input_cutoff is the export instant for a prospective row (the DB state it read: the results stored at `now`; 158
    item 2(a)'s field, as ncaa_shadow's prospective rows set it), never the kickoff: games between the stamp and the
    kickoff are not in its priors, and inputs_read.pending_before counts them. (leagues_candidate.parity's rows, priced
    after the fact on finished games, keep the kickoff as theirs.)
    Additive to the file before the switch: header git_sha, frozen_constants (the run record's), window, bindings,
    missing; rows experiment, candidate, declared_at, window_opens_at (D1), frozen_constants, code_sha, input_cutoff,
    prediction_stamp, inputs_read. `model_version` is the run record's production_version; a declared league's
    `gate_verdict` is "<id> · declared <declared_at>" (D6: no verdict label), PD's is _status_label's.
    D3, ARCHITECT 2026-10-30 12:45 ET, addendum 185, verbatim: "THE COMPARE: no change. A host-only family prints "only
    on host" and the compare morning reads it as #680's section 2 did (explained lines); the masked count from #735
    prints beside it." compare_exports is unchanged."""
    from sqlalchemy import select

    from src.db.database import session_scope
    from src.db.schema import Competition, Match
    from src.walters import leagues_candidate as lc
    from src.walters import leagues_window as lw
    from src.walters import registry as reg
    from src.walters.export import _fixture_row

    now = now or utc_now_naive()
    stamp = now.isoformat()
    if hours is not None:
        end, nxt = now + timedelta(hours=hours), None
        rule = f"--hours {hours} (a manual run's explicit window)"
    else:
        nxt = next_chain_run(now)
        end = nxt["at"] + EXPORT_WINDOW_MARGIN
        rule = (f"until the next soccer sync chain's export ({nxt['chain']}, {nxt['timer']} + EXPORT_WINDOW_MARGIN "
                f"{EXPORT_WINDOW_MARGIN.total_seconds() / 3600:g}h; ARCHITECT 2026-10-30, addendum 185 D2, addendum "
                "188 item 4)")
    sha = lc.code_sha()
    path_, _ = _reg_paths()
    try:
        e = reg.get(EID, path_)
    except (OSError, ValueError):            # Codex on #741: an unreadable registry refuses every binding below
        e = None                             # (shadow_binding), never a traceback before them; the header says so
    try:
        frozen = lw.run_record_constants()
    except (lw.WindowRefused, OSError, ValueError):
        frozen = None                        # every binding refuses without it; the header says unknown (law 4)
    binds = shadow_bindings()
    rows, missing, counts = [], [], {}
    for code in LEAGUES:
        b = binds[code]
        cnt = Counter()
        counts[code] = cnt
        if b["state"] != SHADOW_EXPORTING:
            continue
        with session_scope() as s:
            games = list(s.execute(select(Match).join(Competition, Competition.id == Match.competition_id)
                                   .where(Competition.code == code, Match.season == CURRENT_SEASON)
                                   .order_by(Match.utc_date, Match.id)).scalars())
            if not games:                      # law 4: a league this DB does not hold is never a quiet window
                held = s.execute(select(Competition.id).where(Competition.code == code)).first() is not None
                b["state"] = (SHADOW_REFUSED + SHADOW_NOT_STORED
                              + (f"no {CURRENT_SEASON} game of {code} is stored in this DB" if held else
                                 f"the competition {code} is not stored in this DB")
                              + " (law 4: missing data is labelled, never an empty window)")
                s.rollback()
                continue
            bad = shadow_unplaced(games, code, end)
            if bad:
                b["state"] = (SHADOW_REFUSED + "F3: stage / round labels the code cannot place, kicking off before "
                              "the window's end (never guessed; addendum 184 item 1): " + "; ".join(bad))
                s.rollback()
                continue
            done = lc._season_rows(s, code, CURRENT_SEASON)
            for m in games:
                if m.utc_date is None or not (now < m.utc_date < end):    # strictly after the stamp (above)
                    continue
                pred, x = shadow_entry(done, m, b["frozen_constants"], b["opens_at"], games)
                if pred is None:
                    cnt[x] += 1
                    missing.append({"match_id": m.id, "competition": code, "utc_date": m.utc_date.isoformat(),
                                    "reason": x})
                    continue
                # D4, ARCHITECT 2026-10-30 12:45 ET, addendum 185, verbatim: "A ROW EXPORTED BEFORE AN EARLIER
                # SAME-DAY GAME HAS FINISHED: written, with pending_before (the count of earlier-kickoff games of that
                # league not FINISHED at export) on the row, Code's default. The audit prints two lines, both counted,
                # neither silent (R1 holds): differences on rows with pending_before = 0 are FINDINGS; differences on
                # rows with pending_before > 0 are EXPECTED and listed with the count. A row is never held back (a
                # missing row says less than a labelled one)."
                cnt["priced"] += 1
                r = shadow_row(_fixture_row(s, m, code, Counter(), Counter()), pred,
                               b["frozen_constants"]["production_version"], b["gate_verdict"], code)
                r.update({"experiment": EID, "candidate": b["candidate"], "declared_at": b["declared_at"],
                          "window_opens_at": b["window_opens_at"],
                          "frozen_constants": dict(b["frozen_constants"]), "code_sha": sha,
                          "input_cutoff": stamp, "prediction_stamp": stamp, "inputs_read": x})
                rows.append(r)
            s.rollback()
    path = str(Path(out_dir) / f"{FILE_PREFIX}{now.strftime(FILE_STAMP)}.json")
    doc = {"sport": "soccer", "engine": ENGINE, "experiment": EID,
           "model_version": frozen["production_version"] if frozen else None,
           "gate_verdict": e and e.get("status") or "not declared", "contains_predictions": False,
           "exported_at": stamp,
           "window_hours": hours if hours is not None else round((end - now).total_seconds() / 3600, 2),
           "window": {"after": stamp, "before": end.isoformat(), "rule": rule,
                      "next_chain": ({"at": nxt["at"].isoformat(), "timer": nxt["timer"], "chain": nxt["chain"],
                                      "margin_hours": EXPORT_WINDOW_MARGIN.total_seconds() / 3600}
                                     if nxt else None)},
           "note": SHADOW_NOTE, "git_sha": sha,
           "frozen_constants": frozen,
           "bindings": {c: {k: b[k] for k in BINDING_KEYS if k in b} for c, b in binds.items()},
           "counts": {c: dict(n) for c, n in counts.items()}, "missing": missing,
           "count": len(rows), "predictions": rows}
    _publish(path, json.dumps(doc, indent=2, default=str))
    return path, doc


def _publish(path: str, text: str) -> None:
    """The run's file, atomic and exclusive (addendum 188 item 4: "NO ROW IS EVER REWRITTEN"; pass-4 findings 2/5):
    the whole text goes to a temp file in the same directory, named so no reader's FILE_PREFIX*.json glob sees it
    (a leading '.', a '.tmp' suffix), is fsynced, and is published by os.link(tmp, path), which never overwrites: an
    existing name raises FileExistsError and the run refuses. The temp file is always removed. So a reader sees the
    whole file under its name or no file, never a truncated one. Any OSError on this path (the directory, the write,
    the link) is ExpansionRefused: the command's REFUSED line and exit 2, never a traceback, nothing under `path`."""
    import tempfile
    d, name = os.path.split(path)
    tmp = None
    try:
        Path(d or ".").mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=d or ".")
        mask = os.umask(0)
        os.umask(mask)
        os.fchmod(fd, 0o666 & ~mask)      # the other exports' mode (mkstemp's 0600 would outlive the link)
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:           # the name only (a mkdir clash is the generic line below)
            raise ExpansionRefused(f"{path} already exists: no row is ever rewritten and a run never edits another "
                                   "run's file (ARCHITECT 2026-10-30, addendum 188 item 4)") from None
    except OSError as err:
        raise ExpansionRefused(f"{path} could not be written ({err.__class__.__name__}: {err}); no file is published "
                               "under that name (addendum 188 item 4: whole or not at all)") from None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:               # already gone, or not removable: a dot-named .tmp no reader globs
                pass
    # Known (pass-5 review): a process killed between mkstemp and the unlink (SIGKILL, power loss; no SIGTERM handler
    # runs `finally`) leaves its dot-named .tmp behind. No FILE_PREFIX*.json or *.json reader sees it; a bare listing
    # (pull_exports' skipped names, sp_run's receipt, sp_migrate's pack) does. Housekeeping only; listed in the ledger.


def last_calls(export_dir: str = "exports") -> dict[int, dict]:
    """match_id -> the LAST shadow row written before its kickoff: the latest `exported_at` (naive isoformat, compared
    as text, which orders it in time), never the file name's order; on an equal `exported_at` the later name."""
    out: dict[int, dict] = {}
    for f in sorted(Path(export_dir).glob(f"{FILE_PREFIX}*.json")):
        try:
            doc = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if doc.get("engine") != ENGINE:
            continue
        at = doc.get("exported_at") or ""
        for r in doc.get("predictions") or []:
            mid, ko = r.get("match_id"), r.get("utc_date") or ""
            if mid is None or not at or at >= ko:
                continue
            if mid not in out or at >= out[mid]["exported_at"]:
                out[mid] = {**r, "exported_at": at}
    return out


PICK = {"home_win": "HOME", "draw": "DRAW", "away_win": "AWAY"}


def shadow_grade(days: int = 30, export_dir: str = "exports", now: datetime | None = None) -> dict:
    """READ-ONLY: the shadow's top pick vs the three-way book close (#207 contract), per league.
    The leagues' window fence (ARCHITECT 2026-10-30, addendum 178 R8): a finished 2026/27 game of a declared league
    (PD, SA, BL1, FL1, ELC; verdict not recorded; PD by addendum 222 item 4(b)) kicking off after its declared_at is
    not graded here, only counted (`fenced`): the window's games have one reader, the cohort reader. With no entry the
    cut is leagues_window.PRE_DECLARATION_CUT (addendum 181 item 1(b)); PL and every other competition: unchanged."""
    from src.db.database import session_scope
    from src.db.schema import Match, MatchStatus, Odds
    from src.walters.close import close_1x2, outcomes_for, priced
    from src.walters.leagues_window import fence_cutoff, fenced
    from sqlalchemy import select

    now = now or utc_now_naive()
    per: dict[str, dict] = {}
    lines = []
    cuts: dict = {}
    with session_scope() as s:
        for mid, c in sorted(last_calls(export_dir).items(), key=lambda kv: kv[1].get("utc_date") or ""):
            m = s.get(Match, mid)
            if m is None or m.status != MatchStatus.FINISHED or m.utc_date < now - timedelta(days=days):
                continue
            code = c.get("competition") or "?"
            if code not in cuts:
                cuts[code] = fence_cutoff(code, CURRENT_SEASON)
            if fenced(cuts[code], m):
                per.setdefault(code, {"graded": 0, "priced": 0, "clv": []})
                per[code]["fenced"] = per[code].get("fenced", 0) + 1
                continue
            d = per.setdefault(code, {"graded": 0, "priced": 0, "clv": []})
            d["graded"] += 1
            sel = PICK[c["prediction"]["top_pick"]]
            cl = close_1x2(list(s.execute(select(Odds).where(Odds.match_id == m.id, Odds.market == "1X2"))
                                .scalars()), m.utc_date, outcomes_for(m.sport))
            clv = None
            if priced(cl):
                clv = c["prediction"]["top_pick_prob"] - cl["fair"][sel]
                d["priced"] += 1
                d["clv"].append(clv)
            lines.append(f"  {code:4} {m.away_team.name[:14]:14} @ {m.home_team.name[:15]:15} pick {sel} "
                         f"{c['prediction']['top_pick_prob']:.3f} div="
                         + ("%+.1fpp" % (clv * 100) if clv is not None else "—"))
        s.rollback()
    for d in per.values():
        v = d.pop("clv")
        d["mean_clv_pp"] = round(sum(v) / len(v) * 100, 2) if v else None
    return {"per_league": per, "lines": lines}


# -------------------------------------------------------- confirmation --
# ARCHITECT 2026-10-08, addendum 11, item 4: "By Tuesday: soccer-expansion-confirm (freeze, substitute, progress,
# record) on the intl-elo-confirm pattern." The declared window (registry confirmation_window, verbatim): "the first
# 60 league games of the surviving set kicking off after the verdict, pooled, cohort frozen by fixture id with the
# intl-elo-v2 machinery (unscoreable-only substitution); CONFIRMED iff pooled log-loss <= ln 3 AND < the pooled naive
# - 0.010 on the same games; per-league lines reported, not gated".
#   - the experiment must hold a run record and a PASS verdict; the surviving set is the run record's `surviving`
#     (refused when empty or when the computed run verdict is not PASS);
#   - eligible: a surviving league, a regular-season round (F3; an unplaced label is never guessed), kickoff strictly
#     after the verdict's `at`, not in the scored test set, not a stale orphan, ANY status; ordered (kickoff, id);
#   - unscoreable: this experiment's own predicate (addendum 16 item 1: AWD / WO always released; a finished row with
#     no raw code walked and listed), no longer a delegate of intl_shadow._unscoreable;
#   - the read: the gate's walk exactly (run_soccer_backtest per league-season from a cold start, min_prior 40,
#     stage_filter is_regular, F5 batching) at the RUN RECORD's rho / elo_goal_coeff (the candidate as gated, never
#     refit), predict-then-update; only the frozen cohort is scored;
#   - naive: each surviving league's 2023/24 H/D/A as the run record stores it (per_league[code].naive_freq); only
#     when absent, recomputed with naive_for exactly as the gate did, and labelled so.
CONFIRM_RULE = ("first n eligible stored fixtures by (kickoff, id): a surviving league (the run record's set), a "
                "regular-season round (F3), kickoff after the verdict, not in the test set, not a stale orphan, ANY "
                "status (result availability never enters)")
NAIVE_FROM_RECORD = "run record (per_league.naive_freq, the gate's frozen 2023/24 H/D/A)"
NAIVE_RECOMPUTED = "recomputed (naive_for over the stored 2023/24 regular season, exactly as the gate did)"


AWARDED = ("AWD", "WO")     # Q2: decided off the pitch


def unscoreable(m, status: str | None = None) -> bool:
    """THE ONE predicate (Codex P1 round 2 on #373): what the substitution releases is exactly what the confirmation
    walk neither scores nor walks (run_soccer_backtest confirmation_scoring). ARCHITECT 2026-10-08, addendum 16 item 1:
    - Q2 (verbatim): "In this experiment a game finished under AWD or WO is always released, whatever scores the row
      carries. The label says the result was not decided on the pitch, and a stored score on such a row cannot be told
      from an awarded one. It is neither scored nor walked." intl-elo-v2 keeps its own predicate as built
      (intl_shadow._unscoreable); this one no longer delegates to it.
    - C1 (verbatim): "A finished row with no raw status code is not a non-FT row. It is never released and never left
      out of the walk; it is walked and scored as the gate walks it, and it is listed."
    Otherwise as before: cancelled, or finished under a non-FT code (AET / PEN ...) without a 90-minute score."""
    if status is None:
        status = m.status.value if hasattr(m.status, "value") else str(m.status)
    if status == "cancelled":
        return True
    if status != "finished":
        return False
    raw = (m.status_raw or "").strip().upper()
    if raw in AWARDED:
        return True
    if not raw or raw == "FT":                 # C1: no raw code is walked as the gate walks it
        return False
    return m.home_score_90 is None or m.away_score_90 is None


def c2_line(m, names: dict) -> str:
    """C2's line (addendum 16 item 1: "id, kickoff, teams, raw code, scores"), the one formatter walk_census and the
    leagues' cohort reader (leagues_window) list rows with. `names`: {team id: name}; an unknown id prints as itself."""
    s90 = (f"{m.home_score_90}-{m.away_score_90}" if m.home_score_90 is not None and m.away_score_90 is not None
           else "not stored")
    return (f"{m.id} · {m.utc_date:%Y-%m-%dT%H:%MZ} · {names.get(m.home_team_id, m.home_team_id)} v "
            f"{names.get(m.away_team_id, m.away_team_id)} · {m.status_raw or 'raw NULL'} · score "
            f"{m.home_score}-{m.away_score} · 90' {s90}")


def walk_census(s, code: str, season: str) -> dict:
    """C2 (ARCHITECT 2026-10-08, addendum 16 item 1, verbatim): "Progress prints, per league-season walked, the
    finished rows counted by raw code, and lists every row the walk left out under the rule: id, kickoff, teams, raw
    code, scores." The rows are the walk's own (FINISHED, both scores, a kickoff, regular season); no-raw-code rows
    (C1) are listed too. Read-only."""
    from sqlalchemy import select
    from src.db.schema import Match, MatchStatus, Team
    c = _comp(s, code)
    out = {"code": code, "season": season, "by_raw_code": {}, "left_out": [], "no_raw_code": []}
    if c is None:
        return out
    rows = s.execute(select(Match).where(
        Match.competition_id == c.id, Match.season == season, Match.status == MatchStatus.FINISHED,
        Match.home_score.isnot(None), Match.away_score.isnot(None), Match.utc_date.isnot(None))).scalars().all()
    rows = sorted((m for m in rows if is_regular(m.stage)), key=lambda m: (m.utc_date, m.id))
    names = {t.id: t.name for t in s.execute(select(Team).where(Team.id.in_(
        {m.home_team_id for m in rows} | {m.away_team_id for m in rows}))).scalars()} if rows else {}
    cnt = Counter((m.status_raw or "").strip().upper() or "raw NULL" for m in rows)
    out["by_raw_code"] = dict(sorted(cnt.items()))

    out["left_out"] = [c2_line(m, names) for m in rows if unscoreable(m, "finished")]
    out["no_raw_code"] = [c2_line(m, names) for m in rows if not (m.status_raw or "").strip()]
    return out


def _reg_paths() -> tuple[str, str]:
    """The ledger and ids dir, read at call time (tests point them at tmp paths; the real docs/registry/ otherwise)."""
    from src.walters import registry as reg
    return reg.LEDGER, reg.IDS_DIR


def confirming() -> tuple[dict, list[str], dict]:
    """(entry, surviving set, params) — refuses unless the experiment has its run record AND a PASS verdict and the
    run names at least one surviving league. params = the run record's production_version, rho, elo_goal_coeff."""
    from src.walters import registry as reg
    path, _ = _reg_paths()
    e = reg.get(EID, path)
    if e is None or not e.get("run"):
        raise ExpansionRefused(f"{EID} has no run record in docs/registry — the confirmation follows the one run")
    v = (e.get("verdict") or {}).get("verdict")
    if v != "PASS":
        raise ExpansionRefused(f"{EID} has no PASS verdict recorded (verdict {v or 'none'}) — the confirmation "
                               "window opens only on a PASS")
    res = e["run"].get("result") or {}
    surv = list(res.get("surviving") or [])
    if not str(res.get("verdict") or "").startswith("PASS") or not surv:
        raise ExpansionRefused(f"{EID}: the run record names no surviving league (computed verdict "
                               f"{res.get('verdict')!r}) — nothing to confirm")
    bad = [c for c in surv if c not in LEAGUES]
    if bad:
        raise ExpansionRefused(f"{EID}: the run record's surviving set holds {bad}, not leagues of this experiment")
    if res.get("rho") is None or res.get("elo_goal_coeff") is None:
        raise ExpansionRefused(f"{EID}'s run record lacks rho / elo_goal_coeff — the candidate as gated is unknown")
    return e, surv, {"production_version": res.get("production_version"), "rho": float(res["rho"]),
                     "elo_goal_coeff": float(res["elo_goal_coeff"])}


def confirmation_naives(e: dict, surv: list[str], s) -> tuple[dict, dict]:
    """({code: {H, D, A}}, {code: source}): the run record's frozen naive per surviving league; only when it is not
    stored there, naive_for (the gate's own function), labelled. None anywhere refuses (law 4)."""
    per = ((e["run"].get("result") or {}).get("per_league") or {})
    out, src = {}, {}
    for c in surv:
        nv = (per.get(c) or {}).get("naive_freq")
        if nv and all(isinstance(nv.get(k), (int, float)) for k in "HDA"):
            out[c], src[c] = nv, NAIVE_FROM_RECORD
            continue
        nv = naive_for(s, c)
        if nv is None:
            raise ExpansionRefused(f"{c}: no {NAIVE_SEASON} naive in the run record and none stored — naive undefined")
        out[c], src[c] = nv, NAIVE_RECOMPUTED
    return out, src


def eligible_fixtures(s, e: dict, surv: list[str]) -> tuple[list[dict], list[dict]]:
    """(eligible, unplaced): every STORED fixture of a surviving league kicking off after the verdict, WHATEVER ITS
    STATUS, in (kickoff, id) order; regular-season rounds only (F3); test-set ids and stale orphans excluded.
    `unplaced` lists the rows whose stage label the code cannot place (never guessed: a freeze or substitution they
    could precede refuses). Result availability never enters."""
    from sqlalchemy import select
    from src.db.schema import Competition, Match, MatchStatus
    from src.walters import registry as reg
    from src.walters.intl_shadow import _verdict_at

    _, ids_dir = _reg_paths()
    at = _verdict_at(e)
    comps = {c.id: c.code for c in s.execute(select(Competition).where(Competition.code.in_(surv))).scalars()}
    if not comps:
        return [], []
    test_ids = reg._ids_of(e, ids_dir) or set()
    elig, unpl = [], []
    for m in s.execute(select(Match).where(Match.competition_id.in_(list(comps)), Match.utc_date > at,
                                           Match.status != MatchStatus.STALE_ORPHAN)
                       .order_by(Match.utc_date, Match.id)).scalars():
        status = m.status.value if hasattr(m.status, "value") else str(m.status)
        f = {"id": m.id, "kickoff": m.utc_date, "code": comps[m.competition_id], "season": m.season,
             "stage": m.stage, "status": status, "status_raw": m.status_raw,
             "has_score": m.home_score is not None and m.away_score is not None,
             "score_90": (f"{m.home_score_90}-{m.away_score_90}" if m.home_score_90 is not None
                          and m.away_score_90 is not None else None),
             "unscoreable": unscoreable(m, status)}
        pl = placement(m.stage)
        if not (m.season or "").strip():
            # ARCHITECT 2026-10-08, addendum 16 item 1 (4223907748, verbatim): "A fixture of a surviving league with
            # no season, kicking off at or before the 60th or before a replacement, refuses the freeze or the
            # substitution, as an unplaced round label does. Never guessed, never skipped."
            unpl.append({**f, "why": "no season"})
        elif pl is None:
            unpl.append(f)
        elif pl == "regular" and m.id not in test_ids:
            elig.append(f)
    return elig, unpl


def unplaced_through(unpl: list[dict], kickoff) -> list[str]:
    """Unplaced rows kicking off at or before `kickoff`: any one could belong before the chosen fixture."""
    return [f"{f['code']} {f['id']} {f.get('why') or repr(f['stage'])} {f['kickoff']:%Y-%m-%dT%H:%MZ}" for f in unpl
            if f["kickoff"] <= kickoff]


def cohort(e: dict, s, surv: list[str]) -> dict:
    """The FROZEN ids from the registry when frozen; otherwise the provisional first n eligible fixtures (possibly
    fewer than n while the schedule is short). Never depends on results."""
    from src.walters import registry as reg
    _, ids_dir = _reg_paths()
    n = e["confirmation_plan"]["n_games"]
    elig, unpl = eligible_fixtures(s, e, surv)
    try:
        frozen_ids = reg.frozen_cohort(e, ids_dir)
    except reg.RegistryError as err:
        raise ExpansionRefused(str(err))
    if frozen_ids is not None:
        return {"state": "frozen", "ids": frozen_ids, "n_games": n, "eligible_stored": len(elig), "unplaced": unpl}
    return {"state": "provisional", "ids": [f["id"] for f in elig[:n]], "n_games": n,
            "eligible_stored": len(elig), "fixtures": elig[:n], "unplaced": unpl}


def substitutions_due(e: dict, s, surv: list[str]) -> list[dict]:
    """The intl-elo-v2 rule (ARCHITECT 2026-10-02), on this cohort: every UNSCOREABLE cohort fixture is released and
    replaced by the next eligible fixture AFTER the cohort (kickoff order, after every fixture that is or was in the
    cohort, never unscoreable itself, never one already used); the reason is the raw provider code. A postponed /
    scheduled / live fixture, or a FT row still waiting for its score, is never released. Read-only.
    Each item also carries `last`, the (kickoff, id) the replacement was measured from (the latest among the ids that
    are or were in the cohort, as stored at the run), or None: reported only, so --db prints the pick in full before
    anything is written (ARCHITECT 2026-11-23, addendum 453 item 3(d)); the rule is unchanged (453 item 2(b): "AS
    BUILT IS THE RULE")."""
    c = e.get("confirmation_cohort")
    if not c:
        return []
    co = cohort(e, s, surv)
    elig, _ = eligible_fixtures(s, e, surv)
    by_id = {f["id"]: f for f in elig}
    ever = set(co["ids"]) | {int(x["released"]) for x in c.get("substitutions") or []}
    last = max(((by_id[i]["kickoff"], i) for i in ever if i in by_id), default=None)
    pool = [f for f in elig if f["id"] not in ever and not f["unscoreable"]
            and (last is None or (f["kickoff"], f["id"]) > last)]
    orphans = stale_orphans(s, [i for i in co["ids"] if i not in by_id])
    out = []
    for i in co["ids"]:
        f = by_id.get(i) or orphans.get(i)
        if f is None or not f["unscoreable"]:
            continue
        out.append({"released": f, "replacement": pool.pop(0) if pool else None,
                    "reason": STALE_ORPHAN if i in orphans else (f["status_raw"] or f["status"]).upper(),
                    "last": last})
    return out


STALE_ORPHAN = "STALE_ORPHAN"


def stale_orphans(s, ids) -> dict[int, dict]:
    """ARCHITECT 2026-10-08, addendum 16 item 1 (4223907740, verbatim): a cohort fixture that later becomes
    STALE_ORPHAN "will never have a result. It is released and replaced like a cancelled fixture, reason
    STALE_ORPHAN." {id: fixture dict} for the given ids now stored as STALE_ORPHAN. Read-only."""
    from sqlalchemy import select
    from src.db.schema import Competition, Match, MatchStatus
    ids = list(ids)
    if not ids:
        return {}
    out = {}
    for m, code in s.execute(select(Match, Competition.code).join(Competition, Match.competition_id == Competition.id)
                             .where(Match.id.in_(ids), Match.status == MatchStatus.STALE_ORPHAN)).all():
        out[m.id] = {"id": m.id, "kickoff": m.utc_date, "code": code, "season": m.season, "stage": m.stage,
                     "status": "stale_orphan", "status_raw": m.status_raw, "has_score": False, "score_90": None,
                     "unscoreable": True}
    return out


CONFIRM_FENCE_NOTE = ("fenced: a window game of the league's cohort-reader declaration (leagues_window; PD's "
                      "leagues-pd-v1 from 2026-11-02T18:10:00Z, ARCHITECT 2026-11-02 16:35 ET, addendum 222 item 4(b): "
                      "\"the fence must exist before any PD figure can be read\"); not walked or scored here until its "
                      "verdict is recorded; the collision with this confirmation is the architect's to rule")


def confirmation_read(s=None) -> dict:
    """The plan's read so far: the cohort priced by the gate's own walk (per league-season from a cold start, min_prior
    40, regular-season rows, F5 batching, the run record's params), predict-then-update; pooled model log-loss vs the
    pooled naive (each league's frozen 2023/24 H/D/A) − 0.010; per-league lines (reported, not gated).
    THE LEAGUES' WINDOW FENCE (addendum 178 R8; PD in leagues_window.DECLARATION_IDS by ARCHITECT 2026-11-02 16:35 ET,
    addendum 222 item 4(b)): a walked league-season the fence covers (leagues_window.fence_cutoff: leagues-pd-v1's
    declared_at, 2026-11-02T18:10:00Z, until its verdict is recorded) is walked only THROUGH the cut
    (run_soccer_backtest through=: predict-then-update, so every row it returns equals the uncut walk's), and a cohort
    fixture kicking off after the cut is never scored: it stays pending under CONFIRM_FENCE_NOTE and is listed in
    `fenced_window`, so the read is not complete and --record refuses while one stands. Nothing is picked between the
    two lanes: the cohort, its freeze and its substitutions are unchanged; only no fenced figure is read.
    `s` (ARCHITECT 2026-11-23, addendum 453 item 3(d), --db COPY; intl_shadow.confirmation_read's twin, addendum 346):
    a session every read goes through, the walk's included (run_soccer_backtest session=); None reads the app's
    database, as before."""
    from src.db.database import session_scope
    from src.walters.leagues_window import fence_cutoff
    from src.walters.soccer_backtest import run_soccer_backtest

    e, surv, params = confirming()
    copy_s = s

    def first(s):
        co = cohort(e, s, surv)
        elig, unpl = eligible_fixtures(s, e, surv)
        naives, nsrc = confirmation_naives(e, surv, s)
        return co, elig, unpl, naives, nsrc
    if copy_s is None:
        with session_scope() as s:
            co, elig, unpl, naives, nsrc = first(s)
            s.rollback()
    else:
        co, elig, unpl, naives, nsrc = first(copy_s)
    by_id = {f["id"]: f for f in elig}
    want = set(co["ids"])
    priced: dict[int, dict] = {}
    walked = sorted({(by_id[i]["code"], by_id[i]["season"]) for i in want if i in by_id})

    def second(s):
        census = [walk_census(s, code, season) for code, season in walked]     # C2
        orphans = stale_orphans(s, [i for i in want if i not in by_id])
        return census, orphans
    if copy_s is None:
        with session_scope() as s:
            census, orphans = second(s)
            s.rollback()
    else:
        census, orphans = second(copy_s)
    cuts = {(code, season): fence_cutoff(code, season) for code, season in walked}    # None = no fence (R8)
    fenced_ids = sorted((i for i in want if i in by_id and cuts.get((by_id[i]["code"], by_id[i]["season"])) is not None
                         and by_id[i]["kickoff"] is not None
                         and by_id[i]["kickoff"] > cuts[(by_id[i]["code"], by_id[i]["season"])]),
                        key=lambda i: (by_id[i]["kickoff"], i))
    for code, season in walked:
        for r in run_soccer_backtest(code, season, MIN_PRIOR, dixon_coles_rho=params["rho"],
                                     elo_goal_coeff=params["elo_goal_coeff"], stage_filter=is_regular,
                                     batch_same_kickoff=BATCH_SAME_KICKOFF,
                                     confirmation_scoring=True,     # Codex P1s on #373: the substitution rule
                                     through=cuts[(code, season)],  # the window fence (addendum 222 4(b))
                                     session=copy_s) or []:         # None: the app's database (453 item 3(d))
            if r["match_id"] in want:
                priced[r["match_id"]] = r
    key = {"H": "p_home", "D": "p_draw", "A": "p_away"}
    fenced_set = set(fenced_ids)
    scored = sorted((i for i in want if i in priced and i in by_id and not by_id[i]["unscoreable"]
                     and i not in fenced_set), key=lambda i: (by_id[i]["kickoff"], i))
    per: dict[str, dict] = {}
    ll_m = ll_n = 0.0
    for i in scored:
        r, code = priced[i], by_id[i]["code"]
        m, n = ll3(r[key[r["actual"]]]), ll3(naives[code][r["actual"]])
        ll_m, ll_n = ll_m + m, ll_n + n
        d = per.setdefault(code, {"n": 0, "ll_model": 0.0, "ll_naive": 0.0})
        d["n"], d["ll_model"], d["ll_naive"] = d["n"] + 1, d["ll_model"] + m, d["ll_naive"] + n
    for d in per.values():
        d["ll_model"] /= d["n"]
        d["ll_naive"] /= d["n"]
    plan = e["confirmation_plan"]
    pending = sorted(want - set(scored))

    def why(i):
        if i in fenced_set:
            return "fenced"                                    # CONFIRM_FENCE_NOTE (addendum 222 item 4(b))
        f = by_id.get(i)
        if f is None:
            return "stale_orphan" if i in orphans else "not stored as an eligible fixture"
        if f["status"] == "finished" and f["has_score"] and not f["unscoreable"]:
            return "finished, not priced by the walk"          # below min_prior / a club not yet seen: listed, law 4
        return f["status"]
    n = len(scored)
    out = {"n": n, "n_games": plan["n_games"], "bar": plan["bar"], "scored_ids": scored, "surviving": surv,
           "params": params, "naive": {c: {k: naives[c][k] for k in "HDA"} for c in surv}, "naive_source": nsrc,
           "first_game_at": by_id[scored[0]]["kickoff"].strftime("%Y-%m-%dT%H:%M:%SZ") if scored else None,
           "cohort_state": co["state"], "cohort_size": len(co["ids"]), "eligible_stored": co["eligible_stored"],
           "unplaced": [f"{f['code']} {f['id']} {f['stage']!r}" for f in unpl],
           # a DATA NOTE: finished under a non-FT code (AET / PEN / AWD / WO ...): read on the 90' score when stored;
           # one the substitution rule releases is neither scored nor walked
           "non_ft_rows": [f"{f['code']} {f['id']} {f['status_raw']} (90' {f['score_90'] or 'not stored'}"
                           + ("; released, not walked)" if f["unscoreable"] else "; walked on the 90' score)")
                           for f in elig if f["status"] == "finished" and (f["status_raw"] or "").strip()
                           and (f["status_raw"] or "").strip().upper() != "FT"],
           # C1: a finished row with no raw code is walked and scored as the gate walks it, and listed
           "no_raw_code_rows": [f"{f['code']} {f['id']} (score {'stored' if f['has_score'] else 'not stored'})"
                                for f in elig if f["status"] == "finished" and not (f["status_raw"] or "").strip()],
           "pending": [{"id": i, "status": why(i)} for i in pending],
           "release_due": sum(1 for i in pending if ((by_id.get(i) or {}).get("unscoreable") or i in orphans)
                              and co["state"] == "frozen"),
           "census": census,
           "per_league": per,
           # the leagues' window fence (addendum 222 item 4(b)): cohort fixtures after a fenced league's cut, pending
           "fenced_window": [{"id": i, "code": by_id[i]["code"], "kickoff": by_id[i]["kickoff"]} for i in fenced_ids],
           "fence_note": CONFIRM_FENCE_NOTE if fenced_ids else None,
           # recordable only as the WHOLE frozen cohort, every fixture labelled
           "complete": co["state"] == "frozen" and not pending and n == plan["n_games"]}
    if n:
        out.update({"log_loss": ll_m / n, "naive_log_loss": ll_n / n, "reference_log_loss": ll_n / n - LL_MARGIN})
    return out


# ------------------------------------------------------------ --db COPY --
# ARCHITECT 2026-11-23 08:54 ET, addendum 453 item 3(d) (verbatim): "--db COPY on soccer-expansion-confirm, the twin of
# what you built on intl-elo-confirm (346 item 1): the same fence (check_db, no sidecar, mode=ro and immutable=1), the
# copy's path and sha256 printed first, serving the no-flag read, --record and, by (b), --substitute; the registry
# writes land in the laptop checkout's docs/registry as before. With --substitute the pick is printed before anything
# is written, and the evidence gains the copy's file name and sha256. Without --db nothing changes, pinned byte for
# byte. --freeze-cohort with --db stays refused. intl-elo-confirm is not touched."
# The fence is intl-elo-confirm's, called, not changed: mlb_pitchers_gate.check_db, then intl_shadow.copy_sidecars
# (refused beside a -wal, -shm or -journal, before the read and again after it), then each table this read touches
# probed through the same mode=ro + immutable=1 URI; the whole read on mlb_pitchers_gate.readonly_session(copy).
COPY_TABLES = ("competitions", "matches", "teams", "model_versions")


def check_copy(db) -> Path:
    """--db PATH: intl_shadow.check_copy's fence with this read's tables (COPY_TABLES: the cohort, the walk, the C2
    census's team names, the production model's NOTE). mlb_pitchers_gate.check_db unchanged (an existing file, never
    created; never under data/ by resolved path or by identity; never the app's configured database); then refused
    when a -wal, -shm or -journal file sits beside it, or one cannot be checked (intl_shadow.copy_sidecars); then each
    table probed through the mode=ro + immutable=1 URI. A refusal reads nothing and writes nothing."""
    import errno
    import sqlite3

    from src.walters import intl_shadow as us
    from src.walters import mlb_pitchers_gate as mp
    try:
        path = mp.check_db(db)
        try:
            sides = us.copy_sidecars(path)
        except OSError as err:                 # #940 item 1's rule: refused, never a traceback; never read as absent
            hint = "; take the copy under a shorter name" if err.errno == errno.ENAMETOOLONG else ""
            raise mp.GateRefused(f"--db {db}: a sidecar beside it cannot be checked ({err!r}){hint}") from None
        for name in sides:
            raise mp.GateRefused(f"--db {db} has a {name[len(path.name):]} sidecar ({name}): not a fresh .backup "
                                 "copy; immutable=1 would ignore it and read a stale store; take a fresh .backup copy")
        con = mp.open_ro(path)
        try:
            for t in COPY_TABLES:
                try:
                    con.execute(f"SELECT 1 FROM {t} LIMIT 1")
                except sqlite3.Error as e:
                    raise mp.GateRefused(f"--db {db}: the copy cannot be read for table {t} ({e})")
        finally:
            con.close()
    except mp.GateRefused as err:
        raise ExpansionRefused(f"{err}; nothing read, nothing written")
    return path


def open_copy(db) -> tuple[Path, str]:
    """(path, sha256) of a fenced copy (check_copy), hashed before anything is read. A hash that fails is REFUSED."""
    from src.walters import intl_shadow as us
    copy = check_copy(db)
    try:
        sha = us.copy_sha256(copy)
    except OSError as err:
        raise ExpansionRefused(f"--db {copy}: the copy could not be hashed ({err!r}); nothing read, nothing written")
    return copy, sha


def on_copy(copy: Path, sha_before: str, read, nothing: str = "nothing recorded"):
    """read(s) on the copy's mode=ro + immutable=1 session (mlb_pitchers_gate.readonly_session), then intl-elo-confirm
    --db's two checks after the read, while the read's connection is still open: the copy's sha256 again and no
    sidecar beside it. A database error on the copy, a copy that cannot be re-read, a sidecar that appeared (committed
    pages immutable=1 ignored) or a different sha256 is REFUSED, before the caller writes anything (`nothing` names
    what the refusal leaves unwritten). An error the read raises itself (a registry read, a refusal) surfaces as it
    does without --db (#940 item 2's rule)."""
    from sqlalchemy.exc import DBAPIError

    from src.walters import intl_shadow as us
    from src.walters import mlb_pitchers_gate as mp
    try:
        with mp.readonly_session(copy) as s:
            out = read(s)
            try:
                sha_after = us.copy_sha256(copy)
                sides_after = us.copy_sidecars(copy)
            except OSError as err:
                raise ExpansionRefused(f"--db {copy}: the copy could not be re-read after the read ({err!r}); "
                                       f"{nothing}") from None
    except DBAPIError as err:
        raise ExpansionRefused(f"--db {copy}: the copy could not be read ({err.orig!r}); {nothing}")
    if sides_after:
        raise ExpansionRefused(f"--db {copy} changed during the read: {', '.join(sides_after)} appeared beside it, "
                               f"which immutable=1 ignores; {nothing}")
    if sha_after != sha_before:
        raise ExpansionRefused(f"--db {copy} changed during the read (sha256 {sha_before[:16]}… before, "
                               f"{sha_after[:16]}… after): the read is not tied to the printed copy; {nothing}")
    return out
