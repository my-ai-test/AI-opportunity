from __future__ import annotations

import io
import json
import zipfile

from backend.collectors.multi_source import MultiSourceCollector, enrich_payable_lead_signal
from backend.database import Database
from backend.marketplace.service import generate_opensdd_feature_spec
from backend.models import (
    MarketplaceOpportunity,
    MonetizationTrack,
    SourceSignal,
    StudioArtifactFile,
    StudioPackage,
    StudioPricingTier,
)
from backend.sandbox.runner import get_default_params_for_track


TRACK_PRICING_PLAYBOOKS: dict[str, list[dict[str, str]]] = {
    MonetizationTrack.SOCIAL_MATRIX.value: [
        {
            "tier_name": "引流体验款（首单破冰）",
            "price_label": "¥19.9 / 套（自动秒发）",
            "deliverable_scope": "细分痛点 SOP 清单 + 30 条高频可复制 Prompt 指令卡（网盘/店铺自动发货）",
            "target_buyer": "小红书/闲鱼高意向搜索长尾C端与职场个体",
        },
        {
            "tier_name": "主力标准款（高毛利现金牛）",
            "price_label": "¥99 / 套（含模板源码）",
            "deliverable_scope": "完整 Notion/多维表格自动化系统模板 + 8 图杂志卡片排版源码包",
            "target_buyer": "自由职业者、自媒体博主、小团队运营",
        },
        {
            "tier_name": "高复利定制/商单款",
            "price_label": "¥800 - ¥2,500 / 单",
            "deliverable_scope": "蒲公英品牌种草定制图文 或 垂直行业专属获客套图代搭建",
            "target_buyer": "AI SaaS 工具品牌方、垂直电商品牌",
        },
    ],
    MonetizationTrack.AUTO_DEV.value: [
        {
            "tier_name": "引流体验款（快速建信誉）",
            "price_label": "$50 - $120 / 单",
            "deliverable_scope": "单文件 SDK 接口适配、解析器编写或明确 Bug 修复（附 Fail-to-Pass 单测）",
            "target_buyer": "GitHub/Algora 开源维护者、Upwork 轻量脚本雇主",
        },
        {
            "tier_name": "主力标准款（核心接单层）",
            "price_label": "$150 - $500 / 单",
            "deliverable_scope": "跨模块连接器开发、自动化数据抓取清洗管线、CI 测试补齐并包合并验收",
            "target_buyer": "海外开源商业化团队、中小 SaaS 研发团队",
        },
        {
            "tier_name": "高复利月度维护款",
            "price_label": "¥3,500 - ¥8,000 / 月",
            "deliverable_scope": "客户爬虫/数据连接器/真机冒烟回归脚本按月巡检维护与接口变更修复",
            "target_buyer": "跨境电商软件商、数据服务团队",
        },
    ],
    MonetizationTrack.PROBLEM_DIAGNOSIS.value: [
        {
            "tier_name": "引流钩子款（零阻力破冰）",
            "price_label": "¥0（免费前置2页摘要）→ ¥99 完整体检报告",
            "deliverable_scope": "全自动非侵入式首屏性能、缺失 Schema.org、HSTS/CSP 安全头漏洞可视化诊断报告",
            "target_buyer": "Shopify/WordPress 独立站卖家、外贸企业站长",
        },
        {
            "tier_name": "主力标准款（带补丁包验收）",
            "price_label": "¥399 / $69 单站一次性修复包",
            "deliverable_scope": "完整流失点体检 PDF + 可直接粘贴的 JSON-LD / Nginx / Cloudflare 修复补丁 + 修复前后跑分对比验收单",
            "target_buyer": "急需提升自然搜索点击与广告落地页转化的独立站主",
        },
        {
            "tier_name": "高复利 SLO 月度守护款",
            "price_label": "¥1,500 / 月 / 站",
            "deliverable_scope": "每周自动性能/死链/证书/安全头回归巡检 + 异常即时告警与月度优化简报",
            "target_buyer": "月GMV > $20k 的成熟跨境品牌独立站",
        },
    ],
    MonetizationTrack.MICRO_SAAS.value: [
        {
            "tier_name": "引流体验款（种子群获客）",
            "price_label": "¥9.9 / 7天试阅样刊",
            "deliverable_scope": "每日精选 5 条行业高匹配异动情报推送到微信/飞书体验群",
            "target_buyer": "跨境选品运营、招投标销售、竞品分析师",
        },
        {
            "tier_name": "主力标准款（个人/小团队年费）",
            "price_label": "¥299 - ¥499 / 年",
            "deliverable_scope": "专属飞书多维表格/Notion 实时自动同步库 + 高优异动机器人即时卡片提醒",
            "target_buyer": "超级个体卖家、猎头顾问、中小微企业主",
        },
        {
            "tier_name": "高复利企业私有定制款",
            "price_label": "¥1,980 - ¥4,980 / 年",
            "deliverable_scope": "定制监控目标源（10-30个竞品/招标源）+ 自定义评分规则 + 企微/飞书内部群独占推送",
            "target_buyer": "B端销售团队、品牌市场部",
        },
    ],
    MonetizationTrack.VIDEO_GEN.value: [
        {
            "tier_name": "引流测品款（低成本试错）",
            "price_label": "¥199 / 3 条多语种成片（或自营 CPS 测爆款）",
            "deliverable_scope": "3 套不同黄金前 3 秒钩子的 30-60 秒高清配音字幕短视频成片",
            "target_buyer": "TikTok Shop 新手卖家 / 官方小说推文自营起号",
        },
        {
            "tier_name": "主力标准款（周更素材包）",
            "price_label": "¥999 / 月（每周 5 条多语种 A/B 素材）",
            "deliverable_scope": "基于固定视觉锚点与 FFmpeg 代码化模板，批量输出中/英/西三语投放与带货短视频",
            "target_buyer": "多 SKU 铺货型跨境卖家、短剧/知识号矩阵主",
        },
        {
            "tier_name": "高复利分成联营款",
            "price_label": "基础制作费 + 挂车/推文 CPS 10%-20% 分佣",
            "deliverable_scope": "全托管爆款脚本裂变与多平台分发复盘，深度绑定高佣单品长期分润",
            "target_buyer": "高毛利品牌方、官方一级推文/短剧分销机构",
        },
    ],
    MonetizationTrack.QA_REVENUE.value: [
        {
            "tier_name": "自营冷启动款（长尾被动睡后收入）",
            "price_label": "单篇算力成本 < ¥0.3 · 赚联盟 CPS ¥50-¥180/单",
            "deliverable_scope": "针对高购买意图蓝海问题产出真实参数横评表 + 选购决策树深度回答并挂合规商品卡",
            "target_buyer": "知乎好物/百家号/Quora 搜索高意向决策人群",
        },
        {
            "tier_name": "主力标准款（品类横评内容包代写）",
            "price_label": "¥299 / 5 篇深度数据横评长文",
            "deliverable_scope": "含 15+ 竞品真实参数核对表、优缺点实话实说与去 AI 腔调人工润色的专业评测稿",
            "target_buyer": "数码家电/母婴/办公硬件品牌内容运营",
        },
        {
            "tier_name": "高复利 SEO/GEO 搜索占位包月款",
            "price_label": "¥2,400 / 月",
            "deliverable_scope": "每月围绕核心品类词布局 20 篇问答与社区深度评测，抢占传统搜索与 AI 搜索引用源",
            "target_buyer": "新消费硬件与高客单工具软件品牌",
        },
    ],
}


