#!/usr/bin/env python3
"""Reconcile active Shadowsocks subscriptions into per-user services."""
import fcntl
import grp
import ipaddress
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.database_path import database_path, validate_database_file
from lib.shadowsocks_accounts import active_shadowsocks_clients, all_shadowsocks_accounts

ROOT = Path("/etc/modern-shadowsocks")
CLIENTS = ROOT / "clients"
SETTINGS = ROOT / "server.env"
GROUP = "modern-shadowsocks"
UNIT = "modern-shadowsocks@"

def systemctl(action, username):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", username):
        raise ValueError("Invalid Shadowsocks account name")
    subprocess.run(["/usr/bin/systemctl", action, UNIT + username + ".service"],
                   check=True, timeout=45, capture_output=True)

def atomic_write(path, data, gid):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        os.fchmod(fd, 0o640)
        os.fchown(fd, 0, gid)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def read_listen_address():
    info = SETTINGS.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("server.env must be a root-owned mode-0600 file")
    values = {}
    for line in SETTINGS.read_text(encoding="ascii").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "LISTEN_ADDRESS":
            values[key.strip()] = value.strip()
    try:
        address = ipaddress.ip_address(values.get("LISTEN_ADDRESS", ""))
    except ValueError:
        raise ValueError("Set LISTEN_ADDRESS to a local unicast IP address") from None
    if address.is_unspecified or address.is_multicast or address.is_link_local:
        raise ValueError("Select a specific unicast listener address")
    return str(address)

def main():
    if os.geteuid() != 0:
        raise SystemExit("Administrator required")
    info = ROOT.lstat()
    group = grp.getgrnam(GROUP)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_gid != group.gr_gid or stat.S_IMODE(info.st_mode) != 0o750:
        raise SystemExit("Unsafe Shadowsocks root; expected root:modern-shadowsocks mode 0750")
    subinfo = CLIENTS.lstat()
    if not stat.S_ISDIR(subinfo.st_mode) or subinfo.st_uid != 0 or subinfo.st_gid != group.gr_gid or stat.S_IMODE(subinfo.st_mode) != 0o750:
        raise SystemExit("Unsafe Shadowsocks clients directory; expected root:modern-shadowsocks mode 0750")
    listen = read_listen_address()
    database = database_path()
    validate_database_file(database)
    with sqlite3.connect(database) as db:
        active = {name: (password, port) for name,password,port in active_shadowsocks_clients(db)}
        known = {row[0] for row in all_shadowsocks_accounts(db)}
    units = subprocess.run(["/usr/bin/systemctl", "list-units", "--all", "--type=service", "--no-legend",
                            "modern-shadowsocks@*.service"], check=False, timeout=15, capture_output=True, text=True)
    if units.returncode != 0:
        raise RuntimeError("Cannot enumerate Shadowsocks service instances")
    managed = set(known)
    for line in units.stdout.splitlines():
        unit_name = line.split(maxsplit=1)[0] if line.split() else ""
        if unit_name.startswith(UNIT) and unit_name.endswith(".service"):
            managed.add(unit_name[len(UNIT):-len(".service")])
    managed.update(path.stem for path in CLIENTS.glob("*.json"))
    if (ROOT / "sync.lock").is_symlink():
        raise SystemExit("Refusing symlinked Shadowsocks lock file")
    with (ROOT / "sync.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for username in sorted(managed - set(active)):
            systemctl("stop", username)
            path = CLIENTS / (username + ".json")
            if path.is_symlink():
                continue
            if path.exists():
                file_info = path.lstat()
                if stat.S_ISREG(file_info.st_mode) and file_info.st_uid == 0:
                    path.unlink()
        for username, (password, port) in active.items():
            path = CLIENTS / (username + ".json")
            if path.is_symlink():
                raise SystemExit("Refusing symlinked Shadowsocks config for " + username)
            config = {"server": listen, "server_port": port, "password": password,
                      "method": "aes-256-gcm", "timeout": 300}
            data = (json.dumps(config, sort_keys=True, indent=2) + "\n").encode("ascii")
            changed = True
            if path.exists():
                old = path.lstat()
                if not stat.S_ISREG(old.st_mode) or old.st_uid != 0 or old.st_gid != group.gr_gid or stat.S_IMODE(old.st_mode) != 0o640:
                    raise SystemExit("Unsafe Shadowsocks config for " + username)
                changed = path.read_bytes() != data
            state = subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet", UNIT + username + ".service"],
                                   check=False, timeout=15, capture_output=True)
            if changed:
                atomic_write(path, data, group.gr_gid)
            if changed or state.returncode != 0:
                systemctl("restart" if state.returncode == 0 else "start", username)
        print("Shadowsocks services reconciled: " + str(len(active)) + " active.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        raise SystemExit("Shadowsocks reconciliation failed: " + str(exc))
