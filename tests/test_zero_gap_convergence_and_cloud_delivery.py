from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from fastapi.testclient import TestClient

from backend.auditor import MonetizationReadinessAuditor
from backend.collectors.multi_source import (
    ensure_six_track_lead_coverage,
    is_valid_hn_buyer_lead,
    normalize_lead_title_fingerprint,
)
from backend.database import Database
import backend.main as main_mod
from backend.marketplace.service import MarketplaceService
from backend.models import (
    MONETIZATION_TRACK_META,
    MarketStage,
    MonetizationOpportunity,
    MonetizationTrack,
    SourceSignal,
    WorkflowStep,
)
from backend.sandbox.runner import SandboxExperimentRunner


REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_opp(fp: str, track: MonetizationTrack, title: str, roi: int = 90) -> MonetizationOpportunity:
    meta = MONETIZATION_TRACK_META[track.value]
    return MonetizationOpportunity(
        id=f"{fp}_1",
        fingerprint=fp,
        track=track,
        track_name=meta["name"],
        title=title,
        tagline=f"{title} 自动化商业交付闭环",
        unlocked_by="结构化 Agent 编排与可复现验证探针",
        target_platforms=["GitHub", "小红书", "闲鱼", "独立站"],
        customer_pain_point="买方急需可快速验收的标准化自动化成品",
        workflow_steps=[
            WorkflowStep(step=1, stage="探测输入", action="自动拉取目标输入并预检", automation_mode="全自动"),
            WorkflowStep(step=2, stage="生成成品", action="合成交付样稿与破冰信", automation_mode="全自动"),
            WorkflowStep(step=3, stage="终审交付", action="核对结算边界后交付", automation_mode="人工卡点确认"),
        ],
        human_checkpoint="交付前 2 分钟核对输出准确性与结算链接",
        acceptance_and_settlement="买方验看前置样稿确认后按里程碑或自动发货口令结算",
        roi_score=roi,
        automation_rate=88,
        expected_monthly_revenue="¥6,000 - ¥18,000/月",
        startup_cost="< ¥50",
        gross_margin="88%+",
        payback_period="首单即回本",
        difficulty_score=3,
        difficulty_level="低门槛快启动",
        mvp_48h_plan=["Day 1: 跑通交付样稿", "Day 2: 投递 5 条精准实单线索"],
        risk_warnings=["严禁平台硬广私域导流词与未验收夸大承诺"],
    )


