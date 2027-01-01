"""Record fill, Dedupe and the leg audit wait for the store's read (ARCHITECT 2026-12-31 20:28 ET, addendum 869 item 3; #1450,
#1399): "So 856 item 3(a)'s words stand as I wrote them: every act of the page that writes to the ledger."

The page's script runs whole here, under node, with a made-up store and clock: the helpers are those of
test_cockpit_store_847_review. Every record is invented."""
import json
import os
import re
import shutil
import subprocess

import pytest

import test_cockpit_store_315 as base
from test_cockpit_merge_834e import SCENARIOS
from test_cockpit_store_847_first import DOM
from test_cockpit_store_847_more import FILES, MORE
from test_cockpit_store_847_review import MINE

HELPERS = MINE[:MINE.index("// Execute now pressed while the claims")]
KEEP = re.search(r"^const KICK=.*$", MINE, re.M).group(0)
ACTS = HELPERS + KEEP + r"""
// Record fill pressed on a row: the boxes as typed, and the rows as the page drew them. Each redraw empties the boxes
const boxes=T=>{ if(T.boxes) return T; const open=T.el("openList"), qs=T.document.querySelectorAll; let html=open.innerHTML; const make=()=>{ T.boxes=[...html.matchAll(/class="(fillType|fillPx)" data-id="([^"]*)"/g)].map(m=>({className:m[1],dataset:{id:m[2]},value:"",focus(){ T.document.activeElement=this; }})); }; make(); T.qs=qs;
  Object.defineProperty(open,"innerHTML",{get:()=>html,set(h){ html=h; make(); }}); T.document.querySelectorAll=s=>s==="#openList tr[data-id]"?(T.rows||drawn(T)):/fillType|fillPx/.test(s)?T.boxes.filter(b=>s.includes(b.className)):qs(s); return T; };
const box=(T,id)=>["fillType","fillPx"].map(k=>(T.boxes.find(b=>b.className===k&&b.dataset.id===id)||{}).value);
const fill=(T,px,id="p",type="limit")=>{ boxes(T); for(const [k,v] of [["fillType",type],["fillPx",px]]) T.boxes.find(b=>b.className===k&&b.dataset.id===id).value=v; return start(Promise.resolve(click(T,".fillBtn",button(id)))); };
const filled=async(T,px,id,type)=>{ const d=fill(T,px,id,type); await settle(); await T.drain(); return d(); };
const has=c=>c&&[c.order_type??null,c.fill_price??null,c.market_p,c.exec_market_p,c.status], all=async db=>(await last(db)).calls.map(has), rowsOf=cs=>cs.map(c=>[c.id,c.pick,c.status,c.fill_price??null]);
// a page open since minute 12 with its rows drawn; the store then changes: by another page (d), or written by hand (theirs)
const stale=async({mine:l,d,theirs,how})=>{ const db=fresh(); if(l) seedStore(db,book(l,[],{rev:15}),15); const [z,T]=slow(db,how); at(db,12); await settle(); boxes(T); at(db,20); if(d){ const D=boxes(wtab(db)); await settle(); await d(D); await D.drain(); } if(theirs) seedStore(db,book(theirs,[],{rev:40}),40); at(db,30); return [db,T,z]; };
const asides=T=>((setAside(T)||{}).calls||[]).map(c=>[c.id,c.fill_price??null,c.market_p]);
const two=async(mine,theirs,id="p",px="0.49")=>{ const [db,T]=await stale({mine,theirs}), done=await filled(T,px,id); return {done,said:line(T),now:rowsOf((await last(db)).calls),aside:asides(T)}; };
const G1="2026-11-09T17:05:00Z", G2="2026-11-09T23:05:00Z";

// 869's run: a page open since before another device's load records a fill; the bet is then executed, and won
Q.run=async()=>{ const [db,T]=await stale({d:D=>desk(D,20,0.58)}); const done=await filled(T,"0.49"), a={done,said:line(T),now:await all(db),box:box(T,"p"),row:drawn(T)[0].dataset.f,aside:asides(T).length,same:JSON.stringify((await last(db)).calls)===JSON.stringify(T.local().calls)};
  at(db,31); T.document.querySelectorAll=T.qs; await hit(T,"p"); const b={said:line(T),now:await all(db)}; await run(T,pick(T,"resultsFile",RES([11,"p"]))); return {a,b,back:P(await last(db)).units_returned}; };
Q.fills=async()=>{ const o={}, MOVED={updated_at:AT(20)};
  o.same=await two([p()],null);
  { const [db,T]=await stale({d:D=>pick(D,"resultsFile",RES([11,"p"]))}), was=JSON.stringify(P(await last(db))), done=await filled(T,"0.49"); o.graded={done,said:line(T),kept:JSON.stringify(P(await last(db)))===was}; }
  o.void=await two([p()],[p({status:"void",void_redated:"void: re-dated",...MOVED})]);
  { const [db,T]=await stale({}); T.edit(L=>{ L.calls=[]; }); seedStore(db,book([],[],{rev:40}),40); o.gone={done:await filled(T,"0.49"),said:line(T),n:(await last(db)).calls.length}; }
  o.twin=await two([p({kickoff:KICK,log_date:"2026-11-09"})],[p({id:"K",kickoff:KICK,log_date:"2026-11-08",market_p:0.6,exec_market_p:0.6,...MOVED})]);
  const away=x=>p({kickoff:KICK,pick:"AWAY",...MOVED,...x});
  o.side=await two([p({kickoff:KICK})],[away()]); o.both=await two([p({kickoff:KICK})],[away(),p({id:"K",kickoff:KICK,log_date:"2026-11-08",...MOVED})]);
  o.second=await two([p({kickoff:G1})],[p({kickoff:G2,match_id:12,...MOVED})]); o.later=await two([p({kickoff:G1})],[p({kickoff:G2,...MOVED})]); o.numbered=await two([p({kickoff:G1})],[p({kickoff:G1,match_id:4012,...MOVED})]);
  // the settled bet on another side: the side is told, and not "graded already"
  o.sidegraded=await two([p({kickoff:KICK})],[away({...GRADE})]);
  for(const [k,a,b,y] of [["cost",0.52,0.6,{}],["costgone",0.52,null,{}],["costnew",null,0.6,{}],["costboth",0.52,0.6,{market_p:0.58,exec_market_p:0.58}]]) o[k]=(await two([p({kalshi_exec_cost:a,exec_cost:a})],[p({kalshi_exec_cost:b,exec_cost:b,...y,...MOVED})])).said;
  // a bet whose price another device locked meanwhile: it is open, and its fill is recorded beside that price
  o.early=await two([p()],[p({...EARLY,exec_market_p:0.58,...MOVED})]);
  o.noexec=await two([call("p",{match_id:11,market_p:0.4})],[call("p",{match_id:11,market_p:0.44,...MOVED})]);
  // a ticket: every open leg takes the fill, and each leg at another price is named; none where one leg is on another side
  const L61={market_p:0.61,exec_market_p:0.61,...MOVED};
  o.ticket=await two(tkt({},{}),tkt({},L61),"L1"); o.legside=await two(tkt({},{}),tkt({},{pick:"AWAY",...MOVED}),"L1"); o.played=await two(tkt({},{}),tkt({},{result:"win",graded_date:"2026-11-09",...MOVED}),"L2");
  // what the operator typed wrong, a shadow, and a DRAW ladder: the words as before, and nothing recorded
  for(const [k,px,type] of [["price","0.499x","limit"],["type","0.49",""]]){ const [db,T]=await stale({}); const done=await filled(T,px,"p",type); o[k]={done,said:line(T),now:rowsOf((await last(db)).calls),box:box(T,"p")}; }
  // a view without the store: on this browser's copy, as before
  { const T=wtab(null,{clock:{now:Date.parse(AT(12))},local:mine(15)}); await settle(); T.ev("renderLedger()"); const done=await filled(T,"49"); o.nostore={done,said:line(T),now:has(P(T.local()))}; }
  return o; };
// another device's fill that no row here showed: this one takes its place, and that version is set aside before it is written over
const PAID=x=>({order_type:"limit",fill_price:0.47,fill_recorded_at:AT(20),updated_at:AT(20),...x});
Q.theirs=async()=>{ const o={}; o.other=await two([p()],[p(PAID())]); o.equal=await two([p()],[p(PAID({fill_price:0.49}))]); o.shown=await two([p(PAID({updated_at:AT(0)}))],null); o.moved=await two([p(PAID({updated_at:AT(0)}))],[p(PAID({fill_price:0.45}))]);
  o.ticket=await two(tkt({},{}),tkt({},PAID()),"L1");
  for(const [k,wake] of [["refused",false],["again",true]]){ const [db,T]=await stale({mine:[p()],theirs:[p(PAID())]}); db.failSet=q=>q.startsWith(ASIDES); const done=await filled(T,"0.49"), was=rowsOf((await last(db)).calls); db.failSet=null; if(wake) await filled(T,"0.49"); o[k]={done,said:line(T),was,now:rowsOf((await last(db)).calls),here:rowsOf(T.local().calls),aside:asides(T)}; } return o; };
// a fill pressed twice while the store is read: the same one, another one, and a wrong one put right
Q.twice=async()=>{ const o={}; for(const [k,a,b] of [["same","0.49","0.49"],["other","0.49","0.39"],["right","0.499x","0.39"]]){ const [db,T,z]=await stale({}); z.armed=true; const x=fill(T,a); await settle(); const mid=line(T), y=fill(T,b); await settle(); z.armed=false; z.wake(); await settle(); await T.drain(); o[k]={mid,done:x()&&y(),said:line(T),now:rowsOf((await last(db)).calls),aside:asides(T).length,acts:T.ev("ledgerActN"),box:box(T,"p")}; } return o; };
// while a fill waits another price is typed in its box: it stays there. Once the fill is recorded an untouched box is empty
Q.box=async()=>{ const o={}; for(const [k,v] of [["typed","0.3"],["left",null]]){ const [,T,z]=await stale({}); z.armed=true; const x=fill(T,"0.49"); await settle(); const wait=box(T,"p"); if(v) T.boxes.find(b=>b.className==="fillPx").value=v; z.armed=false; z.wake(); await settle(); await T.drain(); o[k]=[x(),wait,box(T,"p")]; } return o; };
// two acts on one note, the second pressed while the first waits: what each says is there at the end
const PRESS={exec:T=>start(Promise.resolve(click(T,".execBtn",drawn(T).find(x=>x.dataset.id==="p"&&x.button)))),fill:T=>fill(T,"0.49"),dedupe:T=>start(press(T,"dedupeBtn")),audit:T=>start(press(T,"legAuditBtn")),other:T=>fill(T,"0.39","q"),grade:T=>start(pick(T,"resultsFile",RES([12,"z"])))};
Q.pairs=async()=>{ const o={}, q=()=>call("q",{market_p:0.4}); for(const k of ["exec fill","fill exec","exec dedupe","dedupe exec","exec audit","audit exec","fill other","fill dedupe","audit dedupe","grade fill","exec grade"]){ const [db,T,z]=await stale({mine:[p(),q()]}); z.armed=true; const ds=[]; for(const w of k.split(" ")){ ds.push(PRESS[w](T)); await settle(); } const mid=line(T); z.armed=false; z.wake(); await settle(); await T.drain(); o[k]={mid,done:ds.every(d=>d()),said:line(T),now:(await last(db)).calls.map(c=>[c.exec_mode??null,c.fill_price??null])}; } return o; };
// two legs of one ticket, pressed one after the other while the store is read
Q.legs=async()=>{ const o={}; for(const k of ["exec","fill"]){ const [db,T,z]=await stale({mine:tkt({},{})}); z.armed=true; const hitOn=id=>k==="fill"?fill(T,"0.49",id):start(Promise.resolve(click(T,".execBtn",drawn(T).find(x=>x.dataset.id===id)))); const a=hitOn("L1"); await settle(); const b=hitOn("L2"); await settle(); z.armed=false; z.wake(); await settle(); await T.drain(); o[k]={done:a()&&b(),said:line(T),now:(await last(db)).calls.map(c=>[c.exec_mode,c.fill_price??null]),aside:asides(T)}; } return o; };
// the leg audit on what the read brought: two legs that another device logged since. Game p is a PLAY in this page's files, q a PASS
const SLATE=pq=>JSON.stringify({sport:"NFL",desk_meta:{as_of:AT(10),policy_version:"v1.2"},exported_at:AT(10),predictions:[["p",11],["q",12]].map(([v,n],i)=>{ const s=side(n,v,0.5); if(!pq[i]) Object.assign(s.desk,{call:"PASS",cls:"pass",units:0,pass_kind:"edge"}); return s; })});
const PL=()=>["p","q"].map((v,i)=>call(v,{id:"L"+i,call_type:"parlay_leg",parlay_id:"P-2026-11-09-p+q",game:`${v} away @ ${v} home`,home:v+" home",away:v+" away",kickoff:KICK,log_date:"2026-11-09",match_id:11+i,units:0.25,updated_at:AT(20)}));
const slate=(T,pq)=>run(T,pick(T,"predFile",SLATE(pq)).then(()=>T.ev("ledgerActs")));
// a read that does not come whole: none of the three is run; then the store answers, and it is pressed again
Q.torn=async()=>{ const o={}; for(const k of ["fill","dedupe","audit"]){ const [db,T]=await stale({mine:[p({kickoff:KICK})].concat(PL())}); await slate(T,[1,0]); const l=await last(db); l.calls.push(p({id:"K",kickoff:KICK,log_date:"2026-11-10",updated_at:AT(20)})); seedStore(db,l,60); at(db,61);
    const was=[text(T),docs(db)], real=new Map(db.docs); for(const q of real.keys()) if(q.startsWith("ledger_chunks/")) db.docs.delete(q); const less=docs(db), d=PRESS[k](T); await settle(); await T.drain(); const same=text(T)===was[0]&&docs(db)===less; for(const [q,v] of real) db.docs.set(q,v);
    o[k]={done:d(),said:line(T),same,box:box(T,"p")}; const e=k==="fill"?start(Promise.resolve(click(T,".fillBtn",button("p")))):PRESS[k](T); await settle(); await T.drain(); o[k].then=[e(),line(T)]; } return o; };
// Dedupe on what the read brought: the two logs of one bet are the store's (the merge collapses them), this page's own, or no one's
Q.dedupe=async()=>{ const o={}, K=p({id:"K",kickoff:KICK,log_date:"2026-11-08"}), one=p({kickoff:KICK}); const go=async(db,T)=>{ const d=start(press(T,"dedupeBtn")); await settle(); await T.drain(); return {done:d(),said:line(T),now:rowsOf((db?await last(db):T.local()).calls),aside:db?asides(T):[]}; };
  { const [db,T]=await stale({mine:[one],theirs:[one,{...K,updated_at:AT(20)}]}); o.store=await go(db,T); }
  { const [db,T]=await stale({mine:[one]}); o.none=await go(db,T); }
  { const [db,T]=await stale({mine:[one],theirs:[one,call("z")]}); o.more=await go(db,T); }
  { const T=wtab(null,{clock:{now:Date.parse(AT(12))},local:{[KEY]:JSON.stringify(book([one,K],[],{rev:15}))}}); await settle(); o.nostore=await go(null,T); } return o; };
Q.audit=async()=>{ const o={}, marks=async db=>(await last(db)).calls.filter(c=>c.call_type==="parlay_leg").map(c=>(c.leg_check||{}).status??null);
  { const [db,T]=await stale({mine:[p()]}); await slate(T,[1,0]); const l=await last(db); l.calls.push(...PL()); seedStore(db,l,60); at(db,61); const d=start(press(T,"legAuditBtn")); await settle(); await T.drain(); o.brought={done:d(),said:line(T),marks:await marks(db)}; }
  // another slate is loaded while the audit waits: it checks the files that were loaded at its press
  { const [db,T,z]=await stale({mine:[p()].concat(PL())}); await slate(T,[1,0]); z.armed=true; const d=start(press(T,"legAuditBtn")); await settle(); const e=start(pick(T,"predFile",SLATE([1,1])).then(()=>T.ev("ledgerActs"))); await settle(); z.armed=false; z.wake(); await settle(); await T.drain(); o.press={done:d()&&e(),marks:await marks(db)}; }
  { const [db,T]=await stale({mine:[p()].concat(PL())}); const d=start(press(T,"legAuditBtn")); await settle(); await T.drain(); o.none={done:d(),said:line(T),marks:await marks(db)}; } return o; };
}
process.on("unhandledRejection",()=>{});
""" + MINE[MINE.rindex("(async()=>{ const o={}; for(const k of Object.keys(Q))"):]


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    d, html = tmp_path_factory.mktemp("cockpit869"), base._html()
    own = [base._line(html, "const PLACEHOLDER_LABEL=")] + [base._fn(html, n) for n in (
        "movedLeg", "redatedLabel", "reopened", "stampTiming", "upsertCalls", "importLedgerDoc", "importApply")]
    held = "\n".join(re.search(rf"^const {n}=.*$", MORE, re.M).group(0) for n in ("holding", "leg"))
    (d / "page.js").write_text(base._page_code(), encoding="utf-8")
    (d / "run.js").write_text("const CSV_CONTROL='', ACTS='', IMPORT=%s;\n" % json.dumps("\n".join(own)) + base.HARNESS.split("const S = {};")[0]
                              + SCENARIOS + ACTS.replace("__HELD__", held).replace("__FILES__", FILES), encoding="utf-8")
    (d / "whole.js").write_text(DOM + re.search(r"<script>(.*?)</script>", html, re.S).group(1), encoding="utf-8")
    r = subprocess.run([node, str(d / "run.js"), str(d / "page.js"), str(d / "whole.js")], capture_output=True, text=True, timeout=120,
                       env={**os.environ, "TZ": "UTC", "LC_ALL": "en_US.UTF-8"})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _of(got, name):
    assert not (isinstance(got[name], dict) and "error" in got[name]), got[name]
    return got[name]


