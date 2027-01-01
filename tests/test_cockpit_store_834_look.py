"""THE LOOK AFTER THE SWITCH (#1399 D3; addendum 834 item 1, PR A). Two devices, one of them stalled past its lease: its
switch lands over a save the other made whole. The store has no conditional write that would refuse it, so the page that
switched looks for a chunk set no header names, merges it and saves again. The harness, the two pages (before and after)
and the invented records are those of test_cockpit_store_834.
"""
import pytest

from test_cockpit_store_834 import SCENARIOS as BASE, _keeps, runner
import test_cockpit_store_315 as base

SCENARIOS = BASE + r"""
// the timers one at a time, the shortest first (drain fires all that are set at once)
const inOrder=async T=>{ for(let k=0;k<40&&T.timers.size;k++){ const [id,x]=[...T.timers.entries()].sort((a,b)=>a[1].ms-b[1].ms)[0]; T.timers.delete(id); T.clock.now+=x.ms||0; x.f(); await settle(); } };
// D3: device A stalls between its last look and its switch until its lease is over; device B saves whole; A's switch lands.
// `late`: B's own switch lands after A's instead. Then B is reloaded, before it saves again
S.D3=async()=>{ const o={}; for(const late of [false,true]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), b=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{beforeSwitch:b.wait})); await settle();
  a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; b.armed=late; B.edit(L=>{ L.calls.push(call("b1")); L.fills.push({id:"fb",ticker:"TB",qty:1}); }); await B.fireTimers();
  const r0=A.calls.renderLedger; if(late){ a.wake(); await settle(); b.wake(); await settle(); } else { a.wake(); await settle(); }
  const drawn=A.calls.renderLedger, x=B.note(); const B2=late?null:makeTab(db,{local:Object.fromEntries(B.store)}); await settle(); await A.drain(); await B.drain(); if(B2) await B2.drain();
  o[late?"late":"stalled"]={held:await held(db),drawn:drawn-r0,A:A.note(),B:x,timers:A.timers.size,setAside:B2?!!setAside(B2):null,kept:(head(db).kept||[]).length,sets:setKeys(db).length}; } return o; };
// D3 with the stalled page closed right after its switch, before it can look: the next save of another device finds B's set, no header having named it
S.D3closed=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait,afterSwitch:()=>new Promise(()=>{})})), B=makeTab(db); await settle();
  a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; add(B,"b1"); await B.fireTimers(); a.wake(); await settle(); const mid=await held(db);
  db.clock.now+=60000; const C=makeTab(db); await settle(); add(C,"c1"); await C.drain(); return {mid,held:await held(db),note:C.note()}; };
// a look the store does not answer: the save stands and says so; the next save looks again
S.unasked=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); db.failQuery="resource_exhausted"; add(T,"n1"); await T.drain(); const a={held:await held(db),note:T.note()}; db.failQuery=null; add(T,"n2"); await T.drain(); return {a,b:T.note()}; };
// an old set that no header names is never taken up by itself
S.oldset=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const L=JSON.stringify(book(["old1"],[],{rev:40})); db.docs.set("ledger_chunks/40_0_oldwriter00",{i:0,n:1,rev:40,writer:"oldwriter00",saved_at:"2026-11-09T09:00:00.000Z",data:L}); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); add(T,"n2"); await T.drain(); return {held:await held(db),there:db.docs.has("ledger_chunks/40_0_oldwriter00")}; };
// the look answered with nothing by an ordinary save, and naming at most thirty writers after forty of them
S.ordinary=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); let most=0; for(let i=0;i<40;i++){ add(T,"n"+i); await T.drain(); } const all=db.log.filter(x=>x[0]==="query"), qs=all.filter(x=>x[1]!=="cockpit/ledger/aside"); for(const x of qs) for(const f of JSON.parse(x[2])) if(f[1]==="not-in") most=Math.max(most,f[2].length); return {sent:db.sent||0,looks:qs.length,counts:all.length-qs.length,most,kept:head(db).kept.length,calls:(await held(db)).calls.length}; };
// D3 in one browser: two tabs, one localStorage
S.tabs=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})); await settle(); const C=makeTab(db); share(A,C); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; add(C,"c2"); await C.fireTimers(); const stood=await held(db); a.wake(); await settle(); const mid=await held(db); await A.drain(); await C.drain(); return {stood,mid,held:await held(db),timers:A.timers.size+C.timers.size}; };
// looks that go unanswered, B's own among them; then one that is answered: `miss` saves after the switch that went over B's
S.missed=async()=>{ const o={}; for(const miss of [1,2,3]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(db); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; db.failQuery="unavailable"; add(B,"b1"); await B.fireTimers(); a.wake(); await settle(); const want=["a1","b1","s1"];
  for(let i=1;i<miss;i++){ db.clock.now+=60000; add(A,"m"+i); want.push("m"+i); await A.drain(); } const mid=(await held(db)).calls.includes("b1"); db.failQuery=null; db.clock.now+=60000; const C=makeTab(db); await settle(); add(C,"z"); want.push("z"); await C.drain(); const h=head(db), named=[h].concat(h.kept).map(k=>k.rev+"|"+(k.writer||"")); o[miss]={mid,want:want.sort(),held:await held(db),unnamed:setKeys(db).filter(k=>!named.includes(k)).length,told:/found that no header named/.test(C.note())}; } return o; };
// two devices' clocks up to nine minutes apart; what B's save changed: a record both hold, a claim key alone, a shadow alone
S.apart=async()=>{ const o={}; for(const min of [0,5,9]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); { const h=head(db); h.saved_at=new Date(db.clock.now-60000).toISOString(); db.docs.set("cockpit/ledger",h); } const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})); await settle(); for(let i=0;i<22;i++){ add(A,"a"+(10+i)); await A.drain(); } const bc={get now(){ return db.clock.now-min*60000; },set now(v){ db.clock.now=v+min*60000; }}, B=makeTab(db,{clock:bc}); await settle();
  a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; db.failQuery="unavailable"; add(B,"b1"); await B.fireTimers(); db.failQuery=null; a.wake(); await settle(); await A.drain(); o[min]=(await held(db)).calls; } return o; };
S.changed=async()=>{ const o={}; for(const k of ["grade","claim","shadow","fill","fillver","pick"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(db); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; db.failQuery="unavailable";
  B.edit(L=>{ if(k==="grade"){ const c=L.calls.find(c=>c.id==="s1"); c.status="graded"; c.result="W"; } else if(k==="claim") L.meta.auto_claims.push("k3"); else if(k==="fill") L.fills.push({id:"fb",ticker:"TB",qty:1}); else if(k==="fillver") L.fills[0].price=0.41; else if(k==="pick") L.system_picks=[{sport:"MLB",date:"2026-11-09",home:"H",away:"A"}]; else L.meta.b_shadow={x:1}; }); await B.fireTimers(); db.failQuery=null; a.wake(); await settle(); await A.drain(); const L=(await readStore(db)).L; o[k]={s1:L.calls.find(c=>c.id==="s1").status,claims:L.meta.auto_claims,shadow:L.meta.b_shadow||null,fills:L.fills.map(f=>[f.id,f.price||null]),picks:(L.system_picks||[]).length}; } return o; };
// an edit made while the look waits, with a stray to merge; a look that is never answered at all; one answered from a saved copy
S.during=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), l=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait,look:l.wait})), B=makeTab(db); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; db.failQuery="unavailable"; add(B,"b1"); await B.fireTimers(); db.failQuery=null; l.armed=true; a.wake(); await settle(); const asleep=!l.armed; add(A,"a2"); l.wake(); await settle(); await A.drain(); return {asleep,held:await held(db),local:ids(A.local())}; };
S.never=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let on=true; const T=makeTab(hooked(db,{look:()=>on?new Promise(()=>{}):undefined})); await settle(); add(T,"n1"); await T.drain(); const a={held:await held(db),note:T.note(),saving:T.ev("ledgerStoreSaving")}; on=false; add(T,"n2"); await T.drain(); return {a,held:await held(db),timers:T.timers.size,note:T.note()}; };
S.lookcache=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(cached(db,p=>p==="ledger_chunks"?{docs:[],size:0,empty:true}:null)); await settle(); add(T,"n1"); await inOrder(T); return {held:await held(db),note:T.note(),ms:db.clock.now-Date.parse("2026-11-09T12:00:00Z")}; };
// a found set whose merge needs a set-aside this browser refuses: named, and found again
S.unmerged=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const g={game:"g",home:"h",away:"a"}, a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:async()=>{ throw new Error("closed"); }})); await settle(); db.failSet=p=>p.startsWith(ASIDES); a.armed=true; add(A,"a0"); A.edit(L=>L.calls.push(call("K2",{...g,log_date:"2026-11-09"}))); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>{ L.calls.push(call("K1",{...g,log_date:"2026-11-08"}),call("b9")); }); await B.fireTimers(); a.wake(); await settle(); const n1=A.note(), t1=A.timers.size;
  db.clock.now+=60000; add(A,"a2"); await A.drain(); const n2=A.note(); db.clock.now+=60000; add(A,"a2b"); await A.drain(); const n2b=A.note(); db.failSet=null; db.clock.now+=60000; add(A,"a3"); await A.drain(); const kept=await held(db); db.clock.now+=60000; add(A,"a4"); await A.drain(); return {n1,t1,n2,n2b,held:kept,then:A.note()}; };
// a set-aside is what another device's save already holds: found twice, kept once
S.once=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(db); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; add(B,"b1"); await B.fireTimers(); const wb=head(db).writer; db.clock.now+=60000; a.wake(); await settle(); await A.drain(); const f=head(db).found.find(x=>x.writer===wb); for(let i=0;i<3;i++){ db.clock.now+=60000; add(B,"c"+i); await B.drain(); add(A,"d"+i); await A.drain(); } const k=head(db).kept.map(x=>x.rev+"|"+(x.writer||"")), due=head(db).kept.map(x=>Date.parse(x.replaced_at)-Date.parse(x.saved_at)); const e=head(db).kept.find(x=>x.writer===wb); return {found:!!f&&f.at===e.replaced_at&&Date.parse(f.at)-Date.parse(e.saved_at)>=60000,twice:k.length-new Set(k).size,early:due.some(x=>x<0),unnamed:setKeys(db).filter(x=>!k.includes(x)).length,held:(await held(db)).calls.length}; };
// two sets found by one look; a found set and a due one of three chunks
S.two=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), h15=head(db); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers();
  db.clock.now+=11000; const closed=()=>hooked(db,{look:()=>new Promise(()=>{})}); const B=makeTab(closed()); await settle(); add(B,"b1"); await B.fireTimers();
  // C read the header before B's switch and switches after it (it stalled too): its set and B's are both unnamed
  db.docs.set("cockpit/ledger",clone(h15)); db.clock.now+=11000; const C=makeTab(closed()); await settle(); add(C,"c1"); await C.fireTimers(); a.wake(); await settle(); await A.drain();
  return {held:await held(db),local:ids(A.local()),kept:head(db).kept.length,sets:setKeys(db).length,note:A.note()}; };
S.long=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>{ L.calls.push(call("b1",{memo:"y".repeat(300000)})); }); await B.fireTimers(); a.wake(); await settle(); await A.drain();
  const out={held:await held(db),kept:head(db).kept.map(k=>[k.rev,k.chunks,k.calls])}; const n0=[...db.docs.keys()].filter(k=>k.startsWith("ledger_chunks/")).length; db.clock.now+=15*DAY; add(A,"a2"); await A.drain(); const h=head(db), named=new Set([h].concat(h.kept).map(k=>k.rev+"|"+(k.writer||""))); out.unnamed=setKeys(db).filter(k=>!named.has(k)); return out; };

// ---- the look and the 14 days ----
// a save cut before its header, in a browser that refuses the ledger: its set is the only place n1 is. Then `days` with no save, and the first save after them from the same browser or another; with a look unanswered then; in a full store
S.cut=async()=>{ const o={}; for(const [days,who] of [[13,"own"],[15,"own"],[15,"other"],[15,"unasked"],[15,"full"]]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); { const h=head(db); h.saved_at="2026-11-09T11:00:00.000Z"; db.docs.set("cockpit/ledger",h); } const T=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})}),{lsFail:k=>k===KEY}); await settle(); add(T,"n1"); await T.fireTimers(); db.clock.now+=days*DAY;
  let full=who==="full"; const D=Object.assign({},db,{doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(full&&p.startsWith("ledger_chunks/")){ full=false; throw down("quota_exceeded"); } return d.set(x); }}); }}), Z=makeTab(D,who==="other"?{}:{local:Object.fromEntries(T.store)}); await settle(); if(who==="unasked") db.failQuery="resource_exhausted"; add(Z,"z1"); await Z.drain(); db.failQuery=null; add(Z,"z2"); await Z.drain(); add(Z,"z3"); await Z.drain(); o[days+" "+who]={held:await held(db),sets:setKeys(db).length,kept:head(db).kept.length,timers:Z.timers.size}; } return o; };
// kept sets that come due and hold a call collapsed since (`failed`: their deletes are refused), or a record taken out of the store by hand: no look brings one back
S.due=async()=>{ const o={}; for(const k of ["plain","failed","unasked"]){ const db=makeDb(); seeded(db,15,["s1",twin("X","2026-11-09")],["f1"]); let bad=false; const T=makeTab(hooked(db,{beforeDelete:async()=>{ if(bad) throw down("resource_exhausted"); }})); await settle(); add(T,"n1"); await T.drain(); T.edit(L=>L.calls.push(twin("Y","2026-11-08"))); await T.drain(); add(T,"n2"); await T.drain(); db.clock.now+=15*DAY; bad=k==="failed"; if(k==="unasked") db.failQuery="resource_exhausted"; const s0=switches(db); add(T,"n3"); await T.drain(); db.failQuery=null; add(T,"n4"); await T.drain(); o[k]={saves:switches(db)-s0,stray:/no header named/.test(T.note()),sets:setKeys(db).length,held:await held(db)}; }
  { const db=makeDb(); seeded(db,15,["s1","bad"],["f1"]); let T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); add(T,"n2"); await T.drain(); const h=head(db), c=db.docs.get(chunkId(h,0)), L=JSON.parse(c.data); L.calls=L.calls.filter(c=>c.id!=="bad"); const x=JSON.stringify(L); db.docs.set(chunkId(h,0),{...c,data:x}); db.docs.set("cockpit/ledger",{...h,length:x.length}); T=makeTab(db); await settle(); add(T,"n3"); await T.drain(); db.clock.now+=15*DAY; add(T,"n4"); await T.drain(); o.byhand=await held(db); } return o; };
// a slow look, and another device's ordinary save meanwhile: the header names it, so it is no stray
S.slow=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const l=nap(), A=makeTab(hooked(db,{look:l.wait})), B=makeTab(db); await settle(); l.armed=true; add(A,"a1"); { const [id,x]=[...A.timers.entries()][0]; A.timers.delete(id); x.f(); await settle(); } db.clock.now+=10001; add(B,"b1"); await B.drain(); const rev=head(db).rev; l.wake(); await settle(); await A.drain(); return {asleep:!l.armed,note:A.note(),moved:head(db).rev-rev,held:await held(db)}; };
// a found save whose follow-up save meets a busy store or a refused chunk: the note still tells it
S.foundlost=async()=>{ const o={}; for(const how of ["busy","chunk"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let looks=0; const A=makeTab(hooked(db,{look:async()=>{ if(looks++) return; if(how==="busy") db.leases.set("cockpit/ledger",{holder:"other",exp:db.clock.now+60000}); else db.failSet=p=>p.startsWith("ledger_chunks/"); }})); await settle(); const x=JSON.stringify(book(["s1","b1"],["f1"],{rev:17})); db.docs.set("ledger_chunks/17_0_bbbbbb",{i:0,n:1,rev:17,writer:"bbbbbb",saved_at:new Date(db.clock.now).toISOString(),data:x}); add(A,"a1"); await A.drain(12); const first=A.note(); db.failSet=null; db.clock.now+=120000; add(A,"a2"); await A.drain(); o[how]={told:/save was found that no header named \(rev 17/.test(first),found:head(db).found.map(f=>[f.writer,f.calls]),kept:head(db).kept.some(k=>k.writer==="bbbbbb"),held:await held(db)}; } return o; };
// a full store with a set due beside a cut-short save of this browser, due too: room is made with the kept set alone
S.fulldue=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const P=makeTab(db); await settle(); add(P,"p1"); await P.drain(); db.clock.now+=11000; const T=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})}),{lsFail:k=>k===KEY}); await settle(); add(T,"n1"); await T.fireTimers(); db.clock.now+=15*DAY; let full=true;
  const D=Object.assign({},db,{doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(full&&p.startsWith("ledger_chunks/")){ full=false; throw down("quota_exceeded"); } return d.set(x); }}); }}), Z=makeTab(D,{local:Object.fromEntries(T.store)}); await settle(); add(Z,"z1"); await Z.drain(); return {full,held:await held(db)}; };
// a cut-short save past its 14 days is found by a page whose browser refuses the ledger, and the save after it does not go through; then that page is closed
S.outlives=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const no=k=>k===KEY, T=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})}),{lsFail:no}); await settle(); add(T,"n1"); await T.fireTimers(); db.clock.now+=15*DAY;
  const Z=makeTab(hooked(db,{look:async()=>{ db.failSet=p=>p.startsWith("ledger_chunks/"); }}),{local:Object.fromEntries(T.store),lsFail:no}); await settle(); add(Z,"z1"); await Z.drain(); const note=Z.note(); db.failSet=null; const R=makeTab(db,{local:Object.fromEntries(Z.store)}); await settle(); add(R,"r1"); await R.drain(); return {note,held:await held(db)}; };
// the question's list of writers with thirty-six sets kept and two more just come due; a due set at a save whose look has no answer
S.most=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); for(const n of ["a","b"]){ add(T,n); await T.drain(); } db.clock.now+=10*DAY; for(let i=0;i<35;i++){ add(T,"n"+i); await T.drain(); } db.clock.now+=4.5*DAY; add(T,"z"); await T.drain(); const q=db.log.filter(x=>x[0]==="query").pop(); return {named:JSON.parse(q[2]).find(f=>f[1]==="not-in")[2].length,swept:/2 chunk set\(s\) more than 14 days old deleted/.test(T.note())}; };
S.dueunasked=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); db.clock.now+=15*DAY; db.failQuery="resource_exhausted"; add(T,"n2"); await T.drain(); return [setKeys(db).length,head(db).kept.length]; };
// a slow look and two ordinary saves of another device meanwhile; `fails`: the header's second read has no answer
S.slow2=async()=>{ const o={}; for(const fails of [false,true]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const l=nap(); let bad=false; const A=makeTab(hooked(db,{look:l.wait,get:async p=>{ if(bad&&p==="cockpit/ledger") throw down(); }})), B=makeTab(db); await settle(); l.armed=true; add(A,"a1"); { const [id,x]=[...A.timers.entries()][0]; A.timers.delete(id); x.f(); await settle(); } db.clock.now+=10001; for(const n of ["b1","b2"]){ add(B,n); await B.drain(); } const rev=head(db).rev; bad=fails; l.wake(); await settle(); for(let i=0;i<9;i++) await A.fireTimers(); o[fails]={note:A.note(),moved:head(db).rev-rev,held:await held(db)}; } return o; };
// a found save that collapses a call; fifteen days on it is swept once
S.foundaside=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; A.edit(L=>L.calls.push(twin("Y","2026-11-08"))); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>L.calls.push(twin("X","2026-11-09"),call("b1"))); await B.fireTimers(); a.wake(); await settle(); await A.drain(); const note=A.note(); db.clock.now+=15*DAY; add(A,"a2"); await A.drain(); const swept=A.note(); add(A,"a3"); await A.drain(); return {note,swept,then:A.note()}; };
// two sets found by one look, each with a later copy of a call A holds: two copies set aside
S.twoaside=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const pos=(id,g,ld)=>call(id,{game:g+" away @ "+g+" home",home:g+" home",away:g+" away",log_date:ld}), a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), h15=head(db); await settle(); a.armed=true; A.edit(L=>L.calls.push(pos("P1","p","2026-11-08"),pos("Q1","q","2026-11-08"))); await A.fireTimers();
  const closed=()=>hooked(db,{look:()=>new Promise(()=>{})}); db.clock.now+=11000; const B=makeTab(closed()); await settle(); B.edit(L=>L.calls.push(pos("P2","p","2026-11-09"),call("b1"))); await B.fireTimers();
  db.docs.set("cockpit/ledger",clone(h15)); db.clock.now+=11000; const C=makeTab(closed()); await settle(); C.edit(L=>L.calls.push(pos("Q2","q","2026-11-09"),call("c1"))); await C.fireTimers(); a.wake(); await settle(); await A.drain();
  return {aside:setAside(A).calls.map(c=>c.id).sort(),told:A.note().split("set aside in the store").length-1,found:A.note().split("found that no header named").length-1,held:await held(db)}; };
// B's switch lands while A's look after its own save is out, and B is closed at once: the header A reads again does not name A's save
S.overlook=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const b=nap(), l=nap(), B=makeTab(hooked(db,{beforeSwitch:b.wait,afterSwitch:()=>new Promise(()=>{})})), A=makeTab(hooked(db,{look:l.wait})); await settle(); b.armed=true; add(B,"b1"); await B.fireTimers(); db.clock.now+=11000; l.armed=true; add(A,"a1"); await A.fireTimers(); const stood=(await held(db)).calls; b.wake(); await settle(); l.wake(); await settle(); await A.drain(); return {stood,held:await held(db)}; };
// a cut-short save past its 14 days, found; the save that carries its record meets a full store, twice; then the page is closed (its browser refuses the ledger)
S.fullfound=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const no=k=>k===KEY, T=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})}),{lsFail:no}); await settle(); add(T,"n1"); await T.fireTimers(); db.clock.now+=15*DAY; let full=false; const H=hooked(db,{look:async()=>{ full=true; }}), D=Object.assign({},H,{doc:p=>{ const d=H.doc(p); return Object.assign({},d,{set:async x=>{ if(full&&p.startsWith("ledger_chunks/")) throw down("quota_exceeded"); return d.set(x); }}); }});
  const Z=makeTab(D,{local:Object.fromEntries(T.store),lsFail:no}); await settle(); add(Z,"z1"); await Z.drain(); const note=Z.note(), Y=makeTab(db,{local:Object.fromEntries(Z.store)}); await settle(); add(Y,"y1"); await Y.drain(); return {note,held:await held(db)}; };
// a stray one save further back, the page closed before its look was answered, and a pause longer than the 14 days before the next save
S.pause=async()=>{ const o={}; for(const days of [1,13,15]){ const db=makeDb(), blind=h=>hooked(db,{...h,look:()=>new Promise(()=>{})}); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(blind({beforeSwitch:a.wait})), B=makeTab(blind()); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; add(B,"b1"); await B.fireTimers(); a.wake(); await settle(); db.clock.now+=days*DAY; const E=makeTab(db); await settle(); add(E,"e1"); await E.drain(); o[days]={note:E.note(),held:await held(db)}; } return o; };
// a found set comes due and its delete is refused; before that its record `bad` was taken out of the store by hand: no later look brings it back, and an edit stays one save
S.dueagain=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const t0=db.clock.now, T=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})})); await settle(); T.edit(L=>L.calls.push(call("bad"),call("n1"))); await T.fireTimers(); db.clock.now=t0+5*DAY; const F=makeTab(db); await settle(); add(F,"a1"); await F.drain(); const had=(await held(db)).calls, h=head(db), c=db.docs.get(chunkId(h,0)), L=JSON.parse(c.data); L.calls=L.calls.filter(c=>c.id!=="bad"); const x=JSON.stringify(L); db.docs.set(chunkId(h,0),{...c,data:x}); db.docs.set("cockpit/ledger",{...h,length:x.length});
  let bad=false; const A=makeTab(hooked(db,{beforeDelete:async()=>{ if(bad) throw down("resource_exhausted"); }})); await settle(); add(A,"a2"); await A.drain(); db.clock.now=t0+14.5*DAY; bad=true; add(A,"a3"); await A.drain(); bad=false; db.clock.now+=60000; const s0=switches(db); add(A,"a4"); await A.drain(); return {had,saves:switches(db)-s0,held:await held(db)}; };
// two cut-short saves of one rev and one size: each is told
S.onerev=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); for(const n of ["x1","x2"]){ const X=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})})); await settle(); add(X,n); await X.fireTimers(); db.clock.now+=11000; } const A=makeTab(db); await settle(); add(A,"a1"); await A.drain(); return {found:A.note().split("found that no header named (rev 17").length-1,held:await held(db)}; };
// a runtime that reads no collection cannot be asked: this browser's cut-short set is left where it is
S.nocollection=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})}),{lsFail:k=>k===KEY}); await settle(); add(T,"n1"); await T.fireTimers(); db.clock.now+=15*DAY; const v=Object.assign({},db); delete v.collection; const Z=makeTab(v,{local:Object.fromEntries(T.store)}); await settle(); add(Z,"z1"); await Z.drain(); return [...db.docs.values()].filter(d=>String(d.data).includes('"n1"')).length; };
// ---- addendum 835 item 1(a) ----
const plant=(db,rev,cs,fs,x)=>{ const w="planted"+String(rev)+cs.join(""), d=JSON.stringify(book(["s1"].concat(cs),fs||["f1"],Object.assign({rev},x||{}))); db.docs.set(`ledger_chunks/${rev}_0_${w}`,{i:0,n:1,rev,writer:w,saved_at:new Date(db.clock.now).toISOString(),data:d}); };   // a whole set no header names
S.foundhead=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); plant(db,17,["b1"],["f1","fb"],{meta:{policy_version:"v1.2",auto_claims:["k1","k2","k3"]}}); add(T,"n1"); await T.drain(); const next=head(db).found, note=T.note(); db.clock.now=Date.parse(next[0].at)+14*DAY-5000; add(T,"n2"); await T.drain(); const later=head(db).found.length; db.clock.now=Date.parse(next[0].at)+14*DAY; add(T,"n3"); await T.drain(); return {next,note,later,after:head(db).found.length}; };
S.foundnothing=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); plant(db,17,[]); const s0=switches(db); add(T,"n1"); await T.drain(); const note=T.note(), saves=switches(db)-s0; add(T,"n2"); await T.drain(); return {note,saves,found:head(db).found}; };
// another device whose set turns up at every look: `n` of them
const stubborn=(db,o)=>hooked(db,{look:async()=>{ if(o.n>0){ o.n--; o.k=(o.k||0)+1; plant(db,head(db).rev,["x"+o.k]); } }});
S.again=()=>again(false); S.againother=()=>again(true);
const again=async other=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const o={n:4}, T=makeTab(stubborn(db,o)); await settle(); const s0=switches(db); add(T,"n1"); await T.drain(); const fresh=async()=>{ const F=makeTab(db); await settle(); add(F,"y1"); await F.drain(); return {falls:tab(F).falls,warnings:head(db).warnings.map(f=>f.kind)}; }; const copy=(db.docs.get("cockpit/ledger/lists/last")||{warnings:[]}).warnings.map(f=>f.kind); if(other) return {copy,other:await fresh()}; const out={saves:switches(db)-s0,note:T.note(),tab:tab(T),pending:T.store.has("bd_ledger_v1_store_pending"),local:ids(T.local()),held:await held(db)};
  const R=makeTab(db,{local:Object.fromEntries(T.store)}); await settle(); await R.drain(); out.reload={tab:tab(R),held:await held(db),warnings:head(db).warnings}; await dismiss(R); add(R,"r1"); await R.drain(); out.pressed={left:R.store.has("bd_ledger_v1_store_warnings"),hidden:tab(R).hidden,dismissed:head(db).warnings.map(f=>!!f.dismissed_at)}; return out; };
// an edit, or a press on Dismiss, while the stop waits for the copy: the answer comes after 3 seconds, or never
const shortest=async T=>{ const [id,x]=[...T.timers.entries()].sort((a,b)=>a[1].ms-b[1].ms)[0]; T.timers.delete(id); T.clock.now+=x.ms||0; x.f(); await settle(); };
S.stopwait=async()=>{ const o={}; for(const how of ["edit","edit, no answer","press"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let T, asked=0; const told=()=>/3 times in a row/.test(warned(T).join("\n")), D=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return p!=="cockpit/ledger/lists/last"?d:Object.assign({},d,{get:async()=>{ if(told()&&!asked++) await new Promise(r=>{ if(how!=="edit, no answer") T.ctx.setTimeout(r,3000); }); return d.get(); }}); }});
  T=makeTab(stubborn(D,{n:4})); await settle(); add(T,"n1"); for(let k=0;k<60&&!told()&&T.timers.size;k++) await shortest(T); const saving=T.ev("ledgerStoreSaving"); if(how==="press") await dismiss(T); else add(T,"later"); for(let k=0;k<60&&T.timers.size;k++) await shortest(T); o[how]={saving,asked,held:(await held(db)).calls.includes("later"),head:head(db).warnings.map(f=>[f.kind,!!f.dismissed_at]),hidden:tab(T).hidden,told:/another device's save was found/.test(T.note())}; } return o; };
// the stop's own read and write of the copy, the seventh and the fifth: a fall in it, none yet, no answer, a refusal
S.stopcopy=async()=>{ const o={}, P="cockpit/ledger/lists/last"; for(const how of ["fall","absent","read hangs","write hangs","refused","header hangs"]){ const db=makeDb(); seeded(db,15,how==="fall"?twice("s1"):["s1"],["f1"]); let g=0, s=0; const D=stubborn(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return p!==P?Object.assign({},d,{get:async()=>{ if(p==="cockpit/ledger"&&how==="header hangs"&&s===5) await new Promise(()=>{}); return d.get(); }}):Object.assign({},d,{get:async()=>{ if(++g===7&&how==="read hangs") await new Promise(()=>{}); return d.get(); },set:async x=>{ s++; if(s===5&&how==="write hangs") await new Promise(()=>{}); if(s===5?how==="refused":how==="absent"&&s<5) throw down(); return d.set(x); }}); }}),{n:4}), T=makeTab(D); await settle(); T.edit(L=>{ if(how!=="fall") L.calls.push(call("n1")); }); await T.drain(); o[how]={copy:((db.docs.get(P)||{}).warnings||[]).map(f=>f.kind),asked:[g,s],saving:T.ev("ledgerStoreSaving"),saved:/^store: the private store/.test(T.note()),told:/copy of this save's lists was not written/.test(T.note())}; } return o; };
// the store and this page hold a version of T1; a found set holds the same with T3's stamp; another device then brings a different one of T2
S.laterstamp=()=>laterstamp(3,1); S.laterfill=()=>laterstamp(1,3);
const laterstamp=async(n,m)=>{ const db=makeDb(), s1=(p,at)=>call("s1",{market_p:p,updated_at:"2026-11-0"+at+"T00:00:00.000Z"}), f1=at=>[{id:"f1",ticker:"Tf1",qty:1,updated_at:"2026-11-0"+at+"T00:00:00.000Z"}]; seeded(db,15,[s1(0.5,1)],[],{fills:f1(1)}); const T=makeTab(db); await settle(); const rev=16, d=JSON.stringify(book([s1(0.5,n)],[],{rev,fills:f1(m)})); db.docs.set(`ledger_chunks/${rev}_0_other`,{i:0,n:1,rev,writer:"other",saved_at:new Date(db.clock.now).toISOString(),data:d}); const s0=switches(db); add(T,"n1"); await T.drain(); const of=async()=>{ const c=(await readStore(db)).L.calls.find(c=>c.id==="s1"); return [c.market_p,c.updated_at.slice(0,10),(await readStore(db)).L.fills[0].updated_at.slice(0,10)]; }, after=await of(), saves=switches(db)-s0; db.clock.now+=60000; const D=makeTab(db,{local:{[KEY]:JSON.stringify(book([s1(0.6,2)],[],{fills:f1(1),rev:head(db).rev+5}))}}); await settle(); add(D,"d1"); await D.drain(); return {saves,after,then:await of(),found:head(db).found.map(f=>f.writer)}; };
S.againreset=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const o={n:0}, T=makeTab(stubborn(db,o)), saves=[]; await settle(); for(const [k,n] of [["a",3],["b",0],["c",3]]){ o.n=n; const s0=switches(db); add(T,k); await T.drain(); saves.push(switches(db)-s0); } return {saves,hidden:tab(T).hidden}; };
// `kept` names a newer set before an older one (a stalled device's list, put back); both come due at one save, and the newer holds `bad`, taken out of the store by hand since
S.dueorder=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let T=makeTab(db); await settle(); add(T,"bad"); await T.drain(); add(T,"n1"); await T.drain(); const h=head(db), c=db.docs.get(chunkId(h,0)), L=JSON.parse(c.data); L.calls=L.calls.filter(c=>c.id!=="bad"); const x=JSON.stringify(L); db.docs.set(chunkId(h,0),{...c,data:x}); db.docs.set("cockpit/ledger",{...h,length:x.length,kept:h.kept.slice().reverse()});
  const order=head(db).kept.map(k=>k.rev); db.clock.now+=15*DAY; T=makeTab(db); await settle(); add(T,"n2"); await T.drain(); return {order,held:(await held(db)).calls,found:/no header named/.test(T.note())}; };
// ---- a page of the build before beside this one ----
const OLD=fs.readFileSync(process.argv[2].replace(/[^\/]+$/,"before.js"),"utf8");
// it sleeps at its switch while a save of this build stands whole, and lands over it; `many`: its rev has run far ahead, and the save it lands over had no answer to its own look; `blind`: the first look after it has no answer
S.oldover=async()=>{ const o={}; for(const many of [0,12]) for(const blind of [false,true]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const z=nap(), P=makeTab(hooked(db,{beforeSwitch:z.wait}),{page:OLD}), T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); db.clock.now+=300000; z.armed=true; for(let i=0;i<many;i++) P.edit(L=>{ L.calls[0].memo="m"+i; }); add(P,"p1"); await P.fireTimers(); const asleep=!z.armed; db.clock.now+=30000; if(many) db.failQuery="unavailable"; add(T,"n2"); await T.drain(); db.failQuery=null; const over=head(db).rev; z.wake(); await settle(); await P.drain(); const h=head(db);
  db.clock.now+=60000; const R=makeTab(db); await settle(); if(blind) db.failQuery="unavailable"; add(R,"r1"); await R.drain(); db.failQuery=null; db.clock.now+=60000; add(R,"r2"); await R.drain(); const found=head(db).found.map(f=>f.calls); db.clock.now+=15*DAY; add(R,"r3"); await R.drain(); o[many+(blind?" blind":"")]={asleep,ahead:h.rev>over,old:!h.build,held:await held(db),found}; } return o; };
// its set stood live for twenty days, and its delete of it does not go through: found unlisted, that set stays 14 days from then
S.olddate=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let on=false; const P=makeTab(hooked(db,{beforeDelete:async()=>{ if(on) throw down(); }}),{page:OLD}), T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); db.clock.now+=60000; add(P,"p1"); await P.drain(); const h=head(db); db.clock.now+=20*DAY; on=true; add(P,"p2"); await P.drain(); const R=makeTab(db), at=[]; await settle(); for(const ms of [60000,60000,60000,14*DAY-180000,120000]){ db.clock.now+=ms; add(R,"r"+at.length); await R.drain(); at.push([db.docs.has(chunkId(h,0)),head(db).kept.some(k=>k.writer===h.writer)]); } return at; };
// this build's FIRST save lands under a sleeping older page whose rev ran ahead, and the tab is closed there: no lists anywhere yet
S.firstclosed=async()=>{ const o={}; for(const many of [0,1,5]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const z=nap(), P=makeTab(hooked(db,{beforeSwitch:z.wait}),{page:OLD}), T=makeTab(hooked(db,{afterSwitch:()=>new Promise(()=>{})})); await settle(); for(let i=0;i<many;i++) P.edit(L=>{ L.calls[0].memo="m"+i; }); z.armed=true; add(P,"p1"); await P.fireTimers(); db.clock.now+=11000; add(T,"n1"); await T.fireTimers(); const stood=(await held(db)).calls, tr=head(db).rev; z.wake(); await settle(); await P.drain(); const ahead=head(db).rev>=tr; for(const n of ["c1","c2"]){ const C=makeTab(db); await settle(); db.clock.now+=60000; add(C,n); await C.drain(); } o[many]={stood,ahead,held:(await held(db)).calls}; } return o; };
// a request that is never answered, one a save can do without: the look's second read of the header, a due set's delete
S.unanswered=async()=>{ const o={}; for(const how of ["second read","delete"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let on=false, looked=false, asked=0; const never=()=>new Promise(()=>{}); const T=makeTab(hooked(db,{look:async()=>{ looked=true; },get:async p=>{ if(on&&how==="second read"&&looked&&p==="cockpit/ledger") await never(); },beforeDelete:async()=>{ if(on&&how==="delete"){ asked++; await never(); } }})); await settle(); for(const n of ["n1","n2"]){ db.clock.now+=60000; add(T,n); await T.drain(); } if(how==="delete") db.clock.now+=15*DAY; else plant(db,head(db).rev+1,["b1"]); on=true; looked=false; add(T,"n3"); await T.drain(); const during=T.note(); on=false; add(T,"n4"); await T.drain(); o[how]={saving:T.ev("ledgerStoreSaving"),asked,during:/did not say whether|not deleted/.test(during),held:(await held(db)).calls}; } return o; };
// ---- what the note and the header say of a found save ----
// two tabs of ONE browser, one asleep at its switch: the store had lost the other's records, though this browser holds them
S.twotabs=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), C=makeTab(db); share(A,C); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; C.edit(L=>{ L.calls.push(call("c1")); L.fills.push({id:"f2",ticker:"Tf2",qty:1}); L.meta.auto_claims.push("k9"); }); await C.fireTimers(); a.wake(); await settle(); await A.drain(); return {note:A.note(),found:head(db).found.map(f=>[f.calls,f.fills,f.claims]),held:await held(db)}; };
// the found save changed s1's memo; A changed it later, while its own save slept: the found version gives way by the stamp, and is told
S.overruledfound=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>{ L.calls.find(c=>c.id==="s1").memo="sooner"; }); await B.fireTimers(); db.clock.now+=1000; A.edit(L=>{ L.calls.find(c=>c.id==="s1").memo="later"; }); a.wake(); await settle(); await A.drain(); return {note:A.note(),found:head(db).found.map(f=>f.calls)}; };
// a cut-short save past its 14 days that cannot be merged (this browser refuses the ledger and the set-aside): no sweep takes it, then or later
S.unmergedkept=async()=>{ const db=makeDb(), no=k=>k===KEY; seeded(db,15,["s1"],["f1"]); const T=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})}),{lsFail:no}); await settle(); T.edit(L=>L.calls.push(call("n1"),twin("K1","2026-11-09"))); await T.fireTimers(); const cut=setKeys(db).find(k=>k.startsWith("17|")); db.clock.now+=15*DAY; const Z=makeTab(hooked(db,{noSet:p=>p.startsWith(ASIDES)}),{local:Object.fromEntries(T.store),lsFail:no}), o=[]; await settle(); Z.edit(L=>L.calls.push(twin("K2","2026-11-08"))); await Z.drain(); for(const n of ["z1","z2","z3"]){ db.clock.now+=60000; add(Z,n); await Z.drain(); o.push(setKeys(db).includes(cut)); } const R=makeTab(db,{local:Object.fromEntries(Z.store)}); await settle(); for(const n of ["r1","r2"]){ add(R,n); await R.drain(); o.push(setKeys(db).includes(cut)); } return {o,told:Z.note().split("could NOT be merged").length-1}; };
// one page cannot merge a found save, another device can and names it: the first stops saying that no header does
S.unmergednamed=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait,noSet:p=>p.startsWith(ASIDES)})), B=makeTab(hooked(db,{look:()=>new Promise(()=>{})})); await settle(); a.armed=true; A.edit(L=>L.calls.push(twin("K2","2026-11-08"))); await A.fireTimers(); db.clock.now+=11000; B.edit(L=>L.calls.push(twin("K1","2026-11-09"),call("b9"))); await B.fireTimers(); a.wake(); await settle(); await A.drain(); const first=A.note(), G=makeTab(db); await settle(); add(G,"g1"); await G.drain(); db.clock.now+=60000; add(A,"a2"); await A.drain(); const second=A.note(); db.clock.now+=60000; add(A,"a3"); await A.drain(); return {first:/could NOT be merged/.test(first),after:/could NOT be merged/.test(A.note()),held:await held(db)}; };
// the found save graded s1, and nothing here says otherwise: a changed record came, not a new one
S.foundgrade=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); const at=new Date(db.clock.now).toISOString(); db.docs.set("ledger_chunks/17_0_graded",{i:0,n:1,rev:17,writer:"graded",saved_at:at,data:JSON.stringify(book([call("s1",{status:"graded",result:"W",updated_at:at})],["f1"],{rev:17}))}); add(T,"n1"); await T.drain(); return {found:head(db).found.map(f=>[f.calls,f.fills,f.claims]),s1:(await readStore(db)).L.calls.find(c=>c.id==="s1").status}; };
// a set whose rev ran ahead, half an hour older than the save before the one merged from
S.oldhigh=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); for(const n of ["n1","n2","n3"]){ if(n==="n2") plant(db,90,["z9"]); db.clock.now+=1800000; db.failQuery=n==="n1"?null:"unavailable"; add(T,n); await T.drain(); } db.failQuery=null; const R=makeTab(db); await settle(); for(const n of ["r1","r2"]){ db.clock.now+=1800000; add(R,n); await R.drain(); } return {held:(await held(db)).calls,found:head(db).found.length}; };
// the found set holds a second copy of a position the page already has: the collapse rule sets it aside
S.foundtwin=async()=>{ const db=makeDb(); seeded(db,15,["s1",twin("X","2026-11-08")],["f1"]); const T=makeTab(db); await settle(); plant(db,17,["zz"]); { const k=[...db.docs.keys()].find(k=>k.includes("planted")), c=db.docs.get(k), L=JSON.parse(c.data); L.calls=[call("s1"),twin("X","2026-11-08"),twin("Y","2026-11-09")]; db.docs.set(k,{...c,data:JSON.stringify(L)}); } add(T,"n1"); await T.drain(); return {note:T.note().split(" · ").filter(x=>/came from it|calls \d/.test(x)),found:head(db).found.map(f=>[f.rev,f.calls]),held:(await held(db)).calls}; };
// five minutes older than the save before, and no higher in rev: the ten minutes are for a set whose rev is above it
S.oldnear=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); for(const n of ["n1","n2","n3"]){ if(n==="n2") plant(db,19,["z9"]); db.clock.now+=300000; db.failQuery=n==="n1"?null:"unavailable"; add(T,n); await T.drain(); } db.failQuery=null; const h=head(db), b=h.kept[h.kept.length-1]; const R=makeTab(db); await settle(); db.clock.now+=300000; add(R,"r1"); await R.drain(); return {base:[b.rev,b.saved_at],planted:[...db.docs.values()].filter(d=>/^planted/.test(d.writer)).map(d=>[d.rev,d.saved_at]),held:(await held(db)).calls,found:head(db).found.length}; };
// a stalled page lands over a save with a fall, and its question for the copy's lists fails twice: nothing is written over the copy
S.copyblind=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const a=nap(); let bad=0; const A=makeTab(hooked(db,{beforeSwitch:a.wait,get:async p=>{ if(p==="cockpit/ledger/lists/last"&&bad>0){ bad--; throw down("unavailable"); } }})), B=makeTab(db); await settle(); a.armed=true; A.edit(L=>{ L.meta.auto_claims.push("k3"); }); await A.fireTimers(); db.clock.now+=11000; B.edit(()=>{}); await B.fireTimers(); const id=head(db).warnings[0].id, stood=head(db).warnings.map(f=>f.id===id); bad=2; a.wake(); await settle(); await A.drain(); db.clock.now+=60000; add(A,"a2"); await A.drain(); const D=makeTab(db); await settle(); return {bad,stood,BsFallInTheHeader:head(db).warnings.some(f=>f.id===id),inTheCopy:(db.docs.get("cockpit/ledger/lists/last").warnings||[]).some(f=>f.id===id),warnings:head(db).warnings.length,note:A.note().slice(-300)}; };
// a press while a save is on its way
S.pressbusy=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const a=nap(), T=makeTab(hooked(db,{beforeSwitch:a.wait})); await settle(); T.edit(()=>{}); await T.drain(); a.armed=true; add(T,"n1"); await T.fireTimers(); const asleep=!a.armed; await dismiss(T); a.wake(); await settle(); await T.drain(); const D=makeTab(db); await settle(); return {asleep,head:head(db).warnings.map(f=>!!f.dismissed_at),shownOnAnotherDevice:!tab(D).hidden,saves:switches(db)}; };
// a fall dismissed and dropped; then a stalled header from before that lands
S.gonestalled=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const T=makeTab(db); await settle(); T.edit(()=>{}); await T.drain(); db.clock.now+=13.9*DAY; const z=nap(), A=makeTab(hooked(db,{beforeSwitch:z.wait})); await settle(); z.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; await dismiss(T); await T.drain(); const pressed=head(db).warnings.map(f=>!!f.dismissed_at); db.clock.now+=0.2*DAY; add(T,"n1"); await T.drain(); const h=head(db), dropped=[h.warnings.length,h.gone.length];
  z.wake(); await settle(); await A.drain(); const D=makeTab(db); await settle(); return {pressed,dropped,end:head(db).warnings.map(f=>[f.kind,!!f.dismissed_at]),shownOnAnotherDevice:!tab(D).hidden,held:(await held(db)).calls}; };
// cut short, and found thirteen days later: the header says so for 14 days from then
S.foundlate=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(hooked(db,{beforeSwitch:()=>new Promise(()=>{})})); await settle(); add(T,"n1"); await T.fireTimers(); db.clock.now+=13*DAY; const Z=makeTab(db); await settle(); add(Z,"z1"); await Z.drain(); const a=head(db).found.map(f=>[f.rev,f.calls]); db.clock.now+=1.5*DAY; add(Z,"z2"); await Z.drain(); return {foundOnTheDay:a,adayandahalflater:head(db).found.map(f=>[f.rev,f.calls])}; };
// two sets found by one look, and b1 is in both
S.overlap=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); plant(db,17,["b1"],["f1","fb"]); plant(db,18,["b1","b2"],["f1","fb"]); add(T,"n1"); await T.drain(); return head(db).found.map(f=>[f.calls,f.fills]).sort(); };
// ---- the copy, where a stalled page lands over a save that carries a dismissal or a fall ----
// `blind`: its look has no answer, and it saves again; `closed`: it is closed before it saves again, and another device saves
S.stalledover=async()=>{ const o={}; for(const how of ["blind","closed"]) for(const k of ["dismissal","fall"]){ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const T=makeTab(db); await settle(); if(k==="dismissal"){ T.edit(()=>{}); await T.drain(); } const z=nap(); let n=0, end=false; const A=makeTab(hooked(db,{beforeSwitch:async()=>{ await z.wait(); if(end&&++n>1) await new Promise(()=>{}); }})); await settle(); db.clock.now+=60000; z.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=12000; if(k==="dismissal"){ await dismiss(T); add(T,"n1"); } else T.edit(()=>{}); await T.drain(); const stood=head(db).warnings.map(f=>!!f.dismissed_at);
  end=how==="closed"; if(!end) db.failQuery="unavailable"; z.wake(); await settle(); db.failQuery=null; if(!end) await A.drain(); const once=head(db).warnings.map(f=>!!f.dismissed_at), lost=head(db).warnings.map(f=>!!f.dismissed_at); db.clock.now+=60000; if(end) db.leases.clear(); const E=end?makeTab(db):A; await settle(); add(E,"a2"); await E.drain(); const D=makeTab(db); await settle(); o[how+" "+k]={stood,once,lost,now:head(db).warnings.map(f=>!!f.dismissed_at),shown:!tab(D).hidden}; } return o; };
// a header put back by hand names a newer set in `kept`; the set comes due and its delete is refused: no look takes it up
S.handdue=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); const back=head(db); db.clock.now+=DAY; add(T,"bad"); await T.drain(); const h=head(db); db.docs.set("cockpit/ledger",Object.assign({},back,{kept:back.kept.concat([{rev:h.rev,writer:h.writer,chunks:1,saved_at:h.saved_at,replaced_at:h.saved_at,calls:h.calls,fills:h.fills,claims:h.claims}])}));
  let no=true; const Z=makeTab(hooked(db,{beforeDelete:async()=>{ if(no) throw down("resource_exhausted"); }})); await settle(); db.clock.now+=15*DAY; add(Z,"z1"); await Z.drain(); no=false; const there=db.docs.has(chunkId(h,0)); add(Z,"z2"); await Z.drain(); return {there,held:await held(db),told:/no header named/.test(Z.note())}; };
// B's save makes calls fall; A, stalled, switches over it and B is closed: the warning is in the copy of B's header alone
S.stallwarn=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const a=nap(), A=makeTab(hooked(db,{beforeSwitch:a.wait})), B=makeTab(db); await settle(); a.armed=true; A.edit(L=>{ L.meta.auto_claims.push("k3"); }); await A.fireTimers(); db.clock.now+=11000; B.edit(()=>{}); await B.fireTimers(); const text=tab(B).falls, id=(head(db).warnings[0]||{}).id, l=[], see=()=>l.push(head(db).warnings.some(f=>f.id===id)); see(); a.wake(); await settle(); see(); await A.drain(); see(); return {text,stands:l}; };
"""


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return runner(tmp_path_factory, SCENARIOS)


