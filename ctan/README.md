# pdfannex-paperless

Paperless-ngx documents as [`pdfannex`](https://github.com/nocona71/pdfannex)
annexes. The package adds a source command,

```latex
\usepackage{pdfannex-paperless}
\includepaperless[label=invoice,pages=1-2]{1339}{Invoice}
```

which is `\includeannex[...]{pdfannex://paperless/1339}{Invoice}`. The
annexes appear in `\listofannexes` and can be cross-referenced like any
other `pdfannex` annex.

The included `pdfannex-paperless-doc.pdf` documents the LaTeX commands and
options. After installing the TDS archive, open it with
`texdoc pdfannex-paperless`.

TeX never contacts the Paperless-ngx server and needs no shell escape. The `pdfannex` CLI
downloads the PDF through the [pngx](https://github.com/lukasmalkmus/pngx)
client during `pdfannex prepare`, stores it by SHA-256 in `.pdfannex/` and
records it in `pdfannex.lock`. Later builds use the stored copy, even
offline. A newer Paperless-ngx document version enters the document only after
`pdfannex update`.

## Requirements

- `pdfannex` 0.9.0 or later (tested with 0.9.0) and `texlua` from TeX Live.
- `pngx` 0.11.1 or later, configured for your server (`pngx auth login`).
  pngx 0.12.0 or later, with Paperless-ngx 3.0.0 or later, adds exact file
  versions.

## Sources

| Source | Meaning |
|---|---|
| `pdfannex://paperless/1339` | the document's current PDF |
| `pdfannex://paperless/1339?selector=latest` | the same |
| `pdfannex://paperless/1339?version=1654` | exactly file version 1654 (pngx 0.12.0+) |

## Configuration

Server URL and token belong to pngx. The resolver reads only
`PDFANNEX_PAPERLESS_PNGX`, `PDFANNEX_PAPERLESS_MODE`,
`PDFANNEX_PAPERLESS_TIMEOUT`, `PDFANNEX_PAPERLESS_MAX_BYTES` and
`PDFANNEX_PAPERLESS_STAGING`; see the manual.

## License

LaTeX Project Public License 1.3c or later. See `LICENSE`.
