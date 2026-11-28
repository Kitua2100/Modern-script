#!/usr/bin/env bash
set -euo pipefail
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source "$BASE/lib/platform.sh"
detect_platform
echo "Runtime versions:"
python3 --version
systemctl --version | sed -n '1p'
echo "Package candidates (local APT metadata; no installation):"
for package in openssh-server dropbear nginx haproxy certbot openvpn easy-rsa wireguard-tools shadowsocks-libev; do
    candidate="$(LC_ALL=C apt-cache policy "$package" | awk '/Candidate:/ {print $2; exit}')"
    printf '%-24s %s\n' "$package" "${candidate:-unknown}"
done
echo "Systemd credential support requires systemd 247 or later."
echo "Package availability does not establish runtime compatibility."
