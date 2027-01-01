# Modern-script

Set up and manage VPN, proxy, and restricted SSH services on an Ubuntu or
Debian VPS you administer. Modern-script is a **deployment preview** with
separate guides for each protocol.

## Quick start

Use a test VPS with systemd and an administrator account. Connect over SSH,
then clone the repository and run the compatibility check:

```bash
sudo apt-get update
sudo apt-get install --no-remove --no-install-recommends git python3
git clone https://github.com/Kitua2100/Modern-script.git
cd Modern-script
bash genz.sh --check
python3 -m unittest discover -s tests -q
bash menu.sh
```

Cloning requires GitHub read access while the repository is private. Once it
is public, the same clone command works without GitHub sign-in.

The compatibility check inspects the host. The menu opens the server dashboard
and subscription panel. The optional `genz.sh --install-base` helper installs
only base Python/certificate dependencies; it does not install VPN services.
The new adapter-based service installer is still in draft and must be used only
on an isolated staging VPS. See the [installer status and adapter commands](deployment/INSTALLER-STATUS.md).

## Compatibility

- **Ubuntu target releases:** 20.04, 22.04, 24.04, 26.04 LTS and 26.10.
  Ubuntu 20.04 requires applicable Ubuntu Pro / ESM coverage.
- **Debian target releases:** 12 and 13. Debian 11 is diagnostics-only and
  cannot run the package installer.
- **Architectures:** AMD64 and ARM64. Each architecture and protocol requires
  its own acceptance evidence; a container preview is not a live VPS test.
- **Release policy:** support follows upstream security-maintenance windows.
  New Ubuntu and Debian releases are added to the compatibility matrix after
  their images and package/service behavior are tested. End-of-life releases
  are not installation targets.
- **Live baseline:** Oracle Ubuntu 24.04.5 AMD64 passed controlled protocol
  tests. Other platforms are tracked in the
  [compatibility guide](deployment/VPS-COMPATIBILITY.md).

## Choose a protocol

