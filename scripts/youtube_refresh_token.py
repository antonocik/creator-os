#!/usr/bin/env python3
"""Mint a YouTube refresh token for one channel, once.

Create an OAuth client of type "Desktop app" in Google Cloud, enable the
"YouTube Data API v3", then run:

    python3 scripts/youtube_refresh_token.py \
        --client-id "$YOUTUBE_CLIENT_ID" \
        --client-secret "$YOUTUBE_CLIENT_SECRET"

Sign in with the Google account that owns the channel, approve the upload
scope, and copy the printed values into the automation secrets.

If you already have an authorization code from another flow (for example the
OAuth Playground), skip the browser step:

    python3 scripts/youtube_refresh_token.py \
        --client-id ... --client-secret ... \
        --code "4/0..." --redirect-uri https://developers.google.com/oauthplayground
"""

from __future__ import annotations

import argparse
import json
import secrets
import urllib.error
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


def finish(client_id: str, client_secret: str, code: str, redirect_uri: str) -> int:
    try:
        tokens = exchange(
            code,
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
        )
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:400]
        print(f"Penukaran kode gagal ({exc.code}): {detail}")
        print("Kode authorization hanya berlaku sekitar 10 menit dan sekali pakai.")
        return 1

    scope = str(tokens.get("scope") or "")
    if SCOPE not in scope:
        print(f"Scope salah: {scope or '(kosong)'}")
        print(f"Authorize ulang dengan scope {SCOPE}")
        return 1

    refresh = tokens.get("refresh_token")
    if not refresh:
        print("Tidak ada refresh_token di respons.")
        print("Cabut akses aplikasi di https://myaccount.google.com/permissions lalu ulangi.")
        return 1
    print("\nSimpan ini sebagai secret automation:\n")
    print(f"YOUTUBE_CLIENT_ID={client_id}")
    print(f"YOUTUBE_CLIENT_SECRET={client_secret}")
    print(f"YOUTUBE_REFRESH_TOKEN={refresh}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--client-secret", required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--code", default="", help="authorization code from an existing flow; skips the browser")
    parser.add_argument("--redirect-uri", default="", help="redirect URI that produced --code")
    args = parser.parse_args()

    if args.code:
        redirect_uri = args.redirect_uri or f"http://127.0.0.1:{args.port}/"
        return finish(args.client_id, args.client_secret, args.code, redirect_uri)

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
    return finish(args.client_id, args.client_secret, result["code"], redirect_uri)


if __name__ == "__main__":
    raise SystemExit(main())
