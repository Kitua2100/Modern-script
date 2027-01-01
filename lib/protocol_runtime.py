"""Connect subscription changes to installed protocol services."""
import base64
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import time
from urllib.parse import quote

from lib.shadowsocks_accounts import ensure_shadowsocks_credential

ROOT = Path(__file__).resolve().parents[1]
XRAY_PROTOCOLS = ("vmess", "vless", "trojan")
SYNC_UNITS = {
    "wireguard": "modern-wireguard-sync.service",
    "shadowsocks": "modern-shadowsocks-sync.service",
    "vmess": "modern-xray-ws-sync.service",
    "vless": "modern-xray-ws-sync.service",
    "trojan": "modern-xray-ws-sync.service",
}
PROFILE_DIRS = {
    "wireguard": (Path("/root/.modern-script/wireguard-profiles"), ".conf"),
    "shadowsocks": (Path("/root/.modern-script/shadowsocks-profiles"), ".txt"),
    "vmess": (Path("/root/.modern-script/xray-profiles"), ".txt"),
    "vless": (Path("/root/.modern-script/xray-profiles"), ".txt"),
    "trojan": (Path("/root/.modern-script/xray-profiles"), ".txt"),
}


def _run(args, *, timeout=60):
    try:
        return subprocess.run(
            [str(value) for value in args],
            check=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"Protocol operation failed ({Path(args[0]).name}, exit {exc.returncode})."
        ) from None
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Protocol operation timed out ({Path(args[0]).name}).") from None


def _unit_loaded(unit):
    result = _run(["/usr/bin/systemctl", "show", "--property=LoadState", "--value", unit])
    return result.stdout.strip() == "loaded"


def require_protocol_ready(protocol):
    if protocol not in SYNC_UNITS:
        raise ValueError("No automated account adapter is available for this protocol.")
    unit = SYNC_UNITS[protocol]
    if not _unit_loaded(unit):
        raise RuntimeError(f"{protocol} server adapter is not installed.")
    if protocol == "wireguard":
        _run(["/usr/bin/systemctl", "is-active", "--quiet", "wg-quick@modern-wg.service"])
    elif protocol == "shadowsocks":
        _run(["/usr/bin/systemctl", "is-active", "--quiet", "modern-shadowsocks-sync.timer"])
    else:
        if not Path("/usr/local/bin/xray").is_file():
            raise RuntimeError("Xray-core executable is not installed.")
        _run(["/usr/bin/systemctl", "is-active", "--quiet", "modern-xray-ws-sync.timer"])
    return True


def provision_protocol_account(db, protocol, username):
    """Create account-specific credentials using the existing protocol manager."""
    require_protocol_ready(protocol)
    if protocol == "wireguard":
        _run([sys.executable, ROOT / "deployment" / "manage-wireguard.py", "issue", username])
    elif protocol == "shadowsocks":
        ensure_shadowsocks_credential(db, username)
    elif protocol == "vmess":
        from lib.vmess_accounts import ensure_credential
        ensure_credential(db, username)
    elif protocol in ("vless", "trojan"):
        from lib.xray_accounts import ensure_xray_credential
        ensure_xray_credential(db, username)
    else:
        raise ValueError("Unsupported automated protocol.")


def reconcile_protocol(protocol, *, required=True):
    unit = SYNC_UNITS.get(protocol)
    if unit is None:
        raise ValueError("Unsupported automated protocol.")
    if not _unit_loaded(unit):
        if required:
            raise RuntimeError(f"{protocol} reconciliation service is not installed.")
        return False
    _run(["/usr/bin/systemctl", "start", unit])
    return True


