"""
THE TWO MACHINES' MLB ROWS OF 2026: SEVEN COUNTS (DEV 4, Lane D; ARCHITECT 2026-12-28 08:13 ET, addendum 822 item 2,
amending 753 item 5(c); 749 item 3(c); for the plan of 744 item 6(b), Refs #97), READ-ONLY.

THE DEFINITION is DEV 4's comment on #97, 7953296699 (2026-12-22), and this file follows it word by word. 822 item
2(c): "It prints what the comment says each count prints, in the comment's order, and nothing more." The numbers the
comment expects, and what each count decides, stand there; this receipt prints neither and judges nothing. Counts and
our own match and team ids, the gamePk of counts 2 and 3(b) and the host's club key of count 6: no score, no price, no
probability, no name. Beside the counts it prints a title, each file's name and sha256, and an END line.

THE TWO FILES (822 item 2(b)): --laptop, the laptop's own backup, and --host, the host's pulled copy. Each is a
.backup copy. Each passes mlb_pitchers_gate.check_db (an existing file, never created; never under the repo's data/ by
resolved path or by identity; never the app's configured database), is refused under ANY directory named data, case
ignored, as given or resolved (521 item 6 Q1's rule), and is refused beside a -wal, -shm or -journal file
(intl_shadow.copy_sidecars). Each is read on mlb_pitchers_gate.readonly_session (mode=ro + immutable=1, 198 item
6(ii)). The two must be two files with different bytes: one file passed twice would print no difference at all. The
sha256 of each is taken before the read and checked after it. No network; nothing is written, no __pycache__ either.

COMMON TO ALL (the comment's words):
- the base set: `matches` joined to `competitions` with sport 'MLB' and code 'MLB', season '2026', every status;
- the join: `matches.id`, accepted only where the guard agrees: the same home_team_id, the same away_team_id and the
  same gamePk (external_ids.mlb_stats_api, or any element of the list mlb_stats_api_prev where the first is absent:
  src/ingestion/mlb_twins.py moves a retired row's id there);
- what the join does not take is listed under count 1 and enters no other count over joined rows (2, 3(a), 4(a)). No
  second join is tried.

READINGS THE COMMENT LEAVES OPEN, each settled here and named in the PR:
- "enters no other count" and "each file alone" / "host file alone": the counts the comment gives to one file (1(c),
  3(b), 3(c), 4(b), 5, 6 and 7) read that file's rows whole, a row the join did not take among them.
- 1(a): an id is on a file where that file's base set holds it. The machines give out ids apart since 2026-10-26, so
  the other file can hold the same number for another competition's row.
- an empty key is an absent key, as the fallback reads its own.
- "null-safe" is SQL's IS: two nulls are equal. A SAME or DIFFER over a null score says so in brackets.
- 3(a): NULL ON ONE SIDE is a score null in one file and not in the other; "a null score on both" is a row with a
  null home_score or away_score in each file.
- 3(b) and 3(c): a score is each club's runs, so a game stored with its clubs reversed and the same runs is SAME; 3(c)
  takes the same two clubs in either orientation.
- 4: a difference is absolute, in whole seconds; "the ids from 60 up" are printed for (a) and for (b) ("the same
  classes"). An api_baseball_utc that cannot be read is counted on its own and enters no class.
- 5: a row without both scores is dropped before (c) and (d), as the path drops it. Where (a) is above 0 in either
  file, (c) and (d) are given for both id orders. They are given for both as well where the two orders disagree with
  (a) at 0: a club's tenth and eleventh latest rows can share one start. (b) is read in the statement's own order.
- 7: a prediction's place is its match row, in any MLB competition and any season, as evaluate_finished takes it.

EXIT 0 when the read reached its end; 2 on a refusal, nothing reported. Python 3.10 is the floor (CONTRIBUTING.md).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True      # 822 item 2(b), "writes nothing": no __pycache__ (nhl_cohort_count's rule)

import argparse  # noqa: E402
import os  # noqa: E402
from collections import Counter, defaultdict  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Callable  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CODE = "MLB"
SEASON = "2026"
NEXT_SEASON = "2027"                        # the season a price of count 5 is for
PATH_ROWS = 1000                            # training._generate_predictions_mlb: .limit(1000)
RECENT_ROWS = 10                            # baseball.estimate_run_profiles: recent_window=10 (recent_weight=0.30)
COPIED = (5218, 5308)                       # 749 item 3's two rows, copies of the two below (#569, #726, #727)
KEPT = (4390, 4446)
STATSAPI, PREV = "mlb_stats_api", "mlb_stats_api_prev"      # mlb_twins.SOURCE, mlb_twins.PREV
MARK = "dedupe_569"                         # mlb_twins.MARK
CLASSES = ("under 1 minute", "1 to 59 minutes", "60 to 719 minutes", "720 or more minutes")
FILES = ("laptop", "host")


class CountsRefused(RuntimeError):
    """A refused read: exit 2, nothing reported."""


# --------------------------------------------------------------------------
# The two files
# --------------------------------------------------------------------------


def check_copy(db: str, flag: str) -> Path:
    """The fence of nhl_cohort_count.check_copy for one of the two files; a refusal names its option and reads
    nothing."""
    from src.walters import intl_shadow as us
    from src.walters import mlb_pitchers_gate as mp
    try:
        p = Path(str(db)).expanduser()
        parts = list(p.parts) + list(p.resolve().parts)
    except (RuntimeError, OSError) as e:
        raise CountsRefused(f"{flag} {db} cannot be resolved ({type(e).__name__}); nothing read") from None
    if any(x.casefold() == "data" for x in parts):
        raise CountsRefused(f"{flag} {db} is under a directory named data (law 5); take the copy outside it; "
                            "nothing read")
    try:
        path = mp.check_db(db)
        sides = us.copy_sidecars(path)
        if not sides:
            mp.open_ro(path).close()
    except mp.GateRefused as e:
        raise CountsRefused(str(e).replace("--db", flag, 1) + "; nothing read") from None
    except OSError as e:
        raise CountsRefused(f"{flag} {db}: a sidecar beside it cannot be checked ({type(e).__name__}); nothing "
                            "read") from None
    if sides:
        raise CountsRefused(f"{flag} {db} has {', '.join(sides)} beside it: not a fresh .backup copy; immutable=1 "
                            "would ignore it and read a stale store; nothing read")
    return path


def _sha(path: Path, flag: str) -> str:
    from src.walters import intl_shadow as us
    try:
        return us.copy_sha256(path)
    except OSError as e:
        raise CountsRefused(f"{flag} {path} could not be hashed ({type(e).__name__}); nothing reported") from None


def on_copies(paths: dict, read):
    """({file: sha256}, read({file: session})) on the two immutable sessions. Refused where the two are one file or
    the same bytes, where a file changed during the read, or where a sidecar appeared beside one."""
    from src.walters import intl_shadow as us
    from src.walters import mlb_pitchers_gate as mp
    if os.path.samefile(paths["laptop"], paths["host"]):
        raise CountsRefused("--laptop and --host are one file; nothing read")
    before = {f: _sha(paths[f], "--" + f) for f in FILES}
    if before["laptop"] == before["host"]:
        raise CountsRefused("--laptop and --host hold the same bytes (one sha256): two machines' files are wanted; "
                            "nothing read")
    try:
        with mp.readonly_session(paths["laptop"]) as a, mp.readonly_session(paths["host"]) as b:
            out = read({"laptop": a, "host": b})
    except Exception as e:      # by its class alone: a driver's or a type's message can quote a stored value
        raise CountsRefused(f"the read failed ({type(e).__name__}), as it does on a missing table or column or on a "
                            "stored value the schema's types cannot read; nothing reported") from None
    for f in FILES:
        if us.copy_sidecars(paths[f]) or _sha(paths[f], "--" + f) != before[f]:
            raise CountsRefused(f"--{f} {paths[f]} changed during the read; nothing reported")
    return before, out


# --------------------------------------------------------------------------
# The counts
# --------------------------------------------------------------------------


def gamepks(m) -> set:
    """The row's gamePk by the comment's words: external_ids.mlb_stats_api, or every element of the list
    mlb_stats_api_prev where the first is absent; empty where the row holds neither."""
    ext = m.external_ids or {}
    v = ext.get(STATSAPI)
    if v is not None and str(v).strip():
        return {str(v)}
    prev = ext.get(PREV) or []
    return {str(x) for x in (prev if isinstance(prev, list) else [prev])}


def guard(a, b) -> list:
    """Every reason the laptop's row `a` and the host's row `b` of one id fail the guard; empty where they pass."""
    why = []
    if a.home_team_id != b.home_team_id:
        why.append("home_team_id differs")
    if a.away_team_id != b.away_team_id:
        why.append("away_team_id differs")
    pa, pb = gamepks(a), gamepks(b)
    if not pa or not pb:
        why.append("no gamePk on " + " and ".join(f for f, p in zip(FILES, (pa, pb)) if not p))
    elif not pa & pb:
        why.append("gamePk differs")
    return why


def _runs(m) -> tuple:
    return (m.home_score, m.away_score)


def _null(m) -> bool:
    return m.home_score is None or m.away_score is None


def same(rows: list) -> str:
    """SAME or DIFFER over the rows' scores, club by club and null-safe; a null score is said."""
    word = "SAME" if len({frozenset(zip((m.home_team_id, m.away_team_id), _runs(m))) for m in rows}) == 1 else "DIFFER"
    return word + (" (a null score)" if any(_null(m) for m in rows) else "")


