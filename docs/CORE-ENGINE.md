# Modern Script Core Management Engine

This milestone adds pre-alpha core services, not a production installer.

## Local development
Requires Go 1.23+.
```sh
go test ./...
go run ./cmd/modern-script host
go run ./cmd/modern-script db migrate
go run ./cmd/modern-script admin bootstrap
```
Default database: `~/.local/share/modern-script/modern-script.db`; override with `MODERN_SCRIPT_DB`. Keep its directory private (0700).

## Identity and access
The first administrator is created locally exactly once; there are no default credentials. Passwords use Argon2id. Sessions use random opaque tokens; only SHA-256 token hashes are stored. Sessions expire and can be revoked. The API supports login, current identity and logout. Roles are administrator, operator and viewer; permissions default to deny.

## Host inventory
Detection reads `/etc/os-release` and reports distribution, version and architecture. It does not change packages, services, firewall rules or files. Ubuntu and Debian are recognized; individual module support is gated separately.

## Typed operations
The initial allow-listed operation is `managed-file.replace`: a relative path under an explicitly configured managed root and content up to 1 MiB. Planning is read-only. Applying requires explicit confirmation, uses a private temporary file and atomic rename, and stores the previous content. Rollback verifies the target still matches the operation's output hash and refuses to overwrite intervening external changes. It never runs shell commands or writes outside the configured root.

## Limitations
- HTTP API exposes health/readiness plus administrator login, session identity and logout. Typed operation routes and dashboard integration are next.
- MFA, login rate limiting, recovery workflows, administrator provisioning/role-management endpoints and a separate sandboxed privileged helper remain unimplemented.
- CLI currently supports host detection, migrations and one-time administrator bootstrap. Operation commands will be wired after authenticated CLI/API sessions are implemented.
- Do not expose this pre-alpha service publicly or use it on production hosts.
