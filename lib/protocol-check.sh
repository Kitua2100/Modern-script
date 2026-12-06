#!/usr/bin/env bash
# Read-only checks for the ports and service profiles shipped in this repository.

check_socket() {
    local transport="$1" port="$2" shared="${3:-}" sockets transport_name=tcp
    if [[ "$transport" == u ]]; then
        transport_name=udp
    fi
    local -a options=(-Hln"$transport")
    if [[ "$shared" == nginx ]]; then
        options+=(-p)
    fi
    if ! sockets="$(ss "${options[@]}" "sport = :$port" 2>&1)" ||
        awk 'NF && $1 != "LISTEN" && $1 != "UNCONN" { bad = 1 } END { exit !bad }' <<< "$sockets"; then
        printf 'Could not inspect port %s/%s: %s\n' "$port" "$transport_name" "$sockets" >&2
        return 1
    fi
    if [[ -z "$sockets" ]]; then
        printf 'Port %s/%s: free\n' "$port" "$transport_name"
    elif [[ "$shared" == nginx ]]; then
        if awk 'index($0, "users:((\"nginx\"") == 0 { exit 1 }' <<< "$sockets"; then
            printf 'Port %s/tcp: Nginx listener present. Check virtual hosts before enabling the site.\n' "$port"
        else
            printf 'Port %s/tcp: listener could not be confirmed as Nginx. Check with sudo.\n' "$port" >&2
            return 1
        fi
    else
        printf 'Port %s/%s: occupied\n' "$port" "$transport_name" >&2
        return 1
    fi
}

protocol_systemd_version() {
    local version
    if [[ ! -d /run/systemd/system ]] || ! version="$(systemctl --version)"; then
        printf '%s\n' 'A running systemd instance is required for service deployment.' >&2
        return 1
    fi
    version="${version%%$'\n'*}"
    version="${version#systemd }"
    printf '%s\n' "${version%% *}"
}

require_vmess_systemd() {
    local version="$1"
    if [[ ! "$version" =~ ^[0-9]+$ ]] || (( 10#$version < 247 )); then
        printf '%s\n' 'The standalone VMess unit requires systemd 247 or later.' >&2
        return 1
    fi
}

check_web_certificate() {
    local certificate="$1" key="${1%/*}/privkey.pem" expiry
    if [[ ! -r "$certificate" || ! -r "$key" ]]; then
        printf 'Certificate or key is missing or unreadable under %s. Run the HTTP bootstrap first.\n' "${certificate%/*}" >&2
        return 1
    fi
    if ! command -v openssl >/dev/null; then
        printf '%s\n' 'Install openssl to check certificate expiry.' >&2
        return 1
    fi
    if ! expiry="$(LC_ALL=C openssl x509 -in "$certificate" -noout -enddate)"; then
        printf 'Could not read certificate expiry from %s.\n' "$certificate" >&2
        return 1
    fi
    printf 'Certificate expires: %s\n' "${expiry#notAfter=}"
    if ! openssl x509 -in "$certificate" -noout -checkend 0 >/dev/null; then
        printf '%s\n' 'The certificate has expired or could not be checked.' >&2
        return 1
    fi
}

protocol_check() {
    local protocol="${1:-}" domain="${2:-}" status=0 package candidate socket version path
    local -a packages=() sockets=()
    if (( $# > 2 )) || [[ -n "$domain" && "$protocol" != xray-ws ]]; then
        printf '%s\n' 'Usage: --check-protocol PROTOCOL [DOMAIN]' >&2
        return 2
    fi
    case "$protocol" in
        ssh) packages=(openssh-server); sockets=(t:22) ;;
        xray-ws) packages=(nginx); sockets=(t:80:nginx t:443:nginx t:10089 t:10087 t:10088) ;;
        vmess) packages=(nginx); sockets=(t:10086) ;;
        xray-tls) sockets=(t:8443 t:8444) ;;
        openvpn) packages=(openvpn); sockets=(t:1194 u:1194) ;;
        wireguard) packages=(wireguard-tools); sockets=(u:51820) ;;
        shadowsocks) packages=(shadowsocks-libev); sockets=(t:8388 u:8388) ;;
        *)
            printf '%s\n' 'Choose ssh, xray-ws, vmess, xray-tls, openvpn, wireguard or shadowsocks.' >&2
            return 2 ;;
    esac

    detect_platform || return 1
    if version="$(protocol_systemd_version)"; then
        printf 'systemd: %s\n' "$version"
        if [[ "$protocol" == vmess ]]; then
            require_vmess_systemd "$version" || status=1
        fi
    else
        status=1
    fi

    for package in "${packages[@]}"; do
        if [[ "$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null)" == 'install ok installed' ]]; then
            printf '%s: installed\n' "$package"
        else
            if ! candidate="$(LC_ALL=C apt-cache policy "$package" | awk '/Candidate:/ && !seen {print $2; seen=1}')"; then
                candidate=
            fi
            printf '%s: missing (APT candidate: %s)\n' "$package" "${candidate:-unknown}"
            status=1
        fi
    done

    if [[ "$protocol" == xray-* || "$protocol" == vmess ]]; then
        if [[ ! -x /usr/local/bin/xray ]]; then
            printf '%s\n' 'Missing executable: /usr/local/bin/xray' >&2
            status=1
        fi
    fi
    if [[ "$protocol" == openvpn && ! -c /dev/net/tun ]]; then
        printf '%s\n' 'OpenVPN needs /dev/net/tun.' >&2
        status=1
    fi
    if [[ "$protocol" == wireguard && ! -d /sys/module/wireguard ]]; then
        if command -v modinfo >/dev/null && modinfo wireguard >/dev/null 2>&1; then
            printf '%s\n' 'WireGuard module is available. Interface creation still needs a live test.'
        else
            printf '%s\n' 'WireGuard kernel support could not be confirmed without changing the host.' >&2
            status=1
        fi
    fi
    if ! command -v ss >/dev/null; then
        printf '%s\n' 'Install iproute2 to inspect listening sockets.' >&2
        status=1
    else
        local transport port shared
        for socket in "${sockets[@]}"; do
            IFS=: read -r transport port shared <<< "$socket"
            check_socket "$transport" "$port" "$shared" || status=1
        done
    fi
    if [[ "$protocol" == xray-ws && -n "$domain" ]]; then
        path="$(PYTHONPATH="$BASE" python3 -c '
import sys
from lib.vpn_transport import tls_plan
try:
    print(tls_plan(sys.argv[1])["certificate"])
except ValueError as exc:
    sys.exit(str(exc))
' "$domain")" || return 1
        check_web_certificate "$path" || status=1
    elif [[ "$protocol" == xray-ws ]]; then
        printf '%s\n' 'Supply the domain to check the expected certificate and key paths.'
    fi

    return "$status"
}