def score_label(a, b) -> str | None:
    """3(a): None where the two rows' scores are equal, null-safe; else the first label that fits."""
    x, y = _runs(a), _runs(b)
    if x == y:
        return None
    if any((p is None) != (q is None) for p, q in zip(x, y)):
        return "NULL ON ONE SIDE"
    return "SWAPPED" if x == (y[1], y[0]) else "OTHER"


def time_class(x: datetime, y: datetime) -> str:
    """The class of the absolute difference in whole seconds; exactly 60 minutes is in "60 to 719"."""
    s = abs(int((x - y).total_seconds()))
    return CLASSES[0 if s < 60 else 1 if s < 3600 else 2 if s < 43200 else 3]


def _utc(v) -> datetime | None:
    """A stored api_baseball_utc (mlb_apisports writes p["utc"].isoformat(), naive UTC); None where unreadable."""
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d


def base_set(s) -> dict:
    """{id: Match} of the base set."""
    from sqlalchemy import select

    from src.db.schema import Competition, Match, Sport
    q = (select(Match).join(Competition, Match.competition_id == Competition.id)
         .where(Competition.sport == Sport.MLB, Competition.code == CODE, Match.season == SEASON).order_by(Match.id))
    return {m.id: m for m in s.execute(q).scalars()}


def path_statement(comp_id: int, season: str = NEXT_SEASON):
    """The live path's own statement (training._generate_predictions_mlb's prior_q), its loader options apart, which
    issue statements of their own; tests/test_mlb_two_machine_counts.py compares the two as SQL."""
    from sqlalchemy import select

    from src.db.schema import Match, MatchStatus
    return (select(Match).where(Match.competition_id == comp_id, Match.season != season,
                                Match.status == MatchStatus.FINISHED)
            .order_by(Match.utc_date.desc()).limit(PATH_ROWS))


