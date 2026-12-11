from __future__ import annotations

import json
import sys
import textwrap

import pytest

from creator_os.adapters.last30days import Last30Days, normalize_report, parse_stdout_json
from creator_os.errors import ToolUnavailable


def test_normalize_accepts_list_and_aliases():
    payload = [
        {"headline": "Agent A merged 23 PRs", "snippet": "Over four weeks", "link": "https://a", "upvotes": "1.4k"},
        {"name": "Agent B broke the build", "platform": "reddit", "points": 892, "top_comments": [{"text": "quote"}]},
    ]
    report = normalize_report("agents", payload, limit=5)
    assert [trend.title for trend in report.trends] == ["Agent A merged 23 PRs", "Agent B broke the build"]
    assert report.trends[0].score == 1400
    assert report.trends[0].url == "https://a"
    assert report.trends[1].quotes == ["quote"]


def test_normalize_finds_nested_results_and_summary():
    payload = {"report": {"summary": "The gist", "results": [{"title": "One", "source": "x"}]}}
    report = normalize_report("topic", payload)
    assert report.summary == "The gist"
    assert report.trends[0].source == "x"


def test_parse_stdout_json_ignores_progress_lines():
    stdout = 'searching...\n{"available_sources": ["reddit"]}\n'
    assert parse_stdout_json(stdout) == {"available_sources": ["reddit"]}
    assert parse_stdout_json("no json here") is None


def test_research_runs_the_engine_and_reads_output(tmp_path):
    skill = tmp_path / "skill"
    (skill / "scripts").mkdir(parents=True)
    record = tmp_path / "args.json"
    payload = {"items": [{"title": "Trend one", "summary": "Why it matters", "score": 10}]}
    (skill / "scripts" / "last30days.py").write_text(textwrap.dedent(f"""
        import json, pathlib, sys
        args = sys.argv[1:]
        pathlib.Path({str(record)!r}).write_text(json.dumps(args))
        out = pathlib.Path(args[args.index("--output") + 1])
        out.write_text(json.dumps({json.dumps(payload)}))
        print("engine finished")
    """))

    adapter = Last30Days(skill, python=sys.executable)
    report = adapter.research("agents", sources=["reddit", "hackernews"], quick=True, limit=3)

    assert report.trends[0].title == "Trend one"
    recorded = json.loads(record.read_text())
    assert recorded[0] == "agents"
    assert "--search" in recorded and recorded[recorded.index("--search") + 1] == "reddit,hackernews"
    assert "--quick" in recorded
    assert "--emit" in recorded and recorded[recorded.index("--emit") + 1] == "json"


def test_research_falls_back_to_stdout_json(tmp_path):
    skill = tmp_path / "skill"
    (skill / "scripts").mkdir(parents=True)
    (skill / "scripts" / "last30days.py").write_text(textwrap.dedent("""
        import json, sys
        print(json.dumps({"trends": [{"title": "From stdout"}]}))
    """))
    report = Last30Days(skill, python=sys.executable).research("x")
    assert report.trends[0].title == "From stdout"


def test_diagnose_parses_json(tmp_path):
    skill = tmp_path / "skill"
    (skill / "scripts").mkdir(parents=True)
    (skill / "scripts" / "last30days.py").write_text(
        "import json; print(json.dumps({'available_sources': ['reddit']}))\n"
    )
    assert Last30Days(skill, python=sys.executable).diagnose()["available_sources"] == ["reddit"]


def test_missing_engine_is_a_clear_error(tmp_path):
    adapter = Last30Days(tmp_path / "missing", python=sys.executable)
    assert adapter.available() is False
    with pytest.raises(ToolUnavailable):
        adapter.research("x")


def test_normalize_real_agent_export_shape():
    payload = {
        "schema_version": "1.0",
        "query": "agents",
        "source_status": {"reddit": "ok", "hackernews": "ok"},
        "clusters": [{"title": "Cluster", "summary": "Cluster summary", "sources": ["reddit"]}],
        "results": [
            {
                "candidate_id": "c1",
                "title": "Merged PRs beat token counts",
                "source": "reddit",
                "url": "https://reddit.example/1",
                "summary": "Four week comparison",
                "engagement": {"score": 1420, "comments": 88},
                "relevance_score": 0.91,
            }
        ],
    }
    report = normalize_report("agents", payload)
    assert report.trends[0].score == 1508
    assert report.trends[0].source == "reddit"
    assert report.sources == ["reddit", "hackernews"]
    assert report.summary == "Cluster summary"


def test_engine_is_discovered_in_the_packaged_layout(tmp_path):
    engine = tmp_path / "skills" / "last30days" / "scripts" / "last30days.py"
    engine.parent.mkdir(parents=True)
    engine.write_text("print('{}')")
    adapter = Last30Days(tmp_path, python=sys.executable)
    assert adapter.script == engine
    assert adapter.available() is True


def test_engine_can_be_passed_directly(tmp_path):
    engine = tmp_path / "custom.py"
    engine.write_text("print('{}')")
    assert Last30Days(engine).script == engine
