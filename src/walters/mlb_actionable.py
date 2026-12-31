"""MLB actionable receipt (READ-ONLY): tier x edge-vs-close over graded MLB predictions.

ARCHITECT 2026-10-07 (item 2, read-only receipt, NO policy change). Finding:
"The prediction layer labels a top pick under 53% 'toss-up, no actionable
side' (src/web/preview.py; actionable=false in the export). Desk v1.1 does not
read that flag on MLB (POLICY MLB pMin 0) ... The layers disagree on a rule;
the Desk stands until measured." This module measures it.

Definitions (read from the code, law 1):
- graded prediction: a `predictions` row with a `prediction_outcomes` row whose
  `top_pick_hit` is set (evaluate writes it; tied finals are never graded).
  `predictions` is current-only per match (S13), so there is one per game.
- top pick: max(home, away) with HOME on a tie, the export's and evaluate's rule
  (evaluation.score_winner: hit = p_home >= p_away when home won).
- tier: `src.web.preview.classify_tier(top_p, starter_known)`, with
  starter_known computed exactly as the export does (True on a row carrying
  `factor_breakdown.pitcher_layer` "retired", addendum 601 item 4(f) A1/A22;
  else both `factor_breakdown.{home,away}_starter_known`, default True). Not
  reimplemented.
- the close: `src.walters.close.grading_close` (the one grading definition,
  #167/#207 + the snapshot fallback). Only a BOOK close counts
  (reference == "books"); a kalshi_only close is excluded and counted.
  Unpriced / absent closes are excluded and counted (law 4).
- edge (pp) = (model p on the pick − close fair p on the same side) × 100.
  Buckets: < 0, 0–4, 4–8, 8–15, >= 15 (lower bound inclusive; negative edges get their own bucket,
  ARCHITECT 2026-10-07 addendum 3 D, and their count is also in the header).
- stage: `export.mlb_stage(Match.stage)` — regular / postseason / unknown (null).
- hit − close (pp) = (hit rate − mean close fair p) × 100, with a percentile
  bootstrap 95% CI (games resampled within the cell, B = BOOT_B, seed BOOT_SEED;
  n < 2 -> no CI).
- ROI at the close fair price: stake 1 at decimal odds 1/fair on the pick:
  +(1/fair − 1) on a hit, −1 on a miss; ROI = sum / n.
- blend (Q3 K6, ARCHITECT 2026-10-08: "The #354 receipt splits by that record: blended, model alone, not
  recorded. Nothing is inferred for a row with no record."): read from the prediction's own
  `factor_breakdown.market_blend` (written by predict from that PR on): applied true -> blended, applied false ->
  model alone, no record -> not recorded. Never inferred from the config, the close or the version.
- toss-up splits (#354, ARCHITECT 2026-10-09 addendum 31 item 2): "The parent cohort is the toss-up tier of the
  regular season, included rows ... Two splits of that cohort and no other: by the calendar month of the first
  pitch's date in America/New_York, and by pick side, HOME or AWAY." The first pitch is `Match.utc_date` (naive
  UTC); a row with none is the NO_DATE cell, never dropped. Each split's cells are summed (games, wins) beside the
  parent's; `splits["ok"]` is False when they differ and the CLI then refuses (exit 2, nothing written). The
  regular-season toss-up rows left out for want of a book close (each exclusion reason grade_row records) are
  counted under the same split by reason. The postseason's toss-up rows are one line of their own.
- closing runs with no provider odds (ARCHITECT 2026-10-16, addendum 97 item 2(b), #550/#514): "A tally line in
  mlb-actionable-receipt's postseason split: "closing runs with no provider odds: N of M" — read-only; so the
  postseason record states how often the books reference was absent." A closing run is one
  exports/closing_MLB_<start>.json, the close of its start time (addendum 40 item 2; a second page's file replaces
  the first, addendum 41 item 3). M counts the runs with a postseason row of the season (Match.season and
  export.mlb_stage(Match.stage), read from the DB by the row's match id); N those in which such a row shows no book
  (market.bookmaker_count 0). An unreadable file is counted and named, never guessed.
Writes nothing to the DB.
"""
from __future__ import annotations

import json
import random

