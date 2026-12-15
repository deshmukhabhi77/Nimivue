#!/usr/bin/env python3
"""Loopback-only deterministic release fixture for a disposable CI emulator.

Never proxy an external request or accept a credential. Only the three exact
test hosts and fixed release paths are served, with a single known APK.
"""
import argparse
import hashlib
import http.server
import json
import pathlib
import shutil
import ssl
import urllib.parse

parser = argparse.ArgumentParser()
parser.add_argument("--apk", type=pathlib.Path, required=True)
parser.add_argument("--version", type=int, required=True)
parser.add_argument("--mode", type=pathlib.Path, required=True)
parser.add_argument("--cert", required=True)
parser.add_argument("--key", required=True)
args = parser.parse_args()
apk = args.apk
size = apk.stat().st_size
with apk.open("rb") as stream:
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
tag = f"nimivue-beta-{args.version}"
name = "nimivue-x86_64-beta.apk"
repo = "/repos/deshmukhabhi77/Nimivue/releases"
asset = f"/deshmukhabhi77/Nimivue/releases/download/{tag}/{name}"


class Fixture(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *values):
        print(fmt % values, flush=True)

    def send_json(self, value):
        data = json.dumps(value).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        host = self.headers.get("Host", "")
        path = urllib.parse.urlsplit(self.path).path
        mode = args.mode.read_text().strip()
        if self.headers.get("Authorization") or self.headers.get("Cookie"):
            self.send_error(403)
            return
        if mode not in ("bad", "good"):
            self.send_error(503)
            return
        release = {
            "draft": False,
            "prerelease": True,
            "tag_name": tag,
            "assets": [{
                "name": name,
                "state": "uploaded",
                "size": size,
                "digest": "sha256:" + ("0" * 64 if mode == "bad" else digest),
            }],
        }
        if host == "api.github.com" and path == repo:
            self.send_json([release])
        elif host == "api.github.com" and path == f"{repo}/tags/{tag}":
            self.send_json(release)
        elif host == "github.com" and path == asset:
            self.send_response(302)
            self.send_header("Location", "https://release-assets.githubusercontent.com/fixture.apk")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif host == "release-assets.githubusercontent.com" and path == "/fixture.apk":
            print(f"FIXTURE APK {mode} {size} bytes", flush=True)
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.android.package-archive")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            with apk.open("rb") as stream:
                shutil.copyfileobj(stream, self.wfile, length=65536)
            print(f"FIXTURE APK {mode} complete", flush=True)
        else:
            self.send_error(404)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 443), Fixture)
tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
tls.load_cert_chain(args.cert, args.key)
server.socket = tls.wrap_socket(server.socket, server_side=True)
print("Local TLS fixture ready; no public requests forwarded", flush=True)
server.serve_forever()
