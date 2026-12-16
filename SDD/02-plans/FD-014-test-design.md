# FD-014 测试设计计划：1B 跨境竞品 18 维运营总监级情报矩阵与欧美黄金时区分频状态差分巡检引擎

## 1. 测试设计原则
严格依据 `FD-014` 的 `AC-FD014-001` ~ `AC-FD014-003` 构建自动化验收测试，验证 18 列跨境总监级 CSV 字段契约、赠品脏 SKU 过滤、4 类跨境异动均衡覆盖、跨期状态差分（`has_material_delta` / `--only-on-change` 静默免打扰）、每 4 小时欧美时区双轨分频工作流、投产包 `--interval-minutes` 战时轮询 AST 语法，以及第 11 维 `audit --strict` 正负向红蓝门禁。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd014_001_cross_border_18col_warroom_csv_signal_diversity_and_state_delta` | `AC-FD014-001` | 1) 验证 `cross_border_ecom` 快照包含 `>= 6` 条记录且覆盖 `>= 3` 种差异化信号类型（全线断货、部分变体缺货/清尾货鉴别、大幅降价/Bundle 促销、新品首发/营销暗标），且完全过滤 `gift-` / `warranty` / `sticker` 脏商品；<br>2) 验证导出的 `bitable_csv` 拥有 **18 列** 跨境专业表头，每行均具备有效 `sku_code`、数值化 USD 售价、变体库存比、后台暗标解析、英文截流词及亚马逊参考价防守策略；<br>3) 验证跨期状态差分：首次建档 `has_material_delta == True`，原样重复巡检无变化时 `has_material_delta == False`，当某 SKU 从有货变断货或降价时立即识别 `🟢现货→🔴突发断货` / `↘️价格继续下探` 并置 `has_material_delta == True`。 |
| `test_ac_fd014_002_four_hour_cadence_workflow_only_on_change_cli_and_packager_daemon` | `AC-FD014-002` | 1) 验证 `.github/workflows/feishu_beachhead_patrol.yml` 配置 `cron: "47 3,7,11,15,19,23 * * *"` 每 4 小时 6 班调度、双轨切口路由与 `--only-on-change`；<br>2) 验证 CLI `beachhead patrol --wedge cross_border_ecom --offline --only-on-change` 在无跨期变化时静默跳过 Webhook 推送（`webhook_skipped_no_delta == True`）；<br>3) 验证投产包 `pipeline_runner.py` 支持 `--interval-minutes` 战时高频轮询参数且 AST 编译通过。 |
| `test_ac_fd014_003_frontend_bom_csv_rich_cards_and_strict_auditor_18col_gate` | `AC-FD014-003` | 1) 验证 `frontend/js/app.js` 与 `frontend/sw.js` (`v15`) 展示跨境 `SKU`、变体库存、后台暗标、分频策略徽标，并在下载 CSV 时注入 `\ufeff` UTF-8 BOM；<br>2) 验证 `python3 -B -m backend.cli audit --strict` 11 项全绿（`score == 100, gaps == []`）；<br>3) 红蓝对抗负向门禁：将 `beachhead_patrol.json` 副本中的 `cross_border_ecom.bitable_csv` 退化回旧版 7 列简陋表头时，`audit --strict` 立即以 `returncode == 1` 拦截并报告 `[CHK_SCENARIO1_BEACHHEAD]`。 |
