"""THE COCKPIT'S LEDGER STORE, THE MERGE'S RULES OF ADDENDUM 847 ITEMS 2 AND 3(c) AND ADDENDUM 850 ITEM 1 (ARCHITECT
2026-12-31 10:01 and 10:29 ET, #1399), with three edges of 843 item 2's fixes. Verbatim, the parts tested here:
847 3(c) "A CLOSING REFERENCE STANDS OVER ITS ABSENCE, as a fill does: a graded copy that has none takes it; where two
differ, the later stamp's stays and the other is set aside and counted."
850 1(a) "Where a graded copy takes a press or a reference, the moves from the claim and from the execution price are
computed again from the stored close, by the function the grade uses."
850 1(c) "EQUAL MATCH IDS ARE ONE BET WHATEVER THE KICKOFFS ... The hour decides where an id is missing on either side, or
where the two ids differ, since the two machines number one game apart."
847 2(d) "At a merge or an import the two meet under the same rule as two versions of one record, before the collapse drops
one: the kept copy takes the fill and the press, by (b) where it is graded. Which copy is kept is as today, and the note
names it."
847 2(g) "Two settlements that differ: the later stamp's stands whole, and the other's legs are set aside and counted."
850 1(d) "The settled ticket stands whole, by 847 item 2(g), and the void leg is set aside and counted; against a ticket
still open the void stands, by 2(c)(iv)."

Two versions meet in four ways: at a save after another device's, at an import of the later one ("file") or of the earlier
one ("older"), and in two tabs of one browser. The harness is that of test_cockpit_store_315 to test_cockpit_merge_834e;
one node run makes every result here. Every record is invented.
"""
import json
import os
import shutil
import subprocess

import pytest

import test_cockpit_store_315 as base
from test_cockpit_merge_834e import SCENARIOS

