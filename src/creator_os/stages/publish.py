from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from ..adapters.postiz import build_post_payload
from ..context import RunContext, log
from ..config import ConfigError
from ..errors import CreatorError, PublishError
from ..models import PlatformCopy, PublishResult, VideoPlan


def content_hash(platform: str, copy: PlatformCopy) -> str:
    digest = hashlib.sha256(f"{platform}\0{copy.title}\0{copy.content}".encode()).hexdigest()
    return digest[:12]


def next_slot(config, now: datetime | None = None) -> str:
    timezone = ZoneInfo(str(config.get("publishing.timezone", "UTC")))
    slots = config.get("publishing.schedule_slots") or ["09:00"]
    current = (now or datetime.now(timezone)).astimezone(timezone)
    for day_offset in range(0, 8):
        day = current + timedelta(days=day_offset)
        for slot in sorted(slots):
            hour, minute = (int(part) for part in str(slot).split(":", 1))
            candidate = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if candidate > current:
                return candidate.isoformat(timespec="seconds")
    raise ConfigError("could not find a future publishing slot")


def _media(ctx: RunContext, video: VideoPlan | None) -> dict[str, list[dict]]:
    if video is None or video.status != "rendered" or not video.output:
        return {}
    base = str(ctx.config.get("video.media_base_url") or "").rstrip("/")
    if not base:
        ctx.warn("video rendered but video.media_base_url is empty; Postiz needs a public URL, so no media was attached")
        return {}
    path = Path(video.output)
    item = {"id": hashlib.sha256(video.output.encode()).hexdigest()[:10], "path": f"{base}/{path.name}"}
    return {target.platform: [item] for target in ctx.config.platforms if target.media}


def _previous(ctx: RunContext) -> dict[str, dict]:
    payload = ctx.read("schedule") or {}
    return {item["platform"]: item for item in payload.get("results", []) if item.get("platform")}


def _youtube_publish_at(date: str | None) -> str | None:
    if not date:
        return None
    return datetime.fromisoformat(date).astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _publish_youtube(
    ctx: RunContext,
    target,
    copy: PlatformCopy,
    video: VideoPlan | None,
    kind: str,
    digest: str,
    date: str | None = None,
) -> PublishResult:
    """Upload straight to YouTube when the channel is not connected through Postiz."""
    if video is None or video.status != "rendered" or not video.output:
        ctx.warn("youtube: no rendered video, so nothing was uploaded")
        return PublishResult(
            platform="youtube",
            integration_id=target.integration_id,
            status="skipped",
            content_hash=digest,
            error="no rendered video",
        )
    if ctx.dry_run:
        log.info("publish: youtube dry-run")
        return PublishResult(
            platform="youtube",
            integration_id=target.integration_id,
            status="dry-run",
            content_hash=digest,
        )
    privacy = {"now": "public", "schedule": "private", "draft": "private"}.get(kind, "private")
    publish_at = _youtube_publish_at(date) if kind == "schedule" else None
    made_for_kids = str(target.settings.get("selfDeclaredMadeForKids", "no")).lower() in ("yes", "true")
    try:
        uploaded = ctx.adapters.youtube.upload(
            Path(video.output),
            title=copy.title or ctx.topic,
            description=copy.content,
            tags=copy.hashtags,
            privacy=privacy,
            made_for_kids=made_for_kids,
            publish_at=publish_at,
        )
    except PublishError as exc:
        if ctx.strict:
            raise
        ctx.warn(f"publish failed for youtube: {exc}")
        return PublishResult(
            platform="youtube",
            integration_id=target.integration_id,
            status="failed",
            content_hash=digest,
            error=str(exc)[:500],
        )
    log.info("publish: youtube %s (%s)", kind, uploaded.video_id)
    return PublishResult(
        platform="youtube",
        integration_id=target.integration_id,
        status=kind,
        content_hash=digest,
        post_id=uploaded.video_id,
        scheduled_for=date,
    )


def run(ctx: RunContext) -> None:
    payload = ctx.read("humanized")
    if payload is None:
        raise CreatorError("humanized artifact missing; run the humanize stage first")
    copies = {
        platform: PlatformCopy.from_dict({"platform": platform, **item})
        for platform, item in (payload.get("copies") or {}).items()
    }
    video_payload = ctx.read("video")
    video = VideoPlan.from_dict(video_payload) if video_payload else None
    media = _media(ctx, video)
    targets = ctx.config.platforms
    kind = str(ctx.config.get("publishing.type", "draft"))
    date = next_slot(ctx.config) if kind == "schedule" else None
    previous = _previous(ctx)
    results: list[PublishResult] = []

    for target in targets:
        copy = copies.get(target.platform)
        if copy is None:
            raise ConfigError(f"no copy for {target.platform}")
        digest = content_hash(target.platform, copy)
        if target.platform == "youtube" and ctx.adapters.youtube is not None:
            results.append(_publish_youtube(ctx, target, copy, video, kind, digest, date))
            continue
        old = previous.get(target.platform)
        if old and old.get("content_hash") == digest and old.get("post_id") and not ctx.force:
            results.append(PublishResult.from_dict(old))
            log.info("publish: %s unchanged (%s)", target.platform, old.get("post_id"))
            continue
        if target.media and not media.get(target.platform):
            ctx.warn(f"{target.platform} expects media but none is attached")

        try:
            request = build_post_payload(
                kind=kind,
                date=date,
                targets=[target],
                copies={target.platform: copy},
                media=media,
                short_link=bool(ctx.config.get("publishing.short_link", False)),
                tags=[str(tag) for tag in (ctx.config.get("publishing.tags") or [])],
            )
        except ConfigError as exc:
            raise ConfigError(f"{target.platform}: {exc}") from exc

        if ctx.dry_run:
            results.append(PublishResult(
                platform=target.platform,
                integration_id=target.integration_id,
                status="dry-run",
                content_hash=digest,
                scheduled_for=date,
            ))
            log.info("publish: %s dry-run", target.platform)
            continue

        if ctx.adapters.postiz is None:
            raise PublishError("POSTIZ_API_KEY is not set; run `creator-os doctor`")
        try:
            response = ctx.adapters.postiz.create_post(request)
        except PublishError as exc:
            if ctx.strict:
                raise
            results.append(PublishResult(
                platform=target.platform,
                integration_id=target.integration_id,
                status="failed",
                content_hash=digest,
                error=str(exc)[:500],
            ))
            ctx.warn(f"publish failed for {target.platform}: {exc}")
            continue
        post_id = _post_id(response)
        results.append(PublishResult(
            platform=target.platform,
            integration_id=target.integration_id,
            status=kind,
            content_hash=digest,
            post_id=post_id,
            scheduled_for=date,
        ))
        log.info("publish: %s %s (%s)", target.platform, kind, post_id or "no id returned")

    ctx.write("schedule", {"type": kind, "date": date, "results": results})


def _post_id(response) -> str | None:
    if isinstance(response, list) and response:
        response = response[0]
    if not isinstance(response, dict):
        return None
    for key in ("id", "postId", "post_id"):
        if response.get(key):
            return str(response[key])
    posts = response.get("posts") or response.get("data")
    if isinstance(posts, list) and posts and isinstance(posts[0], dict):
        return _post_id(posts[0])
    return None
