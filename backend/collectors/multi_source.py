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


def extract_payout_hint(text: str, default_hint: str = "开放悬赏/按单报价") -> str:
    """Extracts explicit monetary bounty or budget markers ($250, 150 USD, ¥500) from issue/post text."""
    raw = text or ""
    usd_symbol = re.search(r"\$\s*(\d[\d,]*(?:\.\d+)?)", raw)
    if usd_symbol:
        return f"${usd_symbol.group(1)}"
    usd_word = re.search(r"\b(\d[\d,]*(?:\.\d+)?)\s*USD\b", raw, flags=re.IGNORECASE)
    if usd_word:
        return f"${usd_word.group(1)}"
    cny_symbol = re.search(r"[¥￥]\s*(\d[\d,]*)", raw)
    if cny_symbol:
        return f"¥{cny_symbol.group(1)}"
    if re.search(r"algora|polar\.sh|gitcoin|opire", raw, flags=re.IGNORECASE):
        return "托管悬赏任务"
    return default_hint


def infer_signal_tracks(title: str, summary: str, source_type: str) -> list[str]:
    """Maps a live demand or supply signal to matching MonetizationTrack values."""
    blob = f"{title} {summary}".lower()
    tracks: list[str] = []

    if source_type == "github_bounty" or re.search(r"bounty|sdk|plugin|cli|bug|fix|test|api|pr\b|issue", blob):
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
        if source_type == "github_bounty":
            tracks.append(MonetizationTrack.AUTO_DEV.value)
        else:
            tracks.append(MonetizationTrack.MICRO_SAAS.value)
    return list(dict.fromkeys(tracks))


def enrich_payable_lead_signal(sig: SourceSignal) -> SourceSignal:
    """Backfills payable_lead intent, payout hint, and track tags on historical or live SourceSignal items."""
    is_lead = (
        sig.signal_intent == "payable_lead"
        or sig.source_type in {"github_bounty", "hn_demand"}
        or "bounty" in (sig.tags or [])
        or sig.title.lower().startswith("ask hn:")
    )
    if is_lead:
        sig.signal_intent = "payable_lead"
        if not sig.estimated_payout:
            default_lbl = "B端/开发者付费痛点" if sig.source_type == "hn_demand" else "开放悬赏/按单报价"
            sig.estimated_payout = extract_payout_hint(f"{sig.title} {sig.summary} {sig.metrics}", default_lbl)
    if not sig.monetization_tracks:
        sig.monetization_tracks = infer_signal_tracks(sig.title, sig.summary, sig.source_type)
    return sig


class MultiSourceCollector:
    """Concurrently collects real-time AI research, engineering, product, and payable buyer-lead signals."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout
        self.headers = {
            "User-Agent": "AI-Opportunity-Radar/2.2 (+https://github.com/my-ai-test/AI-opportunity)",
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
                "query": "Show HN AI agent OR LLM automation OR video generation",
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
        resp = await client.get(
            "https://api.github.com/search/issues",
            params={
                "q": 'label:bounty state:open is:issue',
                "sort": "updated",
                "order": "desc",
                "per_page": 8,
            },
            headers=self.github_headers,
        )
        resp.raise_for_status()
        items = resp.json().get("items", [])
        out: list[SourceSignal] = []
        for issue in items[:8]:
            html_url = issue.get("html_url") or ""
            title = (issue.get("title") or "").strip()
            body = (issue.get("body") or "").strip().replace("\n", " ")
            comments = issue.get("comments", 0)
            if not html_url or not title:
                continue
            payout = extract_payout_hint(f"{title} {body}", "开放悬赏单")
            tracks = infer_signal_tracks(title, body, "github_bounty")
            out.append(
                SourceSignal(
                    id=_make_id("bounty", html_url),
                    source_type="github_bounty",
                    source_label="GitHub 实时开源悬赏单",
                    title=title,
                    url=html_url,
                    summary=body[:240] if body else "开源仓库公开悬赏开发任务，适合 Coding Agent 辅助定位、编写测试并提交 PR 交付。",
                    metrics=f"{payout} · 💬 {comments}",
                    published_at=(issue.get("created_at") or "")[:10],
                    tags=["bounty", "monetization", "auto-dev"],
                    signal_intent="payable_lead",
                    estimated_payout=payout,
                    monetization_tracks=tracks,
                )
            )
        return out

    async def _fetch_hn_buyer_pain_leads(self, client: httpx.AsyncClient) -> list[SourceSignal]:
        """Collects real buyer pain-point & tool requests from Ask HN threads."""
        resp = await client.get(
            "https://hn.algolia.com/api/v1/search_by_date",
            params={
                "query": "automate OR monitoring OR SEO OR workflow OR scraping",
                "tags": "ask_hn",
                "hitsPerPage": 5,
            },
        )
        resp.raise_for_status()
        hits = resp.json().get("hits", [])
        out: list[SourceSignal] = []
        for hit in hits[:5]:
            title = (hit.get("title") or "").strip()
            object_id = hit.get("objectID") or ""
            if not title or not object_id:
                continue
            url = f"https://news.ycombinator.com/item?id={object_id}"
            story_text = re.sub(r"<[^>]+>", " ", str(hit.get("story_text") or "")).strip()
            points = hit.get("points") or 0
            comments = hit.get("num_comments") or 0
            tracks = infer_signal_tracks(title, story_text, "hn_demand")
            out.append(
                SourceSignal(
                    id=_make_id("lead_hn", url),
                    source_type="hn_demand",
                    source_label="HN 真实痛点买单求助",
                    title=title,
                    url=url,
                    summary=(story_text[:240] if story_text else "开发者/中小企业主真实业务痛点求助，可切入微SaaS监控或自动化诊断服务。"),
                    metrics=f"痛点线索 · ▲ {points} · 💬 {comments}",
                    published_at=(hit.get("created_at") or "")[:10],
                    tags=["demand-lead", "pain-point"],
                    signal_intent="payable_lead",
                    estimated_payout="B端/开发者付费痛点",
                    monetization_tracks=tracks,
                )
            )
        return out

    def _fallback_signals(self) -> list[SourceSignal]:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return [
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
                metrics="$250 · PR 合并自动结算",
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
                metrics="痛点线索 · 高付费意愿",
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
