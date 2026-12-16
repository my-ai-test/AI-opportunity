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
    XiaohongshuOmnichannelPack,
)

BEIJING_TZ = timezone(timedelta(hours=8))

XHS_BANNED_RE = re.compile(
    r"(加\s*[vV微]|微信号|vx\s*[:：]?|WeChat|闲鱼|淘宝|拼多多|私信发链接|https?://|稳赚不赔|日入过万|躺赚|第一|最全|国家级)",
    re.IGNORECASE,
)

XHS_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"https?://[^\s)）】]+", re.IGNORECASE), ""),
    (re.compile(r"(?:加\s*[vV微]|微信号|vx\s*[:：]?|WeChat)", re.IGNORECASE), "置顶群公告"),
    (re.compile(r"(?:闲鱼|淘宝|拼多多|私信发链接)", re.IGNORECASE), "主页粉丝群"),
    (re.compile(r"(?:稳赚不赔|日入过万|躺赚)", re.IGNORECASE), "高频提效"),
    (re.compile(r"(?:最全|第一|国家级)", re.IGNORECASE), "高信噪比"),
)


def sanitize_xhs_copy(text: str) -> str:
    cleaned = text or ""
    for pat, rep in XHS_REPLACEMENTS:
        cleaned = pat.sub(rep, cleaned)
    return cleaned.strip()


def check_xhs_anti_ban(text: str) -> bool:
    return XHS_BANNED_RE.search(text or "") is None


def _svg_esc(s: str, max_len: int = 32) -> str:
    txt = (s or "").strip()
    if len(txt) > max_len:
        txt = txt[: max_len - 1] + "…"
    return html.escape(txt)


def _render_single_3x4_card_svg(
    card_no: str,
    headline: str,
    accent_tag: str,
    bullets: list[str],
    footer_note: str,
    *,
    is_cover: bool = False,
) -> str:
    """Renders a 1080x1440 (exact 3:4 aspect ratio) editorial magazine SVG card for Xiaohongshu."""
    bg_top = "#161615" if is_cover else "#FAF8F3"
    fg_main = "#FAF8F3" if is_cover else "#161615"
    pill_bg = "#E6B800" if is_cover else "#EFF7F3"
    pill_fg = "#161615" if is_cover else "#156646"

    lines = [headline[i : i + 13] for i in range(0, min(len(headline), 39), 13)] or [headline]
    h_svg = ""
    for idx, ln in enumerate(lines):
        y = 260 + idx * 82
        h_svg += f'<text x="78" y="{y}" font-size="62" font-weight="900" fill="{fg_main}" font-family="PingFang SC, Microsoft YaHei, sans-serif">{html.escape(ln)}</text>\n'

    b_start_y = 260 + len(lines) * 82 + 64
    b_svg = ""
    for idx, b in enumerate(bullets[:4]):
        by = b_start_y + idx * 176
        card_fill = "#242422" if is_cover else "#FFFFFF"
        card_stroke = "#3E3D38" if is_cover else "#DCD7CA"
        txt_fill = "#F3F1EA" if is_cover else "#22211F"
        l1 = _svg_esc(b[:24], 25)
        l2 = _svg_esc(b[24:50], 27) if len(b) > 24 else ""
        b_svg += f"""
  <g transform="translate(72, {by})">
    <rect width="936" height="148" rx="22" fill="{card_fill}" stroke="{card_stroke}" stroke-width="2.5"/>
    <circle cx="44" cy="56" r="14" fill="#156646"/>
    <text x="78" y="66" font-size="34" font-weight="800" fill="{txt_fill}" font-family="PingFang SC, Microsoft YaHei, sans-serif">{l1}</text>
    <text x="78" y="114" font-size="29" font-weight="600" fill="#8E8A80" font-family="PingFang SC, Microsoft YaHei, sans-serif">{l2}</text>
  </g>"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1440" viewBox="0 0 1080 1440">
  <rect width="1080" height="1440" fill="{bg_top}"/>
  <rect x="32" y="32" width="1016" height="1376" rx="38" fill="none" stroke="#156646" stroke-width="4" opacity="0.85"/>
  <rect x="78" y="88" width="440" height="58" rx="29" fill="{pill_bg}"/>
  <text x="298" y="127" text-anchor="middle" font-size="26" font-weight="800" fill="{pill_fg}" font-family="monospace, PingFang SC">{html.escape(card_no)} · {html.escape(accent_tag)}</text>
  {h_svg}
  {b_svg}
  <g transform="translate(72, 1280)">
    <rect width="936" height="74" rx="18" fill="#156646"/>
    <text x="468" y="47" text-anchor="middle" font-size="27" font-weight="700" fill="#FFFFFF" font-family="PingFang SC, Microsoft YaHei, sans-serif">{_svg_esc(footer_note, 34)}</text>
  </g>
</svg>"""


