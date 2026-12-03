# SPDX-License-Identifier: Apache-2.0
"""Review round 1 of synthesis-voice-learning 1.0.0. Each of the reviewer's probes asserted a fault; each is here as a
test of what holds instead, with a test for each finding the probes did not cover: Gmail pairs only what it can prove,
no version takes another's text, a point moves out of a unit it no longer belongs to, his words are only the prompts
that answer a version, the write names its units and checks them all before it writes one, every hold the guard words
is read, and nothing the harvester reads makes it raise. Then the tests of what fixing them found: a draft tool's
point waits for what he sent, a message of his counts as sent only where his sent mail holds it, and an error the
harvester did not expect, or a write that stops partway, ends in exit 2 with a line that quotes no record. Invented
records only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from voice_fixtures import (CLIENT_ACCOUNT, CODEX_GMAIL, GMAIL_DRAFT, GMAIL_SEND, PERSONAL_ACCOUNT, SLACK_SEND, Claude, Codex, World,
                            batch, email, git, granted, hold, launch_transcript, ledger, load, slack, synced_channels)
from test_voice_gmail import DRAFT, HIS, IN_SENT, THREAD, Connector

from synthesis import approvals, guards

harvest = load("voice_harvest")
codex = load("voice_codex")
SKILL = Path(__file__).resolve().parents[1]
REFUSAL = "Error: Tool call blocked by PreToolUse hook: "
JORDAN = "Jordan Rivera wrote: the vendor missed the feed again and wants the date reopened."


@pytest.fixture
def world(tmp_path) -> World:
    return World(tmp_path)


def ids(root: Path) -> dict:
    found = {}
    for file in (root / "voice-learning" / "decision-points").glob("*.jsonl"):
        for line in file.read_text(encoding="utf-8").splitlines():
            point = json.loads(line)
            found[point["id"]] = point["unit"]
    return found


def by_code(points: list) -> dict:
    return {p["shown"]["code"]: p for p in points}


def sent_slack(world: World, space: str, text: str, code: str, at: str = "2026-11-16T16:00", channel: str = "C0LAUNCH01") -> Claude:
    """A session that showed one Slack message, which he approved and which went."""
    s = Claude(world, space)
    given = slack(text, channel=channel)
    s.held("t1", SLACK_SEND, given, f"{at}:00.000Z", code)
    s.prompt(f"approve {code}", f"{at}:30.000Z")
    s.went("t2", SLACK_SEND, given, f"{at}:40.000Z")
    s.write()
    ledger(f"{at}:40Z", SLACK_SEND, given, "approval", s.sid)
    return s


# --- probe 1, blocker 3: a point routed elsewhere leaves the unit it was written to ---------------------------------


def test_a_slack_channel_no_root_holds_is_written_nowhere_until_a_units_transcripts_hold_it(world, capsys):
    """Reshaped in review round 2: the session's unit is never the fallback, so nothing is written on the first run
    and the point goes to the client on the second. A move between units has its test in round 2's file."""
    sent_slack(world, "personal", "Personal session, a client channel, sent before the sync wrote its transcript.", "6a7b8c")
    world.export()
    assert harvest.main(["--write"]) == 0
    assert not ids(world.personal) and not ids(world.client)
    launch_transcript(world)  # the day-end Slack sync: the client's transcripts now hold the channel
    assert harvest.main(["--write"]) == 0
    assert not ids(world.personal) and len(ids(world.client)) == 1


# --- probe 2, blocker 2: a version with no text of its own takes only the send its grant names ----------------------


