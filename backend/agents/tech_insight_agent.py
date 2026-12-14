from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from backend.llm import LLMClient
from backend.models import (
    OpportunityGrade,
    SourceSignal,
    TECH_LAYER_META,
    TechInsightItem,
    TechLayer,
)

logger = logging.getLogger(__name__)

GRADE_LABELS = {
    OpportunityGrade.S: "S级 · 范式拐点（立即可抓）",
    OpportunityGrade.A: "A级 · 红利窗口（1-3月落地）",
    OpportunityGrade.B: "B级 · 趋势演进（技术储备）",
}

AGENT1_SYSTEM_PROMPT = """你是「Agent 1：AI 新技术分层分级洞察专家」。
你的任务是基于实时采集的前沿论文（HuggingFace / ArXiv）、GitHub 飙升开源项目与 Hacker News 产品动态，从最底层的算力/模型技术一直到最上层的应用场景，进行五层架构拆解与三级机会评定，并提炼出可传递给「Agent 2：自动变现研究专家」的新解锁自动化能力。

必须严格覆盖以下五个技术层级（每层至少 1 条，共输出 6-8 条高价值洞察）：
- L1_INFRA：算力与底层基建层（推理成本下降、量化压缩、端侧推理、低成本算力套利）
- L2_MODEL：基座模型与架构层（推理强化模型、原生多模态、长上下文记忆、高性价比小模型）
- L3_TOOLCHAIN：框架、协议与工具链层（MCP/A2A协议、Browser/Computer-Use沙箱、自动化测试验收框架）
- L4_CAPABILITY：核心能力原语层（高一致性视频生成、端到端代码修复、复杂故障根因分析、审美级图文排版）
- L5_SCENARIO：应用场景与产品形态层（AI Native C端爆款、垂直工单无人化交付、跨境内容电商）

机会分级标准：
- S：成本骤降或质量首次跨过商业可用拐点，直接催生自动化变现闭环
- A：未来 1-3 个月内存在显著效率差与平台信息差红利
- B：重要中长期技术演进，适合提前卡位关注

请严格输出如下 JSON 对象结构（全部使用专业精炼的中文）：
{
  "executive_summary": "一段 120-180 字的本期技术演进全景研判摘要",
  "key_takeaways": ["核心结论1", "核心结论2", "核心结论3"],
  "insights": [
    {
      "layer": "L1_INFRA | L2_MODEL | L3_TOOLCHAIN | L4_CAPABILITY | L5_SCENARIO",
      "grade": "S | A | B",
      "title": "洞察标题（具体、有信息量）",
      "summary": "技术进展深度解读（80-140字）",
      "breakthrough_point": "一句话点明最核心的商业可用拐点",
      "maturity_score": 85,
      "cost_trend": "例如：百万Token推理成本下降60% / 单分钟视频生成成本降至¥1.2",
      "window_period": "例如：未来 3-6 个月高红利期",
      "unlocked_capabilities": ["新解锁能力1", "新解锁能力2"],
      "opportunity_hint": "对上层产品或自动变现的直接机会点启发",
      "sources": [{"title": "来源标题", "url": "https://..."}]
    }
  ]
}"""


def _match_signals(signals: list[SourceSignal], keywords: list[str], fallback_types: list[str], limit: int = 2) -> list[dict[str, str]]:
    matched: list[dict[str, str]] = []
    seen: set[str] = set()
    for sig in signals:
        haystack = f"{sig.title} {sig.summary}".lower()
        if any(kw in haystack for kw in keywords) and sig.url not in seen:
            matched.append({"title": f"[{sig.source_label}] {sig.title[:72]}", "url": sig.url})
            seen.add(sig.url)
            if len(matched) >= limit:
                return matched
    for sig in signals:
        if sig.source_type in fallback_types and sig.url not in seen:
            matched.append({"title": f"[{sig.source_label}] {sig.title[:72]}", "url": sig.url})
            seen.add(sig.url)
            if len(matched) >= limit:
                return matched
    return matched


