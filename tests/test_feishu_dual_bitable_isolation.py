from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend.beachhead.service import (
    BeachheadSubscriptionService,
    resolve_wedge_bitable_targets,
    sync_records_to_feishu_bitable,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_ac_fd019_001_dual_bitable_routing_7col_tender_vs_15col_ecom_and_fallback() -> None:
    """
    AC-FD019-001:
    1) Keeping existing `FEISHU_BITABLE_APP_TOKEN/TABLE_ID` untouched and adding `FEISHU_MED_BITABLE_APP_TOKEN/TABLE_ID`
       (or pasting a full `/wiki/...?table=tbl...` URL into `FEISHU_MED_BITABLE_APP_TOKEN`) routes:
       - `cross_border_ecom` -> existing `(M7NMwOMl7in622kEtvAc5Uqvnnd, tblVhe2ENe7Lr8OX)`
       - `med_gov_tender` -> dedicated new Tender Bitable `(NewMedAppToken, tblMedTender01)`
    2) Also supports second sheet tab inside same Bitable (setting only `FEISHU_MED_BITABLE_TABLE_ID`) and single-table fallback.
    """
    # Scenario A: Separate standalone/wiki Bitable for 1A Tender, existing Bitable kept for 1B Ecom
    targets_a = resolve_wedge_bitable_targets(
        {
            "FEISHU_BITABLE_APP_TOKEN": "M7NMwOMl7in622kEtvAc5Uqvnnd",
            "FEISHU_BITABLE_TABLE_ID": "tblVhe2ENe7Lr8OX",
            "FEISHU_MED_BITABLE_APP_TOKEN": "NewMedAppToken01",
            "FEISHU_MED_BITABLE_TABLE_ID": "tblMedTender01&view=vewAbc",
        }
    )
    assert targets_a["cross_border_ecom"] == ("M7NMwOMl7in622kEtvAc5Uqvnnd", "tblVhe2ENe7Lr8OX")
    assert targets_a["med_gov_tender"] == ("NewMedAppToken01", "tblMedTender01")

    # Scenario B: Pasting full Feishu URL directly into FEISHU_MED_BITABLE_APP_TOKEN without setting TABLE_ID
    targets_b = resolve_wedge_bitable_targets(
        {
            "FEISHU_BITABLE_APP_TOKEN": "M7NMwOMl7in622kEtvAc5Uqvnnd",
            "FEISHU_BITABLE_TABLE_ID": "tblVhe2ENe7Lr8OX",
            "FEISHU_MED_BITABLE_APP_TOKEN": "https://icnm4gzumxw6.feishu.cn/base/bascnTender99?table=tblTenderSheet99&view=vew01",
        }
    )
    assert targets_b["med_gov_tender"] == ("bascnTender99", "tblTenderSheet99")
    assert targets_b["cross_border_ecom"] == ("M7NMwOMl7in622kEtvAc5Uqvnnd", "tblVhe2ENe7Lr8OX")

    # Scenario C: Second table tab inside same Bitable (only FEISHU_MED_BITABLE_TABLE_ID set)
    targets_c = resolve_wedge_bitable_targets(
        {
            "FEISHU_BITABLE_APP_TOKEN": "M7NMwOMl7in622kEtvAc5Uqvnnd",
            "FEISHU_BITABLE_TABLE_ID": "tblVhe2ENe7Lr8OX",
            "FEISHU_MED_BITABLE_TABLE_ID": "tblSecondSheet02",
        }
    )
    assert targets_c["med_gov_tender"] == ("M7NMwOMl7in622kEtvAc5Uqvnnd", "tblSecondSheet02")
    assert targets_c["cross_border_ecom"] == ("M7NMwOMl7in622kEtvAc5Uqvnnd", "tblVhe2ENe7Lr8OX")


@pytest.mark.asyncio
async def test_ac_fd019_002_auto_prune_foreign_tender_rows_from_ecom_bitable_after_split() -> None:
    """
    AC-FD019-002:
    - After configuring a dedicated Tender Bitable (`bascnMedNew`, `tblMedNew`), syncing:
      1) Initializes **7 columns** (not 15) on `bascnMedNew/tblMedNew` and writes all `med_gov_tender` rows;
      2) Initializes **15 columns** on `M7NMwOMl7in622kEtvAc5Uqvnnd/tblVhe2ENe7Lr8OX`, automatically calls
         `records/batch_delete` to remove previously mixed-in `med_gov_tender` rows (`rec_old_med_1`, `rec_old_med_2`)
         while preserving existing `cross_border_ecom` rows (`rec_ecom_keep_1`) and user's manual blank-key notes (`rec_user_note`)!
    """
    patrol = await BeachheadSubscriptionService(static_dir=REPO_ROOT / "frontend" / "data").load_or_build_patrol(
        allow_network=False
    )
    med_recs = patrol.wedges["med_gov_tender"].records[:2]
    ecom_recs = patrol.wedges["cross_border_ecom"].records[:3]

    med_created_cols: list[str] = []
    ecom_created_cols: list[str] = []
    med_inserted: list[dict[str, Any]] = []
    ecom_inserted: list[dict[str, Any]] = []
    ecom_deleted_ids: list[str] = []

    def dual_table_mock_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        body = json.loads(request.content.decode("utf-8")) if request.content else {}

        if "/auth/v3/tenant_access_token/internal" in url:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "t-dual-tok"})

        # Table 1: Dedicated 1A Tender Bitable (bascnMedNew / tblMedNew)
        if "/apps/bascnMedNew/tables/tblMedNew/fields" in url:
            if request.method == "GET":
                return httpx.Response(200, json={"code": 0, "data": {"items": []}})
            med_created_cols.append(body["field_name"])
            return httpx.Response(200, json={"code": 0, "data": {"field": body}})
        if "/apps/bascnMedNew/tables/tblMedNew/records/batch_create" in url:
            med_inserted.extend(body["records"])
            return httpx.Response(200, json={"code": 0, "data": {"records": body["records"]}})
        if "/apps/bascnMedNew/tables/tblMedNew/records" in url:
            return httpx.Response(200, json={"code": 0, "data": {"items": []}})

        # Table 2: Existing 1B Cross-Border Bitable (M7NMwOMl7in622kEtvAc5Uqvnnd / tblVhe2ENe7Lr8OX)
        # Pre-populated with: 2 old mixed-in tender rows, 1 existing ecom row, and 1 manual user note without 去重主键
        if "/apps/M7NMwOMl7in622kEtvAc5Uqvnnd/tables/tblVhe2ENe7Lr8OX/fields" in url:
            if request.method == "GET":
                return httpx.Response(200, json={"code": 0, "data": {"items": []}})
            ecom_created_cols.append(body["field_name"])
            return httpx.Response(200, json={"code": 0, "data": {"field": body}})
        if "/apps/M7NMwOMl7in622kEtvAc5Uqvnnd/tables/tblVhe2ENe7Lr8OX/records/batch_delete" in url:
            ecom_deleted_ids.extend(body["records"])
            return httpx.Response(200, json={"code": 0, "data": {"records": []}})
        if "/apps/M7NMwOMl7in622kEtvAc5Uqvnnd/tables/tblVhe2ENe7Lr8OX/records/batch_create" in url:
            ecom_inserted.extend(body["records"])
            return httpx.Response(200, json={"code": 0, "data": {"records": body["records"]}})
        if "/apps/M7NMwOMl7in622kEtvAc5Uqvnnd/tables/tblVhe2ENe7Lr8OX/records" in url:
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "items": [
                            {
                                "record_id": "rec_old_med_1",
                                "fields": {
                                    "异动标题": f"[{med_recs[0].signal_tag}] {med_recs[0].title}",
                                    "去重主键": med_recs[0].record_key,
                                },
                            },
                            {
                                "record_id": "rec_old_med_historical",
                                "fields": {
                                    "异动标题": "[📢 公开招标正式挂网] 历史旧批次某医院医疗设备公开招标",
                                    "去重主键": "deadbeef123456",
                                },
                            },
                            {
                                "record_id": "rec_ecom_keep_1",
                                "fields": {
                                    "异动标题": f"[{ecom_recs[0].signal_tag}] {ecom_recs[0].title}",
                                    "去重主键": ecom_recs[0].record_key,
                                },
                            },
                            {
                                "record_id": "rec_user_manual_note",
                                "fields": {
                                    "异动标题": "[📢 公开招标] 我自己手写的测试备注行（无去重主键，绝不可误删）",
                                    "去重主键": "",
                                },
                            },
                        ]
                    },
                },
            )
        return httpx.Response(404, json={"code": 404, "msg": url})

    async with httpx.AsyncClient(transport=httpx.MockTransport(dual_table_mock_handler)) as client:
        med_res = await sync_records_to_feishu_bitable(
            med_recs,
            "cli_01",
            "sec_01",
            "bascnMedNew",
            "tblMedNew",
            init_schema=True,
            include_cross_border_warroom=False,
            prune_foreign_keys={r.record_key for r in ecom_recs},
            expected_wedge="med_gov_tender",
            client=client,
        )
        ecom_res = await sync_records_to_feishu_bitable(
            ecom_recs,
            "cli_01",
            "sec_01",
            "M7NMwOMl7in622kEtvAc5Uqvnnd",
            "tblVhe2ENe7Lr8OX",
            init_schema=True,
            include_cross_border_warroom=True,
            prune_foreign_keys={r.record_key for r in med_recs},
            expected_wedge="cross_border_ecom",
            client=client,
        )

    assert med_res["ok"] is True
    assert len(med_created_cols) == 7
    assert med_res["inserted_count"] == 2

    assert ecom_res["ok"] is True
    assert len(ecom_created_cols) == 15
    assert ecom_res["pruned_foreign_count"] == 2
    assert ecom_deleted_ids == ["rec_old_med_1", "rec_old_med_historical"]
    # ecom_recs[0] already existed (`rec_ecom_keep_1`), so only ecom_recs[1:] (2 rows) are newly inserted!
    assert ecom_res["inserted_count"] == 2
    assert ecom_res["skipped_duplicates"] == 1
