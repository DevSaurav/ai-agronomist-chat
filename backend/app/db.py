"""SQLite storage for the prototype. Production plan: Postgres (see the SRS)."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  farmer_name TEXT NOT NULL,
  crop TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id INTEGER NOT NULL REFERENCES conversations(id),
  sender TEXT NOT NULL,            -- farmer | ai
  body TEXT NOT NULL,
  status TEXT NOT NULL,            -- sent | draft | needs_agronomist | approved | rejected
  via TEXT,                        -- kb | web | escalated
  confidence REAL,
  risk INTEGER NOT NULL DEFAULT 0,
  sources TEXT NOT NULL DEFAULT '[]',
  trace TEXT NOT NULL DEFAULT '[]',
  reviewer TEXT,
  edited INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, id);
CREATE INDEX IF NOT EXISTS idx_messages_status ON messages(status);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")  # stored in UTC


class Database:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    def create_conversation(self, farmer_name: str, crop: str) -> int:
        with self.conn() as c:
            cur = c.execute(
                "INSERT INTO conversations (farmer_name, crop, created_at) VALUES (?,?,?)",
                (farmer_name, crop, now()),
            )
            return cur.lastrowid

    def get_conversation(self, conv_id: int):
        with self.conn() as c:
            return c.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()

    def add_farmer_message(self, conv_id: int, body: str) -> int:
        with self.conn() as c:
            cur = c.execute(
                "INSERT INTO messages (conversation_id, sender, body, status, created_at) "
                "VALUES (?, 'farmer', ?, 'sent', ?)",
                (conv_id, body, now()),
            )
            return cur.lastrowid

    def add_ai_message(self, conv_id: int, result: dict) -> int:
        status = "needs_agronomist" if result["via"] == "escalated" else "draft"
        with self.conn() as c:
            cur = c.execute(
                "INSERT INTO messages (conversation_id, sender, body, status, via, confidence, risk, "
                "sources, trace, created_at) VALUES (?, 'ai', ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    conv_id, result["draft"], status, result["via"], result["confidence"],
                    int(result["risk"]), json.dumps(result["sources"]), json.dumps(result["trace"]), now(),
                ),
            )
            return cur.lastrowid

    def count_recent_farmer_messages(self, conv_id: int, since_iso: str) -> int:
        with self.conn() as c:
            row = c.execute(
                "SELECT COUNT(*) n FROM messages WHERE conversation_id=? AND sender='farmer' AND created_at>=?",
                (conv_id, since_iso),
            ).fetchone()
            return row["n"]

    def farmer_view(self, conv_id: int) -> dict:
        """What the farmer may see: their own messages and approved replies only."""
        with self.conn() as c:
            rows = c.execute(
                "SELECT id, sender, body, status, edited, created_at FROM messages "
                "WHERE conversation_id=? AND (sender='farmer' OR status='approved') ORDER BY id",
                (conv_id,),
            ).fetchall()
            pending = c.execute(
                "SELECT COUNT(*) n FROM messages WHERE conversation_id=? AND status IN ('draft','needs_agronomist')",
                (conv_id,),
            ).fetchone()["n"]
        return {"messages": [dict(r) for r in rows], "pending": pending}

    def review_queue(self) -> list[dict]:
        with self.conn() as c:
            rows = c.execute(
                "SELECT m.*, c.farmer_name, c.crop, "
                "(SELECT body FROM messages q WHERE q.conversation_id=m.conversation_id AND q.sender='farmer' "
                " AND q.id < m.id ORDER BY q.id DESC LIMIT 1) AS question "
                "FROM messages m JOIN conversations c ON c.id=m.conversation_id "
                "WHERE m.status IN ('draft','needs_agronomist') ORDER BY m.risk DESC, m.id",
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["sources"] = json.loads(d["sources"])
            d["trace"] = json.loads(d["trace"])
            d["risk"] = bool(d["risk"])
            out.append(d)
        return out

    def get_message(self, msg_id: int):
        with self.conn() as c:
            return c.execute("SELECT * FROM messages WHERE id=?", (msg_id,)).fetchone()

    def decide(self, msg_id: int, status: str, body: str | None, reviewer: str, edited: bool):
        with self.conn() as c:
            if body is not None:
                c.execute(
                    "UPDATE messages SET status=?, body=?, reviewer=?, edited=? WHERE id=?",
                    (status, body, reviewer, int(edited), msg_id),
                )
            else:
                c.execute("UPDATE messages SET status=?, reviewer=? WHERE id=?", (status, reviewer, msg_id))
