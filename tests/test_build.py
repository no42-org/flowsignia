# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
import copy
import http.server
import json
import threading
import time

import pytest

from flowsignia import build
from flowsignia.build import Refused, complete, fetch, main

NOW = "2027-01-05T06:00:00Z"
EARLIER = "2027-01-04T06:00:00Z"


def application(id, *addresses):
    return {"id": id, "name": id, "category": "messaging", "match": {"addresses": list(addresses)}}


def source(name):
    return {
        "format": "github-meta",
        "urls": [f"https://example.org/{name}"],
        "terms": "https://example.org/terms",
    }


CATALOGUE = {
    "format_version": "1.0.0",
    "release": "2027.1.5",
    "complete": False,
    "applications": [
        application("alpha", {"source": "one", "select": ["web"]}),
        application("beta", {"source": "two", "select": ["web"]}),
        application("fixed", {"prefixes": ["203.0.113.0/28"], "reference": "https://example.org/"}),
    ],
    "networks": [],
    "sources": {"one": source("one"), "two": source("two")},
}
OLD = [f"192.0.2.{n}/32" for n in range(4)]
TWO = ["198.51.100.0/24"]


def serve(**lists):
    """Return a fetch that knows these lists. An exception in place of a list is raised."""

    def fetch(source):
        content = lists[source["urls"][0].rsplit("/", 1)[1]]
        if isinstance(content, Exception):
            raise content
        return [content if isinstance(content, bytes) else json.dumps({"web": content}).encode()]

    return fetch


def run(one, previous=None, accept=(), catalogue=CATALOGUE, now=NOW):
    return complete(catalogue, previous, serve(one=one, two=TWO), set(accept), now)


def ranges(catalogue, position):
    return catalogue["applications"][position]["match"]["addresses"][0]["prefixes"]


@pytest.fixture
def previous():
    return run(OLD, now=EARLIER)


def test_fresh_lists_fill_the_prefixes():
    before = copy.deepcopy(CATALOGUE)
    done = run(OLD)
    assert done["complete"] is True
    assert ranges(done, 0) == OLD
    assert ranges(done, 1) == TWO
    assert done["sources"]["one"] == {**source("one"), "state": "fresh", "fetched_at": NOW}
    assert before == CATALOGUE


UNUSABLE = [
    (Refused("unreachable: no route"), "unreachable"),
    (b"<html>", "unreadable"),
]
SUSPICIOUS = [
    (OLD[:1], "less than half"),
    ([*OLD, "10.1.0.0/16"], "private"),
    ([*OLD, "fd00::/48"], "private"),
    ([*OLD, "64.0.0.0/7"], "wide"),
    ([*OLD, "2600::/15"], "wide"),
    ([*OLD, "203.0.113.0/28"], "203.0.113.0/28 is also in"),
]


@pytest.mark.parametrize(("one", "reason"), UNUSABLE + SUSPICIOUS)
def test_refused_source_keeps_previous_ranges_and_time(previous, one, reason):
    done = run(one, previous)
    state = done["sources"]["one"]
    assert ranges(done, 0) == OLD
    assert (state["state"], state["fetched_at"]) == ("kept", EARLIER)
    assert reason in state["reason"]


def test_half_of_the_previous_prefixes_is_enough(previous):
    done = run(OLD[:2], previous)
    assert ranges(done, 0) == OLD[:2]
    assert done["sources"]["one"]["state"] == "fresh"


def test_refused_source_without_previous_is_missing():
    done = run(Refused("unreachable"))
    assert ranges(done, 0) == []
    assert done["sources"]["one"]["state"] == "missing"
    assert "fetched_at" not in done["sources"]["one"]


def test_changed_select_does_not_reuse_previous_ranges(previous):
    catalogue = copy.deepcopy(CATALOGUE)
    catalogue["applications"][0]["match"]["addresses"][0]["select"] = ["git"]
    done = run(Refused("unreachable"), previous, catalogue=catalogue)
    assert ranges(done, 0) == []
    assert done["sources"]["one"]["state"] == "missing"


def test_kept_ranges_survive_a_second_refusal(previous):
    again = run(Refused("unreachable"), run(Refused("unreachable"), previous))
    assert ranges(again, 0) == OLD
    assert again["sources"]["one"]["fetched_at"] == EARLIER


