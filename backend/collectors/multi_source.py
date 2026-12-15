from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import os
import re
import xml.etree.ElementTree as ET
import httpx

from backend.models import MonetizationTrack, SourceSignal

logger = logging.getLogger(__name__)


def _make_id(prefix: str, url: str) -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}_{digest}"


_PAYOUT_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\b(\d[\d,]*(?:\.\d+)?)\s*(USDC|USDT)\b", re.IGNORECASE), "", " {unit}"),
    (re.compile(r"\$\s*(\d[\d,]*(?:\.\d+)?)"), "$", ""),
    (re.compile(r"\b(\d[\d,]*(?:\.\d+)?)\s*USD\b", re.IGNORECASE), "$", ""),
    (re.compile(r"€\s*(\d[\d,]*(?:\.\d+)?)"), "€", ""),
    (re.compile(r"\b(\d[\d,]*(?:\.\d+)?)\s*EUR\b", re.IGNORECASE), "€", ""),
    (re.compile(r"£\s*(\d[\d,]*(?:\.\d+)?)"), "£", ""),
    (re.compile(r"[¥￥]\s*(\d[\d,]*(?:\.\d+)?)"), "¥", ""),
]

_NOISE_BOUNTY_REPO_PATTERNS = (
    "securebananalabs/bug-bounty",
    "splurt-station/",
)


def _format_amount(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return f"{int(round(val)):,}"
    return f"{val:,.2f}"


def extract_payout_hint(text: str, default_hint: str = "开放悬赏/按单报价") -> str:
    """Extracts explicit monetary bounty or budget markers ($250, 15 USDC, 500 USDT, €200, ¥500), rejecting $0 noise."""
    raw = text or ""
    best_label = ""
    best_usd_equiv = 0.0

    for pat, prefix, suffix_tpl in _PAYOUT_PATTERNS:
        for match in pat.finditer(raw):
            num_raw = match.group(1).replace(",", "")
            try:
                val = float(num_raw)
            except ValueError:
                continue
            if val < 1.0:
                continue
            unit = match.group(2).upper() if match.lastindex and match.lastindex >= 2 else ""
            usd_equiv = val / 7.2 if prefix == "¥" else val
            if usd_equiv > best_usd_equiv:
                best_usd_equiv = usd_equiv
                suffix = suffix_tpl.format(unit=unit) if suffix_tpl else ""
                best_label = f"{prefix}{_format_amount(val)}{suffix}"

    if best_label:
        return best_label
    if re.search(r"algora|polar\.sh|gitcoin|opire", raw, flags=re.IGNORECASE):
        return "托管悬赏任务"
    return default_hint


def _estimate_payout_usd(payout_text: str) -> float:
    raw = payout_text or ""
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)", raw)
    if not m:
        return 0.0
    try:
        val = float(m.group(1).replace(",", ""))
    except ValueError:
        return 0.0
    if "¥" in raw or "￥" in raw:
        return val / 7.2
    return val


