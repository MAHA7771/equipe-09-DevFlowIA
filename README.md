# équipe-03-DevFlowIA

## Description
Projet universitaire de développement d’une solution intelligente de gestion et d’automatisation des workflows. Le projet est structuré autour d’une architecture micro‑service qui combine un backend FastAPI, un frontend Next.js, une base de données PostgreSQL et l’orchestration d’agents IA via LangGraph.

## Architecture
- **Backend** : FastAPI (Python) – expose les API REST et gère la logique métier.
- **Frontend** : Next.js (React) – interface utilisateur.
- **Base de données** : PostgreSQL – persistance des tâches, des résultats d’analyse et des métadonnées.
- **Orchestration IA** : LangGraph – coordination des agents de triage et de décomposition des tâches.
- **Agents IA** : Groq LLM (via `groq` SDK) – traitement du texte, génération de code, analyse de diff, etc.
- **Intégrations** : GitHub (PyGithub), Slack (slack‑bolt), JIRA (via `requests`).

## Installation
```bash
# Clone the repository
git clone https://github.com/your-org/equipe-03-DevFlowIA.git
cd equipe-03-DevFlowIA

# Create a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Configuration
The application reads its configuration from environment variables. Create a `.env` file at the repository root (or export the variables in your shell). The following variables are required:

| Variable | Description | Default |
|----------|-------------|---------|
| `SLACK_BOT_TOKEN` | Bot token for Slack integration | *none* |
| `SLACK_APP_TOKEN` | App‑level token for Slack events | *none* |
| `SLACK_CHANNEL_ID` | ID of the channel where the bot posts | *none* |
| `JIRA_BASE_URL` | Base URL of the JIRA instance | *none* |
| `JIRA_EMAIL` | Email used for JIRA authentication | *none* |
| `JIRA_API_TOKEN` | API token for JIRA | *none* |
| `JIRA_PROJECT_KEY` | Key of the JIRA project (default: `AGT`) | `AGT` |
| `JIRA_STATUS_IN_PROGRESS` | Status name for “in progress” | `En cours` |
| `JIRA_STATUS_DONE` | Status name for “done” | `Terminé` |
| `GROQ_API_KEY` | API key for Groq LLM | *none* |
| `GROQ_MODEL` | Model name to use with Groq | *none* |
| `GITHUB_TOKEN` | Personal access token for GitHub | *none* |
| `GITHUB_REPO` | Repository name (e.g., `owner/repo`) | *none* |
| `WORKSPACE_DIR` | Directory where the workspace is located | `./workspace/shop-ecommerce` |
| `BASE_BRANCH` | Base branch for pull‑request operations | `main` |
| `TEST_COMMAND` | Command used to run tests | `pytest -q` |
| `TASK_DB_PATH` | Path to the SQLite database used by the task store | `agent.db` |

## Running the Application
The main entry point is `src/main.py`. It registers the Slack event handlers and starts the Slack Bolt app. To run the bot locally:

```bash
python -m src.main
```

The bot will connect to Slack, listen for messages in the configured channel, and post review requests when a task is created.

## Testing
Unit tests are located in the repository root and can be executed with:

```bash
pytest -q
```

The test suite covers the core logic of the review workflow, configuration loading, and integration with external services.

## Repository Structure
```
├── src/                # Source code
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── review.py
│   ├── models.py
│   ├── pipeline.py
│   └── …
├── docs/               # Documentation files
├── scripts/            # Helper scripts (e.g., Jira checks)
├── tests/              # Test files
├── requirements.txt
├── .env.example
└── README.md
```

## Contributing
Contributions are welcome! Please open a pull request and follow the guidelines in `CONTRIBUTING.md`.

## License
This project is released under the MIT license.
