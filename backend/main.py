from __future__ import annotations

from contextlib import asynccontextmanager
import json
import logging
import mimetypes
from typing import Any, Literal
import uuid

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.agents.orchestrator import DualAgentOrchestrator
from backend.config import FRONTEND_DIR
from backend.database import Database
from backend.ledger.service import RevenueLedgerService
from backend.marketplace.service import (
    MarketplaceGateError,
    MarketplaceService,
    generate_opensdd_feature_spec,
)
from backend.journey.service import FeedbackOptimizationService
from backend.models import (
    BeachheadPatrolRequest,
    FeedbackCreateRequest,
    FeedbackImportRequest,
    FeedbackUpdateRequest,
    LeadCrmUpdateRequest,
    LeadPitchRequest,
    LedgerEntryCreateRequest,
    LedgerImportRequest,
    MARKET_STAGE_META,
    MONETIZATION_TRACK_META,
    SandboxRunRequest,
    SettingsUpdateRequest,
    StageTransitionRequest,
    StudioLiveExecuteRequest,
    SurvivalTargetUpdateRequest,
    TECH_LAYER_META,
)
from backend.notifiers.dispatcher import NotificationDispatcher
from backend.notifiers.email_renderer import render_report_email_html
from backend.sandbox.runner import SANDBOX_TRACK_PRESETS, SandboxExperimentRunner
from backend.scheduler import ReportScheduler
from backend.studio.lead_crm import LeadConversionService
from backend.studio.live_executor import ScenarioLiveExecutor
from backend.studio.packager import ExecutionStudioService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

mimetypes.add_type("application/manifest+json", ".webmanifest")

db = Database()
scheduler = ReportScheduler(db)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    orchestrator = DualAgentOrchestrator(db)
    if db.get_latest_report() is None and not db.list_marketplace_items():
        logger.info("No existing report found in SQLite; generating initial Dual-Agent report...")
        await orchestrator.execute_pipeline(
            period_type="daily",
            send_notifications=False,
            export_static=True,
        )
    elif not db.list_marketplace_items():
        logger.info("Backfilling Opportunity Marketplace and initial Auto-Smoke Sandbox proofs...")
        await orchestrator.backfill_marketplace_from_latest(export_static=True)
    else:
        compacted = MarketplaceService(db).compact_duplicate_items()
        if compacted["merged_count"] > 0:
            logger.info("Compacted %d duplicate marketplace opportunities on startup", compacted["merged_count"])
            db.export_static_snapshots()
    scheduler.start_or_reload()
    try:
        yield
    finally:
        scheduler.shutdown()


app = FastAPI(
    title="AI 机会雷达 (AI Opportunity Radar)",
    description="多 Agent 新技术分层洞察、真机沙箱实验与分层分级机会市场系统（openSDD 驱动）",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class OpportunityStatePatch(BaseModel):
    bookmarked: bool | None = None
    user_status: Literal["new", "evaluating", "running", "validated", "archived"] | None = None
    user_note: str | None = None


class TriggerRunRequest(BaseModel):
    period_type: Literal["daily", "weekly", "manual"] = "manual"
    send_notifications: bool = True


@app.get("/api/health")
async def health() -> dict[str, Any]:
    latest = db.get_latest_report()
    return {
        "status": "ok",
        "mode": "server",
        "version": "2.0.0",
        "latest_report_id": latest.id if latest else None,
        "latest_generated_at": latest.generated_at if latest else None,
    }


@app.get("/api/meta")
async def get_meta() -> dict[str, Any]:
    return {
        "layers": TECH_LAYER_META,
        "tracks": MONETIZATION_TRACK_META,
        "stages": MARKET_STAGE_META,
    }


@app.get("/api/reports")
async def list_reports(limit: int = 50) -> dict[str, Any]:
    return {"reports": db.list_reports_summary(limit=limit)}


@app.get("/api/reports/latest")
async def get_latest_report() -> dict[str, Any]:
    report = db.get_latest_report()
    if not report:
        raise HTTPException(status_code=404, detail="暂无已生成研报")
    return report.model_dump()


@app.get("/api/reports/{report_id}")
async def get_report_by_id(report_id: str) -> dict[str, Any]:
    report = db.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="未找到指定研报")
    return report.model_dump()


