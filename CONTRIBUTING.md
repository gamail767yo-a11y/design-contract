# Contributing

Thank you for contributing to Design Contract. Changes should preserve the
project's central distinction: **intended edits, protected observations and
unknown evidence are separate states**.

1. Open an issue describing an isolated, reproducible behavior using invented
   fixture material only. Do not upload user sites, credentials, personal
   screenshots, private paths or third-party content.
2. Work on a separate branch. Keep the original fixture pin and byte inventory
   intact; proposed new captures must have separate explicit selection and
   independently reviewed evidence, never replace the release batch silently.
3. Install the optional PNG dependency with `python -m pip install -r
   requirements-visual.txt`. Run `python -m unittest discover -s tests -v`.
   Node.js is needed for the local deterministic DOM harness. A skipped DOM or
   PNG test is not a verified browser or pixel pass.
4. Add positive, protected-failure and unknown/malformed evidence tests for any
   changed comparator or rendering contract. Test the actual public CLI entry
   point with a fresh output folder.
5. Document what the new evidence demonstrates and what it cannot establish.
   Do not add live permissions, external requests, auto-approval or promotion
   paths as side effects of fixture review.

Do not claim an arbitrary capture is authenticated just because its hashes
match a self-supplied manifest. Report actual test and browser results honestly.
