"""What the other store, merge and grade tests of the Cockpit do not notice (ARCHITECT 2026-12-31, addenda 834 item 1, 843
item 2, 847 items 2 and 3 and 850 item 1): each test here was written for one small change made to the page on purpose, which
every one of them let pass. Each fails on that change and passes on the page as it is.

They come in four groups: an edit made while a version is being set aside; what the notes say, and do not say, of a record that
could not be kept; the store's own housekeeping (a write cut off, a late switch, a save that does not know the store's time);
and the rule for two versions of one record, run on the two versions alone (`ledgerPick`, `ledgerMerge`, `ledgerCollapse`).

The page's own code runs under node with a made-up store and clock, as in test_cockpit_store_847_rules.py, whose helpers these
scenarios use: one node run for the whole file. Every record is invented."""
import json
import os
import re
import shutil
import subprocess

import pytest

import test_cockpit_store_315 as base
import test_cockpit_store_847_rules as rules
from test_cockpit_merge_834e import SCENARIOS
from test_cockpit_store_834 import SCENARIOS as BASE
from test_cockpit_store_847_first import DOM, SCENARIOS as FIRST

HELP = rules.MORE.split("\n// 847 3(c), 850 1(a): the closing reference")[0]
FILES = FIRST[len(BASE):].split("\nS.behind=")[0]                     # the made-up desk and results files, and the acts that load them
MORE = HELP + r"""
const WHOLE=fs.readFileSync(process.argv[3],"utf8"), said=(T,id)=>T.el(id||"ledgerNote").textContent;
const priced=(p,x)=>({order_type:"limit",fill_price:p,fill_recorded_at:AT(-30),...x}), fills=L=>L.calls.filter(c=>c.fill_price!=null).map(c=>c.fill_price), sets=T=>((setAside(T)||{}).calls||[]).map(c=>c.fill_price??null);
// a tab whose next write of a set-aside document is held until wake()
const holding=(db,x)=>{ const z=nap(), T=makeTab(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async v=>{ if(p.startsWith(ASIDES)) await z.wait(); return d.set(v); }}); }}),x); return [z,T]; };
const leg=x=>pos({id:"L1",game:"g0 a @ g0 h",call_type:"parlay_leg",parlay_id:"P-2026-11-09-g0+g1",match_id:1,...x});
const alone=async f=>{ const T=makeTab(makeDb()); await settle(); T.ctx.__pick=(s,l,kind,stay,t)=>{ Object.assign(T.ctx,{__s:s,__l:l,__k:kind||"calls",__y:stay||null,__t:t||null}); return T.ev("ledgerPick(__s,__l,__k,__y,__t)"); }; return f(T,T.ctx.__pick); };

// an edit made while a version is being set aside: at a save, an import and a load
Q.during=async()=>{ const o={}, end=async(db,T)=>({revs:asideDocs(db).map(d=>[d.store_rev??null,d.local_rev??null]),held:(await held(db)).calls,local:ids(T.local()),fill:fills(T.local()),aside:sets(T)});
  { const db=seedOf(s1()), A=makeTab(db), [z,B]=holding(db); await settle(); later(db); A.edit(L=>Object.assign(L.calls[0],FILL)); await A.drain(); later(db); z.armed=true; B.edit(L=>Object.assign(L.calls[0],FILL,{fill_price:0.49})); await B.fireTimers(); const mid=!!z.wake; add(B,"e1"); z.wake(); await settle(); await B.drain(); o.save={mid,...await end(db,B)}; }
  { const db=seedOf(s1(FILL)), [z,T]=holding(db); await settle(); z.armed=true; const w=bring(T,s1({...FILL,fill_price:0.49,updated_at:AT(5)})); await settle(); const mid=!!z.wake; add(T,"e1"); z.wake(); await w; await T.drain(); o.import={mid,...await end(db,T)}; }
  { const db=seedOf(s1({...FILL,updated_at:AT(0)})), [z,T]=holding(db,{local:{[KEY]:JSON.stringify(book(s1(priced(0.4)),[],{rev:9}))}}); z.armed=true; await settle(); const mid=!!z.wake; add(T,"e1"); z.wake(); await settle(); await T.drain(); o.load={mid,...await end(db,T)}; } return o; };
// ... and another tab's older text that lands in this browser during the load's write
Q.twice=async()=>{ const db=seedOf(s1({...FILL,updated_at:AT(0)})), mine=(p,m)=>JSON.stringify(book(s1(priced(p,{updated_at:AT(m)})),[],{rev:9,updated_at:AT(m)})), [z,T]=holding(db,{local:{[KEY]:mine(0.4,-60)}}); z.armed=true; await settle(); T.store.set(KEY,mine(0.41,-50)); z.wake(); await settle(); return {note:T.note(),aside:sets(T).sort()}; };
// two tabs of one browser with no store in the view and no room for a set-aside: two prices of one call, and two copies of one position
Q.noroom=async()=>{ const T=makeTab(null,{clock:{now:Date.parse(AT(0))},local:{[KEY]:JSON.stringify(book([pos(),twin("K1","2026-11-08")],[],{rev:15}))}}); await settle(); T.edit(L=>Object.assign(L.calls[0],FILL)); const L=T.local(); L.calls=[pos({...FILL,fill_price:0.49,updated_at:AT(3)}),twin("K2","2026-11-09",{updated_at:AT(3)})]; L.updated_at=AT(3); L.rev++; T.store.set(KEY,JSON.stringify(L)); T.ls.fail=k=>k===ASIDE; add(T,"n1"); return {note:T.note(),aside:sets(T),shown:ids(T.local())}; };
// a pair that no test can tell apart, met by three looks at one other tab's text
Q.once=async()=>{ const T=makeTab(null,{clock:{now:Date.parse(AT(0))},local:{[KEY]:JSON.stringify(book([pos({kickoff:"2026-11-20"})],[],{rev:15}))}}); await settle(); T.edit(L=>Object.assign(L.calls[0],{model_note:"x"})); const L=T.local(); L.calls=[pos({kickoff:"2026-11-20",market_p:0.6,updated_at:AT(3)})]; L.updated_at=AT(3); L.rev++; T.store.set(KEY,JSON.stringify(L)); const look=()=>{ T.ev("loadLedger(); loadLedger(); storeNote('store'+ledgerSaid())"); return T.note().split("by its id and pick alone").length-1; }; return [look(),look()]; };
// the export pressed while the page has not opened the store yet
Q.export=async()=>{ const db=seedOf(s1(FILL)), id="d1"; db.docs.set(ASIDES+id,{id,calls:1,fills:0,data:JSON.stringify({calls:[pos(priced(0.4))],fills:[]})}); let open; const T=makeTab(db,{gate:new Promise(r=>open=r)}); await settle(); T.ev(EXPORT); const w=T.ev("ledgerExport()"); await settle(); open(); await settle(); const e=await w, v=JSON.parse(e.txt).set_aside; return {calls:v.calls,not_read:v.not_read??null,keys:Object.keys(v.sets[0]).sort(),live:JSON.parse(e.txt).calls.length}; };
// ... and in a runtime that offers no queries
Q.noquery=async()=>{ const D=Object.assign({},seedOf(s1())); delete D.collection; const T=makeTab(D); await settle(); T.ev(EXPORT); const e=await T.ev("ledgerExport()"); const V=makeTab(null,{clock:{now:Date.parse(AT(0))},local:{[ASIDE]:JSON.stringify({calls:[pos(priced(0.4))],fills:[]})}}); await settle(); V.ev(EXPORT); return [JSON.parse(e.txt).set_aside.not_read,e.note,(await V.ev("ledgerExport()")).note]; };
// one position whose match id is another one now (the ids are a machine's own), with no clock time to tell its game by
Q.left=async()=>alone(async T=>{ const L=(...cs)=>book(cs,[]), day={kickoff:"2026-11-20"}; T.ctx.__S=L(pos({...day,match_id:1})); T.ctx.__a=L(pos({...day,match_id:2})); T.ctx.__b=L(pos({...day,match_id:2,game:"other @ game"})); return T.ev("[ledgerLeft(__S,__a).calls,ledgerLeft(__S,__b).calls]"); });
// a header that counts more documents than a load finds
Q.count=async()=>{ const db=seedOf(s1()), id="d1"; db.docs.set(ASIDES+id,{id,calls:1,fills:0,data:JSON.stringify({calls:[pos(priced(0.4))],fills:[]})}); db.docs.set("cockpit/ledger",{...head(db),aside:{calls:3,fills:0}}); makeTab(db); await settle(); return head(db).aside; };
// a kept save whose own time is later than the one it was replaced at, on another clock
Q.due=async()=>alone(async T=>T.ev(`[["${AT(0)}","${AT(60)}"],["${AT(60)}","${AT(0)}"]].map(([a,b])=>ledgerDueAt({clock:"store",saved_at:a,replaced_at:b})-Date.parse("${AT(0)}"))`));
// an act whose read does not come whole: the store's own line
Q.unread=async()=>{ const db=seedOf(s1()); let bad=false; const T=makeTab(hooked(db,{get:async p=>{ if(bad&&p.startsWith("ledger_chunks/")) return GONE; }})); await settle(); bad=true; await bring(T,s1(FILL)); const o=[T.note(),fills(T.local())]; bad=false; add(T,"n1"); await T.drain(); return [...o,T.note()]; };
// a store that answered three switches too late, then one in time, then late again: each time it lands the page saves again
Q.lateagain=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let slow=true; const wait=[], T=makeTab(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(slow&&p==="cockpit/ledger") await new Promise(r=>wait.push(r)); return d.set(x); }}); }})); await settle();
  const o=[], late=async n=>{ slow=true; add(T,n); for(let k=0;k<7;k++){ await T.drain(); while(wait.length) wait.shift()(); await settle(); } o.push(switches(db)); }; await late("n1"); slow=false; add(T,"n2"); await T.drain(); o.push(switches(db)); await late("n3"); return o; };
// a write that never switched, one day before the next save: gone 14 days after it, by the store's time
Q.journal=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); db.failSet=p=>/^ledger_chunks\/\d+_1_/.test(p); T.edit(L=>L.calls.push(call("n1",{memo:"z".repeat(200000)}))); await T.fireTimers(); db.failSet=null; const lone=setKeys(db).filter(k=>k!=="15|"), there=()=>setKeys(db).includes(lone[0]), o=[lone.length,there()]; db.clock.now+=DAY; add(T,"n2"); await T.drain(); db.clock.now+=12.9*DAY; add(T,"n3"); await T.drain(); o.push(there()); db.clock.now+=0.2*DAY; add(T,"n4"); await T.drain(); o.push(there()); return o; };
// a dismissed warning older than 14 days, at a save that is not told the store's time, and at one that is
Q.oldwarning=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const D=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=Object.assign({},db.doc(p)); delete d.acquire; return d; }}); const R=makeTab(db); await settle(); add(R,"n1"); await R.drain(); const h=head(db); h.warnings=[{id:"w1",kind:"again",at:AT(-20*1440),rev:9,dismissed_at:AT(-19*1440)}]; h.found=[{at:AT(-20*1440),rev:9,writer:"x",calls:1,fills:0,claims:0}]; db.docs.set("cockpit/ledger",h);
  const T=makeTab(D); await settle(); add(T,"n2"); await T.drain(); const a=[head(db).warnings.length,head(db).found.length]; const K=makeTab(db); await settle(); add(K,"n3"); await K.drain(); return [a,[head(db).warnings.length,head(db).found.length]]; };
// a Kalshi fill whose fee stood at a merge; and two rows of one fill in one ledger
Q.fee=async()=>{ const o={}, F=x=>({id:"k1",ticker:"T",qty:1,updated_at:AT(0),...x}), L=(fs,rev)=>Object.assign(book([],[],{rev}),{fills:fs}); { const db=makeDb(); seedStore(db,L([F({open_fee:0.17})],15),15); const T=makeTab(db,{local:{[KEY]:JSON.stringify(L([F({updated_at:AT(5)})],16))}}); await settle(); await T.drain(); o.stood=T.note(); }
  { const db=makeDb(); seedStore(db,L([F({open_fee:0.17}),F({open_fee:0.2})],15),15); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); o.twice=[(await readStore(db)).L.fills.map(f=>f.open_fee),((setAside(T)||{}).fills||[]).map(f=>f.open_fee),T.note(),asideDocs(db).map(d=>d.reason)]; }
  { const db=makeDb(); seedStore(db,L([F({open_fee:0.17})],15),15); const T=makeTab(db); await settle(); const f=F({id:"k2",open_fee:0.3}); const said=await bring(T,[],[f,{...f}]); o.file=[T.local().fills.map(x=>x.id),said]; }
  { const T=makeTab(null,{clock:{now:Date.parse(AT(0))},local:{[KEY]:JSON.stringify(L([F({open_fee:0.17}),F({open_fee:0.2})],15))}}); await settle(); const said=await bring(T,[],[F({id:"k2"})]); o.view=[T.local().fills.map(x=>x.open_fee??null),((setAside(T)||{}).fills||[]).map(f=>f.open_fee),said]; } return o; };
// the rule on two versions, no page around them
Q.rule=async()=>alone(async(T,pick)=>{ const o={}, h=(s,v)=>v===s?"earlier":"later", go=(k,s,l,...x)=>{ const p=pick(s,l,...x); o[k]={result:p.x.result??null,day:p.x.graded_date??null,join:p.x.legacy_join??null,p:p.x.market_p,back:p.x.units_returned??null,cback:p.x.claim_units_returned??null,close:p.x.close_ref?p.x.close_ref:null,fill:p.x.fill_price??null,lost:p.lost.map(v=>h(s,v)),plain:!!p.plain}; };
  // a leg's result is carried to the later copy of the same game, not to another game's under one ticket id
  go("samegame",leg({result:"win",graded_date:"2026-11-20",legacy_join:true,updated_at:AT(0)}),leg({updated_at:AT(1)})); go("othergame",leg({result:"win",updated_at:AT(0)}),leg({match_id:2,kickoff:"2026-11-20T23:00:00Z",updated_at:AT(1)}));
  // a leg void as re-dated on both: the later one's other fields
  go("voids",leg({status:"void",void_redated:"void: re-dated",updated_at:AT(0)}),leg({status:"void",void_redated:"void: re-dated",market_p:0.6,updated_at:AT(1)}));
  // the same press on both: a return corrected by hand is not computed again
  go("hand",pos({...GRADE,...EARLY,units_returned:1.5,updated_at:AT(0)}),pos({...GRADE,...EARLY,units_returned:1.5,model_note:"x",updated_at:AT(1)}));
  // a draw ladder, which has no instrument: graded with no result, a close with no price of the pick
  go("ladder",pos({...EARLY,call_type:"ladder",pick:"DRAW",updated_at:AT(0)}),pos({call_type:"ladder",pick:"DRAW",status:"graded",result:null,units_returned:null,claim_units_returned:null,close_ref:{version:"v",q_close:null,fair:{DRAW:0.3},close_at:null,close_source:null,ref_move_claim:null,ref_move_relog:null,quoted_edge_relog:null},updated_at:AT(1)}));
  // the press brings its own claim, the earlier one, which has no price: no return at a claim's price is left standing
  go("noclaim",pos({...GR,...CL,updated_at:AT(1)}),pos({...EARLY,claim_at:AT(-90),updated_at:AT(0)}));
  // a field that is null on one and not there on the other is the same
  go("nulls",pos({...GRADE,claim_units_returned:null,updated_at:AT(0)}),pos({...GRADE,claim_units_returned:undefined,market_p:0.6,updated_at:AT(1)}));
  // another pick under one id is another bet: an order with no price yet, and a grade with no result, are set aside
  go("order",pos({order_type:"limit",updated_at:AT(0)}),pos({pick:"AWAY",updated_at:AT(1)})); go("noresult",pos({call_type:"ladder",pick:"DRAW",status:"graded",result:null,updated_at:AT(0)}),pos({...GRADE,updated_at:AT(1)}));
  // no stamp on either: the earlier capture, as the page's own collapse decides
  go("nostamp",pos({log_date:"2026-11-09",market_p:0.5,updated_at:undefined}),pos({log_date:"2026-11-08",market_p:0.6,updated_at:undefined}));
  const C={version:"v",q_close:0.55,fair:{HOME:0.55},close_at:"a",close_source:"feed",ref_move_claim:0.07}; for(const [k,x] of Object.entries({version:"w",q_close:0.56,fair:{HOME:0.56},close_at:"b",close_source:"hand",ref_move_claim:0.01})) go("close "+k,pos({...GRADE,close_ref:C,updated_at:AT(0)}),pos({...GRADE,close_ref:{...C,[k]:x},updated_at:AT(1)}));
  return o; });
// a collapse of two copies of a ticket: the copy with the last stamp gives every leg's price; a settled one that takes the
// press of a copy at another price: the copy dropped is told as that, not as another version of a record too
Q.tickets=async()=>alone(async T=>{ const copy=(d,...xs)=>xs.map((x,i)=>leg({id:`T${d}L${i+1}`,game:`g${i} a @ g${i} h`,match_id:i+1,log_date:"2026-11-0"+d,parlay_id:`P-2026-11-0${d}-g0+g1`,...x}));
  const WIN={...GRADE,ticket_result:"win",units_returned:4,updated_at:AT(9)}, row=c=>[c.id,c.exec_mode==="operator_early",c.exec_market_p,c.units_returned??null];
  const run=(a,b)=>{ T.ctx.__L=book([...a,...b],[]); const c=T.ev("ledgerCollapse(__L)"); return {fills:T.ctx.__L.calls.map(c=>c.fill_price),back:T.ctx.__L.calls.map(c=>c.units_returned??null),gone:c.gone.calls.map(c=>c.id),lost:c.lost.calls.map(c=>c.id)}; };
  const merge=(a,b)=>{ T.ctx.__a=book(a,[]); T.ctx.__b=book(b,[]); const m=T.ev("ledgerMerge(__a,__b)"); return {calls:m.L.calls.map(row),lost:m.lost.calls.map(row),claim:m.L.calls.map(c=>c.claim_units_returned??null),status:m.L.calls.map(c=>c.status)}; };
  return {last:run(copy(8,priced(0.47,{updated_at:AT(9)}),priced(0.47,{updated_at:AT(1)})),copy(9,priced(0.41,{updated_at:AT(5)}),priced(0.41,{updated_at:AT(5)}))),
    settled:run(copy(8,...[1,1].map(()=>priced(0.47,WIN))),copy(9,...[1,1].map(()=>priced(0.41,{...EARLY,updated_at:AT(5)})))),
    one:merge(copy(8,WIN,WIN),copy(8,{...EARLY,updated_at:AT(5)},{})), short:merge(copy(8,WIN),copy(8,{...EARLY,updated_at:AT(5)})),
    late:(merge(copy(8,WIN),copy(8,{...EARLY,updated_at:AT(12)})),T.ev("ledgerMerge(__a,__b).L.calls.map(c=>[c.exec_mode==='operator_early',c.updated_at])")),
    waiting:merge(copy(8,WIN),copy(8,{...EARLY,updated_at:AT(5)},{updated_at:AT(5)})),
    voidleg:merge(...[[{status:"void",void_redated:"void: re-dated",updated_at:AT(9)},WIN],[{...EARLY,updated_at:AT(5)},{...EARLY,updated_at:AT(5)}]].map(xs=>copy(8,...xs.map(x=>({...x,parlay_id:"P-2026-11-08-g0+g1+g2"}))))),
    moved:merge(...[[{},{}],[{},{...EARLY,updated_at:AT(10)}]].map(xs=>copy(8,...xs.map(x=>({status:"void",void_redated:"void: re-dated",ticket_result:"push",ticket_legs:0,units_returned:1,updated_at:AT(9),...x}))))),
    mine:merge(copy(8,{result:"win",match_id:undefined,updated_at:AT(12)},{}),copy(8,{status:"void",void_redated:"void: re-dated",match_id:undefined,updated_at:AT(9)},WIN)),
    lost:merge(copy(8,...[{...LOSS},{status:"graded"}].map(x=>({...x,ticket_result:"loss",units_returned:0,updated_at:AT(9)}))),copy(8,{...EARLY,updated_at:AT(5)},{...EARLY,updated_at:AT(5)})),
    three:[2,1].map(n=>{ T.ctx.__L=book([...copy(7,WIN,WIN).slice(0,n),...copy(8,...[1,1].map(()=>({...EARLY,updated_at:AT(5)}))).slice(0,n),...copy(9,...[1,1].map(()=>priced(0.41,{updated_at:AT(1)}))).slice(0,n)],[]); const c=T.ev("ledgerCollapse(__L)"); return {calls:T.ctx.__L.calls.map(row),lost:c.lost.calls.map(row)}; }),
    even:run(copy(8,priced(0.47,{updated_at:AT(5)}),priced(0.47,{updated_at:AT(5)})),copy(9,priced(0.41,{updated_at:AT(5)}),priced(0.41,{updated_at:AT(5)}))),
    later:run(copy(8,priced(0.47,{updated_at:AT(3)}),priced(0.47,{updated_at:AT(4)})),copy(9,priced(0.41,{updated_at:AT(9)}),priced(0.41,{updated_at:AT(1)})))}; });
// a collapse outside a ticket: two copies that no test tells apart, one of another ticket's legs, two closes, and more copies than the note names
Q.kept=async()=>alone(async T=>{ const run=cs=>{ T.ctx.__L=book(cs,[]); T.ctx.__c=T.ev("ledgerCollapse(__L)"); return {untold:T.ctx.__c.untold,text:T.ev("ledgerKeptText(__c)"),close:T.ctx.__L.calls.map(c=>(c.close_ref||{}).q_close??null)}; }, day={kickoff:"2026-11-20"}, pair=(x,a,b)=>[twin("K1","2026-11-08",{...x,updated_at:AT(1),...a}),twin("K2","2026-11-09",{...x,updated_at:AT(2),...b})], C=q=>({close_ref:{version:"v",q_close:q,fair:{HOME:q},close_at:"a",close_source:"feed"}});
  const c=twin("K1","2026-11-08",day), many=Array.from({length:12},(_,i)=>pair({game:`G${i} away @ G${i} home`},{id:`A${i}`},{id:`B${i}`})).flat(); T.ctx.__a=book([pos(day)],[]); T.ctx.__b=book([pos({...day,pick:"AWAY",updated_at:AT(1)})],[]);
  T.ctx.__v=n=>({calls:Array.from({length:n},(_,i)=>({id:"c"+i})),fills:[]});
  return {told:[10,11].map(n=>T.ev(`ledgerAsideText(__v(${n}),"x")`).split("; ").pop()),pick:T.ev("ledgerMerge(__a,__b).calls.untold"),many:run(many).text,row:run([c,{...c}]),oneid:run(pair({},{market_p:0.5},{market_p:0.6,id:"K1"})),untold:run(pair(day,{market_p:0.5},{market_p:0.6})),apart:run(pair({},{market_p:0.5},{market_p:0.6})),leg:run(pair({...day,call_type:"parlay_leg",match_id:undefined},{parlay_id:"P-2026-11-08-g0+g1"},{parlay_id:"P-2026-11-08-g0+g1"})),close:run(pair({...pos(GRADE),id:undefined,game:"P away @ P home"},{id:"K1",log_date:"2026-11-08",...C(0.55)},{id:"K2",log_date:"2026-11-09",...C(0.6)}))}; });
// two settlements of a ticket under one stamp: the store's stands, as between two versions of a call
Q.tie=async()=>alone(async T=>{ const W={...GRADE,ticket_result:"win",units_returned:4,updated_at:AT(1)}, N={...LOSS,ticket_result:"loss",updated_at:AT(1)}, two=x=>book([leg(x),leg({id:"L2",game:"g1 a @ g1 h",match_id:2,...x})],[]); T.ctx.__a=two(W); T.ctx.__b=two(N); return T.ev("[ledgerMerge(__a,__b),ledgerMerge(__b,__a)]").map(m=>m.L.calls.map(c=>c.ticket_result)); });
// a leg whose game moved by more than the hour, captured again on the same day
Q.movedleg=async()=>alone(async T=>{ T.ev(IMPORT); T.ctx.__L=book([leg()],[]); T.ctx.__c=[leg({id:undefined,kickoff:"2026-11-22T18:00:00Z",market_p:0.6})]; const r=T.ev("upsertCalls(__L,__c,{relog:true})"); const kept=[r.kept,r.updated,r.added,T.ctx.__L.calls.map(c=>c.kickoff.slice(0,10))];
  // ... and in a file: open there too, my leg stays as it is; settled there, the file's ticket stands whole
  const file=x=>{ T.ctx.__L=book([leg({updated_at:AT(9)})],[]); T.ctx.__c=[leg({kickoff:"2026-11-22T18:00:00Z",market_p:0.6,updated_at:AT(5),...x})]; T.ev("upsertCalls(__L,__c,{incoming:true})"); return T.ctx.__L.calls.map(c=>[c.kickoff.slice(0,10),c.status,c.ticket_result??null])[0]; };
  return {kept,open:file({}),settled:file({...GRADE,ticket_result:"win",units_returned:4})}; });
// the page's own Import pasted control, where the act itself fails: what it would drop cannot be set aside
Q.paste=async()=>{ const db=seedOf(s1({...FILL,updated_at:AT(0)})), T=makeTab(db,{page:WHOLE}), box=T.el("ledgerJson"), txt=JSON.stringify({calls:s1({...FILL,fill_price:0.49,updated_at:AT(5)}),fills:[null,{ticker:"no id"},{id:"k9",ticker:"T",qty:1}]}), go=async()=>{ box.hidden=false; const w=press(T,"importPastedBtn"); await settle(); await T.drain(); await w; return [box.value===txt,box.hidden,said(T),fills(T.local()),(T.local().fills||[]).map(f=>f.id??null)]; }; await settle(); box.value=txt; db.failSet=p=>p.startsWith(ASIDES); const a=await go(); db.failSet=null; const b=await go(), c=[...b,box.value]; box.value=txt; box.hidden=false; const w=press(T,"importPastedBtn"); box.value="typed since"; await settle(); await T.drain(); await w; return {a,b:c,since:[box.value,box.hidden,said(T).startsWith("Imported 1 calls")]}; };
// an import that read another device's save first: the save after it meets the same save again, with only this page's own act on top
Q.readonce=async()=>{ const db=seedOf(s1()), A=makeTab(db), B=makeTab(db); await settle(); later(db); add(A,"a1"); await A.drain(); later(db); const said=await bring(B,s1({...FILL,updated_at:AT(30)})); await B.drain(); return [said.split(" (")[0],fills((await readStore(db)).L),B.note().split("merged with the store's rev").length-1]; };
// two acts one behind the other, in two notes: the first one's read fails
Q.behind=async()=>{ const db=seedOf(s1()); let bad=false; const T=makeTab(hooked(db,{get:async p=>{ if(bad&&p.startsWith("ledger_chunks/")){ bad=false; return GONE; } }})); await settle(); bad=true; T.ev(`ledgerAct("logNote","The claim",()=>{ $("logNote").textContent="claimed"; }); ledgerAct("ledgerNote","Import",()=>{ $("ledgerNote").textContent="imported"; })`); await settle(); await T.drain(); const V=makeTab(null,{clock:{now:Date.parse(AT(0))}}); await settle(); const at=await V.ev(`(async()=>{ let t; await ledgerAct("ledgerNote","Import",()=>{ t=$("ledgerNote").textContent; }); return t; })()`); return [said(T,"logNote"),said(T),at]; };
// ... and where the store's ledger, read first, is what would drop a version that cannot be set aside
Q.first=async()=>{ const db=seedOf(s1()), A=makeTab(db), B=makeTab(db); await settle(); later(db); B.edit(L=>Object.assign(L.calls[0],FILL,{fill_price:0.4})); later(db); A.edit(L=>Object.assign(L.calls[0],FILL)); await A.drain(); db.failSet=p=>p.startsWith(ASIDES); const said=await bring(B,s1({...FILL,fill_price:0.49,updated_at:AT(-50)})); return [said,B.note(),fills(B.local())]; };
// two tabs of one browser with no store in the view: two copies of one position at two prices, seen and not saved
Q.copies=async()=>{ const T=makeTab(null,{clock:{now:Date.parse(AT(0))},local:{[KEY]:JSON.stringify(book([twin("K1","2026-11-08",{...FILL,updated_at:AT(-60)})],[],{rev:15}))}}); await settle(); T.edit(L=>{ L.calls[0].model_note="x"; }); const L=T.local(); L.calls=[twin("K2","2026-11-09",{...FILL,fill_price:0.49,updated_at:AT(3)})]; L.updated_at=AT(3); L.rev++; T.store.set(KEY,JSON.stringify(L)); return [fills(T.ev("loadLedger()")),sets(T).sort()]; };
// ... and where the browser refuses this page's saves: the other tab did not start from this one's copy, so the two are shown as they are
Q.refused=async()=>{ const T=makeTab(null,{clock:{now:Date.parse(AT(0))},local:{[KEY]:JSON.stringify(book([twin("K1","2026-11-08")],[],{rev:15}))}}); await settle(); T.ls.fail=k=>k===KEY; add(T,"n1"); const L=T.local(); L.calls=[twin("K2","2026-11-09",{updated_at:AT(3)})]; L.updated_at=AT(3); L.rev++; T.store.set(KEY,JSON.stringify(L)); return ids(T.ev("loadLedger()")); };
// what this page did not hold comes in with its save: the tab is drawn again
Q.drawn=async()=>{ const db=seedOf(s1()), A=makeTab(db), B=makeTab(db); await settle(); later(db); A.edit(L=>{ L.calls[0].market_p=0.6; }); await A.drain(); later(db); const n=B.calls.renderLedger; B.edit(()=>{}); await B.drain(); return [B.calls.renderLedger-n,(await readStore(db)).L.calls[0].market_p,/merged with the store's rev/.test(B.note())]; };
// a save no header names, whose later price of the same call comes in: this page's own price is told once, over the two saves
Q.found=async()=>{ const db=seedOf(s1()), a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; A.edit(L=>Object.assign(L.calls[0],FILL)); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>Object.assign(L.calls[0],FILL,{fill_price:0.49})); await B.fireTimers(); db.clock.now+=1000; a.wake(); await settle(); await A.drain(); return {fill:fills((await readStore(db)).L),aside:sets(A),told:A.note().split("other version(s) of a record").length-1,note:A.note()}; };
// what an earlier page left in this browser is sent at the load, with no edit
Q.sent=async()=>{ const db=seedOf(s1()), T=makeTab(db,{local:{[ASIDE]:JSON.stringify({calls:[pos(priced(0.4))],fills:[],reason:"its own reason"})}}); await settle(); return [asideDocs(db).map(d=>d.reason),asideDocs(db).map(d=>JSON.parse(d.data).calls.map(c=>c.fill_price)),T.store.has(ASIDE)]; };
// ... again by a page that cannot ask what the store holds: the same document, once; and one whose id another text has
Q.samedoc=async()=>{ const db=seedOf(s1()), left=()=>({local:{[ASIDE]:JSON.stringify({calls:[pos(priced(0.4))],fills:[]})}}), o=[]; db.failQuery="resource_exhausted"; for(let k=0;k<2;k++){ makeTab(db,left()); await settle(); o.push(asideDocs(db).length); } const id=asideDocs(db)[0].id, other=JSON.stringify({calls:[pos(priced(0.3))],fills:[]}); db.docs.set(ASIDES+id,{...asideDocs(db)[0],data:other}); makeTab(db,left()); await settle(); return [...o,asideDocs(db).map(d=>JSON.parse(d.data).calls[0].fill_price).sort()]; };
// the line of a save that left fewer records, from a page that kept no count of what was taken out
Q.fall=async()=>alone(async T=>{ const f={at:AT(0),rev_before:9,rev:10,before:{calls:2},after:{calls:1}}; T.ctx.__f=f; T.ctx.__k=[{rev:9,saved_at:AT(-60),replaced_at:AT(0)}]; return [T.ev("LEDGER_WARN_TEXT.fall(__f,__k)"),T.ev("LEDGER_WARN_TEXT.fall({...__f,left:{calls:1}},__k)")]; });
// an older copy whose price the store does not take: the load keeps this browser's copy
Q.loadfail=async()=>{ const db=seedOf(s1({...FILL,updated_at:AT(0)})); db.failSet=p=>p.startsWith(ASIDES); const T=makeTab(db,{local:{[KEY]:JSON.stringify(book(s1(priced(0.4)),[],{rev:9}))}}); await settle(); return [T.note(),fills(T.local())]; };
// another page writes that its look had no answer, between this save's read of the header and its switch
Q.onlook=async()=>{ const db=seedOf(s1()), T=makeTab(db); await settle(); let put=true; db.failSet=p=>{ if(put&&p.startsWith("ledger_chunks/")){ put=false; const h=head(db); h.look_unanswered={other:{at:AT(-1),rev:14,why:"no answer"}}; db.docs.set("cockpit/ledger",h); } return false; }; add(T,"n1"); await T.drain(); const a=Object.keys(head(db).look_unanswered||{}), old=(T.ev(`(()=>{ const v=ledgerWarnLocal(); v.looks.old={at:"${AT(-20*1440)}",rev:1,why:"no answer"}; v.looks.now={at:"${AT(-1)}",rev:1,why:"no answer"}; ledgerWarnLocalSet(v); })()`)); add(T,"n2"); await T.drain(); return [a,Object.keys(head(db).look_unanswered).sort(),Object.keys(T.ev("ledgerWarnLocal().looks"))]; };
// a save whose switch gets no answer, and an edit made meanwhile: what the save had to tell is in the next save's note
Q.keeptelling=async()=>{ const db=seedOf(s1()), A=makeTab(db); let mute=false; const B=makeTab(hooked(db,{beforeSwitch:()=>{ if(mute){ mute=false; add(B,"e1"); return new Promise(()=>{}); } }})); await settle(); later(db); A.edit(L=>Object.assign(L.calls[0],FILL)); await A.drain(); later(db); mute=true; B.edit(L=>Object.assign(L.calls[0],FILL,{fill_price:0.49})); await B.drain(); await B.drain(); return [(await held(db)).calls,B.note()]; };
// an import that waited for a save; and then an edit made during a later save, which that save must see to by itself
Q.turn=async()=>{ const db=seedOf(s1()), a=nap(), T=makeTab(hooked(db,{beforeSwitch:a.wait})); await settle(); a.armed=true; add(T,"n1"); await T.fireTimers(); const w=bring(T,[call("i1")]); await settle(); a.wake(); await w; await T.drain(); const one=(await held(db)).calls; a.armed=true; add(T,"n2"); await T.fireTimers(); add(T,"n3"); await T.fireTimers(); a.wake(); await settle(); return [one,(await held(db)).calls]; };
// ... with an edit made during that write: the page's close sends both
Q.closing=async()=>{ const db=seedOf(s1({...FILL,updated_at:AT(0)})), [z,T]=holding(db,{local:{[KEY]:JSON.stringify(book(s1(priced(0.4)),[],{rev:9}))}}); z.armed=true; await settle(); add(T,"e1"); db.failSet=p=>p.startsWith(ASIDES); z.wake(); await settle(); db.failSet=null; const before=(await held(db)).calls; T.ev("ledgerStoreFlushNow()"); await settle(); return [before,(await held(db)).calls]; };
// an act that waits and an edit, both during one save: the act goes first, and one save sends both
Q.both=async()=>{ const db=seedOf(s1()), a=nap(), T=makeTab(hooked(db,{beforeSwitch:a.wait})); await settle(); a.armed=true; add(T,"n1"); await T.fireTimers(); add(T,"n2"); await T.fireTimers(); const w=bring(T,[call("i1")]); await settle(); const n=switches(db); a.wake(); await w; await T.drain(); return [switches(db)-n,(await held(db)).calls]; };
// a set-aside document that the store never answers for
Q.asidemute=async()=>{ const db=seedOf(s1()), A=makeTab(db), [z,B]=holding(db); await settle(); later(db); A.edit(L=>Object.assign(L.calls[0],FILL)); await A.drain(); later(db); z.armed=true; B.edit(L=>Object.assign(L.calls[0],FILL,{fill_price:0.49})); await B.drain(); return [B.note(),fills((await readStore(db)).L),fills(B.local())]; };
// a switch with no answer, and a look back that fails too
Q.nosign=async()=>{ const db=seedOf(s1()); let bad=false; const T=makeTab(hooked(db,{beforeSwitch:()=>{ bad=true; return new Promise(()=>{}); },get:async p=>{ if(bad&&p==="cockpit/ledger") throw down("permission_denied"); }})); await settle(); add(T,"n1"); await T.drain(); return T.note(); };
// ... and one that is refused long after this page gave it up
Q.laterefusal=async()=>{ const db=seedOf(s1()), z=nap(); let bad=true; const T=makeTab(hooked(db,{beforeSwitch:async()=>{ if(bad){ bad=false; await z.wait(); throw down("permission_denied"); } }})); await settle(); z.armed=true; add(T,"n1"); await T.drain(); const before=[!!z.wake,(await held(db)).calls]; z.wake(); await settle(); await T.drain(); return [...before,(await held(db)).calls]; };
// a header that moves at every read: three tries, and the save ends
Q.nostand=async()=>{ const db=seedOf(s1()); let n=0,arm=false; const T=makeTab(hooked(db,{get:async p=>{ if(arm&&n<9&&p.startsWith("ledger_chunks/")){ n++; seedStore(db,book([...s1(),call("a"+n)],[],{rev:20+n}),20+n); return GONE; } }})); await settle(); arm=true; add(T,"n1"); await T.fireTimers(); return [n,T.note()]; };
// this browser's ledger goes up into an empty store: what an earlier page left unsaved is saved with it, and no later load says it is not
Q.migrated=async()=>{ const db=makeDb(), T=makeTab(db,{local:{[KEY]:JSON.stringify(book(s1(),[],{rev:9})),["bd_ledger_v1_store_pending"]:JSON.stringify({gone:"2026-11-09T11:00:00.000Z 1"})}}); await settle(); await T.drain(); return [(await held(db)).calls,T.ev("ledgerPendingOthers().length")]; };
// a header that moves while a save reads its chunks
Q.moves=async()=>{ const db=seedOf(s1()); let arm=false; const T=makeTab(hooked(db,{get:async p=>{ if(arm&&p.startsWith("ledger_chunks/")){ arm=false; seedStore(db,book([...s1(),call("a1")],[],{rev:18}),18); return GONE; } }})); await settle(); arm=true; add(T,"n1"); await T.drain(); return [(await held(db)).calls,T.note()]; };
// a read that outlasts this tab's lease, which another tab then holds: nothing at all is written
Q.lapsed=async()=>{ const db=seedOf(s1()), a=nap(), z=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{get:async p=>{ if(p.startsWith("ledger_chunks/")) await z.wait(); }})); await settle(); z.armed=true; add(B,"b1"); await B.fireTimers(); const mid=!!z.wake; db.clock.now+=11000; a.armed=true; add(A,"a1"); await A.fireTimers(); const n=setKeys(db).length; z.wake(); await settle(); return [mid,!!a.wake,setKeys(db).length-n,B.note()]; };
// a full store that takes the second try, after the sweep, and never answers it
Q.fullmute=async()=>{ const db=seedOf(s1()); let full=0; const T=makeTab(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(full&&p.startsWith("ledger_chunks/")){ if(full++===1) throw down("quota_exceeded"); return new Promise(()=>{}); } return d.set(x); }}); }})); await settle(); add(T,"n1"); await T.drain(); db.clock.now+=15*DAY; full=1; add(T,"n2"); await T.drain(); return [full,T.note()]; };
// no lease, and the look back at the header after the switch fails: the save may stand, so it is not written again at once
Q.unsure=async()=>{ const db=seedOf(s1()); let bad=false, arm=false; const H=hooked(db,{beforeSwitch:()=>{ bad=arm; },get:async p=>{ if(bad&&p==="cockpit/ledger") throw down("permission_denied"); }}), T=makeTab(Object.assign({},H,{clock:db.clock,doc:p=>{ const d=Object.assign({},H.doc(p)); delete d.acquire; return d; }})); await settle(); arm=true; const n=switches(db); add(T,"n1"); await T.fireTimers(); return [switches(db)-n,T.note()]; };
// another tab of this browser writes down a look with no answer, after this save took the header's lists
Q.otherlook=async()=>{ const db=seedOf(s1()); let arm=false; const T=makeTab(hooked(db,{beforeSwitch:()=>{ if(arm){ arm=false; T.ev(`(()=>{ const v=ledgerWarnLocal(); v.looks.late={at:"${AT(0)}",rev:1,why:"no answer"}; ledgerWarnLocalSet(v); })()`); } }})); await settle(); arm=true; add(T,"n1"); await T.drain(); return Object.keys(T.ev("ledgerWarnLocal().looks")); };
// two tabs that hold one Kalshi fill with two fees
Q.fees=async()=>{ const F=x=>({id:"k1",ticker:"T",qty:1,updated_at:AT(-60),...x}), T=makeTab(null,{clock:{now:Date.parse(AT(0))},local:{[KEY]:JSON.stringify(Object.assign(book([],[],{rev:15}),{fills:[F({open_fee:0.17})]}))}}); await settle(); T.edit(L=>{ L.fills[0].note="x"; }); const L=T.local(); L.fills=[F({open_fee:0.2,updated_at:AT(3)})]; L.updated_at=AT(3); L.rev++; T.store.set(KEY,JSON.stringify(L)); T.ev("loadLedger(); storeNote('store'+ledgerSaid())"); return [((setAside(T)||{}).fills||[]).map(f=>f.open_fee),T.note()]; };
// another tab changes one call twice, an edit of this one between: each of this page's versions is set aside
Q.twoversions=async()=>{ const T=makeTab(null,{clock:{now:Date.parse(AT(0))},local:{[KEY]:JSON.stringify(book(s1(priced(0.47)),[],{rev:15}))}}); await settle(); const other=(p,m)=>{ T.edit(L=>{ L.calls[0].model_note="x"+m; }); const L=T.local(); L.calls=s1(priced(p,{updated_at:AT(m)})); L.updated_at=AT(m); L.rev++; T.store.set(KEY,JSON.stringify(L)); return fills(T.ev("loadLedger()")); }; return [other(0.49,3),other(0.51,6),sets(T).sort()]; };
// ... and a price of this page's own call corrected while the look for such saves is under way: the page's own act, no other version
Q.lookedit=async()=>{ const db=seedOf(s1()), a=nap(), z=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait,look:z.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; A.edit(L=>L.calls.push(call("p1",priced(0.47)))); await A.fireTimers(); db.clock.now+=11000; add(B,"b1"); await B.fireTimers(); db.clock.now+=1000; z.armed=true; a.wake(); await settle(); const mid=!!z.wake; A.edit(L=>{ L.calls.find(c=>c.id==="p1").fill_price=0.49; }); z.wake(); await settle(); await A.drain(); return {mid,ids:ids((await readStore(db)).L),fill:fills((await readStore(db)).L),aside:sets(A),note:A.note()}; };
// this browser's own place for what is set aside: a later copy of a Kalshi fill without its fee does not take the place of one with it
Q.place=async()=>alone(async T=>{ const F=x=>({id:"k1",ticker:"T",qty:1,...x}); for(const x of [{open_fee:0.17},{note:"x"}]){ T.ctx.__x=F(x); T.ev("ledgerAsideStore({calls:[],fills:[__x]},{})"); } const v=JSON.parse(T.store.get(ASIDE)).fills.map(f=>[f.open_fee??null,f.note??null]);
  // ... nor does an open copy take the place of a draw ladder's, which is graded with no result
  const D=x=>pos({call_type:"ladder",pick:"DRAW",...x}); T.store.delete(ASIDE); for(const x of [D({status:"graded",result:null,units_returned:null}),D(EARLY)]){ T.ctx.__x=x; T.ev("ledgerAsideStore({calls:[__x],fills:[]},{})"); } return [v,JSON.parse(T.store.get(ASIDE)).calls.map(c=>c.status)]; });
{ __FILES__
// a desk file with a game that had begun at the file's time
Q.claims=async()=>{ const db=fresh(), T=makeTab(db,{page:WHOLE}); at(db,12); await settle(); const d=JSON.parse(DESK(10,0.52)); d.predictions[1].utc_date=AT(5); await run(T,pick(T,"predFile",JSON.stringify(d)).then(()=>T.ev("ledgerActs"))); return T.el("logNote").textContent; };
}
// a call that is no longer untold: the same record on both sides, with no clock time
Q.same=async()=>{ const c={kickoff:"2026-11-20"}, db=seedOf(s1(c)), T=makeTab(db); await settle(); return bring(T,s1(c)); };
(async()=>{ const o={}; for(const k of Object.keys(Q)) try{ o[k]=await Q[k](); }catch(e){ o[k]={error:String(e&&e.stack||e)}; } process.stdout.write(JSON.stringify(o),()=>process.exit(0)); })();
"""


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    d, html = tmp_path_factory.mktemp("cockpit847more"), base._html()
    own = [base._line(html, "const PLACEHOLDER_LABEL=")] + [base._fn(html, n) for n in (
        "movedLeg", "redatedLabel", "reopened", "stampTiming", "upsertCalls", "importLedgerDoc", "importApply")]
    export = [base._line(html, "const LEDGER_ASIDE_WAIT="), base._fn(html, "ledgerExport")]
    (d / "page.js").write_text(base._page_code(), encoding="utf-8")
    (d / "run.js").write_text("const CSV_CONTROL='', ACTS='', IMPORT=%s, EXPORT=%s;\n" % tuple(json.dumps("\n".join(x)) for x in (own, export))
                              + base.HARNESS.split("const S = {};")[0] + SCENARIOS + MORE.replace("__FILES__", FILES), encoding="utf-8")
    (d / "whole.js").write_text(DOM + re.search(r"<script>(.*?)</script>", html, re.S).group(1), encoding="utf-8")
    r = subprocess.run([node, str(d / "run.js"), str(d / "page.js"), str(d / "whole.js")], capture_output=True, text=True, timeout=120,
                       env={**os.environ, "TZ": "UTC", "LC_ALL": "en_US.UTF-8"})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


