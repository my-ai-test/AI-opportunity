# FD-021 测试设计计划：云文档源链接直连脱壳、政府/高校官网详情页真实 HTTP 200 强核验与飞书存量中转脏链自动清扫

## 1. 测试设计原则
严格绑定 `AC-FD021-001` ~ `AC-FD021-004`，验证 Google News 中转加密链接脱壳还原、政府/高校官网详情页路径合规校验、真实 HTTP 200 / TLS 异常 / 404 / 软 404 过滤与 `ggzy.gov.cn` 正文标题提取、飞书多维表格存量 `news.google.com` 脏行自动 `batch_delete` 清扫，以及第 15 维 `CHK_DIRECT_SOURCE_URLS` 正负向红蓝对抗门禁。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd021_001_unwrap_google_news_redirect_and_enforce_official_gov_edu_detail_url` | `AC-FD021-001` | 模拟 `news.google.com/rss/articles/CBMi...`（含 `Fbv4je` `batchexecute` 与 Base64 两种形态），验证成功还原为 `https://www.dg.gov.cn/.../post_4620641.html` 直链；验证 `is_valid_direct_source_url` 严格拦截 `news.google.com`、裸首页 `https://www.dongtai.gov.cn/` 与列表页 `?pageNum=44`。 |
| `test_ac_fd021_002_live_http200_verifier_drops_dead_or_ssl_broken_urls_and_extracts_ggzy_heading` | `AC-FD021-002` | 模拟候选直链分别返回：`HTTP 200` 有效公告页、`HTTP 404` 下架商品、TLS/连接异常（`ConnectError`）、软 404（`"404 Page Not Found"`）以及标题为 `"全国公共资源交易平台"` 但正文 `<h4>` 含真实医院二次招标标题的 `ggzy.gov.cn` 页面；验证仅有效详情页入库且自动补全真实标讯标题；同时校验离线双切口基线 URL 100% 符合详情直链规范。 |
| `test_ac_fd021_003_feishu_bitable_sync_auto_prunes_stale_google_news_and_homepage_rows` | `AC-FD021-003` | 模拟飞书多维表已有记录中含有 `https://news.google.com/rss/articles/...` 及裸政府首页 `https://www.lg.gov.cn/` 的历史脏行；执行 `sync_records_to_feishu_bitable` 时，验证自动发起 `POST .../records/batch_delete` 删除全部脏链接行（`pruned_invalid_url_count == 2`）并写入全新官网直链行，同时验证 CLI `beachhead verify-links` 正常输出核验报告。 |
| `test_ac_fd021_004_fifteen_check_strict_audit_positive_and_redirector_url_redteam` | `AC-FD021-004` | 验证 `python3 -B -m backend.cli audit --strict` 通过全部 **15** 项检查（`score == 100, total_checks >= 15, gaps == []`），且真实静态快照 `0` 条 `news.google.com`；负向红蓝测试：向临时 `beachhead_patrol.json` 注入 `https://news.google.com/rss/articles/xxx` 或裸首页 `https://www.dongtai.gov.cn/` 时，`audit --strict` 均以 `returncode == 1` 拦截并报告 `[CHK_DIRECT_SOURCE_URLS]`。 |
