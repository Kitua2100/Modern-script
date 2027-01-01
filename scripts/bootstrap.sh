#!/usr/bin/env bash
# Verify a signed ModernScript release before extracting or executing it.
set -Eeuo pipefail
umask 077

OWNER_REPO="Kitua2100/Modern-script"
RELEASE_URL="https://github.com/$OWNER_REPO/releases"
IDENTITY_RE="^https://github.com/Kitua2100/Modern-script/.github/workflows/release.yml@refs/tags/v[0-9].*$"
OIDC_ISSUER="https://token.actions.githubusercontent.com"
VERSION="\${1:-\${MODERN_VERSION:-}}"

die(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
need(){ command -v "$1" >/dev/null 2>&1 || die "Required command '$1' is missing. Install it before running the signed bootstrap."; }

[[ $EUID -eq 0 ]] || die "Run the verified bootstrap with sudo/root."
for tool in curl python3 cosign sha256sum tar install find stat; do need "$tool"; done
[[ -r /etc/os-release ]] || die "Cannot identify this Linux distribution."
. /etc/os-release
case "$ID:$VERSION_ID" in
  ubuntu:20.04|ubuntu:22.04|ubuntu:24.04|ubuntu:26.04|ubuntu:26.10|debian:12|debian:13) ;;
  *) die "Unsupported OS: \${ID:-unknown} \${VERSION_ID:-unknown}";;
esac
case "$(uname -m)" in x86_64) ARCH=amd64;; aarch64) ARCH=arm64;; *) die "Only AMD64 and ARM64 are supported.";; esac

if [[ -z "$VERSION" ]]; then
  VERSION="$(curl --fail --location --silent --show-error https://api.github.com/repos/$OWNER_REPO/releases/latest | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])')"
fi
[[ "$VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+([.-][A-Za-z0-9.-]+)?$ ]] || die "Release version must be a signed vX.Y.Z tag."
BASE="$RELEASE_URL/download/$VERSION"
DEST=/opt/modern-script
[[ ! -e "$DEST" && ! -L "$DEST" ]] || die "$DEST already exists; refusing to overwrite an installation."

TMP="$(mktemp -d /var/tmp/modern-script-bootstrap.XXXXXX)"
trap 'rm -rf "$TMP"' EXIT
curl --fail --location --silent --show-error "$BASE/checksums.txt" -o "$TMP/checksums.txt"
curl --fail --location --silent --show-error "$BASE/checksums.txt.sigstore.json" -o "$TMP/checksums.txt.sigstore.json"
ARCHIVE="modern-script-linux-$ARCH.tar.gz"
curl --fail --location --silent --show-error "$BASE/$ARCHIVE" -o "$TMP/$ARCHIVE"

cosign verify-blob \
  --bundle "$TMP/checksums.txt.sigstore.json" \
  --certificate-identity-regexp "$IDENTITY_RE" \
  --certificate-oidc-issuer "$OIDC_ISSUER" \
  "$TMP/checksums.txt" || die "Release checksum signature identity verification failed."
(
  cd "$TMP"
  EXPECTED="$(awk -v name="$ARCHIVE" '$2 == name {print $1}' checksums.txt)"
  [[ "$EXPECTED" =~ ^[a-fA-F0-9]{64}$ ]] || die "Selected archive is absent from the signed checksum manifest."
  printf '%s  %s\\n' "$EXPECTED" "$ARCHIVE" > selected-checksum.txt
  sha256sum --check --strict selected-checksum.txt
) || die "Release archive checksum verification failed."

python3 - "$TMP/$ARCHIVE" <<'PY'
import pathlib
import sys
import tarfile

archive = pathlib.Path(sys.argv[1])
with tarfile.open(archive, "r:gz") as bundle:
    for member in bundle.getmembers():
        name = pathlib.PurePosixPath(member.name)
        if name.is_absolute() or ".." in name.parts:
            raise SystemExit("Unsafe path in release archive")
        if not (member.isdir() or member.isfile()):
            raise SystemExit("Release archive contains a link or special file")
PY

install -d -o root -g root -m 0755 /opt
STAGE="$TMP/extracted"
install -d -o root -g root -m 0700 "$STAGE"
tar --no-same-owner --no-same-permissions -xzf "$TMP/$ARCHIVE" -C "$STAGE"
chown -R root:root "$STAGE"
chmod -R go-w "$STAGE"
[[ -f "$STAGE/scripts/install.sh" && -f "$STAGE/deployment/install-xray.sh" && -f "$STAGE/deployment/install-openvpn.sh" ]] || die "Verified release archive is missing installer modules."
mv "$STAGE" "$DEST"
chmod 0755 "$DEST/scripts/"*.sh "$DEST/deployment/"*.sh
chown -R root:root "$DEST"

bash "$DEST/scripts/install.sh" --plan
PROTOCOLS="\${MODERN_PROTOCOLS:-ssh}"
IFS=',' read -r -a selected <<< "$PROTOCOLS"
for protocol in "\${selected[@]}"; do
  case "$protocol" in
    ssh) bash "$DEST/scripts/install.sh" --install-ssh ;;
    wireguard) bash "$DEST/scripts/install.sh" --install-wireguard ;;
    shadowsocks) bash "$DEST/scripts/install.sh" --install-shadowsocks ;;
    xray) bash "$DEST/scripts/install.sh" --install-xray ;;
    openvpn) bash "$DEST/scripts/install.sh" --install-openvpn ;;
    *) die "Unknown MODERN_PROTOCOLS entry: $protocol";;
  esac
done
printf 'ModernScript %s verified and extracted at %s. Selected service adapters were invoked.\n' "$VERSION" "$DEST"
