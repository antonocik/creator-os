from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .artifacts import RunPaths, new_run_id, write_json
from .config import Config
from .context import RunContext
from .stages import analyze, copywriting, humanize_stage, publish, research, strategy, video

log = logging.getLogger("creator_os")

STAGES = [
    ("research", research),
    ("strategy", strategy),
    ("copy", copywriting),
    ("humanize", humanize_stage),
    ("video", video),
    ("publish", publish),
    ("analyze", analyze),
]
STAGE_NAMES = [name for name, _ in STAGES]
STAGE_ARTIFACTS = {
    "research": "research",
    "strategy": "brief",
    "copy": "copy",
    "humanize": "humanized",
    "video": "video",
    "publish": "schedule",
    "analyze": "analytics",
}


@dataclass
class Pipeline:
    config: Config
    adapters: Any
    llm: Any = None
    runs_dir: Path = Path("runs")
    dry_run: bool = False
    offline: bool = False
    strict: bool = False
    force: bool = False
    from_stage: str | None = None
    until: str | None = None
    state: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for stage in (self.from_stage, self.until):
            if stage and stage not in STAGE_NAMES:
                raise ValueError(f"unknown stage {stage!r}; choose from {', '.join(STAGE_NAMES)}")

    def run(self, topic: str, run_id: str | None = None) -> RunContext:
        run = RunPaths(self.runs_dir, run_id or new_run_id(topic)).ensure()
        ctx = RunContext(
            config=self.config,
            run=run,
            adapters=self.adapters,
            llm=self.llm,
            topic=topic,
            dry_run=self.dry_run,
            offline=self.offline,
            strict=self.strict,
            force=self.force,
        )
        previous_state = run.read("run") or {}
        state = previous_state or {"run_id": run.run_id, "topic": topic, "stages": {}}
        state.setdefault("stages", {})
        state["topic"] = topic
        state["updated_at"] = _now()
        state["status"] = "running"

        started = self.from_stage is None
        for name, module in STAGES:
            if not started:
                started = name == self.from_stage
                if not started:
                    artifact = STAGE_ARTIFACTS[name]
                    if ctx.has(artifact):
                        state["stages"][name] = {"status": "cached", "artifact": str(run.artifact(artifact))}
                    else:
                        state["stages"][name] = {"status": "skipped"}
                    continue
            artifact = STAGE_ARTIFACTS[name]
            if ctx.has(artifact) and not self.force and name != "analyze":
                state["stages"][name] = {"status": "cached", "artifact": str(run.artifact(artifact))}
                log.info("%s: cached", name)
            else:
                log.info("%s: running", name)
                try:
                    module.run(ctx)
                except Exception as exc:
                    state["stages"][name] = {"status": "failed", "error": str(exc)}
                    state["status"] = "failed"
                    state["warnings"] = ctx.warnings
                    state["updated_at"] = _now()
                    write_json(run.artifact("run"), state)
                    raise
                state["stages"][name] = {"status": "done", "artifact": str(run.artifact(artifact))}
            state["updated_at"] = _now()
            write_json(run.artifact("run"), state)
            if self.until and name == self.until:
                break

        for name, _ in STAGES:
            if name in state["stages"]:
                continue
            artifact = STAGE_ARTIFACTS[name]
            if run.exists(artifact):
                state["stages"][name] = {"status": "cached", "artifact": str(run.artifact(artifact))}
            else:
                state["stages"][name] = {"status": "skipped"}
        state["status"] = "done" if not self.until else "partial"
        state["warnings"] = sorted({*previous_state.get("warnings", []), *ctx.warnings})
        state["updated_at"] = _now()
        write_json(run.artifact("run"), state)
        run.write_text("summary.md", render_summary(run, state))
        return ctx


def render_summary(run: RunPaths, state: dict[str, Any]) -> str:
    lines = [f"# Run {run.run_id}", "", f"Topic: {state.get('topic', '')}", f"Status: {state.get('status')}", ""]
    lines.append("| Stage | Status |")
    lines.append("|---|---|")
    for name in STAGE_NAMES:
        lines.append(f"| {name} | {(state.get('stages', {}).get(name) or {}).get('status', '-')} |")
    warnings = state.get("warnings") or []
    if warnings:
        lines += ["", "## Warnings", ""] + [f"- {item}" for item in warnings]
    return "\n".join(lines) + "\n"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
