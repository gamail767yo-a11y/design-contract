"""Seal only the output of the independently run pinned local CDP synthetic fixture.
Does not authenticate an untrusted runner or decode arbitrary user images.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import tempfile
from typing import Any
from .capture_fixture import (SITE_ID,SCENARIOS,VIEWPORTS,MAX_SCREENSHOT_BYTES,MAX_BATCH_SCREENSHOT_BYTES,
                               MAX_CAPTURE_INTERVAL_MS,canonical,sha,fixture_html,make_profile,make_receipt,
                               verify_receipt,RUN_ID_RE)
PLAN_SHA="30d6852ce3f0eccf6642c34b0a2c9bb326f01cac367b31c11584d8cc0422a623"
def _read(path:Path,limit:int)->bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size>limit:
        raise ValueError("missing, oversized or linked fixed capture artifact")
    with path.open("rb") as f:
        data=f.read(limit+1)
    if len(data)>limit:raise ValueError("bounded capture exceeded")
    return data
def _json(path:Path)->dict[str,Any]:
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError("duplicate JSON metadata key")
            d[k]=v
        return d
    v=json.loads(_read(path,65536),object_pairs_hook=pairs,
                 parse_constant=lambda _:(_ for _ in ()).throw(ValueError("nonfinite JSON")))
    if type(v) is not dict:raise ValueError("invalid raw capture metadata")
    return v
def seal(raw:Path,out:Path)->None:
    if raw.is_symlink() or not raw.is_dir() or out.exists() or not out.parent.is_dir():
        raise ValueError("raw capture directory or fresh output path invalid")
    batch=_json(raw/"batch-raw.json")
    if (set(batch)!={"kind","site_id","plan_sha256","capture_run_id","capture_started_ms","capture_finished_ms",
                    "runtime","captures","screenshot_bytes"} or batch["kind"]!="local-cdp-raw" or
        batch["site_id"]!=SITE_ID or batch["plan_sha256"]!=PLAN_SHA or type(batch["captures"]) is not int or
        batch["captures"]!=len(SCENARIOS)*len(VIEWPORTS)):
        raise ValueError("raw batch exact fixture plan mismatch")
    run_id,start,end=batch["capture_run_id"],batch["capture_started_ms"],batch["capture_finished_ms"]
    if (type(run_id) is not str or not RUN_ID_RE.fullmatch(run_id) or type(start) is not int or
        type(end) is not int or not 1<=start<=end<=min(2**53-1,start+MAX_CAPTURE_INTERVAL_MS)):
        raise ValueError("invalid raw capture time/run")
    runtime=batch["runtime"]
    if (type(runtime) is not dict or set(runtime)!={"browser_version","runner","platform","arch"} or
        any(type(v) is not str for v in runtime.values()) or not runtime["runner"].startswith("node-cdp-") or
        not runtime["platform"].startswith("Darwin-") or runtime["arch"] not in ("arm64","x64") or
        not runtime["browser_version"].startswith(("Chrome/","HeadlessChrome/"))):
        raise ValueError("raw runtime is not expected Mac Chrome fixture")
    profile=make_profile(**runtime)
    stage=Path(tempfile.mkdtemp(prefix="sealed-fixture-",dir=out.parent))
    rows=[];total=0
    try:
        for revision in SCENARIOS:
            for vp in VIEWPORTS:
                stem=revision+"-"+vp
                r=_json(raw/(stem+"-raw.json"))
                if (set(r)!={"kind","site_id","revision","viewport_id","capture_run_id","capture_started_ms",
                            "capture_observed_ms","source_sha256","page_requests","measurements","focus"} or
                    r["kind"]!="local-cdp-observation" or r["site_id"]!=SITE_ID or r["revision"]!=revision or
                    r["viewport_id"]!=vp or r["capture_run_id"]!=run_id or type(r["capture_started_ms"]) is not int or r["capture_started_ms"]!=start or
                    r["source_sha256"]!=sha(fixture_html(revision).encode()) or
                    type(r["capture_observed_ms"]) is not int or not start<=r["capture_observed_ms"]<=end):
                    raise ValueError("raw observation exact scope/run/source mismatch")
                rest=_read(raw/(stem+"-rest.png"),MAX_SCREENSHOT_BYTES)
                focus=_read(raw/(stem+"-keyboard.png"),MAX_SCREENSHOT_BYTES)
                total+=len(rest)+len(focus)
                if total>MAX_BATCH_SCREENSHOT_BYTES:raise ValueError("screenshot batch budget exceeded")
                receipt=make_receipt(revision=revision,viewport_id=vp,profile=profile,measurements=r["measurements"],
                    focus=r["focus"],rest_png=rest,focus_png=focus,page_requests=r["page_requests"],
                    observation_kind="browser-local",capture_run_id=run_id,capture_started_ms=start,
                    capture_observed_ms=r["capture_observed_ms"])
                verify_receipt(receipt,revision=revision,viewport_id=vp,profile=profile,rest_png=rest,
                    focus_png=focus,capture_run_id=run_id,capture_started_ms=start)
                for suffix,blob in (("-rest.png",rest),("-keyboard.png",focus),("-receipt.json",canonical(receipt))):
                    (stage/(stem+suffix)).write_bytes(blob)
                rows.append({"revision":revision,"viewport_id":vp,"receipt_sha256":receipt["receipt_sha256"],"stem":stem})
        if type(batch["screenshot_bytes"]) is not int or batch["screenshot_bytes"]!=total:
            raise ValueError("raw batch screenshot byte accounting mismatch")
        summary={"kind":"local-browser-batch","site_id":SITE_ID,"profile":profile,"capture_run_id":run_id,
            "capture_started_ms":start,"capture_finished_ms":end,"captures":rows,"screenshot_bytes":total,
            "scope":"original fixed synthetic fixtures only; page request counter zero, not host egress proof"}
        (stage/"batch.json").write_bytes(canonical(summary))
        if out.exists():raise ValueError("output appeared")
        stage.rename(out)
    except BaseException:
        shutil.rmtree(stage)
        raise

def main(argv=None)->int:
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("raw",type=Path);p.add_argument("out",type=Path)
    args=p.parse_args(argv)
    try:seal(args.raw,args.out)
    except (ValueError,OSError,TypeError,KeyError) as e:
        print("SEAL_UNAVAILABLE:",str(e).splitlines()[0][:240]);return 2
    print("SEALED_LOCAL_CAPTURE",args.out.name);return 0
if __name__=="__main__":raise SystemExit(main())
