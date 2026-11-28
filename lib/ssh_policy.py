"""Validation and safety policy for future SSH provisioning."""
import re
import time

MANAGED_PREFIX = "msvpn_"
MANAGED_GROUP = "msvpn_clients"

def system_username(username):
    if not isinstance(username, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,23}", username):
        raise ValueError("SSH username must be 1-24 lowercase safe characters")
    return MANAGED_PREFIX + username

def validate_subscription(protocol, enabled, expires_at, now=None):
    if now is None:
        now = int(time.time())
    if protocol != "ssh":
        raise ValueError("Not an SSH subscription")
    if enabled != 1 or type(expires_at) is not int or expires_at <= now:
        raise ValueError("Subscription is disabled or expired")

def verify_managed_identity(name, uid, primary_group, supplementary_groups, shell):
    if not re.fullmatch(r"msvpn_[a-z][a-z0-9_-]{0,23}", name):
        raise ValueError("Not a managed account name")
    if uid < 1000 or primary_group != MANAGED_GROUP or supplementary_groups:
        raise ValueError("Unsafe account identity")
    if shell not in ("/usr/sbin/nologin", "/sbin/nologin"):
        raise ValueError("Interactive shell not permitted")
    return True
