from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from backend.llm import LLMClient
from backend.models import (
    MONETIZATION_TRACK_META,
    MonetizationOpportunity,
    MonetizationTrack,
    SourceSignal,
    TechInsightItem,
    WorkflowStep,
)

logger = logging.getLogger(__name__)

AGENT2_SYSTEM_PROMPT = """你是「Agent 2：AI 自动变现与商业套利研究专家」。
你将接收「Agent 1」提炼的最新 AI 分层技术突破与新解锁能力、实时市场悬赏/开源信号，以及当前机会市场的「存量活跃机会账本」与「证伪淘汰避坑库」，深度研究可落地的**AI 自动/半自动价值变现机会**。

必须覆盖以下六大核心变现赛道（共输出 6-8 个高实操度机会，每个机会必须聚焦具体细分人群、平台与闭环打法，严禁生搬硬套笼统通用标题）：
1. video_generation：视觉/音视频内容自动化合成与多平台流量/带货/拉新变现
2. auto_dev_delivery：代码悬赏、垂直插件/脚本或自动化工程测试按单承接与客观验收交付
3. problem_diagnosis：数字化资产体检、故障根因排查、合规/性能诊断及可验收修复包结算
4. qa_revenue_share：高商业意图问答检索增强创作、搜索长尾占位与平台分润/联盟返佣
5. social_content_matrix：图文社区视觉卡片自动化生产、数字资产自动交付或品牌合作分佣
6. micro_saas_arbitrage：垂直领域信息差巡检、工作流插件或轻量数据订阅服务

【跨期去重与拓新铁律】：
- 若本期新技术能显著增强【存量活跃机会账本】中某条已有机会，请在 `matched_fingerprint` 字段原样填入该存量机会的 `fingerprint`（每期跨期升级最多不超过 2 条），严禁换个同义词标题重复新建同款方案！
- 其余名额必须结合本期实时新信号挖掘与存量账本在**目标细分场景、交付载体或变现切口**上明显区分的全新机会。
- 为每个机会附带契合该细分方案真实定价与成本结构的 `sandbox_params_hint`（仅填对应赛道关键测算参数，如客单价/年费/悬赏额/转化率/目标URL）。

对每一个变现机会，必须客观严谨地给出量化评估（严禁夸大暴富神话，必须如实标注平台风控与人工审核卡点）：
- roi_score：0-100 综合 ROI 评分（综合投入产出比、回本速度、复制边际成本）
- difficulty_score：1-10 落地难度（1最简单，10最难）
- difficulty_level："低门槛快启动" | "中等工程化" | "高壁垒深水区"
- automation_rate：0-100 全链路自动化百分比
- human_checkpoint：唯一需要人工介入确认的关键环节
- workflow_steps：从找需求/选题 -> AI生产/编码 -> 自动质检/单测 -> 交付/发布结算的完整流水线
- mvp_48h_plan：普通开发者或超级个体在 48 小时内低成本验证第一单的 3-4 步行动清单

请严格输出如下 JSON 对象结构（全部使用中文）：
{
  "opportunities": [
    {
      "track": "video_generation | auto_dev_delivery | problem_diagnosis | qa_revenue_share | social_content_matrix | micro_saas_arbitrage",
      "matched_fingerprint": "若属存量机会跨期升级则填原opp_xxxx，全新细分切口填\"\"",
      "title": "具体细分变现方案名称",
      "tagline": "一句话核心赚钱逻辑与效率差来源",
      "target_platforms": ["平台1", "平台2"],
      "linked_insight_ids": ["关联的Agent1洞察ID"],
      "linked_tech_summary": "调用了哪项底层/中间层新能力实现降本提效",
      "roi_score": 88,
      "expected_monthly_revenue": "¥4,000 - ¥18,000 / 单管线",
      "startup_cost": "¥150 - ¥350/月（API与轻量云）",
      "payback_period": "7 - 14 天",
      "gross_margin": "82% - 90%",
      "difficulty_score": 4,
      "difficulty_level": "低门槛快启动",
      "automation_rate": 86,
      "human_checkpoint": "发布前30秒人工浏览封面与合规词确认",
      "tech_stack_required": ["组件1", "组件2"],
      "sandbox_params_hint": {"annual_price_yuan": 399, "paid_subscribers": 15},
      "workflow_steps": [
        {"step": 1, "stage": "需求捕获", "action": "具体自动化动作", "automation_mode": "全自动"},
        {"step": 2, "stage": "生产执行", "action": "具体自动化动作", "automation_mode": "全自动"},
        {"step": 3, "stage": "质检发布", "action": "具体动作", "automation_mode": "人工卡点确认"}
      ],
      "mvp_48h_plan": ["第1步...", "第2步...", "第3步..."],
      "acceptance_and_settlement": "具体验收标准与平台分红/回款路径",
      "user_journey": {
        "account_and_registration": "需注册哪些平台账号、个人版还是企业/团队空间及API开通路径",
        "kyc_and_certification": "是否需实名、保证金、创作者等级、营业执照或W-8BEN税务表，及无执照个人冷启动绕行方案",
        "workspace_and_asset_provisioning": "交付载体如何建置（如飞书多维表格字段结构与自动写入权限、店铺自动发货配置）",
        "payment_and_settlement": "配置什么收款方式、什么节点触发收款、具体几天到账（T+0/T+7/Net-30）与费率",
        "delivery_and_acceptance_journey": "从获客试阅钩子到正式交付与防扯皮验收的完整交互路径",
        "feedback_collection_mechanism": "交付后如何采集买方Feedback（如误报噪音/新增源申请/好评追评）与指标",
        "iteration_and_expansion_loop": "基于客户反馈如何优化规则/Prompt并推进包年续费或高客单定制扩品"
      },
      "commercial_valuation": {
        "winning_vertical_wedge": "基于MIT抢滩市场八准则锁定的唯一黄金细分垂域切口（拒绝泛行业大空话）",
        "why_this_wedge_wins": "为什么选该垂域（预算充足度、痛点紧迫度、完整产品闭环与低巨头盘踞论证）",
        "success_case_archetype": "同方向真实有效成功标杆案例拆解（切了什么具体场景、怎么收费、为什么成）",
        "failure_anti_pattern": "同方向典型失败反面教材拆解（为什么泛化或错配会失败）",
        "target_buyer_persona": "核心买单决策人画像与核心待办任务（JTBD）",
        "odi_importance_score": 9.0,
        "odi_satisfaction_score": 3.8,
        "sam_user_volume": "自下而上可计数的目标垂域用户总量（Bottom-Up SAM）",
        "som_12m_target": "超级个体12个月单渠道可触达成交客户数与年净营收盘（Actionable SOM）",
        "channel_persona_fit": "Reforge画像与平台契合度诊断",
        "channel_fit_score": 85,
        "reach_and_conversion_funnel": "平台信息接触率与转化漏斗概率（曝光/触达率 -> 点击/回复率 -> 付费转化率 -> 每百次触达成单数）",
        "willingness_to_pay_analysis": "Simon-Kucher付费意愿与硬预算（增收/替人/合规止损）归属分析",
        "wtp_value_anchor": "替代方案成本 vs 建议定价及价值价格比倍数（如 15x）",
        "wtp_score": 86
      },
      "risk_warnings": ["风险与规避手段1", "风险与规避手段2"],
      "reference_links": [{"title": "平台或参考项目", "url": "https://..."}]
    }
  ]
}"""


