#!/usr/bin/env bash
set -euo pipefail
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$BASE/lib/platform.sh"
source "$BASE/lib/preflight.sh"
source "$BASE/lib/install.sh"
printf '%s\n' '========================================' '  FRANCIS TECHNOLOGIES KENYA' '  Developer WhatsApp: +254717640862' '  Server management — development build' '========================================'
case "${1:---check}" in
    --check) preflight ;;
    --plan) install_plan ;;
    --install-base) install_base ;;
    --help) printf '%s\n' 'Usage: bash genz.sh [--check|--plan|--install-base]' 'Base dependency installation only; VPN provisioning is not implemented.' ;;
    *) printf '%s\n' 'Unknown option. Use --help.' >&2; exit 2 ;;
esac
