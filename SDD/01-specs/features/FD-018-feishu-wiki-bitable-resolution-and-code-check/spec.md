# FD-018 规格说明书：飞书知识库（`/wiki/`）多维表格自动寻址、参数容错清洗与 OpenAPI 业务码（`code == 0`）强校验

## 1. 问题根因与业务背景
实盘联调飞书多维表格（如 `https://xxx.feishu.cn/wiki/M7NMwOMl7in622kEtvAc5Uqvnnd?table=tblVhe2ENe7Lr8OX&view=vew4bP93aU`）时暴露出三大工程缺陷：
1. **`TABLE_ID` 粘贴容错缺失**：用户从浏览器地址栏复制 `table=` 参数时极易连带 `&view=vew...` 一并粘入 `FEISHU_BITABLE_TABLE_ID`，导致请求路径拼接错误。
2. **飞书知识库（`/wiki/`）节点 Token 与独立多维表格（`/base/`）`app_token` 混用**：在飞书知识库内新建的多维表格 URL 路径为 `/wiki/<node_token>`，必须先调用 `GET /open-apis/wiki/v2/spaces/get_node?token=<node_token>` 解析出底层真实的 `obj_token`（即 Bitable `app_token`），否则直接调用 `bitable/v1/apps/<token>` 会因 Token 类型不匹配而找不到表。
3. **飞书 OpenAPI `HTTP 200` + `{"code": != 0}` 假成功盲区**：飞书接口在应用权限不足、未添加文档应用或 Token 错误时，常返回 `HTTP 200` 且 JSON 体 `code != 0`（或 `HTTP 4xx` 附带 JSON `code/msg`）；原先仅调用 `resp.raise_for_status()` 导致误报 `inserted_count > 0` 的假成功，且 `FeishuLivingDocxPublisher.create_living_docx` 在新租户外部公开权限受限时直接中断文档写入。

## 2. 验收标准（EARS 规范）

### AC-FD018-001：`app_token` / `table_id` 智能清洗与 `/wiki/` 知识库节点自动寻址
- **WHEN** 系统调用 `ensure_feishu_bitable_schema()` 或 `sync_records_to_feishu_bitable()` 时，**THE SYSTEM SHALL**：
  1. 自动清洗 `app_token` 与 `table_id`（支持直接传入含 `&view=...`、`?table=...` 甚至完整飞书 `/base/` 或 `/wiki/` URL，精准提取纯净 `token` 与 `tbl...` 标识）；
  2. 若输入为 `/wiki/` URL，或直接请求 `bitable/v1/apps/{token}/tables/{table_id}/fields` 返回飞书非零错误码 / `4xx` 时，自动调用 `GET /open-apis/wiki/v2/spaces/get_node?token={token}` 将知识库 `node_token` 解析为真实多维表格 `obj_token` 后完成建列与增量写入。

### AC-FD018-002：飞书 OpenAPI `code == 0` 业务码强校验与可行动中文诊断报错
- **WHEN** 飞书多维表格或知识库接口返回 `HTTP >= 400` 或 `HTTP 200` 但 JSON `code != 0` 时，**THE SYSTEM SHALL**：
  1. 严禁返回 `"ok": True` 或伪造 `inserted_count`，必须抛出或返回携带飞书原始 `code`、`msg` 及中文修复指引的明确错误（例如区分「未在表格右上角 `··· → 更多 → 添加文档应用` 授权可编辑」、「知识库表格需开通 `wiki:wiki:readonly` 权限或改用云盘 `/base/` 多维表格」）；
  2. 在 `backend.cli beachhead patrol` 中捕获飞书同步异常并输出 `feishu_bitable: {"ok": False, "error": ...}`，确保日志真实透明。

### AC-FD018-003：飞书在线活文档（`docx/v1`）权限设置优雅降级不阻断内容写入
- **WHEN** `FeishuLivingDocxPublisher.create_living_docx()` 创建文档成功但调用 `drive/v2/permissions/{doc_id}/public` 返回 `4xx` 或 `code != 0`（如新飞书租户禁止应用直接开启互联网公开链接）时，**THE SYSTEM SHALL** 自动回退尝试租户内可读权限或记录 `permission_warning`，并继续完成 `update_living_docx_in_place()` 正文写入与 `document_id` 持久化，不因分享权限受限而丢弃已创建的在线文档。
