"""Pin-bound visual review of the released fixed Northwind synthetic capture.

Only the independently recorded v0.1 fixture batch is accepted. Images are
bounded decoded RGB, re-encoded without ancillary metadata. This comparison
is historical local fixture evidence, never a live/current site assertion,
source authentication, owner approval or permission to promote a revision.
"""
from __future__ import annotations
import argparse, base64, hashlib, hmac, json, secrets, struct, sys, zlib
from pathlib import Path
from . import capture_fixture as cap, visual
from .capture_review import load_selected_fixture_bundle, _decode_own_png, _cta_roi, review
from .core import ContractError
from .audit import normalize_report

PINNED_BATCH_SHA256='e026b15a6b3be69f5088907052ca71fd67621856367628127c7e7fc9a9ff0f84'
STATIC=Path(__file__).with_name('static')
SCHEMA='design-contract.visual-review.v0.2'
REVISIONS={
 'approved-cta':'Intended CTA text edit', 'overflow':'Mobile overflow regression',
 'hidden-cta':'Hidden mobile action', 'brand-drift':'Protected brand color drift',
 'focus-loss':'Keyboard focus regression', 'layout-drift':'Protected layout drift',
}
VIEWPORTS={'desktop':'Desktop · 1440 × 900','mobile':'Mobile · 390 × 844'}
VARIANTS={'rest':'At rest','keyboard':'Keyboard focus'}
MAX_PIXELS=1_500_000
MAX_PNG_OUTPUT=MAX_PIXELS*3+65536
MAX_AGE_MS=cap.MAX_CAPTURE_INTERVAL_MS
PALE=(68,82,92);PERMITTED=(50,201,183);PROTECTED=(229,73,112)


def _require(ok,code):
    if not ok:raise ContractError(code)


def _png_rgb(data,w,h):
    """Minimal RGB PNG writer, no chunks carrying metadata, no resizing."""
    _require(type(w) is int and type(h) is int and w>0 and h>0 and w*h<=MAX_PIXELS and type(data) is bytes and len(data)==w*h*3,'invalid_rgb_png_input')
    def chunk(kind,payload):
        mid=kind+payload;return struct.pack('>I',len(payload))+mid+struct.pack('>I',zlib.crc32(mid)&0xffffffff)
    stride=3*w;raw=bytearray((stride+1)*h)
    for y in range(h):raw[y*(stride+1)+1:(y+1)*(stride+1)]=data[y*stride:(y+1)*stride]
    compressed=zlib.compress(raw,6)
    out=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',compressed)+chunk(b'IEND',b'')
    _require(len(out)<=MAX_PNG_OUTPUT,'png_output_limit');return out


def _data_uri(png):return 'data:image/png;base64,'+base64.b64encode(png).decode('ascii')


