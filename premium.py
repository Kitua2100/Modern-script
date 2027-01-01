#!/usr/bin/env python3
"""Premium and trial subscription management with managed SSH lifecycle."""
import os
import getpass
import re
import sqlite3
import stat
import subprocess
import time
from pathlib import Path
from datetime import date, datetime, time as midnight_time, timedelta, timezone
from contextlib import closing

def require_trusted_checkout():
    """Refuse to import repository modules from a user-writable checkout."""
    script = Path(__file__).resolve(strict=True)
    checkout = script.parent
    current = checkout
    while True:
        info = current.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022):
            raise SystemExit(
                "Premium management must run from a root-owned checkout "
                "with no group/world-writable paths."
            )
        if current == Path("/"):
            break
        current = current.parent

    for root, directories, files in os.walk(checkout, followlinks=False):
        for name in directories + files:
            path = Path(root) / name
            info = path.lstat()
            if (stat.S_ISLNK(info.st_mode) or info.st_uid != 0
                    or info.st_mode & 0o022):
                raise SystemExit(
                    f"Unsafe repository entry; refusing root execution: {path}"
                )


def show(rows):
    print("Username | Protocol | Type | Expiry (UTC) | Status")
    for name, protocol, kind, expiry, status in rows:
        print(name, protocol, kind, datetime.fromtimestamp(expiry, timezone.utc).isoformat(), status, sep=" | ")

def premium_expiry(value, start):
    """Return an expiry timestamp from a duration or an inclusive UTC date."""
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        day = date.fromisoformat(value) + timedelta(days=1)
        expiry = int(datetime.combine(day, midnight_time.min, tzinfo=timezone.utc).timestamp())
        if not start < expiry <= start + 3650 * 86400:
            raise ValueError("Expiry date must extend validity by no more than 3650 days")
        return expiry
    days = int(value)
    if not 1 <= days <= 3650:
        raise ValueError("Invalid duration")
    return start + days * 86400


def ask_expiry(start):
    return premium_expiry(input("Validity in days (1-3650) or last valid UTC date (YYYY-MM-DD): ").strip(), start)