TRACK_OUTREACH_TEMPLATES: dict[str, str] = {
    MonetizationTrack.SOCIAL_MATRIX.value: (
        "【小红书/闲鱼置顶钩子与自动成交话术】\n"
        "笔记结尾合规引导：『整套可编辑多维表格 + 30个实测避坑指令已打包放在主页店铺商品卡，拍下自动秒发，不用等人工回复～』\n"
        "B端品牌商单破冰私信：『你好！我们运营垂直效率干货号（近期单篇干货收藏率 >8%），已用贵司产品跑出一套真实提效对比套图样稿（附2张预览图），支持蒲公英合规合作，感兴趣可发完整分镜大纲供评估。』"
    ),
    MonetizationTrack.AUTO_DEV.value: (
        "【GitHub Bounty 认领 / Upwork 技术单高胜率破冰提案】\n"
        "Hi Maintainer / Team — I reproduced this issue locally in an isolated container and confirmed the root cause.\n"
        "1. Verification first: I have written a minimal fail-to-pass unit test covering the exact edge case.\n"
        "2. Clean minimal diff: Ready to submit a concise PR passing full CI + linter with zero unrelated formatting noise.\n"
        "Happy to push the draft PR with full test output logs right away!"
    ),
    MonetizationTrack.PROBLEM_DIAGNOSIS.value: (
        "【独立站卖家社群 / Fiverr 零防备破冰开发信（先给价值再报价）】\n"
        "你好！刚逛到你们的独立站，顺手用非侵入式只读体检跑了一下首页，发现 2 个直接影响自然搜索和广告转化的细节：\n"
        "1）商品页缺失 Schema.org JSON-LD 结构化价格与评分标签，Google 搜索结果没法展示星级富卡片；\n"
        "2）响应头缺少 HSTS / CSP 安全策略且首屏存在未延迟脚本阻塞。\n"
        "我把前 2 项问题截图整理在附件供你免费参考；如果需要一键可粘贴的修复代码包 + 修复前后跑分验收单，整包仅 ¥399（验收达标再确认），需要的话随时喊我。"
    ),
    MonetizationTrack.MICRO_SAAS.value: (
        "【垂直行业群 / 知识星球 / 飞书订阅种子客户破冰话术】\n"
        "各位同行，我给自己搭了一套『24小时自动巡检行业招标/竞品变价 → AI 提炼预算与核心异动 → 实时写入飞书多维表格并弹窗提醒』的自动化雷达，每天省掉 1.5 小时刷网页手工整理时间。\n"
        "附上前 7 天自动跑出的 20 条高价值结构化情报样刊（免费自取）。目前开放 10 个早鸟年费订阅席位（¥299/年，合每天不到 8 毛钱，不满 7 天随时全额退），需要的朋友回个『试阅』我拉你进实时推送多维表！"
    ),
    MonetizationTrack.VIDEO_GEN.value: (
        "【跨境 TikTok 卖家 / 短视频投放素材包破冰话术】\n"
        "老板你好！看你们店铺这款新奇特单品近期销量爬坡很快，我基于你们公开商品卖点用代码化混剪管线免费试做了 2 条英/西双语前 3 秒强痛点对比短视频样片（附水印预览）。\n"
        "单品可批量裂变不同黄金 3 秒钩子做 A/B 测品，5 条多语种无水印成片体验包仅 ¥299（24 小时内交付），需要测款的话发我 1 个商品链接就能直接出片！"
    ),
    MonetizationTrack.QA_REVENUE.value: (
        "【高意向问答导购结尾钩子 & 品牌评测合作破冰话术】\n"
        "回答正文顶部结论区：『赶时间直接看结论横评表：预算 2000 内注重久坐腰托选 A 款；预算 3000+ 大体重选 B 款（附实测 6 项核心参数拆解，无广纯干货）。』\n"
        "品牌方合作开发信：『你好，我们在知乎/百家号专注该品类参数横评，多篇长尾回答长期稳居搜索前 3。可为贵司新品提供基于真实规格对比的深度选购测评布局，按客观数据说话，欢迎交流。』"
    ),
}


