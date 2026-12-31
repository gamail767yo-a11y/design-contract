"""Compose exact reviewed local fixtures: rules, RGB ROI, evidence and gate.

No real owner approval, source authentication, user-site input, network or
promotion. The sample fixture is invented. A typed correlation receipt does
not authenticate its source. A stale or missing selected result holds.
"""
from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
import argparse
import json

from .core import (AllowedChange,BaselineLock,ContractError,FieldKey,FieldValue,
                   Finding,IntentScope,Snapshot,ViewportSpec,value_digest,public_report)
from . import rules,visual,evidence


def _canonical(value):return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def _sha(value):return sha256(_canonical(value)).hexdigest()


@dataclass(frozen=True,slots=True)
class ComparedField:
    key:FieldKey
    rule_id:str
    baseline_value_sha256:str
    candidate_value_sha256:str|None
    expected_candidate_sha256:str
    comparator_status:str
    baseline_capture_sha256:str
    candidate_capture_sha256:str|None


def _scope_matches(result,context,key,rule_id):
    return ((result["viewport_id"],result["component_id"],result["field_id"],result["rule_id"])==
            (context.viewport_id,context.component_id,key.field_id,rule_id))


def _policy_fields(context,old,new,expected,old_capture,new_capture):
    """Only known explicit normalized fields feed fixed core field inventory."""
    before=rules.normalize_observation(old);after=rules.normalize_observation(new)
    allowance=tuple(rules.ExactAllowance(context,k,rules.normalized_digest(v)) for k,v in expected.items())
    comparison=rules.compare_fields(old,new,context=context,allowed_changes=allowance)
    by_key={r["field_id"]:r for r in comparison}
    if len(by_key)!=len(comparison) or set(before)!=set(after) or set(before)!=set(by_key):
        raise ContractError("policy_fixture_inventory_mismatch")
    if any(k not in before for k in expected):raise ContractError("policy_fixture_intent_mismatch")
    rows=[]
    for field,a in sorted(before.items()):
        b=after[field]
        key=FieldKey(context.viewport_id,context.component_id,field);r=by_key[field]
        if not _scope_matches(r,context,key,a.rule_id) or a.status!="known" or a.value_sha256 is None or b.rule_id!=a.rule_id:
            raise ContractError("policy_fixture_baseline_or_context_unknown")
        exp=rules.normalized_digest(expected[field]) if field in expected else a.value_sha256
        # Candidate unknown has no value digest and cannot silently satisfy
        # exact field inventory. Gate receives missing evidence, not a dummy value.
        rows.append(ComparedField(key,a.rule_id,a.value_sha256,b.value_sha256,exp,r["status"],old_capture,new_capture))
    return rows


def _protected_digest(data,w,h,roi):
    """Exact RGB bytes outside one explicit half-open bounding rectangle.

    Visual.compare independently checks the whole image and counts all
    changed pixels. The protected fingerprint is NOT a substitute for that
    comparator. The approved ROI intentionally does not claim that arbitrary
    visual changes inside it are desirable.
    """
    if type(data) is not bytes or len(data)!=w*h*3:
        raise ContractError("visual_fixture_pixel_length")
    if roi is not None and (type(roi) is not visual.Rect or not 0<=roi.x<w or not 0<=roi.y<h or
                            not 1<=roi.width<=w-roi.x or not 1<=roi.height<=h-roi.y):
        raise ContractError("visual_fixture_roi")
    desc={"width":w,"height":h,"roi":None if roi is None else [roi.x,roi.y,roi.width,roi.height]}
    d=sha256(_canonical(desc));src=memoryview(data)
    if roi is None:d.update(src)
    else:
        for y in range(h):
            start=y*w*3;end=start+w*3
            if roi.y<=y<roi.y+roi.height:
                left=start+roi.x*3;right=left+roi.width*3
                d.update(src[start:left]);d.update(src[right:end])
            else:d.update(src[start:end])
    return d.hexdigest()


