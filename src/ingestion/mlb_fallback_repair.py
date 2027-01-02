"""
THE FALLBACK'S MISPAIRED TWINS, REPAIRED (ARCHITECT 2027-01-01 10:23 ET, addendum 873 item 3(b)-(c); #727), verbatim
but for the row ids, which stand in the addendum alone:
"(b) #727's SMALL PR IS ORDERED, rebuilt on main with the repair that held on your throwaway database: the provider's
game number goes to the row of its own game; the twin that held it is retired as the laptop's dedupe retired it there,
and its prediction is left as that dedupe left it on the laptop, mark included; the wrong note leaves the row that
receives the number. It retires [the two unplayed games] by the rule that retired them on the laptop. No row id stands
in the code. (c) ITS CONDITIONS. No migrate file, as you propose. One command: its dry run reads a copy, opened
read-only and immutable, prints the plan by our own row ids and writes nothing; its apply takes the chains' database
lock, as 842 item 2(c) asks of merge-teams; a second apply changes nothing. [...] It deletes no prediction row."

HOW THE ROWS CAME TO BE SO (the host only). Two rows held one game number: the FINISHED game and a SCHEDULED copy of it
(mlb_twins' class 2). The api-sports fallback (mlb_apisports.sync_matches) gives each row of ours the nearest game of
its two clubs within 12 hours that no other row has taken. The game took its own number; the copy, next at the same
start, took the number of the clubs' OTHER game near it, and that game's score; the other game's own row found none left
and was noted "apisports-unavailable". Two FINISHED rows then held one game number with two scores, which
dedupe-mlb-twins refuses (#727).

WHAT IS FOUND, BY SHAPE ALONE, in one season of the competition MLB:
  * A MISPAIRED TWIN: a game number two live rows of the same two clubs hold (home and away alike), both FINISHED, with
    different scores; exactly one of the two (the TWIN) holds a fallback number whose own game is another row (OWN) of
    the same clubs: FINISHED at exactly the time the fallback gave, with the twin's score, holding no fallback number
    and the note. The other row of the two is the game (KEPT). Anything else of two FINISHED rows with different scores
    is REFUSED and named, never guessed: no such row or two of them, one such row for two twins, both rows of the pair
    answering, a third live row, a number that two rows hold, a prediction of the twin already graded (its outcome was
    scored against the other game: what becomes of it is not this command's).
  * AN UNPLAYED GAME: retire-orphans' own candidates (mlb_orphans.is_candidate: a SCHEDULED postseason row without a
    score) on its two receipts. Receipt (2), the series arithmetic, is its own function on the rows of the file.
    Receipt (1), the provider's answer without the row's game number, cannot be asked here: the host never calls
    statsapi. It is read from the RECORD. Without both the row stays as it is, and the plan says why.

THE RECORD: a .backup copy of the laptop's database, where MLB is synced from statsapi, opened as the copy is. The dry
run needs it (--record) for two things:
  * the twins (addendum 174 item 5(c): "the row whose score matches the statsapi record is the game [...]; a group where
    neither score matches the record stays refused"): the record's one FINISHED row of the game number has KEPT's score,
    and its one FINISHED row of OWN's game number has the twin's score;
  * receipt (1): the record's one row of the game number is STALE_ORPHAN with retire-orphans' mark
    (mlb_orphans.ORPHANED_AT), which is written only after the provider's answer was read without it.

THE WRITES, each planned item:
  * the twin's fallback number goes to OWN, which loses the note and takes what the fallback's next run would write on
    it from that number (status_raw, and full_time_result), so that run changes nothing;
  * the twin is retired by mlb_twins.merge as class 2 is: STALE_ORPHAN, its game number moved to its _prev key, its
    references re-pointed to KEPT, each prediction marked dedupe_569 (never graded), KEPT's own state untouched. Its
    wrong score stays on it, labelled as 174 item 5(c) rules ("its score labelled "fallback mispaired""); the number it
    held is kept as history in api_baseball_prev;
  * an unplayed game becomes STALE_ORPHAN with retire-orphans' mark, nothing else on it changed: its prediction stays.
    Where the fallback gave it a number too, the number stays on it, and the plan says so: a later read of a provider
    list that still names the game sets the row SCHEDULED again. Without the number that read would add a new row.
Nothing is deleted and no row is added.

THE APPLY (repair(), under the chains' DB lock, one BEGIN IMMEDIATE transaction) has no record to read on the host. It
plans again from the live file, for the rows named (--match-ids: the rows to retire), and writes only if the plan's
FINGERPRINT is the one the dry run printed: sha256 over the ids, numbers, times, scores and counts each planned row
rests on (its `facts`). The dry run puts a row in that plan only when the record gave its receipt, so the fingerprint
carries the receipt. After the writes it reads back: of matches and predictions only the planned rows differ, and of
matches only in the columns the plan names; every referencing table holds as many rows as before; and a fresh plan finds
none of the named rows. Else ROLLBACK. Run again, it finds every named row repaired and writes nothing.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter

from src.ingestion import mlb_apisports as fb
from src.ingestion import mlb_orphans as mo
from src.ingestion import mlb_twins as mt

COMMAND = "repair-mlb-fallback"
COMPETITION = "MLB"
NUMBER, NUMBER_PREV = fb.SOURCE, f"{fb.SOURCE}_prev"          # the fallback's own game id on a row, and its history
SCORE_LABEL, MISPAIRED = f"{mt.SOURCE}_score_label", "fallback mispaired"           # addendum 174 item 5(c)
TAKES = ("status_raw", "full_time_result")               # what the fallback writes beside the score, which is equal
NOTHING = f"{COMMAND}: nothing to repair"


class RecordUnreadable(Exception):
    """The record holds no MLB row of the season: no receipt can be read from it."""


def _ext(m) -> dict:
    return m.external_ids or {}


def _score(m) -> tuple:
    return m.home_score, m.away_score


def _clubs(m) -> tuple:
    return m.home_team_id, m.away_team_id


def _val(v):
    return v.isoformat() if hasattr(v, "isoformat") else getattr(v, "name", v)


def _time(m):
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(_ext(m).get(fb.TIME_KEY)))
    except ValueError:
        return None


def _season_rows(s, season: str) -> list:
    from sqlalchemy import select

    from src.db.schema import Competition, Match, Sport
    return list(s.execute(select(Match).join(Competition, Match.competition_id == Competition.id).where(
        Competition.sport == Sport.MLB, Competition.code == COMPETITION, Match.season == season)
        .order_by(Match.id)).scalars())


def read_record(s, season: str) -> dict:
    """{game number: [{id, status, score, orphaned_at}]} of the record's MLB rows of the season, a retired twin's number
    (its _prev key) left out: it is the kept row's."""
    out: dict = {}
    rows = _season_rows(s, season)
    if not rows:
        raise RecordUnreadable(f"the record holds no MLB row of season {season}: no receipt can be read from it")
    for m in rows:
        if mt._sid(m):
            out.setdefault(mt._sid(m), []).append({"id": m.id, "status": mt._st(m), "score": _score(m),
                                                   "orphaned_at": _ext(m).get(mo.ORPHANED_AT)})
    return out


