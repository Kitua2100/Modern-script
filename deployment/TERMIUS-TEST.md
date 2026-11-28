# First VPS session from Termius

Use a dedicated test VPS and the administrative SSH account configured for
that VM. Connect with the public IP or DNS name and your existing SSH key.
The test starts with inspection and makes no changes to listeners, firewall
rules or users. Keep a second administrative connection available before
starting protocol services.

From a private checkout of the repository, start here:

```bash
git status --short
git pull --ff-only
bash genz.sh --check
bash deployment/check-packages.sh
ip -brief address
sudo ss -lntup
python3 -m unittest discover -s tests
```

For a fresh test VPS, install Git using its normal APT sources and clone
the private repository with your authorized GitHub account. On the test
machine, Python 3 can be installed through `sudo bash genz.sh --install-base`.

Record the reported OS, CPU architecture, available package candidates and
ports already in use. Keep SSH keys, tokens, VPN profiles and raw credentials
private when sharing test output.

Then work through the [protocol acceptance checklist](ORACLE-TEST.md).
Start with [OpenVPN TCP and UDP](OPENVPN.md) and [WireGuard](WIREGUARD.md)
before opening the separate proxy test listeners. Configure the provider
firewall and the VPS firewall for the selected client and test port only
when a live test is ready.
