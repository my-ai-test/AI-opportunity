from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from backend.llm import LLMClient
from backend.agents.monetization_agent import AGENT2_SYSTEM_PROMPT, MonetizationResearchAgent
from backend.database import Database
from backend.marketplace.service import generate_opensdd_feature_spec
from backend.models import MarketStage, MarketplaceOpportunity, MonetizationOpportunity, MonetizationTrack, WorkflowStep
from backend.studio.packager import ExecutionStudioService
from backend.valuation.service import (
    AUTHORITATIVE_METHODOLOGY_STACK,
    build_commercial_valuation,
    compute_odi_score,
    ensure_opportunity_commercial_valuation,
    is_commercial_valuation_complete,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_ac_fd012_001_five_framework_commercial_valuation_across_all_20_opportunities(tmp_path: Path) -> None:
    """
    AC-FD012-001:
    - All 20 marketplace opportunities carry complete, bespoke 5-framework `CommercialValuationAnalysis`
      (MIT Beachhead Wedge, Success vs Failure cases, Ulwick ODI math, Bottom-Up SAM/SOM, Reforge Fit & Funnel, Simon-Kucher WTP).
    - Feishu monitoring flagship `opp_0f180db43a15` locks high-WTP B2B tender & cross-border competitor monitoring
      and contrasts against generic tech-news failures (`CVI >= 85`, `ODI > 12`, `"主力抢滩直投"`).
    - Strategic verdicts span all 3 realistic tiers (`主力抢滩直投`, `精准小切口试单`, `需收缩换道转型`).
    - Agent 2 system prompt embeds `commercial_valuation` contract and auto-hydrates missing valuations;
      `generate_opensdd_feature_spec` embeds the 5-framework valuation section.
    """
    mkt_raw = json.loads((REPO_ROOT / "frontend" / "data" / "marketplace.json").read_text(encoding="utf-8"))
    raw_items = mkt_raw.get("items") or []
    assert len(raw_items) >= 20

    wedges: set[str] = set()
    verdicts: set[str] = set()
    by_fp: dict[str, MarketplaceOpportunity] = {}

    for raw in raw_items:
        item = MarketplaceOpportunity.model_validate(raw)
        by_fp[item.fingerprint] = item
        cv = item.commercial_valuation
        assert cv is not None
        assert is_commercial_valuation_complete(cv) is True
        assert len(cv.methodology_stack) == len(AUTHORITATIVE_METHODOLOGY_STACK)

        expected_odi = compute_odi_score(cv.odi_importance_score, cv.odi_satisfaction_score)
        assert abs(cv.odi_opportunity_score - expected_odi) <= 0.1
        wedges.add(cv.winning_vertical_wedge)
        verdicts.add(cv.strategic_verdict)

    # Every opportunity has a tailored non-duplicate vertical wedge
    assert len(wedges) == len(raw_items)
    assert verdicts == {"主力抢滩直投", "精准小切口试单", "需收缩换道转型"}

    # Validate flagship Feishu industry monitoring wedge (`opp_0f180db43a15`)
    feishu_opp = by_fp["opp_0f180db43a15"]
    f_cv = feishu_opp.commercial_valuation
    assert f_cv is not None
    assert f_cv.strategic_verdict == "主力抢滩直投"
    assert f_cv.cvi_score >= 85
    assert f_cv.odi_opportunity_score > 12.0
    assert "招投标" in f_cv.winning_vertical_wedge
    assert "亚马逊" in f_cv.winning_vertical_wedge or "竞品" in f_cv.winning_vertical_wedge
    assert "失败" in f_cv.failure_anti_pattern or "早报" in f_cv.failure_anti_pattern

    # Validate honest red-ocean warning on generic QA ad-share (`opp_f7a8bf865579`)
    qa_opp = by_fp["opp_f7a8bf865579"]
    assert qa_opp.commercial_valuation is not None
    assert qa_opp.commercial_valuation.strategic_verdict == "需收缩换道转型"
    assert qa_opp.commercial_valuation.odi_opportunity_score < 10.0

    # Agent 2 prompt & fallback hydration
    assert "commercial_valuation" in AGENT2_SYSTEM_PROMPT
    assert "winning_vertical_wedge" in AGENT2_SYSTEM_PROMPT
    novel_opp = MonetizationOpportunity(
        id="opp_novel_test",
        fingerprint="opp_novel_999888",
        track=MonetizationTrack.MICRO_SAAS,
        track_name="微工具与信息差自动化服务",
        title="跨境物流清关延误与港口附加费异动飞书预警工具",
        tagline="实时监控欧美港口附加费公告并推送货代销售飞书多维表",
        target_platforms=["飞书多维表格", "闲鱼"],
        roi_score=84,
        expected_monthly_revenue="¥6,000 - ¥18,000/月",
        startup_cost="¥15/月",
        payback_period="首单回本",
        gross_margin="91%",
        difficulty_score=4,
        difficulty_level="低门槛快启动",
        automation_rate=90,
        human_checkpoint="每日2分钟核验高优航线预警",
        workflow_steps=[WorkflowStep(step=1, stage="巡检", action="抓取船司公告", automation_mode="全自动")],
        acceptance_and_settlement="7天试阅转包年订阅",
    )
    hydrated_cv = ensure_opportunity_commercial_valuation(novel_opp)
    assert is_commercial_valuation_complete(hydrated_cv) is True
    assert build_commercial_valuation(
        fingerprint="opp_novel_999888",
        track=MonetizationTrack.MICRO_SAAS,
        title=novel_opp.title,
        tagline=novel_opp.tagline,
        target_platforms=novel_opp.target_platforms,
    ).odi_opportunity_score > 0

    # Verify Agent 2 LLM parser auto-hydrates missing commercial_valuation
    agent2 = MonetizationResearchAgent(
        llm=LLMClient(api_key="", base_url="https://api.deepseek.com/v1", model="deepseek-chat")
    )
    parsed_list = agent2._parse_llm_opportunities(
        [
            {
                "track": "problem_diagnosis",
                "title": "Shopify 出海站 JSON-LD 与 /llms.txt 极速补丁服务",
                "tagline": "一次性交付可粘贴修复代码包",
                "target_platforms": ["Shopify", "IndieHackers"],
                "roi_score": 86,
                "workflow_steps": [{"step": 1, "stage": "扫描", "action": "抓取目标站", "automation_mode": "全自动"}],
            }
        ],
        high_roi_threshold=82,
    )
    assert len(parsed_list) == 1
    assert is_commercial_valuation_complete(parsed_list[0].commercial_valuation) is True

    # L3 openSDD spec embeds 5-framework commercial valuation
    spec_md = generate_opensdd_feature_spec(feishu_opp)
    assert "五维权威商业价值研判与黄金垂域切口" in spec_md
    assert f_cv.winning_vertical_wedge in spec_md


def test_ac_fd012_002_nine_file_studio_package_and_dual_mode_static_valuation_parity(tmp_path: Path) -> None:
    """
    AC-FD012-002:
    - Server-side `ExecutionStudioService.build_package` generates 9 files across all 6 tracks,
      including `commercial_wedge_valuation.md` containing MIT Beachhead, Success/Failure cases,
      Ulwick ODI, SAM/SOM, Reforge Funnel, and Simon-Kucher WTP Anchor.
    - Pure-static `frontend/js/api.js` executed in Node.js exports `ensureClientCommercialValuation`
      and builds a 9-file Studio package containing `commercial_wedge_valuation.md`.
    - Frontend HTML/CSS/JS/SW include `#studio-valuation-panel`, `.opp-wedge-banner`, and cache `v13`.
    """
    work_static = tmp_path / "static_data"
    shutil.copytree(REPO_ROOT / "frontend" / "data", work_static)
    db = Database(db_path=tmp_path / "fd012_studio.sqlite3", static_dir=work_static)
    db.sync_from_static_dir(work_static)

    studio = ExecutionStudioService(db)
    seen_tracks: set[MonetizationTrack] = set()
    for item in db.list_marketplace_items():
        if item.stage == MarketStage.FALSIFIED or item.track in seen_tracks:
            continue
        seen_tracks.add(item.track)
        pkg = studio.build_package(item.fingerprint)
        assert len(pkg.files) == 9
        by_path = {f.path: f.content for f in pkg.files}
        assert "commercial_wedge_valuation.md" in by_path
        val_md = by_path["commercial_wedge_valuation.md"]
        assert "MIT 抢滩市场选型" in val_md
        assert "同方向真实成败案例正反对标" in val_md
        assert "SAM" in val_md and "SOM" in val_md
        assert "信息接触几率与成交转化漏斗" in val_md
        assert "WTP" in val_md

    assert len(seen_tracks) == 6

    # Pure-static Node.js parity test for `ensureClientCommercialValuation` & 9-file `getStudioPackage`
    api_js_uri = (REPO_ROOT / "frontend" / "js" / "api.js").as_uri()
    node_script = tmp_path / "verify_static_fd012.mjs"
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
  if (u.includes("leads_crm.json")) return {{ ok: true, json: async () => ({{ states: [] }}) }};
  return {{ ok: false, status: 404, json: async () => ({{}}) }};
}};

