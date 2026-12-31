# ADR 0001: Platform stack and topology

- Status: Accepted
- Date: 2026-12-12

## Context

Modern Script must support Ubuntu and Debian VPS hosts, a terminal interface and a browser dashboard. The existing repository contains Bash/Python modules and protocol guides; this work must preserve them while creating a maintainable application platform.

## Decisions

1. Go is the primary language for the management API and future CLI.
2. React + TypeScript is the web dashboard stack.
3. REST endpoints are versioned under /api/v1 and documented with OpenAPI.
4. SQLite is the initial single-host database; persistence interfaces should allow PostgreSQL later.
5. The API runs unprivileged and binds to 127.0.0.1 by default.
6. Host changes are executed through narrow, typed privileged operations, never arbitrary shell execution.
7. Existing Bash/Python capabilities are migrated incrementally, not discarded.
8. Ubuntu and Debian are supported targets, with explicit per-module compatibility evidence.

## Consequences

The initial API can be built and tested without root or a live VPS. Authentication and the privileged helper must be implemented before any remote state-changing API is exposed. The dashboard must not be treated as a security boundary.
