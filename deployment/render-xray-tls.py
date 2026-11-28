#!/usr/bin/env python3
"""Render a private Xray test configuration from a local credential file."""
import argparse
import json
import os
from pathlib import Path
from subprocess import TimeoutExpired
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.service_validation import validate_xray
from lib.xray_tls import build_direct_tls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listen", default="127.0.0.1")
    parser.add_argument("--vless-port", type=int, default=8443)
    parser.add_argument("--trojan-port", type=int, default=8444)
    for flag in ("clients", "certificate", "private-key", "output"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()

    try:
        clients = json.loads(args.clients.read_text(encoding="utf-8"))
        if not isinstance(clients, dict) or any(
            not isinstance(clients.get(protocol), dict)
            or any(not isinstance(value, str) for value in clients[protocol].values())
            for protocol in ("vless", "trojan")
        ):
            raise ValueError("Provide vless and trojan objects mapping usernames to credentials")
        config = build_direct_tls(
            clients["vless"].items(), clients["trojan"].items(),
            listen=args.listen, vless_port=args.vless_port, trojan_port=args.trojan_port,
            certificate=args.certificate, private_key=args.private_key,
        )
        if args.validate:
            validate_xray(config)
        with TemporaryDirectory(dir=args.output.parent) as staging:
            staged = Path(staging) / "config.json"
            staged.touch(mode=0o600)
            staged.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
            os.link(staged, args.output)
    except TimeoutExpired:
        parser.error("Xray configuration validation timed out")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