const {{ RadarApiClient, ensureClientCommercialValuation }} = await import({json.dumps(api_js_uri)});
const client = new RadarApiClient();
client.isServerMode = false;
const rawOpp = {{
  fingerprint: "opp_static_fd012",
  track: "micro_saas_arbitrage",
  track_name: "微工具与信息差自动化服务",
  stage: "L2_FEASIBLE",
  value_tier: "A",
  title: "飞书政采废标重招日更监控专案",
  tagline: "自动清洗废标重招并直写销售飞书多维表格",
  target_platforms: ["飞书多维表格", "闲鱼"],
  theoretical_roi_score: 88,
  composite_value_score: 86,
  automation_rate: 92,
  human_checkpoint: "每日2分钟核验高优标讯",
  acceptance_and_settlement: "7天试阅转包年订阅",
  workflow_steps: [{{ step: 1, stage: "采集", action: "增量轮询", automation_mode: "全自动" }}],
}};
client.cachedStaticMarket = {{ presets: {{}}, items: [rawOpp] }};
client.cachedStaticReports = {{ latest: {{ raw_signals: [] }} }};

const cv = ensureClientCommercialValuation(rawOpp);
const pkg = await client.getStudioPackage("opp_static_fd012");
const valFile = pkg.files.find((f) => f.path === "commercial_wedge_valuation.md");

