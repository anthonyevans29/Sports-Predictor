"""THE ACTS THAT READ THE STORE FIRST, ADDENDUM 847 ITEM 3(b) (ARCHITECT 2026-12-31 10:01 ET, #1399), verbatim in part: "AN
IMPORT AND A RE-LOG READ THE STORE FIRST. The page merges the store's ledger as a save does and then applies the file." and
"Where that read does not come whole, the import or the re-log does not run and says so (834 item 1(b))." And ADDENDUM 850
ITEM 1(b) (10:29 ET), of a desk file's load: "the file loads and shows as today, and the act itself is as it is, for #1294;
but its writes to the ledger wait for the store's read, as an import's and the Log button's do. Where that read does not come
whole they are not made, and the note says so (834 item 1(b))."

Five acts, each pressed by its own control: the ledger import, Re-log, the claims of a desk file's load, the grading of a
results file, the Kalshi CSV import. The page's script runs whole here, in the tabs of test_cockpit_store_315 over one made-up
store; one node run gives every result. Every record is invented.
"""
import json
import os
import re
import shutil
import subprocess

import pytest

import test_cockpit_store_315 as base
from test_cockpit_store_834 import SCENARIOS as BASE

# what the page's whole script asks of a document beyond what the tabs' own elements have
DOM = r"""{ const get=globalThis.$, make=document.createElement, dress=n=>{ if(n.querySelector) return n; const kids={}; return Object.assign(n,{innerHTML:"",className:"",
  querySelector:s=>kids[s]||(kids[s]=dress(make(s))),querySelectorAll:()=>[],appendChild(){},insertAdjacentHTML(){},classList:{contains:()=>false}}); };
  document.createElement=t=>dress(make(t)); document.getElementById=id=>dress(get(id)); document.querySelectorAll=()=>[]; globalThis.setInterval=()=>0; }
"""

