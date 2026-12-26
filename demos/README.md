# Product demo storyboards

Each demos/<video-name>/storyboard.json belongs to this product and changes with the feature it explains. The central pdfannex-demos repository supplies branding, validation and rendering. The source commit is recorded by the renderer from this checkout, so no self-referential commit field is needed in a storyboard.

Storyboards are rendered from a checkout of pdfannex-demos, not by this repository's CI. There was a `demo-videos.yml` workflow that called the renderer's reusable workflow, but it never ran a single job: this repository is public and pdfannex-demos is private, and a public repository cannot call a reusable workflow stored in a private one. Every run from the day it was added failed before any step started. It has been removed rather than left to put a permanent red cross on each pull request. If the renderer is published, or if this repository stops being public, it is worth restoring.

Outputs are clearly labelled storyboard previews, in MP4 and GIF. Scenes that have no recorded footage render as title cards and say so, so a preview never claims behaviour nobody has filmed. Two scenes of `paperless-introduction` are now real captures of a running Paperless-ngx server and of the generated PDF; the rest are still cards. No completed product video is published automatically.

Each render includes a manifest with product and renderer commits and storyboard and brand hashes, so a central update does not silently change existing videos. For multiple videos, add one folder per video.

Current storyboards:

- `paperless-introduction` — the core flow: a document ID becomes a linked annex, and the build survives offline.
- `letter-enclosures` — a KOMA-Script letter whose numbered enclosures and enclosure list come from Paperless-ngx, including `pdfannex status` and `update`.
