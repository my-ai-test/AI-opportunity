from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient

from backend.database import Database
from backend.ledger.service import RevenueLedgerService
from backend.marketplace.service import MarketplaceService
from backend.models import (
    MONETIZATION_TRACK_META,
    IntelligenceReport,
    MonetizationOpportunity,
    MonetizationTrack,
    OpportunityGrade,
    SourceSignal,
    TechInsightItem,
    TechLayer,
    WorkflowStep,
)
from backend.notifiers.email_renderer import render_markdown_digest, render_report_email_html


REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_opp(fp: str, track: MonetizationTrack, title: str) -> MonetizationOpportunity:
    meta = MONETIZATION_TRACK_META[track.value]
    return MonetizationOpportunity(
        id=f"{fp}_1",
        fingerprint=fp,
        track=track,
        track_name=meta["name"],
        title=title,
        tagline="基于实证探针的超级个体自动化交付专案",
        target_platforms=["GitHub Algora", "小红书", "闲鱼"],
        roi_score=89,
        expected_monthly_revenue="¥10,000 - ¥30,000",
        startup_cost="¥120/月",
        payback_period="5 天",
        gross_margin="90%",
        difficulty_score=4,
        difficulty_level="低门槛快启动",
        automation_rate=88,
        human_checkpoint="交付前人工30秒终审核心指标",
        tech_stack_required=["DeepSeek API", "Python"],
        workflow_steps=[
            WorkflowStep(step=1, stage="获客", action="抓取高意向悬赏与买方痛点帖", automation_mode="全自动"),
            WorkflowStep(step=2, stage="生产", action="调用商用LLM合成样稿并计量成本", automation_mode="全自动"),
            WorkflowStep(step=3, stage="结算", action="人工核验后交付收款并入账飞轮", automation_mode="人工卡点确认"),
        ],
        mvp_48h_plan=["Day 1: 跑出前置样稿", "Day 2: 投递定制破冰提案拿首单"],
        acceptance_and_settlement="按验收清单交付结算",
        risk_warnings=["避免夸大收益承诺"],
    )


