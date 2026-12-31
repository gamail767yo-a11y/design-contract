# Evidence binding and visual review

The new CLI only admits the independently recorded exact v0.1 release batch
SHA, not arbitrary user-provided image files or a conveniently matching
self-asserted digest. `load_selected_fixture_bundle` verifies the fixed full
14-row inventory, every receipt, metadata, PNG SHA, dimensions, order and
bounded byte budget. `review` reruns the original contract on precisely that
pin. The comparison loader verifies the same selected batch again and works
only on the resulting in-memory bytes. No source files are changed.

Each comparison uses the original selected baseline and candidate captures,
its exact fixed viewport and state, fixed RGB8 profile, actual recorded capture
chronology, and original batch finish as the comparison time. This is a
historical comparison; this release cannot assert current capture freshness,
authority or host/source authentication. An old fixture is not presented as
current/live. The original pixel comparator must bind the exact profile and
RGB digests; its result, changed count and protected count must match the
original composed gate. The derived map independently enumerates every pixel
and must reproduce count, membership, permitted area and max channel delta.

The only permitted rectangle is the baseline CTA bounding box for the fixed
`approved-cta` scenario, matching v0.1 exactly. All other candidates protect
the full viewport. Half-open rectangle math avoids double counting. RGB max
channel delta is absolute per channel in 0–255; changed means any difference,
including a single level. For the heatmap, unchanged pixels are grayscale;
permitted changes teal and protected changes pink. Minimum brightness makes
one-channel one-level changes visible. Fit display may scale for viewing; no
counts are computed from this scaled representation. Native and 2× controls
allow inspecting original pixels without recalculating. Protection overlay is
explicitly derived from candidate pixels and the declared permitted rectangle,
not an original screenshot or a change prediction.

The PNG decoder requires already installed Pillow and only admits exact
verified own PNGs, with known 1440×900 or 390×844 dimensions, bounded <=1.5M
pixels, RGB or fully opaque RGBA, and single frame. The new PNG writer emits
only IHDR RGB8, IDAT and IEND with no original metadata, preserving all source
RGB bytes exactly. No external image decoding or arbitrary files are exposed.

The generated HTML contains only selected invented fixture RGB images,
derived maps, numeric counts, closed labels, and fresh opaque HMAC aliases.
The export contains no images, raw paths or digests, and explicitly reports
unavailable live authority and current site verification. It does not include
original screenshot metadata. CLI failures use a fixed message; if the output
path is present it is not changed. The original project and original tests
remain intact. The local download is initiated by the user; no upload,
telemetry, remote requests, mutation, promotion or browser automation occurs
from the report. JavaScript DOM tests are not real browser visual evidence.
