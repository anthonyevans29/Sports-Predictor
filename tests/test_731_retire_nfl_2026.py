"""ARCHITECT 2026-12-18 09:09 ET, addendum 731 item 1(c), verbatim: "Q5. 2026 IS SPENT AS A TEST SEASON, for every
candidate. It stays what v1's forward window reads once on 2027-02-09 (215 item 1), and it is data when the season is
complete." Item 1(l), verbatim: "DEV 2: one small gate-class PR: NFL 2026 keyed into RETIRED_TEST_SETS as 465 item 4(b)
did for 2025, with a test that a declaration naming it refuses, and with v1's forward window and its one read
untouched. A reviewable head by Fri 2027-01-08 12:00 ET."

ARCHITECT 2026-12-18 11:09 ET, addendum 732 item 4, verbatim: "Q1: YOUR STRING, EXACTLY AS YOU WROTE IT, is the key, and
nfl-elo-v1 is its last candidate. No entry stores a string for 2026, so no stored string exists to key; v1's forward
window and its one read of 2027-02-09 are untouched. A 2026 NFL test set in other words still cannot be declared: a
declaration is my ruling (358 item 6(2)). Q2: YES, in this PR, for 2025 and for 2026: NFL_INSTEAD takes 731 item 1(a)'s
season, "the NFL 2027 season as it accrues: regular season and postseason, preseason out, every game that kicks off
after the declaration's stamp (addendum 731 item 1(a))"."

The key is the ruled string exactly (no fuzzy key). declare() and record_run() refuse any later candidate naming it,
naming addendum 731 item 1(c) and the 2027 season to declare instead; nfl-elo-v1 is its last candidate, and its
committed entry (the 2025 test set, the forward window of 215 item 1) is only read. Every registry write goes to
tmp_path; the committed ledger is only read."""
import json
import re
from pathlib import Path

import pytest

from src.walters import registry as reg

ROOT = Path(__file__).resolve().parent.parent
KEY = "NFL 2026 regular season + postseason (spent as a test season for every candidate, addendum 731 item 1(c))"
INSTEAD = ("the NFL 2027 season as it accrues: regular season and postseason, preseason out, every game that kicks off "
           "after the declaration's stamp (addendum 731 item 1(a))")
RULING = "ARCHITECT 2026-12-18, addendum 731 item 1(c)"
V1_2025 = "NFL 2025 regular season + postseason (nfl-backtest's scored window; warm-up 2024, preseason excluded)"
V2_2025 = ("NFL 2025 regular season + postseason (285 games on the corrected stream, #775; warm-up 2024 complete, 285; "
           "preseason excluded)")


def _decl(eid, test_set):
    return {"id": eid, "sport": "nfl", "lane": "#780", "candidate": "c", "declaration": "d", "training_cutoff": "t",
            "test_set": test_set, "gate": "g", "confirmation_window": "w",
            "confirmation_plan": {"n_games": 60, "metric": "log_loss", "bar": 0.6931, "must_beat_reference": True,
                                  "reference": "baseline"}}


def test_nfl_2026_is_keyed_on_the_ruled_string_with_v1_its_last_candidate():
    assert reg.RETIRED_TEST_SETS[KEY] == ("nfl-elo-v1", INSTEAD) and reg.RETIRED_BY[KEY] == RULING
    assert reg.NFL_INSTEAD == INSTEAD                              # 732 item 4 Q2, the words exactly
    assert reg._retired_refusal(KEY, "nfl-elo-v1") is None          # its last candidate is not refused


def test_no_entry_stores_a_2026_nfl_test_set_and_v1s_entry_is_untouched():
    """732 item 4 Q1: "No entry stores a string for 2026"; v1's forward window and its one read are untouched."""
    entries = reg.load()                                           # the committed ledger, read only
    assert not [e["id"] for e in entries if e.get("test_set") == KEY]
    assert not [e["id"] for e in entries if e.get("sport") == "nfl" and "2026" in (e.get("test_set") or "")[:9]]
    v1 = reg.get("nfl-elo-v1")
    assert v1["test_set"] == V1_2025                               # its status moves only with its one read
    assert v1["confirmation_window"].startswith("ARCHITECT 2026-11-02 10:35 ET, addendum 215 item 1 ")
    assert "through the Super Bowl (2027-02-08)" in v1["confirmation_window"]


