"""Validate public-key input before any future credential installation."""
import base64
import binascii
import struct
import hashlib

def validate_ed25519_key(value):
    if not isinstance(value, str) or len(value) > 4096 or any(c in value for c in "\r\n\x00"):
        raise ValueError("Invalid public key")
    parts = value.split()
    if len(parts) < 2 or parts[0] != "ssh-ed25519":
        raise ValueError("Only plain Ed25519 public keys supported")
    try:
        blob = base64.b64decode(parts[1], validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("Invalid key encoding") from None
    prefix = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32)
    if len(blob) != len(prefix) + 32 or not blob.startswith(prefix):
        raise ValueError("Invalid Ed25519 key structure")
    canonical = "ssh-ed25519 " + base64.b64encode(blob).decode("ascii")
    fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode("ascii").rstrip("=")
    return canonical, fingerprint
