"""Saves conversations and enquiries in one SQLite file."""
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '', tokens_in INTEGER NOT NULL DEFAULT 0, tokens_out INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE INDEX IF NOT EXISTS messages_session ON messages(session_id, id);
CREATE TABLE IF NOT EXISTS enquiries (
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL, name TEXT NOT NULL, contact TEXT NOT NULL, details TEXT NOT NULL,
  delivered INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
"""


class Store:
    def __init__(self, path: Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._db.executescript(SCHEMA)

    def _run(self, sql: str, args=()) -> tuple[list[dict], int]:
        with self._lock, self._db, closing(self._db.execute(sql, args)) as cursor:
            return [dict(r) for r in cursor.fetchall()], cursor.rowcount

    def add_turn(self, session_id: str, question: str, reply) -> None:
        self._run("INSERT INTO messages(session_id, role, content) VALUES (?, 'user', ?)", (session_id, question))
        self._run(
            "INSERT INTO messages(session_id, role, content, reason, tokens_in, tokens_out) "
            "VALUES (?, 'assistant', ?, ?, ?, ?)",
            (session_id, reply.text, reply.reason, reply.tokens_in, reply.tokens_out),
        )

    def history(self, session_id: str, turns: int = 6) -> list[dict]:
        rows, _ = self._run(
            "SELECT role, content FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?", (session_id, turns * 2)
        )
        return rows[::-1]

    def add_enquiry(self, enquiry_id: str, session_id: str, name: str, contact: str, details: str) -> bool:
        """False when this enquiry was already saved, for example after a double click."""
        _, added = self._run(
            "INSERT OR IGNORE INTO enquiries(id, session_id, name, contact, details) VALUES (?, ?, ?, ?, ?)",
            (enquiry_id, session_id, name, contact, details),
        )
        return added == 1

    def enquiries(self) -> list[dict]:
        return self._run("SELECT * FROM enquiries ORDER BY created_at")[0]

    def undelivered(self) -> list[dict]:
        return [row for row in self.enquiries() if not row["delivered"]]

    def mark(self, enquiry_id: str, error: str = "") -> None:
        self._run(
            "UPDATE enquiries SET delivered = ?, attempts = attempts + 1, last_error = ? WHERE id = ?",
            (0 if error else 1, error, enquiry_id),
        )

    def close(self) -> None:
        self._db.close()
