"use strict";
(() => {
 const m=JSON.parse(document.getElementById("audit-model").textContent);
 const $=id=>document.getElementById(id);
 const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined&&text!==null)n.textContent=String(text);return n;};
 const button=(text,cls="button")=>{const b=el("button",cls,text);b.type="button";return b;};
 const titles={pass:"Pass",fail:"Fail",unknown:"Unknown"};
 const changeLabels={unchanged:"Unchanged",intended:"Intended change",outside_scope:"Outside fixture intent",unknown:"Change unknown"};
 const reasons={
  protected_changed:"A protected field changed outside the fixture intent.",
  intent_value_mismatch:"Candidate value did not match the fixture intent.",
  rule_failed:"The recorded comparator failed this rule.",
  rule_unknown:"The comparator outcome is unknown.",
  missing_rule_evidence:"No matching comparator evidence was recorded for this field.",
  missing_candidate_field:"Field was missing from the complete candidate.",
  missing_candidate_target:"Target was missing from the complete candidate.",
  unplanned_candidate_field:"Candidate added a field outside the fixture intent.",
  candidate_incomplete:"Candidate capture is incomplete; a pass cannot be asserted.",
  missing_target_evidence:"No matching target evidence in the incomplete candidate.",
  intended_change:"Recorded comparator passed the intended fixture edit.",
  preserved:"Recorded field and rule evidence were preserved.",
  rule_identity_changed:"Candidate changed the rule identity outside the fixture scope."
 };
 const categoryNames={semantic:"Semantic",token:"Token",visual:"Visual",other:"Other"};
 const all=m.targets.flatMap(t=>t.fields.map(f=>({t,f})));
 const counts=Object.fromEntries(Object.keys(titles).map(s=>[s,all.filter(x=>x.f.status===s).length]));
 const outside=all.filter(x=>x.f.change==="outside_scope");
 const intended=all.filter(x=>x.f.change==="intended");
 const protectedDrift=all.filter(x=>x.f.reason==="protected_changed");
 let selected=[...m.targets].sort((a,b)=>{
  const order={fail:0,unknown:1,pass:2};
  return order[a.outcome]-order[b.outcome]||(Number(b.candidate_fields_missing)-Number(a.candidate_fields_missing));
 })[0]||null;
 let filter="all",rowsById=new Map();
 const filters=[...document.querySelectorAll("[data-filter]")];
 const viewport=t=>t.viewport_width_px===null?"Viewport dimensions unknown":t.viewport_width_px+" × "+t.viewport_height_px+" px";
 const pill=s=>el("span","target-badge "+s,titles[s]||"Unknown");
 function binding(label,value){
   const d=el("div","binding-line");d.append(el("small","",label),el("strong","",value));return d;
 }
 $("outcome").className="outcome "+m.outcome;
 $("outcome-word").textContent=titles[m.outcome];
 $("outcome-detail").textContent=(m.outcome==="fail"?"Recorded contract failure. ":m.outcome==="unknown"?"Required evidence is incomplete. ":"Recorded fixture checks passed. ")+counts.fail+" failed · "+counts.unknown+" unknown · "+counts.pass+" passed.";
 $("baseline-binding").append(binding("Site alias",m.site_id),binding("Revision alias",m.baseline_revision),binding("Baseline lock alias",m.baseline_digest));
 $("candidate-binding").append(binding("Site alias",m.site_id),binding("Revision alias",m.candidate_revision),binding("Intent alias",m.intent_digest));
 $("intent-detail").textContent=intended.length?
   intended.length+" recorded field change"+(intended.length===1?"":"s")+" marked as intended. This is not the full authorization plan.":"No recorded field change marked as intended. The full intent plan is not supplied.";
 const items=$("intent-list");
 if(intended.length){
  for(const {t,f} of intended.slice(0,5)){
   const row=el("div","intent-list-item");row.append(el("span","",f.field_label+" · "+viewport(t)),el("strong","",titles[f.status]));items.append(row);
  }
  if(intended.length>5)items.append(el("p","small","+"+(intended.length-5)+" more intended fields in Target matrix."));
 }
 const summaryLabels={pass:"Passed fields",fail:"Failed fields",unknown:"Unknown fields"};
 for(const s of ["pass","fail","unknown"]){
  const box=el("div","total-cell "+s);
  box.append(el("small","",summaryLabels[s]),el("strong","",counts[s]),el("span","",s==="fail"?outside.length+" outside fixture intent":s==="unknown"?"Not treated as pass":"Recorded comparator"));
  $("summary").append(box);
 }
 for(const kind of ["semantic","token","visual","other"]){
  const entries=all.filter(x=>x.f.category===kind);
  if(!entries.length&&kind==="other")continue;
  const row=el("div","coverage-row");row.append(el("span","dimension",categoryNames[kind]+(entries.length?"":" · no fields")));
  for(const s of ["pass","fail","unknown"]){
   const n=entries.filter(x=>x.f.status===s).length;
   const indicator=el("span","indicator");indicator.append(el("span","check-dot "+s),el("span","",entries.length?n+" "+titles[s].toLowerCase():"—"));row.append(indicator);
  }
  $("coverage-list").append(row);
 }
 // Missing viewport evidence only if all reported targets at one exact locked
 // viewport alias have absent-target evidence. Incomplete comparator alone
 // must not be labelled an absent viewport; physical devices aren't inferred.
 const viewportGroups=new Map();
 for(const t of m.targets){
   if(!viewportGroups.has(t.viewport_id))viewportGroups.set(t.viewport_id,[]);
   viewportGroups.get(t.viewport_id).push(t);
 }
 const missingGroups=[...viewportGroups.values()].filter(g=>g.every(t=>t.candidate_fields_missing));
 const missingUnknown=missingGroups.filter(g=>g.every(t=>t.outcome==="unknown"));
 const missingFail=missingGroups.filter(g=>g.some(t=>t.outcome==="fail"));
 let coverageText="Recorded checks only: no live site or raw screenshots.";
 if(missingUnknown.length)coverageText="UNKNOWN · No matching candidate target evidence at "+missingUnknown.map(g=>viewport(g[0])).join(", ")+". The viewport is not treated as a passing check. "+coverageText;
 else if(counts.unknown)coverageText="UNKNOWN · "+counts.unknown+" field check"+(counts.unknown===1?"":"s")+" lacks a complete recorded outcome. Missing comparator evidence is not treated as pass. "+coverageText;
 if(missingFail.length)coverageText="FAIL · Target removal recorded at "+missingFail.map(g=>viewport(g[0])).join(", ")+". "+coverageText;
 if(protectedDrift.length)coverageText=protectedDrift.length+" protected field regression"+(protectedDrift.length===1?"":"s")+" recorded. "+coverageText;
 $("coverage-note").textContent=coverageText;

 function matches(t){
  return filter==="all"||filter==="protected"&&t.fields.some(f=>f.change==="outside_scope")||
   filter==="intent"&&t.fields.some(f=>f.change==="intended")||filter==="unknown"&&t.fields.some(f=>f.status==="unknown");
 }
 function choose(t){
  selected=t;drawRows();drawDetail();
  if(window.matchMedia("(max-width:990px)").matches){
   $("target-detail").focus({preventScroll:true});$("target-detail").scrollIntoView({block:"start",behavior:"auto"});
  }else{
   const r=rowsById.get(t.target_alias);if(r)r.focus({preventScroll:true});
  }
 }
 function back(){
  const r=selected&&rowsById.get(selected.target_alias)||filters.find(x=>x.dataset.filter===filter)||filters[0];
  if(r){r.focus({preventScroll:true});r.scrollIntoView({block:"nearest",behavior:"auto"});}
 }
 function targetBreakdown(t){
  const i=t.fields.filter(f=>f.change==="intended").length,p=t.fields.filter(f=>f.change==="outside_scope").length,u=t.fields.filter(f=>f.status==="unknown").length;
  return t.fields.length+" checks · "+i+" intended · "+p+" outside · "+u+" unknown";
 }
 function drawRows(){
  const rows=m.targets.filter(matches);
  $("target-count").textContent=rows.length+" / "+m.targets.length+" shown";
  $("selection-note").textContent=selected&&!matches(selected)?"Selected target is outside the filter. Detail remains pinned.":"";
  rowsById=new Map();$("target-list").replaceChildren();
  const order={fail:0,unknown:1,pass:2};
  for(const t of [...rows].sort((a,b)=>order[a.outcome]-order[b.outcome]||(Number(b.candidate_fields_missing)-Number(a.candidate_fields_missing)))){
   const r=button("","target-row"),copy=el("div","");
   r.setAttribute("aria-pressed",String(selected===t));r.setAttribute("aria-controls","target-detail");
   copy.append(el("strong","",viewport(t)),el("small","",t.component_id),el("small","",targetBreakdown(t)));
   if(t.candidate_fields_missing)copy.append(el("small","","Candidate target evidence missing"));
   r.append(copy,pill(t.outcome));r.addEventListener("click",()=>choose(t));
   rowsById.set(t.target_alias,r);$("target-list").append(r);
  }
  if(!rows.length)$("target-list").append(el("p","empty","No targets match this view."));
 }
 function meta(label,value){
  const box=el("div","");box.append(el("small","",label),el("b","",value));return box;
 }
 function drawDetail(){
  const d=$("target-detail");d.replaceChildren();
  if(!selected){d.append(el("p","empty","No target selected."));return;}
  const t=selected,b=button("← Back to target matrix");
  b.addEventListener("click",back);d.append(b);
  const head=el("div","detail-title"),title=el("div","");
  title.append(el("p","caption","Exact target alias · "+t.target_alias),el("h3","",viewport(t)));
  head.append(title,pill(t.outcome));d.append(head);
  const identities=el("div","target-meta");identities.append(meta("Viewport alias",t.viewport_id),meta("Component alias",t.component_id));d.append(identities);
  const note=el("p","target-callout "+t.outcome,t.candidate_fields_missing?
    "Candidate target evidence missing. Review completeness before drawing conclusions.":
    t.outcome==="fail"?"One or more recorded field checks failed. Inspect scope and comparator details below.":
    t.outcome==="unknown"?"At least one field check lacks a complete outcome. Unknown is not approval.":
    "All recorded field checks passed for this target (fixture only).");
  d.append(note);
  const list=el("div","field-list");
  for(const f of t.fields){
   const card=el("article","field-row"),head=el("div","field-head");
   head.append(el("strong","",f.field_label+" · "+categoryNames[f.category]),pill(f.status));
   const group=el("div","field-group");
   group.append(el("span","change-tag "+f.change,changeLabels[f.change]),el("span","field-id",f.field_id+" / "+f.rule_id));
   card.append(head,group,el("p","",reasons[f.reason]||"Recorded reason unknown."));list.append(card);
  }
  d.append(list,el("p","no-render","Visual evidence here refers to recorded comparator results. The baseline/candidate screenshots and source site are not embedded or rendered."));
 }
 for(const b of filters)b.addEventListener("click",()=>{
  filter=b.dataset.filter;for(const f of filters)f.setAttribute("aria-pressed",String(f.dataset.filter===filter));drawRows();
 });
 drawRows();drawDetail();
})();
