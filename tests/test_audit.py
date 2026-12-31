import base64
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from design_contract.audit import normalize_report,render_audit,STATIC,SCHEMA


def opaque(n):
    return f"dc-{n:032x}"


def field(key,rule,status="pass",reason="preserved",change="unchanged"):
    return {"field_id":key,"rule_id":rule,"status":status,"reason":reason,"change":change}


def fixture(kind="fail"):
    fields=[field("screenshot.region","rule.pixel"),field("semantic.focus_visible","rule.focus"),
            field("semantic.role","rule.role"),field("token.color","rule.color"),field("token.spacing","rule.spacing")]
    r={"schema":SCHEMA,"mode":"offline_fixture","authorized":False,"promoted":False,
       "site_id":opaque(100),"baseline_revision":opaque(101),"candidate_revision":opaque(102),
       "baseline_digest":opaque(103),"intent_digest":opaque(104),"outcome":kind,"targets":[],"violations":[]}
    for i in range(4):
        t={"viewport_id":opaque(1 if i<2 else 2),"component_id":opaque(11+i%2),"viewport_width_px":1440 if i<2 else 390,
           "viewport_height_px":900 if i<2 else 844,"outcome":"pass","fields":copy.deepcopy(fields)}
        r["targets"].append(t)
    r["targets"][3]["fields"][-1].update(status="pass",reason="intended_change",change="intended")
    if kind=="fail":
        r["targets"][0]["fields"][1].update(status="fail",reason="protected_changed",change="outside_scope")
    elif kind=="unknown":
        r["targets"][0]["fields"][1].update(status="unknown",reason="missing_rule_evidence",change="unchanged")
    elif kind=="missing":
        for i,t in enumerate(r["targets"]):
            for f in t["fields"]:
                f.update(status="unknown",reason="missing_target_evidence" if i>=2 else "candidate_incomplete",change="unknown" if i>=2 else "unchanged")
        r["outcome"]="unknown"
    for t in r["targets"]:
        states={f["status"] for f in t["fields"]}
        t["outcome"]="fail" if "fail" in states else "unknown" if "unknown" in states else "pass"
        for f in t["fields"]:
            if f["status"]!="pass":
                r["violations"].append({"viewport_id":t["viewport_id"],"component_id":t["component_id"],"field_id":f["field_id"],
                                       "status":f["status"],"reason":f["reason"]})
    return r


def model(html):
    return json.loads(html.split('<script type="application/json" id="audit-model">',1)[1].split("</script>",1)[0])


