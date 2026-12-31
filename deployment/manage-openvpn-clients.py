#!/usr/bin/env python3
"""Manage OpenVPN client certificates in an existing protected Easy-RSA PKI."""
import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.openvpn_pki import issue_client, issued_clients, renew_client, revoke_client, export_client_profile, reload_openvpn_instances


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pki-dir", type=Path, default=Path("/etc/openvpn/server/modern-script"))
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("issue", "renew", "revoke"):
        command = actions.add_parser(action)
        command.add_argument("name")
    export = actions.add_parser("export", help="Create a private self-contained client profile")
    export.add_argument("name")
    export.add_argument("--host", required=True)
    export.add_argument("--port", type=int, required=True)
    export.add_argument("--transport", choices=("tcp", "udp"), required=True)
    export.add_argument("--server-name", required=True)
    export.add_argument("--tls-crypt", type=Path, required=True)
    export.add_argument("--output", type=Path, required=True)
    actions.add_parser("list")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run OpenVPN PKI administration as root")
    try:
        if args.action == "issue":
            issue_client(args.pki_dir, args.name)
            print(f"Issued {args.name}; export a client profile with the export command.")
        elif args.action == "renew":
            renew_client(args.pki_dir, args.name)
            print(f"Renewed {args.name}; distribute the newly issued client profile securely.")
        elif args.action == "export":
            profile = export_client_profile(
                args.pki_dir, args.name, host=args.host, port=args.port,
                transport=args.transport, server_name=args.server_name,
                tls_crypt=args.tls_crypt, output=args.output,
            )
            print(f"Created private client profile: {profile}")
        elif args.action == "revoke":
            crl = revoke_client(args.pki_dir, args.name)
            restarted = reload_openvpn_instances()
            print(f"Revoked {args.name}; updated CRL: {crl}")
            if restarted:
                print("Restarted managed listeners (all sessions on those listeners were disconnected): " + ", ".join(restarted))
            else:
                print("No managed OpenVPN listeners were active; the updated CRL will be loaded on their next start.")
        else:
            for item in issued_clients(args.pki_dir):
                print(f"{item['name']}\t{item['status']}")
    except (ValueError, PermissionError, OSError, RuntimeError):
        parser.error("OpenVPN PKI operation failed; inspect the protected administrator journal.")
    except Exception as exc:
        # Avoid printing subprocess output that could contain sensitive PKI data.
        parser.error(f"OpenVPN PKI operation failed ({type(exc).__name__}).")


if __name__ == "__main__":
    main()
