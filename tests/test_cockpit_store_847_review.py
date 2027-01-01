"""What the review of this build found on the Cockpit's ledger page, each fault shown cured (addenda 834 item 1, 843 item 2, 847
items 2 and 3 and 850 item 1, #1399): a press made while a file's claims still wait for the store; what a refused or a failed act
leaves behind; the notes' words; the count of what is set aside; and the versions of a settled bet that gave way.

The page's script runs whole here, under node, with a made-up store and clock: the helpers are those of
test_cockpit_store_847_more and test_cockpit_store_847_first. Every record is invented."""
import json
import os
import re
import shutil
import subprocess

import pytest

import test_cockpit_store_315 as base
from test_cockpit_merge_834e import SCENARIOS
from test_cockpit_store_847_first import DOM
from test_cockpit_store_847_more import FILES, HELP, MORE

MINE = HELP + r"""
const WHOLE=fs.readFileSync(process.argv[3],"utf8"), line=(T,id)=>T.el(id||"ledgerNote").textContent;
__HELD__
{ __FILES__
const wtab=(db,x)=>makeTab(db,{page:WHOLE,...x});
// a whole page whose next read of the store's text can be held (z.armed, z.wake()); "torn": that read then does not come whole
const slow=(db,how)=>{ const z=nap(); return [z,wtab(hooked(db,{get:async q=>{ if(z.armed&&q.startsWith("ledger_chunks/")){ await z.wait(); if(how==="torn") return GONE; } }}))]; };
// the open rows as the page drew them, and whether each has the button; a press reads them all at once
const drawn=T=>[...T.el("openList").innerHTML.matchAll(/<tr class="openRow"([^>]*)>(.*?)<\/tr>/gs)].map(m=>({disabled:false,button:m[2].includes('execBtn" data-id="'),dataset:Object.fromEntries([...m[1].matchAll(/data-([a-z]+)="([^"]*)"/g)].map(a=>[a[1],a[2]]))}));
const exec=(T,id,rows)=>{ const all=rows||drawn(T), qs=T.document.querySelectorAll; T.document.querySelectorAll=s=>s==="#openList tr[data-id]"?all:qs(s); const b=all.find(x=>x.dataset.id===id&&x.button!==false), done=start(Promise.resolve(click(T,".execBtn",b))); T.document.querySelectorAll=qs; return {b,done}; };
const hit=async(T,id,rows)=>{ const x=exec(T,id,rows); await settle(); await T.drain(); return x.done(); };
const button=(id,x)=>({dataset:{id},disabled:false,...x}), click=(T,cls,b)=>T.el("openList").listeners.click[0]({target:{closest:s=>s===cls?b:null}});
const P=L=>L.calls.find(c=>c.match_id===11), last=async db=>(await readStore(db)).L;

// Execute now pressed while the claims of the file loaded just before it wait for the store; then graded
Q.press=async()=>{ const o={}; for(const how of ["whole","torn"]){ const db=fresh(), [z,T]=slow(db,how); at(db,15); await settle(); z.armed=true; const d=start(desk(T,14,0.56)); await settle(); const {b,done:x}=exec(T,"p"); await settle();
    const mid=[b.disabled,P(T.local()).exec_mode]; z.armed=false; z.wake(); await settle(); await T.drain(); const c=P(await last(db)); o[how]={mid,ended:d()&&x(),mode:c.exec_mode,exec:c.exec_market_p,off:b.disabled,said:line(T)};
    if(how==="whole"){ await run(T,pick(T,"resultsFile",RES([11,"p"]))); o.back=P(await last(db)).units_returned; } }
  return o; };
// 866 2(a): a press with nothing behind it reads the store too. T has been open since before the other device (D, or a store written
// by hand) changed the bet; its row shows 0.500
const KICK="2026-11-20T18:00:00Z", mode=c=>c&&[c.exec_mode,c.exec_market_p,c.status], tkt=(...ys)=>ys.map((y,i)=>leg({id:"L"+(i+1),game:`g${i} a @ g${i} h`,home:`g${i} h`,away:`g${i} a`,match_id:i+1,kalshi_exec_cost:0.52,...y}));
Q.reads=async()=>{ const o={}, open=async(d,l)=>{ const db=fresh(); if(l) seedStore(db,l,15); const T=wtab(db); at(db,12); await settle(); at(db,20); if(d){ const D=wtab(db); await settle(); await d(D); await D.drain(); } at(db,30); return [db,T]; };
  const see=async(db,T,id)=>{ const done=await hit(T,id||"p"), cs=(await last(db)).calls, c=cs.find(x=>x.id===(id||"p"))||cs[0]; return {done,now:mode(c),here:mode(T.local().calls.find(x=>x.id===c.id)),said:line(T),ids:cs.map(x=>x.id),side:c.pick,when:c.executed_at,audit:c.tz_audit??null}; };
  // the store as another device left it, over what T's rows show
  const over=async(id,mine,theirs)=>{ const [db,T]=await open(null,book(mine,[],{rev:15})); seedStore(db,book(theirs,[],{rev:40}),40); return {...await see(db,T,id),all:(await last(db)).calls.map(mode)}; };
  { const [db,T]=await open(D=>desk(D,20,0.58)); o.newer=await see(db,T); await run(T,pick(T,"resultsFile",RES([11,"p"]))); o.newer.back=P(await last(db)).units_returned; o.newer.aside=((setAside(T)||{}).calls||[]).length; }
  { const [db,T]=await open(); o.same=await see(db,T); }
  { const [db,T]=await open(D=>pick(D,"resultsFile",RES([11,"p"]))); const was=JSON.stringify(P(await last(db))); o.graded={...await see(db,T),kept:JSON.stringify(P(await last(db)))===was}; }
  { const [db,T]=await open(async D=>{ await desk(D,20,0.58); await hit(D,"p"); }); const was=JSON.stringify(P(await last(db))); o.pressed={...await see(db,T),kept:JSON.stringify(P(await last(db)))===was}; }
  o.void=await over("p",[p()],[p({status:"void",void_redated:"void: re-dated",updated_at:AT(20)})]);
  // the bet logged a day earlier on another device, under that day's id: one position, and the press is on it. So too where
  // another tab of this browser had already written that
  const D9=p({kickoff:KICK,log_date:"2026-11-09"}), K=p({id:"K",kickoff:KICK,log_date:"2026-11-08",market_p:0.6,exec_market_p:0.6,updated_at:AT(20)});
  o.twin=await over("p",[D9],[K]);
  { const [db,T]=await open(null,book([D9],[],{rev:15})); seedStore(db,book([K],[],{rev:40}),40); T.store.set(KEY,JSON.stringify(book([K],[],{rev:40}))); o.tab=await see(db,T); }
  // a file of the same day took the other side, under the same id; and the side pressed is there too, under another
  const away=x=>p({kickoff:KICK,pick:"AWAY",updated_at:AT(20),...x});
  o.side=await over("p",[p({kickoff:KICK})],[away()]); o.both=await over("p",[p({kickoff:KICK})],[away(),{...K,market_p:0.5,exec_market_p:0.5}]);
  const L58={market_p:0.58,exec_market_p:0.58};
  // two games of one day under one id (#865): the other device's file holds the second. And the pressed game itself, its start
  // moved, or under another machine's number
  const G1="2026-11-09T17:05:00Z", G2="2026-11-09T23:05:00Z";
  o.second=await over("p",[p({kickoff:G1})],[p({kickoff:G2,match_id:12,updated_at:AT(20)})]);
  o.begun=await over("p",[p({kickoff:"2026-11-09T12:25:00Z"})],[p({kickoff:G2,match_id:12,updated_at:AT(20)})]);
  o.later=await over("p",[p({kickoff:G1})],[p({kickoff:G2,updated_at:AT(20)})]); o.numbered=await over("p",[p({kickoff:G1})],[p({kickoff:G1,match_id:4012,updated_at:AT(20)})]);
  o.unclear=await over("p",[p({kickoff:"2026-11-20",match_id:null})],[p({kickoff:"2026-11-20",updated_at:AT(20)})]);
  o.legame=await over("L2",tkt({kickoff:G1},{}),tkt({kickoff:G2,match_id:12,updated_at:AT(20)},{}));
  o.graded2=await over("p",[p({kickoff:G2,match_id:12})],[p({kickoff:G1,updated_at:AT(20),...GRADE})]);
  // Kalshi's cost, shown on the row beside the price: another, none any more, one where none was shown, and both figures changed
  for(const [k,a,b,y] of [["cost",0.52,0.6,{}],["costgone",0.52,null,{}],["costnew",null,0.6,{}],["costboth",0.52,0.6,L58]]) o[k]=(await over("p",[p({kalshi_exec_cost:a,exec_cost:a})],[p({kalshi_exec_cost:b,exec_cost:b,...y,updated_at:AT(20)})])).said;
  o.costleg=(await over("L1",tkt({},{kalshi_exec_cost:0.52,exec_cost:0.52}),tkt({},{kalshi_exec_cost:0.6,exec_cost:0.6,updated_at:AT(20)}))).said;
  { const [db,T]=await open(); const done=await hit(T,"x",drawn(T).map(b=>({...b,dataset:{...b.dataset,id:"x",pos:"none"}}))); o.gone={done,said:line(T),now:mode(P(await last(db)))}; }
  // a read that does not come whole: nothing is executed, and the button works again
  { const db=fresh(), box={on:false}, T=wtab(hooked(db,{get:async q=>{ if(box.on&&q.startsWith("ledger_chunks/")) return GONE; }})); at(db,15); await settle(); const was=[text(T),docs(db)], rows=drawn(T); box.on=true; const done=await hit(T,"p",rows); o.torn={done,now:mode(P(await last(db))),here:mode(P(T.local())),said:line(T),off:rows[0].disabled,same:text(T)===was[0]&&docs(db)===was[1]}; box.on=false; await hit(T,"p",rows); o.torn.then=mode(P(await last(db))); }
  // pressed twice while the store is read: one execution, and its words stay
  { const db=fresh(), [z,T]=slow(db); at(db,15); await settle(); z.armed=true; const a=exec(T,"p"); await settle(); const mid=[mode(P(T.local())),line(T)], b=exec(T,"p"); z.armed=false; z.wake(); await settle(); await T.drain(); o.twice={mid,done:a.done()&&b.done(),said:line(T),now:mode(P(await last(db)))}; }
  // Record fill, and Dedupe, while a press waits: each waits behind it (869 item 3), and what each says is there after the press's words
  for(const [k,v] of [["badfill","0.499x"],["fill","0.49"],["dedupe",null],["fillthen","0.49"],["fillclaims","0.49"],["filltwice","0.499x"]]){ const db=fresh(); if(k==="fillthen") seedStore(db,book([p(),call("q",{market_p:0.4})],[],{rev:15}),15); const [z,T]=slow(db); at(db,15); await settle(); z.armed=true; const a=k==="fillclaims"||k==="filltwice"?{done:start(desk(T,14,0.5))}:exec(T,"p"), qs=T.document.querySelectorAll, box={".fillType":"limit",".fillPx":v}; await settle(); T.document.querySelectorAll=s=>box[s]?[{dataset:{id:"p"},value:box[s]}]:qs(s); if(v) click(T,".fillBtn",button("p")); if(k==="filltwice"){ box[".fillPx"]="0.39"; click(T,".fillBtn",button("p")); } if(!v) T.el("dedupeBtn").listeners.click[0](); T.document.querySelectorAll=qs; const mid=line(T); if(k==="fillthen") exec(T,"q"); z.armed=false; z.wake(); await settle(); await T.drain(); const c=P(await last(db)); o[k]={mid,done:a.done(),said:line(T),now:[c.exec_mode,c.fill_price??null]}; }
  // two bets pressed while the store is read, the first re-logged on another device: what its note says of the price stays
  for(const [k,y] of [["queue",{market_p:0.58,exec_market_p:0.58}],["queued",{...GRADE}]]){ const db=fresh(), q=x=>call("q",{market_p:0.4,exec_mode:"close_default",executed_at:AT(-60),exec_market_p:0.4,...x}); seedStore(db,book([p(),q()],[],{rev:15}),15); const [z,T]=slow(db); at(db,15); await settle(); seedStore(db,book([p({updated_at:AT(20),...y}),q()],[],{rev:40}),40); at(db,30); z.armed=true; const a=exec(T,"p"), b=exec(T,"q"); await settle(); z.armed=false; z.wake(); await settle(); await T.drain(); o[k]={done:a.done()&&b.done(),said:line(T),now:(await last(db)).calls.map(mode)}; }
  // a kick-off that passes while the store is read: the bet, and the other leg of a ticket
  for(const [k,cs,id] of [["late",[p({kickoff:"2026-11-09T12:31:00Z"})],"p"],["lateleg",tkt({kickoff:"2026-11-09T12:31:00Z"},{kickoff:KICK}),"L2"]]){ const db=fresh(); seedStore(db,book(cs,[],{rev:15}),15); const [z,T]=slow(db); at(db,15); await settle(); at(db,30); z.armed=true; const x=exec(T,id); await settle(); at(db,32); z.armed=false; z.wake(); await settle(); await T.drain(); o[k]={done:x.done(),now:(await last(db)).calls.map(c=>[c.exec_mode,c.executed_at,c.tz_audit??null]),said:line(T)}; const y=(await see(db,T,id==="p"?"p":"L2").catch(()=>null)); o[k].again=y&&y.said; }
  { const [db,T]=await open(null,book([p({kickoff:"2026-11-09T12:31:00Z"})],[],{rev:15})); const rows=drawn(T); at(db,32); await hit(T,"p",rows); o.after={now:mode(P(await last(db))),said:line(T)}; }
  // a view without the store: on this browser's copy, as before
  { const T=wtab(null,{clock:{now:Date.parse(AT(12))},local:mine(15)}); await settle(); T.ev("renderLedger()"); const d=await hit(T,"p"); o.nostore=[d,mode(P(T.local())),line(T).slice(0,14)]; }
  // a ticket: each leg at the price the ledger holds, and each row that showed another is named, whichever leg is pressed and
  // whatever ids the legs are kept under; none is executed where a leg is on another side now, or the pressed one has its result
  const L61={market_p:0.61,exec_market_p:0.61,updated_at:AT(20)};
  o.ticket=await over("L1",tkt({},{}),tkt({},L61)); o.moved=await over("L2",tkt({},{}),tkt({},L61)); o.played=await over("L2",tkt({},{}),tkt({},{result:"win",graded_date:"2026-11-09",updated_at:AT(20)}));
  o.legside=await over("L1",tkt({},{}),tkt({},{pick:"AWAY",updated_at:AT(20)}));
  // a leg that has started has no button when the rows are drawn again: its row still shows a price
  { const db=fresh(), KO={kickoff:"2026-11-09T12:20:00Z"}; seedStore(db,book(tkt(KO,{kickoff:KICK}),[],{rev:15}),15); at(db,12); const T=wtab(db); await settle(); seedStore(db,book(tkt({...KO,...L61,updated_at:AT(18)},{kickoff:KICK}),[],{rev:40}),18); at(db,25); T.ev("renderLedger()"); const rows=drawn(T).map(x=>[x.dataset.id,x.button,x.dataset.px]); at(db,30); o.begunleg={rows,...await see(db,T,"L2"),all:(await last(db)).calls.map(mode)}; }
  const day=(d,...ys)=>tkt(...ys).map((c,i)=>({...c,id:`T${d}L${i+1}`,kickoff:KICK,log_date:"2026-11-0"+d,parlay_id:`P-2026-11-0${d}-g0+g1`}));
  o.other=await over("T9L1",day(9,{},{}),day(8,{},L61));
  // that other leg's start moved by half an hour between the two logs; or another match of the day is there
  for(const [k,y] of [["othermoved",{kickoff:"2026-11-20T18:30:00Z"}],["othergame",{kickoff:"2026-11-20T23:30:00Z",match_id:77}]]){ const D=day(8,{},L61); Object.assign(D[1],y); o[k]=await over("T9L1",day(9,{},{}),D); }
  // the price a row shows is on its button; a bet with no price says nothing of one
  { const [db,T]=await open(null,book([p(),call("n",{market_p:null,exec_mode:"close_default",exec_market_p:null}),call("o",{market_p:0.4,pick:"AWAY"})],[],{rev:15})); o.row=drawn(T).map(b=>[b.dataset.id,b.dataset.px,b.dataset.pick]); await hit(T,"n"); o.unpriced=line(T); await hit(T,"o"); o.noexec=[mode((await last(db)).calls.find(c=>c.id==="o")),line(T)]; }
  return o; };
// the same file chosen again after a refusal is a change again: the control is emptied; after a load that was written it is as it was
Q.again=async()=>{ const o={}; for(const [id,txt] of [["predFile",DESK(10,0.52)],["resultsFile",RES([11,"p"])]]){ const db=fresh(), box={on:true}, T=wtab(hooked(db,{get:async q=>{ if(box.on&&q===H) throw down("permission_denied"); }}),{local:{[KEY]:JSON.stringify(book([p()],[],{rev:15}))}}); at(db,12); await settle();
    const t={value:"C:\\f.json",files:[{name:"f.json",text:async()=>txt}]}, go=async()=>{ t.value="C:\\f.json"; const d=start(T.el(id).listeners.change[0]({target:t})); await settle(); await T.drain(); return [t.value==="",d()]; }; const a=await go(); box.on=false; o[id]=[a,await go()]; } return o; };
// a price being typed, and the order type chosen, when a waiting act draws the tab again: the act itself, and the merge before it
// where another device saved a bet meanwhile ("newer"); "same": that merge alone redraws, since the file grades nothing
Q.typing=async()=>{ const o={}; for(const how of ["alone","newer","same"]) o[how]=await (async()=>{ const db=fresh(), [z,T]=slow(db); at(db,12); await settle(); if(how!=="alone"){ const l=await last(db); l.calls.push(call("n1")); seedStore(db,l,40); } let boxes=[], drawn=0; const open=T.el("openList"), make=()=>["fillType","fillPx"].map(k=>({className:k,dataset:{id:"p"},value:"",focus(){ T.document.activeElement=this; }})); boxes=make();
  Object.defineProperty(open,"innerHTML",{get:()=>"",set(){ drawn++; boxes=make(); }}); T.document.querySelectorAll=s=>s.includes("fillType")||s.includes("fillPx")?boxes.filter(b=>s.includes(b.className)):[];
  z.armed=true; const d=start(pick(T,"resultsFile",how==="same"?RES([99,"x"]):RES([12,"q"]))); await settle(); boxes[0].value="limit"; boxes[1].value="0.4"; T.document.activeElement=boxes[1]; const was=boxes[1]; z.armed=false; z.wake(); await settle(); await T.drain();
  return {done:d(),drawn:drawn>0,moved:boxes[1]!==was,now:boxes.map(b=>b.value),on:T.document.activeElement===boxes[1],has:T.local().calls.some(c=>c.id==="n1")}; })(); return o; };
// an act that throws after its read: no unsaved edit is left, and the next page says and writes nothing
Q.mark=async()=>{ const db=fresh(), T=wtab(db); at(db,12); await settle(); await run(T,pick(T,"kalshiCsvFile","a,b\n1,2")); const mark=T.store.get("bd_ledger_v1_store_pending")??null, n=switches(db); const N=wtab(db,{local:Object.fromEntries(T.store)}); await settle(); await N.drain(); return {said:line(T).slice(0,60),mark,note:N.note()}; };
// ... and one that throws while an edit waits to be saved keeps that edit's mark
Q.marked=async()=>{ const db=fresh(), T=wtab(db); at(db,12); await settle(); add(T,"e1"); await run(T,pick(T,"kalshiCsvFile","a,b\n1,2")); return (await last(db)).calls.map(c=>c.id).sort(); };
// Re-log pressed on a slate with its parlays file; a slate with none is loaded before the act writes
Q.shadow=async()=>{ const db=fresh(), [z,T]=slow(db); at(db,15); await settle(); await run(T,desk(T,10,0.52)); T.ev('fileParlays={desk_meta:{as_of:"slate one"},b_track_shadow:{exposure_capped:3,deduped:1,suppressed:[]}}'); z.armed=true; const d=start(ACT.log(T)); await settle(); const e=start(desk(T,14,0.55)); await settle(); const gone=T.ev("fileParlays")===null;
  z.armed=false; z.wake(); await settle(); await T.drain(); return {done:d()&&e(),gone,shadow:Object.entries((await last(db)).meta.b_shadow||{}).map(([k,v])=>[k,v.capped])}; };
// a set-aside document whose write is answered after another save has counted the documents
Q.count=async()=>{ const db=seedOf(s1({...FILL,updated_at:AT(0)})), [z,T]=holding(db,{page:WHOLE}); await settle(); z.armed=true; T.ctx.__inc={calls:s1({...FILL,fill_price:0.49,updated_at:AT(5)})}; const d=start(T.ev("importLedgerDoc(__inc)")); await settle(); add(T,"e1"); await T.fireTimers(); const mid=[!!z.wake,(head(db)||{}).aside??null];
  z.wake(); await settle(); await T.drain(); add(T,"e2"); await T.drain(); return {done:d(),mid,docs:asideDocs(db).length,head:head(db).aside??null}; };
// an import that set a version aside, with a results file waiting behind it on the same note
Q.wiped=async()=>{ const db=fresh(), [z,T]=slow(db); at(db,12); await settle(); T.ev('recordFill("p","limit","0.49")'); await T.drain(); z.armed=true; const a=start(ACT.import(T)); await settle(); const b=start(pick(T,"resultsFile",RES([12,"q"]))); await settle(); z.armed=false; z.wake(); await settle(); await T.drain();
  const both=line(T); await run(T,pick(T,"resultsFile",RES([12,"q"]))); return {done:a()&&b(),both,after:line(T)}; };
// Export and Copy: a word at the press; a ledger pasted into Copy's box meanwhile stays there
Q.words=async()=>{ const db=fresh(), T=wtab(db); at(db,12); await settle(); const box=Object.assign(T.el("ledgerJson"),{select(){}}), w=press(T,"copyLedgerBtn"), first=line(T); box.value="pasted meanwhile"; await settle(); await T.drain(); await w; const o={copy:[first,box.value,line(T)]};
  box.value=""; const v=press(T,"copyLedgerBtn"); await settle(); await T.drain(); await v; o.alone=[JSON.parse(box.value).calls.length,line(T).slice(0,60)]; const x=press(T,"exportLedgerBtn"); o.export=line(T); Promise.resolve(x).catch(()=>{}); return o; };
// a version another tab set aside in this browser goes into the store with the next page's save, and is told and counted once
Q.sent=async()=>{ const db=fresh(), v=p({order_type:"limit",fill_price:0.31,updated_at:AT(-30)}), T=wtab(db,{local:{[ASIDE]:JSON.stringify({set_aside_at:AT(0),reason:"another tab",calls:[v],fills:[]})}}); at(db,12); await settle(); const note=T.note(); add(T,"e1"); await T.drain();
  T.store.set(ASIDE,JSON.stringify({set_aside_at:AT(1),reason:"another tab",calls:[v],fills:[]})); const e=await T.ev("ledgerExport()"); return {note,aside:head(db).aside,docs:asideDocs(db).length,export:e.note,has:!!JSON.parse(e.txt).set_aside.in_this_browser}; };
// a count that could not be made, then one that could: the header's mark goes at once
Q.unread=async()=>{ const db=seedOf(s1({...FILL,updated_at:AT(0)})), T=wtab(db); await settle(); at(db,12); T.ctx.__inc={calls:s1({...FILL,fill_price:0.49,updated_at:AT(5)})}; const real=db.collection; let bad=true; db.collection=q=>{ if(bad&&q==="cockpit/ledger/aside"){ const f={where:()=>f,orderBy:()=>f,limit:()=>f,get:async()=>{ throw down("resource_exhausted"); }}; return f; } return real(q); };
  await run(T,T.ev("importLedgerDoc(__inc)")); const was=head(db).aside; bad=false; const N=wtab(db); await settle(); await N.drain(); const n=db.log.length; const M=wtab(db); await settle(); await M.drain(); return {was,now:head(db).aside,again:db.log.slice(n).filter(x=>x[0]==="update").length}; };
// a look with no answer, in the header; a page of an earlier build saves a bare header; the next save of this one
Q.look=async()=>{ const db=seedOf(s1()), see=()=>Object.keys(head(db).look_unanswered||{}).length; db.failQuery="resource_exhausted"; const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); db.failQuery=null; db.clock.now+=60000; add(T,"n2"); await T.drain(); const a=see();
  db.clock.now+=60000; const l=await last(db); l.calls.push(call("old1")); seedStore(db,l,40); { const h=head(db); for(const k of ["build","kept","warnings","found","gone","look_unanswered","aside","newest"]) delete h[k]; db.docs.set(H,h); }
  const N=makeTab(db); await settle(); add(N,"n3"); await N.drain(); const b=see(); db.clock.now+=15*86400000; add(N,"n4"); await N.drain(); return [a,b,see()]; };
// a settled bet from before the operator's press, met by the version that holds the press: a loss, a push, and each settled ticket
const LOST={...GRADE,result:"loss",units_returned:0,claim_units_returned:0}, PUSHED={...GRADE,result:"push",units_returned:1,claim_units_returned:1}, VOID={status:"void",void_redated:"void: re-dated",ticket_result:"push",units_returned:1,claim_units_returned:1};
const legs=(...xs)=>xs.map((x,i)=>leg({id:"L"+(i+1),game:`g${i} a @ g${i} h`,match_id:i+1,...CL,...x})), EXEC={exec_mode:"close_default"};
Q.old=async()=>{ const o={}; for(const [k,a,b] of [["loss",s1({...LOST,...closing(0.55)}),s1(EARLY)],["push",s1({...PUSHED,...closing(0.55)}),s1(EARLY)],["win",s1(GR),s1(EARLY)],["ticket",legs({...LOST,ticket_result:"loss"},{...LOST,ticket_result:"loss",result:"win"}),legs(EARLY,EARLY)],["moved",legs(VOID,VOID),legs(EARLY,EARLY)]]) o[k]=await meet(a,b); return o; };
// one ticket on two devices: one settled it with no press; the other had pressed the leg still open once leg 1 was void there
Q.oneleg=()=>{ const q={units:0.25}, open={ticket_result:undefined,units_returned:undefined,claim_units_returned:undefined}, won={...GRADE,...q,ticket_result:"win",units_returned:1,claim_units_returned:1}; return meet(legs(won,won),legs({...VOID,...q,...open},{...q,...EARLY,exec_market_p:0.4})); };
// one ticket on two devices: this one settled it with its own press on both legs; the other pressed (and filled) what was left once
// leg 1 was void there, later. `ids`: under one ticket id, and under two (claimed two days before: the copies meet in the collapse)
Q.whole=async()=>{ const o={}, by=(px,h)=>({...EARLY,exec_market_p:px,executed_at:AT(h)}), F=makeTab(makeDb()).ev("ticketReturns"), WIN={status:"graded",result:"win",graded_date:"2026-11-10"};
  for(const [k,x] of [["one",{}],["two",{id2:"P-2026-11-07-g0+g1",log_date:"2026-11-07",claim_at:AT(-2900)}]]) for(const [who,m] of [["later",30],["older",-30]]){ const mine=legs({...WIN,...by(0.57,-90),updated_at:AT(0)},{...WIN,...by(0.59,-90),updated_at:AT(0)}), {id2,...y}=x; for(const c of mine) Object.assign(c,F(mine));
    const its=legs({...y,...VOID,ticket_result:undefined,units_returned:undefined,claim_units_returned:undefined,updated_at:AT(m)},{...y,...by(0.58,-20),order_type:"limit",fill_price:0.35,fill_recorded_at:AT(-10),updated_at:AT(m)}).map((c,i)=>id2?{...c,parlay_id:id2,id:"T"+i}:c);
    const db=seedOf(mine), T=wtab(db); await settle(); at(db,12); T.ctx.__inc={calls:its}; await run(T,T.ev("importLedgerDoc(__inc)")); const L=await last(db), f=c=>[c.exec_mode==="operator_early",c.exec_market_p,c.units_returned]; T.ctx.__l=JSON.parse(JSON.stringify(L.calls));
    o[k+" "+who]={paid:F(mine).units_returned,now:L.calls.map(f),ids:new Set(L.calls.map(c=>c.parlay_id)).size,again:T.ev("ticketReturns(__l).units_returned"),aside:((setAside(T)||{}).calls||[]).map(c=>[c.exec_market_p,c.void_redated?"void":c.status])}; } return o; };
// a Kalshi fill corrected by hand in the export: one version whole, the other set aside
Q.fee=async()=>{ const o={}, F=x=>({id:"k1",ticker:"T",qty:10,updated_at:AT(0),open_fee:1.7,close_fee:0,fees:1.7,pnl_pre:5,pnl_net:3.3,...x}); for(const [k,x] of [["all",{open_fee:0.17,fees:0.17,pnl_net:4.83}],["net",{pnl_net:4.83}],["older",{open_fee:0.17,fees:0.17,pnl_net:4.83,updated_at:AT(-9)}],["same",{}]]){
    const db=makeDb(); seedStore(db,Object.assign(book([],[],{rev:15}),{fills:[F()]}),15); const T=makeTab(db); await settle(); const t=await bring(T,[],[F(x)]); await T.drain(); const f=y=>[y.open_fee,y.fees,y.pnl_net]; o[k]={now:(await last(db)).fills.map(f),aside:((setAside(T)||{}).fills||[]).map(f),told:/took a fee or a corrected figure/.test(t)}; } return o; };
// three copies of one ticket short of a leg, met in one import: the kept leg's figures are the first one's
Q.three=async()=>{ const L1=(d,x)=>leg({id:`T${d}L1`,log_date:"2026-11-0"+d,parlay_id:`P-2026-11-0${d}-g0+g1`,...x}), E=q=>({...EARLY,exec_market_p:q}), row=c=>[c.exec_mode,c.exec_market_p,c.units_returned??null];
  const db=seedOf([L1(7,{...GRADE,ticket_result:"win",units_returned:4,updated_at:AT(1)})]), T=makeTab(db); await settle(); db.clock.now+=600000; await bring(T,[L1(8,{...E(0.44),updated_at:AT(5)}),L1(9,{...E(0.41),updated_at:AT(7)})]); await T.drain(); return {now:(await last(db)).calls.map(row),aside:setAside(T).calls.map(row)}; };
// a merge brings a ticket its last result: what the Ledger tab says of it, before and after the next results file
Q.lastleg=async()=>{ const o={}, WIN={result:"win",graded_date:"2026-11-20"}; for(const [k,two] of [["in",[WIN,WIN]],["one",[WIN,{}]],["void",[{status:"void",void_redated:"void: re-dated"},WIN]],["voidone",[{status:"void",void_redated:"void: re-dated"},{}]]]){ const T=wtab(null,{clock:{now:Date.parse(AT(0))},local:{[KEY]:JSON.stringify(book(legs(...two),[],{rev:15}))}}); await settle(); T.ev("renderLedger()"); o[k]=T.el("openList").innerHTML.replace(/<table.*<\/table>/s,"").replace(/<[^>]+>/g," ").replace(/\s+/g," "); } return o; };
}
process.on("unhandledRejection",()=>{});
(async()=>{ const o={}; for(const k of Object.keys(Q)) try{ o[k]=await Q[k](); }catch(e){ o[k]={error:String(e&&e.stack||e)}; } process.stdout.write(JSON.stringify(o),()=>process.exit(0)); })();
"""


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    d, html = tmp_path_factory.mktemp("cockpit847review"), base._html()
    own = [base._line(html, "const PLACEHOLDER_LABEL=")] + [base._fn(html, n) for n in (
        "movedLeg", "redatedLabel", "reopened", "stampTiming", "upsertCalls", "importLedgerDoc", "importApply")]
    holding = re.search(r"^const holding=.*$", MORE, re.M).group(0)
    legs = re.search(r"^const leg=.*$", MORE, re.M).group(0)
    (d / "page.js").write_text(base._page_code(), encoding="utf-8")
    (d / "run.js").write_text("const CSV_CONTROL='', ACTS='', IMPORT=%s;\n" % json.dumps("\n".join(own)) + base.HARNESS.split("const S = {};")[0]
                              + SCENARIOS + MINE.replace("__HELD__", holding + "\n" + legs).replace("__FILES__", FILES), encoding="utf-8")
    (d / "whole.js").write_text(DOM + re.search(r"<script>(.*?)</script>", html, re.S).group(1), encoding="utf-8")
    r = subprocess.run([node, str(d / "run.js"), str(d / "page.js"), str(d / "whole.js")], capture_output=True, text=True, timeout=120,
                       env={**os.environ, "TZ": "UTC", "LC_ALL": "en_US.UTF-8"})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _of(got, name):
    assert not (isinstance(got[name], dict) and "error" in got[name]), got[name]
    return got[name]


