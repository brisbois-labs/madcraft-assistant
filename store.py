"""SQLite storage for the MadCraft chat desk."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=20)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init(self):
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS counters (
                    day TEXT PRIMARY KEY,
                    n INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chats (
                    id TEXT PRIMARY KEY,
                    record_no TEXT UNIQUE NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    lead_class TEXT NOT NULL DEFAULT '',
                    score INTEGER NOT NULL DEFAULT 0,
                    state_json TEXT NOT NULL,
                    page_url TEXT NOT NULL DEFAULT '',
                    referrer TEXT NOT NULL DEFAULT '',
                    lead_source TEXT NOT NULL DEFAULT '',
                    user_agent TEXT NOT NULL DEFAULT '',
                    last_emailed_class TEXT NOT NULL DEFAULT '',
                    contacted_at TEXT NOT NULL DEFAULT '',
                    admin_note TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    meta_json TEXT NOT NULL DEFAULT '{}',
                    FOREIGN KEY (chat_id) REFERENCES chats(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS email_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id TEXT NOT NULL,
                    record_no TEXT NOT NULL DEFAULT '',
                    kind TEXT NOT NULL,
                    subject TEXT NOT NULL DEFAULT '',
                    to_addr TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT '',
                    detail TEXT NOT NULL DEFAULT '',
                    file_path TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (chat_id) REFERENCES chats(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id, id);
                CREATE INDEX IF NOT EXISTS idx_email_chat ON email_log(chat_id, id);
                CREATE INDEX IF NOT EXISTS idx_chats_updated ON chats(updated_at);
                CREATE INDEX IF NOT EXISTS idx_chats_status ON chats(status, updated_at);
                """
            )

    # ------------------------------------------------------------------ chats
    def create_chat(self, page_url="", referrer="", lead_source="", user_agent="", state=None):
        chat_id = uuid.uuid4().hex
        now = utc_now()
        day = datetime.now().strftime("%Y%m%d")
        state_json = json.dumps(state or {}, ensure_ascii=False)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT n FROM counters WHERE day = ?", (day,)).fetchone()
            if row:
                n = int(row["n"]) + 1
                conn.execute("UPDATE counters SET n = ? WHERE day = ?", (n, day))
            else:
                n = 1
                conn.execute("INSERT INTO counters(day, n) VALUES (?, ?)", (day, n))
            record_no = f"MCF-{day}-{n:04d}"
            conn.execute(
                """INSERT INTO chats (id, record_no, created_at, updated_at, status, lead_class, score,
                       state_json, page_url, referrer, lead_source, user_agent)
                   VALUES (?, ?, ?, ?, 'open', '', 0, ?, ?, ?, ?, ?)""",
                (chat_id, record_no, now, now, state_json, str(page_url or "")[:500],
                 str(referrer or "")[:500], str(lead_source or "")[:500], str(user_agent or "")[:400]),
            )
            conn.commit()
        return self.get_chat(chat_id)

    @staticmethod
    def _row_to_chat(row, with_state=True):
        if row is None:
            return None
        d = dict(row)
        if with_state:
            try:
                d["state"] = json.loads(d.pop("state_json") or "{}")
            except (TypeError, ValueError):
                d["state"] = {}
        else:
            d.pop("state_json", None)
        return d

    def get_chat(self, chat_id):
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM chats WHERE id = ?", (chat_id,)).fetchone()
        return self._row_to_chat(row)

    def get_chat_by_record(self, record_no):
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM chats WHERE record_no = ?", (record_no,)).fetchone()
        return self._row_to_chat(row)

    def save_state(self, chat_id, state, last_emailed_class=None):
        lead_class = state.get("lead_class", "") or ""
        ended = bool(state.get("flags", {}).get("ended"))
        if lead_class in ("hot", "warm", "sus"):
            status = lead_class
        else:
            status = "closed" if ended else "open"
        now = utc_now()
        state_json = json.dumps(state, ensure_ascii=False)
        with self._connect() as conn:
            if last_emailed_class is not None:
                conn.execute(
                    "UPDATE chats SET state_json = ?, status = ?, lead_class = ?, score = ?, updated_at = ?, last_emailed_class = ? WHERE id = ?",
                    (state_json, status, lead_class, int(state.get("score", 0) or 0), now, last_emailed_class, chat_id),
                )
            else:
                conn.execute(
                    "UPDATE chats SET state_json = ?, status = ?, lead_class = ?, score = ?, updated_at = ? WHERE id = ?",
                    (state_json, status, lead_class, int(state.get("score", 0) or 0), now, chat_id),
                )
            conn.commit()
        return self.get_chat(chat_id)

    def set_last_emailed(self, chat_id, kind):
        with self._connect() as conn:
            conn.execute("UPDATE chats SET last_emailed_class = ? WHERE id = ?", (kind, chat_id))
            conn.commit()

    def mark_contacted(self, chat_id):
        with self._connect() as conn:
            conn.execute("UPDATE chats SET contacted_at = ?, updated_at = ? WHERE id = ?", (utc_now(), utc_now(), chat_id))
            conn.commit()

    def unmark_contacted(self, chat_id):
        with self._connect() as conn:
            conn.execute("UPDATE chats SET contacted_at = '' WHERE id = ?", (chat_id,))
            conn.commit()

    def set_note(self, chat_id, note):
        with self._connect() as conn:
            conn.execute("UPDATE chats SET admin_note = ? WHERE id = ?", (str(note or "")[:2000], chat_id))
            conn.commit()

    def set_lead_class(self, chat_id, new_class, state):
        state = dict(state)
        state["lead_class"] = new_class
        state.setdefault("flags", {})
        status = new_class if new_class in ("hot", "warm", "sus") else ("closed" if state["flags"].get("ended") else "open")
        with self._connect() as conn:
            conn.execute(
                "UPDATE chats SET state_json = ?, lead_class = ?, status = ?, updated_at = ? WHERE id = ?",
                (json.dumps(state, ensure_ascii=False), new_class, status, utc_now(), chat_id),
            )
            conn.commit()
        return self.get_chat(chat_id)

    def list_chats(self, status=None, q=None, limit=300):
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM chats ORDER BY updated_at DESC LIMIT ?", (int(limit),)).fetchall()
        chats = [self._row_to_chat(r) for r in rows]
        if status == "review":
            chats = [c for c in chats if c["state"].get("flags", {}).get("bot_unsure")]
        elif status and status != "all":
            chats = [c for c in chats if c["status"] == status]
        if q:
            needle = q.lower().strip()
            def match(c):
                s = c["state"].get("slots", {})
                hay = " ".join([
                    c.get("record_no", ""), s.get("contact_name", ""), s.get("company", ""),
                    s.get("phone", ""), s.get("email", ""), s.get("service", ""),
                    s.get("material", ""), s.get("part", ""), c.get("admin_note", ""),
                    c.get("page_url", ""),
                ]).lower()
                return needle in hay
            chats = [c for c in chats if match(c)]
        return chats

    def stale_chats(self, idle_minutes=15, limit=50):
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=int(idle_minutes))).isoformat(timespec="seconds")
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chats WHERE updated_at < ? AND status IN ('open', 'warm', 'hot', 'sus') ORDER BY updated_at ASC LIMIT ?",
                (cutoff, int(limit)),
            ).fetchall()
        chats = [self._row_to_chat(r) for r in rows]
        return [c for c in chats if not c["state"].get("flags", {}).get("ended")]

    def counts(self):
        with self._connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) AS n FROM chats GROUP BY status").fetchall()
            state_rows = conn.execute("SELECT state_json FROM chats").fetchall()
        out = {"all": 0, "open": 0, "hot": 0, "warm": 0, "sus": 0, "closed": 0, "review": 0}
        for r in rows:
            out[r["status"]] = int(r["n"])
            out["all"] += int(r["n"])
        for r in state_rows:
            try:
                state = json.loads(r["state_json"] or "{}")
            except (TypeError, ValueError):
                state = {}
            if (state.get("flags") or {}).get("bot_unsure"):
                out["review"] += 1
        return out

    # --------------------------------------------------------------- messages
    def add_message(self, chat_id, role, text, meta=None):
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages(chat_id, role, text, created_at, meta_json) VALUES (?, ?, ?, ?, ?)",
                (chat_id, role, str(text)[:6000], utc_now(), json.dumps(meta or {}, ensure_ascii=False)),
            )
            conn.commit()

    def get_messages(self, chat_id):
        with self._connect() as conn:
            rows = conn.execute("SELECT id, role, text, created_at, meta_json FROM messages WHERE chat_id = ? ORDER BY id ASC", (chat_id,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["meta"] = json.loads(d.pop("meta_json") or "{}")
            except (TypeError, ValueError):
                d["meta"] = {}
            out.append(d)
        return out

    def last_message(self, chat_id):
        with self._connect() as conn:
            row = conn.execute("SELECT role, text, created_at FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT 1", (chat_id,)).fetchone()
        return dict(row) if row else None

    # -------------------------------------------------------------- email log
    def log_email(self, chat_id, record_no, kind, subject, to_addr, provider, status, detail="", file_path=""):
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO email_log(chat_id, record_no, kind, subject, to_addr, provider, status, detail, file_path, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (chat_id, record_no, kind, subject, to_addr, provider, status, str(detail or "")[:2000], str(file_path or "")[:600], utc_now()),
            )
            if kind:
                conn.execute("UPDATE chats SET last_emailed_class = ? WHERE id = ?", (kind, chat_id))
            conn.commit()

    def get_emails(self, chat_id):
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM email_log WHERE chat_id = ? ORDER BY id DESC", (chat_id,)).fetchall()
        return [dict(r) for r in rows]