def two_codex_versions(world: World, grants: bool) -> tuple:
    s = Codex(world, "personal")
    first = email("<p>First note, its words literal in the script.</p>", to="sam@friends.example", account=PERSONAL_ACCOUNT,
                  subject="One")
    second = email("<p>Second note, read from a file.</p>", to="sam@friends.example", account=PERSONAL_ACCOUNT, subject="Two")
    literal = "const r = await tools." + CODEX_GMAIL + "(" + json.dumps(first) + ");"
    filed = 'const args = JSON.parse(await readFile("/outbox/call.json"));\nconst r = await tools.' + CODEX_GMAIL + "(args);"
    s.script("c1", literal, REFUSAL + hold("1aaaaa"), "2026-11-16T17:00:00Z")
    s.script("c2", filed, REFUSAL + hold("2bbbbb"), "2026-11-16T17:01:00Z")
    s.prompt("approve 2bbbbb", "2026-11-16T17:02:00Z")
    s.prompt("approve 1aaaaa", "2026-11-16T17:03:00Z")
    s.script("c3", literal, "Email sent! Message ID: 1", "2026-11-16T17:04:00Z", ran=(("workspace-mcp", "send_gmail_message", first),))
    s.script("c4", filed, "Email sent! Message ID: 2", "2026-11-16T17:05:00Z", ran=(("workspace-mcp", "send_gmail_message", second),))
    path = s.write()
    ledger("2026-11-16T17:04:00Z", CODEX_GMAIL, first, "approval", s.thread)
    ledger("2026-11-16T17:05:00Z", CODEX_GMAIL, second, "approval", s.thread)
    if grants:
        granted("2bbbbb", CODEX_GMAIL, second, "2026-11-16T17:02:00Z", path)
        granted("1aaaaa", CODEX_GMAIL, first, "2026-11-16T17:03:00Z", path)
    return first, second


def test_a_version_whose_script_settles_no_text_takes_only_the_send_its_grant_names(world):
    first, second = two_codex_versions(world, grants=True)
    world.export()
    shown = {code: (p["shown"]["input"], p["shown"]["verified"], p["response"]) for code, p in by_code(harvest.harvest()["points"]).items()}
    assert shown["2bbbbb"] == (second, "grant", "approved-unchanged")  # approved before the first, sent after it
    assert shown["1aaaaa"] == (first, "record", "approved-unchanged")


def test_a_version_whose_code_no_grant_records_keeps_no_text_it_cannot_prove(world):
    first, _ = two_codex_versions(world, grants=False)
    world.export()
    result = harvest.harvest()
    assert list(by_code(result["points"])) == ["1aaaaa"] and by_code(result["points"])["1aaaaa"]["shown"]["input"] == first
    assert result["counts"]["not harvested"]["shown in a script, its text not in the record"] == 1


# --- probe 3, blocker 1: Gmail pairs only the draft the guard released, in its own thread ---------------------------


def test_only_a_draft_the_guard_released_is_paired_with_what_he_sent(world):
    s = Claude(world, "client")
    one = email(DRAFT, thread="18c0000000000aaa")
    two = email("<p>Jordan, Thursday it is.</p>", thread="18c0000000000aaa")
    s.held("t1", GMAIL_DRAFT, one, "2026-11-16T15:00:00.000Z", "8a9b0c")
    s.prompt("Shorter, please.", "2026-11-16T15:01:00.000Z")
    s.held("t2", GMAIL_DRAFT, two, "2026-11-16T15:02:00.000Z", "9b0c1d")
    s.prompt("approve 9b0c1d", "2026-11-16T15:03:00.000Z")
    s.went("t3", GMAIL_DRAFT, two, "2026-11-16T15:03:10.000Z", said="Draft created! Draft ID: r-100")
    s.write()
    ledger("2026-11-16T15:03:10Z", GMAIL_DRAFT, two, "approval", s.sid)
    world.export()
    connector = Connector({"get_gmail_thread_content": THREAD, "search_gmail_messages": IN_SENT})
    after = by_code(harvest.harvest(gmail=connector)["points"])
    assert (after["8a9b0c"]["response"], after["8a9b0c"]["sent"]) == ("edit-requested", None)  # never made, never paired
    assert (after["9b0c1d"]["response"], after["9b0c1d"]["sent"]["text"]) == ("edited-himself", HIS)
    assert [tool for tool, _ in connector.asked] == ["get_gmail_thread_content", "search_gmail_messages"]


# --- probe 4, should-fix 6: every hold the guard words is read -----------------------------------------------------


def test_a_send_time_hold_is_a_version_shown_and_goes_on_its_own_code(world):
    given = slack("See you at 3pm in the lobby.", channel="C0OTHER001")
    said = guards.check_send(SLACK_SEND, given, {"fresh_calendar": {}})
    code = harvest.hold_code(f"PreToolUse:{SLACK_SEND} hook error: {said}")
    assert code and approvals.how(code) in said
    s = Claude(world, "client")
    s.call("t1", SLACK_SEND, given, "2026-11-16T10:00:00.000Z").result(
        "t1", f"PreToolUse:{SLACK_SEND} hook error: {said}", "2026-11-16T10:00:00.000Z", error=True)
    s.prompt(f"approve {code}", "2026-11-16T10:01:00.000Z")
    s.went("t2", SLACK_SEND, given, "2026-11-16T10:01:10.000Z")
    s.write()
    ledger("2026-11-16T10:01:10Z", SLACK_SEND, given, "approval", s.sid)
    world.export()
    result = harvest.harvest()
    point = by_code(result["points"])[code]
    assert (point["response"], point["shown"]["hold"]) == ("approved-unchanged", "send-time")
    assert sum(result["counts"]["versions shown"].values()) == 1
    assert "refused by the guard's own rules before it was shown" not in result["counts"]["not harvested"]


