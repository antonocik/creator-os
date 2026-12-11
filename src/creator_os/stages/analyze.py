from __future__ import annotations

import json
from typing import Any

from ..context import RunContext, log
from ..errors import PublishError

METRIC_KEYS = ("followers", "impressions", "reach", "engagement", "likes", "comments", "shares", "saves", "views", "clicks")


def _numbers(payload: Any) -> dict[str, float]:
    found: dict[str, float] = {}
    if isinstance(payload, list):
        for item in payload:
            found.update(_numbers(item))
        return found
    if not isinstance(payload, dict):
        return found
    for key, value in payload.items():
        lowered = str(key).lower()
        if isinstance(value, (int, float)) and any(token in lowered for token in METRIC_KEYS):
            found[lowered] = float(value)
        elif isinstance(value, (dict, list)):
            found.update(_numbers(value))
    return found


def engagement_rate(metrics: dict[str, float]) -> float | None:
    impressions = metrics.get("impressions") or metrics.get("reach") or metrics.get("views")
    interactions = sum(metrics.get(key, 0) for key in ("likes", "comments", "shares", "saves"))
    if not impressions or not interactions:
        return None
    return round(interactions / impressions * 100, 2)


def _existing_keys(path) -> set[tuple[str, str]]:
    if not path.exists():
        return set()
    keys = set()
    for line in path.read_text().splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        keys.add((str(item.get("run_id")), str(item.get("platform"))))
    return keys


def run(ctx: RunContext) -> None:
    schedule = ctx.read("schedule") or {}
    results = schedule.get("results") or []
    platforms: dict[str, dict[str, Any]] = {}
    for result in results:
        platform = result.get("platform")
        if not platform or not result.get("post_id"):
            continue
        if ctx.adapters.postiz is None:
            ctx.warn("Postiz client unavailable; analytics skipped")
            break
        try:
            payload = ctx.adapters.postiz.analytics(str(result["integration_id"]))
        except PublishError as exc:
            ctx.warn(f"analytics failed for {platform}: {exc}")
            continue
        metrics = _numbers(payload)
        platforms[platform] = {
            "metrics": metrics,
            "engagement_rate": engagement_rate(metrics),
            "raw": payload,
        }

    ctx.write("analytics", {"platforms": platforms})
    if not platforms:
        log.info("analyze: no analytics available")
        return

    path = ctx.learnings_path
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = _existing_keys(path)
    with path.open("a") as stream:
        for platform, data in platforms.items():
            if (ctx.run.run_id, platform) in seen:
                continue
            rate = data.get("engagement_rate")
            note = f"{platform}: engagement {rate}%" if rate is not None else f"{platform}: metrics recorded"
            stream.write(json.dumps({
                "run_id": ctx.run.run_id,
                "topic": ctx.topic,
                "platform": platform,
                "engagement_rate": rate,
                "followers": data["metrics"].get("followers"),
                "note": note,
            }, ensure_ascii=False) + "\n")
    log.info("analyze: %d platforms, learnings appended to %s", len(platforms), path)
