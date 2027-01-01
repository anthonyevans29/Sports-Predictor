"""THE COCKPIT'S STORE, ADDENDUM 843 ITEM 2 (ARCHITECT 2026-12-31 09:37 ET, #1399): five things the read of PR A found, as
one fix round in PR B. Verbatim, the parts tested here: (a) "the header counts the records that left the live ledger in a
save, by any rule, and where that count is above zero the warning stands until dismissed, whatever the net counts say."
(b) "Each such request gets a time limit; when it passes, the save reads NOT SAVED with the line that stays."
(c) "The 14 days are measured by the store's own time, which the lease's answer carries; a save that does not know the
store's time deletes nothing."
(d) a look that gets no answer "is written into the header, so that my morning read sees it; and a runtime with no queries
says so in the note, where today it is silent."
(e) "each warning is dismissed on its own, where one press now dismisses all that are shown; and a lease that fails is told
in its own words, not as a store that could not be read."

The harness, its in-memory store and its tabs are those of test_cockpit_store_834. Every record is invented.
"""
import pytest

from test_cockpit_store_834 import SCENARIOS, runner

MORE = r"""
const wide=async(cs,fs,edit,x)=>{ const db=makeDb(); seeded(db,15,cs,fs,x); const T=makeTab(db); await settle(); T.edit(edit); await T.drain(); return {db,T}; };
const says=({db,T})=>({...tab(T),left:head(db).left,held:names(head(db)&&JSON.parse([...Array(head(db).chunks).keys()].map(i=>db.docs.get(chunkId(head(db),i)).data).join(""))),warnings:head(db).warnings});
// 843 2(a): a save that adds one record and in which another leaves
S.left=async()=>{ const o={}, twins=[twin("P1","2026-11-08"),twin("P2","2026-11-09"),"s1"], n1=L=>{ L.calls.push(call("n1")); };
  const a=await wide(twins,["f1"],n1); o.call=says(a); db=a.db; db.clock.now+=60000; add(a.T,"n2"); await a.T.drain(); o.next=says(a);
  o.fill=says(await wide(["s1"],["f1","f1"],L=>{ L.fills.push({id:"f2",ticker:"T2",qty:1}); }));
  o.plain=says(await wide(["s1"],["f1"],n1)); o.graded=says(await wide(["s1"],["f1"],L=>{ L.calls[0].status="graded"; L.calls[0].result="W"; }));
  o.bet=says(await wide(["s1"],["f1"],L=>{ L.calls[0].pick="AWAY"; })); return o; };
let db;
// ... and the key list: this page's meta is merged over the store's, so a key leaves only by a hand
S.leftkeys=async()=>{ const db=makeDb(), T=makeTab(db); await settle(); return T.ev("[ledgerLeft({meta:{auto_claims:['a','b','b']}},{meta:{auto_claims:['b','c']}}),ledgerLeft(null,{calls:[{id:1}]}),ledgerLeft({calls:[{id:1},{id:1},null]},{calls:[{id:1}]})]"); };
// 843 2(b): one request of a save never answers; which one, by its place among those the save makes
const mutes=(db,pick)=>{ const box={on:false,held:null}; const hang=(kind,p,go)=>box.on&&pick(kind,p,box)?new Promise((yes,no)=>{ box.held=()=>go().then(yes,no); box.kind=kind+" "+p.replace(/_[a-z0-9]+$/,""); box.on=false; }):go();
  const D=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p), o=Object.assign({},d,{get:()=>hang("get",p,d.get),set:x=>hang("set",p,()=>d.set(x))}); if(d.acquire) o.acquire=a=>hang("acquire",p,()=>d.acquire(a)); return o; }}); return {D,box}; };
const H="cockpit/ledger", nth=n=>{ let k=0; return ok=>ok&&++k===n; };
const PICK={lease:()=>k=>k==="acquire",head:()=>(k,p)=>k==="get"&&p===H,chunkread:()=>(k,p)=>k==="get"&&p.startsWith("ledger_chunks/"),
  chunkwrite:()=>(k,p)=>k==="set"&&p.startsWith("ledger_chunks/"),lookbefore:()=>{ const f=nth(2); return (k,p)=>f(k==="get"&&p===H); },
  switch:()=>(k,p)=>k==="set"&&p===H,lookback:()=>{ let sw=false; return (k,p)=>{ if(k==="set"&&p===H) sw=true; return sw&&k==="get"&&p===H; }; }};
S.mute=async()=>{ const o={}; for(const which of Object.keys(PICK)){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const {D,box}=mutes(db,PICK[which]()), T=makeTab(D); await settle(); const h0=head(db); box.on=true; add(T,"n1"); await T.fireTimers();
  const before={note:T.note(),saving:T.ev("ledgerStoreSaving"),kind:box.kind}, t0=db.clock.now; await T.drain(); const a={note:T.note(),saving:T.ev("ledgerStoreSaving"),same:JSON.stringify(head(db))===JSON.stringify(h0),waited:db.clock.now-t0,mark:T.store.has("bd_ledger_v1_store_pending"),local:ids(T.local())};
  add(T,"n2"); await T.drain(); const b={note:T.note(),held:await held(db)}; if(box.held){ box.held(); await settle(); } const over=await held(db); await T.drain(); o[which]={before,a,b,over,end:await held(db),note:T.note()}; } return o; };
// ... the page's first read of the store, with edits waiting on it
S.muteload=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const {D,box}=mutes(db,PICK.head()); box.on=true; const T=makeTab(D); await settle(); add(T,"n1"); const loading=T.note(); await T.drain(); const a=T.note(); add(T,"n2"); await T.drain(); return {loading,a,b:T.note(),held:await held(db)}; };
// ... an edit made while the save waits is saved at once when the limit passes
S.mutewait=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const {D,box}=mutes(db,PICK.chunkwrite()), T=makeTab(D); await settle(); box.on=true; add(T,"n1"); await T.fireTimers(); add(T,"n2"); await T.fireTimers(); const mid=await held(db); await T.drain(); return {mid,held:await held(db),note:T.note()}; };
// ... a browser that refuses the copy too: the line says where the edits are
S.mutefull=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const {D,box}=mutes(db,PICK.chunkwrite()), T=makeTab(D); await settle(); T.ls.fail=()=>true; box.on=true; add(T,"n1"); await T.drain(); return T.note(); };
// ... and the switch given up on lands late while the page is idle, its edit not in any later save
S.mutelate=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const {D,box}=mutes(db,PICK.switch()), T=makeTab(D); await settle(); box.on=true; add(T,"n1"); await T.drain(); const a=T.note(), was=await held(db); box.held(); await settle(); const landed=await held(db); await T.drain(); return {a,was,landed,end:await held(db),note:T.note()}; };
// 843 2(c): the device's own clock, `off` days away from the store's
const device=(db,off,x)=>makeTab(db,Object.assign({clock:{now:db.clock.now+off*DAY}},x||{}));
const lists=db=>{ const h=head(db); return {kept:h.kept.map(k=>[k.rev,k.clock||null]),there:h.kept.filter(k=>db.docs.has(chunkId(k,0))).length,sets:setKeys(db).length,clock:h.clock,saved:h.saved_at,replaced:h.kept.map(k=>k.replaced_at)}; };
const days=(a,b)=>Math.round((Date.parse(a)-b)/DAY*10)/10;
S.ahead=async()=>{ const o={}; for(const off of [15,-15,400]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const R=makeTab(db); await settle(); for(const n of ["n1","n2","n3"]){ db.clock.now+=60000; add(R,n); await R.drain(); } db.clock.now+=60000; const t0=db.clock.now;
  const T=device(db,off); await settle(); add(T,"a1"); await T.drain(); const a=lists(db); a.by=days(a.saved,t0); a.note=T.note(); const R2=makeTab(db); await settle(); db.clock.now+=60000; add(R2,"r1"); await R2.drain(); const b=lists(db);
  db.clock.now+=14*DAY; const R3=makeTab(db); await settle(); add(R3,"r2"); await R3.drain(); o[off]={a,b,c:lists(db),held:await held(db)}; } return o; };
// a runtime with no lease, and one whose grant names no end: old sets stay, and go 14 days after a save that knows the time
S.notime=async()=>{ const o={}; for(const how of ["no lease","no end"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const R=makeTab(db); await settle(); add(R,"n1"); await R.drain(); add(R,"n2"); await R.drain(); db.clock.now+=20*DAY;
  const D=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=Object.assign({},db.doc(p)); if(how==="no lease") delete d.acquire; else { const f=d.acquire; d.acquire=async a=>{ const r=await f(a); delete r.expiresAt; return r; }; } return d; }});
  const T=makeTab(D); await settle(); add(T,"a1"); await T.drain(); const a={...lists(db),note:T.note()}; db.clock.now+=60000; const R2=makeTab(db); await settle(); add(R2,"r1"); await R2.drain(); const b={...lists(db),note:R2.note()};
  db.clock.now+=14*DAY; add(R2,"r2"); await R2.drain(); o[how]={a,b,c:{...lists(db),note:R2.note()},held:await held(db)}; } return o; };
// ... and a set that came due and whose delete failed (the journal's mark), dated by the store, 20 days on: swept by a save that
// knows the store's time, by no save that does not, whatever the device's clock says
S.journaltime=async()=>{ const o={}; for(const how of ["no lease","no end","known"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const R=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})})); await settle(); add(R,"n1"); await R.fireTimers();
  const kept=JSON.parse(R.store.get("bd_ledger_v1_store_sets")).map(e=>({...e,due:true})), keys=setKeys(db).filter(k=>kept.some(e=>k.includes(e.w))); db.leases.clear(); db.clock.now+=20*DAY;
  const D=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=Object.assign({},db.doc(p)); if(how==="no lease") delete d.acquire; else if(how==="no end"){ const f=d.acquire; d.acquire=async a=>{ const r=await f(a); delete r.expiresAt; return r; }; } return d; }});
  const T=makeTab(D,{local:{...Object.fromEntries(R.store),bd_ledger_v1_store_sets:JSON.stringify(kept)}}); await settle(); add(T,"a1"); await T.drain(); o[how]={marks:kept.map(e=>e.clock),was:keys.length,there:setKeys(db).filter(k=>keys.includes(k)).length,saved:(await held(db)).calls.includes("a1"),clock:head(db).clock}; } return o; };
// lists of PR A's build: no mark, and dates of a device 15 days behind
S.unmarked=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const R=makeTab(db); await settle(); for(const n of ["n1","n2"]){ add(R,n); await R.drain(); } const h=head(db), old=new Date(db.clock.now-15*DAY).toISOString(); delete h.clock; h.build="1409 · 2026-12-30"; h.kept=h.kept.map(k=>{ const x=Object.assign({},k,{replaced_at:old,saved_at:old}); delete x.clock; return x; }); db.docs.set("cockpit/ledger",h);
  const T=makeTab(db); await settle(); const line=tab(T); add(T,"t1"); await T.drain(); const a=lists(db); db.clock.now+=13.9*DAY; add(T,"t2"); await T.drain(); const b=lists(db); db.clock.now+=0.1*DAY; add(T,"t3"); await T.drain(); return {line,a,b,c:lists(db)}; };
// a write of this browser that never switched (its journal), and a device set 15 days ahead since
S.journalahead=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})})); await settle(); add(T,"n1"); await T.fireTimers(); const n=setKeys(db).length, E=device(db,15,{local:Object.fromEntries(T.store)}); db.leases.clear(); await settle(); await E.drain(); return {n,a:setKeys(db).length,held:await held(db),marks:JSON.parse(E.store.get("bd_ledger_v1_store_sets")).map(e=>e.clock)}; };
// a fall whose set before it has no date the store gave: the line gives none
S.falldate=async()=>{ const db=makeDb(); seeded(db,15,[twin("P1","2026-11-08"),twin("P2","2026-11-09")],["f1"]); const D=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=Object.assign({},db.doc(p)); delete d.acquire; return d; }}); const T=makeTab(D); await settle(); T.edit(()=>{}); await T.drain(); return tab(T).falls; };
// 843 2(d): the look after the switch gets no answer; another device switches before this page can say so in the header
S.nolook=async()=>{ const o={}; for(const how of ["said","mute","moved"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const U=makeTab(db); let hush=false; const T=makeTab(how==="said"?db:Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{update:async x=>{
    if(how==="mute"&&hush) return new Promise(()=>{}); if(how==="moved"&&hush){ hush=false; db.failQuery=null; db.leases.clear(); add(U,"u1"); await U.drain(); } return d.update(x); }}); }})); await settle(); hush=true; db.failQuery="resource_exhausted"; add(T,"n1"); await T.drain(); db.failQuery=null; hush=false;
  const h=head(db), a={look:Object.entries(h.look_unanswered||{}).map(([w,x])=>[w===h.writer,x.rev,x.why]),rev:h.rev,calls:h.calls,note:T.note(),ups:db.log.filter(l=>l[0]==="update").map(l=>l[1])};
  db.clock.now+=60000; add(T,"n2"); await T.drain(); const b=Object.values(head(db).look_unanswered).map(x=>x.rev); db.clock.now+=60000; const D=makeTab(db); await settle(); add(D,"d1"); await D.drain(); const c=Object.values(head(db).look_unanswered).map(x=>x.rev);
  db.clock.now+=14*DAY; add(D,"d2"); await D.drain(); o[how]={a,b,c,d:Object.keys(head(db).look_unanswered).length,held:await held(db)}; } return o; };
S.noqueries=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const v=Object.assign({},db); delete v.collection; const T=makeTab(v); await settle(); add(T,"n1"); await T.drain(); const U=makeTab(db); await settle(); db.clock.now+=60000; add(U,"u1"); await U.drain(); return {note:T.note(),other:U.note(),held:await held(db),look:head(db).look_unanswered}; };
// 843 2(e): two warnings on the tab, one press each
S.each=async()=>{ const db=makeDb(); const p=(id,g,ld)=>call(id,{game:g+" away @ "+g+" home",home:g+" home",away:g+" away",log_date:ld}); seeded(db,15,[p("P1","P","2026-11-08"),p("P2","P","2026-11-09"),"s1"],["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain();
  db.clock.now+=60000; const R=await readStore(db); R.L.calls.push(p("Q1","Q","2026-11-08"),p("Q2","Q","2026-11-09")); const txt=JSON.stringify(R.L); db.docs.set(chunkId(R.head,0),Object.assign({},db.docs.get(chunkId(R.head,0)),{data:txt})); db.docs.set("cockpit/ledger",Object.assign({},R.head,{length:txt.length})); add(T,"n1"); await T.drain();
  const at=()=>({lines:warned(T).length,dis:head(db).warnings.map(f=>!!f.dismissed_at),hidden:T.el("ledgerWarn").hidden}), two=at(), first=warned(T)[0], second=warned(T)[1], kids=T.el("ledgerWarn").children.slice(), btn=n=>n.children[1];
  await dismiss(T,0); const focus=T.els.focused===kids[1].children[0]&&kids[1].children[0].tabIndex===-1; await T.drain(); const one={...at(),is:warned(T)[0]===second,same:T.el("ledgerWarn").children[0]===kids[1],focus}; const D=makeTab(db); await settle(); one.other=warned(D).length;
  await dismiss(T,0); const last=T.els.focused===T.el("ledgerKept"); await T.drain(); return {two,one,none:{...at(),last},names:kids.map(n=>[btn(n).textContent,btn(n).attrs["aria-describedby"]===n.children[0].id])}; };
// ... a lease that fails: at the save's start, and at its renewal in the middle of a long write
S.leasefails=async()=>{ const o={}; for(const how of ["start","renewal"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let on=false, n=0; const T=makeTab(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{acquire:async a=>{ if(on&&(how==="start"||++n>1)) throw down("resource_exhausted"); return d.acquire(a); },
    set:async x=>{ await d.set(x); if(how==="renewal"&&p.startsWith("ledger_chunks/")) db.clock.now+=6000; }}); }})); await settle(); const h0=head(db); on=true; T.edit(L=>L.calls.push(call("n1",{memo:"z".repeat(200000)}))); await T.drain(); const note=T.note(), same=JSON.stringify(head(db))===JSON.stringify(h0); on=false; add(T,"n2"); await T.drain(); o[how]={note,same,next:T.note(),held:await held(db)}; } return o; };
"""


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return runner(tmp_path_factory, SCENARIOS + MORE)


