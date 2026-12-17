from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse
import uuid
import httpx

from backend.config import STATIC_DATA_DIR
from backend.models import (
    BeachheadSourceRegistry,
    FeishuOmnichannelPack,
    MonetizationTrack,
    OpportunityFeedbackEntry,
)

BEIJING_TZ = timezone(timedelta(hours=8))
BEACHHEAD_FINGERPRINT = "opp_0f180db43a15"

TRIAL_ANTI_COPY_PERMISSION_POLICY: dict[str, Any] = {
    "external_access_entity": "open",
    "security_entity": "anyone_can_view",
    "comment_entity": "only_full_access",
    "share_entity": "anyone",
    "link_share_entity": "anyone_readable",
    "copy_entity": "only_full_access",
}

VIP_ANNUAL_PERMISSION_POLICY: dict[str, Any] = {
    "external_access_entity": "open",
    "security_entity": "anyone_can_view",
    "comment_entity": "anyone_can_view",
    "share_entity": "anyone",
    "link_share_entity": "anyone_readable",
    "copy_entity": "anyone_can_view",
}


def _now_bj_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def load_or_init_source_registry(static_dir: Path | None = None) -> BeachheadSourceRegistry:
    target_dir = static_dir or STATIC_DATA_DIR
    reg_path = target_dir / "beachhead_sources.json"
    if reg_path.exists():
        try:
            return BeachheadSourceRegistry.model_validate_json(reg_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    default_reg = BeachheadSourceRegistry(
        updated_at=_now_bj_str(),
        custom_cross_border_domains=[],
        custom_med_tender_keywords=[],
        muted_skus_or_terms=[],
        living_docx_ids={},
        living_docx_urls={
            "med_gov_tender": "https://my-ai-test.github.io/AI-opportunity/data/deliveries/exec_bh_med_gov__feishu_vip_sample_med_gov_tender.html",
            "cross_border_ecom": "https://my-ai-test.github.io/AI-opportunity/data/deliveries/exec_bh_cross_bo_feishu_vip_sample_cross_border_ecom.html",
        },
        recent_interactions=[],
    )
    save_source_registry(default_reg, static_dir=target_dir)
    return default_reg


def save_source_registry(registry: BeachheadSourceRegistry, *, static_dir: Path | None = None) -> Path:
    target_dir = static_dir or STATIC_DATA_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    registry.updated_at = _now_bj_str()
    reg_path = target_dir / "beachhead_sources.json"
    reg_path.write_text(json.dumps(registry.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    return reg_path


def _append_feedback_snapshot(
    static_dir: Path,
    *,
    feedback_type: str,
    content: str,
    action_item: str,
    customer_source: str = "飞书交互卡片/群机器人实时回传",
    db: Any = None,
) -> OpportunityFeedbackEntry:
    entry = OpportunityFeedbackEntry(
        feedback_id=f"fbk_{uuid.uuid4().hex[:10]}",
        fingerprint=BEACHHEAD_FINGERPRINT,
        opportunity_title="飞书/Notion 行业自动化监控系统订阅（高续费双黄金抢滩专线 · CVI 90）",
        track=MonetizationTrack.MICRO_SAAS,
        customer_source=customer_source,
        feedback_type=feedback_type,  # type: ignore[arg-type]
        content=content[:980],
        action_item=action_item[:480],
        status="applied",
        created_at=_now_bj_str(),
        resolved_at=_now_bj_str(),
    )
    if db is not None and hasattr(db, "save_feedback"):
        try:
            db.save_feedback(entry)
        except Exception:
            pass

    fbk_path = static_dir / "feedbacks.json"
    existing: list[dict[str, Any]] = []
    if fbk_path.exists():
        try:
            raw = json.loads(fbk_path.read_text(encoding="utf-8"))
            existing = raw.get("feedbacks", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        except Exception:
            existing = []
    merged = [entry.model_dump(), *existing][:100]
    static_dir.mkdir(parents=True, exist_ok=True)
    fbk_path.write_text(json.dumps({"feedbacks": merged}, ensure_ascii=False, indent=2), encoding="utf-8")
    return entry


class FeishuLivingDocxPublisher:
    """
    Programmatically creates and updates a permanent-URL Feishu Online Document (`docx/v1`)
    in place (`batch_delete` + `blocks/convert` + `descendant`) with `drive/v2` anti-copy lock.
    """

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.app_id = app_id.strip()
        self.app_secret = app_secret.strip()
        self._external_client = client

    async def _get_token(self, http_client: httpx.AsyncClient) -> str:
        resp = await http_client.post(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": self.app_id, "app_secret": self.app_secret},
        )
        resp.raise_for_status()
        token = str(resp.json().get("tenant_access_token") or "").strip()
        if not token:
            raise RuntimeError(f"获取飞书 tenant_access_token 失败: {resp.text}")
        return token

    async def create_living_docx(
        self,
        title: str,
        *,
        folder_token: str = "",
        trial_anti_copy: bool = True,
    ) -> dict[str, Any]:
        owns_client = self._external_client is None
        http_client = self._external_client or httpx.AsyncClient(timeout=12.0)
        try:
            token = await self._get_token(http_client)
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}
            body: dict[str, Any] = {"title": title}
            if folder_token.strip():
                body["folder_token"] = folder_token.strip()

            create_resp = await http_client.post(
                "https://open.feishu.cn/open-apis/docx/v1/documents",
                headers=headers,
                json=body,
            )
            create_resp.raise_for_status()
            doc_obj = ((create_resp.json().get("data") or {}).get("document") or {})
            doc_id = str(doc_obj.get("document_id") or "").strip()
            if not doc_id:
                raise RuntimeError(f"创建飞书在线文档未返回 document_id: {create_resp.text}")

            perm_policy = TRIAL_ANTI_COPY_PERMISSION_POLICY if trial_anti_copy else VIP_ANNUAL_PERMISSION_POLICY
            perm_warning = ""
            perm_resp = await http_client.patch(
                f"https://open.feishu.cn/open-apis/drive/v2/permissions/{doc_id}/public",
                headers=headers,
                params={"type": "docx"},
                json=perm_policy,
            )
            perm_json: dict[str, Any] = {}
            try:
                perm_json = perm_resp.json()
            except Exception:
                perm_json = {}

            if perm_resp.status_code >= 400 or int(perm_json.get("code", 0) or 0) != 0:
                perm_warning = (
                    f"外部公开防复制链接权限未自动开启 (HTTP {perm_resp.status_code}, "
                    f"body={perm_resp.text[:180]})；文档已正常创建，可在飞书内手动点右上角『分享』开启互联网链接可读"
                )

            doc_url = f"https://feishu.cn/docx/{doc_id}"
            result: dict[str, Any] = {
                "ok": True,
                "document_id": doc_id,
                "url": doc_url,
                "trial_anti_copy": trial_anti_copy,
                "permission_policy": perm_policy,
            }
            if perm_warning:
                result["permission_warning"] = perm_warning
            return result
        finally:
            if owns_client:
                await http_client.aclose()

    async def update_living_docx_in_place(
        self,
        document_id: str,
        markdown_content: str,
    ) -> dict[str, Any]:
        """
        Atomically replaces all child blocks under `document_id` so the permanent Feishu Docx URL
        always displays the freshest patrol snapshot without ever accumulating stale blocks.
        """
        doc_id = document_id.strip()
        owns_client = self._external_client is None
        http_client = self._external_client or httpx.AsyncClient(timeout=15.0)
        try:
            token = await self._get_token(http_client)
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}
            children_url = f"https://open.feishu.cn/open-apis/docx/v1/documents/{doc_id}/blocks/{doc_id}/children"

            list_resp = await http_client.get(children_url, headers=headers, params={"page_size": 500})
            list_resp.raise_for_status()
            existing_items = ((list_resp.json().get("data") or {}).get("items") or [])
            # Filter out the root page block itself if returned
            existing_children = [b for b in existing_items if isinstance(b, dict) and b.get("block_id") != doc_id]
            deleted_count = len(existing_children)

            if deleted_count > 0:
                del_resp = await http_client.request(
                    "DELETE",
                    f"{children_url}/batch_delete",
                    headers=headers,
                    json={"start_index": 0, "end_index": deleted_count},
                )
                del_resp.raise_for_status()

            conv_resp = await http_client.post(
                "https://open.feishu.cn/open-apis/docx/v1/documents/blocks/convert",
                headers=headers,
                json={"content_type": "markdown", "content": markdown_content},
            )
            conv_resp.raise_for_status()
            conv_data = conv_resp.json().get("data") or {}
            first_ids = conv_data.get("first_level_block_ids") or []
            blocks = conv_data.get("blocks") or []

            inserted_count = 0
            if first_ids and blocks:
                desc_resp = await http_client.post(
                    f"https://open.feishu.cn/open-apis/docx/v1/documents/{doc_id}/blocks/{doc_id}/descendant",
                    headers=headers,
                    json={
                        "children_id": first_ids,
                        "index": 0,
                        "descendants": blocks,
                    },
                )
                desc_resp.raise_for_status()
                inserted_count = len(blocks)
            else:
                # Fallback simple paragraph blocks if convert returned minimal payload
                lines = [ln.strip() for ln in markdown_content.splitlines() if ln.strip()][:25]
                fallback_children = [
                    {
                        "block_type": 2,
                        "text": {"elements": [{"text_run": {"content": ln[:400]}}]},
                    }
                    for ln in lines
                ]
                ins_resp = await http_client.post(
                    children_url,
                    headers=headers,
                    json={"children": fallback_children, "index": 0},
                )
                ins_resp.raise_for_status()
                inserted_count = len(fallback_children)

            return {
                "ok": True,
                "document_id": doc_id,
                "url": f"https://feishu.cn/docx/{doc_id}",
                "deleted_old_blocks": deleted_count,
                "inserted_blocks": inserted_count,
                "updated_at": _now_bj_str(),
            }
        finally:
            if owns_client:
                await http_client.aclose()


def verify_feishu_signature(
    timestamp: str,
    nonce: str,
    encrypt_key: str,
    raw_body: str,
    signature_header: str,
) -> bool:
    if not encrypt_key:
        return True
    computed = hashlib.sha256(f"{timestamp}{nonce}{encrypt_key}{raw_body}".encode("utf-8")).hexdigest()
    return computed == (signature_header or "").strip()


def process_feishu_interactive_event(
    payload: dict[str, Any],
    *,
    static_dir: Path | None = None,
    db: Any = None,
    verification_token: str = "",
) -> dict[str, Any]:
    """
    Unified two-way Feishu event & card callback handler shared by:
    - FastAPI `POST /api/omnichannel/feishu/callback`
    - Mode A Cloudflare Worker -> GitHub Actions `backend.cli omnichannel feishu-event`
    - Mode B `lark-oapi` `WSClient` long-connection handler
    """
    target_dir = static_dir or STATIC_DATA_DIR

    # 1. Feishu URL Verification handshake
    if payload.get("type") == "url_verification" or "challenge" in payload:
        tok = str(payload.get("token") or "")
        if verification_token and tok and tok != verification_token:
            raise ValueError("飞书 Verification Token 不匹配")
        return {"challenge": str(payload.get("challenge") or "")}

    # Check optional v2 header token
    header_tok = str((payload.get("header") or {}).get("token") or payload.get("token") or "")
    if verification_token and header_tok and header_tok != verification_token:
        raise ValueError("飞书回调 Header Verification Token 不匹配")

    registry = load_or_init_source_registry(target_dir)
    event_type = str((payload.get("header") or {}).get("event_type") or payload.get("event_type") or "")
    event_obj = payload.get("event") if isinstance(payload.get("event"), dict) else payload

    action_val: dict[str, Any] = {}
    if isinstance(event_obj.get("action"), dict):
        raw_v = event_obj["action"].get("value")
        if isinstance(raw_v, dict):
            action_val = dict(raw_v)
        elif isinstance(raw_v, str) and raw_v.strip().startswith("{"):
            try:
                action_val = json.loads(raw_v)
            except Exception:
                action_val = {"cmd": raw_v}
        # Merge form_value if submitted from an interactive input form inside a Feishu card
        form_v = event_obj["action"].get("form_value")
        if isinstance(form_v, dict):
            action_val.update(form_v)
    elif "cmd" in payload or "action_name" in payload:
        action_val = {
            "cmd": payload.get("cmd") or payload.get("action_name"),
            "target": payload.get("target") or "",
            "wedge_id": payload.get("wedge_id") or "cross_border_ecom",
            "record_key": payload.get("record_key") or "",
        }

    # 2. Parse IM Bot `@mention` text commands (`im.message.receive_v1`)
    if not action_val and (event_type == "im.message.receive_v1" or "message" in event_obj):
        msg = event_obj.get("message") or {}
        raw_content = str(msg.get("content") or "")
        txt = raw_content
        if raw_content.strip().startswith("{"):
            try:
                txt = str(json.loads(raw_content).get("text") or "")
            except Exception:
                txt = raw_content
        clean_txt = re.sub(r"@_user_\d+", "", txt).strip()
        m_add = re.match(r"^(?:加源|添加|监控|add)\s+(.+)$", clean_txt, re.IGNORECASE)
        m_mute = re.match(r"^(?:屏蔽|忽略|过滤|mute)\s+(.+)$", clean_txt, re.IGNORECASE)
        if m_add:
            arg = m_add.group(1).strip()
            wedge_guess = "cross_border_ecom" if ("." in arg and "gov.cn" not in arg) else "med_gov_tender"
            action_val = {"cmd": "add_source", "target": arg, "wedge_id": wedge_guess}
        elif m_mute:
            action_val = {"cmd": "mute_item", "target": m_mute.group(1).strip(), "wedge_id": "cross_border_ecom"}
        else:
            action_val = {"cmd": "status_check", "target": clean_txt}

    cmd = str(action_val.get("cmd") or "status_check").strip().lower()
    target = str(action_val.get("target") or action_val.get("new_source") or "").strip()
    wedge_id = str(action_val.get("wedge_id") or "cross_border_ecom").strip()

    toast_type = "info"
    toast_msg = "📡 飞书双向交互通道在线（支持『加源 域名/省市』『屏蔽 SKU』或点击卡片按钮）"

    if cmd == "mark_valuable":
        label = target or str(action_val.get("record_key") or "高优情报")
        _append_feedback_snapshot(
            target_dir,
            feedback_type="positive",
            content=f"客户在飞书卡片点选【👍高价值保留】：{label} ({wedge_id})",
            action_item=f"保持并加权 {wedge_id} 同类高信噪比异动源",
            db=db,
        )
        toast_type = "success"
        toast_msg = f"✅ 已标记『{label[:26]}』为高价值情报，后续巡检将优先加权同类信号！"

    elif cmd == "mute_item" and target:
        if target not in registry.muted_skus_or_terms:
            registry.muted_skus_or_terms.append(target)
        _append_feedback_snapshot(
            target_dir,
            feedback_type="bug_or_noise",
            content=f"客户在飞书交互点选【⚠️误报屏蔽】：{target} ({wedge_id})",
            action_item=f"已自动写入 beachhead_sources.json 过滤黑名单，下一班巡检永久剔除 {target}",
            db=db,
        )
        toast_type = "warning"
        toast_msg = f"🛡️ 已永久屏蔽『{target[:28]}』，下一班巡检及在线云文档将自动剔除！"

    elif cmd == "add_source" and target:
        if "." in target and " " not in target and "gov.cn" not in target.lower():
            parsed = urlparse(target if target.startswith("http") else f"https://{target}")
            host = (parsed.netloc or parsed.path.split("/")[0]).strip().lower()
            if host and "example.com" not in host and host not in registry.custom_cross_border_domains:
                registry.custom_cross_border_domains.append(host)
            added_label = f"跨境竞品站 {host}"
        else:
            if target not in registry.custom_med_tender_keywords:
                registry.custom_med_tender_keywords.append(target)
            added_label = f"政采定制词 {target}"

        _append_feedback_snapshot(
            target_dir,
            feedback_type="feature_request",
            content=f"客户通过飞书双向交互自助追加监控源：{added_label}",
            action_item=f"已自动写入 beachhead_sources.json 动态信源池：{added_label}",
            db=db,
        )
        toast_type = "success"
        toast_msg = f"🚀 已将『{added_label}』加入实时监控池，下一班巡检与飞书在线文档自动生效！"

    elif cmd == "trigger_patrol":
        toast_type = "info"
        toast_msg = f"⚡ 已触发 {wedge_id} 即时重扫任务，更新完成后将自动刷新飞书在线云文档！"

    registry.recent_interactions = [
        {"at": _now_bj_str(), "cmd": cmd, "target": target, "wedge_id": wedge_id, "reply": toast_msg},
        *registry.recent_interactions,
    ][:30]
    save_source_registry(registry, static_dir=target_dir)

    return {
        "toast": {"type": toast_type, "content": toast_msg},
        "interaction_applied": {"cmd": cmd, "target": target, "wedge_id": wedge_id},
        "registry_summary": {
            "custom_cross_border_domains": registry.custom_cross_border_domains,
            "custom_med_tender_keywords": registry.custom_med_tender_keywords,
            "muted_skus_or_terms": registry.muted_skus_or_terms,
        },
    }


def render_cloudflare_worker_gateway_js(github_repo: str = "my-ai-test/AI-opportunity") -> str:
    """
    Mode A (Serverless): Zero-server Cloudflare Worker gateway for Feishu Event & Card Callbacks.
    Responds within <150ms (strictly satisfying Feishu's 3-second timeout) and forwards the event
    to GitHub Actions via `repository_dispatch` (`feishu_interactive_action`).
    """
    return f"""// Mode A: Feishu Two-Way Card & Bot Serverless Callback Gateway (Cloudflare Worker)
// Environment Variables in Worker Settings:
// - FEISHU_VERIFICATION_TOKEN: Feishu App Verification Token
// - GITHUB_PAT: GitHub Fine-Grained Token (contents:write & actions:write on {github_repo})
// - GITHUB_REPO: "{github_repo}"

export default {{
  async fetch(request, env, ctx) {{
    if (request.method !== "POST") {{
      return new Response(JSON.stringify({{ ok: true, mode: "feishu-cloudflare-worker-gateway" }}), {{
        status: 200,
        headers: {{ "Content-Type": "application/json; charset=utf-8" }},
      }});
    }}

    const payload = await request.json();

    // 1. Instant URL Verification Handshake
    if (payload.type === "url_verification" || typeof payload.challenge === "string") {{
      const expectedToken = (env && env.FEISHU_VERIFICATION_TOKEN) || "";
      if (expectedToken && payload.token && payload.token !== expectedToken) {{
        return new Response(JSON.stringify({{ error: "invalid_verification_token" }}), {{ status: 401 }});
      }}
      return new Response(JSON.stringify({{ challenge: payload.challenge }}), {{
        status: 200,
        headers: {{ "Content-Type": "application/json; charset=utf-8" }},
      }});
    }}

    // 2. Parse Card Action or @Bot Mention Command
    const evt = payload.event || payload;
    let actionVal = (evt.action && evt.action.value) || {{}};
    if (typeof actionVal === "string" && actionVal.startsWith("{{")) {{
      try {{ actionVal = JSON.parse(actionVal); }} catch {{ actionVal = {{ cmd: actionVal }}; }}
    }}
    if (evt.action && evt.action.form_value) {{
      actionVal = {{ ...actionVal, ...evt.action.form_value }};
    }}

    if (!actionVal.cmd && evt.message && evt.message.content) {{
      let text = evt.message.content;
      try {{ text = JSON.parse(evt.message.content).text || text; }} catch {{}}
      const cleaned = String(text).replace(/@_user_\\d+/g, "").trim();
      const mAdd = cleaned.match(/^(?:加源|添加|监控|add)\\s+(.+)$/i);
      const mMute = cleaned.match(/^(?:屏蔽|忽略|过滤|mute)\\s+(.+)$/i);
      if (mAdd) actionVal = {{ cmd: "add_source", target: mAdd[1].trim() }};
      else if (mMute) actionVal = {{ cmd: "mute_item", target: mMute[1].trim() }};
      else actionVal = {{ cmd: "status_check", target: cleaned }};
    }}

    const cmd = String(actionVal.cmd || "trigger_patrol");
    const target = String(actionVal.target || actionVal.new_source || "");
    const wedgeId = String(actionVal.wedge_id || "cross_border_ecom");

    // 3. Async Dispatch to GitHub Actions (`feishu_interactive_action`) without blocking Feishu 3s SLA
    const ghRepo = (env && env.GITHUB_REPO) || "{github_repo}";
    const ghToken = (env && env.GITHUB_PAT) || "";
    if (ghToken) {{
      const dispatchPromise = fetch(`https://api.github.com/repos/${{ghRepo}}/dispatches`, {{
        method: "POST",
        headers: {{
          "Authorization": `Bearer ${{ghToken}}`,
          "Accept": "application/vnd.github+json",
          "Content-Type": "application/json",
          "User-Agent": "AI-Opportunity-Feishu-Worker/1.0",
        }},
        body: JSON.stringify({{
          event_type: "feishu_interactive_action",
          client_payload: {{ cmd, target, wedge_id: wedgeId }},
        }}),
      }}).catch(() => null);
      if (ctx && typeof ctx.waitUntil === "function") {{
        ctx.waitUntil(dispatchPromise);
      }} else {{
        await dispatchPromise;
      }}
    }}

    const msgMap = {{
      mark_valuable: `✅ 已记录『${{target || "本条情报"}}』高价值偏好，云端已归档加权！`,
      mute_item: `🛡️ 已将『${{target}}』写入云端过滤黑名单，下一班巡检与飞书活文档自动剔除！`,
      add_source: `🚀 已将『${{target}}』推入 GitHub Actions 实时探测并更新飞书在线云文档！`,
      trigger_patrol: `⚡ 已触发 ${{wedgeId}} 云端即时重扫，约45秒后刷新飞书在线文档！`,
    }};
    return new Response(
      JSON.stringify({{
        toast: {{
          type: cmd === "mute_item" ? "warning" : "success",
          content: msgMap[cmd] || "📡 指令已送达 AI 机会雷达云端中枢！",
        }},
      }}),
      {{ status: 200, headers: {{ "Content-Type": "application/json; charset=utf-8" }} }}
    );
  }},
}};
"""


def render_feishu_ws_bot_script_py() -> str:
    """
    Mode B (Zero-Public-IP Long Connection): Standalone script using official `lark-oapi` WSClient.
    """
    return '''#!/usr/bin/env python3
"""
Mode B: 飞书官方 WebSocket 长连接双向交互守护进程 (无需公网 IP / 无需域名 / 无需 SSL 证书)
依赖安装: pip install "lark-oapi>=1.3.0"
启动方式:
  FEISHU_APP_ID=cli_xxx FEISHU_APP_SECRET=xxx python3 -m backend.cli omnichannel feishu-ws-bot
"""
from __future__ import annotations

import json
import os
from backend.omnichannel.feishu_suite import FeishuLongConnBotRunner


def main() -> None:
    app_id = os.environ["FEISHU_APP_ID"]
    app_secret = os.environ["FEISHU_APP_SECRET"]
    runner = FeishuLongConnBotRunner(app_id=app_id, app_secret=app_secret)
    print(f"[FEISHU WS] 正在建立免公网 WebSocket 全双工长连接 (app_id={app_id[:10]}...)...")
    runner.start_blocking()


if __name__ == "__main__":
    main()
'''


class FeishuLongConnBotRunner:
    """
    Mode B wrapper around Feishu `lark-oapi` WebSocket long-connection client (`lark.ws.Client`)
    routing both `P2CardActionTrigger` and `P2ImMessageReceiveV1` to `process_feishu_interactive_event`.
    """

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        *,
        static_dir: Path | None = None,
        db: Any = None,
    ) -> None:
        self.app_id = app_id.strip()
        self.app_secret = app_secret.strip()
        self.static_dir = static_dir or STATIC_DATA_DIR
        self.db = db

    def handle_raw_event(self, payload: dict[str, Any]) -> dict[str, Any]:
        return process_feishu_interactive_event(payload, static_dir=self.static_dir, db=self.db)

    def start_blocking(self) -> None:
        try:
            import lark_oapi as lark  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                '启动飞书长连接模式需先安装官方 SDK：pip install "lark-oapi>=1.3.0"'
            ) from exc

        def _on_card_action(data: Any) -> Any:
            raw = json.loads(lark.JSON.marshal(data))
            res = self.handle_raw_event({"event": raw})
            return res

        def _on_im_message(data: Any) -> None:
            raw = json.loads(lark.JSON.marshal(data))
            self.handle_raw_event({"header": {"event_type": "im.message.receive_v1"}, "event": raw})

        handler_builder = lark.EventDispatcherHandler.builder("", "")
        if hasattr(handler_builder, "register_p2_card_action_trigger"):
            handler_builder = handler_builder.register_p2_card_action_trigger(_on_card_action)
        if hasattr(handler_builder, "register_p2_im_message_receive_v1"):
            handler_builder = handler_builder.register_p2_im_message_receive_v1(_on_im_message)

        ws_client = lark.ws.Client(
            self.app_id,
            self.app_secret,
            event_handler=handler_builder.build(),
            log_level=lark.LogLevel.INFO,
        )
        ws_client.start()


