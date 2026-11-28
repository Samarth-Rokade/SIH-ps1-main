"""Lightweight, idempotent schema upgrades run at API startup.

The shipped paimana.db predates the delay/cost reason columns. Rather than
force a full re-seed (which re-runs the models and SHAP), add the missing
columns and back-fill them from the reason CSV. The file that was loaded is
recorded in `app_meta`, so switching to a new reason file (e.g. v1 -> v2)
re-loads the reasons on the next start; otherwise this does nothing.
"""
from __future__ import annotations

import csv
import logging
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
# Newest first: the first file that exists is used.
REASON_DATA_CANDIDATES = [
    DATA_DIR / "projects_with_reason_and_source-v2.csv",
    DATA_DIR / "projects_with_reason_and_source.csv",
]
META_KEY = "reason_dataset"

REASON_COLUMNS = {
    "delay_reason": "VARCHAR",
    "reason_source": "VARCHAR",
    "reported_delay_months": "INTEGER",
    "delay_label": "INTEGER",
    "reported_escalation_pct": "FLOAT",
    "cost_overrun_label": "INTEGER",
}


def reason_data_path() -> Path | None:
    return next((p for p in REASON_DATA_CANDIDATES if p.exists()), None)


def _to_int(value: str) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _to_float(value: str) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def load_reason_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return [
            {
                "pid": row["project_id"],
                "delay_reason": row.get("reason") or None,
                "reason_source": row.get("source") or None,
                "reported_delay_months": _to_int(row.get("delay_months")),
                "delay_label": _to_int(row.get("delay_label")),
                "reported_escalation_pct": _to_float(row.get("cost_escalation_pct")),
                "cost_overrun_label": _to_int(row.get("cost_overrun_label")),
            }
            for row in csv.DictReader(fh)
        ]


def ensure_reason_columns(engine: Engine) -> None:
    path = reason_data_path()
    with engine.begin() as conn:
        tables = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        if "projects" not in tables:
            return  # fresh DB: the seed creates the full schema
        existing = {r[1] for r in conn.execute(text("PRAGMA table_info(projects)"))}
        for name, sql_type in REASON_COLUMNS.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE projects ADD COLUMN {name} {sql_type}"))
        conn.execute(text("CREATE TABLE IF NOT EXISTS app_meta (key VARCHAR PRIMARY KEY, value VARCHAR)"))

        if path is None:
            logger.warning("No reason data found in %s; delay reasons will be unavailable.", DATA_DIR)
            return
        loaded = conn.execute(text("SELECT value FROM app_meta WHERE key=:k"), {"k": META_KEY}).scalar()
        missing = conn.execute(text("SELECT COUNT(*) FROM projects WHERE delay_reason IS NULL")).scalar()
        if loaded == path.name and not missing:
            return

        conn.execute(
            text(
                "UPDATE projects SET delay_reason=:delay_reason, reason_source=:reason_source, "
                "reported_delay_months=:reported_delay_months, delay_label=:delay_label, "
                "reported_escalation_pct=:reported_escalation_pct, cost_overrun_label=:cost_overrun_label "
                "WHERE project_id=:pid"
            ),
            load_reason_rows(path),
        )
        conn.execute(
            text("INSERT INTO app_meta (key, value) VALUES (:k, :v) ON CONFLICT(key) DO UPDATE SET value=:v"),
            {"k": META_KEY, "v": path.name},
        )
        logger.info("Loaded delay/cost reasons from %s.", path.name)


def mark_reason_dataset(engine: Engine, path: Path) -> None:
    """Called by the seed, which writes the reason columns itself."""
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS app_meta (key VARCHAR PRIMARY KEY, value VARCHAR)"))
        conn.execute(
            text("INSERT INTO app_meta (key, value) VALUES (:k, :v) ON CONFLICT(key) DO UPDATE SET value=:v"),
            {"k": META_KEY, "v": path.name},
        )
