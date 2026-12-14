# Security verification and release gate

Status: active hardening branch; **not approved for production**.

This document distinguishes code reviewed on the `security-release-hardening` branch from tests actually executed. A source inspection is not a substitute for a test run or an independent security review.

## Scope reviewed

- Authentication and first-administrator bootstrap
- Argon2id password hashing and policy
- TOTP MFA enrollment, verification, recovery-code handling and local reset
- Server-side role authorization
- Cookie sessions, revocation and password-change invalidation
- CSRF and same-origin checks
- Dashboard API usage and role-dependent controls
- Typed operation planning, apply and rollback
- Deployment service isolation, data custody and release process

## Findings from source inspection

### Controls present

- First administrator bootstrap is transactional and closes after the first account.
- Password hashes use Argon2id; password length is bounded.
- Browser session tokens are opaque random values; SQLite stores SHA-256 hashes.
- Session cookies are HttpOnly, SameSite=Strict and Secure in deployment configuration.
- Mutating browser endpoints require same-origin Origin validation and a double-submit CSRF token.
- API endpoints enforce permissions server-side; the API defaults to loopback.
- MFA secrets are encrypted using AES-GCM with a separate local key file.
- MFA enrollment is required by the production API configuration before management endpoints are available.
- Recovery codes are represented in the schema and account disable/reset paths clear them.
- The current typed operation is restricted to a dedicated managed root and does not invoke a shell.
- Apply requires an explicit confirmation and reviewed current/proposed content hashes. Rollback refuses to overwrite content that no longer matches the applied hash.

### Issues requiring closure

1. **Operation path race resistance:** the current engine checks path components with Lstat and later opens/renames by pathname. A concurrent local process able to modify the managed root may race those checks. Before any privileged operation is enabled, replace this with descriptor-relative, no-follow path handling (for example Linux openat2 with RESOLVE_BENEATH and RESOLVE_NO_SYMLINKS), and add adversarial race/symlink tests.
2. **Operation crash consistency:** file replacement and the SQLite operation record are not one atomic transaction. A crash between rename and database commit can leave a changed file without a recoverable operation record. Add a durable intent/journal and startup reconciliation, then test process-kill points.
3. **Rollback atomicity:** rollback currently writes the prior content directly and updates operation state separately. Use an atomic temporary-file replacement plus a durable rollback intent and reconcile interrupted rollback.
4. **Rate limiting:** the current login limiter is in-memory and per-process. It is not sufficient for multi-process or multi-instance deployments. Add a durable shared limiter and test restart/multi-instance behavior before release.
5. **MFA replay resistance:** verify that a TOTP time-step cannot be replayed for repeated high-risk actions; persist the last accepted time-step transactionally.
6. **Key custody:** test owner, mode, symlink and backup/restore behavior for the MFA key and SQLite database. A backup missing either is not a valid recovery backup.
7. **Dashboard permission alignment:** the dashboard previously displayed apply/rollback controls to viewers and hid the Security navigation needed for initial MFA enrollment. This branch now hides apply/rollback controls from viewers and makes Security reachable to every signed-in role. The API remains the authority; add browser tests for viewer/operator/administrator.
8. **Session visibility:** add a session inventory and per-session revocation interface, and verify that password changes, disablement and local reset invalidate every active session.
9. **Administrator recovery:** exercise the local-console reset path, verify that it revokes sessions and clears MFA/recovery material, and document a controlled break-glass procedure with audit evidence.
10. **Security response and headers:** review proxy trust, forwarded headers, CSP and cookie behavior against the actual HTTPS reverse proxy configuration.

## Privileged helper: mandatory design constraints

Do not grant the web API root, sudo, a shell, or a generic command endpoint.

The privileged component must be a separate, minimal Linux service with these properties:

- A root-owned executable and root-owned, non-writable configuration/catalogue.
- A Unix-domain socket with restrictive filesystem permissions and peer-credential validation; accept requests only from the dedicated Modern Script service UID.
- A versioned, strictly decoded JSON protocol with a small fixed operation enum. Unknown fields, operations, arguments and oversized requests fail closed.
- No user-provided executable, shell fragment, environment variable, path, unit name, package repository or arbitrary command-line flag.
- Each operation maps to a fixed executable and fixed argument template. Validate package identifiers and service identifiers against a root-owned allowlist.
- Separate plan and apply requests. Apply must reference a short-lived, single-use server-side plan and its immutable digest; the helper independently validates the plan.
- Explicit operation-specific authorization, audit identity, timeout, output bounds and rate limits.
- systemd sandboxing, private temporary directory, restricted address families, no writable application code, and only the minimum capabilities required.
- No network listener. The API talks to the helper over the local socket only.
- Failure, timeout, daemon restart and partial execution must be observable and recoverable. Never claim rollback for an action that cannot be reversed.

Initial privileged scope should be deliberately narrow: package state inspection and a fixed allowlisted package install/remove workflow, plus status/restart for explicitly allowlisted systemd units. Firewall, users, SSH, arbitrary configuration paths and arbitrary service management remain disabled until separately threat-modelled and tested.

## Required automated test matrix

- Authentication: unknown user, wrong password, disabled account, bootstrap race, password policy, session expiry and revocation.
- MFA: setup, confirmation, invalid/expired code, replay, recovery code one-time use, recovery regeneration, disable, reset and key loss.
- RBAC: every role against every protected endpoint; assert both allowed and denied cases.
- CSRF: absent, invalid, cross-origin, malformed Origin, proxy HTTPS and cookie attributes.
- Admin recovery: reset only through local CLI; sessions revoked; MFA and recovery codes cleared; audit record retained.
- Operations: dry-run has no side effects; successful apply; stale plan; changed content; traversal; symlink; special file; concurrent path swap; disk-full/write failure; process crash at every persistence boundary; rollback; repeated rollback; external modification.
- Helper: wrong peer UID, malformed/oversized protocol, unknown operation, disallowed package/unit, argument injection, timeout, daemon crash, audit failure and partial package-manager failure.
- Dashboard: unauthenticated redirect/state, MFA enrollment, viewer/operator/admin visibility, server-side 401/403, CSRF, sign-out and sign-out-all.
- Release: clean build, Go race tests, vet, frontend typecheck/build, dependency and secret scans, signed provenance, backup/restore drill and disposable Ubuntu/Debian VM matrix.

## Release blockers

Production release is blocked until all issues above are closed, CI is green, the helper receives an independent security review, backup restoration is demonstrated, and signed release artifacts can be verified. No production credentials or SSH keys belong in CI.
