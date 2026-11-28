#!/usr/bin/env python3
"""Explicit certificate issuance after administrator configures ACME webroot."""
import argparse
import os
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib.vpn_transport import tls_plan

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("domain")
    parser.add_argument("email")
    args=parser.parse_args()
    domain=tls_plan(args.domain)["domain"]
    if os.geteuid()!=0:
        raise SystemExit("Administrator required")
    if not Path("/var/www/modern-vmess-acme").is_dir():
        raise SystemExit("Configure ACME webroot first")
    subprocess.run(["/usr/sbin/nginx","-t"],check=True,timeout=30)
    if input("Confirm DNS and ACME webroot are configured; type ISSUE: ")!="ISSUE":
        raise SystemExit("Cancelled")
    subprocess.run(["/usr/bin/certbot","certonly","--webroot","-w","/var/www/modern-vmess-acme","--cert-name",domain,"-d",domain,"--email",args.email,"--agree-tos","--non-interactive"],check=True,timeout=300)

if __name__=="__main__":
    main()
