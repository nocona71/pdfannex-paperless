# Resolver-to-`pngx` process contract

What `pdfannex-resolver-paperless` requires of the `pngx` command-line client,
and what it does with the answers. `pngx` owns the server URL, credentials and
the Paperless-ngx API; this resolver knows only the process boundary described
here.

Ported from the predecessor repository `paperlessngx-latex` on 2026-12-27 and
verified line by line against `pdfannex-resolver-paperless` and
`pdfannex-paperless-lib.lua`. Where the two disagreed, the code won; the
differences are listed at the end.

**Versions.** Unversioned sources need **`pngx` 0.11.1 or later**. Explicit
`?version=` references need **`pngx` 0.12.0 or later** against a Paperless-ngx
**3.0.0 or later** server.

Every `pngx` call runs with `PNGX_JSON_ERRORS=true`, with a timeout from
`PDFANNEX_PAPERLESS_TIMEOUT` (default 120 s).

## Sources

| source | meaning |
|---|---|
| `pdfannex://paperless/<id>` | the document's current PDF |
| `pdfannex://paperless/<id>?selector=latest` | the same, spelled out |
| `pdfannex://paperless/<id>?version=<vid>` | one exact file version |

## Client probe

`describe` answers from static data and never runs `pngx`. It reports protocol
version 1, scheme `paperless`, and capabilities `resolve` and `status`.

Everything else first locates the client — `PDFANNEX_PAPERLESS_PNGX`, otherwise
`pngx` on `PATH` — and probes it once per process:

```sh
pngx --version
```

The output must match `pngx vX.Y.Z`. The resolver then picks a mode:

| `PDFANNEX_PAPERLESS_MODE` | client ≥ 0.12.0 | client 0.11.x |
|---|---|---|
| `auto` (default) | `versions` | `current` |
| `versions` | `versions` | `unsupported-client` |
| `current` | `current` | `current` |

A missing client, an unparseable version, or a version below 0.11.1 is
`unsupported-client`.

## Version metadata

In `versions` mode, all distinct document IDs are fetched in one call:

```sh
pngx documents versions 1339 1440 --output json
```

The expected shape, a JSON array grouped by requested ID:

```json
[
  {
    "document_id": 1339,
    "versions": [
      {
        "id": 1654,
        "checksum": "…",
        "archive_checksum": "…",
        "is_current": true
      }
    ]
  }
]
```

Validation is strict and fails closed with `invalid-response`: `document_id`
must be an integer, `versions` an array, every entry's `id` a positive integer
and `is_current` a boolean, and every requested ID must appear. A floating
source additionally requires exactly one version flagged `is_current`.

`pngx` fails the whole call when any one ID is unknown. On
`resource-not-found` with more than one ID requested, the resolver retries each
ID singly so the failure is attributed to the right document rather than to all
of them.

## Checksums

`archive_checksum` covers the OCR-processed archive and `checksum` the original
file. The resolver prefers the archive checksum and falls back to the original
when the archive checksum is absent.

An accepted value is hexadecimal, case-insensitive, and **either 32 or 64
digits** — Paperless-ngx reports MD5 for document checksums, and the resolver
hashes the downloaded bytes with whichever algorithm the length implies.
Anything else counts as no usable checksum and the request fails rather than
proceed unverified.

## Download

One call per document, because `--file` takes a single ID:

```sh
pngx documents download 1339 --version 1654 --file <staging>/1339-1654.pdf
```

`--version` is omitted in `current` mode, and the staging name ends in
`-current`. `--original` is never passed, so `pngx` serves the archived PDF.

Downloads land in a private staging directory — `PDFANNEX_PAPERLESS_STAGING`,
by default `$TMPDIR/pdfannex-paperless-$USER` with mode 0700, pruned after an
hour — never in the project. The resolver hands the pdfannex CLI a path; the
CLI owns the stored object.

Each download is then checked, and a failure removes the file rather than leave
it behind:

1. a file exists and is non-empty, else `invalid-artifact`;
2. it is no larger than `PDFANNEX_PAPERLESS_MAX_BYTES` (default 512 MiB), else
   `invalid-artifact`;
3. it looks like a complete PDF — `%PDF-` within the first 1024 bytes and
   `%%EOF` within the last 1024 — else `invalid-artifact`;
4. where a checksum was reported, the bytes match it, else `invalid-artifact`.

## What the resolver does not own

Hashing for the lock, the artifact store, `pdfannex.lock` and
`.pdfannex/resolved.tex` belong to the pdfannex CLI
([decision 0004](decisions/0004-core-owns-identity-and-locking.md)). The
resolver acquires a PDF and reports what it acquired; it keeps no cache of its
own and reads no lock.

This is also why a rebuild makes no `pngx` calls: the CLI does not invoke a
resolver for a source it can satisfy from the store. In `current` mode the
resolved locator stays unversioned and the CLI pins the bytes by SHA-256; in
`versions` mode a floating source resolves to an exact
`?version=<vid>` locator.

## Error codes

Protocol 1 codes the resolver returns, and how `pngx`'s own structured errors
map onto them:

| code | when |
|---|---|
| `unsupported-client` | `pngx` missing, unparseable version, older than 0.11.1, or `?version=`/`MODE=versions` without 0.12.0 |
| `authentication-required` | `pngx` reports `unauthorized` (it folds HTTP 401 and 403) or `config_error` |
| `resource-not-found` | `pngx` reports `not_found`: no such document or file version |
| `temporarily-unavailable` | a timeout, any unmapped `pngx` error code, or a non-zero exit with no structured error; retry |
| `invalid-response` | metadata that fails validation, or output too large to read |
| `invalid-artifact` | not a complete PDF, over the size limit, or a checksum mismatch |
| `invalid-source`, `invalid-request` | a malformed source URI or protocol request |

Structured `pngx` errors are read from stderr as JSON lines and the reported
code is quoted in the resolver's message, with non-alphanumeric characters
stripped. The resolver adds context and does not attempt to reproduce `pngx`'s
error taxonomy.

If the generated input file is missing or does not define a requested
document, the LaTeX package raises its own error pointing the user at
`pdfannex prepare` or the `latexmk` integration.

## Differences from the predecessor's contract

The predecessor's document described a resolver that owned its own lockfile and
cache. Four of its statements were wrong for this repository and are corrected
above:

| predecessor said | actually |
|---|---|
| "Checksums must be SHA-256 hex digests; unrecognized or malformed values fail closed" | 32-digit MD5 **or** 64-digit SHA-256 is accepted, and the hash algorithm follows the length. Paperless-ngx reports MD5. Malformed values still fail closed. |
| Downloads go to `build/paperlessngx-cache/<id>/<vid>.pdf`, a disposable cache with a SHA-256 sidecar | Downloads go to a private 0700 staging directory outside the project and are handed to the CLI. No sidecars, no resolver-owned cache. See [decision 0005](decisions/0005-object-store-is-not-a-cache.md). |
| Pinning uses a source-adjacent `<root-name>.paperless.lock` in formats 2 and 3 | No such file. The core's `pdfannex.lock` and object store do this. See [decision 0004](decisions/0004-core-owns-identity-and-locking.md). |
| Explicit syntax `\paperlessattachment[pages=1-2]{1339}{1654}` | `\includepaperless`, or `\includeannex{pdfannex://paperless/1339?version=1654}{…}`. |

Three things the predecessor's contract never mentioned are documented above
because the code does them: the `pngx --version` probe and mode selection, the
per-ID retry after a batched `resource-not-found`, and the explicit error-code
mapping.
