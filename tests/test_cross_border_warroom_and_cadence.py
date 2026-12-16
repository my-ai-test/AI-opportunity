from __future__ import annotations

import ast
import asyncio
import csv
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from backend.beachhead.service import (
    BEACHHEAD_FINGERPRINT,
    CROSS_BORDER_CSV_COLUMNS,
    FEISHU_CROSS_BORDER_WARROOM_FIELD_SPECS,
    BeachheadSubscriptionService,
    apply_cross_patrol_delta,
)
from backend.database import Database
from backend.studio.packager import ExecutionStudioService

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_ac_fd014_001_cross_border_18col_warroom_csv_signal_diversity_and_state_delta(tmp_path: Path) -> None:
    """
    AC-FD014-001:
    - `cross_border_ecom` snapshot contains >= 6 records spanning >= 3 distinct signal archetypes
      (full stockout, partial variant stockout / tail-clearance warning, steep markdown / Bundle AOV promo,
      new SKU launch / leaked admin tags), with zero `gift-` / `warranty` / `coffee cup` junk SKUs.
    - Exported `bitable_csv` has 18 columns matching `CROSS_BORDER_CSV_COLUMNS`, with sortable numeric USD
      prices, real `sku_code`, variant stock ratio, decoded merchandising tags, PPC hijack keywords, and
      Amazon 30-day Reference Price protection strategy.
    - `apply_cross_patrol_delta` distinguishes initial capture (`has_material_delta == True`), steady unchanged
      patrol (`has_material_delta == False`), new stockout (`🟢现货→🔴本班突发断货`), and price drop (`↘️本班继续下探`).
    """
    static_dir = tmp_path / "static"
    svc = BeachheadSubscriptionService(static_dir=static_dir)
    first_report = asyncio.run(svc.run_patrol(wedge="cross_border_ecom", allow_network=False, export_snapshot=True))

    assert len(first_report.cross_border_warroom_schema_fields) == 15 == len(FEISHU_CROSS_BORDER_WARROOM_FIELD_SPECS)
    snap = first_report.wedges["cross_border_ecom"]
    assert len(snap.records) >= 6
    assert len(snap.warroom_bitable_records) == len(snap.records)
    assert snap.has_material_delta is True
    assert snap.delta_changed_count == len(snap.records)

    distinct_tags = {r.signal_tag for r in snap.records}
    assert len(distinct_tags) >= 3

    for rec in snap.records:
        t_low = rec.title.lower()
        assert not any(junk in t_low for junk in ("gift-", "gift card", "warranty", "coffee cup", "sticker"))
        assert rec.sku_code.strip() != ""
        assert rec.stock_detail.strip() != ""
        assert rec.current_price_usd is not None and rec.current_price_usd >= 25.0
        assert rec.merchandising_tags.strip() != ""
        assert rec.ad_hijack_keywords.strip() != ""
        assert rec.est_commercial_impact.strip() != ""

    rows = list(csv.reader(io.StringIO(snap.bitable_csv)))
    assert len(rows[0]) == 18
    assert tuple(rows[0]) == CROSS_BORDER_CSV_COLUMNS
    assert len(rows) == len(snap.records) + 1
    for data_row in rows[1:]:
        assert len(data_row) == 18
        assert float(data_row[8]) >= 25.0  # 当前售价(USD) is clean sortable float

    # Second identical patrol: zero changes -> has_material_delta must become False!
    second_report = asyncio.run(svc.run_patrol(wedge="cross_border_ecom", allow_network=False, export_snapshot=True))
    snap2 = second_report.wedges["cross_border_ecom"]
    assert snap2.has_material_delta is False
    assert snap2.delta_changed_count == 0
    assert all("持续中" in r.delta_status for r in snap2.records)

    # Simulate stockout transition & price drop transition via apply_cross_patrol_delta
    prev_list = [r.model_copy(deep=True) for r in snap2.records]
    cur_list = [r.model_copy(deep=True) for r in snap2.records]
    # Make item -1 (previously in-stock new launch) suddenly go 0/1 out of stock
    prev_list[-1].stock_detail = "🟢新品首发在售 (1/1 变体有货)"
    cur_list[-1].stock_detail = "🔴全线断货 (0/1 变体有货)"
    # Make item -2 drop price by $20
    assert prev_list[-2].current_price_usd is not None
    cur_list[-2].current_price_usd = round(prev_list[-2].current_price_usd - 20.0, 2)

    diffed, chg_n, has_delta = apply_cross_patrol_delta(cur_list, prev_list)
    assert has_delta is True
    assert chg_n == 2
    assert "突发断货" in diffed[-1].delta_status
    assert "继续下探" in diffed[-2].delta_status


