# VMess deployment — phase 1

FRANCIS TECHNOLOGIES KENYA | FRANCIS | +254717640862

On a dedicated Ubuntu or Debian test host, obtain Xray-core from its official
release repository and verify the release against trusted published integrity
information before installing the binary at /usr/local/bin/xray. The installer
deliberately does not execute remote installation scripts.

Run `sudo bash deployment/install-vmess.sh` to install the remaining
dependencies and prepare the dedicated `modern-vmess` service account.
Package installation can start Nginx.

The VMess unit uses a static, unprivileged service identity and works without
systemd's newer `LoadCredential` feature. This keeps the service compatible
with the systemd 245 series shipped by Ubuntu 20.04. The configuration
directory must be root-owned, group `modern-vmess`, mode 0750. The generated
configuration must be root-owned, group `modern-vmess`, mode 0640. The
service account can read the configuration but cannot modify it.

Install the unit at `/etc/systemd/system/modern-vmess.service`, run
`sudo systemd-analyze verify /etc/systemd/system/modern-vmess.service`,
then `sudo systemctl daemon-reload`. Do not start the service until a
validated configuration has been generated and synchronized. The sync script
creates a root-only previous configuration backup and safely installs the
service-readable active configuration.

No firewall changes or certificate issuance are performed in phase 1.
Before enabling it, run `sudo bash genz.sh --check-protocol vmess` and
resolve conflicts on TCP 10086. Use the dedicated-account WebSocket bundle
for first live acceptance.
