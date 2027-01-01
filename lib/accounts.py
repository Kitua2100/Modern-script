"""Subscription metadata foundation. Does not provision VPN access."""
import sqlite3
import re
from datetime import datetime, timezone
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS account_audit (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL,
    action TEXT NOT NULL,
    occurred_at INTEGER NOT NULL
);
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
             WHEN protocol IN ('ssh','wireguard','shadowsocks','vmess','vless','trojan') THEN 'enabled (managed service)'
             ELSE 'enabled (metadata only)' END
        FROM accounts ORDER BY username
    """, (now,)).fetchall()

def change_account(db, username, action, expires_at=None):
    """Update subscription metadata after any required protocol enforcement."""
    now = int(datetime.now(timezone.utc).timestamp())
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT expires_at FROM accounts WHERE username=?", (username,)).fetchone()
        if row is None:
            raise ValueError("Account not found")
        if action == "activate":
            if row[0] <= now:
                raise ValueError("Renew expired account first")
            db.execute("UPDATE accounts SET enabled=1 WHERE username=?", (username,))
        elif action == "deactivate":
            db.execute("UPDATE accounts SET enabled=0 WHERE username=?", (username,))
        elif action == "renew":
            if type(expires_at) is not int or expires_at <= max(now, row[0]):
                raise ValueError("Renewal must extend expiry")
            db.execute("UPDATE accounts SET expires_at=? WHERE username=?", (expires_at, username))
        elif action == "delete":
            db.execute("DELETE FROM accounts WHERE username=?", (username,))
        else:
            raise ValueError("Unknown action")
        db.execute("INSERT INTO account_audit(username, action, occurred_at) VALUES (?, ?, ?)",
                   (username, action, now))

def expire_accounts(db):
    now = int(datetime.now(timezone.utc).timestamp())
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO account_audit(username, action, occurred_at) SELECT username, 'expire', ? FROM accounts WHERE enabled=1 AND expires_at<=?", (now, now))
        return db.execute("UPDATE accounts SET enabled=0 WHERE enabled=1 AND expires_at<=?", (now,)).rowcount

def search_accounts(db, username):
    return [row for row in list_accounts(db) if username.casefold() in row[0].casefold()]
