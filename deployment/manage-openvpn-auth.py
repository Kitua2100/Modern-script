#!/usr/bin/env python3
"""Manage OpenVPN subscription passwords and export authenticated client profiles."""
import argparse
import os
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.database_path import database_path, validate_database_file
from lib.openvpn_accounts import issue_openvpn_credential, rotate_openvpn_credential, active_openvpn_credentials

RENDERER = Path(__file__).resolve().with_name("render-openvpn-client.py")

def private_output(path):
    path = Path(path)
    if not path.is_absolute() or path.exists() or path.is_symlink():
        raise ValueError("Output must be a new absolute path")
    parent = path.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or stat.S_IMODE(parent.st_mode) & 0o077:
        raise PermissionError("Output directory must be root-owned and private")
    return path

def write_password(path, username, password):
    path = private_output(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write(username + "\n" + password + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    print("OpenVPN password written with mode 0600: " + str(path))

def credential_action(username, output, rotate=False):
    private_output(output)
    database = database_path()
    validate_database_file(database)
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA foreign_keys=ON")
        password = (rotate_openvpn_credential if rotate else issue_openvpn_credential)(db, username)
    write_password(output, username, password)

def check_pki_file(path, private=False):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0:
        raise PermissionError("Unsafe OpenVPN PKI file: " + str(path))
    if private and stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("Private OpenVPN key must have mode 0600: " + str(path))

def export_profile(args):
    database = database_path()
    validate_database_file(database)
    with sqlite3.connect(database) as db:
        active = {row[0] for row in active_openvpn_credentials(db)}
    if args.username not in active:
        raise ValueError("Active, unexpired OpenVPN subscription credential required")
    pki = Path(args.pki_dir)
    if not pki.is_absolute() or pki.is_symlink():
        raise ValueError("Use an absolute, non-symlinked PKI directory")
    pki_info = pki.lstat()
    issued_info = (pki / "issued").lstat()
    private_info = (pki / "private").lstat()
    if (not stat.S_ISDIR(pki_info.st_mode) or pki_info.st_uid != 0 or stat.S_IMODE(pki_info.st_mode) != 0o700
            or not stat.S_ISDIR(issued_info.st_mode) or issued_info.st_uid != 0 or stat.S_IMODE(issued_info.st_mode) != 0o700
            or not stat.S_ISDIR(private_info.st_mode) or private_info.st_uid != 0 or stat.S_IMODE(private_info.st_mode) != 0o700):
        raise PermissionError("OpenVPN PKI directories must be administrator-owned")
    ca = pki / "ca.crt"
    cert = pki / "issued" / (args.username + ".crt")
    key = pki / "private" / (args.username + ".key")
    tls_crypt = Path(args.tls_crypt)
    for path, private in ((ca, False), (cert, False), (key, True), (tls_crypt, True)):
        check_pki_file(path, private)
    output = private_output(args.output)
    renderer_info = RENDERER.lstat()
    if not stat.S_ISREG(renderer_info.st_mode) or renderer_info.st_uid != 0 or renderer_info.st_mode & 0o022:
        raise PermissionError("Untrusted OpenVPN client renderer")
    command = [sys.executable, str(RENDERER), "--host", args.host, "--port", str(args.port),
               "--transport", args.transport, "--server-name", args.server_name,
               "--ca", str(ca), "--cert", str(cert), "--key", str(key),
               "--tls-crypt", str(tls_crypt), "--output", str(output), "--auth-user-pass"]
    subprocess.run(command, check=True, timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    info = output.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("Renderer did not create a private OpenVPN profile")
    print("Authenticated OpenVPN profile exported with mode 0600: " + str(output))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("issue", "rotate"):
        item = sub.add_parser(action)
        item.add_argument("username")
        item.add_argument("--password-output", required=True)
    export = sub.add_parser("export")
    export.add_argument("username")
    export.add_argument("--host", required=True)
    export.add_argument("--port", type=int, required=True)
    export.add_argument("--transport", choices=("tcp", "udp"), required=True)
    export.add_argument("--server-name", required=True)
    export.add_argument("--pki-dir", default="/etc/openvpn/server/modern-script")
    export.add_argument("--tls-crypt", default="/etc/openvpn/server/modern-script/tls-crypt.key")
    export.add_argument("--output", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run as administrator")
    try:
        if args.action == "issue":
            credential_action(args.username, args.password_output)
        elif args.action == "rotate":
            credential_action(args.username, args.password_output, rotate=True)
        else:
            export_profile(args)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
