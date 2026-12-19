# pdfannex-paperless

> Status: early release (0.1.0). Like the other pdfannex packages it is CTAN
> ready (`make package` builds the CTAN archive) but not available on CTAN;
> install from the GitHub release as described below.

Paperless-ngx documents as [`pdfannex`](https://github.com/nocona71/pdfannex)
annexes:

```latex
\documentclass{article}
\usepackage{pdfannex-paperless}
\begin{document}
See Annex~\annexref{invoice} on page~\annexpageref{invoice}.
\listofannexes
\includeannex[label=contract]{contract.pdf}{Contract}
\includepaperless[label=invoice,pages=1-2]{1339}{Invoice}
\includeannex{pdfannex://paperless/1339?version=1654}{Earlier invoice}
\end{document}
```

TeX never contacts Paperless and needs no shell escape. The `pdfannex` CLI
runs this adapter's resolver during `pdfannex prepare` and `pdfannex update`.
The resolver downloads PDFs through [pngx](https://github.com/lukasmalkmus/pngx).
The CLI stores each PDF by SHA-256 in `.pdfannex/` and locks it in
`pdfannex.lock`. Later builds use the stored copies, even offline. A newer
Paperless version enters the document only after `pdfannex update`.

## Requirements

| Component | Version |
|---|---|
| `pdfannex` | 0.2.0 or later (`\NewAnnexSource`); tested with 0.7.5 |
| `texlua` | TeX Live |
| `pngx` | 0.11.1 or later for current PDFs. 0.12.0 or later, with Paperless-ngx 3.0.0 or later, for file versions |

Documents with only local PDFs need neither this package nor pngx.

## Quick start

1. Install `pdfannex` and this adapter from their GitHub releases (TDS archive
   plus installer, no checkout needed), see
   [docs/manual-native-texlive-sanity-check.md](docs/manual-native-texlive-sanity-check.md).
2. Configure pngx for your server: `pngx auth login`.
3. Build:

   ```sh
   pdfannex init                  # once per project
   pdflatex document              # records the requested sources
   pdfannex prepare document.tex  # downloads and locks them
   pdflatex document && pdflatex document
   ```

   With pdfannex's opt-in latexmk integration, `latexmk document.tex` does all
   of this.
4. Later: `pdfannex status document.tex` reports newer Paperless versions, and
   `pdfannex update document.tex` accepts them.

Examples: [examples/](examples/) — a current-version document, a
version-pinned one, and a KOMA-Script letter whose enclosures come from
Paperless.

## Sources

| Source | Meaning |
|---|---|
| `pdfannex://paperless/1339` (`\includepaperless{1339}{…}`) | the current PDF |
| `pdfannex://paperless/1339?selector=latest` | the same |
| `pdfannex://paperless/1339?version=1654` | exactly file version 1654 |

With pngx 0.12.0 or later, a current document is locked as its exact
version, and a lost stored PDF is downloaded again by that version. With
pngx 0.11.x the lock is a byte *snapshot* of the current PDF. Once
Paperless changes the document, a lost snapshot cannot be restored, and
`pdfannex prepare` fails instead of using different content. Keep
`.pdfannex/` for as long as you need offline rebuilds.

## Configuration, storage and privacy

pngx owns the server URL and token. They never appear in documents, locks
or resolver messages. The resolver reads only:

| Variable | Default | Meaning |
|---|---|---|
| `PDFANNEX_PAPERLESS_PNGX` | `pngx` on `PATH` | pngx executable |
| `PDFANNEX_PAPERLESS_MODE` | `auto` | `current` or `versions` to override the detected client |
| `PDFANNEX_PAPERLESS_TIMEOUT` | `120` | seconds per pngx call |
| `PDFANNEX_PAPERLESS_MAX_BYTES` | `536870912` | largest accepted PDF |
| `PDFANNEX_PAPERLESS_STAGING` | `$TMPDIR/pdfannex-paperless-$USER` | private (0700) download directory, pruned after one hour |

`.pdfannex/objects/` holds copies of your Paperless PDFs. Protect it like the
documents themselves, and decide deliberately whether to commit it.

## Troubleshooting

| Error code | Meaning |
|---|---|
| `unsupported-client` | pngx missing or older than 0.11.1, or `?version=` without pngx 0.12.0 |
| `authentication-required` | pngx is not logged in, or the token lacks access (pngx reports 401 and 403 alike) |
| `resource-not-found` | no such document or file version |
| `temporarily-unavailable` | network, server or timeout problem; retry |
| `invalid-artifact` | not a complete PDF, too large, or checksum mismatch |
| `invalid-response` | unexpected pngx metadata |
| `hash mismatch` (from pdfannex) | the document changed after a snapshot lock |

## Migrating from paperlessngx

The standalone [`paperlessngx`](https://github.com/nocona71/paperlessngx-latex)
package keeps working. See [docs/migration.md](docs/migration.md) for
translating `\paperlessattachment` and keeping old snapshots.

## Development

| Command | What it does |
|---|---|
| `make test` | shellcheck, module tests (`test_paperless.py`), integration with the pinned core (`test_integration.py`), packaging and installed builds (`test_package.py`) |
| `make test-fast` | core pin and packaging checks |
| `make conformance` | generic Resolver Protocol 1 check |
| `make package` | CTAN archive `pdfannex-paperless-ctan.zip` and TDS archive in `build/distrib/tds/` |

The tests never contact a Paperless server. `testsupport/bin/pngx` stands in
for pngx and is first on an isolated `PATH`. The tests refuse to run if a
real pngx is reachable there. The core dependency is a pinned, checksummed
`pdfannex` release (`core_dependency.py`), not a sibling checkout. Decisions
and status: [docs/development-status.md](docs/development-status.md).

This repository started from
[pdfannex-adapter-template](https://github.com/nocona71/pdfannex-adapter-template)
(commit `1937f66`).

## License

LaTeX Project Public License 1.3c or later; see [LICENSE](LICENSE). Code
derived from `pdfannex` and its adapter template keeps that license.
