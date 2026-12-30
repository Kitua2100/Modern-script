"""Password-based SSH account provisioning and lifecycle enforcement.

Passwords are accepted only in memory and passed to chpasswd over stdin.
They are never written to the subscription database, audit trail, argv, or logs.
"""
from datetime import datetime, timedelta
import grp
import os
import subprocess
import time

from lib.ssh_inspect import inspect_identity
from lib.ssh_ownership import initialize_ownership, register_created_identity, require_owned_identity
from lib.ssh_policy import MANAGED_GROUP, system_username, validate_subscription
from lib.ssh_sessions import disconnect_workers

SHELL = "/usr/sbin/nologin"
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256


def validate_password(password):
    if not isinstance(password, str) or not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError("Password must contain 12-256 characters")
    if any(char in password for char in ("\x00", "\n", "\r", ":")):
        raise ValueError("Password contains unsupported characters")
    return password


def _root():
    if os.geteuid() != 0:
        raise PermissionError("SSH account management requires root")


def _owned(db, username):
    identity = inspect_identity(username)
    name = require_owned_identity(db, username, identity)
    return name, identity


def _run(args, *, input_text=None):
    return subprocess.run(args, input=input_text, text=True, check=True, timeout=30,
                          stdin=None if input_text is not None else subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _is_locked(username):
    result = _run(["/usr/sbin/passwd", "-S", username])
    fields = result.stdout.split()
    if len(fields) < 2 or fields[1] not in ("L", "P", "NP"):
        raise RuntimeError("Could not determine SSH password lock state")
    return fields[1] in ("L", "NP")


def create_password_account(db, username, password):
    """Create a restricted Linux user and install its password."""
    _root()
    password = validate_password(password)
    name = system_username(username)
    initialize_ownership(db)
    row = db.execute("SELECT protocol, expires_at FROM accounts WHERE username=?", (username,)).fetchone()
    if row is None or row[0] != "ssh" or row[1] <= int(time.time()):
        raise ValueError("A current SSH subscription is required")
    if db.execute("SELECT 1 FROM ssh_ownership WHERE username=?", (username,)).fetchone():
        raise ValueError("Managed SSH identity already exists")
    if inspect_identity(username)["status"] != "absent":
        raise ValueError("Existing Linux identity will not be adopted")
    group = grp.getgrnam(MANAGED_GROUP)
    if group.gr_mem:
        raise ValueError("Dedicated SSH group must have no explicit members")
    if not os.path.isfile(SHELL):
        raise RuntimeError("Restricted shell unavailable")
    subprocess.run(["/usr/sbin/useradd", "--no-create-home", "--home-dir", "/nonexistent",
                    "--gid", MANAGED_GROUP, "--shell", SHELL, "--password", "!", name],
                   check=True, timeout=30, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        identity = inspect_identity(username)
        register_created_identity(db, username, identity)
        _run(["/usr/sbin/chpasswd"], input_text=f"{name}:{password}\n")
        # chpasswd may unlock a previously locked hash; immediately re-lock
        # until ownership and expiry are fully configured.
        _run(["/usr/sbin/passwd", "-l", name])
        shadow_expiry = datetime.fromtimestamp(row[1]).date() + timedelta(days=1)
        _run(["/usr/sbin/chage", "--expiredate", shadow_expiry.isoformat(), name])
        # Keep the account locked until the caller commits enabled=1 and
        # explicitly calls reactivate_account. This avoids a login window
        # while the subscription is still disabled in SQLite.
        return identity
    except BaseException:
        # Remove only this newly-created identity. Keep ownership if cleanup
        # cannot remove it so the reconciler can still lock it safely.
        try:
            _run(["/usr/sbin/passwd", "-l", name])
        except Exception:
            pass
        removed = False
        try:
            _run(["/usr/sbin/userdel", name])
            removed = True
        except Exception:
            pass
        if removed:
            with db:
                db.execute("DELETE FROM ssh_ownership WHERE username=?", (username,))
        raise


def change_password(db, username, password):
    _root()
    password = validate_password(password)
    name, _ = _owned(db, username)
    row = db.execute("SELECT protocol, enabled, expires_at FROM accounts WHERE username=?", (username,)).fetchone()
    if row is None or row[0] != "ssh":
        raise ValueError("SSH subscription not found")
    must_remain_locked = row[1] != 1 or row[2] <= int(time.time()) or _is_locked(name)
    _run(["/usr/sbin/chpasswd"], input_text=f"{name}:{password}\n")
    if must_remain_locked:
        _run(["/usr/sbin/passwd", "-l", name])

def suspend_account(db, username):
    _root()
    name, identity = _owned(db, username)
    if not _is_locked(name):
        _run(["/usr/sbin/passwd", "-l", name])
    disconnected = disconnect_workers({identity["uid"]})
    return disconnected


def reactivate_account(db, username, now=None):
    _root()
    name, _ = _owned(db, username)
    row = db.execute("SELECT protocol, enabled, expires_at FROM accounts WHERE username=?", (username,)).fetchone()
    if row is None:
        raise ValueError("Subscription not found")
    validate_subscription(row[0], row[1], row[2], now=now)
    if _is_locked(name):
        _run(["/usr/sbin/passwd", "-u", name])


def update_expiry(db, username, expires_at):
    _root()
    name, _ = _owned(db, username)
    if type(expires_at) is not int or expires_at <= int(time.time()):
        raise ValueError("Expiry must be in the future")
    # Shadow expiry is a coarse safety net; the reconciler enforces the exact
    # UTC timestamp and disconnects existing sessions at its next run.
    expiry_date = datetime.fromtimestamp(expires_at).date()
    shadow_date = (expiry_date + timedelta(days=1)).isoformat()
    _run(["/usr/sbin/chage", "--expiredate", shadow_date, name])


def delete_account(db, username):
    _root()
    name, identity = _owned(db, username)
    _run(["/usr/sbin/passwd", "-l", name])
    disconnect_workers({identity["uid"]})
    _run(["/usr/sbin/userdel", name])
    with db:
        db.execute("DELETE FROM ssh_ownership WHERE username=?", (username,))
        db.execute("DELETE FROM accounts WHERE username=?", (username,))


def reconcile_accounts(db, now=None):
    _root()
    now = int(time.time()) if now is None else int(now)
    rows = db.execute("""
        SELECT o.username FROM ssh_ownership o
        LEFT JOIN accounts a ON a.username=o.username
        WHERE a.username IS NULL OR a.protocol!='ssh' OR a.enabled=0 OR a.expires_at<=?
        ORDER BY o.username
    """, (now,)).fetchall()
    locked = 0
    skipped = []
    uids = set()
    for (username,) in rows:
        try:
            name, identity = _owned(db, username)
            if not _is_locked(name):
                _run(["/usr/sbin/passwd", "-l", name])
                locked += 1
            uids.add(identity["uid"])
        except (ValueError, FileNotFoundError, subprocess.SubprocessError, OSError):
            skipped.append(username)
    disconnected = disconnect_workers(uids)
    return locked, skipped, disconnected
