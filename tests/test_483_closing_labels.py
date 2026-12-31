"""THE CLOSING RUN'S CERTIFICATION LABELS (ARCHITECT 2026-11-23 18:36 ET, addendum 483 item 5(a), in part: "LABELLED
[...] each label read from the registry (certification_of, as #1104 and closing read it): the closing phone page's
shadow lines; the closing receipt's desk_rows; [...]").

On the closing-run frame (tests/test_closing_runs.py's box: a scratch schedule, every step, page and push faked, the
network blocked). The NFL rows carry the registry's word, read once per run (closing.nfl_certification, keyed on
nfl_predict.MODEL_VERSION): the phone page's value and quarantine shadow lines print "uncertified" or "certification
not read" before "shadow, not staked" and nothing when certified; every NFL receipt desk row carries `certification`
("certified", "uncertified" or "unread"). MLB and SOCCER pages and receipts are what they were. The label never
depends on the Desk's typed market-only rule (483 item 5(c)): the rule on and the rule off read the same word."""
import json
from datetime import timedelta
from pathlib import Path

import pytest

from src.walters import registry as reg
from tests.test_closing_runs import MACHINE, NOW, at, box, call_pages, mc, runs  # noqa: F401  (box: the frame's)

# the receipt desk row's keys before this PR (closing._closing's projection), written out, not imported
OLD_KEYS = ("match_id", "start", "call", "call_text", "pick", "units", "exec_edge_pp", "hold", "value_shadow",
            "quarantine_shadow", "starters_listed", "unresolved_injuries", "injuries_empty")
OPTIONAL = ("would_be", "rehearsal_arm")
TAMPA = "Tampa Visitors @ Tampa · value shadow Tampa Visitors 0.25u · edge +10.0pp · exec +7.5pp"
NEWARK = "Newark Visitors @ Newark · quarantine shadow Newark 0.5u · edge +20.0pp · exec +18.2pp"
# the rule on (production): every NFL row PASS; the page as it was before this PR, the certified page
BEFORE = ["NFL 13:00 ET · T-35m", TAMPA, "  shadow, not staked", NEWARK, "  shadow, not staked", "PASS: 4 games",
          MACHINE]
UNCERTIFIED = ["NFL 13:00 ET · T-35m", TAMPA, "  uncertified · shadow, not staked", NEWARK + " · uncertified",
               "  shadow, not staked", "PASS: 4 games", MACHINE]
UNREAD = ["NFL 13:00 ET · T-35m", TAMPA, "  certification not read · shadow, not staked", NEWARK,
          "  certification not read · shadow, not staked", "PASS: 4 games", MACHINE]
SUMMARY = ["   quarantine shadow  Newark 0.5u · edge +20.0pp · exec +18.2pp · shadow, not staked",
           "   value shadow  Tampa Visitors 0.25u · edge +10.0pp · exec +7.5pp · shadow, not staked"]


@pytest.fixture
def certified(tmp_path, monkeypatch):
    """A registry fixture whose nfl-elo-v1 entry is certified (the state before addendum 214, or after a PASS read),
    passed by LEDGER (certification_of reads it at call time)."""
    entries = json.loads(Path(reg.LEDGER).read_text())
    for e in entries:
        if e.get("model_version") == "nfl_elo_v1":
            e["certification"] = "certified (fixture)"
    p = tmp_path / "experiments_certified.json"
    p.write_text(json.dumps(entries))
    monkeypatch.setattr(reg, "LEDGER", str(p))
    return p


@pytest.fixture
def reads(monkeypatch):
    """Counts closing.nfl_certification's calls (the real read underneath)."""
    real = mc.nfl_certification
    got = []

    def counted():
        got.append(1)
        return real()
    monkeypatch.setattr(mc, "nfl_certification", counted)
    return got


def _nfl(capsys=None):
    assert mc.run("NFL", start=at(35), now=NOW) == 0
    rec = runs("NFL")[-1]
    out = capsys.readouterr().out if capsys else ""
    return rec, out


def _summary_shadows(out):
    return [ln for ln in out.splitlines() if ln.startswith(("   value shadow", "   quarantine shadow"))]


# ---- the registry as it stands: nfl-elo-v1 UNCERTIFIED -------------------------------------------------------------

def test_the_real_registry_reads_uncertified_on_both_shadow_lines_and_every_receipt_row(box, reads, capsys):
    assert reg.certification_of("NFL", "nfl_elo_v1") == ("uncertified", "nfl-elo-v1")
    rec, out = _nfl(capsys)
    assert box.pages[-1]["body"].splitlines() == UNCERTIFIED
    assert all(len(x) <= mc.PAGE_MAX_CHARS for x in UNCERTIFIED)
    assert box.pages[-1]["priority"] == "default"
    rows = rec["desk_rows"]
    assert len(rows) == 4 and all(x["certification"] == "uncertified" for x in rows)
    assert all(tuple(x)[:len(OLD_KEYS) + 1] == OLD_KEYS + ("certification",) for x in rows)   # after the fixed keys
    assert len(reads) == 1                                              # read once per run
    assert _summary_shadows(out) == SUMMARY                             # the summary block is not labelled
    assert rec["page"]["text"] == "\n".join(UNCERTIFIED)


