from types import ModuleType

from src.models import Finding
from src.security import runner


def _finding(severity, title):
    return Finding(rule="sql_injection", severity=severity, file="app.py", title=title)


def test_discovery_imports_all_eight_scanners():
    assert len(runner.discover_scanners()) == 8
    assert {module.__name__.rsplit(".", 1)[-1] for module in runner.discover_scanners()} == {
        "auth", "authz", "dependencies", "exposed_secrets", "hardcoded_passwords",
        "misconfig", "sqli", "xss",
    }


def test_runner_sorts_assigns_ids_and_skips_raising_scanner(monkeypatch, capsys):
    modules = []
    for name, severity in (("low", "low"), ("critical", "critical"), ("medium", "medium"), ("bad_scanner", None)):
        module = ModuleType(name)
        if severity:
            module.scan = lambda _repo, s=severity, n=name: [_finding(s, n)]
        else:
            module.scan = lambda _repo: (_ for _ in ()).throw(RuntimeError("fake-secret"))
        modules.append(module)
    monkeypatch.setattr(runner, "discover_scanners", lambda: modules)

    findings = runner.run_security_audit("unused")

    assert [finding.severity for finding in findings] == ["critical", "medium", "low"]
    assert [finding.finding_id for finding in findings] == ["F-0001", "F-0002", "F-0003"]
    output = capsys.readouterr().out
    assert "bad_scanner" in output
    assert "fake-secret" not in output


def test_empty_repository_has_no_findings(tmp_path):
    assert runner.run_security_audit(str(tmp_path)) == []
