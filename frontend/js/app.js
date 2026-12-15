import { RadarApiClient } from "./api.js";

const api = new RadarApiClient();

const state = {
  activeTab: "overview",
  report: null,
  reportsList: [],
  selectedLayer: "ALL",
  selectedGrade: "ALL",
  selectedTrack: "ALL",
  oppSort: "roi_desc",
  oppSearch: "",
  deferredInstallPrompt: null,
};

const STATUS_LABELS = {
  new: "待评估",
  evaluating: "调研准备中",
  running: "试跑验证中",
  validated: "已跑通变现",
  archived: "暂缓归档",
};

function esc(str) {
  const div = document.createElement("div");
  div.textContent = str == null ? "" : String(str);
  return div.innerHTML;
}

let toastTimer = null;
function showToast(msg) {
  const el = document.getElementById("app-toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("visible"), 3000);
}

/* ==========================================================================
   Navigation & Tab Switching
   ========================================================================== */

function switchTab(tabName) {
  state.activeTab = tabName;
  for (const name of ["overview", "insights", "opportunities", "settings"]) {
    const panel = document.getElementById(`panel-${name}`);
    if (panel) panel.hidden = name !== tabName;
  }
  document.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  window.scrollTo({ top: 0, behavior: "smooth" });
}

/* ==========================================================================
   Rendering: Overview, Agent 1 Insights, Agent 2 Monetization
   ========================================================================== */

function renderAll() {
  const rep = state.report;
  if (!rep) return;

  document.getElementById("report-time-label").textContent = `发布于 ${rep.generated_at}`;
  document.getElementById("engine-mode-label").textContent = rep.engine_mode;

  const totalSignals = Object.values(rep.source_stats || {}).reduce((a, b) => a + b, 0) || (rep.raw_signals || []).length;
  document.getElementById("kpi-signals").textContent = totalSignals;
  document.getElementById("kpi-insights").textContent = (rep.tech_insights || []).length;
  document.getElementById("kpi-high-roi").textContent = rep.high_roi_count ?? 0;
  document.getElementById("kpi-automation").textContent = `${rep.avg_automation_rate ?? 0}%`;

  document.getElementById("overview-report-title").textContent = rep.title;
  document.getElementById("overview-exec-summary").textContent = rep.executive_summary;

  const takeawaysEl = document.getElementById("overview-takeaways");
  takeawaysEl.innerHTML = (rep.key_takeaways || [])
    .map((item) => `<li>${esc(item)}</li>`)
    .join("");

  // Overview Top 3 High-ROI Opportunities
  const topOpps = [...(rep.opportunities || [])].sort((a, b) => b.roi_score - a.roi_score).slice(0, 3);
  document.getElementById("overview-top-opps").innerHTML = topOpps.map(renderOpportunityCardHtml).join("");

  // Overview S-grade Tech Insights
  const topInsights = (rep.tech_insights || []).filter((i) => i.grade === "S").slice(0, 3);
  document.getElementById("overview-top-insights").innerHTML = topInsights.map(renderInsightCardHtml).join("");

  // Raw Signals sample
  const signals = (rep.raw_signals || []).slice(0, 8);
  document.getElementById("raw-signal-count-label").textContent = `展示前 ${signals.length} 条实时抓取源`;
  document.getElementById("overview-raw-signals").innerHTML = signals
    .map(
      (sig) => `
      <div style="padding:9px 0;border-bottom:1px solid var(--border-hairline);display:flex;justify-content:space-between;gap:10px;align-items:baseline;">
        <div style="min-width:0;">
          <span class="tag tag-neutral" style="margin-right:6px;">${esc(sig.source_label)}</span>
          <a href="${esc(sig.url)}" target="_blank" rel="noopener noreferrer" class="source-link" style="font-size:13.5px;font-weight:600;white-space:normal;">
            ${esc(sig.title)}
          </a>
        </div>
        <span class="mono" style="font-size:11.5px;color:var(--ink-muted);flex-shrink:0;">${esc(sig.metrics)}</span>
      </div>`
    )
    .join("");

  renderInsightsTab();
  renderOpportunitiesTab();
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

function renderOpportunityCardHtml(opp) {
  const roiClass = opp.roi_score >= 85 ? "tag-amber" : "tag-emerald";
  const statusText = STATUS_LABELS[opp.user_status] || "待评估";
  const platformsHtml = (opp.target_platforms || [])
    .slice(0, 3)
    .map((p) => `<span class="platform-pill">${esc(p)}</span>`)
    .join("");

  return `
    <article class="opp-card" data-opp-fp="${esc(opp.fingerprint)}">
      <div class="badge-row">
        <div class="badge-group">
          <span class="tag tag-cobalt">${esc(opp.track_name)}</span>
          <span class="tag ${roiClass} mono">综合 ROI ${opp.roi_score}</span>
          ${opp.user_status && opp.user_status !== "new" ? `<span class="tag tag-neutral">${esc(statusText)}</span>` : ""}
        </div>
        <button
          type="button"
          class="bookmark-btn ${opp.bookmarked ? "saved" : ""}"
          data-bookmark-fp="${esc(opp.fingerprint)}"
          aria-label="收藏该变现机会"
        >
          <span>${opp.bookmarked ? "★ 已收藏" : "☆ 收藏"}</span>
        </button>
      </div>

      <h3 class="card-title">${esc(opp.title)}</h3>
      <p class="card-body-text">${esc(opp.tagline)}</p>

      <div class="opp-metrics-grid">
        <div class="opp-metric-cell">
          <span class="opp-metric-label">预估单管线月收益</span>
          <span class="opp-metric-val highlight">${esc(opp.expected_monthly_revenue)}</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">自动化率 / 难度</span>
          <span class="opp-metric-val mono">${opp.automation_rate}% · ${opp.difficulty_score}/10 (${esc(opp.difficulty_level)})</span>
        </div>
        <div class="opp-metric-cell">
          <span class="opp-metric-label">回本周期 / 启动成本</span>
          <span class="opp-metric-val">${esc(opp.payback_period)} · ${esc(opp.startup_cost)}</span>
        </div>
      </div>

      <div class="opp-card-footer">
        <div class="platform-pills">${platformsHtml}</div>
        <span style="font-weight:600;color:var(--cobalt-700);flex-shrink:0;">查看 48h 闭环 SOP →</span>
      </div>
    </article>
  `;
}

function renderInsightsTab() {
  const rep = state.report;
  if (!rep) return;
  let list = [...(rep.tech_insights || [])];
  if (state.selectedLayer !== "ALL") {
    list = list.filter((i) => i.layer === state.selectedLayer);
  }
  if (state.selectedGrade !== "ALL") {
    list = list.filter((i) => i.grade === state.selectedGrade);
  }
  const container = document.getElementById("insights-list-container");
  if (!list.length) {
    container.innerHTML = `<div class="editorial-card" style="text-align:center;color:var(--ink-muted);">当前筛选条件下暂无对应技术洞察，点击上方按钮可重置筛选。</div>`;
    return;
  }
  container.innerHTML = list.map(renderInsightCardHtml).join("");
}

function renderOpportunitiesTab() {
  const rep = state.report;
  if (!rep) return;
  let list = [...(rep.opportunities || [])];

  if (state.selectedTrack === "BOOKMARKED") {
    list = list.filter((o) => o.bookmarked);
  } else if (state.selectedTrack !== "ALL") {
    list = list.filter((o) => o.track === state.selectedTrack);
  }

  if (state.oppSearch.trim()) {
    const q = state.oppSearch.trim().toLowerCase();
    list = list.filter(
      (o) =>
        o.title.toLowerCase().includes(q) ||
        o.tagline.toLowerCase().includes(q) ||
        (o.target_platforms || []).some((p) => p.toLowerCase().includes(q))
    );
  }

  if (state.oppSort === "roi_desc") {
    list.sort((a, b) => b.roi_score - a.roi_score);
  } else if (state.oppSort === "diff_asc") {
    list.sort((a, b) => a.difficulty_score - b.difficulty_score || b.roi_score - a.roi_score);
  } else if (state.oppSort === "auto_desc") {
    list.sort((a, b) => b.automation_rate - a.automation_rate);
  }

  const container = document.getElementById("opportunities-list-container");
  if (!list.length) {
    container.innerHTML = `<div class="editorial-card" style="text-align:center;color:var(--ink-muted);">没有匹配当前筛选条件的变现机会。</div>`;
    return;
  }
  container.innerHTML = list.map(renderOpportunityCardHtml).join("");
}

function bindDynamicCardEvents() {
  // Bookmark toggle buttons
  document.querySelectorAll("[data-bookmark-fp]").forEach((btn) => {
    btn.onclick = async (e) => {
      e.stopPropagation();
      const fp = btn.dataset.bookmarkFp;
      const opp = (state.report?.opportunities || []).find((o) => o.fingerprint === fp);
      if (!opp) return;
      const nextVal = !opp.bookmarked;
      opp.bookmarked = nextVal;
      renderAll();
      try {
        await api.updateOpportunityState(fp, { bookmarked: nextVal });
        showToast(nextVal ? "已加入我的收藏夹" : "已取消收藏");
      } catch (err) {
        showToast(err.message || "收藏保存失败");
      }
    };
  });

  // Opportunity cards -> open SOP detail drawer
  document.querySelectorAll("[data-opp-fp]").forEach((card) => {
    card.onclick = () => {
      const fp = card.dataset.oppFp;
      const opp = (state.report?.opportunities || []).find((o) => o.fingerprint === fp);
      if (opp) openOpportunityDrawer(opp);
    };
  });
}

/* ==========================================================================
   Slide-Up / Right Drawer: Full Opportunity SOP & Email HTML Preview
   ========================================================================== */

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

function openOpportunityDrawer(opp) {
  const linkedInsights = (state.report?.tech_insights || []).filter((ins) =>
    (opp.linked_insight_ids || []).includes(ins.id)
  );

  const stepsHtml = (opp.workflow_steps || [])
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

  const mvpHtml = (opp.mvp_48h_plan || []).map((item) => `<li style="margin-bottom:7px;">${esc(item)}</li>`).join("");
  const risksHtml = (opp.risk_warnings || []).map((item) => `<li>${esc(item)}</li>`).join("");
  const techStackHtml = (opp.tech_stack_required || [])
    .map((t) => `<span class="platform-pill">${esc(t)}</span>`)
    .join("");
  const refsHtml = (opp.reference_links || [])
    .map((r) => `<a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer" class="source-link">↗ ${esc(r.title)}</a>`)
    .join("");

  const statusOptions = Object.entries(STATUS_LABELS)
    .map(([val, label]) => `<option value="${val}" ${opp.user_status === val ? "selected" : ""}>${label}</option>`)
    .join("");

  const html = `
    <div class="badge-group" style="margin-bottom:10px;">
      <span class="tag tag-cobalt">${esc(opp.track_name)}</span>
      <span class="tag tag-amber mono">综合 ROI ${opp.roi_score}/100</span>
      <span class="tag tag-emerald mono">自动化率 ${opp.automation_rate}%</span>
    </div>

    <h3 style="margin:0 0 8px;font-size:19px;line-height:1.35;">${esc(opp.title)}</h3>
    <p style="margin:0 0 14px;font-size:14px;color:var(--ink-secondary);">${esc(opp.tagline)}</p>

    <div class="opp-metrics-grid" style="grid-template-columns:repeat(2,1fr);gap:10px;">
      <div class="opp-metric-cell">
        <span class="opp-metric-label">预估单管线月收益</span>
        <span class="opp-metric-val highlight" style="white-space:normal;">${esc(opp.expected_monthly_revenue)}</span>
      </div>
      <div class="opp-metric-cell">
        <span class="opp-metric-label">启动成本 & 毛利率</span>
        <span class="opp-metric-val" style="white-space:normal;">${esc(opp.startup_cost)} · 毛利 ${esc(opp.gross_margin)}</span>
      </div>
      <div class="opp-metric-cell">
        <span class="opp-metric-label">预估回本周期</span>
        <span class="opp-metric-val" style="white-space:normal;">${esc(opp.payback_period)}</span>
      </div>
      <div class="opp-metric-cell">
        <span class="opp-metric-label">综合落地难度</span>
        <span class="opp-metric-val mono">${opp.difficulty_score}/10 · ${esc(opp.difficulty_level)}</span>
      </div>
    </div>

    <div class="breakthrough-callout" style="margin-top:12px;">
      <strong>唯一人工卡点：</strong>${esc(opp.human_checkpoint)}
    </div>

    <div class="detail-section">
      <h4>一、目标变现平台与所需工具栈</h4>
      <div class="platform-pills" style="margin-bottom:8px;">
        ${(opp.target_platforms || []).map((p) => `<span class="tag tag-neutral">${esc(p)}</span>`).join("")}
      </div>
      <div class="platform-pills">${techStackHtml}</div>
      ${
        linkedInsights.length
          ? `<div style="margin-top:10px;font-size:12.5px;color:var(--emerald-700);">
               <strong>支撑底层技术突破：</strong>${linkedInsights.map((i) => esc(`[${i.layer_code}] ${i.title.slice(0, 26)}...`)).join("；")}
             </div>`
          : ""
      }
    </div>

    <div class="detail-section">
      <h4>二、自动化交付流水线拆解 (SOP)</h4>
      <div style="background:var(--bg-elevated);padding:4px 14px;border-radius:var(--radius-md);">${stepsHtml}</div>
    </div>

    <div class="detail-section">
      <h4>三、48 小时最小闭环验证清单 (MVP)</h4>
      <ol style="margin:0;padding-left:20px;font-size:13.8px;color:var(--ink-secondary);line-height:1.65;">${mvpHtml}</ol>
    </div>

    <div class="detail-section">
      <h4>四、验收标准与分红回款机制</h4>
      <p style="margin:0;font-size:13.8px;color:var(--ink-secondary);">${esc(opp.acceptance_and_settlement)}</p>
    </div>

    <div class="detail-section">
      <h4>五、平台风控与避坑红线</h4>
      <div class="risk-box"><ul>${risksHtml}</ul></div>
    </div>

    ${refsHtml ? `<div class="detail-section"><h4>参考平台与实时任务入口</h4><div class="source-links-row" style="border-top:none;padding-top:0;">${refsHtml}</div></div>` : ""}

    <div class="detail-section" style="padding-top:16px;border-top:1px solid var(--border-hairline);">
      <h4>个人实操跟进与备忘</h4>
      <div class="form-grid" style="gap:10px;">
        <div style="display:flex;gap:10px;align-items:center;">
          <select id="drawer-opp-status" class="select-control" style="flex:1;">${statusOptions}</select>
          <button type="button" class="btn btn-secondary" id="drawer-opp-bookmark">
            ${opp.bookmarked ? "★ 已收藏" : "☆ 收藏方案"}
          </button>
        </div>
        <textarea id="drawer-opp-note" class="textarea-control" rows="2" placeholder="记录你的测试账号、选品方向或实操反馈...">${esc(opp.user_note || "")}</textarea>
        <button type="button" class="btn btn-primary" id="drawer-opp-save">保存跟进记录</button>
      </div>
    </div>
  `;

  openDrawer("变现方案 ROI 与实操 SOP", html);

  document.getElementById("drawer-opp-bookmark").onclick = async () => {
    opp.bookmarked = !opp.bookmarked;
    await api.updateOpportunityState(opp.fingerprint, { bookmarked: opp.bookmarked });
    document.getElementById("drawer-opp-bookmark").textContent = opp.bookmarked ? "★ 已收藏" : "☆ 收藏方案";
    renderAll();
    showToast(opp.bookmarked ? "已收藏该方案" : "已取消收藏");
  };

  document.getElementById("drawer-opp-save").onclick = async () => {
    const newStatus = document.getElementById("drawer-opp-status").value;
    const newNote = document.getElementById("drawer-opp-note").value;
    opp.user_status = newStatus;
    opp.user_note = newNote;
    await api.updateOpportunityState(opp.fingerprint, { user_status: newStatus, user_note: newNote });
    renderAll();
    showToast("跟进状态与备忘已保存");
  };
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
      "邮件推送说明（静态预览模式）",
      `<p style="font-size:14px;color:var(--ink-secondary);">当前处于纯静态托管预览，在服务端或 GitHub Actions 中配置 <code>SMTP_*</code> 或 <code>RESEND_API_KEY</code> 后将自动投递完整结构化 HTML 邮件。</p>`
    );
  }
}

