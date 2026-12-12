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
and subscription panel. For the optional base package installer, review
`bash genz.sh --plan`, then run `sudo bash genz.sh --install-base` and type
`INSTALL`. Follow a protocol guide below to configure and start its service.

## Compatibility

- **Target OS:** Ubuntu 20.04, 22.04, 24.04, and 26.04 LTS, plus Debian 12
  and 13. Ubuntu 20.04 requires applicable security maintenance. Debian 11
  is available for diagnostics only.
- **Target architectures:** AMD64 and ARM64. Check the test matrix before
  deploying to an unverified image, architecture, or provider.
- **Live baseline:** Oracle Ubuntu 24.04.5 AMD64 passed controlled protocol
  tests. Other platforms are tracked in the
  [compatibility guide](deployment/VPS-COMPATIBILITY.md).

## Choose a protocol

| Protocol | Start here |
| --- | --- |
| VMess, VLESS, and Trojan over WebSocket | [WebSocket, Nginx, and certificate setup](deployment/ORACLE-TEST.md#xray-websocket-and-nginx) |
| VLESS and Trojan over direct TLS | [Direct TLS setup](deployment/XRAY-TLS.md) |
| SSH key-only forwarding | [Managed SSH setup](deployment/SSH.md) |
| OpenVPN TCP and UDP | [OpenVPN server and client profiles](deployment/OPENVPN.md) |
| WireGuard | [WireGuard peer profiles](deployment/WIREGUARD.md) |
| Shadowsocks TCP and UDP | [Shadowsocks service setup](deployment/ORACLE-TEST.md#shadowsocks) |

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
last valid UTC date for premium accounts. Trials use minutes. New records
start disabled. The panel stores records under the running account's
`~/.modern-script/accounts.db`.

Use the [SSH guide](deployment/SSH.md) or
[standalone VMess guide](deployment/VMESS.md) for live credential management.
The shared WebSocket bundle uses its own credential files. Account-sharing
limits are not enforced by live services yet. The
[expiry comparison](deployment/LEGACY-EXPIRY.md) describes session cleanup
and which behavior still needs a live test.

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
