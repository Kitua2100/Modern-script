#!/usr/bin/env python3
"""Publish active OpenVPN auth hashes and disconnect suspended/expired clients."""
import base64
import csv
import fcntl
import grp
import json
import os
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.database_path import database_path, validate_database_file
from lib.openvpn_accounts import active_openvpn_credentials

ROOT = Path("/run/modern-openvpn-auth")
SNAPSHOT = ROOT / "users.json"
SERVICES = (("modern-tcp", Path("/run/openvpn-server/modern-tcp.sock")),
            ("modern-udp", Path("/run/openvpn-server/modern-udp.sock")))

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

def service_active(instance):
    result = subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet",
                             "openvpn-server@" + instance + ".service"],
                            check=False, timeout=15, capture_output=True)
    return result.returncode == 0

def management_clients(path):
    info = path.lstat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("Unsafe OpenVPN management socket")
    names = set()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(5)
        connection.connect(str(path))
        stream = connection.makefile("rwb", buffering=0)
        stream.readline()
        stream.write(b"status 3\n")
        while True:
            line = stream.readline()
            if not line:
                raise RuntimeError("OpenVPN management status ended unexpectedly")
            if line.strip() == b"END":
                break
            try:
                row = next(csv.reader([line.decode("utf-8", errors="replace").strip()]))
            except csv.Error:
                continue
            if len(row) > 1 and row[0] == "CLIENT_LIST":
                names.add(row[1])
    return names

def disconnect_stale(path, active):
    names = management_clients(path)
    stale = sorted(name for name in names if name not in active)
    for name in stale:
        if not name or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in name):
            continue
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(5)
            connection.connect(str(path))
            stream = connection.makefile("rwb", buffering=0)
            stream.readline()
            stream.write(("kill " + name + "\n").encode("ascii"))
            response = stream.readline()
            if not response.startswith(b"SUCCESS:"):
                raise RuntimeError("OpenVPN failed to disconnect inactive client " + name)
    return len(stale)

def main():
    if os.geteuid() != 0:
        raise SystemExit("Administrator required")
    group = grp.getgrnam("openvpn-auth")
    info = ROOT.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_gid != group.gr_gid or stat.S_IMODE(info.st_mode) != 0o750:
        raise SystemExit("Unsafe OpenVPN auth runtime directory")
    database = database_path()
    validate_database_file(database)
    with sqlite3.connect(database) as db:
        rows = active_openvpn_credentials(db)
    users = {name: {"salt": base64.b64encode(salt).decode("ascii"),
                    "password_hash": base64.b64encode(digest).decode("ascii"),
                    "expires_at": expiry} for name,salt,digest,expiry in rows}
    data = (json.dumps({"format": 1, "users": users}, sort_keys=True, indent=2) + "\\n").encode("ascii")
    previous_users = {}
    if SNAPSHOT.is_symlink():
        raise SystemExit("Refusing symlinked OpenVPN auth snapshot")
    if SNAPSHOT.exists():
        previous_info = SNAPSHOT.lstat()
        if not stat.S_ISREG(previous_info.st_mode) or previous_info.st_uid != 0 or previous_info.st_gid != group.gr_gid or stat.S_IMODE(previous_info.st_mode) != 0o640:
            raise SystemExit("Unsafe existing OpenVPN auth snapshot")
        previous_data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        previous_users = previous_data.get("users", {}) if previous_data.get("format") == 1 else {}
    rotated = {name for name, record in users.items()
               if name in previous_users and previous_users[name].get("password_hash") != record["password_hash"]}
    if SNAPSHOT.is_symlink():
        raise SystemExit("Refusing symlinked OpenVPN auth snapshot")
    if SNAPSHOT.exists():
        old = SNAPSHOT.lstat()
        if not stat.S_ISREG(old.st_mode) or old.st_uid != 0 or old.st_gid != group.gr_gid or stat.S_IMODE(old.st_mode) != 0o640:
            raise SystemExit("Unsafe OpenVPN auth snapshot")
    if (ROOT / "sync.lock").is_symlink():
        raise SystemExit("Refusing symlinked OpenVPN sync lock")
    with (ROOT / "sync.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        atomic_write(SNAPSHOT, data, group.gr_gid)
        disconnected = 0
        active_names = set(users) - rotated
        for instance, path in SERVICES:
            if not service_active(instance):
                continue
            if not path.exists():
                raise RuntimeError("Active OpenVPN service has no management socket: " + instance)
            disconnected += disconnect_stale(path, active_names)
    print("OpenVPN auth snapshot updated; disconnected " + str(disconnected) + " inactive or rotated sessions.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        raise SystemExit("OpenVPN account reconciliation failed: " + str(exc))
