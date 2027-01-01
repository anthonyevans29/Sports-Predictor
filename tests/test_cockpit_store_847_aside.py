"""THE COCKPIT'S STORE, ADDENDUM 847 ITEM 3(a) (ARCHITECT 2026-12-31 10:01 ET, #1399), verbatim: "WHAT IS SET ASIDE GOES INTO
THE STORE. As built it lies in one browser's own storage: no control shows it, the export leaves it out, the header does not
count it, and a browser's storage can come back empty. 1(e) says "set aside and counted in the note, never dropped". RULED:
each version set aside is written to the store, in documents of its own beside the kept sets; the header carries their count
for my morning read; the export carries them in a section of their own, which no import reads back. The page deletes none of
them. Your rule that a set-aside which cannot be written stops the merge, the save or the import stays."

The last sentence is tested in test_cockpit_merge_834e. The harness, its in-memory store and its tabs are those of
test_cockpit_store_834. All scenarios run in one node process, each on a store of its own. Every record is invented.
"""
import json
from pathlib import Path

import pytest

import test_cockpit_store_315 as base
from test_cockpit_store_834 import SCENARIOS as BASE, runner

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DOC_LIMIT = 256 * 1024                                      # the store takes no larger document

SCENARIOS = r"""
const AT=m=>new Date(Date.parse("2026-11-09T12:00:00Z")+m*60000).toISOString(), LEFT="bd_ledger_v1_set_aside";
const pos=x=>call("s1",{units:1,market_p:0.5,updated_at:AT(-60),...x}), at=(p,m)=>({order_type:"limit",fill_price:p,fill_recorded_at:AT(-30),...(m==null?{}:{updated_at:AT(m)})});
const kfill=(fee,m)=>({id:"k1",ticker:"T",qty:1,open_fee:fee,updated_at:AT(m)}), later=(db,m)=>{ db.clock.now+=(m||1)*60000; };
const ledger=(cs,fs,rev)=>Object.assign(book(cs,[],{rev}),{fills:fs||[]}), stored=(cs,fs)=>{ const db=makeDb(); seedStore(db,ledger(cs,fs,15),15); return db; };
// a browser whose own copy is an older one (the store's is the later at its load)
const older=(db,cs,fs,x)=>makeTab(db,{local:{[KEY]:JSON.stringify(ledger(cs,fs,9))},...x});
const price=(T,p,fee)=>T.edit(L=>{ Object.assign(L.calls.find(c=>c.id==="s1"),at(p)); if(fee!=null) L.fills[0].open_fee=fee; });
const bring=async(T,inc)=>{ if(!T.imports){ T.imports=true; T.ev(IMPORT); } T.ctx.__inc=inc; await T.ev("importLedgerDoc(__inc)"); return T.el("ledgerNote").textContent; };
const tag=v=>v.calls.map(c=>`${c.id} ${c.fill_price??"-"}`).concat(v.fills.map(f=>`${f.id} ${f.open_fee}`));
const docs=db=>[...db.docs].filter(([k])=>k.startsWith(ASIDES)).map(([k,d])=>({...clone(d),path:k,data:undefined,v:tag(JSON.parse(d.data)),bytes:Buffer.byteLength(JSON.stringify(d))}));
const versions=db=>docs(db).flatMap(d=>d.v).sort(), count=db=>head(db).aside||null, live=async db=>tag((await readStore(db)).L);
// two devices price one call and one Kalshi fill: the second one's save sets the first one's versions aside
const two=async(fee=[0.17,0.2])=>{ const db=stored([pos()],[kfill(0.1,-60)]), A=makeTab(db), B=makeTab(db); await settle(); later(db); price(A,0.47,fee[0]); await A.drain(); const none=count(db); later(db); price(B,0.49,fee[1]); return {db,A,B,none}; };
const M={};
M.doc=async()=>{ const {db,B,none}=await two(); await B.drain(); return {none,docs:docs(db),count:count(db),live:await live(db),tab:B.ev("LEDGER_TAB"),build:B.ev("COCKPIT_BUILD")}; };
// one version met again: by the page's next save; by another device's old copy; by another try of a save that failed, on the same page and on the page opened after it
M.again=async()=>{ const o={}; { const {db,B}=await two(); await B.drain(); const was=docs(db), v=JSON.parse(asideDocs(db)[0].data); later(db); add(B,"b2"); await B.drain(); later(db); const C=older(db,v.calls,v.fills); await settle(); add(C,"c1"); await C.drain(); o.device=[JSON.stringify(docs(db))===JSON.stringify(was),count(db)];
    const D=older(db,v.calls,[]); await settle(); later(db); add(D,"d1"); await D.drain(); o.part=count(db); }
  for(const how of ["same page","next page"]){ const {db,B}=await two(); db.failSet=p=>p.startsWith("ledger_chunks/"); await B.drain(); const a=[versions(db),(await live(db))[0]]; db.failSet=null; later(db); const T=how==="same page"?B:makeTab(db,{local:Object.fromEntries(B.store)}); await settle(); add(T,"t1"); await T.drain(); o[how]={a,b:versions(db),live:(await live(db))[0],count:count(db)}; }
  { const {db,A,B}=await two(); await B.drain(); later(db); price(A,0.51); await A.drain(); o.beside=docs(db).sort((a,b)=>a.at<b.at?-1:1).map(d=>d.v); } return o; };
M.still=async()=>{ const o={}, ups=db=>{ let n=0; const T=makeTab(Object.assign({},db,{clock:db.clock,doc:p=>{ const d=db.doc(p); return Object.assign({},d,{update:async x=>{ if(p==="cockpit/ledger") n++; return d.update(x); }}); }})); return ()=>n; };
  { const db=stored([pos()]), n=ups(db); await settle(); o.none=[n(),count(db)]; } { const {db,B}=await two(); await B.drain(); const n=ups(db); await settle(); o.right=[n(),count(db)]; } return o; };
// many versions, and large ones, in one import; then the store refuses the second document once, and the import is made again
const big=async(n,size,refuse)=>{ const cs=x=>Array.from({length:n},(_,i)=>pos({id:"p"+i,game:`g${i} a @ h`,...x})), db=stored(cs(at(0.47))), T=makeTab(db); await settle(); later(db); const file={calls:cs({...at(0.4,-90),memo:"x".repeat(size)}).concat([call("n1")])}; let k=0; if(refuse) db.failSet=p=>p.startsWith(ASIDES)&&++k===2;
  const o={}; if(refuse){ o.said=await bring(T,file); o.first=docs(db).length; o.local=ids(T.local()).includes("n1"); db.failSet=null; } await bring(T,file); await T.drain(); const d=docs(db); return {...o,n:d.length,bytes:Math.max(...d.map(x=>x.bytes)),each:d.every(x=>x.calls===x.v.length&&x.fills===0),v:versions(db),count:count(db),live:(await live(db)).length}; };
M.big=async()=>({many:await big(40,20000),large:await big(3,119000),refused:await big(3,100000,true)});
// the header's count: after a load, a merge, an import, a second device's merge, and a save with nothing of its own; and another
// device's load that sets a version aside while a save is under way
M.count=async()=>{ const db=stored([pos(at(0.45))],[kfill(0.1,-60)]), o={}; const O=older(db,[pos(at(0.4,-90))]); await settle(); o.load=[count(db),switches(db)]; const A=makeTab(db), B=makeTab(db), C=makeTab(db); await settle();
  later(db); price(A,0.47); await A.drain(); later(db); price(B,0.49); await B.drain(); o.merge=count(db); later(db); await bring(A,{calls:[pos(at(0.41,-80))],fills:[kfill(0.3,-80)]}); await A.drain(); o.imported=count(db);
  later(db); price(C,0.51); await C.drain(); o.second=count(db); later(db); const N=makeTab(db); await settle(); add(N,"n1"); await N.drain(); o.plain=count(db); o.there=versions(db);
  { const db=stored([pos(at(0.47))]), z=nap(), T=makeTab(Object.assign({},db,{doc:p=>{ const d=db.doc(p); return Object.assign({},d,{set:async x=>{ if(p.startsWith("ledger_chunks/")) await z.wait(); return d.set(x); }}); }})); await settle(); z.armed=true; later(db); add(T,"n1"); await T.fireTimers();
    older(db,[pos(at(0.4,-90))]); await settle(); const mid=count(db); z.wake(); await settle(); await T.drain(); o.during=[mid,count(db),(await held(db)).calls]; } return o; };
// the documents cannot be read while a merge sets another version aside
M.unread=async()=>{ const {db,A,B}=await two([]); await B.drain(); const o={was:count(db)}; db.failQuery="resource_exhausted"; later(db); price(A,0.51); await A.drain(); o.then=[count(db),versions(db)]; later(db); add(A,"a2"); await A.drain(); o.next=count(db); db.failQuery=null; const N=makeTab(db); await settle(); later(db); add(N,"n1"); await N.drain(); o.read=count(db);
  { const db=stored([pos()]); db.failQuery="resource_exhausted"; const T=makeTab(db); await settle(); add(T,"n1"); await T.drain(); o.never=count(db); } return o; };
// a store that holds more documents than one answer gives
M.pages=async()=>{ const {db,B}=await two(); for(let i=0;i<230;i++){ const id="d"+String(i).padStart(4,"0"); db.docs.set(ASIDES+id,{id,calls:1,fills:0,data:JSON.stringify({calls:[pos({id:"q"+i})],fills:[]})}); } await B.drain(); return count(db); };
// an older page, open since before, saves last: the build before 834 writes no lists, build 1409 writes lists without the count
M.older=async()=>{ const o={}; for(const k of ["834","1409"]){ const {db,B}=await two(), P=makeTab(db,{page:k==="834"?BEFORE834:PAGE1409}); await settle(); await B.drain(); const was=JSON.stringify(docs(db)); later(db); add(P,"p1"); await P.drain(); const a=[count(db),head(db).build||null]; later(db); const N=makeTab(db); await settle(); const fresh=[count(db)]; add(N,"n1"); await N.drain(); fresh.push(count(db));
  later(db); add(B,"b2"); await B.drain(); o[k]={a,fresh,open:count(db),same:JSON.stringify(docs(db))===was,held:(await held(db)).calls}; } return o; };
// the page's own Copy ledger (JSON) control, and the import of what it gave into another ledger
const copied=async T=>{ if(!T.exports){ T.exports=true; T.ctx.navigator={clipboard:{writeText:async t=>{ T.text=t; }}}; T.ev(EXPORT); } const p=press(T,"copyLedgerBtn"); await settle(); await T.drain(); await p; return {file:JSON.parse(T.text),note:T.el("ledgerNote").textContent}; };
M.exported=async()=>{ const {db,B}=await two(); await B.drain(); later(db); const X=older(db,[call("x9"),pos(at(0.42,-90))]); await settle(); const o={}, sees=e=>({set:e.file.set_aside,live:tag(e.file),note:e.note}), e=await copied(X); o.e={...sees(e),v:e.file.set_aside.sets.flatMap(tag).sort(),sets:e.file.set_aside.sets.map(s=>[!!s.id,!!s.at,!!s.reason])};
  const other=stored(["z1"]), Z=makeTab(other); await settle(); later(other); o.said=await bring(Z,e.file); await Z.drain(); const r=await readStore(other); o.z={live:tag(r.L),keys:Object.keys(r.L).sort(),docs:docs(other).length,count:count(other),anywhere:/x9|0\.4[27]/.test(JSON.stringify([[...other.docs.values()],[...Z.store.values()]]))};
  db.failQuery="resource_exhausted"; o.refused=sees(await copied(X)); db.failQuery=null; const hang={where:()=>hang,orderBy:()=>hang,limit:()=>hang,get:()=>new Promise(()=>{})}, H=makeTab(Object.assign({},db,{clock:db.clock,collection:p=>p+"/"===ASIDES?hang:db.collection(p)})); await settle(); o.mute=sees(await copied(H));
  // no store in this view; a version in this browser alone, put there by the export's own look at another tab's text; and one in this open page alone
  const V=makeTab(null,{clock:db.clock,local:Object.fromEntries(X.store)}); await settle(); o.none=sees(await copied(V));
  for(const how of ["browser","page"]){ const db=stored([pos()]), T=makeTab(db); await settle(); later(db); price(T,0.47); const L=T.local(); later(db); Object.assign(L.calls[0],at(0.49,3)); Object.assign(L,{updated_at:AT(3),rev:L.rev+1}); T.store.set(KEY,JSON.stringify(L)); if(how==="page") T.ls.fail=()=>true; T.timers.clear();
    if(!T.exports){ T.exports=true; T.ctx.navigator={clipboard:{writeText:async t=>{ T.text=t; }}}; T.ev(EXPORT); } await press(T,"copyLedgerBtn"); const e=JSON.parse(T.text), v=e.set_aside; o[how]={live:tag(e),keys:Object.keys(v).sort(),v:tag(v["in_this_"+how]||{calls:[],fills:[]}),note:T.el("ledgerNote").textContent}; } return o; };
// ten saves over twenty days
M.days=async()=>{ const {db,B}=await two(); await B.drain(); const was=JSON.stringify(docs(db)); for(let d=0;d<10;d++){ later(db,2*24*60); add(B,"d"+d); await B.drain(); } return {same:JSON.stringify(docs(db))===was,count:count(db),deleted:[...new Set(db.log.filter(l=>l[0]==="delete").map(l=>l[1].split("/")[0]))]}; };
// what an earlier build left in this browser: found at the load; put there while the page is open; and a store that refuses it
const JUNK=JSON.stringify({set_aside_at:AT(-600),store_rev:12,local_rev:11,calls:[pos(at(0.4,-90))],fills:[kfill(0.3,-90)]}), browser=T=>T.store.has(LEFT)?tag(JSON.parse(T.store.get(LEFT))):null;
M.left=async()=>{ const o={}; { const db=stored([pos(at(0.47))]), T=makeTab(db); await settle(); T.store.set(LEFT,JUNK); later(db); let early=null; const set=db.docs.set.bind(db.docs), del=T.store.delete.bind(T.store); T.store.delete=k=>{ if(k===LEFT&&early===null) early=versions(db).length; return del(k); }; add(T,"n1"); await T.drain(); o.save={browser:browser(T),v:versions(db),count:count(db),early,reasons:docs(db).map(d=>d.reason),held:(await held(db)).calls}; }
  { const db=stored([pos(at(0.47))]); db.failSet=p=>p.startsWith(ASIDES); const T=makeTab(db,{local:{[LEFT]:JUNK}}); await settle(); const a=[browser(T),versions(db)]; later(db); add(T,"n1"); await T.drain(); o.refused={a,b:[browser(T),versions(db)],held:(await held(db)).calls,note:T.note(),file:tag((await copied(T)).file.set_aside.in_this_browser)}; db.failSet=null; later(db); add(T,"n2"); await T.drain(); o.then={browser:browser(T),v:versions(db),count:count(db),note:T.note()}; } return o; };
S.all=async()=>{ const o={}; for(const k of Object.keys(M)) o[k]=await M[k]().catch(e=>({error:String(e&&e.stack||e)})); return o; };
"""


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    html = base._html()
    copy = html[html.index('$("copyLedgerBtn").addEventListener("click"'):]
    export = "\n".join([base._line(html, "const LEDGER_ASIDE_WAIT="), base._fn(html, "ledgerExport"), copy[:copy.index("\n});") + 4]])
    page = (FIXTURES / "cockpit_store_1409.js").read_text(encoding="utf-8").split("// ---- the import\n")[0]
    given = (f"const EXPORT={json.dumps(export)}, PAGE1409={json.dumps(page)},\n"
             'BEFORE834=fs.readFileSync(process.argv[2].replace(/[^\\/]+$/,"before.js"),"utf8");\n')
    return runner(tmp_path_factory, BASE + given + SCENARIOS)("all")


