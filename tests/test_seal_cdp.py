"""Negative tests only, no fabricated browser-local receipt publication."""
import json
import tempfile
from pathlib import Path
import unittest
from design_contract.seal_cdp import seal,PLAN_SHA
from design_contract.capture_fixture import SITE_ID,fixture_html,sha
class SealNegativeTests(unittest.TestCase):
    def make_batch(self,raw):
        d={"kind":"local-cdp-raw","site_id":SITE_ID,"plan_sha256":PLAN_SHA,
           "capture_run_id":"capture-"+"a"*32,"capture_started_ms":1000,"capture_finished_ms":2000,
           "runtime":{"browser_version":"Chrome/test-only","runner":"node-cdp-test-only","platform":"Darwin-fixture","arch":"arm64"},
           "captures":14,"screenshot_bytes":0}
        (raw/"batch-raw.json").write_text(json.dumps(d));return d
    def test_duplicate_raw_json_and_stale_or_numeric_type_rejected(self):
        for condition in ("duplicate","stale","float-start"):
            with self.subTest(condition=condition),tempfile.TemporaryDirectory() as d:
                parent=Path(d);raw=parent/"raw";raw.mkdir();out=parent/"out"
                b=self.make_batch(raw)
                if condition=="duplicate":
                    (raw/"batch-raw.json").write_text('{"kind":"a","kind":"b"}')
                else:
                    r={"kind":"local-cdp-observation","site_id":SITE_ID,"revision":"base","viewport_id":"desktop",
                       "capture_run_id":b["capture_run_id"],"capture_started_ms":1000.0 if condition=="float-start" else 1000,
                       "capture_observed_ms":999 if condition=="stale" else 1500,
                       "source_sha256":sha(fixture_html("base").encode()),"page_requests":0,
                       "measurements":{},"focus":{}}
                    (raw/"base-desktop-raw.json").write_text(json.dumps(r))
                with self.assertRaises(ValueError):seal(raw,out)
                self.assertFalse(out.exists())
                self.assertFalse(any(parent.glob("sealed-fixture-*")))
if __name__=="__main__":unittest.main()
