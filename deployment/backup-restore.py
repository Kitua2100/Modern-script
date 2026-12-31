#!/usr/bin/env python3
"""Create authenticated encrypted backups and safely restore them to staging."""
import argparse
import getpass
import io
import json
import os
import posixpath
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.backup import backup_database
from lib.database_path import database_path, validate_database_file

GPG = "/usr/bin/gpg"
MAX_FILES = 20000
MAX_BYTES = 10 * 1024 * 1024 * 1024

def configured_paths():
    paths = [
        Path("/etc/modern-vmess"),
        Path("/etc/modern-xray-ws"),
        Path("/etc/modern-shadowsocks"),
        Path("/etc/modern-wireguard"),
        Path("/etc/openvpn/server/modern-script"),
        Path("/etc/openvpn/server/modern-tcp.conf"),
        Path("/etc/openvpn/server/modern-udp.conf"),
        Path("/etc/tmpfiles.d/modern-openvpn.conf"),
        Path("/usr/local/libexec/modern-openvpn-auth"),
        Path("/etc/letsencrypt/live"),
        Path("/etc/letsencrypt/archive"),
        Path("/etc/letsencrypt/renewal"),
        Path("/etc/ssh/sshd_config.d/99-modern-script.conf"),
        Path("/etc/wireguard/modern-wg.base.conf"),
        Path("/etc/wireguard/modern-wg.conf"),
        Path("/etc/wireguard/modern-wg.endpoint"),
        Path("/etc/systemd/system/openvpn-server@.service.d/modern-script.conf"),
    ]
    for pattern in ("/etc/systemd/system/modern-*", "/etc/nginx/sites-available/modern-*",
                    "/etc/nginx/snippets/modern-*"):
        paths.extend(Path("/").glob(pattern.lstrip("/")))
    return paths

def validate_output_parent(path):
    parent = path.parent
    info = parent.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o077:
        raise PermissionError("Backup and restore directories must be root-owned and private (0700)")

def passphrase_pair():
    first = getpass.getpass("Backup passphrase (minimum 16 characters): ")
    second = getpass.getpass("Confirm passphrase: ")
    if first != second or len(first) < 16 or any(ch in first for ch in "\r\n\0"):
        raise ValueError("Passphrases must match, contain at least 16 characters and have no line breaks")
    return first

def gpg_process(args, passphrase, *, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL):
    if any(ch in passphrase for ch in "\r\n\0"):
        raise ValueError("Passphrase cannot contain line breaks or NUL")
    read_fd, write_fd = os.pipe()
    os.set_inheritable(read_fd, True)
    command = [GPG, "--batch", "--no-tty", "--pinentry-mode", "loopback", "--passphrase-fd", str(read_fd),
               "--s2k-mode", "3", "--s2k-count", "65011712", *args]
    process = None
    try:
        process = subprocess.Popen(command, stdin=stdin, stdout=stdout, stderr=subprocess.DEVNULL,
                                   pass_fds=(read_fd,), close_fds=True)
        os.write(write_fd, passphrase.encode("utf-8") + b"\n")
        return process
    except BaseException:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        raise
    finally:
        os.close(read_fd)
        os.close(write_fd)
