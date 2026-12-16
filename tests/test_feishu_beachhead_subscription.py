from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from fastapi.testclient import TestClient
import httpx

from backend.beachhead.service import (
    BEACHHEAD_FINGERPRINT,
    FEISHU_BITABLE_FIELD_SPECS,
    BeachheadSubscriptionService,
    ensure_feishu_bitable_schema,
    push_feishu_interactive_card,
    sync_records_to_feishu_bitable,
)
from backend.database import Database
import backend.main as main_mod
from backend.studio.packager import ExecutionStudioService

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_ac_fd013_001_dual_wedge_collectors_feishu_schema_init_and_interactive_card(tmp_path: Path) -> None:
    """
    AC-FD013-001:
    - `BeachheadSubscriptionService` builds both golden beachhead wedges (`med_gov_tender` and
      `cross_border_ecom`) with >= 4 structured `BeachheadAlertRecord` items each, zero `example.com`
      placeholder URLs, 14-char SHA1 `record_key`, 7-column Bitable records + CSV, Feishu interactive
      card (`msg_type == "interactive"`), VIP sample HTML/Markdown, and 3-stage sales conversion kit.
    - `ensure_feishu_bitable_schema` and `sync_records_to_feishu_bitable` auto-detect missing Bitable
      columns via Feishu OpenAPI and idempotently insert only unseen `record_key` rows.
    - Generated `pipeline_runner.py` for `opp_0f180db43a15` compiles cleanly under `ast.parse` and
      exposes `--init-feishu-schema` and `--wedge`.
    """
    svc = BeachheadSubscriptionService(static_dir=tmp_path / "static")
    report = asyncio.run(svc.run_patrol(wedge="all", allow_network=False, export_snapshot=True))

    assert report.fingerprint == BEACHHEAD_FINGERPRINT
    assert len(report.feishu_schema_fields) == 7 == len(FEISHU_BITABLE_FIELD_SPECS)
    assert (tmp_path / "static" / "beachhead_patrol.json").exists()

    expected_cols = {
        "异动标题",
        "优先级别",
        "结构化商业摘要",
        "原始出处链接",
        "去重主键",
        "捕获时间",
        "客户反馈标记",
    }
    for wid in ("med_gov_tender", "cross_border_ecom"):
        snap = report.wedges[wid]
        assert len(snap.records) >= 4
        assert len(snap.bitable_records) == len(snap.records)
        assert snap.feishu_interactive_card.get("msg_type") == "interactive"
        if wid == "med_gov_tender":
            assert "异动标题,优先级别,结构化商业摘要" in snap.bitable_csv
        else:
            assert "竞品内部SKU编码,库存与变体有货比,当前售价(USD)" in snap.bitable_csv
        assert "<!DOCTYPE html>" in snap.vip_sample_html
        assert "Schema 导入负载" in snap.vip_sample_markdown
        assert "¥9.9" in snap.idlefish_listing_copy
        assert len(snap.cold_dm_pitch.strip()) >= 80
        assert len(snap.day5_renewal_pitch.strip()) >= 80

        for rec, bit_row in zip(snap.records, snap.bitable_records):
            assert len(rec.record_key) == 14
            assert rec.priority in {"P0高优", "P1常规"}
            assert rec.source_url.startswith("http")
            assert "example.com" not in rec.source_url.lower()
            fields = bit_row["fields"]
            assert set(fields.keys()) == expected_cols
            assert fields["原始出处链接"]["link"] == rec.source_url
            assert fields["去重主键"] == rec.record_key

    # Mock Feishu OpenAPI + Group Webhook transport to verify schema auto-init & idempotent upsert
    created_field_names: list[str] = []
    inserted_batches: list[list[dict]] = []
    pushed_cards: list[dict] = []
    sample_records = report.wedges["med_gov_tender"].records[:3]
    already_existing_key = sample_records[0].record_key

    def mock_feishu_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        if "tenant_access_token/internal" in url:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "t-mock-feishu-token"})
        if "/fields" in url and request.method == "GET":
            # Only 2 columns pre-exist; 5 missing columns must be auto-created
            return httpx.Response(
                200,
                json={"code": 0, "data": {"items": [{"field_name": "异动标题"}, {"field_name": "优先级别"}]}},
            )
        if "/fields" in url and request.method == "POST":
            created_field_names.append(body["field_name"])
            return httpx.Response(200, json={"code": 0, "data": {"field": body}})
        if url.endswith("/records") or "/records?" in url:
            return httpx.Response(
                200,
                json={"code": 0, "data": {"items": [{"fields": {"去重主键": already_existing_key}}]}},
            )
        if "/records/batch_create" in url and request.method == "POST":
            inserted_batches.append(body["records"])
            return httpx.Response(200, json={"code": 0, "data": {"records": body["records"]}})
        if "open.feishu.cn/open-apis/bot/v2/hook/" in url:
            pushed_cards.append(body)
            return httpx.Response(200, json={"StatusCode": 0, "StatusMessage": "success"})
        return httpx.Response(404, json={"error": url})

    async def _run_mock_feishu_flow() -> tuple[dict, dict]:
        transport = httpx.MockTransport(mock_feishu_handler)
        async with httpx.AsyncClient(transport=transport) as mock_client:
            sync_out = await sync_records_to_feishu_bitable(
                sample_records,
                "cli_mock_app",
                "sec_mock",
                "bascnMockToken",
                "tblMock01",
                init_schema=True,
                client=mock_client,
            )
            push_out = await push_feishu_interactive_card(
                "https://open.feishu.cn/open-apis/bot/v2/hook/mock_hook_01",
                report.wedges["med_gov_tender"].feishu_interactive_card,
                client=mock_client,
            )
            return sync_out, push_out

    sync_res, push_res = asyncio.run(_run_mock_feishu_flow())
    assert sync_res["ok"] is True
    assert len(created_field_names) == 5
    assert set(created_field_names) == {
        "结构化商业摘要",
        "原始出处链接",
        "去重主键",
        "捕获时间",
        "客户反馈标记",
    }
    assert sync_res["inserted_count"] == 2
    assert sync_res["skipped_duplicates"] == 1
    assert len(inserted_batches) == 1 and len(inserted_batches[0]) == 2
    assert push_res["ok"] is True
    assert len(pushed_cards) == 1 and pushed_cards[0]["msg_type"] == "interactive"

    # Also verify standalone ensure_feishu_bitable_schema when all 7 fields already exist
    async def _run_all_fields_exist() -> dict:
        transport = httpx.MockTransport(
            lambda req: httpx.Response(200, json={"tenant_access_token": "t-ok"})
            if "tenant_access_token" in str(req.url)
            else httpx.Response(200, json={"data": {"items": FEISHU_BITABLE_FIELD_SPECS}})
        )
        async with httpx.AsyncClient(transport=transport) as c:
            return await ensure_feishu_bitable_schema("id", "sec", "app", "tbl", client=c)

    noop_schema = asyncio.run(_run_all_fields_exist())
    assert noop_schema["ok"] is True and noop_schema["created_fields"] == []

    # Verify generated pipeline_runner.py AST & CLI flags for Scenario 1
    db = Database(db_path=tmp_path / "pkg.sqlite3", static_dir=REPO_ROOT / "frontend" / "data")
    db.sync_from_static_dir(REPO_ROOT / "frontend" / "data")
    pkg = ExecutionStudioService(db).build_package(BEACHHEAD_FINGERPRINT)
    runner_py = next(f.content for f in pkg.files if f.path == "pipeline_runner.py")
    ast.parse(runner_py)
    assert "--init-feishu-schema" in runner_py
    assert "--wedge" in runner_py
    assert '"msg_type": "interactive"' in runner_py


