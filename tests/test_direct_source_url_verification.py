from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys
import httpx

from backend.beachhead.service import (
    _make_record_key,
    _verified_cross_border_baseline,
    _verified_med_tender_baseline,
    decode_google_news_article_url,
    is_valid_direct_source_url,
    sync_records_to_feishu_bitable,
    verify_live_source_url,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_ac_fd021_001_unwrap_google_news_redirect_and_enforce_official_gov_edu_detail_url() -> None:
    """
    AC-FD021-001:
    - `decode_google_news_article_url` unwraps both 2024+ `Fbv4je` `batchexecute` tokens and legacy Base64 tokens
      into the direct official `.gov.cn` / `.edu.cn` detail page URL;
    - `is_valid_direct_source_url` strictly rejects `news.google.com`, bare domain homepages (`/`), and paginated
      list URLs (`?pageNum=44`), while accepting real `.gov.cn` / `.edu.cn` detail URLs and `/products/<handle>`.
    """
    target_gov_url = "https://www.dg.gov.cn/dgzmtz/gkmlpt/content/4/4620/post_4620641.html"

    # 1. Test 2024+ AU_yqL Fbv4je batchexecute unwrapping
    def mock_gnews_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "news.google.com/articles/CBMiMockToken01" in url:
            return httpx.Response(
                200,
                text='<html><body><c-wiz><div data-n-a-id="CBMiMockToken01" data-n-a-ts="1765900000" data-n-a-sg="MOCK_SIG_99"></div></c-wiz></body></html>',
            )
        if "news.google.com/_/DotsSplashUi/data/batchexecute" in url and request.method == "POST":
            inner_res = json.dumps(["garturlres", target_gov_url, 1])
            line = json.dumps([["wrb.fr", "Fbv4je", inner_res, None, None, None, "generic"]])
            return httpx.Response(200, text=")]}'\n\n" + line + "\n")
        raise AssertionError(f"Unexpected request: {request.method} {url}")

    async def _run_fbv4je() -> str:
        async with httpx.AsyncClient(transport=httpx.MockTransport(mock_gnews_handler)) as client:
            return await decode_google_news_article_url(
                client,
                "https://news.google.com/rss/articles/CBMiMockToken01?oc=5",
            )

    assert asyncio.run(_run_fbv4je()) == target_gov_url

    # 2. Test legacy URL-safe Base64 unwrapping
    b64_tok = base64.urlsafe_b64encode(b"\x08\x13\x22" + target_gov_url.encode("utf-8")).decode("ascii").rstrip("=")

    async def _run_b64() -> str:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda req: httpx.Response(500))
        ) as client:
            return await decode_google_news_article_url(
                client,
                f"https://news.google.com/rss/articles/{b64_tok}?oc=5",
            )

    assert asyncio.run(_run_b64()) == target_gov_url

    # 3. Test strict direct-origin URL hygiene rules
    assert is_valid_direct_source_url(target_gov_url, wedge_id="med_gov_tender") is True
    assert is_valid_direct_source_url("https://cgzb.tyut.edu.cn/info/1075/5214.htm", wedge_id="med_gov_tender") is True
    assert (
        is_valid_direct_source_url(
            "https://www.ggzy.gov.cn/information/deal/html/a/150000/0201/20260806/001512aa5691.html",
            wedge_id="med_gov_tender",
        )
        is True
    )
    assert (
        is_valid_direct_source_url(
            "https://news.google.com/rss/articles/CBMiMockToken01?oc=5",
            wedge_id="med_gov_tender",
        )
        is False
    )
    assert is_valid_direct_source_url("https://www.dongtai.gov.cn/", wedge_id="med_gov_tender") is False
    assert (
        is_valid_direct_source_url(
            "https://www.dongtai.gov.cn/col/col7994/?uid=27566&pageNum=44",
            wedge_id="med_gov_tender",
        )
        is False
    )
    assert (
        is_valid_direct_source_url(
            "https://us.ugreen.com/products/95993-amz",
            wedge_id="cross_border_ecom",
        )
        is True
    )
    assert is_valid_direct_source_url("https://us.ugreen.com/", wedge_id="cross_border_ecom") is False


