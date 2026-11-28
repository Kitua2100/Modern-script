#!/usr/bin/env python3
"""Render private candidate files; never overwrite existing files."""
import argparse
import json
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib.vmess_ws import build_vmess
from lib.vmess_tls import build_tls_vmess, acme_bootstrap
from lib.service_validation import validate_xray

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("domain")
    parser.add_argument("output",type=Path)
    parser.add_argument("--validate",action="store_true")
    parser.add_argument("--tls",action="store_true")
    args=parser.parse_args()
    config,nginx=build_tls_vmess(args.domain,[]) if args.tls else build_vmess(args.domain,[])
    if not args.tls:
        nginx=acme_bootstrap(args.domain)
    if args.validate:
        validate_xray(config)
    os.umask(0o077)
    args.output.mkdir(mode=0o700)
    for name,content in (("config.json",json.dumps(config,indent=2)),("nginx.conf",nginx)):
        with (args.output/name).open("x") as stream:
            stream.write(content+"\n")
    print("Candidate files created with no customers. Review and validate before deployment.")

if __name__=="__main__":
    main()
