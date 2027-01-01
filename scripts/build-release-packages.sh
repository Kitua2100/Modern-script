#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/dist}"
TAG="${GITHUB_REF_NAME:-validation}"
SOURCE_SHA="${GITHUB_SHA:-$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || printf unknown)}"
mkdir -p "$OUT/staging"

for arch in amd64 arm64; do
  package="$OUT/staging/package-$arch"
  rm -rf "$package"
  mkdir -p "$package/bin" "$package/web" "$package/docs" "$package/scripts"

  for target in modern-script:./cmd/modern-script modern-script-api:./cmd/modern-script-api modern-script-helper:./cmd/modern-script-helper; do
    name="${target%%:*}"
    path="${target#*:}"
    CGO_ENABLED=0 GOOS=linux GOARCH="$arch" go build -trimpath -ldflags="-s -w -buildid=" -o "$package/bin/$name" "$path"
  done

  cp -R "$ROOT/web/dist/." "$package/web/"
  cp -R "$ROOT/lib" "$ROOT/deployment" "$package/"
  cp "$ROOT/genz.sh" "$ROOT/menu.sh" "$ROOT/premium.py" "$ROOT/README.md" "$ROOT/LICENSE" "$package/"
  cp -R "$ROOT/docs/." "$package/docs/"
  cp "$ROOT/scripts/install.sh" "$ROOT/scripts/bootstrap.sh" "$ROOT/scripts/backup-encrypted.sh" "$ROOT/scripts/restore-encrypted.sh" "$package/scripts/"
  chmod 0755 "$package/bin/"*

  {
    printf 'ModernScript release: %s\n' "$TAG"
    printf 'Source commit: %s\n' "$SOURCE_SHA"
    printf 'Target: linux/%s\n' "$arch"
    printf 'Built at: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  } > "$package/BUILD-INFO"

  for required in bin/modern-script bin/modern-script-api bin/modern-script-helper web/index.html genz.sh menu.sh premium.py README.md LICENSE BUILD-INFO lib deployment docs scripts/install.sh scripts/bootstrap.sh scripts/backup-encrypted.sh scripts/restore-encrypted.sh; do
    [[ -e "$package/$required" ]] || { echo "Missing $arch package entry: $required" >&2; exit 1; }
  done

  for binary in "$package"/bin/*; do
    file "$binary" | grep -q 'ELF 64-bit LSB' || { echo "Not a Linux ELF binary: $binary" >&2; exit 1; }
    case "$arch" in
      amd64) file "$binary" | grep -q 'x86-64' || { echo "Wrong architecture: $binary" >&2; exit 1; } ;;
      arm64) file "$binary" | grep -q 'ARM aarch64' || { echo "Wrong architecture: $binary" >&2; exit 1; } ;;
    esac
  done

  archive="$OUT/modern-script-linux-$arch.tar.gz"
  tar -C "$package" -czf "$archive" .
  listing="$OUT/$arch.contents"
  tar -tzf "$archive" > "$listing"
  grep -Fqx './BUILD-INFO' "$listing"
  rm -f "$listing"
done

(
  cd "$OUT"
  sha256sum modern-script-linux-amd64.tar.gz modern-script-linux-arm64.tar.gz > checksums.txt
  sha256sum -c checksums.txt
)
