# FD-013 测试设计计划：场景1飞书高续费订阅抢滩专线（双黄金垂域实时巡检、多维表免建表直连与VIP试阅转化闭环）

## 1. 测试设计原则
严格依据 `FD-013` 的 `AC-FD013-001` ~ `AC-FD013-003` 推导自动化验收测试，覆盖双黄金切口（`med_gov_tender` 医疗器械/高校政采招投标 & `cross_border_ecom` 跨境竞品断货调价）结构化清洗、零 `example.com` 假链接护栏、飞书多维表 7 列 OpenAPI 自动建表与幂等同步 Mock 验证、飞书富交互卡片 JSON、FastAPI/CLI 双入口、纯静态 `api.js` Node.js 对齐验证，以及 11 维 `cli audit --strict` 正负向硬门禁。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd013_001_dual_wedge_collectors_feishu_schema_init_and_interactive_card` | `AC-FD013-001` | 1) 验证 `BeachheadSubscriptionService` 对 `med_gov_tender` 与 `cross_border_ecom` 均产出 `>= 4` 条结构化 `BeachheadAlertRecord`，包含真实非 `example.com` 链接、`P0/P1` 优先级、买方机构/竞品品牌、销售行动建议及 14 位 `record_key`；<br>2) 验证 7 列标准多维表格字段映射、CSV 导出、飞书 `msg_type == "interactive"` 卡片负载及闲鱼 `¥9.9` 试阅+Day-5 升单话术包完整；<br>3) 使用完整 HTTP Mock 验证 `ensure_feishu_bitable_schema` 能自动检出缺失字段并调用飞书 OpenAPI 补建字段，且生成的 `pipeline_runner.py` 包含 `--init-feishu-schema` 与 `--wedge` 参数且 AST 编译通过。 |
| `test_ac_fd013_002_beachhead_api_cli_live_executor_and_cloud_patrol_workflow` | `AC-FD013-002` | 1) 验证 FastAPI `GET /api/beachhead/patrol`、`POST /api/beachhead/patrol`（正常双切口刷新与非法 `wedge` `HTTP 400` 校验）及 `POST /api/studio/opp_0f180db43a15/execute` 输出真实垂域异动与飞书卡片 JSON（零 `example.com`）；<br>2) 子进程运行 `python3 -m backend.cli beachhead patrol --offline` 生成 `beachhead_patrol.json` 并归档双切口交付样刊；<br>3) 验证 `.github/workflows/feishu_beachhead_patrol.yml` 配置每日定时 Cron、独立 `deploy-pages` v4 Job 及飞书凭证环境变量映射。 |
| `test_ac_fd013_003_dual_mode_static_beachhead_ui_and_eleven_check_strict_audit` | `AC-FD013-003` | 1) 使用 Node.js 执行纯静态 `frontend/js/api.js`，验证 `getBeachheadPatrol` 读取 `beachhead_patrol.json` 双切口数据，且纯静态 `executeStudioScenario("opp_0f180db43a15", ...)` 输出真实垂域样刊（零 `example.com`）；<br>2) 验证 `frontend/index.html`、`frontend/css/index.css`、`frontend/js/app.js`、`frontend/sw.js` (`v14`) 包含 `#studio-beachhead-panel` 与双切口交互契约；<br>3) 子进程运行 `python3 -m backend.cli audit --strict` 通过全部 **11** 项不变量（含 `CHK_SCENARIO1_BEACHHEAD`，`score == 100, passed_checks == 11, gaps == []`），且向 `beachhead_patrol.json` 副本注入 `https://example.com/fake` 时立即以 `returncode == 1` 拦截并报告 `[CHK_SCENARIO1_BEACHHEAD]`。 |
