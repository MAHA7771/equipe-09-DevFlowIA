"""Démo des boutons Approuver / Rejeter dans le VRAI Slack, sans attendre le pipeline de P1.

    python scripts/demo_review_slack.py

Ce que ça fait :
  1. prépare la branche agent/T-9998-demo-slack et crée un fichier ;
  2. poste dans SLACK_CHANNEL_ID un message de revue (explication, diff, tests, boutons) ;
  3. Approuver -> commit, push, Pull Request, lien posté dans le fil ;
     Rejeter   -> modale de commentaire, le feedback est affiché dans le fil.
Ctrl+C pour arrêter. Pense à fermer la PR et supprimer la branche ensuite.

Ce script remplace temporairement pipeline.on_review_decision : c'est voulu, c'est une démo.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from src import pipeline, review
from src.checkpoints import create_checkpoint
from src.config import load_config
from src.git_ops import commit_and_push, get_diff, prepare_branch
from src.github_client import build_pr_body, build_pr_title, open_pull_request
from src.models import AgentResult, AgentTests, ReviewDecision, SlackInfo, Task

TASK_ID = "T-9998"
BRANCH = "agent/T-9998-demo-slack"


def main() -> int:
    cfg = load_config()
    missing = [n for n, v in {"SLACK_BOT_TOKEN": cfg.slack_bot_token, "SLACK_APP_TOKEN": cfg.slack_app_token,
                              "SLACK_CHANNEL_ID": cfg.slack_channel_id, "GITHUB_TOKEN": cfg.github_token,
                              "GITHUB_REPO": cfg.github_repo}.items() if not v]
    if missing:
        print("Variables manquantes dans .env :", ", ".join(missing))
        return 1

    ws = cfg.workspace_dir
    app = App(token=cfg.slack_bot_token)

    # 1. Une modification à valider
    prepare_branch(ws, BRANCH, cfg.base_branch)
    create_checkpoint(ws, TASK_ID, "start")
    with open(os.path.join(ws, "DEMO_SLACK.md"), "w", encoding="utf-8") as f:
        f.write("# Démo Slack (P3)\n\nCréé par scripts/demo_review_slack.py.\n")
    diff = get_diff(ws, TASK_ID)

    # 2. Message racine puis demande de revue dans son fil
    root = app.client.chat_postMessage(channel=cfg.slack_channel_id, text="🤖 Démo P3 : revue d'une modification")
    slack = SlackInfo(channel_id=cfg.slack_channel_id, thread_ts=root["ts"], user_id="demo")
    task = Task(task_id=TASK_ID, mode="task", description="Ajouter DEMO_SLACK.md (démo P3)",
                slack=slack, branch=BRANCH, repo_path=ws)
    result = AgentResult(task_id=TASK_ID, status="success", summary="Ajoute le fichier DEMO_SLACK.md.",
                         tests=AgentTests(ran=True, passed=True, output="1 passed"))

    def say(text: str) -> None:
        app.client.chat_postMessage(channel=slack.channel_id, thread_ts=slack.thread_ts, text=text)

    # 3. Mini-pipeline de démonstration (le vrai est celui de P1)
    def on_review_decision(decision: ReviewDecision) -> None:
        if decision.decision == "rejected":
            say(f"↩️ Rejeté par <@{decision.reviewer_slack_id}>. Commentaire : {decision.feedback}")
            return
        try:
            sha = commit_and_push(ws, BRANCH, f"[{TASK_ID}] démo P3")
            pr = open_pull_request(BRANCH, build_pr_title(task, result), build_pr_body(task, result, diff))
            say(f"✅ Commit `{sha}` poussé. Pull Request n°{pr.pr_number} : {pr.pr_url}")
        except Exception as exc:                    # affiche l'erreur dans Slack plutôt que de la perdre
            say(f"❌ Échec : {exc}")

    pipeline.on_review_decision = on_review_decision
    review.register_handlers(app)
    review.post_review_request(task, result, diff)

    print("Message de revue posté. Clique sur Approuver ou Rejeter dans Slack. Ctrl+C pour arrêter.")
    SocketModeHandler(app, cfg.slack_app_token).start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
