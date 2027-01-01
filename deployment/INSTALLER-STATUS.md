# Real service installer

The release installer is an adapter-based, fail-closed deployment process. It
must install and configure a real daemon, validate its configuration, connect
the management lifecycle, and enable expiry reconciliation. Installing files
or creating subscription metadata alone does not count as protocol installation.

## Current adapters: SSH, Wireguard and Shadowsocks

Run from a verified release extracted to `/opt/modern-script`:

```bash
sudo bash /opt/modern-script/scripts/install.sh --plan
sudo bash /opt/modern-script/scripts/install.sh --install-ssh
```

The SSH adapter installs OpenSSH and Python prerequisites, creates the dedicated
`msvpn_clients` group, adds a narrowly scoped OpenSSH `Match Group` drop-in,
checks the effective policy with `sshd -t` and `sshd -T`, initializes the
existing root-owned subscription database without replacing existing records,
installs the SSH expiry reconciler, and reloads (not restarts) an already active
SSH daemon. It does not change global SSH policy, open firewall ports, add
group members, or replace a conflicting administrator drop-in. Keep the current
administrator session open and test a managed login separately.

The adapter refuses to run unless the release is root-owned under
`/opt/modern-script`, the host is a supported Ubuntu/Debian release, systemd
is active, and the standard OpenSSH drop-in include is present.

## Remaining adapters (not yet installable)

- **Xray (VMess/VLESS/Trojan):** must verify and install an upstream Xray binary,
  obtain/validate TLS material where required, create service identity and
  config, install units/timers, run `xray run -test`, and verify live listeners.
- **WireGuard:** must install wireguard-tools, generate server keys, validate
  non-overlapping address/endpoint settings, create a protected interface
  configuration, install the unit and reconciler, and verify a handshake.
- **Shadowsocks:** must install shadowsocks-libev, provision its dedicated
  identity/config directories and endpoint settings, install units/timer, and
  verify TCP and UDP traffic.
- **OpenVPN:** server PKI/listener installation and subscription enforcement
  must be integrated before it is offered as a completed adapter.

Until each adapter has those steps and isolated-VM acceptance, the installer
must refuse to claim that protocol is installed. The existing protocol
management commands remain available for controlled manual staging only.
