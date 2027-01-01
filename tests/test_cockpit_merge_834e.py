"""THE COCKPIT'S STORE, ADDENDUM 834 ITEM 1(e) (ARCHITECT 2026-12-30 13:21 ET, #1399), PR B. Verbatim: "In a merge or an
import a record never goes back. A graded call stands over an open one, and a recorded fill, a fill's price or an execution
stands over its absence, whatever the stamps say: by your read the stamp says when a page last saw a difference and not
when the record changed. Where both sides hold a value for one such field and the two differ, the later stamp stays, as
today, and the other is set aside and counted in the note, never dropped. The page's own acts on one ledger (a grade from a
results file, Re-log, Dedupe) are not under this rule". (g): "each path of your sections A to E that a PR shuts is shown
losing a record before it and none after it".

Each path runs twice: on the store as #1409 left it, whole (tests/fixtures/cockpit_store_1409.js), and on the page's. The harness and the tabs are those of test_cockpit_store_834. Every record is invented.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import test_cockpit_store_315 as base
from test_cockpit_store_834 import SCENARIOS as BASE

BEFORE = Path(__file__).resolve().parent / "fixtures" / "cockpit_store_1409.js"

SCENARIOS = BASE + r"""
const AT=m=>new Date(Date.parse("2026-11-09T12:00:00Z")+m*60000).toISOString(), ASIDE="bd_ledger_v1_set_aside";
const pos=(x)=>call("s1",Object.assign({units:1,market_p:0.5,exec_mode:"close_default",executed_at:AT(-60),exec_market_p:0.5,exec_cost:0.52,exec_cost_maker:0.51,updated_at:AT(-60)},x||{}));
const GRADE={status:"graded",result:"win",graded_date:"2026-11-20",units_returned:2,claim_units_returned:2}, LOSS={...GRADE,result:"loss",units_returned:0,claim_units_returned:0};
const FILL={order_type:"limit",fill_price:0.47,fill_recorded_at:AT(-30)}, EARLY={exec_mode:"operator_early",executed_at:AT(-30),exec_market_p:0.44,exec_cost:0.46,exec_cost_maker:0.45,early_inputs:{edge_pp:3,qb_listed:[],quarantine:false}};
const grade=(L,x)=>Object.assign(L.calls.find(c=>c.id==="s1"),x||GRADE), one=(L,id)=>{ const c=L&&L.calls.find(c=>c.id===(id||"s1")); return c?{status:c.status,result:c.result??null,back:c.units_returned??null,fill:c.fill_price??null,type:c.order_type??null,exec:c.exec_market_p??null,early:c.exec_mode==="operator_early"&&!!c.early_inputs,pick:c.pick,p:c.market_p}:null; };
const stored=async(db,id)=>one((await readStore(db)).L,id), aside=T=>{ const a=setAside(T); return a?{calls:a.calls.map(c=>one({calls:[c]},c.id)),fills:a.fills}:null; };
const two=async(x,fs)=>{ const db=makeDb(); seedStore(db,Object.assign(book([pos(x)],[],{rev:15}),{fills:fs||[]}),15); const A=makeTab(db), B=makeTab(db); await settle(); return {db,A,B}; };
const later=db=>{ db.clock.now+=60000; }, acts=T=>T.ev(ACTS), bring=async(T,cs,fs)=>{ if(!T.imports){ T.imports=true; T.ev(IMPORT); } T.ctx.__inc=Object.assign({calls:cs},fs?{fills:fs}:{}); await T.ev("importLedgerDoc(__inc)"); return T.el("ledgerNote").textContent; };
const end=async(db,T,x)=>({s:await stored(db),aside:aside(T),note:T.note(),...x});

// a save: the phone grades the call, the laptop's page still shows it open and its Record fill is pressed after that
S.save=async()=>{ const {db,A,B}=await two(); later(db); A.edit(L=>grade(L)); await A.drain(); later(db); acts(B); B.ev('recordFill("s1","limit","0.47")'); await B.drain(); const o=await end(db,B); later(db); add(A,"a2"); await A.drain(); o.A=one(A.local()); o.again=/differing/.test(A.note()); return o; };
// ... and the other way: the fill is stored, the page that grades never saw it
S.savegrade=async()=>{ const {db,A,B}=await two(); acts(A); later(db); A.ev('recordFill("s1","limit","0.47")'); await A.drain(); later(db); B.edit(L=>grade(L)); await B.drain(); return end(db,B); };
// a re-log on one device after the operator's early execution and its fill on another
S.relog=async()=>{ const {db,A,B}=await two(); acts(A); later(db); A.ev('recordFill("s1","limit","0.47"); executeEarly("s1")'); await A.drain(); later(db); B.edit(L=>Object.assign(L.calls[0],{market_p:0.6,exec_market_p:0.6,executed_at:AT(2)})); await B.drain(); return end(db,B); };
// a call nobody touched, restamped by a tab that first saw another tab's version of it
S.restamp=async()=>{ const db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const A=makeTab(db), T=makeTab(db); share(T,A); await settle(); const P=makeTab(db); await settle(); later(db); A.edit(L=>{ L.calls[0].market_p=0.55; }); await A.drain(); later(db); P.edit(L=>grade(L)); await P.drain(); later(db); add(T,"t1"); await T.drain(); return end(db,T); };
// the load: this browser's edits, made while the store loads, start from an open copy
S.load=async()=>{ const db=makeDb(); seedStore(db,book([pos({...GRADE,...FILL,updated_at:AT(0)})],[],{rev:15}),15); let open; const gate=new Promise(r=>open=r), T=makeTab(db,{gate,local:{[KEY]:JSON.stringify(book([pos()],[],{rev:14}))}}); await settle(); later(db); T.edit(L=>{ L.calls[0].market_p=0.55; }); open(); await settle(); await T.drain(); return end(db,T); };
// two tabs of one browser: the other tab wrote its later, open version over this one's grade
S.tabs=async()=>{ const db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const T=makeTab(db); await settle(); later(db); T.edit(L=>grade(L,{...GRADE,...FILL})); const L=T.local(); L.calls[0]=pos({market_p:0.55,updated_at:AT(3)}); L.updated_at=AT(3); L.rev++; T.store.set(KEY,JSON.stringify(L)); return {view:one(T.ev("loadLedger()"))}; };
// a save no header names holds the grade; this page's later edit left the call open
S.found=async()=>{ const db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>grade(L,{...GRADE,...FILL})); await B.fireTimers(); db.clock.now+=1000; A.edit(L=>{ L.calls.find(c=>c.id==="s1").market_p=0.55; }); a.wake(); await settle(); await A.drain(); return {...await end(db,A),found:(head(db).found||[]).map(f=>f.calls)}; };
S.foundfill=async()=>{ const db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>Object.assign(L.calls[0],FILL)); await B.fireTimers(); db.clock.now+=1000; A.edit(L=>{ L.calls.find(c=>c.id==="s1").market_p=0.55; }); a.wake(); await settle(); await A.drain(); return {...await end(db,A),found:(head(db).found||[]).map(f=>f.calls)}; };

// the found save's own fill gives way to this page's later one: no second save, and it is set aside all the same
S.foundaside=async()=>{ const o={}; for(const k of ["ok","full","edit"]){ const db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; A.edit(L=>grade(L,FILL)); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>grade(L,{...FILL,fill_price:0.49,updated_at:AT(-90)})); await B.fireTimers(); const h=head(db), id=chunkId(h,0), c=db.docs.get(id), X=JSON.parse(c.data); X.calls[0].updated_at=AT(-50); const x=JSON.stringify(X); db.docs.set(id,{...c,data:x}); db.docs.set("cockpit/ledger",{...h,length:x.length}); if(k==="full") db.failSet=p=>p.startsWith(ASIDES); if(k==="edit") A.edit(L=>grade(L,{market_p:0.55})); const s0=switches(db); a.wake(); await settle(); const o1=A.note(); db.failSet=null; await A.drain(); o[k]={...await end(db,A),first:o1,saves:switches(db)-s0}; } return o; };

// F1, the import of an older export
S.imp=async()=>{ const o={}; for(const [k,mine,file] of [
  ["open",{...FILL,...EARLY},{}],["graded",{...GRADE,...FILL},{...LOSS,updated_at:AT(-50)}],["bare",{...GRADE,...FILL},{...GRADE}],["over",{...FILL,updated_at:AT(0)},{...GRADE}],
  ["void",{status:"void",void_redated:"void: placeholder kickoff",updated_at:AT(0)},{...GRADE}]]){
  const db=makeDb(); seedStore(db,book([pos({updated_at:AT(0),...mine})],[],{rev:15}),15); const T=makeTab(db); await settle(); later(db); const said=await bring(T,[pos(file)]); await T.drain(); o[k]=await end(db,T,{said}); } return o; };
