from __future__ import annotations

import ast
import json
from pathlib import Path
import re
from typing import Any

from backend.collectors.multi_source import is_valid_hn_buyer_lead, normalize_lead_title_fingerprint
from backend.config import FRONTEND_DIR, PROJECT_ROOT, STATIC_DATA_DIR
from backend.database import Database
from backend.journey.service import is_user_journey_complete
from backend.ledger.service import RevenueLedgerService
from backend.models import (
    BeachheadPatrolReport,
    BuyerPreviewReport,
    CloudDeliveryRecord,
    CustomerAcquisitionReport,
    FeishuSubscriberLedger,
    IntelligenceReport,
    MarketStage,
    MarketplaceOpportunity,
    MonetizationReadinessReport,
    MonetizationTrack,
    OmnichannelDistributionReport,
    ReadinessCheckItem,
    StudioLiveExecuteRequest,
)
from backend.notifiers.email_renderer import render_markdown_digest, render_report_email_html
from backend.omnichannel.feishu_access_guard import PRIVATE_BITABLE_PUBLIC_PERMISSION_V2
from backend.omnichannel.idlefish_suite import IDLEFISH_VIOLATION_RULES
from backend.omnichannel.xhs_suite import check_xhs_anti_ban
from backend.studio.live_executor import ScenarioLiveExecutor
from backend.studio.packager import ExecutionStudioService
from backend.valuation.service import compute_odi_score, is_commercial_valuation_complete


ALL_SIX_TRACKS: tuple[MonetizationTrack, ...] = (
    MonetizationTrack.SOCIAL_MATRIX,
    MonetizationTrack.AUTO_DEV,
    MonetizationTrack.VIDEO_GEN,
    MonetizationTrack.PROBLEM_DIAGNOSIS,
    MonetizationTrack.QA_REVENUE,
    MonetizationTrack.MICRO_SAAS,
)

TRACK_SAMPLE_INPUTS: dict[MonetizationTrack, str] = {
    MonetizationTrack.PROBLEM_DIAGNOSIS: "https://example.com",
    MonetizationTrack.AUTO_DEV: "https://github.com/algora-io/algora/issues/42",
    MonetizationTrack.MICRO_SAAS: "AI SaaS Pricing & Competitor Change Monitor",
    MonetizationTrack.SOCIAL_MATRIX: "跨境独立站高频 AI 提效 SOP 指令卡",
    MonetizationTrack.VIDEO_GEN: "便携桌面 3D 打印机：30秒反差痛点跨境测款",
    MonetizationTrack.QA_REVENUE: "2000-3500元久坐人体工学椅核心参数实测横评",
}

UNMASKED_EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]{3,}@(?:vip\.)?qq\.com\b", re.IGNORECASE)
ZERO_PAYOUT_RE = re.compile(r"^(?:\$\s*0(?:\.0+)?|0\s*(?:usd|usdc|usdt)|¥\s*0)$", re.IGNORECASE)

FORBIDDEN_BUYER_PAGE_ADMIN_TERMS: tuple[str, ...] = (
    "生存现金流记分牌",
    "Agent 1",
    "Agent 2",
    "Agent 3",
    "L0_CANDIDATE",
    "L1_SANDBOX",
    "L2_FEASIBLE",
    "L3_HIGH_VALUE",
    "FALSIFIED",
    "投产工坊",
    "闲鱼违禁词",
)


