"""Build TLS WebSocket routes for the supported Xray protocols."""
from lib.service_validation import xray_document
from lib.vmess_tls import acme_bootstrap
from lib.vpn_transport import tls_plan, websocket_settings
from lib.xray_config import candidate_inbound

ROUTES = (
    ("vmess", "/vmess", 10089),
    ("vless", "/vless", 10087),
    ("trojan", "/trojan-ws", 10088),
)


def build_ws_bundle(domain, credentials, *, split_nginx=False):
    tls = tls_plan(domain)
    inbounds = []
    locations = []
    for protocol, path, port in ROUTES:
        clients = credentials.get(protocol)
        if not isinstance(clients, dict) or not all(
            isinstance(value, str) for value in clients.values()
        ):
            raise ValueError(f"Provide a {protocol} username-to-credential object")
        if len(set(clients.values())) != len(clients):
            raise ValueError(f"Each {protocol} credential must be unique")
        if not clients:
            continue
        inbound = candidate_inbound(protocol, port, clients.items())
        inbound["streamSettings"] = websocket_settings(path)
        inbounds.append(inbound)
        locations.append(f"""    location = {path} {{
        proxy_pass http://127.0.0.1:{port};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_read_timeout 300s;
    }}""")

    site = f"""server {{
    listen 443 ssl;
    server_name {tls['domain']};
    ssl_certificate {tls['certificate']};
    ssl_certificate_key {tls['private_key']};
    ssl_protocols TLSv1.2 TLSv1.3;
{chr(10).join(locations)}
    location / {{ return 404; }}
}}
"""
    config = xray_document(inbounds)
    bootstrap = acme_bootstrap(tls["domain"])
    if split_nginx:
        return config, bootstrap, site
    return config, bootstrap + site
