# Security verification and release gate

Status: hardening in progress; **not approved for production**.

This record separates implementation from verified behavior. GitHub Actions currently reports failures for Go, dashboard and shell workflows. The connected GitHub integration does not expose the job steps or downloadable logs, so those failures remain undiagnosed. No OS matrix, browser suite, backup restore, or signed release is claimed as passing.

## Implemented in the branch

- First-administrator bootstrap, Argon2id password hashing, opaque hashed sessions, server-side RBAC, CSRF and same-origin checks.
- TOTP replay prevention using a persisted last-accepted counter and conditional database update.
- Durable SQLite login throttling shared by API processes using the same database.
- Linux descriptor-relative managed-file operations using `openat2` with beneath-root and no-symlink resolution.
- Atomic managed-file replacement using a temporary file, file fsync, rename and parent-directory fsync.
- Durable operation intent journal for apply and rollback, plus startup reconciliation. Ambiguous outcomes are marked `recovery_required`; the API refuses to start while unresolved journals exist.
- Separate root-UID helper using a local Unix socket, fixed managed root, caller UID/GID checks, strict bounded protocol, stale-hash checks and fixed replace/delete actions. The API requires the helper when managed operations are enabled.
- Systemd templates that separate the unprivileged API from the helper. The helper has only CAP_CHOWN and no shell or network listener.
- Dashboard role-control adjustments and Playwright tests for viewer/operator/administrator visibility and MFA enrollment.
- Encrypted SQLite plus MFA-key backup and a restore script that verifies checksums/database integrity and retains a rollback copy.
- CI workflow matrix configured for Ubuntu 22.04/24.04 and Debian 12/13.
- Tag-triggered keyless Sigstore signing and build-provenance workflow, with verification instructions.

## Remaining security and release work

1. Diagnose all current CI failures. The current connected GitHub integration returns no job steps and job-log downloads fail with BlobNotFound; do not infer that tests passed.
2. Commit a dashboard npm lockfile and switch CI/release installs to reproducible lockfile-based installs.
3. Run and pass the full four-distribution matrix, including the root-only helper integration test on a root-capable runner.
4. Run the dashboard browser suite and add tests for server-side 401/403, CSRF, sign-out, sign-out-all, failed MFA and recovery-code use.
5. Perform a real isolated-host backup/restore drill, including MFA login after restore and rollback after an intentionally failed service start.
6. Run a protected test tag, verify Sigstore signature and provenance from a clean machine, and confirm archive hashes.
7. Validate systemd sandboxing, API/helper UID/GID, socket group access, managed-root ownership and permissions on each target distribution.
8. Complete administrator break-glass recovery review and session inventory/per-session revocation UI.
9. Obtain independent security review and perform adversarial race, disk-full, process-kill and helper-crash tests.

## Helper security boundary

The helper intentionally supports only managed-file replace/delete inside one root-owned directory. It accepts no shell command, executable path, package name, service name, arbitrary arguments, or caller-selected root. Package, systemd unit, firewall, user and SSH operations remain disabled. The helper socket is local-only and requires the configured API UID/GID. The API must remain unprivileged.

The managed root must be outside the API-writable database state directory, owned by root and the shared API group, mode 0750. Nested directories use the same ownership/mode; files are root:API-group mode 0640 so the API can read but cannot mutate them. The helper resolves the configured API account and shared group names at startup; those names must match the API unit's `User=` and `Group=` and exist before the helper is enabled.

## Required test matrix

- Authentication and bootstrap race; session expiry/revocation; password change and disabled account.
- MFA enrollment, invalid code, replay, recovery-code one-time use, disable/reset and key loss.
- Every role against every protected endpoint, including denied access and CSRF failures.
- Path traversal, symlink, special file, stale plan, concurrent replacement, disk-full and file permission failures.
- Apply/rollback crash points before and after file fsync, rename, journal commit and audit write.
- Helper wrong UID/GID, malformed/oversized request, unknown action, stale hash, symlink, daemon restart and timeout.
- Dashboard role visibility, MFA enrollment, 401/403, CSRF and session lifecycle.
- Ubuntu 22.04, Ubuntu 24.04, Debian 12 and Debian 13; Go vet, race tests, browser tests and systemd unit validation.
- Backup restore with matching MFA key, database integrity, successful MFA login and restore rollback.
- Signed release verification and provenance on a clean machine.

## Release decision

Do not merge, create a production version tag, or deploy until CI is green, the four-OS matrix and browser suite pass, the helper and systemd boundary are reviewed, an isolated restore drill succeeds, and a signed test release verifies. No production server has been changed by this branch.
