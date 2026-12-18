"""
THE PL POSITIVE-EDGE RECEIPT (ARCHITECT addendum 162 item 2(a), with addendum 163 item 1's table; #92), READ-ONLY;
the database first since #706:

"The positive-edge n=30 read (#92) is mine, on Saturday from the mirror's results exports once the 30th graded PL
prediction is in (Friday's Ipswich game grades in the morning block): cohort = top pick at least +5pp over the close
(the PL benchmark stays the book close, #615's ruling; stale stamps counted), each member with its ids, prediction
stamp, close stamp and age, injury inputs (counts both sides; the one-sided guard's state), result, and whether the
Desk's final call on it was PLAY, LADDER or PASS — the read says what the cohort did; a policy change, if any, is an
audit-backed version bump, never a knob. Code: a read-only script for that receipt (scripts/pl_positive_edge_receipt.py,
from the results exports and the closing files) so the read reproduces on either machine; small, by Monday."

THE SOURCE (#706; ARCHITECT 2026-10-27 08:20 ET), verbatim: "Both read the database read-only (prediction_outcomes,
mode=ro) as the primary source, the closing files beside, export files secondary; a receipt line says which source it
read." The 10-27 finding: the receipt read 18 of the 30 graded rows from the export files on disk.
- --source db (the default): the PL graded rows straight from the database, opened mode=ro
  (venue_quote_age.readonly_session; a missing file or no PL competition is refused, exit 2, never created or read as
  empty), matches from --since (default DEFAULT_SINCE), each row built by export.result_row (the export's one row
  builder, so the row is the one a results file would hold). One row per match: its latest graded prediction
  (computed_at, then id), the earlier ones counted; a prediction marked factor_breakdown.dedupe_569 is never one. The
  results files are then read only as a SECONDARY cross-check, printed on its own line: matches in both, in the
  database only, in the files only (named), and where both hold a match whether the top pick or the hit differ (named).
- --source exports: the results files alone, as before #706; the database is never opened.
The SOURCE line of the output says which it read; the JSON line carries "source".

WHAT IT READS (the keys are printed with the output):
- THE RESULTS EXPORTS (--source exports; the cross-check otherwise): <exports>/soccer_PL_results_*.json, as
  `export-results --sport soccer --competition PL` writes them (src/walters/export.py export_results). A file that is not JSON, or whose competition_code is not PL or whose
  sport is not soccer, is counted and named, never read. Several files may hold one match (a re-export, a re-dated
  game): one row per match_id, the newest file's (its exported_at, then its name), every dropped copy counted.
- per results row: match_id, date (the match's current start), home_team / away_team, predicted.top_pick ("home_win" |
  "draw" | "away_win") and the side's probability (predicted.home_win_prob / draw_prob / away_win_prob, else
  predicted.top_pick_prob), actual.home_score / away_score / result, graded.top_pick_hit, and the grading close
  (src/walters/close.py graded_block): graded.close_fair (per side HOME / DRAW / AWAY; null = unpriced), close_at,
  close_minutes_before_start (the age of our capture), close_book_stamp_age_h (the book quote's own stamp, hours
  before the start), close_books, close_reference, close_stale_unswitched / close_stale_book (printed where present),
  and "redated" (the export's void label).
- THE CLOSING FILES: <exports>/closing_*.json through src/walters/redated.closing_rows (the one reader; host/ is never
  read). The Desk's FINAL call on a game is exec_cohorts' selection: the newest run's row within the Desk clock drift
  (desk_policy.DESK_CLOCK_DRIFT) of the results row's date; with none within it, void when redated.void_label says so,
  else the newest run's row. A closing row whose teams are not the results row's is not that game's (match ids are
  machine-local): "no closing row (teams differ)". From that row: prediction.computed_at (the prediction stamp) and
  prediction.model_version, input_quality.injuries.{home,away}.count (what the one-sided guard reads; injuries.home_count
  / away_count otherwise), desk.call / desk.pass_kind / desk.pick, and the run start.
- THE ONE-SIDED GUARD (addendum 40 item 6): desk_policy.one_sided_injuries on the row as desk_policy.normalize reads it
  (fires: the empty side named; or not), beside the switch in code now (desk_policy.INJURIES_ONE_SIDED_RULE) and the
  Desk's own record at the run (desk.pass_kind "injuries_one_sided").

THE COHORT (each reading the conservative one, law 4):
- a graded PL results row (graded.top_pick_hit true or false) whose top pick's model p minus the close's fair p for the
  same side is at least --min-gap-pp (default 5, the ruled line; it is printed, and it is not a knob to tune). The gap
  is rounded to 9 places before the comparison (float noise only: exactly +5.00pp is in, 4.99pp is out).
- the close is the results row's book close (#615's ruling: the PL benchmark stays the book close). A row whose close is
  unpriced (close_fair null, or no fair for the pick's side) is "no close", named, never in the cohort. A close read
  from a Kalshi mid (close_reference kalshi_only / kalshi; a three-way board never takes one, close.close_from_kalshi)
  would not be the book close: named and left out. A stale stamp is counted (close_book_stamp_age_h over
  close.STALE_BOOK_H is printed "stale", never dropped).
- a re-dated row (the export's "redated" label, or void now by the closing files on disk, redated.void_label) is left
  out and counted, with its label. A row with no graded hit, or no top pick, is left out and counted.

THE n=30 READ AND THE n=60 PRE-REGISTRATION (ARCHITECT addendum 163 item 1), verbatim:

"#92 READ at n=30 (ruling, ARCHITECT 2026-10-24 08:20 ET; receipt: the operator's console of block_1024_pl_n30 + n30b on
the laptop, 84 day files under logs/pl_n30/, 71 graded PL predictions since 2026-08-21, none without a close). The
positive-edge cohort (top pick at least +5pp over the book close): n=30, 11 hits (36.7%); close-implied 33.4% (±16.9pp
at 95%); the model's own mean probability 46.2%; hypothetical return at the close's fair price +9.7% per unit, an
interval of roughly ±35 points, before spread and fee. The mirror set (picks at least 5pp BELOW the close): 27, 16 hits
(59%), again at the market's implied rate. Reading: the cohort hit at the market's rate, not the model's; the big
disagreements are overconfidence, as the 09-25 read (6/16) said. No cell inside rescues it (the 16 members at +12pp or
more: 6 hits; draw picks 2 of 3). VERDICT: no policy change — the 0.50 floor, the DC ladder + half units, market-first
discipline and the unstaked value shadows stand; no knob moves. The cohort keeps accruing; the next read is
pre-registered NOW at n=60, same definition (top pick, +5pp, the book close per #615's PL ruling, stale stamps
counted), read once. Code: the receipt script of 162 item 2(a) reproduces this table from the results exports and
adds, from the closing files, each member's injury inputs (both counts; the one-sided guard's state) so the n=60 read
carries the injury split; #92 gets this read as a comment, stays open to n=60."

THE TABLE (item 1), for the cohort and for the MIRROR set (gap <= -min_gap_pp: the pick at least 5pp BELOW the close):
- n, hits, hit rate = hits / n;
- close-implied rate = mean of p over the rows, p = each row's close fair for the picked side; its 95% half-width in pp
  = 1.96 x sqrt(sum p(1-p)) / n x 100 (the sum of independent Bernoulli variances, as a share of n);
- model mean = mean of the model's p for the picked side;
- hypothetical return per unit at the close's fair price: a hit returns 1/p - 1, a miss -1 (p the close fair); the mean
  over the rows, and an APPROXIMATE 95% interval of 1.96 x sd / sqrt(n) of the per-unit returns (sd the sample standard
  deviation, n - 1; none under 2 rows), before spread and fee. A row whose close fair is not inside (0, 1) is counted
  "unpriced" and left out of the return only. The mirror's return falls out of the same function and is labelled the
  same way (the ruling reads none for it).
- the CELLS of the 10-24 read (the architect's, not knobs): members at gap >= +12pp (CELL_GAP_PP, the same rounding as
  the line) and members whose pick is the draw, n and hits each.
- THE INJURY SPLIT (for the n=60 read), from the members' injury inputs above: by the guard's state, "fires" / "does
  not fire" / "no injury data / no closing row" (no closing row, or no per-side block with an integer count on both
  sides: the guard reads none, so it is not called "does not fire"), plus any other state by name (rule off in code,
  not evaluable); and by presence, from the counts read (the per-side block, else injuries.home_count/away_count):
  both sides list someone (both > 0), one side lists none (exactly one 0), neither lists anyone (both 0), unknown (no
  closing row, or a count missing). n and hits each.
- the pre-registration line: the cohort's n now against READ_AT_N (60), read once; no verdict is computed.

No verdict, no p-value, no threshold judgment: the read says what the cohort did. Writes nothing.

THE CUT OF THE n=60 READ AND THE COPY (ARCHITECT 2026-12-18 09:09 ET, addendum 731 item 3), verbatim in part:

"(c) THE CUT: THE FIRST 60 MEMBERS IN ORDER OF KICKOFF, ties by match id, on the definition unchanged (top pick, +5pp,
the book close, stale stamps counted). The members after the 60th, three today, are not in the read, and nobody prints a
figure of them before it or in it. The mirror set is cut at the 60th member's kickoff, that kickoff included. The table,
the two cells and the injury split are the receipt's own, on those 60."
"(e) THE VEHICLE. The receipt cannot cut, and it reads only the live database of the machine it runs on. DEV 2: one
small PR, read-only code: --first-n N, the cut of (c), printing the Nth member's kickoff and how many members lie after
it and nothing else of them; and --db COPY, mode=ro with immutable=1 (198 item 6(ii)); --exports as now. Tests on
synthetic rows only."
- --first-n N (cut): the members in order of kickoff (the row's date, naive UTC), ties by match id; the first N are the
  read. Of the members after the Nth the receipt prints how many there are, and nothing else: no id, no line, no count
  that holds one. Every other set (the mirror, every left-out list, the graded count, the source's counts and its
  cross-check, the results files and the closing files counted on the rows read) is read to the Nth member's kickoff,
  that kickoff included, as (c) rules the mirror; an unreadable file's name stays whole, holding no row read. The
  table, the two cells, the injury split and the Desk's calls are computed on the N. It cuts the ruled definition only: with
  --min-gap-pp other than 5 it is an argument error. REFUSED (exit 2, nothing printed but the one line) when the cohort
  holds fewer than N members, or a member carries no kickoff the cut can order. A game that is not a member and carries
  no kickoff is outside the read, counted on the cut's line.
- --db PATH (the database it reads; --source db only): the app's configured database, by resolved path or by identity,
  keeps its own mode=ro open (venue_quote_age.readonly_session, as without --db); any other file is a copy, opened
  mode=ro with immutable=1 and no fallback (src/walters/db_copy.py, addendum 582 item 4), refused before any open
  (exit 2, nothing read) under data/, with a -wal, -shm or -journal sidecar beside it, or absent, and after the open
  when a table the read needs is missing, or the read fails on the copy (the driver's message alone, never a
  value). The rows are built in that session by export.result_row, as without --db.
  --exports names the closing files and results files of the machine whose database is read.

    python3 scripts/pl_positive_edge_receipt.py [--exports DIR (default exports)] [--min-gap-pp 5] [--db PATH]
                                                [--first-n N]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.walters import desk_policy  # noqa: E402
from src.walters.close import KALSHI_SOURCES, STALE_BOOK_H  # noqa: E402
from src.walters.exec_cohorts import _within  # noqa: E402
from src.walters.redated import closing_rows, void_counts, void_label  # noqa: E402

RULING = ("The positive-edge n=30 read (#92) is mine, on Saturday from the mirror's results exports once the 30th "
          "graded PL prediction is in (Friday's Ipswich game grades in the morning block): cohort = top pick at least "
          "+5pp over the close (the PL benchmark stays the book close, #615's ruling; stale stamps counted), each "
          "member with its ids, prediction stamp, close stamp and age, injury inputs (counts both sides; the "
          "one-sided guard's state), result, and whether the Desk's final call on it was PLAY, LADDER or PASS — the "
          "read says what the cohort did; a policy change, if any, is an audit-backed version bump, never a knob.")
RESULTS_GLOB = "soccer_PL_results_*.json"      # cli.py export-results: exports/<sport>_<COMP>_results_<date>.json
MIN_GAP_PP = 5.0                               # the ruled cohort line (addendum 162 item 2(a)), not a knob
CELL_GAP_PP = 12.0                             # the architect's cell of the 10-24 read (addendum 163 item 1), not a knob
CELL_PICK = "draw"                             # the other cell of the 10-24 read: the draw picks, not a knob
READ_AT_N = 60                                 # the next read, pre-registered at n=60, read once (addendum 163 item 1)
PRE_REGISTRATION = ("next read pre-registered at n=60 (ARCHITECT 2026-10-24, addendum 163 item 1): same definition, "
                    "read once")
Z95 = 1.96
IMPLIED_FORMULA = "±1.96 x sqrt(sum p(1-p)) / n, p = each row's close fair for the pick"
RETURN_FORMULA = "a hit 1/p_close - 1, a miss -1; ±1.96 x sd / sqrt(n) of the per-unit returns, sample sd"
FIRES, QUIET, NO_INJ = "fires", "does not fire", "no injury data / no closing row"
PRESENCE = ("both sides list someone", "one side lists none", "neither lists anyone", "unknown")
SIDE = {"home_win": "HOME", "draw": "DRAW", "away_win": "AWAY"}        # predicted.top_pick -> close_fair's key
PROB = {"home_win": "home_win_prob", "draw": "draw_prob", "away_win": "away_win_prob"}
CALLS = ("PLAY", "LADDER", "PASS")
NO_ROW, NO_DESK, TEAMS = "no closing row", "no desk block on the closing row", "no closing row (teams differ)"
KEYS = ("results row: match_id, date, home_team, away_team, predicted.top_pick + predicted.<side>_prob (else "
        "top_pick_prob), actual.home_score/away_score/result, graded.top_pick_hit, graded.close_fair[HOME|DRAW|AWAY], "
        "close_at, close_minutes_before_start, close_book_stamp_age_h, close_books, close_reference, "
        "close_stale_unswitched, close_stale_book, redated · closing row: prediction.computed_at, "
        "prediction.model_version, input_quality.injuries.{home,away}.count (else injuries.home_count/away_count), "
        "desk.call, desk.pass_kind, desk.pick, home_team, away_team, utc_date; the run start (closing.start)")
CUT_RULING = ("THE CUT: THE FIRST 60 MEMBERS IN ORDER OF KICKOFF, ties by match id, on the definition unchanged (top "
              "pick, +5pp, the book close, stale stamps counted). The members after the 60th, three today, are not in "
              "the read, and nobody prints a figure of them before it or in it. The mirror set is cut at the 60th "
              "member's kickoff, that kickoff included. The table, the two cells and the injury split are the "
              "receipt's own, on those 60.")                       # ARCHITECT 2026-12-18, addendum 731 item 3(c)
CUT_BY = "ARCHITECT 2026-12-18, addendum 731 item 3(c)"
COPY_FORM = "a copy (mode=ro&immutable=1, no fallback; addendum 198 item 6(ii))"
COPY_PROBE_TABLES = ("competitions", "teams", "matches", "predictions", "prediction_outcomes", "odds",
                     "odds_snapshots")                  # what read_db and export.result_row read; probed before the read


def _num(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return float(v)


def read_results(exports_dir) -> dict:
    """The PL results rows, one per match_id, the newest file's: {"rows": {match id: (file name, row)}, "files": [names
    read], "unreadable": [names], "not_pl": [names], "rows_read": n, "dupes": [(match id, kept file, dropped file)]}."""
    d = Path(exports_dir)
    docs, bad, not_pl = [], [], []
    for p in sorted(d.glob(RESULTS_GLOB)) if d.is_dir() else []:
        try:
            doc = json.loads(p.read_text())
            rows = [r for r in doc.get("results") or [] if isinstance(r, dict)]
        except (OSError, ValueError, AttributeError, TypeError):
            bad.append(p.name)
            continue
        if doc.get("competition_code") != "PL" or doc.get("sport") != "soccer":
            not_pl.append(p.name)
            continue
        docs.append((str(doc.get("exported_at") or ""), p.name, rows))
    docs.sort(key=lambda x: (x[0], x[1]))                  # oldest first: a newer file's row replaces an older one
    out: dict = {}
    dupes, n = [], 0
    for _, name, rows in docs:
        for r in rows:
            mid = r.get("match_id")
            if not isinstance(mid, int) or isinstance(mid, bool):
                continue
            n += 1
            if mid in out:
                dupes.append((mid, name, out[mid][0]))
            out[mid] = (name, r)
    return {"rows": out, "files": [x[1] for x in docs], "unreadable": bad, "not_pl": not_pl, "rows_read": n,
            "dupes": dupes}


DEFAULT_SINCE = "2026-08-01"                   # the PL 2026/27 season's first matchday is after this


def read_db(since: str = DEFAULT_SINCE, session=None, season: str | None = None) -> dict:
    """THE PRIMARY SOURCE (#706; ARCHITECT 2026-10-27 08:20 ET: "Both read the database read-only (prediction_outcomes,
    mode=ro) as the primary source, the closing files beside, export files secondary; a receipt line says which source
    it read"): the PL graded rows from the database, opened mode=ro (venue_quote_age.readonly_session: a missing file
    is refused, never created), each built by export.result_row, the export's own builder, so the row is the one an
    export-results file would hold. One row per match: the match's latest graded prediction (computed_at, then id); a
    prediction carrying factor_breakdown.dedupe_569 is never one (#569 (c)). Same shape as read_results.
    `session`: a read-only session the caller opened and closes (the no-side shadow's --db, addendum 716 item 5(a):
    scripts/pl_no_side_shadow_receipt.py reads its rows through this reader, never a copy of it; and this receipt's own
    --db, addendum 731 item 3(e): ro_session); None opens venue_quote_age.readonly_session, as this receipt always has.
    `season`: the stored season to keep (Match.season); None keeps every season, as this receipt always has (the
    no-side shadow passes "2026/27": ARCHITECT 2026-12-14, addendum 717 item 3 Q1)."""
    if session is None:
        from src.walters.venue_quote_age import readonly_session
        with readonly_session() as s:
            return _db_rows(s, since, season)
    return _db_rows(session, since, season)


def pl_competition(s):
    """The PL competition in the session `s`, by sport and code; none is a refusal (law 4), never an empty cohort."""
    from sqlalchemy import select

    from src.db.schema import Competition, Sport
    # Codex on #711: competitions are unique by (sport, code), so the lookup names the sport
    comp = s.execute(select(Competition).where(Competition.sport == Sport.SOCCER,
                                               Competition.code == "PL")).scalar_one_or_none()
    if comp is None:                        # law 4: no PL competition is a refusal, never an empty cohort
        from src.walters.venue_quote_age import Refused
        raise Refused("REFUSED: no PL competition in the database")
    return comp


def _db_rows(s, since: str, season: str | None = None) -> dict:
    """read_db's rows, read in the session `s` (read_db's docstring)."""
    from datetime import datetime as _dt

    from sqlalchemy import select

    from src.db.schema import Match, Prediction, PredictionOutcome, Sport
    from src.walters.export import result_row
    out: dict = {}
    dupes, n = [], 0
    comp = pl_competition(s)
    q = (select(Prediction, PredictionOutcome, Match)
         .join(PredictionOutcome, PredictionOutcome.prediction_id == Prediction.id)
         .join(Match, Match.id == Prediction.match_id)
         .where(Match.sport == Sport.SOCCER, Match.utc_date >= _dt.fromisoformat(since),
                PredictionOutcome.actual_home_score.isnot(None),
                Match.competition_id == comp.id)
         .order_by(Match.id, Prediction.computed_at, Prediction.id))
    if season is not None:
        q = q.where(Match.season == season)
    for pred, oc, m in s.execute(q).all():
        if (pred.factor_breakdown or {}).get("dedupe_569"):
            continue
        n += 1
        label = f"prediction {pred.id} ({pred.computed_at:%Y-%m-%d %H:%M}Z)" if pred.computed_at else \
            f"prediction {pred.id}"
        if m.id in out:
            dupes.append((m.id, label, out[m.id][0]))
        out[m.id] = (label, result_row(s, pred, oc, m))
    return {"rows": out, "files": [], "unreadable": [], "not_pl": [], "rows_read": n, "dupes": dupes,
            "source": "db", "since": since}


@contextmanager
def ro_session(db: str):
    """(session, label) for --db (addendum 731 item 3(e)). The app's configured database, by resolved path or by
    identity, keeps this receipt's own open (venue_quote_age.readonly_session, mode=ro); any other file is a copy,
    mode=ro&immutable=1 with no fallback (db_copy, addendum 582 item 4; 198 item 6(ii)), refused before any open under
    data/, with a sidecar beside it, or absent, and after the open when a table the read needs is missing
    (db_copy.CopyRefused, one line, nothing read). The caller reads inside the block; the session is closed after. A
    read that fails on the copy (a column or type the read needs and the copy lacks) is refused the same way: one line,
    the driver's message alone (never the statement or its values), nothing printed."""
    import sqlite3

    from sqlalchemy.exc import DBAPIError

    from src.walters import db_copy
    from src.walters.venue_quote_age import readonly_session
    kind, path = db_copy.classify(db)                 # 582 item 4(b): a copy refused here, before any open
    if kind == "live":
        with readonly_session() as s:
            yield s, f"--db {path}: the app's configured database (mode=ro)"
        return
    from sqlalchemy.orm import Session
    eng = db_copy.copy_engine(path)                   # mode=ro&immutable=1, nothing created beside it, no fallback
    s = Session(eng, autoflush=False, expire_on_commit=False)
    try:
        _probe_copy(s, path, db_copy)
        try:
            yield s, f"--db {path}: {COPY_FORM}"
        except (DBAPIError, sqlite3.Error) as e:       # a copy whose schema the read does not find (a column, a type)
            err = getattr(e, "orig", None) or e        # the driver's message alone: never the statement or its values
            raise db_copy.CopyRefused(f"REFUSED: --db {path}: the read failed on the copy ({type(err).__name__}: "
                                      f"{err}); no fallback; nothing printed") from None
    finally:
        s.close()
        eng.dispose()


