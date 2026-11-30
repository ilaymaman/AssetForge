"""SQLite storage with versioned migrations."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            created_at REAL NOT NULL
        );
        CREATE TABLE jobs (
            id TEXT PRIMARY KEY,
            project TEXT NOT NULL,
            prompt TEXT NOT NULL,
            style TEXT NOT NULL,
            export_target TEXT NOT NULL,
            status TEXT NOT NULL,          -- queued | running | succeeded | failed | canceled
            stage TEXT,
            stages TEXT NOT NULL DEFAULT '{}',
            error TEXT,
            spec TEXT,
            asset_id TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE TABLE job_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL REFERENCES jobs(id),
            ts REAL NOT NULL,
            level TEXT NOT NULL,
            message TEXT NOT NULL
        );
        CREATE INDEX idx_job_logs_job ON job_logs(job_id);
        CREATE TABLE assets (
            id TEXT PRIMARY KEY,
            project TEXT NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            style TEXT NOT NULL,
            prompt TEXT NOT NULL,
            export_target TEXT NOT NULL,
            current_version INTEGER NOT NULL,
            favorite INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL
        );
        CREATE TABLE asset_versions (
            asset_id TEXT NOT NULL REFERENCES assets(id),
            version INTEGER NOT NULL,
            job_id TEXT,
            dir TEXT NOT NULL,
            spec TEXT NOT NULL,
            report TEXT NOT NULL,
            created_at REAL NOT NULL,
            PRIMARY KEY (asset_id, version)
        );
        """,
    ),
    (
        2,
        """
        ALTER TABLE jobs ADD COLUMN provider TEXT NOT NULL DEFAULT 'rule-based';
        ALTER TABLE jobs ADD COLUMN meta TEXT NOT NULL DEFAULT '{}';
        """,
    ),
    (
        3,
        """
        ALTER TABLE assets ADD COLUMN status TEXT NOT NULL DEFAULT 'draft';
        ALTER TABLE assets ADD COLUMN feedback TEXT;
        ALTER TABLE assets ADD COLUMN parent_id TEXT;
        ALTER TABLE assets ADD COLUMN variant TEXT;
        ALTER TABLE assets ADD COLUMN collection TEXT;
        ALTER TABLE assets ADD COLUMN tags TEXT NOT NULL DEFAULT '[]';
        ALTER TABLE asset_versions ADD COLUMN review TEXT;
        ALTER TABLE asset_versions ADD COLUMN kind TEXT NOT NULL DEFAULT 'generate';
        ALTER TABLE asset_versions ADD COLUMN change_summary TEXT;
        ALTER TABLE jobs ADD COLUMN kind TEXT NOT NULL DEFAULT 'generate';
        """,
    ),
    (
        4,
        """
        ALTER TABLE projects ADD COLUMN art_direction TEXT NOT NULL DEFAULT '{}';
        """,
    ),
    (
        5,
        """
        CREATE TABLE IF NOT EXISTS agent_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT, agent_id TEXT NOT NULL, job_id TEXT, action TEXT NOT NULL, provider TEXT,
            ok INTEGER NOT NULL, seconds REAL, error TEXT, ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_agent_activity ON agent_activity(agent_id, ts);
        """,
    ),
    (
        7,
        """
        CREATE TABLE IF NOT EXISTS knowledge (
            id TEXT PRIMARY KEY, scope TEXT NOT NULL, type TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '[]', categories TEXT NOT NULL DEFAULT '[]', styles TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL DEFAULT 'active', source TEXT NOT NULL DEFAULT 'user', version INTEGER NOT NULL DEFAULT 1,
            meta TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL, updated_at REAL NOT NULL
        );
        """,
    ),
    (
        8,
        """
        CREATE TABLE IF NOT EXISTS roblox_plugins (
            id TEXT PRIMARY KEY, label TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, created_at REAL NOT NULL,
            last_seen REAL, revoked INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS roblox_uploads (
            id TEXT PRIMARY KEY, asset_id TEXT NOT NULL, version INTEGER NOT NULL, display_name TEXT NOT NULL,
            status TEXT NOT NULL, source TEXT NOT NULL, requested_at REAL NOT NULL, decided_at REAL,
            operation_id TEXT, roblox_asset_id TEXT, moderation TEXT, error TEXT
        );
        """,
    ),
    (
        6,
        """
        CREATE TABLE IF NOT EXISTS workflows (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', graph TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL, updated_at REAL NOT NULL
        );
        """,
    ),
    (
        9,
        """
        CREATE TABLE IF NOT EXISTS ai_usage (
            id TEXT PRIMARY KEY, ts REAL NOT NULL, provider TEXT NOT NULL, model TEXT, purpose TEXT NOT NULL, agent TEXT,
            job_id TEXT, ok INTEGER NOT NULL DEFAULT 1, duration_ms INTEGER NOT NULL DEFAULT 0,
            input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0, cached_tokens INTEGER NOT NULL DEFAULT 0,
            cost_usd REAL, cost_kind TEXT NOT NULL, error TEXT
        );
        CREATE INDEX IF NOT EXISTS ai_usage_ts ON ai_usage(ts);
        CREATE INDEX IF NOT EXISTS ai_usage_job ON ai_usage(job_id);
        """,
    ),
]


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self.migrate()

    def migrate(self) -> int:
        with self._lock:
            self._conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at REAL)")
            done = {r[0] for r in self._conn.execute("SELECT version FROM schema_migrations")}
            for version, sql in MIGRATIONS:
                if version in done:
                    continue
                self._conn.execute("BEGIN")
                try:
                    for statement in _split(sql):
                        self._conn.execute(statement)
                    self._conn.execute("INSERT INTO schema_migrations VALUES (?, ?)", (version, time.time()))
                    self._conn.execute("COMMIT")
                except Exception:
                    self._conn.execute("ROLLBACK")
                    raise
            return max((v for v, _ in MIGRATIONS), default=0)

    def schema_version(self) -> int:
        row = self.one("SELECT MAX(version) AS v FROM schema_migrations")
        return int(row["v"] or 0) if row else 0

    def execute(self, sql: str, params: tuple | dict = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, params)

    def one(self, sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    def all(self, sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    # settings helpers
    def get_setting(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM settings WHERE key = ?", (key,))
        return json.loads(row["value"]) if row else default

    def set_setting(self, key: str, value: Any) -> None:
        self.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def _split(sql: str) -> list[str]:
    return [s.strip() for s in sql.split(";") if s.strip()]
