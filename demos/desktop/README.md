# Desktop for the recordings

Both demo videos are recorded on the same disposable desktop, a container whose windows have no title bars or menus. Its background is the same as on the title cards.

- `Dockerfile`, `start.sh`, `mousepad.keyfile` and `gtk.css` set up the desktop, the editor, LaTeX and pinned releases of pdfannex and pdfannex-paperless.
- `pdf-viewer.css` shows PDF.js as the window of a PDF reader, with a tab, a toolbar and bookmarks; `serve-pdf.py` serves it to the browser in the container.
- `paperless-relay.py` makes Paperless-ngx available as `localhost:8000` in the container, because the access token is only sent over HTTPS or to the local machine.
- `demo_setup.py` starts the containers, builds the example documents and archives them in Paperless-ngx.
- `stage.mjs` records a scene. It controls the windows, the pointer and the terminal, and knows where a line of the editor or a link in the PDF is on the screen.

A demo's `capture.mjs` contains only its scenes. If you change the editor's font or padding, adjust `LINE`, `COLUMN`, `PADDING` and `TEXT_X` in `stage.mjs`.

Run the tests with `node --test demos/desktop/tests/*.test.mjs`.