def _maps(a,b,w,h,roi):
    """Diff and protection maps derived from every exact source RGB pixel.

    Zero-delta pixels retain a dim grayscale witness. Every nonzero maximum
    channel delta is color-coded, no threshold/resampling. A half-open
    permitted rectangle is exactly the already verified fixture rule.
    """
    _require(type(w) is int and type(h) is int and w>0 and h>0 and w*h<=MAX_PIXELS and type(a) is bytes and type(b) is bytes and len(a)==len(b)==w*h*3,'invalid_map_input')
    _require(roi is None or type(roi) is visual.Rect and 0<=roi.x<w and 0<=roi.y<h and 1<=roi.width<=w-roi.x and 1<=roi.height<=h-roi.y,'invalid_map_roi')
    diff=bytearray(len(a));region=bytearray(len(a));inside=outside=max_delta=0
    x0,y0,x1,y1=(roi.x,roi.y,roi.x+roi.width,roi.y+roi.height) if roi else (0,0,0,0)
    for y in range(h):
        yr=y0<=y<y1
        for x in range(w):
            i=3*(y*w+x);ar,ag,ab=a[i],a[i+1],a[i+2];br,bg,bb=b[i],b[i+1],b[i+2]
            delta=max(abs(ar-br),abs(ag-bg),abs(ab-bb));allowed=yr and x0<=x<x1
            gray=(54*br+183*bg+19*bb)//256
            # Region view is independent of whether that pixel changed.
            if allowed:
                border=x==x0 or x==x1-1 or y==y0 or y==y1-1
                rr,rg,rb=PERMITTED if border else ((2*br+PERMITTED[0])//3,(2*bg+PERMITTED[1])//3,(2*bb+PERMITTED[2])//3)
            else:
                rr,rg,rb=((2*br+gray)//3,(2*bg+gray)//3,(2*bb+gray)//3)
            region[i]=rr;region[i+1]=rg;region[i+2]=rb
            if not delta:
                d=24+gray*44//255;diff[i]=d;diff[i+1]=d;diff[i+2]=d
            else:
                if allowed:inside+=1;color=PERMITTED
                else:outside+=1;color=PROTECTED
                if delta>max_delta:max_delta=delta
                # A 1-level change remains deliberately visible; brightness
                # rises monotonically with the maximum channel difference.
                intensity=140+(115*delta)//255
                diff[i]=color[0]*intensity//255;diff[i+1]=color[1]*intensity//255;diff[i+2]=color[2]*intensity//255
    return bytes(diff),bytes(region),inside,outside,max_delta


def _key(key):
    if key is None:return secrets.token_bytes(32)
    _require(type(key) is bytes and len(key)==32,'invalid_comparison_alias_key');return key


def _alias(key,domain,*parts):
    material=json.dumps(['design-contract-visual-review-v0.2',domain,*parts],ensure_ascii=True,separators=(',',':')).encode('ascii')
    return domain.upper()+'-'+hmac.new(key,material,hashlib.sha256).hexdigest()[:24]


def _field_counts(report):
    totals={s:0 for s in ('pass','fail','unknown')}
    for target in report['targets']:
        for f in target['fields']:totals[f['status']]+=1
    return totals


def compare_selected(bundle,expected_batch_sha256,revision,*,alias_key=None):
    """Return a generated self-contained presentation and a concise summary.

    The exact independent release pin is mandatory. A caller cannot replace
    it with a self-attested alternate bundle. A bad pin, missing receipt,
    unsupported decoder, stale/future candidate relative to the original
    batch window, or map/gate mismatch raises a fixed ContractError and no
    report is produced. No current wall-clock freshness is asserted.
    """
    _require(type(expected_batch_sha256) is str and expected_batch_sha256==PINNED_BATCH_SHA256,'unapproved_fixture_batch_pin')
    _require(type(revision) is str and revision in REVISIONS,'invalid_fixture_candidate_revision')
    key=_key(alias_key)
    # Original verified gate is rerun with the exact same immutable batch.
    # Reading twice is safe: every receipt and PNG is independently pin-bound
    # both times, and subsequent computation uses the second in-memory bytes.
    gate,old_metrics=review(bundle,expected_batch_sha256,revision,alias_key=key)
    verified_gate=normalize_report(gate,alias_key=key)
    _require(gate['outcome'] in ('pass','fail','unknown') and not gate['authorized'] and not gate['promoted'],'gate_authority_mismatch')
    batch,captures=load_selected_fixture_bundle(Path(bundle),expected_batch_sha256)
    _require(old_metrics['selected_local_capture_bundle'] is True and old_metrics['actual_site_verified'] is False and old_metrics['source_authenticated'] is False and old_metrics['authorized'] is False and old_metrics['promoted'] is False,'gate_meta_mismatch')
    previous={(m['viewport_width_px'],m['viewport_height_px'],m['variant']):m for m in old_metrics['visual']}
    _require(len(previous)==len(cap.VIEWPORTS)*len(VARIANTS),'gate_visual_inventory_mismatch')
    views=[];summaries=[];seen=set()
    for vp,(w,h) in cap.VIEWPORTS.items():
        base,cand=captures[('base',vp)],captures[(revision,vp)]
        roi=_cta_roi(base,w,h) if revision=='approved-cta' else None
        for variant in VARIANTS:
            a=_decode_own_png(getattr(base,variant+'_png'),base.body['screenshots'][variant],w,h)
            b=_decode_own_png(getattr(cand,variant+'_png'),cand.body['screenshots'][variant],w,h)
            # Preserve actual recorded capture chronology rather than inventing
            # current timestamps; the comparison is at the original batch end.
            bt=base.body['capture_observed_ms'];ct=cand.body['capture_observed_ms'];now=batch['capture_finished_ms']
            _require(batch['capture_started_ms']<=bt<=ct<=now and now-ct<=MAX_AGE_MS,'fixture_capture_window_mismatch')
            c=visual.DesignContext(cap.SITE_ID,'base',revision,vp,'visual-'+variant)
            profile=visual.CaptureProfile(vp,w,h,'profile-sha256-'+batch['profile']['profile_sha256']+'-'+variant)
            pd=visual.profile_sha256(profile)
            ar=visual.FrameDeclaration(c,'baseline','base','base-'+vp+'-'+variant,bt,pd,w,h,'rgb8',hashlib.sha256(a).hexdigest())
            br=visual.FrameDeclaration(c,'candidate',revision,'candidate-'+vp+'-'+variant,ct,pd,w,h,'rgb8',hashlib.sha256(b).hexdigest())
            rule=visual.VisualRule(c,'rule.pixel',profile,ar,br,visual.Rect(0,0,w,h),() if roi is None else (roi,),MAX_AGE_MS)
            result=visual.compare(rule,visual.SelectedScreenshot(ar,a,True),visual.SelectedScreenshot(br,b,True),now_ms=now)
            _require(result.status in ('pass','fail') and result.metrics is not None and result.evidence_sha256 is not None and result.baseline_sha256==ar.pixels_sha256 and result.candidate_sha256==br.pixels_sha256 and result.profile_sha256==pd and not result.authorized and not result.live_ready,'visual_comparison_unavailable')
            m=result.metrics;old=previous[(w,h,variant)]
            status='unknown' if revision=='approved-cta' and not m.changed_pixels and result.status=='pass' else result.status
            _require(status==old['status'] and m.changed_pixels==old['changed_pixels'] and m.changed_outside_approved_pixels==old['changed_outside_approved_pixels'],'gate_pixel_comparison_mismatch')
            diff,region,inside,outside,md=_maps(a,b,w,h,roi)
            _require(m.changed_pixels==inside+outside and m.changed_inside_approved_pixels==inside and m.changed_outside_approved_pixels==outside and m.max_channel_delta==md and m.approved_area_pixels==(0 if roi is None else roi.width*roi.height) and m.total_pixels==w*h,'derived_pixel_map_mismatch')
            label='unknown' if status=='unknown' else 'protected_change' if outside else 'within_permitted_region' if inside else 'unchanged'
            identity=_alias(key,'cmp',expected_batch_sha256,base.receipt_sha256,cand.receipt_sha256,revision,vp,variant)
            _require(identity not in seen,'comparison_alias_collision');seen.add(identity)
            summary={'comparison_alias':identity,'viewport':vp,'viewport_label':VIEWPORTS[vp],'capture_state':variant,'capture_label':VARIANTS[variant],
              'width_px':w,'height_px':h,'result':label,'pixel_rule_outcome':status,
              'total_pixels':m.total_pixels,'changed_pixels':m.changed_pixels,'unchanged_pixels':m.total_pixels-m.changed_pixels,
              'permitted_pixels':m.approved_area_pixels,'protected_pixels':m.total_pixels-m.approved_area_pixels,
              'changed_in_permitted_pixels':inside,'changed_in_protected_pixels':outside,'max_channel_delta':md,
              'permitted_region':None if roi is None else {'x_px':roi.x,'y_px':roi.y,'width_px':roi.width,'height_px':roi.height}}
            summaries.append(summary)
            views.append({**summary,'images':{k:_data_uri(_png_rgb(v,w,h)) for k,v in (('baseline',a),('candidate',b),('difference',diff),('regions',region))}})
    short={'schema':SCHEMA,'mode':'offline_archived_fixture','fixture_label':'Northwind Review — original synthetic fixture','scenario':revision,'scenario_label':REVISIONS[revision],
       'comparison_set_alias':_alias(key,'set',expected_batch_sha256,revision),'contract_fixture_outcome':gate['outcome'],'field_counts':_field_counts(gate),
       'capture_binding':'exact_selected_release_bytes','capture_freshness':'historical_original_batch_window_only','source_authenticated':False,
       'current_site_verified':False,'owner_authenticated':False,'authorized':False,'promoted':False,'live_ready':False,'comparisons':summaries}
    # normalize_report above also validates exact, closed v0.1 public verdict.
    _require(verified_gate['outcome']==short['contract_fixture_outcome'],'contract_fixture_outcome_mismatch')
    return {'summary':short,'views':views},short


def _json(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)


def _render(model):
    """Private internally generated model only; no public arbitrary HTML API."""
    source=(STATIC/'compare.html').read_text(encoding='utf-8');css=(STATIC/'compare.css').read_text(encoding='utf-8');script=(STATIC/'compare.js').read_text(encoding='utf-8')
    script_hash=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode('ascii')
    text=_json(model).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    return source.replace('{{CSS}}',css).replace('{{HASH}}',script_hash).replace('{{MODEL}}',text).replace('{{SCRIPT}}',script)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,required=True);p.add_argument('--expected-batch-sha256',required=True);p.add_argument('--revision',choices=tuple(REVISIONS),required=True);p.add_argument('--output',type=Path,required=True,help='fresh output directory; no overwrite')
    args=p.parse_args(argv);created=False;written=[]
    try:
        _require(not args.output.exists() and not args.output.is_symlink(),'output_directory_not_fresh')
        m,s=compare_selected(args.bundle,args.expected_batch_sha256,args.revision)
        html=_render(m);summary=json.dumps(s,indent=2,sort_keys=True,ensure_ascii=True,allow_nan=False)+'\n'
        args.output.mkdir();created=True
        for name,content in (('comparison.json',summary),('comparison.html',html)):
            path=args.output/name
            with path.open('x',encoding='utf-8') as handle:
                written.append(path);handle.write(content)
    except (ContractError,OSError,ValueError,TypeError,KeyError,ImportError,OverflowError,RecursionError):
        if created:
            for path in written:
                try:path.unlink()
                except OSError:pass
            try:args.output.rmdir()
            except OSError:pass
        print('VISUAL_REVIEW_UNAVAILABLE',file=sys.stderr);return 2
    print('ARCHIVED_FIXTURE_VISUAL_REVIEW_CREATED');return 0

if __name__=='__main__':raise SystemExit(main())
