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
ANSWERS = ("application", "src_network", "dst_network")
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


def compile_cases(root: Path, catalogue: dict) -> dict:
    """Return the test cases below `root`, or raise `Invalid` with every problem.

    `rules` holds a small catalogue of its own. The cases of `catalogue` belong to `catalogue`.
    """
    rules = yaml.safe_load((root / "cases/rules.yaml").read_text())
    problems = [
        f"cases/rules.yaml: {error.message}"
        for error in Draft202012Validator(SCHEMA).iter_errors(rules["catalogue"])
    ]
    cases = []
    for path in sorted((root / "cases/catalogue").glob("*.yaml")):
        for case in yaml.safe_load(path.read_text()):
            for source in set(case.get("requires", [])) - set(catalogue["sources"]):
                problems.append(
                    f"cases/catalogue/{path.name}: {case['name']}: unknown source {source}"
                )
            cases.append(_with_all_answers(case))

    answers = {side: {_id(case, side) for case in cases} for side in ANSWERS}
    expected = {
        "applications": answers["application"],
        "networks": answers["src_network"] | answers["dst_network"],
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
    return {**case, "expect": {side: case["expect"].get(side) for side in ANSWERS}}


def _id(case: dict, side: str) -> str | None:
    answer = case["expect"][side]
    return answer and answer["id"]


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
