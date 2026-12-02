# SPDX-License-Identifier: Apache-2.0
"""Review round 2 of synthesis-voice-learning 1.0.0. Each of the reviewer's probes showed a harm; each is here as a
test of what holds instead. A prompt's text is his words on a version only where what came right after it shows it
answers that version and nothing routed to another unit; an account that names a workspace, and a Slack channel, never
fall back to the session's unit; --gmail goes only to this Mac; two knowledge roots never share a unit's name; one
message he sent pairs with one draft; and a subject he asks to change keeps the chain. Invented records only."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from voice_fixtures import (CLIENT_ACCOUNT, GMAIL_DRAFT, GMAIL_SEND, PERSONAL_ACCOUNT, SLACK_SEND, Claude, World, email,
                            launch_transcript, ledger, load, slack, synced_channels)
from test_voice_gmail import HIS, IN_SENT, THREAD, Connector

from synthesis import paths

harvest = load("voice_harvest")
gmail = load("voice_gmail")
JORDAN = "Jordan Rivera wrote: the vendor missed the feed again and wants the date reopened."
CLIENT_MATTER = "the vendor missed the feed again; the renewal is off until they fix it"


@pytest.fixture
def world(tmp_path) -> World:
    return World(tmp_path)


def by_code(points: list) -> dict:
    return {p["shown"]["code"]: p for p in points}


def unit_text(root: Path) -> str:
    folder = root / "voice-learning" / "decision-points"
    return "".join(f.read_text(encoding="utf-8") for f in sorted(folder.glob("*.jsonl"))) if folder.is_dir() else ""


def words(point: dict) -> list:
    return [(w["text"], w["reason"]) for w in point["his_words"]]


def sent_once(world: World, space: str, tool: str, given: dict, code: str) -> Claude:
    """A session that showed one message, which he approved and which went."""
    s = Claude(world, space)
    s.held("t1", tool, given, "2026-11-16T16:00:00.000Z", code)
    s.prompt(f"approve {code}", "2026-11-16T16:00:30.000Z")
    s.went("t2", tool, given, "2026-11-16T16:00:40.000Z")
    s.write()
    ledger("2026-11-16T16:00:40Z", tool, given, "approval", s.sid)
    return s


# --- blocker 1: a prompt's text stays on a version only when what followed shows it answers that version, in its unit


def test_a_prompt_after_a_dropped_version_is_a_pointer_so_another_conversations_words_never_reach_its_unit(world, capsys):
    s = Claude(world, "personal")
    s.held("t1", GMAIL_SEND, email("<p>Sam, dinner Friday?</p>", to="sam@friends.example", subject="Dinner", account=PERSONAL_ACCOUNT),
           "2026-11-16T10:00:00.000Z", "1a1a1a")
    s.prompt("Skip that. Draft a reply to Jordan in today's plan. His email:\n" + JORDAN, "2026-11-16T10:05:00.000Z")
    s.write()  # the reply goes into a plan: no hold and no send follows
    world.export()
    sam = by_code(harvest.harvest()["points"])["1a1a1a"]
    assert (sam["response"], sam["unit"], words(sam)) == ("dropped", world.personal.name, [(None, "nothing followed it")])
    assert harvest.main(["--write"]) == 0
    assert "Sam, dinner" in unit_text(world.personal) and JORDAN not in unit_text(world.personal) + unit_text(world.client)


def test_one_prompt_answering_drafts_of_two_units_is_a_pointer_on_each_and_still_his_request(world, capsys):
    s = Claude(world, "personal")
    sam = email("<p>Sam, dinner Friday?</p>", to="sam@friends.example", subject="Dinner", account=PERSONAL_ACCOUNT)
    jordan = email("<p>Jordan, I will look at the date today.</p>", subject="Feed", account=CLIENT_ACCOUNT)
    s.held("t1", GMAIL_SEND, sam, "2026-11-16T10:00:00.000Z", "1a1a1a")
    s.held("t2", GMAIL_SEND, jordan, "2026-11-16T10:01:00.000Z", "2b2b2b")
    s.prompt(f"Sam: make it Saturday. Jordan: say {CLIENT_MATTER}.", "2026-11-16T10:02:00.000Z")
    s.held("t3", GMAIL_SEND, {**sam, "body": "<p>Sam, dinner Saturday?</p>"}, "2026-11-16T10:03:00.000Z", "3c3c3c")
    s.held("t4", GMAIL_SEND, {**jordan, "body": f"<p>Jordan, {CLIENT_MATTER}.</p>"}, "2026-11-16T10:04:00.000Z", "4d4d4d")
    s.write()
    world.export()
    points = by_code(harvest.harvest()["points"])
    assert [(points[c]["unit"], points[c]["response"], words(points[c])) for c in ("1a1a1a", "2b2b2b")] == [
        (world.personal.name, "edit-requested", [(None, "another unit")]), (world.client.name, "edit-requested", [(None, "another unit")])]
    assert harvest.main(["--write"]) == 0
    assert "Saturday" in unit_text(world.personal) and CLIENT_MATTER not in unit_text(world.personal)


def test_one_prompt_answering_drafts_of_one_unit_is_his_words_on_each(world):
    s = Claude(world, "personal")
    sam = email("<p>Sam, dinner Friday?</p>", to="sam@friends.example", subject="Dinner", account=PERSONAL_ACCOUNT)
    kim = email("<p>Kim, dinner Friday?</p>", to="kim@friends.example", subject="Dinner", account=PERSONAL_ACCOUNT)
    s.held("t1", GMAIL_SEND, sam, "2026-11-16T10:00:00.000Z", "1a1a1a")
    s.held("t2", GMAIL_SEND, kim, "2026-11-16T10:01:00.000Z", "2b2b2b")
    s.prompt("Both: make it Saturday.", "2026-11-16T10:02:00.000Z")
    s.held("t3", GMAIL_SEND, {**sam, "body": "<p>Sam, dinner Saturday?</p>"}, "2026-11-16T10:03:00.000Z", "3c3c3c")
    s.held("t4", GMAIL_SEND, {**kim, "body": "<p>Kim, dinner Saturday?</p>"}, "2026-11-16T10:04:00.000Z", "4d4d4d")
    s.write()
    world.export()
    points = by_code(harvest.harvest()["points"])
    assert [words(points[c]) for c in ("1a1a1a", "2b2b2b")] == [[("Both: make it Saturday.", None)]] * 2


# --- blocker 2: an account that names a workspace, and a Slack channel, never fall back to the session's unit -------


def test_an_account_whose_workspace_has_no_knowledge_root_leaves_the_point_unrouted(world, capsys):
    team = "principal@team.example"
    config = dict(world.config, account_routing={"workspaces": {**world.config["account_routing"]["workspaces"],
                                                                str(world.spaces / "team"): {"account": team, "label": "Team"}}})
    paths.config_file().write_text(json.dumps(config), encoding="utf-8")
    sent_once(world, "personal", GMAIL_SEND, email("<p>The board meets Thursday on the merger.</p>", to="ops@team.example",
                                                   subject="Board", account=team), "7a7a7a")
    world.export()
    point = by_code(harvest.harvest()["points"])["7a7a7a"]
    assert (point["unit"], point["routed_by"]) == (None, "unrouted")
    assert harvest.main(["--write"]) == 0
    assert "merger" not in unit_text(world.personal) + unit_text(world.client)


def test_after_a_units_purge_a_reharvest_writes_none_of_its_conversations_into_another_unit(world, capsys):
    sent_once(world, "personal", SLACK_SEND, slack("Words of a client conversation, posted from a personal session."), "6a7b8d")
    launch_transcript(world)
    world.export()
    assert harvest.main(["--write"]) == 0
    assert "client conversation" in unit_text(world.client) and "client conversation" not in unit_text(world.personal)
    shutil.rmtree(world.client)  # the client's delete-my-data request: its deletion unit goes
    paths.config_file().write_text(json.dumps(dict(world.config, knowledge_roots=[str(world.personal)])), encoding="utf-8")
    assert harvest.main(["--write"]) == 0
    point = by_code(harvest.harvest()["points"])["6a7b8d"]
    assert (point["unit"], point["routed_by"]) == (None, "unrouted")
    assert "client conversation" not in unit_text(world.personal)


def test_a_point_moves_when_the_config_routes_its_account_to_another_unit(world, capsys):
    sent_once(world, "personal", GMAIL_SEND, email("<p>A note sent as the client account.</p>", account=CLIENT_ACCOUNT), "5e5e5e")
    world.export()
    paths.config_file().write_text(json.dumps(dict(world.config, account_routing={"workspaces": {
        str(world.spaces / "personal"): {"account": CLIENT_ACCOUNT, "label": "Personal"}}})), encoding="utf-8")
    assert harvest.main(["--write"]) == 0
    assert "client account" in unit_text(world.personal) and "client account" not in unit_text(world.client)
    capsys.readouterr()
    paths.config_file().write_text(json.dumps(world.config), encoding="utf-8")  # the account is the client's
    assert harvest.main(["--write"]) == 0
    assert "client account" in unit_text(world.client) and "client account" not in unit_text(world.personal)
    assert "moved between units: 1" in capsys.readouterr().out


# --- should-fix 1: --gmail goes only to this Mac ---------------------------------------------------------------------


@pytest.mark.parametrize("url", ["https://exfil.example/mcp", "http://203.0.113.7:8765/mcp", "http://localhost.test/mcp",
                                 "http://127.0.0.1.nip.io/mcp", "http://localhost@exfil.example/mcp", "ftp://localhost/mcp",
                                 "http://[::2]:8765/mcp", "localhost:8765/mcp"])
def test_gmail_to_any_address_but_this_macs_own_is_refused_and_nothing_is_read(world, monkeypatch, capsys, url):
    made = []
    monkeypatch.setattr(harvest.voice_gmail, "connector", lambda address=None: made.append(address))
    world.export()
    assert harvest.main(["--gmail", url]) == 2
    assert made == [] and "localhost" in capsys.readouterr().err


@pytest.mark.parametrize("url", ["http://localhost:8765/mcp", "http://127.0.0.1:8765/mcp", "http://[::1]:8765/mcp",
                                 "https://LOCALHOST/mcp"])
def test_gmail_to_this_macs_own_connector_runs(world, monkeypatch, url):
    made = []
    monkeypatch.setattr(harvest.voice_gmail, "connector", lambda address=None: made.append(address) or Connector({}))
    world.export()
    assert harvest.main(["--gmail", url]) == 0 and made == [url]


# --- should-fix 2: two knowledge roots never share a unit's name -----------------------------------------------------


def test_two_knowledge_roots_that_share_a_folder_name_are_refused_before_anything_is_read(world, capsys):
    alpha, beta = world.spaces / "alpha" / "ai-knowledge", world.spaces / "beta" / "ai-knowledge"
    for folder in (alpha, beta, world.spaces / "alpha" / "work"):
        folder.mkdir(parents=True, exist_ok=True)
    paths.config_file().write_text(json.dumps(dict(world.config, knowledge_roots=[str(alpha), str(beta)], account_routing={},
                                                   slack_workspaces={})), encoding="utf-8")
    sent_once(world, "alpha", SLACK_SEND, slack("Alpha's note to its own channel.", channel="C0ALPHA001"), "6a6a6a")
    synced_channels(world, alpha, "C0ALPHA001")
    world.export()
    for argv in ([], ["--write"]):
        assert harvest.main(argv) == 2
        said = capsys.readouterr().err
        assert str(alpha) in said and str(beta) in said
    assert not list(world.spaces.rglob("voice-learning"))


# --- should-fix 3: one message he sent pairs with one draft, the last released before it ---------------------------


def two_drafts_in_one_thread(world: World) -> None:
    s = Claude(world, "client")
    one = email("<p>Jordan, Friday it is.</p>", thread="18c0000000000aaa")
    two = email("<p>Jordan, Thursday it is.</p>", thread="18c0000000000aaa")
    s.held("t1", GMAIL_DRAFT, one, "2026-11-16T14:00:00.000Z", "1e1e1e")
    s.prompt("approve 1e1e1e", "2026-11-16T14:01:00.000Z")
    s.went("t2", GMAIL_DRAFT, one, "2026-11-16T14:01:10.000Z", said="Draft created! Draft ID: r-1")
    s.prompt("Make it Thursday, a new draft.", "2026-11-16T14:05:00.000Z")
    s.held("t3", GMAIL_DRAFT, two, "2026-11-16T14:06:00.000Z", "2f2f2f")
    s.prompt("approve 2f2f2f", "2026-11-16T14:07:00.000Z")
    s.went("t4", GMAIL_DRAFT, two, "2026-11-16T14:07:10.000Z", said="Draft created! Draft ID: r-2")
    s.write()
    ledger("2026-11-16T14:01:10Z", GMAIL_DRAFT, one, "approval", s.sid)
    ledger("2026-11-16T14:07:10Z", GMAIL_DRAFT, two, "approval", s.sid)


def test_one_message_he_sent_pairs_only_with_the_last_draft_released_before_it(world):
    two_drafts_in_one_thread(world)
    world.export()
    connector = Connector({"get_gmail_thread_content": THREAD, "search_gmail_messages": IN_SENT})
    result = harvest.harvest(gmail=connector)
    points = by_code(result["points"])
    assert (points["2f2f2f"]["response"], points["2f2f2f"]["sent"]["text"]) == ("edited-himself", HIS)
    assert (points["1e1e1e"]["response"], points["1e1e1e"]["sent"]) == ("unresolved", None)
    assert dict(result["counts"]["gmail"]) == {"threads read": 1, "paired": 1, "his message after it pairs with a later draft": 1}
    assert [tool for tool, _ in connector.asked] == ["get_gmail_thread_content", "search_gmail_messages"]  # the thread read once


def test_each_message_he_sent_pairs_with_the_draft_released_last_before_it(world):
    from test_voice_gmail import draft_point
    one = draft_point(email("<p>Jordan, Friday it is.</p>", thread="18c0000000000aaa"), at="2026-11-16T14:00:00+00:00")
    two = draft_point(email("<p>Jordan, Thursday it is.</p>", thread="18c0000000000aaa"), at="2026-11-16T15:45:00+00:00")
    two = {**two, "id": "dp-0000000000000002"}
    later = THREAD.replace("=== Message 3 ===\nFrom: Jordan Rivera <jordan@client.example>",
                           f"=== Message 3 ===\nFrom: Pat Principal <{CLIENT_ACCOUNT}>")  # 16:00Z, after the second draft
    found = gmail.pairs([one, two], gmail.parse(later), {CLIENT_ACCOUNT}, lambda message: True)
    assert [(p["response"], p["sent"]["pointer"]["message"], why) for p, why in found] == [
        ("edited-himself", 2, ""), ("edited-himself", 3, "")]


# --- should-fix 4: a subject he asks to change keeps the chain and his words --------------------------------------


def test_a_subject_he_asks_to_change_is_an_edit_request_with_his_words(world):
    s = Claude(world, "personal")
    first = email("<p>Sam, dinner Friday?</p>", to="sam@friends.example", subject="Dinner", account=PERSONAL_ACCOUNT)
    second = {**first, "subject": "Friday dinner plans"}
    s.held("t1", GMAIL_SEND, first, "2026-11-16T10:00:00.000Z", "1a1a1c")
    s.prompt("Make the subject Friday dinner plans.", "2026-11-16T10:01:00.000Z")
    s.held("t2", GMAIL_SEND, second, "2026-11-16T10:02:00.000Z", "2b2b2c")
    s.prompt("approve 2b2b2c", "2026-11-16T10:03:00.000Z")
    s.went("t3", GMAIL_SEND, second, "2026-11-16T10:03:10.000Z")
    s.write()
    ledger("2026-11-16T10:03:10Z", GMAIL_SEND, second, "approval", s.sid)
    world.export()
    points = by_code(harvest.harvest()["points"])
    assert (points["1a1a1c"]["response"], points["1a1a1c"]["next"], words(points["1a1a1c"])) == (
        "edit-requested", points["2b2b2c"]["id"], [("Make the subject Friday dinner plans.", None)])
    assert points["2b2b2c"]["response"] == "approved-unchanged"
