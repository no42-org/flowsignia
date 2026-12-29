# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
"""Fail when an ID that is on origin/main is gone. An ID is retired, never removed."""

import subprocess
import sys
from pathlib import Path

BASE = "origin/main"
FOLDERS = ("applications", "networks", "listings")


def missing_ids(root: Path, base: str) -> list[str]:
    """Return the entries, such as `applications/github`, that `root` lost since it left `base`."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=root, check=True, capture_output=True, text=True
        ).stdout

    start = git("merge-base", base, "HEAD").strip()
    listing = git("ls-tree", "-r", "--name-only", start, *FOLDERS)
    return [path.removesuffix(".yaml") for path in listing.split() if not (root / path).exists()]


def main(root: Path) -> int:
    known = subprocess.run(
        ["git", "rev-parse", "--verify", "-q", BASE], cwd=root, capture_output=True
    )
    if known.returncode != 0:
        print(f"skipped: no {BASE}")
        return 0
    missing = missing_ids(root, BASE)
    for entry in missing:
        print(f"{entry}: removed or renamed; set retired: true instead", file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(Path(__file__).resolve().parent.parent))
