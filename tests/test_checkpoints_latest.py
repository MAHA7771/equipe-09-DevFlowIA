import subprocess

import pytest

from src.checkpoints import create_checkpoint, restore_latest
from src.git_ops import run_git


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(r)], check=True, capture_output=True)
    (r / "app.py").write_text("v1\n")
    run_git(str(r), "add", "-A")
    run_git(str(r), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "init")
    return str(r), r


def test_restore_latest_revient_au_dernier_checkpoint(repo):
    path, r = repo
    create_checkpoint(path, "T-0001", "start")
    (r / "app.py").write_text("v2\n")
    create_checkpoint(path, "T-0001", "iter-1")
    (r / "app.py").write_text("CASSE par l'agent\n")          # l'agent échoue au milieu d'une itération
    (r / "poubelle.py").write_text("x\n")
    cp = restore_latest(path, "T-0001")
    assert cp.label == "iter-1"
    assert (r / "app.py").read_text() == "v2\n"
    assert not (r / "poubelle.py").exists()


def test_restore_latest_sans_checkpoint_remet_la_branche_propre(repo):
    path, r = repo
    (r / "app.py").write_text("modifie\n")
    (r / "nouveau.py").write_text("x\n")
    assert restore_latest(path, "T-0001") is None
    assert (r / "app.py").read_text() == "v1\n" and not (r / "nouveau.py").exists()
