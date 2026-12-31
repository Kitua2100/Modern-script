# Legacy service parity: Dropbear, Squid and supporting services

This roadmap ports useful capabilities of older VPS auto-scripts into
Modern-script as independently testable, auditable service integrations.
It does not import remote shell installers, obfuscated scripts, bundled
binaries, or unsafe host-wide firewall/SSH rewrites.

## Implementation order

| Priority | Service | Intended role | Lifecycle integration | Decision |
| --- | --- | --- | --- | --- |
| P0 | Dropbear | Lightweight SSH-compatible listener | Managed Linux account, password/PAM authentication where supported, expiry, suspension, reactivation and deletion; dedicated systemd unit and separate port | Implement after password-based SSH lifecycle is accepted on staging |
| P0 | Squid | Authenticated HTTP/HTTPS forward proxy | Per-account salted password verifier, active-user snapshot, expiry/suspension reconciliation, connection limits and access accounting | Implement alongside Dropbear, but keep proxy authentication separate from Linux passwords |
| P1 | Stunnel | TLS wrapper for selected legacy transports | Service-level certificate lifecycle, listener health, reload and expiry monitoring; no duplicate account database | Optional transport only; never enable by default |
| P1 | BadVPN UDPGW | UDP relay for compatible clients | Service-level start/stop, bind restrictions, traffic accounting and rate limits | Optional relay; not an independent user-authentication protocol |
| P1 | Privoxy | HTTP filtering/forward proxy | Service-level configuration validation, safe reload and per-instance isolation | Optional; not an account system |
| P1 | Fail2ban | Host intrusion-response integration | Managed jail snippets, log-source checks, safe reload and status reporting | Integrate without replacing operator firewall policy |
| P2 | Monitoring and traffic tools | Connection and usage visibility | Per-service collectors, bounded retention, quotas and alerting | Prefer maintained distribution tools and native counters |
| Excluded by default | DDoS Deflate | Legacy shell-based IP blocking | No automatic firewall mutation | Do not port the obsolete script; evaluate provider controls and maintained alternatives |
| Excluded by default | Webmin | General-purpose server administration panel | Not applicable | Do not expose a second privileged web panel; use the Modern-script control plane |

## Shared lifecycle contract

Every account-backed service must implement issue, list, export (when
applicable), rotate credentials, renew, suspend, reactivate, expire, revoke
and delete. Each operation must:

1. Validate protocol, status and UTC expiry in the shared DB.
2. Apply changes through a narrowly scoped root-owned reconciler, not
   arbitrary shell commands from the interactive panel.
3. Write generated state atomically with root ownership and restrictive modes.
4. Remove inactive credentials and disconnect existing sessions where the
   service supports it; document when it cannot terminate sessions.
5. Be idempotent, serialized with a lock, auditable and safe after interruption.
6. Preserve unrelated services, listeners, firewall rules and administrator
   access. No automatic port opening or SSH daemon replacement.
7. Include unit tests, seven-image Ubuntu/Debian CI preview, and isolated
   staging acceptance before merge or production use.

## Dropbear design gates

- Use a dedicated systemd unit and configuration file; never replace or
  reconfigure the host's OpenSSH service.
- Verify the distribution package's PAM support before offering password
  authentication. If PAM is unavailable or unsupported by the build, fail
  closed rather than silently falling back to key-only behavior.
- Reuse managed Linux identities only after the password-based SSH lifecycle
  passes staging. Keep root login disabled and constrain forwarding, shell
  access and permitted users explicitly.
- Bind to a separately configured port/address. Inspect listeners and require
  operator approval; never assume a legacy default port is free.
- Reconcile expired, suspended and deleted accounts. Test new-login rejection
  and active-session termination.
- Do not enable Dropbear automatically or alter the OpenSSH listener.

## Squid design gates

- Use the distribution Squid package and a dedicated managed include file.
  Never overwrite the operator's main squid.conf.
- Authenticate with a supported helper and salted password hashes; never
  store plaintext proxy passwords in SQLite, logs, process arguments or
  generated configs. Password issuance/rotation writes private mode-0600 files.
- Generate a root-owned active-user snapshot from enabled, unexpired Squid
  subscriptions. The helper must not read the private account DB.
- Reconcile suspension, expiry, deletion and password rotation. Test whether
  existing connections close, and document the maximum revocation delay.
- Default to authenticated access; deny localhost, private, link-local and
  metadata destinations unless explicitly allowed. Bind to loopback until
  an operator selects a public interface.
- Validate candidate configuration with squid -k parse before reload. Use a
  dedicated instance where needed; never restart unrelated Squid instances.
- Add per-user connection limits and byte accounting only after the selected
  helper and log format reliably identify the authenticated username.

## Acceptance matrix

For each service, staging must cover install/remove, config validation,
service start/stop/reload, valid and invalid authentication, issue, renewal,
suspension, reactivation, expiry, deletion, existing-session revocation,
reboot recovery, log redaction, file ownership and firewall isolation.
Test Ubuntu 20.04 with applicable Pro/ESM coverage, Ubuntu 22.04/24.04 and
Debian 12/13 first; extend to remaining CI target images after package and
service behavior is confirmed.

## Non-goals

- No copying legacy installer scripts or remote execution pipelines.
- No automatic distribution upgrade, reboot, firewall flush, SSH replacement,
  package purge or public listener exposure.
- No claim of service-level enforcement from DB metadata or container CI alone.
- No merge or deployment based only on passing unit tests.
