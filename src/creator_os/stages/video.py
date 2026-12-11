from __future__ import annotations

from ..adapters.hyperframes import scaffold_video
from ..context import RunContext, log
from ..errors import CommandError, CreatorError, ToolUnavailable
from ..models import ContentBrief, PlatformCopy, VideoPlan

VIDEO_PLATFORMS = ("youtube", "tiktok", "instagram", "instagram-standalone")


def _pick_platform(ctx: RunContext) -> str | None:
    configured = [target.platform for target in ctx.config.platforms]
    for platform in VIDEO_PLATFORMS:
        if platform in configured:
            return platform
    return configured[0] if configured else None


def build_plan(ctx: RunContext, brief: ContentBrief, copies: dict[str, PlatformCopy], platform: str) -> dict:
    copy = copies.get(platform)
    duration = int(ctx.config.get("video.duration_s", 30))
    return {
        "topic": brief.topic,
        "platform": platform,
        "aspect": ctx.config.get("video.aspect", "9:16"),
        "duration_s": duration,
        "hook": (copy.hook if copy else "") or brief.angle,
        "beats": brief.key_points[:4],
        "caption": (copy.content if copy else brief.promise),
        "voice": ctx.config.brand.get("voice", ""),
        "sample": ctx.config.brand.get("sample", ""),
        "source_urls": brief.proof[:5],
    }


def run(ctx: RunContext) -> None:
    if not ctx.config.get("video.enabled", True):
        ctx.write("video", VideoPlan(status="skipped", project_dir="", prompt="", notes=["video.enabled is false"]))
        return
    brief_payload = ctx.read("brief")
    copy_payload = ctx.read("humanized")
    if brief_payload is None or copy_payload is None:
        raise CreatorError("brief or humanized artifact missing; run earlier stages first")
    brief = ContentBrief.from_dict(brief_payload)
    copies = {
        platform: PlatformCopy.from_dict({"platform": platform, **item})
        for platform, item in (copy_payload.get("copies") or {}).items()
    }
    platform = _pick_platform(ctx)
    if platform is None:
        ctx.write("video", VideoPlan(status="skipped", project_dir="", prompt="", notes=["no platform configured"]))
        return

    project_dir = ctx.config.path_for(str(ctx.config.get("video.project_dir", "video")))
    plan = build_plan(ctx, brief, copies, platform)
    scaffold_video(project_dir, plan)
    video = VideoPlan(
        status="planned",
        project_dir=str(project_dir),
        prompt=str(project_dir / "PROMPT.md"),
        duration_s=float(plan["duration_s"]),
    )

    wants_render = bool(ctx.config.get("video.render", True))
    has_composition = (project_dir / "index.html").exists()
    if wants_render and has_composition and not ctx.dry_run:
        output = project_dir / "renders" / "final.mp4"
        try:
            result = ctx.adapters.hyperframes.render(
                project_dir,
                output,
                quality=str(ctx.config.get("video.quality", "delivery")),
                fmt=str(ctx.config.get("video.format", "mp4")),
            )
            video.status = "rendered"
            video.output = result["output"]
            video.duration_s = result.get("duration_s") or video.duration_s
            log.info("video: rendered %s", video.output)
        except (ToolUnavailable, CommandError) as exc:
            if ctx.strict:
                raise
            video.notes.append(f"render skipped: {exc}")
            ctx.warn(f"video render skipped ({exc}); plan written to {project_dir}")
    elif wants_render and not has_composition:
        video.notes.append("no index.html yet: the agent writes the composition, then reruns `creator-os stage video`")
        log.info("video: plan written to %s", project_dir)

    ctx.write("video", video)
