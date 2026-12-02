# SPDX-License-Identifier: Apache-2.0
"""scripts/voice_harvest.py: the principal's recorded responses to agent drafts, rebuilt as decision points from the
session archive, the v5 send records, daily plans, Slack transcripts and drafts folders, each routed to the deletion
unit of its conversation. One test per response class (design v2, section 12, L3 step 1), then routing, the rule that
keeps third parties' words as pointers, the dry run and the write. Invented records only."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from voice_fixtures import (CLIENT_ACCOUNT, CODEX_GMAIL, COLLEAGUE, DANA_ASKS, DANA_QUOTED, GMAIL_SEND, PERSONAL_ACCOUNT,
                            SLACK_READ, SLACK_SEND, Claude, Codex, World, batch, email, git, granted, launch_transcript,
                            ledger, load, plan_with_drafts, slack)

from synthesis import approvals, guards, paths

harvest = load("voice_harvest")

V1 = "Dana proposed holding Tuesday, and that makes sense to me, but the feed is late, so the launch moves to Thursday."
V2 = "We're moving the launch to Thursday so the data has the full week. Thanks, Dana, for raising it."
NOTE = "<p>Thursday is the new launch date. Please confirm the feed lands Wednesday.</p>"


@pytest.fixture
def world(tmp_path) -> World:
    return World(tmp_path)


def find(points: list, fragment: str, **fields) -> list:
    return [p for p in points if fragment in (p["shown"].get("text") or "") and all(p.get(k) == v for k, v in fields.items())]


def one(points: list, fragment: str, **fields) -> dict:
    found = find(points, fragment, **fields)
    assert len(found) == 1, [(p["source"], p["response"]) for p in found]
    return found[0]


def edit_request_chain(world: World) -> Claude:
    """A Slack reply held twice: he asks for the decision first, quoting the question he is answering, then approves
    the second version, which goes."""
    s = Claude(world, "client")
    s.prompt("Reply to Dana in the launch thread.", "2026-11-16T09:57:00.000Z")
    s.went("t0", SLACK_READ, {"channel_id": "C0LAUNCH01", "message_ts": "1763301720.000100"}, "2026-11-16T09:58:00.000Z",
           said=f"{COLLEAGUE}: {DANA_ASKS}")
    s.held("t1", SLACK_SEND, slack(V1, thread="1763301720.000100"), "2026-11-16T10:00:00.000Z", "1a2b3c")
    s.prompt(f"Lead with the decision and thank her after it.\n> {DANA_QUOTED}", "2026-11-16T10:02:00.000Z")
    s.held("t2", SLACK_SEND, slack(V2, thread="1763301720.000100"), "2026-11-16T10:04:00.000Z", "2b3c4d")
    s.prompt("approve 2b3c4d", "2026-11-16T10:05:00.000Z")
    s.went("t3", SLACK_SEND, slack(V2, thread="1763301720.000100"), "2026-11-16T10:05:10.000Z")
    s.write()
    ledger("2026-11-16T10:05:10Z", SLACK_SEND, slack(V2, thread="1763301720.000100"), "approval", s.sid)
    launch_transcript(world)  # the thread is in the client's synced transcripts
    return s


def test_a_chain_with_an_edit_request_keeps_his_words_and_links_the_version_that_went(world):
    s = edit_request_chain(world)
    world.export()
    points = harvest.harvest()["points"]
    first, second = one(points, V1), one(points, V2)
    assert (first["response"], first["next"], first["source"], first["harness"]) == ("edit-requested", second["id"], "session", "claude-code")
    assert [w["text"] for w in first["his_words"]] == ["Lead with the decision and thank her after it."]
    assert first["shown"]["code"] == "1a2b3c" and first["shown"]["input"] == slack(V1, thread="1763301720.000100")
    assert first["shown"]["digest"] == approvals.digest("send", {"tool": SLACK_SEND, "input": slack(V1, thread="1763301720.000100")})
    assert first["shown"]["pointer"]["session"] == s.sid and isinstance(first["shown"]["pointer"]["seq"], int)
    assert first["sent"] is None and first["lane"] == "agent" and first["channel"] == "slack" and first["person_facing"] is True
    assert (second["response"], second["shown"]["code"], second["sent"]["how"]) == ("approved-unchanged", "2b3c4d", "approval")
    assert second["sent"]["text"] == second["shown"]["text"] == V2 and second["sent"]["ledger"]
    assert first["unit"] == second["unit"] == world.client.name and first["workspace"] == "client"
    assert first["conversation"] == second["conversation"] == {"channel_id": "C0LAUNCH01", "thread_ts": "1763301720.000100"}


def test_an_expiry_and_reask_links_the_version_shown_again_under_a_new_code(world):
    s = Claude(world, "client")
    given = email(NOTE)
    s.held("t1", GMAIL_SEND, given, "2026-11-16T11:00:00.000Z", "3c4d5e")
    s.held("t2", GMAIL_SEND, given, "2026-11-16T11:00:30.000Z", "3c4d5e")  # a retry inside the 15 minutes keeps its code
    s.held("t3", GMAIL_SEND, given, "2026-11-16T11:20:00.000Z", "4d5e6f")  # past them, the same call asks again
    s.prompt("approve 4d5e6f", "2026-11-16T11:21:00.000Z")
    s.went("t4", GMAIL_SEND, given, "2026-11-16T11:21:20.000Z", said="Email sent! Message ID: 19a0000000000001")
    s.write()
    ledger("2026-11-16T11:21:20Z", GMAIL_SEND, given, "approval", s.sid)
    world.export()
    shown = sorted(find(harvest.harvest()["points"], "Thursday is the new launch date"), key=lambda p: p["shown"]["at"])
    assert [(p["shown"]["code"], p["response"]) for p in shown] == [("3c4d5e", "expired-reasked"), ("4d5e6f", "approved-unchanged")]
    assert shown[0]["next"] == shown[1]["id"] and shown[0]["sent"] is None and shown[1]["sent"]["input"] == given
    assert shown[0]["channel"] == "email" and "Thursday is the new launch date" in shown[0]["shown"]["text"]


def batch_replacement(world: World) -> tuple:
    """Codex: a note held inside a code-mode script; he asks for a shorter sentence and for it to go in the day's batch,
    which he opens with its code; the batch entry goes."""
    held = email(NOTE, to="vendor@supplier.example", subject="Feed timing")
    revised = email("<p>Thursday is the launch date. Please land the feed Wednesday.</p>", to="vendor@supplier.example",
                    subject="Feed timing")
    s = Codex(world, "client")
    s.prompt("Draft the vendor note.", "2026-11-16T13:00:00Z")
    js = ("const note = " + json.dumps(held) + ";\nconst r = await tools." + CODEX_GMAIL + "(note);\ntext(r);")
    s.script("call_1", js, "Error: Tool call blocked by PreToolUse hook: " + harvest_hold("0e1f2a"), "2026-11-16T13:02:00Z")
    s.prompt("Make the second sentence shorter and put it with the reminders in one batch.", "2026-11-16T13:05:00Z")
    sent_js = "const r = await tools." + CODEX_GMAIL + "(" + json.dumps(revised) + ");\ntext(r);"
    s.script("call_2", sent_js, "Email sent! Message ID: 19b0000000000002", "2026-11-16T13:12:00Z",
             ran=(("workspace-mcp", "send_gmail_message", revised),))
    s.write()
    digest = batch([{"tool": CODEX_GMAIL, "input": revised}], "1f2a3b", s.thread, "2026-11-16T13:08:00Z", "2026-11-16T13:10:00Z",
                   {0: "2026-11-16T13:12:00Z"})
    ledger("2026-11-16T13:12:00Z", CODEX_GMAIL, revised, f"batch:{digest[:12]}:0", s.thread)
    return s, held, revised, digest


def harvest_hold(code: str) -> str:
    from voice_fixtures import hold
    return hold(code)


def test_a_batch_replacement_takes_the_entry_that_went_as_the_sent_version(world):
    s, held, revised, digest = batch_replacement(world)
    world.export()
    points = harvest.harvest()["points"]
    shown = one(points, "Thursday is the new launch date", source="session")
    assert (shown["response"], shown["harness"], shown["shown"]["code"], shown["shown"]["input"]) == ("replaced-batch", "codex", "0e1f2a", held)
    assert shown["sent"]["input"] == revised and shown["sent"]["how"] == f"batch:{digest[:12]}:0"
    assert [w["text"] for w in shown["his_words"]] == ["Make the second sentence shorter and put it with the reminders in one batch."]
    entry = one(points, "Please land the feed Wednesday", source="batch")
    assert (entry["response"], entry["shown"]["code"], entry["shown"]["pointer"]) == ("approved-unchanged", "1f2a3b", {"batch": digest, "entry": 0})
    assert entry["sent"]["input"] == revised and entry["unit"] == shown["unit"] == world.client.name


def test_a_drop_is_a_version_nothing_followed(world):
    s = Claude(world, "personal")
    s.held("t1", SLACK_SEND, slack("Running ten minutes late, start without me.", channel="D0FRIEND01"),
           "2026-11-16T15:00:00.000Z", "5a6b7c")
    s.prompt("Leave that one; I'll call instead.", "2026-11-16T15:01:00.000Z")
    s.went("t2", "Bash", {"command": "ls"}, "2026-11-16T15:02:00.000Z")
    s.write()
    world.export()
    dropped = one(harvest.harvest()["points"], "Running ten minutes late")
    assert (dropped["response"], dropped["sent"], dropped["next"]) == ("dropped", None, None)
    # nothing followed the prompt, so nothing shows it answers this message: a pointer, as for one about another matter
    assert [(w["text"], w["reason"]) for w in dropped["his_words"]] == [(None, "nothing followed it")]
    assert (dropped["unit"], dropped["routed_by"]) == (None, "unrouted")  # a Slack channel no root's transcripts hold


def test_a_send_he_edited_himself_pairs_the_plans_draft_with_his_message_in_the_conversations_unit(world):
    plan_with_drafts(world)
    launch_transcript(world)
    world.export()
    points = harvest.harvest()["points"]
    edited = one(points, "We'll move the launch to Thursday", source="daily-plan")
    assert (edited["response"], edited["lane"], edited["channel"]) == ("edited-himself", "principal", "slack")
    assert edited["sent"]["text"] == "Thanks Dana. We're moving the launch to Thursday so the data has the full week."
    assert edited["shown"]["text"] == "Thanks Dana. We'll move the launch to Thursday so the data has the full week."
    assert edited["unit"] == world.client.name and edited["routed_by"] == "conversation"  # not the personal root it was drafted in
    assert edited["sent"]["pointer"]["ts"] == "1763303400.000200" and edited["shown"]["pointer"]["path"] == "daily-plans/2026-11-16.md"
    assert {"ts": "1763301720.000100", "channel": "C0LAUNCH01"} in edited["context"]
    unsent = one(points, "still on for dinner", source="daily-plan")
    assert (unsent["response"], unsent["sent"], unsent["unit"]) == ("dropped", None, world.personal.name)


def test_a_rule_origin_pair_is_marked_and_no_other_is(world, tmp_path):
    plan_with_drafts(world)
    launch_transcript(world)
    edit_request_chain(world)
    world.export()
    origins = tmp_path / "rule-origins.jsonl"
    origins.write_text(json.dumps({"rule": "voice-13", "ts": "1763303400.000200"}) + "\n"
                       + json.dumps({"rule": "voice-18", "code": "1a2b3c"}) + "\n", encoding="utf-8")
    points = harvest.harvest(origins=str(origins))["points"]
    assert one(points, "We'll move the launch to Thursday")["rule_origin"] == "voice-13"
    assert one(points, V1)["rule_origin"] == "voice-18"
    assert len(points) == 4 and sum(p["rule_origin"] is not None for p in points) == 2


def routed_sessions(world: World) -> dict:
    """One send of each routing case, each approved and sent."""
    made = {}
    for name, space, tool, given in (
            ("client", "client", GMAIL_SEND, {"to": "jordan@client.example", "subject": "Status",
                                              "body": "<p>Client session, a mail that names no account.</p>"}),
            ("unheld", "client", SLACK_SEND, slack("Client session, a channel no root's transcripts hold.", channel="C0OTHER001")),
            ("account", "personal", GMAIL_SEND, email("<p>Personal session, sent as the client account.</p>", account=CLIENT_ACCOUNT)),
            ("channel", "personal", SLACK_SEND, slack("Personal session, a channel the client's transcripts hold.")),
            ("personal", "personal", GMAIL_SEND, email("<p>Personal session, personal account.</p>", to="sam@friends.example",
                                                       account=PERSONAL_ACCOUNT)),
            ("unrouted", "team", SLACK_SEND, slack("A workspace with no knowledge root.", channel="C0TEAM0001")),
            ("preserved", "client", GMAIL_SEND, email("<p>A thread on the principal's always-preserve list.</p>", thread="thread-kept-1"))):
        s = Claude(world, space)
        s.held("t1", tool, given, "2026-11-16T16:00:00.000Z", "6a7b8c")
        s.prompt("approve 6a7b8c", "2026-11-16T16:01:00.000Z")
        s.went("t2", tool, given, "2026-11-16T16:01:10.000Z")
        s.write()
        ledger("2026-11-16T16:01:10Z", tool, given, "approval", s.sid)
        made[name] = s
    launch_transcript(world)  # the client's transcripts hold C0LAUNCH01
    return made


def test_each_point_goes_to_the_deletion_unit_of_its_conversation(world, tmp_path):
    routed_sessions(world)
    world.export()
    keep = tmp_path / "preserve.json"
    keep.write_text(json.dumps(["thread-kept-1"]), encoding="utf-8")
    points = harvest.harvest(preserve=str(keep), personal="personal")["points"]
    table = {p["shown"]["input"].get("body") or p["shown"]["input"]["message"]: (p["unit"], p["routed_by"]) for p in points}
    assert len(table) == len(points) == 7
    assert table["<p>Client session, a mail that names no account.</p>"] == (world.client.name, "session")
    assert table["Client session, a channel no root's transcripts hold."] == (None, "unrouted")  # never the session's unit
    assert table["<p>Personal session, sent as the client account.</p>"] == (world.client.name, "account")
    assert table["Personal session, a channel the client's transcripts hold."] == (world.client.name, "slack-channel")
    assert table["<p>Personal session, personal account.</p>"] == (world.personal.name, "session")
    assert table["A workspace with no knowledge root."] == (None, "unrouted")
    assert table["<p>A thread on the principal's always-preserve list.</p>"] == (world.personal.name, "preserve")


def test_the_write_puts_each_point_only_in_its_own_units_folder_and_nothing_under_approvals(world, tmp_path):
    routed_sessions(world)
    batch_replacement(world)
    world.export()
    before = {p: p.read_bytes() for p in paths.approvals().rglob("*") if p.is_file()}
    assert harvest.main(["--write"]) == 0
    assert {p: p.read_bytes() for p in paths.approvals().rglob("*") if p.is_file()} == before
    written = {}
    for root in (world.personal, world.client):
        for file in (root / "voice-learning" / "decision-points").glob("*.jsonl"):
            for line in file.read_text(encoding="utf-8").splitlines():
                point = json.loads(line)
                assert point["unit"] == root.name
                written[point["id"]] = root.name
        receipt = json.loads((root / "voice-learning" / "harvest.json").read_text(encoding="utf-8"))
        assert receipt["unit"] == root.name and receipt["points"] == sum(1 for u in written.values() if u == root.name)
    points = harvest.harvest()["points"]
    assert written == {p["id"]: p["unit"] for p in points if p["unit"]}
    assert not (world.spaces / "team" / "voice-learning").exists() and not list(world.spaces.glob("team/**/voice-learning"))
    first = {f: f.read_bytes() for f in world.spaces.rglob("voice-learning/**/*") if f.is_file()}
    assert harvest.main(["--write"]) == 0  # the same records give the same files, byte for byte
    assert {f: f.read_bytes() for f in world.spaces.rglob("voice-learning/**/*") if f.is_file()} == first


def test_third_parties_words_stay_where_they_are_and_only_pointers_are_kept(world):
    edit_request_chain(world)
    plan_with_drafts(world)
    launch_transcript(world)
    world.export()
    points = harvest.harvest()["points"]
    held = json.dumps(points, ensure_ascii=False)
    for words in (DANA_ASKS, DANA_QUOTED, "Tuesday works for the vendor"):
        assert words not in held
    first = one(points, V1)
    quoted = first["his_words"][0]
    assert quoted["quoted_lines"] == [[2, 2]] and quoted["pointer"]["session"] == first["shown"]["pointer"]["session"]
    edited = one(points, "We'll move the launch to Thursday")
    assert {"ts": "1763301720.000100", "channel": "C0LAUNCH01"} in edited["context"]


def test_the_dry_run_prints_counts_only_and_writes_nothing(world, capsys):
    edit_request_chain(world)
    batch_replacement(world)
    plan_with_drafts(world)
    launch_transcript(world)
    world.export()
    before = sorted(str(p) for p in world.tmp.rglob("*"))
    assert harvest.main([]) == 0
    said = capsys.readouterr().out
    assert sorted(str(p) for p in world.tmp.rglob("*")) == before
    assert "dry run" in said and "nothing written" in said
    for words in (V1, V2, "Thursday", "Dana", "launch", "vendor@supplier.example", DANA_ASKS):
        assert words not in said
    counts = harvest.harvest()["counts"]
    assert counts["response"]["edit-requested"] == 1 and counts["response"]["approved-unchanged"] >= 2
    assert counts["source"]["session"] >= 3 and counts["source"]["daily-plan"] == 2 and counts["source"]["batch"] == 1
    assert counts["unit"][world.client.name] >= 4
    for line in ("decision points", "by response", "by unit", "by source", "send records", "daily plans"):
        assert line in said


def test_the_holds_it_reads_are_the_guards_own_words(world):
    """The harvester finds a version by the guard's hold: a change to that wording fails here, not in a dry run."""
    given = slack("A note the guard holds for its code.", channel="C0OTHER001")
    said = guards.check_send(SLACK_SEND, given, {})
    code = harvest.hold_code(f"PreToolUse:{SLACK_SEND} hook error: {said}")
    assert code and approvals.how(code) in said
    assert harvest.hold_code("This message can't go out as written: a phrase on the principal's list.") == ""


