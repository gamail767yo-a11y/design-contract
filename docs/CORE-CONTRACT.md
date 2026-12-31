# Core contract (offline selected fixture)

Canonical package `design_contract`. Canonical ASCII IDs <=96; field
inventory <=2048, viewport inventory <=64. Viewport dimensions 1..16384.
Selected normalized values are canonical JSON (int/string/bool/None/list/dict
only, bounded depth/nodes/scalar/encoded size; never infer CSS equivalence).
Value SHA-256 is type-preserving canonical JSON. Exact rule implementation
normalization is a separate reviewed candidate. No source paths, website I/O,
credentials, CSS changes, browser launch, or external action in core.

- FieldKey = (viewport_id,component_id,field_id); FieldValue = key, rule_id,
  SHA-256 digest of normalized value.
- Snapshot = selected site/revision/profile, exact fields, complete flag and
  optional explicitly declared viewport sizes. Hash is canonical sorted exact
  inventory, including profile, completeness and dimensions. The profile
  must be an exact selected capture profile identity in composition; never
  infer physical device or cross-theme/locale/viewport equivalence. Every
  declared baseline viewport must have at least one selected field. An
  explicit blank baseline viewport rejects creation and evaluation even if
  a caller supplies a matching raw lock digest. Without a declared viewport
  inventory, scope is only selected fields (dimensions unknown). Candidate
  missing viewport fields are still evaluated as known missing if complete,
  unknown if incomplete, and cannot vanish from the locked coverage.
- BaselineLock = site/revision/profile/version and exact complete snapshot
  SHA-256; lock digest includes all of them. No implicit rebasing/version
  upgrade; a new baseline requires separate explicit selection in a real
  product. In-memory lock is not independently durable or signed.
- IntentScope = exact baseline lock digest, distinct candidate revision and
  exact allowed target+field candidate value SHA-256. A planned change must
  exist in baseline and differ from its prior value. No blanket permission,
  no silently introduced fields. No change allowed across a different
  component/viewport, even if field names match.
- Finding = exact key/rule/status/reason plus baseline snapshot, candidate
  snapshot, baseline lock and intent SHA-256. Explicit fixture binding helper
  is correlation, not proof of origin or freshness. It accepts selected
  results, and must not be treated as a trusted external verifier. Independent
  evidence/sequence/capture freshness module and exact comparator execution
  remain separate.
- compare evaluate(): fail for unplanned added field, known missing target or
  field in complete candidate, changed rule identity, wrong expected intended
  value, protected value change, or failing rule. A valid intended value still
  needs PASS evidence. Missing/UNKNOWN evidence or incomplete candidate holds
  as UNKNOWN; explicit whole absent target in incomplete snapshot is
  missing_target_evidence, not a fabricated removal. Invalid, duplicate or
  foreign results/scope/profile/lock are rejected with a fixed code. No
  invalid input is converted to pass. Fail dominates unknown, which dominates
  pass. Report cannot authorize or promote.
- public_report(): run exact validated comparison, expose synthetic aggregate
  and field state with random per-report HMAC aliases (site/revisions,
  lock/intent digest, viewport/component, unknown field/rule labels). Known
  semantic field/rule labels only from closed vocabulary, no raw values,
  digests, screenshots, source IDs or arbitrary reasons. Aliases include exact
  lock/intent/candidate digest; collision fails closed. Explicit dimensions
  or null dimensions are profile metadata only. Default key generated locally,
  never returned; optional deterministic key is only for fixture tests.

No persistent baseline, actual source authentication, signature, timestamps,
real capture evidence or authorization is established by core. No actual
website, user project or owner approval was evaluated. The public view is
a fixture report, not a production release gate.
