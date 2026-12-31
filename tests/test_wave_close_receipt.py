"""The second wave's close receipt, scripts/wave_close_receipt.py (ARCHITECT 2026-12-24, addendum 795 item 3(C); 731
item 4(a) Q8; #322): the closes after an instant, by cause, on a .backup copy. Made-up games on a throwaway SQLite file
(tests/test_record_vs_close.py iso_db); the receipt reads a copy of that file, never the file itself."""
from __future__ import annotations

import hashlib
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta

import pytest

from scripts import wave_close_receipt as wr
from src.db.schema import MatchStatus, Sport
from src.walters import paper
from tests.test_close_record_three_way import A
from tests.test_leagues_close_receipt import E1, TWO, _legs, _tick
from tests.test_record_vs_close import iso_db  # noqa: F401  (a fixture: a throwaway SQLite, cwd = tmp_path)

pytestmark = pytest.mark.usefixtures("iso_db")

SEASON = "2026/27"
AFTER = "2027-01-05T15:00:00Z"
T = datetime(2027, 1, 5, 15, 0)
SAT = datetime(2027, 1, 9, 15, 0)
HALF = timedelta(minutes=30)
WAVE = ("EL1", "SCO", "NED", "CZE", "AUT", "SUI")
DONE, TO_COME, LIVE = MatchStatus.FINISHED, MatchStatus.SCHEDULED, MatchStatus.LIVE
R = "Regular Season - {}".format
PAST = "scheduled but past its kickoff in the copy"


@pytest.fixture(autouse=True)
def _no_live_file(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'live.db'}")      # not the file the copy is made of


def _game(mid, code, ko, stage=R(21), status=DONE, season=SEASON, raw=None):
    from src.db.database import session_scope
    from src.db.schema import Competition, Match, Team
    with session_scope() as s:
        c = s.query(Competition).filter_by(code=code).one_or_none()
        if c is None:
            c = Competition(sport=Sport.SOCCER, code=code, name=code, area="X", type="LEAGUE")
            s.add(c)
            s.flush()
        h, a = Team(sport=c.sport, name=f"H{mid}"), Team(sport=c.sport, name=f"A{mid}")
        s.add_all([h, a])
        s.flush()
        s.add(Match(id=mid, sport=c.sport, competition_id=c.id, season=season, utc_date=ko, status=status, stage=stage,
                    home_team_id=h.id, away_team_id=a.id, home_score=2 if status == DONE else None,
                    away_score=1 if status == DONE else None, status_raw=raw or ("FT" if status == DONE else None)))


def _copy(tmp_path):
    dst = tmp_path / "copy.db"
    shutil.copyfile(tmp_path / "iso.db", dst)
    return dst


def _run(tmp_path, capsys, *args, codes="EL1"):
    rc = wr.main(["--db", str(_copy(tmp_path)), "--after", AFTER, "--codes", codes, *args])
    return rc, capsys.readouterr().out.splitlines()


def test_the_closes_after_the_instant_are_counted_by_cause_and_each_miss_is_named(tmp_path, capsys):
    """Five finished games of one round: a close; a last capture missing a leg, with a whole one before it (never
    substituted); a leg over the cap; no capture; legs of two events. Named in kickoff order, whatever the ids."""
    ko = {101: SAT, 102: SAT + 4 * HALF, 103: SAT + 3 * HALF, 104: SAT + 2 * HALF, 105: SAT + HALF}
    for mid in ko:
        _game(mid, "EL1", ko[mid])
    _legs(101, A, ko[101] - HALF)
    _legs(102, A, ko[102] - timedelta(hours=3))
    _legs(102, {"HOME": (0.45, 0.46), "AWAY": (0.27, 0.28)}, ko[102] - HALF)
    _legs(103, {**A, "DRAW": (0.24, 0.31)}, ko[103] - HALF)
    _legs(105, A, ko[105] - HALF)
    _tick(105, ko[105] - HALF, TWO)
    rc, out = _run(tmp_path, capsys)
    got = ("finished 5 · with a three-way close 1 (20.0%) · mismatched legs 1 · last capture incomplete 1 · last "
           "capture over the cap 1 · no capture 1")
    assert rc == 0
    assert out[2:] == [
        f"- EL1 · {got}", f"  - full rounds 1 · {got}", f"  - {R(21)} · FULL · stored games 5 · {got}",
        f"  - no close: match 105 · {R(21)} · kickoff Sat 2027-01-09 15:30Z · mismatched legs",
        f"  - no close: match 104 · {R(21)} · kickoff Sat 2027-01-09 16:00Z · no capture",
        f"  - no close: match 103 · {R(21)} · kickoff Sat 2027-01-09 16:30Z · last capture over the cap",
        f"  - no close: match 102 · {R(21)} · kickoff Sat 2027-01-09 17:00Z · last capture incomplete",
        f"TOTAL (EL1) · {got}"]
    assert out[0].endswith(f"season {SEASON} · regular rounds · games that kick off strictly after {AFTER} · the "
                           "close: kalshi three-way (addendum 150)")
    assert out[1] == (f"database: {tmp_path / 'copy.db'} (--db copy, mode=ro + immutable=1) · its newest stored "
                      "capture: 2027-01-09 16:30:00Z · say which machine and which backup it is")


