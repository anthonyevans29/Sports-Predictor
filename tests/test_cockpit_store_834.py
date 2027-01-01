"""THE COCKPIT'S STORE, ADDENDUM 834 ITEM 1 (ARCHITECT 2026-12-30 13:21 ET, #1399), PR A: (a) to (d). Verbatim, the
parts tested here: (a) "every save reads the store and merges before it writes, whatever header the page last saw"; (b)
"A save whose read of the store does not come whole writes NOTHING to the store. The browser keeps its copy; the note says
the store could not be read whole and that nothing was sent to it, and it stays until a save goes through. No path writes
this browser's copy over a store the page could not read whole. A store with no header that still holds chunk sets is such
a store and not an empty one"; (c) "every replaced set is kept for 14 days by its own save time, and the sweep removes none
younger ... The Ledger tab says how many earlier saves are kept and the oldest one's date"; (d) "every save's note gives the
counts before and after: calls, fills and claim keys. A fall in any of them is a warning that stays on the Ledger tab until
the operator dismisses it. A later save's note does not replace it. The header carries it too, the rev and the counts before
and after"; (g) "Tests on invented records under node: each path of your sections A to E that a PR shuts is shown losing a
record before it and none after it".

Each path of #1399 runs twice: on the store code as it stood at de076bdd (tests/fixtures/cockpit_store_before_834.js) and
on the page's. The harness, its in-memory store and its tabs are those of test_cockpit_store_315. Every record is invented.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import test_cockpit_store_315 as base

BEFORE = Path(__file__).resolve().parent / "fixtures" / "cockpit_store_before_834.js"

SCENARIOS = r"""
const KEY="bd_ledger_v1", DAY=24*3600*1000, S={};
const book=(cs,fs,x)=>Object.assign({meta:{policy_version:"v1.2",auto_claims:["k1","k2"]},calls:cs.map(c=>typeof c==="string"?call(c):c),
  fills:(fs||[]).map(f=>({id:f,ticker:"T"+f,qty:1}))},x||{});
const seeded=(db,rev,cs,fs,x)=>seedStore(db,book(cs,fs,Object.assign({rev},x||{})),rev);
const names=L=>({calls:ids(L),fills:(L.fills||[]).map(f=>f.id).sort(),claims:((L.meta||{}).auto_claims||[]).slice().sort()});
const held=async db=>{ const r=await readStore(db); return !r?null:r.L===undefined?{rev:r.head.rev,missing:r.missing}:names(r.L); };
const head=db=>clone(db.docs.get("cockpit/ledger"))||null;
const setKeys=db=>[...new Set([...db.docs.keys()].filter(k=>k.startsWith("ledger_chunks/")).map(k=>{ const p=k.slice(14).split("_"); return p.length===1?"v2":p[0]+"|"+(p[2]||""); }))].sort();
const twin=(id,ld,x)=>call(id,Object.assign({game:"P away @ P home",home:"P home",away:"P away",log_date:ld},x||{}));   // calls of one position: the page keeps the earlier log date
const switches=db=>db.log.filter(l=>l[0]==="set"&&l[1]==="cockpit/ledger").length;
const add=(T,n)=>T.edit(L=>L.calls.push(call(n)));
const press=async(T,id)=>{ for(const f of (T.el(id).listeners.click||[])) await f(); };
// the warnings, each a line with a button of its own (843 item 2(e)); dismiss: every line that stands, one press each
const warned=T=>T.el("ledgerWarn").children.map(n=>n.children[0].textContent);
const dismiss=async(T,i)=>{ for(const n of T.el("ledgerWarn").children.slice(i||0,i==null?undefined:i+1)) for(const f of n.children[1].listeners.click) await f(); };
const tab=T=>({note:T.note(),kept:T.el("ledgerKept").textContent,falls:warned(T).join("\n"),hidden:T.el("ledgerWarn").hidden});
const share=(A,B)=>{ for(const m of ["has","get","set","delete"]) B.store[m]=(...a)=>A.store[m](...a); };   // two tabs of ONE browser
const down=(code)=>{ const e=new Error(code||"no answer"); e.code=code||"unavailable"; return e; };
// one tab's view of the store with hooks on the header and the chunks
const hooked=(db,hk)=>Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p), H=p==="cockpit/ledger"; return Object.assign({},d,{
  get:async()=>{ const r=hk.get?await hk.get(p,d):undefined; return r!==undefined?r:d.get(); },
  set:async x=>{ if(hk.noSet&&hk.noSet(p)) throw down(); if(H&&hk.beforeSwitch) await hk.beforeSwitch(x); await d.set(x); if(H&&hk.afterSwitch) await hk.afterSwitch(x); },
  delete:async()=>{ if(hk.beforeDelete) await hk.beforeDelete(p); return d.delete(); } }); },
  collection:p=>{ const wrap=q=>Object.assign({},q,{where:(...a)=>wrap(q.where(...a)),limit:n=>wrap(q.limit(n)),get:async()=>{ if(hk.look) await hk.look(); return q.get(); }}); return wrap(db.collection(p)); }});
// ... and one whose answers can come from a copy the browser saved earlier (metadata.fromCache), path by path
const cached=(db,ans)=>{ const as=a=>Object.assign({},a,{metadata:{fromCache:true,hasPendingWrites:false}}); return Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{get:async()=>{ const a=ans(p); return a?as(a):d.get(); }}); },
  collection:p=>{ const wrap=q=>Object.assign({},q,{where:(...a)=>wrap(q.where(...a)),limit:n=>wrap(q.limit(n)),get:async()=>{ const a=ans(p); return a?as(a):q.get(); }}); return wrap(db.collection(p)); }}); };
const GONE={exists:false,data:()=>undefined};
const nap=()=>{ const o={armed:false}; o.wait=async()=>{ if(o.armed){ o.armed=false; await new Promise(r=>o.wake=r); } }; return o; };

// A1: the browser's copy is removed while the page is open; then an edit
S.A1=async()=>{ const db=makeDb(); seeded(db,15,["s1","s2"],["f1"]); const T=makeTab(db); await settle(); T.store.delete(KEY); add(T,"n1"); await T.drain(); return {held:await held(db),note:T.note()}; };
// A2: the browser refuses every write when the store loads: with no copy of its own, and with an older one
S.A2=async()=>{ const o={}; for(const [k,local] of [["none",{}],["older",{[KEY]:JSON.stringify(book(["s1"],[],{rev:9}))}]]){
  const db=makeDb(); seeded(db,15,["s1","s2"],["f1"]); const T=makeTab(db,{local,lsFail:()=>true}); await settle(); o[k+"_shown"]=ids(T.ev("loadLedger()")); add(T,"n1"); await T.drain(); o[k]=await held(db); } return o; };
// A3: the browser's storage fills up during a sitting: three edits, each saved before the next
S.A3=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); T.ls.fail=()=>true;
  add(T,"n2"); await T.drain(); add(T,"n3"); await T.drain(); return {held:await held(db)}; };
// A4: a file picked, then another save, and only then the file read: the page's older ledger object is saved
S.A4=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db), U=makeTab(db); await settle(); T.ev("globalThis.__picked=loadLedger()");
  add(U,"u1"); await U.drain(); db.clock.now+=60000; add(T,"n1"); await T.drain(); T.ev("__picked.fills.push({id:'csv1',ticker:'TCSV',qty:1}); saveLedger(__picked)"); await T.drain(); return {held:await held(db)}; };
// A5: a stored record the page cannot read: the load fails, then an edit
S.A5=async()=>{ const db=makeDb(); const L=book(["s1","s2"],["f1"],{rev:15}); L.calls.push(null); seedStore(db,L,15); const T=makeTab(db); await settle(); const h=head(db), boot=T.note(); add(T,"n1"); await T.drain();
  return {same:JSON.stringify(head(db))===JSON.stringify(h),calls:(await readStore(db)).L.calls.filter(Boolean).map(c=>c.id).sort(),boot,note:T.note(),local:ids(T.local())}; };
// A6: the store's chunk is edited by hand, its header's rev and writer as they were
S.A6=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); const h=head(db), k=chunkId(h,0), c=db.docs.get(k), L=JSON.parse(c.data);
  L.calls.push(call("hand")); const txt=JSON.stringify(L); db.docs.set(k,Object.assign({},c,{data:txt})); db.docs.set("cockpit/ledger",Object.assign({},h,{length:txt.length})); add(T,"n2"); await T.drain(); return {held:await held(db)}; };
// A7: another copy of the page with its own store shares this browser's storage; its ledger replaces the copy this page saves from
S.A7=async()=>{ const db=makeDb(), other=makeDb(); seeded(db,15,["s1","s2"],["f1"]); seeded(other,40,["o1"],[]); const T=makeTab(db); await settle(); const O=makeTab(other,{local:Object.fromEntries(T.store)}); await settle();
  for(const [k,v] of O.store) T.store.set(k,v); add(T,"n1"); await T.drain(); return {held:await held(db)}; };
// B4: the header document is gone, its chunks are not; an empty browser, then an edit. With it: a browser that holds a copy
S.B4=async()=>{ const o={}; for(const [k,local] of [["empty",{}],["copy",{[KEY]:JSON.stringify(book(["s1"],[],{rev:4}))}]]){ const db=makeDb(); seeded(db,15,["s1","s2"],["f1"]); db.docs.delete("cockpit/ledger");
  const T=makeTab(db,{local}); await settle(); await T.drain(); const boot=T.note(); add(T,"n1"); await T.drain(); o[k]={header:head(db)&&head(db).rev,chunks:setKeys(db),held:await held(db),boot,note:T.note(),local:ids(T.local())}; } return o; };
// ... and an empty store is still an empty store: the browser's copy goes up, and a first call saves
S.empty=async()=>{ const db=makeDb(), T=makeTab(db,{local:{[KEY]:JSON.stringify(book(["s1"],["f1"],{rev:4}))}}); await settle(); await T.drain(); const a={held:await held(db),note:T.note(),head:head(db)};
  const db2=makeDb(), U=makeTab(db2); await settle(); const boot=U.note(); add(U,"n1"); await U.drain(); return {a,boot,b:await held(db2)}; };
// C: a header whose chunk is missing. `once`: the store holds it and one answer alone is bad, after another device saved
S.C=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); seedStore(db,book([call("s1",{memo:"x".repeat(200000)}),"s2"],["f1"],{rev:15}),15); db.docs.delete("ledger_chunks/15_1");
  const T=makeTab(db); await settle(); const h=head(db), boot=T.note(); add(T,"n1"); await T.drain(); const n1=T.note(); add(T,"n2"); await T.drain();
  return {same:JSON.stringify(head(db))===JSON.stringify(h),rev:head(db).rev,chunks:setKeys(db),boot,n1,n2:T.note(),local:ids(T.local()),pending:T.store.has("bd_ledger_v1_store_pending")}; };
S.Conce=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let bad=0; const T=makeTab(hooked(db,{get:async p=>{ if(p.startsWith("ledger_chunks/")&&bad>0){ bad--; return GONE; } }})); await settle();
  const O=makeTab(db); await settle(); add(O,"o1"); await O.drain(); db.clock.now+=60000; bad=1; add(T,"n1"); await T.drain(); const mid={held:await held(db),note:T.note()}; db.clock.now+=60000; add(T,"n2"); await T.drain(); return {mid,held:await held(db),note:T.note()}; };
// D1: the set a good switch replaced
S.D1=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); add(T,"n2"); await T.drain(); return {held:await held(db),chunks:setKeys(db),head:head(db),tab:tab(T)}; };
// D2: the look after the switch is answered with the header from before it; another browser, with no copy, saves first
S.D2=async()=>{ const db=makeDb(); seeded(db,15,["s1","s2"],["f1"]); let arm=false, old=null; const T=makeTab(hooked(db,{beforeSwitch:async()=>{ if(arm){ arm=false; old={v:head(db)}; } },afterSwitch:async()=>{ if(old) old.go=true; },
    get:async p=>{ if(p==="cockpit/ledger"&&old&&old.go){ const v=old.v; old=null; return {exists:true,data:()=>clone(v)}; } }})); await settle(); arm=true; add(T,"n1"); await T.fireTimers(); const note=T.note(), a=await held(db);
  db.clock.now+=60000; const O=makeTab(db); await settle(); add(O,"o1"); await O.drain(); return {a,note,held:await held(db)}; };
// E2: a store that does not read whole and this browser's own journal, which lists the set
S.E2=async()=>{ const db=makeDb(); seeded(db,15,["s1"],[]); const T=makeTab(db); await settle(); T.edit(L=>L.calls.push(call("n1",{memo:"z".repeat(200000)}))); await T.drain(); const h=head(db), left=chunkId(h,0); db.docs.delete(chunkId(h,1));
  const T2=makeTab(db,{local:{bd_ledger_v1_store_journal:JSON.stringify([{rev:h.rev,w:h.writer,n:h.chunks,at:0,tab:"gone"}])}}); await settle(); add(T2,"n2"); await T2.drain(); return {left:db.docs.has(left),header:head(db).writer===h.writer,note:T2.note()}; };
