#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
bash -n "$ROOT/scripts/install.sh"
output="$(bash "$ROOT/scripts/install.sh" --plan)"
grep -q 'Protocol adapter: SSH password accounts' <<<"$output"
grep -q 'Firewall: unchanged' <<<"$output"
grep -q 'OpenVPN lifecycle' <<<"$output"
if bash "$ROOT/scripts/install.sh" --unknown >/dev/null 2>&1; then
  echo "Unknown installer option was accepted" >&2
  exit 1
fi
echo "Installer plan checks passed."
