# FD-015 规格说明书：飞书活文档双向交互 × 闲鱼双模上架秒发 × 小红书 L1+L2 合规种草全自动打通引擎

## 1. 背景与选型决策锚点
依据用户已拍板的三项核心工程选型，在场景 1（`opp_0f180db43a15` 双黄金抢滩专线：`1A 医疗政采` & `1B 跨境竞品 18 维情报`）之上构建从**交付活文档到公域货架上架与种草引流**的全链路自动化基础设施：
1. **飞书生态（双向交互双模内置 + 在线云文档原地热更新）**：
   - 同时内置 **模式 A（Cloudflare Worker 无服务器边缘网关 `<150ms` 验签响应 + GitHub `repository_dispatch` 异步联动）** 与 **模式 B（飞书官方 `lark-oapi` `WSClient` 免公网 IP / 免域名 WebSocket 长连接守护引擎）**；
   - 支持客户直接在飞书群卡片点击动作按钮（`👍 高价值保留`、`⚠️ 误报屏蔽此SKU`、`🔄 立即重扫`）或发送 `@机器人 加源 <域名/省份>` / `屏蔽 <词>`，动态写回持久化配置 `frontend/data/beachhead_sources.json` 与 `feedbacks.json`，并在下一班巡检真实生效；
   - 实现飞书在线云文档（`docx/v1`）**永久同链接原地热更新**（`batch_delete` 清空旧快照块 + `blocks/convert` Markdown 转原生块写入），并支持 `drive/v2` `¥9.9` 试阅防白嫖权限锁（可读但禁复制/禁导出/禁打印）。
2. **闲鱼生态（尚未购买闲管家，Stage A + Stage B 双模同建）**：
   - **Stage A（零软件成本当天上架包）**：自动渲染带今日日期戳与最新抓获实盘案例的 `1080×1080`（`1:1`）高转化商品首图 SVG（支持前端浏览器 `<canvas>` 一键直出高清 `.png`）、内置闲鱼违禁导流词净化器（剔除微信号/VX/外链等违规词）及拍下 3 秒自动发卡话术（内嵌永久飞书在线云文档链接）；
   - **Stage B（闲管家 `open.goofish.pro` OpenAPI 全自动客户端）**：完整内置官方 MD5 签名（`md5(app_key,body_md5,timestamp,app_secret)`）、自动创建与发布商品（`/api/open/product/create` & `publish`）、每日鲜活案例热更新（`/api/open/product/edit`）及订单付款 Webhook 3 秒自动发货并记入雷达实盘营收账本（`+¥9.90`，扣除 `0.6%` 平台费）。
3. **小红书生态（尚未开通千帆店铺，未开店冷启动/千帆预置 + L1 真机 5 秒唤起 + L2 本机住宅 IP CDP 草稿脚本同建）**：
   - **未开店冷启动与千帆 `ark.xiaohongshu.com` 预置切换**：默认启用未开店零限流「官方粉丝群聊/置顶评论」合规钩子；同时预置完整千帆开放平台 SPU/素材创建客户端（严格校验 `750px~1242px` 图片尺寸规范），开店填 Key 后即刻切换商品卡 `item_id` 模式；
   - **L1（100% 零封号真机 5 秒唤起套件）**：基于当期真实捕获数据动态生成 6 张 `1080×1440`（`3:4`）杂志级干货套卡（支持浏览器一键转高清 `.png`）、`≤20字` 爆款标题、通过 `ANTI_BAN_GUARD` 0 违禁词净化的正文标签及 `xhsdiscover://` 真机唤起入口；
   - **L2（本机住宅 IP 持久化 Chrome `CDP` 创作者草稿箱投递脚本）**：生成独立可下载的 `xhs_creator_cdp_drafter.py`，强制内置机房环境变量拒绝熔断、单号每日 `≤2 篇` 且间隔 `≥4 小时` 硬频控，复用本机 `127.0.0.1:9222` 已登录真实 Chrome 自动上传套卡并存入 `creator.xiaohongshu.com` 草稿箱。

## 2. 验收标准（EARS 规范）

