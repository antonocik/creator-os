from __future__ import annotations

import json

from creator_os.artifacts import RunPaths, read_json, slugify, write_json


def test_slugify_makes_a_safe_run_name():
    assert slugify("AI agents for solo founders!") == "ai-agents-for-solo-founders"
    assert slugify("!!!") == "topic"


def test_write_json_is_atomic_and_leaves_no_temp_files(tmp_path):
    path = write_json(tmp_path / "nested" / "a.json", {"a": 1})
    assert json.loads(path.read_text()) == {"a": 1}
    assert list((tmp_path / "nested").iterdir()) == [path]


def test_run_paths_round_trip(tmp_path):
    run = RunPaths(tmp_path, "run-1").ensure()
    assert run.exists("research") is False
    run.write("research", {"topic": "x"})
    assert run.exists("research") is True
    assert run.read("research") == {"topic": "x"}
    assert read_json(run.artifact("research"))["topic"] == "x"
    assert read_json(tmp_path / "missing.json", default={}) == {}


def test_subdir_and_text_helpers(tmp_path):
    run = RunPaths(tmp_path, "run-1").ensure()
    assert run.subdir("assets").is_dir()
    path = run.write_text("summary.md", "# hi\n")
    assert path.read_text() == "# hi\n"
