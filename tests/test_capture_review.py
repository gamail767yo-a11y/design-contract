"""Own generated PNG fixture decoder and selected batch fail-closed inputs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json
import struct
import unittest
import zlib

from design_contract import ContractError
from design_contract import capture_fixture as cap
from design_contract.capture_review import _decode_own_png,_metadata,_read,load_selected_fixture_bundle

def png(w,h,*,alpha=None):
    def chunk(name,data):
        return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data)&0xffffffff)
    color=bytes([12,34,56]) if alpha is None else bytes([12,34,56,alpha])
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2 if alpha is None else 6,0,0,0)) + chunk(
        b"IDAT",zlib.compress((b"\0"+color*w)*h))+chunk(b"IEND",b"")

class CaptureReviewTests(unittest.TestCase):
    def test_bounded_exact_own_png_rgb_and_opaque_rgba(self):
        # Generated synthetic bytes only, not claiming they came from a browser.
        w,h=cap.VIEWPORTS["mobile"]
        for alpha in (None,255):
            data=png(w,h,alpha=alpha)
            meta=cap.screenshot_metadata(data,width=w,height=h)
            result=_decode_own_png(data,meta,w,h)
            self.assertEqual(len(result),w*h*3)
            self.assertEqual(result,bytes([12,34,56])*(w*h))

    def test_png_wrong_digest_alpha_and_dimensions_fail_closed(self):
        w,h=cap.VIEWPORTS["mobile"]
        d=png(w,h)
        meta=cap.screenshot_metadata(d,width=w,height=h)
        with self.assertRaises(ContractError):_decode_own_png(d,{**meta,"sha256":"0"*64},w,h)
        with self.assertRaises((ContractError,ValueError)):_decode_own_png(d,meta,w+1,h)
        d=png(w,h,alpha=0);meta=cap.screenshot_metadata(d,width=w,height=h)
        with self.assertRaises(ContractError):_decode_own_png(d,meta,w,h)

    def test_exact_batch_digest_required_before_metadata_or_image_inputs(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);data=b'{"kind":"fake"}'
            (root/"batch.json").write_bytes(data)
            with self.assertRaisesRegex(ContractError,"fixture_batch_digest_mismatch"):
                load_selected_fixture_bundle(root,"0"*64)
            with self.assertRaisesRegex(ContractError,"fixture_batch_scope_mismatch"):
                load_selected_fixture_bundle(root,sha256(data).hexdigest())

    def test_no_linked_oversized_or_duplicate_json_artifacts(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/"fixture.json";p.write_bytes(b"123456")
            with self.assertRaises(ContractError):_read(root,p.name,1)
            linked=root/"alias.json";linked.symlink_to(p)
            with self.assertRaises(ContractError):_read(root,linked.name,10)
        with self.assertRaises(ContractError):_metadata(b'{"a":1,"a":2}')

if __name__=="__main__":unittest.main()
