// The Cockpit's store, merge and ledger import as main held them in build 1409 (834 item 1 PR A), before 834 item 1(e):
// the page's own lines word for word, its comment lines and empty lines dropped. The merge tests run it in place of the page's own,
// and beside it as the older page that is still open somewhere.
const COCKPIT_BUILD="1409 · 2026-12-30";
const REDATED_DRIFT_MS=3600000;   // desk_policy.DESK_CLOCK_DRIFT (1h)
const LEDGER_KEY="bd_ledger_v1", POLICY_VERSION="v1.2";
let storageOK=true;
const TZ_FLAG="post-kickoff (tz bug)";
function utcMs(s){ if(!s) return NaN; s=String(s);
  const naive=/T\d\d:\d\d/.test(s)&&!/([zZ]|[+-]\d\d:?\d\d)$/.test(s);   // date-only is UTC already
  return Date.parse(naive?s+"Z":s); }
function execP(c){return c.exec_market_p??c.market_p;}
function auditCall(c){
  const ko=utcMs(c.kickoff);
  if(!isFinite(ko)) return {checked:false,flagged:false};
  const post=t=>{const x=utcMs(t); return isFinite(x)&&x>=ko;};
  const claimPost=c.claim_at!=null&&post(c.claim_at);
  const execAt=c.executed_at??c.captured_at??null;
  const execPost=execAt!=null&&post(execAt);
  const reps=(Array.isArray(c.reprices)?c.reprices:[]).filter(x=>x&&x.at!=null);
  const postReprices=reps.filter(x=>post(x.at)).length;
  const claimP=claimPost?null:(c.claim_market_p??null);
  if(!claimPost&&!execPost&&!postReprices) return {checked:true,flagged:false,price:execP(c),claimP};
  let price=null,basis=null;
  if(!execPost){price=execP(c);basis="execution (pre-kickoff)";}
  else{
    const pre=reps.filter(x=>!post(x.at)&&x.market_p!=null).sort((a,b)=>utcMs(a.at)-utcMs(b.at)).pop();
    if(pre){price=pre.market_p;basis="last pre-kickoff reprice";}
    else if(c.claim_at!=null&&!claimPost&&c.claim_market_p!=null){price=c.claim_market_p;basis="claim";}
  }
  return {checked:true,flagged:true,claimPost,execPost,postReprices,price,basis,excluded:price==null,claimP};
}
function markAudit(L){
  for(const c of L.calls){ const a=auditCall(c);
    if(a.flagged) c.tz_audit={flag:TZ_FLAG,claim_post:a.claimPost,exec_post:a.execPost,
      post_reprices:a.postReprices,price_used:a.price,basis:a.basis,excluded:a.excluded};
    else if(c.tz_audit) delete c.tz_audit; }
}
function emptyLedger(){return {meta:{policy_version:POLICY_VERSION},calls:[]};}
function loadLedger(){
  try{ const raw=localStorage.getItem(LEDGER_KEY);
    if(!raw) return emptyLedger();
    const L=JSON.parse(raw); if(!L||!Array.isArray(L.calls)) return emptyLedger();
    L.meta=L.meta||{}; L.meta.policy_version=POLICY_VERSION; return labelLegacy(L);
  }catch(e){ storageOK=false; return labelLegacy(window.__ledgerMem||emptyLedger()); }
}
function labelLegacy(L){
  for(const c of L.calls||[]) if(c&&c.match_id==null&&(c.result||c.void_redated)) c.legacy_join=true;
  return L;
}
function saveLedger(L){
  const d=enforceLedger(L);
  markAudit(L);
  window.__ledgerMem=L;   // in-page fallback when storage is blocked
  try{ localStorage.setItem(LEDGER_KEY,JSON.stringify(L)); storageOK=true; }
  catch(e){ storageOK=false; }
  return d;
}
function callKey(c){return [c.sport,c.game,c.log_date,c.engine,c.call_type,c.parlay_id||""].join("|");}
function instKey(c){return [c.sport,c.game,c.kickoff||("log:"+c.log_date),c.engine,c.call_type,c.pick,parlaySig(c)].join("|");}
function parlaySig(c){return c.parlay_id?String(c.parlay_id).replace(/^P-\d{4}-\d{2}-\d{2}-/,""):"";}
function better(a,b){
  const g=x=>x.status==="graded"?1:0;
  if(g(a)!==g(b)) return g(a)>g(b)?a:b;
  return (b.log_date||"")<(a.log_date||"")?b:a;
}
function enforceLedger(L){
  const d={exact:0,relogged:0,fills:0};
  const pass=(keyFn,field)=>{
    const m=new Map();
    for(const c of L.calls){ const k=keyFn(c), cur=m.get(k);
      if(!cur) m.set(k,c); else { m.set(k,better(cur,c)); d[field]++; } }
    L.calls=[...m.values()];
  };
  pass(callKey,"exact");
  pass(instKey,"relogged");
  if(Array.isArray(L.fills)){ const fm=new Map();
    for(const x of L.fills){ if(fm.has(x.id)) d.fills++; else fm.set(x.id,x); }
    L.fills=[...fm.values()]; }
  d.total=d.exact+d.relogged+d.fills;
  return d;
}
function dedupeNote(d){
  return d&&d.total?` · ⚠ ${d.total} duplicate(s) collapsed (same key ${d.exact} · re-logged on a later day ${d.relogged} · fills ${d.fills})`:"";
}
function pushedLeg(c){ return c.call_type==="parlay_leg"&&!!c.void_redated; }
function ticketSettled(legs){ return legs.some(l=>l.status==="graded"||l.ticket_result!=null); }
function isPlaceholderKickoff(s){
  if(!/T\d\d:\d\d/.test(String(s||""))) return false;
  const t=utcMs(s); if(!isFinite(t)) return false;
  const d=new Date(t); return d.getUTCHours()===4&&d.getUTCMinutes()===0&&d.getUTCSeconds()===0;
}
const GH_OWNER="anthonyevans29", GH_REPO="Sports-Predictor-exports", GH_SERVER="GitHub", GH_TOOL="get_file_contents";
let mcpNS=null, ghServerName=null;
function ghNote(t){ const el=$("ghNote"); if(el) el.textContent=t; }
const ghNoteSet=ghNote;   // 316 item 3: the loader's own note goes through its load's seq check (ghLoadFolder)
function b64utf8(s){ try{ return new TextDecoder().decode(Uint8Array.from(atob(String(s).replace(/\s+/g,"")),c=>c.charCodeAt(0))); }catch(e){ return ""; } }
function ghBlocksText(blocks){
  const isDoc=t=>{ const s=String(t||"").trim(); return s.startsWith("{")||s.startsWith("["); };
  const res=blocks.filter(b=>b&&b.type==="resource"&&b.resource).map(b=>b.resource.text||(b.resource.blob?b64utf8(b.resource.blob):"")).filter(Boolean);
  const txt=blocks.filter(b=>b&&b.type==="text").map(b=>b.text||"").filter(Boolean);
  return res.find(isDoc)||txt.find(isDoc)||res[0]||txt.join("")||"";
}
function ghText(res){
  const isBlocks=a=>Array.isArray(a)&&a.length&&a.every(b=>b&&typeof b==="object"&&typeof b.type==="string");
  if(res&&typeof res==="object"&&isBlocks(res.content)){ const t=ghBlocksText(res.content); const s=String(t||"").trim(); if(s.startsWith("{")||s.startsWith("[")) return t; }
  let p=(res&&Object.prototype.hasOwnProperty.call(res,"payload"))?res.payload:res;
  if(p==null) return "";
  if(typeof p==="string") return p;
  if(Array.isArray(p)) return isBlocks(p)?ghBlocksText(p):JSON.stringify(p);
  if(typeof p==="object"){
    if(isBlocks(p.content)){ const t=ghBlocksText(p.content); if(t) return t; }
    if(typeof p.content==="string") return p.encoding==="base64"?b64utf8(p.content):p.content;
    if(typeof p.text==="string") return p.text;
    if(p.structuredContent) return ghText(p.structuredContent);
    return JSON.stringify(p);
  }
  return String(p);
}
function ghEntries(text){
  let v; try{ v=JSON.parse(text); }catch(e){ return null; }
  if(Array.isArray(v)) return v;
  if(v&&Array.isArray(v.entries)) return v.entries;
  if(v&&Array.isArray(v.content)&&v.content.every(x=>x&&x.name)) return v.content;
  if(v&&Array.isArray(v.tree)) return v.tree.map(x=>({name:(x.path||"").split("/").pop(),path:x.path,type:x.type==="blob"?"file":x.type}));
  return null;
}
async function ghReady(say){
  const note=say||ghNote;   // 316 item 3: a load that is no longer the latest passes a note that prints nothing
  if(mcpNS&&ghServerName) return true;
  try{ mcpNS=await claude.use("mcp"); }catch(e){ mcpNS=null; }
  if(!mcpNS){ note("The connector capability is not available in this view (open the Cockpit in claude.ai); the token fallback below still works."); return false; }
  let lt; try{ lt=await mcpNS.listTools(); }catch(e){ note(`Connector list failed: ${e&&e.code||e}`); return false; }
  const servers=(lt&&lt.servers)||[];
  const hit=servers.find(x=>x.server===GH_SERVER)||servers.find(x=>/github/i.test(x.server||""));
  if(!hit){ note(`No GitHub connector is listed for this page (listed: ${servers.map(x=>x.server).join(", ")||"none"}). Connect GitHub in claude.ai → Connectors, then reload.`); return false; }
  ghServerName=hit.server;
  if(hit.tools&&hit.tools.length&&!hit.tools.some(t=>t.name===GH_TOOL)){
    note(`The ${hit.server} connector lists no ${GH_TOOL} tool (it lists: ${hit.tools.map(t=>t.name).join(", ")}). Tell the architect; the token fallback still works.`); return false; }
  return true;
}
async function ghCall(path){
  try{ return ghText(await mcpNS.callTool(ghServerName,GH_TOOL,{owner:GH_OWNER,repo:GH_REPO,path})); }
  catch(e){
    if(e&&(e.retryable||(e.code==="tool_error"&&ghStatus(e)>=500))){ await new Promise(r=>setTimeout(r,Math.min(5000,(e.retryAfterMs||1200)+Math.random()*600)));
      return ghText(await mcpNS.callTool(ghServerName,GH_TOOL,{owner:GH_OWNER,repo:GH_REPO,path})); }
    throw e;
  }
}
function ghStatus(e){ const m=String(e&&e.message||"").match(/\b([1-5]\d\d)\b\s+(Server Error|Not Found|Forbidden|Unauthorized|Bad Gateway|Service Unavailable|Gateway Timeout|Too Many Requests|Unprocessable|Bad Request)/i); return m?+m[1]:0; }
function ghErrorText(e,folder){
  const c=e&&e.code, m=e&&e.message?` — ${String(e.message).slice(0,160)}`:"";
  switch(c){
    case "consent_required": case "approval_required": return `${folder}: the GitHub connector needs your permission for this page — allow it in the prompt (or in claude.ai → this artifact's connectors) and press the button again.`;
    case "not_granted": case "not_in_manifest": return `${folder}: this view is not allowed to use the GitHub connector (declined, or turned off for the page). Re-allow it for this artifact in claude.ai, then press again.`;
    case "needs_reauth": return `${folder}: your GitHub connector needs re-authentication in claude.ai → Connectors; nothing to retry here until then.`;
    case "server_not_connected": case "server_not_found": return `${folder}: no GitHub connector is connected for you in claude.ai → Connectors; the token fallback below still works.`;
    case "selection_required": return `${folder}: you have more than one GitHub connector — pick one in the prompt, then press again.`;
    case "blocked_by_policy": return `${folder}: the GitHub tool is blocked for you by organization policy.`;
    case "server_unavailable": case "rate_limited": case "upstream_error": return `${folder}: GitHub did not answer (${c}); retried once — try again in a moment.`;
    case "tool_error": { const st=ghStatus(e);
      if(st>=500) return `${folder}: GitHub itself returned ${st} (a transient at GitHub, not this page or the connector); retried once — press again in a moment.`;
      if(st===404) return `${folder}: GitHub has no such path — no folder for that date in the mirror (14-day retention), or the repo name changed.`;
      if(st===401||st===403) return `${folder}: GitHub refused the connector's credential (${st}) — the token behind the GitHub connector has expired or lost read access to the mirror; renew it in claude.ai → Connectors.`;
      if(st===429) return `${folder}: GitHub rate-limited the connector (429); wait a minute and press again.`;
      return `${folder}: GitHub answered with an error${m}`; }
    case "capability_disabled": case "capability_removed": return `${folder}: the connector capability is not usable in this view; open the Cockpit in claude.ai.`;
    case "cancelled": return `${folder}: the call was cancelled.`;
    case "user_changed": return `${folder}: the signed-in account changed; reload the page.`;
    default: return `${folder}: ${c||"error"}${m}`;
  }
}
function ghKind(name){
  const n=name.toLowerCase();
  if(n.startsWith("window_24h")) return "window";
  if(/_results(_|\.|$)/.test(n)||/results_tally/.test(n)) return "results";
  return "desk";   // desk files, coverage, shadows, parlays: loadDocs sorts them and refuses what carries no desk block
}
let ghPartial=null, ghLoadSeq=0;
function ghPartialButton(n){ const b=$("ghPartialBtn"); if(!b) return; b.hidden=!n; b.textContent=n?`Load the ${n} that read`:""; }
async function ghLoadFolder(folder){
  const seq=++ghLoadSeq, live=()=>seq===ghLoadSeq, ghNote=t=>{ if(live()) ghNoteSet(t); };   // 316 item 3
  ghPartial=null; ghPartialButton(0);           // a new press drops a subset held from an earlier one
  if(!(await ghReady(ghNote))) return;
  ghNote(`Reading ${folder}/ through ${ghServerName}…`);
  let entries;
  try{ entries=ghEntries(await ghCall(folder)); }
  catch(e){ ghNote(ghErrorText(e,folder)); if(e&&e.code==="user_changed") mcpNS=null; return; }
  if(!entries){ ghNote(`${folder}: the connector's answer was not a folder listing (tell the architect the shape; the first 160 chars are in the console).`); console.log("gh folder answer", folder); return; }
  let files=entries.filter(x=>(x.type==="file"||x.type==="blob"||!x.type)&&/\.json$/i.test(x.name||x.path||"")).map(x=>({name:x.name||String(x.path).split("/").pop(),path:x.path||`${folder}/${x.name}`}));
  if(!files.length){ ghNote(`${folder}: no .json files listed (${entries.length} entries).`); return; }
  let folded=0;
  if(!/\/latest$/.test(folder)){
    const kindOf=n=>{ let stem=n.replace(/\.[^.]+$/,""); stem=stem.replace(/_?\d{4}-\d{2}-\d{2}(?:[T_]\d{2}:?\d{2}(?::?\d{2})?Z?)?/g,"").replace(/_to/g,""); return stem.replace(/__+/g,"_").replace(/^_+|_+$/g,"")||stem; };
    const byKind={}; for(const f of files){ const k=kindOf(f.name); if(!byKind[k]||f.name>byKind[k].name) byKind[k]=f; }
    const kept=Object.values(byKind); folded=files.length-kept.length; files=kept;
  }
  const got=[], failedNames=[]; let firstErr=null;
  for(let k=0;k<files.length;k++){ const f=files[k];
    if(!live()) return;                         // 316 item 3: a newer press took over; this one reads no further
    ghNote(`Reading ${folder}/ through ${ghServerName}… ${k+1} of ${files.length}`);
    try{ const t=await ghCall(f.path); let ok=false;
      if(t&&t.trim().startsWith("{")){ try{ JSON.parse(t); ok=true; }catch(e){ ok=false; } }
      if(ok) got.push({name:`${folder}/${f.name}`,text:t}); else failedNames.push(`${f.name} (not a JSON document)`); }
    catch(e){ failedNames.push(`${f.name} (${e&&e.code||"error"})`); if(!firstErr) firstErr=e;
      if(e&&(e.code==="user_changed"||e.code==="needs_reauth"||e.code==="not_in_manifest"||e.code==="not_granted")){
        for(const r of files.slice(k+1)) failedNames.push(`${r.name} (not read: stopped at ${e.code})`); break; } }
  }
  if(!live()) return;                           // 316 item 3: "an older load that finishes later prints nothing and claims nothing"
  if(!got.length){ ghNote((firstErr?ghErrorText(firstErr,folder):`${folder}: none of the ${files.length} file(s) read as JSON.`)+` · Failed: ${failedNames.join(", ")}`); return; }
  if(failedNames.length){
    ghPartial={seq,folder,got,total:files.length,folded,failedNames};
    ghNote(`${folder}: ${failedNames.length} of ${files.length} file(s) did not read — NOTHING LOADED: the current slate stands and nothing was claimed. `
      +`Failed: ${failedNames.join(", ")}`+(firstErr?` · ${ghErrorText(firstErr,folder)}`:"")
      +` · press the load button again, or "Load the ${got.length} that read" to load the subset knowingly (the note will say PARTIAL).`);
    ghPartialButton(got.length); return;
  }
  await ghApplyLoad(folder,got,files.length,folded,[],false,seq);
}
async function ghApplyLoad(folder,got,total,folded,failedNames,partial,seq){
  if(seq!==ghLoadSeq) return;                   // 316 item 3: only the latest load may set the slate
  const ghNote=t=>{ if(seq===ghLoadSeq) ghNoteSet(t); };
  const desk=got.filter(g=>ghKind(g.name.split("/").pop())==="desk"), res=got.filter(g=>ghKind(g.name.split("/").pop())==="results"),
        win=got.filter(g=>ghKind(g.name.split("/").pop())==="window");
  let did={coverage:0,refused:[]};
  if(desk.length) did=await loadDocs(desk);
  if(res.length) await ingestResultsDocs(res);
  let winOK=0; for(const w of win) if(ingestWindowText(w.text)) winOK++;
  const failed=failedNames.length;
  ghNote((partial?`PARTIAL — the operator loaded the ${got.length} that read, knowingly: `:"")
    +`Loaded ${got.length} of ${total} file(s) from ${GH_REPO} ${folder} as you — desk ${desk.length}`
    +(did.coverage?` (${did.coverage} coverage)`:"")+(did.refused&&did.refused.length?` (${did.refused.length} without desk blocks refused)`:"")
    +` · results ${res.length} · window card ${winOK}`+(failed?` · ${failed} unreadable, NOT loaded: ${failedNames.join(", ")}`:"")+(folded?` · ${folded} older stamp(s) of the day folded (newest per kind, the mirror's latest/ rule)`:"")+` · ${new Date().toLocaleTimeString()}`);
}
$("ghPartialBtn").addEventListener("click",async()=>{ const p=ghPartial; if(!p||p.seq!==ghLoadSeq) return; ghPartial=null; ghPartialButton(0);
  await ghApplyLoad(p.folder,p.got,p.total,p.folded,p.failedNames,true,p.seq); });
