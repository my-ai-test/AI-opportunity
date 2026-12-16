---
title: "全场景七阶端到端变现用户旅程架构、飞书多维表格直连建置与客户反馈持续优化闭环"
type: feature-spec
id: "011"
status: "approved"
priority: "P0"
created: "2026-12-16"
author: "AI Opportunity Team"
depends_on: ["001", "005", "006", "008", "009", "010"]
required_by: []
layer: "C"
mvp: true
release: "v2.6.0"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
user_journey_ref: "SDD/01-specs/USER_JOURNEY_SPEC.md v1.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-011: 全场景七阶端到端变现用户旅程架构、飞书多维表格直连建置与客户反馈持续优化闭环

## 概述

针对此前每个变现机会只分析「中间生产环节」、忽略了真实商业落地前后两端全链路闭环的重大设计短板，本特性将**七阶端到端商业用户旅程（7-Stage End-to-End Commercial User Journey）**植入项目的权威规格层、Agent 2 生成协议、全量存量机会档案、投产工坊（含飞书多维表格建表与自动更新直连能力）、售后客户反馈迭代台及自动化收敛门禁：

1. **权威用户旅程规格与全机会强制七阶端到端旅程拆解（`EndToEndUserJourney`）**：
   每个机会（含存量 15 个专案及未来 Agent 2 新生成的每一个专案）都必须结构化展开 7 个端到端生命周期阶段：
   - **阶段 1 · 账号注册与空间开通（`account_and_registration`）**：明确需注册的目标平台账号类型（个人号/专业号/飞书免费团队空间/Algora 开发者号等）、注册路径与基础权限开关；
   - **阶段 2 · 资质认证与零门槛冷启动绕行（`kyc_and_certification`）**：明确是否需要实名认证、保证金、创作者等级、营业执照、软著备案或海外 `W-8BEN` 税务表，审核周期多长，以及**无资质时的合规个人冷启动替代方案**；
   - **阶段 3 · 交付载体初始化建置（`workspace_and_asset_provisioning`）**：明确业务载体如何从零建好并自动更新——如针对**飞书/Notion 自动化监控订阅专案**，内置完整的**飞书多维表格（Bitable）标准字段 Schema、视图权限隔离方案及飞书 OpenAPI `app_token`/`table_id` 自动建记录与增量更新代码**；
   - **阶段 4 · 收款渠道配置、触发方式与到账时间（`payment_and_settlement`）**：明确个人/主体配什么收款工具（闲鱼担保/知识星球/小报童/微信收款码/Stripe Express/PayPal/USDC）、什么节点触发收款、**具体什么时间到账（`T+0` 即时 / `T+3~7` / `Net-30` 次月结）及平台抽佣费率**；
   - **阶段 5 · 获客破冰、首单交付与防扯皮验收（`delivery_and_acceptance_journey`）**：买方从看到钩子样稿到下单、开通权限与客观验收的完整交互路径；
   - **阶段 6 · 售中售后客户反馈采集机制（`feedback_collection_mechanism`）**：交付后如何收集客户 `Feedback`（如飞书推送卡底部的「有用/误报噪音/新增监控源」快捷反馈、买家追评、PR Review 意见）及关键健康指标；
   - **阶段 7 · 基于反馈的改进优化与续费扩品飞轮（`iteration_and_expansion_loop`）**：收到反馈后如何优化规则/Prompt/交付物、促成试阅转年费续订及高客单企业定制版扩品。
2. **飞书多维表格（Feishu Bitable）直连自动更新与 `user_journey_playbook.md` 投产包升级**：
   `StudioPackage`（服务端与纯静态端双模 `.zip`）新增第 8 份核心文件 `user_journey_playbook.md`（完整 7 阶开户/认证/收款账期/飞书建表/售后反馈问卷 SOP），并在 `pipeline_runner.py` v4 与 `.env.example` 中内置**飞书开放平台多维表格直连写入（`FEISHU_APP_ID` / `FEISHU_APP_SECRET` / `FEISHU_BITABLE_APP_TOKEN` / `FEISHU_BITABLE_TABLE_ID` + `--sync-feishu-bitable`）**，真正解决“不仅推群消息，还要在飞书建立并自动更新那张多维表格”的实战诉求。
