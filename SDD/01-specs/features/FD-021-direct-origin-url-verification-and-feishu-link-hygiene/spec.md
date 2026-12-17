# FD-021 规格说明书：云文档源链接直连脱壳、政府/高校官网详情页真实 HTTP 200 强核验与飞书存量中转脏链自动清扫引擎

## 1. 业务背景与根因诊断
在真实交付飞书多维表格与在线云文档时，用户核验发现源链接存在两大严重体验与可用性缺陷：
1. **第三方聚合中转（`news.google.com`）污染**：`1A` 医疗与高校政采采集器原样保留了 RSS `<link>` 中的 `https://news.google.com/rss/articles/CBMi...` 加密跳转地址。国内用户无代理环境下直接打不开；即使通过代理访问，也需经过 Google News 中转跳转，违背「直接提供真实有效的政府/高校官方招采原链」的商业交付标准。
2. **缺失目标详情页真实连通性（HTTP 200 / TLS / 防软 404）前置拨测**：对线上 6 条中转链接脱壳实测表明，其中 3 条背后的地方站点分别存在连接超时（`ConnectTimeout`）及 TLS 椭圆曲线证书损坏（`SSL: BAD_ECPOINT`）；同时离线兜底基线中也混有笼统市政府大首页（`/`）与已下架返回 `HTTP 404` 的旧跨境商品 handle。
3. **飞书多维表格存量中转脏行残留**：已同步进飞书多维表格的历史记录若不自动清理，即使新班次切换为官网直链，旧的 `news.google.com` 记录仍会残留在客户视图中。

## 2. 验收标准（EARS 规范）

### AC-FD021-001：聚合中转链接（`news.google.com` 等）强制脱壳还原为政府/高校官网详情直链
- **WHEN** 政采或行业情报采集器获取到包含 `news.google.com/rss/articles/...`（或任何搜索/短链中转域名）的候选链接时，**THE SYSTEM SHALL** 通过 `decode_google_news_article_url`（同时兼容 Base64 内嵌直链与 `Fbv4je` `batchexecute` 签名协议）将其还原为原始官方站点直链；严禁任何中转域名（`news.google.com`、`google.com`、`bing.com`、`baidu.com`、`t.co`、`bit.ly`）进入 `source_url`，且必须校验 `1A` 医疗政采链接为权威官方域名（`.gov.cn` / `.edu.cn` / `.org.cn` 或公立医院官网）的**具体公告详情页路径**（拒绝裸根路径 `/` 与翻页列表页 `pageNum=`）。

### AC-FD021-002：双切口目标详情页真实 HTTP 200 + TLS + 防软 404 前置拨测与正文标题补全
- **WHEN** `collect_med_gov_tender_alerts` 或 `collect_cross_border_ecom_alerts` 在联网模式下构建情报记录时，**THE SYSTEM SHALL**：
  1. 使用 `verify_live_source_url` 对每条候选目标直链发起真实 HTTP `GET` 请求核验：仅放行 TLS 握手成功、`status_code == 200`、最终重定向 URL 非中转域名且非裸首页、响应内容长度达标且不含软 404 报错词（`404 Not Found` / `页面不存在` / `Page Not Found`）的真实有效网页；
  2. 当全国公共资源交易平台（`www.ggzy.gov.cn`）等官方详情页的外部索引标题为通用平台名时，自动从已拉取的 HTML `<h1>`~`<h4>` 标题标签中提取真实招采项目标题；
  3. 离线兜底基线（`_verified_med_tender_baseline` 与 `_verified_cross_border_baseline`）中的所有 URL 均必须为经过真机 `HTTP 200` 拨测通过的具体公告详情页与在架商品详情页。

### AC-FD021-003：飞书多维表格存量中转/失效脏行自动清扫（`batch_delete`）与在线拨测 CLI
- **WHEN** 执行 `sync_records_to_feishu_bitable` 向飞书多维表格同步数据时，**THE SYSTEM SHALL** 自动检查表内存量记录的 `原始出处链接` 字段：凡命中 `news.google.com` 等中转域名、`example.com`、空链接或裸根域名首页的历史脏记录，自动纳入 `records/batch_delete` 予以物理清除（在返回结果中披露 `pruned_invalid_url_count`），并写入最新验证通过的官网直链记录；同时提供 `python3 -m backend.cli beachhead verify-links` 命令支持对当前快照全部链接执行一键实时 HTTP 连通性核验。

### AC-FD021-004：第 15 维红蓝对抗严苛审计（`CHK_DIRECT_SOURCE_URLS`）全快照零中转/零裸首页门禁
- **WHEN** 执行 `python3 -B -m backend.cli audit --strict` 时，**THE SYSTEM SHALL** 执行全部 **15** 项不变量检查（新增 `CHK_DIRECT_SOURCE_URLS`）：扫描 `beachhead_patrol.json`、`buyer_preview.json`、`omnichannel_packages.json` 及 `deliveries/*.html`，强制校验零中转链接残留（`0` 条 `news.google.com` 等）、`1A` 政采链接 100% 为官方具体公告详情页、`1B` 跨境链接 100% 为 `/products/<handle>` 具体商品页；若向快照注入 `news.google.com` 中转链或裸政府首页，`audit --strict` 必须以 `returncode == 1` 拦截并报告 `[CHK_DIRECT_SOURCE_URLS]`。
