#!/usr/bin/env bash
set -euo pipefail
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$BASE/lib/platform.sh"
source "$BASE/lib/preflight.sh"
printf '%s\n' '========================================' '  FRANCIS TECHNOLOGIES KENYA' '  Developer WhatsApp: +254717640862' '  Server management — development build' '========================================'
case "${1:---check}" in
    --check) preflight ;;
    --help) printf '%s\n' 'Usage: bash genz.sh --check' 'Read-only preflight; installation is not implemented.' ;;
    *) printf '%s\n' 'Unknown option. Use --help.' >&2; exit 2 ;;
esac
