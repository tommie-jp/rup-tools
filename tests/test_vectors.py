import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "src" / "rup" / "data" / "vectors-v02.json"
SPEC_DIR = os.environ.get("RUP_SPEC_DIR")


def test_generator_reproduces_the_vectors(tmp_path):
    out = tmp_path / "vectors.json"
    script = ROOT / "scripts" / "gen_vectors.py"
    subprocess.run([sys.executable, str(script), str(out)], check=True)
    assert out.read_bytes() == VECTORS.read_bytes()


@pytest.mark.skipif(
    not SPEC_DIR, reason="RUP_SPEC_DIR (specification repository) is not set"
)
def test_copy_matches_the_specification_repository():
    authoritative = Path(SPEC_DIR) / "conformance" / VECTORS.name
    assert VECTORS.read_bytes() == authoritative.read_bytes()