MORE = r"""
const Q={}, short=c=>({id:c.id,status:c.status,result:c.result??null,back:c.units_returned??null,cback:c.claim_units_returned??null,ticket:c.ticket_result??null,fill:c.fill_price??null,early:c.exec_mode==="operator_early",exec:c.exec_market_p??null,
  close:c.close_ref?c.close_ref.q_close:null,moves:c.close_ref?["ref_move_claim","ref_move_relog","quoted_edge_relog"].map(k=>c.close_ref[k]):null});
const seen=async(db,T,said)=>({s:(await readStore(db)).L.calls.map(short),aside:((setAside(T)||{}).calls||[]).map(short),said:said||T.note()});
// a: the earlier version of the calls, b: the later one
const at=(cs,m)=>cs.map(c=>({...clone(c),updated_at:AT(m)})), seedOf=cs=>{ const db=makeDb(); seedStore(db,book(cs,[],{rev:15}),15); return db; };
const WAYS={
  save:async(a,b)=>{ const db=seedOf([]), A=makeTab(db), B=makeTab(db); await settle(); later(db); A.edit(L=>{ L.calls=clone(a); }); await A.drain(); later(db); B.edit(L=>{ L.calls=clone(b); }); await B.drain(); return seen(db,B); },
  file:async(a,b)=>{ const db=seedOf(at(a,0)), T=makeTab(db); await settle(); db.clock.now+=600000; const said=await bring(T,at(b,5)); await T.drain(); return seen(db,T,said); },
  older:async(a,b)=>{ const db=seedOf(at(b,5)), T=makeTab(db); await settle(); db.clock.now+=600000; const said=await bring(T,at(a,0)); await T.drain(); return seen(db,T,said); },
  tabs:async(a,b)=>{ const db=seedOf([]), T=makeTab(db); await settle(); later(db); T.edit(L=>{ L.calls=clone(a); }); const L=T.local(); Object.assign(L,{calls:at(b,3),updated_at:AT(3),rev:L.rev+1}); T.store.set(KEY,JSON.stringify(L)); T.ev("loadLedger()"); await T.drain(); return seen(db,T); }};
const meet=async(a,b)=>{ const o={}; for(const [k,f] of Object.entries(WAYS)) o[k]=await f(a,b); return o; };
const GR={...GRADE,claim_units_returned:2.0833}, CL={claim_at:AT(-60),claim_market_p:0.48}, s1=x=>[pos({...CL,...x})], r4=x=>+x.toFixed(4);
const closing=q=>({close_ref:{version:"v",q_close:q,fair:{HOME:q},close_at:"2026-11-20T17:55:00Z",close_source:"feed",ref_move_claim:r4(q-0.48),ref_move_relog:r4(q-0.5),quoted_edge_relog:r4(q-0.52)}});

// 847 3(c), 850 1(a): the closing reference and its moves
Q.close=async()=>({lacks:await meet(s1({...GR,...closing(0.55)}),s1(GR)), differ:await meet(s1({...GR,...closing(0.55)}),s1({...GR,...closing(0.57)})),
  press:await meet(s1({...GR,...closing(0.55)}),s1({...EARLY,claim_at:AT(-90),claim_market_p:0.4})), ref:await meet(s1({...GR,...closing(0.55)}),s1({...GR,...EARLY,units_returned:2.2727}))});
// 850 1(c): the earlier version holds a fill; [match id, kick-off] of each
Q.bet=async()=>{ const D="2026-11-20", K=h=>`${D}T${h}:00Z`, o={}; for(const [k,a,b] of [["moved",[11,K("18:00")],[11,K("20:00")]],["missing",[11,K("18:00")],[null,K("18:30")]],["missing2h",[11,K("18:00")],[null,K("20:00")]],
  ["two",[11,K("18:00")],[12,K("18:30")]],["two2h",[11,K("18:00")],[12,K("20:00")]],["neither",[null,D],[null,D]],["half",[11,D],[null,K("18:00")]]]) o[k]=await meet(s1({...FILL,match_id:a[0],kickoff:a[1]}),s1({match_id:b[0],kickoff:b[1],market_p:0.6})); return o; };
// 847 2(d): one position logged on two days, a call and a two-leg ticket
const copy=(id,x)=>[pos({id,game:"P away @ P home",log_date:id==="K1"?"2026-11-08":"2026-11-09",...x})];
const legs=(x,y,d)=>[x,y||x].map((z,i)=>pos({id:(d?"T"+d:"")+"L"+(i+1),game:`g${i} a @ g${i} h`,log_date:"2026-11-0"+(d||9),call_type:"parlay_leg",parlay_id:`P-2026-11-0${d||9}-g0+g1`,match_id:i+1,...z}));
const WON={...GRADE,ticket_result:"win",units_returned:4}, LOST={...LOSS,ticket_result:"loss"}, VOID={status:"void",void_redated:"void: re-dated"}, PRESS={...FILL,...EARLY};
Q.copies=async()=>({open:await meet(copy("K1"),copy("K2",PRESS)), graded:await meet(copy("K1",GRADE),copy("K2",PRESS)), gradedlater:await meet(copy("K1",FILL),copy("K2",GRADE)),
  prices:await meet(copy("K1",FILL),copy("K2",{...FILL,fill_price:0.49})), ticket:await meet(legs(WON,null,8),legs(PRESS,null,9))});
// a ticket pressed on a page that is closed before its save, graded by another device, and met again at that page's next load, which merges twice
Q.reload=async()=>{ const db=seedOf(at(legs({}),0)), A=makeTab(db), B=makeTab(db); await settle(); later(db); B.edit(L=>{ for(const c of L.calls) Object.assign(c,EARLY); }); B.timers.clear(); later(db); A.edit(L=>{ for(const c of L.calls) Object.assign(c,WON); }); await A.drain(); later(db); const C=makeTab(db,{local:Object.fromEntries(B.store)}); await settle(); await C.drain(); return {...await seen(db,C),count:head(db).aside}; };
// 847 2(g), 850 1(d): a ticket is one bet
Q.ticket=async()=>({settled:await meet(legs(WON),legs(LOST,{...LOST,result:"win"})), voidleg:await meet(legs(WON),legs(VOID,{})), openvoid:await meet(legs(VOID,{}),legs({result:"win",graded_date:"2026-11-20"},{}))});

// 843 item 2(b): a store that answers no switch in time, and makes each one after that
Q.late=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let slow=true; const wait=[], T=makeTab(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(slow&&p==="cockpit/ledger") await new Promise(r=>wait.push(r)); return d.set(x); }}); }}));
  await settle(); add(T,"n1"); const o={made:[]}; for(let k=0;k<7;k++){ await T.drain(); while(wait.length) wait.shift()(); await settle(); o.made.push(switches(db)); } Object.assign(o,{note:T.note(),timers:T.timers.size,held:await held(db)}); slow=false; add(T,"n2"); await T.drain(); return {...o,next:T.note(),end:await held(db)}; };
// 843 item 2(d): two tabs of one browser, a look with no answer in the one, whose header did not take the word
Q.look=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let mute=true; const V=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{update:async x=>{ if(mute) throw down(); return d.update(x); }}); }});
  const A=makeTab(V); await settle(); const B=makeTab(V); share(A,B); await settle(); const o=[], step=async(T,n)=>{ later(db); add(T,n); await T.drain(); o.push(Object.values(head(db).look_unanswered||{}).map(x=>x.rev)); };
  db.failQuery="resource_exhausted"; await step(A,"a1"); db.failQuery=null; mute=false; await step(B,"b1"); await step(A,"a2"); await step(B,"b2"); return o; };
// 843 item 2(e): two warnings, and a double click on the first one's button: its second half meets the line that moved up
Q.twice=async()=>{ const o={}, p=(id,g,d)=>call(id,{game:g,home:g+"h",away:g+"a",log_date:"2026-11-0"+d}); for(const k of ["double","slow"]){ const db=makeDb(); seeded(db,15,[p("P1","P",8),p("P2","P",9)],[]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain();
  T.ev("ledgerWarnMade({id:'w2',kind:'again',at:'2026-11-09T12:00:00.000Z',rev:17})"); const n=[warned(T).length], hit=e=>{ for(const f of T.el("ledgerWarn").children[0].children[1].listeners.click) f(e); n.push(warned(T).length); };
  hit({detail:1}); hit({detail:k==="double"?2:1}); await T.drain(); o[k]={n,open:head(db).warnings.filter(f=>!f.dismissed_at).map(f=>f.kind)}; } return o; };

// seeded random merges: one ledger, then two devices' acts on it in the order of the clock, and the two merged at a load and its save
Q.random=async()=>{ const T0=makeTab(makeDb()); await settle(); const F=T0.ev("({ret:gradeReturns,tret:ticketReturns,moves:closeMoves})"), o={runs:0,aside:0,missing:[],lost:[],off:[]};
  const rng=s=>()=>{ s=s+0x6D2B79F5|0; let t=Math.imul(s^s>>>15,1|s); t=t+Math.imul(t^t>>>7,61|t)^t; return ((t^t>>>14)>>>0)/4294967296; };
  const held=c=>{ const v=["result","ticket_result","units_returned","claim_units_returned","order_type","fill_price"].filter(k=>c[k]!=null).map(k=>[k,c[k]]); if(c.status==="graded") v.push(["status","graded"]);
    if(c.exec_mode==="operator_early") for(const k of ["exec_mode","executed_at","exec_market_p","exec_cost"]) v.push([k,c[k]]); if(c.close_ref) for(const k of ["q_close","close_source"]) v.push([k,c.close_ref[k]]); return v.map(x=>JSON.stringify(x)); };
  for(let seed=1;seed<=300;seed++){ const r=rng(seed), one=a=>a[Math.floor(r()*a.length)]; let clock=0;
    const mk=(id,g,x)=>{ const p=one([0.4,0.5,0.62]); return pos({id,game:g,match_id:one([11,null]),market_p:p,exec_market_p:p,exec_cost:r4(p+0.02),...(r()<0.5?{claim_at:AT(-90),claim_market_p:p}:{}),...x}); };
    const A=[mk("c1","c1 a @ h"),mk("c2","c2 a @ h"),...legs({},{})], B=clone(A); if(r()<0.5){ A.push(mk("K1","P a @ h",{log_date:"2026-11-08"})); B.push(mk("K2","P a @ h",{log_date:"2026-11-09"})); } if(r()<0.4){ A.push(...legs({},{},7)); B.push(...legs({},{},8)); }
    const act=L=>{ const c=one(L), t=AT(++clock), g=c.parlay_id?L.filter(x=>x.parlay_id===c.parlay_id):[c], open=g.filter(x=>x.status==="open"), k=one(["fill","press","price","grade","grade","grade","void","move"]), to=(xs,f)=>{ for(const x of xs) Object.assign(x,f(x),{updated_at:t}); }; if(c.status!=="open") return; const f=one([0.47,0.49]), q=one([0.55,0.57]);
      if(k==="fill") to(open,()=>({order_type:"limit",fill_price:f,fill_recorded_at:t})); if(k==="press"&&c.exec_mode!=="operator_early") to(open,x=>({exec_mode:"operator_early",executed_at:t,exec_market_p:x.market_p,exec_cost:r4(x.market_p+0.02)}));
      if(k==="price") to(open,()=>({market_p:one([0.44,0.6]),match_id:c.parlay_id?c.match_id:one([11,12,null])})); if(k==="move"&&!c.parlay_id) to([c],()=>({kickoff:one(["2026-11-20T20:00:00Z","2026-11-20"])})); if(k==="void"&&c.result==null) to([c],()=>VOID);
      if(k==="grade"&&c.result==null){ to([c],()=>({result:one(["win","win","loss"])})); if(!c.parlay_id){ to([c],()=>({status:"graded",...F.ret(c)})); if(r()<0.6) to([c],()=>({close_ref:{q_close:q,fair:{HOME:q},close_source:one(["x","y"]),...F.moves(c,q)}})); } }
      const live=g.filter(x=>!x.void_redated); if(c.parlay_id&&live.length&&(live.every(x=>x.result)||live.some(x=>x.result==="loss"))) to(live,()=>({status:"graded",...F.tret(g)})); };
    for(let i=0,n=3+Math.floor(r()*8);i<n;i++) act(r()<0.5?A:B);
    const db=seedOf(A), T=makeTab(db,{local:{[KEY]:JSON.stringify(book(B,[],{rev:16}))}}); await settle(); await T.drain(); const S1=(await readStore(db)).L.calls, away=(setAside(T)||{calls:[]}).calls; o.runs++; o.aside+=away.length>0;
    for(const x of A.concat(B)){ const y=S1.find(c=>c.id===x.id), z=[y,...away.filter(c=>c.id===x.id)].filter(Boolean); if(!z.length) o.missing.push([seed,x.id]); for(const v of held(x)) if(!z.some(c=>held(c).includes(v))) o.lost.push([seed,x.id,v]); }
    for(const y of S1) if(y.status==="graded"&&!y.parlay_id){ const m=y.close_ref?F.moves(y,y.close_ref.q_close):{}; if(Object.entries(F.ret(y)).some(([k,v])=>y[k]!==v)||Object.entries(m).some(([k,v])=>y.close_ref[k]!==v)) o.off.push([seed,y.id]); } }
  return o; };
(async()=>{ const o={}; for(const k of Object.keys(Q)) o[k]=await Q[k](); process.stdout.write(JSON.stringify(o)); })().catch(e=>{ console.error(e); process.exit(1); });
"""

