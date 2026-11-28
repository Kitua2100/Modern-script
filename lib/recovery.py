"""Offline recovery and firewall review helpers."""
import os
import sqlite3
import subprocess
from lib.backup import backup_database

def restore_to_new_file(source, destination):
    if not os.path.isfile(source):
        raise ValueError("Backup missing")
    from pathlib import Path
    db = sqlite3.connect(Path(source).resolve().as_uri()+"?mode=ro", uri=True)
    try:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Corrupt backup")
        backup_database(db, destination)
    finally:
        db.close()

def firewall_review(ports, management_port=22):
    if type(management_port) is not int or not 1 <= management_port <= 65535:
        raise ValueError("Invalid management port")
    result = set()
    for protocol, port in ports:
        if protocol not in ("tcp","udp") or type(port) is not int or not 1024 <= port <= 65535 or port == management_port:
            raise ValueError("Invalid or conflicting service port")
        result.add((protocol,port))
    return {"preserve_management_port":management_port,"requested_ports":sorted(result),"apply":False}

def update_review(repository):
    def git(*args):
        return subprocess.run(["git","-C",repository,*args],check=True,capture_output=True,text=True,timeout=15).stdout.strip()
    if git("status","--porcelain"):
        raise ValueError("Working tree is not clean")
    current = git("rev-parse","HEAD")
    target = git("rev-parse","--verify","refs/remotes/origin/main")
    git("merge-base","--is-ancestor",current,target)
    return {"current":current,"candidate":target,"rollback_commit":current,"requires_review":True}