def test_one_refused_source_does_not_stop_the_others(previous):
    done = run(Refused("unreachable"), previous)
    assert done["sources"]["two"]["state"] == "fresh"
    assert done["sources"]["two"]["fetched_at"] == NOW


@pytest.mark.parametrize("one", [one for one, _ in SUSPICIOUS])
def test_accept_takes_the_new_list(previous, one):
    done = run(one, previous, accept=["one"])
    assert set(ranges(done, 0)) == set(one)
    assert done["sources"]["one"]["state"] == "fresh"


def test_accepted_repeat_does_not_refuse_the_other_sources(previous):
    done = run([*OLD, "203.0.113.0/28"], previous, accept=["one"])
    assert done["sources"]["two"]["state"] == "fresh"


@pytest.mark.parametrize("one", [one for one, _ in UNUSABLE])
def test_accept_does_not_help_an_unusable_list(previous, one):
    done = run(one, previous, accept=["one"])
    assert ranges(done, 0) == OLD
    assert done["sources"]["one"]["state"] == "kept"


@pytest.mark.parametrize("two", [["192.0.2.1/32", *TWO], Refused("unreachable")])
def test_except_leaves_out_the_prefixes_of_another_source(two):
    catalogue = copy.deepcopy(CATALOGUE)
    catalogue["applications"][0]["match"]["addresses"][0]["except"] = "two"
    earlier = complete(catalogue, None, serve(one=OLD, two=["192.0.2.1/32", *TWO]), set(), EARLIER)
    done = complete(catalogue, earlier, serve(one=OLD, two=two), set(), NOW)
    assert ranges(done, 0) == [OLD[0], *OLD[2:]]
    assert done["sources"]["one"]["state"] == "fresh"


@pytest.fixture
def web(monkeypatch):
    """Serve a dict of path to answer on localhost, and let the tool use plain http for it."""
    pages = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            answer = pages.get(self.path)
            if isinstance(answer, str):
                self.send_response(302)
                self.send_header("Location", answer)
            else:
                self.send_response(200 if answer is not None else 404)
            if self.path == "/cut":
                self.send_header("Content-Length", str(len(answer) + 1))
            self.end_headers()
            if self.path == "/slow":
                for _ in range(40):
                    self.wfile.write(b" ")
                    time.sleep(0.05)
            if isinstance(answer, bytes):
                self.wfile.write(answer)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(build, "is_secure", lambda url: url.startswith((address, "https://")))
    yield address, pages
    server.shutdown()
    server.server_close()


def test_fetch_returns_every_document_and_follows_redirects(web):
    address, pages = web
    pages.update({"/a": b"A", "/b": "/c", "/c": b"C"})
    assert fetch({"urls": [f"{address}/a", f"{address}/b"]}) == [b"A", b"C"]


def test_fetch_finds_the_list_on_a_page(web, monkeypatch):
    address, pages = web
    pages["/page"] = f'<a href="{address}/list_20270105.json">'.encode()
    pages["/list_20270105.json"] = b"{}"
    monkeypatch.setattr(build, "LIST_ON_PAGE", build.re.compile(f'{address}/[^"]+[.]json'))
    assert fetch({"page": f"{address}/page"}) == [b"{}"]


@pytest.mark.parametrize(
    ("path", "words"),
    [
        ("/missing", "404"),
        ("/away", "not https"),
        ("/large", "larger than"),
        ("/page", "no link"),
        ("/cut", "cut off"),
    ],
)
def test_fetch_refuses(web, monkeypatch, path, words):
    address, pages = web
    pages.update({"/away": "http://example.org/list", "/large": b"x" * 11, "/page": b"<html>"})
    pages["/cut"] = b"192.0.2.1"
    monkeypatch.setattr(build, "LARGEST_LIST", 10)
    key = {"page": f"{address}{path}"} if path == "/page" else {"urls": [f"{address}{path}"]}
    with pytest.raises(Refused, match=words):
        fetch(key)


def test_fetch_gives_up_on_a_server_that_never_pauses_but_never_ends(web, monkeypatch):
    address, pages = web
    pages["/slow"] = b"{}"
    monkeypatch.setattr(build, "DOWNLOAD_SECONDS", 0.3)
    start = time.monotonic()
    with pytest.raises(Refused, match="longer than 0.3 seconds"):
        fetch({"urls": [f"{address}/slow"]})
    assert time.monotonic() - start < 1


def test_fetch_refuses_plain_http():
    with pytest.raises(Refused, match="not https"):
        fetch({"urls": ["http://127.0.0.1:9/list"]})