def _record_game(record: dict, pk: str, score: tuple, what: str) -> str | None:
    """None when the record's one live row of `pk` is FINISHED with `score`; else why not."""
    live = [r for r in record.get(pk, []) if r["status"] != "STALE_ORPHAN"]
    if len(live) != 1:
        return f"the record holds {len(live)} live rows of {what}'s game number, not one"
    if live[0]["status"] != "FINISHED" or live[0]["score"] != score:
        return f"the record's row of {what}'s game number ({live[0]['id']} there) is not FINISHED with its score"
    return None


def _receipt_one(record: dict, pk: str | None) -> dict:
    """Receipt (1) for an unplayed game, in mlb_orphans' verdicts, from the record (see the module doc)."""
    got = record.get(pk, []) if pk else []
    if not pk:
        return {"verdict": "NO RECEIPT", "why": "the row has no game number"}
    if len(got) != 1:
        return {"verdict": "NO RECEIPT", "why": f"the record holds {len(got)} rows of its game number, not one"}
    r = got[0]
    if r["status"] != "STALE_ORPHAN" or not r["orphaned_at"]:
        return {"verdict": "NO RECEIPT", "why": f"the record's row ({r['id']} there) is {r['status']}"
                + ("" if r["orphaned_at"] else ", without the mark of a game the provider dropped")}
    return {"verdict": "ABSENT", "why": f"the record's row ({r['id']} there) was retired on {r['orphaned_at'][:10]}, "
                                        "when the provider's answer no longer listed the game"}


