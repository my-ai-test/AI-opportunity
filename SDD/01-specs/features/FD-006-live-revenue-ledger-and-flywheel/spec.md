---
title: "实盘营收成本对账账本、Webhook 回传、月度生存目标与实盘正负反馈飞轮"
type: feature-spec
id: "006"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: ["001", "003", "005"]
required_by: []
layer: "B"
mvp: true
release: "v2.2.0"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-006: 实盘营收成本对账账本、Webhook 回传、月度生存目标与实盘正负反馈飞轮

## 概述

完成独立超级 AI 专家个体「发现 → 沙箱验证 → 投产上架 → **实盘收款记账 → 月度生存对账 → 优胜劣汰复利进化**」的最后一环闭环：
1. **实盘营收/算力成本对账账本与幂等 Webhook**：支持手动录入及外部自动化脚本/收款通道通过 `POST /api/ledger/webhook` 回传真实订单收入（`revenue`）、API/渠道成本（`cost`）与实操投递出单尝试（`attempt`），按 `external_order_id` 幂等去重；
2. **超级个体月度生存现金流仪表盘**：实时核算当月及累计到手净利润、月度生存净利目标（默认 `¥15,000/月`，可调）达成率，对比「沙箱预测单笔净利 vs 实盘真实单均净利」；
3. **实盘正负反馈进化飞轮**：自动识别实盘盈利赢家（`proven_winner`）与高投入零回报止损预警项（`stop_loss_warning`），动态修正机会市场综合价值分并双向反哺 `Agent 2`（围绕真赚钱底座横向扩品裂变、对实盘止损坑位主动预警）；
4. **全栈与静态双模前端闭环**：在总览页集成「超级个体月度生存现金流看板」，在沙箱/工坊页集成双子模式（「① 真机实验沙箱」与「② L3 投产交付工坊 & 实盘账本」），支持在 FastAPI 服务模式及 GitHub Pages 纯静态浏览器模式下直接预览并一键下载 `.zip` 商业投产工程包、录入实盘收支并实时重算生存进度。

**范围边界（Out of Scope）**:
- 不直接代管银行卡资金清算；通过通用 JSON Webhook（支持可选 `LEDGER_WEBHOOK_SECRET` 签名头）与手动快捷记账对接各平台回款记录。

---

## 用户故事

### US-001: 记录与自动接收真实收款及算力消耗
作为 **靠 AI 变现养活自己的超级个体**，
我想要 **把闲鱼/小红书/Stripe/Algora 到账收入以及 `pipeline_runner.py` 消耗的算力成本记录或通过 Webhook 自动回传至对应机会档案**，
以便 **用真实到手净利润代替纸面预测，掌握每个专案真实的投入产出比**。

### US-002: 追踪月度生存净利目标与触发止损/放大信号
作为 **对个人现金流负责的独立经营者**，
我想要 **在看板首页一眼看到本月实盘净利距离月度生存目标（如 ¥15,000）的达成进度，并让系统自动标出已盈利赢家与连续投入未出单的止损预警专案反哺下一期 Agent 2**，
以便 **果断砍掉伪需求止损，并把时间和算力集中投向已赚到真钱的复利管线**。

### US-003: 在手机/电脑看板一站式下载 `.zip` 投产包与实盘记账
作为 **使用在线或 GitHub Pages 看板的用户**，
我想要 **在看板中一键切换至「L3 投产交付工坊 & 实盘账本」，直接查看实单线索、预览代码与上架话术、一键下载 `.zip` 投产工程包并完成实盘收支记账**，
以便 **在一个界面内走完从发现机会到投产变现与财务复盘的全流程**。

---

## 业务规则（BR）

