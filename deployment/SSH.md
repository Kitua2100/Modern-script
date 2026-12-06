# Managed SSH forwarding preview

The Oracle Ubuntu 24.04 AMD64 test used an isolated OpenSSH listener on
loopback. A public key authenticated and forwarded HTTP to an allowed
destination. OpenSSH refused a shell session and an unapproved destination.
The managed issuance and revocation CLI requires a separate on-host test.

## Configure an isolated test host

Use a root-owned checkout and run the panel with `sudo -H python3 premium.py`
so the subscriptions are stored in the root administrator's private database.
Create an SSH subscription with a lowercase username and activate it in the
panel. Use a new username that fits the managed `msvpn_` namespace.

Create the dedicated group and root-owned key directory:

```bash
getent group msvpn_clients || sudo groupadd --system msvpn_clients
sudo install -d -o root -g root -m 0755 /etc/modern-script/ssh-keys
python3 deployment/manage-ssh.py render-config
```

Review the generated Match block before adding it to the intended OpenSSH
server. For an Ubuntu or Debian test daemon, verify `UsePAM yes` so the locked
password on a managed user permits public-key authentication through PAM.
Keep the administrator session open and validate syntax with `sudo sshd -t`.
After creating the managed user, inspect the effective settings for it and
your administrator separately with `sudo sshd -T -C user=USERNAME,host=localhost,addr=127.0.0.1`
using the appropriate configuration file for each daemon. Verify the key
provider, shell and forwarding restrictions before exposing any listener.

## Issue and revoke

Supply only the client's Ed25519 public key. This example permits forwarding
to the test host's loopback HTTP port. The public key is stored in a root-owned
file and OpenSSH applies the subscription expiry to new connections.

```bash
sudo -H python3 deployment/manage-ssh.py issue alice 127.0.0.1 80 < alice.pub
```

A client connects as `msvpn_alice`. Use the port of the configured listener
for the test. Check a successful forward, an invalid key, a shell attempt,
and an unauthorized destination. Issuing again replaces the managed key.

```bash
sudo -H python3 deployment/manage-ssh.py revoke alice
```

Revoke the key before deactivating or deleting the subscription in the panel.
The panel still changes metadata only. Renewal requires issuing a new key
record with the new expiry. Key expiry blocks new authentication. Explicit revocation and reconciliation
also signal OpenSSH workers owned by the verified managed UID. This requires
Linux pidfds and Python 3.9 or later for active disconnects. On an older
runtime the key removal still blocks new authentication and the disconnect
command reports the missing capability.

## Periodic cleanup

Run `sudo -H python3 deployment/manage-ssh.py reconcile` to remove managed
key files for disabled, expired, deleted or reassigned subscriptions. The
command checks ownership against the database and Linux identity before
unlinking a key and signals matching OpenSSH workers. It preserves Linux
accounts and ignores processes belonging to other users or executables.
A session disconnect is verified only after the test tunnel stops carrying
traffic. Test on the isolated daemon before enabling the timer on the VPS.

For automatic cleanup on Ubuntu or Debian, install the project into
`/opt/modern-script` as root with no write permission for unprivileged users.
The supplied `modern-ssh-reconcile.service` and timer assume the root
administrator database at `/root/.modern-script/accounts.db`. Install both
units under `/etc/systemd/system/`, run `systemctl daemon-reload`, then start
the service once and inspect its result before enabling the timer with
`sudo systemctl enable --now modern-ssh-reconcile.timer`. The timer runs the
cleanup about once a minute. Keep a managed tunnel open while testing revocation. Verify traffic stops
on that connection, then check that a new login is rejected and the
administrator session still works.