def test_a_codex_version_read_from_no_literal_takes_the_text_that_went_checked_by_its_grant(world):
    s = Codex(world, "personal")
    given = email("<p>See you at nine.</p>", to="sam@friends.example", account=PERSONAL_ACCOUNT)
    js = 'const args = JSON.parse(await readFile("/outbox/call.json"));\nconst r = await tools.' + CODEX_GMAIL + "(args);"
    s.script("call_1", js, "Error: Tool call blocked by PreToolUse hook: " + harvest_hold("3e4f5a"), "2026-11-16T17:00:00Z")
    s.prompt("approve 3e4f5a", "2026-11-16T17:01:00Z")
    s.script("call_2", js, "Email sent! Message ID: 19c0000000000003", "2026-11-16T17:01:20Z",
             ran=(("workspace-mcp", "send_gmail_message", given),))
    path = s.write()
    ledger("2026-11-16T17:01:20Z", CODEX_GMAIL, given, "approval", s.thread)
    granted("3e4f5a", CODEX_GMAIL, given, "2026-11-16T17:01:00Z", path)
    world.export()
    result = harvest.harvest()
    point = one(result["points"], "See you at nine.")
    assert point["shown"]["input"] == given and point["shown"]["verified"] == "grant"
    assert (point["response"], point["sent"]["input"]) == ("approved-unchanged", given)


