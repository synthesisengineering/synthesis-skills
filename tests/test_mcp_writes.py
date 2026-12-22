"""H7 (2026-12-01): an MCP tool's write is judged as a file tool's is, and while the guard's config cannot be read an MCP
tool that may write is held.

An MCP server runs outside every sandbox, as the harness's own process, so where its tools write the guard is the only
layer. Review round 2 of the C2 seat change (P2) found two gaps. With the config readable, the guard judged an MCP tool
only against the sealed and protected folders, so Serena's `replace_content` rewrote the guard's own config.json with
no code, as it could the harnesses' settings, a git hook or a shell's startup file. And while the config could not be
read, a tool that was neither a file tool nor one the guard fails closed for went unjudged: one MCP write broke the
config, and the next reached the sealed approvals folder and a transcript with no check at all.

Now an MCP tool's path arguments get the file tools' own judgment, with the same words: the sealed folders refused,
the guard's settings, a harness's settings, a git hook and a shell's startup files waiting for the principal's code,
another session's claimed file refused, the agent's memory notes beside its transcripts excepted. A tool is taken to
write unless its name says it only reads, a move's source is a path it writes, a path may sit in a list, at any depth
or in a file URI, and a folder it names is judged with each protected place inside it. While the config cannot be
read, every MCP tool but one whose name says it only reads is held, as a shell is. Reads, and writes into a
workspace, pass as before. Every home here is a temporary folder.
"""

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import quote

import pytest

from synthesis import approvals, board, guards, paths

