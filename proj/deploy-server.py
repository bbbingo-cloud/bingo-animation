#!/usr/bin/env python3
"""
Deploy server - runs on VM.
Accepts tar.gz uploads and deploys them.
Usage: python3 deploy-server.py [port]
"""
import os, sys, tarfile, subprocess, hashlib, io
from http.server import BaseHTTPRequestHandler, HTTPServer

BASE = "/opt/anime-platform"
SECRET = "kunpeng2026"  # change if needed

ROUTES = {
    "backend": f"{BASE}/backend/app",
    "frontend": f"{BASE}/frontend/dist",
    "all": BASE,
}

def restart_backend():
    subprocess.run(["systemctl", "restart", "anime-backend"], check=False)

class DeployHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[deploy] {self.address_string()} {fmt % args}")

    def do_GET(self):
        if self.path == "/health":
            self._ok("deploy-server alive\n")
        elif self.path == "/status":
            r = subprocess.run(
                ["systemctl", "is-active", "anime-backend"],
                capture_output=True, text=True
            )
            self._ok(r.stdout.strip() + "\n")
        else:
            self._err(404, "not found\n")

    def do_POST(self):
        # path: /deploy/<target>?secret=xxx
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if qs.get("secret", [""])[0] != SECRET:
            self._err(403, "bad secret\n")
            return

        target = parsed.path.lstrip("/deploy/").lstrip("/")
        if target not in ROUTES:
            self._err(400, f"unknown target: {target}, choices: {list(ROUTES)}\n")
            return

        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            self._err(400, "empty body\n")
            return

        data = self.rfile.read(length)
        dest = ROUTES[target]

        try:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
                # Safety: only extract relative paths
                members = []
                for m in tf.getmembers():
                    if m.name.startswith("/") or ".." in m.name:
                        continue
                    members.append(m)
                tf.extractall(path=dest, members=members)
        except Exception as e:
            self._err(500, f"extract failed: {e}\n")
            return

        subprocess.run(["chown", "-R", "bbbingo:bbbingo", BASE], check=False)
        subprocess.run(["chmod", "-R", "755", BASE], check=False)
        if target in {"backend", "all"}:
            restart_backend()
            self._ok(f"deployed {len(data)} bytes to {dest}, permissions fixed, backend restarting\n")
        else:
            self._ok(f"deployed {len(data)} bytes to {dest}, permissions fixed\n")

    def _ok(self, msg):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(msg.encode())

    def _err(self, code, msg):
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(msg.encode())

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9999
    print(f"Deploy server on :{port}  secret={SECRET}")
    print(f"Targets: {list(ROUTES)}")
    HTTPServer(("0.0.0.0", port), DeployHandler).serve_forever()
