import json
import pytest
from src.models import Task
from src.agent.tools import fs_tools, test_tools
from src.agent import agent_loop
from src.security import runner
from src.security.scanners import sqli, xss, exposed_secrets, hardcoded_passwords


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app/products.py").write_text(
        'def get(name):\n    cursor.execute("SELECT * FROM products WHERE name = \'" + name)\n')
    (tmp_path / "app/view.jsx").write_text("<div dangerouslySetInnerHTML={{__html: x}} />\n")
    (tmp_path / "app/config.py").write_text(
        'GROQ = "gsk_abcdefghijklmnopqrstuvwxyz123456"\npassword = "admin1234"\nok = os.getenv("password")\n')
    return tmp_path


def test_path_traversal_refused(repo):
    with pytest.raises(ValueError):
        fs_tools.read_file(str(repo), "../secret.txt")
    assert fs_tools.write_file(str(repo), "../evil.txt", "x").startswith("erreur")


def test_list_read_search_write(repo):
    assert "app/products.py" in fs_tools.list_files(str(repo))
    assert "execute" in fs_tools.read_file(str(repo), "app/products.py")
    assert fs_tools.search_code(str(repo), "execute")[0]["line"] == 2
    assert fs_tools.write_file(str(repo), "new/a.txt", "hi") == "ok"


def test_run_tests(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_COMMAND", "echo 3 passed")
    r = test_tools.run_tests(str(tmp_path))
    assert r["passed"] and "3 passed" in r["output"]


def test_scanners(repo):
    s = sqli.scan(str(repo)); assert s and s[0].rule == "sql_injection" and s[0].line == 2
    assert xss.scan(str(repo))[0].rule == "xss"
    sec = exposed_secrets.scan(str(repo))
    assert sec[0].severity == "critical" and "gsk_****" in sec[0].evidence
    assert "abcdefgh" not in sec[0].evidence
    pw = hardcoded_passwords.scan(str(repo))
    assert len(pw) == 1 and "admi****" in pw[0].evidence


def test_runner(repo):
    fs = runner.run_security_audit(str(repo))
    assert [f.finding_id for f in fs][:2] == ["F-0001", "F-0002"]
    assert fs[0].severity == "critical"


class FakeLLM:
    def __init__(self): self.n = 0
    def chat(self, messages, tools=None):
        self.n += 1
        if self.n == 1:
            return {"content": "", "tool_calls": [{"id": "1", "name": "write_file",
                    "arguments": json.dumps({"path": "a.txt", "content": "hello"})}]}
        if self.n == 2:
            return {"content": "", "tool_calls": [{"id": "2", "name": "run_tests", "arguments": "{}"}]}
        return {"content": "EXPLICATION: ajout du fichier\nRESUME: fichier créé", "tool_calls": []}


def test_agent_loop(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_COMMAND", "echo 1 passed")
    task = Task(task_id="T-1", mode="task", description="crée a.txt", repo_path=str(tmp_path))
    checkpoints = []
    res = agent_loop.run_agent(task, checkpoints.append, llm=FakeLLM())
    assert res.status == "success" and res.files_changed == ["a.txt"]
    assert checkpoints == ["iter-1"] and res.tests["passed"] and res.iterations == 3
    assert (tmp_path / "a.txt").read_text() == "hello"


def test_agent_max_iterations(tmp_path):
    class Loop:
        def chat(self, m, t=None):
            return {"content": "", "tool_calls": [{"id": "x", "name": "list_files", "arguments": "{}"}]}
    task = Task(task_id="T-2", mode="task", description="x", repo_path=str(tmp_path))
    res = agent_loop.run_agent(task, llm=Loop())
    assert res.status == "failed" and "15" in res.error