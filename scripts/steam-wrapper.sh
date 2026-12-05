#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BRIDGE_PID=""

cleanup() {
    if [[ -n "$BRIDGE_PID" ]] && kill -0 "$BRIDGE_PID" 2>/dev/null; then
        kill -INT "$BRIDGE_PID" 2>/dev/null || true
        wait "$BRIDGE_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM

extra_args=()
if [[ -n "${GIP2UHID_ARGS:-}" ]]; then
    # shellcheck disable=SC2206
    extra_args=($GIP2UHID_ARGS)
fi

python3 "$SCRIPT_DIR/gip2uhid.py" "${extra_args[@]}" &
BRIDGE_PID=$!
sleep 1

"$@"
