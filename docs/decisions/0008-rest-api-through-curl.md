# 0008 Read the Paperless-ngx REST API directly with curl

2026-12-27. Supersedes [0002](0002-pngx-is-the-boundary.md),
[0006](0006-fake-pngx-process-boundary.md) and
[0007](0007-current-pdf-compatibility.md). Amends
[0001](0001-integration-layer-not-client.md).

## Context

Every user had to install `pngx`, a third-party program, and log in to it. In
return, `pngx` supplied the API paths, credential storage and structured errors.

It cannot supply file versions. The latest release is 0.11.5 (2026-11-03), and
neither it nor the development branch has them. The adapter's `versions` mode
required a `pngx` 0.12.0 that was never released, so it only ever ran against
our fake. The upstream request (lukasmalkmus/pngx#35, 2026-10-04) has no reply.
`pngx` has one maintainer and had no commits in the eight weeks before this
decision.

Paperless-ngx itself offers everything needed through three authenticated GET
requests, including exact file versions from 3.0. This was confirmed on a live
3.5.1 server.

TeX Live's own Lua cannot make HTTPS requests ([0003](0003-no-network-from-tex.md)),
so some external program is needed.

## Decision

The resolver calls the REST API with `curl`. The requests are specified in
[`../paperless-api-contract.md`](../paperless-api-contract.md). There is no
fallback to `pngx`.

The server URL and token come from two environment variables, or from a private
file, because editors started from a desktop often do not see shell variables.
Both always come from the same place, so a token is never sent to a server it
was not configured for.

The scope of 0001 otherwise stands: this is not a general client. It reads one
document's versions, checksum and file, and nothing else.

The curl code stays in this repository. There is one user of it, TeX packages
cannot declare a library dependency, and a separate project would need two
releases for each API change. Reconsider when a second project needs it; the
part most likely to be shared is the generic curl handling, which
`pdfannex-docstore` also has.

## Consequences

- Exact file versions work, and every download is verified, also on servers
  without versions.
- `curl` is the only program needed besides TeX Live. macOS and Windows 10
  (1803) or later include it. Some Linux installations do not, so it is a
  documented requirement with its own error message.
- This is a breaking change: `pngx` users must configure URL and token for this
  package. `PDFANNEX_PAPERLESS_PNGX` and `PDFANNEX_PAPERLESS_MODE` are gone.
  Sources, locks and stored PDFs stay valid.
- API changes are now this package's responsibility. API versions are requested
  explicitly, and Paperless-ngx supports each for at least a year after its
  successor.
- Tests run the real curl against a simulated server. That shows the resolver
  follows the contract, not that the contract matches Paperless-ngx: check a
  live server when the contract changes.
