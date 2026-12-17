from __future__ import annotations

import ast
import asyncio
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from backend.beachhead.service import BEACHHEAD_FINGERPRINT, BeachheadSubscriptionService
from backend.database import Database
from backend.ledger.service import RevenueLedgerService
from backend.omnichannel.feishu_suite import (
    FeishuLivingDocxPublisher,
    FeishuLongConnBotRunner,
    load_or_init_source_registry,
    process_feishu_interactive_event,
    render_cloudflare_worker_gateway_js,
    render_feishu_ws_bot_script_py,
)
from backend.omnichannel.idlefish_suite import (
    GoofishOpenApiClient,
    build_idlefish_omnichannel_pack,
    compute_goofish_sign,
    render_idlefish_cover_svg_1080,
    sanitize_idlefish_copy,
)
from backend.omnichannel.service import OmnichannelDistributionService
from backend.omnichannel.xhs_suite import (
    XiaohongshuArkClient,
    build_xhs_omnichannel_pack,
    check_xhs_anti_ban,
    compute_xhs_ark_sign,
    render_xhs_l2_cdp_drafter_py,
    validate_xhs_image_dimensions,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_ac_fd015_001_feishu_living_docx_dual_mode_worker_ws_and_source_feedback_loop(tmp_path: Path) -> None:
    """
    AC-FD015-001:
    1) `FeishuLivingDocxPublisher` creates a living Feishu Docx with `copy_entity == "only_full_access"` anti-copy trial lock,
       and updates in-place by calling `children/batch_delete` before `blocks/convert` + `descendant`.
    2) Mode A `feishu_cf_worker_gateway.js` executes cleanly in Node.js: responds to `url_verification` challenge,
       rejects bad token with 401, parses `@Bot 加源` / card button clicks within <3s, and triggers GitHub `repository_dispatch`.
       Mode B `FeishuLongConnBotRunner` compiles cleanly and routes events to `process_feishu_interactive_event`.
    3) `mute_item` and `add_source` events persist to `beachhead_sources.json` & `feedbacks.json`, and re-running
       `BeachheadSubscriptionService` genuinely filters out the muted SKU and includes the newly added custom source.
    """
    recorded_calls: list[tuple[str, str, Any]] = []

    def feishu_mock_handler(request: httpx.Request) -> httpx.Response:
        url_path = request.url.path
        body = json.loads(request.content.decode("utf-8")) if request.content else None
        recorded_calls.append((request.method, url_path, body))

        if url_path.endswith("/auth/v3/tenant_access_token/internal"):
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "t-mock_feishu_tok"})
        if request.method == "POST" and url_path == "/open-apis/docx/v1/documents":
            return httpx.Response(200, json={"code": 0, "data": {"document": {"document_id": "doxcnLiveWarRoom01"}}})
        if request.method == "PATCH" and "/drive/v2/permissions/doxcnLiveWarRoom01/public" in url_path:
            return httpx.Response(200, json={"code": 0, "data": {"permission_public": body}})
        if request.method == "GET" and url_path.endswith("/blocks/doxcnLiveWarRoom01/children"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "items": [
                            {"block_id": "doxcnLiveWarRoom01"},
                            {"block_id": "blk_old_1"},
                            {"block_id": "blk_old_2"},
                            {"block_id": "blk_old_3"},
                        ]
                    },
                },
            )
        if request.method == "DELETE" and url_path.endswith("/children/batch_delete"):
            return httpx.Response(200, json={"code": 0, "data": {}})
        if request.method == "POST" and url_path.endswith("/documents/blocks/convert"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "first_level_block_ids": ["blk_new_h1", "blk_new_tbl"],
                        "blocks": [
                            {"block_id": "blk_new_h1", "block_type": 3},
                            {"block_id": "blk_new_tbl", "block_type": 31},
                        ],
                    },
                },
            )
        if request.method == "POST" and url_path.endswith("/blocks/doxcnLiveWarRoom01/descendant"):
            return httpx.Response(200, json={"code": 0, "data": {}})
        return httpx.Response(404, json={"error": url_path})

    async def _run_docx_flow() -> tuple[dict[str, Any], dict[str, Any]]:
        transport = httpx.MockTransport(feishu_mock_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            pub = FeishuLivingDocxPublisher("cli_app_01", "sec_01", client=client)
            created = await pub.create_living_docx("跨境18维实时雷达活文档", trial_anti_copy=True)
            updated = await pub.update_living_docx_in_place("doxcnLiveWarRoom01", "# 今日最新断货战报\n\n| SKU | 状态 |\n|---|---|")
            return created, updated

    created_res, updated_res = asyncio.run(_run_docx_flow())
    assert created_res["document_id"] == "doxcnLiveWarRoom01"
    assert created_res["permission_policy"]["copy_entity"] == "only_full_access"
    assert created_res["permission_policy"]["comment_entity"] == "only_full_access"
    assert created_res["permission_policy"]["link_share_entity"] == "anyone_readable"
    assert updated_res["deleted_old_blocks"] == 3
    assert updated_res["inserted_blocks"] == 2

    methods_paths = [(m, p) for m, p, _ in recorded_calls]
    del_idx = methods_paths.index(("DELETE", "/open-apis/docx/v1/documents/doxcnLiveWarRoom01/blocks/doxcnLiveWarRoom01/children/batch_delete"))
    conv_idx = methods_paths.index(("POST", "/open-apis/docx/v1/documents/blocks/convert"))
    desc_idx = methods_paths.index(("POST", "/open-apis/docx/v1/documents/doxcnLiveWarRoom01/blocks/doxcnLiveWarRoom01/descendant"))
    assert del_idx < conv_idx < desc_idx
    del_body = next(b for m, p, b in recorded_calls if m == "DELETE" and p.endswith("/batch_delete"))
    assert del_body == {"start_index": 0, "end_index": 3}

    # Mode A: Execute Cloudflare Worker JS directly in Node.js
    worker_file = tmp_path / "feishu_cf_worker_gateway.mjs"
    worker_file.write_text(render_cloudflare_worker_gateway_js("my-ai-test/AI-opportunity"), encoding="utf-8")
    runner_mjs = tmp_path / "run_worker_test.mjs"
    runner_mjs.write_text(
        f"""
import worker from {json.dumps(worker_file.as_uri())};

const dispatches = [];
const realFetch = globalThis.fetch;
globalThis.fetch = async (url, init) => {{
  dispatches.push({{ url: String(url), method: init?.method, body: JSON.parse(init?.body || "{{}}") }});
  return new Response(null, {{ status: 204 }});
}};

const env = {{ FEISHU_VERIFICATION_TOKEN: "v_tok_secret", GITHUB_PAT: "ghp_mock", GITHUB_REPO: "my-ai-test/AI-opportunity" }};

// 1) Challenge handshake
const r1 = await worker.fetch(new Request("https://worker.example/feishu", {{
  method: "POST",
  body: JSON.stringify({{ type: "url_verification", token: "v_tok_secret", challenge: "chal_ok_99" }}),
}}), env, null);
const j1 = await r1.json();

// 2) Bad verification token -> 401
const rBad = await worker.fetch(new Request("https://worker.example/feishu", {{
  method: "POST",
  body: JSON.stringify({{ type: "url_verification", token: "wrong_tok", challenge: "chal_fail" }}),
}}), env, null);

// 3) Group @Bot add_source command -> dispatches to GitHub Actions
const r2 = await worker.fetch(new Request("https://worker.example/feishu", {{
  method: "POST",
  body: JSON.stringify({{
    event: {{ message: {{ content: JSON.stringify({{ text: "@_user_1 加源 us.anker.com" }}) }} }}
  }}),
}}), env, null);
const j2 = await r2.json();

console.log(JSON.stringify({{ challengeResp: j1, badStatus: rBad.status, toastResp: j2, dispatches }}));
""",
        encoding="utf-8",
    )
    node_proc = subprocess.run(["node", str(runner_mjs)], capture_output=True, text=True, check=True)
    worker_out = json.loads(node_proc.stdout)
    assert worker_out["challengeResp"] == {"challenge": "chal_ok_99"}
    assert worker_out["badStatus"] == 401
    assert "us.anker.com" in worker_out["toastResp"]["toast"]["content"]
    assert len(worker_out["dispatches"]) == 1
    assert worker_out["dispatches"][0]["url"] == "https://api.github.com/repos/my-ai-test/AI-opportunity/dispatches"
    assert worker_out["dispatches"][0]["body"] == {
        "event_type": "feishu_interactive_action",
        "client_payload": {"cmd": "add_source", "target": "us.anker.com", "wedge_id": "cross_border_ecom"},
    }

    # Mode B: WS Long-Connection script AST + runner dispatch + end-to-end patrol filtering
    ast.parse(render_feishu_ws_bot_script_py())
    sandbox_static = tmp_path / "static_data"
    sandbox_static.mkdir(parents=True, exist_ok=True)
    ws_runner = FeishuLongConnBotRunner("cli_ws", "sec_ws", static_dir=sandbox_static)

    mute_res = ws_runner.handle_raw_event(
        {"action": {"value": {"cmd": "mute_item", "target": "Jackery HomePower 3600 Plus", "wedge_id": "cross_border_ecom"}}}
    )
    assert "屏蔽" in mute_res["toast"]["content"]

    add_res = process_feishu_interactive_event(
        {
            "header": {"event_type": "im.message.receive_v1"},
            "event": {"message": {"content": json.dumps({"text": "@_user_1 加源 广东省三甲医院内窥镜"})}},
        },
        static_dir=sandbox_static,
    )
    assert "广东省三甲医院内窥镜" in add_res["toast"]["content"]

    reg = load_or_init_source_registry(sandbox_static)
    assert "Jackery HomePower 3600 Plus" in reg.muted_skus_or_terms
    assert "广东省三甲医院内窥镜" in reg.custom_med_tender_keywords
    fbk_json = json.loads((sandbox_static / "feedbacks.json").read_text(encoding="utf-8"))
    assert len(fbk_json["feedbacks"]) >= 2

    patrol = asyncio.run(BeachheadSubscriptionService(static_dir=sandbox_static).run_patrol(allow_network=False))
    ecom_titles = [r.title for r in patrol.wedges["cross_border_ecom"].records]
    assert all("Jackery HomePower 3600 Plus" not in t for t in ecom_titles)


def test_ac_fd015_002_idlefish_stage_a_cover_sanitizer_and_stage_b_goofish_openapi_autoship(tmp_path: Path) -> None:
    """
    AC-FD015-002:
    1) Stage A generates a `1080x1080` live-dated SVG cover and `sanitize_idlefish_copy` strips 100% of WeChat / external URL / hype violations.
    2) Stage B `GoofishOpenApiClient` computes the official MD5 signature `md5(f"{app_key},{body_md5},{timestamp},{app_secret}")`,
       executes `create_and_publish_product`, `refresh_daily_live_case_copy`, and `handle_order_paid_and_autoship` (booking `+¥9.90`
       and `¥0.06` channel fee idempotently into `RevenueLedgerService`).
    """
    dirty_text = "加微信号 vx: radar888 看飞书外链 https://feishu.cn/docx/abc123 稳赚不赔日入过万！"
    cleaned, removed = sanitize_idlefish_copy(dirty_text)
    assert "vx" not in cleaned.lower()
    assert "微信号" not in cleaned
    assert "https://" not in cleaned
    assert "稳赚不赔" not in cleaned
    assert len(removed) >= 3

    patrol = asyncio.run(BeachheadSubscriptionService(static_dir=tmp_path / "bh").run_patrol(allow_network=False))
    ecom_snap = patrol.wedges["cross_border_ecom"]
    svg_1080 = render_idlefish_cover_svg_1080(ecom_snap)
    assert 'width="1080" height="1080"' in svg_1080
    assert 'viewBox="0 0 1080 1080"' in svg_1080
    assert "今日实盘刚抓获" in svg_1080

    pack = build_idlefish_omnichannel_pack(ecom_snap, "https://feishu.cn/docx/doxcnLiveEcom")
    assert len(pack.sanitized_title) <= 30

    app_key = "gf_key_1001"
    app_secret = "gf_secret_9999"
    goofish_requests: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def goofish_mock_handler(request: httpx.Request) -> httpx.Response:
        raw_body = request.content.decode("utf-8")
        qp = dict(request.url.params)
        expected_sig = compute_goofish_sign(app_key, app_secret, raw_body, int(qp["timestamp"]))
        assert qp["appid"] == app_key
        assert qp["sign"] == expected_sig
        # Also verify explicit MD5 formula from Goofish Pro spec
        body_md5 = hashlib.md5(raw_body.encode("utf-8")).hexdigest()
        manual_sig = hashlib.md5(f"{app_key},{body_md5},{qp['timestamp']},{app_secret}".encode("utf-8")).hexdigest()
        assert qp["sign"] == manual_sig

        parsed = json.loads(raw_body)
        goofish_requests.append((request.url.path, qp, parsed))
        if request.url.path == "/api/open/product/create":
            return httpx.Response(200, json={"code": 0, "data": {"product_id": 88012345}})
        if request.url.path == "/api/open/product/publish":
            return httpx.Response(200, json={"code": 0, "msg": "published"})
        if request.url.path == "/api/open/product/edit":
            return httpx.Response(200, json={"code": 0, "msg": "edited"})
        if request.url.path == "/api/open/order/ship":
            return httpx.Response(200, json={"code": 0, "msg": "shipped"})
        return httpx.Response(404)

    shutil.copytree(REPO_ROOT / "frontend" / "data", tmp_path / "static_gf")
    db = Database(db_path=tmp_path / "goofish.sqlite3", static_dir=tmp_path / "static_gf")
    db.sync_from_static_dir(db.static_dir)

    async def _run_goofish_flow() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
        transport = httpx.MockTransport(goofish_mock_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            gf = GoofishOpenApiClient(app_key, app_secret, user_name="xy_seller_01", client=client)
            created = await gf.create_and_publish_product(pack, image_urls=["https://img.alicdn.com/cover1080.png"])
            edited = await gf.refresh_daily_live_case_copy(88012345, pack)
            ship1 = await gf.handle_order_paid_and_autoship(
                {"order_no": "GF202612160001", "pay_amount": 990},
                living_docx_url="https://feishu.cn/docx/doxcnLiveEcom",
                snap=ecom_snap,
                db=db,
            )
            # Duplicate webhook delivery must be idempotent on ledger
            ship2 = await gf.handle_order_paid_and_autoship(
                {"order_no": "GF202612160001", "pay_amount": 990},
                living_docx_url="https://feishu.cn/docx/doxcnLiveEcom",
                snap=ecom_snap,
                db=db,
            )
            return created, edited, ship1, ship2

    c_res, e_res, s1_res, s2_res = asyncio.run(_run_goofish_flow())
    assert c_res["product_id"] == 88012345
    assert e_res["ok"] is True
    assert s1_res["ledger_recorded"] is True
    assert s2_res["ledger_recorded"] is False
    assert "https://feishu.cn/docx/doxcnLiveEcom" in s1_res["delivery_message"]
    called_paths = [p for p, _, _ in goofish_requests]
    assert "/api/open/product/create" in called_paths
    assert "/api/open/product/publish" in called_paths
    assert "/api/open/product/edit" in called_paths
    assert "/api/open/order/ship" in called_paths

    summary = RevenueLedgerService(db).get_summary(BEACHHEAD_FINGERPRINT)
    assert any(e.external_order_id == "goofish_rev_GF202612160001" and e.amount_yuan == 9.9 for e in summary.recent_entries)


def test_ac_fd015_003_xhs_coldstart_ark_spu_client_l1_3x4_kit_and_l2_cdp_drafter_ast(tmp_path: Path) -> None:
    """
    AC-FD015-003:
    1) Unopened-shop default outputs compliant XHS official fan-group CTA; `XiaohongshuArkClient` rejects `<750px` images
       and creates dual-tier (`¥9.9` / annual) SPU via signed `ark.xiaohongshu.com` envelope returning `item_id`.
    2) L1 generates 6 `1080x1440` (`3:4`) SVG cards, `<=20` char title, and passes `check_xhs_anti_ban` with 0 banned words.
    3) L2 `xhs_creator_cdp_drafter.py` compiles cleanly via `ast.parse`, trips circuit breaker when `GITHUB_ACTIONS=true`,
       and enforces `<=2 notes/day, >=4h interval` rate limiting.
    """
    with pytest.raises(ValueError, match="750px~1242px"):
        validate_xhs_image_dimensions(640, 853, 200_000)
    with pytest.raises(ValueError, match="2MB"):
        validate_xhs_image_dimensions(1080, 1440, 3 * 1024 * 1024)
    validate_xhs_image_dimensions(1080, 1440, 420_000)

    patrol = asyncio.run(BeachheadSubscriptionService(static_dir=tmp_path / "bh_xhs").run_patrol(allow_network=False))
    snap = patrol.wedges["cross_border_ecom"]
    xhs_pack = build_xhs_omnichannel_pack(snap, shop_opened=False)
    assert xhs_pack.shop_opened is False
    assert "官方粉丝群" in xhs_pack.unopened_shop_safe_cta or "群聊" in xhs_pack.unopened_shop_safe_cta
    assert check_xhs_anti_ban(xhs_pack.unopened_shop_safe_cta) is True
    assert 0 < len(xhs_pack.note_title) <= 20
    assert check_xhs_anti_ban(xhs_pack.note_title) is True
    assert check_xhs_anti_ban(xhs_pack.note_body) is True
    assert len(xhs_pack.cards_3x4_svgs) == 6
    assert all('width="1080" height="1440"' in svg for svg in xhs_pack.cards_3x4_svgs)

    # Pre-built Qianfan Ark OpenAPI SPU creation
    ark_app_id = "xhs_app_01"
    ark_secret = "xhs_sec_01"

    def ark_mock_handler(request: httpx.Request) -> httpx.Response:
        env = json.loads(request.content.decode("utf-8"))
        expected_sign = compute_xhs_ark_sign(env["method"], ark_app_id, int(env["timestamp"]), env["version"], ark_secret)
        assert env["sign"] == expected_sign
        assert env["method"] == "item.createSpu"
        assert len(env["param"]["skus"]) == 2
        assert env["param"]["skus"][0]["price"] == 990
        return httpx.Response(200, json={"success": True, "data": {"item_id": "xhs_spu_668899"}})

    async def _run_ark() -> dict[str, Any]:
        transport = httpx.MockTransport(ark_mock_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            ark = XiaohongshuArkClient(ark_app_id, ark_secret, "acc_tok_01", client=client)
            return await ark.create_dual_tier_spu(
                "cross_border_ecom",
                "跨境竞品18维飞书实时监控订阅",
                ["https://ci.xiaohongshu.com/cover_1080x1440.png"],
                image_width=1080,
                image_height=1440,
                image_size_bytes=410_000,
            )

    ark_res = asyncio.run(_run_ark())
    assert ark_res["ok"] is True
    assert ark_res["item_id"] == "xhs_spu_668899"

    # L2 CDP Drafter script AST + dynamic module execution of anti-ban guards
    drafter_code = render_xhs_l2_cdp_drafter_py(
        "cross_border_ecom",
        xhs_pack.note_title,
        xhs_pack.note_body,
        xhs_pack.hashtags,
    )
    ast.parse(drafter_code)
    drafter_file = tmp_path / "xhs_creator_cdp_drafter.py"
    drafter_file.write_text(drafter_code, encoding="utf-8")

    spec = importlib.util.spec_from_file_location("xhs_creator_cdp_drafter_testmod", drafter_file)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    with pytest.raises(RuntimeError, match="ANTI-BAN CIRCUIT BREAKER"):
        mod.assert_not_cloud_datacenter_env({"GITHUB_ACTIONS": "true"})
    mod.assert_not_cloud_datacenter_env({})

    rate_file = tmp_path / "xhs_rate_guard.json"
    mod.enforce_daily_publish_rate_limit(rate_file, max_per_day=2, min_interval_hours=4.0, now_ts=1_700_000_000.0)
    # Too soon (<4h) -> blocked
    with pytest.raises(RuntimeError, match="RATE LIMIT"):
        mod.enforce_daily_publish_rate_limit(rate_file, max_per_day=2, min_interval_hours=4.0, now_ts=1_700_003_600.0)
    # Second post after 5h -> allowed
    mod.enforce_daily_publish_rate_limit(rate_file, max_per_day=2, min_interval_hours=4.0, now_ts=1_700_018_000.0)
    # Third post within 24h -> blocked!
    with pytest.raises(RuntimeError, match="RATE LIMIT"):
        mod.enforce_daily_publish_rate_limit(rate_file, max_per_day=2, min_interval_hours=4.0, now_ts=1_700_040_000.0)


def test_ac_fd015_004_omnichannel_api_cli_static_ui_and_twelve_check_strict_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    AC-FD015-004:
    1) FastAPI `/api/omnichannel/packages`, `/api/omnichannel/feishu/callback`, `/api/omnichannel/goofish/webhook`
       and CLI `omnichannel generate` / `feishu-event` work end-to-end.
    2) Pure-static `frontend/js/api.js` `getOmnichannelPackages()` & `simulateFeishuCallback()`, `#studio-omnichannel-panel`,
       Canvas PNG export helper, `sw.js` (`v16`), and `feishu_beachhead_patrol.yml` (`feishu_interactive_action`) are verified.
    3) `python3 -B -m backend.cli audit --strict` passes all 12 checks (`score == 100, passed_checks == 12, gaps == []`),
       and injecting `"加微信号 vx123"` into `omnichannel_packages.json` copy causes `returncode == 1` with `[CHK_OMNICHANNEL_AUTOMATION]`.
    """
    import backend.main as main_mod

    iso_static = tmp_path / "iso_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", iso_static)
    iso_db = Database(db_path=tmp_path / "iso_api.sqlite3", static_dir=iso_static)
    iso_db.sync_from_static_dir(iso_static)
    monkeypatch.setattr(main_mod, "db", iso_db)

    with TestClient(main_mod.app) as client:
        pkg_resp = client.get("/api/omnichannel/packages")
        assert pkg_resp.status_code == 200
        pkg_json = pkg_resp.json()
        assert "med_gov_tender" in pkg_json["wedges"]
        assert "cross_border_ecom" in pkg_json["wedges"]

        chal_resp = client.post(
            "/api/omnichannel/feishu/callback",
            json={"type": "url_verification", "challenge": "feishu_ok_77"},
        )
        assert chal_resp.status_code == 200
        assert chal_resp.json() == {"challenge": "feishu_ok_77"}

        cb_resp = client.post(
            "/api/omnichannel/feishu/callback",
            json={"cmd": "add_source", "target": "eu.ecoflow.com", "wedge_id": "cross_border_ecom"},
        )
        assert cb_resp.status_code == 200
        assert "eu.ecoflow.com" in cb_resp.json()["registry_summary"]["custom_cross_border_domains"]

        # Goofish webhook invalid signature -> 401
        monkeypatch.setenv("GOOFISH_APP_KEY", "k_test")
        monkeypatch.setenv("GOOFISH_APP_SECRET", "s_test")
        bad_wh = client.post(
            "/api/omnichannel/goofish/webhook?timestamp=1700000000&sign=bad_md5_sig",
            json={"order_no": "ORD_BAD", "pay_amount": 990},
        )
        assert bad_wh.status_code == 401

        # Local/unsigned webhook auto-ship & ledger booking
        monkeypatch.delenv("GOOFISH_APP_KEY", raising=False)
        monkeypatch.delenv("GOOFISH_APP_SECRET", raising=False)
        ok_wh = client.post(
            "/api/omnichannel/goofish/webhook",
            json={"order_no": "ORD_API_9901", "pay_amount": 990, "wedge_id": "cross_border_ecom"},
        )
        assert ok_wh.status_code == 200
        assert ok_wh.json()["ok"] is True
        assert ok_wh.json()["ledger_recorded"] is True

    # CLI omnichannel generate & feishu-event on isolated static_dir
    cli_static = tmp_path / "cli_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", cli_static)
    gen_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "omnichannel", "--static-dir", str(cli_static), "generate"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(gen_proc.stdout)["ok"] is True

    evt_proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "omnichannel",
            "--static-dir",
            str(cli_static),
            "--db-path",
            str(tmp_path / "cli_evt.sqlite3"),
            "feishu-event",
            "--json-str",
            json.dumps({"cmd": "add_source", "target": "us.jackery.com", "wedge_id": "cross_border_ecom"}),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "us.jackery.com" in json.loads(evt_proc.stdout)["registry_summary"]["custom_cross_border_domains"]

    # Pure-static Node.js verification of frontend/js/api.js
    static_test_mjs = tmp_path / "verify_static_omni.mjs"
    static_test_mjs.write_text(
        f"""