def test_ac_fd021_002_live_http200_verifier_drops_dead_or_ssl_broken_urls_and_extracts_ggzy_heading() -> None:
    """
    AC-FD021-002:
    - `verify_live_source_url` rejects HTTP 404, TLS/connection failures (`ConnectError`), soft-404 pages,
      and silent homepage redirects, while passing genuine HTTP 200 detail pages and extracting real `<h4>`
      tender titles from `ggzy.gov.cn` detail HTML.
    - All baseline fallback URLs in `_verified_med_tender_baseline` and `_verified_cross_border_baseline`
      satisfy `is_valid_direct_source_url`.
    """
    ggzy_url = "https://www.ggzy.gov.cn/information/deal/html/b/140000/0201/20260802/0014a5059572.html"
    dead_404_url = "https://us.ugreen.com/products/discontinued-404-bundle"
    tls_err_url = "https://www.lg.gov.cn/xxgk/zwgk/tzgg/content/post_13109831.html"
    soft_404_url = "https://www.dongtai.gov.cn/art/2026/12/missing_notice.html"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == ggzy_url:
            body = (
                "<html><head><title>全国公共资源交易平台</title></head><body>"
                "<h4>泽州县医疗集团人民医院2026年医疗设备采购（第一批）（第三包二次）的采购公告</h4>"
                + ("<div>招标采购技术参数详情与预算说明正文内容。</div>" * 30)
                + "</body></html>"
            )
            return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=body)
        if url == dead_404_url:
            return httpx.Response(404, headers={"content-type": "text/html"}, text="Not Found" * 120)
        if url == tls_err_url:
            raise httpx.ConnectError("[SSL: BAD_ECPOINT] bad ecpoint")
        if url == soft_404_url:
            body = "<html><head><title>404 Not Found - 您访问的页面不存在</title></head><body>" + ("x" * 900) + "</body></html>"
            return httpx.Response(200, headers={"content-type": "text/html"}, text=body)
        raise AssertionError(f"Unexpected URL: {url}")

    async def _run_checks() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
            ok1, final1, heading1 = await verify_live_source_url(client, ggzy_url, wedge_id="med_gov_tender")
            assert ok1 is True
            assert final1 == ggzy_url
            assert heading1 == "泽州县医疗集团人民医院2026年医疗设备采购（第一批）（第三包二次）的采购公告"

            ok2, _, _ = await verify_live_source_url(client, dead_404_url, wedge_id="cross_border_ecom")
            assert ok2 is False

            ok3, _, _ = await verify_live_source_url(client, tls_err_url, wedge_id="med_gov_tender")
            assert ok3 is False

            ok4, _, _ = await verify_live_source_url(client, soft_404_url, wedge_id="med_gov_tender")
            assert ok4 is False

    asyncio.run(_run_checks())

    for rec in _verified_med_tender_baseline("2026-12-17 18:00:00 (UTC+8)"):
        assert is_valid_direct_source_url(rec.source_url, wedge_id="med_gov_tender"), rec.source_url
    for rec in _verified_cross_border_baseline("12-17 02:00 PST / 2026-12-17 18:00 CST"):
        assert is_valid_direct_source_url(rec.source_url, wedge_id="cross_border_ecom"), rec.source_url


