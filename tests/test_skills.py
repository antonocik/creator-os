from __future__ import annotations

from creator_os.adapters.skills import SkillLibrary, parse_skill


def make_skill(root, relative, name, description, body):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n")
    return path


def test_scan_finds_nested_and_root_skills(tmp_path):
    make_skill(tmp_path / "marketingskills", "skills/copywriting/SKILL.md", "copywriting", "Write copy", "Copy body")
    make_skill(tmp_path / "humanizer", "SKILL.md", "humanizer", "Remove tells", "Human body")

    library = SkillLibrary([tmp_path / "marketingskills", tmp_path / "humanizer"])
    skills = library.scan()
    assert set(skills) == {"copywriting", "humanizer"}
    assert skills["copywriting"].description == "Write copy"
    assert library.missing(["copywriting", "video"]) == ["video"]


def test_parse_skill_without_frontmatter_uses_directory_name(tmp_path):
    path = tmp_path / "some-skill" / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("Just a body")
    doc = parse_skill(path)
    assert doc.name == "some-skill"
    assert doc.body == "Just a body"


def test_prompt_assembles_selected_skills_and_task(tmp_path):
    make_skill(tmp_path, "skills/copywriting/SKILL.md", "copywriting", "Write copy", "COPY RULES")
    library = SkillLibrary([tmp_path])
    prompt = library.prompt(["copywriting"], "TASK HERE")
    assert "## Skill: copywriting" in prompt
    assert "COPY RULES" in prompt
    assert prompt.rstrip().endswith("TASK HERE")


def test_prompt_truncates_to_the_budget(tmp_path):
    make_skill(tmp_path, "skills/big/SKILL.md", "big", "Big", "x" * 5000)
    prompt = SkillLibrary([tmp_path]).prompt(["big"], "task", max_chars=2000)
    assert "[skill truncated to fit context budget]" in prompt


def test_missing_skills_return_the_task_unchanged(tmp_path):
    assert SkillLibrary([tmp_path]).prompt(["nope"], "only task") == "only task"