WAYS = ("save", "file", "older", "tabs")
OTHER = "⚠ {} other version(s) of a record"
ALONE = "(1 by its id and pick alone: no clock time on both, no match id on both)"


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    d, html = tmp_path_factory.mktemp("cockpit847rules"), base._html()
    own = [base._line(html, "const PLACEHOLDER_LABEL=")] + [base._fn(html, n) for n in (
        "movedLeg", "redatedLabel", "upsertCalls", "importLedgerDoc", "importApply")]
    (d / "page.js").write_text(base._page_code(), encoding="utf-8")
    (d / "run.js").write_text(f"const CSV_CONTROL='', ACTS='', IMPORT={json.dumps(chr(10).join(own))};\n"
                              + base.HARNESS.split("const S = {};")[0] + SCENARIOS + MORE, encoding="utf-8")
    r = subprocess.run([node, str(d / "run.js"), str(d / "page.js")], capture_output=True, text=True, timeout=120,
                       env={**os.environ, "TZ": "UTC", "LC_ALL": "en_US.UTF-8"})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _is(c, **want):
    assert {k: c[k] for k in want} == want, c


# ---- 847 3(c) and 850 1(a): the closing reference ----

@pytest.mark.parametrize("way", WAYS)
def test_a_closing_reference_stands_over_its_absence(got, way):
    """847 3(c): "a graded copy that has none takes it"; nothing is set aside for it."""
    o = got["close"]["lacks"][way]
    _is(o["s"][0], status="graded", close=0.55, moves=[0.07, 0.05, 0.03], back=2)
    assert o["aside"] == [] and "⚠" not in o["said"]


