import json
from types import SimpleNamespace

import pytest

from src import pipeline, review, task_store
from src.agent import agent_loop, repo_qa
from src.models import (Checkpoint, DiffReport, FileDiff, Finding, SecurityReport,
                        Score, SlackInfo, Task)


class FakeSlack:
    def __init__(self):
        self.messages = []

    def chat_postMessage(self, **kwargs):
        self.messages.append(kwargs)


@pytest.fixture
def p1p3(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.setenv("TASK_DB_PATH", str(tmp_path / "agent-test.db"))
    repo = tmp_path / "repository"
    repo.mkdir()
    monkeypatch.setenv("WORKSPACE_DIR", str(repo))
    monkeypatch.setenv("BASE_BRANCH", "main")
    monkeypatch.setenv("TEST_COMMAND", "echo 1 passed")

    monkeypatch.setattr(pipeline.jira_client, "create_issue", lambda _task: "TEST-1")
    monkeypatch.setattr(pipeline.jira_client, "transition", lambda *_args: None)
    comments, labels = [], []
    monkeypatch.setattr(pipeline.jira_client, "add_comment", lambda _key, text: comments.append(text))
    monkeypatch.setattr(pipeline.jira_client, "add_label", lambda _key, label: labels.append(label))
    monkeypatch.setattr(pipeline.git_ops, "prepare_branch", lambda *_args: None)
    monkeypatch.setattr(pipeline.git_ops, "run_git", lambda *_args, **_kwargs: "")
    monkeypatch.setattr(pipeline.git_ops, "get_diff", lambda _repo, task_id: DiffReport(
        task_id=task_id, files=[FileDiff(path="fixed.py", additions=1, deletions=1)],
        diff_text="diff -- fixed.py"))

    checkpoints, restored = [], []
    cp = Checkpoint(checkpoint_id="T-0001/001", task_id="T-0001", label="start",
                    ref="refs/agent/checkpoints/T-0001/001", commit="deadbee",
                    files_changed=0, created_at="now")
    monkeypatch.setattr(pipeline.checkpoints, "create_checkpoint",
                        lambda _repo, task_id, label: checkpoints.append(label) or cp)
    monkeypatch.setattr(pipeline.checkpoints, "list_checkpoints", lambda *_args: [cp])
    monkeypatch.setattr(pipeline.checkpoints, "restore_checkpoint",
                        lambda _repo, checkpoint_id: restored.append(checkpoint_id))
    messages = []
    monkeypatch.setattr(pipeline, "_say", lambda _task, text: messages.append(text))
    monkeypatch.setattr(pipeline, "_say_audit", lambda *_args: None)

    slack = FakeSlack()
    monkeypatch.setattr(review, "_client", slack)
    return SimpleNamespace(repo=repo, comments=comments, labels=labels, checkpoints=checkpoints,
                           restored=restored, messages=messages, slack=slack)


def _create_task(mode, description, params=None):
    return task_store.create_task(
        mode, description, params or {}, SlackInfo(channel_id="C-test", thread_ts="1.0", user_id="U-test"))


def _groq_response(content="", tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_p1_imports_real_p2_modules_and_audit_report_is_scoreable(p1p3):
    assert pipeline.STUBS_IN_USE == []
    (p1p3.repo / "products.py").write_text(
        'def search(name):\n    cursor.execute("SELECT * FROM products WHERE name = \'" + name)\n',
        encoding="utf-8")
    (p1p3.repo / "Products.jsx").write_text(
        '<div dangerouslySetInnerHTML={{__html: value}} />\n', encoding="utf-8")

    task = _create_task("audit", "audit repository")
    pipeline.start_task(task)

    assert task_store.get_status(task.task_id) == task_store.COMPLETED
    with task_store._connect() as conn:
        row = conn.execute("SELECT json FROM reports WHERE task_id = ?", (task.task_id,)).fetchone()
    report_data = json.loads(row["json"])
    report = SecurityReport(**report_data)
    assert isinstance(report.score, Score)
    assert any(f.rule == "sql_injection" and f.file == "products.py" for f in report.findings)
    assert any(f.rule == "xss" and f.file == "Products.jsx" for f in report.findings)


def test_p2_fix_result_is_accepted_by_review_and_failed_result_triggers_p1(p1p3, monkeypatch):
    initial = Finding(finding_id="F-0001", rule="sql_injection", severity="high", file="fixed.py",
                      line=3, evidence="query(name)", title="SQL injection",
                      recommendation="Use a parameterized query")
    task_store.save_report(SecurityReport(report_id="R-0001", task_id="T-0000", generated_at="now",
        findings=[initial], counts={"high": 1}, score=Score(value=90, grade="A")))
    task = _create_task("fix", "fix SQL injection", {"finding_id": "F-0001"})

    seen_prompts = []
    responses = iter([
        _groq_response(tool_calls=[{"id": "1", "name": "write_file",
                                    "arguments": json.dumps({"path": "fixed.py", "content": "safe = True\n"})}]),
        _groq_response("EXPLICATION: The query used an unsafe name value. RESUME: parameterized query"),
    ])
    def fake_chat(messages, tools=None):
        seen_prompts.extend(messages)
        return next(responses)
    monkeypatch.setattr(agent_loop, "chat_completion", fake_chat)

    pipeline.start_task(task)

    assert task_store.get_status(task.task_id) == task_store.AWAITING_REVIEW
    assert "File: fixed.py" in str(seen_prompts) and "query(name)" in str(seen_prompts)
    assert p1p3.slack.messages
    assert any(block.get("type") == "actions" for block in p1p3.slack.messages[0]["blocks"])
    assert any("parameterized query" in text for text in p1p3.comments)

    # A real run_agent failure is converted by pipeline.start_task to failed state.
    failed_task = _create_task("task", "must fail")
    secret = "test-groq-secret-123456"
    monkeypatch.setenv("GROQ_API_KEY", secret)
    monkeypatch.setattr(agent_loop, "chat_completion",
                        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError(f"failed {secret}")))
    pipeline.start_task(failed_task)
    assert task_store.get_status(failed_task.task_id) == task_store.FAILED
    assert "agentfailed" in p1p3.labels
    assert p1p3.restored
    assert all(secret not in text for text in p1p3.comments + p1p3.messages)


def test_repo_qa_returns_contract_model_with_mocked_llm(tmp_path, monkeypatch):
    (tmp_path / "auth.py").write_text("def login(): pass\n", encoding="utf-8")
    monkeypatch.setattr(repo_qa, "chat_completion", lambda *_args, **_kwargs: {
        "answer": "Authentication is in auth.py.",
        "files": [{"path": "auth.py", "reason": "Contains login."}],
    })
    answer = repo_qa.answer_question(str(tmp_path), "Where is authentication?")
    assert answer.answer == "Authentication is in auth.py."
    assert answer.files[0].path == "auth.py"
