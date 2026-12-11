from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Iterable

from ..artifacts import read_json
from ..errors import CommandError, ToolUnavailable
from ..models import ResearchReport, Trend

_TITLE_KEYS = ("title", "name", "headline", "text", "topic")
_SUMMARY_KEYS = ("summary", "description", "snippet", "body", "content", "excerpt")
_URL_KEYS = ("url", "link", "permalink", "href")
_SOURCE_KEYS = ("source", "platform", "provider", "site")
_SCORE_KEYS = ("score", "engagement", "points", "upvotes", "likes", "views")
_QUOTE_KEYS = ("quotes", "quote", "top_comments", "comments")
_LIST_KEYS = ("items", "results", "findings", "trends", "stories", "posts", "entries", "data", "rows")


def _first(mapping: dict[str, Any], keys: Iterable[str]) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def _number(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        return sum(_number(item) for item in value.values())
    if isinstance(value, str):
        cleaned = value.replace(",", "").replace("+", "").strip().lower()
        scale = 1.0
        for suffix, factor in (("k", 1_000), ("m", 1_000_000), ("b", 1_000_000_000)):
            if cleaned.endswith(suffix):
                cleaned, scale = cleaned[:-1], factor
                break
        try:
            return float(cleaned) * scale
        except ValueError:
            return 0.0
    return 0.0


def find_items(payload: Any) -> list[dict[str, Any]]:
    """The engine has shipped several JSON shapes; accept the common ones."""
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in _LIST_KEYS:
        value = payload.get(key)
        if isinstance(value, list):
            found = [item for item in value if isinstance(item, dict)]
            if found:
                return found
        elif isinstance(value, dict):
            found = find_items(value)
            if found:
                return found
    for key in ("report", "result", "payload"):
        if isinstance(payload.get(key), (dict, list)):
            found = find_items(payload[key])
            if found:
                return found
    return []



def _summary_of(payload: dict[str, Any]) -> str:
    for key in ("summary", "brief", "synthesis", "markdown", "report"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:4000]
        if isinstance(value, dict):
            nested = _summary_of(value)
            if nested:
                return nested
    return ""


def normalize_report(topic: str, payload: Any, limit: int = 8, raw_path: str | None = None) -> ResearchReport:
    trends: list[Trend] = []
    for item in find_items(payload)[:limit]:
        title = _first(item, _TITLE_KEYS)
        if not title:
            continue
        quotes = _first(item, _QUOTE_KEYS) or []
        if isinstance(quotes, str):
            quotes = [quotes]
        quotes = [str(quote.get("text", quote)) if isinstance(quote, dict) else str(quote) for quote in quotes][:3]
        trends.append(
            Trend(
                title=str(title).strip()[:300],
                summary=str(_first(item, _SUMMARY_KEYS) or "").strip()[:1500],
                url=str(_first(item, _URL_KEYS) or "").strip(),
                source=str(_first(item, _SOURCE_KEYS) or "").strip(),
                score=_number(_first(item, _SCORE_KEYS)),
                quotes=quotes,
            )
        )

    summary = ""
    sources: list[str] = []
    if isinstance(payload, dict):
        summary = _summary_of(payload)
        if not summary:
            clusters = payload.get("clusters")
            if isinstance(clusters, list):
                summary = " ".join(
                    str(item.get("summary", "")) for item in clusters[:3] if isinstance(item, dict)
                ).strip()[:4000]
        raw_sources = payload.get("sources") or payload.get("available_sources")
        if not raw_sources and isinstance(payload.get("source_status"), dict):
            raw_sources = list(payload["source_status"])
        if isinstance(raw_sources, list):
            sources = [str(item) for item in raw_sources]
    elif isinstance(payload, str):
        summary = payload.strip()[:4000]

    return ResearchReport(
        topic=topic,
        summary=summary,
        trends=trends,
        sources=sources,
        raw_path=raw_path,
    )


def parse_stdout_json(text: str) -> Any | None:
    text = text.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None


class Last30Days:
    """Runs the real last30days engine and normalizes its JSON report."""

    CANDIDATES = (
        "scripts/last30days.py",
        "skills/last30days/scripts/last30days.py",
        "last30days.py",
    )

    def __init__(self, skill_dir: str | Path | None, python: str | None = None, timeout: int = 1800):
        self.skill_dir = Path(skill_dir) if skill_dir else None
        self.python = python or os.environ.get("LAST30DAYS_PYTHON") or sys.executable
        self.timeout = timeout

    @property
    def script(self) -> Path | None:
        if not self.skill_dir:
            return None
        if self.skill_dir.is_file():
            return self.skill_dir
        for relative in self.CANDIDATES:
            candidate = self.skill_dir / relative
            if candidate.is_file():
                return candidate
        matches = sorted(self.skill_dir.glob("skills/*/scripts/last30days.py"))
        return matches[0] if matches else self.skill_dir / self.CANDIDATES[0]

    def available(self) -> bool:
        return bool(self.script and self.script.exists())

    def _run(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        if not self.available():
            raise ToolUnavailable(
                "last30days not installed. Run `scripts/install_skills.sh` or set LAST30DAYS_SKILL_DIR."
            )
        argv = [self.python, str(self.script), *args]
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            raise CommandError(argv, None, message=f"timed out after {self.timeout}s") from exc
        if result.returncode != 0:
            raise CommandError(argv, result.returncode, result.stderr, message=result.stderr.strip()[-400:])
        return result

    def diagnose(self) -> dict[str, Any]:
        result = self._run(["--diagnose", "--include-research-backend"])
        payload = parse_stdout_json(result.stdout)
        if payload is None:
            raise CommandError([self.python, str(self.script)], 0, result.stderr, "diagnose returned no JSON")
        return payload

    def research(
        self,
        topic: str,
        *,
        sources: list[str] | None = None,
        quick: bool = False,
        limit: int = 8,
    ) -> ResearchReport:
        handle, output = tempfile.mkstemp(suffix=".json", prefix="last30days-")
        os.close(handle)
        Path(output).unlink(missing_ok=True)
        args = [topic, "--emit", "json", "--output", output]
        if sources:
            args += ["--search", ",".join(sources)]
        if quick:
            args.append("--quick")
        result = self._run(args)
        payload = read_json(output)
        if payload is None:
            payload = parse_stdout_json(result.stdout)
        Path(output).unlink(missing_ok=True)
        if payload is None:
            raise CommandError([self.python, str(self.script)], 0, result.stderr, "engine produced no JSON report")
        return normalize_report(topic, payload, limit=limit)
