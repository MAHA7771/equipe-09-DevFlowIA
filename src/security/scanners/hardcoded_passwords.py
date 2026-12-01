import re
from pathlib import Path
from src.models import Finding

PATTERN = re.compile(
    r"""(?i)\b(password|passwd|pwd)\b\s*[:=]\s*["']([^"']+)["']"""
)

IGNORED = {
    ".git", ".venv", "venv", "node_modules",
    "__pycache__", "dist", "build"
}

SAFE_VALUES = {
    "", "none", "null", "your_password",
    "change_me", "changeme", "example"
}


def scan(repo_path: str) -> list[Finding]:
    findings = []
    root = Path(repo_path).resolve()

    for path in root.rglob("*"):
        if not path.is_file():
            continue

        if any(part in IGNORED for part in path.parts):
            continue

        if path.suffix.lower() not in {
            ".py", ".js", ".jsx", ".ts", ".tsx",
            ".json", ".yaml", ".yml", ".ini", ".cfg"
        }:
            continue

        try:
            lines = path.read_text(
                encoding="utf-8", errors="ignore"
            ).splitlines()
        except OSError:
            continue

        for number, line in enumerate(lines, start=1):
            match = PATTERN.search(line)

            if not match:
                continue

            value = match.group(2)

            if value.lower() in SAFE_VALUES:
                continue

            findings.append(Finding(
                finding_id="",
                rule="hardcoded_password",
                backlog_task="TASK-43",
                severity="high",
                file=str(path.relative_to(root)),
                line=number,
                title="Hardcoded password detected",
                evidence=match.group(1) + " = " + value[:4] + "****",
                recommendation=(
                    "Move the password to an environment variable "
                    "or a secrets manager."
                ),
                confidence=0.9,
                source="regex",
            ))

    return findings