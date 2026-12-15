/**
 * Dual-Mode Adaptive API & Browser Sandbox Client (v2.0 · FD-001)
 * Operates against FastAPI (/api/*) in full-stack server mode
 * OR static snapshots (./data/*.json + localStorage + in-browser sandbox evaluator) on GitHub Pages!
 */

const LOCAL_STATES_KEY = "ai_opportunity_radar_states_v1";
const LOCAL_MARKET_OVERLAY_KEY = "ai_opportunity_radar_market_v2";

const STAGE_NAMES = {
  L0_CANDIDATE: "L0 洞察候选池",
  L1_SANDBOX: "L1 沙箱调试中",
  L2_FEASIBLE: "L2 可实现机会库",
  L3_HIGH_VALUE: "L3 高价值重点投入",
  FALSIFIED: "证伪淘汰库",
};

function loadJsonStorage(key) {
  try {
    return JSON.parse(localStorage.getItem(key) || "{}");
  } catch {
    return {};
  }
}

function saveJsonStorage(key, val) {
  localStorage.setItem(key, JSON.stringify(val));
}

function saveLocalState(fingerprint, patch) {
  const all = loadJsonStorage(LOCAL_STATES_KEY);
  const prev = all[fingerprint] || { bookmarked: false, user_status: "new", user_note: "" };
  all[fingerprint] = { ...prev, ...patch, updated_at: new Date().toISOString() };
  saveJsonStorage(LOCAL_STATES_KEY, all);
  return all[fingerprint];
}

function mergeLocalStatesIntoReport(report) {
  if (!report || !Array.isArray(report.opportunities)) return report;
  const localMap = loadJsonStorage(LOCAL_STATES_KEY);
  for (const opp of report.opportunities) {
    const st = localMap[opp.fingerprint];
    if (st) {
      if (typeof st.bookmarked === "boolean") opp.bookmarked = st.bookmarked;
      if (st.user_status) opp.user_status = st.user_status;
      if (typeof st.user_note === "string") opp.user_note = st.user_note;
    }
  }
  return report;
}

function computeCompositeAndTier(theoreticalRoi, empiricalScore, automationRate) {
  let composite;
  if (empiricalScore == null) {
    composite = Math.min(77, Math.round(0.75 * theoreticalRoi + 0.15 * automationRate));
  } else {
    composite = Math.round(0.4 * theoreticalRoi + 0.4 * empiricalScore + 0.2 * automationRate);
  }
  composite = Math.max(0, Math.min(100, composite));
  let tier = "C";
  if (composite >= 85 && empiricalScore != null) tier = "S";
  else if (composite >= 78) tier = "A";
  else if (composite >= 68) tier = "B";
  return { composite, tier };
}

function buildClientSddSpec(item) {
  const today = new Date().toISOString().slice(0, 10);
  const slug = item.fingerprint.replace("opp_", "").toUpperCase().slice(0, 6);
  const exp = item.latest_experiment;
  const marginStr = exp ? `${exp.ledger.net_margin_pct}%` : item.gross_margin;
  const costStr = exp ? `¥${exp.ledger.api_compute_cost_yuan}` : item.startup_cost;
  const platforms = (item.target_platforms || []).join("、") || item.track_name;
  return `---
title: "${item.title} 自动化变现专案"
type: feature-spec
id: "HV-${slug}"
status: "draft"
priority: "P0"
created: "${today}"
author: "AI Opportunity Marketplace"
depends_on: ["001"]
layer: "B"
mvp: true
release: "v2.1"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-HV-${slug}: ${item.title}

## 概述
- 核心商业闭环：${item.tagline}
- 目标平台：${platforms}
- 实测经济账本：综合价值分 ${item.composite_value_score}/100 (${item.value_tier}) ｜ 单次成本 ${costStr} ｜ 实测净毛利率 ${marginStr}

## 验收标准

### AC-HV${slug}-001: 自动化交付物生成与成本熔断 [类型: 核心管线] [状态: TODO]
WHEN 输入目标赛道采集信号
THE SYSTEM SHALL 自动生成符合 ${platforms} 规范的交付成品包，且单次 API 算力消耗不超过 ${costStr}。

### AC-HV${slug}-002: 人工卡点终审与风控护栏 [类型: 风控] [状态: TODO]
WHEN 产物进入待发布/待提交队列
THE SYSTEM SHALL 完成敏感词与客观测试自检，并在「${item.human_checkpoint}」环节等待人工确认。
`;
}