def _of(got, name):
    assert "error" not in got[name], got[name]
    return got[name]


def _n(calls, fills=0):
    return {"calls": calls, "fills": fills}


def test_each_version_set_aside_is_a_document_beside_the_kept_sets(got):
    """ "each version set aside is written to the store, in documents of its own beside the kept sets" """
    o = _of(got, "doc")
    assert o["none"] is None and o["live"] == ["s1 0.49", "k1 0.2"]
    [d] = o["docs"]
    assert d["path"] == "cockpit/ledger/aside/" + d["id"] and d["v"] == ["s1 0.47", "k1 0.17"]
    assert (d["calls"], d["fills"]) == (1, 1) and d["build"] == o["build"] and d["writer"] == o["tab"]
    assert d["at"].startswith("2026-11-09T12:02:") and d["clock"] == "store"      # the store's own time, and it says so
    assert d["reason"].startswith("not kept by an id-merge with the store")
    assert o["count"] == _n(1, 1)


def test_a_version_met_again_is_written_once(got):
    """Another save, another device and another try after a save that failed meet the same version: one document, one count."""
    o = _of(got, "again")
    assert o["device"] == [True, _n(1, 1)]
    assert o["part"] == _n(1, 1)                            # a device that held only the call: still one version of each
    for how in ("same page", "next page"):
        t = o[how]
        assert t["a"] == [["k1 0.17", "s1 0.47"], "s1 0.47"], how      # set aside, and the save did not go through
        assert t["b"] == ["k1 0.17", "s1 0.47"] and t["live"] == "s1 0.49", how
        assert t["count"] == _n(1, 1), how                  # by the page opened after it too, which finds the document there
    assert o["beside"] == [["s1 0.47", "k1 0.17"], ["s1 0.49"]]      # met beside another one: only that one is written


