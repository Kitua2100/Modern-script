# Modern Script Roadmap

The project is developed in small, reviewable phases. A feature is not complete merely because its menu item or configuration generator exists.

## Phase 0 — Architecture and repository foundation
- [x] Confirm Ubuntu + Debian support target.
- [x] Confirm terminal + web interfaces.
- [x] Define modular architecture and security boundaries.
- [x] Preserve existing prototype during migration.
- [ ] Add API foundation and CI tests.

## Phase 1 — Core platform
- [ ] Go API with health/readiness endpoints and graceful shutdown.
- [ ] Validated configuration and loopback-only default binding.
- [ ] Structured logging with secret redaction.
- [ ] SQLite migration framework and repository interfaces.
- [ ] Operation plan/apply/verify/rollback contracts.
- [ ] CLI skeleton sharing application services.
- [ ] OpenAPI contract and generated/validated API documentation.

## Phase 2 — Identity and administration
- [ ] One-time local administrator bootstrap.
- [ ] Secure password hashing, sessions, revocation and recovery.
- [ ] RBAC roles and permission tests.
- [ ] Audit log and security event views.
- [ ] React dashboard login, overview and account administration.

## Phase 3 — Host inventory and safe operations
- [ ] Ubuntu/Debian and AMD64/ARM64 detection.
- [ ] Read-only host inventory and resource metrics.
- [ ] systemd service inspection.
- [ ] Typed privileged helper protocol.
- [ ] Dry-run plans, preflight checks, backups and rollback.

## Phase 4 — SSH management
- [ ] Account lifecycle, key-only accounts and expiry.
- [ ] Ownership-safe provisioning and revocation.
- [ ] Usage/session collection with verified enforcement.
- [ ] CLI and dashboard workflows.

## Phase 5 — Network and protocol modules
- [ ] Firewall and port inventory.
- [ ] Certificate and reverse-proxy lifecycle.
- [ ] Xray: VLESS, VMess and Trojan.
- [ ] WireGuard peers.
- [ ] OpenVPN server/client profiles.
- [ ] Shadowsocks.
- Each protocol has independent compatibility, security, restart, revocation and rollback acceptance tests.

## Phase 6 — Observability and integrations
- [ ] CPU, memory, disk, traffic and service metrics.
- [ ] Alerts and notification preferences.
- [ ] Telegram notifications with private administrator authorization.
- [ ] Scheduled maintenance and safe auto-recovery.

## Phase 7 — Backup, upgrade and release
- [ ] Encrypted backups and verified restore.
- [ ] Signed release artifacts and upgrade rollback.
- [ ] Ubuntu/Debian compatibility matrix for each architecture.
- [ ] Fresh-VM end-to-end tests.
- [ ] Security review, operator documentation and release checklist.

## Release gates

A module can be labelled **experimental**, **beta** or **stable** only with documented evidence. Stable requires:
1. Unit and integration tests passing.
2. Fresh supported-OS test on each claimed architecture.
3. Least-privilege and authorization tests.
4. Install, restart, upgrade, revoke and uninstall tests.
5. Backup/restore and rollback tests for state-changing behavior.
6. No unresolved critical/high security findings.
7. Clear operator documentation and known limitations.

Production deployment is a separate, explicitly approved activity. Development and CI must not modify production servers.
