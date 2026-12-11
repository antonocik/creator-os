from __future__ import annotations

import json
import textwrap
from pathlib import Path

import yaml

from creator_os.adapters.hyperframes import Hyperframes
from creator_os.adapters.last30days import Last30Days
from creator_os.adapters.postiz import PostizClient
from creator_os.adapters.skills import SkillLibrary
from creator_os.config import Config
from creator_os.context import Adapters
from creator_os.pipeline import Pipeline

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "examples" / "fixtures" / "research.json"


def fake_hyperframes(tmp_path: Path) -> Path:
    path = tmp_path / "bin" / "hyperframes"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "#!/usr/bin/env python3\n"
        + textwrap.dedent(
            """
            import json, pathlib, sys
            args = sys.argv[1:]
            out = pathlib.Path(args[args.index("--output") + 1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"fake-mp4")
            print("rendering")
            print(json.dumps({"ok": True, "output": str(out), "duration": 20}))
            """
        )
    )
    path.chmod(0o755)
    return path


def write_config(tmp_path: Path) -> Config:
    data = {
        "brand": {
            "name": "Test Studio",
            "audience": "solo founders",
            "voice": "direct",
            "banned_words": ["unlock"],
            "sample": "I merged 23 of 27 pull requests in four weeks.",
        },
        "platforms": [
            {"platform": "x", "integration_id": "i-x"},
            {"platform": "youtube", "integration_id": "i-yt", "media": True},
        ],
        "research": {"fixture": str(FIXTURE), "sources": ["reddit"], "quick": True, "per_run": 3},
        "strategy": {"strategy_skills": ["content-strategy"], "copy_skills": ["copywriting"]},
        "video": {
            "enabled": True,
            "project_dir": "video",
            "render": True,
            "quality": "delivery",
            "format": "mp4",
            "duration_s": 20,
            "aspect": "9:16",
            "media_base_url": "https://cdn.test/v",
        },
        "publishing": {"type": "draft", "timezone": "UTC", "schedule_slots": ["09:00"], "tags": ["test"]},
        "limits": {"x": 280, "youtube": 5000},
    }
    path = tmp_path / "config" / "creator.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return Config.load(path, env={})


def build(tmp_path: Path, config: Config, server) -> Pipeline:
    adapters = Adapters(
        last30days=Last30Days(tmp_path / "missing-engine"),
        hyperframes=Hyperframes([str(fake_hyperframes(tmp_path))]),
        postiz=PostizClient(server.url, "test-key", sleep=lambda _: None),
        skills=SkillLibrary([tmp_path]),
    )
    return Pipeline(config=config, adapters=adapters, llm=None, runs_dir=tmp_path / "runs", offline=True)


def test_full_offline_pipeline_publishes_drafts_and_learns(tmp_path, fake_postiz):
    config = write_config(tmp_path)
    (tmp_path / "video").mkdir()
    (tmp_path / "video" / "index.html").write_text("<html></html>")

    pipeline = build(tmp_path, config, fake_postiz)
    ctx = pipeline.run("AI agents for solo founders", run_id="run-1")

    for artifact in ("research", "brief", "copy", "humanized", "video", "schedule", "analytics", "run"):
        assert ctx.run.exists(artifact), artifact
    assert (ctx.run.root / "summary.md").exists()

    video = ctx.run.read("video")
    assert video["status"] == "rendered"
    assert Path(video["output"]).exists()

    schedule = ctx.run.read("schedule")
    assert schedule["type"] == "draft"
    assert [result["status"] for result in schedule["results"]] == ["draft", "draft"]
    assert all(result["post_id"] for result in schedule["results"])

    posts = [item for item in fake_postiz.requests if item["method"] == "POST"]
    assert len(posts) == 2
    assert all(item["auth"] == "test-key" for item in posts)
    youtube = next(item for item in posts if item["body"]["posts"][0]["settings"]["__type"] == "youtube")
    assert youtube["body"]["posts"][0]["settings"]["title"]
    assert youtube["body"]["posts"][0]["value"][0]["image"][0]["path"].startswith("https://cdn.test/v/")
    x_post = next(item for item in posts if item["body"]["posts"][0]["settings"]["__type"] == "x")
    assert x_post["body"]["posts"][0]["value"][0]["image"] == []

    analytics = ctx.run.read("analytics")
    assert analytics["platforms"]["x"]["engagement_rate"] == 3.38
    learnings = (tmp_path / "memory" / "learnings.jsonl").read_text().splitlines()
    assert len(learnings) == 2
    assert json.loads(learnings[0])["run_id"] == "run-1"


def test_second_run_reuses_cached_stages_and_does_not_republish(tmp_path, fake_postiz):
    config = write_config(tmp_path)
    (tmp_path / "video").mkdir()
    (tmp_path / "video" / "index.html").write_text("<html></html>")
    pipeline = build(tmp_path, config, fake_postiz)
    pipeline.run("AI agents", run_id="run-1")
    before = len([item for item in fake_postiz.requests if item["method"] == "POST"])

    pipeline.run("AI agents", run_id="run-1")
    after = len([item for item in fake_postiz.requests if item["method"] == "POST"])
    state = json.loads((tmp_path / "runs" / "run-1" / "run.json").read_text())

    assert before == after == 2
    assert state["stages"]["research"]["status"] == "cached"
    assert state["stages"]["publish"]["status"] == "cached"
    learnings = (tmp_path / "memory" / "learnings.jsonl").read_text().splitlines()
    assert len(learnings) == 2


def test_until_stops_early_and_marks_partial(tmp_path, fake_postiz):
    config = write_config(tmp_path)
    pipeline = build(tmp_path, config, fake_postiz)
    pipeline.until = "copy"
    ctx = pipeline.run("AI agents", run_id="run-partial")

    assert ctx.run.exists("copy")
    assert not ctx.run.exists("schedule")
    state = ctx.run.read("run")
    assert state["status"] == "partial"
    assert state["stages"]["video"]["status"] == "skipped"


def test_publish_dry_run_sends_nothing(tmp_path, fake_postiz):
    config = write_config(tmp_path)
    pipeline = build(tmp_path, config, fake_postiz)
    pipeline.dry_run = True
    ctx = pipeline.run("AI agents", run_id="run-dry")

    schedule = ctx.run.read("schedule")
    assert [result["status"] for result in schedule["results"]] == ["dry-run", "dry-run"]
    assert [item for item in fake_postiz.requests if item["method"] == "POST"] == []


def test_resuming_from_a_stage_keeps_earlier_stages_visible(tmp_path, fake_postiz):
    config = write_config(tmp_path)
    (tmp_path / "video").mkdir()
    (tmp_path / "video" / "index.html").write_text("<html></html>")
    pipeline = build(tmp_path, config, fake_postiz)
    pipeline.run("AI agents", run_id="run-resume")

    resumed = build(tmp_path, config, fake_postiz)
    resumed.from_stage = "publish"
    resumed.dry_run = True
    resumed.force = True
    resumed.run("AI agents", run_id="run-resume")

    state = json.loads((tmp_path / "runs" / "run-resume" / "run.json").read_text())
    for stage in ("research", "strategy", "copy", "humanize", "video"):
        assert state["stages"][stage]["status"] == "cached", stage
    assert state["stages"]["publish"]["status"] == "done"
    assert "offline mode: research comes from a fixture, not a live search" in state["warnings"]
