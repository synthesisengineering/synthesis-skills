"""A42: a sub-agent's browser call is judged by its own selection, in its own record.

Claude Code hands a sub-agent's hook its session's id and its session's transcript, with the sub-agent's id beside
them as `agent_id` (`agent_type` names its kind; the main thread of an `--agent` session has a type and no id). It
keeps the sub-agent's calls in a record of its own, below the session's: <session>/subagents/agent-<id>.jsonl, a
workflow's agents a folder deeper (subagents/workflows/<run>/). On 2026-11-19 at 20:37 a sub-agent selected its
workspace's browser, was told 'Selected browser', and the guard refused its next browser call three times: it read the
session's record, where that selection is not. Read so, a sub-agent that never selected could also pass on its
session's selection. Every record here is a made-up file in a temporary Claude home: no browser, login or secret."""

import json
import os
import re
from pathlib import Path

import pytest

from synthesis import board, guards, paths

PERSONAL, TEAM = "DEV-PERSONAL-0001", "DEV-TEAM-0002"
PAGE = {"url": "https://example.com/next"}
OK = 'Selected browser "Browser 1".'
HANDED_BACK = "hand the browser step back to the session that started it"


def _write(record: Path, *calls, agent: str = "") -> Path:
    """A Claude Code record with select_browser calls: (id, device, the result's text or None). A sub-agent's lines carry
    its id and its session's, marked as a side chain, as Claude Code writes them."""
    marks = {"isSidechain": True, "agentId": agent, "sessionId": "S1"} if agent else {"isSidechain": False, "sessionId": "S1"}
    lines = []
    for ident, device, text in calls:
        lines.append({**marks, "type": "assistant", "message": {"content": [{"type": "tool_use", "id": ident,
                      "name": guards.BROWSER + "select_browser", "input": {"deviceId": device}}]}})
        if text is not None:
            lines.append({**marks, "type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": ident,
                          "content": [{"type": "text", "text": text}]}]}})
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return record


def _main(folder: Path, started: Path, sid: str) -> Path:
    """Where Claude Code keeps a session's record in a configuration folder: projects/<its start folder>/<id>.jsonl."""
    return folder / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(started)) / f"{sid}.jsonl"


def _own(main: Path, agent: str, *below: str) -> Path:
    """Where Claude Code keeps a sub-agent's record: beside its session's, in <session>/subagents/, `below` for a
    workflow's agents."""
    return main.with_suffix("").joinpath("subagents", *below, f"agent-{agent}.jsonl")


def _sub(main: Path, agent: str, sid: str = "S1", call: str = "") -> dict:
    """The hook payload of a sub-agent's call: its session's id and record, its own id and kind, and the call's id."""
    return {"session_id": sid, "transcript_path": str(main), "agent_id": agent, "agent_type": "general-purpose",
            **({"tool_use_id": call} if call else {})}


def _call(tool: str, given: dict, config: dict, cwd: Path, session: dict):
    return guards.check(guards.BROWSER + tool, given, config, cwd=str(cwd), session=session)


@pytest.fixture
def space(tmp_path):
    """A workspace mapped to its browser, session S1 started there, and S1's record where Claude Code keeps it, in the
    Claude home the conftest names."""
    personal = tmp_path / "personal"
    personal.mkdir()
    config = {"browser_routing": {"workspaces": {str(personal): {"device": PERSONAL, "label": "personal"}}}}
    board.touch("S1", cwd=str(personal))
    return personal, config, _write(_main(Path(os.environ["CLAUDE_CONFIG_DIR"]), personal, "S1"))


@pytest.mark.parametrize("below", [(), ("workflows", "wf_1")], ids=["sub-agent", "workflow-agent"])
def test_a_subagent_that_selects_its_device_then_calls_the_browser_is_let_through(space, below):
    """The incident: the sub-agent's own record shows its selection succeeded, so its next call passes; until it shows
    the result, the call waits, as the session's own does."""
    personal, config, main = space
    mine = _sub(main, "a1")
    _write(_own(main, "a1", *below), ("toolu_9", PERSONAL, None), agent="a1")  # its select_browser, no result yet
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, {**mine, "tool_use_id": "toolu_9"}) is None
    waits = _call("navigate", PAGE, config, personal, mine) or ""
    assert "has not reported success" in waits, waits
    _write(_own(main, "a1", *below), ("toolu_9", PERSONAL, OK), agent="a1")
    assert _call("navigate", PAGE, config, personal, mine) is None  # refused here on 2026-11-19
    assert _call("computer", {"action": "screenshot"}, config, personal, mine) is None
    kept = paths.read_json(paths.approvals() / "browser.json")
    assert (kept["session"], kept["agent"], kept["device"], kept["call"], kept["confirmed"]) == ("S1", "a1", PERSONAL, "toolu_9", True)
    assert waits.startswith("This sub-agent's last select_browser"), waits


def test_a_subagent_that_never_selected_is_held_even_when_its_parent_selected(space):
    """The other way round: the session's own selection, or another sub-agent's, never lets a sub-agent through. A
    selection in the sub-agent's record from before the latest one counts for nothing."""
    personal, config, main = space
    parent = {"session_id": "S1", "transcript_path": str(main)}
    _write(main, ("toolu_1", PERSONAL, OK))
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, {**parent, "tool_use_id": "toolu_1"}) is None
    assert _call("navigate", PAGE, config, personal, parent) is None
    _write(_own(main, "a1"), agent="a1")  # a sub-agent that never selected
    said = _call("navigate", PAGE, config, personal, _sub(main, "a1")) or ""
    assert "made by session S1, at" in said and "not by this sub-agent" in said and f"deviceId {PERSONAL}" in said, said
    _write(_own(main, "a2"), ("toolu_5", PERSONAL, OK), agent="a2")  # its selection, made before its session's
    assert "made by session S1, at" in (_call("navigate", PAGE, config, personal, _sub(main, "a2")) or "")
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, _sub(main, "a2", call="toolu_5")) is None
    assert _call("navigate", PAGE, config, personal, _sub(main, "a2")) is None
    said = _call("navigate", PAGE, config, personal, _sub(main, "a1")) or ""
    assert "made by sub-agent a2 of session S1, at" in said and "not by this sub-agent" in said, said


def test_a_parents_own_selection_still_works_as_before(space):
    """The session's main thread keeps today's rule in today's words, and its record keeps today's keys; the main thread
    of an `--agent` session, which names its type and no id, is the session. A sub-agent's selection moves the shared
    extension, so it re-arms the session, as another session's does."""
    personal, config, main = space
    parent = {"session_id": "S1", "transcript_path": str(main)}
    _write(main, ("toolu_1", PERSONAL, None))
    assert _call("navigate", PAGE, config, personal, parent) == (
        "No browser is selected for this session; the extension is shared, so its browser or tab group may have changed. Call "
        f"list_connected_browsers, then select_browser with deviceId {PERSONAL} (personal), before any other browser call.")
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, {**parent, "tool_use_id": "toolu_1"}) is None
    assert "This session's last select_browser" in (_call("navigate", PAGE, config, personal, parent) or "")
    _write(main, ("toolu_1", PERSONAL, OK))
    assert _call("navigate", PAGE, config, personal, parent) is None
    assert _call("navigate", PAGE, config, personal, {**parent, "agent_type": "reviewer"}) is None
    assert set(paths.read_json(paths.approvals() / "browser.json")) == {"device", "session", "call", "at", "confirmed"}
    _write(_own(main, "a1"), ("toolu_7", PERSONAL, OK), agent="a1")
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, _sub(main, "a1", call="toolu_7")) is None
    assert _call("navigate", PAGE, config, personal, _sub(main, "a1")) is None
    said = _call("navigate", PAGE, config, personal, parent) or ""
    assert "made by sub-agent a1 of session S1, at" in said and "not by this one" in said, said
    _write(main, ("toolu_1", PERSONAL, OK), ("toolu_2", PERSONAL, OK))
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, {**parent, "tool_use_id": "toolu_2"}) is None
    assert _call("navigate", PAGE, config, personal, parent) is None
    paths.write_json(paths.approvals() / "browser.json", {"device": PERSONAL, "at": 0, "confirmed": True})  # names no one
    assert "No browser is selected for this session" in (_call("navigate", PAGE, config, personal, parent) or "")
    assert "No browser is selected for this sub-agent" in (_call("navigate", PAGE, config, personal, _sub(main, "a1")) or "")


@pytest.mark.parametrize("agent", ["", "a1"], ids=["session", "sub-agent"])
def test_a_selection_is_confirmed_by_its_own_result_alone(space, agent):
    """Review round 1 of A42: the newest select_browser the record held confirmed a selection, so while the newest call's
    line was not yet written, or cut short, an older success confirmed it; Claude Code writes its records as it goes. The
    selection keeps its hook payload's tool_use_id, and only that call's own result, in the record of the agent that made
    it, confirms it: the session's main thread and a sub-agent alike."""
    personal, config, main = space
    record, payload = (_own(main, agent), _sub(main, agent)) if agent else (main, {"session_id": "S1", "transcript_path": str(main)})
    older = ("toolu_1", PERSONAL, OK)
    _write(record, older, agent=agent)
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, {**payload, "tool_use_id": "toolu_2"}) is None
    assert "has not reported success" in (_call("navigate", PAGE, config, personal, payload) or "")  # its line not yet written
    with record.open("a", encoding="utf-8") as handle:  # its line cut short
        handle.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "toolu_2",
                     "name": guards.BROWSER + "select_browser", "input": {"deviceId": PERSONAL}}]}})[:-20])
    assert "has not reported success" in (_call("navigate", PAGE, config, personal, payload) or "")
    for later in [("toolu_2", PERSONAL, None)], [("toolu_2", PERSONAL, "Browser not connected"), ("toolu_3", PERSONAL, OK)]:
        _write(record, older, *later, agent=agent)  # its call with no result yet; its error, though another call succeeded
        assert "has not reported success" in (_call("navigate", PAGE, config, personal, payload) or ""), later
    _write(record, older, ("toolu_2", PERSONAL, OK), agent=agent)
    assert _call("navigate", PAGE, config, personal, payload) is None