def test_each_hold_the_guard_words_is_read_with_its_kind(tmp_path):
    send = guards.check_send(SLACK_SEND, slack("A plain note.", channel="C0OTHER001"), {})
    timed = guards.check_send(SLACK_SEND, slack("Meet at 4pm today.", channel="C0OTHER001"), {"fresh_calendar": {}})
    from synthesis import paths
    upload = paths.outbox() / "plan.txt"  # the one folder the connector reads a file from
    upload.parent.mkdir(parents=True, exist_ok=True)
    upload.write_text("a plan\n", encoding="utf-8")
    uploads = guards.check_send("mcp__workspace-mcp__update_drive_file", {"file_id": "f1", "file_path": str(upload)}, {})
    unbacked = approvals.unbacked("the session's transcript could not be read", "4c4c4c")
    marked = [f"PreToolUse:{SLACK_SEND} hook error: {text}" for text in (send, timed, uploads, unbacked)]
    assert [harvest.holds(text)[0][1] for text in marked] == ["send", "send-time", "upload", "unbacked"]
    two = REFUSAL + hold("1d1d1d") + "\nthen\n" + REFUSAL + hold("2e2e2e")
    assert harvest.holds(two) == [("1d1d1d", "send"), ("2e2e2e", "send")]
    sender = json.dumps({"status": "needs-approval", "reason": hold("3f3f3f")})
    assert harvest.holds(sender) == [("3f3f3f", "messages-sender")]
    assert harvest.holds(f"PreToolUse:{SLACK_SEND} hook error: This message can't go out as written: a phrase.") == []
    assert harvest.holds("A grep of an old record: " + hold("5a5a5a")) == []  # a hold quoted in a read is none


def test_an_approval_the_record_could_not_back_is_asked_again_and_named_so(world):
    given = slack("Status: on track.", channel="C0STATUS01")
    s = Claude(world, "client")
    s.held("t1", SLACK_SEND, given, "2026-11-16T10:00:00.000Z", "1b1b1b")
    s.prompt("approve 1b1b1b", "2026-11-16T10:01:00.000Z")
    s.call("t2", SLACK_SEND, given, "2026-11-16T10:01:10.000Z").result(
        "t2", f"PreToolUse:{SLACK_SEND} hook error: " + approvals.unbacked("its record shows no such prompt", "2c2c2c"),
        "2026-11-16T10:01:10.000Z", error=True)
    s.prompt("approve 2c2c2c", "2026-11-16T10:02:00.000Z")
    s.went("t3", SLACK_SEND, given, "2026-11-16T10:02:10.000Z")
    s.write()
    ledger("2026-11-16T10:02:10Z", SLACK_SEND, given, "approval", s.sid)
    world.export()
    points = by_code(harvest.harvest()["points"])
    assert (points["1b1b1b"]["response"], points["1b1b1b"]["next"]) == ("reasked-unbacked", points["2c2c2c"]["id"])
    assert (points["2c2c2c"]["response"], points["2c2c2c"]["shown"]["hold"]) == ("approved-unchanged", "unbacked")


def test_a_codex_script_that_held_two_sends_shows_two_versions(world):
    one = email("<p>To Ann.</p>", to="ann@friends.example", account=PERSONAL_ACCOUNT, subject="Ann")
    two = email("<p>To Ben.</p>", to="ben@friends.example", account=PERSONAL_ACCOUNT, subject="Ben")
    js = ("for (const call of [" + json.dumps(one) + ", " + json.dumps(two) + "]) {\n  try { await tools." + CODEX_GMAIL +
          "(call); } catch (e) { text(String(e)); }\n}")
    literal = ("try { await tools." + CODEX_GMAIL + "(" + json.dumps(one) + "); } catch (e) { text(String(e)); }\n"
               "try { await tools." + CODEX_GMAIL + "(" + json.dumps(two) + "); } catch (e) { text(String(e)); }")
    s = Codex(world, "personal")
    s.script("c1", literal, REFUSAL + hold("3d3d3d") + "\n" + REFUSAL + hold("4e4e4e"), "2026-11-16T12:00:00Z")
    s.script("c2", js, REFUSAL + hold("5f5f5f") + "\n" + REFUSAL + hold("6a6a6a"), "2026-11-16T12:05:00Z")
    s.write()
    world.export()
    result = harvest.harvest()
    shown = {code: p["shown"]["input"] for code, p in by_code(result["points"]).items()}
    assert shown == {"3d3d3d": one, "4e4e4e": two}  # a loop's calls are none its literals settle: counted, not guessed
    assert result["counts"]["not harvested"]["shown in a script, its text not in the record"] == 2


