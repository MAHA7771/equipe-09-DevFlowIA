"""Démo de la partie P3 sur le VRAI dépôt GitHub (sans Slack, sans Jira, sans LLM).

    python scripts/demo_p3.py            # branche, checkpoint, diff, restauration, commit, push
    python scripts/demo_p3.py --pr       # ... et ouvre aussi une Pull Request

Lit .env (GITHUB_TOKEN, GITHUB_REPO, WORKSPACE_DIR, BASE_BRANCH).
Crée la branche agent/T-9999-demo-p3 : à supprimer sur GitHub après l'essai.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.checkpoints import create_checkpoint, list_checkpoints, restore_checkpoint
from src.config import load_config
from src.git_ops import commit_and_push, get_diff, prepare_branch, run_git
from src.github_client import build_pr_body, build_pr_title, open_pull_request
from src.models import AgentResult, AgentTests, SlackInfo, Task

TASK_ID = "T-9999"
BRANCH = "agent/T-9999-demo-p3"


def step(n: int, text: str) -> None:
    print(f"\n[{n}] {text}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pr", action="store_true", help="ouvre aussi une Pull Request")
    args = parser.parse_args()

    cfg = load_config()
    if not cfg.github_token or "/" not in cfg.github_repo:
        print("GITHUB_TOKEN ou GITHUB_REPO manquant dans .env")
        return 1
    ws = cfg.workspace_dir

    step(1, f"Préparation de la branche {BRANCH} (clone de {cfg.github_repo} si besoin)")
    prepare_branch(ws, BRANCH, cfg.base_branch)
    print("   branche courante :", run_git(ws, "rev-parse", "--abbrev-ref", "HEAD"))

    step(2, "Checkpoint 'start'")
    cp = create_checkpoint(ws, TASK_ID, "start")
    print("  ", cp.checkpoint_id, cp.label, cp.ref)

    step(3, "L'agent modifie le code (simulé) puis checkpoint 'iter-1'")
    with open(os.path.join(ws, "DEMO_P3.md"), "w", encoding="utf-8") as f:
        f.write("# Essai de l'agent (P3)\n\nFichier créé par scripts/demo_p3.py.\n")
    cp = create_checkpoint(ws, TASK_ID, "iter-1")
    print("  ", cp.checkpoint_id, "fichiers modifiés :", cp.files_changed)

    step(4, "Diff")
    diff = get_diff(ws, TASK_ID)
    for f in diff.files:
        print(f"   {f.path} (+{f.additions} / -{f.deletions})")

    step(5, "Restauration du checkpoint 'start' : le fichier doit disparaître")
    restore_checkpoint(ws, f"{TASK_ID}/start")
    print("   git status :", run_git(ws, "status", "--porcelain") or "propre")
    print("   checkpoints :", [c.label for c in list_checkpoints(ws, TASK_ID)])

    step(6, "Nouvelle modification, commit et push (comme après un clic sur Approuver)")
    with open(os.path.join(ws, "DEMO_P3.md"), "w", encoding="utf-8") as f:
        f.write("# Essai de l'agent (P3)\n\nFichier créé par scripts/demo_p3.py.\n")
    sha = commit_and_push(ws, BRANCH, "test: essai de l'agent (P3)")
    print("   commit", sha, "poussé sur", BRANCH)

    if args.pr:
        step(7, "Pull Request")
        task = Task(task_id=TASK_ID, mode="task", description="Essai de la partie P3",
                    slack=SlackInfo(channel_id="C0", thread_ts="0", user_id="U0"),
                    branch=BRANCH, repo_path=ws)
        result = AgentResult(task_id=TASK_ID, status="success", summary="Ajoute DEMO_P3.md",
                             tests=AgentTests(ran=False, passed=False))
        pr = open_pull_request(BRANCH, build_pr_title(task, result), build_pr_body(task, result, diff))
        print("   PR n°", pr.pr_number, pr.pr_url)

    print(f"\nTerminé. Nettoyage : ferme la PR et supprime la branche {BRANCH} sur GitHub.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