def _layout(case: str, main: Path, tmp_path: Path) -> dict:
    """A sub-agent's payload whose record the guard must not take for its own; each one shows a selection that succeeded."""
    outside = tmp_path / "outside"
    outside.mkdir()
    if case == "missing":  # no record of it at all
        return _sub(main, "a1")
    if case == "elsewhere":  # a session record outside Claude Code's folder, its sub-agent's beside it
        elsewhere = _main(tmp_path / "copy-of-a-claude-home", tmp_path / "personal", "S1")
        _write(_own(_write(elsewhere), "a1"), ("toolu_9", PERSONAL, OK), agent="a1")
        return _sub(elsewhere, "a1")
    if case == "linked-folder":  # its session's subagents/ folder leads outside
        _write(outside / "agent-a1.jsonl", ("toolu_9", PERSONAL, OK), agent="a1")
        main.with_suffix("").mkdir(parents=True)
        main.with_suffix("").joinpath("subagents").symlink_to(outside, target_is_directory=True)
        return _sub(main, "a1")
    if case == "linked-record":  # the record itself leads outside
        _write(outside / "agent-a1.jsonl", ("toolu_9", PERSONAL, OK), agent="a1")
        _own(main, "a1").parent.mkdir(parents=True)
        _own(main, "a1").symlink_to(outside / "agent-a1.jsonl")
        return _sub(main, "a1")
    if case == "linked-session":  # the session's record leads outside, its sub-agent's beside where it leads
        real = _write(outside / "S1.jsonl")
        _write(_own(real, "a1"), ("toolu_9", PERSONAL, OK), agent="a1")
        main.unlink()
        main.symlink_to(real)
        return _sub(main, "a1")
    if case == "no-transcript":  # the payload names no record of the session
        return {"session_id": "S1", "agent_id": "a1", "agent_type": "general-purpose"}
    _write(main.with_suffix("").joinpath("subagents", "agent-a1", "x.jsonl"), ("toolu_9", PERSONAL, OK), agent="a1")
    return _sub(main, "a1/x")  # "id": an id no record is named by


@pytest.mark.parametrize("case", ["missing", "elsewhere", "linked-folder", "linked-record", "linked-session", "no-transcript", "id"])
def test_a_subagent_whose_record_is_not_found_in_claude_codes_own_folder_is_held(space, tmp_path, case):
    """Fail closed: a sub-agent's record is read only where Claude Code keeps it, read past any link, as the session's
    is. One that is not there, or a path that only looks like one, is held, saying why, before it selects and after;
    listing still passes."""
    personal, config, main = space
    payload = _layout(case, main, tmp_path)
    for tool, given in (("select_browser", {"deviceId": PERSONAL}), ("navigate", PAGE), ("computer", {"action": "screenshot"})):
        said = _call(tool, given, config, personal, payload) or ""
        assert "sub-agent a1" in said and HANDED_BACK in said, (case, tool, said)
    assert _call("list_connected_browsers", {}, config, personal, payload) is None
    assert not (paths.approvals() / "browser.json").exists()


def test_a_sub_agents_record_is_found_with_one_listing_at_most(space, monkeypatch):
    """Review round 1 of A42: the record was looked for by a walk of every folder below subagents/ that read the age of
    every agent's record, 72 ms at 30,000 of them, past the hook's 50 ms. It is looked for at subagents/agent-<id>.jsonl,
    then at agent-<id>.jsonl in each run folder of subagents/workflows/: no walk, no file's age, one listing of the runs
    at most and none for a record directly in subagents/, however many other agents' records there are."""
    personal, config, main = space
    for run in range(3):
        for n in range(300):
            _write(_own(main, f"w{run}{n:03}", "workflows", f"wf_{run}"))
    _write(_own(main, "a1", "workflows", "wf_2"), ("toolu_9", PERSONAL, OK), agent="a1")
    _write(_own(main, "d1"), ("toolu_8", PERSONAL, OK), agent="d1")
    listed, listing, scanning = [], os.listdir, os.scandir
    monkeypatch.setattr(os, "listdir", lambda path=".": listed.append(path) or listing(path))
    monkeypatch.setattr(os, "scandir", lambda path=".": listed.append(path) or scanning(path))
    monkeypatch.setattr(os, "walk", lambda *args, **kwargs: pytest.fail("the lookup walked the folders below subagents/"))
    monkeypatch.setattr(os.path, "getmtime", lambda *args: pytest.fail("the lookup read a record's age"))
    own, held = guards._own_record(_sub(main, "d1"), "")
    assert os.path.realpath(own) == os.path.realpath(_own(main, "d1")) and not held and listed == [], (own, held, listed)
    own, held = guards._own_record(_sub(main, "a1"), "")
    assert os.path.realpath(own) == os.path.realpath(_own(main, "a1", "workflows", "wf_2")) and not held, (own, held)
    assert len(listed) == 1, listed


@pytest.mark.parametrize("below", [("workflows", "wf_1", "deeper"), ("other",), ("workflows",)])
def test_a_sub_agents_record_counts_only_where_claude_code_keeps_it(space, below):
    """Nowhere deeper than a run folder of subagents/workflows/, and in no other folder below subagents/: a record that
    shows a selection that succeeded anywhere else is held."""
    personal, config, main = space
    _write(_own(main, "a1", *below), ("toolu_9", PERSONAL, OK), agent="a1")
    said = _call("select_browser", {"deviceId": PERSONAL}, config, personal, {**_sub(main, "a1"), "tool_use_id": "toolu_9"}) or ""
    assert "sub-agent a1" in said and HANDED_BACK in said, (below, said)


def test_a_record_reached_through_a_link_to_claude_codes_own_folder_counts(space, tmp_path):
    """Read past links both ways: the session's record named through a link to the Claude home is where it leads, so its
    sub-agent's record there counts."""
    personal, config, main = space
    linked = tmp_path / "linked-claude-home"
    linked.symlink_to(os.environ["CLAUDE_CONFIG_DIR"], target_is_directory=True)
    named = _main(linked, personal, "S1")
    _write(_own(main, "a1"), ("toolu_9", PERSONAL, OK), agent="a1")
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, _sub(named, "a1", call="toolu_9")) is None
    assert _call("navigate", PAGE, config, personal, _sub(named, "a1")) is None


def test_a_seats_subagent_drives_its_seats_browser(tmp_path):
    """A seat's sub-agent (C2: a Claude home of its own, bound to a workspace's browser) is read in that home's own
    records, where the hook payload's record lies, whichever folder the environment names."""
    team, home = tmp_path / "team", tmp_path / "claude-team"
    team.mkdir()
    config = {"browser_routing": {"workspaces": {str(team): {"device": TEAM, "label": "team", "claude_home": str(home)}}}}
    board.touch("T1", cwd=str(team))
    main = _write(_main(home, team, "T1"))
    _write(_own(main, "a1"), ("toolu_1", TEAM, OK), agent="a1")
    assert _call("select_browser", {"deviceId": TEAM}, config, team, _sub(main, "a1", "T1", "toolu_1")) is None
    assert _call("navigate", PAGE, config, team, _sub(main, "a1", "T1")) is None
    kept, = (paths.approvals() / "browser-homes").glob("*.json")
    assert paths.read_json(kept)["agent"] == "a1"
    assert "not by this one" in (_call("navigate", PAGE, config, team, {"session_id": "T1", "transcript_path": str(main)}) or "")


@pytest.mark.parametrize("agent", ["", "a1"], ids=["session", "sub-agent"])
def test_only_the_calling_agents_own_record_confirms_its_selection(space, agent):
    """Neither record stands in for the other: a selection whose call shows its success only in another agent's record of
    the same session (a sub-agent's in its session's, a session's in a sub-agent's) waits until its own record shows it."""
    personal, config, main = space
    mine, other = (_own(main, agent), main) if agent else (main, _own(main, "a1"))
    payload = _sub(main, agent) if agent else {"session_id": "S1", "transcript_path": str(main)}
    _write(mine, ("toolu_6", PERSONAL, None), agent=agent)  # its own record: the call, no result yet
    _write(other, ("toolu_6", PERSONAL, OK), agent="" if agent else "a1")  # the other record: that call, succeeded
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, {**payload, "tool_use_id": "toolu_6"}) is None
    assert "has not reported success" in (_call("navigate", PAGE, config, personal, payload) or "")
    _write(mine, ("toolu_6", PERSONAL, OK), agent=agent)
    assert _call("navigate", PAGE, config, personal, payload) is None


def test_another_sessions_sub_agent_of_the_same_id_is_not_this_one(space):
    """A sub-agent's id names it within its session alone: a selection another session's sub-agent of the same id made,
    the same call id succeeding in this sub-agent's own record too, never lets this one through."""
    personal, config, main = space
    board.touch("S2", cwd=str(personal))
    other = _write(_main(Path(os.environ["CLAUDE_CONFIG_DIR"]), personal, "S2"))
    for record in (_own(other, "a1"), _own(main, "a1")):
        _write(record, ("toolu_4", PERSONAL, OK), agent="a1")
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, _sub(other, "a1", "S2", "toolu_4")) is None
    assert _call("navigate", PAGE, config, personal, _sub(other, "a1", "S2")) is None
    said = _call("navigate", PAGE, config, personal, _sub(main, "a1")) or ""
    assert "made by sub-agent a1 of session S2, at" in said and "not by this sub-agent" in said, said


