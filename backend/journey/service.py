from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import re
from typing import TYPE_CHECKING, Any
import uuid

from backend.models import (
    EndToEndUserJourney,
    FeedbackCreateRequest,
    FeedbackUpdateRequest,
    MarketplaceOpportunity,
    MonetizationOpportunity,
    MonetizationTrack,
    OpportunityFeedbackEntry,
    UserJourneyStage,
)

if TYPE_CHECKING:
    from backend.database import Database

BEIJING_TZ = timezone(timedelta(hours=8))

FEISHU_BITABLE_STANDARD_FIELDS: list[dict[str, str]] = [
    {"field_name": "异动标题", "field_type": "多行文本 (Text)", "purpose": "监控捕获的竞品变价/招标/舆情核心标题"},
    {"field_name": "优先级别", "field_type": "单选 (SingleSelect: P0高优 / P1常规)", "purpose": "触发飞书机器人即时高亮提醒"},
    {"field_name": "结构化商业摘要", "field_type": "多行文本 (Text)", "purpose": "AI 提炼的预算、变动幅度与切入动作"},
    {"field_name": "原始出处链接", "field_type": "超链接 (URL)", "purpose": "一键跳转核验一手信源"},
    {"field_name": "去重主键", "field_type": "多行文本 (Text · record_key)", "purpose": "SHA1 幂等防重键，杜绝重复刷屏推送"},
    {"field_name": "捕获时间", "field_type": "日期时间 (DateTime)", "purpose": "精确到分钟的北京时间巡检戳"},
    {
        "field_name": "客户反馈标记",
        "field_type": "单选 (SingleSelect: 👍高价值 / ⚠️误报噪音 / 💡申请加源)",
        "purpose": "订阅客户一键回传信噪比反馈以驱动过滤规则迭代",
    },
]


def _now_bj_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def is_user_journey_complete(uj: EndToEndUserJourney | None) -> bool:
    """Checks whether an EndToEndUserJourney satisfies all 7 lifecycle dimensions and stages."""
    if uj is None:
        return False
    required_texts = (
        uj.account_and_registration,
        uj.kyc_and_certification,
        uj.workspace_and_asset_provisioning,
        uj.payment_and_settlement,
        uj.delivery_and_acceptance_journey,
        uj.feedback_collection_mechanism,
        uj.iteration_and_expansion_loop,
    )
    if any(len((t or "").strip()) < 16 for t in required_texts):
        return False
    if len(uj.stages) != 7:
        return False
    expected_nos = [1, 2, 3, 4, 5, 6, 7]
    if [s.phase_no for s in uj.stages] != expected_nos:
        return False
    for st in uj.stages:
        if not st.phase_title.strip() or not st.actions or not st.blocker_and_fallback.strip() or not st.completion_check.strip():
            return False
    return True


