from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path
import sys

from backend.agents.orchestrator import DualAgentOrchestrator
from backend.config import DB_PATH, STATIC_DATA_DIR
from backend.database import Database
from backend.ledger.service import RevenueLedgerService
from backend.models import LedgerEntryCreateRequest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AI Opportunity Radar Dual-Agent & Live Ledger CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Execute Dual-Agent intelligence & monetization pipeline once")
    run_p.add_argument("--period", choices=["daily", "weekly", "manual"], default="daily")
    run_p.add_argument("--no-notify", action="store_true", help="Skip external email/webhook notifications")
    run_p.add_argument("--export-static", action="store_true", default=True, help="Export static JSON for GitHub Pages")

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
    return parser


async def _async_run_pipeline(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    db = Database()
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


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "run":
        sys.exit(asyncio.run(_async_run_pipeline(args)))
    if args.command == "ledger":
        sys.exit(_run_ledger_cli(args))


if __name__ == "__main__":
    main()
