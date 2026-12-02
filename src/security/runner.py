"""Discover and run every scanner module in ``src.security.scanners``."""
import importlib
import pkgutil
from src.models import Finding
from src.security.scanners.exposed_secrets import redact_evidence

import src.security.scanners as scanners_package

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def discover_scanners():
    """Import scanner modules in a stable order, skipping package helpers."""
    discovered = []
    for entry in pkgutil.iter_modules(scanners_package.__path__):
        if entry.name.startswith("_"):
            continue
        module = importlib.import_module(f"{scanners_package.__name__}.{entry.name}")
        if callable(getattr(module, "scan", None)):
            discovered.append(module)
    return sorted(discovered, key=lambda module: module.__name__)


def run_security_audit(repo_path: str) -> list[Finding]:
    findings = []
    for module in discover_scanners():
        try:
            findings.extend(module.scan(repo_path))
        except Exception:
            # Exception text may include inspected source or credentials.
            print(f"Scanner {module.__name__} failed; skipping")

    findings.sort(key=lambda finding: SEVERITY_ORDER.get(finding.severity, 99))
    for index, finding in enumerate(findings, start=1):
        finding.evidence = redact_evidence(finding.evidence)
        finding.finding_id = f"F-{index:04d}"
    return findings
