"""Render HTTPS WebSocket configuration with explicit ACME webroot."""
from lib.vmess_ws import build_vmess
from lib.vpn_transport import tls_plan

def build_tls_vmess(domain, clients, path="/vmess", port=10086):
    plan=tls_plan(domain)
    domain=plan["domain"]
    config,http=build_vmess(domain,clients,path,port)
    https=http.replace("listen 80;", "listen 443 ssl;\n    ssl_certificate "+plan["certificate"]+";\n    ssl_certificate_key "+plan["private_key"]+";\n    ssl_protocols TLSv1.2 TLSv1.3;")
    redirect=f"""server {{
    listen 80;
    server_name {domain};
    location ^~ /.well-known/acme-challenge/ {{
        root /var/www/modern-vmess-acme;
        default_type text/plain;
    }}
    location / {{ return 301 https://{domain}$request_uri; }}
}}
"""
    return config,redirect+https

def acme_bootstrap(domain):
    domain=tls_plan(domain)["domain"]
    return f"""server {{
    listen 80;
    server_name {domain};
    location ^~ /.well-known/acme-challenge/ {{ root /var/www/modern-vmess-acme; }}
    location / {{ return 404; }}
}}
"""
