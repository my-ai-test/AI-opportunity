# FD-012 测试设计计划：五维权威商业价值评估方法论、黄金垂域抢滩选型与同向成败案例对标引擎

## 1. 测试设计原则
严格依据 `FD-012` 的 `AC-FD012-001` ~ `AC-FD012-003` 推导自动化验收测试，覆盖五大商业方法论数学公式不变量（Ulwick ODI 与 CVI 评分）、全部 20 个存量专案差异化垂域分析完备性、Agent 2 提示词与自动补齐、9 文件 Studio 投产包双模一致性以及 10 维 `cli audit --strict` 正负向硬门禁。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd012_001_five_framework_commercial_valuation_across_all_20_opportunities` | `AC-FD012-001` | 1) 验证机会市场全部 20 个专案均具备差异化、完整的 `CommercialValuationAnalysis`（无空缺字段、飞书监控专案明确锁定高付费 B 端招投标/跨境竞品垂域并对比泛科技资讯失败反例）；<br>2) 验证 Ulwick `ODI` 公式 `importance + max(importance - satisfaction, 0)` 数学严格一致，且区分出 `主力抢滩直投` / `精准小切口试单` / `需收缩换道转型` 三档真实战略裁决；<br>3) 验证 `Agent 2` 系统提示词包含商业切口方法论要求，且 LLM 漏填时自动补齐；`generate_opensdd_feature_spec` 内嵌商业价值与抢滩切口研判章节。 |
| `test_ac_fd012_002_nine_file_studio_package_and_dual_mode_static_valuation_parity` | `AC-FD012-002` | 1) 验证 6 大赛道 `ExecutionStudioService.build_package` 产出 **9** 份文件，新增 `commercial_wedge_valuation.md` 包含五大权威方法论、成败案例对比、目标用户量 SAM/SOM、平台触达几率漏斗与 WTP 价值锚点；<br>2) 使用 Node.js 加载纯静态 `frontend/js/api.js`，验证 `ensureClientCommercialValuation` 与静态端 `getStudioPackage` 同样产出含 `commercial_wedge_valuation.md` 的 9 份文件；<br>3) 验证 `frontend/index.html`、`frontend/css/index.css`、`frontend/js/app.js`、`frontend/sw.js` 包含 `#studio-valuation-panel` 与商业记分牌样式契约。 |
| `test_ac_fd012_003_ten_invariant_strict_auditor_positive_and_redteam_negative` | `AC-FD012-003` | 1) 子进程运行 `python3 -m backend.cli audit --strict` 在真实 `frontend/data/` 快照上通过全部 **10** 项不变量（含 `CHK_COMMERCIAL_VALUATION`），`score == 100, total_checks == 10, passed_checks == 10, gaps == []`；<br>2) 红军负向测试：移除快照副本中某条机会的 `commercial_valuation`，`cli audit --strict` 立即以 `returncode == 1` 拦截并报告 `[CHK_COMMERCIAL_VALUATION]`。 |
