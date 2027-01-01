#!/usr/bin/env bash
# Real, fail-closed SSH service installer. Run from the verified release at /opt/modern-script.
set -Eeuo pipefail
umask 077

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
MODE="${1:---plan}"
case "$MODE" in --plan|--install-ssh|--install-wireguard|--install-shadowsocks|--install-xray|--install-openvpn) ;; *) echo "Usage: $0 [--plan|--install-ssh|--install-wireguard|--install-shadowsocks|--install-xray|--install-openvpn]" >&2; exit 2;; esac

say() { printf '%s
' "$*"; }
die() { printf 'ERROR: %s
' "$*" >&2; exit 1; }

detect_os() {
  [[ -r /etc/os-release ]] || die "Cannot identify this Linux distribution."
  . /etc/os-release
  case "$ID:$VERSION_ID" in
    ubuntu:20.04|ubuntu:22.04|ubuntu:24.04|ubuntu:26.04|ubuntu:26.10|debian:12|debian:13) ;;
    debian:11) die "Debian 11 is diagnostics-only; use Debian 12 or 13." ;;
    *) die "Unsupported OS: ${ID:-unknown} ${VERSION_ID:-unknown}." ;;
  esac
  case "$(uname -m)" in x86_64|aarch64) ;; *) die "Only AMD64 and ARM64 are supported.";; esac
}

