from __future__ import annotations

import json

import yaml

from creator_os.cli import main


def test_init_creates_config_and_dirs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0
    assert (tmp_path / "config" / "creator.yaml").exists()
    for name in ("runs", "video", "memory", ".agents/skills"):
        assert (tmp_path / name).is_dir()
    # second run does not clobber
    config = (tmp_path / "config" / "creator.yaml")
    config.write_text("brand: {name: X, audience: Y}\nplatforms: [{platform: x, integration_id: i}]\n")
    assert main(["init"]) == 0
    assert "name: X" in config.read_text()


def test_doctor_reports_unresolved_env(tmp_path, capsys):
    config = tmp_path / "creator.yaml"
    config.write_text(
        "brand: {name: X, audience: Y}\n"
        "platforms:\n  - platform: x\n    integration_id: ${MISSING}\n"
    )
    assert main(["doctor", "--config", str(config)]) == 1
    assert "unresolved environment variables" in capsys.readouterr().out


def test_offline_dry_run_from_the_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps({
        "topic": "t",
        "trends": [{"title": "Trend", "summary": "Summary", "source": "reddit", "url": "https://x"}],
        "sources": ["reddit"],
    }))
    config = tmp_path / "creator.yaml"
    config.write_text(yaml.safe_dump({
        "brand": {"name": "X", "audience": "founders", "voice": "direct"},
        "platforms": [{"platform": "x", "integration_id": "i-x"}],
        "research": {"fixture": str(fixture)},
        "video": {"enabled": False},
        "publishing": {"type": "draft"},
    }))
    code = main(["run", "--topic", "t", "--offline", "--dry-run", "--config", str(config), "--runs-dir", str(tmp_path / "runs")])
    out = capsys.readouterr().out
    assert code == 0
    assert "| publish | done |" in out
    run_dirs = list((tmp_path / "runs").iterdir())
    assert len(run_dirs) == 1
    schedule = json.loads((run_dirs[0] / "schedule.json").read_text())
    assert schedule["results"][0]["status"] == "dry-run"


def test_status_without_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "creator.yaml"
    config.write_text("brand: {name: X, audience: Y}\nplatforms: [{platform: x, integration_id: i}]\n")
    assert main(["status", "--config", str(config), "--runs-dir", str(tmp_path / "runs")]) == 0
    assert "no runs yet" in capsys.readouterr().out
