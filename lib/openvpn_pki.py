"""Safe Easy-RSA client certificate lifecycle operations for OpenVPN.

The CA private key stays in the protected PKI directory. Commands are executed
without a shell and Easy-RSA prompts for CA/key passphrases interactively.
"""
import os
from pathlib import Path
import re
import subprocess

CLIENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}\Z")
EASYRSA = Path("/usr/share/easy-rsa/easyrsa")


def validate_client_name(name):
    if not isinstance(name, str) or not CLIENT_NAME.fullmatch(name):
        raise ValueError("Client name must be 1-32 letters, digits, underscores or hyphens")
    return name


def validate_pki_directory(path, *, owner_uid=0):
    path = Path(path)
    if not path.is_absolute() or path.is_symlink() or not path.is_dir() or path.resolve(strict=True) != path:
        raise ValueError("PKI directory must be an existing absolute, non-symlink directory")
    info = path.stat()
    if info.st_uid != owner_uid or info.st_mode & 0o077:
        raise PermissionError("PKI directory must be owned by the administrator and mode 0700")
    return path


def _private_directory(pki, name, owner_uid):
    directory = pki / name
    if directory.is_symlink() or not directory.is_dir() or directory.resolve(strict=True) != directory:
        raise ValueError(f"Unsafe PKI {name} directory")
    info = directory.stat()
    if info.st_uid != owner_uid or info.st_mode & 0o077:
        raise PermissionError(f"PKI {name} directory must be administrator-owned and private")
    return directory


def _easyrsa_binary(binary=EASYRSA, *, owner_uid=0):
    binary = Path(binary)
    if not binary.is_absolute() or binary.is_symlink() or not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError("Easy-RSA executable is unavailable or unsafe")
    info = binary.stat()
    if info.st_uid != owner_uid or info.st_mode & 0o022:
        raise PermissionError("Easy-RSA executable must be root-owned and not writable by group or others")
    return str(binary)


def run_easyrsa(pki_dir, arguments, *, runner=subprocess.run, binary=EASYRSA, owner_uid=0):
    pki = validate_pki_directory(pki_dir, owner_uid=owner_uid)
    executable = _easyrsa_binary(binary, owner_uid=owner_uid)
    if not arguments or any(not isinstance(item, str) or not item for item in arguments):
        raise ValueError("Invalid Easy-RSA operation")
    env = os.environ.copy()
    env["EASYRSA_PKI"] = str(pki)
    # Do not capture prompts or send secrets through argv/environment.
    return runner([executable, *arguments], env=env, check=True, timeout=180,
                  stdin=None, stdout=None, stderr=None)


def issued_clients(pki_dir, *, owner_uid=0):
    pki = validate_pki_directory(pki_dir, owner_uid=owner_uid)
    index = pki / "index.txt"
    if index.is_symlink() or not index.is_file() or index.stat().st_uid != owner_uid or index.stat().st_mode & 0o022:
        raise ValueError("Easy-RSA index.txt is missing or unsafe")
    rows = []
    for line in index.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) < 6:
            continue
        status, _expiry, _revoked, _serial, _filename, subject = fields[:6]
        match = re.search(r"/CN=([^/]+)", subject)
        if match and CLIENT_NAME.fullmatch(match.group(1)):
            rows.append({"name": match.group(1), "status": {"V": "valid", "R": "revoked", "E": "expired"}.get(status, "unknown")})
    return sorted(rows, key=lambda row: row["name"])


def issue_client(pki_dir, name, *, runner=subprocess.run, binary=EASYRSA, owner_uid=0):
    name = validate_client_name(name)
    pki = validate_pki_directory(pki_dir, owner_uid=owner_uid)
    issued_dir = _private_directory(pki, "issued", owner_uid)
    private_dir = _private_directory(pki, "private", owner_uid)
    issued = issued_dir / f"{name}.crt"
    private = private_dir / f"{name}.key"
    if issued.exists() or issued.is_symlink() or private.exists() or private.is_symlink():
        raise FileExistsError("Client certificate or private key already exists; refusing to overwrite")
    run_easyrsa(pki, ["build-client-full", name], runner=runner, binary=binary, owner_uid=owner_uid)
    for artifact in (issued, private):
        if artifact.is_symlink() or not artifact.is_file():
            raise RuntimeError(f"Easy-RSA did not create the expected client artifact: {artifact.name}")
        os.chmod(artifact, 0o600)
    return {"certificate": issued, "private_key": private}


def revoke_client(pki_dir, name, *, runner=subprocess.run, binary=EASYRSA, owner_uid=0):
    name = validate_client_name(name)
    pki = validate_pki_directory(pki_dir, owner_uid=owner_uid)
    issued_dir = _private_directory(pki, "issued", owner_uid)
    certificate = issued_dir / f"{name}.crt"
    if certificate.is_symlink() or not certificate.is_file():
        raise FileNotFoundError("Issued client certificate not found")
    run_easyrsa(pki, ["revoke", name], runner=runner, binary=binary, owner_uid=owner_uid)
    run_easyrsa(pki, ["gen-crl"], runner=runner, binary=binary, owner_uid=owner_uid)
    crl = pki / "crl.pem"
    if crl.is_symlink() or not crl.is_file() or crl.stat().st_uid != owner_uid:
        raise RuntimeError("CRL is missing or has unsafe ownership")
    # CRLs are public verification data; OpenVPN may need read access after
    # dropping privileges. The CA private key remains protected separately.
    os.chmod(crl, 0o644)
    return crl


def renew_client(pki_dir, name, *, runner=subprocess.run, binary=EASYRSA, owner_uid=0):
    name = validate_client_name(name)
    pki = validate_pki_directory(pki_dir, owner_uid=owner_uid)
    issued_dir = _private_directory(pki, "issued", owner_uid)
    certificate = issued_dir / f"{name}.crt"
    if certificate.is_symlink() or not certificate.is_file():
        raise FileNotFoundError("Issued client certificate not found")
    # Easy-RSA performs the renewal with its CA key/passphrase safeguards.
    run_easyrsa(pki, ["renew", name], runner=runner, binary=binary, owner_uid=owner_uid)
    return certificate
