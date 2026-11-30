"""ARCHITECT 2026-11-23 18:36 ET, addendum 483 item 5(a), two of the three graded records: the nfl-grade console prints
the registry's certification header as its first line, on every path; the export-nfl-results file carries ONE new
top-level field, "model_certification" (registry.certification_header's whole dict). Item 5(c): the slate file's
typed CERTIFICATION does not follow a registry read."""
import json

import pytest
from click.testing import CliRunner

from src.walters import nfl_predict, registry
from tests.test_record_vs_close import iso_db  # noqa: F401  (a fixture: a throwaway SQLite, cwd = tmp_path)

REAL_HEADER = ("nfl_elo_v1 — UNCERTIFIED — shadow, confirmation window (addendum 214 item 3) (registry nfl-elo-v1), "
               "since 2026-11-02 10:15 ET; a game called before then was called while it stood certified")
CERTIFIED_HEADER = "nfl_elo_v1 — certified (registry nfl-elo-v1)"
# the results file's top-level keys before 483 (nfl_predict.export_nfl_results at 1944e5f1)
OLD_KEYS = {"exported_at", "git_sha", "sport", "note", "window", "record", "count", "results", "pre_live",
            "graded_exports"}


@pytest.fixture
def certified(tmp_path, monkeypatch):
    """The real registry with nfl-elo-v1 certified (the state before addendum 214, and after a PASS read)."""
    entries = json.loads(open(registry.LEDGER, encoding="utf-8").read())
    for e in entries:
        if e.get("model_version") == "nfl_elo_v1":
            e["certification"] = "certified (fixture)"
    p = tmp_path / "experiments_certified.json"
    p.write_text(json.dumps(entries))
    monkeypatch.setattr(registry, "LEDGER", str(p))      # certification_of reads LEDGER at call time
    return p


@pytest.fixture
def missing(tmp_path, monkeypatch):
    p = tmp_path / "no_such_experiments.json"
    monkeypatch.setattr(registry, "LEDGER", str(p))
    return p


