# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
import copy
from pathlib import Path

import pytest
import yaml

from tools.compile import Invalid, compile_catalogue

ROOT = Path(__file__).parent.parent
REFERENCE = "https://example.org/hosts"


def application(id, **match):
    return {"id": id, "name": id.title(), "category": "messaging", "match": match}


def hostnames(*names):
    return [{"names": list(names), "reference": REFERENCE}]


def prefixes(*nets, **more):
    return [{"prefixes": list(nets), "reference": REFERENCE, **more}]


TREE = {
    "categories.yaml": ["messaging"],
    "applications/alpha.yaml": application("alpha", hostnames=hostnames("alpha.example")),
    "applications/beta.yaml": application(
        "beta", hostnames=hostnames("beta.example"), addresses=prefixes("192.0.2.0/24")
    ),
    "networks/north.yaml": {
        "id": "north",
        "name": "North",
        "kind": "cloud",
        "match": {
            "addresses": [{"source": "north-list", "select": ["web"]}],
            "asns": [{"numbers": [64496], "reference": REFERENCE}],
        },
    },
    "listings/bad.yaml": {
        "id": "bad",
        "name": "Bad",
        "kind": "malicious",
        "match": {"addresses": prefixes("192.0.2.0/24")},
    },
    "sources/north-list.yaml": {
        "id": "north-list",
        "format": "github-meta",
        "urls": ["https://example.org/list"],
        "terms": "https://example.org/terms",
    },
}


@pytest.fixture
def tree():
    return copy.deepcopy(TREE)


@pytest.fixture
def build(tmp_path):
    def build(files):
        for name, content in files.items():
            path = tmp_path / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(content if isinstance(content, str) else yaml.safe_dump(content))
        return compile_catalogue(tmp_path, "2027.1.5")

    return build


def test_examples_compile():
    catalogue = compile_catalogue(ROOT, "2027.1.5")
    assert catalogue["release"] == "2027.1.5"
    assert catalogue["complete"] is False
    assert "github" in [entry["id"] for entry in catalogue["applications"]]
    assert "meta" in [entry["id"] for entry in catalogue["networks"]]
    assert [entry["id"] for entry in catalogue["listings"]] == ["spamhaus-drop", "tor-exit"]


def test_entries_are_sorted_and_sources_are_keyed_by_id(tree, build):
    catalogue = build(tree)
    assert [entry["id"] for entry in catalogue["applications"]] == ["alpha", "beta"]
    assert catalogue["sources"]["north-list"]["format"] == "github-meta"


def refused(build, files):
    with pytest.raises(Invalid) as problem:
        build(files)
    return "\n".join(problem.value.problems)


ALPHA = "applications/alpha.yaml"
NORTH = "networks/north.yaml"
BAD = "listings/bad.yaml"
SOURCE = "sources/north-list.yaml"


@pytest.mark.parametrize(
    ("path", "change", "words"),
    [
        (ALPHA, lambda e: e.update(id="other"), "does not match the file name"),
        (ALPHA, lambda e: e.update(id="Git_Hub"), "id"),
        (ALPHA, lambda e: e.update(category="nonsense"), "unknown category"),
        (ALPHA, lambda e: e.update(colour="red"), "unexpected"),
        (ALPHA, lambda e: e.update(match={}), "match"),
        (ALPHA, lambda e: e.pop("match"), "match"),
        (ALPHA, lambda e: e["match"]["hostnames"][0].pop("reference"), "reference"),
        (ALPHA, lambda e: e["match"].update(hostnames=hostnames("Alpha.example")), "hostname"),
        (ALPHA, lambda e: e["match"].update(hostnames=hostnames(".alpha.example")), "hostname"),
        (ALPHA, lambda e: e["match"].update(addresses=prefixes("192.0.2.1/24")), "not a network"),
        (ALPHA, lambda e: e["match"].update(addresses=prefixes("0.0.0.0/0")), "too wide"),
        (ALPHA, lambda e: e["match"].update(addresses=prefixes("10.1.0.0/16")), "private"),
        (ALPHA, lambda e: e.update(replaced_by="nobody", retired=True), "replaced_by"),
        (NORTH, lambda e: e["match"].update(hostnames=hostnames("north.example")), "unexpected"),
        (
            NORTH,
            lambda e: e["match"]["addresses"][0].update(source="nowhere"),
            "unknown source",
        ),
        (NORTH, lambda e: e["match"]["addresses"][0].pop("select"), "select"),
        (
            NORTH,
            lambda e: e["match"]["addresses"][0].update({"except": "nowhere"}),
            "unknown source",
        ),
        (
            NORTH,
            lambda e: e["match"]["addresses"][0].update(prefixes=["192.0.2.0/24"]),
            "must not list the prefixes of a source",
        ),
        (BAD, lambda e: e.update(kind="cloud"), "cloud"),
        (
            BAD,
            lambda e: e["match"].update(asns=[{"numbers": [64496], "reference": REFERENCE}]),
            "unexpected",
        ),
        (
            BAD,
            lambda e: e["match"].update(addresses=[{"source": "nowhere"}]),
            "unknown source",
        ),
        (SOURCE, lambda e: e.update(format="google-ipranges"), "takes no select"),
        (SOURCE, lambda e: e.update(format="guess"), "format"),
        (SOURCE, lambda e: e.pop("urls"), "urls"),
        (SOURCE, lambda e: e.update(urls=["http://example.org/list"]), "https"),
    ],
)
def test_invalid_entry_is_refused(tree, build, path, change, words):
    change(tree[path])
    problems = refused(build, tree)
    assert words in problems
    assert path in problems or words == "takes no select"


