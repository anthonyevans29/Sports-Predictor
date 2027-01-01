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
const boxes=T=>{ if(T.boxes) return T; const open=T.el("openList"), qs=T.document.querySelectorAll; let html=open.innerHTML; const make=()=>{ T.boxes=[...html.matchAll(/class="(fillType|fillPx)" data-id="([^"]*)"/g)].map(m=>({className:m[1],dataset:{id:m[2]},value:"",focus(o){ T.document.activeElement=this; this.how=o; },...(m[1]==="fillPx"?{selectionStart:0,selectionEnd:0,setSelectionRange(a,b){ this.selectionStart=a; this.selectionEnd=b; }}:{})})); }; make(); T.qs=qs;
  Object.defineProperty(open,"innerHTML",{get:()=>html,set(h){ html=h; make(); }}); T.document.querySelectorAll=s=>s==="#openList tr[data-id]"?(T.rows||drawn(T)):/fillType|fillPx/.test(s)?T.boxes.filter(b=>s.includes(b.className)):qs(s); return T; };
const box=(T,id)=>["fillType","fillPx"].map(k=>(T.boxes.find(b=>b.className===k&&b.dataset.id===id)||{}).value);
const fill=(T,px,id="p",type="limit")=>{ boxes(T); for(const [k,v] of [["fillType",type],["fillPx",px]]) T.boxes.find(b=>b.className===k&&b.dataset.id===id).value=v; return start(Promise.resolve(click(T,".fillBtn",button(id)))); };
const filled=async(T,px,id,type)=>{ const d=fill(T,px,id,type); await settle(); await T.drain(); return d(); };
const has=c=>c&&[c.order_type??null,c.fill_price??null,c.market_p,c.exec_market_p,c.status], all=async db=>(await last(db)).calls.map(has), rowsOf=cs=>cs.map(c=>[c.id,c.pick,c.status,c.fill_price??null]);
// a page open since minute 12 with its rows drawn; the store then changes: by another page (d), or written by hand (theirs)
const stale=async({mine:l,d,theirs,how})=>{ const db=fresh(); if(l) seedStore(db,book(l,[],{rev:15}),15); const [z,T]=slow(db,how); at(db,12); await settle(); boxes(T); at(db,20); if(d){ const D=boxes(wtab(db)); await settle(); await d(D); await D.drain(); } if(theirs) seedStore(db,book(theirs,[],{rev:40}),40); at(db,30); return [db,T,z]; };
// ... and a view without the store, over this browser's copy
const alone=async(l,seed)=>{ const T=wtab(null,{clock:{now:Date.parse(AT(12))},local:{[KEY]:JSON.stringify(book(l,[],{rev:15}))}}); await settle(); T.ev("renderLedger()"); boxes(T); if(seed) T.store.set(KEY,JSON.stringify(book(seed,[],{rev:16}))); return T; };
const wake=async(T,z)=>{ z.armed=false; if(z.wake) z.wake(); await settle(); await T.drain(); };
const asides=T=>((setAside(T)||{}).calls||[]).map(c=>[c.id,c.fill_price??null,c.market_p]);
const two=async(mine,theirs,id="p",px="0.49")=>{ const [db,T]=await stale({mine,theirs}), done=await filled(T,px,id); return {done,said:line(T),now:rowsOf((await last(db)).calls),aside:asides(T)}; };
const G1="2026-11-09T17:05:00Z", G2="2026-11-09T23:05:00Z";

// 869's run: a page open since before another device's load records a fill; the bet is then executed, and won
Q.run=async()=>{ const [db,T]=await stale({d:D=>desk(D,20,0.58)}); const done=await filled(T,"0.49"), a={done,said:line(T),now:await all(db),box:box(T,"p"),row:drawn(T)[0].dataset.f,aside:asides(T).length,same:JSON.stringify((await last(db)).calls)===JSON.stringify(T.local().calls)};
  at(db,31); T.document.querySelectorAll=T.qs; await hit(T,"p"); const b={said:line(T),now:await all(db),drawn:T.el("openList").innerHTML.includes("<b>early</b>")}; await run(T,pick(T,"resultsFile",RES([11,"p"]))); return {a,b,back:P(await last(db)).units_returned}; };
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
  o.ticket=await two(tkt({},{}),tkt({},L61),"L1"); o.legside=await two(tkt({},{}),tkt({},{pick:"AWAY",...MOVED}),"L1"); o.legame=await two(tkt({kickoff:G1},{}),tkt({kickoff:G2,match_id:12,...MOVED},{}),"L2"); o.played=await two(tkt({},{}),tkt({},{result:"win",graded_date:"2026-11-09",...MOVED}),"L2");
  // what the operator typed wrong: the words as before, and nothing recorded
  for(const [k,px,type] of [["price","0.499x","limit"],["type","0.49",""]]){ const [db,T]=await stale({}); const done=await filled(T,px,"p",type); o[k]={done,said:line(T),now:rowsOf((await last(db)).calls),box:box(T,"p")}; }
  // a view without the store: on this browser's copy, as before
  { const T=wtab(null,{clock:{now:Date.parse(AT(12))},local:mine(15)}); await settle(); T.ev("renderLedger()"); const done=await filled(T,"49"); o.nostore={done,said:line(T),now:has(P(T.local()))}; }
  return o; };
