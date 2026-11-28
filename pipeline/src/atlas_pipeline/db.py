"""SQLite centralized database helpers for U.S. Data Center Atlas."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import DB_PATH, PROCESSED_DIR, SCHEMA_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path = DB_PATH, reset: bool = False) -> sqlite3.Connection:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    if reset and db_path.exists():
        db_path.unlink()
    conn = get_connection(db_path)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    conn.commit()
    return conn


def start_pipeline_run(conn: sqlite3.Connection, notes: str = "") -> int:
    cur = conn.execute(
        "INSERT INTO pipeline_runs (started_at, status, notes) VALUES (?, 'running', ?)",
        (utc_now_iso(), notes),
    )
    conn.commit()
    return int(cur.lastrowid)


def finish_pipeline_run(
    conn: sqlite3.Connection,
    run_id: int,
    status: str = "completed",
    notes: str | None = None,
) -> None:
    counts = {
        "facilities": conn.execute("SELECT COUNT(*) FROM facilities").fetchone()[0],
        "countries": conn.execute("SELECT COUNT(DISTINCT country) FROM facilities").fetchone()[0],
        "actions": conn.execute("SELECT COUNT(*) FROM civic_actions").fetchone()[0],
        "sentiment": conn.execute("SELECT COUNT(*) FROM sentiment_items").fetchone()[0],
        "polls": conn.execute("SELECT COUNT(*) FROM polls").fetchone()[0],
    }
    conn.execute(
        """
        UPDATE pipeline_runs
        SET finished_at = ?, status = ?, facilities_count = ?, countries_count = ?,
            actions_count = ?, sentiment_count = ?, polls_count = ?,
            notes = COALESCE(?, notes)
        WHERE id = ?
        """,
        (
            utc_now_iso(),
            status,
            counts["facilities"],
            counts["countries"],
            counts["actions"],
            counts["sentiment"],
            counts["polls"],
            notes,
            run_id,
        ),
    )
    conn.commit()


def to_json(val: Any) -> str:
    return json.dumps(val, ensure_ascii=False, separators=(",", ":"))
