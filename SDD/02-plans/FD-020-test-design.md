# FD-020 测试设计计划：飞书云盘防泄密私密门禁、7 天到期自动踢权、买方预览物理截断与店主后台隐身门禁

## 1. 测试设计原则
严格覆盖 `AC-FD020-001` ~ `AC-FD020-004`，验证飞书云盘 `/base/` 多维表格公开链接强制关闭、二次分享禁用、7 天试阅到期自动调用 `DELETE .../members/{id}` 踢出、包年白名单豁免、退款黑名单秒踢、`buyer_preview.json` 物理 `<= 3` 条防 `F12` 扒取、`index.html` 线上域名店主门禁以及 14 维 `audit --strict` 正负向红蓝对抗测试。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd020_001_lock_cloud_drive_bitable_public_link_and_disable_buyer_reshare` | `AC-FD020-001` | 模拟飞书 `PATCH /open-apis/drive/v2/permissions/{app_token}/public?type=bitable`（及 `drive/v1` 回退），验证强制写入 `link_share_entity == "closed"`、`share_entity == "only_full_access"`、`copy_entity == "only_full_access"`、`comment_entity == "only_full_access"`。 |
| `test_ac_fd020_002_auto_track_7day_trial_collaborators_revoke_expired_and_protect_annual_vips` | `AC-FD020-002` | 模拟飞书表协作者列表含：`owner` (`full_access`)、新进试阅买家 `ou_fresh`、已满 8 天的试阅买家 `ou_expired`、已满 20 天但在 `FEISHU_ANNUAL_VIP_MEMBERS` 的包年客户 `ou_annual`、以及命中 `FEISHU_REVOKED_BLACKLIST` 的恶意买家 `ou_leaker`；验证系统仅对 `ou_expired` 与 `ou_leaker` 调用 `DELETE .../members/{id}`，保护 `owner` 与 `ou_annual`，并为 `ou_fresh` 建立 7 天倒计时脱敏档案。 |
| `test_ac_fd020_003_buyer_preview_physical_3row_cap_and_github_io_owner_gate` | `AC-FD020-003` | 验证 `CustomerAcquisitionService.build_and_export` 生成 `frontend/data/buyer_preview.json`，双切口 `preview_records` 长度均严格 `== 3` 且 `locked_count > 0`；验证 `buyer.js` 请求 `./data/buyer_preview.json`；验证 `index.html` 包含 `ai_radar_owner_unlocked` 与 `./buyer.html` 重定向门禁，且早报邮件带 `?owner=hawkeye`。 |
| `test_ac_fd020_004_fourteen_check_strict_audit_positive_and_preview_leak_redteam` | `AC-FD020-004` | 验证 `python3 -B -m backend.cli audit --strict` 通过全部 **14** 项检查（`score == 100, total_checks == 14, gaps == []`）；负向红蓝测试：向临时 `buyer_preview.json` 塞入第 4 条记录时，`audit --strict` 以 `returncode == 1` 拦截并报告 `[CHK_ANTI_LEAK_DELIVERY]`。 |
