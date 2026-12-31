#!/usr/bin/env python3
"""Apply enabled, unexpired VMess/VLESS/Trojan subscriptions to Xray."""
import fcntl
import grp
import json
import os
import sqlite3
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.database_path import database_path, validate_database_file
from lib.service_validation import validate_xray
from lib.xray_service import desired_ws_config

ROOT = Path("/etc/modern-xray-ws")
GROUP = "modern-xray-ws"
SERVICE = "modern-xray-ws.service"
DOMAIN_FILE = Path("/etc/modern-xray-ws/domain.env")

def atomic_write(path, data, mode=0o640, group_gid=None):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        os.fchmod(fd, mode)
        if group_gid is not None:
            os.fchown(fd, 0, group_gid)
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

def systemctl(action):
    subprocess.run(["/usr/bin/systemctl", action, SERVICE], check=True, timeout=45)

def read_domain():
    try:
        info = DOMAIN_FILE.lstat()
    except FileNotFoundError:
        raise SystemExit("Missing /etc/modern-xray-ws/domain.env")
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise SystemExit("Unsafe domain file; expected root-owned mode 0600")
    values = {}
    for line in DOMAIN_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if sep and key.strip() == "XRAY_DOMAIN":
            values[key.strip()] = value.strip().strip(chr(34)).strip(chr(39))
    domain = values.get("XRAY_DOMAIN", "")
    if not domain or any(ch in domain for ch in " \t\r\n;$`"):
        raise SystemExit("Set a valid XRAY_DOMAIN in /etc/modern-xray-ws/domain.env")
    return domain

def main():
    if os.geteuid() != 0:
        raise SystemExit("Administrator required")
    os.umask(0o077)
    try:
        group = grp.getgrnam(GROUP)
        info = ROOT.lstat()
    except (KeyError, FileNotFoundError):
        raise SystemExit("Prepare root-owned /etc/modern-xray-ws and its service group first")
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_gid != group.gr_gid
            or stat.S_IMODE(info.st_mode) != 0o750):
        raise SystemExit("Unsafe Xray directory; expected root:modern-xray-ws mode 0750")
    with (ROOT / "sync.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        db_path = database_path()
        validate_database_file(db_path)
        db = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)
        try:
            config = desired_ws_config(db, read_domain())
        finally:
            db.close()
        clients = sum(len(item["settings"]["clients"]) for item in config["inbounds"])
        path = ROOT / "config.json"
        if path.is_symlink():
            raise SystemExit("Refusing symlinked Xray configuration")
        if clients == 0:
            systemctl("stop")
            print("No active, unexpired VMess/VLESS/Trojan accounts; Xray stopped.")
            return
        validate_xray(config)
        data = (json.dumps(config, sort_keys=True, indent=2) + "\n").encode()
        gid = group.gr_gid
        if path.exists():
            old = path.lstat()
            if (not stat.S_ISREG(old.st_mode) or old.st_uid != 0 or old.st_mode & 0o007):
                raise SystemExit("Unsafe existing Xray configuration")
            if path.read_bytes() == data and old.st_gid == gid and stat.S_IMODE(old.st_mode) == 0o640:
                try:
                    systemctl("is-active")
                except subprocess.CalledProcessError:
                    systemctl("start")
                    systemctl("is-active")
                return
        systemctl("stop")
        if path.exists():
            atomic_write(ROOT / "config.previous.json", path.read_bytes(), mode=0o600)
        atomic_write(path, data, mode=0o640, group_gid=gid)
        try:
            systemctl("start")
            systemctl("is-active")
        except Exception:
            systemctl("stop")
            raise
        print("Xray WebSocket accounts synchronized; removed sessions were disconnected.")

if __name__ == "__main__":
    main()