- **BR-FD006-01（Webhook 幂等去重与可选密钥校验）**：当 `external_order_id` 非空时，相同 `(fingerprint, external_order_id)` 重复上报不得重复累加金额，应返回既有记录并标记 `deduplicated=true`；当配置环境变量 `LEDGER_WEBHOOK_SECRET` 非空时，`POST /api/ledger/webhook` 必须校验请求头 `X-Webhook-Secret`，不匹配返回 `HTTP 401 Unauthorized`。
- **BR-FD006-02（实盘健康度判定与动态评分修正）**：
  - `proven_winner`：该机会累计实盘净利 `realized_net_profit_yuan > 0` 且成交单数 `realized_order_count >= 1` → 机会综合价值分获得 `+4` 实盘验证加分（上限 `99`），并进入 `Agent 2` 正向裂变记忆库；
  - `stop_loss_warning`：该机会累计实操尝试 `realized_attempt_count >= 5` 或累计实耗成本 `realized_cost_yuan >= 100.0`，但 `realized_net_profit_yuan <= 0` → 机会综合价值分扣减 `-8` 并标记止损熔断预警，进入 `Agent 2` 实盘避坑记忆库；
  - `in_trial`：已有实盘记录但未达上述两类阈值；`untested_live`：尚无实盘记录。

---

## 验收标准（AC）

### AC-FD006-001: 实盘收支/出单记账、月度生存目标核算与机会档案实时联动 [类型: 账本与状态] [状态: DONE]
WHEN 调用 `POST /api/ledger/entries` 为指定市场机会录入 `revenue`、`cost` 或 `attempt` 记录，或调用 `PUT /api/ledger/target` 更新月度生存净利目标，随后查询 `GET /api/ledger/summary`
THEN 系统准确更新该机会的 `realized_revenue_yuan`、`realized_cost_yuan`、`realized_net_profit_yuan`、`realized_order_count`、`realized_attempt_count` 与 `realized_health_status`，并实时返回当月/累计实盘净利及 `target_progress_pct` 生存目标达成百分比。
IF 录入的 `fingerprint` 在机会市场中不存在
THEN 系统返回 `HTTP 404 Not Found`。

### AC-FD006-002: Webhook 外部订单/成本回传幂等去重与密钥鉴权 [类型: Webhook与安全] [状态: DONE]
WHEN 外部脚本或收款通知调用 `POST /api/ledger/webhook` 提交带 `external_order_id` 的订单回款或算力成本，并重复提交同一 `external_order_id`
THEN 首次请求入账并返回 `deduplicated=false`，重复请求不重复计入营收/成本并返回 `deduplicated=true`；IF 系统配置了非空 `LEDGER_WEBHOOK_SECRET` 且请求头 `X-Webhook-Secret` 缺失或不匹配，THEN 返回 `HTTP 401 Unauthorized`。

### AC-FD006-003: 实盘盈利赢家与止损熔断预警双向反哺 Agent 2 [类型: 闭环飞轮] [状态: DONE]
WHEN 某机会实盘成交产生正净利（判定为 `proven_winner`）而另一机会实操尝试 `>= 5` 次或实耗成本 `>= ¥100` 仍净利 `<= 0`（判定为 `stop_loss_warning`），并调度 `MonetizationResearchAgent.research`
THEN 机会市场分别为两者应用综合价值分正向加权（`+4`）与止损降权（`-8`），且 `Agent 2` 提示词上下文同时注入 `proven_winners`（驱动横向扩品裂变）与 `stoploss_warnings`（驱动实盘止损避坑）。

### AC-FD006-004: 全栈与静态双模前端生存看板、投产工坊 `.zip` 导出与实盘记账 UI [类型: 前端闭环] [状态: DONE]
WHEN 用户在服务端模式或 GitHub Pages 静态模式下浏览总览页与「沙箱/投产工坊」页
THEN 总览页展示月度生存净利目标进度条与实盘经营核心指标；工坊页支持切换「真机实验沙箱」与「L3 投产交付工坊 & 实盘账本」，支持预览并一键下载 `.zip` 投产工程包（静态模式由纯前端生成合法 ZIP）、录入实盘收支并在移动端竖屏（`< 640px`）保持零重叠无横向溢出。

---

## 端点覆盖矩阵

| 端点 | 方法 | AC 编号 | 覆盖层次 |
|---|---|---|---|
| `/api/ledger/summary` | GET | AC-FD006-001 | L1, L2 |
| `/api/ledger/entries` | POST | AC-FD006-001 | L1, L2, L6 |
| `/api/ledger/target` | PUT | AC-FD006-001 | L1, L2 |
| `/api/ledger/webhook` | POST | AC-FD006-002 | L1, L3, L6 |
