from __future__ import annotations

import ast
import json
from pathlib import Path
import shutil
import subprocess
import sys

from fastapi.testclient import TestClient

from backend.agents.monetization_agent import AGENT2_SYSTEM_PROMPT, MonetizationResearchAgent
from backend.database import Database
from backend.journey.service import (
    FEISHU_BITABLE_STANDARD_FIELDS,
    FeedbackOptimizationService,
    build_end_to_end_user_journey,
    is_user_journey_complete,
)
import backend.main as main_mod
from backend.marketplace.service import generate_opensdd_feature_spec
from backend.models import MarketStage, MonetizationTrack
from backend.studio.packager import ExecutionStudioService


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_ac_fd011_001_seven_stage_e2e_user_journey_and_platform_specifics(tmp_path: Path) -> None:
    """
    AC-FD011-001:
    - Authoritative `SDD/01-specs/USER_JOURNEY_SPEC.md` exists with Role x Activity matrix and
      5 A/B/C/D multi-role Mermaid `sequenceDiagram` journeys.
    - All 6 tracks and platform profiles (Feishu/Notion Bitable, Xiaohongshu/Xianyu, GitHub/Algora,
      TikTok Video, Website Diagnosis, PartnerStack/Zhihu QA) produce complete 7-stage `EndToEndUserJourney`
      with differentiated registration, KYC/cold-start bypass, target workspace provisioning, T+N payout timing,
      delivery acceptance, feedback collection, and continuous optimization loop.
    - Agent 2 prompt requires `user_journey`, auto-completes missing LLM journey fields, and injects
      customer feedback optimization memory; `generate_opensdd_feature_spec` embeds the 7-stage user journey.
    """
    uj_spec = (REPO_ROOT / "SDD" / "01-specs" / "USER_JOURNEY_SPEC.md").read_text(encoding="utf-8")
    assert uj_spec.count("sequenceDiagram") >= 5
    for uj_id in ("UJ-ONB-01-A", "UJ-ONB-02-B", "UJ-DLV-01-A", "UJ-DLV-02-C", "UJ-FBK-01-D"):
        assert uj_id in uj_spec

    db = Database(db_path=tmp_path / "fd011_uj.sqlite3", static_dir=REPO_ROOT / "frontend" / "data")
    db.sync_from_static_dir(REPO_ROOT / "frontend" / "data")
    items = db.list_marketplace_items()
    assert len(items) >= 15

    # Every marketplace opportunity must carry a complete 7-stage user journey
    for it in items:
        assert it.user_journey is not None, f"{it.fingerprint} missing user_journey"
        assert is_user_journey_complete(it.user_journey), f"{it.fingerprint} user_journey incomplete"
        assert [s.phase_no for s in it.user_journey.stages] == [1, 2, 3, 4, 5, 6, 7]

    # Verify Feishu/Notion flagship `opp_0f180db43a15` specifically covers user's 6 dimensions
    feishu_opp = db.get_marketplace_item("opp_0f180db43a15")
    assert feishu_opp is not None and feishu_opp.user_journey is not None
    f_uj = feishu_opp.user_journey
    assert "飞书" in f_uj.account_and_registration and "open.feishu.cn" in f_uj.account_and_registration
    assert "bitable:app" in f_uj.kyc_and_certification and "无需营业执照" in f_uj.kyc_and_certification
    assert "多维表格" in f_uj.workspace_and_asset_provisioning and "table_id" in f_uj.workspace_and_asset_provisioning
    assert "T+0" in f_uj.payment_and_settlement and ("T+3" in f_uj.payment_and_settlement or "T+7" in f_uj.payment_and_settlement)
    assert "客户反馈标记" in f_uj.feedback_collection_mechanism or "Feedback" in f_uj.feedback_collection_mechanism
    assert "续订" in f_uj.iteration_and_expansion_loop or "续费" in f_uj.iteration_and_expansion_loop

    # Verify platform differentiation across GitHub/Algora, Mini-Games, and Xiaohongshu
    algora_uj = build_end_to_end_user_journey(
        track=MonetizationTrack.AUTO_DEV,
        title="GitHub Algora 开源悬赏自动化 PR 交付",
        target_platforms=["GitHub", "Algora", "Polar.sh"],
    )
    assert is_user_journey_complete(algora_uj)
    assert "Stripe" in algora_uj.payment_and_settlement or "W-8BEN" in algora_uj.kyc_and_certification

    minigame_uj = build_end_to_end_user_journey(
        track=MonetizationTrack.MICRO_SAAS,
        title="微信小游戏 / TapTap AI 休闲游戏广告变现",
        target_platforms=["微信小游戏", "TapTap", "itch.io"],
    )
    assert is_user_journey_complete(minigame_uj)
    assert "版号" in minigame_uj.kyc_and_certification and "itch.io" in minigame_uj.kyc_and_certification

    # Verify Agent 2 prompt & fallback hydration when LLM omits user_journey
    assert "user_journey" in AGENT2_SYSTEM_PROMPT
    agent2 = MonetizationResearchAgent(None)  # type: ignore[arg-type]
    parsed_opps = agent2._parse_llm_opportunities(
        [
            {
                "track": "micro_saas_arbitrage",
                "title": "飞书多维表格跨境竞品价格异动日更订阅",
                "tagline": "24h 自动抓取竞品调价并直推飞书多维表格",
                "target_platforms": ["飞书多维表格", "闲鱼"],
                "roi_score": 88,
                "expected_monthly_revenue": "¥4,500 - ¥12,000/月",
                "startup_cost": "¥30/月",
                "payback_period": "3 天",
                "gross_margin": "92%",
                "difficulty_score": 3,
                "difficulty_level": "低门槛快启动",
                "automation_rate": 90,
                "human_checkpoint": "每日 2 分钟抽检首条高优异动",
            }
        ],
        high_roi_threshold=82,
    )
    assert len(parsed_opps) == 1
    assert is_user_journey_complete(parsed_opps[0].user_journey)

    # Verify L3 openSDD spec embeds the 7-stage end-to-end commercial user journey
    sdd_md = generate_opensdd_feature_spec(feishu_opp)
    assert "端到端七阶商业用户旅程" in sdd_md
    assert "售后客户 Feedback 采集机制" in sdd_md
    assert "T+0" in sdd_md


