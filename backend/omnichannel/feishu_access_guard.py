from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any
import httpx

from backend.beachhead.service import sanitize_feishu_bitable_identifiers
from backend.config import STATIC_DATA_DIR
from backend.models import FeishuSubscriberEntry, FeishuSubscriberLedger

BEIJING_TZ = timezone(timedelta(hours=8))

PRIVATE_BITABLE_PUBLIC_PERMISSION_V2: dict[str, Any] = {
    "external_access_entity": "open",
    "security_entity": "only_full_access",
    "comment_entity": "only_full_access",
    "share_entity": "only_full_access",
    "link_share_entity": "closed",
    "copy_entity": "only_full_access",
}

PRIVATE_BITABLE_PUBLIC_PERMISSION_V1: dict[str, Any] = {
    "external_access": True,
    "security_entity": "only_full_access",
    "comment_entity": "only_full_access",
    "share_entity": "only_full_access",
    "link_share_entity": "closed",
}


def _fmt_bj(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def _hash_member_key(wedge_id: str, member_id: str) -> str:
    return hashlib.sha256(f"{wedge_id}:{member_id.strip()}".encode("utf-8")).hexdigest()[:16]


def _hash_raw_token(val: str) -> str:
    return hashlib.sha256(val.strip().encode("utf-8")).hexdigest()[:16]


def _mask_identifier(val: str) -> str:
    s = (val or "").strip()
    if not s:
        return ""
    if "@" in s:
        local, dom = s.split("@", 1)
        head = local[:2] if len(local) > 2 else local[:1]
        return f"{head}***@{dom}"
    if len(s) <= 4:
        return f"{s[0]}***"
    return f"{s[:4]}***{s[-3:]}"


def _mask_display_name(name: str) -> str:
    s = (name or "").strip()
    if not s:
        return ""
    if len(s) == 1:
        return "*"
    if len(s) == 2:
        return f"{s[0]}*"
    return f"{s[0]}*{s[-1]}"


def parse_member_rule_list(raw: str) -> set[str]:
    if not raw or not raw.strip():
        return set()
    return {tok.strip() for tok in re.split(r"[,;\n\r]+", raw) if tok.strip()}


def _matches_rule_set(member_id: str, name: str, member_key_hash: str, rule_set: set[str]) -> bool:
    if not rule_set:
        return False
    candidates = {
        member_id.strip(),
        name.strip(),
        member_key_hash,
        _hash_raw_token(member_id),
    }
    if name.strip():
        candidates.add(_hash_raw_token(name))
    return any(c and c in rule_set for c in candidates)


class FeishuSubscriberAccessGuard:
    """
    FD-020 Anti-Leak Subscription Delivery Guard for Feishu Cloud Drive (`/base/`) Bitables:
    1. Locks public link sharing (`link_share_entity="closed"`), buyer re-sharing (`share_entity="only_full_access"`),
       copying/exporting (`copy_entity="only_full_access"`), and commenting (`comment_entity="only_full_access"`),
       making comment-section link leaks 100% useless ("暂无访问权限").
    2. Tracks read-only (`perm=="view"`) collaborators with a 7-day trial TTL and automatically revokes
       expired non-VIP or blacklisted collaborators via Feishu Drive Permissions API.
    """

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        *,
        static_dir: Path | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.app_id = app_id.strip()
        self.app_secret = app_secret.strip()
        self.static_dir = static_dir or STATIC_DATA_DIR
        self._external_client = client

    @property
    def ledger_path(self) -> Path:
        return self.static_dir / "feishu_subscribers.json"

    def load_ledger(self, trial_days: int = 7) -> FeishuSubscriberLedger:
        if self.ledger_path.exists():
            try:
                return FeishuSubscriberLedger.model_validate_json(self.ledger_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        now_ts = int(datetime.now(BEIJING_TZ).timestamp())
        return FeishuSubscriberLedger(updated_at=_fmt_bj(now_ts), trial_days_default=trial_days, subscribers=[])

    def save_ledger(self, ledger: FeishuSubscriberLedger, now_ts: int | None = None) -> Path:
        ts = now_ts if now_ts is not None else int(datetime.now(BEIJING_TZ).timestamp())
        ledger.updated_at = _fmt_bj(ts)
        self.static_dir.mkdir(parents=True, exist_ok=True)
        self.ledger_path.write_text(
            json.dumps(ledger.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return self.ledger_path

    async def _get_token(self, http_client: httpx.AsyncClient) -> str:
        resp = await http_client.post(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": self.app_id, "app_secret": self.app_secret},
        )
        resp.raise_for_status()
        data = resp.json()
        tok = str(data.get("tenant_access_token") or "").strip()
        if not tok:
            raise RuntimeError(f"获取飞书 tenant_access_token 失败: {data}")
        return tok

    async def lock_bitable_public_link(self, raw_app_token: str) -> dict[str, Any]:
        """
        Forces `link_share_entity="closed"` + `share_entity="only_full_access"` + `copy_entity="only_full_access"`
        on a Cloud Drive (`/base/`) Bitable so any leaked link in public comments is 100% blocked by Feishu.
        """
        clean_token, _, _ = sanitize_feishu_bitable_identifiers(raw_app_token, "")
        owns_client = self._external_client is None
        http_client = self._external_client or httpx.AsyncClient(timeout=12.0)
        try:
            token = await self._get_token(http_client)
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}

            v2_resp = await http_client.patch(
                f"https://open.feishu.cn/open-apis/drive/v2/permissions/{clean_token}/public",
                headers=headers,
                params={"type": "bitable"},
                json=PRIVATE_BITABLE_PUBLIC_PERMISSION_V2,
            )
            v2_json: dict[str, Any] = {}
            try:
                v2_json = v2_resp.json()
            except Exception:
                v2_json = {}

            if v2_resp.status_code < 400 and int(v2_json.get("code", 0) or 0) == 0:
                return {
                    "ok": True,
                    "api_version": "v2",
                    "app_token": clean_token,
                    "policy": PRIVATE_BITABLE_PUBLIC_PERMISSION_V2,
                }

            v1_resp = await http_client.patch(
                f"https://open.feishu.cn/open-apis/drive/v1/permissions/{clean_token}/public",
                headers=headers,
                params={"type": "bitable"},
                json=PRIVATE_BITABLE_PUBLIC_PERMISSION_V1,
            )
            v1_json: dict[str, Any] = {}
            try:
                v1_json = v1_resp.json()
            except Exception:
                v1_json = {}

            if v1_resp.status_code < 400 and int(v1_json.get("code", 0) or 0) == 0:
                return {
                    "ok": True,
                    "api_version": "v1",
                    "app_token": clean_token,
                    "policy": PRIVATE_BITABLE_PUBLIC_PERMISSION_V1,
                }

            return {
                "ok": False,
                "app_token": clean_token,
                "warning": (
                    f"自动锁死公开链接返回非零状态 (v2={v2_resp.status_code}:{v2_resp.text[:140]}; "
                    f"v1={v1_resp.status_code}:{v1_resp.text[:140]})。请确认表格已移至飞书『云盘(/base/)』而非知识库，"
                    "且应用已开通 docs:permission.setting 权限（或在飞书表格右上角『分享』手动将链接分享设为『未开启』）。"
                ),
            }
        finally:
            if owns_client:
                await http_client.aclose()

    async def enforce_table_collaborator_ttl(
        self,
        wedge_id: str,
        raw_app_token: str,
        *,
        trial_days: int = 7,
        annual_vip_raw: str = "",
        revoked_blacklist_raw: str = "",
        lock_public_link: bool = True,
        now_epoch: int | None = None,
    ) -> dict[str, Any]:
        """
        Scans Bitable collaborators, protects admins/annual VIPs, tracks 7-day trial countdowns,
        and automatically revokes expired or blacklisted read-only viewers.
        """
        clean_token, _, _ = sanitize_feishu_bitable_identifiers(raw_app_token, "")
        now_ts = now_epoch if now_epoch is not None else int(datetime.now(BEIJING_TZ).timestamp())
        annual_set = parse_member_rule_list(annual_vip_raw)
        blacklist_set = parse_member_rule_list(revoked_blacklist_raw)

        owns_client = self._external_client is None
        http_client = self._external_client or httpx.AsyncClient(timeout=12.0)
        try:
            lock_result: dict[str, Any] = {}
            if lock_public_link:
                lock_result = await self.lock_bitable_public_link(clean_token)

            token = await self._get_token(http_client)
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}

            list_resp = await http_client.get(
                f"https://open.feishu.cn/open-apis/drive/v1/permissions/{clean_token}/members",
                headers=headers,
                params={"type": "bitable"},
            )
            list_json: dict[str, Any] = {}
            try:
                list_json = list_resp.json()
            except Exception:
                list_json = {}

            if list_resp.status_code >= 400 or int(list_json.get("code", 0) or 0) != 0:
                return {
                    "ok": False,
                    "wedge_id": wedge_id,
                    "app_token": clean_token,
                    "public_link_lock": lock_result,
                    "warning": (
                        f"读取协作者列表未成功 (HTTP {list_resp.status_code}, body={list_resp.text[:160]})。"
                        "请确保表格位于飞书『云盘(/base/)』并在飞书开放平台开通 docs:permission.member（获取/移除云文档协作者）权限。"
                    ),
                }

            members = ((list_json.get("data") or {}).get("items") or [])
            ledger = self.load_ledger(trial_days=trial_days)
            by_hash: dict[str, FeishuSubscriberEntry] = {e.member_key_hash: e for e in ledger.subscribers}

            protected_count = 0
            active_trials = 0
            active_annual_vips = 0
            newly_registered: list[str] = []
            revoked_expired: list[dict[str, str]] = []
            revoked_blacklisted: list[dict[str, str]] = []

            for m in members:
                if not isinstance(m, dict):
                    continue
                m_id = str(m.get("member_id") or "").strip()
                m_type = str(m.get("member_type") or "openid").strip()
                perm = str(m.get("perm") or "").strip()
                name = str(m.get("name") or "").strip()
                if not m_id:
                    continue

                # Never revoke owners, editors, internal apps, or space admins
                if perm in {"full_access", "edit"} or m_type in {"app", "wikispaceid"}:
                    protected_count += 1
                    continue

                key_hash = _hash_member_key(wedge_id, m_id)
                masked_id = _mask_identifier(m_id)
                masked_nm = _mask_display_name(name)
                existing = by_hash.get(key_hash)

                # 1. Immediate blacklist revocation (refunds / detected link leakers)
                if _matches_rule_set(m_id, name, key_hash, blacklist_set):
                    del_resp = await http_client.delete(
                        f"https://open.feishu.cn/open-apis/drive/v1/permissions/{clean_token}/members/{m_id}",
                        headers=headers,
                        params={"type": "bitable", "member_type": m_type},
                    )
                    if del_resp.status_code < 400:
                        entry = existing or FeishuSubscriberEntry(
                            member_key_hash=key_hash,
                            wedge_id=wedge_id,
                            member_type=m_type,
                            masked_member_id=masked_id,
                            masked_name=masked_nm,
                            plan="trial_7d",
                            status="blacklist_revoked",
                            first_seen_at=_fmt_bj(now_ts),
                            first_seen_epoch=now_ts,
                            expires_at=_fmt_bj(now_ts),
                            expires_epoch=now_ts,
                        )
                        entry.status = "blacklist_revoked"
                        entry.revoked_at = _fmt_bj(now_ts)
                        by_hash[key_hash] = entry
                        revoked_blacklisted.append(
                            {"wedge_id": wedge_id, "masked_member_id": masked_id, "masked_name": masked_nm}
                        )
                    continue

                # 2. Annual VIP protection (365-day exemption)
                is_annual = _matches_rule_set(m_id, name, key_hash, annual_set) or (
                    existing is not None and existing.plan == "annual_vip"
                )
                if is_annual:
                    exp_ts = now_ts + 365 * 86400
                    entry = existing or FeishuSubscriberEntry(
                        member_key_hash=key_hash,
                        wedge_id=wedge_id,
                        member_type=m_type,
                        masked_member_id=masked_id,
                        masked_name=masked_nm,
                        plan="annual_vip",
                        status="active",
                        first_seen_at=_fmt_bj(now_ts),
                        first_seen_epoch=now_ts,
                        expires_at=_fmt_bj(exp_ts),
                        expires_epoch=exp_ts,
                    )
                    entry.plan = "annual_vip"
                    entry.status = "active"
                    if entry.expires_epoch < now_ts + 30 * 86400:
                        entry.expires_epoch = exp_ts
                        entry.expires_at = _fmt_bj(exp_ts)
                    by_hash[key_hash] = entry
                    active_annual_vips += 1
                    continue

                # 3. 7-Day Trial Collaborator Registration & Expiration Check
                if existing is None or existing.status in {"expired_revoked", "blacklist_revoked"}:
                    # Newly approved viewer (or re-approved for a fresh trial)
                    exp_ts = now_ts + trial_days * 86400
                    entry = FeishuSubscriberEntry(
                        member_key_hash=key_hash,
                        wedge_id=wedge_id,
                        member_type=m_type,
                        masked_member_id=masked_id,
                        masked_name=masked_nm,
                        plan="trial_7d",
                        status="active",
                        first_seen_at=_fmt_bj(now_ts),
                        first_seen_epoch=now_ts,
                        expires_at=_fmt_bj(exp_ts),
                        expires_epoch=exp_ts,
                    )
                    by_hash[key_hash] = entry
                    newly_registered.append(masked_nm or masked_id)
                    active_trials += 1
                    continue

                if now_ts >= existing.expires_epoch:
                    del_resp = await http_client.delete(
                        f"https://open.feishu.cn/open-apis/drive/v1/permissions/{clean_token}/members/{m_id}",
                        headers=headers,
                        params={"type": "bitable", "member_type": m_type},
                    )
                    del_json: dict[str, Any] = {}
                    try:
                        del_json = del_resp.json()
                    except Exception:
                        del_json = {}
                    if del_resp.status_code < 400 and int(del_json.get("code", 0) or 0) == 0:
                        existing.status = "expired_revoked"
                        existing.revoked_at = _fmt_bj(now_ts)
                        by_hash[key_hash] = existing
                        revoked_expired.append(
                            {
                                "wedge_id": wedge_id,
                                "masked_member_id": masked_id,
                                "masked_name": masked_nm,
                                "expired_at": existing.expires_at,
                            }
                        )
                else:
                    active_trials += 1

            ledger.subscribers = sorted(by_hash.values(), key=lambda x: x.first_seen_epoch, reverse=True)
            self.save_ledger(ledger, now_ts=now_ts)

            return {
                "ok": True,
                "wedge_id": wedge_id,
                "app_token": clean_token,
                "public_link_lock": lock_result,
                "protected_admins": protected_count,
                "active_trials": active_trials,
                "active_annual_vips": active_annual_vips,
                "newly_registered_trials": newly_registered,
                "revoked_expired": revoked_expired,
                "revoked_blacklisted": revoked_blacklisted,
                "ledger_path": str(self.ledger_path),
            }
        finally:
            if owns_client:
                await http_client.aclose()
