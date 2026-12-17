from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.parse import quote_plus

from backend.beachhead.service import BEACHHEAD_FINGERPRINT, BeachheadSubscriptionService
from backend.config import STATIC_DATA_DIR
from backend.models import (
    BeachheadWedgeSnapshot,
    BuyerPersonaSegment,
    BuyerPreviewReport,
    BuyerPreviewWedge,
    ColdStartDayPlan,
    CommunityAuthorityPost,
    CustomerAcquisitionReport,
    SearchInterceptSkuCard,
    SignalOutboundSniperPack,
    WedgeAcquisitionPlaybook,
)
from backend.omnichannel.idlefish_suite import sanitize_idlefish_copy

BEIJING_TZ = timezone(timedelta(hours=8))
DEFAULT_PUBLIC_SITE_BASE = "https://my-ai-test.github.io/AI-opportunity"


def _now_bj_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def _make_clean_sku_card(
    sku_id: str,
    sku_angle: str,
    target_keywords: list[str],
    raw_title: str,
    raw_body: str,
    why_it_converts: str,
) -> SearchInterceptSkuCard:
    clean_t, _ = sanitize_idlefish_copy(raw_title)
    clean_b, _ = sanitize_idlefish_copy(raw_body)
    return SearchInterceptSkuCard(
        sku_id=sku_id,
        sku_angle=sku_angle,
        target_search_keywords=target_keywords,
        sanitized_title=clean_t[:30],
        sanitized_body=clean_b,
        why_it_converts=why_it_converts,
    )