# ---- (a) a record that left, whatever the net counts say ----

def test_a_a_record_that_leaves_while_the_save_adds_one_is_counted_and_the_warning_stands(run):
    o = run("left")
    c = o["call"]
    assert c["left"] == {"calls": 1, "fills": 0, "claims": 0} and c["held"]["calls"] == ["P1", "n1", "s1"]
    assert "calls 3 → 3 (1 taken out) · fills 1 → 1" in c["note"] and "calls 3 → 3 (1 taken out)" in c["falls"] and not c["hidden"]
    assert "took records out of the ledger (rev 15 → 17)" in c["falls"] and "The save before it still holds them and stays in the store until" in c["falls"]
    assert [(w["kind"], w["left"], w["before"]["calls"], w["after"]["calls"]) for w in c["warnings"]] == [("fall", c["left"], 3, 3)]
    # the next save: the header's own count is that save's, and the warning still stands
    assert o["next"]["left"] == {"calls": 0, "fills": 0, "claims": 0} and "calls 3 → 3 (1 taken out)" in o["next"]["falls"] and not o["next"]["hidden"]
    f = o["fill"]
    assert f["left"] == {"calls": 0, "fills": 1, "claims": 0} and "fills 2 → 2 (1 taken out)" in f["falls"]


def test_a_an_ordinary_save_and_a_grade_take_nothing_out(run):
    o = run("left")
    for k in ("plain", "graded"):
        assert o[k]["left"] == {"calls": 0, "fills": 0, "claims": 0} and o[k]["hidden"] and "taken out" not in o[k]["note"], k


