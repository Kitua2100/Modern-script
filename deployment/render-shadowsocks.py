#!/usr/bin/env python3
"""Render a single-client shadowsocks-libev server profile."""
import argparse
from ipaddress import ip_address
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.vpn_transport import port_number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listen", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8388)
    parser.add_argument("--password-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        address = ip_address(args.listen)
        if address.is_unspecified or address.is_multicast or address.is_link_local or "%" in args.listen:
            raise ValueError("Select a specific unicast interface address")
        password = args.password_file.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", password):
            raise ValueError("Provide a 32–128 character URL-safe password")
        config = {
            "server": str(address),
            "server_port": port_number(args.port),
            "password": password,
            "method": "aes-256-gcm",
            "timeout": 300,
        }
        with TemporaryDirectory(dir=args.output.parent) as staging:
            staged = Path(staging) / "config.json"
            staged.touch(mode=0o600)
            staged.write_text(json.dumps(config, indent=2) + "\n", encoding="ascii")
            os.link(staged, args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
