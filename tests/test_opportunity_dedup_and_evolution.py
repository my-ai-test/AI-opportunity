from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest

from backend.agents.monetization_agent import AGENT2_SYSTEM_PROMPT, MonetizationResearchAgent
from backend.config import FRONTEND_DIR, STATIC_DATA_DIR
from backend.database import Database
from backend.marketplace.service import MarketplaceService
from backend.models import (
    MONETIZATION_TRACK_META,
    MarketStage,
    MonetizationOpportunity,
    MonetizationTrack,
    OpportunityGrade,
    TechInsightItem,
    TechLayer,
    WorkflowStep,
)
from backend.sandbox.runner import SandboxExperimentRunner, get_default_params_for_track


def _build_opp(
    *,
    fingerprint: str,
    track: MonetizationTrack,
    title: str,
    tagline: str,
    platforms: list[str],
    roi_score: int = 85,
    matched_fingerprint: str = "",
    sandbox_params_hint: dict[str, Any] | None = None,
) -> MonetizationOpportunity:
    meta = MONETIZATION_TRACK_META[track.value]
    return MonetizationOpportunity(
        id=f"{fingerprint}_1",
        fingerprint=fingerprint,
        track=track,
        track_name=meta["name"],
        title=title,
        tagline=tagline,
        target_platforms=platforms,
        roi_score=roi_score,
        expected_monthly_revenue="¥3,000 - ¥18,000",
        startup_cost="¥300/月",
        payback_period="20 天",
        gross_margin="82%",
        difficulty_score=5,
        difficulty_level="中等工程化",
        automation_rate=84,
        human_checkpoint="交付前人工核对关键指标与合规阈值",
        tech_stack_required=["飞书多维表 API", "定时采集调度"],
        workflow_steps=[
            WorkflowStep(step=1, stage="采集", action="定时巡检目标源增量", automation_mode="全自动"),
            WorkflowStep(step=2, stage="清洗", action="结构化抽取异常信号", automation_mode="全自动"),
            WorkflowStep(step=3, stage="审核", action="人工抽检告警阈值", automation_mode="人工卡点确认"),
        ],
        mvp_48h_plan=["Day 1: 跑通单源采集写入多维表", "Day 2: 邀约3位种子用户付费订阅"],
        acceptance_and_settlement="按月度或席位订阅结算",
        risk_warnings=["遵守目标站 robots 协议"],
        reference_links=[{"title": "参考入口", "url": f"https://example.com/{fingerprint}"}],
        matched_fingerprint=matched_fingerprint,
        sandbox_params_hint=dict(sandbox_params_hint or {}),
    )


class _FakeLLMClient:
    """Complete LLMClient mock factory for testing Agent 2 prompt context and JSON parsing."""

    def __init__(self, response_payload: dict[str, Any]) -> None:
        self.is_configured = True
        self.model = "mock-deepseek"
        self.captured_system_prompt = ""
        self.captured_user_prompt = ""
        self._payload = response_payload

    async def complete_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.35) -> dict[str, Any]:
        self.captured_system_prompt = system_prompt
        self.captured_user_prompt = user_prompt
        return self._payload


