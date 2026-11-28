"""Candidate VPN transport settings; no service installation or firewall changes."""
import ipaddress
import re
import base64
import binascii

PRIVATE_NETWORKS = tuple(
    ipaddress.IPv4Network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)

def port_number(port):
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Invalid port")
    return port

def openvpn_plan(network, port=1194, *, transport="udp", version=(2, 5)):
    subnet = ipaddress.IPv4Network(network, strict=True)
    if not any(subnet.subnet_of(n) for n in PRIVATE_NETWORKS) or not 16 <= subnet.prefixlen <= 28:
        raise ValueError("Use a private IPv4 subnet with prefix 16-28")
    if transport not in ("udp", "tcp"):
        raise ValueError("Use udp or tcp for the OpenVPN transport")
    if version < (2, 4):
        raise ValueError("OpenVPN 2.4 or later is required")

    ciphers = "AES-256-GCM:AES-128-GCM"
    cipher_option = "ncp-ciphers" if version < (2, 5) else "data-ciphers"
    plan = {
        "port": port_number(port),
        "proto": "tcp-server" if transport == "tcp" else "udp",
        "dev": "tun",
        "server": f"{subnet.network_address} {subnet.netmask}",
        cipher_option: ciphers,
        "tls-version-min": "1.2",
        "requires_pki": True,
    }
    if cipher_option == "ncp-ciphers":
        plan["cipher"] = "AES-256-GCM"
    return plan

def wireguard_key(encoded):
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError, binascii.Error):
        raise ValueError("Invalid WireGuard key") from None
    if len(raw) != 32 or raw == bytes(32):
        raise ValueError("Invalid WireGuard key")
    return base64.b64encode(raw).decode("ascii")

def wireguard_peer(public_key, address):
    key = wireguard_key(public_key)
    ip = ipaddress.IPv4Address(address)
    if not any(ip in network for network in PRIVATE_NETWORKS):
        raise ValueError("Private peer address required")
    return {"PublicKey":key,"AllowedIPs":str(ip)+"/32"}

def websocket_settings(path):
    if not isinstance(path,str) or not re.fullmatch(r"/[A-Za-z0-9_-]{1,64}",path):
        raise ValueError("Invalid WebSocket path")
    return {"network":"ws","wsSettings":{"path":path}}

def tls_plan(domain):
    if not isinstance(domain,str) or len(domain)>253 or not re.fullmatch(r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}",domain):
        raise ValueError("Invalid DNS hostname")
    domain=domain.lower()
    return {"domain":domain,"certificate":"/etc/letsencrypt/live/"+domain+"/fullchain.pem","private_key":"/etc/letsencrypt/live/"+domain+"/privkey.pem","requires_certificate":True}
