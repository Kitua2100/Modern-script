# VMess deployment — phase 1

FRANCIS TECHNOLOGIES KENYA | FRANCIS | +254717640862

On a dedicated test Ubuntu host, obtain Xray-core from its official release repository and verify the release against trusted published integrity information before installing the binary at /usr/local/bin/xray. The installer deliberately does not execute remote installation scripts.

Run sudo bash deployment/install-vmess.sh to install the remaining dependencies. This can start Nginx through package scripts.

The dedicated systemd unit is a template, not installed automatically. It requires a validated root-owned configuration at /etc/modern-vmess/config.json (mode 0600). Do not enable it until phase 2 is integrated. The unit uses systemd credentials and an unprivileged dynamic user; compatibility must be verified on the target host.

No firewall changes or certificate issuance are performed in phase 1.

The standalone unit requires systemd 247 or later. Before enabling it, run
`sudo bash genz.sh --check-protocol vmess` and resolve conflicts on TCP 10086.
Use the dedicated-account WebSocket bundle for the first live acceptance test.
