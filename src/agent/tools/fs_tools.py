from pathlib import Path

MAX_FILE_SIZE = 5_000
MAX_RESULTS = 20


def _safe_path(repo_path: str, path: str = ".") -> Path:
    root = Path(repo_path).resolve()
    target = (root / path).resolve()

    if target != root and root not in target.parents:
        raise ValueError("Path outside repository is not allowed")

    return target


def list_files(repo_path: str, subdir: str = ".") -> list[str]:
    directory = _safe_path(repo_path, subdir)

    if not directory.is_dir():
        return []

    ignored = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "dist",
    "build",
    "coverage",
}

    return [
        file.relative_to(Path(repo_path).resolve()).as_posix()
        for file in directory.rglob("*")
        if file.is_file()
        and not any(part in ignored for part in file.relative_to(Path(repo_path).resolve()).parts)
and not file.name.lower().startswith(".env")
and file.suffix.lower() not in {".db", ".sqlite", ".sqlite3", ".pyc"}
    ]


def read_file(repo_path: str, path: str) -> str:
    file_path = _safe_path(repo_path, path)

    if not file_path.is_file():
        raise FileNotFoundError(path)

    return file_path.read_text(encoding="utf-8")[:MAX_FILE_SIZE]


def search_code(repo_path: str, query: str) -> list[dict]:
    results = []
    root = Path(repo_path).resolve()

    for relative_path in list_files(repo_path):
        file_path = _safe_path(repo_path, relative_path)

        try:
            lines = file_path.read_text(
                encoding="utf-8", errors="ignore"
            ).splitlines()
        except OSError:
            continue

        for number, line in enumerate(lines, start=1):
            if query.lower() in line.lower():
                results.append({
                    "path": relative_path,
                    "line": number,
                    "text": line.strip()
                })

                if len(results) >= MAX_RESULTS:
                    return results

    return results


def write_file(repo_path: str, path: str, content: str) -> str:
    try:
        file_path = _safe_path(repo_path, path)
    except ValueError as error:
        return f"erreur: {error}"
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")
    return "ok"
