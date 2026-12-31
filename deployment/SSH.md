# Managed password-based SSH accounts

Modern-script creates Linux SSH identities on the server. Customers receive a
server-generated Linux username and choose a password; **no SSH public key is
required**. Passwords are collected with hidden terminal input and passed to
`chpasswd` over standard input. They are never stored in SQLite, audit records,
command arguments, or application logs.

The SSH service is forwarding-only. It does not provide an interactive shell,
PTY, agent forwarding, X11 forwarding, or tunnel devices.

## Prepare an isolated test host

Use a disposable Ubuntu or Debian VPS or a separate test OpenSSH daemon. Do not
replace the host's main SSH configuration or listener during initial testing.
Keep an existing administrator session open.

Run the panel as root so it uses the same private database as the reconciler:

```bash
sudo -H python3 premium.py
```

Create the dedicated group and print the candidate OpenSSH Match block:

```bash
getent group msvpn_clients || sudo groupadd --system msvpn_clients
sudo install -d -o root -g root -m 0755 /etc/modern-script
sudo -H python3 deployment/manage-ssh.py render-config
```

Review the output and add it only to the isolated SSH daemon's configuration.
The daemon must have PAM enabled (`UsePAM yes`) and password authentication
enabled for the managed group. Validate the exact daemon configuration with
`sshd -t -f PATH_TO_TEST_SSHD_CONFIG`, then inspect effective settings with
`sshd -T -f PATH_TO_TEST_SSHD_CONFIG -C user=msvpn_alice,host=localhost,addr=127.0.0.1`.
Do not expose the listener publicly until password authentication and
forwarding restrictions have been checked.

## Create and manage accounts

In Premium user management, choose Create premium or Create trial and select
protocol `ssh`. The panel asks for a password twice, creates the Linux user
under the dedicated `msvpn_clients` group, applies the restricted
`/usr/sbin/nologin` shell, records its UID ownership, and applies an account
expiry. The username presented to the SSH client is prefixed with `msvpn_`.

For an SSH identity created by an earlier key-only preview, use **Change SSH password** to set a password, then **Activate**. The panel only manages Linux identities already recorded in its ownership registry; it will not adopt unrelated system users.\n\nThe panel's SSH actions perform host operations:

- Renew updates the subscription expiry and Linux shadow expiry.
- Suspend locks the Linux password and disconnects verified SSH workers.
- Activate unlocks the password only when the subscription is still valid.
- Delete locks and disconnects the account, removes the verified Linux user,
  and deletes its ownership and subscription records.
- Change SSH password resets the password without exposing it in shell history.

Passwords must be at least 12 characters. The system does not retain a
recoverable copy. Administrators must use the password-reset action if a
customer loses a password.

## Automatic expiry and reconciliation

Install the supplied systemd service and timer only after the isolated test
passes. They run the reconciler as root against
`/root/.modern-script/accounts.db`. The reconciler locks accounts whose
subscription is disabled, expired, deleted, or no longer an SSH subscription,
then disconnects verified managed SSH workers. The database UTC expiry is the
source of truth; the Linux shadow expiry is an additional coarse safety guard.

```bash
sudo install -m 0644 deployment/modern-ssh-reconcile.service /etc/systemd/system/
sudo install -m 0644 deployment/modern-ssh-reconcile.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start modern-ssh-reconcile.service
sudo systemctl status modern-ssh-reconcile.service --no-pager
sudo systemctl enable --now modern-ssh-reconcile.timer
```

Check the journal after each run. A reconciliation error is not proof that
every account was disabled; investigate skipped ownership records before
continuing.

## Security and verification checklist

- Use a separate test listener and test users before touching production SSH.
- Verify password login succeeds for a valid account and fails for a wrong
  password, locked account, and expired subscription.
- Verify shell, PTY, agent, X11, and remote forwarding are unavailable while
  permitted local TCP forwarding works.
- Verify renewal, password reset, suspend, reactivate, deletion, and automatic
  expiry against both new connections and already-open sessions.
- Never place passwords in command-line arguments, shell history, test
  fixtures, screenshots, or support logs.