def _own_games(x, rows: list) -> list:
    """The rows the fallback number on `x` belongs to (the module doc's OWN)."""
    at = _time(x)
    if not _ext(x).get(NUMBER) or at is None:
        return []
    return [o for o in rows if mt._st(o) == "FINISHED" and _clubs(o) == _clubs(x)
            and o.utc_date == at and _score(o) == _score(x) and not _ext(o).get(NUMBER)
            and _ext(o).get(fb.NOTE_KEY) == fb.UNAVAILABLE]


def _twin(s, tables, pk: str, pair: list, rows: list, live_pks: dict) -> dict:
    """{item} for a mispaired twin, or {refused}."""
    from sqlalchemy import func, select

    from src.db.schema import Prediction, PredictionOutcome

    if len({_clubs(m) for m in pair}) != 1:
        return {"refused": "the two rows are not of the same home and away clubs"}
    own = {m.id: _own_games(m, rows) for m in pair}
    hit = [m for m in pair if own[m.id]]
    if len(hit) != 1:
        return {"refused": ("neither row holds" if not hit else "both rows hold")
                + " a fallback number whose own game is stored on another row (the same clubs, FINISHED at the time "
                  "the fallback gave, the same score, no fallback number, the note)"}
    x, kept = hit[0], next(m for m in pair if m is not hit[0])
    if len(own[x.id]) > 1:
        return {"refused": f"two rows answer to the fallback number on {x.id}: "
                           + ", ".join(str(o.id) for o in own[x.id])}
    o = own[x.id][0]
    number = _ext(x)[NUMBER]
    also = [m.id for m in rows if m is not x and str(_ext(m).get(NUMBER)) == str(number)]
    if also:
        return {"refused": f"the fallback number on {x.id} stands on {', '.join(map(str, also))} too"}
    if live_pks.get(mt._sid(o)) != [o.id]:
        return {"refused": f"{o.id} does not hold a game number of its own"}
    preds = list(s.execute(select(Prediction).where(Prediction.match_id == x.id).order_by(Prediction.id)).scalars())
    graded = s.execute(select(func.count()).select_from(PredictionOutcome).where(
        PredictionOutcome.prediction_id.in_([p.id for p in preds]))).scalar()
    if graded:
        return {"refused": f"{graded} prediction(s) on {x.id} are graded, against the other game's score: not this "
                           "command's to settle"}
    move, left = mt.moves(s, tables, kept, x)
    takes = {f: getattr(x, f) for f in TAKES if getattr(x, f) is not None and getattr(x, f) != getattr(o, f)}
    return {"item": {
        "kind": "twin", "id": x.id, "kept": kept.id, "own": o.id, "number": number, "takes": takes,
        "predictions": [p.id for p in preds], "kept_number": bool(_ext(kept).get(NUMBER)),
        "merge": {"gamepk": pk, "class": 2, "kept": kept.id, "other": x.id, "takes": {}, "moves": move, "left": left},
        "own_pk": mt._sid(o), "scores": {"kept": _score(kept), "twin": _score(x)},
        "facts": ["twin", x.id, kept.id, o.id, pk, mt._sid(o), str(number), _val(_time(x)), _val(x.utc_date),
                  _val(kept.utc_date), _score(x), _score(kept), sorted(move.items()), sorted(left.items()),
                  [p.id for p in preds], sorted((k, _val(v)) for k, v in takes.items())]}}


