"""THE GRADE WRITES WHAT IT WROTE (ARCHITECT 2026-12-31 10:01 ET, addendum 847 item 2(b), verbatim): "ONE CONDITION: the
arithmetic is one function, called by the grade and by the merge, so that the two cannot compute apart, and a test shows the
grade's own outputs unchanged on every fixture."

The grade as main held it (tests/fixtures/cockpit_grade_before_847.js) and the page's own run on the same ledger and the same
results; every record they leave must be the same text, the order of its fields included. The ledgers: one record of every
kind, result and set of prices, and seeded random ledgers with whole tickets. Every record is invented.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_cockpit_store_315 import _fn

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "tools" / "cockpit.html"
BEFORE = ROOT / "tests" / "fixtures" / "cockpit_grade_before_847.js"
CONSTS = ("REDATED_DRIFT_MS", "PLACEHOLDER_LABEL", "DRAW_LADDER_LABEL", "CLOSE_REF_V")

DRIVE = r"""
const DAY="2026-11-20", at=(h,m)=>`${DAY}T${String(h).padStart(2,"0")}:${String(m||0).padStart(2,"0")}:00Z`;
const TEAMS=[["Aldmere","Brackwell"],["Corley","Dunmore"],["Eastry","Fenwick"]];
const FAIRS=[{HOME:0.5333,AWAY:0.2667,DRAW:0.2},{HOME:0.61,AWAY:0.39},{HOME:0.5,DRAW:0.3},{DRAW:0.25},null];
const PRICES=[undefined,null,0.4317,0.5,0];
function game(i,t,winner,fair,x){ const [home,away]=TEAMS[t]; return {match_id:900+i,sport:"PL",home,away,game:`${home} v ${away}`,date:at(20),winner,...(fair===undefined?{}:{close:{fair,at:at(19,30),source:"made up"}}),...x}; }
function call(i,g,x){ return {id:`c${i}`,call_type:"straight",status:"open",sport:"PL",pick:"HOME",units:1,market_p:0.48,three_way:true,match_id:g.match_id,home:g.home,away:g.away,game:g.game,kickoff:g.date,log_date:DAY,...x}; }
const clean=c=>{ const o={}; for(const k of Object.keys(c)) if(c[k]!==undefined) o[k]=c[k]; return o; };
const seen={}, bad=[]; let cases=0;
function both(calls,outs,what){
  cases++; const text=JSON.stringify(calls.map(clean)), run=f=>{ const L={calls:JSON.parse(text)}; const n=f(L,JSON.parse(JSON.stringify(outs))); return {n,s:JSON.stringify(L.calls),L}; };
  const a=run(OLD.gradeLedger), b=run(gradeLedger);
  if(a.s!==b.s||a.n!==b.n) bad.push({what,before:a.s.slice(0,900),after:b.s.slice(0,900)});
  const twice=JSON.stringify((L=>{ gradeLedger(L,outs); return L; })({calls:JSON.parse(b.s)}).calls); if(twice!==b.s) bad.push({what:"again: "+what,before:b.s.slice(0,900),after:twice.slice(0,900)});
  for(const c of a.L.calls){ const k=[c.call_type,c.status,c.result??c.ticket_result??"none"].join(" "); seen[k]=(seen[k]||0)+1;
    for(const f of ["units_returned","claim_units_returned","shadow_returned","claim_shadow_returned","close_ref","ticket_result","ticket_legs","void_redated","not_graded","legacy_join","id_mismatch"]) if(c[f]!=null) seen[f]=(seen[f]||0)+1; }
}
// every kind of record, once with each result and each set of prices
for(const call_type of ["straight","ladder","quarantine_shadow","value_shadow","parlay_leg"])
 for(const pick of ["HOME","AWAY","DRAW"]) for(const three_way of [true,false])
  for(const r of [{winner:"HOME"},{winner:"AWAY"},{winner:"DRAW"},{winner:null,void:true},{winner:"HOME",date:at(23)},{winner:"HOME",match_id:1},{winner:"HOME",home:"Corley"}])
   for(const fair of [...FAIRS,undefined]) for(const exec of PRICES) for(const claim of PRICES){
    const g=game(1,0,r.winner,fair,{...r}), base=game(1,0,"HOME");
    const extra=/shadow/.test(call_type)?{shadow_units:0.75,units:0}:call_type==="parlay_leg"?{parlay_id:`P-${DAY}-x`,units:0.5}:{};
    both([call(1,base,{call_type,pick,three_way,exec_market_p:exec,claim_market_p:claim,exec_cost:exec,...extra})],[g],`${call_type} ${pick} ${JSON.stringify(r)} exec ${exec} claim ${claim}`); }
// graded earlier, its close arrives later; no match id; a placeholder kickoff; no units; no shadow units
for(const x of [{status:"graded",result:"win",units_returned:2},{status:"graded",result:"loss",call_type:"ladder",units_returned:0},{result:"win",call_type:"parlay_leg",parlay_id:"P-x"},{match_id:null},{match_id:undefined,kickoff:DAY},
  {kickoff:`${DAY}T00:00:00Z`},{units:undefined},{call_type:"value_shadow",units:0},{void_redated:"void: re-dated",status:"void"},{void_redated:"void: re-dated",status:"void",call_type:"parlay_leg",parlay_id:"P-x",match_id:null}])
 for(const fair of FAIRS) both([call(1,game(1,0,"HOME"),x)],[game(1,0,"HOME",fair)],JSON.stringify(x));