def _probe_copy(s, path: Path, db_copy) -> None:
    """A copy that cannot be read through mode=ro&immutable=1 (not a SQLite file, or a table in COPY_PROBE_TABLES
    missing) is refused: one line, the path and the error class, never a row; no fallback."""
    import sqlite3

    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError
    try:
        for t in COPY_PROBE_TABLES:
            s.execute(text(f"SELECT 1 FROM {t} LIMIT 1"))
    except (DBAPIError, sqlite3.Error) as e:
        err = getattr(e, "orig", None) or e
        raise db_copy.CopyRefused(f"REFUSED: --db {path}: cannot be read through a mode=ro&immutable=1 URI "
                                  f"({type(err).__name__}: {err}); no fallback; nothing read") from None


def _since(v: str) -> str:
    """--since as a calendar date (Codex on #711): an impossible date is argparse's error, exit 2, never a traceback."""
    import argparse
    from datetime import date
    try:
        date.fromisoformat(v)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a date (YYYY-MM-DD): {v!r}")
    return v


def cross_check(db: dict, ex: dict) -> dict:
    """The results exports, SECONDARY (#706): the matches each source holds, and where both hold a match whether the
    top pick and the graded hit agree."""
    both = set(db["rows"]) & set(ex["rows"])
    differ = sorted(mid for mid in both if (
        (db["rows"][mid][1].get("predicted") or {}).get("top_pick") !=
        (ex["rows"][mid][1].get("predicted") or {}).get("top_pick") or
        (db["rows"][mid][1].get("graded") or {}).get("top_pick_hit") !=
        (ex["rows"][mid][1].get("graded") or {}).get("top_pick_hit")))
    return {"both": len(both), "db_only": len(set(db["rows"]) - both), "exports_only": sorted(set(ex["rows"]) - both),
            "differ": differ}


