# DevFlowIA — Agent Git piloté par Slack

Projet du module « nouvelles technologies » — équipe 09, 3 personnes, 2 semaines.
Le document de référence est le **contrat d'équipe** (version 2) : tant qu'une interface décrite dans
le contrat ne change pas, chacun travaille seul et en parallèle.

## 1. Le projet

On construit **un seul agent** (pas de système multi-agents) spécialisé dans la manipulation de Git,
l'audit de sécurité et la compréhension du code d'un projet.

- Le développeur parle à l'agent dans **Slack** (commande `/agent`, boutons).
- Le suivi **En cours / Terminé** est dans **Jira** (projet de clé `AGT`, une issue par demande).
- Le code est sur **GitHub** (branche `agent/...` puis Pull Request, jamais de merge automatique).
- Le projet cible est un site e-commerce simple (front + back), dans le dépôt séparé `shop-ecommerce`.
  Il n'a aucun lien direct avec l'agent : l'agent le clone et le modifie.

## 2. Fonctionnalités

| # | Fonctionnalité | Commande Slack | Mode | Validation avant PR |
|---|---|---|---|---|
| ① | Analyse du code : bugs potentiels, code complexe, mauvaises pratiques, code dupliqué | `/agent analyze` | `analyze` | non (lecture seule) |
| ② | AI SecurityAuditor : SQL injection, XSS, secrets exposés, dépendances vulnérables, mauvaises configurations, Security Score | `/agent audit` | `audit` | non (lecture seule) |
| ③ | AI Code Fix : le problème est détecté, l'IA l'explique et propose une correction | bouton « Corriger » ou `/agent fix F-0007` | `fix` | oui |
| ④ | Repository Understanding : « Où est implémentée l'authentification ? » | `/agent ask <question>` | `ask` | non (lecture seule) |
| ⑤ | Génération de documentation (`readme`, `api`, `architecture`, `install`) | `/agent docs <type>` | `docs` | oui |
| ⑥ | Pull Request automatique après validation | automatique | `task`, `fix`, `docs` | oui |
| — | Tâche de développement libre | `/agent <description>` | `task` | oui |
| — | Restauration d'un checkpoint | `/agent restore <task_id> <checkpoint_id>` | — | — |

## 3. Cycle d'une demande qui modifie le code (modes `task`, `fix`, `docs`)

1. Le développeur lance la commande dans Slack (ou clique sur « Corriger »).
2. L'agent crée une issue Jira et la passe en **En cours**, crée la branche de travail et un premier
   checkpoint `start`.
3. Il modifie le code avec ses outils (checkpoints automatiques), puis lance les tests.
4. L'issue Jira passe en **Terminé**. Slack affiche l'explication, le diff, le résultat des tests et
   deux boutons : **Approuver / Rejeter**.
5. **Approuver** : commit, push, ouverture d'une Pull Request (jamais de merge automatique) ; le lien
   de la PR est ajouté en commentaire Jira.
6. **Rejeter** : le développeur saisit un commentaire, l'issue repasse en **En cours**, l'agent
   retravaille avec ce feedback, puis on revient à l'étape 4. On peut aussi repartir du début avec
   `/agent restore <task_id> start`.

Pour `audit`, `ask` et `analyze` : ni branche, ni validation, ni PR. L'agent lit le code, répond dans
Slack, et l'issue Jira passe de En cours à Terminé avec le résultat en commentaire.

### Statuts d'une tâche

| Statut interne | Statut Jira | Signification |
|---|---|---|
| `in_progress` | En cours | l'agent travaille (ou retravaille après un rejet) |
| `awaiting_review` | Terminé | l'agent a fini, validation attendue |
| `pr_opened` | Terminé | approuvé, PR ouverte, lien en commentaire Jira |
| `completed` | Terminé | demande en lecture seule terminée |
| `failed` | En cours + étiquette `agentfailed` | erreur ou limite atteinte, dernier checkpoint sain restauré |

## 4. Checkpoints

Un checkpoint est un point de restauration de l'espace de travail (fichiers modifiés et nouveaux),
comme dans Copilot. Il permet d'annuler ce que l'agent a fait sans rien commiter.

