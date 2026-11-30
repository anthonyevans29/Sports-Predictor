"""ARCHITECT 2026-11-23 18:36 ET, addendum 483 item 5(a), the third graded record: the results-tally NFL section (the
RESULTS.md text and results_tally.json) carries the registry's certification header as its first line after its title,
"as a header line and not per game", in every branch (graded, every game re-dated, empty, "Grade unavailable."),
certified included, read ONCE per run before the grade (registry.certification_header, family NFL, keyed on the
constant nfl_predict.MODEL_VERSION). Every other section is byte for byte as it was; the NFL title does not change, so
the JSON section's title does not either, and the header is its lines[0]."""
import json

import pytest

from src.walters import nfl_predict, registry
from tests.test_record_vs_close import iso_db  # noqa: F401  (a fixture: a throwaway SQLite, cwd = tmp_path)

pytestmark = pytest.mark.usefixtures("iso_db")

TITLE = "## NFL (live since Week 3, 2026-09-22)"
REAL_HEADER = ("nfl_elo_v1 — UNCERTIFIED — shadow, confirmation window (addendum 214 item 3) (registry nfl-elo-v1), "
               "since 2026-11-02 10:15 ET; a game called before then was called while it stood certified")
CERTIFIED_HEADER = "nfl_elo_v1 — certified (registry nfl-elo-v1)"
SOURCE = ("- Source: the database, read-only (mode=ro): the NFL predictions joined to the finished games (nfl-grade's "
          "join; no prediction_outcomes rows during the rehearsal), season to date from live_since, not the rolling "
          "window; a game void by the closing files on disk left out; no export file read\n")
NAMED = "match 70001 Buffalo Bills @ Kansas City Chiefs: re-dated (stub)"
# The NFL section's body after its title, as the code before 483 printed it (export.py at 1944e5f1), per branch.
OLD_BODY = {
    "graded": None,                                           # checked line by line below (the stub's figures)
    "redated": ("No graded games in window.\n\n- Void: re-dated 1 · placeholder kickoff 0 (out of every line above): "
                + NAMED + "\n" + SOURCE),
    "empty": "No graded games in window.\n\n" + SOURCE,
    "raises": "Grade unavailable.\n",
}
GRADED = {"ok": True, "games": 1, "decided": 1, "pushes": 0, "hits": 1, "logloss": 0.6, "mean_clv_pp": None,
          "value_side_n": 0, "mean_value_side_clv_pp": None, "value_shadow_n": 0, "mean_value_shadow_clv_pp": None}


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


def _grade(monkeypatch, branch):
    def stub(days_back=None, exports_dir="exports", readonly=False):
        if branch == "graded":
            return dict(GRADED)
        if branch == "redated":
            return {"ok": False, "reason": "no finished NFL games with predictions in window", "redated": 1,
                    "redated_rows": [NAMED]}
        if branch == "empty":
            return {"ok": False, "reason": "no finished NFL games with predictions in window", "redated": 0,
                    "redated_rows": []}
        raise RuntimeError("grade down")
    monkeypatch.setattr(nfl_predict, "grade_nfl", stub)


def _tally(tmp_path, monkeypatch, branch):
    """results_tally on the throwaway DB with grade_nfl stubbed to `branch`: (the file's text, the NFL section's text
    from its title to the next section, the collected JSON sections)."""
    from src.walters import export
    now = export.utc_now_naive()
    monkeypatch.setattr(export, "utc_now_naive", lambda: now)       # one clock across renders (the Source cutoff)
    _grade(monkeypatch, branch)
    out = tmp_path / f"RESULTS_{branch}.md"
    got: dict = {}
    export.results_tally(days=30, out_path=str(out), collect=got)
    txt = out.read_text()
    nfl = TITLE + txt.split(TITLE, 1)[1].split("\n## ", 1)[0]
    return txt, nfl, got["sections"]


def _nfl_json(sections):
    (s,) = [x for x in sections if x["title"] == TITLE[3:]]
    return s


def _without(txt, head):
    """The text with the header line (and its blank line) taken out: the file as it was before 483."""
    assert txt.count(head + "\n\n") == 1
    return txt.replace(head + "\n\n", "", 1)


# --------------------------------------------------------------------------------------------- the real registry --

def test_the_real_registry_reads_the_uncertified_header_with_its_since():
    h = registry.certification_header("NFL", nfl_predict.MODEL_VERSION)
    assert h["header"] == REAL_HEADER
    assert (h["state"], h["registry_id"], h["since"]) == ("uncertified", "nfl-elo-v1", "2026-11-02 10:15 ET")


@pytest.mark.parametrize("branch", ["graded", "redated", "empty", "raises"])
def test_every_branch_prints_the_header_first_after_the_title_on_the_real_registry(tmp_path, monkeypatch, branch):
    txt, nfl, secs = _tally(tmp_path, monkeypatch, branch)
    assert nfl.startswith(TITLE + "\n\n" + REAL_HEADER + "\n\n")
    assert txt.count(REAL_HEADER) == 1                     # a header, not per game, and in no other section
    body = _without(nfl, REAL_HEADER)[len(TITLE) + 2:]
    if OLD_BODY[branch] is not None:
        assert body.rstrip("\n") == OLD_BODY[branch].rstrip("\n")   # the rest of the section exactly as before
    else:
        assert body.startswith("- Sides: **1/1** (100.0%) · pushes 0 (ties: outside the hit denominator)\n")
        assert body.rstrip("\n").endswith(SOURCE.rstrip("\n"))
    s = _nfl_json(secs)
    assert s["title"] == "NFL (live since Week 3, 2026-09-22)"     # the title does not move
    assert s["lines"][0] == REAL_HEADER                            # the JSON carries it as the section's first line
    assert s["unavailable"] is (branch == "raises")
    for other in secs:
        if other is not s:
            assert REAL_HEADER not in other["lines"]


