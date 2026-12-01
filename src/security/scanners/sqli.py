import re
from pathlib import Path
from src.models import Finding

PATTERNS = [
    re.compile(r"""execute\s*\(\s*f["']""", re.I),
    re.compile(r"""execute\s*\([^)]*\s*\+\s*[a-zA-Z_]""", re.I),
    re.compile(r"""SELECT\s+.+\s+WHERE\s+.+["']\s*\+""", re.I),
    re.compile(r"""query\s*\(\s*f["']""", re.I),
]

IGNORED = {
    ".git", ".venv", "venv", "node_modules",
    "__pycache__", "dist", "build"
}


def scan(repo_path: str) -> list[Finding]:
    findings = []
    root = Path(repo_path).resolve()

    for path in root.rglob("*.py"):
        if any(part in IGNORED for part in path.parts):
            continue

        try:
            lines = path.read_text(
                encoding="utf-8", errors="ignore"
            ).splitlines()
        except OSError:
            continue

        for number, line in enumerate(lines, start=1):
            if any(pattern.search(line) for pattern in PATTERNS):
                findings.append(Finding(
                    finding_id="",
                    rule="sql_injection",
                    backlog_task="TASK-40",
                    severity="high",
                    file=str(path.relative_to(root)),
                    line=number,
                    title="Possible SQL query built using string concatenation",
                    evidence=line.strip()[:300],
                    recommendation=(
                        "Use parameterized SQL queries instead of "
                        "building SQL statements with user-controlled strings."
                    ),
                    confidence=0.75,
                    source="regex",
                ))

    return findings