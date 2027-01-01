#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
bash -n "$ROOT/scripts/install.sh"
bash -n "$ROOT/scripts/bootstrap.sh"
bash -n "$ROOT/deployment/install-xray.sh"
bash -n "$ROOT/deployment/install-openvpn.sh"
output="$(bash "$ROOT/scripts/install.sh" --plan)"
grep -q 'Available service adapters: SSH, WireGuard, Shadowsocks, Xray WebSocket, OpenVPN' <<<"$output"
grep -q 'Firewall: unchanged' <<<"$output"
grep -q 'Xray: pinned official release, SHA2-256 verification' <<<"$output"
bash "$ROOT/deployment/install-xray.sh" --plan | grep -q "pinned official XTLS/Xray-core archive"
bash "$ROOT/deployment/install-openvpn.sh" --plan | grep -q "dedicated PKI with an encrypted CA key"
if bash "$ROOT/scripts/install.sh" --unknown >/dev/null 2>&1; then
  echo "Unknown installer option was accepted" >&2
  exit 1
fi
echo "Installer plan checks passed."