// E3: two tabs of one browser, A asleep for eleven minutes in the middle of a save: after its look back ("after": at the
// old code's first delete, at the new code's look), while tab X switches and is closed before it can finish; or before its
// own switch ("before"), while tab B saves
S.E3=async()=>{ const o={}; { const db=makeDb(); seeded(db,15,["s1"],[]); const a=nap(), A=makeTab(hooked(db,{beforeDelete:a.wait,look:a.wait})); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers();
    const X=makeTab(hooked(db,{afterSwitch:()=>new Promise(()=>{})}),{local:Object.fromEntries(A.store)}); await settle(); db.clock.now+=11000; add(X,"x1"); await X.fireTimers();
    for(const k of [KEY,"bd_ledger_v1_store_journal","bd_ledger_v1_store_sets"]) if(X.store.has(k)) A.store.set(k,X.store.get(k)); db.clock.now+=11*60000; if(a.wake) a.wake(); await settle(); await A.drain(); const O=makeTab(db); await settle(); add(O,"o1"); await O.drain(); o.after=await held(db); }
  { const db=makeDb(); seeded(db,15,["s1"],[]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11*60000; const B=makeTab(db,{local:Object.fromEntries(A.store)}); await settle(); await B.drain(); add(B,"b1"); await B.drain();
    a.wake(); await settle(); await A.drain(); db.clock.now+=60000; const O=makeTab(db); await settle(); add(O,"o1"); await O.drain(); o.before=await held(db); } return o; };

// (a) the clock: an edit made on a clock behind the one that stamped the record still stands
S.clock=async()=>{ const o={}; for(const [k,at] of [["ahead","2026-11-09T12:05:00.000Z"],["equal","2026-11-09T12:00:00.000Z"]]){ const db=makeDb(); seeded(db,15,[call("s1",{market_p:0.5,updated_at:at})],[]); const T=makeTab(db); await settle(); T.edit(L=>{ L.calls[0].market_p=0.6; }); await T.drain(); const r=await readStore(db); o[k]={p:r.L.calls[0].market_p,at:r.L.calls[0].updated_at}; } return o; };
// (a) an ordinary save draws nothing again and says nothing of a merge; a save that takes another device's record does both
S.older=async()=>{ const db=makeDb(); seeded(db,15,["s1","s2"],["f1"]); const A=makeTab(db), B=makeTab(db); await settle(); db.clock.now+=60000; B.edit(L=>{ const c=L.calls.find(c=>c.id==="s1"); c.status="graded"; c.result="W"; }); await B.drain(); db.clock.now+=60000; A.edit(L=>{ L.calls.find(c=>c.id==="s2").market_p=0.6; }); await A.drain();
  const L=(await readStore(db)).L; return {s1:L.calls.find(c=>c.id==="s1").status,s2:L.calls.find(c=>c.id==="s2").market_p}; };
S.quiet=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db), U=makeTab(db); await settle(); const r0=T.calls.renderLedger; add(T,"n1"); await T.drain(); const a={drawn:T.calls.renderLedger-r0,note:T.note(),rev:head(db).rev};
  db.clock.now+=60000; add(U,"u1"); await U.drain(); return {a,b:{note:U.note(),drawn:U.calls.renderLedger}}; };
// (b) answers from a copy the browser saved earlier: passing, and lasting
S.cache=async()=>{ const o={}; for(const [k,n] of [["passing",2],["lasting",99]]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let left=0; const T=makeTab(hooked(db,{get:async(p,d)=>{ if(left>0){ left--; const s=await d.get(); return Object.assign({},s,{metadata:{fromCache:true,hasPendingWrites:false}}); } }})); await settle();
  left=n; add(T,"n1"); await T.drain(); const mid={held:await held(db),note:T.note()}; left=0; add(T,"n2"); await T.drain(); o[k]={mid,held:await held(db),note:T.note()}; } return o; };
// (b) no answer at all at a save, then a lease held by another tab, then a save that goes through: the line stays until then
S.stays=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let down=false; const T=makeTab(hooked(db,{get:async()=>{ if(down){ const e=new Error("no answer"); e.code="unavailable"; throw e; } }})); await settle(); down=true; add(T,"n1"); await T.drain(); const a=T.note();
  down=false; db.leases.set("cockpit/ledger",{holder:"another-tab",exp:db.clock.now+600000}); add(T,"n2"); await T.drain(); const b=T.note(); db.leases.clear(); add(T,"n3"); await T.drain(); return {a,b,c:T.note(),held:await held(db)}; };
// (c) fourteen days: saves on days 0, 5, 13, 14.5, 20, 40; the tab's line and the store's sets on each
S.keep=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const h0=head(db); h0.saved_at=new Date(db.clock.now-20*DAY).toISOString(); db.docs.set("cockpit/ledger",h0); const t0=db.clock.now, o=[]; let T=makeTab(db); await settle();
  for(const d of [0,5,13,14.5,20,40]){ db.clock.now=t0+d*DAY; add(T,"d"+d); await T.drain(); const h=head(db); o.push({d,kept:h.kept.map(k=>[k.rev,(Date.parse(k.saved_at)-t0)/DAY]),sets:setKeys(db).length,line:T.el("ledgerKept").textContent,note:T.note(),youngest:Math.min(...h.kept.map(k=>(db.clock.now-Date.parse(k.saved_at))/DAY))}); }
  return {o,held:await held(db)}; };
// (c) a replaced set whose save time does not read is never due
S.nodate=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const h=head(db); delete h.saved_at; db.docs.set("cockpit/ledger",h); const T=makeTab(db); await settle(); for(const n of ["n1","n2","n3"]){ add(T,n); await T.drain(); } return {there:db.docs.has("ledger_chunks/15_0"),kept:head(db).kept.map(k=>k.rev)}; };
// (c) a kept set reads whole, by the header's own entry
S.keptreads=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); add(T,"n2"); await T.drain();
  return head(db).kept.map(k=>{ let t=""; for(let i=0;i<k.chunks;i++) t+=db.docs.get(chunkId({rev:k.rev,writer:k.writer},i)).data; return {k,names:names(JSON.parse(t))}; }); };
// (c) a full store: nothing due, nothing deleted, the save fails and says so; with a due set, that one alone makes room
S.quota=async()=>{ const o={}; for(const due of [false,true]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); db.clock.now+=3*DAY; add(T,"n2"); await T.drain(); db.clock.now+=(due?12:1)*DAY; const n=setKeys(db).length, before=setKeys(db);
  const V=makeTab(Object.assign({},db,{doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(p.startsWith("ledger_chunks/")&&setKeys(db).length>=n){ const e=new Error("the database is full"); e.code="quota_exceeded"; throw e; } return d.set(x); }}); }}),{local:Object.fromEntries(T.store)}); await settle(); add(V,"n3"); await V.drain();
  o[due?"due":"young"]={held:await held(db),gone:before.filter(k=>!setKeys(db).includes(k)),note:V.note()}; } return o; };
// (d) a fall: the store holds two calls of one position (two log dates); the page's collapse rule keeps one
S.fall=async()=>{ const db=makeDb(); const g={game:"g",home:"h",away:"a"}; seeded(db,15,[call("A",{...g,log_date:"2026-11-08"}),call("B",{...g,log_date:"2026-11-09"}),"s1"],["f1"]); const T=makeTab(db); await settle(); const o={boot:tab(T)};
  T.edit(()=>{}); await T.drain(); o.fell={...tab(T),head:head(db)}; db.clock.now+=60000; add(T,"n2"); await T.drain(); o.next={...tab(T),head:head(db)};
  const R=makeTab(db,{local:Object.fromEntries(T.store)}); await settle(); o.reloaded=tab(R); await dismiss(R); o.dismissed={...tab(R),head:head(db)};
  const R2=makeTab(db,{local:Object.fromEntries(R.store)}); await settle(); o.reloaded2=tab(R2); db.clock.now+=60000; add(R2,"n3"); await R2.drain(); o.carried={...tab(R2),head:head(db),left:R2.store.has("bd_ledger_v1_store_warnings")};
  const D=makeTab(db); await settle(); o.other=tab(D); db.clock.now+=15*DAY; add(R2,"n4"); await R2.drain(); o.later={head:head(db)}; return o; };
S.fallstays=async()=>{ const db=makeDb(); const g={game:"g",home:"h",away:"a"}; seeded(db,15,[call("A",{...g,log_date:"2026-11-08"}),call("B",{...g,log_date:"2026-11-09"})],["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); db.clock.now+=30*DAY; add(T,"n2"); await T.drain(); return {...tab(T),falls_text:tab(T).falls,falls:head(db).warnings}; };

// ---- the review of PR A: the gaps it found ----
// A1 and A3 with the page's own save not yet in the store: the browser's copy is removed, or older, when the save fires
S.A1soon=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"n1"); T.store.delete(KEY); await T.drain(); return {held:await held(db)}; };
S.A3soon=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); T.ls.fail=()=>true; add(T,"n1"); add(T,"n2"); const now=ids(T.ev("loadLedger()")); await T.drain(); return {held:await held(db),now}; };
// ... while the store does not read, and then it is mended
S.A3unread=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); const c=db.docs.get("ledger_chunks/15_0"); db.docs.delete("ledger_chunks/15_0"); T.ls.fail=()=>true; add(T,"n1"); await T.drain(); const note=T.note(); add(T,"n2"); await T.drain(); const now=ids(T.ev("loadLedger()"));
  db.docs.set("ledger_chunks/15_0",c); add(T,"n3"); await T.drain(); return {held:await held(db),note,now}; };
// ... and two tabs of one browser: T's save is refused once, U saves there, T saves again
S.A3tabs=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); const U=makeTab(db); share(T,U); await settle(); T.ls.fail=()=>true; add(T,"t1"); T.ls.fail=null; add(U,"u1"); add(T,"t2"); const now=ids(T.local()); await T.drain(); return {held:await held(db),now}; };
// A4: the CSV control itself (its own listener), the file's text held back while another call is logged and not yet sent
S.A4csv=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); T.ev("importKalshiCSV=(t,L)=>{ L.fills=L.fills||[]; L.fills.push({id:t,ticker:'T'+t,qty:1}); return {added:1,dup:0,mapped:[],unmapped:[]}; };\n"+CSV_CONTROL);
  let give; const text=new Promise(r=>give=r), p=T.el("kalshiCsvFile").listeners.change[0]({target:{files:[{text:()=>text}],value:""}}); add(T,"n1"); give("csv1"); await p; await T.drain(); return {held:await held(db)}; };
// an edit made while a save waits: on its read of the store, on its own chunk, on its switch
S.meanwhile=async()=>{ const o={}; for(const at of ["read","write","switch"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), h=hooked(db,{get:async p=>{ if(at==="read"&&p.startsWith("ledger_chunks/")&&a.armed) await a.wait(); },beforeSwitch:at==="switch"?a.wait:null}), doc0=h.doc;
  if(at==="write") h.doc=p=>{ const d=doc0(p); return Object.assign({},d,{set:async x=>{ if(p.startsWith("ledger_chunks/")) await a.wait(); return d.set(x); }}); };
  const T=makeTab(h); await settle(); a.armed=true; add(T,"n1"); await T.fireTimers(); const asleep=!a.armed; add(T,"n2"); if(a.wake) a.wake(); await settle(); await T.drain(); o[at]={asleep,local:ids(T.local()),held:await held(db)}; } return o; };
// Dismiss pressed while a save waits on its switch
S.pressed=async()=>{ const db=makeDb(); seeded(db,15,twice(),["f1"]); const a=nap(), T=makeTab(hooked(db,{beforeSwitch:a.wait})); await settle(); T.edit(()=>{}); await T.drain(); a.armed=true; add(T,"n1"); await T.fireTimers(); const asleep=!a.armed; await dismiss(T); const b=tab(T).hidden; a.wake(); await settle(); await T.drain(); const c=tab(T).hidden; const R=makeTab(db,{local:Object.fromEntries(T.store)}); await settle(); const r=tab(R).hidden; add(T,"n2"); await T.drain(); return {asleep,b,c,r,d:tab(T).hidden,at:!!head(db).warnings[0].dismissed_at}; };
// an edit whose browser ends before the timer and with no pagehide
S.ended=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"q1"); const O=makeTab(db); await settle(); add(O,"o1"); await O.drain(); add(O,"o2"); await O.drain(); const R=makeTab(db,{local:Object.fromEntries(T.store)}); await settle(); await R.drain(); return {held:await held(db),aside:!!setAside(R)}; };
// an edit made while the store loads: the load fails and the page is opened again; or the view has no store at all, and another device saves twice meanwhile
S.early=async()=>{ const o={}; { const db=makeDb(); seeded(db,15,["s1"],["f1"]); let open; const gate=new Promise(r=>open=r); let bad=true; const T=makeTab(hooked(db,{get:async()=>{ if(bad) throw down(); }}),{gate}); await settle(); add(T,"q1"); open(); await settle(); await T.drain(); const note=T.note(); bad=false;
    const R=makeTab(db,{local:Object.fromEntries(T.store)}); await settle(); await R.drain(); o.failed={note,held:await held(db),aside:!!setAside(R)}; }
  { const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); const N=makeTab(null,{local:Object.fromEntries(T.store),clock:db.clock}); await settle(); N.edit(L=>{ L.calls.push(call("q1")); L.meta.auto_claims.push("kq"); }); const O=makeTab(db); await settle(); add(O,"o1"); await O.drain(); add(O,"o2"); await O.drain();
    const R=makeTab(db,{local:Object.fromEntries(N.store)}); await settle(); await R.drain(); o.nostore={held:await held(db),aside:!!setAside(R)}; } return o; };