@pytest.mark.parametrize("way", WAYS)
def test_of_two_closing_references_the_later_stays_and_the_other_is_set_aside_and_counted(got, way):
    """847 3(c): "where two differ, the later stamp's stays and the other is set aside and counted"."""
    o = got["close"]["differ"][way]
    assert [c["close"] for c in o["s"]] == [0.57] and [c["close"] for c in o["aside"]] == [0.55]
    assert OTHER.format(1) in o["said"]


@pytest.mark.parametrize("way", WAYS)
def test_a_graded_call_that_takes_a_press_has_its_moves_computed_again(got, way):
    """850 1(a): by the press's prices (0.44, cost 0.46) and the claim it brings (0.4); the old figures are set aside."""
    o = got["close"]["press"][way]
    _is(o["s"][0], status="graded", early=True, exec=0.44, back=2.2727, cback=2.5, close=0.55, moves=[0.15, 0.11, 0.09])
    assert [(c["early"], c["back"], c["moves"]) for c in o["aside"]] == [(False, 2, [0.07, 0.05, 0.03])] and OTHER.format(1) in o["said"]


@pytest.mark.parametrize("way", WAYS)
def test_a_graded_call_that_takes_a_reference_has_the_moves_of_its_own_prices(got, way):
    """850 1(a): the reference comes from a copy at another execution price; its moves do not come with it."""
    _is(got["close"]["ref"][way]["s"][0], early=True, back=2.2727, close=0.55, moves=[0.07, 0.11, 0.09])


