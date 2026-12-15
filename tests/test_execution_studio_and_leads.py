from __future__ import annotations

import ast
import io
from pathlib import Path
import subprocess
import sys
import zipfile

from fastapi.testclient import TestClient
import pytest

from backend.collectors.multi_source import (
    enrich_payable_lead_signal,
    extract_payout_hint,
    infer_signal_tracks,
)
from backend.database import Database
from backend.marketplace.service import MarketplaceService
from backend.models import (
    MONETIZATION_TRACK_META,
    MonetizationOpportunity,
    MonetizationTrack,
    SourceSignal,
    WorkflowStep,
)
from backend.sandbox.runner import SandboxExperimentRunner


def _make_opp_for_track(track: MonetizationTrack) -> MonetizationOpportunity:
    meta = MONETIZATION_TRACK_META[track.value]
    fp = f"opp_studio_{track.value[:8]}"
    return MonetizationOpportunity(
        id=f"{fp}_1",
        fingerprint=fp,
        track=track,
        track_name=meta["name"],
        title=f"{meta['short']}可商用自动化投产专案",
        tagline="从需求捕获到成品自动产出与回款结算闭环",
        target_platforms=["小红书", "GitHub", "飞书多维表格", "Shopify"],
        roi_score=87,
        expected_monthly_revenue="¥6,000 - ¥20,000",
        startup_cost="¥200/月",
        payback_period="10 天",
        gross_margin="85%",
        difficulty_score=4,
        difficulty_level="低门槛快启动",
        automation_rate=86,
        human_checkpoint="交付或发布前30秒人工核对关键指标与合规边界",
        tech_stack_required=["DeepSeek API", "Python Automation"],
        workflow_steps=[
            WorkflowStep(step=1, stage="获客", action="捕获实单需求线索", automation_mode="全自动"),
            WorkflowStep(step=2, stage="生产", action="执行成本熔断保护脚本生成交付物", automation_mode="全自动"),
            WorkflowStep(step=3, stage="终审", action="人工卡点确认后交付收款", automation_mode="人工卡点确认"),
        ],
        mvp_48h_plan=["Day 1: 干跑 pipeline_runner.py 生成样稿", "Day 2: 发送5封破冰信拿到首单"],
        acceptance_and_settlement="按客观验收指标确认结算",
        risk_warnings=["严守平台合规与数据边界"],
    )


def test_ac_fd005_001_payable_lead_classification_payout_extraction_and_track_filtering(tmp_path: Path) -> None:
    """AC-FD005-001: Extract monetary payouts, tag payable_lead intent, and filter /api/leads by track."""
    assert extract_payout_hint("[$300 Bounty] Add OAuth2 webhook connector") == "$300"
    assert extract_payout_hint(" Fix parser bug — reward 150 USD via Algora ") == "$150"
    assert extract_payout_hint("紧急外包：飞书价格监控脚本 ¥800") == "¥800"

    tracks = infer_signal_tracks(
        "Ask HN: Lightweight Shopify SEO & security header audit automation?",
        "Need weekly monitoring alerts pushed to Notion",
        "hn_demand",
    )
    assert MonetizationTrack.PROBLEM_DIAGNOSIS.value in tracks
    assert MonetizationTrack.MICRO_SAAS.value in tracks

    raw_bounty = SourceSignal(
        id="b_1",
        source_type="github_bounty",
        source_label="GitHub Bounty",
        title="[$450] Implement MCP Playwright adapter",
        url="https://github.com/example/repo/issues/42",
        summary="Open bounty with unit test acceptance",
    )
    enriched = enrich_payable_lead_signal(raw_bounty)
    assert enriched.signal_intent == "payable_lead"
    assert enriched.estimated_payout == "$450"
    assert MonetizationTrack.AUTO_DEV.value in enriched.monetization_tracks

    db = Database(db_path=tmp_path / "leads_api.db")
    market = MarketplaceService(db)
    market.sync_opportunities_from_report([_make_opp_for_track(MonetizationTrack.AUTO_DEV)])

    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = db
    try:
        with TestClient(main_mod.app) as client:
            all_resp = client.get("/api/leads")
            assert all_resp.status_code == 200
            all_leads = all_resp.json()["leads"]
            assert len(all_leads) >= 2
            assert all(item["signal_intent"] == "payable_lead" for item in all_leads)

            dev_resp = client.get("/api/leads?track=auto_dev_delivery")
            assert dev_resp.status_code == 200
            dev_leads = dev_resp.json()["leads"]
            assert len(dev_leads) >= 1
            assert all("auto_dev_delivery" in item["monetization_tracks"] for item in dev_leads)
    finally:
        main_mod.db = orig_db


