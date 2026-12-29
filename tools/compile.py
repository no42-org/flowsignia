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

from flowsignia.build import conflicts, unfit

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schema/catalogue.schema.json").read_text())
FORMAT_VERSION = "1.1.0"
NO_ANSWERS = {
    "application": None,
    "src_network": None,
    "dst_network": None,
    "src_listings": [],
    "dst_listings": [],
}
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
    listings = _load(root, "listings", "listing", problems)
    sources = _load(root, "sources", "source", problems)

    for id, entry in applications.items():
        if entry["category"] not in categories:
            problems.append(f"applications/{id}.yaml: unknown category {entry['category']!r}")
    for folder, entries in (
        ("applications", applications),
        ("networks", networks),
        ("listings", listings),
    ):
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
        "listings": list(listings.values()),
        "sources": sources,
    }
    problems += conflicts(catalogue)
    if problems:
        raise Invalid(problems)
    return catalogue


def compile_cases(root: Path, catalogue: dict) -> dict:
    """Return the test cases below `root`, or raise `Invalid` with every problem.

    `rules` holds a small catalogue of its own. The cases of `catalogue` belong to `catalogue`.
    """
    problems: list[str] = []
    rules = _read(root, "cases/rules.yaml", problems)
    rules = rules if isinstance(rules, dict) else {}
    problems += _misfits("cases/rules.yaml: catalogue", rules.get("catalogue"), "")
    problems += _misfits("cases/rules.yaml: cases", rules.get("cases"), "#/$defs/cases")
    cases = []
    for path in _files(root, "cases/catalogue", problems):
        content = _read(root, path, problems)
        misfits = _misfits(path, content, "#/$defs/cases")
        problems += misfits
        for case in [] if misfits else content:
            for source in set(case.get("requires", [])) - set(catalogue["sources"]):
                problems.append(f"{path}: {case['name']}: unknown source {source}")
            cases.append(_with_all_answers(case))

    expected = {
        "applications": _expected_ids(cases, "application"),
        "networks": _expected_ids(cases, "src_network", "dst_network"),
        "listings": _expected_ids(cases, "src_listings", "dst_listings"),
    }
    for folder, ids in expected.items():
        for entry in catalogue[folder]:
            if not entry.get("retired") and entry["id"] not in ids:
                problems.append(f"{folder}/{entry['id']}.yaml: no case expects it")
    if problems:
        raise Invalid(problems)
    return {
        "format_version": FORMAT_VERSION,
        "rules": {
            "catalogue": rules["catalogue"],
            "cases": [_with_all_answers(case) for case in rules["cases"]],
        },
        "catalogue": {"cases": cases},
    }


def _with_all_answers(case: dict) -> dict:
    """Spell out the answers a case leaves away, which mean that nothing matches."""
    return {**case, "expect": {**NO_ANSWERS, **case["expect"]}}


def _expected_ids(cases: list[dict], *parts: str) -> set[str]:
    """Return the IDs that any case expects in these parts of the answer."""
    ids = set()
    for case in cases:
        for part in parts:
            answer = case["expect"][part] or []
            ids |= {answer["id"]} if isinstance(answer, dict) else set(answer)
    return ids


class _Loader(yaml.SafeLoader):
    """Refuses a repeated key, of which YAML would silently drop all but the last."""

    def construct_mapping(self, node, deep=False):
        keys = [self.construct_object(key, deep=True) for key, _ in node.value]
        for key in keys:
            if keys.count(key) > 1:
                raise yaml.YAMLError(f"repeated key {key}")
        return super().construct_mapping(node, deep)


def _read(root: Path, path: str, problems: list[str]) -> object:
    """Return the content of a YAML file, or None after adding to `problems`."""
    try:
        return yaml.load((root / path).read_text(), _Loader)
    except yaml.YAMLError as error:
        problems.append(f"{path}: not valid YAML: {error}")
        return None


def _files(root: Path, folder: str, problems: list[str]) -> list[str]:
    paths = sorted(path for path in (root / folder).iterdir() if not path.name.startswith("."))
    problems += [
        f"{folder}/{path.name}: the name must end in .yaml"
        for path in paths
        if path.suffix != ".yaml"
    ]
    return [f"{folder}/{path.name}" for path in paths if path.suffix == ".yaml"]


def _misfits(name: str, content: object, part: str) -> list[str]:
    """Return one line per mistake against a part of the schema, such as `#/$defs/case`."""
    schema = {"$ref": part, "$defs": SCHEMA["$defs"]} if part else SCHEMA
    lines = []
    for error in Draft202012Validator(schema).iter_errors(content):
        where = ".".join(str(step) for step in error.absolute_path)
        lines.append(f"{name}: {where}: {error.message}" if where else f"{name}: {error.message}")
    return lines


def _load(root: Path, folder: str, kind: str, problems: list[str]) -> dict[str, dict]:
    """Return the entries of one folder that fit the schema, by ID and sorted."""
    entries = {}
    for path in _files(root, folder, problems):
        known = len(problems)
        entry = _read(root, path, problems)
        if len(problems) > known:
            continue
        id = Path(path).stem
        if not isinstance(entry, dict) or entry.get("id") != id:
            problems.append(f"{path}: the id does not match the file name")
            continue
        if kind == "source":
            del entry["id"]
        misfits = _misfits(path, entry, f"#/$defs/{kind}")
        problems += misfits
        if not misfits:
            entries[id] = entry
    return entries


def _address_problems(item: dict, sources: dict) -> list[str]:
    if "source" not in item:
        return [problem for prefix in item["prefixes"] if (problem := _prefix_problem(prefix))]
    problems = []
    if "prefixes" in item:
        problems.append("must not list the prefixes of a source")
    unknown = {item["source"], item.get("except", item["source"])} - set(sources)
    if unknown:
        return [*problems, f"unknown source {', '.join(sorted(unknown))}"]
    takes_select = sources[item["source"]]["format"] in FORMATS_WITH_SELECT
    if takes_select and "select" not in item:
        problems.append(f"source {item['source']} needs a select")
    if not takes_select and "select" in item:
        problems.append(f"source {item['source']} takes no select")
    return problems


def _prefix_problem(prefix: str) -> str | None:
    try:
        network = ipaddress.ip_network(prefix)
    except ValueError:
        return f"{prefix} is not a network address"
    if str(network) != prefix:
        return f"{prefix} is not in its shortest form, {network}"
    return unfit(network)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", default="0.0.0")
    parser.add_argument("--out", type=Path, help="write the files into this folder")
    args = parser.parse_args()
    try:
        catalogue = compile_catalogue(ROOT, args.release)
        cases = compile_cases(ROOT, catalogue)
    except Invalid as error:
        print(error, file=sys.stderr)
        return 1
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for name, content in (("catalogue", catalogue), ("test-cases", cases)):
            (args.out / f"{name}.json").write_text(json.dumps(content, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