- **Automatiques** : `start` (avant que l'agent touche au code), `iter-<n>` (après chaque itération
  qui a modifié un fichier), `agent_done_r<revision>` (fin d'une exécution).
- **Restauration** : automatique si l'agent échoue, manuelle avec `/agent restore <task_id> <checkpoint_id>`.
- **Stockage** : références Git locales `refs/agent/checkpoints/<task_id>/<n>`, jamais poussées ;
  on garde les 10 derniers par tâche.

## 5. Règles de sécurité (obligatoires)

- Aucun commit ni push avant l'approbation.
- Jamais de push sur `main`, uniquement sur `agent/...`.
- Les outils de fichiers refusent tout chemin hors de `repo_path` (anti `../`).
- L'agent s'arrête après 15 itérations maximum ou 5 minutes ; il restaure alors le dernier checkpoint sain.
- Les secrets (tokens Slack, Jira, GitHub, Groq) restent dans `.env`, jamais commités. Les secrets
  trouvés par l'audit, y compris ceux présents dans un diff, sont masqués dans Slack et Jira
  (4 premiers caractères puis `****`).

## 6. Security Score

`value = max(0, 100 − 25×critical − 10×high − 4×medium − 1×low)`, note **A** (90 et plus), **B** (75),
**C** (60), **D** (40), **E** (sinon). Seules les règles de sécurité comptent ; `bug`, `complexity`,
`bad_practice` et `duplicate_code` sont affichés à part. Critères et niveaux dans
`src/security/score_rules.json`.

| Niveau | Règles par défaut |
|---|---|
| Critical | `exposed_secret` |
| High | `sql_injection`, `xss`, `hardcoded_password`, `auth_issue`, `authz_issue` |
| Medium | `misconfiguration`, `vulnerable_dependency` |
| Low | `outdated_dependency` |

## 7. Architecture

```
Slack (/agent, boutons Approuver / Rejeter / Corriger)
   │ Socket Mode
   ▼
┌──────────────────────── dev-agent (Python) ────────────────────────┐
│ P1  slack_app.py ─► pipeline.py ◄─► task_store.py (SQLite)         │
│                         │  └─► jira_client.py ─► Jira (En cours / Terminé)
│ P2                      ├─► agent/agent_loop.py ─► LLM (Groq)      │
│                         │      └─► outils fichiers et tests        │
│                         ├─► security/runner.py ─► scanners (P1, P2, P3)
│ P3                      └─► git_ops.py, checkpoints.py,            │
│                             github_client.py, review.py            │
└──────────────────────────────┬─────────────────────────────────────┘
                               ▼
        clone local de shop-ecommerce ─► GitHub (branche + PR)
```

Deux dépôts GitHub : **dev-agent** (l'agent, ce dépôt) et **shop-ecommerce** (le site cible).

## 8. Technologies

| Partie | Choix |
|---|---|
| Agent | Python 3.11, `slack-bolt` (Socket Mode), `groq` (tool calling), `PyGithub`, `requests`, `pydantic`, `sqlite3`, `pytest` |
| LLM | Groq, offre gratuite (modèle dans `GROQ_MODEL`, avec support du tool calling) |
| Slack | Workspace gratuit, scopes `chat:write`, `commands`, `app_mentions:read`, Socket Mode et Interactivity activés, commande `/agent` |
| Jira | Jira Cloud gratuit, projet `AGT`, statuts En cours et Terminé, API REST v2 via `requests` |
| Sécurité | Règles regex avec confirmation LLM ; dépendances : PyPI, npm et API OSV (`https://api.osv.dev/v1/query`) |
| Analyse de code | `radon` (complexité), détection de doublons maison, LLM pour les bugs potentiels |
| Site cible | Backend FastAPI + SQLite + JWT, frontend React + Vite |
| Git | `git` en sous-processus, API GitHub pour la PR |

## 9. Répartition (une tranche verticale chacun)

| | P1 : Entrée, Jira, dépendances, score | P2 : Cerveau LLM et scanners | P3 : Git, checkpoints, validation |
|---|---|---|---|
| Agent | Bot Slack, issues Jira, état des tâches, `pipeline.py`, dépendances (ST-08), Security Score (ST-09) | Boucle LLM, outils fichiers et tests, scanners TASK-40 à 43, runner d'audit, AI Code Fix, `ask` et `docs` | Git, checkpoints, PR GitHub, boutons Approuver / Rejeter, scanners TASK-44 à 46, `analyze` |
| Site | Catalogue produits | Panier et commandes | Authentification et admin |
| Revue de code | relit P2 | relit P3 | relit P1 |

Backlog EPIC-03 (AI SecurityAnalysis) : ST-07 scanners TASK-40 à 46, ST-08 dépendances TASK-47 à 51,
ST-09 Security Score TASK-52 à 56.

### Priorités (2 semaines)

| Priorité | Contenu |
|---|---|
| **Must** | Cycle Slack → Jira → agent → validation → PR avec checkpoints ; audit TASK-40 à 43 ; Security Score (ST-09) ; AI Code Fix |
| **Should** | TASK-44 à 46 (configurations, authentification, autorisation) ; analyse des dépendances (ST-08) |
| **Could** | `ask`, `docs`, `analyze` |

On ne démarre un « Could » que lorsque tous les « Must » passent leur scénario de démo.

## 10. Arborescence

```
dev-agent/
├─ .env.example, requirements.txt, README.md
├─ src/
│  ├─ main.py, config.py, slack_app.py, task_store.py, jira_client.py, pipeline.py      (P1)
│  ├─ models.py                    schémas Pydantic du contrat (équipe)
│  ├─ agent/                       agent_loop, llm_client, prompts, repo_qa, tools/      (P2)
│  ├─ security/
│  │  ├─ runner.py                 (P2)
│  │  ├─ score.py, score_rules.json, scanners/dependencies.py                            (P1)
│  │  └─ scanners/                 sqli, xss, exposed_secrets, hardcoded_passwords (P2) ;
│  │                               misconfig, auth, authz (P3)
│  ├─ quality/analyze.py           (P3)
│  └─ git_ops.py, checkpoints.py, github_client.py, review.py                            (P3)
├─ tests/                          chacun teste ses fichiers
├─ scripts/                        scripts de démonstration et de vérification
├─ docs/                           contrats de données, architecture, installation
└─ rapport/, presentation/
```

## 11. Installation et lancement

```bash
git clone https://github.com/MAHA7771/equipe-09-DevFlowIA.git
cd equipe-09-DevFlowIA
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # puis remplir les valeurs (le fichier .env n'est jamais commité)
python -m src.main                 # lance le bot Slack en Socket Mode
```

Au démarrage, le bot indique si Jira est réel ou factice (`JIRA_BASE_URL` vide) et liste les faux
temporaires de P2 encore utilisés.

### Variables d'environnement (`.env`)

| Variable | Rôle |
|---|---|
| `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`, `SLACK_CHANNEL_ID` | Slack (`xoxb-...`, `xapp-...`, canal `C...`) |
| `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` | Jira Cloud (laisser `JIRA_BASE_URL` vide pour le mode factice) |
| `JIRA_PROJECT_KEY` | clé du projet, `AGT` |
| `JIRA_STATUS_IN_PROGRESS`, `JIRA_STATUS_DONE` | noms des statuts : `En cours`, `Terminé` |
| `GROQ_API_KEY`, `GROQ_MODEL` | LLM Groq (modèle compatible tool calling) |
| `GITHUB_TOKEN`, `GITHUB_REPO` | GitHub, dépôt cible au format `owner/shop-ecommerce` |
| `WORKSPACE_DIR` | clone local du site cible (`./workspace/shop-ecommerce`) |
| `BASE_BRANCH` | branche de base des PR (`main`) |
| `TEST_COMMAND` | commande de test du site cible (`pytest -q`) |
| `TASK_DB_PATH` | base SQLite des tâches (`agent.db`) |

## 12. Tests

```bash
pytest -q --ignore=tests/test_llm.py
```

`tests/test_llm.py` appelle le vrai LLM et exige `GROQ_API_KEY`. Scripts utiles : `scripts/check_jira.py`
(vérifie la connexion Jira), `scripts/demo_p3.py` et `scripts/demo_review_slack.py` (démos de la partie P3),
`scripts/demo_e2e_local.py` (démo de bout en bout 100 % locale, sans Slack, Jira ni GitHub réels).

## 13. Planning et scénarios de démo

| Jours | Objectif | Checkpoint d'équipe |
|---|---|---|
| J1 | Dépôts, workspace Slack, app Slack, projet Jira, tokens ; contrat, `models.py` et stubs | CP0 : `/agent audit` répond avec les stubs |
| J2–J3 | Chacun démarre sa tranche ; Jira branché pour de vrai | CP1 : une commande crée une issue Jira et la déplace de En cours à Terminé |
| J4–J6 | Les « Must » de chaque tranche, testés seuls ; chacun plante une faille dans le site | CP2 : audit réel du site avec score ; diff produit ; checkpoint créé puis restauré |
| J7–J8 | Intégration de bout en bout, remplacement des stubs | CP3 : `/agent <tâche>` → Jira → validation → PR |
| J9–J11 | `fix`, boucle de rejet, « Should », prompts ; « Could » si tous les « Must » passent | CP4 : audit → Corriger → Approuver → PR, et un rejet avec retravail |
| J12 | Gel du code, nettoyage, README | dépôts propres |
| J13 | Répétition de la démo, rapport | rapport et script de démo |
| J14 | Marge de sécurité | rien de nouveau |

**Scénarios de démo**
1. `/agent audit` sur le site, où l'équipe a planté une SQL injection, un XSS et un secret (une faille
   chacun, signalées dans le README de `shop-ecommerce`) : rapport, score et issue Jira.
2. Clic sur « Corriger » pour la SQL injection : explication, diff, tests, Approuver, PR.
3. Une tâche libre (ajouter un champ au produit) rejetée une fois avec un commentaire précis, puis approuvée.
4. Restauration d'un checkpoint avec `/agent restore`.

## 14. Règles de collaboration

- Branches `feature/<nom>` et Pull Request vers `main` ; `main` n'est jamais poussé directement.
- Une PR n'est mergée qu'après relecture croisée (P1 relit P2, P2 relit P3, P3 relit P1).
- Tout changement de contrat est annoncé au groupe avant d'être commité, et `models.py` est modifié
  dans une PR dédiée.
- Point de 15 minutes chaque jour : ce que j'ai fini, ce qui me bloque.
- Jira : un seul compte de service (token API) partagé via `.env`.