HERE = "bd_ledger_v1_set_aside"


def _of(got, name):
    assert not (isinstance(got[name], dict) and "error" in got[name]), got[name]
    return got[name]


# ---- an edit made while a version is being set aside ----

@pytest.mark.parametrize("act, fill, gone", [("save", 0.49, 0.47), ("import", 0.49, 0.47), ("load", 0.47, 0.4)])
def test_an_edit_made_while_a_version_is_being_set_aside_is_kept(got, act, fill, gone):
    """316 item 2 and 847 3(a): the version is written to the store before the merge is saved. A call logged during that
    write is in the ledger after it, on the page and in the store."""
    o = _of(got, "during")[act]
    assert o["mid"]                                                       # the write was held, and the call was logged then
    assert o["held"] == o["local"] == ["e1", "s1"] and o["fill"] == [fill] and o["aside"] == [gone]
    # the document names the two ledgers that met, by their revs; an import's file has none
    assert o["revs"] == [{"save": [17, 16], "import": [None, None], "load": [15, 9]}[act]]


def test_a_load_counts_every_version_it_set_aside(got):
    """Two turns of the load, one version each (another tab's text came in during the first one's write)."""
    assert "⚠ 2 record(s) of this browser's older copy (rev 9 ≤ 15)" in _of(got, "twice")["note"]
    assert {0.4, 0.41} <= set(got["twice"]["aside"])
    assert "1 other version(s) of a record" in got["twice"]["note"] and "between this tab and another of this browser" in got["twice"]["note"]


