# Managed Shadowsocks account lifecycle

On a fresh supported VPS, install the per-account server template and
reconciler with:

```bash
sudo MODERN_SS_LISTEN_ADDRESS=10.0.0.15 MODERN_SS_ENDPOINT_HOST=ss.example.com \
  bash /opt/modern-script/scripts/install.sh --install-shadowsocks
```

The subscription panel provisions the credential, activates/suspends/renews/
deletes the subscription, reconciles the per-account service, and exports the
connection profile under `/root/.modern-script/shadowsocks-profiles/`.
Profiles are root-only and must be transferred securely. Live TCP/UDP and
reboot acceptance are still required before production use.

Modern-script runs one shadowsocks-libev server instance per active
subscription. Each account receives a unique random password and a unique
port in the 20000–29999 range. The password is stored in the root-owned
subscription database and in a root-owned, service-group-readable config.
The client profile is exported separately to a root-only file.

## Prepare the staging server

Install shadowsocks-libev and create the dedicated service identity and
configuration directories:

```bash
sudo apt-get install --no-install-recommends --no-remove shadowsocks-libev
sudo groupadd --system modern-shadowsocks
sudo useradd --system --gid modern-shadowsocks --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin modern-shadowsocks
sudo install -d -o root -g modern-shadowsocks -m 0750 /etc/modern-shadowsocks
sudo install -d -o root -g modern-shadowsocks -m 0750 /etc/modern-shadowsocks/clients
sudo install -o root -g root -m 0600 /dev/null /etc/modern-shadowsocks/server.env
```

Set LISTEN_ADDRESS to a local unicast address assigned to the VPS and
ENDPOINT_HOST to the DNS name or IP address clients use:

```ini
LISTEN_ADDRESS=10.0.0.15
ENDPOINT_HOST=ss.example.com
```

Keep server.env root-owned mode 0600. The listener address is not the
client-facing address when the VPS provider maps a public address to a
private interface address.

## Issue and export a customer profile

Create a Shadowsocks subscription in the shared account panel, then issue
its credential and port:

```bash
sudo -H python3 deployment/manage-shadowsocks.py issue USERNAME
```

Activate the subscription in the panel. Export its ss:// link to a new file
in a private root-owned directory:

```bash
sudo install -d -o root -g root -m 0700 /root/.modern-script/shadowsocks-profiles
sudo -H python3 deployment/manage-shadowsocks.py export USERNAME --output /root/.modern-script/shadowsocks-profiles/USERNAME.txt
```

The link contains the account password. Transfer it securely and never
paste it into logs, issues, source control or public messages.

## Install reconciliation units

Install modern-shadowsocks@.service, modern-shadowsocks-sync.service and
modern-shadowsocks-sync.timer under /etc/systemd/system/:

```bash
sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/modern-shadowsocks@.service
sudo systemd-analyze verify /etc/systemd/system/modern-shadowsocks-sync.service
sudo systemctl start modern-shadowsocks-sync.service
sudo systemctl enable --now modern-shadowsocks-sync.timer
sudo systemctl list-units "modern-shadowsocks@*.service"
```

The reconciler starts a service for each enabled, unexpired account. It
stops services and removes active config files for suspended or expired
accounts. Reactivation and renewal regenerate the active config from the
stored credential. Deletion removes the subscription credential by database
cascade and the next reconciliation stops and removes its service config.

Each active port must be permitted for the intended clients in the VPS
firewall and provider ingress policy. The script does not change firewall
rules. Confirm both TCP and UDP traffic and verify wrong passwords fail.

## Acceptance

On staging, test successful TCP and UDP client traffic, invalid passwords,
suspension, expiry, renewal, reactivation, deletion and service recovery
after reboot. Verify each username maps to exactly one port and that no
service remains active after its subscription is disabled. Per-user traffic
quotas and connection limits are separate monitoring/enforcement work.