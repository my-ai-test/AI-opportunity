from __future__ import annotations

import re
from pathlib import Path

import pytest

from backend.agents.orchestrator import DualAgentOrchestrator
from backend.config import FRONTEND_DIR
from backend.database import Database
from backend.notifiers.email_renderer import render_report_email_html


def test_ac_fd002_001_mobile_header_stack_and_min_width_guards() -> None:
    """AC-FD002-001: Mobile portrait (<640px) stacks .top-header vertically with min-width:0 guards; >=640px switches to row."""
    css = (FRONTEND_DIR / "css" / "index.css").read_text(encoding="utf-8")

    # Mobile-first default .top-header must stack vertically
    top_header_match = re.search(r"\.top-header\s*\{([^}]+)\}", css)
    assert top_header_match is not None
    top_header_body = top_header_match.group(1)
    assert "flex-direction: column" in top_header_body

    # .brand-titles must enforce min-width: 0 to prevent nowrap subtitle from overflowing flex box
    brand_titles_match = re.search(r"\.brand-titles\s*\{([^}]+)\}", css)
    assert brand_titles_match is not None
    assert "min-width: 0" in brand_titles_match.group(1)

    # .header-actions uses 2-column equal-width grid on mobile portrait
    actions_match = re.search(r"\.header-actions\s*\{([^}]+)\}", css)
    assert actions_match is not None
    assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in actions_match.group(1)

    # >=640px landscape/tablet/desktop media query switches back to row
    media_640 = re.search(r"@media\s*\(min-width:\s*640px\)\s*\{([\s\S]*?)\n\}", css)
    assert media_640 is not None
    assert "flex-direction: row" in media_640.group(1)


def test_ac_fd002_002_static_email_preview_and_narrow_grids() -> None:
    """AC-FD002-002: Static mode renders real HTML email preview via srcdoc and narrow grids avoid 4-col squeeze."""
    html_text = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    js_text = (FRONTEND_DIR / "js" / "app.js").read_text(encoding="utf-8")
    css_text = (FRONTEND_DIR / "css" / "index.css").read_text(encoding="utf-8")

    assert 'class="report-switcher-select"' in html_text
    assert 'class="ledger-metrics-grid"' in js_text
    assert "buildClientEmailPreviewHtml" in js_text
    assert "static-email-preview-frame" in js_text

    ledger_match = re.search(r"\.ledger-metrics-grid\s*\{([^}]+)\}", css_text)
    assert ledger_match is not None
    assert "repeat(2, minmax(0, 1fr))" in ledger_match.group(1)


@pytest.mark.asyncio
async def test_ac_fd002_003_email_html_mobile_wrap_and_two_col_table(tmp_path: Path) -> None:
    """AC-FD002-003: HTML email cards wrap top badges safely and use 2-column fixed layout for narrow mobile clients."""
    db = Database(db_path=tmp_path / "email_mobile.db")
    orch = DualAgentOrchestrator(db)
    report = await orch.execute_pipeline(
        period_type="daily",
        send_notifications=False,
        export_static=False,
        auto_smoke_sandbox=False,
        allow_sandbox_network=False,
    )
    email_html = render_report_email_html(report, app_url="https://my-ai-test.github.io/AI-opportunity/")
    assert "flex-wrap:wrap;gap:6px;" in email_html
    assert "table-layout:fixed;" in email_html
    assert "width:50%;" in email_html