def test_ac_fd010_001_clean_six_track_leads_and_gate2_auto_l3_promotion(tmp_path: Path) -> None:
    """
    AC-FD010-001:
    - Tell HN / Show HN / free vendor promo spam and typo-duplicate leads are strictly rejected.
    - ensure_six_track_lead_coverage guarantees all 6 MonetizationTracks have clean payable leads.
    - MarketplaceService.auto_promote_flagship_l3 keeps single-occurrence opportunities in L2_FEASIBLE,
      while promoting multi-occurrence (report_occurrences >= 2) or proven_winner S-tier verified flagships
      to L3_HIGH_VALUE (trigger == 'auto_gate2') with a generated openSDD spec draft.
    """
    assert is_valid_hn_buyer_lead("Tell HN: Mindie.dev is scraping emails from profiles") is False
    assert is_valid_hn_buyer_lead("Show HN: My open-source AI scraper") is False
    assert is_valid_hn_buyer_lead("Free domain monitoring through echelongraph.io") is False
    assert is_valid_hn_buyer_lead("Ask HN: What lightweight SEO and security audit tool works for indie SaaS?") is True

    stem_a = normalize_lead_title_fingerprint("Free domain monitoring through echelongraph.io")
    stem_b = normalize_lead_title_fingerprint("Free domain monitoring through echelongraoh.io")
    assert stem_a == stem_b

    dirty_signals = [
        SourceSignal(
            id="dirty_tell_hn",
            source_type="hn_demand",
            source_label="HN 痛点",
            title="Tell HN: Mindie.dev is scraping emails from profiles",
            url="https://news.ycombinator.com/item?id=1001",
            summary="Complaint thread, not a buyer.",
            metrics="▲ 40 · 💬 12",
            published_at="2026-12-15",
            signal_intent="payable_lead",
        ),
        SourceSignal(
            id="dirty_promo_1",
            source_type="hn_demand",
            source_label="HN 痛点",
            title="Free domain monitoring through echelongraph.io",
            url="https://news.ycombinator.com/item?id=1002",
            summary="Promo spam 1",
            metrics="▲ 2 · 💬 0",
            published_at="2026-12-15",
            signal_intent="payable_lead",
        ),
        SourceSignal(
            id="clean_ask_1",
            source_type="hn_demand",
            source_label="HN 痛点",
            title="Ask HN: Best automated competitor pricing monitor that pushes to Notion?",
            url="https://news.ycombinator.com/item?id=1003",
            summary="Looking for an automated pricing monitor tool for our SaaS team.",
            metrics="▲ 18 · 💬 2",
            published_at="2026-12-15",
            signal_intent="payable_lead",
        ),
        SourceSignal(
            id="dup_ask_1",
            source_type="hn_demand",
            source_label="HN 痛点",
            title="Ask HN: Best automated competitor pricing monitor that pushes to Notion?!",
            url="https://news.ycombinator.com/item?id=1004",
            summary="Duplicate repost",
            metrics="▲ 3 · 💬 0",
            published_at="2026-12-15",
            signal_intent="payable_lead",
        ),
        SourceSignal(
            id="mirror_spam_bounty",
            source_type="github_bounty",
            source_label="GitHub 实时开源悬赏单",
            title="[BOUNTY $925] zhangjiayang6835-cyber/bounty-plaza#4433 — [Bounty] Bounty W1-1",
            url="https://github.com/zhangjiayang6835-cyber/bounty-plaza/issues/4433",
            summary="Aggregator mirror spam",
            metrics="$925 · 💬 0",
            published_at="2026-12-16",
            signal_intent="payable_lead",
        ),
        SourceSignal(
            id="long_stem_bounty_1",
            source_type="github_bounty",
            source_label="GitHub 实时开源悬赏单",
            title="[BOUNTY $400] org-alpha/connector-sdk-engine#4431 — Fix retry backoff handler",
            url="https://github.com/org-alpha/connector-sdk-engine/issues/4431",
            summary="Clean bounty 1",
            metrics="$400 · 💬 1",
            published_at="2026-12-16",
            signal_intent="payable_lead",
        ),
        SourceSignal(
            id="long_stem_bounty_2",
            source_type="github_bounty",
            source_label="GitHub 实时开源悬赏单",
            title="[BOUNTY $400] org-alpha/connector-sdk-engine#4432 — Fix retry backoff handler",
            url="https://github.com/org-alpha/connector-sdk-engine/issues/4432",
            summary="Near-identical stem[:36] duplicate",
            metrics="$400 · 💬 0",
            published_at="2026-12-16",
            signal_intent="payable_lead",
        ),
    ]

    covered = ensure_six_track_lead_coverage(dirty_signals)
    payable = [s for s in covered if s.signal_intent == "payable_lead"]
    titles = [s.title for s in payable]
    assert not any("Tell HN:" in t for t in titles)
    assert not any("echelongraph" in t.lower() for t in titles)
    assert not any("bounty-plaza" in (s.url or "").lower() for s in payable)
    assert sum(1 for s in payable if s.id in {"clean_ask_1", "dup_ask_1"}) == 1
    assert sum(1 for s in payable if s.id in {"long_stem_bounty_1", "long_stem_bounty_2"}) == 1

    covered_tracks = {tr for s in payable for tr in s.monetization_tracks}
    expected_tracks = {t.value for t in MonetizationTrack}
    assert covered_tracks == expected_tracks

    # Verify Gate 2 L2 -> L3 flagship auto-promotion boundary
    import asyncio

    db = Database(db_path=tmp_path / "gate2.sqlite3", static_dir=tmp_path / "static")
    market = MarketplaceService(db)
    runner = SandboxExperimentRunner(allow_network=False)

    opp_single = _make_opp("opp_single_run01", MonetizationTrack.MICRO_SAAS, "单次初筛监控订阅服务", roi=91)
    opp_multi = _make_opp("opp_multi_flag02", MonetizationTrack.VIDEO_GEN, "跨期多轮印证跨境短视频混剪管线", roi=92)

    market.sync_opportunities_from_report([opp_single, opp_multi])
    # Second report occurrence only for opp_multi!
    market.sync_opportunities_from_report([opp_multi])

    for fp in ("opp_single_run01", "opp_multi_flag02"):
        item = db.get_marketplace_item(fp)
        assert item is not None
        exp = asyncio.run(runner.run_probe(item, execution_mode="auto_smoke"))
        assert exp.passed is True
        market.record_experiment(fp, exp, auto_transition=True)

    promoted = market.auto_promote_flagship_l3(max_l3_count=3)
    promoted_fps = [p.fingerprint for p in promoted]
    assert "opp_multi_flag02" in promoted_fps
    assert "opp_single_run01" not in promoted_fps

    after_single = db.get_marketplace_item("opp_single_run01")
    after_multi = db.get_marketplace_item("opp_multi_flag02")
    assert after_single is not None and after_single.stage == MarketStage.L2_FEASIBLE
    assert after_multi is not None and after_multi.stage == MarketStage.L3_HIGH_VALUE
    assert after_multi.sdd_spec_draft.strip() != ""
    assert after_multi.transition_history[-1].trigger == "auto_gate2"