def test_the_receipt_and_the_close_record_agree_on_the_same_games(tmp_path):
    """One rule: over the same finished games the receipt's closes and causes are the close record's own."""
    quotes = [A, None, {**A, "HOME": (0.40, 0.46)}, {"HOME": (0.45, 0.46)}, {**A, "AWAY": (0.9, 0.2)}, A]
    for i, q in enumerate(quotes):
        _game(200 + i, "SUI", SAT + timedelta(hours=i))
        if q:
            _legs(200 + i, q, SAT + timedelta(hours=i) - HALF)
    rec = paper.leagues_season(("SUI",), SEASON, T.date(), now=SAT + timedelta(days=9))["SUI"]["record"]
    with wr.lcr.read_only(_copy(tmp_path), immutable=True):
        c = wr.read(("SUI",), T, SEASON)[1]["SUI"]["all"]
    assert (c["finished"], c["close"]) == (rec["finished"], rec["n"]) == (6, 2)
    assert {k: c[k] for k in wr.CAUSES} == {k: rec[k] for k in wr.CAUSES} and sum(c[k] for k in wr.CAUSES) == 4
    assert set(wr.CAUSES) == {paper.MISMATCHED, *(k for k, _ in paper.UNPRICED)}


@pytest.mark.parametrize("late", [timedelta(0), HALF], ids=["at kickoff", "in play"])
def test_a_capture_at_or_after_the_kickoff_is_no_close(tmp_path, capsys, late):
    _game(251, "EL1", SAT)
    _legs(251, A, SAT + late)
    assert _run(tmp_path, capsys)[1][2] == "- EL1 · finished 1 · with a three-way close 0 (0.0%) · no capture 1"


def test_only_finished_regular_games_strictly_after_the_instant_are_counted_and_every_line_adds_up(tmp_path, capsys):
    _game(301, "EL1", T)                                                       # at the instant: not after it
    _game(302, "EL1", T + timedelta(seconds=1))                                # after it, by a second
    _game(303, "EL1", SAT, season="2025/26")                                   # another season
    _game(304, "EL1", SAT, status=TO_COME)                                     # kicked off; the copy has no result
    _game(305, "EL1", SAT + timedelta(days=60), status=TO_COME)
    _game(306, "EL1", SAT, status=LIVE)
    _game(307, "EL1", SAT, status=MatchStatus.POSTPONED)
    _game(308, "EL1", SAT, status=MatchStatus.CANCELLED)
    _game(309, "EL1", T - HALF, status=MatchStatus.STALE_ORPHAN)               # no game, and before the instant
    _game(310, "EL1", SAT, raw="awd ")                                         # AWD, however it is written
    _legs(302, A, T - HALF)
    _legs(303, A, SAT)                                                         # the copy's newest capture
    rc, out = _run(tmp_path, capsys)
    one = "finished 1 · with a three-way close 1 (100.0%)"
    apart = f"live 1, postponed 1, scheduled 1, {PAST} 1"
    assert rc == 0
    assert out[2:] == [
        f"- EL1 · {one} · not counted: AWD/WO 1, cancelled 1, {apart}", "  - full rounds 0",
        f"  - {R(21)} · stored games 9 · {one} · not counted: AWD/WO 1, cancelled 1, finished before the instant 1, "
        f"live 1, postponed 1, scheduled 1, {PAST} 1, stale_orphan 1",
        f"TOTAL (EL1) · {one}"]


def test_the_season_asked_for_is_the_season_read(tmp_path, capsys):
    _game(351, "EL1", SAT)
    _game(352, "EL1", SAT, season="2025/26")
    _game(353, "EL1", SAT, season="2025/26")
    rc, out = _run(tmp_path, capsys, "--season", "2025/26")
    assert rc == 0 and " season 2025/26 " in out[0] and out[2].startswith("- EL1 · finished 2 ")