def _visual_field(context,profile,old,new,roi,old_capture,new_capture,*,variant="rest",now=2,require_change=False):
    c=visual.DesignContext(context.site_id,context.baseline_revision,context.candidate_revision,
                           context.viewport_id,context.component_id)
    w=profile.width_px;h=profile.height_px
    pd=visual.profile_sha256(profile)
    def declaration(role,rev,data,sequence):
        return visual.FrameDeclaration(c,role,rev,f"fixture-{variant}-{role}-{sequence}",sequence,
                                       pd,w,h,"rgb8",sha256(data).hexdigest())
    baseline_ref=declaration("baseline",c.baseline_revision,old,1)
    candidate_ref=declaration("candidate",c.candidate_revision,new,2)
    rule=visual.VisualRule(c,"rule.pixel",profile,baseline_ref,candidate_ref,visual.Rect(0,0,w,h),
                           () if roi is None else (roi,))
    result=visual.compare(rule,visual.SelectedScreenshot(baseline_ref,old,True),
                           visual.SelectedScreenshot(candidate_ref,new,True),now_ms=now)
    if ((result.site_id,result.baseline_revision,result.candidate_revision,result.viewport_id,result.component_id,result.rule_id,result.field_id)!=
        (c.site_id,c.baseline_revision,c.candidate_revision,c.viewport_id,c.component_id,"rule.pixel","screenshot.region")
        or result.authorized or result.live_ready):
        raise ContractError("visual_fixture_result_binding")
    if result.status in ("pass","fail") and (result.baseline_sha256!=baseline_ref.pixels_sha256 or
        result.candidate_sha256!=candidate_ref.pixels_sha256 or result.profile_sha256!=pd or result.evidence_sha256 is None or result.metrics is None):
        raise ContractError("visual_fixture_evidence_missing")
    a=_protected_digest(old,w,h,roi);b=_protected_digest(new,w,h,roi)
    if result.status=="pass" and (a!=b or result.metrics.changed_outside_approved_pixels!=0):
        raise ContractError("visual_fixture_protected_mismatch")
    status=result.status
    if type(require_change) is not bool:raise ContractError("invalid_visual_fixture_expectation")
    if require_change and status=="pass" and result.metrics.changed_pixels==0:
        # An explicitly visible fixture edit must leave actual pixel evidence.
        # A matching DOM report plus unchanged screenshot is not a verified edit.
        status="unknown"
    old_proof=_sha(["fixture-visual-binding-v1",old_capture,result.rule_sha256,result.evidence_sha256,baseline_ref.pixels_sha256])
    new_proof=_sha(["fixture-visual-binding-v1",new_capture,result.rule_sha256,result.evidence_sha256,candidate_ref.pixels_sha256])
    row=ComparedField(FieldKey(c.viewport_id,c.component_id,"screenshot.region"),"rule.pixel",a,b,a,
                      status,old_proof,new_proof)
    metrics={"variant":variant,"viewport_width_px":w,"viewport_height_px":h,"status":status,
             "changed_pixels":None if result.metrics is None else result.metrics.changed_pixels,
             "changed_outside_approved_pixels":None if result.metrics is None else result.metrics.changed_outside_approved_pixels}
    return row,metrics


def _exact_field(v,c,field,rule,before,after,expected,old_receipt,new_receipt):
    a=value_digest(before);b=value_digest(after);e=value_digest(expected)
    return ComparedField(FieldKey(v,c,field),rule,a,b,e,"pass" if b==e else "fail",old_receipt,new_receipt)