def test_the_header_is_read_once_per_run_before_the_grade(tmp_path, monkeypatch):
    seen = []
    real = registry.certification_header

    def spy(family, model_version, **k):
        seen.append((family, model_version))
        return real(family, model_version, **k)
    monkeypatch.setattr(registry, "certification_header", spy)
    _tally(tmp_path, monkeypatch, "raises")                 # a grade that raises still has its header
    assert seen == [("NFL", "nfl_elo_v1")]                  # the constant MODEL_VERSION, not a row's model_version


# ---------------------------------------------------------------------------------------------------- certified --

@pytest.mark.parametrize("branch", ["graded", "empty", "raises"])
def test_certified_still_prints_its_header(tmp_path, monkeypatch, certified, branch):
    _, nfl, secs = _tally(tmp_path, monkeypatch, branch)
    assert nfl.startswith(TITLE + "\n\n" + CERTIFIED_HEADER + "\n\n")
    assert _nfl_json(secs)["lines"][0] == CERTIFIED_HEADER
    assert REAL_HEADER not in nfl


# ------------------------------------------------------------------------------------------------------- unread --

def test_a_missing_registry_file_reads_not_read_never_certified(tmp_path, monkeypatch, missing):
    head = f"nfl_elo_v1 — certification not read (no registry file at {missing})"
    for branch in ("graded", "raises"):
        _, nfl, secs = _tally(tmp_path, monkeypatch, branch)
        assert nfl.startswith(TITLE + "\n\n" + head + "\n\n")
        assert _nfl_json(secs)["lines"][0] == head
        assert "certified (registry" not in nfl


def test_a_raising_certification_read_is_not_read_and_the_section_still_prints(tmp_path, monkeypatch, raising):
    head = "nfl_elo_v1 — certification not read (RuntimeError)"
    _, nfl, secs = _tally(tmp_path, monkeypatch, "empty")
    assert nfl.rstrip("\n") == TITLE + "\n\n" + head + "\n\n" + OLD_BODY["empty"].rstrip("\n")
    assert _nfl_json(secs)["lines"][0] == head and _nfl_json(secs)["unavailable"] is False


def test_a_header_read_that_itself_raises_is_not_read_and_never_the_sections_failure(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise ValueError("header down")
    monkeypatch.setattr(registry, "certification_header", boom)
    head = "the NFL model — certification not read (ValueError)"
    _, nfl, secs = _tally(tmp_path, monkeypatch, "graded")
    assert nfl.startswith(TITLE + "\n\n" + head + "\n\n- Sides: **1/1**")
    assert _nfl_json(secs)["lines"][0] == head and _nfl_json(secs)["unavailable"] is False


def test_no_entry_for_the_version_reads_not_read(tmp_path, monkeypatch):
    p = tmp_path / "experiments_other.json"
    p.write_text(json.dumps([{"id": "soccer-elo-poisson-v22", "family": "SOCCER", "model_version": "v22",
                              "certification": "certified"}]))
    monkeypatch.setattr(registry, "LEDGER", str(p))
    head = "nfl_elo_v1 — certification not read (no registry entry for NFL nfl_elo_v1)"
    _, nfl, _ = _tally(tmp_path, monkeypatch, "empty")
    assert nfl.startswith(TITLE + "\n\n" + head + "\n\n")


# ------------------------------------------------------------------------------------ every other section unchanged --

def test_every_other_section_is_the_same_whatever_the_nfl_header_reads(tmp_path, monkeypatch):
    """The header changes the NFL section alone: the file with its header line taken out is the same across the three
    states (uncertified, certified, unread), and so is every other JSON section. EXEC COHORTS is left out of the
    comparison: its would-be line already read the registry per row before 483 (exec_cohorts.nfl_certification,
    addendum 217 item 4) and is not touched here; within one state it carries no header line (the count above)."""
    renders = []
    txt, _, secs = _tally(tmp_path, monkeypatch, "graded")
    renders.append((_without(txt, REAL_HEADER), [s for s in secs if s["title"] != TITLE[3:]]))
    entries = json.loads(open(registry.LEDGER, encoding="utf-8").read())
    for e in entries:
        if e.get("model_version") == "nfl_elo_v1":
            e["certification"] = "certified (fixture)"
    cert = tmp_path / "experiments_certified.json"
    cert.write_text(json.dumps(entries))
    for ledger, head in ((str(cert), CERTIFIED_HEADER),
                         (str(tmp_path / "gone.json"),
                          f"nfl_elo_v1 — certification not read (no registry file at {tmp_path / 'gone.json'})")):
        monkeypatch.setattr(registry, "LEDGER", ledger)
        txt, _, secs = _tally(tmp_path, monkeypatch, "graded")
        renders.append((_without(txt, head), [s for s in secs if s["title"] != TITLE[3:]]))
    def strip(t):                                           # the clock line, and EXEC COHORTS (see the docstring)
        keep = [x for x in t.split("\n## ") if not x.startswith("EXEC COHORTS")]
        return "\n".join(x for x in "\n## ".join(keep).splitlines() if "Auto-generated" not in x)
    assert strip(renders[0][0]) == strip(renders[1][0]) == strip(renders[2][0])
    assert TITLE in strip(renders[0][0]) and "## MLB" in strip(renders[0][0])
    others = [[s for s in r[1] if not s["title"].startswith("EXEC COHORTS")] for r in renders]
    assert others[0] == others[1] == others[2]
    titles = [s["title"] for s in renders[0][1]]
    assert "MLB" in titles and "Soccer (PL)" in titles and any(t.startswith("EXEC COHORTS") for t in titles)
