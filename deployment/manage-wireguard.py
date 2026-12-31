#!/usr/bin/env python3
"""Provision and export managed WireGuard client profiles."""
import argparse
import ipaddress
import os
import re
import sqlite3
import stat
import subprocess
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.database_path import database_path, validate_database_file
from lib.vpn_transport import wireguard_key
from lib.wireguard_accounts import register_wireguard_peer, active_wireguard_peers

BASE = Path("/etc/wireguard/modern-wg.base.conf")
ENDPOINT_FILE = Path("/etc/wireguard/modern-wg.endpoint")
KEY_DIR = Path("/etc/modern-wireguard/clients")
WG = "/usr/bin/wg"

def safe_root_file(path, mode=0o600):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != mode:
        raise PermissionError("Unsafe administrator-owned WireGuard file: " + str(path))

def read_settings():
    safe_root_file(BASE)
    text = BASE.read_text(encoding="ascii")
    if len(re.findall(r"(?m)^\s*\[Interface\]\s*$", text)) != 1 or re.search(r"(?m)^\s*\[Peer\]\s*$", text) or re.search(r"(?mi)^SaveConfig\s*=\s*true", text):
        raise ValueError("Base WireGuard config must contain one Interface and no Peer sections")
    address_match = re.search(r"(?mi)^Address\s*=\s*([^,\s]+)", text)
    private_match = re.search(r"(?mi)^PrivateKey\s*=\s*(\S+)", text)
    port_match = re.search(r"(?mi)^ListenPort\s*=\s*(\d+)", text)
    if not address_match or not private_match or not port_match:
        raise ValueError("Base config requires Address, PrivateKey and ListenPort")
    interface = ipaddress.IPv4Interface(address_match.group(1))
    if interface.network.prefixlen > 28 or not interface.network.is_private:
        raise ValueError("Use a private WireGuard subnet with prefix 16 through 28")
    private_key = wireguard_key(private_match.group(1))
    port = int(port_match.group(1))
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid WireGuard listen port")
    safe_root_file(ENDPOINT_FILE)
    values = {}
    for line in ENDPOINT_FILE.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() in ("ENDPOINT", "DNS"):
            values[key.strip()] = value.strip()
    endpoint = values.get("ENDPOINT", "")
    if not endpoint or "%" in endpoint or any(ch in endpoint for ch in " \t\r\n;$`"):
        raise ValueError("Set a valid ENDPOINT in /etc/wireguard/modern-wg.endpoint")
    try:
        endpoint_ip = ipaddress.ip_address(endpoint)
    except ValueError:
        if not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}", endpoint):
            raise ValueError("Endpoint must be a DNS hostname or IP address")
        endpoint_host = endpoint
    else:
        endpoint_host = "[" + str(endpoint_ip) + "]" if endpoint_ip.version == 6 else str(endpoint_ip)
    dns = values.get("DNS", "")
    if dns:
        try:
            dns = str(ipaddress.ip_address(dns))
        except ValueError:
            raise ValueError("DNS must be an IP address") from None
    return text.rstrip() + "\n", interface, private_key, port, endpoint_host, dns

def run_wg(args, input_text=None):
    result = subprocess.run([WG, *args], input=input_text, text=True, capture_output=True, check=True, timeout=15)
    return result.stdout.strip()

def ensure_key_directory():
    info = KEY_DIR.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o700:
        raise PermissionError("WireGuard client key directory must be root-owned mode 0700")

def allocate_address(db, network, server_ip):
    used = {row[0] for row in db.execute("SELECT address FROM wireguard_peers")}
    for address in network.hosts():
        value = str(address)
        if value != str(server_ip) and value not in used:
            return value
    raise RuntimeError("WireGuard address pool is exhausted")

def issue(username):
    ensure_key_directory()
    database = database_path()
    validate_database_file(database)
    base, interface, _server_private, _port, _endpoint, _dns = read_settings()
    del base
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA foreign_keys=ON")
        account = db.execute("SELECT protocol FROM accounts WHERE username=?", (username,)).fetchone()
        if account is None or account[0] != "wireguard":
            raise ValueError("WireGuard subscription required")
        existing = db.execute("SELECT public_key,address FROM wireguard_peers WHERE username=?", (username,)).fetchone()
        key_path = KEY_DIR / (username + ".key")
        if existing:
            safe_root_file(key_path)
            print("WireGuard peer already provisioned: " + existing[1])
            return
        private_key = wireguard_key(run_wg(["genkey"]))
        public_key = wireguard_key(run_wg(["pubkey"], private_key + "\n"))
        address = allocate_address(db, interface.network, interface.ip)
        fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, (private_key + "\n").encode("ascii"))
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            register_wireguard_peer(db, username, public_key, address)
        except Exception:
            key_path.unlink(missing_ok=True)
            raise
    print("WireGuard peer provisioned: " + address + ". Export its client profile securely.")

def export_profile(username, output):
    ensure_key_directory()
    database = database_path()
    validate_database_file(database)
    _base, interface, server_private, port, endpoint, dns = read_settings()
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA foreign_keys=ON")
        peers = {name: (public, address) for name, public, address in active_wireguard_peers(db)}
    if username not in peers:
        raise ValueError("Active, unexpired WireGuard subscription required")
    key_path = KEY_DIR / (username + ".key")
    safe_root_file(key_path)
    client_private = wireguard_key(key_path.read_text(encoding="ascii").strip())
    server_public = wireguard_key(run_wg(["pubkey"], server_private + "\n"))
    _peer_public, address = peers[username]
    lines = ["[Interface]", "PrivateKey = " + client_private, "Address = " + address + "/32"]
    if dns:
        lines.append("DNS = " + dns)
    lines.extend(["", "[Peer]", "PublicKey = " + server_public, "Endpoint = " + endpoint + ":" + str(port),
                  "AllowedIPs = " + str(interface.network), "PersistentKeepalive = 25", ""])
    output = Path(output)
    if not output.is_absolute() or output.exists() or output.is_symlink():
        raise ValueError("Output must be a new absolute path")
    parent = output.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or stat.S_IMODE(parent.st_mode) & 0o077:
        raise PermissionError("Profile output directory must be root-owned and private")
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write("\n".join(lines))
        stream.flush()
        os.fsync(stream.fileno())
    print("Private WireGuard profile written with mode 0600: " + str(output))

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
            export_profile(args.username, args.output)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
