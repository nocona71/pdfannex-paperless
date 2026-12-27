# 0002 `pngx` is the Paperless-ngx boundary

> **Superseded by [0008](0008-rest-api-through-curl.md), 2026-12-27.**
> **Correction:** `pngx` 0.12.0 was never released. The statement below that
> version support arrived in it is wrong.

Harvested from predecessor `paperlessngx-latex` decision 0002. The decision
stands; the version facts are current as of 2026-12-27.

## Context

The adapter needs authenticated Paperless-ngx access, document download and
machine-readable output. Implementing those again would duplicate a general
client and enlarge the runtime surface of a CTAN package.

[`lukasmalkmus/pngx`](https://github.com/lukasmalkmus/pngx) is a cross-platform
Rust CLI with configuration and authentication, JSON/NDJSON output, structured
errors and active development. Its releases carry prebuilt binaries for Linux
(x86-64, aarch64), macOS (Intel, Apple silicon) and Windows x86-64.

## Decision

`pngx` is the external Paperless-ngx integration boundary. The adapter invokes
it as a child process and reads its structured output. Paperless-ngx
capabilities the adapter lacks are added upstream to `pngx` rather than
implemented here as a private REST path.

## Consequences

No Python runtime is required at build time, and authentication never enters the
LaTeX package: `pngx` owns the server URL and token, and neither appears in
documents, locks or resolver messages. Tests fake `pngx` at the process
boundary ([0006](0006-fake-pngx-process-boundary.md)).

When the decision was taken, `pngx` could not address Paperless-ngx file
versions, which is why [0007](0007-current-pdf-compatibility.md) exists. Version
support arrived in `pngx` 0.12.0; the reduced mode is still supported for older
clients.
