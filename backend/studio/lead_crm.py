from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from typing import Any

from backend.database import Database
from backend.ledger.service import RevenueLedgerService
from backend.llm import LLMClient
from backend.models import (
    LeadCrmState,
    LeadCrmUpdateRequest,
    LeadPitchRequest,
    LedgerEntryCreateRequest,
    MarketplaceOpportunity,
    MonetizationTrack,
    SourceSignal,
    SurvivalLedgerSummary,
    TailoredLeadPitch,
)
from backend.studio.packager import ExecutionStudioService, TRACK_PRICING_PLAYBOOKS

BEIJING_TZ = timezone(timedelta(hours=8))

BANNED_DIVERSION_RE = re.compile(r"(加\s*[vV微]|微信号|vx\s*[:：]?|稳赚不赔|日入过万|躺赚)")


def _now_bj_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def _sanitize_pitch_text(text: str) -> str:
    return BANNED_DIVERSION_RE.sub("合规站内沟通", text or "").strip()


class LeadConversionService:
    """Manages payable buyer-lead CRM lifecycle, automatic won-deal ledger entry, and tailored outreach pitches."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def update_lead_state(
        self, lead_id: str, req: LeadCrmUpdateRequest
    ) -> tuple[LeadCrmState, bool, bool, SurvivalLedgerSummary | None]:
        clean_fp = (req.linked_fingerprint or "").strip()
        if clean_fp:
            item = self.db.get_marketplace_item(clean_fp)
            if item is None:
                raise KeyError(f"未在机会市场中找到关联专案 {clean_fp}")

        existing = self.db.get_lead_state(lead_id)
        now_str = _now_bj_str()
        merged_fp = clean_fp or (existing.linked_fingerprint if existing else "")
        deal_amt = (
            round(float(req.deal_amount_yuan), 2)
            if req.deal_amount_yuan is not None
            else (existing.deal_amount_yuan if existing else 0.0)
        )
        note = (
            req.follow_up_note.strip()
            if req.follow_up_note is not None
            else (existing.follow_up_note if existing else "")
        )

        state = LeadCrmState(
            lead_id=lead_id,
            crm_status=req.crm_status,
            linked_fingerprint=merged_fp,
            deal_amount_yuan=max(0.0, deal_amt),
            follow_up_note=note,
            updated_at=now_str,
        )
        self.db.save_lead_state(state)

        ledger_recorded = False
        deduplicated = False
        summary: SurvivalLedgerSummary | None = None

        if state.crm_status == "won" and state.linked_fingerprint and state.deal_amount_yuan > 0:
            if self.db.get_marketplace_item(state.linked_fingerprint) is None:
                raise KeyError(f"未在机会市场中找到关联专案 {state.linked_fingerprint}")
            ledger_svc = RevenueLedgerService(self.db)
            _, deduplicated, _ = ledger_svc.record_entry(
                LedgerEntryCreateRequest(
                    fingerprint=state.linked_fingerprint,
                    entry_type="revenue",
                    amount_yuan=state.deal_amount_yuan,
                    units=1,
                    channel="买单线索签单转化",
                    external_order_id=f"lead_won_{lead_id}",
                    note=state.follow_up_note or f"实单线索 {lead_id} 签单回款自动入账",
                )
            )
            ledger_recorded = not deduplicated
            summary = ledger_svc.get_summary()

        return state, ledger_recorded, deduplicated, summary

    async def generate_tailored_pitch(self, req: LeadPitchRequest) -> TailoredLeadPitch:
        item = self.db.get_marketplace_item(req.fingerprint)
        if item is None:
            raise KeyError(f"未在机会市场中找到专案 {req.fingerprint}")

        studio = ExecutionStudioService(self.db)
        matched_lead: SourceSignal | None = None
        if req.lead_id:
            for sig in studio.list_payable_leads("ALL"):
                if sig.id == req.lead_id:
                    matched_lead = sig
                    break

        lead_id = req.lead_id or (matched_lead.id if matched_lead else "custom_lead")
        lead_title = (req.lead_title or (matched_lead.title if matched_lead else "") or item.title).strip()
        lead_summary = (req.lead_summary or (matched_lead.summary if matched_lead else "") or item.tagline).strip()
        lead_url = (req.lead_url or (matched_lead.url if matched_lead else "")).strip()
        payout = (req.estimated_payout or (matched_lead.estimated_payout if matched_lead else "") or "按交付效果结算").strip()

        tiers = TRACK_PRICING_PLAYBOOKS.get(
            item.track.value, TRACK_PRICING_PLAYBOOKS[MonetizationTrack.MICRO_SAAS.value]
        )
        std_tier = tiers[1] if len(tiers) > 1 else tiers[0]
        rec_tier_name = std_tier["tier_name"]
        rec_price = std_tier["price_label"]

        exp = item.latest_experiment
        deliverable_hook = (
            f"已使用《{item.title}》自动化管线产出前置验证样稿（沙箱可行性 {exp.feasibility_score}/100，"
            f"交付形态：{exp.sample_artifact_title}），无需预付定金即可先核对样稿质量"
            if exp
            else f"已备好《{item.title}》首批前置交付样稿（{std_tier['deliverable_scope']}），可先验看效果再确认合作"
        )

        raw_settings = self.db.get_raw_settings()
        llm = LLMClient(
            api_key=str(raw_settings.get("llm_api_key") or ""),
            base_url=str(raw_settings.get("llm_base_url") or "https://api.deepseek.com/v1"),
            model=str(raw_settings.get("llm_model") or "deepseek-chat"),
        )

        if llm.is_configured:
            try:
                sys_prompt = (
                    "你是顶尖独立 AI 交付专家与高胜率B2B/开源悬赏提案顾问。"
                    "请结合买方真实痛点线索与我方已验证自动化交付能力，输出一封极简、克制、零AI套话、直接给前置价值样稿的破冰提案。"
                    "严禁出现『加微信』『稳赚不赔』『日入过万』等违规导流词。"
                    '严格返回 JSON: {"subject_line": "...", "pitch_body": "..."}'
                )
                user_prompt = (
                    f"【买方需求线索标题】：{lead_title}\n"
                    f"【买方痛点/任务详情】：{lead_summary}\n"
                    f"【线索预算/悬赏标识】：{payout}\n"
                    f"【我方专案能力】：{item.title}（{item.tagline}）\n"
                    f"【我方前置价值钩子】：{deliverable_hook}\n"
                    f"【建议报价方案】：{rec_tier_name}（{rec_price}）\n"
                )
                parsed: dict[str, Any] = await llm.complete_json(sys_prompt, user_prompt)
                subj = _sanitize_pitch_text(str(parsed.get("subject_line") or ""))
                body = _sanitize_pitch_text(str(parsed.get("pitch_body") or ""))
                if subj and body:
                    return TailoredLeadPitch(
                        lead_id=lead_id,
                        fingerprint=item.fingerprint,
                        subject_line=subj,
                        pitch_body=body,
                        recommended_tier=rec_tier_name,
                        recommended_price=rec_price,
                        deliverable_hook=deliverable_hook,
                        generated_mode="llm",
                    )
            except Exception:
                pass

        subject_line, pitch_body = self._synthesize_precision_pitch(
            item=item,
            lead_title=lead_title,
            lead_summary=lead_summary,
            lead_url=lead_url,
            payout=payout,
            deliverable_hook=deliverable_hook,
            rec_tier_name=rec_tier_name,
            rec_price=rec_price,
        )
        return TailoredLeadPitch(
            lead_id=lead_id,
            fingerprint=item.fingerprint,
            subject_line=_sanitize_pitch_text(subject_line),
            pitch_body=_sanitize_pitch_text(pitch_body),
            recommended_tier=rec_tier_name,
            recommended_price=rec_price,
            deliverable_hook=deliverable_hook,
            generated_mode="precision_template",
        )

    def _synthesize_precision_pitch(
        self,
        *,
        item: MarketplaceOpportunity,
        lead_title: str,
        lead_summary: str,
        lead_url: str,
        payout: str,
        deliverable_hook: str,
        rec_tier_name: str,
        rec_price: str,
    ) -> tuple[str, str]:
        is_english_lead = bool(re.search(r"[A-Za-z]{4,}", lead_title)) and not bool(
            re.search(r"[\u4e00-\u9fff]{3,}", lead_title)
        )
        if item.track == MonetizationTrack.AUTO_DEV and is_english_lead:
            subject = f"Re: {lead_title[:72]} — Minimal Verified Patch + Fail-to-Pass Unit Tests"
            body = (
                f"Hi team — saw your open request `{lead_title}` ({payout}).\n\n"
                f"1. **Root-cause & scope alignment**: Addressed the core requirement ({lead_summary[:130]}) "
                f"using our `{item.title}` automated verification workflow.\n"
                f"2. **Upfront proof before commitment**: I have prepared a clean fail-to-pass unit test suite and "
                f"minimal diff sample (`deliverables/sample_deliverable.md`) with zero unrelated formatting noise.\n"
                f"3. **Turnaround & acceptance**: Ready to open a clean PR passing full CI within 24 hours "
                f"({rec_price} / bounty settlement upon merge)."
            )
            return subject, body

        ref_clause = f"（来源：{lead_url}）" if lead_url else ""
        subject = f"针对「{lead_title[:38]}」的前置验证样稿与交付方案（预算参考：{payout}）"
        body = (
            f"你好！关注到你发布的实单需求「{lead_title}」{ref_clause}，核心痛点集中在：{lead_summary[:120]}。\n\n"
            f"1. **前置样稿直接核验（零试错成本）**：{deliverable_hook}，你可以直接对照评估是否契合实际业务场景。\n"
            f"2. **标准化交付与报价**：推荐采用【{rec_tier_name}（{rec_price}）】，"
            f"验收标准严格对齐：{item.acceptance_and_settlement}。\n"
            f"3. **最快交付节奏**：确认样稿方向无误后 24 小时内即可输出完整可商用成品包，并在交付前完成「{item.human_checkpoint}」终审。"
        )
        return subject, body
