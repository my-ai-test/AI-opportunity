# FD-014 规格说明书：1B 跨境竞品 18 维运营总监级情报矩阵与欧美黄金时区分频状态差分巡检引擎

## 1. 背景与商业痛点诊断
在 `FD-013` 首版交付后，针对场景 `1B`（`cross_border_ecom`：跨境独立站/亚马逊精品卖家竞品断货与调价雷达）的实盘买方视角审视暴露出两大商业短板：
1. **7 列通用 CSV 过于单薄，缺乏跨境卖家真正买单的硬核经营维度**：
   - 首版 CSV 仅输出 7 列通用文本字段，且 6 条样本全部挤占为同质化的断货条目（甚至混入 `Gift-` 赠品 SKU），价格、折扣率、库存变体比均被揉进一段文本摘要，无法在 Excel / 飞书多维表格中按数值排序、透视或区分「全线断货 vs 单色清尾货」。
   - 真正的跨境精品卖家（年销 `$1M–$20M` 亚马逊 + Shopify 团队）付费决策依赖以下深水区情报：**内部泄露 SKU 编码**（如 `95993-amz`）、**变体级有货比与清尾货鉴别**（如 `1/3 变体在售` 切勿盲目跟降主色以免破坏亚马逊 30 天最低参考价 `Reference Price`）、**现价/原价/降幅数值列**、**Shopify 后台泄露营销暗标与隐藏折扣码**（如 `amz需求`、`School30`、`HOT`、`Bundle`、`Volume_discount`）、**上架天数与新品首发卡位**、**跨期状态流转（State Delta）**、**英文 PPC 截流关键词**及**量化毛利/抢单测算**。
2. **每日 1 次（北京时间 `07:47`）巡检频率与跨境欧美时区严重错位**：
   - 不同于国内工作日白天发标的 `1A 医疗政采`（每日早盘+午盘 2 次即足够），跨境电商的价格切换与限时 Deal 集中发生在 **美东零点（北京时间 `13:00–15:00`）** 与 **美西零点（北京时间 `16:00`）**，而爆款断货最高发于 **美区家庭晚间购物高峰（美西 `19:00–23:00` = 北京时间 `11:00–15:00`）**。每天仅早上跑 1 次会导致 16~19 小时的响应滞后，错失短暂断货截流与调价防守黄金窗口。
   - 同时若高频无差别推送又会引发飞书群刷屏疲劳，必须引入 **「分赛道双轨分频（云端每 4 小时 6 班卡点 + 企业端 15/30 分钟大促战时轮询）+ 跨期状态差分静默门禁（`--only-on-change`）」**。

## 2. 验收标准（EARS 规范）

### AC-FD014-001：1B 跨境竞品 18 列运营总监级 CSV 契约、四类信号均衡覆盖与跨期状态差分
- **WHEN** 系统执行 `collect_cross_border_ecom_alerts` 或生成 `cross_border_ecom` 切口快照时，**THE SYSTEM SHALL**：
  1. 自动过滤赠品与非核心商品（`gift-`、`gift card`、`warranty`、`sticker`、`coffee cup`、`shipping protection`、`exclude-from-gmc`），并在单次快照中均衡覆盖不少于 **3 类** 跨境核心情报信号（`🚨 爆款全线断货`、`⚠️ 主力变体缺货/清尾货鉴别`、`📉 大幅降价 / 📦 Bundle 组合促销`、`🆕 新品首发与渠道暗标`），总条目数 `>= 6`；
  2. 为每条跨境异动填充结构化电商字段：`category`（细分品类）、`sku_code`（竞品内部 SKU）、`stock_detail`（变体有货比，如 `0/3` 或 `1/3`）、`current_price_usd`、`original_price_usd`、`discount_pct`、`merchandising_tags`（后台营销暗标/促销码解析）、`launch_lifecycle`（上架日期与在架天数）、`delta_status`（与上期快照比对的状态流转）、`ad_hijack_keywords`（英文 Amazon/Google 截流词）及 `est_commercial_impact`（量化抢单/保毛利价值）；
  3. 为 `cross_border_ecom` 导出包含 **18 列** 可直接数值排序透视且带 UTF-8 BOM 防 Excel 中文乱码兼容能力的专业 CSV，以及 15 列跨境专享飞书多维表扩展 Schema（`FEISHU_CROSS_BORDER_WARROOM_FIELD_SPECS`）。

### AC-FD014-002：欧美黄金时区每 4 小时分频巡检工作流、状态差分静默推送与大促战时轮询模式
- **WHEN** 云端 GitHub Actions 或 CLI / 投产包执行巡检时，**THE SYSTEM SHALL**：
  1. 将 `.github/workflows/feishu_beachhead_patrol.yml` 升级为 **每 4 小时 1 次（每日 6 班：`47 3,7,11,15,19,23 * * *` UTC，对应北京时间 `03:47 / 07:47 / 11:47 / 15:47 / 19:47 / 23:47`）** 双轨分频调度：在北京时间 `07:47` 与 `15:47` 执行 `all` 双切口巡检（`1A 医疗政采` 每日 2 次），其余 4 个欧美交易高峰班次精准巡检 `cross_border_ecom` 并启用 `--only-on-change`；
  2. 在 `backend/cli.py beachhead patrol` 支持 `--only-on-change` 参数：当本轮巡检相对上一期快照无实质价格/库存/新品变化（`has_material_delta == False`）时静默跳过飞书群 Webhook 推送，杜绝无效刷屏；
  3. 在生成的投产包 `pipeline_runner.py` 中新增 `--interval-minutes`（支持 `240` 标准每4小时、`30` 企业高频档、`15` Prime Day/黑五大促战时档循环守护巡检）且 AST 100% 编译通过。

### AC-FD014-003：前端跨境深水区指标可视化、UTF-8 BOM Excel 直开下载与第 11 维硬审计升级
- **WHEN** 用户在在线或纯静态 GitHub Pages 移动端打开场景 1 发射台切换至 `1B 跨境竞品` 时，**THE SYSTEM SHALL**：
  1. 在面板中明确展示推荐分频策略（`云端标准版：每4小时欧美6班状态差分巡检 ｜ 大促战时版：每15-30分钟高频轮询`），并在异动卡片上直观展示 `SKU编码`、`变体有货比`、`后台营销暗标`、`跨期状态流转` 与 `亚马逊30天参考价毛利防守/截流策略`，点击下载 CSV 时自动注入 `\ufeff` UTF-8 BOM 确保中文 Excel 零乱码直开；
  2. 升级 `MonetizationReadinessAuditor._check_scenario1_beachhead()`（`CHK_SCENARIO1_BEACHHEAD`）：强制核验 `cross_border_ecom` CSV 列数 `>= 16`、信号类型多样性 `>= 3`、零 `gift-` 脏赠品混入，以及云端工作流配置 `47 3,7,11,15,19,23 * * *` 每 4 小时分频调度。