def infer_signal_tracks(title: str, summary: str, source_type: str) -> list[str]:
    """Maps a live demand or supply signal to matching MonetizationTrack values without boilerplate cross-pollution."""
    title_low = (title or "").lower()
    blob = f"{title} {summary}".lower()
    tracks: list[str] = []

    if source_type == "github_bounty":
        tracks.append(MonetizationTrack.AUTO_DEV.value)
        if re.search(r"seo|audit|security|lighthouse|latency|diagnos|vulnerability", title_low):
            tracks.append(MonetizationTrack.PROBLEM_DIAGNOSIS.value)
        if re.search(r"monitor|scrape|crawler|rss|notion|feishu|webhook|feed", title_low):
            tracks.append(MonetizationTrack.MICRO_SAAS.value)
        if re.search(r"video|ffmpeg|tts|subtitle|render", title_low):
            tracks.append(MonetizationTrack.VIDEO_GEN.value)
        return list(dict.fromkeys(tracks))

    if re.search(r"bounty|sdk|plugin|cli|bug|fix|test|api|pr\b|issue", blob):
        tracks.append(MonetizationTrack.AUTO_DEV.value)
    if re.search(r"seo|audit|security|performance|lighthouse|latency|slow|crash|diagnos|log|体检|安全|性能", blob):
        tracks.append(MonetizationTrack.PROBLEM_DIAGNOSIS.value)
    if re.search(r"monitor|scrape|alert|notion|feishu|rss|newsletter|saas|cron|subscription|监控|订阅|抓取", blob):
        tracks.append(MonetizationTrack.MICRO_SAAS.value)
    if re.search(r"video|ffmpeg|tts|short|tiktok|youtube|avatar|animation|subtitle|视频|短剧|混剪", blob):
        tracks.append(MonetizationTrack.VIDEO_GEN.value)
    if re.search(r"design|card|poster|instagram|xiaohongshu|pinterest|copywriting|social|小红书|图文|排版", blob):
        tracks.append(MonetizationTrack.SOCIAL_MATRIX.value)
    if re.search(r"review|compare|qa|answer|quora|reddit|search|affiliate|评测|问答", blob):
        tracks.append(MonetizationTrack.QA_REVENUE.value)

    if not tracks:
        tracks.append(MonetizationTrack.MICRO_SAAS.value)
    return list(dict.fromkeys(tracks))


def score_payable_lead(
    sig: SourceSignal,
    *,
    assignee_count: int = 0,
    comment_count: int | None = None,
) -> SourceSignal:
    """Computes first-order monetization readiness_score (0-100), competition_level, and win_action_hint."""
    text_blob = f"{sig.title} {sig.summary} {sig.url}".lower()
    comments = comment_count
    if comments is None:
        m = re.search(r"💬\s*(\d+)", sig.metrics or "")
        comments = int(m.group(1)) if m else 1

    score = 68
    payout_usd = _estimate_payout_usd(sig.estimated_payout)
    if payout_usd >= 100:
        score += 22
    elif payout_usd >= 15:
        score += 16
    elif payout_usd >= 1:
        score += 10
    elif "托管悬赏" in (sig.estimated_payout or "") or "月付订阅" in (sig.estimated_payout or ""):
        score += 12

    is_draft_or_test = bool(re.search(r"\bdraft\b|\btestnet\b|\bwip\b", text_blob))
    is_noise_repo = any(pat in (sig.url or "").lower() for pat in _NOISE_BOUNTY_REPO_PATTERNS)
    if is_draft_or_test:
        score -= 30
    if is_noise_repo:
        score -= 28
    if assignee_count > 0:
        score -= 32

    if assignee_count > 0 or comments >= 10:
        competition: str = "high"
        score -= 14 if comments >= 10 else 0
    elif comments <= 3:
        competition = "low"
        score += 7 if comments == 0 else 4
    else:
        competition = "medium"

    sig.readiness_score = max(15, min(98, int(score)))
    sig.competition_level = competition  # type: ignore[assignment]

    if assignee_count > 0 or is_draft_or_test:
        sig.win_action_hint = "已被指派或处于草稿/测试网态，建议跳过优先切入高分无人认领单"
    elif sig.source_type == "github_bounty" and competition == "low":
        sig.win_action_hint = "无人认领·低竞争：先用工坊真机交付台生成最小单测与修复草案，再发 /attempt 锁定"
    elif sig.source_type == "hn_demand":
        sig.win_action_hint = "真实买方痛点：一键填入真机交付台产出专属体检补丁或监控样刊，附实测证据零阻力破冰"
    else:
        sig.win_action_hint = "中等竞争：投递前先核对最新评论是否已有打开的 PR，附带前置验证样稿抢占信任"
    return sig


