import ast
import io
import re
import tokenize
from pathlib import Path
from src.models import Finding
from src.security.scanners.exposed_secrets import redact_evidence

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


def _without_constant_fstrings(line: str) -> str:
    """Remove f-strings whose interpolations are all literal constants."""
    try:
        tree = ast.parse(line)
    except SyntaxError:
        return line
    spans = []
    encoded = line.encode("utf-8")

    def char_offset(byte_offset):
        return len(encoded[:byte_offset].decode("utf-8", errors="ignore"))

    for node in ast.walk(tree):
        if not isinstance(node, ast.JoinedStr):
            continue
        values = [part for part in node.values if isinstance(part, ast.FormattedValue)]
        if all(isinstance(part.value, ast.Constant) for part in values):
            spans.append((char_offset(node.col_offset), char_offset(node.end_col_offset)))
    for start, end in sorted(spans, reverse=True):
        line = line[:start] + "''" + line[end:]
    return line


def _has_noqa_comment(line: str) -> bool:
    try:
        return any(
            token.type == tokenize.COMMENT and re.search(r"\bnoqa\b", token.string, re.I)
            for token in tokenize.generate_tokens(io.StringIO(line).readline)
        )
    except (tokenize.TokenError, IndentationError):
        return False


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
            if _has_noqa_comment(line):
                continue
            candidate = _without_constant_fstrings(line)
            if any(pattern.search(candidate) for pattern in PATTERNS):
                findings.append(Finding(
                    finding_id="",
                    rule="sql_injection",
                    backlog_task="TASK-40",
                    severity="high",
                    file=str(path.relative_to(root)),
                    line=number,
                    title="Possible SQL query built using string concatenation",
                    evidence=redact_evidence(line.strip()[:300]),
                    recommendation=(
                        "Use parameterized SQL queries instead of "
                        "building SQL statements with user-controlled strings."
                    ),
                    confidence=0.75,
                    source="regex",
                ))

    return findings
