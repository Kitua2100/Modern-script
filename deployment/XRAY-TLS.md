# Direct VLESS and Trojan TLS preview

Use a dedicated test server with a current, verified Xray-core release.
Prepare a TLS certificate and key for the DNS hostname clients will use.
Give only the dedicated service identity access to the private key and the
generated config. Keep client credentials in a private JSON file:

```json
{
  "vless": {"test_user": "REPLACE_WITH_UUID"},
  "trojan": {"test_user": "REPLACE_WITH_RANDOM_PASSWORD"}
}
```

Generate separate credentials with `xray uuid` and `openssl rand -hex 32`.
The renderer defaults to loopback. For an Oracle test host with public-to-private
IP mapping, pass the VM's actual private interface address as `--listen`.
Review the ports and allow only the test client to reach them.

```bash
python3 deployment/render-xray-tls.py --clients clients.json \
  --certificate /etc/modern-xray-tls/fullchain.pem --private-key /etc/modern-xray-tls/privkey.pem \
  --output direct-tls.json --validate
```

The optional validation uses `/usr/local/bin/xray`. The renderer will only
create a new mode-0600 config file. For the bundled unit, create a dedicated system account and group named
`modern-xray-tls`. Install the candidate as `/etc/modern-xray-tls/config.json`,
owned by root with group `modern-xray-tls` and mode 0640. Use a root-owned
parent directory with that group and mode 0750. Install the certificate and
key at the rendered paths with the same ownership and permissions. Keep
the WebSocket service on its existing unit, ports and configuration.

Install `modern-xray-tls.service` into `/etc/systemd/system/`, validate with
`sudo systemd-analyze verify /etc/systemd/system/modern-xray-tls.service`,
run `sudo systemctl daemon-reload`, and start the service. The pre-start
check validates the configuration using the service identity. If you copy
certificates from an ACME client, update the dedicated copies and restart
this service after each renewal.

Configure clients for RAW (TCP) with TLS and certificate verification enabled.
Use the certificate's DNS hostname for the server address and TLS server name.
Use port 8443 for VLESS with its UUID and port 8444 for Trojan with its password.
Leave the VLESS flow unset. For each protocol, verify a successful authenticated
request, then repeat with a wrong credential and confirm rejection. Restart the
test process and verify both protocols reconnect. Close the temporary ingress
rules when testing is complete.
