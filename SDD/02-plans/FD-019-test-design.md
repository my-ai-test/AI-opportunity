# FD-019 测试设计计划：双垂域飞书多维表格物理隔离路由与存量异构记录自动迁出

## 1. 测试设计原则
围绕 `AC-FD019-001` 与 `AC-FD019-002`，使用 Mock 飞书 OpenAPI 传输层与 CLI 环境变量测试，验证 `1A 医疗招标`（7 列）与 `1B 跨境电商`（15 列）双表独立建表写入、向后兼容单表回退，以及分表后原跨境表中存量招标记录自动 `batch_delete` 迁出净化。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd019_001_dual_bitable_routing_7col_tender_vs_15col_ecom_and_fallback` | `AC-FD019-001` | 1) 配置 `FEISHU_BITABLE_APP_TOKEN/TABLE_ID`（作为 1B 跨境表）+ `FEISHU_MED_BITABLE_APP_TOKEN/TABLE_ID`（作为 1A 招标新表），验证 `resolve_wedge_bitable_targets` 解析出两张独立表；<br>2) 验证 CLI `beachhead patrol --wedge all --init-feishu-schema --sync-feishu-bitable --warroom-schema` 对 `1A 招标表` 仅建 **7 列** 并只写 `med_gov_tender` 记录，对 `1B 跨境表` 建 **15 列** 并只写 `cross_border_ecom` 记录。 |
| `test_ac_fd019_002_auto_prune_foreign_tender_rows_from_ecom_bitable_after_split` | `AC-FD019-002` | 模拟原跨境表（`tblVhe2ENe7Lr8OX`）中残留了分表前混入的 `med_gov_tender` 招标记录（`rec_old_med_1`, `rec_old_med_2`）以及正常跨境记录（`rec_ecom_1`），启用双表同步后，验证新招标表成功写入全部招标记录，且原跨境表自动调用 `records/batch_delete` 精准删除 `["rec_old_med_1", "rec_old_med_2"]` 而保留 `rec_ecom_1`。 |
