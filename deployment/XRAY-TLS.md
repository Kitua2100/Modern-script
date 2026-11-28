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
  --certificate /absolute/path/fullchain.pem --private-key /absolute/path/privkey.pem \
  --output direct-tls.json --validate
```

The optional validation uses `/usr/local/bin/xray`. The renderer will only
create a new mode-0600 config file. Run Xray with that file under the dedicated
identity on the test host. Avoid editing the VMess service or using its config
directory for this test.

Configure clients for RAW (TCP) with TLS and certificate verification enabled.
Use the certificate's DNS hostname for the server address and TLS server name.
Use port 8443 for VLESS with its UUID and port 8444 for Trojan with its password.
Leave the VLESS flow unset. For each protocol, verify a successful authenticated
request, then repeat with a wrong credential and confirm rejection. Restart the
test process and verify both protocols reconnect. Close the temporary ingress
rules when testing is complete.
