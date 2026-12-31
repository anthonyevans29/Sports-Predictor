"""THE COCKPIT'S THIN-CLOSE TAG AND COUNT (ARCHITECT 2026-12-04, addendum 650 item 1(f); dated by 767 item 6).

650 item 1(f), in part: "The Cockpit's tag and count and the window card's label follow as a second small PR." 767 item
6, in part: "650 item 1(f)'s second small PR, the Cockpit's tag and count and the window card's label for a row the rule
turned ... The tag that carries the switch does not wait for it: until it lands a turned row reads as a PASS, which it
is." The window card's label is pinned in tests/test_window_thin_close_650.py.

The precedent is 305's kind (309 item 5(b): "`passKindTag` labels `exec_non_positive` ("exec ≤ 0"); `passSummary` counts
the kind on its own"; tests/test_cockpit_exec_non_positive_305.py). Pins: (1) passKindTag labels thin_close "thin close"
and every other kind as before; (2) passSummary counts thin_close rows on their own, never under "other", and policy()
counts the file's pass kind into that count; (3) end to end, a soccer PLAY the Desk turned (the switch set ON here,
whatever its shipped value) renders as the file's PASS with the tag, "—" for its edge and units, the ruled reason, no
order and no value shadow, and is counted as a thin close; with the switch OFF the same row is the file's PLAY. The
Cockpit counts no books and computes no PASS itself: it renders the Desk's file. Synthetic rows only (no database, no
network, no provider payload).
"""
import html as htmllib
import json
import re

from src.walters import desk_policy as dp
from tests.test_1102_stale_price_rule import ABSENT, soccer_play
from tests.test_1102_stale_price_rule import annotate as _annotate
from tests.test_650_thin_close_rule import books
from tests.test_cockpit_exec_non_positive_305 import NODE, _cockpit, _fn, _node
from tests.test_cockpit_withheld_row_647 import PLAY_ROW, _page
from tests.test_cockpit_withheld_row_647 import _node as _node_js

TAG = '<span class="passkind">thin close</span>'


def test_the_page_names_the_desks_kind():
    """The page's literal is the Desk's kind (desk_policy.THIN_CLOSE_KIND), in the tag and in the count."""
    html = _cockpit()
    assert f':k==="{dp.THIN_CLOSE_KIND}"?\'{TAG}\'' in _fn(html, "passKindTag")
    assert f'else if(passKind==="{dp.THIN_CLOSE_KIND}")passThinClose++;' in _fn(html, "policy")


@NODE
def test_pass_kind_tag_labels_thin_close(tmp_path):
    html = _cockpit()
    kinds = [dp.THIN_CLOSE_KIND, "exec_non_positive", "noref", "floor", "started", "shadow_league",
             "kalshi_only_suspended", "kickoff_clock", "market_only", None, "something_new", dp.STALE_PRICE_KIND]
    out = _node(tmp_path, _fn(html, "passKindTag"), f"console.log(JSON.stringify({json.dumps(kinds)}.map(passKindTag)));")
    assert out[0] == TAG
    assert out[1:] == ['<span class="passkind">exec ≤ 0</span>', '<span class="passkind">no reference</span>',
                       '<span class="passkind">below floor</span>', '<span class="passkind">started</span>',
                       '<span class="passkind">shadow league</span>',
                       '<span class="passkind">kalshi-only suspended</span>',
                       '<span class="passkind">kickoff disputed</span>',
                       '<span class="passkind">market-only · uncertified</span>', "", "", ""]


@NODE
def test_pass_summary_counts_thin_close_on_its_own(tmp_path):
    html = _cockpit()
    z = dict(passes=0, passNoRef=0, passFloor=0, passStarted=0, passShadow=0, passKoSusp=0, passMktOnly=0,
             passExecNonPos=0, passThinClose=0)
    no_key = {k: v for k, v in z.items() if k != "passThinClose"}      # a caller that passes no thin-close count
    cases = [{**z, "passes": 1, "passThinClose": 1},
             {**z, "passes": 5, "passNoRef": 1, "passExecNonPos": 1, "passThinClose": 2},
             {**z, "passes": 4, "passNoRef": 1, "passThinClose": 2},
             {**no_key, "passes": 3, "passNoRef": 1, "passExecNonPos": 1},
             {**z, "passes": 3, "passNoRef": 3}]
    out = _node(tmp_path, _fn(html, "passSummary"), f"console.log(JSON.stringify({json.dumps(cases)}.map(passSummary)));")
    assert out == [" (0 no reference · 0 below floor · 1 thin close)",
                   " (1 no reference · 0 below floor · 1 exec ≤ 0 · 2 thin close · 1 other)",
                   " (1 no reference · 0 below floor · 2 thin close · 1 other)",
                   " (1 no reference · 0 below floor · 1 exec ≤ 0 · 1 other)",
                   " (3 no reference · 0 below floor)"]