def final_call(entries, date) -> tuple[tuple | None, str | None]:
    """exec_cohorts.tally's selection on a match's closing entries [(run start, family, row), ...] against the match's
    current start: (the entry, None), or (the newest entry, the void label) when none is within the drift and the
    rows are re-dated, or (None, None) with no entry."""
    if not entries:
        return None, None
    near = _within(entries, date)
    if near:
        return near[-1], None
    return entries[-1], void_label([(run, r.get("utc_date")) for run, _, r in entries], date)


def closing_entry(cr: dict, mid, r: dict) -> tuple[tuple | None, str | None, bool]:
    """A results row's closing entry, from closing_rows' read `cr`: (the Desk's final entry or None, the void label or
    None, whether the closing files hold the match id under other teams). A closing row whose teams are not the
    results row's is not that game's (match ids are machine-local); final_call then picks among the rest. The
    no-side shadow (addendum 716 item 5) reads its closing rows through this, never a copy of it."""
    held = cr["rows"].get(mid) or []
    teams = (r.get("home_team"), r.get("away_team"))
    entries = [x for x in held if (x[2].get("home_team"), x[2].get("away_team")) == teams]   # machine-local ids
    e, lab = final_call(entries, r.get("date"))
    return e, lab, bool(held) and not entries


def call_label(e, teams_differ: bool) -> str:
    """The Desk's final call on a closing entry: desk.call (PLAY / LADDER / PASS), else "no call on the desk block";
    NO_DESK with no desk block; TEAMS when the closing files hold the id under other teams; NO_ROW with no entry."""
    if teams_differ:
        return TEAMS
    if e is None:
        return NO_ROW
    desk = e[2].get("desk") if isinstance(e[2].get("desk"), dict) else None
    return (desk.get("call") or "no call on the desk block") if desk else NO_DESK