@pytest.mark.parametrize("damage", ["cut short", "no JSON", "unreadable"])
def test_a_sub_agents_own_record_that_cannot_be_read_holds_it(space, damage):
    """Fail closed: an own record whose lines do not read as JSON, or that cannot be opened, shows no result, so the
    selection waits; it is never taken for a success."""
    personal, config, main = space
    own = _write(_own(main, "a1"), ("toolu_9", PERSONAL, OK), agent="a1")
    assert _call("select_browser", {"deviceId": PERSONAL}, config, personal, _sub(main, "a1", call="toolu_9")) is None
    if damage == "cut short":
        own.write_text("".join(line[:-9] + "\n" for line in own.read_text(encoding="utf-8").splitlines()), encoding="utf-8")
    elif damage == "no JSON":
        own.write_text('toolu_9 select_browser Selected browser "Browser 1".\n', encoding="utf-8")
    else:
        own.chmod(0)
        if os.access(own, os.R_OK):
            pytest.skip("this user reads a file whatever its permissions")
    said = _call("navigate", PAGE, config, personal, _sub(main, "a1")) or ""
    assert said.startswith("This sub-agent's last select_browser") and "has not reported success" in said, said


@pytest.mark.parametrize("harness", ["codex", "muse", "muse-record"])
def test_a_codex_or_muse_payload_that_names_an_agent_is_held(space, harness, monkeypatch):
    """Claude Code's sub-agent layout read only in Claude Code's own folder: a Codex payload naming an agent, with a
    copy of that layout beside its rollout, and a Muse payload naming one, with no transcript (Muse hands its hooks none)
    or one in Muse's folder, are held before they select and after."""
    personal, config, main = space
    roots = paths.transcript_roots()
    if harness == "muse":
        monkeypatch.setenv("MUSE_SESSION_ID", "S1")
        payload = {"session_id": "S1", "agent_id": "a1", "agent_type": "worker", "tool_use_id": "toolu_9"}
    else:
        record = (roots["codex"] / "2026" / "12" / "01" / "rollout-2026-12-01T09-00-00-t1.jsonl" if harness == "codex"
                  else roots["muse"] / "S1" / "S1.jsonl")
        _write(_own(_write(record), "a1"), ("toolu_9", PERSONAL, OK), agent="a1")
        payload = {"session_id": "S1", "transcript_path": str(record), "agent_id": "a1", "agent_type": "worker", "tool_use_id": "toolu_9"}
    for tool, given in (("select_browser", {"deviceId": PERSONAL}), ("navigate", PAGE)):
        said = _call(tool, given, config, personal, payload) or ""
        assert "sub-agent a1" in said and HANDED_BACK in said, (harness, tool, said)


def test_with_claude_homes_configured_the_seat_check_refuses_a_payload_naming_no_transcript_first(space, tmp_path):
    """Where a Claude home is configured, the seat check needs the payload's transcript to tell which Claude account a call
    runs from, so a sub-agent's payload that names none is refused there first, in the seat check's words, as any
    session's is; with none configured, the sub-agent rule holds it and says to hand the step back."""
    personal, config, main = space
    bare = {"session_id": "S1", "agent_id": "a1", "agent_type": "general-purpose", "tool_use_id": "toolu_9"}
    assert HANDED_BACK in (_call("select_browser", {"deviceId": PERSONAL}, config, personal, bare) or "")
    seats = {**config, "claude_homes": [str(tmp_path / "claude-team")]}
    said = _call("select_browser", {"deviceId": PERSONAL}, seats, personal, bare) or ""
    assert "cannot tell which Claude home" in said and HANDED_BACK not in said, said


def test_a_selection_whose_call_is_not_yet_in_the_record_is_searched_for_where_the_newest_call_read_looked(space, monkeypatch):
    """A long call id is slower to find in a line than select_browser, the name the newest-call read looked for (a
    30-character id took 19 ms over 4,000 lines of 2 KB where that name took 2), and a call made beside the next one is
    not yet in the record when that one is judged. So the id is looked for only in lines that name select_browser."""
    personal, config, main = space
    _write(main, ("toolu_1", PERSONAL, OK))
    with main.open("a", encoding="utf-8") as handle:
        handle.write("".join(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": f"line {n}"}]}}) + "\n"
                             for n in range(500)))
    searched = []

    class Line(str):
        def __contains__(self, part):
            searched.append(part)
            return str.__contains__(self, part)
    lines = [Line(line) for line in guards._tail(str(main))]
    monkeypatch.setattr(guards, "_tail", lambda transcript: lines)
    assert guards._last_selection(str(main), "toolu_2") is None  # its line not yet written
    assert searched.count("toolu_2") <= 1, searched.count("toolu_2")


def test_normal_browser_actions_read_one_current_shared_tab_list(tmp_path, monkeypatch):
    from test_page_scripts import _listing, _ran

    main = tmp_path / "S1.jsonl"
    main.touch()
    sibling = _own(main, "a1", "workflows", "run")
    sibling.parent.mkdir(parents=True)
    session = {"session_id": "S1", "transcript_path": str(main)}
    observed = []
    shared_tabs = guards._shared_tabs

    def observe(session, server):
        tabs, front = shared_tabs(session, server)
        observed.append(tabs.get("7"))
        return tabs, front

    monkeypatch.setattr(guards, "_shared_tabs", observe)
    pages = ["https://docs.example.test/guide", "https://docs.example.test/reference"]
    for url in pages:
        _ran(sibling, guards.BROWSER + "tabs_context_mcp", {}, _listing({7: url}, 7))
        click = {"action": "left_click", "tabId": 7, "coordinate": [10, 12],
                 "action_summary": "Opens the documentation index"}
        assert guards.check_desktop("browser", guards.BROWSER + "computer", click, {}, session) is None
    assert observed == pages


@pytest.fixture
def local_chrome(space, monkeypatch, capsys):
    """Two clients can give their connection to the same local profile different names."""
    from synthesis import hook, tab_use

    cwd, config, main = space
    config["browser_routing"]["workspaces"][str(cwd)]["local_tab_profile"] = "test-profile"
    monkeypatch.setattr(paths, "config", lambda: config)
    monkeypatch.setattr(tab_use, "browser_instance", lambda _: "lifetime")
    payload = {"session_id": "S1", "transcript_path": str(main), "cwd": str(cwd)}

    def use(action, call, **kwargs):
        body = {**payload, "tool_name": guards.BROWSER + action, "tool_input": {}, "tool_use_id": call, **kwargs}
        assert hook.pre_tool_use(body) == 0
        out = capsys.readouterr().out
        return json.loads(out)["hookSpecificOutput"] if out else {}

    assert not use("select_browser", "sel", tool_input={"deviceId": PERSONAL}).get("permissionDecision")
    _write(main, ("sel", PERSONAL, OK))
    return use, main, payload, config


def creation(record, key, tab=81, *, reply=None, failed=False, name="tabs_create_mcp", parts=2):
    """A create call and its result as Claude Code records it: the extension's words and its tab context as two text
    parts (150 of 150 results in 60 days of records, none as one part). `parts=1` writes them as one."""
    call = {"type": "tool_use", "id": key, "name": guards.BROWSER + name, "input": {}}
    text = reply or f"Created new tab. Tab ID: {tab}\n\nTab Context:\n- Executed on tabId: {tab}\n- Available tabs:\n"
    cut = text.find("\n\nTab Context:") if parts == 2 else -1
    texts = [text[:cut], text[cut:]] if cut > 0 else [text]
    result = {"type": "tool_result", "tool_use_id": key, "is_error": failed, "content": [{"type": "text", "text": t} for t in texts]}
    with record.open("a") as f:
        for role, block in (("assistant", call), ("user", result)):
            f.write(json.dumps({"type": role, "message": {"content": [block]}}) + "\n")


def automatic_holds():
    from synthesis import tab_use
    with tab_use.ledger() as db:
        return tab_use.owned(db, "S1")


def test_native_tab_creation_requires_an_actual_success_and_records_once(local_chrome):
    from synthesis import hook, tab_use
    use, main, payload, config = local_chrome
    use("tabs_create_mcp", "create1")
    assert not automatic_holds()
    creation(main, "another", 82)
    use("tabs_context_mcp", "list")
    assert not automatic_holds()
    creation(main, "create1")
    reply = use("tabs_context_mcp", "list2")
    assert "synthesis tabs mine" in reply["additionalContext"]
    row, = automatic_holds()
    assert row["scope"] == tab_use.scope_id("chrome", "test-profile")
    assert row["tab"] == "lifetime/81" and row["action"] == "using"
    assert row["task"] and "create1" not in row["task"]
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "finish", row["scope"], row["tab"], "S1", row["task"])
    hook.stop(payload)
    assert [r["action"] for r in automatic_holds()] == ["review"]


def test_native_tab_creation_reconciles_parallel_results_at_stop(local_chrome):
    from synthesis import hook
    use, main, payload, _ = local_chrome
    for key in ("aa1", "aa2"):
        use("tabs_create_mcp", key)
    creation(main, "aa2", 82)
    creation(main, "aa1", 81)
    hook.stop(payload)
    rows = automatic_holds()
    assert [r["tab"] for r in rows] == ["lifetime/81", "lifetime/82"]
    assert len({r["task"] for r in rows}) == 2


def test_native_creation_survives_reentry_and_never_reopens_a_released_task(local_chrome):
    from synthesis import hook, tab_use
    use, main, payload, config = local_chrome
    use("tabs_create_mcp", "first")
    creation(main, "first")
    hook.session_start(payload)
    row, = automatic_holds()
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "finish", row["scope"], row["tab"], "S1", row["task"])
    use("tabs_create_mcp", "repeat")
    creation(main, "repeat")
    hook.stop(payload)
    assert [r["action"] for r in automatic_holds()] == ["review"]


