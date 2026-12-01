# Architecture Overview

This repository implements an **AI‑driven code review assistant** that integrates with GitHub, JIRA, and Slack.  The system is split into a set of loosely coupled modules that communicate through well‑defined interfaces.  The following sections describe the main components, their responsibilities, and how they interact.

## 1. Configuration Layer

* **File**: `src/config.py`
* **Purpose**: Loads environment variables once per request using `dotenv`.  The `Config` dataclass holds all credentials and runtime parameters (Slack tokens, JIRA URLs, GitHub token, workspace directory, etc.).  The helper `load_config()` reads the environment each time it is called, which is convenient for tests.

## 2. Core Orchestration

* **File**: `src/main.py`
* **Purpose**: Entry point of the application.  It pulls the configuration, sets up the pipeline, and starts the Slack event loop.  The main module wires together the following subsystems:
  * **Slack App** – receives events from Slack and triggers review jobs.
  * **Pipeline** – orchestrates the review workflow (fetch PR, run LLM, store results).
  * **Task Store** – persists review tasks in a local SQLite database (`agent.db`).

## 3. Slack Integration

* **File**: `src/slack_app.py`
* **Purpose**: Implements a Slack Bolt app that listens for messages or slash commands.  When a review request is detected, it creates a task in the `TaskStore` and forwards the request to the pipeline.

## 4. GitHub Interaction

* **File**: `src/github_client.py`
* **Purpose**: Provides a thin wrapper around the GitHub REST API.  It is used to fetch pull‑request diffs, post review comments, and manage PR status.

## 5. JIRA Interaction

* **File**: `src/jira_client.py`
* **Purpose**: Communicates with a JIRA instance to create or update issues that correspond to review tasks.  The client can operate in a *mock* mode when `JIRA_BASE_URL` is empty.

## 6. Review Pipeline

* **File**: `src/pipeline.py`
* **Purpose**: Encapsulates the end‑to‑end review logic:
  1. **Fetch PR** – via `github_client`.
  2. **LLM Analysis** – uses the `agent` package (LLM client, prompts, repo‑QA) to generate review comments.
  3. **Quality & Security Checks** – runs static analysis modules under `src/quality` and `src/security`.
  4. **Persist Results** – stores the review outcome in `TaskStore`.
  5. **Notify** – posts results back to Slack and updates JIRA.

## 7. Agent Layer

* **Package**: `src/agent`
* **Components**:
  * `agent_loop.py` – main loop that processes queued tasks.
  * `llm_client.py` – wrapper around the Groq LLM API.
  * `prompts.py` – reusable prompt templates.
  * `repo_qa.py` – performs repository‑level question answering.

## 8. Quality & Security Analysis

* **Packages**: `src/quality`, `src/security`
* **Purpose**: After the LLM generates suggestions, the system runs additional static checks:
  * `src/quality/analyze.py` – general code quality metrics.
  * `src/security/scanners/*` – a set of scanners (auth, dependencies, secrets, etc.) that evaluate the repository for security issues.

## 9. Persistence Layer

* **File**: `src/task_store.py`
* **Purpose**: Stores review tasks and their status in a lightweight SQLite database (`agent.db`).  This allows the system to recover from restarts and to keep a history of reviews.

## 10. Checkpoints

* **File**: `src/checkpoints.py`
* **Purpose**: Keeps track of the last processed commit or PR so that incremental reviews can be performed.

## 11. Miscellaneous

* **Scripts**: `scripts/check_jira.py` – utility to verify JIRA connectivity.
* **Documentation**: `docs/` contains installation, usage, and data‑contract files.

---

### Interaction Flow

```
Slack Message → Slack App → TaskStore → Pipeline
   │                                 │
   ▼                                 ▼
GitHub API (fetch PR) → LLM (Groq) → Quality/Security → GitHub API (post review)
   │                                 │
   └─► JIRA API (create/update issue) ──┘
```

The system is intentionally modular: each component can be replaced or extended without affecting the others.  For example, the LLM provider can be swapped by changing `llm_client.py`, or the storage backend can be replaced by modifying `task_store.py`.

---

**Note**: The repository contains a `docs/architecture.md` placeholder.  The file above replaces it with a concise, factual description of the architecture.