def build_xhs_6card_3x4_svgs(snap: BeachheadWedgeSnapshot, *, shop_opened: bool = False) -> list[str]:
    today = datetime.now(BEIJING_TZ).strftime("%m.%d")
    is_ecom = snap.wedge_id == "cross_border_ecom"
    top = snap.records[0] if snap.records else None
    sec = snap.records[1] if len(snap.records) > 1 else top

    cta_footer = (
        "点击笔记左下角店铺商品卡 → 体验7天专属飞书盯盘"
        if shop_opened
        else "点击笔记下方【官方群聊】→ 进群看今日18维实时样本表"
    )

    if is_ecom:
        specs = [
            (
                "01/06",
                "竞品降价60%千万别盲跟！小心变体清尾货假摔",
                f"跨境实测 {today}",
                [
                    "实盘抓到某头部大牌耳机标价直降60%仅卖$31.99",
                    "深扒变体库存才发现：主销黑白两色0库存已断货！",
                    "对方只是拿最后1个冷门色清尾货，你跟降就上当了",
                    "6张图教你搭一套每4小时自动盯盘的18维飞书表",
                ],
                True,
            ),
            (
                "02/06",
                "盲目跟降的惨痛代价：击穿亚马逊30天参考价",
                "运营生死红线",
                [
                    "一旦下调主销色Sale Price，直接拉低30天Was Price",
                    "接下来整整30天提报Prime专享折扣与秒杀全部受限",
                    f"今日真实例证1：{sanitize_xhs_copy(top.title if top else '')[:38]}",
                    f"今日真实例证2：{sanitize_xhs_copy(sec.title if sec else '')[:38]}",
                ],
                False,
            ),
            (
                "03/06",
                "真正值钱的不是表层价格，是后台泄露暗标",
                "深水区情报矿",
                [
                    "内部SKU后缀 -amz + amz需求标：提前剧透亚马逊上新",
                    "HOT标爆款 0/3 全线断货：2小时内加SP商品定位抢急单",
                    "多子SKU组合Bundle：看穿对方拉高AOV摊薄独立站CPA",
                    "出库克重反推FBA配送费档位，算清对手真实毛利底线",
                ],
                False,
            ),
            (
                "04/06",
                "为什么每天早上看1次根本不够？卡死欧美6班",
                "跨时区节律",
                [
                    "美东零点(北京13点)与美西零点(北京16点)是改价高峰",
                    "美区家庭晚高峰(北京11-15点)最易发生FBA转运闪断",
                    "每4小时巡检1次，且开启状态差分：没变化绝不刷屏",
                    "Prime Day与黑五战时直接切15分钟高频轮询秒级响应",
                ],
                False,
            ),
            (
                "05/06",
                "18列跨境运营总监级飞书多维表长什么样？",
                "Excel直开透视",
                [
                    "数值独立分列：现价USD / 划线原价 / 降幅% 直接排序",
                    "库存深度分列：0/3全线断货 vs 1/3单色清尾货一眼识别",
                    "策略直接落地：附带英文PPC截流词与Coupon护价方案",
                    "支持一键导入飞书多维表格，早会全团队共享实时在线文档",
                ],
                False,
            ),
            (
                "06/06",
                "省掉每天2小时人工刷竞品，把精力留给打爆款",
                "即刻复用模板",
                [
                    "已整理好今日最新4大出海品牌18列完整实测飞书表",
                    "支持填入你最头疼的5个竞争对手自动开启每4h盯盘",
                    "群机器人仅在真断货/真降价/上新时推红字卡片提醒",
                    cta_footer,
                ],
                False,
            ),
        ]
    else:
        specs = [
            (
                "01/06",
                "别等正式挂网才看到！医院采购意向早30天锁标",
                f"医械招采 {today}",
                [
                    "很多医械代理商每天刷十几个省招采网还是总陪跑",
                    "核心原因：看到公开招标公告时，科室参数早沟通完了",
                    "真正的高手都在盯【政府采购意向】与【废标二次重招】",
                    "一套飞书自动雷达，每天早午2班把本省医院标讯推到群",
                ],
                True,
            ),
            (
                "02/06",
                "四类必盯高胜率医院与高校招采信号拆解",
                "一线销售实战",
                [
                    "采购意向披露：比正式招标早30天，第一时间拜访设备科",
                    "废标/流标重招：首轮不足3家流标，院方急于成交胜率极高",
                    f"本期实测样本：{sanitize_xhs_copy(top.title if top else '')[:38]}",
                    "竞品中标结果公示：归档同省同级医院真实入院成交底价",
                ],
                False,
            ),
            (
                "03/06",
                "每天1.5小时人工刷网 vs 飞书自动清洗去重",
                "销售团队提效",
                [
                    "传统痛点：医院官网混杂大量物业食堂基建公告噪音极大",
                    "自动提纯：只保留医疗设备/检验耗材/高校科研仪器精准标",
                    "SHA1主键幂等去重：同一条标讯绝不重复推送打扰销售",
                    "早07:47早会前+午15:47下午挂网窗准点更新在线文档",
                ],
                False,
            ),
            (
                "04/06",
                "7列标准飞书多维表 + 群卡片一键双向交互",
                "零门槛协同",
                [
                    "卡片直带核验原链接，销售手机点开直接跳转官方公示页",
                    "遇到无关科室？直接在飞书卡片点【屏蔽】下一班自动剔除",
                    "新开拓外省市场？群里@机器人发送省市词立即加入监控池",
                    "在线云文档永久固定同一个链接，随时打开都是最新标讯",
                ],
                False,
            ),
            (
                "05/06",
                "算一笔账：一年多抢到1个小标回报是多少倍？",
                "极高投入产出",
                [
                    "专职标书巡检员月薪5000+，人工漏看1个耗材标少赚数万",
                    "自动化飞书雷达把全团队每日筛标时间压缩到3分钟早会",
                    "按省份+主营器械目录精准订阅，续费率超78%的刚需基建",
                    "支持零代码CSV十秒导入你自己的飞书空间",
                ],
                False,
            ),
            (
                "06/06",
                "本省最新医院设备耗材挂网清单已整理进在线表",
                "即刻核验样本",
                [
                    "每条均附官方公示出处与销售跟单行动建议",
                    "支持按你主营的省份与器械耗材品类定制专属监控词",
                    "飞书多维表格与在线文档实时同步更新",
                    cta_footer,
                ],
                False,
            ),
        ]

    return [
        _render_single_3x4_card_svg(no, h, tag, bs, cta_footer, is_cover=cov)
        for no, h, tag, bs, cov in specs
    ]