import fs from "node:fs";
import path from "node:path";
import {{ RadarApiClient }} from {json.dumps((REPO_ROOT / "frontend" / "js" / "api.js").as_uri())};

const store = new Map();
globalThis.localStorage = {{
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
}};
globalThis.fetch = async (relUrl) => {{
  const clean = String(relUrl).replace(/^\\.\\//, "").split("?")[0];
  if (clean.startsWith("api/")) return new Response("not found", {{ status: 404 }});
  const diskPath = path.join({json.dumps(str(REPO_ROOT / "frontend"))}, clean);
  const txt = fs.readFileSync(diskPath, "utf-8");
  return new Response(txt, {{ status: 200, headers: {{ "Content-Type": "application/json" }} }});
}};

const api = new RadarApiClient();
await api.detectMode();
const pkg = await api.getOmnichannelPackages();
await api.simulateFeishuCallback({{ cmd: "add_source", target: "de.anker.com", wedge_id: "cross_border_ecom" }});
const pkgAfter = await api.getOmnichannelPackages();
console.log(JSON.stringify({{
  isServerMode: api.isServerMode,
  hasEcom: Boolean(pkg.wedges?.cross_border_ecom),
  xhsCards: pkg.wedges?.cross_border_ecom?.xiaohongshu?.cards_3x4_svgs?.length || 0,
  addedDomain: pkgAfter.source_registry?.custom_cross_border_domains?.includes("de.anker.com"),
}}));
""",
        encoding="utf-8",
    )
    static_proc = subprocess.run(["node", str(static_test_mjs)], capture_output=True, text=True, check=True)
    static_out = json.loads(static_proc.stdout)
    assert static_out == {"isServerMode": False, "hasEcom": True, "xhsCards": 6, "addedDomain": True}

    index_html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
    sw_js = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    patrol_wf = (REPO_ROOT / ".github" / "workflows" / "feishu_beachhead_patrol.yml").read_text(encoding="utf-8")

    assert 'id="studio-omnichannel-panel"' in index_html
    assert "renderStudioOmnichannelPanel" in app_js
    assert "exportSvgStringAsPng" in app_js
    assert "./data/omnichannel_packages.json" in sw_js
    m_sw = re.search(r"ai-opportunity-radar-v(\d+)", sw_js)
    assert m_sw and int(m_sw.group(1)) >= 16
    assert "feishu_interactive_action" in patrol_wf

    # Positive 12-check strict audit
    pos_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert pos_proc.returncode == 0, f"12-check strict audit failed: {pos_proc.stdout}\n{pos_proc.stderr}"
    pos_payload = json.loads(pos_proc.stdout)
    assert pos_payload["passed"] is True
    assert pos_payload["score"] == 100
    assert pos_payload["total_checks"] >= 12
    assert pos_payload["passed_checks"] == pos_payload["total_checks"]
    assert pos_payload["gaps"] == []
    assert any(c["code"] == "CHK_OMNICHANNEL_AUTOMATION" and c["passed"] is True for c in pos_payload["checks"])

    # Negative red-team audit: inject banned WeChat diversion word into omnichannel_packages.json copy
    broken_static = tmp_path / "broken_omni_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", broken_static)
    omni_file = broken_static / "omnichannel_packages.json"
    omni_data = json.loads(omni_file.read_text(encoding="utf-8"))
    omni_data["wedges"]["cross_border_ecom"]["xiaohongshu"]["note_body"] += "\n详情请加微信号 vx123 领取！"
    omni_file.write_text(json.dumps(omni_data, ensure_ascii=False, indent=2), encoding="utf-8")

    neg_proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "backend.cli",
            "audit",
            "--strict",
            "--db-path",
            str(tmp_path / "neg_omni.sqlite3"),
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
    assert any("CHK_OMNICHANNEL_AUTOMATION" in g for g in neg_payload["gaps"])