TIERS = ("toss-up", "lean", "strong")
BUCKETS = ("<0", "0-4", "4-8", "8-15", ">=15")      # ARCHITECT 2026-10-07 (addendum 3 D): negatives own bucket
STAGES = ("regular", "postseason", "unknown")
BLENDS = ("blended", "model alone", "not recorded")    # Q3 K6: the prediction's own record, nothing inferred
BOOT_B = 10_000
BOOT_SEED = 20261007          # pinned: the ruling's date
SIDES = ("HOME", "AWAY")      # #354: the pick-side split's cells
NO_DATE = "no first-pitch date"     # #354: the month split's own cell for a row without one
ET_ZONE = "America/New_York"
EDGE_ROUND = 9                # float hygiene only: 0.58 - 0.54 must bucket as 4.0pp, not 3.9999999


def edge_bucket(edge_pp: float) -> str:
    """< 0 | 0-4 | 4-8 | 8-15 | >= 15 (pp); each bound belongs to the bucket ABOVE it (0.0 is 0-4)."""
    e = round(edge_pp, EDGE_ROUND)
    if e < 0:
        return "<0"
    if e < 4:
        return "0-4"
    if e < 8:
        return "4-8"
    if e < 15:
        return "8-15"
    return ">=15"


def top_pick(p_home: float, p_away: float) -> tuple[str, float]:
    """The export's / evaluate's top pick: HOME on a tie."""
    return ("HOME", p_home) if p_home >= p_away else ("AWAY", p_away)


def tier_of(top_p: float, factor_breakdown: dict | None) -> dict:
    """The prediction layer's tier, with starter_known derived as export.py derives it: on a row that carries
    factor_breakdown pitcher_layer "retired" it is True, in so many words (ARCHITECT 2026-11-30, addendum 601 item
    4(f) A1, and through it A22: the cap was the 2026 shrink's label and the shrink left the price; never a missing
    key's default, 601 item 4(a)); on a 2026 row both {home,away}_starter_known, default True, as before."""
    from src.models.baseball import pitcher_layer_retired
    from src.web.preview import classify_tier

    fb = factor_breakdown or {}
    if pitcher_layer_retired(fb):
        starter_known = True
    else:
        starter_known = fb.get("home_starter_known", True) and fb.get("away_starter_known", True)
    return classify_tier(top_p, starter_known=starter_known)


def blend_of(factor_breakdown: dict | None) -> str:
    """Q3 K6: 'blended' | 'model alone' | 'not recorded', from factor_breakdown.market_blend.applied ONLY. A row
    with no record (predicted before K6), or a record whose `applied` is not a bool, is 'not recorded'."""
    rec = (factor_breakdown or {}).get("market_blend")
    applied = rec.get("applied") if isinstance(rec, dict) else None
    if applied is True:
        return "blended"
    if applied is False:
        return "model alone"
    return "not recorded"


def month_et(first_pitch) -> str:
    """#354: the calendar month (YYYY-MM) of the first pitch's date in America/New_York; NO_DATE when there is none.
    A naive datetime is UTC (Match.utc_date)."""
    if first_pitch is None:
        return NO_DATE
    from datetime import timezone
    from zoneinfo import ZoneInfo

    t = first_pitch if first_pitch.tzinfo else first_pitch.replace(tzinfo=timezone.utc)
    return t.astimezone(ZoneInfo(ET_ZONE)).strftime("%Y-%m")


def roi_unit(hit: bool, fair: float) -> float:
    """Profit of a 1-unit stake at decimal odds 1/fair."""
    return (1.0 / fair - 1.0) if hit else -1.0


def bootstrap_ci(pairs: list[tuple[int, float]], b: int = BOOT_B, seed: int = BOOT_SEED):
    """Percentile 95% CI (pp) of (hit rate − mean fair) over games resampled within the cell.
    pairs = [(hit 0/1, fair p)]. None when n < 2."""
    k = len(pairs)
    if k < 2:
        return None
    rng = random.Random(seed)
    d = [h - f for h, f in pairs]          # hit − fair per game; the cell statistic is their mean
    stats = [sum(rng.choices(d, k=k)) / k * 100 for _ in range(b)]
    stats.sort()
    return stats[int(0.025 * b)], stats[int(0.975 * b) - 1]


