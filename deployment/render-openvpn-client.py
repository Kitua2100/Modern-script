#!/usr/bin/env python3
"""Create a private, self-contained OpenVPN client profile."""
import argparse
from ipaddress import ip_address
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.vpn_transport import port_number

LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
CERTIFICATE = r"-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\n]+\n-----END CERTIFICATE-----"
PRIVATE_KEY = r"-----BEGIN ((?:RSA |EC |ENCRYPTED )?PRIVATE KEY)-----\n[A-Za-z0-9+/=\n]+\n-----END \1-----"
TLS_CRYPT_KEY = r"-----BEGIN OpenVPN Static key V1-----\n(?:[0-9a-fA-F]{32}\n){16}-----END OpenVPN Static key V1-----"


def read_block(path, pattern):
    content = path.read_text(encoding="ascii")
    # Easy-RSA and OpenVPN may write comments before the PEM block.
    start = content.find("-----BEGIN ")
    if start < 0 or not re.fullmatch(pattern, content[start:].strip()):
        raise ValueError(f"Invalid credential file: {path}")
    return content[start:].strip()


def render(args):
    try:
        ip_address(args.host)
    except ValueError:
        if len(args.host) > 253 or not re.fullmatch(rf"{LABEL}(?:\.{LABEL})*", args.host):
            raise ValueError("Use a DNS hostname or IP address") from None

    if "%" in args.host or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", args.server_name):
        raise ValueError("Use an unscoped address and a valid server certificate common name")

    protocol = "tcp-client" if args.transport == "tcp" else "udp"
    lines = [
        "client",
        *(["auth-user-pass", "auth-nocache"] if getattr(args, "auth_user_pass", False) else []),
        "dev tun",
        f"proto {protocol}",
        f"remote {args.host} {port_number(args.port)}",
        "resolv-retry infinite",
        "nobind",
        "persist-key",
        "persist-tun",
        "remote-cert-tls server",
        f"verify-x509-name {args.server_name} name",
        "tls-version-min 1.2",
        "verb 3",
    ]
    for tag, path, pattern in (
        ("ca", args.ca, CERTIFICATE),
        ("cert", args.cert, CERTIFICATE),
        ("key", args.key, PRIVATE_KEY),
        ("tls-crypt", args.tls_crypt, TLS_CRYPT_KEY),
    ):
        lines.extend((f"<{tag}>", read_block(path, pattern), f"</{tag}>"))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--transport", choices=("tcp", "udp"), required=True)
    parser.add_argument("--server-name", required=True, help="Server certificate common name")
    parser.add_argument("--auth-user-pass", action="store_true", help="Require ModernScript subscription credentials")
    for flag in ("ca", "cert", "key", "tls-crypt", "output"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    args = parser.parse_args()

    try:
        profile = render(args)
        with TemporaryDirectory(dir=args.output.parent) as staging:
            staged = Path(staging) / "profile.ovpn"
            staged.touch(mode=0o600)
            staged.write_text(profile, encoding="ascii")
            # Publish a complete profile without replacing an existing file.
            os.link(staged, args.output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
