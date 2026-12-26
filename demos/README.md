# Product demo storyboards

Each demos/<video-name>/storyboard.json belongs to this product and changes with the feature it explains. The central pdfannex-demos repository supplies branding, validation and rendering. The source commit is recorded by the renderer from this checkout, so no self-referential commit field is needed in a storyboard.

Storyboards are rendered from a checkout of pdfannex-demos, not by this repository's CI. There was a `demo-videos.yml` workflow that called the renderer's reusable workflow, but it never ran a single job: this repository is public and pdfannex-demos is private, and a public repository cannot call a reusable workflow stored in a private one. Every run from the day it was added failed before any step started. It has been removed rather than left to put a permanent red cross on each pull request. If the renderer is published, or if this repository stops being public, it is worth restoring.

Outputs are clearly labelled storyboard previews, in MP4 and GIF. Scenes that have no recorded footage render as title cards and say so, so a preview never claims behaviour nobody has filmed. Two scenes of `paperless-introduction` are now real captures of a running Paperless-ngx server and of the generated PDF; the rest are still cards. No completed product video is published automatically.

Each render includes a manifest with product and renderer commits and storyboard and brand hashes, so a central update does not silently change existing videos. For multiple videos, add one folder per video.

Current storyboards:

- `paperless-introduction` — the core flow: a document ID becomes a linked annex, and the build survives offline.
- `letter-enclosures` — a KOMA-Script letter whose numbered enclosures and enclosure list come from Paperless-ngx, including `pdfannex status` and `update`.

`paperless-introduction/cadence-brief/` is the runnable Cadence version of the
Elara CV showcase. It keeps its own storyboard, pinned product workspace,
disposable Paperless setup, and capture scripts alongside the Remotion
storyboard above; the two render pipelines intentionally do not share a
storyboard format. To build a private unreviewed preview, run the manual
`Request private video preview` workflow in this repository, selecting a
reviewed branch or tag containing the brief. It requests a build of that exact
commit in the private `video-as-code` repository. A successful request does not
mean the build succeeded: check the private workflow for its status and artifact.
The video is not published in this repository.

The dispatch job requires a `CADENCE_DISPATCH_TOKEN` repository secret: a
fine-grained token with access to the private `nocona71/video-as-code` repository
and Actions **read and write** permission. Never put the token in the brief.
Only run reviewed refs: a manual run executes the workflow from the selected ref
and that workflow can access the secret. The brief's setup and capture scripts
also run with access to the private tooling checkout.
