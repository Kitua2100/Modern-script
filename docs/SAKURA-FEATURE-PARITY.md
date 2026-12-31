# Sakura Feature Parity and Modernisation Plan

## Objective

Bring ModernScript to functional feature parity with the useful capabilities documented in Sakura AutoScriptVPS, while improving security, maintainability, observability, portability and testability. This is a requirements/implementation plan, not permission to deploy to a production VPS.

Reference: https://github.com/xiihaiqal/AutoScriptVPS

Sakura AutoScriptVPS declares an MIT license. ModernScript should implement equivalent user-visible capabilities using its own modular design. Do not copy obfuscated installer/menu payloads or execute upstream scripts. If any upstream source code is adapted, preserve the MIT copyright and license notices and record the exact files and changes.

## Design principles

- Build original, auditable implementations; never execute Sakura's obfuscated shell files.
- Default-deny access, least privilege, input validation, shell-free subprocess argument arrays, safe file permissions and atomic writes.
- Never store plaintext passwords, private keys or CA secrets in the account database or logs.
- Keep per-protocol provisioning adapters behind a common account lifecycle service.
- Every state transition must be idempotent, auditable and reconciled against actual service state.
- Never report an account as active until the service confirms provisioning.
- Separate planning/dry-run from apply; require explicit confirmation for destructive actions.
- Support current Ubuntu/Debian releases and x86_64/ARM64 where dependencies permit.
- Keep optional legacy services disabled unless explicitly installed and configured.
- Test on isolated disposable VPS instances before any production rollout.

## Sakura capability inventory and ModernScript target

### Core access and account lifecycle
- [ ] SSH/OpenSSH username-password account creation (no client-supplied public key requirement).
- [ ] SSH account list/details, password reset, renewal, suspend, reactivate and deletion.
- [ ] Expiry scheduler, grace policy, cleanup and reconciliation after reboot.
- [ ] Concurrent-session limits, idle-session controls and per-account connection visibility.
- [ ] Trial accounts, bulk account creation, account search and expiry reports.
- [ ] Lock/unlock account workflows and safe password policy.
- [ ] Account ownership metadata, audit trail and administrator roles.

### VPN and proxy protocols
- [ ] OpenVPN server install/configure for TCP and UDP; client profile issuance/export.
- [ ] OpenVPN PKI: protected CA, per-client certificates, list, renew, revoke, CRL generation/distribution, expiry checks and secure CA backup/restore.
- [ ] OpenVPN live client monitor and per-client byte counters.
- [ ] Xray management for supported VMess, VLESS and Trojan transports; add/remove/renew/disable clients and reconcile config safely.
- [ ] WireGuard peer creation, key generation, QR/profile export, rotation, revoke, transfer counters and expiry.
- [ ] Shadowsocks account creation/removal, credential rotation and usage reporting.
- [ ] Evaluate optional Dropbear, Stunnel, Squid, Privoxy, BadVPN UDP and Webmin as separate opt-in modules. Do not install them by default; document maintenance/security trade-offs and only implement those with a supported upstream package and meaningful demand.
- [ ] Reverse proxy/TLS management, renewal monitoring and service-specific health checks.

### Monitoring and operations
- [ ] Live SSH, OpenVPN, WireGuard and Xray session views.
- [ ] Per-user upload/download totals, active connections, last-seen and expiry.
- [ ] Usage history, quotas, rate limits and configurable enforcement.
- [ ] CPU, RAM, disk, network, uptime, load and service health dashboard.
- [ ] Speed test and connectivity diagnostics with clear resource/network impact.
- [ ] Service restart/reload, logs, port inspection and safe diagnostics.
- [ ] Optional scheduled reboot and maintenance windows, disabled by default.
- [ ] Firewall/port management with preview, validation and rollback.
- [ ] Alerts for expiry, certificate renewal, service failures, disk pressure and backup failures.

