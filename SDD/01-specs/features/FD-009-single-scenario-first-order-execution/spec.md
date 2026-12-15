---
title: "单场景首单变现真机实战引擎、高胜率实单线索精筛与带证据破冰交付闭环"
type: feature-spec
id: "009"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: ["005", "006", "007", "008"]
required_by: []
layer: "B"
mvp: true
release: "v2.4.0"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-009: 单场景首单变现真机实战引擎、高胜率实单线索精筛与带证据破冰交付闭环

## 概述

聚焦「让独立超级个体在单个具体场景真正跑通首单交付并收到第一笔钱」的最后一公里差距，解决线上审计暴露的五大实战断点：
1. **实单买方线索保额落盘与高胜率可抢度精筛**：修复 `DualAgentOrchestrator` 中 `signals[:24]` 截断导致 `latest.json` 丢失全部 `payable_lead` 的缺陷，采用保底配额选择策略确保高胜率买单线索100%写入静态与在线研报；修复 Algolia HN `Ask HN` 多词查询语法缺陷以稳定捕获真实买方求助帖；升级多币种赏金提取（支持 `$`、`USDC`、`USDT`、`€`、`£`、`¥`，剔除 `$0` 伪赏金）与噪音过滤（剔除已分配 `assignees`、`DRAFT/testnet` 及靶场刷单仓），并为每条买单线索计算 **首单可抢度评分（`readiness_score` 0-100、`competition_level`、`win_action_hint`）**；
2. **单场景深度真机交付引擎（`ScenarioLiveExecutor` + `pipeline_runner.py` v3）**：针对四大最快出单场景输出真正达到付费交付标准的成品——① **网站体检修复场景（`problem_diagnosis`）**：真实抓取目标站点，对 HTTP 耗时、SEO 元标签、Canonical/OG、无障碍 `alt` 覆盖率、6 大安全响应头、`JSON-LD` 结构化数据等 10 项指标打分，并自动生成填入客户真实域名与标题的 `JSON-LD`、`Nginx/Cloudflare` 安全头、`HTML <head>` 与 `llms.txt` 可直接粘贴补丁包；② **开源悬赏接单场景（`auto_dev_delivery`）**：实时拉取 GitHub Issue 与仓库元数据，核验是否已被认领/关闭，提取代码线索并输出 `/attempt` 认领指令、Fail-to-Pass 测试骨架与 PR 验收清单；③ **飞书/Notion 行业监控订阅场景（`micro_saas_arbitrage`）**：实时拉取 JSON/RSS/网页源产出 VIP 样刊与多维表格导入包，并在 `pipeline_runner.py` v3 内置 `seen_state.json` 增量去重与 `--push-webhook` 飞书/企微真实卡片推送；④ **小红书图文虚拟资料场景（`social_content_matrix`）**：直接产出可高清截图发布的 **6 页 3:4 杂志感 HTML 视觉套卡** + 零违禁词文案 + 自动发货商品内容与 `settlement_and_delivery.md` 收款结算单；
3. **工坊内「首单真机实战交付台」与「带实测证据破冰信」双模联动**：新增 `POST /api/studio/{fingerprint}/execute` 及前端静态回退执行引擎；支持从任意买单线索一键带入目标 URL/选题，10 秒产出可下载成品文件（`.md` / `.html`）并将本次真机检出的具体客观缺陷/指标直接注入 1 对 1 破冰开发信。

**范围边界（Out of Scope）**:
- 不直接代用户在第三方电商或代码托管平台自动提交写操作（如自动发 PR 或自动群发私信），保持「AI 产出完整可交付成品与带证据破冰信 + 人工 30 秒终审投递」的合规风控边界。

---

## 用户故事

### US-001: 精准锁定无人认领、带明确预算且不踩坑的首单线索
作为 **准备立即出手拿第一单的独立 AI 开发者**，
我想要 **打开看板（含 GitHub Pages 静态端）就能看到真实保存下来的高可抢度悬赏单与买方求助帖，并一眼看清赏金金额、竞争拥挤度与防踩坑建议**，
以便 **不在 `$0` 假单、已有人认领单或靶场废单上浪费算力与时间**。

### US-002: 输入单个真实客户目标即可产出达到收费深度的交付补丁/视觉套卡
作为 **在闲鱼/小红书/Fiverr/GitHub 接单的超级个体**，
我想要 **输入一个真实独立站网址、GitHub 悬赏 Issue 链接、监控源或细分选题，立即获得带客户真实数据填充的修复补丁包、3:4 视觉杂志套卡或飞书 Webhook 增量推送包**，
以便 **无需手工拼凑就能直接作为前置样稿破冰或作为正式付费订单交付**。

