#!/usr/bin/env bash
# Run the conformance tests against a CPU. All arguments go to `rup check`.
#
#   scripts/check.sh /dev/ttyUSB0 --baud 115200
#   scripts/check.sh /dev/ttyUSB0 --only 'eol-*'
#   scripts/check.sh --help
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec uv run --quiet --project "$root" rup check "$@"
