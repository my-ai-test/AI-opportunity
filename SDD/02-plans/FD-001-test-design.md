# FD-001 测试设计计划：机会真机实验调试沙箱与分层分级机会市场

关联规格：`SDD/01-specs/features/FD-001-sandbox-and-marketplace/spec.md`
关联数据/接口契约：`SDD/01-specs/DATA_SPEC.md v2.0`、`SDD/01-specs/API_SPEC.md v2.0`
测试文件：`tests/test_sandbox_and_marketplace.py`（与既有回归套件 `tests/test_pipeline_and_api.py` 共同由 `pytest -v` 执行）

---

## AC 场景映射表

| AC 编号 | 测试用例函数标识 | 场景类型 | 输入与前置条件 | 期望业务断言 |
|---------|------------------|----------|----------------|--------------|
| `AC-FD001-001` | `test_ac_fd001_001_all_six_track_sandbox_probes` | 正向全覆盖 | 依次构造六大赛道机会，调用 `SandboxExperimentRunner.run_probe`（外部网络探测注入可控离线安全降级或本地回环，保证测试无外网抖动） | 每个赛道均返回非空 `sample_artifact_content`、`assertions` 数量 >= 3、`ledger.execution_latency_ms >= 0`、`debug_logs` 非空 |
| `AC-FD001-002` | `test_ac_fd001_002_cost_inversion_and_compliance_failure` | 负向/调试拦截 | 1) 向视频或图文探针传入超低客单价/极高算力成本参数制造毛利倒挂；2) 传入含违规引流敏感词文案参数 | 返回 `passed is False`、`ledger.net_margin_pct <= 0` 或合规断言失败，且 `failure_root_cause` 与 `next_tuning_hint` 非空 |
| `AC-FD001-003` | `test_ac_fd001_003_pipeline_registers_marketplace_and_auto_smoke` | 管线集成 | 运行 `DualAgentOrchestrator.execute_pipeline` | 所有研报机会均同步进入机会市场，高优候选自动拥有 `execution_mode == "auto_smoke"` 的实测记录 |
| `AC-FD001-004` | `test_ac_fd001_004_gate1_auto_promotion_to_l2_feasible` | 状态机正向 | 对 `L0_CANDIDATE` 机会运行正向参数的沙箱实验（`auto_transition=True`） | 实验通过后该机会自动晋升为 `L2_FEASIBLE`，生成 `S/A/B/C` 价值等级且 `transition_history` 记录晋升凭证 `experiment_id` |
| `AC-FD001-005` | `test_ac_fd001_005_reject_unverified_promotion_gate` | 门禁拒绝拦截 | 创建一个尚无通过实验记录的 `L0_CANDIDATE` 机会，调用服务层及 `POST /api/marketplace/{fp}/transition` 尝试直接晋升 `L2_FEASIBLE` 与 `L3_HIGH_VALUE` | 接口返回 `HTTP 422`，状态仍保持 `L0_CANDIDATE` 不变 |
| `AC-FD001-006` | `test_ac_fd001_006_promote_l3_generates_opensdd_spec_draft` | SDD 衔接正向 | 将已达 `L2_FEASIBLE` 的机会通过 `POST /api/marketplace/{fp}/transition` 晋升为 `L3_HIGH_VALUE`，并请求 `GET /api/marketplace/{fp}/sdd-spec` | 状态变更为 `L3_HIGH_VALUE`，`sdd_spec_draft` 包含标准 YAML Frontmatter、`WHEN ... THE SYSTEM SHALL ...` 验收标准及功能边界 |
| `AC-FD001-007` | `test_ac_fd001_007_falsified_graveyard_memory_feedback` | 证伪闭环 | 将某机会流转至 `FALSIFIED` 并填写证伪根因，随后再次运行管线及 `Agent 2` 合并入库 | 数据库记录 `falsified_reason`；Agent 2 可读取证伪记忆摘要；重新跑批不会将该已证伪机会重置回 `L0_CANDIDATE` 或 `L2_FEASIBLE` |
| `AC-FD001-008` | `test_ac_fd001_008_ephemeral_ci_marketplace_persistence_and_ui_sync` | 跨容器持久化 | 容器 A 完成实验并晋升机会至 `L3_HIGH_VALUE` 后导出 `marketplace.json`；新建空 SQLite 的容器 B 初始化并再次导出 | 容器 B 完整保留容器 A 的 `L3_HIGH_VALUE` 阶段、实验记录与 `sdd_spec_draft`，且前端入口包含机会市场与沙箱调试面板 |
