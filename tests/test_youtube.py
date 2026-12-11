from __future__ import annotations

import json
import textwrap
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

import yaml

from creator_os.adapters.hyperframes import Hyperframes
from creator_os.adapters.last30days import Last30Days
from creator_os.adapters.skills import SkillLibrary
from creator_os.adapters.youtube import YouTubeClient
from creator_os.config import Config
from creator_os.context import Adapters
from creator_os.pipeline import Pipeline
from creator_os.errors import PublishError
from creator_os.models import PlatformCopy
from creator_os.stages.publish import _publish_youtube


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status: int, payload: dict, headers: dict[str, str] | None = None):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self.server.requests.append(
            {"method": "POST", "path": self.path, "body": body, "headers": dict(self.headers)}
        )
        if self.path.startswith("/token"):
            if b"refresh_token=bad" in body:
                self._send(400, {"error": "invalid_grant"})
                return
            self._send(200, {"access_token": "ya29.test", "expires_in": 3599})
            return
        if self.path.startswith("/upload"):
            self._send(200, {}, {"Location": f"{self.server.url}/resume?upload_id=abc"})
            return
        self._send(404, {"error": "not found"})

    def do_PUT(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self.server.requests.append(
            {"method": "PUT", "path": self.path, "body": body, "headers": dict(self.headers)}
        )
        self._send(200, {"id": "vid-123"})

    do_GET = do_POST


@pytest.fixture
def fake_google(tmp_path: Path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.requests = []
    server.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake-mp4-bytes")
    yield SimpleNamespace(server=server, url=server.url, video=video)
    server.shutdown()
    server.server_close()


def client(url: str, refresh_token: str = "refresh") -> YouTubeClient:
    return YouTubeClient(
        client_id="cid",
        client_secret="secret",
        refresh_token=refresh_token,
        token_url=f"{url}/token",
        upload_url=f"{url}/upload",
    )


def test_upload_refreshes_token_and_sends_metadata(fake_google):
    video = client(fake_google.url).upload(
        fake_google.video,
        title="Solo founders measure agents in merged PRs, not tokens",
        description="A thread with 1.4k upvotes.",
        tags=["ai", "agents"],
        privacy="private",
    )
    assert video.video_id == "vid-123"
    assert video.url == "https://youtu.be/vid-123"

    token_request, init_request, put_request = fake_google.server.requests
    assert token_request["path"] == "/token"
    assert b"grant_type=refresh_token" in token_request["body"]
    assert init_request["headers"]["Authorization"] == "Bearer ya29.test"
    assert init_request["headers"]["X-Upload-Content-Length"] == str(fake_google.video.stat().st_size)
    metadata = json.loads(init_request["body"])
    assert metadata["snippet"]["title"].startswith("Solo founders")
    assert metadata["snippet"]["tags"] == ["ai", "agents"]
    assert metadata["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    assert put_request["body"] == b"fake-mp4-bytes"
    assert put_request["headers"]["Content-Type"] == "video/mp4"


def test_upload_rejects_missing_file(tmp_path):
    with pytest.raises(PublishError) as exc:
        client("http://127.0.0.1:1").upload(tmp_path / "nope.mp4", title="x")
    assert "not found" in str(exc.value)


def test_token_error_surfaces_as_publish_error(fake_google):
    with pytest.raises(PublishError) as exc:
        client(fake_google.url, refresh_token="bad").upload(fake_google.video, title="x")
    assert "token refresh failed" in str(exc.value)


def test_client_requires_credentials():
    with pytest.raises(PublishError):
        YouTubeClient(client_id="", client_secret="s", refresh_token="r")


def context(fake_google, *, dry_run: bool = False):
    warnings: list[str] = []
    return SimpleNamespace(
        adapters=SimpleNamespace(youtube=client(fake_google.url)),
        dry_run=dry_run,
        strict=False,
        topic="AI agents",
        warn=warnings.append,
        warnings=warnings,
    )


def test_publish_youtube_skips_without_rendered_video(fake_google):
    ctx = context(fake_google)
    result = _publish_youtube(
        ctx,
        SimpleNamespace(integration_id="i-yt", settings={}),
        PlatformCopy(platform="youtube", content="body", title="Title"),
        None,
        "draft",
        "abc123",
    )
    assert result.status == "skipped"
    assert ctx.warnings and "no rendered video" in ctx.warnings[0]
    assert fake_google.server.requests == []


def test_publish_youtube_dry_run_sends_nothing(fake_google):
    ctx = context(fake_google, dry_run=True)
    result = _publish_youtube(
        ctx,
        SimpleNamespace(integration_id="i-yt", settings={}),
        PlatformCopy(platform="youtube", content="body", title="Title"),
        SimpleNamespace(status="rendered", output=str(fake_google.video)),
        "draft",
        "abc123",
    )
    assert result.status == "dry-run"
    assert fake_google.server.requests == []


def test_publish_youtube_uploads_and_returns_video_id(fake_google):
    ctx = context(fake_google)
    result = _publish_youtube(
        ctx,
        SimpleNamespace(integration_id="i-yt", settings={"selfDeclaredMadeForKids": "no"}),
        PlatformCopy(platform="youtube", content="body", title="Title"),
        SimpleNamespace(status="rendered", output=str(fake_google.video)),
        "draft",
        "abc123",
    )
    assert result.status == "draft"
    assert result.post_id == "vid-123"
    assert result.error is None


REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "examples" / "fixtures" / "research.json"


def fake_hyperframes(tmp_path: Path) -> Path:
    path = tmp_path / "bin" / "hyperframes"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "#!/usr/bin/env python3\n"
        + textwrap.dedent(
            """
            import pathlib, sys
            args = sys.argv[1:]
            out = pathlib.Path(args[args.index("--output") + 1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"rendered-mp4")
            print("rendering")
            """
        )
    )
    path.chmod(0o755)
    return path


def youtube_only_config(tmp_path: Path) -> Config:
    data = {
        "brand": {"name": "Test", "audience": "solo founders", "voice": "direct"},
        "platforms": [
            {
                "platform": "youtube",
                "integration_id": "direct-youtube",
                "media": True,
                "settings": {"type": "public", "selfDeclaredMadeForKids": "no"},
            }
        ],
        "research": {"fixture": str(FIXTURE)},
        "video": {"enabled": True, "project_dir": "video", "render": True, "duration_s": 15, "aspect": "9:16"},
        "publishing": {"type": "draft", "timezone": "UTC", "schedule_slots": ["09:00"], "tags": ["test"]},
        "limits": {"youtube": 5000},
    }
    path = tmp_path / "config" / "creator.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return Config.load(path, env={})


def test_pipeline_uploads_the_rendered_video_to_youtube(tmp_path, fake_google):
    (tmp_path / "video").mkdir()
    (tmp_path / "video" / "index.html").write_text("<html></html>")
    adapters = Adapters(
        last30days=Last30Days(tmp_path / "missing-engine"),
        hyperframes=Hyperframes([str(fake_hyperframes(tmp_path))]),
        postiz=None,
        skills=SkillLibrary([tmp_path]),
        youtube=client(fake_google.url),
    )
    pipeline = Pipeline(
        config=youtube_only_config(tmp_path),
        adapters=adapters,
        llm=None,
        runs_dir=tmp_path / "runs",
        offline=True,
    )
    ctx = pipeline.run("AI agents for solo founders", run_id="run-yt")

    schedule = ctx.run.read("schedule")
    assert [item["platform"] for item in schedule["results"]] == ["youtube"]
    assert schedule["results"][0]["status"] == "draft"
    assert schedule["results"][0]["post_id"] == "vid-123"

    uploads = [item for item in fake_google.server.requests if item["method"] == "PUT"]
    assert uploads and uploads[0]["body"] == b"rendered-mp4"
    metadata = json.loads(fake_google.server.requests[1]["body"])
    assert metadata["status"]["privacyStatus"] == "private"


def test_upload_schedules_with_publish_at(fake_google):
    client(fake_google.url).upload(
        fake_google.video,
        title="Scheduled",
        publish_at="2026-12-12T11:00:00Z",
        privacy="public",
    )
    metadata = json.loads(fake_google.server.requests[1]["body"])
    assert metadata["status"]["privacyStatus"] == "private"
    assert metadata["status"]["publishAt"] == "2026-12-12T11:00:00Z"


def test_publish_youtube_schedule_converts_local_slot_to_utc(fake_google):
    ctx = context(fake_google)
    result = _publish_youtube(
        ctx,
        SimpleNamespace(integration_id="i-yt", settings={}),
        PlatformCopy(platform="youtube", content="body", title="Title"),
        SimpleNamespace(status="rendered", output=str(fake_google.video)),
        "schedule",
        "abc123",
        "2026-12-12T18:00:00+07:00",
    )
    assert result.status == "schedule"
    assert result.scheduled_for == "2026-12-12T18:00:00+07:00"
    metadata = json.loads(fake_google.server.requests[1]["body"])
    assert metadata["status"]["publishAt"] == "2026-12-12T11:00:00Z"
