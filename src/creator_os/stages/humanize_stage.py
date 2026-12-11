from __future__ import annotations

from ..context import RunContext, log
from ..errors import CreatorError, LLMError
from ..humanize import audit, rule_based_rewrite
from ..models import PlatformCopy


def _rewrite_prompt(ctx: RunContext, copy: PlatformCopy) -> str:
    brand = ctx.config.brand
    task = f"""Rewrite the {copy.platform} text in the next message so it reads like the writer, not a chatbot.

Keep every fact, name, number, quote and claim. Keep the platform format and length.
Writing sample to match:
{brand.get('sample', '')}
Banned words: {brand.get('banned_words') or []}

Return only the rewritten text."""
    if ctx.adapters.skills.get("humanizer") is not None:
        return ctx.adapters.skills.prompt(["humanizer"], task)
    return (
        "Remove AI writing tells: not-X-but-Y contrasts, one-line closers, staged openers, "
        "forced triads, dash spam, inflated claims, bold labels and filler. Keep every fact.\n\n" + task
    )


def run(ctx: RunContext) -> None:
    payload = ctx.read("copy")
    if payload is None:
        raise CreatorError("copy artifact missing; run the copy stage first")
    banned = [str(word) for word in (ctx.config.get("brand.banned_words") or [])]
    copies: dict[str, PlatformCopy] = {}
    report: dict[str, dict] = {}

    for platform, item in (payload.get("copies") or {}).items():
        copy = PlatformCopy.from_dict({"platform": platform, **item})
        before = audit(copy.content, banned=banned)
        rewritten = ""
        if ctx.llm is not None:
            try:
                rewritten = ctx.llm.complete(_rewrite_prompt(ctx, copy), copy.content).strip()
            except LLMError as exc:
                if ctx.strict:
                    raise
                ctx.warn(f"humanizer LLM failed for {platform} ({exc}); used the rule-based rewrite")
        if not rewritten:
            rewritten = rule_based_rewrite(copy.content, banned=banned)
        if rewritten:
            copy.content = rewritten
        after = audit(copy.content, banned=banned)
        copies[platform] = copy
        report[platform] = {
            "before": [finding.to_dict() for finding in before],
            "after": [finding.to_dict() for finding in after],
            "changed": rewritten != item.get("content", ""),
        }

    total_before = sum(len(item["before"]) for item in report.values())
    total_after = sum(len(item["after"]) for item in report.values())
    log.info("humanize: %d tells before, %d after", total_before, total_after)
    ctx.write("humanized", {"copies": copies, "audit": report})
