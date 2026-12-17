from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from backend.acquisition.service import CustomerAcquisitionService
from backend.auditor import FORBIDDEN_BUYER_PAGE_ADMIN_TERMS
from backend.main import app
from backend.omnichannel.idlefish_suite import IDLEFISH_VIOLATION_RULES
from backend.omnichannel.service import OmnichannelDistributionService

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_ac_fd017_001_persona_fishponds_5x_seo_intercept_matrix_community_posts_and_sniper_outbound(
    tmp_path: Path,
) -> None:
    """
    AC-FD017-001:
    - Generates dual-wedge (`cross_border_ecom` & `med_gov_tender`) target buyer personas, fishpond maps & keyword mismatch tables;
    - Generates >= 5 distinct SEO search-intercept SKU cards per wedge (`<= 30` chars title, 100% IdleFish zero-violation);
    - Generates vertical community authority posts citing live captured items, Google Boolean search dorks + 1v1 sniper DMs,
      and a 7-day 30-min/day cold-start acquisition SOP exported to `acquisition_kit.json`.
    """
    static_copy = tmp_path / "static_data"
    shutil.copytree(REPO_ROOT / "frontend" / "data", static_copy)

    svc = CustomerAcquisitionService(
        static_dir=static_copy,
        public_site_base="https://my-ai-test.github.io/AI-opportunity",
    )
    report = await svc.build_and_export(allow_network=False, export_snapshot=True)

    assert svc.snapshot_path.exists()
    assert report.fingerprint == "opp_0f180db43a15"
    assert report.public_buyer_landing_base == "https://my-ai-test.github.io/AI-opportunity/buyer.html"

    for wid in ("cross_border_ecom", "med_gov_tender"):
        pb = report.wedges[wid]
        assert len(pb.personas) >= 2
        for p in pb.personas:
            assert p.wrong_tech_keyword.strip()
            assert len(p.real_buyer_search_keywords) >= 4
            assert len(p.fishpond_channels) >= 3

        assert len(pb.seo_sku_matrix) >= 5
        titles = [s.sanitized_title.strip() for s in pb.seo_sku_matrix]
        assert len(set(titles)) == len(titles), f"Duplicate SEO SKU titles in {wid}: {titles}"
        for sku in pb.seo_sku_matrix:
            assert 0 < len(sku.sanitized_title) <= 30
            assert len(sku.target_search_keywords) >= 3
            for pattern, _, rule_name in IDLEFISH_VIOLATION_RULES:
                assert not pattern.search(sku.sanitized_title), f"{wid} {sku.sku_id} title violated {rule_name}"
                assert not pattern.search(sku.sanitized_body), f"{wid} {sku.sku_id} body violated {rule_name}"

        assert len(pb.community_posts) >= 1
        for cp in pb.community_posts:
            assert len(cp.post_markdown.strip()) >= 200
            assert "buyer.html" in cp.pinned_comment_hook
            assert "utm_source=" in cp.pinned_comment_hook

        assert len(pb.outbound_snipers) >= 1
        for sp in pb.outbound_snipers:
            assert len(sp.boolean_search_dorks) >= 2
            assert all(d.get("search_url", "").startswith("https://www.google.com/search?q=") for d in sp.boolean_search_dorks)
            assert "buyer.html" in sp.sniper_dm_body

        assert len(pb.seven_day_calendar) == 7
        assert set(pb.buyer_landing_urls.keys()) >= {"idlefish", "xiaohongshu", "community", "outbound_dm"}