def test_a_a_call_whose_id_now_names_another_bet_has_left(run):
    o = run("left")["bet"]
    assert o["left"]["calls"] == 1 and "calls 1 → 1 (1 taken out)" in o["falls"]


def test_a_the_count_reads_each_record_and_each_key_once(run):
    keys, empty, twice = run("leftkeys")
    assert keys["claims"] == 1 and empty == {"calls": 0, "fills": 0, "claims": 0} and twice["calls"] == 2


# ---- (b) a request the save needs that never answers ----

NOTHING = "nothing was switched, and it keeps its last whole save"


def test_b_each_request_a_save_needs_has_a_limit_and_the_save_reads_not_saved(run):
    o = run("mute")
    asked = {"lease": "acquire cockpit/ledger", "head": "get cockpit/ledger", "chunkread": "get ledger_chunks/15",
             "chunkwrite": "set ledger_chunks/17_0", "lookbefore": "get cockpit/ledger", "switch": "set cockpit/ledger",
             "lookback": "get cockpit/ledger"}
    assert set(o) == set(asked)
    for k, kind in asked.items():
        r = o[k]
        assert r["before"]["kind"] == kind and r["before"]["saving"], k                # the request hangs: this is the save on main
        assert r["a"]["note"].startswith("store: NOT SAVED") and "no answer in 30 seconds" in r["a"]["note"], k
        assert "this line stays until a save goes through" in r["a"]["note"] and not r["a"]["saving"] and r["a"]["mark"], k
        assert r["a"]["waited"] == 30000 and r["a"]["local"] == ["n1", "s1"], k
        assert r["a"]["same"] == (k != "lookback"), k                                 # nothing was switched, the last case apart
        # the next edit saves both, and the line goes
        assert r["b"]["held"]["calls"] == ["n1", "n2", "s1"] and "no answer" not in r["b"]["note"], k
        # the request answers after all: whatever it did to the store, the page's own records are there again
        assert r["end"]["calls"] == ["n1", "n2", "s1"] and "NOT SAVED" not in r["note"], k
    assert o["switch"]["over"]["calls"] == ["n1", "s1"]                                # it landed over the later save
    for k in ("head", "chunkread"):
        assert "the store could not be read whole (no answer in 30 seconds): nothing was sent to it" in o[k]["a"]["note"], k
    for k in ("chunkwrite", "lookbefore"):
        assert "the store did not answer this save (no answer in 30 seconds): " + NOTHING in o[k]["a"]["note"], k
    for k in ("switch", "lookback"):
        assert "NOT SAVED, as far as this page can tell" in o[k]["a"]["note"] and "it may or may not stand" in o[k]["a"]["note"], k