def test_a_load_that_could_not_set_a_version_aside_blames_the_store_for_it(got):
    """316 item 2: the store's ledger is not loaded over it. No room in this browser is not the reason, and is not named."""
    note, fills = _of(got, "loadfail")
    assert "SET-ASIDE FAILED (the store did not take it: unavailable)" in note and "free browser storage" not in note
    assert fills == [0.4]


def test_what_an_earlier_page_set_aside_in_this_browser_goes_to_the_store_at_a_load(got):
    assert _of(got, "sent") == [["its own reason"], [[0.4]], False]


def test_the_headers_count_of_what_was_set_aside_never_goes_down(got):
    """847 3(a): "The page deletes none of them", so a load that finds fewer documents than the header counts changes nothing."""
    assert _of(got, "count") == {"calls": 3, "fills": 0}


def test_a_position_under_another_match_id_has_not_left_the_ledger(got):
    """843 2(a) "the records that left the live ledger": the same game, day and pick is the one it was; another game is not."""
    assert _of(got, "left") == [0, 1]


def test_one_version_set_aside_twice_is_one_document(got):
    """Its id is its text's; another text that has the id by chance is never written over."""
    assert _of(got, "samedoc") == [1, 1, [0.3, 0.4]]


def test_the_save_before_is_said_to_hold_the_records_only_where_they_were_taken_out(got):
    plain, taken = _of(got, "fall")
    assert "The save before it stays in the store" in plain and "The save before it still holds them and stays in the store" in taken


