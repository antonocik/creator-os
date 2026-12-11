from __future__ import annotations

from ..artifacts import read_json
from ..context import RunContext, log
from ..errors import CommandError, ToolUnavailable
from ..models import ResearchReport


def _fixture(ctx: RunContext) -> ResearchReport | None:
    fixture = ctx.config.get("research.fixture")
    if not fixture:
        return None
    payload = read_json(ctx.config.path_for(str(fixture)))
    if not payload:
        return None
    report = ResearchReport.from_dict(payload)
    report.topic = ctx.topic
    return report


def run(ctx: RunContext) -> None:
    if ctx.offline:
        report = _fixture(ctx)
        if report is None:
            report = ResearchReport(topic=ctx.topic, summary="Offline run: no fixture configured.")
        ctx.warn("offline mode: research comes from a fixture, not a live search")
    else:
        sources = [str(item) for item in (ctx.config.get("research.sources") or [])]
        try:
            report = ctx.adapters.last30days.research(
                ctx.topic,
                sources=sources or None,
                quick=bool(ctx.config.get("research.quick", True)),
                limit=int(ctx.config.get("research.per_run", 8)),
            )
        except (ToolUnavailable, CommandError) as exc:
            if ctx.strict:
                raise
            report = _fixture(ctx)
            if report is None:
                raise
            ctx.warn(f"last30days unavailable ({exc}); used fixture research")

    if not report.trends:
        ctx.warn("research returned no parseable trends; the strategist will work from the topic only")
    log.info("research: %d trends for %r", len(report.trends), report.topic)
    ctx.write("research", report)