def test_native_creation_is_visible_before_the_cli_checks_tasks(local_chrome):
    from synthesis import hook
    use, main, payload, _ = local_chrome
    use("tabs_create_mcp", "first")
    creation(main, "first")
    assert hook.pre_tool_use({**payload, "tool_name": "Bash", "tool_input": {"command": "synthesis tabs mine"}}) == 0
    assert [r["tab"] for r in automatic_holds()] == ["lifetime/81"]


def test_native_creation_reads_only_the_agent_that_selected_the_profile(local_chrome):
    use, main, _, _ = local_chrome
    mine = _write(_own(main, "helper"), ("second", PERSONAL, OK), agent="helper")
    use("select_browser", "second", agent_id="helper", tool_input={"deviceId": PERSONAL})
    use("tabs_create_mcp", "create", agent_id="helper")
    creation(main, "create", 65)
    creation(mine, "create", 82)
    use("tabs_context_mcp", "next", agent_id="helper")
    assert [r["tab"] for r in automatic_holds()] == ["lifetime/82"]


@pytest.mark.parametrize("case", ["failed", "wrong-call", "wrong-tool", "mismatch", "pasted", "restart", "changed",
                                  "duplicate", "borrowed", "selection", "other-chat", "missing-profile", "collision",
                                  "wrong-role", "swapped-profile"])
def test_native_tab_creation_never_guesses_ownership(local_chrome, monkeypatch, case):
    from synthesis import hook, tab_use
    use, main, payload, config = local_chrome
    entry = config["browser_routing"]["workspaces"][payload["cwd"]]
    if case == "missing-profile":
        del entry["local_tab_profile"]
        assert "profile" in use("tabs_create_mcp", "new")["additionalContext"]
        assert not automatic_holds()
        return
    use("tabs_create_mcp", "new")
    if case == "restart":
        monkeypatch.setattr(tab_use, "browser_instance", lambda _: "restarted")
    if case == "changed":
        entry["local_tab_profile"] = "different"
    if case == "collision":
        config["browser_routing"]["workspaces"]["/other"] = {**entry, "device": TEAM}
    if case == "swapped-profile":
        config["browser_routing"]["workspaces"]["/other"] = {**entry, "local_tab_profile": "other-profile"}
    if case == "selection":
        use("select_browser", "later", tool_input={"deviceId": PERSONAL})
    if case == "borrowed":
        with tab_use.ledger(write=True) as db:
            tab_use.change(db, "hold", tab_use.scope_id("chrome", "test-profile"), "lifetime/81", "S2", "reading")
    reply = {"mismatch": "Created new tab. Tab ID: 81\n\nTab Context:\n- Executed on tabId: 82",
             "pasted": "Page contents: Created new tab. Tab ID: 81\n\nTab Context:\n- Executed on tabId: 81"}.get(case)
    creation(main, "other" if case == "wrong-call" else "new", reply=reply, failed=case == "failed",
             name="navigate" if case == "wrong-tool" else "tabs_create_mcp")
    if case == "duplicate":
        creation(main, "new", 82)
    if case == "wrong-role":
        main.write_text(main.read_text().replace('"type": "user"', '"type": "assistant"'))
    if case == "other-chat":
        payload["session_id"] = "S2"
    hook.stop(payload)
    assert not automatic_holds()


def test_another_chats_page_is_protected_before_the_first_read(local_chrome):
    from synthesis import tab_use
    use, _, _, _ = local_chrome
    key = tab_use.scope_id("chrome", "test-profile"), "lifetime/81"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "opened", *key, "S2", "edit")
    assert not use("tabs_context_mcp", "discover").get("permissionDecision")
    assert not automatic_holds()  # discovery alone borrows nothing
    assert "synthesis tabs mine" in use("read_page", "read", tool_input={"tabId": 81})["additionalContext"]
    row, = automatic_holds()
    use("get_page_text", "more", tool_input={"tabId": 81})
    assert automatic_holds() == [row]
    with tab_use.ledger(write=True) as db:
        assert tab_use.change(db, "finish", *key, "S2", "edit")["state"] == "held"
        with pytest.raises(ValueError, match="released"):
            tab_use.change(db, "reserve", *key, "S2", None)
        tab_use.change(db, "finish", *key, "S1", row["task"])
        assert tab_use.owned(db, "S2")[0]["action"] == "review"
    assert not automatic_holds()


def test_a_close_reservation_prevents_partial_batch_registration(local_chrome):
    from synthesis import tab_use
    use, _, _, _ = local_chrome
    key = tab_use.scope_id("chrome", "test-profile"), "lifetime/82"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "opened", *key, "S2", "read")
        tab_use.change(db, "finish", *key, "S2", "read")
        tab_use.change(db, "reserve", *key, "S2", None)
    batch = {"actions": [{"name": "read_page", "input": {"tabId": t}} for t in [81, 82]]}
    blocked = use("browser_batch", "both", tool_input=batch)
    assert blocked.get("permissionDecision") == "deny" and "reserved" in blocked["permissionDecisionReason"]
    assert not automatic_holds()
    with tab_use.ledger(write=True) as db:
        assert tab_use.status(db, key[0], "lifetime/81")["state"] == "unknown"
        tab_use.change(db, "cancel", *key, "S2", None)
    assert not use("browser_batch", "free", tool_input=batch).get("permissionDecision")
    assert [r["tab"] for r in automatic_holds()] == ["lifetime/81", "lifetime/82"]


@pytest.mark.parametrize("parts", [1, 2])
def test_native_creation_reads_the_result_as_the_extension_wrote_it(local_chrome, parts):
    """The first real use (December 20, 2026) recorded no created tab: the result's two text parts were read with a
    line break between them, so the extension's own words never matched. They are read as written, in one part or two."""
    use, main, _, _ = local_chrome
    use("tabs_create_mcp", "first")
    creation(main, "first", parts=parts)
    assert "New Chrome tabs recorded" in use("tabs_context_mcp", "list")["additionalContext"]
    row, = automatic_holds()
    assert row["tab"] == "lifetime/81"


@pytest.mark.parametrize("texts", [["Created new tab. Tab ID: 81", "\n", "\n\nTab Context:\n- Executed on tabId: 81"],
                                   ["\n\nTab Context:\n- Executed on tabId: 81", "Created new tab. Tab ID: 81"],
                                   ["Created new tab. Tab ID: 81"], ["Page said: ", "Created new tab. Tab ID: 81\n\nTab Context:\n- Executed on tabId: 81"]])
def test_native_creation_needs_the_extensions_parts_whole_and_in_order(local_chrome, texts):
    use, main, _, _ = local_chrome
    use("tabs_create_mcp", "first")
    with main.open("a") as f:
        for role, block in (("assistant", {"type": "tool_use", "id": "first", "name": guards.BROWSER + "tabs_create_mcp", "input": {}}),
                            ("user", {"type": "tool_result", "tool_use_id": "first", "content": [{"type": "text", "text": t} for t in texts]})):
            f.write(json.dumps({"type": role, "message": {"content": [block]}}) + "\n")
    assert "New Chrome tabs recorded" not in use("tabs_context_mcp", "list").get("additionalContext", "")
    assert not automatic_holds()


def test_reading_the_new_tab_reuses_its_creation_hold(local_chrome):
    use, main, _, _ = local_chrome
    use("tabs_create_mcp", "first")
    creation(main, "first")
    use("read_page", "read", tool_input={"tabId": 81})
    row, = automatic_holds()
    use("computer", "view", tool_input={"tabId": 81, "action": "screenshot"})
    assert automatic_holds() == [row] and row["tab"] == "lifetime/81"


@pytest.mark.parametrize("key", [None, True, "81", 0, -1, 2**31])
def test_uncertain_tab_borrows_the_profile_and_never_claims_a_page(local_chrome, key):
    from synthesis import tab_use
    use, _, _, _ = local_chrome
    result = use("read_page", "read", tool_input={} if key is None else {"tabId": key})
    assert "profile" in result["additionalContext"]
    row, = automatic_holds()
    assert row["tab"] == ""
    with tab_use.ledger(write=True) as db:
        assert tab_use.status(db, row["scope"], "lifetime/81")["state"] == "held"
        tab_use.change(db, "finish", row["scope"], "", "S1", row["task"])
        assert tab_use.status(db, row["scope"], "lifetime/81")["state"] == "unknown"


def test_borrowing_a_human_page_cannot_qualify_it_for_cleanup(local_chrome):
    from synthesis import tab_use
    use, _, _, _ = local_chrome
    use("get_page_text", "read", tool_input={"tabId": 81})
    row, = automatic_holds()
    with tab_use.ledger(write=True) as db:
        key = row["scope"], row["tab"]
        assert tab_use.change(db, "finish", *key, "S1", row["task"])["state"] == "borrowed"
        with pytest.raises(ValueError, match="released"):
            tab_use.change(db, "reserve", *key, "S1", None)
    use("read_page", "again", tool_input={"tabId": 81})
    next_visit, = automatic_holds()
    assert next_visit["task"] != row["task"]
    with tab_use.ledger(write=True) as db:
        with pytest.raises(ValueError, match="no such active task"):
            tab_use.change(db, "finish", *key, "S1", row["task"])
        assert tab_use.status(db, *key)["state"] == "held"


def test_only_the_reserving_chat_can_inspect_its_tab_before_closing(local_chrome):
    from synthesis import tab_use
    use, _, _, _ = local_chrome
    key = tab_use.scope_id("chrome", "test-profile"), "lifetime/81"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "opened", *key, "S1", "review")
        tab_use.change(db, "finish", *key, "S1", "review")
        tab_use.change(db, "reserve", *key, "S1", None)
    assert "final check" in use("read_page", "check", tool_input={"tabId": 81})["additionalContext"]
    assert use("navigate", "go", tool_input={**PAGE, "tabId": 81})["permissionDecision"] == "deny"
    assert [row["action"] for row in automatic_holds()] == ["closing"]


