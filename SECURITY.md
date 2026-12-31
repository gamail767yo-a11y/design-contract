# Security policy

Design Contract v0.2 is an experimental local fixture tool, not an authenticated
production acceptance service. It does not expose a network endpoint or live
site control. The bundled capture input is intentionally restricted to original
synthetic material and a fixed independent pin.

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