def test_d3_two_devices_one_stalled_past_its_lease(run):
    """B's record is in the store again with no further edit of either device, whichever switch landed last, though B is
    closed and opened again before it saves."""
    old, new = run("D3", "before"), run("D3")
    assert old["stalled"]["held"]["calls"] == ["a1", "s1"] and old["stalled"]["held"]["fills"] == ["f1"]
    assert old["late"]["held"]["calls"] == ["b1", "s1"]
    for k in ("stalled", "late"):
        _keeps(new[k]["held"], ["a1", "b1", "s1"], ["f1", "fb"])
        assert "another device's save was found that no header named (rev 17; it may also be one cut short): 1 call(s), 1 fill(s) and 0 claim key(s) came from it" in new[k]["A"], k
        assert new[k]["sets"] == new[k]["kept"] + 1 and new[k]["timers"] == 0, k      # every set in the store is named
    assert old["stalled"]["setAside"] and not new["stalled"]["setAside"]
    assert new["stalled"]["drawn"] > 0                                          # the tab is drawn again with the found record


def test_d3_the_stalled_page_closed_before_it_can_look(run):
    old, new = run("D3closed", "before"), run("D3closed")
    assert old["held"]["calls"] == ["a1", "c1", "s1"]
    assert new["mid"]["calls"] == ["a1", "s1"]
    _keeps(new["held"], ["a1", "b1", "c1", "s1"])                              # the next save, of a third device


