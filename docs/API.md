# API Documentation

This repository implements an AI‑powered code review and task automation agent. The public API is exposed through a small set of modules that can be imported and used by other Python code.

## 1. Configuration

The configuration is loaded from environment variables via the :pyfunc:`src.config.load_config` function. The :pyclass:`src.config.Config` dataclass contains all required settings.

| Environment Variable | Description | Default |
|----------------------|-------------|---------|
| `SLACK_BOT_TOKEN` | Bot token for the Slack app. | *required* |
| `SLACK_APP_TOKEN` | App token for the Slack app. | *required* |
| `SLACK_CHANNEL_ID` | Default channel ID for messages. | *required* |
| `JIRA_BASE_URL` | Base URL of the JIRA instance. | *required* |
| `JIRA_EMAIL` | Email used for JIRA authentication. | *required* |
| `JIRA_API_TOKEN` | API token for JIRA. | *required* |
| `JIRA_PROJECT_KEY` | JIRA project key. | `AGT` |
| `JIRA_STATUS_IN_PROGRESS` | Status name for “in progress”. | `En cours` |
| `JIRA_STATUS_DONE` | Status name for “done”. | `Terminé` |
| `GROQ_API_KEY` | API key for the Groq LLM. | *required* |
| `GROQ_MODEL` | Model name to use with Groq. | *required* |
| `GITHUB_TOKEN` | Personal access token for GitHub. | *required* |
| `GITHUB_REPO` | Repository name in the form `owner/repo`. | *required* |
| `WORKSPACE_DIR` | Path to the local workspace. | `./workspace/shop-ecommerce` |
| `BASE_BRANCH` | Base branch for pull requests. | `main` |
| `TEST_COMMAND` | Command used to run tests. | `pytest -q` |
| `TASK_DB_PATH` | SQLite database path for task persistence. | `agent.db` |

The helper property :pyattr:`src.config.Config.jira_enabled` returns ``True`` when a valid JIRA base URL is provided.

## 2. Data Models

All data structures are defined with **Pydantic** in :pyfile:`src/models.py`. They are used throughout the agent to serialize and validate payloads.

### 2.1 Core Models

| Class | Purpose |
|-------|---------|
| :pyclass:`src.models.Task` | Represents a task the agent should perform. |
| :pyclass:`src.models.AgentResult` | Result of executing a task. |
| :pyclass:`src.models.DiffReport` | Diff information for a pull request. |
| :pyclass:`src.models.ReviewDecision` | Decision returned by a code review. |
| :pyclass:`src.models.PRResult` | Information about a created or reused GitHub pull request. |
| :pyclass:`src.models.Checkpoint` | Persistent checkpoint for long‑running tasks. |
| :pyclass:`src.models.Finding` | Security or quality finding reported by scanners. |

### 2.2 Supporting Models

* :pyclass:`src.models.SlackInfo` – Slack message context.
* :pyclass:`src.models.AgentTests` – Test execution status.

## 3. GitHub Client

The :pyfunc:`src.github_client.open_pull_request` function creates or reuses a pull request for a given branch.

```python
from src.github_client import open_pull_request

pr = open_pull_request(
    branch="agent/T-123",
    title="Fix typo in README",
    body="This PR corrects a typo."
)
print(pr.pr_number)  # 42
```

The function returns a :pyclass:`src.models.PRResult` instance containing:

* ``task_id`` – extracted from the branch name.
* ``commit_sha`` – short SHA of the PR head.
* ``branch`` – branch name.
* ``pr_number`` – GitHub PR number.
* ``pr_url`` – URL to the PR.

The function uses the environment variables `GITHUB_REPO` and `GITHUB_TOKEN`.

## 4. Configuration Loading

```python
from src.config import load_config

config = load_config()
print(config.slack_bot_token)
```

The helper function reads the environment each time it is called, which is convenient for tests.

## 5. Extending the API

All public classes and functions are documented in their respective modules. When adding new functionality, follow the conventions used in :pyfile:`src/models.py` for data validation and keep the API surface minimal.

---

*This documentation was generated automatically from the source code.*
