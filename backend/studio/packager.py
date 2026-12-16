from __future__ import annotations

import io
import json
import zipfile

from backend.collectors.multi_source import (
    MultiSourceCollector,
    enrich_payable_lead_signal,
    ensure_six_track_lead_coverage,
)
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
        signals = ensure_six_track_lead_coverage(signals)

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
        leads.sort(key=lambda s: s.readiness_score, reverse=True)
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
        settlement_md = self._render_settlement_markdown(item, tiers)
        from backend.journey.service import render_user_journey_playbook_markdown
        from backend.valuation.service import render_commercial_valuation_markdown

        journey_md = render_user_journey_playbook_markdown(item)
        valuation_md = render_commercial_valuation_markdown(item)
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
                path="commercial_wedge_valuation.md",
                description="五维权威商业价值研判书：MIT抢滩垂域选型、同向成败案例对标、Ulwick ODI、SAM/SOM用户量、触达漏斗与WTP锚点",
                language="markdown",
                content=valuation_md,
            ),
            StudioArtifactFile(
                path="user_journey_playbook.md",
                description="七阶端到端用户旅程：开户注册、认证绕行、飞书多维表建表Schema、收款与T+N账期、售后Feedback迭代SOP",
                language="markdown",
                content=journey_md,
            ),
            StudioArtifactFile(
                path="pipeline_runner.py",
                description="v4 商用交付脚本：内置真机 LLM、飞书多维表格 OpenAPI 直连同步、增量去重 Webhook 直推与 Token 硬熔断",
                language="python",
                content=runner_py,
            ),
            StudioArtifactFile(
                path="storefront_and_outreach.md",
                description="闲鱼/小红书/Fiverr 三级定价表、破冰开发信话术与实时买单线索",
                language="markdown",
                content=storefront_md,
            ),
            StudioArtifactFile(
                path="settlement_and_delivery.md",
                description="首单收款结算单、自动发货/悬赏认领口令配置卡与防扯皮边界条款",
                language="markdown",
                content=settlement_md,
            ),
            StudioArtifactFile(
                path=".env.example",
                description="环境变量、飞书多维表格 OpenAPI 凭证、Token 单价与实盘账本 Webhook 配置模板",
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
                description="符合 openSDD V5 规范的独立演进特性规格书（含七阶端到端用户旅程基线）",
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
            "# 飞书多维表格（Feishu Bitable）OpenAPI 自动建记录与增量更新配置（配合 --sync-feishu-bitable）\n"
            "FEISHU_APP_ID=\n"
            "FEISHU_APP_SECRET=\n"
            "FEISHU_BITABLE_APP_TOKEN=\n"
            "FEISHU_BITABLE_TABLE_ID=\n\n"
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
独立商用自动化交付管线 (v3 · FD-009 首单深度交付引擎)：{item.title}
来源专案：{item.fingerprint} ({item.track_name})
内置能力：
1. 零第三方依赖直连 OpenAI / DeepSeek 兼容 /chat/completions 接口产出赛道商用交付物
2. CostCircuitBreaker 基于真实 Token 用量 (prompt_tokens / completion_tokens) 精确计费与硬熔断（上限 ¥{max_unit_cost}）
3. 单场景深度交付：站点 10 维补丁包生成 / 情报源 seen_state.json 增量去重与飞书企微 Webhook 直推 / 6页 3:4 视觉套卡 HTML 导出
4. 平台违禁词护栏自检 + 带 X-Webhook-Secret 与幂等单号的实盘账本自动记账
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import html
import json
import os
from pathlib import Path
import re
from urllib.parse import urlparse
import urllib.request
import uuid
import xml.etree.ElementTree as ET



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


def render_social_cards_html(topic: str) -> str:
    cards = [
        ("01 / COVER", f"一套跑通【{{topic[:18]}}】高效率SOP清单", ["耗时从 2.5h 压缩至 10 分钟", "按卡复制指令直接跑通全流程"]),
        ("02 / PAIN", "手工低效重复的 3 个隐形时间黑洞", ["每次从零排版输出不稳定", "缺少固定字段与发布前合规自检"]),
        ("03 / FLOW", "标准化 3 步自动化出单流水线", ["输入细分痛点提炼大纲", "绑定 3:4 视觉套卡批量出图", "挂载店铺商品卡 24h 自动秒发"]),
        ("04 / PROMPT", "高信噪比结构化指令公式", ["限定行业角色与受众痛点", "强制输出结论表+分步动作+避坑项"]),
        ("05 / ROI", "前后效率与单套成本实测账本", ["手工 150 分钟 vs 自动化 8 分钟", "单套算力成本 < ¥0.20"]),
        ("06 / PACK", "完整可编辑多维表与指令卡获取", [f"含【{{topic[:16]}}】全套可复用模板", f"人工终审卡点：{{HUMAN_CHECKPOINT}}"]),
    ]
    sections = "".join(
        f"<section class='card'><div class='no'>{{html.escape(no)}}</div><h2>{{html.escape(t)}}</h2>"
        f"<ul>{{''.join(f'<li>{{html.escape(b)}}</li>' for b in bs)}}</ul></section>"
        for no, t, bs in cards
    )
    return (
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><title>"
        + html.escape(topic)
        + "</title><style>body{{background:#EFECE4;font-family:'PingFang SC',sans-serif;padding:20px;}}"
        ".grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,330px));gap:18px;justify-content:center;}}"
        ".card{{aspect-ratio:3/4;background:#FAF8F3;border:2px solid #161615;border-radius:16px;padding:22px;display:flex;flex-direction:column;justify-content:space-between;}}"
        ".no{{font-family:monospace;color:#156646;font-weight:800;font-size:12px;}}h2{{font-size:21px;line-height:1.35;margin:10px 0;}}ul{{padding-left:18px;line-height:1.7;flex:1;}}"
        "</style></head><body><div class='grid'>"
        + sections
        + "</div></body></html>"
    )


def fetch_and_diff_feed_items(target_input: str, state_file: Path, dry_run: bool) -> tuple[list[dict], list[dict]]:
    all_items: list[dict] = []
    if not dry_run and target_input.startswith(("http://", "https://")):
        req = urllib.request.Request(target_input, headers={{"User-Agent": "AI-Venture-Monitor/3.0"}})
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read(131072).decode("utf-8", errors="ignore")
        if raw.lstrip().startswith(("{{", "[")):
            data = json.loads(raw)
            entries = data if isinstance(data, list) else (data.get("hits") or data.get("items") or data.get("results") or [])
            for e in entries[:10]:
                if not isinstance(e, dict):
                    continue
                title = str(e.get("title") or e.get("name") or "").strip()
                url = str(e.get("url") or e.get("html_url") or e.get("id") or title).strip()
                if title:
                    item_id = hashlib.sha1(f"{{title}}::{{url}}".encode("utf-8")).hexdigest()[:14]
                    all_items.append({{"id": item_id, "title": title, "url": url}})
        elif "<rss" in raw[:400].lower() or "<feed" in raw[:400].lower():
            root = ET.fromstring(raw)
            for node in list(root.iter())[:40]:
                if node.tag.lower().endswith(("item", "entry")):
                    t, u = "", ""
                    for ch in node:
                        if ch.tag.lower().endswith("title") and ch.text:
                            t = ch.text.strip()
                        elif ch.tag.lower().endswith("link"):
                            u = (ch.attrib.get("href") or ch.text or "").strip()
                    if t:
                        item_id = hashlib.sha1(f"{{t}}::{{u}}".encode("utf-8")).hexdigest()[:14]
                        all_items.append({{"id": item_id, "title": t, "url": u or target_input}})

    if not all_items:
        sample_id = hashlib.sha1(target_input.encode("utf-8")).hexdigest()[:14]
        all_items = [{{"id": sample_id, "title": f"{{target_input}} 结构化异动样本", "url": target_input}}]

    seen_ids: set[str] = set()
    if state_file.exists():
        try:
            seen_ids = set(json.loads(state_file.read_text(encoding="utf-8")).get("seen_ids") or [])
        except Exception:
            seen_ids = set()

    delta = [it for it in all_items if it["id"] not in seen_ids]
    merged_seen = list(seen_ids.union(it["id"] for it in all_items))[-500:]
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({{"seen_ids": merged_seen}}, ensure_ascii=False, indent=2), encoding="utf-8")
    return all_items, delta


