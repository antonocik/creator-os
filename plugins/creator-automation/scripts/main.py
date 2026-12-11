"""Creator OS automation entrypoint: scheduled pipeline runs and site health checks.

Deterministic by design: no agent conversation is started, so a run costs sandbox
time only. The pipeline itself calls the LLM directly when OPENAI_API_KEY exists.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

KV_TOKEN = os.environ.get("AUTOMATION_KV_TOKEN", "")
KV_BASE = os.environ.get("AUTOMATION_API_URL", "").rstrip("/")

HEALTH_PATHS = ("", "docs/", "docs/assets/style.css")


def kv_available() -> bool:
    return bool(KV_TOKEN and KV_BASE)


def kv_get(key: str):
    if not kv_available():
        return None
    request = urllib.request.Request(
        f"{KV_BASE}/v1/kv/{key}", headers={"Authorization": f"Bearer {KV_TOKEN}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read())["value"]
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def kv_set(key: str, value) -> None:
    if not kv_available():
        return
    request = urllib.request.Request(
        f"{KV_BASE}/v1/kv/{key}",
        data=json.dumps(value).encode(),
        headers={"Authorization": f"Bearer {KV_TOKEN}", "Content-Type": "application/json"},
        method="PUT",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        response.read()


def get_secret(name: str) -> str:
    """Read a stored secret; fall back to the environment."""
    server = os.environ.get("AGENT_SERVER_URL", "").rstrip("/")
    key = os.environ.get("SESSION_API_KEY") or os.environ.get("OH_SESSION_API_KEYS_0", "")
    try:
        if server:
            url = f"{server}/api/settings/secrets/{name}"
        else:
            api = os.environ["OPENHANDS_CLOUD_API_URL"].rstrip("/")
            url = f"{api}/api/v1/sandboxes/{os.environ['SANDBOX_ID']}/settings/secrets/{name}"
        request = urllib.request.Request(url, headers={"X-Session-API-Key": key})
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.read().decode().strip()
    except Exception:
        return os.environ.get(name, "")


def fire_callback(status: str = "COMPLETED", error: str | None = None) -> None:
    url = os.environ.get("AUTOMATION_CALLBACK_URL", "")
    if not url:
        return
    body = {"status": status, "run_id": os.environ.get("AUTOMATION_RUN_ID", "")}
    if error:
        body["error"] = error[:2000]
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ.get('AUTOMATION_CALLBACK_API_KEY', '')}",
        },
    )
    try:
        urllib.request.urlopen(request, timeout=15)
    except Exception as exc:  # the callback must never mask the real result
        print(f"callback error: {exc}", file=sys.stderr)


def load_config() -> dict:
    path = os.environ.get("AUTOMATION_CONFIG_PATH", "")
    if not path or not Path(path).exists():
        return {}
    raw = json.loads(Path(path).read_text())
    return raw.get("config", raw)


def repo_root() -> Path:
    override = os.environ.get("CREATOR_OS_ROOT")
    if override:
        return Path(override).resolve()
    plugin_root = Path(os.environ["AUTOMATION_PLUGIN_ROOT"]).resolve()
    return plugin_root.parents[1]


def check_health(site_url: str) -> int:
    failures: list[str] = []
    checked: dict[str, int] = {}
    for path in HEALTH_PATHS:
        url = site_url.rstrip("/") + "/" + path
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                body = response.read(4000) if path in ("", "docs/") else b""
                checked[url] = response.status
                if response.status != 200:
                    failures.append(f"{url} -> {response.status}")
                elif path == "" and b"Creator" not in body:
                    failures.append(f"{url} -> 200 but the dashboard marker is missing")
        except Exception as exc:
            checked[url] = 0
            failures.append(f"{url} -> {exc}")

    state = {
        "checked_at": int(time.time()),
        "status": "ok" if not failures else "fail",
        "codes": checked,
        "failures": failures,
    }
    kv_set("health", state)
    print(json.dumps(state, indent=2))
    if failures:
        print(f"FAILED: {len(failures)} problem(s)", file=sys.stderr)
        return 1
    print("site healthy")
    return 0


def next_topic(topics: list[str]) -> str:
    if not topics:
        return "AI agents for solo founders"
    index = kv_get("topic_index") or 0
    try:
        index = int(index) % len(topics)
    except (TypeError, ValueError):
        index = 0
    kv_set("topic_index", index + 1)
    return topics[index]


PLATFORM_SETTINGS = {
    "x": ["      who_can_reply_post: everyone"],
    "instagram": ["      post_type: post"],
    "youtube": ["      type: public", '      selfDeclaredMadeForKids: "no"'],
}


def write_config(target: Path, *, with_video: bool, platforms: dict[str, str], fixture: Path) -> None:
    entries = []
    for name, integration_id in platforms.items():
        media = with_video and name in ("instagram", "youtube")
        lines = [
            f"  - platform: {name}",
            f'    integration_id: "{integration_id}"',
            f"    media: {str(media).lower()}",
        ]
        settings = PLATFORM_SETTINGS.get(name)
        if settings:
            lines.append("    settings:")
            lines.extend(settings)
        entries.append("\n".join(lines) + "\n")
    target.write_text(
        "brand:\n"
        "  name: \"Creator OS\"\n"
        "  niche: \"AI tools for solo founders\"\n"
        "  audience: \"Solo founders who ship content with AI agents\"\n"
        "  voice: \"Direct, practical, first person. Short sentences. Numbers over adjectives.\"\n"
        "platforms:\n"
        + "".join(entries)
        + "research:\n"
        "  sources: [reddit, hackernews, youtube, x]\n"
        "  per_run: 5\n"
        "  fixture: \"" + str(fixture) + "\"\n"
        "video:\n"
        f"  enabled: {str(with_video).lower()}\n"
        "  render: true\n"
        "  project_dir: video\n"
        "publishing:\n"
        "  type: draft\n"
        "  timezone: Asia/Jakarta\n"
        "limits:\n"
        "  x: 280\n"
        "  linkedin: 3000\n"
        "  instagram: 2200\n"
        "  youtube: 5000\n"
    )


def run_pipeline(mode: str, topics: list[str]) -> int:
    root = repo_root()
    if not (root / "src" / "creator_os").exists():
        raise RuntimeError(f"creator-os source not found under {root}")

    postiz_key = get_secret("POSTIZ_API_KEY")
    youtube = {
        "YOUTUBE_CLIENT_ID": get_secret("YOUTUBE_CLIENT_ID"),
        "YOUTUBE_CLIENT_SECRET": get_secret("YOUTUBE_CLIENT_SECRET"),
        "YOUTUBE_REFRESH_TOKEN": get_secret("YOUTUBE_REFRESH_TOKEN"),
    }
    direct_youtube = all(youtube.values())
    dry_run = not postiz_key and not direct_youtube
    with_video = mode == "pipeline_full" and (bool(postiz_key) or direct_youtube)
    if mode == "pipeline_full" and not with_video:
        print("no publishing credentials: skipping the video render")
    topic = next_topic(topics)

    platforms = {}
    for name in ("x", "linkedin", "instagram", "youtube"):
        integration_id = get_secret(f"POSTIZ_{name.upper()}_INTEGRATION_ID")
        if integration_id:
            platforms[name] = integration_id
    if direct_youtube:
        platforms["youtube"] = platforms.get("youtube", "direct-youtube")
    if not platforms:
        platforms = {"x": "dry-run-x"}

    work = Path(os.environ.get("TMPDIR", "/tmp")) / "creator-os-run"
    work.mkdir(parents=True, exist_ok=True)
    config_path = work / "creator.yaml"
    write_config(
        config_path,
        with_video=with_video,
        platforms=platforms,
        fixture=root / "examples" / "fixtures" / "research.json",
    )

    command = [
        sys.executable,
        "-m",
        "creator_os.cli",
        "run",
        "--config",
        str(config_path),
        "--runs-dir",
        str(work / "runs"),
        "--topic",
        topic,
    ]
    if not with_video:
        command += ["--until", "publish"]
    if not get_secret("OPENAI_API_KEY"):
        command.append("--offline")
        print("no OPENAI_API_KEY: running in deterministic offline mode")
    if dry_run:
        command.append("--dry-run")
        print("no publishing credentials: publish is a dry run")

    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env.update({name: value for name, value in youtube.items() if value})
    timeout = 1500 if with_video else 240
    print(f"running: {' '.join(command[3:])}")
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=timeout)
    print(result.stdout[-6000:])
    if result.returncode != 0:
        print(result.stderr[-4000:], file=sys.stderr)
        return result.returncode

    kv_set(
        "last_pipeline",
        {
            "topic": topic,
            "mode": mode,
            "at": int(time.time()),
            "offline": "--offline" in command,
            "dry_run": "--dry-run" in command,
            "youtube": "youtube" in platforms,
        },
    )
    record_publish(work / "runs")
    return 0


def record_publish(runs_dir: Path) -> None:
    """Expose the publish outcome in the KV store so a failed upload is visible."""
    schedules = sorted(runs_dir.glob("*/schedule.json"), key=lambda item: item.stat().st_mtime)
    if not schedules:
        return
    latest = schedules[-1]
    payload = json.loads(latest.read_text())
    kv_set(
        "last_publish",
        {
            "run_id": latest.parent.name,
            "type": payload.get("type"),
            "at": int(time.time()),
            "results": [
                {
                    "platform": item.get("platform"),
                    "status": item.get("status"),
                    "post_id": item.get("post_id"),
                    "error": (item.get("error") or "")[:300] or None,
                }
                for item in (payload.get("results") or [])
            ],
        },
    )


def main() -> int:
    config = load_config()
    mode = str(config.get("mode") or "health")
    print(f"mode: {mode}")
    if mode == "health":
        return check_health(str(config.get("site_url") or "https://antonocik.github.io/creator-os/"))
    if mode in ("pipeline_light", "pipeline_full"):
        topics = config.get("topics") or []
        return run_pipeline(mode, [str(item) for item in topics])
    raise RuntimeError(f"unknown mode: {mode}")


if __name__ == "__main__":
    try:
        code = main()
        fire_callback("COMPLETED" if code == 0 else "FAILED", None if code == 0 else f"exit {code}")
        sys.exit(code)
    except Exception as exc:  # noqa: BLE001 - every failure must reach the callback
        print(f"ERROR: {exc}", file=sys.stderr)
        fire_callback("FAILED", str(exc))
        sys.exit(1)
