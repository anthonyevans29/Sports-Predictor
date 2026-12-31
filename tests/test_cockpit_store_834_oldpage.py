"""A PAGE STILL OPEN ON AN EARLIER BUILD (#1399 PR A; addendum 835 item 1(e)). The page before this PR, run whole beside
the page as it is, on one store: it deletes the set it replaces and drops the lists the header carries. "The page cannot
stop it and it can say it." The harness and the invented records are those of test_cockpit_store_834.
"""
import pytest

from test_cockpit_store_834 import SCENARIOS as BASE, _keeps, runner

SCENARIOS = BASE + r"""
const OLD=fs.readFileSync(process.argv[2].replace(/[^\/]+$/,"before.js"),"utf8"), LATER=PAGE.replace(/^const COCKPIT_BUILD=.*$/m,'const COCKPIT_BUILD="99999 · 2099-01-01";');
const COPY="cockpit/ledger/lists/last", open=(db,local,x)=>makeTab(db,Object.assign({local:local?Object.fromEntries(local.store):{}},x||{})), sees=T=>({...tab(T),warn:/An older Cockpit saved last/.test(T.el("ledgerWarnText").textContent)});
const save=async(db,T,n)=>{ db.clock.now+=60000; add(T,n); await T.drain(); };
// the older page is open from before this build's first save, and saves after it
const mixed=async(before)=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const P=open(db,null,{page:OLD}), T=open(db); await settle(); for(const n of before||["n1","n2","n3"]) await save(db,T,n); const was=head(db); return {db,P,T,was}; };
S.oldsaves=async()=>{ const {db,P,T,was}=await mixed(), o={}; await save(db,P,"p1"); const h=head(db); o.old={build:h.build||null,kept:h.kept||null,warnings:h.warnings||null,gone:!db.docs.has(chunkId(was,0))};
  const writes=db.log.filter(x=>x[0]==="set").length, R=open(db,T); await settle(); o.load={...sees(R),writes:db.log.filter(x=>x[0]==="set").length-writes}; const s0=switches(db); await save(db,R,"r1"); const h2=head(db);
  o.next={...sees(R),saves:switches(db)-s0,held:await held(db),build:h2.build,ids:h2.warnings.map(f=>[f.kind,f.rev]),found:(h2.found||[]).length,kept:h2.kept.map(k=>k.rev),was:was.kept.map(k=>k.rev),old:h.rev,dated:new Set(h2.kept.map(k=>k.replaced_at)).size,at:h2.saved_at};
  // the sets the older header had dropped: 14 days from the day they were found missing, though their own saves are older
  const n0=setKeys(db).length; db.clock.now=Date.parse(h2.kept[0].replaced_at)+14*DAY-70000; await save(db,R,"r2"); o.young=setKeys(db).length-n0; db.clock.now+=60000; await save(db,R,"r3"); o.due=/(\d+) chunk set\(s\) more than 14 days old deleted/.exec(R.note()); o.due=o.due&&+o.due[1];
  // dismissed there, gone on another device that had it on its tab too
  return o; };
S.olddismiss=async()=>{ const {db,P,T}=await mixed(); await save(db,P,"p1"); const D=open(db), R=open(db,T); await settle(); const o={D:sees(D).warn,R:sees(R).warn}; await press(R,"ledgerWarnBtn"); o.pressed=sees(R).hidden; const R1=open(db,R); await settle(); o.reload=sees(R1).hidden; await save(db,R1,"r1"); o.head=head(db).warnings.map(f=>!!f.dismissed_at); await save(db,D,"d1"); o.D2=sees(D).hidden; const N=open(db); await settle(); o.fresh=sees(N).hidden;
  P.edit(L=>L.calls.push(call("p2"))); await P.drain(); const N2=open(db); await settle(); o.anew=sees(N2); return o; };
// before any save of this build there is nothing to compare with; a store the older page alone writes warns of nothing
S.oldalone=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const P=open(db,null,{page:OLD}); await settle(); await save(db,P,"p1"); await save(db,P,"p2"); const R=open(db); await settle(); const a=sees(R); await save(db,R,"r1"); return {a,b:sees(R),head:head(db).warnings,newest:head(db).newest===head(db).build}; };
// two builds that both leave their mark: the later one saved, then the earlier; and the first load of a later build
S.laterbuild=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=open(db); await settle(); await save(db,T,"n1"); const L=open(db,null,{page:LATER}); await settle(); const first=sees(L).warn; await save(db,L,"l1"); const h=head(db); await save(db,T,"n2"); const h2=head(db); for(const n of ["n3","n4"]) await save(db,T,n); const M=open(db,null,{page:LATER}); await settle(); const o={first,after:sees(M),mine:sees(T).warn,newest:[h.newest===h.build,h2.newest===h.build],kept:h2.kept.length}; await save(db,M,"m1"); o.head=head(db).warnings.map(f=>f.kind); o.held=await held(db); return o; };
// the copy of the lists does not answer while the header has none: nothing is written
S.nocopyread=async()=>{ const {db,P,T}=await mixed(); await save(db,P,"p1"); const rev=head(db).rev, R=open(hooked(db,{get:async p=>{ if(p===COPY) throw down("unavailable"); }}),T); await settle(); await R.drain(); const boot=R.note(); await save(db,R,"r1"); return {boot,note:R.note(),same:head(db).rev===rev,local:ids(R.local())}; };
// the copy cannot be written: the save stands and says so, and the next one writes it
S.nocopywrite=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=open(db); await settle(); db.failSet=p=>p===COPY; await save(db,T,"n1"); const a={note:T.note(),held:await held(db),copy:db.docs.has(COPY)}; db.failSet=null; await save(db,T,"n2"); return {a,note:T.note(),same:JSON.stringify(db.docs.get(COPY))===JSON.stringify(db.docs.get("cockpit/ledger"))}; };
const wl=db=>(head(db).warnings||[]).map(f=>[f.kind,f.rev,!!f.dismissed_at]), copyw=db=>((db.docs.get(COPY)||{}).warnings||[]).map(f=>[f.kind,f.rev,!!f.dismissed_at]);
const dupe=db=>{ const h=head(db), k=chunkId(h,0), c=db.docs.get(k), L=JSON.parse(c.data); L.calls.push(twin("X","2026-11-08"),twin("Y","2026-11-09")); const x=JSON.stringify(L); db.docs.set(k,{...c,data:x}); db.docs.set("cockpit/ledger",{...h,length:x.length,calls:L.calls.length}); };
// two pages find the older page's save at two moments, and one lands over the other: header and copy date one warning differently
S.twodates=async()=>{ const {db,P,T}=await mixed(["n1"]); await save(db,P,"p1"); const z=nap(), A=open(hooked(db,{beforeSwitch:z.wait})); await settle(); z.armed=true; db.clock.now+=60000; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; add(T,"t1"); await T.drain(); const s=switches(db); z.wake(); await settle(); await A.drain(); const o=[{A:switches(db)-s,again:/3 times in a row/.test(tab(A).falls)}];
  for(const n of ["e1","e2","e3"]){ db.clock.now+=60000; const E=open(db); await settle(); const s0=switches(db); add(E,n); await E.drain(); o.push({edit:n,saves:switches(db)-s0,found:/no header named/.test(E.note()),again:/3 times in a row/.test(tab(E).falls)}); } return o; };
// B's save falls and stands; B sleeps before its second look at the header, and the older page saves meanwhile
S.fallover=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const P=open(db,null,{page:OLD}), b=nap(), B=open(hooked(db,{afterSwitch:b.wait})); await settle(); await save(db,B,"n1"); dupe(db); db.clock.now+=60000; b.armed=true; B.edit(()=>{}); await B.fireTimers(); const stood=wl(db), slept=!b.armed; db.clock.now+=11000; await save(db,P,"p1"); b.wake(); await settle(); const t=tab(B); await B.drain(); await save(db,B,"b2"); const D=open(db); await settle(); await save(db,D,"d1"); return {slept,stood,note:t.note.slice(0,75),B:t.falls,head:wl(db),shown:tab(B).falls.slice(0,60)}; };
// T sleeps before it writes its copy; another device saves whole meanwhile, with a fall; T's older lists land last. Then the older page saves
S.latecopy=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const P=open(db,null,{page:OLD}); let wake=null, armed=false; const T=open(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(p===COPY&&armed){ armed=false; await new Promise(r=>wake=r); } return d.set(x); }}); }})); await settle(); await save(db,T,"n1"); armed=true; db.clock.now+=60000; add(T,"t1"); await T.fireTimers(); dupe(db); db.clock.now+=11000; const D=open(db); await settle(); D.edit(()=>{}); await D.drain(); const stood=[wl(db),copyw(db),D.store.has("bd_ledger_v1_store_warnings")]; const rev=head(db).rev; wake(); await settle(); await T.drain(); const late=[wl(db),copyw(db)], more=head(db).rev-rev; await save(db,P,"p1"); const D2=open(db,D); await settle(); await save(db,D2,"d2"); return {stood,late,more,now:wl(db)}; };
// the same with a stray in the store, and the copy's second write refused: the stray is merged all the same
S.latestray=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let wake=null, armed=false; const T=open(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(p===COPY&&armed){ armed=false; await new Promise(r=>wake=r); } return d.set(x); }}); }})); await settle(); await save(db,T,"n1"); armed=true; add(T,"t1"); await T.fireTimers(); db.clock.now+=11000; const D=open(db); await settle(); add(D,"d1"); await D.drain(); const rev=head(db).rev+1; db.docs.set(`ledger_chunks/${rev}_0_stray`,{i:0,n:1,rev,writer:"stray",saved_at:new Date(db.clock.now).toISOString(),data:JSON.stringify(book(["s1","z9"],["f1"],{rev}))}); let k=0; db.failSet=p=>p===COPY&&k++>0; wake(); await settle(); const note=T.note(); db.failSet=null; await T.drain(); return {note,held:(await held(db)).calls}; };
// the switch stood though its answer was lost, the copy was refused and the page closed: this browser still has the fall when an older page saved next
S.lostanswer=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let on=false; const P=open(db,null,{page:OLD}), T=open(hooked(db,{afterSwitch:async()=>{ if(on){ on=false; throw down("unavailable"); } }})); await settle(); await save(db,T,"n1"); dupe(db); on=true; db.failSet=p=>p===COPY; db.clock.now+=60000; T.edit(()=>{}); await T.fireTimers(); await settle(); const stood=wl(db); db.failSet=null; await save(db,P,"p1"); const R=open(db,T); await settle(); return {on,stood,shown:/took records out/.test(sees(R).falls)}; };
// a press on a warning no header ever carried (the page gone, the older page saved again): the next load saves once for the press, and no later one does
S.pressleft=async()=>{ const {db,P,T}=await mixed(["n1"]); await save(db,P,"p1"); const R=open(db,T); await settle(); await press(R,"ledgerWarnBtn"); await save(db,P,"p2"); const s0=switches(db), R2=open(db,R); await settle(); await R2.drain(); const s1=switches(db), R3=open(db,R2); await settle(); await R3.drain(); return {left:R3.store.has("bd_ledger_v1_store_warnings"),saves:[s1-s0,switches(db)-s1],warn:sees(R3).warn}; };
// B's save makes calls fall and is slow at its copy; the stalled A lands over it, merges it and saves without the fall; then B's copy lands
const fallkept=async shut=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const a=nap(), b=nap(); let closed=false; const A=open(hooked(db,{beforeSwitch:a.wait})), B=open(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return p===COPY?Object.assign({},d,{set:async x=>{ await b.wait(); return d.set(x); }}):p==="cockpit/ledger"?Object.assign({},d,{set:async x=>{ if(closed) await new Promise(()=>{}); return d.set(x); }}):d; }})); await settle(); await save(db,B,"n1"); db.clock.now+=11000; a.armed=true; add(A,"a1"); await A.fireTimers(); db.clock.now+=11000; dupe(db); b.armed=true; B.edit(()=>{}); await B.fireTimers(); const stood=wl(db), slept=!b.armed; db.clock.now+=11000; a.wake(); await settle(); await A.drain(); const over=wl(db); closed=shut; b.wake(); await settle(); if(!shut) await B.drain(); const soon=wl(db), left=/fall/.test(B.store.get("bd_ledger_v1_store_warnings")||""); db.leases.clear(); db.clock.now+=60000; const E=open(db); await settle(); await save(db,E,"e1"); return {slept,stood,over,soon,left,end:[wl(db),copyw(db)]}; };
S.fallkept=()=>fallkept(false); S.fallkeptshut=()=>fallkept(true);
// T sleeps at its look; B dismisses the fall whole; the stalled A lands over B and closes; T wakes and finds A's header standing
S.diskept=async()=>{ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const l=nap(), a=nap(), T=open(hooked(db,{look:l.wait})); await settle(); T.edit(()=>{}); await T.drain(); db.clock.now+=60000; l.armed=true; add(T,"t1"); await T.fireTimers(); db.clock.now+=11000; let n=0; const A=open(hooked(db,{beforeSwitch:async()=>{ await a.wait(); if(++n>1) await new Promise(()=>{}); }})), B=open(db); await settle(); a.armed=true; add(A,"a1"); await A.fireTimers(); const asleep=!l.armed&&!a.armed;
  db.clock.now+=11000; await press(B,"ledgerWarnBtn"); await B.fireTimers(); const stood=wl(db); a.wake(); await settle(); const over=wl(db); db.leases.clear(); db.clock.now+=5000; l.wake(); await settle(); await T.drain(); db.clock.now+=60000; const E=open(db); await settle(); add(E,"e1"); await E.drain(); const D=open(db); await settle(); return {asleep,stood,over,end:[wl(db),copyw(db)],shown:tab(D).falls}; };
// a fall whose confirming read gets no answer: what its line says of the save before it
S.unsurefall=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let lost=0, arm=false; const T=open(hooked(db,{afterSwitch:async()=>{ if(arm){ arm=false; lost=99; } },get:async p=>{ if(lost>0&&p==="cockpit/ledger"){ lost--; throw down("unavailable"); } }})); await settle(); await save(db,T,"n1"); dupe(db); arm=true; db.clock.now+=60000; T.edit(()=>{}); await T.fireTimers(); return {falls:sees(T).falls,kept:head(db).kept.map(k=>k.rev),was:head(db).warnings[0].rev_before}; };
// this build's first save lands between a loading page's read of the header and its read of the copy
S.firstrace=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const c=nap(), D=open(db); await settle(); c.armed=true; const R=open(hooked(db,{get:async p=>{ if(p===COPY) await c.wait(); }})); await settle(); await save(db,D,"n1"); const before=wl(db); c.wake(); await settle(); const r=tab(R).falls; await save(db,R,"r1"); return {before,R:r,head:wl(db)}; };
// the copy's question, or its write, is never answered: the next save goes out all the same
S.copyhang=async()=>{ const o={}; for(const k of ["get","set"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); let on=true; const D=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return p!==COPY?d:Object.assign({},d,{[k]:async x=>on?new Promise(()=>{}):d[k](x)}); }}); on=false; const T=makeTab(D); await settle(); add(T,"n0"); await T.drain(); on=true; add(T,"n1"); await T.drain(); on=false;
  for(const n of ["n2","n3","n4"]){ db.clock.now+=60000; add(T,n); await T.drain(); } o[k]={held:(await held(db)).calls,saving:T.ev("ledgerStoreSaving"),note:T.note().slice(0,60)}; } return o; };
// after the older page's save the lists come from a copy the browser saved earlier: that is no whole read (835 1(d))
S.cachedlists=async()=>{ const o={}; for(const how of ["stale","absent"]){ const db=makeDb(); seeded(db,15,twice("s1"),["f1"]); const P=open(db,null,{page:OLD}), T=open(db); await settle(); await save(db,T,"n1"); const stale={exists:true,data:()=>({build:head(db).build,newest:head(db).build,kept:[],warnings:[],gone:[],found:[]})}; for(const n of ["n2","n3"]) await save(db,T,n); const was=[head(db).kept.length,head(db).warnings.map(f=>f.kind)]; await save(db,P,"p1"); const rev=head(db).rev; const R=makeTab(cached(db,p=>p===COPY?(how==="stale"?stale:GONE):null)); await settle(); await R.drain(); await save(db,R,"r1"); const h=head(db); o[how]={was,wrote:h.rev!==rev,kept:(h.kept||[]).length,warnings:(h.warnings||[]).map(f=>f.kind),note:R.note().slice(0,200)}; } return o; };
// the stop's write of the copy lands after another device's whole save (a fall, or a press on Dismiss); then an older page saves
S.stoplate=async()=>{ const o={}; for(const how of ["fall","dismissed"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const P=open(db,null,{page:OLD}); let wake=null, armed=true, n=4;
  const slow=Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(p===COPY&&armed&&(x.warnings||[]).some(f=>f.kind==="again")){ armed=false; await new Promise(r=>wake=r); } return d.set(x); }}); }});
  const T=open(hooked(slow,{look:async()=>{ if(n>0){ const h=head(db), L=book(["s1","x"+n],["f1"],{rev:h.rev}); db.docs.set(`ledger_chunks/${h.rev}_0_pl${n}`,{i:0,n:1,rev:h.rev,writer:"pl"+n--,saved_at:new Date(db.clock.now).toISOString(),data:JSON.stringify(L)}); } }})), D0=open(db); await settle();
  if(how==="dismissed"){ await save(db,D0,"d0"); dupe(db); db.clock.now+=60000; D0.edit(()=>{}); await D0.drain(); }
  db.clock.now+=60000; add(T,"n1"); for(let k=0;k<40&&!wake&&T.timers.size;k++) await T.drain(1); const slept=!!wake; db.clock.now+=11000; const D=open(db,D0); await settle(); if(how==="dismissed") await press(D,"ledgerWarnBtn"); else { dupe(db); D.edit(()=>{}); } await D.drain(); if(wake) wake(); await settle(); await T.drain(); const kept=[head(db).kept.length,db.docs.get(COPY).kept.length];
  await save(db,P,"p1"); const D2=open(db,D); await settle(); await D2.drain(); await save(db,D2,"d2"); o[how]={slept,kept,end:wl(db).map(f=>[f[0],f[2]]).sort()}; } return o; };
// a header put back by hand: `kept` names every newer set, or nothing names them
S.handput=async()=>{ const o={}; for(const how of ["asis","kept","bare"]){ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const T=open(db); await settle(); for(const n of ["n1","n2","n3"]) await save(db,T,n); const h=head(db), k=h.kept[1], live={rev:h.rev,writer:h.writer,chunks:h.chunks,saved_at:h.saved_at,replaced_at:h.saved_at,calls:h.calls,fills:h.fills,claims:h.claims};
  db.docs.set("cockpit/ledger",Object.assign(how==="asis"?{...h}:{},{rev:k.rev,writer:k.writer,chunks:k.chunks,length:db.docs.get(chunkId(k,0)).data.length,saved_at:k.saved_at,calls:k.calls,fills:k.fills,claims:k.claims},how!=="bare"?{kept:h.kept.filter(x=>x.rev>k.rev).concat([live])}:{})); const R=open(db); await settle(); const warn=sees(R).warn; await save(db,R,"r1"); o[how]={warn,held:await held(db),warnings:head(db).warnings.length}; } return o; };
// page closed at the look: what its header alone carried is in the copy already. Then the older page saves. a: its save falls; b: it carries a dismissal
S.copyfirst=async()=>{ const o={}; for(const k of ["fall","dismissal"]){ const db=makeDb(); seeded(db,15,[twin("P1","2026-11-08"),twin("P2","2026-11-09"),"s1"],["f1"]); const P=open(db,null,{page:OLD}); let hang=k==="fall"; const T=open(hooked(db,{look:async()=>{ if(hang) await new Promise(()=>{}); }})); await settle(); T.edit(()=>{}); await T.fireTimers(); if(k==="dismissal"){ await T.drain(); hang=true; await press(T,"ledgerWarnBtn"); await T.fireTimers(); }
  await save(db,P,"p1"); const R=open(db); await settle(); await save(db,R,"r1"); o[k]=head(db).warnings.map(f=>[f.kind,!!f.dismissed_at]); } return o; };
// the same with the copy refused: this browser still has its part
S.copyrefused=async()=>{ const o={}; for(const k of ["fall","dismissal"]){ const db=makeDb(); seeded(db,15,[twin("P1","2026-11-08"),twin("P2","2026-11-09"),"s1"],["f1"]); const P=open(db,null,{page:OLD}), T=open(db); await settle(); db.failSet=p=>k==="fall"&&p===COPY; T.edit(()=>{}); await T.drain(); if(k==="dismissal"){ db.failSet=p=>p===COPY; await press(T,"ledgerWarnBtn"); await T.drain(); } db.failSet=null;
  await save(db,P,"p1"); const R=open(db,T); await settle(); await save(db,R,"r1"); o[k]={head:head(db).warnings.filter(f=>f.kind==="fall").map(f=>!!f.dismissed_at),left:R.store.has("bd_ledger_v1_store_warnings")}; } return o; };
// the older page and this one are two tabs of ONE browser: a set this page wrote, the page asleep at its switch for eleven minutes; and what the older page's journal named before
S.oldshare=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const z=nap(), T=open(hooked(db,{beforeSwitch:z.wait})), P=open(db,null,{page:OLD}); share(T,P); await settle(); await save(db,T,"n1"); z.armed=true; db.clock.now+=60000; add(T,"n2"); await T.fireTimers(); const asleep=!z.armed; db.clock.now+=11*60000; add(P,"p1"); await P.drain(); z.wake(); await settle(); await T.drain(); const R=open(db); await settle(); await save(db,R,"r1"); return {asleep,held:await held(db)}; };
S.oldjournal=async()=>{ const db=makeDb(); seeded(db,15,["s1"],["f1"]); const w="cutshort00", at=db.clock.now-15*DAY; db.docs.set("ledger_chunks/9_0_"+w,{i:0,n:1,rev:9,writer:w,saved_at:new Date(at).toISOString(),data:JSON.stringify(book(["s1"],["f1"],{rev:9}))}); const o={}, was=JSON.stringify([{rev:9,w,n:1,at,tab:"gone"}]), OLDKEY="bd_ledger_v1_store_journal", NEWKEY="bd_ledger_v1_store_sets";
  // a browser that has a list of this build's too (its entry is young), and one that refuses the new key when the page opens
  const mine={rev:8,w:"mineyoung0",n:1,at:db.clock.now,tab:"gone"}, T=makeTab(db,{local:{[OLDKEY]:was,[NEWKEY]:JSON.stringify([mine])}}); await settle(); o.joined=[T.store.has(OLDKEY),JSON.parse(T.store.get(NEWKEY)).map(e=>e.w)];
  const F=makeTab(db,{local:{[OLDKEY]:was},lsFail:k=>k===NEWKEY}); await settle(); o.refused=F.store.has(OLDKEY);
  await save(db,T,"n1"); const there=()=>setKeys(db).includes("9|"+w); o.there=[there()]; db.clock.now+=14*DAY; await save(db,T,"n2"); o.there.push(there()); return o; };
// what stays possible: the older page's browser is full, so it writes from its older copy over what this build saved
S.oldfull=async()=>{ const {db,P,T}=await mixed(["n1"]); P.ls.fail=()=>true; await save(db,P,"p1"); await save(db,P,"p2"); const R=open(db,T); await settle(); const o={held:await held(db),tab:sees(R)}; await save(db,R,"r1"); o.then=await held(db); return o; };
"""


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return runner(tmp_path_factory, SCENARIOS)


