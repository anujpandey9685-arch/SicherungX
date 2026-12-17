"""Create the SQLite schema and seed a first admin account.

Run directly:  python database/db_init.py
"""
import os
import sqlite3
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from werkzeug.security import generate_password_hash  # noqa: E402
import config  # noqa: E402

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL,
    email         TEXT UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT DEFAULT 'employee',
    full_name     TEXT,
    created_at    DATETIME DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS devices (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER,
    device_id       TEXT UNIQUE,
    device_name     TEXT,
    ip_address      TEXT,
    os_info         TEXT,
    system_username TEXT,
    last_seen       DATETIME DEFAULT (datetime('now')),
    is_blocked      INTEGER DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp        DATETIME DEFAULT (datetime('now')),
    username         TEXT,
    device_id        TEXT,
    activity_type    TEXT,
    details          TEXT,
    files_accessed   INTEGER DEFAULT 0,
    data_transfer_mb REAL DEFAULT 0.0,
    risk_score       REAL DEFAULT 0.0,
    is_anomaly       INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS alerts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp     DATETIME DEFAULT (datetime('now')),
    username      TEXT,
    device_id     TEXT,
    activity_type TEXT,
    risk_score    REAL,
    alert_status  TEXT DEFAULT 'Triggered'
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp    DATETIME DEFAULT (datetime('now')),
    action       TEXT,
    performed_by TEXT,
    target       TEXT,
    details      TEXT
);

CREATE INDEX IF NOT EXISTS idx_logs_user ON activity_logs(username);
CREATE INDEX IF NOT EXISTS idx_logs_ts   ON activity_logs(timestamp);
"""


def init_db():
    os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    try:
        conn.executescript(SCHEMA)

        # Seed one admin only if the table is empty. Password comes from the
        # ADMIN_PASSWORD env var; if unset we create a random one and print it
        # once so no fixed default password ever ships.
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            import secrets
            admin_pw = os.getenv('ADMIN_PASSWORD') or secrets.token_urlsafe(12)
            conn.execute(
                "INSERT INTO users (username, email, password_hash, role, full_name) "
                "VALUES (?, ?, ?, ?, ?)",
                ('admin', 'admin@sicherungx.local',
                 generate_password_hash(admin_pw), 'admin', 'System Administrator'),
            )
            print("=" * 54)
            print("  Created admin account")
            print("  username: admin")
            print(f"  password: {admin_pw}")
            print("  (change it after first login)")
            print("=" * 54)

        conn.commit()
        print(f"Database ready at {config.DB_PATH}")
    finally:
        conn.close()


if __name__ == '__main__':
    init_db()
