---
title: "机会真机实验调试沙箱与分层分级机会市场"
type: feature-spec
id: "001"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: []
required_by: []
layer: "C"
mvp: true
release: "v2.0"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-001: 机会真机实验调试沙箱与分层分级机会市场

## 概述

解决仅靠理论分析导致「纸面高 ROI、实操走不通」的痛点，为六大 AI 变现赛道构建可调参的沙箱验证探针（产出真实交付物样稿、技术可行性断言与单笔实测净毛利账本），并建立受硬门禁约束的四阶正向漏斗 + 证伪淘汰机会市场，打通高价值机会向 `openSDD` 工程立项规格的持续演进闭环。

**范围边界（Out of Scope）**:
- 不在沙箱探针中向第三方社媒或开源仓库自动执行不可逆的公开发帖或盲提垃圾 PR（仅执行只读真机探测、本地样稿渲染生成与成本毛利核算）。
- 不包含第三方支付平台实盘资金结算对账（归属后续 `FD-003`）。

---

## 用户故事

### US-001: 机会真机沙箱实验与参数调试
作为 **超级个体创业者**，
我想要 **对任意候选变现机会调整关键业务参数并在沙箱中运行真机验证探针，直观查看生成的样稿、技术可达性断言、实测耗时与单笔净毛利账本**，
以便 **在投入大量开发和运营精力前快速识别伪机会、调试跑通最小可行链路**。

### US-002: 机会市场分层分级门禁流转
作为 **产品决策者**，
我想要 **所有发现的变现机会统一沉淀在持久化机会市场中，按「L0 候选 -> L1 沙箱调试 -> L2 可实现 -> L3 高价值投入」及「证伪淘汰库」分级流转，且只有实测通过的机会才能进入可实现与高价值阶段**，
以便 **聚焦真正跑通的高价值机会，同时利用证伪记录防止上游 Agent 重复推荐死路**。

### US-003: 高价值机会衔接 openSDD 立项演进
作为 **遵循 SDD 的技术负责人**，
我想要 **当某个可实现机会晋升为 L3 高价值重点投入阶段时，系统自动生成符合 `openSDD` 规范的 `L1-FEATURE_SPEC.md` 规格书草案**，
以便 **无缝启动该变现管线的受控工程化开发与持续迭代**。

---

## 验收标准

### AC-FD001-001: 六大变现赛道参数化沙箱探针执行 [类型: 沙箱核心] [状态: DONE]
WHEN 用户或自动跑批管线针对六大变现赛道（`social_content_matrix`、`auto_dev_delivery`、`video_generation`、`problem_diagnosis`、`qa_revenue_share`、`micro_saas_arbitrage`）中的任意机会调用沙箱运行器并传入自定义或默认调试参数
THE SYSTEM SHALL 执行对应赛道的验证探针，返回包含非空产出物样稿（`sample_artifact_content`）、结构化断言列表（`assertions`）、单笔经济账本（`ledger`，含收入、API成本、净毛利率、耗时）及调试日志（`debug_logs`）的 `SandboxExperimentResult`。

### AC-FD001-002: 沙箱成本倒挂与不可行参数证伪拦截 [类型: 调试与证伪] [状态: DONE]
WHEN 沙箱探针运行时的输入参数或探测结果导致单笔净毛利率 `<= 0%`、存在合规违禁词或关键前置技术断言失败
THE SYSTEM SHALL 将实验结果判定为 `passed = false`，计算低于门禁阈值的 `feasibility_score`，并在 `failure_root_cause` 与 `next_tuning_hint` 中给出具体失败原因与调参建议。

### AC-FD001-003: 新洞察机会自动入库 L0 候选池与跑批自动冒烟验证 [类型: 管线协同] [状态: DONE]
WHEN 双 Agent 管线生成新一期研报机会列表
THE SYSTEM SHALL 将新机会自动注册或合并更新至机会市场（初始阶段为 `L0_CANDIDATE`），并对未验证的高优候选机会自动执行云端沙箱冒烟实验（`execution_mode = "auto_smoke"`），使静态看板与服务端均具备实测证据。

### AC-FD001-004: Gate 1 硬门禁——通过沙箱实测自动晋升 L2 可实现库 [类型: 状态机门禁] [状态: DONE]
WHEN 处于 `L0_CANDIDATE` 或 `L1_SANDBOX` 阶段的机会完成沙箱实验且 `passed == true`、`feasibility_score >= 70`、`ledger.net_margin_pct > 0`
THE SYSTEM SHALL 自动将该机会阶段晋升至 `L2_FEASIBLE`（可实现机会库），按理论 ROI、实测可行性分与自动化率重算综合价值分与 `S/A/B/C` 价值等级，并写入 `transition_history`。

### AC-FD001-005: 未验证机会越级流转强拦截 [类型: 状态机门禁] [状态: DONE]
WHEN 调用阶段流转接口尝试将一个没有任何 `passed == true` 沙箱实验记录的机会流转至 `L2_FEASIBLE` 或 `L3_HIGH_VALUE`
THE SYSTEM SHALL 拒绝该流转请求（API 返回 HTTP 422 及明确门禁错误提示），保持原阶段不变。

### AC-FD001-006: 晋升 L3 高价值阶段自动生成 openSDD 立项规格草案 [类型: SDD 协同] [状态: DONE]
WHEN 具备通过实验证据的 `L2_FEASIBLE` 机会被晋升至 `L3_HIGH_VALUE`（高价值重点投入阶段）
THE SYSTEM SHALL 更新阶段为 `L3_HIGH_VALUE`，并自动生成包含 YAML Frontmatter、概述、用户故事及 EARS 格式验收标准的 `openSDD` Feature Spec Markdown 草案（`sdd_spec_draft`），可通过详情接口与 SDD 导出接口获取。

### AC-FD001-007: 证伪淘汰库沉淀与上游 Agent 2 负向避坑反哺 [类型: 闭环反馈] [状态: DONE]
WHEN 机会被流转至 `FALSIFIED`（证伪淘汰库）并附带证伪原因
THE SYSTEM SHALL 持久化保存其 `falsified_reason`，且在后续触发 Agent 2 研究变现机会时将已证伪条目列表作为负向避坑上下文传入，防止已证伪机会再次作为未验证新推荐覆盖市场状态。

### AC-FD001-008: 机会市场跨无状态 CI 容器静态持久化与前端双模可用 [类型: 双模持久化] [状态: DONE]
WHEN 在无状态临时容器（如 GitHub Actions 新实例）中初始化数据库并执行静态快照导出
THE SYSTEM SHALL 先从仓库已追踪的 `frontend/data/marketplace.json` 恢复既有机会市场阶段、实验证据与流转历史，合并本次新增更新后重新导出 `marketplace.json`，确保前端「机会市场」与「实验沙箱」界面在 FastAPI 与 GitHub Pages 双模式下均完整可交互。
