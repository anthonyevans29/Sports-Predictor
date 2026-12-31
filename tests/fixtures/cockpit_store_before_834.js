// The Cockpit's ledger store as tools/cockpit.html held it at de076bdd, before addendum 834 item 1 (#1399): the code from
// `let dbNS=null` to `ledgerStoreBoot();`, its comment lines left out. tests/test_cockpit_store_834.py runs each path of
// #1399 on it to show the record it lost. Frozen: never edited, never loaded by the page.
let dbNS=null, ledgerStoreState="loading", ledgerStoreTimer=null, ledgerStoreSaving=false, ledgerStorePending=false;
let ledgerStoreRev=null;
let ledgerStoreSeen;
let ledgerLocalRev=0;          // the local copy's rev (2(a): "+1 on every saveLedger")
let ledgerQueued=0;            // 2(b): saveLedger calls while the store is loading
let ledgerKnown=new Map();     // each record's body as this page last saved or loaded it (the updated_at stamp's base)
const LEDGER_CHUNK=120000, LEDGER_SET_ASIDE_KEY="bd_ledger_v1_set_aside";
const LEDGER_JOURNAL_KEY="bd_ledger_v1_store_journal", LEDGER_JOURNAL_AGE=10*60*1000, LEDGER_TRIES=3;
function ledgerToken(){ return Math.random().toString(36).slice(2,8)+Date.now().toString(36).slice(-4); }
const LEDGER_TAB=ledgerToken();   // this page load (a journal entry of another tab may still be mid-write)
function storeNote(t){ const el=$("ledgerStoreNote"); if(el) el.textContent=t; }
function ledgerRevOf(x){ const r=Math.floor(Number(x&&x.rev)); return isFinite(r)&&r>0?r:0; }
function ledgerHeadRev(h){ return h?ledgerRevOf(h):null; }
function ledgerHeadId(h){ return h?`${h.rev==null?"v2":ledgerRevOf(h)}|${h.writer||h.saved_at||""}`:null; }
function ledgerChunkId(rev,i,w){ return rev==null?`ledger_chunks/${i}`:w?`ledger_chunks/${rev}_${i}_${w}`:`ledger_chunks/${rev}_${i}`; }
function ledgerTorn(msg){ const e=new Error(msg); e.torn=true; return e; }
function ledgerRecKey(x,kind){
  if(x&&typeof x==="object"&&x.id!=null) return `id:${x.id}`;
  return kind==="calls"&&x&&typeof x==="object"?`key:${callKey(x)}`:`json:${JSON.stringify(x)}`;
}
function ledgerRecBody(x){ if(!x||typeof x!=="object") return JSON.stringify(x); const {updated_at,tz_audit,...rest}=x; return JSON.stringify(rest); }
function ledgerRemember(L){
  ledgerKnown=new Map();
  for(const kind of ["calls","fills"]) for(const x of ((L&&L[kind])||[])) ledgerKnown.set(kind+"|"+ledgerRecKey(x,kind),ledgerRecBody(x));
}
function ledgerStamp(L,at){
  let n=0;
  for(const kind of ["calls","fills"]) for(const x of ((L&&L[kind])||[])){ if(!x||typeof x!=="object") continue;
    if(ledgerKnown.get(kind+"|"+ledgerRecKey(x,kind))!==ledgerRecBody(x)){ x.updated_at=at; n++; } }
  return n;
}
function ledgerSaveLocal(L,opts){
  const at=new Date().toISOString();
  if(!(opts&&opts.noStamp)) ledgerStamp(L,at);
  L.rev=Math.max(ledgerRevOf(L),ledgerLocalRev)+1; L.updated_at=at; ledgerLocalRev=L.rev;
  const d=_saveLedgerLocal(L); ledgerRemember(L); return d;
}
function ledgerLocalNow(){
  if(storageOK||!window.__ledgerMem) return loadLedger();
  const L=JSON.parse(JSON.stringify(window.__ledgerMem)); L.meta=L.meta||{}; L.meta.policy_version=POLICY_VERSION; return labelLegacy(L);
}
function ledgerParse(text){ let L; try{ L=JSON.parse(text); }catch(e){ return null; } return L&&Array.isArray(L.calls)?L:null; }
function ledgerPick(s,l,kind){
  const ts=Date.parse(s&&s.updated_at), tl=Date.parse(l&&l.updated_at); let x;
  if(ledgerRecBody(s)===ledgerRecBody(l)) return {x:isFinite(tl)&&!(isFinite(ts)&&tl<=ts)?l:s,conflict:false};
  if(isFinite(ts)&&isFinite(tl)) x=tl>ts?l:s;
  else if(isFinite(tl)) x=l;
  else if(isFinite(ts)) x=s;
  else x=kind==="calls"?better(s,l):s;
  return {x,conflict:true};
}
function ledgerMergeList(sa,la,kind){
  const out=[], at=new Map(), stored=new Set(), r={fromStore:0,fromLocal:0,conflicts:0};
  for(const s of (sa||[])){ const k=ledgerRecKey(s,kind); if(!at.has(k)) at.set(k,out.length); stored.add(k); out.push(s); }
  const seen=new Set();
  for(const l of (la||[])){ const k=ledgerRecKey(l,kind);
    if(at.has(k)&&!seen.has(k)){ seen.add(k); const i=at.get(k), p=ledgerPick(out[i],l,kind); if(p.conflict) r.conflicts++; out[i]=p.x; }
    else { out.push(l); if(!at.has(k)){ at.set(k,out.length-1); r.fromLocal++; } seen.add(k); } }   // a same-side duplicate is kept; enforceLedger decides it as always
  for(const k of stored) if(!seen.has(k)) r.fromStore++;
  return {out,r};
}
function ledgerMerge(S,Lc){
  const L={...S,...Lc};                                    // any other top-level field: this page's over the store's
  const sm=S.meta||{}, lm=Lc.meta||{};
  L.meta={...sm,...lm,policy_version:POLICY_VERSION};
  if(sm.auto_claims||lm.auto_claims) L.meta.auto_claims=[...new Set([...(sm.auto_claims||[]),...(lm.auto_claims||[])])];
  if(sm.b_shadow||lm.b_shadow) L.meta.b_shadow={...(sm.b_shadow||{}),...(lm.b_shadow||{})};
  const c=ledgerMergeList(S.calls,Lc.calls,"calls"); L.calls=c.out;
  let f={r:{fromStore:0,fromLocal:0,conflicts:0}};
  if(Array.isArray(S.fills)||Array.isArray(Lc.fills)){ f=ledgerMergeList(S.fills,Lc.fills,"fills"); L.fills=f.out; }
  if(Array.isArray(S.system_picks)||Array.isArray(Lc.system_picks)){       // a harvest cache keyed sport|date|home|away
    const pk=g=>[g.sport,g.date,g.home,g.away].join("|"), m=new Map();
    for(const g of (S.system_picks||[])) m.set(pk(g),g); for(const g of (Lc.system_picks||[])) m.set(pk(g),g);
    L.system_picks=[...m.values()]; }
  L.rev=Math.max(ledgerRevOf(S),ledgerRevOf(Lc));
  return {L,calls:c.r,fills:f.r};
}
function ledgerMergeText(m,hRev){
  return ` · merged with the store's rev ${hRev} by id: ${m.calls.fromStore} call(s) and ${m.fills.fromStore} fill(s) came from the store, `
    +`${m.calls.fromLocal} call(s) and ${m.fills.fromLocal} fill(s) from this page, ${m.calls.conflicts+m.fills.conflicts} differing version(s) decided by the newer updated_at`;
}
function ledgerAsideStore(aside,meta){
  const n=aside.calls.length+aside.fills.length;
  if(!n) return {n:0,failed:false};
  try{ let prev=null; try{ prev=JSON.parse(localStorage.getItem(LEDGER_SET_ASIDE_KEY)||"null"); }catch(e){ prev=null; }
    const out={};
    for(const kind of ["calls","fills"]){ const m=new Map(); for(const x of ((prev&&Array.isArray(prev[kind]))?prev[kind]:[]).concat(aside[kind])) m.set(ledgerRecKey(x,kind),x); out[kind]=[...m.values()]; }
    localStorage.setItem(LEDGER_SET_ASIDE_KEY,JSON.stringify({set_aside_at:new Date().toISOString(),...meta,...out})); }
  catch(e){ return {n,failed:true}; }
  return {n,failed:false};
}
function ledgerAsideFailText(n){ return `SET-ASIDE FAILED (browser storage full) — ${n} records kept in the ledger`; }
function ledgerAsideFailed(n){ const e=new Error(ledgerAsideFailText(n)); e.asideFailed=true; e.n=n; return e; }
function ledgerMergeSave(S,local){
  const m=ledgerMerge(S,local);
  const probe={calls:m.L.calls.slice(),fills:Array.isArray(m.L.fills)?m.L.fills.slice():m.L.fills}; enforceLedger(probe);
  const keep={calls:new Set(probe.calls),fills:new Set(probe.fills||[])};
  const gone={calls:m.L.calls.filter(x=>!keep.calls.has(x)),fills:(m.L.fills||[]).filter(x=>!keep.fills.has(x))};
  const a=ledgerAsideStore(gone,{reason:"collapsed by the page's enforceLedger after an id-merge with the store",store_rev:ledgerRevOf(S),local_rev:ledgerRevOf(local)});
  if(a.failed) throw ledgerAsideFailed(a.n);
  const n=a.n, d=ledgerSaveLocal(m.L,{noStamp:true});
  const collapse=d&&d.total?dedupeNote(d)+` after the id-merge: the page's collapse rule kept one copy per position (graded first, then the earliest capture); `
    +`the other ${n} copy(ies) set aside in this browser (${LEDGER_SET_ASIDE_KEY}), not in the store`:"";
  return {L:m.L,m,d,collapse};
}
function ledgerRerender(){ try{ renderProgress(); if(typeof renderLedger==="function") renderLedger(); }catch(e){ console.log("ledger re-render",e); } }
async function ledgerHead(){ const s=await dbNS.doc("cockpit/ledger").get(); const d=s.exists?(s.data()||{}):null;
  return d&&(d.chunks!=null||d.rev!=null)?d:null; }
