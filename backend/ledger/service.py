from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid

from backend.database import Database
from backend.marketplace.service import compute_composite_and_tier
from backend.models import (
    LedgerEntry,
    LedgerEntryCreateRequest,
    MarketStage,
    MarketplaceOpportunity,
    RealizedHealthStatus,
    SurvivalLedgerSummary,
)

BEIJING_TZ = timezone(timedelta(hours=8))

STOP_LOSS_MIN_ATTEMPTS = 5
STOP_LOSS_MIN_COST_YUAN = 100.0
PROVEN_WINNER_SCORE_BONUS = 4
STOP_LOSS_SCORE_PENALTY = -8


def _now_bj_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def _current_month_bj() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m")


def evaluate_realized_health(
    revenue_yuan: float,
    cost_yuan: float,
    order_count: int,
    attempt_count: int,
) -> tuple[RealizedHealthStatus, int]:
    """
    Classifies live operational performance and returns (status, composite_score_delta):
    - proven_winner (+4): net profit > 0 and at least 1 real paid order
    - stop_loss_warning (-8): >= 5 execution attempts OR >= ¥100 spent with net profit <= 0
    - in_trial (0): live entries exist, still within trial budget
    - untested_live (0): zero live operational entries
    """
    net = round(float(revenue_yuan) - float(cost_yuan), 2)
    if net > 0 and order_count >= 1:
        return "proven_winner", PROVEN_WINNER_SCORE_BONUS
    if (attempt_count >= STOP_LOSS_MIN_ATTEMPTS or cost_yuan >= STOP_LOSS_MIN_COST_YUAN) and net <= 0:
        return "stop_loss_warning", STOP_LOSS_SCORE_PENALTY
    if revenue_yuan > 0 or cost_yuan > 0 or attempt_count > 0 or order_count > 0:
        return "in_trial", 0
    return "untested_live", 0


