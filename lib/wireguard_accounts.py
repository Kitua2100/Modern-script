"""WireGuard peer registry and active subscription selection."""
import ipaddress
import time
from lib.vpn_transport import wireguard_key

def initialize_wireguard_accounts(db):
    db.execute("""CREATE TABLE IF NOT EXISTS wireguard_peers (
        username TEXT PRIMARY KEY REFERENCES accounts(username) ON DELETE CASCADE,
        public_key TEXT NOT NULL UNIQUE,
        address TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
    )""")

def register_wireguard_peer(db, username, public_key, address, now=None):
    row = db.execute("SELECT protocol FROM accounts WHERE username=?", (username,)).fetchone()
    if row is None or row[0] != "wireguard":
        raise ValueError("WireGuard subscription required")
    key = wireguard_key(public_key)
    ip = ipaddress.IPv4Address(address)
    if not any(ip in network for network in __import__("lib.vpn_transport", fromlist=["PRIVATE_NETWORKS"]).PRIVATE_NETWORKS):
        raise ValueError("Private WireGuard peer address required")
    now = int(time.time()) if now is None else now
    with db:
        existing = db.execute("SELECT public_key,address FROM wireguard_peers WHERE username=?", (username,)).fetchone()
        if existing is not None:
            if existing != (key, str(ip)):
                raise ValueError("WireGuard peer already provisioned with different credentials")
            return existing
        db.execute("INSERT INTO wireguard_peers(username,public_key,address,created_at) VALUES (?,?,?,?)",
                   (username,key,str(ip),now))
    return key, str(ip)

def active_wireguard_peers(db, now=None):
    now = int(time.time()) if now is None else now
    return db.execute("""SELECT a.username,p.public_key,p.address
        FROM accounts a JOIN wireguard_peers p ON p.username=a.username
        WHERE a.protocol="wireguard" AND a.enabled=1 AND a.expires_at>?
        ORDER BY a.username""", (now,)).fetchall()

def desired_wireguard_peers(db, now=None):
    return [{"username": name, "public_key": key, "address": address}
            for name,key,address in active_wireguard_peers(db,now)]