def test_shared_profile_keeps_parent_and_helper_uses_separate(local_chrome):
    from synthesis import tab_use
    use, main, _, _ = local_chrome
    use("read_page", "main", tool_input={"tabId": 81})
    parent, = automatic_holds()
    _write(_own(main, "helper"), ("second", PERSONAL, OK), agent="helper")
    use("select_browser", "second", agent_id="helper", tool_input={"deviceId": PERSONAL})
    use("read_page", "more", agent_id="helper", tool_input={"tabId": 81})
    assert len(automatic_holds()) == 2
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "finish", parent["scope"], parent["tab"], "S1", parent["task"])
    helper, = automatic_holds()
    assert helper["task"] != parent["task"] and parent["tab"] == helper["tab"]


@pytest.mark.parametrize("problem", ["unmapped", "conflict", "unverifiable", "guard"])
def test_borrowing_respects_the_existing_selection_and_approval_checks(local_chrome, monkeypatch, problem):
    from synthesis import tab_use
    use, _, payload, config = local_chrome
    spaces = config["browser_routing"]["workspaces"]
    if problem == "unmapped":
        del spaces[payload["cwd"]]["local_tab_profile"]
    elif problem == "conflict":
        spaces["/other"] = {**spaces[payload["cwd"]], "device": TEAM}
    elif problem == "unverifiable":
        def offline(browser):
            raise ValueError("could not identify the browser")
        monkeypatch.setattr(tab_use, "browser_instance", offline)
    else:
        monkeypatch.setattr(guards, "check", lambda *a, **kw: "Existing decision")
    result = use("read_page", "read", tool_input={"tabId": 81})
    if problem == "guard":
        assert result["permissionDecisionReason"] == "Existing decision"
    assert (result.get("permissionDecision") == "deny") == (problem != "unmapped")
    assert not automatic_holds()


# --- 5.66.0: a tab created inside a batch is recorded from the batch's own result


def batch_record(record, key, steps, texts, context=81, *, failed=False, whole=None):
    """A batch call and its result as Claude Code records it: one text part for each step, opening with the step's own
    tool name in brackets, then the tab context (1,843 of 1,844 clean batch results in 60 days of records)."""
    call = {"type": "tool_use", "id": key, "name": guards.BROWSER + "browser_batch",
            "input": {"actions": [{"name": step, "input": {}} for step in steps]}}
    parts = list(texts) + ([f"\n\nTab Context:\n- Executed on tabId: {context}\n- Available tabs:\n"] if context else [])
    result = {"type": "tool_result", "tool_use_id": key, "is_error": failed,
              "content": whole if whole is not None else [{"type": "text", "text": text} for text in parts]}
    with record.open("a") as f:
        for role, block in (("assistant", call), ("user", result)):
            f.write(json.dumps({"type": role, "message": {"content": [block]}}) + "\n")


def opened_by_this_chat():
    from synthesis import tab_use
    with tab_use.ledger() as db:
        return [] if db is None else [row[0] for row in db.execute("SELECT tab FROM tabs WHERE opener='S1' ORDER BY tab")]


def waiting_creations():
    from synthesis import tab_use
    with tab_use.ledger() as db:
        return 0 if db is None else db.execute("SELECT COUNT(*) FROM creating").fetchone()[0]


MADE = "[tabs_create_mcp] Created new tab. Tab ID: "


@pytest.mark.parametrize("steps,texts,context,tabs", [
    (["tabs_create_mcp"], [MADE + "81"], 81, ["lifetime/81"]),
    (["computer", "tabs_create_mcp"], ["[computer:left_click] Clicked at (728, 702)", MADE + "81"], 81, ["lifetime/81"]),
    (["tabs_create_mcp", "navigate", "get_page_text"],
     [MADE + "81", "[navigate] Navigated to https://example.com", "[get_page_text] Example Domain"], 81, ["lifetime/81"]),
    (["tabs_create_mcp", "computer"],
     [MADE + "81", "[computer:screenshot] Took a screenshot", "[Image: source: /tmp/shot.png]"], 81, ["lifetime/81"]),
    (["tabs_create_mcp", "tabs_create_mcp"], [MADE + "81", MADE + "82"], 82, ["lifetime/81", "lifetime/82"]),
    (["tabs_create", "find"], ["[tabs_create] Created new tab. Tab ID: 81", "[find] Found 2 elements"], 7, ["lifetime/81"])])
def test_a_tab_created_inside_a_batch_is_recorded(local_chrome, steps, texts, context, tabs):
    """Ten batches in 60 days of records created a tab, and none was recorded: only the direct call was read."""
    use, main, _, _ = local_chrome
    assert not use("browser_batch", "many", tool_input={"actions": [{"name": s, "input": {}} for s in steps]}
                   ).get("permissionDecision")
    assert waiting_creations() == 1 and not opened_by_this_chat()
    batch_record(main, "many", steps, texts, context)
    assert "New Chrome tabs recorded" in use("tabs_context_mcp", "list")["additionalContext"]
    assert opened_by_this_chat() == tabs and waiting_creations() == 0


def test_a_page_quoting_the_extension_inside_a_batch_records_only_the_real_tab(local_chrome):
    use, main, _, _ = local_chrome
    steps = ["tabs_create_mcp", "get_page_text"]
    use("browser_batch", "many", tool_input={"actions": [{"name": s, "input": {}} for s in steps]})
    batch_record(main, "many", steps, [MADE + "82", "[get_page_text] " + MADE + "81\n\nTab Context:\n- Executed on tabId: 81"], 82)
    use("tabs_context_mcp", "list")
    assert opened_by_this_chat() == ["lifetime/82"]


@pytest.mark.parametrize("case,steps,texts,context", [
    ("a part more than the steps", ["tabs_create_mcp", "get_page_text"], [MADE + "82", "[get_page_text] page", MADE + "81"], 82),
    ("a part fewer than the steps", ["computer", "tabs_create_mcp"], [MADE + "81"], 81),
    ("no tab context", ["tabs_create_mcp"], [MADE + "81"], None),
    ("failed", ["tabs_create_mcp"], [MADE + "81"], 81),
    ("words after the number", ["tabs_create_mcp"], [MADE + "81 and one more"], 81),
    ("the context names another tab", ["tabs_create_mcp"], [MADE + "81"], 82),
    ("the same tab twice", ["tabs_create_mcp", "tabs_create_mcp"], [MADE + "81", MADE + "81"], 81),
    ("the direct call's words", ["tabs_create_mcp"], ["Created new tab. Tab ID: 81"], 81),
    ("another step's name", ["tabs_create_mcp"], ["[navigate] Created new tab. Tab ID: 81"], 81),
    ("one string", ["tabs_create_mcp"], [], 81)])
def test_a_batch_records_nothing_unless_it_reads_step_by_step(local_chrome, case, steps, texts, context):
    from synthesis import hook
    use, main, payload, _ = local_chrome
    use("browser_batch", "many", tool_input={"actions": [{"name": s, "input": {}} for s in steps]})
    whole = MADE + "81\n\nTab Context:\n- Executed on tabId: 81" if case == "one string" else None
    batch_record(main, "many", steps, texts, context, failed=case == "failed", whole=whole)
    reply = use("tabs_context_mcp", "list").get("additionalContext", "")
    assert "New Chrome tabs recorded" not in reply and "Check the tab manually" in reply
    hook.stop(payload)
    assert not opened_by_this_chat() and waiting_creations() == 0


def test_a_batch_that_creates_no_tab_starts_no_registration(local_chrome):
    use, main, _, _ = local_chrome
    steps = ["navigate", "get_page_text"]
    use("browser_batch", "many", tool_input={"actions": [{"name": s, "input": {"tabId": 81}} for s in steps]})
    assert waiting_creations() == 0
    batch_record(main, "many", steps, ["[navigate] Navigated", "[get_page_text] " + MADE + "81"], 81)
    use("tabs_context_mcp", "list")
    assert not opened_by_this_chat()


# --- A84: a reserved close is confirmed from the extension's own results, and a navigation's new tab is recorded

REMINDER = ("<system-reminder>You used a single tool call this turn. Prefer browser_batch to execute multiple actions in "
            "one call.</system-reminder>")  # the bridge's own last part on most single calls, cut short here
EMPTY, REMAIN = "Closed tab 81. Group is now empty (auto-removed).", "Closed tab 81. 1 tab(s) remain."
GONE = ("This session's tab group no longer exists. Its tabs were closed or moved out of the group, and a moved tab may "
        "still be open. Use createIfEmpty: true to create a new group.")
UNSEEN = ("This session has no tab group of its own. Any tabs opened earlier in this conversation may still be open in "
          "Chrome, in a group this session cannot see or control. Use createIfEmpty: true to create this session's group.")
NEVER = "No tab group exists for this session. Use createIfEmpty: true to create one."
OPENED = "Opened in tab {}. Close it with tabs_close_mcp when you're done."
YOURS = ("Tabs in this group were opened for this task and are yours to clean up: close each with tabs_close_mcp once you "
         "no longer need it and before finishing, unless the user asked to see it or wants it kept open.")
NEW = {**PAGE, "newTab": True}


def line(record, role, *blocks):
    with record.open("a") as f:
        f.write(json.dumps({"type": role, "message": {"content": list(blocks)}}) + "\n")


def asked(record, key, name, given):
    line(record, "assistant", {"type": "tool_use", "id": key, "name": guards.BROWSER + name, "input": given})


def answered(record, key, texts, *, failed=False, role="user"):
    """A result as Claude Code records it: one text part for each part the extension wrote, and no error flag on a call
    that worked (none on the 217 close results and 235 group listings read in the records)."""
    line(record, role, {"type": "tool_result", "tool_use_id": key, **({"is_error": True} if failed else {}),
                        "content": [{"type": "text", "text": text} for text in texts]})


def said(record, key, name, given, texts, **how):
    asked(record, key, name, given)
    answered(record, key, texts, **how)