3. **可交互「7 阶旅程准备度打勾清单」与「客户反馈 & 优化迭代台（Feedback Loop）」**：
   在机会详情抽屉与投产工坊展示可视化 7 阶端到端用户旅程地图，支持逐阶勾选准备进度；新增客户反馈与改进项持久化（`FeedbackEntry`：`GET/POST/PATCH /api/feedback`、`python3 -m backend.cli feedback`、`frontend/data/feedbacks.json` 及静态 `localStorage` + GitHub Actions 云端同步），并在 `DualAgentOrchestrator` 中将真实客户反馈与待优化点注入 `Agent 2` 提示词上下文，驱动方案持续自我进化。
4. **九维端到端收敛硬门禁（`CHK_E2E_USER_JOURNEY`）**：
   升级 `MonetizationReadinessAuditor`（`cli audit --strict`）至 **9 项硬不变量**，强制校验 `USER_JOURNEY_SPEC.md` 存在且全量研报/机会市场中的**每一条机会**均具备非空 7 阶端到端用户旅程与 8 文件投产包契约。

---

## 用户故事（源自 `USER_JOURNEY_SPEC.md`）

### US-001: 按 7 阶端到端用户旅程完成开户、认证、建表与收款准备（来源：`UJ-ONB-01-A`、`UJ-ONB-02-B`）
作为 **独立超级个体运营者**，
我想要 **在点开任意一个变现机会时，一眼看清从账号注册、是否需要额外资质认证（及无执照替代方案）、如何在飞书等平台建好交付载体，到配置什么收款方式、怎么收款、几天到账（T+N）的完整 7 阶端到端旅程并能逐项打勾确认**，
以便 **在动手写代码或发帖前扫清所有准入与收款盲区，不走做到一半发现无法认证或收不了款的弯路**。
- **INVEST 自检**：Independent(Y) · Negotiable(Y) · Valuable(Y) · Estimable(Y) · Small(Y) · Testable(Y)

### US-002: 一键按规范建立并自动更新飞书多维表格交付载体（来源：`UJ-ONB-01-A`、`UJ-DLV-02-C`）
作为 **运营飞书/Notion 行业监控订阅等数据服务专案的个体**，
我想要 **投产工程包直接提供飞书多维表格标准字段 Schema 以及支持 `tenant_access_token` 自动写入/更新多维表格记录的脚本参数（`--sync-feishu-bitable`）**，
以便 **5 分钟在飞书建好可对外付费共享的多维表格并实现 24h 自动增量更新**。
- **INVEST 自检**：Independent(Y) · Negotiable(Y) · Valuable(Y) · Estimable(Y) · Small(Y) · Testable(Y)

### US-003: 采集售后客户 Feedback 并转化为产品改进项反哺 Agent 2（来源：`UJ-FBK-01-D`）
作为 **追求长期复利与高续费率的业务主理人**，
我想要 **在投产工坊记录每条机会交付后的真实客户反馈（如误报噪音、新增监控源需求、买家好评或退订风险）与对应的优化改进动作，并同步回云端反哺 Agent 2**，
以便 **每个变现场景都能沿着「交付 → 反馈 → 优化 → 续费/扩品」持续迭代越做越稳**。
- **INVEST 自检**：Independent(Y) · Negotiable(Y) · Valuable(Y) · Estimable(Y) · Small(Y) · Testable(Y)

---

## 业务规则（BR）

- **BR-FD011-01（全机会 7 阶端到端旅程强制完备规则）**：系统中每一条 `MonetizationOpportunity` 与 `MarketplaceOpportunity` 必须携带非空 `user_journey`（`EndToEndUserJourney`），且 `stages` 严格覆盖 7 个标准生命周期阶段（开户注册、认证准入、载体建置、收款与账期、获客交付、反馈回收、优化扩品）；若 LLM 输出缺省或部分缺失，系统必须基于赛道、标题与目标平台特征确定性补齐差异化旅程细节。
- **BR-FD011-02（收款方式与到账周期显式透明规则）**：`user_journey.payment_and_settlement` 必须同时明确：① 推荐配置的收款通道；② 收款触发动作；③ 资金到账时间（如即时 `T+0`、`T+3~7`、`Net-30`）与预估平台抽佣/手续费；④ 无企业资质时的个人合规收款方案。
- **BR-FD011-03（售后反馈闭环与 Agent 2 反哺规则）**：客户反馈 `OpportunityFeedbackEntry` 支持 `"positive" | "bug_or_noise" | "feature_request" | "churn_risk"` 四类标签与 `"open" | "applied"` 改进状态；每次双 Agent 编排运行时，自动提取近期客户反馈与待优化点注入 `Agent 2` 提示词上下文。