### Backup, restore and disaster recovery
- [ ] Consistent SQLite backups and integrity verification.
- [ ] Encrypted, access-restricted backup of service configuration and secrets/PKI.
- [ ] Scheduled backups, retention/rotation and off-host destination support.
- [ ] Backup manifest, version/schema metadata, checksums and restore compatibility checks.
- [ ] Restore preview, explicit confirmation, atomic restore and rollback snapshot.
- [ ] Full disaster-recovery exercise on a clean isolated VPS.

### Administration interface
- [ ] Hierarchical terminal menu with SSH, OpenVPN, Xray, WireGuard, Shadowsocks, monitoring, backup, firewall, TLS, diagnostics and settings sections.
- [ ] Non-interactive CLI/API commands for automation; menu is a presentation layer over shared services.
- [ ] Admin authentication/authorization, role separation and audit log.
- [ ] Consistent output, pagination, confirmation prompts and accessible help.
- [ ] Read-only status and diagnostics must not mutate server state.

## ModernScript improvements over the legacy model

- Python modules with typed boundaries and testable service adapters rather than large opaque shell scripts.
- Declarative desired state and reconciliation instead of scattered cron scripts.
- SQLite transactions and migrations with explicit schema versioning.
- Structured JSON logs with secret redaction and correlation IDs.
- Systemd units/timers with hardened sandboxing and dedicated service users.
- Atomic configuration deployment: render, validate, backup, apply, health-check, rollback.
- Firewall changes with generated diff and recovery path to prevent lockout.
- Dependency pinning, SBOM, vulnerability scanning, signed release artifacts and reproducible tests.
- CI matrix for supported distributions/Python versions, lint/type checks, unit/integration tests and shellcheck.
- Plugin-like protocol adapters so optional legacy services do not complicate the core.

## Required lifecycle contract

Every supported protocol adapter must implement and test:
1. create(account, credential/profile options)
2. get/list(account)
3. renew(account, new_expiry)
4. suspend(account)
5. reactivate(account)
6. delete(account)
7. inspect_live_access(account)
8. usage(account, interval)
9. reconcile(desired_state)

A lifecycle operation is successful only after the adapter verifies the effective service state. Partial failures must be recorded and safely retried or rolled back.

## Delivery sequence

1. Stabilise current PRs and CI; resolve shared database and SSH lifecycle dependencies.
2. Establish a common lifecycle contract, database state model, audit events and adapter tests.
3. Finish OpenVPN PKI and client management.
4. Implement actual Xray, WireGuard and Shadowsocks lifecycle enforcement.
5. Complete expiry scheduler/reconciliation across all enabled protocols.
6. Add live monitoring, traffic accounting and quotas.
7. Complete encrypted backup/restore and disaster-recovery tests.
8. Build the hierarchical terminal menu and non-interactive CLI.
9. Add optional legacy service modules only after security review and demand validation.
10. Run full acceptance tests on disposable VPS images (Ubuntu and Debian, x86_64 and ARM64 where available).

## Acceptance gates

- CI passes with no skipped critical integration tests.
- Tests verify service-side effects, not only database metadata or rendered files.
- Create/renew/suspend/reactivate/expire/delete tests pass for every enabled protocol.
- Revoked/expired OpenVPN certificates cannot authenticate.
- Restored backups pass integrity checks and recover service state on a clean VPS.
- Reboot and service restart preserve intended access and expiry state.
- No secrets appear in logs, command-line arguments, test artifacts or unencrypted backups.
- Firewall and TLS changes have rollback tests.
- External client connectivity is verified from a separate machine.
- Production deployment requires a separate explicit approval after isolated VPS acceptance.

## Current baseline

ModernScript main contains account/database, SSH lifecycle foundations, expiry/enforcement planning, usage, backup/recovery, service validation, OpenVPN/Xray/WireGuard/Shadowsocks configuration components and a basic menu. The presence of a module is not proof of live service integration; each capability must pass the acceptance gates above.

Open PRs observed during planning include #3, #4, #5, #8, #16–#21. Re-check current state and CI before merging; do not assume branch contents are already in main.
