from __future__ import annotations


class CreatorError(RuntimeError):
    """Base class for recoverable pipeline failures."""


class ToolUnavailable(CreatorError):
    """A required external tool or skill is not installed."""


class CommandError(CreatorError):
    def __init__(self, argv: list[str], returncode: int | None, stderr: str = "", message: str = ""):
        self.argv = argv
        self.returncode = returncode
        self.stderr = stderr.strip()
        detail = message or self.stderr.splitlines()[-1] if self.stderr else message
        super().__init__(f"{' '.join(argv[:3])} failed ({returncode}): {detail}")


class LLMError(CreatorError):
    pass


class PublishError(CreatorError):
    pass
