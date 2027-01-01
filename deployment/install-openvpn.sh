#!/usr/bin/env bash
# Install an OpenVPN server backed by a dedicated Easy-RSA PKI.
set -Eeuo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
MODE="${1:---plan}"
[[ "$MODE" == --plan || "$MODE" == --install ]] || { echo "Usage: $0 [--plan|--install]" >&2; exit 2; }
say(){ printf '%s\n' "$*"; }
die(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
check_platform(){
  [[ -r /etc/os-release ]] || die "Cannot identify Linux distribution."
  . /etc/os-release
  case "$ID:$VERSION_ID" in ubuntu:20.04|ubuntu:22.04|ubuntu:24.04|ubuntu:26.04|ubuntu:26.10|debian:12|debian:13) ;; *) die "Unsupported OS: ${ID:-unknown} ${VERSION_ID:-unknown}";; esac
  case "$(uname -m)" in x86_64|aarch64) ;; *) die "Only AMD64 and ARM64 are supported.";; esac
}
validate_settings(){
  [[ "${MODERN_OVPN_HOST:-}" =~ ^([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$|^[0-9a-fA-F:.]+$ ]] || die "Set MODERN_OVPN_HOST to a public DNS hostname or IP address."
  [[ "${MODERN_OVPN_NETWORK:-10.82.0.0/24}" =~ ^[0-9.]+/[0-9]+$ ]] || die "Invalid MODERN_OVPN_NETWORK."
  [[ "${MODERN_OVPN_PORT:-1194}" =~ ^[0-9]+$ ]] || die "Invalid MODERN_OVPN_PORT."
  [[ "${MODERN_OVPN_TRANSPORT:-udp}" == udp || "${MODERN_OVPN_TRANSPORT:-udp}" == tcp ]] || die "MODERN_OVPN_TRANSPORT must be udp or tcp."
}
plan(){
  check_platform
  say "OpenVPN server installation plan"
  say "Platform: $PRETTY_NAME ($(uname -m))"
  say "Install: openvpn and easy-rsa; initialize a dedicated PKI with an encrypted CA key."
  say "Server: one TCP/UDP listener, TLS-crypt, certificate verification, CRL enforcement."
  say "Account tools: existing Easy-RSA client issue/renew/revoke/profile manager."
  say "Network: requires public reachability to the selected listener; firewall and NAT remain unchanged."
  say "Interactive CA passphrase and server certificate confirmation are required."
}
install_openvpn(){
  [[ $EUID -eq 0 ]] || die "Run as root."
  [[ "$ROOT" == /opt/modern-script ]] || die "Run from the verified release extracted at /opt/modern-script."
  validate_settings
  check_platform
  [[ -d /run/systemd/system ]] || die "A running systemd host is required."
  [[ ! -e /etc/openvpn/server/modern-script && ! -L /etc/openvpn/server/modern-script ]] || die "OpenVPN PKI directory already exists; refusing to overwrite it."
  local network="${MODERN_OVPN_NETWORK:-10.82.0.0/24}" port="${MODERN_OVPN_PORT:-1194}" transport="${MODERN_OVPN_TRANSPORT:-udp}" host="$MODERN_OVPN_HOST"
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends --no-remove -y openvpn easy-rsa python3
  export MODERN_OVPN_HOST="$host" MODERN_OVPN_NETWORK="$network" MODERN_OVPN_PORT="$port"
  python3 - <<'PY'
import ipaddress, os, re, subprocess
host = os.environ["MODERN_OVPN_HOST"]
try:
    ipaddress.ip_address(host)
except ValueError:
    if not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\\.)+[A-Za-z]{2,63}", host):
        raise SystemExit("MODERN_OVPN_HOST must be a valid DNS name or IP address.")
network = ipaddress.IPv4Network(os.environ["MODERN_OVPN_NETWORK"], strict=True)
if not network.is_private or not 16 <= network.prefixlen <= 28:
    raise SystemExit("MODERN_OVPN_NETWORK must be a private IPv4 subnet with prefix 16 through 28.")
routes = subprocess.run(["ip", "-4", "route", "show"], check=True, capture_output=True, text=True).stdout
for line in routes.splitlines():
    first = line.split()[0]
    if first == "default":
        continue
    try:
        route = ipaddress.ip_network(first, strict=False)
    except ValueError:
        continue
    if network.overlaps(route):
        raise SystemExit(f"OpenVPN network overlaps an existing route: {route}")
PY
  command -v openvpn >/dev/null || die "OpenVPN package did not install openvpn."
  [[ -x /usr/share/easy-rsa/easyrsa ]] || die "Easy-RSA executable is missing."
  local version
  version="$(openvpn --version | sed -n '1s/^OpenVPN \([0-9][0-9.]*\).*/\1/p')"
  [[ -n "$version" ]] || die "Could not determine OpenVPN version."
  python3 "$ROOT/deployment/render-openvpn.py" --network "$network" --port "$port" --transport "$transport" --openvpn-version "$version" >/dev/null
  if command -v ss >/dev/null; then
    if [[ "$transport" == udp ]]; then ss -H -lun "sport = :$port" | grep -q . && die "UDP port $port is already in use."
    else ss -H -ltn "sport = :$port" | grep -q . && die "TCP port $port is already in use."; fi
  fi

  local pki=/etc/openvpn/server/modern-script
  install -d -o root -g root -m 0700 /etc/openvpn/server
  install -d -o root -g root -m 0700 "$pki"
  export EASYRSA_PKI="$pki"
  say "Creating the OpenVPN CA. You will be prompted to set and confirm its passphrase."
  /usr/share/easy-rsa/easyrsa init-pki
  EASYRSA_REQ_CN=ModernScript-CA /usr/share/easy-rsa/easyrsa build-ca
  say "Creating the server certificate and key."
  EASYRSA_BATCH=1 EASYRSA_REQ_CN=modern-script-server /usr/share/easy-rsa/easyrsa build-server-full modern-script-server nopass
  /usr/share/easy-rsa/easyrsa gen-crl
  openvpn --genkey --secret "$pki/tls-crypt.key"
  install -o root -g root -m 0644 "$pki/issued/modern-script-server.crt" "$pki/server.crt"
  install -o root -g root -m 0600 "$pki/private/modern-script-server.key" "$pki/server.key"
  chmod 0644 "$pki/ca.crt" "$pki/crl.pem"
  chmod 0600 "$pki/tls-crypt.key"

  local candidate unit
  if systemctl cat openvpn-server@.service >/dev/null 2>&1; then
    candidate=/etc/openvpn/server/modern-script.conf
    unit=openvpn-server@modern-script.service
  elif systemctl cat openvpn@.service >/dev/null 2>&1; then
    candidate=/etc/openvpn/modern-script.conf
    unit=openvpn@modern-script.service
  else
    die "The installed OpenVPN package provides no supported systemd instance template."
  fi
  [[ ! -e "$candidate" && ! -L "$candidate" ]] || die "OpenVPN server config already exists: $candidate"
  python3 "$ROOT/deployment/render-openvpn.py" --network "$network" --port "$port" --transport "$transport" --openvpn-version "$version" --pki-dir "$pki" > "$candidate"
  cat >> "$candidate" <<'EOF'
user nobody
group nogroup
persist-key
persist-tun
EOF
  chown root:root "$candidate"
  chmod 0600 "$candidate"
  if [[ "$transport" == udp ]]; then printf '%s\n' "explicit-exit-notify 1" >> "$candidate"; fi
  systemctl daemon-reload
  systemd-analyze verify "$unit"
  systemctl enable --now "$unit"
  systemctl is-active --quiet "$unit" || die "OpenVPN server did not become active."
  say "OpenVPN server installed on $host:$port/$transport."
  say "Manage certificates with deployment/manage-openvpn-clients.py --pki-dir $pki."
  say "Revocation must be followed by a controlled service restart and a fresh rejected-client test."
  say "No firewall rules or NAT settings were changed."
}
if [[ "$MODE" == --plan ]]; then check_platform; . /etc/os-release; PRETTY_NAME="${PRETTY_NAME:-$ID $VERSION_ID}"; plan; else install_openvpn; fi