// two rows of one match-up are drawn, and the store's record of the pressed one is now what the OTHER row shows: its side, its game, its start
Q.rows=async()=>{ const o={}, L=x=>p({kickoff:G1,log_date:"2026-11-08",...x}), M=x=>p({id:"B",kickoff:G1,log_date:"2026-11-09",...x}), W={updated_at:AT(20)};
  for(const [k,a,b,now] of [["side",{},{pick:"AWAY"},{pick:"AWAY"}],["game",{},{kickoff:G2,match_id:12},{kickoff:G2,match_id:12}],["price",{},{kickoff:G2,market_p:0.58,exec_market_p:0.58},{kickoff:G2,market_p:0.58,exec_market_p:0.58}]]) for(const act of ["fill","exec"]){
    const [db,T]=await stale({mine:[L(a),M(b)],theirs:[L({...now,...W}),M(b)]}); const d=act==="fill"?fill(T,"0.49"):start(Promise.resolve(click(T,".execBtn",drawn(T).find(x=>x.dataset.id==="p")))); await settle(); await T.drain();
    o[k+" "+act]={done:d(),said:line(T),now:(await last(db)).calls.map(c=>[c.id,c.fill_price??null,c.exec_mode??null])}; }
  // the two rows' records have changed places: each press finds its own bet, under the other row's id
  for(const act of ["fill","exec"]){ const [db,T]=await stale({mine:[L({}),M({pick:"AWAY"})],theirs:[L({pick:"AWAY",...W}),M({...W})]}); act==="fill"?fill(T,"0.49"):start(Promise.resolve(click(T,".execBtn",drawn(T).find(x=>x.dataset.id==="p")))); await settle(); await T.drain(); o["swap "+act]=(await last(db)).calls.map(c=>[c.id,c.pick,c.fill_price??null,c.exec_mode??null]); }
  // a ticket's other leg, which another ticket's row shows at its new start and price
  { const [db,T]=await stale({mine:tkt({},{kickoff:G1}).concat(Object.assign(leg(1,{kickoff:G2,market_p:0.58,exec_market_p:0.58}),{id:"X2",parlay_id:"P-2026-11-09-zz"})),theirs:tkt({},{kickoff:G2,market_p:0.58,exec_market_p:0.58,...W})}); await filled(T,"0.49","L1"); o.leg=line(T); }
  return o; };
// without the store, two logs of one bet in this browser: the save keeps the earlier one, and the fill is on it whichever row was pressed
Q.logs=async()=>{ const o={}, one=p({kickoff:KICK,log_date:"2026-11-09"}), K=p({id:"K",kickoff:KICK,log_date:"2026-11-08"}); for(const [k,l] of [["pK",[one,K]],["Kp",[K,one]]]) for(const id of ["p","K"]){ const T=await alone(l); await filled(T,"0.49",id); o[k+" "+id]=rowsOf(T.local().calls); } return o; };
// another device's fill that no row here showed: this one takes its place, and that version is set aside before it is written over
const PAID=x=>({order_type:"limit",fill_price:0.47,fill_recorded_at:AT(20),updated_at:AT(20),...x});
Q.theirs=async()=>{ const o={}; o.other=await two([p()],[p(PAID())]); o.equal=await two([p()],[p(PAID({fill_price:0.49}))]); o.shown=await two([p(PAID({updated_at:AT(0)}))],null); o.moved=await two([p(PAID({updated_at:AT(0)}))],[p(PAID({fill_price:0.45}))]);
  o.ticket=await two(tkt({},{}),tkt({},PAID()),"L1");
  for(const [k,wake] of [["refused",false],["again",true]]){ const [db,T]=await stale({mine:[p()],theirs:[p(PAID())]}); db.failSet=q=>q.startsWith(ASIDES); const done=await filled(T,"0.49"), was=rowsOf((await last(db)).calls); db.failSet=null; if(wake) await filled(T,"0.49"); o[k]={done,said:line(T),was,now:rowsOf((await last(db)).calls),here:rowsOf(T.local().calls),aside:asides(T)}; }
  // the same price under another order type, and a price of less than a cent: other fills
  o.type=await two([p()],[p(PAID({order_type:"market",fill_price:0.49}))]); o.sub=await two([p()],[p(PAID({fill_price:0.475}))],"p","0.47");
  o.legs=await two(tkt({},{}),tkt(PAID(),PAID({fill_price:0.45})),"L1"); o.leg=await two(tkt({},{}),tkt(PAID(),PAID()),"L1");
  // another tab's, in a view without the store; and one that reaches this page while the first is being set aside
  { const T=await alone([p()],[p(PAID())]); await filled(T,"0.49"); o.tab={said:line(T),now:rowsOf(T.local().calls),aside:asides(T)}; }
  { const db=fresh(); let T, n=0; T=wtab(hooked(db,{noSet:q=>{ if(q.startsWith(ASIDES)&&!n++) T.edit(L=>Object.assign(L.calls[0],PAID({fill_price:0.45,fill_recorded_at:AT(29),updated_at:AT(29)}))); }})); at(db,12); await settle(); boxes(T); seedStore(db,book([p(PAID())],[],{rev:40}),40); at(db,30); await filled(T,"0.49"); o.during={now:rowsOf((await last(db)).calls),aside:asides(T).map(a=>a[1]).sort(),why:[...new Set([...db.docs].filter(([q])=>q.startsWith(ASIDES)).map(([,v])=>v.reason))]}; }
  // it fails, and another act waits behind it: both are told
  { const [db,T,z]=await stale({mine:[p()],theirs:[p(PAID())]}); db.failSet=q=>q.startsWith(ASIDES); z.armed=true; const a=fill(T,"0.49"); await settle(); const b=start(press(T,"dedupeBtn")); await settle(); await wake(T,z); o.failed={done:a()&&b(),said:line(T)}; }
  return o; };
