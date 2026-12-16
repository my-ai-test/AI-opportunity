from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.database import Database
from backend.models import (
    MARKET_STAGE_META,
    MarketStage,
    MarketplaceOpportunity,
    MonetizationOpportunity,
    SandboxExperimentResult,
    StageTransitionRecord,
    ValueTier,
)

BEIJING_TZ = timezone(timedelta(hours=8))


class MarketplaceGateError(ValueError):
    """Raised when an opportunity transition violates empirical sandbox verification gates."""


def _now_bj() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def compute_composite_and_tier(
    theoretical_roi: int,
    empirical_score: int | None,
    automation_rate: int,
    realized_bonus: int = 0,
) -> tuple[int, ValueTier]:
    if empirical_score is None:
        # Unverified hypotheses are capped below S-tier until validated by sandbox or real revenue
        base = min(77, round(0.75 * theoretical_roi + 0.15 * automation_rate))
    else:
        base = round(0.40 * theoretical_roi + 0.40 * empirical_score + 0.20 * automation_rate)
    composite = max(0, min(99, base + int(realized_bonus)))

    if composite >= 85 and (empirical_score is not None or realized_bonus > 0):
        tier = ValueTier.S
    elif composite >= 78:
        tier = ValueTier.A
    elif composite >= 68:
        tier = ValueTier.B
    else:
        tier = ValueTier.C
    return composite, tier


