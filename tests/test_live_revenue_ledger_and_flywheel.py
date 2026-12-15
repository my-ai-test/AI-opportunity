from __future__ import annotations

import io
from pathlib import Path
import subprocess
import zipfile

from fastapi.testclient import TestClient
import pytest

from backend.agents.monetization_agent import MonetizationResearchAgent
from backend.config import FRONTEND_DIR
from backend.database import Database
from backend.ledger.service import RevenueLedgerService
from backend.marketplace.service import MarketplaceService
from backend.models import (
    LedgerEntryCreateRequest,
    MONETIZATION_TRACK_META,
    MonetizationOpportunity,
    MonetizationTrack,
    WorkflowStep,
)
from backend.sandbox.runner import SandboxExperimentRunner


def _make_opp(fp: str, track: MonetizationTrack, title: str, roi: int = 85) -> MonetizationOpportunity:
    meta = MONETIZATION_TRACK_META[track.value]
    return MonetizationOpportunity(
        id=f"{fp}_1",
        fingerprint=fp,
        track=track,
        track_name=meta["name"],
        title=title,
        tagline="独立超级个体自动化交付与实盘回款专案",
        target_platforms=["闲鱼", "小红书", "GitHub Algora", "飞书多维表格"],
        roi_score=roi,
        expected_monthly_revenue="¥8,000 - ¥25,000",
        startup_cost="¥150/月",
        payback_period="7 天",
        gross_margin="88%",
        difficulty_score=4,
        difficulty_level="低门槛快启动",
        automation_rate=86,
        human_checkpoint="交付前30秒人工复核验收清单",
        tech_stack_required=["DeepSeek API", "Python Automation"],
        workflow_steps=[
            WorkflowStep(step=1, stage="获客", action="捕获实单悬赏与买方痛点线索", automation_mode="全自动"),
            WorkflowStep(step=2, stage="交付", action="运行成本硬熔断脚本生成成品", automation_mode="全自动"),
            WorkflowStep(step=3, stage="结算", action="人工确认交付并回传实盘账本", automation_mode="人工卡点确认"),
        ],
        mvp_48h_plan=["Day 1: 跑通投产脚本", "Day 2: 私信触达3个买单线索完成首单"],
        acceptance_and_settlement="验收通过结算回款",
        risk_warnings=["严控单单算力预算上限"],
    )


def test_ac_fd006_001_live_ledger_accounting_survival_target_and_404_boundary(tmp_path: Path) -> None:
    """AC-FD006-001 (T-FD006-01): Live revenue/cost entries, monthly survival target % calculation, and 404 on unknown fp."""
    static_dir = tmp_path / "static_data"
    db = Database(db_path=tmp_path / "ledger_api.db", static_dir=static_dir)
    market = MarketplaceService(db)
    opp_a = _make_opp("opp_winner_01", MonetizationTrack.MICRO_SAAS, "跨境选品异动飞书多维表格年费订阅")
    market.sync_opportunities_from_report([opp_a])

    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = db
    try:
        with TestClient(main_mod.app) as client:
            # 1. Unknown fingerprint returns HTTP 404
            not_found = client.post(
                "/api/ledger/entries",
                json={
                    "fingerprint": "opp_non_existent",
                    "entry_type": "revenue",
                    "amount_yuan": 199.0,
                    "units": 1,
                },
            )
            assert not_found.status_code == 404

            # 2. Update monthly survival net profit target to ¥10,000
            target_resp = client.put("/api/ledger/target", json={"monthly_target_yuan": 10000.0})
            assert target_resp.status_code == 200
            assert target_resp.json()["monthly_target_yuan"] == 10000.0

            # 3. Record ¥2,600 revenue (2 orders) and ¥100 compute cost -> net profit ¥2,500 (25.0% of ¥10,000)
            rev_resp = client.post(
                "/api/ledger/entries",
                json={
                    "fingerprint": opp_a.fingerprint,
                    "entry_type": "revenue",
                    "amount_yuan": 2600.0,
                    "units": 2,
                    "channel": "闲鱼+小红书商单",
                    "note": "首批2个年费订阅客户到账",
                },
            )
            assert rev_resp.status_code == 200
            assert rev_resp.json()["deduplicated"] is False

            cost_resp = client.post(
                "/api/ledger/entries",
                json={
                    "fingerprint": opp_a.fingerprint,
                    "entry_type": "cost",
                    "amount_yuan": 100.0,
                    "units": 1,
                    "channel": "DeepSeek API + 轻量云",
                },
            )
            assert cost_resp.status_code == 200
            updated_opp = cost_resp.json()["opportunity"]
            assert updated_opp["realized_revenue_yuan"] == 2600.0
            assert updated_opp["realized_cost_yuan"] == 100.0
            assert updated_opp["realized_net_profit_yuan"] == 2500.0
            assert updated_opp["realized_order_count"] == 2
            assert updated_opp["realized_health_status"] == "proven_winner"

            summary_resp = client.get("/api/ledger/summary")
            assert summary_resp.status_code == 200
            summary = summary_resp.json()
            assert summary["month_net_profit_yuan"] == 2500.0
            assert summary["total_net_profit_yuan"] == 2500.0
            assert summary["target_progress_pct"] == 25.0
            assert summary["proven_winner_count"] == 1
            assert (static_dir / "ledger.json").exists()
    finally:
        main_mod.db = orig_db