def test_ac_fd013_002_beachhead_api_cli_live_executor_and_cloud_patrol_workflow(tmp_path: Path, monkeypatch) -> None:
    """
    AC-FD013-002:
    - FastAPI `GET /api/beachhead/patrol` and `POST /api/beachhead/patrol` serve dual-wedge snapshots
      and reject invalid `wedge` values with `HTTP 400`.
    - `POST /api/studio/opp_0f180db43a15/execute` outputs real vertical VIP sample reports (zero `example.com`).
    - Subprocess `python3 -m backend.cli beachhead patrol --offline --archive-deliveries` writes
      `beachhead_patrol.json` and archives VIP `.html` deliverables into `deliveries/index.json`.
    - `.github/workflows/feishu_beachhead_patrol.yml` defines daily Cron, `workflow_dispatch`, and Pages v4 deploy.
    """
    work_static = tmp_path / "static_data"
    shutil.copytree(REPO_ROOT / "frontend" / "data", work_static)
    api_db = Database(db_path=tmp_path / "api_bh.sqlite3", static_dir=work_static)
    api_db.sync_from_static_dir(work_static)
    monkeypatch.setattr(main_mod, "db", api_db)

    with TestClient(main_mod.app) as client:
        r_get = client.get("/api/beachhead/patrol")
        assert r_get.status_code == 200
        patrol_body = r_get.json()
        assert patrol_body["fingerprint"] == BEACHHEAD_FINGERPRINT
        assert "med_gov_tender" in patrol_body["wedges"]
        assert "cross_border_ecom" in patrol_body["wedges"]

        r_post = client.post(
            "/api/beachhead/patrol",
            json={"wedge": "cross_border_ecom", "allow_network": False},
        )
        assert r_post.status_code == 200
        assert len(r_post.json()["wedges"]["cross_border_ecom"]["records"]) >= 4

        r_bad = client.post(
            "/api/beachhead/patrol",
            json={"wedge": "invalid_wedge_name", "allow_network": False},
        )
        assert r_bad.status_code == 400

        r_exec = client.post(
            f"/api/studio/{BEACHHEAD_FINGERPRINT}/execute",
            json={"target_input": "广东公立医院医疗设备招采与废标重招监控", "use_llm": False},
        )
        assert r_exec.status_code == 200
        exec_body = r_exec.json()
        assert exec_body["quality_passed"] is True
        assert "example.com" not in exec_body["deliverable_content"].lower()
        assert '"msg_type": "interactive"' in exec_body["deliverable_content"]

    cli_static = tmp_path / "cli_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", cli_static)
    cli_proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "beachhead",
            "--static-dir",
            str(cli_static),
            "patrol",
            "--wedge",
            "all",
            "--offline",
            "--archive-deliveries",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    cli_out = json.loads(cli_proc.stdout)
    assert cli_out["ok"] is True
    assert cli_out["wedge_counts"]["med_gov_tender"] >= 4
    assert cli_out["wedge_counts"]["cross_border_ecom"] >= 4
    assert len(cli_out["archived_deliveries"]) == 2
    for rel in cli_out["archived_deliveries"]:
        art = cli_static / "deliveries" / rel
        assert art.exists() and "example.com" not in art.read_text(encoding="utf-8").lower()

    wf_file = REPO_ROOT / ".github" / "workflows" / "feishu_beachhead_patrol.yml"
    assert wf_file.exists()
    wf_txt = wf_file.read_text(encoding="utf-8")
    assert 'cron: "47 ' in wf_txt and '23 * * *"' in wf_txt
    assert "workflow_dispatch:" in wf_txt
    assert "backend.cli beachhead patrol" in wf_txt
    assert "actions/upload-pages-artifact@v4" in wf_txt
    assert "actions/deploy-pages@v4" in wf_txt


