import json
from pathlib import Path

from src.models import RepoAnswer
from src.agent.llm_client import chat_completion
from src.agent.tools.fs_tools import list_files, read_file


MAX_CONTEXT_FILES = 8
MAX_CONTENT_LENGTH = 2000

# Files and directories that must never be sent to the LLM.
IGNORED_NAMES = {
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

SENSITIVE_NAMES = {
    "credentials",
    "secrets",
    "id_rsa",
    "id_ed25519",
}

ALLOWED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx",
    ".json", ".md", ".toml", ".yaml", ".yml",
    ".txt",
}


def is_safe_file(path: str) -> bool:
    file = Path(path)
    name = file.name.lower()

    if any(part.lower() in IGNORED_NAMES for part in file.parts):
        return False

    if name.startswith(".env"):
        return False

    if name in SENSITIVE_NAMES:
        return False

    if any(secret in name for secret in SENSITIVE_NAMES):
        return False

    if file.suffix.lower() not in ALLOWED_EXTENSIONS:
        return False

    if name in {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}:
        return False

    return True


def prioritize_files(files: list[str]) -> list[str]:
    def priority(path: str):
        if path.startswith("src/agent/"):
            return (0, path)

        if path.startswith("src/"):
            return (1, path)

        if Path(path).name.lower().startswith("readme"):
            return (2, path)

        return (3, path)

    return sorted(files, key=priority)


def answer_question(repo_path: str, question: str) -> RepoAnswer:
    """
    Answer questions using relevant, non-sensitive repository files.
    """

    files = [
        path
        for path in list_files(repo_path)
        if is_safe_file(path)
    ]

    files = prioritize_files(files)[:MAX_CONTEXT_FILES]

    context = []

    for path in files:
        try:
            content = read_file(repo_path, path)

            context.append({
                "path": path,
                "content": content[:MAX_CONTENT_LENGTH],
            })

        except Exception:
            continue

    if not context:
        raise ValueError("No safe repository source files were found.")

    messages = [
        {
            "role": "system",
            "content": (
                "You are a repository analysis assistant. "
                "Answer strictly using the supplied repository files. "
                "Do not invent files, functions, or functionality. "
                "If the supplied files do not contain enough information, "
                "clearly say what cannot be determined. "
                "Return valid JSON with exactly two fields: "
                "'answer' and 'files'. "
                "'answer' must contain your explanation. "
                "'files' must be a list of objects containing "
                "'path' and 'reason'. "
                "Only mention files supplied in the context."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Repository files:\n"
                f"{json.dumps(context, ensure_ascii=False)}\n\n"
                f"Question: {question}\n\n"
                "Return only valid JSON."
            ),
        },
    ]

    response = chat_completion(messages)

    if isinstance(response, dict):
        result = response
    else:
        content = response.choices[0].message.content

        if not content:
            raise ValueError("Groq returned an empty response.")

        result = json.loads(content)

    return RepoAnswer(
        question=question,
        answer=result["answer"],
        files=result.get("files", []),
    )