$("ghLatestBtn").addEventListener("click",()=>ghLoadFolder(($("ghLaptop").checked?"laptop":"host")+"/latest"));
$("ghDateBtn").addEventListener("click",()=>{ const d=$("ghDate").value; if(!d){ ghNote("Pick a date first."); return; }
  ghLoadFolder(($("ghLaptop").checked?"laptop":"host")+"/"+d); });
(function(){ const d=new Date(); const et=new Date(d.toLocaleString("en-US",{timeZone:"America/New_York"}));
  $("ghDate").value=`${et.getFullYear()}-${String(et.getMonth()+1).padStart(2,"0")}-${String(et.getDate()).padStart(2,"0")}`; })();
let dbNS=null, ledgerStoreState="loading", ledgerStoreTimer=null, ledgerStoreSaving=false, ledgerStorePending=false;
let ledgerStoreRev=null;
let ledgerLocalRev=0;          // the local copy's rev (2(a): "+1 on every saveLedger")
let ledgerSeenHead=null;       // the identity of the header this page last loaded or wrote (the merge itself no longer asks: 834 1(a))
let ledgerQueued=0;            // 2(b): saveLedger calls while the store is loading
let ledgerKnown=new Map();     // each record's body as this page last saved or loaded it (the updated_at stamp's base)
const LEDGER_CHUNK=120000, LEDGER_SET_ASIDE_KEY="bd_ledger_v1_set_aside";
const LEDGER_JOURNAL_KEY="bd_ledger_v1_store_sets", LEDGER_TRIES=3;
const LEDGER_REFUSED=["invalid_argument","quota_exceeded","resource_exhausted","revoked","not_granted"];
const LEDGER_KEEP=14*24*60*60*1000;
function ledgerToken(){ return Math.random().toString(36).slice(2,8)+Date.now().toString(36).slice(-4); }
const LEDGER_TAB=ledgerToken();   // this page load (a journal entry of another tab may still be mid-write)
let ledgerUnreadNote="";
function storeNote(t){ const el=$("ledgerStoreNote"); if(el) el.textContent=t+(ledgerUnreadNote?` · ${ledgerUnreadNote()}`:""); }
function ledgerUnreadSet(e){ const at=new Date().toLocaleTimeString(); ledgerUnreadNote=()=>`⚠ ${at}: the store could not be read whole (${e&&e.message||e&&e.code||e}): nothing was sent to it, and `
  +(storageOK?"this browser keeps its copy. The next edit or a reload asks again":"this browser refused the copy too: only this open page holds the last edits, so do not close it. The next edit asks again")
  +`, and this line stays until a save goes through; a store that will not read is mended by hand. Export the ledger to keep a copy`; }
