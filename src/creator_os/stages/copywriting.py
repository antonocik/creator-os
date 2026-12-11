from __future__ import annotations

import json

from ..context import RunContext, log
from ..errors import CreatorError, LLMError
from ..models import ContentBrief, PlatformCopy, utcnow

PLATFORM_GUIDE = {
    "x": "One idea, 1-2 short sentences, no hashtags. Under 280 characters.",
    "linkedin": "Short paragraphs, one line of white space between them. No hashtags. Specific numbers.",
    "instagram": "Hook on line one, then 3-5 short lines, one CTA, 3-5 niche hashtags.",
    "threads": "Conversational, one idea, no marketing voice.",
    "bluesky": "Under 300 characters, plain text, no hashtags.",
    "youtube": "A title under 90 characters plus a description that repeats the hook and the key points.",
    "tiktok": "Spoken-style caption, one hook, 3-5 hashtags.",
    "facebook": "Two short paragraphs, no hashtags, one question at the end.",
    "mastodon": "Plain text, under 500 characters, hashtags only if they are topical.",
}

HASHTAG_PLATFORMS = {"instagram", "tiktok"}


def fit(text: str, limit: int) -> str:
    text = text.strip()
    if limit <= 0 or len(text) <= limit:
        return text
    cut = text[: limit - 1]
    for separator in ("\n\n", ". ", "\n", " "):
        index = cut.rfind(separator)
        if index > limit * 0.5:
            return cut[:index].rstrip() + "…"
    return cut.rstrip() + "…"


def _hashtags(brief: ContentBrief, platform: str) -> list[str]:
    words = [word.strip("#,.").replace(" ", "") for word in brief.topic.split()]
    tags = [word for word in words if len(word) > 3][:3]
    return [f"#{tag.lower()}" for tag in tags]


def fallback_copy(brief: ContentBrief, platform: str) -> PlatformCopy:
    angle = brief.angle.strip().lower()
    points = [point for point in (brief.key_points or [brief.promise]) if point.strip().lower() != angle]
    points = points or [brief.promise]
    cta = brief.cta or "Save this for later."
    hashtags = _hashtags(brief, platform) if platform in HASHTAG_PLATFORMS else []
    if platform == "x":
        content = f"{brief.promise}\n\n{cta}"
    elif platform == "linkedin":
        body = "\n\n".join(points[:3])
        content = f"{brief.angle}\n\n{brief.promise}\n\n{body}\n\n{cta}"
    elif platform in {"youtube"}:
        content = f"{brief.promise}\n\n" + "\n".join(f"- {point}" for point in points) + f"\n\n{cta}"
    else:
        body = "\n".join(points[:3])
        content = f"{brief.angle}\n\n{body}\n\n{cta}"
        if hashtags:
            content += "\n\n" + " ".join(hashtags)
    return PlatformCopy(
        platform=platform,
        content=content.strip(),
        hook=brief.angle,
        title=fit(brief.topic, 90) if platform == "youtube" else "",
        hashtags=hashtags,
    )


def _prompt(ctx: RunContext, brief: ContentBrief, platforms: list[str]) -> str:
    brand = ctx.config.brand
    guide = {platform: PLATFORM_GUIDE.get(platform, "Match the platform's native format.") for platform in platforms}
    task = f"""Write the copy for every platform, from this brief.

Brand voice: {brand.get('voice', '')}
Writing sample (match its rhythm, not its topic):
{brand.get('sample', '')}
Banned words: {json.dumps(brand.get('banned_words') or [], ensure_ascii=False)}

Brief:
{json.dumps(brief.__dict__, ensure_ascii=False)}

Platform rules:
{json.dumps(guide, ensure_ascii=False)}

Rules:
- Every claim must come from the brief. Do not invent numbers or quotes.
- Do not use "not just X, but Y", one-line closers, or bold labels.
- Return JSON only: {{"copies": {{"<platform>": {{"hook": "", "content": "", "hashtags": [], "title": ""}}}}}}"""
    names = [str(item) for item in (ctx.config.get("strategy.copy_skills") or [])]
    return ctx.adapters.skills.prompt(names, task)


def run(ctx: RunContext) -> None:
    payload = ctx.read("brief")
    if payload is None:
        raise CreatorError("brief artifact missing; run the strategy stage first")
    brief = ContentBrief.from_dict(payload)
    platforms = [target.platform for target in ctx.config.platforms]
    copies: dict[str, PlatformCopy] = {}

    if ctx.llm is not None:
        try:
            response = ctx.llm.complete_json(
                "You are a direct-response copywriter. You write for one reader and one platform at a time.",
                _prompt(ctx, brief, platforms),
            )
            for platform in platforms:
                item = (response.get("copies") or {}).get(platform)
                if not item:
                    continue
                copy = PlatformCopy.from_dict({"platform": platform, **item})
                if copy.content:
                    copies[platform] = copy
        except LLMError as exc:
            if ctx.strict:
                raise
            ctx.warn(f"copy LLM failed ({exc}); used deterministic copy")

    for platform in platforms:
        copies.setdefault(platform, fallback_copy(brief, platform))

    limits = ctx.config.limits
    for platform, copy in copies.items():
        limit = limits.get(platform)
        if limit and len(copy.content) > limit:
            ctx.warn(f"{platform} copy was {len(copy.content)} chars, trimmed to {limit}")
            copy.content = fit(copy.content, limit)

    log.info("copy: %d platforms", len(copies))
    ctx.write("copy", {"generated_at": utcnow(), "copies": {name: copy for name, copy in copies.items()}})