// two devices change one record; this page's later stamp stands
S.overruled=async()=>{ const db=makeDb(); seeded(db,15,[call("s1",{market_p:0.5})],["f1"]); const A=makeTab(db), B=makeTab(db); await settle(); B.edit(L=>{ L.calls[0].market_p=0.55; }); await B.drain(); db.clock.now+=60000; A.edit(L=>{ L.calls[0].market_p=0.6; }); await A.drain(); const a=A.note(); db.clock.now+=60000; A.edit(L=>{ L.calls[0].market_p=0.61; }); await A.drain(); return {a,b:A.note(),p:(await readStore(db)).L.calls[0].market_p}; };
// one kind of answer from a saved copy: the header's alone (another device saved since; the older set still reads), the headless question's alone
S.cachehead=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let old=null; const T=makeTab(cached(db,p=>p==="cockpit/ledger"&&old?{exists:true,data:()=>clone(old)}:null)); await settle(); const h15=head(db), O=makeTab(db); await settle(); add(O,"o1"); await O.drain(); const h17=head(db); db.clock.now+=60000; old=h15; add(T,"n1"); await T.drain(); return {same:JSON.stringify(head(db))===JSON.stringify(h17),held:await held(db),note:T.note()}; };
S.cacheless=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); db.docs.delete("cockpit/ledger"); const T=makeTab(cached(db,p=>p==="ledger_chunks"?{docs:[],size:0,empty:true}:null)); await settle(); await T.drain(); add(T,"n1"); await T.drain(); return {header:head(db),note:T.note()}; };
// a text that reads whole and is no ledger; a runtime that reads no collection
S.noledger=async()=>{ const o={}; for(const [k,txt] of [["nocalls",JSON.stringify({meta:{},fills:[{id:"f1"}]})],["cut",'{"meta":{},"calls":[{"id":"s1"}']]){ const db=makeDb(); db.docs.set("ledger_chunks/15_0",{i:0,n:1,data:txt}); db.docs.set("cockpit/ledger",{rev:15,chunks:1,length:txt.length,saved_at:"2026-11-09T10:00:00.000Z"}); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); o[k]={rev:head(db).rev,chunks:setKeys(db),note:T.note(),local:ids(T.local())}; } return o; };
S.nocollection=async()=>{ const o={}; for(const k of ["headless","whole"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); if(k==="headless") db.docs.delete("cockpit/ledger"); const v=Object.assign({},db); delete v.collection; const T=makeTab(v); await settle(); await T.drain(); add(T,"n1"); await T.drain(); o[k]={rev:head(db)&&head(db).rev,note:T.note()}; } return o; };
// the store is down for the lease itself; one passing `unavailable` at a read; a switch that lands and whose answer is lost, then one whose look is lost too
S.down=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let bad=false; const v=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{acquire:async x=>{ if(bad) throw down(); return d.acquire(x); }}); }}); const T=makeTab(v); await settle(); bad=true; add(T,"n1"); await T.drain(); const a={note:T.note(),pending:T.ev("ledgerStorePending")}; bad=false; for(const f of T.winL.pagehide) f(); await settle(); await T.drain(); return {a,held:await held(db),note:T.note()}; };
S.passing=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let n=0; const T=makeTab(hooked(db,{get:async()=>{ if(n>0){ n--; throw down(); } }})); await settle(); n=1; add(T,"n1"); await T.drain(); return {held:await held(db),note:T.note()}; };
S.landed=async()=>{ const o={}; for(const k of ["answer","both"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let arm=true, lost=0; const T=makeTab(hooked(db,{afterSwitch:async()=>{ if(arm){ arm=false; lost=k==="both"?9:0; throw down(); } },get:async p=>{ if(lost>0&&p==="cockpit/ledger"){ lost--; throw down(); } }})); await settle(); add(T,"n1"); await T.drain(); const a={note:T.note(),held:await held(db),mark:T.store.has("bd_ledger_v1_store_pending")}; lost=0; add(T,"n2"); await T.drain(); o[k]={a,held:await held(db),note:T.note()}; } return o; };
S.refused=async()=>{ const o={}; for(const code of ["quota_exceeded","invalid_argument","resource_exhausted","revoked","unavailable","not_granted"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let bad=true; const T=makeTab(hooked(db,{beforeSwitch:async()=>{ if(bad) throw down(code); }})); await settle(); add(T,"n1"); await T.drain(); const note=T.note(); bad=false; add(T,"n2"); await T.drain(); o[code]={note,held:await held(db)}; } return o; };
// the unread line, then a save whose switch another device's header follows: the line stays, with its time
S.staysdated=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let bad=false,arm=false,old=null; const T=makeTab(hooked(db,{beforeSwitch:async()=>{ if(arm) old={v:head(db)}; },afterSwitch:async()=>{ if(old) old.go=true; },get:async p=>{ if(bad) throw down(); if(p==="cockpit/ledger"&&old&&old.go){ const v=old.v; old=null; arm=false; return {exists:true,data:()=>clone(v)}; } }})); await settle(); bad=true; add(T,"n1"); await T.drain(); const a=T.note(); bad=false; arm=true; db.clock.now+=600000; add(T,"n2"); await T.drain(); return {a,b:T.note()}; };
// (c) the tab after a pause; a due set whose delete fails, in a browser that keeps its journal and in one that refuses it; D2's set, still in the journal fifteen days on; a lost write's chunks
S.pause=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); add(T,"n2"); await T.drain(); db.clock.now+=15*DAY; const R=makeTab(db); await settle(); return {line:R.el("ledgerKept").textContent,sets:setKeys(db).length,kept:head(db).kept.length}; };
S.stuck=async()=>{ const o={}; for(const k of ["kept","refused"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let bad=true; const T=makeTab(hooked(db,{beforeDelete:async()=>{ if(bad) throw down("resource_exhausted"); }})); await settle(); add(T,"n1"); await T.drain(); if(k==="refused") T.ls.fail=()=>true; db.clock.now+=15*DAY; add(T,"n2"); await T.drain(); const a={sets:setKeys(db),kept:head(db).kept.map(x=>x.rev),note:T.note()}; bad=false; add(T,"n3"); await T.drain(); o[k]={a,b:{sets:setKeys(db),note:T.note()}}; } return o; };
S.journalled=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let arm=false, old=null; const T=makeTab(hooked(db,{beforeSwitch:async()=>{ if(arm){ arm=false; old={v:head(db)}; } },afterSwitch:async()=>{ if(old) old.go=true; },
    get:async p=>{ if(p==="cockpit/ledger"&&old&&old.go){ const v=old.v; old=null; return {exists:true,data:()=>clone(v)}; } }})); await settle(); arm=true; add(T,"n1"); await T.fireTimers(); db.clock.now+=15*DAY; add(T,"n2"); await T.drain(); const h=head(db); return {kept:h.kept.map(k=>k.rev+"|"+(k.writer||"")),sets:setKeys(db),line:T.el("ledgerKept").textContent}; };
S.lostwrite=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let arm=false; const T=makeTab(hooked(db,{get:async p=>{ if(arm&&p==="cockpit/ledger"&&[...db.docs.keys()].some(k=>k.startsWith("ledger_chunks/17_"))){ arm=false; const x=JSON.stringify(book(["s1","r1"],["f1"],{rev:16})), at=new Date(db.clock.now).toISOString(); db.docs.set("ledger_chunks/16_0_rogue00000",{i:0,n:1,rev:16,writer:"rogue00000",saved_at:at,data:x}); db.docs.set("cockpit/ledger",{rev:16,writer:"rogue00000",chunks:1,length:x.length,saved_at:at,kept:[{rev:15,writer:null,chunks:1,saved_at:"2026-11-09T10:00:00.000Z",replaced_at:at}],falls:[]}); } }})); await settle(); arm=true; add(T,"n1"); await T.drain(); const note=T.note(), lost=setKeys(db).filter(k=>k.startsWith("17|")); db.clock.now+=60000; add(T,"n2"); await T.drain(); const mid=setKeys(db); db.clock.now+=15*DAY; add(T,"n3"); await T.drain(); const h=head(db), named=[h].concat(h.kept).map(k=>k.rev+"|"+(k.writer||"")); return {note,lost,mid,unnamed:setKeys(db).filter(k=>!named.includes(k)),held:await held(db)}; };
// (d) fills fall while calls rise; two falls, one press; a dismissal in a browser that refuses it; one made long after the fall; the line once the set is gone; a page of the earlier build saves in between
const twice=(x)=>[call("A",{game:"g",home:"h",away:"a",log_date:"2026-11-08"}),call("B",{game:"g",home:"h",away:"a",log_date:"2026-11-09"})].concat(x||[]);
S.fillfall=async()=>{ const db=makeDb(), L=book(["s1"],["f1","f2","f3"],{rev:15}); L.fills.push({id:"f1",ticker:"Tf1",qty:9}); seedStore(db,L,15); const T=makeTab(db); await settle(); add(T,"n1"); add(T,"n2"); await T.drain(); return {...tab(T),head:head(db)}; };
S.twofalls=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); db.clock.now+=60000; const h=head(db), k=chunkId(h,0), c=db.docs.get(k), L=JSON.parse(c.data); L.calls.push(call("s1b",{game:"s1 away @ s1 home",log_date:"2026-11-10",home:"s1 home",away:"s1 away"})); const txt=JSON.stringify(L); db.docs.set(k,Object.assign({},c,{data:txt})); db.docs.set("cockpit/ledger",Object.assign({},h,{length:txt.length}));
  T.edit(()=>{}); await T.drain(); const two={...tab(T),n:head(db).warnings.length}; await dismiss(T); return {two,after:tab(T)}; };
S.fallrefused=async()=>{ const db=makeDb(); seeded(db,15,twice(),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); T.ls.fail=()=>true; const a=tab(T).hidden; await dismiss(T); const b=tab(T).hidden; add(T,"n1"); await T.drain(); return {a,b,c:tab(T).hidden,falls:head(db).warnings}; };
S.falllate=async()=>{ const db=makeDb(); seeded(db,15,twice(),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); const young=tab(T).falls; db.clock.now+=20*DAY; add(T,"n1"); await T.drain(); const gone=tab(T).falls; await dismiss(T); add(T,"n2"); await T.drain(); const h=head(db); add(T,"n3"); await T.drain(); return {young,gone,left:h.warnings.length,ids:h.gone,after:tab(T).hidden,then:head(db).gone}; };
// ... and one dismissed the same day: in the header, with the time of the press, until 14 days after the save that fell
S.fallearly=async()=>{ const db=makeDb(); seeded(db,15,twice(),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); const fell=head(db).saved_at; db.clock.now+=5*DAY; await dismiss(T); add(T,"n1"); await T.drain(); const a=head(db).warnings; db.clock.now=Date.parse(fell)+14*DAY-2000; add(T,"n2"); await T.drain(); const b=head(db).warnings; db.clock.now=Date.parse(fell)+14*DAY; add(T,"n3"); await T.drain(); const h=head(db); return {a,b:b.length,c:h.warnings.length,gone:h.gone.length}; };
S.claimfall=async()=>{ const o={}; { const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); T.ev("(async()=>{ const h=await ledgerHead(), L=loadLedger(); L.rev=17; await ledgerStorePut(L,h,{before:{calls:1,fills:1,claims:3},left:{calls:0,fills:0,claims:1}}); })()"); await settle(); o.less=tab(T); }
  { const db=makeDb(), L=book(["s1"],["f1"],{rev:15}); L.meta.auto_claims=["k1","k1","k2"]; seedStore(db,L,15); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); o.repeat=tab(T); } return o; };
// another device's fall, read at a save that then cannot read the set
S.fallelse=async()=>{ const db=makeDb(); seeded(db,15,twice(),["f1"]); const T=makeTab(db); await settle(); const U=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); db.clock.now+=60000; db.docs.delete(chunkId(head(db),0)); add(U,"u1"); await U.drain(); return tab(U); };
S.v2kept=async()=>{ const db=makeDb(); seedStore(db,book(["s1"],["f1"]),null); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); const a={line:T.el("ledgerKept").textContent,sets:setKeys(db).length}; db.clock.now+=15*DAY; add(T,"n2"); await T.drain(); return {a,left:setKeys(db).includes("v2")}; };
S.fallquiet=async()=>{ const db=makeDb(); seeded(db,15,twice(),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); const el=T.el("ledgerWarn").children[0].children[0]; let v=el.textContent, n=0; Object.defineProperty(el,"textContent",{get:()=>v,set:x=>{ n++; v=x; }}); add(T,"n1"); await T.drain(); add(T,"n2"); await T.drain(); return {n,same:T.el("ledgerWarn").children[0].children[0]===el,hidden:tab(T).hidden}; };
S.oldpage=async()=>{ const db=makeDb(); seeded(db,15,twice(),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); add(T,"n1"); await T.drain(); const was=head(db).kept.map(k=>k.rev), h=head(db), L=(await readStore(db)).L; L.rev=h.rev+1; L.calls.push(call("old1")); const x=JSON.stringify(L), at=new Date(db.clock.now+=60000).toISOString();
  db.docs.set(`ledger_chunks/${L.rev}_0_oldbuild00`,{i:0,n:1,rev:L.rev,writer:"oldbuild00",saved_at:at,data:x}); db.docs.set("cockpit/ledger",{rev:L.rev,writer:"oldbuild00",chunks:1,length:x.length,saved_at:at,policy_version:"v1.2",calls:L.calls.length,fills:1}); db.docs.delete(chunkId(h,0)); db.clock.now+=60000; add(T,"n2"); await T.drain(); return {was,kept_revs:head(db).kept.map(k=>k.rev),old:L.rev,...tab(T),held:await held(db)}; };
