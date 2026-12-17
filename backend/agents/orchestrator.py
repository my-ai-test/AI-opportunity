from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import logging
from typing import Callable, Literal
import uuid

from backend.agents.monetization_agent import MonetizationResearchAgent
from backend.agents.tech_insight_agent import TechInsightAgent
from backend.collectors.multi_source import MultiSourceCollector, select_balanced_raw_signals
from backend.database import Database
from backend.llm import LLMClient
from backend.marketplace.service import MarketplaceService
from backend.models import IntelligenceReport, MarketStage
from backend.notifiers.dispatcher import NotificationDispatcher
from backend.sandbox.runner import SandboxExperimentRunner

logger = logging.getLogger(__name__)

BEIJING_TZ = timezone(timedelta(hours=8))


class DualAgentOrchestrator:
    """Coordinates signal collection, Agent 1, Agent 2, Agent 3 (Auto-Smoke Sandbox), Marketplace, and push."""

    def __init__(self, db: Database) -> None:
        self.db = db

    async def backfill_marketplace_from_latest(
        self,
        *,
        auto_smoke_limit: int = 4,
        allow_sandbox_network: bool = True,
        export_static: bool = True,
    ) -> int:
        """Backfills the Opportunity Marketplace from the latest existing report and runs initial auto-smoke probes."""
        latest = self.db.get_latest_report()
        if not latest:
            return 0
        market = MarketplaceService(self.db)
        synced = market.sync_opportunities_from_report(latest.opportunities)
        runner = SandboxExperimentRunner(allow_network=allow_sandbox_network)
        untested = [
            it for it in synced if it.stage == MarketStage.L0_CANDIDATE and it.experiment_count == 0
        ]
        untested.sort(key=lambda x: x.theoretical_roi_score, reverse=True)
        for candidate in untested[:auto_smoke_limit]:
            exp = await runner.run_probe(candidate, execution_mode="auto_smoke")
            market.record_experiment(candidate.fingerprint, exp, auto_transition=True)
        if export_static:
            self.db.export_static_snapshots()
        return len(synced)

    async def execute_pipeline(
        self,
        *,
        period_type: Literal["daily", "weekly", "manual"] = "daily",
        send_notifications: bool = True,
        export_static: bool = True,
        auto_smoke_sandbox: bool = True,
        auto_smoke_limit: int = 4,
        allow_sandbox_network: bool = True,
        run_id: str | None = None,
        progress_cb: Callable[[str, int, str], None] | None = None,
    ) -> IntelligenceReport:
        def _notify_progress(stage: str, pct: int, msg: str) -> None:
            if run_id:
                self.db.update_run_job(run_id, stage=stage, progress=pct, message=msg)
            if progress_cb:
                progress_cb(stage, pct, msg)

        settings = self.db.get_raw_settings()
        llm = LLMClient(
            api_key=settings.get("llm_api_key", ""),
            base_url=settings.get("llm_base_url", "https://api.deepseek.com/v1"),
            model=settings.get("llm_model", "deepseek-chat"),
        )
        threshold = int(settings.get("high_roi_threshold") or 82)
        market = MarketplaceService(self.db)
        market.compact_duplicate_items()
        falsified_memory = market.get_falsified_memory()
        existing_inventory = market.get_active_inventory_memory()
        proven_winners = market.get_proven_winners_memory()
        stoploss_warnings = market.get_stoploss_warnings_memory()
        from backend.journey.service import FeedbackOptimizationService

        customer_feedbacks = FeedbackOptimizationService(self.db).get_agent2_feedback_memory()

        _notify_progress("collecting", 15, "正在并发采集 HuggingFace、ArXiv、GitHub、HN 与实时买单需求线索...")
        collector = MultiSourceCollector()
        signals = await collector.collect_all()

        _notify_progress("agent1_analyzing", 40, f"已捕获 {len(signals)} 条信号，Agent 1 正在进行 L1-L5 五层技术洞察...")
        agent1 = TechInsightAgent(llm)
        tech_insights, exec_summary, takeaways, engine_mode = await agent1.analyze(signals)

        _notify_progress("agent2_evaluating", 65, "Agent 2 正在结合实盘盈利飞轮、客户反馈优化点与证伪避坑库评估六大变现赛道...")
        agent2 = MonetizationResearchAgent(llm)
        opportunities = await agent2.research(
            tech_insights,
            signals,
            high_roi_threshold=threshold,
            falsified_memory=falsified_memory,
            existing_inventory=existing_inventory,
            proven_winners=proven_winners,
            stoploss_warnings=stoploss_warnings,
            customer_feedbacks=customer_feedbacks,
        )

        _notify_progress("sandbox_verifying", 80, "正在同步归并机会市场并对高优候选执行沙箱自动冒烟实验 (Gate 1)...")
        synced_market_items = market.sync_opportunities_from_report(opportunities)
        if auto_smoke_sandbox and auto_smoke_limit > 0:
            runner = SandboxExperimentRunner(allow_network=allow_sandbox_network)
            candidates = [
                it
                for it in synced_market_items
                if it.stage == MarketStage.L0_CANDIDATE and it.experiment_count == 0
            ]
            candidates.sort(key=lambda x: x.theoretical_roi_score, reverse=True)
            for cand in candidates[:auto_smoke_limit]:
                exp = await runner.run_probe(cand, execution_mode="auto_smoke")
                market.record_experiment(cand.fingerprint, exp, auto_transition=True)
        market.auto_promote_flagship_l3(max_l3_count=3)

        now_bj = datetime.now(BEIJING_TZ)
        date_label = now_bj.strftime("%Y-%m-%d")
        time_label = now_bj.strftime("%Y-%m-%d %H:%M (UTC+8)")
        period_cn = {"daily": "每日洞察简报", "weekly": "每周深度研报", "manual": "即时触发研报"}[period_type]
        report_id = f"rep_{now_bj.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}"

        source_counts = dict(Counter(s.source_type for s in signals))
        layer_counts = dict(Counter(i.layer_code for i in tech_insights))
        high_roi_count = sum(1 for o in opportunities if o.roi_score >= threshold)
        avg_auto = round(sum(o.automation_rate for o in opportunities) / len(opportunities)) if opportunities else 0

        report = IntelligenceReport(
            id=report_id,
            title=f"AI 新技术与自动变现机会雷达 · {period_cn} ({date_label})",
            period_type=period_type,
            generated_at=time_label,
            engine_mode=engine_mode,
            executive_summary=exec_summary,
            key_takeaways=takeaways,
            source_stats=source_counts,
            layer_counts=layer_counts,
            high_roi_count=high_roi_count,
            avg_automation_rate=avg_auto,
            tech_insights=tech_insights,
            opportunities=opportunities,
            raw_signals=select_balanced_raw_signals(signals, max_total=28, min_payable_leads=10),
        )

        if send_notifications:
            from backend.ledger.service import RevenueLedgerService

            _notify_progress("notifying", 90, "正在合成实盘生存记分牌与买单线索速递并投递推送...")
            dispatcher = NotificationDispatcher(settings)
            already_alerted = self.db.get_alerted_fingerprints()
            ledger_summary = RevenueLedgerService(self.db).get_summary()
            payable_leads = sorted(
                [s for s in signals if s.signal_intent == "payable_lead"],
                key=lambda x: x.readiness_score,
                reverse=True,
            )[:5]
            notif_results, newly_alerted = await dispatcher.dispatch_report(
                report,
                already_alerted,
                ledger_summary=ledger_summary,
                payable_leads=payable_leads,
            )
            report.notification_results = notif_results
            for nr in notif_results:
                log_fn = logger.error if nr.get("status") == "error" else logger.info
                log_fn(
                    "[NOTIFY] channel=%s | kind=%s | status=%s | detail=%s",
                    nr.get("channel"),
                    nr.get("kind"),
                    nr.get("status"),
                    nr.get("detail"),
                )
            if newly_alerted:
                self.db.record_alerts(newly_alerted)

        _notify_progress("saving", 96, "正在持久化研报、机会市场漏斗与移动端离线快照...")
        self.db.save_report(report)
        if export_static:
            self.db.export_static_snapshots()

        if run_id:
            self.db.update_run_job(
                run_id,
                status="completed",
                stage="completed",
                progress=100,
                message="多 Agent 洞察与沙箱自动冒烟验证完毕！",
                report_id=report.id,
                finished=True,
            )

        return self.db.get_report(report.id) or report