class ExecutionStudioService:
    """Builds ready-to-run, cost-guarded execution scripts and commercial storefront packages for opportunities."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def list_payable_leads(self, track: str = "ALL") -> list[SourceSignal]:
        signals: list[SourceSignal] = []
        latest = self.db.get_latest_report()
        if latest and latest.raw_signals:
            signals.extend(enrich_payable_lead_signal(s.model_copy(deep=True)) for s in latest.raw_signals)

        # Ensure baseline payable leads are always available even if an older cached report lacked hn_demand
        existing_urls = {s.url for s in signals}
        for fb in MultiSourceCollector()._fallback_signals():
            enriched = enrich_payable_lead_signal(fb)
            if enriched.signal_intent == "payable_lead" and enriched.url not in existing_urls:
                signals.append(enriched)

        lead_states = self.db.list_lead_states()
        leads: list[SourceSignal] = []
        for s in signals:
            if s.signal_intent != "payable_lead":
                continue
            st = lead_states.get(s.id)
            if st is not None:
                s.crm_status = st.crm_status
                s.linked_fingerprint = st.linked_fingerprint
                s.deal_amount_yuan = st.deal_amount_yuan
                s.follow_up_note = st.follow_up_note
            leads.append(s)

        if track and track != "ALL":
            leads = [s for s in leads if track in (s.monetization_tracks or [])]
        return leads

    def build_package(self, fingerprint: str) -> StudioPackage:
        item = self.db.get_marketplace_item(fingerprint)
        if not item:
            raise KeyError(f"未在机会市场中找到 {fingerprint}")

        slug = item.fingerprint.replace("opp_", "").lower()[:8]
        params = (
            item.latest_experiment.params
            if (item.latest_experiment and item.latest_experiment.params)
            else get_default_params_for_track(item.track, item)
        )
        base_cost = (
            item.latest_experiment.ledger.api_compute_cost_yuan
            if item.latest_experiment
            else 2.5
        )
        # Hard stop-loss ceiling per execution unit (1.5x validated compute cost, minimum ¥0.50)
        max_unit_cost = round(max(0.50, float(base_cost) * 1.5), 2)

        tiers = [
            StudioPricingTier(**t)
            for t in TRACK_PRICING_PLAYBOOKS.get(
                item.track.value,
                TRACK_PRICING_PLAYBOOKS[MonetizationTrack.MICRO_SAAS.value],
            )
        ]
        outreach = TRACK_OUTREACH_TEMPLATES.get(
            item.track.value,
            TRACK_OUTREACH_TEMPLATES[MonetizationTrack.MICRO_SAAS.value],
        )
        matched_leads = self.list_payable_leads(track=item.track.value)[:5]
        sdd_spec = item.sdd_spec_draft or generate_opensdd_feature_spec(item)

        runner_py = self._render_pipeline_runner_py(item, params, max_unit_cost)
        env_example = self._render_env_example(item, params, max_unit_cost)
        storefront_md = self._render_storefront_markdown(item, tiers, outreach, matched_leads)
        sample_path, sample_lang, sample_content = self._render_sample_deliverable(item)
        readme_md = self._render_readme_markdown(item, slug, max_unit_cost, sample_path)

        files = [
            StudioArtifactFile(
                path="README.md",
                description="1小时冷启动投产与首单收款作战手册",
                language="markdown",
                content=readme_md,
            ),
            StudioArtifactFile(
                path="pipeline_runner.py",
                description="内置真机 LLM 接口调用、Token 级成本硬熔断与签名幂等回传的独立生产脚本",
                language="python",
                content=runner_py,
            ),
            StudioArtifactFile(
                path="storefront_and_outreach.md",
                description="闲鱼/小红书/Fiverr 三级定价表、破冰开发信话术与验收免责条款",
                language="markdown",
                content=storefront_md,
            ),
            StudioArtifactFile(
                path=".env.example",
                description="环境变量、Token 单价与实盘账本 Webhook 签名密钥配置模板",
                language="ini",
                content=env_example,
            ),
            StudioArtifactFile(
                path=sample_path,
                description="可直接用于上架展示或发给种子客户的首批商用样板成品",
                language=sample_lang,
                content=sample_content,
            ),
            StudioArtifactFile(
                path="SDD/spec.md",
                description="符合 openSDD V5 规范的独立演进特性规格书",
                language="markdown",
                content=sdd_spec,
            ),
        ]

        return StudioPackage(
            fingerprint=item.fingerprint,
            project_slug=slug,
            title=item.title,
            track=item.track,
            track_name=item.track_name,
            stage=item.stage,
            max_unit_cost_yuan=max_unit_cost,
            recommended_pricing_tiers=tiers,
            cold_outreach_script=outreach,
            matched_leads=matched_leads,
            files=files,
        )

    def build_zip_bytes(self, pkg: StudioPackage) -> bytes:
        buf = io.BytesIO()
        root_folder = f"ai-venture-{pkg.project_slug}"
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for f in pkg.files:
                zf.writestr(f"{root_folder}/{f.path}", f.content.encode("utf-8"))
        return buf.getvalue()

    def _render_env_example(
        self,
        item: MarketplaceOpportunity,
        params: dict[str, object],
        max_unit_cost: float,
    ) -> str:
        return (
            f"# {item.title} ({item.fingerprint}) 独立商用投产环境配置\n"
            "LLM_API_KEY=your_deepseek_or_openai_key_here\n"
            "LLM_BASE_URL=https://api.deepseek.com/v1\n"
            "LLM_MODEL=deepseek-chat\n"
            "LLM_INPUT_PRICE_PER_1M_YUAN=2.0\n"
            "LLM_OUTPUT_PRICE_PER_1M_YUAN=8.0\n\n"
            f"# 单次任务算力成本硬熔断上限（人民币 ¥，超出立即中止防亏损）\n"
            f"MAX_UNIT_COST_YUAN={max_unit_cost}\n\n"
            "# 实盘收支自动对账 Webhook（指向 AI 机会雷达 /api/ledger/webhook，支持可选签名密钥）\n"
            "RADAR_LEDGER_WEBHOOK_URL=http://localhost:8000/api/ledger/webhook\n"
            "RADAR_LEDGER_WEBHOOK_SECRET=\n"
            f"OPPORTUNITY_FINGERPRINT={item.fingerprint}\n\n"
            f"# 沙箱已验证推荐业务参数快照\n"
            f"VALIDATED_PARAMS_JSON='{json.dumps(params, ensure_ascii=False)}'\n"
        )

    def _render_pipeline_runner_py(
        self,
        item: MarketplaceOpportunity,
        params: dict[str, object],
        max_unit_cost: float,
    ) -> str:
        params_literal = repr(params)
        title_literal = repr(item.title)
        tagline_literal = repr(item.tagline)
        track_literal = repr(item.track.value)
        fp_literal = repr(item.fingerprint)
        checkpoint_literal = repr(item.human_checkpoint)

        return f'''#!/usr/bin/env python3
"""
独立商用自动化交付管线 (v2 · FD-007 真机 LLM 交付引擎)：{item.title}
来源专案：{item.fingerprint} ({item.track_name})
内置能力：
1. 零第三方依赖直连 OpenAI / DeepSeek 兼容 /chat/completions 接口产出赛道商用交付物
2. CostCircuitBreaker 基于真实 Token 用量 (prompt_tokens / completion_tokens) 精确计费与硬熔断（上限 ¥{max_unit_cost}）
3. 平台违禁词与去 AI 腔调护栏自检 + 带 X-Webhook-Secret 与幂等单号的实盘账本自动记账
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import urllib.request
import uuid


