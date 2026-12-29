"""Serve PDF.js, one PDF file and the background picture on localhost:8001. Usage: serve-pdf.py FILE"""
import functools
import http.server
import sys


FILES = {"/document.pdf": sys.argv[1], "/background.png": "/tmp/background.png"}


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript"}

    def translate_path(self, path):
        return FILES.get(path.split("?")[0]) or super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


http.server.ThreadingHTTPServer(
    ("127.0.0.1", 8001), functools.partial(Handler, directory="/usr/local/share/pdfjs")).serve_forever()
