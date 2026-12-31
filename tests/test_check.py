"""Independent local-user-pair tests. Original synthetic release path is untouched."""
import base64
import hashlib
import io
import json
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from PIL import Image, PngImagePlugin

from design_contract import check, visual

ROOT=Path(__file__).resolve().parents[1]
PNG=check.PNG_MAGIC


def png(w=8,h=6,mode='RGB',pixels=None,metadata=None):
    im=Image.new(mode,(w,h),(20,30,40) if mode=='RGB' else 255)
    if pixels is not None: im.putdata(pixels)
    out=io.BytesIO();im.save(out,format='PNG',pnginfo=metadata);return out.getvalue()


def simple_png(*,w=1,h=1,color=2,depth=8,interlace=0,raw=b'\0\x01\x02\x03',middle=b'',tail=b'',compressed=None):
    chunk=check._png_chunk
    return PNG+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,depth,color,0,0,interlace))+middle+chunk(b'IDAT',zlib.compress(raw) if compressed is None else compressed)+chunk(b'IEND',b'')+tail


def decode(raw):return check.decode_png(raw)
def pair(raw_a,raw_b,rects=(),**kwargs):return check.compare_pair(decode(raw_a),decode(raw_b),rects,**kwargs)[0]


class DecoderTests(unittest.TestCase):
    def test_exact_rgb(self):
        raw=png(2,1,pixels=[(0,255,1),(255,2,3)])
        d=decode(raw);self.assertEqual(d.rgb,bytes([0,255,1,255,2,3]));self.assertEqual(d.file_sha256,hashlib.sha256(raw).hexdigest())

    def test_opaque_rgba(self):
        d=decode(png(2,1,'RGBA',[(1,2,3,255),(4,5,6,255)]));self.assertEqual(d.rgb,b'\x01\x02\x03\x04\x05\x06');self.assertEqual(d.source_format,'rgba8_opaque')

    def test_nonopaque_rejected(self):
        with self.assertRaisesRegex(check.CheckError,'nonopaque_png_alpha'):decode(png(1,1,'RGBA',[(1,2,3,254)]))

    def test_palette_gray_and_interlaced_rejected(self):
        for color,depth,interlace in [(0,8,0),(3,8,0),(2,16,0),(2,8,1)]:
            with self.subTest(color=color,depth=depth,interlace=interlace),self.assertRaisesRegex(check.CheckError,'unsupported_png_profile'):decode(simple_png(color=color,depth=depth,interlace=interlace))

    def test_invalid_signature(self):
        with self.assertRaises(check.CheckError):decode(b'not png')

    def test_invalid_dimensions(self):
        for w,h in [(0,1),(4097,1),(4096,4096)]:
            with self.subTest(w=w,h=h),self.assertRaisesRegex(check.CheckError,'dimensions'):decode(simple_png(w=w,h=h))

    def test_corrupt_crc(self):
        raw=bytearray(png());raw[-1]^=1
        with self.assertRaisesRegex(check.CheckError,'crc'):decode(bytes(raw))

    def test_missing_iend(self):
        with self.assertRaisesRegex(check.CheckError,'incomplete_png'):decode(png()[:-12])

    def test_trailing_bytes(self):
        with self.assertRaisesRegex(check.CheckError,'invalid_png_end'):decode(simple_png(tail=b'new data'))

    def test_invalid_deflate(self):
        with self.assertRaisesRegex(check.CheckError,'deflate'):decode(simple_png(compressed=b'notzlib'))

    def test_truncated_deflate(self):
        with self.assertRaisesRegex(check.CheckError,'scanline_length'):decode(simple_png(compressed=zlib.compress(b'\0\1\2\3')[:-2]))

    def test_deflate_bomb_bounded_before_pillow(self):
        raw=simple_png(compressed=zlib.compress(b'\0'*(2*1024*1024)))
        with patch.object(Image,'open',side_effect=AssertionError('decoder unexpectedly invoked')):
            with self.assertRaisesRegex(check.CheckError,'scanline_length'):decode(raw)

    def test_deflate_trailing_data(self):
        with self.assertRaisesRegex(check.CheckError,'scanline_length'):decode(simple_png(compressed=zlib.compress(b'\0\1\2\3')+b'extra'))

    def test_invalid_filter(self):
        with self.assertRaisesRegex(check.CheckError,'filter'):decode(simple_png(raw=b'\x05\0\0\0'))

    def test_animation_rejected(self):
        with self.assertRaisesRegex(check.CheckError,'animation'):decode(simple_png(middle=check._png_chunk(b'acTL',struct.pack('>II',2,0))))

    def test_transparency_chunk_rejected(self):
        with self.assertRaisesRegex(check.CheckError,'transparency'):decode(simple_png(middle=check._png_chunk(b'tRNS',b'\0'*6)))

    def test_unknown_critical_rejected(self):
        with self.assertRaisesRegex(check.CheckError,'critical_chunk'):decode(simple_png(middle=check._png_chunk(b'ABCD',b'')))

    def test_one_optional_truecolor_palette_is_accepted(self):
        ch=check._png_chunk
        self.assertEqual(decode(simple_png(middle=ch(b'PLTE',b'\x01\x02\x03'))).rgb,b'\x01\x02\x03')

    def test_duplicate_or_late_truecolor_palette_rejected(self):
        ch=check._png_chunk
        a=simple_png(middle=ch(b'PLTE',b'\x01\x02\x03')+ch(b'PLTE',b'\x04\x05\x06'))
        b=simple_png()[:-12]+ch(b'PLTE',b'\x01\x02\x03')+ch(b'IEND',b'')
        for malformed in (a,b):
            with self.subTest(malformed=malformed),self.assertRaisesRegex(check.CheckError,'invalid_png_palette'):decode(malformed)

    def test_noncontiguous_idat_rejected(self):
        ch=check._png_chunk; compressed=zlib.compress(b'\0\1\2\3')
        raw=PNG+ch(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+ch(b'IDAT',compressed[:5])+ch(b'tEXt',b'k\0v')+ch(b'IDAT',compressed[5:])+ch(b'IEND',b'')
        with self.assertRaisesRegex(check.CheckError,'noncontiguous'):decode(raw)

    def test_ancillary_metadata_stripped_and_not_interpreted(self):
        ch=check._png_chunk
        a=simple_png();b=simple_png(middle=ch(b'zTXt',b'x\0\0invalid-compression')+ch(b'iCCP',b'invalid-compressed-profile'))
        self.assertEqual(decode(a).rgb,decode(b).rgb);self.assertNotEqual(decode(a).file_sha256,decode(b).file_sha256)

    def test_chunk_count_limit(self):
        middle=check._png_chunk(b'tEXt',b'k\0v')*check.MAX_CHUNKS
        with self.assertRaisesRegex(check.CheckError,'chunk_bound'):decode(simple_png(middle=middle))

    def test_file_bound(self):
        with patch.object(check,'MAX_FILE_BYTES',32):
            with self.assertRaises(check.CheckError):decode(png())


class PairTests(unittest.TestCase):
    def test_same_samples_pass_no_authority(self):
        r=pair(png(),png());self.assertEqual(r['status'],'PASS');self.assertEqual(r['reason'],'identical_rgb_samples');self.assertIsNone(r['metrics']['protected_change_bounds']);self.assertIsNone(r['metrics']['allowed_change_bounds'])
        self.assertFalse(any(r[k] for k in ('authorized','promoted','source_authenticated','live_site_verified','capture_freshness_verified','owner_authenticated','live_ready')))

    def test_require_change_noop_fails(self):
        self.assertEqual(pair(png(),png(),require_change=True)['reason'],'required_change_missing')

    def test_dimension_mismatch_unknown(self):
        with self.assertRaisesRegex(check.CheckError,'dimension_mismatch'):pair(png(),png(1,1))

    def test_half_open_boundary(self):
        a=png(3,1,pixels=[(0,0,0)]*3);b=png(3,1,pixels=[(1,0,0),(0,1,0),(0,0,1)])
        r=pair(a,b,(visual.Rect(0,0,2,1),));self.assertEqual(r['status'],'FAIL');self.assertEqual(r['metrics']['changed_in_allowed_pixels'],2);self.assertEqual(r['metrics']['changed_in_protected_pixels'],1);self.assertEqual(r['metrics']['max_channel_delta'],1);self.assertEqual(r['metrics']['protected_change_bounds'],{'x_px':2,'y_px':0,'width_px':1,'height_px':1})

    def test_all_changes_within_union(self):
        a=png(4,1,pixels=[(0,0,0)]*4);b=png(4,1,pixels=[(1,0,0),(1,0,0),(1,0,0),(0,0,0)])
        r=pair(a,b,(visual.Rect(0,0,2,1),visual.Rect(1,0,2,1)),require_change=True)
        self.assertEqual(r['status'],'PASS');self.assertEqual(r['metrics']['allowed_pixels'],3);self.assertEqual(r['metrics']['changed_in_allowed_pixels'],3)

    def test_one_pixel_any_channel_fails(self):
        r=pair(png(1,1,pixels=[(55,44,33)]),png(1,1,pixels=[(55,44,34)]));self.assertEqual(r['metrics']['changed_pixels'],1);self.assertEqual(r['status'],'FAIL')

    def test_duplicate_and_invalid_rectangles(self):
        for rects in [(visual.Rect(0,0,1,1),)*2,(visual.Rect(8,0,1,1),),(visual.Rect(0,0,0,1),),(visual.Rect(-1,0,1,1),),(visual.Rect(0,0,9,1),),(visual.Rect(True,0,1,1),)]:
            with self.subTest(rects=rects),self.assertRaises(check.CheckError):pair(png(),png(),rects)

    def test_policy_pin_and_canonical_order(self):
        a,b=png(),png();x,y=visual.Rect(1,0,1,1),visual.Rect(0,1,2,1)
        r=pair(a,b,(x,y));s=pair(a,b,(y,x),expected_policy_sha256=r['policy_sha256'])
        self.assertEqual(r,s)
        with self.assertRaisesRegex(check.CheckError,'policy_sha256_mismatch'):pair(a,b,(x,),expected_policy_sha256=r['policy_sha256'])

    def test_summary_digest_recomputes(self):
        r=pair(png(),png());actual=r.pop('comparison_sha256');self.assertEqual(check.digest(check.canonical(r)),actual)

    def test_seeded_masks_against_brute_force(self):
        randomizer=random.Random(301)
        for _ in range(60):
            w,h=8,6;base=[(9,8,7)]*(w*h);new=base.copy()
            for i in range(w*h):
                if randomizer.random()<0.3:new[i]=(9,9,7)
            rects=set()
            for j in range(randomizer.randrange(7)):
                x,y=randomizer.randrange(w),randomizer.randrange(h);rects.add(visual.Rect(x,y,randomizer.randint(1,w-x),randomizer.randint(1,h-y)))
            r=pair(png(w,h,pixels=base),png(w,h,pixels=new),tuple(rects));allowed=set()
            for box in rects:allowed|={y*w+x for y in range(box.y,box.y+box.height) for x in range(box.x,box.x+box.width)}
            changed={i for i in range(w*h) if base[i]!=new[i]}
            m=r['metrics'];self.assertEqual((len(allowed),len(changed&allowed),len(changed-allowed)),(m['allowed_pixels'],m['changed_in_allowed_pixels'],m['changed_in_protected_pixels']))

    def test_html_pixel_maps_and_privacy(self):
        info=PngImagePlugin.PngInfo();secret='PRIVATE-DONT-LEAK-<script>' ;info.add_text('Secret',secret)
        a=decode(png(3,1,pixels=[(0,0,0)]*3,metadata=info));b=decode(png(3,1,pixels=[(1,0,0),(0,1,0),(0,0,0)]));r,rects=check.compare_pair(a,b,(visual.Rect(0,0,1,1),))
        html=check.render_html(a,b,r,rects)
        self.assertNotIn(secret,html);self.assertNotIn('<script',html);self.assertIn("default-src 'none'",html)
        encoded=re.findall(r'data:image/png;base64,([A-Za-z0-9+/=]+)',html);self.assertEqual(len(encoded),4)
        with Image.open(io.BytesIO(base64.b64decode(encoded[2]))) as im:
            self.assertEqual(im.getpixel((0,0)),(64,207,181));self.assertEqual(im.getpixel((1,0)),(255,95,133))
        with Image.open(io.BytesIO(base64.b64decode(encoded[0]))) as im:self.assertEqual(im.info,{})


class CLITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
        self.before=self.p/'before.png';self.after=self.p/'after.png';self.out=self.p/'report';self.before.write_bytes(png());self.after.write_bytes(png())

    def run_command(self,*args, before=None, after=None, output=None):
        return subprocess.run([sys.executable,'-m','design_contract.check','--before',str(before or self.before),'--after',str(after or self.after),'--output',str(output or self.out),*args],cwd=ROOT,capture_output=True,text=True,timeout=12,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})

    def test_summary_only_no_screenshot_or_source_paths(self):
        r=self.run_command('--summary-only');self.assertEqual(r.returncode,0,r.stderr);self.assertEqual({p.name for p in self.out.iterdir()},{'report.json'})
        raw=(self.out/'report.json').read_text();self.assertNotIn(str(self.p),raw);self.assertNotIn('data:image',raw)

    def test_wrong_hash_leaves_absent_output(self):
        r=self.run_command('--before-sha256','0'*64);self.assertEqual(r.returncode,2);self.assertFalse(self.out.exists());self.assertIn('baseline_sha256_mismatch',r.stderr)

    def test_correct_hashes(self):
        r=self.run_command('--before-sha256',check.digest(self.before.read_bytes()),'--after-sha256',check.digest(self.after.read_bytes()),'--summary-only');self.assertEqual(r.returncode,0,r.stderr)

    def test_policy_pin_mismatch(self):
        r=self.run_command('--policy-sha256','0'*64);self.assertEqual(r.returncode,2);self.assertFalse(self.out.exists());self.assertIn('policy_sha256_mismatch',r.stderr)

    def test_failure_retains_report(self):
        r=self.run_command('--require-change');self.assertEqual(r.returncode,1);self.assertTrue((self.out/'review.html').is_file());self.assertEqual(json.loads((self.out/'report.json').read_text())['status'],'FAIL')

    def test_existing_directory_not_modified(self):
        self.out.mkdir();s=self.out/'report.json';s.write_text('sentinel');r=self.run_command();self.assertEqual(r.returncode,2);self.assertEqual(s.read_text(),'sentinel');self.assertEqual(len(list(self.out.iterdir())),1)

    def test_bad_image_has_no_report(self):
        self.after.write_bytes(b'not a png');r=self.run_command();self.assertEqual(r.returncode,2);self.assertFalse(self.out.exists());self.assertNotIn(str(self.after),r.stderr)

    @unittest.skipUnless(os.name=='posix','POSIX symlink/fifo')
    def test_input_symlink_and_fifo_rejected(self):
        symlink=self.p/'link.png';symlink.symlink_to(self.before);fifo=self.p/'pipe.png';os.mkfifo(fifo)
        for target in (symlink,fifo):
            with self.subTest(target=target):
                r=self.run_command(before=target);self.assertEqual(r.returncode,2);self.assertFalse(self.out.exists())

    @unittest.skipUnless(os.name=='posix','POSIX symlink')
    def test_output_symlink_rejected(self):
        dst=self.p/'target';dst.mkdir();self.out.symlink_to(dst,target_is_directory=True);r=self.run_command();self.assertEqual(r.returncode,2);self.assertEqual(list(dst.iterdir()),[])

    def test_actual_packaged_mobile_allowed_and_focus_fail(self):
        d=ROOT/'evidence'/'northwind-fixture';r=self.run_command('--allow','20,327,260,49','--require-change','--summary-only',before=d/'base-mobile-rest.png',after=d/'approved-cta-mobile-rest.png')
        self.assertEqual(r.returncode,0,r.stderr);m=json.loads((self.out/'report.json').read_text())['metrics'];self.assertEqual((m['changed_in_allowed_pixels'],m['changed_in_protected_pixels']),(1392,0))
        fail=self.p/'fail';r=self.run_command('--summary-only',before=d/'base-mobile-keyboard.png',after=d/'focus-loss-mobile-keyboard.png',output=fail)
        self.assertEqual(r.returncode,1,r.stderr);m=json.loads((fail/'report.json').read_text())['metrics'];self.assertEqual(m['changed_in_protected_pixels'],1988)


if __name__=='__main__':unittest.main()
