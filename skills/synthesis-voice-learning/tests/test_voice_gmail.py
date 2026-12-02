# SPDX-License-Identifier: Apache-2.0
"""scripts/voice_gmail.py: for each Gmail thread that holds an agent's draft, the message the principal sent from it,
read through the workspace-mcp connector and paired with the draft he was shown; every other person's message in the
thread kept as a pointer only. The connector is a fake here: the text it returns is workspace-mcp 2.1.0's own format
(`get_gmail_thread_content` and `search_gmail_messages`, body format "text"). Invented mail only."""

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

SEARCH = """Found 1 messages matching 'in:sent subject:"Thursday launch" after:2026/11/16':

📧 MESSAGES:
  1. Message ID: 18c0000000000bbb
     Web Link: https://mail.google.com/mail/u/0/#all/18c0000000000bbb
     Thread ID: 18c0000000000aaa
     Thread Link: https://mail.google.com/mail/u/0/#all/18c0000000000aaa

💡 USAGE:
  • Pass the Message IDs **as a list** to get_gmail_messages_content_batch()
"""


def draft_point(given: dict, at: str = "2026-11-16T15:00:00+00:00") -> dict:
    return {"id": "dp-0000000000000001", "source": "session", "tool": GMAIL_DRAFT, "channel": "email", "lane": "unknown",
            "response": "unresolved", "sent": None, "context": [],
            "shown": {"text": harvest.words(given), "input": given, "at": at, "code": "1a2b3c"}}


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
    point = gmail.pair(draft_point(email(DRAFT, thread="18c0000000000aaa")), gmail.parse(THREAD), {CLIENT_ACCOUNT})
    assert (point["response"], point["lane"], point["sent"]["text"]) == ("edited-himself", "principal", HIS)
    assert point["sent"]["pointer"] == {"thread": "18c0000000000aaa", "message": 2, "message_id": "<m2@mail.gmail.com>"}
    assert {"thread": "18c0000000000aaa", "message": 1, "message_id": "<m1@client.example>"} in point["context"]
    assert {"thread": "18c0000000000aaa", "message": 3, "message_id": "<m3@client.example>"} in point["context"]
    held = json.dumps(point, ensure_ascii=False)
    assert JORDAN_ASKS not in held and JORDAN_THANKS not in held and "wrote:" not in held


def test_a_draft_sent_as_written_is_approved_unchanged_and_one_never_sent_stays_unresolved():
    same = THREAD.replace(HIS, "Jordan, we will move the launch to Thursday.\n\nThe data needs the full week.")
    point = gmail.pair(draft_point(email(DRAFT)), gmail.parse(same), {CLIENT_ACCOUNT})
    assert point["response"] == "approved-unchanged"
    later = gmail.pair(draft_point(email(DRAFT), at="2026-11-16T17:00:00+00:00"), gmail.parse(THREAD), {CLIENT_ACCOUNT})
    assert (later["response"], later["sent"]) == ("unresolved", None)  # nothing of his after the draft was made


@pytest.mark.parametrize("quoted", [
    "On Mon, Nov 16, 2026 at 9:00 AM Jordan Rivera <jordan@client.example> wrote:\n> {asks}",
    "-----Original Message-----\nFrom: Jordan Rivera\nSent: Monday, November 16, 2026 9:00 AM\n{asks}",
    "> {asks}",
])
def test_his_own_words_end_where_the_quoted_history_begins(quoted):
    body = f"{HIS}\n\n" + quoted.format(asks=JORDAN_ASKS)
    assert gmail.own_words(body) == HIS


def test_the_thread_is_the_drafts_own_or_found_among_his_sent_mail():
    connector = Connector({"search_gmail_messages": SEARCH})
    assert gmail.thread_of(draft_point(email(DRAFT, thread="18c0000000000aaa")), connector) == "18c0000000000aaa"
    assert connector.asked == []
    assert gmail.thread_of(draft_point(email(DRAFT)), connector) == "18c0000000000aaa"
    tool, arguments = connector.asked[0]
    assert tool == "search_gmail_messages" and arguments["user_google_email"] == CLIENT_ACCOUNT
    assert arguments["query"] == 'in:sent subject:"Thursday launch" after:2026/11/16'


def test_the_connector_is_asked_for_the_threads_text_and_a_failure_leaves_the_point_as_it_was():
    connector = Connector({"get_gmail_thread_content": THREAD, "search_gmail_messages": SEARCH})
    points, counts = gmail.complete([draft_point(email(DRAFT, thread="18c0000000000aaa"))], connector, {CLIENT_ACCOUNT})
    assert connector.asked == [("get_gmail_thread_content", {"thread_id": "18c0000000000aaa", "user_google_email": CLIENT_ACCOUNT,
                                                             "body_format": "text"})]
    assert points[0]["response"] == "edited-himself" and counts == {"threads read": 1, "paired": 1}
    broken = Connector({"get_gmail_thread_content": OSError("connection refused"), "search_gmail_messages": SEARCH})
    points, counts = gmail.complete([draft_point(email(DRAFT, thread="18c0000000000aaa"))], broken, {CLIENT_ACCOUNT})
    assert points[0]["response"] == "unresolved" and points[0]["sent"] is None and counts == {"threads not read": 1}


def test_only_drafts_are_looked_up(tmp_path):
    sent = {**draft_point(email(DRAFT)), "tool": "mcp__workspace-mcp__send_gmail_message", "response": "approved-unchanged"}
    connector = Connector({})
    points, counts = gmail.complete([sent], connector, {CLIENT_ACCOUNT})
    assert points == [sent] and connector.asked == [] and counts == {}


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
    assert [(p["response"], p["sent"], p["draft"]["how"], p["lane"]) for p in alone] == [("approved-unchanged", None, "approval", "principal")]
    connector = Connector({"get_gmail_thread_content": THREAD})
    point = harvest.harvest(gmail=connector)["points"][0]
    assert (point["response"], point["lane"], point["sent"]["text"]) == ("edited-himself", "principal", HIS)
    assert point["draft"]["how"] == "approval"  # the draft the agent made on his code stays on record beside what he sent
