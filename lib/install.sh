#!/usr/bin/env bash
# Base dependencies only; no VPN or firewall configuration.
install_plan() {
    printf '%s\n' 'Base dependencies: python3 ca-certificates' 'Package index refresh: apt-get update' 'No VPN services or firewall changes are requested.'
}
install_base() {
    require_install_platform || return 1
    [[ "$EUID" -eq 0 ]] || { printf '%s\n' 'Run with sudo for installation.' >&2; return 1; }
    install_plan
    local answer
    read -r -p 'Type INSTALL to proceed: ' answer || return 1
    [[ "$answer" == INSTALL ]] || { printf '%s\n' 'Cancelled.'; return 1; }
    apt-get update || return 1
    apt-get install --no-install-recommends --no-remove python3 ca-certificates || return 1
    printf '%s\n' 'Base dependencies installed. VPN provisioning is not implemented.'
}