def _build_cross_border_playbook(
    snap: BeachheadWedgeSnapshot,
    landing_base: str,
    now_str: str,
) -> WedgeAcquisitionPlaybook:
    today_tag = datetime.now(BEIJING_TZ).strftime("%m月%d日")
    recs = snap.records
    r0 = recs[0] if len(recs) > 0 else None
    r1 = recs[1] if len(recs) > 1 else r0
    r2 = recs[2] if len(recs) > 2 else r0

    ex0 = f"《{r0.title}》（{r0.buyer_or_brand} · {r0.stock_detail}）" if r0 else "标杆品牌主力 SKU 断货样本"
    ex1 = f"《{r1.title}》（{r1.buyer_or_brand} · {r1.stock_detail}）" if r1 else "单色清尾货鉴别样本"
    ex2 = f"《{r2.title}》（暗标：{r2.merchandising_tags[:28]}）" if r2 else "后台泄露促销暗标样本"

    urls = {
        "idlefish": f"{landing_base}/buyer.html?wedge=cross_border_ecom&utm_source=idlefish",
        "xiaohongshu": f"{landing_base}/buyer.html?wedge=cross_border_ecom&utm_source=xhs",
        "community": f"{landing_base}/buyer.html?wedge=cross_border_ecom&utm_source=wearesellers",
        "outbound_dm": f"{landing_base}/buyer.html?wedge=cross_border_ecom&utm_source=sniper_dm",
    }

    personas = [
        BuyerPersonaSegment(
            segment_id="ecom_a1_ops_lead",
            priority_badge="P0 最快首单 · 3分钟拍板",
            role_title="年销 $1M-$20M 亚马逊+独立站精品卖家 · 运营总监 / 小团队老板",
            company_scale_and_region="3-25人精品团队；高密度集中于深圳坂田/宝安/华南城、广州白云、杭州滨江、厦门、宁波",
            bleeding_pain_trigger=(
                "1) 死对头（Anker/绿联/EcoFlow/Jackery）爆款断货48h浑然不知，错失Amazon PAT定向抢位黄金窗（少抢10单少赚$3,000+）；"
                "2) 对手单色清尾货挂4折，运营误判跟降主销色，直接击穿自家亚马逊30天最低参考价(Was Price)，导致30天报不了Prime秒杀！"
            ),
            wrong_tech_keyword="飞书多维表格自动化监控订阅 / AI Agent 爬虫",
            real_buyer_search_keywords=[
                "卖家精灵独立站",
                "Keepa平替",
                "竞品断货监控",
                "亚马逊30天最低参考价",
                "Shopify竞品库存查询",
                "Anker绿联独立站拆解",
            ],
            fishpond_channels=[
                "知无不言跨境电商社区 (wearesellers.com) 运营干货榜",
                "闲鱼『卖家精灵 / Keepa / 竞品监控』工具搜索框",
                "小红书『Anker独立站拆解 / 亚马逊Was Price』搜索流",
                "深圳坂田/杭州跨境精品卖家交流群",
            ],
            wtp_anchor_and_cycle="运营主管或老板本人 3 分钟直接拍板；¥9.9 试阅零阻力，¥499/年不到半天 PPC 广告损耗",
        ),
        BuyerPersonaSegment(
            segment_id="ecom_a2_dtc_media_buyer",
            priority_badge="P0 高频冲动单 · 见表即买",
            role_title="Shopify / DTC 出海独立站投手与选品开发主管",
            company_scale_and_region="1-12人 DTC 团队；深圳、广州、杭州、泉州、义乌",
            bleeding_pain_trigger=(
                "Keepa 和卖家精灵只能看亚马逊站内，完全看不到对手 Shopify 独立站的变体级库存、Bundle 组合折扣与后台泄露营销暗标（如 HOT / School30），"
                "人工每天刷 30 个竞品站耗时 2 小时还经常漏掉新品首发。"
            ),
            wrong_tech_keyword="微SaaS行业情报推送系统",
            real_buyer_search_keywords=[
                "Shopify选品工具",
                "独立站竞品分析",
                "DTC品牌拆解",
                "Shopify后台标签",
                "出海独立站监控",
            ],
            fishpond_channels=[
                "小红书『Shopify独立站选品 / DTC出海』标签页",
                "V2EX / 即刻『出海创业』主题圈",
                "雨果网 / 创蓝论坛独立站板块",
            ],
            wtp_anchor_and_cycle="看到现成扒好的 18 列标杆品牌后台暗标 Excel 样表立即付费 ¥9.9 解锁",
        ),
        BuyerPersonaSegment(
            segment_id="ecom_a3_solo_seller",
            priority_badge="P1 闲鱼冲量基本盘",
            role_title="跨境铺货转精品的 1-3 人创业团队 / 超级个体卖家",
            company_scale_and_region="1-3人；全国分布，重度依赖闲鱼采购运营工具与数据表",
            bleeding_pain_trigger="买不起海外 $99/月 的 Prisync / Visualping 企业监控 SaaS，急需低门槛现成中文飞书/Excel 竞品表。",
            wrong_tech_keyword="企业级竞争情报SaaS",
            real_buyer_search_keywords=[
                "亚马逊选品表格",
                "跨境竞品价格监控",
                "Helium10卖家精灵平替",
                "Shopify数据采集",
            ],
            fishpond_channels=[
                "闲鱼搜索长尾流量池",
                "小红书跨境新手工具笔记",
                "知无不言新手运营问答区 / 跨境选品工具交流群",
            ],
            wtp_anchor_and_cycle="最适合贡献闲鱼前 30 单『想要』与成交好评权重，快速拉起店铺自然曝光",
        ),
    ]

    seo_matrix = [
        _make_clean_sku_card(
            "ecom_sku_01_keepa_gap",
            "① 工具补盲截流词（吃『卖家精灵 / Keepa』高付费意图搜索客）",
            ["卖家精灵", "Keepa", "Shopify库存监控", "独立站竞品监控"],
            "卖家精灵Keepa补盲 Shopify独立站竞品变体库存暗标监控",
            (
                f"【{today_tag}实盘在线更新】Keepa和卖家精灵只能看亚马逊，看不了对手Shopify独立站变体库存与隐藏促销标？这套18维雷达专补这个盲区！\n"
                "1. 每4小时按美东/美西黄金时区自动巡检竞品独立站，精确到每个颜色尺码变体有货比（0/3全断货 vs 1/3清尾货）；\n"
                f"2. 今日真实抓获样本：{ex0}、{ex2}；\n"
                "3. 拍下 ¥9.9 闲鱼聊天窗3秒自动发【18列最新在线实战看板 + 定制盯盘5个你指定的竞品站7天】，跑通满意再转包年（¥499/年）。"
            ),
            "搜『卖家精灵/Keepa』的人 100% 已有买数据工具预算，指出『独立站盲区』痛点转化率极高",
        ),
        _make_clean_sku_card(
            "ecom_sku_02_was_price_shield",
            "② 止损痛点截流词（吃『亚马逊参考价被击穿 / 竞品调价』焦虑客）",
            ["亚马逊参考价", "Was Price", "竞品降价监控", "清尾货鉴别"],
            "亚马逊防误降30天参考价 竞品断货与单色清尾货自动鉴别雷达",
            (
                f"【{today_tag}实盘刚抓获】很多运营看到对手挂4折低价就盲目跟降，结果击穿自家亚马逊30天最低参考价(Was Price)，整整30天报不了Prime秒杀！\n"
                f"1. 本系统自动穿透变体级库存（如今日实测抓获：{ex1}），一眼识破对手到底是主力色真降价还是最后1个冷门色清尾货；\n"
                "2. 同时捕捉对手爆款全线断货窗口，附赠英文Amazon PAT截流广告词建议；\n"
                "3. 拍下 ¥9.9 闲鱼聊天窗3秒自动发【18列跨境总监级在线表 + 7天自选5个竞品盯盘】。"
            ),
            "直击亚马逊精品运营最痛的『30天参考价报废』事故，1次止损就值回10年订阅费",
        ),
        _make_clean_sku_card(
            "ecom_sku_03_benchmark_brands",
            "③ 标杆大牌拆解词（吃『Anker / 绿联 / EcoFlow / Jackery』对标客）",
            ["Anker独立站", "绿联Ugreen", "EcoFlow正浩", "Jackery出海拆解"],
            "Anker绿联EcoFlow倍思独立站18维价格断货暗标实时追踪表",
            (
                f"【{today_tag}今日数据已更】做3C快充、便携储能、智能硬件出海必看的头部大牌实时动向表！\n"
                f"1. 实时追踪 Jackery / EcoFlow / Ugreen绿联 / Baseus倍思 等出海标杆站新品上架、Bundle组合定价与后台泄露暗标；\n"
                f"2. 今日最新捕获：{ex0}；\n"
                "3. 18列完整数值列（含内部SKU编码、现价原价折扣率、后台营销标签、生命周期），支持一键导出Excel透视分析；\n"
                "4. 拍下 ¥9.9 闲鱼聊天窗秒发完整在线活文档试阅7天（支持追加5个你的细分竞品站）。"
            ),
            "头部出海品牌名自带极高自然搜索热度，同行中小卖家极度渴望抄标杆作业",
        ),
        _make_clean_sku_card(
            "ecom_sku_04_dtc_tags_bundle",
            "④ 独立站投手选品词（吃『Shopify选品 / DTC营销暗标』投手客）",
            ["Shopify选品", "DTC独立站", "竞品Bundle拆解", "出海选品表"],
            "跨境DTC独立站选品 竞品新品首发Bundle隐藏促销标每4h监控",
            (
                f"【{today_tag}每4小时自动巡检】专为跑 Meta / Google Shopping 的 Shopify 独立站选品与投手团队打造！\n"
                f"1. 自动扒取对手独立站后台隐藏营销标签（如 HOT主推爆款标、季节折扣码、渠道专供标，今日实证：{ex2}）；\n"
                "2. 第一时间发现对手刚上架 1-7 天的新品首发测试款与高客单 Bundle 捆绑套组；\n"
                "3. 拍下 ¥9.9 闲鱼聊天窗3秒发【18列在线作战看板 + 绑定5个目标独立站盯盘7天】。"
            ),
            "精准切中独立站投手每天找爆款素材与对手隐藏折扣码的高频刚需",
        ),
        _make_clean_sku_card(
            "ecom_sku_05_custom_5sites",
            "⑤ 轻定制代盯服务词（吃『代监控竞品价格库存 / 飞书多维表』省心客）",
            ["竞品价格监控", "飞书多维表格模板", "跨境电商自动化", "代盯竞品"],
            "飞书多维表代盯5个跨境竞品独立站 断货改价每4小时自动推群",
            (
                f"【免部署免写代码 · {today_tag}即开即用】不用买几千块一年的海外监控软件，也不用自己折腾服务器爬虫！\n"
                "1. 你只需发5个对手独立站域名或核心单品，系统每4小时欧美高峰自动巡检状态差分（有真断货/改价才推群，零无效刷屏）；\n"
                "2. 支持在飞书群直接点击卡片【屏蔽无关款】或发指令自助加源，在线云文档同一链接永久自动热更新；\n"
                "3. 拍下 ¥9.9 闲鱼聊天窗3秒自动发在线样板与5个定制源接入指引（7天体验满意再转 ¥499/年）。"
            ),
            "突出『你发5个网址我全自动代盯推群』的零门槛省心体验，消除非技术买家顾虑",
        ),
    ]

    community_posts = [
        CommunityAuthorityPost(
            community_id="wearesellers_deep_post",
            community_name="知无不言跨境电商社区 (wearesellers.com) · 运营实操干货版",
            target_audience_density="全网最高浓度亚马逊+独立站精品运营鱼塘（目标买家浓度 >85%）",
            post_title="复盘今天扒到的几家出海大牌独立站变体库存数据：为什么对手挂 4 折低价你千万别盲目跟降？（附 18 维盯盘字段逻辑）",
            post_markdown=(
                "做亚马逊 + Shopify 双轨精品的同行，大促前最怕遇到两件事：\n"
                "一是死对头主力款突然断货了两天你没发现，白白错过把 SP 商品定位广告（PAT）顶上去吃溢流的机会；\n"
                "二是看到对手独立站或 Listing 突然挂出 4 折低价，运营一慌跟着下调自家主销色 Sale Price，结果**直接击穿自家亚马逊 30 天最低参考价（Was Price）**，接下来整整 30 天连 Prime 专享折扣和秒杀都提报不了。\n\n"
                "### 一、今天实盘跑出来的两个反差样本\n"
                f"1. **全线真断货抢位窗**：今天巡检抓到 {ex0} —— 这种全变体 0 库存的真空期，最正确的动作绝不是自己降价，而是立刻把核心大词与对方品牌替代词竞价上调 20%-25%，在标题/素材强调 `In-Stock Ships in 24h` 吃高毛利急单。\n"
                f"2. **单色清尾货诱敌陷阱**：对比另一条样本 {ex1} —— 表面折扣惊人，但穿透变体级有货比就会发现主力畅销色早已缺货，仅剩边缘变体在清仓尾货。如果只看页面最低价盲目跟降主销色，毛利和参考价双双报废。\n"
                f"3. **后台隐藏营销标签信号**：很多大牌独立站在推新品或清库存前，会在商品元数据里留下内部运营标签（比如今天抓到的 {ex2}），比前端页面横幅早好几天暴露真实意图。\n\n"
                "### 二、建议精品团队建立的 18 维每 4 小时差分盯盘表\n"
                "只看一个总价毫无意义，真正能指导运营动作的表格至少要拆出：\n"
                "- **基础定位层**：品牌、细分品类、内部泄露 SKU 编码、上架日期与生命周期阶段；\n"
                "- **库存与价格真伪层**：变体级有货比（区分 `0/N` 全断货 vs `1/N` 清尾货）、现价(USD)、划线原价、真实降幅%、跨期状态流转（首次断货 vs 持续缺货）；\n"
                "- **打法执行层**：后台营销暗标拆解、亚马逊参考价防守动作、英文 PPC 截流词、预估周边际抢单收益。\n\n"
                "至于巡检频率，国内早上跑 1 次对欧美市场滞后太严重，实测按 **每 4 小时 1 次（卡美东/美西零点改价与晚间购物断货高峰）+ 状态差分（没变化绝不弹窗刷屏）** 是信噪比最高的节奏。欢迎同行交流你们平时是怎么防对手清尾货误导调价的？"
            ),
            pinned_comment_hook=(
                f"很多同行私信问 18 列字段模板和今天抓到的标杆站实时样本怎么看，我把免登录在线自测页（可直接搜品牌并免费下载前 3 条带公式/字段的 Excel 样表）放在这了：{urls['community']}"
            ),
        ),
        CommunityAuthorityPost(
            community_id="v2ex_indie_global_post",
            community_name="即刻『出海创业圈』 / V2EX 跨境与独立开发节点",
            target_audience_density="高浓度 DTC 品牌主理人与技术型跨境卖家（目标买家浓度 ~65%）",
            post_title="给做 DTC 出海的朋友做了一个每 4 小时巡检竞品独立站变体库存、清尾货与后台泄露暗标的在线诊断页",
            post_markdown=(
                "身边几个做深圳 3C 储能和智能家居出海的朋友吐槽：Keepa 只能盯亚马逊，但现在头部品牌（Anker / EcoFlow / Jackery / 绿联 / 倍思）很多新品首发、Bundle 测试和清仓动作都先在独立站发生。\n\n"
                f"我把每 4 小时自动抓出来的 18 个经营维度（包括变体有货比、内部 SKU 编码、后台营销暗标和 PPC 截流词，比如今天刚抓到的 {ex0}）做成了一个免登录在线自测页，前 3 条完整 18 列 CSV 可以直接免费导出到 Excel 或飞书多维表体验：{urls['community']}"
            ),
            pinned_comment_hook=f"在线免登自测入口（支持填你想盯的 3-5 个对手独立站）：{urls['community']}",
        ),
    ]

    anchor_brand = (r0.buyer_or_brand.split()[0] if r0 and r0.buyer_or_brand else "Jackery")
    dork_q1 = f'site:linkedin.com/in ("Amazon" OR "跨境" OR "Shopify") ("便携储能" OR "充电" OR "跨境运营总监") Shenzhen'
    dork_q2 = f'site:wearesellers.com "{anchor_brand}" OR "竞品断货" OR "最低参考价"'
    dork_q3 = f'inurl:myshopify.com OR "Powered by Shopify" ("portable power" OR "GaN charger") "contact"'

    snipers = [
        SignalOutboundSniperPack(
            sniper_id="ecom_sniper_competitor_stockout",
            signal_trigger_summary=f"实时触发信号：{ex0}",
            target_prospect_profile=(
                f"与 {anchor_brand} 同赛道的第 4-30 名出海精品品牌（如便携储能/3C快充/智能配件领域的亚马逊运营负责人或独立站品牌主理人）"
            ),
            boolean_search_dorks=[
                {
                    "label": "Google 定向检索深圳/杭州同品类跨境运营总监 (LinkedIn)",
                    "query": dork_q1,
                    "search_url": f"https://www.google.com/search?q={quote_plus(dork_q1)}",
                },
                {
                    "label": "Google 检索知无不言近期讨论该品牌/参考价痛点的活跃卖家",
                    "query": dork_q2,
                    "search_url": f"https://www.google.com/search?q={quote_plus(dork_q2)}",
                },
                {
                    "label": "Google 批量发现同赛道中型 DTC Shopify 独立站官方联系入口",
                    "query": dork_q3,
                    "search_url": f"https://www.google.com/search?q={quote_plus(dork_q3)}",
                },
            ],
            sniper_subject=f"【实测预警】刚抓到你们同赛道对标款 {ex0[:28]} 断货/异动（附18列截流表）",
            sniper_dm_body=(
                f"你好！关注到你们在做出海同品类精品。我的每 4 小时独立站巡检管线今天刚抓到标杆竞品突发异动：\n"
                f"👉 {ex0}\n"
                f"👉 同时识破另一款清尾货假降价：{ex1}（切勿盲目跟降以免击穿亚马逊 30 天 Was Price）\n\n"
                f"我把包含【内部SKU编码、变体有货比、后台泄露暗标、英文PPC截流词】的前 3 条 18 列 Excel 样表放在免登录在线诊断页里，点开即可直接查看下载：\n"
                f"{urls['outbound_dm']}\n\n"
                "如果需要把你们最关注的 5 个直接死对头独立站加进每 4 小时飞书群实时盯盘，支持 ¥9.9 体验 7 天（跑通有真断货截流收益再按 ¥499/年续订）。"
            ),
        )
    ]

    calendar = _build_shared_7day_calendar(urls, is_ecom=True)
    funnel = {
        "daily_organic_impressions": "闲鱼5卡矩阵 + 小红书 + 知无不言干货帖：预计日均精准曝光 600 - 1,800 次（100% 跨境卖家人群）",
        "landing_magnet_ctr": "点击免登诊断页 buyer.html 或私信咨询率：6% - 12%（日均 35 - 120 人次自测/领样表）",
        "trial_9_9_conversion": "¥9.9 7天定制盯盘试阅成交率：8% - 15%（预计日均 2 - 6 单试阅，首周破 15 单）",
        "annual_499_upgrade": "第 5 天推送实盘抓获战报转 ¥499-¥1,280/年包年率：28% - 35%（首月可沉淀 12 - 25 个包年客户，月净利 ¥6,000 - ¥15,000+）",
    }

    return WedgeAcquisitionPlaybook(
        wedge_id="cross_border_ecom",
        wedge_title=snap.wedge_title,
        generated_at=now_str,
        buyer_landing_urls=urls,
        personas=personas,
        seo_sku_matrix=seo_matrix,
        community_posts=community_posts,
        outbound_snipers=snipers,
        seven_day_calendar=calendar,
        funnel_projection=funnel,
    )