def test_a_press_waits_for_the_claims_of_the_file_loaded_before_it(got):
    """850 1(b): a load's "writes to the ledger wait for the store's read". Execute now, pressed meanwhile, locks the price of
    that file; pressed too early it locked the older price for good, and the bet was graded at it."""
    o = _of(got, "press")
    assert o["whole"]["mid"] == [True, "close_default"] and o["whole"]["ended"]              # it waited, its button off
    assert (o["whole"]["mode"], o["whole"]["exec"], o["back"]) == ("operator_early", 0.56, 1.7857)
    assert "@ 0.560" in o["whole"]["said"]
    # the claims were refused: nothing is executed at the older price, it says so, and the button works again
    assert (o["torn"]["mode"], o["torn"]["exec"], o["torn"]["off"]) == ("close_default", 0.5, False)
    assert o["torn"]["said"] == ("Execute now failed: the act before it was not run, so the price here may be an older one. "
                                 "Nothing was executed; press it again")


def test_every_press_locks_the_price_the_store_holds(got):
    """866 item 2(a): "every press goes through it. It reads the store, then locks the price the ledger holds then, the last
    file's on any device; where that is not the price the row showed at the press, the note says both." The run of the read:
    the store holds the bet at 0.50, another device re-logs it at 0.58, and a page open since before presses."""
    o = _of(got, "reads")
    new = o["newer"]
    assert new["now"] == new["here"] == ["operator_early", 0.58, "open"] and new["back"] == 1.7241 and new["done"]        # 2 at the older price
    assert "@ 0.580 (⚠ its row showed 0.500 at the press) · edge" in new["said"] and new["aside"] == 0
    assert o["same"]["now"] == ["operator_early", 0.5, "open"] and "@ 0.500 · edge" in o["same"]["said"]                  # nothing behind it, nothing newer
    for one in (o["twin"], o["tab"]):
        assert one["ids"] == ["K"] and one["now"] == ["operator_early", 0.6, "open"] and "@ 0.600 (⚠ its row showed 0.500" in one["said"]
    assert o["row"] == [["p", "0.500", "HOME"], ["n", "—", "HOME"], ["o", "", "AWAY"]] and "its row showed" not in o["unpriced"] + o["noexec"][1]    # "": the row shows no price of its execution
    assert o["noexec"][0] == ["operator_early", 0.4, "open"]
    assert o["nostore"] == [True, ["operator_early", 0.5, "open"], "Executed EARLY"]


