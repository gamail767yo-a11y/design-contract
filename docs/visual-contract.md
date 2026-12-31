# Design Contract: strict synthetic screenshot region comparison

**Clean-room, offline fixture only.** This module checks exact RGB8 pixels in explicitly selected invented screenshots. It does not access websites, open files, decode PNG/JPEG, run a browser or model, change a user's design, decide whether a design looks good, or authorize changes. A pass is limited to the declared pixel-region contract and exact inputs. It is not a visual quality score, generic anti-slop metric, accessibility test, brand approval, or proof of real capture provenance.

## Bound context and evidence

The context is `(site_id, baseline_revision, candidate_revision, viewport_id, component_id)` with distinct baseline/candidate revisions (same revision is unknown, even if its altered pixels lie entirely inside an approved rectangle). Opaque canonical ASCII identifiers are bounded to 96 characters. The independently supplied `VisualRule` binds an exact `CaptureProfile`, baseline and candidate `FrameDeclaration`s, full component bounds and a tuple of explicit fixture-allowed rectangles. Each declaration binds context, role, revision, distinct capture ID, common virtual capture timestamp, profile SHA256, pixel dimensions/format and raw pixel SHA256. `SelectedScreenshot` repeats the exact declaration, supplies immutable `bytes`, explicit selection `True` and `source_kind="synthetic_fixture"`. A matching caller-supplied hash only proves consistency relative to this trusted declaration, not authenticity. A supervisor must independently establish the baseline/candidate capture provenance, revision and approved region; no real authorization is inferred.

```python
from hashlib import sha256
from design_contract.visual import (
    DesignContext, CaptureProfile, FrameDeclaration, SelectedScreenshot,
    Rect, VisualRule, profile_sha256, compare,
)
c = DesignContext("site", "old-rev", "new-rev", "desktop", "card")
p = CaptureProfile("desktop", 4, 4, "fixture-rgb-renderer")
a = bytes(48)  # invented 4x4 RGB, not a user image
b = a[:15] + bytes([1]) + a[16:]  # change one channel at (1,1)
base = FrameDeclaration(c, "baseline", "old-rev", "base-capture", 0,
                        profile_sha256(p), 4, 4, "rgb8", sha256(a).hexdigest())
cand = FrameDeclaration(c, "candidate", "new-rev", "cand-capture", 1,
                        profile_sha256(p), 4, 4, "rgb8", sha256(b).hexdigest())
rule = VisualRule(c, "strict-visual", p, base, cand,
                  Rect(0, 0, 4, 4), (Rect(1, 1, 2, 2),))
result = compare(rule, SelectedScreenshot(base,a,True),
                 SelectedScreenshot(cand,b,True), now_ms=1)
assert result.status == "pass" and result.metrics.changed_pixels == 1
assert not result.authorized and not result.live_ready
```

`CaptureProfile` requires equal declared viewport, pixel dimensions, renderer profile ID, device scale (milli), sRGB, viewport capture mode, theme ID and frozen motion. The digest binds these declared values; it is not proof of real browser/device conditions. No rescaling, orientation transform, tolerance, crop expansion, gamma/alpha conversion, JPEG noise forgiveness or perceptual-matching heuristic is used. Only RGB8 packed row-major bytes of exactly `width*height*3` length are supported. Unsupported types and malformed/mismatched declarations return `unknown`, never pass. Explicit common virtual time rejects future captures and stale candidate (60s default, inclusive boundary); older immutable baseline is permitted if the expected digest/revision still matches. The comparator is stateless: caller must retain trustworthy current clock/anti-rollback state, authenticated provenance and exact approved scope. It does not protect a privileged caller from replaying old rule/time/data.

## Pixel rule

`Rect(x,y,width,height)` is half-open in screenshot pixel coordinates: `[x,x+width) × [y,y+height)`. The component rectangle must fit the entire screenshot. Every approved rectangle must fit inside the exact component, have nonzero integer dimensions, be explicitly listed, and not duplicate another rectangle; overlaps are allowed but union area is counted only once. A component ID or full component scope is **not** an implicit approval. With no allowed rectangles, any changed pixel fails, including within the component. The comparison examines the whole screenshot (not only approved crop), so a layout shift visible outside the component is failure even when every pixel inside the component is approved. Only explicit fixture rectangles can allow changed pixels inside them. No per-channel tolerance: change by 1 outside allowed union is fail.

Result has normalized `rule_id,viewport_id,component_id,field_id="screenshot.region",status,reason`, context revision/site IDs, rule/profile/capture SHA256 and evidence digest for pass/fail. Metrics contain exact total pixels, approved union area, component area, changed pixels, inside/outside allowed count, outside component count and max absolute channel delta. Ratios are integer **ceiling** parts-per-million normalized to full screenshot area, not percentages or a quality score; one pixel change never rounds to zero. Gate must use exact counts/status. `pass/no_pixel_changes`, `pass/pixel_changes_within_approved_rectangles`, `fail/pixel_changes_outside_approved_rectangles`, `fail/pixel_changes_outside_component` are unambiguous. Invalid selection, digest, revision, dimension, profile, unsupported format, stale/future, invalid ROI or clock yields `unknown` with no metrics/evidence digest. Unknown is not permission or success. `rule_sha256` binds exact ordered declarations, profile, component and ROI, age policy and strict no-tolerance mode. `evidence_sha256` also binds computed metrics/status/reason and explicit evaluation time; deterministic on exact same inputs/time, not cryptographic signing or authentication.

Hard caps: 4096 pixels per dimension, 4,194,304 total pixels, 12MiB RGB per frame, up to 32 approved rectangles, no arbitrary iterators. Validate dimensions/length/declared identity before hashing or scanning. Bound row segments to ROI interval boundaries and skip unchanged rows/segments; no decoder/decompression, no external process or network. Full-difference worst case still linear in bounded pixel count (CPU cost expected), not a guaranteed time bound for every platform.

## Verification

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
```

15/15 tests passed (cloud Linux x86_64, Python 3.12.16, R2 fixture suite); same-revision acceptance regression added after independent review. Includes a single-channel +1 pixel outside ROI, approved edit plus unauthorized color, layout shift crossing component bounds, half-open overlap/union, exact profile/digests/revisions/scope, malformed dimensions, stale/unknown, explicit selection/type rejection, and 200 seeded random small RGB/ROI cases tested against an independent brute-force pixel-set reference. No actual browser or user screenshots.

Local computation timing (three repetitions per case, `time.perf_counter`, synthetic RGB only; includes validation, hashing, comparison and evidence digest, excludes fixture generation):

| Fixture | p50 | max | Outcome |
|---|---:|---:|---|
| 1080×1920 identical | 18.47 ms | 21.59 ms | pass, 0 altered |
| 1080×1920 one changed pixel | 19.34 ms | 19.84 ms | pass if within ROI, 1 altered, 1ppm |
| 1080×1920 all pixels changed | 611.30 ms | 737.54 ms | fail, 2,073,600 altered |
| 2048×2048 one changed pixel | 35.55 ms | 39.38 ms | pass if within ROI, 1 altered, 1ppm |
| 2048×2048 all pixels changed | 1365.66 ms | 1476.07 ms | fail, 4,194,304 altered |

Segmented version reduced observed all-pixel-change median from ~1296ms to 611ms for mobile and ~2408ms to 1366ms at max compared with initial code in the same cloud. These are limited local computation measurements, not live website screenshot timing, user-machine speed, quality improvements, aesthetic judgement or real regression incidence.
