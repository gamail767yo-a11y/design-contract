"""Strict offline comparison of explicitly selected synthetic RGB screenshots.

No image decoder, browser, filesystem, external site, heuristic taste score,
actual approval, or authority. A fixture pass means the declared pixel rule
passed on these exact bytes, not that the site is good, accessible, or safe.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import json
import re

MAX_DIMENSION = 4096
MAX_PIXELS = 4 * 1024 * 1024
MAX_RGB_BYTES = 3 * MAX_PIXELS
MAX_RECTANGLES = 32
MAX_CLOCK = (1 << 53) - 1
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)


def _id(v:object)->bool:
    return type(v) is str and len(v)<=96 and _ID.fullmatch(v) is not None


def _sha(v:object)->bool:
    return type(v) is str and len(v)==64 and _SHA.fullmatch(v) is not None


def _num(v:object,lo:int=0,hi:int=MAX_CLOCK)->bool:
    return type(v) is int and lo<=v<=hi


def _digest(value)->str:
    return sha256(json.dumps(value,ensure_ascii=True,allow_nan=False,sort_keys=True,
                             separators=(",",":")).encode("ascii")).hexdigest()


@dataclass(frozen=True,slots=True)
class DesignContext:
    site_id:str
    baseline_revision:str
    candidate_revision:str
    viewport_id:str
    component_id:str


@dataclass(frozen=True,slots=True)
class CaptureProfile:
    viewport_id:str
    width_px:int
    height_px:int
    renderer_profile_id:str
    device_scale_milli:int=1000
    color_space:str="srgb"
    capture_mode:str="viewport"
    theme_id:str="fixture-theme"
    motion_frozen:bool=True


@dataclass(frozen=True,slots=True)
class FrameDeclaration:
    context:DesignContext
    role:str  # baseline | candidate
    revision_id:str
    capture_id:str
    captured_ms:int  # supplied common virtual clock, never read by this module
    profile_sha256:str
    width_px:int
    height_px:int
    pixel_format:str  # rgb8 is the only supported fixture format
    pixels_sha256:str


@dataclass(frozen=True,slots=True)
class SelectedScreenshot:
    declaration:FrameDeclaration
    pixels:bytes
    explicitly_selected:bool
    source_kind:str="synthetic_fixture"


@dataclass(frozen=True,slots=True)
class Rect:
    x:int
    y:int
    width:int
    height:int


@dataclass(frozen=True,slots=True)
class VisualRule:
    context:DesignContext
    rule_id:str
    profile:CaptureProfile
    baseline_ref:FrameDeclaration  # independently supplied trusted selection
    candidate_ref:FrameDeclaration
    component_bounds:Rect
    approved_rects:tuple[Rect,...]=()  # fixture allowance only, not real approval
    max_candidate_age_ms:int=60_000


@dataclass(frozen=True,slots=True)
class PixelMetrics:
    total_pixels:int
    component_area_pixels:int
    approved_area_pixels:int  # exact union, overlaps counted once
    changed_pixels:int
    changed_inside_approved_pixels:int
    changed_outside_approved_pixels:int
    changed_outside_component_pixels:int
    max_channel_delta:int
    changed_area_ppm:int  # ceiling; one changed pixel never rounds to zero
    outside_approved_area_ppm:int
    outside_component_area_ppm:int


@dataclass(frozen=True,slots=True)
class VisualResult:
    site_id:str|None
    baseline_revision:str|None
    candidate_revision:str|None
    rule_id:str|None
    viewport_id:str|None
    component_id:str|None
    field_id:str
    status:str  # pass | fail | unknown
    reason:str
    rule_sha256:str|None=None
    evidence_sha256:str|None=None
    profile_sha256:str|None=None
    baseline_sha256:str|None=None
    candidate_sha256:str|None=None
    metrics:PixelMetrics|None=None
    mode:str=field(default="offline_fixture",init=False)
    live_ready:bool=field(default=False,init=False)
    authorized:bool=field(default=False,init=False)


def _context(v:object)->bool:
    return type(v) is DesignContext and all(_id(x) for x in (
        v.site_id,v.baseline_revision,v.candidate_revision,v.viewport_id,v.component_id))


def _ctx(v):
    return [v.site_id,v.baseline_revision,v.candidate_revision,v.viewport_id,v.component_id]


def _dimensions(w,h):
    return _num(w,1,MAX_DIMENSION) and _num(h,1,MAX_DIMENSION) and w*h<=MAX_PIXELS


def _profile(v:object)->bool:
    return (type(v) is CaptureProfile and _id(v.viewport_id)
            and _dimensions(v.width_px,v.height_px) and _id(v.renderer_profile_id)
            and _num(v.device_scale_milli,1,8000) and type(v.color_space) is str and v.color_space=="srgb"
            and type(v.capture_mode) is str and v.capture_mode=="viewport" and _id(v.theme_id)
            and v.motion_frozen is True)


def profile_sha256(profile:CaptureProfile)->str:
    """Canonical digest of declared fixture capture profile; not source authentication."""
    if not _profile(profile):raise ValueError("invalid_fixture_capture_profile")
    return _digest(["design-contract-capture-profile-v1",profile.viewport_id,profile.width_px,
                    profile.height_px,profile.renderer_profile_id,profile.device_scale_milli,
                    profile.color_space,profile.capture_mode,profile.theme_id,profile.motion_frozen])


def _declaration(v:object)->bool:
    return (type(v) is FrameDeclaration and _context(v.context)
            and type(v.role) is str and v.role in ("baseline","candidate")
            and _id(v.revision_id) and _id(v.capture_id) and _num(v.captured_ms)
            and _sha(v.profile_sha256) and _dimensions(v.width_px,v.height_px)
            and _id(v.pixel_format) and _sha(v.pixels_sha256))


def _decl(v):
    return [_ctx(v.context),v.role,v.revision_id,v.capture_id,v.captured_ms,v.profile_sha256,
            v.width_px,v.height_px,v.pixel_format,v.pixels_sha256]


def _rect(v:object,w:int,h:int)->bool:
    return (type(v) is Rect and _num(v.x,0,w-1) and _num(v.y,0,h-1)
            and _num(v.width,1,w) and _num(v.height,1,h)
            and v.x+v.width<=w and v.y+v.height<=h)


def _rect_values(v):return [v.x,v.y,v.width,v.height]


def _contains(outer,inner):
    return (outer.x<=inner.x and outer.y<=inner.y and
            inner.x+inner.width<=outer.x+outer.width and inner.y+inner.height<=outer.y+outer.height)


def _result(rule,status,reason,**kwargs):
    valid=type(rule) is VisualRule and _context(rule.context)
    c=rule.context if valid else None
    return VisualResult(c.site_id if c else None,c.baseline_revision if c else None,
                        c.candidate_revision if c else None,
                        rule.rule_id if valid and _id(rule.rule_id) else None,
                        c.viewport_id if c else None,c.component_id if c else None,
                        "screenshot.region",status,reason,**kwargs)


def _check_rule(rule):
    if type(rule) is not VisualRule or not _context(rule.context) or not _id(rule.rule_id):
        return "invalid_rule_identity",None
    c=rule.context;p=rule.profile
    if c.baseline_revision==c.candidate_revision:
        return "baseline_candidate_revision_must_be_distinct",None
    if not _profile(p) or p.viewport_id!=c.viewport_id:
        return "invalid_or_mismatched_capture_profile",None
    digest=profile_sha256(p)
    refs=(rule.baseline_ref,rule.candidate_ref)
    for role,revision,ref in zip(("baseline","candidate"),(c.baseline_revision,c.candidate_revision),refs):
        if not _declaration(ref) or ref.context!=c or ref.role!=role or ref.revision_id!=revision:
            return role+"_rule_capture_identity_mismatch",None
        if (ref.profile_sha256!=digest or (ref.width_px,ref.height_px)!=(p.width_px,p.height_px)):
            return role+"_rule_capture_profile_mismatch",None
        if ref.pixel_format!="rgb8":
            return "unsupported_fixture_pixel_format",None
    if rule.baseline_ref.capture_id==rule.candidate_ref.capture_id:
        return "capture_ids_must_be_distinct",None
    if not _num(rule.max_candidate_age_ms,1,3_600_000):
        return "invalid_candidate_age_policy",None
    w,h=p.width_px,p.height_px;component=rule.component_bounds;rects=rule.approved_rects
    if not _rect(component,w,h) or type(rects) is not tuple or len(rects)>MAX_RECTANGLES:
        return "invalid_component_or_roi_bounds",None
    if any(not _rect(r,w,h) or not _contains(component,r) for r in rects):
        return "approved_roi_outside_component_or_invalid",None
    if len(set(rects))!=len(rects):
        return "duplicate_approved_roi",None
    return None,digest


def _rule_digest(rule,pdigest):
    return _digest(["design-contract-visual-rule-v1",_ctx(rule.context),rule.rule_id,pdigest,
                    _decl(rule.baseline_ref),_decl(rule.candidate_ref),_rect_values(rule.component_bounds),
                    [_rect_values(r) for r in rule.approved_rects],rule.max_candidate_age_ms,
                    "strict_rgb8_any_channel_difference"])


def _check_frame(item,expected,role,now,max_age):
    if (type(item) is not SelectedScreenshot or item.explicitly_selected is not True
            or type(item.source_kind) is not str or item.source_kind!="synthetic_fixture"
            or not _declaration(item.declaration) or type(item.pixels) is not bytes):
        return role+"_unselected_or_invalid_fixture"
    ref=item.declaration
    if ref!=expected:
        return role+"_capture_identity_or_declaration_mismatch"
    if ref.captured_ms>now or (role=="candidate" and now-ref.captured_ms>max_age):
        return role+"_capture_stale_or_future"
    if len(item.pixels)>MAX_RGB_BYTES or len(item.pixels)!=ref.width_px*ref.height_px*3:
        return role+"_pixel_length_or_dimensions_mismatch"
    if sha256(item.pixels).hexdigest()!=ref.pixels_sha256:
        return role+"_pixel_digest_mismatch"
    return None


def _union_for_row(rects,y):
    spans=sorted((r.x,r.x+r.width) for r in rects if r.y<=y<r.y+r.height)
    merged=[]
    for lo,hi in spans:
        if merged and lo<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(merged[-1][1],hi))
        else:merged.append((lo,hi))
    return merged


def _ppm(n,total):
    return (n*1_000_000+total-1)//total


def _segment_diffs(a,b,start,end):
    # Membership is constant per segment; no ROI lookup per changed pixel.
    # Compare byte spans first to skip unchanged bands (including sparse changes).
    if a[start:end]==b[start:end]:return 0,0
    n=md=0
    for i in range(start,end,3):
        da=abs(a[i]-b[i]);db=abs(a[i+1]-b[i+1]);dc=abs(a[i+2]-b[i+2])
        if da or db or dc:
            n+=1
            if da>md:md=da
            if db>md:md=db
            if dc>md:md=dc
    return n,md


def _compare_pixels(a,b,w,h,component,rects):
    changed=inside=outside_component=max_delta=allowed_area=0
    stride=w*3
    for y in range(h):
        spans=_union_for_row(rects,y)
        allowed_area+=sum(hi-lo for lo,hi in spans)
        row_a=a[y*stride:(y+1)*stride];row_b=b[y*stride:(y+1)*stride]
        if row_a==row_b:continue
        component_row=component.y<=y<component.y+component.height
        boundaries={0,w}
        for lo,hi in spans:boundaries.update((lo,hi))
        if component_row:boundaries.update((component.x,component.x+component.width))
        xs=sorted(boundaries);n=0
        for lo,hi in zip(xs,xs[1:]):
            count,delta=_segment_diffs(row_a,row_b,3*lo,3*hi)
            if not count:continue
            changed+=count;max_delta=max(max_delta,delta)
            if not component_row or not component.x<=lo<component.x+component.width:
                outside_component+=count
            while n<len(spans) and lo>=spans[n][1]:n+=1
            if n<len(spans) and spans[n][0]<=lo<spans[n][1]:inside+=count
    outside=changed-inside;total=w*h
    return PixelMetrics(total,component.width*component.height,allowed_area,changed,inside,outside,outside_component,
                        max_delta,_ppm(changed,total),_ppm(outside,total),_ppm(outside_component,total))


def _metrics(v):
    return [v.total_pixels,v.component_area_pixels,v.approved_area_pixels,v.changed_pixels,
            v.changed_inside_approved_pixels,v.changed_outside_approved_pixels,v.changed_outside_component_pixels,
            v.max_channel_delta,v.changed_area_ppm,v.outside_approved_area_ppm,v.outside_component_area_ppm]


def compare(rule:VisualRule,baseline:SelectedScreenshot,candidate:SelectedScreenshot,*,now_ms:int)->VisualResult:
    """Evaluate only exact declared synthetic RGB captures and half-open approved rectangles.

    Unknown is never a pass. Any altered RGB pixel outside explicit union of
    approved rectangles fails, even one channel by 1. The whole image is checked,
    not just the selected component. A fixture allowance never grants real auth.
    """
    why,pdigest=_check_rule(rule)
    if why:return _result(rule,"unknown",why)
    rid=_rule_digest(rule,pdigest)
    if not _num(now_ms):return _result(rule,"unknown","invalid_virtual_clock",rule_sha256=rid,profile_sha256=pdigest)
    for role,item,expected in (("baseline",baseline,rule.baseline_ref),("candidate",candidate,rule.candidate_ref)):
        why=_check_frame(item,expected,role,now_ms,rule.max_candidate_age_ms)
        if why:return _result(rule,"unknown",why,rule_sha256=rid,profile_sha256=pdigest)
    w,h=rule.profile.width_px,rule.profile.height_px
    m=_compare_pixels(baseline.pixels,candidate.pixels,w,h,rule.component_bounds,rule.approved_rects)
    if m.changed_outside_component_pixels:
        status,reason="fail","pixel_changes_outside_component"
    elif m.changed_outside_approved_pixels:
        status,reason="fail","pixel_changes_outside_approved_rectangles"
    elif m.changed_pixels:
        status,reason="pass","pixel_changes_within_approved_rectangles"
    else:
        status,reason="pass","no_pixel_changes"
    e=_digest(["design-contract-visual-evidence-v1",rid,rule.baseline_ref.pixels_sha256,
               rule.candidate_ref.pixels_sha256,pdigest,now_ms,status,reason,_metrics(m)])
    return _result(rule,status,reason,rule_sha256=rid,evidence_sha256=e,profile_sha256=pdigest,
                   baseline_sha256=rule.baseline_ref.pixels_sha256,candidate_sha256=rule.candidate_ref.pixels_sha256,metrics=m)
