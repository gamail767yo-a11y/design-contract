"""Local, user-selected PNG change-scope gate. No capture, network or approval."""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import io
import json
import os
import re
import stat
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

from . import visual

SCHEMA = 'design-contract.user-png.v0.3'
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_CHUNKS = 4096
MAX_REPORT_BYTES = 80 * 1024 * 1024
_SHA = re.compile(r'[0-9a-f]{64}\Z', re.ASCII)
_RECT = re.compile(r'[0-9]{1,5},[0-9]{1,5},[0-9]{1,5},[0-9]{1,5}\Z', re.ASCII)


class CheckError(ValueError):
    """Fixed safe reason code, never containing source paths or contents."""


def require(ok: bool, code: str) -> None:
    if not ok:
        raise CheckError(code)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def _pin(actual: str, expected: str | None, code: str) -> None:
    if expected is not None:
        require(type(expected) is str and _SHA.fullmatch(expected) is not None, 'invalid_sha256_pin')
        require(hmac.compare_digest(actual, expected), code)


def read_selected(path: Path) -> bytes:
    """Read an explicitly selected bounded regular file once, without following a final symlink."""
    try:
        first = path.lstat()
        require(stat.S_ISREG(first.st_mode), 'input_not_regular_file')
        require(0 < first.st_size <= MAX_FILE_BYTES, 'input_size_limit')
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, 'rb') as stream:
            opened = os.fstat(stream.fileno())
            require(stat.S_ISREG(opened.st_mode), 'input_not_regular_file')
            require(0 < opened.st_size <= MAX_FILE_BYTES, 'input_size_limit')
            identity = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
            require(identity(opened) == identity(first), 'input_changed_during_read')
            raw = stream.read(opened.st_size + 1)
            after = os.fstat(stream.fileno())
            require(len(raw) == opened.st_size and identity(opened) == identity(after), 'input_changed_during_read')
        return raw
    except OSError:
        raise CheckError('input_unavailable') from None


@dataclass(frozen=True, slots=True)
class Decoded:
    width: int
    height: int
    rgb: bytes
    file_sha256: str
    source_format: str


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack('>I', len(payload)) + body + struct.pack('>I', zlib.crc32(body) & 0xFFFFFFFF)