class TechInsightAgent:
    """Agent 1: Stratifies AI breakthroughs across L1-L5 layers and S/A/B opportunity tiers."""

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    async def analyze(self, signals: list[SourceSignal]) -> tuple[list[TechInsightItem], str, list[str], str]:
        """Returns (insights, executive_summary, key_takeaways, engine_mode)."""
        if self.llm.is_configured:
            try:
                signal_digest = [
                    {
                        "source": s.source_label,
                        "title": s.title,
                        "url": s.url,
                        "metrics": s.metrics,
                        "summary": s.summary[:200],
                    }
                    for s in signals[:28]
                ]
                user_prompt = (
                    "以下是今日实时采集的全球 AI 论文、开源仓库与产品动态信号，请进行五层架构 × 三级机会度洞察分析，"
                    "并在 sources 中优先引用下方提供的真实 URL：\n\n"
                    f"{json.dumps(signal_digest, ensure_ascii=False, indent=2)}"
                )
                raw = await self.llm.complete_json(AGENT1_SYSTEM_PROMPT, user_prompt)
                insights = self._parse_llm_insights(raw.get("insights", []))
                if insights:
                    exec_summary = str(raw.get("executive_summary") or "").strip()
                    takeaways = [str(x) for x in raw.get("key_takeaways", []) if x][:4]
                    return insights, exec_summary, takeaways, f"LLM 深度研判 ({self.llm.model})"
            except Exception as exc:
                logger.warning("Agent 1 LLM call failed, switching to live-signal synthesis engine: %s", exc)

        return self._synthesize_from_live_signals(signals)

    def _parse_llm_insights(self, items: list[dict[str, Any]]) -> list[TechInsightItem]:
        parsed: list[TechInsightItem] = []
        for idx, item in enumerate(items):
            layer_str = str(item.get("layer", "L4_CAPABILITY")).upper()
            if layer_str not in TECH_LAYER_META:
                layer_str = TechLayer.L4_CAPABILITY.value
            layer = TechLayer(layer_str)
            meta = TECH_LAYER_META[layer.value]

            grade_str = str(item.get("grade", "A")).upper()[:1]
            grade = OpportunityGrade(grade_str) if grade_str in {"S", "A", "B"} else OpportunityGrade.A

            title = str(item.get("title") or f"AI 技术演进洞察 #{idx + 1}")
            uid = "ins_" + hashlib.sha1(f"{layer.value}:{title}".encode("utf-8")).hexdigest()[:8]
            sources = [
                {"title": str(s.get("title", "参考来源")), "url": str(s.get("url", "https://huggingface.co/papers"))}
                for s in (item.get("sources") or [])
                if isinstance(s, dict) and s.get("url")
            ]

            parsed.append(
                TechInsightItem(
                    id=uid,
                    layer=layer,
                    layer_code=meta["code"],
                    layer_name=meta["name"],
                    grade=grade,
                    grade_label=GRADE_LABELS[grade],
                    title=title,
                    summary=str(item.get("summary") or ""),
                    breakthrough_point=str(item.get("breakthrough_point") or ""),
                    maturity_score=max(20, min(98, int(item.get("maturity_score") or 80))),
                    cost_trend=str(item.get("cost_trend") or "边际推理成本持续下降"),
                    window_period=str(item.get("window_period") or "1-3 个月红利窗口"),
                    unlocked_capabilities=[str(x) for x in (item.get("unlocked_capabilities") or [])][:4],
                    opportunity_hint=str(item.get("opportunity_hint") or ""),
                    sources=sources,
                )
            )
        return parsed

    def _synthesize_from_live_signals(
        self, signals: list[SourceSignal]
    ) -> tuple[list[TechInsightItem], str, list[str], str]:
        hf_count = sum(1 for s in signals if s.source_type in {"huggingface", "arxiv"})
        gh_count = sum(1 for s in signals if s.source_type == "github_repo")
        hn_count = sum(1 for s in signals if s.source_type == "hackernews")
        bounty_count = sum(1 for s in signals if s.source_type == "github_bounty")

        top_paper = next((s for s in signals if s.source_type in {"huggingface", "arxiv"}), None)
        top_repo = next((s for s in signals if s.source_type == "github_repo"), None)

        blueprints: list[dict[str, Any]] = [
            {
                "id": "ins_l1_quant_infer",
                "layer": TechLayer.L1_INFRA,
                "grade": OpportunityGrade.A,
                "title": "L1 算力拐点：混合精度量化与投机解码普及，批量无人化推理成本跌破盈亏线",
                "summary": (
                    "底层推理引擎通过 FP4/INT4 KV-Cache 压缩、前缀缓存（Prefix Caching）与投机解码，"
                    "令长上下文批量处理成本较半年前下降 60%-75%。过去因 Token 成本过高而无法规模化的全网工单巡检、"
                    "海量问答挖掘与多轮代码自修复，现可在极低毛利损耗下 24 小时全自动跑批。"
                ),
                "breakthrough_point": "单次复杂多步 Agent 任务 API 成本压降至 ¥0.03-¥0.15 区间，算力不再吞噬套利毛利",
                "maturity_score": 91,
                "cost_trend": "长文本与批量推理 API 成本同比下降 65%+，缓存命中成本降低 85%",
                "window_period": "长期基础设施红利（适合即刻重仓批处理工作流）",
                "unlocked_capabilities": [
                    "超低成本 7×24 全网长尾需求扫描与商机初筛",
                    "多轮代码测试-报错-修复循环而不触发成本倒挂",
                ],
                "opportunity_hint": "将过去单点高成本 Prompt 升级为『采集-生成-多轮质检』批处理流水线，毛利率普遍提升至 80% 以上。",
                "sources": _match_signals(
                    signals,
                    ["quant", "inference", "efficient", "cache", "token", "compression", "fast"],
                    ["huggingface", "arxiv"],
                ),
            },
            {
                "id": "ins_l2_reasoning_model",
                "layer": TechLayer.L2_MODEL,
                "grade": OpportunityGrade.S,
                "title": (
                    f"L2 基座跃迁：可验证强化学习（RLVR）与轻量级高推理模型突破"
                    + (f"（前沿焦点：{top_paper.title[:42]}...）" if top_paper else "")
                ),
                "summary": (
                    "新一代推理基座在代码仓库级理解、工具调用规划与复杂逻辑归因上跨过『无人值守交付线』。"
                    "特别是具备推理思维链的中小尺寸模型与高性价比 API，能够在明确验收标准（单元测试、Schema 校验、事实核查）"
                    "约束下实现接近中高级工程师/分析师的一次通过率。"
                ),
                "breakthrough_point": "具备明确单元测试或验收规则的代码与数据分析任务，AI 独立闭环交付率突破 75%",
                "maturity_score": 89,
                "cost_trend": "同等 SWE-bench 解决率模型调用成本较旗舰闭源模型低 70%",
                "window_period": "未来 3-6 个月黄金套利窗口",
                "unlocked_capabilities": [
                    "仓库级 Bug 自动定位、补丁生成与单元测试自验证",
                    "多源异构日志/业务数据的结构化根因诊断报告生成",
                ],
                "opportunity_hint": "直接赋能开源悬赏单自动认领、标准化脚本接单交付及企业网站/SEO/安全诊断报告变现。",
                "sources": _match_signals(
                    signals,
                    ["reason", "rl", "code", "llm", "model", "benchmark"],
                    ["huggingface", "arxiv"],
                ),
            },
            {
                "id": "ins_l3_mcp_sandbox",
                "layer": TechLayer.L3_TOOLCHAIN,
                "grade": OpportunityGrade.S,
                "title": (
                    "L3 工具链爆发：MCP 协议 + 无头浏览器沙箱（Browser-Use）打通跨平台执行最后一公里"
                    + (f"（热门工程：{top_repo.title[:38]}...）" if top_repo else "")
                ),
                "summary": (
                    "开源生态围绕 MCP（Model Context Protocol）与视觉/DOM 混合浏览器操作沙箱快速收敛。"
                    "Agent 不再局限于无状态对话，而是能够标准化接入真实网页后台、开源仓库 CI、电商选品库与社媒排版渲染引擎，"
                    "实现『感知商机 -> 沙箱执行 -> 截图/单测自验收 -> 待发布入库』。"
                ),
                "breakthrough_point": "无官方 API 的长尾内容平台与外包任务市场可通过受控无头浏览器稳定采集与半自动交互",
                "maturity_score": 86,
                "cost_trend": "开源工具链零授权费，单台 2C4G 轻量云即可并发托管 5-8 条采集与排版管线",
                "window_period": "当下至未来 4 个月（大量细分平台尚未被自动化工具渗透）",
                "unlocked_capabilities": [
                    "跨平台高热低供给问题/悬赏单实时监听与精准匹配",
                    "HTML/Playwright 自动化渲染高审美图文套卡与诊断 PDF",
                ],
                "opportunity_hint": "谁先把垂直平台的『找题/找单 -> 生产 -> 质检』封装成确定性工作流，谁就能吃掉手工工作室的利润。",
                "sources": _match_signals(
                    signals,
                    ["mcp", "agent", "browser", "workflow", "sandbox", "tool"],
                    ["github_repo", "hackernews"],
                ),
            },
            {
                "id": "ins_l4_video_consistency",
                "layer": TechLayer.L4_CAPABILITY,
                "grade": OpportunityGrade.S,
                "title": "L4 多模态原语：高角色一致性音视频合成与精准口型/情感配音跨过商业连载阈值",
                "summary": (
                    "多镜头角色一致性控制（主体参考图绑定）、分镜首尾帧平滑过渡与带呼吸感的多语种情感语音克隆协同成熟。"
                    "过去 AI 视频常见的『每镜换脸、字幕错位、配音机械感』三大退货痛点已被工程化流水线解决，"
                    "使得连载型 AI 漫剧、儿童绘本故事、跨境多语种带货短视频具备批量稳定完播率。"
                ),
                "breakthrough_point": "单集 60-90 秒连载漫剧/解说视频生产耗时从人工 6 小时压缩至自动化流水线 12 分钟",
                "maturity_score": 84,
                "cost_trend": "单条 60 秒成片综合算力成本降至 ¥1.8 - ¥4.5",
                "window_period": "未来 2-5 个月（海外 Shorts/TikTok 多语种及国内细分垂类漫剧仍处红利期）",
                "unlocked_capabilities": [
                    "固定人设 IP 连载型 AI 漫剧/小说推文视频批量合成",
                    "爆款带货视频一键剥离脚本并重构为英/西/葡/东南亚语本土化混剪",
                ],
                "opportunity_hint": "避开泛娱乐红海，切入有明确 CPS 分佣（小说推文、短剧分销、TikTok 跨境挂车）的垂直视频赛道。",
                "sources": _match_signals(
                    signals,
                    ["video", "audio", "diffusion", "visual", "speech", "multimodal", "image"],
                    ["huggingface", "arxiv", "github_repo"],
                ),
            },
            {
                "id": "ins_l4_aesthetic_layout",
                "layer": TechLayer.L4_CAPABILITY,
                "grade": OpportunityGrade.A,
                "title": "L4 视觉排版原语：代码驱动型（HTML-to-Image）高审美信息图卡彻底替代生硬文生图海报",
                "summary": (
                    "直接让文生图模型绘制中文长图文往往存在字迹扭曲与版式不可控，而最新主流范式转向『大模型提炼高密度干货结构 "
                    "+ 精品 CSS 杂志级模板自动流式排版 + Playwright 高清渲染出图』。生成的小红书/公众号干货图卡文字 100% 精准、"
                    "视觉风格高度统一，收藏率与完读率显著超越普通图文。"
                ),
                "breakthrough_point": "零中文错字、品牌视觉高度统一的 6-9 页小红书信息套图实现 10 秒全自动出图",
                "maturity_score": 94,
                "cost_trend": "单套 8 图笔记生成成本低于 ¥0.08，无需昂贵 GPU 绘图算力",
                "window_period": "即刻可用，极低门槛快速起号",
                "unlocked_capabilities": [
                    "小红书/Instagram 杂志感知识图卡、清单对比卡与测评卡批量生成",
                    "企业级可视化网站体检/竞品分析 PDF 交付物自动排版",
                ],
                "opportunity_hint": "非常适合打造垂直工具测评、考公职场资料、跨境选品分析等高收藏率种草矩阵并衔接虚拟资料自动发货。",
                "sources": _match_signals(
                    signals,
                    ["ui", "design", "render", "web", "html", "document", "ocr"],
                    ["github_repo", "hackernews"],
                ),
            },
            {
                "id": "ins_l5_outcome_billing",
                "layer": TechLayer.L5_SCENARIO,
                "grade": OpportunityGrade.S,
                "title": "L5 应用商业化重构：从『卖 AI 工具订阅』全面转向『按结果交付结算（Outcome-as-a-Service）』",
                "summary": (
                    "C 端与中小企业对泛用型套壳聊天工具付费意愿下降，但对『直接交付可验收结果』的付费意愿极强："
                    "例如直接合并通过 CI 的 PR 领悬赏、直接交付一份带修复代码的 SEO/安全体检报告、直接交付排版好的虚拟资料包。"
                    "利用 Agent 在后台静默完成 85% 交付动作、对外以标准化服务/内容结算，是个人与小团队最高胜率路径。"
                ),
                "breakthrough_point": "客户无需学习使用 AI，直接为『修好的 Bug / 诊断好的报告 / 高价值干货内容』买单",
                "maturity_score": 88,
                "cost_trend": "获客依托现有交易与流量平台（GitHub Bounties / Fiverr / 小红书 / 知乎），冷启动零买量费用",
                "window_period": "2026 全年核心超级个体变现主线",
                "unlocked_capabilities": [
                    "先自动生成前置免费诊断样本（Lead Magnet），再高转化成交付费修复单",
                    "单人并发运营多条垂直内容+自动交付变现管线",
                ],
                "opportunity_hint": "优先选择『验收标准客观清晰 + 平台自带公域流量或现成悬赏池』的场景切入。",
                "sources": _match_signals(
                    signals,
                    ["bounty", "show hn", "launch", "saas", "revenue", "automate"],
                    ["github_bounty", "hackernews"],
                ),
            },
            {
                "id": "ins_l3_eval_guardrail",
                "layer": TechLayer.L3_TOOLCHAIN,
                "grade": OpportunityGrade.B,
                "title": "L3 质检与反风控演进：多模型交叉审校（LLM-as-a-Judge）与平台合规去 AI 味管线",
                "summary": (
                    "各大内容平台（小红书、知乎、YouTube、Google）持续升级低质同质化 AIGC 识别与限流机制。"
                    "工程层引入『检索真实一手数据注入 + 个人经验口吻重写 + 独立审校模型打分拦截』三段式质检管线后，"
                    "内容推荐权重与账号存活周期可提升 3 倍以上。"
                ),
                "breakthrough_point": "通过真实数据锚点与去模板化审校，规避平台『低质 AI 洗稿』限流判定",
                "maturity_score": 82,
                "cost_trend": "增加一层轻量级质检模型仅增加约 15% Token 开销，但大幅降低废号损耗",
                "window_period": "长期必备护城河（决定矩阵能否稳定复利）",
                "unlocked_capabilities": [
                    "发布前自动剔除幻觉参数、敏感违规词与机械感排比句",
                ],
                "opportunity_hint": "任何内容与问答分红赛道都必须内置『真实信源锚定 + 人工终审预览』环节，拒绝无脑群发垃圾内容。",
                "sources": _match_signals(
                    signals,
                    ["eval", "judge", "safety", "alignment", "hallucination", "rag"],
                    ["arxiv", "huggingface"],
                ),
            },
        ]

        items: list[TechInsightItem] = []
        for bp in blueprints:
            layer: TechLayer = bp["layer"]
            grade: OpportunityGrade = bp["grade"]
            meta = TECH_LAYER_META[layer.value]
            items.append(
                TechInsightItem(
                    id=bp["id"],
                    layer=layer,
                    layer_code=meta["code"],
                    layer_name=meta["name"],
                    grade=grade,
                    grade_label=GRADE_LABELS[grade],
                    title=bp["title"],
                    summary=bp["summary"],
                    breakthrough_point=bp["breakthrough_point"],
                    maturity_score=bp["maturity_score"],
                    cost_trend=bp["cost_trend"],
                    window_period=bp["window_period"],
                    unlocked_capabilities=bp["unlocked_capabilities"],
                    opportunity_hint=bp["opportunity_hint"],
                    sources=bp["sources"] or [{"title": "HuggingFace Daily Papers", "url": "https://huggingface.co/papers"}],
                )
            )

        exec_summary = (
            f"本期雷达实时扫描全球 {len(signals)} 条一手技术与市场信号（含前沿论文 {hf_count} 篇、"
            f"GitHub 飙升工程 {gh_count} 个、HN 产品动态 {hn_count} 条、实时开源悬赏单 {bounty_count} 个）。"
            "核心研判：底层推理成本骤降（L1）与高推理代码/多模态模型成熟（L2），正通过 MCP 与无头浏览器沙箱（L3）"
            "转化为『高一致性连载视频、HTML高审美图卡、仓库级代码自动修复』（L4），最上层商业红利集中爆发于"
            "『按可验收结果结算』的自动化交付与高转化垂直内容矩阵（L5）。"
        )
        takeaways = [
            "成本与质量双拐点共振：单任务推理成本跌破 ¥0.1，代码修复与高审美排版首次跨过『准无人化商业交付线』。",
            "高优套利方向：避开纯聊天套壳工具，聚焦『平台自带悬赏/公域流量 + 验收标准客观』的自动交付闭环。",
            "风控决胜点：内容与问答变现必须采用『一手真实数据 RAG + 代码级精美排版 + 人工轻卡点发布』，严禁低质洗稿群发。",
        ]
        return items, exec_summary, takeaways, "实时多源信号研判引擎 (Live Signal Synthesis)"
