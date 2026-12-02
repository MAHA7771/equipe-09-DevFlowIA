from pathlib import Path
from pathlib import PureWindowsPath

MAX_FILE_SIZE = 20_000
MAX_RESULTS = 20


def _safe_path(repo_path: str, path: str = ".") -> Path:
    root = Path(repo_path).resolve()
    requested = Path(path)
    if requested.is_absolute() or PureWindowsPath(path).is_absolute():
        raise ValueError("Absolute paths are not allowed")

    unresolved = root / requested
    current = root
    for part in requested.parts:
        if part in {"", "."}:
            continue
        current = current / part
        if current.is_symlink():
            raise ValueError("Symbolic links are not allowed")

    target = unresolved.resolve()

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

    root = Path(repo_path).resolve()
    files = []
    for file in directory.rglob("*"):
        if not file.is_file():
            continue
        relative = file.relative_to(root)
        try:
            _safe_path(repo_path, relative.as_posix())
        except ValueError:
            continue
        if any(part in ignored for part in relative.parts):
            continue
        if file.name.lower().startswith(".env"):
            continue
        if file.suffix.lower() in {".db", ".sqlite", ".sqlite3", ".pyc"}:
            continue
        files.append(relative.as_posix())
    return files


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