def test_a_codex_version_whose_text_nothing_settles_is_counted_and_kept_out(world):
    s = Codex(world, "personal")
    js = 'const args = JSON.parse(await readFile("/outbox/call.json"));\nawait tools.' + CODEX_GMAIL + "(args);"
    s.script("call_1", js, "Error: Tool call blocked by PreToolUse hook: " + harvest_hold("4f5a6b"), "2026-11-16T18:00:00Z")
    s.write()
    world.export()
    result = harvest.harvest()
    assert result["points"] == [] and result["counts"]["not harvested"]["shown in a script, its text not in the record"] == 1


def test_a_window_send_after_a_held_version_replaces_it(world):
    s = Claude(world, "client")
    s.held("t1", SLACK_SEND, slack("Long version of the status, three paragraphs of it.", channel="C0STATUS01"),
           "2026-11-16T14:00:00.000Z", "7c8d9e")
    s.prompt("Shorter. Open a window for the afternoon and send it.", "2026-11-16T14:02:00.000Z")
    s.went("t2", SLACK_SEND, slack("Short status: on track for Thursday.", channel="C0STATUS01"), "2026-11-16T14:10:00.000Z")
    s.write()
    ledger("2026-11-16T14:10:00Z", SLACK_SEND, slack("Short status: on track for Thursday.", channel="C0STATUS01"), "window", s.sid)
    world.export()
    point = one(harvest.harvest()["points"], "Long version of the status")
    assert (point["response"], point["sent"]["how"], point["sent"]["text"]) == ("replaced-window", "window", "Short status: on track for Thursday.")
    assert [w["text"] for w in point["his_words"]] == ["Shorter. Open a window for the afternoon and send it."]


