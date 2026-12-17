from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend.beachhead.service import (
    BeachheadSubscriptionService,
    FeishuOpenApiError,
    sanitize_feishu_bitable_identifiers,
    sync_records_to_feishu_bitable,
)
from backend.omnichannel.feishu_suite import FeishuLivingDocxPublisher

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_ac_fd018_001_sanitize_dirty_table_id_and_resolve_feishu_wiki_node_to_bitable_obj_token() -> None:
    """
    AC-FD018-001:
    - Automatically strips `&view=vew4bP93aU` and extracts clean `token` & `tbl...` from both bare tokens and full `/wiki/` URLs;
    - Automatically resolves Feishu Wiki `node_token` (`M7NMwOMl7in622kEtvAc5Uqvnnd`) via `wiki/v2/spaces/get_node`
      to real Bitable `obj_token` (`bascnRealBitableApp01`) when `bitable/v1` returns `NOTEXIST` (`code=91402`).
    """
    t1, tbl1, is_wiki1 = sanitize_feishu_bitable_identifiers(
        "M7NMwOMl7in622kEtvAc5Uqvnnd",
        "tblVhe2ENe7Lr8OX&view=vew4bP93aU",
    )
    assert t1 == "M7NMwOMl7in622kEtvAc5Uqvnnd"
    assert tbl1 == "tblVhe2ENe7Lr8OX"
    assert is_wiki1 is False

    t2, tbl2, is_wiki2 = sanitize_feishu_bitable_identifiers(
        "https://icnm4gzumxw6.feishu.cn/wiki/M7NMwOMl7in622kEtvAc5Uqvnnd?table=tblVhe2ENe7Lr8OX&view=vew4bP93aU",
        "",
    )
    assert t2 == "M7NMwOMl7in622kEtvAc5Uqvnnd"
    assert tbl2 == "tblVhe2ENe7Lr8OX"
    assert is_wiki2 is True

    patrol = await BeachheadSubscriptionService(static_dir=REPO_ROOT / "frontend" / "data").load_or_build_patrol(
        allow_network=False
    )
    sample_records = patrol.wedges["cross_border_ecom"].records[:3]

    called_urls: list[str] = []
    created_cols: list[str] = []
    inserted_rows: list[dict[str, Any]] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        called_urls.append(f"{request.method} {url}")
        body = json.loads(request.content.decode("utf-8")) if request.content else {}

        if "/auth/v3/tenant_access_token/internal" in url:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "t-wiki-tok"})

        # Simulate bare wiki token hitting bitable/v1 first -> Feishu returns HTTP 200 with code=91402 NOTEXIST
        if "/bitable/v1/apps/M7NMwOMl7in622kEtvAc5Uqvnnd/" in url:
            return httpx.Response(200, json={"code": 91402, "msg": "NOTEXIST"})

        # Wiki node lookup returns underlying real Bitable obj_token
        if "/wiki/v2/spaces/get_node" in url and "token=M7NMwOMl7in622kEtvAc5Uqvnnd" in url:
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "node": {
                            "node_token": "M7NMwOMl7in622kEtvAc5Uqvnnd",
                            "obj_token": "bascnRealBitableApp01",
                            "obj_type": "bitable",
                        }
                    },
                },
            )

        if "/bitable/v1/apps/bascnRealBitableApp01/tables/tblVhe2ENe7Lr8OX/fields" in url:
            if request.method == "GET":
                return httpx.Response(200, json={"code": 0, "data": {"items": []}})
            created_cols.append(body["field_name"])
            return httpx.Response(200, json={"code": 0, "data": {"field": body}})

        if "/bitable/v1/apps/bascnRealBitableApp01/tables/tblVhe2ENe7Lr8OX/records/batch_create" in url:
            inserted_rows.extend(body["records"])
            return httpx.Response(200, json={"code": 0, "data": {"records": body["records"]}})

        if "/bitable/v1/apps/bascnRealBitableApp01/tables/tblVhe2ENe7Lr8OX/records" in url:
            return httpx.Response(200, json={"code": 0, "data": {"items": []}})

        return httpx.Response(404, json={"code": 404, "msg": url})

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)) as client:
        res = await sync_records_to_feishu_bitable(
            sample_records,
            "cli_test",
            "sec_test",
            "M7NMwOMl7in622kEtvAc5Uqvnnd",
            "tblVhe2ENe7Lr8OX&view=vew4bP93aU",
            init_schema=True,
            include_cross_border_warroom=True,
            client=client,
        )

    assert res["ok"] is True
    assert res["resolved_app_token"] == "bascnRealBitableApp01"
    assert res["clean_table_id"] == "tblVhe2ENe7Lr8OX"
    assert res["schema"]["resolved_via_wiki"] is True
    assert len(created_cols) == 15
    assert res["inserted_count"] == 3
    assert len(inserted_rows) == 3
    assert not any("view=vew4bP93aU" in u for u in called_urls)


