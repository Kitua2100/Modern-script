"""Connect subscription changes to installed protocol services.

This module never shells out through a command interpreter. It calls the
existing narrowly scoped protocol managers and systemd reconciliation units.
"""
import os
from pathlib import Path
import subprocess
import sys

from lib.shadowsocks_accounts import ensure_shadowsocks_credential

ROOT = Path(__file__).resolve().parents[1]
SYNC_UNITS = {
    "wireguard": "modern-wireguard-sync.service",
    "shadowsocks": "modern-shadowsocks-sync.service",
}
PROFILE_DIRS = {
    "wireguard": (Path("/root/.modern-script/wireguard-profiles"), ".conf"),
    "shadowsocks": (Path("/root/.modern-script/shadowsocks-profiles"), ".txt"),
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
        result = _run(["/usr/bin/systemctl", "is-active", "--quiet", "wg-quick@modern-wg.service"])
        return True
    result = _run(["/usr/bin/systemctl", "is-active", "--quiet", "modern-shadowsocks-sync.timer"])
    return True


def provision_protocol_account(db, protocol, username):
    """Create account-specific credentials using the existing protocol manager."""
    require_protocol_ready(protocol)
    if protocol == "wireguard":
        _run([
            sys.executable, ROOT / "deployment" / "manage-wireguard.py",
            "issue", username,
        ])
    elif protocol == "shadowsocks":
        ensure_shadowsocks_credential(db, username)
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
    manager = "manage-wireguard.py" if protocol == "wireguard" else "manage-shadowsocks.py"
    args = [sys.executable, ROOT / "deployment" / manager, "export", username]
    if protocol == "wireguard":
        args.extend(["--output", output])
    else:
        args.extend(["--output", output])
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