def _gate(site,old_revision,new_revision,profile,viewports,rows,*,missing_viewports=(),stale=False,alias_key=None):
    """Fresh in-memory exact ledger bind; no externally supplied verdict."""
    if type(rows) is not tuple or not rows or any(type(r) is not ComparedField for r in rows):
        raise ContractError("invalid_composed_inventory")
    if len({r.key for r in rows})!=len(rows):raise ContractError("duplicate_composed_field")
    base_fields=tuple(FieldValue(r.key,r.rule_id,r.baseline_value_sha256) for r in rows)
    selected=tuple(r for r in rows if r.key.viewport_id not in missing_viewports and r.candidate_value_sha256 is not None)
    cand_fields=tuple(FieldValue(r.key,r.rule_id,r.candidate_value_sha256) for r in selected)
    complete=len(selected)==len(rows)
    baseline=Snapshot(site,old_revision,profile,base_fields,viewports=viewports)
    candidate=Snapshot(site,new_revision,profile,cand_fields,complete=complete,viewports=viewports)
    lock=BaselineLock.from_snapshot(baseline)
    intent=IntentScope(lock.digest,new_revision,tuple(AllowedChange(r.key,r.expected_candidate_sha256)
                  for r in rows if r.expected_candidate_sha256!=r.baseline_value_sha256))
    bd=baseline.digest;cd=candidate.digest;ld=lock.digest;it=intent.digest
    reqs=tuple(evidence.Requirement(r.key.viewport_id,r.key.component_id,profile,r.key.field_id,r.rule_id,
                bd,cd,r.baseline_value_sha256,r.expected_candidate_sha256,
                "change" if r.expected_candidate_sha256!=r.baseline_value_sha256 else "preserve") for r in rows)
    spec=evidence.ContractSpec(site,old_revision,new_revision,ld,it,"fixture-intent-only",reqs)
    ledger=evidence.EvidenceLedger(spec,max_age=10)
    targets={}
    for r in rows:targets.setdefault((r.key.viewport_id,r.key.component_id),[]).append(r)
    # All timestamps below are a common virtual fixture timeline, not native
    # clock authentication. Actual independently captured batch is separate.
    refs={}
    candidate_refs={}
    def accepted_receipt(result,expected):
        if (type(result) is not evidence.ReceiptDecision or result.status!="accepted" or
            result.receipt_sha256!=expected.receipt_sha256 or type(result.sequence) is not int or
            result.sequence!=expected.sequence or result.duplicate is not False or result.simulated is not True or
            result.action_authorized is not False or result.owner_authenticated is not False or result.merge_allowed is not False):
            raise ContractError("composed_receipt_identity_mismatch")
    for (v,c),group in sorted(targets.items()):
        bs={r.baseline_capture_sha256 for r in group};cs={r.candidate_capture_sha256 for r in group}
        if len(bs)!=1 or len(cs)!=1:raise ContractError("mixed_target_capture_binding")
        baseline_r=evidence.make_receipt(spec,role="baseline",viewport_id=v,component_id=c,profile_id=profile,
            capture_sha256=next(iter(bs)),sequence=1,captured_at=1,
            observations=tuple(evidence.FieldObservation(r.key.field_id,r.rule_id,r.baseline_value_sha256) for r in group))
        x=ledger.append(baseline_r,now=1)
        accepted_receipt(x,baseline_r)
        refs[(v,c)]=baseline_r.receipt_sha256
    for (v,c),group in sorted(targets.items()):
        if v in missing_viewports or group[0].candidate_capture_sha256 is None:continue
        cand_r=evidence.make_receipt(spec,role="candidate",viewport_id=v,component_id=c,profile_id=profile,
            capture_sha256=group[0].candidate_capture_sha256,sequence=1,captured_at=2,
            observations=tuple(evidence.FieldObservation(r.key.field_id,r.rule_id,r.candidate_value_sha256) for r in group),
            baseline_receipt_sha256=refs[(v,c)])
        x=ledger.append(cand_r,now=2)
        accepted_receipt(x,cand_r)
        candidate_refs[(v,c)]=cand_r.receipt_sha256
    now=20 if stale else 2
    ev=ledger.fixture_results(now=now)
    by_key={r.key:r for r in rows}
    found={}
    if type(ev) is not tuple or len(ev)!=len(rows):raise ContractError("composed_evidence_missing_target")
    for x in ev:
        if type(x) is not evidence.FixtureFieldResult:raise ContractError("composed_evidence_scope_mismatch")
        key=FieldKey(x.viewport_id,x.component_id,x.field_id)
        if (key in found or key not in by_key or x.rule_id!=by_key[key].rule_id or
            (x.contract_sha256,x.site_id,x.baseline_revision,x.candidate_revision,x.baseline_lock_sha256,x.intent_sha256,
            x.owner_intent_id,x.profile_id,x.baseline_snapshot_sha256,x.candidate_snapshot_sha256)!=(
            spec.contract_sha256,site,old_revision,new_revision,ld,it,"fixture-intent-only",profile,bd,cd)
            or x.simulated is not True or x.actual_site_verified is not False or
            x.capture_authenticated is not False or x.owner_authenticated is not False or x.action_authorized is not False or x.merge_allowed is not False
            or type(x.status) is not str or x.status not in ("pass","fail","unknown")):
            raise ContractError("composed_evidence_scope_mismatch")
        target=(key.viewport_id,key.component_id)
        expected_base=refs.get(target);expected_cand=candidate_refs.get(target)
        if (expected_base is None or x.baseline_receipt_sha256!=expected_base or
            x.candidate_receipt_sha256!=expected_cand or
            (x.status in ("pass","fail") and expected_cand is None)):
            raise ContractError("composed_evidence_receipt_identity_mismatch")
        found[key]=x.status
    if set(found)!=set(by_key):raise ContractError("composed_evidence_missing_target")
    findings=[]
    for r in selected:
        e=found[r.key];c=r.comparator_status
        if c not in ("pass","fail","unknown"):raise ContractError("composed_rule_unknown")
        status="fail" if "fail" in (e,c) else "unknown" if "unknown" in (e,c) else "pass"
        findings.append(Finding(r.key,r.rule_id,status,"composed_fixture_result",bd,cd,ld,it))
    return public_report(lock,baseline,candidate,intent,tuple(findings),alias_key=alias_key)


