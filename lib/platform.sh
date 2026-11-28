#!/usr/bin/env bash
# Read-only platform detection.
detect_platform() {
    [[ -r /etc/os-release ]] || { printf '%s\n' 'Cannot identify operating system.' >&2; return 1; }
    local ID="" VERSION_ID=""
    . /etc/os-release
    case "$ID:$VERSION_ID" in
        ubuntu:20.04|ubuntu:22.04|ubuntu:24.04|ubuntu:26.04|debian:11|debian:12|debian:13) ;;
        *) printf 'Unsupported or untested OS: %s %s\n' "$ID" "$VERSION_ID" >&2; return 1 ;;
    esac
    case "$(uname -m)" in
        x86_64|aarch64) ;;
        *) printf '%s\n' 'Unsupported architecture.' >&2; return 1 ;;
    esac
    printf 'OS: %s %s\nArchitecture: %s\n' "$ID" "$VERSION_ID" "$(uname -m)"
    if [[ "$ID:$VERSION_ID" == ubuntu:20.04 || "$ID:$VERSION_ID" == debian:11 ]]; then
        printf '%s\n' 'Warning: verify current security maintenance before deployment.'
    fi
}
