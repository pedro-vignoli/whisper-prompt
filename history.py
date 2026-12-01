"""Histórico enxuto em SQLite: só texto, com limite automático de itens e dias."""
import sqlite3
import threading
import time


class History:
    def __init__(self, path):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS entries ("
                "id INTEGER PRIMARY KEY, ts REAL, mode TEXT, persona TEXT, raw TEXT, final TEXT)"
            )
            self._conn.commit()

    def add(self, mode, persona, raw, final):
        with self._lock:
            self._conn.execute(
                "INSERT INTO entries (ts, mode, persona, raw, final) VALUES (?, ?, ?, ?, ?)",
                (time.time(), mode, persona, raw, final),
            )
            self._conn.commit()

    def prune(self, max_items, max_days):
        with self._lock:
            cur = self._conn.execute("DELETE FROM entries WHERE ts < ?",
                                     (time.time() - max_days * 86400,))
            removed = cur.rowcount
            cur = self._conn.execute(
                "DELETE FROM entries WHERE id NOT IN "
                "(SELECT id FROM entries ORDER BY id DESC LIMIT ?)", (max_items,))
            removed += cur.rowcount
            self._conn.commit()
            if removed:
                self._conn.execute("VACUUM")
            return removed

    def recent(self, limit=50, offset=0):
        with self._lock:
            return self._conn.execute(
                "SELECT ts, mode, persona, raw, final FROM entries "
                "ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
