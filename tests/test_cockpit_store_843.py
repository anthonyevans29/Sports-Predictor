"""THE COCKPIT'S STORE, ADDENDUM 843 ITEM 2 (ARCHITECT 2026-12-31 09:37 ET, #1399): five things the read of PR A found, as
one fix round in PR B. Verbatim, the parts tested here: (a) "the header counts the records that left the live ledger in a
save, by any rule, and where that count is above zero the warning stands until dismissed, whatever the net counts say."
(b) "Each such request gets a time limit; when it passes, the save reads NOT SAVED with the line that stays."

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
