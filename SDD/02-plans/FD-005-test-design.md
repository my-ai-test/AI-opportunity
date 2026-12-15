# FD-005 测试场景设计计划（Test Design Plan）

- **关联规格**：`SDD/01-specs/features/FD-005-demand-leads-and-execution-studio/spec.md`
- **测试文件**：`tests/test_execution_studio_and_leads.py`
- **执行命令**：`python3 -B -m pytest -v`

## 1. 六层模型场景推导

| 场景编号 | 绑定 AC | 覆盖层次 | 前置条件 / 输入 | 预期业务结果（断言依据） |
|---|---|---|---|---|
| T-FD005-01 | `AC-FD005-001` | L1 等价类 + L2 金额提取 + L5 赛道过滤 | 输入含 `$300` / `USD 150` 的悬赏信号及 `Ask HN` 痛点信号，调用线索解析与 `GET /api/leads?track=auto_dev_delivery` | 信号 `signal_intent == "payable_lead"`，`estimated_payout` 准确提取 `"$300"` / `"$150"`，按赛道过滤仅返回匹配该赛道的实单线索 |
| T-FD005-02 | `AC-FD005-002` | L1 六大赛道全覆盖 + L2 AST 语法与熔断护栏 + L6 404 边界 | 遍历全部 6 个 `MonetizationTrack` 生成商业投产包；并使用不存在的 `fingerprint` 请求 `GET /api/studio/opp_missing/package` | 每个赛道均产出 >= 6 个标准文件；`pipeline_runner.py` 100% 通过 `ast.parse()` 且含 `MAX_UNIT_COST_YUAN` 熔断护栏；`storefront_and_outreach.md` 含三级定价表与破冰话术；无效 `fingerprint` 返回 `HTTP 404` |
| T-FD005-03 | `AC-FD005-003` | L1 归档完整性 + L6 404 边界 | 调用 `GET /api/studio/{fingerprint}/download.zip` 并用 `zipfile.ZipFile` 内存校验解压所有文件 | `HTTP 200` + `application/zip`，ZIP 内无损坏且完整包含 `pipeline_runner.py`、`storefront_and_outreach.md`、`README.md`、`.env.example` 与 `SDD/spec.md` |