SCENARIOS = BASE + r"""
const H="cockpit/ledger", AT=m=>new Date(Date.parse("2026-11-09T12:00:00Z")+m*60000).toISOString(), at=(db,m)=>{ db.clock.now=Date.parse(AT(m)); };
const p=x=>call("p",{match_id:11,units:1,market_p:0.5,exec_mode:"close_default",executed_at:AT(-60),exec_market_p:0.5,updated_at:AT(-60),...x});
// the made-up files: a desk file of minute m with a call on each of the games p and q, a results file, a Kalshi CSV, an older export
const side=(n,v,px)=>({match_id:n,home_team:v+" home",away_team:v+" away",utc_date:"2026-11-20T18:00:00Z",prediction:{home_win_prob:0.6},market:{selections:{HOME:{fair_prob:px},AWAY:{fair_prob:1-px}}},
  desk:{engine:"model_edge",call:"PLAY",cls:"play",units:1,edge_pp:6,pass_kind:null,tags:[],reasons:[],market_ref:px,reference:"books",exec:null,order:null,value_shadow:null,venue:{eligible:false,reason:"no quote",kind:"noref"}}});
const DESK=(m,px)=>JSON.stringify({sport:"NFL",desk_meta:{as_of:AT(m),policy_version:"v1.2"},predictions:[side(11,"p",px),side(12,"q",px)]});
const RES=(...ns)=>JSON.stringify({sport:"NFL",results:ns.map(([n,v])=>({match_id:n,home_team:v+" home",away_team:v+" away",date:"2026-11-20T18:00:00Z",actual:{home_score:24,away_score:10}}))});
const CSV="type,quantity_fp,market_ticker,side,entry_price_dollars,exit_price_dollars,open_fees_dollars,close_fees_dollars,realized_pnl_with_fees_dollars\ntrade,2,KXTEST-1,yes,0.40,1.00,0.01,0.00,1.19";
const OLD=()=>JSON.stringify({calls:[p({order_type:"limit",fill_price:0.47,updated_at:AT(-30)}),call("i1")]});
// the five acts, each by its own control, and the note each writes
const pick=(T,id,t)=>T.el(id).listeners.change[0]({target:{value:"x",files:[{name:"f.json",text:async()=>t}]}}), desk=(T,m,px)=>pick(T,"predFile",DESK(m,px)).then(()=>T.ev("ledgerActs"));
const ACT={import:T=>pick(T,"importLedgerFile",OLD()),log:T=>T.el("logBtn").listeners.click[0](),claim:T=>desk(T,10,0.52),grade:T=>pick(T,"resultsFile",RES([11,"p"])),csv:T=>pick(T,"kalshiCsvFile",CSV)};
const NOTE={import:"ledgerNote",log:"logNote",claim:"logNote",grade:"ledgerNote",csv:"ledgerNote"}, said=(T,k)=>T.el(NOTE[k]).textContent, text=T=>T.store.get(KEY), docs=db=>JSON.stringify([...db.docs]);
const each=async f=>{ const o={}; for(const k of Object.keys(ACT)) try{ o[k]=await f(k); }catch(e){ o[k]={error:String(e)}; } return o; };
// what a ledger holds, in short; one answer where the store and the browser hold the same
const sum=L=>{ const c=L.calls.find(c=>c.match_id===11)||{}; return {n:L.calls.length,i1:ids(L).includes("i1"),status:c.status,p:c.market_p,exec:c.exec_market_p,back:c.units_returned??null,fill:c.fill_price??null,
  log:(c.reprices||[]).map(r=>r.market_p),q:L.calls.filter(c=>c.match_id===12).map(c=>c.status),fees:(L.fills||[]).map(f=>f.open_fee)}; };
const both=async(db,T)=>{ const browser=sum(T.local()), store=db?sum((await readStore(db)).L):browser; return JSON.stringify(store)===JSON.stringify(browser)?browser:{store,browser}; };
const mine=r=>({[KEY]:JSON.stringify(book([p()],[],{rev:r}))}), fresh=()=>{ const db=makeDb(); seedStore(db,book([p()],[],{rev:15}),15); return db; };
const start=(...ws)=>{ let left=ws.length; for(const w of ws) w.then(()=>{ left--; },()=>{}); return ()=>left===0; };      // did every act pressed come to an end?
const run=async(T,...ws)=>{ const done=start(...ws); await settle(); await T.drain(); return done(); };
const ready=async(T,k)=>{ if(k==="log") await run(T,ACT.claim(T)); };      // Re-log needs a slate: its desk file is loaded first
// what another device saves at minute 25, and an act on this page's old records would change wrongly or write over
const OTHER={import:D=>D.ev('recordFill("p","limit","0.49")'),log:async D=>{ await desk(D,20,0.55); await pick(D,"resultsFile",RES([12,"q"])); },claim:D=>desk(D,20,0.55),grade:D=>desk(D,20,0.4),
  csv:async D=>{ await ACT.csv(D); D.edit(L=>{ L.fills[0].open_fee=0.02; }); }};
const other=async(db,D,k)=>{ at(db,25); await OTHER[k](D); await D.drain(); at(db,30); };
const holds=(db,x)=>{ const a=nap(); return [a,makeTab(hooked(db,{get:async q=>{ if(q.startsWith("ledger_chunks/")) await a.wait(); }}),x)]; };      // a tab whose next read of the store can be held

S.behind=()=>each(async k=>{ const db=fresh(), T=makeTab(db), D=makeTab(db); await settle(); at(db,12); await ready(T,k); await other(db,D,k); const was=sum(T.local()), done=await run(T,ACT[k](T)); return {was,done,now:await both(db,T),said:said(T,k),aside:(setAside(T)||{calls:[]}).calls.map(c=>c.fill_price)}; });
// a read that does not come whole, each way it can fail; then the store answers, and the act is pressed again
const BAD={missing:q=>q.startsWith("ledger_chunks/")?GONE:undefined,refused:q=>{ if(q===H) throw down("permission_denied"); },silent:q=>q.startsWith("ledger_chunks/")?new Promise(()=>{}):undefined,saved:(q,d)=>q===H?d.get().then(s=>({...s,metadata:{fromCache:true}})):undefined};
S.bad=()=>each(async k=>{ const o={}; for(const how of ["missing","refused","silent","saved","load"]){ const db=fresh(), box={on:how==="load"}, T=makeTab(hooked(db,{get:async(q,d)=>box.on?(BAD[how]||BAD.missing)(q,d):undefined}),{local:mine(15)}); at(db,12); await settle(); await ready(T,k); box.on=true;
  const was=text(T), d=docs(db), done=await run(T,ACT[k](T)); o[how]={done,said:said(T,k),same:text(T)===was&&docs(db)===d}; box.on=false; await run(T,ACT[k](T)); o[how].then=await both(db,T); } return o; });
// the read comes whole, but what its merge sets aside (this page's own unsent price) cannot be written
S.aside=()=>each(async k=>{ const db=fresh(), T=makeTab(db), D=makeTab(db); await settle(); at(db,12); await ready(T,k); T.ls.fail=()=>true; T.ev('recordFill("p","limit","0.48")'); T.timers.clear(); at(db,25); D.ev('recordFill("p","limit","0.49")'); await D.drain(); db.failSet=q=>q.startsWith(ASIDES);
  const was=JSON.stringify(T.ev("loadLedger()")), d=docs(db), done=await run(T,ACT[k](T)); return {done,said:said(T,k),same:JSON.stringify(T.ev("loadLedger()"))===was&&docs(db)===d}; });
S.paste=async()=>{ const db=fresh(), box={on:true}, T=makeTab(hooked(db,{get:async(q,d)=>box.on?BAD.refused(q,d):undefined}),{local:mine(15)}), el=T.el("ledgerJson"); await settle(); el.value=OLD(); await run(T,press(T,"importPastedBtn")); const a=[el.value===OLD(),said(T,"import")]; box.on=false; await run(T,press(T,"importPastedBtn")); return {a,b:el.value,now:await both(db,T)}; };
S.nostore=()=>each(async k=>{ const o={}; for(const how of ["none","throws"]){ const T=makeTab(null,{clock:{now:Date.parse(AT(12))},gate:how==="throws"?Promise.reject(down()):null,local:mine(15)}); await settle(); if(k==="log") await ACT.claim(T); await ACT[k](T); o[how]={now:await both(null,T),said:said(T,k),timers:T.timers.size}; } return o; });
// the order: one folder's desk file and results file; the two the other way round; an act that throws, twice, then each act
S.folder=async()=>{ const db=fresh(), [a,T]=holds(db); at(db,12); await settle(); a.armed=true; T.ctx.__got=[{name:"desk_nfl.json",text:DESK(10,0.52)},{name:"nfl_results.json",text:RES([11,"p"],[12,"q"])}]; const done=start(T.ev('ghApplyLoad("host/latest",__got,2,0,[],false,ghLoadSeq)')); await settle(); const mid=sum(T.local()), shown=T.el("summary").textContent;
  a.wake(); await settle(); await T.drain(); return {mid,shown,done:done(),now:await both(db,T)}; };
S.back=async()=>{ const db=fresh(), T=makeTab(db); at(db,12); await settle(); await run(T,pick(T,"resultsFile",RES([11,"p"],[12,"q"])),ACT.claim(T)); return both(db,T); };
S.throws=()=>each(async k=>{ const db=fresh(), T=makeTab(db), bad=()=>pick(T,"kalshiCsvFile","a,b\n1,2"); at(db,12); await settle(); await ready(T,k); await run(T,bad()); const note=said(T,"csv"), done=await run(T,bad(),bad(),ACT[k](T)); return {note,done,now:await both(db,T)}; });
// an act's calls are those of its own press: a second desk file is loaded while the first one's claims, and a Re-log, wait
S.press=async()=>{ const db=fresh(), [a,T]=holds(db); at(db,15); await settle(); a.armed=true; const done=start(ACT.claim(T)); await settle(); const w=start(ACT.log(T)); at(db,22); const x=start(desk(T,20,0.55)); await settle(); a.wake(); await settle(); await T.drain(); return {done:done()&&w()&&x(),now:await both(db,T)}; };
// pressed while a save is under way (held just after its switch; another device saves over it), and while the page loads: the store not
// opened yet, or its first read under way
S.saving=()=>each(async k=>{ const db=fresh(), a=nap(), T=makeTab(hooked(db,{afterSwitch:a.wait})), D=makeTab(db); await settle(); at(db,12); await ready(T,k); at(db,14); a.armed=true; add(T,"n1"); await T.fireTimers(); const was=text(T), done=start(ACT[k](T)); await settle(); const mid=[a.wake!==undefined,said(T,k)];
  await other(db,D,k); mid.push(text(T)===was,done()); a.wake(); await settle(); await T.drain(); return {mid,done:done(),now:await both(db,T)}; });
S.loading=()=>each(async k=>{ const o={}; for(const how of ["opening","reading"]){ const db=fresh(), D=makeTab(db); await settle(); await other(db,D,k); let open; const gate=new Promise(r=>open=r), [a,T]=holds(db,{local:mine(14),gate:how==="opening"?gate:null}); a.armed=how==="reading"; await settle();
  const c=k==="log"?start(ACT.claim(T)):()=>true; await settle(); const was=text(T), done=start(ACT[k](T)); await settle(); const mid=[said(T,k),text(T)===was,done()]; (how==="opening"?open:a.wake)(); await settle(); await T.drain(); o[how]={mid,done:c()&&done(),now:await both(db,T)}; } return o; });
// a price typed while an act reads the store; "torn": that read then does not come whole
S.typed=async()=>{ const o={}; for(const how of ["whole","torn"]){ const db=fresh(), a=nap(), T=makeTab(hooked(db,{get:async q=>{ if(a.armed&&q.startsWith("ledger_chunks/")){ await a.wait(); if(how==="torn") return GONE; } }})); at(db,12); await settle(); a.armed=true; const done=start(ACT.grade(T)); await settle(); T.ev('recordFill("p","limit","0.49")'); await T.fireTimers();
  a.wake(); await settle(); await T.drain(); o[how]={done:done(),said:said(T,"grade"),now:await both(db,T)}; } return o; };
// the store never opens; much later it does, and the act is pressed again
S.never=()=>each(async k=>{ const db=fresh(); let open; const T=makeTab(db,{gate:new Promise(r=>open=r),local:mine(15)}); at(db,12); await settle(); await ready(T,k); const was=text(T), t0=db.clock.now, done=await run(T,ACT[k](T)), o={done,said:said(T,k),same:text(T)===was,waited:(db.clock.now-t0)/1000}; open(); await settle(); await run(T,ACT[k](T)); o.then=await both(db,T); return o; });
// an older folder load waits for the store while a newer one, with a later window card, comes in
const CARD=m=>JSON.stringify({exported_at:AT(m),window:{from:AT(m),to:AT(m+1440)},fixtures:[]}), LOAD=(T,got)=>{ T.ctx.__got=got; return T.ev('ghApplyLoad("host/latest",__got,'+got.length+',0,[],false,ghLoadSeq)'); };
S.newer=async()=>{ const db=fresh(), [a,T]=holds(db); at(db,12); await settle(); a.armed=true; const done=start(LOAD(T,[{name:"desk_nfl.json",text:DESK(10,0.52)},{name:"nfl_results.json",text:RES([11,"p"])},{name:"window_24h.json",text:CARD(-360)}])); await settle(); const o={first:[T.el("nextSummary").textContent,T.el("ghNote").textContent]};
  T.ev("ghLoadSeq++"); const d2=start(LOAD(T,[{name:"window_24h.json",text:CARD(-180)}])); await settle(); o.second=T.el("nextSummary").textContent; const note=T.el("ghNote").textContent; a.wake(); await settle(); await T.drain(); return {...o,done:done()&&d2(),last:T.el("nextSummary").textContent,same:T.el("ghNote").textContent===note}; };
// an act not run, and others that waited behind it on the same note; then one pressed later
S.wiped=async()=>{ const db=fresh(), box={n:0}, T=makeTab(hooked(db,{get:async q=>{ if(q===H&&box.n>0){ box.n--; throw down("permission_denied"); } }})); at(db,12); await settle(); box.n=1; const o={done:await run(T,ACT.import(T),ACT.grade(T),ACT.csv(T)),said:said(T,"grade")}; await run(T,ACT.csv(T)); return {...o,later:said(T,"csv")}; };
// a folder load whose claims and grading are not run: what the load's own note says
S.loadnote=async()=>{ const o={}; for(const [k,bad] of [["ok",false],["bad",true]]){ const db=fresh(), box={on:false}, T=makeTab(hooked(db,{get:async q=>{ if(box.on&&q===H) throw down("permission_denied"); }})); at(db,12); await settle(); box.on=bad; await run(T,LOAD(T,[{name:"desk_nfl.json",text:DESK(10,0.52)},{name:"nfl_results.json",text:RES([11,"p"])}])); o[k]=T.el("ghNote").textContent;
  if(bad){ await run(T,LOAD(T,[{name:"desk_nfl.json",text:DESK(11,0.52)}])); o.claims=T.el("ghNote").textContent; } } return o; };
S.first=async()=>{ const o={}; for(const k of ["newer","wiped","loadnote","behind","bad","aside","paste","nostore","folder","back","throws","press","saving","loading","typed","never"]) try{ o[k]=await S[k](); }catch(e){ o[k]={error:String(e)}; } return o; };
process.on("unhandledRejection",()=>{});
"""

