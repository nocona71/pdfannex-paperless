# 0006 Test against a fake `pngx` process boundary

> **Superseded by [0008](0008-rest-api-through-curl.md), 2026-12-27.** Tests now
> use a simulated HTTP server. Its token is still a sentinel that must not
> appear in any output.

Harvested from predecessor `paperlessngx-latex` decision 0006; unchanged in
substance, and now also a safety check.

## Context

CI must be deterministic and must not need credentials, a NAS or a live
Paperless-ngx instance. Since `pngx` is the boundary
([0002](0002-pngx-is-the-boundary.md)) and the adapter owns no Paperless-ngx
client of its own, the process boundary is the only seam worth faking.

## Decision

Integration tests put a deterministic fake `pngx` on `PATH`
(`testsupport/bin/pngx`, state in a temporary directory) implementing only the
contract a test needs. The test harness refuses to run if a real `pngx` is
reachable on the test `PATH`, so a developer machine cannot quietly turn a unit
test into a live one. The fake's token is a sentinel value that must never
appear in any output.

A documented manual smoke test covers a real Paperless-ngx instance.

## Consequences

Tests check this adapter's contract without testing `pngx` or duplicating its
internals. When `pngx` changes its output, the fake must be updated
deliberately, which is the point.

It also means the contract has to be written down, rather than inferred from
whatever `pngx` happens to be installed: it is in
`docs/pngx-contract.md` (removed with 0008), which the fake under
`testsupport/` is expected to satisfy.