def _detect_ecosystem_profile(
    track: MonetizationTrack,
    title: str,
    platforms: list[str],
) -> dict[str, Any]:
    blob = f"{title} {' '.join(platforms)}".lower()

    # 1. Feishu / Notion Automated Monitoring & Bitable Subscription
    is_minigame = bool(re.search(r"小游戏|taptap|itch\.io", blob))
    if re.search(r"飞书|feishu|lark|多维表格|notion", blob) or (track == MonetizationTrack.MICRO_SAAS and not is_minigame):
        return {
            "account": (
                "1) 注册飞书账号并免费创建「飞书企业/团队组织空间」（100人内免费，注意个人散客版无法使用开放平台自建应用 OpenAPI）；"
                "2) 登录飞书开放平台 (open.feishu.cn) 创建企业自建应用获取 App ID / App Secret，并在订阅交付群添加「自定义机器人 Webhook」；"
                "3) 若兼顾海外/Notion 用户，在 notion.so/my-integrations 创建 Internal Integration 获取 NOTION_TOKEN。"
            ),
            "kyc": (
                "【无需营业执照即可开张】飞书内部自建应用申请多维表格读写权限（bitable:app）支持团队管理员免审一键自批（5分钟生效）；"
                "仅当计划上架「飞书应用商店」公开发行时才需企业营业执照认证（审核3-5工作日）。"
                "零门槛冷启动绕行：无需上架应用商店，直接通过「多维表格外部只读共享视图 + 付费客户专属飞书群/企微群机器人卡片推送」当天即可合规交付。"
            ),
            "workspace": (
                "在飞书新建多维表格并按 7 字段标准 Schema 初始化（异动标题 / 优先级别 / 结构化商业摘要 / 原始出处链接 / 去重主键 record_key / 捕获时间 / 客户反馈标记）；"
                "点击多维表格右上角「... → 添加文档应用」授权你的飞书自建应用「可编辑」权限，从浏览器地址栏复制 app_token 与 table_id 填入 .env，执行 `python3 pipeline_runner.py --sync-feishu-bitable --push-webhook` 即可 24h 自动查重写入并推群。"
            ),
            "payment": (
                "【收款配置】国内个人免执照首选「知识星球 / 小报童付费专栏」或「闲鱼鱼小铺担保交易 + 自动发试阅群口令」或「微信小微收款码」；出海客户配「LemonSqueezy / Gumroad（仅需身份证/护照，免注册海外公司）」。"
                "【如何收款】¥9.9 体验 7 天试阅样刊引流 → 第 5 天发送拦截价值周报促成 ¥299-¥499/年 正式订阅锁权限。"
                "【到账时间与费率】闲鱼买家确认收货后 T+0 即时到账支付宝（服务费 0.6%，未手动确认 7 天系统自动放款）；知识星球/小报童提现 T+3~T+7 工作日到账（平台抽佣 5%-20%）；LemonSqueezy 海外订阅双周结算（Net-14）。"
            ),
            "delivery": (
                "先用投产工坊真机交付台针对目标客户细分行业实时抓出 4 条高信噪比异动样刊免费破冰 → 客户支付 ¥9.9 进入飞书体验群核验「每日准点增量更新 + 零重复刷屏」 → 验收满意后升级年费，拉入正式飞书多维表格协作者名单并绑定专属高优提醒。"
            ),
            "feedback": (
                "在飞书推送卡片底部与多维表格专门设置「客户反馈标记（👍高价值 / ⚠️误报噪音 / 💡申请加源）」单选交互列；"
                "每周五自动汇总客户标记的误报噪音率（目标 <10%）与新增竞品/招标源诉求，录入工坊「客户反馈与优化迭代台」。"
            ),
            "iteration": (
                "1) 降噪提留存：将客户标记「⚠️误报噪音」的词根即时同步至脚本停用词表，年费到期前 7 天自动推送《本年累计为您捕获 X 条关键异动》战报促成 70%+ 续订；"
                "2) 高客单扩品：对多次提交「💡申请加源」的 B 端团队提供 ¥1,980-¥4,980/年 企业私有源独占多维表格定制版（Upsell），并将高频新源反哺 Agent 2 拓品。"
            ),
            "reg_actions": [
                "注册飞书并免费创建团队组织空间（解锁 OpenAPI 权限）",
                "在 open.feishu.cn 创建自建应用拿到 App ID / App Secret 及群机器人 Webhook",
                "按需在 notion.so/my-integrations 创建 Notion Token",
            ],
            "kyc_blocker": "若想上架飞书应用商店缺企业执照 → 直接采用「外部公开只读多维表格视图 + 付费专属群 Webhook」个人免执照模式即刻开售",
            "ws_actions": [
                "新建飞书多维表格，建好 7 个标准字段列（含 record_key 与客户反馈标记列）",
                "在多维表格右上角「添加文档应用」授权自建应用可编辑，提取 app_token 与 table_id",
                "运行 pipeline_runner.py --sync-feishu-bitable 验证首条异动自动入表与群卡片提醒",
            ],
            "pay_actions": [
                "开通闲鱼个人卖家自动发口令 或 知识星球/小报童年度订阅收款页",
                "配置 ¥9.9（7天试阅引流档）与 ¥299/年（正式多维表格订阅档）双阶商品链接",
                "确认结算账期（闲鱼 T+0 秒到支付宝 / 星球 T+3~7 提现）",
            ],
        }

    # 2. Mini-games / TapTap / WeChat Mini-game warning vs itch.io bypass
    if is_minigame:
        return {
            "account": (
                "1) 海外零门槛首发：注册 itch.io 创作者账号与 GitHub Pages 试玩托管号；"
                "2) 国内流量验证：注册 TapTap 开发者中心（篝火测试）、微信公众平台小游戏个人开发者号与抖音开放平台开发者号。"
            ),
            "kyc": (
                "【关键资质红线】itch.io 仅需个人邮箱 + 在线填写 W-8BEN 税务声明（10分钟生效，免版号免软著）；"
                "国内微信/抖音小游戏若开启「激励视频广告流量主（IAA）」仅需个人身份证实名（部分平台要求计算机软件著作权登记证书，软著代办或网申约 30-45 天，但严禁个人无版号开通充值内购 IAP！）。"
                "零门槛冷启动绕行：前 48 小时先上 itch.io WebGL 买断/打赏 + TapTap 免版号试玩收集留存，验证次留 >25% 后再对胜出单品申办软著接入国内激励视频广告。"
            ),
            "workspace": (
                "搭建 HTML5/WebGL 单包自动构建管线（包体控制在 <4MB 秒开），内置埋点统计（首局完局率、激励广告触发点、关卡流失漏斗）与 itch.io butler CLI 一键发版脚本。"
            ),
            "payment": (
                "【收款配置】海外 itch.io 绑定 PayPal 或 Stripe（支持选 Direct to You 即时到账或 Payout 提现）；国内微信/抖音小游戏绑定个人实名银行卡开通「流量主激励视频广告分成」。"
                "【如何收款】海外按 WebGL 扩展关卡包 $2.99-$4.99 下载或玩家打赏收款；国内按玩家观看复活/双倍奖励 15-30s 激励视频广告 eCPM 分成收款。"
                "【到账时间与费率】itch.io Direct PayPal 模式 T+0 即时到账（平台分成可自定义 0%-10%）；微信小游戏流量主广告金按半月/月度出账，次月 15 日前打入个人银行卡（Net-15~Net-30）。"
            ),
            "delivery": (
                "48h 内产出可在线秒玩 WebGL 试玩链接发布至 itch.io / Reddit / TapTap 试玩区 → 以首日 200 名真实玩家完局率与次留数据作为赛马晋级验收线。"
            ),
            "feedback": (
                "在游戏结算页嵌入 1 键「卡关槽点 / 最想加的新道具」轻量反馈弹窗，并每日抓取 itch.io / TapTap 评论区词频与关卡跳出率。"
            ),
            "iteration": (
                "砍掉完局率 <35% 的平庸原型；对高留存玩法按玩家高频反馈 24h 热更新关卡难度曲线与新词条，并将验证成功的模板换皮裂变出系列矩阵。"
            ),
            "reg_actions": [
                "注册 itch.io Seller 账号（海外免版号即时上架）与 TapTap/微信小游戏个人号",
                "在 itch.io 后台在线签署非美居民 W-8BEN 税务表避免 30% 预扣税",
            ],
            "kyc_blocker": "国内微信小游戏缺软著或禁开内购 → 先走 itch.io WebGL 直接变现 + 国内仅走纯免费广告变现(IAA)，跑出爆款再补软著",
            "ws_actions": [
                "配置 WebGL 一键打包脚本与关卡完局率/流失点轻量埋点",
                "创建游戏商店封面、GIF 实机爽点动图与试玩落地页",
            ],
            "pay_actions": [
                "itch.io 绑定 PayPal 开启 Direct-to-You 即时收款",
                "国内端达标后在流量主后台绑定个人一类储蓄卡接收月结广告分成",
            ],
        }

    # 3. GitHub Open-Source Bounties (Algora / Polar.sh) & Upwork / Fiverr Dev Delivery
    if track == MonetizationTrack.AUTO_DEV:
        return {
            "account": (
                "1) 准备拥有干净开源提交记录的 GitHub 开发者主账号，通过 GitHub OAuth 一键登录绑定 Algora.io 与 Polar.sh 悬赏猎人后台；"
                "2) 按单外包补充注册 Fiverr Seller / Upwork Freelancer 账号（国内补充闲鱼技术服务店 / 程序员客栈）。"
            ),
            "kyc": (
                "【个人实名即可，无需企业资质】Algora / Polar.sh 提现通过 Stripe Express 通道，需使用身份证或护照完成在线人脸 KYC，并电子勾选签署非美税务居民 `W-8BEN` 表（免除 30% 预扣税，全程 10 分钟，1-2 工作日激活）；"
                "Upwork 需视频/证件实名核验与 W-8BEN 登记。"
                "零门槛冷启动绕行：Stripe Express 审核期间可先认领并提交 PR（赏金锁定在平台余额），或同步接国内闲鱼/社群按单脚本任务即时收款。"
            ),
            "workspace": (
                "本地与云端配置 Docker / Python / Node 多版本干净测试沙箱与工坊真机交付台，确保每个悬赏 Issue 都能先生成隔离的 Fail-to-Pass 回归单测与最小 Diff 补丁包。"
            ),
            "payment": (
                "【收款配置】Algora 后台绑定 Stripe Express（支持直接结算为人民币打入国内银联一类储蓄卡，或转入 Wise / Payoneer 多币种账户）；部分 Web3/开源仓库支持绑定 EVM/Solana 钱包收 USDC；国内技术单走闲鱼担保。"
                "【如何收款】Issue 评论区发 `/attempt #编号` 锁定 → 提交 PR 并在正文写 `Fixes #编号` / `/claim #编号` → 维护者点击 Merge PR 自动触发托管赏金放款。"
                "【到账时间与费率】Algora + Stripe Express 在 PR 合并确认后 **3-7 个工作日直达银行卡（猎人侧 0 平台抽佣，仅约 1%-2% 结汇汇损）**；Upwork 里程碑验收后 **T+5~10 天（抽佣 10%）**；Fiverr 完工后 **T+14 天（抽佣 20%）**；闲鱼确认收货 **T+0 秒到**。"
            ),
            "delivery": (
                "从工坊高可抢度（无人指派、低竞争）悬赏线索切入 → 先跑出复现单测证明已定位根因并礼貌认领 → 24h 内提交零无关格式噪音、CI 全绿的 PR 完成合并验收。"
            ),
            "feedback": (
                "每次 PR Review 后结构化记录 Maintainer 的架构/风格修改意见、CI 失败原因及耗时偏差至工坊「客户反馈与优化迭代台」。"
            ),
            "iteration": (
                "将高频仓库的编码规范与测试夹具沉淀为专属复现模板提升合入胜率至 60%+；对合作愉快的开源商业化团队主动提议转入 $1,000-$2,500/月 长期连接器/回归测试维护合约。"
            ),
            "reg_actions": [
                "使用 GitHub 主号 OAuth 授权登录 Algora.io / Polar.sh 猎人控制台",
                "按需开通 Fiverr Gig 或闲鱼自动化脚本/测试技术服务商品页",
            ],
            "kyc_blocker": "若无护照或境外卡 → Stripe Express 支持中国大陆身份证 + 国内银联一类储蓄卡直连人民币入账（切勿使用信用卡或二类限额卡）",
            "ws_actions": [
                "准备隔离容器环境与工坊 bounty_kit 单测骨架生成器",
                "配置 git commit 签名与最小 Diff 静态检查钩子",
            ],
            "pay_actions": [
                "完成 Stripe Express 实名绑定国内一类储蓄卡并在线提交 W-8BEN 免税表",
                "核对目标悬赏单带有官方托管机器人（algora-pbc / polar）资金锁定评论后再动手",
            ],
        }

    # 4. Xiaohongshu + Xianyu / Gumroad / itch.io Social Content & Digital Assets
    if track == MonetizationTrack.SOCIAL_MATRIX:
        has_overseas = bool(re.search(r"gumroad|itch\.io|pinterest|cults3d", blob))
        return {
            "account": (
                "1) 国内主阵地：注册小红书账号（升级免费个人专业号）+ 开通闲鱼「鱼小铺」（支付宝一键授权登录）；"
                + (
                    "2) 海外数字资产阵地：注册 Gumroad / itch.io / Cults3D 创作者店铺与 Pinterest Business 号。"
                    if has_overseas
                    else "2) 私域沉淀与复购阵地：开通小报童专栏 / 面包多作品页 / 飞书公开模板库。"
                )
            ),
            "kyc": (
                "【个人身份证实名即可冷启动】闲鱼个人卖家仅需支付宝实名认证（0 保证金，即时生效）；"
                "小红书千帆个人店需身份证人脸实名（部分虚拟类目需 ¥1,000 可退保证金或限制纯网盘链接）；小红书「蒲公英」接品牌商单需实名且粉丝 >= 1,000。"
                "零门槛冷启动绕行：未满 1,000 粉或不想交店铺押金前，先用「闲鱼 0 押金上架 + 面包多/小报童自动发卡 + 小红书干货套图置顶评论合规指路同名店铺」当天跑通首单自动秒发！"
            ),
            "workspace": (
                "使用工坊真机交付台批量生成 6 页 3:4 高清杂志视觉套卡 HTML，将可复制 SOP / 多维表格模板 / 数字模型打包上传至飞书公开副本或网盘，并在闲鱼/面包多/Gumroad 配置拍下自动发送提取链接与口令。"
            ),
            "payment": (
                "【收款配置】国内配「闲鱼支付宝担保交易 + 自动发货机器人（阿奇索/闲鱼官方自动发货）」或「面包多 / 小报童微信支付代收」；品牌商单走「小红书蒲公英官方托管」；海外走「Gumroad / itch.io 绑定 PayPal」。"
                "【如何收款】C 端买家看到 3:4 干货套卡后搜店铺拍下 ¥19.9-¥99 数字包，系统 24h 自动发口令无需人工值守；B 端品牌方在蒲公英下单托管商单费。"
                "【到账时间与费率】闲鱼买家点确认收货 **T+0 秒到支付宝（仅 0.6% 基础服务费，虚拟单未点确认系统自动按规则放款）**；面包多/小红书店 **T+7 提现**；蒲公英商单发布验收后 **次月结算（Net-30，平台服务费 10%）**；Gumroad 每周五 **T+7 结算**。"
            ),
            "delivery": (
                "日更经过工坊零违禁词质检的 6 页 3:4 视觉干货套卡 → 精准搜索流量进店静默下单 → 自动发货卡片立即吐出永久模板链接与上手视频 → 买家打开即用完成交付。"
            ),
            "feedback": (
                "在交付的 SOP 模板首页顶部置顶「🎁 填 30 秒使用反馈领下期更新包」表单，同时追踪单篇笔记「收藏/点赞比（目标 >1.5）」与闲鱼买家追评/售后提问。"
            ),
            "iteration": (
                "把买家售后问得最多的操作卡点补入模板 V2 避坑页消除差评；按粉丝投票最高的新痛点扩充为 ¥99-¥299 年度会员更新合集，达千粉后挂蒲公英承接 ¥800-¥2,500/单 AI 工具品牌种草商单。"
            ),
            "reg_actions": [
                "注册小红书升级个人专业号，并用实名支付宝开通闲鱼卖家自动发货页",
                "开通面包多 / 小报童" + (" / Gumroad & itch.io" if has_overseas else "") + " 数字作品自动发卡后台",
            ],
            "kyc_blocker": "小红书未满千粉开不了蒲公英或千帆虚拟类目受限 → 先走闲鱼0押金自动发货 + 面包多/小报童收款，粉丝破千后再开蒲公英接品牌商单",
            "ws_actions": [
                "用工坊生成首批 3 组 6 页 3:4 高清视觉套卡与可复制飞书/Notion 交付母版",
                "配置拍下自动回复提取链接与防外传水印说明，实测拍 1 单验证 5 秒自动到货",
            ],
            "pay_actions": [
                "绑定闲鱼实名支付宝（T+0 到账）与小报童/面包多微信提现账户（T+7）",
                "设置 ¥19.9 引流单品与 ¥99 全套进阶包两档阶梯价格",
            ],
        }

    # 5. Website / UI / Security / SEO Diagnosis & Patch Delivery
    if track == MonetizationTrack.PROBLEM_DIAGNOSIS:
        return {
            "account": (
                "1) 国内获客与担保店：开通闲鱼技术服务铺 + V2EX / 独立开发者 / 跨境 Shopify 卖家社群专业号；"
                "2) 海外高客单接单台：注册 Fiverr Seller（发布 Website SEO / Security Header / UI Audit Gig）与 Upwork 账号。"
            ),
            "kyc": (
                "【个人实名即可，无需企业安全测评资质】闲鱼与 Fiverr 仅需个人身份证/护照实名核验（即时至 1 工作日生效）。"
                "合规红线说明：本服务仅针对客户自有公开网页执行非侵入式 HTTP 响应头、Lighthouse、Schema.org 与 UI 无障碍只读诊断并交付代码补丁，无需网安渗透资质，且严禁执行任何扫描攻击指令。"
            ),
            "workspace": (
                "就绪工坊 `site_audit_patch` 真机体检引擎（或云端 `execute_delivery.yml` 无跨域 DeepSeek 交付工作流），准备好「免费 2 页痛点截图钩子模板」与「Before/After 修复前后跑分验收单」。"
            ),
            "payment": (
                "【收款配置】国内走「闲鱼担保交易」或「微信小微商业收款码（先款/50%定金+50%验收尾款）」；出海客户走「Fiverr Gig 托管」或「Stripe Payment Link / PayPal Invoice」。"
                "【如何收款】先免费发 2 项实测缺失证据（如缺 JSON-LD 星级富卡片与 HSTS 头）建立信任 → 客户拍下 ¥399 / $69 标准修复包 → 交付填好客户真实域名的 Nginx/Cloudflare/HTML/CSS 补丁并复测跑分达标后确认收款。"
                "【到账时间与费率】微信直收 **T+0 即时到账**；闲鱼买家确认验收后 **T+0 秒到支付宝（0.6% 服务费）**；PayPal **即时到余额（提现 3-5 工作日，手续费约 4.4%）**；Fiverr 订单完成后 **T+14 天清算（抽佣 20%）**。"
            ),
            "delivery": (
                "输入目标客户网址 30 秒生成专属体检与部分打码补丁预览 → 客户下单 → 发送完整可粘贴代码补丁包 + 3 分钟部署指引 → 客户粘贴上线后重跑体检分数由红转绿即刻完成客观验收。"
            ),
            "feedback": (
                "交付 7 天后主动回访采集 2 项硬反馈：① 客户粘贴补丁时在哪一步遇到 CMS/CDN 配置阻碍；② Google Search Console 富卡片收录与页面加载耗时改善幅度。"
            ),
            "iteration": (
                "把 Shopify / WordPress / Cloudflare / Next.js 四大高频栈的粘贴步骤做成图文傻瓜卡压缩交付耗时至 10 分钟内；向已验收老客户推销 ¥1,500/月 每周自动性能/证书/死链回归守护订阅。"
            ),
            "reg_actions": [
                "开通闲鱼个人技术服务页与 Fiverr Audit Gig 服务商品卡",
                "准备跨境卖家 / IndieHackers / V2EX 案例展示主页",
            ],
            "kyc_blocker": "客户担心服务器权限安全不愿给后台账号 → 明确承诺「零后台密码接触」，仅交付纯文本 Nginx/Cloudflare/HTML 补丁由客户自行粘贴并公开 URL 复测验收",
            "ws_actions": [
                "验证本地工坊与 GitHub Actions execute_delivery.yml 云端无跨域体检输出",
                "建立 Shopify / WordPress / Nginx / Cloudflare 标准补丁验证清单",
            ],
            "pay_actions": [
                "国内绑定闲鱼担保/微信收款码（T+0 到账），海外绑定 PayPal / Fiverr（T+14）",
                "配置 ¥0 前置摘要钩子 → ¥399 单次整站补丁包 → ¥1,500/月 守护包三级报价链接",
            ],
        }

    # 6. Video Generation (TikTok Cross-border B2B / Novel Drama CPS / 3D Industrial Video)
    if track == MonetizationTrack.VIDEO_GEN:
        is_novel_cps = bool(re.search(r"小说|推文|番茄|短剧|漫剧", blob))
        return {
            "account": (
                (
                    "1) 官方一级推文分销授权：注册「番茄达人中心」或「右豹 / 推文果」小程序账号；"
                    "2) 发布矩阵号：注册抖音、快手、微信视频号与 YouTube Shorts 创作者账号。"
                )
                if is_novel_cps
                else (
                    "1) B2B 接单与样片展示号：开通闲鱼跨境短视频代做店、Fiverr UGC/Product Video Gig 及外贸卖家社群号；"
                    "2) 自营带货测款号：按需注册 TikTok 创作者号 / YouTube Shorts 频道。"
                )
            ),
            "kyc": (
                (
                    "【0 粉丝个人实名即刻准入】番茄达人中心与右豹仅需身份证实名 + 填写抖音/视频号主页链接报备，0 粉丝即可申请专属小说别名口令（10 分钟自动审核通过，严禁未申请口令盲发导致 0 佣金！）。"
                )
                if is_novel_cps
                else (
                    "【B2B 代制作 0 门槛；自营挂车有粉丝门槛】做跨境/外贸卖家短视频素材包外包仅需闲鱼/Fiverr 个人实名（0 粉丝即可接单收现钱）；"
                    "若自营 TikTok Shop 达人号挂小黄车则需目标国站点满 1,000-5,000 粉或绑定卖家店铺渠道号。"
                    "零门槛冷启动绕行：前两周专注给 TikTok/独立站/阿里国际站卖家提供「¥199/3条 多语种前 3 秒强钩子测款成片」B2B 定制服务立即回现！"
                )
            ),
            "workspace": (
                "在本地或云端安装 FFmpeg 命令行环境，结合工坊 `video_kit` 生成的 4 镜头前 3 秒黄金钩子双语分镜表、SRT 时间轴字幕与 `1080x1920` H.264 批量合成指令，建立带水印预览片与无水印交付片双目录。"
            ),
            "payment": (
                (
                    "【收款配置】在番茄达人中心 / 右豹后台绑定个人实名支付宝或一类银行卡。"
                    "【如何收款】观众在评论区看到专属书名口令后去番茄/知乎 App 搜索阅读或开通会员，官方后台按有效拉新/充值单数（约 ¥8-¥15/单）自动归因计佣。"
                    "【到账时间与费率】平台数据审核出账为 **T+2 ~ T+3 工作日**，账户满 ¥10-¥100 即可每周提现至支付宝/银行卡（一级机构 0 扣量，提现代扣个税/通道费约 1%-6%）。"
                )
                if is_novel_cps
                else (
                    "【收款配置】国内跨境卖家客户走「闲鱼担保交易」或「微信对公/个人收款（50%定金+成片去水印尾款）」；海外卖家走 Fiverr / PayPal。"
                    "【如何收款】先基于卖家公开商品图试做 1 条 15s 带水印前 3 秒钩子样片破冰 → 卖家拍下 ¥199-¥999 素材包 → 交付 1080P 无水印多语种成片与字幕工程验收放款。"
                    "【到账时间与费率】闲鱼/微信尾款确认后 **T+0 即时到账（闲鱼 0.6% 服务费）**；Fiverr 完工后 **T+14 天到账（抽佣 20%）**。"
                )
            ),
            "delivery": (
                "输入单品卖点或短剧冲突主题 → 工坊直出前 3 秒钩子分镜与 SRT 字幕 → FFmpeg 10 分钟批量压制 3 版不同开头 A/B 成片 → 人工 60 秒抽检音画同步与字幕错字后交付/发布。"
            ),
            "feedback": (
                "每次交付/发布 48h 后回收核心完播指标：① 前 3 秒留存率（及格线 >=35%）；② 完播率与商品点击 CTR / 口令搜索转化率；③ 卖家或评论区对配音语速、画面质感的反馈。"
            ),
            "iteration": (
                "立即淘汰前 3 秒划走率 >70% 的慢热开头，把实测高 CTR 的视觉冲突钩子沉淀为行业爆款母版；将单次 ¥199 测款卖家转化为 ¥999-¥2,500/月 周更包月素材客户。"
            ),
            "reg_actions": [
                "注册闲鱼/Fiverr 跨境短视频定制主页" + (" 或 番茄达人中心/右豹一级推文后台" if is_novel_cps else ""),
                "报备分发账号或上架 3 条 9:16 竖屏高清行业样片集",
            ],
            "kyc_blocker": "自营 TikTok 缺千粉开不了挂车 → 直接切入 B2B 卖铲子给跨境铺货卖家按套收 ¥199-¥999 素材制作费，或走 0 粉可申请的小说推文口令拉新",
            "ws_actions": [
                "配置 FFmpeg 1080x1920 竖屏烧录流水线与多语种 TTS 配音参数",
                "建立「带水印试看样片 → 结清尾款自动发无水印原片」标准交付夹",
            ],
            "pay_actions": [
                "绑定实名支付宝/银行卡（闲鱼定制单 T+0 秒到 / 推文平台 T+3 周结提现）",
                "上线 ¥199（3条测款体验档）与 ¥999/月（每周5条多语种包月档）定价卡",
            ],
        }

    # 7. QA Revenue Share / Affiliate Reviews (PartnerStack / Zhihu Goodies / Baidu)
    return {
        "account": (
            "1) 海外高佣 SaaS 联盟阵地：注册 PartnerStack.com / Impact.com 联盟客（Partner）账号，并部署 Astro/GitHub Pages 静态对比评测站 + Quora / Medium / Reddit 账号；"
            "2) 国内高意图导购阵地：注册知乎创作者账号、百家号及百度知道合伙人账号。"
        ),
        "kyc": (
            "【分级准入与零门槛绕行】PartnerStack 注册仅需个人邮箱，但申请具体 SaaS 品牌推广计划（Program）时需提交你的评测站点 URL 供品牌方人工或自动审核（约 1-3 工作日）；"
            "国内知乎开通「好物推荐」插入京东/淘宝带货商品卡需实名认证且**创作者等级达到 Lv4（盐值 >=500）**。"
            "零门槛冷启动绕行：知乎未满 Lv4 前，先接品牌方/代理商「¥299/5篇 客观参数横评与 GEO 选购导购代写商单」即时收现钱，同时在 PartnerStack 申请免站审友好型 SaaS 计划并用优质横评快速把知乎养上 Lv4！"
        ),
        "workspace": (
            "基于工坊 `qa_review` 引擎初始化「1 分钟懒人选购决策树 + A/B/C 三档客观参数实测横评矩阵」母版库，建立各联盟专属 UTM / Affiliate 追踪短链映射表与零 AI 八股套话质检清单。"
        ),
        "payment": (
            "【收款配置】海外 PartnerStack 后台绑定 PayPal 或 Stripe（支持提现至 Payoneer/国内卡）；国内知乎好物绑定京东联盟/淘宝联盟及实名银行卡；B2B 横评代写走闲鱼担保或微信收款。"
            "【如何收款】B2B 品牌代写验收后即时结款；C 端高意向买家通过搜索阅读你的「XX 替代品 / 价格参数横评」点击专属追踪链接下单订阅 SaaS 或购买硬件，系统自动按 20%-40% 循环分佣或 CPS 记账。"
            "【到账时间与费率】B2B 代写商单 **T+0 即时到账**；PartnerStack 每月 13 日核算上月锁定佣金开放提现（**Net-30 月结**，满 $5-$25 可提，PayPal 无额外平台抽成）；知乎好物/京挑客在买家确认收货后**次月 20-25 日结算（Net-30，代扣合规税费）**。"
        ),
        "delivery": (
            "锁定成交前最后一步高商业意图词（如 `X vs Y`、`X 平替`、`3000元人体工学椅参数横评`）→ 工坊产出含决策树与客观优缺点对比表长文 → 人工核对真实参数与追踪短链有效性后发布/交付。"
        ),
        "feedback": (
            "每周追踪 3 项核心反馈：① 搜索自然排名与单篇阅读点击转化率（CTR / EPC）；② 评论区读者指出的固件/价格变动或「求测某新型号」留言；③ B2B 品牌客户对转化归因的复盘反馈。"
        ),
        "iteration": (
            "根据评论区读者真实追问季度更新价格与新型号行（保持常青长尾排名前 3 持续躺赚循环佣金）；将跑出高转化率的单篇问答横向复制为垂直品类导购站，承接品牌方 ¥2,400/月 搜索占位包月服务。"
        ),
        "reg_actions": [
            "注册 PartnerStack / Impact 联盟账号及知乎/百家号创作者后台",
            "准备干净的静态评测专题页用于通过 SaaS 品牌联盟计划入驻审核",
        ],
        "kyc_blocker": "知乎新号未满 Lv4 挂不了好物商品卡 → 先承接品牌方 ¥299/5篇 参数横评代写单即时回款 + 布局海外 PartnerStack 联盟链接，边赚钱边升 Lv4",
        "ws_actions": [
            "搭建 1 分钟选购决策树 + 三档参数横评表标准 Markdown/HTML 母版",
            "建立 Affiliate 追踪短链台账，发稿前逐条点击验证 Cookie 归因正常",
        ],
        "pay_actions": [
            "PartnerStack 绑定 PayPal / Stripe（每月13日 Net-30 提现），代写单走闲鱼（T+0）",
            "京东/淘宝联盟完成实名银行卡与税务信息绑定接收次月 20 日 CPS 佣金",
        ],
    }