// the file is the newer version: it comes in, and takes what it lacks
S.impnew=async()=>{ const o={}; for(const [k,mine,file] of [["open",{...FILL,...EARLY},{market_p:0.6,exec_market_p:0.6,updated_at:AT(1)}],["price",FILL,{...FILL,fill_price:0.49,updated_at:AT(1)}],["grade",GRADE,{...LOSS,updated_at:AT(1)}],["hand",{updated_at:AT(0)},{updated_at:AT(0),market_p:0.61}],["none",{updated_at:undefined},{updated_at:undefined,market_p:0.61}],["file",{...FILL,updated_at:AT(2)},{...GRADE,...FILL,fill_price:0.49,updated_at:AT(1)}]]){
  const db=makeDb(); seedStore(db,book([pos({updated_at:AT(0),...mine})],[],{rev:15}),15); const T=makeTab(db); await settle(); later(db); const said=await bring(T,[pos(file)]); await T.drain(); o[k]=await end(db,T,{said}); } return o; };
// the file names the same position under another id (logged on another day): the ledger's own id stays
S.imptwin=async()=>{ const db=makeDb(); seedStore(db,book([twin("K2","2026-11-09",FILL)],[],{rev:15}),15); const T=makeTab(db); await settle(); later(db); const said=await bring(T,[twin("K1","2026-11-09",{market_p:0.6,updated_at:AT(1)})]); await T.drain(); return {said,held:(await held(db)).calls,s:await stored(db,"K2")}; };
// an import at a page that has not read another device's grade, then its save
S.impbehind=async()=>{ const {db,A,B}=await two(); later(db); A.edit(L=>grade(L,{...GRADE,...FILL})); await A.drain(); later(db); const said=await bring(B,[pos({market_p:0.48})]); await B.drain(); return end(db,B,{said}); };
// the save that follows an import collapses two copies of one position: what the dropped one held is set aside
S.impcollapse=async()=>{ const db=makeDb(); seedStore(db,book([twin("K2","2026-11-09",FILL)],[],{rev:15}),15); const T=makeTab(db); await settle(); later(db); const said=await bring(T,[twin("K1","2026-11-08")]); await T.drain(); return {said,held:(await held(db)).calls,aside:aside(T)}; };
S.implain=async()=>{ const db=makeDb(); seedStore(db,book([twin("K2","2026-11-09")],[],{rev:15}),15); const T=makeTab(db); await settle(); later(db); const said=await bring(T,[twin("K1","2026-11-08")]); return {said,aside:aside(T)}; };
// a parlay leg void as re-dated, or whose game moved, keeps its own version whatever the file's stamp
S.impleg=async()=>{ const o={}, leg={call_type:"parlay_leg",parlay_id:"P-2026-11-09-x"}; for(const [k,mine,file] of [["void",{status:"void",void_redated:"void: re-dated"},{...FILL,updated_at:AT(9)}],["moved",{},{kickoff:"2026-11-22T18:00:00Z",updated_at:AT(9)}],["stale",{...GRADE},{status:"void",void_redated:"void: re-dated",updated_at:AT(9)}]]){
  const db=makeDb(); seedStore(db,book([pos({...leg,...mine})],[],{rev:15}),15); const T=makeTab(db); await settle(); const said=await bring(T,[pos({...leg,...file})]); const c=T.local().calls[0]; o[k]={...one(T.local()),kick:c.kickoff.slice(0,10),said}; } return o; };
// a Kalshi fill's two fees: by an import, and by a save whose copy never had them
S.fees=async()=>{ const o={}, F={id:"f1",ticker:"T",qty:1,updated_at:AT(0)}, fee={open_fee:0.17,close_fee:0.02}; { const db=makeDb(); seedStore(db,Object.assign(book([],[],{rev:15}),{fills:[{...F,...fee}]}),15); const T=makeTab(db,{local:{[KEY]:JSON.stringify(Object.assign(book([],[],{rev:16}),{fills:[{...F,updated_at:AT(5)}]}))}}); await settle(); await T.drain(); o.save=(await readStore(db)).L.fills[0]; }
  for(const [k,mine,file] of [["imp",{},fee],["stays",fee,{}],["differs",fee,{open_fee:0.2,updated_at:AT(9)}]]){ const db=makeDb(); seedStore(db,Object.assign(book([],[],{rev:15}),{fills:[{...F,...mine}]}),15); const T=makeTab(db); await settle(); const said=await bring(T,[],[{...F,...file}]); o[k]={f:T.local().fills[0],said,aside:aside(T)}; } return o; };

// both hold a value and the two differ: the later stamp stays, the other is set aside and counted
S.both=async()=>{ const o={}; for(const [k,a,b] of [["fill",FILL,{...FILL,fill_price:0.49}],["grade",GRADE,LOSS],["early",EARLY,{...EARLY,exec_market_p:0.41}]]){ const {db,A,B}=await two(); later(db); A.edit(L=>grade(L,a)); await A.drain(); later(db); B.edit(L=>grade(L,b)); await B.drain(); o[k]=await end(db,B); } 
  { const {db,A,B}=await two(); later(db); A.edit(L=>grade(L,{...GRADE,...FILL})); await A.drain(); later(db); B.edit(L=>grade(L,{...FILL,fill_price:0.49})); await B.drain(); o.mixed=await end(db,B); } return o; };
// a graded call keeps the execution its return was computed at
S.gradedearly=async()=>{ const {db,A,B}=await two(); later(db); A.edit(L=>grade(L)); await A.drain(); later(db); acts(B); B.edit(L=>{ L.calls[0].market_p=0.44; }); B.ev('executeEarly("s1")'); await B.drain(); return end(db,B); };
// one id, two bets: nothing is carried from one to the other
S.twobets=async()=>{ const o={}; for(const [k,x] of [["pick",{pick:"AWAY"}],["game",{match_id:12,kickoff:"2026-11-20T23:00:00Z"}]]){ const {db,A,B}=await two({match_id:11}); later(db); A.edit(L=>grade(L,FILL)); await A.drain(); later(db); B.edit(L=>grade(L,{...x,market_p:0.6})); await B.drain(); o[k]=await end(db,B); } return o; };
// the set-aside: a version without them never takes the place of one that held them
S.asidekeeps=async()=>{ const db=makeDb(); seeded(db,15,["s1"],[]); const T=makeTab(db); await settle(); T.ctx.__p=pos; const put=x=>{ T.ctx.__x=pos(x); T.ev("ledgerAsideStore({calls:[__x],fills:[]},{})"); return aside(T).calls.length; }; return [put({...GRADE}),put({market_p:0.6}),put({market_p:0.7}),put({...GRADE}),put({...GRADE,...FILL})]; };
S.asidefails=async()=>{ const {db,A,B}=await two(); later(db); A.edit(L=>grade(L,FILL)); await A.drain(); later(db); db.failSet=p=>p.startsWith(ASIDES); B.edit(L=>grade(L,{...FILL,fill_price:0.49})); const rev=head(db).rev; await B.drain(); const a={same:head(db).rev===rev,s:await stored(db),mine:one(B.local()),note:B.note()}; db.failSet=null; add(B,"b2"); await B.drain(); a.next=await end(db,B); return a; };
S.impfails=async()=>{ const db=makeDb(); seedStore(db,book([pos({...FILL,updated_at:AT(0)})],[],{rev:15}),15); const T=makeTab(db); await settle(); db.failSet=p=>p.startsWith(ASIDES); const recs=()=>{ const {calls,fills}=T.local(); return JSON.stringify({calls,fills}); }, was=recs(), sw=switches(db), cs=()=>[pos({...FILL,fill_price:0.49,updated_at:AT(1)}),call("n1")], said=await bring(T,cs()), o={said,same:recs()===was&&switches(db)===sw,timers:T.timers.size}; db.failSet=null; o.then=await bring(T,cs()); await T.drain(); o.next=await end(db,T); return o; };
S.tabsaside=async()=>{ const db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const T=makeTab(db); await settle(); later(db); T.edit(L=>grade(L,FILL)); const L=T.local(); L.calls[0]=pos({...FILL,fill_price:0.49,updated_at:AT(3)}); L.updated_at=AT(3); L.rev++; T.store.set(KEY,JSON.stringify(L)); const v=one(T.ev("loadLedger()")); let n=0; const set=T.store.set.bind(T.store); T.store.set=(k,x)=>{ if(k===ASIDE) n++; return set(k,x); }; T.ev("loadLedger(); loadLedger()"); add(T,"n1"); await T.drain(); return {v,n,...await end(db,T),told:T.note().split("between this tab and another").length-1}; };
// the same on a view with no store: its one note is the browser's, and it says so there, once
S.tabsnostore=async()=>{ const T=makeTab(null,{clock:{now:Date.parse("2026-11-09T12:00:00Z")},local:{[KEY]:JSON.stringify(book([pos()],[],{rev:15}))}}); await settle(); T.edit(L=>grade(L,FILL)); const L=T.local(); L.calls[0]=pos({...FILL,fill_price:0.49,updated_at:AT(3)}); L.updated_at=AT(3); L.rev++; T.store.set(KEY,JSON.stringify(L)); add(T,"n1"); const first=T.note(); add(T,"n2");
  let open; const gate=new Promise(r=>open=r), Q=makeTab(null,{gate,clock:T.clock,local:{[KEY]:JSON.stringify(book([pos()],[],{rev:15}))}}); Q.edit(L=>grade(L,FILL)); const M=Q.local(); M.calls[0]=pos({...FILL,fill_price:0.49,updated_at:AT(3)}); M.updated_at=AT(3); M.rev++; Q.store.set(KEY,JSON.stringify(M)); add(Q,"q1"); const load=Q.note(); open(); await settle(); return {first,then:T.note(),s:one(T.local()),aside:aside(T),load,boot:Q.note()}; };