def cell_stats(rows: list[dict], b: int = BOOT_B, seed: int = BOOT_SEED) -> dict:
    """n, mean model p, mean close fair p, hit rate, hit − close (pp) + CI, ROI at close fair."""
    n = len(rows)
    if n == 0:
        return {"n": 0}
    pairs = [(1 if r["hit"] else 0, r["fair"]) for r in rows]
    hit = sum(h for h, _ in pairs) / n
    fair = sum(f for _, f in pairs) / n
    return {"n": n, "model_p": sum(r["model_p"] for r in rows) / n, "fair_p": fair, "hit": hit,
            "hit_minus_close_pp": (hit - fair) * 100, "ci95": bootstrap_ci(pairs, b, seed),
            "roi": sum(roi_unit(r["hit"], r["fair"]) for r in rows) / n}


def grade_row(*, match_id, stage_raw, p_home, p_away, factor_breakdown, hit, close) -> dict:
    """One graded prediction -> a receipt row, or {"excluded": reason}. `close` is grading_close's result."""
    from src.walters.close import priced
    from src.walters.export import mlb_stage

    side, p = top_pick(p_home, p_away)
    t = tier_of(p, factor_breakdown)
    base = {"match_id": match_id, "side": side, "model_p": p, "tier": t["tier"],
            "actionable": t["actionable"],
            "capped_by_starter": t["capped_by_starter"], "stage": mlb_stage(stage_raw) or "unknown", "hit": bool(hit),
            "blend": blend_of(factor_breakdown)}
    if not priced(close):
        return {**base, "excluded": "no close (no pre-first-pitch capture, or unpriced)"}
    if close.get("reference") != "books":
        return {**base, "excluded": f"close is not a book close (reference={close.get('reference')})"}
    fair = close["fair"].get(side)
    if fair is None or not (0.0 < fair < 1.0):
        return {**base, "excluded": "no close fair price on the pick side"}
    edge_pp = (p - fair) * 100
    return {**base, "fair": fair, "edge_pp": edge_pp, "bucket": edge_bucket(edge_pp),
            "close_source": close.get("source")}


def collect(s, season: str = "2026") -> list[dict]:
    """Every graded MLB prediction of the season, one row each (included or excluded). Read-only."""
    from sqlalchemy import select

    from src.db.schema import Match, Prediction, PredictionOutcome, Sport
    from src.walters.close import grading_close

    q = (select(Prediction, PredictionOutcome, Match)
         .join(PredictionOutcome, PredictionOutcome.prediction_id == Prediction.id)
         .join(Match, Match.id == Prediction.match_id)
         .where(Match.sport == Sport.MLB, Match.season == str(season),
                PredictionOutcome.top_pick_hit.isnot(None))
         .order_by(Match.utc_date, Match.id))
    out = []
    for pred, oc, m in s.execute(q).all():
        if pred.home_win_prob is None or pred.away_win_prob is None:
            out.append({"match_id": m.id, "excluded": "prediction has a null side probability"})
            continue
        r = grade_row(match_id=m.id, stage_raw=m.stage, p_home=pred.home_win_prob, p_away=pred.away_win_prob,
                      factor_breakdown=pred.factor_breakdown, hit=oc.top_pick_hit, close=grading_close(s, m))
        r["post_first_pitch"] = (pred.computed_at is not None and m.utc_date is not None
                                 and pred.computed_at >= m.utc_date)
        r["model_version"] = pred.model_version
        r["first_pitch"] = m.utc_date          # #354's month split (ET date of the first pitch)
        out.append(r)
    return out


CLOSING_GLOB = "closing_MLB_*.json"      # addendum 40 item 2: exports/closing_<FAMILY>_<start>.json


def closing_tally(s, season: str, exports_dir) -> dict:
    """Addendum 97 item 2(b): the season's postseason MLB closing runs, and those with no provider odds. Read-only:
    the closing files under `exports_dir` and Match.season / Match.stage by match id."""
    from pathlib import Path

    from sqlalchemy import select

    from src.db.schema import Match
    from src.walters.export import mlb_stage

    files, unreadable = [], []
    for p in sorted(Path(exports_dir).glob(CLOSING_GLOB)):
        try:
            rows = json.loads(p.read_text()).get("predictions") or []
            rows = [r for r in rows if isinstance(r, dict)]
        except (OSError, ValueError, AttributeError):
            unreadable.append(p.name)
            continue
        files.append((p.name, rows))
    ids = sorted({r.get("match_id") for _, rows in files for r in rows if isinstance(r.get("match_id"), int)})
    meta = {mid: (ss, st) for mid, ss, st in s.execute(
        select(Match.id, Match.season, Match.stage).where(Match.id.in_(ids))).all()} if ids else {}

    def post(r):
        ss, st = meta.get(r.get("match_id"), (None, None))
        return ss == str(season) and mlb_stage(st) == "postseason"
    runs, none, games, games_none = [], [], 0, 0
    for name, rows in files:
        pr = [r for r in rows if post(r)]
        if not pr:
            continue
        runs.append(name)
        zero = [r for r in pr if int((r.get("market") or {}).get("bookmaker_count") or 0) == 0]
        games += len(pr)
        games_none += len(zero)
        if zero:
            none.append(name)
    return {"runs": len(runs), "no_odds": len(none), "no_odds_files": none, "games": games,
            "games_no_odds": games_none, "unreadable": unreadable}


