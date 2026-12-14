# Encrypted backup and restore

The backup contains both the SQLite database and its 32-byte MFA encryption key.
Losing the key makes encrypted TOTP secrets unrecoverable. The archive is encrypted
with an interactive age passphrase; store the passphrase separately from the
backup and test restoration regularly.

## Requirements

Install `sqlite3`, `age`, `tar`, `sha256sum`, and `curl`. Set `MODERN_SCRIPT_DB`
when the database is not at `/var/lib/modern-script/modern-script.db`.

## Create a backup

```bash
sudo MODERN_SCRIPT_DB=/var/lib/modern-script/modern-script.db \
  ./scripts/backup-encrypted.sh /secure-backups/modern-script-$(date -u +%F).age
```

The script uses SQLite's online `.backup` operation, copies the matching MFA key,
records SHA-256 checksums, encrypts the archive with age, and applies mode 0600.

## Restore

Run on the target host as root. The script decrypts to a private temporary folder,
checks archive paths, validates the database with `PRAGMA integrity_check`,
checks the MFA key length and verifies checksums. It then stops the API, installs
the database and matching key, and starts the service. If service startup fails,
it restores the previous database and key and attempts to restart the service.
The previous pair is retained in a private rollback directory after success.

```bash
sudo MODERN_SCRIPT_DB=/var/lib/modern-script/modern-script.db \
  ./scripts/restore-encrypted.sh /secure-backups/modern-script-2026-12-14.age
```

Restore only a backup made from a trusted host. Protect the passphrase independently.
Never upload the database, MFA key, recovery codes, or decrypted backup to source
control or a public artifact store. A restore drill must be performed on an isolated
test host before production release.