S.tabsfull=async()=>{ const db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const T=makeTab(db); await settle(); later(db); T.edit(L=>grade(L,FILL)); const L=T.local(); L.calls[0]=pos({...FILL,fill_price:0.49,updated_at:AT(3)}); L.updated_at=AT(3); L.rev++; T.store.set(KEY,JSON.stringify(L)); T.ls.fail=k=>k===ASIDE; const v=one(T.ev("loadLedger()")); T.ls.fail=null; add(T,"n1"); await T.drain(); return {v,note:T.note(),aside:aside(T)}; };
// the load where the store wins: a grade or a fill that only this browser's older copy holds
S.bootaside=async()=>{ const o={}; for(const [k,mine,st] of [["grade",GRADE,{updated_at:AT(0)}],["fill",FILL,{updated_at:AT(0)}],["same",{...FILL},{...FILL,market_p:0.6,updated_at:AT(0)}],["price",FILL,{...FILL,fill_price:0.49,updated_at:AT(0)}],["stamp",{...FILL,updated_at:AT(3)},{...FILL,updated_at:AT(0)}],["later",{market_p:0.6,updated_at:AT(3)},{...GRADE}]]){ const db=makeDb(); seedStore(db,book([pos(st)],[],{rev:15}),15); const T=makeTab(db,{local:{[KEY]:JSON.stringify(book([pos(mine)],[],{rev:14}))}}); await settle(); o[k]={shown:one(T.local()),aside:aside(T),note:T.note()}; } return o; };
// two devices end with one text and stop differing; an older page beside them keeps the grade it is handed
S.settles=async()=>{ const {db,A,B}=await two(); later(db); A.edit(L=>grade(L)); await A.drain(); later(db); B.edit(L=>grade(L,FILL)); await B.drain(); later(db); add(A,"a2"); await A.drain(); later(db); add(B,"b2"); await B.drain(); const nb=B.note(); later(db); add(A,"a3"); await A.drain(); const rec=L=>JSON.stringify(L.calls.find(c=>c.id==="s1")); return {s:await stored(db),nb,na:A.note(),same:new Set([rec(A.local()),rec(B.local()),rec((await readStore(db)).L)]).size}; };
// an older page, which goes by the stamp alone, holds the later open version: once this page has saved, its next save keeps the grade
S.oldpage=async()=>{ const OLD=fs.readFileSync(process.argv[2].replace(/[^\/]+$/,"before.js"),"utf8"), db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const A=makeTab(db), P=makeTab(db,{page:OLD}); await settle(); later(db); A.edit(L=>grade(L)); await A.drain(); later(db); P.edit(L=>{ L.calls[0].market_p=0.55; }); await P.drain(); const o=[(await stored(db)).status]; later(db); add(A,"a2"); await A.drain(); o.push((await stored(db)).status); later(db); add(P,"p2"); await P.drain(); o.push((await stored(db)).status); return o; };
S.order=async()=>{ const db=makeDb(); const c=pos({...GRADE,...FILL}), r={}; for(const k of Object.keys(c).reverse()) r[k]=c[k]; const T=makeTab(db); await settle(); T.ctx.__a=c; T.ctx.__b={...r,updated_at:AT(9),tz_audit:{x:1}}; T.ctx.__c={...c,market_p:0.7}; return {same:T.ev("ledgerPick(__a,__b,'calls').conflict"),other:T.ev("ledgerPick(__a,__c,'calls').conflict")}; };
// the rule's own words on two versions of one record, no page around them: what stays, and which versions are set aside
S.rule=async()=>{ const T=makeTab(makeDb()); await settle(); const o={}, t=(k,s,l,kind)=>{ T.ctx.__s=pos({updated_at:AT(0),...s}); T.ctx.__l=pos({updated_at:AT(1),...l}); const p=T.ev(`ledgerPick(__s,__l,'${kind||"calls"}')`), h=v=>v===T.ctx.__s?"earlier":v===T.ctx.__l?"later":"?";
    o[k]={claim:p.x.claim_at??null,status:p.x.status,fill:p.x.fill_price??null,type:p.x.order_type??null,result:p.x.result??null,stood:p.stood,lost:p.lost.map(h)}; };
  t("void",GRADE,{status:"void",void_redated:"void: re-dated"}); t("wait",{result:"win"},{market_p:0.6}); t("ticket",{ticket_result:"loss"},{market_p:0.6}); t("nolabel",{status:"graded"},{});
  t("barevoid",{status:"graded"},{status:"void"}); t("price",{fill_price:0.47},{}); t("prices",{fill_price:0.47},{fill_price:0.49}); t("type",FILL,{order_type:"market"}); t("mid",FILL,{match_id:12}); t("onemid",{...FILL,match_id:11},{market_p:0.6,match_id:null});
  t("twosame",{...GRADE,...FILL,pick:"AWAY"},{...GRADE,...FILL}); t("twowait",{ticket_result:"loss",pick:"AWAY"},{ticket_result:"loss"}); t("twoleg",{result:"win",pick:"AWAY"},{result:"win"}); t("twoplain",{pick:"AWAY"},{}); t("closes",{exec_market_p:0.4},{exec_market_p:0.6});
  const K="2026-11-20T", two=(k,a,b)=>t(k,{...FILL,match_id:11,kickoff:a},{match_id:12,kickoff:b}); two("hour",K+"18:00:00Z",K+"19:00:00"); two("moved",K+"18:00:00Z",K+"19:00:01Z"); two("midnight",K+"04:00:00Z",K+"04:00:00Z"); two("noclock","2026-11-20","2026-11-20"); t("samemid",{...FILL,match_id:11},{match_id:11,kickoff:K+"23:00:00Z"});
  t("againtime",{...FILL},{...FILL,fill_recorded_at:AT(0)}); const leg={call_type:"parlay_leg",match_id:11}, gone={...leg,status:"void",void_redated:"void: re-dated"};
  t("leg",{...gone,...FILL},{...leg,market_p:0.6}); t("legfill",gone,{...leg,...FILL}); t("legnomid",{...gone,match_id:null},leg); t("legresult",gone,{...leg,result:"win"}); t("legtwo",gone,{...leg,pick:"AWAY"}); t("single",{...gone,call_type:"straight"},{match_id:11}); t("leggraded",gone,{...leg,status:"graded"}); t("legnomidresult",{...gone,match_id:null},{...leg,match_id:null,result:"win"}); t("waitleg",{...leg,result:"win"},{...leg,market_p:0.6}); t("waitlegs",{...leg,result:"win"},{...leg,result:"loss"});
  t("twoprice",{fill_price:0.47,pick:"AWAY"},{}); t("nullmoved",{...FILL,match_id:11,kickoff:K+"18:00:00Z"},{match_id:null,kickoff:K+"23:00:00Z"}); t("claimlater",{...EARLY,claim_at:AT(5)},{claim_at:AT(1)}); t("claimless",EARLY,{claim_at:AT(1)}); t("claimfirst",{...EARLY,claim_at:AT(-9)},{});
  T.ctx.__s=pos({updated_at:AT(1),memo:undefined}); T.ctx.__l=pos({updated_at:AT(1)}); o.undef=T.ev("ledgerPick(__s,__l,'calls').conflict");
  T.ctx.__s=pos({updated_at:AT(1)}); T.ctx.__l=pos({...GRADE,updated_at:AT(0)}); const r=T.ev("ledgerMergeList([__s],[__l],'calls').r"); o.count=[r.conflicts,r.stood,r.taken,r.later]; return o; };
// a merge that sets a fill aside and collapses two copies of another position: each is counted as what it is
S.mixed=async()=>{ const db=makeDb(); seedStore(db,book([pos(FILL),twin("K2","2026-11-09")],[],{rev:15}),15); const T=makeTab(db,{local:{[KEY]:JSON.stringify(book([pos({...FILL,fill_price:0.49,updated_at:AT(1)}),twin("K1","2026-11-08")],[],{rev:16}))}}); await settle(); await T.drain(); return {note:T.note(),aside:aside(T),held:(await held(db)).calls}; };
// the page's own acts on one ledger are no other version (1(e)): one page corrects its own fill, twice, and presses the same
// price again; another device's save of another call in between changes nothing of that
S.own=async()=>{ const db=makeDb(); seedStore(db,book([pos(FILL)],[],{rev:15}),15); const T=makeTab(db), D=makeTab(db); await settle(); acts(T); const o=[], r0=T.calls.renderLedger; for(const p of ["0.49","0.51","0.51"]){ later(db); T.ev(`recordFill("s1","limit","${p}")`); await T.drain(); o.push([(await stored(db)).fill,/differing|⚠/.test(T.note())]); }
  const drawn=T.calls.renderLedger-r0; later(db); add(D,"d1"); await D.drain(); const theirs=asideDocs(db).map(d=>[d.writer===D.ev("LEDGER_TAB"),JSON.parse(d.data).calls.map(c=>c.fill_price)]); later(db); T.ev('recordFill("s1","limit","0.53")'); await T.drain(); const S1=await end(db,T);
  for(const fee of [0.17,0.2]){ later(db); T.edit(L=>{ L.fills=[{id:"k1",ticker:"T",qty:1,open_fee:fee}]; }); await T.drain(); } return {o,drawn,theirs,docs:asideDocs(db).length,...S1,fee:[(await readStore(db)).L.fills[0].open_fee,/⚠/.test(T.note())],met:(await held(db)).calls.includes("d1")}; };
