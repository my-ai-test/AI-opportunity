from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import html
import json
import re
import time
from typing import Any
import httpx

from backend.models import (
    BeachheadWedgeSnapshot,
    IdleFishOmnichannelPack,
    LedgerEntryCreateRequest,
)

BEIJING_TZ = timezone(timedelta(hours=8))
BEACHHEAD_FINGERPRINT = "opp_0f180db43a15"

IDLEFISH_VIOLATION_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"https?://[^\s)）】]+", re.IGNORECASE), "【拍下后闲鱼聊天窗自动秒发在线看板入口】", "站外裸露URL"),
    (re.compile(r"(?:加\s*[vV微]|微信号|微信|vx\s*[:：]?|WeChat)", re.IGNORECASE), "闲鱼聊天窗", "微信私域导流词"),
    (re.compile(r"(?:公众号|朋友圈|腾讯文档外链|私信发外链)", re.IGNORECASE), "在线协同共享看板", "站外平台引流词"),
    (re.compile(r"(?:稳赚不赔|日入过万|躺赚|暴富|虚拟充值)", re.IGNORECASE), "高频省时提效", "夸大/违规敏感词"),
)


def sanitize_idlefish_copy(raw_text: str) -> tuple[str, list[str]]:
    """
    Purges IdleFish shadowban / auto-takedown triggers (WeChat IDs, external URLs, prohibited claims)
    and replaces them with compliant in-platform transaction phrasing.
    """
    cleaned = raw_text or ""
    hit_labels: list[str] = []
    for pattern, replacement, label in IDLEFISH_VIOLATION_RULES:
        if pattern.search(cleaned):
            hit_labels.append(label)
            cleaned = pattern.sub(replacement, cleaned)
    return cleaned.strip(), list(dict.fromkeys(hit_labels))


def _svg_trunc(text: str, max_len: int) -> str:
    s = (text or "").strip()
    return html.escape(s if len(s) <= max_len else (s[: max_len - 1] + "…"))


