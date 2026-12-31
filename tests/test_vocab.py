"""Closed explicit labels only; no user labels, arbitrary token keys or selectors."""
import copy
import json
import unittest
from dataclasses import replace
from design_contract import (FieldKey,FieldValue,Snapshot,BaselineLock,IntentScope,bind_fixture_finding,public_report,value_digest)
from design_contract.core import PUBLIC_FIELDS,PUBLIC_RULES
from design_contract.audit import FIELDS,RULES,normalize_report

class ClosedVocabularyTests(unittest.TestCase):
    def test_exact_safe_vocab_and_unknown_token_aliased(self):
        self.assertEqual(set(FIELDS),set(PUBLIC_FIELDS))
        self.assertEqual(set(RULES),set(PUBLIC_RULES))
        vals=(FieldValue(FieldKey("v","c","layout.rect"),"rule.exact_layout",value_digest({"x":0})),
              FieldValue(FieldKey("v","c","token.private_secret_marker"),"rule.private_secret_marker",value_digest("hidden")))
        b=Snapshot("site","base","p",vals)
        c=replace(b,revision="candidate")
        lock=BaselineLock.from_snapshot(b)
        intent=IntentScope(lock.digest,c.revision,())
        fs=tuple(bind_fixture_finding(lock,b,c,intent,f.key,f.rule_id,"pass","fixture") for f in vals)
        report=public_report(lock,b,c,intent,fs,alias_key=b"Z"*32)
        s=json.dumps(report)
        self.assertIn("layout.rect",s);self.assertNotIn("private_secret_marker",s)
        projected=normalize_report(report,alias_key=b"K"*32)
        self.assertNotIn("private_secret_marker",json.dumps(projected))
        bad=copy.deepcopy(report)
        bad["targets"][0]["fields"][0]["field_id"]="token.private_secret_marker"
        with self.assertRaises(ValueError):normalize_report(bad,alias_key=b"K"*32)

if __name__=="__main__":unittest.main()
