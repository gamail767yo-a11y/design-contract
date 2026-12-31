# Explicit local PNG-pair change gate (v0.3 candidate)

This is a separate, useful workflow for a developer who already has a baseline
and candidate screenshot. It compares all decoded RGB8 pixels, checks a union of
explicit allowed rectangles and passes only when no protected pixel changed.
No capture, network, agent, account, automatic deploy, or live approval.

## Why a narrow gate?

A successful AI UI edit can still change a neighboring layout or keyboard focus
state. Screenshot tools have several different strengths:

- [BackstopJS](https://github.com/garris/BackstopJS) automates browser captures and
  visual review, with scenarios, reference images and mismatch thresholds. A
  team needing browser capture automation should still use a tool like it.
- [Playwright visual comparisons](https://playwright.dev/docs/test-snapshots)
  document capture equality, diff tolerances and the importance of matching
  rendering environment. Our gate is intentionally stricter: it uses the exact
  decoded sample values, not perceived color or a global tolerated pixel count.
- [Orca Design Mode](https://github.com/stablyai/orca/blob/main/docs/site/content/docs/browser/design-mode.mdx)
  supplies DOM, CSS and screenshot context to coding agents. This is complementary:
  the local comparison records containment of an intended edit, without claiming
  agent integration, source capture authenticity or enforcement.

These are upstream capabilities, not claimed defects or performance comparisons.
Design Contract is original independent code, not affiliated with any upstream.

## Commands and exit codes

Run from the checkout using Python 3.12 and the Pillow version in
`requirements-visual.txt`:

```bash
python -m design_contract.check --before before.png --after after.png \
  --allow 20,327,260,49 --require-change --output local-review
```

Allowed rectangles use integer image-pixel coordinates, half-open intervals
`x <= px < x+width`, `y <= py < y+height`; the whole image is checked, not just
those boxes. With zero rectangles, the entire image is protected. Up to 32
rectangles can be repeated; overlaps count once, duplicates and out-of-image
rectangles are rejected. The order is canonicalized in the policy hash.

`--require-change` rejects an identical image pair; this confirms some pixel
changed, not that any particular wording/semantic intent was satisfied.

| Exit | Result | Output |
| --- | --- | --- |
| 0 | PASS within declared scope | JSON; default HTML |
| 1 | FAIL, at least one protected change or no change with `--require-change` | JSON; default HTML |
| 2 | UNKNOWN / invalid / incomplete | No newly created successful report |

Optional `--before-sha256`, `--after-sha256`, `--policy-sha256` compare hashes
against your independently recorded expected values. Supply lowercase 64-digit
hex SHA-256. The deterministic summary also records both selected file hashes,
decoded RGB hashes, the exact policy and a digest over the other summary fields.
The report can be rechecked offline. It includes a bounding rectangle enclosing all changes in each class, or null when none changed; a bounding rectangle may include unchanged gaps. A hash proves correspondence to selected
bytes, not who captured the screenshot or whether it is current/authentic.
Do not rely on a hash supplied by the same potentially untrusted agent as
independent approval. Keep the allowed region policy under your own control.

JSON-only: `--summary-only` omits screenshots from output. HTML otherwise
embeds before/after, exact change map and scope map; pink denotes changed
protected pixels, mint changed allowed pixels, and dim regions unchanged.
The HTML is self-contained with no scripts, external image URLs or network
forms. It may still reveal sensitive pixels; inspect/share only when authorized.
The JSON retains hashes and pixel geometry; it is not guaranteed anonymous.

## Reproducible sample comparisons

The files below are pre-existing, original fixed synthetic Northwind fixture
screenshots. They also exercise the new general selected-pair path; no third
party site or new browser capture is claimed.

```bash
python -m design_contract.check \
  --before evidence/northwind-fixture/base-mobile-rest.png \
  --after evidence/northwind-fixture/approved-cta-mobile-rest.png \
  --allow 20,327,260,49 --require-change --output local-review

python -m design_contract.check \
  --before evidence/northwind-fixture/base-mobile-keyboard.png \
  --after evidence/northwind-fixture/focus-loss-mobile-keyboard.png \
  --output local-review-fail
```

First command returns 0 (1,392 allowed, zero protected). Second returns 1
(1,988 protected). Repeat with desktop fixtures using rectangle `222,312,260,49`.
The archived v0.2 `comparison` command remains separately pinned and retains
its independent fixture evidence semantics. The new check does not inherit
those claims when comparing arbitrary local files.

Download the [actual desktop allowed report](../examples/user-pair-allowed/review.html) and [actual desktop protected-failure report](../examples/user-pair-fail/review.html), then open locally. Their exact JSON summaries are beside the HTML.

## Bounds and limitations

- Select two regular PNG files, each 20 MiB maximum. Final-component symlinks
  and FIFOs are rejected. On POSIX, the CLI checks file identity/stat observations
  across the read and uses exclusive output creation; output files are requested
  with owner-only permissions (umask may make them more restrictive). No in-place
  edits or overwrite. A concurrently malicious filesystem/runtime is not covered.
- Input is single-frame non-interlaced RGB8 or RGBA8 with every alpha sample 255,
  identical dimensions, maximum 4096 on each axis and 4,194,304 total pixels.
  The chunk CRC/order, optional truecolor palette cardinality/order and bounded exact inflated scanline length/filter bytes
  are verified; unsupported critical chunks, animated/transparent profiles,
  malformed compressed data and incorrect dimensions fail closed. Ancillary
  metadata is stripped before Pillow decoding, not interpreted or preserved.
  This is deliberately not a comprehensive PNG conformance validator.
- The comparison uses decoded RGB sample equality, not ICC/color-management,
  perceived appearance, alpha compositing, anti-aliasing tolerances, animation,
  semantic content, full accessibility or aesthetic quality. Align viewport,
  device scale, color/renderer settings, browser/fonts and capture state first.
- A one-pixel difference of one channel by one level is a protected failure.
  Every changed pixel within an allowed region is permitted by **this pixel
  policy**, not necessarily by your actual design intent. No automatic
  rollbacks, CI policy installation, website control, privileges or deployment.
- The original semantic/keyboard/viewport reviews remain pinned fixture
  experiments; this selected PNG command does not create independent live
  evidence of those facts. Capture actual rest and keyboard images manually and
  check them separately if both states matter.

## Candidate validation

- Python 3.12.16 / Pillow 13.0.0, local Linux: 44 new tests, 171/171 full suite.
  Node.js deterministic prior DOM harness retained.
- Exact actual synthetic screenshots from the previous release exercised by the
  new CLI: desktop/mobile permitted change 1392/0 protected and keyboard focus
  loss 1988 protected. Tests include 60 randomized union cases and explicit
  one-channel differences, overlapping rectangles, no-op failure, hash pins,
  malformed/truncated/excessive PNGs, alpha, metadata stripping, and no overwrite.
- Actual isolated Chromium 158.0.8127.0 QA: the exact generated desktop pair reports rendered at 1440, 390 and 320 CSS px (6/6). Correct verdicts/counts, four native-sized images, no page overflow, no HTTP(S) requests and no page errors. Both README candidate screenshot artifacts come from this actual static-report test. The final CLI output bytes were independently regenerated and matched the browser-tested bytes.
- Fresh GitHub-hosted CI for this candidate is not yet asserted. Baseline
  documentation and source manifest are preserved in `docs/archive/` for
  reference to the original v0.2 tree; the archive manifest is not a check
  against the updated working tree.
