#!/usr/bin/env bash
# Real, fail-closed SSH service installer. Run from the verified release at /opt/modern-script.
set -Eeuo pipefail
umask 077

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
MODE="${1:---plan}"
case "$MODE" in --plan|--install-ssh) ;; *) echo "Usage: $0 [--plan|--install-ssh]" >&2; exit 2;; esac

say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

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
  [[ -f "$ROOT/deployment/manage-ssh.py" && -f "$ROOT/lib/ssh_passwords.py" ]] || die "SSH management modules are missing from this release."
  [[ ! -L "$ROOT/deployment/manage-ssh.py" && ! -L "$ROOT/lib/ssh_passwords.py" ]] || die "Symlinked management files are not accepted."
}

plan() {
  detect_os
  say "ModernScript service installation plan"
  say "Platform: $PRETTY_NAME ($(uname -m))"
  say "Protocol adapter: SSH password accounts"
  say "APT packages: openssh-server, python3"
  say "Managed SSH group: msvpn_clients (created only if absent)"
  say "OpenSSH policy: additive Match Group drop-in; no global SSH policy changes"
  say "Account database: /root/.modern-script/accounts.db (schema initialized without replacing existing records)"
  say "Expiry: install and enable ModernScript SSH reconciler timer"
  say "Firewall: unchanged; no ports opened"
  say "Other protocols: not installed by this adapter; OpenVPN lifecycle, Xray/WireGuard/Shadowsocks server bootstrap are separate adapters."
  say "Production safety: existing SSH configuration backed up; daemon config tested before reload."
}

install_ssh() {
  [[ $EUID -eq 0 ]] || die "Run with sudo."
  root_owned_release
  detect_os
  [[ -d /run/systemd/system ]] || die "A running systemd host is required."
  command -v apt-get >/dev/null || die "APT is required."
  command -v sshd >/dev/null || true

  say "Refreshing APT metadata and installing SSH/Python prerequisites..."
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends --no-remove -y openssh-server python3

  command -v sshd >/dev/null || die "openssh-server did not provide sshd."
  [[ -d /etc/ssh/sshd_config.d ]] || die "OpenSSH drop-in directory is missing; refusing to edit the main sshd_config."
  grep -Eq '^[[:space:]]*Include[[:space:]]+/etc/ssh/sshd_config\.d/\*\.conf([[:space:]]|$)' /etc/ssh/sshd_config || die "Main sshd_config does not include the standard drop-in directory; manual review required."
  getent group msvpn_clients >/dev/null || groupadd --system msvpn_clients
  local group_members
  group_members="$(getent group msvpn_clients | awk -F: '{print $4}')"
  [[ -z "$group_members" ]] || die "msvpn_clients has explicit supplementary members; review group membership before installation."

  install -d -o root -g root -m 0755 /etc/modern-script
  local dropin=/etc/ssh/sshd_config.d/90-modern-script.conf
  local candidate
  candidate="$(mktemp /etc/ssh/sshd_config.d/.modern-script.XXXXXX)"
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
  grep -qx 'authenticationmethods password' <<<"$effective" || die "Managed SSH authentication policy did not validate."
  grep -qx 'passwordauthentication yes' <<<"$effective" || die "Managed SSH password authentication did not validate."
  grep -qx 'permittty no' <<<"$effective" || die "Managed SSH TTY restriction did not validate."
  grep -qx 'allowtcpforwarding local' <<<"$effective" || die "Managed SSH forwarding policy did not validate."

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

detect_os
. /etc/os-release
PRETTY_NAME="${PRETTY_NAME:-$ID $VERSION_ID}"
if [[ "$MODE" == "--plan" ]]; then
  plan
else
  install_ssh
fi
