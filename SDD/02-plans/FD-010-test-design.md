# FD-010 测试场景设计计划（Test Design Plan）

- **关联规格**：`SDD/01-specs/features/FD-010-zero-gap-convergence-and-cloud-delivery/spec.md`
- **测试文件**：`tests/test_zero_gap_convergence_and_cloud_delivery.py`
- **执行命令**：`python3 -B -m pytest -v`

## 1. 六层模型场景推导

| 场景编号 | 绑定 AC | 覆盖层次 | 前置条件 / 输入 | 预期业务结果（断言依据） |
|---|---|---|---|---|
| T-FD010-01 | `AC-FD010-001` | L1/L2/L4 脏线索拦截、六赛道全覆盖与 Gate 2 L3 自动晋升 | 输入含 `Tell HN:`、重复拼写软广与真实 `Ask HN:` 的候选集校验过滤与 `ensure_six_track_lead_coverage`；构造 `report_occurrences=1` 与 `report_occurrences=3` 的两个已通过沙箱 S 级机会执行 `auto_promote_flagship_l3` | `Tell HN:` 与重复软广被剔除，输出覆盖全部 6 个 `MonetizationTrack`；`occurrences=1` 的机会保持在 `L2_FEASIBLE`，`occurrences=3` 的 S 级机会自动晋升为 `L3_HIGH_VALUE`（`trigger="auto_gate2"`）且 `sdd_spec_draft` 非空 |
| T-FD010-02 | `AC-FD010-002` | L1/L3 纯静态六赛道 Node 实跑验证 + CLI 云端交付与 CRM 同步 | 用 Node.js 实跑前端 `api.js` 静态模式 `executeStudioScenario` 覆盖全部 6 个赛道（含 `video_generation` 与 `qa_revenue_share`）；在子进程运行 `python -m backend.cli deliver` 与 `python -m backend.cli lead update` 并通过 `GET /api/studio/deliveries` 查询 | 静态端 6 个赛道均产出专属格式成品（视频含 `ffmpeg`、问答含选购决策树、社媒含 `.html` 3:4 套卡，绝无赛道串台）；`cli deliver` 落盘 `deliveries/index.json` 及成品文件且 API 可查；`cli lead update` 写入 `leads_crm.json` 并联动 `won` 记账；`.github/workflows/execute_delivery.yml` 存在且完备 |
| T-FD010-03 | `AC-FD010-003` | L1/L2/L6 真实仓库生产快照八维零 Gap 自动审计门禁 | 调用 `GET /api/audit/readiness` 并在子进程运行 `python -m backend.cli audit --strict` 对当前仓库真实 `frontend/data/` 与全栈代码进行端到端审计 | 返回 `passed == True`、`score == 100`、`gaps == []`、8 项不变量检查全部通过，CLI 退出码为 `0` |
