import { RadarApiClient, ensureClientUserJourney, ensureClientCommercialValuation } from "./api.js";

const api = new RadarApiClient();

const state = {
  activeTab: "overview",
  workbenchMode: "sandbox",
  report: null,
  reportsList: [],
  marketplace: { funnel_counts: {}, tier_counts: {}, items: [] },
  ledgerSummary: null,
  sandboxPresets: {},
  selectedLayer: "ALL",
  selectedGrade: "ALL",
  selectedStage: "ALL",
  selectedTier: "ALL",
  selectedTrack: "ALL",
  oppSearch: "",
  sandboxSelectedFp: "",
  studioSelectedFp: "",
  currentStudioPkg: null,
  selectedStudioFileIdx: 0,
  lastLiveExecResult: null,
  selectedBeachheadWedge: "med_gov_tender",
  beachheadPatrol: null,
  omnichannelReport: null,
  selectedOmniPlatform: "feishu",
  selectedXhsCardIdx: 0,
  acquisitionKit: null,
  selectedAcqTab: "personas",
  deferredInstallPrompt: null,
};

const STAGE_BADGES = {
  L0_CANDIDATE: { label: "L0 洞察候选池", cls: "tag-neutral" },
  L1_SANDBOX: { label: "L1 沙箱调试中", cls: "tag-amber" },
  L2_FEASIBLE: { label: "L2 可实现机会库", cls: "tag-emerald" },
  L3_HIGH_VALUE: { label: "L3 高价值重点投入", cls: "tag-cobalt" },
  FALSIFIED: { label: "已证伪淘汰", cls: "tag-crimson" },
};

const HEALTH_BADGES = {
  proven_winner: { label: "🚀 实盘盈利赢家", cls: "tag-emerald" },
  stop_loss_warning: { label: "⚠ 止损熔断预警", cls: "tag-crimson" },
  in_trial: { label: "🧪 实盘试跑中", cls: "tag-cobalt" },
  untested_live: { label: "○ 待实盘首单", cls: "tag-neutral" },
};

const CRM_STATUS_OPTIONS = [
  { value: "new", label: "待触达" },
  { value: "contacted", label: "已投递破冰" },
  { value: "negotiating", label: "沟通议价中" },
  { value: "won", label: "🎉 已成交入账" },
  { value: "archived", label: "已忽略/归档" },
];

const FEEDBACK_TYPE_META = {
  feature_request: { label: "💡 新增需求 / 扩品线索", cls: "tag-cobalt" },
  bug_or_noise: { label: "⚠️ 误报噪音 / 交付卡点", cls: "tag-amber" },
  positive: { label: "👍 客户认可 / 续费信号", cls: "tag-emerald" },
  churn_risk: { label: "🚨 退订 / 差评风险预警", cls: "tag-crimson" },
};

const VERDICT_BADGES = {
  主力抢滩直投: { label: "主力抢滩直投", cls: "tag-emerald" },
  精准小切口试单: { label: "精准小切口试单", cls: "tag-cobalt" },
  需收缩换道转型: { label: "需收缩换道转型", cls: "tag-amber" },
};

function esc(str) {
  const div = document.createElement("div");
  div.textContent = str == null ? "" : String(str);
  return div.innerHTML;
}

function fmtMoney(n) {
  const num = Number(n || 0);
  return `¥${num.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

let toastTimer = null;
function showToast(msg) {
  const el = document.getElementById("app-toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("visible"), 3400);
}

/* ==========================================================================
   Navigation & Tab Switching
   ========================================================================== */

function switchTab(tabName) {
  state.activeTab = tabName;
  for (const name of ["overview", "insights", "opportunities", "sandbox", "settings"]) {
    const panel = document.getElementById(`panel-${name}`);
    if (panel) panel.hidden = name !== tabName;
  }
  document.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  if (tabName === "sandbox") {
    switchWorkbenchMode(state.workbenchMode);
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function switchWorkbenchMode(mode) {
  state.workbenchMode = mode === "studio" ? "studio" : "sandbox";
  const sbBtn = document.getElementById("btn-mode-sandbox");
  const stBtn = document.getElementById("btn-mode-studio");
  const sbPanel = document.getElementById("subpanel-sandbox-probe");
  const stPanel = document.getElementById("subpanel-execution-studio");
  if (sbBtn) sbBtn.classList.toggle("active", state.workbenchMode === "sandbox");
  if (stBtn) stBtn.classList.toggle("active", state.workbenchMode === "studio");
  if (sbPanel) sbPanel.hidden = state.workbenchMode !== "sandbox";
  if (stPanel) stPanel.hidden = state.workbenchMode !== "studio";

  if (state.workbenchMode === "studio") {
    renderStudioSubpanel();
  } else {
    renderSandboxTab();
  }
}

function jumpToSandboxWithOpp(fingerprint) {
  state.sandboxSelectedFp = fingerprint;
  state.workbenchMode = "sandbox";
  switchTab("sandbox");
}

function jumpToStudioWithOpp(fingerprint = "") {
  if (fingerprint) state.studioSelectedFp = fingerprint;
  state.workbenchMode = "studio";
  switchTab("sandbox");
}

/* ==========================================================================
   Rendering: Survival Strip, Overview, Agent 1 Insights, Marketplace
   ========================================================================== */

function renderSurvivalStrip() {
  const sum = state.ledgerSummary || {
    monthly_target_yuan: 15000,
    month_revenue_yuan: 0,
    month_cost_yuan: 0,
    month_net_profit_yuan: 0,
    target_progress_pct: 0,
    total_net_profit_yuan: 0,
    total_orders: 0,
    proven_winner_count: 0,
    stop_loss_warning_count: 0,
  };
  const pct = Math.max(0, Number(sum.target_progress_pct || 0));
  const clampedBar = Math.min(100, pct);

  const monthNetEl = document.getElementById("surv-month-net");
  if (!monthNetEl) return;
  monthNetEl.textContent = fmtMoney(sum.month_net_profit_yuan);
  monthNetEl.style.color = sum.month_net_profit_yuan < 0 ? "#FCA5A5" : "#4ADE80";
  document.getElementById("surv-target-val").textContent = `¥${Number(sum.monthly_target_yuan || 15000).toLocaleString("zh-CN")}`;
  document.getElementById("surv-progress-pct").textContent = `${pct.toFixed(1)}%`;
  document.getElementById("surv-progress-bar").style.width = `${clampedBar}%`;
  document.getElementById("surv-month-rev-cost").textContent = `${fmtMoney(sum.month_revenue_yuan)} / ${fmtMoney(sum.month_cost_yuan)}`;
  document.getElementById("surv-total-net-orders").textContent = `${fmtMoney(sum.total_net_profit_yuan)} (${sum.total_orders || 0} 单)`;
  document.getElementById("surv-winners-count").textContent = `${sum.proven_winner_count || 0} 个专案`;
  document.getElementById("surv-stoploss-count").textContent = `${sum.stop_loss_warning_count || 0} 个专案`;
}

function openSurvivalTargetDrawer() {
  const currentTarget = state.ledgerSummary?.monthly_target_yuan || 15000;
  openDrawer(
    "设定超级个体月度生存净利目标",
    `<div class="form-grid" style="gap:14px;">
      <div style="font-size:13.5px;color:var(--ink-secondary);line-height:1.65;">
        独立超级 AI 专家以<strong>扣除算力与渠道成本后的真实到手月度净利润</strong>作为生存与扩张基准线（例如 ¥15,000 保底生存、¥35,000 舒适独立、¥80,000 规模化复利）。
      </div>
      <div>
        <label class="field-label" for="drawer-input-survival-target">月度实盘净利目标 (¥ 人民币)</label>
        <input type="number" id="drawer-input-survival-target" class="input-control mono" min="100" step="500" value="${esc(currentTarget)}" />
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        <button type="button" class="btn btn-secondary btn-sm surv-preset-btn" data-val="15000">¥15,000 独立生存线</button>
        <button type="button" class="btn btn-secondary btn-sm surv-preset-btn" data-val="30000">¥30,000 稳健增长线</button>
        <button type="button" class="btn btn-secondary btn-sm surv-preset-btn" data-val="60000">¥60,000 超级复利线</button>
      </div>
      <button type="button" class="btn btn-primary" id="drawer-btn-save-survival-target">保存月度生存目标</button>
    </div>`
  );
  document.querySelectorAll(".surv-preset-btn").forEach((b) => {
    b.onclick = () => {
      document.getElementById("drawer-input-survival-target").value = b.dataset.val;
    };
  });
  document.getElementById("drawer-btn-save-survival-target").onclick = async () => {
    const val = Number(document.getElementById("drawer-input-survival-target").value || 15000);
    try {
      state.ledgerSummary = await api.updateSurvivalTarget(val);
      renderSurvivalStrip();
      closeDrawer();
      showToast(`月度生存净利目标已更新为 ¥${val.toLocaleString("zh-CN")}`);
    } catch (err) {
      showToast(err.message || "更新目标失败");
    }
  };
}

function renderAll() {
  renderSurvivalStrip();
  const rep = state.report;
  const marketItems = state.marketplace.items || [];
  const counts = state.marketplace.funnel_counts || {};

  if (rep) {
    document.getElementById("report-time-label").textContent = `发布于 ${rep.generated_at}`;
    document.getElementById("engine-mode-label").textContent = rep.engine_mode;

    const totalSignals =
      Object.values(rep.source_stats || {}).reduce((a, b) => a + b, 0) || (rep.raw_signals || []).length;
    document.getElementById("kpi-signals").textContent = totalSignals;
    document.getElementById("kpi-insights").textContent = (rep.tech_insights || []).length;
    document.getElementById("kpi-automation").textContent = `${rep.avg_automation_rate ?? 0}%`;

    document.getElementById("overview-report-title").textContent = rep.title;
    document.getElementById("overview-exec-summary").textContent = rep.executive_summary;
    document.getElementById("overview-takeaways").innerHTML = (rep.key_takeaways || [])
      .map((item) => `<li>${esc(item)}</li>`)
      .join("");

    const topInsights = (rep.tech_insights || []).filter((i) => i.grade === "S").slice(0, 3);
    document.getElementById("overview-top-insights").innerHTML = topInsights.map(renderInsightCardHtml).join("");

    const signals = (rep.raw_signals || []).slice(0, 8);
    document.getElementById("raw-signal-count-label").textContent = `展示前 ${signals.length} 条实时抓取源`;
    document.getElementById("overview-raw-signals").innerHTML = signals
      .map(
        (sig) => `
        <div style="padding:9px 0;border-bottom:1px solid var(--border-hairline);display:flex;justify-content:space-between;gap:10px;align-items:baseline;">
          <div style="min-width:0;">
            <span class="tag ${sig.signal_intent === "payable_lead" ? "tag-emerald" : "tag-neutral"}" style="margin-right:6px;">${esc(sig.source_label)}</span>
            ${sig.estimated_payout ? `<span class="tag tag-amber mono" style="margin-right:6px;">${esc(sig.estimated_payout)}</span>` : ""}
            <a href="${esc(sig.url)}" target="_blank" rel="noopener noreferrer" class="source-link" style="font-size:13.5px;font-weight:600;white-space:normal;">
              ${esc(sig.title)}
            </a>
          </div>
          <span class="mono" style="font-size:11.5px;color:var(--ink-muted);flex-shrink:0;">${esc(sig.metrics)}</span>
        </div>`
      )
      .join("");
  }

  const verifiedCount = (counts.L2_FEASIBLE || 0) + (counts.L3_HIGH_VALUE || 0);
  document.getElementById("kpi-verified-feasible").textContent = `${verifiedCount} / ${marketItems.length || 0}`;
  document.getElementById("kpi-verified-note").textContent = `L2 可实现 ${counts.L2_FEASIBLE || 0} · L3 高价值立项 ${counts.L3_HIGH_VALUE || 0}`;

  // Overview Top Marketplace cards (excluding FALSIFIED)
  const activeMarket = marketItems.filter((m) => m.stage !== "FALSIFIED").slice(0, 3);
  document.getElementById("overview-top-opps").innerHTML = activeMarket.length
    ? activeMarket.map(renderMarketplaceCardHtml).join("")
    : (rep?.opportunities || []).slice(0, 3).map(renderFallbackReportOppHtml).join("");

  renderInsightsTab();
  renderMarketplaceTab();
  if (state.activeTab === "sandbox") {
    if (state.workbenchMode === "studio") {
      renderStudioSubpanel();
    } else {
      renderSandboxTab();
    }
  }
  bindDynamicCardEvents();
}

function renderInsightCardHtml(ins) {
  const gradeClass = ins.grade === "S" ? "tag-amber" : ins.grade === "A" ? "tag-cobalt" : "tag-neutral";
  const unlockedHtml = (ins.unlocked_capabilities || [])
    .map((cap) => `<span class="unlocked-pill">解锁能力：${esc(cap)}</span>`)
    .join("");
  const sourcesHtml = (ins.sources || [])
    .map(
      (s) =>
        `<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer" class="source-link">↗ ${esc(s.title)}</a>`
    )
    .join("");

  return `
    <article class="insight-card">
      <div class="badge-row">
        <div class="badge-group">
          <span class="tag tag-neutral mono">${esc(ins.layer_code)} · ${esc(ins.layer_name)}</span>
          <span class="tag ${gradeClass}">${esc(ins.grade_label)}</span>
        </div>
        <span class="mono" style="font-size:12px;font-weight:700;color:var(--emerald-700);">
          成熟度 ${ins.maturity_score}/100
        </span>
      </div>
      <h3 class="card-title">${esc(ins.title)}</h3>
      <p class="card-body-text">${esc(ins.summary)}</p>
      <div class="breakthrough-callout">
        <strong>核心拐点：</strong>${esc(ins.breakthrough_point)}
      </div>
      <div class="maturity-meta-row">
        <span><strong>成本趋势：</strong>${esc(ins.cost_trend)}</span>
        <span><strong>红利窗口：</strong>${esc(ins.window_period)}</span>
      </div>
      <div style="font-size:13px;color:var(--ink-secondary);margin-bottom:6px;">
        <strong>变现启发：</strong>${esc(ins.opportunity_hint)}
      </div>
      <div class="unlocked-list">${unlockedHtml}</div>
      ${sourcesHtml ? `<div class="source-links-row">${sourcesHtml}</div>` : ""}
    </article>
  `;
}

function renderMarketplaceCardHtml(item) {
  const stageMeta = STAGE_BADGES[item.stage] || STAGE_BADGES.L0_CANDIDATE;
  const tierClass = item.value_tier === "S" ? "tag-amber" : item.value_tier === "A" ? "tag-emerald" : "tag-neutral";
  const exp = item.latest_experiment;
  const healthStatus = item.realized_health_status || "untested_live";
  const healthMeta = HEALTH_BADGES[healthStatus] || HEALTH_BADGES.untested_live;

  let proofBarHtml = "";
  if (item.stage === "FALSIFIED") {
    proofBarHtml = `
      <div class="sandbox-proof-bar falsified">
        <span><strong>✕ 已证伪淘汰：</strong>${esc(item.falsified_reason || "实测商业或技术闭环不成立")}</span>
      </div>`;
  } else if (exp && exp.passed) {
    proofBarHtml = `
      <div class="sandbox-proof-bar verified">
        <span><strong>✓ 沙箱实测通过：</strong>可行性 ${exp.feasibility_score}/100 · 单笔净利 ¥${exp.ledger.net_profit_yuan} (净毛利率 ${exp.ledger.net_margin_pct}%)</span>
        <span class="mono">${item.stage === "L3_HIGH_VALUE" ? "已解锁 .zip 投产包" : "可一键导出投产包"}</span>
      </div>`;
  } else if (exp && !exp.passed) {
    proofBarHtml = `
      <div class="sandbox-proof-bar failed">
        <span><strong>⚠ 沙箱待调优：</strong>${esc(exp.failure_root_cause || "实测未过门禁，需调整定价或参数")}</span>
      </div>`;
  } else {
    proofBarHtml = `
      <div class="sandbox-proof-bar pending">
        <span>○ 尚未沙箱实测（门禁锁定：需在实验沙箱跑通后方可导入 L2 可实现阶段）</span>
      </div>`;
  }

  let liveHealthBadgeHtml = "";
  if (healthStatus === "proven_winner") {
    liveHealthBadgeHtml = `<span class="tag tag-emerald mono">🚀 实盘净利 ${fmtMoney(item.realized_net_profit_yuan)} (${item.realized_order_count}单)</span>`;
  } else if (healthStatus === "stop_loss_warning") {
    liveHealthBadgeHtml = `<span class="tag tag-crimson mono">${esc(healthMeta.label)} · 已试${item.realized_attempt_count}次</span>`;
  } else if (healthStatus === "in_trial") {
    liveHealthBadgeHtml = `<span class="tag tag-cobalt mono">${esc(healthMeta.label)} · ${item.realized_attempt_count}次</span>`;
  }

  const cv = ensureClientCommercialValuation(item);
  const verdictMeta = VERDICT_BADGES[cv.strategic_verdict] || VERDICT_BADGES["精准小切口试单"];
  const isPivotWarning = cv.strategic_verdict === "需收缩换道转型";

  const platformsHtml = (item.target_platforms || [])
    .slice(0, 3)
    .map((p) => `<span class="platform-pill">${esc(p)}</span>`)
    .join("");

  return `
    <article class="opp-card" data-opp-fp="${esc(item.fingerprint)}">
      <div class="badge-row">
        <div class="badge-group">
          <span class="tag ${stageMeta.cls}">${esc(stageMeta.label)}</span>
          <span class="tag ${tierClass} mono">Tier ${esc(item.value_tier)} · 价值分 ${item.composite_value_score}</span>
          <span class="tag ${verdictMeta.cls} mono">CVI ${cv.cvi_score} · ${esc(cv.strategic_verdict)}</span>
          <span class="tag tag-neutral">${esc(item.track_name)}</span>
          ${liveHealthBadgeHtml}
          ${
            (item.report_occurrences || 1) > 1
              ? `<span class="tag tag-cobalt mono" title="多期研报技术信号印证或同源方案自动归并">跨期印证 ${item.report_occurrences} 次</span>`
              : ""
          }
        </div>
        <button
          type="button"
          class="bookmark-btn ${item.bookmarked ? "saved" : ""}"
          data-bookmark-fp="${esc(item.fingerprint)}"
          aria-label="收藏该机会"
        >
          <span>${item.bookmarked ? "★ 已收藏" : "☆ 收藏"}</span>
        </button>
      </div>

      <h3 class="card-title">${esc(item.title)}</h3>
      <p class="card-body-text">${esc(item.tagline)}</p>

      <div class="opp-wedge-banner ${isPivotWarning ? "pivot-warning" : ""}">
        <strong>${isPivotWarning ? "⚠ 红海换道建议：" : "🎯 黄金抢滩垂域："}</strong>${esc(cv.winning_vertical_wedge)}
      </div>

      ${proofBarHtml}

      <div class="opp-metrics-grid">
        <div class="opp-metric-cell">
          <span class="opp-metric-label">预估月收益</span>
          <span class="opp-metric-val highlight">${esc(item.expected_monthly_revenue)}</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">ODI刚需 / 付费WTP</span>
          <span class="opp-metric-val mono">ODI ${cv.odi_opportunity_score}/20 · WTP ${cv.wtp_score}</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">回本周期 / 难度</span>
          <span class="opp-metric-val">${esc(item.payback_period)} · ${item.difficulty_score}/10</span>
        </div>
      </div>

      <div class="opp-card-footer">
        <div class="platform-pills">${platformsHtml}</div>
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;">
          <button type="button" class="btn btn-secondary btn-sm" data-debug-fp="${esc(item.fingerprint)}">
            沙箱调试
          </button>
          <button type="button" class="btn btn-emerald btn-sm" data-studio-fp="${esc(item.fingerprint)}">
            投产包 / 记账
          </button>
        </div>
      </div>
    </article>
  `;
}

function renderFallbackReportOppHtml(opp) {
  return renderMarketplaceCardHtml({
    ...opp,
    stage: "L0_CANDIDATE",
    value_tier: "B",
    theoretical_roi_score: opp.roi_score,
    composite_value_score: Math.min(77, opp.roi_score),
    latest_experiment: null,
  });
}

function renderInsightsTab() {
  const rep = state.report;
  if (!rep) return;
  let list = [...(rep.tech_insights || [])];
  if (state.selectedLayer !== "ALL") list = list.filter((i) => i.layer === state.selectedLayer);
  if (state.selectedGrade !== "ALL") list = list.filter((i) => i.grade === state.selectedGrade);

  const container = document.getElementById("insights-list-container");
  if (!list.length) {
    container.innerHTML = `<div class="editorial-card" style="text-align:center;color:var(--ink-muted);">当前筛选条件下暂无对应技术洞察。</div>`;
    return;
  }
  container.innerHTML = list.map(renderInsightCardHtml).join("");
}

function renderMarketplaceTab() {
  const items = state.marketplace.items || [];
  const counts = state.marketplace.funnel_counts || {};

  document.getElementById("count-stage-all").textContent = items.length;
  document.getElementById("count-stage-l0").textContent = counts.L0_CANDIDATE || 0;
  document.getElementById("count-stage-l1").textContent = counts.L1_SANDBOX || 0;
  document.getElementById("count-stage-l2").textContent = counts.L2_FEASIBLE || 0;
  document.getElementById("count-stage-l3").textContent = counts.L3_HIGH_VALUE || 0;
  document.getElementById("count-stage-out").textContent = counts.FALSIFIED || 0;

  let list = [...items];
  if (state.selectedStage !== "ALL") {
    list = list.filter((i) => i.stage === state.selectedStage);
  }
  if (state.selectedTier === "BOOKMARKED") {
    list = list.filter((i) => i.bookmarked);
  } else if (state.selectedTier !== "ALL") {
    list = list.filter((i) => i.value_tier === state.selectedTier);
  }
  if (state.selectedTrack !== "ALL") {
    list = list.filter((i) => i.track === state.selectedTrack);
  }
  if (state.oppSearch.trim()) {
    const q = state.oppSearch.trim().toLowerCase();
    list = list.filter((o) => {
      const cv = ensureClientCommercialValuation(o);
      return (
        o.title.toLowerCase().includes(q) ||
        o.tagline.toLowerCase().includes(q) ||
        (cv.winning_vertical_wedge || "").toLowerCase().includes(q) ||
        (cv.strategic_verdict || "").toLowerCase().includes(q) ||
        (o.target_platforms || []).some((p) => p.toLowerCase().includes(q))
      );
    });
  }

  const container = document.getElementById("opportunities-list-container");
  if (!list.length) {
    container.innerHTML = `<div class="editorial-card" style="text-align:center;color:var(--ink-muted);">当前阶段或筛选条件下暂无机会条目。</div>`;
    return;
  }
  container.innerHTML = list.map(renderMarketplaceCardHtml).join("");
}