def test_the_count_of_a_page_that_wrote_nothing_makes_no_write(got):
    """A load that finds the header's count right, or nothing set aside at all, leaves the header alone."""
    assert _of(got, "still") == {"none": [0, None], "right": [0, _n(1, 1)]}


def test_many_or_large_versions_go_into_several_documents_the_store_takes(got):
    """No document passes the store's limit, and each version is in one of them, whole."""
    o = _of(got, "big")
    for k, n, docs in (("many", 40, 2), ("large", 3, 3)):
        assert o[k]["n"] >= docs and o[k]["bytes"] <= DOC_LIMIT and o[k]["each"], (k, o[k]["n"], o[k]["bytes"])
        assert o[k]["v"] == sorted(f"p{i} 0.4" for i in range(n)) and o[k]["count"] == _n(n) and o[k]["live"] == n + 1


def test_a_set_aside_cut_short_is_finished_by_the_next_try(got):
    """One of three documents is in the store when it refuses the second: nothing is imported, and the next try writes the other two."""
    r = _of(got, "big")["refused"]
    assert r["first"] == 1 and not r["local"] and r["said"].startswith("Import failed: SET-ASIDE FAILED")
    assert r["n"] == 3 and r["v"] == ["p0 0.4", "p1 0.4", "p2 0.4"] and r["count"] == _n(3) and r["live"] == 4


