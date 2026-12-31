// The Cockpit's merge and its import as #1409 left them, before 834 item 1(e) (#1399 PR B): each function word for word.
// tests/test_cockpit_merge_834e.py runs them in place of the page's own.
function ledgerRecBody(x){ if(!x||typeof x!=="object") return JSON.stringify(x); const {updated_at,tz_audit,...rest}=x; return JSON.stringify(rest); }
function ledgerLocalNow(view){
  const L=_loadLedgerLocal(); if(ledgerMine===null) return L;
  let raw=null; try{ raw=localStorage.getItem(LEDGER_KEY); }catch(e){}
  ledgerSeen=raw; if(raw===ledgerMine) return L;
  const M=JSON.parse(ledgerMine); if(raw===null||raw===ledgerRaw) return labelLegacy(M);
  const tl=L.updated_at||"", tm=M.updated_at||"", now=labelLegacy((tl>tm||(tl===tm&&storageOK)?ledgerMerge(M,L):ledgerMerge(L,M)).L);
  if(view&&storageOK){ const d=enforceLedger(now); if(d.total) ledgerTell(dedupeNote(d)+" between this tab and another of this browser"); }
  return now;
}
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
  const out=[], at=new Map(), stored=new Set(), r={fromStore:0,fromLocal:0,conflicts:0,taken:0,later:0};      // later: the same record, the store's stamp
  for(const s of (sa||[])){ const k=ledgerRecKey(s,kind); if(!at.has(k)) at.set(k,out.length); stored.add(k); out.push(s); }
  const seen=new Set();
  for(const l of (la||[])){ const k=ledgerRecKey(l,kind);
    if(at.has(k)&&!seen.has(k)){ seen.add(k); const i=at.get(k), p=ledgerPick(out[i],l,kind); if(p.conflict){ r.conflicts++; if(p.x!==l) r.taken++; } else if(p.x.updated_at!==l.updated_at) r.later++; out[i]=p.x; }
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
  let f={r:{fromStore:0,fromLocal:0,conflicts:0,taken:0,later:0}};
  if(Array.isArray(S.fills)||Array.isArray(Lc.fills)){ f=ledgerMergeList(S.fills,Lc.fills,"fills"); L.fills=f.out; }
  const pk=g=>[g.sport,g.date,g.home,g.away].join("|"), more=(a,b)=>{ const s=new Set(b||[]); return (a||[]).some(x=>!s.has(x)); };
  if(Array.isArray(S.system_picks)||Array.isArray(Lc.system_picks)){       // a harvest cache keyed sport|date|home|away
    const m=new Map();
    for(const g of (S.system_picks||[])) m.set(pk(g),g); for(const g of (Lc.system_picks||[])) m.set(pk(g),g);
    L.system_picks=[...m.values()]; }
  L.rev=Math.max(ledgerRevOf(S),ledgerRevOf(Lc));
  // 834 1(a): every save merges, so only a merge that brought this page something it did not hold is told and shown (an
  // ordinary save must not redraw the tab under a price being typed)
  const took=c.r.fromStore+c.r.taken+f.r.fromStore+f.r.taken>0||more(sm.auto_claims,lm.auto_claims)
    ||more(Object.keys(sm.b_shadow||{}),Object.keys(lm.b_shadow||{}))||more((S.system_picks||[]).map(pk),(Lc.system_picks||[]).map(pk));
  return {L,calls:c.r,fills:f.r,took,later:c.r.later+f.r.later>0};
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
function ledgerMergeSave(S,local){
  const m=ledgerMerge(S,local);
  const probe={calls:m.L.calls.slice(),fills:Array.isArray(m.L.fills)?m.L.fills.slice():m.L.fills}; enforceLedger(probe);
  const keep={calls:new Set(probe.calls),fills:new Set(probe.fills||[])};
  const gone={calls:m.L.calls.filter(x=>!keep.calls.has(x)),fills:(m.L.fills||[]).filter(x=>!keep.fills.has(x))};
  const a=ledgerAsideStore(gone,{reason:"collapsed by the page's enforceLedger after an id-merge with the store",store_rev:ledgerRevOf(S),local_rev:ledgerRevOf(local)});
  if(a.failed) throw ledgerAsideFailed(a.n);
  const n=a.n, d=ledgerSaveLocal(m.L,{noStamp:true}); if(!storageOK) ledgerRaw=ledgerSeen;      // refused: the text read just before this merge is in ledgerMine now
  const collapse=d&&d.total?dedupeNote(d)+` after the id-merge: the page's collapse rule kept one copy per position (graded first, then the earliest capture); `
    +`the other ${n} copy(ies) (${gone.calls.concat(gone.fills).map(x=>x.id).join("; ")}) set aside in this browser (${LEDGER_SET_ASIDE_KEY}), not in the store`:"";
  return {L:m.L,m,d,collapse};
}
function ledgerCame(S,was,now){ const o={}, by=(L,k)=>new Map((L[k]||[]).map(x=>[x.id,x])), at=x=>x.updated_at||"", txt=x=>JSON.stringify({...x,updated_at:""});
  for(const k of ["calls","fills"]){ const a=by(was,k), b=by(now,k); o[k]=(S[k]||[]).filter(x=>{ const y=a.get(x.id), z=b.get(x.id); return z&&at(z)===at(x)&&!(y&&txt(y)===txt(x)); }).length; }
  const has=new Set((was.meta||{}).auto_claims||[]); o.claims=new Set(((S.meta||{}).auto_claims||[]).filter(k=>!has.has(k))).size; return o; }
function ledgerSetAside(S,local,sRev){
  const sk=new Map(); for(const kind of ["calls","fills"]) for(const x of (S[kind]||[])) sk.set(kind+"|"+ledgerRecKey(x,kind),x);
  const aside={calls:[],fills:[]};
  for(const kind of ["calls","fills"]) for(const x of (local[kind]||[])){ const s=sk.get(kind+"|"+ledgerRecKey(x,kind));
    if(!s||(ledgerRecBody(s)!==ledgerRecBody(x)&&ledgerPick(s,x,kind).x===x)) aside[kind].push(x); }
  return ledgerAsideStore(aside,{store_rev:sRev,local_rev:ledgerRevOf(local)});
}
async function ledgerStrayTake(w,old){
  let found; try{ found=await ledgerStrayFind(w.head,old,w.due); w.found=found.map(s=>s.set);
    if(found.length){ const h=await ledgerWithin(ledgerHead()), on=(h?[h].concat(h.kept||[]):[]).map(k=>k.writer); if(!on.includes(w.head.writer)) w.again=true;
      else if(on[0]!==w.head.writer) await ledgerCopyBack(w,h);
      found=found.filter(s=>!on.includes(s.set.writer)); } }
  catch(e){ w.unasked=e&&e.code||e&&e.message||String(e); return; }
  found=ledgerUnmerged.filter(u=>!found.concat(w.head.kept.map(set=>({set}))).some(s=>s.set.writer===u.set.writer)).concat(found); ledgerUnmerged=[];
  let was=w.L; const more=m=>m.took||m.later;      // a stamp alone too: it decides against a version that comes later
  for(const s of found){ try{ const Lc=ledgerLocalNow(), m=ledgerMerge(s.L,Lc), n=m.calls.conflicts+m.fills.conflicts;
      let r=null; if(more(m)||more(ledgerMerge(s.L,w.L))){ r=ledgerMergeSave(s.L,Lc); w.again=true; }
      const came=ledgerCame(s.L,was,r?r.L:m.L); was=ledgerMerge(s.L,was).L;
      ledgerStrays.push({set:s.set,at:new Date().toISOString(),came});
      ledgerSay+=` · ${came.calls+came.fills+came.claims?"⚠ ":""}another device's save was found that no header named (rev ${s.set.rev}; it may also be one cut short): ${came.calls} call(s), ${came.fills} fill(s) and ${came.claims} claim key(s) came from it`
        +(n?`, ${n} differing version(s) decided by the newer updated_at`:"");
      if(r) ledgerTell(r.collapse); }
    catch(e){ ledgerUnmerged.push(s); ledgerJournalDrop(s.set.rev,s.set.writer);      // no sweep of this browser takes it
      w.unmerged=(w.unmerged||"")+` · ⚠ a save that no header named was found (rev ${s.set.rev}) and could NOT be merged (${e&&e.message||e}); the next save tries again`; } }
  if(w.again) ledgerRerender();
}
// ---- the import
function upsertCalls(L,fresh,opts){
  opts=opts||{};
  const idx=new Map(), pos=new Map();
  L.calls.forEach((c,i)=>{ const k=callKey(c); if(!idx.has(k)) idx.set(k,i);
    const p=instKey(c); if(!pos.has(p)) pos.set(p,i); });
  let added=0,updated=0,kept=0,repriced=0;
  // addendum 114 item 1 ("never substituted into the ticket"), on a later-day re-log of a stored ticket: a fresh leg that
  // misses the position index because its game moved more than the hour (movedLeg) is that leg's moved game, never a
  // ticket of its own (P-<day2>-<the same signature>). Its stored leg: the same game, pick and ticket signature, and the
  // same match id; or, either side with no match id (a legacy leg), on the ticket a sibling leg of the same fresh ticket
  // reprices into by position. A different match id (the series' next game of the matchup) is never read as moved
  const tix=new Map();
  if(opts.relog) for(const c of fresh){ if(c.call_type!=="parlay_leg"||idx.has(callKey(c))) continue;
    const j=pos.get(instKey(c)); if(j!=null&&L.calls[j].parlay_id) tix.set(c.parlay_id,L.calls[j].parlay_id); }
  const movedFrom=c=>L.calls.some(o=>o.call_type==="parlay_leg"&&o.sport===c.sport&&o.game===c.game&&o.engine===c.engine
    &&o.pick===c.pick&&parlaySig(o)===parlaySig(c)
    &&(o.match_id!=null&&c.match_id!=null?o.match_id===c.match_id:tix.get(c.parlay_id)===o.parlay_id)&&movedLeg(o,c));
  for(const c of fresh){ const k=callKey(c); c.id=c.id||k;
    if(!idx.has(k)&&opts.relog&&c.call_type==="parlay_leg"&&!pos.has(instKey(c))&&movedFrom(c)){kept++;continue;}
    if(!idx.has(k)&&opts.relog&&pos.has(instKey(c))){      // same position, earlier log day
      const i=pos.get(instKey(c)), cur=L.calls[i];
      if(cur.status==="graded"||pushedLeg(cur)){kept++;continue;}
      L.calls[i]=stampTiming({...cur,...c,id:cur.id,log_date:cur.log_date,
        ...(cur.parlay_id?{parlay_id:cur.parlay_id}:{}),last_logged:c.log_date},c,false);
      reopened(L.calls[i]); repriced++; continue; }
    if(!idx.has(k)){
      idx.set(k,L.calls.length); pos.set(instKey(c),L.calls.length);
      L.calls.push(opts.relog?stampTiming(c,c,true):c); added++; continue; }
    const i=idx.get(k), cur=L.calls[i];
    if((cur.status==="graded"||pushedLeg(cur)||movedLeg(cur,c))&&c.status!=="graded"){kept++;}   // graded history is never rewritten
    else if(opts.incoming&&JSON.stringify(cur)===JSON.stringify({...c,id:cur.id})){kept++;}
    else if(opts.incoming){L.calls[i]={...c,id:cur.id,updated_at:c.updated_at>cur.updated_at?c.updated_at:cur.updated_at};updated++;}   // #1399: so the save stamps it later than the call it replaces
    else {L.calls[i]=reopened(stampTiming({...cur,...c,id:cur.id},c,false));updated++;}
  }
  return {added,updated,kept,repriced};
}
function importLedgerDoc(inc){
  if(!inc||!Array.isArray(inc.calls)) throw new Error("not a bd_ledger_v1 file (no calls array)");
  const L=loadLedger();
  // the incoming calls carry the stored ledger's label (labelLegacy): an export from before it is not "updated" by it
  const r=upsertCalls(L,labelLegacy({calls:inc.calls.map(c=>({...c}))}).calls,{incoming:true});
  let nf=0;
  if(Array.isArray(inc.fills)){ L.fills=L.fills||[]; const have=new Set(L.fills.map(x=>x.id));
    inc.fills.forEach(x=>{ if(x&&x.id&&!have.has(x.id)){L.fills.push(x);have.add(x.id);nf++;} }); }
  const dd=saveLedger(L);
  $("ledgerNote").textContent=`Imported ${inc.calls.length} calls: ${r.added} new · ${r.updated} updated · ${r.kept} unchanged/kept`
    +` (merged by key; graded entries never downgraded)${nf?` · ${nf} Kalshi fills added`:""}`+dedupeNote(dd)
    +(storageOK?"":" ⚠ browser storage unavailable — Export the ledger to keep it.");
  renderLedger();
}