/**
 * Client-side interactive sandbox probe evaluator for static GitHub Pages mode,
 * mirroring backend/sandbox/runner.py unit economics, compliance guardrails, and Gate 1 rules!
 */
function evaluateStaticBrowserProbe(item, params) {
  const t0 = performance.now();
  const nowStr = new Date().toISOString().replace("T", " ").slice(0, 19) + " (Browser Sandbox)";
  const track = item.track;
  let assertions = [];
  let ledger = null;
  let score = 82;
  let artifactTitle = "沙箱调试产出样稿";
  let artifactType = "markdown_report";
  let artifactContent = "";
  let failReason = "";
  let hint = "参数表现稳健，可按 48h MVP 计划启动小流量实测。";
  const logs = [`[BROWSER SANDBOX] 启动 ${item.track_name} 本地参数压测探针...`];

  if (track === "social_content_matrix") {
    const topic = String(params.niche_topic || "AI办公自动化指令模板");
    const price = Number(params.product_price_yuan ?? 19.9);
    const views = Number(params.avg_views_per_post ?? 1200);
    const conv = Number(params.conversion_rate_pct ?? 0.45);
    const cost = Number(params.api_render_cost_yuan ?? 0.12);
    const copy = String(params.draft_copy_override || "").trim() || `实测整理【${topic}】完整SOP与避坑核对表，店铺橱窗自动发模板。`;
    const bannedRe = /(加\s*[vV微]|微信号|vx\s*[:：]?|稳赚不赔|日入过万|躺赚)/;
    const hit = copy.match(bannedRe);
    const complianceOk = !hit;
    const gross = +(views * (conv / 100) * price).toFixed(2);
    const fee = +(gross * 0.05).toFixed(2);
    const net = +(gross - cost - fee).toFixed(2);
    const margin = gross > 0 ? +((net / gross) * 100).toFixed(1) : -100;
    assertions = [
      { code: "ANTI_BAN_GUARD", name: "社媒违禁导流词风控扫描", passed: complianceOk, expected: "0 命中导流/暴富词", actual: complianceOk ? "0 命中" : `命中: ${hit[0]}` },
      { code: "UNIT_MARGIN", name: "单帖边际净毛利正收益校验", passed: net > 1 && margin >= 60, expected: "净利 > ¥1 且毛利率 >= 60%", actual: `净利 ¥${net} (${margin}%)` },
    ];
    score = complianceOk && net > 1 && margin >= 60 ? 88 : 35;
    if (!complianceOk) failReason = `文案命中高危导流/夸大词「${hit[0]}」，极易触发限流封号。`;
    else if (net <= 0 || margin < 60) failReason = `当前客单价(¥${price})或转化率(${conv}%)下净利过低(¥${net})。`;
    ledger = { unit_name: "单篇 8 图干货笔记自然流量周期", gross_revenue_yuan: gross, api_compute_cost_yuan: cost, platform_fee_yuan: fee, net_profit_yuan: net, net_margin_pct: margin, break_even_hint: "严禁私域硬导流，走合规商品卡自动发货", execution_latency_ms: 8 };
    artifactType = "html_card";
    artifactTitle = "3:4 小红书高审美首图实时样稿";
    artifactContent = `<div style="max-width:330px;background:#FAF8F3;border:1px solid #DCD7CA;border-radius:12px;padding:16px;color:#161615;"><div style="font-size:11px;font-weight:700;color:#156646;margin-bottom:6px;">SOP PLAYBOOK · 01/06</div><div style="font-size:17px;font-weight:800;margin-bottom:8px;">实测省3小时！${topic.slice(0, 12)}清单</div><div style="font-size:12.5px;color:#4E4B44;">${copy.replace(/</g, "&lt;")}</div></div>`;
  } else if (track === "auto_dev_delivery") {
    const url = String(params.bounty_issue_url || "https://github.com/algora-io/algora");
    const payout = Number(params.bounty_payout_usd ?? 150);
    const rounds = Number(params.estimated_agent_rounds ?? 6);
    const roundCost = Number(params.cost_per_round_yuan ?? 1.85);
    const winRate = Number(params.expected_merge_win_rate_pct ?? 35);
    const urlOk = url.startsWith("https://github.com/");
    const gross = +(payout * 7.2 * (winRate / 100)).toFixed(2);
    const cost = +(rounds * roundCost).toFixed(2);
    const fee = +(gross * 0.05).toFixed(2);
    const net = +(gross - cost - fee).toFixed(2);
    const margin = gross > 0 ? +((net / gross) * 100).toFixed(1) : -100;
    assertions = [
      { code: "REPO_URL", name: "GitHub 悬赏仓库地址规范校验", passed: urlOk, expected: "https://github.com/...", actual: url },
      { code: "ROUND_CAP", name: "单任务自修复收敛轮数上限", passed: rounds <= 18, expected: "<= 18 轮", actual: `${rounds} 轮` },
      { code: "EXPECTED_EV", name: "概率期望净毛利正收益校验", passed: net > 20 && margin >= 50, expected: "期望净利 > ¥20 且毛利率 >= 50%", actual: `期望净利 ¥${net} (${margin}%)` },
    ];
    score = urlOk && rounds <= 18 && net > 20 && margin >= 50 ? 86 : 32;
    if (!urlOk) failReason = "悬赏链接不是有效的 GitHub 仓库地址。";
    else if (rounds > 18 || net <= 20 || margin < 50) failReason = `赏金($${payout})/胜率(${winRate}%)相对 ${rounds} 轮算力成本(¥${cost})不划算，存在算力倒挂风险。`;
    ledger = { unit_name: "单次悬赏 PR 提交期望账本", gross_revenue_yuan: gross, api_compute_cost_yuan: cost, platform_fee_yuan: fee, net_profit_yuan: net, net_margin_pct: margin, break_even_hint: `设置 ${rounds} 轮硬熔断（最大试错成本 ¥${cost}）`, execution_latency_ms: 9 };
    artifactType = "code_plan";
    artifactContent = `# 悬赏沙箱执行单\n- 目标: ${url}\n- 赏金: $${payout} (胜率 ${winRate}%)\n- 熔断轮数: ${rounds} 轮 (上限 ¥${cost})`;
  } else if (track === "video_generation") {
    const theme = String(params.story_hook_theme || "悬疑逆袭短剧");
    const dur = Number(params.duration_sec ?? 60);
    const shots = Math.max(1, Number(params.shot_count ?? 14));
    const shotCost = Number(params.cost_per_shot_yuan ?? 0.28);
    const orders = Number(params.expected_cps_orders ?? 1.6);
    const comm = Number(params.cps_commission_yuan ?? 9.5);
    const secPerShot = +(dur / shots).toFixed(2);
    const pacingOk = secPerShot >= 2.5 && secPerShot <= 6.0;
    const gross = +(orders * comm).toFixed(2);
    const cost = +(shots * shotCost).toFixed(2);
    const fee = +(gross * 0.06).toFixed(2);
    const net = +(gross - cost - fee).toFixed(2);
    const margin = gross > 0 ? +((net / gross) * 100).toFixed(1) : -100;
    assertions = [
      { code: "HOOK_PACING", name: "短视频分镜切换密度校验", passed: pacingOk, expected: "2.5s ~ 6.0s / 镜", actual: `${secPerShot}s / 镜` },
      { code: "CPS_MARGIN", name: "单集多模态算力毛利压测", passed: net > 3 && margin >= 45, expected: "净利 > ¥3 且毛利率 >= 45%", actual: `净利 ¥${net} (${margin}%)` },
    ];
    score = pacingOk && net > 3 && margin >= 45 ? 85 : 30;
    if (net <= 3 || margin < 45) failReason = `单集算力成本(¥${cost})过高或预期拉新(${orders}单)不足，出现算力成本倒挂！`;
    else if (!pacingOk) failReason = `分镜节奏(${secPerShot}s/镜)异常，影响前5秒留存。`;
    ledger = { unit_name: "单集 60s 连载 AI 漫剧成片", gross_revenue_yuan: gross, api_compute_cost_yuan: cost, platform_fee_yuan: fee, net_profit_yuan: net, net_margin_pct: margin, break_even_hint: `仅需 ${(cost / Math.max(0.1, comm)).toFixed(2)} 单拉新即回本`, execution_latency_ms: 8 };
    artifactType = "storyboard_json";
    artifactContent = JSON.stringify({ hook_0_3s: theme, avg_shot_sec: secPerShot, shots, compute_cost_yuan: cost }, null, 2);
  } else {
    // Generic real-time ledger & validation for problem_diagnosis / qa_revenue_share / micro_saas_arbitrage
    const gross = Number(params.service_price_yuan ?? (params.annual_price_yuan ? (Number(params.annual_price_yuan) * Number(params.paid_subscribers ?? 12)) / 12 : Number(params.cps_commission_yuan ?? 85) * Number(params.monthly_tail_orders ?? 0.45))).toFixed(2) * 1;
    const cost = Number(params.api_audit_cost_yuan ?? params.monthly_infra_yuan ?? params.api_rag_cost_yuan ?? 2.4);
    const feePct = Number(params.platform_fee_pct ?? 10);
    const fee = +(gross * (feePct / 100)).toFixed(2);
    const net = +(gross - cost - fee).toFixed(2);
    const margin = gross > 0 ? +((net / gross) * 100).toFixed(1) : -100;
    const draft = String(params.draft_override || "");
    const hasCliche = /(总而言之|综上所述|不言而喻)/.test(draft);
    const urlVal = String(params.target_url || params.source_feed_url || "https://example.com");
    const urlOk = urlVal.startsWith("http://") || urlVal.startsWith("https://");
    assertions = [
      { code: "INPUT_VALID", name: "目标输入与去 AI 腔调护栏校验", passed: urlOk && !hasCliche, expected: "合法 HTTP 目标且无机械套话", actual: !urlOk ? "URL 非法" : hasCliche ? "命中 AI 套话" : "校验通过" },
      { code: "NET_MARGIN", name: "单单元实测净毛利正收益校验", passed: net > 5 && margin >= 55, expected: "净利 > ¥5 且毛利率 >= 55%", actual: `净利 ¥${net} (${margin}%)` },
    ];
    score = urlOk && !hasCliche && net > 5 && margin >= 55 ? 85 : 32;
    if (!urlOk || hasCliche) failReason = "输入 URL 格式非法或文案命中高频 AI 水文套话。";
    else if (net <= 5 || margin < 55) failReason = `当前参数下净收益(¥${net})无法覆盖成本(¥${cost})与渠道损耗。`;
    ledger = { unit_name: `${item.track_name} 结算单元`, gross_revenue_yuan: +gross.toFixed(2), api_compute_cost_yuan: +cost.toFixed(2), platform_fee_yuan: fee, net_profit_yuan: net, net_margin_pct: margin, break_even_hint: "基于当前调试参数实时重算", execution_latency_ms: 8 };
    artifactContent = `# ${item.title} 沙箱调参验证报告\n- 目标参数：${JSON.stringify(params)}\n- 核算毛收：¥${gross.toFixed(2)} ｜ 成本：¥${cost} ｜ 净利：¥${net} (${margin}%)`;
  }

  const elapsed = Math.max(2, Math.round(performance.now() - t0));
  ledger.execution_latency_ms = elapsed;
  const passed = assertions.every((a) => a.passed) && ledger.net_margin_pct > 0 && score >= 70;
  logs.push(`[ASSERT] 关键断言通过数 ${assertions.filter((a) => a.passed).length}/${assertions.length} · 净毛利率 ${ledger.net_margin_pct}%`);
  logs.push(`[GATE 1] 判定结果 = ${passed ? "PASS (允许晋升 L2 可实现库)" : "FAIL (门禁拦截)"}`);

  return {
    experiment_id: `exp_local_${Date.now().toString(36)}`,
    fingerprint: item.fingerprint,
    track,
    probe_name: `${item.track_name} 交互式参数压测探针`,
    executed_at: nowStr,
    execution_mode: "interactive_debug",
    params,
    passed,
    feasibility_score: score,
    assertions,
    ledger,
    sample_artifact_title: artifactTitle,
    sample_artifact_type: artifactType,
    sample_artifact_content: artifactContent,
    debug_logs: logs,
    failure_root_cause: passed ? "" : failReason,
    next_tuning_hint: hint,
  };
}