def _build_med_tender_playbook(
    snap: BeachheadWedgeSnapshot,
    landing_base: str,
    now_str: str,
) -> WedgeAcquisitionPlaybook:
    today_tag = datetime.now(BEIJING_TZ).strftime("%m月%d日")
    recs = snap.records
    r0 = recs[0] if len(recs) > 0 else None
    r1 = recs[1] if len(recs) > 1 else r0

    ex0 = f"《{r0.title}》（{r0.buyer_or_brand} · {r0.region_or_price}）" if r0 else "三甲医院设备采购意向样本"
    ex1 = f"《{r1.title}》（{r1.buyer_or_brand} · {r1.signal_tag}）" if r1 else "医疗设备废标二次重招样本"

    urls = {
        "idlefish": f"{landing_base}/buyer.html?wedge=med_gov_tender&utm_source=idlefish",
        "xiaohongshu": f"{landing_base}/buyer.html?wedge=med_gov_tender&utm_source=xhs",
        "community": f"{landing_base}/buyer.html?wedge=med_gov_tender&utm_source=med_community",
        "outbound_dm": f"{landing_base}/buyer.html?wedge=med_gov_tender&utm_source=sniper_dm",
    }

    personas = [
        BuyerPersonaSegment(
            segment_id="med_b1_regional_dealer",
            priority_badge="P0 高客单高续费 · 续费率>78%",
            role_title="省市级公立医院医疗设备 / 检验耗材区域总代老板 & 销售总监",
            company_scale_and_region="3-15人医院跑单销售团队；各省会及三甲医院密集地级市",
            bleeding_pain_trigger=(
                "1) 等看到医院正式招标公告时，技术参数早被提前 30 天看到《政府采购意向公开》的同行锁死；"
                "2)『废标/流标二次重招』是最暴利的捡漏窗口，但千里马/剑鱼年费 ¥3,980-¥9,800 且混杂大量医院食堂保安物业垃圾标讯，销售根本不看。"
            ),
            wrong_tech_keyword="飞书自动化招投标Agent工作流",
            real_buyer_search_keywords=[
                "千里马招标会员",
                "剑鱼标讯乙方宝",
                "医疗器械招标网",
                "医院政府采购意向",
                "医疗设备废标重招",
                "三甲医院中标结果",
            ],
            fishpond_channels=[
                "近期《废标公告 / 中标公告》正文中公开列出的活跃医疗器械投标代理商名单（核武器级精准名单！）",
                "闲鱼『千里马 / 剑鱼标讯 / 医疗招标』搜索框",
                "小红书 / 知乎『医疗器械销售跑医院 / 政采锁标』话题圈",
                "医械之家 / 各省医械经销商同行群",
            ],
            wtp_anchor_and_cycle="老板本人直接拍板；一年多捡漏 1 个 20 万耗材小标即赚回 ¥699 年费的 80 倍",
        ),
        BuyerPersonaSegment(
            segment_id="med_b2_univ_lab_dealer",
            priority_badge="P1 经费采购季刚需",
            role_title="985/211 高校科研仪器与实验室设备（光谱/色谱/电镜/算力）经销商商务主管",
            company_scale_and_region="2-12人；北京、上海、武汉、南京、西安、广州、成都等高校密集城市",
            bleeding_pain_trigger="几十所高校采招网（*.edu.cn）各自独立无汇总，3-6月与9-11月财政经费突击采购期人工每天刷网页 1.5 小时仍频繁漏标。",
            wrong_tech_keyword="Notion多源网页RSS聚合器",
            real_buyer_search_keywords=[
                "高校采购招标监控",
                "科研仪器招标信息",
                "大学实验室设备采购意向",
                "政采云标讯推送",
            ],
            fishpond_channels=[
                "闲鱼政采标讯工具搜索流",
                "仪器信息网 / 分析测试百科网经销商社区",
                "小红书高校科研采购销售经验帖",
            ],
            wtp_anchor_and_cycle="支持走公司商务对公或直接采购报销，客单价 ¥699 - ¥1,980/年",
        ),
    ]

    seo_matrix = [
        _make_clean_sku_card(
            "med_sku_01_qianlima_alt",
            "① 高价软件平替截流词（吃『千里马 / 剑鱼 / 乙方宝』高意图付费客）",
            ["千里马招标", "剑鱼标讯", "乙方宝平替", "医疗招标会员"],
            "千里马剑鱼标讯飞书去噪平替 分省公立医院医疗设备招采日更",
            (
                f"【{today_tag}实盘日更】不用花三五千买传统标讯年卡还要每天手动筛医院保安食堂垃圾公告！\n"
                "1. 专为医疗器械/检验耗材代理商定制：自动剔除无关物业基建杂讯，只推公立医院设备耗材高价值标讯；\n"
                f"2. 今日真实抓获样本：{ex0}、{ex1}；\n"
                "3. 每日早07:47+午后15:47双班自动写入飞书多维表并推群提醒销售跟单；\n"
                "4. 拍下 ¥9.9 闲鱼聊天窗3秒自动发【最新在线招采看板 + 定制本省3个器械品类盯盘7天】（满意转包年仅 ¥699/年）。"
            ),
            "在闲鱼搜千里马/剑鱼拼车或会员的人 100% 是正在找标讯工具的精准B端买家",
        ),
        _make_clean_sku_card(
            "med_sku_02_early_30d_intent",
            "② 提前30天锁标痛点词（吃『采购意向公开 / 医疗器械跑医院』销售客）",
            ["政府采购意向", "三甲医院采购", "医疗器械销售", "提前锁标"],
            "提前30天锁标 三甲医院医疗器械检验耗材政府采购意向监控",
            (
                f"【{today_tag}早班已更新】等正式招标挂网再去跑医院早就晚了！真正的高手都在盯提前30-60天挂出的《政府采购意向公开》。\n"
                f"1. 第一时间捕获本省三甲/二甲医院科室设备预算意向（今日实盘样本：{ex0}）；\n"
                "2. 每条自动附官方原始公示核验出处与销售拜访切入建议；\n"
                "3. 拍下 ¥9.9 闲鱼聊天窗3秒秒发在线招采活文档 + 7天本省主营科室词定制盯盘。"
            ),
            "切中医疗销售『正式挂网参数已锁死，必须提前30天抓意向』的业绩命门",
        ),
        _make_clean_sku_card(
            "med_sku_03_failed_bid_rebuy",
            "③ 废标重招暴利捡漏词（吃『废标流标 / 二次招标』高转化客）",
            ["废标重招", "流标二次招标", "医疗设备捡漏", "招投标监控"],
            "医疗器械废标流标二次重招捡漏雷达 每日早午自动去重推群",
            (
                f"【{today_tag}实盘监控】做医械代理都知道：『废标/流标二次重招』是原定对手掉链子、最容易半路切进去成交的黄金窗口！\n"
                f"1. 专项高亮标记全国及分省医院设备耗材废标、流标、变更与二次重招公告（今日捕获：{ex1}）；\n"
                "2. 支持在飞书卡片一键点选【屏蔽无关科室】或群内发词追加新省份监控；\n"
                "3. 拍下 ¥9.9 闲鱼聊天窗3秒发完整在线活文档 + 7天定制盯盘体验。"
            ),
            "废标捡漏是医械经销商公认成单率最高的细分信号，差异化极强",
        ),
        _make_clean_sku_card(
            "med_sku_04_univ_lab_instrument",
            "④ 高校科研仪器专享词（吃『高校采购 / 科研仪器招标』经销商客）",
            ["高校采购招标", "科研仪器招标", "大学实验室设备", "教育政采监控"],
            "高校科研仪器实验室设备采购意向招标监控 飞书多维表直推",
            (
                f"【{today_tag}经费采购季专版】不用再安排商务每天手动刷几十所 985/211 大学采招网（edu.cn）！\n"
                "1. 自动聚合高校重点实验室光谱、色谱、电镜、测序、AI算力集群等科研设备采购意向与公开招标；\n"
                "2. 7列标准飞书多维表结构化沉淀，手机点开即可跳转高校官方公示页核验；\n"
                "3. 拍下 ¥9.9 闲鱼聊天窗3秒发最新高校科研招采在线表 + 7天定制省市高校词盯盘。"
            ),
            "精准覆盖散落在各大学官网、传统标讯软件覆盖不全的高校科研采购市场",
        ),
        _make_clean_sku_card(
            "med_sku_05_win_price_rival",
            "⑤ 中标底价与对手追踪词（吃『医院中标数据 / 竞争对手中标价』老板客）",
            ["医疗器械中标价", "医院中标结果", "竞争对手底价", "耗材中标数据"],
            "公立医院医疗设备耗材中标结果与竞争对手底价跟踪飞书看板",
            (
                f"【{today_tag}持续归档】投标报价报高了丢标、报低了亏毛利？实时掌握本省同行刚中标的真实底价与品牌型号至关重要！\n"
                f"1. 每日自动归集公立医院医疗设备与检验耗材中标成交结果、中标供应商与预算对比（最新样本：{ex0}）；\n"
                "2. 支持一键导出 CSV 在 Excel 中按医院/品牌统计对手拿标轨迹；\n"
                "3. 拍下 ¥9.9 闲鱼聊天窗3秒秒发在线招采看板 + 7天自选竞品商号/品类盯盘。"
            ),
            "老板定投标底价前必查对手近期中标价，刚需极硬、复购周期长达数年",
        ),
    ]

    community_posts = [
        CommunityAuthorityPost(
            community_id="med_sales_insider_post",
            community_name="小红书 / 知乎 / 医械同行圈 · 医疗器械招投标实战干货帖",
            target_audience_density="公立医院设备耗材代理商老板与一线销售代表高密度话题池",
            post_title="跑医院做器械代理，别再傻等正式招标公告了！分享两个成单率翻倍的信息差抓手",
            post_markdown=(
                "带过医械销售团队的老板都清楚：等某三甲医院正式挂出《公开招标公告》再去拜访设备科或主任，90% 的情况参数早就定型了，进去只能当陪标分母。\n\n"
                "真正能让你提前切进去拿标的，其实是两类高信噪比信号：\n"
                f"1. **提前 30-60 天的《政府采购意向公开》**：按财政部规定，公立医院大额设备采购必须提前公示预算与预计采购月份（比如最新抓到的 {ex0}）。这时候技术参数还没锁死，销售带着临床方案去沟通空间最大。\n"
                f"2. **《废标 / 流标二次重招公告》**：比如 {ex1} —— 原定意向供应商因为资质瑕疵或有效投标人不足三家废标，医院科室又急着在预算周期内落地设备，这是半路杀进去截胡成功率最高的窗口！\n\n"
                "痛点在于传统标讯软件一年几千块，搜『医院』出来全是食堂食材、保安保洁、停车场改造噪音。我们自己搭了一套早晚双班自动去噪管线，只留医疗设备耗材与高校科研仪器，直接推飞书群卡片，全团队每天早会 3 分钟就能分完单。"
            ),
            pinned_comment_hook=(
                f"需要看最新公立医院医疗设备意向与废标重招样本的同行，我做了一个免登录在线自测页（可按省份/器械词筛选并免费下载前 3 条 Excel 样表）：{urls['community']}"
            ),
        )
    ]

    hospital_kw = (r0.buyer_or_brand[:10] if r0 and r0.buyer_or_brand else "人民医院")
    dork_m1 = f'("废标公告" OR "流标公告" OR "中标公告") ("医疗设备" OR "医疗器械" OR "检验") "供应商名称" site:gov.cn'
    dork_m2 = f'"{hospital_kw}" ("医疗器械有限公司" OR "生物科技有限公司") ("中标" OR "投标")'

    snipers = [
        SignalOutboundSniperPack(
            sniper_id="med_sniper_active_bidders",
            signal_trigger_summary=f"实时触发标讯：{ex0}",
            target_prospect_profile="近期刚刚参与过本省公立医院同科室投标（尤其是刚经历废标/未中标）的活跃医疗器械经销代理商总经理",
            boolean_search_dorks=[
                {
                    "label": "Google 从政采网公开废标/中标公告一键提取活跃医械代理商公司全称",
                    "query": dork_m1,
                    "search_url": f"https://www.google.com/search?q={quote_plus(dork_m1)}",
                },
                {
                    "label": f"定向检索近期参与过『{hospital_kw}』器械投标的本地经销商名录",
                    "query": dork_m2,
                    "search_url": f"https://www.google.com/search?q={quote_plus(dork_m2)}",
                },
            ],
            sniper_subject=f"【本省医械早鸟标讯】刚抓到 {ex0[:26]} 等最新医院设备意向与废标重招清单",
            sniper_dm_body=(
                f"张总您好！看到贵司深耕本地公立医院医疗器械/耗材业务。我们早班政采医疗去噪雷达刚抓到几条高价值新挂网标讯（已剔除全部物业基建杂讯）：\n"
                f"👉 {ex0}\n"
                f"👉 {ex1}\n\n"
                f"我把前 3 条含官方核验出处与跟单建议的在线自测表放在这里（免登录点开即看、支持免费导出 Excel）：\n"
                f"{urls['outbound_dm']}\n\n"
                "支持按贵司主营省份 + 器械目录定制每日早午双班飞书群自动直推（¥9.9 即可体验 7 天，满意再转 ¥699/年单省专享版，省去几千元传统标讯软件年费）。"
            ),
        )
    ]

    calendar = _build_shared_7day_calendar(urls, is_ecom=False)
    funnel = {
        "daily_organic_impressions": "闲鱼5卡标讯平替矩阵 + 小红书医械圈 + 1v1活跃投标商触达：日均精准曝光 350 - 900 次",
        "landing_magnet_ctr": "免登查标着陆页 buyer.html 访问与样表下载率：8% - 16%（B端意向极其精准）",
        "trial_9_9_conversion": "¥9.9 7天本省定制盯盘成交率：12% - 22%（首周预计获客 8 - 15 家医械代理商试阅）",
        "annual_699_upgrade": "试阅期转 ¥699-¥1,980/年包年率：30% - 42%（首月沉淀 10 - 20 家代理商年单，单切口回款 ¥7,000 - ¥18,000+）",
    }

    return WedgeAcquisitionPlaybook(
        wedge_id="med_gov_tender",
        wedge_title=snap.wedge_title,
        generated_at=now_str,
        buyer_landing_urls=urls,
        personas=personas,
        seo_sku_matrix=seo_matrix,
        community_posts=community_posts,
        outbound_snipers=snipers,
        seven_day_calendar=calendar,
        funnel_projection=funnel,
    )