// the fill itself: a market order, one recorded again, the price as typed in dollars or cents, a game that has begun, a shadow
Q.kinds=async()=>{ const o={}, one=async(mine,px,type)=>{ const [db,T]=await stale({mine}); await filled(T,px,"p",type); const c=(await last(db)).calls[0]; return [line(T),c.order_type??null,c.fill_price??null,c.fill_recorded_at??null]; };
  o.market=await one([p(PAID({updated_at:AT(0),fill_recorded_at:AT(0)}))],"0.47","market"); for(const px of ["0.475","$0.49","49¢","1"]) o[px]=(await one([p()],px))[2]; o.begun=(await one([p({kickoff:"2026-11-09T12:25:00Z"})],"0.49"))[2];
  { const [,T]=await stale({mine:[p({call_type:"value_shadow"})]}); o.shadow=[T.ev('recordFill("p","limit","0.49")'),rowsOf(T.local().calls)]; } return o; };
// a fill pressed twice while the store is read: the same one, another one, and a wrong one put right
Q.twice=async()=>{ const o={}; for(const [k,a,b] of [["same","0.49","0.49"],["other","0.49","0.39"],["type","0.49","0.49"],["right","0.499x","0.39"]]){ const [db,T,z]=await stale({}); z.armed=true; const x=fill(T,a); await settle(); const mid=line(T), y=fill(T,b,"p",k==="type"?"market":"limit"); await settle(); await wake(T,z); o[k]={type:(await last(db)).calls[0].order_type??null,mid,done:x()&&y(),said:line(T),now:rowsOf((await last(db)).calls),aside:asides(T).length,acts:T.ev("ledgerActN"),box:box(T,"p")}; } return o; };
// while a fill waits another price is typed in its box: it stays there. Once the fill is recorded an untouched box is empty
Q.box=async()=>{ const o={}; for(const [k,v] of [["typed","0.3"],["left",null]]){ const [,T,z]=await stale({}); z.armed=true; const x=fill(T,"0.49"); await settle(); const wait=box(T,"p"); if(v) T.boxes.find(b=>b.className==="fillPx").value=v; await wake(T,z); o[k]=[x(),wait,box(T,"p")]; }
  // ... and while another device's fill is being set aside; the place being typed in, an empty box too, is kept over the redraw
  { const db=fresh(), z=nap(), own=db.doc, T=wtab({...db,clock:db.clock,doc:q=>{ const d=own(q); return q.startsWith(ASIDES)?{...d,set:async x=>{ await z.wait(); return d.set(x); }}:d; }}); seedStore(db,book([p(),call("q",{market_p:0.4})],[],{rev:15}),15); at(db,12); await settle(); boxes(T); seedStore(db,book([p(PAID()),call("q",{market_p:0.4})],[],{rev:40}),40); at(db,30); z.armed=true;
    const x=fill(T,"0.49"); await settle(); const mid=!!z.wake, q=T.boxes.find(b=>b.className==="fillPx"&&b.dataset.id==="q"); q.value="0.39"; await wake(T,z); o.aside=[x(),mid,box(T,"p"),box(T,"q")]; }
  { const [,T,z]=await stale({mine:[p(),call("q",{market_p:0.4})]}); z.armed=true; const x=fill(T,"0.49"); await settle(); const q=T.boxes.find(b=>b.className==="fillPx"&&b.dataset.id==="q"); T.document.activeElement=q; await wake(T,z); const on=T.document.activeElement; o.focus=[x(),on!==q,on.className,on.dataset.id,on.how]; }
  { const [,T,z]=await stale({mine:[p(),call("q",{market_p:0.4})]}); z.armed=true; const x=fill(T,"0.49"); await settle(); const q=T.boxes.find(b=>b.className==="fillPx"&&b.dataset.id==="q"); Object.assign(q,{value:"0.5",selectionStart:2,selectionEnd:3}); T.document.activeElement=q; await wake(T,z); const on=T.document.activeElement; o.caret=[x(),on.value,on.selectionStart,on.selectionEnd]; }
  return o; };
// a price typed in bet p's row and not pressed; the read that another bet's fill waits for then changes what the row of its id shows
Q.follow=async()=>{ const o={}, G={kickoff:G1}, L=c=>p({...G,...c}), q=()=>call("q",{market_p:0.4});
  for(const [k,c] of Object.entries({same:{market_p:0.58},side:{pick:"AWAY"},game:{kickoff:G2,match_id:13},moved:{kickoff:"2026-11-10T17:05:00Z"},id:{id:"K",log_date:"2026-11-08"},gone:null})){ const [db,T]=await stale({mine:[L({}),q()],theirs:[...(c?[L({updated_at:AT(25),...c})]:[L({updated_at:AT(25),status:"void"})]),q()]});
    const at3=(v,x)=>{ T.boxes.find(b=>b.className===v&&b.dataset.id==="p").value=x; }; at3("fillType","limit"); at3("fillPx","0.31"); const d=await filled(T,"0.39","q"); o[k]=[d,box(T,"p"),box(T,"K"),drawn(T).map(r=>[r.dataset.id,r.dataset.pick])]; }
  // two rows of one position, which no read has joined yet: the text stays in the one it was typed in
  { const T=await alone([L({}),L({id:"K",log_date:"2026-11-08"})]), ids=drawn(T).map(r=>r.dataset.id); T.boxes.find(b=>b.className==="fillPx"&&b.dataset.id===ids[1]).value="0.31"; T.ev("renderLedger()"); o.twins=ids.map(i=>box(T,i)[1]); }
  // one game in two rows, its start moved between two days' logs, and both half typed: another device's start makes them one
  for(const k of ["joined","half"]){ const K=c=>L({id:"K",log_date:"2026-11-08",kickoff:"2026-11-09T17:35:00Z",...c}), [,T]=await stale({mine:[L({}),K(),q()],theirs:[L({}),K({kickoff:G1,updated_at:AT(25)}),q()]}), put=(i,k,v)=>{ T.boxes.find(b=>b.className===k&&b.dataset.id===i).value=v; }; put("p","fillType","market"); if(k==="joined") put("K","fillType","limit"); put("K","fillPx","0.31"); const d=await filled(T,"0.39","q"); o[k]=[d,drawn(T).map(r=>[r.dataset.id,...box(T,r.dataset.id)])]; }
  // the fill of a bet that the read brings under another device's id: its boxes are empty once it is recorded
  { const [db,T]=await stale({mine:[L({})],theirs:[L({id:"K",log_date:"2026-11-08"})]}), d=await filled(T,"0.49"); o.other=[d,rowsOf((await last(db)).calls),box(T,"K")]; }
  return o; };
