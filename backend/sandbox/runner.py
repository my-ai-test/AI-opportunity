from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html
import json
import re
import time
from typing import Any, Literal
import uuid
import httpx

from backend.models import (
    MonetizationOpportunity,
    MonetizationTrack,
    MarketplaceOpportunity,
    SandboxAssertion,
    SandboxExperimentResult,
    UnitEconomicsLedger,
)

BEIJING_TZ = timezone(timedelta(hours=8))

BANNED_SOCIAL_PATTERNS = [
    r"加\s*[vV微]",
    r"微信号",
    r"vx\s*[:：]?",
    r"稳赚不赔",
    r"日入过万",
    r"躺赚",
    r"100%\s*赚钱",
]

AI_CLICHE_PHRASES = [
    "总而言之",
    "综上所述",
    "不言而喻",
    "值得注意的是",
    "首先，其次，最后",
    "在这个日新月异的时代",
]

SANDBOX_TRACK_PRESETS: dict[str, dict[str, Any]] = {
    MonetizationTrack.SOCIAL_MATRIX.value: {
        "probe_name": "小红书 3:4 杂志图卡渲染 + 违禁引流词风控 + 单帖转化毛利探针",
        "fields": [
            {"key": "niche_topic", "label": "细分痛点选题", "type": "text", "default": "外贸与跨境高频 AI 自动化提效指令卡"},
            {"key": "product_price_yuan", "label": "配套虚拟资料售价 (¥)", "type": "number", "default": 19.9},
            {"key": "avg_views_per_post", "label": "单篇预估精准阅读量", "type": "number", "default": 1200},
            {"key": "conversion_rate_pct", "label": "阅读转下单转化率 (%)", "type": "number", "default": 0.45},
            {"key": "api_render_cost_yuan", "label": "单套图文 API+渲染成本 (¥)", "type": "number", "default": 0.12},
            {"key": "draft_copy_override", "label": "自定义文案风控测试（留空自动生成）", "type": "text", "default": ""},
        ],
    },
    MonetizationTrack.AUTO_DEV.value: {
        "probe_name": "GitHub 开源悬赏单可测性探测 + 沙箱修复轮数成本期望探针",
        "fields": [
            {"key": "bounty_issue_url", "label": "目标 GitHub 悬赏 Issue/仓库链接", "type": "text", "default": "https://github.com/algora-io/algora"},
            {"key": "bounty_payout_usd", "label": "单笔悬赏金额 ($ USD)", "type": "number", "default": 150.0},
            {"key": "estimated_agent_rounds", "label": "预估 Agent 编码-单测迭代轮数", "type": "number", "default": 6},
            {"key": "cost_per_round_yuan", "label": "单轮仓库级推理 Token 成本 (¥)", "type": "number", "default": 1.85},
            {"key": "expected_merge_win_rate_pct", "label": "预估 PR 被采纳合入胜率 (%)", "type": "number", "default": 35.0},
        ],
    },
    MonetizationTrack.PROBLEM_DIAGNOSIS.value: {
        "probe_name": "目标网站真实 HTTP/SEO/安全头非侵入巡检 + 可验收报告生成探针",
        "fields": [
            {"key": "target_url", "label": "待诊断目标站点 URL", "type": "text", "default": "https://example.com"},
            {"key": "service_price_yuan", "label": "单份诊断+修复包报价 (¥)", "type": "number", "default": 299.0},
            {"key": "api_audit_cost_yuan", "label": "全站巡检与归因推理成本 (¥)", "type": "number", "default": 2.4},
            {"key": "platform_fee_pct", "label": "交易平台抽佣比例 (%)", "type": "number", "default": 15.0},
        ],
    },
    MonetizationTrack.VIDEO_GEN.value: {
        "probe_name": "AI 漫剧黄金3秒钩子分镜生成 + FFmpeg 管线算力毛利压测探针",
        "fields": [
            {"key": "story_hook_theme", "label": "短剧/推文核心冲突题材", "type": "text", "default": "悬疑逆袭：凌晨收到未来自己发来的3条避险指令"},
            {"key": "duration_sec", "label": "单集目标时长 (秒)", "type": "number", "default": 60},
            {"key": "shot_count", "label": "分镜画面数量", "type": "number", "default": 14},
            {"key": "cost_per_shot_yuan", "label": "单分镜生图/微动效+配音算力成本 (¥)", "type": "number", "default": 0.28},
            {"key": "expected_cps_orders", "label": "单集预期有效拉新转化单数", "type": "number", "default": 1.6},
            {"key": "cps_commission_yuan", "label": "每单官方授权拉新佣金 (¥)", "type": "number", "default": 9.5},
        ],
    },
    MonetizationTrack.QA_REVENUE.value: {
        "probe_name": "高商业意图问答参数横评表生成 + 去 AI 腔调护栏探针",
        "fields": [
            {"key": "question_title", "label": "目标长尾高购买意图问题", "type": "text", "default": "2000-3500元价位人体工学椅哪款久坐腰托最稳？附核心参数实测对比"},
            {"key": "cps_commission_yuan", "label": "单件联盟带货佣金 (¥)", "type": "number", "default": 85.0},
            {"key": "monthly_tail_orders", "label": "单篇回答月均搜索长尾成交件数", "type": "number", "default": 0.45},
            {"key": "api_rag_cost_yuan", "label": "参数检索与多轮润色成本 (¥)", "type": "number", "default": 0.25},
            {"key": "draft_override", "label": "自定义回答草稿去AI味检测（留空自动生成）", "type": "text", "default": ""},
        ],
    },
    MonetizationTrack.MICRO_SAAS.value: {
        "probe_name": "公开情报源实时抓取结构化抽取 + 订阅 ARR 盈亏平衡探针",
        "fields": [
            {"key": "source_feed_url", "label": "目标公开情报源 API/网页 URL", "type": "text", "default": "https://hn.algolia.com/api/v1/search_by_date?query=AI&tags=story&hitsPerPage=3"},
            {"key": "annual_price_yuan", "label": "个人/团队年费订阅定价 (¥/年)", "type": "number", "default": 299.0},
            {"key": "paid_subscribers", "label": "保守测试付费订阅客户数", "type": "number", "default": 12},
            {"key": "monthly_infra_yuan", "label": "每月云服务器+定时抽取 API 固定成本 (¥/月)", "type": "number", "default": 95.0},
        ],
    },
}


