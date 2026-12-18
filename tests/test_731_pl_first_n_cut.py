"""ARCHITECT 2026-12-18 09:09 ET, addendum 731 item 3 (#92), verbatim in part:

"(c) THE CUT: THE FIRST 60 MEMBERS IN ORDER OF KICKOFF, ties by match id, on the definition unchanged (top pick, +5pp,
the book close, stale stamps counted). The members after the 60th, three today, are not in the read, and nobody prints a
figure of them before it or in it. The mirror set is cut at the 60th member's kickoff, that kickoff included. The table,
the two cells and the injury split are the receipt's own, on those 60."
"(e) THE VEHICLE. The receipt cannot cut, and it reads only the live database of the machine it runs on. DEV 2: one
small PR, read-only code: --first-n N, the cut of (c), printing the Nth member's kickoff and how many members lie after
it and nothing else of them; and --db COPY, mode=ro with immutable=1 (198 item 6(ii)); --exports as now. Tests on
synthetic rows only."

Every row here is invented (match ids 81xx and 77xx, teams "Home <id>" / "Away <id>", kickoffs in November 2026); every
database is a throwaway file under tmp_path; nothing is run on a stored game (731 item 3(g))."""
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import scripts.pl_positive_edge_receipt as pe
from src.walters import db_copy
from tests.test_pl_positive_edge_receipt import pred_row, result_row, write_results
from tests.test_void_redated import write_closing

K1, K2, K3, K4 = "2026-11-01T15:00:00", "2026-11-08T15:00:00", "2026-11-22T15:00:00", "2026-11-29T15:00:00"
MEMBER = dict(p=(0.60, 0.20, 0.20), fair=(0.50, 0.25, 0.25))            # home +10pp
MIRROR = dict(p=(0.40, 0.30, 0.30), fair=(0.50, 0.25, 0.25))            # home -10pp: the mirror set
BELOW = dict(p=(0.52, 0.24, 0.24), fair=(0.50, 0.25, 0.25))             # home +2pp: under the line, not the mirror
LAB = "void: re-dated 2026-11-01 15:00Z → 2026-11-29 15:00Z"


def cut_world(tmp_path):
    """Five members: 8101 (K1, hit), 8102 (K2, miss), 8113 and 8120 (both K3: 8113 first by match id), 8105 (K4, the
    lowest id after the first but the latest kickoff). With --first-n 3 the read is 8101, 8102, 8113; 8120 and 8105 lie
    after it. Beside them, read to K3 inclusive: mirror 8201 (K2) and 8202 (K3, the cut's own kickoff); below 8211 (K3);
    no close 8221 (K1); void 8232 (K2); and after K3, never printed: mirror 8203, below 8212, no close 8222, void 8231,
    ungraded 8241 (all K4). 8120 is also in two results files (a copy dropped), as is 8101."""
    write_results(tmp_path, "2026-11-30", [
        result_row(8101, date=K1, hit=True, **MEMBER),
        result_row(8102, date=K2, hit=False, score=(0, 1), **MEMBER),
        result_row(8113, date=K3, hit=True, **MEMBER),
        result_row(8120, date=K3, hit=True, **MEMBER),
        result_row(8105, date=K4, hit=True, **MEMBER),
        result_row(8201, date=K2, hit=False, score=(0, 2), **MIRROR),
        result_row(8202, date=K3, hit=False, score=(1, 2), **MIRROR),
        result_row(8203, date=K4, hit=True, **MIRROR),
        result_row(8211, date=K3, hit=True, **BELOW),
        result_row(8212, date=K4, hit=True, **BELOW),
        result_row(8221, date=K1, p=(0.70, 0.20, 0.10), fair=None),
        result_row(8222, date=K4, p=(0.70, 0.20, 0.10), fair=None),
        result_row(8231, date=K4, redated=LAB, **MEMBER),
        result_row(8232, date=K2, redated=LAB, **MEMBER),
        result_row(8241, date=K4, hit=None, **MEMBER)], exported_at="2026-11-30T08:30:00Z")
    write_results(tmp_path, "2026-11-23", [result_row(8120, date=K3, hit=False, score=(0, 0), **MEMBER),
                                           result_row(8101, date=K1, hit=False, score=(0, 0), **MEMBER)],
                  exported_at="2026-11-23T08:30:00Z")