def _fingerprint(track: str, title: str) -> str:
    norm = f"{track}:{title.strip().lower()}"
    return "opp_" + hashlib.sha1(norm.encode("utf-8")).hexdigest()[:12]


class MonetizationResearchAgent:
    """Agent 2: Evaluates automated AI monetization plays, ROI, difficulty, automation rate, and 7-stage E2E user journeys."""

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    async def research(
        self,
        insights: list[TechInsightItem],
        signals: list[SourceSignal],
        high_roi_threshold: int = 82,
        falsified_memory: list[dict[str, str]] | None = None,
        existing_inventory: list[dict[str, Any]] | None = None,
        proven_winners: list[dict[str, Any]] | None = None,
        stoploss_warnings: list[dict[str, Any]] | None = None,
        customer_feedbacks: list[dict[str, Any]] | None = None,
    ) -> list[MonetizationOpportunity]:
        from backend.marketplace.dedup import matches_falsified_memory

        if self.llm.is_configured:
            try:
                insight_payload = [
                    {
                        "id": ins.id,
                        "layer": ins.layer_name,
                        "grade": ins.grade.value,
                        "title": ins.title,
                        "unlocked_capabilities": ins.unlocked_capabilities,
                        "cost_trend": ins.cost_trend,
                    }
                    for ins in insights
                ]
                bounty_and_product_signals = [
                    {
                        "source": s.source_label,
                        "title": s.title,
                        "url": s.url,
                        "metrics": s.metrics,
                        "intent": s.signal_intent,
                        "payout": s.estimated_payout,
                    }
                    for s in signals
                    if s.source_type in {"github_bounty", "hn_demand", "hackernews", "github_repo"}
                ][:18]
                winners_block = ""
                if proven_winners:
                    winners_block = (
                        "\n\n【实盘已验证盈利赢家（已产生真实正现金流，请优先围绕这些已跑通能力底座横向扩展新细分行业/新渠道裂变放大）】：\n"
                        f"{json.dumps(proven_winners[:8], ensure_ascii=False, indent=2)}"
                    )
                stoploss_block = ""
                if stoploss_warnings:
                    stoploss_block = (
                        "\n\n【实盘止损熔断预警（以下专案实操投入多次或耗费成本仍零净利，切勿同质化复制，请重构获客切口或避开）】：\n"
                        f"{json.dumps(stoploss_warnings[:8], ensure_ascii=False, indent=2)}"
                    )
                feedback_block = ""
                if customer_feedbacks:
                    feedback_block = (
                        "\n\n【真实售后客户 Feedback 与待落地优化点（请在升级存量机会或设计新机会时，直接吸收这些真实买方反馈优化端到端用户旅程与交付规则）】：\n"
                        f"{json.dumps(customer_feedbacks[:10], ensure_ascii=False, indent=2)}"
                    )
                inventory_block = ""
                if existing_inventory:
                    inventory_block = (
                        "\n\n【机会市场存量活跃机会账本（相同商业闭环必须复用 matched_fingerprint，其余请开拓差异化新切口）】：\n"
                        f"{json.dumps(existing_inventory[:18], ensure_ascii=False, indent=2)}"
                    )
                falsified_block = ""
                if falsified_memory:
                    falsified_block = (
                        "\n\n【已证伪淘汰避坑记忆库（此前经沙箱实测不可行，严禁换词重提以下死路）】：\n"
                        f"{json.dumps(falsified_memory[:12], ensure_ascii=False, indent=2)}"
                    )
                user_prompt = (
                    "请结合以下 Agent 1 输出的最新 AI 技术分层能力解锁清单，以及实时抓取的买单悬赏/痛点/开源信号，"
                    "从【账号注册→资质认证→载体建置→收款方式与T+N到账周期→交付验收→客户Feedback回收→持续迭代扩品】完整端到端用户旅程视角，"
                    "设计并量化评估 7 个高可行性的 AI 自动变现机会：\n\n"
                    f"【Agent 1 解锁技术信号】：\n{json.dumps(insight_payload, ensure_ascii=False, indent=2)}\n\n"
                    f"【实时市场与买单线索信号】：\n{json.dumps(bounty_and_product_signals, ensure_ascii=False, indent=2)}"
                    f"{winners_block}"
                    f"{stoploss_block}"
                    f"{feedback_block}"
                    f"{inventory_block}"
                    f"{falsified_block}"
                )
                raw = await self.llm.complete_json(AGENT2_SYSTEM_PROMPT, user_prompt)
                parsed = self._parse_llm_opportunities(
                    raw.get("opportunities", []),
                    high_roi_threshold,
                    existing_inventory=existing_inventory,
                )
                if parsed:
                    filtered = [o for o in parsed if not matches_falsified_memory(o, falsified_memory)] or parsed
                    filtered.sort(key=lambda x: x.roi_score, reverse=True)
                    return filtered
            except Exception as exc:
                logger.warning("Agent 2 LLM call failed, switching to structured ROI research engine: %s", exc)

        grounded = self._build_grounded_opportunities(insights, signals, high_roi_threshold)
        if falsified_memory:
            remaining = [o for o in grounded if not matches_falsified_memory(o, falsified_memory)]
            if remaining:
                return remaining
        return grounded

    def _parse_llm_opportunities(
        self,
        items: list[dict[str, Any]],
        high_roi_threshold: int,
        existing_inventory: list[dict[str, Any]] | None = None,
    ) -> list[MonetizationOpportunity]:
        out: list[MonetizationOpportunity] = []
        valid_modes = {"全自动", "AI主导+人工抽检", "人工卡点确认"}
        valid_levels = {"低门槛快启动", "中等工程化", "高壁垒深水区"}
        known_inventory_tracks = {
            str(entry.get("fingerprint")): str(entry.get("track"))
            for entry in (existing_inventory or [])
            if entry.get("fingerprint")
        }

        for idx, item in enumerate(items):
            track_str = str(item.get("track", MonetizationTrack.MICRO_SAAS.value))
            if track_str not in MONETIZATION_TRACK_META:
                track_str = MonetizationTrack.MICRO_SAAS.value
            track = MonetizationTrack(track_str)
            track_meta = MONETIZATION_TRACK_META[track.value]

            title = str(item.get("title") or f"AI 自动变现方案 #{idx + 1}")
            matched_fp = str(item.get("matched_fingerprint") or "").strip()
            if matched_fp and known_inventory_tracks.get(matched_fp) == track.value:
                fp = matched_fp
            else:
                fp = _fingerprint(track.value, title)

            raw_hint = item.get("sandbox_params_hint")
            sandbox_hint = dict(raw_hint) if isinstance(raw_hint, dict) else {}

            roi_score = max(30, min(98, int(item.get("roi_score") or 78)))
            diff_score = max(1, min(10, int(item.get("difficulty_score") or 5)))
            diff_level = str(item.get("difficulty_level") or "")
            if diff_level not in valid_levels:
                diff_level = "低门槛快启动" if diff_score <= 4 else ("中等工程化" if diff_score <= 7 else "高壁垒深水区")

            steps: list[WorkflowStep] = []
            for s_idx, st in enumerate(item.get("workflow_steps") or [], start=1):
                if not isinstance(st, dict):
                    continue
                mode = str(st.get("automation_mode") or "全自动")
                if mode not in valid_modes:
                    mode = "AI主导+人工抽检"
                steps.append(
                    WorkflowStep(
                        step=int(st.get("step") or s_idx),
                        stage=str(st.get("stage") or f"环节 {s_idx}"),
                        action=str(st.get("action") or ""),
                        automation_mode=mode,  # type: ignore[arg-type]
                    )
                )

            refs = [
                {"title": str(r.get("title", "参考入口")), "url": str(r.get("url"))}
                for r in (item.get("reference_links") or [])
                if isinstance(r, dict) and r.get("url")
            ]

            from backend.journey.service import build_end_to_end_user_journey
            from backend.models import CommercialValuationAnalysis
            from backend.valuation.service import (
                AUTHORITATIVE_METHODOLOGY_STACK,
                compute_cvi_and_verdict,
                compute_odi_score,
                ensure_opportunity_commercial_valuation,
            )

            platforms_clean = [str(p) for p in (item.get("target_platforms") or [])][:5]
            cp_clean = str(item.get("human_checkpoint") or "交付/发布前人工终审")
            settle_clean = str(item.get("acceptance_and_settlement") or "")
            raw_uj = item.get("user_journey") if isinstance(item.get("user_journey"), dict) else None
            uj_obj = build_end_to_end_user_journey(
                track=track,
                title=title,
                target_platforms=platforms_clean,
                human_checkpoint=cp_clean,
                acceptance_and_settlement=settle_clean,
                raw_llm_journey=raw_uj,
            )

            raw_cv = item.get("commercial_valuation") if isinstance(item.get("commercial_valuation"), dict) else None
            cv_init: CommercialValuationAnalysis | None = None
            if raw_cv:
                try:
                    imp_v = float(raw_cv.get("odi_importance_score") or 8.5)
                    sat_v = float(raw_cv.get("odi_satisfaction_score") or 4.2)
                    odi_v = compute_odi_score(imp_v, sat_v)
                    cfit_v = int(raw_cv.get("channel_fit_score") or 82)
                    wtp_v = int(raw_cv.get("wtp_score") or 82)
                    cvi_v, verd_v = compute_cvi_and_verdict(odi_v, cfit_v, wtp_v)
                    cv_init = CommercialValuationAnalysis(
                        methodology_stack=list(AUTHORITATIVE_METHODOLOGY_STACK),
                        winning_vertical_wedge=str(raw_cv.get("winning_vertical_wedge") or ""),
                        why_this_wedge_wins=str(raw_cv.get("why_this_wedge_wins") or ""),
                        success_case_archetype=str(raw_cv.get("success_case_archetype") or ""),
                        failure_anti_pattern=str(raw_cv.get("failure_anti_pattern") or ""),
                        target_buyer_persona=str(raw_cv.get("target_buyer_persona") or ""),
                        odi_importance_score=imp_v,
                        odi_satisfaction_score=sat_v,
                        odi_opportunity_score=odi_v,
                        sam_user_volume=str(raw_cv.get("sam_user_volume") or ""),
                        som_12m_target=str(raw_cv.get("som_12m_target") or ""),
                        channel_persona_fit=str(raw_cv.get("channel_persona_fit") or ""),
                        channel_fit_score=cfit_v,
                        reach_and_conversion_funnel=str(raw_cv.get("reach_and_conversion_funnel") or ""),
                        willingness_to_pay_analysis=str(raw_cv.get("willingness_to_pay_analysis") or ""),
                        wtp_value_anchor=str(raw_cv.get("wtp_value_anchor") or ""),
                        wtp_score=wtp_v,
                        cvi_score=cvi_v,
                        strategic_verdict=verd_v,
                    )
                except Exception:
                    cv_init = None

            opp_obj = MonetizationOpportunity(
                id=f"{fp}_{idx + 1}",
                fingerprint=fp,
                track=track,
                track_name=track_meta["name"],
                title=title,
                tagline=str(item.get("tagline") or ""),
                target_platforms=platforms_clean,
                linked_insight_ids=[str(i) for i in (item.get("linked_insight_ids") or [])],
                linked_tech_summary=str(item.get("linked_tech_summary") or ""),
                roi_score=roi_score,
                expected_monthly_revenue=str(item.get("expected_monthly_revenue") or "¥3,000 - ¥10,000"),
                startup_cost=str(item.get("startup_cost") or "¥200/月"),
                payback_period=str(item.get("payback_period") or "14 天"),
                gross_margin=str(item.get("gross_margin") or "80%"),
                difficulty_score=diff_score,
                difficulty_level=diff_level,  # type: ignore[arg-type]
                automation_rate=max(20, min(98, int(item.get("automation_rate") or 80))),
                human_checkpoint=cp_clean,
                tech_stack_required=[str(t) for t in (item.get("tech_stack_required") or [])],
                workflow_steps=steps,
                mvp_48h_plan=[str(p) for p in (item.get("mvp_48h_plan") or [])],
                acceptance_and_settlement=settle_clean,
                risk_warnings=[str(w) for w in (item.get("risk_warnings") or [])],
                reference_links=refs,
                is_high_roi_alert=roi_score >= high_roi_threshold,
                matched_fingerprint=matched_fp,
                sandbox_params_hint=sandbox_hint,
                user_journey=uj_obj,
                commercial_valuation=cv_init,
            )
            ensure_opportunity_commercial_valuation(opp_obj)
            out.append(opp_obj)
        return out

    def _build_grounded_opportunities(
        self,
        insights: list[TechInsightItem],
        signals: list[SourceSignal],
        high_roi_threshold: int,
    ) -> list[MonetizationOpportunity]:
        ins_ids = {ins.id for ins in insights}

        def _pick_ids(*candidates: str) -> list[str]:
            found = [c for c in candidates if c in ins_ids]
            return found or ([insights[0].id] if insights else [])

        live_bounties = [
            {"title": f"实时悬赏单：{s.title[:56]}", "url": s.url}
            for s in signals
            if s.source_type == "github_bounty"
        ][:3]
        live_repos = [
            {"title": f"开源工具参考：{s.title[:56]}", "url": s.url}
            for s in signals
            if s.source_type == "github_repo"
        ][:2]

        raw_playbooks: list[dict[str, Any]] = [
            {
                "track": MonetizationTrack.SOCIAL_MATRIX,
                "title": "小红书高审美垂直知识图卡矩阵 + 虚拟资料库/商单自动变现",
                "tagline": "利用大模型结构化拆解痛点 + HTML/CSS 杂志级模板自动渲染 8 图干货卡，引流自动发虚拟资料与蒲公英商单",
                "target_platforms": ["小红书", "闲鱼自动发货", "小红书蒲公英/买手橱窗", "微信小店虚拟商品"],
                "linked_insight_ids": _pick_ids("ins_l4_aesthetic_layout", "ins_l3_mcp_sandbox", "ins_l3_eval_guardrail"),
                "linked_tech_summary": "依托 L4 代码驱动型高审美排版（零中文错字）与 L3 去 AI 味质检管线，单套精品笔记成本 < ¥0.08",
                "roi_score": 91,
                "expected_monthly_revenue": "¥5,000 - ¥22,000（2-3个细分垂类号组合）",
                "startup_cost": "¥120 - ¥260/月（文本 API + 自动发货工具）",
                "payback_period": "5 - 10 天",
                "gross_margin": "88% - 94%",
                "difficulty_score": 3,
                "difficulty_level": "低门槛快启动",
                "automation_rate": 88,
                "human_checkpoint": "手机端预览生成的套图封面标题，人工在真机点击发布（规避模拟器群控封号）",
                "tech_stack_required": ["DeepSeek/Claude 结构化文案", "HTML/CSS 精品图卡模板库", "Playwright 高清截图渲染", "阿奇索/闲鱼虚拟自动发货"],
                "workflow_steps": [
                    {"step": 1, "stage": "低粉爆款挖掘", "action": "每日定时抓取垂直赛道（AI办公提效模板/考公复盘清单/装修避坑表）近7天低粉高收藏笔记痛点", "automation_mode": "全自动"},
                    {"step": 2, "stage": "干货重构与质检", "action": "注入真实实测数据生成结构化 JSON 干货，由审校 Agent 剔除违规导流词与空洞套话", "automation_mode": "全自动"},
                    {"step": 3, "stage": "杂志级套图渲染", "action": "自动套用 6 套高对比度 CSS 卡片模板，输出 3:4 超清 PNG 首图与 7 张内页干货图", "automation_mode": "全自动"},
                    {"step": 4, "stage": "真机一键发布与自动成交", "action": "推送图文包到手机确认发布；用户挂载店铺下单 ¥9.9-¥39.9 配套 Notion/Excel 资料包全自动秒发", "automation_mode": "人工卡点确认"},
                ],
                "mvp_48h_plan": [
                    "第 1 天上午：选定 1 个高刚需付费细分赛道（如『外贸开发信 AI 自动化 SOP 模板』或『体制内公文排错指令包』）。",
                    "第 1 天下午：用 HTML/CSS 写好 3 套固定高颜值封面+清单内页模板，接入脚本批量生成首批 10 篇套图笔记与 1 份高价值交付资料包。",
                    "第 2 天：上架小红书专业号店铺/闲鱼自动发货商品，每日早晚发布 2 篇测试首图点击率（目标 CTR > 8%），跑通首单自然成交。",
                ],
                "acceptance_and_settlement": "虚拟资料商品付款即自动发网盘兑换码，零售后边际成本；千粉后同步开通小红书蒲公英接 AI 工具品牌商单（¥300-¥1,500/篇）。",
                "risk_warnings": [
                    "严禁使用群控外挂或云控脚本自动登录小红书发帖，极易触发设备指纹封禁；务必采用『云端全自动产图 + 真机30秒点发布』。",
                    "严禁在正文/评论区硬留微信号，统一通过平台合规店铺虚拟商品或群聊组件承接转化。",
                ],
                "reference_links": [
                    {"title": "小红书蒲公英创作者商业合作中心", "url": "https://pgy.xiaohongshu.com/"},
                    *live_repos[:1],
                ],
            },
            {
                "track": MonetizationTrack.AUTO_DEV,
                "title": "GitHub 开源悬赏单 (Algora/Opire) 与标准化微开发任务自动承接交付",
                "tagline": "实时监听全球新发布的 $50-$800 标准化开源悬赏 Issue 与爬虫/SDK 适配小单，沙箱自动编码跑通 CI 后提交 PR 结算",
                "target_platforms": ["GitHub Open Bounties", "Algora.io", "Opire.dev", "Upwork 固定价脚本单", "电鸭/程序员客栈轻量单"],
                "linked_insight_ids": _pick_ids("ins_l2_reasoning_model", "ins_l3_mcp_sandbox", "ins_l1_quant_infer"),
                "linked_tech_summary": "依托 L2 仓库级代码推理模型与 L1 低成本多轮测试自修复循环，自动完成定位、写补丁与补单元测试",
                "roi_score": 89,
                "expected_monthly_revenue": "$800 - $3,500（约 ¥5,800 - ¥25,000，按每月合入 6-12 单计）",
                "startup_cost": "¥200 - ¥450/月（Coding 模型 API + Docker 测试沙箱）",
                "payback_period": "首单合入即回本（通常 3 - 7 天）",
                "gross_margin": "80% - 88%",
                "difficulty_score": 6,
                "difficulty_level": "中等工程化",
                "automation_rate": 82,
                "human_checkpoint": "提交 PR 前人工 Code Review 5 分钟，确认符合仓库代码风格且不构成垃圾 AI PR",
                "tech_stack_required": ["GitHub Webhook / Search API", "Docker 隔离编译测试沙箱", "Coding Agent (Claude/DeepSeek-R1/Codex)", "自动化测试覆盖率校验"],
                "workflow_steps": [
                    {"step": 1, "stage": "悬赏单实时雷达", "action": "每 15 分钟扫描 GitHub label:bounty / Algora 新增任务，由评估 Agent 过滤出『复现清晰、含现有测试框架、改动文件 <= 5 个』的高胜率单", "automation_mode": "全自动"},
                    {"step": 2, "stage": "沙箱克隆与复现", "action": "自动拉起隔离容器克隆目标仓库，编写失败复现单测（Fail-to-Pass Test）锁定问题边界", "automation_mode": "全自动"},
                    {"step": 3, "stage": "补丁生成与CI自检", "action": "Coding Agent 生成修复方案并迭代运行 pytest/vitest/cargo test 及 linter，直至全部绿灯", "automation_mode": "AI主导+人工抽检"},
                    {"step": 4, "stage": "人工终审与PR交付", "action": "开发者审核 Diff 质量后提交干净 PR 并附完整测试日志，Maintainer 合并后自动触发 Stripe/Algora 打款", "automation_mode": "人工卡点确认"},
                ],
                "mvp_48h_plan": [
                    "第 1 天：运行本系统的 GitHub Bounty 采集器，筛选 3 个标记了清晰赏金（$50-$300）的 Python/TS 连接器或 Bug 修复 Issue。",
                    "第 2 天：用本地 Coding Agent 完成自动复现测试与修复补丁，严格本地跑通全量测试后提交首个高质量 PR。",
                ],
                "acceptance_and_settlement": "开源悬赏以仓库 Maintainer Merge PR 为唯一客观验收标准，通过 Algora / Polar / GitHub Sponsors 自动美元结算。",
                "risk_warnings": [
                    "切勿未经本地跑通测试就向开源社区盲发未经验证的 AI 代码（会被 Maintainer 拉黑）；必须坚持『本地单测 100% 通过 + 人工审阅 Diff』。",
                    "避开需求描述模糊的巨型架构重构单，专注 SDK 接口适配、Bug 修复、文档迁移、解析器编写等客观可测任务。",
                ],
                "reference_links": (
                    live_bounties
                    if live_bounties
                    else [{"title": "Algora Open Source Bounties 悬赏大厅", "url": "https://algora.io/bounties"}]
                ),
            },
            {
                "track": MonetizationTrack.VIDEO_GEN,
                "title": "固定 IP 连载型 AI 漫剧 / 小说推文短视频自动化流水线",
                "tagline": "将番茄/七猫高转化爽文桥段自动改编为角色一致的动态漫剧解说视频，同时赚取平台流量分成与小说拉新 CPS 佣金",
                "target_platforms": ["抖音短剧/星图推文", "微信视频号创作分成", "快手磁力聚星", "YouTube Shorts 海外爽剧出海"],
                "linked_insight_ids": _pick_ids("ins_l4_video_consistency", "ins_l1_quant_infer"),
                "linked_tech_summary": "调用 L4 主体参考图角色一致性控制 + 情感语音合成 + 自动卡点特效字幕，单集算力成本压至 ¥3 以内",
                "roi_score": 87,
                "expected_monthly_revenue": "¥4,500 - ¥25,000（流量分成 + 推文拉新 ¥8-¥15/单 CPS）",
                "startup_cost": "¥300 - ¥600/月（图像/图生视频 API + TTS 语音合成）",
                "payback_period": "10 - 18 天",
                "gross_margin": "75% - 85%",
                "difficulty_score": 5,
                "difficulty_level": "中等工程化",
                "automation_rate": 85,
                "human_checkpoint": "审看黄金前 3 秒钩子画面张力与口播节奏，挂载官方合规小说关键词组件后发布",
                "tech_stack_required": ["官方小说推文授权任务库", "分镜脚本拆解 Agent", "角色参考图一致性生图/生视频 API", "FFmpeg / 剪映草稿自动化合成引擎"],
                "workflow_steps": [
                    {"step": 1, "stage": "官方高佣书单筛选", "action": "自动拉取番茄达人中心/掌阅授权榜近期完读率飙升的悬疑/逆袭短篇，申请专属推广别名关键词", "automation_mode": "全自动"},
                    {"step": 2, "stage": "黄金3秒钩子与分镜", "action": "编剧 Agent 改写第一人称高冲突开头，固定男女主视觉 Prompt 资产卡并拆解为 14-18 个分镜指令", "automation_mode": "全自动"},
                    {"step": 3, "stage": "音画合成与自动成片", "action": "并发生成角色一致分镜图与关键微动态镜头，匹配高情绪 TTS 配音、自动高亮字幕、转场音效输出成片", "automation_mode": "AI主导+人工抽检"},
                    {"step": 4, "stage": "多端分发与CPS结算", "action": "人工抽检成片首帧冲击力后一键同步抖音/视频号/快手，引导搜索授权关键词按有效拉新结算", "automation_mode": "人工卡点确认"},
                ],
                "mvp_48h_plan": [
                    "第 1 天：注册官方小说推文一级授权渠道（零加盟费，切勿交学费给中介），跑通『固定角色参考图 -> 15 张分镜 -> FFmpeg 自动加运镜字幕与配音』脚本。",
                    "第 2 天：针对同一爆款小说测试 3 种不同前 3 秒悬念开头，发布至视频号与抖音观察 5 秒完播率（达 45%+ 即进入放量复制）。",
                ],
                "acceptance_and_settlement": "官方达人后台次日自动统计关键词搜索拉新订单（¥8-¥15/单）及视频号有效播放创作者分成，按周提现。",
                "risk_warnings": [
                    "必须使用番茄/知乎盐言/七猫等官方正版授权推广通道，严禁搬运未授权影视片段以免版权违规。",
                    "警惕网上收费几千元的『小说推文培训割韭菜』，所有一级官方推广后台均免费开放申请。",
                ],
                "reference_links": [
                    {"title": "巨量星图内容创作与推文任务官方平台", "url": "https://www.xingtu.cn/"},
                    *live_repos[1:2],
                ],
            },
            {
                "track": MonetizationTrack.PROBLEM_DIAGNOSIS,
                "title": "跨境独立站 / 中小企业网站 SEO、性能与安全隐患自动诊断及修复验收服务",
                "tagline": "先全自动生成定制化『网站致命流失点体检报告』做高信任敲门砖，再由 Agent 自动生成修复代码包按单验收收费",
                "target_platforms": ["Fiverr / Upwork 技术服务", "Shopify 商家社群", "淘宝/闲鱼企业技术服务店", "小红书独立站出海圈"],
                "linked_insight_ids": _pick_ids("ins_l5_outcome_billing", "ins_l3_mcp_sandbox", "ins_l4_aesthetic_layout"),
                "linked_tech_summary": "结合 L3 无头浏览器全站巡检、L2 根因归因与 L4 精美 PDF 报告渲染，把传统 4 小时专家诊断压缩到 3 分钟",
                "roi_score": 85,
                "expected_monthly_revenue": "¥6,000 - ¥30,000（单次诊断修复包 $49 - $199 / ¥299 - ¥999）",
                "startup_cost": "¥150 - ¥300/月（轻量云服务器 + Lighthouse/Playwright + LLM API）",
                "payback_period": "成交 1 单即覆盖整月成本（约 5 - 10 天）",
                "gross_margin": "88% - 93%",
                "difficulty_score": 4,
                "difficulty_level": "低门槛快启动",
                "automation_rate": 90,
                "human_checkpoint": "交付修复补丁或配置清单前人工核对关键指标对比截图，确保验收一次通过",
                "tech_stack_required": ["Playwright + Lighthouse 自动化采集", "SSL/Headers/死链/Schema.org 扫描器", "根因诊断与修复代码生成 Agent", "HTML-to-PDF 商业报告模板"],
                "workflow_steps": [
                    {"step": 1, "stage": "输入网址一键深度体检", "action": "客户提交域名后，沙箱自动抓取首屏 LCP 阻塞点、缺失结构化数据、移动端错位截图、死链与安全响应头漏洞", "automation_mode": "全自动"},
                    {"step": 2, "stage": "生成可视化痛点报告", "action": "AI 将晦涩报错转化为老板看得懂的『订单流失影响估算 + 优先级修复清单 PDF』作为前置展示或首单交付", "automation_mode": "全自动"},
                    {"step": 3, "stage": "自动生成可验收修复包", "action": "自动生成对应的 JSON-LD SEO 代码块、Nginx/Cloudflare 安全缓存规则、图片压缩与脚本延迟加载补丁", "automation_mode": "AI主导+人工抽检"},
                    {"step": 4, "stage": "跑分对比验收结算", "action": "部署后再次自动跑分生成『Before vs After（如性能 48分 -> 93分）』对比验收单，平台确认收货放款", "automation_mode": "人工卡点确认"},
                ],
                "mvp_48h_plan": [
                    "第 1 天：用 Python + Playwright + Lighthouse CLI 封装一个输入 URL 即可在 90 秒内输出精美中文/英文 PDF 体检报告的脚本。",
                    "第 2 天：在 Fiverr 上架 $45『Shopify Technical SEO & Speed Diagnosis + Ready-to-Paste Fix Pack』并在闲鱼/小红书上架 ¥199 独立站体检优化服务。",
                ],
                "acceptance_and_settlement": "以 Google PageSpeed Insights / Rich Results Test 客观分数提升与漏洞消除截图作为硬核验收标准，极少扯皮纠纷。",
                "risk_warnings": [
                    "仅对客户主动授权提交的域名或公开只读页面做合规性能/SEO检测，严禁进行任何侵入式渗透扫描测试。",
                    "修改客户生产站点主题代码前务必先自动备份原文件。",
                ],
                "reference_links": [
                    {"title": "Google Lighthouse 自动化性能与 SEO 审计规范", "url": "https://developer.chrome.com/docs/lighthouse/overview"},
                ],
            },
            {
                "track": MonetizationTrack.VIDEO_GEN,
                "title": "跨境 TikTok Shop / YouTube Shorts 多语种带货与无脸科普视频矩阵",
                "tagline": "自动拆解国内已验证的高转化商品展示/科普选题，重构为英/西/葡语本土化配音混剪视频，赚取跨境挂车佣金与创作者基金",
                "target_platforms": ["TikTok Shop 达人带货 (美区/东南亚/拉美)", "YouTube Partner Program", "Amazon Influencer 视频分佣"],
                "linked_insight_ids": _pick_ids("ins_l4_video_consistency", "ins_l5_outcome_billing"),
                "linked_tech_summary": "利用多模态视觉理解自动识别商品高光演示帧，配合母语级俚语脚本改写与语音合成消除文化违和感",
                "roi_score": 83,
                "expected_monthly_revenue": "$600 - $3,000（挂车佣金 10%-20% + 播放激励）",
                "startup_cost": "¥280 - ¥500/月（合规跨境网络环境 + 多语种 TTS + 视频理解 API）",
                "payback_period": "14 - 25 天",
                "gross_margin": "78% - 86%",
                "difficulty_score": 5,
                "difficulty_level": "中等工程化",
                "automation_rate": 84,
                "human_checkpoint": "人工挑选高佣金低退货率新奇特家居/数码小件，抽检外语字幕断句自然度",
                "tech_stack_required": ["Kalodata/FastMoss 飙升选品监控", "Gemini/VL 视频高光帧识别切片", "ElevenLabs / 高拟真多语种 TTS", "FFmpeg 批量去重混剪管线"],
                "workflow_steps": [
                    {"step": 1, "stage": "高佣飙升品筛选", "action": "筛选近 7 天销量增速 >150%、佣金率 >=15%、无需复杂售后的新奇特解压/厨房/车品工具", "automation_mode": "AI主导+人工抽检"},
                    {"step": 2, "stage": "多模态卖点重组", "action": "多模态模型识别多段原始实拍素材中的痛点对比镜头，按欧美/拉美本土节奏重写地道口语脚本", "automation_mode": "全自动"},
                    {"step": 3, "stage": "多语种批量成片", "action": "合成母语配音、动态单词级高亮字幕、重新编排镜头顺序与环境音，单品一次产出英/西双语 4 个测品版本", "automation_mode": "全自动"},
                    {"step": 4, "stage": "挂车发布与投流放大", "action": "确认画面无违规宣称后挂载样品链接发布，自然跑出高点击单条后复刻同结构脚本放大", "automation_mode": "人工卡点确认"},
                ],
                "mvp_48h_plan": [
                    "第 1 天：选定 5 款居家痛点解决型高佣小商品，搭建『实拍素材切片 -> 英文地道口播改写 -> 自动配音字幕合成』流水线。",
                    "第 2 天：先通过无脸测评/好物盘点号或 Amazon Influencer 短视频测试完播与点击转化。",
                ],
                "acceptance_and_settlement": "TikTok Shop 联盟后台或 Amazon Associates 按实际签收成交订单自动结算佣金。",
                "risk_warnings": [
                    "切勿直接无脑镜像搬运单一原视频（会被平台查重零播放），必须通过多源实拍素材或真实样品补拍混剪重构画面帧序列。",
                ],
                "reference_links": [
                    {"title": "YouTube Shorts 创作者收益分成官方政策", "url": "https://support.google.com/youtube/answer/12504220"},
                ],
                "sandbox_params_hint": {
                    "story_hook_theme": "跨境厨房解压神器：前3秒痛点实测对比演示",
                    "duration_sec": 30,
                    "shot_count": 8,
                    "cost_per_shot_yuan": 0.22,
                    "expected_cps_orders": 1.2,
                    "cps_commission_yuan": 18.0,
                },
            },
            {
                "track": MonetizationTrack.MICRO_SAAS,
                "title": "垂直行业招投标 / 跨境选品 AI 情报监控飞书多维表格与订阅通讯",
                "tagline": "针对B端刚需信息差（政府高校采购招标、细分跨境新品异动），用 Agent 定时抓取清洗推送到客户飞书/企微，按年费订阅收费",
                "target_platforms": ["飞书多维表格模板市场", "小红书/知乎 B端获客", "知识星球/竹白付费订阅", "微信企业群专属推送服务"],
                "linked_insight_ids": _pick_ids("ins_l1_quant_infer", "ins_l3_mcp_sandbox", "ins_l5_outcome_billing"),
                "linked_tech_summary": "借助 L1 超低成本长文本提取，把杂乱网页公告自动结构化为『预算金额、资质门槛、匹配度打分』直推销售手机",
                "roi_score": 80,
                "expected_monthly_revenue": "¥3,500 - ¥16,000（¥199-¥599/年个人订阅 或 ¥1,980/年小微企业定制群推送）",
                "startup_cost": "¥100 - ¥220/月（定时爬虫 + 轻量推理 API）",
                "payback_period": "7 - 15 天",
                "gross_margin": "90% - 95%",
                "difficulty_score": 4,
                "difficulty_level": "低门槛快启动",
                "automation_rate": 93,
                "human_checkpoint": "首次为垂直行业配置过滤规则与评分维度，日常运行几乎 100% 无人值守",
                "tech_stack_required": ["Python 定时增量采集", "结构化 JSON 抽取模型", "飞书多维表格 API / 企微 Webhook", "高分商机即时预警引擎"],
                "workflow_steps": [
                    {"step": 1, "stage": "公开商机源定时巡检", "action": "每小时增量抓取细分行业公开招投标网、政策补贴申报网或海关/电商榜单更新", "automation_mode": "全自动"},
                    {"step": 2, "stage": "AI资质拆解与匹配打分", "action": "大模型提取预算上限、截止日期、隐性排他条款，按客户画像给出 0-100 投标胜率评分", "automation_mode": "全自动"},
                    {"step": 3, "stage": "多维表格入库与卡片直推", "action": "高匹配商机自动写入飞书多维表格并向订阅客户企微/飞书群发送加急摘要卡片", "automation_mode": "全自动"},
                ],
                "mvp_48h_plan": [
                    "第 1 天：聚焦 1 个极窄但客单价高的领域（例如『全国高校 AI 实训室/科研软件采购招标』或『跨境户外储能专利新品监控』），接通飞书 Webhook 每日自动播报。",
                    "第 2 天：把过去 7 天跑出的高价值结构化情报做成精美免费样刊发到小红书/行业群，提供 7 天免费群试用转年费会员。",
                ],
                "acceptance_and_settlement": "SaaS 订阅或企业定制飞书群机器人按季/按年预付收费，续费率极高。",
                "risk_warnings": [
                    "仅采集政府与行业依法公开披露的招投标/市场公告数据，严守 robots 协议与合理抓取频率，不触碰任何个人隐私数据。",
                ],
                "reference_links": [
                    {"title": "飞书开放平台多维表格与群机器人 API 文档", "url": "https://open.feishu.cn/document/home/index"},
                ],
            },
            {
                "track": MonetizationTrack.QA_REVENUE,
                "title": "问答平台（知乎好物/百家号问答/Quora）高商业意图问题深度评测答题分红",
                "tagline": "自动捕捉『高搜索量、低优质回答数、带明确购买决策意图』的长尾问题，用真实参数对比表+深度评测抢占搜索长尾返佣与分成",
                "target_platforms": ["知乎好物推荐/致知计划/赞赏", "百家号/百度知道合伙人", "今日头条优质问答分成", "海外 Quora + Amazon 联盟返佣"],
                "linked_insight_ids": _pick_ids("ins_l3_eval_guardrail", "ins_l1_quant_infer"),
                "linked_tech_summary": "通过真实电商参数库 RAG 锚定 + L3 去 AI 腔调审校，产出带横评表格的高可信长文，持续获取搜索引擎被动长尾流量",
                "roi_score": 76,
                "expected_monthly_revenue": "¥2,500 - ¥12,000（具有强复利效应，老回答可持续数月产生搜索带货返佣）",
                "startup_cost": "¥80 - ¥180/月（检索增强与文本 API）",
                "payback_period": "15 - 30 天（需达到平台创作等级门槛并积累 30-50 篇高赞回答）",
                "gross_margin": "88% - 95%",
                "difficulty_score": 3,
                "difficulty_level": "低门槛快启动",
                "automation_rate": 85,
                "human_checkpoint": "补充 1-2 张真实实物/参数截图并人工核对商品卡片挂载准确性后发布",
                "tech_stack_required": ["长尾高商业意图问题监控爬虫", "真实商品参数/中立评测 RAG 知识库", "横评对比图自动生成器", "去模板化口吻润色 Agent"],
                "workflow_steps": [
                    {"step": 1, "stage": "高价值蓝海题挖掘", "action": "筛选近 7 天浏览增速快、回答数 < 10 且包含『怎么选/对比/值得买吗/避坑』关键词的数码家电、人体工学椅、NAS、户外装备问题", "automation_mode": "全自动"},
                    {"step": 2, "stage": "真实参数核查与横评生成", "action": "自动调取官方规格库与全网真实差评痛点，生成结论先行、带可视化对比表与选购决策树的深度回答", "automation_mode": "全自动"},
                    {"step": 3, "stage": "去AI味审校与人工发布", "action": "剔除『总而言之/首先其次』等 AI 高频句式，人工挂载京东/淘宝联盟商品卡后发布", "automation_mode": "人工卡点确认"},
                ],
                "mvp_48h_plan": [
                    "第 1 天：选定 1 个高佣金单价品类（如『2000-4000元人体工学椅/护眼灯/迷你主机』，单件佣金 ¥60-¥200），建立 20 款主流型号真实参数 JSON 库。",
                    "第 2 天：自动挖掘 10 个高热待答问题，生成带高清参数横评图的深度回答并人工核验发布，追踪 7 日搜索排名与卡片点击率。",
                ],
                "acceptance_and_settlement": "京东联盟/淘宝联盟 CPS 返佣（月结）+ 平台创作者阅读激励分成/专业回答赞赏。",
                "risk_warnings": [
                    "知乎、百度等平台严厉打击无事实依据的纯 AI 水文群发；日更控制在 2-4 篇精品深度回答，靠长尾搜索排名拿高转化佣金，远胜日发百篇垃圾回答被封号。",
                ],
                "reference_links": [
                    {"title": "知乎创作者中心与好物推荐收益规范", "url": "https://www.zhihu.com/creator"},
                ],
            },
        ]

        opportunities: list[MonetizationOpportunity] = []
        for idx, pb in enumerate(raw_playbooks, start=1):
            track: MonetizationTrack = pb["track"]
            meta = MONETIZATION_TRACK_META[track.value]
            fp = _fingerprint(track.value, pb["title"])
            steps = [WorkflowStep(**st) for st in pb["workflow_steps"]]
            roi_score = int(pb["roi_score"])
            opportunities.append(
                MonetizationOpportunity(
                    id=f"{fp}_{idx}",
                    fingerprint=fp,
                    track=track,
                    track_name=meta["name"],
                    title=pb["title"],
                    tagline=pb["tagline"],
                    target_platforms=pb["target_platforms"],
                    linked_insight_ids=pb["linked_insight_ids"],
                    linked_tech_summary=pb["linked_tech_summary"],
                    roi_score=roi_score,
                    expected_monthly_revenue=pb["expected_monthly_revenue"],
                    startup_cost=pb["startup_cost"],
                    payback_period=pb["payback_period"],
                    gross_margin=pb["gross_margin"],
                    difficulty_score=pb["difficulty_score"],
                    difficulty_level=pb["difficulty_level"],
                    automation_rate=pb["automation_rate"],
                    human_checkpoint=pb["human_checkpoint"],
                    tech_stack_required=pb["tech_stack_required"],
                    workflow_steps=steps,
                    mvp_48h_plan=pb["mvp_48h_plan"],
                    acceptance_and_settlement=pb["acceptance_and_settlement"],
                    risk_warnings=pb["risk_warnings"],
                    reference_links=pb["reference_links"],
                    is_high_roi_alert=roi_score >= high_roi_threshold,
                    sandbox_params_hint=dict(pb.get("sandbox_params_hint") or {}),
                )
            )

        from backend.journey.service import ensure_opportunity_user_journey
        from backend.valuation.service import ensure_opportunity_commercial_valuation

        for opp in opportunities:
            ensure_opportunity_user_journey(opp)
            ensure_opportunity_commercial_valuation(opp)

        opportunities.sort(key=lambda x: x.roi_score, reverse=True)
        return opportunities
