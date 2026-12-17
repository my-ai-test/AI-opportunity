# FD-020 规格说明书：飞书云盘（`/base/`）防泄密私密门禁、7 天试阅到期自动踢权守护、买方预览物理脱敏与店主后台隔离

## 1. 业务背景与防白嫖核心威胁模型
若对外交付开启了「互联网获得链接的人可阅读」的静态飞书链接，或前端静态站点未做买方预览数据物理截断与店主后台门禁，在真实推广中将面临三大泄密攻击：
1. **评论区晒单泄密攻击**：第 1 个付 `¥9.9` 的买家将飞书链接贴到闲鱼/小红书/知无不言商品评论区或同行大群，若链接未关闭公开访问，全网路人可零成本白看。
2. **7 天试阅超期赖账白嫖**：`¥9.9` 试阅满 7 天未升级 `¥499 / ¥699` 包年时，若靠人工记日期踢人极易遗漏，导致 `¥9.9` 变永久白看。
3. **前端删路径与 `F12` 抓包越权**：准客户拿到 `https://.../buyer.html` 后，若删去 `/buyer.html` 访问根路径 `index.html` 可窥探店主内部后台；或在 `buyer.html` 按 `F12` 查看全量 JSON 可白拿未解锁的 P0 情报。

## 2. 验收标准（EARS 规范）

### AC-FD020-001：飞书云盘多维表格（`/base/`）公开链接强制锁死与二次分享熔断
- **WHEN** 多维表格迁移至飞书云盘（`/base/<app_token>`）并执行巡检同步或 `python3 -m backend.cli omnichannel feishu-guard` 时，**THE SYSTEM SHALL** 自动调用飞书云空间权限接口（`PATCH /open-apis/drive/v2/permissions/{app_token}/public?type=bitable`，失败时回退 `drive/v1`）强制施加四重防泄密锁：
  1. `link_share_entity = "closed"`（关闭公开链接：即使买家将链接贴入任何评论区，未授权路人点开 100% 提示「暂无访问权限」）；
  2. `share_entity = "only_full_access"`（禁止已授权买家二次邀请他人）；
  3. `copy_entity = "only_full_access"`（禁止复制副本、打印与导出 CSV/Excel）；
  4. `comment_entity = "only_full_access"`（禁止表内评论区私联拼单）。

### AC-FD020-002：协作者 7 天试阅倒计时自动建档、到期自动踢出与黑名单秒级吊销
- **WHEN** `FeishuSubscriberAccessGuard.enforce_table_access()` 运行时，**THE SYSTEM SHALL**：
  1. 调用 `GET /open-apis/drive/v1/permissions/{app_token}/members?type=bitable` 扫描当前协作者：永不移除 `perm in {"full_access", "edit"}` 的管理员与应用自身；
  2. 对首次出现的只读协作者（`perm == "view"`，即店主在手机飞书点「同意申请」放行的 `¥9.9` 买家）自动记录 `first_seen_at` 与 `expires_at = first_seen_at + 7 天`，并以脱敏形式持久化至 `frontend/data/feishu_subscribers.json`；
  3. 对已超过 `expires_at` 且不在 `FEISHU_ANNUAL_VIP_MEMBERS`（365 天包年白名单）中的试阅协作者，或命中 `FEISHU_REVOKED_BLACKLIST`（退款/泄密黑名单）的协作者，自动调用 `DELETE /open-apis/drive/v1/permissions/{app_token}/members/{member_id}?type=bitable&member_type={member_type}` 吊销其访问权限并返回吊销清单。

### AC-FD020-003：`buyer_preview.json` 前 3 条物理截断防 `F12` 扒取与线上 `github.io` 店主后台隐身门禁
- **WHEN** 系统生成静态快照及外部访客访问线上站点时，**THE SYSTEM SHALL**：
  1. 自动导出 `frontend/data/buyer_preview.json`，每个切口**物理上仅写入前 3 条免费样表记录**及锁定的总条数（`total_count` / `locked_count`），`frontend/js/buyer.js` 默认仅请求 `./data/buyer_preview.json`，杜绝 `F12` 抓包获取未解锁的付费记录；
  2. 在 `frontend/index.html` 注入 `*.github.io` 域名店主门禁：外部买家若删掉 `/buyer.html` 直接访问根路径且未持有店主解锁凭证（`?owner=hawkeye` 或 `localStorage.ai_radar_owner_unlocked`），立即无感重定向回 `./buyer.html`；本地 `localhost / 127.0.0.1` 调试不受影响，且发给店主私人的每日早报邮件链接自动携带 `?owner=hawkeye`。

### AC-FD020-004：第 14 维红蓝对抗严苛审计（`CHK_ANTI_LEAK_DELIVERY`）正负向门禁
- **WHEN** 执行 `python3 -B -m backend.cli audit --strict` 时，**THE SYSTEM SHALL** 执行全部 **14** 项不变量校验（新增 `CHK_ANTI_LEAK_DELIVERY`）：强校验 `frontend/data/buyer_preview.json` 每切口暴露记录数严格 `<= 3`、`buyer.js` 绑定 `buyer_preview.json`、`index.html` 具备 `ai_radar_owner_unlocked` 店主隐身门禁；若 `buyer_preview.json` 泄露超过 3 条记录，`audit --strict` 必须以 `returncode == 1` 拦截并报告 `[CHK_ANTI_LEAK_DELIVERY]`。