def test_a_press_names_a_kalshi_cost_that_its_row_did_not_show(got):
    """867 item 1(h): "the note names a changed Kalshi cost as it names a changed reference price, since the press locks the cost
    with the price"."""
    o = _of(got, "reads")
    for name, says in (("cost", "0.500 k 0.600 (⚠ its row showed k 0.520 at the press)"), ("costgone", "0.500 k — (⚠ its row showed k 0.520 at the press)"),
                       ("costnew", "0.500 k 0.600 (⚠ its row showed k — at the press)"), ("costboth", "0.580 k 0.600 (⚠ its row showed 0.500 k 0.520 at the press)")):
        assert f"p away @ p home @ {says} · edge" in o[name], (name, o[name])
    assert "+ ticket (2 legs) @ 0.500 · g1 a @ g1 h @ 0.500 k 0.600 (⚠ its row showed k 0.520 at the press) · edge" in o["costleg"]


def test_a_ticket_is_pressed_whole_at_the_prices_the_store_holds(got):
    o = _of(got, "reads")
    both = [["operator_early", 0.5, "open"], ["operator_early", 0.61, "open"]]
    for name in ("ticket", "other"):                                     # `other`: the same ticket, logged a day earlier on another device
        assert o[name]["all"] == both and "+ ticket (2 legs) @ 0.500 · g1 a @ g1 h @ 0.610 (⚠ its row showed 0.500 at the press) · edge" in o[name]["said"], name
    assert "+ ticket (2 legs) @ 0.500 · g1 a @ g1 h @ 0.610 (⚠ its row showed 0.500 at the press) · edge" in o["othermoved"]["said"] and both[1] in o["othermoved"]["all"]
    assert "⚠ Nothing to execute: g1 a @ g1 h is another game in the ledger now (match 77, 2026-11-20 23:30), where its row showed match 2, 2026-11-20 18:00" in o["othergame"]["said"]
    assert all(c[0] == "close_default" for c in o["othergame"]["all"])
    assert o["moved"]["all"] == both and "+ ticket (2 legs) @ 0.610 (⚠ its row showed 0.500 at the press) · edge" in o["moved"]["said"]


