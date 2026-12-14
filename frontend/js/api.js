/**
 * Dual-Mode Adaptive API Client
 * Seamlessly operates against FastAPI (/api/*) in full-stack server mode
 * OR static snapshots (./data/*.json + localStorage) on GitHub Pages!
 */

const LOCAL_STATES_KEY = "ai_opportunity_radar_states_v1";

function loadLocalStates() {
  try {
    return JSON.parse(localStorage.getItem(LOCAL_STATES_KEY) || "{}");
  } catch {
    return {};
  }
}

function saveLocalState(fingerprint, patch) {
  const all = loadLocalStates();
  const prev = all[fingerprint] || { bookmarked: false, user_status: "new", user_note: "" };
  all[fingerprint] = { ...prev, ...patch, updated_at: new Date().toISOString() };
  localStorage.setItem(LOCAL_STATES_KEY, JSON.stringify(all));
  return all[fingerprint];
}

function mergeLocalStatesIntoReport(report) {
  if (!report || !Array.isArray(report.opportunities)) return report;
  const localMap = loadLocalStates();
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

export class RadarApiClient {
  constructor() {
    this.isServerMode = false;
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
    if (!resp.ok) throw new Error("静态数据包尚未生成，请先运行 CLI 或 GitHub Actions");
    const report = await resp.json();
    return mergeLocalStatesIntoReport(report);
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
    return loadLocalStates()[fingerprint];
  }

  async triggerRun(periodType = "manual") {
    if (!this.isServerMode) {
      throw new Error("当前为 GitHub Pages 纯静态托管模式，请通过 GitHub Actions 定时或手动触发更新");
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