def test_ac_fd013_003_dual_mode_static_beachhead_ui_and_eleven_check_strict_audit(tmp_path: Path) -> None:
    """
    AC-FD013-003:
    - Pure-static `frontend/js/api.js` executed under Node.js loads `beachhead_patrol.json` via
      `getBeachheadPatrol()` and produces zero-placeholder vertical deliverables for both `1A` and `1B`
      via `executeStudioScenario("opp_0f180db43a15", ...)`.
    - Frontend HTML/CSS/JS/SW (`v14+`) bind `#studio-beachhead-panel` and pre-warm `beachhead_patrol.json`.
    - `python3 -m backend.cli audit --strict` passes all 11 invariants (`score == 100, passed_checks == 11`),
      and injecting `https://example.com/fake` into a `beachhead_patrol.json` copy exits with code 1 and
      reports `[CHK_SCENARIO1_BEACHHEAD]`.
    """
    node_script = tmp_path / "verify_static_beachhead.mjs"
    api_js_uri = (REPO_ROOT / "frontend" / "js" / "api.js").as_uri()
    data_dir = REPO_ROOT / "frontend" / "data"

    node_script.write_text(
        f"""
import fs from "node:fs";
import path from "node:path";

const dataDir = {json.dumps(str(data_dir))};
const storage = new Map();
globalThis.localStorage = {{
  getItem: (k) => (storage.has(k) ? storage.get(k) : null),
  setItem: (k, v) => storage.set(k, String(v)),
  removeItem: (k) => storage.delete(k),
}};

globalThis.fetch = async (url) => {{
  const u = String(url);
  if (u.includes("beachhead_patrol.json")) {{
    return {{
      ok: true,
      json: async () => JSON.parse(fs.readFileSync(path.join(dataDir, "beachhead_patrol.json"), "utf8")),
    }};
  }}
  if (u.includes("marketplace.json")) {{
    return {{
      ok: true,
      json: async () => JSON.parse(fs.readFileSync(path.join(dataDir, "marketplace.json"), "utf8")),
    }};
  }}
  return {{ ok: false, status: 404, json: async () => ({{}}) }};
}};

const {{ RadarApiClient }} = await import({json.dumps(api_js_uri)});
const client = new RadarApiClient();
client.isServerMode = false;

const patrol = await client.getBeachheadPatrol();
const execMed = await client.executeStudioScenario("opp_0f180db43a15", {{
  target_input: "公立医院医疗设备与耗材招标监控",
}});
const execEcom = await client.executeStudioScenario("opp_0f180db43a15", {{
  target_input: "跨境精品卖家竞品断货与调价监控",
}});

console.log(JSON.stringify({{
  medCount: patrol.wedges.med_gov_tender.records.length,
  ecomCount: patrol.wedges.cross_border_ecom.records.length,
  medFilename: execMed.artifact_filename,
  ecomFilename: execEcom.artifact_filename,
  hasExampleUrl:
    execMed.deliverable_content.toLowerCase().includes("example.com") ||
    execEcom.deliverable_content.toLowerCase().includes("example.com"),
  hasInteractiveCard:
    execMed.deliverable_content.includes('"msg_type": "interactive"') &&
    execEcom.deliverable_content.includes('"msg_type": "interactive"'),
}}));
""",
        encoding="utf-8",
    )

    node_proc = subprocess.run(
        ["node", str(node_script)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    node_res = json.loads(node_proc.stdout)
    assert node_res["medCount"] >= 4
    assert node_res["ecomCount"] >= 4
    assert "med_gov_tender" in node_res["medFilename"]
    assert "cross_border_ecom" in node_res["ecomFilename"]
    assert node_res["hasExampleUrl"] is False
    assert node_res["hasInteractiveCard"] is True

    index_html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    index_css = (REPO_ROOT / "frontend" / "css" / "index.css").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
    sw_js = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")

    assert 'id="studio-beachhead-panel"' in index_html
    assert ".beachhead-launchpad-panel" in index_css
    assert ".beachhead-kit-grid" in index_css
    assert "renderStudioBeachheadPanel" in app_js
    assert "api.getBeachheadPatrol()" in app_js
    assert "./data/beachhead_patrol.json" in sw_js
    m_sw = re.search(r"ai-opportunity-radar-v(\d+)", sw_js)
    assert m_sw and int(m_sw.group(1)) >= 14

    # Positive 11-check strict audit
    pos_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert pos_proc.returncode == 0, f"11-check strict audit failed: {pos_proc.stdout}\n{pos_proc.stderr}"
    pos_payload = json.loads(pos_proc.stdout)
    assert pos_payload["passed"] is True
    assert pos_payload["score"] == 100
    assert pos_payload["total_checks"] >= 11
    assert pos_payload["passed_checks"] == pos_payload["total_checks"]
    assert pos_payload["gaps"] == []
    assert any(c["code"] == "CHK_SCENARIO1_BEACHHEAD" and c["passed"] is True for c in pos_payload["checks"])

    # Negative red-team audit: inject fake example.com URL into beachhead_patrol.json copy
    broken_static = tmp_path / "broken_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", broken_static)
    bh_file = broken_static / "beachhead_patrol.json"
    bh_data = json.loads(bh_file.read_text(encoding="utf-8"))
    bh_data["wedges"]["med_gov_tender"]["records"][0]["source_url"] = "https://example.com/fake-tender"
    bh_file.write_text(json.dumps(bh_data, ensure_ascii=False, indent=2), encoding="utf-8")

    neg_proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "audit",
            "--strict",
            "--db-path",
            str(tmp_path / "neg_bh.sqlite3"),
            "--static-dir",
            str(broken_static),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert neg_proc.returncode == 1
    neg_payload = json.loads(neg_proc.stdout)
    assert neg_payload["passed"] is False
    assert any("CHK_SCENARIO1_BEACHHEAD" in g for g in neg_payload["gaps"])