def test_ac_fd008_001_double_idempotent_ledger_import_cli_subcommands_and_cloud_workflow(
    tmp_path: Path,
) -> None:
    """AC-FD008-001 (T-FD008-01): POST /api/ledger/import double-idempotency, CLI ledger record/import-json, and record_ledger.yml."""
    static_dir = tmp_path / "static_sync"
    db_path = tmp_path / "sync.db"
    db = Database(db_path=db_path, static_dir=static_dir)
    market = MarketplaceService(db)
    opp = _make_opp("opp_sync_01", MonetizationTrack.MICRO_SAAS, "飞书/Notion竞品动态自动化监控订阅专案")
    market.sync_opportunities_from_report([opp])
    db.export_static_snapshots(static_dir)

    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = db
    try:
        with TestClient(main_mod.app) as client:
            batch_entries = [
                {
                    "entry_id": "led_ext_01",
                    "fingerprint": opp.fingerprint,
                    "entry_type": "revenue",
                    "amount_yuan": 1200.0,
                    "units": 1,
                    "channel": "闲鱼商单",
                    "external_order_id": "ord_ext_01",
                    "note": "首笔包月订阅成交",
                },
                {
                    "entry_id": "led_ext_02",
                    "fingerprint": opp.fingerprint,
                    "entry_type": "cost",
                    "amount_yuan": 35.0,
                    "units": 1,
                    "channel": "DeepSeek API",
                    "external_order_id": "cost_ext_01",
                    "note": "首月推理消耗",
                },
            ]
            first_resp = client.post(
                "/api/ledger/import",
                json={"monthly_target_yuan": 20000.0, "entries": batch_entries},
            )
            assert first_resp.status_code == 200
            first_data = first_resp.json()
            assert first_data["imported_count"] == 2
            assert first_data["skipped_count"] == 0
            assert first_data["summary"]["monthly_target_yuan"] == 20000.0
            assert first_data["summary"]["total_net_profit_yuan"] == 1165.0

            # Second import tests BOTH entry_id dedup AND (fingerprint, external_order_id) dedup + unknown fingerprint skip
            dup_and_invalid_entries = batch_entries + [
                {
                    "entry_id": "led_brand_new_id_same_order",
                    "fingerprint": opp.fingerprint,
                    "entry_type": "revenue",
                    "amount_yuan": 1200.0,
                    "units": 1,
                    "channel": "闲鱼商单",
                    "external_order_id": "ord_ext_01",
                },
                {
                    "entry_id": "led_unknown_fp",
                    "fingerprint": "opp_nonexistent_999",
                    "entry_type": "revenue",
                    "amount_yuan": 999.0,
                },
            ]
            second_resp = client.post("/api/ledger/import", json={"entries": dup_and_invalid_entries})
            assert second_resp.status_code == 200
            second_data = second_resp.json()
            assert second_data["imported_count"] == 0
            assert second_data["skipped_count"] == 4
            assert second_data["summary"]["total_net_profit_yuan"] == 1165.0
    finally:
        main_mod.db = orig_db

    # Verify CLI `python -m backend.cli ledger record` updates DB + static snapshots in a real subprocess
    cli_record = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "ledger",
            "--db-path",
            str(db_path),
            "--static-dir",
            str(static_dir),
            "record",
            "--fingerprint",
            opp.fingerprint,
            "--type",
            "revenue",
            "--amount",
            "2400",
            "--units",
            "2",
            "--channel",
            "小红书商单",
            "--ext-id",
            "ord_cli_02",
            "--note",
            "CLI 云端同步回款",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert cli_record.returncode == 0, cli_record.stderr
    cli_record_out = json.loads(cli_record.stdout.strip())
    assert cli_record_out["ok"] is True
    assert cli_record_out["deduplicated"] is False
    assert cli_record_out["realized_health_status"] == "proven_winner"

    exported_ledger = json.loads((static_dir / "ledger.json").read_text(encoding="utf-8"))
    assert exported_ledger["total_net_profit_yuan"] == 3565.0
    exported_market = json.loads((static_dir / "marketplace.json").read_text(encoding="utf-8"))
    synced_item = next(i for i in exported_market["items"] if i["fingerprint"] == opp.fingerprint)
    assert synced_item["realized_health_status"] == "proven_winner"

    # Re-importing the exported ledger.json via CLI `import-json` must be 100% idempotent
    cli_import = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "ledger",
            "--db-path",
            str(db_path),
            "--static-dir",
            str(static_dir),
            "import-json",
            "--file",
            str(static_dir / "ledger.json"),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert cli_import.returncode == 0, cli_import.stderr
    cli_import_out = json.loads(cli_import.stdout.strip())
    assert cli_import_out["imported_count"] == 0
    assert cli_import_out["skipped_count"] == 3
    assert cli_import_out["total_net_profit_yuan"] == 3565.0

    # Verify GitHub Actions cloud ledger writeback workflow exists and invokes backend.cli ledger
    wf_path = REPO_ROOT / ".github" / "workflows" / "record_ledger.yml"
    assert wf_path.exists()
    wf_content = wf_path.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in wf_content
    assert "import_ledger_json:" in wf_content
    assert "python3 -m backend.cli ledger import-json" in wf_content
    assert "python3 -m backend.cli ledger record" in wf_content
    assert "git add frontend/data/" in wf_content


