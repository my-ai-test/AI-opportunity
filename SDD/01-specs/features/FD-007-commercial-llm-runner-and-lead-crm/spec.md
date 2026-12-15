---
title: "真机商用 LLM 交付引擎升级与买方实单线索转化 CRM 工坊"
type: feature-spec
id: "007"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: ["001", "005", "006"]
required_by: ["008"]
layer: "B"
mvp: true
release: "v2.3.0"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-007: 真机商用 LLM 交付引擎升级与买方实单线索转化 CRM 工坊

## 概述

消除独立超级 AI 专家从「拿到买单线索与投产包」到「真实交付客户成品并跟踪签单入账」之间的两处实战断层：
1. **六大赛道真机 LLM 商用交付引擎（`pipeline_runner.py` v2）**：将导出的投产脚本从通用模板升级为真正调用 OpenAI/DeepSeek 兼容 `/chat/completions` API 的零第三方依赖生产脚本，按响应 `usage`（`prompt_tokens` / `completion_tokens`）精确核算人民币 Token 算力成本并联动 `CostCircuitBreaker` 硬熔断；支持 `--dry-run` 按六大赛道输出高仿真定制样稿，并在 `--report-ledger` 回传实盘账本时自动携带幂等 `external_order_id` 与 `X-Webhook-Secret` 签名头；
2. **买方实单线索跟进转化 CRM 与一键定制破冰提案**：为每条 `payable_lead` 提供跟单状态机（`new` 待触达 → `contacted` 已破冰 → `negotiating` 议价中 → `won` 已成交回款 → `archived` 已归档），支持针对具体买方线索与目标机会一键生成融合痛点与前置样稿的**个性化破冰开发信 / 悬赏认领提案**；当线索标记为 `won` 并填写成交金额时，自动幂等联动 `RevenueLedgerService` 完成收款入账与机会价值分飞轮重算。

**范围边界（Out of Scope）**:
- 定制破冰提案生成后由人工审核复制投递，不自动模拟登录第三方社区批量群发私信。

---

## 用户故事

### US-001: 用导出的投产脚本直接连接大模型产出可交付商用成品
作为 **已接单准备交付的超级个体**，
我想要 **解压 `.zip` 后配置 `LLM_API_KEY` 运行 `pipeline_runner.py --input "..."`，即可真正调用大模型生成对应赛道的完整商用交付物，并按真实 Token 消耗执行算力硬熔断与 Webhook 签名记账**，
以便 **无需二次改写脚本就能安全、低成本地向真实付费客户交付高质量成品**。

### US-002: 追踪实单线索跟进进度并在签单时自动入账
作为 **每日跟进多条悬赏单与痛点求助帖的独立经营者**，
我想要 **标记每条买单线索所处的跟单阶段（待触达/已破冰/议价中/已成交/归档），并在点击「已成交」时自动将成交额记入对应专案的实盘账本**，
以便 **不错过任何高意向客户，且无需在多处重复手工记账**。

### US-003: 针对具体买方痛点一键生成定制破冰提案
作为 **向买方发起首轮私信或 GitHub Issue 认领的专家**，
我想要 **点击某条具体线索即可生成融合该买方痛点细节、预算以及我方实测样稿指标的定制破冰提案**，
以便 **告别千篇一律的群发模板，显著提升首单回复率与签单胜率**。

---

## 业务规则（BR）