def test_a_drafts_folders_revisions_are_a_chain_and_its_sent_version_is_paired(world):
    git(world.client, "init", "-q")
    world.file(world.client, "drafts/2026-11-17-status-slack.md", "# Status reply\n\n```\nStatus: we ship Thursday, data permitting.\n```\n")
    git(world.client, "add", "-A")
    git(world.client, "commit", "-q", "-m", "first draft", at="2026-11-17T09:00:00Z")
    world.file(world.client, "drafts/2026-11-17-status-slack.md", "# Status reply\n\n```\nWe ship Thursday.\n```\n\n"
               f"**Sent:** Tue Nov 17 9:40 AM EST — by Pat in #launch · (TS=1763390400.000300) https://client-example.slack.com/archives/C0LAUNCH01/p1763390400000300\n")
    git(world.client, "add", "-A")
    git(world.client, "commit", "-q", "-m", "second draft", at="2026-11-17T09:30:00Z")
    world.file(world.client, "transcripts/slack/2026-11-17/launch.md", "# Slack #launch — Tuesday, November 17, 2026\n\n---\n\n"
               "### Pat Principal — [9:40 AM EST](https://client-example.slack.com/archives/C0LAUNCH01/p1763390400000300)\n"
               "**Message ID:** C0LAUNCH01:1763390400.000300\nWe ship Thursday.\n\n---\n")
    world.export()
    points = [p for p in harvest.harvest()["points"] if p["source"] == "drafts-folder"]
    first, second = sorted(points, key=lambda p: p["shown"]["at"])
    assert (first["response"], first["next"], first["shown"]["text"]) == ("superseded", second["id"], "Status: we ship Thursday, data permitting.")
    assert (second["response"], second["sent"]["text"], second["lane"]) == ("approved-unchanged", "We ship Thursday.", "principal")
    assert len(second["shown"]["pointer"]["commit"]) == 40 and first["unit"] == second["unit"] == world.client.name


