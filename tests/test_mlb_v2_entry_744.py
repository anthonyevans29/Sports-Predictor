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

746 item 2 (ARCHITECT 2026-12-21 14:44 ET), verbatim in part: "(a) THE ENTRY CARRIES lane, model_family AND
competitions, as the live soccer model's entry does; every entry on the registry carries a lane. [...] model_family:
"mlb_pythag_negbin", the model table's own string on both machines. competitions: ["MLB"]. (b) THE COVERAGE TILE's
MATCH ON A BARE VERSION: pass the family, in #1333, with a test. A version string is not unique across families, and
this entry is what makes "v2" a registry key. [...] (e) THE CANDIDATE TEXT waits for 744 item 5(c)'s console".

744 item 3(e), verbatim in part: "Its candidate text names the stored configuration by the sha256 of its canonical JSON
and lists its hand edits by date and field, from the console of item 5(c)". 749 item 2 (ARCHITECT 2026-12-22 07:51 ET),
verbatim in part: "(b) THE 13 STORED KEYS [...] THE CANONICAL JSON: one object, keys sorted, separators a comma and a
colon with no space, ASCII; 302 bytes; sha256 4244429782bb2c3ed74429be43ae0cad0a37d66ba4294abe42b3cf609d94d411, the
same on both machines. DEV 2: build it from these lines and check that sha256 before it enters #1333's candidate text
(744 item 3(e)). [...] (d) [...] the entry's candidate text lists the seven edits by date and field [...] (e) [...]
DEV 2: the entry's candidate text says which fields are stored and which are the code's."

