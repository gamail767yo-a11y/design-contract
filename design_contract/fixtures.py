"""Invented normalized data for a small existing application sidebar."""
from dataclasses import replace
from .core import (AllowedChange,BaselineLock,FieldKey,FieldValue,IntentScope,
                   Snapshot,ViewportSpec,bind_fixture_finding,public_report,value_digest)

def observations(scenario):
    fields=[]
    for viewport in ("fixture-desktop-1440","fixture-mobile-390"):
        for component in ("fixture-navigation","fixture-content"):
            rules={"token.spacing":("rule.spacing",16),"semantic.role":("rule.role","navigation" if component=="fixture-navigation" else "main"),
                   "semantic.focus_visible":("rule.focus",True),"token.color":("rule.color","#344054"),
                   "screenshot.region":("rule.pixel",{"changed":0,"region":"fixture-selected"})}
            for field,(rule,val) in rules.items():
                fields.append(FieldValue(FieldKey(viewport,component,field),rule,value_digest(val)))
    viewports=(ViewportSpec("fixture-desktop-1440",1440,900),ViewportSpec("fixture-mobile-390",390,844))
    baseline=Snapshot("fixture-project","fixture-revision-a","fixture-profile-v1",tuple(fields),viewports=viewports)
    lock=BaselineLock.from_snapshot(baseline,version=1)
    # A precise approved-looking intent fixture: navigation spacing only on mobile.
    key=FieldKey("fixture-mobile-390","fixture-navigation","token.spacing")
    intent=IntentScope(lock.digest,"fixture-revision-b",(AllowedChange(key,value_digest(20)),))
    fields=[replace(f,value_sha256=value_digest(20)) if f.key==key else f for f in fields]
    protected=FieldKey("fixture-desktop-1440","fixture-content","semantic.focus_visible")
    if scenario=="fail":
        fields=[replace(f,value_sha256=value_digest(False)) if f.key==protected else f for f in fields]
    if scenario=="unknown_missing_viewport": fields=[f for f in fields if f.key.viewport_id!="fixture-mobile-390"]
    candidate=Snapshot(baseline.site_id,intent.candidate_revision,baseline.profile_id,tuple(fields),complete=scenario!="unknown_missing_viewport",viewports=viewports)
    # Simulate comparator status from known selected inputs, not browser evidence.
    # The actual browser capture and reviewed rules are distinct candidates.
    findings=[]
    for f in fields:
        if scenario=="unknown" and f.key==protected:continue
        status="fail" if scenario=="fail" and f.key==protected else "pass"
        findings.append(bind_fixture_finding(lock,baseline,candidate,intent,f.key,f.rule_id,status,"fixture_comparator"))
    return lock,baseline,candidate,intent,tuple(findings)

def demo(scenario="fail",*,alias_key=None):
    if type(scenario) is not str or scenario not in ("pass","fail","unknown","unknown_missing_viewport"):
        from .core import ContractError
        raise ContractError("invalid_fixture_scenario")
    return public_report(*observations(scenario),alias_key=alias_key)
