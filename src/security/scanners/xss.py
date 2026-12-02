import re
from pathlib import Path
from src.models import Finding
from src.security.scanners.exposed_secrets import redact_evidence

PATTERNS = [
    re.compile(r"dangerouslySetInnerHTML", re.I),
    re.compile(r"innerHTML\s*=", re.I),
    re.compile(r"document\.write\s*\(", re.I),
    re.compile(r"v-html\s*=", re.I),
]

IGNORED = {
    ".git", ".venv", "venv", "node_modules",
    "__pycache__", "dist", "build"
}

EXTENSIONS = {
    ".js", ".jsx", ".ts", ".tsx", ".html", ".vue"
}


def scan(repo_path: str) -> list[Finding]:
    findings = []
    root = Path(repo_path).resolve()

    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            continue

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
                    rule="xss",
                    backlog_task="TASK-41",
                    severity="high",
                    file=str(path.relative_to(root)),
                    line=number,
                    title="Potential unsafe HTML rendering",
                    evidence=redact_evidence(line.strip()[:300]),
                    recommendation=(
                        "Avoid inserting untrusted content as HTML. "
                        "Use safe text rendering or sanitize the content."
                    ),
                    confidence=0.8,
                    source="regex",
                ))

    return findings
