"""Log every question and its outcome in SQLite (data/demo/helpdesk.db, committed by the workflow).

Privacy: for questions the guard routes to a person (reports, private info,
override attempts) the question text is NOT stored, only the reason. The
People team still sees the report in their private channel.
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "demo" / "helpdesk.db"
PRIVATE_REASONS = {"report", "private_info", "override_attempt"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
  id INTEGER PRIMARY KEY,
  asked_at TEXT NOT NULL,
  slack_user TEXT,
  question TEXT,            -- NULL when the guard routed it (see PRIVATE_REASONS)
  outcome TEXT NOT NULL CHECK (outcome IN ('answer', 'handoff', 'error')),
  reason TEXT,
  rule TEXT,
  calls INTEGER NOT NULL DEFAULT 0 CHECK (calls BETWEEN 0 AND 2),
  error TEXT
);
"""


def connect(path=DB):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record(conn, question, user, result=None, error=None):
    reason = (result or {}).get("reason")
    stored = None if reason in PRIVATE_REASONS else question
    conn.execute(
        "INSERT INTO questions (asked_at, slack_user, question, outcome, reason, rule, calls, error) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (now(), user, stored, "error" if error else result["outcome"], reason,
         (result or {}).get("rule"), (result or {}).get("calls", 0), error))
    conn.commit()


def asked_today(conn):
    today = datetime.now(timezone.utc).date().isoformat()
    return conn.execute("SELECT COUNT(*) FROM questions WHERE asked_at LIKE ?", (today + "%",)).fetchone()[0]
