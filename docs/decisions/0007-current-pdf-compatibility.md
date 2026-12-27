# 0007 Current-PDF mode when `pngx` lacks version support

> **Superseded by [0008](0008-rest-api-through-curl.md), 2026-12-27.** Snapshot
> locking remains, but now depends on the server (before 3.0), not on a client.
> **Correction:** `pngx` never gained version support in a release; the
> `pngx` 0.12.0 mentioned below does not exist.

Harvested from predecessor `paperlessngx-latex` decision 0007. The decision
stands; the mechanism is now expressed through the core's lock and a mode
setting, and `pngx` has since gained version support.

## Context

`pngx` 0.11.x can download the current archived PDF but cannot identify or
download a historical file version. Refusing to build at all until version
support shipped would have wasted a working download command.

## Decision

For unversioned references the resolver supports current-file downloads with
`pngx` 0.11.1 and later. On first resolution the downloaded PDF is locked by its
SHA-256 and reused afterwards. If the stored object is missing or fails
verification, the resolver downloads the current file and checks that its
SHA-256 still matches the lock; if it differs, the build fails rather than use
different content.

Explicit `?version=` references and restoration of a historical version need
`pngx` 0.12.0 or later with Paperless-ngx 3.0.0 or later. The client is detected
automatically; `PDFANNEX_PAPERLESS_MODE` set to `current` or `versions`
overrides the detection.

## Consequences

Under the reduced mode the lock pins content, but the stored object may be the
only remaining copy of that content — which is why
[0005](0005-object-store-is-not-a-cache.md) treats the store as project state.
Under the versioned mode the same reference is locked as an exact version and can
be fetched again, so the two modes differ in what a lost object costs, not in what
the document means.