def enrich_payable_lead_signal(sig: SourceSignal) -> SourceSignal:
    """Backfills payable_lead intent, payout hint, track tags, and readiness score on SourceSignal items."""
    is_lead = (
        sig.signal_intent == "payable_lead"
        or sig.source_type in {"github_bounty", "hn_demand"}
        or "bounty" in (sig.tags or [])
        or sig.title.lower().startswith("ask hn:")
    )
    if is_lead:
        sig.signal_intent = "payable_lead"
        if not sig.estimated_payout or sig.estimated_payout == "$0":
            default_lbl = "B端/开发者付费痛点" if sig.source_type == "hn_demand" else "开放悬赏/按单报价"
            sig.estimated_payout = extract_payout_hint(f"{sig.title} {sig.summary} {sig.metrics}", default_lbl)
        score_payable_lead(sig)
    if not sig.monetization_tracks:
        sig.monetization_tracks = infer_signal_tracks(sig.title, sig.summary, sig.source_type)
    return sig


def select_balanced_raw_signals(
    signals: list[SourceSignal],
    max_total: int = 28,
    min_payable_leads: int = 10,
) -> list[SourceSignal]:
    """Guarantees top payable buyer leads are never truncated out of report.raw_signals by tech_supply papers."""
    enriched = [enrich_payable_lead_signal(s) for s in signals]
    leads = sorted(
        [s for s in enriched if s.signal_intent == "payable_lead"],
        key=lambda x: x.readiness_score,
        reverse=True,
    )
    supply = [s for s in enriched if s.signal_intent != "payable_lead"]
    kept_leads = leads[:min(max_total, min_payable_leads)]
    supply_budget = max(0, max_total - len(kept_leads))
    return supply[:supply_budget] + kept_leads


