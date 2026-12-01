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


def mask_secret(value: str) -> str:
    return value[:4] + "****"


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

                    if value.lower() in SAFE_VALUES:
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
