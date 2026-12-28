# Install into your TeX Live user tree

This installs the `pdfannex` core and this adapter into your personal
TeX tree (`TEXMFHOME`) without `sudo`, then builds a real document against
your own Paperless-ngx server. Unlike `texlive_e2e.py`, which uses a
throwaway tree and `tlmgr`, this install persists.

The installer beside each TDS ZIP records what it installs, runs `mktexlsr`,
and refuses to overwrite files it did not install. If you extracted a
`pdfannex` TDS ZIP by hand before, remove those files first, or use a
separate user tree (third argument of `install`).

## Download the archives from the releases

Each package's GitHub release carries its TDS archive and the
`install-texmfhome-tds.sh` installer. Download the latest ones (or add a tag
to choose a release):

```bash
CORE=/tmp/pdfannex-artifacts/core
ADAPTER=/tmp/pdfannex-artifacts/adapter
gh release download --repo nocona71/pdfannex --dir "$CORE" \
  --pattern pdfannex.tds.zip --pattern install-texmfhome-tds.sh
gh release download --repo nocona71/pdfannex-paperless --dir "$ADAPTER" \
  --pattern pdfannex-paperless.tds.zip --pattern install-texmfhome-tds.sh
```

Without `gh`, download the same files from the release pages in a browser.

### Fallback: build the archives from a checkout

Use this to test unreleased changes, or with a `pdfannex` release older
than v0.7.4, which carries only the CTAN zip. Build the archives from a
checkout of this repository instead:

```bash
make core-dependency   # downloads and verifies the pinned pdfannex CTAN zip
make package           # builds pdfannex-paperless's CTAN and TDS archives
CORE=/tmp/pdfannex-artifacts/core
ADAPTER=build/distrib/tds
mkdir -p "$CORE"
python3 - <<'PY'
import shutil
from core_dependency import TDS_ARCHIVE
shutil.copy2(TDS_ARCHIVE, "/tmp/pdfannex-artifacts/core/pdfannex.tds.zip")
shutil.copy2("scripts/install-texmfhome-tds.sh", "/tmp/pdfannex-artifacts/core/")
PY
```

## Install, upgrade and uninstall

```bash
bash "$CORE/install-texmfhome-tds.sh" install "$CORE/pdfannex.tds.zip"
bash "$ADAPTER/install-texmfhome-tds.sh" install "$ADAPTER/pdfannex-paperless.tds.zip"
kpsewhich pdfannex.sty pdfannex-paperless.sty
kpsewhich -format=texmfscripts pdfannex pdfannex-resolver-paperless
```

If `pdfannex` is not on `PATH` afterwards, run it as
`texlua "$(kpsewhich -format=texmfscripts pdfannex)"`. The CLI finds
`pdfannex-resolver-paperless` on `PATH` or in the TeX scripts tree.

`install` refuses to replace an installed version. To upgrade, download the new
archives, uninstall as shown below, then install again. The `install-latest.sh`
script of each package does all of this in one command; see the
[README](../README.md#install-with-curl).

To remove both, uninstall the adapter first:

```bash
bash "$ADAPTER/install-texmfhome-tds.sh" uninstall "$ADAPTER/pdfannex-paperless.tds.zip"
bash "$CORE/install-texmfhome-tds.sh" uninstall "$CORE/pdfannex.tds.zip"
```

## Build a document

Create the configuration file described under
[Connect to your server](../README.md#connect-to-your-server). Then, in a project directory, run:

```bash
pdfannex init
latexmk -pdf project.tex
```

With `pdfannex` 0.10.0 or later, `init` creates `pdfannex.lock` and a
`.latexmkrc` for the project; for older versions and existing `latexmk`
configurations, see
[pdfannex's latexmk integration guide](https://github.com/nocona71/pdfannex/blob/main/docs/latexmk-integration.md).
The first build downloads the Paperless-ngx PDFs after the
discovery pass and reruns LaTeX until references converge. Later builds use
`.pdfannex/` without contacting Paperless-ngx; `pdfannex status project.tex`
reports newer versions and `pdfannex update project.tex` accepts them.
`test_package.py` automates the same check against a simulated server.