def injuries(row: dict) -> dict:
    """The closing row's injury inputs and the one-sided guard's state on it."""
    iq = (row.get("input_quality") or {}).get("injuries") if isinstance(row.get("input_quality"), dict) else None
    if isinstance(iq, dict):
        h, a = ((iq.get(s) or {}).get("count") if isinstance(iq.get(s), dict) else None for s in ("home", "away"))
        src = "input_quality.injuries"
    else:
        inj = row.get("injuries") if isinstance(row.get("injuries"), dict) else {}
        h, a, src = inj.get("home_count"), inj.get("away_count"), "injuries (no per-side block: the guard reads none)"
    rs = desk_policy.normalize({"sport": "soccer", "predictions": [row]})
    if not desk_policy.INJURIES_ONE_SIDED_RULE["on"]:
        guard = "rule off in code"
    elif not rs:
        guard = "not evaluable (the Desk reads no probabilities on the row)"
    else:
        one = desk_policy.one_sided_injuries(rs[0])
        guard = (f"fires ({one[0]} lists no name, {one[1]} lists {one[2]})" if one else "does not fire")
    desk = row.get("desk") if isinstance(row.get("desk"), dict) else {}
    return {"home": h, "away": a, "source": src, "guard": guard,
            "desk_guard": desk.get("pass_kind") == desk_policy.INJURIES_ONE_SIDED_KIND}


