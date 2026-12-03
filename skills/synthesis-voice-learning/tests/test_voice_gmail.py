# SPDX-License-Identifier: Apache-2.0
"""scripts/voice_gmail.py: for a draft the guard released into a Gmail thread of its own, the one message the principal
sent there after it, read through the workspace-mcp connector and paired with the draft; every other person's message
in the thread kept as a pointer only, and nothing guessed. A message of his counts as sent only where his sent mail
holds it: a draft still unsent sits in its thread as a message of his too. The connector is a fake here: the text it
returns is workspace-mcp 2.1.0's own format (`get_gmail_thread_content`, body format "text"; `search_gmail_messages`).
Invented mail only."""

from __future__ import annotations

import json

import pytest

from voice_fixtures import CLIENT_ACCOUNT, GMAIL_DRAFT, Claude, World, email, ledger, load

gmail = load("voice_gmail")
harvest = load("voice_harvest")

JORDAN_ASKS = "Can we move the launch? The data is late and the vendor has not confirmed."
JORDAN_THANKS = "Thanks, Thursday works for us."
DRAFT = "<p>Jordan, we will move the launch to Thursday.</p><p>The data needs the full week.</p>"
HIS = "Jordan, we're moving it to Thursday. The data needs the full week."

THREAD = f"""Thread ID: 18c0000000000aaa
Subject: Thursday launch
Messages: 3

=== Message 1 ===
From: Jordan Rivera <jordan@client.example>
Date: Mon, 16 Nov 2026 09:00:00 -0500
To: principal@client.example
Cc: [not present in Gmail response]
Message-ID: <m1@client.example>

{JORDAN_ASKS}

=== Message 2 ===
From: Pat Principal <{CLIENT_ACCOUNT}>
Date: Mon, 16 Nov 2026 10:30:00 -0500
To: Jordan Rivera <jordan@client.example>
Cc: [not present in Gmail response]
Message-ID: <m2@mail.gmail.com>
In-Reply-To: <m1@client.example>
References: <m1@client.example>
Subject: Re: Thursday launch

{HIS}

On Mon, Nov 16, 2026 at 9:00 AM Jordan Rivera <jordan@client.example> wrote:
> {JORDAN_ASKS}

=== Message 3 ===
From: Jordan Rivera <jordan@client.example>
Date: Mon, 16 Nov 2026 11:00:00 -0500
To: {CLIENT_ACCOUNT}
Cc: [not present in Gmail response]
Message-ID: <m3@client.example>
Subject: Re: Thursday launch

{JORDAN_THANKS}

--- ATTACHMENTS ---
1. plan.pdf (application/pdf, 10.0 KB)
   Attachment ID: ANGjdJ8example
   Use get_gmail_attachment_content(message_id='18c0000000000ccc', attachment_id='ANGjdJ8example', attachment_index=0) to download
"""
IN_SENT = """Found 1 messages matching 'in:sent rfc822msgid:m2@mail.gmail.com':

\U0001f4e7 MESSAGES:
  1. Message ID: 18c0000000000bbb
     Web Link: https://mail.google.com/mail/u/0/#all/18c0000000000bbb
     Thread ID: 18c0000000000aaa
     Thread Link: https://mail.google.com/mail/u/0/#all/18c0000000000aaa
"""
NOT_IN_SENT = "No messages found for query: 'in:sent rfc822msgid:m2@mail.gmail.com'"


def sent(message: dict) -> bool:
    """Every message of his is in his sent mail."""
    return True


def draft_point(given: dict, at: str = "2026-11-16T15:00:00+00:00", released: bool = True) -> dict:
    """A session's point of a Gmail draft version; `released`: the guard let the draft call through on his code."""
    made = {"text": harvest.words(given), "input": given, "how": "approval", "at": at.replace("+00:00", "Z"),
            "ledger": "2026-11-16/0001", "pointer": {"session": "s-1", "harness": "claude-code", "seq": 7}}
    return {"id": "dp-0000000000000001", "source": "session", "tool": GMAIL_DRAFT, "channel": "email", "lane": "principal",
            "response": "unresolved" if released else "edit-requested", "sent": None, "context": [],
            "draft": made if released else None, "shown": {"text": harvest.words(given), "input": given, "at": at, "code": "1a2b3c"}}