def test_e_an_older_page_that_saved_last_is_said_at_the_load_and_carried_by_the_next_save(run):
    o = run("oldsaves")
    assert o["old"] == {"build": None, "kept": None, "warnings": None, "gone": True}      # what the older page does today
    assert o["load"]["warn"] and not o["load"]["hidden"] and o["load"]["writes"] == 0
    assert "Reload every open Cockpit, on each device you opened it on" in o["load"]["falls"]
    n = o["next"]
    assert n["warn"] and n["build"] and n["ids"] == [["old_build", n["old"]]]
    _keeps(n["held"], ["n1", "n2", "n3", "p1", "r1", "s1"])


def test_e_the_sets_its_header_dropped_are_kept_from_the_day_they_are_found_missing(run):
    o = run("oldsaves")
    n = o["next"]
    assert n["kept"] == n["was"] + [n["old"]] and n["found"] == 0 and n["saves"] == 1      # listed, and no look takes one up
    assert n["dated"] == 1
    assert o["young"] == 1 and o["due"] == len(n["kept"])


def test_e_a_dismissal_holds_on_every_device_and_a_later_save_of_the_older_page_warns_anew(run):
    o = run("olddismiss")
    assert o["D"] and o["R"] and o["pressed"] and o["reload"] and o["head"] == [True] and o["D2"] and o["fresh"]
    assert o["anew"]["warn"] and o["anew"]["falls"].count("An older Cockpit saved last") == 1