class AuditTests(unittest.TestCase):
    def test_actual_fixture_counts_and_missing_viewport(self):
        for kind,actual,expected in [("pass","pass",(20,0,0)),("fail","fail",(19,1,0)),("unknown","unknown",(19,0,1)),("missing","unknown",(0,0,20))]:
            m=normalize_report(fixture(kind));self.assertEqual(m["outcome"],actual)
            fields=[f for t in m["targets"] for f in t["fields"]]
            self.assertEqual(tuple(sum(f["status"]==s for f in fields) for s in ["pass","fail","unknown"]),expected)
            missing=[t for t in m["targets"] if t["candidate_fields_missing"]]
            self.assertEqual([t["viewport_width_px"] for t in missing],[390,390] if kind=="missing" else [])

    def test_privacy_re_alias_stable_only_given_key(self):
        r=fixture()
        r["targets"][1]["fields"][0]["field_id"]=opaque(300)
        r["targets"][1]["fields"][0]["rule_id"]=opaque(301)
        key=bytes(range(32));html=render_audit(r,alias_key=key)
        self.assertEqual(html,render_audit(r,alias_key=key))
        self.assertNotEqual(render_audit(r),render_audit(r))
        for raw in [*r.values(),opaque(1),opaque(2),opaque(11),opaque(12),opaque(300),opaque(301)]:
            if isinstance(raw,str) and raw.startswith("dc-"):self.assertNotIn(raw,html)
        self.assertNotIn(key.hex(),html)
        self.assertNotIn(base64.b64encode(key).decode(),html)
        m=model(html)
        self.assertEqual(m["targets"][0]["viewport_id"],m["targets"][1]["viewport_id"])
        self.assertNotEqual(m["targets"][0]["viewport_id"],m["targets"][2]["viewport_id"])
        self.assertEqual(m["targets"][0]["component_id"],m["targets"][2]["component_id"])
        self.assertEqual(m["targets"][1]["fields"][0]["category"],"other")
        self.assertRegex(m["targets"][1]["fields"][0]["field_id"],r"^FLD-[a-f0-9]{20}$")

    def test_projected_scope_and_invalid_reports(self):
        changes=[
            lambda s:s.update(authorized=True),
            lambda s:s.update(promoted=True),
            lambda s:s.update(mode="live"),
            lambda s:s.update(outcome="pass"),
            lambda s:s.update(baseline_revision="123456:secretToken"),
            lambda s:s.update(candidate_revision=s["baseline_revision"]),
            lambda s:s["targets"][1].update(viewport_width_px=999),
            lambda s:s["targets"][0].update(outcome="pass"),
            lambda s:s["targets"][0]["fields"][0].update(field_id="123456:fakeToken"),
            lambda s:s["targets"][0]["fields"][0].update(rule_id="/secret/path"),
            lambda s:s["targets"][0]["fields"][0].update(reason="arbitrary raw text"),
            lambda s:s["targets"][0]["fields"][0].update(status="pass",change="outside_scope",reason="preserved"),
            lambda s:s["targets"].append(s["targets"][0]),
            lambda s:s["targets"][0]["fields"].append(s["targets"][0]["fields"][0]),
            lambda s:s["violations"].clear(),
            lambda s:s["violations"].append(s["violations"][0]),
            lambda s:s.update(raw_data="must not pass")
        ]
        for mutate in changes:
            r=fixture();mutate(r)
            with self.subTest(mutate=mutate):
                with self.assertRaises(ValueError):render_audit(r)

    def test_alias_collision_fails_closed(self):
        class Constant:
            def hexdigest(self):return "a"*64
        with patch("design_contract.audit.hmac.new",return_value=Constant()):
            with self.assertRaises(ValueError):normalize_report(fixture())

    def test_csp_and_no_action(self):
        html=render_audit(fixture())
        digest=base64.b64encode(hashlib.sha256((STATIC/"audit.js").read_bytes()).digest()).decode()
        self.assertIn("script-src 'sha256-"+digest+"'",html)
        for directive in ["connect-src 'none'","img-src 'none'","frame-src 'none'","object-src 'none'","form-action 'none'"]:
            self.assertIn(directive,html)
        self.assertIn('disabled class="button">Promote candidate unavailable',html)
        self.assertNotIn('src="http',html)
        self.assertNotIn('href="http',html)
        self.assertFalse(model(html)["authorized"]);self.assertFalse(model(html)["promoted"])

    def test_mobile_filter_has_44px_minimum_width_and_height(self):
        css=(STATIC/"audit.css").read_text()
        desktop,mobile=css.split("@media(max-width:640px)",1)
        mobile,compact=mobile.split("@media(max-width:345px)",1)
        # The smallest filter label previously rendered 29.86/27.86px wide.
        # Keep desktop styles unchanged; mobile min-width persists at 320px.
        self.assertRegex(desktop,r"\.filter\{[^}]*min-height:33px\}")
        self.assertNotRegex(desktop,r"\.filter\{[^}]*min-width:44px")
        self.assertIn(".filter,.button{min-height:44px}",mobile)
        self.assertRegex(mobile,r"\.filter\{min-width:44px;")
        self.assertIn("flex-wrap:wrap",desktop)
        self.assertNotRegex(compact,r"\.filter\{[^}]*min-width:")
        self.assertIn(".filter{min-width:44px;",render_audit(fixture()))

    def test_cli_no_overwrite_and_generic_error(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);source=p/"report.json";source.write_text(json.dumps(fixture()));out=p/"preview.html"
            cmd=[sys.executable,"-B","-m","design_contract.audit","--report",str(source),"--output",str(out)]
            a=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(a.returncode,0,a.stderr)
            before=out.read_bytes();a=subprocess.run(cmd,capture_output=True,text=True);self.assertNotEqual(a.returncode,0)
            self.assertEqual(out.read_bytes(),before)
            r=fixture();r["site_id"]="private-token-never-echo";source.write_text(json.dumps(r))
            bad=p/"bad.html";a=subprocess.run(cmd[:-1]+[str(bad)],capture_output=True,text=True)
            self.assertNotEqual(a.returncode,0);self.assertFalse(bad.exists());self.assertNotIn("private-token-never-echo",a.stderr)

    @unittest.skipUnless(shutil.which("node"),"Node required for deterministic DOM execution")
    def test_production_dom_four_outcomes(self):
        with tempfile.TemporaryDirectory() as d:
            for kind in ("pass","fail","unknown","missing"):
                p=Path(d)/f"{kind}.json";p.write_text(json.dumps(normalize_report(fixture(kind))))
                command=["node",str(Path(__file__).with_name("audit_dom_harness.js")),str(p),str(STATIC/"audit.js")]
                if kind=="missing":command.append("missing-viewport")
                result=subprocess.run(command,capture_output=True,text=True)
                self.assertEqual(result.returncode,0,(kind,result.stderr))
                self.assertIn("DOM PASS",result.stdout)


if __name__=="__main__":unittest.main()