async function ledgerStoreRead(h){
  if(h===undefined) h=await ledgerHead();
  if(!h) return null;
  const n=+h.chunks||0, rev=h.rev==null?null:ledgerRevOf(h), w=h.writer||null; let txt="";
  for(let i=0;i<n;i++){ const c=await dbNS.doc(ledgerChunkId(rev,i,w)).get();
    if(!c.exists) throw ledgerTorn(`chunk ${i} of ${n} missing`);
    const d=c.data()||{};
    if(w&&(d.writer!==w||ledgerRevOf(d)!==rev||+d.i!==i)) throw ledgerTorn(`chunk ${i} of ${n} is not the header's write`);
    txt+=d.data||""; }
  if(h.length!=null&&txt.length!==+h.length) throw ledgerTorn(`stored length ${txt.length} ≠ header ${h.length}`);
  return {text:txt,saved_at:h.saved_at||null,chunks:n,rev:ledgerHeadRev(h),legacy:h.rev==null};
}
function ledgerJournal(){ try{ const j=JSON.parse(localStorage.getItem(LEDGER_JOURNAL_KEY)||"[]"); return Array.isArray(j)?j:[]; }catch(e){ return []; } }
function ledgerJournalSet(j){ try{ if(j.length) localStorage.setItem(LEDGER_JOURNAL_KEY,JSON.stringify(j)); else localStorage.removeItem(LEDGER_JOURNAL_KEY); }catch(e){} }
function ledgerJournalDrop(w){ ledgerJournalSet(ledgerJournal().filter(e=>e&&e.w!==w)); }
async function ledgerDeleteSet(rev,w,n){ let left=0; for(let k=0;k<n;k++){ try{ await dbNS.doc(ledgerChunkId(rev,k,w)).delete(); }catch(e){ left++; } } return left; }
async function ledgerJournalSweep(liveW){
  let left=0, swept=0; const now=Date.now();
  for(const e of ledgerJournal()){ if(!e||e.w===liveW) continue;
    if(e.tab!==LEDGER_TAB&&!(now-(+e.at||0)>LEDGER_JOURNAL_AGE)) continue;
    const l=await ledgerDeleteSet(e.rev,e.w,+e.n||0); left+=l; if(!l){ ledgerJournalDrop(e.w); swept++; } }
  return {left,swept};
}
async function ledgerStorePut(L,old,opts){
  const rev=ledgerRevOf(L), txt=JSON.stringify(L), n=Math.max(1,Math.ceil(txt.length/LEDGER_CHUNK)), at=new Date().toISOString(), w=ledgerToken();
  ledgerJournalSet(ledgerJournal().concat([{rev,w,n,at:Date.now(),tab:LEDGER_TAB}]));
  const renew=opts&&opts.renew;
  const lose=async(leaseLost)=>{ if(!(await ledgerDeleteSet(rev,w,n))) ledgerJournalDrop(w); return {lost:true,leaseLost:!!leaseLost,at,rev,n}; };
  for(let i=0;i<n;i++){
    if(renew&&i>0&&!(await renew())) return lose(true);
    await dbNS.doc(ledgerChunkId(rev,i,w)).set({i,n,rev,writer:w,saved_at:at,data:txt.slice(i*LEDGER_CHUNK,(i+1)*LEDGER_CHUNK)}); }
  if(renew&&!(await renew())) return lose(true);
  if(ledgerHeadId(await ledgerHead())!==ledgerHeadId(old)) return lose();
  const head={rev,writer:w,chunks:n,length:txt.length,saved_at:at,policy_version:POLICY_VERSION,calls:(L.calls||[]).length,fills:(L.fills||[]).length};
  await dbNS.doc("cockpit/ledger").set(head);
  const me=ledgerHeadId(head); ledgerStoreSeen=me;            // "the rev this page ... last wrote"
  if(ledgerHeadId(await ledgerHead())!==me) return lose();
  ledgerJournalDrop(w); ledgerStoreRev=rev;
  let left=0;
  if(old&&!(opts&&opts.keepOld)) left+=await ledgerDeleteSet(old.rev==null?null:ledgerRevOf(old),old.writer||null,+old.chunks||0);
  const sw=await ledgerJournalSweep(w); left+=sw.left;
  return {at,n,bytes:txt.length,rev,left,swept:sw.swept};
}
async function ledgerStoreSync(leased){
  const merges=[]; let changed=0;
  for(let attempt=1;;attempt++){
    const h=await ledgerHead(), hRev=ledgerHeadRev(h), hid=ledgerHeadId(h);
    let L, torn=null;
    if(hid!==ledgerStoreSeen){
      let S=null;
      try{ const got=await ledgerStoreRead(h); S=got?ledgerParse(got.text):null;
        if(h&&!S) throw ledgerTorn(`the store's rev ${hRev} does not read as a ledger`); }
      catch(e){ if(!(e&&e.torn)) throw e;
        if(ledgerHeadId(await ledgerHead())!==hid){ if(attempt<LEDGER_TRIES){ changed++; continue; } throw e; }
        torn=e; }
      L=ledgerLocalNow();
      if(S){ const r=ledgerMergeSave(S,L); L=r.L; merges.push(ledgerMergeText(r.m,hRev)+r.collapse); ledgerRerender(); }   // rev+1 over both sides
      if(!torn) ledgerStoreSeen=hid; ledgerStoreRev=hRev;
    } else L=ledgerLocalNow();
    if(ledgerRevOf(L)<=(hRev||0)){ L.rev=hRev; ledgerSaveLocal(L,{noStamp:true}); }     // the written rev is above the header's
    const w=await ledgerStorePut(L,h,{keepOld:!!torn,renew:leased?ledgerLeaseRenew:null});
    w.merge=merges.join(""); w.changed=changed; w.torn=torn;
    if(w.lost){ changed++; w.changed=changed; if(!leased&&attempt<LEDGER_TRIES) continue; }
    return w;
  }
}
const LEDGER_LEASE_TTL=10000, LEDGER_LEASE_RETRIES=5, LEDGER_LEASE_WAIT=2000;
let ledgerLeaseAt=0;
function ledgerHasLease(){ try{ return typeof dbNS.doc("cockpit/ledger").acquire==="function"; }catch(e){ return false; } }
async function ledgerLeaseAcquire(){
  const r=(await dbNS.doc("cockpit/ledger").acquire({holder:LEDGER_TAB,ttlMs:LEDGER_LEASE_TTL}))||{acquired:false};
  if(r.acquired) ledgerLeaseAt=Date.now();
  return r;
}
async function ledgerLeaseRenew(){ if(Date.now()-ledgerLeaseAt<LEDGER_LEASE_TTL/2) return true; return !!(await ledgerLeaseAcquire()).acquired; }
function ledgerLeaseWaitMs(r){ const exp=Date.parse(r&&r.expiresAt); return isFinite(exp)?Math.min(LEDGER_LEASE_WAIT,Math.max(0,exp-Date.now())):LEDGER_LEASE_WAIT; }
async function ledgerStoreLeased(){
  if(!ledgerHasLease()){ const w=await ledgerStoreSync(false); w.noLease=true; return w; }
  for(let k=0;;k++){
    const r=await ledgerLeaseAcquire();
    if(r.acquired){ const w=await ledgerStoreSync(true); w.busyRetries=k; return w; }
    if(k>=LEDGER_LEASE_RETRIES) return {busy:true,tries:k+1};          // "after the fifth"
    storeNote("store: busy (another tab is saving), retrying…");      // "on {acquired:false}: do not write"
    await new Promise(res=>setTimeout(res,ledgerLeaseWaitMs(r)));
  }
}
const LEDGER_PENDING_KEY="bd_ledger_v1_store_pending";
let ledgerPendingAdopted=[];
function ledgerPendingRead(){ try{ const v=JSON.parse(localStorage.getItem(LEDGER_PENDING_KEY)||"null"); return v&&typeof v==="object"&&!Array.isArray(v)?v:{}; }catch(e){ return {}; } }
function ledgerPendingWrite(v){ try{ if(Object.keys(v).length) localStorage.setItem(LEDGER_PENDING_KEY,JSON.stringify(v)); else localStorage.removeItem(LEDGER_PENDING_KEY); }catch(e){} }
function ledgerPendingMark(){ const v=ledgerPendingRead(); if(!v[LEDGER_TAB]){ v[LEDGER_TAB]=new Date().toISOString(); ledgerPendingWrite(v); } }
function ledgerPendingClear(tabs){ const v=ledgerPendingRead(); let n=0; for(const t of tabs) if(t in v){ delete v[t]; n++; } if(n) ledgerPendingWrite(v); }
function ledgerPendingOthers(){ return Object.keys(ledgerPendingRead()).filter(t=>t!==LEDGER_TAB); }
async function ledgerStoreFlush(verb,extra){
  if(!dbNS||ledgerStoreState==="unavailable"||ledgerStoreState==="loading") return;
  ledgerPendingMark();
  if(ledgerStoreSaving){ ledgerStorePending=true; return; }
  clearTimeout(ledgerStoreTimer); ledgerStoreTimer=null;
  ledgerStoreSaving=true; ledgerStorePending=false; let hold=false;
  const NOLEASE=" · this runtime offers no store lease (DocumentReference.acquire): written without the writer lock, header-checked as before";
  try{ const w=await ledgerStoreLeased(); ledgerStoreState="ready";
    if(w.busy){ hold=true; ledgerStorePending=true;
      storeNote(`store: NOT saved — another tab holds the store; try again · this browser's copy stands (${w.tries} tries for the store lease); the next edit retries`); }
    else if(w.lost){ hold=true; ledgerStorePending=true;
      storeNote((w.leaseLost?`store: NOT SAVED — the store lease lapsed during this write and another tab holds it; nothing was switched; `
        :`store: NOT SAVED — the store's header changed under this write ${w.changed} time(s) (another tab or device writing); `)
      +`this browser's copy stands, and the next save reads the store and merges again`+(extra||"")+w.merge+(w.noLease?NOLEASE:"")); }
    else{ const adopted=ledgerPendingAdopted; ledgerPendingAdopted=[];
      ledgerPendingClear(ledgerStorePending||ledgerStoreTimer?adopted:adopted.concat([LEDGER_TAB]));   // the write landed
      storeNote(`store: the private store (owner only), ${verb||"saved"} ${new Date(w.at).toLocaleTimeString()} · rev ${w.rev} · ${w.n} chunk(s) · `
      +(storageOK?"cached in this browser":"NOT cached in this browser (its storage refused the local save; the store holds this rev) — Export the ledger to keep a copy")
      +(extra||"")+(w.changed?` · the store changed under this write ${w.changed} time(s) (another tab or device): read and merged again`:"")+w.merge
      +(w.torn?` · ⚠ the store's previous header did not read whole (${w.torn.message}): nothing of it could be merged; this browser's copy was written as rev ${w.rev}, and the unreadable chunks were left in place, unread`:"")
      +(w.swept?` · ${w.swept} chunk set(s) of an earlier unfinished write deleted (named by no header)`:"")
      +(w.left?` · ${w.left} old chunk(s) not deleted (unread; the header names rev ${w.rev})`:"")
      +(w.busyRetries?` · waited for another tab's store lease (${w.busyRetries} retr${w.busyRetries===1?"y":"ies"})`:"")+(w.noLease?NOLEASE:"")); } }
  catch(e){
    if(e&&e.asideFailed){ hold=true; ledgerStorePending=true;
      storeNote(`store: ${e.message} · nothing was merged or written: the store and this browser's copy each keep their own version; the next save reads the store and merges again`); }
    else storeNote(`store: SAVE FAILED (${e&&e.code||e&&e.message||e}) — this browser's copy stands (the store keeps its last whole rev); Export the ledger to keep it`); }
  ledgerStoreSaving=false; if(ledgerStorePending&&!hold) ledgerStoreFlush();
}
function scheduleLedgerStore(){
  if(!dbNS||ledgerStoreState==="unavailable"||ledgerStoreState==="loading") return;
  ledgerStorePending=true; ledgerPendingMark(); clearTimeout(ledgerStoreTimer);
  ledgerStoreTimer=setTimeout(()=>{ ledgerStoreTimer=null; ledgerStoreFlush(); },1500);
}
const _saveLedgerLocal=saveLedger;
(function(){ const L0=loadLedger(); ledgerLocalRev=ledgerRevOf(L0); ledgerRemember(L0); })();
saveLedger=function(L){ const d=ledgerSaveLocal(L);
  if(ledgerStoreState==="loading"){ ledgerQueued++; storeNote(`store: loading… (${ledgerQueued} edits queued)`); }
  else scheduleLedgerStore();
  return d; };
