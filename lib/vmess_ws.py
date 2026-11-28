"""Generate matching VMess WebSocket and Nginx configurations."""
from lib.xray_config import candidate_inbound
from lib.vpn_transport import websocket_settings, tls_plan
from lib.service_validation import xray_document

def build_vmess(domain, clients, path="/vmess", port=10086):
    domain=tls_plan(domain)["domain"]
    inbound=candidate_inbound("vmess",port,clients)
    inbound["streamSettings"]=websocket_settings(path)
    config=xray_document([inbound])
    nginx=f"""server {{
    listen 80;
    server_name {domain};
    location = {path} {{
        proxy_pass http://127.0.0.1:{port};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 300s;
    }}
    location / {{ return 404; }}
}}
"""
    return config,nginx
