from __future__ import annotations

import json
import textwrap

import pytest

from creator_os.adapters.hyperframes import Hyperframes, last_json_object, scaffold_video
from creator_os.errors import CommandError, ToolUnavailable


def make_fake_cli(tmp_path, body: str, exit_code: int = 0):
    path = tmp_path / "fake-hyperframes"
    path.write_text("#!/usr/bin/env python3\n" + textwrap.dedent(body))
    path.chmod(0o755)
    return path


def test_last_json_object_skips_progress_lines():
    stdout = 'rendering 1/3\n{"progress": 1}\n{"ok": true, "output": "a.mp4"}\n'
    assert last_json_object(stdout) == {"ok": True, "output": "a.mp4"}


def test_render_returns_the_verified_file(tmp_path):
    cli = make_fake_cli(tmp_path, """
        import json, pathlib, sys
        args = sys.argv[1:]
        out = pathlib.Path(args[args.index("--output") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"video")
        print("frame 1")
        print(json.dumps({"ok": True, "output": str(out), "duration": 12.5}))
    """)
    adapter = Hyperframes([str(cli)])
    project = tmp_path / "video"
    project.mkdir()
    result = adapter.render(project, tmp_path / "out.mp4")
    assert result["duration_s"] == 12.5
    assert result["bytes"] == 5


def test_render_reports_cli_error_message(tmp_path):
    cli = make_fake_cli(tmp_path, """
        import json
        print(json.dumps({"ok": False, "error": {"code": "chrome_not_found", "message": "no chrome"}}))
    """)
    with pytest.raises(CommandError) as exc:
        Hyperframes([str(cli)]).render(tmp_path, tmp_path / "out.mp4")
    assert "no chrome" in str(exc.value)


def test_render_fails_when_no_file_is_produced(tmp_path):
    cli = make_fake_cli(tmp_path, """
        import json
        print(json.dumps({"ok": True, "output": "/nope/missing.mp4"}))
    """)
    with pytest.raises(CommandError) as exc:
        Hyperframes([str(cli)]).render(tmp_path, tmp_path / "out.mp4")
    assert "no file" in str(exc.value)


def test_non_zero_exit_raises(tmp_path):
    cli = make_fake_cli(tmp_path, "import sys; sys.stderr.write('boom'); sys.exit(3)\n")
    with pytest.raises(CommandError):
        Hyperframes([str(cli)]).render(tmp_path, tmp_path / "out.mp4")


def test_missing_binary_is_a_clear_error(tmp_path):
    adapter = Hyperframes([str(tmp_path / "nope")])
    assert adapter.available() is False
    with pytest.raises(ToolUnavailable):
        adapter.render(tmp_path, tmp_path / "out.mp4")


def test_scaffold_writes_an_executable_prompt(tmp_path):
    project = scaffold_video(
        tmp_path / "video",
        {
            "topic": "agents",
            "platform": "youtube",
            "hook": "Stop counting tokens",
            "beats": ["merged PRs", "context cost"],
            "caption": "A 30 second cut",
            "duration_s": 30,
        },
    )
    prompt = (project / "PROMPT.md").read_text()
    assert "Stop counting tokens" in prompt
    assert "npx hyperframes render" in prompt
    assert json.loads((project / "plan.json").read_text())["platform"] == "youtube"