AFTER = (8120, 8105, 8203, 8212, 8222, 8231, 8241)                     # after the cut: never in the text


def run(tmp_path, **kw):
    out = []
    res = pe.report(tmp_path, echo=out.append, **{"source": "exports", **kw})
    return "\n".join(out), res


def payload(text: str) -> dict:
    line = next(x for x in text.splitlines() if x.startswith("PL-POSITIVE-EDGE-RECEIPT "))
    return json.loads(line[len("PL-POSITIVE-EDGE-RECEIPT "):])


def test_without_the_cut_the_read_is_as_before(tmp_path):
    cut_world(tmp_path)
    text, res = run(tmp_path)
    assert [m["match_id"] for m in res["members"]] == [8101, 8102, 8113, 8120, 8105]
    assert "cut" not in res and "THE CUT" not in text and "first_n" not in payload(text)


def test_the_first_n_members_in_order_of_kickoff_ties_by_match_id(tmp_path):
    cut_world(tmp_path)
    text, res = run(tmp_path, first_n=3)
    assert [m["match_id"] for m in res["members"]] == [8101, 8102, 8113]           # 8120 ties 8113 at K3: after it
    assert res["cut"] == {"n": 3, "kickoff": datetime(2026, 11, 22, 15, 0), "after": 2, "no_kickoff": 0}
    assert ("  --first-n 3: the first 3 members in order of kickoff, ties by match id · the 3rd member's kickoff "
            "2026-11-22 15:00Z · members after it 2 (not in the read; nothing else of them is printed) · every other "
            "set read to that kickoff, that kickoff included") in text
    assert f'THE CUT (ARCHITECT 2026-12-18, addendum 731 item 3(c)): "{pe.CUT_RULING}"' in text
    assert "COHORT (3 rows, by date)" in text


def test_nothing_of_a_member_after_the_cut_is_printed_nor_any_game_after_its_kickoff(tmp_path):
    cut_world(tmp_path)
    text, res = run(tmp_path, first_n=3)
    for mid in AFTER:
        assert str(mid) not in text, mid                    # no id, no team, no line, no dropped copy
    assert "match 8101: kept soccer_PL_results_2026-11-30.json, dropped soccer_PL_results_2026-11-23.json" in text
    r = res["results"]
    assert sorted(r["rows"]) == [8101, 8102, 8113, 8201, 8202, 8211, 8221, 8232]
    assert r["dupes"] == [(8101, "soccer_PL_results_2026-11-30.json", "soccer_PL_results_2026-11-23.json")]
    assert "results rows 9 · matches 8 · duplicate copies dropped 1" in text       # 8 rows and 8101's dropped copy


def test_the_mirror_and_every_other_set_are_read_to_the_cut_kickoff_included(tmp_path):
    cut_world(tmp_path)
    text, res = run(tmp_path, first_n=3)
    assert [x["match_id"] for x in res["mirror"]] == [8201, 8202]                    # 8202 at K3: included
    assert sorted(x["match_id"] for x in res["below"]) == [8201, 8202, 8211]
    assert [x["match_id"] for x in res["no_close"]] == [8221] and [x["match_id"] for x in res["void"]] == [8232]
    assert res["ungraded"] == [] and res["graded"] == 7                             # 3 members, 3 below, 1 no close
    assert ("LEFT OUT: void 1 (re-dated 1 · placeholder kickoff 0) · ungraded 0 · no top pick 0 · no close 1 · close "
            "not the book close 0 · below the line 3") in text
    m = res["mirror_table"]
    assert (m["n"], m["hits"]) == (2, 0)