def snapshot_managed_ssh_identities(database, destination):
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        try:
            owned = db.execute("SELECT system_name,uid FROM ssh_ownership ORDER BY system_name").fetchall()
        except sqlite3.OperationalError:
            owned = []
    if not owned:
        return None
    files = {}
    for name in ("passwd", "shadow", "group", "gshadow"):
        path = Path("/etc") / name
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0:
            raise PermissionError("Unsafe /etc/" + name)
        files[name] = {line.split(":", 1)[0]: line
                       for line in path.read_text(encoding="utf-8").splitlines() if ":" in line}
    group = files["group"].get("msvpn_clients")
    gshadow = files["gshadow"].get("msvpn_clients")
    if group is None or gshadow is None:
        raise RuntimeError("Managed SSH group records are missing")
    group_fields = group.split(":")
    if len(group_fields) != 4:
        raise RuntimeError("Managed SSH group record is malformed")
    for username, uid in owned:
        passwd = files["passwd"].get(username)
        shadow = files["shadow"].get(username)
        if passwd is None or shadow is None:
            raise RuntimeError("Managed SSH account is missing from passwd or shadow")
        fields = passwd.split(":")
        if len(fields) != 7 or int(fields[2]) != uid or fields[3] != group_fields[2]:
            raise RuntimeError("Managed SSH account identity does not match its ownership registry")
    payload = {"format": 1, "group": group, "gshadow": gshadow,
               "users": [{"passwd": files["passwd"][name], "shadow": files["shadow"][name]}
                         for name, _uid in owned]}
    destination.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    os.chmod(destination, 0o600)
    return destination
def backup_items(temp_db, temp_ssh=None):
    items = [(temp_db, "root/.modern-script/accounts.db")]
    if temp_ssh is not None:
        items.append((temp_ssh, "root/.modern-script/ssh-identities.json"))
    for path in configured_paths():
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            items.append((path, str(path).lstrip("/")))
    unique = {}
    for path, name in items:
        unique[name] = path
    return [(path, name) for name, path in sorted(unique.items())]

def create_backup(output):
    output = Path(output)
    if not output.is_absolute() or output.exists() or output.is_symlink():
        raise ValueError("Backup output must be a new absolute path")
    validate_output_parent(output)
    database = database_path()
    validate_database_file(database)
    passphrase = passphrase_pair()
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="modern-backup-") as temporary:
        snapshot = Path(temporary) / "accounts.db"
        source = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
        try:
            backup_database(source, str(snapshot))
        finally:
            source.close()
        ssh_snapshot = snapshot_managed_ssh_identities(snapshot, Path(temporary) / "ssh-identities.json")
        items = backup_items(snapshot, ssh_snapshot)
        manifest = {"format": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
                    "files": [name for _path, name in items]}
        process = gpg_process(["--symmetric", "--cipher-algo", "AES256", "--compress-algo", "ZLIB",
                               "--output", str(output)], passphrase)
        try:
            with tarfile.open(fileobj=process.stdin, mode="w|", format=tarfile.PAX_FORMAT) as archive:
                for path, name in items:
                    archive.add(path, arcname=name, recursive=True)
                raw = json.dumps(manifest, sort_keys=True, indent=2).encode("utf-8")
                info = tarfile.TarInfo("MANIFEST.json")
                info.size = len(raw)
                info.mode = 0o600
                archive.addfile(info, io.BytesIO(raw))
            process.stdin.close()
            result = process.wait(timeout=600)
            if result != 0:
                raise RuntimeError("GPG encryption failed")
        except BaseException:
            if process.poll() is None:
                process.kill()
                process.wait()
            output.unlink(missing_ok=True)
            raise
    os.chmod(output, 0o600)
    print("Encrypted ModernScript backup created: " + str(output))

def safe_member_name(name):
    pure = PurePosixPath(name)
    if pure.is_absolute() or not pure.parts or any(part in ("..", "") for part in pure.parts):
        raise ValueError("Unsafe archive path")
    if pure.parts[0] not in ("root", "etc", "MANIFEST.json"):
        raise ValueError("Archive contains an unexpected top-level path")
    return pure