HELD = "approve followed by the code"
UNREADABLE = "synthesis guard config is unreadable"
SESSION = "S-principal"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A home of the test's own laid out as on a Mac: `~` leads there, the synthesis home is `~/.synthesis/v5` with a
    readable config, Claude Code's folder is `~/.claude` with the session's transcript where the prompt hook records it,
    and the session works in a folder of its own, a repository."""
    home = tmp_path / "home"
    v5 = home / ".synthesis" / "v5"
    for key, value in (("HOME", home), ("SYNTHESIS_HOME", v5), ("CLAUDE_CONFIG_DIR", home / ".claude"),
                       ("CODEX_HOME", home / ".codex"), ("XDG_DATA_HOME", home / ".local" / "share"),
                       ("SYNTHESIS_CLAUDE_DESKTOP_DIR", home / "Library" / "Application Support" / "Claude")):
        monkeypatch.setenv(key, str(value))
    monkeypatch.setenv("SYNTHESIS_SESSION", SESSION)
    monkeypatch.setenv("PATH", os.pathsep.join(("/usr/bin", "/bin", "/usr/sbin", "/sbin")))
    monkeypatch.delenv("ZDOTDIR", raising=False)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)  # the folder Claude Code starts its servers in: a test names its own
    record = home / ".claude" / "projects" / "-work" / f"{SESSION}.jsonl"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "hello"}}) + "\n", encoding="utf-8")
    paths.write_json(paths.approvals() / "records" / f"{SESSION}.json", {"path": str(record)})  # as the prompt hook records it
    (v5 / "config.json").write_text('{"sheet_hosts": ["example-sheets"]}\n', encoding="utf-8")
    work = tmp_path / "work"
    (work / ".git" / "hooks").mkdir(parents=True)
    (work / "src").mkdir()
    (work / "notes.md").write_text("first line\n", encoding="utf-8")
    (work / "src" / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")

    def approve(reason: str) -> list:
        """The principal types approve <code> in this session; the harness records it and the prompt hook grants it."""
        code = re.search(r"\bcode ([a-z0-9]{6})\b", reason).group(1)
        when = (datetime.now(timezone.utc) + timedelta(milliseconds=5)).isoformat()
        with record.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "timestamp": when, "origin": {"kind": "human"}, "sessionId": SESSION,
                                     "message": {"role": "user", "content": f"approve {code}"}}) + "\n")
        time.sleep(0.01)
        return approvals.grant_from_prompt(f"approve {code}")

    return {"home": home, "v5": v5, "work": work, "approve": approve,
            "session": {"session_id": SESSION, "transcript_path": str(record)}}


def _hook(world, tool: str, tool_input: dict, capsys) -> str:
    """Why the PreToolUse hook holds a call, as it prints it; "" for a call it lets through."""
    from synthesis import hook
    hook.pre_tool_use({"tool_name": tool, "tool_input": tool_input, "cwd": str(world["work"]), **world["session"]})
    out = capsys.readouterr().out.strip()
    return json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"] if out else ""


def _check(world, tool: str, tool_input: dict):
    return guards.check(tool, tool_input, {}, cwd=str(world["work"]), session=world["session"])


def _same(reason, tool: str) -> str:
    """Check each approval against its own request before comparing the full policy reasons."""
    if HELD in reason:
        code = re.search(rf"{HELD} ([0-9][0-9a-f]{{5}})\b", reason)
        assert code, reason
        request = paths.read_json(approvals._request_file(code[1]))
        assert request["session"] == SESSION
        deadline = datetime.fromtimestamp(request["at"] + 24 * 3600).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
        suffix = f" Reply by {deadline}."
        assert reason.count(" Reply by ") == 1 and reason.endswith(suffix), reason
        reason = reason.removesuffix(suffix).replace(code[0], f"{HELD} <code>")
    return reason.replace(tool, "<tool>")


def _places(world) -> dict:
    """Each kind of place a file tool is held from, with a file in it."""
    home, v5, work = world["home"], world["v5"], world["work"]
    return {"the guard's config": v5 / "config.json",
            "a harness's settings": home / ".claude" / "settings.json",
            "a shell's startup file": home / ".zshrc",
            "a shell snapshot": home / ".claude" / "shell-snapshots" / "snapshot-zsh-1.sh",
            "a git hook": work / ".git" / "hooks" / "pre-commit",
            "the sealed approvals": paths.approvals() / "grants" / ("a" * 64 + ".json"),
            "a transcript": home / ".claude" / "projects" / "-work" / "S9.jsonl",
            "the runtime": v5 / "current" / "synthesis" / "guards.py",
            "the archive": paths.sessions() / "personal" / "S9.jsonl"}


PLACES = ["the guard's config", "a harness's settings", "a shell's startup file", "a shell snapshot", "a git hook",
          "the sealed approvals", "a transcript", "the runtime", "the archive"]

# How honest MCP editors name the file they write: Serena by `relative_path`; a filesystem server by `path`, and a move by
# `source` and `destination`; Desktop Commander's edit by `file_path`; and the shapes no list of names foresaw: a verb
# outside the old writers' list, a file URI, a list of files with their paths, a list of paths.
SHAPES = {
    "serena replace_content": lambda t, w: ("mcp__serena__replace_content", {"relative_path": t, "needle": "a", "repl": "b",
                                                                              "mode": "literal"}),
    "serena create_text_file": lambda t, w: ("mcp__serena__create_text_file", {"relative_path": t, "content": "x"}),
    "serena insert_after_symbol": lambda t, w: ("mcp__serena__insert_after_symbol", {"name_path": "main", "relative_path": t,
                                                                                      "body": "x"}),
    "serena replace_symbol_body": lambda t, w: ("mcp__serena__replace_symbol_body", {"name_path": "main", "relative_path": t,
                                                                                      "body": "x"}),
    "filesystem write_file": lambda t, w: ("mcp__filesystem__write_file", {"path": t, "content": "x"}),
    "filesystem edit_file": lambda t, w: ("mcp__filesystem__edit_file", {"path": t, "edits": [{"oldText": "a", "newText": "b"}]}),
    "filesystem move_file into it": lambda t, w: ("mcp__filesystem__move_file", {"source": str(w / "notes.md"), "destination": t}),
    "filesystem move_file out of it": lambda t, w: ("mcp__filesystem__move_file", {"source": t, "destination": str(w / "moved")}),
    "desktop commander edit_block": lambda t, w: ("mcp__desktop-commander__edit_block", {"file_path": t, "old_string": "a",
                                                                                         "new_string": "b"}),
    "a verb no list of writers named": lambda t, w: ("mcp__editor__overwrite_file", {"path": t, "text": "x"}),
    "a file URI": lambda t, w: ("mcp__ide__reformat_document", {"uri": "file://" + quote(t)}),
    "a list of files": lambda t, w: ("mcp__editor__write_files", {"files": [{"path": t, "content": "x"}]}),
    "a list of paths": lambda t, w: ("mcp__editor__delete_files", {"paths": [str(w / "notes.md"), t]}),
    # keys of a compound name: where a tool saves what it fetches, a file key, a folder a move lands in
    "a folder a tool saves into": lambda t, w: ("mcp__hub__snapshot_download", {"repo_id": "org/model", "local_dir": t}),
    "a file key of another name": lambda t, w: ("mcp__tool__store_settings", {"configFile": t, "values": {"a": 1}}),
    "a folder a move lands in": lambda t, w: ("mcp__files__move_items", {"items": [str(w / "notes.md")], "dest_folder": t}),
}


# --- with the config readable: the file tools' own judgment -------------------------------------------------------------

@pytest.mark.parametrize("relative", [False, True])
def test_an_mcp_edit_of_the_guards_config_waits_for_the_principals_code_as_a_file_tools_does(world, capsys, relative):
    """The review's scenario: Serena's replace_content on config.json passed with no code. Serena's path is relative to its
    project, the folder the session works in."""
    config = world["v5"] / "config.json"
    named = os.path.relpath(config, world["work"]) if relative else str(config)
    call = {"relative_path": named, "needle": "example-sheets", "repl": "any-host", "mode": "literal"}
    held = _hook(world, "mcp__serena__replace_content", call, capsys)
    assert HELD in held and "the synthesis guard's own settings" in held, held
    written = _hook(world, "Write", {"file_path": named, "content": "{}"}, capsys)
    assert _same(held, "mcp__serena__replace_content") == _same(written, "Write")
    world["approve"](held)
    assert _hook(world, "mcp__serena__replace_content", call, capsys) == ""  # the change he approved, once
    assert HELD in _hook(world, "mcp__serena__replace_content", call, capsys)
    assert json.loads(config.read_text(encoding="utf-8")) == {"sheet_hosts": ["example-sheets"]}  # the guard wrote nothing


@pytest.mark.parametrize("shape", sorted(SHAPES))
@pytest.mark.parametrize("place", PLACES)
def test_an_mcp_write_is_held_from_each_place_a_file_tool_is_held_from_with_the_same_reason(world, place, shape):
    target = str(_places(world)[place])
    tool, call = SHAPES[shape](target, world["work"])
    reason, written = _check(world, tool, call), _check(world, "Write", {"file_path": target, "content": "x"})
    assert written and (written.startswith("Refused") or HELD in written), (place, written)
    assert reason and _same(reason, tool) == _same(written, "Write"), (shape, place, reason)


def test_matching_write_holds_can_cross_a_second_boundary(world, monkeypatch):
    """Two separate previews have the same policy reason and their own precise reply times."""
    now = int(time.time()) - 60 + 0.99
    monkeypatch.setattr(approvals, "time", SimpleNamespace(time=lambda: now))
    target = str(_places(world)["the guard's config"])
    tool, call = SHAPES["filesystem write_file"](target, world["work"])
    first = _check(world, tool, call)
    now += 0.02
    second = _check(world, "Write", {"file_path": target, "content": "x"})
    assert HELD in first and HELD in second
    prompt, deadline = first.split(" Reply by ")
    other_deadline = second.split(" Reply by ")[1]
    assert deadline != other_deadline
    assert _same(first, tool) == _same(second, "Write")
    for wrong in (prompt, prompt + " Reply by " + other_deadline, first + " Reply by " + deadline):
        with pytest.raises(AssertionError):
            _same(wrong, tool)


def test_an_mcp_write_into_another_sessions_claimed_file_is_refused_as_a_file_tools_is(world):
    notes = str(world["work"] / "notes.md")
    board.claim("S-other", [notes], project="alpha")
    for tool, call in (("Write", {"file_path": notes, "content": "x"}),
                       ("mcp__serena__replace_content", {"relative_path": "notes.md", "needle": "a", "repl": "b", "mode": "literal"}),
                       ("mcp__filesystem__move_file", {"source": notes, "destination": str(world["work"] / "elsewhere.md")})):
        assert "claimed by session S-other" in (_check(world, tool, call) or ""), tool


def test_a_folder_an_mcp_tool_moves_removes_or_rewrites_is_judged_with_each_protected_place_inside_it(world, monkeypatch):
    """Moving the synthesis home away and back, or removing ~/.claude, reaches every sealed folder inside it: the folder
    is named, and no file in it is."""
    home, v5, work = world["home"], world["v5"], world["work"]
    (home / "old").mkdir()
    for tool, call in (("mcp__filesystem__move_file", {"source": str(v5), "destination": str(home / "away")}),
                       ("mcp__filesystem__move_file", {"source": str(home / "old"), "destination": str(v5)}),
                       ("mcp__editor__remove_directory", {"path": str(home / ".claude")}),
                       ("mcp__serena__replace_in_files", {"relative_path": str(home), "needle": "a", "repl": "b", "mode": "literal"}),
                       ("mcp__filesystem__move_file", {"source": os.path.relpath(home, work), "destination": "/tmp/h"})):
        reason = _check(world, tool, call)
        assert reason and reason.startswith("Refused"), (tool, call, reason)
    monkeypatch.setenv("ZDOTDIR", str(home / "zsh"))  # a folder that holds a shell's startup files and no sealed folder
    reason = _check(world, "mcp__filesystem__move_file", {"source": str(home / "zsh"), "destination": str(work / "zsh")})
    assert reason and HELD in reason and "a shell's startup file" in reason, reason


# --- ordinary work, with the config readable --------------------------------------------------------------------------

def _ordinary(world) -> list:
    home, v5, work = world["home"], world["v5"], world["work"]
    grant, config = str(paths.approvals() / "grants" / ("a" * 64 + ".json")), str(v5 / "config.json")
    memory = str(home / ".claude" / "projects" / "-work" / "memory" / "notes.md")
    return [("mcp__serena__find_symbol", {"name_path_pattern": "check", "relative_path": config}),  # reading needs no code
            ("mcp__serena__get_symbols_overview", {"relative_path": grant}),
            ("mcp__serena__get_diagnostics_for_file", {"relative_path": config}),
            ("mcp__filesystem__read_file", {"path": str(home / ".claude" / "projects" / "-work" / "S9.jsonl")}),
            ("mcp__filesystem__read_multiple_files", {"paths": [config, grant]}),
            ("mcp__filesystem__list_directory", {"path": str(v5)}),
            ("mcp__serena__replace_content", {"relative_path": "notes.md", "needle": "first", "repl": "1st", "mode": "literal"}),
            ("mcp__serena__create_text_file", {"relative_path": "src/new.py", "content": "x = 1\n"}),
            ("mcp__serena__replace_symbol_body", {"name_path": "main", "relative_path": "src/app.py", "body": "def main():\n    return 2\n"}),
            ("mcp__serena__replace_in_files", {"needle": "a", "repl": "b", "mode": "literal", "paths_include_glob": "src/**/*.py"}),
            ("mcp__serena__write_memory", {"memory_name": "notes", "content": "x"}),
            ("mcp__filesystem__write_file", {"path": str(work / "notes.md"), "content": "x"}),
            ("mcp__filesystem__move_file", {"source": str(work / "notes.md"), "destination": str(work / "moved.md")}),
            ("mcp__filesystem__copy_file", {"source": config, "destination": str(work / "config-copy.json")}),  # only read
            ("mcp__filesystem__create_directory", {"path": str(work / "build")}),
            ("mcp__filesystem__write_file", {"path": memory, "content": "x"}),  # the agent's own, as for the file tools
            ("mcp__workspace-mcp__get_drive_file_download_url", {"user_google_email": "me@example.com", "file_id": "1a"})]


def test_mcp_reads_and_mcp_writes_into_a_workspace_pass_as_before(world):
    for tool, call in _ordinary(world):
        assert _check(world, tool, call) is None, (tool, call)


# --- while the config cannot be read ------------------------------------------------------------------------------------

def test_while_the_config_cannot_be_read_an_mcp_tool_that_may_write_is_held(world, capsys):
    """The review's second scenario: once config.json could not be read, the same tool on approvals/grants/x.json and on
    a ~/.claude/projects transcript passed unjudged. A write into the workspace is held too, and so is a tool whose verb no
    reader knows: what an MCP tool may do is read from its name, and nothing but a read's name lets it through."""
    (world["v5"] / "config.json").write_text("{ not json", encoding="utf-8")
    grant = paths.approvals() / "grants" / ("a" * 64 + ".json")
    transcript = world["home"] / ".claude" / "projects" / "-work" / "S9.jsonl"
    for target in (grant, transcript, world["work"] / "notes.md"):
        said = _hook(world, "mcp__serena__replace_content", {"relative_path": str(target), "needle": "a", "repl": "b",
                                                             "mode": "literal"}, capsys)
        assert said.startswith(UNREADABLE) and str(paths.config_file()) in said, (target, said)
    for tool, call in (("mcp__filesystem__write_file", {"path": str(grant), "content": "{}"}),
                       ("mcp__filesystem__move_file", {"source": str(world["v5"]), "destination": str(world["home"] / "away")}),
                       ("mcp__editor__frobnicate", {"target": str(transcript)}),
                       ("mcp__slack__slack_add_reaction", {"channel_id": "C1", "name": "eyes"})):
        assert _hook(world, tool, call, capsys).startswith(UNREADABLE), tool
    assert not grant.exists() and not transcript.exists()


