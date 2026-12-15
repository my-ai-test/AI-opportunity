from __future__ import annotations

import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.agents.orchestrator import DualAgentOrchestrator
from backend.config import FRONTEND_DIR
from backend.database import Database
from backend.marketplace.service import MarketplaceGateError, MarketplaceService
from backend.models import (
    MONETIZATION_TRACK_META,
    MarketStage,
    MonetizationOpportunity,
    MonetizationTrack,
    WorkflowStep,
)
from backend.sandbox.runner import SandboxExperimentRunner


def _make_sample_opportunity(track: MonetizationTrack, idx: int = 1) -> MonetizationOpportunity:
    meta = MONETIZATION_TRACK_META[track.value]
    fp = f"opp_test_{track.value}_{idx}"
    return MonetizationOpportunity(
        id=f"{fp}_id",
        fingerprint=fp,
        track=track,
        track_name=meta["name"],
        title=f"{meta['short']}自动化闭环测试方案 #{idx}",
        tagline="基于沙箱探针验证最小可行商业闭环",
        target_platforms=["测试平台A", "测试平台B"],
        roi_score=86,
        expected_monthly_revenue="¥5,000 - ¥15,000",
        startup_cost="¥150/月",
        payback_period="7 天",
        gross_margin="85%",
        difficulty_score=4,
        difficulty_level="低门槛快启动",
        automation_rate=86,
        human_checkpoint="发布前人工抽检30秒",
        tech_stack_required=["DeepSeek API", "Sandbox Runner"],
        workflow_steps=[
            WorkflowStep(step=1, stage="采集", action="自动监听高意向需求", automation_mode="全自动"),
            WorkflowStep(step=2, stage="生成", action="自动产出标准化交付物", automation_mode="全自动"),
            WorkflowStep(step=3, stage="交付", action="人工卡点确认发布", automation_mode="人工卡点确认"),
        ],
        mvp_48h_plan=["Day 1: 跑通沙箱样稿", "Day 2: 小流量验证首单转化"],
        acceptance_and_settlement="按平台客观验收结算",
        risk_warnings=["严禁绕过人工审核无脑群发"],
        reference_links=[{"title": "GitHub Repo", "url": "https://github.com/algora-io/algora"}],
    )


@pytest.mark.asyncio
async def test_ac_fd001_001_all_six_track_sandbox_probes() -> None:
    """AC-FD001-001: Verify parameterized sandbox probes across all 6 monetization tracks."""
    runner = SandboxExperimentRunner(allow_network=False)
    for idx, track in enumerate(MonetizationTrack, start=1):
        opp = _make_sample_opportunity(track, idx)
        res = await runner.run_probe(opp, execution_mode="interactive_debug")
        assert res.passed is True, f"Expected baseline pass for {track.value}, got {res.failure_root_cause}"
        assert res.feasibility_score >= 75
        assert len(res.sample_artifact_content.strip()) > 20
        assert len(res.assertions) >= 3
        assert res.ledger.net_margin_pct > 0
        assert res.ledger.execution_latency_ms >= 1
        assert len(res.debug_logs) >= 2


@pytest.mark.asyncio
async def test_ac_fd001_002_cost_inversion_and_compliance_failure() -> None:
    """AC-FD001-002: Verify sandbox catches cost inversion and platform compliance violations."""
    runner = SandboxExperimentRunner(allow_network=False)

    # Case 1: Banned lead-gen keywords on Xiaohongshu social matrix
    social_opp = _make_sample_opportunity(MonetizationTrack.SOCIAL_MATRIX)
    bad_social = await runner.run_probe(
        social_opp,
        custom_params={"draft_copy_override": "日入过万稳赚不赔，快加微信号 vx:12345 领资料"},
    )
    assert bad_social.passed is False
    assert bad_social.feasibility_score < 70
    assert "敏感词" in bad_social.failure_root_cause
    assert len(bad_social.next_tuning_hint) > 5

    # Case 2: Severe compute cost inversion on AI video generation
    video_opp = _make_sample_opportunity(MonetizationTrack.VIDEO_GEN)
    bad_video = await runner.run_probe(
        video_opp,
        custom_params={"shot_count": 40, "cost_per_shot_yuan": 1.2, "expected_cps_orders": 0.3, "cps_commission_yuan": 5.0},
    )
    assert bad_video.passed is False
    assert bad_video.ledger.net_profit_yuan < 0
    assert bad_video.ledger.net_margin_pct <= 0
    assert "倒挂" in bad_video.failure_root_cause