@pytest.mark.asyncio
async def test_ac_fd003_001_semantic_dedup_merges_variants_and_keeps_distinct_niches(tmp_path: Path) -> None:
    """AC-FD003-001: Cross-report semantic variants merge into verified L2 primary record while distinct niches stay separate."""
    db = Database(db_path=tmp_path / "dedup_sync.db")
    market = MarketplaceService(db)
    runner = SandboxExperimentRunner(allow_network=False)

    # Batch 1: Original Feishu/Notion monitoring opportunity enters L0 and passes sandbox into L2_FEASIBLE
    feishu_v1 = _build_opp(
        fingerprint="opp_0f180db43a15",
        track=MonetizationTrack.MICRO_SAAS,
        title="飞书/Notion 行业自动化监控系统订阅（竞品/舆情/招聘/价格监控）",
        tagline="长程常驻 Agent 巡检目标行业数据→自动写入飞书多维表格/Notion 数据库→按席位或月度订阅收费",
        platforms=["飞书多维表格/机器人", "Notion API", "独立站订阅页"],
        roi_score=85,
    )
    market.sync_opportunities_from_report([feishu_v1])
    exp = await runner.run_probe(feishu_v1, execution_mode="auto_smoke")
    market.record_experiment(feishu_v1.fingerprint, exp, auto_transition=True)
    assert db.get_marketplace_item("opp_0f180db43a15").stage == MarketStage.L2_FEASIBLE

    # Batch 2: Reworded Feishu/Notion variant + 2 cross-border video variants + 1 distinct novel video + 2 distinct social niches
    feishu_v2 = _build_opp(
        fingerprint="opp_9417dcbb1eba",
        track=MonetizationTrack.MICRO_SAAS,
        title="飞书/Notion 行业自动化监控订阅系统",
        tagline="把竞品降价、差评、政策或招聘监控做成飞书/Notion 订阅模板，按月收费",
        platforms=["飞书应用商店", "Notion Marketplace", "Gumroad"],
        roi_score=80,
    )
    video_ecom_v1 = _build_opp(
        fingerprint="opp_vid_ecom_1",
        track=MonetizationTrack.VIDEO_GEN,
        title="跨境商品短视频代码化混剪与多语种 A/B 投放素材管线",
        tagline="把 SKU 卖点、镜头和字幕参数化，一次渲染多语种多版本服务跨境卖家",
        platforms=["TikTok Shop", "YouTube Shorts", "Amazon 商品视频"],
    )
    video_ecom_v2 = _build_opp(
        fingerprint="opp_vid_ecom_2",
        track=MonetizationTrack.VIDEO_GEN,
        title="跨境多语种商品混剪带货视频矩阵（TikTok Shop / Amazon 站外引流）",
        tagline="抓取商品素材自动混剪多语种视频赚 TikTok Shop 佣金与站外引流",
        platforms=["TikTok Shop", "Amazon 站外引流", "YouTube Shorts"],
    )
    video_novel_distinct = _build_opp(
        fingerprint="opp_vid_novel_3",
        track=MonetizationTrack.VIDEO_GEN,
        title="代码化 AI 无脸知识/小说推文视频工厂（多语种短剧连载）",
        tagline="抓取番茄小说推文榜单生成悬念分镜，赚小说拉新 CPS 返佣",
        platforms=["抖音", "番茄小说推文计划", "哔哩哔哩创作激励"],
    )
    xhs_drygoods = _build_opp(
        fingerprint="opp_xhs_1",
        track=MonetizationTrack.SOCIAL_MATRIX,
        title="小红书垂直干货套图 + 虚拟资料自动发货",
        tagline="批量生成知识套图引流店铺虚拟资料自动发货",
        platforms=["小红书", "闲鱼", "微信小店"],
    )
    xhs_pet_distinct = _build_opp(
        fingerprint="opp_xhs_pet_2",
        track=MonetizationTrack.SOCIAL_MATRIX,
        title="小红书宠物拟人定制国风肖像接单工坊",
        tagline="买家上传爱宠照片自动微调生成定制插画手机壳与装饰画按单定制",
        platforms=["小红书", "闲鱼", "微信小店"],
    )

    market.sync_opportunities_from_report(
        [feishu_v2, video_ecom_v1, video_ecom_v2, video_novel_distinct, xhs_drygoods, xhs_pet_distinct]
    )

    listing = market.list_marketplace()
    # Expected unique items: 1 micro_saas + 2 video (ecom merged, novel distinct) + 2 social (drygoods vs pet) = 5
    assert listing["total_count"] == 5

    merged_feishu = db.get_marketplace_item("opp_0f180db43a15")
    assert merged_feishu is not None
    assert db.get_marketplace_item("opp_9417dcbb1eba") is None
    assert merged_feishu.stage == MarketStage.L2_FEASIBLE
    assert merged_feishu.report_occurrences == 2
    assert "飞书/Notion 行业自动化监控订阅系统" in merged_feishu.merged_titles
    assert len(merged_feishu.reference_links) == 2
    # Incoming report object fingerprint rewritten to primary so alert_history dedup works
    assert feishu_v2.fingerprint == "opp_0f180db43a15"