def test_the_table_the_cells_and_the_split_are_on_the_n(tmp_path):
    cut_world(tmp_path)
    text, res = run(tmp_path, first_n=3)
    t = res["table"]
    assert (t["n"], t["hits"]) == (3, 2) and res["hits"] == 2                      # 8101 hit, 8102 miss, 8113 hit
    assert res["cells"] == {"gap": {"n": 0, "hits": 0}, "draw": {"n": 0, "hits": 0}}
    assert res["split"]["guard"]["no injury data / no closing row"] == {"n": 3, "hits": 2}
    assert res["by_call"] == {"no closing row": {"n": 3, "hits": 2}}
    assert "SUMMARY: graded PL rows 7 · cohort 3 · cohort hits 2 of 3" in text
    assert "the cohort now: n 3 of 60" in text
    p = payload(text)
    assert (p["cohort"], p["hits"], p["graded"], p["mirror"], p["matches"], p["results_rows"]) == (3, 2, 7, 2, 8, 9)
    assert (p["first_n"], p["cut_kickoff"], p["after_cut"], p["no_kickoff"]) == (3, "2026-11-22T15:00:00Z", 2, 0)
    assert p["table"]["n"] == 3 and p["table"]["hits"] == 2


def test_a_cut_at_the_whole_cohort_drops_no_member(tmp_path):
    cut_world(tmp_path)
    text, res = run(tmp_path, first_n=5)
    assert [m["match_id"] for m in res["members"]] == [8101, 8102, 8113, 8120, 8105]
    assert res["cut"]["after"] == 0 and res["cut"]["kickoff"] == datetime(2026, 11, 29, 15, 0)
    assert "the 5th member's kickoff 2026-11-29 15:00Z · members after it 0" in text


def test_fewer_members_than_n_is_refused_exit_2_one_line(tmp_path, capsys):
    cut_world(tmp_path)
    assert pe.main(["--exports", str(tmp_path), "--source", "exports", "--first-n", "60"]) == 2
    out = capsys.readouterr().out
    assert out.strip() == ("REFUSED: --first-n 60: the cohort holds 5 members, fewer than 60: no cut (ARCHITECT "
                           "2026-12-18, addendum 731 item 3(c)); nothing printed")


def test_a_member_with_no_kickoff_is_refused_exit_2_one_line(tmp_path, capsys):
    write_results(tmp_path, "2026-11-30", [result_row(8101, date=K1, **MEMBER), result_row(8102, date=None, **MEMBER),
                                           result_row(8103, date="not a time", **MEMBER)])
    assert pe.main(["--exports", str(tmp_path), "--source", "exports", "--first-n", "1"]) == 2
    out = capsys.readouterr().out
    assert len(out.strip().splitlines()) == 1 and "2 member(s) carry no kickoff the cut can order" in out
    assert "8102" not in out and "8103" not in out


def test_a_game_that_is_not_a_member_and_has_no_kickoff_is_outside_the_read_and_counted(tmp_path):
    write_results(tmp_path, "2026-11-30", [result_row(8101, date=K1, **MEMBER),
                                           result_row(8301, date=None, p=(0.70, 0.20, 0.10), fair=None)])
    text, res = run(tmp_path, first_n=1)
    assert res["no_close"] == [] and res["cut"]["no_kickoff"] == 1 and "8301" not in text
    assert "games with no kickoff the cut can place 1 (outside the read)" in text