def push_delta_to_webhook(webhook_url: str, delta_items: list[dict]) -> bool:
    if not webhook_url or not delta_items:
        return False
    lines = "\\n".join(f"• {{it['title']}} ({{it['url']}})" for it in delta_items[:6])
    text_msg = f"【{{OPPORTUNITY_TITLE}}】捕获 {{len(delta_items)}} 条新异动：\\n{{lines}}"
    if "feishu.cn" in webhook_url or "larksuite.com" in webhook_url:
        card_els = [
            {{
                "tag": "div",
                "text": {{
                    "tag": "lark_md",
                    "content": f"**本期新增 `{{len(delta_items)}}` 条高价值异动（已 SHA1 去重）**",
                }},
            }},
            {{"tag": "hr"}},
        ]
        for idx, it in enumerate(delta_items[:5], start=1):
            card_els.append({{
                "tag": "div",
                "text": {{
                    "tag": "lark_md",
                    "content": f"{{idx}}. **{{it['title']}}**\\n🔗 [点击核验一手信源]({{it['url']}}) ｜ 主键 `{{it['id']}}`",
                }},
            }})
        body = {{
            "msg_type": "interactive",
            "card": {{
                "config": {{"wide_screen_mode": True}},
                "header": {{
                    "template": "red",
                    "title": {{"tag": "plain_text", "content": f"🎯 {{OPPORTUNITY_TITLE[:32]}} · 实时异动"}},
                }},
                "elements": card_els,
            }},
        }}
    elif "qyapi.weixin.qq.com" in webhook_url:
        body = {{"msgtype": "text", "text": {{"content": text_msg}}}}
    else:
        body = {{"title": OPPORTUNITY_TITLE, "new_delta_count": len(delta_items), "items": delta_items, "text": text_msg}}
    req = urllib.request.Request(
        webhook_url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={{"Content-Type": "application/json"}},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=8):
        return True


