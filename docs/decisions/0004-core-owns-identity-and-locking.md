# 0004 Identity and locking belong to pdfannex core

Supersedes predecessor `paperlessngx-latex` decision 0004, "Pin implicit document
references in a source-adjacent lockfile". The principle survives; the mechanism
does not, and the predecessor's file names no longer exist.

## Context

The predecessor owned its own reproducibility machinery: a source-adjacent
version-2 JSON lockfile named after the document, such as `brief.paperless.lock`,
recording document ID, version ID and two checksums. Moving onto `pdfannex` moved
all of that into the core, which already locks annex inputs for every source type
and must be able to hold several schemes in one project.

Keeping an adapter-specific lockfile beside the core's would have meant two
records of what a document is, which can disagree.

## Decision

The adapter owns no lock and no store. `pdfannex` core owns `pdfannex.lock`, the
SHA-256-addressed object store under `.pdfannex/`, the generated input file
`.pdfannex/resolved.tex`, and the `init`, `prepare`, `status`, `update` and
`verify` commands. Under Resolver Protocol 1 this resolver only acquires a PDF
and reports what it acquired.

The predecessor's distinction between implicit and explicit references is kept,
expressed in the source URI rather than in a lockfile format:

| source | meaning |
|---|---|
| `pdfannex://paperless/1339` | the current PDF, pinned on first resolution |
| `pdfannex://paperless/1339?selector=latest` | the same, written out |
| `pdfannex://paperless/1339?version=1654` | exactly that file version |

Upstream change is never accepted automatically. `pdfannex status` reports a
newer version and `pdfannex update` accepts it.

## Consequences

One lock covers a mixed-source document, and a project that also includes local
PDFs or another scheme needs no second mechanism. Anything the predecessor's
lockfile format did that the core's does not is a core issue, not an adapter
workaround.

Users migrating from `paperlessngx-latex` have no upgrade path for an existing
`*.paperless.lock`: it is not read, and such a project is re-locked from scratch.
