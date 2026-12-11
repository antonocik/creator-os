from __future__ import annotations

import os
import shutil
from pathlib import Path

from .adapters.hyperframes import Hyperframes
from .adapters.last30days import Last30Days
from .adapters.postiz import PostizClient
from .adapters.skills import SkillLibrary
from .adapters.youtube import YouTubeClient
from .config import Config
from .context import Adapters
from .llm import LLM

SKILL_REPOS = ("last30days-skill", "marketingskills", "humanizer", "hyperframes")


def skill_roots(project_root: Path) -> list[Path]:
    base = project_root / ".agents" / "skills"
    roots = [base]
    if base.exists():
        roots += sorted(path for path in base.iterdir() if path.is_dir())
    return roots


def build_adapters(config: Config) -> Adapters:
    project_root = config.project_root
    last30days_dir = os.environ.get("LAST30DAYS_SKILL_DIR") or str(project_root / ".agents" / "skills" / "last30days-skill")
    postiz_key = os.environ.get("POSTIZ_API_KEY", "")
    postiz = PostizClient(
        base_url=os.environ.get("POSTIZ_BASE_URL", "https://api.postiz.com/public/v1"),
        api_key=postiz_key,
    ) if postiz_key else None
    youtube = None
    youtube_parts = {
        "client_id": os.environ.get("YOUTUBE_CLIENT_ID", ""),
        "client_secret": os.environ.get("YOUTUBE_CLIENT_SECRET", ""),
        "refresh_token": os.environ.get("YOUTUBE_REFRESH_TOKEN", ""),
    }
    if all(youtube_parts.values()):
        youtube = YouTubeClient(**youtube_parts)
    return Adapters(
        last30days=Last30Days(last30days_dir),
        hyperframes=Hyperframes(os.environ.get("HYPERFRAMES_BIN", "npx hyperframes")),
        postiz=postiz,
        skills=SkillLibrary(skill_roots(project_root)),
        youtube=youtube,
    )


def build_llm(config: Config) -> LLM | None:
    if not config.api_key:
        return None
    settings = config.llm
    return LLM(
        base_url=str(settings["base_url"]),
        api_key=config.api_key,
        model=str(settings["model"]),
        temperature=float(settings["temperature"]),
        max_tokens=int(settings["max_tokens"]),
    )


def tool_status(adapters: Adapters) -> dict[str, bool]:
    return {
        "last30days": adapters.last30days.available(),
        "hyperframes": adapters.hyperframes.available(),
        "postiz": adapters.postiz is not None,
        "youtube": adapters.youtube is not None,
        "node": shutil.which("node") is not None,
        "ffmpeg": shutil.which("ffmpeg") is not None,
    }
