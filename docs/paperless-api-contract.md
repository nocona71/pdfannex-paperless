# Paperless-ngx REST API contract

What `pdfannex-resolver-paperless` asks of a Paperless-ngx server, and what it
does with the answers. The simulated server in `testsupport/fake_paperless.py`
implements this document; change both together.

**Evidence.** Read from the Paperless-ngx source at 2.20.0, 3.0.0, 3.5.1 and
3.6.3 on 2026-12-27. The answers for lost documents were checked on 2026-12-28
against 3.0.0 and 3.6.3 with `live_paperless.py`. The same three requests, without the `fields` parameter,
were also run against one live 3.5.1 server. Servers before 2.20 were not checked.

## Requests

All are `GET` requests with these headers:

```text
Authorization: Token <token>
Accept: application/json; version=10
```

| request | used for |
|---|---|
| `/api/documents/<id>/?fields=id,versions` | the document's file versions |
| `/api/documents/<id>/metadata/?version=<vid>` | the checksum |
| `/api/documents/<id>/download/?version=<vid>` | the PDF |
| `/api/documents/<id>/root/` | only after a 404: what became of the document |
| `/api/documents/?original_filename__icontains=<id>&original_filename__iendswith=_merged.pdf&fields=id,original_file_name&page_size=100` | only when the PDF is lost: a possible successor |

`?version=` is omitted for a server without file versions. `fields` keeps the
document's text and title out of the response.

A run requests each document's versions once, and each version's checksum and
file once, however many annexes use them.

## API version

The resolver asks for version 10. On HTTP 406 it retries with 9 and keeps that
for the run. If both are refused, the error is `unsupported-server`.

| server | accepts |
|---|---|
| 2.20 | 1 to 9 |
| 3.0 to 3.6 | 9 and 10 |

Paperless-ngx supports an old API version for at least one year after a newer
one is released. When a server drops version 10, add its successor to
`API_VERSIONS` after checking the three requests above.

## File versions

Paperless-ngx 3.0 and later return a `versions` array:

```json
{"id": 1339, "versions": [{"id": 1654, "is_root": false}, {"id": 1339, "is_root": true}]}
```

- The list is newest first, and **the first entry is what the server serves by
  default**. The resolver takes that entry as current. It does not compare ids:
  since version 3.5.1 at the latest, an existing document with a lower id can
  become the newest version.
- An explicit version must be in the list, otherwise `resource-not-found`.
- A missing `versions` key means a server before 3.0. An empty list, an id that
  is not a positive integer, or a different document id is `invalid-response`.
- The id of a version that is not the document itself is not a document id: the
  server answers 404 to the first request above.

## Lost documents

"Merge as versions" (3.1 and later) makes a document a version of another one
without changing its id. After a 404 the resolver asks for `root/`:

| answer | meaning | result |
|---|---|---|
| another id, whose `versions` contain the old id | merged as a version | that version of the surviving document, with a note |
| another id, whose `versions` do not contain it | the version was deleted | `resource-not-found` |
| another id, itself 404 | the surviving document is in the trash | `resource-not-found` |
| the same id | in the trash | `resource-not-found` |
| 403 | the token's user may not read it | `permission-denied` |
| 404 | deleted, never existed, or a server before 3.0 | `resource-not-found` |

The message gives the meaning. The old id stands for its own file only and never
for the newest version of the surviving document, so the resolved locator stays
`<id>?version=<id>` and the lock does not change.

"Merge" names the new file after the source ids, such as `3_5_merged.pdf`, cut
to 100 characters. The resolver mentions such a document but never uses it.

## Checksums

The download endpoint serves the archived PDF when there is one, otherwise the
original file. The checksum has to match that choice, per version:

| `has_archive_version` | checksum |
|---|---|
| `true` | `archive_checksum` |
| `false` | `original_checksum` |

2.20 reports MD5 and 3.0 and later SHA-256. The resolver accepts 32 or 64
hexadecimal digits and picks the algorithm by length. Anything else is
`invalid-response`; a download is never accepted unverified.

Reprocessing a document replaces the archived PDF and its checksum, while the
document id, the version id and `original_checksum` stay the same (checked with
3.6.3 on 2026-12-28). A version id therefore does not identify the bytes; only
the locked SHA-256 does.

## Download checks

A failed check removes the file and gives `invalid-artifact`:

1. at most `PDFANNEX_PAPERLESS_MAX_BYTES` bytes;
2. `%PDF-` in the first 1024 bytes and `%%EOF` in the last 1024;
3. the bytes match the reported checksum.

## Calling curl

- `-q` is the first argument, so a personal `.curlrc` has no effect.
- URL and token go through `--config` with a file in the private (0700)
  staging directory. They are not in the process list, and the file is removed
  after the request.
- Only `http` and `https` are allowed. Redirects are not followed, so the token
  goes to no other address.
- curl's own messages are not passed on, because they name the server.
- Proxy variables and `CURL_CA_BUNDLE` work as usual.

## Error codes

| code | when |
|---|---|
| `authentication-required` | no usable configuration, or HTTP 401 |
| `permission-denied` | HTTP 403 |
| `resource-not-found` | HTTP 404, or a version that is not in the list |
| `unsupported-client` | curl is not on `PATH` |
| `unsupported-server` | HTTP 406 for every known API version, or `?version=` on a server before 3.0 |
| `temporarily-unavailable` | no connection, timeout, TLS failure, or any other HTTP status |
| `invalid-response` | unexpected JSON, no usable checksum, or a redirect |
| `invalid-artifact` | a failed download check |

## Status

`status` compares the locked SHA-256 with the checksum the server reports. It
downloads the file only when the server reports MD5.