def test_his_words_keep_his_lines_and_point_at_quoted_ones():
    kept, quoted = harvest.typed_words("First line of mine.\n> a line someone else wrote\n>> and another\nMy last line.")
    assert kept == "First line of mine.\nMy last line." and quoted == [[2, 3]]
    assert harvest.typed_words("> only a quote") == ("", [[1, 1]])


def test_the_words_of_a_call_are_its_prose_and_not_its_addresses_or_ids():
    given = {"user_google_email": "a@b.example", "to": "c@d.example", "thread_id": "t1", "subject": "Hello",
             "body": "<p>Body</p>", "body_format": "html", "in_reply_to": "<x@y>", "attachments": [{"path": "/x"}]}
    assert harvest.words(given) == "Hello\n\n<p>Body</p>"
    assert harvest.words({"channel_id": "C0X", "thread_ts": "1.2", "message": "Hi"}) == "Hi"


def test_his_answer_to_several_drafts_shown_together_is_his_words_for_each(world):
    """Agents show several drafts in a row and he answers them in one prompt (found on this Mac's records,
    2026-12-02: his answer was read as no words at all for every draft but the last one shown)."""
    s = Claude(world, "client")
    s.held("t1", SLACK_SEND, slack("Ann, the review moves to Friday.", channel="C0ANN00001"), "2026-11-16T10:00:00.000Z", "1c2d3e")
    s.held("t2", SLACK_SEND, slack("Ben, the review moves to Friday.", channel="C0BEN00001"), "2026-11-16T10:01:00.000Z", "2d3e4f")
    s.prompt("Both: say Thursday, not Friday.", "2026-11-16T10:03:00.000Z")
    s.held("t3", SLACK_SEND, slack("Ann, the review moves to Thursday.", channel="C0ANN00001"), "2026-11-16T10:05:00.000Z", "3e4f5a")
    s.held("t4", SLACK_SEND, slack("Ben, the review moves to Thursday.", channel="C0BEN00001"), "2026-11-16T10:06:00.000Z", "4f5a6b")
    s.write()
    world.export()
    points = harvest.harvest()["points"]
    for name in ("Ann", "Ben"):
        first = one(points, f"{name}, the review moves to Friday.")
        assert (first["response"], [w["text"] for w in first["his_words"]]) == ("edit-requested", ["Both: say Thursday, not Friday."])
        assert first["next"] == one(points, f"{name}, the review moves to Thursday.")["id"]


