#!/usr/bin/env bash
# Run the tests of this repository, and check that the copy of the vectors matches
# the specification repository on GitHub. All arguments go to pytest.
#
#   scripts/test.sh
#   scripts/test.sh -k session
#
# Needs a network connection. Offline, run `uv run pytest` instead; it skips the
# comparison.
set -euo pipefail

SPEC_URL=https://github.com/tommie-jp/reversi-uart-protocol.git

cd "$(dirname "${BASH_SOURCE[0]}")/.."
spec="$(mktemp -d)"
trap 'rm -rf -- "$spec"' EXIT

# Only conformance/ is needed, not the slides and images
git clone --quiet --depth 1 --branch main --filter=blob:none --sparse "$SPEC_URL" "$spec"
git -C "$spec" sparse-checkout set conformance

RUP_SPEC_DIR="$spec" uv run pytest "$@"