// ... and with the browser's storage full, in all or for the set-aside alone: its next saves still reach the store (#1399 A3)
S.ownfull=async()=>{ const o={}; for(const [k,f] of [["all",()=>true],["aside",()=>false]]){ const db=makeDb(); seedStore(db,book([pos(FILL)],[],{rev:15}),15); const T=makeTab(db); await settle(); acts(T); T.ls.fail=f; if(k==="aside") db.failSet=p=>p.startsWith(ASIDES); for(const p of ["0.49","0.51"]){ later(db); T.ev(`recordFill("s1","limit","${p}")`); await T.drain(); } later(db); add(T,"n1"); await T.drain(); o[k]=[(await held(db)).calls,(await stored(db)).fill]; } return o; };
// another device's price: told by the save that meets it, not again by the next one after a failed write; and the device whose own price gave way says it too
S.toldonce=async()=>{ const {db,A,B}=await two(); later(db); A.edit(L=>grade(L,FILL)); await A.drain(); later(db); db.failSet=p=>p.startsWith("ledger_chunks/"); const r0=B.calls.renderLedger; B.edit(L=>grade(L,{...FILL,fill_price:0.49})); await B.drain(); const drawn=B.calls.renderLedger-r0; const o=[B.note()]; db.failSet=null; add(B,"b2"); await B.drain(); o.push(B.note()); later(db); add(A,"a2"); await A.drain(); o.push(A.note()); return {drawn,told:o.map(n=>/⚠ 1 other/.test(n)),s:await stored(db),A:aside(A)}; };
// one game under two match ids (the host's file and the laptop's): one bet. An execution brings its own claim
S.machine=async()=>{ const o={}; for(const [k,x] of [["host",{match_id:12}],["claim",{match_id:12,claim_at:AT(1),claim_market_p:0.6,claim_model_p:0.7,claim_exec_cost:0.62,claim_exec_cost_maker:0.61}]]){ const {db,A,B}=await two({match_id:11,...(k==="claim"?{claim_at:AT(-90),claim_market_p:0.5,claim_model_p:0.68,claim_exec_cost:0.52,claim_exec_cost_maker:0.51}:{})}); acts(A); later(db); A.ev('recordFill("s1","limit","0.47"); executeEarly("s1")'); await A.drain(); later(db);
  B.edit(L=>Object.assign(L.calls[0],{market_p:0.6,exec_market_p:0.6,executed_at:AT(1),...x})); await B.drain(); const c=(await readStore(db)).L.calls[0]; o[k]={...await end(db,B),claim:[c.claim_at,c.claim_market_p,c.claim_model_p,c.claim_exec_cost,c.claim_exec_cost_maker],mid:c.match_id}; } return o; };
// two games of one day under one id: the graded one stands, and the other, open and bare, is set aside
// an import stamped later than another device's edit that this page has not read. "same": the file holds what this page holds, and an
// older file follows it. "less": the file lacks the grade, the fill and the fee this page holds, and the other device corrected them
S.impstamp=async()=>{ const o={}, F=(fee,m)=>({id:"k1",ticker:"T",qty:1,open_fee:fee,updated_at:AT(m)}), W={...GRADE,...FILL,legacy_join:true};
  for(const [k,mine,edit,fee] of [["still",{},null,0.17],["same",{},{market_p:0.6},0.17],["less",W,{...LOSS,fill_price:0.49},null]]){ const {db,A:T,B}=await two({updated_at:AT(0),...mine},[F(0.17,0)]); db.clock.now=Date.parse(AT(5));
    if(edit) B.edit(L=>{ Object.assign(L.calls[0],edit); L.fills[0].open_fee=0.2; }); await B.drain(); db.clock.now=Date.parse(AT(20)); const said=await bring(T,[pos({updated_at:AT(10)})],[F(fee,10)]);
    T.ctx.__inc={calls:[pos({updated_at:AT(1)})],fills:[F(fee,1)]}; await T.ev("importLedgerDoc(__inc)"); const l=T.local(), at=[l.calls[0].updated_at,l.fills[0].updated_at]; await T.drain();
    const L=(await readStore(db)).L, c=L.calls[0]; o[k]={said,at,p:c.market_p,result:c.result??null,fill:c.fill_price??null,fee:L.fills[0].open_fee}; } return o; };
// a parlay ticket's two legs on two devices, each case merged with either side as the store's, and brought in by an import
S.ticket=async()=>{ const V={status:"void",void_redated:"void: re-dated",match_id:1}, W={status:"graded",result:"win",ticket_result:"win",units_returned:1.9,ticket_legs:1}, N={status:"graded",ticket_result:"loss",units_returned:0}, E={...EARLY,exec_market_p:0.44}, at=m=>({updated_at:AT(m)});
  const cases={ single:[[{...V,...at(1)},{...W,...at(1)}],[{...FILL,...E,...at(5)},{...FILL,...E,...at(5)}]],
    settled:[[{...N,result:"loss",...at(1)},{...N,result:"win",...at(1)}],[{...V,...at(5)},{...W,...at(5)}]],
    settledlast:[[{...V,...at(1)},{...W,...at(6)}],[{...N,result:"loss",...at(5)},{...N,result:"win",...at(5)}]],
    otherleg:[[{...FILL,...E,match_id:1,...at(1)},{...FILL,...E,match_id:2,...at(1)}],[{match_id:71,kickoff:"2026-11-20T01:00:00Z",market_p:0.4,...at(5)},{match_id:72,market_p:0.4,...at(5)}]],
    waiting:[[{...FILL,...E,result:"win",...at(9)},{...FILL,...E,...at(1)}],[{...FILL,fill_price:0.41,...E,exec_market_p:0.3,...at(5)},{...FILL,fill_price:0.41,...E,exec_market_p:0.3,...at(5)}]],
    half:[[{...FILL,...E,...at(9)},{...FILL,...E,...at(1)}],[at(5),at(5)]] };
  const T=makeTab(makeDb()), o={}; await settle(); const row=c=>[c.status,c.result??null,c.fill_price??null,c.exec_market_p,c.units_returned??null].join(" "), legs=x=>x.map((y,i)=>pos({id:"L"+i,game:"g"+i+" a @ h",call_type:"parlay_leg",parlay_id:"P-2026-11-09-Z",...y}));
  for(const [k,[a,b]] of Object.entries(cases)){ T.ctx.__a=book(legs(a),[]); T.ctx.__b=book(legs(b),[]); const m=T.ev("[ledgerMerge(__a,__b),ledgerMerge(__b,__a)]").map(m=>({s:m.L.calls.map(row),lost:m.lost?m.lost.calls.map(row).sort():null}));
    const db=makeDb(); seedStore(db,book(legs(b),[],{rev:15}),15); const D=makeTab(db); await settle(); await bring(D,legs(a)); o[k]={m,imp:D.local().calls.map(row),aside:((setAside(D)||{}).calls||[]).map(row).sort()}; } return o; };
const GAME2={match_id:12,kickoff:"2026-11-20T23:00:00Z",market_p:0.61}, mids=T=>((setAside(T)||{}).calls||[]).map(c=>[c.match_id,c.status,c.fill_price??null]);
S.othergame=async()=>{ const o={}; for(const k of ["gradefirst","gradelater"]){ const {db,A,B}=await two({match_id:11}), g=()=>A.edit(L=>grade(L)), x=()=>B.edit(L=>Object.assign(L.calls[0],GAME2)), [P,Q]=k==="gradefirst"?[A,B]:[B,A];
  later(db); (P===A?g:x)(); await P.drain(); later(db); (Q===A?g:x)(); await Q.drain(); o[k]=await end(db,Q,{kept:mids(Q)}); if(k==="gradefirst"){ later(db); await bring(B,[pos({match_id:11,...FILL,...EARLY})]); await B.drain(); o.next=mids(B); } } return o; };
// two tabs of one browser whose storage has no room left: the store's price is on one, the other prices the same call
S.tabsroom=async()=>{ const db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const B=makeTab(db), T1=makeTab(db); await settle(); const T2=makeTab(db); share(T1,T2); await settle(); [B,T1,T2].forEach(acts);
  const KS=[KEY,ASIDE,"bd_ledger_v1_store_sets","bd_ledger_v1_store_pending"], size=q=>(T1.store.get(q)||"").length, max=KS.reduce((a,q)=>a+size(q),0)+400, set=T1.store.set.bind(T1.store); let room=true;
  T1.ls.fail=T2.ls.fail=()=>false; T1.store.set=(k,v)=>{ if(room&&KS.reduce((a,q)=>a+(q===k?String(v).length:size(q)),0)>max) throw new Error("QuotaExceededError"); return set(k,v); };
  later(db); B.ev('recordFill("s1","limit","0.49")'); for(let i=0;i<3;i++) add(B,"b"+i); await B.drain(); later(db); T1.edit(L=>{ L.calls[0].model_note="x"; }); await T1.drain(); later(db); T2.ev('recordFill("s1","limit","0.47")'); await T2.drain();
  later(db); add(T1,"n1"); await T1.drain(); const o={full:await end(db,T1)}; room=false; later(db); add(T1,"n2"); await T1.drain(); o.room=await end(db,T1); later(db); add(T1,"n3"); await T1.drain(); o.after=T1.note(); return o; };
