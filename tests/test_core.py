"""Independent typed core regression fixtures, no website/browser or auth."""
import json
import subprocess
import sys
import unittest
from dataclasses import replace
from unittest.mock import patch
from hashlib import sha256
from design_contract import (AllowedChange,BaselineLock,ContractError,FieldKey,FieldValue,
    Finding,IntentScope,Snapshot,ViewportSpec,bind_fixture_finding,evaluate,public_report,value_digest)
from design_contract.fixtures import observations,demo

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.k1=FieldKey("mobile","nav","token.spacing")
        self.k2=FieldKey("desktop","content","semantic.focus_visible")
        self.k3=FieldKey("mobile","nav","semantic.role")
        self.a=FieldValue(self.k1,"rule.spacing",value_digest(16))
        self.b=FieldValue(self.k2,"rule.focus",value_digest(True))
        self.c=FieldValue(self.k3,"rule.role",value_digest("navigation"))
        self.baseline=Snapshot("secret-site","rev-a","fixture-profile",(self.a,self.b,self.c),
            viewports=(ViewportSpec("desktop",1440,900),ViewportSpec("mobile",390,844)))
        self.lock=BaselineLock.from_snapshot(self.baseline,version=3)
        self.intent=IntentScope(self.lock.digest,"rev-b",(AllowedChange(self.k1,value_digest(20)),))
        self.candidate=replace(self.baseline,revision="rev-b",
            fields=(replace(self.a,value_sha256=value_digest(20)),self.b,self.c))

    def findings(self,candidate=None,intent=None,overrides=None):
        if candidate is None:candidate=self.candidate
        if intent is None:intent=self.intent
        vals={a.key:a for a in candidate.fields}
        overrides=overrides or {}
        return tuple(bind_fixture_finding(self.lock,self.baseline,candidate,intent,a.key,a.rule_id,
            overrides.get(a.key,"pass"),"fixture_rule") for a in self.baseline.fields if a.key in vals)

    def report(self,candidate=None,intent=None,findings=None):
        if candidate is None:candidate=self.candidate
        if intent is None:intent=self.intent
        if findings is None:findings=self.findings(candidate,intent)
        return evaluate(self.lock,self.baseline,candidate,intent,findings)
    def field(self,r,k):
        return next(f for t in r["targets"] if (t["viewport_id"],t["component_id"])==(k.viewport_id,k.component_id)
                    for f in t["fields"] if f["field_id"]==k.field_id)

    def test_exact_intent_pass_and_current_flags_never_authorize(self):
        r=self.report()
        self.assertEqual(r["outcome"],"pass")
        self.assertFalse(r["authorized"] or r["promoted"])
        self.assertEqual(self.field(r,self.k1)["change"],"intended")
        self.assertEqual(self.field(r,self.k2)["reason"],"preserved")
        self.assertEqual(r["violations"],[])
        self.assertEqual({(t["viewport_width_px"],t["viewport_height_px"]) for t in r["targets"]},{(390,844),(1440,900)})

    def test_protected_change_and_cross_viewport_scope(self):
        bad=replace(self.candidate,fields=(self.candidate.fields[0],replace(self.b,value_sha256=value_digest(False)),self.c))
        r=self.report(bad)
        self.assertEqual((r["outcome"],self.field(r,self.k2)["reason"]),("fail","protected_changed"))
        same_name_other=FieldValue(FieldKey("desktop","nav","token.spacing"),"rule.spacing",value_digest(20))
        bad=replace(self.candidate,fields=(*self.candidate.fields,same_name_other))
        r=self.report(bad)
        self.assertEqual(self.field(r,same_name_other.key)["reason"],"unplanned_candidate_field")

    def test_exact_candidate_value_not_blanket_waiver(self):
        for size in (16,18,32):
            with self.subTest(size=size):
                bad=replace(self.candidate,fields=(replace(self.a,value_sha256=value_digest(size)),self.b,self.c))
                r=self.report(bad)
                self.assertEqual((r["outcome"],self.field(r,self.k1)["reason"]),("fail","intent_value_mismatch"))

    def test_intended_change_cannot_waive_rule_failure_or_unknown(self):
        for status in ("fail","unknown"):
            r=self.report(findings=self.findings(overrides={self.k1:status}))
            self.assertEqual((r["outcome"],self.field(r,self.k1)["status"]),(status,status))
            self.assertEqual(self.field(r,self.k1)["change"],"intended")

    def test_missing_finding_is_unknown_not_pass(self):
        r=self.report(findings=())
        self.assertEqual(r["outcome"],"unknown")
        self.assertEqual({x["reason"] for x in r["violations"]},{"missing_rule_evidence"})

    def test_known_failure_dominates_unknown(self):
        fs=self.findings(overrides={self.k1:"fail"})
        r=self.report(findings=fs[:1])
        self.assertEqual(r["outcome"],"fail")
        self.assertEqual({x["status"] for x in r["violations"]},{"fail","unknown"})

    def test_removal_and_field_vs_target(self):
        bad=replace(self.candidate,fields=(self.candidate.fields[0],self.b))
        r=self.report(bad)
        self.assertEqual(self.field(r,self.k3)["reason"],"missing_candidate_field")
        bad=replace(self.candidate,fields=(self.candidate.fields[0],self.c))
        self.assertEqual(self.field(self.report(bad),self.k2)["reason"],"missing_candidate_target")

    def test_incomplete_candidate_never_passes_and_does_not_invent_removal(self):
        partial=replace(self.candidate,fields=(self.candidate.fields[0],self.c),complete=False)
        r=self.report(partial)
        self.assertEqual(r["outcome"],"unknown")
        self.assertEqual({x["reason"] for x in r["violations"]},{"candidate_incomplete","missing_target_evidence"})
        empty=replace(self.candidate,fields=(),complete=False)
        self.assertEqual(self.report(empty)["outcome"],"unknown")

    def test_rule_id_cannot_be_replaced_to_pass(self):
        other=replace(self.candidate,fields=(replace(self.candidate.fields[0],rule_id="rule.altered"),self.b,self.c))
        self.assertEqual(self.field(self.report(other),self.k1)["reason"],"rule_identity_changed")

    def test_baseline_lock_hash_version_and_intent_binding(self):
        fake=replace(self.baseline,fields=(replace(self.a,value_sha256=value_digest(999)),self.b,self.c))
        with self.assertRaisesRegex(ContractError,"baseline_lock_mismatch"):
            evaluate(self.lock,fake,self.candidate,self.intent,self.findings())
        with self.assertRaisesRegex(ContractError,"intent_binding_mismatch"):
            evaluate(replace(self.lock,version=4),self.baseline,self.candidate,self.intent,self.findings())
        wrong=replace(self.intent,baseline_lock_sha256="0"*64)
        with self.assertRaisesRegex(ContractError,"intent_binding_mismatch"):
            self.report(intent=wrong,findings=())
        for rev in ("rev-a","rev-c"):
            with self.assertRaisesRegex(ContractError,"intent_binding_mismatch"):self.report(replace(self.candidate,revision=rev),findings=())

    def test_complete_baseline_cannot_omit_declared_viewport(self):
        # Original false-green repro: desktop declared, both reports mobile only.
        bad=replace(self.baseline,fields=(self.a,self.c))
        with self.assertRaisesRegex(ContractError,"incomplete_baseline_viewport_coverage"):
            BaselineLock.from_snapshot(bad)
        forged=BaselineLock(bad.site_id,bad.revision,bad.profile_id,1,bad.digest)
        candidate=replace(bad,revision="rev-b")
        intent=IntentScope(forged.digest,candidate.revision,())
        fs=tuple(Finding(f.key,f.rule_id,"pass","fixture",bad.digest,candidate.digest,forged.digest,intent.digest) for f in bad.fields)
        with self.assertRaisesRegex(ContractError,"incomplete_baseline_viewport_coverage"):
            evaluate(forged,bad,candidate,intent,fs)
        # No explicit viewport claim is still a narrower selected scope, not
        # inferred whole-site coverage, with missing dimensions as None.
        narrow=replace(bad,viewports=())
        lock=BaselineLock.from_snapshot(narrow);cand=replace(narrow,revision="rev-narrow")
        intent=IntentScope(lock.digest,cand.revision,())
        fs=tuple(bind_fixture_finding(lock,narrow,cand,intent,f.key,f.rule_id,"pass","fixture") for f in cand.fields)
        r=evaluate(lock,narrow,cand,intent,fs)
        self.assertEqual(r["outcome"],"pass")
        self.assertTrue(all(t["viewport_width_px"] is None and t["viewport_height_px"] is None for t in r["targets"]))

    def test_intent_cannot_add_field_or_allow_noop(self):
        for change in (AllowedChange(FieldKey("mobile","new","token.color"),value_digest("red")),
                       AllowedChange(self.k1,value_digest(16))):
            with self.assertRaisesRegex(ContractError,"invalid_intended_change"):
                self.report(intent=replace(self.intent,changes=(change,)),findings=())

    def test_exact_site_profile_and_viewport_dimensions(self):
        for new in (replace(self.candidate,site_id="different"),replace(self.candidate,profile_id="different"),
                    replace(self.candidate,viewports=(ViewportSpec("desktop",1440,900),ViewportSpec("mobile",400,844)))):
            with self.assertRaisesRegex(ContractError,"candidate_scope_mismatch"):self.report(new,findings=())

    def test_evidence_binding_replay_and_duplicates(self):
        fs=self.findings()
        for name in ("baseline_snapshot_sha256","candidate_snapshot_sha256","baseline_lock_sha256","intent_sha256"):
            with self.subTest(name=name),self.assertRaisesRegex(ContractError,"finding_binding_mismatch"):
                self.report(findings=(replace(fs[0],**{name:"0"*64}),*fs[1:]))
        with self.assertRaisesRegex(ContractError,"duplicate_finding"):self.report(findings=(*fs,fs[0]))
        with self.assertRaisesRegex(ContractError,"finding_binding_mismatch"):
            self.report(findings=(replace(fs[0],rule_id="foreign"),*fs[1:]))
        with self.assertRaisesRegex(ContractError,"finding_binding_mismatch"):
            self.report(replace(self.candidate,fields=(replace(self.a,value_sha256=value_digest(19)),self.b,self.c)),findings=fs)

    def test_order_canonical_and_no_mutation(self):
        old=replace(self.baseline,fields=tuple(reversed(self.baseline.fields)),viewports=tuple(reversed(self.baseline.viewports)))
        new=replace(self.candidate,fields=tuple(reversed(self.candidate.fields)))
        self.assertEqual(old.digest,self.baseline.digest)
        self.assertEqual(new.digest,self.candidate.digest)
        r=evaluate(self.lock,old,new,self.intent,tuple(reversed(self.findings())))
        self.assertEqual(r,self.report())
        self.assertEqual(self.baseline.fields,(self.a,self.b,self.c))

    def test_strict_types_and_bounded_inventory(self):
        for make in (lambda:FieldKey("bad/path","c","f"),lambda:FieldValue(self.k1,"r","a"*63),
                lambda:ViewportSpec("v",True,900),lambda:Snapshot("s","r","p",list(self.baseline.fields)),
                lambda:replace(self.baseline,fields=(self.a,self.a)),lambda:replace(self.baseline,viewports=(self.baseline.viewports[0],)*2),
                lambda:replace(self.lock,version=True),lambda:replace(self.intent,changes=(self.intent.changes[0],)*2),
                lambda:replace(self.baseline,fields=(self.a,)*2049),lambda:replace(self.findings()[0],status=True)):
            with self.assertRaises(ContractError):make()
        with self.assertRaisesRegex(ContractError,"incomplete_baseline"):
            BaselineLock.from_snapshot(replace(self.baseline,complete=False))

    def test_value_digest_types_and_budget(self):
        self.assertEqual(value_digest("rgba:255,0,0,1/1"),sha256(b'"rgba:255,0,0,1/1"').hexdigest())
        self.assertNotEqual(value_digest(1),value_digest(True))
        self.assertEqual(value_digest({"b":2,"a":1}),value_digest({"a":1,"b":2}))
        cyclic=[];cyclic.append(cyclic)
        class Probe:
            def __repr__(self):raise AssertionError("foreign repr called")
        for v in (Probe(),1.0,b"bytes",2**54,{"bad/key":1},"x"*4097,cyclic,["a"]*1025,["x"*4096]*5):
            with self.assertRaises(ContractError):value_digest(v)

    def test_public_report_aliases_and_closed_vocabulary(self):
        arbitrary=FieldValue(FieldKey("desktop","content","SECRET_FIELD_MARKER"),"SECRET_RULE_MARKER",value_digest("private-value"))
        base=replace(self.baseline,fields=(*self.baseline.fields,arbitrary))
        lock=BaselineLock.from_snapshot(base,version=3)
        intent=replace(self.intent,baseline_lock_sha256=lock.digest)
        cand=replace(self.candidate,fields=(*self.candidate.fields,arbitrary))
        fs=tuple(bind_fixture_finding(lock,base,cand,intent,f.key,f.rule_id,"unknown" if f==arbitrary else "pass","fixture_result") for f in cand.fields)
        args=(lock,base,cand,intent,fs)
        p=public_report(*args,alias_key=b"K"*32)
        serialized=json.dumps(p)
        for hidden in ("SECRET_FIELD_MARKER","SECRET_RULE_MARKER","secret-site","rev-a","rev-b","fixture-profile",lock.digest,intent.digest,arbitrary.value_sha256):
            self.assertNotIn(hidden,serialized)
        self.assertEqual(public_report(*args,alias_key=b"K"*32),p)
        self.assertNotEqual(public_report(*args,alias_key=b"Z"*32),p)
        self.assertNotEqual(public_report(*args),public_report(*args))
        v=p["violations"][0];target=next(t for t in p["targets"] if t["component_id"]==v["component_id"])
        self.assertTrue(any(f["field_id"]==v["field_id"] and f["status"]=="unknown" for f in target["fields"]))

    def test_public_alias_context_binds_candidate(self):
        p=public_report(self.lock,self.baseline,self.candidate,self.intent,self.findings(),alias_key=b"K"*32)
        cand=replace(self.candidate,fields=(self.candidate.fields[0],replace(self.b,value_sha256=value_digest(False)),self.c))
        q=public_report(self.lock,self.baseline,cand,self.intent,self.findings(cand),alias_key=b"K"*32)
        self.assertNotEqual(p["site_id"],q["site_id"])

    def test_cli_missing_viewport_is_unknown_not_invented_removal(self):
        r=json.loads(subprocess.run([sys.executable,"-m","design_contract","demo","--scenario","unknown_missing_viewport"],capture_output=True,check=True,text=True).stdout)
        self.assertEqual(r["outcome"],"unknown")
        missing=[t for t in r["targets"] if t["viewport_width_px"]==390]
        self.assertEqual(len(missing),2)
        for t in missing:self.assertEqual({f["reason"] for f in t["fields"]},{"missing_target_evidence"})
        self.assertFalse(r["authorized"] or r["promoted"])

    def test_cli_scenarios_exact_counts_and_flags(self):
        for status in ("pass","fail","unknown"):
            r=json.loads(subprocess.run([sys.executable,"-m","design_contract","demo","--scenario",status],capture_output=True,check=True,text=True).stdout)
            self.assertEqual(r["outcome"],status)
            self.assertEqual(len(r["targets"]),4)
            self.assertEqual(sum(len(t["fields"]) for t in r["targets"]),20)
            self.assertEqual(len(r["violations"]),0 if status=="pass" else 1)
            self.assertFalse(r["authorized"] or r["promoted"])
            self.assertNotIn("fixture-revision-a",json.dumps(r))

if __name__=="__main__":unittest.main()
