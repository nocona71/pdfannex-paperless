# 0005 The object store is not a disposable cache

> **Still in force; one correction, 2026-12-27.** `pngx` 0.12.0, mentioned below,
> was never released. Since [0008](0008-rest-api-through-curl.md) the exact version
> can be downloaded again from any Paperless-ngx 3.0 or later. The weaker
> guarantee applies to older servers and to existing snapshot locks.
> Corrected on 2026-12-28: reprocessing replaces the archived PDF of a version, so
> the exact file can be lost with newer servers too.

Reverses predecessor `paperlessngx-latex` decision 0005, "Treat downloaded
Paperless files as a disposable cache". Recorded as a reversal rather than
dropped, because the predecessor's advice is unsafe here.

## Context

The predecessor kept downloads in `build/paperlessngx-cache/<document-id>/<version-id>.pdf`
and called them disposable: the lockfile held document ID, version ID and
checksum, so a deleted cache could be refilled from Paperless-ngx.

That holds only while the archive can still serve the exact bytes the lock names.
With `pngx` 0.11.x it cannot: an unversioned reference is locked as a byte
snapshot of the current PDF ([0007](0007-current-pdf-compatibility.md)), and once
the Paperless-ngx document changes, nothing can produce those bytes again.
`pdfannex prepare` then fails rather than silently building from different
content — correct, and no comfort to someone who deleted the store on the strength
of the old decision.

## Decision

`.pdfannex/` is project state, not a cache. It is kept for as long as offline or
reproducible rebuilds are wanted, and the documentation says so where a user
would otherwise assume a build directory is safe to clean.

Whether to commit `.pdfannex/objects/` is a deliberate choice the user makes: it
holds copies of archive documents and deserves the same protection as the
documents themselves.

## Consequences

The project directory grows with the annexes, which is the price of a rebuild
that does not depend on the archive. With `pngx` 0.12.0 or later against
Paperless-ngx 3.0.0 or later, a current document is locked as its exact version
and a lost object can be downloaded again by that version — so the predecessor's
assumption becomes true again, for that configuration only. This decision takes
the weaker guarantee as the default because the adapter supports both clients.
