
import json
import os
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
from src.security.scanners.exposed_secrets import redact_evidence


MAX_ITERATIONS = 15
MAX_SECONDS = 300
_SECRET_ENV_NAMES = ("GROQ_API_KEY", "GITHUB_TOKEN", "SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "JIRA_API_TOKEN")


def _safe_text(text: str) -> str:
    text = redact_evidence(text)
    for name in _SECRET_ENV_NAMES:
        secret = os.environ.get(name, "")
        if len(secret) >= 8:
            text = text.replace(secret, secret[:4] + "****")
    return text


def _safe_error(error: Exception) -> str:
    return _safe_text(str(error))


def _docs_destination(kind: str) -> str:
    return {
        "readme": "README.md",
        "api": "docs/API.md",
        "architecture": "docs/ARCHITECTURE.md",
        "install": "docs/INSTALL.md",
    }.get(kind, "README.md")


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": (
                "List repository files. For documentation, inspect only relevant "
                 "source files, configuration files, and existing documentation. "
                 "Do not inspect virtual environments, dependencies, caches, or build files."
            ),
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
    "properties": {
        "confirm": {
            "type": "boolean",
            "description": "Set to true to run the repository tests."
        }
    },
    "required": ["confirm"],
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



def execute_tool(name, arguments, repo_path, docs_state=None):
    if name == "list_files":
        files = list_files(repo_path, arguments.get("subdir", "."))

        if docs_state is not None:
            return files[:30]

        return files

    if name == "read_file":
        if docs_state is not None:
            if docs_state["reads"] >= 5:
                return "Documentation limit reached: maximum 5 files."

            docs_state["reads"] += 1
            return read_file(repo_path, arguments["path"])[:2500]

        return read_file(repo_path, arguments["path"])

    if name == "search_code":
        return search_code(repo_path, arguments["query"])

    if name == "write_file":
        if docs_state is not None and arguments["path"].replace("\\", "/") != docs_state["destination"]:
            return f"Documentation must be written to {docs_state['destination']}."
        return write_file(
            repo_path,
            arguments["path"],
            arguments["content"],
        )

    if name == "run_tests":
        return run_tests(repo_path)

    raise ValueError(f"Unknown tool: {name}")



def run_agent(task, on_checkpoint=None, llm=None) -> AgentResult:
    started = time.monotonic()
    iterations = 0
    changed_files = set()
    explanation = None
    docs_state = ({"reads": 0, "destination": _docs_destination(task.params.get("kind", "readme"))}
                  if task.mode == "docs" else None)
    docs_completed = False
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
        try:
            finding = get_finding(task.params["finding_id"])
        except Exception as error:
            return AgentResult(
                task_id=task.task_id, status="failed", summary="", explanation=None,
                files_changed=[], tests={"ran": False, "passed": False, "output": ""},
                error=_safe_error(error), iterations=0,
            )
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

            if llm is None:
                response = chat_completion(messages, tools=TOOLS)
                message = response.choices[0].message
                content = message.content or ""
                tool_calls = message.tool_calls or []
            else:
                response = llm.chat(messages, TOOLS)
                content = response.get("content") or ""
                tool_calls = response.get("tool_calls") or []
            if time.monotonic() - started >= MAX_SECONDS:
                raise TimeoutError("Agent exceeded the 5-minute limit")
            iterations += 1

            assistant_message = {
                "role": "assistant",
                "content": content,
            }

            if tool_calls:
                assistant_message["tool_calls"] = [
                    call.model_dump() if hasattr(call, "model_dump") else {
                        "id": call["id"],
                        "type": "function",
                        "function": {
                            "name": call["name"],
                            "arguments": call.get("arguments", "{}"),
                        },
                    }
                    for call in tool_calls
                ]

            messages.append(assistant_message)

            if not tool_calls:
                summary = content or "Task completed."
                break

            for call in tool_calls:
                if hasattr(call, "function"):
                    name = call.function.name
                    arguments_text = call.function.arguments or "{}"
                    call_id = call.id
                else:
                    name = call["name"]
                    arguments_text = call.get("arguments", "{}")
                    call_id = call["id"]
                arguments = json.loads(arguments_text)

                try:
                    result = execute_tool(
                            name,
                           arguments,
                           repo_path,
                           docs_state,
                        )
                    if time.monotonic() - started >= MAX_SECONDS:
                        raise TimeoutError("Agent exceeded the 5-minute limit")
                    if task.mode == "docs" and name == "write_file":
                        if (result == "ok" and
                                arguments["path"].replace("\\", "/") == docs_state["destination"]):
                            docs_completed = True
                            summary = (
                                f"Documentation generated successfully: "
                                 f"{arguments['path']}"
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
                    "tool_call_id": call_id,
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
            if docs_completed:
                break

        else:
            raise RuntimeError("Maximum of 15 iterations reached")

        if not tests["ran"] and changed_files:
            result = run_tests(repo_path)

            tests = {
                "ran": True,
                "passed": result["passed"],
                "output": result["output"],
            }

        if time.monotonic() - started >= MAX_SECONDS:
            raise TimeoutError("Agent exceeded the 5-minute limit")

        return AgentResult(
            task_id=task.task_id,
            status="success",
            summary=_safe_text(summary),
            explanation=_safe_text(summary) if task.mode == "fix" else None,
            files_changed=sorted(changed_files),
            tests={**tests, "output": _safe_text(tests.get("output", ""))},
            error=None,
            iterations=iterations,
        )

    except Exception as error:
        return AgentResult(
            task_id=task.task_id,
            status="failed",
            summary=_safe_text(summary),
            explanation=explanation,
            files_changed=sorted(changed_files),
            tests={**tests, "output": _safe_text(tests.get("output", ""))},
            error=_safe_error(error),
            iterations=iterations,
        )
