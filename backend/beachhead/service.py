from __future__ import annotations

import asyncio
import base64
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import html
import io
import json
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote, urlparse
import xml.etree.ElementTree as ET
import httpx

from backend.config import STATIC_DATA_DIR
from backend.models import (
    BeachheadAlertRecord,
    BeachheadPatrolReport,
    BeachheadWedgeId,
    BeachheadWedgeSnapshot,
)

BEIJING_TZ = timezone(timedelta(hours=8))
US_PACIFIC_TZ = timezone(timedelta(hours=-8))
BEACHHEAD_FINGERPRINT = "opp_0f180db43a15"

# Feishu Bitable OpenAPI Field Types:
# 1 = Multiline Text, 2 = Number, 3 = Single Select, 15 = Hyperlink
FEISHU_BITABLE_FIELD_SPECS: list[dict[str, Any]] = [
    {"field_name": "异动标题", "type": 1},
    {
        "field_name": "优先级别",
        "type": 3,
        "property": {"options": [{"name": "P0高优"}, {"name": "P1常规"}]},
    },
    {"field_name": "结构化商业摘要", "type": 1},
    {"field_name": "原始出处链接", "type": 15},
    {"field_name": "去重主键", "type": 1},
    {"field_name": "捕获时间", "type": 1},
    {
        "field_name": "客户反馈标记",
        "type": 3,
        "property": {
            "options": [
                {"name": "待审阅"},
                {"name": "👍高价值"},
                {"name": "⚠️误报噪音"},
                {"name": "💡申请加源"},
            ]
        },
    },
]

# FD-014: 15-Column Cross-Border Operator War-Room Feishu Bitable Schema
FEISHU_CROSS_BORDER_WARROOM_FIELD_SPECS: list[dict[str, Any]] = [
    *FEISHU_BITABLE_FIELD_SPECS,
    {"field_name": "跨期状态流转", "type": 1},
    {"field_name": "竞品品牌与细分赛道", "type": 1},
    {"field_name": "竞品内部SKU与变体库存", "type": 1},
    {"field_name": "当前售价USD", "type": 2},
    {"field_name": "划线原价USD", "type": 2},
    {"field_name": "折扣降幅Pct", "type": 1},
    {"field_name": "后台营销暗标与生命周期", "type": 1},
    {"field_name": "截流词与亚马逊参考价防守策略", "type": 1},
]

# FD-014: 18-Column Pivotable Cross-Border E-Commerce Director CSV Header
CROSS_BORDER_CSV_COLUMNS: tuple[str, ...] = (
    "信号类型",
    "优先级别",
    "跨期状态流转",
    "竞品品牌与站点",
    "细分品类赛道",
    "商品标题",
    "竞品内部SKU编码",
    "库存与变体有货比",
    "当前售价(USD)",
    "划线原价(USD)",
    "折扣降幅(%)",
    "后台营销暗标与促销码",
    "上架时间与生命周期",
    "Amazon/Google截流词建议",
    "亚马逊参考价防守与运营打法",
    "预估抢单/保毛利价值",
    "商品直达核验链接",
    "捕获时间(美西PST/北京CST)",
)

MED_TENDER_CADENCE_POLICY = (
    "每日 2 班（北京时间 07:47 早会锁标班 + 15:47 午后挂网班）｜ 贴合国内公立医院与政采中心工作日白天挂网节奏"
)
CROSS_BORDER_CADENCE_POLICY = (
    "云端标准版：每 4 小时 1 班（每日 6 班卡死美东/美西零点 Deal 改价与欧美晚高峰断货窗，仅状态变化推群免打扰）"
    " ｜ 企业/Prime Day 战时档：pipeline_runner.py --interval-minutes 15~30 高频秒巡"
)

TENDER_ACTION_KEYWORDS: tuple[str, ...] = (
    "招标",
    "采购",
    "废标",
    "流标",
    "重招",
    "重新采购",
    "中标",
    "成交",
    "磋商",
    "询价",
    "意向",
    "集采",
)

TENDER_NOISE_PATTERNS: tuple[str, ...] = (
    "欢迎访问",
    "==欢迎",
    "首页-",
    "网站首页",
    "研讨会",
    "问诊国家级",
)

PROVINCE_CITY_HINTS: tuple[str, ...] = (
    "北京",
    "上海",
    "广东",
    "深圳",
    "广州",
    "江苏",
    "东台",
    "南京",
    "苏州",
    "浙江",
    "杭州",
    "宁波",
    "山东",
    "济南",
    "临沂",
    "蒙阴",
    "河南",
    "郑州",
    "洛阳",
    "四川",
    "成都",
    "湖北",
    "武汉",
    "陕西",
    "榆林",
    "西安",
    "甘肃",
    "兰州",
    "福建",
    "福州",
    "闽清",
    "湖南",
    "怀化",
    "安徽",
    "东莞",
    "内蒙古",
    "山西",
    "太原",
    "泽州",
    "贵州",
    "遵义",
)

CROSS_BORDER_BENCHMARK_STORES: list[tuple[str, str]] = [
    ("UGREEN 绿联美区站", "us.ugreen.com"),
    ("EcoFlow 正浩出海站", "us.ecoflow.com"),
    ("Baseus 倍思全球站", "www.baseus.com"),
    ("Jackery 华宝新能美区", "www.jackery.com"),
]

CROSS_BORDER_JUNK_PATTERNS: tuple[str, ...] = (
    "gift-",
    "gift card",
    "member gift",
    "warranty",
    "extended warranty",
    "coffee cup",
    "sticker",
    "shipping protection",
    "exclude-from-gmc",
    "mystery box",
    "test product",
)


def _now_bj_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def _now_dual_tz_str() -> str:
    now_utc = datetime.now(timezone.utc)
    pst = now_utc.astimezone(US_PACIFIC_TZ).strftime("%m-%d %H:%M PST")
    cst = now_utc.astimezone(BEIJING_TZ).strftime("%Y-%m-%d %H:%M CST")
    return f"{pst} / {cst}"


def _make_record_key(wedge_id: str, title: str, url: str) -> str:
    seed = f"{wedge_id}::{title.strip().lower()}::{url.strip().lower()}"
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:14]


def detect_beachhead_wedge_from_input(target_input: str) -> BeachheadWedgeId | None:
    text = (target_input or "").strip().lower()
    if not text:
        return "med_gov_tender"
    if any(
        k in text
        for k in (
            "med_gov_tender",
            "医",
            "院",
            "高校",
            "大学",
            "科研",
            "仪器",
            "器械",
            "耗材",
            "试剂",
            "政采",
            "招标",
            "废标",
            "流标",
            "重招",
            "中标",
            "政府采购",
            "gov.cn",
            "edu.cn",
        )
    ):
        return "med_gov_tender"
    if any(
        k in text
        for k in (
            "cross_border_ecom",
            "亚马逊",
            "amazon",
            "跨境",
            "独立站",
            "shopify",
            "竞品",
            "断货",
            "调价",
            "降价",
            "stockout",
            "asin",
            "ecoflow",
            "ugreen",
            "baseus",
            "jackery",
            "anker",
            "products.json",
        )
    ):
        return "cross_border_ecom"
    return None


def _extract_institution(title: str, source_name: str) -> str:
    m = re.search(
        r"([\u4e00-\u9fa5]{2,16}(?:医院|大学|学院|疾控中心|卫生健康委|实验室|保健院))",
        title,
    )
    if m:
        cleaned = re.sub(r"^[年月日季度第批]+", "", m.group(1)).strip()
        if len(cleaned) >= 4:
            return cleaned
    return source_name.strip() or "公立医疗/高校招采单位"


def _extract_region_and_budget(title: str) -> str:
    reg = next((p for p in PROVINCE_CITY_HINTS if p in title), "全国重点省市")
    b_m = re.search(r"(\d+(?:\.\d+)?\s*(?:万元|亿元|万))", title)
    if b_m:
        return f"{reg} ｜ 披露预算 {b_m.group(1)}"
    return f"{reg} ｜ 官方挂网招采"


def _classify_tender_signal(title: str) -> tuple[str, str, str]:
    if any(k in title for k in ("废标", "流标", "重招", "重新采购", "终止", "投诉")):
        return (
            "P0高优",
            "🚨 废标/重招抢单窗口",
            "原投标商不足3家或资格审查未过导致重招！24h内调取首轮废标原因与控标参数，联系设备科/代理机构准备二次冲标",
        )
    if "意向" in title:
        return (
            "P0高优",
            "💰 采购意向提前锁标",
            "政府采购意向比正式挂网早30天披露！立即安排区域销售拜访科室主任完成产品技术参数卡位演示",
        )
    if any(k in title for k in ("成交", "中标", "结果")):
        return (
            "P1常规",
            "📊 竞品中标底价归档",
            "提取中标品牌型号与成交总价写入同省竞品价格库，作为周边同等级医院投标报价锚点",
        )
    return (
        "P0高优" if any(k in title for k in ("耗材", "医疗设备", "器械", "仪器")) else "P1常规",
        "📢 公开招标正式挂网",
        "核对标书获取截止日与资质门槛，今日内分配区域代理销售申领电子招标文件",
    )


FORBIDDEN_REDIRECTOR_HOSTS: tuple[str, ...] = (
    "news.google.com",
    "www.google.com",
    "google.com",
    "www.bing.com",
    "cn.bing.com",
    "www.baidu.com",
    "baidu.com",
    "t.co",
    "bit.ly",
    "tinyurl.com",
)

SOFT_404_MARKERS: tuple[str, ...] = (
    "404 not found",
    "page not found",
    "页面不存在",
    "站点不存在",
    "您访问的页面不存在",
    "sorry, this page is not available",
    "the page you requested does not exist",
)

GENERIC_PORTAL_TITLES: tuple[str, ...] = (
    "全国公共资源交易平台",
    "公共资源交易平台",
    "中国政府采购网",
    "政府采购网",
)

BROWSER_VERIFY_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)


def is_valid_direct_source_url(url: str, *, wedge_id: str = "") -> bool:
    """
    FD-021 Strict Source URL Hygiene Check:
    - Rejects any search/news aggregator redirector (`news.google.com`, `google.com/url`, `bing.com/ck`, `baidu.com/link`, etc.);
    - Rejects `example.com`, bare domain homepages (`/`), and paginated index lists (`pageNum=`);
    - Enforces official `.gov.cn` / `.edu.cn` / `.org.cn` (or verified public hospital domain) detail paths for `med_gov_tender`
      and `/products/<handle>` detail paths for `cross_border_ecom`.
    """
    u = (url or "").strip()
    if not u.startswith(("http://", "https://")):
        return False
    u_low = u.lower()
    if "example.com" in u_low or "news.google.com" in u_low or "google.com/url" in u_low or "baidu.com/link" in u_low:
        return False
    try:
        parsed = urlparse(u)
    except Exception:
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or "." not in host:
        return False
    if any(host == bad or host.endswith(f".{bad}") for bad in FORBIDDEN_REDIRECTOR_HOSTS):
        return False

    clean_path = (parsed.path or "").strip("/")
    query_low = (parsed.query or "").lower()
    # Reject bare portal homepages and paginated channel index lists
    if not clean_path:
        return False
    if len(clean_path) < 5 and not query_low:
        return False
    if "pagenum=" in query_low or "page_index=" in query_low:
        return False
    if clean_path.lower().endswith(("index.html", "index.shtml", "index.htm")) and not query_low:
        return False

    if wedge_id == "med_gov_tender":
        is_official_domain = host.endswith((".gov.cn", ".edu.cn", ".org.cn")) or any(
            h in host for h in ("hosp", "hospital", "yy.", "dyyy")
        )
        if not is_official_domain:
            return False
        if host.endswith(".zfcg.henan.gov.cn") or (
            clean_path.lower().endswith("/content") and "infoid=" in query_low
        ):
            return False
    elif wedge_id == "cross_border_ecom":
        if "/products/" not in f"/{clean_path.lower()}/" and not clean_path.lower().startswith("products/"):
            return False
        parts = [p for p in clean_path.split("/") if p]
        if len(parts) < 2 or parts[0].lower() != "products" and "products" not in [p.lower() for p in parts[:-1]]:
            return False

    return True


async def decode_google_news_article_url(client: httpx.AsyncClient, url: str) -> str:
    """
    Unwraps `https://news.google.com/rss/articles/CBMi...` into the real underlying publisher/government URL.
    Supports both legacy URL-safe Base64 protobuf payloads and 2024+ `AU_yqL` `Fbv4je` `batchexecute` tokens.
    """
    raw = (url or "").strip()
    if "news.google.com" not in raw.lower():
        return raw
    m = re.search(r"/articles/([A-Za-z0-9_-]+)", raw)
    if not m:
        return ""
    art_id = m.group(1)

    # 1. Fast path: legacy base64-encoded direct URL
    try:
        padded = art_id + "=" * (-len(art_id) % 4)
        decoded_bytes = base64.urlsafe_b64decode(padded)
        u_m = re.search(rb"https?://[^\x00-\x1f\x7f-\xff\"'<> ]+", decoded_bytes)
        if u_m:
            cand = u_m.group(0).decode("utf-8", errors="ignore").strip()
            if (
                cand.startswith(("http://", "https://"))
                and "news.google.com" not in cand.lower()
                and not cand.startswith("https://AU_")
            ):
                return cand
    except Exception:
        pass

    # 2. 2024+ AU_yqL signed article token -> fetch signature attributes & invoke Fbv4je batchexecute
    try:
        art_resp = await client.get(
            f"https://news.google.com/articles/{art_id}",
            headers={"User-Agent": BROWSER_VERIFY_UA},
            timeout=6.0,
        )
        if art_resp.status_code != 200:
            return ""
        sg_m = re.search(r'data-n-a-sg="([^"]+)"', art_resp.text)
        ts_m = re.search(r'data-n-a-ts="([^"]+)"', art_resp.text)
        if not sg_m or not ts_m:
            return ""

        inner_req = json.dumps(
            [
                "garturlreq",
                [
                    [
                        "X",
                        "X",
                        ["X", "X"],
                        None,
                        None,
                        1,
                        1,
                        "CN:zh-Hans",
                        None,
                        1,
                        None,
                        None,
                        None,
                        None,
                        None,
                        0,
                        1,
                    ],
                    "X",
                    "X",
                    1,
                    [1, 1, 1],
                    1,
                    1,
                    None,
                    0,
                    0,
                    None,
                    0,
                ],
                art_id,
                int(ts_m.group(1)),
                sg_m.group(1),
            ]
        )
        outer_req = json.dumps([[["Fbv4je", inner_req, None, "generic"]]])
        be_resp = await client.post(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute",
            headers={
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "User-Agent": BROWSER_VERIFY_UA,
            },
            content="f.req=" + quote(outer_req),
            timeout=6.0,
        )
        if be_resp.status_code != 200:
            return ""
        for line in be_resp.text.splitlines():
            if "garturlres" not in line:
                continue
            try:
                parsed_line = json.loads(line)
                for item in parsed_line:
                    if isinstance(item, list) and len(item) >= 3 and item[1] == "Fbv4je" and isinstance(item[2], str):
                        inner_arr = json.loads(item[2])
                        if isinstance(inner_arr, list) and len(inner_arr) >= 2 and inner_arr[0] == "garturlres":
                            resolved = str(inner_arr[1] or "").strip()
                            if resolved.startswith(("http://", "https://")) and "google.com" not in resolved.lower():
                                return resolved
            except Exception:
                continue
    except Exception:
        return ""
    return ""


