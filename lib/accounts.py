"""Subscription metadata foundation. Does not provision VPN access."""
import sqlite3
import re
from datetime import datetime, timezone
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    username TEXT PRIMARY KEY,
    protocol TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('premium','trial')),
    expires_at INTEGER NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
    created_at INTEGER NOT NULL
);
"""

def initialize(db):
    db.executescript(SCHEMA)

def create_account(db, username, protocol, kind, expires_at):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", username):
        raise ValueError("Invalid username")
    if protocol not in {"ssh","openvpn","vmess","vless","trojan","shadowsocks","wireguard"}:
        raise ValueError("Unsupported protocol")
    now = int(datetime.now(timezone.utc).timestamp())
    if kind not in {"premium","trial"} or not isinstance(expires_at, int) or expires_at <= now:
        raise ValueError("Invalid subscription")
    with db:
        db.execute("INSERT INTO accounts VALUES (?, ?, ?, ?, 0, ?)",
                   (username, protocol, kind, expires_at, now))

def list_accounts(db):
    now = int(datetime.now(timezone.utc).timestamp())
    return db.execute("""
        SELECT username, protocol, kind, expires_at,
        CASE WHEN expires_at <= ? THEN 'expired'
             WHEN enabled = 0 THEN 'disabled'
             ELSE 'enabled (metadata only)' END
        FROM accounts ORDER BY username
    """, (now,)).fetchall()