def test_b_the_first_read_of_the_store_has_one_too(run):
    o = run("muteload")
    assert "loading" in o["loading"] and "could not read the private store" in o["a"] and "(no answer in 30 seconds)" in o["a"]
    assert o["held"]["calls"] == ["n1", "n2", "s1"] and "no answer" not in o["b"]


def test_b_an_edit_made_while_the_save_waits_is_saved_when_the_limit_passes(run):
    o = run("mutewait")
    assert o["mid"]["calls"] == ["s1"] and o["held"]["calls"] == ["n1", "n2", "s1"] and "NOT SAVED" not in o["note"]


def test_b_the_line_says_where_the_edits_are_when_the_browser_refused_them(run):
    assert "only this open page holds the last edits, so do not close it" in run("mutefull")


def test_b_a_switch_that_lands_after_its_limit_is_looked_at_and_the_line_goes(run):
    o = run("mutelate")
    assert "it may or may not stand" in o["a"] and o["was"]["calls"] == ["s1"] and o["landed"]["calls"] == ["n1", "s1"]
    assert o["end"]["calls"] == ["n1", "s1"] and "may or may not stand" not in o["note"] and "saved" in o["note"]


# ---- (c) the 14 days, by the store's own time ----

def test_c_a_device_whose_clock_is_wrong_deletes_no_fresh_set_and_dates_by_the_stores(run):
    for off, o in run("ahead").items():
        a, b, c = o["a"], o["b"], o["c"]
        assert [k[0] for k in a["kept"]] == [15, 17, 19, 21] and a["there"] == 4 and a["sets"] == 5, off      # three fresh sets were deleted here
        assert all(k[1] == "store" for k in a["kept"]) and a["clock"] == "store" and a["by"] == 0, off
        assert "deleted" not in a["note"], off
        assert [k[0] for k in b["kept"]] == [15, 17, 19, 21, 23] and b["there"] == 5, off
        assert [k[0] for k in c["kept"]] == [25] and c["sets"] == 2, off                  # and 14 days on, all of them go
        assert o["held"]["calls"] == ["a1", "n1", "n2", "n3", "r1", "r2", "s1"], off