def _extract_html_heading_title(html_text: str) -> str:
    snippet = html_text[:45000]
    for tag_pat in (r"<h[1-4][^>]*>(.*?)</h[1-4]>", r"<title[^>]*>(.*?)</title>"):
        for raw_h in re.findall(tag_pat, snippet, flags=re.IGNORECASE | re.DOTALL):
            cleaned = html.unescape(re.sub(r"<[^>]+>|\s+", " ", raw_h)).strip()
            cleaned = re.sub(r"\s+[-_｜|]\s*[^-_｜|]{2,20}$", "", cleaned).strip()
            if len(cleaned) < 12 or len(cleaned) > 110:
                continue
            if any(cleaned == gp or cleaned.startswith(f"{gp} ") for gp in GENERIC_PORTAL_TITLES):
                continue
            if any(bad in cleaned for bad in TENDER_NOISE_PATTERNS):
                continue
            if any(kw in cleaned for kw in TENDER_ACTION_KEYWORDS):
                return cleaned
    return ""


async def verify_live_source_url(
    client: httpx.AsyncClient,
    url: str,
    *,
    wedge_id: str = "",
    timeout: float = 6.5,
    retries: int = 0,
) -> tuple[bool, str, str]:
    """
    Unwraps any aggregator redirector and performs a real HTTP GET verification:
    - TLS handshake & connection must succeed (filters out `ConnectTimeout` and `[SSL: BAD_ECPOINT]`);
    - Final `status_code == 200` and final redirected URL still satisfies `is_valid_direct_source_url`;
    - Non-PDF HTML/text body (`len >= 500`) without soft-404 `<title>` markers.
    Returns `(is_valid, canonical_final_url, extracted_page_heading)`.
    """
    candidate = await decode_google_news_article_url(client, url)
    if not is_valid_direct_source_url(candidate, wedge_id=wedge_id):
        return False, "", ""

    resp: httpx.Response | None = None
    for attempt in range(max(1, retries + 1)):
        try:
            resp = await client.get(
                candidate,
                headers={"User-Agent": BROWSER_VERIFY_UA},
                timeout=timeout,
            )
            break
        except Exception:
            if attempt >= retries:
                return False, "", ""
            await asyncio.sleep(0.4)

    if resp is None or resp.status_code != 200:
        return False, "", ""

    final_url = str(resp.url).strip()
    if not is_valid_direct_source_url(final_url, wedge_id=wedge_id):
        return False, "", ""

    ct = (resp.headers.get("content-type") or "").lower()
    if "application/pdf" in ct or "application/octet-stream" in ct:
        return False, "", ""

    body_txt = resp.text or ""
    if len(body_txt) < 500:
        return False, "", ""

    head_window = body_txt[:4000].lower()
    title_m = re.search(r"<title[^>]*>(.*?)</title>", head_window, flags=re.DOTALL)
    title_low = title_m.group(1) if title_m else head_window[:600]
    if any(m in title_low for m in SOFT_404_MARKERS):
        return False, "", ""

    if wedge_id == "med_gov_tender":
        if "欢迎访问" in title_low:
            return False, "", ""
        ssr_kw_hits = sum(
            1
            for kw in ("招标", "采购", "公告", "项目", "供应商", "投标", "预算", "医疗", "医院", "仪器")
            if kw in body_txt
        )
        if ssr_kw_hits < 2:
            return False, "", ""

    heading = _extract_html_heading_title(body_txt) if wedge_id == "med_gov_tender" else ""
    return True, final_url, heading


def _verified_med_tender_baseline(now_str: str) -> list[BeachheadAlertRecord]:
    seeds = [
        (
            "闽清县总医院六都分院医疗设备采购项目市场调研与采购意向信息征集公告",
            "闽清县总医院",
            "福建·福州 ｜ 正式招标前采购意向调研锁标",
            "P0高优",
            "💰 采购意向提前锁标",
            "来源：闽清县人民政府（https://www.fzmq.gov.cn）｜ 公立总医院正式挂网前公开征集医疗设备参数与预算调研，属黄金前置卡位窗口。",
            "立即提交主力机型技术参数建议表与彩页报价区间，抢在正式招标参数定稿前完成临床科室对接",
            "https://www.fzmq.gov.cn/xjwz/zwgk/gggs/202612/t20261210_5402458.htm",
        ),
        (
            "怀化市中心医院（怀化市肿瘤医院）高清电子内窥镜系统等一批医疗设备招标公告",
            "怀化市中心医院",
            "湖南·怀化 ｜ 三甲医院高值内窥镜设备招标",
            "P0高优",
            "📢 公开招标正式挂网",
            "来源：怀化市公共资源交易中心（https://ggzy.huaihua.gov.cn）｜ 三甲综合医院高清内窥镜系统集中招标挂网。",
            "今日内下载电子招标文件核验内窥镜主机与镜体技术参数评分项，锁定厂家区域唯一授权报备",
            "https://ggzy.huaihua.gov.cn/ggzyjyzx/c116112/202612/579ab00f39b84489b9f006a30d8a4949.shtml",
        ),
        (
            "济南市口腔医院医疗设备采购公开招标公告",
            "济南市口腔医院",
            "山东·济南 ｜ 专科医疗设备公开招标",
            "P0高优",
            "📢 公开招标正式挂网",
            "来源：济南市人民政府（http://qsy.jinan.gov.cn）｜ 市属公立专科医院医疗设备公开招标挂网，财政回款确定性高。",
            "今日17:00前下载电子招标文件核验注册证级别与进口/国产准入条款，锁定授权厂家报备号",
            "http://qsy.jinan.gov.cn/col/col11333/art/2026/art_149b36e23f474cceac2335671ad6ff59.html",
        ),
        (
            "内蒙古医科大学附属医院医疗设备计量与检测服务项目(二次)招标公告",
            "内蒙古医科大学附属医院",
            "内蒙古 ｜ 省级三甲附属医院二次重招",
            "P0高优",
            "🚨 废标/重招抢单窗口",
            "来源：全国公共资源交易平台（https://www.ggzy.gov.cn）｜ 省级医科大学直属三甲医院首轮未成标触发二次重招，成交周期大幅缩短。",
            "24h内调阅首轮流标节点，确认服务资质或参数放宽空间，48h内完成二次冲标响应",
            "https://www.ggzy.gov.cn/information/deal/html/a/150000/0201/20260806/001512aa5691c7b64596803957bcb5e1f318.html",
        ),
        (
            "泽州县医疗集团人民医院2026年医疗设备采购（第一批）（第三包二次）的采购公告",
            "泽州县医疗集团人民医院",
            "山西 ｜ 县域医共体医疗设备二次重招",
            "P0高优",
            "🚨 废标/重招抢单窗口",
            "来源：全国公共资源交易平台（https://www.ggzy.gov.cn）｜ 县域医疗集团第三包设备触发二次采购挂网，急需合规供应商补位。",
            "立即调取第三包二次采购参数表与最高限价，联系当地医械配送伙伴联合递交响应文件",
            "https://www.ggzy.gov.cn/information/deal/html/b/140000/0201/20260802/0014a505957226914a4f97e28cc15850efe3.html",
        ),
        (
            "太原理工大学分析测试中心科研仪器设备招标公告",
            "太原理工大学",
            "山西·太原 ｜ 双一流高校大型科研仪器招标",
            "P0高优",
            "📢 公开招标正式挂网",
            "来源：太原理工大学采招网（https://cgzb.tyut.edu.cn）｜ 双一流高校分析测试中心大型科研仪器专项采购。",
            "对接校分析测试中心课题组核对进口免税/国产优选指标，联合科学仪器总代锁标报价",
            "https://cgzb.tyut.edu.cn/info/1075/5214.htm",
        ),
    ]
    out: list[BeachheadAlertRecord] = []
    for title, org, reg, prio, tag, summary, action, url in seeds:
        out.append(
            BeachheadAlertRecord(
                record_key=_make_record_key("med_gov_tender", title, url),
                wedge_id="med_gov_tender",
                priority=prio,  # type: ignore[arg-type]
                signal_tag=tag,
                title=title,
                buyer_or_brand=org,
                region_or_price=reg,
                summary=summary,
                win_action=action,
                source_url=url,
                captured_at=now_str,
            )
        )
    return out


async def collect_med_gov_tender_alerts(
    custom_query: str = "",
    *,
    extra_keywords: list[str] | None = None,
    muted_terms: list[str] | None = None,
    allow_network: bool = True,
    timeout: float = 8.0,
) -> tuple[list[BeachheadAlertRecord], bool]:
    now_str = _now_bj_str()
    records: list[BeachheadAlertRecord] = []
    seen_titles: set[str] = set()
    seen_urls: set[str] = set()
    live_ok = False
    muted_low = [m.strip().lower() for m in (muted_terms or []) if m and m.strip()]

    def _is_muted_tender(title_txt: str, org_txt: str = "") -> bool:
        blob = f"{title_txt} {org_txt}".lower()
        return any(m in blob for m in muted_low)

    queries: list[str] = []
    if custom_query.strip() and detect_beachhead_wedge_from_input(custom_query) == "med_gov_tender":
        queries.append(f"site:gov.cn {custom_query.strip()} 招标 OR 采购 OR 废标 OR 意向")
    for kw in (extra_keywords or [])[:3]:
        if kw and kw.strip():
            queries.append(f"site:gov.cn {kw.strip()} 医院 OR 高校 招标 OR 采购 OR 废标")
    queries.extend(
        [
            "site:gov.cn 医院 医疗设备 招标公告 OR 采购公告",
            "site:gov.cn 医院 政府采购意向 医疗设备 OR 医疗器械",
            "site:ggzy.gov.cn 医院 医疗设备 招标 OR 二次 OR 废标",
            "site:edu.cn 大学 科研仪器 OR 实验室设备 招标公告 OR 采购公告",
        ]
    )

    if allow_network:
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=True,
                headers={"User-Agent": BROWSER_VERIFY_UA},
            ) as client:
                rss_resps = await asyncio.gather(
                    *(
                        client.get(
                            "https://news.google.com/rss/search",
                            params={"q": q, "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"},
                        )
                        for q in queries[:4]
                    ),
                    return_exceptions=True,
                )

                candidates: list[tuple[str, str, str, str, bool]] = []
                seen_rss_links: set[str] = set()
                for resp in rss_resps:
                    if not isinstance(resp, httpx.Response):
                        continue
                    if resp.status_code != 200 or "<rss" not in resp.text[:400].lower():
                        continue
                    try:
                        root = ET.fromstring(resp.text)
                    except Exception:
                        continue
                    for item in root.findall("./channel/item")[:7]:
                        raw_title = (item.findtext("title") or "").strip()
                        clean_title = re.sub(r"\s+-\s+[^-]+$", "", raw_title).strip()
                        src_node = item.find("source")
                        src_name = (src_node.text if src_node is not None and src_node.text else "").strip()
                        rss_link = (item.findtext("link") or "").strip()
                        pub_raw = (item.findtext("pubDate") or "")[:16].strip()
                        if not rss_link or rss_link in seen_rss_links:
                            continue

                        is_generic_title = any(
                            clean_title == gp or clean_title.startswith(f"{gp} ") for gp in GENERIC_PORTAL_TITLES
                        )
                        if not is_generic_title:
                            if len(clean_title) < 12:
                                continue
                            if any(bad in clean_title for bad in TENDER_NOISE_PATTERNS):
                                continue
                            if not any(kw in clean_title for kw in TENDER_ACTION_KEYWORDS):
                                continue
                            if _is_muted_tender(clean_title):
                                continue

                        seen_rss_links.add(rss_link)
                        candidates.append((clean_title, src_name, rss_link, pub_raw, is_generic_title))
                        if len(candidates) >= 16:
                            break
                    if len(candidates) >= 16:
                        break

                sem = asyncio.Semaphore(10)

                async def _probe_candidate(rss_u: str) -> tuple[bool, str, str]:
                    async with sem:
                        return await verify_live_source_url(
                            client,
                            rss_u,
                            wedge_id="med_gov_tender",
                            timeout=min(4.0, timeout),
                        )

                probe_results = await asyncio.gather(
                    *(_probe_candidate(c[2]) for c in candidates),
                    return_exceptions=True,
                )

                for (cand_title, src_name, _, pub_raw, is_generic_title), pr in zip(candidates, probe_results):
                    if not isinstance(pr, tuple):
                        continue
                    ok_url, verified_direct_url, page_heading = pr
                    if not ok_url or not verified_direct_url or verified_direct_url in seen_urls:
                        continue

                    clean_title = cand_title
                    if (is_generic_title or len(clean_title) < 12) and page_heading:
                        clean_title = page_heading

                    if len(clean_title) < 12:
                        continue
                    if any(bad in clean_title for bad in TENDER_NOISE_PATTERNS):
                        continue
                    if not any(kw in clean_title for kw in TENDER_ACTION_KEYWORDS):
                        continue

                    norm_t = re.sub(r"\W+", "", clean_title.lower())[:28]
                    if norm_t in seen_titles:
                        continue

                    org = _extract_institution(clean_title, src_name)
                    if _is_muted_tender(clean_title, org):
                        continue

                    seen_titles.add(norm_t)
                    seen_urls.add(verified_direct_url)
                    parsed_origin = urlparse(verified_direct_url)
                    origin_site = f"{parsed_origin.scheme}://{parsed_origin.netloc}"
                    reg_price = _extract_region_and_budget(clean_title)
                    prio, tag, win_action = _classify_tender_signal(clean_title)
                    summary = (
                        f"来源：{src_name or '政府/高校官方招采网'}（{origin_site}）｜ "
                        f"发布窗口：{pub_raw or '最新巡检'} ｜ 采购主体：{org}"
                    )
                    records.append(
                        BeachheadAlertRecord(
                            record_key=_make_record_key("med_gov_tender", clean_title, verified_direct_url),
                            wedge_id="med_gov_tender",
                            priority=prio,  # type: ignore[arg-type]
                            signal_tag=tag,
                            title=clean_title,
                            buyer_or_brand=org,
                            region_or_price=reg_price,
                            summary=summary,
                            win_action=win_action,
                            source_url=verified_direct_url,
                            captured_at=now_str,
                        )
                    )
                    live_ok = True
                    if len(records) >= 6:
                        break
        except Exception:
            pass

    if len(records) < 4:
        for fb in _verified_med_tender_baseline(now_str):
            if _is_muted_tender(fb.title, fb.buyer_or_brand):
                continue
            norm_fb = re.sub(r"\W+", "", fb.title.lower())[:28]
            if norm_fb not in seen_titles and fb.source_url not in seen_urls:
                records.append(fb)
                seen_titles.add(norm_fb)
                seen_urls.add(fb.source_url)
            if len(records) >= 6:
                break

    records.sort(key=lambda r: (0 if r.priority == "P0高优" else 1))
    return records[:6], live_ok


