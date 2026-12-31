#!/usr/bin/env python3
"""OpenVPN auth-user-pass verifier using a root-managed runtime snapshot."""
import base64
import grp
import hashlib
import hmac
import json
import os
import re
import stat
import sys
import time
from pathlib import Path

SNAPSHOT = Path("/run/modern-openvpn-auth/users.json")
ROUNDS = 260000
USERNAME = re.compile(r"[a-z][a-z0-9_-]{0,23}\Z")

def verify_snapshot(snapshot, username, password, now=None):
    now = int(time.time()) if now is None else now
    if not isinstance(snapshot, dict) or snapshot.get("format") != 1 or not isinstance(snapshot.get("users"), dict):
        return False
    if not USERNAME.fullmatch(username) or not 24 <= len(password) <= 128:
        return False
    record = snapshot["users"].get(username)
    if not isinstance(record, dict) or type(record.get("expires_at")) is not int or record["expires_at"] <= now:
        return False
    salt = base64.b64decode(record["salt"], validate=True)
    expected = base64.b64decode(record["password_hash"], validate=True)
    if len(salt) != 16 or len(expected) != 32:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ROUNDS, dklen=32)
    return hmac.compare_digest(candidate, expected)

def authenticate(auth_file):
    path = Path(auth_file)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
        return False
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) != 2:
        return False
    username, password = lines
    snapshot_info = SNAPSHOT.lstat()
    group = grp.getgrnam("openvpn-auth")
    directory_info = SNAPSHOT.parent.lstat()
    if (not stat.S_ISDIR(directory_info.st_mode) or directory_info.st_uid != 0
            or directory_info.st_gid != group.gr_gid or stat.S_IMODE(directory_info.st_mode) != 0o750):
        return False
    if (not stat.S_ISREG(snapshot_info.st_mode) or snapshot_info.st_uid != 0
            or snapshot_info.st_gid != group.gr_gid or stat.S_IMODE(snapshot_info.st_mode) != 0o640):
        return False
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    return verify_snapshot(snapshot, username, password)

def main():
    if len(sys.argv) != 2:
        raise SystemExit(1)
    try:
        raise SystemExit(0 if authenticate(sys.argv[1]) else 1)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