def synthetic_demo(scenario="pass",*,alias_key=None):
    """Real code composition over invented RGB/normalized observations."""
    if type(scenario) is not str or scenario not in ("pass","fail","stale","missing_viewport"):
        raise ContractError("invalid_composed_scenario")
    site,br,cr="fixture-site","fixture-baseline","fixture-candidate"
    viewports=(ViewportSpec("fixture-wide",12,8),ViewportSpec("fixture-narrow",8,12))
    rows=[];metrics=[]
    for v in viewports:
        old={"token.spacing":"16px","token.color":"#344054","semantic.role":"navigation","semantic.focus_visible":True}
        new=dict(old);expected={}
        if v.viewport_id=="fixture-narrow":
            new["token.spacing"]="20px"
            expected["token.spacing"]=rules.normalize_observation({"token.spacing":"20px"})["token.spacing"].value
        elif scenario=="fail":new["semantic.focus_visible"]=False
        bc=_sha([site,br,v.viewport_id,old]);cc=_sha([site,cr,v.viewport_id,new])
        context=rules.Context(site,br,cr,v.viewport_id,"fixture-navigation")
        rows.extend(_policy_fields(context,old,new,expected,bc,cc))
        w,h=v.width_px,v.height_px
        a=bytes([24,48,72])*(w*h);b=bytearray(a)
        roi=visual.Rect(1,1,2,2) if v.viewport_id=="fixture-narrow" else None
        if roi:b[(w+1)*3]=25
        if scenario=="fail" and roi is None:b[0]=25
        b=bytes(b)
        profile=visual.CaptureProfile(v.viewport_id,w,h,"fixture-rgb8")
        context=rules.Context(site,br,cr,v.viewport_id,"fixture-visual")
        r,m=_visual_field(context,profile,a,b,roi,sha256(a).hexdigest(),sha256(b).hexdigest(),require_change=roi is not None)
        rows.append(r);metrics.append(m)
    report=_gate(site,br,cr,"fixture-composed-profile",viewports,tuple(rows),
                 missing_viewports=("fixture-narrow",) if scenario=="missing_viewport" else (),
                 stale=scenario=="stale",alias_key=alias_key)
    return report,{"mode":"offline_fixture","actual_browser_capture":False,"authorized":False,"promoted":False,"visual":metrics}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scenario",choices=("pass","fail","stale","missing_viewport"),default="pass")
    p.add_argument("--metrics",action="store_true",help="aggregate visual counts, not private report inputs")
    args=p.parse_args(argv)
    report,metrics=synthetic_demo(args.scenario)
    print(json.dumps(metrics if args.metrics else report,sort_keys=True,indent=2))

if __name__=="__main__":main()
