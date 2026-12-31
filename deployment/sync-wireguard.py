#!/usr/bin/env python3
"""Reconcile active WireGuard subscriptions with the modern-wg interface."""
import fcntl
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
from lib.wireguard_accounts import desired_wireguard_peers

BASE = Path("/etc/wireguard/modern-wg.base.conf")
CONFIG = Path("/etc/wireguard/modern-wg.conf")
CANDIDATE = Path("/etc/wireguard/modern-wg-cand.conf")
LOCK = Path("/etc/wireguard/.modern-wg-sync.lock")
KEY_DIR = Path("/etc/modern-wireguard/clients")
WG = "/usr/bin/wg"

def safe_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("Unsafe root-only WireGuard file: " + str(path))

def atomic_write(path, data):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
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

def run(command, **kwargs):
    return subprocess.run(command, check=True, timeout=30, capture_output=True, **kwargs)

def main():
    if os.geteuid() != 0:
        raise SystemExit("Administrator required")
    directory = BASE.parent.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != 0 or directory.st_mode & 0o022:
        raise SystemExit("Unsafe /etc/wireguard directory")
    safe_file(BASE)
    base = BASE.read_text(encoding="ascii").rstrip()
    if len(re.findall(r"(?m)^\s*\[Interface\]\s*$", base)) != 1 or re.search(r"(?m)^\s*\[Peer\]\s*$", base) or re.search(r"(?mi)^SaveConfig\s*=\s*true", base):
        raise SystemExit("Base config must contain one Interface section and no Peer sections")
    database = database_path()
    validate_database_file(database)
    with sqlite3.connect(database) as db:
        peers = desired_wireguard_peers(db)
        known = {row[0] for row in db.execute("SELECT username FROM wireguard_peers")}
    rendered = [base]
    for peer in peers:
        rendered.extend(["", "[Peer]", "PublicKey = " + peer["public_key"],
                         "AllowedIPs = " + peer["address"] + "/32"])
    data = ("\n".join(rendered) + "\n").encode("ascii")
    if CONFIG.is_symlink() or CANDIDATE.is_symlink():
        raise SystemExit("Refusing symlinked WireGuard config")
    if CONFIG.exists():
        safe_file(CONFIG)
    if not KEY_DIR.is_dir() or KEY_DIR.is_symlink():
        raise SystemExit("Missing or unsafe WireGuard client key directory")
    key_dir_info = KEY_DIR.lstat()
    if key_dir_info.st_uid != 0 or stat.S_IMODE(key_dir_info.st_mode) != 0o700:
        raise SystemExit("WireGuard client key directory must be root-owned mode 0700")
    if LOCK.is_symlink():
        raise SystemExit("Refusing symlinked WireGuard lock file")
    with LOCK.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if CANDIDATE.exists():
            safe_file(CANDIDATE)
        atomic_write(CANDIDATE, data)
        try:
            stripped = run(["/usr/bin/wg-quick", "strip", "modern-wg-cand"]).stdout
        finally:
            CANDIDATE.unlink(missing_ok=True)
        if not CONFIG.exists() or CONFIG.read_bytes() != data:
            if CONFIG.exists():
                atomic_write(CONFIG.with_name("modern-wg.previous.conf"), CONFIG.read_bytes())
            atomic_write(CONFIG, data)
        fd, temp_name = tempfile.mkstemp(prefix="modern-wg-", dir="/run/modern-wireguard-sync")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(stripped)
                stream.flush()
                os.fsync(stream.fileno())
            interfaces = run([WG, "show", "interfaces"]).stdout.decode().split()
            if "modern-wg" in interfaces:
                run([WG, "syncconf", "modern-wg", temp_name])
            else:
                run(["/usr/bin/systemctl", "start", "wg-quick@modern-wg.service"])
        finally:
            Path(temp_name).unlink(missing_ok=True)
    for path in KEY_DIR.glob("*.key"):
        if path.stem not in known:
            info = path.lstat()
            if stat.S_ISREG(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600:
                path.unlink()
    print("WireGuard peers reconciled: " + str(len(peers)) + " active.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        raise SystemExit("WireGuard reconciliation failed: " + str(exc))