@pytest.mark.asyncio
async def test_ac_fd018_002_reject_feishu_http200_nonzero_business_code_with_actionable_diagnosis() -> None:
    """
    AC-FD018-002:
    - Never reports fake `ok: True` when Feishu returns `HTTP 200` with `{"code": 91403, "msg": "Forbidden"}` or `99991672`;
    - Raises `FeishuOpenApiError` containing exact error `code` and actionable Chinese guidance (`添加文档应用` / `wiki:wiki:readonly`).
    """
    patrol = await BeachheadSubscriptionService(static_dir=REPO_ROOT / "frontend" / "data").load_or_build_patrol(
        allow_network=False
    )
    sample_records = patrol.wedges["med_gov_tender"].records[:2]

    def forbidden_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/auth/v3/tenant_access_token/internal" in url:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "t-tok"})
        return httpx.Response(200, json={"code": 91403, "msg": "Forbidden: no permission on bitable"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(forbidden_handler)) as client:
        with pytest.raises(FeishuOpenApiError) as exc_info:
            await sync_records_to_feishu_bitable(
                sample_records,
                "cli_test",
                "sec_test",
                "bascnDirect01",
                "tblDirect01",
                client=client,
            )
    assert exc_info.value.code == 91403
    assert "添加文档应用" in str(exc_info.value)

    def missing_wiki_scope_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/auth/v3/tenant_access_token/internal" in url:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "t-tok"})
        if "/bitable/v1/" in url:
            return httpx.Response(200, json={"code": 91402, "msg": "NOTEXIST"})
        if "/wiki/v2/spaces/get_node" in url:
            return httpx.Response(400, json={"code": 99991672, "msg": "Access denied. Missing required scope: wiki:wiki:readonly"})
        return httpx.Response(404, json={"code": 404})

    async with httpx.AsyncClient(transport=httpx.MockTransport(missing_wiki_scope_handler)) as client:
        with pytest.raises(FeishuOpenApiError) as scope_exc:
            await sync_records_to_feishu_bitable(
                sample_records,
                "cli_test",
                "sec_test",
                "M7NMwOMl7in622kEtvAc5Uqvnnd",
                "tblVhe2ENe7Lr8OX",
                client=client,
            )
    assert scope_exc.value.code == 99991672
    assert "wiki:wiki:readonly" in str(scope_exc.value)


@pytest.mark.asyncio
async def test_ac_fd018_003_living_docx_permission_400_graceful_fallback_preserves_doc_and_content() -> None:
    """
    AC-FD018-003:
    - When `docx/v1/documents` creates the Docx (`QvlVdWsYwoiICBxSC0YcqSyDn2g`) but `drive/v2/permissions/.../public`
      returns `400 Bad Request` (new Feishu tenant external-link restriction), `create_living_docx` degrades gracefully
      with `permission_warning` instead of crashing, allowing `update_living_docx_in_place` to write blocks cleanly.
    """
    written_descendants = 0

    def docx_400_perm_handler(request: httpx.Request) -> httpx.Response:
        nonlocal written_descendants
        path = request.url.path
        if path.endswith("/auth/v3/tenant_access_token/internal"):
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "t-docx-tok"})
        if request.method == "POST" and path == "/open-apis/docx/v1/documents":
            return httpx.Response(
                200,
                json={"code": 0, "data": {"document": {"document_id": "QvlVdWsYwoiICBxSC0YcqSyDn2g"}}},
            )
        if request.method == "PATCH" and "/drive/v2/permissions/QvlVdWsYwoiICBxSC0YcqSyDn2g/public" in path:
            return httpx.Response(400, json={"code": 1063002, "msg": "external sharing disabled by tenant policy"})
        if request.method == "GET" and path.endswith("/children"):
            return httpx.Response(200, json={"code": 0, "data": {"items": []}})
        if request.method == "POST" and path.endswith("/documents/blocks/convert"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "first_level_block_ids": ["b1"],
                        "blocks": [{"block_id": "b1", "block_type": 2}],
                    },
                },
            )
        if request.method == "POST" and path.endswith("/descendant"):
            written_descendants += 1
            return httpx.Response(200, json={"code": 0, "data": {}})
        return httpx.Response(404, json={"error": path})

    async with httpx.AsyncClient(transport=httpx.MockTransport(docx_400_perm_handler)) as client:
        pub = FeishuLivingDocxPublisher("cli_01", "sec_01", client=client)
        created = await pub.create_living_docx("【实时热更新】跨境18维雷达")
        assert created["ok"] is True
        assert created["document_id"] == "QvlVdWsYwoiICBxSC0YcqSyDn2g"
        assert "permission_warning" in created
        upd = await pub.update_living_docx_in_place(created["document_id"], "# 最新情报\n- 样本 A")
        assert upd["ok"] is True
        assert written_descendants == 1