def club_sums(rows: list, last: int | None = None) -> dict:
    """{team id: (games, runs for, runs against)} over the rows with both scores, in the order given; with `last`,
    over each club's latest `last` rows, as estimate_run_profiles takes them (a stable sort by start, descending)."""
    per = defaultdict(list)
    for m in rows:
        if not _null(m):
            per[m.home_team_id].append((m.utc_date, m.home_score, m.away_score))
            per[m.away_team_id].append((m.utc_date, m.away_score, m.home_score))
    out = {}
    for t, games in per.items():
        if last is not None:
            games = sorted(games, key=lambda g: g[0], reverse=True)[:last]
        out[t] = (len(games), sum(g[1] for g in games), sum(g[2] for g in games))
    return out


def _differ(a: dict, b: dict) -> int:
    return sum(1 for t in set(a) | set(b) if a.get(t) != b.get(t))


def path_rows(s) -> dict:
    """Count 5 for one file: the statement's rows, how many tie with the last and fall outside, and the 1,000 rows
    in each id order."""
    from sqlalchemy import select

    from src.db.schema import Competition, Match, Sport
    q = path_statement(s.execute(select(Competition.id).where(Competition.sport == Sport.MLB,
                                                              Competition.code == CODE)).scalar_one())
    rows = list(s.execute(q).scalars())
    # the starts are compared as datetimes, never as the stored text: SQLite keeps one instant in two spellings
    inside = {m.id for m in rows}
    every = s.execute(q.order_by(None).limit(None).with_only_columns(Match.id, Match.utc_date))
    tied = sum(1 for i, d in every if i not in inside and d == rows[-1].utc_date) if rows else 0
    return {"rows": rows, "tied": tied,
            "asc": list(s.execute(q.order_by(None).order_by(Match.utc_date.desc(), Match.id.asc())).scalars()),
            "desc": list(s.execute(q.order_by(None).order_by(Match.utc_date.desc(), Match.id.desc())).scalars())}