class MultiSourceCollector:
    """Concurrently collects real-time AI research, engineering, product, and qualified payable buyer-lead signals."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout
        self.headers = {
            "User-Agent": "AI-Opportunity-Radar/2.4 (+https://github.com/my-ai-test/AI-opportunity)",
            "Accept": "application/json, application/xml, text/xml, */*",
        }
        gh_token = os.getenv("GITHUB_TOKEN", "").strip()
        self.github_headers = {"Authorization": f"Bearer {gh_token}"} if gh_token else {}

    async def collect_all(self) -> list[SourceSignal]:
        async with httpx.AsyncClient(timeout=self.timeout, headers=self.headers, follow_redirects=True) as client:
            results = await asyncio.gather(
                self._fetch_huggingface_papers(client),
                self._fetch_arxiv_ai(client),
                self._fetch_github_trending_ai(client),
                self._fetch_hackernews_ai(client),
                self._fetch_github_bounties(client),
                self._fetch_hn_buyer_pain_leads(client),
                return_exceptions=True,
            )

        signals: list[SourceSignal] = []
        for batch in results:
            if isinstance(batch, Exception):
                logger.warning("Signal collector source failed: %s", batch)
                continue
            signals.extend(batch)

        if not signals:
            logger.info("No live network signals fetched; using offline baseline signals.")
            return [enrich_payable_lead_signal(s) for s in self._fallback_signals()]

        seen_urls: set[str] = set()
        unique: list[SourceSignal] = []
        for sig in signals:
            if sig.url not in seen_urls:
                seen_urls.add(sig.url)
                unique.append(enrich_payable_lead_signal(sig))
        return unique

    async def _fetch_huggingface_papers(self, client: httpx.AsyncClient) -> list[SourceSignal]:
        resp = await client.get("https://huggingface.co/api/daily_papers?limit=8")
        resp.raise_for_status()
        items = resp.json()
        out: list[SourceSignal] = []
        for item in items[:8]:
            paper = item.get("paper") or {}
            pid = paper.get("id") or item.get("id") or ""
            title = (paper.get("title") or item.get("title") or "").strip().replace("\n", " ")
            summary = (paper.get("summary") or "").strip().replace("\n", " ")
            upvotes = paper.get("upvotes") or item.get("numComments") or 0
            if not pid or not title:
                continue
            url = f"https://huggingface.co/papers/{pid}"
            out.append(
                SourceSignal(
                    id=_make_id("hf", url),
                    source_type="huggingface",
                    source_label="HuggingFace Daily Papers",
                    title=title,
                    url=url,
                    summary=summary[:320],
                    metrics=f"Upvotes: {upvotes}",
                    published_at=(paper.get("publishedAt") or "")[:10],
                    tags=["paper", "foundation-model"],
                    signal_intent="tech_supply",
                )
            )
        return out

    async def _fetch_arxiv_ai(self, client: httpx.AsyncClient) -> list[SourceSignal]:
        url = (
            "https://export.arxiv.org/api/query?"
            "search_query=cat:cs.AI+OR+cat:cs.CL+OR+cat:cs.CV&sortBy=submittedDate&sortOrder=descending&max_results=6"
        )
        resp = await client.get(url)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        out: list[SourceSignal] = []
        for entry in root.findall("atom:entry", ns):
            title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip().replace("\n", " ")
            summary = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip().replace("\n", " ")
            link = (entry.findtext("atom:id", default="", namespaces=ns) or "").strip()
            published = (entry.findtext("atom:published", default="", namespaces=ns) or "")[:10]
            if not title or not link:
                continue
            out.append(
                SourceSignal(
                    id=_make_id("arxiv", link),
                    source_type="arxiv",
                    source_label="ArXiv AI/CL/CV",
                    title=title,
                    url=link,
                    summary=summary[:300],
                    metrics="Preprint Research",
                    published_at=published,
                    tags=["arxiv", "research"],
                    signal_intent="tech_supply",
                )
            )
        return out

    async def _fetch_github_trending_ai(self, client: httpx.AsyncClient) -> list[SourceSignal]:
        since_date = (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%d")
        query = f"ai agent created:>{since_date}"
        resp = await client.get(
            "https://api.github.com/search/repositories",
            params={"q": query, "sort": "stars", "order": "desc", "per_page": 8},
            headers=self.github_headers,
        )
        resp.raise_for_status()
        items = resp.json().get("items", [])
        out: list[SourceSignal] = []
        for repo in items[:8]:
            html_url = repo.get("html_url") or ""
            full_name = repo.get("full_name") or ""
            desc = (repo.get("description") or "").strip()
            stars = repo.get("stargazers_count", 0)
            lang = repo.get("language") or "Multi"
            if not html_url or not full_name:
                continue
            out.append(
                SourceSignal(
                    id=_make_id("gh", html_url),
                    source_type="github_repo",
                    source_label="GitHub 热门开源",
                    title=f"{full_name}: {desc[:90]}" if desc else full_name,
                    url=html_url,
                    summary=desc[:300],
                    metrics=f"★ {stars} · {lang}",
                    published_at=(repo.get("created_at") or "")[:10],
                    tags=["open-source", "toolchain"],
                    signal_intent="tech_supply",
                )
            )
        return out

    async def _fetch_hackernews_ai(self, client: httpx.AsyncClient) -> list[SourceSignal]:
        resp = await client.get(
            "https://hn.algolia.com/api/v1/search",
            params={
                "query": "Show HN AI agent",
                "tags": "story",
                "hitsPerPage": 6,
            },
        )
        resp.raise_for_status()
        hits = resp.json().get("hits", [])
        out: list[SourceSignal] = []
        for hit in hits[:6]:
            title = (hit.get("title") or "").strip()
            object_id = hit.get("objectID") or ""
            url = hit.get("url") or f"https://news.ycombinator.com/item?id={object_id}"
            points = hit.get("points") or 0
            comments = hit.get("num_comments") or 0
            if not title:
                continue
            out.append(
                SourceSignal(
                    id=_make_id("hn", url),
                    source_type="hackernews",
                    source_label="Hacker News 产品风向",
                    title=title,
                    url=url,
                    summary=f"HN 社区热度 {points} 赞 / {comments} 讨论，聚焦 AI 工程与商业化场景落地。",
                    metrics=f"▲ {points} · 💬 {comments}",
                    published_at=(hit.get("created_at") or "")[:10],
                    tags=["product", "application"],
                    signal_intent="tech_supply",
                )
            )
        return out

    async def _fetch_github_bounties(self, client: httpx.AsyncClient) -> list[SourceSignal]:
        queries = [
            '("algora" OR "polar.sh" OR "USD" OR "USDC" OR "$") label:bounty state:open is:issue no:assignee',
            "label:bounty state:open is:issue no:assignee",
        ]
        responses = await asyncio.gather(
            *[
                client.get(
                    "https://api.github.com/search/issues",
                    params={"q": q, "sort": "updated", "order": "desc", "per_page": 8},
                    headers=self.github_headers,
                )
                for q in queries
            ],
            return_exceptions=True,
        )
        raw_issues: list[dict] = []
        seen_urls: set[str] = set()
        for resp in responses:
            if isinstance(resp, Exception) or resp.status_code >= 400:
                continue
            for issue in resp.json().get("items", []):
                u = issue.get("html_url") or ""
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    raw_issues.append(issue)

        candidates: list[SourceSignal] = []
        for issue in raw_issues:
            html_url = issue.get("html_url") or ""
            title = (issue.get("title") or "").strip()
            body = (issue.get("body") or "").strip().replace("\n", " ")
            comments = int(issue.get("comments") or 0)
            assignees = issue.get("assignees") or []
            if not html_url or not title:
                continue
            low_url = html_url.lower()
            if any(pat in low_url for pat in _NOISE_BOUNTY_REPO_PATTERNS):
                continue
            if re.search(r"\bdraft\b|\btestnet\b", title.lower()):
                continue

            payout = extract_payout_hint(f"{title} {body[:600]}", "开放悬赏单")
            tracks = infer_signal_tracks(title, body[:400], "github_bounty")
            sig = SourceSignal(
                id=_make_id("bounty", html_url),
                source_type="github_bounty",
                source_label="GitHub 实时开源悬赏单",
                title=title,
                url=html_url,
                summary=body[:240] if body else "开源仓库公开悬赏开发任务，适合先产出 Fail-to-Pass 单测并提交 PR 结算。",
                metrics=f"{payout} · 💬 {comments}",
                published_at=(issue.get("created_at") or "")[:10],
                tags=["bounty", "monetization", "auto-dev"],
                signal_intent="payable_lead",
                estimated_payout=payout,
                monetization_tracks=tracks,
            )
            score_payable_lead(sig, assignee_count=len(assignees), comment_count=comments)
            candidates.append(sig)

        candidates.sort(key=lambda s: s.readiness_score, reverse=True)
        return candidates[:8]

    async def _fetch_hn_buyer_pain_leads(self, client: httpx.AsyncClient) -> list[SourceSignal]:
        """Collects real buyer pain-point & tool requests from Ask HN threads using valid single-term Algolia queries."""
        keywords = ("monitoring", "SEO", "scraping", "alternative", "automate")
        responses = await asyncio.gather(
            *[
                client.get(
                    "https://hn.algolia.com/api/v1/search_by_date",
                    params={
                        "query": kw,
                        "tags": "ask_hn",
                        "restrictSearchableAttributes": "title",
                        "hitsPerPage": 5,
                    },
                )
                for kw in keywords
            ],
            return_exceptions=True,
        )
        buyer_intent_re = re.compile(
            r"tool|software|service|platform|app|recommend|alternative|monitor|seo|audit|scrape|workflow|automate|saas|api|alert|analytics",
            re.IGNORECASE,
        )
        excluded_re = re.compile(r"captcha|bypass|piracy|crack", re.IGNORECASE)
        seen_ids: set[str] = set()
        out: list[SourceSignal] = []
        for resp in responses:
            if isinstance(resp, Exception) or resp.status_code >= 400:
                continue
            for hit in resp.json().get("hits", []):
                object_id = str(hit.get("objectID") or "").strip()
                title = (hit.get("title") or "").strip()
                if not title or not object_id or object_id in seen_ids:
                    continue
                story_text = re.sub(r"<[^>]+>", " ", str(hit.get("story_text") or "")).strip()
                combined = f"{title} {story_text}"
                if excluded_re.search(combined) or not buyer_intent_re.search(title):
                    continue
                seen_ids.add(object_id)
                url = f"https://news.ycombinator.com/item?id={object_id}"
                points = int(hit.get("points") or 0)
                comments = int(hit.get("num_comments") or 0)
                tracks = infer_signal_tracks(title, story_text, "hn_demand")
                payout = extract_payout_hint(combined, "B端/开发者付费痛点")
                sig = SourceSignal(
                    id=_make_id("lead_hn", url),
                    source_type="hn_demand",
                    source_label="HN 真实痛点买单求助",
                    title=title,
                    url=url,
                    summary=(story_text[:240] if story_text else "开发者/中小企业主真实业务痛点求助，可切入微SaaS监控或自动化诊断补丁服务。"),
                    metrics=f"痛点线索 · ▲ {points} · 💬 {comments}",
                    published_at=(hit.get("created_at") or "")[:10],
                    tags=["demand-lead", "pain-point"],
                    signal_intent="payable_lead",
                    estimated_payout=payout,
                    monetization_tracks=tracks,
                )
                score_payable_lead(sig, assignee_count=0, comment_count=comments)
                out.append(sig)

        out.sort(key=lambda s: s.readiness_score, reverse=True)
        return out[:6]

    def _fallback_signals(self) -> list[SourceSignal]:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        items = [
            SourceSignal(
                id="curated_1",
                source_type="curated",
                source_label="AI Infra Monitor",
                title="FP4/INT4 混合量化与投机解码推理框架使得端云百万 Token 成本再降 60%",
                url="https://huggingface.co/papers",
                summary="新一代推理加速与KV Cache压缩方案大幅压低批量内容生产与长文档诊断的API边际成本。",
                metrics="Cost -60%",
                published_at=today,
                tags=["infra", "cost-reduction"],
                signal_intent="tech_supply",
            ),
            SourceSignal(
                id="curated_2",
                source_type="curated",
                source_label="GitHub 热门开源",
                title="MCP + Browser-Use 无头沙箱自动化工作流生态爆发",
                url="https://github.com/topics/mcp",
                summary="标准化工具调用协议结合视觉浏览器操作，让跨平台数据采集、工单诊断验收和图文排版发布实现端到端打通。",
                metrics="★ Trending",
                published_at=today,
                tags=["mcp", "agent", "browser-use"],
                signal_intent="tech_supply",
            ),
            SourceSignal(
                id="curated_3",
                source_type="github_bounty",
                source_label="GitHub 实时开源悬赏单",
                title="[$250 Bounty] Algora & GitHub 标准化连接器与自动化测试补齐悬赏池",
                url="https://algora.io/bounties",
                summary="大量 $50-$800 的标准化 SDK 适配、单元测试补齐、文档与爬虫连接器任务支持 PR 验收自动打款。",
                metrics="$250 · 💬 1",
                published_at=today,
                tags=["bounty", "auto-dev"],
                signal_intent="payable_lead",
                estimated_payout="$250",
                monetization_tracks=[MonetizationTrack.AUTO_DEV.value],
            ),
            SourceSignal(
                id="curated_4",
                source_type="hn_demand",
                source_label="HN 真实痛点买单求助",
                title="Ask HN: What lightweight competitor price & SEO monitoring tool actually works for small e-commerce?",
                url="https://news.ycombinator.com/ask",
                summary="中小独立站卖家迫切需要低成本自动化竞品价格异动飞书/Notion推送及网站SEO流失点自动体检修复包。",
                metrics="痛点线索 · ▲ 18 · 💬 2",
                published_at=today,
                tags=["demand-lead", "pain-point"],
                signal_intent="payable_lead",
                estimated_payout="月付订阅/单次体检需求",
                monetization_tracks=[
                    MonetizationTrack.MICRO_SAAS.value,
                    MonetizationTrack.PROBLEM_DIAGNOSIS.value,
                ],
            ),
        ]
        return [enrich_payable_lead_signal(s) for s in items]
