"""Fail-closed SSH lifecycle planning. No host mutations."""
from lib.ssh_policy import validate_subscription
from lib.ssh_ownership import require_owned_identity

def lifecycle_plan(db, username, identity, action, now=None):
    name = require_owned_identity(db, username, identity)
    if action not in ("activate", "suspend", "delete"):
        raise ValueError("Unsupported action")
    if action == "activate":
        row = db.execute("SELECT protocol, enabled, expires_at FROM accounts WHERE username=?", (username,)).fetchone()
        if row is None:
            raise ValueError("Missing subscription")
        validate_subscription(*row, now=now)
    return {"identity": name, "uid": identity["uid"], "action": action,
            "requires_live_enforcement": True}