REC, AT_PRESS = "Recorded limit fill @ 0.49 for p away @ p home", " in the ledger now, where its row showed "
UNREAD = "⚠ %s was NOT run: the store could not be read whole (chunk 0 of 1 missing). Nothing of it was written. Press it again when the store answers."


def test_a_fill_on_a_page_left_open_keeps_the_price_of_another_devices_load(got):
    """869 item 3's own run: "On a page open since before another device's load, Record fill saves with the later stamp, and the
    older price is back in the store with nothing set aside; the press after it reads the store, locks that older price and marks
    nothing". The bet is at 0.50 on the page, 0.58 in the last file; a win reads 1.7241 and not 2."""
    o = _of(got, "run")
    a, b = o["a"], o["b"]
    assert a["done"] and a["now"][0] == ["limit", 0.49, 0.58, 0.58, "open"] and a["same"] and a["aside"] == 0
    assert a["said"] == REC + " · ⚠ p away @ p home is @ 0.580" + AT_PRESS + "0.500 at the press"
    assert a["row"] == "limit @ 0.49" and a["box"] == ["", ""]                                                               # recorded: the boxes are empty, as before
    assert b["now"][0] == ["limit", 0.49, 0.58, 0.58, "open"] and "@ 0.580 · edge" in b["said"] and "its row showed" not in b["said"]
    assert o["back"] == 1.7241


