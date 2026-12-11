from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from .adapters.hyperframes import Hyperframes
from .adapters.last30days import Last30Days
from .adapters.postiz import PostizClient
from .adapters.skills import SkillLibrary
from .adapters.youtube import YouTubeClient
from .artifacts import RunPaths
from .config import Config
from .llm import LLM
from .models import jsonable

log = logging.getLogger("creator_os")


@dataclass
class Adapters:
    last30days: Last30Days
    hyperframes: Hyperframes
    postiz: PostizClient | None
    skills: SkillLibrary
    youtube: YouTubeClient | None = None


@dataclass
class RunContext:
    config: Config
    run: RunPaths
    adapters: Adapters
    llm: LLM | None
    topic: str
    dry_run: bool = False
    offline: bool = False
    strict: bool = False
    force: bool = False
    warnings: list[str] = field(default_factory=list)

    def warn(self, message: str) -> None:
        log.warning("%s", message)
        self.warnings.append(message)

    def write(self, stage: str, payload: Any) -> None:
        self.run.write(stage, jsonable(payload))

    def read(self, stage: str) -> dict[str, Any] | None:
        return self.run.read(stage)

    def has(self, stage: str) -> bool:
        return self.run.exists(stage)

    @property
    def learnings_path(self):
        return self.config.project_root / "memory" / "learnings.jsonl"

    def learnings(self, limit: int = 12) -> list[dict[str, Any]]:
        path = self.learnings_path
        if not path.exists():
            return []
        lines = path.read_text().splitlines()[-limit:]
        return [item for item in (read_json_text(line) for line in lines) if item]


def read_json_text(line: str) -> dict[str, Any] | None:
    import json

    try:
        value = json.loads(line)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None
