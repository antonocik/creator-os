from __future__ import annotations

from creator_os.humanize import audit, rule_based_rewrite


def test_audit_flags_the_strong_tells():
    text = (
        "It's not just a faster agent, it's a different way to work.\n\n"
        "That is the real win.\n\n"
        "**Speed**: 23 PRs merged in four weeks.\n\n"
        "Let that sink in."
    )
    rules = {finding.rule for finding in audit(text)}
    assert "not-x-but-y" in rules
    assert "one-line-closer" in rules
    assert "bold-label" in rules


def test_audit_flags_chatbot_residue_and_banned_words():
    text = "Certainly! Here is the plan. This will unlock growth."
    rules = {finding.rule for finding in audit(text, banned=["unlock"])}
    assert "chatbot-residue" in rules
    assert "banned-word" in rules


def test_audit_flags_dash_density():
    text = "One thing — and another — and a third — and more — here — there."
    assert any(finding.rule == "dash-density" for finding in audit(text))


def test_clean_text_has_no_findings():
    text = "I merged 23 of 27 pull requests in four weeks. The build broke twice, both times on the same import."
    assert audit(text) == []


def test_rule_based_rewrite_keeps_facts_and_drops_wrappers():
    text = (
        "Certainly! It's not just a tool, it's a workflow.\n\n"
        "23 of 27 PRs merged in four weeks.\n\n"
        "That is the real win.\n\n"
        "This will unlock growth."
    )
    rewritten = rule_based_rewrite(text, banned=["unlock"])
    assert "23 of 27 PRs merged in four weeks." in rewritten
    assert "Certainly" not in rewritten
    assert "That is the real win" not in rewritten
    assert "unlock" not in rewritten.lower()
    assert "—" not in rewritten