// a found save's open version, later than this page's grade: its stamp alone came
S.foundstamp=async()=>{ const db=makeDb(); seedStore(db,book([pos()],[],{rev:15}),15); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; A.edit(L=>grade(L)); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>{ L.calls[0].market_p=0.55; }); await B.fireTimers(); db.clock.now+=1000; a.wake(); await settle(); await A.drain(); return {...await end(db,A),found:(head(db).found||[]).map(f=>f.calls)}; };
// a found save that holds the fill as this page last read it, corrected here while this page's own save slept
S.foundown=async()=>{ const o={}; for(const k of ["more","bare"]){ const db=makeDb(); seedStore(db,book([pos(FILL)],[],{rev:15}),15); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); acts(A); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; if(k==="more") add(B,"b1"); else B.edit(()=>{}); await B.fireTimers(); db.clock.now+=1000; A.ev('recordFill("s1","limit","0.49")'); a.wake(); await settle(); await A.drain(); o[k]={...await end(db,A),held:(await held(db)).calls,found:(head(db).found||[]).length}; } return o; };
// many differing versions: the note names ten
S.names=async()=>{ const db=makeDb(), cs=x=>Array.from({length:12},(_,i)=>pos({id:"p"+i,game:`g${i} a @ h`,...FILL,...x})); seedStore(db,book(cs(),[],{rev:15}),15); const T=makeTab(db); await settle(); return {said:await bring(T,cs({fill_price:0.49,updated_at:AT(1)})),n:aside(T).calls.length}; };
// several records in one merge, a two-leg ticket among them, and in one import: every one by the rule, every version counted
S.many=async()=>{ const o={}, leg=(id,x)=>pos({id,game:id+" a @ h",call_type:"parlay_leg",parlay_id:"P-2026-11-09-Z",...x}), F={id:"k1",ticker:"T",qty:1}, row=c=>[c.id,c.status,c.fill_price??null,c.units_returned??null];
  const sh=(L,a,note)=>({s:L.calls.filter(c=>/^(s1|L1|L2)$/.test(c.id)).map(row),k:(L.fills||[]).map(f=>f.open_fee??null),aside:a&&{c:a.calls.map(c=>[...row(c),c.exec_mode==="operator_early"]).sort(),k:a.fills.map(f=>f.open_fee??null)},n:+(/⚠ (\d+) other version/.exec(note)||[])[1],stood:+(/but (\d+) where/.exec(note)||[])[1]}), kept=T=>setAside(T);
  { const db=makeDb(); seedStore(db,Object.assign(book([pos(),leg("L1"),leg("L2")],[],{rev:15}),{fills:[{...F,updated_at:AT(-60)}]}),15); const A=makeTab(db), B=makeTab(db); await settle(); acts(A); acts(B); later(db);
    A.ev('recordFill("L1","limit","0.47")'); A.edit(L=>{ grade(L,{...GRADE,units_returned:1.92}); for(const c of L.calls.filter(c=>c.parlay_id)) Object.assign(c,GRADE,{ticket_result:"win"}); L.fills[0].open_fee=0.17; }); await A.drain(); later(db);
    B.ev('recordFill("L1","limit","0.49"); executeEarly("L1")'); B.edit(L=>{ grade(L,{...GRADE,units_returned:1.67}); L.fills[0].open_fee=0.2; }); await B.drain(); o.save=sh((await readStore(db)).L,kept(B),B.note()); }
  { const db=makeDb(); seedStore(db,book([pos({...FILL,fill_price:0.41}),leg("L1",FILL),leg("L2",FILL)],[],{rev:15}),15); const T=makeTab(db); await settle(); const x={...FILL,fill_price:0.49,updated_at:AT(1)}, said=await bring(T,[pos({...x,fill_price:0.43}),leg("L1",x),leg("L2",x)]); o.imp=sh(T.local(),kept(T),said); } return o; };
// a view with no store, whose import collapses a graded copy; a Kalshi fee only this browser's older copy holds; two bets, one executed early
S.rest=async()=>{ const o={}; { const T=makeTab(null,{clock:{now:Date.parse("2026-11-09T12:00:00Z")},local:{[KEY]:JSON.stringify(book([twin("K2","2026-11-09",LOSS)],[],{rev:15}))}}); await settle(); await bring(T,[twin("K1","2026-11-08",GRADE)]); o.nostore=[T.local().calls.map(c=>c.id),aside(T).calls.map(c=>c.result)]; }
  { const db=makeDb(), F=x=>[{id:"k1",ticker:"T",qty:1,updated_at:AT(0),...x}]; seedStore(db,Object.assign(book([pos()],[],{rev:15}),{fills:F()}),15); const T=makeTab(db,{local:{[KEY]:JSON.stringify(Object.assign(book([pos()],[],{rev:14}),{fills:F({open_fee:0.3})}))}}); await settle(); o.boot=aside(T).fills.map(f=>f.open_fee); }
  { const {db,A,B}=await two({match_id:11}); acts(A); later(db); A.ev('executeEarly("s1")'); await A.drain(); later(db); B.edit(L=>grade(L,{pick:"AWAY"})); await B.drain(); o.bets=(await end(db,B)); } return o; };
// what the two functions of the returns write: a value-shadow single with a claim, and a ticket of two
S.returns=async()=>{ const T=makeTab(makeDb()); await settle(); T.ctx.__c=pos({call_type:"value_shadow",result:"win",claim_market_p:0.4,shadow_units:1}); T.ctx.__t=[1,2].map(i=>pos({id:"L"+i,call_type:"parlay_leg",result:"win",claim_market_p:0.4}));
  return {single:T.ev("gradeReturns(__c)"),ticket:T.ev("ticketReturns(__t)"),lists:T.ev("[LEDGER_GRADE,LEDGER_RETURNS]")}; };
