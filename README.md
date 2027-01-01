# Design Contract

**Change only what you meant to change.**

A local-first **visual regression gate for human and AI-assisted UI edits**. Compare your own before/after PNG screenshots and declare which rectangles may change. One changed RGB pixel outside that scope fails the check. No browser service, API key, account, agent integration or upload needed.

`v0.3 candidate` · `Python 3.12+` · `Local PNG check` · `JSON + offline HTML` · `MIT`

**See the recorded original fixture results first — no installation required:**

- Intended button text edit: **PASS, 1,392 allowed / 0 protected changes.** [Actual JSON report](examples/user-pair-allowed/report.json) · [Download HTML report](examples/user-pair-allowed/review.html).
- Lost keyboard-focus ring: **FAIL, 1,988 protected changes.** [Actual JSON report](examples/user-pair-fail/report.json) · [390 px-wide browser capture of the report](docs/media/v03-protected-failure-mobile.png).

The HTML reports are self-contained; download and open them locally (GitHub's file view is not an HTML host). Both results are exact comparisons of the included synthetic screenshots, not live website measurements.

[Try the bundled proof](#try-the-bundled-proof) · [Try your screenshots](#compare-your-own-screenshots) · [Install requirements](#quickstart) · [Examples and scope](docs/user-screenshot-check.md)

[![Actual local user-pair CLI report: 1,392 allowed changes and 0 protected](docs/media/v03-screenshot-report.png)](docs/user-screenshot-check.md)

[Original fixture walkthrough](docs/media/design-contract-demo.mp4) · [Evidence model](#evidence-model-archived-fixture)

> **The new v0.3 candidate compares explicitly selected local PNG files; the independently pinned v0.2 synthetic fixture workflow remains separate and unchanged.** A pixel-scope PASS only describes the supplied samples and declared scope. It does not certify design quality, a live website, source authenticity, accessibility or permission to deploy.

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

On Python **3.12+**, clone and install the pinned PNG decoder. Linux tested for this candidate; no fresh macOS/Windows run claimed.

```bash
git clone https://github.com/gamail767yo-a11y/design-contract.git
cd design-contract
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-visual.txt
```

### Compare your own screenshots

Capture `before.png` and `after.png` at the same browser viewport, device scale, theme and state. Coordinates are physical screenshot pixels, not CSS units. Example: permit only a 260 × 49 px button starting at pixel `(222,312)` on this screenshot:

```bash
python -m design_contract.check --before before.png --after after.png \
  --allow 222,312,260,49 --require-change --output local-review
```

Open `local-review/review.html` for the before/after, exact difference heatmap and declared-region map. Every changed pixel is counted. `report.json` is designed for local or CI use ('PASS' / 'FAIL'); the exit status is **0 = pass, 1 = fail, 2 = invalid/incomplete**. Output folders must be new.

- Repeat `--allow X,Y,W,H` for up to 32 rectangles. Overlaps count once; omit it to protect the entire screenshot.
- `--require-change` catches a no-op; omit it if identical captures are acceptable.
- `--summary-only` omits images from the local output; the JSON still identifies the bounds of allowed and protected changes.
- `--before-sha256`, `--after-sha256` and `--policy-sha256` bind to independently recorded expected digests, when available. They are optional and do not authenticate who selected the captures.

### Try the bundled proof

From the checkout after [installing the pinned requirements](#quickstart), use the exact included pair without your own screenshots (choose a new output directory):

```bash
python -m design_contract.check \
  --before evidence/northwind-fixture/base-desktop-rest.png \
  --after evidence/northwind-fixture/approved-cta-desktop-rest.png \
  --allow 222,312,260,49 --require-change --output bundled-review
```

This produces **1,392 changed pixels, all allowed, zero protected changes** in `bundled-review/report.json`. Open `bundled-review/review.html` for the exact comparison and heatmap. Download the [actual allowed review](examples/user-pair-allowed/review.html) or [protected-failure review](examples/user-pair-fail/review.html) and open locally (GitHub file views are not HTML hosts). The protected keyboard-focus regression instead yields **1,988 protected changes** when no allowed rectangles are provided. Both numbers were derived from the exact selected original fixtures, not a marketing mockup.

**Privacy:** the default HTML report embeds both selected screenshots; it is intended for local inspection, not automatic sharing. Use `--summary-only` when screenshots should not be included (hashes and region coordinates still identify the selected evidence).

Read [the screenshot contract and supported PNG input rules](docs/user-screenshot-check.md) for precise limitations, examples, comparison with other tools and error handling.

## Archived v0.2 fixture workflow

The prior independently pinned synthetic capture workflow is available separately. It also checks normalized layout and semantic observations and includes desktop/mobile and keyboard/rest states. These remain fixture evidence, not features of the new arbitrary screenshot pair command. Node.js is used for the deterministic DOM tests.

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

## Evidence model (archived fixture)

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

- `design_contract.check` compares explicitly selected local PNG pairs only: same dimensions, single-frame, non-interlaced RGB8 or opaque RGBA8, bounded to 4,194,304 pixels and 4096 px per dimension. It does not launch a browser or infer screenshot source, timing, layout semantics, visual meaning, or authorization.
- `design_contract.comparison` stays restricted to the independently pinned original synthetic fixture. It is not a general URL crawler or production-site browser extension.
- The archived fixture capture profiles are fixed to desktop 1440×900 and mobile 390×844.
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

The v0.3 candidate adds **44 tests** for the selected-pair workflow (171 local tests total). The [candidate validation](docs/user-screenshot-check.md) records new evidence separately from the prior release.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

Original project source and original synthetic fixture material: [MIT](LICENSE).
External runtimes, dependencies and tools retain their own licenses; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