def validate_xhs_image_dimensions(width: int, height: int, size_bytes: int) -> None:
    """
    Enforces Xiaohongshu Qianfan OpenAPI (`ark.xiaohongshu.com`) strict image rules:
    750px <= width <= 1242px, height <= 1546px, size <= 2MB.
    """
    if not (750 <= width <= 1242):
        raise ValueError(f"小红书千帆商品图宽度必须在 750px~1242px 之间（当前 {width}px，超出将导致后台静默丢图）")
    if not (400 <= height <= 1546):
        raise ValueError(f"小红书千帆商品图高度必须 <= 1546px（当前 {height}px）")
    if size_bytes > 2 * 1024 * 1024:
        raise ValueError(f"小红书千帆单张图片不得超过 2MB（当前 {size_bytes} bytes）")


def compute_xhs_ark_sign(method: str, app_id: str, timestamp: int, version: str, app_secret: str) -> str:
    raw = f"{method}?appId={app_id}&timestamp={timestamp}&version={version}{app_secret}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


class XiaohongshuArkClient:
    """
    Pre-built Xiaohongshu Qianfan Merchant OpenAPI (`https://ark.xiaohongshu.com/ark/open_api/v3/common_controller`)
    connector ready for plug-and-play activation as soon as the user opens a personal/individual XHS shop.
    """

    ENDPOINT = "https://ark.xiaohongshu.com/ark/open_api/v3/common_controller"

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        access_token: str,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.app_id = app_id.strip()
        self.app_secret = app_secret.strip()
        self.access_token = access_token.strip()
        self._external_client = client

    async def call_ark(self, method: str, param_body: dict[str, Any], *, timestamp: int | None = None) -> dict[str, Any]:
        ts = int(timestamp if timestamp is not None else time.time())
        version = "2.0"
        sign = compute_xhs_ark_sign(method, self.app_id, ts, version, self.app_secret)
        envelope = {
            "appId": self.app_id,
            "timestamp": ts,
            "version": version,
            "method": method,
            "accessToken": self.access_token,
            "sign": sign,
            "param": param_body,
        }
        owns_client = self._external_client is None
        http_client = self._external_client or httpx.AsyncClient(timeout=12.0)
        try:
            resp = await http_client.post(self.ENDPOINT, json=envelope)
            resp.raise_for_status()
            return resp.json()
        finally:
            if owns_client:
                await http_client.aclose()

    async def create_dual_tier_spu(
        self,
        wedge_id: str,
        spu_title: str,
        image_urls: list[str],
        *,
        image_width: int = 1000,
        image_height: int = 1333,
        image_size_bytes: int = 380_000,
    ) -> dict[str, Any]:
        validate_xhs_image_dimensions(image_width, image_height, image_size_bytes)
        annual_price_fen = 49900 if wedge_id == "cross_border_ecom" else 69900
        spu_param = {
            "name": sanitize_xhs_copy(spu_title)[:30],
            "image_urls": image_urls,
            "available": True,
            "skus": [
                {
                    "sku_name": "7天VIP实时飞书表试阅（含5个定制源）",
                    "price": 990,
                    "stock": 500,
                    "outer_sku_id": f"xhs_{wedge_id}_7d",
                },
                {
                    "sku_name": "包年团队标准版（实时飞书文档+群卡片直推）",
                    "price": annual_price_fen,
                    "stock": 200,
                    "outer_sku_id": f"xhs_{wedge_id}_1y",
                },
            ],
        }
        res = await self.call_ark("item.createSpu", spu_param)
        item_id = ((res.get("data") or {}).get("item_id")) or res.get("item_id") or ""
        return {"ok": True, "item_id": item_id, "response": res}