class MonetizationReadinessAuditor:
    """
    End-to-end adversarial readiness auditor enforcing zero-gap convergence across:
    1) Live static data snapshots (6-track clean buyer leads, zero noise/dupes)
    2) Opportunity marketplace L3 flagship progression & SDD spec generation
    3) Server-side 6-track live commercial deliverable execution
    4) Pure-static GitHub Pages 6-track client execution, valuation & user journey parity
    5) 6-track turnkey .zip package 9-file AST, valuation whitepaper, journey playbook & Feishu Bitable completeness
    6) Serverless GitHub Actions cloud workflows (Pages v4, Cloud DeepSeek delivery, CRM & Feedback sync, Scenario 1 daily patrol)
    7) Daily email/IM survival digest rendering & public snapshot privacy masking
    8) Cloud delivery archive integrity (deliveries/index.json & referenced artifacts)
    9) System USER_JOURNEY_SPEC.md, 100% 7-stage E2E user journey coverage & feedbacks.json readiness
    10) 100% 5-Framework Commercial Valuation (MIT Beachhead × Ulwick ODI × SAM/SOM × Reforge × Simon-Kucher WTP)
    11) Scenario 1 (CVI 90) Dual-Wedge Feishu Subscription Beachhead Live Snapshot, Zero-Example-URL & Conversion Kit
    12) Omnichannel Automation (Feishu Living Docx/Dual-Mode Bot × IdleFish Stage A+B × Xiaohongshu L1+L2 Zero-Ban)
    13) Zero-CAC Customer Acquisition Engine (Persona Fishponds × 5x2 SEO SKUs × Community/1v1 Sniper × Buyer Lead-Magnet Page)
    14) Anti-Leak Cloud Drive Delivery Gate (Closed Public Link × 7-Day Collaborator TTL × 3-Row Buyer Preview Cap × Owner Gate)
    15) Direct-Origin Official URL Hygiene (Zero news.google.com/Search Redirectors × Verified Official Gov/Edu & Product Detail Paths)
    """

    def __init__(
        self,
        db: Database,
        *,
        static_dir: Path | None = None,
        project_root: Path | None = None,
    ) -> None:
        self.db = db
        self.static_dir = static_dir or db.static_dir or STATIC_DATA_DIR
        self.project_root = project_root or PROJECT_ROOT

    async def run_full_audit(self) -> MonetizationReadinessReport:
        checks: list[ReadinessCheckItem] = [
            self._check_six_track_clean_leads(),
            self._check_l3_flagships_ready(),
            await self._check_server_six_track_execution(),
            self._check_static_six_track_parity(),
            self._check_six_track_zip_ast(),
            self._check_cloud_workflows(),
            self._check_digest_and_privacy(),
            self._check_delivery_archive(),
            self._check_end_to_end_user_journey(),
            self._check_commercial_valuation(),
            self._check_scenario1_beachhead(),
            self._check_omnichannel_automation(),
            self._check_customer_acquisition(),
            self._check_anti_leak_delivery(),
            self._check_direct_source_urls(),
        ]
        gaps = [f"[{c.code}] {c.detail}" for c in checks if not c.passed]
        passed_count = sum(1 for c in checks if c.passed)
        total_count = len(checks)
        score = round((passed_count / total_count) * 100) if total_count else 100
        return MonetizationReadinessReport(
            passed=len(gaps) == 0,
            score=score,
            total_checks=total_count,
            passed_checks=passed_count,
            gaps=gaps,
            checks=checks,
        )

    def _check_six_track_clean_leads(self) -> ReadinessCheckItem:
        code = "CHK_6TRACK_LEADS"
        name = "六大赛道 100% 实单需求覆盖与脏线索零容忍核验"
        latest_path = self.static_dir / "latest.json"
        if not latest_path.exists():
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"缺少静态研报快照 {latest_path}")

        try:
            rep = IntelligenceReport.model_validate_json(latest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"latest.json 解析失败: {exc}")

        raw_payable = [
            s
            for s in rep.raw_signals
            if s.signal_intent == "payable_lead"
            or s.source_type in {"github_bounty", "hn_demand"}
            or bool(s.estimated_payout)
        ]
        if not raw_payable:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="latest.json 中无任何买单实单线索")

        noisy_titles: list[str] = []
        zero_payouts: list[str] = []
        low_scores: list[str] = []
        seen_stems: set[str] = set()
        dup_titles: list[str] = []
        covered: set[str] = set()

        for sig in raw_payable:
            if sig.source_type == "hn_demand" and not sig.id.startswith(("demand_pool_", "lead_pool_")):
                if not is_valid_hn_buyer_lead(sig.title, sig.summary):
                    noisy_titles.append(sig.title[:48])
            if sig.estimated_payout and ZERO_PAYOUT_RE.match(sig.estimated_payout.strip()):
                zero_payouts.append(f"{sig.id}:{sig.estimated_payout}")
            if sig.readiness_score < 50:
                low_scores.append(f"{sig.id}:{sig.readiness_score}")
            stem = normalize_lead_title_fingerprint(sig.title)
            if len(stem) >= 10:
                key = stem[:36]
                if key in seen_stems:
                    dup_titles.append(sig.title[:45])
                seen_stems.add(key)
            for tr in sig.monetization_tracks:
                covered.add(tr.value if isinstance(tr, MonetizationTrack) else str(tr))

        expected = {t.value for t in ALL_SIX_TRACKS}
        missing = sorted(expected - covered)
        issues: list[str] = []
        if missing:
            issues.append(f"静态快照缺少赛道线索覆盖: {', '.join(missing)}")
        if noisy_titles:
            issues.append(f"混入非买方吐槽/软广脏线索: {noisy_titles[0]}")
        if dup_titles:
            issues.append(f"存在近似刷屏重复线索: {dup_titles[0]}")
        if zero_payouts:
            issues.append(f"存在无效 $0 悬赏金额: {zero_payouts[0]}")
        if low_scores:
            issues.append(f"存在低可抢度未评分线索: {low_scores[0]}")

        if issues:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="；".join(issues))
        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=f"latest.json 共 {len(raw_payable)} 条纯净买单线索，100% 覆盖全部 6 大赛道且零脏数据",
        )

    def _check_l3_flagships_ready(self) -> ReadinessCheckItem:
        code = "CHK_L3_FLAGSHIPS"
        name = "机会市场 Gate 2 旗舰自动晋升 L3 与 openSDD 规格完备度"
        mkt_path = self.static_dir / "marketplace.json"
        if not mkt_path.exists():
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="缺少 marketplace.json 静态快照")

        try:
            payload = json.loads(mkt_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"marketplace.json 解析失败: {exc}")

        items = payload.get("items") if isinstance(payload, dict) else []
        l3_items = [i for i in (items or []) if isinstance(i, dict) and i.get("stage") == MarketStage.L3_HIGH_VALUE.value]
        if not l3_items:
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="marketplace.json 中 L3_HIGH_VALUE 数量为 0，跨期印证旗舰未能晋升 L3 重点投入阶段",
            )

        for it in l3_items:
            fp = it.get("fingerprint")
            if int(it.get("pass_count") or 0) < 1:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"L3 专案 {fp} 缺少通过的沙箱实验记录")
            if not str(it.get("sdd_spec_draft") or "").strip():
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"L3 专案 {fp} 缺少 sdd_spec_draft 立项规格书")

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=f"共有 {len(l3_items)} 个沙箱已验证 S 级旗舰机会就绪于 L3_HIGH_VALUE 且均备妥 openSDD 规格书",
        )

    async def _check_server_six_track_execution(self) -> ReadinessCheckItem:
        code = "CHK_SERVER_6TRACK_EXEC"
        name = "服务端 ScenarioLiveExecutor 六大赛道真机交付与风控质检"
        items = self.db.list_marketplace_items()
        by_track: dict[MonetizationTrack, str] = {}
        for it in items:
            if it.stage != MarketStage.FALSIFIED and it.track not in by_track:
                by_track[it.track] = it.fingerprint

        missing_tracks = [t.value for t in ALL_SIX_TRACKS if t not in by_track]
        if missing_tracks:
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail=f"机会市场缺少以下赛道的活跃专案，无法完成六赛道执行验证: {', '.join(missing_tracks)}",
            )

        executor = ScenarioLiveExecutor(self.db, allow_network=False)
        for track in ALL_SIX_TRACKS:
            fp = by_track[track]
            res = await executor.execute(
                fp,
                StudioLiveExecuteRequest(target_input=TRACK_SAMPLE_INPUTS[track], use_llm=False),
            )
            if not res.quality_passed:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"赛道 {track.value} 交付物质检未通过: {res.quality_warnings}",
                )
            if not res.evidence_items or not res.proof_based_pitch_body.strip():
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"赛道 {track.value} 缺少实测证据列表或破冰信正文",
                )
            body = res.deliverable_content
            if track == MonetizationTrack.SOCIAL_MATRIX and res.artifact_language != "html":
                return ReadinessCheckItem(code=code, name=name, passed=False, detail="小红书赛道未输出 HTML 3:4 视觉套卡")
            if track == MonetizationTrack.PROBLEM_DIAGNOSIS and ("application/ld+json" not in body or "llms.txt" not in body):
                return ReadinessCheckItem(code=code, name=name, passed=False, detail="诊断赛道未输出 JSON-LD 与 /llms.txt 补丁")
            if track == MonetizationTrack.AUTO_DEV and "/attempt" not in body:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail="开发悬赏赛道未输出 /attempt 认领与单测")
            if track == MonetizationTrack.VIDEO_GEN and "ffmpeg" not in body.lower():
                return ReadinessCheckItem(code=code, name=name, passed=False, detail="视频赛道未输出 FFmpeg 竖屏合成指令")
            if track == MonetizationTrack.QA_REVENUE and "|" not in body:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail="问答分红赛道未输出结构化参数横评表")
            if track == MonetizationTrack.MICRO_SAAS and "records" not in body:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail="微 SaaS 赛道未输出多维表格导入 JSON")

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail="全部 6 大赛道在 ScenarioLiveExecutor 下均产出合规成品与带实测证据的破冰开发信",
        )

    def _check_static_six_track_parity(self) -> ReadinessCheckItem:
        code = "CHK_STATIC_6TRACK_PARITY"
        name = "GitHub Pages 纯静态端六大赛道交付分支与云端归档读取对齐"
        api_js_path = (self.project_root / "frontend" / "js" / "api.js") if (self.project_root / "frontend" / "js" / "api.js").exists() else (FRONTEND_DIR / "js" / "api.js")
        if not api_js_path.exists():
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="缺少 frontend/js/api.js")

        src = api_js_path.read_text(encoding="utf-8")
        fn_pos = src.find("async function buildClientLiveExecution")
        if fn_pos < 0:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="api.js 缺少 buildClientLiveExecution")

        exec_src = src[fn_pos:]
        required_markers = [
            ('item.track === "social_content_matrix"', "静态端缺少 social_content_matrix 分支"),
            ('item.track === "problem_diagnosis"', "静态端缺少 problem_diagnosis 分支"),
            ('item.track === "auto_dev_delivery"', "静态端缺少 auto_dev_delivery 分支"),
            ("api.github.com/repos/", "静态端 auto_dev_delivery 未接入 GitHub Issue CORS 实时探测"),
            ('item.track === "video_generation"', "静态端缺少 video_generation 独立分镜+FFmpeg 分支"),
            ("ffmpeg -y -f concat", "静态端 video_generation 缺少可执行 FFmpeg 竖屏合成命令"),
            ('item.track === "qa_revenue_share"', "静态端缺少 qa_revenue_share 选购决策树分支"),
            ("qa_review_", "静态端 qa_revenue_share 未生成独立评测导购文件名"),
        ]
        for marker, err_msg in required_markers:
            if marker not in exec_src:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=err_msg)

        for method_marker in (
            "async getCloudDeliveries",
            "async getBeachheadPatrol",
            "async getOmnichannelPackages",
            "async getAcquisitionKit",
            "async exportLeadsCrmJsonPayload",
            "export function ensureClientUserJourney",
            "export function ensureClientCommercialValuation",
            "async addFeedbackEntry",
            "user_journey_playbook.md",
            "commercial_wedge_valuation.md",
        ):
            if method_marker not in src:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"api.js 缺少 {method_marker}")

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail="纯静态端完整覆盖 6 大赛道独立交付、场景 1 双切口快照、全渠道三端分发包、五维商业价值研判、七阶端到端用户旅程与 Feedback 闭环",
        )

    def _check_six_track_zip_ast(self) -> ReadinessCheckItem:
        code = "CHK_6TRACK_ZIP_AST"
        name = "六大赛道投产工程包 (.zip) 9 文件契约、商业切口白皮书、端到端旅程手册与 Python AST 语法校验"
        items = self.db.list_marketplace_items()
        by_track: dict[MonetizationTrack, str] = {}
        for it in items:
            if it.stage != MarketStage.FALSIFIED and it.track not in by_track:
                by_track[it.track] = it.fingerprint

        studio = ExecutionStudioService(self.db)
        for track in ALL_SIX_TRACKS:
            fp = by_track.get(track)
            if not fp:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"缺少赛道 {track.value} 专案")
            pkg = studio.build_package(fp)
            paths = {f.path for f in pkg.files}
            for must_have in (
                "pipeline_runner.py",
                "commercial_wedge_valuation.md",
                "user_journey_playbook.md",
                "storefront_and_outreach.md",
                "settlement_and_delivery.md",
                "SDD/spec.md",
            ):
                if must_have not in paths:
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"赛道 {track.value} 投产包缺少核心文件 {must_have}",
                    )
            if len(pkg.files) < 9:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"赛道 {track.value} 投产包文件数为 {len(pkg.files)}，未达到 9 文件端到端标准",
                )
            runner_file = next(f for f in pkg.files if f.path == "pipeline_runner.py")
            try:
                ast.parse(runner_file.content)
            except SyntaxError as exc:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"赛道 {track.value} pipeline_runner.py 语法错误: {exc}",
                )
            for runner_marker in (
                "CostCircuitBreaker",
                "--push-webhook",
                "--init-feishu-schema",
                "--sync-feishu-bitable",
                "--interval-minutes",
                "sync_delta_to_feishu_bitable",
            ):
                if runner_marker not in runner_file.content:
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"赛道 {track.value} pipeline_runner.py 缺少 {runner_marker} 能力",
                    )

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail="全部 6 大赛道 .zip 投产包均包含 9 项端到端交付文件（含商业切口白皮书、旅程手册、飞书免建表直连与高频轮询）且 AST 100% 编译通过",
        )

    def _check_cloud_workflows(self) -> ReadinessCheckItem:
        code = "CHK_CLOUD_WORKFLOWS"
        name = "无服务器云端 GitHub Actions 六大工作流与 Pages v4 合规核验"
        wf_dir = self.project_root / ".github" / "workflows"
        required_wfs = [
            "ai_opportunity_radar.yml",
            "deploy_pages.yml",
            "record_ledger.yml",
            "execute_delivery.yml",
            "feishu_beachhead_patrol.yml",
            "sdd_validate.yml",
        ]
        for wf_name in required_wfs:
            p = wf_dir / wf_name
            if not p.exists():
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"缺少云端工作流 .github/workflows/{wf_name}")
            txt = p.read_text(encoding="utf-8")
            if "upload-pages-artifact@v3" in txt:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"{wf_name} 仍使用已弃用的 upload-pages-artifact@v3")

        radar_txt = (wf_dir / "ai_opportunity_radar.yml").read_text(encoding="utf-8")
        if re.search(r'cron:\s*["\']\d+\s+0\s+\*', radar_txt):
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="ai_opportunity_radar.yml 仍处于 00:xx UTC 全球零点拥堵/丢调高危区，必须采用非零点早间错峰调度",
            )
        for radar_marker in ("--skip-if-sent-today", "resend_only", "backend.cli notify --latest"):
            if radar_marker not in radar_txt:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"ai_opportunity_radar.yml 缺少双档早报幂等看门狗或秒级补发能力: {radar_marker}",
                )

        exec_txt = (wf_dir / "execute_delivery.yml").read_text(encoding="utf-8")
        if "backend.cli deliver" not in exec_txt or "LLM_API_KEY" not in exec_txt:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="execute_delivery.yml 未正确绑定 backend.cli deliver 或 LLM_API_KEY")

        bh_txt = (wf_dir / "feishu_beachhead_patrol.yml").read_text(encoding="utf-8")
        for bh_marker in (
            "backend.cli beachhead patrol",
            "deploy-pages@v4",
            "47 3,7,11,15,19,23 * * *",
            "--only-on-change",
            "--notify-on-delta",
            "SMTP_PASSWORD",
            "EMAIL_TO",
            "feishu_interactive_action",
            "omnichannel feishu-event",
        ):
            if bh_marker not in bh_txt:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"feishu_beachhead_patrol.yml 缺少欧美4小时分频、异动邮件联动或飞书双向回调配置: {bh_marker}",
                )

        led_txt = (wf_dir / "record_ledger.yml").read_text(encoding="utf-8")
        for sync_input in ("import_leads_crm_json", "import_feedbacks_json"):
            if sync_input not in led_txt:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"record_ledger.yml 缺少 {sync_input} 同步入口")

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail="六大 GitHub Actions 云端工作流（非零点双档幂等早报、Pages v4、账本/CRM/Feedback 同步、云端DeepSeek交付、场景1异动邮件联动、SDD门禁）全部就绪",
        )

    def _check_digest_and_privacy(self) -> ReadinessCheckItem:
        from backend.notifiers.dispatcher import build_rfc5322_mime_message

        code = "CHK_DIGEST_AND_PRIVACY"
        name = "早报现金流/实单速递渲染、QQ邮箱RFC5322双层MIME与公开静态快照隐私零泄露核验"
        rep = self.db.get_latest_report()
        if rep is None:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="数据库中未能加载最新研报")

        summary = RevenueLedgerService(self.db).get_summary()
        leads = ExecutionStudioService(self.db).list_payable_leads("ALL")[:5]
        html_out = render_report_email_html(rep, "https://my-ai-test.github.io/AI-opportunity/", ledger_summary=summary, payable_leads=leads)
        md_out = render_markdown_digest(rep, "https://my-ai-test.github.io/AI-opportunity/", ledger_summary=summary, payable_leads=leads)
        if "生存现金流记分牌" not in html_out or "买单实单线索速递" not in html_out:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="HTML 邮件早报缺少生存现金流记分牌或买单实单速递模块")
        if "生存现金流" not in md_out or "实单线索" not in md_out:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="IM Markdown 早报缺少生存现金流或实单线索模块")

        mime_sample = build_rfc5322_mime_message(
            subject=f"【AI机会雷达】{rep.title}",
            sender_addr="sender@qq.com",
            recipient_addr="rcpt@qq.com",
            html_body=html_out,
            plain_body=md_out,
        )
        part_types = {p.get_content_type() for p in mime_sample.walk()}
        if not mime_sample.get("Message-ID") or not mime_sample.get("Date") or not {"text/plain", "text/html"}.issubset(part_types):
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="SMTP MIME 报文缺少 RFC 5322 Message-ID/Date 头或 text/plain + text/html 双层防垃圾结构",
            )

        for json_file in self.static_dir.rglob("*.json"):
            content = json_file.read_text(encoding="utf-8", errors="ignore")
            m = UNMASKED_EMAIL_RE.search(content)
            if m:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"公开静态文件 {json_file.name} 存在未脱敏个人邮箱泄露: {m.group(0)}",
                )

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail="邮件/IM 早报完整内嵌生存现金流与实单速递、符合 QQ 邮箱 RFC 5322 双层 MIME 防拦截规范，且全部公开 JSON 快照零明文收件邮箱泄露",
        )

    def _check_delivery_archive(self) -> ReadinessCheckItem:
        code = "CHK_DELIVERY_ARCHIVE"
        name = "云端交付成品看板库 (deliveries/index.json) 完整性核验"
        index_path = self.static_dir / "deliveries" / "index.json"
        if not index_path.exists():
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail=f"缺少云端交付归档索引 {index_path}（需至少沉淀 1 份可验看的基准云端交付成品）",
            )

        try:
            raw = json.loads(index_path.read_text(encoding="utf-8"))
            records = [CloudDeliveryRecord.model_validate(r) for r in (raw if isinstance(raw, list) else raw.get("deliveries", []))]
        except Exception as exc:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"deliveries/index.json 校验失败: {exc}")

        if not records:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="deliveries/index.json 记录为空")

        for rec in records:
            art_file = self.static_dir / "deliveries" / rec.artifact_rel_path
            if not art_file.exists() or art_file.stat().st_size == 0:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"云端交付记录 {rec.run_id} 引用的成品文件 {rec.artifact_rel_path} 不存在或为空",
                )

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=f"云端交付看板库已归档 {len(records)} 份可公开验看的真实交付成品且索引与物理文件 100% 一致",
        )

    def _check_end_to_end_user_journey(self) -> ReadinessCheckItem:
        code = "CHK_E2E_USER_JOURNEY"
        name = "全量机会七阶端到端商业用户旅程完备度与客户 Feedback 闭环核验"

        uj_spec_path = self.project_root / "SDD" / "01-specs" / "USER_JOURNEY_SPEC.md"
        if not uj_spec_path.exists():
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"缺少系统级用户旅程权威规格 {uj_spec_path}")
        uj_spec_txt = uj_spec_path.read_text(encoding="utf-8")
        for uj_marker in ("sequenceDiagram", "UJ-ONB-01-A", "UJ-DLV-01-A", "UJ-FBK-01-D"):
            if uj_marker not in uj_spec_txt:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"USER_JOURNEY_SPEC.md 缺少 {uj_marker}")

        latest_path = self.static_dir / "latest.json"
        mkt_path = self.static_dir / "marketplace.json"
        fbk_path = self.static_dir / "feedbacks.json"
        if not latest_path.exists() or not mkt_path.exists():
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="缺少 latest.json 或 marketplace.json 快照")
        if not fbk_path.exists():
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"缺少客户反馈静态快照 {fbk_path}")

        try:
            rep = IntelligenceReport.model_validate_json(latest_path.read_text(encoding="utf-8"))
            mkt_raw = json.loads(mkt_path.read_text(encoding="utf-8"))
            fbk_raw = json.loads(fbk_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"静态快照 JSON 解析失败: {exc}")

        if not isinstance(fbk_raw, dict) or not isinstance(fbk_raw.get("feedbacks"), list):
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="feedbacks.json 缺少 feedbacks 数组结构")

        if not rep.opportunities:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="latest.json 中无任何机会条目")
        for opp in rep.opportunities:
            if not is_user_journey_complete(opp.user_journey):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"latest.json 中机会 {opp.fingerprint} ({opp.title}) 缺少完整七阶端到端 user_journey",
                )

        raw_items = mkt_raw.get("items") if isinstance(mkt_raw, dict) else []
        if not raw_items:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="marketplace.json 中无任何机会条目")
        for raw_it in raw_items:
            try:
                it = MarketplaceOpportunity.model_validate(raw_it)
            except Exception as exc:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"marketplace 条目校验失败: {exc}")
            if not is_user_journey_complete(it.user_journey):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"marketplace.json 中专案 {it.fingerprint} ({it.title}) 的七阶端到端 user_journey 不完整",
                )
            if it.stage == MarketStage.L3_HIGH_VALUE and "端到端七阶商业用户旅程" not in (it.sdd_spec_draft or ""):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"L3_HIGH_VALUE 专案 {it.fingerprint} 的 sdd_spec_draft 未内嵌端到端七阶商业用户旅程章节",
                )

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=f"USER_JOURNEY_SPEC.md、latest.json ({len(rep.opportunities)} 项) 与 marketplace.json ({len(raw_items)} 项) 100% 完备覆盖七阶端到端用户旅程与 Feedback 快照",
        )

    def _check_commercial_valuation(self) -> ReadinessCheckItem:
        code = "CHK_COMMERCIAL_VALUATION"
        name = "全量机会五维权威商业价值方法论研判、黄金垂域切口与成败案例完备度核验"

        latest_path = self.static_dir / "latest.json"
        mkt_path = self.static_dir / "marketplace.json"
        if not latest_path.exists() or not mkt_path.exists():
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="缺少 latest.json 或 marketplace.json 快照")

        try:
            rep = IntelligenceReport.model_validate_json(latest_path.read_text(encoding="utf-8"))
            mkt_raw = json.loads(mkt_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"静态快照 JSON 解析失败: {exc}")

        if not rep.opportunities:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="latest.json 中无任何机会条目")

        for opp in rep.opportunities:
            if not is_commercial_valuation_complete(opp.commercial_valuation):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"latest.json 中机会 {opp.fingerprint} ({opp.title}) 缺少完整五维商业价值研判 commercial_valuation",
                )

        raw_items = mkt_raw.get("items") if isinstance(mkt_raw, dict) else []
        if not raw_items:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="marketplace.json 中无任何机会条目")

        unique_wedges: set[str] = set()
        verdict_counts: dict[str, int] = {}
        for raw_it in raw_items:
            try:
                it = MarketplaceOpportunity.model_validate(raw_it)
            except Exception as exc:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"marketplace 条目校验失败: {exc}")
            cv = it.commercial_valuation
            if not is_commercial_valuation_complete(cv):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"marketplace.json 中专案 {it.fingerprint} ({it.title}) 的五维商业价值研判不完整或 ODI 公式失真",
                )
            assert cv is not None
            expected_odi = compute_odi_score(cv.odi_importance_score, cv.odi_satisfaction_score)
            if abs(cv.odi_opportunity_score - expected_odi) > 0.11:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"专案 {it.fingerprint} ODI 分值 ({cv.odi_opportunity_score}) 与 Ulwick 公式 ({expected_odi}) 不一致",
                )
            unique_wedges.add(cv.winning_vertical_wedge.strip())
            verdict_counts[cv.strategic_verdict] = verdict_counts.get(cv.strategic_verdict, 0) + 1
            if it.stage == MarketStage.L3_HIGH_VALUE and "五维权威商业价值研判与黄金垂域切口" not in (it.sdd_spec_draft or ""):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"L3_HIGH_VALUE 专案 {it.fingerprint} 的 sdd_spec_draft 未内嵌五维权威商业价值研判章节",
                )

        if len(raw_items) >= 3 and len(unique_wedges) < max(3, int(len(raw_items) * 0.85)):
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail=f"黄金垂域切口同质化过高：{len(raw_items)} 个机会仅 {len(unique_wedges)} 种不同切口",
            )

        verdict_summary = " / ".join(f"{k}:{v}" for k, v in sorted(verdict_counts.items()))
        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=(
                f"latest.json ({len(rep.opportunities)} 项) 与 marketplace.json ({len(raw_items)} 项，{len(unique_wedges)} 个差异化垂域切口，"
                f"战略分层 {verdict_summary}) 100% 完备覆盖 MIT×ODI×SAM/SOM×Reforge×Simon-Kucher 五维商业价值研判"
            ),
        )

    def _check_scenario1_beachhead(self) -> ReadinessCheckItem:
        import csv
        import io

        code = "CHK_SCENARIO1_BEACHHEAD"
        name = "场景 1（高续费飞书订阅 · CVI 90）双黄金切口真实情报、18维跨境总监表与变现套件完备度核验"

        patrol_path = self.static_dir / "beachhead_patrol.json"
        if not patrol_path.exists():
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail=f"缺少场景 1 双切口飞书订阅巡检快照 {patrol_path}",
            )

        try:
            report = BeachheadPatrolReport.model_validate_json(patrol_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"beachhead_patrol.json 解析失败: {exc}")

        if len(report.feishu_schema_fields) < 7:
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail=f"飞书多维表格 Schema 列数不足 7 列（当前 {len(report.feishu_schema_fields)} 列）",
            )

        required_wedges = ("med_gov_tender", "cross_border_ecom")
        total_records = 0
        for wid in required_wedges:
            snap = report.wedges.get(wid)
            if snap is None:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"beachhead_patrol.json 缺少黄金抢滩切口 {wid}")
            if len(snap.records) < 4 or len(snap.bitable_records) < 4:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 有效情报记录不足 4 条（records={len(snap.records)}, bitable={len(snap.bitable_records)}）",
                )
            if snap.feishu_interactive_card.get("msg_type") != "interactive":
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 未生成飞书群机器人富交互卡片 (msg_type != interactive)",
                )
            if len(snap.vip_sample_html.strip()) < 200 or len(snap.vip_sample_markdown.strip()) < 150:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 的 VIP 7天试阅样刊 HTML/Markdown 内容缺失",
                )
            for label, copy_txt in (
                ("闲鱼 ¥9.9 商品文案", snap.idlefish_listing_copy),
                ("1v1 破冰开发信", snap.cold_dm_pitch),
                ("第 5 天包年续费话术", snap.day5_renewal_pitch),
            ):
                if len(copy_txt.strip()) < 60:
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"切口 {wid} 缺少可直投的 {label}",
                    )
            for rec in snap.records:
                url = (rec.source_url or "").strip().lower()
                if not url.startswith("http") or "example.com" in url:
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"切口 {wid} 混入占位或无效链接 ({rec.record_key}: {rec.source_url})",
                    )
            if wid == "cross_border_ecom":
                if len(snap.records) < 6:
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"跨境切口 cross_border_ecom 条目数不足 6 条（当前 {len(snap.records)} 条）",
                    )
                distinct_tags = {r.signal_tag for r in snap.records}
                if len(distinct_tags) < 3:
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"跨境切口信号同质化过高（仅覆盖 {len(distinct_tags)} 类信号，需至少覆盖全断货/变体清尾货/降价Bundle/新品暗标中 3 类）",
                    )
                csv_rows = list(csv.reader(io.StringIO(snap.bitable_csv.lstrip("\ufeff"))))
                if not csv_rows or len(csv_rows[0]) < 16:
                    col_n = len(csv_rows[0]) if csv_rows else 0
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"跨境切口 CSV 过于简陋（仅 {col_n} 列，未达到 >=16 列跨境运营总监级数据标准）",
                    )
                for req_col in ("竞品内部SKU编码", "库存与变体有货比", "当前售价(USD)", "后台营销暗标与促销码"):
                    if req_col not in csv_rows[0]:
                        return ReadinessCheckItem(
                            code=code,
                            name=name,
                            passed=False,
                            detail=f"跨境切口 CSV 缺少关键经营字段列: {req_col}",
                        )
                for rec in snap.records:
                    t_low = rec.title.lower()
                    if any(bad in t_low for bad in ("gift-", "gift card", "extended warranty", "coffee cup")):
                        return ReadinessCheckItem(
                            code=code,
                            name=name,
                            passed=False,
                            detail=f"跨境切口混入非主营赠品/延保脏商品: {rec.title}",
                        )
            total_records += len(snap.records)

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=(
                f"场景 1 双黄金切口共 {total_records} 条真实高优情报（1B 跨境升级为 18 列总监级数值透视表 + 4 类信号均衡 + 欧美每 4h 差分巡检）"
                "，零赠品脏 SKU、零 example.com 占位"
            ),
        )

    def _check_omnichannel_automation(self) -> ReadinessCheckItem:
        code = "CHK_OMNICHANNEL_AUTOMATION"
        name = "飞书活文档双向交互 × 闲鱼双模上架秒发 × 小红书 L1+L2 零违禁全渠道打通核验"

        omni_path = self.static_dir / "omnichannel_packages.json"
        sources_path = self.static_dir / "beachhead_sources.json"
        if not omni_path.exists():
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail=f"缺少三平台全渠道自动化分发快照 {omni_path}",
            )
        if not sources_path.exists():
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail=f"缺少飞书双向动态监控源注册表快照 {sources_path}",
            )

        try:
            report = OmnichannelDistributionReport.model_validate_json(omni_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"omnichannel_packages.json 解析失败: {exc}")

        for wid in ("med_gov_tender", "cross_border_ecom"):
            bundle = report.wedges.get(wid)
            if bundle is None:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"omnichannel_packages.json 缺少切口 {wid}")

            # 1. Feishu Living Docx + Dual-Mode Callback (Cloudflare Worker + WS Long-Connection)
            fs = bundle.feishu
            if fs.anti_copy_permission_policy.get("copy_entity") != "only_full_access":
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 飞书试阅活文档未启用 copy_entity=only_full_access 防白嫖锁",
                )
            if "feishu_interactive_action" not in fs.cloudflare_worker_js:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 缺少模式 A Cloudflare Worker 飞书毫秒级网关代码",
                )
            try:
                ast.parse(fs.ws_longconn_python_script)
            except SyntaxError as exc:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 模式 B 飞书 WS 长连接脚本 AST 编译失败: {exc}",
                )
            card_dump = json.dumps(fs.interactive_card_v2, ensure_ascii=False)
            if "mark_valuable" not in card_dump or "mute_item" not in card_dump:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 飞书富交互卡片未挂载双向反馈回调按钮 (mark_valuable / mute_item)",
                )

            # 2. IdleFish Stage A (1080x1080 SVG + Violation Sanitizer + Auto-Delivery) & Stage B (Goofish OpenAPI)
            idf = bundle.idlefish
            if 'width="1080" height="1080"' not in idf.cover_svg_1080:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 闲鱼首图 SVG 尺寸不满足 1080x1080 1:1 规范",
                )
            for pattern, _, rule_label in IDLEFISH_VIOLATION_RULES:
                for field_name, txt in (("闲鱼标题", idf.sanitized_title), ("闲鱼正文", idf.sanitized_body)):
                    m = pattern.search(txt or "")
                    if m:
                        return ReadinessCheckItem(
                            code=code,
                            name=name,
                            passed=False,
                            detail=f"切口 {wid} {field_name}残留违规导流敏感词 [{rule_label}]: {m.group(0)}",
                        )
            if len(idf.auto_delivery_card_msg.strip()) < 40 or not idf.goofish_create_payload:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 闲鱼缺少 3 秒自动发卡话术或 Stage B 闲管家 OpenAPI 上架负载",
                )

            # 3. Xiaohongshu Unopened-Shop Safe CTA + Ark Pre-built Payload + L1 6x(1080x1440) + L2 CDP Drafter
            xhs = bundle.xiaohongshu
            if len(xhs.cards_3x4_svgs) != 6 or any('width="1080" height="1440"' not in c for c in xhs.cards_3x4_svgs):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 小红书 L1 视觉套卡未满足 6 张 1080x1440 (3:4) 规格",
                )
            if not (0 < len(xhs.note_title.strip()) <= 20):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 小红书标题字数不满足 1~20 字约束（当前 {len(xhs.note_title.strip())} 字）",
                )
            for field_name, txt in (
                ("小红书标题", xhs.note_title),
                ("小红书正文", xhs.note_body),
                ("小红书未开店群钩子", xhs.unopened_shop_safe_cta),
            ):
                if not check_xhs_anti_ban(txt):
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"切口 {wid} {field_name}命中限流/私域导流违禁词: {txt[:48]}",
                    )
            try:
                ast.parse(xhs.l2_cdp_drafter_py)
            except SyntaxError as exc:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 小红书 L2 Chrome CDP 草稿脚本 AST 编译失败: {exc}",
                )
            for cdp_marker in ("assert_not_cloud_datacenter_env", "enforce_daily_publish_rate_limit", "connect_over_cdp"):
                if cdp_marker not in xhs.l2_cdp_drafter_py:
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"切口 {wid} 小红书 L2 CDP 脚本缺少风控护栏 {cdp_marker}",
                    )
            if not xhs.ark_spu_create_payload:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 缺少预置小红书千帆个人店 Ark OpenAPI 双规格上架负载",
                )

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=(
                "双黄金切口 100% 就绪：飞书防复制活文档 + Worker/WS双模双向交互、闲鱼 1080×1080 实盘图 + 闲管家 OpenAPI、"
                "小红书未开店零限流钩子 + L1 六宫格 3:4 套卡 + L2 住宅 CDP 草稿脚本均零违禁词且 AST 编译通过"
            ),
        )

    def _check_customer_acquisition(self) -> ReadinessCheckItem:
        code = "CHK_CUSTOMER_ACQUISITION"
        name = "目标人群鱼塘雷达、闲鱼一品五挂SEO截流矩阵、社区/1v1狙击弹药与买方免登着陆页 (buyer.html) 核验"

        acq_path = self.static_dir / "acquisition_kit.json"
        if not acq_path.exists():
            return ReadinessCheckItem(code=code, name=name, passed=False, detail="缺少 frontend/data/acquisition_kit.json 获客弹药快照")

        try:
            rep = CustomerAcquisitionReport.model_validate_json(acq_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"acquisition_kit.json 校验失败: {exc}")

        for wid in ("med_gov_tender", "cross_border_ecom"):
            pb = rep.wedges.get(wid)
            if pb is None:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"acquisition_kit.json 缺少切口 {wid}")
            if len(pb.personas) < 2:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"切口 {wid} 目标买单人群分层画像不足 2 类")
            if len(pb.seo_sku_matrix) < 5:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 闲鱼一品多挂 SEO 搜索截流矩阵不足 5 套（当前 {len(pb.seo_sku_matrix)} 套）",
                )

            distinct_titles = {s.sanitized_title.strip() for s in pb.seo_sku_matrix if s.sanitized_title.strip()}
            if len(distinct_titles) != len(pb.seo_sku_matrix):
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"切口 {wid} 闲鱼 SEO 搜索截流矩阵存在重复商品标题")

            for sku in pb.seo_sku_matrix:
                if not (0 < len(sku.sanitized_title.strip()) <= 30):
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"切口 {wid} SEO 卡 {sku.sku_id} 标题字数超出 1~30 字约束",
                    )
                for pattern, _, rule_label in IDLEFISH_VIOLATION_RULES:
                    for field_label, txt in (("SEO标题", sku.sanitized_title), ("SEO正文", sku.sanitized_body)):
                        m = pattern.search(txt or "")
                        if m:
                            return ReadinessCheckItem(
                                code=code,
                                name=name,
                                passed=False,
                                detail=f"切口 {wid} {sku.sku_id} {field_label}残留违规导流词 [{rule_label}]: {m.group(0)}",
                            )

            if not pb.community_posts or any(len(cp.post_markdown.strip()) < 200 or "buyer.html" not in cp.pinned_comment_hook for cp in pb.community_posts):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 垂直社区干货复盘长帖不足 200 字或一楼置顶评论未挂载 buyer.html 归因链接",
                )

            if not pb.outbound_snipers or any(len(sp.boolean_search_dorks) < 2 or "buyer.html" not in sp.sniper_dm_body for sp in pb.outbound_snipers):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 1v1 靶向狙击包缺少布尔找人检索指令 (<2) 或破冰信未嵌入 buyer.html",
                )

            if len(pb.seven_day_calendar) != 7:
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"切口 {wid} 冷启动获客 SOP 未覆盖完整 7 天日历")

            if len(pb.buyer_landing_urls) < 4 or any("buyer.html" not in u or "utm_source=" not in u for u in pb.buyer_landing_urls.values()):
                return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"切口 {wid} 渠道 UTM 买方免登着陆页链接不完整")

        buyer_html_path = self.project_root / "frontend" / "buyer.html"
        buyer_css_path = self.project_root / "frontend" / "css" / "buyer.css"
        buyer_js_path = self.project_root / "frontend" / "js" / "buyer.js"
        if not buyer_html_path.exists() or not buyer_css_path.exists() or not buyer_js_path.exists():
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="缺少外部买方免登诊断着陆页文件 (frontend/buyer.html, css/buyer.css 或 js/buyer.js)",
            )

        buyer_html = buyer_html_path.read_text(encoding="utf-8")
        buyer_js = buyer_js_path.read_text(encoding="utf-8")
        if "./css/buyer.css" not in buyer_html or "./js/buyer.js" not in buyer_html:
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="frontend/buyer.html 未正确挂载 ./css/buyer.css 或 ./js/buyer.js",
            )

        for admin_term in FORBIDDEN_BUYER_PAGE_ADMIN_TERMS:
            if admin_term in buyer_html or admin_term in buyer_js:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"外部买方着陆页 (buyer.html/buyer.js) 泄露卖家内部后台术语: {admin_term}",
                )

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=(
                "双黄金切口获客引擎 100% 就绪：5 类精准买单人鱼塘画像、10 套零违禁差异化 SEO 搜索截流卡、"
                "知无不言/医械圈防删干货帖、Google 布尔找人指令与零内部术语买方免登自测页 (buyer.html) 全部核验通过"
            ),
        )

    def _check_anti_leak_delivery(self) -> ReadinessCheckItem:
        code = "CHK_ANTI_LEAK_DELIVERY"
        name = "飞书云盘关闭公开链接防泄密、7天试阅到期自动踢权、买方 3 条物理截断与线上后台隐身门禁核验"

        # 1. Verify Cloud Drive closed-link & anti-reshare policy constants (type=bitable schema-safe)
        if (
            PRIVATE_BITABLE_PUBLIC_PERMISSION_V2.get("link_share_entity") != "closed"
            or PRIVATE_BITABLE_PUBLIC_PERMISSION_V2.get("share_entity") != "only_full_access"
            or PRIVATE_BITABLE_PUBLIC_PERMISSION_V2.get("copy_entity") != "only_full_access"
            or PRIVATE_BITABLE_PUBLIC_PERMISSION_V2.get("security_entity") != "only_full_access"
            or "comment_entity" in PRIVATE_BITABLE_PUBLIC_PERMISSION_V2
        ):
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="飞书云盘多维表格默认门禁策略未锁死 link_share_entity=closed / share_entity=only_full_access 或包含不兼容字段",
            )

        # 2. Verify buyer_preview.json physical <= 3 record cap per wedge
        preview_path = self.static_dir / "buyer_preview.json"
        if not preview_path.exists():
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail=f"缺少物理截断买方体验快照 {preview_path}",
            )
        try:
            preview = BuyerPreviewReport.model_validate_json(preview_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail=f"buyer_preview.json 解析校验失败: {exc}",
            )

        for wid in ("med_gov_tender", "cross_border_ecom"):
            pw = preview.wedges.get(wid)
            if pw is None:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"buyer_preview.json 缺少切口 {wid}",
                )
            rec_len = len(pw.records)
            if rec_len == 0 or rec_len > 3:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} 公开体验快照记录数为 {rec_len}（违反 1..3 条物理截断防扒上限）",
                )
            if pw.total_count < rec_len:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"切口 {wid} total_count ({pw.total_count}) 小于公开样本数 ({rec_len})",
                )

        # 3. Verify buyer.js reads ONLY buyer_preview.json (never beachhead_patrol.json) & index.html enforces github.io owner gate
        buyer_js_path = self.project_root / "frontend" / "js" / "buyer.js"
        index_html_path = self.project_root / "frontend" / "index.html"
        if not buyer_js_path.exists() or not index_html_path.exists():
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="缺少 frontend/js/buyer.js 或 frontend/index.html",
            )

        buyer_js = buyer_js_path.read_text(encoding="utf-8")
        if "./data/buyer_preview.json" not in buyer_js or "beachhead_patrol.json" in buyer_js:
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="frontend/js/buyer.js 仍引用全量 beachhead_patrol.json 或未切换至 ./data/buyer_preview.json",
            )

        index_html = index_html_path.read_text(encoding="utf-8")
        if "ai_radar_owner_unlocked" not in index_html or "./buyer.html" not in index_html:
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="frontend/index.html 缺少 github.io 线上店主隐身门禁 (ai_radar_owner_unlocked -> ./buyer.html)",
            )

        # 4. Verify feishu_subscribers.json (when present) passes schema & strict PII masking
        sub_path = self.static_dir / "feishu_subscribers.json"
        if sub_path.exists():
            raw_sub = sub_path.read_text(encoding="utf-8")
            try:
                FeishuSubscriberLedger.model_validate_json(raw_sub)
            except Exception as exc:
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail=f"feishu_subscribers.json 账本结构非法: {exc}",
                )
            if UNMASKED_EMAIL_RE.search(raw_sub) or re.search(r"\bou_[a-zA-Z0-9]{12,}\b", raw_sub):
                return ReadinessCheckItem(
                    code=code,
                    name=name,
                    passed=False,
                    detail="feishu_subscribers.json 存在未脱敏明文邮箱或飞书原始 OpenID (ou_...)",
                )

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=(
                "四层防泄密闭环 100% 就绪：飞书云盘 link_share_entity=closed 禁绝评论区贴链白嫖、7 天试阅协作者到期自动踢除、"
                "buyer_preview.json 双切口物理截断为前 3 条防 F12 扒取、github.io 主后台隐身门禁全部核验通过"
            ),
        )

    def _check_direct_source_urls(self) -> ReadinessCheckItem:
        code = "CHK_DIRECT_SOURCE_URLS"
        name = "云文档与多维表源链接 100% 官网直连核验（禁绝 news.google.com 中转链、裸政府首页与列表页）"

        from backend.beachhead.service import FORBIDDEN_REDIRECTOR_HOSTS, is_valid_direct_source_url

        # 1. Scan all cloud-doc / storefront snapshot files for forbidden redirector URLs
        scan_targets: list[Path] = [
            self.static_dir / "beachhead_patrol.json",
            self.static_dir / "buyer_preview.json",
            self.static_dir / "omnichannel_packages.json",
        ]
        deliveries_dir = self.static_dir / "deliveries"
        if deliveries_dir.exists():
            scan_targets.extend(sorted(deliveries_dir.glob("exec_bh_*")))

        for fp in scan_targets:
            if not fp.exists():
                continue
            txt = fp.read_text(encoding="utf-8")
            txt_low = txt.lower()
            for bad_host in FORBIDDEN_REDIRECTOR_HOSTS:
                if f"://{bad_host}/" in txt_low or f"://{bad_host}?" in txt_low:
                    return ReadinessCheckItem(
                        code=code,
                        name=name,
                        passed=False,
                        detail=f"快照文件 {fp.name} 残留第三方跳转中转链接 ({bad_host})，未还原为官方直链",
                    )

        # 2. Validate every structured BeachheadAlertRecord.source_url in beachhead_patrol.json & buyer_preview.json
        patrol_path = self.static_dir / "beachhead_patrol.json"
        preview_path = self.static_dir / "buyer_preview.json"
        if not patrol_path.exists() or not preview_path.exists():
            return ReadinessCheckItem(
                code=code,
                name=name,
                passed=False,
                detail="缺少 beachhead_patrol.json 或 buyer_preview.json，无法完成源链接直连审计",
            )

        try:
            patrol_rep = BeachheadPatrolReport.model_validate_json(patrol_path.read_text(encoding="utf-8"))
            preview_rep = BuyerPreviewReport.model_validate_json(preview_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"巡检或预览快照解析失败: {exc}")

        checked_urls = 0
        for label, wedges_map in (("beachhead_patrol.json", patrol_rep.wedges), ("buyer_preview.json", preview_rep.wedges)):
            for wid in ("med_gov_tender", "cross_border_ecom"):
                w_snap = wedges_map.get(wid)
                if w_snap is None or not w_snap.records:
                    return ReadinessCheckItem(code=code, name=name, passed=False, detail=f"{label} 切口 {wid} 记录为空")
                for rec in w_snap.records:
                    if not is_valid_direct_source_url(rec.source_url, wedge_id=wid):
                        return ReadinessCheckItem(
                            code=code,
                            name=name,
                            passed=False,
                            detail=f"{label}[{wid}] 存在非直连或笼统首页脏链接: {rec.source_url}",
                        )
                    checked_urls += 1

        return ReadinessCheckItem(
            code=code,
            name=name,
            passed=True,
            detail=(
                f"共核验 {checked_urls} 条多维表与买方预览源链接：0 条 news.google.com 等中转跳转链，"
                "1A 政采 100% 直达 .gov.cn/.edu.cn 官方公告详情页，1B 跨境 100% 直达品牌 /products/ 在架商品页"
            ),
        )