def test_ac_fd006_002_webhook_idempotency_and_secret_authentication(tmp_path: Path) -> None:
    """AC-FD006-002 (T-FD006-02): Webhook deduplicates external_order_id and enforces X-Webhook-Secret when configured."""
    static_dir = tmp_path / "static_wh"
    db = Database(db_path=tmp_path / "webhook.db", static_dir=static_dir)
    market = MarketplaceService(db)
    opp = _make_opp("opp_bounty_wh", MonetizationTrack.AUTO_DEV, "Algora MCP 连接器开源悬赏自动交付")
    market.sync_opportunities_from_report([opp])

    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = db
    try:
        with TestClient(main_mod.app) as client:
            payload = {
                "fingerprint": opp.fingerprint,
                "entry_type": "revenue",
                "amount_yuan": 1080.0,
                "units": 1,
                "channel": "Algora Webhook",
                "external_order_id": "algora_tx_9001",
                "note": "$150 PR merged bounty payout",
            }
            first = client.post("/api/ledger/webhook", json=payload)
            assert first.status_code == 200
            assert first.json()["deduplicated"] is False
            assert first.json()["summary"]["total_revenue_yuan"] == 1080.0

            # Duplicate replay with identical external_order_id must NOT double-count revenue
            second = client.post("/api/ledger/webhook", json=payload)
            assert second.status_code == 200
            assert second.json()["deduplicated"] is True
            assert second.json()["entry"]["entry_id"] == first.json()["entry"]["entry_id"]
            assert second.json()["summary"]["total_revenue_yuan"] == 1080.0

            # Configure LEDGER_WEBHOOK_SECRET and verify 401 rejection on missing/invalid header
            db.update_settings({"ledger_webhook_secret": "s3cr3t_radar_token"})
            unauth_missing = client.post("/api/ledger/webhook", json=payload)
            assert unauth_missing.status_code == 401

            unauth_wrong = client.post(
                "/api/ledger/webhook",
                json=payload,
                headers={"X-Webhook-Secret": "wrong_secret"},
            )
            assert unauth_wrong.status_code == 401

            auth_ok = client.post(
                "/api/ledger/webhook",
                json={**payload, "external_order_id": "algora_tx_9002", "amount_yuan": 720.0},
                headers={"X-Webhook-Secret": "s3cr3t_radar_token"},
            )
            assert auth_ok.status_code == 200
            assert auth_ok.json()["deduplicated"] is False
            assert auth_ok.json()["summary"]["total_revenue_yuan"] == 1800.0
    finally:
        main_mod.db = orig_db


