# FD-009 测试场景设计计划（Test Design Plan）

- **关联规格**：`SDD/01-specs/features/FD-009-single-scenario-first-order-execution/spec.md`
- **测试文件**：`tests/test_single_scenario_first_order_execution.py`
- **执行命令**：`python3 -B -m pytest -v`

## 1. 六层模型场景推导

| 场景编号 | 绑定 AC | 覆盖层次 | 前置条件 / 输入 | 预期业务结果（断言依据） |
|---|---|---|---|---|
| T-FD009-01 | `AC-FD009-001` | L1/L2 多币种赏金精筛、可抢度评分与防截断配额 | 输入 `15 USDC`、`$250`、`¥500`、`$0` / `$0.02` 伪赏金及无认领高赏金 vs `DRAFT`/已指派线索；构造 28 条 `tech_supply` + 4 条 `payable_lead` 调用 `select_balanced_raw_signals` | `15 USDC` 识别为 `15 USDC`，`$0` / `$0.02` 不输出 `$0`；无认领高赏金线索 `readiness_score >= 78` 且高于 `DRAFT`/已指派线索；`select_balanced_raw_signals` 返回结果 100% 保留全部 4 条按 `readiness_score` 排序的 `payable_lead` |
| T-FD009-02 | `AC-FD009-002` | L1/L2/L3 四大单场景真机交付 API + v3 脚本增量去重与 Webhook 直推 | 启动本地临时 HTTP 测试站点与 Webhook 接收器：① 调用 `POST /api/studio/{fp}/execute` 测试未知指纹 `404` 及 `problem_diagnosis`、`auto_dev_delivery`、`micro_saas_arbitrage`、`social_content_matrix` 四大场景真机交付；② 在子进程运行 `micro_saas_arbitrage` 导出的 `pipeline_runner.py` v3 连续执行两次 `--push-webhook` | ① `problem_diagnosis` 检出真实缺失安全头/JSON-LD 并生成含目标域名的 `application/ld+json`、`Strict-Transport-Security` 与 `llms.txt` 补丁及带实测证据破冰信；② `auto_dev_delivery` 生成 `/attempt` 与 Fail-to-Pass 单测骨架；③ `social_content_matrix` 生成 6 页 `3:4` HTML 视觉套卡（`.html`）；④ `pipeline_runner.py` v3 首次运行推送新增情报卡片至本地 Webhook 并写入 `seen_state.json`，二次运行幂等识别 0 条新异动不重复刷屏；投产包内含 `settlement_and_delivery.md` |
| T-FD009-03 | `AC-FD009-003` | L1 双模前端首单真机实战交付台与线索联动契约 | 检查 `frontend/index.html`、`frontend/css/index.css`、`frontend/js/api.js`、`frontend/js/app.js`、`frontend/sw.js` | 包含 `#studio-live-exec-panel`、`#studio-exec-input`、`#btn-run-studio-exec`、`#btn-download-exec-artifact`、`#btn-copy-proof-pitch`、前端双模 `executeStudioScenario` 方法、线索 `readiness_score` 徽章与一键填入交付台交互绑定，PWA 缓存升级至 `v9` |