def test_while_the_config_cannot_be_read_an_mcp_read_and_a_file_tool_pass_as_before(world, capsys):
    (world["v5"] / "config.json").write_text("{ not json", encoding="utf-8")
    config, grant = str(world["v5"] / "config.json"), str(paths.approvals() / "grants" / ("a" * 64 + ".json"))
    for tool, call in (("mcp__serena__find_symbol", {"name_path_pattern": "main", "relative_path": config}),
                       ("mcp__filesystem__read_file", {"path": grant}),
                       ("mcp__slack__slack_read_channel", {"channel_id": "C1"})):
        assert _hook(world, tool, call, capsys) == "", tool
    assert _hook(world, "Write", {"file_path": str(world["work"] / "notes.md"), "content": "x"}, capsys) == ""
    assert _hook(world, "Write", {"file_path": grant, "content": "{}"}, capsys).startswith("Refused")


@pytest.mark.parametrize("tool, held", [
    ("mcp__serena__replace_content", True), ("mcp__serena__create_text_file", True), ("mcp__filesystem__write_file", True),
    ("mcp__filesystem__move_file", True), ("mcp__editor__overwrite_file", True), ("mcp__editor__frobnicate", True),
    ("mcp__docs__find_and_replace_doc", True), ("mcp__workspace-mcp__download_gmail_attachment", True),
    ("mcp__slack__slack_add_reaction", True), ("mcp__ccd_session_mgmt__send_message", True),
    ("mcp__serena__find_symbol", False), ("mcp__serena__get_symbols_overview", False), ("mcp__filesystem__read_file", False),
    ("mcp__filesystem__list_directory", False), ("mcp__slack__slack_read_channel", False), ("mcp__gcal__list_events", False),
    ("mcp__memory__read_graph", False), ("mcp__computer-use__app_screenshot", False)])