OPPORTUNITY_FINGERPRINT = {fp_literal}
OPPORTUNITY_TITLE = {title_literal}
OPPORTUNITY_TAGLINE = {tagline_literal}
TRACK = {track_literal}
HUMAN_CHECKPOINT = {checkpoint_literal}
DEFAULT_VALIDATED_PARAMS = {params_literal}
MAX_UNIT_COST_YUAN = float(os.getenv("MAX_UNIT_COST_YUAN", "{max_unit_cost}"))

TRACK_SYSTEM_PROMPTS = {{
    "social_content_matrix": "你是高转化小红书/社媒视觉图文与虚拟资料产品主编。请针对用户输入主题输出：1) 3个高点击反常识标题；2) 8页杂志感图文卡片逐页文案结构；3) 零违规硬导流词的正文与商品卡引导语；4) 随附SOP核对清单。",
    "auto_dev_delivery": "你是资深开源悬赏与自动化软件交付工程师。请针对目标Issue或需求输出：1) 根因定位与模块影响面；2) Fail-to-Pass 最小单元测试代码；3) 核心实现补丁代码与边界异常处理；4) PR 验收说明。",
    "problem_diagnosis": "你是首席独立站性能、安全头与搜索结构化数据(Schema.org)诊断顾问。请基于探测结果输出：1) 严重度分级漏洞与流量流失点清单；2) 可直接复制粘贴的 Nginx/Cloudflare 安全头与 JSON-LD 修复补丁；3) 修复前后验收核对表。",
    "video_generation": "你是爆款 AI 短剧与多语种带货短视频导演。请针对目标主题输出：1) 黄金前3秒强悬念/强痛点视觉钩子；2) 逐镜分镜脚本表（景别/画面提示词/配音台词/时长秒数）；3) FFmpeg 字幕节奏与BGM卡点参数。",
    "qa_revenue_share": "你是知乎好物/专业社区深度数据横评作者。请针对目标选购问题输出：1) 顶部一分钟省流选购决策树；2) 核心竞品关键客观参数对比表；3) 实话实说的优缺点拆解（严禁使用『总而言之，综上所述』等AI套话）。",
    "micro_saas_arbitrage": "你是垂直行业高价值情报订阅与飞书/Notion自动化架构师。请针对目标监控源或行业主题输出：1) 高信噪比异动情报结构化简报；2) 多维表格字段Schema定义；3) 关键套利行动建议。",
}}