def test_a_fill_with_nothing_newer_in_the_store_reads_as_before(got):
    o = _of(got, "fills")
    assert o["same"] == {"done": True, "said": REC, "now": [["p", "HOME", "open", 0.49]], "aside": []}
    assert o["nostore"] == {"done": True, "said": REC, "now": ["limit", 0.49, 0.5, 0.5, "open"]}          # a view without the store: this browser's copy
    assert o["price"]["said"] == 'Fill price must be 0.01–0.99 (or 1–99¢); got "0.499x".' and o["type"]["said"] == "Order type must be limit or market."
    for name in ("price", "type"):
        assert o[name]["now"] == [["p", "HOME", "open", None]] and o[name]["box"] == ["", ""] and o[name]["done"], name


def test_a_fill_on_a_bet_another_device_settled_records_nothing(got):
    """869 item 3(a): where the ledger's record "is settled, nothing is recorded and the note says so"."""
    o = _of(got, "fills")
    assert o["graded"] == {"done": True, "said": "⚠ Nothing to record: the bet is graded already.", "kept": True}
    assert o["void"]["said"] == "⚠ Nothing to record: the bet is void already." and o["void"]["now"] == [["p", "HOME", "void", None]]
    assert o["gone"] == {"done": True, "said": "⚠ Nothing to record: the bet is no longer in the ledger.", "n": 0}