def _build_shared_7day_calendar(urls: dict[str, str], *, is_ecom: bool) -> list[ColdStartDayPlan]:
    wedge_name = "1B 跨境18维雷达" if is_ecom else "1A 医疗政采雷达"
    community_label = "知无不言跨境社区 (wearesellers.com)" if is_ecom else "小红书/知乎医疗器械销售实战圈"
    return [
        ColdStartDayPlan(
            day_label="Day 1",
            time_budget="35 分钟",
            channel_focus="闲鱼 SEO 截流矩阵铺设（被动搜索流量基建）",
            concrete_actions=[
                f"在闲鱼一次性上架【{wedge_name}】前 3 套不同搜索切口商品卡（工具平替词 + 止损痛点词 + 标杆品牌词），配系统导出的 1080×1080 今日日期戳实盘首图",
                f"在闲鱼自动回复或买家咨询话术中备妥免登自测体验链接：{urls['idlefish']}",
            ],
            expected_milestone="吃下高购买意图工具搜索词，24h 内开始出现首批『想要』与私信咨询",
        ),
        ColdStartDayPlan(
            day_label="Day 2",
            time_budget="30 分钟",
            channel_focus=f"{community_label} 干货神帖引流",
            concrete_actions=[
                "补齐闲鱼剩余 2 套长尾切口商品卡，形成 5 卡搜索包围网",
                f"将系统生成的零硬广实盘复盘干货帖发布至 {community_label}，并在首条评论置顶免登自测样表页：{urls['community']}",
            ],
            expected_milestone="单帖精准同行阅读 500-3,000+，吸引 20+ 精准买方打开 buyer.html 下载免费前3条样表",
        ),
        ColdStartDayPlan(
            day_label="Day 3",
            time_budget="30 分钟",
            channel_focus="信号驱动 1v1 靶向狙击破冰（主动出击必拿首单）",
            concrete_actions=[
                "点击系统内置的 Google 布尔找人指令，15 分钟定位 10 家同赛道直接竞争品牌运营主管（或政采公告里的活跃投标代理商）",
                f"一对一发送嵌入今日真实异动证据与专属诊断链接 ({urls['outbound_dm']}) 的狙击破冰信",
            ],
            expected_milestone="预计回收 2-4 个高意向回复，跑通首单 ¥9.9 7天定制试阅收款！",
        ),
        ColdStartDayPlan(
            day_label="Day 4",
            time_budget="25 分钟",
            channel_focus="小红书 L1 六宫格视觉种草 + 官方粉丝群沉淀",
            concrete_actions=[
                "在小红书 App 创作者中心建好官方粉丝群，群公告放飞书防复制在线活文档与免登自测链接",
                "使用全渠道台 L1 导出的 6 张 1080×1440 (3:4) 套卡发布首篇拆解笔记并勾选【关联群聊】",
            ],
            expected_milestone="建立零封号风险的小红书公域 -> 官方粉丝群私域蓄水池",
        ),
        ColdStartDayPlan(
            day_label="Day 5",
            time_budget="25 分钟",
            channel_focus="激活试阅客户『自助加源』（建立高续费沉没成本）",
            concrete_actions=[
                "每天早上在闲鱼一键『擦亮』5 张商品卡，保持搜索排名前列",
                "引导已拍 ¥9.9 的试阅客户在飞书群发『@机器人 加源 域名/省份词』绑定他最关心的 3-5 个专属目标",
            ],
            expected_milestone="客户一旦把自己的竞争对手配进飞书表，包年转化率直接提升 2 倍以上",
        ),
        ColdStartDayPlan(
            day_label="Day 6",
            time_budget="25 分钟",
            channel_focus="二次社区案例追更 + 1v1 第二批 10 家精准触达",
            concrete_actions=[
                "基于本周新抓到的 P0 断货/废标真实案例，在社区原帖下追更最新实盘截图顶帖（把帖子重新顶回首页）",
                "再触达 10 家精准准客户，累计沉淀 8-15 个活跃 ¥9.9 试阅客户",
            ],
            expected_milestone="形成『每日巡检产新料 -> 新料自动变引流帖』的零边际成本获客飞轮",
        ),
        ColdStartDayPlan(
            day_label="Day 7",
            time_budget="30 分钟",
            channel_focus="第 5-7 天实盘战报逼单锁年费（¥499 - ¥1,980/年）",
            concrete_actions=[
                "对首批试阅满 5 天的客户发送系统生成的『试阅期实盘抓获汇总逼单话术』，提供前 5 名年费早鸟锁价",
                "收款后将飞书在线活文档升级为完整团队读写/导出权限，并在实盘生存账本记入包年营收！",
            ],
            expected_milestone="完成首批 1-3 个高毛利包年订阅闭环（首周实盘净回款 ¥500 - ¥2,000+）",
        ),
    ]