def test_what_a_save_had_to_tell_is_told_by_the_next_one_where_an_edit_waits(got):
    calls, note = _of(got, "keeptelling")
    assert calls == ["e1", "s1"] and "saved" in note and "1 other version(s) of a record" in note


# ---- what the notes say ----

def test_a_version_that_no_place_took_is_not_said_to_be_set_aside(got):
    """A view with no store and a browser with no room: the note says so, and names no place for either version."""
    o = _of(got, "noroom")
    assert o["aside"] == [] and "⚠ 1 other version(s) of a record between this tab and another could NOT be set aside (browser storage full)" in o["note"]
    assert "kept K1 over K2" in o["note"] and "set aside in" not in o["note"] and HERE not in o["note"]


def test_a_pair_no_test_tells_apart_is_told_once_for_one_text(got):
    """847 2(e): "the note counts it": once, however often the page looks at the other tab's text; and two copies that hold
    the same are no such pair."""
    assert _of(got, "once") == [1, 0]
    assert "0 updated · 1 unchanged/kept" in _of(got, "same") and "by its id and pick alone" not in got["same"]


def test_the_stores_line_says_that_an_act_could_not_read_it(got):
    """834 1(b): the line "stays until a save goes through", also where it was an import that asked."""
    note, fills, after = _of(got, "unread")
    assert note.startswith("store: could not be read · ⚠ ") and "nothing was sent to it" in note and "this line stays until a save goes through" in note
    assert fills == [] and "stays until" not in after


