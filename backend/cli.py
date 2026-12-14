from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from backend.agents.orchestrator import DualAgentOrchestrator
from backend.database import Database


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AI Opportunity Radar Dual-Agent CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Execute Dual-Agent intelligence & monetization pipeline once")
    run_p.add_argument("--period", choices=["daily", "weekly", "manual"], default="daily")
    run_p.add_argument("--no-notify", action="store_true", help="Skip external email/webhook notifications")
    run_p.add_argument("--export-static", action="store_true", default=True, help="Export static JSON for GitHub Pages")
    return parser


async def _async_main(args: argparse.Namespace) -> int:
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


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "run":
        sys.exit(asyncio.run(_async_main(args)))


if __name__ == "__main__":
    main()
