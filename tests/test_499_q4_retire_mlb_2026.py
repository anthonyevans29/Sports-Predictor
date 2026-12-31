"""ARCHITECT 2026-11-24 10:06 ET, addendum 499 Q4, verbatim: "MLB 2026 IS RETIRED AS A TEST SEASON, WHOLE: no 2026 game
is a test for any MLB candidate. DEV 2: key mlb-pitchers-v1's stored test_set string into registry.RETIRED_TEST_SETS,
exactly, as #1095 did for the NFL, with a test that a declaration naming it refuses; what to declare instead is "the MLB
2027 regular season as it accrues". It rides the PR of 469 item 3(b) or is a small one of its own, by 2026-12-18."
It rides the pitcher layer's retirement PR (ARCHITECT 2026-11-30, addendum 601 item 4(j)).

The key is the committed entry's test_set exactly (358 item 6(2): no fuzzy key). declare() and record_run() refuse any
later candidate naming it, naming addendum 499 Q4 and the season to declare instead; mlb-pitchers-v1 stays the last
candidate on its own string. Every registry write goes to tmp_path; the committed ledger is only read."""
import json
from pathlib import Path

import pytest

from src.walters import registry as reg

ROOT = Path(__file__).resolve().parent.parent
EID = "mlb-pitchers-v1"
TEST_SET = ("MLB 2026 regular season: the games with both sides reconstructed on a live path, 1553 on the 10-31 "
            "console, frozen by id before the run (ids/mlb-pitchers-v1.cohort.txt); 2025 excluded (190 item 6)")
INSTEAD = "the MLB 2027 regular season as it accrues"
RULING = "ARCHITECT 2026-11-24, addendum 499 Q4"


def _decl(eid, test_set):
    return {"id": eid, "sport": "mlb", "lane": "#507", "candidate": "c", "declaration": "d", "training_cutoff": "t",
            "test_set": test_set, "gate": "g", "confirmation_window": "w",
            "confirmation_plan": {"n_games": 60, "metric": "log_loss", "bar": 0.6931, "must_beat_reference": True,
                                  "reference": "baseline"}}


def test_mlb_2026_is_retired_under_the_stored_string_with_its_entry_the_last_candidate():
    assert reg.RETIRED_TEST_SETS[TEST_SET] == (EID, INSTEAD) and reg.RETIRED_BY[TEST_SET] == RULING
    e = reg.get(EID)                                               # the committed ledger, read only
    assert e["test_set"] == TEST_SET                               # the key is the entry's test set, exactly
    assert reg._retired_refusal(TEST_SET, EID) is None             # its own last candidate is not refused


def test_a_declaration_naming_it_refuses_and_nothing_is_written(tmp_path):
    path = tmp_path / "x.json"
    with pytest.raises(reg.RegistryError, match="RETIRED as a test set") as ex:
        reg.declare(_decl("mlb-pitchers-v2", TEST_SET), path=str(path))
    msg = str(ex.value)
    assert RULING in msg and f"declare {INSTEAD} instead" in msg and f"{EID} was its last candidate" in msg
    assert not path.exists()


def test_an_entry_on_it_already_in_a_ledger_is_refused_its_run(tmp_path):
    path, ids = tmp_path / "x.json", tmp_path / "ids"
    entry = {**_decl("mlb-pitchers-v2", TEST_SET), "declared_at": "2026-11-30T00:00:00Z", "status": "declared",
             "run": None, "verdict": None}
    reg.save([entry], str(path))
    before = path.read_bytes()
    with pytest.raises(reg.RegistryError, match="RETIRED") as ex:
        reg.record_run("mlb-pitchers-v2", [1, 2, 3], {"log_loss": 0.6}, path=str(path), ids_dir=str(ids))
    assert RULING in str(ex.value)
    assert path.read_bytes() == before and not ids.exists()


def test_the_season_to_declare_instead_is_not_retired_and_is_declarable(tmp_path):
    """358 item 6(1): a refusal never sends a candidate to a retired season; 2027 is not one."""
    assert not any(k.startswith("MLB 2027") for k in reg.RETIRED_TEST_SETS)
    path = str(tmp_path / "x.json")
    reg.declare(_decl("mlb-2027-candidate", "MLB 2027 regular season as it accrues (tests only)"), path=path)
    assert [e["id"] for e in json.loads(Path(path).read_text())] == ["mlb-2027-candidate"]


def test_the_ruling_is_quoted_beside_the_key_and_in_the_doctrine():
    src = (ROOT / "src" / "walters" / "registry.py").read_text(encoding="utf-8").replace("\n    # ", " ")
    assert 'addendum 499 Q4, verbatim: "MLB 2026 IS RETIRED AS A TEST SEASON, WHOLE: no 2026' in src
    doc = (ROOT / "docs" / "REGISTRY.md").read_text(encoding="utf-8")
    row = next(ln for ln in doc.splitlines() if ln.startswith(f"| {TEST_SET} |"))
    assert f"| `{EID}` | {INSTEAD} |" in row and "addendum 499 Q4" in row