def test_a_fill_finds_its_bet_by_its_position(got):
    """869 item 3(a): "its bet is found by its position and compared with its row"."""
    o = _of(got, "fills")
    assert o["twin"]["now"] == [["K", "HOME", "open", 0.49]] and "is @ 0.600" + AT_PRESS + "0.500" in o["twin"]["said"]       # logged a day earlier on another device
    assert o["both"]["now"] == [["p", "AWAY", "open", None], ["K", "HOME", "open", 0.49]]                   # the other side is under the row's id


def test_a_fill_is_recorded_on_no_side_and_no_game_that_its_row_did_not_show(got):
    """869 item 3(a): "where the ledger's record is another side or another game ... nothing is recorded and the note says so"."""
    o = _of(got, "fills")
    side = "⚠ Nothing to record: p away @ p home is on p away" + AT_PRESS + "p home at the press. Nothing was recorded."
    assert o["side"]["said"] == side and o["side"]["now"] == [["p", "AWAY", "open", None]]
    assert o["sidegraded"]["said"] == side and o["sidegraded"]["now"] == [["p", "AWAY", "graded", None]]
    assert o["second"]["said"] == ("⚠ Nothing to record: p away @ p home is another game in the ledger now (match 12, 2026-11-09 23:05), "
                                   "where its row showed match 11, 2026-11-09 17:05 at the press. Nothing was recorded.")
    assert o["second"]["now"] == [["p", "HOME", "open", None]]
    assert "g1 a @ g1 h is on g1 a" + AT_PRESS + "g1 h" in o["legside"]["said"] and [r[3] for r in o["legside"]["now"]] == [None, None]
    for name in ("later", "numbered"):                                   # its start moved, or another machine numbers it: the same bet
        assert o[name]["now"] == [["p", "HOME", "open", 0.49]] and o[name]["said"] == REC, name


