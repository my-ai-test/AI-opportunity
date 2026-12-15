# FD-007 测试场景设计计划（Test Design Plan）

- **关联规格**：`SDD/01-specs/features/FD-007-commercial-llm-runner-and-lead-crm/spec.md`
- **测试文件**：`tests/test_commercial_runner_and_lead_crm.py`
- **执行命令**：`python3 -B -m pytest -v`

## 1. 六层模型场景推导

| 场景编号 | 绑定 AC | 覆盖层次 | 前置条件 / 输入 | 预期业务结果（断言依据） |
|---|---|---|---|---|
| T-FD007-01 | `AC-FD007-001` | L1/L2 真机 HTTP 交互 + L3 Token 成本熔断 + Webhook 鉴权 | 启动本地临时 HTTP Server 模拟 OpenAI `/v1/chat/completions`（返回真实 `usage: {prompt_tokens: 600, completion_tokens: 900}` 与生成正文）及 `/api/ledger/webhook`（校验 `X-Webhook-Secret`）；运行导出的 `pipeline_runner.py --input "客户主题" --report-ledger`；再以极小 `--max-cost 0.0001` 运行触发熔断 | 正常运行时产出包含大模型真实交付内容的 `deliverable_output.md`，`execution_receipt.json` 记录精确 Token 数与成本，Webhook 收到带正确 `X-Webhook-Secret` 与非空 `external_order_id` 的回传；超预算运行时进程非 0 退出并输出 `COST CIRCUIT BREAKER` 拦截信息 |
| T-FD007-02 | `AC-FD007-002` | L3 状态机流转 + 幂等入账联动 + L6 404 边界 | 调用 `PATCH /api/leads/{lead_id}/state` 先标记 `contacted`，再连续两次标记 `won`（`linked_fingerprint=opp.fingerprint, deal_amount_yuan=1800.0`）；对未知 `linked_fingerprint` 发起请求；导出静态快照并在全新临时 SQLite 恢复 | `GET /api/leads` 中该线索状态为 `won`；`GET /api/ledger/summary` 总营收精确增加 `¥1,800.0`（二次重复标记不翻倍），机会晋升 `proven_winner`；静态恢复后 `leads_crm.json` 完整还原线索跟单态；未知 `fingerprint` 返回 `HTTP 404` |
| T-FD007-03 | `AC-FD007-003` | L1/L2 定制提案合成 + 风控校验 + L6 404 边界 | 调用 `POST /api/leads/pitch` 针对具体悬赏/痛点线索与目标专案生成定制提案；对不存在的 `fingerprint` 请求 | 返回 200 且 `pitch_body` 同时包含该线索的具体标题/痛点关键词、预算信息与目标专案交付亮点，0 命中违禁硬导流词；未知 `fingerprint` 返回 `HTTP 404` |