@pytest.fixture
def files(tmp_path, monkeypatch):
    catalogue = tmp_path / "catalogue.json"
    catalogue.write_text(json.dumps(CATALOGUE))
    monkeypatch.setattr(build, "fetch", serve(one=OLD, two=TWO))
    return catalogue, tmp_path / "complete.json"


def call(files, *more):
    return main([str(files[0]), "-o", str(files[1]), *more])


def test_command_prints_usage():
    with pytest.raises(SystemExit) as stop:
        main(["--help"])
    assert stop.value.code == 0


def test_command_writes_the_complete_catalogue(files, capsys):
    assert call(files) == 0
    assert ranges(json.loads(files[1].read_text()), 0) == OLD
    assert "one: fresh, 4 prefixes" in capsys.readouterr().err


def test_command_uses_its_last_output_as_previous(files, monkeypatch, capsys):
    call(files)
    monkeypatch.setattr(build, "fetch", serve(one=Refused("unreachable"), two=TWO))
    assert call(files) == 1
    assert ranges(json.loads(files[1].read_text()), 0) == OLD
    assert "one: kept, 4 prefixes, unreachable" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("content", "more"),
    [
        ("{", []),
        ("[]", []),
        ('{"format_version": "1.0.0", "rules": {}, "catalogue": {"cases": []}}', []),
        (json.dumps({**CATALOGUE, "format_version": "2.0.0"}), []),
        (json.dumps(CATALOGUE), ["--accept", "nowhere"]),
        (json.dumps(CATALOGUE), ["--previous", "/nonexistent.json"]),
    ],
)
def test_command_writes_nothing_on_bad_input(files, content, more):
    files[0].write_text(content)
    assert call(files, *more) == 2
    assert not files[1].exists()


def test_failed_write_leaves_the_old_file(files, monkeypatch):
    files[1].write_text(json.dumps(CATALOGUE))
    before = files[1].read_text()

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(build.os, "replace", fail)
    assert call(files) == 2
    assert files[1].read_text() == before
    assert len(list(files[1].parent.iterdir())) == 2


LISTED = {
    **CATALOGUE,
    "listings": [
        {
            "id": "bad",
            "name": "Bad",
            "kind": "malicious",
            "match": {"addresses": [{"source": "one", "select": ["web"]}]},
        }
    ],
}


def test_listings_are_filled_although_an_application_has_the_same_ranges():
    done = run(OLD, catalogue=LISTED)
    assert done["sources"]["one"]["state"] == "fresh"
    assert done["listings"][0]["match"]["addresses"][0]["prefixes"] == OLD


def test_previous_result_without_listings_is_accepted(previous):
    assert "listings" not in previous
    done = run(OLD, previous, catalogue=LISTED)
    assert done["listings"][0]["match"]["addresses"][0]["prefixes"] == OLD


def drop(*prefixes, timestamp):
    lines = [{"cidr": prefix} for prefix in prefixes]
    lines.append({"timestamp": timestamp, "records": len(lines), "copyright": "(c) 2027 Someone"})
    return "\n".join(map(json.dumps, lines)).encode()


CREDITED = copy.deepcopy(LISTED)
del CREDITED["listings"][0]["match"]["addresses"][0]["select"]
CREDITED["applications"] = []
CREDITED["sources"]["one"] |= {"format": "spamhaus-drop", "credit": "(c) Someone"}


def test_credit_stays_with_the_ranges_it_came_with():
    first = run(drop(*OLD, timestamp=1798675200), catalogue=CREDITED)
    assert first["sources"]["one"]["credit"] == "(c) 2027 Someone, 2026-12-31T00:00:00Z"
    refused = drop(OLD[0], timestamp=1798761600)
    kept = run(refused, first, catalogue=CREDITED)
    assert kept["sources"]["one"]["state"] == "kept"
    assert kept["sources"]["one"]["credit"] == first["sources"]["one"]["credit"]
    accepted = run(refused, first, accept={"one"}, catalogue=CREDITED)
    assert accepted["sources"]["one"]["credit"] == "(c) 2027 Someone, 2027-01-01T00:00:00Z"


def test_missing_list_has_the_credit_of_the_catalogue():
    done = run(Refused("unreachable"), catalogue=CREDITED)
    assert done["sources"]["one"]["credit"] == "(c) Someone"