def test_a_fill_names_a_price_or_a_kalshi_cost_that_its_row_did_not_show(got):
    """869 item 3(a): "the price recorded is the operator's own, as typed; the note names a reference price or a Kalshi cost that
    the row did not show"."""
    o = _of(got, "fills")
    for name, now, was in (("cost", "0.500 k 0.600", "k 0.520"), ("costgone", "0.500 k —", "k 0.520"), ("costnew", "0.500 k 0.600", "k —"), ("costboth", "0.580 k 0.600", "0.500 k 0.520")):
        assert o[name].startswith(REC) and o[name].endswith(f" · ⚠ p away @ p home is @ {now}{AT_PRESS}{was} at the press"), (name, o[name])
    assert o["early"]["now"] == [["p", "HOME", "open", 0.49]] and "is @ 0.580 k 0.460" + AT_PRESS + "0.500 k — at the press" in o["early"]["said"]     # executed on another device
    assert o["noexec"]["said"] == REC                                    # a row that shows no price of its execution
    t = o["played"]                                                      # one leg has its result, the ticket is open: recorded on both legs, as before
    assert [r[2:] for r in t["now"]] == [["open", 0.49]] * 2 and t["said"].startswith("Recorded limit fill @ 0.49 for g1 a @ g1 h + ticket (2 legs)")
    t = o["ticket"]
    assert [r[3] for r in t["now"]] == [0.49, 0.49] and "for g0 a @ g0 h + ticket (2 legs)" in t["said"]
    assert t["said"].endswith(" · ⚠ g1 a @ g1 h is @ 0.610" + AT_PRESS + "0.500 at the press") and t["said"].count("⚠") == 1


