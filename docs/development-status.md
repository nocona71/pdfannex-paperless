# Development status and decision log

Resume point for any agent or person continuing this work. Keep it current:
add each decision with its reason, each completed step with its evidence,
and the next action whenever work pauses.

Plan: [superpowers/plans/2026-12-19-pdfannex-paperless.md](superpowers/plans/2026-12-19-pdfannex-paperless.md).
The original brief is kept privately in `docs/local/` (git-ignored, it
contains machine paths).

## Provenance (2026-12-19)

| Input | Exact reference |
|---|---|
| Template | `nocona71/pdfannex-adapter-template` `1937f6607963df416a5b29830340008d36ec040f` (2026-10-07), copied with `git archive`, fresh history |
| Original core release pin | `pdfannex-v0.7.5`, `pdfannex-ctan-v0.7.5.zip`, SHA-256 `f7b8f5169954c8d07be6411f98612d209e35752ef9045a3eb357dbf30cbb27cf` (downloaded with `gh release download`; the CLI in the zip is byte-identical to `cli/pdfannex` at the tag) |
| Template's original pin | `pdfannex-v0.5.1` (CLI byte-identical to v0.7.4; only `pdfannex.sty` and spec wording differ) |
| pngx | 0.11.1 installed locally; latest release 0.11.5; 0.12.0 (file versions) unreleased |
| pngx error taxonomy | read from pngx `v0.11.1` `crates/pngx/src/main.rs`, `crates/pngx-client/src/error.rs` |

## Tool baseline

texlua: LuaTeX 1.22.0 (TeX Live 2025) · latexmk 4.87 · l3build present ·
Python 3.12.3 · GNU Make 4.3 · curl 8.5.0 · pngx 0.11.1 · shellcheck 0.12.0
(not installed system-wide; a scratch venv with `pip install shellcheck-py`
was used) · actionlint missing (CI only).

The user tree has an older `pdfannex.sty` in `texmf-local` that differs
from the pinned core release. Tests put the pinned release first on `TEXINPUTS`;
never rely on `kpsewhich pdfannex.sty` in tests.

Unchanged template, pinned v0.5.1: `make core-dependency`, `make test-fast`
(5 + 2 tests), `test_fixture.py` (10), `test_integration.py` (6),
`test_package.py` (2), `shellcheck`, `make package` all passed.

## Decisions

D1. **Names.** Package `pdfannex-paperless`, scheme `paperless`, resolver
`pdfannex-resolver-paperless`, command `\includepaperless`. These follow
`spec/08` (which already uses `paperless` as its example) and the template's
naming rule. The docstore adapter uses `\includedoc`/`docstore`, so there is no
collision.

