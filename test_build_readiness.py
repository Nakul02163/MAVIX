"""Test suite coverage for build readiness (also runnable directly).

Guards the sync between UI/code edits, assets, PyInstaller inputs and CI.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))

from verify_release import run_checks  # noqa: E402


def test_build_readiness() -> None:
    errors = run_checks()
    assert not errors, "Build readiness checks failed:\n" + "\n".join(errors)


if __name__ == "__main__":
    problems = run_checks()
    if problems:
        print("BUILD READINESS FAILED:")
        for problem in problems:
            print("  -", problem)
        sys.exit(1)
    print("BUILD READINESS OK")