def test_ac_fd011_002_feishu_bitable_studio_package_and_feedback_loop_api_cli(
    tmp_path: Path, monkeypatch
) -> None:
    """
    AC-FD011-002:
    - All 6 tracks' Studio packages contain 8 files including `user_journey_playbook.md`,
      and `pipeline_runner.py` v4 compiles cleanly via `ast.parse` with `--sync-feishu-bitable`
      and `sync_delta_to_feishu_bitable`.
    - `/api/feedback` supports create (200), unknown opportunity 404 with
      `errorcode.radar.feedback.opportunityNotFound`, PATCH status transition (`open -> applied`)
      plus unknown feedback 404 (`errorcode.radar.feedback.feedbackNotFound`), and idempotent `/api/feedback/import`.
    - Subprocess `python3 -m backend.cli feedback record / resolve / import-json` persists to
      `feedbacks.json` and feeds `FeedbackOptimizationService.get_agent2_feedback_memory()`.
    """
    work_static = tmp_path / "static_data"
    shutil.copytree(REPO_ROOT / "frontend" / "data", work_static)
    db = Database(db_path=tmp_path / "fd011_studio.sqlite3", static_dir=work_static)
    db.sync_from_static_dir(work_static)

    studio = ExecutionStudioService(db)
    assert len(FEISHU_BITABLE_STANDARD_FIELDS) == 7

    seen_tracks: set[MonetizationTrack] = set()
    for item in db.list_marketplace_items():
        if item.stage == MarketStage.FALSIFIED or item.track in seen_tracks:
            continue
        seen_tracks.add(item.track)
        pkg = studio.build_package(item.fingerprint)
        assert len(pkg.files) >= 8
        by_path = {f.path: f.content for f in pkg.files}
        assert "user_journey_playbook.md" in by_path
        assert "七阶端到端商业用户旅程" in by_path["user_journey_playbook.md"]
        assert "FEISHU_BITABLE_APP_TOKEN" in by_path[".env.example"]

        runner_src = by_path["pipeline_runner.py"]
        ast.parse(runner_src)
        assert "--sync-feishu-bitable" in runner_src
        assert "sync_delta_to_feishu_bitable" in runner_src
        assert "tenant_access_token" in runner_src

    assert len(seen_tracks) == 6

    # Feishu flagship playbook specifically includes the 7-column Bitable table definition
    feishu_pkg = studio.build_package("opp_0f180db43a15")
    feishu_playbook = next(f.content for f in feishu_pkg.files if f.path == "user_journey_playbook.md")
    assert "飞书多维表格（Feishu Bitable）建表 Schema" in feishu_playbook
    assert "多维表格标准 7 列结构" in feishu_playbook
    assert "客户反馈标记" in feishu_playbook

    # Test FastAPI `/api/feedback` lifecycle & error codes
    monkeypatch.setattr(main_mod, "db", db)
    with TestClient(main_mod.app) as client:
        # 404 on unknown opportunity fingerprint
        r_404_opp = client.post(
            "/api/feedback",
            json={
                "fingerprint": "opp_nonexistent_999999",
                "feedback_type": "feature_request",
                "customer_source": "飞书试阅群",
                "content": "希望增加招标预算金额列",
            },
        )
        assert r_404_opp.status_code == 404
        assert r_404_opp.json()["detail"]["errorCode"] == "errorcode.radar.feedback.opportunityNotFound"

        # 200 create feedback with auto-derived action_item
        r_create = client.post(
            "/api/feedback",
            json={
                "fingerprint": "opp_0f180db43a15",
                "feedback_type": "bug_or_noise",
                "customer_source": "飞书年付客户A",
                "content": "多维表里混入了2条实习生招聘信息，希望过滤掉招聘噪音",
            },
        )
        assert r_create.status_code == 200
        created_fbk = r_create.json()["feedback"]
        fbk_id = created_fbk["feedback_id"]
        assert created_fbk["status"] == "open"
        assert len(created_fbk["action_item"]) >= 8
        assert r_create.json()["open_count"] == 1

        # 404 on unknown feedback_id PATCH
        r_404_fbk = client.patch("/api/feedback/fbk_unknown_id", json={"status": "applied"})
        assert r_404_fbk.status_code == 404
        assert r_404_fbk.json()["detail"]["errorCode"] == "errorcode.radar.feedback.feedbackNotFound"

        # 200 PATCH open -> applied
        r_patch = client.patch(
            f"/api/feedback/{fbk_id}",
            json={
                "status": "applied",
                "action_item": "在抓取词典加入实习/校招停用词黑名单并更新多维表过滤视图",
            },
        )
        assert r_patch.status_code == 200
        assert r_patch.json()["feedback"]["status"] == "applied"
        assert r_patch.json()["feedback"]["resolved_at"] != ""

        # Idempotent import
        r_imp = client.post(
            "/api/feedback/import",
            json={
                "feedbacks": [
                    r_patch.json()["feedback"],
                    {
                        "feedback_id": "fbk_imp_002",
                        "fingerprint": "opp_0f180db43a15",
                        "customer_source": "闲鱼体验买方",
                        "feedback_type": "feature_request",
                        "content": "希望支持每周五自动发送PDF汇总周报给老板",
                        "status": "open",
                    },
                ]
            },
        )
        assert r_imp.status_code == 200
        assert r_imp.json()["imported_count"] >= 1

        r_list = client.get("/api/feedback?fingerprint=opp_0f180db43a15")
        assert r_list.status_code == 200
        assert r_list.json()["count"] == 2
        assert r_list.json()["open_count"] == 1
        assert r_list.json()["applied_count"] == 1

    # Verify Agent 2 feedback memory synthesis
    fbk_mem = FeedbackOptimizationService(db).get_agent2_feedback_memory()
    assert len([m for m in fbk_mem if m["status"] == "open"]) == 1
    assert len([m for m in fbk_mem if m["status"] == "applied"]) == 1

    # Verify subprocess CLI `feedback record` & `feedback resolve`
    cli_db = tmp_path / "cli_fbk.sqlite3"
    rec_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "backend.cli",
            "feedback",
            "--db-path",
            str(cli_db),
            "--static-dir",
            str(work_static),
            "record",
            "--fingerprint",
            "opp_0f180db43a15",
            "--type",
            "positive",
            "--source",
            "知识星球续费客户",
            "--content",
            "飞书多维表每日早8点异动去重非常准，已决定续费包年",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    rec_json = json.loads(rec_proc.stdout)
    assert rec_json["ok"] is True
    cli_fbk_id = rec_json["feedback_id"]

    res_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "backend.cli",
            "feedback",
            "--db-path",
            str(cli_db),
            "--static-dir",
            str(work_static),
            "resolve",
            "--feedback-id",
            cli_fbk_id,
            "--status",
            "applied",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(res_proc.stdout)["status"] == "applied"
    saved_fbk_snap = json.loads((work_static / "feedbacks.json").read_text(encoding="utf-8"))
    assert any(x["feedback_id"] == cli_fbk_id and x["status"] == "applied" for x in saved_fbk_snap["feedbacks"])