@app.get("/api/reports/{report_id}/email-preview", response_class=HTMLResponse)
async def preview_report_email(report_id: str) -> HTMLResponse:
    report = db.get_latest_report() if report_id == "latest" else db.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="未找到指定研报")
    raw_settings = db.get_raw_settings()
    ledger_summary = RevenueLedgerService(db).get_summary()
    payable_leads = ExecutionStudioService(db).list_payable_leads("ALL")[:5]
    html_content = render_report_email_html(
        report,
        app_url=raw_settings.get("public_app_url", "http://localhost:8000"),
        ledger_summary=ledger_summary,
        payable_leads=payable_leads,
    )
    return HTMLResponse(content=html_content)


@app.patch("/api/opportunities/{fingerprint}/state")
async def patch_opportunity_state(fingerprint: str, body: OpportunityStatePatch) -> dict[str, Any]:
    updated = db.set_opportunity_state(
        fingerprint=fingerprint,
        bookmarked=body.bookmarked,
        user_status=body.user_status,
        user_note=body.user_note,
    )
    m_item = db.get_marketplace_item(fingerprint)
    if m_item:
        if body.bookmarked is not None:
            m_item.bookmarked = body.bookmarked
        if body.user_note is not None:
            m_item.user_note = body.user_note
        db.save_marketplace_item(m_item)
    db.export_static_snapshots()
    return updated


# ==============================================================================
# FD-001: Tiered Opportunity Marketplace & Interactive Sandbox Endpoints
# ==============================================================================


@app.get("/api/marketplace")
async def get_marketplace(
    stage: str = "ALL",
    tier: str = "ALL",
    track: str = "ALL",
) -> dict[str, Any]:
    market = MarketplaceService(db)
    data = market.list_marketplace(stage=stage, tier=tier, track=track)
    return {
        "funnel_counts": data["funnel_counts"],
        "tier_counts": data["tier_counts"],
        "total_count": data["total_count"],
        "items": [i.model_dump() for i in data["items"]],
    }


@app.post("/api/marketplace/compact")
async def compact_marketplace_duplicates() -> dict[str, Any]:
    market = MarketplaceService(db)
    result = market.compact_duplicate_items()
    db.export_static_snapshots()
    return result


@app.get("/api/marketplace/{fingerprint}")
async def get_marketplace_item_detail(fingerprint: str) -> dict[str, Any]:
    item = db.get_marketplace_item(fingerprint)
    if not item:
        raise HTTPException(status_code=404, detail="未在机会市场中找到该条目")
    exps = db.list_sandbox_experiments(fingerprint, limit=20)
    return {
        "opportunity": item.model_dump(),
        "experiments": [e.model_dump() for e in exps],
    }


@app.get("/api/sandbox/presets")
async def get_sandbox_presets() -> dict[str, Any]:
    return {"presets": SANDBOX_TRACK_PRESETS}


@app.post("/api/sandbox/run")
async def run_sandbox_experiment(req: SandboxRunRequest) -> dict[str, Any]:
    item = db.get_marketplace_item(req.fingerprint)
    if not item:
        raise HTTPException(status_code=404, detail="未在机会市场中找到待实验机会")

    runner = SandboxExperimentRunner(allow_network=True)
    exp = await runner.run_probe(
        item,
        custom_params=req.params,
        execution_mode="interactive_debug",
    )
    market = MarketplaceService(db)
    updated_item = market.record_experiment(
        req.fingerprint,
        exp,
        auto_transition=req.auto_transition,
    )
    db.export_static_snapshots()
    return {
        "experiment": exp.model_dump(),
        "opportunity": updated_item.model_dump(),
    }


