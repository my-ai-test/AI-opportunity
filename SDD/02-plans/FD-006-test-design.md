# FD-006 测试场景设计计划（Test Design Plan）

- **关联规格**：`SDD/01-specs/features/FD-006-live-revenue-ledger-and-flywheel/spec.md`
- **测试文件**：`tests/test_live_revenue_ledger_and_flywheel.py`
- **执行命令**：`python3 -B -m pytest -v`

## 1. 六层模型场景推导

| 场景编号 | 绑定 AC | 覆盖层次 | 前置条件 / 输入 | 预期业务结果（断言依据） |
|---|---|---|---|---|
| T-FD006-01 | `AC-FD006-001` | L1 等价类 + L2 生存进度计算 + L6 404 边界 | 设置月度生存净利目标 `¥10,000`，为机会 A 录入收入 `¥2,600`（2 单）与算力成本 `¥100`；对不存在的 `fingerprint` 录入账单 | 机会 A 实盘净利 `¥2,500`、健康度转为 `proven_winner`；`GET /api/ledger/summary` 返回当月净利 `¥2,500`、`target_progress_pct == 25.0`；未知 `fingerprint` 返回 `HTTP 404` |
| T-FD006-02 | `AC-FD006-002` | L1/L3 幂等去重 + L6 401 鉴权拦截 | 调用 `POST /api/ledger/webhook` 连续两次提交同一 `external_order_id="algora_tx_9001"`（`$150` 折合 `¥1,080`）；随后配置 `LEDGER_WEBHOOK_SECRET="s3cr3t"` 并用错误/缺失头请求 | 首次入账 `deduplicated == False`，二次提交 `deduplicated == True` 且总营收不翻倍（仍为 `¥1,080`）；密钥不匹配时返回 `HTTP 401` |
| T-FD006-03 | `AC-FD006-003` | L3/L4 状态分类 + Agent 2 双馈注入 | 机会 A 产生正净利（`proven_winner`），机会 B 连续录入 `5` 次实操出单尝试且花费 `¥120` 成本但 `¥0` 收入（`stop_loss_warning`），调用 `MarketplaceService` 与 Mock `MonetizationResearchAgent.research` | 机会 A 综合价值分提升、机会 B 标记 `stop_loss_warning` 且综合分下调；Agent 2 提示词同时包含 `实盘已验证盈利赢家`（机会 A）与 `实盘止损熔断预警`（机会 B）；静态快照导出包含 `ledger.json` 且跨临时容器恢复不丢失 |
| T-FD006-04 | `AC-FD006-004` | L1 双模前端契约校验 | 检查 `frontend/index.html`、`frontend/js/api.js`、`frontend/js/app.js` 与 `frontend/css/index.css` | 包含总览生存目标看板（`#survival-flywheel-strip`）、沙箱与投产工坊子模式切换（`#btn-mode-studio`）、纯前端 `.zip` 生成器（`buildClientZipBlob`）及实盘收支记账表单（`#form-live-ledger`） |