def extract_staged(archive, destination):
    seen = set()
    links = []
    count = 0
    total = 0
    for member in archive:
        count += 1
        if count > MAX_FILES:
            raise ValueError("Backup contains too many entries")
        pure = safe_member_name(member.name)
        if member.name in seen:
            raise ValueError("Backup contains duplicate paths")
        seen.add(member.name)
        target = destination.joinpath(*pure.parts)
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True, mode=0o700)
            target.chmod(0o700)
        elif member.isfile():
            total += member.size
            if total > MAX_BYTES:
                raise ValueError("Backup exceeds the restore size limit")
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            source = archive.extractfile(member)
            if source is None:
                raise ValueError("Unreadable archive file")
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
            with os.fdopen(fd, "wb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
                output.flush()
                os.fsync(output.fileno())
        elif member.issym():
            link = PurePosixPath(member.linkname)
            if link.is_absolute():
                raise ValueError("Absolute symlinks are not allowed in a staged restore")
            resolved = posixpath.normpath(posixpath.join(str(pure.parent), member.linkname))
            if resolved == ".." or resolved.startswith("../"):
                raise ValueError("Archive symlink escapes the restore directory")
            links.append((target, member.linkname))
        else:
            raise ValueError("Unsupported special archive entry")
    for target, linkname in links:
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if target.exists() or target.is_symlink():
            raise ValueError("Duplicate symlink target")
        os.symlink(linkname, target)

def restore_backup(source, destination):
    source = Path(source)
    destination = Path(destination)
    if not source.is_absolute() or not destination.is_absolute():
        raise ValueError("Backup and restore paths must be absolute")
    source_info = source.lstat()
    if not stat.S_ISREG(source_info.st_mode) or source_info.st_uid != 0 or stat.S_IMODE(source_info.st_mode) != 0o600:
        raise PermissionError("Encrypted backup must be root-owned mode 0600")
    if destination.exists() or destination.is_symlink():
        raise ValueError("Restore destination must not already exist")
    validate_output_parent(destination)
    passphrase = getpass.getpass("Backup passphrase: ")
    destination.mkdir(mode=0o700)
    os.chmod(destination, 0o700)
    process = gpg_process(["--decrypt", "--output", "-", str(source)], passphrase, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            extract_staged(archive, destination)
        process.stdout.close()
        result = process.wait(timeout=600)
        if result != 0:
            raise RuntimeError("GPG decryption or authentication failed")
        manifest_path = destination / "MANIFEST.json"
        if not manifest_path.is_file() or manifest_path.is_symlink():
            raise ValueError("Backup manifest is missing")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("format") != 1 or not isinstance(manifest.get("files"), list):
            raise ValueError("Unsupported backup manifest")
        ssh_snapshot = destination / "root/.modern-script/ssh-identities.json"
        if ssh_snapshot.is_symlink():
            raise ValueError("Managed SSH identity snapshot must not be a symlink")
        if ssh_snapshot.exists():
            if not ssh_snapshot.is_file():
                raise ValueError("Managed SSH identity snapshot is not a regular file")
            ssh_data = json.loads(ssh_snapshot.read_text(encoding="utf-8"))
            if ssh_data.get("format") != 1 or not isinstance(ssh_data.get("users"), list):
                raise ValueError("Managed SSH identity snapshot is invalid")
        database_copy = destination / "root/.modern-script/accounts.db"
        if database_copy.is_symlink():
            raise ValueError("Restored account database must not be a symlink")
        if not database_copy.exists():
            raise ValueError("Backup does not contain the shared account database")
        if database_copy.exists():
            if not database_copy.is_file():
                raise ValueError("Restored account database is not a regular file")
            db = sqlite3.connect(database_copy.as_uri() + "?mode=ro", uri=True)
            try:
                if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("Restored account database failed integrity check")
            finally:
                db.close()
    except BaseException:
        if process.poll() is None:
            process.kill()
            process.wait()
        shutil.rmtree(destination, ignore_errors=True)
        raise
    print("Backup authenticated and restored to staging directory: " + str(destination))
    print("Review the staged files and manifest before applying anything to a live server.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("create")
    create.add_argument("--output", required=True)
    restore = sub.add_parser("restore")
    restore.add_argument("--input", required=True)
    restore.add_argument("--destination", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run backup and restore as root")
    try:
        if args.action == "create":
            create_backup(args.output)
        else:
            restore_backup(args.input, args.destination)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, tarfile.TarError, subprocess.SubprocessError, EOFError) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