def ungraded(s) -> dict:
    """Count 7 for one file."""
    from sqlalchemy import select

    from src.db.schema import Match, MatchStatus, Prediction, PredictionOutcome, Sport
    seasons, n, marked, late = defaultdict(set), 0, 0, 0
    q = (select(Match.id, Match.season, Match.utc_date, Prediction.computed_at, Prediction.factor_breakdown)
         .join(Prediction, Prediction.match_id == Match.id)
         .outerjoin(PredictionOutcome, PredictionOutcome.prediction_id == Prediction.id)
         .where(Match.sport == Sport.MLB, Match.status == MatchStatus.FINISHED, PredictionOutcome.id.is_(None)))
    for mid, season, start, computed, factors in s.execute(q):
        n += 1
        seasons[season].add(mid)
        marked += bool((factors or {}).get(MARK))
        late += computed >= start
    held = {}
    for mid in COPIED + KEPT:
        ids = list(s.execute(select(Prediction.id).where(Prediction.match_id == mid)).scalars())
        held[mid] = (len(ids), len(list(s.execute(select(PredictionOutcome.id).where(
            PredictionOutcome.prediction_id.in_(ids))).scalars())))
    return {"n": n, "seasons": {k: sorted(v) for k, v in sorted(seasons.items())}, "marked": marked, "late": late,
            "held": held}


def club_keys(s, base: dict) -> dict:
    """Count 6: the host's club keys. A key is what mlb_apisports.sync_matches reads: a truthy
    teams.external_ids.api_baseball of an MLB team, as a string."""
    from sqlalchemy import select

    from src.db.schema import Sport, Team
    from src.ingestion.mlb_apisports import SOURCE
    keys = {t.id: str((t.external_ids or {}).get(SOURCE) or "")
            for t in s.execute(select(Team).where(Team.sport == Sport.MLB)).scalars()}
    clubs = {t for m in base.values() for t in (m.home_team_id, m.away_team_id)}
    twice = defaultdict(list)
    for t, k in sorted(keys.items()):
        if k:
            twice[k].append(t)
    return {"clubs": len(clubs), "without": sorted(t for t in clubs if not keys.get(t)),
            "idle": sorted(t for t, k in keys.items() if k and t not in clubs),
            "twice": {k: v for k, v in sorted(twice.items()) if len(v) > 1}}