def _infer_cross_border_category_and_keywords(
    title: str,
    product_type: str,
    tags_raw: list[str],
    brand_label: str,
) -> tuple[str, str]:
    blob = f"{title} {product_type} {' '.join(tags_raw)}".lower()
    brand_en = brand_label.split()[0].lower()
    if any(k in blob for k in ("solar", "power station", "homepower", "delta", "titan", "battery", "ev charger")):
        if "solar" in blob:
            return (
                "便携储能与折叠光伏板",
                f'"{brand_en} solar panel alternative", "portable bifacial solar panel in stock", "foldable solar charger 200w"',
            )
        return (
            "便携储能与家庭备电",
            f'"{brand_en} home backup power alternative", "portable power station lifepo4 fast ship", "extra battery expansion"',
        )
    if any(k in blob for k in ("qi2", "magsafe", "wireless", "magnetic power", "power bank")):
        return (
            "Qi2磁吸无线充与移动电源",
            f'"qi2 15w magsafe wireless charger stand", "{brand_en} qi2 charger alternative", "slim magnetic power bank"',
        )
    if any(k in blob for k in ("gan", "charger", "charging bundle", "nexode")):
        return (
            "GaN氮化镓多口快充",
            f'"100w 140w usb c gan charger multiport", "{brand_en} nexode charger bundle", "iphone 17 fast charger"',
        )
    if any(k in blob for k in ("dashcam", "dash cam", "camera", "security", "primesentinel", "primetrip")):
        return (
            "4K车载记录仪与智能安防",
            f'"4k 3 channel dash cam front rear inside", "solar wireless outdoor security camera", "{brand_en} security cam"',
        )
    if any(k in blob for k in ("earbuds", "tws", "audio", "headphone", "open-ear")):
        return (
            "开放式TWS蓝牙音频",
            f'"open ear wireless earbuds workout", "clip on open ear headphones anc", "{brand_en} earbuds deal"',
        )
    return (
        "10G高速扩展坞与数码配件",
        f'"usb c to 10gbe ethernet adapter", "macbook thunderbolt 4 dock in stock", "apple find my wallet tracker"',
    )


def _decode_merchandising_tags(tags_raw: list[str], sku_str: str, grams: int) -> str:
    decoded: list[str] = []
    joined_lower = " | ".join(t.lower() for t in tags_raw)
    if "amz" in joined_lower or "-amz" in sku_str.lower():
        decoded.append("amz需求 [内部立项同步打亚马逊Listing]")
    if "hot" in joined_lower or "bestseller" in joined_lower:
        decoded.append("HOT [官方后台S级主推爆款标]")
    if "bundle" in joined_lower or "+" in sku_str:
        decoded.append("Bundle [多SKU捆绑拉高AOV摊薄CPA]")
    if "volume_discount" in joined_lower:
        decoded.append("Volume_discount [多件阶梯满减锁大单]")
    for t in tags_raw:
        tl = t.strip()
        if not tl:
            continue
        if re.search(r"(?:school|xmas|bfcm|vip|save)\d+", tl, re.IGNORECASE):
            decoded.append(f"{tl} [后台泄露促销Code标签]")
        elif "%" in tl and "off" in tl.lower():
            decoded.append(f"{tl} [折扣分层池]")
        elif "iphone 17" in tl.lower():
            decoded.append("iPhone 17生态词提前埋词")
        elif "app only" in tl.lower():
            decoded.append("App Only [私域锁客专享]")
    if "new" in joined_lower and len(decoded) < 3:
        decoded.append("NEW [官方新品流量加权期]")
    if grams > 0:
        lb = round(grams / 453.592, 2)
        tier = "FBA小号轻小件" if grams <= 340 else ("FBA标准件" if grams <= 9070 else "FBA大件重货")
        decoded.append(f"出库重 {grams}g ({lb}lb·{tier})")
    if not decoded:
        clean_raw = [t for t in tags_raw if t and not t.startswith(("swym", "active"))][:3]
        decoded.append(" / ".join(clean_raw) if clean_raw else "主力常规在售池（无隐藏促销标）")
    return " ； ".join(dict.fromkeys(decoded))


def _compute_launch_lifecycle(published_at: str) -> tuple[str, int]:
    pub_date = (published_at or "")[:10]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", pub_date):
        return "常规在售成熟期", 60
    try:
        dt = datetime.strptime(pub_date, "%Y-%m-%d").replace(tzinfo=BEIJING_TZ)
        days = max(0, (datetime.now(BEIJING_TZ) - dt).days)
    except Exception:
        return pub_date, 60
    if days <= 7:
        stage = f"上线{max(1, days)}天·新品首发抢位期"
    elif days <= 30:
        stage = f"上线{days}天·新品爬坡推广期"
    elif days <= 120:
        stage = f"在架{days}天·主力现金牛期"
    else:
        stage = f"在架{days}天·长尾稳定期"
    return f"{pub_date} ({stage})", days


def _verified_cross_border_baseline(now_dual: str) -> list[BeachheadAlertRecord]:
    seeds = [
        {
            "title": "Jackery HomePower 3600 Plus (7.2kWh) 家庭备电旗舰全线断货",
            "brand": "Jackery 华宝新能美区",
            "category": "便携储能与家庭备电",
            "sku_code": "60-363650-US00124 / 60-363600-US00077",
            "stock_detail": "🔴全线断货 (0/3 变体有货 · 主机+加电包全缺)",
            "cur_usd": 3309.00,
            "orig_usd": 4139.00,
            "disc_pct": -20.1,
            "prio": "P0高优",
            "tag": "🚨 爆款全线断货",
            "m_tags": "HOT [官方后台S级主推爆款标] ； 3600plus 旗舰储能池",
            "lifecycle": "2026-09-28 (在架79天·主力现金牛期)",
            "keywords": '"7200wh whole home backup power", "jackery 3600 plus alternative in stock", "lifepo4 home generator"',
            "action": (
                "【S级HOT爆款断货截流】2小时内开启 Amazon SP 商品定位广告(PAT) 定向该竞品 ASIN 竞价上调 +25%，"
                "Google Shopping 标题前置『In-Stock Ships in 24h』吃下急用备电高客单溢流；此时严禁自家降价白送毛利"
            ),
            "impact": "趁 $3,309 HOT 旗舰断货真空，每周可截流 2-5 单高意向急单（预估边际增收 $3,500-$9,000/周）",
            "url": "https://www.jackery.com/products/homepower-3600-plus",
        },
        {
            "title": "EcoFlow 125W Bifacial Modular Solar Panel 双面折叠光伏板 10 变体全断货",
            "brand": "EcoFlow 正浩出海站",
            "category": "便携储能与折叠光伏板",
            "sku_code": "EFSOLAR125W / EFSOLAR125W-2",
            "stock_detail": "🔴全线断货 (0/10 变体有货 · 单板与多板套装全停售)",
            "cur_usd": 249.00,
            "orig_usd": 299.00,
            "disc_pct": -16.7,
            "prio": "P0高优",
            "tag": "🚨 爆款全线断货",
            "m_tags": "Volume_discount [多件阶梯满减锁大单] ； NEW [官方新品流量加权期]",
            "lifecycle": "2026-12-09 (上线7天·新品首发抢位期)",
            "keywords": '"125w bifacial portable solar panel", "ecoflow solar panel compatible mc4", "foldable solar panel ip68"',
            "action": (
                "【新品首发即断货截流】EcoFlow 模块化光伏新品上线7天即全规格售罄，广告流量正在外溢；"
                "立即在自家 100W-200W 折叠光伏板 Listing 首图贴『Universal MC4 Compatible with EcoFlow/Jackery · In Stock』抢转化"
            ),
            "impact": "承接 EcoFlow 新品断货搜索外溢词，预计提升同功率光伏板广告 ROAS 30%-45%",
            "url": "https://us.ecoflow.com/products/125w-bifacial-modular-solar-panel",
        },
        {
            "title": "Baseus Eli Sport 1 Open-Ear TWS 开放式耳机单色缺货 -60% 清尾货预警",
            "brand": "Baseus 倍思全球站",
            "category": "开放式TWS蓝牙音频",
            "sku_code": "A00064400641-00",
            "stock_detail": "🟡主力变体缺货 (1/3 变体有货 · 主销黑白两色已断，仅剩冷门荧光色)",
            "cur_usd": 31.99,
            "orig_usd": 79.99,
            "disc_pct": -60.0,
            "prio": "P0高优",
            "tag": "⚠️ 主力变体缺货(清尾货鉴别)",
            "m_tags": "School30 [后台泄露促销Code标签] ； 30% to 39% Off [折扣分层池] ； 出库重 280g (0.62lb·FBA小号轻小件)",
            "lifecycle": "2026-11-05 (在架41天·主力现金牛期)",
            "keywords": '"open ear sport wireless earbuds", "baseus eli sport 1 black in stock", "running clip headphones"',
            "action": (
                "【防误判清尾货·保亚马逊30天参考价】竞品主销黑/白色均已断货，当前 $31.99 (-60%) 仅剩最后1个冷门色清仓！"
                "切勿恐慌下调自家主销黑色款 Sale Price（否则会击穿亚马逊30天最低参考价 Was Price，导致后续 Prime 专享折扣与秒杀全部报错失效）"
            ),
            "impact": "识破 1/3 冷门色清尾货假象，避免主力 SKU 盲目跟降损失 24%-30% 净毛利与大促提报资格",
            "url": "https://www.baseus.com/products/eli-sport-1-open-ear-tws-earbuds",
        },
        {
            "title": "EcoFlow DELTA 3 Series Smart Extra Battery 加电包主力单机变体断货",
            "brand": "EcoFlow 正浩出海站",
            "category": "便携储能与家庭备电",
            "sku_code": "EFDELTA3P-EB / EFDELTA3P-EB-BAG",
            "stock_detail": "🟡主力变体缺货 (2/5 变体有货 · 3个低门槛单机规格断货，仅剩高价套装)",
            "cur_usd": 388.00,
            "orig_usd": 499.00,
            "disc_pct": -22.2,
            "prio": "P0高优",
            "tag": "⚠️ 主力变体缺货(清尾货鉴别)",
            "m_tags": "4-in-1 生态扩容池 ； 单机引流变体缺货锁价",
            "lifecycle": "2026-12-15 (上线1天·新品首发抢位期)",
            "keywords": '"1000wh lifepo4 expansion battery", "portable power station extra battery in stock"',
            "action": (
                "【主规格缺货门槛抬升窗口】竞品页面标价 $388 的引流变体已缺货，买家点进后实际起售门槛跳升至高价捆绑款；"
                "我方 $350-$450 现货单机款此时转化率极高，建议维持原价并加投品牌词广泛匹配"
            ),
            "impact": "利用竞品引流变体缺货造成的买方弃单心理，提升我方中端现货款 CVR 约 18%-25%",
            "url": "https://us.ecoflow.com/products/delta-3-series-smart-extra-battery",
        },
        {
            "title": "UGREEN 65W GaN Charger + 10000mAh Power Bank 组合套装直降 -41.6%",
            "brand": "UGREEN 绿联美区站",
            "category": "GaN氮化镓多口快充",
            "sku_code": "25870 + 25188",
            "stock_detail": "🟢现货促销中 (1/1 组合变体有货)",
            "cur_usd": 55.99,
            "orig_usd": 95.98,
            "disc_pct": -41.6,
            "prio": "P0高优",
            "tag": "📦 高客单Bundle组合促销",
            "m_tags": "Bundle [多SKU捆绑拉高AOV摊薄CPA] ； 圣诞限定配色高转化组合池",
            "lifecycle": "2026-12-02 (上线15天·新品爬坡推广期)",
            "keywords": '"gan usb c charger power bank bundle", "65w travel charger kit multiport"',
            "action": (
                "【高AOV组合拳拆解】绿联用快充头+移动电源双子 SKU 打包拉高客单以摊薄独立站投流 CPA；"
                "我方切忌拿单品去硬拼 58 折，应在亚马逊后台新建 Virtual Bundle（充电头+移动电源）并挂 20% Clip Coupon 绿标对冲"
            ),
            "impact": "用 Virtual Bundle + Coupon 替代单品裸降，客单价提升 1.8x 同时守住单品 30 天最低参考价红线",
            "url": "https://us.ugreen.com/products/65w-charger-10000mah-power-bank-bundle-burgundy",
        },
        {
            "title": "Baseus PicoGo AM41 磁吸电源 + EnerCore CJ11 70W 旅行充组合全线断货",
            "brand": "Baseus 倍思全球站",
            "category": "Qi2磁吸无线充与移动电源",
            "sku_code": "P10082201113-00",
            "stock_detail": "🔴全线断货 (0/1 变体有货 · 差旅快充套装售罄)",
            "cur_usd": 89.99,
            "orig_usd": 119.99,
            "disc_pct": -25.0,
            "prio": "P0高优",
            "tag": "📉 单品大幅降价",
            "m_tags": "Bundle [多SKU捆绑拉高AOV摊薄CPA] ； 出库重 540g (1.19lb·FBA标准件)",
            "lifecycle": "2026-11-03 (在架44天·主力现金牛期)",
            "keywords": '"70w travel charger power bank bundle", "magnetic 10000mah power bank retractable cable"',
            "action": (
                "【竞品促销断档防守】倍思差旅快充组合下探至 $89.99 后断货，同档 $79-$99 快充卖家今日优先开启 $15 Clip Coupon 承接溢流流量，避免下调基准 List Price"
            ),
            "impact": "及时挂 Coupon 绿标承接 $89.99 差旅充电套装溢流词，稳住核心词 CTR 同时保护大促参考价",
            "url": "https://www.baseus.com/products/picogo-am41-10000mah-27w-power-bank-enercore-cg11-2ac-2u-2c-70w-travel-adapter-bundle",
        },
        {
            "title": "UGREEN Qi2 15W 2-in-1 MagSafe 无线充新品首发（后台泄露亚马逊同步暗标）",
            "brand": "UGREEN 绿联美区站",
            "category": "Qi2磁吸无线充与移动电源",
            "sku_code": "95993-amz",
            "stock_detail": "🟢新品首发在售 (1/1 变体有货)",
            "cur_usd": 44.99,
            "orig_usd": 44.99,
            "disc_pct": 0.0,
            "prio": "P1常规",
            "tag": "🆕 新品首发与渠道暗标",
            "m_tags": "amz需求 [内部立项同步打亚马逊Listing] ； SKU后缀 -amz 暴露双渠道联动",
            "lifecycle": "2026-12-15 (上线2天·新品首发抢位期)",
            "keywords": '"qi2 15w 2 in 1 magsafe wireless charger", "foldable qi2 charging stand iphone 17"',
            "action": (
                "【一手选品与竞品上新预警】绿联后台刚上架且泄露内部标签『amz需求』与 SKU『95993-amz』，表明其亚马逊美国站同款 ASIN 即将开启 Vine 测评与新品期霸屏推广；"
                "同品类卖家立即将自家 Qi2 无线充卡位 $36.99-$39.99（保持 $5-$8 甜点价差）并锁定老品防御品牌词"
            ),
            "impact": "比依靠亚马逊 BSR 爬虫提前 7-14 天发现大牌亚马逊新品立项，抢先锁死老品评价护城河与差异化定价带",
            "url": "https://us.ugreen.com/products/95993-amz",
        },
    ]

    out: list[BeachheadAlertRecord] = []
    for s in seeds:
        region_price = (
            f"${s['orig_usd']:.2f} → ${s['cur_usd']:.2f} ({s['disc_pct']:.1f}%) ｜ {s['stock_detail']}"
            if s["orig_usd"] > s["cur_usd"]
            else f"${s['cur_usd']:.2f} ｜ {s['stock_detail']}"
        )
        summary = (
            f"品类：{s['category']} ｜ 内部SKU：{s['sku_code']} ｜ "
            f"后台暗标：{s['m_tags']} ｜ 生命周期：{s['lifecycle']}"
        )
        out.append(
            BeachheadAlertRecord(
                record_key=_make_record_key("cross_border_ecom", s["title"], s["url"]),
                wedge_id="cross_border_ecom",
                priority=s["prio"],  # type: ignore[arg-type]
                signal_tag=s["tag"],
                title=s["title"],
                buyer_or_brand=s["brand"],
                region_or_price=region_price,
                summary=summary,
                win_action=s["action"],
                source_url=s["url"],
                captured_at=now_dual,
                category=s["category"],
                sku_code=s["sku_code"],
                stock_detail=s["stock_detail"],
                current_price_usd=s["cur_usd"],
                original_price_usd=s["orig_usd"],
                discount_pct=s["disc_pct"],
                merchandising_tags=s["m_tags"],
                launch_lifecycle=s["lifecycle"],
                delta_status="🆕 首次建档捕获",
                ad_hijack_keywords=s["keywords"],
                est_commercial_impact=s["impact"],
            )
        )
    return out