@pytest.fixture
def raising(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("registry down")
    monkeypatch.setattr(registry, "_certification_read", boom)   # the header's one read (addendum 610 item 2 Q8)


def _stub_grade(monkeypatch, result=None, lines=("  ── sides 1/1 decided · stub",)):
    seen = []

    def stub(days_back=None, progress=None):
        seen.append(days_back)
        for ln in lines:
            progress(ln)
        return result if result is not None else {"ok": True}
    monkeypatch.setattr(nfl_predict, "grade_nfl", stub)
    return seen


def _grade_out(*args):
    import cli
    res = CliRunner().invoke(cli.cli, ["nfl-grade", *args])
    assert res.exit_code == 0, res.output
    return res.output.splitlines()


# ------------------------------------------------------------------------------------------- nfl-grade console --

def test_nfl_grade_first_line_is_the_registry_header_unwrapped_on_the_real_registry(monkeypatch):
    seen = _stub_grade(monkeypatch)
    out = _grade_out()
    assert out[0] == REAL_HEADER                      # one line, unwrapped (click.echo, not the 80-column console)
    assert out[1:] == ["  ── sides 1/1 decided · stub"]   # the grade's own lines follow, as before
    assert out[0] == registry.certification_header("NFL", nfl_predict.MODEL_VERSION)["header"]
    out = _grade_out("--days", "8")
    assert out[0] == REAL_HEADER and seen == [None, 8]


def test_nfl_grade_prints_the_header_on_the_ok_false_path(monkeypatch):
    _stub_grade(monkeypatch, result={"ok": False, "reason": "no finished NFL games with predictions in window"},
                lines=())
    assert _grade_out() == [REAL_HEADER, "no finished NFL games with predictions in window"]


def test_nfl_grade_header_when_certified(monkeypatch, certified):
    _stub_grade(monkeypatch)
    assert _grade_out()[0] == CERTIFIED_HEADER        # certified included: the graded header is always printed


def test_nfl_grade_header_unread_on_a_missing_registry_file(monkeypatch, missing):
    _stub_grade(monkeypatch)
    assert _grade_out()[0] == f"nfl_elo_v1 — certification not read (no registry file at {missing})"


def test_nfl_grade_header_unread_when_the_registry_read_raises_and_the_grade_still_runs(monkeypatch, raising):
    _stub_grade(monkeypatch)
    assert _grade_out() == ["nfl_elo_v1 — certification not read (RuntimeError)", "  ── sides 1/1 decided · stub"]


def test_grade_nfl_itself_emits_no_header(iso_db):  # noqa: F811
    """The header is the CLI's: grade_nfl's progress lines (and so the old restate receipt, 483 item 5(b)) are as
    before."""
    lines = []
    r = nfl_predict.grade_nfl(days_back=None, progress=lines.append)
    assert r == {"ok": False, "reason": "no finished NFL games with predictions in window", "redated": 0,
                 "redated_rows": []}
    assert lines == []


# ------------------------------------------------------------------------------------- export-nfl-results file --

def _results(tmp_path):
    return json.loads(open(nfl_predict.export_nfl_results(out_dir=str(tmp_path / "exports"))).read())


def test_results_file_carries_one_top_level_field_on_the_real_registry(iso_db, tmp_path):  # noqa: F811
    doc = _results(tmp_path)
    assert set(doc) == OLD_KEYS | {"model_certification"}
    assert doc["model_certification"] == {
        "state": "uncertified", "registry_id": "nfl-elo-v1",
        "text": "UNCERTIFIED — shadow, confirmation window (addendum 214 item 3)",
        "since": "2026-11-02 10:15 ET", "header": REAL_HEADER}
    assert doc["model_certification"] == registry.certification_header("NFL", nfl_predict.MODEL_VERSION)
    for r in doc["results"] + doc["pre_live"]["results"]:
        assert "model_certification" not in r          # a header, not per game


def test_results_file_field_when_certified(iso_db, tmp_path, certified):  # noqa: F811
    doc = _results(tmp_path)
    assert doc["model_certification"] == {"state": "certified", "registry_id": "nfl-elo-v1", "text": None,
                                          "since": None, "header": CERTIFIED_HEADER}


def test_results_file_field_unread_on_a_missing_registry_file(iso_db, tmp_path, missing):  # noqa: F811
    why = f"no registry file at {missing}"
    doc = _results(tmp_path)
    assert doc["model_certification"] == {"state": "unread", "registry_id": None, "text": None, "since": None,
                                          "header": f"nfl_elo_v1 — certification not read ({why})"}
    assert set(doc) == OLD_KEYS | {"model_certification"}   # the file is still written


def test_results_file_field_unread_when_the_registry_read_raises(iso_db, tmp_path, raising):  # noqa: F811
    doc = _results(tmp_path)
    assert doc["model_certification"] == {"state": "unread", "registry_id": None, "text": None, "since": None,
                                          "header": "nfl_elo_v1 — certification not read (RuntimeError)"}


def test_results_field_is_nfl_only_a_certified_soccer_entry_does_not_lend_its_state(iso_db, tmp_path,  # noqa: F811
                                                                                    monkeypatch):
    """Keyed on family NFL and MODEL_VERSION: a registry holding only soccer's certified v22 reads unread for NFL."""
    real = [e for e in registry.load(registry.LEDGER) if e.get("id") == "soccer-elo-poisson-v22"]
    p = tmp_path / "soccer_only.json"
    p.write_text(json.dumps(real))
    monkeypatch.setattr(registry, "LEDGER", str(p))
    mc = _results(tmp_path)["model_certification"]
    assert mc["state"] == "unread" and mc["header"] == ("nfl_elo_v1 — certification not read "
                                                        "(no registry entry for NFL nfl_elo_v1)")


# ------------------------------------------------------------------------------- 483 item 5(c): stays typed --

def test_the_slate_files_typed_label_does_not_follow_a_certified_registry(iso_db, tmp_path, certified):  # noqa: F811
    doc = json.loads(open(nfl_predict.export_nfl_predictions(out_dir=str(tmp_path), desk=False)).read())
    assert doc["certification"] == nfl_predict.CERTIFICATION
    assert doc["certification"].startswith("uncertified (addendum 214)")
    assert doc["note"].startswith("UNCERTIFIED (addendum 214)")
    assert "model_certification" not in doc