def test_e3_a_tab_asleep_before_its_own_switch(run):
    assert run("E3", "before")["before"]["calls"] == ["o1"]
    _keeps(run("E3")["before"], ["a1", "b1", "o1", "s1"], [])


def test_a_save_an_older_answer_left_out_of_the_header_is_found_again(run):
    assert sorted(run("listedonce")["kept"]) == [30, 32, 34]


def test_a_look_the_store_does_not_answer_leaves_the_save_standing_and_says_so(run):
    o = run("unasked")
    _keeps(o["a"]["held"], ["n1", "s1"])
    assert "the store did not say whether another device saved meanwhile (resource_exhausted)" in o["a"]["note"]
    assert "did not say" not in o["b"]


def test_c_an_old_set_no_header_names_never_comes_back_by_itself(run):
    o = run("oldset")
    _keeps(o["held"], ["n1", "n2", "s1"])
    assert o["there"]


def test_an_ordinary_save_is_answered_with_nothing(run):
    o = run("ordinary")
    assert o["sent"] == 0 and o["looks"] == 40 and o["most"] == 30 and (o["kept"], o["calls"]) == (40, 41)
    assert o["counts"] == 1                                 # the versions set aside are counted once a page load (847 3(a)), not at every save


def test_d3_in_two_tabs_of_one_browser(run):
    old, new = run("tabs", "before"), run("tabs")
    assert old["stood"]["calls"] != old["mid"]["calls"]                         # the switch landed over it
    _keeps(new["held"], ["a1", "c2", "s1"])
    assert new["timers"] == 0


