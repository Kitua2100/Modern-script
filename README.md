# Modern-script

Provider-independent VPS management script for installing, configuring and
operating VPN and proxy services on a server you administer.

**Author: FRANCIS TECHNOLOGIES KENYA**

Original project: Kitua2100/script. Preserve original panel names and credits; additional labels in the legacy menu archive still require inspection.

## Development status

Pre-alpha. No production installer or VPN services are ready yet.

## Design requirements

- Use the same setup on AWS, Akamai Cloud (Linode), Oracle Cloud, Vultr and other providers. Determine compatibility from the VPS operating system and capabilities.
- Target the Ubuntu and Debian releases in the [VPS compatibility guide](deployment/VPS-COMPATIBILITY.md). Verify each platform before claiming support.
- Preserve SSH access, existing firewall rules and unrelated services.
- Use supported packages and verified release artifacts.
- Restrict private key permissions and avoid collecting credentials in logs.
- Require explicit approval for destructive changes.
- Provide modular service management, account expiry, backups and diagnostics.
- Preserve original ownership and attribution. No new license grant is implied.

## Initial audit

Legacy installer removes firewall packages, performs unconditional distribution upgrades, grants excessive TLS key permissions and executes remote installer code. These patterns will not be carried forward. See the [legacy compatibility comparison](deployment/LEGACY-COMPARISON.md) for the Oracle Ubuntu 24.04 audit.


## Development preview

Run from a checked-out repository on a Linux server:

```bash
bash genz.sh --check
bash menu.sh
bash menu.sh --status
```

These commands are read-only. The panel shows hostname, kernel, CPU cores, uptime, memory, disk and selected service states. Service status is informational, not proof of VPN readiness. No installation or account management is implemented yet.

## Premium subscriptions (in development)

SQLite metadata foundation supports premium/trial records, expiry timestamps, validated usernames and protocol labels. New records are disabled by default. Metadata activation, deactivation, renewal, deletion, search and expiry processing are implemented. Lifecycle changes are recorded in a transactional audit table. Online detection, scheduled expiry and real VPN enforcement remain pending. No credentials are stored by this foundation.

## Server installation (development preview only)

Use a separate Ubuntu or Debian test VPS with systemd. Do not deploy this preview as a production VPN service.

1. Connect to your server using SSH: `ssh YOUR_USER@YOUR_SERVER_IP`.
2. Install the development prerequisites:

   ```bash
   sudo apt-get update
   sudo apt-get install -y git python3
   ```

3. Clone the private repository using an authorized GitHub account and SSH key or HTTPS personal access token with repository read access. Never put tokens in commands or repository URLs.

   ```bash
   git clone https://github.com/Kitua2100/Modern-script.git
   cd Modern-script
   ```

4. Run the read-only compatibility check and tests:

   ```bash
   bash genz.sh --check
   python3 -m unittest discover -s tests
   ```

5. Open the development panel:

   ```bash
   bash menu.sh
   ```

   Select 0 to exit. The panel does not install VPN services or create live VPN accounts.

To update the preview, run `git pull --ff-only` from the repository directory and rerun the tests. To remove the preview, remove only the cloned project directory after preserving any local data you need.

Production installation, service configuration, firewall changes, credential provisioning and uninstall procedures will be documented when implemented and tested. Do not run the legacy installer as a substitute.

### Premium panel preview

Run `bash menu.sh` and select 3, or run `python3 premium.py`. Use the same trusted Linux administrator account consistently: the database is stored in `~/.modern-script/accounts.db` with private permissions. Premium durations are in days, trials in minutes, and expiry is displayed in UTC. Activation changes desired metadata only; no live VPN access or online detection is available yet.

## Developer contact

FRANCIS TECHNOLOGIES KENYA — WhatsApp: +254717640862

### Base dependency installer

Run `bash genz.sh --plan` to review the dependency plan without changes. On a supported test server, run `sudo bash genz.sh --install-base` and type `INSTALL` to approve package installation. This refreshes APT indexes and installs Python 3 and CA certificates without permitting package removals. APT may upgrade requested dependencies or run package hooks; review its prompts. No VPN, firewall or SSH configuration is performed. Full installation, rollback and logging are not yet implemented.

### SSH integration status

The [managed SSH preview](deployment/SSH.md) provides a restricted OpenSSH
configuration and administrator commands for issuing expiring keys and
revoking them. The premium panel continues to manage subscription metadata.
Restricted forwarding passed on Oracle Ubuntu 24.04 AMD64 using an isolated
listener. On-host validation of the issuance and revocation CLI is pending.

## Interactive domain setup

From the repository directory, run:

```bash
bash genz.sh --setup clients.json ws-candidate
```

Enter your own DNS hostname when prompted, such as `vpn.example.com`. The
setup uses it for the Xray WebSocket bundle's Nginx hostname and certificate
paths. Prepare the VMess, VLESS and Trojan credentials using the
[VPS protocol acceptance guide](deployment/ORACLE-TEST.md). Use a new output
directory. To validate the Xray candidate with an installed, verified Xray
binary, use `bash genz.sh --setup --validate clients.json ws-candidate`.

The output contains `config.json`, the HTTP ACME site `nginx-http.conf`, and
the HTTPS WebSocket site `nginx.conf`. Follow the acceptance guide in that
order and run `sudo bash genz.sh --check-protocol xray-ws vpn.example.com`
after obtaining the certificate.

For the direct TLS, OpenVPN, WireGuard and Shadowsocks service paths, see the
[protocol deployment guide](deployment/PROTOCOL-DEPLOYMENT.md). Consult the
[acceptance matrix](deployment/ORACLE-TEST.md#live-results) for verified live results.

See the [legacy expiry comparison](deployment/LEGACY-EXPIRY.md) for date entry,
managed SSH cleanup, and the current limits on session enforcement.
