"""Create locked, noninteractive identities; does not enable SSH access."""
import os
import grp
import subprocess
from lib.ssh_policy import system_username, MANAGED_GROUP
from lib.ssh_inspect import inspect_identity
from lib.ssh_ownership import initialize_ownership, register_created_identity

def provision_locked(db, username, *, confirmed=False):
    name = system_username(username)
    if confirmed is not True or os.geteuid() != 0:
        raise PermissionError("Explicit administrator approval required")
    initialize_ownership(db)
    if db.execute("SELECT 1 FROM ssh_ownership WHERE username = ?", (username,)).fetchone():
        raise ValueError("Ownership record already exists")
    if inspect_identity(username)["status"] != "absent":
        raise ValueError("Existing identity must not be adopted")
    group = grp.getgrnam(MANAGED_GROUP)
    if group.gr_mem:
        raise ValueError("Dedicated group must have no explicit members")
    shell = "/usr/sbin/nologin"
    if not os.path.isfile(shell):
        raise RuntimeError("Restricted shell unavailable")
    subprocess.run(["/usr/sbin/useradd", "--no-create-home", "--home-dir", "/nonexistent",
                    "--gid", MANAGED_GROUP, "--shell", shell, "--password", "!", name],
                   check=True, timeout=30)
    identity = inspect_identity(username)
    # If registration fails, leave the account locked for administrator review.
    register_created_identity(db, username, identity)
    return identity
