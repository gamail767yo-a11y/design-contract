"""Cross-module deterministic fixture gate, no actual website/auth."""
import unittest
import json
from dataclasses import replace
from unittest.mock import patch

from design_contract import ContractError,FieldKey,ViewportSpec,value_digest
from design_contract.review_demo import synthetic_demo,_gate,ComparedField,_protected_digest,_visual_field
from design_contract import visual,evidence,rules

class CompositionTests(unittest.TestCase):
    def test_synthetic_pass_uses_actual_reviewed_comparators_and_current_ledger(self):
        with patch("design_contract.review_demo.rules.compare_fields",wraps=rules.compare_fields) as rs,patch(
            "design_contract.review_demo.visual.compare",wraps=visual.compare) as vs,patch(
            "design_contract.review_demo.evidence.EvidenceLedger",wraps=evidence.EvidenceLedger) as es:
            r,m=synthetic_demo("pass",alias_key=b"X"*32)
        self.assertEqual((rs.call_count,vs.call_count,es.call_count),(2,2,1))
        self.assertEqual(r["outcome"],"pass")
        self.assertEqual(sum(f["change"]=="intended" for t in r["targets"] for f in t["fields"]),1)
        self.assertEqual(sum(x["changed_pixels"] for x in m["visual"]),1)
        self.assertEqual(sum(x["changed_outside_approved_pixels"] for x in m["visual"]),0)
        self.assertFalse(r["authorized"] or r["promoted"] or m["actual_browser_capture"])

    def test_outside_roi_and_focus_fail_even_with_independent_intent(self):
        r,m=synthetic_demo("fail")
        self.assertEqual(r["outcome"],"fail")
        self.assertEqual(sum(x["changed_outside_approved_pixels"] for x in m["visual"]),1)
        self.assertEqual({v["field_id"] for v in r["violations"]},{"semantic.focus_visible","screenshot.region"})
        self.assertTrue(any(f["change"]=="intended" and f["status"]=="pass" for t in r["targets"] for f in t["fields"]))

    def test_stale_and_missing_viewport_never_pass(self):
        for scenario in ("stale","missing_viewport"):
            r,_=synthetic_demo(scenario)
            self.assertEqual(r["outcome"],"unknown")
            self.assertFalse(any(t["outcome"]=="pass" for t in r["targets"]))
            self.assertFalse(r["authorized"] or r["promoted"])
        r,_=synthetic_demo("missing_viewport")
        self.assertTrue(any(f["reason"]=="missing_target_evidence" for t in r["targets"] for f in t["fields"]))

    def test_policy_unknown_or_fail_cannot_be_waived_by_current_evidence(self):
        k=FieldKey("v","c","token.spacing");a=value_digest(1);b=value_digest(2)
        for status in ("fail","unknown"):
            r=ComparedField(k,"rule.spacing",a,b,b,status,"1"*64,"2"*64)
            result=_gate("s","a","b","p",(ViewportSpec("v",10,10),),(r,))
            self.assertEqual(result["outcome"],status)
            self.assertFalse(result["authorized"] or result["promoted"])

    def test_composed_evidence_foreign_scope_rejected_not_ignored(self):
        orig=evidence.EvidenceLedger.fixture_results
        def altered(self,*,now):
            rows=orig(self,now=now)
            return (replace(rows[0],site_id="foreign-site"),*rows[1:])
        with patch.object(evidence.EvidenceLedger,"fixture_results",altered):
            with self.assertRaisesRegex(ContractError,"composed_evidence_scope_mismatch"):
                synthetic_demo()

    def test_exact_current_evidence_receipt_identity_and_simulated_flag(self):
        orig=evidence.EvidenceLedger.fixture_results
        for override in ({"baseline_receipt_sha256":"0"*64},{"candidate_receipt_sha256":"0"*64},
                         {"simulated":False},{"simulated":1},{"actual_site_verified":0},
                         {"owner_authenticated":True}):
            def altered(self,*,now):
                rows=orig(self,now=now)
                return (replace(rows[0],**override),*rows[1:])
            with self.subTest(override=override),patch.object(evidence.EvidenceLedger,"fixture_results",altered):
                with self.assertRaises(ContractError):synthetic_demo()
        def invented_missing(self,*,now):
            rows=orig(self,now=now)
            return tuple(replace(r,candidate_receipt_sha256="0"*64) if r.candidate_receipt_sha256 is None else r for r in rows)
        with patch.object(evidence.EvidenceLedger,"fixture_results",invented_missing):
            with self.assertRaisesRegex(ContractError,"receipt_identity_mismatch"):synthetic_demo("missing_viewport")

    def test_append_receipt_result_is_exact_typed_expected(self):
        orig=evidence.EvidenceLedger.append
        for override in ({"receipt_sha256":"0"*64},{"sequence":True},{"sequence":2},
                         {"duplicate":True},{"simulated":False},{"owner_authenticated":True}):
            def altered(self,value,*,now):
                return replace(orig(self,value,now=now),**override)
            with self.subTest(override=override),patch.object(evidence.EvidenceLedger,"append",altered):
                with self.assertRaisesRegex(ContractError,"composed_receipt_identity_mismatch"):synthetic_demo()

    def test_composed_evidence_missing_required_row_rejected(self):
        orig=evidence.EvidenceLedger.fixture_results
        def missing(self,*,now):return orig(self,now=now)[1:]
        with patch.object(evidence.EvidenceLedger,"fixture_results",missing):
            with self.assertRaisesRegex(ContractError,"composed_evidence_missing_target"):synthetic_demo()

    def test_visible_intended_edit_without_pixel_delta_is_unknown(self):
        c=rules.Context("site","base","candidate","v","component")
        p=visual.CaptureProfile("v",4,3,"fixture-rgb")
        data=bytes(4*3*3)
        row,metrics=_visual_field(c,p,data,data,visual.Rect(1,1,1,1),"1"*64,"2"*64,require_change=True)
        self.assertEqual((row.comparator_status,metrics["status"],metrics["changed_pixels"]),("unknown","unknown",0))

    def test_protected_pixel_fingerprint_excludes_only_exact_rect(self):
        a=b"\x00"*4*3*3
        roi=visual.Rect(1,1,1,1)
        inside=bytearray(a);inside[(1*4+1)*3]=1
        outside=bytearray(inside);outside[0]=1
        self.assertEqual(_protected_digest(a,4,3,roi),_protected_digest(bytes(inside),4,3,roi))
        self.assertNotEqual(_protected_digest(a,4,3,roi),_protected_digest(bytes(outside),4,3,roi))
        self.assertNotEqual(_protected_digest(a,4,3,roi),_protected_digest(a,4,3,None))
        with self.assertRaises(ContractError):_protected_digest(a,4,3,visual.Rect(-1,0,1,1))

    def test_no_private_synthetic_capture_or_identity_in_report(self):
        r,m=synthetic_demo("pass",alias_key=b"X"*32)
        p=json.dumps([r,m])
        for secret in ("fixture-site","fixture-baseline","fixture-candidate","fixture-navigation",
                       "fixture-narrow","fixture-wide","#344054","fixture-composed-profile"):
            self.assertNotIn(secret,p)

if __name__=="__main__":unittest.main()
