import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from rup.model_cpu import Cpu
from rup.runner import Runner

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "vectors" / "vectors-v02.json"
SPEC_DIR = os.environ.get("RUP_SPEC_DIR")


def run(mode, fault=None):
    doc = json.loads(VECTORS.read_text(encoding="utf-8"))
    return Runner(Cpu(mode, fault), doc).run()


def failed(result):
    return {k for k, v in result.items() if v.startswith("FAIL")}


def skipped(result):
    return {k for k, v in result.items() if v == "skip"}


def test_full_cpu_passes_everything_it_supports():
    result = run("full")
    assert failed(result) == set()
    assert skipped(result) == {"x-xb"}


def test_minimal_cpu_misses_only_a_recommendation():
    result = run("minimal")
    assert failed(result) == {"timeout-inter-character"}
    assert len(skipped(result)) == 6


@pytest.mark.parametrize(
    ("fault", "caught_by"),
    [
        ("echo", "query-pi"),
        ("accept-lf", "eol-lf-only"),
        ("no-legality", "move-illegal"),
    ],
)
def test_faulty_cpu_is_caught(fault, caught_by):
    assert caught_by in failed(run("full", fault))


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
