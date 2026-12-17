# FD-022 规格说明书：政采详情页服务端直出正文强校验（过滤空白 SPA 壳与跨网封锁站）及飞书云盘多维表锁链字段兼容修复

## 1. 业务背景与第二轮线上真机拨测发现
在 `FD-021` 首次上云执行（GitHub Actions `#50054710457`）并完成跨区域真机拨测复核时，捕获两项深水区兼容性缺陷：
1. **部分地方政采单页应用（如 `*.zfcg.henan.gov.cn/.../content?infoId=`）存在「空壳 HTML + 跨网阻断」**：该类页面在美国 GitHub Actions 节点返回 `HTTP 200`（静态标题仅为 `您好，欢迎访问…政府采购网`，正文依赖前端二次接口渲染），但在香港及跨网环境下直接连接超时，导致部分用户点击无法加载。
2. **飞书云空间权限 API 对 `type=bitable` 的 `comment_entity` 枚举校验差异**：线上实测表明飞书 `PATCH /open-apis/drive/v2/permissions/{token}/public?type=bitable` 对 `comment_entity: "only_full_access"` 返回 `code: 99992402 (field validation failed)`（多维表不支持与 `docx` 相同的 `comment_entity="only_full_access"` 值）；同时当文档应用仅被授予「可编辑」而非「可管理」时返回 `code: 1063004 (User has no share permission)`。

## 2. 验收标准（EARS 规范）

### AC-FD022-001：政采详情页服务端直出标讯正文强校验与跨网不稳定 SPA 空壳剔除
- **WHEN** `is_valid_direct_source_url` 与 `verify_live_source_url` 校验 `med_gov_tender` 候选链接时，**THE SYSTEM SHALL**：
  1. 拒绝跨网阻断且无服务端直出正文的空壳路由（如 `*.zfcg.henan.gov.cn` `/content?infoId=`），使飞书多维表同步器自动将已入表的该类记录纳入 `records/batch_delete` 清理替换；
  2. 在 `verify_live_source_url` 中强制校验返回的 HTML `<title>` 不含 `欢迎访问` 门户迎宾词，且 HTML 正文至少命中 **2 个** 实质招采业务词（`招标`、`采购`、`公告`、`项目`、`供应商`、`投标`、`预算`、`医疗`、`医院`、`仪器`），彻底拦截 WAF 挑战页与空白 SPA 外壳。

### AC-FD022-002：飞书云盘多维表（`type=bitable`）公开链接锁死负载兼容修复与 `1063004` 精准指引
- **WHEN** `FeishuSubscriberAccessGuard.lock_bitable_public_link` 调用飞书 `drive/v2`（或 `drive/v1`）`permissions/{app_token}/public?type=bitable` 时，**THE SYSTEM SHALL** 发送兼容多维表 Schema 的精简防泄密负载（`external_access_entity="open"`, `security_entity="only_full_access"`, `share_entity="only_full_access"`, `link_share_entity="closed"`, `copy_entity="only_full_access"`，不携带引发 `99992402` 的 `comment_entity="only_full_access"`），并在遇到 `1063004` 时明确提示将文档应用权限从「可编辑」切换为「可管理」。
