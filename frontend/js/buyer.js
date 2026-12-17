const UTM_CHANNEL_LABELS = {
  wearesellers: "知无不言跨境电商社区",
  idlefish: "闲鱼工具精选专区",
  xhs: "小红书实战拆解专栏",
  sniper_dm: "行业异动定向核验专函",
  v2ex: "出海独立开发者社区",
  med_circle: "医疗器械与招采同行圈",
};

const WEDGE_UI_CONFIG = {
  cross_border_ecom: {
    eyebrow: "专为亚马逊 + Shopify 精品出海卖家打造",
    headline: "别让对手「单色清尾货」骗你自砍主销款价格，也别错过竞品断货 48 小时抢单黄金窗",
    desc: "每 4 小时卡点美西午夜调价窗与欧洲大促前夕自动巡检，穿透变体级真实库存比、后台隐藏促销暗标与新品在架周期，仅在实质跳变时秒推飞书。",
    cadenceShort: "每 4 小时卡点",
    searchPlaceholder: "输入品牌（如 Jackery / Baseus / EcoFlow / Ugreen）、SKU 或暗标词即时自测...",
    quickChips: ["全部", "Jackery", "Baseus", "EcoFlow", "Ugreen", "全线断货", "清尾货"],
    roiSliderLabel: "每月识破对手清尾货防误降 / 趁竞品断货抢单成功次数：",
    roiUnitSuffix: "次 / 月",
    roiPeriodsPerYear: 12,
    roiUnitGainYuan: 2200,
    roiHint: "按精品卖家保守均值测算：单次保住亚马逊 30 天最低参考价（免丢 Prime 秒杀提报资格）或断货截流净增毛利约 ¥2,200",
    annualPrice: 499,
    vipPrice: 1680,
    targetsLabel: "填写您想重点盯防的 3-5 个竞品品牌/独立站域名（选填，留空默认开通全标杆库）：",
    targetsPlaceholder: "例如：anker.com, ugreen.com, ecoflow.com, jackery.com",
  },
  med_gov_tender: {
    eyebrow: "专为公立医院医疗设备 / 高校科研仪器省市代理商打造",
    headline: "招标公告挂出才看到往往已经晚了：提前 30-90 天锁定采购意向，第一时间捡漏废标重招",
    desc: "每日早午双班次自动巡检省市财政政采网、三甲医院与双一流高校设备处公示，精准剥离低值噪音，直推高预算采购意向与废标流标二次重招信号。",
    cadenceShort: "早 07:30 / 午 15:30",
    searchPlaceholder: "输入省份城市、医院/大学名称、「采购意向」或「废标」关键词即时自测...",
    quickChips: ["全部", "采购意向", "废标", "医院", "大学", "设备"],
    roiSliderLabel: "每季度提前拜访科室锁标 / 捡漏废标二次重招多拿单次数：",
    roiUnitSuffix: "单 / 季",
    roiPeriodsPerYear: 4,
    roiUnitGainYuan: 15000,
    roiHint: "按省市医械与教仪代理保守均值测算：单次提前介入参数沟通或废标重招补位平均渠道净毛利贡献约 ¥15,000",
    annualPrice: 699,
    vipPrice: 1980,
    targetsLabel: "填写您主营的省市区域 + 核心医疗器械/科研仪器品类词（选填，留空开通全国精选库）：",
    targetsPlaceholder: "例如：广东+江苏 三甲医院 超声/内窥镜/质谱仪 采购意向与废标重招",
  },
};

const buyerState = {
  wedge: "cross_border_ecom",
  query: "",
  utmSource: "direct",
  patrol: null,
  acqKit: null,
  roiCount: 2,
};

function esc(val) {
  const div = document.createElement("div");
  div.textContent = val == null ? "" : String(val);
  return div.innerHTML;
}

let toastTimer = null;
function showBuyerToast(msg) {
  const el = document.getElementById("buyer-toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("visible"), 3200);
}

async function copyToClipboard(text) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      /* fallback below */
    }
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
    /* ignore */
  }
  ta.remove();
  return true;
}

