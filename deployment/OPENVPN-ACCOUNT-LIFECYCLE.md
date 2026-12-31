# OpenVPN subscription authentication and expiry

OpenVPN still requires a valid client certificate and private key. This
integration adds a second, database-backed username/password check so an
account can be suspended or expire without placing the CA signing key on the
public VPS. The client certificate remains a separate identity layer; the
account password is stored only as a salted PBKDF2 verifier.

## Prepare the authentication runtime

Create the dedicated group and install the helper. The helper runs as the
OpenVPN worker identity and reads only the root-generated hash snapshot:

```bash
sudo groupadd --system openvpn-auth
sudo install -d -o root -g root -m 0755 /usr/local/libexec
sudo install -o root -g root -m 0755 deployment/modern-openvpn-auth.py /usr/local/libexec/modern-openvpn-auth
sudo install -o root -g root -m 0644 deployment/modern-openvpn-tmpfiles.conf /etc/tmpfiles.d/modern-openvpn.conf
sudo systemd-tmpfiles --create /etc/tmpfiles.d/modern-openvpn.conf
```

The sync unit creates /run/modern-openvpn-auth as root:openvpn-auth mode
0750 and writes users.json as root:openvpn-auth mode 0640. The OpenVPN
worker runs as nobody:openvpn-auth and can read only this runtime snapshot,
not the private account database.

## Configure the OpenVPN server

Generate each TCP or UDP server configuration with the account-auth flag.
For example, adapt the listener, network and installed OpenVPN version:

```bash
sudo python3 deployment/render-openvpn.py --network 10.8.0.0/24 --port 1194 --transport udp --openvpn-version 2.6 --account-auth | sudo tee /etc/openvpn/server/modern-udp.conf >/dev/null
```

The account-auth configuration enables script-security, the auth-user-pass
verifier, username-as-common-name, a root-only Unix management socket, and
the nobody:openvpn-auth worker identity. The server still requires valid
client certificates. Do not start an account-auth server until the runtime
snapshot has been created.

## Issue, rotate and export credentials

Create an OpenVPN subscription in the shared account panel. The client
certificate for that username must already exist in the PKI (issued by the
local EasyRSA workflow or by an offline CA and securely installed). Then
issue the database-backed account password:

```bash
sudo install -d -o root -g root -m 0700 /root/.modern-script/openvpn-profiles
sudo -H python3 deployment/manage-openvpn-auth.py issue USERNAME --password-output /root/.modern-script/openvpn-profiles/USERNAME.auth
```

The .auth file contains the username and password on separate lines and is
mode 0600. Keep it private. Activate the subscription in the account panel.
Export a client profile with the account-auth directive:

```bash
sudo -H python3 deployment/manage-openvpn-auth.py export USERNAME --host vpn.example.com --port 1194 --transport udp --server-name modern-openvpn-server --output /root/.modern-script/openvpn-profiles/USERNAME.ovpn
```

The .ovpn profile contains the client certificate, client private key, CA
certificate and tls-crypt key, and prompts for the account username/password.
The separate .auth file can be supplied to a compatible client as its
username/password file. Both files contain sensitive credentials.

To replace a lost or compromised account password, use rotate with a new
private output path. The next reconciliation invalidates existing sessions
for that username:

```bash
sudo -H python3 deployment/manage-openvpn-auth.py rotate USERNAME --password-output /root/.modern-script/openvpn-profiles/USERNAME-new.auth
```

## Enable automatic expiry and session cleanup

Install modern-openvpn-auth-sync.service and its timer in
/etc/systemd/system/, then initialize the snapshot before starting the
account-auth OpenVPN server:

```bash
sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/modern-openvpn-auth-sync.service
sudo systemctl start modern-openvpn-auth-sync.service
sudo systemctl enable --now modern-openvpn-auth-sync.timer
sudo systemctl start openvpn-server@modern-udp.service
```

Repeat for modern-tcp if a TCP listener is configured. The timer refreshes
the active-user snapshot every 30 seconds. The auth helper checks the
subscription expiry timestamp on each new login. The sync service also
uses the OpenVPN management socket to disconnect clients whose accounts
are disabled, expired, deleted or have had their password rotated.

## Acceptance and limitations

On staging, verify a valid certificate plus correct account password works;
wrong passwords, suspended and expired accounts fail; existing sessions are
disconnected after reconciliation; renewal/reactivation restores access;
password rotation disconnects old sessions; and reboot restores the timer
and management sockets. Test TCP and UDP separately.

Certificate revocation uses the protected Easy-RSA PKI manager. After
updating the CRL, the manager restarts only the active Modern-script TCP/UDP
OpenVPN listeners so they reload the CRL. This deliberately disconnects all
sessions on those managed listeners; the revoked certificate is then rejected
on reconnect. Unmanaged OpenVPN instances are never restarted. Subscription
expiry and suspension remain enforced by the database authentication gate
and the 30-second session reconciler.
Do not enable this mode on an existing OpenVPN server until its client
profiles have been reissued with auth-user-pass and the staging acceptance
checks have passed.