def build_end_to_end_user_journey(
    *,
    track: MonetizationTrack,
    title: str,
    target_platforms: list[str] | None = None,
    human_checkpoint: str = "",
    acceptance_and_settlement: str = "",
    raw_llm_journey: dict[str, Any] | EndToEndUserJourney | None = None,
) -> EndToEndUserJourney:
    """
    Constructs or enriches a complete 7-stage EndToEndUserJourney covering:
    1) Account registration & workspace setup
    2) KYC / extra certification & zero-license cold-start bypass
    3) Deliverable workspace/asset provisioning (e.g. Feishu Bitable schema & sync)
    4) Payment channel configuration, trigger & exact T+N payout timing
    5) Acquisition, trial hook, delivery & objective acceptance
    6) Post-delivery customer feedback collection mechanism
    7) Feedback-driven product optimization, retention & upsell loop
    """
    platforms = list(target_platforms or [])
    prof = _detect_ecosystem_profile(track, title, platforms)

    raw_dict: dict[str, Any] = {}
    if isinstance(raw_llm_journey, EndToEndUserJourney):
        if is_user_journey_complete(raw_llm_journey):
            return raw_llm_journey
        raw_dict = raw_llm_journey.model_dump()
    elif isinstance(raw_llm_journey, dict):
        raw_dict = raw_llm_journey

    def _pick_text(key: str, default_val: str) -> str:
        candidate = str(raw_dict.get(key) or "").strip()
        return candidate if len(candidate) >= 24 else default_val

    account_txt = _pick_text("account_and_registration", prof["account"])
    kyc_txt = _pick_text("kyc_and_certification", prof["kyc"])
    workspace_txt = _pick_text("workspace_and_asset_provisioning", prof["workspace"])
    payment_txt = _pick_text("payment_and_settlement", prof["payment"])
    delivery_default = prof["delivery"]
    if acceptance_and_settlement and acceptance_and_settlement not in delivery_default:
        delivery_default = f"{delivery_default}（验收对齐：{acceptance_and_settlement}）"
    delivery_txt = _pick_text("delivery_and_acceptance_journey", delivery_default)
    feedback_txt = _pick_text("feedback_collection_mechanism", prof["feedback"])
    iteration_txt = _pick_text("iteration_and_expansion_loop", prof["iteration"])

    cp_note = human_checkpoint.strip() or "交付前 2 分钟人工终审关键输出与收款链接"

    stages = [
        UserJourneyStage(
            phase_no=1,
            phase_code="P1_ACCOUNT_SETUP",
            phase_title="账号注册与基础空间开通",
            actor="超级个体运营者 × 目标平台",
            actions=prof["reg_actions"],
            blocker_and_fallback="避免用未绑手机的临时小号操作核心收款或 OpenAPI，主业务空间与测试环境分离以防误触限流。",
            completion_check="核心平台账号与开发者/创作者空间已激活，拿到所需入口或 API 凭证。",
        ),
        UserJourneyStage(
            phase_no=2,
            phase_code="P2_KYC_CERTIFICATION",
            phase_title="资质认证核验与零门槛冷启动绕行",
            actor="运营者 × 平台审核中心",
            actions=[
                "核查实名认证、创作者等级、保证金或海外税务表（如 W-8BEN）要求并一次性提交",
                "若触及企业执照/高粉门槛，立即启用下方预置的个人零门槛冷启动替代通道先跑首单",
            ],
            blocker_and_fallback=prof["kyc_blocker"],
            completion_check="正式权限已获批，或已跑通零执照/零粉丝个人合规替代交付路径。",
        ),
        UserJourneyStage(
            phase_no=3,
            phase_code="P3_WORKSPACE_PROVISION",
            phase_title="交付载体初始化建置（建表/店铺/流水线）",
            actor="运营者 × 投产工坊脚本",
            actions=prof["ws_actions"],
            blocker_and_fallback="严禁手工逐单临时拼凑载体；先用工坊模板完成首次端到端自测，确认自动化写入与权限隔离无误。",
            completion_check="业务交付载体（如飞书多维表格/自动发卡商品页/单测沙箱）已建好并跑通 1 次自测。",
        ),
        UserJourneyStage(
            phase_no=4,
            phase_code="P4_PAYMENT_SETTLEMENT",
            phase_title="收款渠道绑定、触发机制与 T+N 账期对齐",
            actor="运营者 × 支付/担保托管平台",
            actions=prof["pay_actions"],
            blocker_and_fallback="未锁单/未托管前绝不交付全量无水印源码或正式表格编辑权限；长账期（Net-30）赛道搭配闲鱼 T+0 引流款保障现金流。",
            completion_check="收款码/担保链接/联盟提现账户已绑定并明确具体到账周期（T+0 / T+7 / Net-30）。",
        ),
        UserJourneyStage(
            phase_no=5,
            phase_code="P5_ACQUISITION_DELIVERY",
            phase_title="买单线索破冰、真机交付与客户验收",
            actor="运营者 × 目标买方客户",
            actions=[
                "从工坊精筛买单线索切入，发送前置真机验证样稿与三档阶梯报价破冰",
                f"执行唯一人工终审卡点（{cp_note}），按验收标准完成交付并触发收款入账",
            ],
            blocker_and_fallback="若买方犹豫不决，提供低门槛体验档（如 ¥9.9 试阅 / 免费前2项诊断证据）消除首次信任摩擦。",
            completion_check="首单客户完成验收确认，回款流水已记入工坊实盘生存账本。",
        ),
        UserJourneyStage(
            phase_no=6,
            phase_code="P6_FEEDBACK_COLLECTION",
            phase_title="售中售后客户 Feedback 采集与风险预警",
            actor="买方客户 × 运营者",
            actions=[
                "在交付产物底部或交付后 48h-7d 触达客户收集真实使用评价（有用/误报噪音/新增需求/上手卡点）",
                "将客户原话与问题分类录入工坊「客户反馈与优化迭代台」",
            ],
            blocker_and_fallback="若出现误报、部署受阻或退订苗头，24h 内响应修正并补发优化结果，避免演化为公开差评。",
            completion_check="每单/每周至少沉淀 1 条结构化客户反馈记录与信噪比/满意度指标。",
        ),
        UserJourneyStage(
            phase_no=7,
            phase_code="P7_OPTIMIZATION_EXPANSION",
            phase_title="产品改进优化、续费留存与高客单扩品飞轮",
            actor="运营者 × Agent 2 进化飞轮",
            actions=[
                "按反馈派生的 Action Item 优化过滤规则、Prompt 或交付 SOP，并在工坊标记「已落地」",
                "向高粘性老客户推进包年续费或高客单企业定制档（Upsell），并将反馈同步云端反哺 Agent 2",
            ],
            blocker_and_fallback="对连续收到负面反馈且改进后仍成本倒挂的切口及时止损，把精力集中到好评复购赢家专案。",
            completion_check="改进项已落地生效，形成「交付→反馈→优化→复购/扩品」正向复利闭环。",
        ),
    ]

    return EndToEndUserJourney(
        account_and_registration=account_txt,
        kyc_and_certification=kyc_txt,
        workspace_and_asset_provisioning=workspace_txt,
        payment_and_settlement=payment_txt,
        delivery_and_acceptance_journey=delivery_txt,
        feedback_collection_mechanism=feedback_txt,
        iteration_and_expansion_loop=iteration_txt,
        stages=stages,
    )


