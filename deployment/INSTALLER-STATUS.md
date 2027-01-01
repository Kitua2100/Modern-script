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

## Not yet installable

- **Xray (VMess/VLESS/Trojan):** requires a verified upstream binary install,
  domain/TLS setup, service identity, Nginx integration, validated config and
  live listener acceptance.
- **OpenVPN:** requires server PKI/listener installation and subscription
  lifecycle enforcement before it can be offered as a completed adapter.

The installer must not report either as installed. No adapter opens provider
firewall ports or configures internet forwarding/NAT automatically.