def test_e_no_warning_before_the_first_save_of_a_build_that_leaves_its_mark(run):
    o = run("oldalone")
    assert o["a"]["hidden"] and o["b"]["hidden"] and o["head"] == [] and o["newest"]


def test_e_the_same_between_two_builds_that_both_leave_their_mark(run):
    o = run("laterbuild")
    assert not o["first"] and o["newest"] == [True, True]
    assert o["after"]["warn"] and o["after"]["falls"].count("An older Cockpit") == 1 and o["mine"] is False and o["kept"] == 3 and o["head"] == ["old_build"]
    _keeps(o["held"], ["l1", "m1", "n1", "n2", "n3", "n4", "s1"])


def test_e_lists_that_do_not_answer_are_a_store_not_read_whole(run):
    o = run("nocopyread")
    assert "could not read the private store" in o["boot"]
    assert "store: NOT SAVED" in o["note"] and o["same"] and "r1" in o["local"]


def test_e_a_copy_that_cannot_be_written_is_said_and_written_by_the_next_save(run):
    o = run("nocopywrite")
    _keeps(o["a"]["held"], ["n1", "s1"])
    assert "the copy of this save's lists was not written (unavailable); the next save writes it again" in o["a"]["note"] and not o["a"]["copy"]
    assert o["same"] and "was not written" not in o["note"]