def test_the_header_carries_the_count_after_each_way_a_version_is_set_aside(got):
    """ "the header carries their count for my morning read" """
    o = _of(got, "count")
    assert o["load"] == [_n(1), 0]                          # at a load, with no save made
    assert o["merge"] == _n(2) and o["imported"] == _n(3, 1) and o["second"] == _n(4, 1)
    assert o["plain"] == o["second"]                        # a page that set nothing aside hands it on
    assert o["there"] == ["k1 0.3", "s1 0.4", "s1 0.41", "s1 0.47", "s1 0.49"]
    assert o["during"] == [_n(1), _n(1), ["n1", "s1"]]      # the save's own header does not put the old count back


def test_the_count_does_not_fall_when_the_documents_cannot_be_read(got):
    """What the header said stands and says that it is not the last word (`unread`), in the next save too; once they are read it is right.
    It is never an estimate: one that is too high would never come down."""
    o = _of(got, "unread")
    assert o["was"] == _n(1) and o["then"] == [dict(_n(1), unread=True), ["s1 0.47", "s1 0.49"]]
    assert o["next"] == dict(_n(1), unread=True) and o["read"] == _n(2)
    assert o["never"] is None                               # a page that set nothing aside says nothing of a count it could not make


def test_the_count_reads_every_document_however_many(got):
    """The store answers a page at a time: 230 documents, and the one this save wrote."""
    assert _of(got, "pages") == _n(231, 1)