def render_idlefish_cover_svg_1080(snap: BeachheadWedgeSnapshot) -> str:
    """
    Stage A & B Visual Asset: Generates a 1080x1080 (1:1) high-CTR product cover SVG stamped with
    today's live Beijing date and the top 3 real captured intelligence items.
    Can be exported directly to 1080x1080 PNG in browser via HTML5 Canvas or headless browser.
    """
    today_str = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
    is_ecom = snap.wedge_id == "cross_border_ecom"

    ribbon_txt = f"🔴 {today_str} 今日实盘刚抓获 · 24h自动去重直推企业多维表"
    if is_ecom:
        main_h1 = "跨境亚马逊/独立站竞品 18维雷达"
        main_h2 = "爆款断货抢位 × 清尾货防误降 × 后台暗标拆解"
        sub_pill = "每 4 小时欧美 6 班卡点巡检 ｜ 大促支持 15 分钟高频秒巡"
        col_headers = ("信号与流转", "品牌 / 内部SKU编码", "库存变体 & 后台泄露暗标")
    else:
        main_h1 = "公立医院医疗设备/耗材招采雷达"
        main_h2 = "提前30天采购意向锁标 × 废标重招 × 中标底价"
        sub_pill = "每日早 07:47 + 午后 15:47 双班巡检 ｜ 省去每天1.5h刷招采网"
        col_headers = ("优先级与信号", "采购医院 / 高校主体", "地区预算 & 投标必胜行动")

    rows_svg = ""
    for idx, rec in enumerate(snap.records[:3]):
        y = 435 + idx * 146
        bg = "#FFF9F5" if idx == 0 else "#FFFFFF"
        border = "#E05A47" if idx == 0 else "#E2DDD2"
        if is_ecom:
            c1 = _svg_trunc(rec.signal_tag, 13)
            c1_sub = _svg_trunc(rec.delta_status, 14)
            c2 = _svg_trunc(rec.buyer_or_brand, 14)
            c2_sub = _svg_trunc(f"SKU: {rec.sku_code or 'N/A'}", 22)
            c3 = _svg_trunc(f"{rec.stock_detail} | ${rec.current_price_usd or 0:.2f}", 32)
            c3_sub = _svg_trunc(f"暗标: {rec.merchandising_tags}", 34)
        else:
            c1 = _svg_trunc(rec.signal_tag, 13)
            c1_sub = _svg_trunc(rec.priority, 10)
            c2 = _svg_trunc(rec.buyer_or_brand, 16)
            c2_sub = _svg_trunc(rec.region_or_price, 20)
            c3 = _svg_trunc(rec.title, 30)
            c3_sub = _svg_trunc(rec.win_action, 34)

        rows_svg += f"""
  <g transform="translate(56, {y})">
    <rect width="968" height="128" rx="16" fill="{bg}" stroke="{border}" stroke-width="2.5"/>
    <rect x="18" y="20" width="210" height="42" rx="10" fill="#FEE2E2"/>
    <text x="30" y="48" font-size="22" font-weight="800" fill="#B91C1C">{c1}</text>
    <text x="24" y="96" font-size="20" font-weight="600" fill="#5A574F">{c1_sub}</text>

    <text x="252" y="50" font-size="25" font-weight="800" fill="#161615">{c2}</text>
    <text x="252" y="94" font-size="20" font-weight="600" fill="#1D4D8B" font-family="monospace">{c2_sub}</text>

    <text x="530" y="50" font-size="23" font-weight="700" fill="#161615">{c3}</text>
    <text x="530" y="94" font-size="20" font-weight="600" fill="#156646">{c3_sub}</text>
  </g>"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1080" viewBox="0 0 1080 1080">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FAF7F0"/>
      <stop offset="100%" stop-color="#EFECE2"/>
    </linearGradient>
  </defs>
  <rect width="1080" height="1080" fill="url(#bgGrad)"/>
  <rect x="28" y="28" width="1024" height="1024" rx="34" fill="#FFFFFF" stroke="#161615" stroke-width="5"/>

  <rect x="56" y="58" width="968" height="64" rx="16" fill="#B91C1C"/>
  <text x="540" y="100" text-anchor="middle" font-size="28" font-weight="800" fill="#FFFFFF" font-family="PingFang SC, Microsoft YaHei, sans-serif">{html.escape(ribbon_txt)}</text>

  <text x="540" y="192" text-anchor="middle" font-size="54" font-weight="900" fill="#161615" font-family="PingFang SC, Microsoft YaHei, sans-serif">{html.escape(main_h1)}</text>
  <text x="540" y="254" text-anchor="middle" font-size="36" font-weight="800" fill="#156646" font-family="PingFang SC, Microsoft YaHei, sans-serif">{html.escape(main_h2)}</text>

  <rect x="120" y="284" width="840" height="54" rx="27" fill="#EFF7F3" stroke="#8BC8AC" stroke-width="2"/>
  <text x="540" y="320" text-anchor="middle" font-size="24" font-weight="700" fill="#156646" font-family="PingFang SC, Microsoft YaHei, sans-serif">{html.escape(sub_pill)}</text>

  <g transform="translate(56, 368)" font-family="PingFang SC, Microsoft YaHei, sans-serif">
    <rect width="968" height="50" rx="10" fill="#161615"/>
    <text x="32" y="34" font-size="22" font-weight="700" fill="#FAF8F3">{html.escape(col_headers[0])}</text>
    <text x="256" y="34" font-size="22" font-weight="700" fill="#FAF8F3">{html.escape(col_headers[1])}</text>
    <text x="534" y="34" font-size="22" font-weight="700" fill="#FAF8F3">{html.escape(col_headers[2])}</text>
  </g>
  {rows_svg}

  <g transform="translate(56, 892)" font-family="PingFang SC, Microsoft YaHei, sans-serif">
    <rect width="968" height="122" rx="22" fill="#161615"/>
    <rect x="24" y="22" width="276" height="78" rx="14" fill="#E6B800"/>
    <text x="162" y="74" text-anchor="middle" font-size="44" font-weight="900" fill="#161615">¥9.9 试阅7天</text>
    <text x="328" y="60" font-size="30" font-weight="800" fill="#FFFFFF">拍下闲鱼聊天窗 3 秒自动发实时在线看板</text>
    <text x="328" y="98" font-size="23" font-weight="600" fill="#A7F3D0">含5个专属竞品/省份定制盯盘 · 满意再升单包年</text>
  </g>
</svg>"""


