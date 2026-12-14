"""Serve the production build with compression, the way a real host does.

Vite's preview server sends the built assets uncompressed. A production host
sends them gzipped, so a measurement taken against the preview server is
pessimistic about the network and optimistic about nothing. The budget in this
project is a real user budget, so the probe measures against this server.

Usage:
    python scripts/serve-dist.py [port]

Then run the probe with BEBSHAX_QA_BASE pointing at the printed URL.
"""

import gzip
import mimetypes
import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dist")

# The document that answers each route.
#
# The build writes one document per route, because the set of chunks a route
# needs is not known when the build runs. Each document names the chunks that
# route needs in its head, so the browser's preload scanner asks for them
# while the document is still being parsed. Without that, the route's chunks
# were requested only after the entry chunk had been downloaded and run, and
# that whole sequence was on the critical path.
#
# A host that cannot serve a document per route falls back to the root
# document. The application still works there: the router asks for the chunks
# when it is created, as it always did.
ROUTE_DOCUMENTS = (
    ("/about", "about.html"),
    ("/studies", "studies.html"),
    ("/decisions", "decisions.html"),
)

RUN_DOCUMENTS = (
    ("/brief", "run-brief.html"),
    ("/evidence", "run-evidence.html"),
    ("/personas", "run-persona.html"),
)


def document_for(pathname):
    """Return the document file that answers a path, or the root document."""
    clean = pathname.split("?", 1)[0].split("#", 1)[0].rstrip("/") or "/"
    for prefix, name in ROUTE_DOCUMENTS:
        if clean == prefix or clean.startswith(prefix + "/"):
            return name
    if clean.startswith("/runs/"):
        for suffix, name in RUN_DOCUMENTS:
            if clean.endswith(suffix) or ("/" + suffix + "/") in clean:
                return name
        return "run-overview.html"
    return "index.html"

COMPRESSIBLE = (
    ".js",
    ".css",
    ".html",
    ".json",
    ".svg",
    ".map",
    ".txt",
    ".xml",
    ".woff2",
)


class CompressingHandler(SimpleHTTPRequestHandler):
    """A static handler that gzips text responses and falls back to the SPA."""

    def do_GET(self):
        path = self.translate_path(self.path)
        if not os.path.isdir(path) and not os.path.isfile(path):
            # Single page application: unknown paths are routes. The route
            # decides which document answers it.
            self.path = "/" + document_for(self.path)
        target = self.translate_path(self.path)
        if self.path.endswith(COMPRESSIBLE) and os.path.isfile(target) and self.accepts_gzip():
            raw = open(target, "rb").read()
            packed = gzip.compress(raw, compresslevel=9)
            if len(packed) < len(raw):
                self.send_response(200)
                self.send_header("Content-type", self.guess_type(target))
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
                self.send_header("Content-Length", str(len(packed)))
                self.send_header("Cache-Control", "public, max-age=31536000, immutable")
                self.send_header("Last-Modified", self.date_time_string(os.path.getmtime(target)))
                self.end_headers()
                self.wfile.write(packed)
                return
        super().do_GET()

    def guess_type(self, path):
        if path.endswith(".avif"):
            return "image/avif"
        if path.endswith(".webp"):
            return "image/webp"
        if path.endswith(".woff2"):
            return "font/woff2"
        return mimetypes.guess_type(path)[0] or "application/octet-stream"

    def accepts_gzip(self):
        return "gzip" in (self.headers.get("Accept-Encoding") or "").lower()

    def do_HEAD(self):
        path = self.translate_path(self.path)
        if not self.path.endswith(COMPRESSIBLE) or not os.path.isfile(path) or not self.accepts_gzip():
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
            return super().do_HEAD()
        raw = open(path, "rb").read()
        packed = gzip.compress(raw, compresslevel=9)
        self.send_response(200)
        self.send_header("Content-type", self.guess_type(path))
        if len(packed) < len(raw):
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(packed)))
        else:
            self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        self.end_headers()


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4180
    if not os.path.isdir(ROOT):
        raise SystemExit(f"No build found at {ROOT}. Run the build first.")
    handler = partial(CompressingHandler, directory=os.path.abspath(ROOT))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"Serving {os.path.abspath(ROOT)} with gzip on http://127.0.0.1:{port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
