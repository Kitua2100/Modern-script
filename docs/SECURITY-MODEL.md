# Modern Script Security Model

Status: mandatory engineering baseline; current implementation is pre-release.

## Trust boundaries
1. Browser and terminal clients are untrusted. Every API operation is authenticated and authorized server-side.
2. The management API runs unprivileged and binds to loopback by default.
3. The current typed file operation is confined to a dedicated managed root. It is not a shell proxy and does not grant general sudo access.
4. A separately sandboxed privileged helper is a prerequisite before system-level administration is enabled.
5. External services, package repositories, downloaded binaries and module inputs are untrusted.

## Implemented controls
- Default-deny RBAC for administrator, operator and viewer roles.
- One-time local bootstrap; no default credentials.
- Argon2id password hashes and 14-byte minimum passwords.
- Random opaque sessions, SHA-256 token hashes at rest, expiry and revocation.
- Browser session cookies are HttpOnly, Secure and SameSite=Strict; bearer tokens are not exposed to browser JavaScript.
- CSRF double-submit token plus same-origin Origin validation for state-changing browser routes; no permissive CORS.
- TOTP MFA secrets encrypted at rest with AES-256-GCM and a separate mode-0600 key file. MFA enrollment gates management endpoints by default.
- Bounded per-client in-memory login and MFA throttling; reverse-proxy client IP is trusted only when the direct peer is loopback.
- Request size limits, strict JSON decoding, security response headers and loopback-only API default.
- Server-side permission checks on host, operation, audit and administrator endpoints.
- Last-active-administrator protections; disabling accounts revokes sessions.
- One-time MFA recovery codes are stored as hashes, can be used once, and are invalidated when regenerated or when MFA/account status is reset.
- Users can change passwords after re-authentication; password changes revoke all active sessions. A global sign-out endpoint revokes every session for the account.
- Local-console password reset clears MFA and recovery codes and revokes all sessions, requiring MFA enrollment again.
- Audit records for authentication, account changes and typed operation changes.
- Typed managed-file replacement, dry-run, explicit apply confirmation, recovery snapshot and guarded rollback; no arbitrary shell commands.

## Key custody and deployment
The MFA encryption key is stored separately from SQLite in mfa.key with mode 0600 inside a private data directory. Back up the database and key together. Use a same-origin HTTPS reverse proxy; do not expose the API directly to the Internet. The sample Nginx site forwards only /api/ to 127.0.0.1:8788 and preserves the original host, client IP and HTTPS scheme.

## Remaining release gates
- Separate sandboxed privileged helper and typed OS adapters.
- Durable/distributed rate limits and a session inventory/revocation screen for individual devices.
- Browser end-to-end and security tests, dependency scanning, release signing and independent security review.
- Restore tests for encrypted MFA data and disaster-recovery procedures.
- Ubuntu and Debian VM testing on each supported architecture.

No production host should be administered by this pre-release build. CI must not hold production SSH keys or cloud credentials.
