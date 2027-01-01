# Real service installer

ModernScript's installer must configure real daemons, validate their configs,
connect their account reconcilers, and verify the services. Downloading files
or creating subscription metadata is not protocol installation.

Run all installation work on an isolated VPS first. The release must be
signature-verified and extracted root-owned at `/opt/modern-script`.

## SSH

```bash
sudo bash /opt/modern-script/scripts/install.sh --plan
sudo bash /opt/modern-script/scripts/install.sh --install-ssh
```

Installs OpenSSH/Python, creates the dedicated `msvpn_clients` group, adds a
scoped password-only `Match Group` policy, checks the effective configuration
with `sshd -t` and `sshd -T`, initializes the existing root subscription DB
without replacing records, installs the SSH expiry reconciler, and reloads an
already-running daemon. It does not change global SSH authentication policy,
add group members, or open firewall ports. Keep the current administrator
session open and test a managed login separately.

## WireGuard

```bash
sudo MODERN_WG_ENDPOINT=vpn.example.com \
  bash /opt/modern-script/scripts/install.sh --install-wireguard
```

Optional settings: `MODERN_WG_ADDRESS` (default `10.83.0.1/24`),
`MODERN_WG_PORT` (default `51820`), and `MODERN_WG_DNS` (default
`1.1.1.1`). The installer installs `wireguard-tools`, validates the private
subnet and route overlap, generates a server key, creates root-only base and
active configs, validates with `wg-quick strip`, initializes the shared
subscription DB, installs the peer reconciler, and starts/enables the interface
and timer. It does not configure NAT or firewall ingress. The panel now
provisions peer credentials, activates/suspends/renews/deletes subscriptions
through the shared DB, reconciles peers, and exports root-only client profiles.
Live client handshake, expiry/reboot and recovery acceptance remain pending.

## Shadowsocks

Set the listener to an IP actually assigned to the VPS and the endpoint to the
address clients will use:

```bash
sudo MODERN_SS_LISTEN_ADDRESS=10.0.0.15 \
  MODERN_SS_ENDPOINT_HOST=ss.example.com \
  bash /opt/modern-script/scripts/install.sh --install-shadowsocks
```

The installer installs `shadowsocks-libev`, creates a locked service identity
and protected config directories, initializes the shared DB, installs the
per-account service template and reconciliation timer, and validates settings.
No account listener starts until a subscription is active. The panel now
provisions credentials, activates/suspends/renews/deletes subscriptions through
the shared DB, reconciles per-account services, and exports root-only connection
profiles. Live TCP/UDP traffic, expiry/reboot and recovery acceptance remain pending.

## Xray WebSocket and gRPC (VMess/VLESS/Trojan)

Set MODERN_XRAY_VERSION to a pinned XTLS/Xray-core release tag,
MODERN_XRAY_DOMAIN to a DNS name pointing to the VPS, and MODERN_XRAY_EMAIL
to an ACME contact address. Then invoke scripts/install.sh --install-xray.

The adapter downloads the pinned official Xray-core release for AMD64 or
ARM64, checks the archive against the release's published SHA2-256 digest,
installs a dedicated service identity, obtains a Let's Encrypt certificate
through Nginx webroot validation, installs the Nginx TLS/HTTP2 reverse proxy with WebSocket and gRPC routes,
initializes the shared subscription database and enables the existing
VMess/VLESS/Trojan reconciler. DNS must already point to the VPS and TCP
80/443 must be reachable. Certbot renewal reloads Nginx. Existing Nginx sites
and Xray state are not overwritten.

The code-level synchronizer selects enabled, unexpired credentials and
restarts Xray after changes. The panel provisions VMess/VLESS/Trojan credentials,
activates and suspends accounts, reconciles the shared service, and exports
private profiles containing both WebSocket and gRPC TLS links. Both transports use
separate loopback-only Xray inbounds; Nginx exposes only HTTPS on TCP 443. Real client connections, wrong-credential rejection,
suspension, expiry and reboot acceptance remain pending.

## OpenVPN

Set MODERN_OVPN_HOST to the public DNS name or IP, with optional
MODERN_OVPN_NETWORK (default 10.82.0.0/24), MODERN_OVPN_PORT (default 1194)
and MODERN_OVPN_TRANSPORT (default udp), then invoke
scripts/install.sh --install-openvpn.

The adapter installs OpenVPN and Easy-RSA, interactively initializes a
dedicated CA with a passphrase, issues a server certificate, generates a
TLS-crypt key and CRL, renders the server config and enables the
OpenVPN systemd instance (openvpn-server@ on newer packages, with openvpn@ fallback for older Ubuntu packages). The existing
manage-openvpn-clients.py supports issue, renew, revoke and private profile
export against that PKI. Revocation must be followed by a controlled daemon
restart and a fresh rejected-client test.

OpenVPN is not yet wired into the subscription panel's
create/suspend/reactivate/renew/delete/expiry transaction. Do not sell or
mark OpenVPN subscriptions active through the panel until that integration
and real client acceptance pass.

## Release gates still outstanding

- OpenVPN panel lifecycle wiring, including certificate rotation, safe profile
  export, revocation/reload, failure rollback and expiry reconciliation.
- Real installations on separate fresh Ubuntu 20.04/22.04/24.04 and Debian
  12/13 VPS instances, with architecture coverage where available.
- Successful and rejected client connection tests for each protocol, including Xray.
- Account create, activate, suspend, reactivate, renew, expire and delete tests.
- Reboot persistence, encrypted backup/restore and recovery acceptance.
- Signed one-command bootstrap that verifies Sigstore identity, checksums
  and release provenance before extracting root-owned files and invoking
  this installer.

No adapter opens provider firewall ports or configures forwarding/NAT
automatically. Do not install on production until all release gates pass.