root_owned_release() {
  [[ "$ROOT" == "/opt/modern-script" ]] || die "Install the verified release at /opt/modern-script before running this installer."
  local p="$ROOT"
  while [[ "$p" != "/" ]]; do
    [[ -d "$p" && ! -L "$p" ]] || die "Unsafe release directory: $p"
    [[ "$(stat -c '%u:%a' "$p")" == "0:"* ]] || die "Release directory must be root-owned: $p"
    local mode
    mode="$(stat -c '%a' "$p")"
    (( (8#$mode & 0022) == 0 )) || die "Release directory is group/world writable: $p"
    p="$(dirname "$p")"
  done
  [[ -f "$ROOT/deployment/manage-ssh.py" && -f "$ROOT/lib/ssh_passwords.py" &&
     -f "$ROOT/deployment/sync-wireguard.py" && -f "$ROOT/deployment/sync-shadowsocks.py" &&
     -f "$ROOT/deployment/install-xray.sh" && -f "$ROOT/deployment/install-openvpn.sh" ]] ||
    die "Required protocol modules are missing from this release."
  local unsafe
  unsafe="$(find "$ROOT" -xdev \( -type l -o ! -user root -o -perm /022 \) -print -quit)"
  [[ -z "$unsafe" ]] || die "Release contains an untrusted or writable entry: $unsafe"
}

plan() {
  detect_os
  say "ModernScript service installation plan"
  say "Platform: $PRETTY_NAME ($(uname -m))"
  say "Available service adapters: SSH, WireGuard, Shadowsocks, Xray WebSocket, OpenVPN"
  say "SSH packages: openssh-server, python3"
  say "WireGuard packages: wireguard-tools, python3"
  say "Shadowsocks packages: shadowsocks-libev, python3"
  say "Managed SSH group: msvpn_clients (created only if absent)"
  say "OpenSSH policy: additive Match Group drop-in; no global SSH policy changes"
  say "Account database: /root/.modern-script/accounts.db (schema initialized without replacing existing records)"
  say "Expiry: install and enable the selected protocol reconciler timer(s)"
  say "Firewall: unchanged; no ports opened"
  say "Xray: pinned official release, SHA2-256 verification, Nginx TLS/ACME, service and account reconciler."
  say "OpenVPN: Easy-RSA PKI, server listener, TLS-crypt and certificate administration; panel lifecycle integration remains a release gate."
  say "Production safety: existing SSH configuration is not overwritten; the additive drop-in is tested before reload."
}


initialize_subscription_db() {
  install -d -o root -g root -m 0700 /root/.modern-script
  (cd "$ROOT" && python3 - <<'PY'
import sqlite3
from contextlib import closing
from pathlib import Path
from lib.database import initialize_all
from lib.database_path import prepare_database, validate_database_file
path = prepare_database()
with closing(sqlite3.connect(path)) as db:
    initialize_all(db)
    db.commit()
validate_database_file(path)
Path(path).chmod(0o600)
PY
  )
}

ensure_service_identity() {
  local account="$1" group="$2"
  getent group "$group" >/dev/null || groupadd --system "$group"
  local group_members
  group_members="$(getent group "$group" | awk -F: '{print $4}')"
  [[ -z "$group_members" ]] || die "Service group $group has explicit members; refusing to share service credentials."
  if ! getent passwd "$account" >/dev/null; then
    useradd --system --gid "$group" --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$account"
  fi
  local actual_group shell home uid groups
  actual_group="$(id -gn "$account")"
  uid="$(id -u "$account")"
  groups="$(id -Gn "$account")"
  IFS=: read -r _ _ _ _ _ home shell < <(getent passwd "$account")
  [[ "$uid" -ge 100 && "$actual_group" == "$group" && "$groups" == "$group" && "$home" == "/nonexistent" && "$shell" == "/usr/sbin/nologin" ]] ||
    die "Existing service identity $account does not match the required locked system identity."
}

ensure_secure_root_directory() {
  local path="$1"
  if [[ -e "$path" || -L "$path" ]]; then
    [[ -d "$path" && ! -L "$path" ]] || die "Unsafe system directory: $path"
    local owner mode
    owner="$(stat -c '%u' "$path")"
    mode="$(stat -c '%a' "$path")"
    [[ "$owner" == "0" ]] && (( (8#$mode & 0022) == 0 )) || die "System directory must be root-owned and not group/world writable: $path"
  else
    install -d -o root -g root -m 0755 "$path"
  fi
}

ensure_directory() {
  local path="$1" owner="$2" group="$3" mode="$4"
  if [[ -e "$path" || -L "$path" ]]; then
    [[ -d "$path" && ! -L "$path" ]] || die "Unsafe non-directory path: $path"
    local actual
    actual="$(stat -c '%U:%G:%a' "$path")"
    [[ "$actual" == "$owner:$group:$mode" ]] || die "Existing directory has unexpected ownership/mode: $path ($actual)"
  else
    install -d -o "$owner" -g "$group" -m "$mode" "$path"
  fi
}

install_unit() {
  local source="$1" name="$2" target="/etc/systemd/system/$2"
  if [[ -e "$target" || -L "$target" ]]; then
    [[ -f "$target" && ! -L "$target" ]] || die "Unsafe existing systemd unit: $target"
    cmp -s "$source" "$target" || die "Existing systemd unit differs; refusing to overwrite: $target"
  else
    install -o root -g root -m 0644 "$source" "$target"
  fi
}

install_ssh() {
  [[ $EUID -eq 0 ]] || die "Run with sudo."
  root_owned_release
  detect_os
  [[ -d /run/systemd/system ]] || die "A running systemd host is required."
  command -v apt-get >/dev/null || die "APT is required."

  say "Refreshing APT metadata and installing SSH/Python prerequisites..."
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends --no-remove -y openssh-server python3

  command -v sshd >/dev/null || die "openssh-server did not provide sshd."
  [[ -d /etc/ssh/sshd_config.d ]] || die "OpenSSH drop-in directory is missing; refusing to edit the main sshd_config."
  grep -Eq '^[[:space:]]*Include[[:space:]]+/etc/ssh/sshd_config\.d/\*\.conf([[:space:]]|$)' /etc/ssh/sshd_config || die "Main sshd_config does not include the standard drop-in directory; manual review required."
  getent group msvpn_clients >/dev/null || groupadd --system msvpn_clients
  local group_members group_gid unsafe_members
  group_members="$(getent group msvpn_clients | awk -F: '{print $4}')"
  [[ -z "$group_members" ]] || die "msvpn_clients has explicit supplementary members; review group membership before installation."
  group_gid="$(getent group msvpn_clients | awk -F: '{print $3}')"
  unsafe_members="$(awk -F: -v gid="$group_gid" '$4 == gid && $1 !~ /^msvpn_[a-z][a-z0-9_-]{0,23}$/ {print $1}' /etc/passwd)"
  [[ -z "$unsafe_members" ]] || die "msvpn_clients is the primary group of unrelated users: $unsafe_members"

  ensure_directory /etc/modern-script root root 0755
  local dropin=/etc/ssh/sshd_config.d/90-modern-script.conf
  local candidate
  candidate="$(mktemp /etc/ssh/sshd_config.d/.modern-script.XXXXXX)"
  trap '[[ -z "$candidate" ]] || rm -f "$candidate"' EXIT
  local created_dropin=0
  cat > "$candidate" <<'EOF'
# Managed by ModernScript. Only members of msvpn_clients receive this policy.
Match Group msvpn_clients
    AuthenticationMethods password
    PasswordAuthentication yes
    KbdInteractiveAuthentication no
    PubkeyAuthentication no
    PermitEmptyPasswords no
    AllowTcpForwarding local
    AllowStreamLocalForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTunnel no
    GatewayPorts no
    PermitTTY no
    MaxSessions 0
Match all
EOF
  chmod 0644 "$candidate"
  if [[ -e "$dropin" ]]; then
    if cmp -s "$candidate" "$dropin"; then
      rm -f "$candidate"
    else
      die "$dropin already exists with different content; refusing to overwrite administrator configuration."
    fi
  else
    mv "$candidate" "$dropin"
    candidate=""
    created_dropin=1
  fi
  trap - EXIT

  if ! sshd -t; then
    (( created_dropin == 0 )) || rm -f "$dropin"
    die "OpenSSH rejected the ModernScript drop-in; it has been removed."
  fi
  local probe_created=0
  if ! getent passwd msvpn_installer_probe >/dev/null; then
    useradd --system --no-create-home --home-dir /nonexistent --gid msvpn_clients --shell /usr/sbin/nologin --password '!' msvpn_installer_probe
    probe_created=1
  else
    die "Reserved SSH policy probe account already exists; refusing to inspect an ambiguous identity."
  fi
  local effective
  if ! effective="$(sshd -T -C user=msvpn_installer_probe,host=localhost,addr=127.0.0.1)"; then
    (( probe_created == 0 )) || userdel msvpn_installer_probe
    (( created_dropin == 0 )) || rm -f "$dropin"
    die "Could not evaluate effective SSH policy for the managed group."
  fi
  (( probe_created == 0 )) || userdel msvpn_installer_probe
  if ! grep -qx 'authenticationmethods password' <<<"$effective" ||
     ! grep -qx 'passwordauthentication yes' <<<"$effective" ||
     ! grep -qx 'permittty no' <<<"$effective" ||
     ! grep -qx 'allowtcpforwarding local' <<<"$effective"; then
    (( created_dropin == 0 )) || rm -f "$dropin"
    die "Effective managed SSH policy did not match the required restrictions."
  fi

  install -d -o root -g root -m 0700 /root/.modern-script
  (cd "$ROOT" && python3 - <<'PY'
import sqlite3
from contextlib import closing
from pathlib import Path
from lib.database import initialize_all
from lib.database_path import prepare_database, validate_database_file
path = prepare_database()
with closing(sqlite3.connect(path)) as db:
    initialize_all(db)
    db.commit()
validate_database_file(path)
Path(path).chmod(0o600)
PY
  )

  install -o root -g root -m 0644 "$ROOT/deployment/modern-ssh-reconcile.service" /etc/systemd/system/modern-ssh-reconcile.service
  install -o root -g root -m 0644 "$ROOT/deployment/modern-ssh-reconcile.timer" /etc/systemd/system/modern-ssh-reconcile.timer
  systemd-analyze verify /etc/systemd/system/modern-ssh-reconcile.service /etc/systemd/system/modern-ssh-reconcile.timer
  systemctl daemon-reload
  systemctl start modern-ssh-reconcile.service
  systemctl enable --now modern-ssh-reconcile.timer

  local ssh_unit=""
  if systemctl is-active --quiet ssh.service; then ssh_unit=ssh.service
  elif systemctl is-active --quiet sshd.service; then ssh_unit=sshd.service
  fi
  if [[ -n "$ssh_unit" ]]; then
    systemctl reload "$ssh_unit"
  else
    say "OpenSSH is installed but no active daemon was found; it was not started automatically."
  fi
  sshd -t
  systemctl is-active --quiet modern-ssh-reconcile.timer || die "SSH expiry timer failed to activate."
  say "SSH adapter installed."
  say "Managed login accounts are created through: sudo -H python3 /opt/modern-script/premium.py"
  say "The installer did not open firewall ports or alter the global SSH authentication policy."
  say "Validate a new managed login in a separate session before closing your current administrator session."
}


install_wireguard() {
  [[ $EUID -eq 0 ]] || die "Run with sudo."
  root_owned_release
  detect_os
  [[ -d /run/systemd/system ]] || die "A running systemd host is required."
  say "Installing WireGuard tools..."
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends --no-remove -y wireguard-tools python3
  command -v wg >/dev/null || die "wireguard-tools did not provide wg."
  command -v wg-quick >/dev/null || die "wireguard-tools did not provide wg-quick."
  ensure_secure_root_directory /etc/wireguard
  ensure_directory /etc/modern-wireguard root root 0700
  ensure_directory /etc/modern-wireguard/clients root root 0700

  local address="${MODERN_WG_ADDRESS:-10.83.0.1/24}"
  local port="${MODERN_WG_PORT:-51820}"
  local endpoint="${MODERN_WG_ENDPOINT:-}"
  local dns="${MODERN_WG_DNS:-1.1.1.1}"
  [[ -n "$endpoint" ]] || die "Set MODERN_WG_ENDPOINT to the public DNS name or IP address clients will use."
  export MODERN_WG_ADDRESS="$address" MODERN_WG_PORT="$port" MODERN_WG_ENDPOINT="$endpoint" MODERN_WG_DNS="$dns"
  python3 - <<'PY'
import ipaddress, os, re
from ipaddress import IPv4Interface
iface = IPv4Interface(os.environ["MODERN_WG_ADDRESS"])
if not iface.network.is_private or iface.network.prefixlen > 28:
    raise SystemExit("MODERN_WG_ADDRESS must use a private IPv4 subnet with prefix 16 through 28.")
port = int(os.environ["MODERN_WG_PORT"])
if not 1024 <= port <= 65535:
    raise SystemExit("MODERN_WG_PORT must be between 1024 and 65535.")
endpoint = os.environ["MODERN_WG_ENDPOINT"]
try:
    ipaddress.ip_address(endpoint)
except ValueError:
    if not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}", endpoint):
        raise SystemExit("MODERN_WG_ENDPOINT must be a DNS hostname or IP address.")
dns = ipaddress.ip_address(os.environ["MODERN_WG_DNS"])
if dns.is_unspecified or dns.is_multicast or dns.is_link_local:
    raise SystemExit("MODERN_WG_DNS must be a unicast IP address.")
import subprocess
routes = subprocess.run(["ip", "-4", "route", "show"], check=True, capture_output=True, text=True).stdout
for line in routes.splitlines():
    first = line.split()[0]
    if first == "default":
        continue
    try:
        existing = ipaddress.ip_network(first, strict=False)
    except ValueError:
        continue
    if iface.network.overlaps(existing):
        raise SystemExit(f"MODERN_WG_ADDRESS overlaps an existing route: {existing}")
PY

  local base=/etc/wireguard/modern-wg.base.conf config=/etc/wireguard/modern-wg.conf endpoint_file=/etc/wireguard/modern-wg.endpoint
  if [[ ! -e "$base" && ! -e "$config" && ! -e "$endpoint_file" ]]; then
    if wg show interfaces | grep -qx modern-wg; then
      die "An untracked modern-wg interface is already active; refusing to adopt it."
    fi
    if command -v ss >/dev/null && [[ -n "$(ss -H -lun "sport = :$port")" ]]; then
      die "UDP port $port is already in use."
    fi
    local private
    private="$(wg genkey)"
    install -o root -g root -m 0600 /dev/null "$base"
    printf '[Interface]
Address = %s
PrivateKey = %s
ListenPort = %s
' "$address" "$private" "$port" > "$base"
    install -o root -g root -m 0600 /dev/null "$endpoint_file"
    printf 'ENDPOINT=%s
DNS=%s
' "$endpoint" "$dns" > "$endpoint_file"
    install -o root -g root -m 0600 "$base" "$config"
  else
    for path in "$base" "$config" "$endpoint_file"; do
      [[ -f "$path" && ! -L "$path" ]] || die "Partial or unsafe existing WireGuard setup; review $path before retrying."
      [[ "$(stat -c '%u:%a' "$path")" == "0:600" ]] || die "WireGuard file must be root-owned mode 0600: $path"
    done
    (cd "$ROOT" && python3 - "$address" "$port" "$endpoint" "$dns" <<'PY'
import ipaddress, sys
from deployment.manage_wireguard import read_settings
_, interface, _, actual_port, actual_endpoint, actual_dns = read_settings()
endpoint = sys.argv[3]
try:
    ip = ipaddress.ip_address(endpoint)
    expected_endpoint = f"[{ip}]" if ip.version == 6 else str(ip)
except ValueError:
    expected_endpoint = endpoint
if str(interface) != sys.argv[1] or actual_port != int(sys.argv[2]) or actual_endpoint != expected_endpoint or actual_dns != sys.argv[4]:
    raise SystemExit("Existing WireGuard settings differ from requested installer values.")
PY
    ) || die "Existing WireGuard configuration does not match the requested settings."
  fi
  wg-quick strip modern-wg >/dev/null || die "WireGuard server configuration failed validation."
  initialize_subscription_db
  install_unit "$ROOT/deployment/modern-wireguard-sync.service" modern-wireguard-sync.service
  install_unit "$ROOT/deployment/modern-wireguard-sync.timer" modern-wireguard-sync.timer
  systemd-analyze verify /etc/systemd/system/modern-wireguard-sync.service /etc/systemd/system/modern-wireguard-sync.timer
  systemctl daemon-reload
  systemctl enable wg-quick@modern-wg.service
  systemctl start modern-wireguard-sync.service
  systemctl enable --now modern-wireguard-sync.timer
  systemctl is-active --quiet wg-quick@modern-wg.service || die "WireGuard interface did not become active."
  say "WireGuard server interface and account reconciler are installed."
  say "Endpoint: $endpoint:$port; address: $address. Firewall and NAT remain unchanged."
  say "Create a WireGuard subscription, issue it with deployment/manage-wireguard.py, then verify a real client handshake."
}

install_shadowsocks() {
  [[ $EUID -eq 0 ]] || die "Run with sudo."
  root_owned_release
  detect_os
  [[ -d /run/systemd/system ]] || die "A running systemd host is required."
  local listen="${MODERN_SS_LISTEN_ADDRESS:-}" endpoint="${MODERN_SS_ENDPOINT_HOST:-}"
  [[ -n "$listen" && -n "$endpoint" ]] || die "Set MODERN_SS_LISTEN_ADDRESS to a local unicast interface IP and MODERN_SS_ENDPOINT_HOST to the client-facing hostname/IP."
  export MODERN_SS_LISTEN_ADDRESS="$listen" MODERN_SS_ENDPOINT_HOST="$endpoint"
  python3 - <<'PY'
import ipaddress, os, re
address = ipaddress.ip_address(os.environ["MODERN_SS_LISTEN_ADDRESS"])
if address.is_unspecified or address.is_multicast or address.is_link_local:
    raise SystemExit("MODERN_SS_LISTEN_ADDRESS must be a specific unicast interface address.")
import subprocess
assigned = subprocess.run(["ip", "-o", "address", "show"], check=True, capture_output=True, text=True).stdout
if not any(line.split()[3].split("/")[0] == str(address) for line in assigned.splitlines() if len(line.split()) > 3):
    raise SystemExit("MODERN_SS_LISTEN_ADDRESS is not assigned to a local interface.")
host = os.environ["MODERN_SS_ENDPOINT_HOST"]
try:
    ipaddress.ip_address(host)
except ValueError:
    if not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}", host):
        raise SystemExit("MODERN_SS_ENDPOINT_HOST must be a DNS hostname or IP address.")
PY
  say "Installing Shadowsocks-libev..."
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends --no-remove -y shadowsocks-libev python3
  command -v ss-server >/dev/null || die "shadowsocks-libev did not provide ss-server."
  ensure_service_identity modern-shadowsocks modern-shadowsocks
  ensure_directory /etc/modern-shadowsocks root modern-shadowsocks 0750
  ensure_directory /etc/modern-shadowsocks/clients root modern-shadowsocks 0750
  local settings=/etc/modern-shadowsocks/server.env
  if [[ ! -e "$settings" ]]; then
    install -o root -g root -m 0600 /dev/null "$settings"
    printf 'LISTEN_ADDRESS=%s
ENDPOINT_HOST=%s
' "$listen" "$endpoint" > "$settings"
  else
    [[ -f "$settings" && ! -L "$settings" && "$(stat -c '%u:%a' "$settings")" == "0:600" ]] || die "Existing Shadowsocks server.env is unsafe."
    python3 - "$settings" "$listen" "$endpoint" <<'PY'
import sys
from pathlib import Path
values = {}
for line in Path(sys.argv[1]).read_text(encoding="ascii").splitlines():
    key, sep, value = line.partition("=")
    if sep:
        values[key.strip()] = value.strip()
if values.get("LISTEN_ADDRESS") != sys.argv[2] or values.get("ENDPOINT_HOST") != sys.argv[3]:
    raise SystemExit("Existing Shadowsocks settings differ from requested installer values.")
PY
  fi
  initialize_subscription_db
  install_unit "$ROOT/deployment/modern-shadowsocks@.service" modern-shadowsocks@.service
  install_unit "$ROOT/deployment/modern-shadowsocks-sync.service" modern-shadowsocks-sync.service
  install_unit "$ROOT/deployment/modern-shadowsocks-sync.timer" modern-shadowsocks-sync.timer
  systemd-analyze verify /etc/systemd/system/modern-shadowsocks@.service /etc/systemd/system/modern-shadowsocks-sync.service /etc/systemd/system/modern-shadowsocks-sync.timer
  systemctl daemon-reload
  systemctl start modern-shadowsocks-sync.service
  systemctl enable --now modern-shadowsocks-sync.timer
  systemctl is-active --quiet modern-shadowsocks-sync.timer || die "Shadowsocks reconciler timer did not become active."
  say "Shadowsocks account service template and reconciler are installed."
  say "Listener: $listen; client endpoint: $endpoint. No listener starts until an active account exists."
  say "Create a Shadowsocks subscription, issue its credential with deployment/manage-shadowsocks.py, then verify TCP and UDP traffic."
}

detect_os
. /etc/os-release
PRETTY_NAME="${PRETTY_NAME:-$ID $VERSION_ID}"
case "$MODE" in
  --plan) plan ;;
  --install-ssh) install_ssh ;;
  --install-wireguard) install_wireguard ;;
  --install-shadowsocks) install_shadowsocks ;;
  --install-xray) [[ $EUID -eq 0 ]] || die "Run with sudo."; root_owned_release; exec bash "$ROOT/deployment/install-xray.sh" --install ;;
  --install-openvpn) [[ $EUID -eq 0 ]] || die "Run with sudo."; root_owned_release; exec bash "$ROOT/deployment/install-openvpn.sh" --install ;;
esac
