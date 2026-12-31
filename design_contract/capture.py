"""Offline capture harness for the fixed original fixture; run with python -m design_contract.capture.
No browser download, no user browser profile, no URL inputs, no sandbox override.
"""
from __future__ import annotations
import argparse
import secrets
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import tempfile
import time
from .capture_fixture import (VIEWPORTS, SCENARIOS, SITE_ID, PROFILE_FIXED, MEASURE_JS, FOCUS_JS,
                              MAX_BATCH_SCREENSHOT_BYTES, canonical, fixture_html, fixture_plan,
                              make_profile, make_receipt, verify_receipt)

def capture(out: Path, browser_bin: str|None) -> None:
    if out.exists():
        raise ValueError("capture output must be a fresh path")
    if not out.parent.is_dir():
        raise ValueError("capture parent directory must already exist")
    from playwright.sync_api import sync_playwright
    start=time.monotonic()
    started_ms=int(time.time()*1000)
    run_id="capture-"+secrets.token_hex(16)
    stage=Path(tempfile.mkdtemp(prefix="synthetic-capture-",dir=out.parent))
    size=0
    captures=[]
    try:
        with sync_playwright() as p:
            executable=Path(browser_bin) if browser_bin else Path(p.chromium.executable_path)
            if not executable.is_file() or not os.access(executable,os.X_OK):
                raise RuntimeError("existing Chromium executable unavailable; no browser download attempted")
            browser=p.chromium.launch(executable_path=str(executable),chromium_sandbox=True,timeout=10000,
                                      headless=True)
            try:
                profile=make_profile(browser_version=browser.version,runner="playwright-"+importlib.metadata.version("playwright"),
                                     platform=platform.system()+"-"+platform.release(),arch=platform.machine())
                for revision in SCENARIOS:
                    for viewport_id,(width,height) in VIEWPORTS.items():
                        if time.monotonic()-start>120:
                            raise RuntimeError("capture deadline exceeded; no partial evidence published")
                        context=browser.new_context(viewport={"width":width,"height":height},device_scale_factor=1,
                            locale="en-US",timezone_id="UTC",color_scheme="light",reduced_motion="reduce",
                            has_touch=False,offline=True,service_workers="block",accept_downloads=False)
                        requests=[]
                        try:
                            context.route("**/*",lambda route: route.abort())
                            page=context.new_page()
                            page.set_default_timeout(3000)
                            page.on("request",lambda r:requests.append(1))
                            page.set_content(fixture_html(revision),wait_until="load",timeout=3000)
                            measured=page.evaluate(MEASURE_JS)
                            rest=page.screenshot(type="png",animations="disabled",timeout=3000)
                            page.keyboard.press("Tab")
                            focus=page.evaluate(FOCUS_JS)
                            marked=page.screenshot(type="png",animations="disabled",timeout=3000)
                            receipt=make_receipt(revision=revision,viewport_id=viewport_id,profile=profile,
                                measurements=measured,focus=focus,rest_png=rest,focus_png=marked,page_requests=len(requests),
                                observation_kind="browser-local",capture_run_id=run_id,capture_started_ms=started_ms,
                                capture_observed_ms=int(time.time()*1000))
                            verify_receipt(receipt,revision=revision,viewport_id=viewport_id,profile=profile,
                                           rest_png=rest,focus_png=marked,capture_run_id=run_id,capture_started_ms=started_ms)
                            size+=len(rest)+len(marked)
                            if size>MAX_BATCH_SCREENSHOT_BYTES:
                                raise RuntimeError("capture screenshot batch budget exceeded")
                            stem=revision+"-"+viewport_id
                            for suffix, data in (("-rest.png",rest),("-keyboard.png",marked),("-receipt.json",canonical(receipt))):
                                (stage/(stem+suffix)).write_bytes(data)
                            captures.append({"revision":revision,"viewport_id":viewport_id,
                                "receipt_sha256":receipt["receipt_sha256"],"stem":stem})
                        finally:
                            context.close()
            finally:
                browser.close()
        summary={"kind":"local-browser-batch","site_id":SITE_ID,"profile":profile,"captures":captures,
                 "capture_run_id":run_id,"capture_started_ms":started_ms,"capture_finished_ms":int(time.time()*1000),
                 "scope":"original fixed synthetic fixtures only; page request counter zero, not host egress proof",
                 "screenshot_bytes":size}
        (stage/"batch.json").write_bytes(canonical(summary))
        if out.exists():
            raise RuntimeError("output path appeared during capture")
        # Parent is an independently owned QA directory. Rename only our fresh stage.
        stage.rename(out)
    except BaseException:
        shutil.rmtree(stage)
        raise

def main(argv=None)->int:
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("plan",help="emit exact non-observed fixture plan, no browser launch")
    run=sub.add_parser("run",help="capture all fixed revisions into a fresh private QA output path")
    run.add_argument("--out",type=Path,required=True)
    run.add_argument("--browser-bin",help="explicit already installed Chromium-compatible executable")
    args=parser.parse_args(argv)
    if args.command=="plan":
        print(json.dumps(fixture_plan(),sort_keys=True,ensure_ascii=True,allow_nan=False));return 0
    try: capture(args.out,args.browser_bin)
    except Exception as e:
        # Deliberately not a browser receipt or success; details safe for fixture QA only.
        first_line=str(e).splitlines()[0][:240]
        print("CAPTURE_UNAVAILABLE:",type(e).__name__,first_line)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
