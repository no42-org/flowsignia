# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
"""Print the refused sources of a complete catalogue as Markdown."""

import json
import sys
from pathlib import Path


def report(complete: dict) -> str:
    """Return one bullet per refused source, or an empty text when every source is fresh."""
    lines = []
    for id, source in sorted(complete["sources"].items()):
        if source["state"] == "fresh":
            continue
        use = (
            f"The ranges of {source['fetched_at']} stay in use."
            if source["state"] == "kept"
            else "There are no earlier ranges."
        )
        lines.append(f"- **{id}**: {source['reason']}. {use}\n")
    return "".join(lines)


if __name__ == "__main__":
    print(report(json.loads(Path(sys.argv[1]).read_text())), end="")
