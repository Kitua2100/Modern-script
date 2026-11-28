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
    --setup)
        if [[ $# -ne 3 ]]; then
            printf '%s\n' 'Usage: bash genz.sh --setup CLIENTS_JSON OUTPUT_DIRECTORY' >&2
            exit 2
        fi
        exec python3 "$BASE/deployment/render-xray-ws.py" --prompt-domain -- "$2" "$3"
        ;;
    --help) printf '%s\n' 'Usage: bash genz.sh [--check|--plan|--install-base|--setup CLIENTS_JSON OUTPUT_DIRECTORY]' 'Setup prompts for a domain and prepares files for review.' ;;
    *) printf '%s\n' 'Unknown option. Use --help.' >&2; exit 2 ;;
esac
