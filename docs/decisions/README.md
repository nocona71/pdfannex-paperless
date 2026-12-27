# Decision log

One short file per decision: `NNNN-title.md` with Context, Decision, Consequences.
Add a new file whenever a design or process decision is made. Never silently change
old ones; supersede them.

0001–0007 were harvested on 2026-12-27 from the predecessor repository
[`paperlessngx-latex`](https://github.com/nocona71/paperlessngx-latex), whose
`docs/decisions/` held the only record of why this adapter is shaped as it is.
That repository predates the move onto `pdfannex`, so the harvest is not a copy:
each decision was re-read against what this repository actually does. Two of them
changed in substance, and the entries say so rather than presenting the old text
as current. Provenance is noted per file.

| # | Decision | Status |
|---|---|---|
| 0001 | [A LaTeX integration layer, not a Paperless-ngx client](0001-integration-layer-not-client.md) | accepted |
| 0002 | [`pngx` is the Paperless-ngx boundary](0002-pngx-is-the-boundary.md) | accepted |
| 0003 | [Keep network and process execution outside TeX](0003-no-network-from-tex.md) | accepted |
| 0004 | [Identity and locking belong to pdfannex core](0004-core-owns-identity-and-locking.md) | accepted (supersedes predecessor 0004) |
| 0005 | [The object store is not a disposable cache](0005-object-store-is-not-a-cache.md) | accepted (reverses predecessor 0005) |
| 0006 | [Test against a fake `pngx` process boundary](0006-fake-pngx-process-boundary.md) | accepted |
| 0007 | [Current-PDF mode when `pngx` lacks version support](0007-current-pdf-compatibility.md) | accepted |

## Harvested, and what was left behind

The predecessor also carries `docs/pngx-contract.md`, 115 lines specifying the
resolver-to-`pngx` process contract: exact invocations, the JSON shapes expected
back, checksum handling and failure modes. It was **not** ported, because it was
written against the predecessor's own resolver and lockfile and would have to be
checked line by line against the resolver in this repository before it could be
trusted. Copying it unverified would put a stale specification in the place
people look first.

It is the clearest remaining gap in this repository's documentation: nothing here
states what the adapter requires of `pngx` beyond the minimum versions in the
README. Verifying and porting it is worth doing deliberately.

Decisions 0004 and 0005 are the two the predecessor would not recognise. Read
those first if you are coming from `paperlessngx-latex`.
