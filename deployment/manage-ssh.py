#!/usr/bin/env python3
"""Issue or revoke one restricted public key for a Modern-script SSH account."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import fcntl
import ipaddress
import os
from pathlib import Path
import pwd
import sqlite3
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.ssh_config import KEY_DIRECTORY, candidate_config
from lib.ssh_credentials import validate_ed25519_key
from lib.ssh_inspect import inspect_identity
from lib.ssh_ownership import require_owned_identity
from lib.ssh_policy import system_username, validate_subscription
from lib.ssh_provision import provision_locked
from lib.ssh_sessions import disconnect_workers
from lib.database_path import database_path, validate_database_file


def require_root_path(path, *, directory=False, private=False):
    info = path.lstat()
    valid_type = path.is_dir() if directory else path.is_file()
    if path.is_symlink() or not valid_type or info.st_uid != 0 or info.st_mode & (0o077 if private else 0o022):
        raise ValueError(f"Unsafe path ownership or permissions: {path}")


def key_line(public_key, address, port, expires_at):
    key, fingerprint = validate_ed25519_key(public_key)
    host = ipaddress.ip_address(address)
    if "%" in address or not 1 <= port <= 65535:
        raise ValueError("Use an unscoped IP address and port from 1 to 65535")
    host = f"[{host}]" if host.version == 6 else str(host)
    expiry = datetime.fromtimestamp(expires_at, timezone.utc).strftime("%Y%m%d%H%M%SZ")
    return f'restrict,port-forwarding,permitopen="{host}:{port}",expiry-time="{expiry}" {key}\n', fingerprint


def install_key(directory, target, line):
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        candidate = Path(staging) / "key"
        candidate.write_text(line, encoding="ascii")
        candidate.chmod(0o644)
        candidate.replace(target)


def reconcile_keys(db, directory, now):
    revoked = 0
    skipped = []
    inactive_uids = set()
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("""
            SELECT o.username FROM ssh_ownership AS o
            LEFT JOIN accounts AS a ON a.username = o.username
            WHERE a.username IS NULL OR a.protocol != 'ssh'
               OR a.enabled = 0 OR a.expires_at <= ?
            ORDER BY o.username
        """, (now,)).fetchall()
        for (username,) in rows:
            try:
                name = system_username(username)
                target = directory / name
                identity = inspect_identity(username)
                require_owned_identity(db, username, identity)
                inactive_uids.add(identity["uid"])
                if not target.exists() and not target.is_symlink():
                    continue
                require_root_path(target)
            except (ValueError, FileNotFoundError):
                skipped.append(username)
                continue
            target.unlink()
            revoked += 1
        signaled = disconnect_workers(inactive_uids)
    return revoked, skipped, signaled


def manage(args):
    if os.geteuid() != 0:
        raise PermissionError("Run issuance or revocation as root")
    directory = Path(KEY_DIRECTORY)
    for path in (directory.parent, directory):
        require_root_path(path, directory=True)
    db_path = database_path()
    require_root_path(db_path.parent, directory=True, private=True)
    validate_database_file(db_path)

    with closing(sqlite3.connect(f"{db_path.as_uri()}?mode=rw", uri=True)) as db:
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            if args.action == "reconcile":
                revoked, skipped, signaled = reconcile_keys(db, directory, int(time.time()))
                print(f"Removed {revoked} inactive SSH key(s); signaled {signaled} SSH worker(s)")
                if skipped:
                    raise ValueError(f"Skipped {len(skipped)} key(s) with unverified ownership")
                return
            name = system_username(args.username)
            target = directory / name
            identity = inspect_identity(args.username)
            if args.action == "revoke":
                require_owned_identity(db, args.username, identity)
                target.unlink(missing_ok=True)
                signaled = disconnect_workers({identity["uid"]})
                print(f"Key revoked for {name}; signaled {signaled} SSH worker(s)")
                return

            row = db.execute("SELECT protocol, enabled, expires_at FROM accounts WHERE username=?",
                             (args.username,)).fetchone()
            if row is None:
                raise ValueError("SSH subscription not found")
            validate_subscription(*row)
            public_key = sys.stdin.readline(4097).rstrip("\n")
            if sys.stdin.read(1):
                raise ValueError("Supply exactly one public key line")
            line, fingerprint = key_line(public_key, args.destination, args.port, row[2])

            if identity["status"] == "absent":
                if target.exists() or target.is_symlink():
                    raise ValueError("Stale key exists for absent identity")
                identity = provision_locked(db, args.username, confirmed=True)
            require_owned_identity(db, args.username, identity)
            with db:
                db.execute("BEGIN IMMEDIATE")
                current = db.execute("SELECT protocol, enabled, expires_at FROM accounts WHERE username=?",
                                     (args.username,)).fetchone()
                if current != row:
                    raise ValueError("Subscription changed during issuance. Retry.")
                validate_subscription(*current)
                install_key(directory, target, line)
            print(f"Installed key {fingerprint} for {name}")
        finally:
            os.close(descriptor)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("render-config", help="Show the OpenSSH Match block for review")
    issue = actions.add_parser("issue", help="Read one Ed25519 public key from stdin")
    issue.add_argument("username")
    issue.add_argument("destination", help="One permitted forwarding destination as an IP address")
    issue.add_argument("port", type=int)
    actions.add_parser("revoke", help="Remove the managed key").add_argument("username")
    actions.add_parser("reconcile", help="Remove keys for inactive managed SSH accounts")
    args = parser.parse_args()
    if args.action == "render-config":
        print(candidate_config(), end="")
        return
    try:
        manage(args)
    except (KeyError, OSError, ValueError, OverflowError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.exit(1, f"SSH operation failed: {exc}\n")


if __name__ == "__main__":
    main()