def test_c_a_save_that_does_not_know_the_stores_time_deletes_nothing(run):
    for how, o in run("notime").items():
        a, b, c = o["a"], o["b"], o["c"]
        assert a["clock"] == "device" and len(a["kept"]) == 3 and a["there"] == 3, how    # two of them more than 14 days old
        assert "the store's own time is not known to this save: nothing old was deleted" in a["note"], how
        # the next save knows it: what was old by the store's time goes, what the other save dated starts now
        assert [k[1] for k in b["kept"]] == ["store", "store"] and b["sets"] == 3 and "not known to this save" not in b["note"], how
        assert len(c["kept"]) == 1 and c["sets"] == 2 and "2 chunk set(s) more than 14 days old deleted" in c["note"], how
        assert o["held"]["calls"] == ["a1", "n1", "n2", "r1", "r2", "s1"], how


def test_c_a_set_of_the_journal_stays_until_a_save_that_knows_the_stores_time(run):
    """843 2(c): "a save that does not know the store's time deletes nothing": the sweep's own guard, on a set the store dated."""
    o = run("journaltime")
    for how, clock, there in (("no lease", "device", 1), ("no end", "device", 1), ("known", "store", 0)):
        assert o[how] == {"marks": ["store"], "was": 1, "there": there, "saved": True, "clock": clock}, how


