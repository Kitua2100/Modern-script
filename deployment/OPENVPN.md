# OpenVPN service preview

The renderer outputs configuration for the distribution's OpenVPN server
service. Use a dedicated test host with the OpenVPN package already installed.
Read the version from `openvpn --version`.

```bash
python3 deployment/render-openvpn.py --network 10.81.0.0/24 --port 1194 --transport udp --openvpn-version 2.6 > modern-udp.conf
python3 deployment/render-openvpn.py --network 10.82.0.0/24 --port 1194 --transport tcp --openvpn-version 2.6 > modern-tcp.conf
```

Choose separate private subnets that do not overlap existing routes. Provision
a dedicated CA, server certificate and key, current CRL and TLS crypt key at
the paths in the output. Keep the server and TLS crypt keys root-owned with
mode 0600. Issue a separate client certificate with the client authentication
purpose. Keep the CA signing key off the VPN host.

Review the output before installing the files with mode 0600 under
`/etc/openvpn/server/`. On distributions that ship `openvpn-server@.service`,
start the `openvpn-server@modern-udp` and `openvpn-server@modern-tcp`
instances. Keep the public listeners closed until you are ready to test.

For each instance, allow only your client's public address in the test host
and Oracle ingress rules. Connect a client using the matching transport,
CA, client credentials and TLS crypt key. Verify a tunnel address and traffic
to the server's tunnel address. Repeat with a revoked client certificate and
verify rejection. The preview does not enable IP forwarding, NAT or routing
to other networks.
