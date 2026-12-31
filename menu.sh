#!/usr/bin/env bash
set -euo pipefail
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$BASE/lib/platform.sh"
source "$BASE/lib/preflight.sh"

dashboard() {
    printf '\n========================================\n'
    printf '       FRANCIS TECHNOLOGIES KENYA\n'
    printf 'Developer WhatsApp: https://wa.me/254717640862\n'
    printf '       Server Management | Pre-alpha\n'
    printf '========================================\n'
    printf 'Hostname: %s\n' "$(hostname)"
    printf 'Kernel: %s\n' "$(uname -r)"
    printf 'CPU cores: %s\n' "$(getconf _NPROCESSORS_ONLN)"
    printf 'Server UTC: %s\n' "$(date -u '+%Y-%m-%d %H:%M:%S UTC')"
    uptime
    free -h
    df -h /
}
trusted_root_checkout() {
    local path="$BASE" owner mode
    while [[ "$path" != "/" ]]; do
        read -r owner mode < <(stat -c '%u %a' -- "$path") || return 1
        [[ "$owner" == "0" ]] || return 1
        (( (8#$mode & 022) == 0 )) || return 1
        path="$(dirname -- "$path")"
    done
    ! find "$BASE" -xdev \( ! -user root -o -perm /022 \) -print -quit | grep -q .
}
premium_panel() {
    if ! trusted_root_checkout; then
        printf '%s\n' 'Premium management requires a root-owned, non-writable checkout (for example /opt/modern-script). Refusing to run repository code as root.'
        return 1
    fi
    sudo -H python3 "$BASE/premium.py"
}

service_status() {
    local unit unit_name state
    for unit in ssh dropbear xray modern-xray-ws modern-xray-tls modern-shadowsocks modern-vmess modern-vmess-sync nginx haproxy openvpn wg-quick@wg0 certbot.timer; do
        unit_name="$unit"
        if [[ "$unit" != *.timer ]]; then
            unit_name="$unit.service"
        fi
        state="$(systemctl is-active "$unit_name" 2>/dev/null || true)"
        printf '%-24s %s\n' "$unit" "${state:-unknown}"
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
        3) premium_panel || printf 'Premium panel failed.\n' ;;
        0) exit 0 ;;
        *) printf 'Invalid selection.\n' ;;
    esac
    read -r -p 'Press Enter to continue...' _ || exit 0
done
