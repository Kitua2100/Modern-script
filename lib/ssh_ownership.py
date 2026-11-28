"""Ownership registry; policy compatibility alone never authorizes mutation."""
from lib.ssh_policy import system_username

def initialize_ownership(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ssh_ownership (
        username TEXT PRIMARY KEY,
        system_name TEXT UNIQUE NOT NULL,
        uid INTEGER UNIQUE NOT NULL CHECK(uid >= 1000)
    )""")

def register_created_identity(db, username, identity):
    """Only call after successful creation of a previously absent identity."""
    name = system_username(username)
    uid = identity.get("uid")
    if identity.get("name") != name or identity.get("status") != "policy-compatible":
        raise ValueError("Identity does not satisfy policy")
    if type(uid) is not int or uid < 1000:
        raise ValueError("Invalid UID")
    with db:
        db.execute("INSERT INTO ssh_ownership VALUES (?, ?, ?)", (username, name, uid))

def require_owned_identity(db, username, identity):
    name = system_username(username)
    row = db.execute("SELECT system_name, uid FROM ssh_ownership WHERE username = ?", (username,)).fetchone()
    if row is None or identity.get("status") != "policy-compatible":
        raise ValueError("Unverified ownership")
    if row[0] != name or identity.get("name") != name or row[1] != identity.get("uid"):
        raise ValueError("Identity changed")
    return name