def test_what_the_guard_holds_that_is_no_message_call_is_counted_by_what_it_is(world):
    s = Claude(world, "client")
    s.held("t1", "mcp__workspace-mcp__manage_event", {"action": "create", "summary": "Review", "start_time": "2026-11-20T10:00:00",
                                                       "attendees": ["jordan@client.example"]}, "2026-11-16T10:00:00.000Z", "5b6c7d")
    s.held("t2", "Bash", {"command": "python3 messages_send.py --to +15550100 --text-file /tmp/note.txt"},
           "2026-11-16T10:01:00.000Z", "6c7d8e")
    s.held("t3", "mcp__claude-in-chrome__computer", {"action": "type", "text": "See you at nine.", "tabId": 7,
                                                      "action_summary": "Types a reply in the chat"}, "2026-11-16T10:02:00.000Z", "7d8e9f")
    s.write()
    ledger("2026-11-16T10:03:00Z", "shell", {"command": "gh pr comment 7 --body ok"}, "approval", s.sid)
    world.export()
    result = harvest.harvest()
    left = result["counts"]["not harvested"]
    assert result["points"] == []
    assert left["not a message to a person (calendar)"] == 1
    assert left["an iMessage held in a shell command, not read: its text is in a file the command names"] == 1
    assert left["typed into a page or an app by the browser or computer use, not read: its words are typed actions"] == 1
    assert left["a send by a shell command, not read (a post or a comment)"] == 1
    assert sum(result["counts"]["versions shown"].values()) == 3


