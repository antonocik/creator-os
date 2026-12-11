#!/usr/bin/env python3
"""Mint a YouTube refresh token for one channel, once.

Create an OAuth client of type "Desktop app" in Google Cloud, enable the
"YouTube Data API v3", then run:

    python3 scripts/youtube_refresh_token.py \
        --client-id "$YOUTUBE_CLIENT_ID" \
        --client-secret "$YOUTUBE_CLIENT_SECRET"

Sign in with the Google account that owns the channel, approve the upload
scope, and copy the printed values into the automation secrets.
"""

from __future__ import annotations

import argparse
import json
import secrets
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def exchange(code: str, *, client_id: str, client_secret: str, redirect_uri: str) -> dict:
    body = urllib.parse.urlencode(
        {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
    ).encode()
    request = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--client-secret", required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    redirect_uri = f"http://127.0.0.1:{args.port}/"
    state = secrets.token_urlsafe(16)
    result: dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *items):  # keep the console readable
            pass

        def do_GET(self):  # noqa: N802 - http.server API
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if query.get("state", [""])[0] != state:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"state mismatch")
                return
            code = query.get("code", [""])[0]
            error = query.get("error", [""])[0]
            if error or not code:
                result["error"] = error or "no code returned"
            else:
                result["code"] = code
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<h2>Selesai. Tutup tab ini dan kembali ke terminal.</h2>")

    server = HTTPServer(("127.0.0.1", args.port), Handler)
    auth_url = f"{AUTH_URL}?" + urllib.parse.urlencode(
        {
            "client_id": args.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
    )
    print("Buka URL ini kalau browser tidak terbuka otomatis:\n")
    print(auth_url + "\n")
    webbrowser.open(auth_url)
    server.handle_request()
    server.server_close()

    if "error" in result:
        print(f"OAuth gagal: {result['error']}")
        return 1
    tokens = exchange(
        result["code"],
        client_id=args.client_id,
        client_secret=args.client_secret,
        redirect_uri=redirect_uri,
    )
    refresh = tokens.get("refresh_token")
    if not refresh:
        print(f"Tidak ada refresh_token di respons: {tokens}")
        print("Hapus akses aplikasi di https://myaccount.google.com/permissions lalu ulangi.")
        return 1
    print("\nSimpan ini sebagai secret automation:\n")
    print(f"YOUTUBE_CLIENT_ID={args.client_id}")
    print(f"YOUTUBE_CLIENT_SECRET={args.client_secret}")
    print(f"YOUTUBE_REFRESH_TOKEN={refresh}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
