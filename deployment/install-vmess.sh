#!/usr/bin/env bash
set -euo pipefail
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source "$BASE/lib/platform.sh"
source "$BASE/lib/protocol-check.sh"
require_install_platform
[[ "$EUID" == 0 ]] || { echo "Run as administrator"; exit 1; }
protocol_systemd_version >/dev/null
[[ -x /usr/local/bin/xray ]] || { echo "Install a verified Xray release at /usr/local/bin/xray first."; exit 1; }
/usr/local/bin/xray version
echo "Packages: nginx certbot python3 ca-certificates"
echo "Package installation may start Nginx. Existing configurations are not replaced."
read -r -p 'Type INSTALL to proceed: ' answer
[[ "$answer" == INSTALL ]] || exit 1
apt-get update
apt-get install --no-install-recommends --no-remove nginx certbot python3 ca-certificates
getent group modern-vmess >/dev/null || groupadd --system modern-vmess
if ! id modern-vmess >/dev/null 2>&1; then
    useradd --system --gid modern-vmess --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin modern-vmess
elif ! id -Gn modern-vmess | tr ' ' '\n' | grep -qx modern-vmess; then
    usermod --append --groups modern-vmess modern-vmess
fi
if [[ -L /etc/modern-vmess ]]; then
    echo "Refusing symlinked /etc/modern-vmess" >&2
    exit 1
fi
if [[ -e /etc/modern-vmess && ! -d /etc/modern-vmess ]]; then
    echo "/etc/modern-vmess exists and is not a directory" >&2
    exit 1
fi
install -d -o root -g modern-vmess -m 0750 /etc/modern-vmess
echo "Dependencies and the dedicated VMess service identity are ready."
echo "Install the validated config and unit, then run the synchronization procedure in deployment/VMESS.md."
