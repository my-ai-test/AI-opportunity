from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.config import DATA_DIR, DB_PATH, STATIC_DATA_DIR, get_default_raw_settings, mask_secret
from backend.models import (
    AppSettings,
    IntelligenceReport,
    LeadCrmState,
    LedgerEntry,
    MarketStage,
    MarketplaceOpportunity,
    MonetizationOpportunity,
    OpportunityFeedbackEntry,
    SandboxExperimentResult,
    ValueTier,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Database:
    def __init__(self, db_path: Path = DB_PATH, static_dir: Path | None = None) -> None:
        self.db_path = db_path
        self.static_dir = static_dir or (
            STATIC_DATA_DIR if self.db_path == DB_PATH else self.db_path.parent / "static_export"
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        if self.db_path == DB_PATH:
            self.sync_from_static_dir(self.static_dir)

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

                CREATE TABLE IF NOT EXISTS marketplace_items (
                    fingerprint TEXT PRIMARY KEY,
                    stage TEXT NOT NULL,
                    value_tier TEXT NOT NULL,
                    composite_score INTEGER NOT NULL DEFAULT 0,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sandbox_experiments (
                    experiment_id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    passed INTEGER NOT NULL DEFAULT 0,
                    feasibility_score INTEGER NOT NULL DEFAULT 0,
                    executed_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_sandbox_exp_fp
                ON sandbox_experiments (fingerprint, executed_at DESC);

                CREATE TABLE IF NOT EXISTS ledger_entries (
                    entry_id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    entry_type TEXT NOT NULL,
                    amount_yuan REAL NOT NULL DEFAULT 0,
                    units INTEGER NOT NULL DEFAULT 1,
                    external_order_id TEXT NOT NULL DEFAULT '',
                    recorded_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_ledger_fp_time
                ON ledger_entries (fingerprint, recorded_at DESC);

                CREATE INDEX IF NOT EXISTS idx_ledger_ext_order
                ON ledger_entries (fingerprint, external_order_id);

                CREATE TABLE IF NOT EXISTS lead_states (
                    lead_id TEXT PRIMARY KEY,
                    crm_status TEXT NOT NULL,
                    linked_fingerprint TEXT NOT NULL DEFAULT '',
                    deal_amount_yuan REAL NOT NULL DEFAULT 0,
                    follow_up_note TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS opportunity_feedbacks (
                    feedback_id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    feedback_type TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL,
                    resolved_at TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_feedback_fp_time
                ON opportunity_feedbacks (fingerprint, created_at DESC);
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
        from backend.journey.service import ensure_opportunity_user_journey
        from backend.valuation.service import ensure_opportunity_commercial_valuation

        states = self.get_opportunity_states_map()
        for opp in report.opportunities:
            ensure_opportunity_user_journey(opp)
            ensure_opportunity_commercial_valuation(opp)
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

    # ------------------------- Marketplace & Sandbox Experiments -------------------------
    def save_marketplace_item(self, item: MarketplaceOpportunity) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO marketplace_items (fingerprint, stage, value_tier, composite_score, payload_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(fingerprint) DO UPDATE SET
                    stage = excluded.stage,
                    value_tier = excluded.value_tier,
                    composite_score = excluded.composite_score,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (
                    item.fingerprint,
                    item.stage.value,
                    item.value_tier.value,
                    item.composite_value_score,
                    item.model_dump_json(),
                    now,
                ),
            )

    def get_marketplace_item(self, fingerprint: str) -> MarketplaceOpportunity | None:
        from backend.journey.service import ensure_opportunity_user_journey
        from backend.valuation.service import ensure_opportunity_commercial_valuation

        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM marketplace_items WHERE fingerprint = ?", (fingerprint,)
            ).fetchone()
        if not row:
            return None
        item = MarketplaceOpportunity.model_validate_json(row["payload_json"])
        ensure_opportunity_user_journey(item)
        ensure_opportunity_commercial_valuation(item)
        return item

    def list_marketplace_items(self) -> list[MarketplaceOpportunity]:
        from backend.journey.service import ensure_opportunity_user_journey
        from backend.valuation.service import ensure_opportunity_commercial_valuation

        with self.connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM marketplace_items ORDER BY composite_score DESC, updated_at DESC"
            ).fetchall()
        items = [MarketplaceOpportunity.model_validate_json(r["payload_json"]) for r in rows]
        for it in items:
            ensure_opportunity_user_journey(it)
            ensure_opportunity_commercial_valuation(it)
        return items

    def delete_marketplace_item(self, fingerprint: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM marketplace_items WHERE fingerprint = ?", (fingerprint,))

    def reassign_sandbox_experiments(self, old_fingerprint: str, new_fingerprint: str) -> None:
        if not old_fingerprint or not new_fingerprint or old_fingerprint == new_fingerprint:
            return
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT experiment_id, payload_json FROM sandbox_experiments WHERE fingerprint = ?",
                (old_fingerprint,),
            ).fetchall()
            for row in rows:
                exp = SandboxExperimentResult.model_validate_json(row["payload_json"])
                exp.fingerprint = new_fingerprint
                conn.execute(
                    "UPDATE sandbox_experiments SET fingerprint = ?, payload_json = ? WHERE experiment_id = ?",
                    (new_fingerprint, exp.model_dump_json(), row["experiment_id"]),
                )

    def remap_opportunity_references(self, old_fingerprint: str, new_fingerprint: str) -> None:
        """Remaps user bookmarks/notes, high-ROI alert history, and stored report entries to the canonical fingerprint."""
        if not old_fingerprint or not new_fingerprint or old_fingerprint == new_fingerprint:
            return
        now = utc_now_iso()
        with self.connect() as conn:
            old_state = conn.execute(
                "SELECT bookmarked, user_status, user_note FROM opportunity_states WHERE fingerprint = ?",
                (old_fingerprint,),
            ).fetchone()
            if old_state:
                new_state = conn.execute(
                    "SELECT bookmarked, user_status, user_note FROM opportunity_states WHERE fingerprint = ?",
                    (new_fingerprint,),
                ).fetchone()
                merged_bm = int(bool(old_state["bookmarked"]) or bool(new_state["bookmarked"] if new_state else 0))
                merged_note = str(new_state["user_note"] if new_state else "")
                if old_state["user_note"] and old_state["user_note"] not in merged_note:
                    merged_note = f"{merged_note}\n{old_state['user_note']}".strip() if merged_note else old_state["user_note"]
                conn.execute(
                    """
                    INSERT INTO opportunity_states (fingerprint, bookmarked, user_status, user_note, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(fingerprint) DO UPDATE SET
                        bookmarked = excluded.bookmarked,
                        user_note = excluded.user_note,
                        updated_at = excluded.updated_at
                    """,
                    (new_fingerprint, merged_bm, (new_state["user_status"] if new_state else old_state["user_status"]), merged_note, now),
                )
                conn.execute("DELETE FROM opportunity_states WHERE fingerprint = ?", (old_fingerprint,))

            old_alert = conn.execute(
                "SELECT title, roi_score, alerted_at FROM alert_history WHERE fingerprint = ?",
                (old_fingerprint,),
            ).fetchone()
            if old_alert:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO alert_history (fingerprint, title, roi_score, alerted_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (new_fingerprint, old_alert["title"], old_alert["roi_score"], old_alert["alerted_at"]),
                )
                conn.execute("DELETE FROM alert_history WHERE fingerprint = ?", (old_fingerprint,))

            rep_rows = conn.execute("SELECT id, payload_json FROM reports").fetchall()
            for r_row in rep_rows:
                raw_json = r_row["payload_json"]
                if old_fingerprint not in raw_json:
                    continue
                rep = IntelligenceReport.model_validate_json(raw_json)
                changed = False
                for opp in rep.opportunities:
                    if opp.fingerprint == old_fingerprint:
                        opp.fingerprint = new_fingerprint
                        changed = True
                if changed:
                    conn.execute(
                        "UPDATE reports SET payload_json = ? WHERE id = ?",
                        (rep.model_dump_json(), r_row["id"]),
                    )

            led_rows = conn.execute(
                "SELECT entry_id, payload_json FROM ledger_entries WHERE fingerprint = ?",
                (old_fingerprint,),
            ).fetchall()
            for l_row in led_rows:
                entry = LedgerEntry.model_validate_json(l_row["payload_json"])
                entry.fingerprint = new_fingerprint
                conn.execute(
                    "UPDATE ledger_entries SET fingerprint = ?, payload_json = ? WHERE entry_id = ?",
                    (new_fingerprint, entry.model_dump_json(), l_row["entry_id"]),
                )

            crm_rows = conn.execute(
                "SELECT lead_id, payload_json FROM lead_states WHERE linked_fingerprint = ?",
                (old_fingerprint,),
            ).fetchall()
            for c_row in crm_rows:
                st = LeadCrmState.model_validate_json(c_row["payload_json"])
                st.linked_fingerprint = new_fingerprint
                conn.execute(
                    "UPDATE lead_states SET linked_fingerprint = ?, payload_json = ? WHERE lead_id = ?",
                    (new_fingerprint, st.model_dump_json(), c_row["lead_id"]),
                )

    def save_sandbox_experiment(self, exp: SandboxExperimentResult) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO sandbox_experiments (experiment_id, fingerprint, passed, feasibility_score, executed_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(experiment_id) DO UPDATE SET
                    passed = excluded.passed,
                    feasibility_score = excluded.feasibility_score,
                    payload_json = excluded.payload_json
                """,
                (
                    exp.experiment_id,
                    exp.fingerprint,
                    int(exp.passed),
                    exp.feasibility_score,
                    exp.executed_at,
                    exp.model_dump_json(),
                ),
            )

    def list_sandbox_experiments(self, fingerprint: str, limit: int = 20) -> list[SandboxExperimentResult]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT payload_json FROM sandbox_experiments
                WHERE fingerprint = ?
                ORDER BY executed_at DESC, experiment_id DESC
                LIMIT ?
                """,
                (fingerprint, limit),
            ).fetchall()
        return [SandboxExperimentResult.model_validate_json(r["payload_json"]) for r in rows]

    # ------------------------- FD-006: Live Revenue & Cost Ledger Persistence -------------------------
    def save_ledger_entry(self, entry: LedgerEntry) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO ledger_entries (
                    entry_id, fingerprint, entry_type, amount_yuan, units, external_order_id, recorded_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(entry_id) DO UPDATE SET
                    fingerprint = excluded.fingerprint,
                    entry_type = excluded.entry_type,
                    amount_yuan = excluded.amount_yuan,
                    units = excluded.units,
                    external_order_id = excluded.external_order_id,
                    recorded_at = excluded.recorded_at,
                    payload_json = excluded.payload_json
                """,
                (
                    entry.entry_id,
                    entry.fingerprint,
                    entry.entry_type,
                    entry.amount_yuan,
                    entry.units,
                    entry.external_order_id,
                    entry.recorded_at,
                    entry.model_dump_json(),
                ),
            )

    def find_ledger_entry_by_external_id(
        self, fingerprint: str, external_order_id: str
    ) -> LedgerEntry | None:
        ext_id = (external_order_id or "").strip()
        if not ext_id:
            return None
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT payload_json FROM ledger_entries
                WHERE fingerprint = ? AND external_order_id = ?
                ORDER BY recorded_at ASC
                LIMIT 1
                """,
                (fingerprint, ext_id),
            ).fetchone()
        return LedgerEntry.model_validate_json(row["payload_json"]) if row else None

    def list_ledger_entries(
        self, fingerprint: str | None = None, limit: int = 200
    ) -> list[LedgerEntry]:
        with self.connect() as conn:
            if fingerprint:
                rows = conn.execute(
                    """
                    SELECT payload_json FROM ledger_entries
                    WHERE fingerprint = ?
                    ORDER BY recorded_at DESC, entry_id DESC
                    LIMIT ?
                    """,
                    (fingerprint, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT payload_json FROM ledger_entries
                    ORDER BY recorded_at DESC, entry_id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [LedgerEntry.model_validate_json(r["payload_json"]) for r in rows]

    # ------------------------- FD-007: Payable Lead CRM State Persistence -------------------------
    def save_lead_state(self, state: LeadCrmState) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO lead_states (
                    lead_id, crm_status, linked_fingerprint, deal_amount_yuan, follow_up_note, updated_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(lead_id) DO UPDATE SET
                    crm_status = excluded.crm_status,
                    linked_fingerprint = excluded.linked_fingerprint,
                    deal_amount_yuan = excluded.deal_amount_yuan,
                    follow_up_note = excluded.follow_up_note,
                    updated_at = excluded.updated_at,
                    payload_json = excluded.payload_json
                """,
                (
                    state.lead_id,
                    state.crm_status,
                    state.linked_fingerprint,
                    state.deal_amount_yuan,
                    state.follow_up_note,
                    state.updated_at,
                    state.model_dump_json(),
                ),
            )

    def get_lead_state(self, lead_id: str) -> LeadCrmState | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM lead_states WHERE lead_id = ?",
                (lead_id,),
            ).fetchone()
        return LeadCrmState.model_validate_json(row["payload_json"]) if row else None

    def list_lead_states(self) -> dict[str, LeadCrmState]:
        with self.connect() as conn:
            rows = conn.execute("SELECT payload_json FROM lead_states ORDER BY updated_at DESC").fetchall()
        out: dict[str, LeadCrmState] = {}
        for r in rows:
            st = LeadCrmState.model_validate_json(r["payload_json"])
            out[st.lead_id] = st
        return out

    # ------------------------- FD-011: Customer Feedback & Optimization Persistence -------------------------
    def save_feedback_entry(self, entry: OpportunityFeedbackEntry) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO opportunity_feedbacks (
                    feedback_id, fingerprint, feedback_type, status, created_at, resolved_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(feedback_id) DO UPDATE SET
                    fingerprint = excluded.fingerprint,
                    feedback_type = excluded.feedback_type,
                    status = excluded.status,
                    created_at = excluded.created_at,
                    resolved_at = excluded.resolved_at,
                    payload_json = excluded.payload_json
                """,
                (
                    entry.feedback_id,
                    entry.fingerprint,
                    entry.feedback_type,
                    entry.status,
                    entry.created_at,
                    entry.resolved_at,
                    entry.model_dump_json(),
                ),
            )

    def get_feedback_entry(self, feedback_id: str) -> OpportunityFeedbackEntry | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM opportunity_feedbacks WHERE feedback_id = ?",
                (feedback_id,),
            ).fetchone()
        return OpportunityFeedbackEntry.model_validate_json(row["payload_json"]) if row else None

    def list_feedback_entries(
        self,
        *,
        fingerprint: str = "",
        status: str = "",
        limit: int = 100,
    ) -> list[OpportunityFeedbackEntry]:
        clauses: list[str] = []
        params: list[Any] = []
        if fingerprint.strip():
            clauses.append("fingerprint = ?")
            params.append(fingerprint.strip())
        if status.strip():
            clauses.append("status = ?")
            params.append(status.strip())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, limit))
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT payload_json FROM opportunity_feedbacks {where_sql} ORDER BY created_at DESC LIMIT ?",
                tuple(params),
            ).fetchall()
        return [OpportunityFeedbackEntry.model_validate_json(r["payload_json"]) for r in rows]

    def sync_feedbacks_from_static_dir(self, source_dir: Path = STATIC_DATA_DIR) -> int:
        fb_file = source_dir / "feedbacks.json"
        if not fb_file.exists():
            return 0
        imported = 0
        try:
            payload = json.loads(fb_file.read_text(encoding="utf-8"))
            raw_list = payload.get("feedbacks") if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
            if not isinstance(raw_list, list):
                return 0
            with self.connect() as conn:
                existing_ids = {
                    row["feedback_id"]
                    for row in conn.execute("SELECT feedback_id FROM opportunity_feedbacks").fetchall()
                }
                for raw in raw_list:
                    entry = OpportunityFeedbackEntry.model_validate(raw)
                    if entry.feedback_id in existing_ids:
                        continue
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO opportunity_feedbacks (
                            feedback_id, fingerprint, feedback_type, status, created_at, resolved_at, payload_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            entry.feedback_id,
                            entry.fingerprint,
                            entry.feedback_type,
                            entry.status,
                            entry.created_at,
                            entry.resolved_at,
                            entry.model_dump_json(),
                        ),
                    )
                    existing_ids.add(entry.feedback_id)
                    imported += 1
        except Exception:
            return imported
        return imported

    # ------------------------- Static Export & Sync for GitHub Pages -------------------------
    def sync_from_static_dir(self, source_dir: Path = STATIC_DATA_DIR) -> int:
        """Imports historical report JSON files, marketplace state, ledger state, lead CRM, and feedbacks from frontend/data."""
        self.sync_marketplace_from_static_dir(source_dir)
        self.sync_ledger_from_static_dir(source_dir)
        self.sync_lead_states_from_static_dir(source_dir)
        self.sync_feedbacks_from_static_dir(source_dir)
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

    def sync_lead_states_from_static_dir(self, source_dir: Path = STATIC_DATA_DIR) -> int:
        crm_file = source_dir / "leads_crm.json"
        if not crm_file.exists():
            return 0
        imported = 0
        try:
            payload = json.loads(crm_file.read_text(encoding="utf-8"))
            raw_list = payload.get("states") if isinstance(payload, dict) else []
            if not isinstance(raw_list, list):
                return 0
            with self.connect() as conn:
                existing_ids = {
                    row["lead_id"] for row in conn.execute("SELECT lead_id FROM lead_states").fetchall()
                }
                for raw in raw_list:
                    st = LeadCrmState.model_validate(raw)
                    if st.lead_id in existing_ids:
                        continue
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO lead_states (
                            lead_id, crm_status, linked_fingerprint, deal_amount_yuan, follow_up_note, updated_at, payload_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            st.lead_id,
                            st.crm_status,
                            st.linked_fingerprint,
                            st.deal_amount_yuan,
                            st.follow_up_note,
                            st.updated_at,
                            st.model_dump_json(),
                        ),
                    )
                    existing_ids.add(st.lead_id)
                    imported += 1
        except Exception:
            return imported
        return imported

    def sync_ledger_from_static_dir(self, source_dir: Path = STATIC_DATA_DIR) -> int:
        ledger_file = source_dir / "ledger.json"
        if not ledger_file.exists():
            return 0
        imported = 0
        affected_fps: set[str] = set()
        try:
            payload = json.loads(ledger_file.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                return 0
            raw_entries = payload.get("entries") or payload.get("recent_entries") or []
            if isinstance(raw_entries, list):
                with self.connect() as conn:
                    existing_ids = {
                        row["entry_id"]
                        for row in conn.execute("SELECT entry_id FROM ledger_entries").fetchall()
                    }
                    for raw in raw_entries:
                        entry = LedgerEntry.model_validate(raw)
                        if entry.entry_id in existing_ids:
                            continue
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO ledger_entries (
                                entry_id, fingerprint, entry_type, amount_yuan, units, external_order_id, recorded_at, payload_json
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                entry.entry_id,
                                entry.fingerprint,
                                entry.entry_type,
                                entry.amount_yuan,
                                entry.units,
                                entry.external_order_id,
                                entry.recorded_at,
                                entry.model_dump_json(),
                            ),
                        )
                        existing_ids.add(entry.entry_id)
                        affected_fps.add(entry.fingerprint)
                        imported += 1

            target_val = payload.get("monthly_target_yuan")
            if isinstance(target_val, (int, float)) and target_val >= 100:
                with self.connect() as conn:
                    has_override = conn.execute(
                        "SELECT 1 FROM settings_overrides WHERE key = 'monthly_survival_target_yuan'"
                    ).fetchone()
                    if not has_override:
                        conn.execute(
                            """
                            INSERT INTO settings_overrides (key, value_json, updated_at)
                            VALUES ('monthly_survival_target_yuan', ?, ?)
                            """,
                            (json.dumps(round(float(target_val), 2)), utc_now_iso()),
                        )

            if affected_fps:
                from backend.ledger.service import RevenueLedgerService

                ledger_svc = RevenueLedgerService(self)
                for fp in affected_fps:
                    if self.get_marketplace_item(fp) is not None:
                        ledger_svc.recompute_opportunity_realized_metrics(fp)
        except Exception:
            return imported
        return imported

    def sync_marketplace_from_static_dir(self, source_dir: Path = STATIC_DATA_DIR) -> int:
        market_file = source_dir / "marketplace.json"
        if not market_file.exists():
            return 0
        imported = 0
        try:
            payload = json.loads(market_file.read_text(encoding="utf-8"))
            raw_items = payload.get("items") if isinstance(payload, dict) else []
            if not isinstance(raw_items, list):
                return 0
            now = utc_now_iso()
            with self.connect() as conn:
                existing_fps = {
                    row["fingerprint"] for row in conn.execute("SELECT fingerprint FROM marketplace_items").fetchall()
                }
                for raw in raw_items:
                    item = MarketplaceOpportunity.model_validate(raw)
                    if item.fingerprint not in existing_fps:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO marketplace_items (
                                fingerprint, stage, value_tier, composite_score, payload_json, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                item.fingerprint,
                                item.stage.value,
                                item.value_tier.value,
                                item.composite_value_score,
                                item.model_dump_json(),
                                now,
                            ),
                        )
                        existing_fps.add(item.fingerprint)
                        imported += 1
                    if item.latest_experiment:
                        exp = item.latest_experiment
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO sandbox_experiments (
                                experiment_id, fingerprint, passed, feasibility_score, executed_at, payload_json
                            ) VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                exp.experiment_id,
                                exp.fingerprint,
                                int(exp.passed),
                                exp.feasibility_score,
                                exp.executed_at,
                                exp.model_dump_json(),
                            ),
                        )
        except Exception:
            return imported
        return imported

    def export_static_snapshots(self, target_dir: Path | None = None) -> None:
        from collections import Counter
        from backend.journey.service import ensure_opportunity_user_journey
        from backend.ledger.service import RevenueLedgerService
        from backend.marketplace.service import MarketplaceService, generate_opensdd_feature_spec
        from backend.sandbox.runner import SANDBOX_TRACK_PRESETS
        from backend.valuation.service import ensure_opportunity_commercial_valuation

        target_dir = target_dir or self.static_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        reports_dir = target_dir / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        # Merge any pre-existing git-tracked static report archives & marketplace state before building snapshots
        self.sync_from_static_dir(target_dir)
        MarketplaceService(self).compact_duplicate_items()

        latest = self.get_latest_report()
        if latest:
            for opp in latest.opportunities:
                ensure_opportunity_user_journey(opp)
                ensure_opportunity_commercial_valuation(opp)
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
                for opp in rep.opportunities:
                    ensure_opportunity_user_journey(opp)
                    ensure_opportunity_commercial_valuation(opp)
                (reports_dir / f"{rep.id}.json").write_text(
                    json.dumps(rep.model_dump(), ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

        alerted = sorted(self.get_alerted_fingerprints())
        (target_dir / "alert_history.json").write_text(
            json.dumps(alerted, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        all_market = self.list_marketplace_items()
        for m_item in all_market:
            ensure_opportunity_user_journey(m_item)
            ensure_opportunity_commercial_valuation(m_item)
            if m_item.stage == MarketStage.L3_HIGH_VALUE and (
                "端到端七阶商业用户旅程" not in (m_item.sdd_spec_draft or "")
                or "五维权威商业价值研判与黄金垂域切口" not in (m_item.sdd_spec_draft or "")
            ):
                m_item.sdd_spec_draft = generate_opensdd_feature_spec(m_item)
                self.save_marketplace_item(m_item)
        stage_rank = {
            MarketStage.L3_HIGH_VALUE: 0,
            MarketStage.L2_FEASIBLE: 1,
            MarketStage.L1_SANDBOX: 2,
            MarketStage.L0_CANDIDATE: 3,
            MarketStage.FALSIFIED: 4,
        }
        all_market.sort(key=lambda x: (stage_rank.get(x.stage, 9), -x.composite_value_score))
        stage_counter = Counter(i.stage.value for i in all_market)
        tier_counter = Counter(i.value_tier.value for i in all_market if i.stage != MarketStage.FALSIFIED)
        market_snapshot = {
            "funnel_counts": {s.value: stage_counter.get(s.value, 0) for s in MarketStage},
            "tier_counts": {t.value: tier_counter.get(t.value, 0) for t in ValueTier},
            "total_count": len(all_market),
            "presets": SANDBOX_TRACK_PRESETS,
            "items": [i.model_dump() for i in all_market],
        }
        (target_dir / "marketplace.json").write_text(
            json.dumps(market_snapshot, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        ledger_summary = RevenueLedgerService(self).get_summary().model_dump()
        ledger_summary["entries"] = [e.model_dump() for e in self.list_ledger_entries(limit=500)]
        (target_dir / "ledger.json").write_text(
            json.dumps(ledger_summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        lead_states_map = self.list_lead_states()
        (target_dir / "leads_crm.json").write_text(
            json.dumps(
                {"states": [st.model_dump() for st in lead_states_map.values()]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        all_feedbacks = self.list_feedback_entries(limit=500)
        (target_dir / "feedbacks.json").write_text(
            json.dumps(
                {
                    "count": len(all_feedbacks),
                    "open_count": sum(1 for f in all_feedbacks if f.status == "open"),
                    "applied_count": sum(1 for f in all_feedbacks if f.status == "applied"),
                    "feedbacks": [f.model_dump() for f in all_feedbacks],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
