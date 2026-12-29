"""Serve PDF.js and one PDF file on localhost:8001. Usage: serve-pdf.py FILE"""
import functools
import http.server
import sys


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript"}

    def translate_path(self, path):
        return sys.argv[1] if path.split("?")[0] == "/document.pdf" else super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


http.server.ThreadingHTTPServer(
    ("127.0.0.1", 8001), functools.partial(Handler, directory="/usr/local/share/pdfjs")).serve_forever()
