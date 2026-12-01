"""Teste github_client.py avec un faux PyGithub (aucun réseau)."""
import sys
import types
from types import SimpleNamespace

import pytest

from src import github_client
from src.models import AgentResult, AgentTests, DiffReport, FileDiff, SlackInfo, Task


class FakeRepo:
    def __init__(self, existing=None):
        self.existing, self.created = existing or [], []

    def get_pulls(self, **kw):
        self.query = kw
        return self.existing

    def create_pull(self, **kw):
        self.created.append(kw)
        return SimpleNamespace(number=12, html_url="https://github.com/o/shop/pull/12",
                               head=SimpleNamespace(sha="a1b2c3d4e5f6"))


@pytest.fixture
def repo(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_fake")
    monkeypatch.setenv("GITHUB_REPO", "o/shop")
    monkeypatch.setenv("BASE_BRANCH", "main")
    fake = FakeRepo()
    module = types.ModuleType("github")
    module.Github = lambda token: SimpleNamespace(get_repo=lambda name: fake)
    monkeypatch.setitem(sys.modules, "github", module)
    return fake


def _task(**kw):
    base = dict(task_id="T-0001", mode="fix", description="Corriger la SQL injection", repo_path=".",
                slack=SlackInfo(channel_id="C", thread_ts="1", user_id="U"), jira_key="AGT-12")
    return Task(**{**base, **kw})


def _result(**kw):
    base = dict(task_id="T-0001", status="success", summary="Requête paramétrée.",
                explanation="La requête concaténait name.", tests=AgentTests(ran=True, passed=True, output="3 passed"))
    return AgentResult(**{**base, **kw})


def test_ouvre_une_pr(repo):
    pr = github_client.open_pull_request("agent/T-0001-sqli", "titre", "corps")
    assert repo.created == [dict(title="titre", body="corps", head="agent/T-0001-sqli", base="main")]
    assert (pr.task_id, pr.pr_number, pr.commit_sha, pr.branch) == ("T-0001", 12, "a1b2c3d", "agent/T-0001-sqli")
    assert pr.pr_url.endswith("/pull/12")


def test_reutilise_une_pr_deja_ouverte(repo):
    repo.existing = [SimpleNamespace(number=7, html_url="https://github.com/o/shop/pull/7",
                                     head=SimpleNamespace(sha="ffffffff"))]
    pr = github_client.open_pull_request("agent/T-0001-sqli", "t", "b")
    assert pr.pr_number == 7 and repo.created == []


def test_erreur_claire_sans_token(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "")
    with pytest.raises(RuntimeError, match="GITHUB_TOKEN"):
        github_client.open_pull_request("agent/T-0001-x", "t", "b")


def test_titre_selon_le_mode():
    assert github_client.build_pr_title(_task(), _result()).startswith("[T-0001] fix :")
    assert github_client.build_pr_title(_task(mode="task"), _result()).startswith("[T-0001] feat :")
    assert github_client.build_pr_title(_task(mode="docs"), _result(summary="")).startswith("[T-0001] docs : Corriger")
    assert len(github_client.build_pr_title(_task(), _result(summary="x" * 500))) <= 120


def test_description_complete():
    diff = DiffReport(task_id="T-0001", files=[FileDiff(path="backend/app/products.py", additions=8, deletions=1)])
    body = github_client.build_pr_body(_task(revision=2), _result(), diff)
    for attendu in ("Corriger la SQL injection", "AGT-12", "Requête paramétrée.", "La requête concaténait",
                    "`backend/app/products.py` (+8 / -1)", "✅ passés", "Révision n° 2", "à relire avant tout merge"):
        assert attendu in body


def test_description_minimale():
    body = github_client.build_pr_body(_task(jira_key=None, mode="task"),
                                       _result(summary="", explanation=None, tests=AgentTests(ran=False, passed=False)))
    assert "non lancés" in body and "Explication" not in body and "Jira" not in body
