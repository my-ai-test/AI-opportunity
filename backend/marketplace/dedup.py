from __future__ import annotations

import re
from typing import Any

from backend.models import (
    MarketStage,
    MarketplaceOpportunity,
    MonetizationOpportunity,
)

# Longest-first generic filler terms that should not fragment identical business opportunities
TITLE_NOISE_WORDS: tuple[str, ...] = (
    "全链路",
    "自动化",
    "流水线",
    "系统",
    "平台",
    "矩阵",
    "工厂",
    "管线",
    "服务",
    "方案",
    "自动",
    "变现",
    "赚钱",
    "基于",
    "驱动",
    "引擎",
    "模式",
    "闭环",
)

STAGE_PRIORITY: dict[MarketStage, int] = {
    MarketStage.L3_HIGH_VALUE: 5,
    MarketStage.L2_FEASIBLE: 4,
    MarketStage.FALSIFIED: 3,
    MarketStage.L1_SANDBOX: 2,
    MarketStage.L0_CANDIDATE: 1,
}

MIN_TITLE_SIMILARITY_GUARD = 0.42
HIGH_TITLE_MERGE_THRESHOLD = 0.68
COMPOSITE_MERGE_THRESHOLD = 0.40


def strip_parenthetical_clauses(text: str) -> str:
    """Removes parenthetical or bracketed qualifiers while falling back to original if empty."""
    raw = (text or "").strip()
    stripped = re.sub(r"（[^）]*）|\([^)]*\)|【[^】]*】|\[[^\]]*\]", " ", raw).strip()
    return stripped or raw


def _extract_numbered_markers(text: str) -> set[str]:
    return set(re.findall(r"#\s*(\d+)", text or ""))


def extract_semantic_shingles(text: str, *, drop_noise: bool = True) -> set[str]:
    """Extracts ASCII word tokens and CJK 2-gram shingles for zero-dependency semantic comparison."""
    norm = (text or "").lower().strip()
    if not norm:
        return set()

    if drop_noise:
        norm = re.sub(r"\bai\b", " ", norm)
        # Treat Chinese grammatical conjunctions/particles as phrase delimiters rather than word chars
        norm = re.sub(r"[与和及或的之并跟向给为]+", " ", norm)
        for noise in TITLE_NOISE_WORDS:
            norm = norm.replace(noise, "")

    shingles: set[str] = set()
    for word in re.findall(r"[a-z0-9]+", norm):
        if len(word) >= 2:
            shingles.add(word)

    for cjk_seg in re.findall(r"[\u4e00-\u9fff]+", norm):
        if len(cjk_seg) == 1:
            shingles.add(cjk_seg)
        else:
            for idx in range(len(cjk_seg) - 1):
                shingles.add(cjk_seg[idx : idx + 2])
    return shingles


def build_canonical_key(track_value: str, title: str) -> str:
    """Produces a deterministic canonical business key invariant to word-order swaps & bracket suffixes."""
    core_title = strip_parenthetical_clauses(title)
    tokens = sorted(extract_semantic_shingles(core_title, drop_noise=True))
    return f"{track_value}:{'|'.join(tokens)}"


def dice_similarity(set_a: set[str], set_b: set[str]) -> float:
    if not set_a or not set_b:
        return 0.0
    return (2.0 * len(set_a & set_b)) / (len(set_a) + len(set_b))


def containment_similarity(set_a: set[str], set_b: set[str]) -> float:
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / min(len(set_a), len(set_b))


def compute_title_similarity(title_a: str, title_b: str) -> float:
    nums_a = _extract_numbered_markers(title_a)
    nums_b = _extract_numbered_markers(title_b)
    if nums_a and nums_b and nums_a.isdisjoint(nums_b):
        return 0.0

    main_a = extract_semantic_shingles(strip_parenthetical_clauses(title_a), drop_noise=True)
    main_b = extract_semantic_shingles(strip_parenthetical_clauses(title_b), drop_noise=True)
    full_a = extract_semantic_shingles(title_a, drop_noise=True)
    full_b = extract_semantic_shingles(title_b, drop_noise=True)

    main_dice = dice_similarity(main_a, main_b)
    full_dice = dice_similarity(full_a, full_b)
    contain_boost = (
        0.88 * containment_similarity(main_a, main_b)
        if min(len(main_a), len(main_b)) >= 4
        else 0.0
    )
    full_contain_boost = (
        0.84 * containment_similarity(full_a, full_b)
        if min(len(full_a), len(full_b)) >= 5
        else 0.0
    )
    return round(max(main_dice, full_dice, contain_boost, full_contain_boost), 4)


