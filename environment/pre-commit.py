"""Commit guard for working branches: no deleted files, and the gate's source-boundary checks.

Install once per clone:  printf '#!/bin/sh\nexec .venv/bin/python -B environment/pre-commit.py\n' > .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def main() -> int:
    if not git("rev-parse", "--abbrev-ref", "HEAD").startswith("work/"):
        return 0  # other branches belong to the release publisher, which has its own checks
    # --no-renames: a rename is a deletion to the release publisher, so it is one here too
    deleted = git("diff", "--cached", "--no-renames", "--name-only", "--diff-filter=D")
    if deleted:
        print("This commit deletes files, which the repository forbids:\n" + deleted, file=sys.stderr)
        return 1
    return subprocess.run([sys.executable, "-B", str(ROOT / "environment/ci-gate.py"), "--static"], cwd=ROOT).returncode


if __name__ == "__main__":
    raise SystemExit(main())
