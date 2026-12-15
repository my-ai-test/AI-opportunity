from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.config import DATA_DIR, DB_PATH, STATIC_DATA_DIR, get_default_raw_settings, mask_secret
from backend.models import AppSettings, IntelligenceReport, MonetizationOpportunity


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Database:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        if self.db_path == DB_PATH:
            self.sync_from_static_dir(STATIC_DATA_DIR)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    period_type TEXT NOT NULL,
                    generated_at TEXT NOT NULL,
                    engine_mode TEXT NOT NULL,
                    high_roi_count INTEGER NOT NULL DEFAULT 0,
                    payload_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_reports_generated_at
                ON reports (generated_at DESC);

                CREATE TABLE IF NOT EXISTS opportunity_states (
                    fingerprint TEXT PRIMARY KEY,
                    bookmarked INTEGER NOT NULL DEFAULT 0,
                    user_status TEXT NOT NULL DEFAULT 'new',
                    user_note TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alert_history (
                    fingerprint TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    roi_score INTEGER NOT NULL,
                    alerted_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings_overrides (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS run_jobs (
                    run_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    message TEXT NOT NULL DEFAULT '',
                    report_id TEXT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT
                );
                """
            )

    # ------------------------- Settings -------------------------
    def get_raw_settings(self) -> dict[str, Any]:
        merged = get_default_raw_settings()
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value_json FROM settings_overrides").fetchall()
        for row in rows:
            key = row["key"]
            if key in merged:
                merged[key] = json.loads(row["value_json"])
        return merged

    def update_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        allowed = set(get_default_raw_settings().keys())
        with self.connect() as conn:
            for key, value in updates.items():
                if key not in allowed or value is None:
                    continue
                conn.execute(
                    """
                    INSERT INTO settings_overrides (key, value_json, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value_json = excluded.value_json,
                        updated_at = excluded.updated_at
                    """,
                    (key, json.dumps(value, ensure_ascii=False), now),
                )
        return self.get_raw_settings()

    def get_public_settings(self) -> AppSettings:
        raw = self.get_raw_settings()
        return AppSettings(
            llm_api_key_masked=mask_secret(raw.get("llm_api_key", "")),
            llm_base_url=raw["llm_base_url"],
            llm_model=raw["llm_model"],
            enable_scheduler=bool(raw["enable_scheduler"]),
            schedule_cron=raw["schedule_cron"],
            schedule_timezone=raw["schedule_timezone"],
            enable_high_roi_alert=bool(raw["enable_high_roi_alert"]),
            high_roi_threshold=int(raw["high_roi_threshold"]),
            email_enabled=bool(raw["email_enabled"]),
            smtp_host=raw["smtp_host"],
            smtp_port=int(raw["smtp_port"]),
            smtp_username=raw["smtp_username"],
            smtp_use_ssl=bool(raw["smtp_use_ssl"]),
            email_from=raw["email_from"],
            email_to=raw["email_to"],
            has_smtp_password=bool(raw.get("smtp_password")),
            has_resend_api_key=bool(raw.get("resend_api_key")),
            wecom_enabled=bool(raw.get("wecom_webhook_url")),
            feishu_enabled=bool(raw.get("feishu_webhook_url")),
            dingtalk_enabled=bool(raw.get("dingtalk_webhook_url")),
            serverchan_enabled=bool(raw.get("serverchan_sendkey")),
            pushplus_enabled=bool(raw.get("pushplus_token")),
            public_app_url=raw["public_app_url"],
        )

    # ------------------------- Reports & States -------------------------
    def get_opportunity_states_map(self) -> dict[str, dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT fingerprint, bookmarked, user_status, user_note FROM opportunity_states"
            ).fetchall()
        return {
            row["fingerprint"]: {
                "bookmarked": bool(row["bookmarked"]),
                "user_status": row["user_status"],
                "user_note": row["user_note"],
            }
            for row in rows
        }

    def hydrate_report(self, report: IntelligenceReport) -> IntelligenceReport:
        states = self.get_opportunity_states_map()
        for opp in report.opportunities:
            st = states.get(opp.fingerprint)
            if st:
                opp.bookmarked = st["bookmarked"]
                opp.user_status = st["user_status"]
                opp.user_note = st["user_note"]
        return report

    def save_report(self, report: IntelligenceReport) -> None:
        hydrated = self.hydrate_report(report)
        payload = hydrated.model_dump_json()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO reports (id, title, period_type, generated_at, engine_mode, high_roi_count, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    period_type = excluded.period_type,
                    generated_at = excluded.generated_at,
                    engine_mode = excluded.engine_mode,
                    high_roi_count = excluded.high_roi_count,
                    payload_json = excluded.payload_json
                """,
                (
                    hydrated.id,
                    hydrated.title,
                    hydrated.period_type,
                    hydrated.generated_at,
                    hydrated.engine_mode,
                    hydrated.high_roi_count,
                    payload,
                ),
            )

    def get_latest_report(self) -> IntelligenceReport | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM reports ORDER BY generated_at DESC, id DESC LIMIT 1"
            ).fetchone()
        if not row:
            return None
        report = IntelligenceReport.model_validate_json(row["payload_json"])
        return self.hydrate_report(report)

    def get_report(self, report_id: str) -> IntelligenceReport | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM reports WHERE id = ?", (report_id,)
            ).fetchone()
        if not row:
            return None
        report = IntelligenceReport.model_validate_json(row["payload_json"])
        return self.hydrate_report(report)

    def list_reports_summary(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, period_type, generated_at, engine_mode, high_roi_count, payload_json
                FROM reports
                ORDER BY generated_at DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        summaries: list[dict[str, Any]] = []
        for row in rows:
            data = json.loads(row["payload_json"])
            summaries.append(
                {
                    "id": row["id"],
                    "title": row["title"],
                    "period_type": row["period_type"],
                    "generated_at": row["generated_at"],
                    "engine_mode": row["engine_mode"],
                    "high_roi_count": row["high_roi_count"],
                    "insight_count": len(data.get("tech_insights", [])),
                    "opportunity_count": len(data.get("opportunities", [])),
                    "executive_summary": data.get("executive_summary", ""),
                }
            )
        return summaries

    def set_opportunity_state(
        self,
        fingerprint: str,
        bookmarked: bool | None = None,
        user_status: str | None = None,
        user_note: str | None = None,
    ) -> dict[str, Any]:
        existing = self.get_opportunity_states_map().get(
            fingerprint,
            {"bookmarked": False, "user_status": "new", "user_note": ""},
        )
        new_bookmarked = existing["bookmarked"] if bookmarked is None else bookmarked
        new_status = existing["user_status"] if user_status is None else user_status
        new_note = existing["user_note"] if user_note is None else user_note
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO opportunity_states (fingerprint, bookmarked, user_status, user_note, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(fingerprint) DO UPDATE SET
                    bookmarked = excluded.bookmarked,
                    user_status = excluded.user_status,
                    user_note = excluded.user_note,
                    updated_at = excluded.updated_at
                """,
                (fingerprint, int(new_bookmarked), new_status, new_note, now),
            )
        return {
            "fingerprint": fingerprint,
            "bookmarked": new_bookmarked,
            "user_status": new_status,
            "user_note": new_note,
            "updated_at": now,
        }

    # ------------------------- Alert Deduplication -------------------------
    def get_alerted_fingerprints(self) -> set[str]:
        fps: set[str] = set()
        with self.connect() as conn:
            rows = conn.execute("SELECT fingerprint FROM alert_history").fetchall()
            fps.update(row["fingerprint"] for row in rows)
        static_alert_file = STATIC_DATA_DIR / "alert_history.json"
        if static_alert_file.exists():
            try:
                items = json.loads(static_alert_file.read_text(encoding="utf-8"))
                if isinstance(items, list):
                    fps.update(str(x) for x in items)
            except Exception:
                pass
        return fps

    def record_alerts(self, opportunities: list[MonetizationOpportunity]) -> None:
        if not opportunities:
            return
        now = utc_now_iso()
        with self.connect() as conn:
            for opp in opportunities:
                conn.execute(
                    """
                    INSERT INTO alert_history (fingerprint, title, roi_score, alerted_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(fingerprint) DO UPDATE SET
                        roi_score = excluded.roi_score,
                        alerted_at = excluded.alerted_at
                    """,
                    (opp.fingerprint, opp.title, opp.roi_score, now),
                )

    # ------------------------- Run Jobs -------------------------
    def create_run_job(self, run_id: str, message: str = "初始化双 Agent 任务...") -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO run_jobs (run_id, status, stage, progress, message, started_at)
                VALUES (?, 'running', 'init', 5, ?, ?)
                """,
                (run_id, message, now),
            )
        return self.get_run_job(run_id) or {}

    def update_run_job(
        self,
        run_id: str,
        *,
        status: str | None = None,
        stage: str | None = None,
        progress: int | None = None,
        message: str | None = None,
        report_id: str | None = None,
        finished: bool = False,
    ) -> None:
        job = self.get_run_job(run_id)
        if not job:
            return
        new_status = status or job["status"]
        new_stage = stage or job["stage"]
        new_progress = job["progress"] if progress is None else progress
        new_msg = job["message"] if message is None else message
        new_report_id = report_id or job.get("report_id")
        finished_at = utc_now_iso() if finished else job.get("finished_at")
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE run_jobs
                SET status = ?, stage = ?, progress = ?, message = ?, report_id = ?, finished_at = ?
                WHERE run_id = ?
                """,
                (new_status, new_stage, new_progress, new_msg, new_report_id, finished_at, run_id),
            )

    def get_run_job(self, run_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM run_jobs WHERE run_id = ?", (run_id,)).fetchone()
        return dict(row) if row else None

    # ------------------------- Static Export & Sync for GitHub Pages -------------------------
    def sync_from_static_dir(self, source_dir: Path = STATIC_DATA_DIR) -> int:
        """Imports historical report JSON files from frontend/data/reports into SQLite (critical for ephemeral CI runners)."""
        reports_dir = source_dir / "reports"
        if not reports_dir.exists():
            return 0

        imported = 0
        with self.connect() as conn:
            existing_ids = {
                row["id"] for row in conn.execute("SELECT id FROM reports").fetchall()
            }
            for json_file in sorted(reports_dir.glob("*.json")):
                try:
                    raw_text = json_file.read_text(encoding="utf-8")
                    rep = IntelligenceReport.model_validate_json(raw_text)
                    if rep.id in existing_ids:
                        continue
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO reports (
                            id, title, period_type, generated_at, engine_mode, high_roi_count, payload_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            rep.id,
                            rep.title,
                            rep.period_type,
                            rep.generated_at,
                            rep.engine_mode,
                            rep.high_roi_count,
                            rep.model_dump_json(),
                        ),
                    )
                    existing_ids.add(rep.id)
                    imported += 1
                except Exception:
                    continue
        return imported

    def export_static_snapshots(self, target_dir: Path = STATIC_DATA_DIR) -> None:
        target_dir.mkdir(parents=True, exist_ok=True)
        reports_dir = target_dir / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        # Merge any pre-existing git-tracked static report archives before building the index
        self.sync_from_static_dir(target_dir)

        latest = self.get_latest_report()
        if latest:
            (target_dir / "latest.json").write_text(
                json.dumps(latest.model_dump(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        summaries = self.list_reports_summary(limit=50)
        (target_dir / "reports_index.json").write_text(
            json.dumps(summaries, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        for item in summaries:
            rep = self.get_report(item["id"])
            if rep:
                (reports_dir / f"{rep.id}.json").write_text(
                    json.dumps(rep.model_dump(), ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

        alerted = sorted(self.get_alerted_fingerprints())
        (target_dir / "alert_history.json").write_text(
            json.dumps(alerted, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