def test_a_view_sets_aside_the_kept_copys_own_price_too(got):
    """847 2(d) between two tabs of one browser: the kept copy takes the later price, and both earlier texts are set aside."""
    assert _of(got, "copies") == [[0.49], [0.47, 0.49]]


def test_a_fee_another_tab_took_the_place_of_is_told_too(got):
    fees, note = _of(got, "fees")
    assert fees == [0.17] and "1 other version(s) of a record" in note and "between this tab and another of this browser" in note


def test_each_version_another_tab_took_the_place_of_is_set_aside(got):
    assert _of(got, "twoversions") == [[0.49], [0.51], [0.47, 0.49]]


def test_a_view_drops_no_copy_while_the_browser_refuses_this_pages_saves(got):
    assert _of(got, "refused") == ["K1", "K2", "n1"]


def test_what_a_save_brings_in_is_drawn_and_told(got):
    assert _of(got, "drawn") == [1, 0.6, True]


def test_a_merge_that_an_act_made_is_told_once(got):
    """847 3(b): the act read that save and merged it; the save after it reads the same save and decides nothing new."""
    said, fills, told = _of(got, "readonce")
    assert said == "Imported 1 calls: 0 new · 1 updated · 0 unchanged/kept" and fills == [0.47] and told == 1


def test_a_price_that_gives_way_to_a_found_save_is_told_once(got):
    """835 1(a): the page merges what it finds and saves again: one version set aside, told by the first and not again."""
    o = _of(got, "found")
    assert (o["fill"], o["aside"], o["told"]) == ([0.49], [0.47], 1), o["note"]