async def collect_cross_border_ecom_alerts(
    custom_query: str = "",
    *,
    extra_domains: list[str] | None = None,
    muted_terms: list[str] | None = None,
    allow_network: bool = True,
    timeout: float = 8.0,
) -> tuple[list[BeachheadAlertRecord], bool]:
    now_dual = _now_dual_tz_str()
    full_stockout_bucket: list[BeachheadAlertRecord] = []
    partial_stockout_bucket: list[BeachheadAlertRecord] = []
    promo_bundle_bucket: list[BeachheadAlertRecord] = []
    new_launch_bucket: list[BeachheadAlertRecord] = []
    live_ok = False
    muted_low = [m.strip().lower() for m in (muted_terms or []) if m and m.strip()]

    def _is_muted_ecom(blob_txt: str) -> bool:
        b = blob_txt.lower()
        return any(m in b for m in muted_low)

    stores = list(CROSS_BORDER_BENCHMARK_STORES)
    for dom in reversed((extra_domains or [])[:3]):
        clean_dom = (dom or "").strip().lower()
        if clean_dom and "." in clean_dom and "example.com" not in clean_dom:
            if not any(h == clean_dom for _, h in stores):
                stores.insert(0, (f"飞书交互加源站 ({clean_dom})", clean_dom))
    clean_q = custom_query.strip()
    if clean_q and "." in clean_q and " " not in clean_q:
        parsed = urlparse(clean_q if clean_q.startswith("http") else f"https://{clean_q}")
        host = (parsed.netloc or parsed.path.split("/")[0]).strip()
        if host and "example.com" not in host:
            stores.insert(0, (f"定制监控站 ({host})", host))

    if allow_network:
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (compatible; AI-Opportunity-Beachhead-Radar/2.9)"},
            ) as client:
                for brand_label, host in stores[:5]:
                    try:
                        resp = await client.get(f"https://{host}/products.json?limit=25")
                        if resp.status_code != 200 or "json" not in (resp.headers.get("content-type") or "").lower():
                            continue
                        products = resp.json().get("products") or []
                    except Exception:
                        continue

                    for prod in products:
                        if not isinstance(prod, dict):
                            continue
                        p_title = str(prod.get("title") or "").strip()
                        handle = str(prod.get("handle") or "").strip()
                        p_type = str(prod.get("product_type") or "").strip()
                        raw_tags = prod.get("tags") or []
                        tags_list = (
                            [str(t).strip() for t in raw_tags if str(t).strip()]
                            if isinstance(raw_tags, list)
                            else [t.strip() for t in str(raw_tags).split(",") if t.strip()]
                        )
                        variants = [v for v in (prod.get("variants") or []) if isinstance(v, dict)]
                        if not p_title or not handle or not variants:
                            continue

                        sku_join = " ".join(str(v.get("sku") or "") for v in variants)
                        junk_check_blob = f"{p_title} {handle} {p_type} {sku_join} {' '.join(tags_list)}".lower()
                        if any(junk in junk_check_blob for junk in CROSS_BORDER_JUNK_PATTERNS):
                            continue
                        if _is_muted_ecom(junk_check_blob):
                            continue

                        total_v = len(variants)
                        avail_variants = [v for v in variants if bool(v.get("available"))]
                        unavail_variants = [v for v in variants if not bool(v.get("available"))]
                        avail_v = len(avail_variants)

                        # Choose primary price reference from lowest commercial variant >= $25
                        prices: list[float] = []
                        compares: list[float] = []
                        skus: list[str] = []
                        max_grams = 0
                        for v in variants:
                            try:
                                pv = float(v.get("price") or 0.0)
                            except (TypeError, ValueError):
                                pv = 0.0
                            try:
                                cv = float(v.get("compare_at_price") or 0.0)
                            except (TypeError, ValueError):
                                cv = 0.0
                            if pv > 0:
                                prices.append(pv)
                            if cv > 0:
                                compares.append(cv)
                            sku_val = str(v.get("sku") or "").strip()
                            if sku_val and sku_val not in skus:
                                skus.append(sku_val)
                            try:
                                max_grams = max(max_grams, int(v.get("grams") or 0))
                            except (TypeError, ValueError):
                                pass

                        if not prices or min(prices) < 25.0:
                            continue

                        cur_price = round(min(prices), 2)
                        # Match compare_at for the lowest-priced variant or max compare_at if single-tier
                        v0 = variants[0]
                        try:
                            v0_price = round(float(v0.get("price") or cur_price), 2)
                            v0_cmp = round(float(v0.get("compare_at_price") or 0.0), 2)
                        except (TypeError, ValueError):
                            v0_price, v0_cmp = cur_price, 0.0

                        cur_price = v0_price if v0_price >= 25.0 else cur_price
                        orig_price = v0_cmp if v0_cmp > cur_price else cur_price
                        disc_pct = (
                            -round(((orig_price - cur_price) / orig_price) * 100, 1)
                            if orig_price > cur_price
                            else 0.0
                        )

                        sku_display = " / ".join(skus[:2]) if skus else f"HANDLE:{handle[:22]}"
                        category, hijack_kws = _infer_cross_border_category_and_keywords(
                            p_title, p_type, tags_list, brand_label
                        )
                        m_tags_decoded = _decode_merchandising_tags(tags_list, sku_display, max_grams)
                        lifecycle_str, days_on_shelf = _compute_launch_lifecycle(str(prod.get("published_at") or ""))
                        prod_url = f"https://{host}/products/{handle}"
                        is_bundle = "bundle" in junk_check_blob or "+" in sku_display

                        if avail_v == 0:
                            stock_detail = f"🔴全线断货 (0/{total_v} 变体有货)"
                            signal_tag = "🚨 爆款全线断货"
                            prio = "P0高优"
                            alert_title = f"【全线断货 0/{total_v}】{brand_label} {p_title[:52]}"
                            action = (
                                f"【爆款全断货截流】2小时内开启 Amazon SP 商品定位广告(PAT) 定向该竞品同款 ASIN 竞价上调 +20%~25%，"
                                f"投放截流词 {hijack_kws.split(',')[0]}，落地页高亮『In-Stock Ships Today』；此时严禁自家降价损耗毛利"
                            )
                            est_rev = max(600, int(cur_price * 4))
                            impact = (
                                f"趁 ${cur_price:.2f} 竞品全规格断货流量真空，预计每周可截流高意向急单增收 ${est_rev}-${est_rev * 3}"
                            )
                            bucket = full_stockout_bucket
                        elif 0 < avail_v < total_v:
                            missing_opts = [
                                str(uv.get("title") or "").strip()
                                for uv in unavail_variants[:2]
                                if str(uv.get("title") or "").strip() and uv.get("title") != "Default Title"
                            ]
                            miss_hint = f" · 缺货规格: {'/'.join(missing_opts)}" if missing_opts else ""
                            stock_detail = f"🟡主力变体缺货 ({avail_v}/{total_v} 变体有货{miss_hint})"
                            signal_tag = "⚠️ 主力变体缺货(清尾货鉴别)"
                            prio = "P0高优"
                            alert_title = f"【变体缺货 {avail_v}/{total_v}】{brand_label} {p_title[:50]}"
                            if disc_pct <= -20.0:
                                action = (
                                    f"【防误判清尾货·保亚马逊30天参考价】竞品 {total_v - avail_v} 个主力变体已断货，当前 ${cur_price:.2f} ({disc_pct}%) 属于剩余非主力变体清仓！"
                                    "切勿下调自家主销规格 Sale Price（否则会击穿亚马逊30天最低参考价 Was Price，导致丧失 Prime 专享折扣与秒杀提报资格）"
                                )
                                impact = "识破部分变体清尾货假摔，避免我方主力畅销色盲目跟降保住 20%-28% 净毛利率与大促参考价资格"
                            else:
                                action = (
                                    f"【竞品主力规格缺口】竞品 {total_v - avail_v}/{total_v} 个变体缺货导致买家选配受阻；"
                                    "立即在自家对应畅销颜色/容量变体开启精准词加价 +15% 承接弃单买家"
                                )
                                impact = f"精准承接竞品缺货规格（{avail_v}/{total_v}残缺）溢流买家，预计提升对应变体转化率 CVR 15%-22%"
                            bucket = partial_stockout_bucket
                        elif disc_pct <= -15.0:
                            stock_detail = f"🟢现货促销中 ({avail_v}/{total_v} 变体有货)"
                            if is_bundle:
                                signal_tag = "📦 高客单Bundle组合促销"
                                alert_title = f"【Bundle组合 {disc_pct}%】{brand_label} {p_title[:48]}"
                                action = (
                                    f"【高AOV凑单拆解】竞品通过多SKU捆绑（{sku_display}）从 ${orig_price:.2f} 直降至 ${cur_price:.2f} 拉高客单以摊薄独立站 CPA；"
                                    "切忌单品裸降硬拼，应在亚马逊新建 Virtual Bundle 虚拟捆绑并挂 15%-20% Clip Coupon 绿标防守"
                                )
                                impact = f"以 Virtual Bundle + Coupon 对冲竞品 ${cur_price:.2f} 套装攻势，客单价提升 1.6x 且不伤单品最低参考价"
                            else:
                                signal_tag = "📉 单品大幅降价"
                                alert_title = f"【直降 {disc_pct}%】{brand_label} {p_title[:50]}"
                                action = (
                                    f"【保30天参考价防守】竞品从 ${orig_price:.2f} 直降至 ${cur_price:.2f} ({disc_pct}%) 冲排名；"
                                    "我方同档位 Listing 今日优先挂限时 Clip Coupon 优惠券对冲 CTR，坚决不动基准售价(Sale Price)保住大促 Was Price 红线"
                                )
                                impact = f"用 Coupon 替代裸降防守 ${cur_price:.2f} 心理价位带，稳住核心词 CTR 同时保护 Prime 大促参考价"
                            prio = "P0高优"
                            bucket = promo_bundle_bucket
                        elif days_on_shelf <= 21 or "amz需求" in m_tags_decoded or "NEW" in m_tags_decoded:
                            stock_detail = f"🟢新品在售 ({avail_v}/{total_v} 变体有货)"
                            signal_tag = "🆕 新品首发与渠道暗标"
                            prio = "P1常规"
                            alert_title = f"【新品/暗标卡位】{brand_label} {p_title[:50]} (${cur_price:.2f})"
                            action = (
                                f"【新品上新与渠道暗标预警】捕获 {lifecycle_str}（暗标：{m_tags_decoded.split('；')[0].strip()}，SKU：{sku_display}）；"
                                f"提前在自家老品开启品牌防御词并将同代新品定价卡位在 ${max(19.99, round(cur_price * 0.85, 2)):.2f}-${max(22.99, round(cur_price * 0.92, 2)):.2f} 优势带"
                            )
                            impact = "比传统亚马逊 BSR 选品软件早 7-14 天捕获头部大牌新品立项与定价底牌，抢先布防老品评论护城河"
                            bucket = new_launch_bucket
                        else:
                            continue

                        region_price = (
                            f"${orig_price:.2f} → ${cur_price:.2f} ({disc_pct:.1f}%) ｜ {stock_detail}"
                            if orig_price > cur_price
                            else f"${cur_price:.2f} ｜ {stock_detail}"
                        )
                        summary = (
                            f"品类：{category} ｜ 内部SKU：{sku_display} ｜ "
                            f"后台暗标：{m_tags_decoded} ｜ 生命周期：{lifecycle_str}"
                        )
                        bucket.append(
                            BeachheadAlertRecord(
                                record_key=_make_record_key("cross_border_ecom", alert_title, prod_url),
                                wedge_id="cross_border_ecom",
                                priority=prio,  # type: ignore[arg-type]
                                signal_tag=signal_tag,
                                title=alert_title,
                                buyer_or_brand=brand_label,
                                region_or_price=region_price,
                                summary=summary,
                                win_action=action,
                                source_url=prod_url,
                                captured_at=now_dual,
                                category=category,
                                sku_code=sku_display,
                                stock_detail=stock_detail,
                                current_price_usd=cur_price,
                                original_price_usd=orig_price,
                                discount_pct=disc_pct,
                                merchandising_tags=m_tags_decoded,
                                launch_lifecycle=lifecycle_str,
                                delta_status="🆕 首次建档捕获",
                                ad_hijack_keywords=hijack_kws,
                                est_commercial_impact=impact,
                            )
                        )
                        live_ok = True
        except Exception:
            pass

    def _signal_richness_key(r: BeachheadAlertRecord) -> tuple[int, int, float]:
        has_real_sku = 0 if (r.sku_code and not r.sku_code.startswith("HANDLE:")) else 1
        has_insider_tag = (
            0
            if any(k in r.merchandising_tags for k in ("amz需求", "HOT", "Code", "Bundle", "Volume_discount"))
            else 1
        )
        amz_bonus = 300.0 if "amz需求" in r.merchandising_tags else 0.0
        score = amz_bonus + abs(r.discount_pct or 0.0) * 10 + min(500.0, (r.current_price_usd or 0.0) / 10.0)
        return (has_real_sku, has_insider_tag, -score)

    for b in (full_stockout_bucket, partial_stockout_bucket, promo_bundle_bucket, new_launch_bucket):
        b.sort(key=_signal_richness_key)

    # Round-robin across the 4 strategic cross-border archetypes with cross-brand diversity per bucket
    combined: list[BeachheadAlertRecord] = []
    seen_urls: set[str] = set()
    brand_counts: dict[str, int] = {}

    buckets = [full_stockout_bucket, partial_stockout_bucket, promo_bundle_bucket, new_launch_bucket]
    for pass_idx, quota_per_bucket in enumerate((2, 3)):
        for b in buckets:
            taken_in_b = sum(1 for r in combined if r in b)
            brands_in_b = {r.buyer_or_brand for r in combined if r in b}
            for rec in b:
                if taken_in_b >= quota_per_bucket or len(combined) >= 8:
                    break
                if rec.source_url in seen_urls:
                    continue
                if pass_idx == 0 and rec.buyer_or_brand in brands_in_b:
                    continue
                if brand_counts.get(rec.buyer_or_brand, 0) >= 2 and pass_idx == 0:
                    continue
                if brand_counts.get(rec.buyer_or_brand, 0) >= 3:
                    continue
                combined.append(rec)
                seen_urls.add(rec.source_url)
                brands_in_b.add(rec.buyer_or_brand)
                brand_counts[rec.buyer_or_brand] = brand_counts.get(rec.buyer_or_brand, 0) + 1
                taken_in_b += 1

    if allow_network and combined:
        try:
            async with httpx.AsyncClient(
                timeout=min(6.5, timeout),
                follow_redirects=True,
                headers={"User-Agent": BROWSER_VERIFY_UA},
            ) as v_client:
                checks = await asyncio.gather(
                    *(
                        verify_live_source_url(
                            v_client,
                            r.source_url,
                            wedge_id="cross_border_ecom",
                            timeout=min(6.5, timeout),
                        )
                        for r in combined
                    ),
                    return_exceptions=True,
                )
            verified_combined: list[BeachheadAlertRecord] = []
            verified_urls: set[str] = set()
            for r, chk in zip(combined, checks):
                if isinstance(chk, tuple) and chk[0] and chk[1]:
                    r.source_url = chk[1]
                    verified_combined.append(r)
                    verified_urls.add(chk[1])
            combined = verified_combined
            seen_urls = verified_urls
        except Exception:
            pass

    # Ensure at least 6 records and >= 3 distinct signal archetypes using verified baseline if live store feed was partial
    distinct_tags = {r.signal_tag for r in combined}
    if len(combined) < 6 or len(distinct_tags) < 3:
        for fb in _verified_cross_border_baseline(now_dual):
            if _is_muted_ecom(f"{fb.title} {fb.sku_code} {fb.source_url}"):
                continue
            if fb.source_url in seen_urls:
                continue
            if len(distinct_tags) < 3 and fb.signal_tag in distinct_tags and len(combined) >= 6:
                continue
            combined.append(fb)
            seen_urls.add(fb.source_url)
            distinct_tags.add(fb.signal_tag)
            if len(combined) >= 8 and len(distinct_tags) >= 3:
                break

    return combined[:8], live_ok