def test_the_closing_files_are_counted_on_the_rows_read_to_the_cut_kickoff(tmp_path):
    """A run at or before the cut's kickoff is read, less a PL game outside the read; a run after it is not counted. A
    closing file that holds only games after the cut changes nothing printed."""
    cut_world(tmp_path)
    k3 = datetime(2026, 11, 22, 14, 0)
    write_closing(tmp_path, datetime(2026, 11, 1, 18, 0), [{"match_id": 9902, "home_team": "x", "away_team": "y"}])
    write_closing(tmp_path, k3, [pred_row(8113, utc=K3), pred_row(8120, utc=K3)], fam="SOCCER")   # 8120: after it
    write_closing(tmp_path, datetime(2026, 11, 22, 16, 0), [{"match_id": 9901, "home_team": "x", "away_team": "y"}],
                  fam="NFL")                                                    # a run after the cut's kickoff
    text, res = run(tmp_path, first_n=3)
    assert ("closing_*.json (redated.closing_rows; host/ never read): 2 read, runs 2026-11-01 18:00Z to 2026-11-22 "
            "14:00Z, families MLB, SOCCER, matches 2") in text                  # 9902 and 8113
    assert sorted(res["closing"]["rows"]) == [8113, 9902] and payload(text)["closing_files"] == 2
    assert "(the results files and the closing files counted on the rows read to it)" in text
    assert [m["match_id"] for m in res["members"]] == [8101, 8102, 8113] and res["members"][2]["run"] == k3
    write_closing(tmp_path, datetime(2026, 11, 29, 14, 0), [pred_row(8105, utc=K4)], fam="SOCCER")  # after it alone
    assert run(tmp_path, first_n=3)[0] == text
    full, _ = run(tmp_path)                                                       # without the cut: as before
    assert "4 read, runs 2026-11-01 18:00Z to 2026-11-29 14:00Z, families MLB, NFL, SOCCER, matches 5" in full


def test_a_results_file_holding_only_games_after_the_cut_is_not_named_or_counted(tmp_path):
    cut_world(tmp_path)
    write_results(tmp_path, "2026-12-01", [result_row(8130, date=K4, **MEMBER)], exported_at="2026-12-01T08:30:00Z")
    text, res = run(tmp_path, first_n=3)
    assert "soccer_PL_results_2026-12-01.json" not in text and "8130" not in text
    assert ("SOURCE: results files " in text and "2 read (soccer_PL_results_2026-11-23.json, "
            "soccer_PL_results_2026-11-30.json)" in text)
    assert payload(text)["results_files"] == 2 and res["cut"]["after"] == 3
    assert "soccer_PL_results_2026-12-01.json" in run(tmp_path)[0]               # without the cut: named, as before


@pytest.mark.parametrize("argv, err", [
    (["--first-n", "0"], "not a whole number of 1 or more: '0'"),
    (["--first-n", "sixty"], "not a whole number of 1 or more: 'sixty'"),
    (["--first-n", "60", "--min-gap-pp", "4"], "--first-n is the cut of ARCHITECT 2026-12-18, addendum 731 item 3(c), "
                                                "on the definition unchanged: --min-gap-pp must be 5"),
    (["--db", "x.db", "--source", "exports"], "--db names the database to read; --source exports never opens one")])
def test_argument_errors_exit_2_before_anything_is_read(tmp_path, capsys, argv, err):
    with pytest.raises(SystemExit) as e:
        pe.main(["--exports", str(tmp_path)] + argv)
    assert e.value.code == 2 and err in capsys.readouterr().err


# ---- --db: the database named; a copy opened mode=ro with immutable=1 (731 item 3(e); 198 item 6(ii)) ----------------

