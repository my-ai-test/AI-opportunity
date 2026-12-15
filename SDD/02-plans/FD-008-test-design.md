# FD-008 测试场景设计计划（Test Design Plan）

- **关联规格**：`SDD/01-specs/features/FD-008-cloud-ledger-sync-and-ops-digest/spec.md`
- **测试文件**：`tests/test_cloud_ledger_sync_and_ops_digest.py`
- **执行命令**：`python3 -B -m pytest -v`

## 1. 六层模型场景推导

| 场景编号 | 绑定 AC | 覆盖层次 | 前置条件 / 输入 | 预期业务结果（断言依据） |
|---|---|---|---|---|
| T-FD008-01 | `AC-FD008-001` | L1/L3 双重幂等导入 + CLI 子进程验证 | 通过 `POST /api/ledger/import` 导入含 2 条流水与 `monthly_target_yuan=20000` 的 JSON，并再次重复导入同一批流水；随后通过 `python -m backend.cli ledger record` 命令行写入一笔新回款并导出静态快照；校验 `.github/workflows/record_ledger.yml` 结构 | 首次导入 `imported_count == 2`，二次导入 `imported_count == 0, skipped_count == 2` 且净利不翻倍；CLI 执行成功并将新流水与机会 `proven_winner` 状态同步至静态 `ledger.json` 与 `marketplace.json`；`record_ledger.yml` 包含 `workflow_dispatch` 与 `backend.cli ledger` 调用 |
| T-FD008-02 | `AC-FD008-002` | L1/L2 早报经营记分牌与买单线索渲染 | 构造含实盘账本摘要（本月净利 `¥3,600` / 目标 `¥15,000`）与 `payable_lead` 悬赏线索的研报，调用 `render_report_email_html`、`render_markdown_digest` 及 `GET /api/reports/latest/email-preview` | HTML 邮件与 Markdown 简报均包含月度生存目标进度（`¥3,600` / `¥15,000` / 距离目标差额 `¥11,400`）以及买单实单线索标题与预算标识（如 `$250`） |
| T-FD008-03 | `AC-FD008-003` | L1 双模前端跟单、提案与账本同步契约校验 | 检查 `frontend/index.html`、`frontend/js/api.js`、`frontend/js/app.js` 与 `frontend/css/index.css` | 包含账本导出/导入/云端同步控件（`#btn-export-ledger-json`、`#btn-import-ledger-json`、`#btn-cloud-sync-ledger`）、前端 `updateLeadCrmState` / `generateLeadPitch` / `importLedgerJson` 双模方法及定制破冰提案交互绑定 |