def stats(rows: list[dict]) -> dict:
    """Addendum 163 item 1's table over rows with p (the model's), q (the close fair) and hit: n, hits, rate, the
    close-implied mean and its 95% half-width (IMPLIED_FORMULA), the model mean, and the per-unit return at the
    close's fair price with its approximate 95% half-width (RETURN_FORMULA). None where n is 0 (or under 2, the sd)."""
    n = len(rows)
    hits = sum(1 for r in rows if r["hit"])
    out = {"n": n, "hits": hits, "rate": hits / n if n else None, "implied": None, "implied_hw_pp": None,
           "model": None, "ret": None, "ret_hw": None, "priced": 0, "unpriced": 0}
    if not n:
        return out
    qs = [r["q"] for r in rows]
    out["implied"] = sum(qs) / n
    out["implied_hw_pp"] = Z95 * math.sqrt(sum(q * (1 - q) for q in qs)) / n * 100
    out["model"] = sum(r["p"] for r in rows) / n
    rets = [(1 / r["q"] - 1) if r["hit"] else -1.0 for r in rows if 0 < r["q"] < 1]
    out["priced"], out["unpriced"] = len(rets), n - len(rets)
    if rets:
        out["ret"] = sum(rets) / len(rets)
    if len(rets) >= 2:
        mean = out["ret"]
        sd = math.sqrt(sum((x - mean) ** 2 for x in rets) / (len(rets) - 1))
        out["ret_hw"] = Z95 * sd / math.sqrt(len(rets))
    return out


def cells(members: list[dict]) -> dict:
    """The 10-24 read's cells (the architect's, not knobs): gap >= CELL_GAP_PP, and the draw picks; n and hits."""
    big = [m for m in members if m["gap_pp"] >= CELL_GAP_PP]
    draw = [m for m in members if m["pick"] == CELL_PICK]
    return {"gap": {"n": len(big), "hits": sum(m["hit"] for m in big)},
            "draw": {"n": len(draw), "hits": sum(m["hit"] for m in draw)}}


def guard_state(m: dict) -> str:
    """FIRES / QUIET from the guard's reading; NO_INJ with no closing row, or no per-side block holding an integer
    count on both sides (the guard reads none: never "does not fire"); else the guard's own text (rule off,
    not evaluable)."""
    i = m["inj"]
    if not i or i["source"] != "input_quality.injuries" or \
            not all(isinstance(v, int) and not isinstance(v, bool) for v in (i["home"], i["away"])):
        return NO_INJ
    if i["guard"].startswith(FIRES):
        return FIRES
    return QUIET if i["guard"] == QUIET else i["guard"]


def presence(m: dict) -> str:
    """PRESENCE from the counts read: both > 0, exactly one 0, both 0, else unknown."""
    i = m["inj"]
    h, a = (i["home"], i["away"]) if i else (None, None)
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (h, a)):
        return PRESENCE[3]
    if h > 0 and a > 0:
        return PRESENCE[0]
    return PRESENCE[2] if h == a == 0 else PRESENCE[1]


def injury_split(members: list[dict]) -> dict:
    """The cohort by the guard's state and by injury presence: {"guard": {state: {n, hits}}, "presence": {...}}."""
    out: dict = {"guard": {k: {"n": 0, "hits": 0} for k in (FIRES, QUIET, NO_INJ)},
                 "presence": {k: {"n": 0, "hits": 0} for k in PRESENCE}}
    for m in members:
        for key, state in (("guard", guard_state(m)), ("presence", presence(m))):
            c = out[key].setdefault(state, {"n": 0, "hits": 0})
            c["n"] += 1
            c["hits"] += m["hit"]
    return out


def read(exports_dir, min_gap_pp: float = MIN_GAP_PP, source: str = "db", since: str = DEFAULT_SINCE,
         db: str | None = None) -> dict:
    if source == "db":
        if db is None:
            res = read_db(since)
        else:                                        # --db (addendum 731 item 3(e)): the file named, live or a copy
            with ro_session(db) as (s, label):
                res = read_db(since, session=s)
            res["open"] = label
        # Codex on #711: the secondary read is kept whole, so its files, unreadable and non-PL files are printed
        res["secondary"] = read_results(exports_dir)
        res["check"] = cross_check(res, res["secondary"])
    else:
        res = read_results(exports_dir)
        res["source"] = "exports"
    cr = closing_rows(exports_dir)
    members, below, no_close, not_book, void, ungraded, no_pick, mirror = [], [], [], [], [], [], [], []
    graded = 0
    for mid in sorted(res["rows"], key=lambda m: ((res["rows"][m][1].get("date") or ""), m)):
        fname, r = res["rows"][mid]
        e, lab, teams_differ = closing_entry(cr, mid, r)
        game = {"match_id": mid, "file": fname, "date": r.get("date"), "home": r.get("home_team"),
                "away": r.get("away_team")}
        if r.get("redated") or lab:
            void.append({**game, "label": r.get("redated") or lab,
                         "by": "the results export" if r.get("redated") else "the closing files on disk"})
            continue
        g = r.get("graded") if isinstance(r.get("graded"), dict) else {}
        hit = g.get("top_pick_hit")
        if not isinstance(hit, bool):
            ungraded.append(game)
            continue
        graded += 1
        pr = r.get("predicted") if isinstance(r.get("predicted"), dict) else {}
        pick = pr.get("top_pick")
        p = _num(pr.get(PROB.get(pick, ""))) if pick in PROB else None
        p = p if p is not None else (_num(pr.get("top_pick_prob")) if pick in PROB else None)
        if pick not in SIDE or p is None:
            no_pick.append(game)
            continue
        fair = g.get("close_fair") if isinstance(g.get("close_fair"), dict) else None
        q = _num(fair.get(SIDE[pick])) if fair else None
        if q is None:
            no_close.append({**game, "why": g.get("close_stale_book") or ("close_fair null" if not fair else
                                                                          f"no close fair for {SIDE[pick]}"),
                             "books": g.get("close_books")})
            continue
        if g.get("close_reference") in KALSHI_SOURCES:
            not_book.append({**game, "reference": g.get("close_reference")})
            continue
        gap = round((p - q) * 100, 9)
        if gap < min_gap_pp:
            below.append(game)
            if gap <= -min_gap_pp:                      # addendum 163 item 1: the mirror set, the pick 5pp BELOW
                mirror.append({**game, "pick": pick, "p": p, "q": q, "gap_pp": gap, "hit": hit})
            continue
        act = r.get("actual") if isinstance(r.get("actual"), dict) else {}
        m = {**game, "pick": pick, "side": SIDE[pick], "p": p, "q": q, "gap_pp": gap, "hit": hit,
             "score": (act.get("home_score"), act.get("away_score")), "result": act.get("result"),
             "close_at": g.get("close_at"), "close_min": g.get("close_minutes_before_start"),
             "stamp_age_h": g.get("close_book_stamp_age_h"), "books": g.get("close_books"),
             "reference": g.get("close_reference"), "unswitched": g.get("close_stale_unswitched"),
             "run": None, "computed_at": None, "model_version": None, "inj": None, "desk_pick": None,
             "pass_kind": None}
        m["call"] = call_label(e, teams_differ)
        if not teams_differ and e is not None:
            row = e[2]
            desk = row.get("desk") if isinstance(row.get("desk"), dict) else None
            prd = row.get("prediction") if isinstance(row.get("prediction"), dict) else {}
            m.update(run=e[0], computed_at=prd.get("computed_at"), model_version=prd.get("model_version"),
                     inj=injuries(row), desk_pick=desk.get("pick") if desk else None,
                     pass_kind=desk.get("pass_kind") if desk else None)
        members.append(m)
    return {"results": res, "closing": cr, "min_gap_pp": min_gap_pp, "graded": graded, "members": members,
            "below": below, "no_close": no_close, "not_book": not_book, "void": void, "ungraded": ungraded,
            "no_pick": no_pick, "mirror": mirror, **tally(members, mirror)}


