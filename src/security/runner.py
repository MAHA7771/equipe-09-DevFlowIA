from src.security.scanners import (
    sqli,
    xss,
    exposed_secrets,
    hardcoded_passwords,
)

SEVERITY_ORDER = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
}


def run_security_audit(repo_path: str):
    scanners = [
        sqli.scan,
        xss.scan,
        exposed_secrets.scan,
        hardcoded_passwords.scan,
    ]

    findings = []

    for scanner in scanners:
        try:
            findings.extend(scanner(repo_path))
        except Exception as error:
            print(f"Scanner {scanner.__module__} failed: {error}")

    findings.sort(
        key=lambda finding: SEVERITY_ORDER.get(
            finding.severity, 99
        )
    )

    for index, finding in enumerate(findings, start=1):
        finding.finding_id = f"F-{index:04d}"

    return findings