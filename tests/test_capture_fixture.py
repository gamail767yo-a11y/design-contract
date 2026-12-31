from copy import deepcopy
import unittest
import struct
import zlib
import tempfile
from pathlib import Path

from design_contract.capture_fixture import *
from design_contract.capture import main

def png(width,height):
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data)&0xffffffff)
    rows=(b"\0"+(b"\xff\xff\xff"*width))*height
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+
            chunk(b"IDAT",zlib.compress(rows))+chunk(b"IEND",b""))

def synthetic_measurements():
    measured={"document":{"viewport_width":390,"viewport_height":844,"scroll_width":390,
                           "scroll_height":900,"scroll_x":0,"scroll_y":0},"components":[]}
    expected_tags = {"page":"main","header":"header","hero":"section","headline":"h1",
                         "primary-cta":"button","summary-card":"aside","details-card":"section"}
    for name in COMPONENTS:
        measured["components"].append({"component_id":name,"text":"","tag":expected_tags[name],
            "visible":True,"rect":{"x_milli":20_000,"y_milli":20_000,"width_milli":100_000,"height_milli":50_000},
            "intersects_viewport":True,"fully_in_viewport":True,
            "computed":{"color":"rgb(0, 0, 0)","background_color":"rgb(255, 255, 255)","font_size":"20px",
                       "font_weight":"700","border_radius":"0px","display":"block"}})
    focus={"component_id":"primary-cta","first_tab_target":"primary-cta","keyboard_focused":True,
           "focus_visible":True,"outline_style":"solid","outline_width":"3px","outline_color":"rgb(12, 58, 117)",
           "outline_offset":"4px","scroll_x":0,"scroll_y":0}
    return measured,focus

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.p=make_profile(browser_version="unit-test-only",runner="unit-test-only",platform="synthetic",arch="test")
        self.rest=png(390,844);self.focus_png=png(390,844)
        self.m,self.f=synthetic_measurements()
        self.args={"revision":"base","viewport_id":"mobile","profile":self.p,"rest_png":self.rest,"focus_png":self.focus_png,
                   "capture_run_id":"capture-"+"a"*32,"capture_started_ms":1000}
    def receipt(self,**kwargs):
        args={**self.args,"measurements":self.m,"focus":self.f,
              "page_requests":0,"observation_kind":"synthetic-test-only","capture_observed_ms":2000,**kwargs}
        return make_receipt(**args)

    def test_fixture_plan_and_hashes(self):
        p=fixture_plan()
        self.assertEqual(p["kind"],"fixture-plan-not-observed")
        self.assertEqual(len(p["revisions"]),7)
        self.assertEqual(len({r["source_sha256"] for r in p["revisions"]}),7)
        self.assertEqual(VIEWPORTS,{"desktop":(1440,900),"mobile":(390,844)})
        for rev in p["revisions"]:
            self.assertEqual(rev["source_sha256"],sha(rev["html"].encode()))
            self.assertIn("default-src 'none'",rev["html"])
            self.assertNotIn("<script",rev["html"])
            self.assertNotIn("http://",rev["html"])
            self.assertNotIn("https://",rev["html"])

    def test_approved_exact_label_only(self):
        self.assertEqual(fixture_html("base").replace("Review your workspace","Open your workspace"),
                         fixture_html("approved-cta"))

    def test_each_injected_override(self):
        base=fixture_html("base")
        for variant in ("overflow","hidden-cta","brand-drift","focus-loss","layout-drift"):
            override=SCENARIOS[variant][1]
            self.assertTrue(override)
            self.assertEqual(fixture_html(variant),base.replace("</style>",override+"</style>",1))

    def test_unknown_revision(self):
        with self.assertRaises(ValueError): fixture_html("../site")

    def test_profile_hash_and_binding(self):
        verify_profile(self.p)
        self.assertEqual(self.p,make_profile(browser_version="unit-test-only",runner="unit-test-only",platform="synthetic",arch="test"))
        p=deepcopy(self.p);p["body"]["fixed"]["locale"]="fr-FR"
        with self.assertRaises(ValueError):verify_profile(p)
        self.assertEqual(PROFILE_FIXED["locale"],"en-US")
        other=make_profile(browser_version="another",runner="unit-test-only",platform="synthetic",arch="test")
        self.assertNotEqual(other["profile_id"],self.p["profile_id"])

    def test_synthetic_receipt_never_observed(self):
        receipt=self.receipt()
        verified=verify_receipt(receipt,**self.args,require_observed=False)
        self.assertEqual(verified["kind"],"synthetic-test-only")
        with self.assertRaises(ValueError):verify_receipt(receipt,**self.args)
        with self.assertRaises(ValueError):field_payloads(receipt,**self.args)

    def test_capture_exact_scope(self):
        receipt=self.receipt()
        for modified in ({"revision":"approved-cta"},{"viewport_id":"desktop"},{"capture_run_id":"capture-"+"b"*32},{"capture_started_ms":999},
                         {"profile":make_profile(browser_version="different",runner="test",platform="test",arch="test")}):
            with self.assertRaises(ValueError):
                verify_receipt(receipt,**{**self.args,**modified},require_observed=False)

    def test_tamper_metadata_and_bytes(self):
        receipt=self.receipt()
        for modify in ("source_sha256","capture_profile_id","revision"):
            r=deepcopy(receipt);r["body"][modify]="malicious";r["receipt_sha256"]=sha(canonical(r["body"]))
            with self.assertRaises(ValueError):verify_receipt(r,**self.args,require_observed=False)
        r=deepcopy(receipt);r["body"]["measurements"]["components"][4]["computed"]["color"]="rgb(1, 2, 3)"
        with self.assertRaises(ValueError):verify_receipt(r,**self.args,require_observed=False)
        with self.assertRaises(ValueError):verify_receipt(receipt,**{**self.args,"rest_png":self.rest+b"extra"},require_observed=False)

    def test_exact_canonical_types_not_python_numeric_equality(self):
        r=self.receipt()
        for mutate in (lambda b:b["screenshots"]["rest"].__setitem__("width",390.0),
                       lambda b:b.__setitem__("capture_started_ms",1000.0)):
            tampered=deepcopy(r);mutate(tampered["body"])
            with self.assertRaises(ValueError):verify_receipt(tampered,**self.args,require_observed=False)
        for value in (True,1.0):
            p=deepcopy(self.p);p["body"]["fixed"]["device_scale_factor"]=value
            with self.assertRaises(ValueError):verify_profile(p)

    def test_png_dimensions_budget(self):
        with self.assertRaises(ValueError):screenshot_metadata(png(390,843),width=390,height=844)
        with self.assertRaises(ValueError):screenshot_metadata(b"not png",width=390,height=844)
        with self.assertRaises(ValueError):screenshot_metadata(self.rest+b"0"*MAX_SCREENSHOT_BYTES,width=390,height=844)

    def test_reject_missing_duplicate_unknown_components(self):
        self.m["components"].pop()
        with self.assertRaises(ValueError):self.receipt()
        self.m,self.f=synthetic_measurements()
        self.m["components"][0]["component_id"]="hero"
        with self.assertRaises(ValueError):self.receipt()

    def test_reject_dimensions_types_and_unknown_observations(self):
        for key,val in (("viewport_width",391),("scroll_width",350),("scroll_x",1),("scroll_height",True)):
            self.m,self.f=synthetic_measurements();self.m["document"][key]=val
            with self.assertRaises(ValueError):self.receipt()
        self.m,self.f=synthetic_measurements();self.m["components"][0]["visible"]=None
        with self.assertRaises(ValueError):self.receipt()

    def test_reject_capture_time(self):
        for observed in (999,181_001,True):
            with self.assertRaises(ValueError):self.receipt(capture_observed_ms=observed)

    def test_reject_network(self):
        for value in (1,True,None):
            with self.assertRaises(ValueError):self.receipt(page_requests=value)

    def test_reject_inconsistent_keyboard_focus(self):
        self.f["first_tab_target"]=None
        with self.assertRaises(ValueError):self.receipt()
        self.f["keyboard_focused"]=False
        with self.assertRaises(ValueError):self.receipt()

    def test_cli_existing_output_readonly(self):
        with tempfile.TemporaryDirectory() as d:
            existing=Path(d)/"existing";existing.mkdir()
            marker=existing/"keep";marker.write_text("keep")
            self.assertEqual(main(["run","--out",str(existing)]),2)
            self.assertEqual(marker.read_text(),"keep")

if __name__=="__main__":unittest.main()
