# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
"""The lists are made up in the layout of each provider. The real ones must not be copied here."""

import json

import pytest

from flowsignia.build import Refused, read_credit, read_ranges

GITHUB = {
    "verifiable_password_authentication": False,
    "web": ["198.51.100.0/24", "192.0.2.0/25"],
    "git": ["192.0.2.0/25", "2001:db8::/32"],
    "actions": ["203.0.113.0/24"],
    "importer": [],
}
AWS = {
    "syncToken": "1",
    "prefixes": [
        {"ip_prefix": "192.0.2.0/24", "region": "x", "service": "AMAZON"},
        {"ip_prefix": "198.51.100.0/24", "region": "x", "service": "S3"},
    ],
    "ipv6_prefixes": [{"ipv6_prefix": "2001:db8::/32", "region": "x", "service": "AMAZON"}],
}
GOOGLE = {"prefixes": [{"ipv4Prefix": "192.0.2.0/24"}, {"ipv6Prefix": "2001:db8::/32"}]}
AZURE = {
    "values": [
        {"name": "AzureCloud", "properties": {"addressPrefixes": ["192.0.2.0/24"]}},
        {"name": "Sql", "properties": {"addressPrefixes": ["198.51.100.0/24"]}},
    ]
}
DROP = (
    b'{"cidr":"198.51.100.0/24","sblid":"SBL1","rir":"x"}\n'
    b'{"cidr":"192.0.2.0/24","sblid":"SBL2","rir":"x"}\n'
    b'{"type":"metadata","timestamp":1798675200,"records":2,"copyright":"(c) 2027 Someone"}\n'
)
CUT_OFF = DROP.splitlines(keepends=True)[0]
SHORT = DROP.replace(b'"records":2', b'"records":3')


def read(format, select, *documents):
    return read_ranges(
        format,
        select,
        [text if isinstance(text, bytes) else json.dumps(text).encode() for text in documents],
    )


@pytest.mark.parametrize(
    ("format", "select", "documents", "expected"),
    [
        (
            "github-meta",
            ["web", "git"],
            [GITHUB],
            ["192.0.2.0/25", "198.51.100.0/24", "2001:db8::/32"],
        ),
        ("aws-ip-ranges", ["AMAZON"], [AWS], ["192.0.2.0/24", "2001:db8::/32"]),
        ("google-ipranges", [], [GOOGLE], ["192.0.2.0/24", "2001:db8::/32"]),
        ("azure-service-tags", ["Sql"], [AZURE], ["198.51.100.0/24"]),
        (
            "text",
            [],
            [b"192.0.2.0/24\n", b"2001:db8::/32"],
            ["192.0.2.0/24", "2001:db8::/32"],
        ),
        ("text", [], [b"192.0.2.1\n"], ["192.0.2.1/32"]),
        ("spamhaus-drop", [], [DROP], ["192.0.2.0/24", "198.51.100.0/24"]),
    ],
)
def test_format_is_read(format, select, documents, expected):
    assert read(format, select, *documents) == expected


HTML = b"<!DOCTYPE html><html><body>Please sign in</body></html>"


@pytest.mark.parametrize(
    ("format", "select", "document", "words"),
    [
        ("github-meta", ["web", "nothing"], GITHUB, "has no nothing"),
        ("aws-ip-ranges", ["AMAZON", "NOTHING"], AWS, "has no NOTHING"),
        ("azure-service-tags", ["Nothing"], AZURE, "has no Nothing"),
        ("github-meta", ["web"], HTML, "unreadable"),
        ("google-ipranges", [], HTML, "unreadable"),
        ("text", [], HTML, "unreadable"),
        ("google-ipranges", [], {"message": "rate limit exceeded"}, "unreadable"),
        ("google-ipranges", [], ["192.0.2.0/24"], "unreadable"),
        ("aws-ip-ranges", ["AMAZON"], {"prefixes": [{}], "ipv6_prefixes": []}, "unreadable"),
        ("github-meta", ["verifiable_password_authentication"], GITHUB, "unreadable"),
        ("github-meta", ["importer"], GITHUB, "empty"),
        ("text", [], b"\n", "empty"),
        ("text", [], b"192.0.2.1/24", "unreadable"),
        ("text", [], b"\xff\xfe", "unreadable"),
        ("spamhaus-drop", [], CUT_OFF, "incomplete"),
        ("spamhaus-drop", [], SHORT, "incomplete"),
        ("spamhaus-drop", [], HTML, "unreadable"),
        ("spamhaus-drop", [], b"", "unreadable"),
    ],
)
def test_bad_list_is_refused(format, select, document, words):
    with pytest.raises(Refused, match=words):
        read(format, select, document)


NEXT_DAY = DROP.replace(b"1798675200", b"1798761600")


@pytest.mark.parametrize(
    ("format", "documents", "expected"),
    [
        ("spamhaus-drop", [DROP], "(c) 2027 Someone, 2026-12-31T00:00:00Z"),
        ("spamhaus-drop", [DROP, DROP], "(c) 2027 Someone, 2026-12-31T00:00:00Z"),
        (
            "spamhaus-drop",
            [DROP, NEXT_DAY],
            "(c) 2027 Someone, 2026-12-31T00:00:00Z; (c) 2027 Someone, 2027-01-01T00:00:00Z",
        ),
        ("text", [b"192.0.2.1\n"], None),
    ],
)
def test_credit_is_the_copyright_and_date_of_every_document(format, documents, expected):
    assert read_credit(format, documents) == expected


@pytest.mark.parametrize("key", [b"timestamp", b"copyright"])
def test_list_without_its_copyright_or_date_is_refused(key):
    with pytest.raises(Refused, match="unreadable"):
        read_credit("spamhaus-drop", [DROP.replace(key, b"other")])