def test_e_a_header_put_back_by_hand_is_obeyed_where_it_names_every_newer_set(run):
    o = run("handput")
    for how in ("asis", "kept"):                       # the header as it stood with the old set's own fields, or those and `kept` alone
        assert not o[how]["warn"] and o[how]["warnings"] == 0
        _keeps(o[how]["held"], ["n1", "r1", "s1"])
    _keeps(o["bare"]["held"], ["n1", "n2", "n3", "r1", "s1"])                   # nothing names them: merged back in


def test_e_a_page_closed_at_its_look_has_left_its_warnings_and_dismissals_in_the_copy(run):
    assert run("copyfirst") == {"fall": [["fall", False], ["old_build", False]], "dismissal": [["fall", True], ["old_build", False]]}


def test_e_with_the_copy_refused_this_browser_still_holds_its_part(run):
    assert run("copyrefused") == {"fall": {"head": [False], "left": False}, "dismissal": {"head": [True], "left": False}}


def test_e_an_older_page_in_the_same_browser_does_not_reach_this_builds_sets(run):
    """Its sweep deletes any other tab's set after ten minutes: a sleeping tab would then name chunks that are gone."""
    o = run("oldshare")
    assert o["asleep"]
    _keeps(o["held"], ["n1", "n2", "p1", "r1", "s1"])


