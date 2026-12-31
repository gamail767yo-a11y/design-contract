"""Synthetic selected component observations; no browser or design generation."""
from dataclasses import replace
from hashlib import sha256
import json
import unittest

from design_contract.rules import (Context, ExactAllowance, RequiredInvariant, RuleInputError,
                                    normalize_observation, normalized_digest, compare_fields, supported_rules,
                                    MAX_DEPTH, MAX_FIELDS, MAX_TOKENS)

CTX=Context("site-fixture","rev-a","rev-b","mobile","nav")


def by_field(result):
    return {f["field_id"]:f for f in result}


def observation(**kwargs):
    base={"token.color":"#344054", "token.radius":"8px", "token.spacing":16,
          "token.font_family":"Inter, sans-serif", "token.font_size":"16px",
          "token.font_weight":400, "token.line_height":"1.5",
          "semantic.role":"navigation", "semantic.direction":"rtl",
          "semantic.focus_visible":True, "semantic.text_align":"start"}
    base.update(kwargs)
    return base


def allowance(field,value,*,context=CTX,tokens=None):
    n=normalize_observation({field:value},tokens=tokens)[field]
    assert n.status=="known"
    return ExactAllowance(context,field,n.value_sha256)


class RuleTests(unittest.TestCase):
    def compare(self,a,b,**kw):
        return by_field(compare_fields(a,b,context=CTX,**kw))

    def test_equivalent_explicit_tokens_compare_preserved(self):
        a=observation(**{"token.color":"#fff","token.radius":"8.000px",
                          "token.font_weight":"normal","token.font_family":'"Inter", sans-serif'})
        b=observation(**{"token.color":"rgb(255,255,255)","token.radius":8,
                          "token.font_weight":400,"token.font_family":"inter, sans-serif"})
        result=self.compare(a,b)
        self.assertTrue(all(f["status"]=="pass" for f in result.values()),result)
        self.assertEqual(result["token.color"]["rule_id"],"rule.color")
        self.assertEqual(set(result["token.color"]),{"rule_id","viewport_id","component_id","field_id","status","reason"})
        self.assertEqual(result["token.color"]["viewport_id"],CTX.viewport_id)
        self.assertEqual(result["token.color"]["component_id"],CTX.component_id)

    def test_normalized_digest_matches_core_canonical_json_type_preserving(self):
        values=normalize_observation({"token.spacing":16,"semantic.focus_visible":True,
                                      "semantic.role":"navigation","token.font_weight":"400"})
        for n in values.values():
            self.assertEqual(n.status,"known")
            expected=sha256(json.dumps(n.value,sort_keys=True,separators=(",",":"),
                                    ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
            self.assertEqual(n.value_sha256,expected)
        self.assertNotEqual(normalized_digest(True),normalized_digest(1))
        self.assertNotEqual(normalized_digest("400"),normalized_digest(400))
        with self.assertRaises(RuleInputError): normalized_digest(None)

    def test_exact_intent_allows_only_new_value_and_component_viewport(self):
        a=observation()
        b=observation(**{"token.spacing":"20px","token.radius":"9px"})
        good=allowance("token.spacing",20)
        bad_scope=allowance("token.radius",9,context=replace(CTX,viewport_id="desktop"))
        result=self.compare(a,b,allowed_changes=(good,bad_scope))
        self.assertEqual((result["token.spacing"]["status"],result["token.spacing"]["reason"]),
                         ("pass","exact_intent_change"))
        self.assertEqual(result["token.radius"]["status"],"fail")
        for foreign in (replace(CTX,site_id="other-site"),replace(CTX,baseline_revision="old-rev"),
                        replace(CTX,candidate_revision="other-rev"),replace(CTX,component_id="other-comp")):
            r=self.compare(a,b,allowed_changes=(allowance("token.spacing",20,context=foreign),))
            self.assertEqual(r["token.spacing"]["reason"],"protected_field_changed")
        expected=allowance("token.spacing",21)
        self.assertEqual(self.compare(a,b,allowed_changes=(expected,))["token.spacing"]["reason"],
                         "intent_value_mismatch")
        self.assertEqual(self.compare(a,a,allowed_changes=(allowance("token.spacing",16),))["token.spacing"]["reason"],
                         "intent_did_not_change")

    def test_semantic_role_direction_and_focus_not_waived_by_exact_intent(self):
        a=observation()
        b=observation(**{"semantic.role":"button","semantic.direction":"ltr","semantic.focus_visible":False})
        scoped=tuple(allowance(f,b[f]) for f in ("semantic.role","semantic.direction","semantic.focus_visible"))
        r=self.compare(a,b,allowed_changes=scoped)
        self.assertEqual(r["semantic.role"]["reason"],"protected_semantic_changed")
        self.assertEqual(r["semantic.direction"]["reason"],"protected_semantic_changed")
        self.assertEqual(r["semantic.focus_visible"]["reason"],"semantic_focus_lost")
        self.assertTrue(all(r[k]["status"]=="fail" for k in (
            "semantic.role","semantic.direction","semantic.focus_visible")))

    def test_rtl_logical_alignment_loss_not_visual_waiver(self):
        a=observation()
        b=observation(**{"semantic.text_align":"left"})
        r=self.compare(a,b,allowed_changes=(allowance("semantic.text_align","left"),))
        self.assertEqual(r["semantic.text_align"]["reason"],"rtl_logical_alignment_lost")
        b=observation(**{"semantic.text_align":"end"})
        self.assertEqual(self.compare(a,b,allowed_changes=(allowance("semantic.text_align","end"),))
                         ["semantic.text_align"]["status"],"pass")
        a={"token.padding_inline_start":8,"semantic.direction":"rtl"}
        b={"token.padding_left":8,"semantic.direction":"rtl"}
        r=self.compare(a,b,allowed_changes=(allowance("token.padding_left",8),))
        self.assertEqual(r["token.padding_inline_start"]["reason"],"missing_candidate_field")
        self.assertEqual(r["token.padding_left"]["reason"],"unplanned_candidate_field")

    def test_explicit_required_value_invariant_beats_allowance_even_unknown_baseline(self):
        a={"token.radius":"8px"}
        b={"token.radius":"10px"}
        locked=RequiredInvariant(CTX,"token.radius",allowance("token.radius",8).expected_candidate_value_sha256)
        r=self.compare(a,b,allowed_changes=(allowance("token.radius",10),),invariants=(locked,))
        self.assertEqual(r["token.radius"]["reason"],"required_value_mismatch")
        a={"token.radius":"weird(8)"}
        self.assertEqual(self.compare(a,b,invariants=(locked,))["token.radius"]["reason"],
                         "required_value_mismatch")
        r=self.compare({}, {},invariants=(locked,))
        self.assertEqual(r["token.radius"]["reason"],"missing_required_field")

    def test_new_missing_unknown_fields_never_pass(self):
        a={"token.radius":8,"token.color":"#fff","token.font_weight":400}
        b={"token.color":"oklch(0.8 0.1 20)","token.font_weight":400,"token.spacing":16}
        r=self.compare(a,b,allowed_changes=(allowance("token.spacing",16),))
        self.assertEqual(r["token.radius"]["reason"],"missing_candidate_field")
        self.assertEqual(r["token.spacing"]["reason"],"unplanned_candidate_field")
        self.assertEqual(r["token.color"]["status"],"unknown")
        self.assertEqual(r["token.font_weight"]["status"],"pass")
        u=self.compare({"unrecognized.field":"same"},{"unrecognized.field":"same"})
        self.assertEqual(u["unrecognized.field"]["status"],"unknown")

    def test_modern_color_unsupported_even_equal_and_allowance_never_makes_pass(self):
        for unsupported in ("oklch(60% 0.1 40)","lab(60% 0 0)","color(display-p3 1 0 0)",
                            "color-mix(in srgb,red,blue)","rgb(255 0 0 / 50%)","hsl(0 100% 50%)",
                            "currentColor","var(--missing,#fff)","rgb(100%,0%,0%)","rgb(256,0,0)"):
            with self.subTest(color=unsupported):
                r=self.compare({"token.color":unsupported},{"token.color":unsupported})
                self.assertEqual(r["token.color"]["status"],"unknown")
                r=self.compare({"token.color":"#fff"},{"token.color":unsupported},
                    allowed_changes=(ExactAllowance(CTX,"token.color",normalized_digest(unsupported)),))
                self.assertEqual(r["token.color"]["status"],"unknown")

    def test_color_normalization_alpha_and_named_values(self):
        triplets=[("#abc","#aabbcc"),("#abcd","#aabbccdd"),("rgba(0,0,0,0)","transparent"),
                  ("rgb(255,0,0)","RED"),("#ffffff","white")]
        for a,b in triplets:
            with self.subTest(a=a,b=b):
                self.assertEqual(self.compare({"token.color":a},{"token.color":b})["token.color"]["status"],"pass")
        self.assertEqual(self.compare({"token.color":"#ff000080"},{"token.color":"rgba(255,0,0,0.5)"})
                         ["token.color"]["status"],"fail") # exact rational alpha, not approximate

    def test_token_reference_resolution_exact_value_and_cycles(self):
        a={"token.color":{"token":"primary"},"token.spacing":"var(--space)"}
        b={"token.color":"#fff","token.spacing":"16px"}
        tokens={"primary":{"token":"white"},"white":"#ffffff","space":{"token":"base"},"base":16}
        r=self.compare(a,b,baseline_tokens=tokens)
        self.assertTrue(all(f["status"]=="pass" for f in r.values()))
        r=self.compare(a,b,baseline_tokens={"primary":{"token":"other"},"other":{"token":"primary"},"space":16})
        self.assertEqual(r["token.color"]["reason"],"baseline_token_cycle")
        self.assertEqual(self.compare(a,b,baseline_tokens={"space":16})["token.color"]["reason"],"baseline_undefined_token")
        # Same raw unresolved reference is unknown, not preserved.
        r=self.compare({"token.color":"var(--cycle)"},{"token.color":"var(--cycle)"},
                       baseline_tokens={"cycle":{"token":"cycle"}},candidate_tokens={"cycle":{"token":"cycle"}})
        self.assertEqual(r["token.color"]["status"],"unknown")

    def test_token_exact_intent_binds_resolved_value_not_reference_spelling(self):
        a={"token.spacing":{"token":"space"}}
        b={"token.spacing":{"token":"space"}}
        allowed=allowance("token.spacing",20)
        r=self.compare(a,b,baseline_tokens={"space":16},candidate_tokens={"space":"20px"},
                       allowed_changes=(allowed,))
        self.assertEqual(r["token.spacing"]["reason"],"exact_intent_change")
        r=self.compare(a,b,baseline_tokens={"space":16},candidate_tokens={"space":21},
                       allowed_changes=(allowed,))
        self.assertEqual(r["token.spacing"]["reason"],"intent_value_mismatch")

    def test_length_and_typography_supported_and_unknown_units(self):
        a={"token.font_size":16,"token.spacing":0,"token.font_weight":"BOLD",
           "token.line_height":"1.50","token.letter_spacing":"normal","token.font_family":"Inter, serif"}
        b={"token.font_size":"16px","token.spacing":"0","token.font_weight":700,
           "token.line_height":1.5,"token.letter_spacing":"NORMAL","token.font_family":'"Inter", serif'}
        r=self.compare(a,b)
        self.assertTrue(all(f["status"]=="pass" for f in r.values()),r)
        for value in ("16","1rem","100%","2em","calc(8px + 8px)","NaN","-2px",True):
            with self.subTest(value=value):
                self.assertEqual(self.compare({"token.font_size":16},{"token.font_size":value})
                                 ["token.font_size"]["status"],"unknown")
        self.assertEqual(self.compare({"token.font_family":"serif"},{"token.font_family":'"serif"'})
                         ["token.font_family"]["status"],"fail")
        self.assertEqual(self.compare({"token.line_height":"1.5"},{"token.line_height":"24px"})
                         ["token.line_height"]["status"],"fail")
        self.assertEqual(self.compare({"token.margin":-8},{"token.margin":"-8px"})
                         ["token.margin"]["status"],"pass")

    def test_font_literal_whitespace_and_keywords_are_not_false_equivalences(self):
        f="token.font_family"
        for a,b in (('"Foo  Bar"','"Foo Bar"'),('"Foo Bar "', '"Foo Bar"')):
            with self.subTest(a=a,b=b):
                self.assertEqual(self.compare({f:a},{f:b})[f]["status"],"fail")
        self.assertEqual(self.compare({f:"Foo  Bar"},{f:'"Foo Bar"'})[f]["status"],"pass")
        for invalid in ("inherit","initial","unset","revert","revert-layer","default",
                        "caption","icon","menu","message-box","small-caption","status-bar",
                        "Hawaii 5-0","5Monospace","Foo serif","Foo:Bar"):
            with self.subTest(invalid=invalid):
                r=self.compare({f:invalid},{f:invalid})[f]
                self.assertEqual(r["status"],"unknown")
        self.assertEqual(self.compare({f:"inherit"},{f:'"inherit"'})[f]["status"],"unknown")
        self.assertEqual(normalize_observation({f:'"Hawaii 5-0"'})[f].status,"known")
        self.assertEqual(normalize_observation({f:"system-ui"})[f].status,"known")

    def test_raw_css_var_rejects_non_identifier_tokens_structured_refs_can_use_ids(self):
        f="token.spacing"
        for key in ("space:bad","space.bad","1space"):
            with self.subTest(key=key):
                expr=f"var(--{key})"
                r=self.compare({f:expr},{f:"16px"},baseline_tokens={key:16})[f]
                self.assertEqual(r["status"],"unknown")
                r=self.compare({f:{"token":key}},{f:"16px"},baseline_tokens={key:16})[f]
                self.assertEqual(r["status"],"pass")
        self.assertEqual(self.compare({f:"var(--space-safe)"},{f:16},
                             baseline_tokens={"space-safe":16})[f]["status"],"pass")

    def test_semantic_conflicting_aliases_unknown_not_guessed(self):
        a={"semantic.direction":"rtl","direction":"ltr","semantic.role":"navigation","role":"button"}
        r=self.compare(a,a)
        self.assertTrue(all(f["status"]=="unknown" and f["reason"]=="conflicting_semantic_observation"
                            for f in r.values()),r)
        self.assertEqual(self.compare({"semantic.role":"button link"},{"semantic.role":"button link"})
                         ["semantic.role"]["status"],"unknown")

    def test_bounded_shape_depth_and_no_raw_value_in_findings(self):
        chain={"t"+str(i):{"token":"t"+str(i+1)} for i in range(MAX_DEPTH)}
        chain["t"+str(MAX_DEPTH)]="#fff"
        r=self.compare({"token.color":{"token":"t0"}},{"token.color":"#fff"},baseline_tokens=chain)
        self.assertEqual(r["token.color"]["reason"],"baseline_token_depth_exceeded")
        with self.assertRaises(RuleInputError):
            normalize_observation({f"field{i}":1 for i in range(MAX_FIELDS+1)})
        with self.assertRaises(RuleInputError):
            normalize_observation({},tokens={f"token{i}":1 for i in range(MAX_TOKENS+1)})
        secret="secret-looking:token"
        r=self.compare({"token.color":{"nested":secret}},{"token.color":"#fff"})
        self.assertEqual(r["token.color"]["reason"],"baseline_unsupported_value_shape")
        self.assertNotIn(secret,json.dumps(r))
        with self.assertRaises(RuleInputError) as caught:
            normalize_observation({"/private/path":secret})
        self.assertNotIn("private",str(caught.exception))
        with self.assertRaises(RuleInputError):
            self.compare({"token.color":"#fff"},{"token.color":"#fff"},
                         allowed_changes=(allowance("token.color","#fff"),allowance("token.color","#fff")))

    def test_absent_intended_field_and_empty_inventory_fail_closed(self):
        a={"token.spacing":16}
        r=self.compare(a,a,allowed_changes=(allowance("token.radius",8),))
        self.assertEqual(r["token.radius"]["reason"],"intended_field_absent")
        with self.assertRaisesRegex(RuleInputError,"empty_comparison_inventory"):
            self.compare({}, {})
        self.assertEqual(dict(supported_rules())["semantic.role"],"rule.role")
        self.assertEqual(dict(supported_rules())["token.margin"],"rule.spacing")

    def test_order_determinism_and_exact_dict_context(self):
        a=observation();b=dict(reversed(tuple(a.items())))
        one=compare_fields(a,b,context=CTX)
        two=compare_fields(b,a,context=dict(CTX.__dict__))
        self.assertEqual(one,two)
        with self.assertRaises(RuleInputError):
            compare_fields(a,b,context={**CTX.__dict__,"unknown":"ignored?"})


if __name__=="__main__":
    unittest.main()