// a set-aside made by a save that then fails is named by that save's note
S.asidesaid=async()=>{ const db=makeDb(); const s=twice()[0]; seeded(db,15,["s1"],["f1"]); const T=makeTab(db), O=makeTab(db); await settle(); O.edit(L=>L.calls.push(s)); await O.drain(); db.clock.now+=60000; db.failSet=p=>p.startsWith("ledger_chunks/"); T.edit(L=>L.calls.push(twice()[1])); await T.drain(); const a=T.note(); db.failSet=null; add(T,"n1"); await T.drain(); return {a,b:T.note(),held:await held(db)}; };

// ---- the second review ----
// a browser that refuses the ledger while its older copy holds a call the page has collapsed since; then it refuses every key; then the page is closed and opened again
S.refusedtwin=async()=>{ const db=makeDb(); seeded(db,15,["s1",twin("X","2026-11-09")],["f1"]); const T=makeTab(db); await settle(); T.ls.fail=k=>k===KEY; T.edit(L=>L.calls.push(twin("Y","2026-11-08"))); await T.drain(); const r0=T.calls.renderLedger; add(T,"n1"); await T.drain(); const view=ids(T.ev("loadLedger()")), drawn=T.calls.renderLedger-r0; T.ls.fail=()=>true; add(T,"n2"); await T.drain(); add(T,"n3"); await T.drain();
  const note=T.note(); for(const f of T.winL.pagehide) f(); await settle(); db.clock.now+=60000; const R=makeTab(db,{local:Object.fromEntries(T.store)}); await settle(); await R.drain(); return {view,drawn,note,held:await held(db)}; };
// the browser refuses the store's ledger at the load and keeps its older copy: what the note says of the older copy's record stays true
S.nearfull=async()=>{ const db=makeDb(); seeded(db,15,["s1","s2"],["f1"]); const T=makeTab(db,{local:{[KEY]:JSON.stringify(book(["s1","x1"],["f1"],{rev:9}))},lsFail:k=>k===KEY}); await settle(); const note=T.note(), view=ids(T.ev("loadLedger()")); add(T,"n1"); await T.drain(); return {note,view,held:await held(db)}; };
// A1 before this page has saved anything: the store still loading, or not reading whole, or no store in this view
S.A1early=async()=>{ const o={}, local=()=>({[KEY]:JSON.stringify(book(["s1","x1"],["f1","fx"],{rev:22}))});
  { const db=makeDb(); seeded(db,15,["s1"],["f1"]); let go; const gate=new Promise(r=>go=r), T=makeTab(db,{local:local(),gate}); await settle(); T.store.delete(KEY); add(T,"n1"); go(); await settle(); await T.drain(); o.loading=await held(db); }
  { const db=makeDb(); seeded(db,15,["s1"],["f1"]); const c=db.docs.get("ledger_chunks/15_0"); db.docs.delete("ledger_chunks/15_0"); const T=makeTab(db,{local:local()}); await settle(); T.store.delete(KEY); add(T,"n1"); await T.drain(); db.docs.set("ledger_chunks/15_0",c); add(T,"n2"); await T.drain(); o.unread=await held(db); }
  { const db=makeDb(), T=makeTab(null,{clock:db.clock,local:local()}); await settle(); T.store.delete(KEY); add(T,"n1"); await T.drain(); o.nostore=names(T.local()); } return o; };
// two tabs of one browser: what the one collapsed is one call in the other; the later harvested pick stands
S.twotabs=async()=>{ const db=makeDb(), g=p=>({sport:"NFL",date:"2026-11-08",home:"H",away:"A",pick:p}); seeded(db,15,["s1",twin("X","2026-11-09")],["f1"],{system_picks:[g("HOME")]}); const T=makeTab(db); await settle(); const U=makeTab(db); share(T,U); await settle(); db.clock.now+=1000; U.edit(L=>{ L.calls.push(twin("Y","2026-11-08")); L.system_picks[0]=g("AWAY"); }); const L=T.ev("loadLedger()"), view=ids(L), pick=L.system_picks[0].pick; await U.drain(); db.clock.now+=60000; add(T,"n1"); await T.drain(); const s=(await readStore(db)).L; return {view,pick,held:names(s),after:s.system_picks[0].pick,note:T.note()}; };
// what the notes say when the browser refused the edit: the store busy, a chunk refused, the switch unanswered, the header moved; after a refused chunk the closing page tries again
S.refusedwords=async()=>{ const o={}; for(const k of ["busy","failed","unsure","moved"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let on=false; const T=makeTab(hooked(db,{beforeSwitch:async()=>{ if(on&&k==="unsure") throw down("deadline_exceeded"); },afterSwitch:async()=>{ if(on&&k==="moved") db.docs.set("cockpit/ledger",Object.assign(head(db),{rev:99,writer:"other"})); }})); await settle(); T.ls.fail=()=>true; on=true;
  if(k==="busy") db.leases.set("cockpit/ledger",{holder:"other",exp:db.clock.now+3600000}); if(k==="failed") db.failSet=p=>p.startsWith("ledger_chunks/"); add(T,"n1"); await T.drain(); o[k]={note:T.note(),browser:ids(T.local())}; if(k==="failed"){ db.failSet=null; for(const f of T.winL.pagehide) f(); await settle(); o[k].closed=await held(db); } } return o; };
// ... and the load's own notes: no store in this view, a store that does not read, a set-aside refused too
S.loadwords=async()=>{ const o={}; for(const k of ["nostore","unread","aside"]){ const db=makeDb(); seeded(db,15,["s1",twin("A","2026-11-08")],["f1"]); if(k==="unread") db.docs.delete("ledger_chunks/15_0"); if(k==="aside") db.failSet=p=>p.startsWith(ASIDES); let open; const gate=new Promise(r=>open=r), T=makeTab(k==="nostore"?null:db,{gate,clock:db.clock,lsFail:()=>true}); await settle(); T.edit(L=>L.calls.push(call("q1"),twin("B","2026-11-09"))); open(); await settle(); await T.drain(); o[k]={note:T.note(),browser:T.local(),page:ids(T.ev("loadLedger()"))}; } return o; };
// an edit the browser refused, the page gone before it was sent: the next page does not say it was merged; with an earlier edit the browser did take, that one is merged
S.refusedflag=async()=>{ const o={}; for(const k of ["one","two"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); if(k==="two") add(T,"e0"); T.ls.fail=x=>x===KEY; add(T,"e1"); const O=makeTab(db); await settle(); add(O,"o1"); await O.drain(); const R=makeTab(db,{local:Object.fromEntries(T.store)}); await settle(); await R.drain(); o[k]={note:R.note(),held:await held(db)}; } return o; };
// a set-aside the load's own merge makes: its write goes through, meets a busy store, no answer for the lease, a refused chunk, an unanswered switch
S.loadaside=async()=>{ const o={}; for(const how of ["ok","busy","lease","chunk","unsure"]){ const db=makeDb(); seeded(db,15,["s1",twin("A","2026-11-08")],["f1"]); let bad=how; if(how==="chunk") db.failSet=p=>p.startsWith("ledger_chunks/"); if(how==="busy") db.leases.set("cockpit/ledger",{holder:"other",exp:db.clock.now+60000});
  const D=Object.assign({},db,{doc:p=>{ const d=db.doc(p); return Object.assign({},d,{acquire:async a=>{ if(bad==="lease") throw down(); return d.acquire(a); },set:async x=>{ if(bad==="unsure"&&p==="cockpit/ledger") throw down(); return d.set(x); }}); }}), T=makeTab(D,{local:{[KEY]:JSON.stringify(book(["s1",twin("B","2026-11-09"),"d1"],["f1"],{rev:22}))}}); await settle(); await T.drain();
  const said=n=>n.split("set aside in the store").length-1, first=said(T.note()); bad=null; db.failSet=null; db.clock.now+=120000; add(T,"n1"); await T.drain(); o[how]={first,next:said(T.note()),held:await held(db)}; } return o; };
// the kept line after a page of the earlier build saved last; a standing warning over a store emptied by hand; one set never listed twice, though two reads were answered with an older header
S.oldheadline=async()=>{ const db=makeDb(); seeded(db,30,["s1"],["f1"]); const T=makeTab(db); await settle(); const first=T.el("ledgerKept").textContent; add(T,"n1"); await T.drain(); return {first,then:T.el("ledgerKept").textContent}; };
S.emptied=async()=>{ const db=makeDb(); seeded(db,15,twice(),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); db.docs.clear(); add(T,"n1"); await T.drain(); return {hidden:tab(T).hidden,falls:head(db).warnings.length,held:await held(db)}; };
S.listedonce=async()=>{ const db=makeDb(); seeded(db,30,["s1"],["f1"]); const old=head(db); let late=0; const T=makeTab(hooked(db,{get:async p=>{ if(p==="cockpit/ledger"&&late>0){ late--; return {exists:true,data:()=>clone(old)}; } }})); await settle(); add(T,"n1"); await T.drain(); late=3; add(T,"n2"); await T.drain(); add(T,"n3"); await T.drain(); return {kept:head(db).kept.map(k=>k.rev),held:await held(db)}; };
// two tabs of one browser: T logs X, U's save collapses it for its own Y; T's save sets X aside, tells it and draws the tab again. `later`: T's own refused save is the later one, and its harvested pick stands
S.tabaside=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); const U=makeTab(db); share(T,U); await settle(); T.edit(L=>L.calls.push(twin("X","2026-11-09"))); db.clock.now+=1000; U.edit(L=>L.calls.push(twin("Y","2026-11-08"))); const r0=T.calls.renderLedger; await T.drain(); return {aside:(setAside(T)||{calls:[]}).calls.map(c=>c.id),drawn:T.calls.renderLedger-r0,note:T.note(),held:await held(db)}; };
S.laterpick=async()=>{ const db=makeDb(), g=p=>({sport:"NFL",date:"2026-11-08",home:"H",away:"A",pick:p}); seeded(db,15,["s1"],["f1"],{system_picks:[g("HOME")]}); const T=makeTab(db); await settle(); const U=makeTab(db); share(T,U); await settle(); db.clock.now+=1000; add(U,"u1"); db.clock.now+=1000; T.ls.fail=k=>k===KEY; T.edit(L=>{ L.system_picks[0]=g("AWAY"); }); const view=T.ev("loadLedger()").system_picks[0].pick; await T.drain(); return {view,after:(await readStore(db)).L.system_picks[0].pick}; };
// the browser's text at the opening is no ledger; an edit made while the store loads, over a copy older than the store's grade; the label a read puts on, in a browser that refuses the ledger
S.opencut=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let go; const gate=new Promise(r=>go=r), T=makeTab(db,{local:{[KEY]:'{"calls":[{"id":"x'},gate}); await settle(); T.store.delete(KEY); add(T,"n1"); go(); await settle(); await T.drain(); return held(db); };
S.earlystamp=async()=>{ const db=makeDb(); seeded(db,15,[call("s1",{status:"graded",result:"W",updated_at:"2026-11-09T11:00:00.000Z"})],["f1"]); let go; const gate=new Promise(r=>go=r), T=makeTab(db,{local:{[KEY]:JSON.stringify(book(["s1"],["f1"],{rev:9}))},gate}); await settle(); add(T,"q1"); go(); await settle(); await T.drain(); return (await readStore(db)).L.calls.map(c=>[c.id,c.status]).sort(); };
S.legacy=async()=>{ const db=makeDb(); seeded(db,15,[call("s1",{status:"graded",result:"W"})],["f1"]); const T=makeTab(db,{lsFail:()=>true}); await settle(); return T.ev("loadLedger()").calls[0].legacy_join===true; };
// the load gets no answer and the store's last save is an earlier build's; then the store answers
S.failedload=async()=>{ const db=makeDb(); seeded(db,30,["s1"],["f1"]); let bad=true; const T=makeTab(hooked(db,{get:async()=>{ if(bad) throw down(); }})); await settle(); await T.drain(); bad=false; add(T,"n1"); await T.drain(); return {held:await held(db),note:T.note()}; };
// what a note and the kept line say: the set-aside refused at a save; the line before this page's first save went through, and after an empty store's first
S.asideword=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db), O=makeTab(db); await settle(); O.edit(L=>L.calls.push(twin("A","2026-11-08"))); await O.drain(); db.clock.now+=60000; T.ls.fail=()=>true; db.failSet=p=>p.startsWith(ASIDES); T.edit(L=>L.calls.push(twin("B","2026-11-09"))); await T.drain(); return {note:T.note(),browser:ids(T.local())}; };
S.keptwords=async()=>{ const db=makeDb(); seeded(db,30,["s1"],["f1"]); const T=makeTab(db); await settle(); db.failSet=p=>p.startsWith("ledger_chunks/"); add(T,"n1"); await T.drain(); const db2=makeDb(), U=makeTab(db2); await settle(); add(U,"n1"); await U.drain(); return {old:T.el("ledgerKept").textContent,first:U.el("ledgerKept").textContent}; };
// two tabs of one browser: U's text holds X, T logs Y of the same position and the browser refuses T's ledger, then every key; then T is closed
S.tabtwin=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); const U=makeTab(db); share(T,U); await settle(); db.clock.now+=1000; U.edit(L=>L.calls.push(twin("X","2026-11-09"))); await U.drain(); db.clock.now+=60000; T.ls.fail=k=>k===KEY; T.edit(L=>L.calls.push(twin("Y","2026-11-08"))); await T.drain(); const view=ids(T.ev("loadLedger()")); T.ls.fail=()=>true; db.clock.now+=60000; const r0=T.calls.renderLedger; add(T,"n2"); await T.drain(); return {view,drawn:T.calls.renderLedger-r0,note:T.note(),held:await held(db)}; };
// one browser: C opens over A's unsent edit; A logs x1 with its claim key while C saves, and is closed while it waits for C's lease; another device saves twice
S.flagclose=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const c=nap(), A=makeTab(db); await settle(); add(A,"a1"); const C=makeTab(hooked(db,{beforeSwitch:c.wait}),{local:Object.fromEntries(A.store)}); share(A,C); c.armed=true; await settle(); const asleep=!c.armed; db.clock.now+=1000; A.edit(L=>{ L.calls.push(call("x1")); L.meta.auto_claims.push("kx"); }); await A.fireTimers(); c.wake(); await settle(); for(const f of A.winL.pagehide) f(); await settle();
  const left=Object.fromEntries(A.store), O=makeTab(db); for(const n of ["o1","o2"]){ db.clock.now+=60000; await settle(); add(O,n); await O.drain(); } db.clock.now+=60000; const R=makeTab(db,{local:left}); await settle(); await R.drain(); return {asleep,held:await held(db),aside:!!setAside(R)}; };
