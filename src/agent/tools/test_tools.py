import os
import subprocess


def run_tests(repo_path: str) -> dict:
    command = os.getenv("TEST_COMMAND", "pytest -q")

    try:
        result = subprocess.run(
            command,
            cwd=repo_path,
            shell=True,
            capture_output=True,
            text=True,
            timeout=120
        )

        output = result.stdout + result.stderr

        return {
            "passed": result.returncode == 0,
            "output": output[-10000:]
        }

    except subprocess.TimeoutExpired:
        return {
            "passed": False,
            "output": "Tests timed out after 120 seconds"
        }

    except Exception as error:
        return {
            "passed": False,
            "output": str(error)
        }