// two bets of one match-up, both filled at one price while the store is read: another device's price is the second one's alone
Q.alike=async()=>{ const A=p({kickoff:G1,log_date:"2026-11-08"}), B=c=>p({id:"B",kickoff:G1,log_date:"2026-11-09",pick:"AWAY",...c}), [db,T,z]=await stale({mine:[A,B()],theirs:[A,B({market_p:0.58,exec_market_p:0.58,updated_at:AT(25)})]}); z.armed=true; const a=fill(T,"0.49"); await settle(); const b=fill(T,"0.49","B"); await settle(); await wake(T,z); return {done:a()&&b(),said:line(T),now:rowsOf((await last(db)).calls)}; };
// a press that is refused, after its read set this page's own fill aside: no save follows that would tell it
Q.unsaved=async()=>{ const o={}; for(const k of ["fill","exec"]){ const [db,T]=await stale({mine:[p(PAID({fill_price:0.46,updated_at:AT(13)}))],theirs:[p({pick:"AWAY",updated_at:AT(25)})]}); const d=k==="fill"?fill(T,"0.49"):PRESS.exec(T); await settle(); await T.drain(); o[k]={done:d(),said:line(T),store:T.note(),aside:asides(T)}; if(k==="fill"){ T.ev('storeNote("store: SAVED · ⚠ STANDS")'); for(let i=0;i<2;i++) await filled(T,"2.5x"); o[k].twice=T.note(); add(T,"n1"); await T.drain(); o[k].saved=T.note(); } }
  { const [,T,z]=await stale({how:"torn"}); z.armed=true; fill(T,"0.49"); await settle(); T.ev('ledgerTell(" · WAITS")'); z.armed=false; z.wake(); await settle(); o.torn=[T.note(),T.ev("ledgerSay")]; }
  { const [,T]=await stale({}), was=T.note(); await filled(T,"2.5x"); o.nothing=[line(T),T.note()===was]; } return o; };
