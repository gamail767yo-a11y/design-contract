"""Exact archived fixture review and UI regressions; no live-site claims."""
import base64, hashlib, io, json, re, shutil, subprocess, tempfile, unittest
from pathlib import Path
from design_contract import comparison as c,visual
from design_contract.core import ContractError

ROOT=Path(__file__).resolve().parents[1];BUNDLE=ROOT/'evidence/northwind-fixture';KEY=b't'*32
try:
 from PIL import Image
except ImportError:Image=None

def decode(uri):
 assert uri.startswith('data:image/png;base64,');return base64.b64decode(uri.split(',',1)[1],validate=True)

class MapTests(unittest.TestCase):
 def test_exact_one_channel_pixel_region_and_max_delta(self):
  # 3x2, only half-open rect at x=1,y=0 width1 height1 permissible.
  a=bytes([100]*18);b=bytearray(a);b[3]=101;b[6]=102;b[12]=200
  diff,regions,inside,outside,md=c._maps(a,bytes(b),3,2,visual.Rect(1,0,1,1));self.assertEqual((inside,outside,md),(1,2,100));self.assertEqual(len(diff),18);self.assertEqual(len(regions),18)
  # Gray unchanged, teal allowed, pink protected (no interpolation or threshold).
  self.assertEqual(diff[0],diff[1]);self.assertGreater(diff[4],diff[3]);self.assertGreater(diff[6],diff[7]);self.assertGreater(diff[12],diff[6]);self.assertEqual(tuple(regions[3:6]),c.PERMITTED)
  _,_,inside,outside,_=c._maps(a,bytes(b),3,2,None);self.assertEqual((inside,outside),(0,3))
 def test_bounded_pixels_and_rect(self):
  for a,b,w,h,rect in [(b'',b'',10000,10000,None),(b'123',b'123',1,1,visual.Rect(1,0,1,1)),(b'12',b'12',1,1,None),(b'123',b'123',True,1,None)]:
   with self.subTest(w=w),self.assertRaises(ContractError):c._maps(a,b,w,h,rect)
  with self.assertRaises(ContractError):c._png_rgb(b'',20000,20000)
 def test_wrong_pin_fails_before_bundle_read(self):
  with self.assertRaisesRegex(ContractError,'unapproved_fixture_batch_pin'):c.compare_selected(Path('unavailable'), '0'*64,'approved-cta')
  with self.assertRaises(ContractError):c.compare_selected(BUNDLE,c.PINNED_BATCH_SHA256,'arbitrary-site')
  with self.assertRaises(ContractError):c.compare_selected(BUNDLE,c.PINNED_BATCH_SHA256,'approved-cta',alias_key=b'short')
 def test_fixed_pin_tampered_payload_fails_closed(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'bundle';shutil.copytree(BUNDLE,p);f=p/'base-desktop-rest.png';old=f.read_bytes();f.write_bytes(old+b'not-valid')
   with self.assertRaises(ContractError):c.compare_selected(p,c.PINNED_BATCH_SHA256,'approved-cta',alias_key=KEY)
 def test_invalid_cli_no_output_directory_or_overwrite(self):
  with tempfile.TemporaryDirectory() as tmp:
   out=Path(tmp)/'invalid';self.assertEqual(c.main(['--bundle',str(BUNDLE),'--expected-batch-sha256','0'*64,'--revision','approved-cta','--output',str(out)]),2);self.assertFalse(out.exists())
   out.mkdir();w=out/'comparison.json';w.write_text('existing');self.assertEqual(c.main(['--bundle',str(BUNDLE),'--expected-batch-sha256',c.PINNED_BATCH_SHA256,'--revision','approved-cta','--output',str(out)]),2);self.assertEqual(w.read_text(),'existing')

@unittest.skipUnless(Image is not None and BUNDLE.is_dir(),'Selected released PNG fixture and preinstalled decoder required')
class RealFixtureTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.approved,cls.approved_summary=c.compare_selected(BUNDLE,c.PINNED_BATCH_SHA256,'approved-cta',alias_key=KEY)
  cls.focus,cls.focus_summary=c.compare_selected(BUNDLE,c.PINNED_BATCH_SHA256,'focus-loss',alias_key=KEY)
 def test_real_approved_and_regression_metrics(self):
  s=self.approved_summary;self.assertEqual(s['contract_fixture_outcome'],'pass');self.assertEqual(len(s['comparisons']),4);self.assertEqual(s['capture_freshness'],'historical_original_batch_window_only');self.assertFalse(s['source_authenticated']);self.assertFalse(s['current_site_verified']);self.assertFalse(s['authorized']);self.assertFalse(s['promoted'])
  for v in s['comparisons']:
   self.assertEqual(v['changed_pixels'],1392);self.assertEqual(v['changed_in_protected_pixels'],0);self.assertEqual(v['changed_in_permitted_pixels'],1392);self.assertEqual(v['result'],'within_permitted_region');self.assertGreater(v['permitted_pixels'],0);self.assertEqual(v['total_pixels'],v['width_px']*v['height_px'])
  f=self.focus_summary;self.assertEqual(f['contract_fixture_outcome'],'fail')
  for v in f['comparisons']:
   self.assertIsNone(v['permitted_region']);self.assertEqual(v['permitted_pixels'],0);self.assertEqual(v['changed_pixels'],v['changed_in_protected_pixels'])
   self.assertEqual(v['result'],'protected_change' if v['capture_state']=='keyboard' else 'unchanged')
   self.assertTrue(v['changed_pixels']>0 if v['capture_state']=='keyboard' else v['changed_pixels']==0)
 def test_reencoded_source_pixels_are_exact_and_maps_match(self):
  for model,rev in [(self.approved,'approved-cta'),(self.focus,'focus-loss')]:
   for v in model['views']:
    w,h=v['width_px'],v['height_px'];suffix=v['viewport']+'-'+v['capture_state']+'.png'
    for role,original in [('baseline','base'),('candidate',rev)]:
     with Image.open(io.BytesIO(decode(v['images'][role]))) as actual,Image.open(BUNDLE/(original+'-'+suffix)) as expected:
      self.assertEqual(actual.size,(w,h));self.assertEqual(actual.mode,'RGB');self.assertEqual(actual.tobytes(),expected.convert('RGB').tobytes());self.assertEqual(actual.info,{})
    for k in ('difference','regions'):
     with Image.open(io.BytesIO(decode(v['images'][k]))) as derived:self.assertEqual(derived.size,(w,h));self.assertEqual(derived.mode,'RGB');self.assertEqual(derived.info,{})
 def test_private_pin_never_exported_and_html_no_external_network(self):
  html=c._render(self.approved);short=json.dumps(self.approved_summary);self.assertNotIn(c.PINNED_BATCH_SHA256,html);self.assertNotIn(c.PINNED_BATCH_SHA256,short);self.assertNotIn(str(BUNDLE),html);self.assertNotIn('images',short);self.assertNotIn('data:image/png',short);self.assertNotIn(KEY.decode(),html)
  self.assertIn("img-src data:",html);self.assertIn("connect-src 'none'",html);self.assertIn("object-src 'none'",html);self.assertIn('disabled>Promote unavailable',html);self.assertNotIn('https://',html)
  self.assertEqual(len({x['comparison_alias'] for x in self.approved_summary['comparisons']}),4);self.assertNotEqual(self.approved_summary['comparison_set_alias'],self.focus_summary['comparison_set_alias'])
  self.assertTrue(all(re.fullmatch(r'CMP-[a-f0-9]{24}',x['comparison_alias']) for x in self.approved_summary['comparisons']))
 @unittest.skipUnless(shutil.which('node'),'Node unavailable for deterministic DOM harness')
 def test_actual_js_select_zoom_toggle_and_export(self):
  with tempfile.TemporaryDirectory() as tmp:
   for model in (self.approved,self.focus):
    p=Path(tmp)/'model.json';p.write_text(json.dumps(model));run=subprocess.run(['node',str(ROOT/'tests/comparison_dom_harness.js'),str(p),str(c.STATIC/'compare.js')],capture_output=True,text=True);self.assertEqual(run.returncode,0,run.stderr);self.assertIn('DOM_FIXTURE_OK',run.stdout)
 def test_real_cli_preview_and_summary(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'new';run=subprocess.run(['python3','-m','design_contract.comparison','--bundle',str(BUNDLE),'--expected-batch-sha256',c.PINNED_BATCH_SHA256,'--revision','focus-loss','--output',str(p)],cwd=ROOT,capture_output=True,text=True);self.assertEqual(run.returncode,0,run.stderr);result=json.loads((p/'comparison.json').read_text());self.assertEqual(result['contract_fixture_outcome'],'fail');self.assertEqual(len(result['comparisons']),4);self.assertTrue((p/'comparison.html').is_file())

if __name__=='__main__':unittest.main()
