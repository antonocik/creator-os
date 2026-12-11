from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def jsonable(value: Any) -> Any:
    if hasattr(value, "__dataclass_fields__"):
        return {key: jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return value


@dataclass
class Trend:
    title: str
    summary: str = ""
    url: str = ""
    source: str = ""
    score: float = 0.0
    quotes: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Trend":
        return cls(
            title=str(data.get("title", "")).strip(),
            summary=str(data.get("summary", "")).strip(),
            url=str(data.get("url", "")).strip(),
            source=str(data.get("source", "")).strip(),
            score=float(data.get("score") or 0),
            quotes=[str(item) for item in (data.get("quotes") or [])],
        )


@dataclass
class ResearchReport:
    topic: str
    generated_at: str = field(default_factory=utcnow)
    summary: str = ""
    trends: list[Trend] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    raw_path: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResearchReport":
        return cls(
            topic=str(data.get("topic", "")),
            generated_at=str(data.get("generated_at") or utcnow()),
            summary=str(data.get("summary", "")),
            trends=[Trend.from_dict(item) for item in (data.get("trends") or [])],
            sources=[str(item) for item in (data.get("sources") or [])],
            raw_path=data.get("raw_path"),
        )


@dataclass
class ContentBrief:
    topic: str
    angle: str
    audience: str
    promise: str
    key_points: list[str] = field(default_factory=list)
    proof: list[str] = field(default_factory=list)
    cta: str = ""
    formats: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContentBrief":
        return cls(
            topic=str(data.get("topic", "")),
            angle=str(data.get("angle", "")),
            audience=str(data.get("audience", "")),
            promise=str(data.get("promise", "")),
            key_points=[str(item) for item in (data.get("key_points") or [])],
            proof=[str(item) for item in (data.get("proof") or [])],
            cta=str(data.get("cta", "")),
            formats=[str(item) for item in (data.get("formats") or [])],
            sources=[str(item) for item in (data.get("sources") or [])],
        )


@dataclass
class PlatformCopy:
    platform: str
    content: str
    hook: str = ""
    title: str = ""
    hashtags: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PlatformCopy":
        return cls(
            platform=str(data.get("platform", "")),
            content=str(data.get("content", "")).strip(),
            hook=str(data.get("hook", "")).strip(),
            title=str(data.get("title", "")).strip(),
            hashtags=[str(item) for item in (data.get("hashtags") or [])],
        )


@dataclass
class VideoPlan:
    status: str
    project_dir: str
    prompt: str
    output: str | None = None
    duration_s: float | None = None
    notes: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VideoPlan":
        return cls(
            status=str(data.get("status", "planned")),
            project_dir=str(data.get("project_dir", "")),
            prompt=str(data.get("prompt", "")),
            output=data.get("output"),
            duration_s=data.get("duration_s"),
            notes=[str(item) for item in (data.get("notes") or [])],
        )


@dataclass
class PublishResult:
    platform: str
    integration_id: str
    status: str
    content_hash: str
    post_id: str | None = None
    scheduled_for: str | None = None
    error: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PublishResult":
        return cls(
            platform=str(data.get("platform", "")),
            integration_id=str(data.get("integration_id", "")),
            status=str(data.get("status", "")),
            content_hash=str(data.get("content_hash", "")),
            post_id=data.get("post_id"),
            scheduled_for=data.get("scheduled_for"),
            error=data.get("error"),
        )