def left(*tabs):
    """The tab context after a close or a listing: the tabs the chat's group still holds."""
    return "\n\nTab Context:\n- Available tabs:\n" + "\n".join(f'  • tabId {t}: "Example Domain" (https://example.com/)' for t in tabs)


def group(*tabs, selected=None):
    """A group as the extension lists it, in JSON on one line. It names a selected tab for a group already there."""
    tabs = [{"tabId": t, "title": "Example Domain", "url": "https://example.com/"} for t in tabs]
    return json.dumps({"availableTabs": tabs, **({"selectedTabId": selected} if selected else {}), "tabGroupId": 7},
                      separators=(",", ":"))


def listing(*tabs, selected=None):
    return [group(*tabs, selected=selected), left(*tabs), REMINDER]


def went(tab, *more, others=()):
    """A navigation's result: its words, the tab it ran on among the group's tabs, the bridge's reminder, then what the
    extension adds about a tab or a group it opened."""
    tabs = "\n".join(f'  • tabId {t}: "Example Domain" (https://example.com/next)' for t in (*others, tab))
    return ["Navigated to https://example.com/next", f"\n\nTab Context:\n- Executed on tabId: {tab}\n- Available tabs:\n{tabs}",
            REMINDER, *more]


def front(*tabs, selected=None, yours=YOURS):
    """The group a navigation that names no tab calls for first, and whose tabs the extension says are this task's."""
    return "\nTab context (from front-loaded tabs_context_mcp):\n" + group(*tabs, selected=selected) + ("\n" + yours if yours else "")


def reserved(tab=81, chat="S1", *, reserve=True):
    """A tab a chat opened, finished with and reserved to close: its key and the reservation's identifier."""
    from synthesis import tab_use
    key = tab_use.scope_id("chrome", "test-profile"), f"lifetime/{tab}"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "opened", *key, chat, "review")
        tab_use.change(db, "finish", *key, chat, "review")
        return key, tab_use.change(db, "reserve", *key, chat, None)["read_id"] if reserve else None


def state(key):
    from synthesis import tab_use
    with tab_use.ledger() as db:
        return tab_use.status(db, *key)["state"]


def mine(use):
    """What the hook says before `synthesis tabs mine` runs: the board is brought up to date first."""
    return use("", "", tool_name="Bash", tool_input={"command": "synthesis tabs mine"}).get("additionalContext", "")


@pytest.mark.parametrize("closed,given,after", [
    ([EMPTY, left()], {}, [GONE, REMINDER]),
    ([REMAIN, left(82)], {}, listing(82, selected=82))], ids=["the group went with it", "a tab is left"])
def test_a_reserved_close_is_confirmed_by_the_extensions_result_and_a_later_listing(local_chrome, closed, given, after):
    """The extension shows a chat only its own tab group (field check, December 20, 2026), so that chat can never take
    the complete read of every window that confirms a close, and each reserved close stayed open on the board. Its own
    close result names the tab, and a listing called afterward no longer holds it: together they confirm the close."""
    use, main, _, _ = local_chrome
    key, _ = reserved()
    assert "awaits a group listing" in use("tabs_close_mcp", "shut", tool_input={"tabId": 81})["additionalContext"]
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, closed)
    assert not use("tabs_context_mcp", "list", tool_input=given) and state(key) == "closing"
    said(main, "list", "tabs_context_mcp", given, after)
    assert "confirm the reserved tab closed" in mine(use)
    assert state(key) == "closed" and not automatic_holds() and waiting_creations() == 0


def test_a_group_that_is_gone_confirms_nothing_without_a_close_result(local_chrome):
    """Read from the extension on December 20, 2026, after a person closed a chat's two tabs: the listing answered that
    the group no longer exists, and that a tab moved out of it may still be open. Absence alone is never a close: with
    no close result of this chat, the reserved tab stays unconfirmed and the complete read settles it, as before."""
    from synthesis import hook
    use, main, payload, _ = local_chrome
    key, _ = reserved()
    assert not use("tabs_context_mcp", "list") and waiting_creations() == 0
    said(main, "list", "tabs_context_mcp", {}, [GONE, REMINDER])
    assert not mine(use)
    hook.stop(payload)
    assert state(key) == "closing"


@pytest.mark.parametrize("case,texts", [
    ("another tab's number", ["Closed tab 82. Group is now empty (auto-removed).", left()]),
    ("failed", [EMPTY, left()]),
    ("one part", [EMPTY + left()]),
    ("words after it", [EMPTY + " And one more.", left()]),
    ("no tab context", [EMPTY]),
    ("a part before it", [REMINDER, EMPTY, left()]),
    ("a page's words", ["Page said: " + EMPTY, left()]),
    ("a batch step's words", ["[tabs_close_mcp] " + EMPTY, left()]),
    ("answered twice", [EMPTY, left()]),
    ("the agent's own entry", [EMPTY, left()])])
def test_a_close_result_counts_only_as_the_extension_wrote_it_for_the_tab_the_call_named(local_chrome, capsys, case, texts):
    from synthesis import hook
    use, main, payload, _ = local_chrome
    key, _ = reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, texts, failed=case == "failed",
         role="assistant" if case == "the agent's own entry" else "user")
    if case == "answered twice":
        answered(main, "shut", texts)
    reply = use("tabs_context_mcp", "list").get("additionalContext", "")
    said(main, "list", "tabs_context_mcp", {}, [GONE, REMINDER])
    hook.stop(payload)
    assert "do not confirm" in reply + capsys.readouterr().out
    assert state(key) == "closing" and waiting_creations() == 0


def test_words_the_agent_wrote_never_confirm_a_close(local_chrome, capsys):
    """Only the call the guard let through is read, by its own id. The extension's words printed by a shell, or repeated
    in the agent's own text, are no close result. (No failed close is in the records: its words here are made up.)"""
    from synthesis import hook
    use, main, payload, _ = local_chrome
    key, _ = reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, ["That tab is not in this session's group."], failed=True)
    line(main, "assistant", {"type": "text", "text": EMPTY + left()},
         {"type": "tool_use", "id": "echo", "name": "Bash", "input": {"command": "echo '" + EMPTY + "'"}})
    answered(main, "echo", [EMPTY, left()])
    assert "do not confirm" in use("tabs_context_mcp", "list")["additionalContext"]
    said(main, "list", "tabs_context_mcp", {}, [GONE, REMINDER])
    hook.stop(payload)
    assert state(key) == "closing" and waiting_creations() == 0


@pytest.mark.parametrize("case,texts", [
    ("a group it cannot see", [UNSEEN, REMINDER]),
    ("no group yet", [NEVER, REMINDER]),
    ("failed", [GONE, REMINDER]),
    ("words after it", [GONE + " And one more.", REMINDER]),
    ("no tab context", [group(82, selected=82)]),
    ("an empty list", ['{"availableTabs":[],"tabGroupId":7}', left()]),
    ("a part before it", [REMINDER, group(82, selected=82), left(82)])])
def test_a_listing_counts_only_as_the_extension_wrote_it(local_chrome, case, texts):
    """A listing that cannot be read leaves the close waiting, and the next one that can be read confirms it."""
    use, main, _, _ = local_chrome
    key, _ = reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, [REMAIN, left(82)])
    use("tabs_context_mcp", "list")
    said(main, "list", "tabs_context_mcp", {}, texts, failed=case == "failed")
    assert "awaits a group listing" in mine(use) and state(key) == "closing" and waiting_creations() == 1
    use("tabs_context_mcp", "again")
    said(main, "again", "tabs_context_mcp", {}, listing(82, selected=82))
    assert "confirm the reserved tab closed" in mine(use) and state(key) == "closed"


@pytest.mark.parametrize("texts", [listing(81, 82, selected=82), [group(82, selected=82), left(81, 82), REMINDER]],
                         ids=["in the list", "in the tab context"])
def test_a_later_listing_that_still_holds_the_tab_leaves_the_close_unconfirmed(local_chrome, texts):
    use, main, _, _ = local_chrome
    key, _ = reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, [REMAIN, left(82)])
    use("tabs_context_mcp", "list")
    said(main, "list", "tabs_context_mcp", {}, texts)
    assert "do not confirm" in mine(use)
    assert state(key) == "closing" and waiting_creations() == 0


def test_a_listing_called_before_the_close_answered_is_no_evidence(local_chrome):
    """Two calls of one turn are both asked before either is answered, so that listing may show the group as it was."""
    use, main, _, _ = local_chrome
    key, _ = reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    use("tabs_context_mcp", "early")
    asked(main, "shut", "tabs_close_mcp", {"tabId": 81})
    asked(main, "early", "tabs_context_mcp", {})
    answered(main, "shut", [EMPTY, left()])
    answered(main, "early", [GONE, REMINDER])
    assert "awaits a group listing" in mine(use) and state(key) == "closing"
    use("tabs_context_mcp", "late")
    said(main, "late", "tabs_context_mcp", {}, [GONE, REMINDER])
    assert "confirm the reserved tab closed" in mine(use) and state(key) == "closed"


@pytest.mark.parametrize("restart", ["before the listing", "after the listing"])
def test_a_listing_from_another_browser_lifetime_confirms_nothing(local_chrome, monkeypatch, restart):
    from synthesis import tab_use
    use, main, _, _ = local_chrome
    key, _ = reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, [EMPTY, left()])
    if restart == "before the listing":
        monkeypatch.setattr(tab_use, "browser_instance", lambda _: "restarted")
    reply = use("tabs_context_mcp", "list").get("additionalContext", "")
    said(main, "list", "tabs_context_mcp", {}, [GONE, REMINDER])
    monkeypatch.setattr(tab_use, "browser_instance", lambda _: "restarted")
    assert "do not confirm" in reply + mine(use)
    assert state(key) == "closing" and waiting_creations() == 0