def test_a_press_executes_no_side_that_its_row_did_not_show(got):
    """A re-log of the same day can take the other side under the same id: the bet pressed is a side, and not an id."""
    o = _of(got, "reads")
    assert o["side"]["now"] == ["close_default", 0.5, "open"] and o["side"]["side"] == "AWAY"
    assert o["side"]["said"] == "⚠ Nothing to execute: p away @ p home is on p away in the ledger now, where its row showed p home at the press. Nothing was executed."
    assert o["both"]["ids"] == ["p", "K"] and o["both"]["all"] == [["close_default", 0.5, "open"], ["operator_early", 0.5, "open"]]
    assert o["legside"]["all"] == [["close_default", 0.5, "open"]] * 2 and "g1 a @ g1 h is on g1 a in the ledger now, where its row showed g1 h" in o["legside"]["said"]


def test_a_press_executes_no_game_that_its_row_did_not_show(got):
    """The id names the day and the teams, not the match (#865). Two games of one day are two bets (850 item 1(c)); one whose
    start moved, or that another machine numbers, is the bet pressed."""
    o = _of(got, "reads")
    said = "⚠ Nothing to execute: p away @ p home is another game in the ledger now (match 12, 2026-11-09 23:05), where its row showed match 11, 2026-11-09 %s at the press. Nothing was executed."
    for name, start in (("second", "17:05"), ("begun", "12:25")):
        assert o[name]["all"] == [["close_default", 0.5, "open"]] and o[name]["said"] == said % start, name
    assert o["graded2"]["said"] == said.replace("match 12, 2026-11-09 23:05", "match 11, 2026-11-09 17:05").replace("match 11, 2026-11-09 %s", "match 12, 2026-11-09 23:05")     # and not "graded already"
    assert o["legame"]["all"] == [["close_default", 0.5, "open"]] * 2 and "g0 a @ g0 h is another game in the ledger now (match 12, 2026-11-09 23:05)" in o["legame"]["said"]
    for name in ("later", "numbered", "unclear"):                        # `unclear`: no match id on the row, and no time of day on either
        assert o[name]["all"] == [["operator_early", 0.5, "open"]] and o[name]["said"].startswith("Executed EARLY"), name


