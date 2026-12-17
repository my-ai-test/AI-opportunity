from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from email import message_from_string
import json
from pathlib import Path
import re
import shutil
import smtplib
import subprocess
import sys
from typing import Any

import pytest

from backend.cli import has_report_been_sent_today
from backend.notifiers.dispatcher import (
    NotificationDispatcher,
    build_rfc5322_mime_message,
    normalize_smtp_credentials,
    sanitize_privacy_in_detail,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
BEIJING_TZ = timezone(timedelta(hours=8))


def test_ac_fd016_001_qq_smtp_rfc5322_headers_plain_fallback_partial_refusal_and_587_failover(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    AC-FD016-001:
    1) Pure numeric QQ IDs (`"82123456"`) auto-normalize to `"82123456@qq.com"` on `smtp.qq.com`, and mismatched
       non-QQ `email_from` aligns to `login_user` to prevent QQ Mail `501/550` or downstream silent MDA drop.
    2) Generated MIME messages contain RFC 5322 `Date`, `Message-ID`, encoded `From`/`Subject`, individual `To`,
       and BOTH `text/plain` + `text/html` parts.
    3) Partial recipient refusal (`sendmail` returning non-empty `refused` for 1 of 3 addresses) does not block
       the other 2 recipients and masks PII in `detail`; `465` SSL connection failure automatically fails over
       to `587` STARTTLS.
    """
    login_u, sender_a = normalize_smtp_credentials("smtp.qq.com", "82123456", "")
    assert login_u == "82123456@qq.com"
    assert sender_a == "82123456@qq.com"

    login_u2, sender_a2 = normalize_smtp_credentials("smtp.qq.com", "82123456@qq.com", "wrong@gmail.com")
    assert login_u2 == "82123456@qq.com"
    assert sender_a2 == "82123456@qq.com"

    # Privacy sanitizer masks raw QQ email addresses inside error strings
    masked_err = sanitize_privacy_in_detail("{'secretuser@qq.com': (550, b'Mailbox unavailable')}")
    assert "secretuser@qq.com" not in masked_err
    assert "@qq.com" in masked_err

    # Inspect raw RFC 5322 MIME structure
    mime_msg = build_rfc5322_mime_message(
        subject="【AI机会雷达】每日早报测试",
        sender_addr="82123456@qq.com",
        recipient_addr="target01@vip.qq.com",
        html_body="<html><body><h1>早报标题</h1><p>核心商机正文</p></body></html>",
        plain_body="早报标题\n核心商机正文",
    )
    parsed = message_from_string(mime_msg.as_string())
    assert parsed["Date"]
    assert parsed["Message-ID"] and "@qq.com>" in parsed["Message-ID"]
    assert parsed["To"] == "target01@vip.qq.com"
    assert "82123456@qq.com" in parsed["From"]
    content_types = [part.get_content_type() for part in parsed.walk()]
    assert "text/plain" in content_types
    assert "text/html" in content_types

    # Simulate 465 SSL timeout -> automatic 587 STARTTLS failover + 1 of 3 recipients refused
    sent_envelopes: list[tuple[str, list[str], str]] = []
    attempted_transports: list[tuple[str, int]] = []

    class FakeSmtpSslFail:
        def __init__(self, host: str, port: int, timeout: int = 25) -> None:
            attempted_transports.append(("SSL", port))
            raise TimeoutError("465 SSL handshake timed out from overseas runner")

    class FakeSmtpStartTlsOk:
        def __init__(self, host: str, port: int, timeout: int = 25) -> None:
            attempted_transports.append(("STARTTLS", port))
            self.logged_in: tuple[str, str] | None = None
            self.tls_started = False

        def __enter__(self) -> FakeSmtpStartTlsOk:
            return self

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        def ehlo(self) -> None:
            return None

        def starttls(self) -> None:
            self.tls_started = True

        def login(self, user: str, pwd: str) -> None:
            assert self.tls_started is True
            self.logged_in = (user, pwd)

        def sendmail(self, from_addr: str, to_addrs: list[str], msg_str: str) -> dict[str, Any]:
            assert self.logged_in == ("82123456@qq.com", "qq_auth_code_16ch")
            if len(to_addrs) > 1 and "badbox99@qq.com" in to_addrs:
                raise smtplib.SMTPRecipientsRefused({"badbox99@qq.com": (550, b"550 Mailbox not found")})
            rcpt = to_addrs[0]
            if rcpt == "badbox99@qq.com":
                return {rcpt: (550, b"550 Mailbox not found")}
            sent_envelopes.append((from_addr, list(to_addrs), msg_str))
            return {}

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSmtpSslFail)
    monkeypatch.setattr(smtplib, "SMTP", FakeSmtpStartTlsOk)

    dispatcher = NotificationDispatcher(
        {
            "email_enabled": True,
            "smtp_host": "smtp.qq.com",
            "smtp_port": 465,
            "smtp_use_ssl": True,
            "smtp_username": "82123456",
            "smtp_password": "qq_auth_code_16ch",
            "email_from": "",
            "email_to": "useralpha@qq.com, badbox99@qq.com, userbeta@vip.qq.com",
            "public_app_url": "https://my-ai-test.github.io/AI-opportunity/",
        }
    )

    results = asyncio.run(
        dispatcher.dispatch_custom_message(
            subject="【AI机会雷达】测试投递",
            html_body="<p>正文 HTML</p>",
            md_body="正文 Markdown",
            kind="digest",
        )
    )
    assert attempted_transports == [("SSL", 465), ("STARTTLS", 587)]
    assert len(sent_envelopes) == 2
    assert [env[1] for env in sent_envelopes] == [["useralpha@qq.com"], ["userbeta@vip.qq.com"]]
    assert len(results) == 1
    res0 = results[0]
    assert res0["status"] == "sent"
    assert "STARTTLS:587(failover)" in res0["detail"]
    assert "部分异常(1)" in res0["detail"]
    # Zero raw unmasked email address leakage in detail
    assert "useralpha@qq.com" not in res0["detail"]
    assert "badbox99@qq.com" not in res0["detail"]
    assert "userbeta@vip.qq.com" not in res0["detail"]


def test_ac_fd016_002_dual_slot_watchdog_skip_if_sent_today_and_cli_notify_resend(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    AC-FD016-002:
    1) `has_report_been_sent_today` and `backend.cli run --skip-if-sent-today` idempotently skip within <2s when
       today's Beijing-date report already has `status == "sent"` and zero email errors, but DO NOT skip if
       previous email errored or date was yesterday.
    2) `backend.cli notify --latest --strict` fails with exit code 1 when no channels are configured, and succeeds
       in resending the latest report + updating `latest.json` `notification_results` when configured.
    """
    iso_static = tmp_path / "static_watchdog"
    shutil.copytree(REPO_ROOT / "frontend" / "data", iso_static)
    latest_file = iso_static / "latest.json"

    today_bj = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
    yesterday_bj = (datetime.now(BEIJING_TZ) - timedelta(days=1)).strftime("%Y-%m-%d")

    # Case 1: Today's report already sent cleanly -> skipped == True
    data = json.loads(latest_file.read_text(encoding="utf-8"))
    data["generated_at"] = f"{today_bj} 06:45 (UTC+8)"
    data["notification_results"] = [
        {"channel": "email_smtp", "kind": "digest", "status": "sent", "detail": "已发送至 ya***01@qq.com"}
    ]
    latest_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    sent_ok, meta_ok = has_report_been_sent_today(iso_static)
    assert sent_ok is True
    assert "email_smtp" in meta_ok["sent_channels"]

    skip_proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "run",
            "--skip-if-sent-today",
            "--static-dir",
            str(iso_static),
            "--db-path",
            str(tmp_path / "wd.sqlite3"),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    skip_json = json.loads(skip_proc.stdout.strip().splitlines()[-1])
    assert skip_json["skipped"] is True
    assert skip_json["reason"] == "already_sent_today"

    # Case 2: Today's report generated, ServerChan sent, BUT email_smtp errored -> must NOT skip!
    data["notification_results"] = [
        {"channel": "email_smtp", "kind": "digest", "status": "error", "detail": "timeout"},
        {"channel": "serverchan", "kind": "digest", "status": "sent", "detail": "ok"},
    ]
    latest_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    sent_err, meta_err = has_report_been_sent_today(iso_static)
    assert sent_err is False
    assert meta_err["reason"] == "previous_email_delivery_errored"

    # Case 3: Yesterday's report -> must NOT skip
    data["generated_at"] = f"{yesterday_bj} 06:45 (UTC+8)"
    data["notification_results"] = [
        {"channel": "email_smtp", "kind": "digest", "status": "sent", "detail": "ok"}
    ]
    latest_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    sent_old, meta_old = has_report_been_sent_today(iso_static)
    assert sent_old is False
    assert meta_old["reason"] == "not_generated_today"

    # Case 4: `cli notify --latest --strict` with zero channels -> exit code 1
    clean_env = {
        "PATH": subprocess.os.environ.get("PATH", ""),
        "PYTHONPATH": str(REPO_ROOT),
        "EMAIL_ENABLED": "false",
        "EMAIL_TO": "",
        "SMTP_USERNAME": "",
        "SMTP_PASSWORD": "",
        "RESEND_API_KEY": "",
        "SERVERCHAN_SENDKEY": "",
    }
    fail_notify = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "notify",
            "--latest",
            "--strict",
            "--static-dir",
            str(iso_static),
            "--db-path",
            str(tmp_path / "notify_empty.sqlite3"),
        ],
        cwd=str(REPO_ROOT),
        env=clean_env,
        capture_output=True,
        text=True,
    )
    assert fail_notify.returncode == 1

    # Case 5: In-process `_async_run_notify_cli` with mocked SMTP sends & persists receipt into latest.json
    import argparse
    from backend.cli import _async_run_notify_cli

    captured_subjects: list[str] = []

    class LocalMockSmtpSsl:
        def __init__(self, host: str, port: int, timeout: int = 25) -> None:
            pass

        def __enter__(self) -> LocalMockSmtpSsl:
            return self

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        def ehlo(self) -> None:
            return None

        def login(self, user: str, pwd: str) -> None:
            return None

        def sendmail(self, from_addr: str, to_addrs: list[str], msg_str: str) -> dict[str, Any]:
            captured_subjects.extend(to_addrs)
            return {}

    monkeypatch.setattr(smtplib, "SMTP_SSL", LocalMockSmtpSsl)
    monkeypatch.setenv("EMAIL_ENABLED", "true")
    monkeypatch.setenv("SMTP_HOST", "smtp.qq.com")
    monkeypatch.setenv("SMTP_PORT", "465")
    monkeypatch.setenv("SMTP_USERNAME", "888888@qq.com")
    monkeypatch.setenv("SMTP_PASSWORD", "mock_auth_code")
    monkeypatch.setenv("EMAIL_TO", "alpha11@qq.com, beta22@vip.qq.com")

    rc = asyncio.run(
        _async_run_notify_cli(
            argparse.Namespace(
                latest=True,
                test=False,
                strict=True,
                db_path=str(tmp_path / "notify_ok.sqlite3"),
                static_dir=str(iso_static),
            )
        )
    )
    assert rc == 0
    assert "alpha11@qq.com" in captured_subjects
    assert "beta22@vip.qq.com" in captured_subjects
    refreshed_latest = json.loads(latest_file.read_text(encoding="utf-8"))
    assert any(
        r["channel"] == "email_smtp" and r["status"] == "sent"
        for r in refreshed_latest["notification_results"]
    )