def test_ac_fd008_002_email_and_markdown_ops_digest_survival_scoreboard_and_payable_leads(
    tmp_path: Path,
) -> None:
    """AC-FD008-002 (T-FD008-02): HTML email, Markdown digest, and email-preview endpoint embed survival scoreboard & payable buyer leads."""
    static_dir = tmp_path / "static_digest"
    db = Database(db_path=tmp_path / "digest.db", static_dir=static_dir)
    market = MarketplaceService(db)
    opp = _make_opp("opp_digest_01", MonetizationTrack.AUTO_DEV, "开源悬赏与自动化连接器交付专案")
    market.sync_opportunities_from_report([opp])

    lead_signal = SourceSignal(
        id="sig_bounty_250",
        source_type="github_bounty",
        source_label="GitHub 开源悬赏单",
        signal_intent="payable_lead",
        estimated_payout="$250",
        monetization_tracks=["auto_dev_delivery"],
        title="[Bounty $250] Build MCP Connector with Deterministic Retry & Unit Tests",
        url="https://github.com/example/mcp-bounty/issues/88",
        summary="Looking for a clean Python MCP connector PR with unit tests; $250 payout on merge.",
        metrics="Open Bounty · 2 comments",
        published_at="2026-12-15",
    )
    insight = TechInsightItem(
        id="ins_01",
        layer=TechLayer.L3_TOOLCHAIN,
        layer_code="L3",
        layer_name="工程工具链与Agent框架",
        grade=OpportunityGrade.S,
        grade_label="S级 · 范式拐点",
        title="标准化 MCP 连接器协议成为中小团队外包刚需",
        summary="企业内部系统接入 Agent 工具链需求激增。",
        breakthrough_point="单连接器交付耗时从 2 天缩短至 45 分钟",
        maturity_score=88,
        cost_trend="Token 成本下降 70%",
        window_period="1-3 个月高红利窗口",
        unlocked_capabilities=["标准化连接器自动生成与单测回归"],
        opportunity_hint="围绕开源悬赏与定制连接器外包构建自动化接单管线",
    )
    report = IntelligenceReport(
        id="rep_20261215_ops",
        generated_at="2026-12-15 08:30:00 (UTC+8)",
        period_type="daily",
        engine_mode="DeepSeek-V3 + Live Signals",
        title="AI 机会雷达 · 实盘经营与买单线索早报",
        executive_summary="今日捕获高确定性开源悬赏单与自动化订阅需求。",
        key_takeaways=["优先跟进 $250 MCP 连接器悬赏单"],
        high_roi_count=1,
        tech_insights=[insight],
        opportunities=[opp],
        raw_signals=[lead_signal],
    )
    db.save_report(report)

    ledger = RevenueLedgerService(db)
    ledger.update_monthly_target(15000.0)
    from backend.models import LedgerEntryCreateRequest

    ledger.record_entry(
        LedgerEntryCreateRequest(
            fingerprint=opp.fingerprint,
            entry_type="revenue",
            amount_yuan=3600.0,
            units=2,
            channel="GitHub Algora",
            external_order_id="algora_01",
        )
    )
    summary = ledger.get_summary()
    assert summary.month_net_profit_yuan == 3600.0

    # 1. Direct HTML email & Markdown digest rendering verification
    html_out = render_report_email_html(
        report,
        app_url="https://my-ai-test.github.io/AI-opportunity/",
        ledger_summary=summary,
        payable_leads=[lead_signal],
    )
    assert "月度实盘生存现金流记分牌" in html_out
    assert "¥3,600.00" in html_out
    assert "¥15,000" in html_out
    assert "24.0%" in html_out
    assert "¥11,400.00" in html_out
    assert "table-layout:fixed;" in html_out
    assert "今日高确定性买单实单线索速递" in html_out
    assert "$250" in html_out
    assert "Build MCP Connector with Deterministic Retry" in html_out

    md_out = render_markdown_digest(
        report,
        app_url="https://my-ai-test.github.io/AI-opportunity/",
        ledger_summary=summary,
        payable_leads=[lead_signal],
    )
    assert "月度实盘生存现金流记分牌" in md_out
    assert "¥3,600.00" in md_out
    assert "¥11,400.00" in md_out
    assert "今日高确定性买单实单线索速递" in md_out
    assert "[$250]" in md_out

    # 2. FastAPI email-preview endpoint integration verification
    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = db
    try:
        with TestClient(main_mod.app) as client:
            preview_resp = client.get("/api/reports/latest/email-preview")
            assert preview_resp.status_code == 200
            assert "月度实盘生存现金流记分牌" in preview_resp.text
            assert "¥3,600.00" in preview_resp.text
            assert "今日高确定性买单实单线索速递" in preview_resp.text
            assert "$250" in preview_resp.text
    finally:
        main_mod.db = orig_db


def test_ac_fd008_003_dual_mode_frontend_lead_crm_tailored_pitch_and_ledger_sync_contracts() -> None:
    """AC-FD008-003 (T-FD008-03): Dual-mode frontend exposes Lead CRM transitions, tailored pitch drawer, and ledger JSON sync controls."""
    index_html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    index_css = (REPO_ROOT / "frontend" / "css" / "index.css").read_text(encoding="utf-8")
    api_js = (REPO_ROOT / "frontend" / "js" / "api.js").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
    sw_js = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")

    for dom_id in (
        "ledger-sync-toolbar",
        "btn-export-ledger-json",
        "btn-import-ledger-json",
        "btn-cloud-sync-ledger",
        "input-import-ledger-file",
    ):
        assert dom_id in index_html, f"Missing #{dom_id} in frontend/index.html"

    for css_cls in (".ledger-sync-grid", ".lead-crm-toolbar", ".lead-crm-select"):
        assert css_cls in index_css, f"Missing {css_cls} in frontend/css/index.css"

    for api_fn in (
        "updateLeadCrmState(",
        "generateLeadPitch(",
        "exportLedgerJsonPayload(",
        "importLedgerJson(",
        "/api/ledger/import",
        "lead_won_",
    ):
        assert api_fn in api_js, f"Missing {api_fn} in frontend/js/api.js"

    for app_fn in (
        "CRM_STATUS_OPTIONS",
        "openTailoredPitchDrawer(",
        "openLeadWonSettlementDrawer(",
        "handleExportLedgerJson(",
        "handleImportLedgerFile(",
        "openCloudLedgerSyncDrawer(",
        "record_ledger.yml",
        "高确定性买单实单线索速递",
    ):
        assert app_fn in app_js, f"Missing {app_fn} in frontend/js/app.js"

    import re

    m_sw = re.search(r"ai-opportunity-radar-v(\d+)", sw_js)
    assert m_sw and int(m_sw.group(1)) >= 8

