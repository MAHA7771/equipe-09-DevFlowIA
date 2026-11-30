
import json
import time
import hashlib
from pathlib import Path

from src.task_store import get_finding
from src.models import AgentResult
from src.agent.llm_client import chat_completion
from src.agent.prompts import (
    SYSTEM_PROMPT,
    build_user_prompt,
    build_fix_prompt,
)

from src.agent.tools.fs_tools import (
    list_files,
    read_file,
    search_code,
    write_file,
)
from src.agent.tools.test_tools import run_tests


MAX_ITERATIONS = 15
MAX_SECONDS = 300


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List repository files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "subdir": {"type": "string"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a repository file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": "Search for text in repository files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write a complete repository file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_tests",
            "description": "Run repository tests.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
]


def file_snapshot(repo_path):
    snapshot = {}
    root = Path(repo_path).resolve()

    ignored = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
    }

    for path in root.rglob("*"):
        if not path.is_file():
            continue

        if any(part in ignored for part in path.parts):
            continue

        try:
            relative = str(path.relative_to(root))
            snapshot[relative] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
        except OSError:
            continue

    return snapshot


def execute_tool(name, arguments, repo_path):
    if name == "list_files":
        return list_files(repo_path, arguments.get("subdir", "."))

    if name == "read_file":
        return read_file(repo_path, arguments["path"])

    if name == "search_code":
        return search_code(repo_path, arguments["query"])

    if name == "write_file":
        return write_file(
            repo_path,
            arguments["path"],
            arguments["content"],
        )

    if name == "run_tests":
        return run_tests(repo_path)

    raise ValueError(f"Unknown tool: {name}")


def run_agent(task, on_checkpoint=None):
    started = time.monotonic()
    iterations = 0
    changed_files = set()
    explanation = None

    repo_path = str(Path(task.repo_path).resolve())

    if not Path(repo_path).is_dir():
        return AgentResult(
            task_id=task.task_id,
            status="failed",
            summary="Repository not found",
            explanation=None,
            files_changed=[],
            tests={"ran": False, "passed": False, "output": ""},
            error=f"Repository does not exist: {repo_path}",
            iterations=0,
        )

    # Build the correct prompt according to the task mode.
    if task.mode == "fix":
        finding = get_finding(task.params["finding_id"])
        user_prompt = build_fix_prompt(task, finding)
    else:
        user_prompt = build_user_prompt(task)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    if task.feedback:
        messages.append({
            "role": "user",
            "content": (
                "The previous result was rejected. "
                "Correct your work according to this feedback: "
                + task.feedback
            ),
        })

    tests = {
        "ran": False,
        "passed": False,
        "output": "Tests have not been run.",
    }

    summary = ""

    try:
        while iterations < MAX_ITERATIONS:
            if time.monotonic() - started >= MAX_SECONDS:
                raise TimeoutError(
                    "Agent exceeded the 5-minute limit"
                )

            before = file_snapshot(repo_path)

            response = chat_completion(messages, tools=TOOLS)
            message = response.choices[0].message
            iterations += 1

            assistant_message = {
                "role": "assistant",
                "content": message.content or "",
            }

            if message.tool_calls:
                assistant_message["tool_calls"] = [
                    call.model_dump()
                    for call in message.tool_calls
                ]

            messages.append(assistant_message)

            if not message.tool_calls:
                summary = message.content or "Task completed."
                break

            for call in message.tool_calls:
                name = call.function.name
                arguments = json.loads(
                    call.function.arguments or "{}"
                )

                try:
                    result = execute_tool(
                        name,
                        arguments,
                        repo_path,
                    )

                    if name == "run_tests":
                        tests = {
                            "ran": True,
                            "passed": result["passed"],
                            "output": result["output"],
                        }

                    output = json.dumps(
                        result,
                        ensure_ascii=False,
                        default=str,
                    )

                except Exception as error:
                    output = json.dumps({
                        "error": str(error)
                    })

                messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": output,
                })

            after = file_snapshot(repo_path)

            changed = [
                path
                for path, digest in after.items()
                if before.get(path) != digest
            ]

            changed.extend(
                path
                for path in before
                if path not in after
            )

            if changed:
                changed_files.update(changed)

                if on_checkpoint:
                    on_checkpoint(f"iter-{iterations}")

        else:
            raise RuntimeError(
                "Maximum of 15 iterations reached"
            )

        if not tests["ran"] and changed_files:
            result = run_tests(repo_path)

            tests = {
                "ran": True,
                "passed": result["passed"],
                "output": result["output"],
            }

        return AgentResult(
            task_id=task.task_id,
            status="success",
            summary=summary,
            explanation=summary if task.mode == "fix" else None,
            files_changed=sorted(changed_files),
            tests=tests,
            error=None,
            iterations=iterations,
        )

    except Exception as error:
        return AgentResult(
            task_id=task.task_id,
            status="failed",
            summary=summary,
            explanation=explanation,
            files_changed=sorted(changed_files),
            tests=tests,
            error=str(error),
            iterations=iterations,
        )