PLATFORM_NOISE_WORDS: tuple[str, ...] = (
    "服务商",
    "主社群",
    "外包群",
    "外包商",
    "社群",
    "后台",
    "市场",
    "商城",
    "应用商店",
    "商店",
    "生态",
    "场景",
    "工单",
    "订阅页",
    "订阅",
    "站外引流",
    "商品视频",
)


def compute_platform_similarity(platforms_a: list[str], platforms_b: list[str]) -> float:
    raw_a = " ".join(platforms_a or [])
    raw_b = " ".join(platforms_b or [])
    for pw in PLATFORM_NOISE_WORDS:
        raw_a = raw_a.replace(pw, " ")
        raw_b = raw_b.replace(pw, " ")
    tokens_a = extract_semantic_shingles(raw_a, drop_noise=True)
    tokens_b = extract_semantic_shingles(raw_b, drop_noise=True)
    return round(max(dice_similarity(tokens_a, tokens_b), 0.85 * containment_similarity(tokens_a, tokens_b)), 4)


def compute_opportunity_similarity(
    *,
    track_a: str,
    title_a: str,
    platforms_a: list[str],
    tagline_a: str,
    track_b: str,
    title_b: str,
    platforms_b: list[str],
    tagline_b: str,
) -> dict[str, Any]:
    """Evaluates multi-dimensional semantic similarity between two same-track opportunities."""
    if track_a != track_b:
        return {
            "is_duplicate": False,
            "exact_canonical": False,
            "title_similarity": 0.0,
            "platform_similarity": 0.0,
            "tagline_similarity": 0.0,
            "composite_similarity": 0.0,
        }

    key_a = build_canonical_key(track_a, title_a)
    key_b = build_canonical_key(track_b, title_b)
    nums_a = _extract_numbered_markers(title_a)
    nums_b = _extract_numbered_markers(title_b)
    distinct_numbered = bool(nums_a and nums_b and nums_a.isdisjoint(nums_b))
    exact_canonical = bool(key_a == key_b and not key_a.endswith(":") and not distinct_numbered)

    title_sim = compute_title_similarity(title_a, title_b)
    platform_sim = compute_platform_similarity(platforms_a, platforms_b)
    tagline_sim = round(
        dice_similarity(
            extract_semantic_shingles(tagline_a, drop_noise=True),
            extract_semantic_shingles(tagline_b, drop_noise=True),
        ),
        4,
    )
    composite_sim = round(0.55 * title_sim + 0.25 * platform_sim + 0.20 * tagline_sim, 4)

    is_dup = bool(
        exact_canonical
        or title_sim >= HIGH_TITLE_MERGE_THRESHOLD
        or (title_sim >= MIN_TITLE_SIMILARITY_GUARD and composite_sim >= COMPOSITE_MERGE_THRESHOLD)
    )
    return {
        "is_duplicate": is_dup,
        "exact_canonical": exact_canonical,
        "title_similarity": title_sim,
        "platform_similarity": platform_sim,
        "tagline_similarity": tagline_sim,
        "composite_similarity": composite_sim,
    }