def test_a_look_that_went_unanswered_is_made_good_by_the_next_two_saves_and_by_no_later_one(run):
    """835 1(a): "newer than the save it merged from, or than the save before that one". Past that the set stays in the
    store, whole and named by no header, and its records come back by no page's own act."""
    o = run("missed")
    assert not any(x["mid"] for x in o.values())
    for miss in ("1", "2"):
        _keeps(o[miss]["held"], o[miss]["want"])
        assert o[miss]["told"] and o[miss]["unnamed"] == 0
    for miss in ("3",):
        _keeps(o[miss]["held"], [c for c in o[miss]["want"] if c != "b1"])
        assert not o[miss]["told"] and o[miss]["unnamed"] == 1, miss


def test_two_devices_whose_clocks_differ_by_minutes(run):
    assert run("apart") == {k: sorted(["a1", "b1", "s1"] + [f"a{i}" for i in range(10, 32)]) for k in ("0", "5", "9")}


def test_whatever_the_other_save_changed_comes_back(run):
    o = run("changed")
    assert o["grade"]["s1"] == "graded" and o["claim"]["claims"] == ["k1", "k2", "k3"] and o["shadow"]["shadow"] == {"x": 1}
    assert o["fill"]["fills"] == [["f1", None], ["fb", None]] and o["fillver"]["fills"] == [["f1", 0.41]] and o["pick"]["picks"] == 1


