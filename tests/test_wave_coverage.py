"""THE SECOND WAVE ON THE COVERAGE MAP (ARCHITECT 2026-12-18, addendum 731 item 4; #322).

731 item 4(b), verbatim: "THE COVERAGE MAP. With the export's entry the six read MARKET-ONLY. The five held out, POR,
TUR, GRE, EL2 and BEL, go on reading unknown, which is true of them." 731 item 4(a), verbatim in part: "Q7: none, as CL
has none; a prediction row on a wave league is a finding for me the same day, and the map prints it."

The six read MARKET-ONLY from export._MARKET_ONLY_REASON, imported live (market_only_sets), with the SLATE PAPER header
and one PAPER line per game, as every MARKET-ONLY competition. A prediction row stored for a wave game prints on the
competition's line (the rows clause, and the --json file's `rows` and `rows_text`) and raises a capitals line of its own
(ARCHITECT 2026-12-24, addendum 795 item 3(B), verbatim: "YES, A CAPITALS LINE, FOR THE SIX ALONE, keyed on
chains.WAVE_CODES as you propose. A stored prediction row on a wave league is a finding for me the same day (731 item
4(a) Q7), and a finding that sits inside a league's own line is one nobody reads. No generic MARKET-ONLY line: the cups'
and the five's stored rows are not read for this.").

Against test_coverage_map's scratch schedule (its `env` fixture: a throwaway DB under tmp_path, a scratch roadmap whose
lanes name no wave code and, of the held-out codes, EL2, TUR and GRE only (its el2, ghost and split lanes), and the
fixed clock), in test_nba_kalshi_wiring's form; the real roadmap and registry are read in test_coverage_map.py's RULED
pin. Every game and quote here is SYNTHETIC; no network."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy" / "hosting"))

import chains  # noqa: E402
import coverage_map as cm  # noqa: E402

from src.walters import export  # noqa: E402
from tests import test_coverage_map as tcm  # noqa: E402
from tests.test_coverage_map import env  # noqa: E402,F401  (a fixture: the scratch coverage DB, roadmap, registry)

WAVE = ("EL1", "SCO", "NED", "CZE", "AUT", "SUI")             # addendum 678 item 1's six; 731 item 4(a) Q1
HELD_OUT = ("POR", "TUR", "GRE", "EL2", "BEL")                # addendum 678 item 1(a)-(b); 731 item 4(b)
# one game's three Kalshi legs, two-sided within the cap (synthetic; CL's PAPER test form)
LEGS = [(801, "1X2", "HOME", "2026-10-17 11:58", 0.44, 0.45), (801, "1X2", "DRAW", "2026-10-17 11:58", 0.27, 0.28),
        (801, "1X2", "AWAY", "2026-10-17 11:58", 0.27, 0.28)]
FINDING = "NONE IS EXPECTED ON A WAVE LEAGUE: A FINDING FOR THE ARCHITECT THE SAME DAY"
MIDS = ("Kalshi mids HOME 0.445 / DRAW 0.275 / AWAY 0.275 (raw per leg, not normalized, display only; sum 0.995; "
        "captured 2026-10-17 07:58 ET)")


@pytest.fixture
def ids(monkeypatch):
    """A scratch competition id for each wave and held-out code (tcm.COMPS holds only some of them)."""
    for i, code in enumerate((*WAVE, *HELD_OUT)):
        monkeypatch.setitem(tcm.COMPS, code, 80 + i)


def test_the_six_are_the_chains_tuple_and_read_market_only_from_the_export_entry_alone():
    """The six coverage derives are chains.WAVE_CODES, each MARKET-ONLY through export._MARKET_ONLY_REASON and no other
    set (never EXPANSION_CODES, KALSHI_CAPTURE_ONLY, SHADOW_VENUE_COMPS or the cups'); the five held out are in none."""
    assert chains.WAVE_CODES == WAVE
    sets = cm.market_only_sets()
    for code in WAVE:
        assert code in export._MARKET_ONLY_REASON
        assert [where for where, codes in sets if code in codes] == ["export._MARKET_ONLY_REASON"], code
    for code in HELD_OUT:
        assert [where for where, codes in sets if code in codes] == [], code


@pytest.mark.parametrize("code", WAVE)
def test_a_wave_league_prints_market_only_with_its_paper_header_and_one_paper_line_a_game(env, ids, code):
    """731 item 4(b): the six read MARKET-ONLY, the export's entry named on the line, no lane named; the PAPER header
    and one PAPER line per game follow it (addendum 146 item 5(a)); no row is expected and no gap is claimed."""
    tcm.make_db(env, [(801, code, "2026-10-17 19:00", "SCHEDULED"), (802, code, "2026-10-17 21:00", "SCHEDULED")],
                kalshi=LEGS)
    rc, out = tcm.run("--date", tcm.DAY)
    assert rc == 0, out
    line = tcm.line_of(out, code)
    assert line == (f"{code} · 2 games · MARKET-ONLY (export._MARKET_ONLY_REASON; no roadmap lane names {code}) · "
                    f"rows: none (none expected: MARKET-ONLY) · closing: none (no closing family covers {code})")
    assert tcm.paper_of(out, code) == [
        f"{code} {tcm.PAPER_HEAD} · 2 games · Kalshi mid 1 of 2 · shadow 0 of 2",
        f"{code} SLATE · PAPER · 801 Away @ Home 15:00 ET · {MIDS} · {tcm.NO_SHADOW}",
        f"{code} SLATE · PAPER · 802 Away @ Home 17:00 ET · Kalshi: no quote stored · {tcm.NO_SHADOW}"]
    assert out.index(tcm.paper_of(out, code)[0]) == out.index(line) + 1
    assert out[-1] == "GAPS: none"                                             # PAPER never claims a gap


@pytest.mark.parametrize("code", WAVE)
def test_q7_a_prediction_row_on_a_wave_game_prints_on_its_line_and_raises_a_capitals_line(env, ids, code):
    """731 item 4(a) Q7: no refusal ("none, as CL has none"); a prediction row on a wave league "is a finding for me
    the same day, and the map prints it". The row prints on the competition's line in the rows clause, with the games
    left without one; the status stays MARKET-ONLY, the PAPER lines still follow, and the GAPS name it in capitals with
    the games that hold a row (795 item 3(B))."""
    tcm.make_db(env, [(801, code, "2026-10-17 19:00", "SCHEDULED"), (802, code, "2026-10-17 21:00", "SCHEDULED")],
                [(801, "soccer_elo_poisson_v22", "2026-10-17 10:00")])
    rc, out = tcm.run("--date", tcm.DAY)
    assert rc == 0, out
    assert tcm.line_of(out, code) == (
        f"{code} · 2 games · MARKET-ONLY (export._MARKET_ONLY_REASON; no roadmap lane names {code}) · rows: "
        f"soccer_elo_poisson_v22 1 (latest 2026-10-17 06:00 ET) · without rows: 802 · closing: none (no closing family "
        f"covers {code})")
    assert len(tcm.paper_of(out, code)) == 3                                   # the header and the two games
    assert tcm.gaps(out) == [f"{code}: 2 GAMES, 1 PREDICTION ROW, FOR 801 — {FINDING}"]


def test_q7_the_capitals_line_counts_every_row_and_names_each_game_once(env, ids):
    """Two models' rows on one game are two rows and one game; a void game's row is not counted, as nowhere on the map."""
    tcm.make_db(env, [(801, "EL1", "2026-10-17 19:00", "SCHEDULED"), (802, "EL1", "2026-10-17 21:00", "SCHEDULED"),
                      (803, "EL1", "2026-10-17 21:30", "POSTPONED"), (804, "SUI", "2026-10-17 21:30", "SCHEDULED")],
                [(801, "soccer_elo_poisson_v18", "2026-10-17 09:00"), (801, "soccer_elo_poisson_v22", "2026-10-17 10:00"),
                 (802, "soccer_elo_poisson_v22", "2026-10-17 10:00"), (803, "soccer_elo_poisson_v22", "2026-10-17 10:00")])
    rc, out = tcm.run("--date", tcm.DAY)
    assert rc == 0, out
    assert tcm.gaps(out) == [f"EL1: 2 GAMES, 3 PREDICTION ROWS, FOR 801, 802 — {FINDING}"]     # SUI holds none: no line


def test_q7_the_capitals_line_is_the_sixs_alone(env, ids):
    """795 item 3(B): "FOR THE SIX ALONE [...] No generic MARKET-ONLY line: the cups' and the five's stored rows are not
    read for this." A stored row on a cup, on a league of the five and on a held-out league raises no such line, beside
    one on a wave league that does; nor does the Premier League's own row."""
    games = [(801, "NED", "2026-10-17 19:00", "SCHEDULED"), (805, "CL", "2026-10-17 19:00", "SCHEDULED"),
             (806, "SA", "2026-10-17 19:00", "SCHEDULED"), (807, "PL", "2026-10-17 19:00", "SCHEDULED"),
             (811, "POR", "2026-10-17 19:00", "SCHEDULED")]
    tcm.make_db(env, games, [(g[0], "soccer_elo_poisson_v22", "2026-10-17 10:00") for g in games])
    rc, out = tcm.run("--date", tcm.DAY)
    assert rc == 0, out
    assert [x for x in tcm.gaps(out) if FINDING in x] == [f"NED: 1 GAME, 1 PREDICTION ROW, FOR 801 — {FINDING}"]
    for code in ("CL", "SA"):
        assert "MARKET-ONLY" in tcm.line_of(out, code) and "soccer_elo_poisson_v22 1" in tcm.line_of(out, code)
        assert not any(x.startswith(f"{code}:") for x in tcm.gaps(out)), code


def test_q7_the_json_file_carries_the_wave_row_and_its_capitals_line(env, ids, tmp_path):
    """The --json file (the Cockpit's Today tile): the wave competition's `rows`, `rows_text` and `line` carry the row,
    and `gaps` the capitals line as printed."""
    tcm.make_db(env, [(801, "EL1", "2026-10-17 19:00", "SCHEDULED")],
                [(801, "soccer_elo_poisson_v22", "2026-10-17 10:00")])
    out = tmp_path / "coverage.json"
    rc, printed = tcm.run("--date", tcm.DAY, "--json", "--out", str(out))
    assert rc == 0, printed
    doc = json.loads(out.read_text(encoding="utf-8"))
    el1 = next(x for x in doc["competitions"] if x["code"] == "EL1")
    assert (el1["status"], el1["status_label"]) == ("MARKET-ONLY", "MARKET-ONLY")
    assert [(m["model_version"], m["rows"], m["computed"]) for m in el1["rows"]] == [
        ("soccer_elo_poisson_v22", 1, {"801": "2026-10-17T10:00:00Z"})]
    assert el1["rows_text"] == "rows: soccer_elo_poisson_v22 1 (latest 2026-10-17 06:00 ET)"
    assert (el1["without_rows"], el1["without_rows_text"]) == ([], "without rows: none")
    assert el1["line"] == tcm.line_of(printed, "EL1")
    assert len(el1["paper_lines"]) == 1
    assert doc["gaps"] == [f"EL1: 1 GAME, 1 PREDICTION ROW, FOR 801 — {FINDING}"]
    assert tcm.gaps(printed)[0] == doc["gaps"][0]                              # the console's, before the file's own line


def test_the_held_out_read_unknown_beside_the_wave(env, ids):
    """731 item 4(b): POR and BEL (no lane of the scratch roadmap names them, as none of the real one does) go on
    reading UNKNOWN beside a wave league's MARKET-ONLY; the gaps line names them alone. (The scratch roadmap's EL2 lane
    and the TUR and GRE registry-check lanes are test_coverage_map's; the real files' pin is its RULED.)"""
    tcm.make_db(env, [(801, "NED", "2026-10-17 19:00", "SCHEDULED"), (811, "POR", "2026-10-17 19:00", "SCHEDULED"),
                      (812, "BEL", "2026-10-17 19:00", "SCHEDULED")])
    rc, out = tcm.run("--date", tcm.DAY)
    assert rc == 0, out
    assert " · MARKET-ONLY (export._MARKET_ONLY_REASON; no roadmap lane names NED) · " in tcm.line_of(out, "NED")
    for code, mid in (("POR", 811), ("BEL", 812)):
        assert tcm.line_of(out, code) == (
            f"{code} · 1 game · UNKNOWN (no closing family covers {code}; no roadmap lane names {code}; in none of the "
            f"code's market-only sets) · rows: none · without rows: {mid} · closing: none (no closing family covers "
            f"{code})")
    assert [x.split(" · ")[0] for x in out[1:] if " · " in x and " SLATE · " not in x] == ["NED", "BEL", "POR"]
    assert tcm.gaps(out) == ["MODEL STATUS UNKNOWN: BEL, POR — no gap is judged for them (each line gives the reason)"]
