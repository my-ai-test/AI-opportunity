from __future__ import annotations

import asyncio
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import httpx

from backend.acquisition.service import CustomerAcquisitionService
from backend.database import Database
from backend.models import BuyerPreviewReport, FeishuSubscriberEntry, FeishuSubscriberLedger
from backend.notifiers.email_renderer import render_markdown_digest, render_report_email_html
from backend.omnichannel.feishu_access_guard import (
    FeishuSubscriberAccessGuard,
    _hash_member_key,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_ac_fd020_001_lock_cloud_drive_bitable_public_link_and_disable_buyer_reshare(tmp_path: Path) -> None:
    """
    AC-FD020-001:
    Verify `FeishuSubscriberAccessGuard.lock_bitable_public_link` enforces `link_share_entity == "closed"`,
    `share_entity == "only_full_access"`, `copy_entity == "only_full_access"`, and `comment_entity == "only_full_access"`
    via Feishu Drive v2 permissions API (and cleanly falls back to Drive v1 if v2 is unsupported).
    """
    captured_v2: list[dict] = []

    def handler_v2_ok(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/auth/v3/tenant_access_token/internal" in url:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "tok_fd020"})
        if "/drive/v2/permissions/bascnCloudDrive01/public" in url and request.method == "PATCH":
            payload = json.loads(request.content.decode("utf-8"))
            captured_v2.append({"params": dict(request.url.params), "body": payload})
            return httpx.Response(200, json={"code": 0, "msg": "success"})
        raise AssertionError(f"Unexpected request: {request.method} {url}")

    async def _run_v2() -> dict:
        transport = httpx.MockTransport(handler_v2_ok)
        async with httpx.AsyncClient(transport=transport) as client:
            guard = FeishuSubscriberAccessGuard("cli_app", "sec", static_dir=tmp_path, client=client)
            return await guard.lock_bitable_public_link(
                "https://icnm4gzumxw6.feishu.cn/base/bascnCloudDrive01?table=tblVhe2ENe7Lr8OX&view=vew4bP93aU"
            )

    res_v2 = asyncio.run(_run_v2())
    assert res_v2["ok"] is True
    assert res_v2["api_version"] == "v2"
    assert res_v2["app_token"] == "bascnCloudDrive01"
    assert len(captured_v2) == 1
    assert captured_v2[0]["params"]["type"] == "bitable"
    assert captured_v2[0]["body"]["link_share_entity"] == "closed"
    assert captured_v2[0]["body"]["share_entity"] == "only_full_access"
    assert captured_v2[0]["body"]["copy_entity"] == "only_full_access"
    assert captured_v2[0]["body"]["security_entity"] == "only_full_access"
    assert "comment_entity" not in captured_v2[0]["body"]

    # Also verify graceful Drive v1 fallback when Drive v2 returns non-zero code
    captured_v1: list[dict] = []

    def handler_v1_fallback(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/auth/v3/tenant_access_token/internal" in url:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "tok_fd020"})
        if "/drive/v2/permissions/bascnCloudDrive02/public" in url:
            return httpx.Response(200, json={"code": 1061002, "msg": "v2 unavailable"})
        if "/drive/v1/permissions/bascnCloudDrive02/public" in url and request.method == "PATCH":
            captured_v1.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, json={"code": 0, "msg": "success"})
        raise AssertionError(f"Unexpected request: {request.method} {url}")

    async def _run_v1() -> dict:
        transport = httpx.MockTransport(handler_v1_fallback)
        async with httpx.AsyncClient(transport=transport) as client:
            guard = FeishuSubscriberAccessGuard("cli_app", "sec", static_dir=tmp_path, client=client)
            return await guard.lock_bitable_public_link("bascnCloudDrive02")

    res_v1 = asyncio.run(_run_v1())
    assert res_v1["ok"] is True
    assert res_v1["api_version"] == "v1"
    assert len(captured_v1) == 1
    assert captured_v1[0]["link_share_entity"] == "closed"
    assert captured_v1[0]["share_entity"] == "only_full_access"


def test_ac_fd020_002_auto_track_7day_trial_collaborators_revoke_expired_and_protect_annual_vips(
    tmp_path: Path,
) -> None:
    """
    AC-FD020-002:
    Simulate a Cloud Drive Bitable collaborator list containing:
    1) `ou_owner_admin001` (`full_access`) -> NEVER revoked;
    2) `ou_fresh_trial111` (`view`, newly added) -> registered in `feishu_subscribers.json` with 7-day countdown & masked ID;
    3) `ou_expired_usr222` (`view`, first seen 8 days ago) -> automatically revoked via `DELETE .../members/ou_expired_usr222`;
    4) `ou_annual_vip333` (`view`, first seen 20 days ago, listed in `FEISHU_ANNUAL_VIP_MEMBERS`) -> protected & upgraded to 365-day `annual_vip`;
    5) `ou_bad_leaker444` (`view`, listed in `FEISHU_REVOKED_BLACKLIST`) -> immediately revoked via `DELETE .../members/ou_bad_leaker444`.
    """
    now_epoch = 1_800_000_000
    wedge_id = "cross_border_ecom"

    # Pre-seed ledger with an 8-day-old trial user and a 20-day-old user who just paid annual VIP
    seed_ledger = FeishuSubscriberLedger(
        updated_at="2026-12-10 00:00:00 (UTC+8)",
        trial_days_default=7,
        subscribers=[
            FeishuSubscriberEntry(
                member_key_hash=_hash_member_key(wedge_id, "ou_expired_usr222"),
                wedge_id=wedge_id,
                member_type="openid",
                masked_member_id="ou_e***222",
                masked_name="李*强",
                plan="trial_7d",
                status="active",
                first_seen_at="2026-12-09 10:00:00 (UTC+8)",
                first_seen_epoch=now_epoch - 8 * 86400,
                expires_at="2026-12-16 10:00:00 (UTC+8)",
                expires_epoch=now_epoch - 1 * 86400,
            ),
            FeishuSubscriberEntry(
                member_key_hash=_hash_member_key(wedge_id, "ou_annual_vip333"),
                wedge_id=wedge_id,
                member_type="openid",
                masked_member_id="ou_a***333",
                masked_name="王*总",
                plan="trial_7d",
                status="active",
                first_seen_at="2026-11-27 10:00:00 (UTC+8)",
                first_seen_epoch=now_epoch - 20 * 86400,
                expires_at="2026-12-04 10:00:00 (UTC+8)",
                expires_epoch=now_epoch - 13 * 86400,
            ),
        ],
    )
    (tmp_path / "feishu_subscribers.json").write_text(
        json.dumps(seed_ledger.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    deleted_members: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/auth/v3/tenant_access_token/internal" in url:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "tok_ttl"})
        if "/drive/v2/permissions/bascnEcomTable99/public" in url and request.method == "PATCH":
            return httpx.Response(200, json={"code": 0})
        if "/drive/v1/permissions/bascnEcomTable99/members" in url and request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "items": [
                            {
                                "member_id": "ou_owner_admin001",
                                "member_type": "openid",
                                "perm": "full_access",
                                "name": "店主本人",
                            },
                            {
                                "member_id": "cli_hawkeye_bot_app",
                                "member_type": "app",
                                "perm": "edit",
                                "name": "鹰眼商业情报雷达",
                            },
                            {
                                "member_id": "ou_fresh_trial111",
                                "member_type": "openid",
                                "perm": "view",
                                "name": "张新客",
                            },
                            {
                                "member_id": "ou_expired_usr222",
                                "member_type": "openid",
                                "perm": "view",
                                "name": "李到期强",
                            },
                            {
                                "member_id": "ou_annual_vip333",
                                "member_type": "openid",
                                "perm": "view",
                                "name": "王包年总",
                            },
                            {
                                "member_id": "ou_bad_leaker444",
                                "member_type": "openid",
                                "perm": "view",
                                "name": "赵贴链侠",
                            },
                        ]
                    },
                },
            )
        if "/drive/v1/permissions/bascnEcomTable99/members/" in url and request.method == "DELETE":
            mid = request.url.path.rsplit("/", 1)[-1]
            deleted_members.append((mid, request.url.params.get("member_type", "")))
            return httpx.Response(200, json={"code": 0})
        raise AssertionError(f"Unexpected request: {request.method} {url}")

    async def _run_guard() -> dict:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            guard = FeishuSubscriberAccessGuard("cli_app", "sec", static_dir=tmp_path, client=client)
            return await guard.enforce_table_collaborator_ttl(
                wedge_id,
                "https://icnm4gzumxw6.feishu.cn/base/bascnEcomTable99?table=tblVhe2ENe7Lr8OX",
                trial_days=7,
                annual_vip_raw="王包年总",
                revoked_blacklist_raw="赵贴链侠",
                lock_public_link=True,
                now_epoch=now_epoch,
            )

    res = asyncio.run(_run_guard())
    assert res["ok"] is True
    assert res["protected_admins"] == 2
    assert res["active_trials"] == 1
    assert res["active_annual_vips"] == 1
    assert len(res["revoked_expired"]) == 1
    assert len(res["revoked_blacklisted"]) == 1

    # Strictly ONLY expired user and blacklisted leaker were kicked; owner, bot, fresh trial & annual VIP untouched!
    assert set(deleted_members) == {
        ("ou_expired_usr222", "openid"),
        ("ou_bad_leaker444", "openid"),
    }

    # Verify saved ledger strictly masks all PII (zero raw ou_... OpenIDs or full real names)
    raw_ledger_txt = (tmp_path / "feishu_subscribers.json").read_text(encoding="utf-8")
    assert "ou_fresh_trial111" not in raw_ledger_txt
    assert "ou_expired_usr222" not in raw_ledger_txt
    assert "张新客" not in raw_ledger_txt
    saved = FeishuSubscriberLedger.model_validate_json(raw_ledger_txt)
    by_hash = {e.member_key_hash: e for e in saved.subscribers}
    fresh_entry = by_hash[_hash_member_key(wedge_id, "ou_fresh_trial111")]
    assert fresh_entry.status == "active"
    assert fresh_entry.expires_epoch == now_epoch + 7 * 86400
    vip_entry = by_hash[_hash_member_key(wedge_id, "ou_annual_vip333")]
    assert vip_entry.plan == "annual_vip"
    assert vip_entry.status == "active"
    assert vip_entry.expires_epoch == now_epoch + 365 * 86400


def test_ac_fd020_003_buyer_preview_physical_3row_cap_and_github_io_owner_gate(tmp_path: Path) -> None:
    """
    AC-FD020-003:
    - `CustomerAcquisitionService.build_and_export` generates `buyer_preview.json` with `len(records) == 3`
      and `locked_count > 0` for both wedges;
    - `frontend/js/buyer.js` fetches `./data/buyer_preview.json` and NEVER references `beachhead_patrol.json`;
    - `frontend/index.html` embeds the `github.io` owner gate (`ai_radar_owner_unlocked` -> `./buyer.html`);
    - Owner report emails include `?owner=hawkeye` so owner mobile clicks auto-unlock.
    """
    shutil.copy2(REPO_ROOT / "frontend" / "data" / "beachhead_patrol.json", tmp_path / "beachhead_patrol.json")
    svc = CustomerAcquisitionService(static_dir=tmp_path)
    asyncio.run(svc.build_and_export(allow_network=False, export_snapshot=True))

    preview_path = tmp_path / "buyer_preview.json"
    assert preview_path.exists()
    preview = BuyerPreviewReport.model_validate_json(preview_path.read_text(encoding="utf-8"))
    for wid in ("med_gov_tender", "cross_border_ecom"):
        w = preview.wedges[wid]
        assert len(w.records) == 3, f"{wid} leaked {len(w.records)} records in buyer_preview.json!"
        assert w.total_count > 3
        assert w.locked_count == w.total_count - 3

    buyer_js = (REPO_ROOT / "frontend" / "js" / "buyer.js").read_text(encoding="utf-8")
    assert '"./data/buyer_preview.json"' in buyer_js
    assert "beachhead_patrol.json" not in buyer_js

    index_html = (REPO_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "ai_radar_owner_unlocked" in index_html
    assert 'host.endsWith(".github.io")' in index_html
    assert 'window.location.replace("./buyer.html")' in index_html

    sw_js = (REPO_ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    m_sw = re.search(r"ai-opportunity-radar-v(\d+)", sw_js)
    assert m_sw is not None and int(m_sw.group(1)) >= 18
    assert '"./data/buyer_preview.json"' in sw_js

    # Verify private owner email CTA carries `?owner=hawkeye`
    db = Database(db_path=tmp_path / "t.db", static_dir=REPO_ROOT / "frontend" / "data")
    db.sync_from_static_dir(REPO_ROOT / "frontend" / "data")
    rep = db.get_latest_report()
    assert rep is not None
    html_mail = render_report_email_html(rep, "https://my-ai-test.github.io/AI-opportunity/")
    md_digest = render_markdown_digest(rep, "https://my-ai-test.github.io/AI-opportunity/")
    assert "owner=hawkeye" in html_mail
    assert "owner=hawkeye" in md_digest


def test_ac_fd020_004_fourteen_check_strict_audit_positive_and_preview_leak_redteam(tmp_path: Path) -> None:
    """
    AC-FD020-004:
    - Positive strict audit passes all 14 checks (`score == 100`, `total_checks >= 14`, `gaps == []`);
    - Negative Red-Team Test: injecting a 4th record into `buyer_preview.json` causes `audit --strict`
      to exit with code 1 and report `[CHK_ANTI_LEAK_DELIVERY]`.
    """
    pos_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert pos_proc.returncode == 0, f"14-check strict audit failed: {pos_proc.stdout}\n{pos_proc.stderr}"
    pos_payload = json.loads(pos_proc.stdout)
    assert pos_payload["passed"] is True
    assert pos_payload["score"] == 100
    assert pos_payload["total_checks"] >= 14
    assert pos_payload["passed_checks"] == pos_payload["total_checks"]
    assert pos_payload["gaps"] == []
    assert any(c["code"] == "CHK_ANTI_LEAK_DELIVERY" and c["passed"] is True for c in pos_payload["checks"])

    # Negative Red-Team Test: stuff a 4th record into buyer_preview.json
    leaked_static = tmp_path / "leaked_preview_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", leaked_static)
    p_file = leaked_static / "buyer_preview.json"
    p_data = json.loads(p_file.read_text(encoding="utf-8"))
    recs = p_data["wedges"]["cross_border_ecom"]["records"]
    recs.append(dict(recs[0]))
    p_file.write_text(json.dumps(p_data, ensure_ascii=False, indent=2), encoding="utf-8")

    neg_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict", "--static-dir", str(leaked_static)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert neg_proc.returncode == 1
    neg_payload = json.loads(neg_proc.stdout)
    assert neg_payload["passed"] is False
    assert any("CHK_ANTI_LEAK_DELIVERY" in g for g in neg_payload["gaps"])
