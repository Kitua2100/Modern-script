# ModernScript release package manifest

This document defines the minimum contents of each signed Linux release archive.

## Package layout

- `bin/modern-script`: terminal CLI.
- `bin/modern-script-api`: management API.
- `bin/modern-script-helper`: restricted privileged helper.
- `web/`: built React dashboard.
- `lib/`: Python and shell protocol, account, database, backup and host modules.
- `deployment/`: protocol renderers, account managers, service units, Nginx examples and deployment checks.
- `scripts/install.sh`: real SSH service installation adapter.\n- `scripts/backup-encrypted.sh`, `scripts/restore-encrypted.sh`: encrypted control-plane backup and restore entry points.
- `docs/`: operator, security, architecture and recovery documentation.
- `genz.sh`, `menu.sh`, `premium.py`: current terminal entry points.
- `README.md`, `LICENSE`: project overview and license.

Every archive includes `BUILD-INFO` with the release tag, source commit, target architecture and build timestamp. Release checksums are signed using Sigstore keyless signing and published with GitHub build provenance.

## Important scope boundary

A complete archive is not proof that the project is a production-ready installer. Protocol modules retain their documented acceptance status. The archive must not be installed on production hosts until fresh-VM install, service lifecycle, expiry, reboot, upgrade, restore and uninstall gates pass.

The one-line installer is a separate bootstrap layer. It must verify the signed checksum manifest and archive hash before extracting or executing release content. Do not pipe a mutable branch directly to a root shell.