def test_a_price_corrected_while_the_page_looks_for_lost_saves_is_its_own_act(got):
    """"The page's own acts on one ledger ... are not under this rule" (834 1(e)): the save that brings a found set in, and the
    one after it, set nothing aside of a price the operator corrected here between the two."""
    o = _of(got, "lookedit")
    assert o["mid"] and o["ids"] == ["b1", "p1", "s1"] and o["fill"] == [0.49]
    assert o["aside"] == [] and "other version(s) of a record" not in o["note"]


def test_a_fee_and_a_grade_with_no_result_set_aside_in_this_browser_stay_there(got):
    assert _of(got, "place") == [[[0.17, None], [None, "x"]], ["graded", "open"]]


def test_the_claims_note_counts_the_games_that_had_begun(got):
    assert "Auto-claimed 1 call(s)" in _of(got, "claims") and " · 1 past kickoff at as_of (not claimed)." in got["claims"]


def test_a_fee_that_stood_is_counted_as_a_grade_is(got):
    o = _of(got, "fee")
    assert "1 differing version(s) decided by the newer updated_at, but 1 where a grade" in o["stood"]


def test_of_two_rows_of_one_fill_the_one_dropped_is_set_aside_and_told(got):
    """315 2(a) "never a silent drop", at a save; two rows of one fill in a file are one fill, and nothing is collapsed."""
    o = _of(got, "fee")
    kept, gone, note, why = o["twice"]
    assert why == ["collapsed by the page's enforceLedger after an id-merge with the store"]
    assert (kept, gone) == ([0.17], [0.2]) and "the other 1 copy(ies) (k1) set aside in the store" in note
    assert o["view"][:2] == [[0.17, None], [0.2]] and "set aside in this browser" in o["view"][2]      # at an import in a view with no store
    assert o["file"][0] == ["k1", "k2"] and "1 Kalshi fills added" in o["file"][1] and "collapsed" not in o["file"][1]


