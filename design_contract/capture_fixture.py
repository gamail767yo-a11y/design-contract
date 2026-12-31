"""Small, original, synthetic UI fixture and exact capture evidence contract.

No network, user site, arbitrary HTML input or provider execution.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re
import struct
from typing import Any

SITE_ID = "northwind-fixture"
VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844)}
COMPONENTS = ("page", "header", "hero", "headline", "primary-cta", "summary-card", "details-card")
SCENARIOS = {
    "base": ("baseline", "", "Review your workspace"),
    "approved-cta": ("intentional CTA text change only", "", "Open your workspace"),
    "overflow": ("mobile horizontal overflow", "@media(max-width:600px){.hero{min-width:660px}}", "Review your workspace"),
    "hidden-cta": ("mobile primary action hidden", "@media(max-width:600px){.primary{display:none}}", "Review your workspace"),
    "brand-drift": ("primary brand color changed", ".primary{background:#782f98}", "Review your workspace"),
    "focus-loss": ("keyboard focus ring removed", ".primary:focus-visible{outline:none;outline-offset:0}", "Review your workspace"),
    "layout-drift": ("protected summary card moved", ".summary{transform:translateY(50px)}", "Review your workspace"),
}
CSS = """
:root{font-family:Arial,sans-serif;color:#172c37;background:#f1f4f1;
  color-scheme:light}
