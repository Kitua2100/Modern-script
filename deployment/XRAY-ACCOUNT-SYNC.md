# Live Xray account synchronization

This synchronizer connects the shared account database to the combined Xray
WebSocket service. It manages VMess, VLESS and Trojan subscriptions together.
The timer applies enabled and unexpired credentials to the daemon every 60
seconds. A successful synchronization restarts Xray, disconnecting existing
sessions so removed credentials cannot remain connected.

## Preparation

Use an isolated staging VPS. Install and verify Xray-core from its official
release source before proceeding. Create a dedicated service identity and
configuration directory:

```bash
sudo groupadd --system modern-xray-ws
sudo useradd --system --gid modern-xray-ws --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin modern-xray-ws
sudo install -d -o root -g modern-xray-ws -m 0750 /etc/modern-xray-ws
sudo install -o root -g root -m 0600 /dev/null /etc/modern-xray-ws/domain.env
```

Set XRAY_DOMAIN=vpn.example.com in the domain file. Obtain a valid TLS
certificate for the hostname and confirm certificate/key paths match the
WebSocket renderer TLS plan. Install the reviewed Nginx site for the same
hostname; do not overwrite an existing virtual host without merging it.

Install modern-xray-ws.service, modern-xray-ws-sync.service and
modern-xray-ws-sync.timer into /etc/systemd/system/. The Xray service uses
the dedicated modern-xray-ws user and group. The config is root-owned,
group-readable (0640), and its parent directory is root-owned mode 0750.

```bash
sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/modern-xray-ws.service
sudo systemd-analyze verify /etc/systemd/system/modern-xray-ws-sync.service
```

## Account reconciliation

The synchronizer reads /root/.modern-script/accounts.db. The database must
be root-owned and private. It validates the candidate with xray run -test
before changing the service. Removed or expired users are excluded; after
successful restart, existing sessions are disconnected. Previous config
backups are root-only.

Run one reconciliation:

```bash
sudo /usr/bin/python3 /opt/modern-script/deployment/sync-xray-ws.py
```

Enable the timer after the one-shot run passes:

```bash
sudo systemctl enable --now modern-xray-ws-sync.timer
sudo systemctl status modern-xray-ws-sync.timer
sudo journalctl -u modern-xray-ws-sync.service -n 50 --no-pager
```

When no VMess, VLESS or Trojan subscriptions are active, the synchronizer
stops Xray rather than leaving an empty daemon running. If one protocol has
no clients while another has active clients, its inbound remains present
and its inbound is omitted.

## Acceptance

For each protocol, create a short-lived test subscription, activate it,
synchronize, and verify a valid client connects. Confirm a wrong credential
fails. Suspend and synchronize, then confirm the existing session is
disconnected and the credential cannot reconnect. Repeat for expiry and
deletion. Reboot staging and verify the timer restores intended state. Test
with zero users, one protocol populated, and all three protocols populated.
Do not claim lifecycle enforcement until these checks pass on the real host.
