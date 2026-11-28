"""Consistent SQLite backup to a new private file."""
import os
import sqlite3

def backup_database(db, destination):
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        target = sqlite3.connect(destination)
        try:
            db.backup(target)
            if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Backup integrity check failed")
        finally:
            target.close()
    except BaseException:
        os.unlink(destination)
        raise