class RevenueLedgerService:
    """Manages real-world revenue/cost reconciliation, idempotent webhooks, survival targets, and ROI feedback."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def record_entry(
        self, req: LedgerEntryCreateRequest
    ) -> tuple[LedgerEntry, bool, MarketplaceOpportunity]:
        item = self.db.get_marketplace_item(req.fingerprint)
        if not item:
            raise KeyError(f"未在机会市场中找到 {req.fingerprint}")

        ext_id = (req.external_order_id or "").strip()
        if ext_id:
            existing = self.db.find_ledger_entry_by_external_id(req.fingerprint, ext_id)
            if existing is not None:
                return existing, True, item

        now_str = _now_bj_str()
        entry_id = f"led_{datetime.now(BEIJING_TZ).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        amt = 0.0 if req.entry_type == "attempt" else round(float(req.amount_yuan), 2)
        entry = LedgerEntry(
            entry_id=entry_id,
            fingerprint=item.fingerprint,
            opportunity_title=item.title,
            track=item.track,
            entry_type=req.entry_type,
            amount_yuan=amt,
            units=max(1, int(req.units)),
            channel=(req.channel or "manual").strip(),
            external_order_id=ext_id,
            note=(req.note or "").strip(),
            recorded_at=now_str,
        )
        self.db.save_ledger_entry(entry)
        updated_item = self.recompute_opportunity_realized_metrics(item.fingerprint)
        return entry, False, updated_item

    def recompute_opportunity_realized_metrics(self, fingerprint: str) -> MarketplaceOpportunity:
        item = self.db.get_marketplace_item(fingerprint)
        if not item:
            raise KeyError(f"未在机会市场中找到 {fingerprint}")

        entries = self.db.list_ledger_entries(fingerprint=fingerprint, limit=5000)
        rev = 0.0
        cost = 0.0
        orders = 0
        attempts = 0
        for e in entries:
            if e.entry_type == "revenue":
                rev += float(e.amount_yuan)
                orders += int(e.units)
                attempts += int(e.units)
            elif e.entry_type == "cost":
                cost += float(e.amount_yuan)
            elif e.entry_type == "attempt":
                attempts += int(e.units)

        rev = round(rev, 2)
        cost = round(cost, 2)
        net = round(rev - cost, 2)
        health, bonus = evaluate_realized_health(rev, cost, orders, attempts)

        item.realized_revenue_yuan = rev
        item.realized_cost_yuan = cost
        item.realized_net_profit_yuan = net
        item.realized_order_count = orders
        item.realized_attempt_count = attempts
        item.realized_health_status = health

        composite, tier = compute_composite_and_tier(
            item.theoretical_roi_score,
            item.empirical_feasibility_score,
            item.automation_rate,
            realized_bonus=bonus,
        )
        item.composite_value_score = composite
        item.value_tier = tier
        self.db.save_marketplace_item(item)
        return item

    def update_monthly_target(self, monthly_target_yuan: float) -> SurvivalLedgerSummary:
        self.db.update_settings({"monthly_survival_target_yuan": round(float(monthly_target_yuan), 2)})
        return self.get_summary()

    def get_summary(self, fingerprint: str | None = None) -> SurvivalLedgerSummary:
        raw_settings = self.db.get_raw_settings()
        target = max(100.0, float(raw_settings.get("monthly_survival_target_yuan") or 15000.0))
        cur_month = _current_month_bj()

        all_entries = self.db.list_ledger_entries(fingerprint=None, limit=5000)
        month_rev = 0.0
        month_cost = 0.0
        total_rev = 0.0
        total_cost = 0.0
        total_orders = 0
        total_attempts = 0

        for e in all_entries:
            is_cur_month = (e.recorded_at or "").startswith(cur_month)
            if e.entry_type == "revenue":
                total_rev += e.amount_yuan
                total_orders += e.units
                total_attempts += e.units
                if is_cur_month:
                    month_rev += e.amount_yuan
            elif e.entry_type == "cost":
                total_cost += e.amount_yuan
                if is_cur_month:
                    month_cost += e.amount_yuan
            elif e.entry_type == "attempt":
                total_attempts += e.units

        month_rev = round(month_rev, 2)
        month_cost = round(month_cost, 2)
        month_net = round(month_rev - month_cost, 2)
        total_rev = round(total_rev, 2)
        total_cost = round(total_cost, 2)
        total_net = round(total_rev - total_cost, 2)
        progress_pct = round(max(0.0, (month_net / target) * 100.0), 1) if target > 0 else 0.0

        market_items = [
            it for it in self.db.list_marketplace_items() if it.stage != MarketStage.FALSIFIED
        ]
        winners = sum(1 for it in market_items if it.realized_health_status == "proven_winner")
        stoploss = sum(1 for it in market_items if it.realized_health_status == "stop_loss_warning")

        recent = (
            self.db.list_ledger_entries(fingerprint=fingerprint, limit=30)
            if fingerprint
            else all_entries[:30]
        )

        return SurvivalLedgerSummary(
            monthly_target_yuan=target,
            current_month=cur_month,
            month_revenue_yuan=month_rev,
            month_cost_yuan=month_cost,
            month_net_profit_yuan=month_net,
            target_progress_pct=progress_pct,
            total_revenue_yuan=total_rev,
            total_cost_yuan=total_cost,
            total_net_profit_yuan=total_net,
            total_orders=total_orders,
            total_attempts=total_attempts,
            proven_winner_count=winners,
            stop_loss_warning_count=stoploss,
            recent_entries=recent,
        )

    def import_ledger_payload(
        self,
        entries: list[dict[str, object]],
        monthly_target_yuan: float | None = None,
    ) -> tuple[int, int, SurvivalLedgerSummary]:
        """
        Idempotently merges external/browser-exported ledger entries into SQLite.
        Deduplicates by both `entry_id` and non-empty `(fingerprint, external_order_id)`.
        """
        if monthly_target_yuan is not None and float(monthly_target_yuan) >= 100.0:
            self.db.update_settings({"monthly_survival_target_yuan": round(float(monthly_target_yuan), 2)})

        existing_ids = {e.entry_id for e in self.db.list_ledger_entries(fingerprint=None, limit=10000)}
        imported_count = 0
        skipped_count = 0
        affected_fps: set[str] = set()

        for raw in entries:
            if not isinstance(raw, dict):
                skipped_count += 1
                continue
            fp = str(raw.get("fingerprint") or "").strip()
            if not fp:
                skipped_count += 1
                continue
            item = self.db.get_marketplace_item(fp)
            if item is None:
                skipped_count += 1
                continue

            raw_entry_id = str(raw.get("entry_id") or "").strip()
            if raw_entry_id and raw_entry_id in existing_ids:
                skipped_count += 1
                continue

            ext_id = str(raw.get("external_order_id") or "").strip()
            if ext_id and self.db.find_ledger_entry_by_external_id(fp, ext_id) is not None:
                skipped_count += 1
                continue

            e_type = str(raw.get("entry_type") or "revenue").strip()
            if e_type not in {"revenue", "cost", "attempt"}:
                skipped_count += 1
                continue

            entry_id = raw_entry_id or f"led_{datetime.now(BEIJING_TZ).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
            amt = 0.0 if e_type == "attempt" else round(max(0.0, float(raw.get("amount_yuan") or 0.0)), 2)
            units = max(1, int(raw.get("units") or 1))
            recorded_at = str(raw.get("recorded_at") or "").strip() or _now_bj_str()

            entry = LedgerEntry(
                entry_id=entry_id,
                fingerprint=item.fingerprint,
                opportunity_title=str(raw.get("opportunity_title") or item.title),
                track=item.track,
                entry_type=e_type,  # type: ignore[arg-type]
                amount_yuan=amt,
                units=units,
                channel=str(raw.get("channel") or "static_sync").strip(),
                external_order_id=ext_id,
                note=str(raw.get("note") or "").strip(),
                recorded_at=recorded_at,
            )
            self.db.save_ledger_entry(entry)
            existing_ids.add(entry.entry_id)
            affected_fps.add(item.fingerprint)
            imported_count += 1

        for fp in affected_fps:
            self.recompute_opportunity_realized_metrics(fp)

        return imported_count, skipped_count, self.get_summary()

