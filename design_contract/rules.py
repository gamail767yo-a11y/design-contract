"""Pure fixture token/semantic rules for an intent-scoped design baseline.

No browser, CSS cascade, source discovery, design generation or owner
authentication. Compare explicit selected component fields only. Normalization
is intentionally small: unsupported values remain UNKNOWN, even if raw values
are identical. An exact declared intent permits only one normalized candidate
value in one context; semantic/required invariants still win.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from hashlib import sha256
import json
import math
import re

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z",re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}\Z",re.ASCII)
_VAR = re.compile(r"var\(\s*--([A-Za-z_][A-Za-z0-9_-]{0,95})\s*\)\Z",re.ASCII)
_NUMBER = r"[+-]?(?:[0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})"
_DECIMAL = re.compile(_NUMBER+r"\Z",re.ASCII)
_PX = re.compile("("+_NUMBER+r")px\Z",re.ASCII|re.IGNORECASE)
_HEX = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]|[0-9a-fA-F]{3}(?:[0-9a-fA-F]{2})?)?\Z")
_RGB = re.compile(r"rgb\(\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*\)\Z",re.ASCII|re.IGNORECASE)
_RGBA = re.compile(r"rgba\(\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*,\s*("+_NUMBER+r")\s*\)\Z",re.ASCII|re.IGNORECASE)
_FAMILY = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}\Z",re.ASCII)
_CSS_IDENT = re.compile(r"-?[A-Za-z_][A-Za-z0-9_-]{0,63}\Z",re.ASCII)

MAX_FIELDS=64
MAX_TOKENS=256
MAX_DEPTH=24
MAX_VALUE_CHARS=256
MAX_ALLOWANCES=2048
MAX_INVARIANTS=64
MAX_PX=100000
_CONTEXT_KEYS=frozenset(("site_id","baseline_revision","candidate_revision","viewport_id","component_id"))
_INVALID=object()

# Deliberate, documented field inventory; no guessing from arbitrary prefixes.
_GROUPS={
    "color":("token.color","token.foreground_color","token.background_color","token.border_color",
             "token.focus_color","color","foreground_color","background_color","border_color"),
    "radius":("token.radius","token.border_radius","token.radius_top_left","token.radius_top_right",
              "token.radius_bottom_left","token.radius_bottom_right","radius","border_radius"),
    "spacing":("token.spacing","token.gap","token.row_gap","token.column_gap","token.padding",
               "token.padding_top","token.padding_right","token.padding_bottom","token.padding_left",
               "token.padding_inline_start","token.padding_inline_end","token.padding_block_start",
               "token.padding_block_end","spacing","gap","padding","padding_inline_start","padding_inline_end"),
    "margin":("token.margin","token.margin_top","token.margin_right","token.margin_bottom","token.margin_left",
              "token.margin_inline_start","token.margin_inline_end","token.margin_block_start","token.margin_block_end"),
    "font_family":("token.font_family","typography.font_family","font_family"),
    "font_size":("token.font_size","typography.font_size","font_size"),
    "font_weight":("token.font_weight","typography.font_weight","font_weight"),
    "line_height":("token.line_height","typography.line_height","line_height"),
    "letter_spacing":("token.letter_spacing","typography.letter_spacing","letter_spacing"),
    "font_style":("token.font_style","typography.font_style","font_style"),
    "role":("semantic.role","role"),
    "direction":("semantic.direction","direction"),
    "focus":("semantic.focus_visible","focus_visible"),
    "text_align":("semantic.text_align","semantic.inline_alignment","text_align"),
}
_KINDS={field:kind for kind,fields in _GROUPS.items() for field in fields}
_RULES={k:"rule."+k for k in _GROUPS}
# Margin belongs to the spacing family but signed values differ.
_RULES["margin"]="rule.spacing"
_ROLES=frozenset(("button","link","navigation","main","banner","contentinfo","complementary",
                 "search","form","region","heading","img","list","listitem","menu","menubar",
                 "menuitem","tab","tablist","tabpanel","textbox","searchbox","checkbox","radio",
                 "radiogroup","switch","combobox","option","listbox","dialog","alert","status",
                 "progressbar","slider","spinbutton","separator","table","row","cell","columnheader",
                 "rowheader","grid","gridcell","tree","treeitem","group","article","presentation","none"))
_GENERICS=frozenset(("serif","sans-serif","monospace","cursive","fantasy","system-ui",
                     "ui-serif","ui-sans-serif","ui-monospace","ui-rounded","math","emoji","fangsong"))
_CSS_WIDE=frozenset(("inherit","initial","unset","revert","revert-layer","default"))
_SYSTEM_FONT=frozenset(("caption","icon","menu","message-box","small-caption","status-bar"))
_NAMED={"black":"#000000","white":"#ffffff","red":"#ff0000","green":"#008000",
        "blue":"#0000ff","gray":"#808080","grey":"#808080","yellow":"#ffff00",
        "transparent":"#00000000"}


class RuleInputError(ValueError):
    """Generic fixed reason; never echo arbitrary CSS or source strings."""


class _Unknown(ValueError):
    pass


def _id(v):
    return type(v) is str and _ID.fullmatch(v) is not None


def _sha(v):
    return type(v) is str and _SHA.fullmatch(v) is not None


def _text(v):
    return (type(v) is str and len(v)<=MAX_VALUE_CHARS and v.isascii() and
            all(32<=ord(ch)<=126 for ch in v))


def _json(v):
    return json.dumps(v,ensure_ascii=True,sort_keys=True,separators=(",",":"),
                      allow_nan=False).encode("ascii")


def normalized_digest(value):
    """Exactly the core value_digest for known normalized scalar values."""
    if (type(value) is str and len(value)<=4096 and value.isascii() and
            all(32<=ord(ch)<=126 for ch in value)):
        pass
    elif type(value) is bool:
        pass
    elif type(value) is int and -(2**53-1)<=value<=2**53-1:
        pass
    else:
        raise RuleInputError("invalid_normalized_scalar")
    return sha256(_json(value)).hexdigest()


@dataclass(frozen=True)
class Context:
    site_id:str
    baseline_revision:str
    candidate_revision:str
    viewport_id:str
    component_id:str

    def __post_init__(self):
        if not all(_id(x) for x in (self.site_id,self.baseline_revision,
                  self.candidate_revision,self.viewport_id,self.component_id)) or self.baseline_revision==self.candidate_revision:
            raise RuleInputError("invalid_comparison_context")


@dataclass(frozen=True)
class ExactAllowance:
    context:Context
    field_id:str
    expected_candidate_value_sha256:str

    def __post_init__(self):
        if type(self.context) is not Context or not _id(self.field_id) or not _sha(self.expected_candidate_value_sha256):
            raise RuleInputError("invalid_exact_allowance")
        Context.__post_init__(self.context)


@dataclass(frozen=True)
class RequiredInvariant:
    context:Context
    field_id:str
    expected_value_sha256:str

    def __post_init__(self):
        if type(self.context) is not Context or not _id(self.field_id) or not _sha(self.expected_value_sha256):
            raise RuleInputError("invalid_required_invariant")
        Context.__post_init__(self.context)


@dataclass(frozen=True)
class Normalized:
    rule_id:str
    status:str  # known | unknown
    value:str|int|bool|None
    reason:str

    @property
    def value_sha256(self):
        return normalized_digest(self.value) if self.status=="known" else None


def _context(value):
    if type(value) is Context:
        return Context(value.site_id,value.baseline_revision,value.candidate_revision,
                       value.viewport_id,value.component_id)
    if type(value) is dict and value.keys()==_CONTEXT_KEYS:
        value=dict(value)
        if value.keys()==_CONTEXT_KEYS:
            return Context(**value)
    raise RuleInputError("invalid_comparison_context")


def _scalar(value):
    # Snapshot only a bounded scalar or a single explicit reference. Never
    # recursively inspect user CSS objects, arbitrary nested structures, paths.
    if type(value) is dict:
        if value.keys()=={"token"} and _id(value.get("token")):
            return ("ref",value["token"])
        return _INVALID
    if _text(value):
        text=value.strip()
        m=_VAR.fullmatch(text)
        return ("ref",m[1]) if m else text
    if type(value) is bool:
        return value
    if type(value) is int and -MAX_PX<=value<=MAX_PX:
        return value
    if type(value) is float and math.isfinite(value) and abs(value)<=MAX_PX:
        # Explicit fixture numeric value; Decimal width checked by normalizer.
        return value
    return _INVALID


def _mapping(value,limit,code):
    if type(value) is not dict or len(value)>limit:
        raise RuleInputError(code)
    supplied=dict(value)
    if len(supplied)>limit or any(not _id(k) for k in supplied):
        raise RuleInputError(code)
    return {k:_scalar(v) for k,v in supplied.items()}


def _resolve(value,tokens):
    visited=set()
    while type(value) is tuple:
        # Only tuples constructed by _scalar exist in these private maps.
        token=value[1]
        if token in visited:
            raise _Unknown("token_cycle")
        if len(visited)>=MAX_DEPTH:
            raise _Unknown("token_depth_exceeded")
        visited.add(token)
        if token not in tokens:
            raise _Unknown("undefined_token")
        value=tokens[token]
    if value is _INVALID:
        raise _Unknown("unsupported_value_shape")
    return value


def _decimal(value):
    if type(value) is int:
        return Decimal(value)
    if type(value) is float:
        value=str(value)
    if type(value) is str and _DECIMAL.fullmatch(value):
        try:return Decimal(value)
        except InvalidOperation:pass
    raise _Unknown("unsupported_numeric_value")


def _number_text(value):
    if not value:
        return "0"
    return format(value.normalize(),"f")


def _length(value,*,signed=False,positive=False,nonnegative=True):
    # Numeric fixture literals explicitly denote px; no CSS context guessing.
    if type(value) is str:
        if (m:=_PX.fullmatch(value)):
            value=m[1]
        elif not (_DECIMAL.fullmatch(value) and _decimal(value)==0):
            # Unitless nonzero strings, percentages, em/rem etc. do not
            # provide a known absolute fixture length.
            raise _Unknown("unsupported_length_unit")
    dec=_decimal(value)
    if (abs(dec)>MAX_PX or (not signed and nonnegative and dec<0)
            or positive and dec<=0):
        raise _Unknown("out_of_range_length")
    return "px:"+_number_text(dec)


def _color(value):
    if type(value) is not str:
        raise _Unknown("unsupported_color")
    v=value.lower()
    v=_NAMED.get(v,v)
    channels=None
    alpha=Fraction(1)
    if _HEX.fullmatch(v):
        digits=v[1:]
        if len(digits) in (3,4):
            digits="".join(ch*2 for ch in digits)
        if len(digits) not in (6,8):
            raise _Unknown("unsupported_color")
        channels=tuple(int(digits[i:i+2],16) for i in (0,2,4))
        if len(digits)==8:
            alpha=Fraction(int(digits[6:8],16),255)
    elif (m:=_RGB.fullmatch(v)) is not None:
        channels=tuple(int(m[i]) for i in (1,2,3))
    elif (m:=_RGBA.fullmatch(v)) is not None:
        channels=tuple(int(m[i]) for i in (1,2,3))
        alpha=Fraction(_decimal(m[4]))
    else:
        # Deliberately unknown: oklch/lab/lch/color()/color-mix, modern
        # space-separated RGB, percentages, hue, currentColor and var fallback.
        raise _Unknown("unsupported_color")
    if any(not 0<=ch<=255 for ch in channels) or not 0<=alpha<=1:
        raise _Unknown("out_of_range_color")
    return "rgba:"+",".join(map(str,channels))+":"+str(alpha.numerator)+"/"+str(alpha.denominator)


def _family(value):
    if type(value) is not str:
        raise _Unknown("unsupported_font_family")
    parts=value.split(",")
    if not 1<=len(parts)<=8:
        raise _Unknown("unsupported_font_family")
    result=[]
    for part in parts:
        name=part.strip()
        quoted=len(name)>=2 and name[0] in ("'",'"') and name[-1]==name[0]
        if quoted:
            # CSS quoted strings preserve literal whitespace within the
            # family name. Do not collapse it as unquoted identifier spacing.
            literal=name[1:-1]
            if not _FAMILY.fullmatch(literal):
                raise _Unknown("unsupported_font_family")
            result.append("family:"+literal.lower())
            continue
        # Safe declared CSS identifier subset. Unsupported escaped/Unicode
        # identifiers, digit-start components, CSS-wide and system-font
        # keywords are not treated as literal font names.
        words=name.split()
        if (not words or any(not _CSS_IDENT.fullmatch(w) for w in words)
                or len(" ".join(words))>64):
            raise _Unknown("unsupported_font_family")
        lowered=[w.lower() for w in words]
        if any(w in _CSS_WIDE or w in _SYSTEM_FONT for w in lowered):
            raise _Unknown("unsupported_font_family")
        if len(lowered)==1 and lowered[0] in _GENERICS:
            result.append("generic:"+lowered[0])
        elif any(w in _GENERICS for w in lowered):
            raise _Unknown("unsupported_font_family")
        else:
            result.append("family:"+" ".join(lowered))
    return "font:"+_json(result).decode("ascii")


def _member(value,choices,reason):
    if type(value) is str and value.lower() in choices:
        return value.lower()
    raise _Unknown(reason)


def _normalize(kind,value):
    if kind=="color":return _color(value)
    if kind in ("radius","spacing"):return _length(value)
    if kind=="margin":return _length(value,signed=True)
    if kind=="font_size":return _length(value,positive=True)
    if kind=="font_family":return _family(value)
    if kind=="font_weight":
        if type(value) is str and value.lower()=="normal":return 400
        if type(value) is str and value.lower()=="bold":return 700
        n=_decimal(value)
        if n!=n.to_integral_value() or not 1<=n<=1000:
            raise _Unknown("unsupported_font_weight")
        return int(n)
    if kind=="line_height":
        if type(value) is str and value.lower()=="normal":return "normal"
        if type(value) is str and _PX.fullmatch(value):
            return _length(value)
        d=_decimal(value)
        if not 0<=d<=1000:
            raise _Unknown("unsupported_line_height")
        return "ratio:"+_number_text(d)
    if kind=="letter_spacing":
        if type(value) is str and value.lower()=="normal":return "normal"
        return _length(value,signed=True)
    if kind=="font_style":
        return _member(value,("normal","italic","oblique"),"unsupported_font_style")
    if kind=="role":return _member(value,_ROLES,"unsupported_semantic_role")
    if kind=="direction":return _member(value,("ltr","rtl"),"unsupported_direction")
    if kind=="text_align":
        return _member(value,("start","end","left","right","center","justify"),"unsupported_text_alignment")
    if kind=="focus":
        if type(value) is bool:return value
        raise _Unknown("unsupported_focus_observation")
    raise _Unknown("unsupported_field")


def supported_rules():
    """Fixed field/rule vocabulary for safe integration labels."""
    return tuple((field,_RULES[kind]) for field,kind in sorted(_KINDS.items()))


def normalize_observation(fields,*,tokens=None):
    """Known canonical scalar or explicit UNKNOWN per selected field.

    Unused token definitions are not a generic design-system audit; only
    referenced chains are evaluated. Returned values are private comparator
    inputs for core snapshots, not a public report.
    """
    values=_mapping(fields,MAX_FIELDS,"invalid_component_fields")
    refs=_mapping({} if tokens is None else tokens,MAX_TOKENS,"invalid_token_inventory")
    out={}
    for field,value in sorted(values.items()):
        kind=_KINDS.get(field)
        if kind is None:
            out[field]=Normalized("rule.unknown","unknown",None,"unsupported_field")
            continue
        rule=_RULES[kind]
        try:
            normalized=_normalize(kind,_resolve(value,refs))
            normalized_digest(normalized)
        except _Unknown as exc:
            out[field]=Normalized(rule,"unknown",None,str(exc))
        else:
            out[field]=Normalized(rule,"known",normalized,"normalized")
    return out


def _scoped_records(records,context,kind,limit):
    if type(records) not in (tuple,list) or len(records)>limit:
        raise RuleInputError("invalid_rule_scope_inventory")
    records=tuple(records)
    if len(records)>limit:
        raise RuleInputError("invalid_rule_scope_inventory")
    out={}
    for record in records:
        if type(record) is not kind:
            raise RuleInputError("invalid_scoped_rule_record")
        kind.__post_init__(record)
        ctx=_context(record.context)
        expected=(record.expected_candidate_value_sha256 if kind is ExactAllowance else record.expected_value_sha256)
        k=(ctx,record.field_id)
        if k in out:
            raise RuleInputError("duplicate_scoped_rule_record")
        out[k]=expected
    return {field:value for (ctx,field),value in out.items() if ctx==context}


def _direction(normalized):
    observed=[row.value for field,row in normalized.items() if _KINDS.get(field)=="direction"
              and row.status=="known"]
    # If aliases contradict, don't infer a direction from one.
    return observed[0] if observed and len(set(observed))==1 else None


def _semantic_conflicts(normalized):
    conflicts=set()
    for kind in ("role","direction","focus"):
        values={row.value for field,row in normalized.items() if _KINDS.get(field)==kind
                and row.status=="known"}
        if len(values)>1:
            conflicts.add(kind)
    return conflicts


def _find(context,field,rule,status,reason):
    return {"rule_id":rule,"viewport_id":context.viewport_id,
            "component_id":context.component_id,"field_id":field,
            "status":status,"reason":reason}


def compare_fields(baseline,candidate,*,context,baseline_tokens=None,candidate_tokens=None,
                   allowed_changes=(),invariants=()):
    """One finding per selected field, exactly context-bound.

    Missing/new candidate fields cannot be authorized by a delta (core
    contract is fixed field inventory). Integration binds overlapping field
    findings to core snapshot/lock/intent hashes; core also checks inventory.
    A semantic invariant or explicit required-value invariant cannot be
    waived by an otherwise exact change allowance.
    """
    context=_context(context)
    old=normalize_observation(baseline,tokens=baseline_tokens)
    new=normalize_observation(candidate,tokens=candidate_tokens)
    allowed=_scoped_records(allowed_changes,context,ExactAllowance,MAX_ALLOWANCES)
    required=_scoped_records(invariants,context,RequiredInvariant,MAX_INVARIANTS)
    findings=[]
    direction=_direction(old)
    conflicts=_semantic_conflicts(old)|_semantic_conflicts(new)
    inventory=old.keys()|new.keys()|required.keys()|allowed.keys()
    if not inventory:
        raise RuleInputError("empty_comparison_inventory")
    for field in sorted(inventory):
        a,b=old.get(field),new.get(field)
        kind=_KINDS.get(field)
        rule=(a or b).rule_id if a is not None or b is not None else _RULES.get(kind,"rule.unknown")
        if a is None:
            status,reason="fail",("unplanned_candidate_field" if b is not None else
                                  "missing_required_field" if field in required else "intended_field_absent")
        elif b is None:
            status,reason="fail","missing_candidate_field"
        elif b.status=="known" and field in required and b.value_sha256!=required[field]:
            status,reason="fail","required_value_mismatch"
        elif kind in conflicts:
            status,reason="unknown","conflicting_semantic_observation"
        elif a.status!="known":
            status,reason="unknown","baseline_"+a.reason
        elif b.status!="known":
            status,reason="unknown","candidate_"+b.reason
        else:
            equal=a.value==b.value and type(a.value) is type(b.value)
            expected=allowed.get(field)
            if kind in ("role","direction") and not equal:
                status,reason="fail","protected_semantic_changed"
            elif kind=="focus" and a.value is True and b.value is False:
                status,reason="fail","semantic_focus_lost"
            elif (kind=="text_align" and direction=="rtl" and
                  a.value in ("start","end") and b.value in ("left","right")):
                status,reason="fail","rtl_logical_alignment_lost"
            elif expected is not None and b.value_sha256!=expected:
                status,reason="fail","intent_value_mismatch"
            elif equal and expected is not None:
                status,reason="fail","intent_did_not_change"
            elif equal:
                status,reason="pass","normalized_preserved"
            elif expected==b.value_sha256:
                status,reason="pass","exact_intent_change"
            else:
                status,reason="fail","protected_field_changed"
        findings.append(_find(context,field,rule,status,reason))
    return tuple(findings)
