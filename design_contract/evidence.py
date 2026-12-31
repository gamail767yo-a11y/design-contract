"""Clean-room fixture-only Design Contract evidence coverage and freshness.

The supervisor explicitly selects locked baseline/candidate revisions, profile
and expected field digests. Receipt hashes attest consistent declared fixture
metadata, not authentic screenshots, DOM, evaluator identity, owner consent,
or actual code/site behavior. No file/browser/provider/network/merge action.

A newer partial/failing receipt supersedes the prior receipt for that target;
no cherry-picking across snapshots. A gap or conflicting replay cannot revive
an older green result. All required evidence must be exact, current and
fresh on both roles. Public projection exposes only scoped HMAC aliases and
fixed statuses; no raw location, field values, captures, IDs or digests.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import hmac
import json
import re
import secrets
from threading import RLock

MAX_REQUIREMENTS = 512
MAX_TARGETS = 128
MAX_FIELDS_PER_TARGET = 128
MAX_RECEIPTS = 4096
MAX_PER_STREAM = 1024
MAX_PENDING = 512
MAX_TIME = 2**53 - 1
MAX_FRESHNESS = 1_000_000_000
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_ROLES = frozenset(("baseline", "candidate"))
_SOURCES = {"baseline": "baseline_fixture_capture", "candidate": "candidate_fixture_comparison"}


class EvidenceError(ValueError):
    """Stable generic error; no raw metadata or fixture data in text."""
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _fail(code):
    raise EvidenceError(code) from None


def _id(value):
    return type(value) is str and bool(_ID.fullmatch(value))


def _digest(value):
    return type(value) is str and bool(_SHA.fullmatch(value))


def _integer(value, low=0, high=MAX_TIME):
    return type(value) is int and low <= value <= high


def _choice(value, options):
    return type(value) is str and value in options


def _json(value):
    try:
        return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                          allow_nan=False).encode("ascii")
    except (ValueError, TypeError, UnicodeError, RecursionError):
        _fail("invalid_fixture_metadata")


def _hash(value):
    return sha256(_json(value)).hexdigest()


@dataclass(frozen=True, slots=True)
class Requirement:
    """Expected digests from exact locked baseline and scoped fixture intent."""
    viewport_id: str
    component_id: str
    profile_id: str
    field_id: str
    rule_id: str
    baseline_snapshot_sha256: str
    candidate_snapshot_sha256: str
    baseline_value_sha256: str
    expected_candidate_sha256: str
    intent_kind: str = "preserve"

    def __post_init__(self):
        if not all(_id(v) for v in self.target + self.field):
            _fail("invalid_requirement_identity")
        if not all(_digest(v) for v in (self.baseline_snapshot_sha256,
                self.candidate_snapshot_sha256,self.baseline_value_sha256,self.expected_candidate_sha256)):
            _fail("invalid_requirement_digest")
        if not _choice(self.intent_kind, ("preserve", "change")):
            _fail("invalid_fixture_intent")
        if (self.intent_kind == "preserve") != (self.baseline_value_sha256 == self.expected_candidate_sha256):
            _fail("inconsistent_fixture_intent")

    @property
    def target(self):
        return self.viewport_id, self.component_id, self.profile_id

    @property
    def field(self):
        return self.field_id, self.rule_id


@dataclass(frozen=True, slots=True)
class ContractSpec:
    site_id: str
    baseline_revision: str
    candidate_revision: str
    baseline_lock_sha256: str
    intent_sha256: str
    owner_intent_id: str
    requirements: tuple[Requirement,...]
    simulated: bool = True

    def __post_init__(self):
        if (not all(_id(v) for v in (self.site_id,self.baseline_revision,self.candidate_revision,
                                     self.owner_intent_id)) or self.baseline_revision == self.candidate_revision
                or not all(_digest(v) for v in (self.baseline_lock_sha256,self.intent_sha256))
                or self.simulated is not True):
            _fail("invalid_fixture_contract")
        if type(self.requirements) is not tuple or not 1<=len(self.requirements)<=MAX_REQUIREMENTS:
            _fail("invalid_required_coverage")
        targets, profile_snapshots, seen = {}, {}, set()
        for req in self.requirements:
            if type(req) is not Requirement:
                _fail("invalid_requirement")
            Requirement.__post_init__(req)
            key=(*req.target,req.field_id)
            if key in seen:
                _fail("duplicate_required_field")
            seen.add(key)
            snapshots=(req.baseline_snapshot_sha256,req.candidate_snapshot_sha256)
            # Core Snapshot is profile-bound. Multiple viewports/components
            # under the same exact profile cannot silently pull different
            # baseline/candidate snapshots within one fixture contract.
            prior=targets.get(req.target)
            if prior and prior[0]!=snapshots:
                _fail("inconsistent_capture_snapshot")
            prior_profile=profile_snapshots.get(req.profile_id)
            if prior_profile is not None and prior_profile!=snapshots:
                _fail("inconsistent_profile_snapshot")
            profile_snapshots[req.profile_id]=snapshots
            count=1 if prior is None else prior[1]+1
            if count>MAX_FIELDS_PER_TARGET:
                _fail("required_field_capacity")
            targets[req.target]=(snapshots,count)
        if len(targets)>MAX_TARGETS:
            _fail("required_target_capacity")

    @property
    def contract_sha256(self):
        return _hash(("design-contract.fixture-spec.v1",asdict(self)))


def _copy_spec(spec):
    if type(spec) is not ContractSpec:
        _fail("invalid_fixture_contract")
    ContractSpec.__post_init__(spec)
    return ContractSpec(spec.site_id,spec.baseline_revision,spec.candidate_revision,
                        spec.baseline_lock_sha256,spec.intent_sha256,spec.owner_intent_id,
                        tuple(Requirement(**asdict(r)) for r in spec.requirements),spec.simulated)


@dataclass(frozen=True, slots=True)
class FieldObservation:
    field_id: str
    rule_id: str
    value_sha256: str | None

    def __post_init__(self):
        if not _id(self.field_id) or not _id(self.rule_id) or (
                self.value_sha256 is not None and not _digest(self.value_sha256)):
            _fail("invalid_field_observation")

    @property
    def field(self):
        return self.field_id,self.rule_id


@dataclass(frozen=True, slots=True)
class CaptureReceipt:
    """Private exact fixture receipt; role and revision cannot be interchanged."""
    contract_sha256: str
    site_id: str
    baseline_revision: str
    candidate_revision: str
    baseline_lock_sha256: str
    intent_sha256: str
    owner_intent_id: str
    role: str
    revision: str
    viewport_id: str
    component_id: str
    profile_id: str
    snapshot_sha256: str
    capture_sha256: str
    sequence: int
    captured_at: int
    source_type: str
    observations: tuple[FieldObservation,...]
    baseline_receipt_sha256: str | None
    receipt_sha256: str
    simulated: bool = True

    @property
    def target(self):
        return self.viewport_id,self.component_id,self.profile_id


def _receipt_payload(receipt):
    payload=asdict(receipt)
    payload.pop("receipt_sha256")
    return ("design-contract.fixture-capture.v1",payload)


def _validate_receipt(receipt, *, verify=True):
    if type(receipt) is not CaptureReceipt or receipt.simulated is not True:
        _fail("invalid_fixture_receipt")
    if (not all(_id(v) for v in (receipt.site_id,receipt.baseline_revision,receipt.candidate_revision,
                               receipt.owner_intent_id,receipt.revision,*receipt.target)) or
            not all(_digest(v) for v in (receipt.contract_sha256,receipt.baseline_lock_sha256,
                        receipt.intent_sha256,receipt.snapshot_sha256,receipt.capture_sha256,
                        receipt.receipt_sha256)) or not _choice(receipt.role,_ROLES) or
            type(receipt.source_type) is not str or receipt.source_type!=_SOURCES[receipt.role] or
            not _integer(receipt.sequence,1,MAX_PER_STREAM) or not _integer(receipt.captured_at)):
        _fail("invalid_fixture_receipt")
    if (receipt.role=="baseline" and receipt.baseline_receipt_sha256 is not None or
            receipt.role=="candidate" and not _digest(receipt.baseline_receipt_sha256)):
        _fail("invalid_baseline_receipt_reference")
    if (receipt.revision != (receipt.baseline_revision if receipt.role=="baseline" else
                             receipt.candidate_revision)):
        _fail("role_revision_mismatch")
    if type(receipt.observations) is not tuple or len(receipt.observations)>MAX_FIELDS_PER_TARGET:
        _fail("invalid_observation_inventory")
    fields=set()
    for obs in receipt.observations:
        if type(obs) is not FieldObservation:
            _fail("invalid_field_observation")
        FieldObservation.__post_init__(obs)
        if obs.field in fields:
            _fail("duplicate_field_observation")
        fields.add(obs.field)
    if verify and receipt.receipt_sha256!=_hash(_receipt_payload(receipt)):
        _fail("corrupt_receipt")


def _copy_receipt(receipt):
    _validate_receipt(receipt)
    payload=asdict(receipt)
    payload["observations"]=tuple(FieldObservation(**row) for row in payload["observations"])
    copied=CaptureReceipt(**payload)
    _validate_receipt(copied)
    return copied


def make_receipt(spec, *, role, viewport_id, component_id, profile_id, capture_sha256,
                 sequence, captured_at, observations, baseline_receipt_sha256=None):
    """Explicit selected fixture metadata; no screenshot or DOM acquisition."""
    frozen=_copy_spec(spec)
    target=(viewport_id,component_id,profile_id)
    if not all(_id(v) for v in target) or not _choice(role,_ROLES):
        _fail("unknown_capture_target")
    matching=next((r for r in frozen.requirements if r.target==target),None)
    if matching is None:
        _fail("unknown_capture_target")
    if type(observations) is not tuple or len(observations)>MAX_FIELDS_PER_TARGET:
        _fail("invalid_observation_inventory")
    snapshot=(matching.baseline_snapshot_sha256 if role=="baseline" else matching.candidate_snapshot_sha256)
    receipt=CaptureReceipt(frozen.contract_sha256,frozen.site_id,frozen.baseline_revision,
                           frozen.candidate_revision,frozen.baseline_lock_sha256,frozen.intent_sha256,
                           frozen.owner_intent_id,role,(frozen.baseline_revision if role=="baseline" else
                           frozen.candidate_revision),*target,snapshot,capture_sha256,sequence,
                           captured_at,_SOURCES[role],observations,baseline_receipt_sha256,"0"*64)
    _validate_receipt(receipt,verify=False)
    sealed=replace(receipt,receipt_sha256=_hash(_receipt_payload(receipt)))
    return _copy_receipt(sealed)


@dataclass(frozen=True, slots=True)
class ReceiptDecision:
    status: str
    reason: str
    receipt_sha256: str | None = None
    sequence: int | None = None
    duplicate: bool = False
    simulated: bool = True
    action_authorized: bool = False
    owner_authenticated: bool = False
    merge_allowed: bool = False


@dataclass(frozen=True, slots=True)
class FixtureFieldResult:
    """Private exact core mapping; never a UI/public alias or authority."""
    contract_sha256: str
    site_id: str
    baseline_revision: str
    candidate_revision: str
    baseline_lock_sha256: str
    intent_sha256: str
    owner_intent_id: str
    viewport_id: str
    component_id: str
    profile_id: str
    field_id: str
    rule_id: str
    baseline_snapshot_sha256: str
    candidate_snapshot_sha256: str
    baseline_receipt_sha256: str | None
    candidate_receipt_sha256: str | None
    status: str
    reason: str
    simulated: bool = True
    actual_site_verified: bool = False
    capture_authenticated: bool = False
    owner_authenticated: bool = False
    action_authorized: bool = False
    merge_allowed: bool = False



class _Stream:
    def __init__(self):
        self.events=[]
        # Only hashes of failed out-of-order receipts, bounded, no screenshot.
        self.pending={}
        self.forked=False
        self.capacity_hold=False

    @property
    def latest(self):
        return self.events[-1] if self.events else None


class EvidenceLedger:
    """Bounded in-memory per-role/target receipt history, no actual authority.

    Higher-sequence valid incomplete evidence is authoritative. A conflicting
    same-sequence declaration or capture-time conflict locks that stream until
    a new explicit contract/ledger is created; no silent reset or stale pass.
    Gaps can be filled only with the same pending exact receipt hashes.
    """

    def __init__(self, spec, *, max_age=120, max_receipts=MAX_RECEIPTS,
                 max_pending=MAX_PENDING):
        self._spec=_copy_spec(spec)
        self._contract_sha256=self._spec.contract_sha256
        if (not _integer(max_age,1,MAX_FRESHNESS) or not _integer(max_receipts,1,MAX_RECEIPTS)
                or not _integer(max_pending,1,MAX_PENDING)):
            _fail("invalid_ledger_capacity_or_freshness")
        self._max_age=max_age
        self._max_receipts=max_receipts
        self._max_pending=max_pending
        self._accepted=0
        self._pending_count=0
        self._now_floor=0
        self._targets={}
        for req in self._spec.requirements:
            self._targets.setdefault(req.target,{})[req.field]=req
        self._streams={(target,role):_Stream() for target in self._targets for role in _ROLES}
        self._lock=RLock()

    def _now(self,now):
        if not _integer(now) or now<self._now_floor:
            _fail("fixture_clock_rollback")
        self._now_floor=now

    def _validate_scope(self,receipt):
        spec=self._spec
        if (receipt.contract_sha256!=self._contract_sha256 or receipt.site_id!=spec.site_id or
                receipt.baseline_revision!=spec.baseline_revision or
                receipt.candidate_revision!=spec.candidate_revision or
                receipt.baseline_lock_sha256!=spec.baseline_lock_sha256 or
                receipt.intent_sha256!=spec.intent_sha256 or receipt.owner_intent_id!=spec.owner_intent_id):
            return "contract_scope_mismatch"
        reqs=self._targets.get(receipt.target)
        if reqs is None:
            return "unknown_capture_target"
        first=next(iter(reqs.values()))
        wanted=first.baseline_snapshot_sha256 if receipt.role=="baseline" else first.candidate_snapshot_sha256
        if receipt.snapshot_sha256!=wanted:
            return "snapshot_digest_mismatch"
        if any(obs.field not in reqs for obs in receipt.observations):
            return "unexpected_capture_field"
        return None

    @staticmethod
    def _rejected(reason):
        return ReceiptDecision("rejected",reason)

    def append(self, value, *, now):
        receipt=_copy_receipt(value)
        with self._lock:
            self._now(now)
            reason=self._validate_scope(receipt)
            if reason:
                return self._rejected(reason)
            if receipt.captured_at>now:
                return self._rejected("future_capture")
            stream=self._streams[receipt.target,receipt.role]
            if receipt.sequence<=len(stream.events):
                existing=stream.events[receipt.sequence-1]
                if existing==receipt:
                    return ReceiptDecision("duplicate","exact_receipt_replay",receipt.receipt_sha256,
                                           receipt.sequence,True)
                stream.forked=True
                return self._rejected("conflicting_receipt_replay")
            if stream.forked:
                return self._rejected("receipt_stream_conflict")
            if stream.capacity_hold:
                return self._rejected("receipt_capacity")
            if receipt.role=="candidate":
                base_stream=self._streams[receipt.target,"baseline"]
                baseline=base_stream.latest
                if (baseline is None or base_stream.forked or base_stream.pending or base_stream.capacity_hold
                        or receipt.baseline_receipt_sha256!=baseline.receipt_sha256 or
                        receipt.captured_at<baseline.captured_at):
                    return self._rejected("missing_or_mismatched_baseline_receipt")
            next_seq=len(stream.events)+1
            pending=stream.pending.get(receipt.sequence)
            if pending is not None and pending!=receipt.receipt_sha256:
                stream.forked=True
                return self._rejected("conflicting_pending_receipt")
            if receipt.sequence>next_seq:
                if pending is None:
                    if self._pending_count>=self._max_pending:
                        stream.capacity_hold=True
                        return self._rejected("receipt_pending_capacity")
                    stream.pending[receipt.sequence]=receipt.receipt_sha256
                    self._pending_count+=1
                return self._rejected("receipt_sequence_gap")
            if stream.latest is not None and receipt.captured_at<=stream.latest.captured_at:
                stream.forked=True
                return self._rejected("capture_time_conflict")
            if self._accepted>=self._max_receipts or len(stream.events)>=MAX_PER_STREAM:
                stream.capacity_hold=True
                return self._rejected("receipt_capacity")
            stream.events.append(receipt)
            self._accepted+=1
            if pending is not None:
                del stream.pending[receipt.sequence]
                self._pending_count-=1
            return ReceiptDecision("accepted","fixture_receipt_recorded",receipt.receipt_sha256,receipt.sequence)

    def _stream_problem(self,stream,role,now):
        if stream.forked:
            return role+"_receipt_conflict"
        if stream.capacity_hold:
            return role+"_receipt_capacity"
        if stream.pending:
            return role+"_receipt_gap"
        if stream.latest is None:
            return "missing_"+role+"_receipt"
        if now-stream.latest.captured_at>self._max_age:
            return "stale_"+role+"_receipt"
        return None

    def _requirement_result(self,req,now):
        bs=self._streams[req.target,"baseline"]
        cs=self._streams[req.target,"candidate"]
        for stream,role in ((bs,"baseline"),(cs,"candidate")):
            problem=self._stream_problem(stream,role,now)
            if problem:
                return "unknown",problem
        baseline,candidate=bs.latest,cs.latest
        if (candidate.baseline_receipt_sha256!=baseline.receipt_sha256 or
                candidate.captured_at<baseline.captured_at):
            return "unknown","candidate_baseline_reference_changed"
        bfields={obs.field:obs.value_sha256 for obs in baseline.observations}
        cfields={obs.field:obs.value_sha256 for obs in candidate.observations}
        bvalue,cvalue=bfields.get(req.field),cfields.get(req.field)
        if bvalue is None:
            return "unknown","missing_baseline_field_value"
        if bvalue!=req.baseline_value_sha256:
            return "unknown","baseline_lock_field_mismatch"
        if cvalue is None:
            return "unknown","missing_candidate_field_value"
        if cvalue!=req.expected_candidate_sha256:
            return "fail","candidate_value_mismatch"
        return "pass","required_fixture_values_match"

    def fixture_results(self, *, now):
        """Read-only exact current field results for the trusted local core.

        Exact IDs/digests are private fixture metadata, not public export.
        Core may compare these typed identities with its snapshots/findings;
        caller cannot infer actual source/owner authorization from any row.
        """
        with self._lock:
            self._now(now)
            rows=[]
            spec=self._spec
            for req in spec.requirements:
                bs=self._streams[req.target,"baseline"]
                cs=self._streams[req.target,"candidate"]
                status,reason=self._requirement_result(req,now)
                rows.append(FixtureFieldResult(self._contract_sha256,spec.site_id,
                    spec.baseline_revision,spec.candidate_revision,spec.baseline_lock_sha256,
                    spec.intent_sha256,spec.owner_intent_id,*req.target,*req.field,
                    req.baseline_snapshot_sha256,req.candidate_snapshot_sha256,
                    None if bs.latest is None else bs.latest.receipt_sha256,
                    None if cs.latest is None else cs.latest.receipt_sha256,
                    status,reason))
            return tuple(rows)

    def public_report(self, *, now, alias_key=None):
        """Current redacted evidence coverage, not an authorization or site test."""
        if alias_key is None:
            alias_key=secrets.token_bytes(32)
        if type(alias_key) is not bytes or not 32<=len(alias_key)<=64:
            _fail("invalid_alias_key")
        seen={}
        def alias(domain,value):
            raw=_json(("design-contract-evidence-ui-v1",domain,value))
            token=domain+":"+hmac.new(alias_key,raw,sha256).hexdigest()[:32]
            if token in seen and seen[token]!=raw:
                _fail("opaque_alias_collision")
            seen[token]=raw
            return token
        with self._lock:
            self._now(now)
            rows=[]
            for target,reqs in self._targets.items():
                bs=self._streams[target,"baseline"];cs=self._streams[target,"candidate"]
                fields=[]
                for req in reqs.values():
                    status,reason=self._requirement_result(req,now)
                    fields.append({"field_alias":alias("field",(self._contract_sha256,target,req.field)),
                                   "intent_kind":req.intent_kind,"status":status,"reason":reason})
                counts={state:sum(f["status"]==state for f in fields) for state in ("pass","fail","unknown")}
                status="hold" if counts["fail"] else "unknown" if counts["unknown"] else "pass_fixture"
                rows.append({"target_alias":alias("target",(self._contract_sha256,target)),
                             "viewport_alias":alias("viewport",(self._contract_sha256,target[0])),
                             "component_alias":alias("component",(self._contract_sha256,target[:2])),
                             "profile_alias":alias("profile",(self._contract_sha256,target[2])),
                             "baseline_sequence":None if bs.latest is None else bs.latest.sequence,
                             "candidate_sequence":None if cs.latest is None else cs.latest.sequence,
                             "status":status,"counts":counts,"fields":tuple(fields)})
            totals={state:sum(r["counts"][state] for r in rows) for state in ("pass","fail","unknown")}
            status="hold" if totals["fail"] else "unknown" if totals["unknown"] else "pass_fixture"
            return {"schema":"design-contract.evidence.fixture.v1","simulated":True,
                    "contract_alias":alias("contract",self._contract_sha256),
                    "status":status,"required_fields":len(self._spec.requirements),
                    "required_targets":len(self._targets),"counts":totals,"targets":tuple(rows),
                    "recorded_receipts":self._accepted,"coverage_complete":totals["unknown"]==0,
                    "fixture_requirements_passed":status=="pass_fixture",
                    "actual_site_verified":False,"capture_authenticated":False,
                    "owner_authenticated":False,"action_authorized":False,"merge_allowed":False,
                    "executed":False}
