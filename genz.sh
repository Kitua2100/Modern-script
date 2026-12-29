#!/usr/bin/env bash
set -euo pipefail
BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$BASE/lib/platform.sh"
source "$BASE/lib/preflight.sh"
source "$BASE/lib/install.sh"
source "$BASE/lib/protocol-check.sh"
printf '%s\n' '========================================' '  FRANCIS TECHNOLOGIES KENYA' '  Developer WhatsApp: +254717640862' '  Server management — development build' '========================================'
case "${1:---check}" in
    --check) preflight ;;
    --plan) install_plan ;;
    --install-base) install_base ;;
    --check-protocol)
        shift
        protocol_check "$@"
        ;;
    --setup)
        shift
        validation=()
        if [[ ${1:-} == --validate ]]; then
            validation=(--validate)
            shift
        fi
        if [[ $# -ne 2 ]]; then
            printf '%s\\n' 'Usage: bash genz.sh --setup [--validate] CLIENTS_JSON OUTPUT_DIRECTORY' >&2
            exit 2
        fi
        exec python3 "$BASE/deployment/render-xray-ws.py" --prompt-domain "${validation[@]}" -- "$1" "$2"
        ;;
    --help) printf '%s\n' 'Usage: bash genz.sh [--check|--plan|--install-base|--check-protocol PROTOCOL [DOMAIN]|--setup [--validate] CLIENTS_JSON OUTPUT_DIRECTORY]' 'Setup prompts for a domain and prepares files for review.' ;;
    *) printf '%s\n' 'Unknown option. Use --help.' >&2; exit 2 ;;
esac