def read_counts(s: dict) -> dict:
    """The seven counts from the two sessions."""
    from src.db.schema import MatchStatus
    from src.ingestion.mlb_apisports import NOTE_KEY, SOURCE, TIME_KEY, UNAVAILABLE
    lap, host = base_set(s["laptop"]), base_set(s["host"])
    fails = {i: guard(lap[i], host[i]) for i in sorted(set(lap) & set(host))}
    joined = [(lap[i], host[i]) for i, why in fails.items() if not why]
    live = [m for m in host.values() if m.status != MatchStatus.STALE_ORPHAN]
    c: dict = {}

    c["1a"] = {f: [mine[i] for i in sorted(set(mine) - set(other))]
               for f, mine, other in (("laptop", lap, host), ("host", host, lap))}
    c["1b"] = {i: why for i, why in fails.items() if why}
    c["1c"] = [(m.id, m.status.name, (m.external_ids or {}).get(NOTE_KEY) == UNAVAILABLE)
               for m in live if not (m.external_ids or {}).get(SOURCE)]

    c["2"] = Counter((a.status.name, b.status.name) for a, b in joined)
    c["2ids"] = defaultdict(list)
    for a, b in joined:
        if a.status != b.status:
            c["2ids"][(a.status.name, b.status.name)].append((a.id, sorted(gamepks(a) & gamepks(b))))

    fin = MatchStatus.FINISHED
    both = [(a, b) for a, b in joined if a.status == fin and b.status == fin]
    c["3a"] = {k: [a.id for a, b in both if score_label(a, b) == k] for k in ("NULL ON ONE SIDE", "SWAPPED", "OTHER")}
    c["3null"] = [a.id for a, b in both if _null(a) and _null(b)]
    c["3b"] = {}
    for f, rows in (("laptop", lap), ("host", host)):
        per = defaultdict(list)
        for m in rows.values():
            if m.status == fin:
                for pk in gamepks(m):
                    per[pk].append(m)
        c["3b"][f] = [(pk, [m.id for m in ms], same(ms)) for pk, ms in sorted(per.items()) if len(ms) > 1]
    c["3c"] = {}
    for i in COPIED:
        m = host.get(i)
        stored = (m.external_ids or {}).get(TIME_KEY) if m is not None else None
        start = _utc(stored) if stored else None
        if m is None:
            c["3c"][i] = "not in the host's base set"
        elif not stored:
            c["3c"][i] = "no api_baseball_utc on the row"
        elif start is None:
            c["3c"][i] = "its api_baseball_utc cannot be read"
        else:
            c["3c"][i] = [(o.id, same([m, o])) for o in host.values() if o.id != i and o.utc_date == start
                          and {o.home_team_id, o.away_team_id} == {m.home_team_id, m.away_team_id}]

    c["4a"] = {k: [] for k in CLASSES}
    for a, b in joined:
        c["4a"][time_class(a.utc_date, b.utc_date)].append(a.id)
    c["4b"], c["4bad"] = {k: [] for k in CLASSES}, []
    for m in live:
        stored = (m.external_ids or {}).get(TIME_KEY)
        if stored:
            t = _utc(stored)
            (c["4bad"] if t is None else c["4b"][time_class(t, m.utc_date)]).append(m.id)

    p = {f: path_rows(s[f]) for f in FILES}
    c["5"] = {f: {"rows": len(p[f]["rows"]), "tied": p[f]["tied"],
                  "inside": [i in {m.id for m in p[f]["rows"]} for i in COPIED],
                  "clubs": len({t for m in p[f]["rows"] for t in (m.home_team_id, m.away_team_id)})} for f in FILES}
    cd = {o: tuple(_differ(club_sums(p["laptop"][o], n), club_sums(p["host"][o], n)) for n in (None, RECENT_ROWS))
          for o in ("rows", "asc", "desc")}
    two = any(p[f]["tied"] for f in FILES) or cd["asc"] != cd["desc"]
    c["5cd"] = [("ids ascending", cd["asc"]), ("ids descending", cd["desc"])] if two else [("", cd["rows"])]

    c["6"] = club_keys(s["host"], host)
    c["7"] = {f: ungraded(s[f]) for f in FILES}
    return c


# --------------------------------------------------------------------------
# Printing
# --------------------------------------------------------------------------


def _ids(ids) -> str:
    ids = list(ids)
    return str(len(ids)) + (": " + ", ".join(str(i) for i in ids) if ids else "")


