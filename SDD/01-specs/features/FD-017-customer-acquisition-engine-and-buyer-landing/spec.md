# FD-017 规格说明书：目标用户人群鱼塘雷达、SEO 搜索截流矩阵、信号驱动 1v1 狙击破冰与外部买方免登诊断着陆页（buyer.html）

## 1. 业务背景与获客核心痛点
系统已具备完善的情报生产、飞书活文档原地热更新与闲鱼/小红书上架交付能力，但在冷启动获客环节面临三大商业瓶颈：
1. **搜索词严重错位（供给侧技术词 vs 需求侧痛点词）**：目标买单人（跨境精品卖家运营主管、医疗器械/高校科研仪器省市代理商老板）从不搜索“飞书多维表格监控”，而是搜索 `卖家精灵/Keepa独立站补盲`、`亚马逊防误降30天参考价`、`Anker/绿联独立站拆解`、`千里马/剑鱼标讯平替`、`医疗器械废标二次重招`。单一泛化标题无法覆盖长尾高购买意图搜索词。
2. **缺少专供外部买方点开即体验的免登录交互式诱饵着陆页（Lead-Magnet Landing Page）**：主看板 `index.html` 是面向卖家自身的内部作战后台（含生存现金流账本、Agent 1/2/3 等内部术语），直接发给准客户会造成认知混乱与信任流失；亟需一个完全站在买方视角、零内部术语、点开 5 秒即可自测品牌/省份真数据并免费下载前 3 条样表的外部获客转化页 `frontend/buyer.html`。
3. **缺少高密度垂直鱼塘（知无不言 / 医械圈）干货引流弹药与公开信号反查 1v1 靶向狙击工具**：冷启动首周不能只靠被动等客，必须结合当期刚抓获的真实断货/废标情报，输出零硬广防删帖的垂直社区复盘神帖，以及针对同品类竞争品牌/近期活跃投标商的布尔找人检索式与 1v1 带实证破冰信。

## 2. 验收标准（EARS 规范）

### AC-FD017-001：目标人群鱼塘画像、一品五挂 SEO 搜索截流矩阵与社区/1v1 获客弹药引擎
- **WHEN** 系统调用 `CustomerAcquisitionService.build_and_export()`、`GET /api/acquisition/kit` 或 `python3 -m backend.cli acquisition generate` 时，**THE SYSTEM SHALL**：
  1. 为 `cross_border_ecom`（1B 跨境精品卖家）与 `med_gov_tender`（1A 医疗器械/高校政采代理商）分别输出结构化目标买单人群分层画像（职位决策权、流血痛点、付费锚点、高浓度驻扎鱼塘与错位搜索词对照）；
  2. 为每个切口自动生成 **不少于 5 套** 差异化高意图搜索截流商品卡（覆盖竞品软件补盲/平替词、标杆品牌拆解词、核心止损痛点词、细分人群词、定制盯盘词），每套标题 `<= 30` 字且 100% 通过闲鱼/小红书零违禁导流词校验；
  3. 基于当期真实抓获的一手异动样本，自动生成零硬广防删帖的**垂直社区实盘干货复盘长帖**（如知无不言 `wearesellers.com`、医械同行圈、V2EX 出海）、**靶向准客户定位布尔检索指令（Boolean Search Dorks）+ 1v1 带实证狙击破冰信**，以及 **7 天每日 30 分钟冷启动获客 SOP 与转化漏斗测算**，并持久化导出至 `frontend/data/acquisition_kit.json`。

### AC-FD017-002：外部买方专属免登录交互诊断与试阅转化着陆页（`frontend/buyer.html`）
- **WHEN** 外部准客户在手机或桌面浏览器打开纯静态 `frontend/buyer.html`（支持 `?wedge=cross_border_ecom|med_gov_tender&q=<关键词>&utm_source=<渠道>`）时，**THE SYSTEM SHALL**：
  1. **零内部后台术语泄露**：页面不得暴露 `生存现金流记分牌`、`Agent 1/2`、`L0_CANDIDATE`、`FALSIFIED` 等卖家内部后台词汇，完全以专业情报服务商视角呈现；
  2. **交互式免费自测诱饵（Interactive Lead Magnet）**：允许买方切换「🌎 跨境竞品 18 维断货与清尾货雷达」与「🏥 医疗设备/高校仪器招采锁标雷达」，输入品牌/品类/省市关键词即时过滤真实情报样本，支持一键免费下载带 UTF-8 BOM 的**前 3 条真实字段 Excel/CSV 体验样表**，并对剩余高优 P0 实时异动呈现解锁引导遮罩；
  3. **交互式 ROI 止损/抢标算账器与带 UTM 追踪的一键开通口令**：提供可视化价值回报测算（对比 `¥9.9` 7 天试阅 / `¥499~¥699` 包年订阅），允许买方输入想盯的 3~5 个竞品站或省份科室词，一键生成并复制内嵌 `utm_source` 渠道归因码的专属试阅开通口令（可直接发至闲鱼/小红书粉丝群激活），且在 `375x812` 手机竖屏下零横向溢出（`scrollWidth <= 375`）。

### AC-FD017-003：主看板商业投产工坊「获客增长引擎控制台」双模集成与巡检联动刷新
- **WHEN** 用户在在线或纯静态 GitHub Pages 主看板进入商业投产工坊选择场景 1（`opp_0f180db43a15`）时，**THE SYSTEM SHALL**：
  1. 呈现 `#studio-acquisition-panel`（「获客台、🎯 目标人群鱼塘雷达 × 搜索截流矩阵 × 买方免登着陆页控制台」），并与上方 `1A / 1B` 切口切换实时同步；
  2. 支持按渠道（`闲鱼`、`小红书群`、`知无不言/社区`、`1v1靶向私信`）一键生成并复制带 `utm_source` 归因参数的外部买方免登诊断页链接（`.../buyer.html?wedge=...&utm_source=...`）或直接新标签打开预览；
  3. 支持分 Tab 预览与一键复制：目标买单人群鱼塘地图、5 套 SEO 搜索截流商品卡、垂直社区干货神帖、1v1 靶向布尔找人指令与破冰信、7 天冷启动日历；且 `beachhead patrol` / `omnichannel generate` 运行时自动联动刷新 `acquisition_kit.json`，`frontend/sw.js` 升级至 `v17` 并缓存 `./buyer.html`、`./css/buyer.css`、`./js/buyer.js`、`./data/acquisition_kit.json`。

### AC-FD017-004：第 13 维红蓝对抗严苛审计（`CHK_CUSTOMER_ACQUISITION`）正负向门禁
- **WHEN** 执行 `python3 -B -m backend.cli audit --strict` 时，**THE SYSTEM SHALL**：
  1. 执行全部 **13** 项端到端闭环审计（新增第 13 项 `CHK_CUSTOMER_ACQUISITION`）：强校验 `frontend/data/acquisition_kit.json` 双切口画像、每个切口 `>= 5` 套差异化 SEO 搜索截流商品卡且零违禁导流词、社区干货帖引用真实抓获案例、1v1 靶向布尔检索指令齐备，以及 `frontend/buyer.html` 物理存在、挂载 `./js/buyer.js` 且零卖家内部后台敏感词泄露；
  2. 在红蓝对抗负向测试中（如向 `buyer.html` 注入内部后台词 `"生存现金流记分牌"` 或删减 SEO 截流矩阵至不足 5 套），`audit --strict` 必须以 `returncode == 1` 失败并精确报告 `[CHK_CUSTOMER_ACQUISITION]`。
