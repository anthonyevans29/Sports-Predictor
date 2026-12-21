"""THE REGISTRY ENTRY mlb-v2 (ARCHITECT 2026-12-21 09:52 ET, addendum 744 item 3; the fields of 601 item 4(i)).

744 item 3, verbatim in part: "(a) certification, verbatim, one line: "UNCERTIFIED — market-only, the reference arm; no
gate of its own (addendum 744)" (b) certification_note opens with this addendum's own stamp, in the form the registry
reads ("ARCHITECT 2026-12-21 09:52 ET, addendum 744 item 3:", the time being this header's), and goes on, verbatim, as
one paragraph whose line breaks here are single spaces [...] (c) [...] The entry carries one more key, never_certified,
value true, and for such an entry the header ends "no certification of it is on record before then". A test pins both
endings."

601 item 4(i), verbatim in part: "id "mlb-v2" (299 item 3(a)); sport "mlb"; family "MLB" just before model_version "v2";
status "production"; placed at index 1, after v22, declared_at null with a note as v22's; declaration, training_cutoff,
test_set, gate, confirmation_window, run and verdict null; no history and no record_commit, none being on record (299
item 3(b), law 4)".

The tracked registry is read, never written; every other state is a fixture file under tmp_path.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy" / "hosting"))                 # the host modules' own import style

import bulletin as b  # noqa: E402

from src.walters import registry as reg  # noqa: E402
from src.walters import window  # noqa: E402

EID = "mlb-v2"
STAMP = "ARCHITECT 2026-12-21 09:52 ET, addendum 744 item 3:"
SINCE = "2026-12-21 09:52 ET"
# 744 item 3(a) and 3(b) as the addendum prints them, line breaks and all; the entry holds them folded to single spaces
CERT_744 = """UNCERTIFIED — market-only, the reference arm; no gate of its own (addendum 744)"""
NOTE_744 = """no promotion record of MLB v2 exists (299 item
       3(b)): the production row was made on 2026-05-18 by the improvement loop's own training, and that loop
       was never a gate (736 item 2). Through 2026 v2 priced with the snapshot pitcher layer (469) and, where
       its stored configuration enabled it, the market blend (499 Q6). From the first 2027 price it prices
       pitcher-less (601 item 4) and unblended (744 item 4), a form whose one recorded read is 0.690177 over
       the 1,553 games of mlb-pitchers-v1's OFF arm, where a coin reads 0.693147. The Desk calls every MLB row
       PASS, units 0, while it holds (744 item 2). It is the reference arm a successor is measured against and
       is no candidate: nothing promotes it and it has no confirmation window."""
NULLS = ("declaration", "training_cutoff", "test_set", "gate", "confirmation_window", "declared_at", "run", "verdict")
KEYS = {"state", "registry_id", "text", "since", "header"}
NEVER = "no certification of it is on record before then"
STOOD = "a game called before then was called while it stood certified"
# the NFL header the three graded records print, as main printed it (tests/test_483_certification_header.py REAL_HEADER)
NFL_HEADER = ("nfl_elo_v1 — UNCERTIFIED — shadow, confirmation window (addendum 214 item 3) (registry nfl-elo-v1), "
              "since 2026-11-02 10:15 ET; a game called before then was called while it stood certified")


def _fold(text: str) -> str:
    """The addendum's paragraph with its line breaks as single spaces (744 item 3(b))."""
    return " ".join(x.strip() for x in text.split("\n"))


def _entries() -> list[dict]:
    return reg.load()


def _entry() -> dict:
    return next(e for e in _entries() if e["id"] == EID)


def _write(tmp_path: Path, entries) -> str:
    p = tmp_path / "experiments_fixture.json"
    p.write_text(json.dumps(entries))
    return str(p)


# ---- (1) the entry ---------------------------------------------------------------------------------------------------

def test_the_entry_sits_at_index_1_after_v22_once():
    ids = [e["id"] for e in _entries()]
    assert ids.count(EID) == 1
    assert ids[:3] == ["soccer-elo-poisson-v22", EID, "nhl-v1"]


def test_the_entry_holds_601s_fields_and_744s_text():
    e = _entry()
    assert (e["sport"], e["status"], e["family"], e["model_version"]) == ("mlb", "production", "MLB", "v2")
    for k in NULLS:
        assert k in e and e[k] is None, k                         # law 4: not on record, never reconstructed
    keys = list(e)
    assert keys.index("family") == keys.index("model_version") - 1           # 601 4(i): family just before it
    assert e["certification"] == CERT_744                         # 744 3(a), verbatim, one line
    assert e["certification_note"] == f"{STAMP} {_fold(NOTE_744)}"           # 744 3(b): the stamp, then verbatim
    assert "\n" not in e["certification_note"]
    assert e["never_certified"] is True                           # 744 3(c)
    assert keys.index("never_certified") == keys.index("certification_note") + 1
    assert e["declared_at_note"].startswith("not on record: MLB v2's production row")
    assert "never reconstructed (law 4)" in e["declared_at_note"]
    # 601 4(i): no history, no record_commit (none on record); `candidate` waits for 744 item 5(c)'s console (3(e))
    for k in ("history", "record_commit", "candidate", "lane", "model_family", "competitions"):
        assert k not in e, k


