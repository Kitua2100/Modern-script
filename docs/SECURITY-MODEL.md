# Modern Script Security Model

Status: mandatory engineering baseline  
Applies to: installer, CLI, API, dashboard, modules, release artifacts and documentation.

## Trust boundaries

1. Browser/terminal clients are untrusted. Every request is authenticated and authorized on the server.
2. The management API is unprivileged and must not run as root.
3. The privileged host-operation boundary accepts only typed, allow-listed requests. It is not a shell proxy.
4. Protocol modules are separate capabilities. Installing one does not grant it access to unrelated secrets or modules.
5. External services, package repositories, Telegram and downloaded binaries are untrusted inputs until verified.

## Required controls

- Default-deny authorization and server-side RBAC on every endpoint and operation.
- Loopback-only API binding by default; TLS and explicit network policy required for remote access.
- No default credentials. First administrator is created through a local, one-time bootstrap flow.
- Password hashing with Argon2id or an equivalently reviewed modern password-hashing scheme.
- Revocable, expiring sessions; secure cookie settings and CSRF protection when cookie-based auth is used.
- MFA-ready identity model; privileged accounts should support MFA before production release.
- Strict validation for usernames, domains, ports, paths, quotas and expiry values.
- Never build shell commands by concatenating user-controlled input. Prefer direct exec argument arrays and fixed executable paths.
- Secrets, tokens, private keys and credential-bearing configuration are redacted from logs and API responses.
- Rate limits and lockout/backoff for authentication and recovery.
- Audit records for authentication, authorization failures and all state-changing operations.
- Explicit confirmation and re-authentication for destructive or connectivity-affecting changes.
- Back up files before replacement; validate candidate config before atomic activation.
- Verify service health after changes and rollback on failed verification where safe.
- Firewall changes must preserve the current management connection; otherwise abort.
- Installer defaults to read-only checks and plan output. No unattended destructive upgrade.
- Release artifacts must be versioned, checksummed and eventually signed; dependency versions must be pinned and reviewed.

## Privileged operation contract

A privileged operation must declare:
- stable operation identifier and version;
- required capability/permission;
- exact typed inputs and validation rules;
- files/services/resources it may modify;
- preconditions and conflict checks;
- plan output;
- apply implementation using fixed executables and argument arrays;
- postcondition verification;
- rollback or documented non-rollbackable behavior;
- audit event fields.

The helper rejects unknown operation identifiers, unexpected fields, oversized inputs and paths outside approved roots. It must not accept raw shell, scripts, command strings or arbitrary executable paths from clients.

## Safe development and testing

- Unit tests must not require root or contact production hosts.
- Integration tests use disposable VMs/containers and isolated temporary directories.
- Destructive host tests are opt-in and require an explicit test environment marker.
- CI must not hold production SSH keys, cloud credentials or deployment secrets.
- Never use the owner's production VPS as a test runner.
- Security regressions block release; compatibility claims require recorded test evidence.

## Incident and recovery expectations

Provide a documented way to revoke sessions, disable a module, restore prior configuration, rotate secrets and inspect audit logs. Backups are not considered valid until a restore test succeeds.