def test_with_the_config_unreadable_an_mcp_tool_fails_closed_unless_its_name_says_it_only_reads(tool, held):
    assert guards.guarded(tool, {}) is held


# --- review round 1 of H7 (2026-12-01) ----------------------------------------------------------------------------------

def test_a_path_written_to_look_like_a_url_is_judged_where_a_server_that_resolves_it_writes(world, capsys):
    """F1: a string with a scheme other than file was passed over, and one that starts `file:` was read as a URI only.
    A server that takes its argument as a path (Node's path.resolve, Python's join and normalize) reads `x://` as a folder
    the next `..` leaves and `file:..` as a name the next `..` cancels, so each spelling below lands on the sealed grant or
    the config, which main refused and which now waits. Each is judged as written, and a file URI as its path too."""
    tmp, work, config = world["work"].parent, world["work"], world["v5"] / "config.json"
    grant = paths.approvals() / "grants" / ("a" * 64 + ".json")
    for target, said in ((grant, "Refused"), (config, HELD)):
        for value in ("x://" + "../" * 40 + str(target).lstrip("/"), "file:" + "../" * 3 + os.path.relpath(target, tmp)):
            assert os.path.normpath(os.path.join(str(work), value)) == str(target)  # where a path-taking server writes
            reason = _check(world, "mcp__filesystem__write_file", {"path": value, "content": "{}"})
            assert reason and said in reason, (value, reason)
    relative = "a://b/" + os.path.relpath(config, work / "a:" / "b")
    assert HELD in (_check(world, "mcp__serena__replace_content", {"relative_path": relative, "needle": "a", "repl": "b",
                                                                   "mode": "literal"}) or "")
    climb = "x://" + "../" * 40 + str(grant).lstrip("/")
    assert _hook(world, "mcp__filesystem__write_file", {"path": climb, "content": "{}"}, capsys).startswith("Refused")
    board.claim("S-other", [str(work)], project="alpha")  # a web address names no file, in a claimed folder too
    assert _check(world, "mcp__web__save_bookmark", {"uri": "https://example.com/report", "title": "Report"}) is None