@app.post("/api/marketplace/{fingerprint}/transition")
async def transition_marketplace_stage(fingerprint: str, req: StageTransitionRequest) -> dict[str, Any]:
    market = MarketplaceService(db)
    try:
        updated = market.transition_stage(
            fingerprint=fingerprint,
            target_stage=req.target_stage,
            reason=req.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MarketplaceGateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    db.export_static_snapshots()
    return {"opportunity": updated.model_dump()}


@app.get("/api/marketplace/{fingerprint}/sdd-spec")
async def get_opportunity_sdd_spec(fingerprint: str) -> dict[str, Any]:
    item = db.get_marketplace_item(fingerprint)
    if not item:
        raise HTTPException(status_code=404, detail="未在机会市场中找到该条目")
    spec_md = item.sdd_spec_draft or generate_opensdd_feature_spec(item)
    slug = item.fingerprint.replace("opp_", "").lower()[:6]
    return {
        "fingerprint": item.fingerprint,
        "stage": item.stage.value,
        "suggested_path": f"SDD/01-specs/features/FD-HV-{slug}/spec.md",
        "spec_markdown": spec_md,
    }


# ==============================================================================
# FD-005: Payable Buyer Leads & L3 Turnkey Execution Studio Endpoints
# ==============================================================================


@app.get("/api/leads")
async def get_payable_leads(track: str = "ALL") -> dict[str, Any]:
    studio = ExecutionStudioService(db)
    leads = studio.list_payable_leads(track=track)
    return {
        "count": len(leads),
        "leads": [s.model_dump() for s in leads],
    }


@app.patch("/api/leads/{lead_id}/state")
async def update_payable_lead_crm_state(lead_id: str, req: LeadCrmUpdateRequest) -> dict[str, Any]:
    crm = LeadConversionService(db)
    try:
        st, ledger_recorded, deduplicated, summary = crm.update_lead_state(lead_id, req)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    db.export_static_snapshots()
    return {
        "state": st.model_dump(),
        "ledger_recorded": ledger_recorded,
        "deduplicated": deduplicated,
        "summary": summary.model_dump() if summary else None,
    }


@app.post("/api/leads/pitch")
async def create_tailored_lead_pitch(req: LeadPitchRequest) -> dict[str, Any]:
    crm = LeadConversionService(db)
    try:
        pitch = await crm.generate_tailored_pitch(req)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return pitch.model_dump()


@app.get("/api/studio/{fingerprint}/package")
async def get_studio_package(fingerprint: str) -> dict[str, Any]:
    studio = ExecutionStudioService(db)
    try:
        pkg = studio.build_package(fingerprint)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return pkg.model_dump()


@app.get("/api/studio/{fingerprint}/download.zip")
async def download_studio_package_zip(fingerprint: str) -> Response:
    studio = ExecutionStudioService(db)
    try:
        pkg = studio.build_package(fingerprint)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    zip_bytes = studio.build_zip_bytes(pkg)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="ai-venture-{pkg.project_slug}.zip"',
        },
    )


@app.post("/api/studio/{fingerprint}/execute")
async def execute_studio_live_scenario(
    fingerprint: str,
    req: StudioLiveExecuteRequest,
) -> dict[str, Any]:
    executor = ScenarioLiveExecutor(db)
    try:
        res = await executor.execute(fingerprint, req)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return res.model_dump()


@app.get("/api/studio/deliveries")
async def list_cloud_deliveries(fingerprint: str = "") -> dict[str, Any]:
    import json

    index_path = db.static_dir / "deliveries" / "index.json"
    records: list[dict[str, Any]] = []
    if index_path.exists():
        try:
            loaded = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                records = [r for r in loaded if isinstance(r, dict)]
            elif isinstance(loaded, dict) and isinstance(loaded.get("deliveries"), list):
                records = [r for r in loaded["deliveries"] if isinstance(r, dict)]
        except Exception:
            records = []
    clean_fp = fingerprint.strip()
    if clean_fp:
        records = [r for r in records if r.get("fingerprint") == clean_fp]
    return {
        "count": len(records),
        "deliveries": records,
    }


@app.get("/api/audit/readiness")
async def get_monetization_readiness_audit() -> dict[str, Any]:
    from backend.auditor import MonetizationReadinessAuditor

    auditor = MonetizationReadinessAuditor(db, static_dir=db.static_dir)
    report = await auditor.run_full_audit()
    return report.model_dump()


# ==============================================================================
# FD-006: Live Revenue & Cost Ledger, Webhook & Survival Target Endpoints
# ==============================================================================


@app.get("/api/ledger/summary")
async def get_ledger_summary(fingerprint: str | None = None) -> dict[str, Any]:
    ledger = RevenueLedgerService(db)
    return ledger.get_summary(fingerprint=fingerprint).model_dump()


@app.post("/api/ledger/entries")
async def create_ledger_entry(req: LedgerEntryCreateRequest) -> dict[str, Any]:
    ledger = RevenueLedgerService(db)
    try:
        entry, deduplicated, updated_item = ledger.record_entry(req)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    db.export_static_snapshots()
    return {
        "entry": entry.model_dump(),
        "deduplicated": deduplicated,
        "opportunity": updated_item.model_dump(),
        "summary": ledger.get_summary().model_dump(),
    }