def test_ac_fd010_002_static_six_track_parity_and_cloud_delivery_crm_cli(tmp_path: Path) -> None:
    """
    AC-FD010-002:
    - Execute pure-static frontend/js/api.js buildClientLiveExecution in Node.js across ALL 6 tracks:
      video_generation outputs storyboard + ffmpeg 1080:1920 command; qa_revenue_share outputs 1-min
      buyer decision tree + 3-tier spec matrix (never falling through to monitor template);
      auto_dev_delivery probes GitHub Issue API via CORS fetch.
    - Subprocess `python3 -m backend.cli deliver` archives artifact & deliveries/index.json.
    - Subprocess `python3 -m backend.cli lead` updates & imports leads_crm.json.
    - `.github/workflows/execute_delivery.yml` & UI bindings exist and are mobile-safe.
    """
    node_script = tmp_path / "verify_static_6tracks.mjs"
    api_js_uri = (REPO_ROOT / "frontend" / "js" / "api.js").as_uri()
    node_script.write_text(
        f"""
import fs from "node:fs";

const storage = new Map();
globalThis.localStorage = {{
  getItem: (k) => (storage.has(k) ? storage.get(k) : null),
  setItem: (k, v) => storage.set(k, String(v)),
  removeItem: (k) => storage.delete(k),
}};

globalThis.fetch = async (url) => {{
  const u = String(url);
  if (u.includes("api.github.com/repos/algora-io/algora/issues/42")) {{
    return {{
      ok: true,
      json: async () => ({{
        title: "Add MCP webhook retry handler",
        state: "open",
        assignees: [],
        comments: 1,
        body: "Please update src/webhook_handler.py and tests/test_webhook.py",
      }}),
    }};
  }}
  if (u.includes("hn.algolia.com")) {{
    return {{
      ok: true,
      json: async () => ({{
        hits: [{{ title: "Competitor SaaS Pricing Update", url: "https://example.org/pricing", objectID: "1" }}],
      }}),
    }};
  }}
  if (u.includes("deliveries/index.json")) {{
    return {{
      ok: true,
      json: async () => ([{{ run_id: "exec_1", fingerprint: "opp_ms", artifact_filename: "out.md" }}]),
    }};
  }}
  return {{ ok: false, status: 404, json: async () => ({{}}) }};
}};

const {{ RadarApiClient }} = await import({json.dumps(api_js_uri)});
const client = new RadarApiClient();
client.isServerMode = false;

const tracks = [
  ["social_content_matrix", "opp_soc", "跨境独立站 AI 提效指令卡"],
  ["problem_diagnosis", "opp_diag", "https://example.com"],
  ["auto_dev_delivery", "opp_dev", "https://github.com/algora-io/algora/issues/42"],
  ["video_generation", "opp_vid", "便携 3D 打印机 30 秒带货测款"],
  ["qa_revenue_share", "opp_qa", "2000-3500元人体工学椅参数实测横评"],
  ["micro_saas_arbitrage", "opp_ms", "AI SaaS Pricing Monitor"],
];

client.cachedStaticMarket = {{
  items: tracks.map(([tr, fp]) => ({{
    fingerprint: fp,
    track: tr,
    track_name: tr,
    title: "Test " + tr,
    tagline: "Tagline " + tr,
    human_checkpoint: "2分钟人工终审",
    acceptance_and_settlement: "验看样稿后结算",
  }})),
}};

const outputs = {{}};
for (const [tr, fp, sampleInput] of tracks) {{
  outputs[tr] = await client.executeStudioScenario(fp, {{ target_input: sampleInput }});
}}
const cloudDelivs = await client.getCloudDeliveries("opp_ms");
console.log(JSON.stringify({{ outputs, cloudCount: cloudDelivs.length }}));
""",
        encoding="utf-8",
    )

    proc = subprocess.run(
        ["node", str(node_script)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    parsed = json.loads(proc.stdout)
    outs = parsed["outputs"]
    assert parsed["cloudCount"] == 1

    assert outs["social_content_matrix"]["artifact_language"] == "html"
    assert "<section class=\"card\">" in outs["social_content_matrix"]["deliverable_content"]
    assert "application/ld+json" in outs["problem_diagnosis"]["deliverable_content"]
    assert "src/webhook_handler.py" in outs["auto_dev_delivery"]["deliverable_content"]
    assert "/attempt #42" in outs["auto_dev_delivery"]["deliverable_content"]
    assert "ffmpeg -y -f concat" in outs["video_generation"]["deliverable_content"]
    assert "1080:1920" in outs["video_generation"]["deliverable_content"]
    assert "monitor_sample_" not in outs["video_generation"]["artifact_filename"]
    assert "选购决策树" in outs["qa_revenue_share"]["deliverable_content"]
    assert "三档核心客观参数" in outs["qa_revenue_share"]["deliverable_content"]
    assert "monitor_sample_" not in outs["qa_revenue_share"]["artifact_filename"]
    assert "\"records\"" in outs["micro_saas_arbitrage"]["deliverable_content"]

    # Test subprocess CLI `deliver` & `lead` against an isolated copy of static snapshots
    work_static = tmp_path / "static_data"
    shutil.copytree(REPO_ROOT / "frontend" / "data", work_static)
    work_db = tmp_path / "cli_test.sqlite3"

    deliv_cmd = [
        sys.executable,
        "-m",
        "backend.cli",
        "deliver",
        "--db-path",
        str(work_db),
        "--static-dir",
        str(work_static),
        "--fingerprint",
        "opp_fc44e52c6cb2",
        "--input",
        "便携3D打印机30秒反差测款",
        "--offline",
    ]
    deliv_proc = subprocess.run(deliv_cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=True)
    deliv_res = json.loads(deliv_proc.stdout)
    assert deliv_res["ok"] is True
    assert deliv_res["track"] == "video_generation"
    art_file = work_static / "deliveries" / deliv_res["artifact_rel_path"]
    assert art_file.exists() and "ffmpeg" in art_file.read_text(encoding="utf-8").lower()

    lead_cmd = [
        sys.executable,
        "-m",
        "backend.cli",
        "lead",
        "--db-path",
        str(work_db),
        "--static-dir",
        str(work_static),
        "update",
        "--lead-id",
        "lead_cli_01",
        "--status",
        "won",
        "--fingerprint",
        "opp_fc44e52c6cb2",
        "--deal-amount",
        "399",
        "--note",
        "短视频测款首单成交",
    ]
    lead_proc = subprocess.run(lead_cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=True)
    lead_res = json.loads(lead_proc.stdout)
    assert lead_res["ok"] is True
    assert lead_res["ledger_recorded"] is True
    crm_saved = json.loads((work_static / "leads_crm.json").read_text(encoding="utf-8"))
    assert any(s["lead_id"] == "lead_cli_01" and s["crm_status"] == "won" for s in crm_saved["states"])

    # Verify workflow & frontend contracts
    wf_path = REPO_ROOT / ".github" / "workflows" / "execute_delivery.yml"
    assert wf_path.exists()
    wf_txt = wf_path.read_text(encoding="utf-8")
    assert "backend.cli deliver" in wf_txt
    assert "upload-pages-artifact@v4" in wf_txt

    index_html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    index_css = (REPO_ROOT / "frontend" / "css" / "index.css").read_text(encoding="utf-8")
    sw_js = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert "btn-cloud-deepseek-exec" in index_html
    assert "studio-cloud-deliveries-box" in index_html
    assert "grid-template-columns: minmax(0, 1fr);" in index_css
    m_sw = re.search(r"ai-opportunity-radar-v(\d+)", sw_js)
    assert m_sw and int(m_sw.group(1)) >= 10


def test_ac_fd010_003_strict_zero_gap_auditor_cli_and_api(tmp_path: Path, monkeypatch) -> None:
    """
    AC-FD010-003:
    - Subprocess `python3 -m backend.cli audit --strict` against repository production snapshots
      passes all 8 invariants with `passed == True`, `score == 100`, `gaps == []`, `returncode == 0`.
    - `GET /api/audit/readiness` and `GET /api/studio/deliveries` return the verified readiness report
      and archived cloud deliveries.
    - When an invariant is broken (e.g. missing deliveries/index.json), `cli audit --strict` exits with code 1.
    """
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
    assert audit_payload["total_checks"] >= 8
    assert audit_payload["passed_checks"] == audit_payload["total_checks"]
    assert audit_payload["gaps"] == []

    # Verify FastAPI endpoints `/api/audit/readiness` and `/api/studio/deliveries`
    api_db = Database(db_path=tmp_path / "api_audit.sqlite3", static_dir=REPO_ROOT / "frontend" / "data")
    api_db.sync_from_static_dir(REPO_ROOT / "frontend" / "data")
    monkeypatch.setattr(main_mod, "db", api_db)

    with TestClient(main_mod.app) as client:
        r_aud = client.get("/api/audit/readiness")
        assert r_aud.status_code == 200
        body = r_aud.json()
        assert body["passed"] is True
        assert body["gaps"] == []

        r_deliv = client.get("/api/studio/deliveries?fingerprint=opp_0f180db43a15")
        assert r_deliv.status_code == 200
        d_body = r_deliv.json()
        assert d_body["count"] >= 1
        assert d_body["deliveries"][0]["fingerprint"] == "opp_0f180db43a15"

    # Verify negative red-team gate: removing deliveries/index.json on a broken copy forces exitCode == 1
    broken_static = tmp_path / "broken_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", broken_static)
    (broken_static / "deliveries" / "index.json").unlink()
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
    assert any("CHK_DELIVERY_ARCHIVE" in g for g in fail_payload["gaps"])
