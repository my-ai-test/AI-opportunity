---
title: "静态云端账本双向同步、实盘经营早报推送与双模前端跟单闭环"
type: feature-spec
id: "008"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: ["004", "005", "006", "007"]
required_by: []
layer: "B"
mvp: true
release: "v2.3.0"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-008: 静态云端账本双向同步、实盘经营早报推送与双模前端跟单闭环

## 概述

彻底打通「GitHub Pages 静态看板日常移动办公 ↔ GitHub Actions 云端每日定时 Agent 2 进化飞轮 ↔ QQ 邮件/微信早报实盘经营督办」的最后跨端闭环：
1. **静态-云端账本双向同步（消除 `localStorage` 孤岛）**：新增 `python -m backend.cli ledger` 命令行账本工具组、`POST /api/ledger/import` 批量幂等导入合并端点，以及 `.github/workflows/record_ledger.yml` 云端记账工作流；前端支持一键导出/导入 `ledger.json` 并直跳云端工作流回写仓库 `frontend/data/ledger.json`，确保无后端托管场景下的每一笔真实盈亏都能跨设备同步并真正反哺次日云端 `Agent 2`；
2. **实盘经营督办早报（邮件 + 微信/IM）**：升级定期推送的 HTML 邮件与 Markdown 简报，在研报头部植入**超级个体月度生存现金流记分牌**（本月实盘净利、生存目标达成率、生存差额、已验证盈利赢家与止损熔断预警提醒），并植入**本期高确定性买单实单线索速递（Top Payable Buyer Leads）**，手机开信即可直达悬赏单或痛点帖抢单；
3. **双模前端买方线索跟单与定制破冰提案工作台**：在「L3 投产工坊 & 实盘账本」中支持对每条买单线索切换跟单状态（`待触达 → 已破冰 → 议价中 → 已成交入账 → 归档`）、一键生成针对该线索痛点与专案样稿的**定制破冰提案**，并提供账本 JSON 备份恢复与云端同步入口。

**范围边界（Out of Scope）**:
- 静态网页不直接硬编码 GitHub PAT 令牌写仓库，采用安全的 JSON 导入导出与 GitHub Actions `workflow_dispatch` 受权通道回写仓库。

---

## 用户故事

### US-001: 将纯静态看板上的实盘收支同步回云端仓库喂养 Agent 2
作为 **使用 GitHub Pages 零成本托管看板的超级个体**，
我想要 **将手机/电脑上记录的实盘回款或算力成本一键导出/导入合并，或通过云端记账 Workflow / CLI 直接写入仓库 `frontend/data/ledger.json`**，
以便 **多台手机电脑数据不丢失，且次日凌晨 GitHub Actions 运行的 Agent 2 能真实读取我的盈利赢家与止损预警专案**。

### US-002: 在每日早报邮件和微信推送中直接看到生存现金流差距与今日可抢实单
作为 **每天早上看 QQ 邮箱或微信推送决策当日行动的独立专家**，
我想要 **早报顶部直接告诉我本月距离 ¥15,000 生存线还差多少、哪个专案该止损，并直接列出今日抓到的带预算悬赏单与买方求助帖**，
以便 **每天起床 3 分钟内就能锁定今日离钱最近的出单动作**。

### US-003: 在看板工坊内一站式跟进线索、生成定制破冰信并签单入账
作为 **正在执行首单破冰的超级个体**，
我想要 **在工坊买单线索卡片上一键生成定制破冰话术、更新跟单状态，并在签单时输入金额一键联动写入实盘账本**，
以便 **把线索发现、提案转化与财务复盘浓缩在同一个闭环界面完成**。

---

## 业务规则（BR）

- **BR-FD008-01（账本批量导入双重幂等）**：无论是调用 `POST /api/ledger/import` 还是 `python -m backend.cli ledger import-json`，对相同 `entry_id` 或非空相同 `(fingerprint, external_order_id)` 的历史流水必须幂等跳过（`skipped_count`），仅新增未入账流水（`imported_count`）并自动重算受影响机会的实盘健康度与市场价值分。
- **BR-FD008-02（早报经营记分牌与买单线索内嵌规则）**：`render_report_email_html` 与 `render_markdown_digest` 当接收到 `ledger_summary` 时必须渲染月度生存目标达成进度与差额；当存在 `payable_leads`（或 `report.raw_signals` 中含 `signal_intent=="payable_lead"`）时必须单独渲染高确定性买单实单线索区块，且邮件排版兼容窄屏双列无横向溢出。

---

## 验收标准（AC）

### AC-FD008-001: CLI 账本管理、批量幂等导入合并与云端回写工作流 [类型: 云端闭环与幂等] [状态: DONE]
WHEN 调用 `POST /api/ledger/import` 或执行 `python -m backend.cli ledger record` / `import-json` 导入包含既有与新增流水的账本 JSON，并重复导入同一份账本 JSON
THEN 首次导入准确写入新增流水、更新月度生存目标（若提供）、重算关联机会 `realized_health_status` 并刷新 `frontend/data/ledger.json`；二次重复导入时 `imported_count == 0`、`skipped_count >= 1` 且总营收/总成本绝不重复翻倍；仓库包含合法可触发的 `.github/workflows/record_ledger.yml`。

### AC-FD008-002: 定期邮件与微信/IM 早报内嵌月度生存记分牌与买单线索速递 [类型: 推送督办] [状态: DONE]
WHEN `DualAgentOrchestrator`、`NotificationDispatcher` 或邮件预览端点渲染 HTML 邮件（`render_report_email_html`）及 IM Markdown 简报（`render_markdown_digest`）
THEN 输出内容同时包含「超级个体月度生存现金流记分牌」（展示本月实盘净利、月度生存目标及达成率/差额）与「高确定性买单实单线索速递」（展示 `payable_lead` 标题、预算/悬赏标识及直达链接）。

### AC-FD008-003: 双模前端线索跟单 CRM、一键定制破冰提案与账本导入导出同步 UI [类型: 前端闭环] [状态: DONE]
WHEN 用户在服务端模式或 GitHub Pages 静态模式下进入「L3 投产工坊 & 实盘账本」
THEN 买单线索列表支持切换跟单状态（含签单金额自动入账联动）与点击生成定制破冰提案抽屉；实盘账本区提供导出 `ledger.json`、导入合并 `ledger.json` 及云端 Actions 同步指引按钮，移动端竖屏（`< 640px`）保持零重叠无横向溢出。

---

## 端点覆盖矩阵

| 端点 / 入口 | 方法 | AC 编号 | 覆盖层次 |
|---|---|---|---|
| `/api/ledger/import` | POST | AC-FD008-001 | L1, L3, L6 |
| `python -m backend.cli ledger` | CLI | AC-FD008-001 | L1, L3 |
| `/api/reports/{report_id}/email-preview` | GET | AC-FD008-002 | L1, L2 |
