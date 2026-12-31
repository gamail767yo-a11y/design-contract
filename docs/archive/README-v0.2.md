# Design Contract

**Change only what you meant to change.**

A local-first, evidence-driven UI regression gate that separates an intended
revision from protected layout, semantic, interaction and pixel changes. Lock
a selected baseline, compare the exact declared edit and inspect what changed
without turning a missing capture or an aesthetic score into a pass.

[![Actual before-and-after fixture comparison](docs/media/design-approved-cta-1440-pair.png)](examples/approved-cta/comparison.html)

[Watch the 37-second walkthrough](docs/media/design-contract-demo.mp4) ·
[English captions](docs/media/design-contract-demo.srt) · [Quickstart](#quickstart) ·
[Evidence model](#evidence-model) ·
[Limitations](#limitations)

> **v0.2 experimental offline release.** The included actual browser captures
> are of an original fixed synthetic page, Northwind Review. The example
> `PASS` is a result for selected fixture bytes and declared rules, not live
> website verification, design quality certification, source authentication,
> owner approval, or permission to deploy.

## Why it exists

An agent can improve a page's intended primary action while accidentally
moving another card, changing the brand color or removing keyboard focus.
A screenshot showing a good-looking page does not tell you whether those
protected facts survived. Design Contract makes edit scope explicit and keeps
measurable protection checks separate from visual taste.

- **Exact contract:** selected baseline, candidate revision, viewport, field,
  rule and permitted change; unknown data cannot silently pass.
- **Independent evidence:** bind comparator results to the selected capture
  inventory and reject invalid, wrong, missing or stale receipt evidence.
- **Visual inspection:** actual full-resolution before/after images,
  difference heatmap and protected-area overlay with desktop/mobile and
  rest/keyboard-focus selectors, native zoom and a concise JSON export.
- **No hidden side effects:** the review CLI does not launch a browser, call
  a model, inspect remote sites, change files in the fixture bundle, merge or
  publish a revision.

## Quickstart

Requirements: Python **3.12+**. The core normalized fixture has no runtime
third-party dependencies. The actual PNG visual review requires Pillow (the
release was verified with `13.0.0`). Node.js is used for deterministic DOM tests.

```bash
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-visual.txt
```

### 1. Inspect the contract states

```bash
python -m design_contract demo --scenario pass
python -m design_contract demo --scenario fail
python -m design_contract demo --scenario unknown_missing_viewport
```

These minimal normalized examples distinguish a permitted edit, a protected
focus regression and incomplete mobile evidence. The output is redacted JSON,
not a recording of a live website.

### 2. Review the actual selected fixture pixels

The independently recorded release batch is shipped in
`evidence/northwind-fixture/`. Its exact SHA-256 is part of the selection
contract; the v0.2 CLI deliberately admits only this known original fixture.
The destination directory must not already exist.

```bash
python -m design_contract.comparison \
  --bundle evidence/northwind-fixture \
  --expected-batch-sha256 e026b15a6b3be69f5088907052ca71fd67621856367628127c7e7fc9a9ff0f84 \
  --revision approved-cta \
  --output local-approved
```

Open `local-approved/comparison.html` locally. The real released baseline and
candidate screenshot pairs are re-encoded losslessly from verified RGB bytes;
no network or external image is loaded. Switch viewports, capture state, zoom,
then inspect **Difference** or **Protection**. Export the concise comparison
from the page, or read `local-approved/comparison.json`.

The same command with `--revision focus-loss --output local-focus` demonstrates
why a rest-state screenshot alone misses a keyboard-focus regression.

| Original captured fixture | Rest state | Keyboard focus | Contract result |
| --- | ---: | ---: | --- |
| Intended CTA text edit (both viewports) | 1,392 permitted / 0 protected pixels | 1,392 permitted / 0 protected pixels | `pass` |
| Focus ring removed (both viewports) | 0 changed pixels | 1,988 protected pixels | `fail` |

The numbers are exact observations of the included original synthetic captures,
not expected results for arbitrary websites. Counts include every nonzero RGB
channel difference with no threshold. They are recomputed from the pinned
bytes, not from the displayed scaled images.

<img src="docs/media/design-focus-loss-390-focus-map-mobile.png" alt="Actual selected mobile keyboard focus difference map showing protected pink changed pixels" width="390">

### 3. Explore the already generated examples

Download an HTML preview and open it in a browser; GitHub's file view is not
an interactive HTML host. The previews are self-contained.

| Fixture | Visual review | Concise JSON |
| --- | --- | --- |
| Intended CTA edit | [HTML](examples/approved-cta/comparison.html) | [JSON](examples/approved-cta/comparison.json) |
| Focus loss | [HTML](examples/focus-loss/comparison.html) | [JSON](examples/focus-loss/comparison.json) |
| Mobile overflow | [HTML](examples/overflow/comparison.html) | [JSON](examples/overflow/comparison.json) |
| Missing viewport | [Field audit HTML](examples/field-audit-missing-viewport/audit.html) | [Field audit JSON](examples/field-audit-missing-viewport/report.json) |

## Evidence model

```text
 selected baseline + exact intent + independently pinned fixture batch
                         |
         verify capture inventory / PNG bytes / profile / chronology
                         |
         semantic, token, layout, keyboard and strict RGB comparators
                         |
         exact per-field receipt binding -> PASS / FAIL / UNKNOWN
                         |
         local audit + before/after + difference / region map + JSON
```

The original field gate checks normalized design facts; the visual comparison
independently counts all exact RGB differences and cross-checks the original
rule outcome. A pass for a permitted rectangle does **not** approve arbitrary
changes inside that rectangle. A missing, corrupted, unsupported or unbound
observation cannot be interpreted as a pass. The new visual views intentionally
retain the historical capture time boundary rather than claiming current
freshness.

Implementation details: [core contract](docs/CORE-CONTRACT.md),
[token and semantic rules](docs/token-semantic-rules.md),
[capture format](docs/capture.md), [strict RGB contract](docs/visual-contract.md),
[visual review v0.2](docs/visual-review-v0.2.md).

## Limitations

- The actual PNG comparison CLI is restricted to the bundled, independently
  pinned original synthetic Northwind fixture. It is not a general URL crawler,
  user screenshot importer or production-site browser extension.
- Capture profiles are fixed to desktop 1440×900 and mobile 390×844 fixtures.
  The visual comparator uses exact RGB equality; it does not estimate perceptual
  similarity or design quality and does not establish full accessibility.
- Capture digests prove exact selected bytes, not observer identity or the truth
  of an untrusted reporter. Historical fixture evidence is not a current live
  site observation. No real approval or promotion gate is wired.
- The local browser capture runner is only an optional tool for the fixed own
  synthetic page, with a disposable profile. New capture batches are not
  automatically trusted by the release-pinned comparison CLI.

## Development

```bash
python -m pip install -r requirements-visual.txt
python -m unittest discover -s tests -v
```

The verified v0.2 release passed **127 tests** (including exact PNG pixel parity,
1-channel protected-region detection, corrupted selection rejection, historical
freshness limits, DOM controls, and exclusive output creation). Representative
actual browser reports were separately exercised at 1440, 390 and 320 CSS px;
see [validation](docs/VALIDATION.md). The release tests do not prove live site
behavior or production compatibility.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

Original project source and original synthetic fixture material: [MIT](LICENSE).
External runtimes, dependencies and tools retain their own licenses; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