@pytest.mark.asyncio
async def test_ac_fd006_003_empirical_flywheel_score_adjustment_agent2_feedback_and_static_recovery(
    tmp_path: Path,
) -> None:
    """AC-FD006-003 (T-FD006-03): proven_winner (+4) & stop_loss_warning (-8) adjust scores, feed Agent 2, and survive static export/import."""
    static_dir = tmp_path / "static_flywheel"
    db = Database(db_path=tmp_path / "flywheel.db", static_dir=static_dir)
    market = MarketplaceService(db)
    runner = SandboxExperimentRunner(allow_network=False)

    opp_win = _make_opp("opp_fly_win", MonetizationTrack.PROBLEM_DIAGNOSIS, "Shopify 独立站安全头与 Schema 自动体检修复包")
    opp_loss = _make_opp("opp_fly_loss", MonetizationTrack.VIDEO_GEN, "高算力泛娱乐长视频无人直播切片")
    market.sync_opportunities_from_report([opp_win, opp_loss])

    for o in (opp_win, opp_loss):
        exp = await runner.run_probe(o, execution_mode="auto_smoke")
        market.record_experiment(o.fingerprint, exp, auto_transition=True)

    win_before = db.get_marketplace_item(opp_win.fingerprint)
    loss_before = db.get_marketplace_item(opp_loss.fingerprint)
    assert win_before is not None and loss_before is not None

    ledger = RevenueLedgerService(db)
    # Opportunity A earns real net profit -> proven_winner (+4 composite score bonus)
    _, _, win_after = ledger.record_entry(
        LedgerEntryCreateRequest(
            fingerprint=opp_win.fingerprint,
            entry_type="revenue",
            amount_yuan=798.0,
            units=2,
            channel="Upwork/独立站直客",
        )
    )
    assert win_after.realized_health_status == "proven_winner"
    assert win_after.composite_value_score >= win_before.composite_value_score + 3

    # Opportunity B logs 5 execution attempts and ¥120 compute cost with ¥0 revenue -> stop_loss_warning (-8 penalty)
    ledger.record_entry(
        LedgerEntryCreateRequest(
            fingerprint=opp_loss.fingerprint,
            entry_type="attempt",
            units=5,
            channel="短视频矩阵试投",
        )
    )
    _, _, loss_after = ledger.record_entry(
        LedgerEntryCreateRequest(
            fingerprint=opp_loss.fingerprint,
            entry_type="cost",
            amount_yuan=120.0,
            units=1,
            channel="多模态渲染 API",
        )
    )
    assert loss_after.realized_health_status == "stop_loss_warning"
    assert loss_after.composite_value_score <= loss_before.composite_value_score - 7

    winners_mem = market.get_proven_winners_memory()
    stoploss_mem = market.get_stoploss_warnings_memory()
    assert any(w["fingerprint"] == opp_win.fingerprint for w in winners_mem)
    assert any(s["fingerprint"] == opp_loss.fingerprint for s in stoploss_mem)

    # Verify Agent 2 prompt receives both proven_winners and stoploss_warnings blocks
    captured_prompts: list[str] = []

    class DummyLLMStub:
        is_configured = True

        async def complete_json(self, system_prompt: str, user_prompt: str) -> dict:
            captured_prompts.append(user_prompt)
            return {"opportunities": []}

    agent2 = MonetizationResearchAgent(llm=DummyLLMStub())  # type: ignore[arg-type]
    await agent2.research(
        insights=[],
        signals=[],
        proven_winners=winners_mem,
        stoploss_warnings=stoploss_mem,
    )
    assert len(captured_prompts) == 1
    assert "实盘已验证盈利赢家" in captured_prompts[0]
    assert opp_win.title in captured_prompts[0]
    assert "实盘止损熔断预警" in captured_prompts[0]
    assert opp_loss.title in captured_prompts[0]

    # Export static snapshots and restore into a brand-new ephemeral SQLite DB (simulating GitHub Actions runner)
    db.export_static_snapshots(static_dir)
    assert (static_dir / "ledger.json").exists()

    ephemeral_db = Database(db_path=tmp_path / "ephemeral_ci.db", static_dir=static_dir)
    ephemeral_db.sync_from_static_dir(static_dir)
    restored_summary = RevenueLedgerService(ephemeral_db).get_summary()
    assert restored_summary.total_revenue_yuan == 798.0
    assert restored_summary.total_cost_yuan == 120.0
    assert restored_summary.proven_winner_count == 1
    assert restored_summary.stop_loss_warning_count == 1


def test_ac_fd006_004_dual_mode_frontend_survival_dashboard_studio_and_client_zip_integrity(
    tmp_path: Path,
) -> None:
    """AC-FD006-004 (T-FD006-04): Verify dual-mode UI DOM contracts and validate pure-JS buildClientZipBlob PKZIP output."""
    html_text = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    css_text = (FRONTEND_DIR / "css" / "index.css").read_text(encoding="utf-8")
    api_js_path = FRONTEND_DIR / "js" / "api.js"
    api_js_text = api_js_path.read_text(encoding="utf-8")
    app_js_text = (FRONTEND_DIR / "js" / "app.js").read_text(encoding="utf-8")

    # Overview Survival Strip + Tab 4 Dual-Mode Studio & Live Ledger contracts
    assert 'id="survival-flywheel-strip"' in html_text
    assert 'id="btn-mode-sandbox"' in html_text
    assert 'id="btn-mode-studio"' in html_text
    assert 'id="subpanel-execution-studio"' in html_text
    assert 'id="btn-download-studio-zip"' in html_text
    assert 'id="form-live-ledger"' in html_text
    assert ".survival-strip" in css_text
    assert ".mode-switch-grid" in css_text
    assert "buildClientZipBlob" in api_js_text
    assert "addLedgerEntry" in api_js_text
    assert "renderStudioSubpanel" in app_js_text

    # Execute buildClientZipBlob in Node.js and verify the resulting ZIP bytes with Python's zipfile.ZipFile!
    zip_out = tmp_path / "client_static_test.zip"
    node_script = f"""
import fs from 'node:fs';
import {{ buildClientZipBlob }} from {api_js_path.as_uri()!r};

const blob = buildClientZipBlob('ai-venture-demo', [
  {{ path: 'pipeline_runner.py', content: 'print("hello venture")\\n' }},
  {{ path: 'storefront_and_outreach.md', content: '# 三层阶梯定价与破冰话术\\n- ¥99 标准款\\n' }},
]);
const buf = Buffer.from(await blob.arrayBuffer());
fs.writeFileSync({str(zip_out)!r}, buf);
"""
    subprocess.run(["node", "--input-type=module", "-e", node_script], check=True)
    assert zip_out.exists()
    with zipfile.ZipFile(io.BytesIO(zip_out.read_bytes()), "r") as zf:
        assert zf.testzip() is None
        names = zf.namelist()
        assert "ai-venture-demo/pipeline_runner.py" in names
        assert "ai-venture-demo/storefront_and_outreach.md" in names
        md_body = zf.read("ai-venture-demo/storefront_and_outreach.md").decode("utf-8")
        assert "¥99 标准款" in md_body
