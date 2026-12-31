#!/usr/bin/env python3
"""Render an OpenVPN server configuration to stdout."""
import argparse
from ipaddress import ip_address
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.vpn_transport import openvpn_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listen", help="Optional local listener IP address")
    parser.add_argument("--pki-dir", default="/etc/openvpn/server/modern-script",
                        help="Absolute directory containing the server PKI files")
    parser.add_argument("--network", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--transport", choices=("tcp", "udp"), required=True)
    parser.add_argument("--openvpn-version", required=True, help="Installed OpenVPN version")
    parser.add_argument("--account-auth", action="store_true", help="Require ModernScript subscription credentials")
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

    pki = args.pki_dir.rstrip("/")
    if not re.fullmatch(r"/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", pki):
        parser.error("Use an absolute PKI directory with plain path components")
    if any(part in (".", "..") for part in pki.split("/")):
        parser.error("Use a normalized PKI directory")
    if args.listen is not None:
        try:
            address = ip_address(args.listen)
        except ValueError:
            parser.error("Use a local IPv4 or IPv6 listener address")
        if address.is_unspecified or address.is_multicast or "%" in args.listen:
            parser.error("Use a specific unicast listener address")
        print(f"local {address}")
    for directive, value in plan.items():
        if directive != "requires_pki":
            print(f"{directive} {value}")
    account_auth = ""
    if args.account_auth:
        account_auth = f"""script-security 2
auth-user-pass-verify /usr/local/libexec/modern-openvpn-auth via-file
username-as-common-name
management /run/openvpn-server/modern-{args.transport}.sock unix
user nobody
group openvpn-auth
"""
    print(f"""topology subnet
ca {pki}/ca.crt
cert {pki}/server.crt
key {pki}/server.key
crl-verify {pki}/crl.pem
tls-crypt {pki}/tls-crypt.key
dh none
remote-cert-tls client
keepalive 10 60
{account_auth}persist-key
persist-tun
verb 3""")


if __name__ == "__main__":
    main()
