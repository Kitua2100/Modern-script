"""Identify expired SSH identities requiring revocation."""
import time

def expired_ssh_accounts(db, now=None):
    now = int(time.time()) if now is None else now
    return db.execute(
        "SELECT username FROM accounts WHERE protocol = ? AND expires_at <= ? ORDER BY username",
        ("ssh", now),
    ).fetchall()