class Connector:
    """The workspace-mcp connector as the adapter calls it: each call is kept, each answer is the server's text."""

    def __init__(self, answers: dict):
        self.answers, self.asked = answers, []

    def __call__(self, tool: str, arguments: dict) -> str:
        self.asked.append((tool, arguments))
        answer = self.answers[tool]
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_a_thread_reads_as_its_messages_with_their_headers_and_bodies():
    thread = gmail.parse(THREAD)
    assert (thread["thread"], thread["subject"], len(thread["messages"])) == ("18c0000000000aaa", "Thursday launch", 3)
    second = thread["messages"][1]
    assert (second["index"], second["from"], second["message_id"], second["in_reply_to"]) == (
        2, f"Pat Principal <{CLIENT_ACCOUNT}>", "<m2@mail.gmail.com>", "<m1@client.example>")
    assert second["body"].startswith(HIS) and second["cc"] == ""
    assert thread["messages"][2]["body"] == JORDAN_THANKS  # the attachments listing is no part of the body


def test_his_message_after_the_draft_is_the_sent_version_and_the_others_stay_pointers():
    point, why = gmail.pair(draft_point(email(DRAFT, thread="18c0000000000aaa")), gmail.parse(THREAD), {CLIENT_ACCOUNT}, sent)
    assert (why, point["response"], point["lane"], point["sent"]["text"]) == ("", "edited-himself", "principal", HIS)
    assert point["sent"]["pointer"] == {"thread": "18c0000000000aaa", "message": 2, "message_id": "<m2@mail.gmail.com>"}
    assert {"thread": "18c0000000000aaa", "message": 1, "message_id": "<m1@client.example>"} in point["context"]
    assert {"thread": "18c0000000000aaa", "message": 3, "message_id": "<m3@client.example>"} in point["context"]
    held = json.dumps(point, ensure_ascii=False)
    assert JORDAN_ASKS not in held and JORDAN_THANKS not in held and "wrote:" not in held


def test_a_draft_sent_as_written_is_approved_unchanged_and_one_never_sent_stays_as_it_was():
    same = THREAD.replace(HIS, "Jordan, we will move the launch to Thursday.\n\nThe data needs the full week.")
    point, why = gmail.pair(draft_point(email(DRAFT)), gmail.parse(same), {CLIENT_ACCOUNT}, sent)
    assert (why, point["response"]) == ("", "approved-unchanged")
    draft = draft_point(email(DRAFT), at="2026-11-16T17:00:00+00:00")
    later, why = gmail.pair(draft, gmail.parse(THREAD), {CLIENT_ACCOUNT}, sent)
    assert (later, why) == (draft, "no message of his after the draft")  # nothing of his after the draft was made


def test_a_message_of_his_his_sent_mail_does_not_hold_is_a_draft_still_unsent_and_pairs_nothing():
    draft = draft_point(email(DRAFT, thread="18c0000000000aaa"))
    point, why = gmail.pair(draft, gmail.parse(THREAD), {CLIENT_ACCOUNT}, lambda message: False)
    assert (point, why) == (draft, "no message of his after the draft is in his sent mail")


def test_a_draft_followed_by_two_messages_of_his_is_paired_with_neither():
    second = THREAD.replace("=== Message 3 ===\nFrom: Jordan Rivera <jordan@client.example>",
                            f"=== Message 3 ===\nFrom: Pat Principal <{CLIENT_ACCOUNT}>")
    draft = draft_point(email(DRAFT, thread="18c0000000000aaa"))
    point, why = gmail.pair(draft, gmail.parse(second), {CLIENT_ACCOUNT}, sent)
    assert (point, why) == (draft, "more than one message of his after the draft")
    only, why = gmail.pair(draft, gmail.parse(second), {CLIENT_ACCOUNT}, lambda m: m["message_id"] == "<m2@mail.gmail.com>")
    assert (why, only["sent"]["pointer"]["message"]) == ("", 2)  # the other is his draft, still unsent


def test_the_drafts_own_account_is_his_though_the_config_names_it_nowhere():
    other = "pat@elsewhere.example"
    thread = THREAD.replace(f"From: Pat Principal <{CLIENT_ACCOUNT}>", f"From: Pat Principal <{other}>")
    point, why = gmail.pair(draft_point(email(DRAFT, thread="18c0000000000aaa", account=other)), gmail.parse(thread), set(), sent)
    assert (why, point["response"]) == ("", "edited-himself")


@pytest.mark.parametrize("quoted", [
    "On Mon, Nov 16, 2026 at 9:00 AM Jordan Rivera <jordan@client.example> wrote:\n> {asks}",
    "-----Original Message-----\nFrom: Jordan Rivera\nSent: Monday, November 16, 2026 9:00 AM\n{asks}",
    "> {asks}",
    "---------- Forwarded message ---------\nFrom: Jordan Rivera <jordan@client.example>\nDate: Mon, Nov 16, 2026\n\n{asks}",
    "Begin forwarded message:\n\nFrom: Jordan Rivera <jordan@client.example>\nSubject: Feed\n\n{asks}",
])
def test_his_own_words_end_where_the_quoted_history_begins(quoted):
    body = f"{HIS}\n\n" + quoted.format(asks=JORDAN_ASKS)
    assert gmail.own_words(body) == HIS


