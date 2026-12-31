"""Intent-scoped existing UI regression gate for selected offline fixtures.

The immutable baseline and exact intended field value are local fixture
contracts, NOT owner approval, authentication, live deployment or authority.
Fixture comparators pass complete exact-bound evidence into evaluate(). The
gate never executes user code, opens a browser, rewrites CSS or performs I/O.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from hmac import new as hmac_new
import json
import re
import secrets

_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z",re.ASCII)
_SHA=re.compile(r"[0-9a-f]{64}\Z",re.ASCII)
MAX_FIELDS=2048
MAX_VALUE_NODES=1024
MAX_VALUE_BYTES=16*1024
MAX_VERSION=2**53-1
STATES=frozenset(("pass","fail","unknown"))
SCHEMA="design-contract.report.v1"
# Public labels are a closed vocabulary; arbitrary caller IDs are aliases.
PUBLIC_FIELDS=frozenset(('keyboard.first_tab_target', 'keyboard.focus_visible', 'keyboard.keyboard_focused', 'keyboard.outline_color', 'keyboard.outline_offset', 'keyboard.outline_style', 'keyboard.outline_width', 'keyboard.scroll_x', 'keyboard.scroll_y', 'layout.display', 'layout.fully_in_viewport', 'layout.intersects_viewport', 'layout.rect', 'layout.scroll_height', 'layout.scroll_width', 'layout.scroll_x', 'layout.scroll_y', 'layout.viewport_height', 'layout.viewport_width', 'layout.visible', 'screenshot.region', 'semantic.focus_visible', 'semantic.role', 'semantic.tag', 'semantic.text', 'token.background_color', 'token.color', 'token.font_size', 'token.font_weight', 'token.radius', 'token.spacing'))
PUBLIC_RULES=frozenset(('rule.color', 'rule.exact_keyboard', 'rule.exact_layout', 'rule.exact_tag', 'rule.exact_text', 'rule.focus', 'rule.font_size', 'rule.font_weight', 'rule.pixel', 'rule.radius', 'rule.role', 'rule.spacing'))

class ContractError(ValueError):
    """Fixed code only, never echo untrusted values, IDs or source content."""

def canonical_id(v):
    if type(v) is not str or not _ID.fullmatch(v):raise ContractError("invalid_identity")
    return v

def digest_id(v):
    if type(v) is not str or not _SHA.fullmatch(v):raise ContractError("invalid_digest")
    return v

def integer(v,lo,hi):
    if type(v) is not int or not lo<=v<=hi:raise ContractError("invalid_integer")
    return v

def _json(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def _sha(v):return sha256(_json(v)).hexdigest()

def value_digest(value):
    """Type-preserving bounded selected value; no repr, float, paths or I/O.

    Use explicit integers/strings/bools/lists/ASCII canonical-key dicts only.
    Normalize units, colors and role with the selected comparator before this
    bridge. No guess about equivalence of raw CSS. None only for explicitly
    recorded absent scalar, not implicit evidence.
    """
    nodes=0
    scalar_bytes=0
    def charge(n):
        nonlocal scalar_bytes
        scalar_bytes+=n
        if scalar_bytes>MAX_VALUE_BYTES:raise ContractError("value_capacity")
    def check(x,depth):
        nonlocal nodes
        nodes+=1
        if nodes>MAX_VALUE_NODES or depth>8:raise ContractError("value_capacity")
        t=type(x)
        if t is str:
            if len(x)>4096:raise ContractError("value_capacity")
            charge(len(_json(x)))
        elif t is int:integer(x,-MAX_VERSION,MAX_VERSION);charge(20)
        elif t is bool or x is None:charge(5)
        elif t is list:
            if len(x)>MAX_VALUE_NODES:raise ContractError("value_capacity")
            charge(len(x)+2)
            for item in x:check(item,depth+1)
        elif t is dict:
            if len(x)>MAX_VALUE_NODES:raise ContractError("value_capacity")
            charge(2*len(x)+2)
            for k,v in x.items():canonical_id(k);charge(len(k)+2);check(v,depth+1)
        else:raise ContractError("unsupported_value_type")
    check(value,0)
    raw=_json(value)
    if len(raw)>MAX_VALUE_BYTES:raise ContractError("value_capacity")
    return sha256(raw).hexdigest()

@dataclass(frozen=True,slots=True,order=True)
class FieldKey:
    viewport_id:str
    component_id:str
    field_id:str
    def __post_init__(self):
        for v in (self.viewport_id,self.component_id,self.field_id):canonical_id(v)

@dataclass(frozen=True,slots=True)
class FieldValue:
    key:FieldKey
    rule_id:str
    value_sha256:str
    def __post_init__(self):
        if type(self.key) is not FieldKey:raise ContractError("invalid_field_key")
        canonical_id(self.rule_id);digest_id(self.value_sha256)

@dataclass(frozen=True,slots=True,order=True)
class ViewportSpec:
    viewport_id:str
    width_px:int
    height_px:int
    def __post_init__(self):
        canonical_id(self.viewport_id)
        integer(self.width_px,1,16384);integer(self.height_px,1,16384)

@dataclass(frozen=True,slots=True)
class Snapshot:
    site_id:str
    revision:str
    profile_id:str
    fields:tuple[FieldValue,...]
    complete:bool=True
    viewports:tuple[ViewportSpec,...]=()
    def __post_init__(self):
        for v in (self.site_id,self.revision,self.profile_id):canonical_id(v)
        if type(self.complete) is not bool:raise ContractError("invalid_completeness")
        if type(self.fields) is not tuple or len(self.fields)>MAX_FIELDS or (self.complete and not self.fields):
            raise ContractError("invalid_field_inventory")
        if any(type(x) is not FieldValue for x in self.fields):raise ContractError("invalid_field_value")
        if len({x.key for x in self.fields})!=len(self.fields):raise ContractError("duplicate_field")
        if type(self.viewports) is not tuple or len(self.viewports)>64 or any(type(v) is not ViewportSpec for v in self.viewports):
            raise ContractError("invalid_viewport_inventory")
        ids={v.viewport_id for v in self.viewports}
        if len(ids)!=len(self.viewports):raise ContractError("duplicate_viewport")
        if ids and any(f.key.viewport_id not in ids for f in self.fields):raise ContractError("field_viewport_mismatch")
    @property
    def digest(self):
        return _sha({"schema":"design-contract.snapshot.v1","site_id":self.site_id,
            "revision":self.revision,"profile_id":self.profile_id,"complete":self.complete,
            "viewports":[asdict(v) for v in sorted(self.viewports)],
            "fields":[asdict(x) for x in sorted(self.fields,key=lambda x:x.key)]})

def _require_complete_baseline(snapshot):
    if type(snapshot) is not Snapshot or not snapshot.complete:
        raise ContractError("incomplete_baseline")
    declared={v.viewport_id for v in snapshot.viewports}
    covered={f.key.viewport_id for f in snapshot.fields}
    if declared and declared!=covered:
        raise ContractError("incomplete_baseline_viewport_coverage")

@dataclass(frozen=True,slots=True)
class BaselineLock:
    site_id:str
    revision:str
    profile_id:str
    version:int
    snapshot_sha256:str
    def __post_init__(self):
        for v in (self.site_id,self.revision,self.profile_id):canonical_id(v)
        integer(self.version,1,MAX_VERSION);digest_id(self.snapshot_sha256)
    @classmethod
    def from_snapshot(cls,snapshot,*,version=1):
        _require_complete_baseline(snapshot)
        return cls(snapshot.site_id,snapshot.revision,snapshot.profile_id,version,snapshot.digest)
    @property
    def digest(self):return _sha({"schema":"design-contract.baseline.v1",**asdict(self)})
    def verify(self,snapshot):
        _require_complete_baseline(snapshot)
        if (
            snapshot.site_id,snapshot.revision,snapshot.profile_id,snapshot.digest)!=(
            self.site_id,self.revision,self.profile_id,self.snapshot_sha256):
            raise ContractError("baseline_lock_mismatch")

@dataclass(frozen=True,slots=True)
class AllowedChange:
    key:FieldKey
    expected_candidate_value_sha256:str
    def __post_init__(self):
        if type(self.key) is not FieldKey:raise ContractError("invalid_field_key")
        digest_id(self.expected_candidate_value_sha256)

@dataclass(frozen=True,slots=True)
class IntentScope:
    baseline_lock_sha256:str
    candidate_revision:str
    changes:tuple[AllowedChange,...]
    def __post_init__(self):
        digest_id(self.baseline_lock_sha256);canonical_id(self.candidate_revision)
        if type(self.changes) is not tuple or len(self.changes)>MAX_FIELDS:
            raise ContractError("invalid_intent_inventory")
        if any(type(x) is not AllowedChange for x in self.changes):raise ContractError("invalid_intent_change")
        if len({x.key for x in self.changes})!=len(self.changes):raise ContractError("duplicate_intent_change")
    @property
    def digest(self):
        return _sha({"schema":"design-contract.intent.v1","baseline_lock_sha256":self.baseline_lock_sha256,
            "candidate_revision":self.candidate_revision,"changes":[asdict(x) for x in sorted(self.changes,key=lambda x:x.key)]})

@dataclass(frozen=True,slots=True)
class Finding:
    key:FieldKey
    rule_id:str
    status:str
    reason:str
    baseline_snapshot_sha256:str
    candidate_snapshot_sha256:str
    baseline_lock_sha256:str
    intent_sha256:str
    def __post_init__(self):
        if type(self.key) is not FieldKey:raise ContractError("invalid_field_key")
        canonical_id(self.rule_id);canonical_id(self.reason)
        if type(self.status) is not str or self.status not in STATES:raise ContractError("invalid_finding_status")
        for v in (self.baseline_snapshot_sha256,self.candidate_snapshot_sha256,
                  self.baseline_lock_sha256,self.intent_sha256):digest_id(v)


def bind_fixture_finding(lock,baseline,candidate,intent,key,rule_id,status,reason):
    """Bind an explicitly supplied result; not an independent proof by itself.

    Production must obtain a trusted, fresh comparator result and bind the
    exact capture inputs. A caller cannot turn this synthetic receipt into
    real approval. Separate evidence ledger owns freshness.
    """
    if type(lock) is not BaselineLock or type(baseline) is not Snapshot or type(candidate) is not Snapshot or type(intent) is not IntentScope:
        raise ContractError("invalid_contract")
    lock.verify(baseline)
    return Finding(key,rule_id,status,reason,baseline.digest,candidate.digest,lock.digest,intent.digest)


def _aggregate(states):
    s=set(states)
    return "fail" if "fail" in s else "unknown" if "unknown" in s or not s else "pass"


def evaluate(lock,baseline,candidate,intent,findings):
    """Deterministic selected baseline comparison, no side effects.

    Exact lock/intent/revision/profile and finding inventory are required.
    An intended delta must match its explicitly recorded expected value
    digest AND have a passing rule. New/removal or unapproved changes fail.
    A missing or unknown comparator never becomes pass. Structural incomplete
    candidates remain unknown unless another known violation fails. An
    invalid or foreign receipt rejects the request, not silently ignored.
    """
    if type(lock) is not BaselineLock or type(baseline) is not Snapshot or type(candidate) is not Snapshot or type(intent) is not IntentScope:
        raise ContractError("invalid_contract")
    lock.verify(baseline)
    if candidate.site_id!=lock.site_id or candidate.profile_id!=lock.profile_id or sorted(candidate.viewports)!=sorted(baseline.viewports):
        raise ContractError("candidate_scope_mismatch")
    if candidate.revision==lock.revision or candidate.revision!=intent.candidate_revision or intent.baseline_lock_sha256!=lock.digest:
        raise ContractError("intent_binding_mismatch")
    old={x.key:x for x in baseline.fields}; new={x.key:x for x in candidate.fields}
    planned={x.key:x.expected_candidate_value_sha256 for x in intent.changes}
    if any(k not in old or expected==old[k].value_sha256 for k,expected in planned.items()):
        raise ContractError("invalid_intended_change")
    if type(findings) is not tuple or len(findings)>MAX_FIELDS:
        raise ContractError("invalid_finding_inventory")
    bound={}; baseline_hash=baseline.digest; candidate_hash=candidate.digest
    intent_hash=intent.digest; lock_hash=lock.digest
    for f in findings:
        if type(f) is not Finding:raise ContractError("invalid_finding")
        if f.key in bound:raise ContractError("duplicate_finding")
        if (f.key not in old or f.key not in new or f.rule_id!=old[f.key].rule_id or
            (f.baseline_snapshot_sha256,f.candidate_snapshot_sha256,
             f.baseline_lock_sha256,f.intent_sha256)!=(baseline_hash,candidate_hash,lock_hash,intent_hash)):
            raise ContractError("finding_binding_mismatch")
        bound[f.key]=f
    grouped={}
    new_targets={(k.viewport_id,k.component_id) for k in new}
    dimensions={v.viewport_id:(v.width_px,v.height_px) for v in baseline.viewports}
    for k in sorted(old.keys()|new.keys()):
        a=old.get(k);b=new.get(k);f=bound.get(k)
        if a is None:
            status,reason,change="fail","unplanned_candidate_field","outside_scope"
        elif b is None:
            status,reason,change=("fail","missing_candidate_field" if (k.viewport_id,k.component_id) in new_targets else "missing_candidate_target","outside_scope") if candidate.complete else ("unknown","candidate_incomplete" if (k.viewport_id,k.component_id) in new_targets else "missing_target_evidence","unknown")
        elif a.rule_id!=b.rule_id:
            status,reason,change="fail","rule_identity_changed","outside_scope"
        else:
            changed=a.value_sha256!=b.value_sha256
            if k in planned and b.value_sha256!=planned[k]:
                status,reason,change="fail","intent_value_mismatch","outside_scope"
            elif changed and k not in planned:
                status,reason,change="fail","protected_changed","outside_scope"
            else:
                change="intended" if changed else "unchanged"
                if f is None:status,reason="unknown","missing_rule_evidence"
                elif f.status=="fail":status,reason="fail","rule_failed"
                elif f.status=="unknown":status,reason="unknown","rule_unknown"
                elif not candidate.complete:status,reason="unknown","candidate_incomplete"
                else:status,reason="pass","intended_change" if changed else "preserved"
        record={"field_id":k.field_id,"rule_id":(a or b).rule_id,"status":status,"reason":reason,"change":change}
        grouped.setdefault((k.viewport_id,k.component_id),[]).append(record)
    targets=[]
    for (v,c),fields in sorted(grouped.items()):
        w,h=dimensions.get(v,(None,None))
        targets.append({"viewport_id":v,"component_id":c,"viewport_width_px":w,"viewport_height_px":h,"outcome":_aggregate(x["status"] for x in fields),"fields":fields})
    violations=[{"viewport_id":t["viewport_id"],"component_id":t["component_id"],"field_id":f["field_id"],"status":f["status"],"reason":f["reason"]}
        for t in targets for f in t["fields"] if f["status"]!="pass"]
    return {"schema":SCHEMA,"mode":"offline_fixture","authorized":False,"promoted":False,
        "site_id":lock.site_id,"baseline_revision":lock.revision,"candidate_revision":candidate.revision,
        "baseline_digest":lock_hash,"intent_digest":intent_hash,
        "outcome":_aggregate(t["outcome"] for t in targets),"violations":violations,"targets":targets}


def public_report(lock,baseline,candidate,intent,findings,*,alias_key=None):
    """Generate a redacted fresh fixture report from validated typed inputs.

    Raw IDs and lock/intent digests are not exposed on the snapshot.
    Only closed-vocabulary semantic field/rule IDs remain display labels; all
    other field/rule labels are aliased. Never pass real user data. No hidden source data,
    screenshot bytes, capture payloads, token or key in the result.
    """
    if alias_key is None:alias_key=secrets.token_bytes(32)
    if type(alias_key) is not bytes or not 32<=len(alias_key)<=64:raise ContractError("invalid_alias_key")
    r=evaluate(lock,baseline,candidate,intent,findings)
    seen={}
    candidate_context_digest=candidate.digest
    def alias(kind,value):
        v=(kind,value)
        result="dc-"+hmac_new(alias_key,_json(["design-contract.public.v1",r["baseline_digest"],r["intent_digest"],candidate_context_digest,kind,value]),"sha256").hexdigest()[:32]
        if result in seen and seen[result]!=v:raise ContractError("public_alias_collision")
        seen[result]=v
        return result
    # Compute all aliases against same immutable report context before replacing.
    updates={k:alias(k,r[k]) for k in ("site_id","baseline_revision","candidate_revision","baseline_digest","intent_digest")}
    def safe_field(f):
        if f["field_id"] not in PUBLIC_FIELDS:f["field_id"]=alias("field",f["field_id"])
        if "rule_id" in f and f["rule_id"] not in PUBLIC_RULES:f["rule_id"]=alias("rule",f["rule_id"])
    for t in r["targets"]:
        t["viewport_id"]=alias("viewport",t["viewport_id"]);t["component_id"]=alias("component",t["component_id"])
        for f in t["fields"]:safe_field(f)
    for t in r["violations"]:
        t["viewport_id"]=alias("viewport",t["viewport_id"]);t["component_id"]=alias("component",t["component_id"])
        safe_field(t)
    r.update(updates)
    return r