function ledgerHolds(){ return storageOK?"this browser's copy stands":"this browser refused the copy too: only this open page holds the last edits, so do not close it"; }
function ledgerCached(){ return storageOK?"cached in this browser":"NOT cached in this browser (its storage refused the local save; the store holds this rev) — Export the ledger to keep a copy"; }
let ledgerSay="";
function ledgerTell(s){ if(s&&!ledgerSay.includes(s)) ledgerSay+=s; }
function ledgerSaid(){ const s=ledgerSay; ledgerSay=""; return s; }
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
    if(ledgerKnown.get(kind+"|"+ledgerRecKey(x,kind))!==ledgerRecBody(x)){
      const was=Date.parse(x.updated_at); x.updated_at=was>=Date.parse(at)?new Date(was+1).toISOString():at; n++; } }
  return n;
}
function ledgerSaveLocal(L,opts){
  const at=new Date().toISOString();
  if(!(opts&&opts.noStamp)) ledgerStamp(L,at);
  L.rev=Math.max(ledgerRevOf(L),ledgerLocalRev)+1; L.updated_at=at; ledgerLocalRev=L.rev;
  return ledgerKeepLocal(L);
}
function ledgerKeepLocal(L){ const d=_saveLedgerLocal(L); ledgerMine=JSON.stringify(L); if(storageOK){ ledgerRaw=ledgerMine; if(ledgerStoreSaving) ledgerPendingMark(); } ledgerRemember(L); return d; }
let ledgerMine=null, ledgerRaw=null, ledgerSeen=null;      // ledgerSeen: the browser's text at the last read here
function ledgerLocalNow(view){
  const L=_loadLedgerLocal(); if(ledgerMine===null) return L;
  let raw=null; try{ raw=localStorage.getItem(LEDGER_KEY); }catch(e){}
  ledgerSeen=raw; if(raw===ledgerMine) return L;
  const M=JSON.parse(ledgerMine); if(raw===null||raw===ledgerRaw) return labelLegacy(M);
  const tl=L.updated_at||"", tm=M.updated_at||"", now=labelLegacy((tl>tm||(tl===tm&&storageOK)?ledgerMerge(M,L):ledgerMerge(L,M)).L);
  if(view&&storageOK){ const d=enforceLedger(now); if(d.total) ledgerTell(dedupeNote(d)+" between this tab and another of this browser"); }
  return now;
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
function ledgerAsideFailText(n){ return `SET-ASIDE FAILED (browser storage full) — ${n} records kept in the ledger`; }
function ledgerAsideFailed(n){ const e=new Error(ledgerAsideFailText(n)); e.asideFailed=true; e.n=n; return e; }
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
function ledgerRerender(){ try{ renderProgress(); if(typeof renderLedger==="function") renderLedger(); }catch(e){ console.log("ledger re-render",e); } }
const LEDGER_ASKS=3, LEDGER_ASK_WAIT=500;
async function ledgerGet(ref){
  let again=true;
  for(let k=1;;k++){ let s;
    try{ s=await ref.get(); }catch(e){ if(!(again&&e&&e.code==="unavailable")) throw e; again=false; await ledgerWait(200+300*Math.random()); s=await ref.get(); }
    if(!(s&&s.metadata&&s.metadata.fromCache)) return s;
    if(k>=LEDGER_ASKS) throw new Error("the store did not confirm its answer: it may be a copy this browser saved earlier");
    await ledgerWait(LEDGER_ASK_WAIT); }
}
function ledgerWait(ms){ return new Promise(r=>setTimeout(r,ms)); }
async function ledgerHead(){ const s=await ledgerGet(dbNS.doc("cockpit/ledger")); const d=s.exists?(s.data()||{}):null;
  return d&&(d.chunks!=null||d.rev!=null)?d:null; }
async function ledgerStoreRead(h){
  if(h===undefined) h=await ledgerHead();
  if(!h) return null;
  const n=+h.chunks||0, rev=h.rev==null?null:ledgerRevOf(h), w=h.writer||null; let txt="";
  for(let i=0;i<n;i++){ const c=await ledgerGet(dbNS.doc(ledgerChunkId(rev,i,w)));
    if(!c.exists) throw ledgerTorn(`chunk ${i} of ${n} missing`);
    const d=c.data()||{};
    if(w&&(d.writer!==w||ledgerRevOf(d)!==rev||+d.i!==i)) throw ledgerTorn(`chunk ${i} of ${n} is not the header's write`);
    txt+=d.data||""; }
  if(h.length!=null&&txt.length!==+h.length) throw ledgerTorn(`stored length ${txt.length} ≠ header ${h.length}`);
  return {text:txt,saved_at:h.saved_at||null,chunks:n,rev:ledgerHeadRev(h),legacy:h.rev==null};
}
async function ledgerStoreWhole(h){
  if(!h){
    if(typeof dbNS.collection!=="function") throw ledgerTorn("it has no header, and this runtime cannot say whether chunk sets are left in it");
    const q=await ledgerGet(dbNS.collection("ledger_chunks").limit(1));
    if(!(q&&q.docs&&q.docs.length===0)) throw ledgerTorn("it has no header but still holds chunk sets");
    return null; }
  const S=ledgerParse((await ledgerStoreRead(h)).text);
  if(!S) throw ledgerTorn(`rev ${ledgerHeadRev(h)} does not read as a ledger`);
  return S;
}
function ledgerUnread(e){ const u=new Error(String(e&&e.message||e&&e.code||e)); u.unread=true; return u; }
const LEDGER_COUNTS=[["calls","calls"],["fills","fills"],["claims","claim keys"]];
function ledgerCounts(L){ return {calls:((L&&L.calls)||[]).length,fills:((L&&L.fills)||[]).length,claims:new Set(((L&&L.meta)||{}).auto_claims||[]).size}; }
function ledgerCountsText(a,b){ return LEDGER_COUNTS.map(([k,n])=>`${n} ${+a[k]||0} → ${+b[k]||0}`).join(" · "); }
const LEDGER_WARN_KEY="bd_ledger_v1_store_warnings";
let ledgerWarnMem=null, ledgerStandHead=null, ledgerWarnShown=[];
function ledgerWarnLocal(){ let v=null; try{ v=JSON.parse(localStorage.getItem(LEDGER_WARN_KEY)||"null"); }catch(e){}
  const m=ledgerWarnMem||{}; return {made:((v&&v.made)||[]).concat(m.made||[]),dismissed:{...((v&&v.dismissed)||{}),...(m.dismissed||{})}}; }
function ledgerWarnLocalSet(v){ v.made=[...new Map(v.made.map(f=>[f.id,f])).values()]; ledgerWarnMem=v;
  try{ if(v.made.length||Object.keys(v.dismissed).length) localStorage.setItem(LEDGER_WARN_KEY,JSON.stringify(v)); else localStorage.removeItem(LEDGER_WARN_KEY); }catch(e){} }
function ledgerWarnMade(f){ const v=ledgerWarnLocal(); v.made.push(f); ledgerWarnLocalSet(v); if(ledgerStandHead) ledgerStand(ledgerStandHead); }
function ledgerWarnOf(h){ const m=new Map(), l=ledgerWarnLocal(), of=x=>x&&Array.isArray(x.warnings)?x.warnings:[], gone=ledgerGone(h);
  for(const f of of(ledgerStandHead).concat(l.made,of(h))) if(!(m.get(f.id)||{}).dismissed_at&&!gone.includes(f.id)) m.set(f.id,f);
  return [...m.values()].map(f=>!f.dismissed_at&&l.dismissed[f.id]?{...f,dismissed_at:l.dismissed[f.id]}:f); }
function ledgerGone(h){ return [...new Set(((ledgerStandHead&&ledgerStandHead.gone)||[]).concat((h&&h.gone)||[]))]; }
function ledgerWhen(s){ const d=new Date(s); return isFinite(d)?d.toLocaleString():"—"; }
function ledgerText(id,s){ const el=$(id); if(el.textContent!==s) el.textContent=s; }      // an alert that did not change is not read out again
const LEDGER_WARN_TEXT={
  fall:(f,kept)=>{ const k=kept.find(x=>(x.rev==null?0:x.rev)===(f.rev_before||0));
    return `The save of ${ledgerWhen(f.at)} left fewer calls, fills or claim keys in the store than it found (rev ${+f.rev_before||0} → ${+f.rev||0}): ${ledgerCountsText(f.before||{},f.after||{})}. `
      +(k?`The save before it stays in the store until ${ledgerWhen(ledgerDueAt(k))} or the first save after that.`:"The save before it is no longer kept."); },
  old_build:f=>`An older Cockpit saved last when this one looked (rev ${+f.rev||0}, saved ${ledgerWhen(f.saved_at)}). Reload every open Cockpit, on each device you opened it on: an older one deletes the save it replaces.`,
  again:f=>`At ${ledgerWhen(f.at)} (rev ${+f.rev||0}) an open Cockpit had saved ${LEDGER_AGAIN} times in a row for saves of another device, and it stopped there. What it found last goes to the store with that browser's next save. Reload or close the Cockpit on every device you are not using.`};
function ledgerStand(h){
  h=ledgerStandHead={...h,gone:ledgerGone(h),warnings:ledgerWarnOf(h)}; const kept=Array.isArray(h.kept)?h.kept:[], at=kept.map(k=>k.saved_at).filter(Boolean).sort();
  ledgerText("ledgerKept","Earlier saves kept in the store: "+(Array.isArray(h.kept)?(kept.length||"none")+(at.length?`, the oldest from ${ledgerWhen(at[0])}`:"")+". A replaced save stays 14 days."
    :"its last save does not say (an earlier build of this page wrote it)."));
  const open=h.warnings.filter(f=>!f.dismissed_at); ledgerWarnShown=open.map(f=>f.id);
  ledgerText("ledgerWarnText",open.map(f=>"⚠ "+(LEDGER_WARN_TEXT[f.kind]||(()=>`A later build of this page left a warning here (${f.kind}). Reload this page.`))(f,kept)).join("\n"));
  $("ledgerWarn").hidden=!open.length;
}
$("ledgerWarnBtn").addEventListener("click",()=>{ const v=ledgerWarnLocal(), at=new Date().toISOString(); for(const id of ledgerWarnShown) v.dismissed[id]=at;
  ledgerWarnLocalSet(v); if(ledgerStandHead) ledgerStand(ledgerStandHead);
  const el=$("ledgerKept"); if(el.focus){ el.tabIndex=-1; el.focus(); }                      // the button that held the focus is gone
  scheduleLedgerStore(); });                                                                 // 835 1(c): every device hears of it from the header
const LEDGER_LISTS="cockpit/ledger/lists/last";
function ledgerBuildNo(b){ const m=/^(\d+) · (\d{4}-\d{2}-\d{2})$/.exec(b||""); return m?`${m[2]} ${m[1].padStart(9,"0")}`:""; }
function ledgerNewer(a,b){ return ledgerBuildNo(a)>=ledgerBuildNo(b)?a:b; }
async function ledgerLists(){ const s=await ledgerGet(dbNS.doc(LEDGER_LISTS)), d=s.exists&&s.data(); return d&&d.build?d:null; }
async function ledgerHeadLists(h){
  if(!h) return h; const at=new Date().toISOString();
  if(!h.build&&!Array.isArray(h.kept)){ const d=await ledgerLists(); if(!d) return h;
    const on=await ledgerHead(); if(ledgerHeadId(on)!==ledgerHeadId(h)) return ledgerHeadLists(on);      // a save landed between the two reads
    h={...h,newest:d.newest,kept:(Array.isArray(d.kept)?d.kept:[]).map(k=>({...k,replaced_at:at})),found:d.found,warnings:d.warnings,gone:d.gone}; }
  const b=ledgerBuildNo(h.build);
  return b>=ledgerBuildNo(h.newest)||b>=ledgerBuildNo(COCKPIT_BUILD)?h
    :{...h,warnings:(h.warnings||[]).concat([{id:"old_build|"+ledgerHeadId(h),kind:"old_build",at,rev:ledgerHeadRev(h),build:h.build||null,saved_at:h.saved_at||null}])};
}
function ledgerWarnSig(h){ return JSON.stringify((h.warnings||[]).map(f=>[f.id,!!f.dismissed_at]).sort()); }      // two pages may date one warning differently
async function ledgerCopyLists(w){
  const was=ledgerWarnSig(ledgerStandHead);
  try{ const d=await ledgerWithin(ledgerLists()); if(d) ledgerStand({...w.head,warnings:w.head.warnings.concat(d.warnings||[]),gone:w.head.gone.concat(d.gone||[])});
    const more=ledgerWarnSig(ledgerStandHead)!==was;
    await ledgerWithin(dbNS.doc(LEDGER_LISTS).set({...w.head,warnings:ledgerStandHead.warnings,gone:ledgerStandHead.gone}));
    const v=ledgerWarnLocal(), h=w.head, open=new Set(h.warnings.filter(f=>!f.dismissed_at).map(f=>f.id)), here=new Set(h.warnings.map(f=>f.id).concat(h.gone));
    ledgerWarnLocalSet({made:v.made.filter(f=>!here.has(f.id)),dismissed:Object.fromEntries(Object.entries(v.dismissed).filter(([id])=>open.has(id)||!here.has(id)))});
    return more; }
  catch(e){ w.uncopied=e&&e.code||e&&e.message||String(e); return false; }
}
async function ledgerCopyBack(w,h){
  ledgerStand(h); if(ledgerWarnSig(ledgerStandHead)!==ledgerWarnSig(h)) w.again=true;
  try{ const d=await ledgerWithin(ledgerLists()); if(d&&d.writer===w.head.writer) await ledgerWithin(dbNS.doc(LEDGER_LISTS).set({...h,warnings:ledgerStandHead.warnings,gone:ledgerStandHead.gone})); }
  catch(e){ w.uncopied=e&&e.code||e&&e.message||String(e); }
}
async function ledgerStop(w){
  const f={id:ledgerToken(),kind:"again",at:new Date().toISOString(),rev:w.rev}; w.stop=true; ledgerWarnMade(f);
  try{ const d=await ledgerWithin(ledgerLists())||w.head; await ledgerWithin(dbNS.doc(LEDGER_LISTS).set({...d,warnings:(d.warnings||[]).concat([f])}));
    const h=await ledgerWithin(ledgerHead()).catch(()=>null); if(h&&h.writer!==w.head.writer) await ledgerCopyBack(w,h); }      // this write may have landed over a later save's copy, and no look follows it
  catch(e){ w.uncopied=e&&e.code||e&&e.message||String(e); }
}
function ledgerWithin(p){ let t; return Promise.race([p,new Promise((_,no)=>{ t=setTimeout(()=>no(new Error("no answer in 10 seconds")),LEDGER_WAIT); })]).finally(()=>clearTimeout(t)); }
const LEDGER_WAIT=10000, LEDGER_SLOW=60*60*1000;
let ledgerJournalMem=null;       // what the browser's storage refused, for as long as this page is open
function ledgerJournal(){ if(ledgerJournalMem) return ledgerJournalMem; try{ const j=JSON.parse(localStorage.getItem(LEDGER_JOURNAL_KEY)||"[]"); return Array.isArray(j)?j:[]; }catch(e){ return []; } }
function ledgerJournalSet(j){ try{ if(j.length) localStorage.setItem(LEDGER_JOURNAL_KEY,JSON.stringify(j)); else localStorage.removeItem(LEDGER_JOURNAL_KEY); ledgerJournalMem=null; }catch(e){ ledgerJournalMem=j; } }
(()=>{ const was="bd_ledger_v1_store_journal"; try{ const j=JSON.parse(localStorage.getItem(was)||"[]"); if(!Array.isArray(j)||!j.length) return;
  ledgerJournalSet(ledgerJournal().concat(j)); if(!ledgerJournalMem) localStorage.removeItem(was); }catch(e){} })();
function ledgerSetId(rev,w){ return `${rev==null?"v2":rev}|${w||""}`; }
function ledgerJournalDrop(rev,w){ ledgerJournalSet(ledgerJournal().filter(e=>e&&ledgerSetId(e.rev,e.w)!==ledgerSetId(rev,w))); }
function ledgerDueAt(k){ return Math.max(Date.parse(k.saved_at),Date.parse(k.replaced_at||k.saved_at))+LEDGER_KEEP; }
function ledgerDue(k,now){ return now>=ledgerDueAt(k); }
async function ledgerSweep(head,due,dueOnly){
  let mute=false; const now=Date.now(), stands=new Set([head].concat(head.kept||[]).map(k=>ledgerSetId(k.rev,k.writer))), m=new Map(); let left=0, swept=0;
  for(const e of (dueOnly?[]:ledgerJournal()).concat(due)) if(e&&now-(+e.at)>=LEDGER_KEEP&&!stands.has(ledgerSetId(e.rev,e.w))) m.set(ledgerSetId(e.rev,e.w),e);
  for(const e of m.values()){ let l=0; for(let k=0;k<(+e.n||0);k++){ if(mute){ l++; continue; } try{ await ledgerWithin(dbNS.doc(ledgerChunkId(e.rev,k,e.w)).delete()); }catch(x){ l++; mute=!(x&&x.code); } }      // no answer: the rest waits for the next save
    left+=l; if(!l){ ledgerJournalDrop(e.rev,e.w); swept++; }
    else if(due.includes(e)) ledgerJournalSet(ledgerJournal().map(x=>x&&x.w===e.w&&x.rev===e.rev?{...x,due:true}:x)); }      // no look takes it up
  return {left,swept};
}
const LEDGER_CLOCKS=10*60*1000;     // two devices' clocks may differ by this much
const LEDGER_AGAIN=3;
let ledgerAgain=0;                  // the saves in a row made for another one's sake
let ledgerStrays=[];                // found: the next header's `kept` and `found` name them, so they are counted and the sweep reaches them
let ledgerUnmerged=[];              // found, and could not be merged: tried again at each save while this page is open
async function ledgerStrayFind(head,old,due){
  if(typeof dbNS.collection!=="function") return [];
  const past=old&&Array.isArray(old.kept)?old.kept:[], base=past[past.length-1]||old, from=Date.parse(base&&base.saved_at);
  const floor=past.length?Math.min(...[old].concat(past.slice(-2)).map(ledgerRevOf)):0;      // asked for from one save further back: a rev can run ahead (none known: every set)
  const known=[head].concat(head.kept.slice(-29)).map(k=>k.writer).filter(Boolean);
  const named=new Set([head].concat(head.kept).map(k=>k.writer).concat(due.concat(ledgerJournal().filter(e=>e&&e.due)).map(e=>e.w))), m=new Map();
  const q=await ledgerWithin(ledgerGet(dbNS.collection("ledger_chunks").where("rev",">",floor).where("writer","not-in",known)));
  for(const s of q.docs){ const d=s.data()||{}, at=Date.parse(d.saved_at); if(!d.writer||named.has(d.writer)||(base&&!(at>from||(d.rev>ledgerRevOf(base)&&at>=from-LEDGER_CLOCKS)))) continue;
    const id=ledgerSetId(d.rev,d.writer); if(!m.has(id)) m.set(id,[]); m.get(id)[+d.i]=d; }
  return [...m.values()].map(c=>({c,L:c.length===+(c[c.length-1]||{}).n&&Object.keys(c).length===c.length?ledgerParse(c.map(d=>d.data||"").join("")):null}))
    .filter(x=>x.L).map(({c,L})=>({L,set:{rev:c[0].rev,writer:c[0].writer,chunks:c.length,saved_at:c[0].saved_at,...ledgerCounts(L)}}));
}
function ledgerCame(S,was,now){ const o={}, by=(L,k)=>new Map((L[k]||[]).map(x=>[x.id,x])), at=x=>x.updated_at||"", txt=x=>JSON.stringify({...x,updated_at:""});
  for(const k of ["calls","fills"]){ const a=by(was,k), b=by(now,k); o[k]=(S[k]||[]).filter(x=>{ const y=a.get(x.id), z=b.get(x.id); return z&&at(z)===at(x)&&!(y&&txt(y)===txt(x)); }).length; }
  const has=new Set((was.meta||{}).auto_claims||[]); o.claims=new Set(((S.meta||{}).auto_claims||[]).filter(k=>!has.has(k))).size; return o; }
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
async function ledgerStorePut(L,old,opts){
  const rev=ledgerRevOf(L), txt=JSON.stringify(L), n=Math.max(1,Math.ceil(txt.length/LEDGER_CHUNK)), now=Date.now(), at=new Date(now).toISOString(), w=ledgerToken();
  const before=opts.before, after=ledgerCounts(L), renew=opts.renew;
  const named=new Set(old?[old].concat(old.kept||[]).map(k=>k.writer):[]);
  const oldId=old?ledgerSetId(old.rev==null?null:ledgerRevOf(old),old.writer):null;
  const strays=ledgerStrays.filter(k=>!named.has(k.set.writer));
  const prior=(old&&Array.isArray(old.kept)?old.kept:[]).concat(strays.map(k=>({...k.set,replaced_at:k.at}))).filter(k=>ledgerSetId(k.rev,k.writer)!==oldId), kept=prior.filter(k=>!ledgerDue(k,now));
  if(old) kept.push({rev:old.rev==null?null:ledgerRevOf(old),writer:old.writer||null,chunks:+old.chunks||0,saved_at:old.saved_at||null,replaced_at:at,...before});
  const due=prior.filter(k=>ledgerDue(k,now)).map(k=>({rev:k.rev,w:k.writer,n:k.chunks,at:Date.parse(k.saved_at),tab:LEDGER_TAB}));
  const young=x=>now-Date.parse(x.at)<LEDGER_KEEP, all=ledgerWarnOf(old), warnings=all.filter(f=>!f.dismissed_at||young(f)), gone=ledgerGone(old).concat(all.filter(f=>!warnings.includes(f)).map(f=>f.id));
  if(LEDGER_COUNTS.some(([k])=>after[k]<before[k])) warnings.push({id:w,kind:"fall",at,rev_before:ledgerHeadRev(old),rev,before,after});
  const found=((old&&old.found)||[]).filter(young).concat(strays.map(k=>({at:k.at,rev:k.set.rev,writer:k.set.writer,saved_at:k.set.saved_at,...k.came})));
  const head={rev,writer:w,chunks:n,length:txt.length,saved_at:at,build:COCKPIT_BUILD,newest:ledgerNewer(COCKPIT_BUILD,ledgerNewer((old||{}).newest,(old||{}).build)),
    policy_version:POLICY_VERSION,...after,before:{rev:ledgerHeadRev(old),...before},kept,warnings,gone,found};
  ledgerJournalSet(ledgerJournal().concat([{rev,w,n,at:now,tab:LEDGER_TAB}],due));
  const lose=why=>({lost:true,at,rev,n,...why});
  for(let i=0;i<n;i++){
    if(renew&&i>0&&!(await renew())) return lose({leaseLost:true});
    const put=()=>dbNS.doc(ledgerChunkId(rev,i,w)).set({i,n,rev,writer:w,saved_at:at,data:txt.slice(i*LEDGER_CHUNK,(i+1)*LEDGER_CHUNK)});
    try{ await put(); }catch(e){ const old=due.filter(k=>named.has(k.w)); if(!(e&&e.code==="quota_exceeded"&&old.length)) throw e; await ledgerSweep(head,old,true); await put(); } }
  if(renew&&!(await renew())) return lose({leaseLost:true});
  if(ledgerHeadId(await ledgerHead())!==ledgerHeadId(old)) return lose();
  if(Date.now()-now>=LEDGER_SLOW) throw Object.assign(new Error("this save stood still for more than an hour"),{slow:true});
  let sent=null; try{ await dbNS.doc("cockpit/ledger").set(head); }catch(e){ if(e&&LEDGER_REFUSED.includes(e.code)) throw e; sent=e||{}; }
  const fell=()=>{ for(const f of warnings) if(f.id===w) ledgerWarnMade(f); };      // a fall is this browser's too until the copy carries it
  if(!sent){ ledgerStandHead={...ledgerStandHead,kept}; fell(); }
  let now2; try{ now2=ledgerHeadId(await ledgerHead()); }catch(e){ return lose({unsure:e&&e.code||e&&e.message||String(e)}); }
  if(now2!==ledgerHeadId(head)) return lose(sent?{unsure:sent.code||sent.message||String(sent)}:{});
  ledgerJournalDrop(rev,w); ledgerStoreRev=rev; ledgerSeenHead=ledgerHeadId(head); ledgerStrays=[];
  ledgerStand(head); fell();
  return {at,n,bytes:txt.length,rev,head,L:JSON.parse(txt),before,after,due};
}
async function ledgerStoreSync(leased){
  let changed=0;
  for(let attempt=1;;attempt++){
    let h=null, S=null;
    try{ h=await ledgerHeadLists(await ledgerHead()); if(h) ledgerStand(h); S=await ledgerStoreWhole(h); }
    catch(e){ let moved=false;
      if(e&&e.torn&&attempt<LEDGER_TRIES){ try{ moved=ledgerHeadId(await ledgerHead())!==ledgerHeadId(h); }catch(x){} }
      if(moved){ changed++; continue; }
      throw ledgerUnread(e); }
    const hRev=ledgerHeadRev(h), before=ledgerCounts(S); let L=ledgerLocalNow(); ledgerStoreRev=hRev;
    if(S){ let r; try{ r=ledgerMergeSave(S,L); }catch(e){ if(e&&e.asideFailed) throw e; throw ledgerUnread(e); }   // rev+1 over both sides
      L=r.L; const drew=r.m.took||r.collapse;
      if(drew||(ledgerSeenHead!==ledgerHeadId(h)&&r.m.calls.conflicts+r.m.fills.conflicts>0)) ledgerTell(ledgerMergeText(r.m,hRev));
      ledgerTell(r.collapse); if(drew) ledgerRerender(); }
    if(ledgerRevOf(L)<=(hRev||0)){ L.rev=hRev; ledgerSaveLocal(L,{noStamp:true}); }     // the written rev is above the header's
    const w=await ledgerStorePut(L,h,{before,renew:leased?ledgerLeaseRenew:null});
    w.changed=changed;
    if(w.lost){ changed++; w.changed=changed; if(!leased&&!w.unsure&&attempt<LEDGER_TRIES) continue; }
    else{ if(await ledgerCopyLists(w)) w.again=true;
      await ledgerStrayTake(w,h);        // before the sweep: a set it takes a record from outlives this save, and with no answer only the kept sets go
      Object.assign(w,await ledgerSweep({...w.head,kept:w.head.kept.concat(w.found||[])},w.due,!!w.unasked||typeof dbNS.collection!=="function"));
      if(w.again&&ledgerAgain>=LEDGER_AGAIN) await ledgerStop(w); }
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
    let r; try{ r=await ledgerLeaseAcquire(); }catch(e){ throw ledgerUnread(e); }   // 834 1(b): no answer, so no whole read, and nothing sent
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
let ledgerMarks=0;                // each mark's own value: a page that adopted an earlier one does not clear a later one
function ledgerPendingMark(){ if(!storageOK) return; const v=ledgerPendingRead(); v[LEDGER_TAB]=`${new Date().toISOString()} ${++ledgerMarks}`; ledgerPendingWrite(v); }
function ledgerPendingClear(tabs){ const v=ledgerPendingRead(); let n=0; for(const [t,was] of tabs) if(t in v&&(was===undefined||v[t]===was)){ delete v[t]; n++; } if(n) ledgerPendingWrite(v); }
function ledgerPendingOthers(){ return Object.entries(ledgerPendingRead()).filter(([t])=>t!==LEDGER_TAB); }
async function ledgerStoreFlush(verb){
  if(!dbNS||ledgerStoreState==="unavailable"||ledgerStoreState==="loading") return;
  ledgerPendingMark();
  if(ledgerStoreSaving){ ledgerStorePending=true; return; }
  clearTimeout(ledgerStoreTimer); ledgerStoreTimer=null;
  ledgerStoreSaving=true; ledgerStorePending=false; let hold=false;
  const NOLEASE=" · this runtime offers no store lease (DocumentReference.acquire): written without the writer lock, header-checked as before";
  try{ const w=await ledgerStoreLeased(); ledgerStoreState="ready";
    if(w.busy){ hold=true; ledgerStorePending=true;
      storeNote(`store: NOT saved — another tab holds the store; try again · ${ledgerHolds()} (${w.tries} tries for the store lease); the next edit retries`+ledgerSaid()); }
    else if(w.lost){ hold=true; ledgerStorePending=true;
      storeNote((w.unsure?`store: NOT CONFIRMED — the store did not answer after this write (${w.unsure}), so it may or may not stand; `
        :w.leaseLost?`store: NOT SAVED — the store lease lapsed during this write and another tab holds it; nothing was switched; `
        :`store: NOT SAVED — the store's header changed under this write ${w.changed} time(s) (another tab or device writing); `)
      +`${ledgerHolds()}, and the next save reads the store and merges again`+ledgerSaid()+(w.noLease?NOLEASE:"")); }
    else{ const stop=!!w.stop, edited=ledgerStorePending; ledgerAgain=w.again&&!stop?ledgerAgain+1:0;      // 835 1(a)(ii)
      if(w.again) ledgerStorePending=true;                       // #1399 D3: another device's save was merged: save again, and that save's note tells it
      if(stop) hold=!edited;                                     // an edit or a press made meanwhile has its own save
      const adopted=ledgerPendingAdopted; ledgerPendingAdopted=[]; ledgerUnreadNote="";   // 834 1(b) "until a save goes through"
      ledgerPendingClear(ledgerStorePending||ledgerStoreTimer?adopted:adopted.concat([[LEDGER_TAB]]));   // the write landed
      storeNote(`store: the private store (owner only), ${verb||"saved"} ${new Date(w.at).toLocaleTimeString()} · rev ${w.rev} · ${w.n} chunk(s) · ${ledgerCountsText(w.before,w.after)} · `
      +ledgerCached()
      +(w.changed?` · the store changed under this write ${w.changed} time(s) (another tab or device): read and merged again`:"")+(stop?` · ⚠ ${LEDGER_AGAIN} saves in a row were made for another device's: this page stops here, and the next edit saves again`+(hold?ledgerSaid():ledgerSay):w.again?"":ledgerStorePending?ledgerSay:ledgerSaid())
      +(w.unmerged||"")+(w.unasked?` · ⚠ the store did not say whether another device saved meanwhile (${w.unasked}); the next save asks again`:"")
      +(w.uncopied?` · the copy of this save's lists was not written (${w.uncopied}); the next save writes it again`:"")
      +(w.swept?` · ${w.swept} chunk set(s) more than 14 days old deleted`:"")
      +(w.left?` · ${w.left} old chunk(s) not deleted (this browser tries again at its next save)`:"")
      +(w.busyRetries?` · waited for another tab's store lease (${w.busyRetries} retr${w.busyRetries===1?"y":"ies"})`:"")+(w.noLease?NOLEASE:"")); } }
  catch(e){
    if(e&&e.asideFailed){ hold=true; ledgerStorePending=true;
      storeNote(`store: ${e.message} · nothing was merged or written: the store keeps its own version, and ${ledgerHolds()}; the next save reads the store and merges again`+ledgerSaid()); }
    else if(e&&e.unread){ hold=true; ledgerStorePending=true; ledgerUnreadSet(e); storeNote("store: NOT SAVED"+ledgerSaid()); }
    else{ hold=!ledgerStorePending&&!(e&&e.slow); ledgerStorePending=true;       // an edit made meanwhile, or a save that slept, is tried at once; else the next edit, or the page's close, tries again
      storeNote(`store: SAVE FAILED (${e&&e.code||e&&e.message||e}) — ${ledgerHolds()} (the store keeps its last whole rev); Export the ledger to keep it`+(hold?ledgerSaid():ledgerSay)); } }
  ledgerStoreSaving=false; if(ledgerStorePending&&!hold) ledgerStoreFlush();
}
function scheduleLedgerStore(){
  if(!dbNS||ledgerStoreState==="unavailable"||ledgerStoreState==="loading") return;
  ledgerStorePending=true; ledgerPendingMark(); clearTimeout(ledgerStoreTimer);
  ledgerStoreTimer=setTimeout(()=>{ ledgerStoreTimer=null; ledgerStoreFlush(); },1500);
}
const _saveLedgerLocal=saveLedger, _loadLedgerLocal=loadLedger;
(function(){ const L0=loadLedger(); ledgerLocalRev=ledgerRevOf(L0); ledgerRemember(L0);
  let raw=null; try{ raw=localStorage.getItem(LEDGER_KEY); }catch(e){} if(raw!==null&&ledgerParse(raw)) ledgerMine=ledgerRaw=raw; })();
loadLedger=function(){ return ledgerLocalNow(true); };
saveLedger=function(L){ const d=ledgerSaveLocal(L);
  if(ledgerStoreState==="loading"||ledgerStoreState==="unavailable") ledgerPendingMark();   // #1399: a page that never reaches the store leaves its edits to be merged, not set aside, by the next one
  if(ledgerStoreState==="loading"){ ledgerQueued++; storeNote(`store: loading… (${ledgerQueued} edits queued)`); }
  else if(ledgerStoreState==="unavailable") storeNote(LEDGER_NOSTORE+(storageOK?"":` · ⚠ NOT kept: ${ledgerHolds()}; Export the ledger to keep it`));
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
const LEDGER_NOSTORE="store: this browser only (the private store is not available in this view)";
async function ledgerStoreBoot(){
  try{ dbNS=await claude.use("db"); }catch(e){ dbNS=null; }
  if(!dbNS){ ledgerStoreState="unavailable"; storeNote(LEDGER_NOSTORE+(ledgerQueued?` · ${ledgerQueued} edit(s) `+(storageOK?"kept in this browser":`NOT kept: ${ledgerHolds()}`):"")); return; }
  try{
    const h=await ledgerHeadLists(await ledgerHead()); if(h) ledgerStand(h);
    const S=await ledgerStoreWhole(h);
    const queued=ledgerQueued, local=ledgerLocalNow(), pend=ledgerPendingOthers();
    const localRaw=(function(){try{return localStorage.getItem(LEDGER_KEY);}catch(e){return null;}})();
    ledgerStoreRev=ledgerHeadRev(h);
    if(S){
      const sRev=ledgerStoreRev, lRev=ledgerRevOf(local);
      const asideFail=e=>{ ledgerQueued=0; ledgerStoreState="ready"; ledgerStorePending=true;
        storeNote(`store: ${e.message} · nothing was merged or written: the store's rev ${sRev} stands, and ${ledgerHolds()} (rev ${lRev}); the next save reads the store and merges again`); };
      if(queued||pend.length||lRev>sRev){
        let r; try{ r=ledgerMergeSave(S,local); }catch(e){ if(!(e&&e.asideFailed)) throw e; asideFail(e); return; }
        ledgerQueued=0; ledgerStoreState="ready"; ledgerPendingAdopted=pend; if(r.m.calls.conflicts+r.m.fills.conflicts>0){ ledgerTell(ledgerMergeText(r.m,sRev)); ledgerSeenHead=ledgerHeadId(h); } ledgerTell(r.collapse); ledgerRerender();
        const what=queued?`${queued} queued edit(s)`:pend.length?`this browser's unsaved edit(s) (an earlier page's store write had not landed when it closed)`
          :`this browser's newer copy (rev ${lRev} > the store's ${sRev})`;
        storeNote(`store: merging ${what} into the store…`);
        await ledgerStoreFlush(queued?`merged ${queued} queued edit(s) and saved`:pend.length?"merged this browser's unsaved edit(s) and saved,":"wrote this browser's newer copy up,");
        return;
      }
      const aside=ledgerSetAside(S,local,sRev);
      if(aside.failed){
        ledgerStoreState="ready";
        storeNote(`store: ${ledgerAsideFailText(aside.n)} · nothing was written: the store's rev ${sRev} stands as it is and is not loaded here; `
          +`this browser shows its own copy (rev ${lRev} ≤ ${sRev}); the next save reads the store and merges by id before it writes · free browser storage, or Export the ledger to keep it`);
        ledgerRerender();
        return;
      }
      S.rev=sRev; const had=ledgerCounts(S); ledgerKeepLocal(S); ledgerLocalRev=sRev; ledgerSeenHead=ledgerHeadId(h); ledgerStoreState="ready";
      storeNote(`store: the private store (owner only), rev ${sRev}${h.rev==null?" (a v2 header: read from the legacy chunks; the next save writes rev 1 and up)":""}, last saved ${h.saved_at?new Date(h.saved_at).toLocaleString():"—"} · ${had.calls} calls · ${had.fills} fills · ${ledgerCached()}`
        +(aside.n?` · ⚠ ${aside.n} record(s) of this browser's older copy (rev ${lRev} ≤ ${sRev}) the store does not hold were set aside in this browser (${LEDGER_SET_ASIDE_KEY}), not merged`:""));
      ledgerRerender(); const said=ledgerWarnLocal().dismissed; if((h.warnings||[]).some(f=>!f.dismissed_at&&said[f.id])) scheduleLedgerStore();      // a press no save has carried yet
      return;
    }
    ledgerStoreState="ready"; ledgerQueued=0; ledgerPendingAdopted=pend;
    if(localRaw||queued){ storeNote("store: migrating this browser's ledger to the private store…"); await ledgerStoreFlush("migrated"); }
    else storeNote("store: the private store (owner only) — empty; the first logged call or import saves to it");
  }catch(e){
    ledgerStoreState="error"; if(ledgerQueued) ledgerStorePending=true;
    ledgerUnreadSet(e);                         // 834 1(b): and no later save writes over a store that does not read whole
    storeNote("store: could not read the private store"+(storageOK?"; this browser's copy stands"+(ledgerQueued?` · ${ledgerQueued} edit(s) kept in this browser`:""):""));
  }
}
ledgerStoreBoot();
// ---- the import
function upsertCalls(L,fresh,opts){
  opts=opts||{};
  const idx=new Map(), pos=new Map();
  L.calls.forEach((c,i)=>{ const k=callKey(c); if(!idx.has(k)) idx.set(k,i);
    const p=instKey(c); if(!pos.has(p)) pos.set(p,i); });
  let added=0,updated=0,kept=0,repriced=0;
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