class CustomerAcquisitionService:
    """
    FD-017 Zero-CAC Customer Acquisition & Lead-Magnet Growth Engine:
    Generates persona fishpond maps, 5x2 SEO search-intercept SKU matrices, community authority posts,
    signal-driven 1v1 outbound sniper packs, and UTM-tracked `buyer.html` lead-magnet URLs.
    """

    def __init__(self, static_dir: Path | None = None, public_site_base: str = DEFAULT_PUBLIC_SITE_BASE) -> None:
        self.static_dir = static_dir or STATIC_DATA_DIR
        self.public_site_base = public_site_base.rstrip("/")

    @property
    def snapshot_path(self) -> Path:
        return self.static_dir / "acquisition_kit.json"

    @property
    def buyer_preview_path(self) -> Path:
        return self.static_dir / "buyer_preview.json"

    async def build_and_export(
        self,
        *,
        allow_network: bool = False,
        export_snapshot: bool = True,
    ) -> CustomerAcquisitionReport:
        bh_svc = BeachheadSubscriptionService(static_dir=self.static_dir)
        patrol = await bh_svc.load_or_build_patrol(allow_network=allow_network)
        now_str = _now_bj_str()

        wedges = {
            "med_gov_tender": _build_med_tender_playbook(
                patrol.wedges["med_gov_tender"],
                self.public_site_base,
                now_str,
            ),
            "cross_border_ecom": _build_cross_border_playbook(
                patrol.wedges["cross_border_ecom"],
                self.public_site_base,
                now_str,
            ),
        }

        report = CustomerAcquisitionReport(
            fingerprint=BEACHHEAD_FINGERPRINT,
            generated_at=now_str,
            public_buyer_landing_base=f"{self.public_site_base}/buyer.html",
            core_diagnosis_principle=(
                "严禁用『飞书自动化/AI多维表』等供给侧技术词找客；必须用买方正在焦虑搜索的『卖家精灵Keepa独立站补盲 / 亚马逊防误降30天参考价 / "
                "千里马标讯平替 / 医院废标二次重招』做一品五挂搜索截流，并用免登录自测着陆页 buyer.html 完成 5 秒信任破冰。"
            ),
            wedges=wedges,
        )
        if export_snapshot:
            self.static_dir.mkdir(parents=True, exist_ok=True)
            self.snapshot_path.write_text(
                json.dumps(report.model_dump(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            preview_wedges: dict[str, BuyerPreviewWedge] = {}
            for wid in ("med_gov_tender", "cross_border_ecom"):
                snap = patrol.wedges[wid]
                total_n = len(snap.records)
                free_top3 = snap.records[:3]
                preview_wedges[wid] = BuyerPreviewWedge(
                    wedge_id=wid,  # type: ignore[arg-type]
                    wedge_title=snap.wedge_title,
                    total_count=total_n,
                    locked_count=max(0, total_n - len(free_top3)),
                    records=free_top3,
                )
            preview_rep = BuyerPreviewReport(
                fingerprint=BEACHHEAD_FINGERPRINT,
                generated_at=patrol.generated_at or now_str,
                wedges=preview_wedges,
            )
            self.buyer_preview_path.write_text(
                json.dumps(preview_rep.model_dump(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        return report

    async def load_or_build(self, *, allow_network: bool = False) -> CustomerAcquisitionReport:
        if self.snapshot_path.exists():
            try:
                loaded = CustomerAcquisitionReport.model_validate_json(
                    self.snapshot_path.read_text(encoding="utf-8")
                )
                if "med_gov_tender" in loaded.wedges and "cross_border_ecom" in loaded.wedges:
                    return loaded
            except Exception:
                pass
        return await self.build_and_export(allow_network=allow_network, export_snapshot=True)
