from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Any
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
STATIC_DATA_DIR = FRONTEND_DIR / "data"
DB_PATH = DATA_DIR / "radar.db"
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "radar_defaults.json"

load_dotenv(PROJECT_ROOT / ".env")


def load_repo_defaults() -> dict[str, Any]:
    """Loads non-sensitive baseline configuration defaults from config/radar_defaults.json."""
    fallback: dict[str, Any] = {
        "llm_base_url": "https://api.deepseek.com/v1",
        "llm_model": "deepseek-chat",
        "enable_scheduler": True,
        "schedule_cron": "30 8 * * *",
        "schedule_timezone": "Asia/Shanghai",
        "enable_high_roi_alert": True,
        "high_roi_threshold": 82,
        "email_enabled": False,
        "smtp_host": "smtp.qq.com",
        "smtp_port": 465,
        "smtp_use_ssl": True,
        "public_app_url": "http://localhost:8000",
        "monthly_survival_target_yuan": 15000.0,
    }
    if DEFAULT_CONFIG_PATH.exists():
        try:
            loaded = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                fallback.update(loaded)
        except Exception:
            pass
    return fallback


def _env_str(key: str, default: str = "") -> str:
    val = os.getenv(key)
    if val is None or not val.strip():
        return default
    return val.strip()


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key)
    if val is None or not val.strip():
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(key: str, default: int) -> int:
    val = os.getenv(key)
    if val is None or not val.strip():
        return default
    try:
        return int(val.strip())
    except ValueError:
        return default


def _env_float(key: str, default: float) -> float:
    val = os.getenv(key)
    if val is None or not val.strip():
        return default
    try:
        return float(val.strip())
    except ValueError:
        return default


def parse_email_recipients(*raw_sources: str | None) -> list[str]:
    """
    Parses and deduplicates recipient email addresses across newlines, English/Chinese commas,
    semicolons, or whitespace, preserving first-seen order (case-insensitive deduplication).
    """
    seen_lower: set[str] = set()
    recipients: list[str] = []

    for src in raw_sources:
        if not src:
            continue
        for chunk in re.split(r"[\r\n,;，；、]+", str(src)):
            part = chunk.strip()
            if not part:
                continue
            bracket_match = re.search(r"<([^<>@\s]+@[^<>@\s]+\.[^<>@\s]+)>", part)
            candidates = [bracket_match.group(1)] if bracket_match else part.split()
            for token in candidates:
                clean = token.strip().strip("<>\"'")
                if "@" not in clean:
                    continue
                local, _, domain = clean.partition("@")
                if not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
                    continue
                low = clean.lower()
                if low not in seen_lower:
                    seen_lower.add(low)
                    recipients.append(clean)
    return recipients


def mask_email_address(email: str) -> str:
    """Partially masks an email local-part so public static report JSON never leaks private addresses."""
    clean = (email or "").strip()
    if "@" not in clean:
        return mask_secret(clean)
    local, _, domain = clean.partition("@")
    if len(local) >= 5:
        masked_local = f"{local[:2]}***{local[-2:]}"
    elif len(local) >= 3:
        masked_local = f"{local[0]}***{local[-1]}"
    elif len(local) >= 1:
        masked_local = f"{local[0]}***"
    else:
        masked_local = "***"
    return f"{masked_local}@{domain}"


def format_masked_recipients(recipients: list[str]) -> str:
    if not recipients:
        return "0 个收件邮箱"
    masked = ", ".join(mask_email_address(addr) for r_idx, addr in enumerate(recipients))
    return f"{masked}（共 {len(recipients)} 个收件邮箱）"


def get_default_raw_settings() -> dict[str, Any]:
    repo_defaults = load_repo_defaults()
    merged_recipients = parse_email_recipients(
        os.getenv("EMAIL_TO", ""),
        os.getenv("EMAIL_TO_EXTRA", ""),
    )
    return {
        "llm_api_key": _env_str("LLM_API_KEY", ""),
        "llm_base_url": _env_str("LLM_BASE_URL", str(repo_defaults["llm_base_url"])),
        "llm_model": _env_str("LLM_MODEL", str(repo_defaults["llm_model"])),
        "enable_scheduler": _env_bool("ENABLE_SCHEDULER", bool(repo_defaults["enable_scheduler"])),
        "schedule_cron": _env_str("SCHEDULE_CRON", str(repo_defaults["schedule_cron"])),
        "schedule_timezone": _env_str("SCHEDULE_TIMEZONE", str(repo_defaults["schedule_timezone"])),
        "enable_high_roi_alert": _env_bool("ENABLE_HIGH_ROI_ALERT", bool(repo_defaults["enable_high_roi_alert"])),
        "high_roi_threshold": _env_int("HIGH_ROI_THRESHOLD", int(repo_defaults["high_roi_threshold"])),
        "email_enabled": _env_bool("EMAIL_ENABLED", bool(repo_defaults["email_enabled"])),
        "smtp_host": _env_str("SMTP_HOST", str(repo_defaults["smtp_host"])),
        "smtp_port": _env_int("SMTP_PORT", int(repo_defaults["smtp_port"])),
        "smtp_username": _env_str("SMTP_USERNAME", ""),
        "smtp_password": _env_str("SMTP_PASSWORD", ""),
        "smtp_use_ssl": _env_bool("SMTP_USE_SSL", bool(repo_defaults["smtp_use_ssl"])),
        "email_from": _env_str("EMAIL_FROM", ""),
        "email_to": ", ".join(merged_recipients),
        "resend_api_key": _env_str("RESEND_API_KEY", ""),
        "wecom_webhook_url": _env_str("WECOM_WEBHOOK_URL", ""),
        "feishu_webhook_url": _env_str("FEISHU_WEBHOOK_URL", ""),
        "dingtalk_webhook_url": _env_str("DINGTALK_WEBHOOK_URL", ""),
        "serverchan_sendkey": _env_str("SERVERCHAN_SENDKEY", ""),
        "pushplus_token": _env_str("PUSHPLUS_TOKEN", ""),
        "public_app_url": _env_str("PUBLIC_APP_URL", str(repo_defaults["public_app_url"])),
        "monthly_survival_target_yuan": _env_float(
            "MONTHLY_SURVIVAL_TARGET_YUAN",
            float(repo_defaults.get("monthly_survival_target_yuan", 15000.0)),
        ),
        "ledger_webhook_secret": _env_str("LEDGER_WEBHOOK_SECRET", ""),
    }


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}••••{value[-4:]}"