function parseUrlParams() {
  const params = new URLSearchParams(window.location.search || "");
  const w = params.get("wedge");
  if (w === "med_gov_tender" || w === "cross_border_ecom") {
    buyerState.wedge = w;
  }
  const q = (params.get("q") || "").trim();
  if (q) {
    buyerState.query = q;
  }
  const utm = (params.get("utm_source") || "").trim();
  if (utm) {
    buyerState.utmSource = utm;
  }
}

function getActiveWedgeRecords() {
  const snap = buyerState.patrol?.wedges?.[buyerState.wedge];
  return Array.isArray(snap?.records) ? snap.records : [];
}

function getActiveWedgeTotalCount() {
  const snap = buyerState.patrol?.wedges?.[buyerState.wedge];
  const recs = getActiveWedgeRecords();
  const total = Number(snap?.total_count || 0);
  return total >= recs.length && total > 0 ? total : recs.length;
}

function getActiveWedgeLockedCount(displayedFreeCount) {
  const snap = buyerState.patrol?.wedges?.[buyerState.wedge];
  if (snap && snap.locked_count != null && !buyerState.query) {
    return Math.max(0, Number(snap.locked_count) || 0);
  }
  return Math.max(0, getActiveWedgeTotalCount() - displayedFreeCount);
}