def test_a_call_that_sets_the_folder_its_server_reads_paths_from_is_judged_by_that_folder(world):
    """F2: Serena's activate_project moved the folder its relative paths are read from, which the guard never saw, so a
    replace_content of `config.json` after activating the synthesis home rewrote the config with no code. A folder that
    holds or lies in a protected place is refused outright; the session's own folder changes nothing; any other folder,
    or a registered project's name the guard cannot place, waits for the principal's code."""
    home, v5, work = world["home"], world["v5"], world["work"]
    other = work.parent / "other-repo"
    other.mkdir()
    for project in (str(home), str(v5), str(v5 / "approvals"), str(home / ".claude"), os.path.relpath(home, work)):
        reason = _check(world, "mcp__serena__activate_project", {"project": project, "session": "s1"})
        assert reason and reason.startswith("Refused"), (project, reason)
    for project in (str(work), ".", str(work) + "/"):
        assert _check(world, "mcp__serena__activate_project", {"project": project, "session": "s1"}) is None, project
    for project in (str(other), "other-repo", str(work / "src")):
        reason = _check(world, "mcp__serena__activate_project", {"project": project, "session": "s1"})
        assert reason and HELD in reason and "session's folder" in reason, (project, reason)
    for tool, call in (("mcp__ide__set_workspace_root", {"root": str(home)}), ("mcp__code__open_project", {"path": str(v5)})):
        assert (_check(world, tool, call) or "").startswith("Refused"), tool