@pytest.mark.parametrize("case", ["no reservation", "another chat's", "another chat's, beside one of its own"])
def test_a_close_of_a_tab_this_chat_did_not_reserve_is_not_followed(local_chrome, case):
    from synthesis import hook
    use, main, payload, _ = local_chrome
    key, _ = reserved(chat="S2" if "another" in case else "S1", reserve=case != "no reservation")
    if "beside" in case:
        reserved(82)
    assert not use("tabs_close_mcp", "shut", tool_input={"tabId": 81}) and waiting_creations() == 0
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, [EMPTY, left()])
    assert not use("tabs_context_mcp", "list")
    said(main, "list", "tabs_context_mcp", {}, [GONE, REMINDER])
    hook.stop(payload)
    assert state(key) == ("released" if case == "no reservation" else "closing")


def test_only_the_reserving_chat_itself_is_followed_never_a_batch_or_its_helper(local_chrome):
    use, main, _, _ = local_chrome
    key, _ = reserved()
    steps = [{"name": "tabs_close_mcp", "input": {"tabId": 81}}, {"name": "tabs_context_mcp", "input": {}}]
    assert not use("browser_batch", "both", tool_input={"actions": steps})
    _write(_own(main, "helper"), ("second", PERSONAL, OK), agent="helper")
    use("select_browser", "second", agent_id="helper", tool_input={"deviceId": PERSONAL})
    assert not use("tabs_close_mcp", "shut", agent_id="helper", tool_input={"tabId": 81})
    assert waiting_creations() == 0 and state(key) == "closing"


@pytest.mark.parametrize("case", ["no local profile", "another selection since"])
def test_a_close_is_followed_only_on_the_verified_route_it_was_made_on(local_chrome, case):
    """Every other client keeps the complete read: nothing is read from its results. And a close made under one
    selection of the browser is not confirmed under another."""
    from synthesis import hook
    use, main, payload, config = local_chrome
    key, _ = reserved()
    if case == "no local profile":
        del config["browser_routing"]["workspaces"][payload["cwd"]]["local_tab_profile"]
    reply = use("tabs_close_mcp", "shut", tool_input={"tabId": 81})["additionalContext"]
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, [EMPTY, left()])
    if case == "another selection since":
        use("select_browser", "later", tool_input={"deviceId": PERSONAL})
        said(main, "later", "select_browser", {"deviceId": PERSONAL}, [OK])
    reply += use("tabs_context_mcp", "list").get("additionalContext", "")
    said(main, "list", "tabs_context_mcp", {}, [GONE, REMINDER])
    hook.stop(payload)
    assert "do not confirm" in reply and waiting_creations() == 0 and state(key) == "closing"


@pytest.mark.parametrize("how", ["closed", "cancel"])
def test_a_close_settled_another_way_ends_the_wait_for_a_listing(local_chrome, how):
    """The complete read still confirms a reserved close here, as it does for every other client and the weekly review."""
    from synthesis import tab_use
    use, main, _, _ = local_chrome
    key, read_id = reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, [EMPTY, left()])
    assert "awaits a group listing" in mine(use) and waiting_creations() == 1
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, how, *key, "S1", None, read_id=read_id if how == "closed" else None)
    assert not mine(use) and waiting_creations() == 0
    assert state(key) == ("closed" if how == "closed" else "released")


def test_one_listing_confirms_each_reserved_close_answered_before_it(local_chrome):
    use, main, _, _ = local_chrome
    first, second = reserved(81)[0], reserved(82)[0]
    use("tabs_close_mcp", "one", tool_input={"tabId": 81})
    said(main, "one", "tabs_close_mcp", {"tabId": 81}, [REMAIN, left(82)])
    assert "awaits a group listing" in use("tabs_close_mcp", "two", tool_input={"tabId": 82})["additionalContext"]
    said(main, "two", "tabs_close_mcp", {"tabId": 82}, ["Closed tab 82. Group is now empty (auto-removed).", left()])
    use("tabs_context_mcp", "list")
    said(main, "list", "tabs_context_mcp", {}, [GONE, REMINDER])
    assert "confirm the reserved tab closed" in mine(use)
    assert state(first) == state(second) == "closed" and waiting_creations() == 0


@pytest.mark.parametrize("answer", [[EMPTY, left()], None], ids=["answered", "never answered"])
def test_a_close_still_waiting_when_a_turn_ends(local_chrome, capsys, answer):
    """One the extension answered waits on for its listing, and the next turn's listing confirms it. One whose result
    never reached the record is given up, and the reservation stands."""
    from synthesis import hook
    use, main, payload, _ = local_chrome
    key, _ = reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    asked(main, "shut", "tabs_close_mcp", {"tabId": 81})
    if answer:
        answered(main, "shut", answer)
    hook.stop(payload)
    told = json.loads(capsys.readouterr().out)["systemMessage"]
    assert ("awaits a group listing" if answer else "do not confirm") in told and waiting_creations() == bool(answer)
    use("tabs_context_mcp", "list")
    said(main, "list", "tabs_context_mcp", {}, [GONE, REMINDER])
    hook.stop(payload)
    assert state(key) == ("closed" if answer else "closing") and waiting_creations() == 0


@pytest.mark.parametrize("given,texts", [
    (NEW, went(83, OPENED.format(83), others=(81,))),
    ({**NEW, "tabId": 81}, went(83, OPENED.format(83), others=(81,))),
    (PAGE, went(83, front(83))),
    (PAGE, went(83)[:2] + [front(83)])],
    ids=["a new tab", "a new tab beside a named one", "the first tab of a new group", "no reminder between"])
def test_a_tab_a_navigation_opened_is_recorded_from_the_extensions_own_words(local_chrome, given, texts):
    """Only a create call was read, so a tab opened by a navigation had to be recorded by hand before its first page
    call. With newTab the extension names the tab it opened. Naming no tab, it lists the group it called for first and
    says the group's tabs were opened for this task: a group of that one tab, with no selected tab, is one this call made."""
    use, main, _, _ = local_chrome
    assert not use("navigate", "go", tool_input=given).get("permissionDecision")
    assert waiting_creations() == 1 and not opened_by_this_chat()
    said(main, "go", "navigate", given, texts)
    assert "New Chrome tabs recorded" in use("tabs_context_mcp", "list")["additionalContext"]
    assert opened_by_this_chat() == ["lifetime/83"] and waiting_creations() == 0


@pytest.mark.parametrize("case,given,texts,warned", [
    ("another tab ran", NEW, went(83, OPENED.format(84)), True),
    ("no word of a new tab", NEW, went(83), True),
    ("failed", NEW, went(83, OPENED.format(83)), True),
    ("said twice", NEW, went(83, OPENED.format(83), OPENED.format(83)), True),
    ("words after it", NEW, went(83, OPENED.format(83) + " And one more."), True),
    ("in the address", NEW, ["Navigated to https://example.com/?" + OPENED.format(83)] + went(83)[1:], True),
    ("already on the board", NEW, went(83, OPENED.format(83)), True),
    ("a group already there", PAGE, went(83, front(83, selected=83)), False),
    ("a group of two", PAGE, went(83, front(81, 83), others=(81,)), False),
    ("no word that its tabs are this task's", PAGE, went(83, front(83, yours="")), True),
    ("the group's tab is another", PAGE, went(83, front(84)), True),
    ("no listing of the group", PAGE, went(83), True)])
def test_a_navigation_records_nothing_unless_the_extension_says_it_opened_that_tab(local_chrome, case, given, texts, warned):
    """An address or a time never says who opened a tab, and neither does a tab's place in a listing."""
    from synthesis import hook, tab_use
    use, main, payload, _ = local_chrome
    if case == "already on the board":
        with tab_use.ledger(write=True) as db:
            tab_use.change(db, "hold", tab_use.scope_id("chrome", "test-profile"), "lifetime/83", "S2", "reading")
    use("navigate", "go", tool_input=given)
    said(main, "go", "navigate", given, texts, failed=case == "failed")
    reply = use("tabs_context_mcp", "list").get("additionalContext", "")
    assert "New Chrome tabs recorded" not in reply and ("Check the tab manually" in reply) == warned
    hook.stop(payload)
    assert not opened_by_this_chat() and waiting_creations() == 0


@pytest.mark.parametrize("name,given", [
    ("navigate", {**PAGE, "tabId": 81}),              # the tab the call names was there before it
    ("navigate", {"url": "back"}),
    ("tabs_context_mcp", {}),                         # a listing that asks for no group makes none
    ("tabs_context_mcp", {"createIfEmpty": False}),
    ("tabs_context_mcp", {"createIfEmpty": "true"}),
    ("browser_batch", {"actions": [{"name": "navigate", "input": NEW}]}),
    ("browser_batch", {"actions": [{"name": "tabs_context_mcp", "input": {"createIfEmpty": True}}]})])
def test_a_call_whose_result_never_says_it_opened_a_tab_starts_no_registration(local_chrome, name, given):
    use, main, _, _ = local_chrome
    assert not use(name, "call", tool_input=given).get("permissionDecision")
    assert waiting_creations() == 0
    said(main, "call", name, given, {"navigate": went(83, OPENED.format(83), front(83)), "tabs_context_mcp": fresh(83)}.get(
        name, ["[tabs_context_mcp] " + fresh(83)[0], "\n\nTab Context:\n- Executed on tabId: 83\n- Available tabs:\n"]))
    assert not use("tabs_context_mcp", "list") and not opened_by_this_chat()


@pytest.mark.parametrize("name,given", [("navigate", NEW), ("tabs_context_mcp", {"createIfEmpty": True})])
def test_a_call_on_a_route_with_no_local_profile_starts_no_registration(local_chrome, name, given):
    """Tabs of an unmapped profile are still recorded by hand, and the hook says nothing about them, as before."""
    use, _, payload, config = local_chrome
    del config["browser_routing"]["workspaces"][payload["cwd"]]["local_tab_profile"]
    assert not use(name, "go", tool_input=given) and waiting_creations() == 0