def find_best_matching_marketplace_item(
    opp: MonetizationOpportunity,
    candidates: list[MarketplaceOpportunity],
) -> MarketplaceOpportunity | None:
    """Finds the best canonical match in existing marketplace records for an incoming opportunity."""
    by_fp = {c.fingerprint: c for c in candidates}
    if opp.fingerprint in by_fp:
        return by_fp[opp.fingerprint]

    if opp.matched_fingerprint and opp.matched_fingerprint in by_fp:
        explicit_target = by_fp[opp.matched_fingerprint]
        if explicit_target.track == opp.track:
            return explicit_target

    best_item: MarketplaceOpportunity | None = None
    best_score = -1.0
    for cand in candidates:
        if cand.track != opp.track:
            continue
        metrics = compute_opportunity_similarity(
            track_a=opp.track.value,
            title_a=opp.title,
            platforms_a=opp.target_platforms,
            tagline_a=opp.tagline,
            track_b=cand.track.value,
            title_b=cand.title,
            platforms_b=cand.target_platforms,
            tagline_b=cand.tagline,
        )
        if not metrics["is_duplicate"]:
            continue
        rank_score = (
            (1.0 if metrics["exact_canonical"] else 0.0)
            + metrics["composite_similarity"]
            + 0.02 * STAGE_PRIORITY.get(cand.stage, 1)
        )
        if rank_score > best_score:
            best_score = rank_score
            best_item = cand
    return best_item


def matches_falsified_memory(
    opp: MonetizationOpportunity,
    falsified_memory: list[dict[str, Any]] | None,
) -> bool:
    """Checks whether an opportunity matches a disproven graveyard record by fingerprint or semantics."""
    if not falsified_memory:
        return False
    for entry in falsified_memory:
        fp = str(entry.get("fingerprint") or "")
        if fp and (opp.fingerprint == fp or opp.matched_fingerprint == fp):
            return True
        f_track = str(entry.get("track") or "")
        f_title = str(entry.get("title") or "")
        if not f_track or not f_title or f_track != opp.track.value:
            continue
        title_sim = compute_title_similarity(opp.title, f_title)
        key_match = build_canonical_key(opp.track.value, opp.title) == build_canonical_key(f_track, f_title)
        if key_match or title_sim >= 0.60:
            return True
    return False


def choose_primary_and_secondary(
    item_a: MarketplaceOpportunity,
    item_b: MarketplaceOpportunity,
) -> tuple[MarketplaceOpportunity, MarketplaceOpportunity]:
    """Chooses the higher-maturity record as primary when compacting two duplicate marketplace items."""
    def _sort_key(it: MarketplaceOpportunity) -> tuple[int, int, int, int, str]:
        return (
            STAGE_PRIORITY.get(it.stage, 1),
            1 if (it.pass_count > 0 or (it.latest_experiment and it.latest_experiment.passed)) else 0,
            it.composite_value_score,
            1 if it.bookmarked else 0,
            # Invert timestamp tie-breaker via string comparison separately if equal
            f"{9999999999 - hash(it.first_seen_at or it.fingerprint) % 1000000:010d}",
        )

    key_a = (
        STAGE_PRIORITY.get(item_a.stage, 1),
        1 if (item_a.pass_count > 0 or (item_a.latest_experiment and item_a.latest_experiment.passed)) else 0,
        item_a.composite_value_score,
        1 if item_a.bookmarked else 0,
    )
    key_b = (
        STAGE_PRIORITY.get(item_b.stage, 1),
        1 if (item_b.pass_count > 0 or (item_b.latest_experiment and item_b.latest_experiment.passed)) else 0,
        item_b.composite_value_score,
        1 if item_b.bookmarked else 0,
    )
    if key_a > key_b:
        return item_a, item_b
    if key_b > key_a:
        return item_b, item_a
    # Tie-breaker: keep the earlier-seen historical entry
    if (item_a.first_seen_at or "") <= (item_b.first_seen_at or ""):
        return item_a, item_b
    return item_b, item_a


def merge_unique_strings(base: list[str], extra: list[str], limit: int = 8) -> list[str]:
    seen: set[str] = set()
    merged: list[str] = []
    for raw in [*(base or []), *(extra or [])]:
        clean = str(raw or "").strip()
        if not clean:
            continue
        low = clean.lower()
        if low in seen:
            continue
        seen.add(low)
        merged.append(clean)
        if len(merged) >= limit:
            break
    return merged


def merge_reference_links(
    base: list[dict[str, str]],
    extra: list[dict[str, str]],
    limit: int = 6,
) -> list[dict[str, str]]:
    seen_urls: set[str] = set()
    merged: list[dict[str, str]] = []
    for item in [*(base or []), *(extra or [])]:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        merged.append({"title": str(item.get("title") or "参考入口"), "url": url})
        if len(merged) >= limit:
            break
    return merged
