"""synthesis/jsonc.py: one entry goes into someone else's settings file and comes out again, and every other byte stays."""

import json

import pytest

from synthesis import jsonc

FILES = {
    "blank": "",
    "empty": "{}\n",
    "one line": '{"theme": "dark", "list": ["a"]}',
    "four spaces": '{\n    "theme": "dark",\n    "list": [\n        "a",\n        {"b": 1}\n    ]\n}\n',
    "windows": '{\r\n  "theme": "dark"\r\n}\r\n',
    "comments": '// {"not": "this"}\n{\n  /* mine */\n  "theme": "dark", // "quoted", and a comma\n  "list": ["a", /* x */ "b",],\n}\n',
    "a list of its own": '{\n  "list": []\n}\n',
    "words that look like comments": '{"address": "https://example.com/a,]", "note": "a \\" // b"}\n',
}


@pytest.mark.parametrize("text", FILES.values(), ids=FILES)
def test_a_member_goes_in_and_comes_out(text):
    value = {"enabled": True, "Stop": [{"command": "a \"b\" /* c */ // d"}]}
    written = jsonc.put(text, "synthesis", value)
    assert jsonc.read(written) == {**jsonc.read(text), "synthesis": value}
    assert jsonc.put(written, "synthesis", value) == written
    assert jsonc.read(jsonc.put(written, "synthesis", 1))["synthesis"] == 1
    assert jsonc.take(written, "synthesis") == (text or "{}\n")


@pytest.mark.parametrize("text", FILES.values(), ids=FILES)
def test_items_go_to_the_end_of_a_list_and_come_out(text):
    there, ours = jsonc.read(text).get("list", []), [{"path": "/a/b"}, {"path": "/c"}]
    written = jsonc.add(text, "list", ours)
    assert jsonc.read(written) == {**jsonc.read(text), "list": there + ours}
    assert jsonc.add(written, "list", ours) == written
    back = jsonc.drop(written, "list", ours.__contains__)
    assert back == (text or "{}\n") if there or "list" not in jsonc.read(text) else jsonc.read(back) == {}
    assert jsonc.drop(text, "list", ours.__contains__) == text


def test_a_comment_written_beside_ours_stays_when_ours_goes():
    text = '{\n  "a": 1, // why\n  "ours": 2\n}\n'
    assert jsonc.take(text, "ours") == '{\n  "a": 1 // why\n}\n'


@pytest.mark.parametrize("text", ["[]", "{", '{"list": 1}', "{'a': 1}"])
def test_a_file_that_cannot_be_read_is_refused(text):
    with pytest.raises(ValueError):
        jsonc.add(text, "list", [1])


def test_a_member_named_twice_is_judged_by_the_last():
    text = '{"ours": 1, "ours": 2}'
    assert json.loads(jsonc.put(text, "ours", 3)) == {"ours": 3} and jsonc.take(text, "ours") == "{}"