ACTS = ["import", "log", "claim", "grade", "csv"]
NAME = {"import": "Import", "log": "The re-log", "claim": "The claim of this load's calls", "grade": "The results' grading", "csv": "Kalshi CSV import"}
AGAIN = {"import": "Choose the file again", "log": "Press it again", "claim": "Load the files again", "grade": "Load the results again",
         "csv": "Choose the file again"}
PLAIN = dict(n=1, i1=False, status="open", p=0.5, exec=0.5, back=None, fill=None, log=[], q=[], fees=[])
CLAIMED = dict(PLAIN, n=2, p=0.52, exec=0.52, log=[0.52], q=["open"])
# what each act makes of the store's ledger as it was at the start, and of the one another device has saved since
DID = {"import": dict(PLAIN, n=2, i1=True, fill=0.47), "log": dict(CLAIMED, log=[0.52, 0.52]), "claim": CLAIMED,
       "grade": dict(PLAIN, status="graded", back=2), "csv": dict(PLAIN, fees=[0.01])}
MERGED = {"import": dict(PLAIN, n=2, i1=True, fill=0.49),                        # the other device's later price, not the old export's
          "log": dict(CLAIMED, log=[0.52, 0.55, 0.52], q=["graded"]),            # its reprice stays in the call's record, its graded call as it is
          "claim": dict(CLAIMED, p=0.55, exec=0.55, log=[0.55]),                 # its later price, never the older file's
          "grade": dict(CLAIMED, status="graded", p=0.4, exec=0.4, back=2.5, log=[0.4]),       # the return at its price
          "csv": dict(PLAIN, fees=[0.02])}                                       # the fee it put right, and no second fill


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    d = tmp_path_factory.mktemp("cockpit847first")
    (d / "page.js").write_text(DOM + re.search(r"<script>(.*?)</script>", base._html(), re.S).group(1), encoding="utf-8")
    lib, rest = base.HARNESS.split("const S = {};")
    (d / "harness.js").write_text("const CSV_CONTROL='', IMPORT='';\n" + lib + SCENARIOS + rest[rest.rindex("(async()=>{ const out = await S[SCEN]()"):],
                                  encoding="utf-8")
    r = subprocess.run([node, str(d / "harness.js"), str(d / "page.js"), "first"], capture_output=True, text=True, timeout=120,
                       env={**os.environ, "TZ": "UTC", "LC_ALL": "en_US.UTF-8"})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.parametrize("act", ACTS)
