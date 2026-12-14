from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import os
import xml.etree.ElementTree as ET
import httpx

from backend.models import SourceSignal

logger = logging.getLogger(__name__)


def _make_id(prefix: str, url: str) -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}_{digest}"


class MultiSourceCollector:
    """Concurrently collects real-time AI research, engineering, product, and bounty signals."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout
        self.headers = {
            "User-Agent": "AI-Opportunity-Radar/1.0 (+https://github.com/my-ai-test/AI-opportunity)",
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
            return self._fallback_signals()

        # Deduplicate by URL preserving order
        seen_urls: set[str] = set()
        unique: list[SourceSignal] = []
        for sig in signals:
            if sig.url not in seen_urls:
                seen_urls.add(sig.url)
                unique.append(sig)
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
                )
            )
        return out

    async def _fetch_hackernews_ai(self, client: httpx.AsyncClient) -> list[SourceSignal]:
        resp = await client.get(
            "https://hn.algolia.com/api/v1/search",
            params={
                "query": "Show HN AI agent OR LLM automation OR video generation",
                "tags": "story",
                "hitsPerPage": 8,
            },
        )
        resp.raise_for_status()
        hits = resp.json().get("hits", [])
        out: list[SourceSignal] = []
        for hit in hits[:8]:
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
                )
            )
        return out

    async def _fetch_github_bounties(self, client: httpx.AsyncClient) -> list[SourceSignal]:
        resp = await client.get(
            "https://api.github.com/search/issues",
            params={
                "q": "label:bounty state:open",
                "sort": "created",
                "order": "desc",
                "per_page": 6,
            },
            headers=self.github_headers,
        )
        resp.raise_for_status()
        items = resp.json().get("items", [])
        out: list[SourceSignal] = []
        for issue in items[:6]:
            html_url = issue.get("html_url") or ""
            title = (issue.get("title") or "").strip()
            body = (issue.get("body") or "").strip().replace("\n", " ")
            comments = issue.get("comments", 0)
            if not html_url or not title:
                continue
            out.append(
                SourceSignal(
                    id=_make_id("bounty", html_url),
                    source_type="github_bounty",
                    source_label="GitHub 实时开源悬赏单",
                    title=title,
                    url=html_url,
                    summary=body[:240] if body else "开源仓库公开悬赏开发任务，适合 Coding Agent 辅助定位、编写测试并提交 PR 交付。",
                    metrics=f"Open Bounty · 💬 {comments}",
                    published_at=(issue.get("created_at") or "")[:10],
                    tags=["bounty", "monetization", "auto-dev"],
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
            ),
            SourceSignal(
                id="curated_3",
                source_type="curated",
                source_label="GitHub 实时开源悬赏单",
                title="Algora & GitHub Open Bounties 标准化 Bug 修复与连接器开发悬赏池",
                url="https://algora.io/bounties",
                summary="大量 $50-$800 的标准化 SDK 适配、单元测试补齐、文档与爬虫连接器任务支持 PR 验收自动打款。",
                metrics="$50-$800 / PR",
                published_at=today,
                tags=["bounty", "auto-dev"],
            ),
        ]