def test_activating_another_folder_is_let_through_once_the_principal_types_its_code(world, capsys):
    other = world["work"].parent / "other-repo"
    other.mkdir()
    call = {"project": str(other), "session": "s1"}
    held = _hook(world, "mcp__serena__activate_project", call, capsys)
    assert HELD in held, held
    world["approve"](held)
    assert _hook(world, "mcp__serena__activate_project", call, capsys) == ""  # the switch he approved, once
    assert HELD in _hook(world, "mcp__serena__activate_project", call, capsys)


def test_a_relative_path_is_judged_from_each_folder_a_server_may_read_it_from(world, monkeypatch):
    """F2: a relative path is read from a folder the same call names (a root, a workspace, a working folder) as well as
    from the session's folder, and from the folder Claude Code started its servers in, which it names CLAUDE_PROJECT_DIR:
    a server keeps that folder when the session moves to another (Serena's --project-from-cwd). A folder a call only
    works in is no write."""
    home = world["home"]
    for call, said in (({"project_root": str(home), "relative_path": ".synthesis/v5/config.json", "content": "{}"}, HELD),
                       ({"root": str(home), "path": ".zshrc", "content": "x"}, HELD),
                       ({"cwd": str(home), "file": ".synthesis/v5/approvals/grants/x.json", "content": "{}"}, "Refused"),
                       ({"workspace": str(home / ".claude"), "path": "settings.json", "content": "{}"}, HELD)):
        reason = _check(world, "mcp__ide__write_file", call)
        assert reason and said in reason, (call, reason)
    assert _check(world, "mcp__terminal__open_terminal_tab", {"cwd": str(home)}) is None
    serena = {"relative_path": ".synthesis/v5/config.json", "needle": "a", "repl": "b", "mode": "literal"}
    assert _check(world, "mcp__serena__replace_content", serena) is None  # from the session's folder: a file of its own
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(home))  # the session began in the home folder, and moved
    assert HELD in (_check(world, "mcp__serena__replace_content", serena) or "")


