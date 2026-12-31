"""Persistent Xray credentials and active-client selection.

This module manages credential records only. A service synchronizer must apply
the desired configuration and confirm the running daemon before access changes
are reported as enforced.
"""
import time

from lib.xray_config import new_credential

XRAY_PROTOCOLS = ("vless", "trojan")


def initialize_xray_accounts(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS xray_credentials (
            username TEXT PRIMARY KEY REFERENCES accounts(username) ON DELETE CASCADE,
            protocol TEXT NOT NULL CHECK(protocol IN ('vless', 'trojan')),
            credential TEXT NOT NULL UNIQUE
        )
    """)


def ensure_xray_credential(db, username):
    """Create or return a credential for an existing VLESS/Trojan account."""
    row = db.execute(
        "SELECT protocol FROM accounts WHERE username=?", (username,)
    ).fetchone()
    if row is None or row[0] not in XRAY_PROTOCOLS:
        raise ValueError("VLESS or Trojan subscription required")
    with db:
        db.execute(
            "INSERT OR IGNORE INTO xray_credentials(username, protocol, credential) "
            "VALUES (?, ?, ?)",
            (username, row[0], new_credential(row[0])),
        )
        stored = db.execute(
            "SELECT protocol, credential FROM xray_credentials WHERE username=?",
            (username,),
        ).fetchone()
    if stored is None or stored[0] != row[0]:
        raise RuntimeError("Credential registry is inconsistent")
    return stored[1]


def active_xray_clients(db, protocol, now=None):
    """Return active username/credential pairs for one protocol."""
    if protocol not in XRAY_PROTOCOLS:
        raise ValueError("Unsupported Xray protocol")
    now = int(time.time()) if now is None else now
    return db.execute(
        """
        SELECT a.username, c.credential
        FROM accounts AS a
        JOIN xray_credentials AS c ON c.username=a.username
        WHERE a.protocol=? AND c.protocol=?
          AND a.enabled=1 AND a.expires_at>?
        ORDER BY a.username
        """,
        (protocol, protocol, now),
    ).fetchall()


def desired_xray_clients(db, now=None):
    """Return protocol-keyed dictionaries for Xray config renderers."""
    now = int(time.time()) if now is None else now
    return {
        protocol: dict(active_xray_clients(db, protocol, now))
        for protocol in XRAY_PROTOCOLS
    }