@pytest.mark.asyncio
async def test_ac_fd001_003_and_004_pipeline_auto_smoke_and_gate1_promotion(tmp_path: Path) -> None:
    """AC-FD001-003 & AC-FD001-004: Pipeline registers L0 candidates, runs auto-smoke, and promotes passed items to L2_FEASIBLE."""
    db = Database(db_path=tmp_path / "market_pipeline.db")
    orchestrator = DualAgentOrchestrator(db)

    report = await orchestrator.execute_pipeline(
        period_type="daily",
        send_notifications=False,
        export_static=False,
        auto_smoke_sandbox=True,
        auto_smoke_limit=3,
        allow_sandbox_network=False,
    )
    assert len(report.opportunities) >= 6

    market = MarketplaceService(db)
    listing = market.list_marketplace()
    assert listing["total_count"] == len(report.opportunities)
    # 3 auto-smoked items should have passed Gate 1 into L2_FEASIBLE, remaining stay in L0_CANDIDATE
    assert listing["funnel_counts"][MarketStage.L2_FEASIBLE.value] == 3
    assert listing["funnel_counts"][MarketStage.L0_CANDIDATE.value] == len(report.opportunities) - 3

    l2_items = [i for i in listing["items"] if i.stage == MarketStage.L2_FEASIBLE]
    for item in l2_items:
        assert item.latest_experiment is not None
        assert item.latest_experiment.execution_mode == "auto_smoke"
        assert item.latest_experiment.passed is True
        assert item.value_tier.value in {"S", "A", "B"}
        assert any(tx.trigger == "auto_gate1" for tx in item.transition_history)


@pytest.mark.asyncio
async def test_ac_fd001_005_and_006_gate_rejection_and_l3_opensdd_spec_generation(tmp_path: Path) -> None:
    """AC-FD001-005 & AC-FD001-006: Reject unverified promotions (HTTP 422) and generate openSDD spec draft on L3 promotion."""
    db = Database(db_path=tmp_path / "gate_test.db")
    market = MarketplaceService(db)
    opp = _make_sample_opportunity(MonetizationTrack.PROBLEM_DIAGNOSIS)
    market.sync_opportunities_from_report([opp])

    # AC-FD001-005: Unverified L0 item MUST be blocked from jumping to L2_FEASIBLE or L3_HIGH_VALUE
    with pytest.raises(MarketplaceGateError):
        market.transition_stage(opp.fingerprint, MarketStage.L2_FEASIBLE, "试图跳过沙箱直接进可实现库")

    with pytest.raises(MarketplaceGateError):
        market.transition_stage(opp.fingerprint, MarketStage.L3_HIGH_VALUE, "试图跳过沙箱直接进高价值库")

    # Verify HTTP 422 mapping via FastAPI router logic
    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = db
    try:
        client = TestClient(FastAPI())
        # Test directly against main_mod.app
        with TestClient(main_mod.app) as api_client:
            resp_block = api_client.post(
                f"/api/marketplace/{opp.fingerprint}/transition",
                json={"target_stage": "L2_FEASIBLE", "reason": "未实验强行晋升"},
            )
            assert resp_block.status_code == 422

            # Now run a failed sandbox probe -> moves to L1_SANDBOX, still blocked from L3
            resp_fail_run = api_client.post(
                "/api/sandbox/run",
                json={
                    "fingerprint": opp.fingerprint,
                    "params": {"service_price_yuan": 5.0, "api_audit_cost_yuan": 20.0},
                    "auto_transition": True,
                },
            )
            assert resp_fail_run.status_code == 200
            assert resp_fail_run.json()["experiment"]["passed"] is False
            assert resp_fail_run.json()["opportunity"]["stage"] == "L1_SANDBOX"

            # Now tune parameters and pass sandbox -> auto-promotes to L2_FEASIBLE
            resp_pass_run = api_client.post(
                "/api/sandbox/run",
                json={
                    "fingerprint": opp.fingerprint,
                    "params": {"target_url": "https://example.com", "service_price_yuan": 399.0, "api_audit_cost_yuan": 2.0},
                    "auto_transition": True,
                },
            )
            assert resp_pass_run.status_code == 200
            assert resp_pass_run.json()["experiment"]["passed"] is True
            assert resp_pass_run.json()["opportunity"]["stage"] == "L2_FEASIBLE"

            # AC-FD001-006: Promote verified L2 opportunity to L3_HIGH_VALUE -> auto-generates openSDD spec!
            resp_l3 = api_client.post(
                f"/api/marketplace/{opp.fingerprint}/transition",
                json={"target_stage": "L3_HIGH_VALUE", "reason": "实测毛利超预期，正式立项投入"},
            )
            assert resp_l3.status_code == 200
            l3_opp = resp_l3.json()["opportunity"]
            assert l3_opp["stage"] == "L3_HIGH_VALUE"
            assert "type: feature-spec" in l3_opp["sdd_spec_draft"]
            assert "WHEN " in l3_opp["sdd_spec_draft"]
            assert "THE SYSTEM SHALL " in l3_opp["sdd_spec_draft"]

            spec_endpoint = api_client.get(f"/api/marketplace/{opp.fingerprint}/sdd-spec")
            assert spec_endpoint.status_code == 200
            assert spec_endpoint.json()["suggested_path"].startswith("SDD/01-specs/features/FD-HV-")
    finally:
        main_mod.db = orig_db