# --- probe 5, blocker 2: a ledger line takes only the call its summary names ----------------------------------------


def test_a_ledger_line_takes_only_the_call_its_summary_names(world):
    s = Claude(world, "client")
    long_one = slack("Long status, three paragraphs of it.", channel="C0STATUS01")
    short = slack("Short status.", channel="C0STATUS01")
    other = slack("A sub-agent's note, let through on its own code.", channel="C0ELSE0001")
    s.held("t1", SLACK_SEND, long_one, "2026-11-16T14:00:00.000Z", "7c8d9e")
    s.prompt("Shorter, and send it in the window.", "2026-11-16T14:02:00.000Z")
    s.went("t2", SLACK_SEND, short, "2026-11-16T14:10:00.000Z")
    s.write()
    ledger("2026-11-16T14:09:58Z", SLACK_SEND, other, "approval", s.sid)  # its call is in the sub-agent's own record
    ledger("2026-11-16T14:10:00Z", SLACK_SEND, short, "window", s.sid)
    world.export()
    result = harvest.harvest()
    point = by_code(result["points"])["7c8d9e"]
    assert (point["response"], point["sent"]["how"], point["sent"]["input"]) == ("replaced-window", "window", short)
    assert result["counts"]["not harvested"]["a send the ledger records with no call in the record"] == 1


# --- probe 6, blocker 4: his words are only the prompts that answer a version ---------------------------------------


def test_a_prompt_that_answers_another_conversation_is_no_word_of_his_on_this_one(world):
    s = Claude(world, "personal")
    note = email("<p>Sam, dinner Friday?</p>", to="sam@friends.example", subject="Dinner", account=PERSONAL_ACCOUNT)
    reply = email("<p>Jordan, I will look at the date today.</p>", subject="Feed", account=CLIENT_ACCOUNT)
    s.held("t1", GMAIL_SEND, note, "2026-11-16T10:00:00.000Z", "1a1a1a")
    s.prompt("Draft a reply to Jordan. His email:\n" + JORDAN, "2026-11-16T10:05:00.000Z")
    s.held("t2", GMAIL_SEND, reply, "2026-11-16T10:07:00.000Z", "2b2b2b")
    s.write()
    world.export()
    points = by_code(harvest.harvest()["points"])
    sam, jordan = points["1a1a1a"], points["2b2b2b"]
    assert (sam["unit"], jordan["unit"], sam["response"]) == (world.personal.name, world.client.name, "dropped")
    assert [(w["text"], w["reason"]) for w in sam["his_words"]] == [(None, "another conversation")]
    assert sam["his_words"][0]["pointer"]["session"] == s.sid
    assert JORDAN not in json.dumps(list(points.values()))


@pytest.mark.parametrize("pasted", [
    "Use this, from his mail:\nFrom: Jordan Rivera <jordan@client.example>\nSent: Monday, November 16, 2026 9:00 AM\n"
    "Subject: Feed\n\nThe vendor missed the feed.",
    "Make it like this: " + "a line of the note he pasted. " * 40,
])
def test_a_prompt_that_carries_pasted_text_counts_as_his_answer_and_is_kept_as_a_pointer(world, pasted):
    s = Claude(world, "client")
    s.held("t1", SLACK_SEND, slack("First version."), "2026-11-16T10:00:00.000Z", "1f1f1f")
    s.prompt(pasted, "2026-11-16T10:01:00.000Z")
    s.held("t2", SLACK_SEND, slack("Second version."), "2026-11-16T10:02:00.000Z", "2a2a2a")
    s.write()
    world.export()
    first = by_code(harvest.harvest()["points"])["1f1f1f"]
    assert first["response"] == "edit-requested"
    assert [(w["text"], w["reason"]) for w in first["his_words"]] == [(None, "pasted text")]
    assert "vendor missed" not in json.dumps(first) and "he pasted" not in json.dumps(first)


