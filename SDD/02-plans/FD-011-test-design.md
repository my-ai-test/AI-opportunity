# FD-011 测试设计计划：全场景七阶端到端变现用户旅程、飞书多维表建置与客户反馈进化闭环

## 1. 测试设计原则
严格从 `FD-011` 的 `AC-FD011-001` ~ `AC-FD011-003` 及六层测试模型出发推导业务断言，覆盖领域模型、平台差异化旅程生成、飞书多维表投产脚本 AST 校验、反馈 API/CLI 异常边界、Node.js 纯静态端双模一致性及 9 维 `cli audit --strict` 硬门禁。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 六层覆盖 | 核心业务断言 |
|---|---|---|---|
| `test_ac_fd011_001_seven_stage_e2e_user_journey_and_platform_specifics` | `AC-FD011-001` | L1, L2, L3 | 1) 验证飞书/Notion 监控专案（`opp_0f180db43a15`）、小红书/闲鱼、GitHub/Algora、TikTok 视频、独立站体检、PartnerStack/知乎问答生成的 `EndToEndUserJourney` 均含完整 7 阶 `stages` 及非空账号注册、认证与无执照绕行、载体建置（飞书多维表字段与权限）、收款通道与具体 T+N 账期、反馈机制与迭代扩品说明；<br>2) 验证 `Agent 2` 系统提示词强制要求 `user_journey` 输出，且当 LLM 漏填部分字段时自动补齐；<br>3) 验证 `generate_opensdd_feature_spec` 包含完整 7 阶端到端用户旅程章节。 |
| `test_ac_fd011_002_feishu_bitable_studio_package_and_feedback_loop_api_cli` | `AC-FD011-002` | L1, L2, L4, L6 | 1) 验证 6 大赛道 `ExecutionStudioService.build_package` 产出 `8` 份文件，包含 `user_journey_playbook.md`，且 `pipeline_runner.py` v4 通过 `ast.parse` 编译并包含 `--sync-feishu-bitable` 与飞书多维表字段定义；<br>2) 验证 `POST /api/feedback`（正常创建 + 不存在 `fingerprint` 返回 `404` 含 `errorcode.radar.feedback.opportunityNotFound`）、`PATCH /api/feedback/{id}` 状态流转 `open -> applied`、`POST /api/feedback/import` 幂等合并；<br>3) 验证子进程 `python3 -m backend.cli feedback record / resolve / import-json` 落盘 `feedbacks.json` 且反哺摘要可被 Agent 2 读取。 |
| `test_ac_fd011_003_dual_mode_static_journey_ui_and_nine_check_strict_audit` | `AC-FD011-003` | L1, L3, L5, L6 | 1) 使用 Node.js 动态加载纯静态 `frontend/js/api.js`，验证静态端 `getStudioPackage` 同样产出含 `user_journey_playbook.md` 的 8 份文件，且静态端 `addFeedbackEntry` / `resolveFeedbackEntry` / `toggleJourneyStageCheck` / `exportFeedbacksJsonPayload` 全闭环可用；<br>2) 验证 `python3 -m backend.cli audit --strict` 9 项端到端不变量（含 `CHK_E2E_USER_JOURNEY`）在真实 `frontend/data/` 快照上拿到 `score == 100, passed_checks == 9, gaps == []`；<br>3) 负向红军测试：篡改某条快照机会缺失 `user_journey` 时，`cli audit --strict` 立即返回 `exitCode == 1` 并指出 `CHK_E2E_USER_JOURNEY` 缺口。 |