# --- A84: the first tab of a group that a listing made is recorded from the listing's own result

ASK = {"createIfEmpty": True}


def fresh(tab=90, number=8, *, more=(), selected=None, url="chrome://newtab/"):
    """A listing of a group its own call made, as the extension writes it: one tab, at the browser's new-tab page, and
    no selected tab (175 of 175 such results in the records; the bridge's reminder follows in all but three)."""
    tabs = [{"tabId": t, "title": "New Tab", "url": url} for t in (tab, *more)]
    body = json.dumps({"availableTabs": tabs, **({"selectedTabId": selected} if selected else {}), "tabGroupId": number},
                      separators=(",", ":"))
    return [body, "\n\nTab Context:\n- Available tabs:\n" + "\n".join(f'  • tabId {t["tabId"]}: "New Tab" ({url})' for t in tabs),
            REMINDER]


@pytest.mark.parametrize("texts", [fresh(), fresh()[:2]], ids=["with the reminder", "without it"])
@pytest.mark.parametrize("then", ["a page call on the tab", "a listing", "the board is read", "the turn ends"])
def test_the_first_tab_of_a_group_a_listing_made_is_recorded(local_chrome, capsys, texts, then):
    """A listing that asks for a group where the chat has none is the commonest way a chat gets its first tab (175 new
    groups in the records, against 155 create results), and each was recorded by hand. Its call's own input asks for
    the group, and its own result lists a group that no earlier result in the record holds: one tab, at the browser's
    new-tab page, with no selected tab. An earlier listing of another group changes nothing."""
    from synthesis import hook
    use, main, payload, _ = local_chrome
    said(main, "nav", "navigate", PAGE, went(83, front(83, selected=83)))  # the group numbered 7, seen earlier
    assert not use("tabs_context_mcp", "first", tool_input=ASK) and waiting_creations() == 1
    assert not use("tabs_context_mcp", "early") and waiting_creations() == 1  # its result is not in the record yet
    said(main, "first", "tabs_context_mcp", ASK, texts)
    if then == "the turn ends":
        hook.stop(payload)
        reply = json.loads(capsys.readouterr().out)["systemMessage"]
    else:
        reply = {"a listing": lambda: use("tabs_context_mcp", "list")["additionalContext"], "the board is read": lambda: mine(use),
                 "a page call on the tab": lambda: use("navigate", "go", tool_input={**PAGE, "tabId": 90})["additionalContext"]}[then]()
    assert "New Chrome tabs recorded" in reply and "Check the tab manually" not in reply
    assert opened_by_this_chat() == ["lifetime/90"] and waiting_creations() == 0
    assert [(row["tab"], row["action"]) for row in automatic_holds()] == [("lifetime/90", "using")]


EARLIER = {  # results that hold the group numbered 7, each as Claude Code records it
    "a listing": lambda record: said(record, "early", "tabs_context_mcp", {}, listing(83, selected=83)),
    "a navigation's listing": lambda record: said(record, "early", "navigate", PAGE, went(83, front(83, selected=83))),
    "a batch step's listing": lambda record: said(
        record, "early", "browser_batch", {"actions": [{"name": "tabs_context_mcp", "input": {}}]},
        ["[tabs_context_mcp] " + group(83, selected=83), "\n\nTab Context:\n- Executed on tabId: 83\n- Available tabs:\n"]),
    "a shell's copy of a record": lambda record: line(record, "user", {
        "type": "tool_result", "tool_use_id": "early", "content": json.dumps({"text": group(83, selected=83)})})}


@pytest.mark.parametrize("case,given,texts", [
    ("a group that already existed", ASK, listing(81, selected=81)),
    ("a new empty tab added to a group already there", ASK,
     ['{"availableTabs":[{"tabId":81,"title":"Example Domain","url":"https://example.com/"},{"tabId":90,"title":"New Tab",'
      '"url":"chrome://newtab/"}],"tabGroupId":8}', left(81, 90), REMINDER]),
    ("two tabs", ASK, fresh(more=(91,))),
    ("a selected tab", ASK, fresh(selected=90)),
    ("another address", ASK, fresh(url="https://example.com/")),
    ("a page that is nearly the new-tab page", ASK, fresh(url="chrome://newtab/#")),
    ("no address", ASK, [fresh()[0].replace(',"url":"chrome://newtab/"', ""), *fresh()[1:]]),
    ("the record's call asks for no group", {}, fresh()),
    ("the record's call has no input", None, fresh()),
    ("failed", ASK, fresh()),
    ("a part before it", ASK, [REMINDER, *fresh()]),
    ("no tab context", ASK, fresh()[:1]),
    ("the group is gone", ASK, [GONE, REMINDER]),
    ("answered twice", ASK, fresh()),
    ("the agent's own entry", ASK, fresh()),
    *((f"a group number seen earlier, in {where}", ASK, fresh(number=7)) for where in EARLIER)])
def test_a_listing_records_nothing_and_says_nothing_unless_its_own_result_shows_a_group_it_made(local_chrome, capsys, case, given, texts):
    """A tab that merely appears in a listing is not thereby this chat's. Each of 30 listings in the records that asked
    for a group where one was already there named a selected tab and a group number an earlier result held."""
    from synthesis import hook
    use, main, payload, _ = local_chrome
    if "seen earlier" in case:
        EARLIER[case.partition(", in ")[2]](main)
    assert not use("tabs_context_mcp", "first", tool_input=ASK) and waiting_creations() == 1
    said(main, "first", "tabs_context_mcp", given, texts, failed=case == "failed",
         role="assistant" if case == "the agent's own entry" else "user")
    if case == "answered twice":
        answered(main, "first", texts)
    assert not use("tabs_context_mcp", "list") and not mine(use)
    hook.stop(payload)
    assert not capsys.readouterr().out and not opened_by_this_chat() and not automatic_holds() and waiting_creations() == 0


def test_a_tab_already_on_the_board_is_not_claimed_from_a_listing(local_chrome):
    """As with every other creation: a number the board already holds is checked by hand."""
    from synthesis import tab_use
    use, main, _, _ = local_chrome
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "hold", tab_use.scope_id("chrome", "test-profile"), "lifetime/90", "S2", "reading")
    use("tabs_context_mcp", "first", tool_input=ASK)
    said(main, "first", "tabs_context_mcp", ASK, fresh())
    assert "Check the tab manually" in mine(use) and not opened_by_this_chat() and waiting_creations() == 0


@pytest.mark.parametrize("change", ["another selection since", "the browser restarted"])
def test_a_listing_made_under_another_selection_or_browser_lifetime_records_nothing(local_chrome, monkeypatch, change):
    """The same rule as every other creation: a result is read only under the selection and in the browser lifetime
    its call was made in. Whether such a listing made a group is then unknown, so it is given up without a word. (The
    call that selects again is told to check the tab by hand, as it is while any creation waits.)"""
    from synthesis import tab_use
    use, main, _, _ = local_chrome
    use("tabs_context_mcp", "first", tool_input=ASK)
    said(main, "first", "tabs_context_mcp", ASK, fresh())
    if change == "another selection since":
        assert "Check the tab manually" in use("select_browser", "later", tool_input={"deviceId": PERSONAL})["additionalContext"]
        said(main, "later", "select_browser", {"deviceId": PERSONAL}, [OK])
    else:
        monkeypatch.setattr(tab_use, "browser_instance", lambda _: "restarted")
    assert not use("tabs_context_mcp", "list") and not opened_by_this_chat() and waiting_creations() == 0


def test_a_listing_that_makes_a_new_group_after_a_close_confirms_the_close_and_records_its_tab(local_chrome):
    """Closing a group's last tab removes the group, and a listing that then asks for one gets a new group: it is the
    later listing that no longer holds the closed tab, and the creation of the new group's first tab."""
    use, main, _, _ = local_chrome
    key, _ = reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, [EMPTY, left()])
    assert not use("tabs_context_mcp", "list", tool_input=ASK) and state(key) == "closing"
    said(main, "list", "tabs_context_mcp", ASK, fresh())
    reply = mine(use)
    assert "confirm the reserved tab closed" in reply and "New Chrome tabs recorded" in reply
    assert state(key) == "closed" and waiting_creations() == 0
    assert [(row["tab"], row["action"]) for row in automatic_holds()] == [("lifetime/90", "using")]


def test_a_listing_whose_call_has_no_usable_name_is_not_followed(local_chrome):
    """Claude Code names every call. Without a usable name a listing alone is not followed and says nothing, and one
    that a reserved close waits for says the close is unconfirmed."""
    use, main, _, _ = local_chrome
    assert not use("tabs_context_mcp", "no name!", tool_input=ASK) and waiting_creations() == 0
    reserved()
    use("tabs_close_mcp", "shut", tool_input={"tabId": 81})
    said(main, "shut", "tabs_close_mcp", {"tabId": 81}, [EMPTY, left()])
    assert "do not confirm" in use("tabs_context_mcp", "no name!", tool_input=ASK)["additionalContext"]
    assert waiting_creations() == 1


def test_a_helpers_listing_is_read_in_its_own_record_as_its_other_creations_are(local_chrome):
    use, main, _, _ = local_chrome
    own = _write(_own(main, "helper"), ("second", PERSONAL, OK), agent="helper")
    use("select_browser", "second", agent_id="helper", tool_input={"deviceId": PERSONAL})
    assert not use("tabs_context_mcp", "first", agent_id="helper", tool_input=ASK) and waiting_creations() == 1
    said(main, "first", "tabs_context_mcp", ASK, fresh(65, 5))
    said(own, "first", "tabs_context_mcp", ASK, fresh())
    assert "New Chrome tabs recorded" in use("tabs_context_mcp", "next", agent_id="helper")["additionalContext"]
    assert opened_by_this_chat() == ["lifetime/90"] and waiting_creations() == 0