def _wins_cell(rows: list[dict], b: int, seed: int) -> dict:
    """A tier row's statistics, and its wins."""
    return {**cell_stats(rows, b, seed), "wins": sum(1 for r in rows if r["hit"])}


def _reasons(rows: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        out[r["excluded"]] = out.get(r["excluded"], 0) + 1
    return dict(sorted(out.items()))


def toss_up_splits(inc: list[dict], exc: list[dict], b: int = BOOT_B, seed: int = BOOT_SEED) -> dict:
    """#354 (ARCHITECT 2026-10-09, addendum 31 item 2). Parent: the regular season's toss-up tier, included rows
    (the same filter as the regular table's toss-up/all row). Splits: month (ET date of first pitch; NO_DATE its own
    cell) and pick side (SIDES). Each cell: a tier row's statistics and its wins, plus the cohort's rows left out
    (excluded rows of the same tier and stage), by reason. Postseason toss-up: one line of its own."""
    cohort = [r for r in inc if r["stage"] == "regular" and r["tier"] == "toss-up"]
    out_rows = [r for r in exc if r.get("stage") == "regular" and r.get("tier") == "toss-up"]
    parent = _wins_cell(cohort, b, seed)
    months = sorted({month_et(r.get("first_pitch")) for r in cohort + out_rows} - {NO_DATE}) + [NO_DATE]
    res = {"parent": parent, "left_out": _reasons(out_rows)}
    for name, key, keys in (("month", lambda r: month_et(r.get("first_pitch")), months),
                            ("side", lambda r: r["side"], SIDES)):
        cells = [(k, _wins_cell([r for r in cohort if key(r) == k], b, seed),
                  _reasons([r for r in out_rows if key(r) == k])) for k in keys]
        tot = {"n": sum(c["n"] for _, c, _ in cells), "wins": sum(c["wins"] for _, c, _ in cells)}
        res[name] = {"cells": cells, "sum": tot, "ok": tot == {"n": parent["n"], "wins": parent["wins"]}}
    post = [r for r in inc if r["stage"] == "postseason" and r["tier"] == "toss-up"]
    res["postseason"] = {**_wins_cell(post, b, seed),
                         "left_out": _reasons([r for r in exc if r.get("stage") == "postseason"
                                               and r.get("tier") == "toss-up"])}
    res["ok"] = res["month"]["ok"] and res["side"]["ok"]
    return res


def receipt(rows: list[dict], b: int = BOOT_B, seed: int = BOOT_SEED) -> dict:
    """Pure: the tables from collected rows."""
    inc = [r for r in rows if "excluded" not in r]
    exc = [r for r in rows if "excluded" in r]
    reasons: dict[str, int] = {}
    for r in exc:
        reasons[r["excluded"]] = reasons.get(r["excluded"], 0) + 1
    tables = {}
    for st in STAGES:
        sr = [r for r in inc if r["stage"] == st]
        cells = []
        for t in TIERS:
            for bk in BUCKETS:
                cells.append((t, bk, cell_stats([r for r in sr if r["tier"] == t and r["bucket"] == bk], b, seed)))
            cells.append((t, "all", cell_stats([r for r in sr if r["tier"] == t], b, seed)))
        cells.append(("all", "all", cell_stats(sr, b, seed)))
        tables[st] = {"n": len(sr), "cells": cells}
    # Q3 K6: the blend split (blended / model alone / not recorded) x tier, all stages, included rows only
    blend = {bl: {"n": sum(1 for r in inc if r.get("blend", "not recorded") == bl),
                  "cells": [(t, cell_stats([r for r in inc if r.get("blend", "not recorded") == bl
                                            and r["tier"] == t], b, seed)) for t in TIERS]
                  + [("all", cell_stats([r for r in inc if r.get("blend", "not recorded") == bl], b, seed))]}
             for bl in BLENDS}
    versions: dict[str, int] = {}
    for r in inc:
        versions[r.get("model_version") or "?"] = versions.get(r.get("model_version") or "?", 0) + 1
    return {"graded": len(rows), "included": len(inc), "excluded": len(exc), "reasons": reasons,
            "tables": tables, "blend": blend, "splits": toss_up_splits(inc, exc, b, seed),
            "negative_edge": sum(1 for r in inc if r["bucket"] == "<0"),   # the bucket, not the raw float (Codex on #324)
            "post_first_pitch": sum(1 for r in inc if r.get("post_first_pitch")),
            "capped": sum(1 for r in inc if r.get("capped_by_starter")),
            "versions": versions, "b": b, "seed": seed}


def _f(x, fmt):
    return "—" if x is None else format(x, fmt)


def format_receipt(res: dict, season: str, run_stamp: str) -> str:
    """Markdown for the console and docs/receipts/ (no DB path, no keys)."""
    L = [f"# MLB actionable receipt · season {season} · run {run_stamp}", "",
         "READ-ONLY (ARCHITECT 2026-10-07, item 2; NO policy change). Tier (the prediction layer's "
         "`classify_tier`, src/web/preview.py: toss-up < 53% = actionable false) x edge bucket.", "",
         "**THE EDGE IS AGAINST THE CLOSE, NOT THE DESK'S T-60 REFERENCE.** Edge = model p on the pick − "
         "close fair p on the same side (pp), the close = `grading_close` (last pre-first-pitch BOOK session, "
         "complete books de-vigged then averaged; src/walters/close.py). Prediction history exists only "
         "from 2026-10-06, so the close is a PROXY for the Desk's T-60 reference.", "",
         f"- graded MLB predictions (season {season}): {res['graded']}",
         f"- included (book close on the pick): {res['included']}",
         f"- EXCLUDED: {res['excluded']}"]
    for k, v in sorted(res["reasons"].items()):
        L.append(f"  - {k}: {v}")
    L += [f"- included tiered lean by the starter cap (top p >= 60%, a starter unconfirmed): {res['capped']}",
          f"- included with edge < 0 (the `<0` bucket): {res['negative_edge']}",
          f"- included whose stored prediction was computed at/after first pitch (kept, flagged): "
          f"{res['post_first_pitch']}",
          "- model versions (included): " + (", ".join(f"{k} {v}" for k, v in sorted(res["versions"].items()))
                                             or "none"),
          f"- bootstrap: games resampled within the cell, B {res['b']}, seed {res['seed']}, percentile 95% CI; "
          "n < 2 -> —",
          "- ROI: stake 1 at decimal odds 1/(close fair p) on the pick (zero-vig close price)", ""]
    titles = {"regular": "Regular season (stage R)", "postseason": "Postseason (stage F/D/L/W)",
              "unknown": "Stage unknown (stage null or unmapped; never guessed)"}
    for st in STAGES:
        t = res["tables"][st]
        L += [f"## {titles[st]} · n {t['n']}", "",
              "| tier | edge vs close | n | mean model p | mean close fair p | hit rate | hit − close (pp) "
              "| 95% CI (pp) | ROI @ close fair |",
              "|---|---|---:|---:|---:|---:|---:|---|---:|"]
        for tier, bk, c in t["cells"]:
            label = bk if bk == "all" else f"{bk}pp"
            if c["n"] == 0:
                L.append(f"| {tier} | {label} | 0 | — | — | — | — | — | — |")
                continue
            ci = "—" if c["ci95"] is None else f"[{c['ci95'][0]:+.1f}, {c['ci95'][1]:+.1f}]"
            L.append(f"| {tier} | {label} | {c['n']} | {_f(c['model_p'], '.3f')} | {_f(c['fair_p'], '.3f')} | "
                     f"{_f(c['hit'], '.3f')} | {c['hit_minus_close_pp']:+.1f} | {ci} | {c['roi'] * 100:+.1f}% |")
        L.append("")
        if st == "postseason" and res.get("closing_tally") is not None:
            L += format_closing_tally(res["closing_tally"])
    if "blend" in res:
        L += ["## By market-blend record (Q3 K6, all stages) · " + " · ".join(
                  f"{bl} {res['blend'][bl]['n']}" for bl in BLENDS), "",
              "The prediction's own `factor_breakdown.market_blend` record; a row predicted before it was written is "
              "'not recorded' (nothing inferred).", "",
              "| blend | tier | n | mean model p | mean close fair p | hit rate | hit − close (pp) | 95% CI (pp) "
              "| ROI @ close fair |",
              "|---|---|---:|---:|---:|---:|---:|---|---:|"]
        for bl in BLENDS:
            for tier, c in res["blend"][bl]["cells"]:
                if c["n"] == 0:
                    L.append(f"| {bl} | {tier} | 0 | — | — | — | — | — | — |")
                    continue
                ci = "—" if c["ci95"] is None else f"[{c['ci95'][0]:+.1f}, {c['ci95'][1]:+.1f}]"
                L.append(f"| {bl} | {tier} | {c['n']} | {_f(c['model_p'], '.3f')} | {_f(c['fair_p'], '.3f')} | "
                         f"{_f(c['hit'], '.3f')} | {c['hit_minus_close_pp']:+.1f} | {ci} | {c['roi'] * 100:+.1f}% |")
        L.append("")
    if "splits" in res:
        L += format_splits(res["splits"])
    return "\n".join(L).rstrip() + "\n"


def format_closing_tally(ct: dict) -> list[str]:
    """Addendum 97 item 2(b): the tally line, verbatim, then what it counts."""
    L = [f"- closing runs with no provider odds: {ct['no_odds']} of {ct['runs']}",
         f"  - a closing run = one exports/closing_MLB_<start>.json with a postseason row of the season; no provider "
         f"odds = such a row shows no book (market.bookmaker_count 0) · games: {ct['games_no_odds']} of "
         f"{ct['games']}" + (f" · unreadable files {len(ct['unreadable'])}: {', '.join(ct['unreadable'])}"
                             if ct["unreadable"] else "")]
    if ct["no_odds_files"]:
        L.append(f"  - with no provider odds: {', '.join(ct['no_odds_files'])}")
    return L + [""]


def _split_row(label: str, c: dict, left_out: dict | None) -> str:
    lo = "—" if not left_out else "; ".join(f"{k}: {v}" for k, v in left_out.items())
    if c["n"] == 0:
        return f"| {label} | 0 | 0 | — | — | — | — | — | — | {lo} |"
    ci = "—" if c["ci95"] is None else f"[{c['ci95'][0]:+.1f}, {c['ci95'][1]:+.1f}]"
    return (f"| {label} | {c['n']} | {c['wins']} | {_f(c['model_p'], '.3f')} | {_f(c['fair_p'], '.3f')} | "
            f"{_f(c['hit'], '.3f')} | {c['hit_minus_close_pp']:+.1f} | {ci} | {c['roi'] * 100:+.1f}% | {lo} |")


def format_splits(sp: dict) -> list[str]:
    """#354's sections: the toss-up row (regular season, included) by month and by pick side, each with the
    cells' games and wins summed beside the parent's; then the postseason's toss-up line."""
    head = ("| {0} | n | wins | mean model p | mean close fair p | hit rate | hit − close (pp) | 95% CI (pp) "
            "| ROI @ close fair | left out (no book close), by reason |")
    rule = "|---|---:|---:|---:|---:|---:|---:|---|---:|---|"
    L = ["## Toss-up splits (#354, ARCHITECT 2026-10-09 addendum 31 item 2)", "",
         "Parent: the toss-up tier of the regular season, included rows (the regular table's toss-up / all row). "
         "Two splits and no other. The close is a retrospective reference: ROI @ close fair is not an executable "
         "return. No threshold and no sizing follows from it.", ""]
    titles = {"month": ("Toss-up, regular season, by calendar month of first pitch (America/New_York)", "month"),
              "side": ("Toss-up, regular season, by pick side", "pick side")}
    p = sp["parent"]
    for name in ("month", "side"):
        title, col = titles[name]
        s = sp[name]
        L += [f"## {title}", "", head.format(col), rule, _split_row("parent (toss-up, all)", p, sp["left_out"])]
        L += [_split_row(k, c, lo) for k, c, lo in s["cells"]]
        L += ["", f"- Σ cells: games {s['sum']['n']}, wins {s['sum']['wins']} · parent: games {p['n']}, "
                  f"wins {p['wins']} · " + ("reconciled" if s["ok"] else "DIFFERS"), ""]
    post = sp["postseason"]
    L += ["## Toss-up, postseason (one line, never pooled)", "", head.format("cohort"), rule,
          _split_row("postseason toss-up", post, post["left_out"]), ""]
    return L
