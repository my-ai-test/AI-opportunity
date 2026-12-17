from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path

from backend.beachhead.service import (
    BEACHHEAD_FINGERPRINT,
    BeachheadSubscriptionService,
    build_feishu_interactive_card,
)
from backend.config import STATIC_DATA_DIR
from backend.models import (
    OmnichannelDistributionReport,
    WedgeOmnichannelBundle,
)
from backend.omnichannel.feishu_suite import (
    FeishuLivingDocxPublisher,
    build_feishu_omnichannel_pack,
    load_or_init_source_registry,
    save_source_registry,
)
from backend.omnichannel.idlefish_suite import build_idlefish_omnichannel_pack
from backend.omnichannel.xhs_suite import build_xhs_omnichannel_pack

BEIJING_TZ = timezone(timedelta(hours=8))


def _now_bj_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


class OmnichannelDistributionService:
    """
    Orchestrates end-to-end omnichannel distribution across:
    1. Feishu Living Docx (`docx/v1` in-place refresh) + Dual-Mode Two-Way Bot (Worker + WSClient)
    2. IdleFish Dual-Stage Auto-Listing (Stage A 1080x1080 cover + Stage B Goofish OpenAPI)
    3. Xiaohongshu Unopened-Shop / Qianfan Ark SPU + L1 5s Wakeup Kit + L2 Local CDP Creator Drafter
    """

    def __init__(self, static_dir: Path | None = None) -> None:
        self.static_dir = static_dir or STATIC_DATA_DIR

    @property
    def snapshot_path(self) -> Path:
        return self.static_dir / "omnichannel_packages.json"

    async def build_and_export(
        self,
        *,
        allow_network: bool = False,
        xhs_shop_opened: bool | None = None,
        github_repo: str = "my-ai-test/AI-opportunity",
        export_snapshot: bool = True,
    ) -> OmnichannelDistributionReport:
        bh_svc = BeachheadSubscriptionService(static_dir=self.static_dir)
        patrol = await bh_svc.load_or_build_patrol(allow_network=allow_network)
        registry = load_or_init_source_registry(self.static_dir)

        shop_flag = (
            xhs_shop_opened
            if xhs_shop_opened is not None
            else bool(os.getenv("XHS_ARK_APP_ID", "").strip())
        )
        now_str = _now_bj_str()
        bundles: dict[str, WedgeOmnichannelBundle] = {}

        for wid in ("med_gov_tender", "cross_border_ecom"):
            snap = patrol.wedges[wid]
            card_v2 = snap.feishu_interactive_card
            if "mark_valuable" not in json.dumps(card_v2, ensure_ascii=False):
                card_v2 = build_feishu_interactive_card(
                    snap.wedge_title,
                    snap.pricing_anchor,
                    snap.records,
                    patrol_cadence_policy=snap.patrol_cadence_policy,
                )
            feishu_pack = build_feishu_omnichannel_pack(
                wid,
                card_v2,
                registry,
                github_repo=github_repo,
            )
            idlefish_pack = build_idlefish_omnichannel_pack(snap, feishu_pack.living_docx_url)
            xhs_pack = build_xhs_omnichannel_pack(snap, shop_opened=shop_flag)

            bundles[wid] = WedgeOmnichannelBundle(
                wedge_id=wid,  # type: ignore[arg-type]
                wedge_title=snap.wedge_title,
                generated_at=now_str,
                feishu=feishu_pack,
                idlefish=idlefish_pack,
                xiaohongshu=xhs_pack,
            )

        report = OmnichannelDistributionReport(
            fingerprint=BEACHHEAD_FINGERPRINT,
            generated_at=now_str,
            source_registry=registry,
            wedges=bundles,
        )
        if export_snapshot:
            self.static_dir.mkdir(parents=True, exist_ok=True)
            self.snapshot_path.write_text(
                json.dumps(report.model_dump(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            from backend.acquisition.service import CustomerAcquisitionService

            await CustomerAcquisitionService(static_dir=self.static_dir).build_and_export(
                allow_network=False,
                export_snapshot=True,
            )
        return report

    async def load_or_build(self, *, allow_network: bool = False) -> OmnichannelDistributionReport:
        if self.snapshot_path.exists():
            try:
                loaded = OmnichannelDistributionReport.model_validate_json(
                    self.snapshot_path.read_text(encoding="utf-8")
                )
                if "med_gov_tender" in loaded.wedges and "cross_border_ecom" in loaded.wedges:
                    # Keep source_registry fresh in case Feishu callbacks updated beachhead_sources.json
                    loaded.source_registry = load_or_init_source_registry(self.static_dir)
                    return loaded
            except Exception:
                pass
        return await self.build_and_export(allow_network=allow_network, export_snapshot=True)

    async def sync_living_docx_for_wedge(
        self,
        wedge_id: str,
        app_id: str,
        app_secret: str,
        *,
        existing_docx_id: str = "",
        trial_anti_copy: bool = True,
    ) -> dict[str, object]:
        bh_svc = BeachheadSubscriptionService(static_dir=self.static_dir)
        patrol = await bh_svc.load_or_build_patrol(allow_network=False)
        snap = patrol.wedges[wedge_id]
        registry = load_or_init_source_registry(self.static_dir)

        publisher = FeishuLivingDocxPublisher(app_id, app_secret)
        doc_id = (existing_docx_id or registry.living_docx_ids.get(wedge_id) or "").strip()
        created_meta: dict[str, object] = {}
        if not doc_id:
            created = await publisher.create_living_docx(
                f"【实时热更新】{snap.wedge_title}",
                trial_anti_copy=trial_anti_copy,
            )
            doc_id = str(created["document_id"])
            created_meta = created

        upd = await publisher.update_living_docx_in_place(doc_id, snap.vip_sample_markdown)
        registry.living_docx_ids[wedge_id] = doc_id
        registry.living_docx_urls[wedge_id] = str(upd["url"])
        save_source_registry(registry, static_dir=self.static_dir)
        await self.build_and_export(allow_network=False, export_snapshot=True)
        return {"ok": True, "wedge_id": wedge_id, "created": created_meta, "updated": upd}
