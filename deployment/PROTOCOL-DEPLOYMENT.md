# Remaining protocol deployment on Ubuntu and Debian

Use a dedicated test host and maintain an open administrative SSH session.
The WebSocket Xray unit keeps its existing configuration and listeners.

Check available packages and preview the APT transaction before installing
the OpenVPN, WireGuard and Shadowsocks dependencies:

```bash
bash deployment/check-packages.sh
sudo apt-get -s install --no-remove --no-install-recommends \
  openvpn easy-rsa wireguard-tools shadowsocks-libev
sudo apt-get install --no-remove --no-install-recommends \
  openvpn easy-rsa wireguard-tools shadowsocks-libev
```

APT package hooks can start distribution services. Keep provider ingress
closed for new protocols during installation. Check `sudo ss -lntup` after
installation and stop any unused package-default service before binding the
same port. Preserve any unrelated active service.

| Protocol | Service | Default deployment ports |
| --- | --- | --- |
| VLESS and Trojan direct TLS | [modern-xray-tls](XRAY-TLS.md) | TCP 8443, 8444 |
| OpenVPN | [Subscription authentication and expiry](OPENVPN-ACCOUNT-LIFECYCLE.md) | TCP 1194 and UDP 1194 |
| WireGuard | [Managed peer lifecycle](WIREGUARD-ACCOUNT-LIFECYCLE.md) | UDP 51820 |
| Shadowsocks | [Per-account managed services](SHADOWSOCKS-ACCOUNT-LIFECYCLE.md) | TCP and UDP ports 20000–29999 |

Start each service for a controlled test before enabling it at boot. Render
the matching client configuration and verify successful traffic and rejected
credentials or peers, then check recovery after reboot. For a remote test,
open only the needed port and transport for the test client's source address
in both the provider and guest firewalls.

OpenVPN and WireGuard first demonstrate tunnel traffic to the VPN server.
Internet forwarding requires separate routing and firewall configuration.
Xray WebSocket, OpenVPN authentication, WireGuard peers and Shadowsocks services use the shared subscription database. Xray direct-TLS account synchronization and full Internet forwarding still require separate integration and staging acceptance.