def test_an_act_works_on_what_another_device_has_saved_since(run, act):
    """847 3(b): "The page merges the store's ledger as a save does and then applies the file." 850 1(b): a load's writes too."""
    o = run["behind"][act]
    assert o["was"] == (CLAIMED if act == "log" else PLAIN)                       # the page had not read it when the act was pressed
    assert o["done"] and o["now"] == MERGED[act]
    says = {"import": "Imported 2 calls: 1 new · 0 updated · 1 unchanged/kept", "log": "0 new · 1 updated · 1 already graded (kept)",
            "claim": "Auto-claimed 0 call(s)", "grade": "1 calls/tickets graded", "csv": "0 fills added, 1 duplicates skipped"}
    assert says[act] in o["said"]
    assert o["aside"] == ([0.47] if act == "import" else [])                      # the file's price gave way: set aside, never dropped


WHY = {"missing": "chunk 0 of 1 missing", "refused": "permission_denied", "silent": "no answer in 30 seconds",
       "saved": "it may be a copy this browser saved earlier", "load": "chunk 0 of 1 missing"}


@pytest.mark.parametrize("act", ACTS)
@pytest.mark.parametrize("how", WHY)
def test_an_act_whose_read_does_not_come_whole_is_not_run_and_says_so(run, act, how):
    """847 3(b): "Where that read does not come whole, the import or the re-log does not run and says so"; 850 1(b): "they are
    not made, and the note says so". Nothing is written, here or in the store; pressed again once it answers, the act runs."""
    o = run["bad"][act][how]
    assert o["done"] and o["same"]
    assert o["said"].startswith(f"⚠ {NAME[act]} was NOT run: the store could not be read whole (") and WHY[how] in o["said"]
    assert o["said"].endswith(f"Nothing of it was written. {AGAIN[act]} when the store answers.")
    assert o["then"] == (CLAIMED if (act, how) == ("log", "load") else DID[act])     # there its slate was never claimed either


