# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
"""Add the address ranges that providers publish to a Flowsignia release."""

import argparse
import sys


def conflicts(catalogue: dict) -> list[str]:
    """Return one line for each piece of evidence that two applications, or two networks, share."""
    found = []
    for folder in ("applications", "networks"):
        owners: dict[tuple, list[tuple[str, set | None]]] = {}
        for entry in catalogue[folder]:
            for evidence, ports in _evidence(entry.get("match", {})):
                others = owners.setdefault(evidence, [])
                for other, other_ports in others:
                    if other != entry["id"] and _ports_overlap(ports, other_ports):
                        what = " ".join(str(part) for part in evidence)
                        found.append(f"{folder}/{entry['id']}.yaml: {what} is also in {other}")
                others.append((entry["id"], ports))
    return found


def _evidence(match: dict):
    """Yield each piece of evidence with its ports, or None when it holds for every port."""
    for item in match.get("hostnames", []):
        for name in item["names"]:
            yield ("hostname", name), None
    for item in match.get("vendor_ids", []):
        numbers = [item[key] for key in ("engine", "pen", "selector") if key in item]
        yield ("vendor ID", item["vendor"], *(numbers or [item["name"]])), None
    for item in match.get("addresses", []):
        ports = item.get("ports")
        for prefix in item.get("prefixes", []):
            yield (
                ("prefix", prefix),
                ports and {(port["protocol"], port["port"]) for port in ports},
            )
    for item in match.get("asns", []):
        for number in item["numbers"]:
            yield ("AS number", number), None


def _ports_overlap(one: set | None, other: set | None) -> bool:
    return one is None or other is None or bool(one & other)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flowsignia-build", description=__doc__)
    parser.parse_args(argv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
