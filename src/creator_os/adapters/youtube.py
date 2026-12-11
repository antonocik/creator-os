from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ..errors import PublishError

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"


@dataclass(frozen=True)
class YouTubeVideo:
    video_id: str
    url: str


@dataclass
class YouTubeClient:
    """Direct YouTube upload, for channels that are not connected through Postiz.

    Uses the resumable upload endpoint with a single request, which is enough for
    the short vertical videos this pipeline renders.
    """

    client_id: str
    client_secret: str
    refresh_token: str
    timeout: int = 60
    upload_timeout: int = 900
    token_url: str = TOKEN_URL
    upload_url: str = UPLOAD_URL
    open_url: Callable[..., Any] = urllib.request.urlopen

    def __post_init__(self) -> None:
        missing = [
            name
            for name, value in (
                ("client_id", self.client_id),
                ("client_secret", self.client_secret),
                ("refresh_token", self.refresh_token),
            )
            if not value
        ]
        if missing:
            raise PublishError(f"YouTube client is missing: {', '.join(missing)}")

    def access_token(self) -> str:
        body = urllib.parse.urlencode(
            {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            }
        ).encode()
        request = urllib.request.Request(
            self.token_url,
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with self.open_url(request, timeout=self.timeout) as response:
                payload = json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:400]
            raise PublishError(f"YouTube token refresh failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise PublishError(f"YouTube token endpoint unreachable: {exc.reason}") from exc
        token = payload.get("access_token")
        if not token:
            raise PublishError(f"YouTube token refresh returned no access_token: {payload}")
        return str(token)

    def upload(
        self,
        path: str | Path,
        *,
        title: str,
        description: str = "",
        tags: list[str] | None = None,
        privacy: str = "private",
        made_for_kids: bool = False,
        category_id: str = "22",
        publish_at: str | None = None,
    ) -> YouTubeVideo:
        source = Path(path)
        if not source.exists():
            raise PublishError(f"YouTube upload source not found: {source}")
        size = source.stat().st_size
        if size == 0:
            raise PublishError(f"YouTube upload source is empty: {source}")

        metadata = {
            "snippet": {
                "title": title[:100] or source.stem,
                "description": description[:5000],
                "tags": [tag for tag in (tags or [])][:15],
                "categoryId": category_id,
            },
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": made_for_kids},
        }
        if publish_at:
            # YouTube only accepts a scheduled premiere while the video is private.
            metadata["status"]["privacyStatus"] = "private"
            metadata["status"]["publishAt"] = publish_at
        query = urllib.parse.urlencode({"uploadType": "resumable", "part": "snippet,status"})
        init = urllib.request.Request(
            f"{self.upload_url}?{query}",
            data=json.dumps(metadata).encode(),
            headers={
                "Authorization": f"Bearer {self.access_token()}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(size),
                "X-Upload-Content-Type": "video/mp4",
            },
            method="POST",
        )
        try:
            with self.open_url(init, timeout=self.timeout) as response:
                location = response.headers.get("Location")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:600]
            raise PublishError(f"YouTube upload init failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise PublishError(f"YouTube upload endpoint unreachable: {exc.reason}") from exc
        if not location:
            raise PublishError("YouTube upload init returned no Location header")

        body = source.read_bytes()
        send = urllib.request.Request(
            location,
            data=body,
            headers={"Content-Type": "video/mp4", "Content-Length": str(size)},
            method="PUT",
        )
        try:
            with self.open_url(send, timeout=self.upload_timeout) as response:
                result = json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:600]
            raise PublishError(f"YouTube upload failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise PublishError(f"YouTube upload interrupted: {exc.reason}") from exc

        video_id = result.get("id")
        if not video_id:
            raise PublishError(f"YouTube upload returned no video id: {result}")
        return YouTubeVideo(video_id=str(video_id), url=f"https://youtu.be/{video_id}")