@pytest.mark.parametrize("act", ACTS)
def test_an_act_is_not_run_while_its_merge_cannot_set_a_version_aside(run, act):
    """847 3(a): "a set-aside which cannot be written stops the merge, the save or the import"; so it stops the act's read too."""
    o = run["aside"][act]
    assert o["done"] and o["same"]
    assert o["said"].startswith(f"⚠ {NAME[act]} was NOT run: SET-ASIDE FAILED (the store did not take it: ")


def test_a_pasted_ledger_stays_in_its_box_until_it_is_imported(run):
    """847 3(b): an import that did not run can be pressed again, so the text it needs is still there."""
    o = run["paste"]
    assert o["a"][0] and o["a"][1].startswith("⚠ Import was NOT run: ") and "Press Import pasted again when the store answers." in o["a"][1]
    assert o["b"] == "" and o["now"] == DID["import"]


@pytest.mark.parametrize("act", ACTS)
def test_in_a_view_with_no_store_the_acts_run_as_before(run, act):
    """847 3(b) orders a read of the store; a view that has none runs the acts on this browser's ledger, at once."""
    says = {"import": "Imported 2 calls: 1 new · 1 updated", "log": "Logged 2 entries", "claim": "Auto-claimed 2 call(s)",
            "grade": "1 finished results read · 1 calls/tickets graded", "csv": "Kalshi CSV: 1 fills added"}
    for o in run["nostore"][act].values():
        assert o["now"] == DID[act] and o["said"].startswith(says[act]) and o["timers"] == 0