/* ==========================================================================
   Trigger Dual-Agent Live Execution & Settings Management
   ========================================================================== */

async function handleTriggerRun() {
  if (!api.isServerMode) {
    showToast("静态模式下请通过 GitHub Actions 触发定期更新");
    return;
  }
  const btn = document.getElementById("btn-trigger-run");
  const banner = document.getElementById("run-progress-banner");
  const textEl = document.getElementById("run-progress-text");
  const pctEl = document.getElementById("run-progress-pct");
  const barEl = document.getElementById("run-progress-bar");

  btn.disabled = true;
  banner.hidden = false;
  textEl.textContent = "正在启动双 Agent 实时扫描管线...";
  pctEl.textContent = "5%";
  barEl.style.width = "5%";

  try {
    const job = await api.triggerRun("manual");
    const runId = job.run_id;

    while (true) {
      await new Promise((r) => setTimeout(r, 900));
      const status = await api.pollRun(runId);
      textEl.textContent = status.message || "双 Agent 协同分析中...";
      pctEl.textContent = `${status.progress || 20}%`;
      barEl.style.width = `${status.progress || 20}%`;

      if (status.status === "completed") {
        await refreshReportsAndLoad(status.report_id || "latest");
        showToast("新一期双 Agent 洞察与变现评估报告已生成！");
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
    modeBadge.textContent = "GitHub Pages 静态离线模式";
    document.getElementById("settings-mode-notice").textContent =
      "当前为纯静态页面模式：收藏状态保存在手机本地浏览器，定时运行与邮件/微信推送由 GitHub Actions 自动执行（在仓库 Secrets 中配置参数）。";
    return;
  }

  modeBadge.textContent = "全栈实时服务模式 (FastAPI)";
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
    // Clear typed password fields after saving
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
  state.reportsList = await api.getReportsList();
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
  state.report = await api.getReport(targetId);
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
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }
}

function wireEvents() {
  // Tab switching (mobile bottom bar + desktop sidebar)
  document.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.getElementById("jump-all-opps").onclick = () => switchTab("opportunities");
  document.getElementById("jump-all-insights").onclick = () => switchTab("insights");

  // Header actions
  document.getElementById("btn-trigger-run").onclick = handleTriggerRun;
  document.getElementById("btn-email-preview").onclick = openEmailPreviewDrawer;

  // Report selector
  document.getElementById("select-report-history").onchange = async (e) => {
    try {
      state.report = await api.getReport(e.target.value);
      renderAll();
      showToast(`已切换至 ${state.report.generated_at} 研报`);
    } catch (err) {
      showToast(err.message || "加载历史研报失败");
    }
  };

  // Agent 1 Layer stepper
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

  // Agent 1 Grade filter chips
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

  // Agent 2 Track filter chips
  document.querySelectorAll("#track-filter-bar .chip").forEach((chip) => {
    chip.onclick = () => {
      state.selectedTrack = chip.dataset.track;
      document.querySelectorAll("#track-filter-bar .chip").forEach((c) =>
        c.classList.toggle("active", c.dataset.track === state.selectedTrack)
      );
      renderOpportunitiesTab();
      bindDynamicCardEvents();
    };
  });

  document.getElementById("input-opp-search").oninput = (e) => {
    state.oppSearch = e.target.value;
    renderOpportunitiesTab();
    bindDynamicCardEvents();
  };

  document.getElementById("select-opp-sort").onchange = (e) => {
    state.oppSort = e.target.value;
    renderOpportunitiesTab();
    bindDynamicCardEvents();
  };

  // Drawer close
  document.getElementById("drawer-close-btn").onclick = closeDrawer;
  document.getElementById("drawer-backdrop").onclick = closeDrawer;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });

  // Settings controls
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
    document.getElementById("overview-exec-summary").textContent = err.message || "请点击右上角「立即运行洞察」生成首份报告。";
  }
}

bootstrap();
