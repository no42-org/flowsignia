# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
"""Add the address ranges that providers publish to a Flowsignia release."""

import argparse
import contextlib
import copy
import datetime
import http.client
import json
import os
import re
import sys
import threading
import urllib.request
from collections.abc import Callable
from ipaddress import IPv4Network, IPv6Network, ip_network
from pathlib import Path

FORMAT_MAJOR = "1"
SILENCE_SECONDS = 30
DOWNLOAD_SECONDS = 120
LARGEST_LIST = 64 * 1024 * 1024
TIME = "%Y-%m-%dT%H:%M:%SZ"
# Microsoft publishes its list under a new name each week and links to it from a fixed page.
LIST_ON_PAGE = re.compile(r"https://download\.microsoft\.com/[^\"\s]+\.json")
WIDEST = {4: 8, 6: 16}
PRIVATE = [
    ip_network(prefix)
    for prefix in (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "224.0.0.0/3",
        "::/8",
        "fc00::/7",
        "fe80::/10",
        "ff00::/8",
    )
]


class Refused(Exception):
    """A provider's list cannot be used. The text says why."""


def read_ranges(format: str, select: list[str], documents: list[bytes]) -> list[str]:
    """Return the prefixes of a provider's list, sorted and without repeats.

    `select` names the parts of the list to take. It is empty for a format without parts.
    Raises `Refused` when a document or a selected part is unreadable, missing or empty.
    """
    networks = set()
    with _refusing_unreadable():
        for document in documents:
            parts = _parts(format, document)
            for name in select or [""]:
                if name not in parts:
                    raise Refused(f"the list has no {name}")
                if parts[name] == []:
                    raise Refused("the list is empty")
                networks |= {ip_network(str.strip(prefix)) for prefix in parts[name]}
    return [str(network) for network in sorted(networks, key=lambda n: (n.version, n))]


def read_credit(format: str, documents: list[bytes]) -> str | None:
    """Return the copyright and date that must stay with a provider's list.

    None when the format does not have them. Raises `Refused` when a document lacks them.
    """
    if format != "spamhaus-drop":
        return None
    credits = []
    with _refusing_unreadable():
        for document in documents:
            _, metadata = _drop_list(document)
            date = datetime.datetime.fromtimestamp(metadata["timestamp"], datetime.UTC)
            credits.append(f"{metadata['copyright']}, {date.strftime(TIME)}")
    return "; ".join(dict.fromkeys(credits))


@contextlib.contextmanager
def _refusing_unreadable():
    """Turn the errors that a document in an unexpected layout causes into `Refused`."""
    try:
        yield
    except (ValueError, LookupError, TypeError, AttributeError, OverflowError) as error:
        raise Refused(f"the list is unreadable: {error!r:.200}") from error


def _parts(format: str, document: bytes) -> dict[str, list[str]]:
    """Return the prefixes of a list by the name of their part, "" when it has no parts."""
    if format == "text":
        return {"": document.decode().split()}
    if format == "spamhaus-drop":
        items, _ = _drop_list(document)
        return {"": [item["cidr"] for item in items]}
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


def _drop_list(document: bytes) -> tuple[list[dict], dict]:
    """Return the items of a Spamhaus DROP list, and the line that describes the list."""
    *items, metadata = map(json.loads, document.splitlines())
    # A download that was cut off still has valid lines. Only the count shows it.
    if metadata.get("records") != len(items):
        raise Refused("the list is incomplete")
    return items, metadata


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


def complete(
    catalogue: dict,
    previous: dict | None,
    fetch: Callable[[dict], list[bytes]],
    accept: set[str],
    now: str,
) -> dict:
    """Return the catalogue with the ranges of every source filled in.

    A list that is unusable or suspicious is refused. Its source then keeps the ranges of
    `previous`, an earlier result of this function. A suspicious list of a source in `accept` is
    taken. Each source of the result says which ranges are in use, from when, and what was refused.
    Its `credit` is the one that came with these ranges, when the list has its own.
    """
    result = copy.deepcopy(catalogue)
    result["complete"] = True
    # A source that an item leaves out goes first, because its prefixes must be known by then.
    order = sorted(result["sources"], key=lambda id: (_leaves_out(_items_of(result, id)), id))
    for id in order:
        source, items = result["sources"][id], _items_of(result, id)
        old = {_part(item): item.get("prefixes", []) for item in _items_of(previous, id)}
        known_conflicts = conflicts(result)
        reason, usable, credit = None, True, None
        try:
            documents = fetch(source)
            credit = read_credit(source["format"], documents)
            for item in items:
                left_out = {
                    prefix
                    for other in _items_of(result, item.get("except"))
                    for prefix in other["prefixes"]
                }
                ranges = read_ranges(source["format"], item.get("select", []), documents)
                item["prefixes"] = [prefix for prefix in ranges if prefix not in left_out]
            repeats = [text for text in conflicts(result) if text not in known_conflicts]
            reason = _suspicion(items, old) or next(iter(repeats), None)
        except Refused as error:
            reason, usable = str(error), False
        if reason is None or (usable and id in accept):
            source.update(state="fresh", fetched_at=now)
            if credit:
                source["credit"] = credit
            continue
        for item in items:
            item["prefixes"] = old.get(_part(item), [])
        source.update(state="missing", reason=reason)
        if any(item["prefixes"] for item in items):
            earlier = previous["sources"][id]
            source.update(state="kept", fetched_at=earlier["fetched_at"])
            if "credit" in earlier:
                source["credit"] = earlier["credit"]
    return result


