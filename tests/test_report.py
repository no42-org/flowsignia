# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
from tools.report_sources import report

FRESH = {"state": "fresh", "fetched_at": "2027-01-05T06:00:00Z"}
KEPT = {"state": "kept", "fetched_at": "2027-01-04T06:00:00Z", "reason": "unreachable: no route"}
MISSING = {"state": "missing", "reason": "the list is empty"}


PASSED = '<testsuites><testsuite><testcase name="test_a"/></testsuite></testsuites>'
FAILED = """<testsuites><testsuite>
<testcase name="test_a"/>
<testcase name="test_catalogue_cases[a Tor exit]"><failure message="no"/></testcase>
<testcase name="test_b"><error message="no"/></testcase>
<testcase name="test_skipped"><skipped/></testcase>
</testsuite></testsuites>"""


def test_report_names_refused_sources():
    text = report({"sources": {"one": FRESH, "two": KEPT, "three": MISSING}}, PASSED)
    assert "one" not in text.split()
    assert "- **two**: unreachable: no route. The ranges of 2027-01-04T06:00:00Z stay" in text
    assert "- **three**: the list is empty. There are no earlier ranges." in text
    assert "test" not in text


def test_report_names_failed_tests_although_every_source_is_fresh():
    text = report({"sources": {"one": FRESH}}, FAILED)
    assert "- `test_catalogue_cases[a Tor exit]`\n" in text
    assert "- `test_b`\n" in text
    assert "test_a" not in text
    assert "test_skipped" not in text
    assert "has left its list" in text


def test_report_is_empty_when_all_is_well():
    assert report({"sources": {"one": FRESH}}, PASSED) == ""
