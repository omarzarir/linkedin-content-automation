"""SQLite execution log.  Secrets are redacted before anything is stored."""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS execution_log (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp         TEXT NOT NULL,
    request_id        TEXT NOT NULL,
    stage             TEXT NOT NULL,
    topic             TEXT,
    draft             TEXT,
    confidence_score  REAL,
    validation_status TEXT,
    dry_run           INTEGER,
    approval_status   TEXT,
    route             TEXT,
    publishing_status TEXT,
    error_details     TEXT
);
CREATE INDEX IF NOT EXISTS idx_execution_log_request ON execution_log(request_id);
"""

_REDACTIONS = [
    (re.compile(r"https?://hooks\.slack\.com/\S+", re.I), "[REDACTED_WEBHOOK]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]+"), "Bearer [REDACTED]"),
    (re.compile(r"(?i)(access_token|api[_-]?key|token|secret|password)(\s*[=:]\s*)\S+"), r"\1\2[REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{10,}"), "[REDACTED_KEY]"),
]


def redact(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    for pattern, repl in _REDACTIONS:
        value = pattern.sub(repl, value)
    return value


def _connect() -> sqlite3.Connection:
    path = get_settings().log_db_path
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def insert_log(record: Dict[str, Any]) -> int:
    row = {k: redact(v) for k, v in record.items()}
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO execution_log
               (timestamp, request_id, stage, topic, draft, confidence_score, validation_status,
                dry_run, approval_status, route, publishing_status, error_details)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                row["request_id"], row.get("stage", "workflow"), row.get("topic", ""),
                row.get("draft", ""), row.get("confidence_score"), row.get("validation_status", "unknown"),
                int(bool(row.get("dry_run", True))), row.get("approval_status", "pending"),
                row.get("route", "unknown"), row.get("publishing_status", "not_attempted"),
                row.get("error_details", ""),
            ),
        )
        return int(cur.lastrowid)


def list_logs(limit: int = 20, request_id: str | None = None) -> List[Dict[str, Any]]:
    query, params = "SELECT * FROM execution_log", []
    if request_id:
        query += " WHERE request_id = ?"
        params.append(request_id)
    query += " ORDER BY id DESC LIMIT ?"
    params.append(max(1, min(limit, 200)))
    with _connect() as conn:
        return [dict(r) for r in conn.execute(query, params).fetchall()]
