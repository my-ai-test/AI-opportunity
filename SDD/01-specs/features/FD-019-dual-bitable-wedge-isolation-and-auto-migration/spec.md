# FD-019 规格说明书：双垂域飞书多维表格物理隔离路由（1A 医疗招标表 vs 1B 跨境总监表）与存量异构记录自动迁出

## 1. 业务背景与商业隔离诉求
在商业化对外交付中，`1A 医疗器械/高校政采招投标` 与 `1B 跨境精品竞品 18 维断货调价` 面向完全不同的买方客群且表结构不同（1A 为 7 列标准招采表，1B 为 15 列跨境运营总监表）。若共用同一张多维表格，分享只读试阅链接时会导致跨行业数据串表与空列干扰。需支持将 1A 招标专线独立路由至第二个飞书多维表格，并在启用分表后自动从原表中清理已迁出的异构切口历史记录。

## 2. 验收标准（EARS 规范）

### AC-FD019-001：双切口独立多维表格与分群 Webhook 路由解析（零破坏向后兼容）
- **WHEN** 执行 `python3 -m backend.cli beachhead patrol --sync-feishu-bitable` 或运行 GitHub Actions `feishu_beachhead_patrol.yml` 时，**THE SYSTEM SHALL**：
  1. 支持按切口独立读取多维表格配置：
     - `1A 医疗政采招标 (med_gov_tender)`：优先读取 `FEISHU_MED_BITABLE_APP_TOKEN` + `FEISHU_MED_BITABLE_TABLE_ID`（若仅配置了 `FEISHU_MED_BITABLE_TABLE_ID` 未配 `APP_TOKEN`，支持复用基础 `FEISHU_BITABLE_APP_TOKEN`；若均未配置，向后兼容回退至默认 `FEISHU_BITABLE_APP_TOKEN` + `FEISHU_BITABLE_TABLE_ID`）；
     - `1B 跨境电商竞品 (cross_border_ecom)`：优先读取 `FEISHU_ECOM_BITABLE_APP_TOKEN` + `FEISHU_ECOM_BITABLE_TABLE_ID`（未单独配置时无缝复用现有的 `FEISHU_BITABLE_APP_TOKEN` + `FEISHU_BITABLE_TABLE_ID`，用户无需改动已有跨境表配置）；
  2. 当 `1A` 与 `1B` 指向不同的目标数据表 `(resolved_app_token, clean_table_id)` 时，`1A 招标表` 严格按 **7 列精简招采标准列** 建表并仅写入 `med_gov_tender` 记录，`1B 跨境表` 严格按 **15 列跨境总监级字段** 建表并仅写入 `cross_border_ecom` 记录；
  3. 支持可选分群 Webhook（`FEISHU_MED_WEBHOOK_URL` / `FEISHU_ECOM_WEBHOOK_URL`），未单独配置时自动回退至 `FEISHU_WEBHOOK_URL`。

### AC-FD019-002：启用分表后原表异构切口存量记录自动迁出清理（Auto-Prune Migration）
- **WHEN** `med_gov_tender` 与 `cross_border_ecom` 已配置指向两张不同的多维表格数据表时，**THE SYSTEM SHALL** 在同步写入各自专属记录的同时，自动检测并调用飞书 `records/batch_delete` 删除混留在对方表中的异构切口记录（按对方切口的 `去重主键` 或特征前缀精准识别，绝不误删用户手写备注行），实现存量招标数据一键“挪表”净化。
