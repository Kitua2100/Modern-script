#!/usr/bin/env bash
# Read-only platform detection.
detect_platform() {
    [[ -r /etc/os-release ]] || { printf '%s\n' 'Cannot identify operating system.' >&2; return 1; }
    local ID="" VERSION_ID=""
    . /etc/os-release
    case "$ID:$VERSION_ID" in
        ubuntu:20.04|ubuntu:22.04|ubuntu:24.04|ubuntu:26.04|ubuntu:26.10|debian:11|debian:12|debian:13) ;;
        *) printf 'Unsupported or untested OS: %s %s\n' "$ID" "$VERSION_ID" >&2; return 1 ;;
    esac
    case "$(uname -m)" in
        x86_64|aarch64) ;;
        *) printf '%s\n' 'Unsupported architecture.' >&2; return 1 ;;
    esac
    printf 'OS: %s %s\nArchitecture: %s\n' "$ID" "$VERSION_ID" "$(uname -m)"
    if [[ "$ID:$VERSION_ID" == ubuntu:20.04 ]]; then
        printf '%s\n' 'Warning: Ubuntu 20.04 standard maintenance ended in May 2025. Verify applicable Ubuntu Pro / ESM coverage before deployment.'
    elif [[ "$ID:$VERSION_ID" == debian:11 ]]; then
        printf '%s\n' 'Warning: Debian 11 is diagnostics-only. Debian LTS ended on 31 August 2026.'
    fi
}

require_install_platform() {
    detect_platform || return 1
    local ID="" VERSION_ID=""
    . /etc/os-release
    if [[ "$ID:$VERSION_ID" == debian:11 ]]; then
        printf '%s\n' 'Installation is blocked on Debian 11. Use Debian 12 or 13.' >&2
        return 1
    fi
}
