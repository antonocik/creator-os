from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class PlatformTarget:
    platform: str
    integration_id: str
    settings: dict[str, Any] = field(default_factory=dict)
    media: bool = False


def _expand(value: Any, env: dict[str, str]) -> Any:
    if isinstance(value, str):
        def replace(match: re.Match[str]) -> str:
            name, default = match.group(1), match.group(2)
            return env.get(name, default if default is not None else match.group(0))
        return _ENV_PATTERN.sub(replace, value)
    if isinstance(value, list):
        return [_expand(item, env) for item in value]
    if isinstance(value, dict):
        return {key: _expand(item, env) for key, item in value.items()}
    return value


def _unresolved(value: Any, path: str = "") -> list[str]:
    if isinstance(value, str):
        return [path] if _ENV_PATTERN.search(value) else []
    if isinstance(value, list):
        return [p for i, item in enumerate(value) for p in _unresolved(item, f"{path}[{i}]")]
    if isinstance(value, dict):
        return [p for key, item in value.items() for p in _unresolved(item, f"{path}.{key}" if path else key)]
    return []


class Config:
    def __init__(self, data: dict[str, Any], path: Path | None = None):
        self.data = data
        self.path = path

    @classmethod
    def load(cls, path: str | Path, env: dict[str, str] | None = None, validate: bool = True) -> "Config":
        env = dict(os.environ if env is None else env)
        config_path = Path(path)
        if not config_path.exists():
            raise ConfigError(f"config not found: {config_path} (run `creator-os init`)")
        raw = yaml.safe_load(config_path.read_text()) or {}
        if not isinstance(raw, dict):
            raise ConfigError(f"config must be a mapping: {config_path}")
        config = cls(_expand(raw, env), config_path)
        if validate:
            problems = config.problems()
            if problems:
                raise ConfigError("; ".join(problems))
        return config

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def problems(self) -> list[str]:
        problems: list[str] = []
        if not self.get("brand.name"):
            problems.append("brand.name is required")
        if not self.get("brand.audience"):
            problems.append("brand.audience is required")
        targets = self.get("platforms") or []
        if not targets:
            problems.append("platforms must contain at least one target")
        for index, target in enumerate(targets):
            if not isinstance(target, dict):
                problems.append(f"platforms[{index}] must be a mapping")
                continue
            if not target.get("platform"):
                problems.append(f"platforms[{index}].platform is required")
            if not target.get("integration_id"):
                problems.append(f"platforms[{index}].integration_id is required")
        unresolved = _unresolved(self.data)
        if unresolved:
            problems.append("unresolved environment variables at: " + ", ".join(unresolved))
        return problems

    @property
    def brand(self) -> dict[str, Any]:
        return self.get("brand") or {}

    @property
    def platforms(self) -> list[PlatformTarget]:
        return [
            PlatformTarget(
                platform=item["platform"],
                integration_id=str(item["integration_id"]),
                settings=item.get("settings") or {},
                media=bool(item.get("media", False)),
            )
            for item in (self.get("platforms") or [])
            if item.get("enabled", True)
        ]

    def platform(self, name: str) -> PlatformTarget | None:
        return next((target for target in self.platforms if target.platform == name), None)

    @property
    def limits(self) -> dict[str, int]:
        return {str(key): int(value) for key, value in (self.get("limits") or {}).items()}

    @property
    def llm(self) -> dict[str, Any]:
        data = dict(self.get("llm") or {})
        data.setdefault("base_url", os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"))
        data.setdefault("model", os.environ.get("CREATOR_LLM_MODEL", "gpt-4.1-mini"))
        data.setdefault("temperature", 0.7)
        data.setdefault("max_tokens", 2400)
        return data

    @property
    def api_key(self) -> str:
        return os.environ.get("OPENAI_API_KEY", "")

    @property
    def project_root(self) -> Path:
        if self.path is None:
            return Path.cwd()
        return self.path.parent.parent if self.path.parent.name == "config" else self.path.parent

    def path_for(self, value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else self.project_root / path
