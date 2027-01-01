#!/usr/bin/env bash
# Install the ModernScript pre-authentication banner for OpenSSH and Dropbear.
# Uses /etc/kyt.txt for compatibility with the legacy installer.
install_ssh_banner() {
    local root_prefix="${MODERNSCRIPT_ROOT:-}"
    local banner_src="${BASE:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)}/assets/ssh-banner.txt"
    local banner_file="${root_prefix}/etc/kyt.txt"
    local sshd_config="${root_prefix}/etc/ssh/sshd_config"
    local dropbear_config="${root_prefix}/etc/default/dropbear"
    local sshd_bin

    if [[ -z "$root_prefix" && "$EUID" -ne 0 ]]; then
        printf '%s\n' 'Run with sudo to install the SSH banner.' >&2
        return 1
    fi
    [[ -r "$banner_src" ]] || { printf 'Banner source not found: %s\n' "$banner_src" >&2; return 1; }
    [[ -f "$sshd_config" ]] || { printf 'OpenSSH config not found: %s\n' "$sshd_config" >&2; return 1; }

    mkdir -p "$(dirname -- "$banner_file")"
    local tmpdir
    tmpdir="$(mktemp -d)"
    trap 'rm -rf -- "$tmpdir"' RETURN
    cp -a "$sshd_config" "$tmpdir/sshd_config"
    if [[ -e "$banner_file" ]]; then cp -a "$banner_file" "$tmpdir/banner"; fi
    if [[ -e "$dropbear_config" ]]; then cp -a "$dropbear_config" "$tmpdir/dropbear"; fi

    rollback_banner() {
        cp -a "$tmpdir/sshd_config" "$sshd_config"
        if [[ -e "$tmpdir/banner" ]]; then cp -a "$tmpdir/banner" "$banner_file"; else rm -f -- "$banner_file"; fi
        if [[ -e "$tmpdir/dropbear" ]]; then cp -a "$tmpdir/dropbear" "$dropbear_config"; fi
    }

    install -m 0644 "$banner_src" "$banner_file"
    local rewritten
    rewritten="$(mktemp)"
    awk '!/^[[:space:]]*Banner[[:space:]]+/ && !/^[[:space:]]*#[[:space:]]*Banner[[:space:]]+/' "$sshd_config" > "$rewritten"
    printf '\nMatch all\n# ModernScript managed SSH login banner\nBanner /etc/kyt.txt\n' >> "$rewritten"
    cat "$rewritten" > "$sshd_config"
    rm -f "$rewritten"

    if [[ -f "$dropbear_config" ]]; then
        if grep -qE '^[[:space:]]*DROPBEAR_BANNER=' "$dropbear_config"; then
            sed -i 's|^[[:space:]]*DROPBEAR_BANNER=.*|DROPBEAR_BANNER="/etc/kyt.txt"|' "$dropbear_config"
        else
            printf '\n# ModernScript managed login banner\nDROPBEAR_BANNER="/etc/kyt.txt"\n' >> "$dropbear_config"
        fi
    fi

    if [[ -z "$root_prefix" ]]; then
        sshd_bin="$(command -v sshd || true)"
        if [[ -z "$sshd_bin" ]] || ! "$sshd_bin" -t -f "$sshd_config"; then
            rollback_banner
            printf '%s\n' 'OpenSSH configuration validation failed; previous files restored.' >&2
            return 1
        fi
        local effective_banner
        effective_banner="$("$sshd_bin" -T -f "$sshd_config" 2>/dev/null | awk '$1 == "banner" {print $2; exit}')"
        if [[ "$effective_banner" != "/etc/kyt.txt" ]]; then
            rollback_banner
            printf '%s\n' 'The effective OpenSSH banner is overridden by another configuration; previous files restored.' >&2
            return 1
        fi
        if command -v systemctl >/dev/null 2>&1; then
            systemctl reload ssh 2>/dev/null || systemctl reload sshd 2>/dev/null || {
                rollback_banner
                printf '%s\n' 'Could not reload OpenSSH; previous files restored.' >&2
                return 1
            }
            if [[ -f "$dropbear_config" ]] && systemctl is-active --quiet dropbear; then
                systemctl restart dropbear || {
                    rollback_banner
                    systemctl restart dropbear 2>/dev/null || true
                    printf '%s\n' 'Could not restart Dropbear; previous files restored.' >&2
                    return 1
                }
            fi
        else
            service ssh reload || { rollback_banner; return 1; }
        fi
    fi
    chmod 0644 "$banner_file"
    printf 'ModernScript SSH banner installed at %s\n' "$banner_file"
}
