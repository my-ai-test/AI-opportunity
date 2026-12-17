# FD-018 测试设计计划：飞书知识库（`/wiki/`）多维表格自动寻址、参数清洗与业务码强校验

## 1. 测试设计原则
围绕 `AC-FD018-001` ~ `AC-FD018-003` 构建确定性 Mock HTTP 传输测试，100% 复现用户真实遇到的 `table_id="tblVhe2ENe7Lr8OX&view=vew4bP93aU"`、`/wiki/M7NMwOMl7in622kEtvAc5Uqvnnd` 知识库节点寻址、`HTTP 200` + `{"code": 91402}` 假成功拦截，以及在线活文档 `drive/v2/permissions` `400` 降级续写。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd018_001_sanitize_dirty_table_id_and_resolve_feishu_wiki_node_to_bitable_obj_token` | `AC-FD018-001` | 传入 `app_token="M7NMwOMl7in622kEtvAc5Uqvnnd"` 与脏 `table_id="tblVhe2ENe7Lr8OX&view=vew4bP93aU"`（以及完整 `/wiki/...` URL），验证自动剥离 `&view=...`，且在 `bitable/v1` 报 `NOTEXIST` 时自动调用 `wiki/v2/spaces/get_node` 解析真实 `bascnRealAppToken` 完成 15 列建表与记录写入。 |
| `test_ac_fd018_002_reject_feishu_http200_nonzero_business_code_with_actionable_diagnosis` | `AC-FD018-002` | 模拟飞书返回 `HTTP 200` 但 JSON `{"code": 91403, "msg": "Forbidden"}` 或 `wiki` 权限缺失 `99991672`，验证系统绝不误报 `"ok": True`，而是抛出含飞书错误码与中文排障指引（`添加文档应用` / `wiki:wiki:readonly`）的异常，且 CLI 记录 `feishu_bitable.ok == False`。 |
| `test_ac_fd018_003_living_docx_permission_400_graceful_fallback_preserves_doc_and_content` | `AC-FD018-003` | 模拟 `docx/v1/documents` 创建成功但 `drive/v2/permissions/{id}/public` 返回 `400 Bad Request`，验证 `create_living_docx` 优雅降级返回 `document_id` 与 `permission_warning`，后续 `sync_living_docx_for_wedge` 仍完整写入 Markdown 内容块。 |
