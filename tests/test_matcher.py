# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from tests.matcher import match
from tools.compile import SCHEMA, Invalid, compile_cases, compile_catalogue

ROOT = Path(__file__).parent.parent
RELEASE = compile_catalogue(ROOT, "0.0.0")
CASES = compile_cases(ROOT, RELEASE)
# make check-sources points this at a complete catalogue.
CATALOGUE = (
    json.loads(Path(os.environ["CATALOGUE"]).read_text()) if "CATALOGUE" in os.environ else RELEASE
)


@pytest.mark.parametrize("case", CASES["rules"]["cases"], ids=lambda case: case["name"])
def test_rule_cases(case):
    assert match(CASES["rules"]["catalogue"], case["flow"]) == case["expect"]


@pytest.mark.parametrize("case", CASES["catalogue"]["cases"], ids=lambda case: case["name"])
def test_catalogue_cases(case):
    if case.get("requires") and not CATALOGUE["complete"]:
        pytest.skip("needs a complete catalogue")
    assert match(CATALOGUE, case["flow"]) == case["expect"]


def test_catalogue_fits_the_schema():
    assert list(Draft202012Validator(SCHEMA).iter_errors(CATALOGUE)) == []


@pytest.fixture
def cases(tmp_path):
    (tmp_path / "cases/catalogue").mkdir(parents=True)
    (tmp_path / "cases/rules.yaml").write_text((ROOT / "cases/rules.yaml").read_text())
    for path in (ROOT / "cases/catalogue").glob("*.yaml"):
        (tmp_path / "cases/catalogue" / path.name).write_text(path.read_text())
    return tmp_path


def test_every_active_entry_has_a_case(cases):
    (cases / "cases/catalogue/meta.yaml").unlink()
    with pytest.raises(Invalid, match="networks/meta.yaml: no case expects it"):
        compile_cases(cases, RELEASE)


def test_every_active_listing_has_a_case(cases):
    (cases / "cases/catalogue/tor-exit.yaml").unlink()
    with pytest.raises(Invalid, match="listings/tor-exit.yaml: no case expects it"):
        compile_cases(cases, RELEASE)


def test_unknown_required_source_is_refused(cases):
    path = cases / "cases/catalogue/github.yaml"
    path.write_text(path.read_text().replace("[github-meta]", "[nowhere]"))
    with pytest.raises(Invalid, match="cases/catalogue/github.yaml: .* unknown source nowhere"):
        compile_cases(cases, RELEASE)


@pytest.mark.parametrize(
    ("old", "new", "words"),
    [
        ("{id: github, evidence: hostname}}", "{id: github, evidence: hostname}", "not valid YAML"),
        ("expect:", "expected:", "'expect' is a required property"),
        ("{id: github, evidence: hostname}", "github", "'github' is not of type"),
        ("evidence: hostname", "evidence: luck", "'luck' is not one of"),
        ("dst_addr", "dst_address", "'dst_addr' is a required property"),
    ],
)
def test_mistake_in_a_case_names_the_file(cases, old, new, words):
    path = cases / "cases/catalogue/github.yaml"
    path.write_text(path.read_text().replace(old, new, 1))
    with pytest.raises(Invalid) as problem:
        compile_cases(cases, RELEASE)
    assert "cases/catalogue/github.yaml: " in str(problem.value)
    assert words in str(problem.value)


def test_empty_case_file_is_refused(cases):
    (cases / "cases/catalogue/github.yaml").write_text("")
    with pytest.raises(Invalid, match="cases/catalogue/github.yaml: "):
        compile_cases(cases, RELEASE)
