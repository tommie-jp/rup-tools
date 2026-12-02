#!/usr/bin/env bash
# Run a model CPU for testing host programs. All arguments go to `rup sim`.
#
#   scripts/sim.sh                        # pseudo terminal; prints its path
#   scripts/sim.sh --tcp 5000             # socket://127.0.0.1:5000
#   scripts/sim.sh --reset-at 5           # send RE instead of the 5th move
#   scripts/sim.sh --help
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec uv run --quiet --project "$root" rup sim "$@"