S.words=async()=>{ const {db,A,B}=await two(); later(db); A.edit(L=>grade(L)); await A.drain(); later(db); B.edit(L=>{ L.calls[0].market_p=0.55; }); await B.drain(); return B.note(); };
"""


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    d = tmp_path_factory.mktemp("cockpit834e")
    now, html, old = base._page_code(), base._html(), BEFORE.read_text(encoding="utf-8")
    store, imp = old.split("// ---- the import\n")
    (d / "after.js").write_text(now, encoding="utf-8")
    (d / "before.js").write_text(store, encoding="utf-8")
    lib, rest = base.HARNESS.split("const S = {};")
    tail = rest[rest.rindex("(async()=>{ const out = await S[SCEN]()"):]
    legs = [base._line(html, "const PLACEHOLDER_LABEL=")] + [base._fn(html, n) for n in ("movedLeg", "redatedLabel")]
    acts = "\n".join([base._line(html, "const DRAW_LADDER_LABEL="), base._line(html, "const EARLY_MARKER_PP="), base._line(html, "const fillMine=")]
                     + [base._fn(html, n) for n in ("isShadow", "isDrawLadder", "kickedOff", "pressedBet", "price3", "fillText", "fillPlan", "recordFill", "executeEarly")])
    for page, own in (("after", "\n".join(base._fn(html, n) for n in ("upsertCalls", "importLedgerDoc", "importApply"))), ("before", imp)):
        imports = "\n".join(legs + [own])
        (d / f"harness_{page}.js").write_text(f"const CSV_CONTROL='', IMPORT={json.dumps(imports)}, ACTS={json.dumps(acts)};\n"
                                              + lib + SCENARIOS + tail, encoding="utf-8")

    def _run(scen, page="after"):
        r = subprocess.run([node, str(d / f"harness_{page}.js"), str(d / f"{page}.js"), scen], capture_output=True, text=True,
                           timeout=120, env={**os.environ, "TZ": "UTC", "LC_ALL": "en_US.UTF-8"})
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return _run


def _is(c, **want):
    assert {k: c[k] for k in want} == want, c


GRADED = dict(status="graded", result="win", back=2)
FILLED = dict(type="limit", fill=0.47)
EARLY = dict(early=True, exec=0.44)
STOOD = "1 differing version(s) decided by the newer updated_at, but 1 where a grade, a fill, an execution, a void leg or a closing reference stood over its absence"
WHICH = "⚠ 1 other version(s) of a record, with a grade, a fill, an execution, a closing reference or a void leg this ledger does not hold the same, set aside in "
ASIDE = WHICH + "the store (cockpit/ledger/aside: "


# ---- (g): each path of #1399 the PR shuts, before and after ----

@pytest.mark.parametrize("scen", ["save", "restamp", "load", "found"])
def test_a_graded_call_stands_over_an_open_one_stamped_later(run, scen):
    """B2: at a save, at a save of a tab that never touched the call, at a load with edits made meanwhile, and against a
    save found after the switch."""
    old, new = run(scen, "before"), run(scen)
    assert old["s"]["status"] == "open" and old["s"]["result"] is None
    _is(new["s"], **GRADED)
    assert new["aside"] is None


def test_a_later_fill_joins_the_stored_grade_and_the_note_says_what_stood(run):
    old, new = run("save", "before"), run("save")
    _is(old["s"], status="open", **FILLED)
    _is(new["s"], **GRADED, **FILLED)
    _is(new["A"], **GRADED, **FILLED)                                   # the device that graded it
    assert STOOD in new["note"] and "stood over its absence" not in old["note"]


def test_a_later_grade_keeps_the_stored_fill(run):
    assert run("savegrade", "before")["s"]["fill"] is None
    _is(run("savegrade")["s"], **GRADED, **FILLED)


def test_a_later_relog_keeps_the_operators_execution_and_fill(run):
    old, new = run("relog", "before")["s"], run("relog")["s"]
    _is(old, fill=None, early=False, exec=0.6)
    _is(new, early=True, exec=0.5, p=0.6, **FILLED)                     # the re-log's price context comes in beside them


def test_two_tabs_of_one_browser_show_the_grade(run):
    _is(run("tabs", "before")["view"], status="open", fill=None)
    _is(run("tabs")["view"], **GRADED, **FILLED)


def test_what_came_from_a_found_save_counts_a_grade_or_a_fill_that_stood(run):
    for scen, want in (("found", {**GRADED, **FILLED}), ("foundfill", dict(status="open", p=0.55, **FILLED))):
        old, new = run(scen, "before"), run(scen)
        assert old["found"] == [0] and old["s"]["fill"] is None
        _is(new["s"], **want)
        assert new["found"] == [1] and "1 call(s), 0 fill(s) and 0 claim key(s) came from it, " + STOOD in new["note"]


def test_f1_an_older_export_never_takes_a_record_back(run):
    old, new = run("imp", "before"), run("imp")
    _is(old["open"]["s"], fill=None, early=False)
    _is(new["open"]["s"], status="open", **FILLED, **EARLY)
    _is(old["graded"]["s"], result="loss", back=0, fill=None)
    _is(new["graded"]["s"], **GRADED, **FILLED)
    _is(new["graded"]["aside"]["calls"][0], result="loss", back=0)       # the file's other result: set aside and counted
    assert ASIDE + "s1 of 2026-11-" in new["graded"]["said"]
    assert old["bare"]["s"]["fill"] is None and new["bare"]["s"]["fill"] == 0.47
    assert old["over"]["s"]["fill"] is None
    _is(new["over"]["s"], **GRADED, **FILLED)                            # the file's grade comes in and takes the page's fill
    for k in ("open", "bare"):
        assert "0 updated · 1 unchanged/kept (merged by key; a grade, a fill and an execution never go back)" in new[k]["said"]
        assert new[k]["aside"] is None
    _is(new["void"]["s"], **GRADED)                                      # 847 2(c)(ii): a grade over a void, which is set aside and counted
    assert new["void"]["aside"]["calls"][0]["status"] == "void" and ASIDE + "s1 of 2026-11-" in new["void"]["said"]


def test_f1_a_newer_export_comes_in_and_takes_what_it_lacks(run):
    old, new = run("impnew", "before"), run("impnew")
    _is(old["open"]["s"], fill=None, early=False)
    _is(new["open"]["s"], p=0.6, **FILLED, **EARLY)
    assert "1 updated" in new["open"]["said"] and new["open"]["aside"] is None
    assert old["price"]["aside"] is None
    assert new["price"]["s"]["fill"] == 0.49 and new["price"]["aside"]["calls"][0]["fill"] == 0.47
    assert old["grade"]["aside"] is None
    assert new["grade"]["s"]["result"] == "loss" and new["grade"]["aside"]["calls"][0]["result"] == "win"
    # a ledger corrected by hand in its export: the same stamp, or none, and the file's word stands as it did
    assert new["hand"]["s"]["p"] == new["none"]["s"]["p"] == 0.61
    # the file's grade over the page's later open call, whose fill price is the later one
    _is(new["file"]["s"], **GRADED, **FILLED)
    assert new["file"]["aside"]["calls"][0]["fill"] == 0.49


def test_f1_an_import_at_a_page_behind_the_store_leaves_the_stores_grade(run):
    assert run("impbehind", "before")["s"]["status"] == "open"
    _is(run("impbehind")["s"], **GRADED, **FILLED)


def test_an_import_of_a_position_under_another_id_keeps_the_ledgers_id(run):
    o = run("imptwin")
    assert o["held"] == ["K2"] and (o["s"]["p"], o["s"]["fill"]) == (0.6, 0.47), o


def test_an_import_leaves_a_void_or_moved_leg_as_it_stands(run):
    old, new = run("impleg", "before"), run("impleg")
    _is(new["void"], status="void", **FILLED)                            # the file's fill is taken, the void stands
    assert old["void"]["fill"] is None
    assert old["moved"]["kick"] == new["moved"]["kick"] == "2026-11-20" and "1 unchanged/kept" in new["moved"]["said"]
    _is(new["stale"], **GRADED)                                          # a file's void never replaces a grade
    assert ASIDE + "s1 of 2026-11-" in new["stale"]["said"] and "1 unchanged/kept" in new["stale"]["said"]


def test_a_kalshi_fills_fee_is_not_lost_nor_an_imports_one_refused(run):
    old, new = run("fees", "before"), run("fees")
    assert "open_fee" not in old["save"] and "open_fee" not in old["imp"]["f"]
    for f in (new["save"], new["imp"]["f"], new["stays"]["f"]):
        assert (f["open_fee"], f["close_fee"]) == (0.17, 0.02)
    assert "1 Kalshi fill(s) took a fee" in new["imp"]["said"] and "took a fee" not in new["stays"]["said"]
    assert new["imp"]["aside"] is new["stays"]["aside"] is None
    d = new["differs"]
    assert (d["f"]["open_fee"], d["f"]["close_fee"], d["aside"]["fills"][0]["open_fee"]) == (0.2, 0.02, 0.17) and ASIDE + "f1 of 2026-11-" in d["said"]


# ---- both sides hold a value and the two differ ----

@pytest.mark.parametrize("what, field, stays, gone", [("fill", "fill", 0.49, 0.47), ("grade", "result", "loss", "win"), ("early", "exec", 0.41, 0.44)])
def test_the_later_stamp_stays_and_the_other_is_set_aside_and_counted(run, what, field, stays, gone):
    old, new = run("both", "before")[what], run("both")[what]
    assert old["s"][field] == new["s"][field] == stays
    assert old["aside"] is None and new["aside"]["calls"][0][field] == gone
    assert ASIDE + "s1 of 2026-11-" in new["note"] and "stood over its absence" not in new["note"]


def test_a_grade_takes_the_later_of_two_fill_prices(run):
    o = run("both")["mixed"]
    _is(o["s"], status="graded", fill=0.49)
    _is(o["aside"]["calls"][0], status="graded", fill=0.47)


def test_a_graded_call_takes_the_press_and_its_returns_are_computed_again(run):
    """847 item 2(b): "the graded copy takes the press ... and its returns are computed again at the execution's price; the
    version with the old figures is set aside and counted"."""
    o = run("gradedearly")
    _is(o["s"], status="graded", result="win", early=True, exec=0.44, back=round(1 / 0.44, 4))
    _is(o["aside"]["calls"][0], status="graded", early=False, exec=0.5, back=2)
    assert len(o["aside"]["calls"]) == 1 and ASIDE + "s1 of 2026-11-" in o["note"]


def test_nothing_is_carried_between_two_bets_of_one_id(run):
    o = run("twobets")
    for k in ("pick", "game"):
        assert o[k]["s"]["fill"] is None and o[k]["s"]["p"] == 0.6 and o[k]["aside"]["calls"][0]["fill"] == 0.47
    assert o["pick"]["s"]["pick"] == "AWAY"


def test_a_version_without_them_never_replaces_one_set_aside_with_them(run):
    assert run("asidekeeps", "before") == [1, 1, 1, 1, 1]
    assert run("asidekeeps") == [1, 2, 2, 1, 1]


def test_316_nothing_is_merged_while_the_other_version_cannot_be_set_aside(run):
    o = run("asidefails")
    assert o["same"] and o["s"]["fill"] == 0.47 and o["mine"]["fill"] == 0.49
    assert "SET-ASIDE FAILED (the store did not take it: unavailable) — 1 records kept in the ledger" in o["note"]
    assert o["next"]["s"]["fill"] == 0.49 and o["next"]["aside"]["calls"][0]["fill"] == 0.47


def test_316_nothing_is_imported_while_the_other_version_cannot_be_set_aside(run):
    o = run("impfails")
    assert o["same"] and o["timers"] == 0
    assert o["said"] == "Import failed: SET-ASIDE FAILED (the store did not take it: unavailable) — 1 records kept in the ledger"
    assert "1 new · 1 updated" in o["then"] and o["next"]["s"]["fill"] == 0.49 and o["next"]["aside"]["calls"][0]["fill"] == 0.47


