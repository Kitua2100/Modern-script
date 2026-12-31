# Managed WireGuard peers

Modern-script stores WireGuard peer public keys and tunnel addresses in the
shared subscription database. Client private keys are generated on the VPS
and stored separately under a root-only directory. The server config is
rebuilt from a protected interface-only base file and the active, unexpired
peer registry. The reconciliation timer applies changes to the running
interface with wg syncconf, so removed peers lose access without restarting
the tunnel.

## Prepare the isolated server

Install wireguard-tools and ensure the host supports WireGuard. Create the
base configuration with one [Interface] section only; do not add [Peer]
sections because Modern-script owns those entries:

```ini
[Interface]
Address = 10.83.0.1/24
ListenPort = 51820
PrivateKey = REPLACE_WITH_SERVER_PRIVATE_KEY
```

Store the file as /etc/wireguard/modern-wg.base.conf, owned by root mode
0600. Create /etc/wireguard/modern-wg.endpoint with root ownership and mode
0600, containing ENDPOINT=vpn.example.com and optionally DNS=1.1.1.1.
Create the private peer key directory:

```bash
sudo install -d -o root -g root -m 0700 /etc/modern-wireguard/clients
sudo install -o root -g root -m 0600 modern-wg.base.conf /etc/wireguard/modern-wg.base.conf
sudo install -o root -g root -m 0600 modern-wg.endpoint /etc/wireguard/modern-wg.endpoint
```

Do not paste the server private key into GitHub, issues, chat or logs.

## Issue and export a peer

Create a WireGuard subscription in the account database, then issue its
server-generated key pair and tunnel address:

```bash
sudo -H python3 deployment/manage-wireguard.py issue USERNAME
```

Activate the subscription in the panel. Export the client profile to a new
file in a root-owned private directory:

```bash
sudo install -d -o root -g root -m 0700 /root/.modern-script/wireguard-profiles
sudo -H python3 deployment/manage-wireguard.py export USERNAME --output /root/.modern-script/wireguard-profiles/USERNAME.conf
```

The profile contains a private key and must be transferred to the customer
through a secure channel. The server-side client private key is retained
root-only so an authorized administrator can regenerate a profile.

## Reconciliation

Install modern-wireguard-sync.service and modern-wireguard-sync.timer into
/etc/systemd/system/. The sync service runs as root with only the network
administration capability and read-only access to the account database.

```bash
sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/modern-wireguard-sync.service
sudo systemctl start modern-wireguard-sync.service
sudo systemctl enable --now modern-wireguard-sync.timer
sudo wg show modern-wg
```

Active and unexpired subscriptions are applied. Suspended and expired peers
are removed from the running interface. Deleted subscriptions also remove
their orphaned client private-key files. Renewal and reactivation restore
the peer when the timer next reconciles.

## Acceptance

On the staging VPS, verify client handshake and tunnel traffic. Then test
wrong keys, suspension, expiry, renewal, reactivation and deletion. Confirm
removed peers disappear from wg show and can no longer exchange traffic.
Test timer recovery after reboot. This manages tunnel peers only; Internet
forwarding, NAT, per-peer traffic quotas and multi-device limits need their
own integration tests.