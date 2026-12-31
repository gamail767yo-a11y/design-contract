"""Render a bounded, read-only Design Contract v1 fixture report.

Consumes only the core's public synthetic report, then re-aliases every opaque
identifier with a fresh per-view HMAC key. No raw metadata, user site, actual
screen capture, pixel bytes, promotion, network, or action surface.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets

SCHEMA="design-contract.report.v1"
STATIC=Path(__file__).with_name("static")
OPAQUE=re.compile(r"dc-[0-9a-f]{32}\Z",re.ASCII)
MAX_JSON=2*1024*1024
MAX_TARGETS=256
MAX_FIELDS=4096
STATES={"pass","fail","unknown"}
CHANGES={"unchanged","intended","outside_scope","unknown"}
# Closed public semantic vocabulary from core. Other core fields/rules must be
# opaque dc-* aliases, not raw paths, token names, selectors, or input names.
FIELDS={'token.spacing': 'Spacing', 'token.color': 'Color token', 'token.background_color': 'Background color', 'token.font_size': 'Font size', 'token.font_weight': 'Font weight', 'token.radius': 'Corner radius', 'semantic.role': 'Fixture semantic role', 'semantic.focus_visible': 'Focus indicator', 'semantic.text': 'Text content', 'semantic.tag': 'DOM tag', 'layout.visible': 'DOM visibility', 'layout.rect': 'Component geometry', 'layout.intersects_viewport': 'Viewport intersection', 'layout.fully_in_viewport': 'Inside viewport', 'layout.display': 'Display mode', 'layout.viewport_width': 'Viewport width', 'layout.viewport_height': 'Viewport height', 'layout.scroll_width': 'Document scroll width', 'layout.scroll_height': 'Document scroll height', 'layout.scroll_x': 'Horizontal scroll offset', 'layout.scroll_y': 'Vertical scroll offset', 'keyboard.keyboard_focused': 'Keyboard focus', 'keyboard.focus_visible': 'Focus-visible state', 'keyboard.outline_style': 'Focus outline style', 'keyboard.outline_width': 'Focus outline width', 'keyboard.outline_color': 'Focus outline color', 'keyboard.outline_offset': 'Focus outline offset', 'keyboard.first_tab_target': 'First Tab target', 'keyboard.scroll_x': 'Keyboard horizontal scroll', 'keyboard.scroll_y': 'Keyboard vertical scroll', 'screenshot.region': 'Visual region'}
CATEGORIES={'token.spacing': 'token', 'token.color': 'token', 'token.background_color': 'token', 'token.font_size': 'token', 'token.font_weight': 'token', 'token.radius': 'token', 'semantic.role': 'semantic', 'semantic.focus_visible': 'semantic', 'semantic.text': 'semantic', 'semantic.tag': 'semantic', 'layout.visible': 'other', 'layout.rect': 'other', 'layout.intersects_viewport': 'other', 'layout.fully_in_viewport': 'other', 'layout.display': 'other', 'layout.viewport_width': 'other', 'layout.viewport_height': 'other', 'layout.scroll_width': 'other', 'layout.scroll_height': 'other', 'layout.scroll_x': 'other', 'layout.scroll_y': 'other', 'keyboard.keyboard_focused': 'semantic', 'keyboard.focus_visible': 'semantic', 'keyboard.outline_style': 'semantic', 'keyboard.outline_width': 'semantic', 'keyboard.outline_color': 'semantic', 'keyboard.outline_offset': 'semantic', 'keyboard.first_tab_target': 'semantic', 'keyboard.scroll_x': 'semantic', 'keyboard.scroll_y': 'semantic', 'screenshot.region': 'visual'}
RULES={'rule.focus', 'rule.pixel', 'rule.font_size', 'rule.font_weight', 'rule.exact_layout', 'rule.role', 'rule.radius', 'rule.spacing', 'rule.exact_text', 'rule.exact_tag', 'rule.exact_keyboard', 'rule.color'}
REASON_STATUS={
 "protected_changed":"fail","intent_value_mismatch":"fail","rule_failed":"fail",
 "rule_unknown":"unknown","missing_rule_evidence":"unknown","missing_candidate_field":"fail",
 "missing_candidate_target":"fail","unplanned_candidate_field":"fail","candidate_incomplete":"unknown",
 "intended_change":"pass","preserved":"pass","rule_identity_changed":"fail","missing_target_evidence":"unknown"
}
OUTSIDE={"protected_changed","intent_value_mismatch","missing_candidate_field","missing_candidate_target",
         "unplanned_candidate_field","rule_identity_changed"}
TOP={"schema","mode","authorized","promoted","site_id","baseline_revision","candidate_revision","baseline_digest",
     "intent_digest","outcome","violations","targets"}
TARGET={"viewport_id","component_id","viewport_width_px","viewport_height_px","outcome","fields"}
FIELD={"field_id","rule_id","status","reason","change"}
VIOLATION={"viewport_id","component_id","field_id","status","reason"}


def _exact(x,keys):
    if type(x) is not dict or set(x)!=keys:raise ValueError("invalid public report shape")


def _opaque(x):
    if type(x) is not str or not OPAQUE.fullmatch(x):raise ValueError("invalid public report alias")
    return x


def _named(x,known):
    if type(x) is str and x in known:return x
    return _opaque(x)


def _enum(x,known):
    if type(x) is not str or x not in known:raise ValueError("invalid public report enum")
    return x


def _rows(x,limit,*,nonempty=False):
    if type(x) is not list or len(x)>limit or nonempty and not x or any(type(r) is not dict for r in x):
        raise ValueError("invalid public report rows")
    return x


def _aggregate(xs):
    values=list(xs)
    return "fail" if "fail" in values else "unknown" if not values or "unknown" in values else "pass"


def _dimensions(w,h):
    if w is None and h is None:return (None,None)
    if type(w) is not int or type(h) is not int or not 1<=w<=16384 or not 1<=h<=16384:
        raise ValueError("invalid viewport dimensions")
    return w,h


def normalize_report(report,*,alias_key=None):
    _exact(report,TOP)
    if (report["schema"]!=SCHEMA or report["mode"]!="offline_fixture" or
        report["authorized"] is not False or report["promoted"] is not False):
        raise ValueError("expected unauthorized offline fixture report")
    raw={k:_opaque(report[k]) for k in ("site_id","baseline_revision","candidate_revision","baseline_digest","intent_digest")}
    if raw["baseline_revision"]==raw["candidate_revision"]:
        raise ValueError("candidate revision must differ from baseline")
    outcome=_enum(report["outcome"],STATES)
    # Never treat an externally supplied alias-shaped ID as a safe string.
    # Wrap the core's opaque aliases in a new per-view namespace anyway.
    key=secrets.token_bytes(32) if alias_key is None else alias_key
    if type(key) is not bytes or len(key)!=32:raise ValueError("expected 32-byte alias key")
    aliases,reverse={},{}
    def alias(domain,*parts):
        v=(domain,*parts)
        if v not in aliases:
            payload=json.dumps(("design-contract-viewer-v1",raw["site_id"],*v),ensure_ascii=True,separators=(",",":")).encode("ascii")
            token=domain+"-"+hmac.new(key,payload,hashlib.sha256).hexdigest()[:20]
            if token in reverse and reverse[token]!=v:raise ValueError("opaque alias collision")
            reverse[token]=v;aliases[v]=token
        return aliases[v]
    seen=set();dims={};targets=[];pending_violations=set();count=0
    for t in _rows(report["targets"],MAX_TARGETS,nonempty=True):
        _exact(t,TARGET)
        v,c=_opaque(t["viewport_id"]),_opaque(t["component_id"])
        if (v,c) in seen:raise ValueError("duplicate viewport/component")
        seen.add((v,c))
        wh=_dimensions(t["viewport_width_px"],t["viewport_height_px"])
        if v in dims and dims[v]!=wh:raise ValueError("inconsistent viewport dimensions")
        dims[v]=wh
        fields=[];field_ids=set()
        for f in _rows(t["fields"],MAX_FIELDS,nonempty=True):
            _exact(f,FIELD)
            field=_named(f["field_id"],FIELDS);rule=_named(f["rule_id"],RULES)
            if field in field_ids:raise ValueError("duplicate field identity")
            field_ids.add(field);count+=1
            if count>MAX_FIELDS:raise ValueError("fixture report capacity")
            st=_enum(f["status"],STATES);reason=_enum(f["reason"],REASON_STATUS);change=_enum(f["change"],CHANGES)
            if REASON_STATUS[reason]!=st or ((reason in OUTSIDE)!=(change=="outside_scope")):
                raise ValueError("inconsistent status and scope")
            if (reason=="preserved" and change!="unchanged" or reason=="intended_change" and change!="intended" or
                reason=="candidate_incomplete" and change=="outside_scope" or
                change=="unknown" and reason not in {"candidate_incomplete","missing_target_evidence"} or
                reason=="missing_target_evidence" and change!="unknown"):
                raise ValueError("inconsistent recorded field change")
            if st!="pass":pending_violations.add((v,c,field,st,reason))
            fields.append({"field_id":field if field in FIELDS else alias("FLD",field),
                "field_label":FIELDS.get(field,"Other recorded field"),
                "category":CATEGORIES.get(field,"other"),
                "rule_id":rule if rule in RULES else alias("RULE",rule),"status":st,"reason":reason,"change":change})
        target_outcome=_enum(t["outcome"],STATES)
        if target_outcome!=_aggregate(f["status"] for f in fields):raise ValueError("inconsistent target outcome")
        missing=all(f["reason"] in {"missing_candidate_target","missing_target_evidence"} for f in fields)
        targets.append({"viewport_id":alias("VP",v),"component_id":alias("CMP",c),
                        "target_alias":alias("TGT",v,c),"viewport_width_px":wh[0],"viewport_height_px":wh[1],
                        "outcome":target_outcome,"fields":fields,"candidate_fields_missing":missing})
    observed=set()
    for a in _rows(report["violations"],MAX_FIELDS):
        _exact(a,VIOLATION)
        ref=(_opaque(a["viewport_id"]),_opaque(a["component_id"]),_named(a["field_id"],FIELDS),
             _enum(a["status"],{"fail","unknown"}),_enum(a["reason"],REASON_STATUS))
        if ref in observed:raise ValueError("duplicate non-pass field reference")
        observed.add(ref)
    if observed!=pending_violations or _aggregate(t["outcome"] for t in targets)!=outcome:
        raise ValueError("inconsistent aggregate or violation inventory")
    return {"schema":SCHEMA,"mode":"offline_fixture","authorized":False,"promoted":False,"outcome":outcome,
            "site_id":alias("SITE",raw["site_id"]),
            "baseline_revision":alias("REV",raw["baseline_revision"]),
            "candidate_revision":alias("REV",raw["candidate_revision"]),
            "baseline_digest":alias("LOCK",raw["baseline_digest"]),
            "intent_digest":alias("INTENT",raw["intent_digest"]),
            "targets":targets,"identity_mode":"opaque_per_view"}


def render_audit(report,*,alias_key=None):
    model=normalize_report(report,alias_key=alias_key)
    data=json.dumps(model,ensure_ascii=True,separators=(",",":"),allow_nan=False)
    data=data.replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    script=(STATIC/"audit.js").read_text(encoding="utf-8")
    css=(STATIC/"audit.css").read_text(encoding="utf-8")
    template=(STATIC/"audit.html").read_text(encoding="utf-8")
    digest=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return template.replace("{{HASH}}",digest).replace("{{CSS}}",css).replace("{{SCRIPT}}",script).replace("{{MODEL}}",data)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args(argv)
    try:
        with a.report.open("rb") as stream:blob=stream.read(MAX_JSON+1)
        if len(blob)>MAX_JSON:raise ValueError("fixture report too large")
        page=render_audit(json.loads(blob))
        with a.output.open("x",encoding="utf-8") as stream:stream.write(page)
    except (OSError,ValueError):
        parser.exit(2,"design contract audit: invalid or unsupported public fixture report\n")
    print("Offline Design Contract audit written.")
    return 0


if __name__=="__main__":raise SystemExit(main())
