"""Read-only process inspection; process presence is not proof of a VPN session."""
import subprocess
from lib.ssh_ownership import require_owned_identity
from lib.ssh_inspect import inspect_identity

def owned_processes(db, username):
    identity = inspect_identity(username)
    require_owned_identity(db, username, identity)
    result = subprocess.run(["/usr/bin/ps", "-u", str(identity["uid"]), "-o", "pid=,comm="],
                            capture_output=True, text=True, timeout=10)
    if result.returncode not in (0, 1):
        raise RuntimeError("Process inspection failed")
    return result.stdout.splitlines()
