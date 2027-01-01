"""Build TLS WebSocket and gRPC routes for supported Xray protocols."""
from lib.service_validation import xray_document
from lib.vmess_tls import acme_bootstrap
from lib.vpn_transport import tls_plan, websocket_settings
from lib.xray_config import candidate_inbound

ROUTES = (
    ("vmess", "/vmess", 10089, "/grpc-vmess", 11089),
    ("vless", "/vless", 10087, "/grpc-vless", 11087),
    ("trojan", "/trojan-ws", 10088, "/grpc-trojan", 11088),
)


def _grpc_settings(service_name):
    if not service_name.startswith("grpc-") or not service_name.replace("-", "").isalnum():
        raise ValueError("Invalid gRPC service name")
    return {"network": "grpc", "security": "none",
            "grpcSettings": {"serviceName": service_name, "multiMode": False}}


def build_ws_bundle(domain, credentials, *, split_nginx=False):
    """Build both transports; retain the legacy public function name."""
    tls = tls_plan(domain)
    inbounds, locations = [], []
    for protocol, ws_path, ws_port, grpc_path, grpc_port in ROUTES:
        clients = credentials.get(protocol)
        if not isinstance(clients, dict) or not all(isinstance(v, str) for v in clients.values()):
            raise ValueError(f"Provide a {protocol} username-to-credential object")
        if len(set(clients.values())) != len(clients):
            raise ValueError(f"Each {protocol} credential must be unique")
        if not clients:
            continue
        ws = candidate_inbound(protocol, ws_port, clients.items())
        ws["tag"] = "modern-" + protocol + "-ws"
        ws["streamSettings"] = websocket_settings(ws_path)
        inbounds.append(ws)
        locations.append(f'''    location = {ws_path} {{
        proxy_pass http://127.0.0.1:{ws_port};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_read_timeout 300s;
    }}''')
        grpc = candidate_inbound(protocol, grpc_port, clients.items())
        grpc["tag"] = "modern-" + protocol + "-grpc"
        grpc["streamSettings"] = _grpc_settings(grpc_path.lstrip("/"))
        inbounds.append(grpc)
        locations.append(f'''    location = {grpc_path} {{
        grpc_pass grpc://127.0.0.1:{grpc_port};
        grpc_set_header Host $host;
        grpc_read_timeout 300s;
        grpc_send_timeout 300s;
    }}''')
    site = f"""server {{
    listen 443 ssl http2;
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