@app.post("/api/ledger/webhook")
async def receive_ledger_webhook(
    req: LedgerEntryCreateRequest,
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    expected_secret = str(db.get_raw_settings().get("ledger_webhook_secret") or "").strip()
    if expected_secret and (x_webhook_secret or "").strip() != expected_secret:
        raise HTTPException(status_code=401, detail="Webhook 签名密钥无效或缺失 (X-Webhook-Secret)")
    ledger = RevenueLedgerService(db)
    try:
        entry, deduplicated, updated_item = ledger.record_entry(req)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    db.export_static_snapshots()
    return {
        "entry": entry.model_dump(),
        "deduplicated": deduplicated,
        "opportunity": updated_item.model_dump(),
        "summary": ledger.get_summary().model_dump(),
    }


@app.put("/api/ledger/target")
async def update_survival_target(req: SurvivalTargetUpdateRequest) -> dict[str, Any]:
    ledger = RevenueLedgerService(db)
    summary = ledger.update_monthly_target(req.monthly_target_yuan)
    db.export_static_snapshots()
    return summary.model_dump()


@app.post("/api/ledger/import")
async def import_ledger_entries(req: LedgerImportRequest) -> dict[str, Any]:
    ledger = RevenueLedgerService(db)
    imported_count, skipped_count, summary = ledger.import_ledger_payload(
        entries=req.entries,
        monthly_target_yuan=req.monthly_target_yuan,
    )
    db.export_static_snapshots()
    return {
        "imported_count": imported_count,
        "skipped_count": skipped_count,
        "summary": summary.model_dump(),
    }


# ==============================================================================
# FD-011: Post-Delivery Customer Feedback & Continuous Optimization Endpoints
# ==============================================================================


@app.get("/api/feedback")
async def list_opportunity_feedbacks(fingerprint: str = "", status: str = "") -> dict[str, Any]:
    svc = FeedbackOptimizationService(db)
    entries = svc.list_feedbacks(fingerprint=fingerprint, status=status)
    return {
        "count": len(entries),
        "open_count": sum(1 for e in entries if e.status == "open"),
        "applied_count": sum(1 for e in entries if e.status == "applied"),
        "feedbacks": [e.model_dump() for e in entries],
    }


@app.post("/api/feedback")
async def create_opportunity_feedback(req: FeedbackCreateRequest) -> dict[str, Any]:
    svc = FeedbackOptimizationService(db)
    try:
        entry = svc.record_feedback(req)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "errorCode": "errorcode.radar.feedback.opportunityNotFound",
                "message": str(exc),
            },
        ) from exc
    db.export_static_snapshots()
    fp_entries = svc.list_feedbacks(fingerprint=entry.fingerprint)
    return {
        "feedback": entry.model_dump(),
        "open_count": sum(1 for e in fp_entries if e.status == "open"),
        "applied_count": sum(1 for e in fp_entries if e.status == "applied"),
    }


@app.patch("/api/feedback/{feedback_id}")
async def update_opportunity_feedback(feedback_id: str, req: FeedbackUpdateRequest) -> dict[str, Any]:
    svc = FeedbackOptimizationService(db)
    try:
        entry = svc.update_feedback(feedback_id, req)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "errorCode": "errorcode.radar.feedback.feedbackNotFound",
                "message": str(exc),
            },
        ) from exc
    db.export_static_snapshots()
    return {"feedback": entry.model_dump()}


@app.post("/api/feedback/import")
async def import_opportunity_feedbacks(req: FeedbackImportRequest) -> dict[str, Any]:
    svc = FeedbackOptimizationService(db)
    imported_count, skipped_count = svc.import_feedbacks_payload(req.feedbacks)
    db.export_static_snapshots()
    return {
        "imported_count": imported_count,
        "skipped_count": skipped_count,
    }


# ==============================================================================
# FD-013: Scenario 1 Feishu High-Renewal Subscription Beachhead Patrol Endpoints
# ==============================================================================