def test_c_what_an_earlier_builds_journal_named_is_swept_by_the_14_day_rule(run):
    assert run("oldjournal") == {"joined": [False, ["mineyoung0", "cutshort00"]], "refused": True,
                                 "there": [True, False]}       # its date is a device's: the 14 days start at the first save that knows the store's time (843 item 2(c))


def test_e_what_an_older_page_can_still_do(run):
    """Not shut, and in the PR's table: an older page whose browser is full writes its own copy over the store. The page
    says that an older one saved last; the records are where that page left them."""
    o = run("oldfull")
    assert "n1" not in o["held"]["calls"] and o["tab"]["warn"]


def test_e_a_warning_two_pages_date_differently_makes_no_save_of_its_own(run):
    o = run("twodates")
    assert o[0] == {"A": 2, "again": False}                                    # its own, and one for the save it had landed over
    assert [(x["saves"], x["found"], x["again"]) for x in o[1:]] == [(1, False, False)] * 3


def test_d_a_fall_that_stood_is_told_though_an_older_page_saved_before_it_was_confirmed(run):
    o = run("fallover")
    assert o["slept"] and o["stood"][0][0] == "fall" and "took records out" in o["B"] and "stays in the store until" in o["B"]
    assert [w[0] for w in o["head"]] == ["fall", "old_build"]