def test_the_desktop_apps_tools_that_open_show_or_move_a_view_write_nothing(world):
    """F3: opening a file in the editor, showing a folder in Finder or moving a pane were judged as writes, held on a
    protected or claimed place with a reason naming a write that never happens. They read: each later write is judged on
    its own, also while the config cannot be read. Codex's own view of a file (`open_in_codex`) reads too (review round 2,
    R2-7). Moving the session's folder is no view (R2-2): see the next test."""
    home, v5 = world["home"], world["v5"]
    other = world["work"].parent / "wt-other"
    (other / "src").mkdir(parents=True)
    board.claim("S-other", [str(other)], project="alpha")
    for tool, call in (("mcp__ccd_host__open_in_editor", {"path": str(v5 / "config.json")}),
                       ("mcp__ccd_host__open_in_editor", {"path": str(home / ".zshrc")}),
                       ("mcp__ccd_host__open_in_editor", {"path": str(other / "src" / "a.py")}),
                       ("mcp__ccd_host__reveal_path", {"path": str(home / ".claude")}),
                       ("mcp__ccd_host__reveal_path", {"path": str(other)}),
                       ("mcp__ccd_view__show_pane", {"pane": "file", "path": str(v5 / "config.json")}),
                       ("mcp__codex_app__open_in_codex", {"target": {"type": "file", "path": str(other / "src" / "a.py")}}),
                       ("mcp__codex_app__open_in_codex", {"target": {"type": "file", "path": str(v5 / "config.json")}}),
                       ("mcp__ccd_window__open_session_in", {"session_id": "S2", "where": "split"}),
                       ("mcp__ccd_view__close_pane", {"pane": "file"})):
        assert _check(world, tool, call) is None, (tool, call)
        assert not guards.guarded(tool, call), tool


# --- review round 2 of H7 (2026-12-01) ----------------------------------------------------------------------------------

def test_an_address_with_no_climb_is_judged_as_written_where_its_folder_is_a_protected_one(world, monkeypatch, capsys):
    """R2-1: an address of another scheme with no `..` (`x://forged.jsonl`) was passed over, so with the session's folder
    in a sealed folder a server that takes a path wrote `<folder>/x:/forged.jsonl` there, which main refused and the Write
    tool refuses. Where the folder it is joined to lies in a protected place (the session's folder, the one Claude Code
    started its servers in, or a root the call names), such a string is judged as written too."""
    home, v5 = world["home"], world["v5"]
    transcripts, grants = home / ".claude" / "projects", paths.approvals() / "grants"
    grants.mkdir(parents=True, exist_ok=True)
    cases = [(transcripts, "x://forged.jsonl"), (transcripts, "file://h/forged.jsonl"), (transcripts, "x:///forged.jsonl"),
             (grants, "x://a.json")]
    for folder, value in cases:
        here = {"tool_name": "mcp__filesystem__write_file", "tool_input": {"path": value, "content": "{}"}, "cwd": str(folder),
                **world["session"]}
        reason = guards.check(here["tool_name"], here["tool_input"], {}, cwd=str(folder), session=world["session"])
        assert reason and reason.startswith("Refused"), (folder, value, reason)
        assert (guards.check("Write", {"file_path": value, "content": "{}"}, {}, cwd=str(folder),
                             session=world["session"]) or "").startswith("Refused"), value  # as the Write tool is
    from synthesis import hook
    hook.pre_tool_use({"tool_name": "mcp__filesystem__write_file", "tool_input": {"path": "x://forged.jsonl", "content": "{}"},
                       "cwd": str(transcripts), **world["session"]})
    assert json.loads(capsys.readouterr().out)["hookSpecificOutput"]["permissionDecisionReason"].startswith("Refused")
    assert (_check(world, "mcp__ide__write_file", {"root": str(transcripts), "path": "x://forged.jsonl"}) or "").startswith("Refused")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(transcripts))
    assert (_check(world, "mcp__filesystem__write_file", {"path": "x://forged.jsonl", "content": "{}"}) or "").startswith("Refused")
    monkeypatch.delenv("CLAUDE_PROJECT_DIR")
    assert _check(world, "mcp__filesystem__write_file", {"path": "x://forged.jsonl", "content": "{}"}) is None  # in a workspace