def render(c: dict, out: Callable[[str], None]) -> None:
    out("1. IDS")
    for f in FILES:
        out(f"  (a) base-set ids on the {f}'s file only: {len(c['1a'][f])}")
        for m in c["1a"][f]:
            out(f"      {m.id} · {m.status.name} · {m.utc_date.isoformat()}Z · teams {m.home_team_id}, "
                f"{m.away_team_id}")
    out(f"  (b) ids on both that fail the guard: {len(c['1b'])}")
    for i, why in c["1b"].items():
        out(f"      {i} · {' · '.join(why)}")
    out(f"  (c) host rows, not STALE_ORPHAN, with no api_baseball: {len(c['1c'])}")
    for i, st, noted in c["1c"]:
        out(f"      {i} · {st} · api_baseball_note 'apisports-unavailable': {'yes' if noted else 'no'}")

    out("2. STATUSES (joined rows; laptop / host)")
    for (a, b), n in sorted(c["2"].items()):
        out(f"  {a} / {b}: {n}")
        for i, pks in c["2ids"].get((a, b), []):
            out(f"      {i} · gamePk {', '.join(pks)}")

    out("3. SCORES")
    out("  (a) joined rows FINISHED on both whose scores differ:")
    for k, ids in c["3a"].items():
        out(f"      {k} {_ids(ids)}")
    out(f"      a null score on both {_ids(c['3null'])}")
    for f in FILES:
        out(f"  (b) the {f}'s file: gamePks held by two or more FINISHED rows: {len(c['3b'][f])}")
        for pk, ids, word in c["3b"][f]:
            out(f"      gamePk {pk} · {', '.join(str(i) for i in ids)} · {word}")
    out("  (c) the host's file: rows of the same two clubs at the row's api_baseball_utc:")
    for i, got in c["3c"].items():
        out(f"      {i} · " + (got if isinstance(got, str) else
                               "; ".join(f"{o} {word}" for o, word in got) or "none"))

    out("4. START TIMES")
    n = sum(len(v) for v in c["4b"].values()) + len(c["4bad"])
    for part, title in (("4a", "(a) joined rows, utc_date against utc_date:"),
                        ("4b", f"(b) the host's file, not STALE_ORPHAN, api_baseball_utc against utc_date: {n}")):
        out(f"  {title}")
        for k in CLASSES[:2]:
            out(f"      {k}: {len(c[part][k])}")
        for k in CLASSES[2:]:
            out(f"      {k}: {_ids(c[part][k])}")
    if c["4bad"]:
        out(f"      cannot be read: {_ids(c['4bad'])}")

    out("5. THE 1,000 ROWS A 2027 PRICE STARTS FROM")
    for f in FILES:
        r = c["5"][f]
        if r["rows"] < PATH_ROWS:
            out(f"  the {f}'s file holds fewer than 1,000: {r['rows']}")
        out(f"  (a) the {f}'s file: FINISHED rows at the last row's start that fall outside: {r['tied']}")
    for f in FILES:
        r = c["5"][f]
        out(f"  (b) the {f}'s file: " + " · ".join(f"{i} {'inside' if x else 'outside'}"
                                                 for i, x in zip(COPIED, r["inside"]))
            + f" · distinct team ids {r['clubs']}")
    for label, (whole, recent) in c["5cd"]:
        tail = f" ({label})" if label else ""
        out(f"  (c) team ids whose games, runs for or runs against differ{tail}: {whole}")
        out(f"  (d) the same for each club's latest 10 rows{tail}: {recent}")

    k = c["6"]
    out("6. THE HOST'S CLUB KEYS")
    out(f"  distinct team ids of the base set: {k['clubs']} · holding api_baseball "
        f"{k['clubs'] - len(k['without'])} · without it {_ids(k['without'])}")
    out(f"  MLB teams that hold the key and stand in no 2026 row: {_ids(k['idle'])}")
    out(f"  key values held by two teams: {len(k['twice'])}")
    for v, ids in k["twice"].items():
        out(f"      key {v!r} · teams {', '.join(str(i) for i in ids)}")

    out("7. PREDICTIONS THE HOST WOULD GRADE ON ITS FIRST RUN")
    for f in FILES:
        r = c["7"][f]
        out(f"  the {f}'s file: predictions on FINISHED MLB matches with no outcome {r['n']} · carrying dedupe_569 "
            f"{r['marked']} · computed at or after the stored start {r['late']}")
        for season, ids in r["seasons"].items():
            out(f"      season {season!r}, matches {_ids(ids)}")
    for f in FILES:
        out(f"  the {f}'s file: " + " · ".join(f"{i} predictions {n}, outcomes {o}"
                                              for i, (n, o) in c["7"][f]["held"].items()))


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="mlb_two_machine_counts.py",
                                 description="Read-only: seven counts on the two machines' MLB rows of 2026 "
                                             "(addendum 822 item 2; #97 comment 7953296699).")
    ap.add_argument("--laptop", required=True, metavar="COPY", help="the laptop's own .backup copy (mode=ro + "
                                                                    "immutable=1; never under a data/ directory)")
    ap.add_argument("--host", required=True, metavar="COPY", help="the host's pulled .backup copy (the same fence)")
    return ap


def main(argv: list | None = None, out: Callable[[str], None] = print) -> int:
    args = _parser().parse_args(argv)
    out("THE TWO MACHINES' MLB ROWS OF 2026: SEVEN COUNTS (read-only; counts and ids; nothing written)")
    try:
        paths = {"laptop": check_copy(args.laptop, "--laptop"), "host": check_copy(args.host, "--host")}
        shas, counts = on_copies(paths, read_counts)
    except CountsRefused as e:
        out(f"REFUSED: {e}")
        return 2
    for f in FILES:
        out(f"--{f} {paths[f].name} · sha256 {shas[f]} (the same after the read)")
    render(counts, out)
    out("END: exit 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
