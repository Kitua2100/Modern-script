#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

DB_PATH=${MODERN_SCRIPT_DB:-/var/lib/modern-script/modern-script.db}
KEY_PATH="$(dirname "$DB_PATH")/mfa.key"
DESTINATION=${1:-}
if [[ -z "$DESTINATION" ]]; then echo "Usage: $0 /secure/path/backup.age" >&2; exit 2; fi
for tool in sqlite3 age tar sha256sum; do command -v "$tool" >/dev/null || { echo "Missing required tool: $tool" >&2; exit 1; }; done
[[ -f "$DB_PATH" && ! -L "$DB_PATH" ]] || { echo "Database file missing or is a symlink" >&2; exit 1; }
[[ -f "$KEY_PATH" && ! -L "$KEY_PATH" ]] || { echo "MFA key missing or is a symlink" >&2; exit 1; }
[[ "$(stat -c '%a' "$KEY_PATH")" == "600" ]] || { echo "MFA key must have mode 0600" >&2; exit 1; }
[[ "$(stat -c '%s' "$KEY_PATH")" == "32" ]] || { echo "MFA key must be exactly 32 bytes" >&2; exit 1; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
sqlite3 "$DB_PATH" ".backup '$tmp/modern-script.db'"
[[ "$(sqlite3 "$tmp/modern-script.db" 'PRAGMA integrity_check;')" == "ok" ]] || { echo "Snapshot database integrity check failed" >&2; exit 1; }
cp -- "$KEY_PATH" "$tmp/mfa.key"
chmod 600 "$tmp/modern-script.db" "$tmp/mfa.key"
(
  cd "$tmp"
  sha256sum modern-script.db mfa.key > SHA256SUMS
  chmod 600 SHA256SUMS
  tar -czf payload.tar.gz modern-script.db mfa.key SHA256SUMS
)
mkdir -p "$(dirname "$DESTINATION")"
age -p -o "$DESTINATION" "$tmp/payload.tar.gz"
chmod 600 "$DESTINATION"
echo "Encrypted backup created: $DESTINATION"