def _write_private_profile(output, value):
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(value.rstrip() + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def _export_xray_profile(protocol, username, output):
    domain_file = Path("/etc/modern-xray-ws/domain.env")
    info = domain_file.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("Xray domain file must be root-owned mode 0600.")
    values = {}
    for line in domain_file.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "XRAY_DOMAIN":
            values[key.strip()] = value.strip()
    domain = values.get("XRAY_DOMAIN", "")
    if not domain or any(ch in domain for ch in (" ", "\\t", "\\r", "\\n", ";", "$", chr(96))):
        raise ValueError("Xray domain is not configured safely.")

    from lib.database_path import database_path, validate_database_file
    database = database_path()
    validate_database_file(database)
    with sqlite3.connect(database) as db:
        row = db.execute(
            "SELECT expires_at, enabled FROM accounts WHERE username=? AND protocol=?",
            (username, protocol),
        ).fetchone()
        if row is None or row[1] != 1 or row[0] <= int(time.time()):
            raise ValueError("Active, unexpired Xray subscription required.")
        if protocol == "vmess":
            from lib.vmess_accounts import connection_link, active_clients
            ws_link = connection_link(db, username, domain)
            clients = dict(active_clients(db))
            grpc_data = {"v": "2", "ps": username + " gRPC", "add": domain,
                         "port": "443", "id": clients[username], "aid": "0",
                         "scy": "auto", "net": "grpc", "type": "gun",
                         "host": domain, "path": "grpc-vmess", "tls": "tls",
                         "sni": domain}
            grpc_link = "vmess://" + base64.b64encode(
                json.dumps(grpc_data, separators=(",", ":")).encode()
            ).decode()
        else:
            row = db.execute(
                "SELECT credential FROM xray_credentials WHERE username=? AND protocol=?",
                (username, protocol),
            ).fetchone()
            if row is None:
                raise ValueError("Xray credential has not been provisioned.")
            credential = row[0]
            if protocol == "vless":
                ws_link = (f"vless://{credential}@{domain}:443?encryption=none&security=tls"
                           f"&type=ws&host={domain}&path=%2Fvless&sni={domain}#{quote(username + ' WS')}")
                grpc_link = (f"vless://{credential}@{domain}:443?encryption=none&security=tls"
                             f"&type=grpc&serviceName=grpc-vless&sni={domain}#{quote(username + ' gRPC')}")
            else:
                encoded = quote(credential, safe="")
                ws_link = (f"trojan://{encoded}@{domain}:443?security=tls&type=ws"
                           f"&host={domain}&path=%2Ftrojan-ws&sni={domain}#{quote(username + ' WS')}")
                grpc_link = (f"trojan://{encoded}@{domain}:443?security=tls"
                             f"&type=grpc&serviceName=grpc-trojan&sni={domain}#{quote(username + ' gRPC')}")
    _write_private_profile(output, ws_link + "\\n" + grpc_link)


def export_protocol_profile(protocol, username):
    if protocol not in PROFILE_DIRS:
        raise ValueError("No automated profile exporter is available.")
    directory, suffix = PROFILE_DIRS[protocol]
    base = Path("/root/.modern-script")
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    base_info = base.lstat()
    if not base.is_dir() or base.is_symlink() or base_info.st_uid != 0 or base_info.st_mode & 0o077:
        raise PermissionError("Profile base directory must be root-owned mode 0700.")
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not directory.is_dir() or directory.is_symlink() or info.st_uid != 0 or info.st_mode & 0o077:
        raise PermissionError("Protocol profile directory must be root-owned mode 0700.")
    output = directory / (username + suffix)
    if output.is_symlink():
        raise PermissionError("Refusing symlinked protocol profile.")
    if output.exists():
        file_info = output.lstat()
        if output.is_file() and file_info.st_uid == 0 and not (file_info.st_mode & 0o077):
            return output
        raise PermissionError("Refusing unsafe existing protocol profile.")
    if protocol in XRAY_PROTOCOLS:
        _export_xray_profile(protocol, username, output)
    else:
        manager = "manage-wireguard.py" if protocol == "wireguard" else "manage-shadowsocks.py"
        args = [sys.executable, ROOT / "deployment" / manager, "export", username, "--output", output]
        _run(args)
    file_info = output.lstat()
    if not output.is_file() or output.is_symlink() or file_info.st_uid != 0 or file_info.st_mode & 0o077:
        raise PermissionError("Exported protocol profile is not root-only.")
    return output


def remove_protocol_profile(protocol, username):
    if protocol not in PROFILE_DIRS:
        return
    directory, suffix = PROFILE_DIRS[protocol]
    base = Path("/root/.modern-script")
    if base.is_symlink() or not base.is_dir():
        raise PermissionError("Refusing unsafe protocol profile base directory.")
    base_info = base.lstat()
    if base_info.st_uid != 0 or base_info.st_mode & 0o077:
        raise PermissionError("Unsafe protocol profile base directory.")
    if directory.is_symlink() or not directory.is_dir():
        return
    directory_info = directory.lstat()
    if directory_info.st_uid != 0 or directory_info.st_mode & 0o077:
        raise PermissionError("Unsafe protocol profile directory.")
    output = directory / (username + suffix)
    if output.is_symlink():
        raise PermissionError("Refusing symlinked protocol profile.")
    if output.exists():
        info = output.lstat()
        if not output.is_file() or info.st_uid != 0 or info.st_mode & 0o077:
            raise PermissionError("Refusing unsafe protocol profile.")
        output.unlink()
