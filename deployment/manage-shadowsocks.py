#!/usr/bin/env python3
"""Provision and export per-account Shadowsocks credentials."""
import argparse
import base64
import ipaddress
import os
import re
import sqlite3
import stat
from pathlib import Path
from urllib.parse import quote
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.database_path import database_path, validate_database_file
from lib.shadowsocks_accounts import ensure_shadowsocks_credential, active_shadowsocks_clients

SETTINGS = Path("/etc/modern-shadowsocks/server.env")

def endpoint_host():
    info = SETTINGS.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("server.env must be root-owned mode 0600")
    values = {}
    for line in SETTINGS.read_text(encoding="ascii").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "ENDPOINT_HOST":
            values[key.strip()] = value.strip()
    host = values.get("ENDPOINT_HOST", "")
    if not host or any(ch in host for ch in " \\t\\r\\n;$`"):
        raise ValueError("Set ENDPOINT_HOST in /etc/modern-shadowsocks/server.env")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\\.)+[A-Za-z]{2,63}", host):
            raise ValueError("Endpoint must be a DNS hostname or IP address")
        return host
    return "[" + str(address) + "]" if address.version == 6 else str(address)

def issue(username):
    database = database_path()
    validate_database_file(database)
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA foreign_keys=ON")
        password, port = ensure_shadowsocks_credential(db, username)
    print("Shadowsocks credential provisioned on port " + str(port) + ". Export the link securely.")

def export_link(username, output):
    database = database_path()
    validate_database_file(database)
    with sqlite3.connect(database) as db:
        rows = {name: (password, port) for name,password,port in active_shadowsocks_clients(db)}
    if username not in rows:
        raise ValueError("Active, unexpired Shadowsocks subscription required")
    password, port = rows[username]
    host = endpoint_host()
    payload = base64.urlsafe_b64encode(("aes-256-gcm:" + password + "@" + host + ":" + str(port)).encode()).decode().rstrip("=")
    link = "ss://" + payload + "#" + quote(username)
    path = Path(output)
    if not path.is_absolute() or path.exists() or path.is_symlink():
        raise ValueError("Output must be a new absolute path")
    parent = path.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or stat.S_IMODE(parent.st_mode) & 0o077:
        raise PermissionError("Output directory must be root-owned and private")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write(link + "\\n")
        stream.flush()
        os.fsync(stream.fileno())
    print("Private Shadowsocks link written with mode 0600: " + str(path))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("issue")
    create.add_argument("username")
    export = sub.add_parser("export")
    export.add_argument("username")
    export.add_argument("--output", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run as administrator")
    try:
        if args.action == "issue":
            issue(args.username)
        else:
            export_link(args.username, args.output)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
