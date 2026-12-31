#!/usr/bin/env python3
"""Synchronize desired VMess clients into the dedicated service."""
import argparse
import fcntl
import grp
import json
import os
import sqlite3
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lib.vmess_accounts import desired_config
from lib.database_path import database_path, validate_database_file
from lib.service_validation import validate_xray

ROOT=Path("/etc/modern-vmess")
SERVICE_GROUP="modern-vmess"

def atomic_write(path,data,mode=0o600,group_gid=None):
    fd,name=tempfile.mkstemp(dir=path.parent)
    try:
        os.fchmod(fd,mode)
        if group_gid is not None:
            os.fchown(fd,0,group_gid)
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
    try:
        service_group=grp.getgrnam(SERVICE_GROUP)
        root_stat=ROOT.lstat()
    except (KeyError,FileNotFoundError):
        raise SystemExit("Run deployment/install-vmess.sh to prepare the service account and directory")
    if (not stat.S_ISDIR(root_stat.st_mode) or root_stat.st_uid!=0
            or root_stat.st_gid!=service_group.gr_gid
            or stat.S_IMODE(root_stat.st_mode)!=0o750):
        raise SystemExit("Unsafe VMess configuration directory; expected root:modern-vmess mode 0750")
    with (ROOT/"sync.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        database=database_path()
        validate_database_file(database)
        db=sqlite3.connect(database.as_uri()+"?mode=ro",uri=True)
        try:
            config=desired_config(db,args.domain)
        finally:
            db.close()
        validate_xray(config)
        path=ROOT/"config.json"
        if path.is_symlink():
            raise SystemExit("Refusing symlinked VMess configuration")
        data=(json.dumps(config,sort_keys=True,indent=2)+"\n").encode()
        group_gid=service_group.gr_gid
        if path.exists():
            current=path.lstat()
            if not stat.S_ISREG(current.st_mode) or current.st_uid!=0 or current.st_mode & 0o007:
                raise SystemExit("Unsafe existing VMess configuration file")
            if (path.read_bytes()==data and current.st_gid==group_gid
                    and stat.S_IMODE(current.st_mode)==0o640):
                service("is-active")
                return
        # Stop first so removed clients cannot remain connected after a failed restart.
        service("stop")
        previous=ROOT/"config.previous.json"
        if path.exists():
            atomic_write(previous,path.read_bytes())
        atomic_write(path,data,mode=0o640,group_gid=group_gid)
        try:
            service("start")
            service("is-active")
        except Exception:
            service("stop")
            raise
        print("VMess configuration synchronized; existing connections were interrupted.")

if __name__=="__main__":
    main()
