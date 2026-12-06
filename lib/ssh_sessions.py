"""Terminate OpenSSH workers for explicitly verified managed account UIDs."""
import os
from pathlib import Path
import signal

OPENSSH_WORKERS = frozenset((
    "/usr/sbin/sshd",
    "/usr/lib/openssh/sshd-session",
    "/usr/libexec/openssh/sshd-session",
))


def worker_uid(process):
    for line in (process / "status").read_text(errors="replace").splitlines():
        if line.startswith("Uid:"):
            real, effective, saved, filesystem = map(int, line.split()[1:])
            if real == effective == saved == filesystem:
                return real
            break
    return None


def disconnect_workers(uids):
    if not uids:
        return 0
    if any(type(uid) is not int or uid < 1000 for uid in uids):
        raise ValueError("Unsafe SSH session UID")
    if not hasattr(os, "pidfd_open") or not hasattr(signal, "pidfd_send_signal"):
        raise ValueError("Live SSH disconnect requires Linux pidfds and Python 3.9 or later")

    disconnected = 0
    for process in Path("/proc").iterdir():
        if not process.name.isdecimal():
            continue
        try:
            if worker_uid(process) not in uids:
                continue
            descriptor = os.pidfd_open(int(process.name))
            try:
                # Recheck the worker after acquiring a stable process handle.
                if worker_uid(process) not in uids:
                    continue
                if os.readlink(process / "exe") not in OPENSSH_WORKERS:
                    continue
                signal.pidfd_send_signal(descriptor, signal.SIGTERM)
                disconnected += 1
            finally:
                os.close(descriptor)
        except (FileNotFoundError, ProcessLookupError):
            continue
    return disconnected
