from __future__ import annotations

import asyncio
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid
import html as html_lib
import logging
import re
import smtplib
from typing import Any
import httpx

from backend.config import format_masked_recipients, mask_email_address, parse_email_recipients
from backend.models import IntelligenceReport, MonetizationOpportunity
from backend.notifiers.email_renderer import (
    render_high_roi_alert_html,
    render_high_roi_markdown,
    render_markdown_digest,
    render_report_email_html,
)

logger = logging.getLogger(__name__)

_EMAIL_TOKEN_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_HTML_BLOCK_BREAK_RE = re.compile(r"</(?:p|div|tr|li|h[1-6]|table|section|article)>|<br\s*/?>", re.IGNORECASE)
_HTML_STRIP_STYLE_RE = re.compile(r"<(?:style|script)\b[^>]*>.*?</(?:style|script)>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def sanitize_privacy_in_detail(detail_text: str) -> str:
    """Masks any raw email addresses inside SMTP/HTTP error strings so public JSON snapshots never leak PII."""
    if not detail_text:
        return ""
    return _EMAIL_TOKEN_RE.sub(lambda m: mask_email_address(m.group(0)), str(detail_text))


def normalize_smtp_credentials(host: str, username: str, email_from: str = "") -> tuple[str, str]:
    """
    Normalizes SMTP login username and envelope/header sender address:
    - For QQ Mail / Foxmail (`smtp.qq.com`, `smtp.exmail.qq.com`, `smtp.foxmail.com`), pure numeric QQ IDs
      without `@` are automatically completed to `<qq>@qq.com`.
    - Enforces `MAIL FROM` compatibility with QQ Mail's strict `sender == authorized user` rule when
      `email_from` is empty or invalid, avoiding `501/550` rejection and downstream silent MDA drops.
    """
    clean_host = (host or "").strip().lower()
    clean_user = (username or "").strip()
    clean_from = (email_from or "").strip()

    is_qq_family = ("qq.com" in clean_host) or ("foxmail.com" in clean_host)
    if is_qq_family and clean_user and "@" not in clean_user:
        login_user = f"{clean_user}@qq.com"
    else:
        login_user = clean_user

    if clean_from and "@" in clean_from:
        if is_qq_family and not clean_from.lower().endswith(("@qq.com", "@vip.qq.com", "@foxmail.com")):
            sender_addr = login_user
        else:
            sender_addr = clean_from
    else:
        sender_addr = login_user

    return login_user, sender_addr


def html_to_plain_text_fallback(html_body: str, md_hint: str = "") -> str:
    """Produces a clean plain-text companion part for `multipart/alternative` anti-spam compliance."""
    if md_hint and md_hint.strip():
        return md_hint.strip()
    cleaned = _HTML_STRIP_STYLE_RE.sub("", html_body or "")
    cleaned = _HTML_BLOCK_BREAK_RE.sub("\n", cleaned)
    cleaned = _HTML_TAG_RE.sub("", cleaned)
    cleaned = html_lib.unescape(cleaned)
    lines = [ln.strip() for ln in cleaned.splitlines()]
    compact = "\n".join(ln for ln in lines if ln)
    return compact[:12000] if compact else "AI 机会雷达最新研报已生成，请使用支持 HTML 的邮件客户端或访问在线看板查看。"


def build_rfc5322_mime_message(
    *,
    subject: str,
    sender_addr: str,
    recipient_addr: str | list[str],
    html_body: str,
    plain_body: str = "",
    sender_display_name: str = "AI 机会雷达",
) -> MIMEMultipart:
    """
    Constructs a strictly RFC 5322 / RFC 2047 compliant `multipart/alternative` message with
    `Date`, `Message-ID`, encoded `From`/`Subject`, `To`, and `text/plain` + `text/html` parts
    to prevent overseas CI runner IP emails from being silently dropped or spam-foldered by QQ Mail.
    """
    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(subject, "utf-8").encode()
    msg["From"] = formataddr((Header(sender_display_name, "utf-8").encode(), sender_addr))
    to_header = ", ".join(recipient_addr) if isinstance(recipient_addr, list) else recipient_addr
    msg["To"] = to_header
    msg["Date"] = formatdate(localtime=True)
    sender_domain = sender_addr.partition("@")[2].strip() or "qq.com"
    msg["Message-ID"] = make_msgid(domain=sender_domain)
    msg["X-Mailer"] = "AI-Opportunity-Radar/1.0"

    text_content = html_to_plain_text_fallback(html_body, md_hint=plain_body)
    msg.attach(MIMEText(text_content, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    return msg


class NotificationDispatcher:
    """Dispatches periodic reports and urgent High-ROI alerts across Email and Chinese IM channels."""

    def __init__(self, settings: dict[str, Any]) -> None:
        self.s = settings
        self.app_url = settings.get("public_app_url") or "http://localhost:8000"

    def _resolved_recipients(self) -> list[str]:
        return parse_email_recipients(
            str(self.s.get("email_to") or ""),
            str(self.s.get("email_to_extra") or ""),
        )

    def configured_channels(self) -> list[str]:
        channels: list[str] = []
        if self.s.get("email_enabled") and self._resolved_recipients():
            if self.s.get("resend_api_key"):
                channels.append("email_resend")
            elif self.s.get("smtp_host") and self.s.get("smtp_username"):
                channels.append("email_smtp")
        if self.s.get("wecom_webhook_url"):
            channels.append("wecom")
        if self.s.get("feishu_webhook_url"):
            channels.append("feishu")
        if self.s.get("dingtalk_webhook_url"):
            channels.append("dingtalk")
        if self.s.get("serverchan_sendkey"):
            channels.append("serverchan")
        if self.s.get("pushplus_token"):
            channels.append("pushplus")
        return channels

    async def dispatch_custom_message(
        self,
        *,
        subject: str,
        html_body: str,
        md_body: str,
        kind: str = "custom_alert",
    ) -> list[dict[str, Any]]:
        if not self.configured_channels():
            return [
                {
                    "channel": "local_archive",
                    "kind": kind,
                    "status": "skipped",
                    "detail": "未配置外部邮件或 Webhook 密钥，消息已归档至在线看板",
                }
            ]
        return await self._broadcast(subject=subject, html_body=html_body, md_body=md_body, kind=kind)

    async def dispatch_report(
        self,
        report: IntelligenceReport,
        already_alerted_fps: set[str],
        force_test: bool = False,
        ledger_summary: Any | None = None,
        payable_leads: list[Any] | None = None,
    ) -> tuple[list[dict[str, Any]], list[MonetizationOpportunity]]:
        """
        Sends periodic digest AND (if enabled) urgent High-ROI alert for newly discovered top plays.
        Returns (delivery_results, newly_alerted_opportunities).
        """
        channels = self.configured_channels()
        results: list[dict[str, Any]] = []

        threshold = int(self.s.get("high_roi_threshold") or 82)
        new_high_roi = [
            opp
            for opp in report.opportunities
            if opp.roi_score >= threshold and (force_test or opp.fingerprint not in already_alerted_fps)
        ]

        if not channels:
            results.append(
                {
                    "channel": "local_archive",
                    "kind": "digest",
                    "status": "skipped",
                    "detail": "未配置外部邮件或 Webhook 密钥，报告已归档至手机端 PWA 看板（可在「推送设置」一键开启）",
                }
            )
            return results, []

        subject = f"【AI机会雷达】{report.title}（高ROI机会 {report.high_roi_count} 个）"
        html_body = render_report_email_html(
            report,
            self.app_url,
            ledger_summary=ledger_summary,
            payable_leads=payable_leads,
        )
        md_body = render_markdown_digest(
            report,
            self.app_url,
            ledger_summary=ledger_summary,
            payable_leads=payable_leads,
        )

        digest_results = await self._broadcast(subject=subject, html_body=html_body, md_body=md_body, kind="digest")
        results.extend(digest_results)

        alert_sent_opps: list[MonetizationOpportunity] = []
        if self.s.get("enable_high_roi_alert", True) and new_high_roi:
            alert_subject = f"⚡【高ROI变现加急提醒】发现 {len(new_high_roi)} 个 ≥{threshold} 分自动变现新机会"
            alert_html = render_high_roi_alert_html(new_high_roi, threshold, self.app_url)
            alert_md = render_high_roi_markdown(new_high_roi, threshold, self.app_url)
            alert_results = await self._broadcast(
                subject=alert_subject, html_body=alert_html, md_body=alert_md, kind="high_roi_alert"
            )
            results.extend(alert_results)
            if any(r["status"] == "sent" for r in alert_results):
                alert_sent_opps = new_high_roi

        return results, alert_sent_opps

    async def _broadcast(
        self, *, subject: str, html_body: str, md_body: str, kind: str
    ) -> list[dict[str, Any]]:
        tasks = []
        channels = self.configured_channels()
        for ch in channels:
            if ch == "email_resend":
                tasks.append(self._send_resend(subject, html_body, kind, md_body=md_body))
            elif ch == "email_smtp":
                tasks.append(self._send_smtp(subject, html_body, kind, md_body=md_body))
            elif ch == "wecom":
                tasks.append(self._send_wecom(md_body, kind))
            elif ch == "feishu":
                tasks.append(self._send_feishu(subject, md_body, kind))
            elif ch == "dingtalk":
                tasks.append(self._send_dingtalk(subject, md_body, kind))
            elif ch == "serverchan":
                tasks.append(self._send_serverchan(subject, md_body, kind))
            elif ch == "pushplus":
                tasks.append(self._send_pushplus(subject, html_body, kind))

        return list(await asyncio.gather(*tasks))

    async def _send_smtp(self, subject: str, html_body: str, kind: str, md_body: str = "") -> dict[str, Any]:
        recipients = self._resolved_recipients()
        host = str(self.s.get("smtp_host") or "").strip()
        configured_port = int(self.s.get("smtp_port") or 465)
        raw_username = str(self.s.get("smtp_username") or "").strip()
        password = str(self.s.get("smtp_password") or "")
        raw_from = str(self.s.get("email_from") or "").strip()
        prefer_ssl = bool(self.s.get("smtp_use_ssl", configured_port == 465))

        login_user, sender_addr = normalize_smtp_credentials(host, raw_username, raw_from)

        def _send_via_transport(use_ssl: bool, port: int) -> tuple[list[str], list[str]]:
            delivered: list[str] = []
            failures: list[str] = []

            def _deliver_all(server: smtplib.SMTP) -> None:
                if password:
                    server.login(login_user, password)
                batch_msg = build_rfc5322_mime_message(
                    subject=subject,
                    sender_addr=sender_addr,
                    recipient_addr=recipients,
                    html_body=html_body,
                    plain_body=md_body,
                )
                try:
                    refused = server.sendmail(sender_addr, recipients, batch_msg.as_string()) or {}
                    for rcpt in recipients:
                        if rcpt in refused:
                            failures.append(
                                f"{mask_email_address(rcpt)} 拒收: {sanitize_privacy_in_detail(str(refused[rcpt]))}"
                            )
                        else:
                            delivered.append(rcpt)
                except (
                    smtplib.SMTPRecipientsRefused,
                    smtplib.SMTPDataError,
                ) as batch_exc:
                    if len(recipients) <= 1:
                        failures.append(sanitize_privacy_in_detail(str(batch_exc)))
                        return
                    # Fallback to isolated per-recipient envelopes so 1 bad address cannot block others
                    for rcpt in recipients:
                        single_msg = build_rfc5322_mime_message(
                            subject=subject,
                            sender_addr=sender_addr,
                            recipient_addr=rcpt,
                            html_body=html_body,
                            plain_body=md_body,
                        )
                        try:
                            r_refused = server.sendmail(sender_addr, [rcpt], single_msg.as_string()) or {}
                            if r_refused:
                                failures.append(
                                    f"{mask_email_address(rcpt)} 拒收: {sanitize_privacy_in_detail(str(r_refused))}"
                                )
                            else:
                                delivered.append(rcpt)
                        except (
                            smtplib.SMTPRecipientsRefused,
                            smtplib.SMTPDataError,
                            smtplib.SMTPSenderRefused,
                        ) as rcpt_exc:
                            failures.append(
                                f"{mask_email_address(rcpt)} 失败: {sanitize_privacy_in_detail(str(rcpt_exc))}"
                            )

            if use_ssl:
                with smtplib.SMTP_SSL(host, port, timeout=25) as server:
                    if hasattr(server, "ehlo"):
                        server.ehlo()
                    _deliver_all(server)
            else:
                with smtplib.SMTP(host, port, timeout=25) as server:
                    if hasattr(server, "ehlo"):
                        server.ehlo()
                    server.starttls()
                    if hasattr(server, "ehlo"):
                        server.ehlo()
                    _deliver_all(server)

            return delivered, failures

        def _blocking_send_with_failover() -> tuple[list[str], list[str], str]:
            try:
                ok_list, err_list = _send_via_transport(prefer_ssl, configured_port)
                transport_tag = f"{'SSL' if prefer_ssl else 'STARTTLS'}:{configured_port}"
                return ok_list, err_list, transport_tag
            except smtplib.SMTPAuthenticationError:
                # Never retry wrong password on another port to avoid triggering QQ account lockouts
                raise
            except (OSError, smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected) as primary_exc:
                if prefer_ssl and configured_port == 465:
                    logger.warning(
                        "SMTP SSL:465 connection failed (%s), retrying via STARTTLS:587...",
                        sanitize_privacy_in_detail(str(primary_exc)),
                    )
                    ok_list, err_list = _send_via_transport(False, 587)
                    return ok_list, err_list, "STARTTLS:587(failover)"
                raise

        try:
            delivered_rcpts, failed_details, transport_used = await asyncio.to_thread(_blocking_send_with_failover)
            if delivered_rcpts and not failed_details:
                return {
                    "channel": "email_smtp",
                    "kind": kind,
                    "status": "sent",
                    "detail": f"已发送至 {format_masked_recipients(delivered_rcpts)} [{transport_used}]",
                }
            if delivered_rcpts and failed_details:
                return {
                    "channel": "email_smtp",
                    "kind": kind,
                    "status": "sent",
                    "detail": (
                        f"已发送至 {format_masked_recipients(delivered_rcpts)} [{transport_used}]；"
                        f"部分异常({len(failed_details)}): {'; '.join(failed_details)}"
                    ),
                }
            err_summary = "; ".join(failed_details) if failed_details else "全部收件人投递未成功"
            logger.warning("SMTP delivery rejected for all recipients: %s", err_summary)
            return {
                "channel": "email_smtp",
                "kind": kind,
                "status": "error",
                "detail": sanitize_privacy_in_detail(err_summary),
            }
        except Exception as exc:
            clean_err = sanitize_privacy_in_detail(str(exc))
            logger.warning("SMTP send failed: %s", clean_err)
            return {"channel": "email_smtp", "kind": kind, "status": "error", "detail": clean_err}

    async def _send_resend(self, subject: str, html_body: str, kind: str, md_body: str = "") -> dict[str, Any]:
        try:
            recipients = self._resolved_recipients()
            sender = self.s.get("email_from") or "AI Opportunity Radar <onboarding@resend.dev>"
            plain_text = html_to_plain_text_fallback(html_body, md_hint=md_body)
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {self.s['resend_api_key']}"},
                    json={
                        "from": sender,
                        "to": recipients,
                        "subject": subject,
                        "html": html_body,
                        "text": plain_text,
                    },
                )
                resp.raise_for_status()
            return {
                "channel": "email_resend",
                "kind": kind,
                "status": "sent",
                "detail": f"Resend 已投递至 {format_masked_recipients(recipients)}",
            }
        except Exception as exc:
            clean_err = sanitize_privacy_in_detail(str(exc))
            logger.warning("Resend failed: %s", clean_err)
            return {"channel": "email_resend", "kind": kind, "status": "error", "detail": clean_err}

    async def _send_wecom(self, md_body: str, kind: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    self.s["wecom_webhook_url"],
                    json={"msgtype": "markdown", "markdown": {"content": md_body[:3900]}},
                )
                resp.raise_for_status()
            return {"channel": "wecom", "kind": kind, "status": "sent", "detail": "企业微信机器人推送成功"}
        except Exception as exc:
            return {"channel": "wecom", "kind": kind, "status": "error", "detail": sanitize_privacy_in_detail(str(exc))}

    async def _send_feishu(self, subject: str, md_body: str, kind: str) -> dict[str, Any]:
        header_color = "orange" if kind == "high_roi_alert" else "turquoise"
        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {"title": {"tag": "plain_text", "content": subject}, "template": header_color},
                "elements": [{"tag": "markdown", "content": md_body[:3800]}],
            },
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(self.s["feishu_webhook_url"], json=payload)
                resp.raise_for_status()
            return {"channel": "feishu", "kind": kind, "status": "sent", "detail": "飞书卡片消息推送成功"}
        except Exception as exc:
            return {"channel": "feishu", "kind": kind, "status": "error", "detail": sanitize_privacy_in_detail(str(exc))}

    async def _send_dingtalk(self, subject: str, md_body: str, kind: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    self.s["dingtalk_webhook_url"],
                    json={"msgtype": "markdown", "markdown": {"title": subject, "text": md_body[:3800]}},
                )
                resp.raise_for_status()
            return {"channel": "dingtalk", "kind": kind, "status": "sent", "detail": "钉钉群机器人推送成功"}
        except Exception as exc:
            return {"channel": "dingtalk", "kind": kind, "status": "error", "detail": sanitize_privacy_in_detail(str(exc))}

    async def _send_serverchan(self, subject: str, md_body: str, kind: str) -> dict[str, Any]:
        key = self.s["serverchan_sendkey"]
        url = f"https://sctapi.ftqq.com/{key}.send"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(url, data={"title": subject[:100], "desp": md_body})
                resp.raise_for_status()
            return {"channel": "serverchan", "kind": kind, "status": "sent", "detail": "Server酱微信消息已送达"}
        except Exception as exc:
            return {"channel": "serverchan", "kind": kind, "status": "error", "detail": sanitize_privacy_in_detail(str(exc))}

    async def _send_pushplus(self, subject: str, html_body: str, kind: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://www.pushplus.plus/send",
                    json={
                        "token": self.s["pushplus_token"],
                        "title": subject[:100],
                        "content": html_body,
                        "template": "html",
                    },
                )
                resp.raise_for_status()
            return {"channel": "pushplus", "kind": kind, "status": "sent", "detail": "PushPlus 微信推送成功"}
        except Exception as exc:
            return {"channel": "pushplus", "kind": kind, "status": "error", "detail": sanitize_privacy_in_detail(str(exc))}