def test_a_leg_with_no_button_is_named_at_its_new_price(got):
    o = _of(got, "reads")["begunleg"]
    assert o["rows"] == [["L1", False, "0.500"], ["L2", True, "0.500"]]
    assert o["all"] == [["operator_early", 0.61, "open"], ["operator_early", 0.5, "open"]]
    assert "+ ticket (2 legs) @ 0.500 · g0 a @ g0 h @ 0.610 (⚠ its row showed 0.500 at the press) · edge" in o["said"]


def test_what_a_fill_or_a_dedupe_says_while_a_press_waits_is_not_lost(got):
    """A refused fill left no word, and no fill, once the press's own note took its place."""
    o, badly = _of(got, "reads"), 'Fill price must be 0.01–0.99 (or 1–99¢); got "0.499x".'
    for name, words, fill in (("badfill", badly, None), ("fill", "Recorded limit fill @ 0.49 for p away @ p home", 0.49),
                              ("dedupe", "Dedupe: no duplicates found (1 calls · 0 fills).", None)):
        assert o[name]["mid"] == "Execute now: reading the store first … (nothing of it is written yet)" and o[name]["done"] and o[name]["now"] == ["operator_early", fill], name
        assert o[name]["said"].startswith("Executed EARLY") and o[name]["said"].count(words) == 1, (name, o[name]["said"])
    then, claims, twice = o["fillthen"]["said"], o["fillclaims"]["said"], o["filltwice"]
    assert twice["now"][1] == 0.39 and twice["said"] == badly + " · Recorded limit fill @ 0.39 for p away @ p home"                   # typed again: each word in its order
    assert then.startswith("Executed EARLY") and "q away @ q home" in then and then.count("Recorded limit fill @ 0.49") == 1       # two presses waited
    assert claims.startswith("Recorded limit fill @ 0.49") and claims.count("Recorded limit fill") == 1                             # the claims' words are on another line