def test_a_plans_drafts_are_read_in_each_heading_form_it_uses(world):
    world.file(world.personal, "daily-plans/2026-04-02.md", """# Plan

## Drafts for today

### Draft B — Note to Lee

```
Lee, Thursday works.
```

**Sent message:** Thu Apr 2 6:16 PM EDT — by Pat in DM · (TS=1775141956.643419)

### Draft 3 (short): Note to Kim

```
Kim, see you then.
```
""")
    world.export()
    result = harvest.harvest()
    plans = [p for p in result["points"] if p["source"] == "daily-plan"]
    assert sorted(p["shown"]["text"] for p in plans) == ["Kim, see you then.", "Lee, Thursday works."]
    lee = one(plans, "Lee, Thursday works.")
    assert lee["response"] == "unresolved" and result["counts"]["daily plans"]["with a Slack TS"] == 1  # no transcript holds it


def test_a_version_copied_into_a_resumed_sessions_record_is_one_point_taken_where_it_was_answered(world):
    given = slack("Status: the launch holds for Thursday.", channel="C0STATUS01")
    first = Claude(world, "client")
    first.held("t1", SLACK_SEND, given, "2026-11-16T10:00:00.000Z", "8e9f0a")
    first.write()
    resumed = Claude(world, "client")
    resumed.rows = [dict(row, sessionId=resumed.sid) for row in first.rows]  # the history a resumed session copies
    resumed.prompt("approve 8e9f0a", "2026-11-16T10:02:00.000Z")
    resumed.went("t2", SLACK_SEND, given, "2026-11-16T10:02:10.000Z")
    resumed.write()
    ledger("2026-11-16T10:02:10Z", SLACK_SEND, given, "approval", resumed.sid)
    world.export()
    result = harvest.harvest()
    point = one(result["points"], "Status: the launch holds")
    assert (point["session"], point["response"]) == (resumed.sid, "approved-unchanged")
    assert result["counts"]["not harvested"]["the same version in another session's copied record"] == 1


