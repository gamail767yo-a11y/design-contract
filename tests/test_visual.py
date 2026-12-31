"""Invented RGB fixtures only; no image/user data or browser calls."""
from dataclasses import replace
from hashlib import sha256
import random
import unittest

from design_contract.visual import (MAX_DIMENSION, MAX_PIXELS, MAX_RECTANGLES, CaptureProfile,
    DesignContext, FrameDeclaration, Rect, SelectedScreenshot, VisualRule, compare, profile_sha256)

CTX=DesignContext("fixture-site","base-rev","candidate-rev","desktop-view","card-component")


def rgb(w,h,*,color=(20,40,60)):
    return bytes(color)*(w*h)


def modify(data,w,changes):
    b=bytearray(data)
    for x,y,color in changes:
        i=(y*w+x)*3;b[i:i+3]=bytes(color)
    return bytes(b)


def rectangle_changes(rect,color):
    return [(x,y,color) for y in range(rect.y,rect.y+rect.height) for x in range(rect.x,rect.x+rect.width)]


def fixture(a,b,*,w=16,h=12,component=None,rects=(),context=CTX,base_ms=0,candidate_ms=100,
            now=100,profile=None,max_age=60000,formats=("rgb8","rgb8")):
    p=profile or CaptureProfile(context.viewport_id,w,h,"synthetic-rgb-v1")
    d1=FrameDeclaration(context,"baseline",context.baseline_revision,"base-capture",base_ms,profile_sha256(p),w,h,formats[0],sha256(a).hexdigest())
    d2=FrameDeclaration(context,"candidate",context.candidate_revision,"cand-capture",candidate_ms,profile_sha256(p),w,h,formats[1],sha256(b).hexdigest())
    r=VisualRule(context,"strict-visual",p,d1,d2,component or Rect(0,0,w,h),rects,max_age)
    return r,SelectedScreenshot(d1,a,True),SelectedScreenshot(d2,b,True),now


def run(f):return compare(*f[:3],now_ms=f[3])


