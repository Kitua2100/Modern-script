"""Inspect local account identities without changing server access."""
import pwd
import grp
import os
from lib.ssh_policy import system_username, verify_managed_identity

def inspect_identity(username):
    name = system_username(username)
    try:
        account = pwd.getpwnam(name)
    except KeyError:
        return {"name": name, "status": "absent"}
    try:
        primary = grp.getgrgid(account.pw_gid).gr_name
        supplementary = [
            grp.getgrgid(gid).gr_name
            for gid in os.getgrouplist(name, account.pw_gid)
            if gid != account.pw_gid
        ]
        verify_managed_identity(name, account.pw_uid, primary, supplementary, account.pw_shell)
    except (KeyError, ValueError, OSError):
        return {"name": name, "status": "conflict"}
    return {"name": name, "status": "policy-compatible", "uid": account.pw_uid}
