from __future__ import annotations

import json
import re
from typing import Any
from unittest.mock import patch

import pytest

from backend.config import (
    DEFAULT_CONFIG_PATH,
    FRONTEND_DIR,
    PROJECT_ROOT,
    STATIC_DATA_DIR,
    format_masked_recipients,
    get_default_raw_settings,
    mask_email_address,
    parse_email_recipients,
)
from backend.notifiers.dispatcher import NotificationDispatcher


def test_ac_fd004_001_three_tier_defaults_and_empty_env_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """AC-FD004-001: Empty or unset environment variables fall back cleanly to config/radar_defaults.json."""
    assert DEFAULT_CONFIG_PATH.exists()
    repo_defaults = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))

    # Simulate GitHub Actions expanding unset vars/secrets as empty strings ""
    monkeypatch.setenv("EMAIL_ENABLED", "")
    monkeypatch.setenv("HIGH_ROI_THRESHOLD", "   ")
    monkeypatch.setenv("LLM_MODEL", "")
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("SMTP_PORT", "")

    cfg_fallback = get_default_raw_settings()
    assert cfg_fallback["email_enabled"] is bool(repo_defaults["email_enabled"])
    assert cfg_fallback["high_roi_threshold"] == int(repo_defaults["high_roi_threshold"])
    assert cfg_fallback["llm_model"] == repo_defaults["llm_model"]
    assert cfg_fallback["smtp_host"] == repo_defaults["smtp_host"]
    assert cfg_fallback["smtp_port"] == int(repo_defaults["smtp_port"])

    # Explicit non-empty Repository variables override repo defaults
    monkeypatch.setenv("EMAIL_ENABLED", "true")
    monkeypatch.setenv("HIGH_ROI_THRESHOLD", "88")
    monkeypatch.setenv("LLM_MODEL", "deepseek-reasoner")
    cfg_override = get_default_raw_settings()
    assert cfg_override["email_enabled"] is True
    assert cfg_override["high_roi_threshold"] == 88
    assert cfg_override["llm_model"] == "deepseek-reasoner"


def test_ac_fd004_002_multiline_multidelimiter_recipient_parsing_and_dedup(monkeypatch: pytest.MonkeyPatch) -> None:
    """AC-FD004-002: EMAIL_TO and EMAIL_TO_EXTRA support newlines, Chinese/English commas & semicolons with deduplication."""
    raw_primary = """
    user_alpha@qq.com
    user_beta@vip.qq.com，user_gamma@163.com；
    USER_ALPHA@qq.com; invalid_entry_without_at
    Display Name <team_lead@company.cn>
    """
    raw_extra = "extra_friend@qq.com, user_beta@vip.qq.com"

    parsed = parse_email_recipients(raw_primary, raw_extra)
    assert parsed == [
        "user_alpha@qq.com",
        "user_beta@vip.qq.com",
        "user_gamma@163.com",
        "team_lead@company.cn",
        "extra_friend@qq.com",
    ]

    monkeypatch.setenv("EMAIL_TO", "first@qq.com\nsecond@qq.com")
    monkeypatch.setenv("EMAIL_TO_EXTRA", "third@qq.com, first@qq.com")
    cfg = get_default_raw_settings()
    assert cfg["email_to"] == "first@qq.com, second@qq.com, third@qq.com"


@pytest.mark.asyncio
async def test_ac_fd004_003_notification_receipt_email_masking_and_clean_public_snapshots() -> None:
    """AC-FD004-003: SMTP delivery sends to full addresses while persisted detail masks private emails."""
    assert mask_email_address("yangnianlei01@qq.com") == "ya***01@qq.com"
    assert mask_email_address("abc@qq.com") == "a***c@qq.com"
    assert mask_email_address("xy@qq.com") == "x***@qq.com"

    captured_smtp: dict[str, Any] = {}

    class _FakeSMTPSSL:
        def __init__(self, host: str, port: int, timeout: int = 20) -> None:
            captured_smtp["host"] = host
            captured_smtp["port"] = port

        def __enter__(self) -> _FakeSMTPSSL:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def login(self, user: str, pwd: str) -> None:
            captured_smtp["login_user"] = user

        def sendmail(self, sender: str, recipients: list[str], msg_str: str) -> None:
            captured_smtp["recipients"] = recipients

    dispatcher = NotificationDispatcher(
        {
            "email_enabled": True,
            "smtp_host": "smtp.qq.com",
            "smtp_port": 465,
            "smtp_username": "sender_bot@qq.com",
            "smtp_password": "secret_auth_code",
            "smtp_use_ssl": True,
            "email_from": "sender_bot@qq.com",
            "email_to": "alice_private99@qq.com\nbob_secret88@vip.qq.com",
            "email_to_extra": "charlie_new77@qq.com",
        }
    )

    with patch("backend.notifiers.dispatcher.smtplib.SMTP_SSL", _FakeSMTPSSL):
        receipt = await dispatcher._send_smtp("测试标题", "<p>正文</p>", "digest")

    assert receipt["status"] == "sent"
    # Real SMTP transport received full unmasked addresses
    assert captured_smtp["recipients"] == [
        "alice_private99@qq.com",
        "bob_secret88@vip.qq.com",
        "charlie_new77@qq.com",
    ]
    # Persisted public receipt detail MUST NOT contain raw private addresses
    assert "alice_private99@qq.com" not in receipt["detail"]
    assert "bob_secret88@vip.qq.com" not in receipt["detail"]
    assert "al***99@qq.com" in receipt["detail"]
    assert "共 3 个收件邮箱" in receipt["detail"]

    # Scan all git-tracked static report JSON files to ensure zero raw email leaks in notification_results
    unmasked_email_re = re.compile(r"[A-Za-z0-9._%+-]{3,}@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    json_files = [STATIC_DATA_DIR / "latest.json", *sorted((STATIC_DATA_DIR / "reports").glob("*.json"))]
    for jf in json_files:
        if not jf.exists():
            continue
        payload = json.loads(jf.read_text(encoding="utf-8"))
        for nr in payload.get("notification_results", []):
            detail = str(nr.get("detail") or "")
            # Masked addresses have '***' right before '@', so unmasked regex must find zero raw emails
            assert unmasked_email_re.search(detail) is None, f"Unmasked email leaked in {jf.name}: {detail}"


def test_ac_fd004_004_github_actions_vars_workflow_and_settings_ui_guide() -> None:
    """AC-FD004-004: Workflow uses vars.* with secrets.* fallback & extra_email_to input, and UI shows 3-tier guide."""
    wf_path = PROJECT_ROOT / ".github" / "workflows" / "ai_opportunity_radar.yml"
    wf_text = wf_path.read_text(encoding="utf-8")
    assert "vars.EMAIL_ENABLED || secrets.EMAIL_ENABLED" in wf_text
    assert "vars.EMAIL_TO || secrets.EMAIL_TO" in wf_text
    assert "vars.LLM_MODEL || secrets.LLM_MODEL" in wf_text
    assert "extra_email_to:" in wf_text
    assert "EMAIL_TO_EXTRA:" in wf_text

    index_html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    assert "Repository variables" in index_html
    assert "Repository secrets" in index_html
    assert "config/radar_defaults.json" in index_html
    assert '<textarea id="cfg-email-to"' in index_html