---

## 验收标准（AC）

### AC-FD011-001: 全机会七阶端到端用户旅程建模、平台差异化生成与 Agent 2 / L3 规格联动 [类型: 领域模型与生成协议] [状态: DONE]
WHEN `Agent 2` 生成新机会、`MarketplaceService` 同步或回填存量机会，以及生成 `L3` 的 `openSDD` 立项规格书草案
THEN 每一条 `MonetizationOpportunity` 与 `MarketplaceOpportunity` 均包含完整的 `user_journey`（含 `account_and_registration`、`kyc_and_certification`、`workspace_and_asset_provisioning`、`payment_and_settlement`、`delivery_and_acceptance_journey`、`feedback_collection_mechanism`、`iteration_and_expansion_loop` 及长度为 `7` 的 `stages` 数组），针对飞书/Notion、小红书/闲鱼、GitHub/Algora、TikTok/推文、独立站体检、PartnerStack/知乎等不同平台精准给出账号类型、认证门槛与冷启动绕行、收款方式及具体到账时间（`T+0`/`T+7`/`Net-30`），且 `generate_opensdd_feature_spec` 自动内嵌端到端用户旅程章节。

### AC-FD011-002: 飞书多维表格直连更新投产包（8文件契约）与客户反馈优化闭环 API / CLI [类型: API / CLI / 投产包] [状态: DONE]
WHEN 构建任意赛道 `StudioPackage`（服务端与纯静态端）或调用 `/api/feedback`、`python -m backend.cli feedback`
THEN 投产包完整包含 `8` 份文件（新增 `user_journey_playbook.md`，且 `pipeline_runner.py` v4 通过 `ast.parse` 编译并内置飞书多维表格字段 Schema 与 `--sync-feishu-bitable` OpenAPI 自动新增/更新记录能力）；`POST /api/feedback`、`GET /api/feedback`、`PATCH /api/feedback/{feedback_id}`、`POST /api/feedback/import` 与 `cli feedback record / resolve / import-json` 成功持久化反馈与改进状态至 SQLite 及 `frontend/data/feedbacks.json`，且非法 `fingerprint` 返回 `404 Not Found`（`errorCode = "errorcode.radar.feedback.opportunityNotFound"`）。

### AC-FD011-003: 双模前端七阶旅程地图、准备度清单、反馈迭代工作台与九维零 Gap 审计门禁 [类型: 双模前端与收敛门禁] [状态: DONE]
WHEN 在纯静态无后端模式（`375×812` 手机视口）或全栈模式下打开机会详情抽屉与投产工坊，并执行 `python -m backend.cli audit --strict`
THEN 前端清晰渲染 7 阶端到端用户旅程地图、可持久化勾选的准备度进度清单（Onboarding Checklist）及「客户反馈与持续优化迭代台」（零横向溢出、支持导出反馈 JSON 同步云端）；`cli audit --strict` 全部 `9` 项端到端不变量（含新增 `CHK_E2E_USER_JOURNEY` 核验 `USER_JOURNEY_SPEC.md`、全量快照机会 7 阶旅程完备度与 8 文件投产包对齐）达成 `passed == True`、`score == 100`、`gaps == []`。

---

## 端点覆盖矩阵

| 端点 / 入口 | 方法 | AC 编号 | 覆盖层次 |
|---|---|---|---|
| `/api/feedback` | GET | AC-FD011-002 | L1, L5 |
| `/api/feedback` | POST | AC-FD011-002 | L1, L2, L6 |
| `/api/feedback/{feedback_id}` | PATCH | AC-FD011-002 | L1, L4, L6 |
| `/api/feedback/import` | POST | AC-FD011-002 | L1, L2 |
| `python -m backend.cli feedback` | CLI | AC-FD011-002 | L1, L3 |
| `/api/studio/{fingerprint}/package` | GET | AC-FD011-002 | L1, L2 |
| `/api/audit/readiness` / `cli audit --strict` | GET / CLI | AC-FD011-003 | L1, L2, L3 |