def test_a_declaration_naming_it_refuses_and_nothing_is_written(tmp_path):
    path = tmp_path / "x.json"
    with pytest.raises(reg.RegistryError, match="RETIRED as a test set") as ex:
        reg.declare(_decl("nfl-elo-v3", KEY), path=str(path))
    msg = str(ex.value)
    assert RULING in msg and f"declare {INSTEAD} instead" in msg and "nfl-elo-v1 was its last candidate" in msg
    assert not path.exists()


def test_an_entry_on_it_already_in_a_ledger_is_refused_its_run(tmp_path):
    path, ids = tmp_path / "x.json", tmp_path / "ids"
    entry = {**_decl("nfl-elo-v3", KEY), "declared_at": "2026-12-19T00:00:00Z", "status": "declared", "run": None,
             "verdict": None}
    reg.save([entry], str(path))
    before = path.read_bytes()
    with pytest.raises(reg.RegistryError, match="RETIRED") as ex:
        reg.record_run("nfl-elo-v3", [1, 2, 3], {"log_loss": 0.6}, path=str(path), ids_dir=str(ids))
    assert RULING in str(ex.value)
    assert path.read_bytes() == before and not ids.exists()


@pytest.mark.parametrize("test_set, last", [(V1_2025, "nfl-elo-v1"), (V2_2025, "nfl-elo-v2"), (KEY, "nfl-elo-v1")])
def test_every_nfl_refusal_sends_a_candidate_to_2027_and_none_to_a_retired_season(tmp_path, test_set, last):
    """358 item 6(1): a refusal never sends a candidate to a retired season; 2025 and 2026 are both retired now."""
    with pytest.raises(reg.RegistryError) as ex:
        reg.declare(_decl("nfl-elo-v3", test_set), path=str(tmp_path / "x.json"))
    sent = str(ex.value).split("): declare ", 1)[1]
    assert sent == f"{INSTEAD} instead" and re.findall(r"\b20\d\d\b", sent) == ["2027"]
    assert reg.RETIRED_TEST_SETS[test_set] == (last, INSTEAD)


def test_the_season_to_declare_instead_is_not_retired_and_is_declarable(tmp_path):
    assert not any(k.startswith("NFL 2027") for k in reg.RETIRED_TEST_SETS)
    path = str(tmp_path / "x.json")
    reg.declare(_decl("nfl-2027-candidate", "NFL 2027 season as it accrues (tests only)"), path=path)
    assert [e["id"] for e in json.loads(Path(path).read_text())] == ["nfl-2027-candidate"]


def test_the_rulings_are_quoted_beside_the_key_and_in_the_doctrine():
    src = (ROOT / "src" / "walters" / "registry.py").read_text(encoding="utf-8").replace("\n    # ", " ")
    src = src.replace("\n# ", " ")
    assert 'addendum 731 item 1(c), verbatim: "Q5. 2026 IS SPENT AS A TEST SEASON, for every candidate.' in src
    assert 'addendum 732 item 4 Q1, verbatim: "YOUR STRING, EXACTLY AS YOU WROTE IT, is the key' in src
    assert 'addendum 732 item 4 Q2, verbatim: "YES, in this PR, for 2025 and for 2026' in src
    doc = (ROOT / "docs" / "REGISTRY.md").read_text(encoding="utf-8")
    row = next(ln for ln in doc.splitlines() if ln.startswith(f"| {KEY} |"))
    assert f"| `nfl-elo-v1` | {INSTEAD} |" in row and "addendum 731 item 1(c)" in row
    v1row = next(ln for ln in doc.splitlines() if ln.startswith(f"| {V1_2025} |"))
    assert v1row.endswith(f"| `nfl-elo-v1` | {INSTEAD} |")
