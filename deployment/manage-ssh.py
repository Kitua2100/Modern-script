#!/usr/bin/env python3
"""Manage password-authenticated, forwarding-only SSH accounts."""
import argparse
from contextlib import closing
import getpass
import os
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.accounts import change_account
from lib.ssh_config import candidate_config
from lib.database_path import database_path, validate_database_file
from lib.ssh_passwords import (
    change_password, delete_account, reactivate_account,
    reconcile_accounts, suspend_account,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("render-config", help="Print the OpenSSH Match block for review")
    actions.add_parser("reconcile", help="Lock expired, suspended, or deleted managed SSH accounts")
    for action in ("password", "suspend", "activate", "delete"):
        sub = actions.add_parser(action)
        sub.add_argument("username")
    args = parser.parse_args()
    if args.action == "render-config":
        print(candidate_config(), end="")
        return
    if os.geteuid() != 0:
        parser.exit(1, "Run SSH account management as root.\n")
    db_path = Path("/root/.modern-script/accounts.db")
    if db_path.is_symlink() or not db_path.is_file() or db_path.stat().st_uid != 0 or db_path.stat().st_mode & 0o077:
        parser.exit(1, "Unsafe or missing root subscription database.\n")
    try:
        with closing(sqlite3.connect(f"{db_path.as_uri()}?mode=rw", uri=True)) as db:
            if args.action == "reconcile":
                locked, skipped, disconnected = reconcile_accounts(db)
                print(f"Locked {locked} inactive SSH account(s); disconnected {disconnected} worker(s)")
                if skipped:
                    parser.exit(1, "Could not verify: " + ", ".join(skipped) + "\n")
            elif args.action == "password":
                password = getpass.getpass("New SSH password: ")
                confirm = getpass.getpass("Confirm new SSH password: ")
                if password != confirm:
                    raise ValueError("Passwords do not match")
                change_password(db, args.username, password)
                with db:
                    db.execute("INSERT INTO account_audit(username, action, occurred_at) VALUES (?, 'password_change', ?)",
                               (args.username, int(time.time())))
                print("SSH password updated.")
            elif args.action == "suspend":
                disconnected = suspend_account(db, args.username)
                change_account(db, args.username, "deactivate")
                print(f"SSH account suspended; disconnected {disconnected} worker(s).")
            elif args.action == "activate":
                change_account(db, args.username, "activate")
                reactivate_account(db, args.username)
                print("SSH account reactivated.")
            elif args.action == "delete":
                if input("Type DELETE to confirm: ") != "DELETE":
                    return
                delete_account(db, args.username)
                with db:
                    db.execute("INSERT INTO account_audit(username, action, occurred_at) VALUES (?, 'delete_ssh', ?)",
                               (args.username, int(time.time())))
                print("Managed SSH account deleted.")
    except (KeyError, OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        parser.exit(1, f"SSH operation failed: {exc}\n")


if __name__ == "__main__":
    main()
