# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
from tools.report_sources import report

FRESH = {"state": "fresh", "fetched_at": "2027-01-05T06:00:00Z"}
KEPT = {"state": "kept", "fetched_at": "2027-01-04T06:00:00Z", "reason": "unreachable: no route"}
MISSING = {"state": "missing", "reason": "the list is empty"}


def test_report_names_refused_sources():
    text = report({"sources": {"one": FRESH, "two": KEPT, "three": MISSING}})
    assert "one" not in text.split()
    assert "- **two**: unreachable: no route. The ranges of 2027-01-04T06:00:00Z stay" in text
    assert "- **three**: the list is empty. There are no earlier ranges." in text


def test_report_is_empty_when_all_fresh():
    assert report({"sources": {"one": FRESH}}) == ""
