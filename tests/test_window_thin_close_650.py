"""THE WINDOW CARD'S LABEL FOR A ROW THE THIN-CLOSE RULE TURNED (ARCHITECT 2026-12-04, addendum 650 item 1(f); dated by
767 item 6).

767 item 6, in part: "650 item 1(f)'s second small PR, the Cockpit's tag and count and the window card's label for a row
the rule turned ... until it lands a turned row reads as a PASS, which it is." The window card is window_24h.json
(src/walters/window.py), and its pager (deploy/hosting/sp_window_page.py) prints each row's Desk call through
_call_text, where 473 item 3(c) put "PASS market-only". A PASS of pass_kind thin_close now reads "PASS thin-close"; every
other kind prints as before. 650 item 1(h): "THE PHONE PAGE is unchanged" (the closing run's page, deploy/hosting/
closing.py; not touched here). The Cockpit's tag and count are pinned in tests/test_cockpit_thin_close_650.py.

Pins: (1) _call_text labels the Desk's kind (desk_policy.THIN_CLOSE_KIND) and no other kind changes; (2) a call the rule
turned reads "call changed: PLAY 1u -> PASS thin-close" (and from a LADDER the same way); the digest counts it as no Desk
call; (3) end to end, the Desk's export on disk -> window.canonical_models -> the card's row -> the pager: "PASS
thin-close" with the switch set ON here, the file's PLAY with it OFF (never the shipped default). Synthetic rows only
(no database, no network, no provider payload).
"""
import json
import sys
from pathlib import Path

from src.walters import desk_policy as dp
from src.walters import window
from tests.test_1102_stale_price_rule import ABSENT, soccer_play
from tests.test_1102_stale_price_rule import annotate as _annotate
from tests.test_650_thin_close_rule import books

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy" / "hosting"))
import sp_window_page as page  # noqa: E402

G = {"utc_date": "2081-06-07T19:30:00", "competition": "PL", "home": "Homeplay", "away": "Visitors",
     "engine": "model_edge", "pick": "HOME", "prob": 0.55, "tier": "lean", "certification": "certified",
     "ref_p": 0.48, "desk_edge": 7.0, "quarantine": False, "venue_flag": None}


def test_a_thin_close_pass_reads_pass_thin_close_and_the_other_kinds_are_as_before():
    assert page._call_text({"call": "PASS", "pass_kind": dp.THIN_CLOSE_KIND}) == "PASS thin-close"
    assert page._call_text({"call": "PASS", "pass_kind": "market_only"}) == "PASS market-only"
    assert page._call_text({"call": "PASS", "pass_kind": "noref"}) == "PASS no-ref"
    assert page._call_text({"call": "PASS", "pass_kind": "floor"}) == "PASS floor"
    for kind in (dp.STALE_PRICE_KIND, "exec_non_positive", "host_fence", None):
        assert page._call_text({"call": "PASS", "pass_kind": kind}) == "PASS", kind
    assert page._call_text({"call": "PLAY", "units": 1, "pass_kind": None}) == "PLAY 1u"


def test_a_turned_call_reads_call_changed_to_pass_thin_close():
    g = dict(G, call="PASS", units=0, pass_kind=dp.THIN_CLOSE_KIND)
    d = page.line({"cls": "call", "id": "x", "g": g, "was": {"call": "PLAY", "units": 1, "pass_kind": None}})
    first, second = d.split("\n")
    assert first == page.row_text(g) and "PASS thin-close" in first
    assert second == "  ↳ call changed: PLAY 1u -> PASS thin-close"
    d = page.line({"cls": "call", "id": "x", "g": g, "was": {"call": "LADDER", "units": 0.5, "pass_kind": None}})
    assert d.split("\n")[1] == "  ↳ call changed: LADDER 0.5u -> PASS thin-close"


def test_the_digest_counts_a_turned_row_as_no_desk_call():
    games = {"1": dict(G, call="PASS", units=0, pass_kind=dp.THIN_CLOSE_KIND),
             "2": dict(G, utc_date="2081-06-07T21:00:00", call="PLAY", units=1, pass_kind=None)}
    head, *rows = page.digest(games).split("\n")
    assert "2 with a model, 1 Desk call(s)," in head
    assert "PLAY 1u" in rows[0] and "PASS thin-close" in rows[1]             # calls first, as before


def _pager_row(tmp_path, monkeypatch, on):
    """The Desk annotates a soccer PLAY on two complete books with the switch set as asked; the export is written to
    disk; the card's row is built from window.canonical_models (the model block, its desk copied from the export) in
    the shape of tests/test_desk_host_fence.py; the pager prints it."""
    monkeypatch.setitem(dp.THIN_CLOSE_RULE, "on", on)
    r = books(soccer_play(), 2)
    r["prediction"].update(top_pick="home_win", top_pick_prob=0.55)          # as an export row carries its pick
    doc = _annotate([r], "soccer", ABSENT)
    doc["exported_at"] = "2026-12-01T17:05:00"
    d = tmp_path / ("on" if on else "off")
    d.mkdir()
    (d / "soccer_PL_2026-12-01_to_2026-12-08.json").write_text(json.dumps(doc))
    (p,) = doc["predictions"]
    m = window.canonical_models(d)[p["match_id"]]
    card_row = {"match_id": p["match_id"], "home_team": p["home_team"], "away_team": p["away_team"],
                "home_short": "HOM", "away_short": "VIS", "sport": "soccer", "competition": "PL",
                "utc_date": p["utc_date"], "status": "scheduled",
                "market": {"fair_prob": p["market"]["fair_prob"]}, "kalshi": None, "tier": m["tier"],
                "quarantine": False, "venue_flag": None, "edge_pp": 7.0, "engine": "model_edge",
                "model": {**m, "certification": "certified"}}
    g = page.snapshot({"fixtures": [card_row]})[str(p["match_id"])]
    return m["desk"], g, page.row_text(g)


def test_the_window_card_carries_the_turned_call_and_the_pager_labels_it(tmp_path, monkeypatch):
    desk, g, text = _pager_row(tmp_path, monkeypatch, True)
    assert (desk["call"], desk["units"], desk["pass_kind"]) == ("PASS", 0, dp.THIN_CLOSE_KIND)   # copied, not decided
    assert (g["call"], g["pass_kind"]) == ("PASS", dp.THIN_CLOSE_KIND)
    assert "PASS thin-close" in text and "PLAY" not in text
    assert len(text) <= 100                                                  # the phone's line width (docstring)


def test_with_the_switch_off_the_pager_prints_the_files_play(tmp_path, monkeypatch):
    desk, g, text = _pager_row(tmp_path, monkeypatch, False)
    assert desk["call"] == "PLAY" and desk["pass_kind"] is None
    assert f"PLAY {desk['units']:g}u" in text and "thin-close" not in text