def render_xhs_l2_cdp_drafter_py(
    wedge_id: str,
    note_title: str,
    note_body: str,
    hashtags: list[str],
) -> str:
    """
    L2 Local Residential-IP Chrome CDP Creator Studio Draft Uploader (`xhs_creator_cdp_drafter.py`).
    Hard anti-ban protections built in:
    1. Refuses to run inside cloud datacenter CI environments (`GITHUB_ACTIONS`, `AWS_EXECUTION_ENV`, etc.)
    2. Enforces max 2 notes/day & >= 4h spacing in `~/.xhs_cdp_rate_guard.json`
    3. Connects strictly via `connect_over_cdp("http://127.0.0.1:9222")` to user's real logged-in Chrome
    4. Saves safely into Creator Studio Drafts (`暂存离开`) by default.
    """
    full_body = f"{note_body}\n\n{' '.join(hashtags)}".strip()
    return f'''#!/usr/bin/env python3
"""
L2 小红书创作者中心本机住宅 IP 持久化 Chrome (CDP) 半自动草稿投递助手 ({wedge_id})
防封号四大铁律：
  1. 仅限在个人办公 Mac/Windows 本机（真实家庭/办公宽带 IP）运行，严禁部署在阿里云/AWS/GitHub 机房 IP！
  2. 先用本机真实 Chrome 开启远程调试端口（复用已登录真实浏览器指纹，绝不新建无头空白环境）：
     macOS: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --remote-debugging-port=9222
  3. 内置单号每日 <= 2 篇、间隔 >= 4 小时硬频控熔断。
  4. 默认自动上传 6 张 3:4 套卡、填入 0 违禁词标题正文并点击【暂存离开（存入草稿箱）】，由真机/人工 3 秒点确认发布。
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import time
from typing import Mapping

CLOUD_DATACENTER_ENV_KEYS: tuple[str, ...] = (
    "GITHUB_ACTIONS",
    "AWS_EXECUTION_ENV",
    "ALIYUN_ECS_METADATA",
    "KUBERNETES_SERVICE_HOST",
    "GOOGLE_CLOUD_PROJECT",
)

DEFAULT_TITLE = {json.dumps(note_title[:20], ensure_ascii=False)}
DEFAULT_BODY = {json.dumps(full_body, ensure_ascii=False)}


def assert_not_cloud_datacenter_env(env: Mapping[str, str] | None = None) -> None:
    cur_env = env if env is not None else os.environ
    hit = [k for k in CLOUD_DATACENTER_ENV_KEYS if str(cur_env.get(k) or "").strip()]
    if hit:
        raise RuntimeError(
            f"[ANTI-BAN CIRCUIT BREAKER] 检测到云服务器/CI机房环境变量 {{hit}}！"
            "为保护小红书账号免遭机房IP幽灵限流，严禁在云端运行 L2 脚本，请在本地住宅宽带电脑运行。"
        )


def enforce_daily_publish_rate_limit(
    state_file: Path,
    *,
    max_per_day: int = 2,
    min_interval_hours: float = 4.0,
    now_ts: float | None = None,
) -> dict[str, object]:
    now = float(now_ts if now_ts is not None else time.time())
    history: list[float] = []
    if state_file.exists():
        try:
            raw = json.loads(state_file.read_text(encoding="utf-8"))
            history = [float(x) for x in (raw.get("timestamps") or [])]
        except Exception:
            history = []

    recent_24h = [t for t in history if now - t < 86400.0]
    if len(recent_24h) >= max_per_day:
        raise RuntimeError(
            f"[RATE LIMIT] 过去 24 小时已投递 {{len(recent_24h)}} 篇（上限 {{max_per_day}} 篇/天），已触发防限流熔断！"
        )
    if recent_24h and (now - max(recent_24h)) < min_interval_hours * 3600.0:
        wait_min = int(((min_interval_hours * 3600.0) - (now - max(recent_24h))) / 60) + 1
        raise RuntimeError(
            f"[RATE LIMIT] 距离上一篇不足 {{min_interval_hours}} 小时，请至少等待 {{wait_min}} 分钟后再投递！"
        )

    recent_24h.append(now)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({{"timestamps": recent_24h}}, indent=2), encoding="utf-8")
    return {{"ok": True, "today_count": len(recent_24h), "max_per_day": max_per_day}}


def upload_draft_over_cdp(
    cdp_url: str,
    image_paths: list[str],
    title: str,
    body: str,
    *,
    item_id: str = "",
) -> None:
    from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        page = context.new_page()
        page.goto("https://creator.xiaohongshu.com/publish/publish?target=image", wait_until="networkidle")
        time.sleep(random.uniform(1.2, 2.4))

        file_input = page.locator('input[type="file"]').first
        file_input.set_input_files(image_paths)
        time.sleep(random.uniform(2.5, 4.0))

        title_box = page.locator('input[placeholder*="标题"], .d-text').first
        title_box.click()
        for ch in title[:20]:
            title_box.type(ch, delay=random.randint(38, 105))

        editor = page.locator('[contenteditable="true"], #post-textarea').first
        editor.click()
        for line in body.splitlines():
            if line:
                editor.type(line, delay=random.randint(18, 45))
            page.keyboard.press("Enter")
            time.sleep(random.uniform(0.15, 0.4))

        if item_id:
            print(f"[XHS CDP] 已附带千帆商品卡 item_id={{item_id}} 挂载提示，请在草稿页确认勾选该商品。")

        draft_btn = page.locator('button:has-text("暂存离开"), button:has-text("存草稿")').first
        if draft_btn.count() > 0:
            draft_btn.click()
            print("[OK] 已安全存入小红书创作者中心草稿箱！请在手机或网页端扫一眼确认后点击发布。")
        else:
            print("[OK] 图文已自动填好，请在当前已打开的真实 Chrome 窗口核对无误后点击发布。")


def main() -> int:
    parser = argparse.ArgumentParser(description="小红书 L2 本机住宅 IP CDP 创作者草稿箱助手")
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9222", help="本机已登录 Chrome 远程调试地址")
    parser.add_argument("--images", nargs="*", default=[], help="本地导出的 3:4 套卡 PNG 路径列表")
    parser.add_argument("--title", default=DEFAULT_TITLE, help="笔记标题 (<=20字)")
    parser.add_argument("--item-id", default="", help="开通千帆个人店后绑定的商品卡 item_id")
    parser.add_argument("--state-file", default=str(Path.home() / ".xhs_cdp_rate_guard.json"))
    parser.add_argument("--dry-check", action="store_true", help="仅运行机房环境自检与频控校验")
    args = parser.parse_args()

    assert_not_cloud_datacenter_env()
    rate_status = enforce_daily_publish_rate_limit(Path(args.state_file))
    print(f"[SAFE] 住宅环境自检与频控通过: {{rate_status}}")
    if args.dry_check:
        return 0
    if not args.images:
        raise SystemExit("请通过 --images 传入从看板导出的 3:4 套卡 PNG 文件路径")
    upload_draft_over_cdp(args.cdp_url, args.images, args.title, DEFAULT_BODY, item_id=args.item_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def build_xhs_omnichannel_pack(
    snap: BeachheadWedgeSnapshot,
    *,
    shop_opened: bool = False,
) -> XiaohongshuOmnichannelPack:
    is_ecom = snap.wedge_id == "cross_border_ecom"
    top = snap.records[0] if snap.records else None

    if is_ecom:
        raw_title = "竞品降价60%别盲跟！变体清尾货鉴别表"
        raw_body = (
            "很多跨境运营看到对手独立站或Listing突然挂出4折低价，第一反应就是跟着调低自家售价，结果直接掉进大坑！\n\n"
            f"今天巡检实盘刚抓到典型案例（{top.buyer_or_brand if top else '头部出海大牌'}）："
            "表面直降近60%，但深扒变体级库存就会发现主销黑白两色早已0库存断货，只剩最后1个冷门色在清尾货。\n"
            "如果你贸然下调主销款 Sale Price，会直接击穿亚马逊30天最低参考价 Was Price，接下来一个月大促提报全部受限！\n\n"
            "我把【变体有货比 + 内部SKU编码 + 后台隐藏营销暗标 + 英文截流词】整理成了18列飞书多维表格，每4小时卡死美东美西零点和晚高峰自动盯盘（没变化绝不刷屏）。"
        )
        hashtags = ["#跨境电商运营", "#亚马逊运营", "#独立站出海", "#飞书多维表格", "#竞品分析"]
        unopened_cta = (
            "【未开千帆店 · 100%零限流转化钩子】\n"
            "1. 在小红书App『创作者中心 → 群聊』建一个官方粉丝群《跨境竞品断货调价18维早报群》，发笔记时直接勾选【关联群聊】（官方原生组件，绝不限流！）；\n"
            "2. 置顶评论话术：『今日最新抓到的4大出海品牌18列断货与清尾货实测表，已放进笔记下方官方群公告，进群直接看在线表～』"
        )
    else:
        raw_title = "医院招标别只刷公告！早30天锁采购意向"
        raw_body = (
            "做医疗器械和检验耗材的同行都懂：等你看到医院正式公开招标挂网，往往留给准备的时间已经非常被动了。\n\n"
            f"真正高胜率的两个黄金窗口：一是提前30天披露的【政府采购意向】，二是首轮不足3家触发的【废标流标二次重招】（比如刚抓到的 {top.buyer_or_brand if top else '公立医院'} 最新挂网动态）。\n\n"
            "用自动化巡检每天早晚两班过滤掉食堂物业杂讯，只把本省公立医院设备耗材与高校科研仪器标讯推到飞书在线表，每天早会3分钟就能分完单。"
        )
        hashtags = ["#医疗器械销售", "#医疗招投标", "#政府采购", "#飞书多维表格", "#销售提效工具"]
        unopened_cta = (
            "【未开千帆店 · 100%零限流转化钩子】\n"
            "1. 在小红书App建官方粉丝群《分省公立医院器械耗材标讯早报群》并挂载到笔记底部；\n"
            "2. 置顶评论话术：『各省最新公立医院设备耗材采购意向与重招清单已同步到下方官方群公告，进群自取在线表格核对原出处～』"
        )

    clean_title = sanitize_xhs_copy(raw_title)[:20]
    clean_body = sanitize_xhs_copy(raw_body)
    clean_cta = sanitize_xhs_copy(unopened_cta)
    cards_svgs = build_xhs_6card_3x4_svgs(snap, shop_opened=shop_opened)

    anti_ban_ok = (
        check_xhs_anti_ban(clean_title)
        and check_xhs_anti_ban(clean_body)
        and all(check_xhs_anti_ban(svg) for svg in cards_svgs)
    )

    annual_fen = 49900 if is_ecom else 69900
    ark_payload = {
        "method": "item.createSpu",
        "endpoint": XiaohongshuArkClient.ENDPOINT,
        "image_spec_guard": "width 750~1242px (default 1000x1333), <=2MB",
        "param": {
            "name": f"飞书实时监控订阅 · {snap.wedge_title[:18]}",
            "available": True,
            "skus": [
                {"sku_name": "7天VIP实时飞书表试阅（含5个定制源）", "price": 990, "stock": 500},
                {"sku_name": "包年团队标准版（在线活文档+飞书群直推）", "price": annual_fen, "stock": 200},
            ],
        },
    }

    return XiaohongshuOmnichannelPack(
        shop_opened=shop_opened,
        publish_modes_enabled=["L1_mobile_5s_wakeup_share", "L2_local_residential_cdp_drafter"],
        note_title=clean_title,
        note_body=clean_body,
        hashtags=hashtags,
        unopened_shop_safe_cta=clean_cta,
        anti_ban_passed=anti_ban_ok,
        cards_3x4_svgs=cards_svgs,
        l1_wakeup_deeplink="xhsdiscover://post",
        l2_cdp_drafter_py=render_xhs_l2_cdp_drafter_py(snap.wedge_id, clean_title, clean_body, hashtags),
        ark_spu_create_payload=ark_payload,
    )
