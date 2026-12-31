"""THE COCKPIT'S STORE, ADDENDUM 843 ITEM 2 (ARCHITECT 2026-12-31 09:37 ET, #1399): five things the read of PR A found, as
one fix round in PR B. Verbatim, the parts tested here: (a) "the header counts the records that left the live ledger in a
save, by any rule, and where that count is above zero the warning stands until dismissed, whatever the net counts say."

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
