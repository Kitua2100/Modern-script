#!/usr/bin/env bash
# Install a pinned, checksum-verified Xray-core WebSocket and gRPC service.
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
  case "$(uname -m)" in x86_64) XRAY_ASSET=64;; aarch64) XRAY_ASSET=arm64-v8a;; *) die "Only AMD64 and ARM64 are supported.";; esac
}
validate_inputs(){
  [[ "${MODERN_XRAY_VERSION:-}" =~ ^v[0-9]+\.[0-9]+\.[0-9]+([.-][A-Za-z0-9.-]+)?$ ]] || die "Set MODERN_XRAY_VERSION to a pinned Xray-core release tag (for example v26.12.31)."
  [[ "${MODERN_XRAY_DOMAIN:-}" =~ ^([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$ ]] || die "Set MODERN_XRAY_DOMAIN to a public DNS hostname."
  [[ "${MODERN_XRAY_EMAIL:-}" =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]] || die "Set MODERN_XRAY_EMAIL to a valid ACME contact email."
}
plan(){
  check_platform
  say "Xray-core WebSocket + gRPC adapter plan"
  say "Platform: $PRETTY_NAME ($(uname -m)); release: ${MODERN_XRAY_VERSION:-not set}"
  say "Install: pinned official XTLS/Xray-core archive with SHA2-256 digest verification."
  say "Services: dedicated modern-xray-ws identity, Xray VMess/VLESS/Trojan WS and gRPC listeners, Nginx TLS/HTTP2 reverse proxy, Certbot renewal."
  say "Lifecycle: existing shared account DB reconciler and 60-second systemd timer."
  say "Network: requires public DNS and inbound TCP 80/443; firewall rules are not changed."
  say "Existing Nginx site or Xray config collisions are treated as fatal."
}
install_xray(){
  [[ $EUID -eq 0 ]] || die "Run as root."
  [[ "$ROOT" == /opt/modern-script ]] || die "Run from the verified release extracted at /opt/modern-script."
  validate_inputs
  check_platform
  [[ -d /run/systemd/system ]] || die "A running systemd host is required."
  for p in "$ROOT/deployment/sync-xray-ws.py" "$ROOT/deployment/modern-xray-ws.service" "$ROOT/deployment/modern-xray-ws-sync.service" "$ROOT/deployment/modern-xray-ws-sync.timer"; do [[ -f "$p" ]] || die "Release is missing $p"; done

  local domain="$MODERN_XRAY_DOMAIN" version="$MODERN_XRAY_VERSION"
  local site=/etc/nginx/sites-available/modern-script-xray-ws
  local enabled=/etc/nginx/sites-enabled/modern-script-xray-ws
  [[ ! -e "$site" && ! -L "$site" && ! -e "$enabled" && ! -L "$enabled" ]] || die "ModernScript Xray Nginx site already exists; review before retrying."
  [[ ! -e /etc/modern-xray-ws && ! -L /etc/modern-xray-ws ]] || die "/etc/modern-xray-ws already exists; refusing to replace service state."
  [[ ! -e /usr/local/bin/xray || -x /usr/local/bin/xray ]] || die "Unsafe existing /usr/local/bin/xray."

  say "Installing Nginx, Certbot, archive tools and runtime prerequisites..."
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends --no-remove -y ca-certificates curl unzip nginx certbot python3

  local tmp asset url dgst expected actual
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  asset="Xray-linux-$XRAY_ASSET.zip"
  url="https://github.com/XTLS/Xray-core/releases/download/$version/$asset"
  curl --fail --location --silent --show-error "$url" -o "$tmp/$asset"
  curl --fail --location --silent --show-error "$url.dgst" -o "$tmp/$asset.dgst"
  expected="$(sed -nE 's/^SHA2-256[[:space:]]*:[[:space:]]*([A-Fa-f0-9]{64})[[:space:]]*$/\1/p' "$tmp/$asset.dgst" | head -n1 | tr 'A-F' 'a-f')"
  [[ "$expected" =~ ^[a-f0-9]{64}$ ]] || die "Official Xray release digest file did not contain a SHA2-256 checksum."
  actual="$(sha256sum "$tmp/$asset" | awk '{print $1}')"
  [[ "$actual" == "$expected" ]] || die "Xray archive SHA2-256 mismatch."
  unzip -Z1 "$tmp/$asset" | grep -Eq '(^|/)xray$' || die "Xray archive does not contain the xray executable."
  unzip -oq "$tmp/$asset" xray -d "$tmp/unpacked"
  [[ -f "$tmp/unpacked/xray" ]] || die "Xray executable was not extracted."
  install -o root -g root -m 0755 "$tmp/unpacked/xray" /usr/local/bin/xray
  /usr/local/bin/xray version >/dev/null

  getent group modern-xray-ws >/dev/null || groupadd --system modern-xray-ws
  [[ -z "$(getent group modern-xray-ws | awk -F: '{print $4}')" ]] || die "modern-xray-ws group has supplementary members."
  if ! getent passwd modern-xray-ws >/dev/null; then
    useradd --system --gid modern-xray-ws --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin modern-xray-ws
  fi
  local service_uid service_home service_shell
  IFS=: read -r _ _ service_uid _ _ service_home service_shell < <(getent passwd modern-xray-ws)
  [[ "$service_uid" -ge 100 && "$(id -gn modern-xray-ws)" == modern-xray-ws &&
     "$(id -Gn modern-xray-ws)" == modern-xray-ws &&
     "$service_home" == /nonexistent && "$service_shell" == /usr/sbin/nologin ]] ||
    die "Existing modern-xray-ws identity is not an isolated locked service account."
  install -d -o root -g modern-xray-ws -m 0750 /etc/modern-xray-ws
  install -o root -g root -m 0600 /dev/null /etc/modern-xray-ws/domain.env
  printf 'XRAY_DOMAIN=%s\n' "$domain" > /etc/modern-xray-ws/domain.env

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

  local webroot=/var/www/modern-script-acme
  install -d -o root -g root -m 0755 "$webroot/.well-known/acme-challenge"
  cat > "$site" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name $domain;
    location ^~ /.well-known/acme-challenge/ {
        root $webroot;
        default_type "text/plain";
    }
    location / { return 404; }
}
EOF
  ln -s "$site" "$enabled"
  nginx -t
  systemctl enable --now nginx
  systemctl reload nginx
  certbot certonly --webroot --webroot-path "$webroot" --cert-name "$domain" -d "$domain" --email "$MODERN_XRAY_EMAIL" --agree-tos --non-interactive --keep-until-expiring

  cat > "$site" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name $domain;
    location ^~ /.well-known/acme-challenge/ { root $webroot; default_type "text/plain"; }
    location / { return 404; }
}
server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name $domain;
    ssl_certificate /etc/letsencrypt/live/$domain/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$domain/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    location = /vmess { proxy_pass http://127.0.0.1:10089; proxy_http_version 1.1; proxy_set_header Upgrade \$http_upgrade; proxy_set_header Connection "upgrade"; proxy_set_header Host \$host; proxy_read_timeout 300s; }
    location = /vless { proxy_pass http://127.0.0.1:10087; proxy_http_version 1.1; proxy_set_header Upgrade \$http_upgrade; proxy_set_header Connection "upgrade"; proxy_set_header Host \$host; proxy_read_timeout 300s; }
    location = /trojan-ws { proxy_pass http://127.0.0.1:10088; proxy_http_version 1.1; proxy_set_header Upgrade \$http_upgrade; proxy_set_header Connection "upgrade"; proxy_set_header Host \$host; proxy_read_timeout 300s; }
    location = /grpc-vmess { grpc_pass grpc://127.0.0.1:11089; grpc_set_header Host \$host; grpc_read_timeout 300s; grpc_send_timeout 300s; }
    location = /grpc-vless { grpc_pass grpc://127.0.0.1:11087; grpc_set_header Host \$host; grpc_read_timeout 300s; grpc_send_timeout 300s; }
    location = /grpc-trojan { grpc_pass grpc://127.0.0.1:11088; grpc_set_header Host \$host; grpc_read_timeout 300s; grpc_send_timeout 300s; }
    location / { return 404; }
}
EOF
  nginx -t
  nginx -t
  install -d -o root -g root -m 0755 /etc/letsencrypt/renewal-hooks/deploy
  cat > /etc/letsencrypt/renewal-hooks/deploy/modern-script-nginx-reload <<'HOOK'
#!/usr/bin/env bash
set -euo pipefail
/usr/sbin/nginx -t
/bin/systemctl reload nginx
HOOK
  chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/modern-script-nginx-reload
  install -o root -g root -m 0644 "$ROOT/deployment/modern-xray-ws.service" /etc/systemd/system/modern-xray-ws.service
  install -o root -g root -m 0644 "$ROOT/deployment/modern-xray-ws-sync.service" /etc/systemd/system/modern-xray-ws-sync.service
  install -o root -g root -m 0644 "$ROOT/deployment/modern-xray-ws-sync.timer" /etc/systemd/system/modern-xray-ws-sync.timer
  systemd-analyze verify /etc/systemd/system/modern-xray-ws.service /etc/systemd/system/modern-xray-ws-sync.service /etc/systemd/system/modern-xray-ws-sync.timer
  systemctl daemon-reload
  systemctl enable --now certbot.timer
  systemctl enable --now modern-xray-ws-sync.timer
  systemctl start modern-xray-ws-sync.service
  systemctl reload nginx
  systemctl is-active --quiet nginx
  systemctl is-active --quiet modern-xray-ws-sync.timer
  say "Xray WebSocket adapter installed; TLS is provided by Nginx for $domain."
  say "Create a VMess, VLESS or Trojan account and verify a real client connection before enabling public sales."
  say "No firewall rules or NAT settings were changed."
}
if [[ "$MODE" == --plan ]]; then plan; else install_xray; fi
