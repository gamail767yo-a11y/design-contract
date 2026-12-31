# Security policy

Design Contract is an experimental local tool, not an authenticated production acceptance service. It does not expose a network endpoint or live site control. The archived v0.2 capture workflow is restricted to original synthetic material and a fixed independent pin; the v0.3 candidate `design_contract.check` reads only two explicitly selected local bounded regular PNG files. The check rejects non-opaque alpha, APNG, unknown critical chunks, invalid CRCs, excess dimensions/bytes, inconsistent decoded lengths, and final-component symlinks. No Pillow parsing of ancillary metadata is performed. It is not a security sandbox for malicious codecs or a PNG conformance validator. Update dependencies against applicable advisories.

Report suspected vulnerabilities through GitHub's private vulnerability
reporting feature if enabled for this repository. If private reporting is not
available, ask the maintainers for a private contact route without including
vulnerability details or secret material in a public issue. Include a minimal
synthetic reproduction, Python version and observed/evaluated behavior. Do not
include user screenshots, tokens, private file contents or real site access.

The most useful findings involve escaping the selected fixture boundary,
incorrect pass on missing/stale/wrong evidence, malformed PNG or JSON input,
external requests from a generated report, private-data disclosure, or file
writes outside the explicit output directory.

The local HTML report contains the selected screenshots, re-encoded without input metadata. Treat it as sensitive; do not commit, upload or send it unless you are authorized. `--summary-only` omits pixels from output but retains hashes and coordinates. No report writes occur before validation, and an existing destination is not overwritten. These controls do not defend against an attacker able to manipulate the surrounding filesystem or runtime concurrently.