@pytest.mark.asyncio
async def test_ac_fd001_007_and_008_falsified_feedback_and_ci_static_persistence(tmp_path: Path) -> None:
    """AC-FD001-007 & AC-FD001-008: Falsified graveyard memory feeds Agent 2 and survives ephemeral CI restarts."""
    export_dir = tmp_path / "static_pages_data"

    # Runner 1: Run pipeline, falsify one opportunity, promote another to L3_HIGH_VALUE, export static JSON
    db1 = Database(db_path=tmp_path / "ci_runner_1.db")
    orch1 = DualAgentOrchestrator(db1)
    await orch1.execute_pipeline(
        period_type="daily",
        send_notifications=False,
        export_static=False,
        auto_smoke_sandbox=True,
        auto_smoke_limit=2,
        allow_sandbox_network=False,
    )
    market1 = MarketplaceService(db1)
    items1 = market1.list_marketplace()["items"]

    verified_item = next(i for i in items1 if i.stage == MarketStage.L2_FEASIBLE)
    untested_item = next(i for i in items1 if i.stage == MarketStage.L0_CANDIDATE)

    market1.transition_stage(verified_item.fingerprint, MarketStage.L3_HIGH_VALUE, "晋升L3孵化")
    market1.transition_stage(untested_item.fingerprint, MarketStage.FALSIFIED, "目标平台接口已关闭，实测证伪")

    falsified_mem = market1.get_falsified_memory()
    assert len(falsified_mem) == 1
    assert falsified_mem[0]["fingerprint"] == untested_item.fingerprint
    assert "接口已关闭" in falsified_mem[0]["falsified_reason"]

    db1.export_static_snapshots(target_dir=export_dir)
    assert (export_dir / "marketplace.json").exists()

    # Runner 2: Ephemeral fresh SQLite DB hydrates from export_dir and runs a new pipeline cycle
    db2 = Database(db_path=tmp_path / "ci_runner_2.db")
    db2.sync_from_static_dir(export_dir)
    orch2 = DualAgentOrchestrator(db2)
    rep2 = await orch2.execute_pipeline(
        period_type="manual",
        send_notifications=False,
        export_static=False,
        auto_smoke_sandbox=False,
        allow_sandbox_network=False,
    )

    # Agent 2 should filter out the falsified fingerprint from fresh recommendations
    rep2_fps = {o.fingerprint for o in rep2.opportunities}
    assert untested_item.fingerprint not in rep2_fps

    # Marketplace on Runner 2 still retains L3_HIGH_VALUE (with SDD draft) and FALSIFIED status!
    restored_l3 = db2.get_marketplace_item(verified_item.fingerprint)
    restored_falsified = db2.get_marketplace_item(untested_item.fingerprint)
    assert restored_l3 is not None and restored_l3.stage == MarketStage.L3_HIGH_VALUE
    assert "feature-spec" in restored_l3.sdd_spec_draft
    assert restored_falsified is not None and restored_falsified.stage == MarketStage.FALSIFIED

    # Check UI entry points exist in frontend/index.html
    index_html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    assert 'id="panel-opportunities"' in index_html
    assert 'id="panel-sandbox"' in index_html
    assert 'id="market-funnel-bar"' in index_html
    assert 'id="btn-run-sandbox"' in index_html