@pytest.mark.parametrize("code,label,placed", [
    ("SCO", "1st Phase - 21", "regular"), ("SCO", "2nd Phase - 34", "playoff"),
    ("SCO", "Championship Group - 34", "playoff"), ("SCO", "Relegation Group - 34", "playoff"),
    ("EL1", "1st Phase - 21", None), ("SCO", "Matchday 21", None), ("SCO", None, None)])
def test_the_rounds_are_placed_by_the_one_function_and_an_unplaced_label_is_named(tmp_path, capsys, code, label,
                                                                                  placed):
    """soccer_expansion.placement, then addendum 456's table by the league's own code (Scotland's phases are no other
    league's). A label neither places is left out, named with its games, and the exit is 2; the others still print."""
    _game(401, code, SAT, stage=label)
    _legs(401, A, SAT - HALF)
    _game(402, "NED", SAT)
    rc, out = _run(tmp_path, capsys, codes=f"{code},NED")
    one = "finished 1 · with a three-way close 1 (100.0%)" if placed == "regular" else (
        "finished 0 · with a three-way close 0")
    assert out[2] == f"- {code} · {one}" + (" · not counted: in a play-off round 1" if placed == "playoff" else "")
    assert "- NED · finished 1 · with a three-way close 0 (0.0%) · no capture 1" in out
    named = f"  - A LABEL NOBODY HAS PLACED, its games left out, never guessed: {label!r} 1"
    whole = f"NOT READ WHOLE: {code} (no stored game, or a label nobody has placed)"
    assert (rc, named in out, out[-1] == whole) == ((0, False, False) if placed else (2, True, True))


def test_a_cancelled_row_and_a_game_before_the_instant_need_no_placed_label(tmp_path, capsys):
    _game(451, "EL1", SAT)
    _game(452, "EL1", SAT, stage="Matchday 3", status=MatchStatus.CANCELLED)
    _game(455, "EL1", SAT, stage=None, status=MatchStatus.STALE_ORPHAN)
    _game(453, "EL1", T - HALF, stage="Matchday 3")
    _game(454, "EL1", SAT, stage="Promotion Play-offs - Final", raw="AWD")
    rc, out = _run(tmp_path, capsys)
    assert rc == 0 and out[2].endswith(" · not counted: cancelled 1, in a play-off round 1, stale_orphan 1")


@pytest.mark.parametrize("beside,full", [
    ((SAT, DONE, None), True), ((SAT, DONE, "WO"), True), ((SAT, MatchStatus.CANCELLED, "CANC"), True),
    ((SAT, MatchStatus.STALE_ORPHAN, None), True), ((T - HALF, MatchStatus.CANCELLED, None), True),
    ((T - HALF, DONE, "AWD"), True), ((T, DONE, None), False), ((T - HALF, DONE, None), False),
    ((SAT, MatchStatus.CANCELLED, "ABD"), False), ((T - HALF, MatchStatus.CANCELLED, "ABD"), False),
    ((SAT, MatchStatus.POSTPONED, None), False), ((T - HALF, MatchStatus.POSTPONED, None), False),
    ((SAT, LIVE, None), False), ((SAT, TO_COME, None), False), ((SAT + timedelta(days=9), TO_COME, None), False)])
def test_a_round_is_full_when_nothing_of_it_was_finished_before_the_instant_or_is_to_be_played(tmp_path, capsys, beside,
                                                                                               full):
    ko, status, raw = beside
    _game(501, "AUT", SAT)
    _game(502, "AUT", ko, status=status, raw=raw)
    _legs(501, A, SAT)                       # the copy's newest capture, so a game still SCHEDULED at SAT is past
    rc, out = _run(tmp_path, capsys, codes="AUT")
    assert rc == 0 and out[3].startswith(f"  - full rounds {int(full)}") and (" · FULL · " in out[4]) == full
    assert " · stored games 2 · " in out[4]


def test_a_game_the_copy_does_not_hold_as_finished_is_named_by_its_status_whatever_its_date(tmp_path, capsys):
    """A postponed game that keeps its old date is never shown as one finished before the instant: its round waits."""
    _game(531, "NED", SAT)
    _game(532, "NED", T - HALF, status=MatchStatus.POSTPONED)
    _game(533, "NED", T - HALF, status=MatchStatus.CANCELLED, raw="ABD")
    _game(534, "NED", SAT, status=MatchStatus.CANCELLED, raw="ABD")
    out = _run(tmp_path, capsys, codes="NED")[1]
    one = "finished 1 · with a three-way close 0 (0.0%) · no capture 1"
    assert out[2] == f"- NED · {one} · not counted: abandoned 1"
    assert out[4] == f"  - {R(21)} · stored games 4 · {one} · not counted: abandoned 2, postponed 1"