def test_an_edit_made_while_the_look_waits(run):
    o = run("during")
    assert o["asleep"] and o["local"] == ["a1", "a2", "b1", "s1"]
    _keeps(o["held"], ["a1", "a2", "b1", "s1"])


def test_a_look_that_is_never_answered_does_not_hold_the_next_save_back(run):
    o = run("never")
    _keeps(o["a"]["held"], ["n1", "s1"])
    assert "(no answer in 10 seconds)" in o["a"]["note"] and not o["a"]["saving"]
    _keeps(o["held"], ["n1", "n2", "s1"])
    assert o["timers"] == 0 and "did not say" not in o["note"]
    o = run("lookcache")
    assert "did not say whether another device saved meanwhile" in o["note"] and "did not confirm its answer" in o["note"]
    _keeps(o["held"], ["n1", "s1"])


def test_a_found_save_that_cannot_be_merged_is_named_and_found_again(run):
    o = run("unmerged")
    for k in ("n1", "n2", "n2b"):
        assert "a save that no header named was found (rev 17) and could NOT be merged" in o[k] and o[k].count("no header named") == 1, k
    assert o["t1"] == 0                                                         # it does not save again and again
    assert "b9" in o["held"]["calls"] and "K1" in o["held"]["calls"] and "no header named" not in o["then"]