def test_another_devices_fill_that_no_row_showed_is_set_aside_and_told(got):
    """834 1(e): "the other is set aside and counted in the note, never dropped". On main the save did it, after the fact; the read
    now brings that fill before this one is recorded, so it is set aside then."""
    o = _of(got, "theirs")
    gone = " · ⚠ it takes the place of limit @ %s, which no row showed at the press: set aside in the store (cockpit/ledger/aside)"
    assert o["other"] == {"done": True, "said": REC + " (replaces limit @ 0.47)" + gone % "0.47", "now": [["p", "HOME", "open", 0.49]], "aside": [["p", 0.47, 0.5]]}
    assert gone % "0.45" in o["moved"]["said"] and sorted(a[1] for a in o["moved"]["aside"]) == [0.45, 0.47]
    assert gone % "0.47" in o["ticket"]["said"] and o["ticket"]["aside"] == [["L2", 0.47, 0.5]]              # on the leg that held one
    assert o["shown"]["said"] == REC + " (replaces limit @ 0.47)" and o["shown"]["aside"] == []              # its row showed it: the operator replaces it
    assert o["equal"]["said"] == REC + " (replaces limit @ 0.49)" and o["equal"]["aside"] == []
    # it cannot be set aside: nothing is recorded, and it says so (316 item 2)
    r = o["refused"]
    assert r["now"] == r["here"] == [["p", "HOME", "open", 0.47]] and r["aside"] == []
    assert r["said"].startswith("Record fill failed: SET-ASIDE FAILED (") and r["said"].endswith("Nothing was recorded; press it again")
    assert o["again"]["was"] == [["p", "HOME", "open", 0.47]] and o["again"]["now"] == [["p", "HOME", "open", 0.49]]