@pytest.mark.asyncio
async def test_ac_fd005_002_and_003_turnkey_studio_packages_ast_execution_and_zip_download(tmp_path: Path) -> None:
    """AC-FD005-002 & AC-FD005-003: All 6 tracks build runnable cost-guarded scripts, pricing/outreach docs, and valid ZIPs."""
    db = Database(db_path=tmp_path / "studio_pack.db")
    market = MarketplaceService(db)
    runner = SandboxExperimentRunner(allow_network=False)

    opps = [_make_opp_for_track(t) for t in MonetizationTrack]
    market.sync_opportunities_from_report(opps)
    for opp in opps:
        exp = await runner.run_probe(opp, execution_mode="auto_smoke")
        market.record_experiment(opp.fingerprint, exp, auto_transition=True)

    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = db
    try:
        with TestClient(main_mod.app) as client:
            # 404 boundary check
            missing = client.get("/api/studio/opp_does_not_exist/package")
            assert missing.status_code == 404
            missing_zip = client.get("/api/studio/opp_does_not_exist/download.zip")
            assert missing_zip.status_code == 404

            for opp in opps:
                resp = client.get(f"/api/studio/{opp.fingerprint}/package")
                assert resp.status_code == 200
                pkg = resp.json()
                assert pkg["fingerprint"] == opp.fingerprint
                assert pkg["max_unit_cost_yuan"] >= 0.5
                assert len(pkg["recommended_pricing_tiers"]) == 3
                assert len(pkg["cold_outreach_script"]) > 30

                files_by_path = {f["path"]: f["content"] for f in pkg["files"]}
                assert "README.md" in files_by_path
                assert "pipeline_runner.py" in files_by_path
                assert "storefront_and_outreach.md" in files_by_path
                assert ".env.example" in files_by_path
                assert "SDD/spec.md" in files_by_path

                # Validate pipeline_runner.py Python AST syntax & cost circuit-breaker presence
                runner_code = files_by_path["pipeline_runner.py"]
                ast.parse(runner_code)
                assert "CostCircuitBreaker" in runner_code
                assert "MAX_UNIT_COST_YUAN" in runner_code
                assert "三级梯度定价矩阵" in files_by_path["storefront_and_outreach.md"]

            # Execute one generated pipeline_runner.py in --dry-run mode to prove real standalone execution!
            first_fp = opps[0].fingerprint
            zip_resp = client.get(f"/api/studio/{first_fp}/download.zip")
            assert zip_resp.status_code == 200
            assert zip_resp.headers["content-type"] == "application/zip"

            extract_dir = tmp_path / "extracted_venture"
            with zipfile.ZipFile(io.BytesIO(zip_resp.content), "r") as zf:
                assert zf.testzip() is None
                names = zf.namelist()
                assert any(n.endswith("/pipeline_runner.py") for n in names)
                assert any(n.endswith("/storefront_and_outreach.md") for n in names)
                assert any(n.endswith("/SDD/spec.md") for n in names)
                zf.extractall(extract_dir)

            script_file = next(extract_dir.rglob("pipeline_runner.py"))
            out_dir = extract_dir / "dry_run_out"
            proc = subprocess.run(
                [sys.executable, "-B", str(script_file), "--dry-run", "--input", "首单测试选题", "--output-dir", str(out_dir)],
                capture_output=True,
                text=True,
                check=True,
            )
            assert "[OK] 交付物已生成" in proc.stdout
            assert (out_dir / "deliverable_output.md").exists()
            assert (out_dir / "execution_receipt.json").exists()
    finally:
        main_mod.db = orig_db