class VisualTests(unittest.TestCase):
    def test_approved_roi_pass_exact_union_and_no_auth(self):
        a=rgb(16,12); roi=Rect(4,3,5,4); b=modify(a,16,rectangle_changes(roi,(10,250,40)))
        f=fixture(a,b,component=Rect(2,2,10,8),rects=(roi,));o=run(f)
        self.assertEqual((o.status,o.reason),("pass","pixel_changes_within_approved_rectangles"))
        self.assertEqual((o.site_id,o.baseline_revision,o.candidate_revision,o.viewport_id,o.component_id),
                         (CTX.site_id,CTX.baseline_revision,CTX.candidate_revision,CTX.viewport_id,CTX.component_id))
        self.assertEqual(o.field_id,"screenshot.region");self.assertEqual(o.metrics.changed_pixels,20)
        self.assertEqual(o.metrics.approved_area_pixels,20);self.assertEqual(o.metrics.changed_inside_approved_pixels,20)
        self.assertEqual(o.metrics.changed_outside_approved_pixels,0);self.assertEqual(o.metrics.max_channel_delta,210)
        self.assertEqual(o.metrics.changed_area_ppm,104167)
        self.assertEqual(o.mode,"offline_fixture");self.assertFalse(o.live_ready);self.assertFalse(o.authorized)
        self.assertEqual(len(o.evidence_sha256),64);self.assertEqual(o,run(f))

    def test_no_approved_rects_component_scope_alone_never_waives_change(self):
        a=rgb(16,12); b=modify(a,16,[(5,5,(21,40,60))]);o=run(fixture(a,b,component=Rect(2,2,10,8)))
        self.assertEqual(o.status,"fail");self.assertEqual(o.reason,"pixel_changes_outside_approved_rectangles")
        self.assertEqual(o.metrics.changed_pixels,1);self.assertEqual(o.metrics.changed_outside_component_pixels,0)
        self.assertEqual(o.metrics.max_channel_delta,1)

    def test_approved_edit_plus_outside_color_change_fails(self):
        a=rgb(16,12);roi=Rect(4,3,5,4)
        b=modify(a,16,rectangle_changes(roi,(0,0,0))+[(3,3,(20,41,60))]);o=run(fixture(a,b,component=Rect(2,2,10,8),rects=(roi,)))
        self.assertEqual(o.status,"fail");self.assertEqual(o.reason,"pixel_changes_outside_approved_rectangles")
        self.assertEqual((o.metrics.changed_pixels,o.metrics.changed_inside_approved_pixels,o.metrics.changed_outside_approved_pixels),(21,20,1))

    def test_unauthorized_layout_shift_outside_component_detected(self):
        # Invented two-pixel-wide card shifted right by one pixel: old and new
        # edge pixels change, including pixel outside original component scope.
        a=modify(rgb(16,12),16,rectangle_changes(Rect(2,2,5,3),(200,200,200)))
        b=modify(rgb(16,12),16,rectangle_changes(Rect(3,2,5,3),(200,200,200)))
        o=run(fixture(a,b,component=Rect(2,2,5,3),rects=(Rect(2,2,5,3),)))
        self.assertEqual(o.status,"fail");self.assertEqual(o.reason,"pixel_changes_outside_component")
        self.assertEqual((o.metrics.changed_pixels,o.metrics.changed_outside_component_pixels),(6,3))

    def test_half_open_boundaries_and_overlap_do_not_double_count(self):
        a=rgb(16,12);b=modify(a,16,[(2,2,(1,2,3)),(4,4,(1,2,3)),(5,5,(1,2,3)),(6,6,(1,2,3))])
        # union area 9+4-1=12; (6,6) lies just outside half-open extent.
        o=run(fixture(a,b,rects=(Rect(2,2,3,3),Rect(4,4,2,2))))
        self.assertEqual(o.metrics.approved_area_pixels,12)
        self.assertEqual((o.metrics.changed_inside_approved_pixels,o.metrics.changed_outside_approved_pixels),(3,1))
        self.assertEqual(o.status,"fail")

    def test_identical_frame_no_change_pass_even_without_approval(self):
        a=rgb(16,12);o=run(fixture(a,a));self.assertEqual(o.status,"pass");self.assertEqual(o.reason,"no_pixel_changes")
        self.assertEqual(o.metrics.changed_pixels,0);self.assertEqual(o.metrics.changed_area_ppm,0)
        self.assertEqual(o.metrics.approved_area_pixels,0)

    def test_digest_mismatch_and_foreign_declaration_unknown(self):
        a=rgb(16,12);b=modify(a,16,[(0,0,(21,40,60))]);r,x,y,now=fixture(a,b)
        for bad,role in [(replace(x,pixels=b),"baseline"),(replace(y,pixels=a),"candidate")]:
            out=compare(r,bad if role=="baseline" else x,bad if role=="candidate" else y,now_ms=now)
            self.assertEqual(out.status,"unknown");self.assertEqual(out.reason,role+"_pixel_digest_mismatch")
            self.assertIsNone(out.metrics);self.assertIsNone(out.evidence_sha256)
        for field in ("site_id","baseline_revision","candidate_revision","viewport_id","component_id"):
            bad=replace(x,declaration=replace(x.declaration,context=replace(CTX,**{field:"foreign"})))
            self.assertEqual(compare(r,bad,y,now_ms=now).status,"unknown")
        bad=replace(y,declaration=replace(y.declaration,revision_id="stale-revision"))
        self.assertEqual(compare(r,x,bad,now_ms=now).reason,"candidate_capture_identity_or_declaration_mismatch")

    def test_dimensions_mismatch_profile_mismatch_and_unsupported_unknown(self):
        a=rgb(16,12);r,x,y,now=fixture(a,a)
        for p in (replace(r.profile,width_px=17),replace(r.profile,device_scale_milli=2000),
                  replace(r.profile,renderer_profile_id="other"),replace(r.profile,motion_frozen=False),
                  replace(r.profile,viewport_id="mobile-view"),replace(r.profile,color_space="display-p3")):
            self.assertEqual(compare(replace(r,profile=p),x,y,now_ms=now).status,"unknown")
        wrong=replace(y,pixels=y.pixels[:-3]);self.assertEqual(compare(r,x,wrong,now_ms=now).reason,"candidate_pixel_length_or_dimensions_mismatch")
        for fmt in ("png","jpeg","rgba8","unknown"):
            out=run(fixture(a,a,formats=("rgb8",fmt)))
            self.assertEqual((out.status,out.reason),("unknown","unsupported_fixture_pixel_format"))
        bad=replace(r,candidate_ref=replace(r.candidate_ref,width_px=15));self.assertEqual(compare(bad,x,y,now_ms=now).status,"unknown")

    def test_explicit_selection_and_exact_types(self):
        a=rgb(16,12);r,x,y,now=fixture(a,a)
        for bad in (None,replace(y,explicitly_selected=False),replace(y,explicitly_selected=1),replace(y,source_kind="live"),
                    replace(y,pixels=bytearray(a)),replace(y,declaration=replace(y.declaration,captured_ms=True))):
            o=compare(r,x,bad,now_ms=now);self.assertEqual(o.status,"unknown");self.assertIsNone(o.metrics)
        self.assertEqual(compare(object(),x,y,now_ms=now).status,"unknown")
        for bad in (False,float("nan"),-1,2**53):
            self.assertEqual(compare(r,x,y,now_ms=bad).reason,"invalid_virtual_clock")

    def test_stale_candidate_and_future_baseline_unknown(self):
        a=rgb(16,12)
        for f,reason in [(fixture(a,a,candidate_ms=100,now=60101),"candidate_capture_stale_or_future"),
                         (fixture(a,a,candidate_ms=101,now=100),"candidate_capture_stale_or_future"),
                         (fixture(a,a,base_ms=200,now=100),"baseline_capture_stale_or_future")]:
            o=run(f);self.assertEqual((o.status,o.reason),("unknown",reason));self.assertIsNone(o.evidence_sha256)
        self.assertEqual(run(fixture(a,a,base_ms=0,candidate_ms=60000,now=60000)).status,"pass")  # sealed baseline need not be recent
        self.assertEqual(run(fixture(a,a,candidate_ms=100,now=60100)).status,"pass")  # inclusive age boundary

    def test_invalid_roi_scope_never_permits(self):
        a=rgb(16,12);r,x,y,now=fixture(a,a,component=Rect(2,2,10,8))
        cases=[replace(r,approved_rects=(Rect(0,0,2,2),)),replace(r,approved_rects=(Rect(2,2,10,9),)),
               replace(r,approved_rects=(Rect(-1,0,1,1),)),replace(r,approved_rects=(Rect(2,2,1,0),)),
               replace(r,approved_rects=(Rect(True,2,1,1),)),replace(r,approved_rects=[Rect(2,2,1,1)]),
               replace(r,approved_rects=(Rect(2,2,1,1),)*(MAX_RECTANGLES+1)),
               replace(r,approved_rects=(Rect(2,2,1,1),Rect(2,2,1,1))),replace(r,component_bounds=Rect(0,0,17,12))]
        for bad in cases:
            self.assertEqual(compare(bad,x,y,now_ms=now).status,"unknown")

    def test_evidence_binds_exact_roi_profile_and_capture_time(self):
        a=rgb(16,12);b=modify(a,16,[(2,2,(19,40,60))]);r,x,y,now=fixture(a,b,rects=(Rect(2,2,1,1),))
        o=compare(r,x,y,now_ms=now);r2=replace(r,approved_rects=(Rect(1,1,3,3),));o2=compare(r2,x,y,now_ms=now)
        self.assertEqual(o.status,o2.status);self.assertNotEqual(o.rule_sha256,o2.rule_sha256);self.assertNotEqual(o.evidence_sha256,o2.evidence_sha256)
        self.assertNotEqual(o.evidence_sha256,compare(r,x,y,now_ms=now+1).evidence_sha256)
        self.assertNotEqual(profile_sha256(r.profile),profile_sha256(replace(r.profile,theme_id="other-theme")))

    def test_hard_dimensions_pixel_budget_and_pathological_identity(self):
        a=rgb(16,12);r,x,y,now=fixture(a,a)
        for p in (replace(r.profile,width_px=MAX_DIMENSION+1),replace(r.profile,width_px=4096,height_px=4096),replace(r.profile,width_px=True)):
            o=compare(replace(r,profile=p),x,y,now_ms=now);self.assertEqual(o.status,"unknown")
        for ident in ("x"*1000000,"/private/path",True):
            self.assertEqual(compare(replace(r,rule_id=ident),x,y,now_ms=now).status,"unknown")

    def test_same_revision_cannot_pass_even_inside_approved_roi(self):
        a=rgb(16,12);b=modify(a,16,[(2,2,(21,40,60))])
        same=replace(CTX,candidate_revision=CTX.baseline_revision)
        for pixels in (a,b):
            out=run(fixture(a,pixels,context=same,rects=(Rect(2,2,1,1),)))
            self.assertEqual((out.status,out.reason),("unknown","baseline_candidate_revision_must_be_distinct"))
            self.assertIsNone(out.evidence_sha256);self.assertIsNone(out.metrics)

    def test_random_union_and_counts_against_brute_force_reference(self):
        rng=random.Random(2027);w,h=9,7;a=rgb(w,h)
        component=Rect(1,1,7,5)
        for _ in range(200):
            rects=[]
            for __ in range(5):
                x=rng.randrange(1,8);y=rng.randrange(1,6);rect=Rect(x,y,rng.randrange(1,9-x),rng.randrange(1,7-y))
                if rect not in rects:rects.append(rect)
            coords={(rng.randrange(w),rng.randrange(h)) for __ in range(20)}
            b=modify(a,w,[(x,y,(21,41,61)) for x,y in coords]);o=run(fixture(a,b,w=w,h=h,component=component,rects=tuple(rects)))
            union={(x,y) for r in rects for x in range(r.x,r.x+r.width) for y in range(r.y,r.y+r.height)}
            comp={(x,y) for x in range(component.x,component.x+component.width) for y in range(component.y,component.y+component.height)}
            m=o.metrics;self.assertEqual(m.approved_area_pixels,len(union));self.assertEqual(m.changed_pixels,len(coords))
            self.assertEqual(m.changed_inside_approved_pixels,len(coords&union));self.assertEqual(m.changed_outside_approved_pixels,len(coords-union))
            self.assertEqual(m.changed_outside_component_pixels,len(coords-comp));self.assertEqual(o.status,"fail" if coords-union else "pass")


if __name__=="__main__":unittest.main()
