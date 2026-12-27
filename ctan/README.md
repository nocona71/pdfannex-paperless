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
downloads the PDF from the server's REST API with `curl` during
`pdfannex prepare`, checks it against the server's checksum, stores it by SHA-256 in `.pdfannex/` and
records it in `pdfannex.lock`. Later builds use the stored copy, even
offline. A newer Paperless-ngx document version enters the document only after
`pdfannex update`.

## Requirements

- `pdfannex` 0.9.0 or later (tested with 0.9.0) and `texlua` from TeX Live.
- `curl`. macOS and Windows 10 (1803) or later include it.
- Paperless-ngx 3.0 or later for exact file versions; with 2.20, only the
  current PDF is available.

## Sources

| Source | Meaning |
|---|---|
| `pdfannex://paperless/1339` | the document's current PDF |
| `pdfannex://paperless/1339?selector=latest` | the same |
| `pdfannex://paperless/1339?version=1654` | exactly file version 1654 (Paperless-ngx 3.0+) |

## Configuration

Put the server address and API token in `~/.config/pdfannex-paperless/config`
(Windows: `%APPDATA%\pdfannex-paperless\config`), readable only by you:

```text
url = https://paperless.example.org
token = 0123456789abcdef
```

or set `PDFANNEX_PAPERLESS_URL` and `PDFANNEX_PAPERLESS_TOKEN`. The manual
lists the other settings. Versions up to 0.3.0 used the `pngx` client instead;
it is no longer needed.

## License

LaTeX Project Public License 1.3c or later. See `LICENSE`.