def build_idlefish_auto_delivery_message(snap: BeachheadWedgeSnapshot, living_docx_url: str) -> str:
    is_ecom = snap.wedge_id == "cross_border_ecom"
    scope_hint = "3~5 个你最关注的竞争对手独立站域名或核心品类词" if is_ecom else "贵司主营省份 + 医疗器械/耗材/高校仪器细分关键词"
    return (
        f"🎉 感谢拍下【{snap.wedge_title} · 7天VIP试阅】！\n"
        f"1️⃣ 您的永久实时更新在线总览文档（每班自动热更新，点开即看最新一期全量数据）：\n"
        f"👉 {living_docx_url}\n"
        f"2️⃣ 开启您的 7 天专属定制盯盘：请直接在本闲鱼聊天窗回复【{scope_hint}】"
        "（以及可选的团队飞书群机器人 Webhook），系统将在下一班次自动为您挂载专属监控源！"
    )


def compute_goofish_sign(app_key: str, app_secret: str, body_json: str, timestamp: int) -> str:
    """
    Official Goofish Pro (`open.goofish.pro`) OpenAPI MD5 request signature:
    `body_md5 = md5(body_json)` -> `sign = md5(f"{app_key},{body_md5},{timestamp},{app_secret}")`
    """
    body_md5 = hashlib.md5(body_json.encode("utf-8")).hexdigest()
    raw = f"{app_key},{body_md5},{timestamp},{app_secret}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def build_idlefish_omnichannel_pack(
    snap: BeachheadWedgeSnapshot,
    living_docx_url: str,
) -> IdleFishOmnichannelPack:
    is_ecom = snap.wedge_id == "cross_border_ecom"
    today_tag = datetime.now(BEIJING_TZ).strftime("%m月%d日")
    top = snap.records[0] if snap.records else None
    sec = snap.records[1] if len(snap.records) > 1 else top

    if is_ecom:
        raw_title = "飞书多维表 跨境亚马逊独立站竞品断货调价清尾货18维自动监控7天试阅"
        raw_body = (
            f"【{today_tag}实盘刚抓获更新】专为跨境亚马逊/独立站精品卖家打造！\n"
            "1. 每4小时欧美时区6班自动盯盘（卡死美东/美西零点改价与晚高峰断货窗，大促支持15分钟高频档），有真变化才推群零刷屏；\n"
            "2. 18列运营总监级数据表：含【竞品内部SKU编码】【变体有货比（区分 0/3 全线断货 vs 1/3 冷门色清尾货，严防误判跟降击穿亚马逊30天最低参考价 Was Price）】【后台泄露营销暗标与Bundle拆解】【英文PPC截流词】；\n"
            f"3. 今日真实抓获样本：《{top.title if top else ''}》、《{sec.title if sec else ''}》；\n"
            "4. 拍下 ¥9.9 闲鱼聊天窗3秒自动秒发【18列最新实战在线看板 + 绑定5个你指定的竞品监控7天】，跑通满意再转包年（¥499/年标准版）。"
        )
        orig_fen = 49900
    else:
        raw_title = "飞书多维表 分省公立医院医疗设备耗材高校仪器招标废标重招日更监控"
        raw_body = (
            f"【{today_tag}实盘刚抓获更新】专为医疗器械/检验耗材/高校科研仪器代理商打造！\n"
            "1. 每日早07:47+午后15:47双班自动巡检采购意向（比正式招标早30天锁标！）、公开招标挂网、废标流标二次重招与中标底价；\n"
            f"2. 本期真实抓获样本：《{top.title if top else ''}》（{top.buyer_or_brand if top else ''}）、《{sec.title if sec else ''}》；\n"
            "3. 自动过滤无关物业工程杂讯，高价值标讯直接写入多维表并推群提醒销售跟单，省去每天1.5小时手动刷招采网；\n"
            "4. 拍下 ¥9.9 闲鱼聊天窗3秒自动秒发【最新完整在线招采看板 + 7天本省定制关键词盯盘】，满意再转包年（¥699/年单省版）。"
        )
        orig_fen = 69900

    clean_title, removed_t = sanitize_idlefish_copy(raw_title)
    clean_body, removed_b = sanitize_idlefish_copy(raw_body)
    clean_title = clean_title[:30]  # Goofish title max 30 Chinese chars

    create_payload: dict[str, Any] = {
        "item_biz_type": 2,
        "sp_biz_type": 99,
        "channel_cat_id": "virtual_data_consulting",
        "title": clean_title,
        "desc": clean_body,
        "price": 990,
        "original_price": orig_fen,
        "express_fee": 0,
        "stock": 999,
        "stuff_status": 100,
        "outer_id": f"radar_{snap.wedge_id}_trial7d",
    }
    daily_edit_payload: dict[str, Any] = {
        "product_id": "${GOOFISH_PRODUCT_ID}",
        "title": clean_title,
        "desc": clean_body,
        "price": 990,
        "stock": 999,
    }

    return IdleFishOmnichannelPack(
        dual_stage_mode="stage_a_coldstart_plus_stage_b_goofish_api",
        cover_svg_1080=render_idlefish_cover_svg_1080(snap),
        sanitized_title=clean_title,
        sanitized_body=clean_body,
        removed_violation_terms=list(dict.fromkeys([*removed_t, *removed_b])),
        auto_delivery_card_msg=build_idlefish_auto_delivery_message(snap, living_docx_url),
        price_fen=990,
        original_price_fen=orig_fen,
        goofish_create_payload=create_payload,
        goofish_daily_edit_payload=daily_edit_payload,
    )


