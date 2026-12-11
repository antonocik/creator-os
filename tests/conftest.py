from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

from creator_os.config import Config


def write_config(tmp_path: Path, data: dict, env: dict[str, str] | None = None) -> Config:
    path = tmp_path / "config" / "creator.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return Config.load(path, env=env or {}, validate=False)


@pytest.fixture
def base_config_data() -> dict:
    return {
        "brand": {"name": "Test Studio", "audience": "solo founders", "voice": "direct"},
        "platforms": [{"platform": "x", "integration_id": "i-x"}],
        "publishing": {"type": "draft"},
        "video": {"enabled": False},
    }


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence test output
        pass

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        return json.loads(raw) if raw else None

    def _send(self, status: int, payload, headers: dict[str, str] | None = None):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.server.requests.append({"method": "GET", "path": self.path, "auth": self.headers.get("Authorization")})
        if self.path == "/analytics/missing":
            self._send(404, {"error": "not found"})
            return
        if self.path.startswith("/analytics/"):
            count = self.server.counts.get(self.path, 0)
            self.server.counts[self.path] = count + 1
            if count == 0 and self.server.fail_first_analytics:
                self._send(429, {"error": "rate limited"}, {"Retry-After": "0"})
                return
            self._send(200, {"followers": 1200, "impressions": 8000, "likes": 240, "comments": 30})
            return
        if self.path.startswith("/integrations"):
            self._send(200, [{"id": "i-x", "platform": "x", "name": "Test X"}])
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        body = self._read_body()
        self.server.requests.append(
            {"method": "POST", "path": self.path, "auth": self.headers.get("Authorization"), "body": body}
        )
        if self.path == "/posts":
            self._send(200, {"id": f"post-{len(self.server.requests)}"})
            return
        self._send(404, {"error": "not found"})


class FakePostiz:
    def __init__(self, fail_first_analytics: bool = False):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.server.requests = []
        self.server.counts = {}
        self.server.fail_first_analytics = fail_first_analytics
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self.server.server_address
        return f"http://{host}:{port}"

    @property
    def requests(self) -> list[dict]:
        return self.server.requests

    def __enter__(self) -> "FakePostiz":
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def fake_postiz():
    with FakePostiz() as server:
        yield server


@pytest.fixture
def fake_postiz_retry():
    with FakePostiz(fail_first_analytics=True) as server:
        yield server
