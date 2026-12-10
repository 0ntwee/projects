"""SQLite-backed memory: long-term facts + recent conversation log.

Design choices driven by 1.5B limits:
  * No embeddings. Search uses SQL LIKE on the fact text. This is
    crude but reliable on a model that cannot robustly embed queries.
  * Facts are short, manually-curated, and stored verbatim.
  * Conversation log keeps the most recent N turns so we can resume
    a session in a later REPL run.
  * get_context_block() returns a compact, token-cheap string that
    the agent prepends to its system prompt.
"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any


SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    fact      TEXT NOT NULL,
    source    TEXT DEFAULT 'agent',
    created   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS facts_created_idx ON facts(created DESC);

CREATE TABLE IF NOT EXISTS conversations (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    session   TEXT NOT NULL,
    role      TEXT NOT NULL,
    content   TEXT NOT NULL,
    created   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS conv_session_idx ON conversations(session, created);

CREATE TABLE IF NOT EXISTS config_kv (
    key       TEXT PRIMARY KEY,
    value     TEXT
);
"""


class MemoryStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    # --- facts --------------------------------------------------------

    def add_fact(self, fact: str, source: str = "agent") -> int:
        cur = self._conn.execute(
            "INSERT INTO facts(fact, source, created) VALUES(?,?,?)",
            (fact, source, time.time()),
        )
        self._conn.commit()
        return cur.lastrowid

    def delete_fact(self, fact_id: int) -> bool:
        cur = self._conn.execute("DELETE FROM facts WHERE id=?", (fact_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def list_facts(self, limit: int = 100) -> list[dict]:
        cur = self._conn.execute(
            "SELECT id, fact, source, created FROM facts ORDER BY created DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in cur.fetchall()]

    def search_facts(self, query: str, limit: int = 8) -> list[dict]:
        """Naive keyword search — split on whitespace, match any term."""
        terms = [t for t in query.lower().split() if len(t) >= 2]
        if not terms:
            return self.list_facts(limit=limit)
        like_clauses = " OR ".join(["LOWER(fact) LIKE ?"] * len(terms))
        params = [f"%{t}%" for t in terms]
        sql = (
            f"SELECT id, fact, source, created FROM facts "
            f"WHERE {like_clauses} ORDER BY created DESC LIMIT ?"
        )
        params.append(limit)
        cur = self._conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

    # --- conversations ------------------------------------------------

    def log_message(self, session: str, role: str, content: str) -> None:
        self._conn.execute(
            "INSERT INTO conversations(session, role, content, created) "
            "VALUES(?,?,?,?)",
            (session, role, content, time.time()),
        )
        self._conn.commit()

    def recent_messages(self, session: str, limit: int = 20) -> list[dict]:
        cur = self._conn.execute(
            "SELECT role, content, created FROM conversations "
            "WHERE session=? ORDER BY created DESC LIMIT ?",
            (session, limit),
        )
        return list(reversed([dict(r) for r in cur.fetchall()]))

    def list_sessions(self, limit: int = 20) -> list[dict]:
        cur = self._conn.execute(
            "SELECT session, MAX(created) as last, COUNT(*) as n "
            "FROM conversations GROUP BY session ORDER BY last DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in cur.fetchall()]

    def last_session(self) -> str | None:
        cur = self._conn.execute(
            "SELECT session FROM conversations "
            "GROUP BY session ORDER BY MAX(created) DESC LIMIT 1"
        )
        row = cur.fetchone()
        return row["session"] if row else None

    # --- context assembly --------------------------------------------

    def get_context_block(self, query: str | None = None,
                          max_facts: int = 10,
                          max_chars: int = 1500) -> str:
        """Return a token-cheap string the agent should see in its prompt.

        Lists relevant long-term facts plus a hint about where the
        conversation log lives. This is *not* a substitute for the
        actual chat history, which is built by the agent loop.
        """
        facts = self.search_facts(query or "", limit=max_facts) if query else self.list_facts(limit=max_facts)
        if not facts:
            return ""
        out = "[long-term memory]\n"
        for f in facts:
            line = f"- {f['fact']}"
            if len(line) > 200:
                line = line[:200] + "..."
            out += line + "\n"
        if len(out) > max_chars:
            out = out[:max_chars] + "..."
        return out

    def kv_get(self, key: str, default: str | None = None) -> str | None:
        cur = self._conn.execute("SELECT value FROM config_kv WHERE key=?", (key,))
        row = cur.fetchone()
        return row["value"] if row else default

    def kv_set(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO config_kv(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