def test_ac_fd017_002_external_buyer_landing_page_zero_admin_leak_and_lead_magnet_flow() -> None:
    """
    AC-FD017-002:
    - Verifies `frontend/buyer.html`, `frontend/css/buyer.css`, and `frontend/js/buyer.js` exist;
    - Guarantees ZERO internal seller-admin terms (`生存现金流记分牌`, `Agent 1`, `L0_CANDIDATE`, `FALSIFIED`, etc.) leak onto buyer page;
    - Verifies URL param parsing (`wedge`, `q`, `utm_source`), free top-3 UTF-8 BOM CSV download, blurred paywall card,
      interactive ROI calculator, and UTM-attributed `¥9.9` 7-day custom trial activation ticket generation.
    """
    buyer_html_path = REPO_ROOT / "frontend" / "buyer.html"
    buyer_css_path = REPO_ROOT / "frontend" / "css" / "buyer.css"
    buyer_js_path = REPO_ROOT / "frontend" / "js" / "buyer.js"

    assert buyer_html_path.exists()
    assert buyer_css_path.exists()
    assert buyer_js_path.exists()

    html_src = buyer_html_path.read_text(encoding="utf-8")
    css_src = buyer_css_path.read_text(encoding="utf-8")
    js_src = buyer_js_path.read_text(encoding="utf-8")

    for term in FORBIDDEN_BUYER_PAGE_ADMIN_TERMS:
        assert term not in html_src, f"Internal seller term '{term}' leaked into buyer.html!"
        assert term not in js_src, f"Internal seller term '{term}' leaked into buyer.js!"

    for html_id in (
        'id="buyer-utm-banner"',
        'data-buyer-wedge="cross_border_ecom"',
        'data-buyer-wedge="med_gov_tender"',
        'id="buyer-search-input"',
        'id="btn-buyer-download-sample-csv"',
        'id="buyer-free-records-list"',
        'id="buyer-paywall-card"',
        'id="buyer-roi-slider"',
        'id="buyer-custom-targets"',
        'id="btn-buyer-copy-activation"',
    ):
        assert html_id in html_src, f"Missing required element {html_id} in buyer.html"

    assert "overflow-x: hidden" in css_src
    assert "min-width: 0" in css_src
    for js_marker in (
        'params.get("wedge")',
        'params.get("utm_source")',
        '"\\uFEFF"',
        "matched.slice(0, 3)",
        "UTM_",
        "hawkeye_free_sample_",
    ):
        assert js_marker in js_src, f"Missing lead-magnet marker {js_marker} in buyer.js"


@pytest.mark.asyncio
async def test_ac_fd017_003_studio_acquisition_console_api_cli_and_static_parity(tmp_path: Path) -> None:
    """
    AC-FD017-003:
    - Verifies FastAPI `GET /api/acquisition/kit` & CLI `backend.cli acquisition generate`;
    - Verifies `OmnichannelDistributionService.build_and_export` automatically refreshes `acquisition_kit.json`;
    - Verifies pure-static `frontend/js/api.js` `getAcquisitionKit()` via Node.js, Studio `#studio-acquisition-panel`,
      `renderStudioAcquisitionPanel`, and `frontend/sw.js` `v17` offline cache manifest.
    """
    with TestClient(app) as client:
        resp = client.get("/api/acquisition/kit")
        assert resp.status_code == 200
        api_data = resp.json()
        assert api_data["fingerprint"] == "opp_0f180db43a15"
        assert "cross_border_ecom" in api_data["wedges"]
        assert "med_gov_tender" in api_data["wedges"]

    static_copy = tmp_path / "static_cli"
    shutil.copytree(REPO_ROOT / "frontend" / "data", static_copy)
    (static_copy / "acquisition_kit.json").unlink(missing_ok=True)

    cli_proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "acquisition",
            "--static-dir",
            str(static_copy),
            "generate",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    cli_out = json.loads(cli_proc.stdout)
    assert cli_out["ok"] is True
    assert (static_copy / "acquisition_kit.json").exists()

    # Verify omnichannel export auto-refreshes acquisition_kit.json
    (static_copy / "acquisition_kit.json").unlink()
    await OmnichannelDistributionService(static_dir=static_copy).build_and_export(
        allow_network=False,
        export_snapshot=True,
    )
    assert (static_copy / "acquisition_kit.json").exists()

    # Verify pure-static RadarApiClient.getAcquisitionKit() in Node.js
    node_script = """
    import fs from 'node:fs';
    import path from 'node:path';
    globalThis.localStorage = { getItem: () => null, setItem: () => {} };
    globalThis.location = { hostname: 'my-ai-test.github.io', pathname: '/AI-opportunity/' };
    globalThis.fetch = async (url) => {
      const clean = String(url).replace(/^\\.\\//, '');
      const fp = path.resolve('frontend', clean);
      if (!fs.existsSync(fp)) return { ok: false, status: 404 };
      return { ok: true, status: 200, json: async () => JSON.parse(fs.readFileSync(fp, 'utf8')) };
    };
    const { RadarApiClient } = await import('./frontend/js/api.js');
    const api = new RadarApiClient();
    api.isServerMode = false;
    const kit = await api.getAcquisitionKit();
    console.log(JSON.stringify({
      fp: kit.fingerprint,
      ecom_skus: kit.wedges.cross_border_ecom.seo_sku_matrix.length,
      med_skus: kit.wedges.med_gov_tender.seo_sku_matrix.length
    }));
    """
    node_proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    node_res = json.loads(node_proc.stdout.strip())
    assert node_res == {"fp": "opp_0f180db43a15", "ecom_skus": 5, "med_skus": 5}

    idx_html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
    sw_js = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")

    assert 'id="studio-acquisition-panel"' in idx_html
    assert "async function renderStudioAcquisitionPanel" in app_js
    assert "api.getAcquisitionKit()" in app_js
    m_sw = re.search(r"ai-opportunity-radar-v(\d+)", sw_js)
    assert m_sw is not None and int(m_sw.group(1)) >= 17
    assert '"./buyer.html"' in sw_js
    assert '"./data/acquisition_kit.json"' in sw_js