### AC-FD015-001：飞书在线云文档（`docx/v1`）原地热更新、防白嫖权限锁与双模（Cloudflare Worker + `WSClient`）双向交互闭环
- **WHEN** 系统执行飞书活文档发布或接收到飞书交互卡片/机器人回调事件时，**THE SYSTEM SHALL**：
  1. 通过 `FeishuLivingDocxPublisher` 支持创建在线文档、调用 `drive/v2/permissions` 锁定试阅禁复制权限（`copy_entity == "only_full_access"`），并通过 `children/batch_delete` + `blocks/convert` + `descendant` 原地替换更新同一 `document_id` 内容而绝不无限膨胀；
  2. 同时提供 **模式 A** 可直接部署的 Cloudflare Worker 无服务器网关脚本（支持 `url_verification` `challenge` 握手、签名/Token 核验、`<3s` 即时卡片响应及 GitHub `repository_dispatch` 转发）与 **模式 B** `FeishuLongConnBotRunner`（兼容 `lark-oapi` `WSClient` 免公网长连接）；
  3. 对 `add_source`（追加监控竞品域名/省市）、`mute_item`（屏蔽误报 SKU/词）与 `mark_valuable`（标记高价值）事件真实持久化至 `frontend/data/beachhead_sources.json` 与 `feedbacks.json`，且下一轮 `BeachheadSubscriptionService` 巡检自动纳入新增源并剔除已屏蔽 SKU/词。

### AC-FD015-002：闲鱼 Stage A `1080×1080` 今日实盘首图/净化上架包与 Stage B 闲管家 `open.goofish.pro` OpenAPI 双模连接器
- **WHEN** 系统构建闲鱼获客上架包或处理闲管家 OpenAPI 同步与订单回调时，**THE SYSTEM SHALL**：
  1. 为 `1A` 与 `1B` 生成尺寸精确为 `1080×1080` 的今日日期戳实盘证据首图 SVG，并对上架标题、正文与自动发货卡密执行 `sanitize_idlefish_copy` 违禁导流词净化（零残留 `微信号`、`加V`、`VX` 或裸露第三方违规引流词）；
  2. 在 `GoofishOpenApiClient` 中按 `md5(f"{app_key},{body_md5},{timestamp},{app_secret}")` 标准签名对接 `open.goofish.pro`，支持商品创建发布（`/api/open/product/create` & `publish`）、每日真实抓获案例热更新（`/api/open/product/edit`）及订单付款 3 秒自动发货（`/api/open/order/ship`），同时自动按幂等订单号将成交净额记入 `RevenueLedgerService`。

### AC-FD015-003：小红书未开店零限流冷启动/千帆预置客户端 + L1 真机 5 秒唤起套卡 + L2 本机住宅 IP CDP 草稿投递脚本
- **WHEN** 系统生成小红书种草与商品套件时，**THE SYSTEM SHALL**：
  1. 在未配置千帆密钥时输出「未开店官方粉丝群/置顶评论」合规转化钩子，在配置千帆密钥时支持通过 `XiaohongshuArkClient`（`ark.xiaohongshu.com/ark/open_api/v3/common_controller`）校验 `750~1242px` 图片规范并创建 `¥9.9 / 包年` 双规格 SPU；
  2. 生成 L1 真机 5 秒唤起发布包（含 6 张嵌入当期真实异动数据的 `1080×1440` `3:4` 套卡 SVG/HTML、`≤20字` 标题及 100% 通过 `ANTI_BAN_GUARD` 零违禁词校验的种草正文与标签）；
  3. 生成 L2 `xhs_creator_cdp_drafter.py` 本机辅助草稿脚本，代码 100% 通过 `ast.parse` 语法校验，且内置云服务器环境变量拒绝熔断、`127.0.0.1:9222` CDP 连接及每日最多 2 篇（间隔 `≥4h`）硬频控逻辑。

### AC-FD015-004：双模前端全渠道自动化中枢（Canvas PNG 直出）、云端 `repository_dispatch` 联动与第 12 维硬审计门禁
- **WHEN** 用户在在线或纯静态 GitHub Pages 移动端（`375x812`）进入投产工坊 `#studio-omnichannel-panel` 或运行 `cli audit --strict` 时，**THE SYSTEM SHALL**：
  1. 完整呈现「📘 飞书交互 & 在线活文档」「🐟 闲鱼双模上架 & 1:1首图」「📕 小红书 L1唤起 & L2草稿脚本」三合一工作台，支持浏览器 `<canvas>` 一键导出 `1080×1080` 闲鱼首图 `.png` 与 `1080×1440` 小红书首图 `.png`、一键下载 Cloudflare Worker JS 与 L2 CDP Python 脚本，且 `375px` 竖屏零横向溢出；
  2. 在 `.github/workflows/feishu_beachhead_patrol.yml` 支持 `repository_dispatch: types: [feishu_interactive_action]` 云端闭环处理并自动刷新 `omnichannel_packages.json`；
  3. 升级 `MonetizationReadinessAuditor` 至 **12 项硬门禁**（新增 `CHK_OMNICHANNEL_AUTOMATION`）：核验 `omnichannel_packages.json`、`beachhead_sources.json`、闲鱼/小红书双端零违禁导流词、Worker 网关契约及 L2 CDP 脚本 AST 编译，任何违规或注入违禁词立即以 `returncode == 1` 阻断交付。
