# Changelog

## [0.6.0](https://github.com/nocona71/pdfannex-paperless/compare/pdfannex-paperless-v0.5.2...pdfannex-paperless-v0.6.0) (2026-12-28)


### Features

* find documents merged as versions and explain lost ones ([#34](https://github.com/nocona71/pdfannex-paperless/issues/34)) ([0a1472f](https://github.com/nocona71/pdfannex-paperless/commit/0a1472f23478749e2328ff48a17af530b0bc17ea))

## [0.5.2](https://github.com/nocona71/pdfannex-paperless/compare/pdfannex-paperless-v0.5.1...pdfannex-paperless-v0.5.2) (2026-12-28)


### Bug Fixes

* do not store the demo's passwords in a file ([#31](https://github.com/nocona71/pdfannex-paperless/issues/31)) ([af3afda](https://github.com/nocona71/pdfannex-paperless/commit/af3afda6078c3334cca8a5eb8595cad1691f8439))

## [0.5.1](https://github.com/nocona71/pdfannex-paperless/compare/pdfannex-paperless-v0.5.0...pdfannex-paperless-v0.5.1) (2026-12-28)


### Bug Fixes

* write the release date into the package, and publish complete releases ([#29](https://github.com/nocona71/pdfannex-paperless/issues/29)) ([e504cea](https://github.com/nocona71/pdfannex-paperless/commit/e504cea2b17b6bc1f97125c37709143ccd9edfd6))

## [0.5.0](https://github.com/nocona71/pdfannex-paperless/compare/pdfannex-paperless-v0.4.1...pdfannex-paperless-v0.5.0) (2026-12-27)


### Features

* check prerequisites and offer to connect when installing ([#26](https://github.com/nocona71/pdfannex-paperless/issues/26)) ([32475d9](https://github.com/nocona71/pdfannex-paperless/commit/32475d996346e5761e92bc70e811c9af7e1b4735))

## [0.4.1](https://github.com/nocona71/pdfannex-paperless/compare/pdfannex-paperless-v0.4.0...pdfannex-paperless-v0.4.1) (2026-12-27)


### Bug Fixes

* let the install script upgrade an installed version ([#24](https://github.com/nocona71/pdfannex-paperless/issues/24)) ([e9f9c68](https://github.com/nocona71/pdfannex-paperless/commit/e9f9c68c7f99e5f86a4c51c69466c7f8c0c9bedd))

## [0.4.0](https://github.com/nocona71/pdfannex-paperless/compare/pdfannex-paperless-v0.3.0...pdfannex-paperless-v0.4.0) (2026-12-27)


### ⚠ BREAKING CHANGES

* pngx is no longer used. Put the server address and API token in ~/.config/pdfannex-paperless/config, or set PDFANNEX_PAPERLESS_URL and PDFANNEX_PAPERLESS_TOKEN. PDFANNEX_PAPERLESS_PNGX and PDFANNEX_PAPERLESS_MODE have no effect. Existing sources, locks and stored PDFs stay valid.

### Features

* read the Paperless-ngx REST API with curl instead of pngx ([#23](https://github.com/nocona71/pdfannex-paperless/issues/23)) ([23d7720](https://github.com/nocona71/pdfannex-paperless/commit/23d7720ecf2b14636e72ec9efb91257336bd2007))


### Bug Fixes

* say so when auto mode falls back to current-PDF locking ([#21](https://github.com/nocona71/pdfannex-paperless/issues/21)) ([e7980bc](https://github.com/nocona71/pdfannex-paperless/commit/e7980bcf377179d5d0c28872e73efe4bbf61d4ec))

## [0.3.0](https://github.com/nocona71/pdfannex-paperless/compare/pdfannex-paperless-v0.2.0...pdfannex-paperless-v0.3.0) (2026-12-20)


### Features

* make the opening scene real application footage ([87a8677](https://github.com/nocona71/pdfannex-paperless/commit/87a86779cc72ef4a36f757ec0b149213fbc1599b))
* narrate the introduction storyboard ([b0321e2](https://github.com/nocona71/pdfannex-paperless/commit/b0321e2b9b38ad84645b6140ca28406450ecd946))
* push in on the document id in the source scene ([b818438](https://github.com/nocona71/pdfannex-paperless/commit/b81843885fe10ae15be206264ae70a64a5a6c108))
* tell the Paperless story in the annexes scene ([ddaff26](https://github.com/nocona71/pdfannex-paperless/commit/ddaff26dbbcea3b0b43b6cd21b17b5786e156afe))
* the source scene is a capture of the Paperless UI ([abe9947](https://github.com/nocona71/pdfannex-paperless/commit/abe9947ecd5407326bc0b5054faadbb780e8b699))


### Bug Fixes

* retrim the source scene for the re-recorded capture ([3a4a2c7](https://github.com/nocona71/pdfannex-paperless/commit/3a4a2c77429d88837bd39c6890080d8c9faf8746))

## [0.2.0](https://github.com/nocona71/pdfannex-paperless/compare/pdfannex-paperless-v0.1.0...pdfannex-paperless-v0.2.0) (2026-12-19)


### Features

* pin core 0.7.5 and ship a letter example ([1e60113](https://github.com/nocona71/pdfannex-paperless/commit/1e6011312f8eae72ea1462040fcc7680907ff5e7))
* pin core 0.7.5 and ship a letter example ([17d8e91](https://github.com/nocona71/pdfannex-paperless/commit/17d8e912c5aa292b43ddfeaceadf535c18d54f59))

## 0.1.0 (2026-12-19)


### Features

* Paperless-ngx source adapter for pdfannex ([9a6b949](https://github.com/nocona71/pdfannex-paperless/commit/9a6b949c027cd5b3e873651e57e4506d0a34db08))


### Bug Fixes

* release the first version as 0.1.0, not 1.0.0 ([21b4ab7](https://github.com/nocona71/pdfannex-paperless/commit/21b4ab7b11e895473b53e980829903a7644dd65f))
* release the first version as 0.1.0, not 1.0.0 ([4299a24](https://github.com/nocona71/pdfannex-paperless/commit/4299a24fea955f25001e737945c4ebef9ee09df2))