@pytest.mark.asyncio
async def test_ac_fd003_002_agent2_inventory_awareness_deanchoring_and_falsified_variant_filter() -> None:
    """AC-FD003-002: Agent 2 prompt removes hardcoded anchors, injects active inventory, and filters falsified variants."""
    assert "飞书/Notion行业自动化监控系统订阅售卖" not in AGENT2_SYSTEM_PROMPT

    fake_llm = _FakeLLMClient(
        {
            "opportunities": [
                {
                    "track": "micro_saas_arbitrage",
                    "matched_fingerprint": "opp_existing_saas",
                    "title": "飞书多维表格招标监控增强版",
                    "tagline": "新增多模态标书附件自动解析能力",
                    "target_platforms": ["飞书多维表格"],
                    "roi_score": 88,
                    "difficulty_score": 4,
                    "automation_rate": 90,
                    "sandbox_params_hint": {"annual_price_yuan": 499, "paid_subscribers": 18},
                    "workflow_steps": [{"step": 1, "stage": "采集", "action": "增量抓取", "automation_mode": "全自动"}],
                    "mvp_48h_plan": ["Day 1 验证", "Day 2 预售"],
                },
                {
                    "track": "social_content_matrix",
                    "matched_fingerprint": "",
                    # Paraphrased variant of a FALSIFIED opportunity!
                    "title": "小红书群控模拟器全自动矩阵霸屏系统",
                    "tagline": "模拟器多开自动发帖导流",
                    "target_platforms": ["小红书"],
                    "roi_score": 92,
                    "difficulty_score": 5,
                    "automation_rate": 95,
                    "workflow_steps": [{"step": 1, "stage": "群控", "action": "批量发帖", "automation_mode": "全自动"}],
                    "mvp_48h_plan": ["测试发帖"],
                },
            ]
        }
    )

    sample_insight = TechInsightItem(
        id="ins_1",
        layer=TechLayer.L3_TOOLCHAIN,
        layer_code="L3",
        layer_name="框架、协议与工具链层",
        grade=OpportunityGrade.S,
        grade_label="S级",
        title="结构化文档抽取",
        summary="低成本抽取长文档",
        breakthrough_point="成本下降80%",
        maturity_score=85,
        cost_trend="持续下降",
        window_period="3个月",
        unlocked_capabilities=["标书自动拆解"],
        opportunity_hint="垂直情报订阅",
    )

    existing_inv = [
        {
            "fingerprint": "opp_existing_saas",
            "track": "micro_saas_arbitrage",
            "stage": "L2_FEASIBLE",
            "title": "飞书多维表格招标情报监控服务",
            "target_platforms": ["飞书多维表格"],
        }
    ]
    falsified_mem = [
        {
            "fingerprint": "opp_dead_xhs_bot",
            "track": "social_content_matrix",
            "title": "小红书群控模拟器自动霸屏发帖矩阵（高危封号）",
            "falsified_reason": "触发设备指纹风控100%秒封号",
        }
    ]

    agent = MonetizationResearchAgent(fake_llm)  # type: ignore[arg-type]
    results = await agent.research(
        [sample_insight],
        [],
        existing_inventory=existing_inv,
        falsified_memory=falsified_mem,
    )

    assert "opp_existing_saas" in fake_llm.captured_user_prompt
    assert "机会市场存量活跃机会账本" in fake_llm.captured_user_prompt
    assert len(results) == 1
    assert results[0].fingerprint == "opp_existing_saas"
    assert results[0].matched_fingerprint == "opp_existing_saas"
    assert results[0].sandbox_params_hint == {"annual_price_yuan": 499, "paid_subscribers": 18}


@pytest.mark.asyncio
async def test_ac_fd003_003_sandbox_params_hint_differentiation_and_safe_coercion() -> None:
    """AC-FD003-003: Opportunity-level sandbox_params_hint customizes unit economics safely while custom_params wins."""
    runner = SandboxExperimentRunner(allow_network=False)

    saas_team = _build_opp(
        fingerprint="opp_saas_team",
        track=MonetizationTrack.MICRO_SAAS,
        title="B端招投标飞书情报团队年费订阅",
        tagline="高客单企业团队订阅",
        platforms=["飞书"],
        sandbox_params_hint={"annual_price_yuan": 599, "paid_subscribers": 20, "monthly_infra_yuan": 120},
    )
    saas_indie = _build_opp(
        fingerprint="opp_saas_indie",
        track=MonetizationTrack.MICRO_SAAS,
        title="独立开发者产品异动轻量订阅周刊",
        tagline="低客单个人订阅",
        platforms=["Notion"],
        sandbox_params_hint={
            "annual_price_yuan": "199",
            "paid_subscribers": "not_a_number",  # Invalid number -> fallback to track default (12)
            "injected_unknown_key": "malicious_value",  # Unknown key -> stripped
        },
    )

    defaults_indie = get_default_params_for_track(MonetizationTrack.MICRO_SAAS, saas_indie)
    assert defaults_indie["annual_price_yuan"] == 199.0
    assert defaults_indie["paid_subscribers"] == 12
    assert "injected_unknown_key" not in defaults_indie

    res_team = await runner.run_probe(saas_team, execution_mode="auto_smoke")
    res_indie = await runner.run_probe(saas_indie, execution_mode="auto_smoke")
    assert res_team.ledger.net_profit_yuan != res_indie.ledger.net_profit_yuan
    assert res_team.ledger.gross_revenue_yuan > res_indie.ledger.gross_revenue_yuan

    # Manual custom_params MUST override sandbox_params_hint
    res_override = await runner.run_probe(
        saas_team,
        custom_params={"annual_price_yuan": 999, "paid_subscribers": 30},
        execution_mode="interactive_debug",
    )
    assert res_override.params["annual_price_yuan"] == 999
    assert res_override.params["paid_subscribers"] == 30


