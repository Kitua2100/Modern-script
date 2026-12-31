#!/usr/bin/env python3
"""Manage OpenVPN client certificates in an existing protected Easy-RSA PKI."""
import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.openvpn_pki import issue_client, issued_clients, renew_client, revoke_client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pki-dir", type=Path, default=Path("/etc/openvpn/server/modern-script"))
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("issue", "renew", "revoke"):
        command = actions.add_parser(action)
        command.add_argument("name")
    actions.add_parser("list")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run OpenVPN PKI administration as root")
    try:
        if args.action == "issue":
            result = issue_client(args.pki_dir, args.name)
            print(f"Issued {args.name}; private key: {result['private_key']}")
        elif args.action == "renew":
            renew_client(args.pki_dir, args.name)
            print(f"Renewed {args.name}; distribute the newly issued client profile securely.")
        elif args.action == "revoke":
            crl = revoke_client(args.pki_dir, args.name)
            print(f"Revoked {args.name}; updated CRL: {crl}")
            print("Ensure the running OpenVPN service reloads this CRL before treating access as revoked.")
        else:
            for item in issued_clients(args.pki_dir):
                print(f"{item['name']}\\t{item['status']}")
    except (ValueError, PermissionError, OSError, RuntimeError):
        parser.error("OpenVPN PKI operation failed; inspect the protected administrator journal.")
    except Exception as exc:
        # Avoid printing subprocess output that could contain sensitive PKI data.
        parser.error(f"OpenVPN PKI operation failed ({type(exc).__name__}).")


if __name__ == "__main__":
    main()