def test_a_fill_pressed_again_while_it_waits(got):
    """The same fill adds nothing. Another one follows it, as the later of two did; the first is this page's own and no other version."""
    o = _of(got, "twice")
    assert all(o[k]["mid"] == "Record fill: reading the store first … (nothing of it is written yet)" and o[k]["done"] and o[k]["aside"] == 0 and o[k]["box"] == ["", ""] for k in o)
    assert (o["same"]["said"], o["same"]["acts"], o["same"]["now"][0][3]) == (REC, 1, 0.49)
    assert o["other"]["now"][0][3] == 0.39 and o["other"]["said"] == REC + " · Recorded limit fill @ 0.39 for p away @ p home (replaces limit @ 0.49)"
    assert o["right"]["now"][0][3] == 0.39 and o["right"]["said"] == 'Fill price must be 0.01–0.99 (or 1–99¢); got "0.499x". · Recorded limit fill @ 0.39 for p away @ p home'


def test_a_price_typed_while_a_fill_waits_stays_in_its_box(got):
    assert _of(got, "box") == {"typed": [True, ["limit", "0.49"], ["limit", "0.3"]], "left": [True, ["limit", "0.49"], ["", ""]]}


def test_what_each_act_says_is_there_when_another_waited_behind_it(got):
    o = _of(got, "pairs")
    says = {"exec": "Executed EARLY (recorded as operator_early): p away @ p home @ 0.500", "fill": REC, "dedupe": "Dedupe: no duplicates found (2 calls · 0 fills).",
            "audit": "Load the export files of the day(s) to check first", "other": "Recorded limit fill @ 0.39 for q away @ q home", "grade": "1 finished results read"}
    for pair, r in o.items():
        a, b = (says[w] for w in pair.split())
        assert r["done"] and r["said"].startswith(a) and r["said"].count(a) == r["said"].count(b) == 1, (pair, r["said"])
        assert ": reading the store first … (nothing of it is written yet)" in r["mid"], pair
        assert r["now"] == [["operator_early" if "exec" in pair else "close_default", 0.49 if "fill" in pair else None], [None, 0.39 if "other" in pair else None]], pair
    two = _of(got, "legs")
    assert two["exec"]["done"] and two["exec"]["said"].startswith("Executed EARLY") and two["exec"]["said"].endswith(" · ⚠ Nothing to execute: it is executed already, @ 0.500.")
    assert two["fill"]["said"].count("Recorded limit fill @ 0.49") == 2 and two["fill"]["now"] == [["close_default", 0.49]] * 2 and two["fill"]["aside"] == []