def test_the_key_order_follows_v22s_where_shared():
    e, v22 = _entry(), _entries()[0]
    shared = [k for k in v22 if k in e]
    assert [k for k in e if k in v22] == shared
    assert list(e)[-1] == "never_certified"


def test_the_file_keeps_its_format():
    raw = (ROOT / "docs" / "registry" / "experiments.json").read_text()
    assert raw == json.dumps(json.loads(raw), indent=2) + "\n"
    assert "\\u2014 market-only, the reference arm" in raw         # the em dash stored as json.dump writes it


def test_the_null_declared_at_sits_before_every_declaration():
    """The three ordering tests (mlb-pitchers-v1, nfl-elo-v2, pl-availability-v1) compare declared_at across every
    entry after their own: a null one placed after them would raise. Only the two live models' records, first in the
    file, carry none."""
    entries = _entries()
    assert [e["id"] for e in entries if e.get("declared_at") is None] == ["soccer-elo-poisson-v22", EID]
    assert all(isinstance(e.get("declared_at"), str) for e in entries[2:])


def test_the_entry_is_no_run_and_no_production_of_record():
    """No run: prior_reads stops before it and counts nothing; production_allowed refuses it on its certification."""
    assert reg.prior_reads(None, None, before_id=EID) == []
    ok, why = reg.production_allowed(EID)
    assert ok is False and why == f"certification {CERT_744}"


# ---- (2) the reads -------------------------------------------------------------------------------------------------

def test_mlb_v2_reads_uncertified_on_the_real_ledger():
    before = hashlib.sha256(Path(reg.LEDGER).read_bytes()).hexdigest()
    assert reg.certification_of("MLB", "v2") == ("uncertified", EID)
    assert reg.certification_since(_entry()) == SINCE
    assert window.certification("MLB", "v2") == "uncertified"
    # keyed by family AND version (299 item 3(a)): no other family's v2, and no other MLB version, is this entry
    assert reg.certification_of("SOCCER", "v2") == ("unread", "no registry entry for SOCCER v2")
    assert reg.certification_of("MLB", "v22") == ("unread", "no registry entry for MLB v22")
    assert hashlib.sha256(Path(reg.LEDGER).read_bytes()).hexdigest() == before     # read-only


def test_the_bulletin_line_prints_the_entrys_text():
    """744 item 3(d): the bulletin's certification line prints the entry's own text and id; no would-be tail (MLB is
    not in closing.WOULD_BE_FAMILIES)."""
    row = {"prediction": {"model_version": "v2"}}
    assert b.certification_line("MLB", row) == f"v2 — {CERT_744} (registry {EID})"


# ---- (3) both endings ----------------------------------------------------------------------------------------------

def test_the_mlb_header_ends_never_certified():
    h = reg.certification_header("MLB", "v2")
    assert set(h) == KEYS
    assert h == {"state": "uncertified", "registry_id": EID, "text": CERT_744, "since": SINCE,
                 "header": f"v2 — {CERT_744} (registry {EID}), since {SINCE}; {NEVER}"}
    assert h["header"].endswith(f"since {SINCE}; {NEVER}")
    assert reg.NEVER_CERTIFIED == NEVER and reg.STOOD_CERTIFIED == STOOD


def test_the_nfl_header_is_byte_for_byte_mains():
    h = reg.certification_header("NFL", "nfl_elo_v1")
    assert set(h) == KEYS
    assert h["header"] == NFL_HEADER and h["header"].endswith(STOOD)
    assert "never_certified" not in next(e for e in _entries() if e["id"] == "nfl-elo-v1")


@pytest.mark.parametrize("value", ["absent", False, "true", 1, None, "True"])
def test_only_true_itself_gives_the_second_ending(tmp_path, value):
    """Read strictly (`is True`): absent, false, a string or a number keeps the first ending, as before 744."""
    entries = _entries()
    e = next(x for x in entries if x["id"] == EID)
    if value == "absent":
        e.pop("never_certified")
    else:
        e["never_certified"] = value
    h = reg.certification_header("MLB", "v2", path=_write(tmp_path, entries))
    assert set(h) == KEYS and h["since"] == SINCE
    assert h["header"] == f"v2 — {CERT_744} (registry {EID}), since {SINCE}; {STOOD}"


def test_never_certified_without_a_date_still_says_since_not_read(tmp_path):
    """The key changes only the dated ending: a note whose stamp is not read keeps "since: not read" (law 4)."""
    entries = _entries()
    e = next(x for x in entries if x["id"] == EID)
    e["certification_note"] = e["certification_note"].replace("addendum 744 item 3:", "addendum 745 item 3:", 1)
    h = reg.certification_header("MLB", "v2", path=_write(tmp_path, entries))
    assert h["since"] is None
    assert h["header"] == f"v2 — {CERT_744} (registry {EID}), {reg.SINCE_NOT_READ}"


def test_never_certified_on_the_nfl_entry_would_change_only_its_ending(tmp_path):
    """The key is the entry's own: set on a copy of nfl-elo-v1 it changes that header's ending and nothing else, so the
    NFL records stay as they are only because the real nfl-elo-v1 does not carry it."""
    entries = _entries()
    next(x for x in entries if x["id"] == "nfl-elo-v1")["never_certified"] = True
    h = reg.certification_header("NFL", "nfl_elo_v1", path=_write(tmp_path, entries))
    assert h["header"] == NFL_HEADER[: -len(STOOD)] + NEVER