### US-003: 将刚跑出的真机实测证据一键嵌入破冰信大幅提升首单回复率
作为 **正在向目标买方发送第一封破冰信息的超级个体**，
我想要 **把刚针对买方网址/Issue 跑出的真实诊断问题点或测试方案一键注入破冰开发信并下载样稿附件**，
以便 **用「先给真实高价值证据、再谈低门槛结算」实现高转化首单成交**。

---

## 业务规则（BR）

- **BR-FD009-01（买单线索保底配额与可抢度评分规则）**：研报构建 `raw_signals` 时必须优先保留按 `readiness_score` 降序排列的 `payable_lead` 信号（至少保留最多 10 条可用买单线索），严禁被前序技术论文信号截断；`extract_payout_hint` 对数值 `< 1` 的金额不得输出 `$0` 误导标签；草稿（`DRAFT` / `testnet`）或已分配执行人（`assignees` 非空）的悬赏线索必须下调 `readiness_score` 并标注高竞争预警。
- **BR-FD009-02（单场景真机交付客观证据与成本护栏）**：`ScenarioLiveExecutor` 与 `pipeline_runner.py` v3 产出的交付物必须包含非空客观实测证据项（`evidence_items`）、通过违禁词与 AI 套话护栏校验（`quality_passed`）、单次成本严格受 `max_cost_yuan` 熔断限制，且生成的 `proof_based_pitch_body` 必须嵌入本次目标的真实检测摘要而非泛化空话。

---

## 验收标准（AC）

### AC-FD009-001: 实单线索保底落盘、多币种赏金精筛、HN 痛点修复与可抢度评分 [类型: 线索精筛] [状态: DONE]
WHEN 采集器解析含 `USDC/USDT/$/¥` 与 `$0` 噪声及 `DRAFT`/多评论的悬赏和 `Ask HN` 痛点信号，并由 `DualAgentOrchestrator` 或 `select_balanced_raw_signals` 组装超过 24 条技术供给信号 + 买单线索的研报
THEN `extract_payout_hint` 准确识别 `15 USDC` / `$250` / `¥500` 且拒绝将 `$0` 或 `$0.02` 标为有效赏金；每条 `payable_lead` 具备合理的 `readiness_score`（无认领高赏金线索评分显著高于 `DRAFT`/高拥挤线索）与 `competition_level`；组装后的 `report.raw_signals` 100% 保留高分 `payable_lead` 而不被前 24 条技术论文截断。

### AC-FD009-002: 单场景深度真机交付引擎与 v3 商用投产脚本（补丁包 / 悬赏认领包 / Webhook 增量监控 / 3:4 视觉套卡） [类型: 场景交付] [状态: DONE]
WHEN 调用 `POST /api/studio/{fingerprint}/execute`（目标不存在返回 `404`）针对 `problem_diagnosis`、`auto_dev_delivery`、`micro_saas_arbitrage`、`social_content_matrix` 执行单场景真机交付，或运行导出的 `pipeline_runner.py` v3
THEN ① `problem_diagnosis` 输出 10 维站点健康分及带目标域名填充的 `JSON-LD`、`Nginx/Cloudflare` 安全头与 `llms.txt` 修复补丁；② `auto_dev_delivery` 输出悬赏可认领判定、`/attempt` 指令与 Fail-to-Pass 测试骨架；③ `micro_saas_arbitrage` 产出结构化多维表数据且 `pipeline_runner.py` 支持 `seen_state.json` 增量去重与 `--push-webhook` 真实卡片推送；④ `social_content_matrix` 输出可直接截图发布的 6 页 `3:4` HTML 视觉杂志套卡；投产包同时包含 `settlement_and_delivery.md` 报价验收结算单，且 `proof_based_pitch_body` 嵌入本次实测证据。

### AC-FD009-003: 双模前端「首单真机实战交付台」与线索一键带入破冰闭环 [类型: 前端闭环] [状态: DONE]
WHEN 用户在服务端模式或 GitHub Pages 静态模式下打开「L3 投产工坊 & 实盘账本」
THEN 买单线索卡片展示 `readiness_score` 可抢度徽章与「填入真机交付台」快捷按钮；点击运行真机交付后实时展示实测证据摘要、成品预览、一键下载成品文件（`.md` / `.html`）及一键复制带实测证据破冰信按钮，移动端竖屏（`< 640px`）零重叠无横向溢出。

---

## 端点覆盖矩阵

| 端点 / 入口 | 方法 | AC 编号 | 覆盖层次 |
|---|---|---|---|
| `/api/leads` | GET | AC-FD009-001 | L1, L2 |
| `/api/studio/{fingerprint}/execute` | POST | AC-FD009-002, AC-FD009-003 | L1, L2, L3, L6 |
| `/api/studio/{fingerprint}/package` | GET | AC-FD009-002 | L1, L3 |