def test_an_export_pressed_while_the_page_opens_carries_what_was_set_aside(got):
    """847 3(a): it waits for the store to open, as long as it waits for the store's answer."""
    o = _of(got, "export")
    assert [o[k] for k in ("calls", "not_read", "live")] == [1, None, 1]
    assert o["keys"] == ["calls", "fills", "id"]                         # each version once: not the document's own text beside it


def test_an_act_that_did_not_run_is_told_in_its_own_note_only(got):
    claim, imp, viewed = _of(got, "behind")
    assert "reading the store" not in (viewed or "")                     # a view with no store reads none, and does not say it does
    assert claim.startswith("⚠ The claim was NOT run: the store could not be read whole") and imp == "imported"


def test_an_act_that_could_not_set_a_version_aside_does_not_say_the_store_could_not_be_read(got):
    """847 3(a) "a set-aside which cannot be written stops ... the import": nothing changes here, and the reason is the real one."""
    said, note, fills = _of(got, "first")
    assert said.startswith("⚠ Import was NOT run: SET-ASIDE FAILED (the store did not take it: unavailable)") and fills == [0.4]
    assert "could not be read" not in note


def test_a_pasted_ledger_stays_in_its_box_until_it_is_in(got):
    """An import that fails leaves the text to press again; one that is in clears it. A row of a file with no id is no fill."""
    o = _of(got, "paste")
    assert o["a"] == [True, False, "Import failed: SET-ASIDE FAILED (the store did not take it: unavailable) — 1 records kept in the ledger", [0.47], []]
    assert o["since"] == ["typed since", False, True]                    # what was typed while it ran is not cleared
    assert o["b"][3:] == [[0.49], ["k9"], ""] and o["b"][1] is True and o["b"][2].startswith("Imported 1 calls: 0 new · 1 updated")


def test_an_export_that_could_not_ask_for_what_was_set_aside_says_why(got):
    why, note, view = _of(got, "noquery")
    assert "is NOT in it (the private store is not available in this view)" in view and "With 1 version(s) set aside" in view      # both, where some lie here
    assert why == "this runtime offers no queries (db.collection)" and "is NOT in it (" + why in note


# ---- the store ----

def test_a_look_with_no_answer_that_another_page_wrote_meanwhile_stays_in_the_header(got):
    """843 2(d): "It is written into the header, so that my morning read sees it", for 14 days, in this browser's list too."""
    first, second, mine = _of(got, "onlook")
    assert first == ["other"] and second == ["now", "other"] and mine == []


def test_an_edit_made_during_a_save_is_saved_after_an_import_has_waited_once(got):
    """No timer is left for that edit: the save it met makes the next one."""
    assert _of(got, "turn") == [["i1", "n1", "s1"], ["i1", "n1", "n2", "n3", "s1"]]


def test_a_kept_save_stays_14_days_from_the_later_of_its_two_times(got):
    """834 1(c): "every replaced set is kept for 14 days by its own save time"."""
    assert _of(got, "due") == [(14 * 24 + 1) * 3600000] * 2


def test_an_act_that_waits_for_a_save_goes_before_the_next_one(got):
    """The save it met, and one more for the edit and the file together."""
    assert _of(got, "both") == [2, ["i1", "n1", "n2", "s1"]]


def test_a_header_that_moved_under_the_read_is_counted_in_the_note(got):
    calls, note = _of(got, "moves")
    assert calls == ["a1", "n1", "s1"] and "the store changed under this write 1 time(s)" in note


def test_a_save_reads_a_moving_header_three_times_and_no_more(got):
    reads, note = _of(got, "nostand")
    assert reads == 3 and note.startswith("store: NOT SAVED") and "could not be read whole" in note


def test_a_switch_with_no_answer_is_told_as_that_where_the_look_back_fails_too(got):
    """843 2(b): this page cannot say that the save stands, nor that it does not, and the line stays."""
    note = _of(got, "nosign")
    assert note.startswith("store: NOT SAVED, as far as this page can tell") and "did not confirm this save" in note


def test_a_switch_refused_long_after_it_was_given_up_is_made_again(got):
    """843 2(b): "once it has settled, the page saves again", however it settled."""
    assert _of(got, "laterefusal") == [True, ["s1"], ["n1", "s1"]]


def test_a_ledger_taken_up_into_an_empty_store_leaves_no_mark_of_an_unsaved_edit(got):
    assert _of(got, "migrated") == [["s1"], 0]


def test_a_save_whose_lease_went_during_its_read_writes_no_chunk(got):
    read_held, other_holds, chunks, note = _of(got, "lapsed")
    assert read_held and other_holds and chunks == 0 and "the store lease lapsed" in note


def test_a_chunk_written_again_after_the_sweep_is_not_waited_for_without_end(got):
    tries, note = _of(got, "fullmute")
    assert tries == 3 and note.startswith("store: NOT SAVED") and "no answer in 30 seconds" in note


def test_a_set_aside_the_store_never_answers_for_ends_the_save(got):
    note, stored, mine = _of(got, "asidemute")
    assert note.startswith("store: SET-ASIDE FAILED (the store did not take it: no answer in 30 seconds)") and (stored, mine) == ([0.47], [0.49])


def test_a_save_that_may_stand_is_not_written_twice_by_a_runtime_with_no_lease(got):
    n, note = _of(got, "unsure")
    assert n == 1 and note.startswith("store: NOT CONFIRMED")


def test_a_look_written_down_by_another_tab_during_a_save_is_kept(got):
    assert _of(got, "otherlook") == ["late"]


def test_an_edit_made_while_a_load_could_not_set_aside_goes_with_the_pages_close(got):
    assert _of(got, "closing") == [["s1"], ["e1", "s1"]]


