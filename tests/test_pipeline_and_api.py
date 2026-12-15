from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from backend.agents.orchestrator import DualAgentOrchestrator
from backend.database import Database
from backend.models import TechLayer
from backend.notifiers.dispatcher import NotificationDispatcher
from backend.notifiers.email_renderer import render_high_roi_alert_html, render_report_email_html


@pytest.mark.asyncio
async def test_dual_agent_pipeline_and_static_export(tmp_path: Path) -> None:
    db = Database(db_path=tmp_path / "test_radar.db")
    orchestrator = DualAgentOrchestrator(db)

    report = await orchestrator.execute_pipeline(
        period_type="manual",
        send_notifications=False,
        export_static=False,
    )

    # Verify Agent 1 covers all 5 tech stack layers (L1-L5)
    layers_present = {item.layer for item in report.tech_insights}
    assert TechLayer.L1_INFRA in layers_present
    assert TechLayer.L2_MODEL in layers_present
    assert TechLayer.L3_TOOLCHAIN in layers_present
    assert TechLayer.L4_CAPABILITY in layers_present
    assert TechLayer.L5_SCENARIO in layers_present

    # Verify Agent 2 produces comprehensive ROI opportunities across tracks
    assert len(report.opportunities) >= 6
    tracks_present = {opp.track.value for opp in report.opportunities}
    assert "video_generation" in tracks_present
    assert "auto_dev_delivery" in tracks_present
    assert "problem_diagnosis" in tracks_present
    assert "qa_revenue_share" in tracks_present
    assert "social_content_matrix" in tracks_present

    for opp in report.opportunities:
        assert 0 <= opp.roi_score <= 100
        assert 1 <= opp.difficulty_score <= 10
        assert 0 <= opp.automation_rate <= 100
        assert len(opp.workflow_steps) >= 3
        assert len(opp.mvp_48h_plan) >= 2

    # Verify static export for GitHub Pages PWA
    export_dir = tmp_path / "static_data"
    db.export_static_snapshots(target_dir=export_dir)
    assert (export_dir / "latest.json").exists()
    assert (export_dir / "reports_index.json").exists()
    assert (export_dir / "reports" / f"{report.id}.json").exists()

    # Verify HTML email renderers
    full_email = render_report_email_html(report, app_url="https://example.com")
    assert report.title in full_email
    assert "Agent 1" in full_email
    assert "Agent 2" in full_email

    high_roi_opps = [o for o in report.opportunities if o.roi_score >= 82]
    assert len(high_roi_opps) >= 1
    alert_email = render_high_roi_alert_html(high_roi_opps, threshold=82)
    assert "HIGH-ROI OPPORTUNITY ALERT" in alert_email

    # Verify dispatcher graceful skip when no external webhooks configured
    dispatcher = NotificationDispatcher(db.get_raw_settings())
    results, newly_alerted = await dispatcher.dispatch_report(report, already_alerted_fps=set())
    assert results[0]["status"] == "skipped"
    assert newly_alerted == []


def test_fastapi_endpoints(tmp_path: Path) -> None:
    from backend import main as main_mod

    orig_db = main_mod.db
    main_mod.db = Database(db_path=tmp_path / "fastapi_test.db")
    try:
        with TestClient(main_mod.app) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            latest = client.get("/api/reports/latest")
            assert latest.status_code == 200
            data = latest.json()
            assert len(data["tech_insights"]) >= 5
            assert len(data["opportunities"]) >= 6

            first_fp = data["opportunities"][0]["fingerprint"]
            patch_resp = client.patch(
                f"/api/opportunities/{first_fp}/state",
                json={"bookmarked": True, "user_status": "evaluating", "user_note": "周末优先跑通MVP"},
            )
            assert patch_resp.status_code == 200
            assert patch_resp.json()["bookmarked"] is True

            preview_resp = client.get("/api/reports/latest/email-preview")
            assert preview_resp.status_code == 200
            assert "text/html" in preview_resp.headers["content-type"]

            pwa_resp = client.get("/manifest.webmanifest")
            assert pwa_resp.status_code == 200
    finally:
        main_mod.db = orig_db


@pytest.mark.asyncio
async def test_ephemeral_runner_preserves_report_history(tmp_path: Path) -> None:
    import json

    export_dir = tmp_path / "pages_data"

    # Run 1 on Runner A
    db1 = Database(db_path=tmp_path / "runner_a.db")
    rep1 = await DualAgentOrchestrator(db1).execute_pipeline(
        period_type="daily", send_notifications=False, export_static=False
    )
    db1.export_static_snapshots(target_dir=export_dir)

    # Run 2 on brand-new ephemeral Runner B (fresh empty SQLite DB, same git-tracked export_dir)
    db2 = Database(db_path=tmp_path / "runner_b.db")
    rep2 = await DualAgentOrchestrator(db2).execute_pipeline(
        period_type="manual", send_notifications=False, export_static=False
    )
    db2.export_static_snapshots(target_dir=export_dir)

    index_items = json.loads((export_dir / "reports_index.json").read_text(encoding="utf-8"))
    exported_ids = [item["id"] for item in index_items]
    assert rep1.id in exported_ids
    assert rep2.id in exported_ids
    assert len(index_items) == 2