def test_ac_fd011_003_dual_mode_static_journey_ui_and_nine_check_strict_audit(tmp_path: Path) -> None:
    """
    AC-FD011-003:
    - Pure-static `frontend/js/api.js` executed in Node.js produces an 8-file Studio package
      including `user_journey_playbook.md`, persists 7-stage journey checklist progress, and
      completes the pure-static customer feedback lifecycle (`addFeedbackEntry` -> `resolveFeedbackEntry`
      -> `exportFeedbacksJsonPayload`).
    - Subprocess `python3 -m backend.cli audit --strict` passes all 9 invariants (`score == 100`,
      `passed_checks == 9`, `gaps == []`).
    - Negative red-team gate: corrupting an opportunity's `user_journey` in a snapshot copy
      forces `cli audit --strict` to exit with code 1 and report `[CHK_E2E_USER_JOURNEY]`.
    """
    api_js_uri = (REPO_ROOT / "frontend" / "js" / "api.js").as_uri()
    node_script = tmp_path / "verify_static_fd011.mjs"
    node_script.write_text(
        f"""
const store = new Map();
globalThis.localStorage = {{
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
}};
globalThis.fetch = async (url) => {{
  const u = String(url);
  if (u.includes("feedbacks.json")) {{
    return {{ ok: true, json: async () => ({{ count: 0, open_count: 0, applied_count: 0, feedbacks: [] }}) }};
  }}
  if (u.includes("leads_crm.json")) {{
    return {{ ok: true, json: async () => ({{ states: [] }}) }};
  }}
  return {{ ok: false, status: 404, json: async () => ({{}}) }};
}};

const {{ RadarApiClient, ensureClientUserJourney }} = await import({json.dumps(api_js_uri)});
const client = new RadarApiClient();
client.isServerMode = false;
const sampleOpp = {{
  fingerprint: "opp_0f180db43a15",
  track: "micro_saas_arbitrage",
  track_name: "微SaaS与信息差服务",
  stage: "L3_HIGH_VALUE",
  value_tier: "S",
  title: "飞书/Notion 行业自动化监控系统订阅",
  tagline: "多源异动增量去重直写飞书多维表格",
  target_platforms: ["飞书多维表格", "闲鱼", "知识星球"],
  theoretical_roi_score: 90,
  empirical_feasibility_score: 88,
  composite_value_score: 89.2,
  automation_rate: 92,
  human_checkpoint: "每日2分钟核验高优异动",
  acceptance_and_settlement: "7天试阅验证后转包年订阅",
  workflow_steps: [{{ step: 1, stage: "采集", action: "多源增量轮询", automation_mode: "全自动" }}],
}};
client.cachedStaticMarket = {{ presets: {{}}, items: [sampleOpp] }};
client.cachedStaticReports = {{ latest: {{ raw_signals: [] }} }};

const uj = ensureClientUserJourney(sampleOpp);
const pkg = await client.getStudioPackage("opp_0f180db43a15");
const c1 = client.toggleJourneyStageCheck("opp_0f180db43a15", 1, true);
const c3 = client.toggleJourneyStageCheck("opp_0f180db43a15", 3, true);
const created = await client.addFeedbackEntry({{
  fingerprint: "opp_0f180db43a15",
  feedback_type: "feature_request",
  customer_source: "飞书试阅群",
  content: "希望增加招标预算金额字段",
}});
const resolved = await client.resolveFeedbackEntry(created.feedback.feedback_id, {{ status: "applied" }});
const exported = await client.exportFeedbacksJsonPayload();

console.log(JSON.stringify({{
  stageCount: uj.stages.length,
  fileCount: pkg.files.length,
  filePaths: pkg.files.map((f) => f.path),
  progress: c3,
  createdStatus: created.feedback.status,
  resolvedStatus: resolved.feedback.status,
  exportedCount: exported.count,
  exportedApplied: exported.applied_count,
}}));
""",
        encoding="utf-8",
    )

    node_proc = subprocess.run(
        ["node", str(node_script)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    static_res = json.loads(node_proc.stdout)
    assert static_res["stageCount"] == 7
    assert static_res["fileCount"] >= 8
    assert "user_journey_playbook.md" in static_res["filePaths"]
    assert static_res["progress"]["completed_count"] == 2
    assert static_res["progress"]["checked_phases"] == [1, 3]
    assert static_res["createdStatus"] == "open"
    assert static_res["resolvedStatus"] == "applied"
    assert static_res["exportedCount"] == 1
    assert static_res["exportedApplied"] == 1

    # Verify strict CLI audit on repository snapshots
    strict_proc = subprocess.run(
        [sys.executable, "-m", "backend.cli", "audit", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert strict_proc.returncode == 0, f"Strict audit failed: {strict_proc.stdout}\n{strict_proc.stderr}"
    audit_payload = json.loads(strict_proc.stdout)
    assert audit_payload["passed"] is True
    assert audit_payload["score"] == 100
    assert audit_payload["total_checks"] >= 9
    assert audit_payload["passed_checks"] == audit_payload["total_checks"]
    assert audit_payload["gaps"] == []
    assert any(c["code"] == "CHK_E2E_USER_JOURNEY" and c["passed"] is True for c in audit_payload["checks"])

    # Negative red-team gate: strip `user_journey` from an item in a copied snapshot -> exitCode == 1
    broken_static = tmp_path / "broken_journey_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", broken_static)
    mkt_file = broken_static / "marketplace.json"
    mkt_data = json.loads(mkt_file.read_text(encoding="utf-8"))
    mkt_data["items"][0]["user_journey"] = None
    mkt_file.write_text(json.dumps(mkt_data, ensure_ascii=False, indent=2), encoding="utf-8")

    fail_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "backend.cli",
            "audit",
            "--strict",
            "--static-dir",
            str(broken_static),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert fail_proc.returncode == 1
    fail_payload = json.loads(fail_proc.stdout)
    assert fail_payload["passed"] is False
    assert any("CHK_E2E_USER_JOURNEY" in g for g in fail_payload["gaps"])