# ---- 850 1(c): one bet or two ----

@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("case", ["moved", "missing", "two", "neither", "half"])
def test_a_fill_is_carried_between_two_versions_of_one_bet(got, case, way):
    """850 1(c): one match id though the kick-off moved by two hours; a missing id, or two, within the hour; no test (2(e))."""
    o = got["bet"][case][way]
    assert [c["fill"] for c in o["s"]] == [0.47] and o["aside"] == []


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("case", ["missing2h", "two2h"])
def test_nothing_is_carried_where_the_hour_says_two_bets(got, case, way):
    """850 1(c): "The hour decides where an id is missing on either side, or where the two ids differ"."""
    o = got["bet"][case][way]
    assert [c["fill"] for c in o["s"]] == [None] and [c["fill"] for c in o["aside"]] == [0.47] and OTHER.format(1) in o["said"]


@pytest.mark.parametrize("way", WAYS)
def test_the_note_counts_the_pairs_that_no_test_could_tell_apart(got, way):
    """847 2(e): "Where neither test can be made the two are one bet, as built, and the note counts it.\""""
    for case, o in got["bet"].items():
        assert (ALONE in o[way]["said"]) == (case in ("neither", "half")), (case, o[way]["said"])


# ---- 847 2(d): two copies of one position ----

@pytest.mark.parametrize("way", WAYS)
def test_the_kept_copy_of_a_position_takes_what_the_dropped_one_held(got, way):
    """847 2(d): the kept copy (graded first, then the earliest log) is named, and the dropped one is set aside."""
    want = {"open": ("K1", "K2", dict(status="open", fill=0.47, early=True, exec=0.44)),
            "graded": ("K1", "K2", dict(status="graded", result="win", fill=0.47, early=True, exec=0.44, back=2.2727)),
            "gradedlater": ("K2", "K1", dict(status="graded", result="win", fill=0.47, back=2)),
            "prices": ("K1", "K2", dict(status="open", fill=0.49))}
    for k, (kept, gone, c) in want.items():
        o = got["copies"][k][way]
        assert [x["id"] for x in o["s"]] == [kept], k
        _is(o["s"][0], **c)
        assert f"kept {kept} over {gone}" in o["said"] and gone in [x["id"] for x in o["aside"]], (k, o["said"])
    # the kept copy's own version, with the old return or the earlier price, is set aside beside the dropped one
    assert [x["back"] for x in got["copies"]["graded"][way]["aside"] if x["id"] == "K1"] == [2]
    assert [x["fill"] for x in got["copies"]["prices"][way]["aside"] if x["id"] == "K1"] == [0.47]


@pytest.mark.parametrize("way", WAYS)
def test_a_settled_ticket_takes_the_press_of_its_other_copy_whole(got, way):
    """847 2(d) with 2(b): "A ticket is computed again whole": two legs at 0.44."""
    o = got["copies"]["ticket"][way]
    assert [c["id"] for c in o["s"]] == ["T8L1", "T8L2"] and "kept T8L1 over T9L1; T8L2 over T9L2" in o["said"]
    for c in o["s"]:
        _is(c, status="graded", ticket="win", early=True, exec=0.44, fill=0.47, back=5.1653)
    assert sorted((c["id"], str(c["back"])) for c in o["aside"]) == [("T8L1", "4"), ("T8L2", "4"), ("T9L1", "None"), ("T9L2", "None")]