def test_a_found_save_is_listed_once_and_stays_14_days_from_the_day_it_was_found(run):
    o = run("once")
    assert o == {"found": True, "twice": 0, "early": False, "unnamed": 1, "held": 9}           # the one unnamed set is the live one


def test_a_cut_short_save_that_is_the_only_copy_is_looked_at_before_it_is_swept(run):
    for k, o in run("cut").items():
        _keeps(o["held"], ["n1", "s1", "z1", "z2", "z3"])
        assert o["sets"] == o["kept"] + 1 and o["timers"] == 0, k              # merged, and listed from the day it was found


def test_a_kept_set_that_came_due_is_no_stray(run):
    o = run("due")
    for k in ("plain", "failed", "unasked"):
        assert o[k]["saves"] == 2 and not o[k]["stray"], k                      # one save an edit
        _keeps(o[k]["held"], ["Y", "n1", "n2", "n3", "n4", "s1"])
    assert o["plain"]["sets"] == o["unasked"]["sets"] == 3
    _keeps(o["byhand"], ["n1", "n2", "n3", "n4", "s1"])


def test_another_devices_ordinary_save_during_a_slow_look_is_no_stray(run):
    o = run("slow")
    assert o["asleep"] and "no header named" not in o["note"] and o["moved"] == 0
    _keeps(o["held"], ["a1", "b1", "s1"])


