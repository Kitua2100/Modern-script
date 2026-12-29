"""Canonical per-administrator SQLite database location and safety checks."""
import os
import pwd
import stat
from pathlib import Path


def database_path():
    """Return the database path for the effective account's home directory."""
    home = Path(pwd.getpwuid(os.geteuid()).pw_dir)
    return home / ".modern-script" / "accounts.db"


def validate_database_directory(path=None):
    """Validate the private database directory without following symlinks."""
    directory = database_path().parent if path is None else Path(path)
    info = directory.lstat()
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.geteuid() or info.st_mode & 0o077):
        raise PermissionError(f"Unsafe database directory: {directory}")
    return directory


def prepare_database_directory():
    """Create and validate the private database directory for this account."""
    os.umask(0o077)
    directory = database_path().parent
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return validate_database_directory(directory)


def validate_database_file(path=None):
    """Validate an existing database without following symlinks."""
    path = database_path() if path is None else Path(path)
    validate_database_directory(path.parent)
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid() or info.st_mode & 0o077):
        raise PermissionError(f"Unsafe database file: {path}")
    return path


def prepare_database():
    """Prepare the private directory and validate an existing database."""
    path = database_path()
    prepare_database_directory()
    if path.exists() or path.is_symlink():
        validate_database_file(path)
    return path
