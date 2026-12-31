# Encrypted full backup and staged restore

Use GnuPG symmetric encryption to protect account data, protocol credentials,
private keys, certificates, service configuration and local systemd units.
The backup is encrypted with AES-256 and a passphrase entered interactively;
the passphrase is never accepted as a command-line argument or stored in the
archive. Keep an off-server copy of the encrypted file.

## Create a backup

Install GnuPG and create a root-only destination directory:

```bash
sudo apt-get install --no-install-recommends --no-remove gnupg
sudo install -d -o root -g root -m 0700 /root/modern-script-backups
sudo python3 deployment/backup-restore.py create --output /root/modern-script-backups/modern-script-2026-12-31.tar.gpg
```

Enter a strong passphrase of at least 16 characters twice. The encrypted
backup includes the shared SQLite account database, managed VMess/Xray,
WireGuard and Shadowsocks state, OpenVPN PKI and server configuration,
Let’s Encrypt certificate material, SSH drop-in, matching Nginx site files
and ModernScript systemd units where those files exist on the host.

The backup contains sensitive private keys and credentials even though it
is encrypted. Store the passphrase separately from the backup and copy the
encrypted file to a protected off-server location. Never commit it to Git.

## Restore and verify in staging

Restoration first decrypts and authenticates the archive, rejects unsafe
paths and special files, extracts into a new private staging directory, and
checks the SQLite database integrity. It does not overwrite live system
files or restart services.

```bash
sudo install -d -o root -g root -m 0700 /root/modern-script-restore
sudo python3 deployment/backup-restore.py restore \
  --input /root/modern-script-backups/modern-script-2026-12-31.tar.gpg \
  --destination /root/modern-script-restore/verified
```

Use a new destination directory under a root-owned mode-0700 parent. Enter
the backup passphrase when prompted. The tool refuses path traversal,
absolute symlinks, device files, duplicate paths and oversized archives.
Relative certificate symlinks are preserved only when their targets remain
inside the staging tree.

## Applying a verified restore

The current restore command is deliberately staging-only. Before applying a
restore to a VPS, install the matching OS packages and recreate the required
system users and groups. Review the manifest and each restored path, then
apply only the files for services enabled on that host. Keep an administrative
SSH session open and maintain a separate pre-restore backup.

Before starting services, validate their configuration with the relevant
tools: nginx -t, sshd -t, xray run -test, wg-quick strip, and the OpenVPN
configuration checks. Run systemctl daemon-reload, then start services one
at a time and verify their health and client authentication. Do not restore
onto the production host until the same archive has been successfully
restored and validated on isolated staging infrastructure.

## Backup scope and limits

- SQLite is captured with the online backup API to avoid copying an
  inconsistent database/WAL state.
- Managed protocol files and PKI are included when present; unrelated system
  files and arbitrary user home directories are intentionally excluded.
- Enabled Nginx site symlinks are not automatically re-enabled. Review the
  restored sites-available files and recreate only the required links.
- Service users/groups, package installations, provider firewall rules,
  kernel modules and external DNS records must be recreated or verified.
- This tool does not automatically apply a restore to live service paths.