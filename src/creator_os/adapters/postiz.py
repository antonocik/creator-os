from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

from ..config import ConfigError
from ..errors import PublishError


@dataclass(frozen=True)
class PlatformSchema:
    type: str
    required: tuple[str, ...] = ()
    defaults: dict[str, Any] | None = None


PLATFORM_SCHEMAS: dict[str, PlatformSchema] = {
    "x": PlatformSchema("x", defaults={"who_can_reply_post": "everyone"}),
    "linkedin": PlatformSchema("linkedin"),
    "linkedin-page": PlatformSchema("linkedin-page"),
    "facebook": PlatformSchema("facebook"),
    "instagram": PlatformSchema("instagram", required=("post_type",), defaults={"post_type": "post"}),
    "instagram-standalone": PlatformSchema("instagram-standalone", required=("post_type",), defaults={"post_type": "post"}),
    "threads": PlatformSchema("threads"),
    "bluesky": PlatformSchema("bluesky"),
    "mastodon": PlatformSchema("mastodon"),
    "youtube": PlatformSchema("youtube", required=("title", "type"), defaults={"type": "public", "selfDeclaredMadeForKids": "no"}),
    "tiktok": PlatformSchema(
        "tiktok",
        required=(
            "privacy_level",
            "duet",
            "stitch",
            "comment",
            "autoAddMusic",
            "brand_content_toggle",
            "brand_organic_toggle",
            "content_posting_method",
        ),
        defaults={
            "privacy_level": "PUBLIC_TO_EVERYONE",
            "duet": False,
            "stitch": False,
            "comment": True,
            "autoAddMusic": False,
            "brand_content_toggle": False,
            "brand_organic_toggle": False,
            "content_posting_method": "DIRECT_POST",
        },
    ),
    "pinterest": PlatformSchema("pinterest", required=("board",)),
    "reddit": PlatformSchema("reddit", required=("subreddit",)),
    "discord": PlatformSchema("discord", required=("channel",)),
    "slack": PlatformSchema("slack", required=("channel",)),
    "telegram": PlatformSchema("telegram"),
}


def build_settings(platform: str, overrides: dict[str, Any] | None = None, *, title: str = "") -> dict[str, Any]:
    schema = PLATFORM_SCHEMAS.get(platform)
    if schema is None:
        supported = ", ".join(sorted(PLATFORM_SCHEMAS))
        raise ConfigError(f"unsupported platform {platform!r}; supported: {supported}")
    settings: dict[str, Any] = dict(schema.defaults or {})
    settings.update({key: value for key, value in (overrides or {}).items() if value not in (None, "")})
    if schema.type == "youtube" and title:
        settings.setdefault("title", title)
    missing = [key for key in schema.required if settings.get(key) in (None, "", [])]
    if missing:
        raise ConfigError(f"platform {platform!r} is missing required settings: {', '.join(missing)}")
    return {"__type": schema.type, **settings}


@dataclass
class PostizClient:
    base_url: str
    api_key: str
    timeout: int = 30
    retries: int = 3
    backoff: float = 1.0
    sleep: Callable[[float], None] = time.sleep

    def __post_init__(self) -> None:
        self.base_url = self.base_url.rstrip("/")

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Authorization": self.api_key, "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            request = urllib.request.Request(url, data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    raw = response.read().decode() or "{}"
                    return json.loads(raw)
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode(errors="replace")[:1000]
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if exc.code == 429 or 500 <= exc.code < 600:
                    last_error = PublishError(f"Postiz {exc.code}: {detail}")
                    if attempt < self.retries:
                        delay = float(retry_after) if retry_after and retry_after.isdigit() else self.backoff * (2**attempt)
                        self.sleep(delay)
                        continue
                raise PublishError(f"Postiz {exc.code} on {method} {path}: {detail}") from exc
            except urllib.error.URLError as exc:
                last_error = PublishError(f"Postiz unreachable: {exc.reason}")
                if attempt < self.retries:
                    self.sleep(self.backoff * (2**attempt))
                    continue
                raise last_error from exc
        raise last_error or PublishError(f"Postiz request failed: {method} {path}")

    def list_integrations(self, group: str | None = None) -> list[dict[str, Any]]:
        query = f"?group={urllib.parse.quote(group)}" if group else ""
        payload = self._request("GET", f"/integrations{query}")
        if isinstance(payload, list):
            return payload
        return list(payload.get("integrations") or payload.get("data") or [])

    def create_post(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/posts", payload)

    def list_posts(self, start: str, end: str) -> list[dict[str, Any]]:
        query = urllib.parse.urlencode({"startDate": start, "endDate": end})
        payload = self._request("GET", f"/posts?{query}")
        if isinstance(payload, list):
            return payload
        return list(payload.get("posts") or payload.get("data") or [])

    def analytics(self, integration_id: str, date: str | None = None) -> Any:
        query = f"?date={urllib.parse.quote(date)}" if date else ""
        return self._request("GET", f"/analytics/{urllib.parse.quote(integration_id)}{query}")


def build_post_payload(
    *,
    kind: str,
    date: str | None,
    targets: list[Any],
    copies: dict[str, Any],
    media: dict[str, list[dict[str, Any]]] | None = None,
    short_link: bool = False,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    if kind not in {"draft", "schedule", "now"}:
        raise ConfigError(f"publishing.type must be draft, schedule or now (got {kind!r})")
    if kind == "schedule" and not date:
        raise ConfigError("publishing.type=schedule needs a date")
    media = media or {}
    posts = []
    for target in targets:
        copy = copies.get(target.platform)
        if copy is None:
            raise ConfigError(f"no copy for platform {target.platform!r}")
        settings = build_settings(target.platform, target.settings, title=getattr(copy, "title", ""))
        posts.append(
            {
                "integration": {"id": target.integration_id},
                "value": [{"content": copy.content, "image": media.get(target.platform, [])}],
                "settings": settings,
            }
        )
    return {
        "type": kind,
        "date": date,
        "shortLink": short_link,
        "tags": tags or [],
        "posts": posts,
    }