def ensure_opportunity_user_journey(
    opp: MonetizationOpportunity | MarketplaceOpportunity,
) -> EndToEndUserJourney:
    """Idempotently ensures an opportunity carries a complete 7-stage EndToEndUserJourney."""
    if is_user_journey_complete(opp.user_journey):
        assert opp.user_journey is not None
        return opp.user_journey
    uj = build_end_to_end_user_journey(
        track=opp.track,
        title=opp.title,
        target_platforms=opp.target_platforms,
        human_checkpoint=opp.human_checkpoint,
        acceptance_and_settlement=opp.acceptance_and_settlement,
        raw_llm_journey=opp.user_journey,
    )
    opp.user_journey = uj
    return uj


def render_user_journey_playbook_markdown(item: MarketplaceOpportunity) -> str:
    """Renders the standalone 7-stage End-to-End Commercial User Journey & Feishu/Payment SOP playbook for Studio .zip packages."""
    uj = ensure_opportunity_user_journey(item)
    platforms = " / ".join(item.target_platforms) or item.track_name
    blob = f"{item.title} {platforms}".lower()
    is_feishu_or_monitor = item.track == MonetizationTrack.MICRO_SAAS or bool(
        re.search(r"飞书|feishu|lark|多维表格|notion", blob)
    )

    stages_md = []
    for st in uj.stages:
        acts = "\n".join(f"  - [ ] {a}" for a in st.actions)
        stages_md.append(
            f"### 阶段 {st.phase_no}：{st.phase_title}（`{st.phase_code}`）\n"
            f"- **参与角色**：{st.actor}\n"
            f"- **标准执行动作清单**：\n{acts}\n"
            f"- **准入/卡点绕行预案（Fallback）**：{st.blocker_and_fallback}\n"
            f"- **阶段就绪判据**：✅ {st.completion_check}\n"
        )

    feishu_block = ""
    if is_feishu_or_monitor:
        schema_rows = "\n".join(
            f"| `{f['field_name']}` | {f['field_type']} | {f['purpose']} |" for f in FEISHU_BITABLE_STANDARD_FIELDS
        )
        feishu_block = (
            "\n---\n\n"
            "## 二、飞书多维表格（Feishu Bitable）建表 Schema 与 24h 自动更新实战配置\n\n"
            "### 2.1 多维表格标准 7 列结构（请按以下列名精确建列，脚本将自动写入与查重更新）\n"
            "| 字段列名 (精确匹配) | 飞书多维表字段类型 | 业务作用 |\n"
            "|---|---|---|\n"
            f"{schema_rows}\n\n"
            "### 2.2 三步打通飞书自建应用自动建记录与增量更新\n"
            "1. **开通权限**：登录 `https://open.feishu.cn/app` 创建企业自建应用 → 在「权限管理」搜索并开通 `bitable:app`（查看、评论、编辑和管理多维表格） → 创建版本并免审发布；\n"
            "2. **文档授权**：打开你新建的飞书多维表格 → 点击右上角 `...` → **添加文档应用** → 搜索你的自建应用并授予 **可编辑** 权限；从浏览器 URL `https://xxx.feishu.cn/base/<APP_TOKEN>?table=<TABLE_ID>` 提取两个 ID；\n"
            "3. **一键自动同步**：在 `.env` 中填入 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`FEISHU_BITABLE_APP_TOKEN`、`FEISHU_BITABLE_TABLE_ID`，执行：\n"
            "```bash\n"
            "python3 pipeline_runner.py --live --sync-feishu-bitable --push-webhook\n"
            "```\n"
        )

    return (
        f"# 《{item.title}》七阶端到端商业用户旅程与收款/反馈全闭环手册\n\n"
        f"- **专案指纹**：`{item.fingerprint}` ｜ **所属赛道**：{item.track_name}\n"
        f"- **目标平台生态**：{platforms}\n\n"
        "---\n\n"
        "## 一、端到端七大核心维度速览（开干前必读）\n\n"
        f"1. **账号注册与空间开通**：{uj.account_and_registration}\n"
        f"2. **资质认证与冷启动绕行**：{uj.kyc_and_certification}\n"
        f"3. **交付载体初始化建置**：{uj.workspace_and_asset_provisioning}\n"
        f"4. **收款配置、触发与到账时间（T+N）**：{uj.payment_and_settlement}\n"
        f"5. **获客破冰与防扯皮验收**：{uj.delivery_and_acceptance_journey}\n"
        f"6. **售中售后客户 Feedback 回收**：{uj.feedback_collection_mechanism}\n"
        f"7. **产品改进优化与续费扩品**：{uj.iteration_and_expansion_loop}\n"
        f"{feishu_block}\n"
        "---\n\n"
        "## 三、分阶段端到端执行与准备度核对清单（7 Stages）\n\n"
        + "\n".join(stages_md)
        + "\n---\n\n"
        "## 四、售后客户 Feedback 回收话术模板与迭代回传命令\n\n"
        "```text\n"
        "【交付后 48h / 每周五轻量回访卡】\n"
        "你好！本次交付/本周推送运行还顺手吗？可直接回个数字帮我为你调优：\n"
        "[1] 很精准实用  [2] 有个别噪音/部署小卡点（请附上我将24h内修正）  [3] 想增加新的监控源/扩展定制需求\n"
        "```\n\n"
        "收到客户反馈后，可在看板「投产工坊 → 客户反馈与产品优化迭代台」录入，或通过 CLI 一键沉淀反哺次日 Agent 2：\n"
        "```bash\n"
        f'python3 -m backend.cli feedback record --fingerprint {item.fingerprint} --type feature_request \\\n'
        '  --source "首批付费订阅客户" --content "希望增加招投标附件预算金额提取" --action "在提取Prompt中新增预算字段正则与LLM兜底"\n'
        "```\n"
    )