def generate_opensdd_feature_spec(item: MarketplaceOpportunity) -> str:
    """Generates an openSDD V5 compliant L1-FEATURE_SPEC.md draft for an L3 High-Value opportunity."""
    from backend.journey.service import ensure_opportunity_user_journey
    from backend.valuation.service import ensure_opportunity_commercial_valuation

    uj = ensure_opportunity_user_journey(item)
    cv = ensure_opportunity_commercial_valuation(item)
    today = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
    slug = item.fingerprint.replace("opp_", "").upper()[:6]
    exp = item.latest_experiment
    margin_str = f"{exp.ledger.net_margin_pct}%" if exp else item.gross_margin
    cost_str = f"¥{exp.ledger.api_compute_cost_yuan}" if exp else item.startup_cost
    platforms = "、".join(item.target_platforms) or item.track_name

    sop_lines = "\n".join(
        f"- 阶段 {st.step}（{st.stage} · {st.automation_mode}）：{st.action}"
        for st in item.workflow_steps
    )
    risk_lines = "\n".join(f"- {r}" for r in item.risk_warnings) or "- 遵守目标平台合规风控规则"
    valuation_lines = (
        f"- **综合商业可行性指数 (CVI)**：`{cv.cvi_score}/100`（战略裁决：**{cv.strategic_verdict}**）｜ **Ulwick ODI 刚需分**：`{cv.odi_opportunity_score}/20`\n"
        f"- **黄金抢滩垂域切口 (MIT Beachhead Wedge)**：{cv.winning_vertical_wedge}\n"
        f"- **垂域致胜逻辑**：{cv.why_this_wedge_wins}\n"
        f"- **同向成功标杆案例**：{cv.success_case_archetype}\n"
        f"- **同向失败反面教材**：{cv.failure_anti_pattern}\n"
        f"- **目标买单画像与容量 (SAM / SOM)**：{cv.target_buyer_persona} ｜ 容量：{cv.sam_user_volume}（12个月目标：{cv.som_12m_target}）\n"
        f"- **平台触达与转化漏斗 (Reforge Fit `{cv.channel_fit_score}/100`)**：{cv.reach_and_conversion_funnel}\n"
        f"- **付费意愿锚点 (Simon-Kucher WTP `{cv.wtp_score}/100`)**：{cv.wtp_value_anchor}（{cv.willingness_to_pay_analysis}）"
    )
    journey_lines = (
        f"1. **账号注册与空间开通**：{uj.account_and_registration}\n"
        f"2. **资质认证与零执照冷启动绕行**：{uj.kyc_and_certification}\n"
        f"3. **交付载体建置**：{uj.workspace_and_asset_provisioning}\n"
        f"4. **收款配置、触发方式与 T+N 到账周期**：{uj.payment_and_settlement}\n"
        f"5. **获客破冰与防扯皮验收**：{uj.delivery_and_acceptance_journey}\n"
        f"6. **售后客户 Feedback 采集机制**：{uj.feedback_collection_mechanism}\n"
        f"7. **产品改进优化与续费扩品飞轮**：{uj.iteration_and_expansion_loop}"
    )

    return f"""---
title: "{item.title} 自动化变现专案"
type: feature-spec
id: "HV-{slug}"
status: "draft"
priority: "P0"
created: "{today}"
author: "AI Opportunity Marketplace"
depends_on: ["001", "011", "012"]
required_by: []
layer: "B"
mvp: true
release: "v2.7"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
user_journey_ref: "SDD/01-specs/USER_JOURNEY_SPEC.md v1.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-HV-{slug}: {item.title}

## 概述

本规格书由「机会市场」在机会 `{item.fingerprint}` 通过沙箱实测并晋升 **L3 高价值重点投入阶段** 时自动生成。
- **核心商业闭环**：{item.tagline}
- **目标平台**：{platforms}
- **沙箱实测经济指标**：综合价值分 `{item.composite_value_score}/100`（等级 `{item.value_tier.value}`）｜ 单单元算力成本 `{cost_str}` ｜ 实测净毛利率 `{margin_str}` ｜ 自动化率 `{item.automation_rate}%`

**范围边界（Out of Scope）**:
- 严禁绕过人工终审卡点（`{item.human_checkpoint}`）执行无监管违规群发。
{risk_lines}

---

## 五维权威商业价值研判与黄金垂域切口（MIT Beachhead × Ulwick ODI × Reforge × Simon-Kucher）
{valuation_lines}

---

## 用户故事

### US-001: 端到端准入、生产、收款与客户反馈迭代闭环
作为 **独立变现运营者**，
我想要 **在锁定的黄金垂域切口上按七阶端到端用户旅程完成账号认证与收款配置，一键运行从需求捕获到交付物生成与售后 Feedback 优化的闭环管线**，
以便 **以 `{margin_str}` 的高净毛利率在 {platforms} 持续规模化交付并靠客户反馈复利续费**。

---

## 端到端七阶商业用户旅程基线（开户 → 认证 → 载体 → 收款账期 → 交付 → Feedback → 迭代）
{journey_lines}

---

## 核心生产 SOP 流程基线
{sop_lines}

---

## 验收标准

### AC-HV{slug}-001: 端到端交付物生成与Schema质检 [类型: 核心管线] [状态: TODO]
WHEN 定时触发器或手动任务输入目标赛道信号
THE SYSTEM SHALL 自动完成采集与交付物生成，输出符合平台格式规范的成品包并记录单次 Token 成本（目标单次成本 <= {cost_str}）。

### AC-HV{slug}-002: 人工终审卡点与合规拦截 [类型: 风控护栏] [状态: TODO]
WHEN 生成产物进入待发布队列
THE SYSTEM SHALL 执行平台违禁词与质量断言自检，并在 `{item.human_checkpoint}` 环节推送预览摘要等待人工一键确认。

### AC-HV{slug}-003: 单笔经济账本、停损熔断与客户 Feedback 迭代闭环 [类型: 成本与反馈护栏] [状态: TODO]
WHEN 单任务连续重试超阈值或收到客户误报/卡点 Feedback
THE SYSTEM SHALL 自动触发成本硬熔断并将客户反馈同步至优化迭代队列，确保实盘净毛利率与续费率稳定维持在健康区间。
"""


