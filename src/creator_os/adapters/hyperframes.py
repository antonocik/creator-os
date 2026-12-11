from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..artifacts import write_json
from ..errors import CommandError, ToolUnavailable


def last_json_object(text: str) -> dict[str, Any] | None:
    """HyperFrames prints progress lines and then one JSON result."""
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    return None


class Hyperframes:
    def __init__(self, command: str | list[str] | None = None, timeout: int = 3600):
        command = command or os.environ.get("HYPERFRAMES_BIN", "npx hyperframes")
        self.argv = shlex.split(command) if isinstance(command, str) else list(command)
        self.timeout = timeout

    def available(self) -> bool:
        return bool(self.argv and shutil.which(self.argv[0]))

    def _run(self, args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        if not self.available():
            raise ToolUnavailable(f"hyperframes CLI not found: {self.argv[0]!r}")
        argv = [*self.argv, *args]
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=self.timeout, cwd=cwd)
        except subprocess.TimeoutExpired as exc:
            raise CommandError(argv, None, message=f"timed out after {self.timeout}s") from exc
        if result.returncode != 0:
            payload = last_json_object(result.stdout)
            hint = ""
            if payload and isinstance(payload.get("error"), dict):
                hint = payload["error"].get("message", "")
            raise CommandError(argv, result.returncode, result.stderr, message=hint)
        return result

    def init(self, project_dir: str | Path) -> Path:
        target = Path(project_dir)
        if (target / "index.html").exists():
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        self._run(["init", str(target), "--non-interactive"])
        return target

    def render(
        self,
        project_dir: str | Path,
        output: str | Path,
        *,
        quality: str = "delivery",
        fmt: str = "mp4",
        extra: list[str] | None = None,
    ) -> dict[str, Any]:
        target = Path(output)
        target.parent.mkdir(parents=True, exist_ok=True)
        args = ["render", str(project_dir), "--output", str(target), "--quality", quality, "--format", fmt, "--json"]
        result = self._run([*args, *(extra or [])])
        payload = last_json_object(result.stdout) or {}
        if payload.get("ok") is False:
            error = payload.get("error") or {}
            raise CommandError([*self.argv, *args], 1, result.stderr, message=str(error.get("message", "render failed")))
        rendered = Path(str(payload.get("output") or payload.get("path") or target))
        if not rendered.exists():
            rendered = self._newest_render(Path(project_dir))
        if not rendered or not Path(rendered).exists():
            raise CommandError([*self.argv, *args], 0, result.stderr, message=f"render reported success but no file at {target}")
        return {
            "output": str(rendered),
            "duration_s": payload.get("duration"),
            "bytes": Path(rendered).stat().st_size,
            "raw": payload,
        }

    def _newest_render(self, project_dir: Path) -> Path | None:
        candidates = list((project_dir / "renders").glob("*.*")) if (project_dir / "renders").exists() else []
        return max(candidates, key=lambda path: path.stat().st_mtime) if candidates else None

    def share(self, project_dir: str | Path) -> dict[str, Any]:
        result = self._run(["share", str(project_dir)])
        return {"stdout": result.stdout.strip()[-1000:]}


def scaffold_video(project_dir: str | Path, plan: dict[str, Any]) -> Path:
    """A video plan an agent (or HyperFrames `/hyperframes` skill) can execute."""
    target = Path(project_dir)
    target.mkdir(parents=True, exist_ok=True)
    write_json(target / "plan.json", plan)
    prompt = f"""# Video brief

Topic: {plan.get('topic', '')}
Platform: {plan.get('platform', '')}
Aspect: {plan.get('aspect', '9:16')}
Duration: {plan.get('duration_s', 30)}s

## Hook
{plan.get('hook', '')}

## Script beats
""" + "\n".join(f"- {beat}" for beat in plan.get("beats", [])) + f"""

## Caption copy
{plan.get('caption', '')}

## Production contract
Use the HyperFrames `/hyperframes` skill. Write `index.html` in this directory,
keep every animation seekable, then run:

    npx hyperframes render . --output renders/final.mp4 --quality delivery --format mp4

Keep text inside safe margins for {plan.get('aspect', '9:16')}, add burned-in captions,
and do not invent claims that are not in the brief.
"""
    (target / "PROMPT.md").write_text(prompt)
    return target