def decode_png(raw: bytes) -> Decoded:
    """Validate bounded non-interlaced RGB/opaque RGBA samples before decoding.

    Strip ancillary chunks before Pillow sees them (no compressed metadata,
    profile transforms or EXIF processing). CRC/shape/order are checked first.
    Raw decoded sample equality is not a color-management or authenticity claim.
    """
    from PIL import Image

    require(type(raw) is bytes and 33 <= len(raw) <= MAX_FILE_BYTES and raw.startswith(PNG_MAGIC), 'invalid_png_signature_or_size')
    pos = 8
    header = None
    compressed = bytearray()
    count = 0
    has_idat = False
    has_plte = False
    ended_idat = False
    has_end = False
    while pos < len(raw):
        count += 1
        require(count <= MAX_CHUNKS and len(raw) - pos >= 12, 'invalid_png_chunk_bound')
        n = struct.unpack_from('>I', raw, pos)[0]
        kind = raw[pos + 4:pos + 8]
        require(all(65 <= c <= 90 or 97 <= c <= 122 for c in kind) and 65 <= kind[2] <= 90, 'invalid_png_chunk_type')
        require(n <= len(raw) - pos - 12, 'invalid_png_chunk_bound')
        end = pos + 8 + n
        expected_crc = struct.unpack_from('>I', raw, end)[0]
        require(zlib.crc32(raw[pos + 4:end]) & 0xFFFFFFFF == expected_crc, 'png_crc_mismatch')
        payload = raw[pos + 8:end]
        pos = end + 4
        if count == 1:
            require(kind == b'IHDR' and n == 13, 'invalid_png_header')
            header = payload
            w,h,depth,color,comp,filt,interlace = struct.unpack('>IIBBBBB', payload)
            require(1 <= w <= visual.MAX_DIMENSION and 1 <= h <= visual.MAX_DIMENSION and w*h <= visual.MAX_PIXELS, 'png_dimensions_limit')
            require(depth == 8 and color in (2,6) and comp == filt == interlace == 0, 'unsupported_png_profile')
            continue
        require(kind != b'IHDR' and kind not in (b'acTL', b'fcTL', b'fdAT', b'tRNS'), 'unsupported_png_animation_or_transparency')
        if kind == b'IDAT':
            require(not ended_idat, 'noncontiguous_png_data')
            has_idat = True
            compressed.extend(payload)
        elif kind == b'IEND':
            require(n == 0 and has_idat and pos == len(raw), 'invalid_png_end')
            has_end = True
            break
        else:
            # PLTE in a true-color image is optional; the decoder doesn't need it.
            # All other critical chunks are unknown and must fail closed.
            require(kind == b'PLTE' or 97 <= kind[0] <= 122, 'unsupported_png_critical_chunk')
            if kind == b'PLTE':
                require(not has_plte and not has_idat and 3 <= n <= 768 and n % 3 == 0, 'invalid_png_palette')
                has_plte = True
            if has_idat:
                ended_idat = True
    require(header is not None and has_idat and has_end, 'incomplete_png')
    channels = 3 if color == 2 else 4
    stride = 1 + w * channels
    expected_len = h * stride
    try:
        inflater = zlib.decompressobj()
        scanlines = inflater.decompress(compressed, expected_len + 1)
    except zlib.error:
        raise CheckError('invalid_png_deflate') from None
    require(len(scanlines) == expected_len and inflater.eof and not inflater.unused_data and not inflater.unconsumed_tail, 'invalid_png_scanline_length')
    require(all(scanlines[i] <= 4 for i in range(0, expected_len, stride)), 'invalid_png_filter')
    del scanlines
    # Only the essential, already validated chunk payloads reach Pillow.
    stripped = PNG_MAGIC + _png_chunk(b'IHDR', header) + _png_chunk(b'IDAT', bytes(compressed)) + _png_chunk(b'IEND', b'')
    try:
        with Image.open(io.BytesIO(stripped), formats=['PNG']) as image:
            mode = 'RGB' if color == 2 else 'RGBA'
            require(image.mode == mode and image.size == (w,h) and getattr(image, 'n_frames', 1) == 1, 'png_decoder_mismatch')
            image.load()
            if mode == 'RGBA':
                require(image.getchannel('A').getextrema() == (255,255), 'nonopaque_png_alpha')
                rgb = image.convert('RGB').tobytes()
            else:
                rgb = image.tobytes()
    except (OSError, ValueError, SyntaxError) as exc:
        if isinstance(exc, CheckError):
            raise
        raise CheckError('png_decode_failed') from None
    require(len(rgb) == w*h*3, 'png_decoder_mismatch')
    return Decoded(w,h,rgb,digest(raw), 'rgb8' if color == 2 else 'rgba8_opaque')


def parse_rect(value: str) -> visual.Rect:
    if type(value) is not str or _RECT.fullmatch(value) is None:
        raise argparse.ArgumentTypeError('rectangle must be X,Y,WIDTH,HEIGHT in image pixels')
    return visual.Rect(*map(int,value.split(',')))


def _rect_shape(rect: visual.Rect) -> dict:
    return {'x_px': rect.x, 'y_px': rect.y, 'width_px': rect.width, 'height_px': rect.height}


