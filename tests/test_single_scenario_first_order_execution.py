from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading
from typing import Any

from fastapi.testclient import TestClient

from backend.collectors.multi_source import (
    enrich_payable_lead_signal,
    extract_payout_hint,
    score_payable_lead,
    select_balanced_raw_signals,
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
from backend.studio.packager import ExecutionStudioService


REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_opp(fp: str, track: MonetizationTrack, title: str) -> MonetizationOpportunity:
    meta = MONETIZATION_TRACK_META[track.value]
    return MonetizationOpportunity(
        id=f"{fp}_1",
        fingerprint=fp,
        track=track,
        track_name=meta["name"],
        title=title,
        tagline="聚焦单场景首单闭环的高确定性自动化交付专案",
        target_platforms=["闲鱼", "小红书", "GitHub Algora", "飞书多维表格"],
        roi_score=89,
        expected_monthly_revenue="¥9,000 - ¥28,000",
        startup_cost="¥100/月",
        payback_period="3 天",
        gross_margin="91%",
        difficulty_score=3,
        difficulty_level="低门槛快启动",
        automation_rate=89,
        human_checkpoint="交付前人工 30 秒核对域名/单号与核心修复代码",
        tech_stack_required=["Python Standard Library", "DeepSeek API"],
        workflow_steps=[
            WorkflowStep(step=1, stage="精筛", action="按可抢度锁定无人认领高预算线索", automation_mode="全自动"),
            WorkflowStep(step=2, stage="交付", action="真机探测产出专属补丁包或3:4视觉套卡", automation_mode="全自动"),
            WorkflowStep(step=3, stage="成交", action="带实测证据破冰并按结算单验收回款", automation_mode="人工卡点确认"),
        ],
        mvp_48h_plan=["Day 1: 真机跑出3份专属前置补丁包", "Day 2: 带实测证据触达拿首单"],
        acceptance_and_settlement="部署补丁复测通过或样卡核验无误后确认结算",
        risk_warnings=["严禁平台违规私域导流词"],
    )


def test_ac_fd009_001_multi_currency_payout_readiness_scoring_and_quota_protected_raw_signals() -> None:
    """AC-FD009-001 (T-FD009-01): Multi-currency payout extraction ($/USDC/¥, rejecting $0), readiness scoring, and anti-truncation."""
    assert extract_payout_hint("Bounty W1-1 (15 USDC): Read-only task board") == "15 USDC"
    assert extract_payout_hint("[BOUNTY $250] Implement MCP retry wrapper") == "$250"
    assert extract_payout_hint("预算 ¥500 急求飞书自动化监控脚本") == "¥500"
    # Micro-challenge $0 / $0.02 must NOT produce misleading "$0"
    assert extract_payout_hint("Audit 402 challenge ($0.02 gas test) $0", "开放悬赏单") == "开放悬赏单"

    prime_bounty = SourceSignal(
        id="bounty_prime",
        source_type="github_bounty",
        source_label="GitHub 实时开源悬赏单",
        title="[BOUNTY $200] Add deterministic retry & unit tests to webhook connector",
        url="https://github.com/acme-ai/connector/issues/42",
        summary="Unassigned $200 bounty via Algora.",
        metrics="$200 · 💬 1",
        signal_intent="payable_lead",
        estimated_payout="$200",
        monetization_tracks=["auto_dev_delivery"],
    )
    score_payable_lead(prime_bounty, assignee_count=0, comment_count=1)

    draft_assigned_bounty = SourceSignal(
        id="bounty_draft",
        source_type="github_bounty",
        source_label="GitHub 实时开源悬赏单",
        title="Bounty (DRAFT, testnet): experimental task",
        url="https://github.com/acme-ai/connector/issues/99",
        summary="Already assigned draft task.",
        metrics="开放悬赏单 · 💬 14",
        signal_intent="payable_lead",
        estimated_payout="开放悬赏单",
        monetization_tracks=["auto_dev_delivery"],
    )
    score_payable_lead(draft_assigned_bounty, assignee_count=1, comment_count=14)

    assert prime_bounty.readiness_score >= 85
    assert prime_bounty.competition_level == "low"
    assert draft_assigned_bounty.readiness_score < 45
    assert draft_assigned_bounty.competition_level == "high"
    assert prime_bounty.readiness_score > draft_assigned_bounty.readiness_score

    # Verify 28 upstream tech_supply papers NEVER truncate payable_lead items out of raw_signals
    supply_papers = [
        SourceSignal(
            id=f"paper_{i}",
            source_type="huggingface",
            source_label="HuggingFace",
            title=f"Paper #{i}",
            url=f"https://huggingface.co/papers/{i}",
            signal_intent="tech_supply",
        )
        for i in range(28)
    ]
    hn_lead = enrich_payable_lead_signal(
        SourceSignal(
            id="hn_lead_1",
            source_type="hn_demand",
            source_label="HN 真实痛点买单求助",
            title="Ask HN: Best lightweight SEO & competitor pricing monitor for Shopify?",
            url="https://news.ycombinator.com/item?id=99901",
            metrics="痛点线索 · ▲ 22 · 💬 2",
            signal_intent="payable_lead",
        )
    )
    packed = select_balanced_raw_signals(
        supply_papers + [draft_assigned_bounty, prime_bounty, hn_lead],
        max_total=24,
        min_payable_leads=8,
    )
    assert len(packed) == 24
    packed_leads = [s for s in packed if s.signal_intent == "payable_lead"]
    assert len(packed_leads) == 3
    assert [s.id for s in packed_leads] == ["bounty_prime", "hn_lead_1", "bounty_draft"]


def test_ac_fd009_002_single_scenario_live_execution_api_and_v3_incremental_webhook_runner(
    tmp_path: Path,
) -> None:
    """AC-FD009-002 (T-FD009-02): Live execution across 4 scenarios + pipeline_runner.py v3 incremental seen_state.json webhook push."""
    received_webhooks: list[dict[str, Any]] = []

    class LocalTargetAndWebhookHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path.startswith("/shop"):
                html_page = (
                    "<html><head><title>Acme Gear Shop</title></head>"
                    "<body><img src='/hero.jpg'><script src='/app.js'></script><h2>Welcome</h2></body></html>"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_page)))
                self.end_headers()
                self.wfile.write(html_page)
                return

            if self.path.startswith("/feed.json"):
                feed_payload = json.dumps(
                    {
                        "items": [
                            {"title": "Competitor X dropped annual plan by 25%", "url": "https://example.com/p1"},
                            {"title": "New enterprise RFP for Notion/Feishu sync", "url": "https://example.com/p2"},
                        ]
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(feed_payload)))
                self.end_headers()
                self.wfile.write(feed_payload)
                return

            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            received_webhooks.append(body)
            resp = b'{"ok":true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)

    server = HTTPServer(("127.0.0.1", 0), LocalTargetAndWebhookHandler)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        db = Database(db_path=tmp_path / "fd009.db", static_dir=tmp_path / "static_fd009")
        market = MarketplaceService(db)
        opp_diag = _make_opp("opp_fd009_diag", MonetizationTrack.PROBLEM_DIAGNOSIS, "独立站SEO与安全头一键体检修复包")
        opp_dev = _make_opp("opp_fd009_dev", MonetizationTrack.AUTO_DEV, "GitHub开源悬赏自动测试与交付专案")
        opp_saas = _make_opp("opp_fd009_saas", MonetizationTrack.MICRO_SAAS, "飞书/Notion行业异动自动化监控订阅")
        opp_xhs = _make_opp("opp_fd009_xhs", MonetizationTrack.SOCIAL_MATRIX, "小红书3:4视觉干货套图与自动发货专案")
        market.sync_opportunities_from_report([opp_diag, opp_dev, opp_saas, opp_xhs])

        # Verify StudioPackage includes settlement_and_delivery.md
        saas_pkg = ExecutionStudioService(db).build_package(opp_saas.fingerprint)
        pkg_paths = {f.path for f in saas_pkg.files}
        assert "settlement_and_delivery.md" in pkg_paths

        from backend import main as main_mod

        orig_db = main_mod.db
        main_mod.db = db
        try:
            with TestClient(main_mod.app) as client:
                # 404 on unknown fingerprint
                not_found = client.post(
                    "/api/studio/opp_missing_404/execute",
                    json={"target_input": "https://example.com"},
                )
                assert not_found.status_code == 404

                # 1) Scenario 1: Website Diagnosis & Remediation Patch Bundle against live local HTTP shop
                shop_url = f"http://127.0.0.1:{port}/shop"
                diag_resp = client.post(
                    f"/api/studio/{opp_diag.fingerprint}/execute",
                    json={"target_input": shop_url},
                )
                assert diag_resp.status_code == 200
                diag_data = diag_resp.json()
                assert diag_data["quality_passed"] is True
                assert "application/ld+json" in diag_data["deliverable_content"]
                assert "Acme Gear Shop" in diag_data["deliverable_content"]
                assert "Strict-Transport-Security" in diag_data["deliverable_content"]
                assert "/llms.txt" in diag_data["deliverable_content"]
                assert f"127.0.0.1:{port}" in diag_data["proof_based_pitch_body"]

                # 2) Scenario 2: GitHub Bounty Claim & Fail-to-Pass Kit
                dev_resp = client.post(
                    f"/api/studio/{opp_dev.fingerprint}/execute",
                    json={"target_input": "https://github.com/algora-io/algora/issues/77"},
                )
                assert dev_resp.status_code == 200
                dev_data = dev_resp.json()
                assert "/attempt #77" in dev_data["deliverable_content"]
                assert "test_issue_77" in dev_data["deliverable_content"]
                assert "/claim #77" in dev_data["deliverable_content"]

                # 3) Scenario 3: Live Feed -> Feishu Bitable / Notion Monitor Sample
                feed_url = f"http://127.0.0.1:{port}/feed.json"
                saas_resp = client.post(
                    f"/api/studio/{opp_saas.fingerprint}/execute",
                    json={"target_input": feed_url},
                )
                assert saas_resp.status_code == 200
                saas_data = saas_resp.json()
                assert "Competitor X dropped annual plan by 25%" in saas_data["deliverable_content"]
                assert '"records"' in saas_data["deliverable_content"]
                assert "Competitor X" in saas_data["proof_based_pitch_body"]

                # 4) Scenario 4: Xiaohongshu 6-Slide 3:4 Visual Magazine HTML Card Deck
                xhs_resp = client.post(
                    f"/api/studio/{opp_xhs.fingerprint}/execute",
                    json={"target_input": "跨境独立站AI选品自动化SOP"},
                )
                assert xhs_resp.status_code == 200
                xhs_data = xhs_resp.json()
                assert xhs_data["artifact_language"] == "html"
                assert xhs_data["artifact_filename"].endswith(".html")
                assert "aspect-ratio: 3 / 4" in xhs_data["deliverable_content"]
                assert xhs_data["deliverable_content"].count('class="xhs-card"') == 6
                assert xhs_data["quality_passed"] is True
        finally:
            main_mod.db = orig_db

        # 5) Subprocess test of exported pipeline_runner.py v3: incremental seen_state.json + --push-webhook idempotency
        runner_script = tmp_path / "pipeline_runner.py"
        runner_code = next(f.content for f in saas_pkg.files if f.path == "pipeline_runner.py")
        runner_script.write_text(runner_code, encoding="utf-8")
        out_dir = tmp_path / "runner_out"
        webhook_url = f"http://127.0.0.1:{port}/webhook"
        feed_url = f"http://127.0.0.1:{port}/feed.json"

        first_run = subprocess.run(
            [
                sys.executable,
                "-B",
                str(runner_script),
                "--input",
                feed_url,
                "--output-dir",
                str(out_dir),
                "--push-webhook",
                webhook_url,
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert first_run.returncode == 0, first_run.stderr
        receipt_1 = json.loads((out_dir / "execution_receipt.json").read_text(encoding="utf-8"))
        assert receipt_1["new_delta_count"] == 2
        assert receipt_1["webhook_pushed"] is True
        assert len(received_webhooks) == 1
        assert received_webhooks[0]["new_delta_count"] == 2

        # Second cron run on identical feed must detect 0 new items via seen_state.json and NOT spam webhook
        second_run = subprocess.run(
            [
                sys.executable,
                "-B",
                str(runner_script),
                "--input",
                feed_url,
                "--output-dir",
                str(out_dir),
                "--push-webhook",
                webhook_url,
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert second_run.returncode == 0, second_run.stderr
        receipt_2 = json.loads((out_dir / "execution_receipt.json").read_text(encoding="utf-8"))
        assert receipt_2["new_delta_count"] == 0
        assert receipt_2["webhook_pushed"] is False
        assert len(received_webhooks) == 1
    finally:
        server.shutdown()


def test_ac_fd009_003_dual_mode_frontend_first_order_workbench_and_readiness_ui_contracts() -> None:
    """AC-FD009-003 (T-FD009-03): Dual-mode frontend exposes First-Order Live Delivery Workbench, readiness badges, and v9 SW cache."""
    index_html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    index_css = (REPO_ROOT / "frontend" / "css" / "index.css").read_text(encoding="utf-8")
    api_js = (REPO_ROOT / "frontend" / "js" / "api.js").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
    sw_js = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")

    for dom_id in (
        "studio-live-exec-panel",
        "studio-exec-input",
        "btn-run-studio-exec",
        "studio-exec-result-box",
        "btn-download-exec-artifact",
        "btn-copy-proof-pitch",
    ):
        assert dom_id in index_html, f"Missing #{dom_id} in frontend/index.html"

    for css_cls in (".exec-evidence-box", ".live-exec-actions", ".lead-win-hint"):
        assert css_cls in index_css, f"Missing {css_cls} in frontend/css/index.css"

    for api_contract in (
        "executeStudioScenario(",
        "/execute",
        "buildClientLiveExecution(",
        "settlement_and_delivery.md",
        "readiness_score",
    ):
        assert api_contract in api_js, f"Missing {api_contract} in frontend/js/api.js"

    for app_contract in (
        "handleRunStudioLiveExec(",
        "handleDownloadLiveExecArtifact(",
        "handleCopyProofPitch(",
        "data-lead-fill-idx",
        "可抢度",
    ):
        assert app_contract in app_js, f"Missing {app_contract} in frontend/js/app.js"

    import re

    m_sw = re.search(r"ai-opportunity-radar-v(\d+)", sw_js)
    assert m_sw and int(m_sw.group(1)) >= 9