def test_c_the_dates_of_an_earlier_build_start_at_the_first_save_that_knows_the_stores_time(run):
    o = run("unmarked")
    assert "Earlier saves kept in the store: 2" in o["line"]["kept"]
    assert len(o["a"]["kept"]) == 3 and o["a"]["there"] == 3 and all(k[1] == "store" for k in o["a"]["kept"])
    assert len(o["b"]["kept"]) == 4 and len(o["c"]["kept"]) == 2 and o["c"]["sets"] == 3


def test_c_a_write_that_never_switched_is_not_deleted_by_a_clock_set_ahead(run):
    o = run("journalahead")
    assert o == {"n": 2, "a": 3, "held": {"calls": ["n1", "s1"], "fills": ["f1"], "claims": ["k1", "k2"]}, "marks": ["store"]}


def test_c_a_fall_gives_no_date_the_store_did_not_give(run):
    assert "stays in the store for 14 days at least." in run("falldate")


# ---- (d) the look that gets no answer ----

def test_d_a_look_that_gets_no_answer_is_in_the_header_for_14_days(run):
    o = run("nolook")
    r = o["said"]                                                                      # at once, in the header of the save that looked
    assert r["a"]["look"] == [[True, 17, "resource_exhausted"]] and r["a"]["rev"] == 17 and r["a"]["ups"] == ["cockpit/ledger"]
    assert "did not say whether another device saved meanwhile (resource_exhausted)" in r["a"]["note"]
    assert o["mute"]["a"]["look"] == []                                                # the store did not take it: the next save's header says it
    for k, r in o.items():
        assert r["b"] == [17] and r["c"] == [17] and r["d"] == 0, k                    # carried by every device's save, then dropped


