#!/usr/bin/env python3
"""Synchronize desired VMess clients into the dedicated service."""
import argparse
import fcntl
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib.vmess_accounts import desired_config
from lib.service_validation import validate_xray

ROOT=Path("/etc/modern-vmess")
def atomic_write(path,data):
    fd,name=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def service(action):
    subprocess.run(["/usr/bin/systemctl",action,"modern-vmess.service"],check=True,timeout=45)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("domain")
    args=parser.parse_args()
    if os.geteuid()!=0:
        raise SystemExit("Administrator required")
    os.umask(0o077)
    if ROOT.is_symlink() or ROOT.stat().st_uid!=0 or ROOT.stat().st_mode & 0o077:
        raise SystemExit("Unsafe configuration directory")
    with (ROOT/"sync.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        database=Path("/root/.modern-script/accounts.db")
        if database.is_symlink() or database.stat().st_uid!=0 or database.stat().st_mode & 0o077:
            raise SystemExit("Unsafe database")
        db=sqlite3.connect(database.as_uri()+"?mode=ro",uri=True)
        try:
            config=desired_config(db,args.domain)
        finally:
            db.close()
        validate_xray(config)
        path=ROOT/"config.json"
        data=(json.dumps(config,sort_keys=True,indent=2)+"\n").encode()
        if path.exists() and path.read_bytes()==data:
            service("is-active")
            return
        # Stop first so removed clients cannot remain connected after a failed restart.
        service("stop")
        if path.exists():
            atomic_write(ROOT/"config.previous.json",path.read_bytes())
        atomic_write(path,data)
        try:
            service("start")
            service("is-active")
        except Exception:
            service("stop")
            raise
        print("VMess configuration synchronized; existing connections were interrupted.")

if __name__=="__main__":
    main()
