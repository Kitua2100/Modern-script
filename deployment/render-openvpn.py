#!/usr/bin/env python3
"""Render an OpenVPN server configuration to stdout."""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.vpn_transport import openvpn_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--transport", choices=("tcp", "udp"), required=True)
    parser.add_argument("--openvpn-version", required=True, help="Installed OpenVPN version")
    parser.add_argument("--pki-directory", default="/etc/openvpn/server/modern-script")
    args = parser.parse_args()
    match = re.fullmatch(r"(\d+)\.(\d+)(?:\.\d+)?", args.openvpn_version)
    if not match:
        parser.error("Use a version such as 2.4.12 or 2.6")

    try:
        plan = openvpn_plan(
            args.network, args.port, transport=args.transport,
            version=tuple(map(int, match.groups())),
        )
    except ValueError as exc:
        parser.error(str(exc))

    pki = args.pki_directory.rstrip("/")
    if not re.fullmatch(r"/[A-Za-z0-9._/-]+", pki):
        parser.error("Use an absolute PKI directory without spaces or special characters")
    for directive, value in plan.items():
        if directive != "requires_pki":
            print(f"{directive} {value}")
    print(f"""topology subnet
ca {pki}/ca.crt
cert {pki}/server.crt
key {pki}/server.key
crl-verify {pki}/crl.pem
tls-crypt {pki}/tls-crypt.key
dh none
remote-cert-tls client
keepalive 10 60
persist-key
persist-tun
verb 3""")


if __name__ == "__main__":
    main()
