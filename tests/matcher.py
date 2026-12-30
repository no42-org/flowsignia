# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
"""The matching rules of docs/format.md, written for clarity. A collector needs something faster."""

from ipaddress import ip_address, ip_network

PROTOCOLS = {6: "tcp", 17: "udp"}


def match(catalogue: dict, flow: dict) -> dict:
    """Return the application of a flow, and the network and listings of each side.

    The application and the networks come with their evidence. Listings are sorted IDs.
    """
    return {
        "application": _decide(
            catalogue["applications"],
            [
                ("hostname", lambda evidence: _by_hostname(evidence, flow)),
                ("vendor_id", lambda evidence: _by_vendor_id(evidence, flow)),
                ("address", lambda evidence: _by_address(evidence, flow, ("src", "dst"))),
                ("asn", lambda evidence: _by_asn(evidence, flow, ("src", "dst"))),
            ],
        ),
        "src_network": _network(catalogue, flow, "src"),
        "dst_network": _network(catalogue, flow, "dst"),
        "src_listings": _listings(catalogue, flow, "src"),
        "dst_listings": _listings(catalogue, flow, "dst"),
    }


def _network(catalogue: dict, flow: dict, side: str) -> dict | None:
    return _decide(
        catalogue["networks"],
        [
            ("address", lambda evidence: _by_address(evidence, flow, (side,))),
            ("asn", lambda evidence: _by_asn(evidence, flow, (side,))),
        ],
    )


def _listings(catalogue: dict, flow: dict, side: str) -> list[str]:
    """Return every listing that has the address. Unlike a network, none wins over another."""
    return sorted(
        entry["id"]
        for entry in catalogue.get("listings", [])
        if _by_address(entry.get("match", {}), flow, (side,))
    )


def _decide(entries: list[dict], rules: list[tuple]) -> dict | None:
    """Apply the rules in order. The first one that matches any entry decides, even with a tie.

    A rule returns how closely an entry matches. 0 means not at all.
    """
    for evidence, closeness in rules:
        scores = {entry["id"]: closeness(entry.get("match", {})) for entry in entries}
        best = max(scores.values(), default=0)
        if best:
            winners = [id for id, score in scores.items() if score == best]
            return {"id": winners[0], "evidence": evidence} if len(winners) == 1 else None
    return None


def _by_hostname(evidence: dict, flow: dict) -> int:
    hostname = "." + flow.get("hostname", "").lower().rstrip(".")
    names = [name for item in evidence.get("hostnames", []) for name in item["names"]]
    return max((len(name) for name in names if hostname.endswith("." + name)), default=0)


def _by_vendor_id(evidence: dict, flow: dict) -> int:
    known = [
        {key: value for key, value in item.items() if key != "reference"}
        for item in evidence.get("vendor_ids", [])
    ]
    return int(flow.get("vendor_id") in known)


def _by_address(evidence: dict, flow: dict, sides: tuple) -> int:
    closest = 0
    for side in sides:
        address = ip_address(flow[f"{side}_addr"])
        address = getattr(address, "ipv4_mapped", None) or address
        port = {"protocol": PROTOCOLS.get(flow["protocol"]), "port": flow[f"{side}_port"]}
        for item in evidence.get("addresses", []):
            if port not in item.get("ports", [port]):
                continue
            for network in map(ip_network, item.get("prefixes", [])):
                if address in network:
                    closest = max(closest, network.prefixlen)
    return closest


def _by_asn(evidence: dict, flow: dict, sides: tuple) -> int:
    numbers = [number for item in evidence.get("asns", []) for number in item["numbers"]]
    return int(any(flow.get(f"{side}_asn") in numbers for side in sides))
