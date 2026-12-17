# FD-022 测试设计计划：政采详情页服务端直出正文强校验与飞书云盘多维表锁链字段兼容修复

## 1. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd022_001_reject_spa_shell_and_geo_flaky_henan_zfcg_urls_in_hygiene_and_live_verifier` | `AC-FD022-001` | 验证 `is_valid_direct_source_url` 拦截 `puyang.zfcg.henan.gov.cn/puyang/content?infoId=2046211`；验证 `verify_live_source_url` 拒绝仅含 `您好，欢迎访问…` 且无实质招采正文的 `HTTP 200` 空白 SPA 壳，而放行含真实招采正文的 `.gov.cn` / `.edu.cn` 详情页。 |
| `test_ac_fd022_002_bitable_public_permission_payload_omits_invalid_comment_entity_and_passes_strict_audit` | `AC-FD022-002` | 验证 `PRIVATE_BITABLE_PUBLIC_PERMISSION_V2` 与 `lock_bitable_public_link` 发送给 `type=bitable` 的 JSON 不含引发飞书 `99992402` 的 `comment_entity`，同时严格保持 `link_share_entity == "closed"`、`share_entity == "only_full_access"`、`copy_entity == "only_full_access"`，且 15 维 `audit --strict` 全绿。 |
