# pdfannex-paperless Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A separately installable `pdfannex` source adapter that resolves `pdfannex://paperless/<id>` through `pngx`, so Paperless-ngx PDFs are locked, rebuilt offline and updated only by explicit `pdfannex update`.

**Architecture:** Start from `pdfannex-adapter-template` (commit 1937f66). The texlua resolver `pdfannex-resolver-paperless` speaks Resolver Protocol 1 and runs `pngx` as a child process. All lock, store and map state stays in the pinned `pdfannex` CLI. `pdfannex-paperless.sty` only registers `\includepaperless`.

**Tech Stack:** texlua (LuaTeX 1.22), Python 3 unittest, l3build, pdfannex v0.7.4 (pinned release), pngx 0.11.1 (live) / fake pngx (tests).

**Spec:** `docs/local/VSCODE-HANDOFF.md` (private brief, not tracked), core `spec/08` and `spec/09` at `pdfannex-v0.7.4`, standalone `docs/pngx-contract.md`. Decisions: `docs/development-status.md`.

## Global Constraints

- Scheme `paperless`; package `pdfannex-paperless`; command `\includepaperless[opts]{id}{title}`; resolver `pdfannex-resolver-paperless`.
- Locators: `pdfannex://paperless/<id>`, `?selector=latest`, `?version=<vid>`; ids are positive decimal, at most 10 digits, no leading zero.
- `describe` never runs pngx; stdout carries protocol JSON only; diagnostics go to stderr; no secret or raw pngx message is echoed.
- pngx is always called as `PNGX_JSON_ERRORS=true pngx …` with an argument vector (no shell interpolation of document data), bounded by a timeout.
- Archived PDF only (never `--original`); validate `%PDF-` in the first 1024 bytes and `%%EOF` in the last 1024.
- Configuration via `PDFANNEX_PAPERLESS_*` env only; pngx owns URL/token.
- No sibling checkout at build or test time; core comes from the pinned release (`core_dependency.py`).
- Tests never contact a real Paperless server: fake pngx first on an isolated `PATH`.

## Review Focus

1. Paperless checksum format: MD5 (32 hex) vs SHA-256 (64 hex) on real servers. Expect both accepted; tested in Task 3 (`test_md5_and_sha256_checksums`).
2. One missing ID in a batch must not fail the others; pngx fails the whole `versions` call. Fallback to per-ID calls (Task 3, `test_batch_isolates_missing_document`).
3. Hanging pngx. Expect `temporarily-unavailable` after the timeout (Task 2, `test_timeout`).
4. Snapshot lock and a later pngx 0.12 upgrade: status and recovery must still compare bytes (Task 4, `test_snapshot_lock_after_upgrade`).
5. Stale staged artifacts left in temp. Expect pruning after one hour and a private directory (Task 2, `test_staging_is_private_and_pruned`).

---

### Task 1: Rename the template to paperless

**Files:** all `fixture` files → `paperless`; `Makefile`, `build.lua`, `scripts/package`, `ctan/*`, workflows, release config, `core_dependency.py` (pin v0.7.4).

- [ ] Rename files and identifiers; pin `pdfannex-v0.7.4` (tag, asset, SHA-256 verified against GitHub release).
- [ ] `make test-fast` green; `grep -ri fixture` hits only generic test-double wording.

### Task 2: Process boundary and staging (`adapter-lib.lua`)

**Produces:** `lib.run(argv, opts) -> ok, exit_code, stdout_path, stderr_text` (timeout and size bound); `lib.staging_dir() -> path | nil, err`; `lib.prune_staging(dir, max_age_s)`; `lib.pngx_error(stderr_text) -> code | nil`; `lib.md5_hex`, `lib.sha256_hex`.

- [ ] Tests (`test_paperless.py`): `test_timeout`, `test_staging_is_private_and_pruned`, `test_arguments_are_not_shell_interpreted`, `test_secret_not_echoed`.
- [ ] Implement; POSIX uses `timeout` when present, Windows uses the core's PowerShell runner extended with `WaitForExit(ms)` and stderr redirect.

### Task 3: Resolver resolve path (`pdfannex-resolver-paperless`)

**Produces:** `parse_source(s) -> {id, version|nil, selector|nil} | nil, code, msg`; `client_mode() -> "versions"|"current" | nil, code, msg`.

- [ ] Fake pngx `testsupport/fake-pngx/pngx` (Python) driven by a JSON state file `FAKE_PNGX_STATE` and call log `FAKE_PNGX_LOG`.
- [ ] Tests: locator grammar (valid + malicious), describe without pngx, current mode download, versions mode (one batched `versions` call, exact version download, resolved `?version=`), explicit version membership check, `?version=` in current mode → `unsupported-client`, missing/old/unparsable pngx, error mapping (`not_found`→`resource-not-found`, `unauthorized`/`config_error`→`authentication-required`, network/timeout/server→`temporarily-unavailable`), invalid/truncated/empty/HTML PDF, checksum mismatch, `test_md5_and_sha256_checksums`, `test_batch_isolates_missing_document`, conformance.

### Task 4: Status path

- [ ] Tests: floating versioned lock → `update-available` when current id differs (equality, not order); explicit version stays `up-to-date`; vanished locked version → `resource-not-found`; snapshot lock compares current bytes to `lockedSha256`; `test_snapshot_lock_after_upgrade`; status never writes files; unparsable resolved → `unknown`.

### Task 5: LaTeX package and integration

- [ ] `pdfannex-paperless.sty` registers `\includepaperless`; older core fails clearly.
- [ ] `test_integration.py` with pinned CLI + fake pngx: mixed local + Paperless + repeated ranges; offline locked rebuild with zero pngx calls; controlled update; explicit old version stays pinned; missing versioned object restored exactly; missing changed snapshot fails; verify detects tampering; failed batch keeps lock and map.

### Task 6: Packaging, docs, CI

- [ ] `test_package.py` CTAN/TDS install with fake pngx; archive scan for stale identifiers/secrets; collision check with docstore names.
- [ ] README quick start, dependency matrix, privacy, troubleshooting; `ctan/` manual; `docs/migration.md`; example `examples/`.
- [ ] Wire conformance into `make test`; update workflows' names.
