# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
"""Check the YAML entries and write them as one catalogue."""

import argparse
import ipaddress
import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from flowsignia.build import conflicts

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schema/catalogue.schema.json").read_text())
FORMAT_VERSION = "1.0.0"
FORMATS_WITH_SELECT = {"github-meta", "aws-ip-ranges", "azure-service-tags"}


class Invalid(Exception):
    """The entries break the format. `problems` holds one line per mistake."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


def compile_catalogue(root: Path, release: str) -> dict:
    """Return the catalogue of all entries below `root`, or raise `Invalid` with every problem."""
    problems: list[str] = []
    categories = yaml.safe_load((root / "categories.yaml").read_text())
    applications = _load(root, "applications", "application", problems)
    networks = _load(root, "networks", "network", problems)
    sources = _load(root, "sources", "source", problems)

    for id, entry in applications.items():
        if entry["category"] not in categories:
            problems.append(f"applications/{id}.yaml: unknown category {entry['category']!r}")
    for folder, entries in (("applications", applications), ("networks", networks)):
        for id, entry in entries.items():
            path = f"{folder}/{id}.yaml"
            if entry.get("replaced_by", id) not in entries:
                problems.append(f"{path}: replaced_by names no entry: {entry['replaced_by']}")
            for item in entry.get("match", {}).get("addresses", []):
                problems += [f"{path}: {text}" for text in _address_problems(item, sources)]
            if entry.get("retired"):
                entry.pop("match", None)

    catalogue = {
        "format_version": FORMAT_VERSION,
        "release": release,
        "complete": False,
        "applications": list(applications.values()),
        "networks": list(networks.values()),
        "sources": sources,
    }
    problems += conflicts(catalogue)
    if problems:
        raise Invalid(problems)
    return catalogue


def _load(root: Path, folder: str, kind: str, problems: list[str]) -> dict[str, dict]:
    """Return the entries of one folder that fit the schema, by ID and sorted."""
    schema = {"$ref": f"#/$defs/{kind}", "$defs": SCHEMA["$defs"]}
    entries = {}
    for path in sorted((root / folder).glob("*.yaml")):
        name = f"{folder}/{path.name}"
        try:
            entry = yaml.safe_load(path.read_text())
        except yaml.YAMLError as error:
            problems.append(f"{name}: not valid YAML: {error}")
            continue
        if not isinstance(entry, dict) or entry.get("id") != path.stem:
            problems.append(f"{name}: the id does not match the file name")
            continue
        if kind == "source":
            del entry["id"]
        errors = list(Draft202012Validator(schema).iter_errors(entry))
        for error in errors:
            where = ".".join(str(part) for part in error.absolute_path)
            problems.append(
                f"{name}: {where}: {error.message}" if where else f"{name}: {error.message}"
            )
        if not errors:
            entries[path.stem] = entry
    return entries


def _address_problems(item: dict, sources: dict) -> list[str]:
    if "source" not in item:
        return [
            f"{prefix} is not a network address, or not in its shortest form"
            for prefix in item["prefixes"]
            if not _is_network(prefix)
        ]
    problems = []
    if "prefixes" in item:
        problems.append("must not list the prefixes of a source")
    if item["source"] not in sources:
        return [*problems, f"unknown source {item['source']}"]
    takes_select = sources[item["source"]]["format"] in FORMATS_WITH_SELECT
    if takes_select and "select" not in item:
        problems.append(f"source {item['source']} needs a select")
    if not takes_select and "select" in item:
        problems.append(f"source {item['source']} takes no select")
    return problems


def _is_network(prefix: str) -> bool:
    try:
        return str(ipaddress.ip_network(prefix)) == prefix
    except ValueError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", default="0.0.0")
    parser.add_argument("--out", type=Path, help="write the files into this folder")
    args = parser.parse_args()
    try:
        catalogue = compile_catalogue(ROOT, args.release)
    except Invalid as error:
        print(error, file=sys.stderr)
        return 1
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "catalogue.json").write_text(json.dumps(catalogue, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
