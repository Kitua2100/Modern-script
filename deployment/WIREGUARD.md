# WireGuard service preview

Use a dedicated Ubuntu or Debian test host with `wireguard-tools` installed.
On each device, generate its own key pair with `umask 077`, `wg genkey`
and `wg pubkey`. Exchange only public keys.

Choose unused private addresses in the same subnet. Run the server command
on the server and the client command on a trusted client machine. Replace
the example DNS name with the public address or DNS name of the test server.

```bash
python3 deployment/render-wireguard.py server \
  --server-address 10.83.0.1/24 --client-address 10.83.0.2/24 \
  --private-key server.key --peer-public-key client.pub --output modern-wg.conf

python3 deployment/render-wireguard.py client \
  --server-address 10.83.0.1/24 --client-address 10.83.0.2/24 \
  --endpoint vpn.example.com --private-key client.key \
  --peer-public-key server.pub --output modern-client.conf
```

The renderer creates new mode-0600 files. Each profile embeds the local private
key and routes only the other peer's tunnel address. The optional `--port`
must match on both sides and defaults to UDP 51820.

Review the server profile, install it under `/etc/wireguard/` with mode 0600,
and start `wg-quick@modern-wg`. Allow the chosen UDP port for the test client
in the VM firewall and Oracle ingress rules. Import the client profile, send
traffic to `10.83.0.1`, and verify a recent handshake and increasing transfer
counters with `sudo wg show modern-wg`. Restart the instance and repeat.
Remove the client peer on the test server and verify that a fresh client
connection no longer works. Tear down the test by stopping the instance and
removing its test ingress rule.

For managed account provisioning, profile export, expiry, suspension and peer
reconciliation, see [Managed WireGuard peer lifecycle](WIREGUARD-ACCOUNT-LIFECYCLE.md).

This preview covers peer-to-peer tunnel traffic. Internet forwarding, NAT,
per-peer traffic quotas and multi-device limits still require separate integration.