D2. **Original core pin v0.7.5.** Pinned to v0.7.4 until the class-neutral
list-heading fix (nocona71/pdfannex#54) made `\listofannexes` work in letter
classes. The CLI is identical to the template's v0.5.1, the package is newer,
and it is the latest release. The supported minimum for
users stays "a pdfannex with `\NewAnnexSource`" (checked at load time).

D3. **Locators.** `pdfannex://paperless/<id>` (current document),
`?selector=latest` (the same, explicit), `?version=<vid>` (exact file
version). Ids are `[1-9][0-9]{0,9}`. Exactly zero or one query parameter.
Percent escapes, fragments, user info, extra path segments and anything
else are `invalid-source`, and unknown options are `unsupported-source-option`.
All of this is checked before any process starts. The core does not
normalize `…/1339` and `…/1339?selector=latest` into one lock key; they lock
separately but resolve identically.

D4. **Client modes.** `pngx --version` is probed once per resolver run, only
when a remote call is needed:

- 0.12.0 or later: `versions` mode.
- 0.11.1 to 0.11.x: `current` mode.
- Older, unparsable or missing: `unsupported-client`.

`PDFANNEX_PAPERLESS_MODE=auto|current|versions` overrides the choice, for
example for pngx 0.12 against a Paperless-ngx server older than 3.0, which has no file
versions. `unsupported-client` is a new request-level code. `spec/08` lists
example codes and the CLI prints any code verbatim.

D5. **Resolved identity.**

- In versions mode: `pdfannex://paperless/<id>?version=<vid>`.
- In current mode: `pdfannex://paperless/<id>`. The core pins the bytes. Exact recovery then re-downloads the current file, and the core's hash check fails if it changed.

D6. **Checksums.** Paperless-ngx historically used MD5 for `checksum` and
`archive_checksum`. Because pngx 0.12 is unreleased, checksum behavior was not
verified against a real server. The adapter accepts 32-hex (MD5,
`md5.sumhexa` in texlua) and 64-hex
(SHA-256) values, compares the archive checksum, and falls back to the
original checksum when the archive one is null. Anything else fails closed.
Live verification remains open.

D7. **Error mapping** (pngx `--json-errors`, last JSON line on stderr):

| pngx code | Adapter code |
|---|---|
| `not_found` | `resource-not-found` |
| `unauthorized` (pngx folds 401 and 403), `config_error` | `authentication-required` |
| `network_error`, `timeout`, `io_error`, `server_error`, `scheme_mismatch`, `invalid_url`, timeouts | `temporarily-unavailable` |
| anything else | `temporarily-unavailable` |

`permission-denied` cannot be distinguished, because pngx folds 403 into
`unauthorized`. Raw pngx messages are not echoed, since they may contain
server details. Only the pngx code and exit status are reported.

D8. **Artifacts and staging.** The core never deletes returned artifact
paths (`cli/pdfannex` `prepare`). The adapter stages downloads in a private
per-user directory, `$TMPDIR/pdfannex-paperless-<user>` (mode 0700 on POSIX,
checked before use), or `PDFANNEX_PAPERLESS_STAGING`. At the start of each
run it removes staged files older than one hour. Status downloads are
deleted immediately. Failed downloads are removed before returning.

D9. **Bounds.** Timeout `PDFANNEX_PAPERLESS_TIMEOUT` (default 120 s, POSIX
via coreutils `timeout` when present, Windows via `WaitForExit`). Maximum
artifact size `PDFANNEX_PAPERLESS_MAX_BYTES` (default 512 MiB). Metadata
output is limited to 16 MiB.

D10. **Batching.** A single `pngx documents versions <ids…>` call covers
distinct ids. pngx fails the whole call when one id is missing, so on
failure the adapter retries per id to isolate results. Downloads are per id,
because `--file` accepts only one id.

D12. **Extra request-level codes.** `unsupported-client` (pngx missing,
too old or unparsable, or a version request without version support),
`invalid-response` (malformed pngx metadata or checksum) and
`invalid-artifact` (not a complete PDF, too large, or checksum mismatch).

D13. **LuaTeX `os.execute`** returns the raw wait status (exit << 8), not
Lua 5.3's `true, "exit", n`. `lib.run` decodes both. The core's
`run_process` only tests for 0, so it is unaffected.

D14. **Library file name.** `adapter-lib.lua` became
`pdfannex-paperless-lib.lua`. Both this adapter and docstore install their
helper library under `texmfscripts`. The kpathsea fallback lookup could
otherwise load the other adapter's library.

D11. **No commits yet.** Committing was not explicitly authorized. The
repository has `git init` but no commits, and the template SHA above lets
anyone reproduce the diff.

D15. **Staging files and the CLI.** The core reads each artifact once, in
`prepare`, and then never again, so a one-hour prune is safe. A `prepare`
running longer than an hour would be the only conflict.

D16. **`texlive_e2e.py` runs only in CI.** It calls `tlmgr install` into
TEXMFDIST, which would modify the developer's own TeX installation.

D17. **Install from releases.** The release workflow attaches
`pdfannex-paperless.tds.zip` and `install-texmfhome-tds.sh` to each GitHub
release, and the install guide downloads them with `gh release download`.
pdfannex releases get the same assets since nocona71/pdfannex PR #53; the
`pdfannex-v0.7.4` release had them added afterwards by re-running its
release build. The guide keeps the checkout path as a fallback for older
core releases. `.release-please-manifest.json` starts at
`0.0.0` (nothing released), and `.release-please-config.json` sets
`"initial-version": "0.1.0"`. Without it, Release Please gives a first
release its default 1.0.0, as happened in release PR #2;
`bump-minor-pre-major` only affects bumps after a 0.x release. The setting
only applies while no release exists, so it never needs removing.

D18. **Core pin v0.9.0.** Integration and package tests use the published
`pdfannex-ctan-v0.9.0.zip` (SHA-256
`e8359575baccadd5acb829dfa3216acf6a6f84ec1cdc3ffb2985ab4b5cbdc492`).
The adapter still supports cores with `\NewAnnexSource`; `\annexlink` and
linked page references require 0.8.0. Core 0.9.0 includes the CLI hardening
and refuses unknown `layout` and `pagination` values rather than silently
falling back to defaults.

D20. **REST API instead of pngx (2026-12-27).** See
[decision 0008](decisions/0008-rest-api-through-curl.md) and the
[API contract](paperless-api-contract.md). Replaces D4, D7, D10 and the pngx
parts of D6, D9, D12 and D19. The provenance and 2026-12-19 evidence below and
above are kept as history. pngx 0.12.0 was never released.

D19. **Resolver discovery and build gates.** Load the adapter library by its
located path, ignore relative and empty PATH entries for executable lookup,
and keep explicit pngx paths supported. Test targets check required tools up
front. Packaging fails when the manual has overfull boxes.

## Progress

- [x] Baseline and provenance (above)
- [x] Task 1: rename and pin v0.7.4
- [x] Task 2: process boundary (`lib.run`, staging, MD5)
- [x] Tasks 3 and 4: resolve and status (`test_paperless.py`, 37 tests)
- [x] Task 5: `pdfannex-paperless.sty` and `test_integration.py` (11 tests, including the shipped examples)
- [x] Task 6: packaging (`test_package.py`, 3 tests: CTAN and TDS installs,
      latexmk with pdfLaTeX, XeLaTeX and LuaLaTeX, a `build` output
      directory, offline rebuild, archive hygiene, name-collision check),
      `e2e_ctan.py` locally, docs, examples, CI renames

## Verification evidence (2026-12-19, local)

- `make test` exit 0: shellcheck (from a scratch venv) plus 5 + 37 + 11 + 3 tests.
- `make conformance`: ok (fake pngx, 1339 present, 999999 absent).
- `make package`: ok. The CTAN archive holds 8 files, with no template
  identifiers, test secrets or test support files.
- `python3 e2e_ctan.py <core zip> pdfannex-paperless-ctan.zip`: OK.
- Mutation check: dropping `?version=` from resolved locators fails 3
  integration and 2 module tests.
- Real pngx 0.11.1 against an unreachable `127.0.0.1:9` (isolated config):
  `temporarily-unavailable … network_error (exit 4)`; the token was not echoed.
- Reference checkouts were not modified by this work (git status unchanged).

## Not verified / open risks

1. **Real servers:** passes with Paperless-ngx 2.20.0, 3.0.0 and 3.6.3
   (`live_paperless.py`, 2026-12-27). Other releases are untested.
2. **Windows and macOS:** the resolver and integration tests pass on GitHub's
   runners (`.github/workflows/compatibility.yml`). Packaging tests and
   latexmk builds run on Linux only. On Windows nine resolver tests are
   skipped, and file permissions of the configuration file are not checked.
3. **MiKTeX is untested.**
4. **`pdfannex` on Windows** can put a UTF-8 byte order mark in front of the
   request. The resolver ignores it.
5. `texlive_e2e.py` has not run locally (it installs into TEXMFDIST); it
   runs in CI as part of `ctan-e2e`.
6. **Core release archives are not byte-reproducible.** Re-running
   pdfannex's release build for `pdfannex-v0.7.4` produced a CTAN zip with a
   different SHA-256; the original (pinned in `core_dependency.py`) was put
   back on the release. Re-running a release build on an old tag replaces
   that zip, so restore the original afterwards or update the pin.

## Next action

0.1.0 is released (tag `pdfannex-paperless-v0.1.0`, with the CTAN zip,
the TDS zip and the installer), and `main` is protected by the
`main-branch-protection` ruleset (pull request and the `check` status
check required). Next: release the
change to curl. The Cadence demo still
pins adapter 0.2.0 and pngx in its Docker image; move it to the first release
without pngx.
Publishing a release or submitting to CTAN needs the user's approval.

## Product-owned storyboards

Move editorial content to the product and share rendering through workflow_call. Initial automatic outputs are labelled storyboard animatics. Capture via programatic-demo remains pending. Verification in progress.
