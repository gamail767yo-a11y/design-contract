"""Compare an independently selected original fixed local browser fixture bundle.

Not a general website/image importer. The independent expected batch SHA and
trusted local capture review are preconditions, not source authentication.
No network, browser launch, site changes or real merge. Decode bounded own
fixture PNGs only when Pillow is already available. Never use self-reported
receipt metadata to infer actual user acceptance.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import argparse
import json
import os
from pathlib import Path
import re
import stat

from .core import ContractError,ViewportSpec
from . import capture_fixture as cap,rules,visual
from .review_demo import _policy_fields,_visual_field,_exact_field,_gate

_SHA=re.compile(r"[0-9a-f]{64}\Z",re.ASCII)
_PX=re.compile(r"(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,3})?px\Z",re.ASCII)

@dataclass(frozen=True,slots=True)
class LocalCapture:
    revision:str
    viewport_id:str
    receipt_sha256:str
    body:dict
    rest_png:bytes
    keyboard_png:bytes


def _read(root,name,limit):
    # Fixed caller-internal fixture filenames only; no enumeration or fallback.
    if type(name) is not str or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,96}",name) or name in (".",".."):
        raise ContractError("invalid_fixture_artifact_name")
    if root.is_symlink() or not root.is_dir():raise ContractError("invalid_selected_fixture_directory")
    path=root/name
    try:
        if path.is_symlink():raise ContractError("linked_fixture_artifact")
        fd=os.open(path,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
        with os.fdopen(fd,"rb") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size>limit:raise ContractError("fixture_artifact_size_limit")
            data=f.read(limit+1)
        if len(data)>limit:raise ContractError("fixture_artifact_size_limit")
        return data
    except OSError as e:raise ContractError("fixture_artifact_unavailable") from e


def _metadata(data):
    def pairs(items):
        out={}
        for k,v in items:
            if k in out:raise ContractError("duplicate_fixture_metadata")
            out[k]=v
        return out
    def reject(_):raise ContractError("invalid_fixture_metadata")
    try:
        result=json.loads(data,object_pairs_hook=pairs,parse_constant=reject)
    except (ValueError,UnicodeError,RecursionError) as e:raise ContractError("invalid_fixture_metadata") from e
    if type(result) is not dict:raise ContractError("invalid_fixture_metadata")
    return result


def load_selected_fixture_bundle(root:Path,expected_batch_sha256:str):
    """Verify exact full fixed batch and every receipt/PNG SHA before use.

    expected_batch_sha256 MUST be from the independently selected own fixture,
    not an untrusted reporter. This only proves bytes match that selection.
    """
    if type(expected_batch_sha256) is not str or not _SHA.fullmatch(expected_batch_sha256):
        raise ContractError("invalid_expected_fixture_batch_digest")
    root=Path(root)
    data=_read(root,"batch.json",65536)
    if sha256(data).hexdigest()!=expected_batch_sha256:raise ContractError("fixture_batch_digest_mismatch")
    batch=_metadata(data)
    if (set(batch)!={"kind","site_id","profile","capture_run_id","capture_started_ms",
                     "capture_finished_ms","captures","screenshot_bytes","scope"} or
        batch["kind"]!="local-browser-batch" or batch["site_id"]!=cap.SITE_ID or
        batch["scope"]!="original fixed synthetic fixtures only; page request counter zero, not host egress proof"):
        raise ContractError("fixture_batch_scope_mismatch")
    try:cap.verify_profile(batch["profile"])
    except (ValueError,TypeError,KeyError) as e:raise ContractError("fixture_profile_mismatch") from e
    start,end=batch["capture_started_ms"],batch["capture_finished_ms"]
    if (type(start) is not int or type(end) is not int or not 1<=start<=end<=min(2**53-1,start+cap.MAX_CAPTURE_INTERVAL_MS)
        or type(batch["capture_run_id"]) is not str or not cap.RUN_ID_RE.fullmatch(batch["capture_run_id"])):
        raise ContractError("fixture_batch_time_scope_mismatch")
    expected=[(revision,vp) for revision in cap.SCENARIOS for vp in cap.VIEWPORTS]
    rows=batch["captures"]
    if type(rows) is not list or len(rows)!=len(expected):raise ContractError("incomplete_fixture_batch")
    captures={};total=0;previous=start
    for row,(revision,vp) in zip(rows,expected):
        stem=revision+"-"+vp
        if (type(row) is not dict or set(row)!={"revision","viewport_id","receipt_sha256","stem"} or
            (row["revision"],row["viewport_id"],row["stem"])!=(revision,vp,stem) or
            type(row["receipt_sha256"]) is not str or not _SHA.fullmatch(row["receipt_sha256"])):
            raise ContractError("fixture_batch_inventory_mismatch")
        receipt=_metadata(_read(root,stem+"-receipt.json",65536))
        if receipt.get("receipt_sha256")!=row["receipt_sha256"]:raise ContractError("fixture_batch_receipt_mismatch")
        rest=_read(root,stem+"-rest.png",cap.MAX_SCREENSHOT_BYTES)
        keyboard=_read(root,stem+"-keyboard.png",cap.MAX_SCREENSHOT_BYTES)
        total+=len(rest)+len(keyboard)
        if total>cap.MAX_BATCH_SCREENSHOT_BYTES:raise ContractError("fixture_batch_size_limit")
        try:
            body=cap.verify_receipt(receipt,revision=revision,viewport_id=vp,profile=batch["profile"],
                    rest_png=rest,focus_png=keyboard,capture_run_id=batch["capture_run_id"],capture_started_ms=start)
        except (ValueError,TypeError,KeyError) as e:raise ContractError("fixture_receipt_integrity_mismatch") from e
        observed=body["capture_observed_ms"]
        if not previous<=observed<=end:raise ContractError("fixture_batch_capture_order_mismatch")
        previous=observed
        captures[(revision,vp)]=LocalCapture(revision,vp,row["receipt_sha256"],body,rest,keyboard)
    if type(batch["screenshot_bytes"]) is not int or batch["screenshot_bytes"]!=total:
        raise ContractError("fixture_batch_byte_count_mismatch")
    return batch,captures


def _decode_own_png(data,metadata,width,height):
    """Decode only exact verified own fixture PNG, bounded expected dimensions."""
    if (type(data) is not bytes or type(metadata) is not dict or
        cap.screenshot_metadata(data,width=width,height=height)!=metadata or
        (width,height) not in cap.VIEWPORTS.values() or width*height>1_500_000):
        raise ContractError("fixture_image_selection_mismatch")
    try:
        from PIL import Image
    except ImportError as e:raise ContractError("fixture_png_decoder_unavailable") from e
    try:
        with Image.open(BytesIO(data)) as img:
            if img.format!="PNG" or img.size!=(width,height) or getattr(img,"n_frames",1)!=1 or img.mode not in ("RGB","RGBA"):
                raise ContractError("unsupported_fixture_png_mode")
            img.load()
            if img.mode=="RGBA":
                if img.getchannel("A").getextrema()!=(255,255):raise ContractError("unsupported_fixture_alpha")
                img=img.convert("RGB")
            result=img.tobytes()
    except (OSError,ValueError) as e:raise ContractError("fixture_png_decode_failed") from e
    if len(result)!=width*height*3:raise ContractError("fixture_rgb_size_mismatch")
    return result


def _components(capture):
    return {c["component_id"]:c for c in capture.body["measurements"]["components"]}


def _focus(capture):
    x=capture.body["focus"]
    width=x["outline_width"]
    if type(width) is not str or not _PX.fullmatch(width):raise ContractError("unknown_fixture_focus_width")
    return bool(x["keyboard_focused"] and x["focus_visible"] and x["outline_style"] not in ("none","hidden")
                and float(width[:-2])>0)


def _cta_roi(base,width,height):
    """Approved fixture region is button bounding rectangle, not a general mask."""
    r=_components(base)["primary-cta"]["rect"]
    l=r["x_milli"]//1000;t=r["y_milli"]//1000
    right=(r["x_milli"]+r["width_milli"]+999)//1000
    bottom=(r["y_milli"]+r["height_milli"]+999)//1000
    if not (0<=l<right<=width and 0<=t<bottom<=height):
        raise ContractError("fixture_cta_roi_not_visible")
    return visual.Rect(l,t,right-l,bottom-t)


def review(root,expected_batch_sha256,revision,*,alias_key=None):
    """Read verified selected synthetic browser captures; no real site claim."""
    if type(revision) is not str or revision not in cap.SCENARIOS or revision=="base":
        raise ContractError("invalid_fixture_candidate_revision")
    batch,captures=load_selected_fixture_bundle(root,expected_batch_sha256)
    profile_id="profile-sha256-"+batch["profile"]["profile_sha256"]
    viewports=tuple(ViewportSpec(v,w,h) for v,(w,h) in cap.VIEWPORTS.items())
    rows=[];pixel_metrics=[]
    for v in viewports:
        vp=v.viewport_id;w=v.width_px;h=v.height_px
        base,cand=captures[("base",vp)],captures[(revision,vp)]
        if cand.body["capture_observed_ms"]<base.body["capture_observed_ms"]:
            raise ContractError("fixture_candidate_precedes_baseline")
        old_capture=base.receipt_sha256;new_capture=cand.receipt_sha256
        old_components,new_components=_components(base),_components(cand)
        for k,a in sorted(old_components.items()):
            b=new_components[k]
            def tokens(x):
                comp=x["computed"]
                out={"token.color":comp["color"],"token.background_color":comp["background_color"],
                        "token.font_size":comp["font_size"],"token.font_weight":comp["font_weight"],
                        "token.radius":comp["border_radius"]}
                # The known fixed fixture CTA is a <button>. This does not
                # establish arbitrary-site accessibility tree roles.
                if k=="primary-cta":out["semantic.role"]="button"
                return out
            old=tokens(a);new=tokens(b)
            if k=="primary-cta":
                old["semantic.focus_visible"]=_focus(base);new["semantic.focus_visible"]=_focus(cand)
            ctx=rules.Context(cap.SITE_ID,"base",revision,vp,k)
            rows.extend(_policy_fields(ctx,old,new,{},old_capture,new_capture))
            for attr,field,rule in (("text","semantic.text","rule.exact_text"),("tag","semantic.tag","rule.exact_tag"),
                    ("visible","layout.visible","rule.exact_layout"),("rect","layout.rect","rule.exact_layout"),
                    ("intersects_viewport","layout.intersects_viewport","rule.exact_layout"),
                    ("fully_in_viewport","layout.fully_in_viewport","rule.exact_layout")):
                desired="Open your workspace" if revision=="approved-cta" and k=="primary-cta" and attr=="text" else a[attr]
                rows.append(_exact_field(vp,k,field,rule,a[attr],b[attr],desired,old_capture,new_capture))
            rows.append(_exact_field(vp,k,"layout.display","rule.exact_layout",a["computed"]["display"],b["computed"]["display"],
                a["computed"]["display"],old_capture,new_capture))
        for field,x in base.body["measurements"]["document"].items():
            y=cand.body["measurements"]["document"][field]
            rows.append(_exact_field(vp,"document","layout."+field,"rule.exact_layout",x,y,x,old_capture,new_capture))
        for key in ("keyboard_focused","focus_visible","outline_style","outline_width","outline_color","outline_offset","first_tab_target","scroll_x","scroll_y"):
            a=base.body["focus"][key];b=cand.body["focus"][key]
            rows.append(_exact_field(vp,"primary-cta","keyboard."+key,"rule.exact_keyboard",a,b,a,old_capture,new_capture))
        roi=_cta_roi(base,w,h) if revision=="approved-cta" else None
        # All candidate changes must remain inside explicit CTA ROI for the
        # intended revision; all other candidates have no intended pixel delta.
        for variant in ("rest","keyboard"):
            a=getattr(base,variant+"_png");b=getattr(cand,variant+"_png")
            old=_decode_own_png(a,base.body["screenshots"][variant],w,h)
            new=_decode_own_png(b,cand.body["screenshots"][variant],w,h)
            p=visual.CaptureProfile(vp,w,h,profile_id+"-"+variant)
            ctx=rules.Context(cap.SITE_ID,"base",revision,vp,"visual-"+variant)
            row,metric=_visual_field(ctx,p,old,new,roi,old_capture,new_capture,variant=variant,require_change=revision=="approved-cta")
            rows.append(row);pixel_metrics.append(metric)
    report=_gate(cap.SITE_ID,"base",revision,profile_id,viewports,tuple(rows),alias_key=alias_key)
    return report,{"mode":"offline_fixture","selected_local_capture_bundle":True,"actual_site_verified":False,
        "source_authenticated":False,"authorized":False,"promoted":False,"visual":pixel_metrics}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle",type=Path,required=True)
    p.add_argument("--expected-batch-sha256",required=True)
    p.add_argument("--revision",choices=tuple(k for k in cap.SCENARIOS if k!="base"),default="approved-cta")
    p.add_argument("--metrics",action="store_true")
    args=p.parse_args(argv)
    try:
        r,m=review(args.bundle,args.expected_batch_sha256,args.revision)
    except ContractError as e:
        # Fixed reason only, no local paths, screenshot bytes or raw IDs.
        print(json.dumps({"mode":"offline_fixture","outcome":"unknown","reason":str(e),
                          "authorized":False,"promoted":False},sort_keys=True))
        return 2
    print(json.dumps(m if args.metrics else r,sort_keys=True,indent=2));return 0

if __name__=="__main__":raise SystemExit(main())