# --- blocker 5 and should-fix 7: the write names its units and checks them all before it writes one ---------------


def test_the_write_refuses_unless_the_config_names_the_units(world, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(world.tmp / "home"))  # the fallback roots are every ~/workspaces/*/ai-knowledge-*
    sent_slack(world, "client", "A client note.", "3a3a3a")
    world.export()
    config = dict(world.config)
    del config["knowledge_roots"]
    from synthesis import paths
    paths.config_file().write_text(json.dumps(config), encoding="utf-8")
    assert harvest.main(["--write"]) == 2
    assert "knowledge_roots" in capsys.readouterr().err
    assert not list(world.tmp.rglob("voice-learning"))


def test_a_unit_whose_files_cannot_be_read_stops_the_write_before_any_unit_is_written(world, capsys):
    launch_transcript(world)
    synced_channels(world, world.personal, "C0HOME0001")
    sent_slack(world, "client", "A client note.", "3a3a3a")
    sent_slack(world, "personal", "A personal note.", "4b4b4b", at="2026-11-16T17:00", channel="C0HOME0001")
    world.export()
    assert harvest.main(["--write"]) == 0
    month = world.personal / "voice-learning" / "decision-points" / "2026-11.jsonl"
    month.write_text(month.read_text(encoding="utf-8") + "not a decision point\n", encoding="utf-8")
    sent_slack(world, "client", "Another client note.", "5c5c5c", at="2026-11-16T18:00")
    world.export()
    before = {f: f.read_bytes() for f in world.spaces.rglob("voice-learning/**/*") if f.is_file()}
    capsys.readouterr()
    assert harvest.main(["--write"]) == 2  # the client's unit sorts first: it is still as it was
    assert {f: f.read_bytes() for f in world.spaces.rglob("voice-learning/**/*") if f.is_file()} == before
    assert "2026-11.jsonl" in capsys.readouterr().err


def test_the_script_reader_never_raises(tmp_path):
    send = "mcp__workspace_mcp__send_gmail_message"
    deep = "await tools." + send + "(" + "[" * 4000 + "]" * 4000 + ");"
    found = codex.calls(deep, lambda name: name == send)
    assert len(found) == 1 and found[0][1] is None and found[0][2]
    dotted = "a.`x`;\nawait tools." + send + "({body: 'ok'});"
    assert codex.calls(dotted, lambda name: name == send) == [(send, {"body": "ok"}, "")]


def test_a_drafts_folder_revision_that_is_not_utf8_is_read_with_replacement(world):
    git(world.client, "init", "-q")
    draft = world.client / "drafts" / "2026-11-17-status-slack.md"
    draft.parent.mkdir(parents=True)
    draft.write_bytes(b"# Status\n\n```\nWe ship Thursday \xff\xfe if the data lands.\n```\n")
    git(world.client, "add", "-A")
    git(world.client, "commit", "-q", "-m", "first", at="2026-11-17T09:00:00Z")
    draft.write_bytes(b"# Status\n\n```\nWe ship Thursday.\n```\n")
    git(world.client, "add", "-A")
    git(world.client, "commit", "-q", "-m", "second", at="2026-11-17T09:30:00Z")
    world.export()
    points = [p for p in harvest.harvest()["points"] if p["source"] == "drafts-folder"]
    assert sorted(p["response"] for p in points) == ["superseded", "unresolved"]


def test_the_dry_run_of_the_runtimes_own_copy_runs_with_no_code():
    """As the Procedure runs it: the runtime's own copy of the harvester, by its absolute path, with -s. The guard lets a
    script of the release it runs from run as the release holds it (here the checkout is that release). Any other copy,
    a checkout's or a plugin folder's, reads the sealed send records through synthesis's own paths, so the guard must
    prove it writes none of them; the installed 5.41.0 guard could not read one in its time and asked for a code."""
    script = SKILL / "scripts" / "voice_harvest.py"
    verdict = guards.check("Bash", {"command": f"python3 -s {script} --since 2026-12-01"}, {}, str(SKILL),
                           {"session_id": "dry-run", "transcript_path": ""})
    assert verdict is None, verdict


# --- found while fixing round 1: a draft tool's point waits for what he sent ----------------------------------------