def compare_pair(before: Decoded, after: Decoded, allowed: tuple[visual.Rect, ...], *, require_change=False, expected_policy_sha256=None):
    """Compare only these observed sample bytes with user-declared scope."""
    require((before.width,before.height)==(after.width,after.height), 'png_dimension_mismatch')
    w,h = before.width,before.height
    require(len(allowed) <= visual.MAX_RECTANGLES and len(set(allowed)) == len(allowed), 'invalid_or_duplicate_allowed_rectangles')
    require(all(visual._rect(r,w,h) for r in allowed), 'allowed_rectangle_outside_image')
    allowed = tuple(sorted(allowed,key=lambda r:(r.y,r.x,r.height,r.width)))
    policy = {'schema': SCHEMA, 'width_px':w,'height_px':h,'allowed_rectangles':[_rect_shape(r) for r in allowed],
              'require_change':require_change,'comparison':'strict_rgb8_any_nonzero_channel_difference'}
    policy_sha=digest(canonical(policy)); _pin(policy_sha,expected_policy_sha256,'policy_sha256_mismatch')
    m = visual._compare_pixels(before.rgb,after.rgb,w,h,visual.Rect(0,0,w,h),allowed)
    if m.changed_outside_approved_pixels:
        verdict,reason='FAIL','protected_pixels_changed'
    elif require_change and not m.changed_pixels:
        verdict,reason='FAIL','required_change_missing'
    else:
        verdict,reason='PASS','changes_within_allowed_regions' if m.changed_pixels else 'identical_rgb_samples'
    image_a,image_b,delta,mask,inside_mask,protected_mask=_difference_masks(before,after,allowed)
    independent_inside=inside_mask.histogram()[255]; independent_outside=protected_mask.histogram()[255]
    require(independent_inside==m.changed_inside_approved_pixels and independent_outside==m.changed_outside_approved_pixels and independent_inside+independent_outside==m.changed_pixels and mask.histogram()[255]==m.approved_area_pixels and delta.getextrema()[1]==m.max_channel_delta,'independent_visual_map_mismatch')
    del image_a,image_b,delta,mask
    def bbox(mask):
        box=mask.getbbox()
        return None if box is None else _rect_shape(visual.Rect(box[0],box[1],box[2]-box[0],box[3]-box[1]))
    summary = {
        'schema': SCHEMA, 'mode':'local_user_selected_pair', 'status':verdict,'reason':reason,
        'policy':policy,'policy_sha256':policy_sha,
        'before':{'file_sha256':before.file_sha256,'rgb_sha256':digest(before.rgb),'source_format':before.source_format},
        'after':{'file_sha256':after.file_sha256,'rgb_sha256':digest(after.rgb),'source_format':after.source_format},
        'metrics':{'total_pixels':m.total_pixels, 'changed_pixels':m.changed_pixels,
                   'allowed_pixels':m.approved_area_pixels, 'protected_pixels':m.total_pixels-m.approved_area_pixels,
                   'changed_in_allowed_pixels':m.changed_inside_approved_pixels, 'changed_in_protected_pixels':m.changed_outside_approved_pixels,
                   'max_channel_delta':m.max_channel_delta,'changed_area_ppm':m.changed_area_ppm,'protected_changed_area_ppm':m.outside_approved_area_ppm,
                   'allowed_change_bounds':bbox(inside_mask),'protected_change_bounds':bbox(protected_mask)},
        'source_authenticated':False,'capture_freshness_verified':False,'live_site_verified':False,
        'owner_authenticated':False,'authorized':False,'promoted':False,'live_ready':False,
    }
    summary['comparison_sha256']=digest(canonical(summary))
    return summary,allowed


def _image_data(im) -> str:
    out = io.BytesIO()
    im.save(out, format='PNG', compress_level=6)
    return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode('ascii')


def _difference_masks(before: Decoded, after: Decoded, rects: tuple[visual.Rect,...]):
    from PIL import Image, ImageChops, ImageDraw, ImageOps

    w,h = before.width,before.height
    a=Image.frombytes('RGB',(w,h),before.rgb); b=Image.frombytes('RGB',(w,h),after.rgb)
    r,g,bl=ImageChops.difference(a,b).split()
    delta=ImageChops.lighter(ImageChops.lighter(r,g),bl)
    changed=delta.point(lambda x: 255 if x else 0)
    mask=Image.new('L',(w,h)); draw=ImageDraw.Draw(mask)
    for box in rects:
        draw.rectangle((box.x,box.y,box.x+box.width-1,box.y+box.height-1),fill=255)
    inside=ImageChops.multiply(changed,mask)
    protected=ImageChops.multiply(changed,ImageOps.invert(mask))
    return a,b,delta,mask,inside,protected