def test_e_a_copy_written_late_does_not_take_a_later_saves_warning_away(run):
    o = run("latecopy")
    assert o["stood"][0] == o["stood"][1] == o["late"][1] and o["stood"][0][0][0] == "fall" and not o["stood"][2] and o["more"] == 0
    assert [w[0] for w in o["now"]] == ["fall", "old_build"]


def test_e_no_warning_where_this_builds_first_save_lands_between_two_reads(run):
    assert run("firstrace") == {"before": [], "R": "", "head": []}


def test_e_a_copy_that_is_refused_does_not_keep_a_found_save_from_being_merged(run):
    o = run("latestray")
    assert "did not say whether" not in o["note"] and o["held"] == ["d1", "n1", "s1", "t1", "z9"]


def test_d_a_fall_whose_switch_stood_without_an_answer_stays_in_this_browser(run):
    o = run("lostanswer")
    assert not o["on"] and o["stood"][0][0] == "fall" and o["shown"]


def test_e_a_press_no_header_can_carry_is_not_saved_for_at_every_load(run):
    assert run("pressleft") == {"left": True, "saves": [1, 0], "warn": True}


def test_e_a_copy_that_is_never_answered_does_not_hold_the_next_save_back(run):
    for how, o in run("copyhang").items():
        assert o["held"] == ["n0", "n1", "n2", "n3", "n4", "s1"] and not o["saving"], how