def find(s, season: str, record: dict | None = None, named=None) -> dict:
    """The plan, read-only. With `record` (the dry run) each receipt is read from it. Without one (the apply) the rows
    `named` stand as the dry run read them, and every other row is left: the fingerprint says whether that is so."""
    from src.db.database import read_match_series
    from src.ingestion import match_dedupe as md

    md.SKIPPED_ABSENT.clear()
    tables = md._fk_tables(s)
    rows = _season_rows(s, season)
    by_id = {m.id: m for m in rows}
    groups = mt.groups(s)
    live_pks: dict = {}
    for m in rows:
        if mt._sid(m) and mt._st(m) != "STALE_ORPHAN":
            live_pks.setdefault(mt._sid(m), []).append(m.id)
    out = {"season": season, "rows": len(rows), "items": [], "refused": [], "stays": [], "other_twins": 0,
           "skipped_absent": sorted(md.SKIPPED_ABSENT), "tables": tables}
    for pk, pair in groups.items():
        if not any(m.id in by_id for m in pair):
            continue
        ids = [m.id for m in pair]
        if len({_score(m) for m in pair if mt._st(m) == "FINISHED"}) < 2:
            out["other_twins"] += 1                  # dedupe-mlb-twins' own classes: not read here
            continue
        if len(pair) != 2 or not all(i in by_id for i in ids):
            out["refused"].append({"ids": ids, "why": "not two live rows of this season and competition"})
            continue
        got = _twin(s, tables, pk, pair, rows, live_pks)
        why = got.get("refused")
        if why is None:
            it = got["item"]
            if record is not None:
                why = (_record_game(record, pk, it["scores"]["kept"], f"match {it['kept']}")
                       or _record_game(record, it["own_pk"], it["scores"]["twin"], f"match {it['own']}"))
            elif it["id"] not in (named or ()):
                out["stays"].append({"id": it["id"], "why": "a mispaired twin, not named"})
                continue
        if why:
            out["refused"].append({"ids": ids, "why": why})
        else:
            out["items"].append(got["item"])
    shared = [o for o, n in Counter(it["own"] for it in out["items"]).items() if n > 1]
    for it in [it for it in out["items"] if it["own"] in shared]:
        out["items"].remove(it)
        out["refused"].append({"ids": [it["kept"], it["id"]],
                               "why": f"{it['own']} answers to another twin's number too"})
    cands = [m for m in rows if mo.is_candidate(m, season, fb.POSTSEASON_TYPES)]
    fields = read_match_series(s, [m.id for m in rows if m.stage in fb.POSTSEASON_TYPES]) if cands else None
    for m in cands:
        series = [x for x in rows if x.stage == m.stage and set(_clubs(x)) == set(_clubs(m))]
        r2 = mo.receipt_two(m, series, fields, lambda t: f"team {t}")
        if record is not None:
            r1 = _receipt_one(record, mt._sid(m))
        elif m.id in (named or ()):
            r1 = {"verdict": "ABSENT", "why": "as the dry run read it in the record"}
        else:
            r1 = {"verdict": "NO RECEIPT", "why": "not named"}
        act = mo.action(r1, r2)
        row = {"id": m.id, "r1": r1, "r2": r2, "number": _ext(m).get(NUMBER)}
        if act != mo.RETIRE:
            out["stays"].append({**row, "why": act})
            continue
        out["items"].append({"kind": "unplayed", **row, "facts": [
            "unplayed", m.id, m.stage, str(row["number"]), r2["gis"], r2["k"], r2["clinch"], r2["own_n"],
            [[x.id, mt._sid(x), mt._st(x), _val(x.utc_date), _score(x)] for x in series]]})
    out["items"].sort(key=lambda it: it["id"])
    return out


def fingerprint(plan: dict) -> str:
    return hashlib.sha256(json.dumps([plan["season"], [it["facts"] for it in plan["items"]]], sort_keys=True,
                                     default=str).encode()).hexdigest()


def write(s, plan: dict, at: str) -> None:
    """Every planned item, in the caller's transaction (the module doc's WRITES)."""
    from src.db.schema import Match, MatchStatus

    for it in plan["items"]:
        x = s.get(Match, it["id"])
        ext = dict(_ext(x))
        if it["kind"] == "unplayed":
            x.external_ids, x.status = {**ext, mo.ORPHANED_AT: at}, MatchStatus.STALE_ORPHAN
            continue
        o = s.get(Match, it["own"])
        # the number first, and by hand: mlb_twins.merge would hand it to the kept row, whose score it would overwrite
        ext[NUMBER_PREV] = sorted({*(ext.get(NUMBER_PREV) or []), str(ext.pop(NUMBER))})
        x.external_ids = {**ext, SCORE_LABEL: MISPAIRED}
        o.external_ids = {**{k: v for k, v in _ext(o).items() if k != fb.NOTE_KEY}, NUMBER: it["number"]}
        for f, v in it["takes"].items():
            setattr(o, f, v)
        mt.merge(s, plan["tables"], it["merge"], at)
    s.flush()


def _table(s, name: str) -> tuple[list, dict]:
    """(the columns, {id: the stored row}) of a whole table, by raw SQL."""
    got = s.connection().exec_driver_sql(f"SELECT * FROM {name}")
    cols = list(got.keys())
    return cols, {row[cols.index("id")]: tuple(row) for row in got}


