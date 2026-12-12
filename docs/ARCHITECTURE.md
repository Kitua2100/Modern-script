# Modern Script — Platform Architecture

Status: approved foundation, pre-alpha  
Scope: Ubuntu and Debian VPS hosts; AMD64 and ARM64 where each module passes its compatibility tests.

## Product goals

Modern Script is an independent, modular VPS administration platform with two first-class interfaces:
- a terminal CLI for local and remote administration;
- a browser dashboard backed by an authenticated management API.

The platform manages only systems the operator owns or is explicitly authorized to administer. It is not a generic remote shell and must never expose arbitrary command execution to dashboard users.

## High-level architecture

```text
Terminal CLI             Web dashboard (React + TypeScript)
     |                                  |
     +----------- HTTPS / REST --------+
                        |
                Go Management API
          AuthN / AuthZ / Audit / Validation
                        |
              Application services
       +----------------+----------------+
       |                |                |
   Inventory         Accounts         Operations
       |                |                |
       +---------- Module interfaces ---+
                        |
          Restricted privileged executor
                        |
       Linux adapters: systemd, users, firewall,
       networking, packages, certificates, files

       SQLite (single-node default) / PostgreSQL (later)
```

The API, CLI, and web UI share versioned application contracts. The API owns authorization and validation; the UI is never a security boundary. Privileged operations are implemented as narrow, typed operations with explicit input schemas and allow-listed executables. No user-provided shell strings are accepted.

## Technology choices

| Layer | Choice | Rationale |
| --- | --- | --- |
| Core API and services | Go, standard library first | Small deployment footprint, static builds, strong concurrency |
| CLI and host bootstrap | Bash only for bootstrap; Go CLI as it matures | Keep privileged shell scripts short and auditable |
| Web UI | React + TypeScript + Vite | Mature ecosystem and maintainable component model |
| API contract | REST, versioned under /api/v1; OpenAPI | Easy CLI and browser integration |
| Persistence | SQLite initially; PostgreSQL for multi-node / larger installs | Simple single-host start without blocking scale |
| Host integration | systemd and narrow Linux adapters | Explicit service lifecycle and platform boundaries |
| Packaging | signed/versioned release artifacts and systemd units | Reproducible, reviewable installation |
| CI | GitHub Actions | Automated tests, static checks and compatibility matrix |

## Core domains

1. Identity and access: local bootstrap administrator, sessions, MFA-ready design, role-based access control (RBAC), recovery and revocation.
2. Host inventory: OS, architecture, resources, package state, service state and compatibility.
3. SSH: managed accounts, key lifecycle, expiry, ownership and revocation.
4. VPN and transports: Xray (VLESS/VMess/Trojan), WireGuard, OpenVPN and Shadowsocks as independently installable adapters.
5. Network policy: firewall rules, ports, DNS, certificates and reverse proxy integration.
6. Observability: resource metrics, service health, connection/usage collectors and alerts.
7. Operations: plans, approvals for high-impact actions, execution records, rollback and maintenance windows.
8. Backups: encrypted, integrity-checked backup/restore with tested recovery procedures.
9. Integrations: Telegram notifications and narrowly scoped administrative commands.
10. Extensions: versioned module manifest, capability declarations and compatibility contracts.

## Module lifecycle

Every module must implement a documented lifecycle:
- detect: read-only discovery of OS, architecture, packages and existing configuration;
- plan: produce a human-readable change plan without changing the host;
- validate: validate inputs, ports, paths, dependencies and conflicts;
- apply: execute a bounded set of changes with an operation ID and audit record;
- verify: prove the intended service/configuration state;
- rollback: restore the last known-good state when safe and possible;
- remove: remove only resources owned by the module.

Modules must not silently overwrite administrator-managed files or disable existing security controls. Configuration writes use temporary files, restrictive permissions, validation, atomic replacement and backups.

## Security boundaries

- Management API binds to loopback by default. Remote access requires an explicitly configured TLS reverse proxy or an authenticated private network.
- The API runs unprivileged. A separate, narrowly scoped privileged helper performs approved host operations.
- No general-purpose sudo access, shell interpolation, eval, or arbitrary command endpoint.
- Secrets and private keys are never logged, returned in list endpoints, or committed to Git.
- Passwords use a modern password hash; sessions are revocable, short-lived and protected against CSRF where cookie authentication is used.
- Enforce RBAC server-side on every operation; default deny.
- Require re-authentication/explicit confirmation for destructive or network-disrupting actions.
- Audit actor, target, operation, outcome and timestamp; redact credentials and sensitive payloads.
- Rate-limit authentication and sensitive APIs; use secure headers and strict request limits.
- Installer verifies OS support, architecture, free disk, privileges and management-port reachability before changes.
- Firewall changes must preserve the active management path or abort.
- Backups are encrypted, access-controlled and restore-tested.

## Deployment model

Supported targets are Ubuntu and Debian. Each release publishes a tested OS/architecture matrix; a distribution being listed does not imply every module supports it. The installer starts in check/plan mode. Installation and upgrades require an explicit confirmation and create a recovery point before changing host state.

Single-host deployment is the first supported topology. PostgreSQL, remote agents and multi-node control planes are later milestones, not assumptions in the initial implementation.

## Repository layout target

```text
cmd/
  modern-script/          # user-facing CLI
  modern-script-api/      # management API entry point
internal/
  app/                    # application services and orchestration
  auth/                   # authentication, sessions, RBAC
  config/                 # validated configuration
  httpapi/                # REST handlers and middleware
  modules/                # module registry and contracts
  operations/             # plan/apply/verify/rollback
  platform/               # OS detection and host adapters
  audit/                  # security event recording
web/                      # React + TypeScript dashboard
docs/                     # architecture, ADRs, security, operations
deployment/               # systemd, reverse proxy and packaging templates
lib/                      # existing legacy-compatible modules during migration
tests/                    # integration and security tests
```

## Migration policy

The existing Bash/Python implementation is valuable prior work. Preserve it while the new Go API and module contracts are built. Migrate one capability at a time behind tests; do not delete or silently change existing operational behavior. Legacy commands remain clearly labelled until replaced and acceptance-tested.

## Non-goals for the foundation milestone

- No production server installation or modification.
- No public-facing management listener.
- No arbitrary remote shell.
- No claim of production readiness.
- No protocol service is automatically installed by the API foundation.