def build_deliverable(
    target_input: str,
    params: dict,
    breaker: CostCircuitBreaker,
    dry_run: bool,
    state_file: Path | None = None,
) -> dict:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    run_seed = f"{{OPPORTUNITY_FINGERPRINT}}:{{target_input}}:{{uuid.uuid4().hex[:8]}}"
    run_id = "run_" + hashlib.sha1(run_seed.encode("utf-8")).hexdigest()[:12]

    live_probe_context = ""
    patch_appendix = ""
    delta_items: list[dict] = []

    if TRACK == "problem_diagnosis" and target_input.startswith(("http://", "https://")):
        parsed = urlparse(target_input)
        domain = parsed.netloc or "example.com"
        origin = f"{{parsed.scheme or 'https'}}://{{domain}}"
        site_title = domain
        if not dry_run:
            try:
                req = urllib.request.Request(target_input, headers={{"User-Agent": "AI-Venture-Audit/3.0"}})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    status_code = resp.status
                    headers = {{k.lower(): v for k, v in resp.headers.items()}}
                    body_head = resp.read(49152).decode("utf-8", errors="ignore")
                t_m = re.search(r"<title[^>]*>(.*?)</title>", body_head, flags=re.IGNORECASE | re.DOTALL)
                if t_m:
                    site_title = re.sub(r"\\s+", " ", t_m.group(1)).strip()
                findings = []
                for h_key, h_lbl in [
                    ("strict-transport-security", "HSTS"),
                    ("content-security-policy", "CSP"),
                    ("x-content-type-options", "X-Content-Type-Options"),
                    ("x-frame-options", "X-Frame-Options"),
                ]:
                    if h_key not in headers:
                        findings.append(f"缺失 {{h_lbl}}")
                if "application/ld+json" not in body_head.lower():
                    findings.append("缺失 Schema.org JSON-LD")
                live_probe_context = f"HTTP {{status_code}} ({{domain}}) 实测检出: " + ("；".join(findings) or "基础安全头齐全")
            except Exception as exc:
                live_probe_context = f"目标站点在线探测备注: {{exc}}"
        json_ld_str = json.dumps(
            {{"@context": "https://schema.org", "@type": "WebSite", "name": site_title, "url": origin}},
            ensure_ascii=False,
        )
        patch_appendix = (
            f"\\n## 可直接粘贴专属修复补丁（已填入 `{{domain}}`）\\n"
            f"```html\\n<script type=\\"application/ld+json\\">\\n{{json_ld_str}}\\n</script>\\n```\\n"
            f"```nginx\\nadd_header Strict-Transport-Security \\"max-age=31536000; includeSubDomains\\" always;\\n"
            f"add_header X-Content-Type-Options \\"nosniff\\" always;\\n```\\n"
            f"```markdown\\n# /llms.txt for {{origin}}\\n- Homepage: {{origin}}/\\n```\\n"
        )

    if TRACK == "micro_saas_arbitrage" and state_file is not None:
        try:
            _, delta_items = fetch_and_diff_feed_items(target_input, state_file, dry_run=dry_run)
            live_probe_context = f"本次增量巡检捕获 {{len(delta_items)}} 条全新未推送异动"
        except Exception as exc:
            live_probe_context = f"监控源抓取备注: {{exc}}"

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
        if patch_appendix:
            body += patch_appendix
        llm_invoked = True
    else:
        breaker.charge("local_template_synthesis", 0.0 if dry_run else min(0.05, breaker.limit_yuan * 0.2))
        body = render_track_dry_run_template(target_input, params, now_iso)
        if live_probe_context:
            body += f"\\n## 在线探测实测附加证据\\n- {{live_probe_context}}\\n"
        if delta_items:
            body += "\\n## 本次新增未推送异动明细\\n" + "\\n".join(f"- [{{it['title']}}]({{it['url']}})" for it in delta_items) + "\\n"
        if patch_appendix:
            body += patch_appendix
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
        "new_delta_count": len(delta_items),
        "delta_items": delta_items,
        "guardrail_passed": len(guard_warnings) == 0,
        "guardrail_warnings": guard_warnings,
        "human_checkpoint": HUMAN_CHECKPOINT,
        "deliverable_markdown": body,
    }}