// a page left open: another device dismisses the fall and saves, and its save fifteen days later drops it; then the open page saves
S.dismissedback=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); db.clock.now+=60000; const D=makeTab(db); await settle(); await dismiss(D); add(D,"d1"); await D.drain(); const at=!!head(db).warnings[0].dismissed_at; db.clock.now+=15*DAY; add(D,"d2"); await D.drain(); const gone=head(db).warnings.length; add(D,"d3"); await D.drain(); db.clock.now+=60000; add(T,"t1"); await T.drain(); return {at,gone,falls:head(db).warnings.length,hidden:tab(T).hidden}; };
// two sets come due and the store refuses to delete one, with an answer: the other goes at that same save
S.onerefused=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let no=null; const T=makeTab(hooked(db,{beforeDelete:async p=>{ if(p===no) throw down("permission_denied"); }})); await settle(); for(const n of ["n1","n2"]){ db.clock.now+=60000; add(T,n); await T.drain(); } const k=head(db).kept; no=chunkId(k[0],0); db.clock.now+=15*DAY; add(T,"n3"); await T.drain(); return {left:k.map(x=>db.docs.has(chunkId(x,0))),note:/1 chunk set\(s\) more than 14 days old deleted · 1 old chunk\(s\) not deleted/.test(T.note())}; };
// a machine that sleeps between a save's chunks and its last look at the header: for forty minutes, two hours, sixteen days (another device saves twice meanwhile)
S.sleptsave=async()=>{ const o={}; for(const [k,ms] of [["40m",2400000],["2h",7200000],["16d",16*DAY]]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let n=-1, wake=null; const A=makeTab(hooked(db,{get:async(p,d)=>{ if(p==="cockpit/ledger"&&n>=0&&n--===0){ const v=await d.get(); await new Promise(r=>wake=r); return v; } }})), B=makeTab(db); await settle(); n=1; add(A,"a1"); await A.fireTimers(); const asleep=!!wake; if(k==="16d"){ db.clock.now+=11000; add(B,"b1"); await B.drain(); } db.clock.now+=ms; if(k==="16d"){ add(B,"b2"); await B.drain(); } wake(); await settle(); await A.drain(); const slept=(await held(db)).calls, min=Math.round((db.clock.now-Date.parse(head(db).saved_at))/60000); db.clock.now+=60000; add(A,"a2"); await A.drain(); const N=makeTab(db); await settle(); o[k]={asleep,min,slept,held:(await held(db)).calls,reads:!/could not/.test(N.note())}; } return o; };
// two tabs of one browser save within one millisecond: the later write is the browser's
S.sametick=async()=>{ const db=makeDb(), pick=x=>({sport:"nfl",date:"2026-11-09",home:"h",away:"a",pick:x}); seeded(db,15,["s1"],["f1"],{system_picks:[pick("HOME")]}); const A=makeTab(db), B=makeTab(db); share(A,B); await settle(); A.edit(L=>{ L.calls.push(call("a1")); L.calls[0].market_p=0.51; }); B.edit(L=>{ L.system_picks[0].pick="AWAY"; L.calls[0].market_p=0.61; }); const of=L=>[L.system_picks[0].pick,L.calls.find(c=>c.id==="s1").market_p], tie=JSON.parse(A.ev("ledgerMine")).updated_at===A.local().updated_at, seen=[of(A.ev("loadLedger()")),of(B.ev("loadLedger()"))]; await A.drain(); await B.drain(); const r=await readStore(db); return {tie,seen,held:of(r.L),calls:ids(r.L)}; };
// ... but not where the browser refused this page's text: then the browser's is no later one
S.sametickfull=async()=>{ const o={}; for(const how of ["pick","grade"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"],{system_picks:[{sport:"nfl",date:"2026-11-09",home:"h",away:"a",pick:"HOME"}]}); const A=makeTab(db), B=makeTab(db); share(A,B); await settle(); if(how==="pick") B.edit(L=>{ L.system_picks[0].pick="AWAY"; }); A.ls.fail=()=>true; A.edit(L=>{ if(how==="pick") L.system_picks[0].pick="DRAW"; else L.calls[0].market_p=0.51; }); if(how==="grade") B.edit(L=>{ L.calls[0].status="graded"; L.calls[0].result="W"; }); const of=L=>[L.system_picks[0].pick,L.calls[0].result||null], seen=of(A.ev("loadLedger()")); await A.drain(); if(how==="grade") await B.drain(); o[how]={seen,held:of((await readStore(db)).L)}; } return o; };
// a press while the store is still loading, and no edit after it
S.pressloading=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); const c=nap(); c.armed=true; const R=makeTab(hooked(db,{get:async p=>{ if(p.startsWith("ledger_chunks/")) await c.wait(); }})); await settle(); const state=R.ev("ledgerStoreState"), shown=!tab(R).hidden, s0=switches(db); await dismiss(R); c.wake(); await settle(); await R.drain(); for(const f of R.winL.pagehide) f(); await settle(); const R2=makeTab(db,{local:Object.fromEntries(R.store)}); await settle(); await R2.drain(); const D=makeTab(db); await settle(); return {state,shown,hidden:tab(R).hidden,saves:switches(db)-s0,head:head(db).warnings.map(f=>!!f.dismissed_at),otherStillShows:!tab(D).hidden}; };
// a press while a save is on its way (its header out already), and the page closed there: this browser still knows it
S.presslate=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); let on=false, go=null; const T=makeTab(hooked(db,{beforeSwitch:async()=>{ if(go) await new Promise(()=>{}); },get:async p=>{ if(on&&p.endsWith("/lists/last")){ on=false; await new Promise(r=>go=r); } }})); await settle(); T.edit(()=>{}); await T.drain(); on=true; add(T,"n1"); await T.fireTimers(); await dismiss(T); go(); await settle(); const h=head(db).warnings.map(f=>!!f.dismissed_at), R=makeTab(db,{local:Object.fromEntries(T.store)}); await settle(); return {h,hidden:tab(R).hidden}; };
// a press on Dismiss, and no edit after it
S.pressalone=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); const s0=switches(db); await dismiss(T); await T.drain(); const D=makeTab(db); await settle(); return {saves:switches(db)-s0,head:head(db).warnings.map(f=>!!f.dismissed_at),other:tab(D).hidden}; };
// a fall dismissed and dropped; then a header from before that (a stalled device, or put back by hand) carries it again, standing
S.goneback=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); const w=head(db).warnings; await dismiss(T); db.clock.now+=15*DAY; add(T,"n1"); await T.drain(); const h=head(db), G=makeTab(db); await settle(); db.docs.set("cockpit/ledger",Object.assign({},h,{warnings:w,gone:[]})); add(G,"g1"); await G.drain(); const other=[head(db).warnings.length,tab(G).hidden]; db.docs.set("cockpit/ledger",Object.assign({},head(db),{warnings:w,gone:[]})); add(T,"n2"); await T.drain(); return {other,had:[w.length,h.warnings.length,h.gone.length],now:[head(db).warnings.length,head(db).gone.length],hidden:tab(T).hidden}; };
// a warning and a stalled device whose header, older than it, lands over it: dismissed on the open tab meanwhile, or by nobody and the tab saves `days` later
S.dismissedlate=async()=>{ const o={}; for(const [k,days] of [["dismissed",0.001],["standing",1],["standing",15]]){ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const T=makeTab(db); await settle(); if(k==="dismissed"){ T.edit(()=>{}); await T.drain(); db.clock.now+=60000; } const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait,afterSwitch:()=>new Promise(()=>{})})); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000;
  if(k==="dismissed") await dismiss(T); if(k==="dismissed") add(T,"n1"); else T.edit(()=>{}); await T.drain(); a.wake(); await settle(); const over=head(db).warnings.filter(f=>f.dismissed_at).length; db.clock.now+=days*DAY; add(T,"t1"); await T.drain(); o[k+" "+days]={over,falls:head(db).warnings.map(f=>!!f.dismissed_at),hidden:tab(T).hidden}; } return o; };
// the unread line stands while the browser's answer changes: it took the first edit and refuses the second, or the other way round
S.unreadwords=async()=>{ const o={}; for(const k of ["refused","taken"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let bad=false; const T=makeTab(hooked(db,{get:async()=>{ if(bad) throw down(); }})); await settle(); bad=true; T.ls.fail=k==="taken"?()=>true:null; add(T,"n1"); await T.drain(); bad=false; T.ls.fail=k==="refused"?()=>true:null; db.leases.set("cockpit/ledger",{holder:"other",exp:db.clock.now+3600000}); add(T,"n2"); await T.drain(); o[k]={note:T.note(),browser:ids(T.local())}; } return o; };
// an edit the browser first refuses and then takes inside the save itself; the store refuses that save and the page is killed; another device saves twice
S.takenlate=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); let left=1; T.ls.fail=k=>k===KEY&&left-->0; T.edit(L=>{ L.calls.push(call("n1")); L.meta.auto_claims.push("k3"); }); db.failSet=p=>p.startsWith("ledger_chunks/"); await T.fireTimers(); const files=Object.fromEntries(T.store); db.failSet=null; const O=makeTab(db); await settle(); for(const n of ["o1","o2"]){ db.clock.now+=60000; add(O,n); await O.drain(); } db.clock.now+=60000; const R=makeTab(db,{local:files}); await settle(); await R.drain(); return {held:await held(db),aside:!!setAside(R)}; };
// a closed page's unsaved change to a record, which wins or loses against another device's: the next page tells it, once, though its first try finds the store busy
S.closedover=async()=>{ const o={}; for(const how of ["loses","wins"]) for(const busy of [false,true]){ const db=makeDb(); seeded(db,15,[call("s1",{market_p:0.5,updated_at:"2026-11-09T09:00:00.000Z"})],["f1"]); const A=makeTab(db), B=makeTab(db); await settle(); const set=(T,p)=>T.edit(L=>{ L.calls[0].market_p=p; }); db.clock.now+=60000; if(how==="loses") set(A,0.41); else set(B,0.45); db.clock.now+=60000; if(how==="loses") set(B,0.45); else set(A,0.41); await B.drain(); const files=Object.fromEntries(A.store); db.clock.now+=60000;
  if(busy) db.leases.set("cockpit/ledger",{holder:"other",exp:db.clock.now+3600000}); const Z=makeTab(db,{local:files}), N=[]; { const e=Z.el("ledgerStoreNote"); let v=e.textContent; Object.defineProperty(e,"textContent",{get:()=>v,set:x=>{ v=x; N.push(x); }}); } await settle(); await Z.drain(); if(busy){ db.clock.now+=3600001; add(Z,"z1"); await Z.drain(); } o[how+(busy?" busy":"")]={p:(await readStore(db)).L.calls.find(c=>c.id==="s1").market_p,told:N.filter(x=>x.includes("1 differing version(s) decided by the newer updated_at")).length}; } return o; };