@app.get("/api/beachhead/patrol")
async def get_beachhead_patrol_report() -> dict[str, Any]:
    from backend.beachhead.service import BeachheadSubscriptionService

    svc = BeachheadSubscriptionService(static_dir=db.static_dir)
    report = await svc.load_or_build_patrol(allow_network=False)
    return report.model_dump()


@app.post("/api/beachhead/patrol")
async def run_beachhead_patrol(req: BeachheadPatrolRequest) -> dict[str, Any]:
    from backend.beachhead.service import BeachheadSubscriptionService, push_feishu_interactive_card

    svc = BeachheadSubscriptionService(static_dir=db.static_dir)
    try:
        report = await svc.run_patrol(
            wedge=req.wedge,
            custom_query=req.custom_query,
            allow_network=req.allow_network,
            export_snapshot=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if req.push_webhook:
        hook_url = req.webhook_url.strip() or str(db.get_raw_settings().get("feishu_webhook_url") or "").strip()
        if hook_url:
            targets = ["med_gov_tender", "cross_border_ecom"] if req.wedge == "all" else [req.wedge]
            for wid in targets:
                snap = report.wedges.get(wid)
                if snap:
                    await push_feishu_interactive_card(hook_url, snap.feishu_interactive_card)

    return report.model_dump()


# ==============================================================================
# FD-015: Omnichannel Automation Endpoints (Feishu Docx/Bot × IdleFish × XHS)
# ==============================================================================


@app.get("/api/omnichannel/packages")
async def get_omnichannel_packages() -> dict[str, Any]:
    from backend.omnichannel.service import OmnichannelDistributionService

    svc = OmnichannelDistributionService(static_dir=db.static_dir)
    rep = await svc.load_or_build(allow_network=False)
    return rep.model_dump()


@app.post("/api/omnichannel/feishu/callback")
async def handle_feishu_two_way_callback(request: Request) -> dict[str, Any]:
    import os
    from backend.omnichannel.feishu_suite import process_feishu_interactive_event, verify_feishu_signature
    from backend.omnichannel.service import OmnichannelDistributionService

    raw_bytes = await request.body()
    raw_text = raw_bytes.decode("utf-8") if raw_bytes else "{}"
    encrypt_key = os.getenv("FEISHU_ENCRYPT_KEY", "").strip()
    if encrypt_key:
        ts = request.headers.get("X-Lark-Request-Timestamp", "")
        nonce = request.headers.get("X-Lark-Request-Nonce", "")
        sig = request.headers.get("X-Lark-Signature", "")
        if sig and not verify_feishu_signature(ts, nonce, encrypt_key, raw_text, sig):
            raise HTTPException(status_code=401, detail="飞书请求签名核验失败")

    payload = json.loads(raw_text)
    ver_token = os.getenv("FEISHU_VERIFICATION_TOKEN", "").strip()
    try:
        res = process_feishu_interactive_event(
            payload,
            static_dir=db.static_dir,
            db=db,
            verification_token=ver_token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    if "challenge" not in res:
        await OmnichannelDistributionService(static_dir=db.static_dir).build_and_export(
            allow_network=False, export_snapshot=True
        )
    return res


@app.post("/api/omnichannel/goofish/webhook")
async def handle_goofish_order_webhook(request: Request) -> dict[str, Any]:
    import os
    from backend.beachhead.service import BeachheadSubscriptionService
    from backend.omnichannel.feishu_suite import load_or_init_source_registry
    from backend.omnichannel.idlefish_suite import GoofishOpenApiClient, compute_goofish_sign

    raw_bytes = await request.body()
    raw_text = raw_bytes.decode("utf-8") if raw_bytes else "{}"
    app_key = os.getenv("GOOFISH_APP_KEY", "").strip()
    app_secret = os.getenv("GOOFISH_APP_SECRET", "").strip()

    query_sign = request.query_params.get("sign", "").strip()
    query_ts = request.query_params.get("timestamp", "0").strip()
    if app_key and app_secret and query_sign:
        expected_sign = compute_goofish_sign(app_key, app_secret, raw_text, int(query_ts or "0"))
        if query_sign != expected_sign:
            raise HTTPException(status_code=401, detail="闲管家 Webhook MD5 签名校验失败")

    payload = json.loads(raw_text)
    wedge_id = str(payload.get("wedge_id") or "cross_border_ecom")
    if wedge_id not in {"med_gov_tender", "cross_border_ecom"}:
        wedge_id = "cross_border_ecom"

    patrol = await BeachheadSubscriptionService(static_dir=db.static_dir).load_or_build_patrol(allow_network=False)
    reg = load_or_init_source_registry(db.static_dir)
    docx_url = reg.living_docx_urls.get(wedge_id, "")
    gf_client = GoofishOpenApiClient(app_key, app_secret)
    try:
        return await gf_client.handle_order_paid_and_autoship(
            payload,
            living_docx_url=docx_url,
            snap=patrol.wedges[wedge_id],
            db=db,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==============================================================================
# FD-017: Customer Acquisition Growth Engine & Buyer Lead-Magnet Kit Endpoint
# ==============================================================================


@app.get("/api/acquisition/kit")
async def get_customer_acquisition_kit() -> dict[str, Any]:
    from backend.acquisition.service import CustomerAcquisitionService

    svc = CustomerAcquisitionService(static_dir=db.static_dir)
    rep = await svc.load_or_build(allow_network=False)
    return rep.model_dump()


# ==============================================================================
# Pipeline Run Trigger & Settings Endpoints
# ==============================================================================


async def _background_pipeline_runner(run_id: str, req: TriggerRunRequest) -> None:
    orchestrator = DualAgentOrchestrator(db)
    try:
        await orchestrator.execute_pipeline(
            period_type=req.period_type,
            send_notifications=req.send_notifications,
            export_static=True,
            run_id=run_id,
        )
    except Exception as exc:
        logger.exception("Background Dual-Agent pipeline failed: %s", exc)
        db.update_run_job(
            run_id,
            status="failed",
            stage="error",
            progress=100,
            message=f"执行失败: {exc}",
            finished=True,
        )


@app.post("/api/runs/trigger")
async def trigger_pipeline_run(req: TriggerRunRequest, bg: BackgroundTasks) -> dict[str, Any]:
    run_id = f"run_{uuid.uuid4().hex[:10]}"
    job = db.create_run_job(run_id, message="已启动多 Agent 实时扫描与沙箱冒烟评估任务...")
    bg.add_task(_background_pipeline_runner, run_id, req)
    return job


@app.get("/api/runs/{run_id}")
async def get_run_status(run_id: str) -> dict[str, Any]:
    job = db.get_run_job(run_id)
    if not job:
        raise HTTPException(status_code=404, detail="未找到运行记录")
    return job


@app.get("/api/settings")
async def get_settings() -> dict[str, Any]:
    return db.get_public_settings().model_dump()


@app.put("/api/settings")
async def update_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    for secret_key in (
        "llm_api_key",
        "smtp_password",
        "resend_api_key",
        "wecom_webhook_url",
        "feishu_webhook_url",
        "dingtalk_webhook_url",
        "serverchan_sendkey",
        "pushplus_token",
    ):
        if updates.get(secret_key) == "__KEEP__":
            updates.pop(secret_key, None)

    db.update_settings(updates)
    scheduler.start_or_reload()
    return db.get_public_settings().model_dump()


@app.post("/api/notifications/test")
async def send_test_notification() -> dict[str, Any]:
    report = db.get_latest_report()
    if not report:
        orchestrator = DualAgentOrchestrator(db)
        report = await orchestrator.execute_pipeline(send_notifications=False, export_static=True)

    raw_settings = db.get_raw_settings()
    dispatcher = NotificationDispatcher(raw_settings)
    channels = dispatcher.configured_channels()
    if not channels:
        return {
            "ok": False,
            "channels": [],
            "results": [],
            "message": "尚未配置任何有效推送通道（请先填写邮件 SMTP/Resend 或飞书/企微/钉钉/Server酱/PushPlus 配置并保存）",
        }

    ledger_summary = RevenueLedgerService(db).get_summary()
    payable_leads = ExecutionStudioService(db).list_payable_leads("ALL")[:5]
    results, _ = await dispatcher.dispatch_report(
        report,
        already_alerted_fps=set(),
        force_test=True,
        ledger_summary=ledger_summary,
        payable_leads=payable_leads,
    )
    any_sent = any(r["status"] == "sent" for r in results)
    return {
        "ok": any_sent,
        "channels": channels,
        "results": results,
        "message": "测试推送已发出，请查收邮箱或即时通讯消息！" if any_sent else "推送尝试完成，但通道返回错误，请检查配置参数。",
    }


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