| Protocol | Start here |
| --- | --- |
| VMess, VLESS, and Trojan over WebSocket | [WebSocket, Nginx, and certificate setup](deployment/ORACLE-TEST.md#xray-websocket-and-nginx) |
| VLESS and Trojan over direct TLS | [Direct TLS setup](deployment/XRAY-TLS.md) |
| Password-based SSH forwarding | [Managed SSH setup](deployment/SSH.md) |
| OpenVPN TCP and UDP | [Subscription authentication and expiry](deployment/OPENVPN-ACCOUNT-LIFECYCLE.md) |
| WireGuard | [WireGuard peer profiles and managed lifecycle](deployment/WIREGUARD.md) |
| Shadowsocks TCP and UDP | [Managed Shadowsocks accounts](deployment/SHADOWSOCKS-ACCOUNT-LIFECYCLE.md) |

See the [deployment guide](deployment/PROTOCOL-DEPLOYMENT.md) for package and
service preparation and the [live results](deployment/ORACLE-TEST.md#live-results)
for the scope of each test. Public reachability and restart recovery still
need separate verification where the results mark them as pending.

### WebSocket domain prompt

After creating the private `clients.json` described in the WebSocket guide:

```bash
bash genz.sh --setup clients.json ws-candidate
```

Enter your own hostname, such as `vpn.example.com`. Use a new output directory.
The command generates the Xray configuration, an HTTP certificate bootstrap
site, and an HTTPS WebSocket site. Follow the guide to set up DNS, obtain the
certificate, and enable the sites in that order. If a verified Xray binary is
installed, add `--validate` immediately after `--setup` to validate the candidate.

## Premium and trial accounts

Choose **Premium user management** in the menu. Enter validity in days or a
last valid UTC date for premium accounts. Trials use minutes. SSH accounts are created as restricted Linux users with a password and expiry;
no public key is required. Run the panel with `sudo -H` so it can provision
managed SSH users and share the root-owned database with the expiry timer.
The current installer adapters support SSH, WireGuard and Shadowsocks.
The subscription panel connects WireGuard and Shadowsocks account creation,
activation, suspension, renewal, deletion and expiry to their service
reconcilers, and exports client profiles into root-only directories. These
integrations still require isolated live traffic, expiry and reboot acceptance.
OpenVPN and Xray are not yet installable through the panel; new accounts for
those protocols are blocked until their server and lifecycle adapters are ready.
See the [installer status](deployment/INSTALLER-STATUS.md) and [SSH guide](deployment/SSH.md).
The panel runs with `sudo -H` and stores records in the administrator-owned `~/.modern-script/accounts.db` (normally `/root/.modern-script/accounts.db`). Existing non-root databases require a reviewed migration; they are not copied automatically.
Use the [standalone VMess guide](deployment/VMESS.md) for VMess credential management.
The shared WebSocket bundle uses its own credential files. Account-sharing
limits are not enforced by live services yet. The
[expiry comparison](deployment/LEGACY-EXPIRY.md) describes session cleanup
and which behavior still needs a live test.

## Backup and restore

See the [encrypted backup and staged restore guide](deployment/BACKUP-RESTORE.md) for full account, protocol, PKI and service-configuration backups.

## Updates and troubleshooting

From the existing checkout, run:

```bash
git pull --ff-only
python3 -m unittest discover -s tests -q
bash menu.sh --status
```

Updating the checkout does not replace deployed configurations. Follow the
protocol guide before applying changes to a live service.

- **Install or startup trouble:** Run `bash genz.sh --check` and
  `bash deployment/check-packages.sh`. Check the service journal for the
  unit named in its guide.
- **Local service works but external clients cannot connect:** Check the guest
  firewall and the provider's ingress rules. For WebSocket HTTPS, check DNS
  and certificate availability too.
- **Reporting a bug:** Open a GitHub issue with the provider, OS version,
  architecture, protocol, command, and relevant error. Remove credentials
  and private keys from logs before sharing.

## Credits and license

Modern-script is maintained by **FRANCIS TECHNOLOGIES KENYA**.
The original project is [Kitua2100/script](https://github.com/Kitua2100/script).
See the [legacy compatibility comparison](deployment/LEGACY-COMPARISON.md)
for differences between the projects.

Developer WhatsApp: **+254717640862**.

A license for Modern-script has not been published in this repository.

## Modern Script management dashboard (pre-release)

The repository also contains a new Go management API and React dashboard for authenticated host inventory and typed operations. This control plane is separate from the existing Bash/Python protocol deployment tools.

- [Dashboard development and secure deployment](docs/DASHBOARD.md)
- [Core management engine](docs/CORE-ENGINE.md)
- [Security model and remaining release gates](docs/SECURITY-MODEL.md)
- [Example same-origin HTTPS Nginx site](deployment/nginx-modern-script.conf)

The dashboard requires TOTP MFA enrollment before management functions become available. The API binds to 127.0.0.1:8788 by default. Do not expose it directly to the Internet or use this pre-release control plane on production VPS hosts.

## Signed one-command installer

The signed-release workflow is configured to publish AMD64 and ARM64 release archives plus a Sigstore-signed bootstrap when a protected version tag is released. Install cosign first, then verify the bootstrap signature before executing it:

```bash
tmp="$(mktemp -d)" && curl -fsSL https://github.com/Kitua2100/Modern-script/releases/latest/download/bootstrap.sh -o "$tmp/bootstrap.sh" && curl -fsSL https://github.com/Kitua2100/Modern-script/releases/latest/download/bootstrap.sh.sigstore.json -o "$tmp/bootstrap.sh.sigstore.json" && cosign verify-blob --bundle "$tmp/bootstrap.sh.sigstore.json" --certificate-identity-regexp '^https://github.com/Kitua2100/Modern-script/.github/workflows/release.yml@refs/tags/v.*$' --certificate-oidc-issuer https://token.actions.githubusercontent.com "$tmp/bootstrap.sh" && sudo bash "$tmp/bootstrap.sh" && rm -rf "$tmp"
```

The bootstrap verifies the signed checksum manifest and selected release archive before extracting it. By default it installs SSH. Set MODERN_PROTOCOLS to a comma-separated list of ssh, wireguard, shadowsocks, xray and openvpn to select additional adapters; pass the required MODERN_* settings through sudo with sudo --preserve-env or sudo env. See [signed release instructions](docs/SIGNED-RELEASES.md) and [installer acceptance status](deployment/INSTALLER-STATUS.md). A signed installer is not a substitute for fresh-VPS client, lifecycle, reboot and restore acceptance.