// U's call X is in the browser's copy alone; T, refused, logs the same position; then the browser takes T's saves again and T's text goes over U's
S.tabover=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); const U=makeTab(db); share(T,U); await settle(); db.clock.now+=60000; U.edit(L=>L.calls.push(twin("X","2026-11-09"))); T.ls.fail=k=>k===KEY; db.clock.now+=60000; T.edit(L=>L.calls.push(twin("Y","2026-11-08"))); await T.drain(); const note=T.note(); T.ls.fail=null; add(T,"t2"); await T.drain(); return {aside:(setAside(T)||{calls:[]}).calls.map(c=>c.id),note,held:await held(db)}; };
// a save that sets a call aside, and an edit made while it is under way: the next save's note follows at once, whether the first one stands or fails
S.toldagain=async()=>{ const o={}; for(const how of ["saved","failed"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let bad=false; const O=makeTab(db), a=nap(), T=makeTab(hooked(db,{beforeSwitch:async()=>{ await a.wait(); if(bad){ bad=false; throw down("resource_exhausted"); } }})); await settle(); O.edit(L=>L.calls.push(twin("A","2026-11-08"))); await O.drain(); db.clock.now+=60000; T.edit(L=>L.calls.push(twin("B","2026-11-09"))); a.armed=true; bad=how==="failed"; await T.fireTimers(); const asleep=!a.armed; add(T,"n1"); await T.fireTimers(); a.wake(); await settle(); const at=T.note(); await T.drain(); o[how]={asleep:asleep&&!bad,at,note:T.note(),held:await held(db)}; } return o; };
// the load's merge sets one call aside; another device saves before the load's own write, and the write's merge sets a second aside
S.asidetwice=async()=>{ const pos=(id,g,ld)=>call(id,{game:g+" away @ "+g+" home",home:g+" home",away:g+" away",log_date:ld}), db=makeDb(); seeded(db,15,["s1",pos("P8","P","2026-11-08")],["f1"]); const O=makeTab(db); await settle(); let arm=true; const D=Object.assign({},db,{doc:p=>{ const d=db.doc(p); return Object.assign({},d,{acquire:async a=>{ if(arm){ arm=false; O.edit(L=>L.calls.push(pos("Q8","Q","2026-11-08"))); await O.fireTimers(); db.clock.now+=11000; } return d.acquire(a); }}); }});
  const T=makeTab(D,{local:{[KEY]:JSON.stringify(book(["s1",pos("P9","P","2026-11-09"),pos("Q9","Q","2026-11-09")],["f1"],{rev:22}))}}); for(let i=0;i<6;i++) await settle(); await T.drain(); await settle(); return {note:T.note(),held:await held(db)}; };
// an import over a call whose stored stamp is ahead of this clock (a device's clock was put right, or runs behind): the import stands after the save's merge
S.importbehind=async()=>{ const db=makeDb(); seeded(db,15,[call("s1",{updated_at:"2026-11-09T12:05:00.000Z"})],["f1"]); const T=makeTab(db); await settle(); T.ev(IMPORT); T.ctx.__inc={calls:[call("s1",{updated_at:"2026-11-09T12:01:00.000Z",fill_price:0.47})]}; await T.ev("importLedgerDoc(__inc)"); const r=T.el("ledgerNote").textContent; await T.drain(); const c=(await readStore(db)).L.calls[0]; return {r,fill:c.fill_price||null,later:c.updated_at>"2026-11-09T12:05:00.000Z",local:T.local().calls[0].fill_price||null}; };
// a view with no store whose browser refuses the ledger: the line says that nothing holds the edit, and stops saying so once the browser takes it
S.nostorefull=async()=>{ const T=makeTab(null,{lsFail:()=>true,clock:{now:Date.parse("2026-11-09T12:00:00Z")}}); await settle(); const boot=T.note(); add(T,"n1"); const full=T.note(); T.ls.fail=null; add(T,"n2"); return {boot,full,then:T.note(),local:ids(T.local())}; };
"""


def runner(tmp_path_factory, scenarios):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    d = tmp_path_factory.mktemp("cockpit834")
    now = base._page_code()
    a, b = now.index("let dbNS=null, ledgerStoreState"), now.index("ledgerStoreBoot();\n") + len("ledgerStoreBoot();\n")
    (d / "after.js").write_text(now, encoding="utf-8")
    (d / "before.js").write_text(now[:a] + BEFORE.read_text(encoding="utf-8") + now[b:], encoding="utf-8")
    lib, rest = base.HARNESS.split("const S = {};")
    tail = rest[rest.rindex("(async()=>{ const out = await S[SCEN]()"):]
    # the Kalshi CSV control's own listener, as the page has it and as it was (it read the ledger before it waited)
    html = base._html()
    csv = html[html.index('$("kalshiCsvFile").addEventListener("change"'):]
    csv = csv[:csv.index("\n});") + 4]
    was = csv
    for new, old in (("const t=await f.text(); await ledgerAct(\"ledgerNote\",\"Kalshi CSV import\",()=>{ const L=loadLedger(), r=",
                      "const L=loadLedger(), t=await f.text(); { const r="),
                     ("},\"Choose the file again\");\n", "}\n")):
        assert was.count(new) == 1
        was = was.replace(new, old)
    imports = "\n".join(base._fn(html, n) for n in ("pushedLeg", "movedLeg", "upsertCalls", "importLedgerDoc", "importApply"))
    for page, control in (("after", csv), ("before", was)):
        (d / f"harness_{page}.js").write_text(f"const CSV_CONTROL={json.dumps(control)}, IMPORT={json.dumps(imports)};\n" + lib + scenarios + tail,
                                              encoding="utf-8")

    def _run(scen, page="after"):
        r = subprocess.run([node, str(d / f"harness_{page}.js"), str(d / f"{page}.js"), scen], capture_output=True,
                           text=True, timeout=120, env={**os.environ, "TZ": "UTC", "LC_ALL": "en_US.UTF-8"})
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return _run


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return runner(tmp_path_factory, SCENARIOS)


def _keeps(o, calls, fills=("f1",), claims=("k1", "k2")):
    assert o == {"calls": sorted(calls), "fills": sorted(fills), "claims": list(claims)}


# ---- (g): each path of #1399 the PR shuts, before and after ----

def test_a1_the_browsers_copy_removed_while_the_page_is_open(run):
    assert run("A1", "before")["held"] == {"calls": ["n1"], "fills": [], "claims": []}
    _keeps(run("A1")["held"], ["n1", "s1", "s2"])


def test_a2_a_browser_that_refuses_every_write_when_the_store_loads(run):
    old, new = run("A2", "before"), run("A2")
    assert old["none"] == {"calls": ["n1"], "fills": [], "claims": []}
    assert old["older"]["calls"] == ["n1", "s1"] and old["older"]["fills"] == []
    _keeps(new["none"], ["n1", "s1", "s2"])
    _keeps(new["older"], ["n1", "s1", "s2"])
    assert new["none_shown"] == new["older_shown"] == ["s1", "s2"]             # what the tab and the Export read before any edit


def test_a3_the_browsers_storage_fills_up_during_a_sitting(run):
    assert run("A3", "before")["held"]["calls"] == ["n1", "n3", "s1"]          # n2, saved the save before, is gone
    _keeps(run("A3")["held"], ["n1", "n2", "n3", "s1"])


def test_a4_a_file_picked_before_another_save_and_read_after_it(run):
    old = run("A4", "before")["held"]
    assert old["calls"] == ["s1"] and old["fills"] == ["csv1", "f1"]           # n1 and the other device's u1 are gone
    _keeps(run("A4")["held"], ["n1", "s1", "u1"], ["csv1", "f1"])


def test_a5_a_stored_record_the_page_cannot_read(run):
    old, new = run("A5", "before"), run("A5")
    assert old["calls"] == ["n1"] and not old["same"]
    assert new["calls"] == ["s1", "s2"] and new["same"] and new["local"] == ["n1"]
    assert "NOT SAVED" in new["note"] and "nothing was sent to it" in new["note"]


def test_a6_a_hand_edit_that_keeps_the_headers_rev_and_writer(run):
    assert run("A6", "before")["held"]["calls"] == ["n1", "n2", "s1"]
    _keeps(run("A6")["held"], ["hand", "n1", "n2", "s1"])


def test_a7_another_copy_of_the_page_with_its_own_store_in_the_same_browser(run):
    old = run("A7", "before")["held"]
    assert old["calls"] == ["n1", "o1"] and old["fills"] == []
    _keeps(run("A7")["held"], ["n1", "o1", "s1", "s2"])                        # nothing goes; the other store's record comes in


def test_b4_no_header_but_chunk_sets_left_is_not_an_empty_store(run):
    old, new = run("B4", "before"), run("B4")
    assert old["empty"]["header"] == 1 and old["empty"]["held"]["calls"] == ["n1"]
    assert old["copy"]["header"] == 5 and old["copy"]["held"]["calls"] == ["n1", "s1"]     # the load alone wrote it up
    for k, local in (("empty", ["n1"]), ("copy", ["n1", "s1"])):
        o = new[k]
        assert o["header"] is None and o["chunks"] == ["15|"] and o["local"] == local, k
        for note in (o["boot"], o["note"]):
            assert "no header but still holds chunk sets" in note and "nothing was sent to it" in note, k


def test_an_empty_store_still_takes_the_browsers_copy_and_a_first_call(run):
    o = run("empty")
    _keeps(o["a"]["held"], ["s1"])
    assert "migrated" in o["a"]["note"] and "calls 0 → 1 · fills 0 → 1 · claim keys 0 → 2" in o["a"]["note"]
    assert o["a"]["head"]["kept"] == [] and o["a"]["head"]["before"] == {"rev": None, "calls": 0, "fills": 0, "claims": 0}
    assert "empty; the first logged call or import saves to it" in o["boot"] and o["b"]["calls"] == ["n1"]


def test_c_a_store_that_does_not_read_whole_is_written_over_by_nothing(run):
    old, new = run("C", "before"), run("C")
    assert not old["same"] and old["rev"] == 17 and old["local"] == ["n1", "n2"]
    assert new["same"] and new["chunks"] == ["15|"] and new["local"] == ["n1", "n2"] and new["pending"]
    for k in ("boot", "n1", "n2"):
        assert "the store could not be read whole (chunk 1 of 2 missing): nothing was sent to it, and this browser keeps its copy" in new[k], k


def test_c_one_bad_answer_at_one_save(run):
    old, new = run("Conce", "before"), run("Conce")
    assert old["held"]["calls"] == ["n1", "n2", "s1"]                          # the other device's o1 is gone for good
    _keeps(new["mid"]["held"], ["o1", "s1"])
    assert "NOT SAVED" in new["mid"]["note"]
    _keeps(new["held"], ["n1", "n2", "o1", "s1"])
    assert "could not be read whole" not in new["note"]                        # it stays until a save goes through, and no longer


def test_d1_a_replaced_set_is_kept_and_the_tab_counts_it(run):
    old, new = run("D1", "before"), run("D1")
    assert len(old["chunks"]) == 1
    h = new["head"]
    assert [k["rev"] for k in h["kept"]] == [15, 17] and new["chunks"] == ["15|", f"17|{h['kept'][1]['writer']}", f"19|{h['writer']}"]
    assert new["tab"]["kept"] == "Earlier saves kept in the store: 2, the oldest from 11/9/2026, 10:00:00 AM. A replaced save stays 14 days."


def test_d2_the_look_after_the_switch_answered_with_the_header_before_it(run):
    old, new = run("D2", "before"), run("D2")
    assert old["a"] == {"rev": 16, "missing": 0} and old["held"] == {"calls": ["o1"], "fills": [], "claims": []}
    _keeps(new["a"], ["n1", "s1", "s2"])
    _keeps(new["held"], ["n1", "o1", "s1", "s2"])


def test_e2_the_sweep_never_reaches_a_set_after_a_failed_read(run):
    old, new = run("E2", "before"), run("E2")
    assert not old["left"] and "left in place" in old["note"]
    assert new["left"] and new["header"]


def test_e3_a_tab_asleep_in_the_middle_of_a_save(run):
    old, new = run("E3", "before"), run("E3")
    assert old["after"]["calls"] == ["o1"] and old["before"]["calls"] == ["o1"]
    _keeps(new["after"], ["a1", "o1", "s1", "x1"], [])                         # the second form needs the look: the next file


def test_a1_a3_an_edit_not_yet_sent_when_the_browsers_copy_is_gone_or_refused(run):
    assert run("A1soon", "before")["held"]["calls"] == []
    _keeps(run("A1soon")["held"], ["n1", "s1"])
    old, new = run("A3soon", "before"), run("A3soon")
    assert old["held"]["calls"] == ["n2", "s1"] and old["now"] == ["s1"]       # n1, logged a moment earlier, is gone
    _keeps(new["held"], ["n1", "n2", "s1"])
    assert new["now"] == ["n1", "n2", "s1"]                                     # what the Export and the views read
    assert run("A3unread", "before")["held"]["calls"] == ["n3", "s1"]
    o = run("A3unread")
    _keeps(o["held"], ["n1", "n2", "n3", "s1"])
    assert o["now"] == ["n1", "n2", "s1"] and "only this open page holds the last edits, so do not close it" in o["note"]
    o = run("A3tabs")                                                           # what another tab saved is not left out for it
    assert o["now"] == ["s1", "t1", "t2", "u1"]
    _keeps(o["held"], ["s1", "t1", "t2", "u1"])


def test_a1_a_page_that_has_saved_nothing_yet_keeps_what_it_opened_with(run):
    assert run("A1early", "before")["loading"]["calls"] == ["n1", "s1"]        # x1, on the screen a moment earlier, is gone
    o = run("A1early")
    _keeps(o["loading"], ["n1", "s1", "x1"], ["f1", "fx"])
    _keeps(o["unread"], ["n1", "n2", "s1", "x1"], ["f1", "fx"])
    _keeps(o["nostore"], ["n1", "s1", "x1"], ["f1", "fx"])


def test_a3_a_browsers_older_copy_is_not_merged_back_at_every_read(run):
    """It would bring a collapsed call back each time, and once the set-aside is refused too, stop every later save."""
    o = run("refusedtwin")
    assert o["view"] == ["Y", "n1", "s1"] and o["drawn"] == 0 and "SET-ASIDE FAILED" not in o["note"]
    _keeps(o["held"], ["Y", "n1", "n2", "n3", "s1"])


def test_a2_the_older_copys_record_set_aside_at_the_load_stays_aside(run):
    o = run("nearfull")
    assert "1 record(s) of this browser's older copy (rev 9 ≤ 15) the store's ledger does not hold were set aside in the store" in o["note"]
    assert o["view"] == ["s1", "s2"]
    _keeps(o["held"], ["n1", "s1", "s2"])


def test_a_two_tabs_of_one_browser_show_what_the_other_collapsed_once(run):
    o = run("twotabs")
    assert o["view"] == ["Y", "s1"] and o["pick"] == o["after"] == "AWAY"
    assert o["note"].count("between this tab and another of this browser") == 1     # an edit starts from the view: never a silent drop
    _keeps(o["held"], ["Y", "n1", "s1"])


def test_a4_the_csv_control_reads_the_ledger_after_the_file(run):
    assert run("A4csv", "before")["held"]["calls"] == ["s1"]
    _keeps(run("A4csv")["held"], ["n1", "s1"], ["csv1", "f1"])


# ---- (a) ----

def test_a_an_edit_on_a_clock_behind_the_records_stamp_still_stands(run):
    """Every save merges now, so without the stamp's rule the stored version, stamped five minutes ahead, would win."""
    assert run("clock") == {"ahead": {"p": 0.6, "at": "2026-11-09T12:05:00.001Z"}, "equal": {"p": 0.6, "at": "2026-11-09T12:00:00.001Z"}}


def test_a_the_first_edit_after_a_load_stamps_only_what_it_changed(run):
    assert run("older") == {"s1": "graded", "s2": 0.6}                          # another device graded s1 meanwhile


def test_a_an_ordinary_save_moves_the_rev_by_two_and_redraws_nothing(run):
    o = run("quiet")
    assert o["a"]["rev"] == 17 and o["a"]["drawn"] == 0 and "merged with" not in o["a"]["note"]
    assert "merged with the store's rev 17 by id: 1 call(s)" in o["b"]["note"] and o["b"]["drawn"] == 2


def test_a_an_edit_made_while_a_save_waits_is_saved_after_it(run):
    for at, o in run("meanwhile").items():
        assert o["asleep"] and o["local"] == ["n1", "n2", "s1"], at
        _keeps(o["held"], ["n1", "n2", "s1"])


def test_a_an_edit_made_while_the_store_loads_is_merged_by_the_next_page_and_not_set_aside(run):
    o = run("early")
    _keeps(o["failed"]["held"], ["q1", "s1"])
    assert "nothing was sent to it" in o["failed"]["note"]
    assert "this browser's copy stands · 1 edit(s) kept in this browser" in o["failed"]["note"]
    _keeps(o["nostore"]["held"], ["o1", "o2", "q1", "s1"], claims=("k1", "k2", "kq"))
    assert not o["failed"]["aside"] and not o["nostore"]["aside"]


def test_a_an_edit_the_browser_ended_before_its_save_is_merged_by_the_next_page(run):
    o = run("ended")
    _keeps(o["held"], ["o1", "o2", "q1", "s1"])
    assert not o["aside"]


def test_d_a_dismissal_pressed_while_a_save_is_under_way_holds(run):
    assert run("pressed") == {"asleep": True, "b": True, "c": True, "r": True, "d": True, "at": True}      # r: the page closed and opened again before its next save


def test_a_a_version_this_pages_later_stamp_overruled_is_told_once(run):
    o = run("overruled")
    assert o["p"] == 0.61 and "1 differing version(s) decided by the newer updated_at" in o["a"]
    assert "differing" not in o["b"]                                            # this page's own rev, edited again


# ---- (b) ----

def test_b_one_answer_from_a_saved_copy_is_enough_to_send_nothing(run):
    o = run("cachehead")                                                        # the header's alone, though the older set reads whole
    assert o["same"] and "did not confirm its answer" in o["note"]
    _keeps(o["held"], ["o1", "s1"])
    o = run("cacheless")                                                        # no header, and "no chunk sets" from a saved copy
    assert o["header"] is None and "did not confirm its answer" in o["note"]


def test_b_a_text_that_is_no_ledger_and_a_runtime_that_reads_no_collection(run):
    for k, o in run("noledger").items():
        assert (o["rev"], o["chunks"], o["local"]) == (15, ["15|"], ["n1"]), k
        assert "rev 15 does not read as a ledger" in o["note"] and "nothing was sent to it" in o["note"], k
    o = run("nocollection")
    assert o["headless"]["rev"] is None and "cannot say whether chunk sets are left in it" in o["headless"]["note"]
    assert o["whole"]["rev"] == 17


def test_b_a_store_that_does_not_answer_the_lease_and_one_passing_refusal(run):
    o = run("down")
    lease = "did not give this page its lease, by which one page writes at a time (no answer): nothing was sent to it"   # 843 item 2(e)
    assert lease in o["a"]["note"] and "could not be read whole" not in o["a"]["note"] and o["a"]["pending"]
    _keeps(o["held"], ["n1", "s1"])
    assert "could not be read whole" not in o["note"]
    o = run("passing")                                                          # `unavailable`: "retry once after a short randomized delay"
    _keeps(o["held"], ["n1", "s1"])
    assert "NOT SAVED" not in o["note"]


def test_b_a_switch_whose_answer_is_lost_is_read_back_and_never_guessed(run):
    o = run("landed")
    assert o["answer"]["a"]["note"].startswith("store: the private store (owner only), saved") and not o["answer"]["a"]["mark"]
    assert "NOT CONFIRMED" in o["both"]["a"]["note"] and o["both"]["a"]["mark"]
    for k in o:
        _keeps(o[k]["held"], ["n1", "n2", "s1"])


def test_b_a_switch_the_store_refuses_gives_its_own_reason(run):
    o = run("refused")
    assert len(o) == 6
    for code in o:
        assert o[code]["note"].startswith("store: NOT CONFIRMED" if code == "unavailable" else f"store: SAVE FAILED ({code})"), code
        _keeps(o[code]["held"], ["n1", "n2", "s1"])


def test_b_no_note_says_the_browser_holds_an_edit_it_refused(run):
    only = "this browser refused the copy too: only this open page holds the last edits, so do not close it"
    for k, o in run("refusedwords").items():
        assert o["browser"] == ["s1"] and only in o["note"] and "copy stands" not in o["note"], k
    _keeps(run("refusedwords")["failed"]["closed"], ["n1", "s1"])              # the closing page tries once more
    for k, o in run("loadwords").items():
        assert o["browser"] is None and "q1" in o["page"] and only in o["note"], k
        assert "copy stands" not in o["note"] and "kept in this browser" not in o["note"], k


def test_b_the_next_page_does_not_call_an_edit_merged_that_the_browser_refused(run):
    o = run("refusedflag")
    assert "unsaved edit(s)" not in o["one"]["note"]
    _keeps(o["one"]["held"], ["o1", "s1"])                                      # e1 was in the closed page alone
    assert "merged this browser's unsaved edit(s) and saved" in o["two"]["note"]
    _keeps(o["two"]["held"], ["e0", "o1", "s1"])


def test_b_the_line_keeps_the_time_of_the_read_that_failed(run):
    o = run("staysdated")
    line = "⚠ 12:00:01 PM: the store could not be read whole (no answer)"
    assert line in o["a"] and line in o["b"] and "header changed under this write" in o["b"]


def test_b_an_answer_from_a_copy_the_browser_saved_earlier_is_no_answer(run):
    o = run("cache")
    _keeps(o["passing"]["mid"]["held"], ["n1", "s1"])
    _keeps(o["lasting"]["mid"]["held"], ["s1"])
    assert "the store did not confirm its answer: it may be a copy this browser saved earlier" in o["lasting"]["mid"]["note"]
    _keeps(o["lasting"]["held"], ["n1", "n2", "s1"])


def test_b_the_line_stays_until_a_save_goes_through(run):
    o = run("stays")
    line = "the store could not be read whole (no answer): nothing was sent to it, and this browser keeps its copy"
    assert line in o["a"] and line in o["b"] and "another tab holds the store" in o["b"] and "could not be read whole" not in o["c"]
    _keeps(o["held"], ["n1", "n2", "n3", "s1"])


# ---- (c) ----

def test_c_fourteen_days_by_its_own_save_time_and_none_younger_goes(run):
    o = run("keep")
    by = {x["d"]: x for x in o["o"]}
    # rev 15 was saved 20 days before it was replaced (day 0): it stays 14 days from there, then goes
    assert [k[0] for k in by[0]["kept"]] == [15] and [k[0] for k in by[13]["kept"]] == [15, 17, 19]
    assert [k[0] for k in by[14.5]["kept"]] == [17, 19, 21] and [k[0] for k in by[20]["kept"]] == [19, 21, 23]
    assert [k[0] for k in by[40]["kept"]] == [25]                              # after a pause, the save replaced now
    for x in o["o"]:
        assert x["sets"] == len(x["kept"]) + 1, x["d"]
        assert f"Earlier saves kept in the store: {len(x['kept'])}, the oldest from" in x["line"], x["d"]
    assert "chunk set(s) more than 14 days old deleted" not in by[13]["note"]
    assert "1 chunk set(s) more than 14 days old deleted" in by[14.5]["note"] and "3 chunk set(s)" in by[40]["note"]
    assert len(o["held"]["calls"]) == 7


def test_c_a_set_whose_save_time_does_not_read_is_never_due(run):
    assert run("nodate") == {"there": True, "kept": [15, 17, 19]}


def test_c_a_kept_set_reads_whole_by_the_headers_entry(run):
    a, b = run("keptreads")
    for x, n in ((a, 1), (b, 2)):
        assert (x["k"]["calls"], x["k"]["fills"], x["k"]["claims"]) == (n, 1, 2) == tuple(len(x["names"][k]) for k in ("calls", "fills", "claims"))
    assert a["names"]["calls"] == ["s1"] and b["names"]["calls"] == ["n1", "s1"]


def test_c_a_full_store_deletes_nothing_young_and_makes_room_with_what_is_due(run):
    o = run("quota")
    assert o["young"]["gone"] == [] and o["young"]["held"]["calls"] == ["n1", "n2", "s1"]
    assert "SAVE FAILED (quota_exceeded)" in o["young"]["note"]
    assert o["due"]["gone"] == ["15|"] and o["due"]["held"]["calls"] == ["n1", "n2", "n3", "s1"]


def test_c_the_tab_counts_every_set_in_the_store_a_due_one_too(run):
    o = run("pause")
    assert o["line"].startswith("Earlier saves kept in the store: 2,") and (o["sets"], o["kept"]) == (3, 2)


def test_c_a_due_set_whose_delete_failed_goes_with_the_next_save(run):
    for k, o in run("stuck").items():                                           # a browser that refuses its journal too
        assert "15|" in o["a"]["sets"] and "1 old chunk(s) not deleted (this browser tries again at its next save)" in o["a"]["note"], k
        assert "15|" not in o["b"]["sets"] and "1 chunk set(s) more than 14 days old deleted" in o["b"]["note"], k


def test_c_a_journalled_set_the_header_keeps_is_not_swept(run):
    o = run("journalled")
    assert o["kept"][0] in o["sets"] and len(o["sets"]) == 2 and o["line"].startswith("Earlier saves kept in the store: 1,")


def test_c_a_lost_writes_chunks_stay_until_they_are_due(run):
    o = run("lostwrite")
    assert "header changed under this write" in o["note"] and len(o["lost"]) == 1 and o["lost"][0] in o["mid"]
    assert o["unnamed"] == []
    _keeps(o["held"], ["n1", "n2", "n3", "r1", "s1"])


def test_c_the_line_after_a_save_of_the_build_before_and_no_set_listed_twice(run):
    o = run("oldheadline")
    assert o["first"] == "Earlier saves kept in the store: its last save does not say (an earlier build of this page wrote it)."
    assert o["then"].startswith("Earlier saves kept in the store: 1,")
    o = run("listedonce")
    assert len(o["kept"]) == len(set(o["kept"]))
    _keeps(o["held"], ["n1", "n2", "n3", "s1"])


def test_the_page_deletes_a_chunk_in_one_place_and_has_no_control_that_puts_a_set_back():
    html = base._html()
    assert html.count(".delete()") == 1 and ".delete()" in base._fn(html, "ledgerSweep")
    assert html.count("LEDGER_KEEP=14*24*60*60*1000") == 1
    view = html[html.index('<div id="ledgerView"'):html.index('<div id="realized">')]
    assert "restore" not in view.lower() and "put back" not in view.lower()


# ---- (d) ----

def test_d_every_saves_note_and_header_give_the_counts_before_and_after(run):
    o = run("D1")
    assert "calls 2 → 3 · fills 1 → 1 · claim keys 2 → 2" in o["tab"]["note"]
    h = o["head"]
    assert (h["calls"], h["fills"], h["claims"]) == (3, 1, 2) and h["before"] == {"rev": 17, "calls": 2, "fills": 1, "claims": 2}
    assert o["tab"]["hidden"] and h["warnings"] == [] and h["found"] == []


def test_d_a_fall_stands_on_the_tab_until_it_is_dismissed_and_the_header_carries_it(run):
    o = run("fall")
    line = "took records out of the ledger (rev 15 → 17): calls 3 → 2 (1 taken out) · fills 1 → 1 · claim keys 2 → 2."
    assert o["boot"]["hidden"] and "3 calls" in o["boot"]["note"]               # what the store holds, not what the page keeps of it
    assert "calls 3 → 2" in o["fell"]["note"] and "calls 2 → 3" in o["next"]["note"]
    for k in ("fell", "next", "reloaded"):                                      # a later save's note, a reload: it stands
        assert line in o[k]["falls"] and not o[k]["hidden"], k
    fall = o["next"]["head"]["warnings"][0]
    assert (fall["rev_before"], fall["rev"], fall["before"]["calls"], fall["after"]["calls"]) == (15, 17, 3, 2) and "dismissed_at" not in fall
    for k in ("dismissed", "reloaded2", "carried", "other"):
        assert o[k]["hidden"] and o[k]["falls"] == "", k
    # the header keeps it, with the time it was dismissed, so that a morning read still sees it; 14 days later it goes
    assert o["carried"]["head"]["warnings"][0]["dismissed_at"] and not o["carried"]["left"] and o["later"]["head"]["warnings"] == []


def test_d_a_fall_nobody_dismissed_stands_however_old(run):
    o = run("fallstays")
    assert not o["hidden"] and "calls 2 → 1 (1 taken out)" in o["falls_text"] and len(o["falls"]) == 1


def test_d_a_fall_in_one_count_while_another_rises(run):
    o = run("fillfall")
    assert not o["hidden"] and "calls 1 → 3 · fills 4 → 3 (1 taken out)" in o["falls"] and len(o["head"]["warnings"]) == 1


def test_d_a_fall_in_the_claim_keys_alone_and_a_key_listed_twice(run):
    o = run("claimfall")
    assert not o["less"]["hidden"] and "claim keys 3 → 2 (1 taken out)" in o["less"]["falls"]
    assert o["repeat"]["hidden"] and "claim keys 2 → 2" in o["repeat"]["note"]


def test_d_another_devices_fall_is_shown_though_this_save_does_not_go_through(run):
    o = run("fallelse")
    assert "NOT SAVED" in o["note"] and not o["hidden"] and "calls 2 → 1" in o["falls"] and "kept in the store: 1," in o["kept"]


def test_c_the_set_of_a_store_from_before_the_rev_is_kept_and_goes_when_due(run):
    o = run("v2kept")
    assert o["a"]["line"].startswith("Earlier saves kept in the store: 1,") and o["a"]["sets"] == 2 and not o["left"]


def test_d_two_falls_stand_and_one_press_dismisses_both(run):
    o = run("twofalls")
    assert o["two"]["n"] == 2 and "rev 15 → 17" in o["two"]["falls"] and "rev 17 → 19" in o["two"]["falls"]
    assert o["after"]["hidden"] and o["after"]["falls"] == ""


def test_d_a_dismissal_holds_in_a_browser_that_refuses_to_store_it(run):
    o = run("fallrefused")
    assert (o["a"], o["b"], o["c"]) == (False, True, True) and o["falls"][0]["dismissed_at"]


def test_d_the_line_says_how_long_the_save_before_it_stays_and_a_late_dismissal_is_still_seen(run):
    o = run("falllate")
    assert "stays in the store until 11/23/2026, 12:00:01 PM or the first save after that" in o["young"]
    assert "The save before it is no longer kept." in o["gone"]
    assert o["left"] == 0 and len(o["ids"]) == 1 and o["after"] and o["then"] == o["ids"]      # 835 1(c): 14 days after the save that fell it leaves the header; its id stays
    o = run("fallearly")
    assert len(o["a"]) == 1 and o["a"][0]["dismissed_at"] == "2026-11-14T12:00:01.500Z", o["a"]
    assert (o["b"], o["c"], o["gone"]) == (1, 0, 1)


def test_d_an_unchanged_warning_is_not_written_again(run):
    assert run("fallquiet") == {"n": 0, "same": True, "hidden": False}                        # role="alert": it would be read out at each save


def test_d_a_page_of_the_build_before_this_one_does_not_wipe_the_lists(run):
    o = run("oldpage")
    assert o["was"] == [15, 17] and set(o["was"]) <= set(o["kept_revs"]) and o["old"] in o["kept_revs"]
    assert not o["hidden"] and "rev 15 → 17" in o["falls"]
    _keeps(o["held"], ["A", "n1", "n2", "old1"])


def test_d_a_warning_outlives_a_store_emptied_by_hand(run):
    o = run("emptied")
    assert not o["hidden"] and o["falls"] == 1
    _keeps(o["held"], ["A", "n1"])


def test_a_set_aside_the_load_made_is_named_once_whatever_became_of_its_save(run):
    for how, o in run("loadaside").items():
        assert (o["first"], o["next"]) == (1, 0), how
        _keeps(o["held"], ["A", "d1", "n1", "s1"])


def test_a_set_aside_is_named_though_the_save_that_made_it_failed(run):
    o = run("asidesaid")
    assert "SAVE FAILED (unavailable)" in o["a"] and "1 duplicate(s) collapsed" in o["a"] and "set aside in the store" in o["a"]
    assert "collapsed" not in o["b"]
    assert "merged with the store's rev 17 by id" in o["a"]


def test_the_ruling_is_quoted_where_each_part_is_built():
    html = base._html().replace("\n// ", " ")
    for q in ('"every save reads the store and merges before it writes, whatever header the page last saw.',
              '"A save whose read of the store does not come whole writes NOTHING to the store',
              '"The browser keeps its copy; the note says the store could not be read whole and that nothing was sent to it, and it stays until a save goes through."',
              '"every replaced set is kept for 14 days by its own save time, and the sweep removes none younger."',
              '"The Ledger tab says how many earlier saves are kept and the oldest one\'s date.',
              '"every save\'s note gives the counts before and after: calls, fills and claim keys.'):
        assert q in html, q


def test_a_what_another_tab_collapsed_is_set_aside_by_the_save_and_not_only_told(run):
    o = run("tabaside")
    assert o["aside"] == ["X"] and o["drawn"] == 1 and "set aside in the store" in o["note"]
    _keeps(o["held"], ["Y", "s1"])
    assert base._html().count("ledgerLocalNow(true)") == 1                      # the view alone collapses; a save sets aside
    assert run("laterpick") == {"view": "AWAY", "after": "AWAY"}


def test_a1_an_opening_copy_that_is_no_ledger_an_early_edit_and_the_legacy_label(run):
    _keeps(run("opencut"), ["n1", "s1"])
    assert run("earlystamp") == [["q1", "open"], ["s1", "graded"]]              # the edit stamps q1 alone
    assert run("legacy") is True


def test_b_a_save_after_a_load_with_no_answer_over_an_earlier_builds_header(run):
    o = run("failedload")
    _keeps(o["held"], ["n1", "s1"])
    assert o["note"].startswith("store: the private store (owner only), saved")


def test_the_words_of_the_set_aside_note_and_of_the_kept_line(run):
    o = run("asideword")
    assert o["browser"] == ["s1"] and "SET-ASIDE FAILED" in o["note"] and "copy stands" not in o["note"]
    o = run("keptwords")
    assert o["old"].endswith("its last save does not say (an earlier build of this page wrote it).")
    assert o["first"] == "Earlier saves kept in the store: none. A replaced save stays 14 days."


def test_a3_another_tabs_text_is_not_merged_back_at_every_read_either(run):
    o = run("tabtwin")
    assert o["view"] == ["Y", "s1"] and o["drawn"] == 0 and "SET-ASIDE FAILED" not in o["note"]
    _keeps(o["held"], ["Y", "n2", "s1"])


def test_a_an_edit_made_while_another_tab_adopts_this_ones_flag_keeps_its_own(run):
    o = run("flagclose")
    assert o["asleep"] and not o["aside"]
    _keeps(o["held"], ["a1", "o1", "o2", "s1", "x1"], claims=("k1", "k2", "kx"))


def test_d_a_fall_dismissed_on_another_device_does_not_come_back_from_a_page_left_open(run):
    assert run("dismissedback") == {"at": True, "gone": 0, "falls": 0, "hidden": True}


def test_d_a_stalled_header_neither_undoes_a_dismissal_nor_ends_a_warning(run):
    o = run("dismissedlate")
    assert o["dismissed 0.001"] == {"over": 0, "falls": [True], "hidden": True}
    # two: the stalled save took the same record out and added one, so its counts did not fall (843 item 2(a))
    assert o["standing 1"] == o["standing 15"] == {"over": 0, "falls": [False, False], "hidden": False}


def test_b_the_unread_line_says_what_the_browser_holds_now(run):
    o, only, holds = run("unreadwords"), "this browser refused the copy too", ("this browser keeps its copy", "this browser's copy stands")
    assert o["refused"]["browser"] == ["n1", "s1"] and o["taken"]["browser"] == ["n1", "n2", "s1"]
    assert o["refused"]["note"].count(only) == 2 and not any(h in o["refused"]["note"] for h in holds)
    assert only not in o["taken"]["note"] and all(h in o["taken"]["note"] for h in holds)


def test_a_an_edit_the_browser_took_only_inside_the_save_is_merged_by_the_next_page(run):
    o = run("takenlate")
    _keeps(o["held"], ["n1", "o1", "o2", "s1"], claims=("k1", "k2", "k3"))
    assert not o["aside"]


def test_a_a_closed_pages_overruled_version_is_told(run):
    o = run("closedover")
    assert o["loses"] == o["loses busy"] == {"p": 0.45, "told": 1}
    assert o["wins"] == o["wins busy"] == {"p": 0.41, "told": 1}


def test_a3_another_tabs_unsent_call_is_set_aside_before_its_text_is_written_over(run):
    o = run("tabover")
    assert o["aside"] == ["X"] and "(X) set aside in the store" in o["note"]
    _keeps(o["held"], ["Y", "s1", "t2"])


def test_a_the_note_of_a_save_that_follows_at_once_tells_the_set_aside_too(run):
    for how, o in run("toldagain").items():
        assert o["asleep"] and o["note"].count("(B) set aside in the store") == 1, how
        _keeps(o["held"], ["A", "n1", "s1"])


def test_a_two_set_asides_before_one_note_are_both_told(run):
    o = run("asidetwice")
    assert "(P9) set aside in the store" in o["note"] and "(Q9) set aside in the store" in o["note"]
    _keeps(o["held"], ["P8", "Q8", "s1"])


def test_a_an_import_over_a_later_stamp_stands_after_the_save(run):
    o = run("importbehind")
    assert "1 updated" in o["r"] and o["fill"] == o["local"] == 0.47 and o["later"]


def test_b_a_view_with_no_store_says_when_the_browser_refused_the_edit(run):
    o = run("nostorefull")
    plain = "store: this browser only (the private store is not available in this view)"
    assert o["boot"] == o["then"] == plain and o["local"] == ["n1", "n2"]
    assert o["full"].startswith(plain + " · ⚠ NOT kept: ") and "only this open page holds the last edits" in o["full"]


def test_d_a_dropped_fall_does_not_come_back_from_an_older_header(run):
    assert run("goneback") == {"other": [0, True], "had": [1, 0, 1], "now": [0, 1], "hidden": True}


def test_835_a_dismissal_goes_to_the_store_at_the_press(run):
    assert run("pressalone") == {"saves": 1, "head": [True], "other": True}


def test_835_a_press_during_a_save_is_not_forgotten_with_the_page(run):
    assert run("presslate") == {"h": [False], "hidden": True}


def test_835_a_press_while_the_store_loads_is_saved_after_the_load(run):
    assert run("pressloading") == {"state": "loading", "shown": True, "hidden": True, "saves": 1, "head": [True], "otherStillShows": False}


def test_c_a_save_that_slept_for_more_than_an_hour_starts_again(run):
    """Its dates would be old, and once its chunks are past their 14 days its header would name a set that is gone."""
    o = run("sleptsave")
    assert o["40m"] == {"asleep": True, "min": 40, "slept": ["a1", "s1"], "held": ["a1", "a2", "s1"], "reads": True}
    assert o["2h"] == {"asleep": True, "min": 0, "slept": ["a1", "s1"], "held": ["a1", "a2", "s1"], "reads": True}
    assert o["16d"] == {"asleep": True, "min": 0, "slept": ["a1", "b1", "b2", "s1"], "held": ["a1", "a2", "b1", "b2", "s1"], "reads": True}


def test_c_a_delete_the_store_refuses_does_not_hold_the_others_back(run):
    assert run("onerefused") == {"left": [True, False], "note": True}


def test_a_two_tabs_of_one_browser_that_save_in_one_millisecond_keep_the_later_write(run):
    o = run("sametick")
    assert o["tie"] and o["seen"] == [["AWAY", 0.61], ["AWAY", 0.61]] and o["held"] == ["AWAY", 0.61] and o["calls"] == ["a1", "s1"]


def test_a_the_tie_is_the_browsers_only_where_it_took_this_pages_last_save(run):
    o = run("sametickfull")
    assert o["pick"] == {"seen": ["DRAW", None], "held": ["DRAW", None]}
    assert o["grade"] == {"seen": ["HOME", "W"], "held": ["HOME", "W"]}