def _before(s, tables) -> dict:
    """What read_back compares with: the rows of matches and predictions, and every referencing table's row count."""
    from sqlalchemy import func, select

    from src.db.schema import PredictionOutcome
    return {"matches": _table(s, "matches"), "predictions": _table(s, "predictions"),
            "counts": {t.name: s.execute(select(func.count()).select_from(t)).scalar()
                       for t in {t.name: t for t, _c, _u in tables}.values()}
            | {"prediction_outcomes": s.execute(select(func.count()).select_from(PredictionOutcome)).scalar()}}


def read_back(s, plan: dict, before: dict) -> list:
    """What must hold before the commit; [] when it all does, else each failure in words."""
    after = _before(s, plan["tables"])
    may: dict = {}                                   # the columns of matches each planned row may differ in
    for it in plan["items"]:
        may[it["id"]] = {"status", "external_ids"}
        if it["kind"] == "twin":
            may[it["kept"]], may[it["own"]] = {"external_ids"}, {"external_ids", *it["takes"]}
    want = {"matches": may, "predictions": {p: {"match_id", "factor_breakdown"} for it in plan["items"]
                                            for p in it.get("predictions", ())}}
    bad = []
    for t, cols in want.items():
        names, a = before[t]
        b = after[t][1]
        bad += [f"{t} {i} is {'gone' if i in a else 'new'}" for i in sorted(set(a) ^ set(b))]
        for i in sorted(set(a) & set(b)):
            odd = sorted(c for c, x, y in zip(names, a[i], b[i]) if x != y and c not in cols.get(i, ()))
            if odd:
                bad.append(f"{t} {i} changed in {', '.join(odd)}, which the plan does not name")
    bad += [f"{t} holds {after['counts'][t]} rows, {n} before" for t, n in before["counts"].items()
            if after["counts"][t] != n]
    s.expire_all()
    ids = {it["id"] for it in plan["items"]}
    again = find(s, plan["season"], named=ids)
    left = ids & ({it["id"] for it in again["items"]} | {i for x in again["refused"] for i in x["ids"]})
    left |= ids - repaired(s, plan["season"], ids)
    own = {m.id: _ext(m) for m in _season_rows(s, plan["season"])}
    left |= {it["id"] for it in plan["items"] if it["kind"] == "twin" and (
        own[it["own"]].get(NUMBER) != it["number"] or fb.NOTE_KEY in own[it["own"]])}
    if left:
        bad.append(f"not repaired after the writes: {', '.join(map(str, sorted(left)))}")
    return bad


def repaired(s, season: str, ids) -> set:
    """Those of `ids` this command (or, for an unplayed game, retire-orphans) has retired."""
    return {m.id for m in _season_rows(s, season) if m.id in ids and mt._st(m) == "STALE_ORPHAN"
            and not (_ext(m).get(NUMBER) and _ext(m).get(SCORE_LABEL))
            and (_ext(m).get(SCORE_LABEL) == MISPAIRED or _ext(m).get(mo.ORPHANED_AT))}


def _own_words(why: str) -> str:
    """A receipt's reason without a game number or a score in brackets: the plan is printed by our own row ids."""
    return re.sub(r" \((?:None|\d+)-(?:None|\d+)\)", "", re.sub(r"(gamePk)(?: \([^)]*\)| \S+)", r"\1", why))


def lines(plan: dict) -> list[str]:
    def n(d):
        return ", ".join(f"{k} {v}" for k, v in sorted(d.items())) or "nothing"

    L = [f"  season {plan['season']}: MLB rows {plan['rows']} · other game numbers held by two or more live "
         f"rows (dedupe-mlb-twins' to judge, not read here): {plan['other_twins']}"]
    if plan["skipped_absent"]:
        L.append("  reference tables absent from the file, skipped (they hold no references): "
                 + ", ".join(plan["skipped_absent"]))
    for it in plan["items"]:
        if it["kind"] == "unplayed":
            L.append(f"  [unplayed] match {it['id']}: to STALE_ORPHAN with retire-orphans' mark, nothing else on it "
                     f"changed · receipt 1 {it['r1']['verdict']} ({it['r1']['why']}) · receipt 2 {it['r2']['verdict']} "
                     f"({_own_words(it['r2']['why'])}) · a fallback number: "
                     + ("yes, and it stays: a later read of a provider list that still names the game sets the row "
                        "SCHEDULED again" if it["number"] else "no"))
            continue
        g = it["merge"]
        L.append(f"  [twin] match {it['id']} is the game of match {it['kept']} stored twice, and holds the fallback "
                 f"number and the score of match {it['own']}")
        L.append(f"      match {it['own']}: receives the number, loses the note {fb.UNAVAILABLE}"
                 + (f", takes {', '.join(sorted(it['takes']))}" if it["takes"] else ""))
        L.append(f"      match {it['id']}: to STALE_ORPHAN, its score labelled \"{MISPAIRED}\"")
        L.append(f"      match {it['kept']}: kept as it is (a fallback number of its own: "
                 f"{'yes' if it['kept_number'] else 'no'}) · re-pointed to it: {n(g['moves'])} · left on {it['id']}: "
                 f"{n(g['left'])}")
        L.append(f"      predictions marked {mt.MARK}, never graded: "
                 + (", ".join(map(str, it["predictions"])) or "none"))
    for x in plan["refused"]:
        L.append(f"  [REFUSED] matches {', '.join(map(str, x['ids']))}: {x['why']} · nothing is written on them")
    for x in plan["stays"]:
        L.append(f"  [stays] match {x['id']}: {x['why']}" + (
            f" · receipt 1 {x['r1']['verdict']} ({x['r1']['why']}) · receipt 2 {x['r2']['verdict']} "
            f"({_own_words(x['r2']['why'])})" if "r1" in x else ""))
    return L