def test_a_folders_results_are_graded_after_its_claims(run):
    """850 1(b): "the file loads and shows as today ... but its writes to the ledger wait for the store's read"; one act after
    another, in the order they were asked for, so the results find the calls claimed in the same load."""
    o = run["folder"]
    assert o["mid"] == PLAIN and "2 rows → 2 play" in o["shown"]                  # the slate shows while the store is read
    assert o["done"] and o["now"] == dict(CLAIMED, status="graded", back=1.9231, q=["graded"])
    # results first, then the desk file: the graded call is not claimed over, and the new one is open
    assert run["back"] == dict(PLAIN, n=2, status="graded", back=2, q=["open"])


def test_an_older_load_never_draws_over_a_newer_one(run):
    """850 1(b): "the file loads and shows as today": the window card and the load's note are there at once, and the older load,
    whose results wait for the store, puts neither back over the newer one's."""
    o = run["newer"]
    assert "06:00Z" in o["first"][0] and "results 1 · window card 1" in o["first"][1]
    assert "09:00Z" in o["second"] and o["last"] == o["second"] and o["same"] and o["done"]


def test_an_act_not_run_stays_named_over_those_that_waited_behind_it(run):
    """847 3(b): it "does not run and says so"; the next act's words would wipe that line in the same second."""
    o = run["wiped"]
    line = "⚠ Import was NOT run: the store could not be read whole (permission_denied). Nothing of it was written."
    assert o["done"] and o["said"].count(line) == 1 and o["said"].startswith(line) and "calls/tickets graded" in o["said"]
    assert "NOT run" not in o["later"]                                           # an act pressed after it was read starts afresh