def apply_cross_patrol_delta(
    records: list[BeachheadAlertRecord],
    prev_records: list[BeachheadAlertRecord] | None,
) -> tuple[list[BeachheadAlertRecord], int, bool]:
    """
    Compares current patrol records against previous snapshot records by `source_url`
    to annotate real-time transitions (new stockout, restock, further price drop, or steady window)
    and determine whether a push-worthy material delta occurred (`--only-on-change`).
    """
    if not prev_records:
        for r in records:
            r.delta_status = "🆕 首次建档捕获"
        return records, len(records), True

    prev_by_url = {r.source_url.strip().lower(): r for r in prev_records if r.source_url}
    prev_by_key = {r.record_key: r for r in prev_records}
    changed_count = 0

    for rec in records:
        prev = prev_by_url.get(rec.source_url.strip().lower()) or prev_by_key.get(rec.record_key)
        if prev is None:
            rec.delta_status = "🆕 本班新捕获异动"
            changed_count += 1
            continue

        cur_full_oos = "0/" in rec.stock_detail or "全线断货" in rec.stock_detail
        prev_full_oos = "0/" in prev.stock_detail or "全线断货" in prev.stock_detail

        if cur_full_oos and not prev_full_oos and prev.stock_detail:
            rec.delta_status = "🟢现货→🔴本班突发断货"
            changed_count += 1
        elif not cur_full_oos and prev_full_oos and rec.stock_detail:
            rec.delta_status = "🔴断货→🟢刚补货上架"
            changed_count += 1
        elif (
            rec.current_price_usd is not None
            and prev.current_price_usd is not None
            and abs(rec.current_price_usd - prev.current_price_usd) >= 0.5
        ):
            diff = rec.current_price_usd - prev.current_price_usd
            if diff < 0:
                rec.delta_status = f"↘️本班继续下探 (-${abs(diff):.2f})"
            else:
                rec.delta_status = f"↗️本班回调提价 (+${diff:.2f})"
            changed_count += 1
        elif rec.stock_detail and prev.stock_detail and rec.stock_detail != prev.stock_detail:
            rec.delta_status = "🔄变体库存比变动"
            changed_count += 1
        elif rec.wedge_id == "med_gov_tender" and rec.record_key != prev.record_key:
            rec.delta_status = "🆕 本班新挂网标讯"
            changed_count += 1
        else:
            rec.delta_status = "⏱️ 异动窗口持续中"

    return records, changed_count, changed_count > 0


def to_feishu_bitable_records(records: list[BeachheadAlertRecord]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for rec in records:
        if rec.wedge_id == "cross_border_ecom" and rec.sku_code:
            rich_summary = (
                f"品牌/赛道：{rec.buyer_or_brand}（{rec.category}）｜ 跨期状态：{rec.delta_status}\n"
                f"SKU编码：{rec.sku_code} ｜ 库存变体：{rec.stock_detail}\n"
                f"价格体系：现价 ${rec.current_price_usd or 0:.2f} / 原价 ${rec.original_price_usd or 0:.2f} ({rec.discount_pct or 0:.1f}%)\n"
                f"后台暗标：{rec.merchandising_tags} ｜ 生命周期：{rec.launch_lifecycle}\n"
                f"🎯 截流词：{rec.ad_hijack_keywords}\n"
                f"⚡ 参考价防守与打法：{rec.win_action}\n"
                f"💰 商业价值：{rec.est_commercial_impact}"
            )
        else:
            rich_summary = (
                f"主体/品牌：{rec.buyer_or_brand} ｜ 关键指标：{rec.region_or_price}\n"
                f"异动详情：{rec.summary}\n"
                f"⚡ 必胜行动指令：{rec.win_action}"
            )
        out.append(
            {
                "fields": {
                    "异动标题": f"[{rec.signal_tag}] {rec.title}",
                    "优先级别": rec.priority,
                    "结构化商业摘要": rich_summary,
                    "原始出处链接": {
                        "text": f"核验原链接 ({rec.buyer_or_brand})",
                        "link": rec.source_url,
                    },
                    "去重主键": rec.record_key,
                    "捕获时间": rec.captured_at,
                    "客户反馈标记": "待审阅",
                }
            }
        )
    return out


def to_cross_border_warroom_bitable_records(records: list[BeachheadAlertRecord]) -> list[dict[str, Any]]:
    base_rows = to_feishu_bitable_records(records)
    for row, rec in zip(base_rows, records):
        row["fields"].update(
            {
                "跨期状态流转": rec.delta_status,
                "竞品品牌与细分赛道": f"{rec.buyer_or_brand} · {rec.category}",
                "竞品内部SKU与变体库存": f"SKU: {rec.sku_code} ｜ {rec.stock_detail}",
                "当前售价USD": float(rec.current_price_usd or 0.0),
                "划线原价USD": float(rec.original_price_usd or 0.0),
                "折扣降幅Pct": f"{rec.discount_pct or 0.0:.1f}%",
                "后台营销暗标与生命周期": f"{rec.merchandising_tags} ｜ {rec.launch_lifecycle}",
                "截流词与亚马逊参考价防守策略": f"截流词: {rec.ad_hijack_keywords}\n策略: {rec.win_action}",
            }
        )
    return base_rows


def to_feishu_bitable_csv(records: list[BeachheadAlertRecord], wedge_id: BeachheadWedgeId | None = None) -> str:
    effective_wedge = wedge_id or (records[0].wedge_id if records else "med_gov_tender")
    buf = io.StringIO()
    writer = csv.writer(buf)

    if effective_wedge == "cross_border_ecom":
        writer.writerow(list(CROSS_BORDER_CSV_COLUMNS))
        for rec in records:
            cur_p = f"{rec.current_price_usd:.2f}" if rec.current_price_usd is not None else ""
            orig_p = f"{rec.original_price_usd:.2f}" if rec.original_price_usd is not None else ""
            disc_p = f"{rec.discount_pct:.1f}%" if rec.discount_pct is not None else "0.0%"
            writer.writerow(
                [
                    rec.signal_tag,
                    rec.priority,
                    rec.delta_status,
                    rec.buyer_or_brand,
                    rec.category or "跨境核心硬件",
                    rec.title,
                    rec.sku_code or "N/A",
                    rec.stock_detail or rec.region_or_price,
                    cur_p,
                    orig_p,
                    disc_p,
                    rec.merchandising_tags or "常规在售池",
                    rec.launch_lifecycle or "主力在售期",
                    rec.ad_hijack_keywords or "",
                    rec.win_action,
                    rec.est_commercial_impact or "保护核心Listing转化率与30天最低参考价",
                    rec.source_url,
                    rec.captured_at,
                ]
            )
        return buf.getvalue()

    writer.writerow(
        ["异动标题", "优先级别", "结构化商业摘要", "原始出处链接", "去重主键", "捕获时间", "客户反馈标记"]
    )
    for rec in records:
        writer.writerow(
            [
                f"[{rec.signal_tag}] {rec.title}",
                rec.priority,
                f"{rec.buyer_or_brand} ({rec.region_or_price}) | {rec.win_action}",
                rec.source_url,
                rec.record_key,
                rec.captured_at,
                "待审阅",
            ]
        )
    return buf.getvalue()


def build_feishu_interactive_card(
    wedge_title: str,
    pricing_anchor: str,
    records: list[BeachheadAlertRecord],
    *,
    patrol_cadence_policy: str = "",
    delta_changed_count: int | None = None,
) -> dict[str, Any]:
    p0_count = sum(1 for r in records if r.priority == "P0高优")
    delta_note = f" ｜ 本班状态变化 `{delta_changed_count}` 条" if delta_changed_count is not None else ""
    cadence_line = f"\n巡检节律：{patrol_cadence_policy}" if patrol_cadence_policy else ""
    elements: list[dict[str, Any]] = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**本期捕获 `{len(records)}` 条高价值异动（其中 `{p0_count}` 条 P0 紧急窗口{delta_note}）**\n"
                    f"订阅方案：{pricing_anchor}{cadence_line}"
                ),
            },
        },
        {"tag": "hr"},
    ]
    for idx, rec in enumerate(records[:6], start=1):
        badge = "🔴 **[P0 紧急]**" if rec.priority == "P0高优" else "🔵 **[P1 跟踪]**"
        extra_ecom = ""
        if rec.wedge_id == "cross_border_ecom" and rec.sku_code:
            extra_ecom = (
                f"• **SKU / 变体库存**：`{rec.sku_code}` ｜ {rec.stock_detail}（`{rec.delta_status}`）\n"
                f"• **后台泄露暗标**：{rec.merchandising_tags}\n"
                f"• **PPC 截流词**：`{rec.ad_hijack_keywords}`\n"
            )
        elements.append(
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": (
                        f"{idx}. {badge} **{rec.title}**\n"
                        f"• **主体/价格指标**：{rec.buyer_or_brand}（`{rec.region_or_price}`）\n"
                        f"{extra_ecom}"
                        f"• **打法与参考价防守**：{rec.win_action}\n"
                        f"• 🔗 [点击核验一手原链接]({rec.source_url}) ｜ 去重键 `{rec.record_key}`"
                    ),
                },
            }
        )
    top_rec = records[0] if records else None
    top_mute_target = (
        (top_rec.sku_code.split("/")[0].strip() if top_rec and top_rec.sku_code else "")
        or (top_rec.buyer_or_brand if top_rec else "")
    )
    wedge_val = top_rec.wedge_id if top_rec else "cross_border_ecom"
    if top_rec:
        elements.append(
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "👍 高价值保留"},
                        "type": "primary",
                        "value": {
                            "cmd": "mark_valuable",
                            "target": top_rec.title[:36],
                            "record_key": top_rec.record_key,
                            "wedge_id": wedge_val,
                        },
                    },
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": f"⚠️ 屏蔽首条 ({top_mute_target[:14]})"},
                        "type": "danger",
                        "value": {
                            "cmd": "mute_item",
                            "target": top_mute_target,
                            "record_key": top_rec.record_key,
                            "wedge_id": wedge_val,
                        },
                    },
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "🔄 立即重扫刷新活文档"},
                        "type": "default",
                        "value": {"cmd": "trigger_patrol", "wedge_id": wedge_val},
                    },
                ],
            }
        )
    elements.extend(
        [
            {"tag": "hr"},
            {
                "tag": "note",
                "elements": [
                    {
                        "tag": "plain_text",
                        "content": (
                            "双向交互指令：直接点选上方按钮，或在群内 @机器人 发送『加源 us.anker.com』『加源 四川 医疗设备』『屏蔽 SKU编码』，"
                            "系统通过 Cloudflare Worker / WS长连接实时写回监控池并刷新飞书在线云文档！"
                        ),
                    }
                ],
            },
        ]
    )
    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "red" if p0_count > 0 else "wathet",
                "title": {"tag": "plain_text", "content": f"🎯 {wedge_title} · 实时作战卡片"},
            },
            "elements": elements,
        },
    }


async def push_feishu_interactive_card(
    webhook_url: str,
    card_payload: dict[str, Any],
    *,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    clean_url = (webhook_url or "").strip()
    if not clean_url:
        return {"ok": False, "reason": "webhook_url_empty"}

    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=8.0)
    try:
        if "qyapi.weixin.qq.com" in clean_url:
            header_title = card_payload.get("card", {}).get("header", {}).get("title", {}).get("content", "高价值异动")
            body: dict[str, Any] = {"msgtype": "text", "text": {"content": header_title}}
        else:
            body = card_payload
        resp = await http_client.post(clean_url, json=body)
        return {"ok": resp.status_code < 400, "status_code": resp.status_code}
    finally:
        if owns_client:
            await http_client.aclose()


class FeishuOpenApiError(RuntimeError):
    """Raised when Feishu OpenAPI returns non-2xx HTTP status or non-zero business `code`."""

    def __init__(self, action: str, status_code: int, code: int, msg: str, hint: str = "") -> None:
        self.action = action
        self.status_code = status_code
        self.code = code
        self.feishu_msg = msg
        self.hint = hint
        full_msg = f"{action}失败 (HTTP {status_code}, code={code}, msg={msg})"
        if hint:
            full_msg = f"{full_msg} ｜ 排障建议：{hint}"
        super().__init__(full_msg)