def last_line(plan: dict, mode: str) -> str:
    k = [it["kind"] for it in plan["items"]]
    if not k and not plan["refused"] and not plan["stays"]:
        return NOTHING
    return (f"{COMMAND} · {mode} · twins {k.count('twin')} · unplayed games {k.count('unplayed')} · refused "
            f"{len(plan['refused'])} · left as they are {len(plan['stays'])}")


def repair(path, season: str, named: set, expect: str, at: str, out) -> int:
    """The apply, one transaction on the live file at `path` (the caller holds the DB lock and has verified the
    backup). 0: written, or nothing to repair. 2: refused, nothing written; or written, a twin refused and left. 1:
    rolled back."""
    from sqlalchemy.exc import OperationalError
    from sqlalchemy.orm import Session

    from src.ingestion import match_dedupe as md
    from src.ingestion.college_nfl_retire import ROLLED_BACK, write_engine

    eng = write_engine(path)
    conn = trans = None
    committing = False
    try:
        conn = eng.connect()
        try:
            trans = conn.begin()                                        # BEGIN IMMEDIATE
        except OperationalError as e:
            out(f"REFUSED (nothing written): the file cannot be taken for writing ({e.orig}); run it again")
            return 2
        s = Session(bind=conn, autoflush=False, expire_on_commit=False)
        plan = find(s, season, named=named)
        for ln in lines(plan):
            out(ln)
        absent = set(named) - {it["id"] for it in plan["items"]}
        if not plan["items"] and absent == repaired(s, season, absent):
            trans.rollback()
            out(NOTHING)
            return 0
        got, why = fingerprint(plan), md._check_allows_orphan(s)
        if why is None and absent:
            why = f"named, and not planned for repair: {', '.join(map(str, sorted(absent)))}"
        if why is None and got != expect:
            why = (f"this plan's fingerprint is {got}, not the one given: the file changed since the dry run, or other "
                   "rows are named; run the dry run again")
        if why:
            trans.rollback()
            out(f"REFUSED (nothing written): {why}")
            return 2
        before = _before(s, plan["tables"])
        write(s, plan, at)
        bad = read_back(s, plan, before)
        if bad:
            raise RuntimeError("; ".join(bad))
        committing = True
        trans.commit()
    except Exception as e:  # noqa: BLE001 - rolled back and receipted, never a half-written run
        if trans is not None and trans.is_active:
            trans.rollback()
        cause = getattr(e, "orig", None) or e        # the driver's words alone: never a statement with its values
        out(f"{ROLLED_BACK}: {type(cause).__name__}: {cause}"[:400])
        return 1
    except BaseException:                            # an interrupt: SQLite keeps all of it or none
        if not committing and trans is not None and trans.is_active:
            trans.rollback()
        out(f"{ROLLED_BACK}: interrupted" if not committing else "INTERRUPTED at the commit: the dry run on a fresh "
            "copy says whether the repair was written")
        raise
    finally:
        if conn is not None:
            conn.close()
        eng.dispose()
    out("  read back: only the planned rows changed, and only as planned; every table holds as many rows as before")
    out(last_line(plan, "APPLIED"))
    return 2 if plan["refused"] else 0
