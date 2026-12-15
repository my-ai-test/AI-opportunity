from __future__ import annotations

import asyncio
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import logging
import smtplib
from typing import Any
import httpx

from backend.config import format_masked_recipients, parse_email_recipients
from backend.models import IntelligenceReport, MonetizationOpportunity
from backend.notifiers.email_renderer import (
    render_high_roi_alert_html,
    render_high_roi_markdown,
    render_markdown_digest,
    render_report_email_html,
)

logger = logging.getLogger(__name__)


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
                tasks.append(self._send_resend(subject, html_body, kind))
            elif ch == "email_smtp":
                tasks.append(self._send_smtp(subject, html_body, kind))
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

    async def _send_smtp(self, subject: str, html_body: str, kind: str) -> dict[str, Any]:
        recipients = self._resolved_recipients()

        def _blocking_send() -> None:
            host = self.s["smtp_host"]
            port = int(self.s.get("smtp_port") or 465)
            username = self.s["smtp_username"]
            password = self.s.get("smtp_password") or ""
            sender = self.s.get("email_from") or username

            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = sender
            msg["To"] = ", ".join(recipients)
            msg.attach(MIMEText(html_body, "html", "utf-8"))

            if self.s.get("smtp_use_ssl", True):
                with smtplib.SMTP_SSL(host, port, timeout=20) as server:
                    if password:
                        server.login(username, password)
                    server.sendmail(sender, recipients, msg.as_string())
            else:
                with smtplib.SMTP(host, port, timeout=20) as server:
                    server.starttls()
                    if password:
                        server.login(username, password)
                    server.sendmail(sender, recipients, msg.as_string())

        try:
            await asyncio.to_thread(_blocking_send)
            return {
                "channel": "email_smtp",
                "kind": kind,
                "status": "sent",
                "detail": f"已发送至 {format_masked_recipients(recipients)}",
            }
        except Exception as exc:
            logger.warning("SMTP send failed: %s", exc)
            return {"channel": "email_smtp", "kind": kind, "status": "error", "detail": str(exc)}

    async def _send_resend(self, subject: str, html_body: str, kind: str) -> dict[str, Any]:
        try:
            recipients = self._resolved_recipients()
            sender = self.s.get("email_from") or "AI Opportunity Radar <onboarding@resend.dev>"
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {self.s['resend_api_key']}"},
                    json={"from": sender, "to": recipients, "subject": subject, "html": html_body},
                )
                resp.raise_for_status()
            return {
                "channel": "email_resend",
                "kind": kind,
                "status": "sent",
                "detail": f"Resend 已投递至 {format_masked_recipients(recipients)}",
            }
        except Exception as exc:
            logger.warning("Resend failed: %s", exc)
            return {"channel": "email_resend", "kind": kind, "status": "error", "detail": str(exc)}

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
            return {"channel": "wecom", "kind": kind, "status": "error", "detail": str(exc)}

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
            return {"channel": "feishu", "kind": kind, "status": "error", "detail": str(exc)}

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
            return {"channel": "dingtalk", "kind": kind, "status": "error", "detail": str(exc)}

    async def _send_serverchan(self, subject: str, md_body: str, kind: str) -> dict[str, Any]:
        key = self.s["serverchan_sendkey"]
        url = f"https://sctapi.ftqq.com/{key}.send"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(url, data={"title": subject[:100], "desp": md_body})
                resp.raise_for_status()
            return {"channel": "serverchan", "kind": kind, "status": "sent", "detail": "Server酱微信消息已送达"}
        except Exception as exc:
            return {"channel": "serverchan", "kind": kind, "status": "error", "detail": str(exc)}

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
            return {"channel": "pushplus", "kind": kind, "status": "error", "detail": str(exc)}