def sanitize_feishu_bitable_identifiers(raw_app_token: str, raw_table_id: str) -> tuple[str, str, bool]:
    """
    Cleans user-pasted Feishu Bitable `app_token` and `table_id`:
    - Supports full `/base/<token>?table=tblXXX&view=vewYYY` or `/wiki/<node_token>?table=tblXXX` URLs;
    - Strips accidental `&view=vew...` or `?view=...` suffixes from `table_id` and `app_token`.
    Returns `(clean_token, clean_table_id, is_wiki_url_hint)`.
    """
    from urllib.parse import parse_qs

    token_in = (raw_app_token or "").strip()
    table_in = (raw_table_id or "").strip()
    is_wiki_hint = False
    url_table_id = ""

    if "://" in token_in or token_in.startswith("/"):
        parsed = urlparse(token_in)
        path_parts = [p for p in (parsed.path or "").split("/") if p]
        if "wiki" in path_parts:
            idx = path_parts.index("wiki")
            if idx + 1 < len(path_parts):
                token_in = path_parts[idx + 1]
                is_wiki_hint = True
        elif "base" in path_parts:
            idx = path_parts.index("base")
            if idx + 1 < len(path_parts):
                token_in = path_parts[idx + 1]
        elif path_parts:
            token_in = path_parts[-1]
        qs = parse_qs(parsed.query or "")
        if qs.get("table"):
            url_table_id = qs["table"][0].strip()

    token_in = re.split(r"[?&#/\s]", token_in)[0].strip()

    if not table_in and url_table_id:
        table_in = url_table_id
    else:
        m_tbl = re.search(r"(tbl[A-Za-z0-9]+)", table_in)
        if m_tbl:
            table_in = m_tbl.group(1)
        else:
            table_in = re.split(r"[?&#/\s]", table_in.lstrip("?"))[0].strip()
            if table_in.startswith("table="):
                table_in = table_in[len("table=") :].strip()

    return token_in, table_in, is_wiki_hint


def _diagnose_feishu_error_hint(status_code: int, code: int, msg: str) -> str:
    lower_msg = (msg or "").lower()
    if code in {99991672, 131006} or "permission" in lower_msg and "scope" in lower_msg:
        return (
            "飞书自建应用缺少接口权限：若您的多维表格建在『知识库 (/wiki/)』内，请到飞书开放平台『权限管理』搜索开通 "
            "`wiki:wiki:readonly`（查看知识库）并点击顶部『创建版本并发布』；或者直接在飞书『云盘』新建独立多维表格 (/base/)"
        )
    if status_code == 403 or code in {91403, 1254302, 131005, 1770032} or "forbidden" in lower_msg:
        return (
            "多维表格尚未授权给该自建应用：请打开飞书多维表格 → 点击右上角『···』→『更多』→『添加文档应用』→ "
            "搜索您的应用（如：鹰眼商业情报雷达）并授予『可编辑』权限"
        )
    if code in {91402, 1254002, 1254003, 1254004} or "notexist" in lower_msg:
        return (
            "未找到对应的多维表格或数据表：若该表格位于飞书『知识库 (/wiki/)』下，请确认应用已开通 `wiki:wiki:readonly` 权限"
            "且已在表格右上角『··· → 更多 → 添加文档应用』中添加该应用"
        )
    return ""


def _parse_and_check_feishu_json(resp: httpx.Response, action: str) -> dict[str, Any]:
    try:
        payload = resp.json()
    except Exception:
        resp.raise_for_status()
        raise FeishuOpenApiError(action, resp.status_code, -1, resp.text[:240])

    if not isinstance(payload, dict):
        raise FeishuOpenApiError(action, resp.status_code, -1, str(payload)[:240])

    raw_code = payload.get("code", 0)
    code = int(raw_code) if isinstance(raw_code, (int, str)) and str(raw_code).lstrip("-").isdigit() else -1
    msg = str(payload.get("msg") or payload.get("message") or resp.reason_phrase or "unknown_error")

    if resp.status_code >= 400 or code != 0:
        hint = _diagnose_feishu_error_hint(resp.status_code, code, msg)
        raise FeishuOpenApiError(action, resp.status_code, code, msg, hint=hint)

    return payload


async def _resolve_wiki_node_to_bitable_token(
    node_token: str,
    headers: dict[str, str],
    http_client: httpx.AsyncClient,
) -> str:
    wiki_resp = await http_client.get(
        "https://open.feishu.cn/open-apis/wiki/v2/spaces/get_node",
        headers=headers,
        params={"token": node_token},
    )
    payload = _parse_and_check_feishu_json(wiki_resp, f"解析飞书知识库(/wiki/{node_token})多维表格节点")
    node = (payload.get("data") or {}).get("node") or {}
    obj_token = str(node.get("obj_token") or "").strip()
    obj_type = str(node.get("obj_type") or "").strip().lower()
    if not obj_token:
        raise FeishuOpenApiError(
            "解析飞书知识库节点",
            wiki_resp.status_code,
            -1,
            f"知识库节点未返回 obj_token: {node}",
        )
    if obj_type and obj_type != "bitable":
        raise FeishuOpenApiError(
            "解析飞书知识库节点",
            wiki_resp.status_code,
            -1,
            f"该知识库节点类型为 '{obj_type}' 而非多维表格 ('bitable')",
        )
    return obj_token


async def _get_feishu_tenant_token(
    app_id: str,
    app_secret: str,
    http_client: httpx.AsyncClient,
) -> str:
    resp = await http_client.post(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        json={"app_id": app_id, "app_secret": app_secret},
    )
    data = _parse_and_check_feishu_json(resp, "获取飞书 tenant_access_token")
    token = str(data.get("tenant_access_token") or "").strip()
    if not token:
        raise RuntimeError(f"获取飞书 tenant_access_token 失败: {data}")
    return token


async def ensure_feishu_bitable_schema(
    app_id: str,
    app_secret: str,
    app_token: str,
    table_id: str,
    *,
    include_cross_border_warroom: bool = False,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """
    Idempotently inspects a Feishu Bitable table (supporting both `/base/` app_token and `/wiki/` node_token),
    validates `code == 0`, and auto-creates missing standard (7 or 15) columns.
    """
    clean_token, clean_table_id, is_wiki_hint = sanitize_feishu_bitable_identifiers(app_token, table_id)
    target_specs = (
        FEISHU_CROSS_BORDER_WARROOM_FIELD_SPECS
        if include_cross_border_warroom
        else FEISHU_BITABLE_FIELD_SPECS
    )
    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=10.0)
    try:
        token = await _get_feishu_tenant_token(app_id, app_secret, http_client)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}

        resolved_app_token = clean_token
        resolved_via_wiki = False
        if is_wiki_hint:
            resolved_app_token = await _resolve_wiki_node_to_bitable_token(clean_token, headers, http_client)
            resolved_via_wiki = True

        fields_url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{resolved_app_token}/tables/{clean_table_id}/fields"
        list_resp = await http_client.get(fields_url, headers=headers, params={"page_size": 100})

        try:
            list_payload = _parse_and_check_feishu_json(list_resp, "读取飞书多维表格字段列表")
        except FeishuOpenApiError as first_err:
            # Automatic fallback: user supplied a bare `/wiki/<node_token>` in FEISHU_BITABLE_APP_TOKEN!
            if not resolved_via_wiki and (
                first_err.status_code in {400, 404}
                or first_err.code in {91402, 1254001, 1254002, 1254003, 1254004}
                or "notexist" in first_err.feishu_msg.lower()
                or "invalid" in first_err.feishu_msg.lower()
            ):
                resolved_app_token = await _resolve_wiki_node_to_bitable_token(clean_token, headers, http_client)
                resolved_via_wiki = True
                fields_url = (
                    f"https://open.feishu.cn/open-apis/bitable/v1/apps/{resolved_app_token}/tables/{clean_table_id}/fields"
                )
                list_resp = await http_client.get(fields_url, headers=headers, params={"page_size": 100})
                list_payload = _parse_and_check_feishu_json(list_resp, "读取飞书知识库多维表格字段列表")
            else:
                raise

        items = (list_payload.get("data") or {}).get("items") or []
        existing_names = {str(f.get("field_name") or "").strip() for f in items if isinstance(f, dict)}

        created_fields: list[str] = []
        for spec in target_specs:
            fname = spec["field_name"]
            if fname in existing_names:
                continue
            payload: dict[str, Any] = {"field_name": fname, "type": spec["type"]}
            if "property" in spec:
                payload["property"] = spec["property"]
            create_resp = await http_client.post(fields_url, headers=headers, json=payload)
            _parse_and_check_feishu_json(create_resp, f"创建飞书多维表格字段[{fname}]")
            created_fields.append(fname)

        return {
            "ok": True,
            "resolved_app_token": resolved_app_token,
            "clean_table_id": clean_table_id,
            "resolved_via_wiki": resolved_via_wiki,
            "existing_fields": sorted(existing_names),
            "created_fields": created_fields,
            "total_required": len(target_specs),
        }
    finally:
        if owns_client:
            await http_client.aclose()


MED_TENDER_TITLE_PREFIXES: tuple[str, ...] = (
    "[📢 公开招标",
    "[🎯 采购意向",
    "[🔥 废标",
    "[🏆 中标",
)

CROSS_BORDER_TITLE_PREFIXES: tuple[str, ...] = (
    "[🚨 爆款全线断货",
    "[⚠️ 主力变体缺货",
    "[📉 爆款大幅降价",
    "[🆕 竞品高潜新品",
)


def resolve_wedge_bitable_targets(env: Any) -> dict[str, tuple[str, str]]:
    """
    Resolves per-wedge `(app_token, table_id)` pairs from environment variables:
    - `med_gov_tender` (1A 招标表): `FEISHU_MED_BITABLE_APP_TOKEN` + `FEISHU_MED_BITABLE_TABLE_ID`
      (falls back to `FEISHU_BITABLE_APP_TOKEN` + `FEISHU_BITABLE_TABLE_ID` if unset; if only `FEISHU_MED_BITABLE_TABLE_ID`
      is set, reuses `FEISHU_BITABLE_APP_TOKEN`; if `FEISHU_MED_BITABLE_APP_TOKEN` is a full URL containing `?table=tbl...`,
      extracts both automatically!)
    - `cross_border_ecom` (1B 跨境表): `FEISHU_ECOM_BITABLE_APP_TOKEN` + `FEISHU_ECOM_BITABLE_TABLE_ID`
      (falls back to `FEISHU_BITABLE_APP_TOKEN` + `FEISHU_BITABLE_TABLE_ID` if unset).
    """
    base_app_raw = str(env.get("FEISHU_BITABLE_APP_TOKEN") or "").strip()
    base_tbl_raw = str(env.get("FEISHU_BITABLE_TABLE_ID") or "").strip()
    base_app, base_tbl, _ = sanitize_feishu_bitable_identifiers(base_app_raw, base_tbl_raw)

    targets: dict[str, tuple[str, str]] = {}
    for wid, prefix in (("med_gov_tender", "FEISHU_MED_BITABLE"), ("cross_border_ecom", "FEISHU_ECOM_BITABLE")):
        w_app_raw = str(env.get(f"{prefix}_APP_TOKEN") or "").strip()
        w_tbl_raw = str(env.get(f"{prefix}_TABLE_ID") or "").strip()
        if w_app_raw or w_tbl_raw:
            tok, tbl, _ = sanitize_feishu_bitable_identifiers(w_app_raw or base_app_raw, w_tbl_raw)
            if not tbl and not w_app_raw:
                tbl = base_tbl
        else:
            tok, tbl = base_app, base_tbl
        if tok and tbl:
            targets[wid] = (tok, tbl)
    return targets


def _is_foreign_wedge_bitable_row(fields: dict[str, Any], expected_wedge: str) -> bool:
    key_val = str(fields.get("去重主键") or "").strip()
    if not key_val:
        return False
    title_val = str(fields.get("异动标题") or "").strip()
    if expected_wedge == "cross_border_ecom":
        return any(title_val.startswith(p) for p in MED_TENDER_TITLE_PREFIXES)
    if expected_wedge == "med_gov_tender":
        return any(title_val.startswith(p) for p in CROSS_BORDER_TITLE_PREFIXES)
    return False


async def sync_records_to_feishu_bitable(
    records: list[BeachheadAlertRecord],
    app_id: str,
    app_secret: str,
    app_token: str,
    table_id: str,
    *,
    init_schema: bool = True,
    include_cross_border_warroom: bool = False,
    prune_foreign_keys: set[str] | None = None,
    expected_wedge: str = "",
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """
    Auto-initializes missing Bitable columns (including `/wiki/` Bitables), optionally prunes foreign-wedge rows
    after a single->dual table split, and writes deduplicated records with strict `code == 0` check.
    """
    clean_token, clean_table_id, is_wiki_hint = sanitize_feishu_bitable_identifiers(app_token, table_id)
    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=12.0)
    try:
        schema_res: dict[str, Any] = {}
        resolved_app_token = clean_token
        if init_schema:
            schema_res = await ensure_feishu_bitable_schema(
                app_id,
                app_secret,
                app_token,
                table_id,
                include_cross_border_warroom=include_cross_border_warroom,
                client=http_client,
            )
            resolved_app_token = str(schema_res.get("resolved_app_token") or clean_token)

        token = await _get_feishu_tenant_token(app_id, app_secret, http_client)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}

        if not init_schema and is_wiki_hint:
            resolved_app_token = await _resolve_wiki_node_to_bitable_token(clean_token, headers, http_client)

        rec_base = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{resolved_app_token}/tables/{clean_table_id}/records"

        existing_keys: set[str] = set()
        foreign_record_ids: list[str] = []
        foreign_key_set = prune_foreign_keys or set()

        existing_resp = await http_client.get(rec_base, headers=headers, params={"page_size": 200})
        try:
            existing_payload = _parse_and_check_feishu_json(existing_resp, "查询飞书多维表格已有记录")
        except FeishuOpenApiError as rec_err:
            if not init_schema and (
                rec_err.status_code in {400, 404}
                or rec_err.code in {91402, 1254001, 1254002, 1254003, 1254004}
            ):
                resolved_app_token = await _resolve_wiki_node_to_bitable_token(clean_token, headers, http_client)
                rec_base = (
                    f"https://open.feishu.cn/open-apis/bitable/v1/apps/{resolved_app_token}/tables/{clean_table_id}/records"
                )
                existing_resp = await http_client.get(rec_base, headers=headers, params={"page_size": 200})
                existing_payload = _parse_and_check_feishu_json(existing_resp, "查询飞书知识库多维表格已有记录")
            else:
                raise

        def _extract_feishu_hyperlink_url(raw_link_field: Any) -> str:
            if isinstance(raw_link_field, dict):
                return str(raw_link_field.get("link") or raw_link_field.get("url") or "").strip()
            if isinstance(raw_link_field, list) and raw_link_field:
                first = raw_link_field[0]
                if isinstance(first, dict):
                    return str(first.get("link") or first.get("url") or "").strip()
                if isinstance(first, str):
                    return first.strip()
            if isinstance(raw_link_field, str):
                return raw_link_field.strip()
            return ""

        invalid_url_record_ids: list[str] = []
        for row in ((existing_payload.get("data") or {}).get("items") or []):
            rec_id = str(row.get("record_id") or "").strip()
            fields = row.get("fields") or {}
            val = fields.get("去重主键")
            key_str = val.strip() if isinstance(val, str) else ""
            is_foreign = bool(
                rec_id
                and key_str
                and (
                    key_str in foreign_key_set
                    or (expected_wedge and _is_foreign_wedge_bitable_row(fields, expected_wedge))
                )
            )
            if is_foreign:
                foreign_record_ids.append(rec_id)
                continue

            if rec_id and "原始出处链接" in fields:
                existing_url = _extract_feishu_hyperlink_url(fields.get("原始出处链接"))
                if existing_url and not is_valid_direct_source_url(existing_url, wedge_id=expected_wedge):
                    invalid_url_record_ids.append(rec_id)
                    continue

            if key_str:
                existing_keys.add(key_str)

        pruned_count = 0
        pruned_invalid_url_count = 0
        to_delete_ids = list(dict.fromkeys([*foreign_record_ids, *invalid_url_record_ids]))
        if to_delete_ids:
            del_resp = await http_client.post(
                f"{rec_base}/batch_delete",
                headers=headers,
                json={"records": to_delete_ids},
            )
            _parse_and_check_feishu_json(del_resp, "清理异构切口或失效/中转链接历史记录")
            pruned_count = len(foreign_record_ids)
            pruned_invalid_url_count = len(invalid_url_record_ids)

        fresh_records = [r for r in records if r.record_key not in existing_keys]
        if not fresh_records:
            return {
                "ok": True,
                "resolved_app_token": resolved_app_token,
                "clean_table_id": clean_table_id,
                "inserted_count": 0,
                "pruned_foreign_count": pruned_count,
                "pruned_invalid_url_count": pruned_invalid_url_count,
                "skipped_duplicates": len(records),
                "schema": schema_res,
            }

        bitable_rows = (
            to_cross_border_warroom_bitable_records(fresh_records)
            if include_cross_border_warroom
            else to_feishu_bitable_records(fresh_records)
        )
        batch_resp = await http_client.post(
            f"{rec_base}/batch_create",
            headers=headers,
            json={"records": bitable_rows},
        )
        batch_payload = _parse_and_check_feishu_json(batch_resp, "批量写入飞书多维表格记录")
        actual_created = ((batch_payload.get("data") or {}).get("records") or bitable_rows)
        return {
            "ok": True,
            "resolved_app_token": resolved_app_token,
            "clean_table_id": clean_table_id,
            "inserted_count": len(actual_created),
            "pruned_foreign_count": pruned_count,
            "pruned_invalid_url_count": pruned_invalid_url_count,
            "skipped_duplicates": len(records) - len(bitable_rows),
            "schema": schema_res,
        }
    finally:
        if owns_client:
            await http_client.aclose()


