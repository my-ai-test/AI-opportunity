---
title: "高确定性买单需求线索雷达与 L3 可商用投产交付工坊"
type: feature-spec
id: "005"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: ["001", "003", "004"]
required_by: ["006"]
layer: "B"
mvp: true
release: "v2.2.0"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-005: 高确定性买单需求线索雷达与 L3 可商用投产交付工坊

## 概述

站在「靠 AI 变现独立养活自己的超级个体」视角，补齐从「看懂机会分析」到「拿到真金白银买单线索并产出可上架/可运行商业成品包」的核心断层：
1. **需求侧买单线索雷达**：升级多源采集器，除技术供给信号外，专门提取带赏金金额/托管标识的活跃开源悬赏单与 Hacker News `Ask HN` 真实业务痛点求助线索，识别 `signal_intent`（`payable_lead` vs `tech_supply`）、预估赏金/预算及适配变现赛道；
2. **L3 可商用投产交付工坊（`ExecutionStudioService`）**：为任意机会一键生成可直接落盘运行与上架获客的完整工程交付包（含带单次 API 成本硬熔断护栏的自动化生产脚本 `pipeline_runner.py`、三级梯度定价与破冰开发信话术 `storefront_and_outreach.md`、首批商用样板成品、环境配置模板及 `.zip` 打包下载）。

**范围边界（Out of Scope）**:
- 生成的自动化脚本默认采用安全干跑（`--dry-run`）与人工终审卡点输出，严禁自动绕过平台规则执行无人监管违规群发。

---

## 用户故事

### US-001: 直接获取带买单意图的实单线索
作为 **寻找首单现金流的独立 AI 超级个体**，
我想要 **系统在采集技术论文之外，自动抓取并筛选带明确赏金或真实业务痛点的外部买单需求线索，并按六大变现赛道自动匹配**，
以便 **无需盲目找客户即可直接点击真实悬赏单或痛点求助帖切入报价与交付**。

### US-002: 一键导出可运行自动化生产脚本与获客上架物料包
作为 **准备将 L2/L3 验证机会投入实盘变现的运营者**，
我想要 **一键生成并下载包含可执行 Python 自动化管线脚本（内置成本熔断）、三级商品定价表、冷启动破冰私信话术及首批交付样稿的 `.zip` 商业投产包**，
以便 **在 1 小时内完成本地/云端部署与闲鱼/小红书/Fiverr/社群商品上架，打通真实交付最后一公里**。

---

## 业务规则（BR）

- **BR-FD005-01（买单线索分类与赏金提取）**：`SourceSignal` 显式区分 `signal_intent`（`"tech_supply"` | `"payable_lead"`）、`monetization_tracks`（适配赛道列表）与 `estimated_payout`（如 `"$150"` 或 `"SaaS/工具付费痛点"`）；悬赏采集优先提取标题或正文中含 `$数字` / `USD` / `Algora` / `Polar` 的高确定性开放任务。
- **BR-FD005-02（投产脚本成本熔断硬约束）**：生成的每个 `pipeline_runner.py` 必须内置 `MAX_UNIT_COST_YUAN` 算力成本硬熔断检查与 `--dry-run` 模式，且经 Python `ast.parse` 语法校验 100% 合法可运行。
- **BR-FD005-03（上架转化组件完整性）**：每个投产包必须包含至少 5 个标准文件（`README.md`、`.env.example`、`pipeline_runner.py`、`storefront_and_outreach.md`、`sample_deliverable.*`、`SDD/spec.md`），其中 `storefront_and_outreach.md` 必须包含三级定价梯度（引流款/标准款/高毛利包月或定制款）、冷启动破冰话术及交付验收边界条款。

---

## 验收标准（AC）

### AC-FD005-001: 买单需求线索识别、赏金解析与按赛道查询 [类型: 采集与查询] [状态: DONE]
WHEN `MultiSourceCollector` 采集或解析悬赏 Issue 与 `Ask HN` 痛点信号，或客户端调用 `GET /api/leads?track=<track>`
THEN 系统为实单需求信号正确标记 `signal_intent="payable_lead"`、提取 `estimated_payout`（如从 `"[$250 Bounty] Fix OAuth connector"` 提取 `"$250"`）并映射 `monetization_tracks`；`GET /api/leads` 返回按赛道过滤后的高意向买单线索列表。

### AC-FD005-002: 六大赛道可运行投产脚本与上架成交包生成 [类型: 核心生成管线] [状态: DONE]
WHEN 针对六大变现赛道中任一机会调用 `ExecutionStudioService.build_package` 或 `GET /api/studio/{fingerprint}/package`
THEN 系统返回包含项目标识、适配买单线索及完整文件清单（含 `pipeline_runner.py`、`storefront_and_outreach.md`、`.env.example`、`README.md`、首批样稿与 `SDD/spec.md`）的结构化投产包；其中 `pipeline_runner.py` 必须通过 Python `ast.parse` 语法解析且内置成本硬熔断逻辑，`storefront_and_outreach.md` 包含三级定价表与破冰开发信话术。
IF 请求的 `fingerprint` 在机会市场中不存在
THEN `GET /api/studio/{fingerprint}/package` 返回 `HTTP 404 Not Found`。

### AC-FD005-003: 完整商业投产工程包 `.zip` 归档流式下载 [类型: 文件导出] [状态: DONE]
WHEN 客户端调用 `GET /api/studio/{fingerprint}/download.zip`
THEN 系统返回 `HTTP 200 OK`（`Content-Type: application/zip`），响应体为合法可解压的 ZIP 归档文件，且解压后完整包含该专案的可执行脚本、上架话术与 `openSDD` 规格文件。

---

## 端点覆盖矩阵

| 端点 | 方法 | AC 编号 | 覆盖层次 |
|---|---|---|---|
| `/api/leads` | GET | AC-FD005-001 | L1, L5 |
| `/api/studio/{fingerprint}/package` | GET | AC-FD005-002 | L1, L2, L6 |
| `/api/studio/{fingerprint}/download.zip` | GET | AC-FD005-003 | L1, L6 |