/* ==========================================================================
   TAB 4: Interactive Experiment & Debug Sandbox Workbench
   ========================================================================== */

function renderSandboxTab() {
  const items = state.marketplace.items || [];
  const sel = document.getElementById("select-sandbox-opp");
  if (!items.length) {
    sel.innerHTML = `<option value="">暂无可调试机会</option>`;
    return;
  }

  if (!state.sandboxSelectedFp || !items.some((i) => i.fingerprint === state.sandboxSelectedFp)) {
    state.sandboxSelectedFp = items[0].fingerprint;
  }

  sel.innerHTML = items
    .map((it) => {
      const stLabel = (STAGE_BADGES[it.stage] || STAGE_BADGES.L0_CANDIDATE).label;
      return `<option value="${esc(it.fingerprint)}" ${it.fingerprint === state.sandboxSelectedFp ? "selected" : ""}>[${esc(stLabel)}] ${esc(it.title)}</option>`;
    })
    .join("");

  const currentItem = items.find((i) => i.fingerprint === state.sandboxSelectedFp);
  if (!currentItem) return;

  const preset = state.sandboxPresets[currentItem.track] || { probe_name: "通用商业可行性压测探针", fields: [] };
  document.getElementById("sandbox-probe-name").textContent = `探针：${preset.probe_name}`;

  const hintParams = currentItem.sandbox_params_hint || {};
  const existingParams = currentItem.latest_experiment?.params || hintParams;
  document.getElementById("sandbox-params-container").innerHTML = (preset.fields || [])
    .map((field) => {
      const baseDefault = hintParams[field.key] !== undefined ? hintParams[field.key] : field.default;
      const val = existingParams[field.key] !== undefined ? existingParams[field.key] : baseDefault;
      return `
        <div>
          <label class="field-label" for="sb-param-${esc(field.key)}">${esc(field.label)}</label>
          <input
            type="${field.type === "number" ? "number" : "text"}"
            step="any"
            id="sb-param-${esc(field.key)}"
            data-param-key="${esc(field.key)}"
            data-param-type="${esc(field.type)}"
            data-param-default="${esc(baseDefault)}"
            class="input-control ${field.type === "number" ? "mono" : ""}"
            value="${esc(val)}"
          />
        </div>
      `;
    })
    .join("");

  if (currentItem.latest_experiment) {
    renderSandboxExperimentResult(currentItem, currentItem.latest_experiment);
  } else {
    document.getElementById("sandbox-result-container").innerHTML = `
      <div class="editorial-card" style="padding:28px 20px;text-align:center;color:var(--ink-secondary);">
        <div style="font-weight:700;font-size:15px;margin-bottom:6px;">该候选机会尚未执行过沙箱实验</div>
        <div style="font-size:13.5px;color:var(--ink-muted);">调整左侧业务/成本参数后点击「运行沙箱实验探针」，验证真实交付样稿与单笔毛利账本。</div>
      </div>
    `;
  }
}

function collectSandboxParams() {
  const params = {};
  document.querySelectorAll("#sandbox-params-container [data-param-key]").forEach((input) => {
    const key = input.dataset.paramKey;
    const type = input.dataset.paramType;
    params[key] = type === "number" ? Number(input.value) : input.value;
  });
  return params;
}

function fillStressFailureParams() {
  const items = state.marketplace.items || [];
  const item = items.find((i) => i.fingerprint === state.sandboxSelectedFp);
  if (!item) return;

  const setVal = (key, val) => {
    const el = document.getElementById(`sb-param-${key}`);
    if (el) el.value = val;
  };

  if (item.track === "social_content_matrix") {
    setVal("draft_copy_override", "这套模板稳赚不赔，评论区加微信号 vx:8888 免费领！");
    setVal("product_price_yuan", 0.5);
  } else if (item.track === "auto_dev_delivery") {
    setVal("bounty_payout_usd", 15);
    setVal("estimated_agent_rounds", 30);
  } else if (item.track === "video_generation") {
    setVal("shot_count", 35);
    setVal("cost_per_shot_yuan", 0.9);
    setVal("expected_cps_orders", 0.4);
  } else if (item.track === "problem_diagnosis") {
    setVal("service_price_yuan", 15);
    setVal("api_audit_cost_yuan", 18);
  } else if (item.track === "qa_revenue_share") {
    setVal("draft_override", "总而言之，综上所述，不言而喻这款椅子非常好。");
  } else {
    setVal("paid_subscribers", 1);
    setVal("monthly_infra_yuan", 260);
  }
  showToast("已填入极端逆境/违规测试参数，点击「运行沙箱实验探针」观察拦截效果");
}

function resetDefaultSandboxParams() {
  document.querySelectorAll("#sandbox-params-container [data-param-key]").forEach((input) => {
    input.value = input.dataset.paramDefault;
  });
  showToast("已重置为推荐基线参数");
}

async function handleRunSandbox() {
  if (!state.sandboxSelectedFp) return;
  const btn = document.getElementById("btn-run-sandbox");
  btn.disabled = true;
  btn.textContent = "正在执行真机沙箱探针与毛利核算...";
  try {
    const params = collectSandboxParams();
    const res = await api.runSandboxProbe(state.sandboxSelectedFp, params, true);
    state.marketplace = await api.getMarketplace();
    renderAll();
    renderSandboxExperimentResult(res.opportunity, res.experiment);
    showToast(
      res.experiment.passed
        ? `实验通过 (可行性 ${res.experiment.feasibility_score}分)！已满足 L2 可实现库准入条件`
        : "沙箱实验未通过门禁，请查看右侧阻塞根因与调参建议"
    );
  } catch (err) {
    showToast(err.message || "沙箱执行异常");
  } finally {
    btn.disabled = false;
    btn.textContent = "▶ 运行沙箱实验探针（自动执行 Gate 1 判定）";
  }
}

function renderSandboxExperimentResult(item, exp) {
  const container = document.getElementById("sandbox-result-container");
  const ledger = exp.ledger;
  const stageBadge = STAGE_BADGES[item.stage] || STAGE_BADGES.L0_CANDIDATE;

  const bannerBg = exp.passed ? "var(--emerald-100)" : "var(--crimson-100)";
  const bannerColor = exp.passed ? "var(--emerald-700)" : "var(--crimson-700)";

  const assertionsHtml = (exp.assertions || [])
    .map(
      (a) => `
      <div class="assertion-row">
        <div>
          <div style="font-weight:700;">[${esc(a.code)}] ${esc(a.name)}</div>
          <div style="font-size:12px;color:var(--ink-muted);margin-top:2px;">期望标准：${esc(a.expected)}</div>
          <div style="font-size:12.5px;color:var(--ink-secondary);margin-top:2px;">实测结果：<strong>${esc(a.actual)}</strong></div>
        </div>
        <span class="tag ${a.passed ? "tag-emerald" : "tag-crimson"} mono" style="flex-shrink:0;">
          ${a.passed ? "PASS" : "FAIL"}
        </span>
      </div>`
    )
    .join("");

  const artifactView =
    exp.sample_artifact_type === "html_card"
      ? exp.sample_artifact_content
      : `<pre class="code-block-pre">${esc(exp.sample_artifact_content)}</pre>`;

  const logsHtml = (exp.debug_logs || []).map((l) => `<div>${esc(l)}</div>`).join("");

  container.innerHTML = `
    <div class="settings-panel" style="margin-bottom:14px;">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;padding:12px 14px;border-radius:var(--radius-md);background:${bannerBg};color:${bannerColor};margin-bottom:14px;">
        <div>
          <div style="font-size:15px;font-weight:800;">
            ${exp.passed ? "✓ 沙箱实测通过 (Gate 1 放行)" : "✕ 沙箱实测未通过 (Gate 1 拦截)"}
            · 可行性 ${exp.feasibility_score}/100
          </div>
          <div style="font-size:12.5px;margin-top:3px;">
            执行时间：${esc(exp.executed_at)} · 耗时 ${ledger.execution_latency_ms}ms · 当前阶段：<strong>${esc(stageBadge.label)}</strong>
          </div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          ${
            exp.passed && item.stage !== "L3_HIGH_VALUE"
              ? `<button type="button" class="btn btn-primary btn-sm" id="btn-sandbox-promote-l3">晋升 L3 高价值并生成 openSDD 规格书</button>`
              : ""
          }
          ${
            item.stage === "L3_HIGH_VALUE"
              ? `<button type="button" class="btn btn-primary btn-sm" id="btn-sandbox-view-sdd">查看 openSDD 立项规格书</button>`
              : ""
          }
          ${
            item.stage !== "FALSIFIED"
              ? `<button type="button" class="btn btn-secondary btn-sm" id="btn-sandbox-falsify">归入证伪淘汰库</button>`
              : ""
          }
        </div>
      </div>

      ${
        !exp.passed && exp.failure_root_cause
          ? `<div class="risk-box" style="margin-bottom:14px;">
               <div><strong>阻塞根因诊断：</strong>${esc(exp.failure_root_cause)}</div>
               <div style="margin-top:4px;"><strong>调参破局建议：</strong>${esc(exp.next_tuning_hint)}</div>
             </div>`
          : `<div class="breakthrough-callout" style="margin-bottom:14px;">
               <strong>实操调优建议：</strong>${esc(exp.next_tuning_hint)}
             </div>`
      }

      <h4 style="margin:0 0 8px;font-size:14px;">一、单笔实测经济账本 (${esc(ledger.unit_name)})</h4>
      <div class="ledger-metrics-grid">
        <div class="opp-metric-cell">
          <span class="opp-metric-label">单单元毛收入</span>
          <span class="opp-metric-val mono">¥${ledger.gross_revenue_yuan}</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">API 与算力成本</span>
          <span class="opp-metric-val mono">¥${ledger.api_compute_cost_yuan}</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">渠道抽佣/损耗</span>
          <span class="opp-metric-val mono">¥${ledger.platform_fee_yuan}</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">实测净利 (净毛利率)</span>
          <span class="opp-metric-val mono ${ledger.net_profit_yuan > 0 ? "highlight" : ""}">
            ¥${ledger.net_profit_yuan} (${ledger.net_margin_pct}%)
          </span>
        </div>
      </div>

      <h4 style="margin:0 0 8px;font-size:14px;">二、技术可行性与合规风控断言</h4>
      <div class="assertion-list" style="margin-bottom:16px;">${assertionsHtml}</div>

      <h4 style="margin:0 0 8px;font-size:14px;">三、真实生成交付物样稿预览 (${esc(exp.sample_artifact_title)})</h4>
      <div class="artifact-preview-frame" style="margin-bottom:16px;">${artifactView}</div>

      <h4 style="margin:0 0 8px;font-size:14px;">四、沙箱探针执行日志</h4>
      <div class="debug-log-box">${logsHtml}</div>
    </div>
  `;

  const promoteBtn = document.getElementById("btn-sandbox-promote-l3");
  if (promoteBtn) {
    promoteBtn.onclick = async () => {
      try {
        const res = await api.transitionMarketplaceStage(
          item.fingerprint,
          "L3_HIGH_VALUE",
          "沙箱实测指标优异，确认晋升 L3 高价值重点投入阶段并生成 openSDD 立项规格书"
        );
        state.marketplace = await api.getMarketplace();
        renderAll();
        openMarketplaceDrawer(res.opportunity);
        showToast("已晋升至 L3 高价值重点投入阶段，并生成 openSDD 规格书！");
      } catch (err) {
        showToast(err.message);
      }
    };
  }

  const viewSddBtn = document.getElementById("btn-sandbox-view-sdd");
  if (viewSddBtn) {
    viewSddBtn.onclick = () => openMarketplaceDrawer(item);
  }

  const falsifyBtn = document.getElementById("btn-sandbox-falsify");
  if (falsifyBtn) {
    falsifyBtn.onclick = async () => {
      const reason = exp.failure_root_cause || "经沙箱压测评估投入产出比不达预期，归入证伪淘汰库";
      try {
        await api.transitionMarketplaceStage(item.fingerprint, "FALSIFIED", reason);
        state.marketplace = await api.getMarketplace();
        renderAll();
        showToast("已归入证伪淘汰库，后续 Agent 2 将自动规避同类伪机会");
      } catch (err) {
        showToast(err.message);
      }
    };
  }
}

/* ==========================================================================
   FD-005 & FD-006: L3 Turnkey Execution Studio & Live Revenue Ledger Subpanel
   ========================================================================== */

let studioRenderToken = 0;

async function renderStudioSubpanel() {
  const allItems = (state.marketplace.items || []).filter((i) => i.stage !== "FALSIFIED");
  const sel = document.getElementById("select-studio-opp");
  if (!sel) return;

  if (!allItems.length) {
    sel.innerHTML = `<option value="">暂无可投产机会</option>`;
    return;
  }

  // Prioritize L3_HIGH_VALUE and L2_FEASIBLE opportunities
  const rank = { L3_HIGH_VALUE: 0, L2_FEASIBLE: 1, L1_SANDBOX: 2, L0_CANDIDATE: 3 };
  const sorted = [...allItems].sort(
    (a, b) => (rank[a.stage] ?? 9) - (rank[b.stage] ?? 9) || b.composite_value_score - a.composite_value_score
  );

  if (!state.studioSelectedFp || !sorted.some((i) => i.fingerprint === state.studioSelectedFp)) {
    state.studioSelectedFp = sorted[0].fingerprint;
  }

  sel.innerHTML = sorted
    .map((it) => {
      const stLabel = (STAGE_BADGES[it.stage] || STAGE_BADGES.L0_CANDIDATE).label;
      return `<option value="${esc(it.fingerprint)}" ${it.fingerprint === state.studioSelectedFp ? "selected" : ""}>[${esc(stLabel)}] ${esc(it.title)}</option>`;
    })
    .join("");

  const currentItem = sorted.find((i) => i.fingerprint === state.studioSelectedFp);
  if (!currentItem) return;

  renderStudioLedgerStatusBox(currentItem);
  renderStudioValuationPanel(currentItem);
  renderStudioBeachheadPanel(currentItem);
  renderStudioOmnichannelPanel(currentItem);
  renderStudioAcquisitionPanel(currentItem);
  renderStudioJourneyPanel(currentItem);

  const token = ++studioRenderToken;
  try {
    const [pkg, fpLedger] = await Promise.all([
      api.getStudioPackage(currentItem.fingerprint),
      api.getLedgerSummary(currentItem.fingerprint),
    ]);
    if (token !== studioRenderToken) return;
    state.currentStudioPkg = pkg;
    if (state.selectedStudioFileIdx >= (pkg.files || []).length) {
      state.selectedStudioFileIdx = 0;
    }
    renderStudioPackageDetails(pkg);
    renderStudioRecentLedgerEntries(fpLedger.recent_entries || []);
    await renderStudioFeedbackPanel(currentItem.fingerprint);
  } catch (err) {
    document.getElementById("studio-file-viewer").textContent = err.message || "加载投产包失败";
  }
}