class GoofishOpenApiClient:
    """
    Stage B Official Goofish Pro (`https://open.goofish.pro`) OpenAPI Connector:
    - Auto-creates & publishes product listings (`/api/open/product/create` & `/api/open/product/publish`)
    - Daily refreshes product description & cover with fresh real-world cases (`/api/open/product/edit`)
    - Processes `order_paid` webhooks with 3-second auto-delivery (`/api/open/order/ship`) + Radar Ledger booking.
    """

    BASE_URL = "https://open.goofish.pro"

    def __init__(
        self,
        app_key: str,
        app_secret: str,
        *,
        user_name: str = "",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.app_key = app_key.strip()
        self.app_secret = app_secret.strip()
        self.user_name = user_name.strip()
        self._external_client = client

    async def _post_signed(self, path: str, payload: dict[str, Any], *, timestamp: int | None = None) -> dict[str, Any]:
        ts = int(timestamp if timestamp is not None else time.time())
        body_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        sign = compute_goofish_sign(self.app_key, self.app_secret, body_json, ts)

        owns_client = self._external_client is None
        http_client = self._external_client or httpx.AsyncClient(timeout=10.0)
        try:
            resp = await http_client.post(
                f"{self.BASE_URL}{path}",
                params={"appid": self.app_key, "timestamp": str(ts), "sign": sign},
                content=body_json.encode("utf-8"),
                headers={"Content-Type": "application/json; charset=utf-8"},
            )
            resp.raise_for_status()
            return resp.json()
        finally:
            if owns_client:
                await http_client.aclose()

    async def create_and_publish_product(
        self,
        pack: IdleFishOmnichannelPack,
        *,
        image_urls: list[str] | None = None,
        publish_shops: list[str] | None = None,
    ) -> dict[str, Any]:
        body = dict(pack.goofish_create_payload)
        if image_urls:
            body["images"] = image_urls
        if self.user_name:
            body["user_name"] = self.user_name
        if publish_shops:
            body["publish_shop"] = [{"user_name": u} for u in publish_shops]

        create_res = await self._post_signed("/api/open/product/create", body)
        product_id = ((create_res.get("data") or {}).get("product_id")) or create_res.get("product_id")
        pub_res: dict[str, Any] = {}
        if product_id:
            pub_res = await self._post_signed(
                "/api/open/product/publish",
                {"product_id": product_id, "user_name": [self.user_name] if self.user_name else []},
            )
        return {"ok": True, "product_id": product_id, "create_response": create_res, "publish_response": pub_res}

    async def refresh_daily_live_case_copy(
        self,
        product_id: int | str,
        pack: IdleFishOmnichannelPack,
        *,
        image_urls: list[str] | None = None,
    ) -> dict[str, Any]:
        body = dict(pack.goofish_daily_edit_payload)
        body["product_id"] = product_id
        if image_urls:
            body["images"] = image_urls
        edit_res = await self._post_signed("/api/open/product/edit", body)
        return {"ok": True, "product_id": product_id, "updated_title": pack.sanitized_title, "response": edit_res}

    async def handle_order_paid_and_autoship(
        self,
        webhook_payload: dict[str, Any],
        *,
        living_docx_url: str,
        snap: BeachheadWedgeSnapshot,
        db: Any = None,
    ) -> dict[str, Any]:
        order_no = str(webhook_payload.get("order_no") or webhook_payload.get("tid") or "").strip()
        if not order_no:
            raise ValueError("闲管家订单回调缺少 order_no")
        pay_amount_fen = int(webhook_payload.get("pay_amount") or 990)
        gross_yuan = round(pay_amount_fen / 100.0, 2)
        fee_yuan = round(gross_yuan * 0.006, 2)  # IdleFish 0.6% software service fee

        delivery_msg = build_idlefish_auto_delivery_message(snap, living_docx_url)
        ship_res: dict[str, Any] = {}
        if self.app_key and self.app_secret:
            ship_res = await self._post_signed(
                "/api/open/order/ship",
                {
                    "order_no": order_no,
                    "ship_type": "virtual_msg",
                    "virtual_content": delivery_msg,
                },
            )

        ledger_recorded = False
        if db is not None:
            from backend.ledger.service import RevenueLedgerService

            ledger_svc = RevenueLedgerService(db)
            _, dedup_rev, _ = ledger_svc.record_entry(
                LedgerEntryCreateRequest(
                    fingerprint=BEACHHEAD_FINGERPRINT,
                    entry_type="revenue",
                    amount_yuan=gross_yuan,
                    channel="闲鱼自动发卡 (Goofish)",
                    external_order_id=f"goofish_rev_{order_no}",
                    note=f"闲鱼拍下3秒自动发货 ({snap.wedge_id})",
                )
            )
            if fee_yuan > 0:
                ledger_svc.record_entry(
                    LedgerEntryCreateRequest(
                        fingerprint=BEACHHEAD_FINGERPRINT,
                        entry_type="cost",
                        amount_yuan=fee_yuan,
                        channel="闲鱼技术服务费 (0.6%)",
                        external_order_id=f"goofish_fee_{order_no}",
                        note=f"闲鱼订单 {order_no} 平台通道费",
                    )
                )
            ledger_recorded = not dedup_rev

        return {
            "ok": True,
            "order_no": order_no,
            "gross_yuan": gross_yuan,
            "delivery_message": delivery_msg,
            "ship_api_response": ship_res,
            "ledger_recorded": ledger_recorded,
        }
