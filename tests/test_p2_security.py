from src.security.scanners import exposed_secrets, hardcoded_passwords, sqli, xss


def test_sqli_ignores_noqa_and_constant_fstrings_keeps_dynamic_case(tmp_path):
    (tmp_path / "queries.py").write_text(
        'cursor.execute(f"SELECT 1")\n'
        'cursor.execute(f"SELECT {\'fixed\'}")\n'
        'cursor.execute(f"SELECT {user_input}")\n'
        'cursor.execute("SELECT \'# noqa\' " + user_input)\n'
        'cursor.execute("SELECT " + user_input)  # noqa: S608\n',
        encoding="utf-8",
    )
    findings = sqli.scan(str(tmp_path))
    assert [(finding.line, finding.rule) for finding in findings] == [
        (3, "sql_injection"), (4, "sql_injection")]


def test_sqli_masks_secret_literals_in_evidence(tmp_path):
    secret = "ghp_123456789012345678901234567890"
    (tmp_path / "queries.py").write_text(
        f'cursor.execute(f"SELECT {{user_input}} -- {secret}")\n', encoding="utf-8")
    findings = sqli.scan(str(tmp_path))
    assert findings and secret not in findings[0].evidence
    assert "ghp_****" in findings[0].evidence


def test_secret_scanner_ignores_documentation_and_env_examples(tmp_path):
    (tmp_path / "README.md").write_text('API_SECRET = "your-key-here"\n', encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "example.md").write_text(
        'API_SECRET = "sk-xxxx"\nAPI_SECRET = "<your-token>"\n', encoding="utf-8")
    (tmp_path / ".env.example").write_text('API_SECRET=sk-live-example123456789\n', encoding="utf-8")
    assert exposed_secrets.scan(str(tmp_path)) == []


def test_secret_scanner_detects_and_masks_realistic_secret(tmp_path):
    token = "sk-live-DEMO1234567890abcdef"
    (tmp_path / "settings.py").write_text(f'API_SECRET = "{token}"\n', encoding="utf-8")
    findings = exposed_secrets.scan(str(tmp_path))
    assert len(findings) == 1
    assert findings[0].evidence == "sk-l****"
    assert token not in findings[0].evidence


def test_all_owned_scanner_evidence_redacts_tokens_and_passwords(tmp_path):
    token = "ghp_123456789012345678901234567890"
    (tmp_path / "sample.py").write_text(
        f'API_SECRET = "{token}"\npassword = "topsecret-password"\n'
        'cursor.execute(f"SELECT {user_input}")\n', encoding="utf-8")
    (tmp_path / "sample.jsx").write_text(
        f'<div dangerouslySetInnerHTML={{{{__html: "{token}"}}}} />\n', encoding="utf-8")
    findings = (sqli.scan(str(tmp_path)) + xss.scan(str(tmp_path)) +
                exposed_secrets.scan(str(tmp_path)) + hardcoded_passwords.scan(str(tmp_path)))
    assert findings
    for finding in findings:
        assert token not in finding.evidence
        assert "topsecret-password" not in finding.evidence
