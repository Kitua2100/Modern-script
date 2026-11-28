#!/usr/bin/env python3
"""Local subscription management preview; no VPN access is provisioned."""
import os
import sqlite3
import time
from pathlib import Path
from datetime import datetime, timezone
from contextlib import closing
from lib.accounts import initialize, create_account, list_accounts, change_account, search_accounts, expire_accounts

from lib.database import initialize_all
from lib.admin_views import dashboard_counts
from lib.ssh_inspect import inspect_identity
from lib.readiness import show_readiness
from lib.integration_report import integration_report
from lib.vmess_accounts import ensure_credential, connection_link

def show(rows):
    print("Username | Protocol | Type | Expiry (UTC) | Desired status")
    for name, protocol, kind, expiry, status in rows:
        print(name, protocol, kind, datetime.fromtimestamp(expiry, timezone.utc).isoformat(), status, sep=" | ")

def duration():
    days = int(input("Validity in days (1-3650): "))
    if not 1 <= days <= 3650:
        raise ValueError("Invalid duration")
    return days * 86400

def menu(db):
    while True:
        print("\nFRANCIS TECHNOLOGIES KENYA — Premium management preview")
        print("Developer WhatsApp: +254717640862")
        print("Metadata only; no live VPN access is changed.")
        print("1 Create premium\n2 Create trial\n3 Renew\n4 Activate\n5 Deactivate\n6 Delete\n7 List\n8 Search\n9 Expired\n10 Process expiry\n11 Subscription statistics\n12 Inspect SSH identity\n13 Dependency readiness\n14 Integration report\n15 Generate VMess link\n0 Return")
        try:
            choice = input("Select: ").strip()
            if choice == "0":
                return
            if choice in ("1", "2"):
                name = input("Username: ").strip()
                protocol = input("Protocol (ssh/openvpn/vmess/vless/trojan/shadowsocks/wireguard): ").strip()
                if choice == "1":
                    seconds = duration()
                else:
                    minutes = int(input("Trial minutes (1-1440): "))
                    if not 1 <= minutes <= 1440:
                        raise ValueError("Invalid trial duration")
                    seconds = minutes * 60
                create_account(db, name, protocol, "premium" if choice == "1" else "trial", int(time.time()) + seconds)
                print("Disabled subscription record created.")
            elif choice in ("3", "4", "5", "6"):
                name = input("Username: ").strip()
                action = {"3":"renew","4":"activate","5":"deactivate","6":"delete"}[choice]
                expiry = None
                if action == "renew":
                    row = db.execute("SELECT expires_at FROM accounts WHERE username=?", (name,)).fetchone()
                    if row is None:
                        raise ValueError("Account not found")
                    expiry = max(int(time.time()), row[0]) + duration()
                if action == "delete" and input("Type DELETE to confirm: ") != "DELETE":
                    continue
                change_account(db, name, action, expiry)
                print("Subscription record updated; VPN access unchanged.")
            elif choice == "7":
                show(list_accounts(db))
            elif choice == "8":
                show(search_accounts(db, input("Search username: ")))
            elif choice == "9":
                show([row for row in list_accounts(db) if row[-1] == "expired"])
            elif choice == "10":
                print("Expired records disabled:", expire_accounts(db))
            elif choice == "11":
                print("Desired subscription states:", dashboard_counts(db, int(time.time())))
            elif choice == "12":
                print(inspect_identity(input("Username: ").strip()))
            elif choice == "13":
                show_readiness()
            elif choice == "14":
                print(integration_report(db))
            elif choice == "15":
                name = input("Username: ").strip()
                domain = input("VPN domain: ").strip()
                ensure_credential(db, name)
                print("Private connection link (desired configuration only):")
                print(connection_link(db, name, domain))
            else:
                print("Invalid selection")
        except (ValueError, sqlite3.Error, OverflowError) as exc:
            print("Operation failed:", exc)
        except (EOFError, KeyboardInterrupt):
            return

def main():
    os.umask(0o077)
    directory = Path.home() / ".modern-script"
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077:
        raise SystemExit("Unsafe database directory permissions")
    path = directory / "accounts.db"
    if path.is_symlink() or (path.exists() and (path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077)):
        raise SystemExit("Unsafe database file permissions")
    with closing(sqlite3.connect(path)) as db:
        initialize_all(db)
        menu(db)

if __name__ == "__main__":
    main()
