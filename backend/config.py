from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
STATIC_DATA_DIR = FRONTEND_DIR / "data"
DB_PATH = DATA_DIR / "radar.db"

load_dotenv(PROJECT_ROOT / ".env")


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(key: str, default: int) -> int:
    val = os.getenv(key)
    if not val:
        return default
    try:
        return int(val.strip())
    except ValueError:
        return default


def get_default_raw_settings() -> dict[str, Any]:
    return {
        "llm_api_key": os.getenv("LLM_API_KEY", "").strip(),
        "llm_base_url": os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip(),
        "llm_model": os.getenv("LLM_MODEL", "deepseek-chat").strip(),
        "enable_scheduler": _env_bool("ENABLE_SCHEDULER", True),
        "schedule_cron": os.getenv("SCHEDULE_CRON", "30 8 * * *").strip(),
        "schedule_timezone": os.getenv("SCHEDULE_TIMEZONE", "Asia/Shanghai").strip(),
        "enable_high_roi_alert": _env_bool("ENABLE_HIGH_ROI_ALERT", True),
        "high_roi_threshold": _env_int("HIGH_ROI_THRESHOLD", 82),
        "email_enabled": _env_bool("EMAIL_ENABLED", False),
        "smtp_host": os.getenv("SMTP_HOST", "smtp.qq.com").strip(),
        "smtp_port": _env_int("SMTP_PORT", 465),
        "smtp_username": os.getenv("SMTP_USERNAME", "").strip(),
        "smtp_password": os.getenv("SMTP_PASSWORD", "").strip(),
        "smtp_use_ssl": _env_bool("SMTP_USE_SSL", True),
        "email_from": os.getenv("EMAIL_FROM", "").strip(),
        "email_to": os.getenv("EMAIL_TO", "").strip(),
        "resend_api_key": os.getenv("RESEND_API_KEY", "").strip(),
        "wecom_webhook_url": os.getenv("WECOM_WEBHOOK_URL", "").strip(),
        "feishu_webhook_url": os.getenv("FEISHU_WEBHOOK_URL", "").strip(),
        "dingtalk_webhook_url": os.getenv("DINGTALK_WEBHOOK_URL", "").strip(),
        "serverchan_sendkey": os.getenv("SERVERCHAN_SENDKEY", "").strip(),
        "pushplus_token": os.getenv("PUSHPLUS_TOKEN", "").strip(),
        "public_app_url": os.getenv("PUBLIC_APP_URL", "http://localhost:8000").strip(),
    }


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}••••{value[-4:]}"
