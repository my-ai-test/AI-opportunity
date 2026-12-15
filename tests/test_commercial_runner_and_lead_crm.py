from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from typing import Any

from fastapi.testclient import TestClient

from backend.database import Database
from backend.ledger.service import RevenueLedgerService
from backend.marketplace.service import MarketplaceService
from backend.models import (
    MONETIZATION_TRACK_META,
    MonetizationOpportunity,
    MonetizationTrack,
    WorkflowStep,
)
from backend.studio.packager import ExecutionStudioService


def _make_opp(fp: str, track: MonetizationTrack, title: str) -> MonetizationOpportunity:
    meta = MONETIZATION_TRACK_META[track.value]
    return MonetizationOpportunity(
        id=f"{fp}_1",
        fingerprint=fp,
        track=track,
        track_name=meta["name"],
        title=title,
        tagline="基于自动化验证探针的高确定性商业交付专案",
        target_platforms=["GitHub Algora", "小红书", "闲鱼", "Shopify"],
        roi_score=88,
        expected_monthly_revenue="¥9,000 - ¥28,000",
        startup_cost="¥150/月",
        payback_period="7 天",
        gross_margin="88%",
        difficulty_score=4,
        difficulty_level="低门槛快启动",
        automation_rate=87,
        human_checkpoint="交付前30秒人工核对核心指标与验收清单",
        tech_stack_required=["DeepSeek API", "Python Standard Library"],
        workflow_steps=[
            WorkflowStep(step=1, stage="获客", action="锁定高意向买单线索", automation_mode="全自动"),
            WorkflowStep(step=2, stage="生产", action="真机LLM合成交付物并计量Token熔断", automation_mode="全自动"),
            WorkflowStep(step=3, stage="验收", action="人工终审并交付结算", automation_mode="人工卡点确认"),
        ],
        mvp_48h_plan=["Day 1: 干跑样稿", "Day 2: 定制破冰提案拿首单"],
        acceptance_and_settlement="按客观验收清单结算回款",
        risk_warnings=["严禁违规私域硬导流"],
    )


