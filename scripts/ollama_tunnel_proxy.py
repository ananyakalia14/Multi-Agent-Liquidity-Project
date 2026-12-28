"""Authenticated loopback proxy for a local Ollama server (Python standard library).

Run: python scripts/ollama_tunnel_proxy.py
Then: cloudflared tunnel --url http://127.0.0.1:11435
Paste the printed access token and tunnel HTTPS URL into MoneyFlow Settings.
Never tunnel the raw Ollama port 11434.
"""
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import secrets
from threading import BoundedSemaphore

TOKEN = os.environ.get("OLLAMA_TUNNEL_TOKEN") or secrets.token_urlsafe(32)
LIMIT = 2 * 1024 * 1024
SLOTS = BoundedSemaphore(2)
ROUTES = {"GET": {"/api/tags", "/api/version"}, "POST": {"/api/chat", "/api/show"}}

class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, _fmt, *_args):
        # Never log prompts or credentials.
        pass

    def deny(self, code):
        self.send_response(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

    def do_GET(self):
        self.forward("GET")

    def do_POST(self):
        self.forward("POST")

    def forward(self, method):
        supplied = self.headers.get("Authorization", "")
        if not hmac.compare_digest(supplied.encode(), ("Bearer " + TOKEN).encode()):
            self.deny(401)
            return
        if self.path not in ROUTES[method]:
            self.deny(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.deny(400)
            return
        if size < 0 or size > LIMIT or self.headers.get("Transfer-Encoding"):
            self.deny(413)
            return
        if not SLOTS.acquire(blocking=False):
            self.deny(429)
            return
        upstream = http.client.HTTPConnection("127.0.0.1", 11434, timeout=320)
        sent = False
        try:
            body = self.rfile.read(size) if size else None
            upstream.request(method, self.path, body=body,
                             headers={"Content-Type": "application/json", "Accept": "application/json"})
            response = upstream.getresponse()
            self.send_response(response.status)
            self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            sent = True
            # read1 streams NDJSON from /api/chat without waiting for completion.
            while True:
                chunk = response.read1(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (OSError, http.client.HTTPException):
            if not sent:
                self.deny(502)
        finally:
            upstream.close()
            SLOTS.release()

if __name__ == "__main__":
    if len(TOKEN) < 24:
        raise SystemExit("OLLAMA_TUNNEL_TOKEN must contain at least 24 characters.")
    server = ThreadingHTTPServer(("127.0.0.1", 11435), Proxy)
    print("Protected proxy listening on http://127.0.0.1:11435", flush=True)
    print("MoneyFlow access token (keep private): " + TOKEN, flush=True)
    print("Run cloudflared tunnel --url http://127.0.0.1:11435 in a second terminal.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
