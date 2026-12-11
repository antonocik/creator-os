from __future__ import annotations

import json
from pathlib import Path

import pytest

from creator_os.site import build_site


def make_run(root: Path, run_id: str, topic: str, *, with_video: bool = False) -> Path:
    run = root / "runs" / run_id
    run.mkdir(parents=True)
    (run / "run.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "topic": topic,
                "status": "done",
                "stages": {
                    "research": {"status": "done"},
                    "strategy": {"status": "done"},
                    "copy": {"status": "done"},
                    "humanize": {"status": "done"},
                    "video": {"status": "done"},
                    "publish": {"status": "done"},
                    "analyze": {"status": "done"},
                },
                "warnings": ["offline mode: research comes from a fixture"],
            }
        )
    )
    (run / "research.json").write_text(
        json.dumps(
            {
                "topic": topic,
                "trends": [
                    {
                        "title": "Agents merge PRs",
                        "summary": "23 of 27 merged",
                        "url": "https://example.com/thread",
                        "source": "reddit",
                        "score": 1400,
                    }
                ],
            }
        )
    )
    (run / "brief.json").write_text(
        json.dumps(
            {
                "angle": "Merged PRs, not tokens",
                "promise": "A teardown with numbers",
                "audience": "Solo founders",
                "key_points": ["23/27 merged"],
                "proof": ["https://example.com/thread"],
            }
        )
    )
    (run / "humanized.json").write_text(
        json.dumps(
            {
                "copies": {
                    "x": {"content": "Agents merge PRs <script>alert(1)</script>", "title": "", "hashtags": []}
                }
            }
        )
    )
    (run / "schedule.json").write_text(
        json.dumps(
            {
                "type": "draft",
                "results": [{"platform": "x", "status": "dry-run", "post_id": None, "scheduled_for": None}],
            }
        )
    )
    (run / "analytics.json").write_text(json.dumps({"platforms": {}}))
    if with_video:
        (root / "video" / "renders").mkdir(parents=True, exist_ok=True)
        (root / "video" / "renders" / "final.mp4").write_bytes(b"fake-mp4")
        (run / "video.json").write_text(
            json.dumps(
                {
                    "status": "rendered",
                    "project_dir": "video",
                    "prompt": "video/PROMPT.md",
                    "output": "video/renders/final.mp4",
                    "duration_s": 15.0,
                }
            )
        )
    else:
        (run / "video.json").write_text(json.dumps({"status": "planned", "prompt": "video/PROMPT.md"}))
    return run


def test_builds_index_and_run_pages(tmp_path):
    make_run(tmp_path, "20260101-090000-first", "First topic", with_video=True)
    make_run(tmp_path, "20260102-090000-second", "Second topic")

    count = build_site(tmp_path / "runs", tmp_path / "docs", limits={"x": 280})

    assert count == 2
    index = (tmp_path / "docs" / "index.html").read_text()
    assert "Second topic" in index
    assert "runs/20260102-090000-second.html" in index
    assert (tmp_path / "docs" / ".nojekyll").exists()
    assert (tmp_path / "docs" / "assets" / "style.css").exists()

    page = (tmp_path / "docs" / "runs" / "20260101-090000-first.html").read_text()
    assert "First topic" in page
    assert "../assets/20260101-090000-first.mp4" in page
    assert (tmp_path / "docs" / "assets" / "20260101-090000-first.mp4").read_bytes() == b"fake-mp4"
    assert "23/27 merged" in page


def test_escapes_untrusted_copy(tmp_path):
    make_run(tmp_path, "20260101-090000-first", "Topic")
    build_site(tmp_path / "runs", tmp_path / "docs", limits={"x": 280})
    page = (tmp_path / "docs" / "runs" / "20260101-090000-first.html").read_text()
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_relative_links_only(tmp_path):
    make_run(tmp_path, "20260101-090000-first", "Topic")
    build_site(tmp_path / "runs", tmp_path / "docs")
    index = (tmp_path / "docs" / "index.html").read_text()
    assert 'href="/' not in index
    assert 'src="/' not in index


def test_root_shim_points_at_docs(tmp_path):
    make_run(tmp_path, "20260101-090000-first", "First topic")
    build_site(tmp_path / "runs", tmp_path / "docs")
    shim = (tmp_path / "index.html").read_text()
    assert 'href="docs/runs/20260101-090000-first.html"' in shim
    assert (tmp_path / ".nojekyll").exists()


def test_shim_can_be_disabled(tmp_path):
    make_run(tmp_path, "20260101-090000-first", "First topic")
    build_site(tmp_path / "runs", tmp_path / "docs", root_shim=False)
    assert not (tmp_path / "index.html").exists()


def test_missing_runs_raise(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_site(tmp_path / "runs", tmp_path / "docs")


def test_can_limit_to_one_run(tmp_path):
    make_run(tmp_path, "20260101-090000-first", "First topic")
    make_run(tmp_path, "20260102-090000-second", "Second topic")
    count = build_site(
        tmp_path / "runs", tmp_path / "docs", run_ids=["20260101-090000-first"]
    )
    assert count == 1
    assert (tmp_path / "docs" / "runs" / "20260101-090000-first.html").exists()
    assert not (tmp_path / "docs" / "runs" / "20260102-090000-second.html").exists()
