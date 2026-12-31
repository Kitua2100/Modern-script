# VPS compatibility

Modern-script is designed for VPS owners and administrators on AWS, Akamai
Cloud (Linode), Oracle Cloud, Vultr and other providers. Use the same
installation and configuration flow on each provider. Select any necessary
firewall rules, IP mappings and DNS settings through the provider's own tools.

## Supported release targets

| Distribution | Installation target |
| --- | --- |
| Ubuntu LTS | 20.04, 22.04, 24.04 and 26.04 |
| Ubuntu interim | 26.10, while covered by upstream maintenance |
| Debian stable | 12 and 13 |
| Debian 11 | Diagnostics only; package installation is blocked |

Ubuntu 20.04 standard maintenance ended in May 2025. Treat it as an
installation target only where the host has applicable Ubuntu Pro / ESM
security coverage. End-of-life releases are not supported installation
targets. New releases are added after their image, package and service
compatibility is tested.

## Host requirements

| Layer | Target or requirement |
| --- | --- |
| CPU architecture | AMD64 and ARM64. Verify downloaded binaries match the VPS architecture. |
| Service management | A running systemd instance and administrator access for package and service installation. |
| Package sources | Working APT sources for the installed OS. Use packages and verified release artifacts appropriate for that release. |
| Network | An available listener address and port, inbound reachability from the intended clients and access to any required provider firewall settings. |
| Tunnel support | Check TUN availability for OpenVPN and kernel or runtime WireGuard support before enabling the corresponding service. |

The VMess service unit deliberately avoids systemd's `LoadCredential`
directive and uses a dedicated unprivileged service account, so it can run
on Ubuntu 20.04's systemd 245 series. CI verifies the unit with each target
release's own `systemd-analyze` parser.

Provider names indicate deployment targets. Host capabilities can differ
between images, instance types and plans on the same provider. Protocol
support is recorded per tested OS, architecture and service version.

## Check a new host

1. Run `bash genz.sh --check` and `bash deployment/check-packages.sh`.
2. Run `bash genz.sh --check-protocol PROTOCOL` for the intended default
   listeners. Checks inspect local state and return a nonzero status when a
   prerequisite is missing or a listener conflicts. For the WebSocket bundle,
   add the domain after certificate issuance to check the generated certificate
   paths. Use elevated privileges for listener ownership and private key
   readability checks. Confirm custom ports separately.
3. Run `ip -brief address` and `sudo ss -lntup`. Identify an available
   address and port. When a public address is mapped to a private VPS address,
   bind the service to the address assigned inside the VPS and give clients
   the reachable public address or DNS name.
4. Check the host firewall and any upstream provider firewall separately.
   Limit temporary test rules to your test client. Keep administrative SSH
   reachable while changing listeners or firewall rules.
5. Follow the [protocol acceptance checklist](ORACLE-TEST.md) and record the
   provider, OS, CPU architecture, service versions and results.

## Evidence required before release

The GitHub Actions matrix tests platform detection, the installer plan and
Python tests on each target userspace. Real VPS tests are still required for
package installation, systemd startup, ARM64 binaries, kernel networking,
DNS and TLS, authenticated connections, revocation and reboot recovery.

Run the same checklist first on the separate staging VPS, then on other
providers and on both architectures. Publish a support claim after the
relevant host and protocol tests pass. If a platform differs, document the
exact OS, architecture or network prerequisite that affects the result.
