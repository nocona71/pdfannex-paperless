# pdfannex-paperless

[![CI](https://github.com/nocona71/pdfannex-paperless/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nocona71/pdfannex-paperless/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fnocona71%2Fpdfannex-paperless%2Fmain%2F.release-please-manifest.json&query=%24%5B'.'%5D&label=version&prefix=v&color=blue)](https://github.com/nocona71/pdfannex-paperless/releases/latest)
[![License: LPPL 1.3c](https://img.shields.io/badge/license-LPPL%201.3c-green)](LICENSE)
[![Engines](https://img.shields.io/badge/engines-pdfLaTeX%20%7C%20LuaLaTeX%20%7C%20XeLaTeX-informational)](#requirements)
[![No shell-escape](https://img.shields.io/badge/shell--escape-not%20required-success)](#how-it-works)
[![Offline rebuilds](https://img.shields.io/badge/annex%20inputs-locked%20%26%20offline-success)](#sources)
[![pdfannex](https://img.shields.io/badge/pdfannex-%E2%89%A5%200.9.0-blueviolet)](https://github.com/nocona71/pdfannex)
[![Paperless-ngx](https://img.shields.io/badge/Paperless--ngx-integration-17541f)](https://docs.paperless-ngx.com/)

Your invoices, contracts and official letters already live in Paperless-ngx.
When a report, an application or a letter has to carry them as annexes, the usual
route is to download each PDF, drop it into the project folder, and hope nobody
replaces it. This package removes that step: you name the document, and the
first preparation downloads and locks its PDF in your project. Keep
`pdfannex.lock` and `.pdfannex/` to rebuild without Paperless-ngx.

![Three-panel comic. Annexo the octopus is annoyed at downloading the same invoice from Paperless-ngx again. Then Annexo points at document ID 1339, and pdfannex-paperless brings a copy of the PDF into a treasure chest labelled pdfannex. The finished document shows the invoice as Annex A, with the chest locked and no network.](docs/images/annexo-paperless-offline.png)

> ***From Paperless to LaTeX. Reference once, rebuild anytime.***

Comic: © 2026 Toni Incog, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

```latex
\documentclass{article}
\usepackage{pdfannex-paperless}
\begin{document}
See \annexref{invoice} on page~\annexpageref{invoice}.
\listofannexes
\includeannex[label=contract]{contract.pdf}{Contract}
\includepaperless[label=invoice,pages=1-2]{1339}{Invoice}
\includeannex{pdfannex://paperless/1339?version=1654}{Earlier invoice}
\end{document}
```

## From Paperless to a LaTeX annex

[![Silent 20-second sped-up preview of the full user guide](demos/paperless-introduction/media/storyboard-preview.gif)](demos/paperless-introduction/media/storyboard-preview.mp4)

Silent, sped-up preview. [Watch the full video with audio](https://github.com/user-attachments/assets/a47fd05a-8c92-4398-9c4e-46180e37312f).

## What you get

- **Documents by ID, not by file path.** `\includepaperless{1339}{Invoice}`
  attaches Paperless-ngx document 1339. No manual download, no stale copy in the
  project folder, no file to keep in sync.
- **Locked annex inputs.** Every fetched PDF is stored by SHA-256 and recorded
  in `pdfannex.lock`. With the lock and stored files intact, later builds use
  the same annex inputs offline. A newer Paperless-ngx document version is
  accepted only when you run `pdfannex update`.
- **Local and archived PDFs side by side.** Both are annexes of the same kind,
  in one numbered list, with cross references, page references and PDF
  bookmarks — from [pdfannex](https://github.com/nocona71/pdfannex), the core
  this plugs into.
- **Pick the pages you need.** `pages=1-2` attaches a page range; the rest of
  the document stays out.
- **Letters, reports, applications.** Works with any document class, including
  KOMA-Script letters, where the annexes become numbered enclosures with an
  enclosure list.
- **Your credentials stay out of the project.** The server URL and token live
  in a private file or in environment variables, never in your `.tex` files,
  your lock file or any error message — so a document can be shared or
  published without leaking where it came from.

## How it works

TeX never contacts the Paperless-ngx server and needs no shell escape. During
the build, LaTeX only *records* which documents it wants. The `pdfannex` command-line tool
then runs this adapter's resolver, which downloads the PDFs from the
Paperless-ngx REST API with `curl` and checks them against the checksum the
server reports. The tool stores the PDFs in `.pdfannex/` and writes
`pdfannex.lock`. The next LaTeX run includes the stored files.

Keep the lock and artifact store with your project to reuse the same annex
inputs offline, on your machine, a colleague's, or in CI. The final PDF is not
guaranteed to be byte-identical: its output also depends on the TeX toolchain,
fonts, timestamps and other build settings.

> Status: early release. Like the other pdfannex packages it is CTAN ready
> (`make package` builds the CTAN archive) but not available on CTAN.

## Install

Neither `pdfannex` nor this adapter is on CTAN yet. Install both from their
GitHub releases into your TeX Live user tree (`TEXMFHOME`, no `sudo`). With
the GitHub CLI:

```bash
tmp="$(mktemp -d)"
core="$tmp/core"
adapter="$tmp/adapter"
mkdir -p "$core" "$adapter"
gh release download --repo nocona71/pdfannex --dir "$core" \
  --pattern pdfannex.tds.zip --pattern install-texmfhome-tds.sh
gh release download --repo nocona71/pdfannex-paperless --dir "$adapter" \
  --pattern pdfannex-paperless.tds.zip --pattern install-texmfhome-tds.sh
bash "$core/install-texmfhome-tds.sh" install "$core/pdfannex.tds.zip"
bash "$adapter/install-texmfhome-tds.sh" install "$adapter/pdfannex-paperless.tds.zip"
```

### Install with curl

Alternatively, install the core and adapter without the GitHub CLI:

```bash
curl -fsSL https://github.com/nocona71/pdfannex/releases/latest/download/install-latest.sh | bash
curl -fsSL https://github.com/nocona71/pdfannex-paperless/releases/latest/download/install-latest.sh | bash
```

Run the same commands again to upgrade. Each script first checks that everything
it needs is installed, including `curl`, and then asks for confirmation; to
inspect before executing, download the script with `curl -fsSLO` and read it.
The adapter script installs only the adapter, not the core. A first
installation prints "no recorded installation", which is expected. Neither
script replaces files that you unpacked by hand; remove those first. Ensure
`pdfannex` is on `PATH` when using the automatic latexmk build.

The [install guide](docs/manual-native-texlive-sanity-check.md) has a
browser-download alternative and instructions to upgrade or uninstall.

### Connect to your server

You need the server address and your API token. Copy the token from
**My Profile** in the Paperless-ngx web interface (click your user name).

The install script asks for both at the end, checks that the server accepts
them and saves them. It never changes an existing configuration file. To
connect later, run the script again, or create the private file yourself:

```sh
mkdir -p ~/.config/pdfannex-paperless
(umask 077; touch ~/.config/pdfannex-paperless/config)
chmod 600 ~/.config/pdfannex-paperless/config
```

and put the address and token in it with a text editor:

```text
url = https://paperless.example.org
token = 0123456789abcdef
```

On Windows the file is `%APPDATA%\pdfannex-paperless\config`. In CI, set
`PDFANNEX_PAPERLESS_URL` and `PDFANNEX_PAPERLESS_TOKEN` instead.

### Upgrading from 0.3.0 or earlier

Upgrade as described above. The adapter no longer uses `pngx`: create the
configuration file above; `pngx` can be uninstalled if you do not use it
otherwise. Documents, locks and stored PDFs keep working. `PDFANNEX_PAPERLESS_PNGX` and
`PDFANNEX_PAPERLESS_MODE` no longer have any effect.

## Requirements

| Component | Version |
|---|---|
| `pdfannex` | 0.9.0 or later (tested with 0.9.0) |
| `texlua` | TeX Live |
| `curl` | included in macOS and Windows 10 (1803) or later; on Linux, install it with your package manager if it is missing |
| Paperless-ngx | 3.0 or later for exact file versions; 2.20 for current PDFs only |

Documents with only local PDFs do not need this package.

## Quick start

In a new directory, save this as `document.tex`, with the ID of one of your own
documents instead of `1339`:

```latex
\documentclass{article}
\usepackage{pdfannex-paperless}
\begin{document}
\includepaperless{1339}{Invoice}
\end{document}
```

Then run:

```sh
pdfannex init                # once per project
latexmk -pdf document.tex    # downloads and locks the PDF, then builds
```

With `pdfannex` 0.10.0 or later, `init` also creates the `.latexmkrc` that lets
`latexmk` prepare the annexes. If the project already has a `latexmk`
configuration, `init` prints the lines to add to it. Without `latexmk`, run
`pdflatex -interaction=nonstopmode document.tex`, `pdfannex prepare document.tex`
and `pdflatex document.tex`; the first run reports the source as unresolved.

TeXstudio setup, Windows instructions and recovery are in the TeXstudio
section of the [package manual](ctan/pdfannex-paperless-doc.tex). Later,
`pdfannex status document.tex` reports newer versions of Paperless-ngx documents and
`pdfannex update document.tex` accepts them.

Examples: [examples/](examples/) — a current-version document, a
version-pinned one, and a KOMA-Script letter whose enclosures come from
Paperless-ngx.

## LaTeX command reference

The [package manual](ctan/pdfannex-paperless-doc.tex) documents
`\includepaperless`, inherited `pdfannex` commands and their options. The
CTAN and TDS archives include the manual as `pdfannex-paperless-doc.pdf`;
after installation, open it with `texdoc pdfannex-paperless`. See the
`pdfannex` manual for further examples and details of the core package.
With `pdfannex` 0.8.0 or later, `\annexlink{invoice}{the invoice}` links custom
text to an annex.

## Sources

| Source | Meaning |
|---|---|
| `pdfannex://paperless/1339` (`\includepaperless{1339}{…}`) | the current PDF |
| `pdfannex://paperless/1339?selector=latest` | the same |
| `pdfannex://paperless/1339?version=1654` | exactly file version 1654 |

With Paperless-ngx 3.0 or later, a current document is locked as its exact
version, and a lost stored PDF is downloaded again by that version, unless it
was [reprocessed](#rebuilding-a-document-later) or deleted meanwhile. Older
servers have no file versions, so the lock is a byte *snapshot* of the current
PDF. Once the document changes, a lost snapshot cannot be restored, and
`pdfannex prepare` fails instead of using different content. Keep
`.pdfannex/` for as long as you need offline rebuilds.

## Rebuilding a document later

A Paperless-ngx id says where to fetch a PDF, not what is in it. The document
can get a new version, and it can disappear: "Merge" with the option to delete
the originals creates a new document with a new id and moves the old ones to the
trash, which is emptied after 30 days by default. The annex would then change or
be missing when you build your document again.

**Keep the lock and the PDFs.** `pdfannex.lock` records the SHA-256 checksum of
each PDF, and `.pdfannex/` holds the PDFs. With both, every annex can be rebuilt
from exactly the same file, whatever happens in Paperless-ngx. Commit both, or back
up `.pdfannex/` with the project. The PDFs can be confidential, so commit them
only to a repository whose readers may see them.

**Keeping only the lock** avoids the second copy of each PDF, for example in a
Git repository, but then Paperless-ngx has to deliver the same file again. The
checksum detects a different file; it cannot bring back a deleted one. If you
work this way, combine documents only with "Merge as versions" (Paperless-ngx
3.1 or later). The merged document becomes a version of the surviving one and
keeps its id, so `pdfannex prepare` still finds the exact file and checks it.

This is a convention, not a guarantee:

- Paperless-ngx has no setting that allows only "Merge as versions". It needs
  the same delete permission as a merge that deletes the originals.
- A version or a whole document can still be deleted. Once the trash is emptied,
  the file is gone.
- "Reprocess" replaces the archive PDF, the searchable copy that Paperless-ngx
  creates and `pdfannex` downloads. The id and the version stay the same, but
  the checksum differs, and `prepare` stops with `hash mismatch`. The locked
  file no longer exists in Paperless-ngx; `pdfannex update` accepts the
  new one, together with any other pending updates.
- Two uploads of the same file are not interchangeable. Each gets its
  own archive PDF, and these can differ. Merge duplicates as versions too,
  instead of deleting one.
- Servers before 3.0 have no file versions.

If a PDF is neither stored nor available, the document still builds, with a
placeholder page for that annex (`pdfannex` 0.11.0 or later).
`pdfannex prepare document.tex` prints what Paperless-ngx still knows:

| Message | What you can do |
|---|---|
| `document 3 is now version 3 of document 4` | nothing; the file was found. Use id 4 if you want the surviving document |
| `document 3 is in the trash` | restore it in Paperless-ngx, then run `prepare` again |
| `document 3 is a version of document 4, which is in the trash` | restore document 4 |
| `document 3 was a version of document 4 and has been deleted there` | look for a backup of the PDF |
| `document 3 was not found; the id is wrong or the document has been deleted` | check the id, or look for a backup |

After a merge, the message can add `document 6 may contain its pages`. This is
taken from the file name Paperless-ngx gives a merged file, such as
`3_5_merged.pdf`. It is a hint, so the other document is never used
automatically.

## Configuration, storage and privacy

The server URL and token never appear in documents, locks, resolver messages
or the process list. The resolver reads:

| Variable | Default | Meaning |
|---|---|---|
| `PDFANNEX_PAPERLESS_URL` | none | server address; set together with the token |
| `PDFANNEX_PAPERLESS_TOKEN` | none | API token |
| `PDFANNEX_PAPERLESS_CONFIG` | `pdfannex-paperless/config` in `$XDG_CONFIG_HOME`, `~/.config` or, on Windows, `%APPDATA%` | configuration file, read when URL and token are not set; must have mode 0600 |
| `PDFANNEX_PAPERLESS_TIMEOUT` | `120` | seconds per request |
| `PDFANNEX_PAPERLESS_MAX_BYTES` | `536870912` | largest accepted PDF |
| `PDFANNEX_PAPERLESS_STAGING` | `$TMPDIR/pdfannex-paperless-$USER` | private (0700) download directory, pruned after one hour |

`.pdfannex/objects/` holds copies of your Paperless-ngx PDFs. Protect it like the
documents themselves, and decide deliberately whether to commit it.
Use an `https://` address: with `http://` the token is sent unencrypted, and
the resolver warns about it. For a server with a private certificate authority,
add the authority to the system's trusted certificates or set `CURL_CA_BUNDLE`.
Your `.curlrc` is ignored.

The resolver ignores empty and relative `PATH` entries when locating curl
and POSIX helpers. On Windows, PowerShell uses the operating system's
executable search order.

Only build projects you trust: LaTeX, latexmk configuration and generated
resolution maps can execute code. Core pdfannex 0.9.0 includes the additional
CLI protections described in the core
[security review](https://github.com/nocona71/pdfannex/blob/main/docs/security-review.md);
older core releases may not include them. Check core release notes when
upgrading.

## Troubleshooting

| Error code | Meaning |
|---|---|
| `authentication-required` | URL or token is missing or malformed, or the server rejects the token |
| `permission-denied` | the token's user may not read the document |
| `unsupported-client` | `curl` is not installed |
| `unsupported-server` | `?version=` needs Paperless-ngx 3.0 or later, or the server's API is not supported |
| `resource-not-found` | no such document or file version; the message says what is known, see [Rebuilding a document later](#rebuilding-a-document-later) |
| `temporarily-unavailable` | network, server or timeout problem; retry |
| `invalid-artifact` | not a complete PDF, too large, or checksum mismatch |
| `invalid-response` | unexpected answer, for example a redirect: configure the final address |
| `hash mismatch` (from pdfannex) | the stored PDF is missing and the server's file differs from the locked one: the document was reprocessed, or changed after a snapshot lock |

## Development

| Command | What it does |
|---|---|
| `make test` | shellcheck, module tests (`test_paperless.py`), integration with the pinned core (`test_integration.py`), packaging and installed builds (`test_package.py`) |
| `make test-fast` | core pin and packaging checks |
| `python3 live_paperless.py 3.6.3` | the resolver against a real, disposable Paperless-ngx of that version (needs Docker) |
| `make conformance` | generic Resolver Protocol 1 check |
| `make package` | CTAN and TDS archives; fails if the manual overflows its page area |

The test targets check their prerequisites before running; use the
devcontainer or install the missing tools reported by the check.

CI also runs the tests on Windows and macOS, and the live test with several
Paperless-ngx releases, for each pull request and weekly.

The `make` tests never contact a real Paperless-ngx server. They run curl against a
simulated one (`testsupport/fake_paperless.py`) and always set its URL and
token, so your own configuration is not used. The core dependency is a pinned,
checksummed `pdfannex` release (`core_dependency.py`), not a sibling checkout.

What the resolver requires of Paperless-ngx — requests, versions, checksums and
error mapping — is specified in
[docs/paperless-api-contract.md](docs/paperless-api-contract.md). Design decisions are in
[docs/decisions/](docs/decisions/README.md); status is in
[docs/development-status.md](docs/development-status.md).

This repository started from
[pdfannex-adapter-template](https://github.com/nocona71/pdfannex-adapter-template)
(commit `1937f66`).

## Related projects

| Project | Role |
|---|---|
| [pdfannex](https://github.com/nocona71/pdfannex) | the core package: annexes, list of annexes, references, bookmarks, the CLI and the resolver protocol |
| [Paperless-ngx](https://docs.paperless-ngx.com/) | the document archive itself |
| [pdfannex-adapter-template](https://github.com/nocona71/pdfannex-adapter-template) | starting point for an adapter to another document source |

**Keywords:** LaTeX Paperless-ngx integration, attach PDF annexes from a
document management system, include archived invoices and contracts in LaTeX,
reproducible and offline PDF annexes, locked document sources, list of annexes,
enclosures in KOMA-Script letters (Anlagen, Anlagenverzeichnis), pdfpages
automation, pdfLaTeX, LuaLaTeX, XeLaTeX, `texlua` resolver, CTAN ready.

## Maintainer

pdfannex-paperless is written and maintained by Toni Incog. Questions, bug
reports and patches belong in the
[issue tracker](https://github.com/nocona71/pdfannex-paperless/issues),
where they get a reply within a few days.

## License

LaTeX Project Public License 1.3c or later; see [LICENSE](LICENSE). Code
derived from `pdfannex` and its adapter template keeps that license.