def test_a_press_is_of_its_own_time(got):
    """The kick-off passed while the store was read: the press came before it, and its record says when."""
    o = _of(got, "reads")
    pressed = ["operator_early", "2026-11-09T12:30:00.000Z", None]
    assert o["late"]["now"] == [pressed] and o["lateleg"]["now"] == [pressed] * 2 and o["late"]["done"] and o["late"]["said"].startswith("Executed EARLY")
    assert o["after"] == {"now": ["close_default", 0.5, "open"], "said": "⚠ Past kickoff — not executable."}


def test_a_press_on_a_bet_another_device_settled_or_pressed_executes_nothing(got):
    """866 item 2(a): "On a call another device has graded it says there is nothing to execute"."""
    o = _of(got, "reads")
    assert o["graded"]["said"] == "⚠ Nothing to execute: the bet is graded already." and o["graded"]["kept"]
    assert o["graded"]["now"] == o["graded"]["here"] == ["close_default", 0.5, "graded"]
    assert o["pressed"]["said"] == "⚠ Nothing to execute: it is executed already, @ 0.580." and o["pressed"]["kept"]
    assert o["played"]["said"] == "⚠ Nothing to execute: the bet is graded already." and o["played"]["all"] == [["close_default", 0.5, "open"]] * 2
    assert o["void"]["said"] == "⚠ Nothing to execute: the bet is void already." and o["void"]["now"][0] == "close_default"
    assert o["gone"]["said"] == "⚠ Nothing to execute: the bet is no longer in the ledger." and o["gone"]["now"][0] == "close_default"


