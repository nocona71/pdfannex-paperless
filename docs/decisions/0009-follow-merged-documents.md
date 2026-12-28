# 0009 Follow documents merged as versions, explain lost ones

## Context

A Paperless-ngx document id is not permanent. "Merge as versions" turns a document
into a version of another one, and "Merge" can delete the originals. In both
cases `/api/documents/<id>/` answers 404, and the resolver reported only
`resource-not-found`. A project that keeps the lock but not `.pdfannex/` could
not be rebuilt, although the server still had the exact file after "Merge as
versions".

## Decision

After a 404, ask `/api/documents/<id>/root/`. If the document is now a version of
another one, take exactly that version, checked as usual, and print a note. The
old id never advances to the newest version of the surviving document: that is
a different document, and choosing it is up to the author.

Otherwise the error message says whether the document is in the trash, was
deleted as a version, or was not found. A document whose original file name
shows that it was merged from the lost id is mentioned as a possible successor.

## Rejected

- Using the possible successor: a file name proves nothing, and a merged PDF has
  other pages.
- Downloading from the trash: the server delivers the file but not its checksum,
  and a download is never accepted unverified. Restoring the document is one
  click.
- Storing a former id in a custom field: this changes the user's archive, and the
  resolver only reads.

## Consequences

Existing locks work unchanged. An id that is found needs no extra request; a lost
one needs up to three. Reprocessing a document replaces its archived PDF, so a
locked file can be lost although its id and version still exist.
`.pdfannex/` remains the only complete protection
([0005](0005-object-store-is-not-a-cache.md)).