// two acts on one note, the second pressed while the first waits: what each says is there at the end
const PRESS={exec:T=>start(Promise.resolve(click(T,".execBtn",drawn(T).find(x=>x.dataset.id==="p"&&x.button)))),fill:T=>fill(T,"0.49"),dedupe:T=>start(press(T,"dedupeBtn")),audit:T=>start(press(T,"legAuditBtn")),other:T=>fill(T,"0.39","q"),grade:T=>start(pick(T,"resultsFile",RES([12,"z"])))};
Q.pairs=async()=>{ const o={}, q=()=>call("q",{market_p:0.4}); for(const k of ["exec fill","fill exec","exec dedupe","dedupe exec","exec audit","audit exec","fill other","fill dedupe","audit dedupe","grade fill","exec grade"]){ const [db,T,z]=await stale({mine:[p(),q()]}); z.armed=true; const ds=[]; for(const w of k.split(" ")){ ds.push(PRESS[w](T)); await settle(); } const mid=line(T), off=["dedupeBtn","legAuditBtn"].map(b=>!!T.el(b).disabled); await wake(T,z); o[k]={off:[off,["dedupeBtn","legAuditBtn"].map(b=>!!T.el(b).disabled)],mid,done:ds.every(d=>d()),said:line(T),now:(await last(db)).calls.map(c=>[c.exec_mode??null,c.fill_price??null])}; } return o; };
// two legs of one ticket, pressed one after the other while the store is read
Q.legs=async()=>{ const o={}; for(const k of ["exec","fill"]){ const [db,T,z]=await stale({mine:tkt({},{})}); z.armed=true; const hitOn=id=>k==="fill"?fill(T,"0.49",id):start(Promise.resolve(click(T,".execBtn",drawn(T).find(x=>x.dataset.id===id)))); const a=hitOn("L1"); await settle(); const b=hitOn("L2"); await settle(); await wake(T,z); o[k]={done:a()&&b(),said:line(T),now:(await last(db)).calls.map(c=>[c.exec_mode,c.fill_price??null]),aside:asides(T)}; } return o; };
// one of the three meets a read that does not come whole, and other acts wait behind it, whose own reads do
Q.behind=async()=>{ const o={}; for(const k of ["dedupe fill","dedupe exec","audit exec","other exec","other fill dedupe"]){ const [db,T,z]=await stale({mine:[p(),call("q",{market_p:0.4})],how:"torn"}); z.armed=true; const ds=[]; for(const w of k.split(" ")){ ds.push(PRESS[w](T)); await settle(); } await wake(T,z); o[k]={done:ds.every(d=>d()),said:line(T),now:(await last(db)).calls.map(c=>[c.exec_mode??null,c.fill_price??null])}; } return o; };
// what is said at once, by a press that waits for nothing, and a copy of the ledger, both pressed while a fill waits
Q.told=async()=>{ const o={}; { const [,T,z]=await stale({}); z.armed=true; const x=fill(T,"0.49"); await settle(); await pick(T,"resultsFile","{not json"); const mid=line(T); await wake(T,z); o.parse=[x(),mid,line(T)]; }
  { const [,T,z]=await stale({}); T.ctx.navigator={clipboard:{writeText:async t=>{ T.text=t; }}}; z.armed=true; const x=fill(T,"0.49"); await settle(); const y=start(press(T,"copyLedgerBtn")); await settle(); const early=T.text??null; await wake(T,z); o.copy=[x()&&y(),early,JSON.parse(T.text).calls.map(c=>c.fill_price??null),line(T)]; }
  // the store does not answer for longer than a copy may wait: the copy is made without the fill, and says so
  { const [,T,z]=await stale({}); T.ctx.navigator={clipboard:{writeText:async t=>{ T.text=t; }}}; z.armed=true; const x=fill(T,"0.49"); await settle(); const y=start(press(T,"copyLedgerBtn")); await settle(); await T.drain(); o.late=[x()&&y(),T.text?JSON.parse(T.text).calls.map(c=>c.fill_price??null):null,line(T)]; }
  // a refused fill and another act, both under way at the copy's press: what they said stands before the copy's words, and a later act's note is its own
  const clip=T=>{ T.ctx.navigator={clipboard:{writeText:async t=>{ T.text=t; }}}; };
  { const [,T,z]=await stale({how:"torn"}); clip(T); z.armed=true; const x=fill(T,"0.49"); await settle(); const y=start(press(T,"copyLedgerBtn")); await settle(); const w=PRESS.dedupe(T); await settle(); await wake(T,z); o.kept=[x()&&y()&&w(),line(T)]; PRESS.audit(T); await settle(); await T.drain(); o.kept.push(line(T)); }
  // the P&L copied twice while the audit waits: it says what it lacks, once
  { const [,T,z]=await stale({}); clip(T); z.armed=true; const x=PRESS.audit(T); await settle(); for(let i=0;i<2;i++){ press(T,"copyPnlBtn"); await settle(); } const mid=line(T); T.ctx.URL={createObjectURL:()=>"",revokeObjectURL(){}}; T.ctx.Blob=function(){}; T.document.body={appendChild(){}}; const mk=T.document.createElement; T.document.createElement=t=>Object.assign(mk(t),{click(){},remove(){}}); press(T,"exportSummaryBtn"); await settle(); await wake(T,z); o.pnl=[x(),mid,line(T)]; press(T,"copyPnlBtn"); await settle(); o.pnl.push(line(T)); }
  // the clipboard is refused, and the import that empties the box ends before the copy is made: the box then holds the copy
  { const [,T,z]=await stale({}); T.ctx.navigator={clipboard:{writeText:async()=>{ throw new Error("no"); }}}; const b=T.el("ledgerJson"); b.hidden=false; b.select=()=>{}; b.value=JSON.stringify({calls:[call("n9")]}); z.armed=true; const x=start(press(T,"importPastedBtn")); await settle(); const y=start(press(T,"copyLedgerBtn")); await settle(); await wake(T,z); o.box=[x()&&y(),b.hidden,(JSON.parse(b.value||"{}").calls||[]).map(c=>c.id),line(T)]; }
  // a clipboard that never answers: the words of later acts do not pile up for good
  { const [,T]=await stale({}); let late; T.ctx.navigator={clipboard:{writeText:()=>new Promise(r=>{ late=r; })}}; start(press(T,"copyLedgerBtn")); await settle(); await T.drain(); await filled(T,"0.49"); PRESS.dedupe(T); await settle(); await T.drain(); o.mute=line(T); late(); await settle(); o.late2=[line(T).startsWith("Ledger JSON copied ("),T.ev("ledgerTellN")]; }
  // the two buttons give the focus back where nothing else has taken it
  for(const k of ["body","other"]){ const [,T,z]=await stale({}), b=T.el("dedupeBtn"), e={}; b.focus=()=>{ T.document.activeElement=b; }; T.document.body=T.document.body||{}; T.document.activeElement=b; z.armed=true; PRESS.dedupe(T); await settle(); T.document.activeElement=k==="body"?T.document.body:e; await wake(T,z); o[k]=T.document.activeElement===(k==="body"?b:e); } return o; };
// the leg audit on what the read brought: two legs that another device logged since. Game p is a PLAY in this page's files, q a PASS
const SLATE=pq=>JSON.stringify({sport:"NFL",desk_meta:{as_of:AT(10),policy_version:"v1.2"},exported_at:AT(10),predictions:[["p",11],["q",12]].map(([v,n],i)=>{ const s=side(n,v,0.5); if(!pq[i]) Object.assign(s.desk,{call:"PASS",cls:"pass",units:0,pass_kind:"edge"}); return s; })});
const PL=()=>["p","q"].map((v,i)=>call(v,{id:"L"+i,call_type:"parlay_leg",parlay_id:"P-2026-11-09-p+q",game:`${v} away @ ${v} home`,home:v+" home",away:v+" away",kickoff:KICK,log_date:"2026-11-09",match_id:11+i,units:0.25,updated_at:AT(20)}));
const slate=(T,pq)=>run(T,pick(T,"predFile",SLATE(pq)).then(()=>T.ev("ledgerActs")));
// a read that does not come whole: none of the three is run; then the store answers, and it is pressed again
Q.torn=async()=>{ const o={}; for(const k of ["fill","dedupe","audit"]){ const [db,T]=await stale({mine:[p({kickoff:KICK})].concat(PL())}); await slate(T,[1,0]); const l=await last(db); l.calls.push(p({id:"K",kickoff:KICK,log_date:"2026-11-10",updated_at:AT(20)})); seedStore(db,l,60); at(db,61);
    const was=[text(T),docs(db)], real=new Map(db.docs); for(const q of real.keys()) if(q.startsWith("ledger_chunks/")) db.docs.delete(q); const less=docs(db); if(k!=="fill"){ boxes(T); T.boxes.find(b=>b.className==="fillType"&&b.dataset.id==="p").value="limit"; T.boxes.find(b=>b.className==="fillPx"&&b.dataset.id==="p").value="0.31"; } const d=PRESS[k](T); await settle(); await T.drain(); const same=text(T)===was[0]&&docs(db)===less; for(const [q,v] of real) db.docs.set(q,v);
    o[k]={done:d(),said:line(T),same,box:box(T,"p")}; const e=k==="fill"?start(Promise.resolve(click(T,".fillBtn",button("p")))):PRESS[k](T); await settle(); await T.drain(); o[k].then=[e(),line(T)]; } return o; };
