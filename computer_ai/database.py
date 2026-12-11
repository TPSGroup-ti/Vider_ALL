from __future__ import annotations
import sqlite3
from pathlib import Path

class Database:
    def __init__(self, path: str = "data/computer_ai.sqlite3"):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        return conn
    def initialize(self):
        with self.connect() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
              user_id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
              email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
              api_key_hash TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL,
              is_active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS vms (
              vm_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(user_id),
              name TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'stopped',
              provider_instance_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_vms_owner ON vms(user_id);
            CREATE TABLE IF NOT EXISTS audit_log (
              event_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, vm_id TEXT,
              action TEXT NOT NULL, outcome TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS cloud_connections (
              user_id TEXT PRIMARY KEY REFERENCES users(user_id),
              provider TEXT NOT NULL, connected_at TEXT NOT NULL
            );
            """)
