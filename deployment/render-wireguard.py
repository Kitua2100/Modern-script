#!/usr/bin/env python3
"""Render one side of a WireGuard tunnel for a single test client."""
import argparse
from ipaddress import IPv4Interface, ip_address
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.vpn_transport import PRIVATE_NETWORKS, port_number, tls_plan, wireguard_key, wireguard_peer


def render(args):
    server = IPv4Interface(args.server_address)
    client = IPv4Interface(args.client_address)
    if (
        server.network != client.network
        or server.ip == client.ip
        or server.network.prefixlen > 30
        or not any(server.network.subnet_of(network) for network in PRIVATE_NETWORKS)
        or any(
            address.ip in (server.network.network_address, server.network.broadcast_address)
            for address in (server, client)
        )
    ):
        raise ValueError("Use distinct host addresses on the same private IPv4 subnet")

    local, remote = (server, client) if args.role == "server" else (client, server)
    private_key = wireguard_key(args.private_key.read_text(encoding="ascii").strip())
    peer = wireguard_peer(args.peer_public_key.read_text(encoding="ascii").strip(), remote.ip)
    port = port_number(args.port)
    lines = [
        "[Interface]",
        f"PrivateKey = {private_key}",
        f"Address = {local.ip}/32",
    ]
    if args.role == "server":
        if args.endpoint:
            raise ValueError("The endpoint is only used in the client profile")
        lines.append(f"ListenPort = {port}")
    elif not args.endpoint:
        raise ValueError("The client profile requires a server endpoint")

    lines.extend(("", "[Peer]", f"PublicKey = {peer['PublicKey']}", f"AllowedIPs = {peer['AllowedIPs']}"))
    if args.role == "client":
        try:
            address = ip_address(args.endpoint)
        except ValueError:
            host = tls_plan(args.endpoint)["domain"]
        else:
            if "%" in args.endpoint:
                raise ValueError("Use an unscoped endpoint")
            host = f"[{address}]" if address.version == 6 else str(address)
        lines.append(f"Endpoint = {host}:{port}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("server", "client"))
    parser.add_argument("--server-address", required=True, help="Server IPv4 address with prefix")
    parser.add_argument("--client-address", required=True, help="Client IPv4 address with prefix")
    parser.add_argument("--port", type=int, default=51820)
    parser.add_argument("--endpoint", help="Server DNS name or IP address for the client")
    parser.add_argument("--private-key", type=Path, required=True)
    parser.add_argument("--peer-public-key", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    try:
        config = render(args)
        with TemporaryDirectory(dir=args.output.parent) as staging:
            staged = Path(staging) / "wg.conf"
            staged.touch(mode=0o600)
            staged.write_text(config, encoding="ascii")
            os.link(staged, args.output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