def test_the_label_does_not_follow_the_typed_rule(nfl_market_only_off, box, reads):
    """483 item 5(c): the Desk's market-only rule is typed and changes only with its own ruling; the label is read
    from the registry with or without it. Rule off: no row carries a market-only hold, and every row still reads."""
    assert not any("market_only_hold" in (p["desk"] or {}) for p in box.docs["NFL"]["predictions"])
    rec, _ = _nfl()
    lines = box.pages[-1]["body"].splitlines()
    assert lines[3:7] == [TAMPA, "  uncertified · shadow, not staked", NEWARK + " · uncertified",
                          "  shadow, not staked"]
    assert all(x["certification"] == "uncertified" for x in rec["desk_rows"]) and len(reads) == 1


# ---- certified: the page byte for byte as before, the receipt says so ----------------------------------------------

def test_a_certified_registry_leaves_the_page_as_it_was_and_the_receipt_says_certified(box, certified, capsys):
    assert reg.certification_of("NFL", "nfl_elo_v1") == ("certified", "nfl-elo-v1")
    rec, out = _nfl(capsys)
    assert box.pages[-1]["body"].splitlines() == BEFORE
    assert all(x["certification"] == "certified" for x in rec["desk_rows"])
    assert not any("would_be" in x for x in rec["desk_rows"])          # the would-be line keeps its own rule
    assert _summary_shadows(out) == SUMMARY


# ---- unread: never certified, never the run's failure (law 4) ------------------------------------------------------

def test_a_missing_registry_file_reads_unread(box, tmp_path, monkeypatch):
    monkeypatch.setattr(reg, "LEDGER", str(tmp_path / "nope.json"))
    assert reg.certification_of("NFL", "nfl_elo_v1")[0] == "unread"
    rec, _ = _nfl()
    assert box.pages[-1]["body"].splitlines() == UNREAD
    assert all(x["certification"] == "unread" for x in rec["desk_rows"])
    assert rec["page"]["phone"]["accepted"] is True and not rec.get("failed")


def test_a_raising_read_is_unread_and_the_page_goes_out(box, monkeypatch):
    def boom(*a, **k):
        raise TypeError("malformed entry")
    monkeypatch.setattr(reg, "certification_of", boom)
    assert mc.nfl_certification() == ("unread", "TypeError")
    rec, _ = _nfl()
    assert box.pages[-1]["body"].splitlines() == UNREAD
    assert all(x["certification"] == "unread" for x in rec["desk_rows"])
    assert rec["page"]["phone"]["accepted"] is True and not rec.get("failed")


# ---- MLB and SOCCER: unchanged, and never read -----------------------------------------------------------------------

@pytest.mark.parametrize("fam,minutes", [("MLB", 30), ("SOCCER", 35)])
def test_another_familys_page_and_receipt_are_unchanged_and_never_read(box, monkeypatch, fam, minutes):
    assert mc.run(fam, start=at(minutes), now=NOW) == 0
    body = box.pages[-1]["body"]
    rows = runs(fam)[-1]["desk_rows"]
    assert rows and all("certification" not in x for x in rows)
    assert all(set(x) <= set(OLD_KEYS + OPTIONAL) and tuple(x)[:len(OLD_KEYS)] == OLD_KEYS for x in rows)
    assert "uncertified" not in body and "certification not read" not in body

    def boom(*a, **k):
        raise AssertionError("an MLB or SOCCER run reads no NFL certification")
    monkeypatch.setattr(mc, "nfl_certification", boom)
    monkeypatch.setattr(reg, "certification_of", boom)
    assert mc.run(fam, start=at(minutes), now=NOW + timedelta(minutes=1)) == 0
    assert len(call_pages(box)) == 2 and len(runs(fam)) == 2
    assert call_pages(box)[-1]["body"].splitlines()[1:] == body.splitlines()[1:]   # the same page, a minute on


# ---- the piece itself -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("row,want", [
    ({}, []),                                                           # MLB, SOCCER: no key
    ({"certification": "certified"}, []),
    ({"certification": "uncertified"}, ["uncertified"]),
    ({"certification": "unread"}, ["certification not read"]),
    ({"certification": None}, ["certification not read"]),               # law 4: not "certified" is never certified
    ({"certification": "Certified"}, ["certification not read"]),
])
def test_cert_page_text(row, want):
    assert mc.cert_page_text(row) == want


def test_desk_rows_label_nfl_rows_only_and_read_once(box, reads):
    """desk_rows: the word on every NFL row kept (one read), none on another family's rows (no read)."""
    doc = box.docs["NFL"]
    ids = {r["match_id"] for r in doc["predictions"]}
    rows = mc.desk_rows(doc, ids, NOW, fam="NFL")
    assert len(rows) == 5 and {x["certification"] for x in rows} == {"uncertified"} and len(reads) == 1
    rows = mc.desk_rows(doc, ids, NOW, fam="MLB")
    assert rows and not any("certification" in x for x in rows) and len(reads) == 1
    assert mc.desk_rows(doc, set(), NOW, fam="NFL") == [] and len(reads) == 1      # no row kept: no read