def tally(members: list[dict], mirror: list[dict]) -> dict:
    """What is computed on the members and the mirror set: the hits, the Desk's calls, addendum 163 item 1's two
    tables, the cells and the injury split (read's, and the cut's on its N, 731 item 3(c))."""
    by_call: dict = {}
    for m in members:
        c = by_call.setdefault(m["call"], {"n": 0, "hits": 0})
        c["n"] += 1
        c["hits"] += m["hit"]
    return {"hits": sum(m["hit"] for m in members), "by_call": by_call, "table": stats(members),
            "mirror_table": stats(mirror), "cells": cells(members), "split": injury_split(members)}


# ---- THE CUT (ARCHITECT 2026-12-18, addendum 731 item 3(c) and (e)) ---------------------------------------------

def kickoff(x: dict) -> datetime | None:
    """A row's kickoff, its "date" (the match's current start) as naive UTC; None when it has none or it is not an ISO
    time (the cut cannot place it)."""
    v = x.get("date")
    if not isinstance(v, str) or not v.strip():
        return None
    try:
        d = datetime.fromisoformat(v.strip())
    except ValueError:
        return None
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _refuse(msg: str):
    from src.walters.venue_quote_age import Refused
    return Refused(msg)


def cut(out: dict, n: int) -> dict:
    """731 item 3(c) on read's output, before anything is printed: the first `n` members in order of kickoff, ties by
    match id, are the read; every other set is read to the Nth member's kickoff, that kickoff included (as 3(c) cuts
    the mirror). Of the members after the Nth only their number is kept (3(e): "how many members lie after it and
    nothing else of them"). REFUSED (Refused, one line, nothing else printed) when the cohort holds fewer than `n`
    members or a member has no kickoff the cut can order. A non-member with no kickoff is outside the read, counted."""
    members = out["members"]
    if len(members) < n:
        raise _refuse(f"REFUSED: --first-n {n}: the cohort holds {len(members)} members, fewer than {n}: no cut "
                      f"({CUT_BY}); nothing printed")
    undated = sum(1 for m in members if kickoff(m) is None)
    if undated:
        raise _refuse(f"REFUSED: --first-n {n}: {undated} member(s) carry no kickoff the cut can order ({CUT_BY}: in "
                      "order of kickoff); no cut; nothing printed")
    order = sorted(members, key=lambda m: (kickoff(m), m["match_id"]))
    keep, after = order[:n], order[n:]
    ko = kickoff(keep[-1])
    dropped = {m["match_id"] for m in after}

    def inside(x: dict) -> bool:
        k = kickoff(x)
        return k is not None and k <= ko and x["match_id"] not in dropped

    res = out["results"]
    rows = {mid: v for mid, v in res["rows"].items() if inside({"match_id": mid, "date": v[1].get("date")})}
    no_ko = sum(1 for mid, v in res["rows"].items() if mid not in dropped and kickoff(v[1]) is None)
    res_c = {**res, "rows": rows, "dupes": [d for d in res["dupes"] if d[0] in rows]}
    res_c["rows_read"] = len(rows) + len(res_c["dupes"])
    if res["source"] == "exports":
        res_c["files"] = _files_holding(res["files"], rows, res_c["dupes"])
    outside = (set(res["rows"]) - set(rows)) | dropped
    if "secondary" in res:                       # the cross-check on the read's matches; a files-only one by its date
        sec = res["secondary"]
        srows = {mid: v for mid, v in sec["rows"].items()
                 if mid in rows or (mid not in res["rows"] and inside({"match_id": mid, "date": v[1].get("date")}))}
        no_ko += sum(1 for mid, v in sec["rows"].items()
                     if mid not in res["rows"] and mid not in dropped and kickoff(v[1]) is None)
        sdupes = [d for d in sec["dupes"] if d[0] in srows]
        res_c["secondary"] = {**sec, "rows": srows, "dupes": sdupes, "files": _files_holding(sec["files"], srows, sdupes)}
        res_c["secondary"]["rows_read"] = len(srows) + len(sdupes)
        res_c["check"] = cross_check(res_c, res_c["secondary"])
        outside |= set(sec["rows"]) - set(srows)
    sets = {k: [x for x in out[k] if inside(x)]
            for k in ("below", "no_close", "not_book", "void", "ungraded", "no_pick", "mirror")}
    graded = len(keep) + sum(len(sets[k]) for k in ("below", "no_close", "not_book", "no_pick"))
    return {**out, "results": res_c, "closing": _closing_to(out["closing"], ko, outside), **sets, "members": keep,
            "graded": graded, **tally(keep, sets["mirror"]),
            "cut": {"n": n, "kickoff": ko, "after": len(after), "no_kickoff": no_ko}}


def _files_holding(names: list, rows: dict, dupes: list) -> list:
    """Under the cut, the results files that hold a row read to it (a kept row, or either copy of a kept duplicate), in
    the reader's order: a file holding only games after the cut is not named or counted."""
    held = {v[0] for v in rows.values()} | {f for d in dupes for f in d[1:]}
    return [x for x in names if x in held]


def _closing_to(cr: dict, ko: datetime, outside: set) -> dict:
    """Under the cut, the closing files' inventory read to the cut's kickoff, that kickoff included: the entries of a
    run that starts at or before it (a run with no start kept), less every entry of a PL game outside the read. Files,
    runs, families and matches are counted on those entries; the unreadable names stay whole (they hold no row read).
    The members' injury inputs were read before the cut, from every file, as without it."""
    rows, srcs = {}, {}
    for mid, v in cr["rows"].items():
        if mid in outside:
            continue
        pairs = [(e, x) for e, x in zip(v, (cr.get("exports") or {}).get(mid) or [{}] * len(v))
                 if e[0] is None or e[0] <= ko]
        if pairs:
            rows[mid], srcs[mid] = [e for e, _ in pairs], [x for _, x in pairs]
    runs = [e[0] for v in rows.values() for e in v if e[0] is not None]
    files = {x.get("file") for v in srcs.values() for x in v if x.get("file")}
    return {**cr, "rows": rows, "exports": srcs, "files": len(files), "runs": (min(runs), max(runs)) if runs else None,
            "families": sorted({e[1] for v in rows.values() for e in v if e[1]})}


def _game(x: dict) -> str:
    return f"match {x['match_id']} {(x['date'] or '-').replace('T', ' ')[:16]} {x['away'] or '?'} @ {x['home'] or '?'}"