def test_an_older_page_that_saves_takes_no_version_away(got):
    """The older page's own header lacks the count. The documents stay, and the next page of this build counts them and puts it back, at its load."""
    o = _of(got, "older")
    assert o["834"]["a"] == [None, None] and o["1409"]["a"] == [None, "1409 · 2026-12-30"]
    for k in ("834", "1409"):
        assert o[k]["same"] and o[k]["open"] == _n(1, 1) and "p1" in o[k]["held"], k
        assert o[k]["fresh"] == [_n(1, 1)] * 2, k            # by a page that never knew it


def test_the_export_carries_them_in_a_section_of_their_own(got):
    """ "the export carries them in a section of their own, which no import reads back" """
    o = _of(got, "exported")
    e = o["e"]
    assert e["live"] == ["s1 0.49", "k1 0.2"] and e["v"] == ["k1 0.17", "s1 0.42", "s1 0.47", "x9 -"]
    assert (e["set"]["calls"], e["set"]["fills"]) == (3, 1) and e["sets"] == [[True] * 3] * 2 and "not_read" not in e["set"]
    assert "With 4 version(s) set aside by earlier merges, in a section no import reads back." in e["note"]
    z = o["z"]
    assert "1 new · 0 updated" in o["said"] and z["live"] == ["z1 -", "s1 0.49", "k1 0.2"]
    assert z["keys"] == ["calls", "fills", "meta", "rev", "updated_at"]
    assert z["docs"] == 0 and z["count"] is None and not z["anywhere"]