def _leaves_out(items: list[dict]) -> bool:
    return any("except" in item for item in items)


def _items_of(catalogue: dict | None, source: str | None) -> list[dict]:
    """Return the address items that take their prefixes from a source."""
    return [
        item
        for folder in ("applications", "networks", "listings")
        for entry in (catalogue or {}).get(folder, [])
        for item in entry.get("match", {}).get("addresses", [])
        if "source" in item and item["source"] == source
    ]


def _part(item: dict) -> tuple:
    return (*item.get("select", []), item.get("except"))


def _suspicion(items: list[dict], old: dict[tuple, list[str]]) -> str | None:
    """Return why the new prefixes of these items should not be trusted, or None."""
    for item in items:
        before = len(old.get(_part(item), []))
        if len(item["prefixes"]) * 2 < before:
            return f"less than half of the previous size: {len(item['prefixes'])} of {before}"
        for network in map(ip_network, item["prefixes"]):
            if reason := unfit(network):
                return reason
    return None


def unfit(network: IPv4Network | IPv6Network) -> str | None:
    """Return why a prefix cannot belong to a public service, or None."""
    if network.prefixlen < WIDEST[network.version]:
        return f"too wide: {network}"
    if any(network.version == p.version and network.overlaps(p) for p in PRIVATE):
        return f"a private range: {network}"
    return None


def fetch(source: dict) -> list[bytes]:
    """Download the documents of a source, or raise `Refused`."""
    if "page" in source:
        link = LIST_ON_PAGE.search(_download(source["page"]).decode(errors="replace"))
        if not link:
            raise Refused(f"no link to the list on {source['page']}")
        return [_download(link[0])]
    return [_download(url) for url in source["urls"]]


def is_secure(url: str) -> bool:
    return url.startswith("https://")


class _SecureRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, url):
        _refuse_insecure(url)
        return super().redirect_request(request, file, code, message, headers, url)


def _refuse_insecure(url: str) -> None:
    if not is_secure(url):
        raise Refused(f"not https: {url}")


def _download(url: str) -> bytes:
    # The timeout of a socket starts again with every byte.
    # Only a thread can be given up as a whole.
    outcome: list[bytes | Refused] = []

    def work():
        try:
            outcome.append(_request(url))
        except Refused as error:
            outcome.append(error)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(DOWNLOAD_SECONDS)
    if not outcome:
        raise Refused(f"unreachable: {url}: longer than {DOWNLOAD_SECONDS} seconds")
    if isinstance(outcome[0], Refused):
        raise outcome[0]
    return outcome[0]


def _request(url: str) -> bytes:
    _refuse_insecure(url)
    request = urllib.request.Request(url, headers={"User-Agent": "flowsignia-build"})
    try:
        opener = urllib.request.build_opener(_SecureRedirects)
        with opener.open(request, timeout=SILENCE_SECONDS) as response:
            content = response.read(LARGEST_LIST + 1)
            # A read with a limit does not complain when the connection ends too early.
            missing = response.length
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise Refused(f"unreachable: {url}: {error}") from error
    if len(content) > LARGEST_LIST:
        raise Refused(f"larger than {LARGEST_LIST} bytes: {url}")
    if missing:
        raise Refused(f"cut off: {url}: {missing} bytes are missing")
    return content


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="flowsignia-build",
        description=__doc__,
        epilog="Exit status: 0 when every list is fresh, 1 when a list was refused and the output "
        "was still written, 2 when nothing was written.",
    )
    parser.add_argument("catalogue", type=Path, help="catalogue.json of a release")
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument(
        "--previous",
        type=Path,
        help="an earlier output, whose ranges stay in use when a list is refused "
        "(default: the output file, when it exists)",
    )
    parser.add_argument(
        "--accept",
        action="append",
        default=[],
        metavar="SOURCE",
        help="take the new list of this source although it looks suspicious; can be repeated",
    )
    args = parser.parse_args(argv)
    if args.previous is None and args.output.exists():
        args.previous = args.output
    try:
        catalogue = _read(args.catalogue)
        previous = args.previous and _read(args.previous)
        unknown = set(args.accept) - set(catalogue["sources"])
        if unknown:
            raise ValueError(f"unknown source: {', '.join(sorted(unknown))}")
        now = datetime.datetime.now(datetime.UTC).strftime(TIME)
        result = complete(catalogue, previous, fetch, set(args.accept), now)
        _write(args.output, result)
    except (OSError, ValueError) as error:
        print(f"nothing written: {error}", file=sys.stderr)
        return 2
    for id, source in sorted(result["sources"].items()):
        count = sum(len(item["prefixes"]) for item in _items_of(result, id))
        reason = f", {source['reason']}" if "reason" in source else ""
        print(f"{id}: {source['state']}, {count} prefixes{reason}", file=sys.stderr)
    return int(any(source["state"] != "fresh" for source in result["sources"].values()))


def _read(path: Path) -> dict:
    catalogue = json.loads(path.read_text())
    version = catalogue.get("format_version", "") if isinstance(catalogue, dict) else ""
    if version.split(".")[0] != FORMAT_MAJOR:
        raise ValueError(f"{path} is not a catalogue of format {FORMAT_MAJOR}")
    if missing := {"applications", "networks", "sources"} - set(catalogue):
        raise ValueError(f"{path} is not a catalogue: it has no {', '.join(sorted(missing))}")
    return catalogue


def _write(path: Path, catalogue: dict) -> None:
    """Replace the file in one step, so a reader never sees half of it."""
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        temporary.write_text(json.dumps(catalogue, indent=1) + "\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
