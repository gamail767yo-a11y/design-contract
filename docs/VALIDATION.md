# Verified release evidence

- The original fixed synthetic page was captured in a disposable local browser
  at 1440×900 and 390×844, at rest and under keyboard focus. The exact release
  fixture bundle is independently pinned by the v0.2 comparison CLI. The
  capture inventory is recorded in `CAPTURE.SHA256SUMS` (relative to
  `evidence/northwind-fixture`). Historical capture metadata and full PNG
  evidence contain no user website or account; the invented Northwind fixture
  is the only selected site.
- Approved CTA edit: exact RGB comparison changed 1,392 pixels within the
  declared permitted region and zero protected pixels at each selected state.
- Focus-loss regression: zero changed pixels at rest, 1,988 changed protected
  pixels in each keyboard focus image. A separate independent review altered
  one additional protected channel by one level in a temporary copy; the
  comparator correctly rejected the result. The original fixture was unchanged.
- Full local release candidate test suite: 127/127 passed with Python 3.12,
  Pillow 13.0.0 and Node.js. These include actual original PNG decode and pixel
  parity, malformed input, fixed binding, and deterministic local JS DOM tests.
- Actual browser QA was performed on the exact approved and focus-loss HTML
  reports in an isolated Chrome 159.0.8154.113 profile: 6 page/width cases and
  12 layout checks at 1440, 390 and 320 CSS px, no page overflow or JS errors,
  mobile controls at least 44×44 CSS px, actual decoded dimensions, zoom,
  viewport/state/map toggles, keyboard focus and local JSON export. No external
  requests or active user profile were involved. The two README screenshots
  are actual captures from this same verified browser run.

This describes previously completed local fixture tests, not GitHub Actions
results or real production-site readiness. The public CI workflow reruns the
fixture inventory, tests and approved CLI without real website access.
