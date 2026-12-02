import re
from pathlib import Path
from src.models import Finding

PATTERNS = [
    re.compile(
        r"""(?i)(api[_-]?key|access[_-]?token|secret|password)"""
        r"""\s*[:=]\s*["']([^"']{12,})["']"""
    ),
    re.compile(r"""(?i)gh[pousr]_[A-Za-z0-9]{20,}"""),
    re.compile(r"""(?i)xox[baprs]-[A-Za-z0-9-]{10,}"""),
    re.compile(r"""(?i)\bgsk_[A-Za-z0-9]{20,}\b"""),
]

IGNORED = {
    ".git", ".venv", "venv", "node_modules",
    "__pycache__", "dist", "build"
}

SAFE_VALUES = {
    "your_api_key",
    "replace_me",
    "changeme",
    "example",
    "test",
    "none",
}

PLACEHOLDER_VALUES = {
    "your-key-here", "your_api_key_here", "your-secret-here", "sk-xxxx",
    "sk-your-key-here", "replace-with-your-key", "your-token-here",
}

TOKEN_PATTERN = re.compile(
    r"(?i)\b(?:gh[pousr]_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|"
    r"gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{12,})\b"
)
ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|secret|password)\s*([:=])\s*"
    r"(['\"])([^'\"]{8,})(['\"])?"
)


def mask_secret(value: str) -> str:
    return value[:4] + "****"


def redact_evidence(text: str) -> str:
    """Mask token-shaped values and secret assignments in source snippets."""
    text = TOKEN_PATTERN.sub(lambda match: mask_secret(match.group(0)), text)
    return ASSIGNMENT_PATTERN.sub(
        lambda match: f"{match.group(1)}{match.group(2)}{match.group(3)}"
                   f"{mask_secret(match.group(4))}{match.group(5) or match.group(3)}",
        text,
    )


def _is_placeholder(value: str, path: Path) -> bool:
    normalized = value.strip().lower()
    if normalized in SAFE_VALUES or normalized in PLACEHOLDER_VALUES:
        return True
    if "<" in normalized and ">" in normalized:
        return True
    if path.name.lower().startswith(".env.example"):
        return True
    if path.name.lower().startswith("readme") or any(
        part.lower() == "docs" for part in path.parts
    ):
        return True
    return False


def scan(repo_path: str) -> list[Finding]:
    findings = []
    root = Path(repo_path).resolve()

    for path in root.rglob("*"):
        if not path.is_file():
            continue

        if any(part in IGNORED for part in path.parts):
            continue

        if path.suffix.lower() in {
            ".png", ".jpg", ".jpeg", ".gif", ".pdf",
            ".pyc", ".lock"
        }:
            continue

        try:
            lines = path.read_text(
                encoding="utf-8", errors="ignore"
            ).splitlines()
        except (OSError, UnicodeError):
            continue

        for number, line in enumerate(lines, start=1):
            for pattern in PATTERNS:
                for match in pattern.finditer(line):
                    value = (
                        match.group(2)
                        if match.lastindex and match.lastindex >= 2
                        else match.group(0)
                    )

                    if _is_placeholder(value, path):
                        continue

                    findings.append(Finding(
                        finding_id="",
                        rule="exposed_secret",
                        backlog_task="TASK-42",
                        severity="critical",
                        file=str(path.relative_to(root)),
                        line=number,
                        title="Potential exposed secret",
                        evidence=mask_secret(value),
                        recommendation=(
                            "Remove the secret from source code, rotate it, "
                            "and load it from environment variables."
                        ),
                        confidence=0.85,
                        source="regex",
                    ))

    return findings