function ledgerStoreFlushNow(){ if(ledgerStoreTimer||ledgerStorePending) ledgerStoreFlush(); }
window.addEventListener("pagehide",ledgerStoreFlushNow);
document.addEventListener("visibilitychange",()=>{ if(document.visibilityState==="hidden") ledgerStoreFlushNow(); });
function ledgerSetAside(S,local,sRev){
  const sk=new Map(); for(const kind of ["calls","fills"]) for(const x of (S[kind]||[])) sk.set(kind+"|"+ledgerRecKey(x,kind),x);
  const aside={calls:[],fills:[]};
  for(const kind of ["calls","fills"]) for(const x of (local[kind]||[])){ const s=sk.get(kind+"|"+ledgerRecKey(x,kind));
    if(!s||(ledgerRecBody(s)!==ledgerRecBody(x)&&ledgerPick(s,x,kind).x===x)) aside[kind].push(x); }
  return ledgerAsideStore(aside,{store_rev:sRev,local_rev:ledgerRevOf(local)});
}
async function ledgerStoreBoot(){
  try{ dbNS=await claude.use("db"); }catch(e){ dbNS=null; }
  if(!dbNS){ ledgerStoreState="unavailable"; storeNote("store: this browser only (the private store is not available in this view)"+(ledgerQueued?` · ${ledgerQueued} edit(s) kept in this browser`:"")); return; }
  try{
    const h=await ledgerHead(), got=h?await ledgerStoreRead(h):null, S=got?ledgerParse(got.text):null;
    if(h&&!S) throw new Error("the stored text does not read as a ledger");
    const queued=ledgerQueued, local=ledgerLocalNow(), pend=ledgerPendingOthers();
    const localRaw=(function(){try{return localStorage.getItem(LEDGER_KEY);}catch(e){return null;}})();
    ledgerStoreRev=ledgerHeadRev(h); ledgerStoreSeen=ledgerHeadId(h);
    if(S){
      const sRev=ledgerStoreRev, lRev=ledgerRevOf(local);
      const asideFail=e=>{ ledgerQueued=0; ledgerStoreState="ready"; ledgerStoreSeen=null; ledgerStorePending=true;
        storeNote(`store: ${e.message} · nothing was merged or written: the store's rev ${sRev} and this browser's copy (rev ${lRev}) both stand; the next save reads the store and merges again`); };
      if(queued||pend.length||lRev>sRev){
        let r; try{ r=ledgerMergeSave(S,local); }catch(e){ if(!(e&&e.asideFailed)) throw e; asideFail(e); return; }
        ledgerQueued=0; ledgerStoreState="ready"; ledgerPendingAdopted=pend; ledgerRerender();
        const what=queued?`${queued} queued edit(s)`:pend.length?`this browser's unsaved edit(s) (an earlier page's store write had not landed when it closed)`
          :`this browser's newer copy (rev ${lRev} > the store's ${sRev})`;
        storeNote(`store: merging ${what} into the store…`);
        await ledgerStoreFlush(queued?`merged ${queued} queued edit(s) and saved`:pend.length?"merged this browser's unsaved edit(s) and saved,":"wrote this browser's newer copy up,",r.collapse);
        return;
      }
      const aside=ledgerSetAside(S,local,sRev);
      if(aside.failed){
        ledgerStoreSeen=null; ledgerStoreState="ready";
        storeNote(`store: ${ledgerAsideFailText(aside.n)} · nothing was written: the store's rev ${sRev} stands as it is and is not loaded here; `
          +`this browser shows its own copy (rev ${lRev} ≤ ${sRev}); the next save reads the store and merges by id before it writes · free browser storage, or Export the ledger to keep it`);
        ledgerRerender();
        return;
      }
      S.rev=sRev; _saveLedgerLocal(S); ledgerLocalRev=sRev; ledgerRemember(S); ledgerStoreState="ready";
      storeNote(`store: the private store (owner only), rev ${sRev}${got.legacy?" (a v2 header: read from the legacy chunks; the next save writes rev 1 and up)":""}, last saved ${got.saved_at?new Date(got.saved_at).toLocaleString():"—"} · ${S.calls.length} calls · ${(S.fills||[]).length} fills · cached in this browser`
        +(aside.n?` · ⚠ ${aside.n} record(s) of this browser's older copy (rev ${lRev} ≤ ${sRev}) the store does not hold were set aside in this browser (${LEDGER_SET_ASIDE_KEY}), not merged`:""));
      ledgerRerender();
      return;
    }
    ledgerStoreState="ready"; ledgerQueued=0; ledgerPendingAdopted=pend;
    if(localRaw||queued){ storeNote("store: migrating this browser's ledger to the private store…"); await ledgerStoreFlush("migrated"); }
    else storeNote("store: the private store (owner only) — empty; the first logged call or import saves to it");
  }catch(e){
    ledgerStoreState="error";
    storeNote(`store: could not read the private store (${e&&e.code||e&&e.message||e}); this browser's copy stands`
      +(ledgerQueued?` · ${ledgerQueued} edit(s) kept in this browser`:"")
      +" (a later save re-reads the store: a store that reads whole is merged before the write; one whose header still does not read whole is written over under a new rev, its unreadable chunks left in place)");
  }
}
ledgerStoreBoot();