// seeded random ledgers: tickets of one to four legs beside singles, some legs moved, some waiting, some settled before
let s=20261231; const rnd=()=>{ s=(s*1103515245+12345)%2147483648; return s/2147483648; }, pickOf=a=>a[Math.floor(rnd()*a.length)], price=()=>pickOf([undefined,null,+rnd().toFixed(4),+(0.2+rnd()*0.6).toFixed(4)]);
for(let k=0;k<4000;k++){
  const outs=[], calls=[]; let id=0;
  const one=x=>{ id++; const t=id%3, w=pickOf(["HOME","AWAY","DRAW"]), g=game(id,t,w,pickOf([...FAIRS,undefined]),rnd()<0.1?{void:true,winner:null}:{});
    calls.push(call(id,g,{pick:pickOf(["HOME","AWAY","DRAW"]),three_way:rnd()<0.8,market_p:+(0.1+rnd()*0.8).toFixed(4),exec_market_p:price(),claim_market_p:price(),exec_cost:price(),units:pickOf([0,0.5,1,1.5,2]),...x}));
    if(rnd()<0.12) g.date=at(23); if(rnd()<0.8) outs.push(g); };
  for(let i=0;i<pickOf([0,1,2,3]);i++){ const ct=pickOf(["straight","ladder","quarantine_shadow","value_shadow"]); one({call_type:ct,...(/shadow/.test(ct)?{shadow_units:pickOf([0.5,1,undefined]),units:0}:{})}); }
  for(let p=0;p<pickOf([0,1,2]);p++){ const units=pickOf([0.5,1,2]), whole=rnd()<0.6; for(let i=0;i<pickOf([1,2,3,4]);i++) one({call_type:"parlay_leg",parlay_id:`P-${k}-${p}`,units,...(whole?{claim_market_p:+(0.1+rnd()*0.8).toFixed(4)}:{})}); }
  both(calls,outs,"random "+k);
}
process.stdout.write(JSON.stringify({cases,bad:bad.slice(0,3),wrong:bad.length,seen}));
"""


def closure(html, first):
    """The page's functions `first` names, and those they call, each once."""
    names, todo = {}, [first]
    while todo:
        n = todo.pop()
        if n in names:
            continue
        names[n] = _fn(html, n)
        todo += [m for m in set(re.findall(r"\b([A-Za-z_]\w*)\(", names[n])) if re.search(r"^function " + m + r"\(", html, re.M)]
    return "\n".join(names.values())


def const(html, name):
    m = re.search(r"\b" + name + r"\s*=\s*(\"[^\"]*\"|\d+)", html)
    assert m, name
    return f"const {name}={m.group(1)};"


def test_the_grades_own_outputs_are_what_they_were(tmp_path):
    if shutil.which("node") is None:
        if os.environ.get("CI"):
            pytest.fail("node is missing: the grade was not compared")
        pytest.skip("node is not installed")
    html = PAGE.read_text(encoding="utf-8")
    js = tmp_path / "grade.js"
    js.write_text("\n".join([const(html, c) for c in CONSTS] + [closure(html, "gradeLedger"),
                  "const OLD=(()=>{ " + BEFORE.read_text(encoding="utf-8") + "\nreturn {gradeLedger}; })();", DRIVE]), encoding="utf-8")
    got = json.loads(subprocess.run(["node", str(js)], capture_output=True, text=True, check=True, timeout=240).stdout)
    assert got["wrong"] == 0, json.dumps(got["bad"], indent=1)
    assert got["cases"] > 30000
    for kind in ("straight", "ladder", "quarantine_shadow", "value_shadow"):              # nothing above passed for want of a case
        assert all(got["seen"].get(f"{kind} graded {r}") for r in ("win", "loss", "void")), kind
        assert got["seen"].get(f"{kind} void none") and got["seen"].get(f"{kind} open none"), kind
    assert all(got["seen"].get(f"parlay_leg graded {r}") for r in ("win", "loss", "void", "push")), got["seen"]
    assert got["seen"].get("parlay_leg void push") and got["seen"].get("straight graded push")
    assert all(got["seen"].get(f) for f in ("claim_units_returned", "shadow_returned", "claim_shadow_returned", "close_ref", "ticket_legs",
                                            "not_graded", "legacy_join", "id_mismatch")), got["seen"]


def test_the_grade_and_the_merge_call_one_arithmetic():
    """"the arithmetic is one function, called by the grade and by the merge, so that the two cannot compute apart"."""
    html = PAGE.read_text(encoding="utf-8")
    grade, pick, again = (_fn(html, n) for n in ("gradeLedger", "ledgerPick", "ledgerTicketsAgain"))
    assert grade.count("gradeReturns(") == 1 and grade.count("ticketReturns(") == 1 and "settleReturn(" not in grade
    assert "gradeReturns(" in pick and "ticketReturns(" in again
    for merge in (pick, again):
        assert "settleReturn(" not in merge and "toFixed" not in merge
    assert _fn(html, "clvBlock").count("closeMoves(") == 1 and "closeMoves(" in pick
