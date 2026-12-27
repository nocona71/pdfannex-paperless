# 0003 Keep network and process execution outside TeX

Harvested from predecessor `paperlessngx-latex` decision 0003. The decision is
unchanged; the Context now records what was measured rather than the concern that
was assumed.

## Context

TeX can run external commands only under shell-escape policies, and fetching
from TeX or LuaTeX raises portability, security and reproducibility problems.
Measured on LuaTeX 1.22 in December 2026, the two routes fail differently and
neither is usable:

- **From the document.** `require("socket.http")` is blocked in LuaTeX's
  restricted mode and loads only with `--socket` or `--shell-escape`.
- **From a `texlua` resolver,** where shell-escape does not apply and LuaSocket
  loads fine, there is no TLS: TeX Live ships no LuaSec, and an `https://` URL is
  silently fetched in cleartext on port 80 instead of being refused. A
  token-authenticated archive would have its token sent in the clear.

The core repository records this as
[pdfannex decision 0059](https://github.com/nocona71/pdfannex/blob/main/docs/decisions/0059-resolvers-shell-out-for-https.md).

## Decision

TeX must not reach Paperless-ngx and must not start a program that does. A build-layer
integration — the `pdfannex` CLI, this resolver, and optionally `latexmk` —
prepares local files and a generated input file before or between TeX runs.
`--shell-escape` must never be required.

## Consequences

`pdfannex-paperless.sty` stays small and consumes local files only, so a prepared
project compiles anywhere, including where nothing can be installed. Build-tool
integration is a first-class part of the project rather than a convenience, and a
missing external tool has to be reported clearly.