function filterRecords(records, q) {
  const kw = (q || "").trim().toLowerCase();
  if (!kw || kw === "全部") return records;
  return records.filter((r) => {
    const hay = [
      r.title,
      r.buyer_or_brand,
      r.signal_tag,
      r.region_or_price,
      r.summary,
      r.category,
      r.sku_code,
      r.stock_detail,
      r.merchandising_tags,
      r.win_action,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return hay.includes(kw);
  });
}

function renderUtmWelcome() {
  const el = document.getElementById("buyer-utm-banner");
  if (!el) return;
  if (!buyerState.utmSource || buyerState.utmSource === "direct") {
    el.hidden = true;
    return;
  }
  const label = UTM_CHANNEL_LABELS[buyerState.utmSource] || buyerState.utmSource;
  el.textContent = `👋 欢迎来自【${label}】的同行伙伴 · 本页已为您开放当期真实抓获情报免登录自测与前 3 条 Excel 样表免费下载`;
  el.hidden = false;
}

function renderWedgeHeaderAndChips() {
  const cfg = WEDGE_UI_CONFIG[buyerState.wedge] || WEDGE_UI_CONFIG.cross_border_ecom;
  const totalCount = getActiveWedgeTotalCount();

  document.querySelectorAll("[data-buyer-wedge]").forEach((btn) => {
    const active = btn.dataset.buyerWedge === buyerState.wedge;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });

  const tsEl = document.getElementById("buyer-live-timestamp");
  if (tsEl && buyerState.patrol?.generated_at) {
    tsEl.textContent = `最新核验：${buyerState.patrol.generated_at}`;
  }

  document.getElementById("buyer-hero-eyebrow").textContent = cfg.eyebrow;
  document.getElementById("buyer-hero-headline").textContent = cfg.headline;
  document.getElementById("buyer-hero-desc").textContent = cfg.desc;
  document.getElementById("buyer-metric-cadence").textContent = cfg.cadenceShort;
  document.getElementById("buyer-metric-count").textContent = `${totalCount} 条真数据`;

  const searchInput = document.getElementById("buyer-search-input");
  if (searchInput) {
    searchInput.placeholder = cfg.searchPlaceholder;
    if (searchInput.value !== buyerState.query) {
      searchInput.value = buyerState.query;
    }
  }

  const chipsWrap = document.getElementById("buyer-quick-chips");
  if (chipsWrap) {
    chipsWrap.innerHTML = cfg.quickChips
      .map((chip) => {
        const isAct = (!buyerState.query && chip === "全部") || buyerState.query.toLowerCase() === chip.toLowerCase();
        return `<button type="button" class="quick-chip ${isAct ? "active" : ""}" data-quick-chip="${esc(chip)}">${esc(chip)}</button>`;
      })
      .join("");
    chipsWrap.querySelectorAll("[data-quick-chip]").forEach((btn) => {
      btn.onclick = () => {
        const val = btn.dataset.quickChip || "";
        buyerState.query = val === "全部" ? "" : val;
        if (searchInput) searchInput.value = buyerState.query;
        renderWedgeHeaderAndChips();
        renderDiagnosticRecords();
      };
    });
  }

  document.getElementById("buyer-annual-price").innerHTML = `¥${cfg.annualPrice} <span class="tier-unit">/ 年</span>`;
  document.getElementById("buyer-vip-price").innerHTML = `¥${cfg.vipPrice.toLocaleString("zh-CN")} <span class="tier-unit">/ 年</span>`;
  document.getElementById("buyer-targets-label").textContent = cfg.targetsLabel;
  document.getElementById("buyer-custom-targets").placeholder = cfg.targetsPlaceholder;
}

function renderDiagnosticRecords() {
  const allRecs = getActiveWedgeRecords();
  const totalCount = getActiveWedgeTotalCount();
  const matched = filterRecords(allRecs, buyerState.query);
  const freeSlice = matched.slice(0, 3);
  const lockedCount = getActiveWedgeLockedCount(freeSlice.length);

  const summaryEl = document.getElementById("buyer-match-summary");
  if (summaryEl) {
    summaryEl.innerHTML = buyerState.query
      ? `关键词「<strong>${esc(buyerState.query)}</strong>」在公开前 3 条体验样本中命中 <strong>${matched.length}</strong> 条（完整全库共 ${totalCount} 条实时异动）：`
      : `当期巡检共抓获 <strong>${totalCount}</strong> 条高信噪比异动（本页仅物理开放前 ${freeSlice.length} 条体验样本，其余 ${lockedCount} 条锁于私密飞书云盘多维表）：`;
  }

  const listEl = document.getElementById("buyer-free-records-list");
  if (!listEl) return;

  if (!freeSlice.length) {
    listEl.innerHTML = `
      <div class="buyer-record-card">
        <div class="rec-title">当前筛选词未在公开标杆样本库命中，支持为您专属定向加源！</div>
        <div class="rec-action-box">
          您输入的「${esc(buyerState.query)}」可作为私有盯盘目标直接填入下方 ¥9.9 定制试阅框，系统将在 3 分钟内为您单独挂载实时巡检。
        </div>
      </div>
    `;
  } else {
    listEl.innerHTML = freeSlice
      .map((rec) => {
        const isP0 = String(rec.priority || "").includes("P0");
        const isCrossBorder = buyerState.wedge === "cross_border_ecom";
        const extraMeta = isCrossBorder
          ? `
            <div><strong>价格与库存比：</strong>${esc(rec.region_or_price || rec.stock_detail || "--")}</div>
            <div><strong>内部 SKU / 品类：</strong><span class="mono">${esc(rec.sku_code || "--")}</span> · ${esc(rec.category || "--")}</div>
            ${rec.merchandising_tags ? `<div><strong>后台隐藏营销暗标：</strong>${esc(rec.merchandising_tags)}</div>` : ""}
            ${rec.launch_lifecycle ? `<div><strong>在架生命周期：</strong>${esc(rec.launch_lifecycle)}</div>` : ""}
          `
          : `
            <div><strong>采购主体 / 区域指标：</strong>${esc(rec.buyer_or_brand)} ｜ ${esc(rec.region_or_price)}</div>
            <div><strong>结构化业务摘要：</strong>${esc(rec.summary)}</div>
          `;

        return `
          <article class="buyer-record-card ${isP0 ? "is-p0" : ""}">
            <div class="rec-badges-row">
              <span class="rec-tag rec-tag-p0 mono">${esc(rec.priority || "高优")}</span>
              <span class="rec-tag rec-tag-signal">${esc(rec.signal_tag || "实时异动")}</span>
              <span class="rec-tag rec-tag-brand">${esc(rec.buyer_or_brand || "")}</span>
              ${rec.delta_status ? `<span class="rec-tag rec-tag-brand mono">${esc(rec.delta_status)}</span>` : ""}
            </div>
            <h3 class="rec-title">${esc(rec.title)}</h3>
            <div class="rec-meta-grid">${extraMeta}</div>
            <div class="rec-action-box">
              <strong>⚡ 实战应对与止损建议：</strong>${esc(rec.win_action)}
            </div>
            <div class="rec-footer-row">
              <span class="mono">捕获时间：${esc(rec.captured_at || "--")}</span>
              <a class="rec-verify-link" href="${esc(rec.source_url)}" target="_blank" rel="noopener noreferrer">
                核验官方原始链接 ↗
              </a>
            </div>
          </article>
        `;
      })
      .join("");
  }

  const payTitle = document.getElementById("buyer-paywall-title");
  if (payTitle) {
    payTitle.textContent =
      lockedCount > 0
        ? `🔒 本期其余 ${lockedCount} 条高优断货/招采异动及每 4 小时飞书秒推提醒已锁定`
        : "🔒 下一班次每 4 小时实时价格/库存跳变飞书秒推预警已就绪";
  }
}

function renderRoiCalculator() {
  const cfg = WEDGE_UI_CONFIG[buyerState.wedge] || WEDGE_UI_CONFIG.cross_border_ecom;
  const count = Number(buyerState.roiCount || 2);
  const annualGain = count * cfg.roiPeriodsPerYear * cfg.roiUnitGainYuan;
  const dailyCost = (cfg.annualPrice / 365).toFixed(2);
  const roiMult = Math.max(1, Math.round(annualGain / cfg.annualPrice));

  document.getElementById("buyer-roi-slider-label").textContent = cfg.roiSliderLabel;
  document.getElementById("buyer-roi-slider-val").textContent = `${count} ${cfg.roiUnitSuffix}`;
  document.getElementById("buyer-roi-unit-hint").textContent = cfg.roiHint;
  document.getElementById("buyer-roi-annual-gain").textContent = `¥${annualGain.toLocaleString("zh-CN")}`;
  document.getElementById("buyer-roi-daily-cost").textContent = `¥${dailyCost} / 天`;
  document.getElementById("buyer-roi-multiple").textContent = `${roiMult}x 回报`;
}

function csvCell(v) {
  const s = String(v == null ? "" : v).replace(/"/g, '""');
  return `"${s}"`;
}

function downloadSampleCsv() {
  const allRecs = getActiveWedgeRecords();
  const matched = filterRecords(allRecs, buyerState.query);
  const rows = (matched.length ? matched : allRecs).slice(0, 3);
  if (!rows.length) {
    showBuyerToast("暂无可导出的样表记录");
    return;
  }

  let headers = [];
  let lines = [];
  if (buyerState.wedge === "cross_border_ecom") {
    headers = [
      "优先级别",
      "异动信号",
      "竞品品牌",
      "品类",
      "商品标题",
      "内部SKU",
      "当前价(USD)",
      "划线原价(USD)",
      "折扣率(%)",
      "变体库存穿透",
      "后台隐藏暗标",
      "在架生命周期",
      "跨期状态",
      "实战止损与PAT截流建议",
      "推荐截流搜索词",
      "预估商业影响",
      "捕获时间",
      "官方核验原链",
    ];
    lines = rows.map((r) =>
      [
        r.priority,
        r.signal_tag,
        r.buyer_or_brand,
        r.category,
        r.title,
        r.sku_code,
        r.current_price_usd,
        r.original_price_usd,
        r.discount_pct,
        r.stock_detail,
        r.merchandising_tags,
        r.launch_lifecycle,
        r.delta_status,
        r.win_action,
        r.ad_hijack_keywords,
        r.est_commercial_impact,
        r.captured_at,
        r.source_url,
      ]
        .map(csvCell)
        .join(",")
    );
  } else {
    headers = [
      "优先级别",
      "信号类型",
      "采购单位/医院高校",
      "预算与地区指标",
      "标讯/采购意向标题",
      "结构化摘要",
      "提前介入锁标建议",
      "官方公示核验原链",
    ];
    lines = rows.map((r) =>
      [
        r.priority,
        r.signal_tag,
        r.buyer_or_brand,
        r.region_or_price,
        r.title,
        r.summary,
        r.win_action,
        r.source_url,
      ]
        .map(csvCell)
        .join(",")
    );
  }

  const csvContent = "\uFEFF" + [headers.map(csvCell).join(","), ...lines].join("\r\n");
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `hawkeye_free_sample_${buyerState.wedge}_top3.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
  showBuyerToast("✅ 已导出带 UTF-8 BOM 的前 3 条真实字段 Excel 体验样表 (.csv)");
}

async function handleGenerateActivationTicket() {
  const customTargets = (document.getElementById("buyer-custom-targets")?.value || "").trim();
  const note = (document.getElementById("buyer-contact-note")?.value || "").trim();
  const wedgeName =
    buyerState.wedge === "cross_border_ecom"
      ? "1B 跨境亚马逊/独立站竞品 18 维断货与清尾货雷达"
      : "1A 公立医院医疗设备/高校仪器招采锁标雷达";
  const ticketId = `TRY-${buyerState.wedge === "cross_border_ecom" ? "CB" : "MED"}-${Date.now().toString(36).toUpperCase().slice(-5)}`;
  const targetLine =
    customTargets ||
    (buyerState.query ? `检索关注词：${buyerState.query}` : "默认开通全行业标杆监控源（飞书云盘私密多维表一对一实名授权）");

  const ticketText = [
    `【鹰眼情报 · ¥9.9 专属 7 天试阅开通口令】`,
    `- 开通编号：${ticketId}`,
    `- 订阅专线：${wedgeName}`,
    `- 定制盯盘目标：${targetLine}`,
    note ? `- 业务角色与偏好：${note}` : null,
    `- 渠道归因码：UTM_${buyerState.utmSource.toUpperCase()}`,
    `（请直接发送本口令，我们将发送私密多维表入口供您点击「申请访问权限」，3 分钟内为您挂载监控源并一对一开通 7 天飞书实名试阅授权）`,
  ]
    .filter(Boolean)
    .join("\n");

  await copyToClipboard(ticketText);
  const box = document.getElementById("buyer-activation-box");
  const pre = document.getElementById("buyer-activation-preview");
  const codeEl = document.getElementById("buyer-ticket-code");
  if (codeEl) codeEl.textContent = ticketId;
  if (pre) pre.textContent = ticketText;
  if (box) box.hidden = false;
  showBuyerToast("⚡ 专属 ¥9.9 试阅开通口令已复制，可直接发至闲鱼或小红书群激活！");
}

async function initBuyerLanding() {
  parseUrlParams();
  renderUtmWelcome();

  const [previewResp, acqResp] = await Promise.all([
    fetch("./data/buyer_preview.json", { cache: "no-store" }).catch(() => null),
    fetch("./data/acquisition_kit.json", { cache: "no-store" }).catch(() => null),
  ]);

  if (previewResp && previewResp.ok) {
    buyerState.patrol = await previewResp.json().catch(() => null);
  }
  if (acqResp && acqResp.ok) {
    buyerState.acqKit = await acqResp.json().catch(() => null);
  }

  document.querySelectorAll("[data-buyer-wedge]").forEach((btn) => {
    btn.addEventListener("click", () => {
      buyerState.wedge = btn.dataset.buyerWedge || "cross_border_ecom";
      buyerState.query = "";
      renderWedgeHeaderAndChips();
      renderDiagnosticRecords();
      renderRoiCalculator();
    });
  });

  const searchInput = document.getElementById("buyer-search-input");
  if (searchInput) {
    searchInput.addEventListener("input", () => {
      buyerState.query = searchInput.value;
      renderDiagnosticRecords();
    });
  }

  const csvBtn = document.getElementById("btn-buyer-download-sample-csv");
  if (csvBtn) {
    csvBtn.addEventListener("click", downloadSampleCsv);
  }

  const slider = document.getElementById("buyer-roi-slider");
  if (slider) {
    slider.addEventListener("input", () => {
      buyerState.roiCount = Number(slider.value || 2);
      renderRoiCalculator();
    });
  }

  const actBtn = document.getElementById("btn-buyer-copy-activation");
  if (actBtn) {
    actBtn.addEventListener("click", handleGenerateActivationTicket);
  }

  renderWedgeHeaderAndChips();
  renderDiagnosticRecords();
  renderRoiCalculator();
}

document.addEventListener("DOMContentLoaded", initBuyerLanding);
