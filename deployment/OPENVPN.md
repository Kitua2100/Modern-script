# OpenVPN service preview

The renderer outputs configuration for the distribution's OpenVPN server
service. Use a dedicated test host with the OpenVPN package already installed.
Read the version from `openvpn --version`.

```bash
python3 deployment/render-openvpn.py --network 10.81.0.0/24 --port 1194 --transport udp --openvpn-version 2.6 > modern-udp.conf
python3 deployment/render-openvpn.py --network 10.82.0.0/24 --port 1194 --transport tcp --openvpn-version 2.6 > modern-tcp.conf
```

For isolated testing pass `--listen 127.0.0.1` and use a dedicated
`--pki-dir` under a protected test directory. To accept remote traffic on a
VPS with public-to-private addressing, pass the local interface address and
put the public IP or DNS name in the client profile. Existing invocations
continue to use OpenVPN's default bind and the existing PKI path.

Choose separate private subnets that do not overlap existing routes. Provision
a dedicated CA, server certificate and key, current CRL and TLS crypt key at
the paths in the output. Keep the server and TLS crypt keys root-owned with
mode 0600. Issue a separate client certificate with the client authentication
purpose and use a server certificate with the server authentication purpose.
Keep the CA signing key off the VPN host.

## Client profiles

Make the client profile on a trusted machine using the issued client
certificate and key. Set `--server-name` to the exact common name in the server
certificate. Use the same port and transport as the generated server profile.

```bash
python3 deployment/render-openvpn-client.py \
  --host vpn.example.com --port 1194 --transport udp \
  --server-name modern-vpn --ca ca.crt --cert client.crt \
  --key client.key --tls-crypt tls-crypt.key --output client-udp.ovpn
```

Repeat with `--transport tcp --output client-tcp.ovpn` for the TCP listener.
The renderer creates a mode-0600 profile and refuses to overwrite an existing
file. Transfer the profile privately to the client because it embeds the client
private key and the TLS crypt key. Import the profile in your OpenVPN client.

## Server acceptance checks

Review the output before installing the files with mode 0600 under
`/etc/openvpn/server/`. On distributions that ship `openvpn-server@.service`,
start the `openvpn-server@modern-udp` and `openvpn-server@modern-tcp`
instances. Keep the public listeners closed until you are ready to test.

For each instance, allow only your client's public address in the test host
and Oracle ingress rules. Connect a client using the matching transport,
CA, client credentials and TLS crypt key. Verify a tunnel address and traffic
to the server's tunnel address. Repeat with a revoked client certificate and
verify rejection using a fresh connection after updating the server's CRL.
Restart both instances and verify that an authorized client can connect again.
The preview does not enable IP forwarding, NAT or routing to other networks.