def test_a_draft_is_looked_for_only_in_its_own_thread():
    assert gmail.thread_of(draft_point(email(DRAFT, thread="18c0000000000aaa"))) == "18c0000000000aaa"
    assert gmail.thread_of(draft_point(email(DRAFT))) == ""
    connector = Connector({})
    points, counts = gmail.complete([draft_point(email(DRAFT))], connector, {CLIENT_ACCOUNT})
    assert points[0]["sent"] is None and connector.asked == [] and counts == {"drafts with no thread of their own": 1}


def test_the_connector_is_asked_for_the_threads_text_and_his_messages_place_in_sent_mail_and_a_failure_leaves_the_point():
    connector = Connector({"get_gmail_thread_content": THREAD, "search_gmail_messages": IN_SENT})
    points, counts = gmail.complete([draft_point(email(DRAFT, thread="18c0000000000aaa"))], connector, {CLIENT_ACCOUNT})
    assert connector.asked == [  # his message, by its Message-ID, and no one else's
        ("get_gmail_thread_content", {"thread_id": "18c0000000000aaa", "user_google_email": CLIENT_ACCOUNT, "body_format": "text"}),
        ("search_gmail_messages", {"query": "in:sent rfc822msgid:m2@mail.gmail.com", "user_google_email": CLIENT_ACCOUNT})]
    assert points[0]["response"] == "edited-himself" and counts == {"threads read": 1, "paired": 1}
    for answers, said in (({"get_gmail_thread_content": OSError("connection refused")}, {"threads not read": 1}),
                          ({"get_gmail_thread_content": THREAD, "search_gmail_messages": OSError("connection refused")},
                           {"threads read": 1, "sent mail not read": 1}),
                          ({"get_gmail_thread_content": THREAD, "search_gmail_messages": NOT_IN_SENT},
                           {"threads read": 1, "no message of his after the draft is in his sent mail": 1}),
                          ({"get_gmail_thread_content": THREAD.replace("Message-ID: <m2@mail.gmail.com>\n", "")},
                           {"threads read": 1, "no message of his after the draft is in his sent mail": 1})):
        points, counts = gmail.complete([draft_point(email(DRAFT, thread="18c0000000000aaa"))], Connector(answers), {CLIENT_ACCOUNT})
        assert (points[0]["response"], points[0]["sent"], counts) == ("unresolved", None, said)


def test_only_a_draft_the_guard_released_is_looked_up(tmp_path):
    sent = {**draft_point(email(DRAFT)), "tool": "mcp__workspace-mcp__send_gmail_message", "draft": None}
    never_made = draft_point(email(DRAFT, thread="18c0000000000aaa"), released=False)  # a version he asked to change
    connector = Connector({})
    points, counts = gmail.complete([sent, never_made], connector, {CLIENT_ACCOUNT})
    assert points == [sent, never_made] and connector.asked == [] and counts == {}


def test_the_harvest_pairs_a_sessions_gmail_draft_through_the_connector(tmp_path):
    world = World(tmp_path)
    s = Claude(world, "client")
    given = email(DRAFT, thread="18c0000000000aaa")
    s.held("t1", GMAIL_DRAFT, given, "2026-11-16T15:00:00.000Z", "8a9b0c")
    s.prompt("approve 8a9b0c", "2026-11-16T15:01:00.000Z")
    s.went("t2", GMAIL_DRAFT, given, "2026-11-16T15:01:10.000Z", said="Draft created! Draft ID: r-100")
    s.write()
    ledger("2026-11-16T15:01:10Z", GMAIL_DRAFT, given, "approval", s.sid)
    world.export()
    alone = harvest.harvest()["points"]  # the guard released a draft, not a message: what he sent is not on this Mac
    assert [(p["response"], p["sent"], p["draft"]["how"], p["lane"]) for p in alone] == [("unresolved", None, "approval", "principal")]
    connector = Connector({"get_gmail_thread_content": THREAD, "search_gmail_messages": IN_SENT})
    point = harvest.harvest(gmail=connector)["points"][0]
    assert (point["response"], point["lane"], point["sent"]["text"]) == ("edited-himself", "principal", HIS)
    assert point["draft"]["how"] == "approval"  # the draft the agent made on his code stays on record beside what he sent