def test_ac_fd016_003_beachhead_patrol_delta_email_alert_and_workflow_audit_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    AC-FD016-003:
    1) `beachhead patrol --notify-on-delta` dispatches email via `NotificationDispatcher` when `has_material_delta == True`,
       and stays quiet on a second consecutive run with zero delta (`has_material_delta == False`).
    2) `ai_opportunity_radar.yml` avoids `00:xx UTC` congestion and configures dual morning crons + `--skip-if-sent-today`,
       `feishu_beachhead_patrol.yml` configures `SMTP_PASSWORD` + `--notify-on-delta`, and `audit --strict` passes 12/12.
    """
    import argparse
    from backend.cli import _async_run_beachhead_cli

    patrol_mails: list[str] = []

    class PatrolMockSmtpSsl:
        def __init__(self, host: str, port: int, timeout: int = 25) -> None:
            pass

        def __enter__(self) -> PatrolMockSmtpSsl:
            return self

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        def ehlo(self) -> None:
            return None

        def login(self, user: str, pwd: str) -> None:
            return None

        def sendmail(self, from_addr: str, to_addrs: list[str], msg_str: str) -> dict[str, Any]:
            patrol_mails.append(to_addrs[0])
            return {}

    monkeypatch.setattr(smtplib, "SMTP_SSL", PatrolMockSmtpSsl)
    monkeypatch.setenv("EMAIL_ENABLED", "true")
    monkeypatch.setenv("SMTP_HOST", "smtp.qq.com")
    monkeypatch.setenv("SMTP_PORT", "465")
    monkeypatch.setenv("SMTP_USERNAME", "999999@qq.com")
    monkeypatch.setenv("SMTP_PASSWORD", "mock_auth")
    monkeypatch.setenv("EMAIL_TO", "subscriber01@qq.com")

    patrol_static = tmp_path / "patrol_static"
    patrol_static.mkdir(parents=True, exist_ok=True)
    patrol_args = argparse.Namespace(
        beachhead_action="patrol",
        static_dir=str(patrol_static),
        wedge="cross_border_ecom",
        query="",
        offline=True,
        init_feishu_schema=False,
        warroom_schema=False,
        sync_feishu_bitable=False,
        only_on_change=True,
        notify_on_delta=True,
        push_webhook="",
        archive_deliveries=False,
    )

    # First run on empty static_dir -> material delta == True -> sends 1 email
    rc1 = asyncio.run(_async_run_beachhead_cli(patrol_args))
    assert rc1 == 0
    assert len(patrol_mails) == 1

    # Second immediate offline run -> zero delta -> sends 0 additional emails!
    rc2 = asyncio.run(_async_run_beachhead_cli(patrol_args))
    assert rc2 == 0
    assert len(patrol_mails) == 1

    # Workflow & 12-check strict audit verification
    radar_wf = (REPO_ROOT / ".github" / "workflows" / "ai_opportunity_radar.yml").read_text(encoding="utf-8")
    patrol_wf = (REPO_ROOT / ".github" / "workflows" / "feishu_beachhead_patrol.yml").read_text(encoding="utf-8")
    assert re.search(r'cron:\s*["\']\d+\s+0\s+\*', radar_wf) is None
    assert len(re.findall(r'-\s*cron:\s*["\']', radar_wf)) >= 2
    assert "--skip-if-sent-today" in radar_wf
    assert "resend_only" in radar_wf
    assert "--notify-on-delta" in patrol_wf
    assert "SMTP_PASSWORD" in patrol_wf

    audit_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert audit_proc.returncode == 0, f"Strict audit failed: {audit_proc.stdout}\n{audit_proc.stderr}"
    payload = json.loads(audit_proc.stdout)
    assert payload["passed"] is True
    assert payload["score"] == 100
    assert payload["total_checks"] >= 12
    assert payload["passed_checks"] == payload["total_checks"]
    assert payload["gaps"] == []
