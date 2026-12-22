"""Démo de bout en bout 100 % locale (sans Slack, Jira, GitHub ni Groq réels).

Remote Git local, Jira/Slack en mode factice, agent scripté qui corrige la SQL injection.
Scénarios : 1) audit  2) Corriger -> Approuver  3) tâche libre rejetée puis approuvée  4) restore.
Usage : python -m scripts.demo_e2e_local <chemin du dépôt shop-ecommerce>
Prérequis : le dépôt shop-ecommerce doit avoir la branche feature/yossr-faille-sqli (faille plantée).
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

BRANCH_FAILLE = "feature/yossr-faille-sqli"
src_repo = Path(sys.argv[1]).resolve()
tmp = Path(tempfile.mkdtemp(prefix="demo_"))
remote, work = tmp / "remote.git", tmp / "workspace" / "shop"
sh = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
sh("git", "clone", "--bare", str(src_repo), str(remote))
sh("git", "-C", str(remote), "symbolic-ref", "HEAD", f"refs/heads/{BRANCH_FAILLE}")
os.environ.update(GIT_REMOTE_URL=str(remote), WORKSPACE_DIR=str(work), TASK_DB_PATH=str(tmp / "t.db"),
                  BASE_BRANCH=BRANCH_FAILLE, JIRA_BASE_URL="", GITHUB_TOKEN="")
from src import pipeline as P, task_store, review                       # noqa: E402
from src.models import AgentResult, AgentTests, PRResult, ReviewDecision, SlackInfo  # noqa: E402

SLACK = SlackInfo(channel_id="C1", thread_ts="1.1", user_id="U1")
review.post_review_request = lambda t, r, d: print(f"[slack] REVIEW {t.task_id} | {r.summary}\n"
    f"  explication: {r.explanation}\n  fichiers: {[(f.path, f.additions, f.deletions) for f in d.files]}\n"
    f"  tests: {r.tests.output}\n  [Approuver] [Rejeter]")
P.review = review
P.github_client.open_pull_request = lambda b, t, body: PRResult(task_id="x", commit_sha="x", branch=b,
    pr_number=12, pr_url=f"https://github.com/owner/shop-ecommerce/pull/12 (branche {b})")
fixed = lambda: 'params.append(f"%{q}%")' in (work / "backend/app/products.py").read_text()


def fake_agent(task, on_checkpoint):
    p = work / "backend/app/products.py"
    if task.mode == "fix":
        s = p.read_text()
        s = s.replace("""where += " AND name LIKE '%" + q + "%'\"""", """where += " AND name LIKE ?"
        params.append(f"%{q}%")""")
        p.write_text(s)
        on_checkpoint("iter-1")
        return AgentResult(task_id=task.task_id, status="success", summary="Requête paramétrée dans products.py.",
            explanation="La requête concaténait q : un attaquant pouvait injecter du SQL. Le LIKE est maintenant paramétré.",
            files_changed=["backend/app/products.py"], tests=AgentTests(ran=True, passed=True, output="14 passed"), iterations=2)
    with open(work / "CHANGELOG_DEMO.md", "a") as f:
        f.write(f"champ stock (révision {task.revision}) feedback={task.feedback}\n")
    on_checkpoint("iter-1")
    return AgentResult(task_id=task.task_id, status="success", summary=f"Champ stock ajouté (révision {task.revision}).",
        files_changed=["CHANGELOG_DEMO.md"], tests=AgentTests(ran=True, passed=True, output="14 passed"), iterations=1)


P.run_agent = fake_agent
run = P.start_task
mk = lambda mode, desc, params=None: task_store.create_task(mode, desc, params or {}, SLACK)
decide = lambda t, d, fb=None: P._process_decision(task_store.get_task(t.task_id),
    ReviewDecision(task_id=t.task_id, decision=d, feedback=fb, reviewer_slack_id="U1"))

print("\n=== Scénario 1 : /agent audit ===")
t1 = mk("audit", "audit du dépôt"); run(t1)
f = task_store.get_finding("F-0001")
print("finding F-0001 ->", f.rule, f.severity, f.file, f.line)
print("statut audit :", task_store.get_status(t1.task_id))

print("\n=== Scénario 2 : Corriger F-0001 -> Approuver ===")
t2 = mk("fix", "Corriger F-0001", {"finding_id": "F-0001"}); run(t2)
print("statut :", task_store.get_status(t2.task_id), "| SQLi corrigée dans l'espace de travail :", fixed())
decide(t2, "approved")
print("statut :", task_store.get_status(t2.task_id))
print("branches poussées :", sh("git", "-C", str(remote), "branch", "--list", "agent/*"))

print("\n=== Scénario 3 : tâche libre rejetée puis approuvée ===")
t3 = mk("task", "ajouter un champ stock au produit"); run(t3)
decide(t3, "rejected", "Ajoute aussi une validation: stock >= 0")
print("après rejet : révision", task_store.get_task(t3.task_id).revision, "| statut", task_store.get_status(t3.task_id))
decide(t3, "approved")
print("statut final :", task_store.get_status(t3.task_id))

print("\n=== Scénario 4 : /agent restore ===")
print(P.restore(t3.task_id, "start"))
print("\nDEMO OK")
shutil.rmtree(tmp, ignore_errors=True)