def test_two_tabs_other_version_is_set_aside_once_and_told_once(run):
    o = run("tabsaside")
    assert o["v"]["fill"] == o["s"]["fill"] == 0.49 and o["aside"]["calls"][0]["fill"] == 0.47
    assert o["n"] == 0 and o["told"] == 1
    f = run("tabsfull")
    assert WHICH + "this open page alone until the next save (this browser's storage is full: s1 of 2026-11-" in f["note"]
    assert f["aside"]["calls"][0]["fill"] == 0.47


def test_a_view_with_no_store_says_it_too(run):
    o = run("tabsnostore")
    assert o["s"]["fill"] == 0.49 and o["aside"]["calls"][0]["fill"] == 0.47
    here = WHICH + "this browser until the next save (bd_ledger_v1_set_aside: s1 of 2026-11-"
    assert o["load"].startswith("store: loading") and here in o["boot"]                            # told while the page still looked for a store
    assert here in o["first"] and o["then"].endswith("(the private store is not available in this view)")


def test_a_found_saves_other_version_is_set_aside_though_no_second_save_follows(run):
    old, new = run("foundaside", "before"), run("foundaside")
    assert old["ok"]["aside"] is None and new["ok"]["aside"]["calls"][0]["fill"] == 0.49
    assert new["ok"]["saves"] == 1 and new["ok"]["s"]["fill"] == 0.47 and ASIDE + "s1 of 2026-11-" in new["ok"]["note"]
    assert "could NOT be merged (SET-ASIDE FAILED" in new["full"]["first"]
    for k in ("ok", "edit"):                                                                  # what gave way did not come
        assert "0 call(s), 0 fill(s) and 0 claim key(s) came from it" in new[k]["note"], new[k]["note"]


def test_an_import_sets_aside_what_its_saves_collapse_drops(run):
    old, new = run("impcollapse", "before"), run("impcollapse")
    assert "K2" not in old["said"] and new["held"] == ["K1"]
    assert new["aside"]["calls"][0]["fill"] == 0.47 and "kept K1 over K2; the other 1 copy(ies) (K2) set aside in the store (cockpit/ledger/aside)" in new["said"]
    plain = run("implain")                                                 # as at a merge: every copy the collapse drops
    assert [c["fill"] for c in plain["aside"]["calls"]] == [None] and "other version(s)" not in plain["said"] and "1 duplicate(s) collapsed" in plain["said"]


def test_the_load_sets_aside_a_grade_or_a_fill_the_store_lacks(run):
    old, new = run("bootaside", "before"), run("bootaside")
    for k in ("grade", "fill", "price"):
        assert old[k]["aside"] is None and "1 record(s) of this browser's older copy" in new[k]["note"]
        assert new[k]["shown"]["status"] == "open" and new[k]["shown"]["fill"] == (0.49 if k == "price" else None)        # the store wins at a load, as before
    _is(new["grade"]["aside"]["calls"][0], **GRADED)
    _is(new["fill"]["aside"]["calls"][0], **FILLED)
    _is(new["price"]["aside"]["calls"][0], **FILLED)
    assert new["same"]["aside"] is new["stamp"]["aside"] is None and len(new["later"]["aside"]["calls"]) == 1


# ---- the merge settles ----

def test_two_devices_end_with_one_text_and_stop_differing(run):
    o = run("settles")
    _is(o["s"], **GRADED, **FILLED)
    assert o["same"] == 1 and "0 differing" in o["na"] and "0 differing" in o["nb"]


def test_the_grade_carries_the_later_stamp_so_an_older_page_keeps_it(run):
    assert run("oldpage", "before") == ["open", "open", "open"]
    assert run("oldpage") == ["open", "graded", "graded"]               # the older page's own save is out of reach; the next puts it right


def test_the_rules_own_words_on_two_versions_of_one_record(run):
    o = run("rule")
    # 847 2(c)(ii): "GRADED STANDS OVER VOID at a merge, as it does at an import ... The void version is set aside and counted"
    assert (o["void"]["status"], o["void"]["lost"], o["void"]["stood"]) == ("graded", ["later"], True)
    # (iii) "A waiting leg's result stands over its absence"; a result no leg holds is set aside, not carried
    assert (o["waitleg"]["result"], o["waitleg"]["lost"], o["waitleg"]["stood"]) == ("win", [], True) and o["waitlegs"]["lost"] == ["earlier"]
    assert (o["wait"]["result"], o["wait"]["lost"]) == (None, ["earlier"]) and o["ticket"]["lost"] == ["earlier"]
    assert (o["nolabel"]["status"], o["nolabel"]["lost"]) == ("graded", []) and o["barevoid"]["lost"] == ["later"]
    assert (o["price"]["fill"], o["price"]["stood"], o["price"]["lost"]) == (0.47, True, []) and o["prices"]["lost"] == ["earlier"]
    assert (o["type"]["type"], o["type"]["fill"], o["type"]["lost"]) == ("market", 0.47, ["earlier"])
    # another match id is another bet: nothing is carried; an id only one of them names is the same bet
    assert (o["mid"]["fill"], o["mid"]["lost"]) == (0.47, []) and (o["onemid"]["fill"], o["onemid"]["lost"]) == (0.47, [])
    for k in ("twosame", "twowait", "twoleg"):
        assert o[k]["lost"] == ["earlier"] and not o[k]["stood"], k
    assert o["twoplain"]["lost"] == [] and o["closes"]["lost"] == []       # a pick, or a close-default price: by the stamp, no warning
    assert o["undef"] is False and o["count"] == [1, 1, 0, 1]
    # match ids are machine-local: two of them, or a missing one, are one game where the recorded starts are within the hour,
    # never by a placeholder or a bare date; one id is one game wherever it moved (847 2(e) as 850 1(c) amends it)
    assert (o["hour"]["fill"], o["hour"]["lost"]) == (0.47, []) and (o["samemid"]["fill"], o["samemid"]["lost"]) == (0.47, [])
    for k in ("moved", "midnight", "noclock"):
        assert (o[k]["fill"], o[k]["lost"]) == (None, ["earlier"]), k
    assert o["againtime"]["lost"] == []                                    # the same price pressed again is no other fill
    # (iv) "A leg void as re-dated is out of its ticket for good ... so it stands over a later copy of the leg that carries a
    # result": an open ticket's; a settled one stands whole (850 1(d)). A single's void goes by the stamp (i)
    assert [o[k]["status"] for k in ("leg", "legfill", "legnomid", "legresult", "legtwo", "single")] == ["void", "void", "void", "void", "open", "open"]
    assert o["leg"]["fill"] == o["legfill"]["fill"] == 0.47 and o["legfill"]["lost"] == [] and o["legresult"]["lost"] == ["later"]
    assert (o["leggraded"]["status"], o["leggraded"]["lost"]) == ("graded", ["earlier"])
    # with no match id on it the page asks such a leg again at each intake, so there a result goes by the stamp
    assert (o["legnomidresult"]["status"], o["legnomidresult"]["lost"]) == ("open", [])
    assert o["twoprice"]["lost"] == ["earlier"] and (o["nullmoved"]["fill"], o["nullmoved"]["lost"]) == (None, ["earlier"])
    assert [o[k]["claim"] for k in ("claimlater", "claimless", "claimfirst")] == ["2026-11-09T12:01:00.000Z", "2026-11-09T12:01:00.000Z", "2026-11-09T11:51:00.000Z"]


def test_the_pages_own_acts_on_one_ledger_are_no_other_version(run):
    """1(e): "The page's own acts on one ledger ... are not under this rule"."""
    o = run("own")
    assert o["o"] == [[0.49, False], [0.51, False], [0.51, False]] and o["drawn"] == 0
    assert o["fee"] == [0.2, False]                                        # a Kalshi fill's fee that this page changed
    # another device's copy from before the corrections meets them at that device's save, which sets it aside; this page's own none
    assert o["theirs"] == [[True, [0.47]]] and o["docs"] == 1
    assert o["met"] and o["s"]["fill"] == 0.53 and "other version(s)" not in o["note"]
    for k, f in run("foundown").items():
        assert f["found"] == 1 and f["held"] == (["a1", "b1", "s1"] if k == "more" else ["a1", "s1"])
        assert f["s"]["fill"] == 0.49 and f["aside"] is None and "other version(s)" not in f["note"], f["note"]
    want = {k: [["n1", "s1"], 0.51] for k in ("all", "aside")}
    assert run("ownfull", "before") == run("ownfull") == want


def test_another_devices_version_is_told_by_the_save_that_meets_it_and_not_again(run):
    o = run("toldonce")
    assert o["told"] == [True, False, True] and o["s"]["fill"] == 0.49 and o["drawn"] == 0      # nothing on this page changed
    assert o["A"]["calls"][0]["fill"] == 0.47


def test_one_game_under_two_machines_match_ids_is_one_bet(run):
    assert run("machine", "before")["host"]["s"]["fill"] is None
    o = run("machine")
    for k in ("host", "claim"):
        _is(o[k]["s"], early=True, exec=0.5, p=0.6, **FILLED)
        assert o[k]["aside"] is None and o[k]["mid"] == 12
    # an execution recorded before the later page's claim stands beside its own claim, frozen as one ledger freezes it
    assert o["claim"]["claim"] == ["2026-11-09T10:30:00.000Z", 0.5, 0.68, 0.52, 0.51]