*{box-sizing:border-box}
body{margin:0}
.shell{max-width:1056px;margin:0 auto;padding:30px 30px 54px}
.header{display:flex;align-items:center;justify-content:space-between;
  padding:13px 0 28px;border-bottom:1px solid #c4d2ce;gap:16px}
.mark{font-size:19px;font-weight:700;letter-spacing:-.5px}
.kicker{color:#42665e;font-size:12px;font-weight:700;letter-spacing:1.8px;text-transform:uppercase}
.hero{display:grid;grid-template-columns:1.25fr .75fr;gap:32px;
  padding:48px 0;align-items:center}
h1{max-width:595px;margin:14px 0;font-size:48px;line-height:1.08;letter-spacing:-2px}
p{line-height:1.55;color:#3f5a59}
.primary{background:#175747;color:#fff;border:0;border-radius:9px;
  width:260px;max-width:100%;height:48px;padding:12px 18px;font:700 15px Arial,sans-serif;
  text-align:center;cursor:pointer;margin-top:14px}
.primary:focus-visible{outline:3px solid #0c3a75;outline-offset:4px}
.card{padding:25px;border-radius:16px;background:#fff;border:1px solid #c8d5ce}
.summary{min-height:238px;background:#e3ece4}
.number{font-weight:700;font-size:55px;letter-spacing:-3px;margin:12px 0}
.small{font-size:13px}
.status{display:flex;gap:14px;align-items:center}
.dot{height:9px;width:9px;flex:none;border-radius:50%;background:#175747}
.details{margin-top:3px;min-height:94px}
.details h2{font-size:19px;margin:0 0 7px}
.details p{margin:0}
@media(max-width:600px){.shell{padding:18px 20px 40px}.header{padding:10px 0 20px}
  .hero{display:grid;grid-template-columns:1fr;gap:27px;padding:30px 0}
  h1{font-size:36px;letter-spacing:-1px;line-height:1.12}
  .summary{min-height:192px}.card{padding:20px}.number{font-size:44px}}
"""
PROFILE_FIXED = {
    "color_scheme": "light",
    "locale": "en-US",
    "timezone_id": "UTC",
    "reduced_motion": "reduce",
    "device_scale_factor": 1,
    "touch_emulation": False,
    "capture_scope": "viewport",
    "font_family": "Arial,sans-serif",
    "viewports": {name: {"width": w, "height": h} for name, (w, h) in VIEWPORTS.items()},
}
# Browser JS only measures this fixed fixture. It never loads a URL or accesses files.
MEASURE_JS = """() => {
 const ids = ["page","header","hero","headline","primary-cta","summary-card","details-card"];
 const mm = x => Math.round(x * 1000);
 const rect = e => {const r=e.getBoundingClientRect();return {
 x_milli:mm(r.x),y_milli:mm(r.y),width_milli:mm(r.width),height_milli:mm(r.height)}};
 const visible = e => {
  if (!e.getClientRects().length) return false;
  for (let n=e;n;n=n.parentElement) {const c=getComputedStyle(n);
   if(c.display==="none"||c.visibility!=="visible"||Number(c.opacity)===0) return false;}
  return true;
 };
 return {document:{viewport_width:innerWidth,viewport_height:innerHeight,
  scroll_width:document.documentElement.scrollWidth,scroll_height:document.documentElement.scrollHeight,
  scroll_x:scrollX,scroll_y:scrollY},
  components:ids.map(id=>{
   const e=document.querySelector('[data-capture-id="'+id+'"]');
   if(!e) throw Error("missing fixed fixture component");
   const c=getComputedStyle(e), r=e.getBoundingClientRect(), v=visible(e);
   const localText=id==="primary-cta"||id==="headline" ? e.textContent.trim() : "";
   return {component_id:id,text:localText,tag:e.tagName.toLowerCase(),visible:v,rect:rect(e),
    intersects_viewport:v&&r.right>0&&r.bottom>0&&r.left<innerWidth&&r.top<innerHeight,
    fully_in_viewport:v&&r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight,
    computed:{color:c.color,background_color:c.backgroundColor,font_size:c.fontSize,
      font_weight:c.fontWeight,border_radius:c.borderRadius,display:c.display}};
  })};
}"""
FOCUS_JS = """() => {
 const e=document.querySelector('[data-capture-id="primary-cta"]');
 if(!e) throw Error("missing fixed CTA");
 const c=getComputedStyle(e);
 return {component_id:"primary-cta",first_tab_target:document.activeElement&&
   document.activeElement.getAttribute('data-capture-id'),
   keyboard_focused:document.activeElement===e,focus_visible:e.matches(':focus-visible'),
   outline_style:c.outlineStyle,outline_width:c.outlineWidth,outline_color:c.outlineColor,
   outline_offset:c.outlineOffset,scroll_x:scrollX,scroll_y:scrollY};
}"""
SHA256_RE = re.compile(r"[0-9a-f]{64}")
CAPTURE_ID_RE = re.compile(r"profile-[0-9a-f]{32}")
RUN_ID_RE = re.compile(r"capture-[0-9a-f]{32}")
MAX_CAPTURE_INTERVAL_MS = 180_000
MAX_SCREENSHOT_BYTES = 4 * 1024 * 1024
MAX_BATCH_SCREENSHOT_BYTES = 64 * 1024 * 1024


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fixture_html(revision: str) -> str:
    if revision not in SCENARIOS:
        raise ValueError("unknown fixed fixture revision")
    _, override, label = SCENARIOS[revision]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>Northwind Review | Synthetic Fixture</title><style>{CSS}{override}</style></head>
<body><main class="shell" data-capture-id="page">
<header class="header" data-capture-id="header"><div class="mark">NORTHWIND / REVIEW</div>
<span class="kicker">Workspace overview</span></header>
<section class="hero" data-capture-id="hero"><div><div class="kicker">Your morning review</div>
<h1 data-capture-id="headline">Make the next move clear.</h1>
<p>Start with the decisions that matter, and review work at your own pace.</p>
<button type="button" class="primary" data-capture-id="primary-cta">{label}</button></div>
<aside class="card summary" data-capture-id="summary-card"><div class="kicker">Ready for review</div>
<div class="number">03</div><p class="small">Changes collected in a single place.</p>
<div class="status"><span class="dot"></span><span>All reviews are local examples.</span></div></aside></section>
<section class="card details" data-capture-id="details-card"><h2>What's changed</h2>
<p>A clear record of completed tasks and the next decision.</p></section>
</main></body></html>"""


def fixture_plan() -> dict[str, Any]:
    return {"kind": "fixture-plan-not-observed", "site_id": SITE_ID, "profile": deepcopy(PROFILE_FIXED),
            "measure_js": MEASURE_JS, "focus_js": FOCUS_JS,
            "revisions": [{"revision": r, "purpose": purpose, "source_sha256": sha(fixture_html(r).encode()),
                           "html": fixture_html(r)} for r, (purpose, _, _) in SCENARIOS.items()]}


def make_profile(*, browser_version: str, runner: str, platform: str, arch: str) -> dict[str, Any]:
    details = {"browser_version": browser_version, "runner": runner, "platform": platform, "arch": arch}
    if any(type(v) is not str or not 1 <= len(v) <= 150 or any(ord(c)<32 for c in v) for v in details.values()):
        raise ValueError("invalid runtime fingerprint")
    body = {"fixed": deepcopy(PROFILE_FIXED), "runtime": details}
    digest = sha(canonical(body))
    return {"profile_id": "profile-" + digest[:32], "profile_sha256": digest, "body": body}


def verify_profile(profile: dict[str, Any]) -> None:
    if type(profile) is not dict or set(profile) != {"profile_id", "profile_sha256", "body"}:
        raise ValueError("invalid profile")
    body = profile["body"]
    if type(body) is not dict or set(body) != {"fixed","runtime"} or body["fixed"] != PROFILE_FIXED or canonical(body["fixed"]) != canonical(PROFILE_FIXED):
        raise ValueError("profile does not match fixed capture settings")
    if type(body["runtime"]) is not dict or set(body["runtime"]) != {"browser_version","runner","platform","arch"}:
        raise ValueError("invalid runtime fingerprint fields")
    rebuilt=make_profile(**body["runtime"])
    if rebuilt != profile or canonical(rebuilt) != canonical(profile):
        raise ValueError("profile hash mismatch")


def screenshot_metadata(data: bytes, *, width: int, height: int) -> dict[str, Any]:
    # Header identity + bounded size only; not a PNG safety decoder.
    if (type(data) is not bytes or not 33 <= len(data) <= MAX_SCREENSHOT_BYTES or
        data[:8] != b"\x89PNG\r\n\x1a\n" or data[8:16] != b"\x00\x00\x00\x0dIHDR"):
        raise ValueError("invalid or oversized screenshot header")
    got_width, got_height = struct.unpack(">II",data[16:24])
    if (got_width,got_height) != (width,height):
        raise ValueError("screenshot viewport mismatch")
    return {"media_type":"image/png","width":width,"height":height,"size_bytes":len(data),"sha256":sha(data)}


def _int(v: Any, lo: int, hi: int) -> bool:
    return type(v) is int and lo <= v <= hi


def _text(v: Any, *, max_len: int = 128) -> bool:
    return type(v) is str and len(v)<=max_len and all(ord(c)>=32 for c in v)


def validate_measurements(viewport_id: str, measurements: dict[str, Any], focus: dict[str, Any]) -> None:
    if viewport_id not in VIEWPORTS:
        raise ValueError("unknown viewport")
    width,height=VIEWPORTS[viewport_id]
    if type(measurements) is not dict or set(measurements)!={"document","components"}:
        raise ValueError("missing measurement")
    doc=measurements["document"]
    if type(doc) is not dict or set(doc)!={"viewport_width","viewport_height","scroll_width","scroll_height","scroll_x","scroll_y"}:
        raise ValueError("missing document dimensions")
    if doc["viewport_width"]!=width or doc["viewport_height"]!=height or not all(_int(v,0,20000) for v in doc.values()):
        raise ValueError("document viewport or dimensions mismatch")
    if doc["scroll_x"]!=0 or doc["scroll_y"]!=0 or doc["scroll_width"]<width or doc["scroll_height"]<height:
        raise ValueError("rest capture must start at viewport origin")
    comps=measurements["components"]
    if type(comps) is not list or len(comps)!=len(COMPONENTS):
        raise ValueError("incomplete fixed components")
    for c,expected in zip(comps,COMPONENTS):
        if type(c) is not dict or set(c)!={"component_id","text","tag","visible","rect","intersects_viewport","fully_in_viewport","computed"} or c["component_id"]!=expected:
            raise ValueError("unexpected component identity")
        if not _text(c["text"],max_len=512) or not _text(c["tag"],max_len=24):
            raise ValueError("invalid component text or tag")
        if any(type(c[n]) is not bool for n in ("visible","intersects_viewport","fully_in_viewport")):
            raise ValueError("visibility must be explicitly observed")
        if (c["fully_in_viewport"] and not c["intersects_viewport"]) or (c["intersects_viewport"] and not c["visible"]):
            raise ValueError("inconsistent visibility")
        r=c["rect"]
        if type(r) is not dict or set(r)!={"x_milli","y_milli","width_milli","height_milli"} or not all(_int(v,-20000000,20000000) for v in r.values()) or r["width_milli"]<0 or r["height_milli"]<0:
            raise ValueError("invalid bounded rectangle")
        expected_tags = {"page":"main","header":"header","hero":"section","headline":"h1",
                         "primary-cta":"button","summary-card":"aside","details-card":"section"}
        if c["tag"] != expected_tags[expected]:
            raise ValueError("unexpected fixed DOM tag")
        computed=c["computed"]
        if type(computed) is not dict or set(computed)!={"color","background_color","font_size","font_weight","border_radius","display"} or not all(_text(v) and v for v in computed.values()):
            raise ValueError("missing computed styles")
    if type(focus) is not dict or set(focus)!={"component_id","first_tab_target","keyboard_focused","focus_visible","outline_style","outline_width","outline_color","outline_offset","scroll_x","scroll_y"}:
        raise ValueError("missing keyboard focus witness")
    if (focus["component_id"]!="primary-cta" or focus["first_tab_target"] not in (None,"primary-cta") or
        type(focus["keyboard_focused"]) is not bool or type(focus["focus_visible"]) is not bool or
        focus["keyboard_focused"] != (focus["first_tab_target"]=="primary-cta") or
        (focus["focus_visible"] and not focus["keyboard_focused"]) or
        not all(_text(focus[n]) and focus[n] for n in ("outline_style","outline_width","outline_color","outline_offset")) or
        not all(_int(focus[n],0,20000) for n in ("scroll_x","scroll_y"))):
        raise ValueError("inconsistent/invalid keyboard focus witness")


def make_receipt(*, revision: str, viewport_id: str, profile: dict[str, Any], measurements: dict[str, Any],
                 focus: dict[str, Any], rest_png: bytes, focus_png: bytes, page_requests: int,
                 observation_kind: str, capture_run_id: str, capture_started_ms: int,
                 capture_observed_ms: int) -> dict[str, Any]:
    """Seal exact bounded evidence. Digest consistency is NOT proof of a trusted observer.
    Synthetic unit tests must label their data 'synthetic-test-only'.
    """
    verify_profile(profile)
    if revision not in SCENARIOS or viewport_id not in VIEWPORTS:
        raise ValueError("unknown fixture/revision")
    if observation_kind not in ("browser-local","synthetic-test-only") or type(page_requests) is not int or page_requests != 0:
        raise ValueError("network or observation policy mismatch")
    if (type(capture_run_id) is not str or not RUN_ID_RE.fullmatch(capture_run_id) or
        not _int(capture_started_ms,1,2**53-1) or not _int(capture_observed_ms,capture_started_ms,
          min(2**53-1,capture_started_ms+MAX_CAPTURE_INTERVAL_MS))):
        raise ValueError("capture run identity/time invalid")
    validate_measurements(viewport_id,measurements,focus)
    width,height=VIEWPORTS[viewport_id]
    body = {"schema":"design-contract.capture.v1","kind":observation_kind,"site_id":SITE_ID,
            "revision":revision,"viewport_id":viewport_id,"capture_profile_id":profile["profile_id"],
            "profile_sha256":profile["profile_sha256"],"source_sha256":sha(fixture_html(revision).encode()),
            "capture_run_id":capture_run_id,"capture_started_ms":capture_started_ms,"capture_observed_ms":capture_observed_ms,
            "page_requests":page_requests, "measurements":measurements,"focus":focus,
            "screenshots":{"rest":screenshot_metadata(rest_png,width=width,height=height),
                           "keyboard":screenshot_metadata(focus_png,width=width,height=height)}}
    return {"body":body,"receipt_sha256":sha(canonical(body))}


def verify_receipt(receipt: dict[str, Any], *, revision: str, viewport_id: str, profile: dict[str, Any],
                   rest_png: bytes, focus_png: bytes, capture_run_id: str, capture_started_ms: int,
                   require_observed: bool = True) -> dict[str, Any]:
    if type(receipt) is not dict or set(receipt)!={"body","receipt_sha256"} or type(receipt["body"]) is not dict:
        raise ValueError("invalid receipt")
    b=receipt["body"]
    if require_observed and b.get("kind")!="browser-local":
        raise ValueError("synthetic or missing evidence cannot satisfy observed capture")
    try:
        rebuilt=make_receipt(revision=revision,viewport_id=viewport_id,profile=profile,
            measurements=b["measurements"],focus=b["focus"],rest_png=rest_png,focus_png=focus_png,
            page_requests=b["page_requests"],observation_kind=b["kind"],capture_run_id=capture_run_id,
            capture_started_ms=capture_started_ms,capture_observed_ms=b["capture_observed_ms"])
    except (TypeError,KeyError,ValueError) as e:
        raise ValueError("invalid observation") from e
    if receipt != rebuilt or canonical(receipt) != canonical(rebuilt):
        raise ValueError("capture integrity or exact scope mismatch")
    return b


def field_payloads(receipt: dict[str, Any], *, revision: str, viewport_id: str, profile: dict[str,Any],
                   rest_png: bytes, focus_png: bytes, capture_run_id: str, capture_started_ms: int) -> list[tuple[str,str,str,Any]]:
    """Verify witness before creating core FieldKey + bounded JSON payload.
    The caller chooses the reviewed rule_id; this does not grant a PASS.
    """
    receipt_body=verify_receipt(receipt, revision=revision, viewport_id=viewport_id,profile=profile,
                                rest_png=rest_png,focus_png=focus_png,capture_run_id=capture_run_id,
                                capture_started_ms=capture_started_ms,require_observed=True)
    vp=receipt_body["viewport_id"]
    validate_measurements(vp,receipt_body["measurements"],receipt_body["focus"])
    out=[]
    for k,v in receipt_body["measurements"]["document"].items():
        out.append((vp,"document",k.replace("_","-"),v))
    for c in receipt_body["measurements"]["components"]:
        component=c["component_id"]
        for k in ("text","tag","visible","rect","intersects_viewport","fully_in_viewport"):
            out.append((vp,component,k.replace("_","-"),c[k]))
        for k,v in c["computed"].items(): out.append((vp,component,k.replace("_","-"),v))
    for k,v in receipt_body["focus"].items():
        if k!="component_id": out.append((vp,"primary-cta",("keyboard-"+k).replace("_","-"),v))
    return out
