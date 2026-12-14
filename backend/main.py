from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
import mimetypes
from typing import Any, Literal
import uuid

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.agents.orchestrator import DualAgentOrchestrator
from backend.config import FRONTEND_DIR
from backend.database import Database
from backend.models import (
    MONETIZATION_TRACK_META,
    SettingsUpdateRequest,
    TECH_LAYER_META,
)
from backend.notifiers.dispatcher import NotificationDispatcher
from backend.notifiers.email_renderer import render_report_email_html
from backend.scheduler import ReportScheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

mimetypes.add_type("application/manifest+json", ".webmanifest")

db = Database()
scheduler = ReportScheduler(db)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Seed initial report automatically if database is empty
    if db.get_latest_report() is None:
        logger.info("No existing report found in SQLite; generating initial Dual-Agent report...")
        orchestrator = DualAgentOrchestrator(db)
        await orchestrator.execute_pipeline(
            period_type="daily",
            send_notifications=False,
            export_static=True,
        )
    scheduler.start_or_reload()
    try:
        yield
    finally:
        scheduler.shutdown()


app = FastAPI(
    title="AI 机会雷达 (AI Opportunity Radar)",
    description="双 Agent 新技术分层洞察与自动变现 ROI 评估系统",
    version="1.0.0",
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
        "latest_report_id": latest.id if latest else None,
        "latest_generated_at": latest.generated_at if latest else None,
    }


@app.get("/api/meta")
async def get_meta() -> dict[str, Any]:
    return {
        "layers": TECH_LAYER_META,
        "tracks": MONETIZATION_TRACK_META,
    }


@app.get("/api/reports")
async def list_reports(limit: int = 30) -> dict[str, Any]:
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
    html_content = render_report_email_html(report, app_url=raw_settings.get("public_app_url", "http://localhost:8000"))
    return HTMLResponse(content=html_content)


@app.patch("/api/opportunities/{fingerprint}/state")
async def patch_opportunity_state(fingerprint: str, body: OpportunityStatePatch) -> dict[str, Any]:
    updated = db.set_opportunity_state(
        fingerprint=fingerprint,
        bookmarked=body.bookmarked,
        user_status=body.user_status,
        user_note=body.user_note,
    )
    db.export_static_snapshots()
    return updated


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
    job = db.create_run_job(run_id, message="已启动双 Agent 实时扫描与变现评估任务...")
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
    # Ignore empty string secret fields when user didn't touch masked password inputs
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

    results, _ = await dispatcher.dispatch_report(report, already_alerted_fps=set(), force_test=True)
    any_sent = any(r["status"] == "sent" for r in results)
    return {
        "ok": any_sent,
        "channels": channels,
        "results": results,
        "message": "测试推送已发出，请查收邮箱或即时通讯消息！" if any_sent else "推送尝试完成，但通道返回错误，请检查配置参数。",
    }


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
