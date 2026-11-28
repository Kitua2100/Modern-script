"""VMess subscription credentials and desired configuration."""
import base64
import json
import time
from lib.xray_config import new_credential
from lib.vmess_tls import build_tls_vmess
from lib.vpn_transport import tls_plan, websocket_settings

def initialize_vmess(db):
    db.execute("CREATE TABLE IF NOT EXISTS vmess_credentials (username TEXT PRIMARY KEY REFERENCES accounts(username) ON DELETE CASCADE, credential TEXT UNIQUE NOT NULL)")

def ensure_credential(db, username):
    with db:
        row=db.execute("SELECT protocol FROM accounts WHERE username=?", (username,)).fetchone()
        if row is None or row[0]!="vmess":
            raise ValueError("VMess subscription required")
        db.execute("INSERT OR IGNORE INTO vmess_credentials VALUES (?,?)",(username,new_credential("vmess")))
        return db.execute("SELECT credential FROM vmess_credentials WHERE username=?",(username,)).fetchone()[0]

def active_clients(db, now=None):
    now=int(time.time()) if now is None else now
    return db.execute("""SELECT a.username,c.credential FROM accounts a JOIN vmess_credentials c
        ON a.username=c.username WHERE a.protocol='vmess' AND a.enabled=1 AND a.expires_at>? ORDER BY a.username""",(now,)).fetchall()

def desired_config(db, domain, now=None):
    return build_tls_vmess(domain,active_clients(db,now))[0]

def connection_link(db, username, domain, now=None, path="/vmess"):
    domain=tls_plan(domain)["domain"]
    websocket_settings(path)
    clients=dict(active_clients(db,now))
    if username not in clients:
        raise ValueError("Active VMess subscription required")
    data={"v":"2","ps":username,"add":domain,"port":"443","id":clients[username],
          "aid":"0","scy":"auto","net":"ws","type":"none","host":domain,"path":path,"tls":"tls","sni":domain}
    return "vmess://"+base64.b64encode(json.dumps(data,separators=(",",":")).encode()).decode()
