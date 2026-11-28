"""Build candidate Xray inbound configurations without installing services."""
import uuid
import secrets
import re

PROTOCOLS = ("vmess", "vless", "trojan", "shadowsocks")

def new_credential(protocol):
    if protocol in ("vmess", "vless"):
        return str(uuid.uuid4())
    if protocol in ("trojan", "shadowsocks"):
        return secrets.token_urlsafe(32)
    raise ValueError("Unsupported protocol")

def candidate_inbound(protocol, port, clients):
    if protocol not in PROTOCOLS or type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Invalid protocol or port")
    entries = []
    seen = set()
    for username, credential in clients:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", username) or username in seen:
            raise ValueError("Invalid or duplicate username")
        seen.add(username)
        if protocol in ("vmess", "vless"):
            if str(uuid.UUID(credential)) != credential:
                raise ValueError("Invalid canonical UUID")
            entry = {"id": credential, "email": username}
        else:
            if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", credential):
                raise ValueError("Invalid credential")
            entry = {"password": credential, "email": username}
            if protocol == "shadowsocks":
                entry["method"] = "aes-256-gcm"
        entries.append(entry)
    settings = {"clients": entries}
    if protocol == "vless":
        settings["decryption"] = "none"
    if protocol == "shadowsocks":
        settings["network"] = "tcp,udp"
    return {"tag": "modern-" + protocol, "listen": "127.0.0.1", "port": port,
            "protocol": protocol, "settings": settings}
