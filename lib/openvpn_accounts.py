"""OpenVPN username/password credentials with subscription-aware verification."""
import hashlib
import hmac
import os
import secrets
import time

PBKDF2_ROUNDS = 260000

def initialize_openvpn_accounts(db):
    db.execute("""CREATE TABLE IF NOT EXISTS openvpn_credentials (
        username TEXT PRIMARY KEY REFERENCES accounts(username) ON DELETE CASCADE,
        salt BLOB NOT NULL,
        password_hash BLOB NOT NULL,
        created_at INTEGER NOT NULL
    )""")

def _password_record(password, salt=None):
    if not isinstance(password, str) or not 24 <= len(password) <= 128 or any(ch in password for ch in "\\r\\n\\0"):
        raise ValueError("Invalid OpenVPN account password")
    salt = os.urandom(16) if salt is None else salt
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS, dklen=32)
    return salt, digest

def issue_openvpn_credential(db, username, now=None):
    row = db.execute("SELECT protocol FROM accounts WHERE username=?", (username,)).fetchone()
    if row is None or row[0] != "openvpn":
        raise ValueError("OpenVPN subscription required")
    if db.execute("SELECT 1 FROM openvpn_credentials WHERE username=?", (username,)).fetchone():
        raise ValueError("OpenVPN credential already exists; rotate it explicitly")
    password = secrets.token_urlsafe(24)
    salt, digest = _password_record(password)
    now = int(time.time()) if now is None else now
    with db:
        db.execute("INSERT INTO openvpn_credentials(username,salt,password_hash,created_at) VALUES (?,?,?,?)",
                   (username,salt,digest,now))
    return password

def rotate_openvpn_credential(db, username, now=None):
    row = db.execute("SELECT protocol FROM accounts WHERE username=?", (username,)).fetchone()
    if row is None or row[0] != "openvpn":
        raise ValueError("OpenVPN subscription required")
    password = secrets.token_urlsafe(24)
    salt, digest = _password_record(password)
    now = int(time.time()) if now is None else now
    with db:
        db.execute("INSERT INTO openvpn_credentials(username,salt,password_hash,created_at) VALUES (?,?,?,?)
                   ON CONFLICT(username) DO UPDATE SET salt=excluded.salt,password_hash=excluded.password_hash,created_at=excluded.created_at",
                   (username,salt,digest,now))
    return password

def active_openvpn_credentials(db, now=None):
    now = int(time.time()) if now is None else now
    return db.execute("""SELECT a.username,c.salt,c.password_hash,a.expires_at
        FROM accounts a JOIN openvpn_credentials c ON c.username=a.username
        WHERE a.protocol="openvpn" AND a.enabled=1 AND a.expires_at>? ORDER BY a.username""", (now,)).fetchall()

def verify_openvpn_password(db, username, password, now=None):
    now = int(time.time()) if now is None else now
    row = db.execute("""SELECT c.salt,c.password_hash FROM accounts a
        JOIN openvpn_credentials c ON c.username=a.username
        WHERE a.username=? AND a.protocol="openvpn" AND a.enabled=1 AND a.expires_at>?""",
        (username,now)).fetchone()
    if row is None:
        return False
    try:
        _salt, candidate = _password_record(password, row[0])
    except ValueError:
        return False
    return hmac.compare_digest(candidate, row[1])