class MarketplaceService:
    """Manages Opportunity Marketplace lifecycle, Gate 1/2 transitions, and falsification memory."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def sync_opportunities_from_report(
        self, opportunities: list[MonetizationOpportunity]
    ) -> list[MarketplaceOpportunity]:
        from backend.journey.service import build_end_to_end_user_journey, ensure_opportunity_user_journey
        from backend.marketplace.dedup import (
            build_canonical_key,
            find_best_matching_marketplace_item,
            merge_reference_links,
            merge_unique_strings,
        )
        from backend.valuation.service import ensure_opportunity_commercial_valuation

        now = _now_bj()
        synced_map: dict[str, MarketplaceOpportunity] = {}
        state_map = self.db.get_opportunity_states_map()
        active_pool = self.db.list_marketplace_items()

        for opp in opportunities:
            ensure_opportunity_user_journey(opp)
            ensure_opportunity_commercial_valuation(opp)
            existing = find_best_matching_marketplace_item(opp, active_pool)
            if existing is None:
                st = state_map.get(opp.fingerprint, {})
                composite, tier = compute_composite_and_tier(opp.roi_score, None, opp.automation_rate)
                init_tx = StageTransitionRecord(
                    from_stage=MarketStage.L0_CANDIDATE,
                    to_stage=MarketStage.L0_CANDIDATE,
                    trigger="system_init",
                    reason="由 Agent 2 洞察首次注册进入 L0 洞察候选池",
                    timestamp=now,
                )
                item = MarketplaceOpportunity(
                    fingerprint=opp.fingerprint,
                    track=opp.track,
                    track_name=opp.track_name,
                    title=opp.title,
                    tagline=opp.tagline,
                    target_platforms=opp.target_platforms,
                    stage=MarketStage.L0_CANDIDATE,
                    stage_label=MARKET_STAGE_META[MarketStage.L0_CANDIDATE.value]["name"],
                    value_tier=tier,
                    theoretical_roi_score=opp.roi_score,
                    empirical_feasibility_score=None,
                    composite_value_score=composite,
                    expected_monthly_revenue=opp.expected_monthly_revenue,
                    startup_cost=opp.startup_cost,
                    payback_period=opp.payback_period,
                    gross_margin=opp.gross_margin,
                    difficulty_score=opp.difficulty_score,
                    difficulty_level=opp.difficulty_level,
                    automation_rate=opp.automation_rate,
                    human_checkpoint=opp.human_checkpoint,
                    tech_stack_required=opp.tech_stack_required,
                    workflow_steps=opp.workflow_steps,
                    mvp_48h_plan=opp.mvp_48h_plan,
                    acceptance_and_settlement=opp.acceptance_and_settlement,
                    risk_warnings=opp.risk_warnings,
                    reference_links=opp.reference_links,
                    first_seen_at=now,
                    last_updated_at=now,
                    report_occurrences=1,
                    transition_history=[init_tx],
                    bookmarked=bool(st.get("bookmarked", opp.bookmarked)),
                    user_note=str(st.get("user_note", opp.user_note)),
                    canonical_key=build_canonical_key(opp.track.value, opp.title),
                    merged_titles=[],
                    sandbox_params_hint=dict(opp.sandbox_params_hint or {}),
                    user_journey=opp.user_journey,
                    commercial_valuation=opp.commercial_valuation,
                )
                ensure_opportunity_user_journey(item)
                ensure_opportunity_commercial_valuation(item)
                active_pool.append(item)
            else:
                # Rewrite report opportunity fingerprint to canonical record so UI & High-ROI alert dedup align
                opp.fingerprint = existing.fingerprint
                st = state_map.get(existing.fingerprint, {})
                item = existing
                item.theoretical_roi_score = max(item.theoretical_roi_score, opp.roi_score)
                item.target_platforms = merge_unique_strings(item.target_platforms, opp.target_platforms, limit=6)
                item.tech_stack_required = merge_unique_strings(
                    item.tech_stack_required, opp.tech_stack_required, limit=8
                )
                item.reference_links = merge_reference_links(item.reference_links, opp.reference_links, limit=6)
                if opp.sandbox_params_hint:
                    item.sandbox_params_hint = {**(item.sandbox_params_hint or {}), **opp.sandbox_params_hint}
                if opp.user_journey:
                    item.user_journey = build_end_to_end_user_journey(
                        track=item.track,
                        title=item.title,
                        target_platforms=item.target_platforms,
                        human_checkpoint=item.human_checkpoint,
                        acceptance_and_settlement=item.acceptance_and_settlement,
                        raw_llm_journey=opp.user_journey,
                    )
                else:
                    ensure_opportunity_user_journey(item)
                if opp.commercial_valuation is not None and item.commercial_valuation is None:
                    item.commercial_valuation = opp.commercial_valuation
                ensure_opportunity_commercial_valuation(item)
                if not item.canonical_key:
                    item.canonical_key = build_canonical_key(item.track.value, item.title)
                incoming_title = opp.title.strip()
                if incoming_title and incoming_title != item.title.strip():
                    item.merged_titles = merge_unique_strings(item.merged_titles, [incoming_title], limit=10)
                item.last_updated_at = now
                item.report_occurrences += 1
                r_bonus = (
                    4
                    if item.realized_health_status == "proven_winner"
                    else (-8 if item.realized_health_status == "stop_loss_warning" else 0)
                )
                composite, tier = compute_composite_and_tier(
                    item.theoretical_roi_score,
                    item.empirical_feasibility_score,
                    item.automation_rate,
                    realized_bonus=r_bonus,
                )
                item.composite_value_score = composite
                item.value_tier = tier
                if st:
                    item.bookmarked = bool(st.get("bookmarked", item.bookmarked))
                    item.user_note = str(st.get("user_note", item.user_note))

            self.db.save_marketplace_item(item)
            synced_map[item.fingerprint] = item

        return list(synced_map.values())

    def record_experiment(
        self,
        fingerprint: str,
        experiment: SandboxExperimentResult,
        auto_transition: bool = True,
    ) -> MarketplaceOpportunity:
        item = self.db.get_marketplace_item(fingerprint)
        if not item:
            raise KeyError(f"未在机会市场中找到 {fingerprint}")

        self.db.save_sandbox_experiment(experiment)

        item.experiment_count += 1
        if experiment.passed:
            item.pass_count += 1
        else:
            item.fail_count += 1

        item.latest_experiment = experiment
        item.empirical_feasibility_score = experiment.feasibility_score
        item.last_updated_at = experiment.executed_at

        r_bonus = (
            4
            if item.realized_health_status == "proven_winner"
            else (-8 if item.realized_health_status == "stop_loss_warning" else 0)
        )
        composite, tier = compute_composite_and_tier(
            item.theoretical_roi_score,
            item.empirical_feasibility_score,
            item.automation_rate,
            realized_bonus=r_bonus,
        )
        item.composite_value_score = composite
        item.value_tier = tier

        if auto_transition:
            if (
                experiment.passed
                and experiment.feasibility_score >= 70
                and experiment.ledger.net_margin_pct > 0
                and item.stage in {MarketStage.L0_CANDIDATE, MarketStage.L1_SANDBOX}
            ):
                prev = item.stage
                item.stage = MarketStage.L2_FEASIBLE
                item.stage_label = MARKET_STAGE_META[MarketStage.L2_FEASIBLE.value]["name"]
                item.transition_history.append(
                    StageTransitionRecord(
                        from_stage=prev,
                        to_stage=MarketStage.L2_FEASIBLE,
                        trigger="auto_gate1",
                        reason=(
                            f"通过沙箱探针实测硬门禁（可行性 {experiment.feasibility_score}/100，"
                            f"单笔净利 ¥{experiment.ledger.net_profit_yuan} / 毛利率 {experiment.ledger.net_margin_pct}%），自动晋升 L2 可实现机会库"
                        ),
                        experiment_id=experiment.experiment_id,
                        timestamp=experiment.executed_at,
                    )
                )
            elif not experiment.passed and item.stage == MarketStage.L0_CANDIDATE:
                item.stage = MarketStage.L1_SANDBOX
                item.stage_label = MARKET_STAGE_META[MarketStage.L1_SANDBOX.value]["name"]
                item.transition_history.append(
                    StageTransitionRecord(
                        from_stage=MarketStage.L0_CANDIDATE,
                        to_stage=MarketStage.L1_SANDBOX,
                        trigger="sandbox_retry",
                        reason=experiment.failure_root_cause or "首次沙箱实验未达标，进入 L1 沙箱调试阶段待调参复测",
                        experiment_id=experiment.experiment_id,
                        timestamp=experiment.executed_at,
                    )
                )

        self.db.save_marketplace_item(item)
        return item

    def transition_stage(
        self,
        fingerprint: str,
        target_stage: MarketStage,
        reason: str = "",
    ) -> MarketplaceOpportunity:
        item = self.db.get_marketplace_item(fingerprint)
        if not item:
            raise KeyError(f"未在机会市场中找到 {fingerprint}")

        # Hard Gate Enforcement: Cannot enter L2_FEASIBLE or L3_HIGH_VALUE without passing sandbox proof
        if target_stage in {MarketStage.L2_FEASIBLE, MarketStage.L3_HIGH_VALUE}:
            has_passed_proof = item.pass_count > 0 or (
                item.latest_experiment is not None and item.latest_experiment.passed
            )
            if not has_passed_proof:
                raise MarketplaceGateError(
                    "门禁拦截：该机会尚未通过任何沙箱真机实验验证（无 passed=true 实测证据），严禁越级导入「可实现」或「高价值投入」阶段！请先在沙箱中运行并调通实验。"
                )

        prev_stage = item.stage
        now = _now_bj()
        clean_reason = reason.strip()

        item.stage = target_stage
        item.stage_label = MARKET_STAGE_META[target_stage.value]["name"]
        item.last_updated_at = now

        trigger = "manual_review"
        if target_stage == MarketStage.FALSIFIED:
            trigger = "falsified_reject"
            item.falsified_reason = clean_reason or (
                item.latest_experiment.failure_root_cause
                if item.latest_experiment and item.latest_experiment.failure_root_cause
                else "经实测评估商业闭环或风控不可行，归入证伪淘汰库"
            )
            clean_reason = item.falsified_reason
        elif target_stage == MarketStage.L3_HIGH_VALUE:
            if not item.sdd_spec_draft:
                item.sdd_spec_draft = generate_opensdd_feature_spec(item)
            clean_reason = clean_reason or "实测可行且高价值复核通过，正式立项进入 L3 高价值重点投入并生成 openSDD 规格书"
        else:
            clean_reason = clean_reason or f"状态调整为 {item.stage_label}"

        item.transition_history.append(
            StageTransitionRecord(
                from_stage=prev_stage,
                to_stage=target_stage,
                trigger=trigger,  # type: ignore[arg-type]
                reason=clean_reason,
                experiment_id=item.latest_experiment.experiment_id if item.latest_experiment else "",
                timestamp=now,
            )
        )

        self.db.save_marketplace_item(item)
        return item

    def auto_promote_flagship_l3(self, max_l3_count: int = 3) -> list[MarketplaceOpportunity]:
        """Gate 2 Auto-Promotion: Graduates multi-occurrence (>=2) or proven-winner S-tier verified opportunities into L3_HIGH_VALUE."""
        all_items = self.db.list_marketplace_items()
        existing_l3 = [i for i in all_items if i.stage == MarketStage.L3_HIGH_VALUE]
        slots = max(0, max_l3_count - len(existing_l3))
        if slots == 0:
            return []

        eligible: list[MarketplaceOpportunity] = []
        for item in all_items:
            if item.stage != MarketStage.L2_FEASIBLE:
                continue
            has_proof = item.pass_count > 0 or (
                item.latest_experiment is not None and item.latest_experiment.passed
            )
            if not has_proof:
                continue
            if item.value_tier != ValueTier.S or item.composite_value_score < 85:
                continue
            if item.realized_health_status == "stop_loss_warning":
                continue
            if item.report_occurrences >= 2 or item.realized_health_status == "proven_winner":
                eligible.append(item)

        eligible.sort(
            key=lambda x: (
                1 if x.realized_health_status == "proven_winner" else 0,
                x.composite_value_score,
                x.report_occurrences,
            ),
            reverse=True,
        )

        promoted: list[MarketplaceOpportunity] = []
        now = _now_bj()
        for cand in eligible[:slots]:
            prev_stage = cand.stage
            cand.stage = MarketStage.L3_HIGH_VALUE
            cand.stage_label = MARKET_STAGE_META[MarketStage.L3_HIGH_VALUE.value]["name"]
            cand.last_updated_at = now
            if not cand.sdd_spec_draft:
                cand.sdd_spec_draft = generate_opensdd_feature_spec(cand)
            why = (
                f"实盘已验证盈利赢家（净利 ¥{cand.realized_net_profit_yuan}）"
                if cand.realized_health_status == "proven_winner"
                else f"跨 {cand.report_occurrences} 期研报持续印证且沙箱实测达 S 级（综合分 {cand.composite_value_score}/100）"
            )
            cand.transition_history.append(
                StageTransitionRecord(
                    from_stage=prev_stage,
                    to_stage=MarketStage.L3_HIGH_VALUE,
                    trigger="auto_gate2",
                    reason=f"通过 Gate 2 旗舰晋升门禁：{why}，自动晋升 L3 高价值重点投入并生成 openSDD 规格书",
                    experiment_id=cand.latest_experiment.experiment_id if cand.latest_experiment else "",
                    timestamp=now,
                )
            )
            self.db.save_marketplace_item(cand)
            promoted.append(cand)
        return promoted

    def list_marketplace(
        self,
        *,
        stage: str = "ALL",
        tier: str = "ALL",
        track: str = "ALL",
    ) -> dict[str, Any]:
        all_items = self.db.list_marketplace_items()
        state_map = self.db.get_opportunity_states_map()
        for it in all_items:
            st = state_map.get(it.fingerprint)
            if st:
                it.bookmarked = bool(st["bookmarked"])
                it.user_note = str(st["user_note"])

        stage_counter = Counter(i.stage.value for i in all_items)
        tier_counter = Counter(i.value_tier.value for i in all_items if i.stage != MarketStage.FALSIFIED)

        funnel_counts = {s.value: stage_counter.get(s.value, 0) for s in MarketStage}
        tier_counts = {t.value: tier_counter.get(t.value, 0) for t in ValueTier}

        filtered = all_items
        if stage and stage != "ALL":
            filtered = [i for i in filtered if i.stage.value == stage]
        if tier and tier != "ALL":
            filtered = [i for i in filtered if i.value_tier.value == tier]
        if track and track != "ALL":
            if track == "BOOKMARKED":
                filtered = [i for i in filtered if i.bookmarked]
            else:
                filtered = [i for i in filtered if i.track.value == track]

        # Sort: L3 -> L2 -> L1 -> L0 -> FALSIFIED, then composite_value_score DESC
        stage_rank = {
            MarketStage.L3_HIGH_VALUE: 0,
            MarketStage.L2_FEASIBLE: 1,
            MarketStage.L1_SANDBOX: 2,
            MarketStage.L0_CANDIDATE: 3,
            MarketStage.FALSIFIED: 4,
        }
        filtered.sort(key=lambda x: (stage_rank.get(x.stage, 9), -x.composite_value_score))

        return {
            "funnel_counts": funnel_counts,
            "tier_counts": tier_counts,
            "total_count": len(all_items),
            "items": filtered,
        }

    def get_falsified_memory(self) -> list[dict[str, str]]:
        """Returns disproven opportunities and their root causes to feed back into Agent 2."""
        all_items = self.db.list_marketplace_items()
        return [
            {
                "fingerprint": i.fingerprint,
                "track": i.track.value,
                "title": i.title,
                "falsified_reason": i.falsified_reason or "沙箱实测证伪未通过",
            }
            for i in all_items
            if i.stage == MarketStage.FALSIFIED
        ]

    def get_active_inventory_memory(self) -> list[dict[str, Any]]:
        """Returns active (non-falsified) marketplace inventory summary so Agent 2 avoids duplicate creation."""
        all_items = self.db.list_marketplace_items()
        return [
            {
                "fingerprint": i.fingerprint,
                "track": i.track.value,
                "stage": i.stage.value,
                "title": i.title,
                "target_platforms": i.target_platforms[:4],
                "tagline": i.tagline[:100],
            }
            for i in all_items
            if i.stage != MarketStage.FALSIFIED
        ]

    def get_proven_winners_memory(self) -> list[dict[str, Any]]:
        """Returns live cash-positive opportunities to drive Agent 2 adjacent monetization expansion."""
        all_items = self.db.list_marketplace_items()
        return [
            {
                "fingerprint": i.fingerprint,
                "track": i.track.value,
                "title": i.title,
                "realized_net_profit_yuan": i.realized_net_profit_yuan,
                "realized_order_count": i.realized_order_count,
            }
            for i in all_items
            if i.stage != MarketStage.FALSIFIED and i.realized_health_status == "proven_winner"
        ]

    def get_stoploss_warnings_memory(self) -> list[dict[str, Any]]:
        """Returns high-effort / high-burn zero-return opportunities to warn Agent 2 against bad unit economics."""
        all_items = self.db.list_marketplace_items()
        return [
            {
                "fingerprint": i.fingerprint,
                "track": i.track.value,
                "title": i.title,
                "realized_cost_yuan": i.realized_cost_yuan,
                "realized_attempt_count": i.realized_attempt_count,
            }
            for i in all_items
            if i.stage != MarketStage.FALSIFIED and i.realized_health_status == "stop_loss_warning"
        ]

    def compact_duplicate_items(self) -> dict[str, Any]:
        """Idempotently merges cross-report duplicate opportunities within each track, keeping highest verified stage."""
        from backend.ledger.service import RevenueLedgerService, evaluate_realized_health
        from backend.marketplace.dedup import (
            STAGE_PRIORITY,
            build_canonical_key,
            choose_primary_and_secondary,
            compute_opportunity_similarity,
            merge_reference_links,
            merge_unique_strings,
        )

        items = self.db.list_marketplace_items()
        # Process highest-maturity items first for deterministic convergence
        items.sort(
            key=lambda x: (
                -STAGE_PRIORITY.get(x.stage, 1),
                -x.composite_value_score,
                x.first_seen_at or "",
                x.fingerprint,
            )
        )

        survivors: list[MarketplaceOpportunity] = []
        merged_pairs: list[dict[str, str]] = []

        for candidate in items:
            if not candidate.canonical_key:
                candidate.canonical_key = build_canonical_key(candidate.track.value, candidate.title)

            matched_idx: int | None = None
            best_sim = -1.0
            for idx, existing in enumerate(survivors):
                if existing.track != candidate.track:
                    continue
                metrics = compute_opportunity_similarity(
                    track_a=candidate.track.value,
                    title_a=candidate.title,
                    platforms_a=candidate.target_platforms,
                    tagline_a=candidate.tagline,
                    track_b=existing.track.value,
                    title_b=existing.title,
                    platforms_b=existing.target_platforms,
                    tagline_b=existing.tagline,
                )
                if metrics["is_duplicate"]:
                    score = (1.0 if metrics["exact_canonical"] else 0.0) + metrics["composite_similarity"]
                    if score > best_sim:
                        best_sim = score
                        matched_idx = idx

            if matched_idx is None:
                self.db.save_marketplace_item(candidate)
                survivors.append(candidate)
                continue

            incumbent = survivors[matched_idx]
            primary, secondary = choose_primary_and_secondary(incumbent, candidate)

            primary.report_occurrences = max(1, primary.report_occurrences) + max(1, secondary.report_occurrences)
            extra_titles = [
                t
                for t in [secondary.title, *(secondary.merged_titles or [])]
                if t and t.strip() != primary.title.strip()
            ]
            primary.merged_titles = merge_unique_strings(primary.merged_titles, extra_titles, limit=10)
            primary.target_platforms = merge_unique_strings(
                primary.target_platforms, secondary.target_platforms, limit=6
            )
            primary.tech_stack_required = merge_unique_strings(
                primary.tech_stack_required, secondary.tech_stack_required, limit=8
            )
            primary.reference_links = merge_reference_links(
                primary.reference_links, secondary.reference_links, limit=6
            )
            primary.theoretical_roi_score = max(primary.theoretical_roi_score, secondary.theoretical_roi_score)
            primary.automation_rate = max(primary.automation_rate, secondary.automation_rate)
            primary.experiment_count += secondary.experiment_count
            primary.pass_count += secondary.pass_count
            primary.fail_count += secondary.fail_count
            if primary.latest_experiment is None and secondary.latest_experiment is not None:
                sec_exp = secondary.latest_experiment
                sec_exp.fingerprint = primary.fingerprint
                primary.latest_experiment = sec_exp
                primary.empirical_feasibility_score = secondary.empirical_feasibility_score

            primary.bookmarked = bool(primary.bookmarked or secondary.bookmarked)
            if secondary.user_note and secondary.user_note not in (primary.user_note or ""):
                primary.user_note = (
                    f"{primary.user_note}\n{secondary.user_note}".strip()
                    if primary.user_note
                    else secondary.user_note
                )
            primary.sandbox_params_hint = {
                **(secondary.sandbox_params_hint or {}),
                **(primary.sandbox_params_hint or {}),
            }
            primary.canonical_key = build_canonical_key(primary.track.value, primary.title)
            if primary.first_seen_at and secondary.first_seen_at:
                primary.first_seen_at = min(primary.first_seen_at, secondary.first_seen_at)
            primary.last_updated_at = max(primary.last_updated_at or "", secondary.last_updated_at or "") or _now_bj()

            primary.realized_revenue_yuan = round(
                primary.realized_revenue_yuan + secondary.realized_revenue_yuan, 2
            )
            primary.realized_cost_yuan = round(
                primary.realized_cost_yuan + secondary.realized_cost_yuan, 2
            )
            primary.realized_net_profit_yuan = round(
                primary.realized_revenue_yuan - primary.realized_cost_yuan, 2
            )
            primary.realized_order_count = primary.realized_order_count + secondary.realized_order_count
            primary.realized_attempt_count = primary.realized_attempt_count + secondary.realized_attempt_count
            health, r_bonus = evaluate_realized_health(
                primary.realized_revenue_yuan,
                primary.realized_cost_yuan,
                primary.realized_order_count,
                primary.realized_attempt_count,
            )
            primary.realized_health_status = health

            composite, tier = compute_composite_and_tier(
                primary.theoretical_roi_score,
                primary.empirical_feasibility_score,
                primary.automation_rate,
                realized_bonus=r_bonus,
            )
            primary.composite_value_score = composite
            primary.value_tier = tier
            primary.transition_history.append(
                StageTransitionRecord(
                    from_stage=primary.stage,
                    to_stage=primary.stage,
                    trigger="system_init",
                    reason=f"跨期同源自动归并：吸收同赛道相似方案「{secondary.title}」({secondary.fingerprint})",
                    experiment_id=secondary.latest_experiment.experiment_id if secondary.latest_experiment else "",
                    timestamp=_now_bj(),
                )
            )

            self.db.reassign_sandbox_experiments(secondary.fingerprint, primary.fingerprint)
            self.db.remap_opportunity_references(secondary.fingerprint, primary.fingerprint)
            self.db.delete_marketplace_item(secondary.fingerprint)
            self.db.save_marketplace_item(primary)
            if self.db.list_ledger_entries(fingerprint=primary.fingerprint, limit=1):
                primary = RevenueLedgerService(self.db).recompute_opportunity_realized_metrics(primary.fingerprint)
            survivors[matched_idx] = primary
            merged_pairs.append(
                {
                    "kept_fingerprint": primary.fingerprint,
                    "kept_title": primary.title,
                    "merged_fingerprint": secondary.fingerprint,
                    "merged_title": secondary.title,
                }
            )

        return {
            "merged_count": len(merged_pairs),
            "remaining_count": len(survivors),
            "merged_pairs": merged_pairs,
        }