class FeedbackOptimizationService:
    """Manages post-delivery customer feedback collection, optimization action tracking, and Agent 2 evolution memory."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def record_feedback(self, req: FeedbackCreateRequest) -> OpportunityFeedbackEntry:
        fp = req.fingerprint.strip()
        item = self.db.get_marketplace_item(fp)
        if item is None:
            raise KeyError(f"未在机会市场中找到专案 {fp}")

        now_str = _now_bj_str()
        digest = hashlib.sha1(f"{fp}:{req.content}:{uuid.uuid4().hex[:8]}".encode("utf-8")).hexdigest()[:10]
        action_txt = (req.action_item or "").strip()
        if not action_txt:
            default_actions = {
                "positive": "提炼该客户认可的核心卖点写入破冰话术，并在到期前推进续费或扩品推荐",
                "bug_or_noise": "将该误报/卡点样本加入过滤规则与交付前自检断言，修正后向客户补发验证",
                "feature_request": "评估将该扩展诉求封装为高客单定制档增值模块，同步反哺 Agent 2 方案进化",
                "churn_risk": "24h 内一对一响应排障并补充使用指引，必要时调整切口降低交付摩擦",
            }
            action_txt = default_actions.get(req.feedback_type, default_actions["feature_request"])

        entry = OpportunityFeedbackEntry(
            feedback_id=f"fbk_{digest}",
            fingerprint=item.fingerprint,
            opportunity_title=item.title,
            track=item.track,
            customer_source=(req.customer_source or "实盘交付买方").strip(),
            feedback_type=req.feedback_type,
            content=req.content.strip(),
            action_item=action_txt,
            status="open",
            created_at=now_str,
            resolved_at="",
        )
        self.db.save_feedback_entry(entry)
        return entry

    def update_feedback(self, feedback_id: str, req: FeedbackUpdateRequest) -> OpportunityFeedbackEntry:
        existing = self.db.get_feedback_entry(feedback_id.strip())
        if existing is None:
            raise KeyError(f"未找到客户反馈记录 {feedback_id}")

        if req.action_item is not None and req.action_item.strip():
            existing.action_item = req.action_item.strip()
        if req.status is not None:
            existing.status = req.status
            existing.resolved_at = _now_bj_str() if req.status == "applied" else ""

        self.db.save_feedback_entry(existing)
        return existing

    def list_feedbacks(
        self,
        *,
        fingerprint: str = "",
        status: str = "",
        limit: int = 100,
    ) -> list[OpportunityFeedbackEntry]:
        return self.db.list_feedback_entries(fingerprint=fingerprint, status=status, limit=limit)

    def import_feedbacks_payload(self, raw_items: list[dict[str, Any]]) -> tuple[int, int]:
        existing_ids = {f.feedback_id for f in self.db.list_feedback_entries(limit=1000)}
        imported = 0
        skipped = 0
        now_str = _now_bj_str()

        for raw in raw_items:
            if not isinstance(raw, dict):
                skipped += 1
                continue
            fp = str(raw.get("fingerprint") or "").strip()
            content = str(raw.get("content") or "").strip()
            if not fp or not content:
                skipped += 1
                continue
            item = self.db.get_marketplace_item(fp)
            if item is None:
                skipped += 1
                continue
            fid = str(raw.get("feedback_id") or "").strip()
            if fid and fid in existing_ids:
                # Allow status upgrade open -> applied on idempotent re-import
                prev = self.db.get_feedback_entry(fid)
                if prev and raw.get("status") == "applied" and prev.status != "applied":
                    prev.status = "applied"
                    prev.resolved_at = str(raw.get("resolved_at") or now_str)
                    if raw.get("action_item"):
                        prev.action_item = str(raw["action_item"]).strip()
                    self.db.save_feedback_entry(prev)
                    imported += 1
                else:
                    skipped += 1
                continue

            ftype = str(raw.get("feedback_type") or "feature_request").strip()
            if ftype not in {"positive", "bug_or_noise", "feature_request", "churn_risk"}:
                ftype = "feature_request"
            fstatus = str(raw.get("status") or "open").strip()
            if fstatus not in {"open", "applied"}:
                fstatus = "open"

            new_id = fid or f"fbk_imp_{hashlib.sha1(f'{fp}:{content}'.encode('utf-8')).hexdigest()[:10]}"
            if new_id in existing_ids:
                skipped += 1
                continue

            entry = OpportunityFeedbackEntry(
                feedback_id=new_id,
                fingerprint=fp,
                opportunity_title=str(raw.get("opportunity_title") or item.title),
                track=item.track,
                customer_source=str(raw.get("customer_source") or "静态端云同步").strip(),
                feedback_type=ftype,  # type: ignore[arg-type]
                content=content,
                action_item=str(raw.get("action_item") or "结合客户反馈迭代交付规则与SOP").strip(),
                status=fstatus,  # type: ignore[arg-type]
                created_at=str(raw.get("created_at") or now_str),
                resolved_at=str(raw.get("resolved_at") or (now_str if fstatus == "applied" else "")),
            )
            self.db.save_feedback_entry(entry)
            existing_ids.add(new_id)
            imported += 1

        return imported, skipped

    def get_agent2_feedback_memory(self, limit: int = 12) -> list[dict[str, Any]]:
        entries = self.db.list_feedback_entries(limit=limit)
        return [
            {
                "fingerprint": e.fingerprint,
                "opportunity_title": e.opportunity_title,
                "track": e.track.value,
                "feedback_type": e.feedback_type,
                "customer_feedback": e.content,
                "optimization_action": e.action_item,
                "status": e.status,
            }
            for e in entries
        ]
