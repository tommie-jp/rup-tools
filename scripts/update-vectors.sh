#!/usr/bin/env bash
# Regenerate the test vectors from scripts/gen_vectors.py, then run the tests.
# Copying the file to the specification repository is a separate, manual step.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
uv run python scripts/gen_vectors.py src/rup/data/vectors-v02.json
# Not test.sh: new vectors differ from the ones on GitHub until they are pushed there
env -u RUP_SPEC_DIR uv run pytest