def test_ac_fd017_004_thirteen_check_strict_audit_positive_and_redteam_negative(tmp_path: Path) -> None:
    """
    AC-FD017-004:
    - Positive strict audit passes all checks (`score == 100`, `total_checks >= 13`, `gaps == []`);
    - Negative Red-Team Test A: truncating SEO SKU matrix below 5 items causes `audit --strict` to exit 1 with `[CHK_CUSTOMER_ACQUISITION]`;
    - Negative Red-Team Test B: leaking internal seller-admin term `"生存现金流记分牌"` onto a temporary `buyer.html` causes `audit --strict` to exit 1 with `[CHK_CUSTOMER_ACQUISITION]`.
    """
    pos_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert pos_proc.returncode == 0, f"strict audit failed: {pos_proc.stdout}\n{pos_proc.stderr}"
    pos_payload = json.loads(pos_proc.stdout)
    assert pos_payload["passed"] is True
    assert pos_payload["score"] == 100
    assert pos_payload["total_checks"] >= 13
    assert pos_payload["passed_checks"] == pos_payload["total_checks"]
    assert pos_payload["gaps"] == []
    assert any(c["code"] == "CHK_CUSTOMER_ACQUISITION" and c["passed"] is True for c in pos_payload["checks"])

    # Negative Red-Team Test A: fewer than 5 SEO SKUs in acquisition_kit.json
    broken_static = tmp_path / "broken_acq_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", broken_static)
    acq_file = broken_static / "acquisition_kit.json"
    acq_data = json.loads(acq_file.read_text(encoding="utf-8"))
    acq_data["wedges"]["cross_border_ecom"]["seo_sku_matrix"] = acq_data["wedges"]["cross_border_ecom"]["seo_sku_matrix"][:3]
    acq_file.write_text(json.dumps(acq_data, ensure_ascii=False, indent=2), encoding="utf-8")

    neg_a = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict", "--static-dir", str(broken_static)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert neg_a.returncode == 1
    neg_a_payload = json.loads(neg_a.stdout)
    assert neg_a_payload["passed"] is False
    assert any("CHK_CUSTOMER_ACQUISITION" in g for g in neg_a_payload["gaps"])

    # Negative Red-Team Test B: inject internal seller-admin term into temporary project_root/frontend/buyer.html
    fake_root = tmp_path / "fake_proj"
    (fake_root / "frontend" / "css").mkdir(parents=True)
    (fake_root / "frontend" / "js").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "frontend" / "index.html", fake_root / "frontend" / "index.html")
    shutil.copy2(REPO_ROOT / "frontend" / "css" / "buyer.css", fake_root / "frontend" / "css" / "buyer.css")
    shutil.copy2(REPO_ROOT / "frontend" / "js" / "buyer.js", fake_root / "frontend" / "js" / "buyer.js")
    shutil.copy2(REPO_ROOT / "frontend" / "js" / "api.js", fake_root / "frontend" / "js" / "api.js")
    shutil.copytree(REPO_ROOT / ".github", fake_root / ".github")
    (fake_root / "SDD" / "01-specs").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "SDD" / "01-specs" / "USER_JOURNEY_SPEC.md", fake_root / "SDD" / "01-specs" / "USER_JOURNEY_SPEC.md")

    leaked_html = (REPO_ROOT / "frontend" / "buyer.html").read_text(encoding="utf-8") + "\n<!-- 生存现金流记分牌 -->\n"
    (fake_root / "frontend" / "buyer.html").write_text(leaked_html, encoding="utf-8")

    neg_b = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "audit",
            "--strict",
            "--project-root",
            str(fake_root),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert neg_b.returncode == 1
    neg_b_payload = json.loads(neg_b.stdout)
    assert neg_b_payload["passed"] is False
    assert any("CHK_CUSTOMER_ACQUISITION" in g and "生存现金流记分牌" in g for g in neg_b_payload["gaps"])
