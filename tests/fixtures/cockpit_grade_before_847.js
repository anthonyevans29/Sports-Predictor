// The Cockpit's grade as main held it before addendum 847 item 2(b) moved its arithmetic into one function: the page's own
// lines word for word, its comment lines and empty lines dropped. tests/test_cockpit_grade_847.py runs it beside the page's.
function clvBlock(c,o){
  const f=o&&o.close&&o.close.fair;
  const dl=isDrawLadder(c);
  const q=dl||!f||f[c.pick]==null?null:c.call_type==="ladder"?(f.DRAW==null?null:f[c.pick]+f.DRAW):f[c.pick];
  if(!f||c.call_type==="parlay_leg"||(q==null&&!dl)) return null;
  const r4=x=>x==null?null:+(+x).toFixed(4);
  const fair={}; for(const k of ["HOME","AWAY","DRAW"]) if(f[k]!=null) fair[k]=r4(f[k]);
  if(dl) return {version:CLOSE_REF_V,q_close:null,fair,close_at:o.close.at||null,close_source:o.close.source||null,
    ref_move_claim:null,ref_move_relog:null,quoted_edge_relog:null,no_instrument:DRAW_LADDER_LABEL};
  return {version:CLOSE_REF_V,q_close:r4(q),fair,close_at:o.close.at||null,close_source:o.close.source||null,
    ref_move_claim:c.claim_market_p!=null?r4(q-c.claim_market_p):null,
    ref_move_relog:c.exec_market_p!=null?r4(q-c.exec_market_p):null,
    quoted_edge_relog:c.exec_cost!=null?r4(q-c.exec_cost):null};
}
function gradeLedger(L,outs){
  const today=localDate(); let graded=0;
  for(const c of L.calls){
    if(c.status==="graded"||c.result){                       // #208: graded earlier, close arrives later
      if(!c.close_ref&&c.call_type!=="parlay_leg"){ const b=clvBlock(c,findOutcome(c,outs)); if(b) c.close_ref=b; }
      continue; }
    if(pushedLeg(c)&&(c.match_id!=null||ticketSettled(L.calls.filter(x=>x.parlay_id===c.parlay_id)))) continue;
    const o=findOutcome(c,outs);
    if(!o){ if(idMismatch(c,outs)) c.id_mismatch=true; continue; }
    delete c.id_mismatch;
    if(c.match_id==null) c.legacy_join=true; else delete c.legacy_join;
    const rd=redatedLabel(c.kickoff,o.date);
    if(rd){ c.void_redated=rd; c.status="void"; continue; }
    if(c.void_redated){ delete c.void_redated; c.status="open"; }
    if(isDrawLadder(c)){
      c.result=null; c.graded_date=today; c.status="graded";
      const b=clvBlock(c,o); if(b) c.close_ref=b;
      c.units_returned=null; c.claim_units_returned=null;
      c.no_instrument=DRAW_LADDER_LABEL; c.not_graded="not graded: "+DRAW_LADDER_LABEL;
      continue; }
    c.result=legResult(c,o); c.graded_date=today;
    if(c.call_type!=="parlay_leg"){ const b=clvBlock(c,o); if(b) c.close_ref=b; }
    if(c.call_type!=="parlay_leg"){
      c.status="graded";
      const u=isShadow(c)?0:c.units;
      c.units_returned=+settleReturn(u,c.result,execP(c)).toFixed(4);       // at the EXECUTION price
      if(isShadow(c))
        c.shadow_returned=+settleReturn(c.shadow_units||0,c.result,execP(c)).toFixed(4);
      if(c.claim_market_p!=null){                                           // claim-price counterfactual
        c.claim_units_returned=+settleReturn(u,c.result,c.claim_market_p).toFixed(4);
        if(isShadow(c))
          c.claim_shadow_returned=+settleReturn(c.shadow_units||0,c.result,c.claim_market_p).toFixed(4);
      }
      graded++;
    }
  }
  const tickets={}; L.calls.filter(c=>c.call_type==="parlay_leg").forEach(c=>(tickets[c.parlay_id]=tickets[c.parlay_id]||[]).push(c));
  for(const legs of Object.values(tickets)){
    if(ticketSettled(legs)) continue;                       // a ticket settles once (graded history is never rewritten)
    const kept=legs.filter(l=>!l.void_redated), moved=legs.length-kept.length;
    if(kept.some(l=>!l.result)&&!kept.some(l=>l.result==="loss")) continue;
    const stake=legs[0].units;
    const pay=price=>{ if(kept.some(l=>l.result==="loss")) return 0;
      const live=kept.filter(l=>l.result==="win");            // void/push legs drop
      return live.length?live.reduce((x,l)=>x/(price(l)||1),stake):stake; };
    const ret=pay(execP);
    const cret=kept.every(l=>l.claim_market_p!=null)?pay(l=>l.claim_market_p):null;
    const res=!kept.length?"push":ret===0?"loss":(kept.every(l=>l.result!=="win")?"void":"win");
    const day=kept.length?kept.map(x=>x.graded_date).sort().pop():today;
    for(const l of kept.length?kept:legs){
      if(kept.length) l.status="graded";                    // every leg moved: the void legs keep status and label
      l.units_returned=+ret.toFixed(4); l.ticket_result=res;
      if(cret!=null) l.claim_units_returned=+cret.toFixed(4);
      if(moved) l.ticket_legs=kept.length;
      l.graded_date=day; }
    graded++;
  }
  return graded;
}
