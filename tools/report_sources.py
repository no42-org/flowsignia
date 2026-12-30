# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
"""Print what is wrong after `make check-sources` as Markdown."""

import json
import sys
from pathlib import Path
from xml.etree import ElementTree


def report(complete: dict, junit: str) -> str:
    """Return the refused sources of a complete catalogue and the failed tests of a JUnit report.

    The text is empty when every source is fresh and every test passed.
    """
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
    failed = [
        f"- `{case.get('name')}`\n"
        for case in ElementTree.fromstring(junit).iter("testcase")
        if case.find("failure") is not None or case.find("error") is not None
    ]
    if failed:
        lines += [
            "\nThese tests failed. If the address in a case has left its list, "
            "give the case another address from the list.\n\n",
            *failed,
        ]
    return "".join(lines)


if __name__ == "__main__":
    complete, junit = (Path(path).read_text() for path in sys.argv[1:])
    print(report(json.loads(complete), junit), end="")