def test_broken_yaml_is_refused(tree, build):
    tree[ALPHA] = "id: [alpha"
    assert ALPHA in refused(build, tree)


def test_repeated_key_is_refused(tree, build):
    tree[ALPHA] = yaml.safe_dump(tree[ALPHA]) + "name: Again\n"
    problems = refused(build, tree)
    assert ALPHA in problems
    assert "repeated key name" in problems


def test_file_with_another_ending_is_refused(tree, build):
    tree["applications/gamma.yml"] = application("gamma", hostnames=hostnames("gamma.example"))
    assert "applications/gamma.yml: the name must end in .yaml" in refused(build, tree)


def test_every_problem_is_reported(tree, build):
    tree[ALPHA]["category"] = "nonsense"
    tree["applications/beta.yaml"]["id"] = "other"
    problems = refused(build, tree)
    assert "unknown category" in problems
    assert "does not match the file name" in problems


@pytest.mark.parametrize(
    "evidence",
    [
        {"hostnames": hostnames("beta.example")},
        {"addresses": prefixes("192.0.2.0/24")},
        {"addresses": prefixes("192.0.2.0/24", ports=[{"protocol": "tcp", "port": 443}])},
        {"asns": [{"numbers": [64500], "reference": REFERENCE}]},
        {"vendor_ids": [{"vendor": "v", "engine": 13, "selector": 7, "reference": REFERENCE}]},
        {"vendor_ids": [{"vendor": "v", "name": "BETA", "reference": REFERENCE}]},
    ],
)
def test_evidence_shared_by_two_applications_is_refused(tree, build, evidence):
    tree["applications/beta.yaml"]["match"].update(
        asns=[{"numbers": [64500], "reference": REFERENCE}],
        vendor_ids=[
            {"vendor": "v", "engine": 13, "selector": 7, "reference": REFERENCE},
            {"vendor": "v", "name": "BETA", "reference": REFERENCE},
        ],
    )
    tree[ALPHA]["match"] = evidence
    problems = refused(build, tree)
    assert "also in" in problems
    assert "alpha" in problems
    assert "beta" in problems


def test_same_prefix_on_different_ports_is_allowed(tree, build):
    def on(port):
        return prefixes("198.51.100.0/24", ports=[{"protocol": "tcp", "port": port}])

    tree[ALPHA]["match"]["addresses"] = on(443)
    tree["applications/beta.yaml"]["match"]["addresses"] = on(8443)
    build(tree)


def test_retired_entry_frees_its_evidence(tree, build):
    tree[ALPHA].update(retired=True, replaced_by="beta")
    tree["applications/beta.yaml"]["match"]["hostnames"] = hostnames("alpha.example")
    alpha = build(tree)["applications"][0]
    assert alpha["retired"] is True
    assert "match" not in alpha


def test_application_and_network_may_share_an_id(tree, build):
    tree["networks/alpha.yaml"] = {
        "id": "alpha",
        "name": "Alpha",
        "kind": "content",
        "match": {"asns": [{"numbers": [64497], "reference": REFERENCE}]},
    }
    build(tree)