def test_a_press_whose_read_does_not_come_whole_executes_nothing(got):
    """866 item 2(a): "Where the read does not come whole it is not run and says so (834 item 1(b))"."""
    o = _of(got, "reads")["torn"]
    assert o["done"] and o["same"] and o["now"] == o["here"] == ["close_default", 0.5, "open"] and o["off"] is False
    assert o["said"].startswith("⚠ Execute now was NOT run: the store could not be read whole (") and "Nothing of it was written. Press it again when the store answers." in o["said"]
    assert o["then"] == ["operator_early", 0.5, "open"]


def test_presses_while_the_store_is_read(got):
    """A second press of one bet adds nothing; a press on another bet leaves standing what the first one's note must say."""
    o = _of(got, "reads")
    assert o["twice"]["mid"] == [["close_default", 0.5, "open"], "Execute now: reading the store first … (nothing of it is written yet)"]
    assert o["twice"]["done"] and o["twice"]["now"] == ["operator_early", 0.5, "open"] and o["twice"]["said"].startswith("Executed EARLY")
    q = "Executed EARLY (recorded as operator_early): q away @ q home @ 0.400"
    assert o["queue"]["done"] and [c[:2] for c in o["queue"]["now"]] == [["operator_early", 0.58], ["operator_early", 0.4]]
    assert "p away @ p home @ 0.580 (⚠ its row showed 0.500 at the press)" in o["queue"]["said"] and q in o["queue"]["said"]
    assert o["queued"]["said"].startswith("⚠ Nothing to execute: the bet is graded already. · ") and q in o["queued"]["said"]


@pytest.mark.parametrize("control", ["predFile", "resultsFile"])
def test_the_same_files_can_be_chosen_again_after_a_refusal(got, control):
    """The note says "Load the files again": a browser tells the page of no choice that equals the last one."""
    assert _of(got, "again")[control] == [[True, True], [False, True]]


def test_a_price_being_typed_outlives_the_redraw_of_a_waiting_act(got):
    kept = {"done": True, "drawn": True, "moved": True, "now": ["limit", "0.4"], "on": True}
    assert _of(got, "typing") == {"alone": {**kept, "has": False}, "newer": {**kept, "has": True}, "same": {**kept, "has": True}}


def test_an_act_that_failed_leaves_no_unsaved_edit_behind(got):
    o = _of(got, "mark")
    assert o["said"].startswith("Kalshi CSV import failed") and o["mark"] is None and "unsaved edit" not in o["note"]
    assert _of(got, "marked") == ["e1", "p"]                                                  # an edit that waits is still saved