export class RadarApiClient {
  constructor() {
    this.isServerMode = false;
    this.cachedStaticMarket = null;
  }

  async detectMode() {
    try {
      const resp = await fetch("./api/health", { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        this.isServerMode = data.status === "ok";
        return this.isServerMode;
      }
    } catch {
      this.isServerMode = false;
    }
    return false;
  }

  async getReportsList() {
    if (this.isServerMode) {
      const resp = await fetch("./api/reports", { cache: "no-store" });
      if (!resp.ok) throw new Error("无法获取历史研报列表");
      const data = await resp.json();
      return data.reports || [];
    }
    const resp = await fetch("./data/reports_index.json", { cache: "no-store" });
    if (!resp.ok) return [];
    return await resp.json();
  }

  async getReport(reportId = "latest") {
    if (this.isServerMode) {
      const url = reportId === "latest" ? "./api/reports/latest" : `./api/reports/${encodeURIComponent(reportId)}`;
      const resp = await fetch(url, { cache: "no-store" });
      if (!resp.ok) throw new Error("无法加载研报数据");
      return await resp.json();
    }
    const url = reportId === "latest" ? "./data/latest.json" : `./data/reports/${encodeURIComponent(reportId)}.json`;
    const resp = await fetch(url, { cache: "no-store" });
    if (!resp.ok) throw new Error("静态数据包尚未生成");
    const report = await resp.json();
    return mergeLocalStatesIntoReport(report);
  }

  // ------------------------- Marketplace & Sandbox -------------------------
  async getSandboxPresets() {
    if (this.isServerMode) {
      const resp = await fetch("./api/sandbox/presets", { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        return data.presets || {};
      }
    }
    const market = await this._loadStaticMarketplace();
    return market.presets || {};
  }

  async getMarketplace() {
    if (this.isServerMode) {
      const resp = await fetch("./api/marketplace", { cache: "no-store" });
      if (!resp.ok) throw new Error("无法加载机会市场数据");
      return await resp.json();
    }
    return await this._loadStaticMarketplace();
  }

  async _loadStaticMarketplace() {
    if (!this.cachedStaticMarket) {
      const resp = await fetch("./data/marketplace.json", { cache: "no-store" });
      if (resp.ok) {
        this.cachedStaticMarket = await resp.json();
      } else {
        this.cachedStaticMarket = { funnel_counts: {}, tier_counts: {}, total_count: 0, presets: {}, items: [] };
      }
    }
    const overlays = loadJsonStorage(LOCAL_MARKET_OVERLAY_KEY);
    const states = loadJsonStorage(LOCAL_STATES_KEY);
    const items = (this.cachedStaticMarket.items || []).map((raw) => {
      const merged = { ...raw, ...(overlays[raw.fingerprint] || {}) };
      const st = states[raw.fingerprint];
      if (st) {
        if (typeof st.bookmarked === "boolean") merged.bookmarked = st.bookmarked;
        if (typeof st.user_note === "string") merged.user_note = st.user_note;
      }
      return merged;
    });

    const funnel_counts = { L0_CANDIDATE: 0, L1_SANDBOX: 0, L2_FEASIBLE: 0, L3_HIGH_VALUE: 0, FALSIFIED: 0 };
    const tier_counts = { S: 0, A: 0, B: 0, C: 0 };
    for (const it of items) {
      funnel_counts[it.stage] = (funnel_counts[it.stage] || 0) + 1;
      if (it.stage !== "FALSIFIED") tier_counts[it.value_tier] = (tier_counts[it.value_tier] || 0) + 1;
    }
    const rank = { L3_HIGH_VALUE: 0, L2_FEASIBLE: 1, L1_SANDBOX: 2, L0_CANDIDATE: 3, FALSIFIED: 4 };
    items.sort((a, b) => (rank[a.stage] ?? 9) - (rank[b.stage] ?? 9) || b.composite_value_score - a.composite_value_score);

    return {
      funnel_counts,
      tier_counts,
      total_count: items.length,
      presets: this.cachedStaticMarket.presets || {},
      items,
    };
  }

  async runSandboxProbe(fingerprint, params, autoTransition = true) {
    if (this.isServerMode) {
      const resp = await fetch("./api/sandbox/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fingerprint, params, auto_transition: autoTransition }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || "沙箱探针运行失败");
      }
      return await resp.json();
    }

    // Static GitHub Pages interactive browser sandbox execution
    const market = await this._loadStaticMarketplace();
    const item = market.items.find((i) => i.fingerprint === fingerprint);
    if (!item) throw new Error("未找到对应市场机会");

    const exp = evaluateStaticBrowserProbe(item, params);
    const overlays = loadJsonStorage(LOCAL_MARKET_OVERLAY_KEY);
    const nextPass = (item.pass_count || 0) + (exp.passed ? 1 : 0);
    const nextFail = (item.fail_count || 0) + (exp.passed ? 0 : 1);
    const { composite, tier } = computeCompositeAndTier(item.theoretical_roi_score, exp.feasibility_score, item.automation_rate);

    let nextStage = item.stage;
    const history = [...(item.transition_history || [])];
    if (autoTransition) {
      if (exp.passed && (item.stage === "L0_CANDIDATE" || item.stage === "L1_SANDBOX")) {
        nextStage = "L2_FEASIBLE";
        history.push({
          from_stage: item.stage,
          to_stage: "L2_FEASIBLE",
          trigger: "auto_gate1",
          reason: `浏览器沙箱实测通过（可行性 ${exp.feasibility_score}/100，净毛利率 ${exp.ledger.net_margin_pct}%），自动晋升 L2 可实现库`,
          experiment_id: exp.experiment_id,
          timestamp: exp.executed_at,
        });
      } else if (!exp.passed && item.stage === "L0_CANDIDATE") {
        nextStage = "L1_SANDBOX";
        history.push({
          from_stage: "L0_CANDIDATE",
          to_stage: "L1_SANDBOX",
          trigger: "sandbox_retry",
          reason: exp.failure_root_cause || "首次沙箱调试未通过，转入 L1 待调优",
          experiment_id: exp.experiment_id,
          timestamp: exp.executed_at,
        });
      }
    }

    const patch = {
      stage: nextStage,
      stage_label: STAGE_NAMES[nextStage],
      value_tier: tier,
      empirical_feasibility_score: exp.feasibility_score,
      composite_value_score: composite,
      experiment_count: (item.experiment_count || 0) + 1,
      pass_count: nextPass,
      fail_count: nextFail,
      latest_experiment: exp,
      transition_history: history,
    };
    overlays[fingerprint] = { ...(overlays[fingerprint] || {}), ...patch };
    saveJsonStorage(LOCAL_MARKET_OVERLAY_KEY, overlays);
    return { experiment: exp, opportunity: { ...item, ...patch } };
  }

  async transitionMarketplaceStage(fingerprint, targetStage, reason = "") {
    if (this.isServerMode) {
      const resp = await fetch(`./api/marketplace/${encodeURIComponent(fingerprint)}/transition`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target_stage: targetStage, reason }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || "阶段流转被门禁拦截");
      }
      return await resp.json();
    }

    const market = await this._loadStaticMarketplace();
    const item = market.items.find((i) => i.fingerprint === fingerprint);
    if (!item) throw new Error("未找到对应市场机会");

    if (targetStage === "L2_FEASIBLE" || targetStage === "L3_HIGH_VALUE") {
      const hasPass = (item.pass_count || 0) > 0 || (item.latest_experiment && item.latest_experiment.passed);
      if (!hasPass) {
        throw new Error("门禁拦截：该机会尚未通过任何沙箱实验验证，严禁越级进入可实现或高价值阶段！");
      }
    }

    const overlays = loadJsonStorage(LOCAL_MARKET_OVERLAY_KEY);
    const nowStr = new Date().toISOString().replace("T", " ").slice(0, 19);
    const sddDraft = targetStage === "L3_HIGH_VALUE" ? (item.sdd_spec_draft || buildClientSddSpec(item)) : item.sdd_spec_draft;
    const falsifiedReason = targetStage === "FALSIFIED" ? (reason || "实测商业或风控闭环不可行，归入证伪淘汰库") : item.falsified_reason;
    const history = [
      ...(item.transition_history || []),
      {
        from_stage: item.stage,
        to_stage: targetStage,
        trigger: targetStage === "FALSIFIED" ? "falsified_reject" : "manual_review",
        reason: reason || `流转至 ${STAGE_NAMES[targetStage]}`,
        experiment_id: item.latest_experiment?.experiment_id || "",
        timestamp: nowStr,
      },
    ];
    const patch = {
      stage: targetStage,
      stage_label: STAGE_NAMES[targetStage],
      sdd_spec_draft: sddDraft,
      falsified_reason: falsifiedReason,
      transition_history: history,
    };
    overlays[fingerprint] = { ...(overlays[fingerprint] || {}), ...patch };
    saveJsonStorage(LOCAL_MARKET_OVERLAY_KEY, overlays);
    return { opportunity: { ...item, ...patch } };
  }

