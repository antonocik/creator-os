from __future__ import annotations

import json

from ..context import RunContext, log
from ..errors import CreatorError, LLMError
from ..models import ContentBrief, ResearchReport, jsonable

BRIEF_SCHEMA = {
    "topic": "string",
    "angle": "one sentence: the specific take, not the topic restated",
    "audience": "string, from the brand doc",
    "promise": "what the reader gets in one sentence",
    "key_points": ["3-5 concrete points, each with a number, name or example"],
    "proof": ["urls or quotes from the research that support the points"],
    "cta": "one action",
    "formats": ["platform names from the configured list"],
    "sources": ["source names"],
}


def _brand_block(ctx: RunContext) -> str:
    brand = ctx.config.brand
    return json.dumps(
        {
            "name": brand.get("name"),
            "niche": brand.get("niche"),
            "audience": brand.get("audience"),
            "voice": brand.get("voice"),
            "pillars": brand.get("pillars") or [],
            "banned_words": brand.get("banned_words") or [],
            "links": brand.get("links") or {},
        },
        ensure_ascii=False,
    )


def fallback_brief(ctx: RunContext, report: ResearchReport) -> ContentBrief:
    brand = ctx.config.brand
    top = report.trends[0] if report.trends else None
    key_points = [trend.title for trend in report.trends[:4]]
    sentences = [item.strip() for item in (top.summary if top else "").replace("\n", " ").split(". ") if item.strip()]
    selected: list[str] = []
    for sentence in sentences[:2]:
        if len(". ".join([*selected, sentence])) > 220:
            break
        selected.append(sentence)
    promise = ". ".join(selected)
    if promise and not promise.endswith((".", "!", "?")):
        promise += "."
    promise = promise or f"A practical read on {ctx.topic} for {brand.get('audience', 'the audience')}"
    angle = top.title if top else f"The practical version of {ctx.topic}"
    links = brand.get("links") or {}
    return ContentBrief(
        topic=ctx.topic,
        angle=angle[:240],
        audience=str(brand.get("audience", "")),
        promise=promise,
        key_points=key_points or [ctx.topic],
        proof=[trend.url for trend in report.trends if trend.url][:5],
        cta=str(links.get("newsletter") or links.get("site") or "Save this for later."),
        formats=[target.platform for target in ctx.config.platforms],
        sources=report.sources or [trend.source for trend in report.trends if trend.source],
    )


def _validate(data: dict) -> ContentBrief:
    brief = ContentBrief.from_dict(data)
    missing = [field for field in ("angle", "promise") if not getattr(brief, field)]
    if missing:
        raise LLMError(f"brief missing: {', '.join(missing)}")
    if not brief.key_points:
        raise LLMError("brief needs at least one key point")
    return brief


def run(ctx: RunContext) -> None:
    payload = ctx.read("research")
    if payload is None:
        raise CreatorError("research artifact missing; run the research stage first")
    report = ResearchReport.from_dict(payload)
    learnings = ctx.learnings()
    brief: ContentBrief | None = None

    if ctx.llm is not None:
        task = f"""Write the content brief for this run.

Brand:
{_brand_block(ctx)}

Research (last 30 days):
{json.dumps(jsonable(report.trends), ensure_ascii=False)}
Research summary: {report.summary[:2000]}

Recent performance learnings (newest last):
{json.dumps(learnings, ensure_ascii=False)}

Pick the single strongest angle. Return JSON only, matching this schema:
{json.dumps(BRIEF_SCHEMA, ensure_ascii=False)}"""
        names = [str(item) for item in (ctx.config.get("strategy.strategy_skills") or [])]
        try:
            brief = _validate(ctx.llm.complete_json(
                "You are a content strategist. You pick angles that a specific person would stop scrolling for. Never invent facts that are not in the research.",
                ctx.adapters.skills.prompt(names, task),
            ))
        except LLMError as exc:
            if ctx.strict:
                raise
            ctx.warn(f"strategy LLM failed ({exc}); used the deterministic brief")

    if brief is None:
        brief = fallback_brief(ctx, report)
    log.info("strategy: %s", brief.angle)
    ctx.write("brief", brief)