def test_another_bet_that_gives_way_to_a_grade_is_set_aside(run):
    old, new = run("othergame", "before"), run("othergame")
    assert old["gradefirst"]["s"]["status"] == "open" and old["gradelater"]["aside"] is None and old["next"] == []
    _is(new["gradefirst"]["s"], **GRADED)
    assert new["gradefirst"]["kept"] == [[12, "open", None]] and ASIDE + "s1 of 2026-11-" in new["gradefirst"]["note"]
    a, b = new["gradelater"], old["gradelater"]                             # the later stamp, as it was: nothing of 1(e) is in it
    assert {k: v for k, v in a.items() if k != "note"} == {k: v for k, v in b.items() if k != "note"}
    assert a["note"] == b["note"].replace("calls 1 → 1", "calls 1 → 1 (1 taken out)")      # 843 item 2: another bet, so one is gone
    # a file's press and fill on the graded bet: it takes both, and its version without them is set aside beside the other bet
    assert new["next"] == [[12, "open", None], [11, "graded", None]]


def test_what_a_full_browser_cannot_take_waits_in_the_page_for_the_store(run):
    assert run("tabsroom", "before")["full"]["s"]["fill"] == 0.47
    o = run("tabsroom")
    for k in ("full", "room"):                                             # 847 3(a): the store takes it, whatever room the browser has
        assert o[k]["s"]["fill"] == 0.47 and [c["fill"] for c in o[k]["aside"]["calls"]] == [0.49], k
    assert WHICH + "this open page alone until the next save (this browser's storage is full: s1 of 2026-11-" in o["full"]["note"]
    assert "⚠" not in o["room"]["note"] and "⚠" not in o["after"]


def test_a_stamp_alone_that_came_from_a_found_save_is_not_counted(run):
    assert run("foundstamp", "before")["found"] == [1]                     # there the open version did replace the grade
    o = run("foundstamp")
    _is(o["s"], **GRADED)
    assert o["found"] == [0] and "0 call(s), 0 fill(s) and 0 claim key(s) came from it" in o["note"]


def test_the_note_names_ten_versions_and_counts_the_rest(run):
    o = run("names")
    assert o["n"] == 12 and "⚠ 12 other version(s)" in o["said"] and "; and 2 more)" in o["said"]
    assert "p9 of " in o["said"] and "p10 of " not in o["said"]


def test_every_record_of_one_merge_goes_by_the_rule_and_every_version_is_counted(run):
    old, o = run("many", "before")["save"], run("many")
    assert old["s"][1:] == [["L1", "open", 0.49, None], ["L2", "open", 0.49, None]] and old["aside"] is None
    s = o["save"]
    assert s["s"] == [["s1", "graded", None, 1.67], ["L1", "graded", 0.49, 4], ["L2", "graded", 0.49, 4]] and s["k"] == [0.2]      # two legs at 0.5: 1/0.25
    # the open legs' later fill price and execution are taken: the versions with the old figures are what is set aside
    assert s["aside"] == {"c": [["L1", "graded", 0.47, 2, False], ["L2", "graded", 0.47, 2, False], ["s1", "graded", None, 1.92, False]], "k": [0.17]}
    assert (s["n"], s["stood"]) == (4, 2)
    i = o["imp"]
    assert [c[2] for c in i["s"]] == [0.43, 0.49, 0.49] and [c[2] for c in i["aside"]["c"]] == [0.47, 0.47, 0.41] and i["n"] == 3


def test_an_import_takes_the_files_later_stamp_on_the_same_record_alone(run):
    """The review of #1411, and 847 3(b): "The page merges the store's ledger as a save does and then applies the file". The
    same record in the file keeps the later stamp. Another device's edit from between the two is in this ledger by then: the
    file's later word goes over its price, and the fee it changed is set aside. A file that lacks a grade, a fill or a fee
    gives its stamp to none of them: the other device's correction of each stands."""
    o = run("impstamp")
    assert o["still"]["at"] == ["2026-11-09T12:10:00.000Z"] * 2 and "0 updated · 1 unchanged/kept" in o["still"]["said"]
    assert "⚠" not in o["still"]["said"] and "took a fee" not in o["still"]["said"]
    assert (o["same"]["p"], o["same"]["fee"]) == (0.5, 0.17) and "1 updated" in o["same"]["said"] and ASIDE + "k1 of " in o["same"]["said"]
    assert o["less"]["at"] == ["2026-11-09T12:05:00.000Z"] * 2
    assert (o["less"]["result"], o["less"]["fill"], o["less"]["fee"]) == ("loss", 0.49, 0.2)
    assert "0 updated · 1 unchanged/kept" in o["less"]["said"] and "⚠" not in o["less"]["said"] and "took a fee" not in o["less"]["said"]


def test_a_parlay_ticket_is_decided_as_one_bet(run):
    """It settles, fills and executes on all its legs at once: no merge or import takes one leg from each side."""
    old, new = run("ticket", "before"), run("ticket")
    want = {  # the legs that stand (status, result, fill, execution price, return), the versions set aside
        "single": (["void  0.47 0.44 ", "graded win 0.47 0.44 2.2727"], ["graded win  0.5 1.9"]),   # settled as a single, over open: it takes the fill and the press, and is computed again
        "settled": (["void   0.5 ", "graded win  0.5 1.9"], ["graded loss  0.5 0", "graded win  0.5 0"]),
        "settledlast": (["void   0.5 ", "graded win  0.5 1.9"], ["graded loss  0.5 0", "graded win  0.5 0"]),
        "otherleg": (["open  0.47 0.44 "] * 2, []),                        # the other machine's file, one game moved
        "waiting": (["open win 0.47 0.44 ", "open  0.47 0.44 "], ["open  0.41 0.3 "] * 2),
        "half": (["open  0.47 0.44 "] * 2, [])}
    for k, (s, aside) in want.items():
        for side in new[k]["m"]:
            assert side == {"s": s, "lost": aside}, k
        assert (new[k]["imp"], new[k]["aside"]) == (s, aside), k
    assert old["settledlast"]["m"][0]["s"] == ["graded loss  0.5 0", "graded win  0.5 1.9"]        # one leg from each
    assert old["waiting"]["m"][0]["s"] == ["open win 0.47 0.44 ", "open  0.41 0.3 "]


def test_what_a_view_with_no_store_a_load_and_two_bets_of_one_id_set_aside(run):
    o = run("rest")
    assert o["nostore"] == [["K1"], ["loss"]] and o["boot"] == [0.3]
    _is(o["bets"]["s"], pick="AWAY", early=False)
    _is(o["bets"]["aside"]["calls"][0], pick="HOME", early=True)


def test_a_merge_counts_what_it_sets_aside_and_what_it_collapses_apart(run):
    o = run("mixed")
    assert ASIDE + "s1 of 2026-11-" in o["note"] and "the other 1 copy(ies) (K2) set aside in the store (cockpit/ledger/aside)" in o["note"], o["note"]
    assert o["note"].count("copy(ies)") == 1
    assert o["held"] == ["K1", "s1"] and len(o["aside"]["calls"]) == 2


def test_the_order_of_a_records_fields_is_no_difference(run):
    assert run("order", "before")["same"] and run("order") == {"same": False, "other": True}


def test_the_fields_are_the_ones_the_pages_own_acts_write(run):
    """A field that Record fill, Execute early or the grading starts to write belongs in the rule's lists."""
    html = base._html()
    lists = {n: json.loads(v) for n, v in re.findall(r"(LEDGER_(?:FILL|EARLY|GRADE|FEE|CLAIM))=(\[[^\]]*\])", html)}
    wrote = lambda f, var: set(re.findall(r"\b" + var + r"\.(\w+)\s*=(?!=)", base._fn(html, f)))
    assert wrote("recordFill", "x") == set(lists["LEDGER_FILL"])
    assert wrote("executeEarly", "x") == set(lists["LEDGER_EARLY"])
    claim = set(re.findall(r"pos\.(claim_\w+)\s*=(?!=)", base._fn(html, "stampTiming")))      # the claim a position is created with
    assert claim == set(lists["LEDGER_CLAIM"])
    # "status" is read as such; the rest labels a grade, dates it or is worked out again from the files; the returns are what
    # the two functions give that the grade and the merge call (847 2(b))
    told = {"status", "graded_date", "close_ref", "ticket_legs", "void_redated", "legacy_join", "id_mismatch", "no_instrument", "not_graded"}
    r = run("returns")
    assert r["single"] == {"units_returned": 0, "shadow_returned": 2, "claim_units_returned": 0, "claim_shadow_returned": 2.5}
    assert r["ticket"] == {"units_returned": 4, "ticket_result": "win", "claim_units_returned": 6.25}
    assert set(r["single"]) == set(r["lists"][1]) and r["lists"][0] == lists["LEDGER_GRADE"]
    assert (wrote("gradeLedger", "[cl]") - told) | set(r["single"]) | set(r["ticket"]) == set(lists["LEDGER_GRADE"])
    assert lists["LEDGER_FEE"] == ["open_fee", "close_fee"]