@pytest.mark.parametrize("act, what, then", [("fill", "Record fill", REC), ("dedupe", "Dedupe", "Dedupe: no duplicates left (3 calls · 0 fills): the store's read removed 1 just before"),
                                             ("audit", "Audit parlay legs", "Parlay-leg audit (#183): 2 leg(s) checked")])
def test_a_read_that_does_not_come_whole_runs_none_of_the_three(got, act, what, then):
    """869 item 3(c): "Where the read does not come whole, none of the three is run, and it says so (834 item 1(b))"."""
    o = _of(got, "torn")[act]
    assert o["done"] and o["same"] and o["said"] == UNREAD % what
    assert o["box"] == (["limit", "0.49"] if act == "fill" else ["", ""])                     # what was typed is still there to press again
    assert o["then"][0] and o["then"][1].startswith(then)


def test_dedupe_runs_on_what_the_read_brought(got):
    """869 item 3(b). The store's read collapses by Dedupe's own rule, and sets the other copies aside: Dedupe says what it took,
    so that "no duplicates found" is said only where none were."""
    o = _of(got, "dedupe")
    kept = [["K", "HOME", "open", None]]
    assert o["store"]["now"] == kept and o["store"]["aside"] == [["p", None, 0.5]]
    assert o["store"]["said"] == ("Dedupe: no duplicates left (1 calls · 0 fills): the store's read removed 1 just before (same key 0 · re-logged on a later day 1 · fills 0), "
                                  "and they are set aside. Kept: graded over open, then the earliest capture.")
    assert o["none"]["said"] == "Dedupe: no duplicates found (1 calls · 0 fills)." and o["more"]["said"] == "Dedupe: no duplicates found (2 calls · 0 fills)."
    assert o["more"]["now"] == [["p", "HOME", "open", None], ["z", "HOME", "open", None]]      # the bet another device logged is counted and kept
    assert o["nostore"]["now"] == kept and o["nostore"]["said"].startswith("Dedupe: removed 1 — calls 2 → 1 (same key 0 · re-logged on a later day 1)")


def test_the_leg_audit_runs_on_what_the_read_brought(got):
    """869 item 3(b). The legs are the ledger's after the read; the files are those that were loaded at the press."""
    o = _of(got, "audit")
    assert o["brought"]["done"] and o["brought"]["marks"] == ["play", "not_play"] and "2 leg(s) checked" in o["brought"]["said"]
    assert o["press"] == {"done": True, "marks": ["play", "not_play"]}
    assert o["none"]["marks"] == [None, None] and o["none"]["said"].startswith("Load the export files of the day(s) to check first")