def test_the_full_rounds_have_their_own_line_and_the_rounds_stand_in_order(tmp_path, capsys):
    """Q8's figure: rounds 21 and 22 are full, with one close in four; a late game of round 9 and the first of round
    23, each with a close, count on the league's line alone."""
    for i, (n, ko, status) in enumerate([(21, SAT, DONE), (21, SAT, DONE), (22, SAT, DONE), (22, SAT, DONE),
                                         (9, SAT, DONE), (9, T - timedelta(days=90), DONE), (23, SAT, DONE),
                                         (23, SAT + timedelta(days=7), TO_COME), (24, SAT, TO_COME)]):
        _game(550 + i, "AUT", ko, stage=R(n), status=status)
    for mid in (550, 554, 556):
        _legs(mid, A, SAT - HALF)
    rc, out = _run(tmp_path, capsys, codes="AUT")
    assert rc == 0
    assert out[2:8] == [
        "- AUT · finished 6 · with a three-way close 3 (50.0%) · no capture 3 · not counted: scheduled 2",
        "  - full rounds 2 · finished 4 · with a three-way close 1 (25.0%) · no capture 3",
        f"  - {R(9)} · stored games 2 · finished 1 · with a three-way close 1 (100.0%) · not counted: finished "
        "before the instant 1",
        f"  - {R(21)} · FULL · stored games 2 · finished 2 · with a three-way close 1 (50.0%) · no capture 1",
        f"  - {R(22)} · FULL · stored games 2 · finished 2 · with a three-way close 0 (0.0%) · no capture 2",
        f"  - {R(23)} · stored games 2 · finished 1 · with a three-way close 1 (100.0%) · not counted: scheduled 1"]
    assert all(ln.startswith("  - no close: ") for ln in out[8:-1]) and len(out[8:-1]) == 3     # no line for round 24


def test_a_close_more_than_6_hours_old_counts_and_is_named(tmp_path, capsys):
    """Addendum 164 item 2(c): "a close more than 6 hours old is counted but named"; at exactly 6 hours it is not."""
    for mid, age in ((601, 6.02), (602, 6), (603, 9)):
        _game(mid, "CZE", SAT)
        _legs(mid, A, SAT - timedelta(hours=age))
    rc, out = _run(tmp_path, capsys, codes="CZE")
    assert rc == 0 and out[2] == "- CZE · finished 3 · with a three-way close 3 (100.0%)"
    line = "  - a close more than 6 h old at kickoff, counted: match {} · {} · kickoff Sat 2027-01-09 15:00Z · {} h"
    named = [line.format(601, R(21), "6.02"), line.format(603, R(21), "9.00")]
    assert [ln for ln in out if "old at kickoff" in ln] == named


def test_the_six_are_the_default_the_total_sums_them_and_a_league_with_no_game_is_not_read_whole(tmp_path, capsys):
    for i, code in enumerate(WAVE):
        if code != "AUT":
            _game(700 + i, code, SAT)
            if i % 2:
                _legs(700 + i, A, SAT - HALF)
    _game(710, "AUT", SAT, season="2025/26")
    rc = wr.main(["--db", str(_copy(tmp_path)), "--after", AFTER])
    out = capsys.readouterr().out.splitlines()
    assert rc == 2 and tuple(ln[2:5] for ln in out if ln.startswith("- ")) == WAVE
    assert "- AUT · NO STORED GAME of 2026/27; seasons stored: 2025/26" in out
    assert out[-2:] == [f"TOTAL ({', '.join(WAVE)}) · finished 5 · with a three-way close 3 (60.0%) · no capture 2",
                        "NOT READ WHOLE: AUT (no stored game, or a label nobody has placed)"]


def test_no_score_price_or_team_is_printed_and_the_result_changes_nothing(tmp_path, capsys):
    from src.db.database import session_scope
    from src.db.schema import Match
    _game(801, "NED", SAT)
    _legs(801, A, SAT - HALF)
    _tick(801, SAT - HALF, E1)
    _, was = _run(tmp_path, capsys, codes="NED")
    for scores in ((97, 98), (None, None)):                                    # a row with no result counts as well
        with session_scope() as s:
            m = s.get(Match, 801)
            m.home_score, m.away_score = scores
        assert _run(tmp_path, capsys, codes="NED")[1] == was
    text = "\n".join(was[2:])
    for word in ("0.4", "0.27", "KX", "log-loss", "favourite", "overround", "H801", "A801"):
        assert word not in text, word