def build_feishu_omnichannel_pack(
    wedge_id: str,
    interactive_card_v2: dict[str, Any],
    registry: BeachheadSourceRegistry,
    *,
    github_repo: str = "my-ai-test/AI-opportunity",
) -> FeishuOmnichannelPack:
    doc_id = registry.living_docx_ids.get(wedge_id, "")
    doc_url = registry.living_docx_urls.get(
        wedge_id,
        f"https://my-ai-test.github.io/AI-opportunity/data/deliveries/exec_bh_{wedge_id[:8]}_feishu_vip_sample_{wedge_id}.html",
    )
    return FeishuOmnichannelPack(
        callback_modes_enabled=["cloudflare_worker_serverless", "lark_oapi_ws_long_connection"],
        living_docx_id=doc_id,
        living_docx_url=doc_url,
        anti_copy_permission_policy=TRIAL_ANTI_COPY_PERMISSION_POLICY,
        interactive_card_v2=interactive_card_v2,
        cloudflare_worker_js=render_cloudflare_worker_gateway_js(github_repo=github_repo),
        ws_longconn_command="FEISHU_APP_ID=cli_xxx FEISHU_APP_SECRET=xxx python3 -m backend.cli omnichannel feishu-ws-bot",
        ws_longconn_python_script=render_feishu_ws_bot_script_py(),
    )