def menu(db):
    from lib.accounts import create_account, list_accounts, change_account, search_accounts, expire_accounts
    from lib.admin_views import dashboard_counts
    from lib.ssh_inspect import inspect_identity
    from lib.ssh_passwords import create_password_account, suspend_account, reactivate_account, update_expiry, delete_account, reconcile_accounts, change_password
    from lib.readiness import show_readiness
    from lib.integration_report import integration_report
    from lib.protocol_runtime import (
        provision_protocol_account, reconcile_protocol,
        export_protocol_profile, remove_protocol_profile,
    )
    while True:
        print("\nFRANCIS TECHNOLOGIES KENYA — Premium management preview")
        print("Developer WhatsApp: +254717640862")
        print("SSH accounts use Linux usernames and passwords; SSH lifecycle actions affect the host.")
        print("1 Create premium\n2 Create trial\n3 Renew\n4 Activate\n5 Suspend\n6 Delete\n7 List\n8 Search\n9 Expired\n10 Process expiry\n11 Subscription statistics\n12 Inspect SSH identity\n13 Dependency readiness\n14 Integration report\n15 Xray client links\n16 Change SSH password\n0 Return")
        try:
            choice = input("Select: ").strip()
            if choice == "0":
                return
            if choice in ("1", "2"):
                name = input("Username: ").strip()
                protocol = input("Protocol (ssh/wireguard/shadowsocks/vmess/vless/trojan): ").strip().lower()
                if protocol not in ("ssh", "wireguard", "shadowsocks", "vmess", "vless", "trojan"):
                    raise ValueError("SSH, WireGuard, Shadowsocks and Xray WebSocket protocols are available when their services are installed. OpenVPN panel lifecycle is not ready.")
                if choice == "1":
                    expires_at = ask_expiry(int(time.time()))
                else:
                    minutes = int(input("Trial minutes (1-1440): "))
                    if not 1 <= minutes <= 1440:
                        raise ValueError("Invalid trial duration")
                    expires_at = int(time.time()) + minutes * 60
                create_account(db, name, protocol, "premium" if choice == "1" else "trial", expires_at)
                if protocol == "ssh":
                    try:
                        password = getpass.getpass("Set SSH password (12-256 characters): ")
                        confirm = getpass.getpass("Confirm SSH password: ")
                        if password != confirm:
                            raise ValueError("Passwords do not match")
                        create_password_account(db, name, password)
                        with db:
                            db.execute("UPDATE accounts SET enabled=1 WHERE username=?", (name,))
                            db.execute("INSERT INTO account_audit(username, action, occurred_at) VALUES (?, 'create_ssh', ?)", (name, int(time.time())))
                        reactivate_account(db, name)
                        print("SSH account created and enabled. Login username:", "msvpn_" + name)
                    except BaseException:
                        if db.execute("SELECT 1 FROM ssh_ownership WHERE username=?", (name,)).fetchone():
                            try:
                                delete_account(db, name)
                            except Exception:
                                # Keep the subscription disabled so reconciliation fails closed.
                                with db:
                                    db.execute("UPDATE accounts SET enabled=0 WHERE username=?", (name,))
                        else:
                            with db:
                                db.execute("DELETE FROM accounts WHERE username=?", (name,))
                        raise
                elif protocol in ("wireguard", "shadowsocks", "vmess", "vless", "trojan"):
                    try:
                        provision_protocol_account(db, protocol, name)
                        change_account(db, name, "activate")
                        reconcile_protocol(protocol)
                        profile = export_protocol_profile(protocol, name)
                        print(protocol.capitalize(), "account provisioned and active.")
                        print("Private client profile:", profile)
                    except BaseException:
                        with db:
                            db.execute("UPDATE accounts SET enabled=0 WHERE username=?", (name,))
                        try:
                            reconcile_protocol(protocol, required=False)
                        except Exception:
                            pass
                        try:
                            remove_protocol_profile(protocol, name)
                        except Exception:
                            pass
                        raise
            elif choice in ("3", "4", "5", "6"):
                name = input("Username: ").strip()
                action = {"3":"renew","4":"activate","5":"deactivate","6":"delete"}[choice]
                expiry = None
                if action == "renew":
                    row = db.execute("SELECT expires_at FROM accounts WHERE username=?", (name,)).fetchone()
                    if row is None:
                        raise ValueError("Account not found")
                    expiry = ask_expiry(max(int(time.time()), row[0]))
                if action == "delete" and input("Type DELETE to confirm: ") != "DELETE":
                    continue
                protocol_row = db.execute("SELECT protocol, enabled FROM accounts WHERE username=?", (name,)).fetchone()
                if protocol_row is None:
                    raise ValueError("Account not found")
                if protocol_row[0] in ("wireguard", "shadowsocks", "vmess", "vless", "trojan"):
                    protocol = protocol_row[0]
                    if action == "activate":
                        try:
                            provision_protocol_account(db, protocol, name)
                            change_account(db, name, action, expiry)
                            reconcile_protocol(protocol)
                            profile = export_protocol_profile(protocol, name)
                            print(protocol.capitalize(), "account reactivated. Private client profile:", profile)
                        except BaseException:
                            with db:
                                db.execute("UPDATE accounts SET enabled=0 WHERE username=?", (name,))
                            try:
                                reconcile_protocol(protocol, required=False)
                            except Exception:
                                pass
                            raise
                    else:
                        change_account(db, name, action, expiry)
                        try:
                            reconcile_protocol(protocol)
                        finally:
                            if action in ("deactivate", "delete"):
                                remove_protocol_profile(protocol, name)
                        print(protocol.capitalize(), "account", action + "d and service reconciliation requested.")
                    continue
                if protocol_row[0] != "ssh":
                    raise ValueError("This protocol does not yet have an automated account lifecycle adapter.")
                if protocol_row[0] == "ssh":
                    if action == "renew":
                        update_expiry(db, name, expiry)
                    elif action == "activate":
                        pass
                    elif action == "deactivate":
                        signaled = suspend_account(db, name)
                        print("Disconnected SSH workers:", signaled)
                    elif action == "delete":
                        delete_account(db, name)
                        with db:
                            db.execute("INSERT INTO account_audit(username, action, occurred_at) VALUES (?, 'delete_ssh', ?)", (name, int(time.time())))
                        print("Managed SSH Linux identity and subscription deleted.")
                        continue
                change_account(db, name, action, expiry)
                if protocol_row[0] == "ssh" and (action == "activate" or (action == "renew" and protocol_row[1] == 1)):
                    reactivate_account(db, name)
                print("SSH host access and subscription updated." if protocol_row[0] == "ssh" else "Subscription metadata updated; protocol access unchanged.")
            elif choice == "7":
                show(list_accounts(db))
            elif choice == "8":
                show(search_accounts(db, input("Search username: ")))
            elif choice == "9":
                show([row for row in list_accounts(db) if row[-1] == "expired"])
            elif choice == "10":
                now = int(time.time())
                expired = db.execute(
                    "SELECT username, protocol FROM accounts WHERE enabled=1 AND expires_at<=?",
                    (now,),
                ).fetchall()
                print("Expired records disabled:", expire_accounts(db))
                locked, skipped, disconnected = reconcile_accounts(db)
                print(f"SSH accounts locked: {locked}; workers disconnected: {disconnected}")
                for expired_name, expired_protocol in expired:
                    if expired_protocol in ("wireguard", "shadowsocks", "vmess", "vless", "trojan"):
                        try:
                            reconcile_protocol(expired_protocol, required=False)
                            remove_protocol_profile(expired_protocol, expired_name)
                        except Exception as exc:
                            print(f"WARNING: {expired_protocol} expiry enforcement for {expired_name} needs attention: {exc}")
                if skipped:
                    print("SSH accounts requiring ownership review:", ", ".join(skipped))
                for protocol in ("wireguard", "shadowsocks", "vmess", "vless", "trojan"):
                    try:
                        if reconcile_protocol(protocol, required=False):
                            print(protocol.capitalize(), "accounts reconciled.")
                    except RuntimeError as exc:
                        print(protocol.capitalize(), "reconciliation failed:", exc)
            elif choice == "11":
                print("Desired subscription states:", dashboard_counts(db, int(time.time())))
            elif choice == "12":
                print(inspect_identity(input("Username: ").strip()))
            elif choice == "13":
                show_readiness()
            elif choice == "14":
                print(integration_report(db))
            elif choice == "15":
                protocol = input("Xray protocol (vmess/vless/trojan): ").strip().lower()
                if protocol not in ("vmess", "vless", "trojan"):
                    raise ValueError("Select vmess, vless or trojan.")
                username = input("Username: ").strip()
                profile = export_protocol_profile(protocol, username)
                print("Private Xray client link exported to:", profile)
            elif choice == "16":
                from lib.ssh_passwords import change_password
                name = input("Username: ").strip()
                password = getpass.getpass("New SSH password: ")
                confirm = getpass.getpass("Confirm new SSH password: ")
                if password != confirm:
                    raise ValueError("Passwords do not match")
                change_password(db, name, password)
                with db:
                    db.execute("INSERT INTO account_audit(username, action, occurred_at) VALUES (?, 'password_change', ?)", (name, int(time.time())))
                print("SSH password changed.")
            else:
                print("Invalid selection")
        except (ValueError, sqlite3.Error, OverflowError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
            print("Operation failed:", exc)
        except (EOFError, KeyboardInterrupt):
            return

def main():
    if os.geteuid() != 0:
        raise SystemExit("Run the shared subscription panel with sudo -H so it uses the administrator database.")
    require_trusted_checkout()
    from lib.database import initialize_all
    from lib.database_path import prepare_database
    path = prepare_database()
    with closing(sqlite3.connect(path)) as db:
        initialize_all(db)
        menu(db)

if __name__ == "__main__":
    main()
