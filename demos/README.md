# Product demo storyboards

Each demos/<video-name>/storyboard.json belongs to this product and changes with the feature it explains. The central pdfannex-demos repository supplies branding, validation and rendering. The source commit is recorded by the renderer from this checkout, so no self-referential commit field is needed in a storyboard.

Changes under demos/ or to the demo workflow trigger a rebuild of this repository's storyboards. Current outputs are clearly labelled storyboard previews, in MP4 and GIF, available in the workflow artifacts. They contain captions and planned actions. Real Paperless capture is pending. No completed product video is published automatically.

Update both occurrences of the renderer SHA in the workflow together when adopting a shared brand or renderer update. Each render includes a manifest with product and renderer commits and storyboard and brand hashes. A central update does not silently change existing videos. For multiple videos, add one folder per video. The current workflow rebuilds all videos in this repository when any storyboard changes.

Current storyboards:

- `paperless-introduction` — the core flow: a document ID becomes a linked annex, and the build survives offline.
- `letter-enclosures` — a KOMA-Script letter whose numbered enclosures and enclosure list come from Paperless, including `pdfannex status` and `update`.