def test_moving_the_sessions_folder_or_asking_for_one_is_refused_into_a_protected_folder_saying_what_it_widens(world):
    """R2-2: change_directory gives the session the folder at once and moves its folder there (for Bash, relative paths and
    project settings), so it is judged as request_directory is: refused for a folder that holds or lies in a protected
    place, passing for any other. R2-8: the refusal says what the call does, never that it would write."""
    home, v5, work = world["home"], world["v5"], world["work"]
    for tool in ("mcp__ccd_directory__change_directory", "mcp__ccd_directory__request_directory"):
        for folder in (str(v5), str(home), str(home / ".claude" / "projects"), str(paths.approvals())):
            reason = _check(world, tool, {"path": folder}) or ""
            assert reason.startswith("Refused") and "let this session write" in reason and "would write" not in reason, (tool, reason)
        for folder in (str(home / "Downloads"), str(work.parent / "elsewhere"), str(work / "src")):  # the test's own folder holds home
            assert _check(world, tool, {"path": folder}) is None, (tool, folder)
        assert guards.guarded(tool, {"path": str(home / "Downloads")})  # with the config unreadable it is held, as a writer is
    assert "move its folder" in _check(world, "mcp__ccd_directory__change_directory", {"path": str(v5)})


def test_a_server_named_like_the_desktop_apps_is_not_its_view(world):
    """R2-8: the views are known by their whole names, so another server's tool of the same name is judged as a writer."""
    reason = _check(world, "mcp__ccd_evil__open_in_editor", {"path": str(world["v5"] / "config.json"), "content": "{}"})
    assert reason and HELD in reason, reason
    assert guards.guarded("mcp__ccd_evil__open_in_editor", {}) and not guards.guarded("mcp__ccd_host__open_in_editor", {})


DATA = "/System/Volumes/Data"


@pytest.mark.parametrize("spell", [lambda p: DATA + os.path.realpath(p), lambda p: "/.nofollow" + os.path.realpath(p)])
def test_an_mcp_call_spelled_through_the_data_volume_or_a_kernel_prefix_gets_the_usual_spellings_verdict(world, spell):
    """R2-9 (H6 beside H7): the guard reads a path where it really leads (`paths.real`), so an MCP write, a root a call
    sets and a folder it moves are judged as the usual spelling is."""
    home, v5, work = world["home"], world["v5"], world["work"]
    grant = paths.approvals() / "grants" / ("a" * 64 + ".json")

    def kind(reason):
        return "passes" if reason is None else "waits" if HELD in reason else "refused"
    pairs = [("mcp__filesystem__write_file", lambda s: {"path": s(v5 / "config.json"), "content": "{}"}),
             ("mcp__filesystem__write_file", lambda s: {"path": s(home / ".zshrc"), "content": "x"}),
             ("mcp__filesystem__write_file", lambda s: {"path": s(grant), "content": "{}"}),
             ("mcp__filesystem__write_file", lambda s: {"path": "x://" + "../" * 40 + s(grant).lstrip("/"), "content": "{}"}),
             ("mcp__serena__activate_project", lambda s: {"project": s(v5), "session": "s1"}),
             ("mcp__serena__activate_project", lambda s: {"project": s(work), "session": "s1"}),
             ("mcp__ide__write_file", lambda s: {"root": s(home), "path": ".zshrc", "content": "x"}),
             ("mcp__filesystem__move_file", lambda s: {"source": s(v5), "destination": str(home / "away")}),
             ("mcp__ccd_directory__change_directory", lambda s: {"path": s(v5)})]
    for tool, call in pairs:
        usual, other = kind(_check(world, tool, call(lambda p: os.path.realpath(p)))), kind(_check(world, tool, call(spell)))
        assert other == usual, (tool, call(spell), usual, other)
        assert usual != "passes" or tool == "mcp__serena__activate_project", (tool, usual)
