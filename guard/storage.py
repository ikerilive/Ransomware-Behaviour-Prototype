"""SQLite event provenance and experiment records. No personal file contents stored."""
from __future__ import annotations

import json
from contextlib import contextmanager
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import DATABASE, setup_workspace


def iso_utc(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts if ts is not None else time.time(), timezone.utc).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, db: Path = DATABASE):
        setup_workspace()
        self.path = Path(db)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with self._connection() as cx:
            cx.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS monitor_sessions (
                    session_id TEXT PRIMARY KEY, started_at REAL NOT NULL,
                    stopped_at REAL, status TEXT NOT NULL, error TEXT, configuration TEXT
                );
                CREATE TABLE IF NOT EXISTS experiments (
                    run_id TEXT PRIMARY KEY, scenario TEXT NOT NULL,
                    label TEXT NOT NULL, started_at REAL NOT NULL,
                    ended_at REAL, status TEXT NOT NULL, details TEXT
                );
                CREATE TABLE IF NOT EXISTS events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL, event_type TEXT NOT NULL,
                    file_path TEXT NOT NULL, dest_path TEXT,
                    run_id TEXT, session_id TEXT NOT NULL,
                    extension_changed INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS events_time_idx ON events(timestamp);
                CREATE INDEX IF NOT EXISTS events_run_idx ON events(run_id, timestamp);
                CREATE TABLE IF NOT EXISTS alerts (
                    alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL, session_id TEXT NOT NULL,
                    run_id TEXT, level TEXT NOT NULL,
                    reason TEXT NOT NULL, score INTEGER NOT NULL,
                    summary_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS alerts_run_idx ON alerts(run_id, timestamp);
            """)
            cols = {r[1] for r in cx.execute("PRAGMA table_info(monitor_sessions)")}
            if "configuration" not in cols:
                cx.execute("ALTER TABLE monitor_sessions ADD COLUMN configuration TEXT")

    @contextmanager
    def _connection(self):
        cx = sqlite3.connect(self.path, timeout=10)
        try:
            cx.row_factory = sqlite3.Row
            cx.execute("PRAGMA busy_timeout=10000")
            cx.execute("PRAGMA journal_mode=WAL")
            yield cx
            cx.commit()
        except Exception:
            cx.rollback()
            raise
        finally:
            cx.close()

    def begin_session(self, session_id: str, ts: float, configuration: str = "") -> None:
        with self._lock, self._connection() as cx:
            cx.execute("INSERT INTO monitor_sessions(session_id,started_at,status,configuration) VALUES (?,?,'running',?)", (session_id,ts,configuration))

    def end_session(self, session_id: str, ts: float, error: str | None = None) -> None:
        with self._lock, self._connection() as cx:
            cx.execute("UPDATE monitor_sessions SET stopped_at=?,status=?,error=? WHERE session_id=?",
                       (ts, "error" if error else "stopped", error, session_id))

    def begin_experiment(self, run_id: str, scenario: str, label: str, ts: float, details: str = "") -> None:
        with self._lock, self._connection() as cx:
            cx.execute("INSERT INTO experiments(run_id,scenario,label,started_at,status,details) VALUES (?,?,?,?,'running',?)",
                       (run_id,scenario,label,ts,details))

    def end_experiment(self, run_id: str, ts: float, status: str = "complete", details: str = "") -> None:
        with self._lock, self._connection() as cx:
            cx.execute("UPDATE experiments SET ended_at=?,status=?,details=? WHERE run_id=?",
                       (ts,status,details,run_id))

    def insert_event(self, event: dict[str, Any]) -> None:
        with self._lock, self._connection() as cx:
            cx.execute("""INSERT INTO events(timestamp,event_type,file_path,dest_path,run_id,session_id,extension_changed)
                       VALUES (?,?,?,?,?,?,?)""",
                       (event['timestamp'],event['event_type'],event['file_path'],event.get('dest_path'),
                        event.get('run_id'),event['session_id'],int(bool(event.get('extension_changed')))))

    def insert_alert(self, alert: dict[str, Any]) -> None:
        with self._lock, self._connection() as cx:
            cx.execute("""INSERT INTO alerts(timestamp,session_id,run_id,level,reason,score,summary_json)
                       VALUES(?,?,?,?,?,?,?)""",
                       (alert['timestamp'],alert['session_id'],alert.get('run_id'),alert['level'],
                        alert['reason'],int(alert['score']),json.dumps(alert['summary'],sort_keys=True)))

    def recent_events(self, limit: int = 60) -> list[dict[str,Any]]:
        with self._lock, self._connection() as cx:
            return [dict(r) for r in cx.execute("SELECT * FROM events ORDER BY event_id DESC LIMIT ?", (limit,)).fetchall()]

    def recent_alerts(self, limit: int = 30) -> list[dict[str,Any]]:
        with self._lock, self._connection() as cx:
            return [dict(r) for r in cx.execute("SELECT * FROM alerts ORDER BY alert_id DESC LIMIT ?", (limit,)).fetchall()]

    def recent_experiments(self, limit: int = 40) -> list[dict[str,Any]]:
        with self._lock, self._connection() as cx:
            return [dict(r) for r in cx.execute("SELECT * FROM experiments ORDER BY started_at DESC LIMIT ?", (limit,)).fetchall()]

    def counts(self) -> tuple[int,int,int]:
        with self._lock, self._connection() as cx:
            a = cx.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            b = cx.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
            c = cx.execute("SELECT COUNT(*) FROM experiments WHERE status='complete'").fetchone()[0]
        return a,b,c

    def all_experiment_events(self, run_id: str) -> list[dict[str,Any]]:
        with self._lock, self._connection() as cx:
            return [dict(r) for r in cx.execute("SELECT * FROM events WHERE run_id=? ORDER BY timestamp,event_id", (run_id,))]

    def all_experiments(self) -> list[dict[str,Any]]:
        with self._lock, self._connection() as cx:
            return [dict(r) for r in cx.execute("SELECT * FROM experiments ORDER BY started_at")]

    def all_alerts_for_run(self, run_id: str) -> list[dict[str,Any]]:
        with self._lock, self._connection() as cx:
            return [dict(r) for r in cx.execute("SELECT * FROM alerts WHERE run_id=? ORDER BY timestamp", (run_id,))]