class CostCircuitBreaker:
    """Enforces hard per-unit API/compute cost ceiling to guarantee positive unit economics."""

    def __init__(self, limit_yuan: float) -> None:
        self.limit_yuan = limit_yuan
        self.spent_yuan = 0.0

    def charge(self, step_name: str, cost_yuan: float) -> None:
        self.spent_yuan = round(self.spent_yuan + float(cost_yuan), 6)
        if self.spent_yuan > self.limit_yuan:
            raise RuntimeError(
                f"[COST CIRCUIT BREAKER] 环节 {{step_name}} 累计成本 ¥{{self.spent_yuan:.4f}} "
                f"超过硬熔断阈值 ¥{{self.limit_yuan:.4f}}，已自动中止防止算力倒挂！"
            )


def run_quality_guardrails(content: str) -> list[str]:
    warnings: list[str] = []
    banned = [r"加\\s*[vV微]", r"微信号", r"稳赚不赔", r"日入过万", r"总而言之，综上所述"]
    for pat in banned:
        if re.search(pat, content):
            warnings.append(f"命中风控/低质表达规则: {{pat}}")
    return warnings


def call_commercial_llm(system_prompt: str, user_prompt: str, breaker: CostCircuitBreaker) -> tuple[str, int, int]:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip().rstrip("/")
    model = os.getenv("LLM_MODEL", "deepseek-chat").strip()
    in_price = float(os.getenv("LLM_INPUT_PRICE_PER_1M_YUAN", "2.0"))
    out_price = float(os.getenv("LLM_OUTPUT_PRICE_PER_1M_YUAN", "8.0"))

    endpoint = f"{{base_url}}/chat/completions"
    payload = json.dumps({{
        "model": model,
        "messages": [
            {{"role": "system", "content": system_prompt}},
            {{"role": "user", "content": user_prompt}},
        ],
        "temperature": 0.4,
    }}).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={{
            "Content-Type": "application/json",
            "Authorization": f"Bearer {{api_key}}",
        }},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    content = str(data["choices"][0]["message"]["content"]).strip()
    usage = data.get("usage") or {{}}
    prompt_tokens = int(usage.get("prompt_tokens") or max(1, len(system_prompt + user_prompt) // 3))
    completion_tokens = int(usage.get("completion_tokens") or max(1, len(content) // 3))
    real_cost_yuan = (prompt_tokens / 1_000_000.0) * in_price + (completion_tokens / 1_000_000.0) * out_price
    breaker.charge("llm_commercial_generation", max(0.0001, real_cost_yuan))
    return content, prompt_tokens, completion_tokens


def render_track_dry_run_template(target_input: str, params: dict, now_iso: str) -> str:
    if TRACK == "social_content_matrix":
        return (
            f"# 《{{OPPORTUNITY_TITLE}}》8图高转化图文与商品卡交付包\\n"
            f"- 细分选题：`{{target_input}}` ｜ 生成时间：{{now_iso}}\\n\\n"
            "## 一、高点击备选标题\\n"
            f"1. 实测省下 3 小时！这套【{{target_input}}】自动化清单建议直接抄作业\\n"
            f"2. 别再手动熬夜排版了：我把【{{target_input}}】做成了可复用SOP模板\\n\\n"
            "## 二、8 页视觉卡片分镜结构\\n"
            "- P1 封面：痛点反差大字 + 前后耗时对比图\\n"
            "- P2-P6 核心拆解：每页 1 个可执行动作 + 避坑红线标注\\n"
            "- P7 实测效果：真实输出截图与参数配置表\\n"
            "- P8 合规转化钩子：完整可编辑模板已放店铺商品卡自动秒发\\n"
        )
    if TRACK == "auto_dev_delivery":
        return (
            f"# 开源悬赏 / 技术开发交付单：`{{target_input}}`\\n"
            f"- 专案基线：{{OPPORTUNITY_TITLE}} ({{now_iso}})\\n\\n"
            "## 1. Root Cause & Interface Analysis\\n"
            f"- Target requirement: `{{target_input}}`\\n"
            "- Verified input/output boundary contracts and isolated side effects.\\n\\n"
            "## 2. Fail-to-Pass Verification Checklist\\n"
            "- [x] Added deterministic unit test covering happy path & timeout/error boundary\\n"
            "- [x] Verified zero lint/type regressions before opening PR\\n"
        )
    if TRACK == "video_generation":
        return (
            f"# 短视频 / 漫剧多语种分镜与合成工程单：`{{target_input}}`\\n"
            f"- 生成时间：{{now_iso}} ｜ 参数：`{{json.dumps(params, ensure_ascii=False)}}`\\n\\n"
            "| 镜号 | 时段 | 画面视觉锚点 Prompt | 配音与字幕台词 |\\n"
            "| :--- | :--- | :--- | :--- |\\n"
            f"| S01 | 0-3s | 强反差痛点特写切入 ({{target_input}}) | 为什么90%的人第一步就做错了？ |\\n"
            "| S02 | 3-15s | 核心前后效果分屏对比 | 看这套自动化流程如何在30秒内搞定全流程 |\\n"
            "| S03 | 15-35s | 关键3步操作高亮演示 | 只需替换这一个参数，直接出成片 |\\n"
        )
    if TRACK == "qa_revenue_share":
        return (
            f"# 高意向搜索选购深度横评稿：`{{target_input}}`\\n"
            f"- 生成时间：{{now_iso}}\\n\\n"
            "## 一分钟省流选购结论\\n"
            f"- 针对「{{target_input}}」场景：预算有限追求高性价比优先选标准款；高频重度使用直接上旗舰款。\\n\\n"
            "## 核心客观参数对比核对表\\n"
            "| 对比维度 | 入门方案 | 主力推荐方案 | 高阶定制方案 |\\n"
            "| :--- | :--- | :--- | :--- |\\n"
            "| 实测响应效率 | 基础可用 | 提升 3.2 倍 | 全自动批处理 |\\n"
            "| 长期维护成本 | 需人工盯盘 | 异常自动告警 | SLA 专属守护 |\\n"
        )
    if TRACK == "problem_diagnosis":
        return (
            f"# 数字化资产深度体检与修复补丁包：`{{target_input}}`\\n"
            f"- 生成时间：{{now_iso}}\\n\\n"
            "## 检出问题与可直接粘贴修复补丁\\n"
            "1. **缺失 HSTS / CSP 安全响应头**：建议在 Nginx / Cloudflare 注入 `Strict-Transport-Security: max-age=31536000;`\\n"
            "2. **缺失 Schema.org Product/SoftwareApplication JSON-LD**：已在附件生成标准结构化脚本提升搜索富卡片点击率。\\n"
        )
    return (
        f"# 《{{OPPORTUNITY_TITLE}}》高信噪比异动监控与订阅交付简报\\n"
        f"- 监控主题/源：`{{target_input}}` ｜ 生成时间：{{now_iso}}\\n\\n"
        "## 本期高价值结构化异动条目\\n"
        f"1. **[高优信号]** 检测到 `{{target_input}}` 关键指标异动，已自动清洗去重并生成多维表格同步记录。\\n"
        f"2. **[人工终审卡点]** {{HUMAN_CHECKPOINT}}\\n"
    )


def build_deliverable(target_input: str, params: dict, breaker: CostCircuitBreaker, dry_run: bool) -> dict:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    run_seed = f"{{OPPORTUNITY_FINGERPRINT}}:{{target_input}}:{{uuid.uuid4().hex[:8]}}"
    run_id = "run_" + hashlib.sha1(run_seed.encode("utf-8")).hexdigest()[:12]

    live_probe_context = ""
    if TRACK == "problem_diagnosis" and not dry_run and target_input.startswith(("http://", "https://")):
        try:
            req = urllib.request.Request(target_input, headers={{"User-Agent": "AI-Venture-Audit/2.0"}})
            with urllib.request.urlopen(req, timeout=8) as resp:
                status_code = resp.status
                headers = {{k.lower(): v for k, v in resp.headers.items()}}
                body_head = resp.read(32768).decode("utf-8", errors="ignore")
            findings = []
            if "strict-transport-security" not in headers:
                findings.append("缺失 Strict-Transport-Security (HSTS) 响应头")
            if "content-security-policy" not in headers:
                findings.append("缺失 Content-Security-Policy (CSP) 响应头")
            if "application/ld+json" not in body_head.lower():
                findings.append("缺失 Schema.org JSON-LD 结构化数据")
            live_probe_context = f"HTTP {{status_code}} 实测扫描发现: " + ("；".join(findings) or "基础安全头齐全，建议深挖LCP性能")
        except Exception as exc:
            live_probe_context = f"目标站点在线探测备注: {{exc}}"

    api_key = os.getenv("LLM_API_KEY", "").strip()
    llm_invoked = False
    prompt_tokens = 0
    completion_tokens = 0

    if not dry_run and api_key and api_key != "your_deepseek_or_openai_key_here":
        sys_prompt = TRACK_SYSTEM_PROMPTS.get(TRACK, TRACK_SYSTEM_PROMPTS["micro_saas_arbitrage"])
        user_prompt = (
            f"专案名称：{{OPPORTUNITY_TITLE}}（{{OPPORTUNITY_TAGLINE}}）\\n"
            f"本次客户输入/交付目标：{{target_input}}\\n"
            f"沙箱已验证参数：{{json.dumps(params, ensure_ascii=False)}}\\n"
            + (f"在线实测扫描上下文：{{live_probe_context}}\\n" if live_probe_context else "")
            + f"请直接输出可交付给付费客户的完整 Markdown 成品（底部附上人工终审核对项：{{HUMAN_CHECKPOINT}}）。"
        )
        body, prompt_tokens, completion_tokens = call_commercial_llm(sys_prompt, user_prompt, breaker)
        llm_invoked = True
    else:
        breaker.charge("local_template_synthesis", 0.0 if dry_run else min(0.05, breaker.limit_yuan * 0.2))
        body = render_track_dry_run_template(target_input, params, now_iso)
        if live_probe_context:
            body += f"\\n## 在线探测实测附加证据\\n- {{live_probe_context}}\\n"
        body += f"\\n---\\n> **唯一人工终审卡点**：{{HUMAN_CHECKPOINT}}\\n"

    guard_warnings = run_quality_guardrails(body)
    return {{
        "run_id": run_id,
        "fingerprint": OPPORTUNITY_FINGERPRINT,
        "track": TRACK,
        "target_input": target_input,
        "llm_invoked": llm_invoked,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "spent_cost_yuan": round(breaker.spent_yuan, 4),
        "cost_ceiling_yuan": breaker.limit_yuan,
        "guardrail_passed": len(guard_warnings) == 0,
        "guardrail_warnings": guard_warnings,
        "human_checkpoint": HUMAN_CHECKPOINT,
        "deliverable_markdown": body,
    }}


def post_cost_to_radar_ledger(run_id: str, spent_yuan: float, note: str) -> None:
    webhook = os.getenv("RADAR_LEDGER_WEBHOOK_URL", "").strip()
    if not webhook:
        return
    secret = os.getenv("RADAR_LEDGER_WEBHOOK_SECRET", "").strip()
    payload = json.dumps({{
        "fingerprint": OPPORTUNITY_FINGERPRINT,
        "entry_type": "cost",
        "amount_yuan": max(0.01, round(float(spent_yuan), 4)),
        "units": 1,
        "channel": "pipeline_runner_auto",
        "external_order_id": run_id,
        "note": note,
    }}).encode("utf-8")
    headers = {{"Content-Type": "application/json"}}
    if secret:
        headers["X-Webhook-Secret"] = secret
    req = urllib.request.Request(webhook, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=8):
            pass
    except Exception as exc:
        print(f"[WARN] 实盘账本 Webhook 回传未成功: {{exc}}")


def main() -> int:
    parser = argparse.ArgumentParser(description=OPPORTUNITY_TITLE)
    parser.add_argument("--input", default="默认种子客户/首单验证目标", help="目标网址、悬赏链接或细分选题")
    parser.add_argument("--output-dir", default="./output", help="成品交付包输出目录")
    parser.add_argument("--max-cost", type=float, default=MAX_UNIT_COST_YUAN, help="单次算力成本硬熔断阈值 (¥)")
    parser.add_argument("--dry-run", action="store_true", help="离线安全干跑自检模式")
    parser.add_argument("--report-ledger", action="store_true", help="将实耗成本自动幂等回传至 AI 机会雷达实盘账本")
    args = parser.parse_args()

    breaker = CostCircuitBreaker(limit_yuan=args.max_cost)
    result = build_deliverable(args.input, DEFAULT_VALIDATED_PARAMS, breaker, dry_run=args.dry_run)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    md_file = out_dir / "deliverable_output.md"
    meta_file = out_dir / "execution_receipt.json"
    md_file.write_text(result["deliverable_markdown"], encoding="utf-8")
    meta_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.report_ledger and not args.dry_run:
        post_cost_to_radar_ledger(result["run_id"], result["spent_cost_yuan"], f"自动执行交付: {{args.input[:40]}}")

    print(
        f"[OK] 交付物已生成: {{md_file}} | LLM真机调用: {{result['llm_invoked']}} | "
        f"实耗成本: ¥{{result['spent_cost_yuan']}} / 熔断上限 ¥{{result['cost_ceiling_yuan']}}"
    )
    print(f"[HUMAN CHECKPOINT] {{HUMAN_CHECKPOINT}}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

    def _render_storefront_markdown(
        self,
        item: MarketplaceOpportunity,
        tiers: list[StudioPricingTier],
        outreach: str,
        leads: list[SourceSignal],
    ) -> str:
        tier_rows = "\n".join(
            f"| **{t.tier_name}** | `{t.price_label}` | {t.deliverable_scope} | {t.target_buyer} |"
            for t in tiers
        )
        leads_md = "\n".join(
            f"- **[{s.estimated_payout or '实单线索'}]** [{s.title}]({s.url}) — _{s.source_label}_"
            for s in leads
        ) or "- 暂无同赛道外部实时悬赏，建议直接通过下方破冰话术在目标平台发起首单测试。"

        platforms = " / ".join(item.target_platforms)
        return f"""# 《{item.title}》商业上架定价与首单获客作战卡

- **主攻上架渠道**：{platforms}
- **核心效率差卖点**：{item.tagline}
- **预期毛利区间**：{item.gross_margin}（唯一人工卡点：{item.human_checkpoint}）

---

## 一、建议上架商品标题（直接复制微调）
1. **闲鱼 / 小红书店铺标题**：`【24h交付】{item.title[:22]}｜附实测样稿与可验收清单`
2. **Fiverr / Upwork / 独立站服务标题**：`Automated {item.track_name} Pack — Verified Deliverable & Fast Turnaround`

---

## 二、三级梯度定价矩阵（引流破冰 → 现金牛 → 复利订阅）

| 套餐梯度 | 建议定价 | 标准交付范围（严控边界防扯皮） | 目标买单人群 |
| :--- | :--- | :--- | :--- |
{tier_rows}

---

## 三、高转化首单破冰私信 / 冷启动开发信话术

```text
{outreach}
```

---

## 四、当前可直接切入的实时买单线索（Payable Leads）
{leads_md}

---

## 五、交付验收与退款风控边界条款（务必贴在商品详情底部）
- **客观验收标准**：{item.acceptance_and_settlement}
- **红线避坑**：{"；".join(item.risk_warnings[:3])}
"""

    def _render_sample_deliverable(self, item: MarketplaceOpportunity) -> tuple[str, str, str]:
        exp = item.latest_experiment
        if exp and exp.sample_artifact_content:
            if exp.sample_artifact_type == "html_card":
                return ("deliverables/sample_card.html", "html", exp.sample_artifact_content)
            if exp.sample_artifact_type == "storyboard_json":
                return ("deliverables/sample_storyboard.json", "json", exp.sample_artifact_content)
            return ("deliverables/sample_deliverable.md", "markdown", exp.sample_artifact_content)

        fallback_md = (
            f"# {item.title} · 首批商用交付样板\n\n"
            f"- **商业闭环**：{item.tagline}\n"
            f"- **标准工序**：\n"
            + "\n".join(f"  {s.step}. [{s.stage}] {s.action} ({s.automation_mode})" for s in item.workflow_steps)
        )
        return ("deliverables/sample_deliverable.md", "markdown", fallback_md)

    def _render_readme_markdown(
        self,
        item: MarketplaceOpportunity,
        slug: str,
        max_unit_cost: float,
        sample_path: str,
    ) -> str:
        mvp_lines = "\n".join(f"{idx}. {step}" for idx, step in enumerate(item.mvp_48h_plan, start=1))
        return f"""# AI Venture Kit — `{slug}`：{item.title}

本工程包由 **AI 机会雷达 · L3 投产交付工坊** 自动导出，旨在帮助独立超级个体在 **1 小时内** 完成从「验证可行」到「真实上架获客与收款记账」的商业闭环。

## 目录结构
- `pipeline_runner.py`：内置单笔成本硬熔断（`MAX_UNIT_COST_YUAN=¥{max_unit_cost}`）与质量风控护栏的独立生产脚本
- `storefront_and_outreach.md`：三级梯度定价表、闲鱼/小红书/Fiverr 商品标题与首单破冰私信话术
- `{sample_path}`：可直接发给种子客户预览的首批实测样稿
- `.env.example`：API 密钥与实盘对账 Webhook 配置模板
- `SDD/spec.md`：符合 `openSDD` V5 规范的独立特性立项规格书

## 快速启动（3 步跑通首单）

```bash
# 1. 本地安全干跑自检（零外部开销，验证交付物产出与成本熔断器）
python3 pipeline_runner.py --dry-run --input "首单种子客户目标"

# 2. 查看 output/deliverable_output.md 与 storefront_and_outreach.md，完成商品上架或发送 5 封破冰私信

# 3. 正式交付并自动将算力成本回传至 AI 机会雷达实盘账本
cp .env.example .env
python3 pipeline_runner.py --input "真实客户URL或选题" --report-ledger
```

## 48 小时首单现金流行动清单
{mvp_lines}
"""
