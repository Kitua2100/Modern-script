# Compatibility audit

Original installer: Kitua2100/script, genz.sh. Inspection identified hardcoded HAProxy PPAs and backports, obsolete python package, incorrect Debian numeric version comparisons, forced distribution upgrades, firewall removal, unverified external installers and overly permissive TLS key permissions. Do not reproduce these behaviors.

Candidate targets: Ubuntu 20.04, 22.04, 24.04, 26.04 and Debian 11, 12, 13; AMD64 and ARM64. Older distributions are not production targets. Verify security maintenance for each host.

Run bash deployment/check-packages.sh for a read-only audit of local package candidates and runtime versions. Missing candidates must be reported rather than silently installing from obsolete repositories.

Known blocker: the VMess service uses LoadCredential, introduced in systemd 247, so Ubuntu 20.04 needs a different restricted service identity and configuration permission strategy.

## Protocol comparison

| Area | Legacy `script` | `Modern-script` |
| --- | --- | --- |
| Packages and OS detection | Reads OS version and pins HAProxy against release-specific PPAs or backports. | Uses an explicit platform matrix and inspects the host's configured APT candidates. |
| OpenVPN | Configures TCP and UDP profiles and starts separate service instances. The installer replaces `/etc/openvpn` with a downloaded archive. | The configuration planner supports TCP and UDP with version-specific cipher directives. PKI, service integration and authenticated connectivity still need testing. |
| SSH | Bundles OpenSSH, Dropbear and a custom WebSocket relay. | Has SSH policy, ownership and lifecycle modules. The legacy relay sends a fixed handshake response, so it cannot establish standards-compliant WebSocket sessions. |
| VMess, VLESS, Trojan and Shadowsocks | Splits Xray inbounds by protocol and transport. Nginx routes traffic to individual loopback ports. | Already builds protocol-specific loopback inbounds. VMess has a WebSocket renderer and service templates. The remaining protocol routes and deployment checks are pending. |
| Edge routing | HAProxy binds a broad port range and forwards to Nginx using the PROXY protocol. | Use explicit listeners and test each route before considering shared-port multiplexing. |

OpenVPN 2.4 plans use `ncp-ciphers` and set the fallback cipher explicitly to AES-256-GCM. Plans for 2.5 and later use `data-ciphers`. Both use TLS 1.2 as a minimum. See the [OpenVPN 2.5 manual](https://openvpn.net/community-docs/community-articles/openvpn-2-5-manual/).

Acceptance gates per platform: package resolution, isolated installation, configuration validation, service startup, authenticated connectivity, expiry enforcement, reboot persistence and uninstall without damaging existing services. None of these gates has yet been verified across the matrix.