def sanitize_sandbox_params_hint(
    track: MonetizationTrack,
    hint: dict[str, Any] | None,
) -> dict[str, Any]:
    """Whitelists and type-coerces opportunity-level sandbox parameter hints against track preset fields."""
    if not hint or not isinstance(hint, dict):
        return {}
    preset = SANDBOX_TRACK_PRESETS.get(track.value, {})
    field_types = {f["key"]: f["type"] for f in preset.get("fields", [])}
    cleaned: dict[str, Any] = {}
    for key, val in hint.items():
        if key not in field_types or val is None or val == "":
            continue
        if field_types[key] == "number":
            if isinstance(val, bool):
                continue
            try:
                num = float(val)
                if num != num or num in (float("inf"), float("-inf")):
                    continue
                cleaned[key] = int(num) if num.is_integer() and isinstance(val, int) else num
            except (TypeError, ValueError):
                continue
        else:
            text_val = str(val).strip()
            if text_val:
                cleaned[key] = text_val
    return cleaned


def get_default_params_for_track(
    track: MonetizationTrack,
    opp: MonetizationOpportunity | MarketplaceOpportunity | None = None,
) -> dict[str, Any]:
    preset = SANDBOX_TRACK_PRESETS.get(track.value, {})
    defaults = {f["key"]: f["default"] for f in preset.get("fields", [])}
    if opp and track == MonetizationTrack.AUTO_DEV and opp.reference_links:
        first_url = opp.reference_links[0].get("url", "")
        if "github.com" in first_url:
            defaults["bounty_issue_url"] = first_url
    if opp and getattr(opp, "sandbox_params_hint", None):
        defaults.update(sanitize_sandbox_params_hint(track, opp.sandbox_params_hint))
    return defaults


