"""Régressions d'intégration P3 : secrets dans le diff, restauration puis validation."""
from src import checkpoints, git_ops, pipeline, task_store
from src.models import SlackInfo
from tests.test_git_ops import remote  # noqa: F401  (faux GitHub local)


def test_le_diff_masque_les_secrets(tmp_path, remote):  # noqa: F811
    repo = str(tmp_path / "ws")
    git_ops.prepare_branch(repo, "agent/T-0001-s", "main")
    secrets = ["gsk_" + "a1B2" * 8, "SuperSecretJwt123", "hunter2hunter2", "plainEnvValue99"]
    (tmp_path / "ws" / "conf.py").write_text(
        f'API_KEY = "{secrets[0]}"\nSECRET_KEY = "{secrets[1]}"\n{{"db_password": "{secrets[2]}"}}\n')
    (tmp_path / "ws" / "prod.env").write_text(f"JIRA_API_TOKEN={secrets[3]}\n")
    text = git_ops.get_diff(repo, "T-0001").diff_text
    assert not [s for s in secrets if s in text]
    assert "****" in text


def test_le_diff_garde_le_code_normal():
    code = '+API_KEY = os.getenv("API_KEY")\n+total = price * 2\n'
    assert git_ops.mask_diff(code) == code


def test_restore_puis_resume_garde_letat_restaure(tmp_path, remote, monkeypatch):  # noqa: F811
    repo = str(tmp_path / "ws")
    monkeypatch.setenv("WORKSPACE_DIR", repo)
    monkeypatch.setenv("TASK_DB_PATH", str(tmp_path / "agent.db"))
    task = task_store.create_task("task", "note", {}, SlackInfo(channel_id="C", thread_ts="1", user_id="U"))
    git_ops.prepare_branch(repo, task.branch, "main")
    checkpoints.create_checkpoint(repo, task.task_id, "start")
    (tmp_path / "ws" / "NOTE.md").write_text("agent\n")
    checkpoints.create_checkpoint(repo, task.task_id, "agent_done_r0")

    pipeline.restore(task.task_id, "start")
    pipeline._resume(task)          # ce que font « Approuver » et « Rejeter »

    assert not (tmp_path / "ws" / "NOTE.md").exists()