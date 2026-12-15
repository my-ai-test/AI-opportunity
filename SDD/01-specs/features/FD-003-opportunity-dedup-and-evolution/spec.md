---
title: "机会市场跨期语义去重归并、存量感知拓新与沙箱差异化测算"
type: feature-spec
id: "003"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: ["001", "002"]
required_by: []
layer: "B"
mvp: true
release: "v2.1.0"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-003: 机会市场跨期语义去重归并、存量感知拓新与沙箱差异化测算

## 概述

解决多轮定时/手动跑批后，大模型对同一商业变现闭环微调标题措辞（例如「飞书/Notion 行业自动化监控系统订阅（竞品/舆情/招聘/价格监控）」与「飞书/Notion 行业自动化监控订阅系统」）导致 SHA-1 指纹漂移、在 `L2_FEASIBLE` 可实现机会库及 `L0_CANDIDATE` 候选池中产生跨期同源重复条目的问题。通过「事前存量账本注入与去锚定拓新 + 事中规范化业务键与多维相似度归并 + 沙箱机会级定制参数注入 + 存量幂等归并清洗」四层机制实现高质量机会演进。

**范围边界（Out of Scope）**:
- 不引入外部重量级向量数据库服务；语义相似度归并采用零外部依赖的中文双字词元（2-gram）/ 英文词元规范化与多维特征相似度引擎，保证离线测试与 GitHub Actions 无状态容器 100% 确定性运行。

---

## 用户故事

### US-001: 跨期同源机会自动归并与验证状态继承
作为 **查看机会市场的决策者**，
我想要 **系统自动识别并合并跨期研报中商业本质相同的机会变体，保留其最高已验证阶段（如 L2/L3）与实测证据并累加跨期印证次数**，
以便 **L2 可实现机会库保持高度精炼无重复，同时直观看到哪些机会被多期技术信号反复印证**。

### US-002: Agent 2 存量感知拓新与证伪变体拦截
作为 **依赖每日定时跑批获取新机会的用户**，
我想要 **Agent 2 在生成变现方案时感知当前机会市场的存量活跃账本与证伪淘汰库，对已有方案显式演进升级、对新名额挖掘差异化细分切口，并拦截已证伪死路的换词重现**，
以便 **每日研报持续产出真正有增量价值的变现新切口，且不会对同一高 ROI 机会重复发送紧急告警**。

### US-003: 同赛道细分机会的沙箱差异化测算
作为 **在实验沙箱评估细分方案可行性的运营者**，
我想要 **每个细分机会可携带契合自身定价与转化假设的建议沙箱测算参数（`sandbox_params_hint`）参与自动冒烟与沙箱预填**，
以便 **同赛道下不同细分打法能够跑出有区分度的单笔经济账本，而非全部复用静态默认数字**。

---

## 业务规则（BR）

- **BR-FD003-01（同赛道归并边界与防误合并门限）**：仅允许在相同 `track` 内执行归并；命中归并须满足以下任一条件：① 显式 `matched_fingerprint` 指向同赛道已有条目；② 剥离括号副标题与通用噪音词后的 `canonical_key` 完全一致；③ 满足最低标题核心相似度护栏（`title_similarity >= 0.42`）且复合相似度 `composite_similarity = 0.55 * title_similarity + 0.25 * platform_similarity + 0.20 * tagline_similarity >= 0.40`（或 `title_similarity >= 0.68`）。同赛道但核心业务切口不同的机会（如「跨境商品混剪带货」与「小说推文漫剧连载」）严禁误合并。
- **BR-FD003-02（最高阶段与实测资产保护）**：两条机会归并时，阶段优先级按 `FALSIFIED`（防死路复活） / `L3_HIGH_VALUE > L2_FEASIBLE > L1_SANDBOX > L0_CANDIDATE` 保留已验证高阶状态、最新通过的沙箱实验证据、`sdd_spec_draft`、收藏状态及个人备注；被归并的差异标题记入 `merged_titles`，`report_occurrences` 累加。

---

## 验收标准（AC）

### AC-FD003-001: 规范化业务键与同赛道多维相似度自动归并 [类型: 校验与状态归并] [状态: DONE]
WHEN `MarketplaceService.sync_opportunities_from_report` 同步新一期研报机会列表至机会市场
THEN 系统对同赛道同源变体（如括号增减、词序颠倒或同义措辞）自动归并至存量主档案：保留主档案最高验证阶段与沙箱实测记录，`report_occurrences` 增加，差异标题写入 `merged_titles`，增量合并 `reference_links` 与 `tech_stack_required`，并将主 `fingerprint` 回写至当期 `MonetizationOpportunity` 对象以联动 `alert_history` 防重复告警；同赛道异构细分机会保持独立建档。

### AC-FD003-002: Agent 2 存量机会账本注入、提示词去锚定与证伪语义拦截 [类型: 上下文与生成约束] [状态: DONE]
WHEN `DualAgentOrchestrator` 调用 `MonetizationResearchAgent.research`
THEN 系统向 Agent 2 同时注入存量活跃机会摘要（`existing_inventory`）与已证伪记忆（`falsified_memory`），`AGENT2_SYSTEM_PROMPT` 不再硬编码具体产品标题示例，支持解析 `matched_fingerprint` 与 `sandbox_params_hint`；若候选机会命中 `falsified_memory` 的精确指纹或同赛道高相似度变体，系统自动将其过滤拦截。

### AC-FD003-003: 机会级 `sandbox_params_hint` 注入与白名单类型安全测算 [类型: 沙箱探针校验] [状态: DONE]
WHEN 机会携带 `sandbox_params_hint` 调用 `get_default_params_for_track` 或 `SandboxExperimentRunner.run_probe`
THEN 系统仅提取当前赛道预设字段白名单内的参数并完成数值/字符串安全转换以覆盖赛道静态默认值，同时保持用户手动传入的 `custom_params` 优先级最高；IF `sandbox_params_hint` 含未知字段或非法数值文本，THEN 系统安全忽略异常字段并回退至赛道预设默认值而不中断探针执行。

### AC-FD003-004: 存量重复机会幂等清洗端点、静态快照自动收敛与前端归并展示 [类型: API与UI] [状态: DONE]
WHEN 调用 `POST /api/marketplace/compact` 或执行 `Database.export_static_snapshots` 导出静态快照，以及前端加载 `marketplace.json` 渲染机会卡片与详情抽屉
THEN 后端幂等合并存量同源重复机会、清理被合并冗余记录并返回 `{ "merged_count": int, "remaining_count": int, "merged_pairs": list }`，同步更新 `frontend/data/marketplace.json`；前端对 `report_occurrences > 1` 的机会展示「跨期印证 N 次」徽章，并在详情抽屉内展示 `merged_titles` 已归并同源方案列表。

---

## 端点覆盖矩阵

| 端点 / 核心入口 | 方法 | AC 编号 | 覆盖层次 |
|---|---|---|---|
| `MarketplaceService.sync_opportunities_from_report` | Service | AC-FD003-001 | L1, L2, L3, L6 |
| `MonetizationResearchAgent.research` | Agent | AC-FD003-002 | L1, L3, L6 |
| `SandboxExperimentRunner.run_probe` | Service | AC-FD003-003 | L1, L2, L6 |
| `/api/marketplace/compact` | POST | AC-FD003-004 | L1, L4, L6 |