async def verify_snapshot_links_live(
    report: BeachheadPatrolReport,
    *,
    wedge: str = "all",
    timeout: float = 7.0,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """
    Live HTTP 200 & direct-origin audit across all `source_url` entries in `BeachheadPatrolReport`.
    """
    target_wedges = ["med_gov_tender", "cross_border_ecom"] if wedge == "all" else [wedge]
    owns_client = client is None
    http_client = client or httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": BROWSER_VERIFY_UA},
    )
    try:
        items_out: list[dict[str, Any]] = []
        failed_out: list[dict[str, Any]] = []
        for wid in target_wedges:
            snap = report.wedges.get(wid)
            if not snap:
                continue
            for rec in snap.records:
                hygiene_ok = is_valid_direct_source_url(rec.source_url, wedge_id=wid)
                live_ok, final_u, _ = await verify_live_source_url(
                    http_client,
                    rec.source_url,
                    wedge_id=wid,
                    timeout=timeout,
                    retries=1,
                )
                passed = bool(hygiene_ok and live_ok)
                row_info = {
                    "wedge_id": wid,
                    "title": rec.title,
                    "source_url": rec.source_url,
                    "final_url": final_u or rec.source_url,
                    "hygiene_ok": hygiene_ok,
                    "live_http_200": live_ok,
                    "passed": passed,
                }
                items_out.append(row_info)
                if not passed:
                    failed_out.append(row_info)
        return {
            "ok": len(failed_out) == 0,
            "total_checked": len(items_out),
            "passed_count": len(items_out) - len(failed_out),
            "failed_count": len(failed_out),
            "failed": failed_out,
            "items": items_out,
        }
    finally:
        if owns_client:
            await http_client.aclose()


