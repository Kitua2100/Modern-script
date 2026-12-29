#!/usr/bin/env python3
"""Local subscription management preview; no VPN access is provisioned."""
import os
import re
import sqlite3
import time
from datetime import date, datetime, time as midnight_time, timedelta, timezone
from contextlib import closing
from pathlib import Path
import stat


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


if os.geteuid() != 0:
    raise SystemExit("Run the shared subscription panel with sudo -H.")
require_trusted_checkout()

from lib.accounts import initialize, create_account, list_accounts, change_account, search_accounts, expire_accounts

from lib.database import initialize_all
from lib.admin_views import dashboard_counts
from lib.ssh_inspect import inspect_identity
from lib.readiness import show_readiness
from lib.integration_report import integration_report
from lib.vmess_accounts import ensure_credential, connection_link
from lib.database_path import prepare_database

def show(rows):
    print("Username | Protocol | Type | Expiry (UTC) | Desired status")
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
                    expires_at = ask_expiry(int(time.time()))
                else:
                    minutes = int(input("Trial minutes (1-1440): "))
                    if not 1 <= minutes <= 1440:
                        raise ValueError("Invalid trial duration")
                    expires_at = int(time.time()) + minutes * 60
                create_account(db, name, protocol, "premium" if choice == "1" else "trial", expires_at)
                print("Disabled subscription record created.")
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
    if os.geteuid() != 0:
        raise SystemExit("Run the shared subscription panel with sudo -H so it uses the administrator database.")
    path = prepare_database()
    with closing(sqlite3.connect(path)) as db:
        initialize_all(db)
        menu(db)

if __name__ == "__main__":
    main()
