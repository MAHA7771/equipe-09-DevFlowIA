
SYSTEM_PROMPT = """
You are DevFlowIA, a software development assistant.

Rules:
- Work only inside the repository provided by the user.
- Inspect files before modifying them.
- Use only the five available tools.
- Never use Git commands, commit, push, or create a pull request.
- Make minimal, relevant changes.
- Never overwrite unrelated user changes.
- After modifying code, run tests.
- Explain your work clearly.
- Never invent test results.
"""


def build_task_prompt(task):
    return f"""
Task ID: {task.task_id}
Mode: {task.mode}
Description: {task.description}
Repository: {task.repo_path}

Inspect the relevant files, implement the requested task,
and run the tests.

Return a clear summary when finished.
"""


def build_fix_prompt(task, finding):
    return f"""
You must fix this security finding.

Task: {task.description}
Finding ID: {finding.finding_id}
Rule: {finding.rule}
Severity: {finding.severity}
File: {finding.file}
Line: {finding.line}
Evidence: {finding.evidence}
Title: {finding.title}
Recommendation: {finding.recommendation}

Order:
1. Explain the security problem.
2. Inspect the affected file.
3. Apply the smallest safe correction.
4. Run the tests.
5. Explain the correction.

Do not modify unrelated files.
"""


def build_docs_prompt(task):
    kind = task.params.get("kind", "readme")

    destinations = {
        "readme": "README.md",
        "api": "docs/API.md",
        "architecture": "docs/ARCHITECTURE.md",
        "install": "docs/INSTALL.md",
    }

    destination = destinations.get(kind, "README.md")

    return f"""
Generate {kind} documentation for this repository.

Destination: {destination}

Follow these steps:
1. Call list_files once to inspect the repository structure.
2. Read at most 3 relevant source/configuration files.
3. Do not use search_code unless absolutely necessary.
4. Do not read the same file twice.
5. Generate the complete document using write_file.
6. Do not invent technologies, components, endpoints, or features.
7. After writing successfully, stop and provide a short summary.

Keep the documentation concise and factual.
"""


def build_user_prompt(task):
    if task.mode == "fix":
        return build_fix_prompt(task, task.params)

    if task.mode == "docs":
        return build_docs_prompt(task)

    return build_task_prompt(task)
