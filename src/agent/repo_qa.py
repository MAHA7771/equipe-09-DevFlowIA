
import json

from src.models import RepoAnswer
from src.agent.llm_client import chat_completion
from src.agent.tools.fs_tools import list_files, read_file


def answer_question(repo_path: str, question: str) -> RepoAnswer:
    """
    Answer a question about the repository using its actual source files.
    """

    files = list_files(repo_path)
    context = []

    for path in files[:40]:
        try:
            content = read_file(repo_path, path)

            context.append({
                "path": path,
                "content": content[:4000],
            })

        except Exception:
            continue

    messages = [
        {
            "role": "system",
            "content": (
                "You are a repository analysis assistant. "
                "Answer only using the supplied code. "
                "Never invent files or functionality. "
                "Return valid JSON with exactly two fields: "
                "'answer' and 'files'. "
                "'answer' must contain your explanation. "
                "'files' must be a list of objects containing "
                "'path' and 'reason'."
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
        result = json.loads(response)

    return RepoAnswer(
        question=question,
        answer=result["answer"],
        files=result.get("files", []),
    )