def test_an_export_that_could_not_read_the_store_says_so(got):
    """In the file and in the note, where the store refuses and where it never answers; the ledger itself is in the file."""
    o = _of(got, "exported")
    for k, why in (("refused", "injected failure"), ("mute", "no answer in 4 seconds")):
        assert o[k]["set"]["not_read"] == why and o[k]["set"]["sets"] == [] and o[k]["live"] == ["s1 0.49", "k1 0.2"]
        assert f"What earlier merges set aside in the store is NOT in it ({why})" in o[k]["note"], k


def test_an_export_in_a_view_without_the_store_says_so(got):
    """There is a store, but not in this view: the empty section is not the whole story."""
    o = _of(got, "exported")["none"]
    assert o["set"]["not_read"] == "the private store is not available in this view" and o["set"]["calls"] == 0
    assert "NOT in it (the private store is not available in this view)." in o["note"] and "do it again" not in o["note"]


@pytest.mark.parametrize("where", ["browser", "page"])
def test_an_export_carries_what_is_not_in_the_store_yet(got, where):
    """Another tab's later price replaced this page's: the version that gave way is in the file from the first press on."""
    o = _of(got, "exported")[where]
    assert o["live"] == ["s1 0.49"] and "in_this_" + where in o["keys"] and o["v"] == ["s1 0.47"]
    assert "With 1 version(s) set aside by earlier merges" in o["note"]


def test_the_page_deletes_none_of_them(got):
    """ "The page deletes none of them." Ten saves over twenty days: kept sets go when their 14 days are over, no version does."""
    assert _of(got, "days") == {"same": True, "count": _n(1, 1), "deleted": ["ledger_chunks"]}


def test_what_an_earlier_build_left_in_the_browser_moves_to_the_store(got):
    """With the next save; the browser's own copy goes only once the store holds it."""
    o = _of(got, "left")["save"]
    assert o["browser"] is None and o["v"] == ["k1 0.3", "s1 0.4"] and o["early"] == 2
    assert o["count"] == _n(1, 1) and o["held"] == ["n1", "s1"] and o["reasons"] == ["left in this browser by an earlier page"]


def test_a_store_that_refuses_it_loses_nothing_and_stops_no_save(got):
    o = _of(got, "left")
    r, there = o["refused"], ["s1 0.4", "k1 0.3"]
    assert r["a"] == r["b"] == [there, []] and r["held"] == ["n1", "s1"] and r["file"] == there
    assert "2 version(s) set aside earlier lie in this browser alone (bd_ledger_v1_set_aside): the store did not take them" in r["note"]
    assert o["then"]["browser"] is None and o["then"]["v"] == sorted(there) and o["then"]["count"] == _n(1, 1) and "⚠" not in o["then"]["note"]