def test_a_re_log_records_the_parlays_file_of_its_own_press(got):
    assert _of(got, "shadow") == {"done": True, "gone": True, "shadow": [["slate one", 3]]}


def test_a_set_aside_answered_late_is_counted_by_the_next_save(got):
    """847 3(a): "the header carries their count for my morning read"."""
    assert _of(got, "count") == {"done": True, "mid": [True, None], "docs": 1, "head": {"calls": 1, "fills": 0}}


def test_an_acts_warning_stays_over_the_act_that_waited_behind_it(got):
    """834 1(e): "set aside and counted in the note, never dropped"."""
    o = _of(got, "wiped")
    assert o["done"] and o["both"].startswith("Imported 2 calls") and "set aside in the store" in o["both"]
    assert "finished results read" in o["both"] and "Imported" not in o["after"]              # gone at the next press, as before


def test_export_and_copy_say_that_they_read_and_leave_a_pasted_ledger_alone(got):
    o = _of(got, "words")
    assert o["copy"][0] == "Copy ledger: reading what was set aside …" and o["export"] == "Export: reading what was set aside …"
    assert o["copy"][1] == "pasted meanwhile" and "it is left as it is" in o["copy"][2]
    assert o["alone"] == [1, "Clipboard unavailable — the ledger JSON is in the box below,"]


def test_what_a_tab_set_aside_is_told_when_it_goes_into_the_store_and_counted_once(got):
    o = _of(got, "sent")
    assert o["note"].endswith(" · 1 version(s) an earlier view of this browser had set aside went into the store (cockpit/ledger/aside)")
    assert o["aside"] == {"calls": 1, "fills": 0} and o["docs"] == 1
    # the same version, set aside in this browser once more: in both places of the export, and one in the count
    assert o["has"] and o["export"] == " With 1 version(s) set aside by earlier merges, in a section no import reads back."


def test_a_good_count_takes_the_headers_mark_away_at_once(got):
    """The store's update merges what lies in a field ("Nested objects merge recursively"): the mark has to be put out."""
    o = _of(got, "unread")
    assert o["was"]["unread"] is True and o["now"] == {"calls": 1, "fills": 0, "unread": False} and o["again"] == 0


def test_a_look_with_no_answer_stays_its_fourteen_days_through_an_earlier_page(got):
    """843 2(d). A page of an earlier build writes a header without it; the next save reads it back from the lists' copy."""
    assert _of(got, "look") == [1, 1, 0]


@pytest.mark.parametrize("way", ["save", "file", "older", "tabs"])
@pytest.mark.parametrize("bet", ["loss", "push", "win", "ticket", "moved"])
def test_a_settled_bet_that_takes_the_press_sets_its_old_version_aside(got, bet, way):
    """847 2(b): "the version with the old figures is set aside and counted", also where the return is the same."""
    o = _of(got, "old")[bet][way]
    n = 2 if bet in ("ticket", "moved") else 1
    assert [c["early"] for c in o["s"]] == [True] * n and [c["early"] for c in o["aside"]] == [False] * n
    assert [c["exec"] for c in o["aside"]] == [0.5] * n and f"{n} other version(s) of a record" in o["said"]


@pytest.mark.parametrize("way", ["save", "file", "older", "tabs"])
def test_a_settled_ticket_takes_a_press_on_the_one_leg_it_was_recorded_on(got, way):
    """866 item 2(c): a ticket whose one leg was void on the device that pressed, settled whole by another device: "the settled
    ticket stands (850 item 1(d)) and takes the press on the leg it was recorded on, that leg at the press's price and the
    other at its own. On the invented ticket it returns 1.25 where no press gives 1.00". "Nothing is written on a leg that
    nobody recorded.\""""
    o = _of(got, "oneleg")[way]
    assert [(c["status"], c["result"], c["early"], c["exec"], c["back"]) for c in o["s"]] == [("graded", "win", False, 0.5, 1.25), ("graded", "win", True, 0.4, 1.25)]
    assert sorted((c["id"], c["status"], c["early"], c["back"]) for c in o["aside"]) == [("L1", "graded", False, 1), ("L1", "void", False, None), ("L2", "graded", False, 1)]


@pytest.mark.parametrize("ids", ["one", "two"])
@pytest.mark.parametrize("stamp", ["later", "older"])
def test_a_settled_ticket_keeps_one_devices_press_on_every_leg(got, ids, stamp):
    """847 2(g): "A TICKET IS ONE BET". The other device pressed what was left of it once a leg was void there: that press is no
    whole ticket's, so the settled one keeps its own, its return with it, and the other is set aside."""
    o = _of(got, "whole")[f"{ids} {stamp}"]
    assert o["now"] == [[True, 0.57, 2.9735], [True, 0.59, 2.9735]] and o["paid"] == o["again"] == 2.9735 and o["ids"] == 1
    assert sorted(o["aside"]) == [[0.5, "void"], [0.58, "open"]]


def test_a_fill_corrected_by_hand_comes_in_whole(got):
    """834 1(e): one version stays and "the other is set aside and counted in the note"; never the file's fee beside the page's net."""
    o = _of(got, "fee")
    page, file, net = [1.7, 1.7, 3.3], [0.17, 0.17, 4.83], [1.7, 1.7, 4.83]
    assert o["all"] == {"now": [file], "aside": [page], "told": True} and o["net"] == {"now": [net], "aside": [page], "told": True}
    assert o["older"] == {"now": [page], "aside": [file], "told": False} and o["same"] == {"now": [page], "aside": [], "told": False}


def test_of_three_copies_the_kept_ones_figures_are_its_own(got):
    """A ticket short of a leg takes no press (847 2(b)); and only versions that were held are set aside, never one half made."""
    o = _of(got, "three")
    assert o["now"] == [["close_default", 0.5, 4]] and o["aside"] == [["operator_early", 0.44, None], ["operator_early", 0.41, None]]


def test_a_ticket_with_every_result_is_not_said_to_await_a_leg(got):
    o = _of(got, "lastleg")
    assert "2 parlay leg(s) graded, every leg of the ticket in: it settles at the next results intake" in o["in"] and "awaiting" not in o["in"]
    assert "its other 1 leg(s) in, the ticket settles at the next results intake" in o["void"] and "awaiting" not in o["void"]
    assert "1 parlay leg(s) graded, ticket awaiting its other legs." in o["one"] and "every leg of the ticket in" not in o["one"]
    assert "ticket awaiting its other 1 leg(s)" in o["voidone"]