// Dedupe on what the read brought: the two logs of one bet are the store's (the merge collapses them), this page's own, or no one's
Q.dedupe=async()=>{ const o={}, K=p({id:"K",kickoff:KICK,log_date:"2026-11-08"}), one=p({kickoff:KICK}); const go=async(db,T)=>{ const d=start(press(T,"dedupeBtn")); await settle(); await T.drain(); return {done:d(),said:line(T),line:T.note(),now:rowsOf((db?await last(db):T.local()).calls),aside:db?asides(T):[]}; };
  { const [db,T]=await stale({mine:[one],theirs:[one,{...K,updated_at:AT(20)}]}); o.store=await go(db,T); }
  { const [db,T]=await stale({mine:[one]}); o.none=await go(db,T); }
  { const [db,T]=await stale({mine:[one],theirs:[one,call("z")]}); o.more=await go(db,T); }
  { const T=await alone([one,K]), was=drawn(T).length; o.nostore={...await go(null,T),drawn:[was,drawn(T).length]}; } return o; };
Q.audit=async()=>{ const o={}, marks=async db=>(await last(db)).calls.filter(c=>c.call_type==="parlay_leg").map(c=>(c.leg_check||{}).status??null);
  { const [db,T]=await stale({mine:[p()]}); await slate(T,[1,0]); const l=await last(db); l.calls.push(...PL()); seedStore(db,l,60); at(db,61); const d=start(press(T,"legAuditBtn")); await settle(); await T.drain(); o.brought={done:d(),said:line(T),marks:await marks(db),drawn:T.el("openList").innerHTML.includes("leg not a play (#183)")}; }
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
    assert b["now"][0] == ["limit", 0.49, 0.58, 0.58, "open"] and "@ 0.580 · edge" in b["said"] and "its row showed" not in b["said"] and b["drawn"]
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
    assert " is another game in the ledger now (match 12, " in o["legame"]["said"] and [r[3] for r in o["legame"]["now"]] == [None, None]      # the leg that was not pressed
    for name in ("later", "numbered"):                                   # its start moved, or another machine numbers it: the same bet
        assert o[name]["now"] == [["p", "HOME", "open", 0.49]] and o[name]["said"] == REC, name


def test_a_fill_is_compared_with_the_row_that_was_pressed(got):
    """Two rows of one match-up are drawn, and the ledger's record of the pressed one is now what the other row shows. Main's press of
    Execute now compared it with that other row, and executed the other side with no word."""
    o = _of(got, "rows")
    for act, none in (("fill", "⚠ Nothing to record: "), ("exec", "⚠ Nothing to execute: ")):
        side, game, price = (o[f"{k} {act}"] for k in ("side", "game", "price"))
        assert side["said"].startswith(none + "p away @ p home is on p away" + AT_PRESS + "p home at the press"), (act, side)
        assert game["said"].startswith(none + "p away @ p home is another game in the ledger now (match 12, 2026-11-09 23:05), where its row showed match 11"), (act, game)
        for x in (side, game):
            assert x["done"] and not any(r[1] for r in x["now"]) and not any(r[2] == "operator_early" for r in x["now"]), (act, x)
        assert "0.580" in price["said"] and "0.500" in price["said"] and "⚠" in price["said"], (act, price)
    assert o["swap fill"] == [["p", "AWAY", None, "close_default"], ["B", "HOME", 0.49, "close_default"]]
    assert o["swap exec"] == [["p", "AWAY", None, "close_default"], ["B", "HOME", None, "operator_early"]]
    assert o["leg"].endswith(" · ⚠ g1 a @ g1 h is @ 0.580" + AT_PRESS + "0.500 at the press")                # not with the other ticket's row


def test_of_two_logs_of_one_bet_the_fill_is_on_the_one_that_is_kept(got):
    """A view without the store joins them at the save, which keeps the earlier log: a fill on the other one would go with it."""
    o = _of(got, "logs")
    assert o == {k: [["K", "HOME", "open", 0.49]] for k in ("pK p", "pK K", "Kp p", "Kp K")}


def test_the_fill_itself_is_as_it_was(got):
    o = _of(got, "kinds")
    assert o["market"] == ["Recorded market fill @ 0.47 for p away @ p home (replaces limit @ 0.47)", "market", 0.47, "2026-11-09T12:30:00.000Z"]
    assert [o[k] for k in ("0.475", "$0.49", "49¢", "1", "begun")] == [0.475, 0.49, 0.49, None, 0.49]
    assert o["shadow"] == ["Shadow positions are never executed — no fill to record.", [["p", "HOME", "open", None]]]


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
    gone = " · ⚠ it takes the place of limit @ %s, which its row did not show at the press: set aside in the store (cockpit/ledger/aside)"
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
    assert o["failed"]["done"] and o["failed"]["said"].startswith("Record fill failed: SET-ASIDE FAILED (") and o["failed"]["said"].endswith(" · Dedupe: no duplicates found (1 calls · 0 fills).")
    # the same price under another order type, and a price of less than a cent, are other fills
    assert o["type"]["aside"] == [["p", 0.49, 0.5]] and "the place of market @ 0.49, which" in o["type"]["said"]
    assert o["sub"]["aside"] == [["p", 0.475, 0.5]] and gone % "0.475" in o["sub"]["said"]
    assert gone % "0.47, limit @ 0.45" in o["legs"]["said"] and gone % "0.47" in o["leg"]["said"]
    # another tab's, in a view without the store: in this browser. And one that came while the first was being set aside
    assert o["tab"]["now"] == [["p", "HOME", "open", 0.49]] and o["tab"]["aside"] == [["p", 0.47, 0.5]] and "at the press: set aside in this browser (" in o["tab"]["said"]
    assert o["during"] == {"now": [["p", "HOME", "open", 0.49]], "aside": [0.45, 0.47], "why": ["another fill, which its row did not show, replaced by Record fill"]}


def test_a_fill_pressed_again_while_it_waits(got):
    """The same fill adds nothing. Another one follows it, as the later of two did; the first is this page's own and no other version."""
    o = _of(got, "twice")
    assert all(o[k]["mid"] == "Record fill: reading the store first … (nothing of it is written yet)" and o[k]["done"] and o[k]["aside"] == 0 and o[k]["box"] == ["", ""] for k in o)
    assert (o["same"]["said"], o["same"]["acts"], o["same"]["now"][0][3]) == (REC, 1, 0.49)
    assert [o[k]["type"] for k in ("same", "other", "type")] == ["limit", "limit", "market"]
    assert o["other"]["now"][0][3] == 0.39 and o["other"]["said"] == REC + " · Recorded limit fill @ 0.39 for p away @ p home (replaces limit @ 0.49)"
    assert o["right"]["now"][0][3] == 0.39 and o["right"]["said"] == 'Fill price must be 0.01–0.99 (or 1–99¢); got "0.499x". · Recorded limit fill @ 0.39 for p away @ p home'


def test_a_price_typed_while_a_fill_waits_stays_in_its_box(got):
    assert _of(got, "box") == {"typed": [True, ["limit", "0.49"], ["limit", "0.3"]], "left": [True, ["limit", "0.49"], ["", ""]],
                               "aside": [True, True, ["", ""], ["", "0.39"]], "focus": [True, True, "fillPx", "q", {"preventScroll": True}], "caret": [True, "0.5", 2, 3]}


def test_a_typed_price_follows_its_bet_over_a_redraw(got):
    """It was typed for the bet that its row showed. The row of that id can show the other side, or the day's other game, after a read."""
    o, typed, empty, none = _of(got, "follow"), ["limit", "0.31"], ["", ""], [None, None]
    assert o == {"same": [True, typed, none, [["p", "HOME"], ["q", "HOME"]]], "moved": [True, typed, none, [["p", "HOME"], ["q", "HOME"]]],
                 "side": [True, empty, none, [["p", "AWAY"], ["q", "HOME"]]], "game": [True, empty, none, [["p", "HOME"], ["q", "HOME"]]],
                 "id": [True, none, typed, [["K", "HOME"], ["q", "HOME"]]], "gone": [True, none, none, [["q", "HOME"]]], "twins": ["", "0.31"],
                 "joined": [True, [["K", "limit", "0.31"], ["q", "", ""]]], "half": [True, [["K", "", "0.31"], ["q", "", ""]]], "other": [True, [["K", "HOME", "open", 0.49]], ["", ""]]}


def test_two_fills_that_read_alike_are_both_told(got):
    o = _of(got, "alike")
    assert o == {"done": True, "now": [["p", "HOME", "open", 0.49], ["B", "AWAY", "open", 0.49]],
                 "said": REC + " · " + REC + " · ⚠ p away @ p home is @ 0.580 in the ledger now, where its row showed 0.500 at the press"}


def test_what_a_refused_press_set_aside_is_told_at_once(got):
    o = _of(got, "unsaved")
    for k, r in ((k, o[k]) for k in ("fill", "exec")):
        assert r["done"] and "is on p away in the ledger now, where its row showed p home at the press." in r["said"] and r["aside"] == [["p", 0.46, 0.5]], k
        was, since = r["store"].split(" · read since, nothing of the ledger written to it")
        assert was.startswith("store: the private store (owner only), rev 15, ") and "1 other version(s) of a record" in since and "set aside in the store" in since, r["store"]
    was, since = o["fill"]["twice"].split(" · read since, nothing of the ledger written to it")       # a save's own warning stands, and nothing piles up
    assert was == "store: SAVED · ⚠ STANDS" and since.count("1 other version(s) of a record") == 1
    assert "saved" in o["fill"]["saved"] and "1 other version(s) of a record" in o["fill"]["saved"] and "read since" not in o["fill"]["saved"]
    assert o["torn"][0].startswith("store: could not be read") and "read since" not in o["torn"][0] and o["torn"][1] == " · WAITS"          # a read that failed is not told as one
    assert o["nothing"] == ['Fill price must be 0.01–0.99 (or 1–99¢); got "2.5x".', True]                      # and with nothing to tell the store's line stays


def test_what_each_act_says_is_there_when_another_waited_behind_it(got):
    o = _of(got, "pairs")
    says = {"exec": "Executed EARLY (recorded as operator_early): p away @ p home @ 0.500", "fill": REC, "dedupe": "Dedupe: no duplicates found (2 calls · 0 fills).",
            "audit": "Load the export files of the day(s) to check first", "other": "Recorded limit fill @ 0.39 for q away @ q home", "grade": "1 finished results read"}
    for pair, r in o.items():
        a, b = (says[w] for w in pair.split())
        assert r["done"] and r["said"].startswith(a) and r["said"].count(a) == r["said"].count(b) == 1, (pair, r["said"])
        assert ": reading the store first … (nothing of it is written yet)" in r["mid"], pair
        assert r["off"] == [["dedupe" in pair, "audit" in pair], [False, False]], pair            # one press of a button at a time
        assert r["now"] == [["operator_early" if "exec" in pair else "close_default", 0.49 if "fill" in pair else None], [None, 0.39 if "other" in pair else None]], pair
    two = _of(got, "legs")
    assert two["exec"]["done"] and two["exec"]["said"].startswith("Executed EARLY") and two["exec"]["said"].endswith(" · ⚠ Nothing to execute: it is executed already, @ 0.500.")
    assert two["fill"]["said"].count("Recorded limit fill @ 0.49") == 2 and two["fill"]["now"] == [["close_default", 0.49]] * 2 and two["fill"]["aside"] == []


def test_an_act_behind_one_that_was_not_run(got):
    """Each act reads the store itself, and none of the three leaves an older price behind: the press and the fill after it are run. What
    was not run is still told when the last of them has ended."""
    o = _of(got, "behind")
    for acts, r in o.items():
        first, *rest = acts.split()
        what = {"dedupe": "Dedupe", "audit": "Audit parlay legs", "other": "Record fill"}[first]
        assert r["done"] and r["said"].startswith(UNREAD % what + " · "), (acts, r["said"])
        assert r["now"] == [["operator_early" if "exec" in rest else "close_default", 0.49 if "fill" in rest else None], [None, None]], acts
    assert o["other fill dedupe"]["said"].endswith(" · " + REC + " · Dedupe: no duplicates found (2 calls · 0 fills).")


def test_what_is_pressed_while_a_fill_waits(got):
    """A file that cannot be read says so at once, and the fill's end does not wipe it. A copy of the ledger holds the fill, and stands
    after what the acts before it said. Any other copy says what it lacks."""
    o = _of(got, "told")
    done, mid, end = o["parse"]
    assert done and mid.startswith("Could not parse f.json: ") and end == mid + " · " + REC
    done, early, held, said = o["copy"]
    assert done and early is None and held == [0.49] and said.startswith(REC + " · Ledger JSON copied (") and "still waiting" not in said
    done, held, said = o["late"]                                                             # the read then ends without an answer: both are told
    assert done and held == [None] and said.startswith("Ledger JSON copied (") and "⚠ What is still waiting for the store (a fill, a load) is NOT in it" in said
    assert " · ⚠ Record fill was NOT run: the store could not be read whole (no answer in 30 seconds)." in said
    done, said, then = o["kept"]
    assert done and re.fullmatch(re.escape(UNREAD % "Record fill" + " · Ledger JSON copied (") + r"\d+ chars\)\. ⚠ What is still waiting for the store .* · Dedupe: no duplicates found \(1 calls · 0 fills\)\.", said), said
    assert then.startswith("Load the export files of the day(s) to check first")
    pnl = "P&L block copied. ⚠ What is still waiting for the store (a fill, a load) is NOT in it: do it again once the ledger's note says it was done."
    done, mid, said, then = o["pnl"]
    assert done and mid == pnl and said.startswith(pnl + " · Ledger summary exported (") and said.count(pnl) == 1 and "(#544). ⚠ What is still waiting" in said
    assert then == "P&L block copied."
    done, hidden, held, said = o["box"]
    assert done and hidden is False and held == ["p", "n9"] and said.startswith("Imported 1 calls: 1 new") and " · Clipboard unavailable — the ledger JSON is in the box below" in said
    assert o["body"] and o["other"] and o["mute"] == "Dedupe: no duplicates found (1 calls · 0 fills)." and o["late2"] == [True, 0]


@pytest.mark.parametrize("act, what, then", [("fill", "Record fill", REC), ("dedupe", "Dedupe", "Dedupe: no duplicates left (3 calls · 0 fills): the store's read removed them just before"),
                                             ("audit", "Audit parlay legs", "Parlay-leg audit (#183): 2 leg(s) checked")])
def test_a_read_that_does_not_come_whole_runs_none_of_the_three(got, act, what, then):
    """869 item 3(c): "Where the read does not come whole, none of the three is run, and it says so (834 item 1(b))"."""
    o = _of(got, "torn")[act]
    assert o["done"] and o["same"] and o["said"] == UNREAD % what
    assert o["box"] == ["limit", "0.49" if act == "fill" else "0.31"]                         # what was typed is still there to press
    assert o["then"][0] and o["then"][1].startswith(then)


def test_dedupe_runs_on_what_the_read_brought(got):
    """869 item 3(b). The store's read collapses by Dedupe's own rule, and sets the other copies aside: Dedupe says so,
    so that "no duplicates found" is not said where the store's read took one. No count: a copy that both sides hold is counted twice."""
    o = _of(got, "dedupe")
    kept = [["K", "HOME", "open", None]]
    assert o["store"]["now"] == kept and o["store"]["aside"] == [["p", None, 0.5]]
    assert o["store"]["said"] == ("Dedupe: no duplicates left (1 calls · 0 fills): the store's read removed them just before, and they are set aside "
                                  "(the store's line names them). Kept: graded over open, then the earliest capture.")
    assert o["none"]["said"] == "Dedupe: no duplicates found (1 calls · 0 fills)." and o["more"]["said"] == "Dedupe: no duplicates found (2 calls · 0 fills)."
    assert o["more"]["now"] == [["p", "HOME", "open", None], ["z", "HOME", "open", None]]      # the bet another device logged is counted and kept
    assert o["nostore"]["now"] == kept and o["nostore"]["said"].startswith("Dedupe: removed 1 — calls 2 → 1 (same key 0 · re-logged on a later day 1)")
    assert o["nostore"]["drawn"] == [2, 1] and "⚠ 1 duplicate(s) collapsed" in o["store"]["line"]


def test_the_leg_audit_runs_on_what_the_read_brought(got):
    """869 item 3(b). The legs are the ledger's after the read; the files are those that were loaded at the press."""
    o = _of(got, "audit")
    assert o["brought"]["done"] and o["brought"]["drawn"] and o["brought"]["marks"] == ["play", "not_play"] and "2 leg(s) checked" in o["brought"]["said"]
    assert o["press"] == {"done": True, "marks": ["play", "not_play"]}
    assert o["none"]["marks"] == [None, None] and o["none"]["said"].startswith("Load the export files of the day(s) to check first")
