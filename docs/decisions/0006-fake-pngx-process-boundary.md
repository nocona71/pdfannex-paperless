# 0006 Test against a fake `pngx` process boundary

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

It also means the contract has to be written down somewhere, and in this
repository it is not: the predecessor's `docs/pngx-contract.md` was never carried
over, so the only statements of what the adapter expects from `pngx` are the
minimum versions in the README, the fake under `testsupport/`, and the resolver
source. Porting that document is open work — see the decision log's README.