def test_ac_fd021_003_feishu_bitable_sync_auto_prunes_stale_google_news_and_homepage_rows() -> None:
    """
    AC-FD021-003:
    When `sync_records_to_feishu_bitable` inspects existing Bitable rows, any row whose `原始出处链接`
    is a `news.google.com` redirector or a bare government homepage (`/`) is automatically deleted via
    `POST .../records/batch_delete` (`pruned_invalid_url_count == 2`), while valid direct `.gov.cn` rows
    are preserved and new verified direct rows are inserted.
    """
    fresh_list = _verified_med_tender_baseline("2026-12-17 18:00:00 (UTC+8)")[:2]
    kept_key = fresh_list[0].record_key
    kept_url = fresh_list[0].source_url

    deleted_ids: list[str] = []
    created_rows: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        if "/auth/v3/tenant_access_token/internal" in url:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "tok_fd021"})
        if url.endswith("/records") or "/records?" in url:
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "items": [
                            {
                                "record_id": "rec_old_gnews_01",
                                "fields": {
                                    "去重主键": _make_record_key("med_gov_tender", "旧中转标讯", "https://news.google.com/rss/articles/CBMiOld"),
                                    "原始出处链接": {
                                        "link": "https://news.google.com/rss/articles/CBMiOld?oc=5",
                                        "text": "查看一手原链接",
                                    },
                                },
                            },
                            {
                                "record_id": "rec_old_homepage_02",
                                "fields": {
                                    "去重主键": _make_record_key("med_gov_tender", "旧裸首页标讯", "https://www.lg.gov.cn/"),
                                    "原始出处链接": {"link": "https://www.lg.gov.cn/", "text": "查看一手原链接"},
                                },
                            },
                            {
                                "record_id": "rec_valid_direct_03",
                                "fields": {
                                    "去重主键": kept_key,
                                    "原始出处链接": {"link": kept_url, "text": "查看一手原链接"},
                                },
                            },
                        ]
                    },
                },
            )
        if "/records/batch_delete" in url and request.method == "POST":
            deleted_ids.extend(body.get("records") or [])
            return httpx.Response(200, json={"code": 0, "data": {}})
        if "/records/batch_create" in url and request.method == "POST":
            created_rows.extend(body.get("records") or [])
            return httpx.Response(200, json={"code": 0, "data": {"records": body.get("records") or []}})
        raise AssertionError(f"Unexpected Feishu API call: {request.method} {url}")

    async def _run_sync() -> dict:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await sync_records_to_feishu_bitable(
                fresh_list,
                "cli_app",
                "sec",
                "bascnTenderApp01",
                "tblTYSP2BH2U031N",
                init_schema=False,
                expected_wedge="med_gov_tender",
                client=client,
            )

    res = asyncio.run(_run_sync())
    assert res["ok"] is True
    assert res["pruned_invalid_url_count"] == 2
    assert set(deleted_ids) == {"rec_old_gnews_01", "rec_old_homepage_02"}
    assert res["inserted_count"] == 1
    assert len(created_rows) == 1
    assert created_rows[0]["fields"]["原始出处链接"]["link"] == fresh_list[1].source_url


