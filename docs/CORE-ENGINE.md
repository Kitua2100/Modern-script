# Modern Script Core Management Engine

This is a pre-release control plane for Ubuntu and Debian, not a production installer.

## Local development
Requires Go 1.23+ and Node.js 22+.
```sh
go test ./...
go run ./cmd/modern-script host
go run ./cmd/modern-script db migrate
go run ./cmd/modern-script admin bootstrap
go run ./cmd/modern-script-api
cd web && npm install && npm run dev
```
Default database: ~/.local/share/modern-script/modern-script.db; override with MODERN_SCRIPT_DB. The MFA encryption key is created as mfa.key alongside the database with mode 0600. Keep the containing directory private (0700), and back up the database and key together.

## Identity and access
The first administrator is created locally exactly once; there are no default credentials. Passwords use Argon2id. Sessions use random opaque tokens; only SHA-256 token hashes are stored in SQLite. Browser sessions use Secure, HttpOnly, SameSite=Strict cookies; the token is not returned to JavaScript. Mutating browser requests require a matching CSRF cookie/header and same-origin Origin. Roles are administrator, operator and viewer; permissions default to deny and are enforced server-side.

TOTP MFA secrets are encrypted with AES-256-GCM using the local mfa.key. MFA enrollment is required before host inventory, operation, audit or administrator-management routes are usable. Login and MFA verification have per-client throttling. Use HTTPS in deployments and keep the API on loopback behind the same-origin reverse proxy.

Administrator role and account status changes are audited. The last active administrator cannot be demoted or disabled. Disabling an account revokes sessions and invalidates recovery codes. Users can change their own password with current-password and MFA verification, or sign out all sessions. A local-console password reset revokes all sessions and clears MFA enrollment; the account must enroll MFA again before management access is restored.

## Dashboard
The React + TypeScript + Vite dashboard lives in web/. See DASHBOARD.md for local development and the Nginx same-origin HTTPS configuration. The UI uses the cookie-authenticated API; it does not hold bearer tokens in localStorage. The dashboard includes host detection, a typed operation dry-run/apply/rollback workflow, MFA enrollment, administrator management and audit events.

## Host inventory
Detection reads /etc/os-release and reports distribution, version and architecture. It does not change packages, services, firewall rules or files. Ubuntu and Debian are recognized; individual module support is gated separately.

## Typed operations
The initial allow-listed operation is managed-file.replace: a relative path under an explicitly configured managed root and content up to 1 MiB. Planning is read-only. Applying requires explicit confirmation and the reviewed target path plus current-content and proposed-content hashes; stale plans, changed targets or content edited after review are rejected. Apply uses a private temporary file and atomic rename and stores the previous content. Rollback verifies the target still matches the operation's output hash and refuses to overwrite intervening external changes. It never runs shell commands or writes outside the configured root. Configure MODERN_SCRIPT_MANAGED_ROOT to an existing dedicated data directory, never a system configuration root.

## Remaining release work
- Add a separately sandboxed, narrowly scoped privileged helper before managing system-owned files or services.
- Add durable/distributed login throttling for multi-process deployments and session inventory/revocation UI for other devices.
- Add password change, recovery-code issue/use and session-management screens.
- Add browser end-to-end tests, dependency scanning and release signing.
- Test MFA key/database backup restoration and security review in disposable Ubuntu and Debian VMs.
- Do not expose this pre-release service publicly or use it to administer production hosts yet.
