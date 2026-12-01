"""Pull Request (P3). Jamais de merge automatique."""
import re
from typing import Optional

from src.config import load_config
from src.models import AgentResult, DiffReport, PRResult, Task


def _task_id_from_branch(branch: str) -> str:
    m = re.match(r"agent/(T-\d+)", branch)
    return m.group(1) if m else ""


def build_pr_title(task: Task, result: AgentResult) -> str:
    """Ex. « [T-0001] fix : Requête paramétrée dans products.py »."""
    kind = {"fix": "fix", "docs": "docs"}.get(task.mode, "feat")
    text = (result.summary or task.description).strip().splitlines()[0] if (result.summary or task.description).strip() else "modification"
    return f"[{task.task_id}] {kind} : {text}"[:120]


def build_pr_body(task: Task, result: AgentResult, diff: Optional[DiffReport] = None) -> str:
    """Description Markdown de la PR : demande, résumé, explication, fichiers, tests, lien Jira."""
    cfg = load_config()
    lines = [f"## Demande\n{task.description}"]
    if task.jira_key:
        link = f"{cfg.jira_base_url}/browse/{task.jira_key}" if cfg.jira_enabled else ""
        lines.append(f"**Jira** : [{task.jira_key}]({link})" if link else f"**Jira** : {task.jira_key}")
    if result.summary:
        lines.append(f"## Résumé\n{result.summary}")
    if result.explanation:
        lines.append(f"## Explication\n{result.explanation}")
    files = diff.files if diff else []
    if files:
        lines.append("## Fichiers modifiés\n" + "\n".join(
            f"- `{f.path}` (+{f.additions} / -{f.deletions})" for f in files))
    elif result.files_changed:
        lines.append("## Fichiers modifiés\n" + "\n".join(f"- `{p}`" for p in result.files_changed))
    t = result.tests
    lines.append("## Tests\n" + ("non lancés" if not t.ran else ("✅ passés" if t.passed else "❌ échoués")))
    if task.revision:
        lines.append(f"_Révision n° {task.revision} après retour du développeur._")
    lines.append("---\n_PR générée par dev-agent, à relire avant tout merge._")
    return "\n\n".join(lines)


def open_pull_request(branch: str, title: str, body: str) -> PRResult:
    from github import Github          # import tardif : inutile pour les tests Git

    cfg = load_config()
    if not cfg.github_token or "/" not in cfg.github_repo:
        raise RuntimeError("GITHUB_TOKEN ou GITHUB_REPO manquant dans .env")
    repo = Github(cfg.github_token).get_repo(cfg.github_repo)
    base = cfg.base_branch or "main"

    # Si une PR est déjà ouverte pour cette branche, on la réutilise.
    owner = cfg.github_repo.split("/")[0]
    existing = list(repo.get_pulls(state="open", head=f"{owner}:{branch}", base=base))
    pr = existing[0] if existing else repo.create_pull(
        title=title, body=body, head=branch, base=base)

    return PRResult(
        task_id=_task_id_from_branch(branch),
        commit_sha=pr.head.sha[:7],
        branch=branch,
        pr_number=pr.number,
        pr_url=pr.html_url,
    )
