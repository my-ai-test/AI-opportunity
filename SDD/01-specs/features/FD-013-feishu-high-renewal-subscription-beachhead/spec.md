---
title: "场景1飞书高续费订阅抢滩专线：双黄金垂域实时情报巡检、多维表免建表直连与VIP试阅转化闭环"
type: feature-spec
id: "FD-013"
status: "approved"
priority: "P0"
created: "2026-12-16"
author: "AI Opportunity Radar"
depends_on: ["FD-010", "FD-011", "FD-012"]
required_by: []
layer: "B"
mvp: true
release: "v2.8"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
user_journey_ref: "SDD/01-specs/USER_JOURNEY_SPEC.md v1.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-013: 场景 1 飞书高续费订阅抢滩专线引擎（CVI 90 · 双黄金垂域实时巡检与商业收单闭环）

## 1. 概述与业务目标

针对 `FD-012` 五维权威商业方法论筛选出的第一顺位高续费订阅专案 **`opp_0f180db43a15`（飞书/Notion 行业自动化监控系统订阅，`CVI = 90/100`，`ODI = 15.2/20`）**，消除此前通用监控器在中文垂直领域回退至 `hn.algolia.com` 或 `example.com` 占位样本的最后一公里断点，构建开箱即跑通真实首单订阅的**双黄金抢滩垂域（Dual Golden Beachhead Wedges）端到端专线系统**：
1. **主抢滩切口（`med_gov_tender`）**：公立医院医疗器械/耗材与高校科研仪器「采购意向提前锁标、公开招标挂网、废标流标重招与中标成交底价」日更飞书多维表雷达（建议定价：`¥9.9 / 7天试阅` → `¥699 - ¥1,980 / 年`）；
2. **保龄球瓶次切口（`cross_border_ecom`）**：跨境独立站与亚马逊精品卖家「核心竞品爆款断货抢位窗口（Out-of-Stock）与 ≥15% 大幅降价促销异动」飞书实时预警雷达（建议定价：`¥9.9 / 7天试阅` → `¥499 - ¥1,280 / 年`）。

**范围边界（Out of Scope）**：
- 不采集需要登录账号密码、绕过验证码或付费墙的受保护数据源；全部采集严格基于公开 `.gov.cn`/`.edu.cn` 招采公告聚合源与公开电商 `/products.json` 标准商品接口。

---

## 2. 用户故事

### US-FD013-001: 双黄金垂域真实一手异动采集与 VIP 试阅样刊破冰
作为 **独立 AI 变现个体**，
我想要 **一键抓取医疗政采招投标或跨境竞品断货调价的最新真实异动（带真实官方/竞品原链接与销售行动指令）并导出飞书多维表风格的 VIP 试阅样刊与破冰私信**，
以便 **潜在买单老板点开样刊即可核验昨日真实标讯/竞品断货证据，零信任阻力支付 ¥9.9 试阅并转化为包年高续费客户**。

### US-FD013-002: 飞书多维表格 7 列 Schema 免手工自动建表与富交互群卡片每日云端推送
作为 **独立 AI 变现个体**，
我想要 **通过一条 CLI 命令或 GitHub Actions 每日早 07:47 自动巡检工作流完成飞书多维表 7 列字段自动校验建置、增量去重写入及飞书群富交互卡片（Interactive Card）推送**，
以便 **无需自备常驻服务器即可每天准时向付费年费订阅客户交付零噪音高价值情报**。

---

## 3. 验收标准（Acceptance Criteria）

### AC-FD013-001: 双黄金垂域实时采集、飞书多维表格免建表 Schema 初始化与富交互卡片生成 [类型: 核心业务引擎] [状态: TODO]
WHEN 调用 `BeachheadSubscriptionService` 执行 `med_gov_tender`（医疗器械/高校政采招投标）、`cross_border_ecom`（跨境精品竞品断货与调价）或 `all` 巡检
THE SYSTEM SHALL：
1. 采集并结构化清洗每个切口不少于 4 条带真实可核验 URL（严禁 `example.com` 假链接）、优先级别（`P0`/`P1`）、买方机构或竞品品牌、区域/价格异动幅度、销售必胜行动建议（`win_action`）及 14 位 SHA1 幂等 `record_key` 的 `BeachheadAlertRecord`；
2. 生成对齐 7 列标准多维表格字段（`异动标题`、`优先级别`、`结构化商业摘要`、`原始出处链接`、`去重主键`、`捕获时间`、`客户反馈标记`）的导入数组、CSV 文本、飞书群机器人富交互卡片负载（`msg_type == "interactive"`）以及配套的闲鱼 `¥9.9` 自动发货商品卡文案与 Day-5 包年升单战报话术；
3. 提供 `ensure_feishu_bitable_schema` 与 ` pipeline_runner.py --init-feishu-schema` 能力，可通过飞书 OpenAPI 自动补齐缺失的标准多维表格字段并执行幂等增量写入。

### AC-FD013-002: 真机交付台垂域升级、FastAPI/CLI 抢滩专线接口与云端每日飞书巡检工作流 [类型: API / CLI / 云端自动化] [状态: TODO]
WHEN 请求 `GET /api/beachhead/patrol`、`POST /api/beachhead/patrol`、`POST /api/studio/opp_0f180db43a15/execute` 或运行 `python3 -m backend.cli beachhead patrol`
THE SYSTEM SHALL：
1. 返回或刷新双切口完整 `BeachheadPatrolReport` 并同步导出静态快照 `frontend/data/beachhead_patrol.json`；当传入未知 `wedge` 时返回 `HTTP 400`；
2. 将 `ScenarioLiveExecutor` 对 `opp_0f180db43a15`（及医疗招采/跨境竞品关键词）的真机交付升级为真实垂直情报输出（含多维表格 7 列 JSON、飞书交互卡片 JSON 与带首条真实公告/断货 SKU 证据的破冰开发信），并将双切口真实 VIP 样刊归档至 `frontend/data/deliveries/`；
3. 提供 `.github/workflows/feishu_beachhead_patrol.yml` 云端工作流（每日 `47 23 * * *` UTC 即北京时间 `07:47` 自动巡检 + `workflow_dispatch` 手动触发，采用独立 `deploy-pages` v4 部署更新）。

### AC-FD013-003: 双模前端「场景1 · 飞书高续费订阅抢滩专线控制台」与 11 维严格审计零溢出收敛 [类型: 双模前端与质量门禁] [状态: TODO]
WHEN 用户在 FastAPI 在线模式或 GitHub Pages 纯静态离线模式下进入投产工坊（默认选中 `opp_0f180db43a15`）或执行 `python3 -m backend.cli audit --strict`
THE SYSTEM SHALL：
1. 在投产工坊展示 `#studio-beachhead-panel`（「🎯 场景1 · 飞书高续费订阅抢滩专线控制台 (CVI 90)」），支持一键切换「🏥 医疗器械/高校政采招投标雷达」与「🌎 跨境精品竞品断货与调价雷达」，实时预览最新结构化异动列表、一键填入真机交付台生成客户专属样刊、一键复制飞书群交互卡片 JSON / 多维表 CSV / 闲鱼 `¥9.9` 试阅收单文案，并在 `375x812` 手机竖屏视口下零横向溢出；
2. 通过包含第 11 项不变量 `CHK_SCENARIO1_BEACHHEAD` 在内的全部 **11** 项严格闭环审计（`score == 100, total_checks == 11, passed_checks == 11, gaps == []`）；若 `beachhead_patrol.json` 缺失或混入 `example.com` 假占位链接，`audit --strict` MUST 以退出码 `1` 拦截。
