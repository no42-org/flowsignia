# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
"""Add the address ranges that providers publish to a Flowsignia release."""

import argparse
import json
import sys
from ipaddress import ip_network


class Refused(Exception):
    """A provider's list cannot be used. The text says why."""


def read_ranges(format: str, select: list[str], documents: list[bytes]) -> list[str]:
    """Return the prefixes of a provider's list, sorted and without repeats.

    `select` names the parts of the list to take. It is empty for a format without parts.
    Raises `Refused` when a document or a selected part is unreadable, missing or empty.
    """
    networks = set()
    for document in documents:
        try:
            parts = _parts(format, document)
            for name in select or [""]:
                if name not in parts:
                    raise Refused(f"the list has no {name}")
                if parts[name] == []:
                    raise Refused("the list is empty")
                networks |= {ip_network(str.strip(prefix)) for prefix in parts[name]}
        except (ValueError, LookupError, TypeError, AttributeError) as error:
            raise Refused(f"the list is unreadable: {error!r:.200}") from error
    return [str(network) for network in sorted(networks, key=lambda n: (n.version, n))]


def _parts(format: str, document: bytes) -> dict[str, list[str]]:
    """Return the prefixes of a list by the name of their part, "" when it has no parts."""
    if format == "text":
        return {"": document.decode().split()}
    content = json.loads(document)
    if format == "github-meta":
        return content
    if format == "google-ipranges":
        return {"": [item.get("ipv4Prefix") or item["ipv6Prefix"] for item in content["prefixes"]]}
    if format == "azure-service-tags":
        return {tag["name"]: tag["properties"]["addressPrefixes"] for tag in content["values"]}
    if format == "aws-ip-ranges":
        services: dict[str, list[str]] = {}
        for list_key, key in (("prefixes", "ip_prefix"), ("ipv6_prefixes", "ipv6_prefix")):
            for item in content[list_key]:
                services.setdefault(item["service"], []).append(item[key])
        return services
    raise Refused(f"unknown format {format}")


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