@pytest.mark.asyncio
async def test_ac_fd003_004_idempotent_compact_endpoint_and_live_snapshot_convergence(tmp_path: Path) -> None:
    """AC-FD003-004: POST /api/marketplace/compact merges historical duplicates idempotently and live snapshot is clean."""
    db = Database(db_path=tmp_path / "compact_api.db")
    runner = SandboxExperimentRunner(allow_network=False)
    market = MarketplaceService(db)

    # Simulate legacy DB state by directly saving two historical duplicate MarketplaceOpportunity rows
    opp_a = _build_opp(
        fingerprint="opp_legacy_a",
        track=MonetizationTrack.MICRO_SAAS,
        title="飞书/Notion 行业自动化监控系统订阅（竞品/舆情/招聘/价格监控）",
        tagline="定时抓取竞品数据写入飞书多维表按月订阅",
        platforms=["飞书多维表格", "Notion API"],
        roi_score=85,
    )
    market.sync_opportunities_from_report([opp_a])
    exp_a = await runner.run_probe(opp_a, execution_mode="auto_smoke")
    item_a = market.record_experiment("opp_legacy_a", exp_a, auto_transition=True)
    assert item_a.stage == MarketStage.L2_FEASIBLE

    # Directly insert duplicate unmerged row into SQLite (simulating pre-FD-003 historical state)
    item_b = item_a.model_copy(
        deep=True,
        update={
            "fingerprint": "opp_legacy_b",
            "title": "飞书/Notion 行业自动化监控订阅系统",
            "stage": MarketStage.L0_CANDIDATE,
            "stage_label": "L0 洞察候选池",
            "composite_value_score": 72,
            "report_occurrences": 1,
            "bookmarked": True,
            "user_note": "优先跟进跨境卖家客户",
        },
    )
    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = db
    try:
        with TestClient(main_mod.app) as client:
            db.save_marketplace_item(item_b)
            assert len(db.list_marketplace_items()) == 2

            resp1 = client.post("/api/marketplace/compact")
            assert resp1.status_code == 200
            assert resp1.json()["merged_count"] == 1
            assert resp1.json()["remaining_count"] == 1

            items_after = db.list_marketplace_items()
            assert len(items_after) == 1
            survivor = items_after[0]
            assert survivor.fingerprint == "opp_legacy_a"
            assert survivor.stage == MarketStage.L2_FEASIBLE
            assert survivor.report_occurrences == 2
            assert survivor.bookmarked is True
            assert "优先跟进跨境卖家客户" in survivor.user_note
            assert "飞书/Notion 行业自动化监控订阅系统" in survivor.merged_titles

            # Second call is strictly idempotent
            resp2 = client.post("/api/marketplace/compact")
            assert resp2.status_code == 200
            assert resp2.json()["merged_count"] == 0
            assert resp2.json()["remaining_count"] == 1
    finally:
        main_mod.db = orig_db

    # Verify live exported frontend/data/marketplace.json has zero duplicate Feishu/Notion monitoring entries
    live_market_path = STATIC_DATA_DIR / "marketplace.json"
    assert live_market_path.exists()
    live_payload = json.loads(live_market_path.read_text(encoding="utf-8"))
    feishu_items = [
        it
        for it in live_payload["items"]
        if it["track"] == "micro_saas_arbitrage" and "飞书" in it["title"] and "监控" in it["title"]
    ]
    assert len(feishu_items) == 1
    assert feishu_items[0]["report_occurrences"] >= 2

    # Verify frontend UI contract in frontend/js/app.js
    app_js = (FRONTEND_DIR / "js" / "app.js").read_text(encoding="utf-8")
    assert "跨期印证" in app_js
    assert "merged_titles" in app_js
    assert "sandbox_params_hint" in app_js