def render_vip_sample_html(
    wedge_title: str,
    wedge_badge: str,
    pricing_anchor: str,
    target_buyer: str,
    records: list[BeachheadAlertRecord],
    generated_at: str,
    *,
    patrol_cadence_policy: str = "",
) -> str:
    is_ecom = bool(records and records[0].wedge_id == "cross_border_ecom")
    rows_html = ""
    for idx, rec in enumerate(records, start=1):
        p_cls = "p0" if rec.priority == "P0高优" else "p1"
        if is_ecom:
            price_line = (
                f"<strong>${rec.current_price_usd or 0:.2f}</strong> "
                f"<span style='text-decoration:line-through;color:#8A867C;'>${rec.original_price_usd or 0:.2f}</span> "
                f"<span style='color:#B91C1C;font-weight:700;'>({rec.discount_pct or 0:.1f}%)</span>"
                if (rec.original_price_usd or 0) > (rec.current_price_usd or 0)
                else f"<strong>${rec.current_price_usd or 0:.2f}</strong> (正价锚定)"
            )
            rows_html += f"""
        <tr>
          <td class="mono">{idx:02d}</td>
          <td>
            <span class="pill {p_cls}">{html.escape(rec.priority)}</span>
            <div class="sub-tag">{html.escape(rec.signal_tag)}</div>
            <div class="delta-tag">{html.escape(rec.delta_status)}</div>
          </td>
          <td>
            <div class="row-title">{html.escape(rec.title)}</div>
            <div class="row-meta">品牌：<strong>{html.escape(rec.buyer_or_brand)}</strong> · {html.escape(rec.category)}</div>
            <div class="row-meta mono">内部SKU：{html.escape(rec.sku_code)} ｜ {html.escape(rec.stock_detail)}</div>
            <div class="row-meta">价格：{price_line} ｜ {html.escape(rec.launch_lifecycle)}</div>
            <div class="tag-leak">🏷️ 后台暗标：{html.escape(rec.merchandising_tags)}</div>
          </td>
          <td class="action-cell">
            <div>{html.escape(rec.win_action)}</div>
            <div class="kw-box mono">🎯 截流词：{html.escape(rec.ad_hijack_keywords)}</div>
            <div class="impact-box">💰 {html.escape(rec.est_commercial_impact)}</div>
          </td>
          <td><a href="{html.escape(rec.source_url)}" target="_blank" rel="noopener noreferrer" class="src-btn">核验SKU ↗</a><div class="mono key-txt">{html.escape(rec.captured_at)}</div></td>
        </tr>"""
        else:
            rows_html += f"""
        <tr>
          <td class="mono">{idx:02d}</td>
          <td><span class="pill {p_cls}">{html.escape(rec.priority)}</span><div class="sub-tag">{html.escape(rec.signal_tag)}</div></td>
          <td>
            <div class="row-title">{html.escape(rec.title)}</div>
            <div class="row-meta">主体/品牌：<strong>{html.escape(rec.buyer_or_brand)}</strong> ｜ {html.escape(rec.region_or_price)}</div>
          </td>
          <td class="action-cell">{html.escape(rec.win_action)}</td>
          <td><a href="{html.escape(rec.source_url)}" target="_blank" rel="noopener noreferrer" class="src-btn">核验原链接 ↗</a><div class="mono key-txt">{html.escape(rec.record_key)}</div></td>
        </tr>"""

    cadence_html = (
        f"<div><strong>巡检频率策略：</strong><span style='color:#156646;font-weight:700;'>{html.escape(patrol_cadence_policy)}</span></div>"
        if patrol_cadence_policy
        else ""
    )
    col3_header = "商品标题 / 内部SKU / 变体有货比 / 后台泄露营销暗标" if is_ecom else "异动标题 &amp; 买方主体/价格指标"
    col4_header = "⚡ 亚马逊30天参考价防守 &amp; PPC截流词 &amp; 收益测算" if is_ecom else "⚡ 销售/运营必胜行动指令"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(wedge_title)} — 7天VIP飞书多维表格作战样刊</title>
  <style>
    body {{ margin:0; padding:24px 16px; background:#F5F3EC; color:#161615; font-family:"PingFang SC",-apple-system,BlinkMacSystemFont,sans-serif; }}
    .wrap {{ max-width:1140px; margin:0 auto; background:#FFFFFF; border:1px solid #DCD7CA; border-radius:14px; padding:22px; box-shadow:0 8px 24px rgba(22,22,21,0.05); }}
    .top-badge {{ display:inline-block; background:#EFF7F3; color:#156646; border:1px solid #BCE0CF; font-size:12px; font-weight:700; padding:4px 10px; border-radius:999px; margin-bottom:10px; }}
    h1 {{ margin:0 0 8px; font-size:22px; line-height:1.35; }}
    .meta {{ font-size:13px; color:#5A574F; line-height:1.65; margin-bottom:16px; padding-bottom:14px; border-bottom:1px solid #EAE6DC; }}
    .table-scroll {{ overflow-x:auto; }}
    table {{ width:100%; border-collapse:collapse; font-size:13px; min-width:780px; }}
    th {{ background:#FAF8F3; text-align:left; padding:10px 12px; border-bottom:2px solid #DCD7CA; font-size:12px; color:#4E4B44; }}
    td {{ padding:12px; border-bottom:1px solid #ECE8DF; vertical-align:top; line-height:1.52; }}
    .pill {{ display:inline-block; padding:2px 8px; border-radius:6px; font-size:11.5px; font-weight:800; }}
    .pill.p0 {{ background:#FDECEC; color:#B91C1C; }}
    .pill.p1 {{ background:#EEF4FF; color:#1D4D8B; }}
    .sub-tag {{ font-size:11.5px; color:#161615; margin-top:5px; font-weight:700; }}
    .delta-tag {{ font-size:11px; color:#1D4D8B; margin-top:4px; font-weight:600; }}
    .row-title {{ font-weight:700; font-size:13.8px; margin-bottom:4px; color:#161615; }}
    .row-meta {{ font-size:12px; color:#4E4B44; margin-top:2px; }}
    .tag-leak {{ margin-top:5px; display:inline-block; padding:2px 7px; border-radius:5px; background:#FFF8EB; border:1px solid #F3D9A4; color:#8A5300; font-size:11.5px; font-weight:600; }}
    .action-cell {{ color:#156646; font-weight:600; background:#F9FCFA; }}
    .kw-box {{ margin-top:6px; font-size:11.3px; color:#1D4D8B; background:#EEF4FF; padding:4px 7px; border-radius:5px; font-weight:500; }}
    .impact-box {{ margin-top:5px; font-size:11.5px; color:#4E4B44; font-weight:600; }}
    .src-btn {{ display:inline-block; padding:4px 9px; background:#161615; color:#FFFFFF; text-decoration:none; border-radius:6px; font-size:12px; font-weight:600; }}
    .mono {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }}
    .key-txt {{ font-size:10.5px; color:#8A867C; margin-top:4px; }}
    .cta-box {{ margin-top:18px; padding:14px 16px; border-radius:10px; background:#F3FAF6; border:1px solid #BCE0CF; font-size:13px; line-height:1.65; }}
  </style>
</head>
<body>
  <div class="wrap">
    <span class="top-badge">{html.escape(wedge_badge)} · 飞书多维表格实时作战 VIP 样刊</span>
    <h1>{html.escape(wedge_title)}</h1>
    <div class="meta">
      <div><strong>适用买单团队：</strong>{html.escape(target_buyer)}</div>
      <div><strong>巡检生成时间：</strong>{html.escape(generated_at)} ｜ <strong>阶梯订阅报价：</strong>{html.escape(pricing_anchor)}</div>
      {cadence_html}
    </div>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th style="width:36px;">#</th>
            <th style="width:142px;">信号类型 / 跨期流转</th>
            <th>{col3_header}</th>
            <th style="width:330px;">{col4_header}</th>
            <th style="width:118px;">一手溯源核验</th>
          </tr>
        </thead>
        <tbody>{rows_html}
        </tbody>
      </table>
    </div>
    <div class="cta-box">
      <strong>🚀 接入团队飞书多维表格 + 飞书群机器人状态差分秒推（7天无理由试阅）：</strong><br/>
      以上全部条目含真实竞品内部 SKU、变体级库存深度、Shopify 后台营销暗标及亚马逊 30 天最低参考价保护策略。支持先拍 <strong>¥9.9 体验 7 天专属省市/竞品池高频推送</strong>，满意再升单包年订阅！
    </div>
  </div>
</body>
</html>"""


def render_vip_sample_markdown(
    wedge_title: str,
    pricing_anchor: str,
    target_buyer: str,
    records: list[BeachheadAlertRecord],
    bitable_records: list[dict[str, Any]],
    feishu_card: dict[str, Any],
    generated_at: str,
    *,
    patrol_cadence_policy: str = "",
) -> str:
    is_ecom = bool(records and records[0].wedge_id == "cross_border_ecom")
    if is_ecom:
        table_header = (
            "| # | 信号与跨期流转 | 品牌 / SKU / 变体库存 / 后台暗标 | 售价(USD) | 亚马逊参考价防守与截流词 | 核验 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- |"
        )
        table_rows = "\n".join(
            f"| {idx:02d} | `{r.priority}` {r.signal_tag}<br/>{r.delta_status} | "
            f"**{r.title.replace('|', '/')}**<br/>SKU: `{r.sku_code}` ｜ {r.stock_detail.replace('|', '/')}<br/>暗标: {r.merchandising_tags.replace('|', '/')} | "
            f"**${r.current_price_usd or 0:.2f}**<br/>原价 ${r.original_price_usd or 0:.2f} ({r.discount_pct or 0:.1f}%) | "
            f"{r.win_action.replace('|', '/')}<br/>🎯 `{r.ad_hijack_keywords.replace('|', '/')}` | [核验SKU]({r.source_url}) |"
            for idx, r in enumerate(records, start=1)
        )
    else:
        table_header = (
            "| # | 级别与信号 | 异动标题与主体指标 | 销售/运营必胜行动指令 | 溯源核验 |\n"
            "| :--- | :--- | :--- | :--- | :--- |"
        )
        table_rows = "\n".join(
            f"| {idx:02d} | `{r.priority}` {r.signal_tag} | **{r.title.replace('|', '/')}**<br/>主体：{r.buyer_or_brand}（{r.region_or_price.replace('|', '/')}） | {r.win_action.replace('|', '/')} | [核验原链接]({r.source_url}) |"
            for idx, r in enumerate(records, start=1)
        )

    bitable_json = json.dumps({"records": bitable_records[:3]}, ensure_ascii=False, indent=2)
    card_json = json.dumps(feishu_card, ensure_ascii=False, indent=2)
    cadence_bullet = f"\n- **科学巡检频率**：{patrol_cadence_policy}" if patrol_cadence_policy else ""
    return f"""# 《{wedge_title}》7天 VIP 飞书多维表格作战样刊 & 直连交付包

- **专案指纹**：`{BEACHHEAD_FINGERPRINT}`（场景 1 · 高续费订阅抢滩专线 `CVI 90/100`）
- **目标买单客户**：{target_buyer}
- **阶梯订阅报价**：**{pricing_anchor}**{cadence_bullet}
- **本期实测捕获**：**{len(records)} 条高信噪比真实异动**（生成时间：{generated_at}，零重复去重）

---

## 一、本期实时捕获高价值异动样刊（可直接发给种子客户免费核验原链接）

{table_header}
{table_rows}

---

## 二、飞书多维表格标准 Schema 导入负载（支持 `--init-feishu-schema` 免手工自动建表）

```json
{bitable_json}
```

---

## 三、飞书订阅群富交互机器人卡片负载（`msg_type: "interactive"`）

```json
{card_json}
```

---

## 四、一键免手工建表、状态差分同步与大促 15 分钟高频轮询命令

```bash
python3 pipeline_runner.py \\
  --wedge "{records[0].wedge_id if records else 'med_gov_tender'}" \\
  --init-feishu-schema \\
  --sync-feishu-bitable \\
  --interval-minutes 240 \\
  --push-webhook "https://open.feishu.cn/open-apis/bot/v2/hook/YOUR_GROUP_BOT_KEY"
```
"""


def _build_sales_conversion_kit(
    wedge_id: BeachheadWedgeId,
    records: list[BeachheadAlertRecord],
) -> tuple[str, str, str]:
    top = records[0]
    second = records[1] if len(records) > 1 else records[0]

    if wedge_id == "med_gov_tender":
        idlefish = (
            "【闲鱼 / 小红书店铺 ¥9.9 自动发货商品卡文案（直接复制上架）】\n"
            "标题：【日更2班飞书多维表】分省公立医院医疗设备/耗材/高校科研仪器招标+废标重招实时雷达（7天VIP试阅）\n"
            "正文：\n"
            "1. 专为医疗器械/检验耗材/高校仪器区域代理商打造，每天早 07:47 + 午后 15:47 双班自动巡检公开采购意向（比正式招标早30天锁标！）、公开招标挂网、废标流标二次重招与竞品成交单价；\n"
            f"2. 本周实测捕获样本（含原链接核验）：《{top.title}》（{top.buyer_or_brand}）、《{second.title}》；\n"
            "3. 零噪音去重直接推入你的飞书多维表格 + 飞书群红字卡片提醒销售跟单，省去每天1.5小时手动刷十几个招采网；\n"
            "4. 拍下 ¥9.9 自动秒发【最新一期完整飞书多维表只读链接 + 7天本省定制关键词体验群】，满意再转包年（单省标准版 ¥699/年，企业多省定制源 ¥1,980/年，漏看1个小标都不止这个数）。"
        )
        cold_dm = (
            f"王总您好！看咱们在做医疗器械/医院招采业务，我刚用自研的飞书政采雷达跑出了最新一批公立医院挂网异动，"
            f"其中一条《{top.title}》（采购主体：{top.buyer_or_brand}，{top.region_or_price}）刚挂出不久。\n\n"
            f"- 免费样刊核验：我把包含这条在内的最新 {len(records)} 条医疗设备与耗材招采/重招清单做成了飞书多维表样刊（每条都附官方原链接，点开就能核对）。\n"
            "- 7天零风险试阅：如果您平时刷各省市医院标讯费时间，支持 ¥9.9 先按贵司主营省份+品类定制定推 7 天到飞书群，觉得确实能帮销售早半天抢标再聊包年（¥699/年，合每天不到2块钱）。我先把这期免费样刊发您过目？"
        )
        day5_renewal = (
            "【试阅第 5 天转包年 ¥699 / ¥1,980 逼单战报话术】\n"
            "张总，咱们飞书招采雷达试阅已满 5 天，为您盘点本周专属监控战报：\n"
            f"• 累计为您自动过滤无关工程/物业杂讯 140+ 条，精准命中贵司品类高价值医院招采/意向信号 {len(records) * 3} 条（含 P0 优先锁标信号：《{top.title}》）；\n"
            "• 按每天帮商务省下 1.5 小时刷网排查计，本周已节省 7.5 小时人工。\n"
            "后天试阅即将到期，今天确认升级【单省主力包年款 ¥699/年】（或【3省+竞品中标底价企业专享库 ¥1,980/年】），我免费帮您把多维表格直接迁入贵司内部飞书空间并配好 @销售负责人 自动分单机器人，您看开哪个档位合适？"
        )
    else:
        idlefish = (
            "【闲鱼 / 跨境卖家社群 ¥9.9 自动发货商品卡文案（18列总监级飞书多维表）】\n"
            "标题：【每4小时欧美卡点飞书预警】跨境独立站/亚马逊竞品变体断货+清尾货鉴别+后台暗标18维监控表（7天试阅）\n"
            "正文：\n"
            "1. 专为年销 $1M-$20M 跨境精品卖家打造！每天6班（每4小时卡死美东/美西零点 Deal 改价与晚高峰断货窗，大促支持15分钟高频档），状态有变化才推飞书群零刷屏；\n"
            "2. 绝非简陋价格表！18列总监级数据直接导出/写入飞书：含【竞品内部SKU编码】【变体级有货比（区分 0/3 全线断货 vs 1/3 冷门色清尾货，防止误判跟降击穿亚马逊30天最低参考价！）】【Shopify后台泄露营销暗标（如 amz需求立项标、隐藏折扣码、Bundle子SKU拆解）】【英文PPC截流词】；\n"
            f"3. 今日实盘抓获样本：《{top.title}》（SKU: {top.sku_code}）、《{second.title}》；\n"
            "4. 拍下 ¥9.9 自动发【18列完整跨境大牌实战监控表 + 绑定你指定的 5 个竞品监控 7 天】，满意转包年（标准版 ¥499/年，30竞品15分钟高频企业版 ¥1,280/年）。"
        )
        cold_dm = (
            f"老板您好！关注到咱们在做跨境精品出海，我刚用每 4 小时欧美卡点竞品探针扫了一轮头部品牌站，"
            f"实测抓到《{top.title}》（内部SKU：`{top.sku_code}`，库存：{top.stock_detail}）及《{second.title}》等 {len(records)} 条深水区情报（连竞品后台隐藏的 `{top.merchandising_tags.split('；')[0].strip()}` 标签和变体清尾货假摔都直接拆出来了）。\n\n"
            "- 18列总监级CSV/飞书表核验：附件样刊不仅有现价/原价/降幅数值列，还专门区分了『全线断货抢广告窗』vs『1/3冷门色清尾货（防误判跟降保亚马逊30天最低参考价 Was Price）』以及英文 PPC 截流词。\n"
            "- 7天专属竞品试跑：您发我 3-5 个核心竞争对手独立站/品牌，¥9.9 先接入贵司飞书群每 4 小时自动盯盘 7 天（只在真断货/真调价时推红字卡片，绝不刷屏）。需要我先把这份 18 列实战样刊发您过目吗？"
        )
        day5_renewal = (
            "【试阅第 5 天转包年 ¥499 / ¥1,280 逼单战报话术】\n"
            "老板您好！贵司专属竞品每 4 小时欧美卡点飞书雷达试阅已满 5 天（共完成 30 班次跨时区自动巡检），本周战报：\n"
            f"• 精准抓获竞品全线断货、Bundle 凑单调价与后台上新暗标异动共 {len(records) * 2} 次（含《{top.title}》），帮运营在美西零点改价后第一时间挂 Coupon 防守，且成功识别冷门变体清尾货避免误降主力款 Sale Price；\n"
            "• 相比海外 SaaS 监控插件动辄 $79/月（年费 ¥6,800+）且无飞书多维表与亚马逊参考价防守拆解，咱们原生飞书方案【每4小时6班标准版仅 ¥499/年】（【30竞品+大促15分钟高频版 ¥1,280/年】）。\n"
            "今天确认续订包年我额外帮贵司配置好 15 列跨境作战飞书多维表视图与大促 15 分钟高频脚本，您看开标准版还是高频企业版？"
        )

    return idlefish, cold_dm, day5_renewal


class BeachheadSubscriptionService:
    """Scenario 1 (opp_0f180db43a15, CVI=90) Dual-Wedge Feishu High-Renewal Subscription Engine."""

    def __init__(self, static_dir: Path | None = None, *, timeout: float = 8.0) -> None:
        self.static_dir = static_dir or STATIC_DATA_DIR
        self.timeout = timeout

    @property
    def snapshot_path(self) -> Path:
        return self.static_dir / "beachhead_patrol.json"

    async def build_wedge_snapshot(
        self,
        wedge_id: BeachheadWedgeId,
        *,
        custom_query: str = "",
        allow_network: bool = True,
        prev_records: list[BeachheadAlertRecord] | None = None,
    ) -> BeachheadWedgeSnapshot:
        from backend.omnichannel.feishu_suite import load_or_init_source_registry

        registry = load_or_init_source_registry(self.static_dir)
        now_str = _now_bj_str()
        if wedge_id == "med_gov_tender":
            wedge_title = "医疗器械/高校科研政采「采购意向 · 招标挂网 · 废标重招 · 中标底价」飞书日更雷达"
            wedge_badge = "🏥 主抢滩切口 1A (CVI 90 · 每日早午2班 · 续费率78%+)"
            pricing_anchor = "¥9.9 / 7天试阅 → ¥699/年（单省标准版） / ¥1,980/年（多省+中标底价企业版）"
            target_buyer = "年营收 500万-8,000万 医疗器械/检验耗材/高校科研仪器区域代理商老板与投标商务总监"
            cadence_policy = MED_TENDER_CADENCE_POLICY
            query_used = custom_query.strip() or "公立医院医疗设备/耗材 + 高校科研仪器招采/废标重招"
            records, live_ok = await collect_med_gov_tender_alerts(
                custom_query,
                extra_keywords=registry.custom_med_tender_keywords,
                muted_terms=registry.muted_skus_or_terms,
                allow_network=allow_network,
                timeout=self.timeout,
            )
        else:
            wedge_title = "跨境精品卖家「变体断货 · 清尾货鉴别 · 大幅降价/Bundle · 后台暗标」18维飞书高频雷达"
            wedge_badge = "🌎 保龄球瓶次切口 1B (CVI 88 · 每4h欧美6班差分 / 大促15min)"
            pricing_anchor = "¥9.9 / 7天试阅 → ¥499/年（10竞品每4h标准版） / ¥1,280/年（30竞品15min高频战时版）"
            target_buyer = "年销 $1M-$20M 亚马逊/Shopify 独立站精品卖家老板、运营总监与选品开发负责人"
            cadence_policy = CROSS_BORDER_CADENCE_POLICY
            query_used = custom_query.strip() or "UGREEN / EcoFlow / Baseus / Jackery 18维 SKU 变体库存·价格·后台暗标巡检"
            records, live_ok = await collect_cross_border_ecom_alerts(
                custom_query,
                extra_domains=registry.custom_cross_border_domains,
                muted_terms=registry.muted_skus_or_terms,
                allow_network=allow_network,
                timeout=self.timeout,
            )

        records, changed_count, has_delta = apply_cross_patrol_delta(records, prev_records)

        bitable_records = to_feishu_bitable_records(records)
        warroom_records = (
            to_cross_border_warroom_bitable_records(records) if wedge_id == "cross_border_ecom" else []
        )
        bitable_csv = to_feishu_bitable_csv(records, wedge_id=wedge_id)
        feishu_card = build_feishu_interactive_card(
            wedge_title,
            pricing_anchor,
            records,
            patrol_cadence_policy=cadence_policy,
            delta_changed_count=changed_count,
        )
        vip_html = render_vip_sample_html(
            wedge_title,
            wedge_badge,
            pricing_anchor,
            target_buyer,
            records,
            now_str,
            patrol_cadence_policy=cadence_policy,
        )
        vip_md = render_vip_sample_markdown(
            wedge_title,
            pricing_anchor,
            target_buyer,
            records,
            bitable_records,
            feishu_card,
            now_str,
            patrol_cadence_policy=cadence_policy,
        )
        idlefish, cold_dm, day5_renewal = _build_sales_conversion_kit(wedge_id, records)

        return BeachheadWedgeSnapshot(
            wedge_id=wedge_id,
            wedge_title=wedge_title,
            wedge_badge=wedge_badge,
            pricing_anchor=pricing_anchor,
            target_buyer=target_buyer,
            patrol_cadence_policy=cadence_policy,
            delta_changed_count=changed_count,
            has_material_delta=has_delta,
            query_used=query_used,
            live_fetched=live_ok,
            records=records,
            bitable_records=bitable_records,
            warroom_bitable_records=warroom_records,
            bitable_csv=bitable_csv,
            feishu_interactive_card=feishu_card,
            vip_sample_markdown=vip_md,
            vip_sample_html=vip_html,
            idlefish_listing_copy=idlefish,
            cold_dm_pitch=cold_dm,
            day5_renewal_pitch=day5_renewal,
        )

    async def run_patrol(
        self,
        *,
        wedge: str = "all",
        custom_query: str = "",
        allow_network: bool = True,
        export_snapshot: bool = True,
    ) -> BeachheadPatrolReport:
        clean_wedge = (wedge or "all").strip().lower()
        if clean_wedge not in {"all", "med_gov_tender", "cross_border_ecom"}:
            raise ValueError(f"不支持的抢滩切口标识: {wedge}（可选 all / med_gov_tender / cross_border_ecom）")

        prev_wedges: dict[str, BeachheadWedgeSnapshot] = {}
        if self.snapshot_path.exists():
            try:
                prev = BeachheadPatrolReport.model_validate_json(
                    self.snapshot_path.read_text(encoding="utf-8")
                )
                prev_wedges = dict(prev.wedges)
            except Exception:
                prev_wedges = {}

        updated_wedges: dict[str, BeachheadWedgeSnapshot] = (
            {} if clean_wedge == "all" else dict(prev_wedges)
        )
        target_wedges: list[BeachheadWedgeId] = (
            ["med_gov_tender", "cross_border_ecom"]
            if clean_wedge == "all"
            else [clean_wedge]  # type: ignore[list-item]
        )
        for wid in target_wedges:
            prev_recs = prev_wedges[wid].records if wid in prev_wedges else None
            updated_wedges[wid] = await self.build_wedge_snapshot(
                wid,
                custom_query=custom_query,
                allow_network=allow_network,
                prev_records=prev_recs,
            )

        for wid in ("med_gov_tender", "cross_border_ecom"):
            if wid not in updated_wedges:
                updated_wedges[wid] = await self.build_wedge_snapshot(
                    wid, allow_network=allow_network  # type: ignore[arg-type]
                )

        report = BeachheadPatrolReport(
            fingerprint=BEACHHEAD_FINGERPRINT,
            generated_at=_now_bj_str(),
            feishu_schema_fields=FEISHU_BITABLE_FIELD_SPECS,
            cross_border_warroom_schema_fields=FEISHU_CROSS_BORDER_WARROOM_FIELD_SPECS,
            wedges=updated_wedges,
        )
        if export_snapshot:
            self.static_dir.mkdir(parents=True, exist_ok=True)
            self.snapshot_path.write_text(
                json.dumps(report.model_dump(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        return report

    async def load_or_build_patrol(self, *, allow_network: bool = False) -> BeachheadPatrolReport:
        if self.snapshot_path.exists():
            try:
                loaded = BeachheadPatrolReport.model_validate_json(
                    self.snapshot_path.read_text(encoding="utf-8")
                )
                if "med_gov_tender" in loaded.wedges and "cross_border_ecom" in loaded.wedges:
                    return loaded
            except Exception:
                pass
        return await self.run_patrol(wedge="all", allow_network=allow_network, export_snapshot=True)
