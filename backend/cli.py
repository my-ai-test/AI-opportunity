from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timedelta, timezone
import html
import json
import logging
from pathlib import Path
import sys
import tempfile
from typing import Any

from backend.agents.orchestrator import DualAgentOrchestrator
from backend.config import DB_PATH, STATIC_DATA_DIR, get_default_raw_settings
from backend.database import Database
from backend.ledger.service import RevenueLedgerService
from backend.marketplace.service import MarketplaceService
from backend.models import (
    CloudDeliveryRecord,
    LeadCrmUpdateRequest,
    LedgerEntryCreateRequest,
    StudioLiveExecuteRequest,
)
from backend.notifiers.dispatcher import NotificationDispatcher
from backend.studio.lead_crm import LeadConversionService
from backend.studio.live_executor import ScenarioLiveExecutor
from backend.studio.packager import ExecutionStudioService

BEIJING_TZ = timezone(timedelta(hours=8))


def _now_bj_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def has_report_been_sent_today(
    static_dir: Path,
    *,
    now_bj: datetime | None = None,
) -> tuple[bool, dict[str, Any]]:
    """
    Idempotent morning watchdog guard:
    Returns `(True, meta)` iff `static_dir / "latest.json"` was already generated on today's Beijing date
    (`YYYY-MM-DD`), has at least one `status == "sent"` external delivery receipt, and has zero email errors.
    """
    today_str = (now_bj or datetime.now(BEIJING_TZ)).strftime("%Y-%m-%d")
    latest_path = static_dir / "latest.json"
    if not latest_path.exists():
        return False, {"today_bj": today_str, "reason": "latest_json_missing"}

    try:
        payload = json.loads(latest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, {"today_bj": today_str, "reason": f"latest_json_corrupt:{exc}"}

    gen_at = str(payload.get("generated_at") or "").strip()
    if not gen_at.startswith(today_str):
        return False, {"today_bj": today_str, "latest_generated_at": gen_at, "reason": "not_generated_today"}

    results = payload.get("notification_results") or []
    sent_channels = [
        str(r.get("channel") or "")
        for r in results
        if isinstance(r, dict) and r.get("status") == "sent"
    ]
    email_errors = [
        str(r.get("detail") or "")
        for r in results
        if isinstance(r, dict)
        and str(r.get("channel") or "").startswith("email_")
        and r.get("status") == "error"
    ]
    if email_errors:
        return False, {
            "today_bj": today_str,
            "report_id": payload.get("id"),
            "latest_generated_at": gen_at,
            "reason": "previous_email_delivery_errored",
        }
    if not sent_channels:
        return False, {
            "today_bj": today_str,
            "report_id": payload.get("id"),
            "latest_generated_at": gen_at,
            "reason": "no_sent_channel_recorded",
        }

    return True, {
        "today_bj": today_str,
        "report_id": payload.get("id"),
        "latest_generated_at": gen_at,
        "sent_channels": list(dict.fromkeys(sent_channels)),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="AI Opportunity Radar Dual-Agent, Cloud Delivery, CRM & Zero-Gap Readiness CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Execute Dual-Agent intelligence & monetization pipeline once")
    run_p.add_argument("--period", choices=["daily", "weekly", "manual"], default="daily")
    run_p.add_argument("--no-notify", action="store_true", help="Skip external email/webhook notifications")
    run_p.add_argument("--export-static", action="store_true", default=True, help="Export static JSON for GitHub Pages")
    run_p.add_argument(
        "--skip-if-sent-today",
        action="store_true",
        help="Idempotently exit 0 if today's Beijing-date morning report was already generated and sent",
    )
    run_p.add_argument("--db-path", default="", help="Optional custom SQLite DB path")
    run_p.add_argument("--static-dir", default="", help="Optional custom static data directory")

    # FD-016: Fast Email/IM Diagnostic & Instant Resend CLI
    ntf_p = sub.add_parser("notify", help="Send or resend latest intelligence report digest / test email immediately")
    ntf_p.add_argument("--latest", action="store_true", help="Resend the latest report digest and update delivery receipt")
    ntf_p.add_argument("--test", action="store_true", help="Send a live diagnostic test notification across configured channels")
    ntf_p.add_argument("--strict", action="store_true", help="Exit with code 1 if no channel succeeded or email errored")
    ntf_p.add_argument("--db-path", default="", help="Optional custom SQLite DB path")
    ntf_p.add_argument("--static-dir", default="", help="Optional custom static data directory")

    led_p = sub.add_parser("ledger", help="Manage live revenue/cost ledger and sync static GitHub Pages snapshots")
    led_p.add_argument("--db-path", default="", help="Optional custom SQLite DB path")
    led_p.add_argument("--static-dir", default="", help="Optional custom static data directory")
    led_sub = led_p.add_subparsers(dest="ledger_action", required=True)

    rec_p = led_sub.add_parser("record", help="Record a live revenue, cost, or attempt entry")
    rec_p.add_argument("--fingerprint", required=True, help="Target opportunity fingerprint (opp_xxxx)")
    rec_p.add_argument("--type", dest="entry_type", choices=["revenue", "cost", "attempt"], required=True)
    rec_p.add_argument("--amount", type=float, default=0.0, help="Amount in RMB yuan")
    rec_p.add_argument("--units", type=int, default=1, help="Order count or attempt count")
    rec_p.add_argument("--channel", default="github_actions_sync", help="Sales or cost channel")
    rec_p.add_argument("--ext-id", default="", help="Optional idempotent external_order_id")
    rec_p.add_argument("--note", default="", help="Optional note")

    tgt_p = led_sub.add_parser("target", help="Update monthly survival net profit target (¥)")
    tgt_p.add_argument("--amount", type=float, required=True, help="Monthly survival net profit target in RMB")

    imp_p = led_sub.add_parser("import-json", help="Idempotently import/merge exported ledger.json")
    imp_p.add_argument("--file", default="", help="Path to exported ledger.json file")
    imp_p.add_argument("--json-str", default="", help="Inline JSON payload string")

    led_sub.add_parser("summary", help="Print current SurvivalLedgerSummary JSON")

    # FD-010: Cloud DeepSeek Live Scenario Delivery CLI
    deliv_p = sub.add_parser("deliver", help="Execute cloud live scenario delivery, archive artifact & email result")
    deliv_p.add_argument("--fingerprint", required=True, help="Target opportunity fingerprint (opp_xxxx)")
    deliv_p.add_argument("--input", dest="target_input", required=True, help="Customer URL, GitHub Issue, feed or topic")
    deliv_p.add_argument("--use-llm", action="store_true", help="Invoke configured LLM (e.g. DeepSeek) to polish deliverable")
    deliv_p.add_argument("--send-email", action="store_true", help="Send deliverable & proof-backed pitch to configured email/IM")
    deliv_p.add_argument("--offline", action="store_true", help="Disable outbound target HTTP probing (deterministic mode)")
    deliv_p.add_argument("--db-path", default="", help="Optional custom SQLite DB path")
    deliv_p.add_argument("--static-dir", default="", help="Optional custom static data directory")

    # FD-010: Buyer-Lead CRM Cloud Sync CLI
    lead_p = sub.add_parser("lead", help="Manage payable buyer-lead CRM state & sync leads_crm.json")
    lead_p.add_argument("--db-path", default="", help="Optional custom SQLite DB path")
    lead_p.add_argument("--static-dir", default="", help="Optional custom static data directory")
    lead_sub = lead_p.add_subparsers(dest="lead_action", required=True)

    l_upd = lead_sub.add_parser("update", help="Update a single buyer lead CRM status (auto-books won revenue)")
    l_upd.add_argument("--lead-id", required=True, help="Lead signal ID")
    l_upd.add_argument("--status", choices=["new", "contacted", "negotiating", "won", "archived"], required=True)
    l_upd.add_argument("--fingerprint", default="", help="Linked opportunity fingerprint")
    l_upd.add_argument("--deal-amount", type=float, default=None, help="Won deal amount in RMB yuan")
    l_upd.add_argument("--note", default=None, help="Follow-up note")

    l_imp = lead_sub.add_parser("import-json", help="Import/merge leads_crm.json payload from browser export")
    l_imp.add_argument("--file", default="", help="Path to exported leads_crm.json")
    l_imp.add_argument("--json-str", default="", help="Inline leads_crm JSON string")

    # FD-010: Marketplace Gate 2 Flagship Auto-Promotion CLI
    mkt_p = sub.add_parser("market", help="Manage opportunity marketplace stage promotions")
    mkt_p.add_argument("--db-path", default="", help="Optional custom SQLite DB path")
    mkt_p.add_argument("--static-dir", default="", help="Optional custom static data directory")
    mkt_sub = mkt_p.add_subparsers(dest="market_action", required=True)
    p_l3 = mkt_sub.add_parser("promote-l3", help="Auto-promote multi-occurrence S-tier verified opportunities to L3")
    p_l3.add_argument("--max-count", type=int, default=3, help="Maximum total L3 flagship slots")

    # FD-010/011: End-to-End Zero-Gap Monetization Readiness Auditor CLI
    aud_p = sub.add_parser("audit", help="Run 13-invariant end-to-end monetization readiness & zero-gap audit")
    aud_p.add_argument("--strict", action="store_true", help="Exit with code 1 if any readiness gap remains")
    aud_p.add_argument("--db-path", default="", help="Optional custom SQLite DB path")
    aud_p.add_argument("--static-dir", default="", help="Optional custom static data directory")
    aud_p.add_argument("--project-root", default="", help="Optional custom project root directory")

    # FD-011: Post-Delivery Customer Feedback & Optimization Loop CLI
    fbk_p = sub.add_parser("feedback", help="Manage post-delivery customer feedbacks & optimization actions")
    fbk_p.add_argument("--db-path", default="", help="Optional custom SQLite DB path")
    fbk_p.add_argument("--static-dir", default="", help="Optional custom static data directory")
    fbk_sub = fbk_p.add_subparsers(dest="feedback_action", required=True)

    f_rec = fbk_sub.add_parser("record", help="Record a new customer feedback & derived optimization action")
    f_rec.add_argument("--fingerprint", required=True, help="Target opportunity fingerprint (opp_xxxx)")
    f_rec.add_argument(
        "--type",
        dest="feedback_type",
        choices=["positive", "bug_or_noise", "feature_request", "churn_risk"],
        default="feature_request",
    )
    f_rec.add_argument("--source", default="实盘交付买方", help="Customer or channel source")
    f_rec.add_argument("--content", required=True, help="Customer feedback content")
    f_rec.add_argument("--action", default="", help="Derived optimization action item")

    f_res = fbk_sub.add_parser("resolve", help="Mark a feedback optimization item as applied or update action")
    f_res.add_argument("--feedback-id", required=True, help="Target feedback ID (fbk_xxxx)")
    f_res.add_argument("--status", choices=["open", "applied"], default="applied")
    f_res.add_argument("--action", default=None, help="Optional updated optimization action item")

    f_imp = fbk_sub.add_parser("import-json", help="Idempotently import/merge feedbacks.json payload")
    f_imp.add_argument("--file", default="", help="Path to exported feedbacks.json")
    f_imp.add_argument("--json-str", default="", help="Inline feedbacks JSON string")

    f_lst = fbk_sub.add_parser("list", help="List customer feedbacks")
    f_lst.add_argument("--fingerprint", default="", help="Filter by opportunity fingerprint")
    f_lst.add_argument("--status", default="", help="Filter by status (open | applied)")

    # FD-013: Scenario 1 Feishu High-Renewal Subscription Beachhead Patrol CLI
    bh_p = sub.add_parser("beachhead", help="Execute Scenario 1 (opp_0f180db43a15) Feishu subscription patrol & Bitable sync")
    bh_p.add_argument("--static-dir", default="", help="Optional custom static data directory")
    bh_sub = bh_p.add_subparsers(dest="beachhead_action", required=True)

    bh_pat = bh_sub.add_parser("patrol", help="Run dual-wedge vertical patrol, export beachhead_patrol.json & push Feishu")
    bh_pat.add_argument("--wedge", choices=["all", "med_gov_tender", "cross_border_ecom"], default="all")
    bh_pat.add_argument("--query", default="", help="Optional custom region/category or competitor domain")
    bh_pat.add_argument("--offline", action="store_true", help="Run deterministic offline verified baseline without HTTP calls")
    bh_pat.add_argument("--init-feishu-schema", action="store_true", help="Auto-create missing standard columns in Feishu Bitable")
    bh_pat.add_argument("--warroom-schema", action="store_true", help="Include 15-column cross-border war-room fields in Feishu Bitable")
    bh_pat.add_argument("--sync-feishu-bitable", action="store_true", help="Idempotently upsert delta records to Feishu Bitable")
    bh_pat.add_argument("--only-on-change", action="store_true", help="Skip Feishu webhook push if no material stock/price delta occurred")
    bh_pat.add_argument("--notify-on-delta", action="store_true", help="Dispatch Email/IM alert when material delta is captured")
    bh_pat.add_argument("--push-webhook", default="", help="Optional Feishu/WeCom webhook URL (falls back to FEISHU_WEBHOOK_URL)")
    bh_pat.add_argument("--archive-deliveries", action="store_true", help="Archive dual-wedge VIP sample editions to deliveries/")

    bh_ver = bh_sub.add_parser(
        "verify-links",
        help="Perform live HTTP 200 & direct-origin hygiene verification on all source_url entries in beachhead_patrol.json",
    )
    bh_ver.add_argument("--wedge", choices=["all", "med_gov_tender", "cross_border_ecom"], default="all")
    bh_ver.add_argument("--timeout", type=float, default=7.0, help="Per-URL HTTP verification timeout in seconds")
    bh_ver.add_argument("--strict", action="store_true", help="Exit with code 1 if any link fails live HTTP 200 or direct-origin check")

    # FD-015: Omnichannel Automation CLI (Feishu Living Docx/Bot × IdleFish × Xiaohongshu)
    omni_p = sub.add_parser("omnichannel", help="Manage Feishu Living Docx/Bot, IdleFish Stage A+B, and Xiaohongshu L1+L2 automation")
    omni_p.add_argument("--static-dir", default="", help="Optional custom static data directory")
    omni_p.add_argument("--db-path", default="", help="Optional custom SQLite DB path")
    omni_sub = omni_p.add_subparsers(dest="omni_action", required=True)

    om_gen = omni_sub.add_parser("generate", help="Build & export frontend/data/omnichannel_packages.json")
    om_gen.add_argument("--shop-opened", action="store_true", help="Mark Xiaohongshu Qianfan shop as opened")

    om_evt = omni_sub.add_parser("feishu-event", help="Apply incoming Feishu two-way card/bot interactive event")
    om_evt.add_argument("--cmd", default="", help="Action command (add_source | mute_item | mark_valuable | trigger_patrol)")
    om_evt.add_argument("--target", default="", help="Target domain/keyword/SKU")
    om_evt.add_argument("--wedge", default="cross_border_ecom", help="Target wedge ID")
    om_evt.add_argument("--json-str", default="", help="Raw Feishu callback JSON payload")

    om_doc = omni_sub.add_parser("feishu-sync-docx", help="Create or update permanent-URL Feishu Living Docx in place")
    om_doc.add_argument("--wedge", choices=["all", "med_gov_tender", "cross_border_ecom"], default="all")
    om_doc.add_argument("--docx-id", default="", help="Existing Feishu Docx document_id (optional)")

    omni_sub.add_parser("feishu-ws-bot", help="Start Mode B Feishu lark-oapi WebSocket long-connection bot daemon")

    om_gf = omni_sub.add_parser("goofish-sync", help="Create or daily-refresh IdleFish product via Goofish Pro OpenAPI")
    om_gf.add_argument("--wedge", choices=["med_gov_tender", "cross_border_ecom"], default="cross_border_ecom")
    om_gf.add_argument("--product-id", default="", help="Existing Goofish product_id for daily live-case copy refresh")

    om_xhs = omni_sub.add_parser("xhs-ark-sync", help="Create dual-tier SPU in Xiaohongshu Qianfan OpenAPI")
    om_xhs.add_argument("--wedge", choices=["med_gov_tender", "cross_border_ecom"], default="cross_border_ecom")
    om_xhs.add_argument("--image-url", required=True, help="750~1242px compliant main product image URL")

    om_grd = omni_sub.add_parser(
        "feishu-guard",
        help="Lock Feishu Cloud Drive (/base/) Bitable public link & auto-revoke expired 7-day trial collaborators",
    )
    om_grd.add_argument("--wedge", choices=["all", "med_gov_tender", "cross_border_ecom"], default="all")
    om_grd.add_argument("--trial-days", type=int, default=7, help="Trial expiration days for view-only collaborators")
    om_grd.add_argument("--no-lock-link", action="store_true", help="Skip enforcing link_share_entity=closed")

    # FD-017: Zero-CAC Customer Acquisition & Buyer Lead-Magnet CLI
    acq_p = sub.add_parser("acquisition", help="Generate persona fishpond maps, 5x2 SEO SKUs, community posts & 1v1 sniper kits")
    acq_p.add_argument("--static-dir", default="", help="Optional custom static data directory")
    acq_sub = acq_p.add_subparsers(dest="acq_action", required=True)

    acq_gen = acq_sub.add_parser("generate", help="Build & export frontend/data/acquisition_kit.json")
    acq_gen.add_argument(
        "--public-site-base",
        default="https://my-ai-test.github.io/AI-opportunity",
        help="Public GitHub Pages base URL for buyer.html UTM links",
    )

    return parser


async def _async_run_pipeline(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    db_path = Path(args.db_path) if getattr(args, "db_path", "") else DB_PATH
    static_dir = Path(args.static_dir) if getattr(args, "static_dir", "") else STATIC_DATA_DIR

    if getattr(args, "skip_if_sent_today", False):
        already_sent, meta = has_report_been_sent_today(static_dir)
        if already_sent:
            logging.info("[WATCHDOG] 今日北京时间早报已成功投递 (%s)，兜底档幂等跳过。", meta)
            print(json.dumps({"ok": True, "skipped": True, "reason": "already_sent_today", **meta}, ensure_ascii=False))
            return 0
        logging.info("[WATCHDOG] 今日早报尚未成功送达 (%s)，立即执行早报生成与推送...", meta)

    db = Database(db_path=db_path, static_dir=static_dir)
    db.sync_from_static_dir(static_dir)
    orchestrator = DualAgentOrchestrator(db)

    def _log_step(stage: str, pct: int, msg: str) -> None:
        logging.info("[%3d%% | %s] %s", pct, stage, msg)

    report = await orchestrator.execute_pipeline(
        period_type=args.period,
        send_notifications=not args.no_notify,
        export_static=args.export_static,
        progress_cb=_log_step,
    )
    logging.info(
        "Completed report %s: %d tech insights, %d monetization opportunities (%d High-ROI).",
        report.id,
        len(report.tech_insights),
        len(report.opportunities),
        report.high_roi_count,
    )
    return 0


async def _async_run_notify_cli(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    db_path = Path(args.db_path) if getattr(args, "db_path", "") else DB_PATH
    static_dir = Path(args.static_dir) if getattr(args, "static_dir", "") else STATIC_DATA_DIR
    db = Database(db_path=db_path, static_dir=static_dir)
    db.sync_from_static_dir(static_dir)

    report = db.get_latest_report()
    if report is None:
        print(json.dumps({"ok": False, "reason": "no_latest_report"}, ensure_ascii=False))
        return 1

    raw_settings = db.get_raw_settings()
    dispatcher = NotificationDispatcher(raw_settings)
    channels = dispatcher.configured_channels()
    if not channels:
        out = {
            "ok": False,
            "report_id": report.id,
            "channels": [],
            "results": [],
            "message": "未检测到有效外部邮件或 IM 推送配置（请核对 EMAIL_ENABLED=true、EMAIL_TO、SMTP_USERNAME/SMTP_PASSWORD）",
        }
        print(json.dumps(out, ensure_ascii=False))
        return 1 if args.strict else 0

    is_test = bool(args.test and not args.latest)
    already_fps = set() if is_test else db.get_alerted_fingerprints()
    ledger_summary = RevenueLedgerService(db).get_summary()
    payable_leads = ExecutionStudioService(db).list_payable_leads("ALL")[:5]

    results, newly_alerted = await dispatcher.dispatch_report(
        report,
        already_alerted_fps=already_fps,
        force_test=is_test,
        ledger_summary=ledger_summary,
        payable_leads=payable_leads,
    )
    for nr in results:
        logging.info(
            "[NOTIFY-CLI] channel=%s | kind=%s | status=%s | detail=%s",
            nr.get("channel"),
            nr.get("kind"),
            nr.get("status"),
            nr.get("detail"),
        )

    if not is_test:
        report.notification_results = results
        if newly_alerted:
            db.record_alerts(newly_alerted)
        db.save_report(report)
        db.export_static_snapshots(static_dir)

    any_sent = any(r.get("status") == "sent" for r in results)
    email_errored = any(
        str(r.get("channel") or "").startswith("email_") and r.get("status") == "error"
        for r in results
    )
    ok = any_sent and not email_errored
    print(
        json.dumps(
            {
                "ok": ok,
                "mode": "test" if is_test else "latest_resend",
                "report_id": report.id,
                "channels": channels,
                "results": results,
            },
            ensure_ascii=False,
        )
    )
    if args.strict and not ok:
        return 1
    return 0


def _run_ledger_cli(args: argparse.Namespace) -> int:
    db_path = Path(args.db_path) if args.db_path else DB_PATH
    static_dir = Path(args.static_dir) if args.static_dir else STATIC_DATA_DIR
    db = Database(db_path=db_path, static_dir=static_dir)
    db.sync_from_static_dir(static_dir)
    ledger = RevenueLedgerService(db)

    if args.ledger_action == "record":
        entry, deduplicated, item = ledger.record_entry(
            LedgerEntryCreateRequest(
                fingerprint=args.fingerprint.strip(),
                entry_type=args.entry_type,
                amount_yuan=args.amount,
                units=args.units,
                channel=args.channel,
                external_order_id=args.ext_id,
                note=args.note,
            )
        )
        db.export_static_snapshots(static_dir)
        summary = ledger.get_summary()
        print(
            json.dumps(
                {
                    "ok": True,
                    "action": "record",
                    "deduplicated": deduplicated,
                    "entry_id": entry.entry_id,
                    "realized_health_status": item.realized_health_status,
                    "month_net_profit_yuan": summary.month_net_profit_yuan,
                    "target_progress_pct": summary.target_progress_pct,
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.ledger_action == "target":
        summary = ledger.update_monthly_target(args.amount)
        db.export_static_snapshots(static_dir)
        print(
            json.dumps(
                {
                    "ok": True,
                    "action": "target",
                    "monthly_target_yuan": summary.monthly_target_yuan,
                    "target_progress_pct": summary.target_progress_pct,
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.ledger_action == "import-json":
        if args.json_str.strip():
            payload = json.loads(args.json_str)
        elif args.file.strip():
            payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
        else:
            raise ValueError("必须提供 --file 或 --json-str")
        raw_entries = (
            payload
            if isinstance(payload, list)
            else (payload.get("entries") or payload.get("recent_entries") or [])
        )
        target_val = payload.get("monthly_target_yuan") if isinstance(payload, dict) else None
        imported, skipped, summary = ledger.import_ledger_payload(
            entries=raw_entries,
            monthly_target_yuan=float(target_val) if isinstance(target_val, (int, float)) else None,
        )
        db.export_static_snapshots(static_dir)
        print(
            json.dumps(
                {
                    "ok": True,
                    "action": "import-json",
                    "imported_count": imported,
                    "skipped_count": skipped,
                    "total_net_profit_yuan": summary.total_net_profit_yuan,
                },
                ensure_ascii=False,
            )
        )
        return 0

    summary = ledger.get_summary()
    print(json.dumps(summary.model_dump(), ensure_ascii=False, indent=2))
    return 0


async def _async_run_deliver_cli(args: argparse.Namespace) -> int:
    db_path = Path(args.db_path) if args.db_path else DB_PATH
    static_dir = Path(args.static_dir) if args.static_dir else STATIC_DATA_DIR
    db = Database(db_path=db_path, static_dir=static_dir)
    db.sync_from_static_dir(static_dir)

    fp = args.fingerprint.strip()
    item = db.get_marketplace_item(fp)
    if item is None:
        raise KeyError(f"未在机会市场中找到专案 {fp}")

    executor = ScenarioLiveExecutor(db, allow_network=not args.offline)
    res = await executor.execute(
        fp,
        StudioLiveExecuteRequest(
            target_input=args.target_input.strip(),
            use_llm=bool(args.use_llm),
        ),
    )

    deliveries_dir = static_dir / "deliveries"
    deliveries_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(res.artifact_filename).name
    rel_name = f"{res.run_id}_{safe_name}"
    artifact_path = deliveries_dir / rel_name
    artifact_path.write_text(res.deliverable_content, encoding="utf-8")

    record = CloudDeliveryRecord(
        run_id=res.run_id,
        fingerprint=res.fingerprint,
        opportunity_title=item.title,
        track=res.track,
        target_input=res.target_input,
        artifact_filename=safe_name,
        artifact_language=res.artifact_language,
        artifact_rel_path=rel_name,
        evidence_summary=res.evidence_summary,
        llm_invoked=res.llm_invoked,
        unit_cost_yuan=res.unit_cost_yuan,
        proof_based_pitch_subject=res.proof_based_pitch_subject,
        proof_based_pitch_body=res.proof_based_pitch_body,
        generated_at=_now_bj_str(),
    )

    index_path = deliveries_dir / "index.json"
    existing_records: list[dict[str, Any]] = []
    if index_path.exists():
        try:
            loaded = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing_records = loaded
            elif isinstance(loaded, dict) and isinstance(loaded.get("deliveries"), list):
                existing_records = loaded["deliveries"]
        except Exception:
            existing_records = []

    merged = [record.model_dump()] + [
        r for r in existing_records if isinstance(r, dict) and r.get("run_id") != record.run_id
    ]
    trimmed = merged[:30]
    index_path.write_text(json.dumps(trimmed, ensure_ascii=False, indent=2), encoding="utf-8")

    notify_results: list[dict[str, Any]] = []
    if args.send_email:
        raw_settings = db.get_raw_settings()
        dispatcher = NotificationDispatcher(raw_settings)
        if dispatcher.configured_channels():
            app_url = (raw_settings.get("public_app_url") or "https://my-ai-test.github.io/AI-opportunity/").rstrip("/")
            artifact_url = f"{app_url}/data/deliveries/{rel_name}"
            subject = f"⚡【云端真机交付成品】{item.title[:26]} · {res.artifact_filename}"
            html_body = (
                f"<div style='font-family:sans-serif;max-width:680px;margin:0 auto;padding:16px;color:#141413;'>"
                f"<h2 style='margin:0 0 8px;color:#176B4A;'>☁ 云端真机交付成品已就绪</h2>"
                f"<p style='font-size:13.5px;color:#4A4843;'>专案：<strong>{html.escape(item.title)}</strong>（<code>{html.escape(fp)}</code>）<br/>"
                f"客户目标：<code>{html.escape(res.target_input)}</code> · LLM 调用：{'DeepSeek 增强已启用' if res.llm_invoked else '高精度确定性引擎'} · 算力成本：¥{res.unit_cost_yuan:.3f}</p>"
                f"<div style='background:#F5F9F7;border-left:4px solid #176B4A;padding:12px 14px;border-radius:8px;margin:12px 0;'>"
                f"<strong>实测核验证据：</strong><br/>{html.escape(res.evidence_summary)}"
                f"<div style='margin-top:8px;'><a href='{html.escape(artifact_url)}' style='color:#176B4A;font-weight:700;'>↗ 在手机看板打开完整成品文件 ({html.escape(safe_name)})</a></div>"
                f"</div>"
                f"<h3 style='font-size:15px;margin:16px 0 6px;'>📋 带实测证据的 1 对 1 破冰开发信（可直接复制发送）</h3>"
                f"<div style='background:#FFFDF8;border:1px solid #E8DFC8;padding:12px;border-radius:8px;font-size:13px;white-space:pre-wrap;'>"
                f"<strong>{html.escape(res.proof_based_pitch_subject)}</strong>\n\n{html.escape(res.proof_based_pitch_body)}</div>"
                f"<h3 style='font-size:15px;margin:16px 0 6px;'>📄 交付成品内容预览</h3>"
                f"<pre style='background:#F4F3EF;padding:12px;border-radius:8px;font-size:12px;white-space:pre-wrap;word-break:break-word;'>"
                f"{html.escape(res.deliverable_content[:3600])}</pre>"
                f"</div>"
            )
            md_body = (
                f"## ☁ 云端真机交付成品：{item.title}\n"
                f"- 目标：`{res.target_input}`\n"
                f"- 证据：{res.evidence_summary}\n"
                f"- 线上成品链接：{artifact_url}\n\n"
                f"### 破冰信\n**{res.proof_based_pitch_subject}**\n\n{res.proof_based_pitch_body}"
            )
            notify_results = await dispatcher._broadcast(
                subject=subject,
                html_body=html_body,
                md_body=md_body,
                kind="cloud_delivery",
            )

    print(
        json.dumps(
            {
                "ok": True,
                "run_id": res.run_id,
                "fingerprint": res.fingerprint,
                "track": res.track.value,
                "artifact_rel_path": rel_name,
                "llm_invoked": res.llm_invoked,
                "unit_cost_yuan": res.unit_cost_yuan,
                "quality_passed": res.quality_passed,
                "notifications": notify_results,
            },
            ensure_ascii=False,
        )
    )
    return 0


def _run_lead_cli(args: argparse.Namespace) -> int:
    db_path = Path(args.db_path) if args.db_path else DB_PATH
    static_dir = Path(args.static_dir) if args.static_dir else STATIC_DATA_DIR
    db = Database(db_path=db_path, static_dir=static_dir)
    db.sync_from_static_dir(static_dir)
    crm = LeadConversionService(db)

    if args.lead_action == "update":
        st, ledger_recorded, deduplicated, summary = crm.update_lead_state(
            args.lead_id.strip(),
            LeadCrmUpdateRequest(
                crm_status=args.status,
                linked_fingerprint=args.fingerprint.strip(),
                deal_amount_yuan=args.deal_amount,
                follow_up_note=args.note,
            ),
        )
        db.export_static_snapshots(static_dir)
        print(
            json.dumps(
                {
                    "ok": True,
                    "action": "lead_update",
                    "lead_id": st.lead_id,
                    "crm_status": st.crm_status,
                    "ledger_recorded": ledger_recorded,
                    "deduplicated": deduplicated,
                    "month_net_profit_yuan": summary.month_net_profit_yuan if summary else None,
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.json_str.strip():
        payload = json.loads(args.json_str)
    elif args.file.strip():
        payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
    else:
        raise ValueError("必须提供 --file 或 --json-str")

    raw_states: list[dict[str, Any]] = []
    if isinstance(payload, list):
        raw_states = [x for x in payload if isinstance(x, dict)]
    elif isinstance(payload, dict):
        if isinstance(payload.get("states"), list):
            raw_states = [x for x in payload["states"] if isinstance(x, dict)]
        else:
            for k, v in payload.items():
                if isinstance(v, dict):
                    raw_states.append({"lead_id": v.get("lead_id") or k, **v})

    updated_count = 0
    for raw in raw_states:
        lid = str(raw.get("lead_id") or "").strip()
        status = str(raw.get("crm_status") or "new").strip()
        if not lid or status not in {"new", "contacted", "negotiating", "won", "archived"}:
            continue
        fp = str(raw.get("linked_fingerprint") or "").strip()
        if fp and db.get_marketplace_item(fp) is None:
            fp = ""
        amt = raw.get("deal_amount_yuan")
        crm.update_lead_state(
            lid,
            LeadCrmUpdateRequest(
                crm_status=status,  # type: ignore[arg-type]
                linked_fingerprint=fp,
                deal_amount_yuan=float(amt) if isinstance(amt, (int, float)) else None,
                follow_up_note=str(raw.get("follow_up_note") or ""),
            ),
        )
        updated_count += 1

    db.export_static_snapshots(static_dir)
    print(
        json.dumps(
            {
                "ok": True,
                "action": "lead_import_json",
                "updated_count": updated_count,
            },
            ensure_ascii=False,
        )
    )
    return 0


def _run_market_cli(args: argparse.Namespace) -> int:
    db_path = Path(args.db_path) if args.db_path else DB_PATH
    static_dir = Path(args.static_dir) if args.static_dir else STATIC_DATA_DIR
    db = Database(db_path=db_path, static_dir=static_dir)
    db.sync_from_static_dir(static_dir)
    market = MarketplaceService(db)
    promoted = market.auto_promote_flagship_l3(max_l3_count=max(1, args.max_count))
    db.export_static_snapshots(static_dir)
    print(
        json.dumps(
            {
                "ok": True,
                "action": "promote-l3",
                "promoted_count": len(promoted),
                "promoted_fingerprints": [p.fingerprint for p in promoted],
            },
            ensure_ascii=False,
        )
    )
    return 0


async def _async_run_audit_cli(args: argparse.Namespace) -> int:
    from backend.auditor import MonetizationReadinessAuditor

    static_dir = Path(args.static_dir) if args.static_dir else STATIC_DATA_DIR
    project_root = Path(args.project_root) if getattr(args, "project_root", "") else None
    if args.db_path:
        db = Database(db_path=Path(args.db_path), static_dir=static_dir)
        db.sync_from_static_dir(static_dir)
        auditor = MonetizationReadinessAuditor(db, static_dir=static_dir, project_root=project_root)
        report = await auditor.run_full_audit()
    else:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_db = Database(db_path=Path(tmpdir) / "audit.sqlite3", static_dir=static_dir)
            tmp_db.sync_from_static_dir(static_dir)
            auditor = MonetizationReadinessAuditor(tmp_db, static_dir=static_dir, project_root=project_root)
            report = await auditor.run_full_audit()

    print(json.dumps(report.model_dump(), ensure_ascii=False, indent=2))
    if args.strict and not report.passed:
        return 1
    return 0


def _run_feedback_cli(args: argparse.Namespace) -> int:
    from backend.journey.service import FeedbackOptimizationService
    from backend.models import FeedbackCreateRequest, FeedbackUpdateRequest

    db_path = Path(args.db_path) if args.db_path else DB_PATH
    static_dir = Path(args.static_dir) if args.static_dir else STATIC_DATA_DIR
    db = Database(db_path=db_path, static_dir=static_dir)
    db.sync_from_static_dir(static_dir)
    svc = FeedbackOptimizationService(db)

    if args.feedback_action == "record":
        entry = svc.record_feedback(
            FeedbackCreateRequest(
                fingerprint=args.fingerprint.strip(),
                customer_source=args.source.strip(),
                feedback_type=args.feedback_type,
                content=args.content.strip(),
                action_item=args.action.strip(),
            )
        )
        db.export_static_snapshots(static_dir)
        print(
            json.dumps(
                {
                    "ok": True,
                    "action": "feedback_record",
                    "feedback_id": entry.feedback_id,
                    "fingerprint": entry.fingerprint,
                    "status": entry.status,
                    "action_item": entry.action_item,
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.feedback_action == "resolve":
        entry = svc.update_feedback(
            args.feedback_id.strip(),
            FeedbackUpdateRequest(status=args.status, action_item=args.action),
        )
        db.export_static_snapshots(static_dir)
        print(
            json.dumps(
                {
                    "ok": True,
                    "action": "feedback_resolve",
                    "feedback_id": entry.feedback_id,
                    "status": entry.status,
                    "resolved_at": entry.resolved_at,
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.feedback_action == "import-json":
        if args.json_str.strip():
            payload = json.loads(args.json_str)
        elif args.file.strip():
            payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
        else:
            raise ValueError("必须提供 --file 或 --json-str")
        raw_items = (
            payload
            if isinstance(payload, list)
            else (payload.get("feedbacks") if isinstance(payload, dict) else [])
        ) or []
        imported, skipped = svc.import_feedbacks_payload(raw_items)
        db.export_static_snapshots(static_dir)
        print(
            json.dumps(
                {
                    "ok": True,
                    "action": "feedback_import_json",
                    "imported_count": imported,
                    "skipped_count": skipped,
                },
                ensure_ascii=False,
            )
        )
        return 0

    entries = svc.list_feedbacks(fingerprint=args.fingerprint, status=args.status)
    print(json.dumps([e.model_dump() for e in entries], ensure_ascii=False, indent=2))
    return 0


async def _async_run_beachhead_cli(args: argparse.Namespace) -> int:
    import os
    from backend.beachhead.service import (
        BEACHHEAD_FINGERPRINT,
        BeachheadSubscriptionService,
        ensure_feishu_bitable_schema,
        push_feishu_interactive_card,
        sync_records_to_feishu_bitable,
        verify_snapshot_links_live,
    )
    from backend.models import MonetizationTrack

    static_dir = Path(args.static_dir) if args.static_dir else STATIC_DATA_DIR
    svc = BeachheadSubscriptionService(static_dir=static_dir)

    if args.beachhead_action == "verify-links":
        loaded_rep = await svc.load_or_build_patrol(allow_network=False)
        ver_out = await verify_snapshot_links_live(
            loaded_rep,
            wedge=args.wedge,
            timeout=float(args.timeout or 7.0),
        )
        print(json.dumps(ver_out, ensure_ascii=False, indent=2))
        if getattr(args, "strict", False) and not ver_out.get("ok"):
            return 1
        return 0

    report = await svc.run_patrol(
        wedge=args.wedge,
        custom_query=args.query.strip(),
        allow_network=not bool(args.offline),
        export_snapshot=True,
    )

    from backend.beachhead.service import resolve_wedge_bitable_targets

    target_wedges = (
        ["med_gov_tender", "cross_border_ecom"]
        if args.wedge == "all"
        else [args.wedge]
    )

    feishu_result: dict[str, Any] = {}
    app_id = os.getenv("FEISHU_APP_ID", "").strip()
    app_secret = os.getenv("FEISHU_APP_SECRET", "").strip()
    wedge_targets = resolve_wedge_bitable_targets(os.environ)

    if (args.init_feishu_schema or args.sync_feishu_bitable) and app_id and app_secret and wedge_targets:
        use_warroom = bool(getattr(args, "warroom_schema", False))
        med_target = wedge_targets.get("med_gov_tender")
        ecom_target = wedge_targets.get("cross_border_ecom")
        is_isolated = bool(med_target != ecom_target)

        if is_isolated:
            per_wedge_out: dict[str, Any] = {}
            all_ok = True
            for wid in target_wedges:
                pair = wedge_targets.get(wid)
                snap = report.wedges.get(wid)
                if not pair or not snap:
                    continue
                w_app, w_tbl = pair
                # 1A Tender table always uses clean 7-column tender schema; 1B Ecom uses 15-column warroom schema
                w_warroom = bool(use_warroom and wid == "cross_border_ecom")
                other_wid = "cross_border_ecom" if wid == "med_gov_tender" else "med_gov_tender"
                other_keys = {
                    r.record_key
                    for r in (report.wedges.get(other_wid).records if report.wedges.get(other_wid) else [])
                }
                try:
                    if args.sync_feishu_bitable:
                        per_wedge_out[wid] = await sync_records_to_feishu_bitable(
                            snap.records,
                            app_id,
                            app_secret,
                            w_app,
                            w_tbl,
                            init_schema=bool(args.init_feishu_schema),
                            include_cross_border_warroom=w_warroom,
                            prune_foreign_keys=other_keys,
                            expected_wedge=wid,
                        )
                    elif args.init_feishu_schema:
                        per_wedge_out[wid] = await ensure_feishu_bitable_schema(
                            app_id,
                            app_secret,
                            w_app,
                            w_tbl,
                            include_cross_border_warroom=w_warroom,
                        )
                except Exception as exc:
                    logging.error("飞书多维表格 [%s] 同步失败: %s", wid, exc)
                    per_wedge_out[wid] = {"ok": False, "error": str(exc)}
                    all_ok = False
            feishu_result = {"ok": all_ok, "mode": "dual_isolated_bitables", "wedges": per_wedge_out}
        else:
            shared_pair = med_target or ecom_target
            assert shared_pair is not None
            s_app, s_tbl = shared_pair
            all_records = []
            for wid in target_wedges:
                if wid in report.wedges:
                    all_records.extend(report.wedges[wid].records)
            try:
                if args.sync_feishu_bitable:
                    feishu_result = await sync_records_to_feishu_bitable(
                        all_records,
                        app_id,
                        app_secret,
                        s_app,
                        s_tbl,
                        init_schema=bool(args.init_feishu_schema),
                        include_cross_border_warroom=use_warroom,
                    )
                elif args.init_feishu_schema:
                    feishu_result = await ensure_feishu_bitable_schema(
                        app_id,
                        app_secret,
                        s_app,
                        s_tbl,
                        include_cross_border_warroom=use_warroom,
                    )
            except Exception as exc:
                logging.error("飞书多维表格同步失败: %s", exc)
                feishu_result = {"ok": False, "error": str(exc)}

    raw_push_arg = (args.push_webhook or "").strip()
    base_webhook = ("" if raw_push_arg == "auto" else raw_push_arg) or os.getenv("FEISHU_WEBHOOK_URL", "").strip()
    wedge_webhooks = {
        "med_gov_tender": (os.getenv("FEISHU_MED_WEBHOOK_URL", "").strip() or base_webhook),
        "cross_border_ecom": (os.getenv("FEISHU_ECOM_WEBHOOK_URL", "").strip() or base_webhook),
    }
    webhook_results: list[dict[str, Any]] = []
    webhook_skipped_no_delta: dict[str, bool] = {}
    for wid in target_wedges:
        snap = report.wedges.get(wid)
        if not snap:
            continue
        if getattr(args, "only_on_change", False) and not snap.has_material_delta:
            webhook_skipped_no_delta[wid] = True
            webhook_results.append({"wedge": wid, "ok": True, "skipped": True, "reason": "no_material_delta"})
            continue
        webhook_skipped_no_delta[wid] = False
        w_hook = wedge_webhooks.get(wid, base_webhook)
        if w_hook and not args.offline:
            res = await push_feishu_interactive_card(w_hook, snap.feishu_interactive_card)
            webhook_results.append({"wedge": wid, **res})

    archived_files: list[str] = []
    if args.archive_deliveries:
        deliveries_dir = static_dir / "deliveries"
        deliveries_dir.mkdir(parents=True, exist_ok=True)
        index_path = deliveries_dir / "index.json"
        existing_records: list[dict[str, Any]] = []
        if index_path.exists():
            try:
                loaded = json.loads(index_path.read_text(encoding="utf-8"))
                existing_records = loaded if isinstance(loaded, list) else (loaded.get("deliveries") or [])
            except Exception:
                existing_records = []

        cleaned_existing = [
            r
            for r in existing_records
            if isinstance(r, dict)
            and not (
                r.get("fingerprint") == BEACHHEAD_FINGERPRINT
                and (
                    "异动样本 01" in str(r.get("proof_based_pitch_body") or "")
                    or str(r.get("run_id") or "").startswith("exec_bh_")
                )
            )
        ]

        new_delivery_entries: list[dict[str, Any]] = []
        for wid in ("med_gov_tender", "cross_border_ecom"):
            snap = report.wedges.get(wid)
            if not snap or not snap.records:
                continue
            run_id = f"exec_bh_{wid[:8]}"
            html_name = f"feishu_vip_sample_{wid}.html"
            rel_name = f"{run_id}_{html_name}"
            art_path = deliveries_dir / rel_name
            art_path.write_text(snap.vip_sample_html, encoding="utf-8")
            archived_files.append(rel_name)
            top_rec = snap.records[0]
            rec_obj = CloudDeliveryRecord(
                run_id=run_id,
                fingerprint=BEACHHEAD_FINGERPRINT,
                opportunity_title="飞书/Notion 行业自动化监控系统订阅（竞品/舆情/招聘/价格监控）",
                track=MonetizationTrack.MICRO_SAAS,
                target_input=snap.wedge_title,
                artifact_filename=html_name,
                artifact_language="html",
                artifact_rel_path=rel_name,
                evidence_summary=f"实时抓取 {len(snap.records)} 条一手垂直异动（首条：{top_rec.title[:48]}）",
                llm_invoked=False,
                unit_cost_yuan=0.0,
                proof_based_pitch_subject=f"【7天VIP飞书试阅样刊】《{top_rec.title[:30]}》等 {len(snap.records)} 条最新异动核验",
                proof_based_pitch_body=snap.cold_dm_pitch,
                generated_at=report.generated_at,
            )
            new_delivery_entries.append(rec_obj.model_dump())

        merged = new_delivery_entries + cleaned_existing
        index_path.write_text(json.dumps(merged[:30], ensure_ascii=False, indent=2), encoding="utf-8")

    from backend.acquisition.service import CustomerAcquisitionService
    from backend.omnichannel.service import OmnichannelDistributionService

    await OmnichannelDistributionService(static_dir=static_dir).build_and_export(
        allow_network=False, export_snapshot=True
    )
    await CustomerAcquisitionService(static_dir=static_dir).build_and_export(
        allow_network=False, export_snapshot=True
    )

    email_im_notifications: list[dict[str, Any]] = []
    if getattr(args, "notify_on_delta", False):
        changed_wedges = [
            wid
            for wid in target_wedges
            if report.wedges.get(wid) and report.wedges[wid].has_material_delta
        ]
        if changed_wedges:
            raw_settings = get_default_raw_settings()
            dispatcher = NotificationDispatcher(raw_settings)
            if dispatcher.configured_channels():
                app_url = (raw_settings.get("public_app_url") or "https://my-ai-test.github.io/AI-opportunity/").rstrip("/")
                total_changed = sum(report.wedges[w].delta_changed_count for w in changed_wedges)
                wedge_labels = " + ".join(report.wedges[w].wedge_title for w in changed_wedges)
                subject = f"🎯【场景1实时异动快讯】捕获 {total_changed} 条新断货/调价/招采异动（{wedge_labels[:22]}）"

                md_lines = [
                    f"### 🎯 场景 1 飞书高续费订阅专线 · 跨期实质异动快讯",
                    f"- 巡检时间：{report.generated_at}",
                    f"- 异动切口：{wedge_labels}（共 {total_changed} 条新增/状态变化）",
                    "",
                ]
                html_cards: list[str] = []
                for wid in changed_wedges:
                    snap = report.wedges[wid]
                    md_lines.append(f"#### 🔹 {snap.wedge_title}（本班变化 {snap.delta_changed_count} 条）")
                    for rec in snap.records[:3]:
                        md_lines.append(f"- **[{rec.priority} · {rec.signal_tag}]** {rec.title}（{rec.buyer_or_brand}） -> {rec.source_url}")
                        html_cards.append(
                            f"<div style='background:#FAF8F3;border:1px solid #DCD7CA;border-left:4px solid #156646;"
                            f"padding:10px 12px;border-radius:8px;margin-bottom:8px;'>"
                            f"<div style='font-size:12px;color:#156646;font-weight:700;'>{html.escape(rec.priority)} · {html.escape(rec.signal_tag)} ｜ {html.escape(snap.wedge_title)}</div>"
                            f"<div style='font-size:14px;font-weight:700;color:#161615;margin:4px 0;'>{html.escape(rec.title)}</div>"
                            f"<div style='font-size:12.5px;color:#4E4B44;'>主体/品牌：{html.escape(rec.buyer_or_brand)} ｜ 指标：{html.escape(rec.region_or_price)}</div>"
                            f"<div style='font-size:12.5px;color:#156646;margin-top:4px;'>⚡ {html.escape(rec.win_action)}</div>"
                            f"<div style='margin-top:5px;'><a href='{html.escape(rec.source_url)}' style='color:#1D4D8B;font-size:12px;font-weight:700;'>核验原链接 ↗</a></div>"
                            f"</div>"
                        )
                md_lines.append(f"\n👉 在线全渠道工作台（闲鱼1:1首图 / 小红书套卡 / 飞书活文档）：{app_url}/?owner=hawkeye")
                html_alert = (
                    f"<div style='font-family:PingFang SC,-apple-system,sans-serif;max-width:680px;margin:0 auto;padding:16px;color:#161615;'>"
                    f"<h2 style='margin:0 0 6px;color:#156646;font-size:18px;'>🎯 场景 1 抢滩专线捕获 {total_changed} 条实质新异动</h2>"
                    f"<p style='margin:0 0 12px;font-size:13px;color:#5A574F;'>巡检时间：{html.escape(report.generated_at)} ｜ 无变化班次自动静默，仅在价格/库存/标讯发生实质跳变时推送</p>"
                    f"{''.join(html_cards)}"
                    f"<p style='margin-top:14px;'><a href='{html.escape(app_url)}/?owner=hawkeye' style='display:inline-block;background:#161615;color:#FFFFFF;"
                    f"text-decoration:none;padding:9px 16px;border-radius:8px;font-size:13px;font-weight:700;'>打开 AI 机会雷达全渠道工作台 →</a></p>"
                    f"</div>"
                )
                email_im_notifications = await dispatcher.dispatch_custom_message(
                    subject=subject,
                    html_body=html_alert,
                    md_body="\n".join(md_lines),
                    kind="beachhead_patrol_delta",
                )

    print(
        json.dumps(
            {
                "ok": True,
                "fingerprint": report.fingerprint,
                "generated_at": report.generated_at,
                "wedge_counts": {k: len(v.records) for k, v in report.wedges.items()},
                "delta_changed_counts": {k: v.delta_changed_count for k, v in report.wedges.items()},
                "has_material_delta": {k: v.has_material_delta for k, v in report.wedges.items()},
                "webhook_skipped_no_delta": webhook_skipped_no_delta,
                "snapshot_path": str(svc.snapshot_path),
                "archived_deliveries": archived_files,
                "feishu_bitable": feishu_result,
                "webhook_pushes": webhook_results,
                "email_im_notifications": email_im_notifications,
            },
            ensure_ascii=False,
        )
    )
    return 0


async def _async_run_omnichannel_cli(args: argparse.Namespace) -> int:
    import os
    from backend.beachhead.service import resolve_wedge_bitable_targets
    from backend.omnichannel.feishu_access_guard import FeishuSubscriberAccessGuard
    from backend.omnichannel.feishu_suite import FeishuLongConnBotRunner, process_feishu_interactive_event
    from backend.omnichannel.idlefish_suite import GoofishOpenApiClient
    from backend.omnichannel.service import OmnichannelDistributionService
    from backend.omnichannel.xhs_suite import XiaohongshuArkClient

    static_dir = Path(args.static_dir) if args.static_dir else STATIC_DATA_DIR
    db: Database | None = None
    if getattr(args, "db_path", ""):
        db = Database(db_path=Path(args.db_path), static_dir=static_dir)
        db.sync_from_static_dir(static_dir)
    svc = OmnichannelDistributionService(static_dir=static_dir)

    if args.omni_action == "generate":
        rep = await svc.build_and_export(
            allow_network=False,
            xhs_shop_opened=True if args.shop_opened else None,
            export_snapshot=True,
        )
        print(
            json.dumps(
                {
                    "ok": True,
                    "snapshot_path": str(svc.snapshot_path),
                    "wedges": list(rep.wedges.keys()),
                    "generated_at": rep.generated_at,
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.omni_action == "feishu-event":
        if args.json_str.strip():
            payload = json.loads(args.json_str)
        else:
            payload = {"cmd": args.cmd, "target": args.target, "wedge_id": args.wedge}
        res = process_feishu_interactive_event(payload, static_dir=static_dir, db=db)
        if db is not None:
            db.export_static_snapshots(static_dir)
        await svc.build_and_export(allow_network=False, export_snapshot=True)
        print(json.dumps({"ok": True, **res}, ensure_ascii=False))
        return 0

    if args.omni_action == "feishu-sync-docx":
        app_id = os.getenv("FEISHU_APP_ID", "").strip()
        app_secret = os.getenv("FEISHU_APP_SECRET", "").strip()
        if not app_id or not app_secret:
            raise SystemExit("缺少 FEISHU_APP_ID 或 FEISHU_APP_SECRET 环境变量")
        targets = ["med_gov_tender", "cross_border_ecom"] if args.wedge == "all" else [args.wedge]
        results = []
        for wid in targets:
            out = await svc.sync_living_docx_for_wedge(
                wid, app_id, app_secret, existing_docx_id=args.docx_id.strip()
            )
            results.append(out)
        print(json.dumps({"ok": True, "synced": results}, ensure_ascii=False))
        return 0

    if args.omni_action == "feishu-ws-bot":
        app_id = os.getenv("FEISHU_APP_ID", "").strip()
        app_secret = os.getenv("FEISHU_APP_SECRET", "").strip()
        if not app_id or not app_secret:
            raise SystemExit("缺少 FEISHU_APP_ID 或 FEISHU_APP_SECRET 环境变量")
        runner = FeishuLongConnBotRunner(app_id, app_secret, static_dir=static_dir, db=db)
        runner.start_blocking()
        return 0

    if args.omni_action == "goofish-sync":
        gf_key = os.getenv("GOOFISH_APP_KEY", "").strip()
        gf_sec = os.getenv("GOOFISH_APP_SECRET", "").strip()
        gf_user = os.getenv("GOOFISH_USER_NAME", "").strip()
        if not gf_key or not gf_sec:
            raise SystemExit("缺少 GOOFISH_APP_KEY 或 GOOFISH_APP_SECRET 环境变量")
        rep = await svc.load_or_build(allow_network=False)
        pack = rep.wedges[args.wedge].idlefish
        client = GoofishOpenApiClient(gf_key, gf_sec, user_name=gf_user)
        pid = (args.product_id or os.getenv("GOOFISH_PRODUCT_ID") or "").strip()
        if pid:
            out = await client.refresh_daily_live_case_copy(pid, pack)
        else:
            out = await client.create_and_publish_product(pack)
        print(json.dumps(out, ensure_ascii=False))
        return 0

    if args.omni_action == "xhs-ark-sync":
        x_id = os.getenv("XHS_ARK_APP_ID", "").strip()
        x_sec = os.getenv("XHS_ARK_APP_SECRET", "").strip()
        x_tok = os.getenv("XHS_ARK_ACCESS_TOKEN", "").strip()
        if not x_id or not x_sec or not x_tok:
            raise SystemExit("缺少 XHS_ARK_APP_ID / XHS_ARK_APP_SECRET / XHS_ARK_ACCESS_TOKEN 环境变量")
        rep = await svc.load_or_build(allow_network=False)
        bundle = rep.wedges[args.wedge]
        ark = XiaohongshuArkClient(x_id, x_sec, x_tok)
        out = await ark.create_dual_tier_spu(args.wedge, bundle.wedge_title, [args.image_url])
        print(json.dumps(out, ensure_ascii=False))
        return 0

    if args.omni_action == "feishu-guard":
        app_id = os.getenv("FEISHU_APP_ID", "").strip()
        app_secret = os.getenv("FEISHU_APP_SECRET", "").strip()
        if not app_id or not app_secret:
            raise SystemExit("缺少 FEISHU_APP_ID 或 FEISHU_APP_SECRET 环境变量")
        wedge_targets = resolve_wedge_bitable_targets(os.environ)
        targets = ["med_gov_tender", "cross_border_ecom"] if args.wedge == "all" else [args.wedge]
        guard = FeishuSubscriberAccessGuard(app_id, app_secret, static_dir=static_dir)
        annual_raw = os.getenv("FEISHU_ANNUAL_VIP_MEMBERS", "")
        blacklist_raw = os.getenv("FEISHU_REVOKED_BLACKLIST", "")
        trial_days = int(os.getenv("FEISHU_TRIAL_DAYS", str(args.trial_days)) or args.trial_days)
        seen_tokens: set[str] = set()
        guard_results: dict[str, Any] = {}
        for wid in targets:
            pair = wedge_targets.get(wid)
            if not pair:
                continue
            w_app, _ = pair
            if w_app in seen_tokens:
                continue
            seen_tokens.add(w_app)
            guard_results[wid] = await guard.enforce_table_collaborator_ttl(
                wid,
                w_app,
                trial_days=trial_days,
                annual_vip_raw=annual_raw,
                revoked_blacklist_raw=blacklist_raw,
                lock_public_link=not args.no_lock_link,
            )
        print(json.dumps({"ok": True, "guarded": guard_results}, ensure_ascii=False))
        return 0

    return 1


async def _async_run_acquisition_cli(args: argparse.Namespace) -> int:
    from backend.acquisition.service import CustomerAcquisitionService

    static_dir = Path(args.static_dir) if args.static_dir else STATIC_DATA_DIR
    svc = CustomerAcquisitionService(
        static_dir=static_dir,
        public_site_base=getattr(args, "public_site_base", "https://my-ai-test.github.io/AI-opportunity"),
    )
    if args.acq_action == "generate":
        rep = await svc.build_and_export(allow_network=False, export_snapshot=True)
        print(
            json.dumps(
                {
                    "ok": True,
                    "snapshot_path": str(svc.snapshot_path),
                    "public_buyer_landing_base": rep.public_buyer_landing_base,
                    "wedges": {
                        k: {
                            "personas": len(v.personas),
                            "seo_skus": len(v.seo_sku_matrix),
                            "community_posts": len(v.community_posts),
                            "outbound_snipers": len(v.outbound_snipers),
                            "calendar_days": len(v.seven_day_calendar),
                        }
                        for k, v in rep.wedges.items()
                    },
                    "generated_at": rep.generated_at,
                },
                ensure_ascii=False,
            )
        )
        return 0
    return 1


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "run":
        sys.exit(asyncio.run(_async_run_pipeline(args)))
    if args.command == "notify":
        sys.exit(asyncio.run(_async_run_notify_cli(args)))
    if args.command == "ledger":
        sys.exit(_run_ledger_cli(args))
    if args.command == "deliver":
        sys.exit(asyncio.run(_async_run_deliver_cli(args)))
    if args.command == "lead":
        sys.exit(_run_lead_cli(args))
    if args.command == "market":
        sys.exit(_run_market_cli(args))
    if args.command == "audit":
        sys.exit(asyncio.run(_async_run_audit_cli(args)))
    if args.command == "feedback":
        sys.exit(_run_feedback_cli(args))
    if args.command == "beachhead":
        sys.exit(asyncio.run(_async_run_beachhead_cli(args)))
    if args.command == "omnichannel":
        sys.exit(asyncio.run(_async_run_omnichannel_cli(args)))
    if args.command == "acquisition":
        sys.exit(asyncio.run(_async_run_acquisition_cli(args)))


if __name__ == "__main__":
    main()
