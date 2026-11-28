# Integration and release checklist

FRANCIS TECHNOLOGIES KENYA — Developer FRANCIS — WhatsApp +254717640862

Status: pre-alpha. Supporting modules are not a deployable VPN service.

- Integrate locked SSH provisioning with a root-owned database, key installation and verified revocation.
- Validate and deploy protocol configurations using installed service binaries.
- Implement trusted session and usage collectors, expiry scheduling and actual quota enforcement.
- Connect dashboard and reseller views to authenticated identities; implement Telegram transport with private administrator authorization.
- Implement transactional service configuration, backups, rollback and firewall changes preserving management access.
- Run all unit tests, then test on a clean Oracle Ubuntu instance. Verify connectivity, revocation, restart behavior and resource usage.
- Do not advertise production readiness until these checks pass.

Preview: run python3 -m unittest discover -s tests and bash genz.sh --check on a supported test host.

## Protocol acceptance

See [VPS compatibility](deployment/VPS-COMPATIBILITY.md) for the target
platforms and [protocol acceptance](deployment/ORACLE-TEST.md) for the test
sequence to run on each provider.
