"""Build the combined live WebSocket Xray configuration from subscriptions."""
from lib.vmess_accounts import active_clients as active_vmess_clients
from lib.xray_accounts import desired_xray_clients
from lib.xray_ws_bundle import build_ws_bundle

def desired_ws_config(db, domain, now=None):
    credentials = {"vmess": dict(active_vmess_clients(db, now))}
    credentials.update(desired_xray_clients(db, now))
    config, _bootstrap, _https = build_ws_bundle(domain, credentials, split_nginx=True)
    return config