def test_835_lists_from_a_copy_the_browser_saved_earlier_are_no_whole_read(run):
    for how, o in run("cachedlists").items():
        assert not o["wrote"] and "did not confirm its answer" in o["note"], how


def test_d_a_fall_in_the_copy_alone_outlives_the_later_saves_header(run):
    o = run("fallkept")
    assert o["slept"] and o["stood"][0][0] == "fall" and o["over"] == [] and not o["left"]
    assert [w[0] for w in o["soon"]] == [w[0] for w in o["end"][0]] == [w[0] for w in o["end"][1]] == ["fall"]      # its own next save carries it


def test_d_the_same_fall_when_the_page_closes_before_its_next_save(run):
    o = run("fallkeptshut")
    assert o["over"] == o["soon"] == [] and not o["left"] and [w[0] for w in o["end"][0]] == [w[0] for w in o["end"][1]] == ["fall"]


def test_835_a_dismissal_in_the_copy_alone_outlives_the_later_saves_header(run):
    o = run("diskept")
    assert o["asleep"] and [bool(w[2]) for w in o["stood"]] == [True] and [bool(w[2]) for w in o["over"]] == [False]
    assert [bool(w[2]) for w in o["end"][0] + o["end"][1]] == [True, True] and o["shown"] == ""


def test_d_a_falls_line_says_where_the_save_before_it_is_from_the_first(run):
    o = run("unsurefall")
    assert o["was"] in o["kept"] and "took records out" in o["falls"]
    assert "stays in the store until" in o["falls"] and "no longer kept" not in o["falls"]


def test_835_the_stops_late_write_of_the_copy_takes_no_list_of_a_later_save(run):
    o = run("stoplate")
    for how, x in o.items():
        assert x["slept"] and x["kept"][0] == x["kept"][1], (how, x)
        assert x["end"] == [["again", False], ["fall", how == "dismissed"], ["old_build", False]], (how, x)
