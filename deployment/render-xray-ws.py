#!/usr/bin/env python3
"""Render Xray and Nginx candidates under a new private directory."""
import argparse
import json
import os
from pathlib import Path
from subprocess import TimeoutExpired
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.service_validation import validate_xray
from lib.xray_ws_bundle import build_ws_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain", nargs="?")
    parser.add_argument("--prompt-domain", action="store_true")
    parser.add_argument("clients", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()
    if args.prompt_domain == (args.domain is not None):
        parser.error("Provide a domain or use --prompt-domain")
    if args.prompt_domain:
        try:
            args.domain = input("Enter your VPN domain name (for example, vpn.example.com): ").strip()
        except (EOFError, KeyboardInterrupt):
            parser.exit(1, "\nSetup cancelled.\n")
    try:
        credentials = json.loads(args.clients.read_text(encoding="utf-8"))
        if not isinstance(credentials, dict):
            raise ValueError("Expected a JSON credential object")
        config, bootstrap, https = build_ws_bundle(
            args.domain, credentials, split_nginx=True
        )
        if args.validate:
            validate_xray(config)
        os.umask(0o077)
        args.output.mkdir(mode=0o700)
        generated = []
        try:
            for name, content in (("config.json", json.dumps(config, indent=2) + "\n"),
                                  ("nginx.conf", https),
                                  ("nginx-http.conf", bootstrap)):
                path = args.output / name
                with path.open("x", encoding="utf-8") as stream:
                    generated.append(path)
                    stream.write(content)
        except OSError:
            for path in generated:
                path.unlink()
            args.output.rmdir()
            raise
    except TimeoutExpired:
        parser.error("Xray configuration validation timed out")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