async function renderStudioBeachheadPanel(item) {
  const panel = document.getElementById("studio-beachhead-panel");
  const container = document.getElementById("studio-beachhead-container");
  const badge = document.getElementById("studio-beachhead-updated-badge");
  if (!panel || !container || !item) return;

  const isScenario1 = item.fingerprint === "opp_0f180db43a15" || item.track === "micro_saas_arbitrage";
  panel.hidden = !isScenario1;
  if (!isScenario1) return;

  let patrol = state.beachheadPatrol;
  if (!patrol) {
    patrol = await api.getBeachheadPatrol().catch(() => null);
    state.beachheadPatrol = patrol;
  }
  const wedges = patrol?.wedges || {};
  const activeWedgeId = wedges[state.selectedBeachheadWedge] ? state.selectedBeachheadWedge : "med_gov_tender";
  state.selectedBeachheadWedge = activeWedgeId;
  const snap = wedges[activeWedgeId];

  if (badge) {
    badge.textContent = patrol?.generated_at ? `巡检于 ${patrol.generated_at.slice(5, 16)}` : "实时双切口巡检就绪";
  }

  if (!snap || !Array.isArray(snap.records) || !snap.records.length) {
    container.innerHTML = `<div style="font-size:12.5px;color:var(--ink-muted);">正在加载场景1双黄金切口实时情报快照...</div>`;
    return;
  }

  const isEcomWedge = activeWedgeId === "cross_border_ecom";
  const csvBtnLabel = isEcomWedge
    ? "📊 下载 18 列跨境总监级飞书/Excel 作战表 (.csv)"
    : "📊 下载 7 列政采飞书多维表导入 (.csv)";
  const csvDownloadName = isEcomWedge
    ? "feishu_warroom_18cols_cross_border_ecom.csv"
    : `feishu_bitable_7cols_${activeWedgeId}.csv`;

  const alertsHtml = snap.records
    .slice(0, 4)
    .map((r) => {
      const isP0 = String(r.priority || "").includes("P0");
      const ecomDeepHtml =
        isEcomWedge && r.sku_code
          ? `
            <div class="mono" style="font-size:11.3px;color:var(--cobalt-700);margin-bottom:3px;">
              <strong>SKU：</strong>${esc(r.sku_code)} ｜ <strong>流转：</strong>${esc(r.delta_status || "🆕 首次建档捕获")}
            </div>
            <div style="font-size:11.4px;color:#8A5300;background:#FFF8EB;border:1px solid #F3D9A4;border-radius:6px;padding:3px 7px;margin-bottom:4px;">
              🏷️ <strong>后台暗标：</strong>${esc(r.merchandising_tags || "主力在售池")}
            </div>
            ${
              r.ad_hijack_keywords
                ? `<div class="mono" style="font-size:11.1px;color:var(--ink-secondary);margin-bottom:4px;">🎯 截流词：${esc(r.ad_hijack_keywords)}</div>`
                : ""
            }
          `
          : "";
      return `
        <div class="beachhead-alert-card ${isP0 ? "p0" : ""}">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px;">
            <span class="tag ${isP0 ? "tag-crimson" : "tag-cobalt"} mono">${esc(r.priority)} · ${esc(r.signal_tag)}</span>
            <a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer" style="font-size:11.8px;font-weight:700;color:var(--emerald-700);">核验原链接 ↗</a>
          </div>
          <div style="font-size:13px;font-weight:700;line-height:1.42;color:var(--ink-primary);margin-bottom:3px;">${esc(r.title)}</div>
          <div style="font-size:11.8px;color:var(--ink-secondary);margin-bottom:4px;">
            <strong>主体/品牌：</strong>${esc(r.buyer_or_brand)} ｜ <strong>指标：</strong>${esc(r.region_or_price)}
          </div>
          ${ecomDeepHtml}
          <div style="font-size:11.8px;color:var(--emerald-700);font-weight:600;line-height:1.45;">
            ⚡ 行动与参考价防守：${esc(r.win_action)}
          </div>
        </div>
      `;
    })
    .join("");

  const patrolWfUrl = "https://github.com/my-ai-test/AI-opportunity/actions/workflows/feishu_beachhead_patrol.yml";
  const cadenceText =
    snap.patrol_cadence_policy ||
    (isEcomWedge
      ? "每 4 小时欧美 6 班状态差分巡检（美东/美西零点改价+晚高峰断货窗）｜ 大促 15min 战时高频档"
      : "每日早 07:47 + 午后 15:47 双班巡检 ｜ 贴合国内政采工作日挂网节律");

  container.innerHTML = `
    <div class="beachhead-wedge-tabs">
      <button
        type="button"
        class="beachhead-wedge-btn ${activeWedgeId === "med_gov_tender" ? "active" : ""}"
        data-bh-wedge="med_gov_tender"
      >
        🏥 主切口 1A：医疗器械/高校政采招投标雷达<br/>
        <span style="font-size:11.2px;font-weight:500;opacity:0.88;">每日早午2班 · ¥9.9试阅 → ¥699-¥1,980/年</span>
      </button>
      <button
        type="button"
        class="beachhead-wedge-btn ${activeWedgeId === "cross_border_ecom" ? "active" : ""}"
        data-bh-wedge="cross_border_ecom"
      >
        🌎 次切口 1B：跨境精品18维断货/清尾货/暗标雷达<br/>
        <span style="font-size:11.2px;font-weight:500;opacity:0.88;">每4h欧美6班差分+大促15min · ¥499-¥1,280/年</span>
      </button>
    </div>

    <div class="beachhead-wedge-meta">
      <div><strong>当前切口：</strong>${esc(snap.wedge_title)}</div>
      <div><strong>目标买单决策人：</strong>${esc(snap.target_buyer)}</div>
      <div><strong>科学巡检节律：</strong><span style="color:var(--cobalt-700);font-weight:700;">${esc(cadenceText)}</span></div>
      <div><strong>阶梯订阅锚点：</strong><span style="color:var(--emerald-700);font-weight:700;">${esc(snap.pricing_anchor)}</span>（共捕获 <strong>${snap.records.length}</strong> 条高信噪比异动）</div>
    </div>

    <div class="beachhead-alerts-list">${alertsHtml}</div>

    <div class="beachhead-kit-grid">
      <button type="button" class="btn btn-emerald btn-sm" id="btn-bh-run-sample">
        ⚡ 一键生成该切口 VIP 试阅样刊 &amp; 破冰信
      </button>
      <button type="button" class="btn btn-primary btn-sm" id="btn-bh-download-html">
        ⬇ 下载飞书多维表视觉样刊 (.html)
      </button>
      <button type="button" class="btn btn-secondary btn-sm" id="btn-bh-download-csv">
        ${csvBtnLabel}
      </button>
      <button type="button" class="btn btn-secondary btn-sm" id="btn-bh-copy-card">
        📋 复制飞书群富交互卡片 JSON
      </button>
      <button type="button" class="btn btn-secondary btn-sm" id="btn-bh-copy-idlefish">
        💬 复制闲鱼 ¥9.9 自动发货商品文案
      </button>
      <button type="button" class="btn btn-secondary btn-sm" id="btn-bh-copy-day5">
        🔥 复制第 5 天转包年升单逼单话术
      </button>
      <a
        href="${patrolWfUrl}"
        target="_blank"
        rel="noopener noreferrer"
        class="btn btn-secondary btn-sm"
        style="text-decoration:none;grid-column:1 / -1;"
      >
        ☁ 打开云端每 4 小时欧美卡点 / 早午双轨飞书状态差分巡检 Workflow ↗
      </a>
    </div>
  `;

  container.querySelectorAll("[data-bh-wedge]").forEach((btn) => {
    btn.onclick = () => {
      state.selectedBeachheadWedge = btn.dataset.bhWedge;
      renderStudioBeachheadPanel(item);
      renderStudioOmnichannelPanel(item);
      renderStudioAcquisitionPanel(item);
    };
  });

  const runSampleBtn = document.getElementById("btn-bh-run-sample");
  if (runSampleBtn) {
    runSampleBtn.onclick = () => {
      const inp = document.getElementById("studio-exec-input");
      if (inp) inp.value = snap.wedge_title;
      const runBtn = document.getElementById("btn-run-studio-exec");
      if (runBtn) runBtn.click();
    };
  }

  const dlHtmlBtn = document.getElementById("btn-bh-download-html");
  if (dlHtmlBtn) {
    dlHtmlBtn.onclick = () => {
      const blob = new Blob([snap.vip_sample_html || ""], { type: "text/html;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `feishu_vip_sample_${activeWedgeId}.html`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      showToast(`已下载客户可点开即看的飞书多维表视觉样刊 feishu_vip_sample_${activeWedgeId}.html`);
    };
  }

  const dlCsvBtn = document.getElementById("btn-bh-download-csv");
  if (dlCsvBtn) {
    dlCsvBtn.onclick = () => {
      const rawCsv = String(snap.bitable_csv || "").replace(/^\uFEFF/, "");
      const blob = new Blob(["\uFEFF" + rawCsv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = csvDownloadName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      showToast(
        isEcomWedge
          ? "已下载 18 列跨境总监级 CSV（含 UTF-8 BOM 防乱码，Excel 直开排序或飞书一键导入成表）！"
          : "已下载 7 列标准政采飞书多维表格 CSV，在飞书新建多维表选『导入CSV』即可10秒成表！"
      );
    };
  }

  const copyCardBtn = document.getElementById("btn-bh-copy-card");
  if (copyCardBtn) {
    copyCardBtn.onclick = async () => {
      await safeCopyText(JSON.stringify(snap.feishu_interactive_card || {}, null, 2));
      showToast("飞书订阅群富交互机器人卡片 JSON 已复制到剪贴板！");
    };
  }

  const copyIdleBtn = document.getElementById("btn-bh-copy-idlefish");
  if (copyIdleBtn) {
    copyIdleBtn.onclick = async () => {
      await safeCopyText(snap.idlefish_listing_copy || "");
      showToast("闲鱼 / 小红书店铺 ¥9.9 自动发货商品卡文案已复制，可直接上架收单！");
    };
  }

  const copyDay5Btn = document.getElementById("btn-bh-copy-day5");
  if (copyDay5Btn) {
    copyDay5Btn.onclick = async () => {
      await safeCopyText(snap.day5_renewal_pitch || "");
      showToast("试阅第 5 天转包年 ¥699-¥1,980 逼单战报话术已复制！");
    };
  }
}

function downloadTextBlob(content, filename, mimeType = "text/plain;charset=utf-8") {
  const blob = new Blob([content || ""], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function exportSvgStringAsPng(svgText, width, height, filename) {
  return new Promise((resolve) => {
    if (!svgText) {
      showToast("当前未找到可导出的视觉 SVG 数据");
      resolve(false);
      return;
    }
    const svgBlob = new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
    const svgUrl = URL.createObjectURL(svgBlob);
    const img = new Image();
    img.onload = () => {
      try {
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#FFFFFF";
        ctx.fillRect(0, 0, width, height);
        ctx.drawImage(img, 0, 0, width, height);
        canvas.toBlob(
          (pngBlob) => {
            URL.revokeObjectURL(svgUrl);
            if (!pngBlob) {
              downloadTextBlob(svgText, filename.replace(/\.png$/i, ".svg"), "image/svg+xml;charset=utf-8");
              showToast(`已导出矢量原图 ${filename.replace(/\.png$/i, ".svg")}`);
              resolve(true);
              return;
            }
            const pngUrl = URL.createObjectURL(pngBlob);
            const a = document.createElement("a");
            a.href = pngUrl;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(pngUrl), 1800);
            showToast(`✅ 已导出 ${width}×${height} 高清实盘图 ${filename}`);
            resolve(true);
          },
          "image/png",
          0.96
        );
      } catch {
        URL.revokeObjectURL(svgUrl);
        downloadTextBlob(svgText, filename.replace(/\.png$/i, ".svg"), "image/svg+xml;charset=utf-8");
        showToast(`已导出矢量原图 ${filename.replace(/\.png$/i, ".svg")}`);
        resolve(true);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(svgUrl);
      downloadTextBlob(svgText, filename.replace(/\.png$/i, ".svg"), "image/svg+xml;charset=utf-8");
      showToast(`已导出矢量原图 ${filename.replace(/\.png$/i, ".svg")}`);
      resolve(true);
    };
    img.src = svgUrl;
  });
}

async function renderStudioOmnichannelPanel(item) {
  const panel = document.getElementById("studio-omnichannel-panel");
  const container = document.getElementById("studio-omnichannel-container");
  const badge = document.getElementById("studio-omnichannel-badge");
  if (!panel || !container || !item) return;

  const isScenario1 = item.fingerprint === "opp_0f180db43a15" || item.track === "micro_saas_arbitrage";
  panel.hidden = !isScenario1;
  if (!isScenario1) return;

  let report = state.omnichannelReport;
  if (!report || !report.wedges || !Object.keys(report.wedges).length) {
    report = await api.getOmnichannelPackages().catch(() => null);
    if (report) state.omnichannelReport = report;
  }
  const wedges = report?.wedges || {};
  const activeWedgeId = wedges[state.selectedBeachheadWedge] ? state.selectedBeachheadWedge : "med_gov_tender";
  const bundle = wedges[activeWedgeId];

  if (badge) {
    badge.textContent = activeWedgeId === "cross_border_ecom" ? "1B 跨境三端联动" : "1A 政采三端联动";
  }

  if (!bundle) {
    container.innerHTML = `<div style="font-size:12.5px;color:var(--ink-muted);">正在加载飞书 × 闲鱼 × 小红书全渠道分发包...</div>`;
    return;
  }

  const activeTab = ["feishu", "idlefish", "xiaohongshu"].includes(state.selectedOmniPlatform)
    ? state.selectedOmniPlatform
    : "feishu";
  state.selectedOmniPlatform = activeTab;

  const reg = report?.source_registry || {};
  const customDomains = reg.custom_cross_border_domains || [];
  const customKeywords = reg.custom_med_tender_keywords || [];
  const mutedTerms = reg.muted_skus_or_terms || [];

  let bodyHtml = "";

  if (activeTab === "feishu") {
    const fs = bundle.feishu || {};
    const permPolicy = fs.anti_copy_permission_policy || {};
    const docUrl = fs.living_docx_url || "https://feishu.cn/docx/pending_provision";
    const simPlaceholder =
      activeWedgeId === "cross_border_ecom"
        ? "输入跨境独立站域名（如 us.anker.com）或需屏蔽 SKU"
        : "输入政采省市/科室词（如 浙江 三甲 彩超）或屏蔽词";

    bodyHtml = `
      <div class="omni-section-box">
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px;">
          <span class="tag tag-cobalt mono">模式A Cloudflare Worker &lt;150ms</span>
          <span class="tag tag-emerald mono">模式B lark-oapi WS长连接 零公网IP</span>
          <span class="tag tag-amber mono">防白嫖锁 ${esc(permPolicy.copy_entity || "only_full_access")}</span>
        </div>
        <div style="font-size:12.2px;color:var(--ink-secondary);line-height:1.55;">
          <div><strong>📄 飞书在线活文档永久链接：</strong><span class="mono" style="color:var(--cobalt-700);">${esc(docUrl)}</span></div>
          <div><strong>🔄 原地热更新协议：</strong>每班差分巡检自动执行 <code>children/batch_delete</code> 清空旧块 → <code>blocks/convert</code> + <code>descendant</code> 注入最新异动，买方点开同一链接永远是最新战报。</div>
          <div style="margin-top:4px;">
            <strong>📡 当前动态源注册表：</strong>
            跨境加源 <strong>${customDomains.length}</strong> 个${customDomains.length ? ` (${esc(customDomains.join(", "))})` : ""} ｜
            政采加词 <strong>${customKeywords.length}</strong> 个${customKeywords.length ? ` (${esc(customKeywords.join(", "))})` : ""} ｜
            已屏蔽噪音 <strong>${mutedTerms.length}</strong> 项${mutedTerms.length ? ` (${esc(mutedTerms.join(", "))})` : ""}
          </div>
        </div>
      </div>

      <div class="omni-section-box">
        <div style="font-size:12.4px;font-weight:700;margin-bottom:6px;">⚡ 飞书群 @机器人 / 卡片按钮 双向交互沙盒联调</div>
        <div class="form-grid" style="gap:8px;">
          <input
            type="text"
            id="input-feishu-sim-target"
            class="input-control"
            placeholder="${esc(simPlaceholder)}"
            value="${activeWedgeId === "cross_border_ecom" ? "us.anker.com" : "广东省三甲医院内窥镜"}"
          />
          <div class="beachhead-kit-grid">
            <button type="button" class="btn btn-emerald btn-sm" id="btn-feishu-sim-add">
              ➕ 模拟飞书群 @机器人 自助加源
            </button>
            <button type="button" class="btn btn-secondary btn-sm" id="btn-feishu-sim-mute">
              🛡️ 模拟飞书卡片点选「误报屏蔽」
            </button>
          </div>
        </div>
      </div>

      <div class="beachhead-kit-grid">
        <button type="button" class="btn btn-primary btn-sm" id="btn-dl-cf-worker">
          ⬇ 下载模式 A Cloudflare Worker 边缘回调网关 (.js)
        </button>
        <button type="button" class="btn btn-primary btn-sm" id="btn-dl-ws-bot">
          ⬇ 下载模式 B 飞书官方 WS 长连接守护脚本 (.py)
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-copy-feishu-v2-card" style="grid-column:1 / -1;">
          📋 复制带「👍高价值 / ⚠️屏蔽该SKU / 🚀立即巡检」双向回调按钮的飞书卡片 JSON
        </button>
      </div>
    `;
  } else if (activeTab === "idlefish") {
    const idf = bundle.idlefish || {};
    const priceYuan = ((Number(idf.price_fen) || 990) / 100).toFixed(2);
    const origYuan = ((Number(idf.original_price_fen) || 6990) / 100).toFixed(2);
    const removedCount = (idf.removed_violation_terms || []).length;

    bodyHtml = `
      <div class="omni-section-box">
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px;">
          <span class="tag tag-emerald mono">Stage A 零成本 1:1 实盘图 + 秒发话术</span>
          <span class="tag tag-cobalt mono">Stage B 闲管家 Goofish OpenAPI 已就绪</span>
          <span class="tag tag-neutral mono">违禁导流词净化通过 (拦截 ${removedCount} 处)</span>
        </div>
        <div style="font-size:12.2px;color:var(--ink-secondary);line-height:1.5;">
          <div><strong>🏷️ 净化后高搜索权重标题：</strong><span style="color:var(--ink-primary);font-weight:700;">${esc(idf.sanitized_title)}</span></div>
          <div><strong>💰 阶梯引流价：</strong><strong style="color:var(--emerald-700);">¥${priceYuan}</strong> <span style="text-decoration:line-through;opacity:0.75;">¥${origYuan}</span>（拍下 3 秒自动发飞书活文档试阅口令 + 自动记入实盘账本）</div>
        </div>
      </div>

      <div class="omni-svg-preview-wrap" id="omni-idlefish-svg-box">
        ${idf.cover_svg_1080 || ""}
      </div>

      <div class="omni-section-box" style="font-size:11.8px;color:var(--ink-secondary);line-height:1.5;">
        <strong>📦 拍下 3 秒自动发货卡密预览：</strong>
        <div style="margin-top:4px;white-space:pre-wrap;">${esc(idf.auto_delivery_card_msg || "")}</div>
      </div>

      <div class="beachhead-kit-grid">
        <button type="button" class="btn btn-emerald btn-sm" id="btn-dl-idlefish-png">
          🖼 Stage A 导出 1080×1080 今日实盘首图 (.png)
        </button>
        <button type="button" class="btn btn-primary btn-sm" id="btn-copy-idlefish-clean">
          📋 Stage A 复制违禁词净化版标题 + 商品正文
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-copy-idlefish-autoship">
          ⚡ Stage A 复制拍下 3 秒自动发卡话术（含飞书活文档）
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-copy-goofish-json">
          🔧 Stage B 复制闲管家 OpenAPI 自动上架与日更负载
        </button>
      </div>
    `;
  } else {
    const xhs = bundle.xiaohongshu || {};
    const cards = Array.isArray(xhs.cards_3x4_svgs) ? xhs.cards_3x4_svgs : [];
    const safeIdx = cards.length ? Math.min(Math.max(0, state.selectedXhsCardIdx), cards.length - 1) : 0;
    state.selectedXhsCardIdx = safeIdx;
    const pillsHtml = cards
      .map(
        (_, idx) => `
          <button
            type="button"
            class="omni-card-idx-btn ${idx === safeIdx ? "active" : ""}"
            data-xhs-card-idx="${idx}"
          >0${idx + 1}/0${cards.length}</button>
        `
      )
      .join("");

    bodyHtml = `
      <div class="omni-section-box">
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px;">
          <span class="tag tag-amber mono">未开千帆店 · 官方群聊零限流冷启动</span>
          <span class="tag tag-emerald mono">${xhs.anti_ban_passed ? "ANTI_BAN_GUARD 0违禁词通过" : "待复核违禁词"}</span>
          <span class="tag tag-cobalt mono">L1真机唤起 + L2住宅CDP草稿</span>
        </div>
        <div style="font-size:12.2px;color:var(--ink-secondary);line-height:1.5;">
          <div><strong>📕 爆款标题（≤20字）：</strong><span style="color:var(--ink-primary);font-weight:700;">${esc(xhs.note_title)}</span></div>
          <div><strong>🛡️ 未开店防判私域导流钩子：</strong><span style="color:var(--emerald-700);font-weight:600;">${esc(xhs.unopened_shop_safe_cta)}</span></div>
        </div>
      </div>

      ${pillsHtml ? `<div class="omni-card-idx-pills">${pillsHtml}</div>` : ""}
      <div class="omni-svg-preview-wrap" id="omni-xhs-svg-box">
        ${cards[safeIdx] || ""}
      </div>

      <div class="omni-section-box" style="font-size:11.8px;color:var(--ink-secondary);line-height:1.5;">
        <div style="white-space:pre-wrap;">${esc(xhs.note_body || "")}</div>
        <div class="mono" style="margin-top:6px;color:var(--cobalt-700);font-weight:600;">
          ${esc((xhs.hashtags || []).join(" "))}
        </div>
      </div>

      <div class="beachhead-kit-grid">
        <button type="button" class="btn btn-emerald btn-sm" id="btn-xhs-l1-png">
          🖼 L1 导出当前 1080×1440 (3:4) 高清套卡 (.png)
        </button>
        <button type="button" class="btn btn-primary btn-sm" id="btn-xhs-l1-copy-wake">
          📕 L1 一键复制净版种草文案 &amp; 5秒唤起小红书
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-xhs-l2-dl-py">
          💻 L2 下载本机住宅 IP Chrome CDP 草稿投递脚本 (.py)
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-xhs-copy-ark">
          🏪 预置千帆开店：复制官方 Ark SPU 双规格上架负载
        </button>
      </div>
    `;
  }

  container.innerHTML = `
    <div class="omni-platform-tabs">
      <button type="button" class="omni-tab-btn ${activeTab === "feishu" ? "active" : ""}" data-omni-tab="feishu">
        📘 飞书交互 &amp; 活文档
      </button>
      <button type="button" class="omni-tab-btn ${activeTab === "idlefish" ? "active" : ""}" data-omni-tab="idlefish">
        🐟 闲鱼双模 &amp; 1:1首图
      </button>
      <button type="button" class="omni-tab-btn ${activeTab === "xiaohongshu" ? "active" : ""}" data-omni-tab="xiaohongshu">
        📕 小红书 L1唤起 &amp; L2脚本
      </button>
    </div>
    ${bodyHtml}
  `;

  container.querySelectorAll("[data-omni-tab]").forEach((btn) => {
    btn.onclick = () => {
      state.selectedOmniPlatform = btn.dataset.omniTab;
      renderStudioOmnichannelPanel(item);
    };
  });

  container.querySelectorAll("[data-xhs-card-idx]").forEach((btn) => {
    btn.onclick = () => {
      state.selectedXhsCardIdx = Number(btn.dataset.xhsCardIdx || 0);
      renderStudioOmnichannelPanel(item);
    };
  });

  // Feishu tab handlers
  const simAddBtn = document.getElementById("btn-feishu-sim-add");
  if (simAddBtn) {
    simAddBtn.onclick = async () => {
      const val = (document.getElementById("input-feishu-sim-target")?.value || "").trim();
      if (!val) {
        showToast("请先输入要追加的竞品域名或政采监控词");
        return;
      }
      try {
        const res = await api.simulateFeishuCallback({
          cmd: "add_source",
          target: val,
          wedge_id: activeWedgeId,
        });
        state.omnichannelReport = await api.getOmnichannelPackages();
        showToast(res?.toast?.content || `已追加监控源：${val}`);
        renderStudioOmnichannelPanel(item);
      } catch (err) {
        showToast(err.message || "飞书双向交互模拟失败");
      }
    };
  }

  const simMuteBtn = document.getElementById("btn-feishu-sim-mute");
  if (simMuteBtn) {
    simMuteBtn.onclick = async () => {
      const val = (document.getElementById("input-feishu-sim-target")?.value || "").trim();
      if (!val) {
        showToast("请先输入要屏蔽的噪音 SKU 或词条");
        return;
      }
      try {
        const res = await api.simulateFeishuCallback({
          cmd: "mute_item",
          target: val,
          wedge_id: activeWedgeId,
        });
        state.omnichannelReport = await api.getOmnichannelPackages();
        showToast(res?.toast?.content || `已屏蔽噪音项：${val}`);
        renderStudioOmnichannelPanel(item);
      } catch (err) {
        showToast(err.message || "飞书屏蔽回调模拟失败");
      }
    };
  }

  const dlWorkerBtn = document.getElementById("btn-dl-cf-worker");
  if (dlWorkerBtn) {
    dlWorkerBtn.onclick = () => {
      downloadTextBlob(
        bundle.feishu?.cloudflare_worker_js || "",
        "feishu_cf_worker_gateway.js",
        "application/javascript;charset=utf-8"
      );
      showToast("已下载模式 A Cloudflare Worker 飞书毫秒级回调网关 feishu_cf_worker_gateway.js");
    };
  }

  const dlWsBotBtn = document.getElementById("btn-dl-ws-bot");
  if (dlWsBotBtn) {
    dlWsBotBtn.onclick = () => {
      downloadTextBlob(
        bundle.feishu?.ws_longconn_python_script || "",
        "feishu_ws_longconn_bot.py",
        "text/x-python;charset=utf-8"
      );
      showToast("已下载模式 B 飞书官方 lark-oapi WS 长连接零公网 IP 守护脚本 feishu_ws_longconn_bot.py");
    };
  }

  const copyV2CardBtn = document.getElementById("btn-copy-feishu-v2-card");
  if (copyV2CardBtn) {
    copyV2CardBtn.onclick = async () => {
      await safeCopyText(JSON.stringify(bundle.feishu?.interactive_card_v2 || {}, null, 2));
      showToast("带双向交互回调按钮的飞书富交互卡片 JSON 已复制！");
    };
  }

  // IdleFish tab handlers
  const dlIdlePngBtn = document.getElementById("btn-dl-idlefish-png");
  if (dlIdlePngBtn) {
    dlIdlePngBtn.onclick = async () => {
      await exportSvgStringAsPng(
        bundle.idlefish?.cover_svg_1080 || "",
        1080,
        1080,
        `idlefish_cover_1080_${activeWedgeId}.png`
      );
    };
  }

  const copyIdleCleanBtn = document.getElementById("btn-copy-idlefish-clean");
  if (copyIdleCleanBtn) {
    copyIdleCleanBtn.onclick = async () => {
      const fullCopy = `${bundle.idlefish?.sanitized_title || ""}\n\n${bundle.idlefish?.sanitized_body || ""}`;
      await safeCopyText(fullCopy.trim());
      showToast("闲鱼违禁导流词净化版标题 + 商品正文已复制，可零违规直接发布！");
    };
  }

  const copyIdleShipBtn = document.getElementById("btn-copy-idlefish-autoship");
  if (copyIdleShipBtn) {
    copyIdleShipBtn.onclick = async () => {
      await safeCopyText(bundle.idlefish?.auto_delivery_card_msg || "");
      showToast("闲鱼拍下 3 秒自动发卡话术（内嵌飞书防复制活文档链接）已复制！");
    };
  }

  const copyGoofishBtn = document.getElementById("btn-copy-goofish-json");
  if (copyGoofishBtn) {
    copyGoofishBtn.onclick = async () => {
      const payload = {
        create_and_publish: bundle.idlefish?.goofish_create_payload || {},
        daily_live_case_edit: bundle.idlefish?.goofish_daily_edit_payload || {},
      };
      await safeCopyText(JSON.stringify(payload, null, 2));
      showToast("Stage B 闲管家 Goofish OpenAPI 自动上架与日更负载 JSON 已复制！");
    };
  }

  // Xiaohongshu tab handlers
  const dlXhsPngBtn = document.getElementById("btn-xhs-l1-png");
  if (dlXhsPngBtn) {
    dlXhsPngBtn.onclick = async () => {
      const cards = bundle.xiaohongshu?.cards_3x4_svgs || [];
      const idx = Math.min(Math.max(0, state.selectedXhsCardIdx), Math.max(0, cards.length - 1));
      await exportSvgStringAsPng(
        cards[idx] || "",
        1080,
        1440,
        `xhs_3x4_card_${activeWedgeId}_0${idx + 1}.png`
      );
    };
  }

  const wakeXhsBtn = document.getElementById("btn-xhs-l1-copy-wake");
  if (wakeXhsBtn) {
    wakeXhsBtn.onclick = async () => {
      const xhs = bundle.xiaohongshu || {};
      const fullNote = `${xhs.note_title || ""}\n\n${xhs.note_body || ""}\n\n${xhs.unopened_shop_safe_cta || ""}\n\n${(xhs.hashtags || []).join(" ")}`;
      await safeCopyText(fullNote.trim());
      showToast("净版种草标题+正文+官方群钩子已复制！手机端可点击或粘贴至小红书 App 5秒发布");
      if (/iphone|ipad|ipod|android/i.test(navigator.userAgent || "")) {
        window.location.href = xhs.l1_wakeup_deeplink || "xhsdiscover://post";
      }
    };
  }

  const dlXhsCdpBtn = document.getElementById("btn-xhs-l2-dl-py");
  if (dlXhsCdpBtn) {
    dlXhsCdpBtn.onclick = () => {
      downloadTextBlob(
        bundle.xiaohongshu?.l2_cdp_drafter_py || "",
        `xhs_creator_cdp_drafter_${activeWedgeId}.py`,
        "text/x-python;charset=utf-8"
      );
      showToast("已下载 L2 本机住宅 IP Chrome CDP 草稿箱自动投递脚本（自带云机房熔断与每日≤2篇限流保护）！");
    };
  }

  const copyArkBtn = document.getElementById("btn-xhs-copy-ark");
  if (copyArkBtn) {
    copyArkBtn.onclick = async () => {
      await safeCopyText(JSON.stringify(bundle.xiaohongshu?.ark_spu_create_payload || {}, null, 2));
      showToast("预置小红书千帆个人店 Ark OpenAPI 双规格 SPU 上架负载已复制（开店配置密钥后即自动激活）！");
    };
  }
}

async function renderStudioAcquisitionPanel(item) {
  const panel = document.getElementById("studio-acquisition-panel");
  const container = document.getElementById("studio-acquisition-container");
  const badge = document.getElementById("studio-acquisition-badge");
  if (!panel || !container) return;

  if (!item || item.fingerprint !== "opp_0f180db43a15") {
    panel.hidden = true;
    return;
  }

  panel.hidden = false;
  let kit = state.acquisitionKit;
  if (!kit) {
    kit = await api.getAcquisitionKit().catch(() => null);
    state.acquisitionKit = kit;
  }
  const activeWedgeId = state.selectedBeachheadWedge || "med_gov_tender";
  const playbook = kit?.wedges?.[activeWedgeId];
  if (!playbook) {
    container.innerHTML = `<div class="risk-box">正在加载目标买单人群鱼塘画像与搜索截流矩阵...</div>`;
    return;
  }

  const personas = playbook.personas || [];
  const skus = playbook.seo_sku_matrix || [];
  const posts = playbook.community_posts || [];
  const snipers = playbook.outbound_snipers || [];
  const days = playbook.seven_day_calendar || [];
  const funnel = playbook.funnel_projection || {};
  const urls = playbook.buyer_landing_urls || {};
  const tab = state.selectedAcqTab || "personas";

  if (badge) {
    badge.textContent = `${activeWedgeId === "cross_border_ecom" ? "1B 跨境卖家鱼塘" : "1A 医械代理鱼塘"} · ${skus.length}套SEO卡`;
  }

  const localPreviewUrl = `./buyer.html?wedge=${encodeURIComponent(activeWedgeId)}&utm_source=wearesellers`;

  let tabContentHtml = "";
  if (tab === "personas") {
    tabContentHtml = `
      ${personas
        .map(
          (p) => `
        <div class="acq-card-box">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px;margin-bottom:6px;">
            <span class="tag tag-emerald">${esc(p.priority_badge)}</span>
            <span class="mono" style="font-size:11px;color:var(--ink-muted);">${esc(p.company_scale_and_region)}</span>
          </div>
          <div style="font-size:13.8px;font-weight:800;margin-bottom:6px;">${esc(p.role_title)}</div>
          <div style="font-size:12.4px;color:var(--ink-secondary);line-height:1.55;margin-bottom:8px;">
            <strong>🩸 付费流血痛点：</strong>${esc(p.bleeding_pain_trigger)}
          </div>
          <div style="font-size:12px;background:#FFF6F5;border:1px solid #F3D1CE;border-radius:8px;padding:7px 9px;margin-bottom:6px;">
            <div style="color:var(--crimson-700);margin-bottom:3px;"><strong>❌ 严禁使用的供给侧错位词：</strong>${esc(p.wrong_tech_keyword)}</div>
            <div style="color:var(--emerald-700);"><strong>✅ 买家真实搜索词：</strong>${(p.real_buyer_search_keywords || []).map((k) => `<code>${esc(k)}</code>`).join(" ")}</div>
          </div>
          <div style="font-size:12px;color:var(--ink-secondary);margin-bottom:4px;">
            <strong>🎣 高密度聚集鱼塘：</strong>${esc((p.fishpond_channels || []).join(" ｜ "))}
          </div>
          <div style="font-size:12px;color:var(--cobalt-700);font-weight:700;">
            💰 决策与付费锚点：${esc(p.wtp_anchor_and_cycle)}
          </div>
        </div>
      `
        )
        .join("")}
      <div class="acq-card-box" style="border-color:#C6E3D4;background:#F5FBF8;">
        <div style="font-size:12.5px;font-weight:800;color:var(--emerald-700);margin-bottom:5px;">📈 首月零广告费冷启动转化漏斗测算</div>
        <ul style="margin:0;padding-left:17px;font-size:12px;color:var(--ink-secondary);line-height:1.58;">
          ${Object.values(funnel)
            .map((line) => `<li>${esc(line)}</li>`)
            .join("")}
        </ul>
      </div>
    `;
  } else if (tab === "seo_skus") {
    tabContentHtml = skus
      .map(
        (s, idx) => `
      <div class="acq-card-box">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px;margin-bottom:5px;">
          <strong style="font-size:12.6px;color:var(--emerald-700);">${esc(s.sku_angle)}</strong>
          <span class="tag tag-neutral mono">零违禁词 · ${esc(String((s.sanitized_title || "").length))}/30字</span>
        </div>
        <div style="font-size:11.6px;color:var(--ink-muted);margin-bottom:6px;">
          截流热搜词：${(s.target_search_keywords || []).map((k) => `<code>${esc(k)}</code>`).join(" ")}
        </div>
        <div style="font-size:13.4px;font-weight:800;margin-bottom:5px;">📌 标题：${esc(s.sanitized_title)}</div>
        <pre class="code-block-pre" style="padding:8px 10px;border-radius:8px;font-size:11.8px;max-height:130px;overflow-y:auto;margin-bottom:6px;">${esc(s.sanitized_body)}</pre>
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
          <span style="font-size:11.5px;color:var(--ink-secondary);">💡 转化逻辑：${esc(s.why_it_converts)}</span>
          <button type="button" class="btn btn-emerald btn-sm" data-copy-acq-sku="${idx}">
            📋 一键复制第 ${idx + 1} 套标题+正文
          </button>
        </div>
      </div>
    `
      )
      .join("");
  } else if (tab === "community") {
    tabContentHtml = posts
      .map(
        (cp, idx) => `
      <div class="acq-card-box">
        <div style="font-size:12px;font-weight:700;color:var(--cobalt-700);margin-bottom:4px;">${esc(cp.community_name)}</div>
        <div style="font-size:11.5px;color:var(--ink-muted);margin-bottom:6px;">人群浓度：${esc(cp.target_audience_density)}</div>
        <div style="font-size:13.8px;font-weight:800;margin-bottom:6px;">📝 帖子标题：${esc(cp.post_title)}</div>
        <pre class="code-block-pre" style="padding:9px 10px;border-radius:8px;font-size:12px;max-height:180px;overflow-y:auto;margin-bottom:8px;">${esc(cp.post_markdown)}</pre>
        <div style="font-size:12px;background:#EEF5FF;border:1px solid #C8D9F0;border-radius:8px;padding:8px 10px;margin-bottom:8px;">
          <strong>📌 一楼置顶防删帖钩子（引导点开免登样表页）：</strong><br/>${esc(cp.pinned_comment_hook)}
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;">
          <button type="button" class="btn btn-emerald btn-sm" data-copy-acq-post="${idx}" style="flex:1;min-width:140px;">
            📋 复制零硬广干货主帖
          </button>
          <button type="button" class="btn btn-secondary btn-sm" data-copy-acq-comment="${idx}" style="flex:1;min-width:140px;">
            📌 复制一楼置顶引导评论
          </button>
        </div>
      </div>
    `
      )
      .join("");
  } else {
    tabContentHtml = `
      ${snipers
        .map(
          (sp, idx) => `
        <div class="acq-card-box">
          <div style="font-size:12.5px;font-weight:800;color:var(--emerald-700);margin-bottom:4px;">🎯 信号触发 1v1 靶向狙击包</div>
          <div style="font-size:12px;color:var(--ink-secondary);margin-bottom:4px;"><strong>当期触发证据：</strong>${esc(sp.signal_trigger_summary)}</div>
          <div style="font-size:12px;color:var(--ink-secondary);margin-bottom:8px;"><strong>最高转化狙击对象：</strong>${esc(sp.target_prospect_profile)}</div>
          <div style="margin-bottom:8px;">
            <div style="font-size:12px;font-weight:700;margin-bottom:5px;">🔍 一键布尔检索精准找人（Boolean Search Dorks）：</div>
            ${(sp.boolean_search_dorks || [])
              .map(
                (d, dIdx) => `
              <div style="background:#FFFFFF;border:1px solid var(--border-hairline);border-radius:8px;padding:7px 9px;margin-bottom:6px;">
                <div style="font-size:11.8px;font-weight:700;margin-bottom:3px;">${esc(d.label)}</div>
                <code style="display:block;font-size:11px;color:var(--cobalt-700);margin-bottom:5px;word-break:break-all;">${esc(d.query)}</code>
                <div style="display:flex;flex-wrap:wrap;gap:6px;">
                  <a href="${esc(d.search_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm" style="text-decoration:none;font-size:11.5px;">
                    ↗ 打开 Google 找人结果
                  </a>
                  <button type="button" class="btn btn-secondary btn-sm" data-copy-dork="${idx}-${dIdx}" style="font-size:11.5px;">
                    复制检索指令
                  </button>
                </div>
              </div>
            `
              )
              .join("")}
          </div>
          <div style="font-size:12px;font-weight:700;margin-bottom:4px;">✉️ 带当期真数据实证的 1v1 破冰私信：</div>
          <pre class="code-block-pre" style="padding:8px 10px;border-radius:8px;font-size:11.8px;max-height:150px;overflow-y:auto;margin-bottom:7px;">${esc(sp.sniper_subject + "\n\n" + sp.sniper_dm_body)}</pre>
          <button type="button" class="btn btn-emerald btn-sm" data-copy-sniper-dm="${idx}" style="width:100%;">
            📋 一键复制 1v1 靶向狙击破冰信（内嵌免登自测链接）
          </button>
        </div>
      `
        )
        .join("")}
      <div class="acq-card-box">
        <div style="font-size:12.8px;font-weight:800;margin-bottom:6px;">📅 7 天每日 30 分钟零成本冷启动获客 SOP</div>
        ${days
          .map(
            (d) => `
          <div style="border-top:1px dashed var(--border-hairline);padding-top:7px;margin-top:7px;">
            <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:4px;font-size:12.2px;font-weight:800;">
              <span>${esc(d.day_label)} · ${esc(d.channel_focus)}</span>
              <span class="tag tag-neutral mono">${esc(d.time_budget)}</span>
            </div>
            <ul style="margin:4px 0;padding-left:17px;font-size:11.8px;color:var(--ink-secondary);">
              ${(d.concrete_actions || []).map((act) => `<li>${esc(act)}</li>`).join("")}
            </ul>
            <div style="font-size:11.5px;color:var(--emerald-700);font-weight:700;">🎯 里程碑：${esc(d.expected_milestone)}</div>
          </div>
        `
          )
          .join("")}
      </div>
    `;
  }

  container.innerHTML = `
    <div class="acq-utm-bar">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
        <div style="font-size:12.4px;font-weight:800;color:var(--emerald-700);">
          🔗 外部买方免登录交互自测着陆页（零卖家后台术语 · 支持真数据筛选 &amp; 免费导出前3条Excel样表）
        </div>
        <a href="${localPreviewUrl}" target="_blank" rel="noopener noreferrer" class="btn btn-emerald btn-sm" style="text-decoration:none;">
          ↗ 打开买方免登诊断页预览 (buyer.html)
        </a>
      </div>
      <div class="acq-utm-grid">
        <button type="button" class="btn btn-secondary btn-sm" data-copy-utm-url="${esc(urls.idlefish || "")}">
          📋 闲鱼 UTM
        </button>
        <button type="button" class="btn btn-secondary btn-sm" data-copy-utm-url="${esc(urls.xiaohongshu || "")}">
          📋 小红书群 UTM
        </button>
        <button type="button" class="btn btn-secondary btn-sm" data-copy-utm-url="${esc(urls.community || "")}">
          📋 社区神帖 UTM
        </button>
        <button type="button" class="btn btn-secondary btn-sm" data-copy-utm-url="${esc(urls.outbound_dm || "")}">
          📋 1v1 私信 UTM
        </button>
      </div>
    </div>

    <div class="acq-subtabs" role="tablist">
      <button type="button" class="acq-subtab-btn ${tab === "personas" ? "active" : ""}" data-acq-tab="personas">
        👥 买单人群&amp;鱼塘 (${personas.length})
      </button>
      <button type="button" class="acq-subtab-btn ${tab === "seo_skus" ? "active" : ""}" data-acq-tab="seo_skus">
        🐟 闲鱼5套SEO截流卡 (${skus.length})
      </button>
      <button type="button" class="acq-subtab-btn ${tab === "community" ? "active" : ""}" data-acq-tab="community">
        📣 社区防删干货帖 (${posts.length})
      </button>
      <button type="button" class="acq-subtab-btn ${tab === "sniper" ? "active" : ""}" data-acq-tab="sniper">
        🎯 1v1狙击&amp;7天SOP
      </button>
    </div>

    <div>${tabContentHtml}</div>
  `;

  container.querySelectorAll("[data-acq-tab]").forEach((btn) => {
    btn.onclick = () => {
      state.selectedAcqTab = btn.dataset.acqTab || "personas";
      renderStudioAcquisitionPanel(item);
    };
  });

  container.querySelectorAll("[data-copy-utm-url]").forEach((btn) => {
    btn.onclick = async () => {
      const u = btn.dataset.copyUtmUrl || "";
      await safeCopyText(u);
      showToast(`已复制带渠道归因参数的买方免登诊断着陆页链接：${u}`);
    };
  });

  container.querySelectorAll("[data-copy-acq-sku]").forEach((btn) => {
    btn.onclick = async () => {
      const idx = Number(btn.dataset.copyAcqSku || 0);
      const s = skus[idx];
      if (!s) return;
      await safeCopyText(`${s.sanitized_title}\n\n${s.sanitized_body}`);
      showToast(`已复制第 ${idx + 1} 套闲鱼零违禁 SEO 截流商品标题 + 正文！`);
    };
  });

  container.querySelectorAll("[data-copy-acq-post]").forEach((btn) => {
    btn.onclick = async () => {
      const idx = Number(btn.dataset.copyAcqPost || 0);
      const cp = posts[idx];
      if (!cp) return;
      await safeCopyText(`${cp.post_title}\n\n${cp.post_markdown}`);
      showToast(`已复制《${cp.community_name}》零硬广实盘复盘主帖！`);
    };
  });

  container.querySelectorAll("[data-copy-acq-comment]").forEach((btn) => {
    btn.onclick = async () => {
      const idx = Number(btn.dataset.copyAcqComment || 0);
      const cp = posts[idx];
      if (!cp) return;
      await safeCopyText(cp.pinned_comment_hook || "");
      showToast("已复制一楼置顶防删帖免登样表引导评论！");
    };
  });

  container.querySelectorAll("[data-copy-dork]").forEach((btn) => {
    btn.onclick = async () => {
      const [sIdx, dIdx] = (btn.dataset.copyDork || "0-0").split("-").map(Number);
      const d = snipers[sIdx]?.boolean_search_dorks?.[dIdx];
      if (!d) return;
      await safeCopyText(d.query || "");
      showToast("已复制靶向准客户 Google 布尔找人检索指令！");
    };
  });

  container.querySelectorAll("[data-copy-sniper-dm]").forEach((btn) => {
    btn.onclick = async () => {
      const idx = Number(btn.dataset.copySniperDm || 0);
      const sp = snipers[idx];
      if (!sp) return;
      await safeCopyText(`${sp.sniper_subject}\n\n${sp.sniper_dm_body}`);
      showToast("已复制带当期真实异动证据与免登自测链接的 1v1 狙击破冰信！");
    };
  });
}

function renderCommercialValuationHtml(item) {
  const cv = ensureClientCommercialValuation(item);
  const isPivot = cv.strategic_verdict === "需收缩换道转型";
  const cviCls = cv.cvi_score >= 82 ? "emerald" : cv.cvi_score < 70 ? "amber" : "";
  const odiCls = cv.odi_opportunity_score >= 12 ? "emerald" : cv.odi_opportunity_score < 10 ? "amber" : "";
  const odiZoneLabel =
    cv.odi_opportunity_score >= 12
      ? "欠服务高刚需蓝海 (>12)"
      : cv.odi_opportunity_score >= 10
      ? "中等机会区 (10-12)"
      : "过度服务红海 (<10)";

  const pillsHtml = (cv.methodology_stack || [])
    .map((m) => `<span class="methodology-pill">${esc(m)}</span>`)
    .join("");

  return `
    ${pillsHtml ? `<div class="methodology-pills">${pillsHtml}</div>` : ""}

    <div class="valuation-kpi-grid">
      <div class="valuation-kpi-card">
        <span class="valuation-kpi-label">商业可行性指数 (CVI)</span>
        <span class="valuation-kpi-val ${cviCls}">${cv.cvi_score}/100</span>
        <span class="valuation-kpi-sub">${esc(cv.strategic_verdict)}</span>
      </div>
      <div class="valuation-kpi-card">
        <span class="valuation-kpi-label">Ulwick ODI 刚需分</span>
        <span class="valuation-kpi-val ${odiCls}">${cv.odi_opportunity_score}/20</span>
        <span class="valuation-kpi-sub">重要 ${cv.odi_importance_score} · 满意 ${cv.odi_satisfaction_score} (${odiZoneLabel})</span>
      </div>
      <div class="valuation-kpi-card">
        <span class="valuation-kpi-label">平台画像契合度</span>
        <span class="valuation-kpi-val">${cv.channel_fit_score}/100</span>
        <span class="valuation-kpi-sub">Reforge 四重匹配</span>
      </div>
      <div class="valuation-kpi-card">
        <span class="valuation-kpi-label">付费意愿 WTP 评分</span>
        <span class="valuation-kpi-val ${cv.wtp_score >= 82 ? "emerald" : ""}">${cv.wtp_score}/100</span>
        <span class="valuation-kpi-sub">Simon-Kucher 价值锚点</span>
      </div>
    </div>

    <div class="wedge-callout-box ${isPivot ? "pivot-warning" : ""}">
      <div style="font-size:13px;font-weight:800;color:var(--ink-primary);margin-bottom:4px;">
        ${isPivot ? "⚠ 红海预警与高胜率换道切口 (MIT Beachhead Pivot)：" : "🎯 锁定黄金抢滩垂域切口 (MIT Beachhead Wedge)："}
      </div>
      <div style="font-size:13px;font-weight:700;color:${isPivot ? "var(--amber-700, #B45309)" : "var(--emerald-700, #156646)"};line-height:1.48;margin-bottom:6px;">
        ${esc(cv.winning_vertical_wedge)}
      </div>
      <div style="font-size:12.2px;color:var(--ink-secondary);line-height:1.52;">
        <strong>为什么选该垂域（致胜逻辑）：</strong>${esc(cv.why_this_wedge_wins)}
      </div>
    </div>

    <div class="contrast-cases-grid">
      <div class="case-card success">
        <div style="font-weight:800;color:var(--emerald-700, #156646);margin-bottom:3px;">✅ 同方向真实成功标杆案例</div>
        <div style="color:var(--ink-secondary);">${esc(cv.success_case_archetype)}</div>
      </div>
      <div class="case-card failure">
        <div style="font-weight:800;color:var(--crimson-700, #B91C1C);margin-bottom:3px;">❌ 同方向典型失败反例（严禁踩坑）</div>
        <div style="color:var(--ink-secondary);">${esc(cv.failure_anti_pattern)}</div>
      </div>
    </div>

    <div class="valuation-detail-list">
      <div class="valuation-detail-row">
        <div class="valuation-detail-title">👤 目标用户是谁 &amp; 买单决策人画像 (JTBD Buyer Persona)</div>
        <div>${esc(cv.target_buyer_persona)}</div>
      </div>
      <div class="valuation-detail-row">
        <div class="valuation-detail-title">📊 目标用户量多大 (Bottom-Up SAM 总量 &amp; 12 个月可拿份额 SOM)</div>
        <div><strong>目标市场总用户量 (SAM)：</strong>${esc(cv.sam_user_volume)}</div>
        <div style="margin-top:3px;"><strong>超级个体 12 个月可触达成交池 (SOM)：</strong>${esc(cv.som_12m_target)}</div>
      </div>
      <div class="valuation-detail-row">
        <div class="valuation-detail-title">📡 平台用户画像是否匹配 &amp; 接触信息到下单转化几率 (Reforge Funnel)</div>
        <div><strong>平台画像匹配度：</strong>${esc(cv.channel_persona_fit)}</div>
        <div style="margin-top:3px;color:var(--ink-primary);font-weight:600;"><strong>触达转化漏斗概率：</strong>${esc(cv.reach_and_conversion_funnel)}</div>
      </div>
      <div class="valuation-detail-row">
        <div class="valuation-detail-title">💰 用户是否愿意付费购买 &amp; 10x 价值价格比锚点 (Simon-Kucher WTP)</div>
        <div style="color:var(--emerald-700, #156646);font-weight:700;margin-bottom:3px;">价值锚点：${esc(cv.wtp_value_anchor)}</div>
        <div>${esc(cv.willingness_to_pay_analysis)}</div>
      </div>
    </div>
  `;
}

function renderStudioValuationPanel(item) {
  const container = document.getElementById("studio-valuation-container");
  const badge = document.getElementById("studio-valuation-verdict-badge");
  if (!container || !item) return;
  const cv = ensureClientCommercialValuation(item);
  const verdictMeta = VERDICT_BADGES[cv.strategic_verdict] || VERDICT_BADGES["精准小切口试单"];
  if (badge) {
    badge.className = `tag ${verdictMeta.cls} mono`;
    badge.textContent = `CVI ${cv.cvi_score}/100 · ${cv.strategic_verdict}`;
  }
  container.innerHTML = renderCommercialValuationHtml(item);
}

function renderUserJourneyStagesHtml(item, idPrefix = "uj") {
  const uj = ensureClientUserJourney(item);
  const checkState = api.getJourneyChecklistState(item.fingerprint);
  const checkedSet = new Set(checkState.checked_phases || []);
  const phaseNarratives = {
    1: uj.account_and_registration,
    2: uj.kyc_and_certification,
    3: uj.workspace_and_asset_provisioning,
    4: uj.payment_and_settlement,
    5: uj.delivery_and_acceptance_journey,
    6: uj.feedback_collection_mechanism,
    7: uj.iteration_and_expansion_loop,
  };

  return (uj.stages || [])
    .map((st) => {
      const phaseNo = Number(st.phase_no);
      const isDone = checkedSet.has(phaseNo);
      const stageTitle = st.phase_title || st.stage_name || "";
      const narrative = phaseNarratives[phaseNo] || st.summary || "";
      const stageActions = st.actions || st.required_actions || [];
      const actionsHtml = stageActions.map((a) => `<li>${esc(a)}</li>`).join("");
      const inputId = `${idPrefix}-chk-${item.fingerprint}-${phaseNo}`;
      return `
        <div class="journey-stage-card ${isDone ? "done" : ""}" data-journey-card-phase="${phaseNo}">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px;">
            <label class="journey-check-label" for="${esc(inputId)}" style="flex:1;min-width:190px;">
              <input
                type="checkbox"
                id="${esc(inputId)}"
                data-journey-fp="${esc(item.fingerprint)}"
                data-journey-phase="${phaseNo}"
                ${isDone ? "checked" : ""}
              />
              <span>第 ${phaseNo} 阶 · ${esc(stageTitle)}</span>
            </label>
            <span class="tag ${isDone ? "tag-emerald" : "tag-neutral"} mono">${esc(st.actor || "超级个体")}</span>
          </div>
          <div class="journey-stage-detail">
            <div style="margin-bottom:4px;">${esc(narrative)}</div>
            ${actionsHtml ? `<ul style="margin:4px 0 6px;padding-left:18px;font-size:12.2px;">${actionsHtml}</ul>` : ""}
            ${
              st.completion_check
                ? `<div style="font-size:12px;color:var(--emerald-700);font-weight:600;">✓ 就绪验收标准：${esc(st.completion_check)}</div>`
                : ""
            }
          </div>
          ${
            st.blocker_and_fallback
              ? `<div class="journey-fallback-tip"><strong>⚡ 卡点与零门槛绕行预案：</strong>${esc(st.blocker_and_fallback)}</div>`
              : ""
          }
        </div>
      `;
    })
    .join("");
}

function bindUserJourneyCheckboxes(rootEl, onAfterToggle) {
  if (!rootEl) return;
  rootEl.querySelectorAll("[data-journey-fp][data-journey-phase]").forEach((chk) => {
    chk.onchange = () => {
      const fp = chk.dataset.journeyFp;
      const phaseNo = Number(chk.dataset.journeyPhase);
      const nextState = api.toggleJourneyStageCheck(fp, phaseNo, chk.checked);
      const card = chk.closest(".journey-stage-card");
      if (card) card.classList.toggle("done", chk.checked);

      const studioBadge = document.getElementById("studio-journey-progress-badge");
      if (studioBadge && state.studioSelectedFp === fp) {
        studioBadge.textContent = `就绪 ${nextState.completed_count} / 7 阶 (${nextState.progress_pct}%)`;
      }
      if (typeof onAfterToggle === "function") {
        onAfterToggle(nextState);
      }
      showToast(`端到端旅程准备度已更新：就绪 ${nextState.completed_count} / 7 阶 (${nextState.progress_pct}%)`);
    };
  });
}

function renderStudioJourneyPanel(item) {
  const container = document.getElementById("studio-journey-container");
  const badge = document.getElementById("studio-journey-progress-badge");
  if (!container || !item) return;
  const checkState = api.getJourneyChecklistState(item.fingerprint);
  if (badge) {
    badge.textContent = `就绪 ${checkState.completed_count} / 7 阶 (${checkState.progress_pct}%)`;
  }
  container.innerHTML = renderUserJourneyStagesHtml(item, "studio-uj");
  bindUserJourneyCheckboxes(container, (nextState) => {
    if (badge) {
      badge.textContent = `就绪 ${nextState.completed_count} / 7 阶 (${nextState.progress_pct}%)`;
    }
  });
}

async function renderStudioFeedbackPanel(fingerprint) {
  const listEl = document.getElementById("studio-feedback-list");
  const badgeEl = document.getElementById("studio-feedback-badge");
  if (!listEl || !fingerprint) return;

  try {
    const res = await api.getFeedbacks(fingerprint);
    const items = res.feedbacks || [];
    if (badgeEl) {
      badgeEl.textContent = `${res.open_count || 0} 待优化 / ${res.applied_count || 0} 已落地`;
    }
    if (!items.length) {
      listEl.innerHTML = `<div style="font-size:12.5px;color:var(--ink-muted);padding:6px 0;">暂无交付后客户反馈记录。首单或试阅包交付后，把买方真实反馈录入上方表单即可派生改进项并反哺次日 Agent 2 进化。</div>`;
      return;
    }

    listEl.innerHTML = items
      .map((f) => {
        const meta = FEEDBACK_TYPE_META[f.feedback_type] || FEEDBACK_TYPE_META.feature_request;
        const isApplied = f.status === "applied";
        return `
          <div class="feedback-item-card ${isApplied ? "applied" : ""}" data-feedback-id="${esc(f.feedback_id)}">
            <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px;">
              <div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;">
                <span class="tag ${meta.cls}">${esc(meta.label)}</span>
                <span class="tag tag-neutral">${esc(f.customer_source || "实盘买方")}</span>
                <span class="tag ${isApplied ? "tag-emerald" : "tag-amber"} mono">${
                  isApplied ? "✅ 已落地优化" : "⏳ 待落地改进"
                }</span>
              </div>
              <span class="mono" style="font-size:11.5px;color:var(--ink-muted);">${esc(f.created_at || "")}</span>
            </div>
            <div style="font-size:13px;font-weight:700;color:var(--ink-primary);">客户原话/现象：${esc(f.content)}</div>
            <div style="font-size:12.5px;color:var(--ink-secondary);line-height:1.55;">
              <strong>🔧 派生改进动作：</strong>${esc(f.action_item)}
            </div>
            <div style="display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px;">
              <button
                type="button"
                class="btn ${isApplied ? "btn-secondary" : "btn-emerald"} btn-sm"
                data-resolve-fbk-id="${esc(f.feedback_id)}"
                data-resolve-fbk-next="${isApplied ? "open" : "applied"}"
              >
                ${isApplied ? "重新打开改进项" : "✓ 标记优化已落地"}
              </button>
            </div>
          </div>
        `;
      })
      .join("");

    listEl.querySelectorAll("[data-resolve-fbk-id]").forEach((btn) => {
      btn.onclick = async () => {
        const fbkId = btn.dataset.resolveFbkId;
        const nextStatus = btn.dataset.resolveFbkNext || "applied";
        btn.disabled = true;
        try {
          await api.resolveFeedbackEntry(fbkId, { status: nextStatus });
          await renderStudioFeedbackPanel(fingerprint);
          showToast(
            nextStatus === "applied"
              ? "✅ 已标记改进项落地！同步云端后次日 Agent 2 将沿用优化后策略"
              : "已重新打开该客户反馈改进项"
          );
        } catch (err) {
          btn.disabled = false;
          showToast(err.message || "更新反馈状态失败");
        }
      };
    });
  } catch (err) {
    listEl.innerHTML = `<div style="font-size:12.5px;color:var(--crimson-700);">${esc(err.message || "加载客户反馈失败")}</div>`;
  }
}

async function handleSubmitStudioFeedback(e) {
  e.preventDefault();
  if (!state.studioSelectedFp) return;
  const ftype = document.getElementById("feedback-type-select")?.value || "feature_request";
  const source = (document.getElementById("feedback-source-input")?.value || "").trim() || "实盘交付买方";
  const contentEl = document.getElementById("feedback-content-input");
  const actionEl = document.getElementById("feedback-action-input");
  const content = (contentEl?.value || "").trim();
  const actionItem = (actionEl?.value || "").trim();

  if (content.length < 2) {
    showToast("请输入至少 2 个字符的客户反馈原话或实测现象");
    return;
  }

  const btn = document.getElementById("btn-submit-feedback");
  if (btn) btn.disabled = true;
  try {
    await api.addFeedbackEntry({
      fingerprint: state.studioSelectedFp,
      feedback_type: ftype,
      customer_source: source,
      content,
      action_item: actionItem,
    });
    if (contentEl) contentEl.value = "";
    if (actionEl) actionEl.value = "";
    await renderStudioFeedbackPanel(state.studioSelectedFp);
    showToast("已沉淀客户 Feedback 与优化改进项！可通过左侧「同步至 GitHub 云端飞轮」反哺 Agent 2");
  } catch (err) {
    showToast(err.message || "保存客户反馈失败");
  } finally {
    if (btn) btn.disabled = false;
  }
}

function renderStudioLedgerStatusBox(item) {
  const box = document.getElementById("studio-ledger-status-box");
  if (!box) return;
  const health = item.realized_health_status || "untested_live";
  const hMeta = HEALTH_BADGES[health] || HEALTH_BADGES.untested_live;
  const predNet = item.latest_experiment?.ledger?.net_profit_yuan;
  const realOrders = Number(item.realized_order_count || 0);
  const realAvgNet =
    realOrders > 0 ? (Number(item.realized_net_profit_yuan || 0) / realOrders).toFixed(2) : null;

  let alertCallout = "";
  if (health === "proven_winner") {
    alertCallout = `<div style="margin-top:8px;padding:8px 10px;border-radius:var(--radius-sm);background:var(--emerald-100);color:var(--emerald-700);font-size:12.5px;">
      <strong>正向飞轮已激活 (+4 价值分)：</strong>该专案已产生真实正净利，Agent 2 下一期将围绕该赚钱底座横向裂变扩品。
    </div>`;
  } else if (health === "stop_loss_warning") {
    alertCallout = `<div style="margin-top:8px;padding:8px 10px;border-radius:var(--radius-sm);background:var(--crimson-100);color:var(--crimson-700);font-size:12.5px;">
      <strong>⚠ 止损熔断预警 (-8 价值分)：</strong>累计试错 ${item.realized_attempt_count} 次 / 实耗 ${fmtMoney(item.realized_cost_yuan)} 仍未跑正净利，建议暂停增投或切换获客钩子！
    </div>`;
  }

  box.innerHTML = `
    <div style="background:var(--bg-elevated);border:1px solid var(--border-hairline);border-radius:var(--radius-md);padding:12px;">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px;margin-bottom:8px;">
        <span style="font-size:12.5px;font-weight:700;">当前专案实盘健康度</span>
        <span class="tag ${hMeta.cls} mono">${esc(hMeta.label)}</span>
      </div>
      <div class="ledger-metrics-grid" style="margin-bottom:0;padding:8px;background:var(--bg-surface);">
        <div class="opp-metric-cell">
          <span class="opp-metric-label">实盘累计净利</span>
          <span class="opp-metric-val mono ${item.realized_net_profit_yuan > 0 ? "highlight" : ""}">${fmtMoney(item.realized_net_profit_yuan)}</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">实收 / 实耗成本</span>
          <span class="opp-metric-val mono">${fmtMoney(item.realized_revenue_yuan)} / ${fmtMoney(item.realized_cost_yuan)}</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">成交单数 / 尝试</span>
          <span class="opp-metric-val mono">${realOrders} 单 / ${item.realized_attempt_count || 0} 次</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">沙箱预测 vs 实盘单均</span>
          <span class="opp-metric-val mono">${predNet != null ? `¥${predNet}` : "--"} vs ${realAvgNet != null ? `¥${realAvgNet}` : "--"}</span>
        </div>
      </div>
      ${alertCallout}
    </div>
  `;
}

async function safeCopyText(text) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fallback below for sandboxed / non-HTTPS contexts
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  try {
    document.execCommand("copy");
  } catch {
    // ignore
  }
  ta.remove();
  return true;
}

const TRACK_LIVE_EXEC_DEFAULTS = {
  problem_diagnosis: {
    label: "待体检修复的真实客户站点 URL",
    sample: "https://example.com",
  },
  auto_dev_delivery: {
    label: "目标 GitHub 悬赏 Issue 链接或开发需求描述",
    sample: "https://github.com/algora-io/algora/issues/1",
  },
  micro_saas_arbitrage: {
    label: "监控行业关键词或实时 JSON/RSS 情报源 URL",
    sample: "AI SaaS Competitor Pricing & SEO Monitoring",
  },
  social_content_matrix: {
    label: "小红书高痛点细分选题（一键直出 6 页 3:4 高清视觉套卡 HTML）",
    sample: "外贸与跨境电商高频 AI 自动化提效指令卡",
  },
  video_generation: {
    label: "短视频测品单品卖点或漫剧冲突主题",
    sample: "便携式桌面 3D 打印机：痛点反差 30 秒跨境带货测款",
  },
  qa_revenue_share: {
    label: "高购买意图搜索评测问题",
    sample: "2000-3500元价位久坐办公人体工学椅核心参数实测横评",
  },
};

const COMP_LABELS = {
  low: "低竞争",
  medium: "中竞争",
  high: "高竞争",
};

function renderStudioPackageDetails(pkg) {
  const leadsBox = document.getElementById("studio-leads-container");
  const leadsBadge = document.getElementById("studio-leads-badge");
  const leads = pkg.matched_leads || [];
  if (leadsBadge) leadsBadge.textContent = `${leads.length} 条精筛线索`;

  const execInput = document.getElementById("studio-exec-input");
  const execLabel = document.getElementById("studio-exec-input-label");
  const execResultBox = document.getElementById("studio-exec-result-box");
  const trackMeta = TRACK_LIVE_EXEC_DEFAULTS[pkg.track] || TRACK_LIVE_EXEC_DEFAULTS.micro_saas_arbitrage;
  if (execLabel) execLabel.textContent = trackMeta.label;
  if (execInput && (!execInput.value.trim() || execInput.dataset.boundFp !== pkg.fingerprint)) {
    const firstLead = leads[0];
    const autoTarget =
      pkg.track === "auto_dev_delivery" && firstLead && /github\.com\/.+\/issues\/\d+/.test(firstLead.url || "")
        ? firstLead.url
        : trackMeta.sample;
    execInput.value = autoTarget;
    execInput.dataset.boundFp = pkg.fingerprint;
  }
  if (execResultBox && state.lastLiveExecResult?.fingerprint !== pkg.fingerprint) {
    execResultBox.hidden = true;
  }

  if (leadsBox) {
    if (!leads.length) {
      leadsBox.innerHTML = `<div style="font-size:13px;color:var(--ink-muted);">当前本地缓存暂无直连悬赏单，可直接用下方「首单真机实战交付台」输入客户网址或选题产出前置样稿主动破冰。</div>`;
    } else {
      leadsBox.innerHTML = leads
        .map((l, idx) => {
          const curStatus = l.crm_status || "new";
          const optsHtml = CRM_STATUS_OPTIONS.map(
            (o) => `<option value="${o.value}" ${o.value === curStatus ? "selected" : ""}>${esc(o.label)}</option>`
          ).join("");
          const rScore = typeof l.readiness_score === "number" ? l.readiness_score : 75;
          const compCls = l.competition_level === "low" ? "tag-emerald" : l.competition_level === "high" ? "tag-crimson" : "tag-cobalt";
          const compText = COMP_LABELS[l.competition_level] || "中竞争";
          const wonTag =
            curStatus === "won" && Number(l.deal_amount_yuan) > 0
              ? `<span class="tag tag-cobalt mono">已入账 ${fmtMoney(l.deal_amount_yuan)}</span>`
              : "";
          return `
          <div class="lead-item-row">
            <div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;">
              <span class="tag ${compCls} mono">可抢度 ${rScore}分 · ${compText}</span>
              <span class="tag tag-emerald">${esc(l.source_label)}</span>
              ${l.estimated_payout ? `<span class="tag tag-amber mono">预算/悬赏 ${esc(l.estimated_payout)}</span>` : ""}
              ${wonTag}
              <span class="mono" style="font-size:11.5px;color:var(--ink-muted);">${esc(l.metrics)}</span>
            </div>
            <a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" class="source-link" style="font-size:13.5px;font-weight:700;white-space:normal;">
              ↗ ${esc(l.title)}
            </a>
            ${l.summary ? `<div style="font-size:12.5px;color:var(--ink-secondary);">${esc(l.summary.slice(0, 140))}</div>` : ""}
            ${l.win_action_hint ? `<div class="lead-win-hint">💡 ${esc(l.win_action_hint)}</div>` : ""}
            <div class="lead-crm-toolbar">
              <select class="select-control lead-crm-select" data-lead-crm-idx="${idx}" aria-label="线索跟单状态">
                ${optsHtml}
              </select>
              <div style="display:flex;flex-wrap:wrap;gap:6px;">
                <button type="button" class="btn btn-secondary btn-sm" data-lead-fill-idx="${idx}">
                  🎯 填入真机交付台
                </button>
                <button type="button" class="btn btn-secondary btn-sm" data-lead-pitch-idx="${idx}">
                  ✨ 定制破冰提案
                </button>
              </div>
            </div>
          </div>`;
        })
        .join("");

      leadsBox.querySelectorAll("[data-lead-fill-idx]").forEach((btn) => {
        btn.onclick = () => {
          const idx = Number(btn.dataset.leadFillIdx || 0);
          const lead = leads[idx];
          if (!lead || !execInput) return;
          const val =
            /github\.com\/.+\/issues\/\d+/.test(lead.url || "") || pkg.track === "problem_diagnosis"
              ? lead.url
              : lead.title.replace(/^Ask HN:\s*/i, "");
          execInput.value = val;
          document.getElementById("studio-live-exec-panel")?.scrollIntoView({ behavior: "smooth", block: "center" });
          showToast("已将实单目标带入「首单真机实战交付台」，点击下方绿色按钮即可生成前置样稿！");
        };
      });

      leadsBox.querySelectorAll("[data-lead-pitch-idx]").forEach((btn) => {
        btn.onclick = () => {
          const idx = Number(btn.dataset.leadPitchIdx || 0);
          if (leads[idx]) openTailoredPitchDrawer(pkg, leads[idx]);
        };
      });

      leadsBox.querySelectorAll("[data-lead-crm-idx]").forEach((sel) => {
        sel.onchange = async () => {
          const idx = Number(sel.dataset.leadCrmIdx || 0);
          const lead = leads[idx];
          if (!lead) return;
          const prevStatus = lead.crm_status || "new";
          const nextStatus = sel.value;
          if (nextStatus === "won") {
            openLeadWonSettlementDrawer(pkg, lead, sel, prevStatus);
            return;
          }
          try {
            const res = await api.updateLeadCrmState(lead.id, {
              crm_status: nextStatus,
              linked_fingerprint: pkg.fingerprint,
            });
            lead.crm_status = nextStatus;
            if (res.summary) state.ledgerSummary = res.summary;
            renderStudioSubpanel();
            const label = CRM_STATUS_OPTIONS.find((o) => o.value === nextStatus)?.label || nextStatus;
            showToast(`线索状态已更新为「${label}」`);
          } catch (err) {
            sel.value = prevStatus;
            showToast(err.message || "更新线索状态失败");
          }
        };
      });
    }
  }

  const pricingBox = document.getElementById("studio-pricing-container");
  if (pricingBox) {
    const tiers = pkg.recommended_pricing_tiers || pkg.pricing_tiers || [];
    pricingBox.innerHTML = tiers
      .map(
        (t) => `
        <div class="pricing-tier-card">
          <div style="font-size:12px;font-weight:700;color:var(--ink-muted);">${esc(t.tier_name)}</div>
          <div class="mono" style="font-size:15px;font-weight:800;color:var(--emerald-700);margin:4px 0;">${esc(t.price_label)}</div>
          <div style="font-size:12.5px;color:var(--ink-primary);line-height:1.5;margin-bottom:5px;">${esc(t.deliverable_scope)}</div>
          <div style="font-size:11.5px;color:var(--ink-muted);">买方画像：${esc(t.target_buyer)}</div>
        </div>`
      )
      .join("");
  }

  renderStudioFileViewer();
  renderCloudDeliveriesArchive(pkg.fingerprint);
}

async function renderCloudDeliveriesArchive(fingerprint) {
  const box = document.getElementById("studio-cloud-deliveries-box");
  if (!box) return;
  const items = await api.getCloudDeliveries(fingerprint);
  if (!items.length) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  box.hidden = false;
  box.innerHTML = `
    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px;">
      <strong style="font-size:12.8px;color:var(--ink-primary);">☁ 云端已归档真机交付成品 (${items.length})</strong>
      <span class="tag tag-cobalt mono">GitHub Actions 云端沉淀</span>
    </div>
    ${items
      .slice(0, 5)
      .map(
        (d, idx) => `
      <div class="cloud-delivery-item">
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;">
          <span class="tag ${d.llm_invoked ? "tag-emerald" : "tag-neutral"} mono">${
            d.llm_invoked ? "DeepSeek 增强" : "确定性探针"
          }</span>
          <span class="mono" style="font-size:11.5px;color:var(--ink-muted);">${esc(d.generated_at || "")}</span>
        </div>
        <div style="font-size:12.8px;font-weight:700;">目标：<code>${esc(d.target_input)}</code></div>
        <div style="font-size:12px;color:var(--ink-secondary);">${esc(d.evidence_summary || "")}</div>
        <div class="cloud-delivery-actions">
          <a href="./data/deliveries/${encodeURIComponent(d.artifact_rel_path)}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm" style="text-decoration:none;">
            ↗ 查看/下载云端成品 (${esc(d.artifact_filename)})
          </a>
          <button type="button" class="btn btn-secondary btn-sm" data-cloud-pitch-idx="${idx}">
            📋 复制云端破冰信
          </button>
        </div>
      </div>`
      )
      .join("")}
  `;
  box.querySelectorAll("[data-cloud-pitch-idx]").forEach((btn) => {
    btn.onclick = async () => {
      const idx = Number(btn.dataset.cloudPitchIdx || 0);
      const d = items[idx];
      if (!d) return;
      await safeCopyText(`${d.proof_based_pitch_subject || ""}\n\n${d.proof_based_pitch_body || ""}`.trim());
      showToast("云端实测破冰开发信已复制到剪贴板！");
    };
  });
}

function openCloudDeepSeekDeliveryDrawer() {
  const fp = state.studioSelectedFp || "";
  const inputVal = (document.getElementById("studio-exec-input")?.value || "").trim() || "https://example.com";
  const pkg = state.currentStudioPkg;
  const workflowUrl = "https://github.com/my-ai-test/AI-opportunity/actions/workflows/execute_delivery.yml";
  const html = `
    <div style="font-size:13.5px;color:var(--ink-secondary);line-height:1.65;margin-bottom:14px;">
      当客户站点禁止浏览器跨域抓取（CORS 拦截），或你希望调用已配置在 GitHub Secrets 中的 <strong>DeepSeek 大模型 (<code>LLM_API_KEY</code>)</strong> 生成商业级精修成品并<strong>直发你的收件邮箱</strong>时，可通过云端交付工作流零服务器一键完成：
    </div>

    <div style="background:var(--bg-elevated);padding:12px 14px;border-radius:var(--radius-md);margin-bottom:14px;font-size:13px;">
      <div style="margin-bottom:6px;"><strong>当前专案：</strong>${esc(pkg?.title || fp)} (<code>${esc(fp)}</code>)</div>
      <div><strong>客户目标：</strong><code>${esc(inputVal)}</code></div>
    </div>

    <div class="detail-section" style="margin-top:0;">
      <h4>方式一：手机端触发 GitHub Actions 云端真机交付（30 秒直达邮箱 &amp; 看板）</h4>
      <ol style="margin:0 0 10px;padding-left:18px;font-size:13px;color:var(--ink-secondary);line-height:1.65;">
        <li>点击下方按钮复制 <code>fingerprint</code> 与客户目标参数；</li>
        <li>打开 <strong>Execute Cloud DeepSeek Scenario Delivery</strong> 工作流点击 <strong>Run workflow</strong>；</li>
        <li>云端自动执行无跨域深度探测 + DeepSeek 精修，将成品回写本看板并发送至你的 QQ 邮箱！</li>
      </ol>
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        <button type="button" class="btn btn-secondary btn-sm" id="drawer-btn-copy-deliv-fp">
          复制专案指纹 (${esc(fp)})
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="drawer-btn-copy-deliv-input">
          复制客户目标参数
        </button>
        <a href="${workflowUrl}" target="_blank" rel="noopener noreferrer" class="btn btn-emerald btn-sm" style="text-decoration:none;">
          ↗ 打开云端 DeepSeek 交付 Workflow
        </a>
      </div>
    </div>

    <div class="detail-section">
      <h4>方式二：终端 CLI 一键执行并同步发信</h4>
      <pre class="code-block-pre" style="padding:10px 12px;border-radius:8px;font-size:12px;">python3 -m backend.cli deliver \\
  --fingerprint ${esc(fp)} \\
  --input "${esc(inputVal.replace(/"/g, '\\"'))}" \\
  --use-llm --send-email</pre>
    </div>
  `;
  openDrawer("☁ 云端 DeepSeek 真机交付工作流", html);
  const btnFp = document.getElementById("drawer-btn-copy-deliv-fp");
  if (btnFp) {
    btnFp.onclick = async () => {
      await safeCopyText(fp);
      showToast(`已复制专案指纹 ${fp}`);
    };
  }
  const btnIn = document.getElementById("drawer-btn-copy-deliv-input");
  if (btnIn) {
    btnIn.onclick = async () => {
      await safeCopyText(inputVal);
      showToast("已复制客户目标参数");
    };
  }
}

async function handleRunStudioLiveExec() {
  if (!state.studioSelectedFp) return;
  const inputEl = document.getElementById("studio-exec-input");
  const targetInput = (inputEl?.value || "").trim();
  if (!targetInput) {
    showToast("请先输入真实客户网址、GitHub 悬赏链接、情报源或细分选题");
    return;
  }
  const btn = document.getElementById("btn-run-studio-exec");
  btn.disabled = true;
  const origText = btn.textContent;
  btn.textContent = "正在执行单场景真机探测与交付物合成...";
  try {
    const res = await api.executeStudioScenario(state.studioSelectedFp, {
      target_input: targetInput,
      use_llm: false,
    });
    state.lastLiveExecResult = res;
    const box = document.getElementById("studio-exec-result-box");
    const titleEl = document.getElementById("studio-exec-summary-title");
    const metaTag = document.getElementById("studio-exec-meta-tag");
    const listEl = document.getElementById("studio-exec-evidence-list");
    const previewEl = document.getElementById("studio-exec-preview");
    const dlBtn = document.getElementById("btn-download-exec-artifact");

    if (titleEl) titleEl.textContent = res.evidence_summary || "真机交付成品已生成";
    if (metaTag) {
      metaTag.textContent = res.quality_passed
        ? `合规通过 · 成本 ${fmtMoney(res.unit_cost_yuan || 0)}`
        : "含风控提醒";
      metaTag.className = `tag ${res.quality_passed ? "tag-emerald" : "tag-amber"} mono`;
    }
    if (listEl) {
      listEl.innerHTML = (res.evidence_items || []).map((ev) => `<li>${esc(ev)}</li>`).join("");
    }
    if (dlBtn) {
      const extBadge = res.artifact_language === "html" ? ".html 视觉套卡" : ".md 交付成品";
      dlBtn.textContent = `⬇ 下载客户成品 (${extBadge})`;
      dlBtn.title = res.artifact_filename || "";
    }
    if (previewEl) {
      previewEl.textContent = res.deliverable_content || "";
    }
    if (box) box.hidden = false;
    showToast(`已产出可交付成品 ${res.artifact_filename} 及带实测证据破冰信！`);
  } catch (err) {
    showToast(err.message || "真机交付执行失败");
  } finally {
    btn.disabled = false;
    btn.textContent = origText;
  }
}

function handleDownloadLiveExecArtifact() {
  const res = state.lastLiveExecResult;
  if (!res || !res.deliverable_content) return;
  const mime = res.artifact_language === "html" ? "text/html;charset=utf-8" : "text/markdown;charset=utf-8";
  const blob = new Blob([res.deliverable_content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = res.artifact_filename || "deliverable_output.md";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
  showToast(`已下载客户交付成品 ${res.artifact_filename}`);
}

async function handleCopyProofPitch() {
  const res = state.lastLiveExecResult;
  if (!res) return;
  const fullPitch = `${res.proof_based_pitch_subject}\n\n${res.proof_based_pitch_body}`;
  await safeCopyText(fullPitch);
  showToast("带本次真机实测证据的破冰开发信已复制到剪贴板！");
}

async function openTailoredPitchDrawer(pkg, lead) {
  openDrawer(
    "✨ 买方线索 1 对 1 定制破冰提案",
    `<div style="font-size:13px;color:var(--ink-secondary);padding:12px 0;">正在结合《${esc(pkg.opportunity_title)}》前置验证样稿与该买方需求生成高回复率破冰提案...</div>`
  );
  try {
    const pitch = await api.generateLeadPitch({
      fingerprint: pkg.fingerprint,
      lead_id: lead.id || "",
      lead_title: lead.title || "",
      lead_summary: lead.summary || "",
      lead_url: lead.url || "",
      estimated_payout: lead.estimated_payout || "",
    });
    const html = `
      <div style="background:var(--bg-elevated);padding:12px 14px;border-radius:var(--radius-md);margin-bottom:12px;">
        <div style="font-size:11.5px;font-weight:700;color:var(--emerald-700);margin-bottom:4px;">目标实单线索 · ${esc(lead.source_label || "买方需求")}</div>
        <div style="font-size:14px;font-weight:700;margin-bottom:4px;">${esc(lead.title)}</div>
        <div style="font-size:12px;color:var(--ink-secondary);">
          推荐匹配档位：<strong>${esc(pitch.recommended_tier)}（${esc(pitch.recommended_price)}）</strong>
          ${lead.estimated_payout ? ` · 买方预算 ${esc(lead.estimated_payout)}` : ""}
        </div>
      </div>

      <div class="form-grid" style="gap:10px;">
        <div>
          <label class="field-label" for="drawer-pitch-subject">破冰标题 / Issue PR 标题</label>
          <input type="text" id="drawer-pitch-subject" class="input-control" value="${esc(pitch.subject_line)}" />
        </div>
        <div>
          <label class="field-label" for="drawer-pitch-body">定制破冰正文（含前置样稿零风险核验钩子）</label>
          <textarea id="drawer-pitch-body" class="textarea-control" rows="8">${esc(pitch.pitch_body)}</textarea>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;">
          <button type="button" class="btn btn-emerald" id="btn-copy-pitch-and-mark" style="flex:1;min-width:210px;">
            复制提案并标记为「已投递破冰」
          </button>
          <a href="${esc(lead.url)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary" style="text-decoration:none;">
            ↗ 打开原帖投递
          </a>
        </div>
      </div>
    `;
    openDrawer("✨ 买方线索 1 对 1 定制破冰提案", html);
    document.getElementById("btn-copy-pitch-and-mark").onclick = async () => {
      const subj = document.getElementById("drawer-pitch-subject").value.trim();
      const body = document.getElementById("drawer-pitch-body").value.trim();
      await safeCopyText(`${subj}\n\n${body}`);
      if (lead.id && lead.crm_status !== "won" && lead.crm_status !== "negotiating") {
        await api.updateLeadCrmState(lead.id, {
          crm_status: "contacted",
          linked_fingerprint: pkg.fingerprint,
        });
      }
      closeDrawer();
      await renderStudioSubpanel();
      showToast("破冰提案已复制，线索已自动推进至「已投递破冰」！");
    };
  } catch (err) {
    openDrawer(
      "✨ 买方线索 1 对 1 定制破冰提案",
      `<div class="risk-box">${esc(err.message || "生成定制破冰提案失败")}</div>`
    );
  }
}

function openLeadWonSettlementDrawer(pkg, lead, selectEl, prevStatus) {
  const defaultAmt = Number(lead.deal_amount_yuan) > 0 ? Number(lead.deal_amount_yuan) : 399;
  const html = `
    <div style="font-size:13.5px;color:var(--ink-secondary);line-height:1.6;margin-bottom:12px;">
      恭喜签单！确认成交金额后，系统将把线索 <strong>${esc(lead.title)}</strong> 标记为「🎉 已成交入账」，并<strong>幂等自动记入实盘营收账本</strong>（防重单号 <code>lead_won_${esc(lead.id)}</code>），实时刷新本月生存目标进度与专案健康度。
    </div>
    <div class="form-grid" style="gap:12px;">
      <div>
        <label class="field-label" for="drawer-won-deal-amount">实收成交金额 (¥ 人民币)</label>
        <input type="number" id="drawer-won-deal-amount" class="input-control mono" min="1" step="0.01" value="${defaultAmt}" />
      </div>
      <div>
        <label class="field-label" for="drawer-won-deal-note">成交交付备注 (选填)</label>
        <input type="text" id="drawer-won-deal-note" class="input-control" value="${esc(lead.follow_up_note || `买单线索「${lead.title.slice(0, 32)}」签单回款`)}" />
      </div>
      <div style="display:flex;gap:8px;">
        <button type="button" class="btn btn-emerald" id="drawer-btn-confirm-won" style="flex:1;">
          确认签单并自动计入实盘账本
        </button>
        <button type="button" class="btn btn-secondary" id="drawer-btn-cancel-won">
          取消
        </button>
      </div>
    </div>
  `;
  openDrawer("🎉 买单线索签单结算联动入账", html);

  document.getElementById("drawer-btn-cancel-won").onclick = () => {
    if (selectEl) selectEl.value = prevStatus;
    closeDrawer();
  };

  document.getElementById("drawer-btn-confirm-won").onclick = async () => {
    const amt = Number(document.getElementById("drawer-won-deal-amount").value || 0);
    const note = document.getElementById("drawer-won-deal-note").value.trim();
    if (amt <= 0) {
      showToast("请输入大于 0 的成交金额");
      return;
    }
    try {
      const res = await api.updateLeadCrmState(lead.id, {
        crm_status: "won",
        linked_fingerprint: pkg.fingerprint,
        deal_amount_yuan: amt,
        follow_up_note: note,
      });
      if (res.summary) state.ledgerSummary = res.summary;
      state.marketplace = await api.getMarketplace();
      closeDrawer();
      renderAll();
      showToast(
        res.deduplicated
          ? "线索已更新为已成交（该订单此前已入账，幂等跳过重复计费）"
          : `🎉 签单入账 +${fmtMoney(amt)}！月度生存进度与专案评分已同步刷新`
      );
    } catch (err) {
      if (selectEl) selectEl.value = prevStatus;
      showToast(err.message || "签单联动入账失败");
    }
  };
}

function renderStudioFileViewer() {
  const pkg = state.currentStudioPkg;
  const tabsEl = document.getElementById("studio-files-tabs");
  const viewerEl = document.getElementById("studio-file-viewer");
  if (!pkg || !tabsEl || !viewerEl) return;

  const files = pkg.files || [];
  if (!files.length) return;
  const activeIdx = Math.min(state.selectedStudioFileIdx, files.length - 1);

  tabsEl.innerHTML = files
    .map(
      (f, idx) => `
      <button type="button" class="studio-file-tab ${idx === activeIdx ? "active" : ""}" data-studio-file-idx="${idx}" title="${esc(f.description)}">
        ${esc(f.path || f.relative_path)}
      </button>`
    )
    .join("");

  viewerEl.textContent = files[activeIdx].content || "";

  tabsEl.querySelectorAll("[data-studio-file-idx]").forEach((btn) => {
    btn.onclick = () => {
      state.selectedStudioFileIdx = Number(btn.dataset.studioFileIdx || 0);
      renderStudioFileViewer();
    };
  });
}

function renderStudioRecentLedgerEntries(entries) {
  const listEl = document.getElementById("studio-recent-ledger-list");
  if (!listEl) return;
  if (!entries.length) {
    listEl.innerHTML = `<div style="color:var(--ink-muted);">暂无实盘记账流水。首单成交或发生 API 算力消耗后在上方录入即可启动闭环对账。</div>`;
    return;
  }
  const typeLabel = {
    revenue: { text: "回款", cls: "tag-emerald", sign: "+" },
    cost: { text: "成本", cls: "tag-amber", sign: "-" },
    attempt: { text: "出单尝试", cls: "tag-neutral", sign: "" },
  };
  listEl.innerHTML = entries
    .slice(0, 10)
    .map((e) => {
      const m = typeLabel[e.entry_type] || typeLabel.attempt;
      const amtStr = e.entry_type === "attempt" ? `${e.units} 次尝试` : `${m.sign}${fmtMoney(e.amount_yuan)} (${e.units}单)`;
      return `
        <div style="padding:7px 0;border-bottom:1px solid var(--border-hairline);display:flex;justify-content:space-between;align-items:baseline;gap:8px;">
          <div style="min-width:0;">
            <span class="tag ${m.cls}" style="margin-right:5px;">${m.text}</span>
            <strong>${esc(e.channel || "manual")}</strong>
            ${e.note ? `<span style="color:var(--ink-muted);"> · ${esc(e.note)}</span>` : ""}
          </div>
          <span class="mono" style="flex-shrink:0;font-weight:700;">${esc(amtStr)}</span>
        </div>`;
    })
    .join("");
}

async function handleDownloadStudioZip() {
  if (!state.studioSelectedFp) return;
  const btn = document.getElementById("btn-download-studio-zip");
  btn.disabled = true;
  const origText = btn.textContent;
  btn.textContent = "正在打包 .zip 商业投产工程...";
  try {
    const filename = await api.downloadStudioZip(state.studioSelectedFp);
    showToast(`已导出完整投产包 ${filename}（解压后执行 python3 pipeline_runner.py --dry-run 即可演练）`);
  } catch (err) {
    showToast(err.message || "导出 .zip 失败");
  } finally {
    btn.disabled = false;
    btn.textContent = origText;
  }
}

async function handleSubmitLedgerEntry(e) {
  e.preventDefault();
  if (!state.studioSelectedFp) return;
  const entryType = document.getElementById("ledger-entry-type").value;
  const amount = Number(document.getElementById("ledger-amount").value || 0);
  const units = Math.max(1, parseInt(document.getElementById("ledger-units").value || "1", 10));
  const channel = document.getElementById("ledger-channel").value.trim() || "manual";
  const extId = document.getElementById("ledger-ext-id").value.trim();
  const note = document.getElementById("ledger-note").value.trim();

  if (entryType !== "attempt" && amount <= 0) {
    showToast("请输入大于 0 的实收或成本金额");
    return;
  }

  const btn = document.getElementById("btn-submit-ledger");
  btn.disabled = true;
  try {
    const res = await api.addLedgerEntry({
      fingerprint: state.studioSelectedFp,
      entry_type: entryType,
      amount_yuan: entryType === "attempt" ? 0 : amount,
      units,
      channel,
      external_order_id: extId,
      note,
    });
    state.ledgerSummary = res.summary;
    state.marketplace = await api.getMarketplace();
    document.getElementById("ledger-ext-id").value = "";
    document.getElementById("ledger-note").value = "";
    renderAll();
    if (res.deduplicated) {
      showToast("订单号已存在，幂等防重跳过重复记账");
    } else if (res.opportunity?.realized_health_status === "proven_winner") {
      showToast(`入账成功！该专案已晋升「实盘盈利赢家」，价值分动态上调并反哺 Agent 2 扩品！`);
    } else if (res.opportunity?.realized_health_status === "stop_loss_warning") {
      showToast(`已入账并触发「止损熔断预警」：试错/成本超阈值仍未盈利，已反哺 Agent 2 避坑`);
    } else {
      showToast("实盘账本已记录，月度生存现金流进度已同步更新！");
    }
  } catch (err) {
    showToast(err.message || "记账失败");
  } finally {
    btn.disabled = false;
  }
}

async function handleExportLedgerJson() {
  try {
    const payload = await api.exportLedgerJsonPayload();
    const dateTag = new Date(Date.now() + 8 * 3600 * 1000).toISOString().slice(0, 10);
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ai-radar-ledger-${dateTag}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    showToast(`已导出实盘账本快照 ai-radar-ledger-${dateTag}.json`);
  } catch (err) {
    showToast(err.message || "导出账本 JSON 失败");
  }
}

async function handleImportLedgerFile(e) {
  const file = e.target.files && e.target.files[0];
  if (!file) return;
  try {
    const rawText = await file.text();
    const parsed = JSON.parse(rawText);
    const res = await api.importLedgerJson(parsed);
    if (res.summary) state.ledgerSummary = res.summary;
    state.marketplace = await api.getMarketplace();
    renderAll();
    showToast(`已幂等合并 ${res.imported_count || 0} 条新增流水（跳过 ${res.skipped_count || 0} 条重复记录）`);
  } catch (err) {
    showToast(err.message || "导入账本 JSON 失败，请检查文件格式");
  } finally {
    e.target.value = "";
  }
}

async function openCloudLedgerSyncDrawer() {
  const [payload, crmPayload, feedbacksPayload] = await Promise.all([
    api.exportLedgerJsonPayload(),
    api.exportLeadsCrmJsonPayload(),
    api.exportFeedbacksJsonPayload(),
  ]);
  const compactJson = JSON.stringify(payload);
  const compactCrmJson = JSON.stringify(crmPayload);
  const compactFeedbacksJson = JSON.stringify(feedbacksPayload);
  const selectedFp = state.studioSelectedFp || "<opportunity_fingerprint>";
  const workflowUrl = "https://github.com/my-ai-test/AI-opportunity/actions/workflows/record_ledger.yml";
  const html = `
    <div style="font-size:13.5px;color:var(--ink-secondary);line-height:1.65;margin-bottom:14px;">
      在 GitHub Pages 零成本静态托管场景下，本机浏览器记录的实盘盈亏、买单线索跟单状态与客户交付后 Feedback 可通过以下受权通道<strong>一键回写云端仓库 <code>frontend/data/{ledger,leads_crm,feedbacks}.json</code></strong>，确保跨手机/电脑同步，且次日凌晨云端 <code>Agent 2</code> 真实吸收你的盈利赢家、止损预警与买方反馈改进项：
    </div>

    <div class="detail-section" style="margin-top:0;">
      <h4>方式一：GitHub Actions 云端一键同步（推荐手机端操作）</h4>
      <ol style="margin:0 0 10px;padding-left:18px;font-size:13px;color:var(--ink-secondary);line-height:1.65;">
        <li>点击下方复制「完整账本 JSON」、「线索跟单 CRM JSON」或「客户反馈 JSON」；</li>
        <li>打开仓库 <strong>Record Live Revenue &amp; Sync Ledger to Cloud Flywheel</strong> 工作流，点击 <strong>Run workflow</strong>；</li>
        <li>粘贴至 <code>import_ledger_json</code> / <code>import_leads_crm_json</code> / <code>import_feedbacks_json</code> 运行，30 秒自动回写仓库并重部署看板。</li>
      </ol>
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        <button type="button" class="btn btn-emerald btn-sm" id="drawer-btn-copy-ledger-json">
          复制当前完整账本 JSON
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="drawer-btn-copy-leads-crm-json">
          复制线索跟单 CRM JSON
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="drawer-btn-copy-feedbacks-json">
          复制客户反馈 JSON (${feedbacksPayload.count || 0})
        </button>
        <a href="${workflowUrl}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm" style="text-decoration:none;">
          ↗ 打开 GitHub 云端同步 Workflow
        </a>
      </div>
    </div>

    <div class="detail-section">
      <h4>方式二：本地终端 CLI 记账、跟单或录入客户反馈</h4>
      <pre class="code-block-pre" style="padding:10px 12px;border-radius:8px;font-size:12px;">python3 -m backend.cli ledger record \\
  --fingerprint ${esc(selectedFp)} \\
  --type revenue --amount 399 --channel "小红书/闲鱼商单" \\
  --ext-id order_001

python3 -m backend.cli feedback record \\
  --fingerprint ${esc(selectedFp)} \\
  --type feature_request --source "飞书试阅客户" \\
  --content "希望多维表增加招标预算金额列并剔除招聘噪音"</pre>
    </div>
  `;
  openDrawer("☁ 静态-云端实盘账本、CRM 与客户反馈同步", html);
  const copyBtn = document.getElementById("drawer-btn-copy-ledger-json");
  if (copyBtn) {
    copyBtn.onclick = async () => {
      await safeCopyText(compactJson);
      showToast("完整账本 JSON 已复制，可直接粘贴到 GitHub Actions import_ledger_json！");
    };
  }
  const copyCrmBtn = document.getElementById("drawer-btn-copy-leads-crm-json");
  if (copyCrmBtn) {
    copyCrmBtn.onclick = async () => {
      await safeCopyText(compactCrmJson);
      showToast("线索跟单 CRM JSON 已复制，可直接粘贴到 GitHub Actions import_leads_crm_json！");
    };
  }
  const copyFbkBtn = document.getElementById("drawer-btn-copy-feedbacks-json");
  if (copyFbkBtn) {
    copyFbkBtn.onclick = async () => {
      await safeCopyText(compactFeedbacksJson);
      showToast("客户反馈 JSON 已复制，可直接粘贴到 GitHub Actions import_feedbacks_json！");
    };
  }
}

/* ==========================================================================
   Dynamic Card Events & Opportunity Lifecycle / SDD Drawer
   ========================================================================== */

function bindDynamicCardEvents() {
  document.querySelectorAll("[data-bookmark-fp]").forEach((btn) => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const fp = btn.dataset.bookmarkFp;
      const item = (state.marketplace.items || []).find((o) => o.fingerprint === fp);
      if (!item) return;
      const nextVal = !item.bookmarked;
      item.bookmarked = nextVal;
      renderAll();
      try {
        await api.updateOpportunityState(fp, { bookmarked: nextVal });
        showToast(nextVal ? "已加入我的收藏夹" : "已取消收藏");
      } catch (err) {
        showToast(err.message || "收藏保存失败");
      }
    };
  });

  document.querySelectorAll("[data-debug-fp]").forEach((btn) => {
    btn.onclick = (e) => {
      e.stopPropagation();
      jumpToSandboxWithOpp(btn.dataset.debugFp);
    };
  });

  document.querySelectorAll("[data-studio-fp]").forEach((btn) => {
    btn.onclick = (e) => {
      e.stopPropagation();
      jumpToStudioWithOpp(btn.dataset.studioFp);
    };
  });

  document.querySelectorAll("[data-opp-fp]").forEach((card) => {
    card.onclick = () => {
      const fp = card.dataset.oppFp;
      const item =
        (state.marketplace.items || []).find((o) => o.fingerprint === fp) ||
        (state.report?.opportunities || []).find((o) => o.fingerprint === fp);
      if (item) openMarketplaceDrawer(item);
    };
  });
}

function openDrawer(title, innerHtml) {
  document.getElementById("drawer-header-title").textContent = title;
  document.getElementById("drawer-body-content").innerHTML = innerHtml;
  document.getElementById("drawer-backdrop").classList.add("open");
  document.getElementById("detail-drawer").classList.add("open");
}

function closeDrawer() {
  document.getElementById("drawer-backdrop").classList.remove("open");
  document.getElementById("detail-drawer").classList.remove("open");
}

function openMarketplaceDrawer(item) {
  const stageMeta = STAGE_BADGES[item.stage] || STAGE_BADGES.L0_CANDIDATE;
  const hasPassProof = (item.pass_count || 0) > 0 || (item.latest_experiment && item.latest_experiment.passed);

  const stepsHtml = (item.workflow_steps || [])
    .map((st) => {
      const modeTag =
        st.automation_mode === "全自动"
          ? "tag-emerald"
          : st.automation_mode === "人工卡点确认"
          ? "tag-amber"
          : "tag-cobalt";
      return `
        <div class="sop-step">
          <div class="sop-num mono">${st.step}</div>
          <div style="flex:1;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:3px;">
              <strong style="font-size:14px;">${esc(st.stage)}</strong>
              <span class="tag ${modeTag}">${esc(st.automation_mode)}</span>
            </div>
            <div style="font-size:13.5px;color:var(--ink-secondary);">${esc(st.action)}</div>
          </div>
        </div>
      `;
    })
    .join("");

  const mvpHtml = (item.mvp_48h_plan || []).map((x) => `<li style="margin-bottom:7px;">${esc(x)}</li>`).join("");
  const risksHtml = (item.risk_warnings || []).map((x) => `<li>${esc(x)}</li>`).join("");
  const historyHtml = (item.transition_history || [])
    .slice()
    .reverse()
    .map(
      (tx) => `
      <div style="padding:7px 0;border-bottom:1px solid var(--border-hairline);font-size:12.5px;">
        <div><strong>${esc((STAGE_BADGES[tx.to_stage] || {}).label || tx.to_stage)}</strong> · <span class="mono" style="color:var(--ink-muted);">${esc(tx.timestamp)}</span></div>
        <div style="color:var(--ink-secondary);margin-top:2px;">${esc(tx.reason)}</div>
      </div>`
    )
    .join("");

  const sddSectionHtml = item.sdd_spec_draft
    ? `
      <div class="detail-section">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <h4 style="margin:0;">openSDD 工程立项规格书草案 (L1-FEATURE_SPEC.md)</h4>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-copy-sdd-spec">复制 Markdown</button>
        </div>
        <div class="artifact-preview-frame" style="max-height:260px;overflow-y:auto;">
          <pre class="code-block-pre" id="drawer-sdd-spec-text">${esc(item.sdd_spec_draft)}</pre>
        </div>
      </div>`
    : "";

  const mergedTitlesHtml =
    (item.merged_titles || []).length > 0
      ? `<div style="background:var(--bg-subtle);border-radius:var(--radius-sm);padding:9px 12px;margin-bottom:14px;font-size:12.5px;color:var(--ink-secondary);">
           <strong>已归并同源方案（共印证 ${item.report_occurrences || 1} 期）：</strong>
           ${item.merged_titles.map((t) => `「${esc(t)}」`).join("、")}
         </div>`
      : "";

  const cv = ensureClientCommercialValuation(item);
  const verdictMeta = VERDICT_BADGES[cv.strategic_verdict] || VERDICT_BADGES["精准小切口试单"];

  const html = `
    <div class="badge-group" style="margin-bottom:10px;">
      <span class="tag ${stageMeta.cls}">${esc(stageMeta.label)}</span>
      <span class="tag tag-cobalt">Tier ${esc(item.value_tier || "B")} · 综合价值 ${item.composite_value_score ?? item.roi_score}</span>
      <span class="tag ${verdictMeta.cls} mono">CVI ${cv.cvi_score} · ${esc(cv.strategic_verdict)}</span>
      <span class="tag tag-neutral">${esc(item.track_name)}</span>
      ${
        (item.report_occurrences || 1) > 1
          ? `<span class="tag tag-emerald mono">跨期印证 ${item.report_occurrences} 次</span>`
          : ""
      }
    </div>

    <h3 style="margin:0 0 8px;font-size:19px;line-height:1.35;">${esc(item.title)}</h3>
    <p style="margin:0 0 14px;font-size:14px;color:var(--ink-secondary);">${esc(item.tagline)}</p>
    ${mergedTitlesHtml}

    <!-- Stage Funnel Action Controls -->
    <div style="background:var(--bg-elevated);border:1px solid var(--border-hairline);border-radius:var(--radius-md);padding:12px 14px;margin-bottom:16px;">
      <div style="font-size:12.5px;font-weight:700;margin-bottom:8px;">机会市场阶段门禁流转与商业投产操作</div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        <button type="button" class="btn btn-secondary btn-sm" id="drawer-btn-open-sandbox">
          进入沙箱调试台
        </button>
        <button type="button" class="btn btn-emerald btn-sm" id="drawer-btn-open-studio">
          打开投产工坊 (.zip / 实盘记账)
        </button>
        <button
          type="button"
          class="btn btn-primary btn-sm"
          id="drawer-btn-promote-l3"
          ${!hasPassProof ? 'title="需先通过沙箱实验方可解锁"' : ""}
        >
          晋升 L3 高价值投入 (生成 openSDD 规格)
        </button>
        <button type="button" class="btn btn-secondary btn-sm" id="drawer-btn-falsify">
          打入证伪淘汰库
        </button>
      </div>
      ${
        !hasPassProof
          ? `<div style="font-size:12px;color:var(--amber-700);margin-top:8px;">
               🔒 门禁提示：当前机会尚无通过的沙箱实测记录，直接点击晋升将被门禁拦截（需先运行沙箱验证可行）。
             </div>`
          : ""
      }
    </div>

    ${sddSectionHtml}

    <div class="opp-metrics-grid" style="grid-template-columns:repeat(2,1fr);gap:10px;">
      <div class="opp-metric-cell">
        <span class="opp-metric-label">预估单管线月收益</span>
        <span class="opp-metric-val highlight" style="white-space:normal;">${esc(item.expected_monthly_revenue)}</span>
      </div>
      <div class="opp-metric-cell">
        <span class="opp-metric-label">启动成本 & 毛利率</span>
        <span class="opp-metric-val" style="white-space:normal;">${esc(item.startup_cost)} · 毛利 ${esc(item.gross_margin)}</span>
      </div>
      <div class="opp-metric-cell">
        <span class="opp-metric-label">预估回本周期</span>
        <span class="opp-metric-val" style="white-space:normal;">${esc(item.payback_period)}</span>
      </div>
      <div class="opp-metric-cell">
        <span class="opp-metric-label">自动化率 & 落地难度</span>
        <span class="opp-metric-val mono">${item.automation_rate}% · ${item.difficulty_score}/10 (${esc(item.difficulty_level)})</span>
      </div>
    </div>

    <div class="breakthrough-callout" style="margin-top:12px;">
      <strong>唯一人工卡点：</strong>${esc(item.human_checkpoint)}
    </div>

    <div class="detail-section">
      <h4>战略层、五维权威商业价值研判与黄金垂域切口（MIT × ODI × Reforge × Simon-Kucher）</h4>
      ${renderCommercialValuationHtml(item)}
    </div>

    <div class="detail-section">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px;margin-bottom:8px;">
        <h4 style="margin:0;">零、七阶端到端商业用户旅程全景（开户 → 认证 → 载体 → 收款账期 → 交付 → Feedback → 迭代）</h4>
        <span class="tag tag-cobalt mono" id="drawer-journey-progress-badge">就绪 ${
          api.getJourneyChecklistState(item.fingerprint).completed_count
        } / 7 阶 (${api.getJourneyChecklistState(item.fingerprint).progress_pct}%)</span>
      </div>
      <div id="drawer-journey-stages-box" class="journey-stages-list">${renderUserJourneyStagesHtml(item, "drawer-uj")}</div>
    </div>

    <div class="detail-section">
      <h4>一、自动化交付流水线拆解 (SOP)</h4>
      <div style="background:var(--bg-elevated);padding:4px 14px;border-radius:var(--radius-md);">${stepsHtml}</div>
    </div>

    <div class="detail-section">
      <h4>二、48 小时最小闭环验证清单 (MVP)</h4>
      <ol style="margin:0;padding-left:20px;font-size:13.8px;color:var(--ink-secondary);line-height:1.65;">${mvpHtml}</ol>
    </div>

    <div class="detail-section">
      <h4>三、平台风控与避坑红线</h4>
      <div class="risk-box"><ul>${risksHtml}</ul></div>
    </div>

    ${
      historyHtml
        ? `<div class="detail-section">
             <h4>四、机会市场流转审计记录</h4>
             <div>${historyHtml}</div>
           </div>`
        : ""
    }

    <div class="detail-section" style="padding-top:16px;border-top:1px solid var(--border-hairline);">
      <h4>个人实操备忘</h4>
      <div class="form-grid" style="gap:10px;">
        <textarea id="drawer-opp-note" class="textarea-control" rows="2" placeholder="记录实验调试心得、账号或渠道测试反馈...">${esc(item.user_note || "")}</textarea>
        <button type="button" class="btn btn-primary" id="drawer-opp-save">保存备忘</button>
      </div>
    </div>
  `;

  openDrawer("机会市场档案与 SDD 立项流转", html);

  bindUserJourneyCheckboxes(document.getElementById("drawer-journey-stages-box"), (nextState) => {
    const drawerBadge = document.getElementById("drawer-journey-progress-badge");
    if (drawerBadge) {
      drawerBadge.textContent = `就绪 ${nextState.completed_count} / 7 阶 (${nextState.progress_pct}%)`;
    }
    if (state.studioSelectedFp === item.fingerprint) {
      renderStudioJourneyPanel(item);
    }
  });

  document.getElementById("drawer-btn-open-sandbox").onclick = () => {
    closeDrawer();
    jumpToSandboxWithOpp(item.fingerprint);
  };

  document.getElementById("drawer-btn-open-studio").onclick = () => {
    closeDrawer();
    jumpToStudioWithOpp(item.fingerprint);
  };

  document.getElementById("drawer-btn-promote-l3").onclick = async () => {
    try {
      const res = await api.transitionMarketplaceStage(
        item.fingerprint,
        "L3_HIGH_VALUE",
        "实测验证可行且高价值复核通过，晋升 L3 高价值重点投入阶段"
      );
      state.marketplace = await api.getMarketplace();
      renderAll();
      openMarketplaceDrawer(res.opportunity);
      showToast("成功晋升 L3 高价值重点投入阶段，已自动生成 openSDD 立项规格书！");
    } catch (err) {
      showToast(err.message);
    }
  };

  document.getElementById("drawer-btn-falsify").onclick = async () => {
    const reasonInput = document.getElementById("drawer-opp-note").value.trim();
    try {
      const res = await api.transitionMarketplaceStage(
        item.fingerprint,
        "FALSIFIED",
        reasonInput || "经评估投入产出比或风控条件不可行，归入证伪淘汰库"
      );
      state.marketplace = await api.getMarketplace();
      renderAll();
      openMarketplaceDrawer(res.opportunity);
      showToast("已移入证伪淘汰库，后续 Agent 2 将自动规避该方向");
    } catch (err) {
      showToast(err.message);
    }
  };

  const copyBtn = document.getElementById("btn-copy-sdd-spec");
  if (copyBtn) {
    copyBtn.onclick = async () => {
      await safeCopyText(item.sdd_spec_draft);
      showToast("openSDD 规格书 Markdown 已复制到剪贴板！");
    };
  }

  document.getElementById("drawer-opp-save").onclick = async () => {
    const newNote = document.getElementById("drawer-opp-note").value;
    item.user_note = newNote;
    await api.updateOpportunityState(item.fingerprint, { user_note: newNote });
    showToast("实操备忘已保存");
  };
}

function buildClientEmailPreviewHtml(rep) {
  const sum = state.ledgerSummary || {
    monthly_target_yuan: 15000,
    month_net_profit_yuan: 0,
    target_progress_pct: 0,
    proven_winner_count: 0,
    stop_loss_warning_count: 0,
  };
  const target = Number(sum.monthly_target_yuan || 15000);
  const net = Number(sum.month_net_profit_yuan || 0);
  const gap = Math.max(0, +(target - net).toFixed(2));
  const pct = Number(sum.target_progress_pct || 0);

  const survivalBlock = `
    <div style="margin:0 0 16px;padding:13px 14px;background:#FFF;border:1px solid #D9E6DF;border-left:4px solid #176B4A;border-radius:10px;">
      <div style="font-size:12px;font-weight:700;color:#176B4A;margin-bottom:8px;">
        超级个体月度生存现金流记分牌（目标 ${fmtMoney(target)}）
      </div>
      <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;table-layout:fixed;font-size:12.5px;">
        <tr>
          <td style="width:50%;padding:5px 6px 5px 0;vertical-align:top;">
            <div style="color:#6E6B64;">本月实盘净利</div>
            <div style="font-size:15px;font-weight:800;color:#176B4A;">${fmtMoney(net)} (${pct}%)</div>
          </td>
          <td style="width:50%;padding:5px 0 5px 6px;vertical-align:top;">
            <div style="color:#6E6B64;">距月度生存线差额</div>
            <div style="font-size:15px;font-weight:800;color:#141413;">${gap > 0 ? fmtMoney(gap) : "已达成 🎉"}</div>
          </td>
        </tr>
        <tr>
          <td style="width:50%;padding:5px 6px 0 0;vertical-align:top;">
            <div style="color:#6E6B64;">实盘盈利赢家</div>
            <div style="font-weight:700;color:#176B4A;">${sum.proven_winner_count || 0} 个扩品专案</div>
          </td>
          <td style="width:50%;padding:5px 0 0 6px;vertical-align:top;">
            <div style="color:#6E6B64;">止损熔断预警</div>
            <div style="font-weight:700;color:${(sum.stop_loss_warning_count || 0) > 0 ? "#B83227" : "#4A4843"};">${sum.stop_loss_warning_count || 0} 个预警专案</div>
          </td>
        </tr>
      </table>
    </div>`;

  const payableLeads = (rep.raw_signals || [])
    .filter(
      (s) =>
        s.signal_intent === "payable_lead" ||
        s.source_type === "github_bounty" ||
        s.source_type === "hn_demand" ||
        Boolean(s.estimated_payout)
    )
    .slice(0, 5);

  const leadsBlock = payableLeads.length
    ? `<div style="font-size:15px;font-weight:700;margin:0 0 8px;">⚡ 高确定性买单实单线索速递（开信即抢单）</div>
       ${payableLeads
         .map(
           (l) => `
         <div style="padding:12px 13px;border:1px solid #F0DFC2;border-radius:10px;margin-bottom:9px;background:#FFFDF8;">
           <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:4px;">
             <span style="font-size:11.5px;font-weight:700;background:#176B4A;color:#FFF;padding:1px 7px;border-radius:4px;">${esc(l.source_label)}</span>
             ${l.estimated_payout ? `<span style="font-size:11.5px;font-weight:700;background:#FEF3C7;color:#92400E;padding:1px 7px;border-radius:4px;">预算/悬赏 ${esc(l.estimated_payout)}</span>` : ""}
           </div>
           <a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" style="font-size:14px;font-weight:700;color:#141413;text-decoration:none;display:block;margin-bottom:3px;">↗ ${esc(l.title)}</a>
           ${l.summary ? `<div style="font-size:12.5px;color:#4A4843;line-height:1.5;">${esc(l.summary.slice(0, 120))}</div>` : ""}
         </div>`
         )
         .join("")}`
    : "";

  const takeaways = (rep.key_takeaways || [])
    .map((t) => `<li style="margin-bottom:6px;line-height:1.6;">${esc(t)}</li>`)
    .join("");
  const insights = (rep.tech_insights || [])
    .slice(0, 5)
    .map(
      (ins) => `
      <div style="padding:14px;border:1px solid #E6E3DC;border-radius:10px;margin-bottom:10px;background:#FFF;">
        <div style="font-size:12px;font-weight:700;color:#176B4A;margin-bottom:4px;">${esc(ins.layer_code)} · ${esc(ins.layer_name)} (${esc(ins.grade_label)})</div>
        <div style="font-size:15px;font-weight:700;margin-bottom:5px;">${esc(ins.title)}</div>
        <div style="font-size:13px;color:#4A4843;line-height:1.6;">${esc(ins.breakthrough_point)}</div>
      </div>`
    )
    .join("");
  const opps = (rep.opportunities || [])
    .slice(0, 5)
    .map(
      (opp) => `
      <div style="padding:14px;border:1px solid #E6E3DC;border-radius:10px;margin-bottom:10px;background:#FFF;">
        <div style="display:flex;flex-wrap:wrap;gap:6px;justify-content:space-between;align-items:center;margin-bottom:6px;">
          <span style="font-size:12px;font-weight:700;background:#F3F1EC;padding:2px 8px;border-radius:4px;">${esc(opp.track_name)}</span>
          <span style="font-size:12px;font-weight:700;color:#FFF;background:#176B4A;padding:2px 9px;border-radius:99px;">ROI ${opp.roi_score} · 自动化 ${opp.automation_rate}%</span>
        </div>
        <div style="font-size:15.5px;font-weight:700;margin-bottom:5px;">${esc(opp.title)}</div>
        <div style="font-size:13px;color:#176B4A;font-weight:600;">预估月收益：${esc(opp.expected_monthly_revenue)} ｜ 回本：${esc(opp.payback_period)}</div>
      </div>`
    )
    .join("");

  return `<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"></head>
  <body style="margin:0;padding:12px;background:#F4F2ED;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;color:#141413;">
    <div style="background:#141413;color:#FFF;padding:18px;border-radius:12px 12px 0 0;">
      <div style="font-size:11px;letter-spacing:1px;color:#B8B4AA;margin-bottom:4px;">AI OPPORTUNITY RADAR · 实盘经营督办早报预览</div>
      <div style="font-size:18px;font-weight:700;line-height:1.35;">${esc(rep.title)}</div>
      <div style="font-size:12px;color:#D0CCC2;margin-top:6px;">${esc(rep.generated_at)} · ${esc(rep.engine_mode)}</div>
    </div>
    <div style="background:#FAF9F5;padding:16px;border:1px solid #E6E3DC;border-top:none;border-radius:0 0 12px 12px;">
      ${survivalBlock}
      ${leadsBlock}
      <p style="margin:12px 0 10px;font-size:13.5px;line-height:1.65;color:#3D3B37;">${esc(rep.executive_summary)}</p>
      <ul style="margin:0 0 16px;padding-left:18px;font-size:13px;">${takeaways}</ul>
      <div style="font-size:15px;font-weight:700;margin-bottom:8px;">一、Agent 1 新技术分层重点</div>
      ${insights}
      <div style="font-size:15px;font-weight:700;margin:16px 0 8px;">二、Agent 2 自动变现机会榜</div>
      ${opps}
    </div>
  </body></html>`;
}

function openEmailPreviewDrawer() {
  if (!state.report) return;
  if (api.isServerMode) {
    const iframeUrl = `./api/reports/${encodeURIComponent(state.report.id)}/email-preview`;
    openDrawer(
      "定期推送 HTML 邮件排版预览",
      `<div style="font-size:12.5px;color:var(--ink-muted);margin-bottom:10px;">
        以下为实际发送到你邮箱的响应式 HTML 报告渲染效果：
      </div>
      <iframe src="${esc(iframeUrl)}" title="HTML邮件预览" style="width:100%;height:72dvh;border:1px solid var(--border-hairline);border-radius:10px;background:#F4F2ED;"></iframe>`
    );
  } else {
    openDrawer(
      "定期推送 HTML 邮件排版预览",
      `<div style="font-size:12.5px;color:var(--ink-muted);margin-bottom:10px;">
        以下为推送至 QQ 邮箱的响应式 HTML 研报排版预览：
      </div>
      <iframe id="static-email-preview-frame" title="HTML邮件预览" style="width:100%;height:72dvh;border:1px solid var(--border-hairline);border-radius:10px;background:#F4F2ED;"></iframe>`
    );
    const frame = document.getElementById("static-email-preview-frame");
    if (frame) {
      frame.srcdoc = buildClientEmailPreviewHtml(state.report);
    }
  }
}

/* ==========================================================================
   Pipeline Trigger & Settings Management
   ========================================================================== */

async function handleTriggerRun() {
  if (!api.isServerMode) {
    showToast("静态模式下由 GitHub Actions 每日定时运行（也可在仓库 Actions 页手动 Run workflow）");
    return;
  }
  const btn = document.getElementById("btn-trigger-run");
  const banner = document.getElementById("run-progress-banner");
  const textEl = document.getElementById("run-progress-text");
  const pctEl = document.getElementById("run-progress-pct");
  const barEl = document.getElementById("run-progress-bar");

  btn.disabled = true;
  banner.hidden = false;
  textEl.textContent = "正在启动多 Agent 扫描与沙箱自动冒烟管线...";
  pctEl.textContent = "5%";
  barEl.style.width = "5%";

  try {
    const job = await api.triggerRun("manual");
    const runId = job.run_id;

    while (true) {
      await new Promise((r) => setTimeout(r, 900));
      const status = await api.pollRun(runId);
      textEl.textContent = status.message || "多 Agent 协同分析与沙箱验证中...";
      pctEl.textContent = `${status.progress || 20}%`;
      barEl.style.width = `${status.progress || 20}%`;

      if (status.status === "completed") {
        await refreshReportsAndLoad(status.report_id || "latest");
        showToast("新一期研报与机会市场沙箱自动冒烟验证已完成！");
        break;
      }
      if (status.status === "failed") {
        showToast(status.message || "运行失败");
        break;
      }
    }
  } catch (err) {
    showToast(err.message || "触发任务失败");
  } finally {
    btn.disabled = false;
    setTimeout(() => {
      banner.hidden = true;
    }, 1200);
  }
}

async function populateSettingsForm() {
  const modeBadge = document.getElementById("sidebar-mode-badge");
  if (!api.isServerMode) {
    modeBadge.textContent = "GitHub Pages + 浏览器沙箱模式";
    document.getElementById("settings-mode-notice").textContent =
      "当前为 GitHub Pages 静态模式：支持浏览器端实时参数压测与门禁流转演练；定时跑批、云端真机冒烟与邮件/微信推送由 GitHub Actions 自动执行。";
    return;
  }

  modeBadge.textContent = "全栈实时服务模式 (FastAPI v2)";
  const cfg = await api.getSettings();
  if (!cfg) return;

  document.getElementById("cfg-enable-scheduler").checked = cfg.enable_scheduler;
  document.getElementById("cfg-enable-high-roi").checked = cfg.enable_high_roi_alert;
  document.getElementById("cfg-schedule-cron").value = cfg.schedule_cron || "30 8 * * *";
  document.getElementById("cfg-high-roi-threshold").value = cfg.high_roi_threshold || 82;
  document.getElementById("lbl-roi-threshold").textContent = cfg.high_roi_threshold || 82;
  document.getElementById("cfg-public-url").value = cfg.public_app_url || "";

  document.getElementById("cfg-llm-base-url").value = cfg.llm_base_url || "";
  document.getElementById("cfg-llm-model").value = cfg.llm_model || "";
  document.getElementById("lbl-llm-key-status").textContent = cfg.llm_api_key_masked
    ? `(已配置 ${cfg.llm_api_key_masked})`
    : "(未配置，使用内置实时信号引擎)";

  document.getElementById("cfg-email-enabled").checked = cfg.email_enabled;
  document.getElementById("cfg-email-to").value = cfg.email_to || "";
  document.getElementById("cfg-email-from").value = cfg.email_from || "";
  document.getElementById("cfg-smtp-host").value = cfg.smtp_host || "";
  document.getElementById("cfg-smtp-port").value = cfg.smtp_port || 465;
  document.getElementById("cfg-smtp-user").value = cfg.smtp_username || "";

  document.getElementById("lbl-smtp-status").textContent = cfg.has_smtp_password ? "(已保存授权码)" : "";
  document.getElementById("lbl-resend-status").textContent = cfg.has_resend_api_key ? "(已配置)" : "";
  document.getElementById("lbl-serverchan-status").textContent = cfg.serverchan_enabled ? "(已启用)" : "";
  document.getElementById("lbl-pushplus-status").textContent = cfg.pushplus_enabled ? "(已启用)" : "";
  document.getElementById("lbl-feishu-status").textContent = cfg.feishu_enabled ? "(已启用)" : "";
  document.getElementById("lbl-wecom-status").textContent = cfg.wecom_enabled ? "(已启用)" : "";
  document.getElementById("lbl-dingtalk-status").textContent = cfg.dingtalk_enabled ? "(已启用)" : "";
}

async function handleSaveSettings() {
  const secretOrKeep = (id) => {
    const val = document.getElementById(id).value.trim();
    return val ? val : "__KEEP__";
  };

  const payload = {
    enable_scheduler: document.getElementById("cfg-enable-scheduler").checked,
    enable_high_roi_alert: document.getElementById("cfg-enable-high-roi").checked,
    schedule_cron: document.getElementById("cfg-schedule-cron").value.trim(),
    high_roi_threshold: Number(document.getElementById("cfg-high-roi-threshold").value),
    public_app_url: document.getElementById("cfg-public-url").value.trim(),
    llm_base_url: document.getElementById("cfg-llm-base-url").value.trim(),
    llm_model: document.getElementById("cfg-llm-model").value.trim(),
    llm_api_key: secretOrKeep("cfg-llm-api-key"),
    email_enabled: document.getElementById("cfg-email-enabled").checked,
    email_to: document.getElementById("cfg-email-to").value.trim(),
    email_from: document.getElementById("cfg-email-from").value.trim(),
    smtp_host: document.getElementById("cfg-smtp-host").value.trim(),
    smtp_port: Number(document.getElementById("cfg-smtp-port").value || 465),
    smtp_username: document.getElementById("cfg-smtp-user").value.trim(),
    smtp_password: secretOrKeep("cfg-smtp-pass"),
    resend_api_key: secretOrKeep("cfg-resend-key"),
    serverchan_sendkey: secretOrKeep("cfg-serverchan-key"),
    pushplus_token: secretOrKeep("cfg-pushplus-token"),
    feishu_webhook_url: secretOrKeep("cfg-feishu-url"),
    wecom_webhook_url: secretOrKeep("cfg-wecom-url"),
    dingtalk_webhook_url: secretOrKeep("cfg-dingtalk-url"),
  };

  try {
    await api.saveSettings(payload);
    [
      "cfg-llm-api-key",
      "cfg-smtp-pass",
      "cfg-resend-key",
      "cfg-serverchan-key",
      "cfg-pushplus-token",
      "cfg-feishu-url",
      "cfg-wecom-url",
      "cfg-dingtalk-url",
    ].forEach((id) => {
      document.getElementById(id).value = "";
    });
    await populateSettingsForm();
    showToast("配置已保存并热重载定时任务！");
  } catch (err) {
    showToast(err.message || "配置保存失败");
  }
}

async function handleTestNotification() {
  const btn = document.getElementById("btn-test-notify");
  btn.disabled = true;
  try {
    const res = await api.sendTestNotification();
    showToast(res.message || "测试推送完成");
  } catch (err) {
    showToast(err.message || "测试推送失败");
  } finally {
    btn.disabled = false;
  }
}

/* ==========================================================================
   Initialization & Event Wiring
   ========================================================================== */

async function refreshReportsAndLoad(targetId = "latest") {
  const [reportsList, report, marketplace, presets, ledgerSummary, , , , beachheadPatrol, omnichannelReport, acquisitionKit] = await Promise.all([
    api.getReportsList(),
    api.getReport(targetId),
    api.getMarketplace(),
    api.getSandboxPresets(),
    api.getLedgerSummary().catch(() => null),
    api.exportLeadsCrmJsonPayload().catch(() => null),
    api.getCloudDeliveries().catch(() => null),
    api.getFeedbacks().catch(() => null),
    api.getBeachheadPatrol().catch(() => null),
    api.getOmnichannelPackages().catch(() => null),
    api.getAcquisitionKit().catch(() => null),
  ]);

  state.reportsList = reportsList;
  state.report = report;
  state.marketplace = marketplace;
  state.sandboxPresets = presets;
  if (ledgerSummary) state.ledgerSummary = ledgerSummary;
  if (beachheadPatrol) state.beachheadPatrol = beachheadPatrol;
  if (omnichannelReport) state.omnichannelReport = omnichannelReport;
  if (acquisitionKit) state.acquisitionKit = acquisitionKit;

  const sel = document.getElementById("select-report-history");
  if (state.reportsList.length) {
    sel.innerHTML = state.reportsList
      .map((r, idx) => {
        const em = r.engine_mode || "";
        const m = em.match(/\(([^)]+)\)/);
        const engineTag = em.includes("LLM") ? ` · ${m ? m[1] : "LLM"}` : "";
        return `<option value="${esc(r.id)}">${idx === 0 ? "最新 · " : ""}${esc(r.generated_at)} (${r.opportunity_count}个机会${esc(engineTag)})</option>`;
      })
      .join("");
  }
  if (state.report && sel.querySelector(`option[value="${state.report.id}"]`)) {
    sel.value = state.report.id;
  }
  renderAll();
}

function setupPwaInstall() {
  if (window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true) {
    document.getElementById("pwa-installed-badge").hidden = false;
  }
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    state.deferredInstallPrompt = e;
    const installBtn = document.getElementById("btn-install-pwa");
    installBtn.hidden = false;
    installBtn.onclick = async () => {
      if (!state.deferredInstallPrompt) return;
      state.deferredInstallPrompt.prompt();
      await state.deferredInstallPrompt.userChoice;
      state.deferredInstallPrompt = null;
      installBtn.hidden = true;
    };
  });

  if ("serviceWorker" in navigator) {
    const isLocalLoopback =
      window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost";
    if (isLocalLoopback) {
      navigator.serviceWorker
        .getRegistrations()
        .then((regs) => regs.forEach((r) => r.unregister()))
        .catch(() => {});
    } else {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    }
  }
}

function wireEvents() {
  document.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.getElementById("jump-all-opps").onclick = () => switchTab("opportunities");
  document.getElementById("jump-all-insights").onclick = () => switchTab("insights");

  // Survival Flywheel Strip controls
  document.getElementById("btn-edit-survival-target").onclick = openSurvivalTargetDrawer;
  document.getElementById("btn-jump-studio-ledger").onclick = () => jumpToStudioWithOpp();

  document.getElementById("btn-trigger-run").onclick = handleTriggerRun;
  document.getElementById("btn-email-preview").onclick = openEmailPreviewDrawer;

  document.getElementById("select-report-history").onchange = async (e) => {
    try {
      state.report = await api.getReport(e.target.value);
      renderAll();
      showToast(`已切换至 ${state.report.generated_at} 研报`);
    } catch (err) {
      showToast(err.message || "加载历史研报失败");
    }
  };

  // Agent 1 Layer stepper & Grade chips
  document.querySelectorAll(".stack-step-btn").forEach((btn) => {
    btn.onclick = () => {
      const layer = btn.dataset.layer;
      state.selectedLayer = state.selectedLayer === layer ? "ALL" : layer;
      document.querySelectorAll(".stack-step-btn").forEach((b) =>
        b.classList.toggle("active", b.dataset.layer === state.selectedLayer)
      );
      renderInsightsTab();
    };
  });

  document.querySelectorAll("#grade-filter-bar .chip").forEach((chip) => {
    chip.onclick = () => {
      const grade = chip.dataset.grade;
      state.selectedGrade = grade;
      if (grade === "ALL") {
        state.selectedLayer = "ALL";
        document.querySelectorAll(".stack-step-btn").forEach((b) => b.classList.remove("active"));
      }
      document.querySelectorAll("#grade-filter-bar .chip").forEach((c) =>
        c.classList.toggle("active", c.dataset.grade === grade)
      );
      renderInsightsTab();
    };
  });

  // Marketplace 5-stage Funnel bar
  document.querySelectorAll("#market-funnel-bar .funnel-step-btn").forEach((btn) => {
    btn.onclick = () => {
      state.selectedStage = btn.dataset.stage;
      document.querySelectorAll("#market-funnel-bar .funnel-step-btn").forEach((b) =>
        b.classList.toggle("active", b.dataset.stage === state.selectedStage)
      );
      renderMarketplaceTab();
      bindDynamicCardEvents();
    };
  });

  // Marketplace Value Tier chips
  document.querySelectorAll("#tier-filter-bar .chip").forEach((chip) => {
    chip.onclick = () => {
      state.selectedTier = chip.dataset.tier;
      document.querySelectorAll("#tier-filter-bar .chip").forEach((c) =>
        c.classList.toggle("active", c.dataset.tier === state.selectedTier)
      );
      renderMarketplaceTab();
      bindDynamicCardEvents();
    };
  });

  document.getElementById("select-track-filter").onchange = (e) => {
    state.selectedTrack = e.target.value;
    renderMarketplaceTab();
    bindDynamicCardEvents();
  };

  document.getElementById("input-opp-search").oninput = (e) => {
    state.oppSearch = e.target.value;
    renderMarketplaceTab();
    bindDynamicCardEvents();
  };

  // Dual-Mode Workbench Switcher (Sandbox vs Execution Studio & Ledger)
  document.getElementById("btn-mode-sandbox").onclick = () => switchWorkbenchMode("sandbox");
  document.getElementById("btn-mode-studio").onclick = () => switchWorkbenchMode("studio");

  // Sandbox Workbench controls
  document.getElementById("select-sandbox-opp").onchange = (e) => {
    state.sandboxSelectedFp = e.target.value;
    renderSandboxTab();
  };
  document.getElementById("btn-run-sandbox").onclick = handleRunSandbox;
  document.getElementById("btn-stress-fail-params").onclick = fillStressFailureParams;
  document.getElementById("btn-reset-default-params").onclick = resetDefaultSandboxParams;

  // Execution Studio & Live Ledger controls
  document.getElementById("select-studio-opp").onchange = (e) => {
    state.studioSelectedFp = e.target.value;
    renderStudioSubpanel();
  };
  document.getElementById("btn-download-studio-zip").onclick = handleDownloadStudioZip;
  document.getElementById("btn-copy-studio-file").onclick = async () => {
    const pkg = state.currentStudioPkg;
    const files = pkg?.files || [];
    const cur = files[Math.min(state.selectedStudioFileIdx, Math.max(0, files.length - 1))];
    if (!cur) return;
    await safeCopyText(cur.content || "");
    showToast(`已复制 ${cur.path || cur.relative_path} 内容到剪贴板！`);
  };
  document.getElementById("ledger-entry-type").onchange = (e) => {
    const t = e.target.value;
    const amtInput = document.getElementById("ledger-amount");
    const wrap = document.getElementById("ledger-amount-wrap");
    if (t === "attempt") {
      amtInput.value = "0";
      amtInput.disabled = true;
      wrap.style.opacity = "0.55";
    } else {
      amtInput.disabled = false;
      wrap.style.opacity = "1";
      if (Number(amtInput.value) === 0) amtInput.value = t === "revenue" ? "199" : "3.5";
    }
  };
  document.getElementById("form-live-ledger").onsubmit = handleSubmitLedgerEntry;
  document.getElementById("btn-export-ledger-json").onclick = handleExportLedgerJson;
  document.getElementById("btn-import-ledger-json").onclick = () => {
    document.getElementById("input-import-ledger-file").click();
  };
  document.getElementById("input-import-ledger-file").onchange = handleImportLedgerFile;
  document.getElementById("btn-cloud-sync-ledger").onclick = openCloudLedgerSyncDrawer;
  document.getElementById("btn-run-studio-exec").onclick = handleRunStudioLiveExec;
  const cloudExecBtn = document.getElementById("btn-cloud-deepseek-exec");
  if (cloudExecBtn) cloudExecBtn.onclick = openCloudDeepSeekDeliveryDrawer;
  document.getElementById("btn-download-exec-artifact").onclick = handleDownloadLiveExecArtifact;
  document.getElementById("btn-copy-proof-pitch").onclick = handleCopyProofPitch;
  const fbkForm = document.getElementById("form-studio-feedback");
  if (fbkForm) fbkForm.onsubmit = handleSubmitStudioFeedback;

  // Drawer close
  document.getElementById("drawer-close-btn").onclick = closeDrawer;
  document.getElementById("drawer-backdrop").onclick = closeDrawer;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });

  // Settings
  document.getElementById("cfg-high-roi-threshold").oninput = (e) => {
    document.getElementById("lbl-roi-threshold").textContent = e.target.value;
  };
  document.querySelectorAll(".llm-preset-btn").forEach((btn) => {
    btn.onclick = () => {
      document.getElementById("cfg-llm-base-url").value = btn.dataset.url;
      document.getElementById("cfg-llm-model").value = btn.dataset.model;
      showToast(`已填入 ${btn.textContent.replace("预设: ", "")} 接口配置`);
    };
  });
  document.getElementById("btn-save-settings").onclick = handleSaveSettings;
  document.getElementById("btn-test-notify").onclick = handleTestNotification;
}

async function bootstrap() {
  wireEvents();
  setupPwaInstall();
  await api.detectMode();
  await populateSettingsForm();
  try {
    await refreshReportsAndLoad("latest");
  } catch (err) {
    document.getElementById("overview-report-title").textContent = "等待首次生成研报";
    document.getElementById("overview-exec-summary").textContent =
      err.message || "请点击右上角「立即运行洞察」生成首份报告。";
  }
}

bootstrap();