def test_three_late_switches_in_a_row_are_counted_from_the_last_one_answered_in_time(got):
    """843 2(b): the page saves again by itself after a switch that landed late, three times in a row at most; a save that is
    answered in time begins the count again."""
    assert _of(got, "lateagain") == [4, 5, 9]


def test_a_write_cut_off_goes_14_days_after_it_whatever_was_saved_since(got):
    """834 1(c) with 843 2(c): by the store's time of that write, which this browser's list keeps with it."""
    assert _of(got, "journal") == [1, True, True, False]


def test_a_save_that_does_not_know_the_stores_time_drops_no_line_of_the_header(got):
    """843 2(c): "a save that does not know the store's time deletes nothing": nor a dismissed warning, nor a found save."""
    assert _of(got, "oldwarning") == [[1, 1], [0, 0]]


# ---- the rule ----

def test_a_legs_result_is_not_carried_to_another_game(got):
    """847 2(c)(iii) with 850 1(c): one id, two games more than an hour apart; the result is set aside."""
    o = _of(got, "rule")
    assert [o["samegame"][k] for k in ("result", "day", "join", "lost")] == ["win", "2026-11-20", True, []]      # with its day and its mark
    assert (o["othergame"]["result"], o["othergame"]["lost"]) == (None, ["earlier"])


def test_of_two_voids_of_a_leg_the_later_stands(got):
    assert (got["rule"]["voids"]["p"], got["rule"]["voids"]["lost"]) == (0.6, [])


def test_nothing_is_computed_again_where_no_press_is_taken(got):
    """847 2(b): both copies hold the press, and a return corrected by hand; it stays."""
    assert (got["rule"]["hand"]["back"], got["rule"]["hand"]["lost"]) == (1.5, [])


def test_a_draw_ladder_that_takes_a_press_keeps_no_return_and_no_moves(got):
    """#1201: it has no instrument, so no pick price to return on or to move; 847 2(b) computes nothing for it."""
    o = got["rule"]["ladder"]
    assert o["back"] is None and [o["close"][k] for k in ("q_close", "ref_move_claim", "ref_move_relog", "quoted_edge_relog")] == [None] * 4


def test_no_return_at_a_claims_price_is_left_where_the_claim_has_none(got):
    """847 2(f) with 2(b): the press brings its own claim, and every return is computed from what the call then holds."""
    assert (got["rule"]["noclaim"]["back"], got["rule"]["noclaim"]["cback"]) == (2.2727, None)


@pytest.mark.parametrize("field, other", [("version", True), ("q_close", True), ("fair", True), ("close_at", True), ("close_source", True), ("ref_move_claim", False)])
def test_what_makes_a_closing_reference_another_one(got, field, other):
    """847 3(c): "where two differ": any field of the close itself. A move is its own call's, and no other reference."""
    assert got["rule"]["close " + field]["lost"] == (["earlier"] if other else [])


def test_of_two_settlements_under_one_stamp_the_stores_stands(got):
    assert _of(got, "tie") == [["win", "win"], ["loss", "loss"]]


def test_two_copies_of_a_ticket_are_decided_by_the_tickets_last_stamp(got):
    """847 2(g): "of two fills or executions every leg takes the later ticket's"; the copy dropped is no other version too."""
    o = _of(got, "tickets")
    assert o["last"] == {"fills": [0.47, 0.47], "back": [None, None], "gone": ["T9L1", "T9L2"], "lost": []}
    assert o["even"]["fills"] == [0.47, 0.47]                            # under one stamp: the kept copy's
    assert o["settled"] == {"fills": [0.47, 0.47], "back": [5.1653, 5.1653], "gone": ["T9L1", "T9L2"], "lost": ["T8L1", "T8L2"]}


def test_two_copies_of_a_ticket_go_by_the_last_stamp_of_either(got):
    assert got["tickets"]["later"] == {"fills": [0.41, 0.41], "back": [None, None], "gone": ["T9L1", "T9L2"], "lost": ["T8L1", "T8L2"]}


def test_three_copies_of_a_ticket_keep_what_the_second_one_brought(got):
    """The press came with the second copy and the third has none: the ticket is computed again all the same, and where it is
    short of a leg the kept one stays without the press."""
    back = round(1 / 0.44 / 0.44, 4)
    full, short = _of(got, "tickets")["three"]
    assert full["calls"] == [["T7L1", True, 0.44, back], ["T7L2", True, 0.44, back]] and full["lost"] == [["T7L1", False, 0.5, 4], ["T7L2", False, 0.5, 4]]
    assert short["calls"] == [["T7L1", False, 0.5, 4]]


def test_two_copies_of_one_position_meet_by_the_same_rule(got):
    """847 2(d) and 3(c): the copy the page's collapse keeps takes the later close, and the note counts a pair no test tells
    apart (2(e)); two copies of one ticket's leg are the same bet by their ticket."""
    o = _of(got, "kept")
    assert o["close"]["close"] == [0.6] and [o[k]["untold"] for k in ("untold", "apart", "leg", "row")] == [1, 0, 0, 0]      # row: one record written twice
    assert o["told"] == ["c9 of no stamp)", "and 1 more)"]
    assert o["pick"] == 0                                                # another pick is another bet: told apart
    assert o["many"].startswith(": kept A0 over B0; A1 over B1; ") and o["many"].endswith("; A9 over B9; and 2 more")
    assert o["oneid"]["text"] == ": kept K1 over K1 of 2026-11-09T12:02:00.000Z"                # two copies under one id: the dropped one's stamp
    assert o["untold"]["text"] == ": kept K1 over K2 (1 by its id and pick alone: no clock time on both, no match id on both)" and o["apart"]["text"] == ": kept K1 over K2"


def test_a_ticket_pressed_on_one_leg_is_computed_again_whole(got):
    """847 2(b): "A ticket is computed again whole", "the version with the old figures is set aside": each leg's, the leg that
    took no press too."""
    o = _of(got, "tickets")["one"]
    back = round(1 / 0.44 / 0.5, 4)
    assert o["calls"] == [["T8L1", True, 0.44, back], ["T8L2", False, 0.5, back]]
    assert o["lost"] == [["T8L1", False, 0.5, 4], ["T8L2", False, 0.5, 4]]
    assert o["claim"] == [None, None]                                    # and no return at a claim's price, where no leg holds one


def test_a_ticket_lost_with_a_leg_still_to_play_takes_the_press(got):
    """It settled at once on the losing leg, so it is computed again without the other leg's result."""
    assert got["tickets"]["lost"]["calls"] == [["T8L1", True, 0.44, 0], ["T8L2", True, 0.44, 0]]


def test_a_ticket_this_browser_settled_stands_whole_over_the_stores_open_one(got):
    """Its void leg too, which the later copy of an open ticket would else take back into play (no match id)."""
    assert got["tickets"]["mine"]["status"] == ["void", "graded"]


def test_a_settled_ticket_short_of_a_leg_is_not_computed_again(got):
    """A leg the page's collapse took (#1294) leaves nothing to compute a ticket's return from: the leg that is left keeps the
    return it has, without the press, and the version with the press is set aside."""
    o = _of(got, "tickets")
    for case in ("short", "waiting"):                                    # the other leg is gone, or has no result
        assert o[case]["calls"][0] == ["T8L1", False, 0.5, 4] and [x[1] for x in o[case]["lost"]] == [True], case
    assert o["voidleg"]["calls"] == [["T8L1", False, 0.5, None], ["T8L2", False, 0.5, 4]] and len(o["voidleg"]["lost"]) == 2
    # under the later of the two stamps, as any record a merge decides
    assert o["late"] == [[False, "2026-11-09T12:12:00.000Z"]]


def test_a_leg_whose_game_moved_is_not_captured_again(got):
    """Addendum 114 item 1 ("never substituted into the ticket"), on the same day."""
    assert _of(got, "movedleg")["kept"] == [1, 0, 0, ["2026-11-20"]]


def test_a_file_with_a_leg_at_another_start_changes_mine_only_with_its_settled_ticket(got):
    """The same leg, open in the file: mine stays. In a ticket the file settled: that settlement stands, whole."""
    assert got["movedleg"]["open"] == ["2026-11-20", "open", None] and got["movedleg"]["settled"] == ["2026-11-22", "graded", "win"]


def test_another_bet_under_one_id_is_set_aside_with_its_order_or_its_grade(got):
    assert [got["rule"][k]["lost"] for k in ("order", "noresult")] == [["earlier"], ["earlier"]]


def test_a_null_field_and_an_absent_one_are_no_difference(got):
    assert (got["rule"]["nulls"]["p"], got["rule"]["nulls"]["lost"]) == (0.6, [])


def test_of_two_versions_with_no_stamp_the_earlier_capture_stands(got):
    assert got["rule"]["nostamp"]["p"] == 0.6