@pytest.mark.parametrize("args,words", [
    (["--after", "2027-01-05"], "is not a UTC instant"),
    (["--after", "2027-01-05T15:00:00"], "is not a UTC instant"),
    (["--after", AFTER, "--codes", "EL1,PL"], "reads the wave's leagues alone"),
    (["--after", AFTER, "--codes", "SA"], "reads the wave's leagues alone"),
    (["--after", AFTER, "--codes", " , "], "reads the wave's leagues alone")])
def test_a_bad_option_refuses_before_the_copy_is_looked_at(tmp_path, capsys, monkeypatch, args, words):
    monkeypatch.setattr(wr.lcr, "copy_file", lambda *_: pytest.fail("the copy was looked at"))
    assert wr.main(["--db", str(tmp_path / "copy.db"), *args]) == 2
    out = capsys.readouterr().out
    assert out.startswith("REFUSED: ") and words in out and out.rstrip().endswith("nothing read")


def test_the_copy_fence_refuses_and_creates_nothing(tmp_path, capsys, monkeypatch):
    """Missing; empty; no database; a sidecar beside it; the DATABASE_URL file. And --db is required: no live route."""
    copy, empty, junk = _copy(tmp_path), tmp_path / "empty.db", tmp_path / "junk.db"
    empty.write_bytes(b"")
    junk.write_text("not a database " * 99)
    beside = tmp_path / "beside.db"
    shutil.copyfile(copy, beside)
    (tmp_path / "beside.db-wal").write_bytes(b"")
    names = {p.name for p in tmp_path.iterdir()}
    for f in (tmp_path / "absent.db", empty, junk, beside):
        assert wr.main(["--db", str(f), "--after", AFTER]) == 2, f.name
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{copy}")
    assert wr.main(["--db", str(copy), "--after", AFTER]) == 2
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 5 and all(ln.startswith("REFUSED: ") and ln.count("nothing read") == 1 for ln in out)
    assert {p.name for p in tmp_path.iterdir()} == names
    with pytest.raises(SystemExit):
        wr.main(["--after", AFTER])


def test_the_copy_is_opened_immutable_and_read_only_and_is_left_byte_for_byte(tmp_path, capsys, monkeypatch):
    """A .backup copy of the app's database is a WAL-mode file with no sidecars (addendum 198 item 6(ii)): immutable=1
    reads it and creates none, where mode=ro alone would."""
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError

    from src.db import database
    _game(901, "EL1", SAT)
    _legs(901, A, SAT - HALF)
    copy = _copy(tmp_path)
    con = sqlite3.connect(copy)
    assert con.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    con.close()
    sha, names = hashlib.sha256(copy.read_bytes()).hexdigest(), {p.name for p in tmp_path.iterdir()}
    before, seen, real = (database.SessionLocal, database._engine), [], paper._kalshi_snaps

    def spy(s, ids):
        with pytest.raises(OperationalError, match="readonly"):
            s.execute(text("CREATE TABLE t_probe (x INTEGER)"))
        seen.append((list(ids), {p.name for p in tmp_path.iterdir()}))
        return real(s, ids)
    monkeypatch.setattr(paper, "_kalshi_snaps", spy)
    assert wr.main(["--db", str(copy), "--after", AFTER, "--codes", "EL1"]) == 0
    assert "- EL1 · finished 1 · with a three-way close 1 (100.0%)" in capsys.readouterr().out
    assert seen == [([901], names)] and hashlib.sha256(copy.read_bytes()).hexdigest() == sha
    assert {p.name for p in tmp_path.iterdir()} == names                       # no sidecar, no live.db, no data/
    assert (database.SessionLocal, database._engine) == before


def test_it_runs_as_a_script_from_another_folder(tmp_path):
    """The command as the PR body names it; the DATABASE_URL file does not exist and is never created."""
    _game(911, "EL1", SAT)
    got = subprocess.run([sys.executable, wr.__file__, "--db", str(_copy(tmp_path)), "--after", AFTER,
                          "--codes", "el1"], capture_output=True, text=True, cwd=tmp_path, timeout=120)
    assert (got.returncode, got.stderr) == (0, "")
    assert got.stdout.splitlines()[-1] == "TOTAL (EL1) · finished 1 · with a three-way close 0 (0.0%) · no capture 1"
    assert " · its newest stored capture: none · " in got.stdout
    assert not (tmp_path / "live.db").exists() and not (tmp_path / "data").exists()
