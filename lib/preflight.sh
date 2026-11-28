#!/usr/bin/env bash
preflight() {
    detect_platform || return 1
    local tool
    for tool in apt-get systemctl df free awk; do
        command -v "$tool" >/dev/null || { printf 'Missing prerequisite: %s\n' "$tool" >&2; return 1; }
    done
    [[ -d /run/systemd/system ]] || { printf '%s\n' 'A running systemd environment is required.' >&2; return 1; }
    printf '\nMemory:\n'
    free -h
    printf '\nRoot filesystem:\n'
    df -h /
    printf '\nCPU architecture: %s\n' "$(uname -m)"
    printf '\nExisting services (read-only):\n'
    systemctl list-units --type=service --state=running --no-pager || return 1
    printf '\nPreflight complete. No system settings changed.\n'
}
