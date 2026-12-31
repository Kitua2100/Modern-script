#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

BACKUP=${1:-}
DB_PATH=${MODERN_SCRIPT_DB:-/var/lib/modern-script/modern-script.db}
DATA_DIR="$(dirname "$DB_PATH")"
KEY_PATH="$DATA_DIR/mfa.key"
SERVICE=${MODERN_SCRIPT_API_SERVICE:-modern-script-api.service}
HEALTH_URL=${MODERN_SCRIPT_API_HEALTH_URL:-http://127.0.0.1:8788/healthz}
if [[ -z "$BACKUP" || ! -f "$BACKUP" || -L "$BACKUP" ]]; then echo "Usage: $0 /secure/path/backup.age" >&2; exit 2; fi
for tool in age tar sha256sum sqlite3 systemctl curl; do command -v "$tool" >/dev/null || { echo "Missing required tool: $tool" >&2; exit 1; }; done
[[ $EUID -eq 0 ]] || { echo "Run restore as root (sudo)." >&2; exit 1; }
[[ -d "$DATA_DIR" && ! -L "$DATA_DIR" ]] || { echo "Database directory must exist and must not be a symlink." >&2; exit 1; }

tmp="$(mktemp -d)"
rollback="$DATA_DIR/.restore-rollback-$(date -u +%Y%m%dT%H%M%SZ)"
trap 'rm -rf "$tmp"' EXIT
age -d -o "$tmp/payload.tar.gz" "$BACKUP"
mkdir "$tmp/extracted"
mapfile -t entries < <(tar -tzf "$tmp/payload.tar.gz")
[[ "${#entries[@]}" -eq 3 ]] || { echo "Unexpected backup archive contents." >&2; exit 1; }
for entry in "${entries[@]}"; do
  case "$entry" in modern-script.db|mfa.key|SHA256SUMS) ;; *) echo "Unexpected archive member: $entry" >&2; exit 1;; esac
done
while IFS= read -r line; do
  [[ "${line:0:1}" == "-" ]] || { echo "Backup archive contains a non-regular member." >&2; exit 1; }
done < <(tar -tvzf "$tmp/payload.tar.gz")
tar --no-same-owner --no-same-permissions -xzf "$tmp/payload.tar.gz" -C "$tmp/extracted"
cd "$tmp/extracted"
sha256sum -c SHA256SUMS
[[ "$(stat -c '%s' mfa.key)" == "32" ]] || { echo "Invalid MFA key length." >&2; exit 1; }
[[ "$(sqlite3 modern-script.db 'PRAGMA integrity_check;')" == "ok" ]] || { echo "Backup database integrity check failed." >&2; exit 1; }
chmod 600 modern-script.db mfa.key
cd /

mkdir -m 700 "$rollback"
[[ ! -L "$DB_PATH" && ! -L "$KEY_PATH" ]] || { echo "Refusing symlink database or key." >&2; exit 1; }
db_owner="$(stat -c '%u' "$DB_PATH")"; db_group="$(stat -c '%g' "$DB_PATH")"
key_owner="$(stat -c '%u' "$KEY_PATH")"; key_group="$(stat -c '%g' "$KEY_PATH")"
systemctl stop "$SERVICE"
rm -f -- "$DB_PATH-wal" "$DB_PATH-shm"
cp -a -- "$DB_PATH" "$rollback/modern-script.db"
cp -a -- "$KEY_PATH" "$rollback/mfa.key"
install -o "$db_owner" -g "$db_group" -m 600 "$tmp/extracted/modern-script.db" "$DB_PATH"
install -o "$key_owner" -g "$key_group" -m 600 "$tmp/extracted/mfa.key" "$KEY_PATH"
healthy=0
if systemctl start "$SERVICE"; then
  for attempt in {1..20}; do
    if systemctl is-active --quiet "$SERVICE" && curl --fail --silent "$HEALTH_URL" >/dev/null; then healthy=1; break; fi
    sleep 1
  done
fi
if [[ "$healthy" -eq 1 ]]; then
  echo "Restore completed and API health check passed. Previous database and MFA key retained at $rollback"
else
  echo "Service failed after restore; restoring previous database and MFA key." >&2
  systemctl stop "$SERVICE" || true
  rm -f -- "$DB_PATH-wal" "$DB_PATH-shm"
  install -o "$db_owner" -g "$db_group" -m 600 "$rollback/modern-script.db" "$DB_PATH"
  install -o "$key_owner" -g "$key_group" -m 600 "$rollback/mfa.key" "$KEY_PATH"
  systemctl start "$SERVICE"
  exit 1
fi