def test_ac_fd014_002_four_hour_cadence_workflow_only_on_change_cli_and_packager_daemon(tmp_path: Path) -> None:
    """
    AC-FD014-002:
    - `.github/workflows/feishu_beachhead_patrol.yml` runs every 4 hours (`47 3,7,11,15,19,23 * * *` UTC = 6 shifts/day),
      routes 07:47 & 15:47 CST to `all` and the remaining 4 US/EU peak shifts to `cross_border_ecom` with `--only-on-change`.
    - CLI `beachhead patrol --wedge cross_border_ecom --offline --only-on-change` reports `has_material_delta == True`
      on initial run and `webhook_skipped_no_delta == True` (`has_material_delta == False`) on an unchanged repeat run.
    - Generated `pipeline_runner.py` includes `--interval-minutes` daemon mode and passes `ast.parse`.
    """
    wf_path = REPO_ROOT / ".github" / "workflows" / "feishu_beachhead_patrol.yml"
    wf_txt = wf_path.read_text(encoding="utf-8")
    assert 'cron: "47 3,7,11,15,19,23 * * *"' in wf_txt
    assert "--only-on-change" in wf_txt
    assert 'TARGET_WEDGE="cross_border_ecom"' in wf_txt
    assert "actions/deploy-pages@v4" in wf_txt

    cli_static = tmp_path / "cli_delta_static"
    cli_static.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-B",
        "-m",
        "backend.cli",
        "beachhead",
        "--static-dir",
        str(cli_static),
        "patrol",
        "--wedge",
        "cross_border_ecom",
        "--offline",
        "--only-on-change",
    ]
    run1 = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=True)
    out1 = json.loads(run1.stdout)
    assert out1["has_material_delta"]["cross_border_ecom"] is True
    assert out1["webhook_skipped_no_delta"]["cross_border_ecom"] is False

    run2 = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=True)
    out2 = json.loads(run2.stdout)
    assert out2["has_material_delta"]["cross_border_ecom"] is False
    assert out2["webhook_skipped_no_delta"]["cross_border_ecom"] is True

    db = Database(db_path=tmp_path / "pkg.sqlite3", static_dir=REPO_ROOT / "frontend" / "data")
    db.sync_from_static_dir(REPO_ROOT / "frontend" / "data")
    pkg = ExecutionStudioService(db).build_package(BEACHHEAD_FINGERPRINT)
    runner_py = next(f.content for f in pkg.files if f.path == "pipeline_runner.py")
    ast.parse(runner_py)
    assert "--interval-minutes" in runner_py
    assert "args.interval_minutes" in runner_py


def test_ac_fd014_003_frontend_bom_csv_rich_cards_and_strict_auditor_18col_gate(tmp_path: Path) -> None:
    """
    AC-FD014-003:
    - `frontend/js/app.js` renders 18-column CSV download (`feishu_warroom_18cols_cross_border_ecom.csv`),
      UTF-8 BOM (`\\uFEFF`), leaked merchandising tags, SKU codes, and cadence policy; `frontend/sw.js` >= `v15`.
    - `python3 -B -m backend.cli audit --strict` passes all 11 invariants (`score == 100, gaps == []`).
    - Red-team negative check: degrading `cross_border_ecom.bitable_csv` back to a 7-column header in a
      snapshot copy forces `audit --strict` to exit with `returncode == 1` and report `[CHK_SCENARIO1_BEACHHEAD]`.
    """
    app_js = (REPO_ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
    sw_js = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")

    assert "feishu_warroom_18cols_cross_border_ecom.csv" in app_js
    assert "\\uFEFF" in app_js
    assert "后台暗标：" in app_js
    assert "科学巡检节律：" in app_js
    m_sw = re.search(r"ai-opportunity-radar-v(\d+)", sw_js)
    assert m_sw and int(m_sw.group(1)) >= 15

    pos_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert pos_proc.returncode == 0, f"Strict audit failed: {pos_proc.stdout}\n{pos_proc.stderr}"
    pos_payload = json.loads(pos_proc.stdout)
    assert pos_payload["passed"] is True
    assert pos_payload["score"] == 100
    assert pos_payload["total_checks"] >= 11
    assert pos_payload["passed_checks"] == pos_payload["total_checks"]
    assert pos_payload["gaps"] == []

    # Negative red-team check: regress 1B CSV back to naive 7-column table
    broken_static = tmp_path / "broken_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", broken_static)
    bh_path = broken_static / "beachhead_patrol.json"
    bh_data = json.loads(bh_path.read_text(encoding="utf-8"))
    bh_data["wedges"]["cross_border_ecom"]["bitable_csv"] = (
        "异动标题,优先级别,结构化商业摘要,原始出处链接,去重主键,捕获时间,客户反馈标记\n"
        "简单标题,P0高优,简单摘要,https://us.ugreen.com/products/x,1234567890abcd,2026-12-16,待审阅\n"
    )
    bh_path.write_text(json.dumps(bh_data, ensure_ascii=False, indent=2), encoding="utf-8")

    neg_proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "audit",
            "--strict",
            "--db-path",
            str(tmp_path / "neg_18col.sqlite3"),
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
    assert any("CHK_SCENARIO1_BEACHHEAD" in g and "16 列" in g for g in neg_payload["gaps"])
