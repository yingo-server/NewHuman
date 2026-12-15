"""In-process adapter test: 8 conformance vectors through app.conformance_adapter."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from app.conformance_adapter import observed

# These vectors are HTTP-only (see spec/conformance/README.md) and are covered
# by test_l4_vectors.py + the http_conformance_adapter, not the in-process one.
HTTP_ONLY = {
    "persona_derives_constraints_and_facts",
    "admin_requires_bearer",
    "events_resume_after_seq",
}

_VECTORS = Path(__file__).resolve().parents[3] / "spec/conformance/vectors/core.json"


def _subset(expected: Any, observed_value: Any) -> bool:
    if isinstance(expected, dict):
        return all(
            k in observed_value and _subset(v, observed_value[k]) for k, v in expected.items()
        )
    if isinstance(expected, list):
        return all(item in observed_value for item in expected)
    return expected == observed_value


@pytest.mark.parametrize(
    "case", json.loads(_VECTORS.read_text(encoding="utf-8")), ids=lambda c: c["id"]
)
def test_vector_in_process(case: dict[str, Any]) -> None:
    if case["id"] in HTTP_ONLY:
        pytest.skip("HTTP-only vector; exercised via test_l4_vectors.py")
    result = observed(case)
    assert _subset(case["expect"], result), f"{case['id']}: expected {case['expect']}, got {result}"


def test_adapter_subprocess_runner() -> None:
    """The documented CLI invocation works from the api directory."""
    api_root = Path(__file__).resolve().parents[1]
    cases = [
        c for c in json.loads(_VECTORS.read_text(encoding="utf-8"))
        if c["id"] not in HTTP_ONLY
    ]
    for case in cases:
        proc = subprocess.run(
            [sys.executable, "-m", "app.conformance_adapter"],
            input=json.dumps(case, ensure_ascii=False),
            capture_output=True,
            text=True,
            cwd=api_root,
            env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin:/usr/local/bin"},
            timeout=60,
        )
        assert proc.returncode == 0, proc.stderr
        result = json.loads(proc.stdout.strip())
        assert _subset(case["expect"], result)