def test_policy_counts_the_files_thin_close_kind_into_its_own_count():
    pol = _fn(_cockpit(), "policy")
    assert 'else if(passKind==="thin_close")passThinClose++;' in pol
    assert "passThinClose=0" in pol
    assert ("passSummary({passes,passNoRef,passFloor,passStarted,passShadow,passKoSusp,passMktOnly,passExecNonPos,"
            "passThinClose},mktOnlyBy)") in pol   # addendum 744 item 2 (#1332): the market-only count by sport beside it


def _row(monkeypatch, on):
    """A soccer PLAY on two complete books, annotated by the Desk with the switch set as asked (never its default), as
    the page holds it: normalize copies the file's desk block to fileDesk unchanged (`fileDesk:p.desk`), so the row is
    647's normalized model row (tests/test_cockpit_withheld_row_647.py PLAY_ROW) carrying the Desk's own block."""
    monkeypatch.setitem(dp.THIN_CLOSE_RULE, "on", on)
    doc = _annotate([books(soccer_play(), 2)], "soccer", ABSENT)
    (p,) = doc["predictions"]
    return {**PLAY_ROW, "fileDesk": p["desk"]}, p["desk"]


def test_normalize_hands_the_page_the_files_desk_block_unchanged():
    assert "tier:pr.tier||null,fileDesk:p.desk||null," in _fn(_cockpit(), "normalize")


@NODE
def test_a_row_the_rule_turned_renders_as_the_files_tagged_pass(tmp_path, monkeypatch):
    row, desk = _row(monkeypatch, True)
    reason = dp.THIN_CLOSE_REASON.format(2)
    assert (desk["call"], desk["pass_kind"], desk["reason"]) == ("PASS", dp.THIN_CLOSE_KIND, reason)   # the Desk's
    js = _page(_cockpit()) + f"""
rows=[{json.dumps(row)}];
policy();
console.log(JSON.stringify({{table:$("slate").querySelector("tbody").kids.map(t=>t.innerHTML),
  cls:$("slate").querySelector("tbody").kids.map(t=>t.className), summary:$("summary").textContent,
  calls:deskCalls.map(c=>[c.call,c.units,c.passKind,c.shadowUnits]), value:deskValue.length}}));"""
    out = _node_js(tmp_path, js)
    (tr,) = out["table"]
    cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
    assert len(cells) == 8
    assert cells[4] == "—"                                               # no edge: a no-call kind writes edge_pp null
    assert cells[5] == "PASS" + TAG                                      # the file's call, its tag, no order line
    assert cells[6] == "—"                                               # no units
    assert cells[7] == htmllib.escape(reason)                            # the ruled reason, from the file
    assert out["cls"] == [""]                                            # not greyed, as exec ≤ 0 is not
    assert out["summary"] == "TEST · 1 rows → 0 play · 0 ladder · 1 pass (0 no reference · 0 below floor · 1 thin close)"
    assert out["calls"] == [["PASS", 0, dp.THIN_CLOSE_KIND, 0]]          # a PASS with no shadow units: never claimed
    assert out["value"] == 0                                             # no value shadow row


@NODE
def test_with_the_switch_off_the_same_row_is_the_files_play(tmp_path, monkeypatch):
    row, desk = _row(monkeypatch, False)
    assert desk["call"] == "PLAY" and desk["pass_kind"] is None
    js = _page(_cockpit()) + f"""
rows=[{json.dumps(row)}];
policy();
console.log(JSON.stringify({{table:$("slate").querySelector("tbody").kids.map(t=>t.innerHTML),
  summary:$("summary").textContent}}));"""
    out = _node_js(tmp_path, js)
    tr = out["table"][0]                                                 # the call's row (a value shadow row may follow)
    cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
    assert cells[5].startswith("PLAY") and "thin close" not in "".join(out["table"])
    assert out["summary"].startswith("TEST · 1 rows → 1 play · 0 ladder · 0 pass")