def _member(m: dict) -> list[str]:
    team = {"HOME": m["home"], "AWAY": m["away"]}.get(m["side"], "Draw")
    age = []
    if m["close_min"] is not None:
        age.append(f"captured {m['close_min']} min before the start")
    if m["stamp_age_h"] is not None:
        stale = " (stale: over %dh)" % STALE_BOOK_H if (_num(m["stamp_age_h"]) or 0) > STALE_BOOK_H else ""
        age.append(f"book stamp {m['stamp_age_h']}h before the start{stale}")
    if not age:
        age.append("no age on the row")
    if m["inj"]:
        i = m["inj"]
        inj = (f"injuries home {i['home'] if i['home'] is not None else '-'} / away "
               f"{i['away'] if i['away'] is not None else '-'} ({i['source']}) · one-sided guard: {i['guard']} "
               f"(rule {'on' if desk_policy.INJURIES_ONE_SIDED_RULE['on'] else 'off'} in code; the Desk at the run: "
               f"{'PASS injuries_one_sided' if i['desk_guard'] else 'not a one-sided PASS'})")
    else:
        inj = "injuries: not in the closing files"
    hs, as_ = m["score"]
    call = m["call"] + (f" ({m['pass_kind']})" if m["call"] == "PASS" and m["pass_kind"] else "")
    run = f" · closing run {m['run']:%Y-%m-%d %H:%M}Z" if m["run"] else (" · closing run: no start" if m["inj"] else "")
    return [f"- {_game(m)} · file {m['file']}",
            f"    pick {m['pick']} ({team}) · model p {m['p']:.4f} · close fair {m['q']:.4f} · gap "
            f"{m['gap_pp']:+.2f}pp",
            f"    prediction stamp {m['computed_at'] or 'not in the closing files'}"
            + (f" (model {m['model_version']})" if m["model_version"] else ""),
            f"    close stamp {m['close_at'] or '-'} · {' · '.join(age)} · books {m['books']} · reference "
            f"{m['reference'] or 'absent'}" + (f" · unswitched: {m['unswitched']}" if m["unswitched"] else ""),
            f"    {inj}",
            f"    result {'hit' if m['hit'] else 'miss'} · score {hs if hs is not None else '-'}-"
            f"{as_ if as_ is not None else '-'} (result {m['result'] or '-'})",
            f"    the Desk's final call: {call}{run}"
            + (f" · desk pick {m['desk_pick']}" if m["desk_pick"] and m["desk_pick"] != m["side"] else "")]


def _pct(x) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def _table_line(label: str, t: dict) -> list[str]:
    head = f"- {label}: n {t['n']} · hits {t['hits']} ({_pct(t['rate'])})"
    if not t["n"]:
        return [head]
    lines = [head + f" · close-implied {_pct(t['implied'])} (±{t['implied_hw_pp']:.1f}pp at 95%: {IMPLIED_FORMULA}) "
                    f"· the model's own mean probability {_pct(t['model'])}"]
    if t["ret"] is None:
        lines.append(f"    hypothetical return at the close's fair price: — (no priced row; unpriced {t['unpriced']})")
    else:
        hw = "— (under 2 priced rows)" if t["ret_hw"] is None else f"±{t['ret_hw'] * 100:.1f} points"
        lines.append(f"    hypothetical return at the close's fair price {t['ret'] * 100:+.1f}% per unit, interval "
                     f"{hw} (approximate, 95%: {RETURN_FORMULA}) over {t['priced']} rows, before spread and fee"
                     + (f" · unpriced {t['unpriced']} (close fair not inside (0, 1))" if t["unpriced"] else ""))
    return lines


def _split_line(label: str, d: dict) -> str:
    return f"- {label}: " + " · ".join(f"{k} {v['n']} (hits {v['hits']})" for k, v in d.items())


def table_lines(out: dict) -> list[str]:
    """Addendum 163 item 1's table, the cells, the injury split and the pre-registration line. No verdict."""
    g, c, sp = out["min_gap_pp"], out["cells"], out["split"]
    n = out["table"]["n"]
    return (["THE TABLE (ARCHITECT 2026-10-24, addendum 163 item 1): what the cohort did, no verdict"]
            + _table_line(f"the positive-edge cohort (gap >= {g:+g}pp over the book close)", out["table"])
            + _table_line(f"the mirror set (gap <= {-g:+g}pp: the pick at least {g:g}pp BELOW the close)",
                          out["mirror_table"])
            + [f"- cells (the architect's cells from the 10-24 read, not knobs): gap >= {CELL_GAP_PP:+g}pp "
               f"(CELL_GAP_PP) n {c['gap']['n']} (hits {c['gap']['hits']}) · draw picks (CELL_PICK) n "
               f"{c['draw']['n']} (hits {c['draw']['hits']})",
               _split_line("injury split, by the one-sided guard's state", sp["guard"]),
               _split_line("injury split, by injury presence", sp["presence"]),
               f"- {PRE_REGISTRATION} · the cohort now: n {n} of {READ_AT_N}"])