- **BR-FD007-01（真机 LLM 调用与精确 Token 计费熔断）**：生成的 `pipeline_runner.py` 仅使用 Python 标准库（`urllib.request` 等），配置 `LLM_API_KEY` 且未开启 `--dry-run` 时调用 `{LLM_BASE_URL}/chat/completions`，按返回 `usage.prompt_tokens` 与 `usage.completion_tokens` 折算人民币成本并执行 `CostCircuitBreaker.charge`；`--report-ledger` 回传时必须附带非空幂等 `external_order_id` 并在配置 `RADAR_LEDGER_WEBHOOK_SECRET` 时发送 `X-Webhook-Secret` 请求头。
- **BR-FD007-02（线索签单与实盘账本幂等联动）**：当通过 `PATCH /api/leads/{lead_id}/state` 将线索设为 `crm_status="won"`，且携带有效 `linked_fingerprint` 与 `deal_amount_yuan > 0` 时，系统自动以 `external_order_id = f"lead_won_{lead_id}"` 向 `RevenueLedgerService` 写入 `revenue` 流水；重复提交同一线索 `won` 状态不得重复累加营收。
- **BR-FD007-03（定制提案合规风控）**：`POST /api/leads/pitch` 生成的破冰话术不得包含平台高危违规硬导流/夸大暴富词（如 `加微信`、`稳赚不赔`、`日入过万`），同时自动嵌入具体线索标题核心痛点与专案验证亮点。

---

## 验收标准（AC）

### AC-FD007-001: 六大赛道真机 LLM 交付脚本生成、Token 计量熔断与 Webhook 签名幂等回传 [类型: 核心生产管线] [状态: DONE]
WHEN 针对任一变现赛道机会调用 `ExecutionStudioService.build_package` 导出 `pipeline_runner.py` 并运行（含 `--dry-run` 及配置本地 Mock OpenAI `/chat/completions` + Webhook 服务实跑）
THEN 脚本通过 `ast.parse` 校验；在 `--dry-run` 下输出赛道专属结构化成品；在实跑模式下真实请求 `/chat/completions`、解析 `usage` Token 数量精确计入 `CostCircuitBreaker`，且 `--report-ledger` 向 Webhook 发送带 `external_order_id` 与 `X-Webhook-Secret` 的幂等成本回传请求。

### AC-FD007-002: 买方实单线索 CRM 状态流转、持久化与签单自动入账 [类型: 状态机与账本联动] [状态: DONE]
WHEN 调用 `PATCH /api/leads/{lead_id}/state` 将买单线索从 `new` 流转至 `contacted` 再流转至 `won`（附带 `linked_fingerprint` 与 `deal_amount_yuan`），随后查询 `GET /api/leads` 与 `GET /api/ledger/summary`
THEN 线索列表准确返回持久化的 `crm_status="won"` 与备注（同步导出 `leads_crm.json` 供跨容器恢复），实盘账本自动新增一笔对应金额的 `revenue` 订单并将专案晋升为 `proven_winner`；重复提交同一 `lead_id` 的 `won` 状态时保持幂等不重复累加营收。
IF `linked_fingerprint` 非空但在机会市场中不存在
THEN 返回 `HTTP 404 Not Found`。

### AC-FD007-003: 面向具体买方线索与专案的一键定制破冰提案生成 [类型: 获客转化] [状态: DONE]
WHEN 调用 `POST /api/leads/pitch` 传入具体买单线索（`lead_id` 或线索标题/痛点摘要）与目标市场机会 `fingerprint`
THEN 系统返回包含定制主题行（`subject_line`）、融合该线索痛点与专案实测交付亮点的破冰正文（`pitch_body`）、建议报价档位（`recommended_price`）及前置样稿交付清单的结构化提案，且正文 0 命中平台违禁导流词。
IF `fingerprint` 在机会市场中不存在
THEN 返回 `HTTP 404 Not Found`。

---

## 端点覆盖矩阵

| 端点 | 方法 | AC 编号 | 覆盖层次 |
|---|---|---|---|
| `/api/studio/{fingerprint}/package` | GET | AC-FD007-001 | L1, L2, L3 |
| `/api/leads` | GET | AC-FD007-002 | L1, L5 |
| `/api/leads/{lead_id}/state` | PATCH | AC-FD007-002 | L1, L3, L6 |
| `/api/leads/pitch` | POST | AC-FD007-003 | L1, L2, L6 |