def test_a_draft_an_agent_sent_is_the_agents_lane_wherever_its_send_was_logged(world):
    plan_with_drafts(world)
    launch_transcript(world)
    world.file(world.client, "notes/2026-11-17-ritual.md", "# Ritual notes\n\n## On your behalf\n\n"
               "- Slack reply in #launch: https://client-example.slack.com/archives/C0LAUNCH01/p1763303400000200\n\n## Later\n")
    world.export()
    edited = one(harvest.harvest()["points"], "We'll move the launch to Thursday")
    assert (edited["lane"], edited["sent"]["how"], edited["response"]) == ("agent", "agent", "superseded")


def test_a_sent_marker_is_paired_only_with_a_message_in_the_syncs_format_and_each_miss_says_why(world):
    world.file(world.personal, "daily-plans/2026-04-03.md", """# Plan

### ~~Draft 1: Note to Lee~~

```
Lee, Thursday works.
```

**Sent:** Fri Apr 3 9:00 AM EDT — by Pat in DM · (TS=1775221200.000100)

### ~~Draft 2: Note to Kim~~

```
Kim, see you then.
```

**Sent:** Fri Apr 3 9:05 AM EDT — by Pat in DM · (TS=1775221500.000200)
""")
    world.file(world.client, "transcripts/slack/2026-04-03/_dms.md", "# Slack DMs\n\n"
               "- **Pat Principal 9:05 (TS: 1775221500.000200): ✅ sent the note to Kim.** Confirmed the time.\n")
    world.export()
    result = harvest.harvest()
    left = result["counts"]["not harvested"]
    assert [p["response"] for p in result["points"]] == ["unresolved", "unresolved"]
    assert left["marked sent, its TS in no transcript (kept as unresolved)"] == 1
    assert left["marked sent, its TS in a transcript but not in the sync's message format (kept as unresolved)"] == 1
    assert result["plan_ts"] == (2, 1)