def init_feishu_bitable_schema() -> list[str]:
    """Idempotently auto-creates any missing standard 7 columns in Feishu Bitable via OpenAPI."""
    app_id = os.getenv("FEISHU_APP_ID", "").strip()
    app_secret = os.getenv("FEISHU_APP_SECRET", "").strip()
    app_token = os.getenv("FEISHU_BITABLE_APP_TOKEN", "").strip()
    table_id = os.getenv("FEISHU_BITABLE_TABLE_ID", "").strip()
    if not (app_id and app_secret and app_token and table_id):
        print("[WARN] 未配置完整 FEISHU_APP_ID/SECRET/BITABLE_APP_TOKEN/TABLE_ID，跳过多维表格字段初始化")
        return []

    required_specs = [
        {{"field_name": "异动标题", "type": 1}},
        {{"field_name": "优先级别", "type": 3, "property": {{"options": [{{"name": "P0高优"}}, {{"name": "P1常规"}}]}}}},
        {{"field_name": "结构化商业摘要", "type": 1}},
        {{"field_name": "原始出处链接", "type": 15}},
        {{"field_name": "去重主键", "type": 1}},
        {{"field_name": "捕获时间", "type": 1}},
        {{
            "field_name": "客户反馈标记",
            "type": 3,
            "property": {{
                "options": [
                    {{"name": "待审阅"}},
                    {{"name": "👍高价值"}},
                    {{"name": "⚠️误报噪音"}},
                    {{"name": "💡申请加源"}},
                ]
            }},
        }},
    ]
    auth_req = urllib.request.Request(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        data=json.dumps({{"app_id": app_id, "app_secret": app_secret}}).encode("utf-8"),
        headers={{"Content-Type": "application/json; charset=utf-8"}},
        method="POST",
    )
    created: list[str] = []
    try:
        with urllib.request.urlopen(auth_req, timeout=8) as resp:
            tenant_token = json.loads(resp.read().decode("utf-8")).get("tenant_access_token", "")
        if not tenant_token:
            return []
        fields_url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{{app_token}}/tables/{{table_id}}/fields"
        headers = {{"Content-Type": "application/json; charset=utf-8", "Authorization": f"Bearer {{tenant_token}}"}}
        list_req = urllib.request.Request(f"{{fields_url}}?page_size=100", headers=headers, method="GET")
        with urllib.request.urlopen(list_req, timeout=8) as l_resp:
            items = (json.loads(l_resp.read().decode("utf-8")).get("data") or {{}}).get("items") or []
        existing = {{str(f.get("field_name") or "").strip() for f in items if isinstance(f, dict)}}
        for spec in required_specs:
            if spec["field_name"] in existing:
                continue
            c_req = urllib.request.Request(
                fields_url,
                data=json.dumps(spec, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(c_req, timeout=8):
                created.append(spec["field_name"])
    except Exception as exc:
        print(f"[WARN] 飞书多维表格 Schema 初始化异常: {{exc}}")
    return created


def sync_delta_to_feishu_bitable(delta_items: list[dict]) -> int:
    """Writes newly detected monitoring items directly into a Feishu Bitable table via OpenAPI batch_create."""
    if not delta_items:
        return 0
    app_id = os.getenv("FEISHU_APP_ID", "").strip()
    app_secret = os.getenv("FEISHU_APP_SECRET", "").strip()
    app_token = os.getenv("FEISHU_BITABLE_APP_TOKEN", "").strip()
    table_id = os.getenv("FEISHU_BITABLE_TABLE_ID", "").strip()
    if not (app_id and app_secret and app_token and table_id):
        print("[WARN] 未配置完整 FEISHU_APP_ID/SECRET/BITABLE_APP_TOKEN/TABLE_ID，跳过飞书多维表格直连写入")
        return 0

    auth_req = urllib.request.Request(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        data=json.dumps({{"app_id": app_id, "app_secret": app_secret}}).encode("utf-8"),
        headers={{"Content-Type": "application/json; charset=utf-8"}},
        method="POST",
    )
    try:
        with urllib.request.urlopen(auth_req, timeout=8) as resp:
            token_data = json.loads(resp.read().decode("utf-8"))
        tenant_token = token_data.get("tenant_access_token", "")
        if not tenant_token:
            print(f"[WARN] 获取飞书 tenant_access_token 失败: {{token_data}}")
            return 0

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        records = []
        for it in delta_items[:20]:
            rec_key = hashlib.sha1(f"{{it.get('title', '')}}::{{it.get('url', '')}}".encode("utf-8")).hexdigest()[:14]
            records.append({{
                "fields": {{
                    "异动标题": str(it.get("title") or "")[:200],
                    "优先级别": "P0高优",
                    "结构化商业摘要": f"来自自动巡检管线（{{OPPORTUNITY_TITLE[:24]}}），建议核查并跟进。",
                    "原始出处链接": {{"text": "查看原始信源", "link": str(it.get("url") or "https://feishu.cn")}},
                    "去重主键": rec_key,
                    "捕获时间": now_str,
                    "客户反馈标记": "待审阅",
                }}
            }})

        api_url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{{app_token}}/tables/{{table_id}}/records/batch_create"
        write_req = urllib.request.Request(
            api_url,
            data=json.dumps({{"records": records}}, ensure_ascii=False).encode("utf-8"),
            headers={{
                "Content-Type": "application/json; charset=utf-8",
                "Authorization": f"Bearer {{tenant_token}}",
            }},
            method="POST",
        )
        with urllib.request.urlopen(write_req, timeout=10) as w_resp:
            w_data = json.loads(w_resp.read().decode("utf-8"))
        if w_data.get("code") == 0:
            return len(records)
        print(f"[WARN] 飞书多维表格写入返回异常: {{w_data}}")
    except Exception as exc:
        print(f"[WARN] 飞书多维表格 OpenAPI 同步失败: {{exc}}")
    return 0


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
    parser.add_argument("--input", default="默认种子客户/首单验证目标", help="目标网址、悬赏链接、监控源或细分选题")
    parser.add_argument(
        "--wedge",
        choices=["med_gov_tender", "cross_border_ecom", "custom"],
        default="custom",
        help="场景1黄金抢滩切口预设（医疗政采招投标 / 跨境竞品断货调价 / 自定义输入）",
    )
    parser.add_argument("--output-dir", default="./output", help="成品交付包输出目录")
    parser.add_argument("--state-file", default="", help="增量监控去重状态文件路径（默认 <output-dir>/seen_state.json）")
    parser.add_argument("--push-webhook", default="", help="飞书/企微/自定义订阅群 Webhook URL（仅当存在新增异动时推送）")
    parser.add_argument("--init-feishu-schema", action="store_true", help="免手工建表：自动通过飞书 OpenAPI 补齐7列标准字段")
    parser.add_argument("--sync-feishu-bitable", action="store_true", help="通过飞书 OpenAPI 将新增异动直接写入飞书多维表格")
    parser.add_argument(
        "--interval-minutes",
        type=int,
        default=0,
        help="守护巡检间隔分钟数（0=单次执行；240=每4h欧美卡点标准档；30=VIP高频档；15=Prime Day/黑五大促战时档）",
    )
    parser.add_argument("--html-cards", action="store_true", help="同时导出小红书 6 页 3:4 视觉杂志套卡 HTML")
    parser.add_argument("--max-cost", type=float, default=MAX_UNIT_COST_YUAN, help="单次算力成本硬熔断阈值 (¥)")
    parser.add_argument("--dry-run", action="store_true", help="离线安全干跑自检模式")
    parser.add_argument("--report-ledger", action="store_true", help="将实耗成本自动幂等回传至 AI 机会雷达实盘账本")
    args = parser.parse_args()

    effective_input = args.input
    if args.wedge == "med_gov_tender" and effective_input == "默认种子客户/首单验证目标":
        effective_input = "https://news.google.com/rss/search?q=site:gov.cn+%E5%8C%BB%E9%99%A2+%E9%87%87%E8%B4%AD+OR+%E6%8B%9B%E6%A0%87+%E5%8C%BB%E7%96%97%E8%AE%BE%E5%A4%87&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
    elif args.wedge == "cross_border_ecom" and effective_input == "默认种子客户/首单验证目标":
        effective_input = "https://us.ugreen.com/products.json?limit=25"

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    state_path = Path(args.state_file) if args.state_file else (out_dir / "seen_state.json")

    import time as _time

    schema_initialized = False
    while True:
        breaker = CostCircuitBreaker(limit_yuan=args.max_cost)
        result = build_deliverable(
            effective_input,
            DEFAULT_VALIDATED_PARAMS,
            breaker,
            dry_run=args.dry_run,
            state_file=state_path,
        )

        if args.init_feishu_schema and not args.dry_run and not schema_initialized:
            result["feishu_created_fields"] = init_feishu_bitable_schema()
            schema_initialized = True

        pushed = False
        if args.push_webhook and result.get("new_delta_count", 0) > 0:
            pushed = push_delta_to_webhook(args.push_webhook, result.get("delta_items") or [])
        result["webhook_pushed"] = pushed

        feishu_synced = 0
        if args.sync_feishu_bitable and not args.dry_run and result.get("new_delta_count", 0) > 0:
            feishu_synced = sync_delta_to_feishu_bitable(result.get("delta_items") or [])
        result["feishu_bitable_synced_count"] = feishu_synced

        if TRACK == "social_content_matrix" or args.html_cards:
            cards_file = out_dir / "deliverable_cards.html"
            cards_file.write_text(render_social_cards_html(effective_input), encoding="utf-8")
            result["html_cards_file"] = str(cards_file)

        md_file = out_dir / "deliverable_output.md"
        meta_file = out_dir / "execution_receipt.json"
        md_file.write_text(result["deliverable_markdown"], encoding="utf-8")
        meta_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

        if args.report_ledger and not args.dry_run:
            post_cost_to_radar_ledger(result["run_id"], result["spent_cost_yuan"], f"自动执行交付: {{effective_input[:40]}}")

        print(
            f"[OK] 交付物已生成: {{md_file}} | LLM真机调用: {{result['llm_invoked']}} | "
            f"新增异动: {{result['new_delta_count']}} | Webhook状态差分推送: {{pushed}} | 飞书入表: {{feishu_synced}} | "
            f"实耗成本: ¥{{result['spent_cost_yuan']}} / 熔断上限 ¥{{result['cost_ceiling_yuan']}}"
        )
        print(f"[HUMAN CHECKPOINT] {{HUMAN_CHECKPOINT}}")
        if args.interval_minutes <= 0 or args.dry_run:
            break
        print(f"[DAEMON] 进入高频守护模式，将在 {{args.interval_minutes}} 分钟后执行下一班状态差分巡检...")
        _time.sleep(max(60, args.interval_minutes * 60))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

    def _render_settlement_markdown(
        self,
        item: MarketplaceOpportunity,
        tiers: list[StudioPricingTier],
    ) -> str:
        entry = tiers[0]
        std = tiers[1] if len(tiers) > 1 else tiers[0]
        return f"""# 《{item.title}》首单收款结算单、自动发货配置与防扯皮边界合同

- **专案编号**：`{item.fingerprint}`（{item.track_name}）
- **推荐首单切入款**：**{entry.tier_name}**（`{entry.price_label}`） → 复购主力款 **{std.tier_name}**（`{std.price_label}`）

---

## 一、各渠道零摩擦收款与自动发货 / 托管认领配置卡

### 1. 闲鱼 / 小红书店铺（适合 ¥9.9 - ¥399 标准化虚拟资料与体检包）
- **自动发货口令设置**：将 `deliverables/` 下跑出的成品或专属飞书文档只读复制链接设为拍下自动发送，附言：『感谢支持！基础通用包已秒发；如需针对您的网址/业务定制专属补丁包，请直接留言目标链接，24h 内人工复核交付。』
- **防白嫖策略**：破冰时仅发送前 2 项实测问题截图或加水印的 2 张预览卡，拍下担保订单后再发送完整可复制代码包/无水印源文件。

### 2. GitHub Algora / Polar.sh / Upwork（适合 $50 - $500 技术悬赏与外包单）
- **锁定认领标准指令**：在目标 Issue 下先发送 `/attempt #<issue_number>` 并贴出本地复现日志摘要；
- **提交 PR 自动结算指令**：PR 正文首行写明 `Fixes #<issue_number>` 与 `/claim #<issue_number>`，确保合并时触发平台自动分账。

---

## 二、客户确认与防范围蔓延（Anti-Scope-Creep）三原则
1. **客观验收红线**：{item.acceptance_and_settlement}
2. **明确不包含项**：本报价仅覆盖约定的结构化交付清单，不包含客户私有服务器运维代管、第三方付费 SaaS 账号代买或无上限改稿（默认含 1 次基于原始需求的微调）。
3. **交付前唯一人工终审（30 秒）**：{item.human_checkpoint}
"""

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
            f"- **[可抢度 {s.readiness_score}分 · {s.estimated_payout or '实单线索'}]** [{s.title}]({s.url}) — _{s.source_label}_"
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

## 四、当前可直接切入的实时买单线索（按首单可抢度降序）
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

本工程包由 **AI 机会雷达 · L3 投产交付工坊** 自动导出，旨在帮助独立超级个体在 **1 小时内** 完成从「账号注册与资质认证 → 载体搭建 → 收款配置 → 真机交付 → 售后 Feedback 迭代」的端到端商业闭环。

## 目录结构（8 大商用标准件）
- `user_journey_playbook.md`：**必读！七阶端到端用户旅程作战手册**（含开户入口、无执照冷启动绕行、飞书多维表格 7 列建表 Schema、收款方式与 T+N 到账周期、售后 Feedback 问卷模板）
- `pipeline_runner.py`：v4 商用生产脚本（内置 `MAX_UNIT_COST_YUAN=¥{max_unit_cost}` 硬熔断、站点补丁/3:4套卡生成、飞书多维表格 `--sync-feishu-bitable` 直连写入、增量去重 `--push-webhook` 直推）
- `storefront_and_outreach.md`：三级梯度定价表、闲鱼/小红书/Fiverr 商品标题与首单破冰私信话术
- `settlement_and_delivery.md`：首单收款结算单、自动发货/Algora 认领口令配置与防扯皮边界条款
- `{sample_path}`：可直接发给种子客户预览的首批实测样稿
- `.env.example`：API 密钥、飞书多维表格 OpenAPI 凭证与实盘对账 Webhook 配置模板
- `SDD/spec.md`：符合 `openSDD` V5 规范的独立特性立项规格书（含端到端用户旅程基线）

## 快速启动（4 步跑通端到端闭环）

```bash
# 0. 先打开 user_journey_playbook.md 按第1-4阶完成开户、认证、飞书建表/店铺与收款绑定

# 1. 本地安全干跑自检（零外部开销，验证交付物产出与成本熔断器）
python3 pipeline_runner.py --dry-run --input "首单种子客户目标"

# 2. 查看 output/deliverable_output.md 与 settlement_and_delivery.md，完成商品上架或发送带证据破冰信

# 3. 正式交付（监控类可同时加 --sync-feishu-bitable 自动写入飞书多维表格 + --push-webhook 推群）
cp .env.example .env
python3 pipeline_runner.py --input "真实客户URL或监控源" --sync-feishu-bitable --report-ledger
```

## 48 小时首单现金流行动清单
{mvp_lines}
"""

