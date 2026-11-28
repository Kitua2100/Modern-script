# VPS compatibility

Modern-script is designed for VPS owners and administrators on AWS, Akamai
Cloud (Linode), Oracle Cloud, Vultr and other providers. Use the same
installation and configuration flow on each provider. Select any necessary
firewall rules, IP mappings and DNS settings through the provider's own tools.

## Initial platform targets

| Layer | Target or requirement |
| --- | --- |
| Operating system | Ubuntu 20.04, 22.04, 24.04 and 26.04. Debian 12 and 13. Use a release with applicable security maintenance. |
| CPU architecture | AMD64 and ARM64. Verify downloaded binaries match the VPS architecture. |
| Service management | A running systemd instance and administrator access for package and service installation. |
| Package sources | Working APT sources for the installed OS. Use packages and verified release artifacts appropriate for that release. |
| Network | An available listener address and port, inbound reachability from the intended clients and access to any required provider firewall settings. |
| Tunnel support | Check TUN availability for OpenVPN and kernel or runtime WireGuard support before enabling the corresponding service. |

Provider names indicate deployment targets. Host capabilities can differ
between images, instance types and plans on the same provider. Protocol
support is recorded per tested OS, architecture and service version.

Debian 11 is recognized by platform detection for legacy environments.
Debian ended its LTS on 31 August 2026 and standard-image package downloads
failed in our compatibility run. Debian 11 is outside the release test
matrix. See the [Debian LTS notice](https://www.debian.org/News/2026/20260831).

## Check a new host

For an SSH session from a phone, see the [Termius test checklist](TERMIUS-TEST.md).

1. Run `bash genz.sh --check` and `bash deployment/check-packages.sh`.
2. Run `ip -brief address` and `sudo ss -lntup`. Identify an available
   address and port. When a public address is mapped to a private VPS address,
   bind the service to the address assigned inside the VPS and give clients
   the reachable public address or DNS name.
3. Check the host firewall and any upstream provider firewall separately.
   Limit temporary test rules to your test client. Keep administrative SSH
   reachable while changing listeners or firewall rules.
4. Follow the [protocol acceptance checklist](ORACLE-TEST.md) and record the
   provider, OS, CPU architecture, service versions and results.

## Evidence required before release

The GitHub Actions matrix tests platform detection, the installer plan and
Python tests on each target userspace. Real VPS tests are still required for
package installation, systemd startup, ARM64 binaries, kernel networking,
DNS and TLS, authenticated connections, revocation and reboot recovery.

Run the same checklist first on the Oracle test VPS, then on other providers
and on both architectures. Publish a support claim after the relevant host
and protocol tests pass. If a platform differs, document the exact OS,
architecture or network prerequisite that affects the result.
