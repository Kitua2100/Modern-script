#!/usr/bin/env bash
set -euo pipefail
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source "$BASE/lib/platform.sh"
source "$BASE/lib/protocol-check.sh"
require_install_platform
[[ "$EUID" == 0 ]] || { echo "Run as administrator"; exit 1; }
version="$(protocol_systemd_version)"
require_vmess_systemd "$version"
[[ -x /usr/local/bin/xray ]] || { echo "Install a verified Xray release at /usr/local/bin/xray first."; exit 1; }
/usr/local/bin/xray version
echo "Packages: nginx certbot python3 ca-certificates"
echo "Package installation may start Nginx. Existing configurations are not replaced."
read -r -p 'Type INSTALL to proceed: ' answer
[[ "$answer" == INSTALL ]] || exit 1
apt-get update
apt-get install --no-install-recommends --no-remove nginx certbot python3 ca-certificates
echo "Dependencies installed. Configure and validate VMess before enabling its service."
