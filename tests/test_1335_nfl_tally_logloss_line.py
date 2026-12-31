"""#1335 (ARCHITECT 2026-12-22, addendum 752 item 7(a)): the tally's NFL "Mean log-loss" line "gains its n and the words
"every graded game; a tie scored as a home loss, the gate's convention; the vs-close line leaves ties out". The number
does not change, no other figure changes, a test pins the text".

The REAL grade_nfl runs on a throwaway database holding a tie (synthetic teams and figures only)."""
import math
from datetime import datetime

import pytest

import tests.test_1268_nfl_tally_real_grade as T
from tests.test_record_vs_close import iso_db  # noqa: F401  (a fixture: a throwaway SQLite, cwd = tmp_path)

pytestmark = pytest.mark.usefixtures("iso_db")

WORDS = "every graded game; a tie scored as a home loss, the gate's convention; the vs-close line leaves ties out"
TIE = (datetime(2026, 11, 22, 18, 0), (20, 20), 0.70, 0.60, 0.62)       # kickoff, score, model p, anchor p, close p


def test_the_line_says_its_n_and_its_convention_with_a_tie_in_it(tmp_path, monkeypatch):
    monkeypatch.setitem(T.GAMES, "tie", TIE)
    T._seed(tmp_path / "exports", keys=("shadow", "top", "tie", "moved", "pre"))
    nfl, r, _, _ = T._run_section(tmp_path, monkeypatch)
    # the two decided games were home wins; the tie is a home loss; the re-dated and the pre-live game are in neither
    by_hand = -(math.log(0.489) + math.log(0.66) + math.log(1 - 0.70)) / 3
    assert (r["games"], r["decided"], r["pushes"], r["logloss"]) == (3, 2, 1, round(by_hand, 4))
    assert r["vs_close"]["games"] == 2                                   # the line's last words: ties left out there
    assert f"- Mean log-loss: {by_hand:.4f} (n=3: {WORDS})" in nfl.splitlines()
    assert nfl.count("- Mean log-loss: ") == 1


def test_no_live_game_prints_no_line(tmp_path, monkeypatch):
    T._seed(tmp_path / "exports", keys=("pre",))
    nfl, r, _, _ = T._run_section(tmp_path, monkeypatch)
    assert (r["ok"], r["games"], r["logloss"]) == (True, 0, None)
    assert "Mean log-loss" not in nfl and "### NFL pre-live" in nfl