def test_a_found_save_is_told_though_the_save_after_it_does_not_go_through(run):
    for how, o in run("foundlost").items():
        assert o["told"] and o["found"] == [["bbbbbb", 1]] and o["kept"], how
        _keeps(o["held"], ["a1", "a2", "b1", "s1"])


def test_the_look_says_what_a_set_put_back_by_hand_must_name():
    code = base._html()
    assert "A set put back BY\n// HAND: its header names every newer set in `kept`; one it does not name is merged back in." in code


def test_two_saves_found_by_one_look_are_both_merged(run):
    o = run("two")
    _keeps(o["held"], ["a1", "b1", "c1", "s1"])
    assert o["local"] == ["a1", "b1", "c1", "s1"] and o["sets"] == o["kept"] + 1


def test_a_found_save_of_three_chunks_is_merged_named_and_swept_whole(run):
    o = run("long")
    _keeps(o["held"], ["a1", "b1", "s1"])
    assert [17, 3, 2] in o["kept"] and o["unnamed"] == []


def test_c_a_full_store_makes_room_with_the_kept_sets_alone(run):
    o = run("fulldue")
    assert not o["full"]
    _keeps(o["held"], ["n1", "p1", "s1", "z1"])                                # n1 is in the cut-short save's set and nowhere else


def test_a_found_save_outlives_the_save_that_found_it(run):
    o = run("outlives")
    assert "SAVE FAILED" in o["note"] and "found that no header named" in o["note"]
    _keeps(o["held"], ["n1", "r1", "s1", "z1"])


def test_the_look_names_thirty_writers_at_most_and_a_due_set_goes_though_it_has_no_answer(run):
    assert run("most") == {"named": 30, "swept": True}
    assert run("dueunasked") == [2, 1]


def test_two_saves_of_another_device_during_a_slow_look_and_a_second_read_with_no_answer(run):
    for fails, o in run("slow2").items():
        assert o["note"].startswith("store: the private store (owner only), saved") and "no header named" not in o["note"], fails
        assert ("did not say whether another device saved meanwhile" in o["note"]) == (fails == "true") and o["moved"] == 0, fails
        _keeps(o["held"], ["a1", "b1", "b2", "s1"])


def test_a_found_saves_set_aside_is_told_and_its_sweep_told_once(run):
    o = run("foundaside")
    assert "set aside in the store" in o["note"]
    assert "chunk set(s) more than 14 days old deleted" in o["swept"] and "old deleted" not in o["then"]


def test_each_found_saves_set_aside_is_told(run):
    o = run("twoaside")
    assert o["aside"] == ["P2", "Q2"] and o["told"] == 2
    _keeps(o["held"], ["P1", "Q1", "b1", "c1", "s1"])
    assert run("twoaside")["found"] == 2


def test_a_save_written_over_while_it_looked_is_saved_again(run):
    o = run("overlook")
    assert o["stood"] == ["a1", "s1"]
    _keeps(o["held"], ["a1", "b1", "s1"])


def test_c_a_full_store_never_deletes_a_found_save_before_its_records_are_stored(run):
    o = run("fullfound")
    assert "SAVE FAILED (quota_exceeded)" in o["note"]
    _keeps(o["held"], ["n1", "s1", "y1", "z1"])


def test_the_look_goes_two_saves_back_whatever_their_age(run):
    for days, o in run("pause").items():
        assert "another device's save was found that no header named" in o["note"], days
        _keeps(o["held"], ["a1", "b1", "e1", "s1"])


def test_835_the_header_says_what_came_from_a_found_save_for_fourteen_days(run):
    o = run("foundhead")
    assert [(f["rev"], f["calls"], f["fills"], f["claims"]) for f in o["next"]] == [(17, 1, 1, 1)]
    assert o["next"][0]["at"] and o["next"][0]["writer"] and o["later"] == 1 and o["after"] == 0
    assert "⚠ another device's save was found that no header named (rev 17; it may also be one cut short): 1 call(s), 1 fill(s) and 1 claim key(s) came from it" in o["note"]


def test_835_a_found_save_that_brings_nothing_is_said_and_makes_no_save(run):
    o = run("foundnothing")
    assert "0 call(s), 0 fill(s) and 0 claim key(s) came from it" in o["note"] and "⚠" not in o["note"]
    assert o["saves"] == 1 and [(f["rev"], f["calls"]) for f in o["found"]] == [(17, 0)]


def test_835_at_most_three_such_saves_in_a_row(run):
    """835 1(a)(ii): "if a fourth is called for, the page stops, says so, and that warning stays until the operator
    dismisses it"."""
    o = run("again")
    assert o["saves"] == 1 + 3                                                   # the edit's own save and three for another's sake
    assert "3 saves in a row were made for another device's: this page stops here, and the next edit saves again" in o["note"]
    assert not o["tab"]["hidden"] and "saved 3 times in a row for saves of another device, and it stopped there" in o["tab"]["falls"]
    assert o["pending"] and "x4" in o["local"] and "x4" not in o["held"]["calls"]
    assert o["reload"]["tab"]["falls"] == o["tab"]["falls"] and "x4" in o["reload"]["held"]["calls"]      # the next page sends what was found last
    assert [f["kind"] for f in o["reload"]["warnings"]] == ["again"]
    assert o["pressed"] == {"left": False, "hidden": True, "dismissed": [True]}