def test_a_ticket_computed_again_is_not_set_aside_as_it_now_stands(got):
    """Its version with the old return is; the one the ledger holds is no other version, however often the two are merged."""
    o = got["reload"]
    for c in o["s"]:
        _is(c, status="graded", early=True, exec=0.44, back=5.1653)
    assert [(c["id"], c["back"]) for c in o["aside"]] == [("L1", 4), ("L2", 4)] and o["count"] == {"calls": 2, "fills": 0}


# ---- 847 2(g) and 850 1(d): a ticket is one bet ----

@pytest.mark.parametrize("way", WAYS)
def test_of_two_settlements_of_a_ticket_the_later_stands_whole(got, way):
    """847 2(g): all the legs are the later one's, and the other's are set aside and counted."""
    o = got["ticket"]["settled"][way]
    assert [(c["result"], c["ticket"], c["back"]) for c in o["s"]] == [("loss", "loss", 0), ("win", "loss", 0)]
    assert [(c["id"], c["ticket"], c["back"]) for c in o["aside"]] == [("L1", "win", 4), ("L2", "win", 4)] and OTHER.format(2) in o["said"]


@pytest.mark.parametrize("way", WAYS)
def test_a_settled_ticket_stands_whole_over_a_later_void_leg(got, way):
    """850 1(d): "The settled ticket stands whole ... and the void leg is set aside and counted"."""
    o = got["ticket"]["voidleg"][way]
    assert [(c["status"], c["ticket"], c["back"]) for c in o["s"]] == [("graded", "win", 4)] * 2
    assert [(c["id"], c["status"]) for c in o["aside"]] == [("L1", "void")] and OTHER.format(1) in o["said"]


@pytest.mark.parametrize("way", WAYS)
def test_a_void_leg_stands_against_a_ticket_still_open(got, way):
    """850 1(d): "against a ticket still open the void stands": the later copy's result is set aside and counted."""
    o = got["ticket"]["openvoid"][way]
    assert [(c["status"], c["result"]) for c in o["s"]] == [("void", None), ("open", None)]
    assert [(c["id"], c["result"]) for c in o["aside"]] == [("L1", "win")] and OTHER.format(1) in o["said"]


# ---- 843 item 2: three edges of its fixes ----

def test_a_switch_that_lands_late_is_looked_at_again_three_times_and_then_the_line_stays(got):
    """843 2(b): "when it passes, the save reads NOT SAVED with the line that stays"; the page writes no more by itself."""
    o = got["late"]
    assert o["made"] == [1, 2, 3, 4, 4, 4, 4] and o["timers"] == 0 and o["held"]["calls"] == ["n1", "s1"]
    assert o["note"].startswith("store: NOT SAVED, as far as this page can tell · ⚠ ")
    assert "it may or may not stand" in o["note"] and "this line stays until a save goes through" in o["note"]
    assert "stand" not in o["next"] and o["end"]["calls"] == ["n1", "n2", "s1"]                # a save that is answered in time ends it


def test_two_tabs_of_one_browser_count_one_look_once(got):
    """843 2(d): a look with no answer "is written into the header": both tabs carry the word, and it is there once."""
    assert got["look"] == [[], [17], [17], [17]]


def test_the_second_half_of_a_double_click_dismisses_no_other_warning(got):
    """843 2(e): "each warning is dismissed on its own"; two presses, one after the other, dismiss two."""
    assert got["twice"] == {"double": {"n": [2, 1, 1], "open": ["again"]}, "slow": {"n": [2, 1, 0], "open": []}}


# ---- every rule together ----

def test_three_hundred_random_merges_lose_no_record_and_no_value(got):
    """834 1(e): a record "never goes back ... the other is set aside and counted in the note, never dropped": each id, and
    each value of a result, a fill, an early execution or a closing reference, is on the kept record or set aside."""
    o = got["random"]
    assert (o["runs"], o["missing"], o["lost"], o["off"]) == (300, [], [], []) and o["aside"] > 100