def report(exports_dir, min_gap_pp: float = MIN_GAP_PP, echo=print, source: str = "db",
           since: str = DEFAULT_SINCE, db: str | None = None, first_n: int | None = None) -> dict:
    out = read(exports_dir, min_gap_pp, source, since, db)
    if first_n is not None:                          # 731 item 3(c): cut before a line is printed
        out = cut(out, first_n)
    res, cr = out["results"], out["closing"]
    d = str(exports_dir).rstrip("/")
    echo("PL POSITIVE-EDGE RECEIPT (ARCHITECT addendum 162 item 2(a); #92): read-only, no verdict")
    echo(f"ruling: \"{RULING}\"")
    echo(f"cohort line: top pick's model p minus the book close's fair p >= {min_gap_pp:+g}pp (--min-gap-pp; the ruled "
         "line, not a knob)")
    echo(f"keys: {KEYS}")
    if res["source"] == "db":
        ck = res["check"]
        echo(f"SOURCE: the database, read-only ({res.get('open') or 'mode=ro'}): prediction_outcomes of PL matches "
             f"from {res['since']}, "
             "each row built by export.result_row (#706: the primary source; the closing files beside; the results "
             "exports secondary)")
        echo(f"  graded predictions read {res['rows_read']} · matches {len(res['rows'])} · earlier predictions of a "
             f"match not taken {len(res['dupes'])} (one row per match: its latest graded prediction)")
        echo(f"  SECONDARY, results files {d}/{RESULTS_GLOB} (a cross-check, never a row): matches in both "
             f"{ck['both']} · in the database only {ck['db_only']} · in the files only {len(ck['exports_only'])}"
             + (f" ({', '.join(map(str, ck['exports_only']))})" if ck["exports_only"] else "")
             + f" · top pick or hit differ {len(ck['differ'])}"
             + (f" ({', '.join(map(str, ck['differ']))})" if ck["differ"] else ""))
        sec = res["secondary"]
        echo(f"    files read {len(sec['files'])}"
             + (f" · unreadable {len(sec['unreadable'])}: {', '.join(sec['unreadable'])}" if sec["unreadable"] else "")
             + (f" · not PL soccer {len(sec['not_pl'])}: {', '.join(sec['not_pl'])}" if sec["not_pl"] else "")
             + f" · duplicate copies dropped {len(sec['dupes'])}")
    else:
        echo(f"SOURCE: results files {d}/{RESULTS_GLOB} (--source exports; the database not read): "
             f"{len(res['files'])} read"
             + (f" ({', '.join(res['files'])})" if res["files"] else "")
             + (f" · unreadable {len(res['unreadable'])}: {', '.join(res['unreadable'])}" if res["unreadable"] else "")
             + (f" · not PL soccer {len(res['not_pl'])}: {', '.join(res['not_pl'])}" if res["not_pl"] else ""))
        echo(f"  results rows {res['rows_read']} · matches {len(res['rows'])} · duplicate copies dropped "
             f"{len(res['dupes'])} (one row per match_id, the newest file's: exported_at, then the name)")
    for mid, kept, dropped in res["dupes"]:
        echo(f"    match {mid}: kept {kept}, dropped {dropped}")
    runs = (f"runs {cr['runs'][0]:%Y-%m-%d %H:%M}Z to {cr['runs'][1]:%Y-%m-%d %H:%M}Z" if cr["runs"] else "runs —")
    echo(f"  closing files {d}/closing_*.json (redated.closing_rows; host/ never read): {cr['files']} read, {runs}, "
         f"families {', '.join(cr['families']) or '-'}, matches {len(cr['rows'])}"
         + (f" · unreadable {len(cr['unreadable'])}: {', '.join(cr['unreadable'])}" if cr["unreadable"] else ""))
    ct = out.get("cut")
    if ct:
        echo(f"THE CUT ({CUT_BY}): \"{CUT_RULING}\"")
        echo(f"  --first-n {ct['n']}: the first {ct['n']} members in order of kickoff, ties by match id · the "
             f"{_ordinal(ct['n'])} member's kickoff {ct['kickoff']:%Y-%m-%d %H:%M}Z · members after it "
             f"{ct['after']} (not in the read; nothing else of them is printed) · every other set read to that "
             "kickoff, that kickoff included (the results files and the closing files counted on the rows read to "
             "it)"
             + (f" · games with no kickoff the cut can place {ct['no_kickoff']} (outside the read)"
                if ct["no_kickoff"] else ""))
    echo(f"LEFT OUT: void {len(out['void'])} ({void_counts(x['label'] for x in out['void'])}) · ungraded "
         f"{len(out['ungraded'])} · no top pick {len(out['no_pick'])} · no close {len(out['no_close'])} · close not "
         f"the book close {len(out['not_book'])} · below the line {len(out['below'])}")
    for x in out["void"]:
        echo(f"  void: {_game(x)}: {x['label']} (by {x['by']})")
    for x in out["ungraded"]:
        echo(f"  ungraded: {_game(x)}")
    for x in out["no_pick"]:
        echo(f"  no top pick: {_game(x)}")
    for x in out["no_close"]:
        echo(f"  no close: {_game(x)}: {x['why']} (books {x['books']})")
    for x in out["not_book"]:
        echo(f"  close not the book close: {_game(x)}: close_reference {x['reference']}")
    echo(f"COHORT ({len(out['members'])} rows, by date)")
    for m in out["members"]:
        for line in _member(m):
            echo(line)
    calls = list(CALLS) + sorted(k for k in out["by_call"] if k not in CALLS)
    echo(f"SUMMARY: graded PL rows {out['graded']} · cohort {len(out['members'])} · cohort hits {out['hits']} of "
         f"{len(out['members'])} · by the Desk's final call: "
         + " · ".join(f"{k} {out['by_call'].get(k, {}).get('n', 0)} (hits {out['by_call'].get(k, {}).get('hits', 0)})"
                      for k in calls))
    for line in table_lines(out):
        echo(line)
    echo("PL-POSITIVE-EDGE-RECEIPT " + json.dumps({
        "min_gap_pp": min_gap_pp, "source": res["source"],
        "results_files": len((res.get("secondary") or res)["files"]),
        "results_rows": res["rows_read"],
        "matches": len(res["rows"]), "dupes_dropped": len(res["dupes"]), "closing_files": cr["files"],
        "graded": out["graded"], "cohort": len(out["members"]), "hits": out["hits"],
        "by_call": {k: v["n"] for k, v in out["by_call"].items()}, "void": len(out["void"]),
        "ungraded": len(out["ungraded"]), "no_pick": len(out["no_pick"]), "no_close": len(out["no_close"]),
        "not_book": len(out["not_book"]), "below": len(out["below"]), "mirror": len(out["mirror"]),
        "table": out["table"], "mirror_table": out["mirror_table"], "cells": out["cells"], "split": out["split"],
        "read_at_n": READ_AT_N,
        **({"first_n": ct["n"], "cut_kickoff": ct["kickoff"].isoformat() + "Z", "after_cut": ct["after"],
            "no_kickoff": ct["no_kickoff"]} if ct else {}),
        **({"db": res["open"]} if res.get("open") else {})}, sort_keys=True))
    return out


def _first_n(v: str) -> int:
    """--first-n as a whole number of 1 or more: anything else is argparse's error, exit 2, never a traceback."""
    try:
        n = int(v)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError(f"not a whole number of 1 or more: {v!r}")
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="addendum 162 item 2(a): the PL positive-edge cohort, from the results "
                                             "exports and the closing files")
    ap.add_argument("--exports", default="exports", help="the exports directory (default exports)")
    ap.add_argument("--min-gap-pp", type=float, default=MIN_GAP_PP,
                    help="the cohort line in pp (default 5, the ruled line; not a knob to tune)")
    ap.add_argument("--source", choices=("db", "exports"), default="db",
                    help="db (default, #706): the database read-only, the results exports a cross-check; exports: the "
                         "results files alone (the database not opened)")
    ap.add_argument("--since", default=DEFAULT_SINCE, type=_since,
                    help="--source db: matches from this date (UTC, YYYY-MM-DD)")
    ap.add_argument("--db", default=None,
                    help="--source db: the database to read. The app's configured file keeps its mode=ro open; any "
                         "other file is a copy, opened mode=ro&immutable=1 with no fallback, and refused (exit 2, "
                         "nothing read) under data/, with a -wal, -shm or -journal sidecar beside it, or absent "
                         "(addendum 731 item 3(e); 198 item 6(ii); 582 item 4). Default: the app's configured file")
    ap.add_argument("--first-n", type=_first_n, default=None, metavar="N",
                    help="the cut of addendum 731 item 3(c): the first N members in order of kickoff, ties by match "
                         "id; of the members after the Nth only their number is printed; every other set read to the "
                         "Nth member's kickoff, that kickoff included. Refused (exit 2) with fewer than N members")
    a = ap.parse_args(argv)
    if a.db is not None and a.source != "db":
        ap.error("--db names the database to read; --source exports never opens one")
    if a.first_n is not None and a.min_gap_pp != MIN_GAP_PP:
        ap.error(f"--first-n is the cut of {CUT_BY}, on the definition unchanged: --min-gap-pp must be "
                 f"{MIN_GAP_PP:g}, the ruled line")
    try:
        report(a.exports, a.min_gap_pp, source=a.source, since=a.since, db=a.db, first_n=a.first_n)
    except Exception as e:                       # a refused read-only open, copy or cut: one line, exit 2
        from src.walters import db_copy
        from src.walters.venue_quote_age import Refused
        if isinstance(e, (Refused, db_copy.CopyRefused)):
            print(str(e))
            return 2
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
