# SPDX-License-Identifier: Apache-2.0
"""scripts/voice_codex.py: the calls a Codex code-mode script makes, each argument read from the script's own
literals as JavaScript reads them, and nothing guessed that only running the script would settle. Invented scripts."""

from __future__ import annotations

import pytest

from voice_fixtures import load

codex = load("voice_codex")
SEND = "mcp__workspace_mcp__send_gmail_message"


def wanted(tool: str) -> bool:
    return tool.endswith(("send_gmail_message", "slack_send_message"))


def test_an_object_literal_argument_is_read_as_the_call_receives_it():
    js = ("const r = await tools." + SEND + "({to: 'a@b.example', \"subject\": \"Hi\", body: `<p>One\nTwo</p>`,\n"
          "  body_format: 'html', copies: 2, ratio: 1.5, urgent: true, cc: null, labels: ['x', \"y\",],});\ntext(r);")
    assert codex.calls(js, wanted) == [(SEND, {"to": "a@b.example", "subject": "Hi", "body": "<p>One\nTwo</p>",
                                               "body_format": "html", "copies": 2, "ratio": 1.5, "urgent": True, "cc": None,
                                               "labels": ["x", "y"]}, "")]


def test_a_name_bound_once_to_literals_stands_for_its_value():
    js = ("const topic = 'plans';\nconst greeting = \"Hi \" + 'there';\n"
          "const body = [`<p>${greeting},</p>`, '<p>Friday works.</p>'].join('');\n"
          "const args = { to: 'a@b.example', subject: `Re: ${topic}`, body };\n"
          "// a comment with a quote ' in it\n/* and one with \" too */\n"
          "await tools." + SEND + "(args);")
    assert codex.calls(js, wanted) == [(SEND, {"to": "a@b.example", "subject": "Re: plans",
                                               "body": "<p>Hi there,</p><p>Friday works.</p>"}, "")]


@pytest.mark.parametrize("literal, value", [
    (r"'a\nb'", "a\nb"), (r"'caf\u00e9'", "caf\u00e9"), (r"'\u{1F600}'", "\U0001F600"), (r"'\ud83d\ude00'", "\U0001F600"),
    (r"'\x41\t'", "A\t"), ("'one \\\ntwo'", "one two"), ("`a\r\nb`", "a\nb"), (r"`\${x}`", "${x}"), (r"'it\'s'", "it's"),
    ("'  padded  '.trim()", "padded"), ("1 + 2", 3), ("'n' + 1", "n1"),
])
def test_strings_and_numbers_read_as_javascript_reads_them(literal, value):
    js = f"await tools.{SEND}({{body: {literal}}});"
    assert codex.calls(js, wanted) == [(SEND, {"body": value}, "")]


def test_a_regular_expression_is_never_read_as_a_string():
    js = ("const clean = s => s.replace(/\"/g, \"'\").replace(/'[^']*'/, '');\nconst n = 10 / 2;\n"
          "await tools." + SEND + "({to: 'a@b.example', body: 'ok'});")
    assert codex.calls(js, wanted) == [(SEND, {"to": "a@b.example", "body": "ok"}, "")]


@pytest.mark.parametrize("js", [
    "let body = 'a';\nbody = 'b';\nawait tools.%s({body});",                         # assigned again
    "const args = {to: 'a@b.example'};\nargs.cc = 'c@d.example';\nawait tools.%s(args);",  # a part changed
    "for (const m of messages) { await tools.%s(m); }",                              # a loop's value
    "await tools.%s(build());",                                                      # a function's result
    "await tools.%s({body: `Hi ${name}`});",                                         # a name bound to no literal
    "const base = {to: 'a@b.example'};\nawait tools.%s({...base, body: 'x'});",      # a spread
    "await tools.%s({body: 'x'}, {retries: 2});",                                    # a second argument
    "const args = JSON.parse(await readFile('/outbox/call.json'));\nawait tools.%s(args);",
])
def test_what_only_running_the_script_would_settle_is_never_guessed(js):
    found = codex.calls(js % SEND, wanted)
    assert len(found) == 1 and found[0][0] == SEND and found[0][1] is None and found[0][2]


def test_only_the_tools_asked_for_are_read_and_a_tool_named_by_a_string_counts():
    js = ("const t = await tools.mcp__workspace_mcp__get_gmail_thread_content({thread_id: 'x'});\n"
          "await tools['" + SEND + "']({to: 'a@b.example', body: 'one'});\n"
          "await tools.mcp__slack__slack_send_message({channel_id: 'C0X', message: 'two'});")
    assert codex.calls(js, wanted) == [(SEND, {"to": "a@b.example", "body": "one"}, ""),
                                       ("mcp__slack__slack_send_message", {"channel_id": "C0X", "message": "two"}, "")]


def test_a_script_the_reader_cannot_read_names_its_calls_says_why_and_raises_nothing():
    found = codex.calls("await tools." + SEND + "({body: 'never closed});", wanted)
    assert found == [(SEND, None, "the script's text cannot be read: a string left open")]
    found = codex.calls("const s = 'never closed;\nawait tools." + SEND + "({body: 'x'});", wanted)
    assert found == [(SEND, None, "the script's text cannot be read: a line break in a quoted string")]
    assert codex.calls("const s = 'never closed;\nawait tools.mcp__x__get_thing({});", wanted) == []