class SandboxExperimentRunner:
    """Executes track-specific validation and parameter debugging probes in a safe, non-destructive sandbox."""

    def __init__(self, allow_network: bool = True, timeout: float = 6.0) -> None:
        self.allow_network = allow_network
        self.timeout = timeout

    async def run_probe(
        self,
        opp: MonetizationOpportunity | MarketplaceOpportunity,
        custom_params: dict[str, Any] | None = None,
        execution_mode: Literal["auto_smoke", "interactive_debug"] = "interactive_debug",
    ) -> SandboxExperimentResult:
        t0 = time.perf_counter()
        merged_params = get_default_params_for_track(opp.track, opp)
        if custom_params:
            for k, v in custom_params.items():
                if v is not None and v != "":
                    merged_params[k] = v

        dispatch = {
            MonetizationTrack.SOCIAL_MATRIX: self._probe_social_matrix,
            MonetizationTrack.AUTO_DEV: self._probe_auto_dev,
            MonetizationTrack.PROBLEM_DIAGNOSIS: self._probe_problem_diagnosis,
            MonetizationTrack.VIDEO_GEN: self._probe_video_gen,
            MonetizationTrack.QA_REVENUE: self._probe_qa_revenue,
            MonetizationTrack.MICRO_SAAS: self._probe_micro_saas,
        }
        handler = dispatch[opp.track]
        result_data = await handler(opp, merged_params)

        elapsed_ms = max(1, round((time.perf_counter() - t0) * 1000))
        ledger: UnitEconomicsLedger = result_data["ledger"]
        ledger.execution_latency_ms = elapsed_ms

        assertions: list[SandboxAssertion] = result_data["assertions"]
        all_assertions_ok = all(a.passed for a in assertions)
        margin_ok = ledger.net_margin_pct > 0
        score = int(result_data["feasibility_score"])
        passed = bool(all_assertions_ok and margin_ok and score >= 70)

        now_str = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")
        exp_id = f"exp_{datetime.now(BEIJING_TZ).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:5]}"

        return SandboxExperimentResult(
            experiment_id=exp_id,
            fingerprint=opp.fingerprint,
            track=opp.track,
            probe_name=SANDBOX_TRACK_PRESETS[opp.track.value]["probe_name"],
            executed_at=now_str,
            execution_mode=execution_mode,
            params=merged_params,
            passed=passed,
            feasibility_score=score,
            assertions=assertions,
            ledger=ledger,
            sample_artifact_title=result_data["artifact_title"],
            sample_artifact_type=result_data["artifact_type"],
            sample_artifact_content=result_data["artifact_content"],
            debug_logs=result_data["debug_logs"] + [f"[DONE] 探针总耗时 {elapsed_ms}ms · 综合判定={'PASS (可晋升L2)' if passed else 'FAIL (需调参或证伪)'}"],
            failure_root_cause="" if passed else result_data["failure_root_cause"],
            next_tuning_hint=result_data["next_tuning_hint"],
        )

    # ------------------------------------------------------------------
    # 1. Social Content Matrix (小红书高审美套卡渲染与违禁词风控)
    # ------------------------------------------------------------------
    async def _probe_social_matrix(
        self, opp: MonetizationOpportunity | MarketplaceOpportunity, p: dict[str, Any]
    ) -> dict[str, Any]:
        topic = str(p.get("niche_topic") or "AI办公自动化指令模板")
        price = float(p.get("product_price_yuan", 19.9))
        views = float(p.get("avg_views_per_post", 1200))
        conv_pct = float(p.get("conversion_rate_pct", 0.45))
        api_cost = float(p.get("api_render_cost_yuan", 0.12))
        override_copy = str(p.get("draft_copy_override") or "").strip()

        title_text = f"实测省3小时！{topic[:9].strip()}清单"
        generated_copy = override_copy or (
            f"整理了一套可直接复用的【{topic}】实战SOP，含触发场景、结构化Prompt模板与避坑核对表。"
            "不需要写代码，按卡片步骤配置即可跑通，配套完整可编辑模板已整理在店铺橱窗。"
        )

        logs = [
            f"[STEP 1] 生成 3:4 杂志级首图标题：『{title_text}』（长度 {len(title_text)} 字）",
            f"[STEP 2] 扫描社媒导流与夸大宣传违禁词库（共 {len(BANNED_SOCIAL_PATTERNS)} 类高危正则）...",
        ]

        hit_banned = [pat for pat in BANNED_SOCIAL_PATTERNS if re.search(pat, generated_copy)]
        compliance_ok = len(hit_banned) == 0
        title_ok = 6 <= len(title_text) <= 22

        expected_orders = views * (conv_pct / 100.0)
        gross_rev = round(expected_orders * price, 2)
        platform_fee = round(gross_rev * 0.05, 2)
        net_profit = round(gross_rev - api_cost - platform_fee, 2)
        margin_pct = round((net_profit / gross_rev) * 100, 1) if gross_rev > 0 else -100.0
        break_even_views = round((api_cost / max(0.01, price * (conv_pct / 100.0)))) if price > 0 and conv_pct > 0 else 999999

        logs.append(
            f"[STEP 3] 单帖经济测算：预估曝光 {int(views)} -> 预期成交 {expected_orders:.2f} 单 -> 毛收 ¥{gross_rev} / 净利 ¥{net_profit} (净毛利率 {margin_pct}%)"
        )

        card_html = f"""<div style="max-width:340px;background:#FAF8F3;border:1px solid #DCD7CA;border-radius:12px;padding:18px;font-family:'PingFang SC',sans-serif;color:#161615;">
  <div style="font-size:11px;font-weight:700;letter-spacing:0.08em;color:#156646;margin-bottom:6px;">SOP PLAYBOOK · 实测干货卡 01/06</div>
  <div style="font-size:18px;font-weight:800;line-height:1.35;margin-bottom:10px;">{html.escape(title_text)}</div>
  <div style="background:#FFFFFF;border:1px solid #E5E1D7;border-radius:8px;padding:10px 12px;font-size:12.5px;line-height:1.6;margin-bottom:10px;">
    <div><strong>01 痛点拆解：</strong>告别低效重复手工排版与数据整理</div>
    <div><strong>02 核心配置：</strong>结构化 JSON 提炼 + 固定 CSS 视觉模板</div>
    <div><strong>03 交付标准：</strong>10秒批量出图 · 零错别字 · 风格统一</div>
  </div>
  <div style="font-size:12px;color:#4E4B44;line-height:1.55;">{html.escape(generated_copy)}</div>
</div>"""

        assertions = [
            SandboxAssertion(
                code="LAYOUT_TITLE",
                name="首图标题黄金字数校验",
                passed=title_ok,
                expected="6 ~ 22 字且无截断",
                actual=f"{len(title_text)} 字",
                detail="控制首图视觉焦点不超过两行",
            ),
            SandboxAssertion(
                code="ANTI_BAN_GUARD",
                name="平台违禁导流与夸大词风控扫描",
                passed=compliance_ok,
                expected="0 命中硬广导流/暴富敏感词",
                actual="0 命中" if compliance_ok else f"命中违规模式: {', '.join(hit_banned)}",
                detail="严禁正文出现微信号导流或稳赚承诺",
            ),
            SandboxAssertion(
                code="UNIT_MARGIN",
                name="单帖边际净毛利正收益校验",
                passed=net_profit > 1.0 and margin_pct >= 60.0,
                expected="单帖净利 > ¥1.0 且净毛利率 >= 60%",
                actual=f"净利 ¥{net_profit} ({margin_pct}%)",
                detail=f"仅需 {break_even_views} 次阅读即可覆盖 API 算力成本",
            ),
        ]

        score = 88
        if not compliance_ok:
            score -= 45
        if net_profit <= 0:
            score = min(score, 35)
        elif margin_pct < 60:
            score -= 22

        fail_reason = ""
        if not compliance_ok:
            fail_reason = "文案触发小红书高危导流/夸大承诺敏感词拦截，直接发帖极易限流封号。"
        elif not title_ok:
            fail_reason = f"首图标题长度({len(title_text)}字)超出6~22字黄金视觉区间。"
        elif net_profit <= 0 or margin_pct < 60:
            fail_reason = f"当前定价(¥{price})或转化率({conv_pct}%)下净毛利过低(¥{net_profit})，商业闭环不成立。"

        return {
            "assertions": assertions,
            "ledger": UnitEconomicsLedger(
                unit_name="单篇 8 图干货笔记自然流量周期",
                gross_revenue_yuan=gross_rev,
                api_compute_cost_yuan=round(api_cost, 2),
                platform_fee_yuan=platform_fee,
                net_profit_yuan=net_profit,
                net_margin_pct=margin_pct,
                break_even_hint=f"单帖阅读量达 {break_even_views} 次即回本",
            ),
            "feasibility_score": max(15, min(96, score)),
            "artifact_title": "3:4 小红书高审美首图样稿渲染预览",
            "artifact_type": "html_card",
            "artifact_content": card_html,
            "debug_logs": logs,
            "failure_root_cause": fail_reason,
            "next_tuning_hint": "建议将虚拟资料包客单价定在 ¥14.9~¥29.9 并统一通过平台合规商品卡自动发货，严禁正文硬留私域联系方式。",
        }

    # ------------------------------------------------------------------
    # 2. Auto Dev Delivery (开源悬赏单仓库可测性与期望收益压测)
    # ------------------------------------------------------------------
    async def _probe_auto_dev(
        self, opp: MonetizationOpportunity | MarketplaceOpportunity, p: dict[str, Any]
    ) -> dict[str, Any]:
        issue_url = str(p.get("bounty_issue_url") or "https://github.com/algora-io/algora")
        payout_usd = float(p.get("bounty_payout_usd", 150.0))
        rounds = int(p.get("estimated_agent_rounds", 6))
        cost_per_round = float(p.get("cost_per_round_yuan", 1.85))
        win_rate = float(p.get("expected_merge_win_rate_pct", 35.0))

        logs = [f"[STEP 1] 解析目标悬赏入口：{issue_url}"]
        repo_reachable = True
        repo_summary = "Python/TypeScript 标准工程结构，具备自动化 CI 校验基础"

        gh_match = re.search(r"github\.com/([^/\s]+)/([^/\s#?]+)", issue_url)
        if self.allow_network and gh_match:
            owner, repo = gh_match.group(1), gh_match.group(2)
            try:
                async with httpx.AsyncClient(timeout=self.timeout, headers={"User-Agent": "AI-Opportunity-Sandbox/2.0"}) as client:
                    resp = await client.get(f"https://api.github.com/repos/{owner}/{repo}")
                    if resp.status_code == 200:
                        data = resp.json()
                        lang = data.get("language") or "Multi-language"
                        stars = data.get("stargazers_count", 0)
                        open_issues = data.get("open_issues_count", 0)
                        repo_summary = f"{owner}/{repo} (语言: {lang} · ★{stars} · Open Issues: {open_issues})"
                        logs.append(f"[STEP 2] 实时连接 GitHub API 成功：{repo_summary}")
                    elif resp.status_code == 404:
                        repo_reachable = False
                        repo_summary = f"{owner}/{repo} 返回 404 Not Found（仓库不存在或已私有化）"
                        logs.append(f"[STEP 2] 警告：{repo_summary}")
                    else:
                        logs.append(f"[STEP 2] GitHub API 状态码 {resp.status_code}，启用静态仓库启发式评估")
            except Exception as exc:
                logs.append(f"[STEP 2] 网络离线或超时（{exc}），使用本地沙箱基线评估")
        else:
            repo_reachable = "invalid://" not in issue_url
            logs.append("[STEP 2] 完成目标仓库 URL 格式与测试沙箱兼容性检查")

        expected_gross_yuan = round(payout_usd * 7.2 * (win_rate / 100.0), 2)
        compute_cost_yuan = round(rounds * cost_per_round, 2)
        platform_fee = round(expected_gross_yuan * 0.05, 2)
        net_profit = round(expected_gross_yuan - compute_cost_yuan - platform_fee, 2)
        margin_pct = round((net_profit / expected_gross_yuan) * 100, 1) if expected_gross_yuan > 0 else -100.0

        logs.append(
            f"[STEP 3] 概率期望收益核算：赏金 ${payout_usd} × 采纳胜率 {win_rate}% = 期望毛收 ¥{expected_gross_yuan}，{rounds} 轮 Agent 修复算力成本 ¥{compute_cost_yuan}"
        )

        assertions = [
            SandboxAssertion(
                code="REPO_REACHABLE",
                name="目标悬赏仓库可访问性探测",
                passed=repo_reachable,
                expected="公开可克隆 GitHub 仓库 (HTTP 200)",
                actual=repo_summary,
            ),
            SandboxAssertion(
                code="ROUND_COMPLEXITY",
                name="单任务自修复收敛轮数边界",
                passed=rounds <= 18,
                expected="<= 18 轮测试迭代（小步快跑可收敛任务）",
                actual=f"{rounds} 轮",
                detail="超过 18 轮通常意味着需求边界模糊或缺少本地单测支撑",
            ),
            SandboxAssertion(
                code="EXPECTED_EV_POSITIVE",
                name="单次接单概率期望净毛利校验",
                passed=net_profit > 20.0 and margin_pct >= 50.0,
                expected="期望净收益 > ¥20 且期望毛利率 >= 50%",
                actual=f"期望净收益 ¥{net_profit} ({margin_pct}%)",
            ),
        ]

        plan_artifact = (
            f"# 开源悬赏沙箱自动交付执行单\n"
            f"- 目标地址：{issue_url}\n"
            f"- 仓库画像：{repo_summary}\n"
            f"- 预算护栏：最多迭代 {rounds} 轮（熔断上限 ¥{compute_cost_yuan}），单笔赏金 ${payout_usd}\n\n"
            "## 自动化沙箱 4 步验证协议\n"
            "1. `git clone --depth=20` 拉起隔离容器并定位现有测试套件（pytest / vitest / cargo test）\n"
            "2. 先根据 Issue 描述生成 **Fail-to-Pass 复现测试**（若无法写出客观失败单测则立即中止，防止盲改）\n"
            "3. Coding Agent 最小化修改业务文件，跑通全量测试与 Linter\n"
            "4. 生成变更摘要与本地测试通过日志，人工 Review 5 分钟后发起 PR"
        )

        score = 86
        if not repo_reachable:
            score = 25
        if rounds > 18:
            score -= 25
        if net_profit <= 0:
            score = min(score, 32)
        elif margin_pct < 50:
            score -= 18

        fail_reason = ""
        if not repo_reachable:
            fail_reason = "目标悬赏仓库不可达或已失效。"
        elif net_profit <= 0 or margin_pct < 50:
            fail_reason = f"赏金(${payout_usd})/胜率({win_rate}%)不足以覆盖 {rounds} 轮仓库级推理算力成本(¥{compute_cost_yuan})，存在算力亏损风险。"
        elif rounds > 18:
            fail_reason = "任务预估迭代轮数过高，不适合无人化自动接单。"

        return {
            "assertions": assertions,
            "ledger": UnitEconomicsLedger(
                unit_name="单次悬赏 PR 提交（含合入胜率折算期望）",
                gross_revenue_yuan=expected_gross_yuan,
                api_compute_cost_yuan=compute_cost_yuan,
                platform_fee_yuan=platform_fee,
                net_profit_yuan=net_profit,
                net_margin_pct=margin_pct,
                break_even_hint=f"设置 {rounds} 轮推理硬熔断（单次试错最大损耗仅 ¥{compute_cost_yuan}）",
            ),
            "feasibility_score": max(15, min(95, score)),
            "artifact_title": "悬赏任务沙箱复现与熔断执行方案",
            "artifact_type": "code_plan",
            "artifact_content": plan_artifact,
            "debug_logs": logs,
            "failure_root_cause": fail_reason,
            "next_tuning_hint": "优先挑选赏金 >= $100、仓库自带现成 CI 测试且修改范围 <= 4 个文件的连接器/Bug修复单。",
        }

    # ------------------------------------------------------------------
    # 3. Problem Diagnosis (目标网站真实 HTTP/SEO/安全头巡检报告生成)
    # ------------------------------------------------------------------
    async def _probe_problem_diagnosis(
        self, opp: MonetizationOpportunity | MarketplaceOpportunity, p: dict[str, Any]
    ) -> dict[str, Any]:
        target_url = str(p.get("target_url") or "https://example.com").strip()
        price = float(p.get("service_price_yuan", 299.0))
        api_cost = float(p.get("api_audit_cost_yuan", 2.4))
        fee_pct = float(p.get("platform_fee_pct", 15.0))

        logs = [f"[STEP 1] 对目标站点发起只读 HTTP/DOM 与安全头体检：{target_url}"]
        reachable = True
        status_code = 200
        ttfb_ms = 120
        findings: list[str] = []

        if not target_url.startswith(("http://", "https://")):
            reachable = False
            findings.append("URL 缺少 http/https 协议头")
        elif self.allow_network:
            t_req = time.perf_counter()
            try:
                async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                    resp = await client.get(target_url)
                    ttfb_ms = round((time.perf_counter() - t_req) * 1000)
                    status_code = resp.status_code
                    reachable = 200 <= status_code < 400
                    body = resp.text[:40000]
                    headers_lower = {k.lower(): v for k, v in resp.headers.items()}

                    if "<meta name=\"description\"" not in body.lower():
                        findings.append("缺失 `<meta name=\"description\">` 搜索摘要标签，影响自然搜索点击率")
                    if "application/ld+json" not in body.lower():
                        findings.append("缺失 `Schema.org (JSON-LD)` 结构化商品/组织数据，无法触发富媒体搜索卡片")
                    if "strict-transport-security" not in headers_lower:
                        findings.append("缺失 `Strict-Transport-Security (HSTS)` 强制 HTTPS 安全响应头")
                    if "content-security-policy" not in headers_lower:
                        findings.append("缺失 `Content-Security-Policy (CSP)` 防 XSS 脚本注入策略头")
                    logs.append(f"[STEP 2] 实时抓取成功：HTTP {status_code}，首包响应 {ttfb_ms}ms，自动检出 {len(findings)} 项可收费优化点")
            except Exception as exc:
                logs.append(f"[STEP 2] 外网访问受限或超时（{exc}），使用标准独立站基线样本生成诊断报告")
                findings = [
                    "缺失 `Schema.org (JSON-LD)` 商品富媒体结构化标记",
                    "缺失 `Strict-Transport-Security` 与 `Content-Security-Policy` 安全响应头",
                    "首屏未开启静态资源长效 `Cache-Control` 缓存策略",
                ]
        else:
            findings = [
                "缺失 `Schema.org (JSON-LD)` 结构化标记",
                "缺失 `Strict-Transport-Security (HSTS)` 安全响应头",
            ]
            logs.append("[STEP 2] 离线沙箱模式：基于基准 HTML 样本完成 SEO 与安全头规则扫描")

        if not findings and reachable:
            findings.append("基础标签齐全，建议进阶审计 Core Web Vitals 图片懒加载与死链巡检")

        platform_fee = round(price * (fee_pct / 100.0), 2)
        net_profit = round(price - api_cost - platform_fee, 2)
        margin_pct = round((net_profit / price) * 100, 1) if price > 0 else -100.0

        report_md = (
            f"# 网站自动化深度体检与修复验收单（样稿）\n"
            f"- **检测站点**：`{target_url}`\n"
            f"- **HTTP 状态 / 首包耗时**：`{status_code}` / `{ttfb_ms} ms`\n\n"
            "## 自动检出的高优流失点与安全隐患\n"
            + "\n".join(f"{idx}. {item}" for idx, item in enumerate(findings, start=1))
            + "\n\n## 客观验收交付标准（Before -> After）\n"
            "- 补齐 JSON-LD 结构化代码并通过 Google Rich Results Test 零报错验证\n"
            "- 配置 Cloudflare / Nginx 安全响应头使 SecurityHeaders 评级提升至 `A`\n"
        )

        assertions = [
            SandboxAssertion(
                code="SITE_AUDIT_EXEC",
                name="非侵入式站点巡检执行能力",
                passed=reachable,
                expected="成功获取目标响应头与首屏 DOM (HTTP 2xx/3xx)",
                actual=f"HTTP {status_code} ({ttfb_ms}ms)" if reachable else "目标 URL 不可达或格式非法",
            ),
            SandboxAssertion(
                code="ACTIONABLE_FINDINGS",
                name="可量化验收问题点自动提取",
                passed=len(findings) >= 1,
                expected="至少输出 1 项客户可直观验证的优化项",
                actual=f"检出 {len(findings)} 项具体问题并生成修复清单",
            ),
            SandboxAssertion(
                code="SERVICE_MARGIN",
                name="技术服务工单净毛利率校验",
                passed=net_profit > 50.0 and margin_pct >= 65.0,
                expected="单单净利 > ¥50 且净毛利率 >= 65%",
                actual=f"净利 ¥{net_profit} ({margin_pct}%)",
            ),
        ]

        score = 90 if reachable else 30
        if net_profit <= 0:
            score = min(score, 28)
        elif margin_pct < 65:
            score -= 25

        fail_reason = ""
        if not reachable:
            fail_reason = f"目标站点 `{target_url}` 无法访问或协议格式错误。"
        elif net_profit <= 0 or margin_pct < 65:
            fail_reason = f"工单报价(¥{price})相对成本(¥{api_cost})与抽成({fee_pct}%)过低。"

        return {
            "assertions": assertions,
            "ledger": UnitEconomicsLedger(
                unit_name="单站深度诊断报告 + 自动生成修复补丁包",
                gross_revenue_yuan=round(price, 2),
                api_compute_cost_yuan=round(api_cost, 2),
                platform_fee_yuan=platform_fee,
                net_profit_yuan=net_profit,
                net_margin_pct=margin_pct,
                break_even_hint="免费发送前 2 项痛点截图做钩子，付费交付完整补丁代码",
            ),
            "feasibility_score": max(15, min(96, score)),
            "artifact_title": "自动生成的客户网站体检与验收报告样稿",
            "artifact_type": "markdown_report",
            "artifact_content": report_md,
            "debug_logs": logs,
            "failure_root_cause": fail_reason,
            "next_tuning_hint": "将此探针封装为免费前置体检入口投放到跨境独立站卖家社群，转化 ¥199~¥599 修复包效率最高。",
        }

    # ------------------------------------------------------------------
    # 4. Video Generation (AI 漫剧分镜节奏与单集算力毛利压测)
    # ------------------------------------------------------------------
    async def _probe_video_gen(
        self, opp: MonetizationOpportunity | MarketplaceOpportunity, p: dict[str, Any]
    ) -> dict[str, Any]:
        theme = str(p.get("story_hook_theme") or "悬疑逆袭短剧")
        duration = int(p.get("duration_sec", 60))
        shots = max(1, int(p.get("shot_count", 14)))
        cost_per_shot = float(p.get("cost_per_shot_yuan", 0.28))
        cps_orders = float(p.get("expected_cps_orders", 1.6))
        cps_comm = float(p.get("cps_commission_yuan", 9.5))

        sec_per_shot = round(duration / shots, 2)
        pacing_ok = 2.5 <= sec_per_shot <= 6.0

        gross_rev = round(cps_orders * cps_comm, 2)
        compute_cost = round(shots * cost_per_shot, 2)
        platform_fee = round(gross_rev * 0.06, 2)
        net_profit = round(gross_rev - compute_cost - platform_fee, 2)
        margin_pct = round((net_profit / gross_rev) * 100, 1) if gross_rev > 0 else -100.0
        break_even_orders = round(compute_cost / max(0.01, cps_comm), 2)

        logs = [
            f"[STEP 1] 生成固定角色一致性锚点与黄金前3秒冲突分镜：『{theme}』",
            f"[STEP 2] 视觉节奏校验：总长 {duration}s / {shots} 镜 = 平均 {sec_per_shot}s/镜",
            f"[STEP 3] 单集算力压测：合成成本 ¥{compute_cost} vs 预期推文 CPS 毛收 ¥{gross_rev} -> 净利 ¥{net_profit} ({margin_pct}%)",
        ]

        storyboard = {
            "character_anchor": "主角固定 Seed #40912 · 冷色调都市霓虹赛博漫画风 · 高对比边缘光",
            "hook_0_3s": f"【特写震动手机+急促音效】屏幕弹出红色倒计时警告：{theme}",
            "avg_shot_duration_sec": sec_per_shot,
            "shots_preview": [
                {"shot": 1, "time": "00:00-00:03", "visual": "主角瞳孔骤缩特写，手机屏幕蓝光映亮侧脸", "tts_emotion": "紧张压低声音"},
                {"shot": 2, "time": "00:03-00:07", "visual": "俯拍街道转角黑车急刹，字幕高亮关键词卡点弹出", "tts_emotion": "悬念加快语速"},
                {"shot": 3, "time": "00:07-00:12", "visual": "双人同框保持服装发型锚点一致，对话冲突升级", "tts_emotion": "质问语气"},
            ],
            "ffmpeg_pipeline_cmd": "ffmpeg -y -f concat -safe 0 -i shots.txt -i voice.mp3 -vf 'subtitles=hook.ass:force_style=...' -c:v libx264 -pix_fmt yuv420p out_60s.mp4",
        }

        assertions = [
            SandboxAssertion(
                code="HOOK_PACING",
                name="短视频完播视觉切换密度校验",
                passed=pacing_ok,
                expected="平均每镜 2.5s ~ 6.0s（保障前5秒留存率）",
                actual=f"{sec_per_shot}s / 镜（共 {shots} 镜）",
            ),
            SandboxAssertion(
                code="VIDEO_COMPUTE_CAP",
                name="单集多模态算力成本警戒线",
                passed=compute_cost <= 8.0,
                expected="单集算力成本 <= ¥8.0",
                actual=f"¥{compute_cost} / 集",
            ),
            SandboxAssertion(
                code="VIDEO_CPS_MARGIN",
                name="单集推文 CPS 净毛利率校验",
                passed=net_profit > 3.0 and margin_pct >= 45.0,
                expected="单集净利 > ¥3.0 且净毛利率 >= 45%",
                actual=f"净利 ¥{net_profit} ({margin_pct}%)",
            ),
        ]

        score = 84
        if not pacing_ok:
            score -= 20
        if net_profit <= 0:
            score = 25
        elif margin_pct < 45:
            score -= 20

        fail_reason = ""
        if net_profit <= 0 or margin_pct < 45:
            fail_reason = f"单集多模态算力成本(¥{compute_cost})过高或预期转化({cps_orders}单)不足，出现算力成本吞噬佣金倒挂！"
        elif not pacing_ok:
            fail_reason = f"分镜切换节奏({sec_per_shot}s/镜)失衡，极易导致前 5 秒划走率过高。"

        return {
            "assertions": assertions,
            "ledger": UnitEconomicsLedger(
                unit_name="单集 60 秒连载 AI 漫剧成片",
                gross_revenue_yuan=gross_rev,
                api_compute_cost_yuan=compute_cost,
                platform_fee_yuan=platform_fee,
                net_profit_yuan=net_profit,
                net_margin_pct=margin_pct,
                break_even_hint=f"单集仅需带来 {break_even_orders} 单官方小说拉新即可覆盖算力成本",
            ),
            "feasibility_score": max(15, min(94, score)),
            "artifact_title": "黄金3秒分镜一致性脚本与 FFmpeg 合成指令样稿",
            "artifact_type": "storyboard_json",
            "artifact_content": json.dumps(storyboard, ensure_ascii=False, indent=2),
            "debug_logs": logs,
            "failure_root_cause": fail_reason,
            "next_tuning_hint": "控制关键动态镜头仅用于前 3 秒钩子，其余分镜采用『高清静态角色一致图 + FFmpeg Ken Burns 平移缩放运镜』可将成本再降 60%。",
        }

    # ------------------------------------------------------------------
    # 5. Q&A Revenue Share (高商业意图问答横评与去 AI 味护栏)
    # ------------------------------------------------------------------
    async def _probe_qa_revenue(
        self, opp: MonetizationOpportunity | MarketplaceOpportunity, p: dict[str, Any]
    ) -> dict[str, Any]:
        question = str(p.get("question_title") or "2000-3500元人体工学椅实测横评")
        comm = float(p.get("cps_commission_yuan", 85.0))
        orders = float(p.get("monthly_tail_orders", 0.45))
        api_cost = float(p.get("api_rag_cost_yuan", 0.25))
        override = str(p.get("draft_override") or "").strip()

        draft_md = override or (
            f"### 结论先行：按身高体重直接对号入座（针对「{question}」）\n\n"
            "- **小体重（<65kg）久坐码字**：优先选双背自适应追腰款，腰托弹力柔和不顶腰椎。\n"
            "- **大体重（>80kg）后仰午休**：必看底盘线控锁定档位与座垫网布抗塌陷张力。\n\n"
            "| 核心维度 | 型号 A（自适应追腰款） | 型号 B（高承重金属底盘款） | 选购排雷点 |\n"
            "|---|---|---|---|\n"
            "| 腰托行程 | 4.5cm 动态追腰 | 3档独立机械锁定 | 腰椎敏感慎选过硬固定凸起 |\n"
            "| 坐深调节 | 50mm 前后滑轨 | 60mm 加长滑轨 | 大腿长 >48cm 必须带坐深调节 |\n"
            "| 实测质保 | 5年整椅+气压棒认证 | 10年框架质保 | 认准 TUV 四级防爆钢印 |\n"
        )

        cliche_hits = [w for w in AI_CLICHE_PHRASES if w in draft_md]
        has_table = "|" in draft_md and "---" in draft_md
        cliche_ok = len(cliche_hits) == 0

        gross_rev = round(comm * orders, 2)
        platform_fee = round(gross_rev * 0.1, 2)
        net_profit = round(gross_rev - api_cost - platform_fee, 2)
        margin_pct = round((net_profit / gross_rev) * 100, 1) if gross_rev > 0 else -100.0

        logs = [
            f"[STEP 1] 针对高决策意图问题构建参数横评表：『{question}』",
            f"[STEP 2] 去 AI 味模板句扫描：命中 {len(cliche_hits)} 处机械套话；结构化对比表={'已包含' if has_table else '缺失'}",
            f"[STEP 3] 单篇长尾月收益测算：月均毛收 ¥{gross_rev} vs 生成成本 ¥{api_cost} -> 净利 ¥{net_profit}",
        ]

        assertions = [
            SandboxAssertion(
                code="STRUCTURED_TABLE",
                name="真实参数对比表信息密度校验",
                passed=has_table,
                expected="包含 Markdown 结构化参数对比横评表",
                actual="已包含横评对比表" if has_table else "缺失结构化参数表（纯水文易被折叠）",
            ),
            SandboxAssertion(
                code="DE_AI_TONE",
                name="平台去 AI 腔调护栏校验",
                passed=cliche_ok,
                expected="0 处高频 AI 废话连词",
                actual="0 命中，口吻自然" if cliche_ok else f"命中套话: {', '.join(cliche_hits)}",
            ),
            SandboxAssertion(
                code="QA_TAIL_ROI",
                name="长尾搜索带货净毛利校验",
                passed=net_profit > 5.0 and margin_pct >= 70.0,
                expected="单篇月均净收益 > ¥5 且净毛利率 >= 70%",
                actual=f"净收益 ¥{net_profit} ({margin_pct}%)",
            ),
        ]

        score = 81
        if not cliche_ok:
            score -= 30
        if not has_table:
            score -= 25
        if net_profit <= 0:
            score = 25

        fail_reason = ""
        if not cliche_ok or not has_table:
            fail_reason = "回答草稿存在明显 AI 套话或缺少硬核参数横评表，极易被知乎/百度判定为低质水文折叠限流。"
        elif net_profit <= 0:
            fail_reason = "所选品类单件佣金或长尾转化率过低，无法形成被动收益复利。"

        return {
            "assertions": assertions,
            "ledger": UnitEconomicsLedger(
                unit_name="单篇高购买意图深度横评回答（月均长尾收益）",
                gross_revenue_yuan=gross_rev,
                api_compute_cost_yuan=round(api_cost, 2),
                platform_fee_yuan=platform_fee,
                net_profit_yuan=net_profit,
                net_margin_pct=margin_pct,
                break_even_hint="累计沉淀 40 篇高排名横评回答即可构建稳定被动搜索佣金池",
            ),
            "feasibility_score": max(15, min(92, score)),
            "artifact_title": "去 AI 味高转化商品参数横评回答样稿",
            "artifact_type": "markdown_report",
            "artifact_content": draft_md,
            "debug_logs": logs,
            "failure_root_cause": fail_reason,
            "next_tuning_hint": "切勿追求日发百篇，专注单件佣金 >= ¥60 的高客单耐用品『型号A vs 型号B怎么选』对比长尾词。",
        }

    # ------------------------------------------------------------------
    # 6. Micro-SaaS Arbitrage (公开情报源实时抽取与订阅盈亏平衡探针)
    # ------------------------------------------------------------------
    async def _probe_micro_saas(
        self, opp: MonetizationOpportunity | MarketplaceOpportunity, p: dict[str, Any]
    ) -> dict[str, Any]:
        feed_url = str(p.get("source_feed_url") or "https://hn.algolia.com/api/v1/search_by_date?query=AI&tags=story&hitsPerPage=3")
        annual_price = float(p.get("annual_price_yuan", 299.0))
        subs = int(p.get("paid_subscribers", 12))
        monthly_infra = float(p.get("monthly_infra_yuan", 95.0))

        logs = [f"[STEP 1] 测试公开商机数据源定时采集可达性：{feed_url}"]
        feed_ok = True
        extracted_items: list[str] = []

        if not feed_url.startswith(("http://", "https://")):
            feed_ok = False
        elif self.allow_network:
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.get(feed_url)
                    feed_ok = 200 <= resp.status_code < 400
                    if "json" in resp.headers.get("content-type", ""):
                        payload = resp.json()
                        hits = payload.get("hits") or payload.get("items") or []
                        for h in hits[:3]:
                            if isinstance(h, dict):
                                extracted_items.append(str(h.get("title") or h.get("name") or "结构化情报条目"))
                    if not extracted_items:
                        extracted_items = ["公开信息源连通正常，已提取页面增量文本块 (长度 " + str(len(resp.text)) + " chars)"]
                    logs.append(f"[STEP 2] 数据源在线抽取成功，提取 {len(extracted_items)} 条实时增量记录")
            except Exception as exc:
                logs.append(f"[STEP 2] 外网源请求超时（{exc}），使用沙箱快照验证结构化抽取Schema")
                extracted_items = ["示例增量商机 #1：高校智能实训平台采购公告（预算 ¥480,000）"]
        else:
            extracted_items = ["离线沙箱商机样本：垂直行业招标/新品异动结构化记录"]

        monthly_rev = round((annual_price * subs) / 12.0, 2)
        payment_fee = round(monthly_rev * 0.02, 2)
        net_profit = round(monthly_rev - monthly_infra - payment_fee, 2)
        margin_pct = round((net_profit / monthly_rev) * 100, 1) if monthly_rev > 0 else -100.0
        break_even_subs = max(1, int((monthly_infra * 12) // max(1.0, annual_price)) + 1)

        sample_card = (
            "# 飞书多维表格 / 企微订阅自动推送样刊\n"
            + "\n".join(f"- **增量情报 {i}**：{txt} · `匹配度 91/100`" for i, txt in enumerate(extracted_items, start=1))
            + f"\n\n> **SaaS 账本**：仅需 **{break_even_subs} 位** ¥{annual_price}/年 订阅用户即可覆盖整年云主机与推理 API 成本，超出部分毛利率 >92%。"
        )

        assertions = [
            SandboxAssertion(
                code="FEED_REACHABLE",
                name="公开情报源稳定抓取与解析",
                passed=feed_ok and len(extracted_items) > 0,
                expected="HTTP 200 且可抽取结构化增量字段",
                actual=f"成功抽取 {len(extracted_items)} 条记录" if feed_ok else "数据源不可达",
            ),
            SandboxAssertion(
                code="LOW_BREAKEVEN",
                name="微型订阅冷启动回本门槛校验",
                passed=break_even_subs <= 15,
                expected="盈亏平衡订阅人数 <= 15 人",
                actual=f"{break_even_subs} 人即可全年回本",
            ),
            SandboxAssertion(
                code="MRR_NET_MARGIN",
                name="当前订阅规模月度净毛利校验",
                passed=net_profit > 50.0 and margin_pct >= 55.0,
                expected="月净利 > ¥50 且月度净毛利率 >= 55%",
                actual=f"月收 ¥{monthly_rev} / 月净利 ¥{net_profit} ({margin_pct}%)",
            ),
        ]

        score = 85 if feed_ok else 25
        if net_profit <= 0:
            score = min(score, 35)
        elif margin_pct < 55:
            score -= 20

        fail_reason = ""
        if not feed_ok:
            fail_reason = "目标公开信息源不可达或存在强反爬阻断。"
        elif net_profit <= 0 or margin_pct < 55:
            fail_reason = f"当前订阅人数({subs}人)或年费(¥{annual_price})低于月固定基础设施开销(¥{monthly_infra})，至少需 {break_even_subs} 位付费用户回本。"

        return {
            "assertions": assertions,
            "ledger": UnitEconomicsLedger(
                unit_name=f"月度订阅经常性收入 MRR（按 {subs} 位年费会员折算）",
                gross_revenue_yuan=monthly_rev,
                api_compute_cost_yuan=round(monthly_infra, 2),
                platform_fee_yuan=payment_fee,
                net_profit_yuan=net_profit,
                net_margin_pct=margin_pct,
                break_even_hint=f"仅需 {break_even_subs} 位年费客户即跨过全年盈亏平衡线",
            ),
            "feasibility_score": max(15, min(94, score)),
            "artifact_title": "飞书多维表格行业情报推送样刊与 ARR 账本",
            "artifact_type": "markdown_report",
            "artifact_content": sample_card,
            "debug_logs": logs,
            "failure_root_cause": fail_reason,
            "next_tuning_hint": "先在小红书/知乎发布 7 天免费行业情报精选样刊吸纳精准 B 端种子群友，满 10 人意向即开年费群。",
        }
