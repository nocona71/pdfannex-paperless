# 0001 A LaTeX integration layer, not a Paperless-ngx client

> **Amended by [0008](0008-rest-api-through-curl.md), 2026-12-27.** The resolver
> now makes three REST requests itself and has its own URL and token setting.
> **Correction:** the last sentence below is wrong. File-version support was
> requested from `pngx`, but never contributed or released.

Harvested from predecessor `paperlessngx-latex` decision 0001; unchanged in
substance.

## Context

Including Paperless-ngx documents in LaTeX needs LaTeX syntax, resolution of
document references into local files, build-tool integration and reproducible
version pinning. Generic Paperless-ngx API work — search, edit, upload,
authentication, configuration — already belongs to dedicated clients.

## Decision

This package is a LaTeX integration layer. In scope: LaTeX commands for
Paperless-ngx document references, build-time resolution into local files,
build integration, version locking, and CTAN packaging and documentation.

Out of scope unless the integration boundary requires it: general Paperless-ngx
search, edit or upload features; a second authentication or configuration stack;
anything resembling a competing REST client.

## Consequences

The package stays small. Capabilities that Paperless-ngx users would want
generally are contributed upstream to the client where practical, which is what
happened with file-version support (see [0007](0007-current-pdf-compatibility.md)).
