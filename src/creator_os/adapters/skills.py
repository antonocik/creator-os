from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml


@dataclass(frozen=True)
class SkillDoc:
    name: str
    description: str
    path: Path
    body: str


def parse_skill(path: Path) -> SkillDoc:
    text = path.read_text(errors="replace")
    meta: dict[str, Any] = {}
    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            try:
                meta = yaml.safe_load(parts[1]) or {}
            except yaml.YAMLError:
                meta = {}
            body = parts[2].lstrip("\n")
    name = str(meta.get("name") or path.parent.name)
    description = str(meta.get("description") or "").strip()
    return SkillDoc(name=name, description=description, path=path, body=body.strip())


class SkillLibrary:
    """Reads installed agent skills so the same files drive prompts and docs."""

    def __init__(self, roots: Iterable[str | Path]):
        self.roots = [Path(root) for root in roots]

    def paths(self) -> list[Path]:
        found: list[Path] = []
        for root in self.roots:
            if not root.exists():
                continue
            candidates = [root / "SKILL.md"]
            candidates += sorted(root.glob("skills/*/SKILL.md"))
            candidates += sorted(root.glob("*/SKILL.md"))
            candidates += sorted(root.glob(".agents/skills/*/SKILL.md"))
            found.extend(path for path in candidates if path.is_file())
        seen: set[Path] = set()
        unique = []
        for path in found:
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                unique.append(path)
        return unique

    def scan(self) -> dict[str, SkillDoc]:
        skills: dict[str, SkillDoc] = {}
        for path in self.paths():
            doc = parse_skill(path)
            skills.setdefault(doc.name, doc)
        return skills

    def get(self, name: str) -> SkillDoc | None:
        return self.scan().get(name)

    def missing(self, names: Iterable[str]) -> list[str]:
        available = self.scan()
        return [name for name in names if name not in available]

    def prompt(self, names: Iterable[str], task: str, *, max_chars: int = 16000) -> str:
        skills = self.scan()
        selected = [skills[name] for name in names if name in skills]
        if not selected:
            return task
        budget = max(1500, max_chars // len(selected))
        blocks = []
        for doc in selected:
            body = doc.body
            if len(body) > budget:
                body = body[:budget].rsplit("\n", 1)[0] + "\n\n[skill truncated to fit context budget]"
            blocks.append(f"## Skill: {doc.name}\n\n{body}")
        return "\n\n---\n\n".join(blocks) + f"\n\n---\n\n## Task\n\n{task}"
