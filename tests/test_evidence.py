"""Invented fixture digest metadata only. No page, screenshot or provider."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace, FrozenInstanceError
from hashlib import sha256
from unittest.mock import patch
import json
import unittest

from design_contract.evidence import (ContractSpec, Requirement, FieldObservation, CaptureReceipt,
    EvidenceError, EvidenceLedger, make_receipt, _hash, _receipt_payload)


def h(label):
    return sha256(label.encode("ascii")).hexdigest()


def requirement(viewport="viewport-desktop",component="component-card",profile="profile-desktop",
                field="spacing",rule="keep-spacing",kind="preserve"):
    base=h("base-"+viewport+"-"+component+"-"+field)
    expected=base if kind=="preserve" else h("candidate-"+viewport+"-"+component+"-"+field)
    return Requirement(viewport,component,profile,field,rule,h("baseline-snapshot-"+profile),
                       h("candidate-snapshot-"+profile),base,expected,kind)


def spec(requirements=None):
    if requirements is None:
        requirements=(requirement(),requirement(viewport="viewport-mobile",profile="profile-mobile",
                                                field="type-scale",rule="change-scale",kind="change"))
    return ContractSpec("site-fixture","revision-baseline","revision-candidate",h("baseline-lock"),
                        h("scoped-intent"),"owner-intent-fixture",tuple(requirements))


def target_observations(contract,target,role):
    return tuple(FieldObservation(r.field_id,r.rule_id,
                r.baseline_value_sha256 if role=="baseline" else r.expected_candidate_sha256)
                for r in contract.requirements if r.target==target)


def capture(contract,target,role,seq,time,*,observations=None,baseline=None,label="capture"):
    if observations is None: observations=target_observations(contract,target,role)
    return make_receipt(contract,role=role,viewport_id=target[0],component_id=target[1],
        profile_id=target[2],capture_sha256=h(label+"-"+role+"-"+str(seq)+"-"+str(time)),
        sequence=seq,captured_at=time,observations=observations,
        baseline_receipt_sha256=None if baseline is None else baseline.receipt_sha256)


def reseal(receipt,**changes):
    row=replace(receipt,**changes,receipt_sha256="0"*64)
    return replace(row,receipt_sha256=_hash(_receipt_payload(row)))


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.s=spec()
        self.l=EvidenceLedger(self.s,max_age=100)
        self.desktop=self.s.requirements[0].target
        self.mobile=self.s.requirements[1].target

    def code(self,code,call):
        with self.assertRaises(EvidenceError) as e:call()
        self.assertEqual(str(e.exception),code)
        self.assertEqual(e.exception.code,code)

    def pair(self,target,*,bseq=1,cseq=1,t=10,baseline_obs=None,candidate_obs=None):
        b=capture(self.s,target,"baseline",bseq,t,observations=baseline_obs)
        c=capture(self.s,target,"candidate",cseq,t+1,baseline=b,observations=candidate_obs)
        self.assertEqual(self.l.append(b,now=t).status,"accepted")
        self.assertEqual(self.l.append(c,now=t+1).status,"accepted")
        return b,c

    def test_all_exact_required_desktop_and_mobile_values_pass_fixture_only(self):
        self.pair(self.desktop,t=10)
        self.pair(self.mobile,t=12)
        view=self.l.public_report(now=13)
        self.assertEqual(view["status"],"pass_fixture")
        self.assertEqual(view["counts"],{"pass":2,"fail":0,"unknown":0})
        self.assertTrue(view["coverage_complete"])
        self.assertTrue(view["fixture_requirements_passed"])
        for field in ("actual_site_verified","capture_authenticated","owner_authenticated",
                      "action_authorized","merge_allowed","executed"):
            self.assertFalse(view[field])

    def test_missing_mobile_never_green(self):
        self.pair(self.desktop,t=10)
        view=self.l.public_report(now=11)
        self.assertEqual(view["status"],"unknown")
        self.assertEqual(view["counts"],{"pass":1,"fail":0,"unknown":1})
        self.assertFalse(view["coverage_complete"])
        self.assertTrue(any(f["reason"]=="missing_baseline_receipt"
                            for row in view["targets"] for f in row["fields"]))

    def test_fresh_mobile_stale_desktop_unknown_and_clock_rollback(self):
        self.l=EvidenceLedger(self.s,max_age=10)
        self.pair(self.desktop,t=1)
        self.pair(self.mobile,t=12)
        view=self.l.public_report(now=13)
        self.assertEqual(view["status"],"unknown")
        self.assertEqual(view["counts"],{"pass":1,"fail":0,"unknown":1})
        self.assertEqual(view["targets"][0]["fields"][0]["reason"],"stale_baseline_receipt")
        self.code("fixture_clock_rollback",lambda:self.l.public_report(now=2))

    def test_role_revision_source_owner_intent_snapshot_forgery_rejected(self):
        b=capture(self.s,self.desktop,"baseline",1,10)
        self.code("role_revision_mismatch",lambda:self.l.append(reseal(b,revision=self.s.candidate_revision),now=10))
        self.code("invalid_fixture_receipt",lambda:self.l.append(reseal(b,source_type="candidate_fixture_comparison"),now=10))
        for change in ({"owner_intent_id":"foreign-fixture"},{"intent_sha256":h("other")},
                       {"baseline_lock_sha256":h("other-lock")},{"candidate_revision":"other-revision"},
                       {"site_id":"other-site"}):
            with self.subTest(change=change):
                self.assertEqual(self.l.append(reseal(b,**change),now=10).reason,"contract_scope_mismatch")
        self.assertEqual(self.l.append(reseal(b,snapshot_sha256=h("wrong-snapshot")),now=10).reason,
                         "snapshot_digest_mismatch")
        self.assertEqual(self.l.append(reseal(b,profile_id="other-profile"),now=10).reason,"unknown_capture_target")
        self.assertEqual(self.l.public_report(now=10)["recorded_receipts"],0)

    def test_wrong_candidate_reference_and_future_capture_do_not_advance(self):
        b=capture(self.s,self.desktop,"baseline",1,10)
        c=capture(self.s,self.desktop,"candidate",1,11,baseline=b)
        self.assertEqual(self.l.append(c,now=11).reason,"missing_or_mismatched_baseline_receipt")
        self.assertEqual(self.l.append(b,now=11).status,"accepted")
        self.assertEqual(self.l.append(reseal(c,baseline_receipt_sha256=h("wrong")),now=11).reason,
                         "missing_or_mismatched_baseline_receipt")
        self.assertEqual(self.l.append(reseal(c,captured_at=12),now=11).reason,"future_capture")
        self.assertEqual(self.l.append(c,now=11).status,"accepted")

    def test_new_partial_capture_supersedes_previous_full_no_cherry_pick(self):
        reqs=(requirement(),requirement(field="typography",rule="keep-type"))
        self.s=spec(reqs);self.l=EvidenceLedger(self.s)
        b,c=self.pair(self.desktop,t=10)
        self.assertEqual(self.l.public_report(now=11)["status"],"pass_fixture")
        partial=capture(self.s,self.desktop,"candidate",2,12,baseline=b,
                        observations=(target_observations(self.s,self.desktop,"candidate")[0],))
        self.l.append(partial,now=12)
        view=self.l.public_report(now=12)
        self.assertEqual(view["counts"],{"pass":1,"fail":0,"unknown":1})
        self.assertFalse(view["fixture_requirements_passed"])
        self.assertEqual(view["targets"][0]["fields"][1]["reason"],"missing_candidate_field_value")
        complete=capture(self.s,self.desktop,"candidate",3,13,baseline=b)
        self.l.append(complete,now=13)
        self.assertEqual(self.l.public_report(now=13)["status"],"pass_fixture")

    def test_observed_candidate_wrong_digest_holds_despite_missing_other_target(self):
        wrong=(FieldObservation("spacing","keep-spacing",h("changed-unapproved")),)
        self.pair(self.desktop,t=10,candidate_obs=wrong)
        view=self.l.public_report(now=11)
        self.assertEqual(view["status"],"hold")
        self.assertEqual(view["counts"],{"pass":0,"fail":1,"unknown":1})
        self.assertFalse(view["coverage_complete"])
        self.assertEqual(view["targets"][0]["fields"][0]["reason"],"candidate_value_mismatch")

    def test_baseline_locked_value_mismatch_unknown_not_fake_pass(self):
        wrong=(FieldObservation("spacing","keep-spacing",h("wrong-baseline-value")),)
        self.pair(self.desktop,t=10,baseline_obs=wrong)
        view=self.l.public_report(now=11)
        self.assertEqual(view["status"],"unknown")
        self.assertEqual(view["targets"][0]["fields"][0]["reason"],"baseline_lock_field_mismatch")

    def test_baseline_new_receipt_requires_new_candidate_bound_receipt(self):
        b,c=self.pair(self.desktop,t=10)
        self.pair(self.mobile,t=12)
        self.assertEqual(self.l.public_report(now=13)["status"],"pass_fixture")
        b2=capture(self.s,self.desktop,"baseline",2,14)
        self.assertEqual(self.l.append(b2,now=14).status,"accepted")
        view=self.l.public_report(now=14)
        self.assertEqual(view["status"],"unknown")
        self.assertEqual(view["targets"][0]["fields"][0]["reason"],"candidate_baseline_reference_changed")
        self.assertEqual(self.l.append(c,now=14).status,"duplicate")
        self.assertEqual(self.l.public_report(now=14)["status"],"unknown")
        stale_new=capture(self.s,self.desktop,"candidate",2,15,baseline=b)
        self.assertEqual(self.l.append(stale_new,now=15).reason,"missing_or_mismatched_baseline_receipt")
        fresh=capture(self.s,self.desktop,"candidate",2,15,baseline=b2)
        self.assertEqual(self.l.append(fresh,now=15).status,"accepted")
        self.assertEqual(self.l.public_report(now=15)["status"],"pass_fixture")

    def test_conflicting_seq_replay_locks_and_exact_replay_no_mutation(self):
        b,c=self.pair(self.desktop,t=10)
        self.pair(self.mobile,t=12)
        self.assertEqual(self.l.append(b,now=13).status,"duplicate")
        self.assertEqual(self.l.public_report(now=13)["recorded_receipts"],4)
        forged=reseal(c,capture_sha256=h("conflicting-same-seq"))
        self.assertEqual(self.l.append(forged,now=13).reason,"conflicting_receipt_replay")
        self.assertEqual(self.l.public_report(now=13)["status"],"unknown")
        self.assertEqual(self.l.append(c,now=13).status,"duplicate")
        new=capture(self.s,self.desktop,"candidate",2,14,baseline=b)
        self.assertEqual(self.l.append(new,now=14).reason,"receipt_stream_conflict")
        self.assertEqual(self.l.public_report(now=14)["status"],"unknown")

    def test_tampered_receipt_hash_rejects_without_poisoning_prior_proof(self):
        b,c=self.pair(self.desktop,t=10)
        self.pair(self.mobile,t=12)
        self.code("corrupt_receipt",lambda:self.l.append(replace(c,capture_sha256=h("tamper")),now=13))
        self.assertEqual(self.l.public_report(now=13)["status"],"pass_fixture")

    def test_gap_blocks_older_green_until_exact_pending_receipt_arrives(self):
        b,c=self.pair(self.desktop,t=10)
        self.pair(self.mobile,t=12)
        later=capture(self.s,self.desktop,"candidate",3,16,baseline=b)
        self.assertEqual(self.l.append(later,now=16).reason,"receipt_sequence_gap")
        self.assertEqual(self.l.public_report(now=16)["status"],"unknown")
        earlier=capture(self.s,self.desktop,"candidate",2,15,baseline=b)
        self.assertEqual(self.l.append(earlier,now=16).status,"accepted")
        self.assertEqual(self.l.public_report(now=16)["status"],"unknown")
        self.assertEqual(self.l.append(later,now=16).status,"accepted")
        self.assertEqual(self.l.public_report(now=16)["status"],"pass_fixture")

    def test_conflicting_pending_and_time_rollback_each_fail_closed(self):
        b,c=self.pair(self.desktop,t=10)
        later=capture(self.s,self.desktop,"candidate",3,13,baseline=b)
        self.assertEqual(self.l.append(later,now=13).reason,"receipt_sequence_gap")
        self.assertEqual(self.l.append(reseal(later,capture_sha256=h("different-pending")),now=13).reason,
                         "conflicting_pending_receipt")
        self.assertEqual(self.l.public_report(now=13)["targets"][0]["fields"][0]["reason"],
                         "candidate_receipt_conflict")
        l=EvidenceLedger(self.s);l.append(b,now=10);l.append(c,now=11)
        rollback=capture(self.s,self.desktop,"candidate",2,11,baseline=b)
        self.assertEqual(l.append(rollback,now=12).reason,"capture_time_conflict")
        self.assertEqual(l.public_report(now=12)["targets"][0]["fields"][0]["reason"],
                         "candidate_receipt_conflict")

    def test_unexpected_field_duplicate_field_and_spec_inconsistent_reject(self):
        extra=(FieldObservation("unknown-field","rule-other",h("secret-value")),)
        b=capture(self.s,self.desktop,"baseline",1,10,observations=extra)
        self.assertEqual(self.l.append(b,now=10).reason,"unexpected_capture_field")
        repeated=target_observations(self.s,self.desktop,"baseline")
        self.code("duplicate_field_observation",lambda:capture(self.s,self.desktop,"baseline",1,10,
                    observations=repeated+repeated))
        r=requirement()
        self.code("duplicate_required_field",lambda:spec((r,replace(r,rule_id="another-rule"))))
        self.code("inconsistent_capture_snapshot",lambda:spec((r,replace(requirement(field="other"),
                        baseline_snapshot_sha256=h("wrong")))))
        self.code("inconsistent_fixture_intent",lambda:replace(r,expected_candidate_sha256=h("new")))

    def test_same_profile_cannot_mix_incompatible_snapshots_across_targets(self):
        a=requirement()
        b=requirement(component="component-other")
        self.assertEqual(a.profile_id,b.profile_id)
        self.code("inconsistent_profile_snapshot",lambda:spec((a,replace(b,candidate_snapshot_sha256=h("other")))))
        valid=spec((a,b))
        self.assertEqual(len(valid.requirements),2)

    def test_expired_selected_capture_record_is_not_fresh_or_pass(self):
        self.l=EvidenceLedger(self.s,max_age=5)
        b=capture(self.s,self.desktop,"baseline",1,1)
        c=capture(self.s,self.desktop,"candidate",1,2,baseline=b)
        self.assertEqual(self.l.append(b,now=20).status,"accepted")
        self.assertEqual(self.l.append(c,now=20).status,"accepted")
        report=self.l.public_report(now=20)
        self.assertEqual(report["status"],"unknown")
        self.assertEqual(report["targets"][0]["fields"][0]["reason"],"stale_baseline_receipt")
        self.assertFalse(report["fixture_requirements_passed"])

    def test_capacity_gap_and_receipt_limits_do_not_evict_or_resume_green(self):
        l=EvidenceLedger(self.s,max_receipts=2,max_pending=1)
        b=capture(self.s,self.desktop,"baseline",1,1)
        c=capture(self.s,self.desktop,"candidate",1,2,baseline=b)
        l.append(b,now=1);l.append(c,now=2)
        gap=capture(self.s,self.desktop,"candidate",3,4,baseline=b)
        self.assertEqual(l.append(gap,now=4).reason,"receipt_sequence_gap")
        greater=capture(self.s,self.desktop,"candidate",4,5,baseline=b)
        self.assertEqual(l.append(greater,now=5).reason,"receipt_pending_capacity")
        self.assertEqual(l.public_report(now=5)["status"],"unknown")
        m=capture(self.s,self.mobile,"baseline",1,6)
        self.assertEqual(l.append(m,now=6).reason,"receipt_capacity")
        self.assertEqual(l.public_report(now=6)["recorded_receipts"],2)
        self.assertEqual(l.append(b,now=6).status,"duplicate")

    def test_concurrent_exact_replay_one_record(self):
        b=capture(self.s,self.desktop,"baseline",1,10)
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows=list(pool.map(lambda _:self.l.append(b,now=10),range(24)))
        self.assertEqual(sum(r.status=="accepted" for r in rows),1)
        self.assertEqual(sum(r.duplicate for r in rows),23)
        self.assertEqual(self.l.public_report(now=10)["recorded_receipts"],1)

    def test_exact_private_fixture_results_core_mapping_freshness_and_immutable(self):
        b,c=self.pair(self.desktop,t=10)
        rows=self.l.fixture_results(now=11)
        self.assertIsInstance(rows,tuple)
        desktop,mobile=rows
        req=self.s.requirements[0]
        self.assertEqual((desktop.viewport_id,desktop.component_id,desktop.profile_id),req.target)
        self.assertEqual((desktop.field_id,desktop.rule_id),req.field)
        self.assertEqual(desktop.contract_sha256,self.s.contract_sha256)
        self.assertEqual(desktop.baseline_snapshot_sha256,req.baseline_snapshot_sha256)
        self.assertEqual(desktop.candidate_snapshot_sha256,req.candidate_snapshot_sha256)
        self.assertEqual(desktop.baseline_receipt_sha256,b.receipt_sha256)
        self.assertEqual(desktop.candidate_receipt_sha256,c.receipt_sha256)
        self.assertEqual(desktop.status,"pass");self.assertEqual(mobile.status,"unknown")
        for row in rows:
            self.assertFalse(row.capture_authenticated);self.assertFalse(row.owner_authenticated)
            self.assertFalse(row.action_authorized);self.assertFalse(row.merge_allowed)
        with self.assertRaises(FrozenInstanceError):desktop.status="pass"
        self.assertEqual(self.l.fixture_results(now=112)[0].status,"unknown")
        self.code("fixture_clock_rollback",lambda:self.l.fixture_results(now=11))

    def test_opaque_public_scope_never_raw_field_path_digest_or_authority(self):
        raw="123456:fixtureSecret_1234"
        req=replace(requirement(),viewport_id=raw,field_id="rawFieldSecret")
        self.s=replace(spec((req,)),site_id="rawSiteSecret",owner_intent_id="rawOwnerSecret")
        self.l=EvidenceLedger(self.s)
        b,c=self.pair(req.target,t=10)
        key=b"x"*32
        view=self.l.public_report(now=11,alias_key=key)
        text=json.dumps(view)
        for hidden in (raw,req.field_id,req.component_id,req.profile_id,self.s.site_id,self.s.owner_intent_id,
                       self.s.baseline_revision,self.s.candidate_revision,self.s.contract_sha256,
                       self.s.baseline_lock_sha256,self.s.intent_sha256,b.capture_sha256,b.receipt_sha256,
                       c.capture_sha256,c.receipt_sha256,req.baseline_value_sha256,key.hex()):
            self.assertNotIn(hidden,text)
        self.assertEqual(view,self.l.public_report(now=11,alias_key=key))
        self.assertNotEqual(view,self.l.public_report(now=11,alias_key=b"y"*32))
        self.assertNotEqual(self.l.public_report(now=11),self.l.public_report(now=11))
        self.assertFalse(view["action_authorized"]);self.assertFalse(view["merge_allowed"])
        self.code("invalid_requirement_identity",lambda:requirement(component="/Users/example/private"))
        self.code("invalid_field_observation",lambda:FieldObservation("field","rule","private-source"))
        spec2=replace(self.s,owner_intent_id="other-intent")
        view2=EvidenceLedger(spec2).public_report(now=11,alias_key=key)
        self.assertNotEqual(view["contract_alias"],view2["contract_alias"])
        self.assertNotEqual(view["targets"][0]["target_alias"],view2["targets"][0]["target_alias"])

    def test_100_requirements_across_10_targets_exact_bounded_coverage(self):
        reqs=tuple(requirement(viewport="viewport-"+str(v),profile="profile-"+str(v),field="field-"+str(i))
                   for v in range(10) for i in range(10))
        self.s=spec(reqs);self.l=EvidenceLedger(self.s,max_age=1000)
        for index in range(10):
            self.pair(reqs[index*10].target,t=index*2)
        view=self.l.public_report(now=20)
        self.assertEqual(view["counts"],{"pass":100,"fail":0,"unknown":0})
        self.assertEqual(view["recorded_receipts"],20)
        self.assertEqual(view["required_targets"],10)
        self.assertTrue(view["fixture_requirements_passed"])
        self.code("invalid_required_coverage",lambda:spec((reqs[0],)*513))

    def test_forced_public_alias_collision_fails_closed(self):
        # Distinct targets share the same HMAC domain; never silently conflate.
        with patch("design_contract.evidence.hmac.new") as fake:
            fake.return_value.hexdigest.return_value="0"*64
            self.code("opaque_alias_collision",lambda:self.l.public_report(now=0,alias_key=b"k"*32))


if __name__=="__main__":
    unittest.main()
