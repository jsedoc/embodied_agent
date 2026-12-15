"""Serve the D-ID avatar page on its own port (default 8003).

nginx on the host routes https://avatar-2.chateval.org to this port, so it
runs beside the Nuance site without touching it. Only the standard library is
used. The client key it puts in the page is a D-ID browser key locked to the
allowed domain; the DID_API_KEY is never sent to the browser.

    python server.py            # reads did_based/.env
    PORT=8003 HOST=127.0.0.1 python server.py
"""
import html
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from setup_agent import ENV_FILE, load_env  # noqa: E402

load_env(ENV_FILE)
AGENT_ID = os.getenv("DID_AGENT_ID", "")
CLIENT_KEY = os.getenv("DID_CLIENT_KEY", "")
if not (AGENT_ID and CLIENT_KEY):
    sys.exit("DID_AGENT_ID / DID_CLIENT_KEY missing: run setup_agent.py first.")

PAGE = (HERE / "index.html").read_text(encoding="utf-8") \
    .replace("{{AGENT_ID}}", html.escape(AGENT_ID, quote=True)) \
    .replace("{{CLIENT_KEY}}", html.escape(CLIENT_KEY, quote=True)) \
    .encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/healthz":
            body, ctype = b"ok\n", "text/plain"
        elif path in ("/", "/index.html"):
            body, ctype = PAGE, "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8003"))
    print(f"D-ID avatar page on http://{host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
