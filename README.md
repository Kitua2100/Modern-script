# Modern-script

Development repository for a modern VPN server management panel.

**Author: FRANCIS TECHNOLOGIES KENYA**

Original project: Kitua2100/script. Preserve original panel names and credits; additional labels in the legacy menu archive still require inspection.

## Development status

Pre-alpha. No production installer or VPN services are ready yet.

## Design requirements

- Target Ubuntu 20.04 (with applicable security maintenance), 22.04, 24.04 and Debian 12/13 initially; compatibility must be tested before claiming support.
- Preserve SSH access, existing firewall rules and unrelated services.
- Use supported packages and verified release artifacts.
- Restrict private key permissions and avoid collecting credentials in logs.
- Require explicit approval for destructive changes.
- Provide modular service management, account expiry, backups and diagnostics.
- Preserve original ownership and attribution. No new license grant is implied.

## Initial audit

Legacy installer removes firewall packages, performs unconditional distribution upgrades, grants excessive TLS key permissions and executes remote installer code. These patterns will not be carried forward. Legacy menu archive must be inspected separately to verify all displayed names.


## Development preview

Run from a checked-out repository on a Linux server:

```bash
bash genz.sh --check
bash menu.sh
bash menu.sh --status
```

These commands are read-only. The panel shows hostname, kernel, CPU cores, uptime, memory, disk and selected service states. Service status is informational, not proof of VPN readiness. No installation or account management is implemented yet.

## Premium subscriptions (in development)

SQLite metadata foundation supports premium/trial records, expiry timestamps, validated usernames and protocol labels. New records are disabled by default. Metadata activation, deactivation, renewal, deletion, search and expiry processing are implemented. Lifecycle changes are recorded in a transactional audit table. Online detection, scheduled expiry, panel integration and real VPN enforcement remain pending. No credentials are stored by this foundation.
