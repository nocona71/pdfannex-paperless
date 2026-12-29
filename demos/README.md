# Product demo storyboards

This directory holds what a demo video needs from this product: storyboards, setup and capture scripts, templates and assets. They change with the feature they explain. For multiple videos, add one folder per video.

Demo videos are built in `video-as-code`, which is currently a private repository. The [workflow described below](#private-preview) requests a build there. No completed product video is published automatically.

`paperless-introduction/storyboard.json` was written for `pdfannex-demos`, an earlier private renderer that is now archived. The storyboards in the `cadence-brief/` folders use the `video-as-code` format.

Title cards share the font, wordmark and animations in [`brand/`](brand/README.md), and both videos are recorded on the desktop in [`desktop/`](desktop/README.md).

The narration is spoken by [Kokoro](https://github.com/hexgrad/kokoro). In a storyboard, asterisks mark an emphasized word, and `voice.pronunciations` contains the phonemes of names such as LaTeX.

Current storyboards:

- `paperless-introduction` — the core flow: a document ID becomes a linked annex, and the build survives offline.
- `letter-enclosures` — a KOMA-Script letter whose numbered enclosures and enclosure list come from Paperless-ngx, including `pdfannex status` and `update`. The storyboard, scripts, title cards and LaTeX templates are in `letter-enclosures/cadence-brief/`. The preview workflow below does not build it yet; run `brief-prepare` in `video-as-code` instead.

## Private preview

`paperless-introduction/cadence-brief/` is the runnable Cadence version of the
introduction: an application letter with a CV from Paperless-ngx. It keeps its own storyboard, pinned product workspace,
disposable Paperless setup, and capture scripts. To build a private unreviewed
preview, run the manual `Request private video preview` workflow in this
repository, selecting a reviewed branch or tag containing the brief. It requests
a build of that exact commit in the private `video-as-code` repository. A successful request does not
mean the build succeeded: check the private workflow for its status and artifact.
The video is not published in this repository.

The dispatch job requires a `CADENCE_DISPATCH_TOKEN` repository secret: a
fine-grained token with access to the private `nocona71/video-as-code` repository
and Actions **read and write** permission. Never put the token in the brief.
Only run reviewed refs: a manual run executes the workflow from the selected ref
and that workflow can access the secret. The brief's setup and capture scripts
also run with access to the private tooling checkout.