def test_a_released_gmail_draft_is_unresolved_and_a_draft_made_in_its_place_is_never_what_he_sent(world):
    s = Claude(world, "client")
    one = email(DRAFT, thread="18c0000000000aaa")
    two = email("<p>Jordan, Thursday it is.</p>", thread="18c0000000000aaa")
    s.held("t1", GMAIL_DRAFT, one, "2026-11-16T15:00:00.000Z", "1c2d3e")
    s.prompt("Shorter, and draft it in the window.", "2026-11-16T15:01:00.000Z")
    s.went("t2", GMAIL_DRAFT, two, "2026-11-16T15:02:00.000Z", said="Draft created! Draft ID: r-101")
    s.write()
    ledger("2026-11-16T15:02:00Z", GMAIL_DRAFT, two, "window", s.sid)
    world.export()
    point = by_code(harvest.harvest()["points"])["1c2d3e"]
    assert (point["response"], point["sent"], point["draft"], point["lane"]) == ("replaced-window", None, None, "principal")


def test_a_batch_entry_that_makes_a_draft_waits_for_what_he_sent(world):
    s = Claude(world, "client")
    given = email(DRAFT, thread="18c0000000000aaa")
    s.prompt("approve 7d7d7d", "2026-11-16T13:10:00.000Z")
    s.write()
    digest = batch([{"tool": GMAIL_DRAFT, "input": given}], "7d7d7d", s.sid, "2026-11-16T13:08:00Z", "2026-11-16T13:10:00Z",
                   {0: "2026-11-16T13:11:00Z"})
    ledger("2026-11-16T13:11:00Z", GMAIL_DRAFT, given, f"batch:{digest[:12]}:0", s.sid)
    world.export()
    point = next(p for p in harvest.harvest()["points"] if p["source"] == "batch")
    assert (point["response"], point["sent"], point["draft"]["how"], point["lane"]) == (
        "unresolved", None, f"batch:{digest[:12]}:0", "principal")
    paired = next(p for p in harvest.harvest(gmail=Connector({"get_gmail_thread_content": THREAD, "search_gmail_messages": IN_SENT}))[
        "points"] if p["source"] == "batch")
    assert (paired["response"], paired["sent"]["text"]) == ("edited-himself", HIS)


# --- found while fixing round 1: an error ends in exit 2, and its line quotes no record ------------------------------


@pytest.mark.parametrize("error", [KeyError, TypeError, ValueError, AttributeError])
def test_an_error_the_harvester_did_not_expect_exits_2_and_its_line_quotes_no_record(world, monkeypatch, capsys, error):
    def broken(*args, **kwargs):
        raise error("Jordan, the vendor missed the feed again.")
    monkeypatch.setattr(harvest, "harvest", broken)
    assert harvest.main([]) == 2
    said = capsys.readouterr()
    assert error.__name__ in said.err and "vendor" not in said.err + said.out
    assert "nothing was written" in said.err


def test_a_rule_origins_file_that_is_no_json_is_named_with_its_line(world, capsys):
    origins = world.tmp / "origins.jsonl"
    origins.write_text('{"rule": "no exclamation marks", "code": "1a1a1a"}\nnot json\n', encoding="utf-8")
    world.export()
    assert harvest.main(["--origins", str(origins)]) == 2
    assert f"{origins}:2" in capsys.readouterr().err


def test_a_write_that_stops_partway_says_how_far_it_got_and_the_same_command_finishes_it(world, monkeypatch, capsys):
    launch_transcript(world)
    synced_channels(world, world.personal, "C0HOME0001")
    sent_slack(world, "client", "A client note.", "3a3a3a")
    sent_slack(world, "personal", "A personal note.", "4b4b4b", at="2026-11-16T17:00", channel="C0HOME0001")
    world.export()
    real, done = harvest.os.replace, []

    def full(made, target):  # the disk fills after the first file is in place
        if done:
            raise OSError(28, "No space left on device", str(target))
        real(made, target)
        done.append(target)
    monkeypatch.setattr(harvest.os, "replace", full)
    assert harvest.main(["--write"]) == 2
    monkeypatch.setattr(harvest.os, "replace", real)
    said = capsys.readouterr().err
    assert "PARTLY WRITTEN" in said and "1 of 4 files" in said and "No space left on device" in said
    assert [f.name for f in world.spaces.rglob(".*") if f.is_file()] == []  # no file left half-written beside one
    assert harvest.main(["--write"]) == 0
    assert len(ids(world.client)) == 1 and len(ids(world.personal)) == 1
