from __future__ import annotations

import re
from dataclasses import dataclass

_CHATBOT = re.compile(
    r"(?im)^\s*(?:as an ai|sebagai ai|i hope this helps|semoga membantu|certainly|tentu saja|"
    r"great question|pertanyaan bagus)\b[^\n]*"
)
_CLOSERS = re.compile(
    r"(?im)^\s*(?:that is the real win|that'?s the real win|let that sink in|read that again|"
    r"that distinction matters|it'?s a game.?changer|intinya,?[^\n]{0,60}|pada akhirnya,?[^\n]{0,60})\.?\s*$"
)
_CONTRAST = re.compile(
    r"(?i)\b(?:it'?s|it is|this is|that is)\s+(?:not\s+just|not\s+only|not\s+merely)\s+"
    r"[^.!?\n]{1,120}?(?:\bbut\b|[,;]\s*(?:it'?s|it is|they'?re|they are))\s*"
    r"([^.!?\n]{1,120}?)(?=[.!?\n]|$)"
)
_ID_CONTRAST = re.compile(
    r"(?i)\bbukan\s+(?:sekadar|hanya)\s+[^.!?\n]{1,120}?[,;]?\s*(?:tapi|melainkan)\s+"
    r"([^.!?\n]{1,120}?)(?=[.!?\n]|$)"
)
_NOT_X_IT_IS_Y = re.compile(r"(?i)\b(it'?s|it is|this is)\s+not\s+[^.!?\n]{0,80}[.!?]\s*(it'?s|it is|this is)\s+")
_BOLD_LABEL = re.compile(r"(?m)^\s*\*\*[^*\n]{1,40}\*\*\s*:")
_EM_DASH = re.compile(r"[—–]")
_ALL_CAPS = re.compile(r"\b[A-Z]{4,}\b")


@dataclass(frozen=True)
class Finding:
    rule: str
    message: str
    excerpt: str
    severity: str = "medium"

    def to_dict(self) -> dict[str, str]:
        return {"rule": self.rule, "message": self.message, "excerpt": self.excerpt, "severity": self.severity}


def _excerpt(text: str, match: re.Match[str] | None = None) -> str:
    if match is None:
        return text[:120]
    start, end = match.span()
    return text[max(0, start - 30) : min(len(text), end + 30)].replace("\n", " ")


def audit(text: str, *, banned: list[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    for match in _CHATBOT.finditer(text):
        findings.append(Finding("chatbot-residue", "chat wrapper left in the text", _excerpt(text, match), "high"))
    for match in _CLOSERS.finditer(text):
        findings.append(Finding("one-line-closer", "closer restates instead of adding a fact", _excerpt(text, match), "high"))
    for match in _CONTRAST.finditer(text):
        findings.append(Finding("not-x-but-y", "negative half adds weight, not a claim", _excerpt(text, match), "high"))
    for match in _ID_CONTRAST.finditer(text):
        findings.append(Finding("not-x-but-y", "negative half adds weight, not a claim", _excerpt(text, match), "high"))
    for match in _NOT_X_IT_IS_Y.finditer(text):
        findings.append(Finding("not-x-it-is-y", "contrast split across sentences", _excerpt(text, match), "high"))
    for match in _BOLD_LABEL.finditer(text):
        findings.append(Finding("bold-label", "bold label formatting by rule", _excerpt(text, match), "medium"))
    for match in _ALL_CAPS.finditer(text):
        findings.append(Finding("shouting", "all-caps word used for emphasis", _excerpt(text, match), "low"))
    words = max(1, len(text.split()))
    dashes = len(_EM_DASH.findall(text))
    if dashes and dashes / words > 0.01:
        findings.append(Finding("dash-density", f"{dashes} dashes in {words} words", text[:120], "medium"))
    for word in banned or []:
        if word and re.search(rf"(?i)\b{re.escape(word)}\b", text):
            findings.append(Finding("banned-word", f"banned word: {word}", word, "medium"))
    return findings


def _keep_positive(match: re.Match[str]) -> str:
    tail = (match.group(1) or "").strip()
    return tail[:1].upper() + tail[1:] if tail else ""


def rule_based_rewrite(text: str, *, banned: list[str] | None = None) -> str:
    """Safety net when no LLM is configured. Drops wrappers and filler, keeps the positive claim."""
    cleaned = _CHATBOT.sub("", text)
    cleaned = _CLOSERS.sub("", cleaned)
    cleaned = _BOLD_LABEL.sub("", cleaned)
    cleaned = _CONTRAST.sub(_keep_positive, cleaned)
    cleaned = _ID_CONTRAST.sub(_keep_positive, cleaned)
    cleaned = _EM_DASH.sub(",", cleaned)
    for word in banned or []:
        if word:
            cleaned = re.sub(rf"(?im)^[^\n.!?]*\b{re.escape(word)}\b[^\n.!?]*[.!?]?[ \t]*\n?", "", cleaned)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.splitlines()]
    text_out = "\n".join(line for line in lines if line)
    text_out = re.sub(r"\n{3,}", "\n\n", text_out).strip()
    return re.sub(r"\s+([,.!?])", r"\1", text_out)