def test_835_a_save_with_nothing_found_starts_the_count_again(run):
    o = run("againreset")
    assert o == {"saves": [4, 1, 4], "hidden": True}


def test_835_the_warnings_of_a_save_switched_over_come_back_with_it(run):
    o = run("stallwarn")
    assert "calls 3 → 2" in o["text"] and o["stands"] == [True, False, True], o


def test_a_found_save_once_named_is_no_stray_again(run):
    o = run("dueagain")
    assert "bad" in o["had"] and o["saves"] == 1
    _keeps(o["held"], ["a1", "a2", "a3", "a4", "n1", "s1"])


def test_c_a_runtime_that_cannot_be_asked_sweeps_no_cut_short_save(run):
    assert run("nocollection") == 1


def test_two_found_saves_of_one_rev_are_told_as_two(run):
    o = run("onerev")
    assert o["found"] == 2
    _keeps(o["held"], ["a1", "s1", "x1", "x2"])


def test_c_a_set_a_hand_put_back_header_names_is_no_stray_when_its_delete_failed(run):
    o = run("handdue")
    assert o["there"] and not o["told"]
    _keeps(o["held"], ["n1", "s1", "z1", "z2"])


def test_c_a_set_that_comes_due_is_no_stray_whatever_order_kept_is_in(run):
    o = run("dueorder")
    assert o["order"] == [17, 15] and "bad" not in o["held"] and {"n1", "n2", "s1"} <= set(o["held"]) and not o["found"]


def test_e_a_save_an_older_page_landed_over_unread_is_found_and_merged(run):
    """The older page deletes the save it read, not the one it lands over. By its rev or by its time, that one is newer."""
    for k, x in run("oldover").items():
        assert x["asleep"] and x["old"] and x["ahead"] == k.startswith("12"), k
        _keeps(x["held"], ["n1", "n2", "p1", "r1", "r2", "r3", "s1"])
        assert x["found"] == ([1] if k.startswith("12") else [1, 1]), k      # its chunks, by the save it landed over; then that save


def test_c_a_set_found_unlisted_stays_14_days_from_that_day(run):
    assert run("olddate") == [[True, False], [True, True], [True, True], [True, True], [False, False]]


def test_835_what_came_is_counted_against_the_store_even_where_this_browser_held_it(run):
    o = run("twotabs")
    assert o["found"] == [[1, 1, 1]] and "⚠ another device's save was found" in o["note"] and "1 call(s), 1 fill(s) and 1 claim key(s) came from it" in o["note"]
    _keeps(o["held"], ["a1", "c1", "s1"], ["f1", "f2"], ["k1", "k2", "k9"])


def test_835_a_version_of_a_found_save_that_gives_way_is_told(run):
    o = run("overruledfound")
    assert o["found"] == [0] and "0 claim key(s) came from it, 1 differing version(s) decided by the newer updated_at" in o["note"]


def test_a_found_save_that_cannot_be_merged_is_never_swept(run):
    o = run("unmergedkept")
    assert o["o"] == [True] * 5 and o["told"] == 1


def test_a_found_save_another_device_merged_is_no_longer_told_as_unmerged(run):
    o = run("unmergednamed")
    assert o["first"] and not o["after"] and "b9" in o["held"]["calls"]


def test_835_a_record_two_found_saves_hold_is_counted_once(run):
    assert run("overlap") == [[1, 0], [1, 1]]


def test_835_a_dismissal_and_a_fall_outlive_a_stalled_page_that_lands_over_them(run):
    o = run("stalledover")
    for how in ("blind", "closed"):
        assert o[how + " dismissal"]["stood"] == [True] and o[how + " dismissal"]["now"] == [True] and not o[how + " dismissal"]["shown"], how
        assert o[how + " fall"]["stood"] == [False] and o[how + " fall"]["now"] == [False, False] and o[how + " fall"]["shown"], how      # the stalled save's own too (843 item 2(a))
    assert o["blind dismissal"]["once"] == [True] and o["blind fall"]["once"] == [False, False]        # by its own next save, no edit needed
    assert o["closed dismissal"]["lost"] == [False] and o["closed fall"]["lost"] == [False]       # what the stalled header did: it holds its own alone


def test_835_a_changed_record_of_a_found_save_is_counted_too(run):
    assert run("foundgrade") == {"found": [[1, 0, 0]], "s1": "graded"}


def test_835_a_set_older_than_the_save_before_is_not_taken_however_high_its_rev(run):
    assert run("oldhigh") == {"held": ["n1", "n2", "n3", "r1", "r2", "s1"], "found": 0}


def test_835_a_call_the_collapse_rule_set_aside_did_not_come(run):
    o = run("foundtwin")
    assert o["found"] == [[17, 0]] and o["held"] == ["X", "n1", "s1"] and any("0 call(s), 0 fill(s) and 0 claim key(s) came from it" in x for x in o["note"])


def test_e_this_builds_first_save_is_found_under_an_older_page_with_a_higher_rev(run):
    o = run("firstclosed")
    assert [o[k]["ahead"] for k in ("0", "1", "5")] == [False, True, True]
    for x in o.values():
        assert x["stood"] == ["n1", "s1"] and x["held"] == ["c1", "c2", "n1", "p1", "s1"]


def test_a_request_a_save_can_do_without_does_not_stop_the_page_from_saving(run):
    o = run("unanswered")
    for how, want in (("second read", ["b1", "n1", "n2", "n3", "n4", "s1"]), ("delete", ["n1", "n2", "n3", "n4", "s1"])):
        assert not o[how]["saving"] and o[how]["during"] and o[how]["held"] == want, how
    assert o["delete"]["asked"] == 1                                            # no answer to the first: the rest is not asked for


def test_835_a_set_as_low_as_the_save_before_and_older_is_not_taken(run):
    o = run("oldnear")
    assert o["planted"][0][0] <= o["base"][0] and o["planted"][0][1] < o["base"][1]
    assert o["held"] == ["n1", "n2", "n3", "r1", "s1"] and o["found"] == 0


def test_e_a_copy_that_could_not_be_read_is_not_written_over(run):
    o = run("copyblind")
    assert o["bad"] == 0 and o["stood"] == [True] and o["BsFallInTheHeader"] and o["inTheCopy"]


def test_835_a_press_during_a_save_reaches_every_device(run):
    assert run("pressbusy") == {"asleep": True, "head": [True], "shownOnAnotherDevice": False, "saves": 3}


def test_835_a_dropped_fall_does_not_come_back_with_a_stalled_header(run):
    o = run("gonestalled")
    assert o["pressed"] == [True] and o["dropped"] == [0, 1] and o["end"] == [] and not o["shownOnAnotherDevice"]


def test_835_the_header_says_what_was_found_for_14_days_from_the_find(run):
    assert run("foundlate") == {"foundOnTheDay": [[17, 1]], "adayandahalflater": [[17, 1]]}


def test_835_the_warning_of_the_stop_reaches_the_other_devices(run):
    """835 1(a)(ii): the page stops there, so no save of its own carries the warning. The copy of the lists does."""
    o = run("againother")
    assert o["copy"] == ["again"] and o["other"]["warnings"] == ["again"] and "an open Cockpit had saved 3 times in a row" in o["other"]["falls"]


def test_835_a_found_save_with_the_same_record_and_a_later_stamp_keeps_that_stamp(run):
    o = run("laterstamp")
    assert o["after"] == o["then"] == [0.5, "2026-11-03", "2026-11-01"] and o["found"] == ["other"] and o["saves"] == 2
    o = run("laterfill")                                                        # a fill's alone
    assert o["after"] == [0.5, "2026-11-01", "2026-11-03"] and o["then"][2] == "2026-11-03" and o["saves"] == 2


def test_835_the_stop_does_not_hang_on_the_copy_and_keeps_what_is_in_it(run):
    o = run("stopcopy")
    assert {how: x["copy"] for how, x in o.items()} == {"fall": ["fall", "again"], "absent": ["again"], "read hangs": [], "write hangs": [], "refused": [], "header hangs": ["again"]}
    for how, x in o.items():
        assert x["asked"] == ([7, 4] if how == "read hangs" else [7, 5]) and not x["saving"] and x["saved"], how
        assert x["told"] == (how in ("absent", "read hangs", "write hangs", "refused")), how


def test_835_an_edit_or_a_press_while_the_stop_waits_has_its_own_save(run):
    o = run("stopwait")
    assert all(x["saving"] and x["asked"] for x in o.values()), o
    assert o["edit"]["held"] and o["edit, no answer"]["held"]
    assert o["press"]["head"] == [["again", True]] and o["press"]["hidden"]
    assert all(x["told"] for x in o.values())                                  # what the stop's look found stands in the last note
