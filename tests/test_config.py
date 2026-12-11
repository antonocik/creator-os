from __future__ import annotations

import pytest

from creator_os.config import Config, ConfigError


def test_env_expansion_with_defaults(tmp_path):
    path = tmp_path / "creator.yaml"
    path.write_text(
        "brand: {name: A, audience: B}\n"
        "platforms:\n"
        "  - platform: x\n"
        "    integration_id: ${X_ID}\n"
        "llm:\n"
        "  base_url: ${OPENAI_BASE_URL:-http://localhost:11434/v1}\n"
    )
    config = Config.load(path, env={"X_ID": "abc"})
    assert config.platforms[0].integration_id == "abc"
    assert config.llm["base_url"] == "http://localhost:11434/v1"


def test_unresolved_env_is_reported(tmp_path):
    path = tmp_path / "creator.yaml"
    path.write_text(
        "brand: {name: A, audience: B}\n"
        "platforms:\n  - platform: x\n    integration_id: ${MISSING_ID}\n"
    )
    with pytest.raises(ConfigError) as exc:
        Config.load(path, env={})
    assert "unresolved environment variables" in str(exc.value)


def test_disabled_platform_is_skipped(base_config_data, tmp_path):
    base_config_data["platforms"].append(
        {"platform": "linkedin", "integration_id": "i-li", "enabled": False}
    )
    config = Config.load(_write(tmp_path, base_config_data), env={})
    assert [target.platform for target in config.platforms] == ["x"]


def test_project_root_from_config_path(base_config_data, tmp_path):
    config = Config.load(_write(tmp_path, base_config_data), env={})
    assert config.project_root == tmp_path
    assert config.path_for("video") == tmp_path / "video"


def test_missing_brand_is_a_problem(tmp_path):
    path = tmp_path / "creator.yaml"
    path.write_text("platforms:\n  - platform: x\n    integration_id: i\n")
    config = Config.load(path, env={}, validate=False)
    assert any("brand.name" in problem for problem in config.problems())


def _write(tmp_path, data):
    import yaml

    path = tmp_path / "config" / "creator.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return path