def test_ac_fd021_004_fifteen_check_strict_audit_positive_and_redirector_url_redteam(tmp_path: Path) -> None:
    """
    AC-FD021-004:
    - Positive strict audit passes all 15 checks (`score == 100`, `total_checks >= 15`, `gaps == []`);
    - Negative Red-Team Test A: injecting a `https://news.google.com/rss/articles/...` redirector URL into
      `beachhead_patrol.json` causes `audit --strict` to exit 1 with `[CHK_DIRECT_SOURCE_URLS]`;
    - Negative Red-Team Test B: injecting a bare portal homepage `https://www.dongtai.gov.cn/` into
      `beachhead_patrol.json` causes `audit --strict` to exit 1 with `[CHK_DIRECT_SOURCE_URLS]`.
    """
    pos_proc = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert pos_proc.returncode == 0, f"15-check strict audit failed: {pos_proc.stdout}\n{pos_proc.stderr}"
    pos_payload = json.loads(pos_proc.stdout)
    assert pos_payload["passed"] is True
    assert pos_payload["score"] == 100
    assert pos_payload["total_checks"] >= 15
    assert pos_payload["passed_checks"] == pos_payload["total_checks"]
    assert pos_payload["gaps"] == []
    assert any(c["code"] == "CHK_DIRECT_SOURCE_URLS" and c["passed"] is True for c in pos_payload["checks"])

    # Red-Team A: news.google.com redirector URL
    bad_gnews_dir = tmp_path / "bad_gnews_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", bad_gnews_dir)
    patrol_fp = bad_gnews_dir / "beachhead_patrol.json"
    p_data = json.loads(patrol_fp.read_text(encoding="utf-8"))
    p_data["wedges"]["med_gov_tender"]["records"][0]["source_url"] = (
        "https://news.google.com/rss/articles/CBMiLeakedRedirector?oc=5"
    )
    patrol_fp.write_text(json.dumps(p_data, ensure_ascii=False, indent=2), encoding="utf-8")

    neg_a = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict", "--static-dir", str(bad_gnews_dir)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert neg_a.returncode == 1
    neg_a_payload = json.loads(neg_a.stdout)
    assert neg_a_payload["passed"] is False
    assert any("CHK_DIRECT_SOURCE_URLS" in g for g in neg_a_payload["gaps"])

    # Red-Team B: bare root homepage URL
    bad_home_dir = tmp_path / "bad_home_static"
    shutil.copytree(REPO_ROOT / "frontend" / "data", bad_home_dir)
    patrol_fp2 = bad_home_dir / "beachhead_patrol.json"
    p_data2 = json.loads(patrol_fp2.read_text(encoding="utf-8"))
    p_data2["wedges"]["med_gov_tender"]["records"][0]["source_url"] = "https://www.dongtai.gov.cn/"
    patrol_fp2.write_text(json.dumps(p_data2, ensure_ascii=False, indent=2), encoding="utf-8")

    neg_b = subprocess.run(
        [sys.executable, "-B", "-m", "backend.cli", "audit", "--strict", "--static-dir", str(bad_home_dir)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert neg_b.returncode == 1
    neg_b_payload = json.loads(neg_b.stdout)
    assert neg_b_payload["passed"] is False
    assert any("CHK_DIRECT_SOURCE_URLS" in g for g in neg_b_payload["gaps"])


def test_ac_fd022_001_reject_spa_shell_and_geo_flaky_henan_zfcg_urls_in_hygiene_and_live_verifier() -> None:
    """
    AC-FD022-001:
    - `is_valid_direct_source_url` rejects `*.zfcg.henan.gov.cn` `/content?infoId=` empty SPA shell URLs;
    - `verify_live_source_url` rejects `HTTP 200` pages whose `<title>` contains `欢迎访问` or whose HTML body
      lacks real server-rendered tender content (`< 2` tender keywords).
    """
    assert (
        is_valid_direct_source_url(
            "https://puyang.zfcg.henan.gov.cn/puyang/content?infoId=2046211",
            wedge_id="med_gov_tender",
        )
        is False
    )

    welcome_shell_url = "https://portal.test-city.gov.cn/zfcg/detail/20261217.html"
    blank_spa_url = "https://portal.test-city.gov.cn/zfcg/detail/spa_only.html"
    real_ssr_url = "https://portal.test-city.gov.cn/zfcg/detail/real_notice.html"

    def handler(req: httpx.Request) -> httpx.Response:
        u = str(req.url)
        if u == welcome_shell_url:
            return httpx.Response(
                200,
                text="<html><head><title>您好，欢迎访问某市政府采购网！</title></head><body>"
                + ("<div>招标采购医疗医院项目</div>" * 40)
                + "</body></html>",
            )
        if u == blank_spa_url:
            return httpx.Response(
                200,
                text="<html><head><title>公告详情</title></head><body><div id='app'></div>"
                + ("<script>window.__CHUNK__=1;</script>" * 30)
                + "</body></html>",
            )
        return httpx.Response(
            200,
            text="<html><head><title>市人民医院医疗设备采购公开招标公告</title></head><body>"
            + ("<div>本项目采购预算120万元，欢迎合格供应商参与投标。</div>" * 30)
            + "</body></html>",
        )

    async def _run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            ok_welcome, _, _ = await verify_live_source_url(client, welcome_shell_url, wedge_id="med_gov_tender")
            assert ok_welcome is False

            ok_spa, _, _ = await verify_live_source_url(client, blank_spa_url, wedge_id="med_gov_tender")
            assert ok_spa is False

            ok_real, final_u, _ = await verify_live_source_url(client, real_ssr_url, wedge_id="med_gov_tender")
            assert ok_real is True and final_u == real_ssr_url

    asyncio.run(_run())


def test_ac_fd022_002_bitable_public_permission_payload_omits_invalid_comment_entity_and_passes_strict_audit() -> None:
    """
    AC-FD022-002:
    Verify `PRIVATE_BITABLE_PUBLIC_PERMISSION_V2` omits `comment_entity` (preventing Feishu OpenAPI `code=99992402`
    on `type=bitable`) while preserving `link_share_entity == "closed"`, `share_entity == "only_full_access"`,
    `copy_entity == "only_full_access"`, and `security_entity == "only_full_access"`.
    """
    from backend.omnichannel.feishu_access_guard import (
        PRIVATE_BITABLE_PUBLIC_PERMISSION_V1,
        PRIVATE_BITABLE_PUBLIC_PERMISSION_V2,
    )

    assert "comment_entity" not in PRIVATE_BITABLE_PUBLIC_PERMISSION_V2
    assert "comment_entity" not in PRIVATE_BITABLE_PUBLIC_PERMISSION_V1
    assert PRIVATE_BITABLE_PUBLIC_PERMISSION_V2["link_share_entity"] == "closed"
    assert PRIVATE_BITABLE_PUBLIC_PERMISSION_V2["share_entity"] == "only_full_access"
    assert PRIVATE_BITABLE_PUBLIC_PERMISSION_V2["copy_entity"] == "only_full_access"
    assert PRIVATE_BITABLE_PUBLIC_PERMISSION_V2["security_entity"] == "only_full_access"

