"""THE COCKPIT'S WITHHELD ROW (ARCHITECT 2026-12-04, addendum 647 item 2(9), on #1237's export).

Item 2(9), verbatim: "ONE SMALL PR on tools/cockpit.html and its tests, a reviewable head by Tue 2026-12-15 12:00 ET: a
row that carries prediction_withheld keeps its place in the Desk table as a PASS with the reason, is counted in the PASS
count, and renders its null price safely; nothing else changes."

The export (src/walters/export.py) withholds a disputed row's prediction and writes `prediction_withheld`; annotate gives it
desk_policy.withheld_block (PASS, no pick, no model price, the reason). Run in node on the page's own functions
(normalize, policy, renderVenue, perGameAudit): (1) normalize keeps such a row WITH its desk block, and skips it as
before without one; (2) policy() renders it in the Desk table as a PASS with the reason and "—" for its pick and price,
counts it in the PASS count, and marks its tr; (3) it never enters deskCalls (claims, the log, audits) or the venue
table; a slate of withheld rows alone sends no per-game audit and enables no Audit or Log control. Pinned on the page's
source (anonymous listeners and the loader, which the harness cannot run alone): the card view, the ask and slate-audit
prompts skip it (the slate audit's tr filter is also run here on the policy() table), and a file carrying it is not
refused (F1c reads its desk block). Every value here is synthetic; no provider payload, no data/ file.
"""
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone

import pytest

from src.walters import desk_policy as dp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def _cockpit():
    return open(os.path.join(ROOT, "tools", "cockpit.html"), encoding="utf-8").read()


def _fn(html, name):
    """The top-level function `name`, whole: from its line to the brace that closes its body (braces counted)."""
    m = re.search(r"^(?:async )?function " + name + r"\(", html, re.M)
    assert m, name
    i, depth = html.index("{", m.end()), 0
    for j in range(i, len(html)):
        depth += {"{": 1, "}": -1}.get(html[j], 0)
        if depth == 0:
            return html[m.start():j + 1]
    raise AssertionError(name)


def _const(html, name):
    m = re.search(r"^const " + name + r"=.*?;", html, re.M)
    assert m, name
    return m.group(0)


def _node(tmp_path, js):
    f = tmp_path / "w.js"
    f.write_text(js, encoding="utf-8")
    return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True,
                                     encoding="utf-8").stdout)


NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
NOW_MS = (NOW - datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds() * 1000


def _withheld_row(home, away, mark="reversed", desk=True):
    """A row as the export writes it when it withholds the prediction (export.py), annotated as annotate does."""
    row = {"match_id": 9001, "home_team": home, "away_team": away, "utc_date": "2030-01-05T15:00:00Z",
           "competition": "PL", "prediction": None, "prediction_withheld": mark,
           "prediction_reason": dp.VENUE_UNCONFIRMED_REASON, "market": {"bookmaker_count": 6}, "input_quality": {}}
    if desk:
        row["desk"] = dp.withheld_block("SOCCER", NOW_MS)
    return row


# A model row as normalize leaves it (a PLAY), built here directly so the harness needs none of the price helpers.
PLAY_ROW = {"game": "Away FC @ Home FC", "home": "Home FC", "away": "Away FC", "match_id": 9002, "pick": "HOME",
            "prob": 0.612, "mkt": 0.55, "sport": "SOCCER", "utc": "2030-01-05T17:30:00Z", "qbs": [], "marketOnly": False,
            "fileDesk": {"engine": "model_edge", "call": "PLAY", "cls": "play", "units": 1, "edge_pp": 6.2,
                         "pass_kind": None, "tags": [], "reasons": [], "market_ref": 0.55, "reference": "books",
                         "exec": None, "order": None, "value_shadow": None,
                         "venue": {"eligible": False, "reason": "no kalshi quote", "kind": "noref"}}}

# A DOM small enough for policy() and renderVenue(): elements keep their innerHTML, a table's tbody keeps its rows,
# and a row's cells are read back from its markup (the correlation note reads children[5]).
DOM = r"""
function mkEl(tag){ const e={tag,_html:"",className:"",hidden:true,textContent:"",disabled:false,kids:[],dataset:{},
  set innerHTML(v){this._html=v;this.kids=[];}, get innerHTML(){return this._html;},
  appendChild(c){this.kids.push(c);},
  get children(){return this._html.split(/<td/).slice(1).map(s=>({dataset:{},
    textContent:s.replace(/^[^>]*>/,"").replace(/<\/td>[\s\S]*$/,"").replace(/<[^>]+>/g,"")}));},
  get classList(){const self=this;return {contains:c=>self.className.split(" ").includes(c)};},
  querySelector(){return this._tbody||(this._tbody=mkEl("tbody"));},
  querySelectorAll(){return this._tbody?this._tbody.kids:[];}};
  return e; }
const els={}; function $(id){return els[id]||(els[id]=mkEl(id));}
const document={createElement:mkEl};
function renderProgress(){} function deskSourceNote(){return "";} function buildParlays(){}
let gameReads={}, prompts=[]; function rowQuar(){return false;} function renderCard(){}
async function fakeSample(p){prompts.push(p); return {text:"{}"};}
"""

HELPERS = ("esc", "sideName", "utcMs", "hm", "koLine", "passKindTag", "orderHTML", "execHTMLFrom", "koHoldHTML",
           "mktOnlyHoldHTML", "rerunHint", "fileCall", "fileValue", "fileVenue", "passSummary", "hasUnwithheldRows", "policy",
           "renderVenue", "normalize", "perGameAudit")


def _page(html):
    return "\n".join([DOM, "let rows=[], sportLabel=\"TEST\", sampleNS=null;",
                      "let deskCalls=[], deskParlays=[], deskVenue=[], deskValue=[];",
                      *(_const(html, c) for c in ("VENUE", "VALUE", "K2", "PASSCLASS")),
                      *(_fn(html, f) for f in HELPERS)])


def _doc(*preds):
    return {"sport": "soccer", "rehearsal": False, "exported_at": "2026-12-04T12:00:00Z",
            "desk_meta": {"as_of": "2026-12-04T12:00:00Z", "policy_version": "v1.2"}, "predictions": list(preds)}


@NODE
def test_normalize_keeps_a_withheld_row_with_its_desk_block_and_skips_one_without(tmp_path):
    doc = _doc(_withheld_row("Home FC", "Away FC"), _withheld_row("Other Home", "Other Away", "mismatch", desk=False),
               {"match_id": 9003, "home_team": "X", "away_team": "Y", "prediction": None,
                "desk": dp.withheld_block("SOCCER", NOW_MS)})        # no mark: a probless row stays skipped as before
    out = _node(tmp_path, _page(_cockpit()) + f"\nconsole.log(JSON.stringify(normalize({json.dumps(doc)})));")
    assert len(out) == 1
    (r,) = out
    assert r["withheld"] == "reversed" and r["match_id"] == 9001
    assert r["pick"] is None and r["prob"] is None and r["mkt"] is None
    assert r["fileDesk"] == dp.withheld_block("SOCCER", NOW_MS)
    assert r["sport"] == "SOCCER" and r["game"] == "Away FC @ Home FC" and r["live"] is True
    assert not r.get("marketOnly")                                     # the Desk table's loop does not skip it
    # F1c (#191): the loader refuses a file when any of its rows has no desk block; this one has its block
    assert "if(rr.some(r=>!r.fileDesk)){ refusedFiles.push(f.name); continue; }" in _cockpit()


@NODE
def test_policy_renders_the_withheld_row_as_a_counted_pass_with_its_reason(tmp_path):
    html = _cockpit()
    doc = _doc(_withheld_row("Home FC", "Away FC"))
    # the slate audit's own table expression, lifted from its listener and run on the table policy() built
    m = re.search(r'const table=(Array\.from\(\$\("slate"\)\.querySelectorAll\("tbody tr"\)\)\.filter\(tr=>!tr\.dataset\.withheld\))', html)
    assert m
    audit_table = m.group(1)
    js = _page(html) + f"""
rows=normalize({json.dumps(doc)}).concat([{json.dumps(PLAY_ROW)}]);
policy();
console.log(JSON.stringify({{table:$("slate").querySelector("tbody").kids.map(t=>t.innerHTML),
  summary:$("summary").textContent, calls:deskCalls.map(c=>[c.r.match_id,c.call]),
  venue:$("venueTable").querySelector("tbody").kids.length, venueIds:deskVenue.map(x=>x.r.match_id),
  venueHidden:$("venueCard").hidden, marks:$("slate").querySelector("tbody").kids.map(t=>t.dataset.withheld||null),
  auditTable:{audit_table}.length}}));"""
    out = _node(tmp_path, js)
    w, play = out["table"]
    cells = re.findall(r"<td[^>]*>(.*?)</td>", w, re.S)
    assert len(cells) == 8
    assert cells[1] == "—" and cells[2] == "—" and cells[3] == "—" and cells[4] == "—"   # pick, model, market, edge
    assert cells[5] == "PASS" and cells[6] == "—"                      # the file's call; no units
    assert cells[7] == dp.VENUE_UNCONFIRMED_REASON.replace("'", "&#39;")
    assert "null" not in w and "NaN" not in w and "undefined" not in w
    assert "PLAY" in play and "0.612" in play
    # counted in the PASS count: one play, one pass; the withheld kind has no tag of its own, so it reads "other"
    assert out["summary"] == "TEST · 2 rows → 1 play · 0 ladder · 1 pass (0 no reference · 0 below floor · 1 other)"
    # never a call: no claim, no log entry, no audit line, no parlay leg
    assert out["calls"] == [[9002, "PLAY"]]
    # the venue table is the model row's alone
    assert out["venue"] == 1 and out["venueIds"] == [9002] and out["venueHidden"] is False
    # the withheld tr is marked, and the slate audit's table reads the priced row's tr alone
    assert out["marks"] == ["1", None] and out["auditTable"] == 1


@NODE
def test_a_slate_of_withheld_rows_alone_renders_and_hides_the_venue_card(tmp_path):
    html = _cockpit()
    doc = _doc(_withheld_row("Home FC", "Away FC"), _withheld_row("B Home", "B Away", "mismatch"))
    js = _page(html) + f"""
rows=normalize({json.dumps(doc)}); policy();
console.log(JSON.stringify({{n:$("slate").querySelector("tbody").kids.length, summary:$("summary").textContent,
  calls:deskCalls.length, venue:$("venueTable").querySelector("tbody").kids.length, venueHidden:$("venueCard").hidden}}));"""
    out = _node(tmp_path, js)
    assert out == {"n": 2, "summary": "TEST · 2 rows → 0 play · 0 ladder · 2 pass (0 no reference · 0 below floor · 2 other)",
                   "calls": 0, "venue": 0, "venueHidden": True}


@NODE
def test_a_slate_of_withheld_rows_alone_sends_no_audit_and_enables_no_control(tmp_path):
    """As before, when such a file loaded no row: no per-game audit goes to Claude, Audit stays hidden, Log disabled.
    With one priced row beside it, the audit goes out and names only the priced game (its index the row's own)."""
    html = _cockpit()
    alone = _doc(_withheld_row("Home FC", "Away FC"))
    js = _page(html) + f"""
sampleNS=fakeSample;
(async()=>{{
  rows=normalize({json.dumps(alone)}); policy(); await new Promise(r=>setTimeout(r,0));
  const a={{prompts:prompts.length, auditHidden:$("auditBtn").hidden, logDisabled:$("logBtn").disabled}};
  prompts=[]; $("auditBtn").hidden=true;
  rows=normalize({json.dumps(alone)}).concat([{json.dumps(PLAY_ROW)}]); policy(); await new Promise(r=>setTimeout(r,0));
  const b={{prompts:prompts.length, auditHidden:$("auditBtn").hidden, logDisabled:$("logBtn").disabled,
    games:prompts.map(p=>p.split("\\n").filter(l=>/^\\d+\\|/.test(l)))}};
  console.log(JSON.stringify([a,b]));
}})();"""
    a, b = _node(tmp_path, js)
    assert a == {"prompts": 0, "auditHidden": True, "logDisabled": True}
    assert b["prompts"] == 1 and b["auditHidden"] is False and b["logDisabled"] is False
    assert b["games"] == [["1|SOCCER|Away FC @ Home FC|pick HOME 61.2% vs mkt 55.0%"]]


def test_every_other_view_skips_a_withheld_row():
    """The card view, the per-game audit, the ask box and the audit prompt read r.prob/r.pick; each skips the row."""
    html = _cockpit()
    assert "rows.forEach(r=>{if(r.withheld)return; (bySport[r.sport]=bySport[r.sport]||[]).push(r);});" in \
        _fn(html, "renderCard")
    assert "rows.map((r,i)=>r.withheld?null:`${i}|" in _fn(html, "perGameAudit")
    assert ".filter(Boolean).join(\"\\n\");" in _fn(html, "perGameAudit")   # the index stays the row's own
    assert "const ctx=rows.filter(r=>!r.withheld).map(" in html
    assert "const iqLines=rows.filter(r=>!r.withheld).map(" in html
    # the slate audit reads the Desk table's text: the withheld row's tr is marked and filtered out
    assert 'if(r.withheld) tr.dataset.withheld="1";' in _fn(html, "policy")
    assert 'querySelectorAll("tbody tr")).filter(tr=>!tr.dataset.withheld)' in html
    # no audit, ask or control on a slate with no priced row (each guard reads hasUnwithheldRows, never rows.length)
    assert _fn(html, "hasUnwithheldRows") == "function hasUnwithheldRows(){ return rows.some(r=>!r.withheld); }"
    assert html.count("if(!sampleNS||!hasUnwithheldRows())") == 3
    assert "sampleNS&&rows.length" not in html and "disabled=!rows.length" not in html
    pol = _fn(html, "policy")
    assert "if(!r.withheld)" in pol and "deskCalls.push(" in pol
    assert "if(r.withheld) continue;" in _fn(html, "renderVenue")


def test_the_page_reads_the_exports_field_and_the_desks_reason():
    """The page keys on the export's own field name and renders the Desk's reason from the file, never its own words."""
    html = _cockpit()
    norm = _fn(html, "normalize")
    assert 'typeof p.prediction_withheld==="string"' in norm and "withheld:p.prediction_withheld" in norm
    assert dp.VENUE_UNCONFIRMED_REASON not in html
    # the slate audit's SPORTS line names the sports of the rows it sends, withheld rows aside
    assert 'const auditSports=[...new Set(rows.filter(r=>!r.withheld).map(r=>r.sport))].join("+");' in html
    assert "SPORTS: ${auditSports}" in html and "SPORTS: ${sportLabel}" not in html