def render_html(before: Decoded, after: Decoded, summary: dict, rects: tuple[visual.Rect,...]) -> str:
    from PIL import Image, ImageChops, ImageDraw, ImageOps

    w,h = before.width,before.height
    a,b,delta,mask,inside,protected = _difference_masks(before,after,rects)
    changed=ImageChops.lighter(inside,protected)
    m=summary['metrics']
    require(changed.histogram()[255]==m['changed_pixels'] and inside.histogram()[255]==m['changed_in_allowed_pixels'] and protected.histogram()[255]==m['changed_in_protected_pixels'] and mask.histogram()[255]==m['allowed_pixels'] and delta.getextrema()[1]==m['max_channel_delta'],'independent_visual_map_mismatch')
    gray=ImageOps.grayscale(b).point(lambda x: 24 + x*58//255).convert('RGB')
    mint=Image.new('RGB',(w,h),(64,207,181)); pink=Image.new('RGB',(w,h),(255,95,133))
    diff=Image.composite(pink,Image.composite(mint,gray,inside),protected)
    region=Image.composite(Image.blend(b,mint,0.28),ImageOps.grayscale(b).convert('RGB'),mask)
    for box in rects:
        ImageDraw.Draw(region).rectangle((box.x,box.y,box.x+box.width-1,box.y+box.height-1),outline=(64,207,181),width=1)
    images = [("Before",a,"Exact decoded baseline samples"),("After",b,"Exact decoded candidate samples"),("Difference",diff,"Mint = allowed change · pink = protected change"),("Scope",region,"Mint outlines = declared allowed regions")]
    cards=''.join(f'<figure><figcaption><strong>{title}</strong><span>{legend}</span></figcaption><img alt="{title}: {legend}" width="{w}" height="{h}" src="{_image_data(im)}"></figure>' for title,im,legend in images)
    rect_items=''.join(f'<li>x {box.x}, y {box.y} · {box.width} × {box.height} px</li>' for box in rects) or '<li>No allowed regions: every pixel is protected.</li>'
    verdict=summary['status']; protected_color='FAIL' if m['changed_in_protected_pixels'] else 'PASS'
    bounds=m['protected_change_bounds']; bounds_text='None' if bounds is None else f"x {bounds['x_px']}, y {bounds['y_px']} · {bounds['width_px']} × {bounds['height_px']} px"
    reason={'protected_pixels_changed':'Unexpected pixels changed outside the allowed regions.', 'required_change_missing':'The requested edit produced no changed pixel.', 'changes_within_allowed_regions':'All observed changes stay inside the declared regions.', 'identical_rgb_samples':'The observed RGB samples are identical.'}[summary['reason']]
    html=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>Design Contract · local pixel check</title><style>
:root{{color-scheme:dark;font:16px/1.5 system-ui,sans-serif;background:#101522;color:#e8eff7}}*{{box-sizing:border-box}}body{{margin:0}}main{{max-width:1450px;margin:auto;padding:clamp(16px,3vw,40px)}}header,section,figure{{background:#192233;border:1px solid #354154;border-radius:16px;padding:clamp(12px,2vw,24px)}}header{{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:12px}}h1{{font-size:clamp(24px,3vw,38px);margin:0}}h2{{margin:0 0 12px;font-size:20px}}p{{margin:8px 0}}.sub{{color:#aec1d6;font-size:14px}}.badge{{font-weight:800;letter-spacing:.08em;padding:8px 14px;border:1px solid currentColor;border-radius:12px}}.PASS{{color:#40cfb5}}.FAIL{{color:#ff7698}}.metrics,.gallery{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:14px 0}}.metrics strong{{display:block;font-size:clamp(22px,3vw,34px);line-height:1.2}}.metrics span{{color:#aec1d6;display:block;font-size:14px}}figure{{margin:0;min-width:0}}figcaption{{display:flex;flex-direction:column;gap:2px;margin-bottom:12px}}figcaption span{{color:#aec1d6;font-size:13px}}img{{display:block;width:100%;height:auto;border-radius:6px;border:1px solid #354154}}ul{{padding-left:22px}}footer{{color:#aec1d6;font-size:14px;margin-top:18px}}code{{overflow-wrap:anywhere}}@media(max-width:600px){{.gallery{{grid-template-columns:1fr}}}}
</style></head><body><main><header><div><p class="sub">DESIGN CONTRACT / LOCAL CHANGE SCOPE</p><h1>{reason}</h1><p class="sub">{w} × {h} px · exact RGB · explicit screenshot pair</p></div><div class="badge {verdict}">{verdict}</div></header><div class="metrics"><section><strong>{m['changed_pixels']:,}</strong><span>Total changed pixels</span></section><section><strong class="{protected_color}">{m['changed_in_protected_pixels']:,}</strong><span>Protected changes</span></section><section><strong class="PASS">{m['changed_in_allowed_pixels']:,}</strong><span>Allowed changes</span></section><section><strong>{m['protected_pixels']:,}</strong><span>Protected pixels</span></section></div><div class="gallery">{cards}</div><section><h2>Explicit allowed scope</h2><ul>{rect_items}</ul><p>Protected change bounds: {bounds_text}</p><p class="sub">The bounds enclose all changed protected pixels, including gaps. Inspect at native pixel scale via your browser image menu if necessary.</p><p class="sub">Policy SHA-256 <code>{summary['policy_sha256']}</code></p><p class="sub">Comparison SHA-256 <code>{summary['comparison_sha256']}</code></p></section><footer>Local report embeds both selected screenshots. Do not share it if they contain private data. This PASS or FAIL is a pixel-scope result only. It does not authenticate the images, certify accessibility, verify a live site, authenticate owner approval or authorize deployment.</footer></main></body></html>'''
    require(len(html.encode('utf-8')) <= MAX_REPORT_BYTES,'html_report_size_limit')
    return html


def write_reports(output: Path, files: dict[str, bytes]) -> None:
    """Exclusive output creation. On POSIX, use the opened directory descriptor."""
    created=[]; made=False; dirfd=None
    try:
        flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0)
        output.mkdir(mode=0o700)
        made=True
        if os.name == 'posix':
            dirfd=os.open(output,os.O_RDONLY|getattr(os,'O_DIRECTORY',0)|getattr(os,'O_NOFOLLOW',0))
        for name,data in files.items():
            fd=os.open(name if dirfd is not None else output/name,flags,0o600,dir_fd=dirfd)
            created.append(name)
            with os.fdopen(fd,'wb') as stream:
                stream.write(data)
    except OSError:
        if made:
            for name in created:
                try:
                    os.unlink(name if dirfd is not None else output/name,dir_fd=dirfd)
                except OSError:
                    pass
            try:
                output.rmdir()
            except OSError:
                pass
        raise CheckError('output_unavailable_or_exists') from None
    finally:
        if dirfd is not None:
            os.close(dirfd)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__,epilog='Exit 0 = pixel rule PASS; 1 = FAIL (report saved); 2 = invalid/incomplete (no new report).')
    p.add_argument('--before',type=Path,required=True,help='explicit baseline PNG')
    p.add_argument('--after',type=Path,required=True,help='explicit candidate PNG')
    p.add_argument('--allow',action='append',type=parse_rect,default=[],metavar='X,Y,W,H',help='half-open permitted image rectangle; repeat up to 32 times; default all pixels protected')
    p.add_argument('--require-change',action='store_true',help='fail if no RGB sample changed')
    p.add_argument('--before-sha256',help='optional independently recorded baseline file hash')
    p.add_argument('--after-sha256',help='optional independently recorded candidate file hash')
    p.add_argument('--policy-sha256',help='optional independently recorded policy hash')
    p.add_argument('--summary-only',action='store_true',help='JSON report only; no screenshot pixels in report')
    p.add_argument('--output',type=Path,required=True,help='new output directory (must not exist)')
    a=p.parse_args(argv)
    try:
        require(not a.output.exists() and not a.output.is_symlink(),'output_unavailable_or_exists')
        before_raw=read_selected(a.before);after_raw=read_selected(a.after)
        _pin(digest(before_raw),a.before_sha256,'baseline_sha256_mismatch'); _pin(digest(after_raw),a.after_sha256,'candidate_sha256_mismatch')
        before=decode_png(before_raw);after=decode_png(after_raw)
        summary,rects=compare_pair(before,after,tuple(a.allow),require_change=a.require_change,expected_policy_sha256=a.policy_sha256)
        files={'report.json':json.dumps(summary,indent=2,sort_keys=True,ensure_ascii=True,allow_nan=False).encode('ascii')+b'\n'}
        if not a.summary_only:
            files['review.html']=render_html(before,after,summary,rects).encode('utf-8')
        write_reports(a.output,files)
    except CheckError as error:
        print('UNKNOWN: '+str(error),file=sys.stderr);return 2
    except (ImportError,OSError,ValueError,TypeError,OverflowError,MemoryError):
        print('UNKNOWN: local_comparison_unavailable',file=sys.stderr);return 2
    m=summary['metrics']
    print(f"{summary['status']} · {m['changed_pixels']} changed · {m['changed_in_protected_pixels']} protected changes")
    return 0 if summary['status']=='PASS' else 1


if __name__=='__main__':
    raise SystemExit(main())