def test_a_folder_loads_own_note_says_what_was_not_run(run):
    """The load ends on another tab than the two notes: its own line says that the claims and the grading were not made."""
    o = run["loadnote"]
    assert "NOT run" not in o["ok"] and "desk 1 · results 1" in o["ok"]
    assert o["bad"].endswith("⚠ this load's claims and results' grading NOT run: see the note on the Ledger tab")
    assert o["claims"].endswith("⚠ this load's claims NOT run: see the note on the Desk tab")


@pytest.mark.parametrize("act", ACTS)
def test_an_act_that_throws_does_not_block_the_next(run, act):
    """847 3(b): an act that fails says why, writes nothing, and those that wait behind it run."""
    o = run["throws"][act]
    assert o["note"].startswith("Kalshi CSV import failed: required column(s) not found: ticker, qty, entry")
    assert o["done"] and o["now"] == DID[act]


def test_an_act_writes_the_calls_of_its_own_press(run):
    """850 1(b): "the act itself is as it is": what waits is the write. A desk file loaded meanwhile changes neither the claims
    of the one before it nor a Re-log pressed on that slate."""
    assert run["press"]["done"] and run["press"]["now"] == dict(CLAIMED, p=0.55, exec=0.55, log=[0.52, 0.52, 0.55])


@pytest.mark.parametrize("act", ACTS)
def test_an_act_pressed_while_a_save_runs_waits_and_then_reads(run, act):
    """847 3(b): the act waits for the save, then reads the store as it is by then, with what another device saved over it."""
    o = run["saving"][act]
    assert o["mid"] == [True, f"{NAME[act]}: reading the store first … (nothing of it is written yet)", True, False]
    assert o["done"] and o["now"] == dict(MERGED[act], n=MERGED[act]["n"] + 1)     # with the call the held save was for


@pytest.mark.parametrize("act", ACTS)
def test_an_act_pressed_while_the_page_loads_waits_for_its_first_read(run, act):
    """847 3(b) and 850 1(b): an act pressed before the store has been read runs on what was read, not on the browser's older copy."""
    waits = NAME["claim" if act == "log" else act]                                 # Re-log stands behind its own slate's claims
    for o in (run["loading"][act]["opening"], run["loading"][act]["reading"]):
        assert o["mid"] == [f"{waits}: reading the store first … (nothing of it is written yet)", True, False]
        assert o["done"] and o["now"] == (dict(MERGED["log"], log=[0.55, 0.52]) if act == "log" else MERGED[act])


def test_a_price_typed_while_an_act_reads_is_kept_and_saved(run):
    """847 3(b): "as a save does": what the operator records during the read is merged too, and the act runs on it. Where the
    read does not come whole the act alone is not run: the price is saved after it."""
    whole, torn = run["typed"]["whole"], run["typed"]["torn"]
    assert whole["done"] and whole["now"] == dict(DID["grade"], fill=0.49)
    assert torn["done"] and torn["now"] == dict(PLAIN, fill=0.49) and torn["said"].startswith("⚠ The results' grading was NOT run: ")


@pytest.mark.parametrize("act", ACTS)
def test_an_act_is_not_run_where_the_store_never_opens(run, act):
    """834 1(b) as 847 3(b) cites it: no answer at all is no read. After the page's own limit the act says it was not run."""
    o = run["never"][act]
    assert o["done"] and o["same"] and o["waited"] == 30
    assert o["said"].startswith(f"⚠ {NAME[act]} was NOT run: the store could not be read whole (no answer in 30 seconds). Nothing of it was written.")
    assert o["then"] == (CLAIMED if act == "log" else DID[act])
