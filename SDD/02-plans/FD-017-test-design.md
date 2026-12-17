# FD-017 测试设计计划：目标人群鱼塘雷达、SEO 搜索截流矩阵、1v1 靶向破冰与外部买方免登诊断着陆页

## 1. 测试设计原则
严格围绕 `FD-017` 的 `AC-FD017-001` ~ `AC-FD017-004` 构建端到端自动化验收测试，核验后端 `CustomerAcquisitionService`、FastAPI `/api/acquisition/kit`、CLI `backend.cli acquisition generate`、纯静态 Node.js `api.getAcquisitionKit()`、外部买方免登交互诊断页 `frontend/buyer.html` 零内部术语泄露契约，以及 13 维 `audit --strict` 正负向红蓝对抗门禁。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd017_001_persona_fishponds_5x_seo_intercept_matrix_community_posts_and_sniper_outbound` | `AC-FD017-001` | 1) 验证 `CustomerAcquisitionService.build_and_export` 生成双切口（`cross_border_ecom` / `med_gov_tender`）目标买单人群画像、驻扎鱼塘与错位搜索词表；<br>2) 验证每个切口生成 `>= 5` 套差异化 SEO 搜索截流商品卡（标题 `<= 30` 字，100% 通过闲鱼与小红书零违禁词校验）；<br>3) 验证垂直社区干货神帖（知无不言 / 医械圈）内嵌当期真实抓获样本、包含布尔找人检索指令与 1v1 狙击破冰信及 7 天冷启动 SOP。 |
| `test_ac_fd017_002_external_buyer_landing_page_zero_admin_leak_and_lead_magnet_flow` | `AC-FD017-002` | 1) 验证 `frontend/buyer.html`、`frontend/css/buyer.css`、`frontend/js/buyer.js` 完整存在，且 `buyer.html` 绝不包含 `"生存现金流记分牌"`、`"Agent 1"`、`"FALSIFIED"` 等卖家内部后台词汇；<br>2) 验证 `buyer.js` 实现 URL `?wedge=&q=&utm_source=` 解析、实时关键词过滤、前 3 条带 `\uFEFF` UTF-8 BOM 的免费 CSV 样表导出、P0 模糊付费墙遮罩、ROI 测算计算器及带 `utm_source` 归因码的 `¥9.9` 试阅口令生成。 |
| `test_ac_fd017_003_studio_acquisition_console_api_cli_and_static_parity` | `AC-FD017-003` | 1) 验证 FastAPI `GET /api/acquisition/kit` 与 CLI `backend.cli acquisition generate`；<br>2) 使用 Node.js 验证纯静态 `frontend/js/api.js` `getAcquisitionKit()`；核验 `frontend/index.html` (`#studio-acquisition-panel`)、`frontend/js/app.js` (`renderStudioAcquisitionPanel`) 及 `frontend/sw.js` (`v17` 缓存 `./buyer.html` 与 `./data/acquisition_kit.json`)。 |
| `test_ac_fd017_004_thirteen_check_strict_audit_positive_and_redteam_negative` | `AC-FD017-004` | 1) 验证 `python3 -B -m backend.cli audit --strict` 通过全部 **13** 项不变量（`score == 100, total_checks == 13, passed_checks == 13, gaps == []`）；<br>2) 负向红蓝对抗测试：向临时副本的 `acquisition_kit.json` 注入违禁导流词或删减 SEO 截流卡至 `< 5` 套，验证 `audit --strict` 立即以 `returncode == 1` 拦截并输出 `[CHK_CUSTOMER_ACQUISITION]`。 |
