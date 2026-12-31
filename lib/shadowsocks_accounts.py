"""Per-account Shadowsocks credentials and port allocation."""
import time
from lib.xray_config import new_credential

PORT_START = 20000
PORT_END = 29999

def initialize_shadowsocks_accounts(db):
    db.execute("""CREATE TABLE IF NOT EXISTS shadowsocks_credentials (
        username TEXT PRIMARY KEY REFERENCES accounts(username) ON DELETE CASCADE,
        password TEXT NOT NULL UNIQUE,
        port INTEGER NOT NULL UNIQUE CHECK(port BETWEEN 20000 AND 29999)
    )""")

def ensure_shadowsocks_credential(db, username):
    row = db.execute("SELECT protocol FROM accounts WHERE username=?", (username,)).fetchone()
    if row is None or row[0] != "shadowsocks":
        raise ValueError("Shadowsocks subscription required")
    with db:
        existing = db.execute("SELECT password,port FROM shadowsocks_credentials WHERE username=?", (username,)).fetchone()
        if existing is not None:
            return existing
        used = {row[0] for row in db.execute("SELECT port FROM shadowsocks_credentials")}
        port = next((candidate for candidate in range(PORT_START, PORT_END + 1) if candidate not in used), None)
        if port is None:
            raise RuntimeError("Shadowsocks port pool exhausted")
        password = new_credential("shadowsocks")
        db.execute("INSERT INTO shadowsocks_credentials(username,password,port) VALUES (?,?,?)",
                   (username,password,port))
    return password, port

def active_shadowsocks_clients(db, now=None):
    now = int(time.time()) if now is None else now
    return db.execute("""SELECT a.username,c.password,c.port FROM accounts a
        JOIN shadowsocks_credentials c ON c.username=a.username
        WHERE a.protocol="shadowsocks" AND a.enabled=1 AND a.expires_at>?
        ORDER BY a.username""", (now,)).fetchall()

def all_shadowsocks_accounts(db):
    return db.execute("""SELECT a.username,c.password,c.port,a.enabled,a.expires_at
        FROM accounts a JOIN shadowsocks_credentials c ON c.username=a.username
        WHERE a.protocol="shadowsocks" ORDER BY a.username""").fetchall()