def test_ac_fd007_001_commercial_llm_runner_real_token_metering_circuit_breaker_and_signed_webhook(
    tmp_path: Path,
) -> None:
    """AC-FD007-001 (T-FD007-01): Exported pipeline_runner.py calls /chat/completions, meters tokens, enforces breaker, and posts signed idempotent webhook."""
    db = Database(db_path=tmp_path / "runner_v2.db", static_dir=tmp_path / "static_v2")
    market = MarketplaceService(db)
    opp = _make_opp("opp_llm_runner01", MonetizationTrack.SOCIAL_MATRIX, "小红书垂直AI提效SOP卡片商品包")
    market.sync_opportunities_from_report([opp])

    pkg = ExecutionStudioService(db).build_package(opp.fingerprint)
    files_by_path = {f.path: f.content for f in pkg.files}
    script_path = tmp_path / "pipeline_runner.py"
    script_path.write_text(files_by_path["pipeline_runner.py"], encoding="utf-8")

    # Start local mock HTTP server serving both /v1/chat/completions and /api/ledger/webhook
    recorded_llm_requests: list[dict[str, Any]] = []
    recorded_webhooks: list[dict[str, Any]] = []

    class MockCommercialHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length).decode("utf-8")
            body = json.loads(raw_body)
            if self.path == "/v1/chat/completions":
                recorded_llm_requests.append(
                    {
                        "auth": self.headers.get("Authorization"),
                        "body": body,
                    }
                )
                resp_payload = {
                    "id": "chatcmpl_mock_01",
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": "# 客户专属交付成品：飞书多维表8页视觉卡片完整文案\n\n- P1 封面：3步告别手抄报表\n- P8 商品卡自动发货",
                            },
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 1000,
                        "completion_tokens": 2000,
                        "total_tokens": 3000,
                    },
                }
                encoded = json.dumps(resp_payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)
                return

            if self.path == "/api/ledger/webhook":
                recorded_webhooks.append(
                    {
                        "secret": self.headers.get("X-Webhook-Secret"),
                        "body": body,
                    }
                )
                encoded = b'{"ok": true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)
                return

            self.send_response(404)
            self.end_headers()

    server = HTTPServer(("127.0.0.1", 0), MockCommercialHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        env = {
            **os.environ,
            "LLM_API_KEY": "sk-live-test-key",
            "LLM_BASE_URL": f"http://127.0.0.1:{port}/v1",
            "LLM_MODEL": "deepseek-chat",
            "LLM_INPUT_PRICE_PER_1M_YUAN": "2.0",
            "LLM_OUTPUT_PRICE_PER_1M_YUAN": "8.0",
            "RADAR_LEDGER_WEBHOOK_URL": f"http://127.0.0.1:{port}/api/ledger/webhook",
            "RADAR_LEDGER_WEBHOOK_SECRET": "wh_sec_9988",
        }
        out_dir = tmp_path / "live_out"
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(script_path),
                "--input",
                "跨境电商财务对账多维表模板",
                "--output-dir",
                str(out_dir),
                "--report-ledger",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "LLM真机调用: True" in proc.stdout
        assert len(recorded_llm_requests) == 1
        assert recorded_llm_requests[0]["auth"] == "Bearer sk-live-test-key"

        deliverable_text = (out_dir / "deliverable_output.md").read_text(encoding="utf-8")
        assert "客户专属交付成品：飞书多维表8页视觉卡片完整文案" in deliverable_text

        receipt = json.loads((out_dir / "execution_receipt.json").read_text(encoding="utf-8"))
        assert receipt["llm_invoked"] is True
        assert receipt["prompt_tokens"] == 1000
        assert receipt["completion_tokens"] == 2000
        # 1000/1M * 2.0 + 2000/1M * 8.0 = 0.002 + 0.016 = 0.018 yuan
        assert receipt["spent_cost_yuan"] == 0.018

        assert len(recorded_webhooks) == 1
        assert recorded_webhooks[0]["secret"] == "wh_sec_9988"
        wh_body = recorded_webhooks[0]["body"]
        assert wh_body["fingerprint"] == opp.fingerprint
        assert wh_body["entry_type"] == "cost"
        assert wh_body["external_order_id"] == receipt["run_id"]

        # Verify CostCircuitBreaker aborts immediately when token cost exceeds --max-cost ceiling
        fail_proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(script_path),
                "--input",
                "超预算压测任务",
                "--output-dir",
                str(tmp_path / "fail_out"),
                "--max-cost",
                "0.005",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert fail_proc.returncode != 0
        assert "COST CIRCUIT BREAKER" in (fail_proc.stderr + fail_proc.stdout)
    finally:
        server.shutdown()


def test_ac_fd007_002_and_003_lead_crm_lifecycle_auto_won_ledger_sync_and_tailored_pitch(
    tmp_path: Path,
) -> None:
    """AC-FD007-002 & AC-FD007-003 (T-FD007-02, T-FD007-03): Lead CRM transitions, idempotent won->ledger revenue, static recovery, and tailored pitch."""
    static_dir = tmp_path / "static_crm"
    db = Database(db_path=tmp_path / "crm.db", static_dir=static_dir)
    market = MarketplaceService(db)
    opp = _make_opp("opp_dev_crm01", MonetizationTrack.AUTO_DEV, "GitHub & Algora 标准化连接器悬赏自动交付")
    market.sync_opportunities_from_report([opp])

    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = db
    try:
        with TestClient(main_mod.app) as client:
            leads_resp = client.get("/api/leads?track=auto_dev_delivery")
            assert leads_resp.status_code == 200
            leads = leads_resp.json()["leads"]
            assert len(leads) >= 1
            target_lead = leads[0]
            lead_id = target_lead["id"]
            assert target_lead["crm_status"] == "new"

            # 1. Generate tailored pitch for this specific lead + opportunity (AC-FD007-003)
            missing_pitch = client.post(
                "/api/leads/pitch",
                json={"fingerprint": "opp_unknown_404", "lead_id": lead_id},
            )
            assert missing_pitch.status_code == 404

            pitch_resp = client.post(
                "/api/leads/pitch",
                json={"fingerprint": opp.fingerprint, "lead_id": lead_id},
            )
            assert pitch_resp.status_code == 200
            pitch = pitch_resp.json()
            assert pitch["lead_id"] == lead_id
            assert pitch["fingerprint"] == opp.fingerprint
            assert len(pitch["subject_line"]) > 10
            assert target_lead["title"][:18] in pitch["pitch_body"]
            assert not any(bad in pitch["pitch_body"] for bad in ("加微信", "稳赚不赔", "日入过万"))

            # 2. Unknown linked_fingerprint on state update returns 404
            bad_state = client.patch(
                f"/api/leads/{lead_id}/state",
                json={"crm_status": "contacted", "linked_fingerprint": "opp_unknown_404"},
            )
            assert bad_state.status_code == 404

            # 3. Transition new -> contacted -> won (¥1,800) and verify idempotent revenue ledger entry (AC-FD007-002)
            contacted_resp = client.patch(
                f"/api/leads/{lead_id}/state",
                json={
                    "crm_status": "contacted",
                    "linked_fingerprint": opp.fingerprint,
                    "follow_up_note": "已提交带 Fail-to-Pass 单测的破冰 PR",
                },
            )
            assert contacted_resp.status_code == 200
            assert contacted_resp.json()["ledger_recorded"] is False

            won_first = client.patch(
                f"/api/leads/{lead_id}/state",
                json={
                    "crm_status": "won",
                    "linked_fingerprint": opp.fingerprint,
                    "deal_amount_yuan": 1800.0,
                    "follow_up_note": "PR 已合并，$250 赏金到账",
                },
            )
            assert won_first.status_code == 200
            assert won_first.json()["ledger_recorded"] is True
            assert won_first.json()["deduplicated"] is False
            assert won_first.json()["summary"]["total_revenue_yuan"] == 1800.0

            # Duplicate won patch on same lead_id must NOT double-count revenue!
            won_second = client.patch(
                f"/api/leads/{lead_id}/state",
                json={
                    "crm_status": "won",
                    "linked_fingerprint": opp.fingerprint,
                    "deal_amount_yuan": 1800.0,
                },
            )
            assert won_second.status_code == 200
            assert won_second.json()["ledger_recorded"] is False
            assert won_second.json()["deduplicated"] is True
            assert won_second.json()["summary"]["total_revenue_yuan"] == 1800.0

            # Verify GET /api/leads reflects persisted won status and opportunity promoted to proven_winner
            refreshed_leads = client.get("/api/leads?track=auto_dev_delivery").json()["leads"]
            matched = next(item for item in refreshed_leads if item["id"] == lead_id)
            assert matched["crm_status"] == "won"
            assert matched["deal_amount_yuan"] == 1800.0

            updated_opp = db.get_marketplace_item(opp.fingerprint)
            assert updated_opp is not None
            assert updated_opp.realized_health_status == "proven_winner"
            assert (static_dir / "leads_crm.json").exists()

            # Verify ephemeral CI restore preserves lead CRM states
            restored_db = Database(db_path=tmp_path / "restored_crm.db", static_dir=static_dir)
            restored_db.sync_from_static_dir(static_dir)
            restored_state = restored_db.get_lead_state(lead_id)
            assert restored_state is not None
            assert restored_state.crm_status == "won"
            assert RevenueLedgerService(restored_db).get_summary().total_revenue_yuan == 1800.0
    finally:
        main_mod.db = orig_db
