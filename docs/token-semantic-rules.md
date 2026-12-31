# Design Contract fixture token and semantic rules

Separate clean-room rules candidate for an existing design baseline, not a
new design generator or general-purpose audit. No web scanning, browser,
stylesheet discovery, CSS rewrite, provider, network or owner authorization.
Only explicit selected component observations enter rules. The core must lock
the normalized baseline snapshot and bind trusted fixture findings to exact
snapshot, lock, intent and revision/profile hashes before evaluation.

## API

- Context(site_id, baseline_revision, candidate_revision, viewport_id,
  component_id): exact bounded canonical IDs, distinct revisions.
- normalize_observation(fields, tokens=...): bounded explicit field map
  (≤64), optional token map (≤256). Returns per-field Normalized(rule_id,
  status=known|unknown, value, reason). The known private normalized scalar is
  a string, integer or bool; unknown is None. value_sha256 uses the identical
  core canonical JSON SHA-256 (no extra value domain). Do not digest None as
  evidence of a known value. supported_rules() returns the fixed field/rule
  vocabulary; unknown selected fields return rule.unknown + unknown.
- References can be exact {"token":"name"} or var(--name), with canonical
  token map keys "name". Literal CSS var(--name) only for a safe unescaped
  CSS identifier subset; dot, colon and leading digit are not interpreted
  as valid raw references. Structured token IDs may retain bounded canonical
  dot/colon/digit syntax. Resolve only referenced chains to bounded scalar
  values (≤24 references). Undefined tokens, cycles, unsupported fallback/
  nested expressions and invalid shapes return unknown. Unused token
  definitions are not a generic design-system audit. This compares resolved
  values, not whether raw CSS used a variable or literal; unmeasured
  declarations/cascade are not inferred.
- compare_fields(baseline,candidate,context=...,baseline_tokens=...,
  candidate_tokens=...,allowed_changes=(ExactAllowance(...),...),
  invariants=(RequiredInvariant(...),...)): one exact six-field finding per
  selected field (rule_id,viewport_id,component_id,field_id,status,reason).
  ExactAllowance binds all five context IDs, field and candidate normalized
  SHA. Foreign allowance doesn't authorize a change, duplicate scoped rule
  rejected, wrong expected value fails, allowance that did not change the
  value fails. RequiredInvariant binds exact context/field and required
  candidate digest; known mismatch fails even if baseline unknown or allowance
  matches.
- Missing/new/absent intended field fails; empty comparison rejects. Core
  handles structural field inventory itself: bind findings only for overlapping
  declared core fields with matching rule identity. Unknown normalization
  must remain unknown (and core missing/unknown receipt not promoted).
- Semantic role and direction baseline deltas fail even if intended; a
  previously observed visible focus changing to false fails. Existing false
  focus unchanged is just preserved fixture data, not an accessibility pass
  or generic WCAG compliance claim. Contradictory selected semantic alias
  observations (role/direction/focus) are unknown, not guessed.
- In explicit baseline RTL context, losing a logical start/end alignment to a
  physical left/right is an invariant failure, even if exact change permitted.
  Logical and physical padding fields are distinct and never guessed equivalent.
  Actual cross-direction layout behavior, reading order, accessibility and
  computed browser focus are not verified by this pure typed fixture module.
  A real intentional role/direction change requires a separately reviewed
  baseline update; no override or actual authority exists here.

## Normalization scope

- Color: exact #RGB/#RGBA/#RRGGBB/#RRGGBBAA, small explicit named palette
  (black/white/red/green/blue/gray/grey/yellow/transparent), legacy comma
  rgb integers/rgba decimal alpha. Exact rational alpha; no approximate match
  or clamping. Modern CSS color functions, space-separated/percent channels,
  currentColor, color-mix, relative colors and unsupported values always unknown
  (even raw-equal or allowed). No engine/color-space conversion.
- Radius/spacing/margin/font-size/letter-spacing: explicit bounded fixture
  numeric pixels or px strings, unitless string zero allowed. Nonzero bare
  CSS string, em/rem/percent/viewport units, calc, unsupported precision,
  nonfinite/out-of-range and ambiguous values unknown. Positive font size,
  nonnegative radius/spacing, signed margins/letter-spacing.
- Typography font family limited ASCII ordered literal/identifier names:
  preserve whitespace inside quoted names, collapse only unquoted separator
  whitespace, distinguish literal vs generic families. CSS-wide/system-font
  keywords and unsafe/digit-start unquoted identifier parts are unknown, not
  equivalent to quoted strings. No escaped/Unicode/comma-in-literal inference.
  Weights integer 1–1000 and normal/bold,
  line-height ratio vs px (not equated without actual computed context),
  normal letter-spacing/style and simple font-style enum.
- Known semantic roles limited explicit ARIA-like enum; only ltr/rtl
  direction, explicit bool focus visibility, start/end/left/right/center/justify
  alignment. Unknown or multi-role fallback is not treated as verified.
- Normalized values are private comparator inputs. Findings include fixed
  reason IDs, no arbitrary raw CSS/selector/source strings. Overall gate cannot
  claim actual site correctness, owner approval, release or deployment.

## Verification

PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p 'test_rules.py' -v

18/18 PASS on selected synthetic values: equivalent normalization and exact
core scalar digest, scoped intended change vs protected fields/foreign context,
semantic and required invariant precedence, RTL logical edge loss, missing/new/
absent-intent/empty/unknown failures, modern CSS UNKNOWN even same or allowed,
exact color alpha, undefined/cyclic/deep token chains, resolved exact allowed
value, unit/typography including literal-name whitespace/keywords and conservative raw var syntax, conflicting semantics, bounded shapes, raw value
non-disclosure, order determinism and fixed rule vocabulary. Independent
review pending; core checkout untouched.
