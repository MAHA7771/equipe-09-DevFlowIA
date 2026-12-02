import json
import subprocess
from types import SimpleNamespace

import pytest

from src.agent import agent_loop
from src.agent.tools import fs_tools, test_tools
from src.models import Finding, Task
from src.security.scanners import exposed_secrets, hardcoded_passwords, sqli, xss


def _task(root, **kwargs):
    fields = dict(task_id="T-0099", mode="task", description="make a small change", repo_path=str(root))
    fields.update(kwargs)
    return Task(**fields)


def test_filesystem_limits_and_search_cap(tmp_path):
    long_file = tmp_path / "long.txt"
    long_file.write_text("x" * 25_000, encoding="utf-8")
    for index in range(30):
        (tmp_path / f"match-{index}.txt").write_text("needle\n", encoding="utf-8")
    assert len(fs_tools.read_file(str(tmp_path), "long.txt")) == 20_000
    assert len(fs_tools.search_code(str(tmp_path), "needle")) == 20


def test_filesystem_rejects_absolute_paths(tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    with pytest.raises(ValueError):
        fs_tools.read_file(str(tmp_path), str(outside))


def test_filesystem_rejects_symlink_escape(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret", encoding="utf-8")
    link = root / "link"
    link.mkdir()
    (link / "secret.txt").write_text("secret", encoding="utf-8")
    original_is_symlink = type(link).is_symlink
    monkeypatch.setattr(type(link), "is_symlink",
                        lambda path: path == link or original_is_symlink(path))
    with pytest.raises(ValueError):
        fs_tools.read_file(str(root), "link/secret.txt")


def test_run_tests_enforces_120_second_timeout(tmp_path, monkeypatch):
    def fake_run(*args, **kwargs):
        assert kwargs["timeout"] == 120
        raise subprocess.TimeoutExpired(args[0], 120)
    monkeypatch.setattr(test_tools.subprocess, "run", fake_run)
    result = test_tools.run_tests(str(tmp_path))
    assert result == {"passed": False, "output": "Tests timed out after 120 seconds"}


class SequenceLLM:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.messages = []
        self.tool_sets = []

    def chat(self, messages, tools):
        self.messages.append(messages)
        self.tool_sets.append(tools)
        return next(self.responses)


def _tool(name, arguments, call_id="call"):
    return {"id": call_id, "name": name, "arguments": json.dumps(arguments)}


def test_only_five_tools_and_checkpoint_only_after_file_change(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_COMMAND", "echo tests passed")
    llm = SequenceLLM([
        {"tool_calls": [_tool("list_files", {})]},
        {"tool_calls": [_tool("write_file", {"path": "new.txt", "content": "ok"})]},
        {"content": "done", "tool_calls": []},
    ])
    checkpoints = []
    result = agent_loop.run_agent(_task(tmp_path), checkpoints.append, llm=llm)
    assert result.status == "success" and result.tests.passed
    assert checkpoints == ["iter-2"]
    expected = {"list_files", "read_file", "search_code", "write_file", "run_tests"}
    assert all({tool["function"]["name"] for tool in toolset} == expected for toolset in llm.tool_sets)


def test_feedback_is_injected_and_fix_finding_fields_are_explicit(tmp_path):
    task = _task(tmp_path, feedback="Keep stock nonnegative")
    llm = SequenceLLM([{"content": "done", "tool_calls": []}])
    assert agent_loop.run_agent(task, llm=llm).status == "success"
    assert "Keep stock nonnegative" in str(llm.messages[0])

    finding = Finding(finding_id="F-0003", rule="sql_injection", severity="high", file="api.py",
                      line=17, evidence="query(user_input)", title="SQL injection",
                      recommendation="Use parameters")
    from src.agent.prompts import build_fix_prompt
    prompt = build_fix_prompt(_task(tmp_path, mode="fix"), finding)
    for expected in ("api.py", "17", "query(user_input)", "SQL injection"):
        assert expected in prompt


def test_docs_mode_requires_contract_destination(tmp_path):
    docs_state = {"reads": 0, "destination": "docs/API.md"}
    wrong = agent_loop.execute_tool("write_file", {"path": "README.md", "content": "wrong"},
                                    str(tmp_path), docs_state)
    assert "docs/API.md" in wrong and not (tmp_path / "README.md").exists()
    assert agent_loop.execute_tool("write_file", {"path": "docs/API.md", "content": "api"},
                                   str(tmp_path), docs_state) == "ok"
    assert (tmp_path / "docs" / "API.md").read_text(encoding="utf-8") == "api"


def test_docs_destination_mapping_matches_each_contract_kind():
    assert {kind: agent_loop._docs_destination(kind) for kind in
            ("readme", "api", "architecture", "install")} == {
        "readme": "README.md", "api": "docs/API.md",
        "architecture": "docs/ARCHITECTURE.md", "install": "docs/INSTALL.md",
    }


def test_agent_deadline_and_failure_errors_are_safe(tmp_path, monkeypatch):
    original_monotonic = agent_loop.time.monotonic
    times = iter((0, 301))
    monkeypatch.setattr(agent_loop.time, "monotonic", lambda: next(times))
    deadline = agent_loop.run_agent(_task(tmp_path), llm=SequenceLLM([]))
    assert deadline.status == "failed" and "5-minute" in deadline.error
    monkeypatch.setattr(agent_loop.time, "monotonic", original_monotonic)

    secret = "arbitrary-test-secret-value"
    monkeypatch.setenv("GROQ_API_KEY", secret)
    llm = SequenceLLM([])
    def fail(_messages, _tools):
        raise RuntimeError(f"request failed with {secret}")
    llm.chat = fail
    failed = agent_loop.run_agent(_task(tmp_path), llm=llm)
    assert failed.status == "failed"
    assert secret not in failed.error and "arbi****" in failed.error


def test_scanner_contract_signatures_and_empty_finding_ids(tmp_path):
    for scanner in (sqli, xss, exposed_secrets, hardcoded_passwords):
        findings = scanner.scan(str(tmp_path))
        assert isinstance(findings, list)
        assert all(f.finding_id == "" for f in findings)
