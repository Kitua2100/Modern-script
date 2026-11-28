#!/usr/bin/env bash
set -euo pipefail
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$BASE/lib/platform.sh"
source "$BASE/lib/preflight.sh"

dashboard() {
    printf '\n========================================\n'
    printf '       FRANCIS TECHNOLOGIES KENYA\n'
    printf 'Developer WhatsApp: +254717640862\n'
    printf '       Server Management | Pre-alpha\n'
    printf '========================================\n'
    printf 'Hostname: %s\n' "$(hostname)"
    printf 'Kernel: %s\n' "$(uname -r)"
    printf 'CPU cores: %s\n' "$(getconf _NPROCESSORS_ONLN)"
    uptime
    free -h
    df -h /
}
service_status() {
    local unit state
    for unit in ssh dropbear xray nginx haproxy openvpn wg-quick@wg0; do
        state="$(systemctl is-active "$unit.service" 2>/dev/null || true)"
        printf '%-22s %s\n' "$unit" "${state:-unknown}"
    done
}
case "${1:-}" in
    --status) dashboard; service_status; exit ;;
    "") ;;
    *) printf 'Usage: bash menu.sh [--status]\n' >&2; exit 2 ;;
esac
while true; do
    dashboard
    printf '\n1. Service status\n2. Server diagnostics\n3. Premium user management\n0. Exit\n'
    read -r -p 'Select option: ' choice || exit 0
    case "$choice" in
        1) service_status ;;
        2) preflight || printf 'Preflight did not pass.\n' ;;
        3) python3 "$BASE/premium.py" || printf 'Premium panel failed.\n' ;;
        0) exit 0 ;;
        *) printf 'Invalid selection.\n' ;;
    esac
    read -r -p 'Press Enter to continue...' _ || exit 0
done