def build_db(db: Path, games, wal: bool = True) -> Path:
    """A throwaway SQLite file (the schema's own tables), PL 2026/27; games: (match id, kickoff, (home, away score),
    close fair (H, D, A), [(computed_at, (ph, pd, pa))]). With wal: WAL mode, its sidecars checkpointed away, as a fresh
    .backup copy is (a plain mode=ro open would want a -shm beside it)."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from src.db.schema import (Base, Competition, Match, MatchStatus, Odds, Prediction, PredictionOutcome, Result,
                               Sport, Team)
    eng = create_engine(f"sqlite:///{db}", future=True)
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        pl = Competition(sport=Sport.SOCCER, code="PL", name="PL", area="ENG", type="LEAGUE")
        s.add(pl)
        s.flush()
        for mid, at, (hs, aw), fair, preds in games:
            h, a = Team(sport=Sport.SOCCER, name=f"Home {mid}"), Team(sport=Sport.SOCCER, name=f"Away {mid}")
            s.add_all([h, a])
            s.flush()
            s.add(Match(id=mid, sport=Sport.SOCCER, competition_id=pl.id, season="2026/27", utc_date=at,
                        status=MatchStatus.FINISHED, home_team_id=h.id, away_team_id=a.id, home_score=hs,
                        away_score=aw))
            s.flush()
            for bk in ("bk1", "bk2"):
                for sel, f in zip(("HOME", "DRAW", "AWAY"), fair):
                    s.add(Odds(match_id=mid, bookmaker=bk, market="1X2", selection=sel, price_decimal=round(1 / f, 4),
                               captured_at=at - timedelta(minutes=20)))
            res = Result.HOME if hs > aw else Result.AWAY if hs < aw else Result.DRAW
            for computed, (ph, pd, pa) in preds:
                pr = Prediction(match_id=mid, model_version="soccer_elo_poisson_v22", computed_at=computed,
                                home_win_prob=ph, draw_prob=pd, away_win_prob=pa, expected_home_score=1.4,
                                expected_away_score=1.1)
                s.add(pr)
                s.flush()
                top = max((("H", ph), ("D", pd), ("A", pa)), key=lambda kv: kv[1])[0]
                s.add(PredictionOutcome(prediction_id=pr.id, actual_result=res, actual_home_score=hs,
                                        actual_away_score=aw, top_pick_hit=top == res.value, log_loss=0.9))
        s.commit()
    eng.dispose()
    if wal:
        con = sqlite3.connect(db)
        assert con.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        con.close()
        for side in db_copy.SIDECARS:
            Path(str(db) + side).unlink(missing_ok=True)
        assert db.read_bytes()[18:20] == b"\x02\x02"                # the header says WAL
    return db


D1, D2 = datetime(2026, 11, 1, 15, 0), datetime(2026, 11, 8, 15, 0)


def db_cut_world(tmp_path) -> Path:
    """7701 (D1): a member, home 0.62 at a 0.50 close, a hit. 7702 (D2): a member after the cut with --first-n 1, its
    latest prediction away 0.55 at a 0.40 close (a hit), an earlier one not taken, and the results file holding the
    earlier pick (so the cross-check would name it). 7703 (D1): the mirror, home 0.40 at a 0.50 close. The results
    files, secondary: 7701 as the database has it, 7702 with the earlier pick, 7706 (D1) and 7705 (D2) files-only."""
    db = build_db(tmp_path / "copy.db", [
        (7701, D1, (2, 0), (0.50, 0.25, 0.25), [(D1 - timedelta(days=1), (0.62, 0.20, 0.18))]),
        (7702, D2, (0, 1), (0.35, 0.25, 0.40), [(D2 - timedelta(days=1), (0.50, 0.25, 0.25)),
                                                (D2 - timedelta(hours=6), (0.25, 0.20, 0.55))]),
        (7703, D1, (2, 0), (0.50, 0.25, 0.25), [(D1 - timedelta(days=1), (0.40, 0.30, 0.30))])])
    write_results(tmp_path, "2026-11-09", [
        result_row(7701, date=K1, p=(0.62, 0.20, 0.18), fair=(0.50, 0.25, 0.25)),
        result_row(7702, date=K2, p=(0.50, 0.25, 0.25), fair=(0.35, 0.25, 0.40), hit=False, score=(0, 1)),
        result_row(7706, date=K1, p=(0.62, 0.20, 0.18), fair=(0.50, 0.25, 0.25)),
        result_row(7705, date=K2, p=(0.62, 0.20, 0.18), fair=(0.50, 0.25, 0.25))])
    return db


def test_a_copy_is_read_mode_ro_immutable_and_nothing_is_written_beside_it(tmp_path, monkeypatch):
    db = db_cut_world(tmp_path)
    before, data = sorted(x.name for x in tmp_path.iterdir()), db.read_bytes()
    real, asked = sqlite3.connect, []

    def spy(database, *a, **k):
        asked.append(str(database))
        return real(database, *a, **k)
    monkeypatch.setattr(db_copy.sqlite3, "connect", spy)
    out = []
    res = pe.report(tmp_path, echo=out.append, db=str(db))
    text = "\n".join(out)
    assert asked and all(u == db_copy.copy_uri(db) and u.endswith("?mode=ro&immutable=1") for u in asked)
    assert (f"SOURCE: the database, read-only (--db {db.resolve()}: a copy (mode=ro&immutable=1, no fallback; addendum "
            "198 item 6(ii))): prediction_outcomes of PL matches from 2026-08-01") in text
    assert sorted(res["results"]["rows"]) == [7701, 7702, 7703] and len(res["results"]["dupes"]) == 1
    assert [m["match_id"] for m in res["members"]] == [7701, 7702] and [x["match_id"] for x in res["mirror"]] == [7703]
    assert payload(text)["db"].endswith("a copy (mode=ro&immutable=1, no fallback; addendum 198 item 6(ii))")
    assert sorted(x.name for x in tmp_path.iterdir()) == before and db.read_bytes() == data


def test_the_cut_on_a_copy_names_nothing_of_the_member_after_it(tmp_path):
    db = db_cut_world(tmp_path)
    out = []
    res = pe.report(tmp_path, echo=out.append, db=str(db), first_n=1)
    text = "\n".join(out)
    assert [m["match_id"] for m in res["members"]] == [7701] and res["cut"]["after"] == 1
    assert [x["match_id"] for x in res["mirror"]] == [7703]                         # D1: the cut's kickoff, included
    r = res["results"]
    assert sorted(r["rows"]) == [7701, 7703] and r["dupes"] == [] and r["rows_read"] == 2
    assert r["check"] == {"both": 1, "db_only": 1, "exports_only": [7706], "differ": []}
    assert "graded predictions read 2 · matches 2 · earlier predictions of a match not taken 0" in text
    assert "matches in both 1 · in the database only 1 · in the files only 1 (7706) · top pick or hit differ 0" in text
    for mid in (7702, 7705):
        assert str(mid) not in text, mid
    assert "the 1st member's kickoff 2026-11-01 15:00Z · members after it 1" in text


def test_the_cut_on_a_copy_counts_the_results_files_read_to_it_and_a_files_only_game_with_no_kickoff(tmp_path):
    db = db_cut_world(tmp_path)
    write_results(tmp_path, "2026-11-10", [result_row(7705, date=K2, p=(0.62, 0.20, 0.18), fair=(0.50, 0.25, 0.25)),
                                           result_row(7707, date=None, p=(0.62, 0.20, 0.18), fair=(0.5, 0.25, 0.25))],
                  exported_at="2026-11-10T08:30:00Z")
    out = []
    res = pe.report(tmp_path, echo=out.append, db=str(db), first_n=1)
    text = "\n".join(out)
    assert "    files read 1 · duplicate copies dropped 0" in text and payload(text)["results_files"] == 1
    assert res["cut"]["no_kickoff"] == 1 and "games with no kickoff the cut can place 1 (outside the read)" in text
    for mid in (7702, 7705, 7707):
        assert str(mid) not in text, mid
    assert "soccer_PL_results_2026-11-10.json" not in text


def test_a_copy_the_read_fails_on_is_refused_one_line_exit_2_no_value_printed(tmp_path, capsys):
    """A copy that holds every table but lacks a column the read needs (an older schema): one line, the driver's
    message alone, never the statement or its values (a later member's id among them), nothing printed."""
    db = db_cut_world(tmp_path)
    con = sqlite3.connect(db)
    con.execute("ALTER TABLE odds DROP COLUMN is_closing")
    con.commit()
    con.close()
    for side in db_copy.SIDECARS:
        Path(str(db) + side).unlink(missing_ok=True)
    data = db.read_bytes()
    assert pe.main(["--db", str(db), "--exports", str(tmp_path), "--first-n", "1"]) == 2
    cap = capsys.readouterr()
    assert cap.out.strip() == (f"REFUSED: --db {db.resolve()}: the read failed on the copy (OperationalError: no such "
                               "column: odds.is_closing); no fallback; nothing printed")
    assert "7702" not in cap.out + cap.err and "Traceback" not in cap.out + cap.err and db.read_bytes() == data


def test_the_apps_configured_database_named_by_db_keeps_its_own_open(tmp_path, monkeypatch):
    import config
    import types
    db = db_cut_world(tmp_path)
    monkeypatch.setattr(config, "settings", types.SimpleNamespace(database_url=f"sqlite:///{db}"))
    out = []
    res = pe.report(tmp_path, echo=out.append, db=str(db))
    assert f"read-only (--db {db.resolve()}: the app's configured database (mode=ro))" in "\n".join(out)
    assert sorted(res["results"]["rows"]) == [7701, 7702, 7703]


def test_a_copy_missing_a_table_the_read_needs_is_refused_after_the_open_exit_2(tmp_path, capsys):
    db = tmp_path / "bare.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE competitions (id INTEGER)")
    con.commit()
    con.close()
    before = sorted(x.name for x in tmp_path.iterdir())
    assert pe.main(["--db", str(db), "--exports", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert out.startswith(f"REFUSED: --db {db.resolve()}: cannot be read through a mode=ro&immutable=1 URI") \
        and "Traceback" not in out and len(out.strip().splitlines()) == 1
    assert sorted(x.name for x in tmp_path.iterdir()) == before


def test_a_copy_with_a_sidecar_is_refused_exit_2_nothing_read(tmp_path, capsys):
    db = build_db(tmp_path / "copy.db", [(7701, D1, (2, 0), (0.50, 0.25, 0.25), [(D1, (0.62, 0.20, 0.18))])])
    Path(str(db) + "-wal").write_bytes(b"")
    assert pe.main(["--db", str(db), "--exports", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert "-wal sidecar" in out and len(out.strip().splitlines()) == 1 and "7701" not in out


def test_a_missing_copy_is_refused_exit_2_never_created(tmp_path, capsys):
    missing = tmp_path / "absent.db"
    assert pe.main(["--db", str(missing), "--exports", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert not missing.exists() and out.startswith("REFUSED") and len(out.strip().splitlines()) == 1


def test_a_copy_under_data_is_refused_exit_2_nothing_read(tmp_path, capsys, monkeypatch):
    from src.walters import mlb_pitchers_gate as mp
    data = tmp_path / "data"
    data.mkdir()
    db = build_db(data / "copy.db", [(7701, D1, (2, 0), (0.50, 0.25, 0.25), [(D1, (0.62, 0.20, 0.18))])])
    monkeypatch.setattr(mp, "_data_dirs", lambda: [data.resolve()])        # this test's own data/, as the repo's
    before = sorted(x.name for x in data.iterdir())
    assert pe.main(["--db", str(db), "--exports", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert "resolves under the repo's data/" in out and len(out.strip().splitlines()) == 1
    assert sorted(x.name for x in data.iterdir()) == before


def test_the_cut_constants(tmp_path):
    assert (pe.MIN_GAP_PP, pe.READ_AT_N) == (5.0, 60) and pe.CUT_BY == "ARCHITECT 2026-12-18, addendum 731 item 3(c)"
    assert pe.CUT_RULING.startswith("THE CUT: THE FIRST 60 MEMBERS IN ORDER OF KICKOFF, ties by match id")
    assert [pe._ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 60, 101, 111)] == \
        ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "60th", "101st", "111th"]
