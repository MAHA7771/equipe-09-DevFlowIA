# Installation Guide

This guide shows how to set up the **DevFlowIA** project locally.

## 1. Clone the repository
```bash
git clone https://github.com/your-org/equipe-03-DevFlowIA.git
cd equipe-03-DevFlowIA
```

## 2. Create a virtual environment
```bash
python -m venv .venv
# Activate it
# macOS / Linux
source .venv/bin/activate
# Windows
# .venv\Scripts\activate
```

## 3. Install dependencies
```bash
pip install -r requirements.txt
```

## 4. Configure environment variables
Create a `.env` file at the repository root (or export the variables in your shell). The required variables are:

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
| `TASK_DB_PATH` | SQLite database file for task storage | `agent.db` |

## 5. Run the application
```bash
python -m src.main
```

## 6. Run tests
```bash
pytest -q
```

---

For more details on the architecture and usage, see the [architecture documentation](architecture.md).