  async updateOpportunityState(fingerprint, patch) {
    saveLocalState(fingerprint, patch);
    if (this.isServerMode) {
      const resp = await fetch(`./api/opportunities/${encodeURIComponent(fingerprint)}/state`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      });
      if (!resp.ok) throw new Error("状态同步失败");
      return await resp.json();
    }
    return loadJsonStorage(LOCAL_STATES_KEY)[fingerprint];
  }

  async triggerRun(periodType = "manual") {
    if (!this.isServerMode) {
      throw new Error("当前为 GitHub Pages 纯静态托管模式，定期跑批与云端自动冒烟由 GitHub Actions 自动执行");
    }
    const resp = await fetch("./api/runs/trigger", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ period_type: periodType, send_notifications: true }),
    });
    if (!resp.ok) throw new Error("触发运行失败");
    return await resp.json();
  }

  async pollRun(runId) {
    const resp = await fetch(`./api/runs/${encodeURIComponent(runId)}`, { cache: "no-store" });
    if (!resp.ok) throw new Error("查询运行进度失败");
    return await resp.json();
  }

  async getSettings() {
    if (!this.isServerMode) return null;
    const resp = await fetch("./api/settings", { cache: "no-store" });
    if (!resp.ok) return null;
    return await resp.json();
  }

  async saveSettings(payload) {
    if (!this.isServerMode) {
      throw new Error("静态托管模式下请在 GitHub 仓库 Settings -> Secrets 中配置密钥与推送参数");
    }
    const resp = await fetch("./api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) throw new Error("保存配置失败");
    return await resp.json();
  }

  async sendTestNotification() {
    if (!this.isServerMode) {
      throw new Error("静态托管模式下请运行 GitHub Actions Workflow 测试推送");
    }
    const resp = await fetch("./api/notifications/test", { method: "POST" });
    if (!resp.ok) throw new Error("测试推送请求失败");
    return await resp.json();
  }
}