The tracked registry is read, never written; every other state is a fixture file under tmp_path or a dict in memory.
"""
from __future__ import annotations

import dataclasses
import hashlib
import inspect
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy" / "hosting"))                 # the host modules' own import style

import bulletin as b  # noqa: E402
import coverage_map as cm  # noqa: E402
import sp_common as c  # noqa: E402

from src.db.schema import Sport  # noqa: E402
from src.models.baseball import BaseballConfig  # noqa: E402
from src.walters import registry as reg  # noqa: E402
from src.walters import training  # noqa: E402
from src.walters import window  # noqa: E402
from src.walters.training import MODEL_FAMILIES  # noqa: E402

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
# 746 item 2(a)'s lane as the addendum prints it, line breaks and all; the entry holds it folded to single spaces
LANE_746 = """mlb-retire (#746): the live MLB model's record
       (ARCHITECT 2026-12-21, addendum 744 item 3): a model live before the registry existed, entered so
       certification_of reads it; not a declaration"""
# 749 item 2(b)'s 13 stored keys, each with its value as the addendum prints it ("each with its value as the JSON
# holds it"), and the sha256 it gives for their canonical JSON
STORED_749 = """default_total_line: 8.5
         dispersion_k: 4.0
         home_run_boost: 0.08
         league_era: 4.2
         league_runs_per_game: 8.83
         market_blend_enabled: true
         max_runs: 20
         pyth_exponent: 1.83
         recal_enabled: true
         run_shrink_enabled: true
         run_shrink_frac: 0.35
         starter_eff_ip_enabled: true
         starter_ip_per_start: 7.0"""
SHA_749 = "4244429782bb2c3ed74429be43ae0cad0a37d66ba4294abe42b3cf609d94d411"
# 749 item 2(c)'s seven hand edits as the addendum prints them, oldest first; the entry lists them by date and field
EDITS_749 = """2026-06-06: home_run_boost, 0.15 to 0.08
         2026-06-14: recal_enabled, unset to true
         2026-06-18: market_blend_enabled, unset to true
         2026-06-23: run_shrink_enabled, unset to true
         2026-07-20: run_shrink_frac, unset to 0.35
         2026-08-14: starter_ip_per_start, unset to 7.0
         2026-08-14: starter_eff_ip_enabled, unset to true"""
# 749 item 2(e): "SEVEN FIELDS ARE NOT STORED AND COME FROM THE CODE's DEFAULTS", in the addendum's order
CODE_749 = ("pitcher_anchor_mode", "pitcher_damping", "recal_lo", "recal_hi", "recal_target", "market_blend_w",
            "run_shrink_mean")
# the coverage tile's day (a fixed date: no season gate moves under the test) and the production rows it resolves
DAY = date(2026, 12, 21)
PROD = {("mlb", "mlb_pythag_negbin"): ["v2"], ("soccer", "soccer_elo_poisson"): ["v22"]}
# the NFL tile as main reads it (tests/test_coverage_map.py test_the_real_files_and_code_derive_the_ruled_statuses)
NFL_TILE = {"status": "MARKET-ONLY", "label": "MARKET-ONLY · shadow v1", "shadow": "v1", "held": "nfl-elo-v1",
            "from": "closing family NFL, but predict-nfl writes nfl_predict.MODEL_VERSION nfl_elo_v1, and registry "
                    "nfl-elo-v1 reads it UNCERTIFIED — shadow, confirmation window (addendum 214 item 3); registry "
                    "nfl-elo-v1: nfl_elo_v1 uncertified, market-only; roadmap lane nfl-confirm: confirming; registry "
                    "nfl-elo-v1: confirming"}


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
    # 601 4(i): no history, no record_commit (none on record). `candidate` came with 744 item 5(c)'s console
    # (749 item 2)
    for k in ("history", "record_commit"):
        assert k not in e, k


def test_the_entry_carries_lane_model_family_and_competitions_as_v22s_does():
    """746 item 2(a): lane verbatim (the addendum's line breaks as single spaces), model_family the model table's own
    string, competitions ["MLB"]; each where v22's entry has it. Of v22's keys only the two 601 item 4(i) leaves out are
    missing (746 item 2(e)'s candidate came with 749 item 2)."""
    e, v22 = _entry(), _entries()[0]
    assert e["lane"] == _fold(LANE_746)
    assert e["lane"] == ("mlb-retire (#746): the live MLB model's record (ARCHITECT 2026-12-21, addendum 744 item 3): a "
                         "model live before the registry existed, entered so certification_of reads it; not a "
                         "declaration")
    assert e["model_family"] == "mlb_pythag_negbin" == MODEL_FAMILIES[Sport.MLB]    # training's own string, as written
    assert e["competitions"] == ["MLB"]
    keys = list(e)
    assert keys.index("lane") == keys.index("sport") + 1
    assert keys[keys.index("model_version"):keys.index("model_version") + 3] == ["model_version", "model_family",
                                                                                  "competitions"]
    assert keys.index("certification") == keys.index("competitions") + 1
    assert [k for k in v22 if k not in e] == ["record_commit", "history"]
    # v22's own two, the form copied
    assert (v22["model_family"], v22["competitions"]) == ("soccer_elo_poisson", ["PL"])


def test_every_entry_carries_a_lane_and_mlb_v2s_names_a_roadmap_lane():
    """746 item 2(a): "every entry on the registry carries a lane". mlb-v2's opens with the roadmap lane mlb-retire
    (#746) as docs/roadmap.json holds it; the roadmap is read, never changed."""
    assert [e["id"] for e in _entries() if not (isinstance(e.get("lane"), str) and e["lane"])] == []
    lanes = {ln["lane"]: ln for ln in json.loads((ROOT / "docs" / "roadmap.json").read_text())["lanes"]}
    assert lanes["mlb-retire"]["issue"] == 746 and lanes["mlb-retire"]["competitions"] == ["MLB"]
    assert _entry()["lane"].startswith("mlb-retire (#746): ")


def test_the_key_order_follows_v22s_where_shared():
    e, v22 = _entry(), _entries()[0]
    shared = [k for k in v22 if k in e]
    assert [k for k in e if k in v22] == shared
    assert list(e)[-1] == "never_certified"


# ---- (1b) the candidate text: 744 item 3(e) from 749 item 2's console ---------------------------------------------

def _stored() -> dict:
    """749 item 2(b)'s 13 lines as a dict, each value read as JSON reads it (8.5 a float, 20 an int, true a bool)."""
    out = {}
    for line in STORED_749.split("\n"):
        k, v = line.strip().split(": ", 1)
        out[k] = json.loads(v)
    return out


def _edits() -> list[tuple[str, str]]:
    """749 item 2(c)'s seven edits as (date, field), oldest first, as the addendum prints them."""
    return [(ln.strip().split(": ", 1)[0], ln.strip().split(": ", 1)[1].split(",", 1)[0])
            for ln in EDITS_749.split("\n")]


def test_the_candidate_sits_after_lane_where_v22s_does():
    e, v22 = _entry(), _entries()[0]
    assert list(v22).index("candidate") == list(v22).index("lane") + 1
    assert list(e).index("candidate") == list(e).index("lane") + 1
    assert isinstance(e["candidate"], str) and "\n" not in e["candidate"] and e["candidate"].isascii()
    assert e["candidate"].startswith("mlb_pythag_negbin v2: the model_versions row of model_family mlb_pythag_negbin ")


def test_749s_lines_build_its_canonical_json_and_its_sha256():
    """749 item 2(b): "DEV 2: build it from these lines and check that sha256 before it enters #1333's candidate
    text". One object, keys sorted, separators a comma and a colon with no space, ASCII; 302 bytes."""
    stored = _stored()
    assert len(stored) == 13
    canon = json.dumps(stored, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    assert len(canon) == 302
    assert hashlib.sha256(canon).hexdigest() == SHA_749


def test_the_candidate_names_the_stored_configuration_by_that_sha256():
    """744 item 3(e): "names the stored configuration by the sha256 of its canonical JSON". The object hashed is
    baseball_config (749 item 2(b)), by 2(b)'s canonical rule; where the read was made and what the row holds, 2(a)."""
    cand = _entry()["candidate"]
    assert cand.count(SHA_749) == 1
    assert ("baseball_config's canonical JSON (one object, keys sorted, separators a comma and a colon with no space, "
            "ASCII) is 302 bytes, sha256 " + SHA_749 + ". ") in cand
    assert ("(ARCHITECT 2026-12-22 07:51 ET, addendum 749 item 2, read on the laptop's file and on the host's copy of "
            "2026-12-21 09:30Z) is one and the same on both machines") in cand
    assert "baseball_config (13 keys), manual_config_edits (7 entries) and trained_on_games" in cand
    assert "at status production, made 2026-05-18" in cand                              # 744 3(b); 749 2(a)


def test_the_candidates_code_cites_hold():
    """The text's two cites into the code, read where they live: the version string is minted at runtime, and the live
    path builds BaseballConfig from the stored keys alone, so an unstored field takes the code's default (749 2(e))."""
    cand = _entry()["candidate"]
    assert "minted at runtime (training._next_version_string)" in cand
    assert callable(training._next_version_string)
    assert ("the live path builds BaseballConfig(**baseball_config) (src/walters/training.py "
            "_generate_predictions_mlb)") in cand
    live = inspect.getsource(training._generate_predictions_mlb)
    assert 'BaseballConfig(**params.get("baseball_config", {}))' in live
    assert "(src/walters/training.py MODEL_FAMILIES) at status production" in cand


def test_the_candidate_says_which_fields_are_stored_and_which_are_the_codes():
    """749 item 2(e). The two lists are 749's and together are BaseballConfig's fields, each once: a field added to the
    code would be a default the text does not name, and fails here."""
    cand = _entry()["candidate"]
    stored = sorted(_stored())
    fields = [f.name for f in dataclasses.fields(BaseballConfig)]
    assert sorted(stored + list(CODE_749)) == sorted(fields) == sorted(BaseballConfig().as_dict())
    assert not set(stored) & set(CODE_749)
    assert "Stored, the 13 keys: " + ", ".join(stored) + ". " in cand
    assert ("Not stored, the code's defaults (BaseballConfig, src/models/baseball.py), 7 fields: "
            + ", ".join(CODE_749) + "; ") in cand
    assert ("a default that moved would change v2 with no row touched, and the freeze of 744 item 4(f) covers them "
            "(749 item 2(e))") in cand


def test_the_candidate_lists_the_seven_hand_edits_by_date_and_field_oldest_first():
    """744 item 3(e) and 749 item 2(d): by date and field, as the row records them, oldest first. Their fields are
    stored keys, each set by hand."""
    cand = _entry()["candidate"]
    edits = _edits()
    assert len(edits) == 7 and [d for d, _ in edits] == sorted(d for d, _ in edits)
    assert {f for _, f in edits} <= set(_stored())
    assert "; ".join(f"{d} {f}" for d, f in edits) + ". " in cand
    assert "each by set-config or set-home-boost (749 item 2(c))" in cand
    assert ("priced under eight configurations, and none of the seven changes went through a gate (749 item 2(d))"
            in cand)
    # 749 item 2(d): "744 item 5(d) stands and gains this: [...] no page, tally or receipt calls the 2026 record one
    # model's. Nothing is re-priced, re-graded or relabelled."
    assert cand.endswith("no page, tally or receipt calls the 2026 record one model's (749 item 2(d), which 744 item "
                         "5(d) gains), and no 2026 row is re-priced, re-graded or relabelled (744 item 5(d)).")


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


# ---- (4) the coverage tile, keyed by family (746 item 2(b)) ----------------------------------------------------------
# ARCHITECT 2026-12-21 14:44 ET, addendum 746 item 2(b), verbatim: "THE COVERAGE TILE's MATCH ON A BARE VERSION: pass
# the family, in #1333, with a test. A version string is not unique across families, and this entry is what makes "v2"
# a registry key." coverage_map.model_status passes the closing family to registry.uncertified_live; an entry with no
# family recorded still withholds under any family (law 4, the conservative direction).

@pytest.fixture
def tile(tmp_path, monkeypatch):
    """The tracked roadmap and registry as the tile reads them, with no host setting in play (nhl-daily's season gate
    is chains.py's date)."""
    monkeypatch.setattr(c, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(c, "_DOTENV_CACHE", {})
    monkeypatch.delenv("SP_NHL_ACTIVE_FROM", raising=False)
    lanes, entries, unread = cm.read_ledgers()
    assert unread is None and EID in entries
    return lanes, entries


def _bare(monkeypatch):
    """The tile's read before 746 item 2(b): uncertified_live with the family dropped (the bare version match)."""
    was = reg.uncertified_live
    monkeypatch.setattr(reg, "uncertified_live", lambda mv, entries, family=None: was(mv, entries))


def test_mlb_at_v2_is_held_by_mlb_v2(tile):
    lanes, entries = tile
    got = cm.model_status("MLB", lanes, entries, PROD, day=DAY)
    assert (got["status"], got["label"], got["held"]) == ("MARKET-ONLY", "MARKET-ONLY", EID)
    assert got["from"].startswith(f"closing family MLB, but production mlb_pythag_negbin v2, and registry {EID} reads "
                                  f"it {CERT_744}; registry {EID}: v2 uncertified, market-only; "), got["from"]
    assert reg.uncertified_live("v2", entries.values(), family="MLB")["id"] == EID


def test_a_soccer_production_row_at_v2_reads_live_and_is_not_held_by_mlb_v2(tile, monkeypatch):
    """The case 746 item 2(b) names: a SOCCER production row resolving to "v2" is no MLB model. With the family it reads
    LIVE; the bare match read it MARKET-ONLY, held by mlb-v2."""
    lanes, entries = tile
    prod = {**PROD, ("soccer", "soccer_elo_poisson"): ["v2"]}
    got = cm.model_status("PL", lanes, entries, prod, day=DAY)
    assert got == {"status": "LIVE", "label": "LIVE", "from": "closing family SOCCER; production soccer_elo_poisson v2",
                   "shadow": None, "held": None}
    assert reg.uncertified_live("v2", entries.values(), family="SOCCER") is None
    _bare(monkeypatch)                                            # what the tile read before 746 item 2(b)
    was = cm.model_status("PL", lanes, entries, prod, day=DAY)
    assert (was["status"], was["held"]) == ("MARKET-ONLY", EID)


def test_the_nfl_tile_reads_as_on_main(tile, monkeypatch):
    """NFL is held by nfl-elo-v1 (its family "NFL", the closing family) exactly as main's tile read it: main's registry
    (this one without mlb-v2) under the bare match gives the same dict as the tracked one under the family."""
    lanes, entries = tile
    assert entries["nfl-elo-v1"]["family"] == "NFL"
    got = cm.model_status("NFL", lanes, entries, PROD, day=DAY)
    assert got == NFL_TILE, got
    main = {k: v for k, v in entries.items() if k != EID}
    _bare(monkeypatch)
    assert cm.model_status("NFL", lanes, main, PROD, day=DAY) == got


def test_on_the_tracked_files_the_family_moves_no_tile(tile, monkeypatch):
    """On the tracked roadmap and registry and the two production rows the predict path resolves (MLB v2, PL v22), every
    competition reads the same with the family as with the bare match: only an entry of another family naming the
    same version is told apart, and the tracked registry holds none."""
    lanes, entries = tile
    codes = ("PL", "MLB", "NFL", "NHL", "UNL", "NCAA", "PD", "CL")
    got = {code: cm.model_status(code, lanes, entries, PROD, day=DAY) for code in codes}
    _bare(monkeypatch)
    assert {code: cm.model_status(code, lanes, entries, PROD, day=DAY) for code in codes} == got
    assert (got["PL"]["status"], got["MLB"]["held"], got["NFL"]["held"]) == ("LIVE", EID, "nfl-elo-v1")


@pytest.mark.parametrize("fam, code, prod", [
    ("SOCCER", "PL", {("soccer", "soccer_elo_poisson"): ["v2"]}),
    ("MLB", "MLB", {("mlb", "mlb_pythag_negbin"): ["v2"]}),
])
def test_an_uncertified_entry_with_no_family_still_withholds(fam, code, prod):
    """Law 4, the docstring's conservative direction: an UNCERTIFIED entry naming the version whose family is not
    recorded (registry.declare writes none) withholds under every family; one recorded under another family does not."""
    unfamilied = {"id": "x-hold", "status": "closed", "model_version": "v2", "certification": "UNCERTIFIED — fixture"}
    got = cm.model_status(code, [], {"x-hold": unfamilied}, prod, day=DAY)
    assert (got["status"], got["held"]) == ("MARKET-ONLY", "x-hold"), got
    got = cm.model_status(code, [], {"x-hold": {**unfamilied, "family": "NFL"}}, prod, day=DAY)
    assert (got["status"], got["held"]) == ("LIVE", None), got
    got = cm.model_status(code, [], {"x-hold": {**unfamilied, "family": fam}}, prod, day=DAY)
    assert (got["status"], got["held"]) == ("MARKET-ONLY", "x-hold"), got


def test_an_nfl_entry_with_no_family_still_holds_the_nfl_model():
    """The coverage tests' NFL_HELD fixture (no `family`, as the entry stood before the records PR of 298) still
    withholds predict-nfl's nfl_elo_v1 once the family is passed."""
    held = {"id": "nfl-elo-v1", "status": "confirming", "model_version": "nfl_elo_v1",
            "certification": "UNCERTIFIED — shadow, confirmation window (addendum 214 item 3)"}
    got = cm.model_status("NFL", [], {held["id"]: held}, {}, day=DAY)
    assert (got["status"], got["held"]) == ("MARKET-ONLY", "nfl-elo-v1"), got