def test_d_the_word_goes_into_the_header_that_stands_and_changes_nothing_else_in_it(run):
    r = run("nolook")["moved"]
    assert r["a"]["look"] == [[False, 17, "resource_exhausted"]] and r["a"]["rev"] > 17 and r["a"]["calls"] == 3
    assert r["held"]["calls"] == ["d1", "d2", "n1", "n2", "s1", "u1"]


def test_d_a_runtime_with_no_queries_says_so_in_the_note(run):
    o = run("noqueries")
    assert "this runtime offers no queries (db.collection): whether another device saved meanwhile was not asked, and cannot be" in o["note"]
    assert "no queries" not in o["other"] and o["look"] == {} and o["held"]["calls"] == ["n1", "s1", "u1"]


# ---- (e) one warning a press; the lease in its own words ----

def test_e_each_warning_is_dismissed_on_its_own(run):
    o = run("each")
    assert o["two"] == {"lines": 2, "dis": [False, False], "hidden": False}
    # the other stands, on its own line and not drawn again, here and on another device; the focus goes to its words and not to its
    # button, or a key held down would dismiss it too
    assert o["one"] == {"lines": 1, "dis": [True, False], "hidden": False, "is": True, "same": True, "focus": True, "other": 1}
    assert o["none"] == {"lines": 0, "dis": [True, True], "hidden": True, "last": True}
    assert o["names"] == [["Dismiss", True], ["Dismiss", True]]


def test_e_a_lease_that_fails_is_told_in_its_own_words(run):
    for how, rest in (("start", "nothing was sent to it"),
                      ("renewal", "nothing was switched, and it keeps its last whole save")):
        o = run("leasefails")[how]
        line = f"the store did not give this page its lease, by which one page writes at a time (resource_exhausted): {rest}"
        assert o["note"].startswith("store: NOT SAVED · ") and line in o["note"] and "this line stays until a save goes through" in o["note"], how
        assert "could not be read" not in o["note"] and o["same"], how
        assert "NOT SAVED" not in o["next"] and o["held"]["calls"] == ["n1", "n2", "s1"], how
    lease = run("mute")["lease"]["a"]["note"]
    assert "its lease, by which one page writes at a time (no answer in 30 seconds): nothing was sent to it" in lease and "not read" not in lease
