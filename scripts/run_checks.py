"""Run all repository checks with a single cross-platform command."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(*args: str) -> None:
    subprocess.run(args, cwd=ROOT, check=True)


def main() -> None:
    run(sys.executable, "scripts/check_case_collisions.py")
    run(sys.executable, "scripts/check_structure.py")
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v")


if __name__ == "__main__":
    main()