console.log(JSON.stringify({{
  cviScore: cv.cvi_score,
  odiScore: cv.odi_opportunity_score,
  verdict: cv.strategic_verdict,
  fileCount: pkg.files.length,
  hasValuationMd: Boolean(valFile && valFile.content.includes("MIT 抢滩市场切口选择")),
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
    res = json.loads(node_proc.stdout)
    assert res["cviScore"] >= 80
    assert res["odiScore"] > 12.0
    assert res["verdict"] in {"主力抢滩直投", "精准小切口试单", "需收缩换道转型"}
    assert res["fileCount"] == 9
    assert res["hasValuationMd"] is True

    # Verify Frontend UI & SW contracts
    index_html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    index_css = (REPO_ROOT / "frontend" / "css" / "index.css").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
    sw_js = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")

    assert 'id="studio-valuation-panel"' in index_html
    assert "(9文件)" in index_html
    assert ".opp-wedge-banner" in index_css
    assert ".contrast-cases-grid" in index_css
    assert "renderCommercialValuationHtml" in app_js
    m_sw = re.search(r"ai-opportunity-radar-v(\d+)", sw_js)
    assert m_sw and int(m_sw.group(1)) >= 13


def test_ac_fd012_003_ten_invariant_strict_auditor_positive_and_redteam_negative(tmp_path: Path) -> None:
    """
    AC-FD012-003:
    - `python3 -m backend.cli audit --strict` passes all invariants (`score == 100`,
      `total_checks >= 10`, `passed_checks == total_checks`, `gaps == []`, `CHK_COMMERCIAL_VALUATION` passed).
    - Negative red-team gate: stripping `commercial_valuation` from a marketplace snapshot copy
      causes `cli audit --strict` to exit with code 1 and report `[CHK_COMMERCIAL_VALUATION]`.
    """
    pos_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert pos_proc.returncode == 0, f"10-check strict audit failed: {pos_proc.stdout}\n{pos_proc.stderr}"
    payload = json.loads(pos_proc.stdout)
    assert payload["passed"] is True
    assert payload["score"] == 100
    assert payload["total_checks"] >= 10
    assert payload["passed_checks"] == payload["total_checks"]
    assert payload["gaps"] == []
    assert any(c["code"] == "CHK_COMMERCIAL_VALUATION" and c["passed"] is True for c in payload["checks"])

    # Red-team negative verification: remove commercial_valuation from one item in snapshot copy
    broken_static = tmp_path / "broken_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", broken_static)
    mkt_file = broken_static / "marketplace.json"
    mkt_data = json.loads(mkt_file.read_text(encoding="utf-8"))
    mkt_data["items"][0]["commercial_valuation"] = None
    mkt_file.write_text(json.dumps(mkt_data, ensure_ascii=False, indent=2), encoding="utf-8")

    neg_proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "audit",
            "--strict",
            "--db-path",
            str(tmp_path / "neg.sqlite3"),
            "--static-dir",
            str(broken_static),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert neg_proc.returncode == 1
    neg_payload = json.loads(neg_proc.stdout)
    assert neg_payload["passed"] is False
    assert any("CHK_COMMERCIAL_VALUATION" in g for g in neg_payload["gaps"])
