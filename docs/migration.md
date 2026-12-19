# Migrating from paperlessngx to pdfannex-paperless

The standalone [`paperlessngx`](https://github.com/nocona71/paperlessngx-latex)
package keeps working; nothing here changes it. Migrate a document only when
you want the `pdfannex` features (annex list, cross references, bookmarks,
one lock for local and Paperless PDFs).

## Commands are not aliases

`\paperlessattachment[<pdfpages options>]{<id>}{<version>}` takes an
optional *version* as its second group. `\includepaperless` takes a
*title*. Reusing the old name with the new signature would silently turn
version numbers into titles, so there is no compatibility alias. Translate
each call by hand:

| paperlessngx | pdfannex-paperless |
|---|---|
| `\paperlessattachment{1339}` | `\includepaperless{1339}{Invoice}` |
| `\paperlessattachment[pages=1-2]{1339}` | `\includepaperless[pages=1-2]{1339}{Invoice}` |
| `\paperlessattachment[pages=1-2]{1339}{1654}` | `\includeannex[pages=1-2]{pdfannex://paperless/1339?version=1654}{Invoice}` |

Check `pdfpages` options one by one. `pdfannex` passes `pages` through but
controls layout, scaling, page style and the list itself; see the
`pdfannex` manual for its annex options. `addtotoc` is unnecessary, because
annexes go into `\listofannexes` and the PDF bookmarks.

## Keep what pins the old content

Do not delete the old `<document>.paperless.lock`, `build/paperlessngx-map.tex`
or `build/paperlessngx-cache/` until the migrated document is checked.
A fresh lookup only shows what Paperless serves today. It cannot prove that
this equals what the old document used.

1. **Format 2 lock entries** (`version_id`, `checksum`, `archive_checksum`):
   use the explicit form `pdfannex://paperless/<id>?version=<version_id>`
   (pngx 0.12.0 or later). After `pdfannex prepare`, compare the stored
   object with the old cache file:
   `sha256sum .pdfannex/objects/sha256/*/*.pdf build/paperlessngx-cache/<id>/<version>.pdf`.
2. **Format 3 lock entries** (`mode: current-pdf`, `pdf_sha256`): the old
   snapshot is only in `build/paperlessngx-cache/<id>/current.pdf`. Build
   with `\includepaperless{<id>}{…}`, then compare the new object's SHA-256
   with `pdf_sha256`. If they differ, Paperless has changed since. To keep
   the old content, copy the cached PDF into the project and include it as
   a local file (`\includeannex{invoice-2026.pdf}{Invoice}`).
3. Explicit-version calls had no lock entry. Their PDFs are in the old
   cache under the version number; compare them the same way.

Rebuild, check the output, then commit `pdfannex.lock` and decide whether
to keep `.pdfannex/` (it holds the PDFs needed for offline rebuilds).

## Not provided yet

An automatic importer for `*.paperless.lock`, a compatibility shim, and a
deprecation of the standalone package are separate decisions.
