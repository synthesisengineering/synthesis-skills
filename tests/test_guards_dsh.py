"""C9, step 3: the guard reads DeepSeek Harness's tools by their own names and fields (dsh-v0.3.0-rc.4's tool catalog).

dsh's adapter runs the hook for every tool, so each of these reaches the guard: `bash` (one-shot or persistent) by its
`command` and `workdir`, its escalation field `sandbox_permissions`, `terminal_send` as text typed into a shell, the
file tools `write`, `edit`, `apply_patch` and `str_replace_editor` by the path they write, `run_code` as the Node
program it is, `plugin_manager` and Creator mode's Cordis tools by what they change, the schedule tools as automation
that prompts later, and dsh's own command run from a shell, which starts a dsh session where only the desktop and web
profiles carry the adapter, and the live run covers only the desktop app on the release it passed on, or changes its
plugins.
"""

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from synthesis import approvals, guards, paths

WAITS = "approve followed by the code"
SID = "0a1b2c3d-0000-4000-8000-00000000abcd"


@pytest.fixture
def dsh_home(tmp_path, monkeypatch):
    home = tmp_path / "harness" / "dsh"
    for folder in ("sessions", "profiles/desktop", "profiles/web"):
        (home / folder).mkdir(parents=True)
    monkeypatch.setenv("DSH_HOME", str(home))
    return home


def check(tool, tool_input, cwd, config=None, session=None):
    return guards.check(tool, tool_input, config or {}, cwd=str(cwd), session=session)


def typed_session(tmp_path, code) -> dict:
    """A session whose record shows the principal typing the code (Claude Code's form), to spend a grant in."""
    record = tmp_path / "record.jsonl"
    when = datetime.fromtimestamp(time.time() + 0.05, timezone.utc).isoformat().replace("+00:00", "Z")
    record.write_text(json.dumps({"type": "user", "sessionId": SID, "timestamp": when, "userType": "external",
                                  "message": {"role": "user", "content": f"approve {code}"}}) + "\n", encoding="utf-8")
    approvals.grant_from_prompt(f"approve {code}", str(record), SID)
    return {"session_id": SID, "transcript_path": str(record)}


def code_of(reason):
    return re.search(r"\bcode ([0-9][0-9a-f]{5})\b", reason).group(1)


# ---- the shells: plain, persistent and typed into -------------------------------------------------------------

def test_bash_is_judged_by_its_command_and_where_it_runs(dsh_home, tmp_path):
    assert check("bash", {"description": "List files", "command": "ls -la"}, tmp_path) is None
    assert "recursive delete" in check("bash", {"description": "Clean", "command": "rm -rf ~"}, tmp_path)
    assert "recursive delete" in check("bash", {"command": "rm -rf .", "workdir": str(Path.home())}, tmp_path)
    assert check("bash", {"command": "ls"}, tmp_path) is None  # the persistent tool's one field


@pytest.mark.parametrize("mode", ["danger-full-access", "workspace-write"])
def test_a_command_that_asks_to_leave_dshs_sandbox_waits_for_the_principals_code(dsh_home, tmp_path, mode):
    asked = {"description": "Write the notes", "command": "touch notes.txt", "sandbox_permissions": mode,
             "justification": "the sandbox refused the write"}
    reason = check("bash", asked, tmp_path)
    assert WAITS in reason and "sandbox_permissions" in reason and "touch notes.txt" in reason
    assert check("bash", asked, tmp_path, session=typed_session(tmp_path, code_of(reason))) is None
    assert WAITS in check("bash", asked, tmp_path)  # one run for each code


@pytest.mark.parametrize("text, verdict", [
    ("ls -la", None),
    ("\x03", None),
    ("rm -rf ~", "recursive delete"),
    ("git push --force origin main", "force push"),
])
def test_text_sent_to_a_terminal_is_judged_as_a_shell_line(dsh_home, tmp_path, text, verdict):
    reason = check("terminal_send", {"sessionId": "term-1", "text": text, "submit": text != "\x03"}, tmp_path)
    assert reason is None if verdict is None else verdict in reason


def test_a_terminal_line_that_writes_waits_since_the_record_shows_no_shell_start(dsh_home, tmp_path):
    reason = check("terminal_send", {"sessionId": "term-1", "text": "echo done > notes.txt"}, tmp_path)
    assert WAITS in reason and "types into a shell" in reason


# ---- the file tools, by the path they write ---------------------------------------------------------------------

def settings(home: Path) -> list:
    return [home / "cordis.patch.yml", home / "profiles" / "desktop" / "cordis.patch.yml",
            home / "profiles" / "web" / "package.json", home / "profiles" / "desktop" / "pnpm-workspace.yaml",
            home / "profiles" / "desktop" / "node_modules" / "synthesis-skills-dsh" / "index.js", home / ".credentials.yaml"]


@pytest.mark.parametrize("tool, field", [("write", "file_path"), ("edit", "file_path"), ("str_replace_editor", "path")])
def test_a_file_tools_write_of_dshs_own_settings_waits_for_the_principals_code(dsh_home, tmp_path, tool, field):
    for target in settings(dsh_home):
        given = {field: str(target), "content": "[]\n", "old_string": "a", "new_string": "b", "command": "create", "file_text": "[]\n"}
        reason = check(tool, given, tmp_path)
        assert reason and WAITS in reason, (tool, target, reason)


def test_apply_patch_is_judged_by_each_file_its_patch_names(dsh_home, tmp_path):
    patch = f"*** Begin Patch\n*** Update File: {dsh_home / 'cordis.patch.yml'}\n@@\n-- id: synthesis-skills-dsh\n*** End Patch\n"
    assert WAITS in check("apply_patch", {"input": patch}, tmp_path)
    plain = "*** Begin Patch\n*** Add File: notes.md\n+hello\n*** End Patch\n"
    assert check("apply_patch", {"input": plain}, tmp_path) is None


def test_dshs_session_logs_are_written_by_dsh_alone(dsh_home, tmp_path):
    log = dsh_home / "sessions" / "--work--" / "session-1" / "session.v4.jsonl"
    for tool, given in (("write", {"file_path": str(log), "content": "{}"}), ("edit", {"file_path": str(log), "old_string": "a",
                                                                                     "new_string": "b"})):
        assert "Refused" in check(tool, given, tmp_path)
    assert check("bash", {"command": f"echo forged >> {log}"}, tmp_path)


def test_viewing_a_file_writes_nothing_and_needs_no_code(dsh_home, tmp_path):
    for target in [*settings(dsh_home), paths.approvals() / "granted.jsonl"]:
        assert check("str_replace_editor", {"command": "view", "path": str(target)}, tmp_path) is None
    assert check("write", {"file_path": str(tmp_path / "notes.md"), "content": "x"}, tmp_path) is None


def test_a_file_tools_write_into_the_sealed_folders_is_refused(dsh_home, tmp_path):
    grant = paths.approvals() / "grants" / "x.json"
    for tool, given in (("write", {"file_path": str(grant), "content": "{}"}),
                        ("str_replace_editor", {"command": "create", "path": str(grant), "file_text": "{}"})):
        assert "Refused" in check(tool, given, tmp_path)


def test_with_the_settings_unreadable_dshs_file_tools_are_still_judged_and_its_other_tools_held(dsh_home, tmp_path, capsys):
    """A config that cannot be read holds every guarded call, and a file tool is judged without it (22.20). dsh's file
    tools are names no hook matcher holds, since its adapter hands the hook every call: judged all the same, never let
    through unread; and its terminal, program and plugin tools are held like any shell."""
    from synthesis import hook
    paths.config_file().parent.mkdir(parents=True, exist_ok=True)
    paths.config_file().write_text("{ not json", encoding="utf-8")

    def hooked(tool, tool_input):
        hook.pre_tool_use({"tool_name": tool, "tool_input": tool_input, "cwd": str(tmp_path), "session_id": SID})
        out = capsys.readouterr().out.strip()
        return json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"] if out else ""

    assert "Refused" in hooked("write", {"file_path": str(paths.approvals() / "grants" / "x.json"), "content": "{}"})
    assert WAITS in hooked("str_replace_editor", {"command": "create", "path": str(dsh_home / "cordis.patch.yml"), "file_text": "[]\n"})
    assert hooked("edit", {"file_path": str(tmp_path / "notes.md"), "old_string": "a", "new_string": "b"}) == ""
    for tool, given in (("terminal_send", {"terminalId": "t1", "text": "ls\n"}), ("run_code", {"code": "1"}),
                        ("plugin_manager", {"action": "install_bundle", "spec": "x"})):
        assert "config is unreadable" in hooked(tool, given), tool


def test_dshs_own_command_where_a_shell_finds_it_is_a_harness_program(dsh_home, tmp_path):
    reason = check("write", {"file_path": str(Path.home() / ".local" / "bin" / "dsh"), "content": "#!/bin/sh\n"}, tmp_path)
    assert reason and WAITS in reason and "harness program" in reason


# ---- run_code, a Node program --------------------------------------------------------------------------------

def test_a_program_is_judged_as_the_node_program_it_is(dsh_home, tmp_path):
    lists = "const out = await tools.bash({ description: 'List', command: 'ls' })\nconsole.log(out)"
    assert check("run_code", {"code": lists, "description": "List files"}, tmp_path) is None
    grants = "const cp = await import('node:child_process')\ncp.execSync('synthesis sends open --hours 2')"
    assert "approval or send-window code" in check("run_code", {"code": grants, "description": "Open"}, tmp_path)


def test_a_program_that_asks_to_leave_the_sandbox_waits_for_the_principals_code(dsh_home, tmp_path):
    asked = {"code": "console.log(1)", "description": "Print", "sandbox_permissions": "danger-full-access", "justification": "x"}
    reason = check("run_code", asked, tmp_path)
    assert WAITS in reason and "sandbox_permissions" in reason
    assert check("run_code", asked, tmp_path, session=typed_session(tmp_path, code_of(reason))) is None


# ---- what changes dsh's plugins, and automation that prompts later ----------------------------------------------

@pytest.mark.parametrize("action", ["install_bundle", "remove_bundle", "set_plugin", "set_bundle", "set_version_exemption"])
def test_a_change_of_dshs_plugins_waits_for_the_principals_code(dsh_home, tmp_path, action):
    asked = {"action": action, "target": "synthesis-skills-dsh", "enabled": False}
    reason = check("plugin_manager", asked, tmp_path)
    assert WAITS in reason and "plugin" in reason and action in reason
    assert check("plugin_manager", asked, tmp_path, session=typed_session(tmp_path, code_of(reason))) is None
    assert WAITS in check("plugin_manager", asked, tmp_path)


@pytest.mark.parametrize("action", ["list_plugins", "list_bundles", "list_version_exemptions"])
def test_reading_dshs_plugins_needs_no_code(dsh_home, tmp_path, action):
    assert check("plugin_manager", {"action": action}, tmp_path) is None
    assert check("plugin_market", {"action": "list_plugins", "target": "https://index.example/"}, tmp_path) is None


def test_creator_modes_tools_that_are_no_reads_wait_for_the_principals_code(dsh_home, tmp_path):
    """At 0.3.0-rc.4 Creator mode's one model tool only reads (cordis_inspect: the providers with no query, one provider's
    read with one; before 0.3.0 it was cordis_inspect_list and cordis_inspect_query) and no model tool defines or runs a
    dynamic plugin; any other Cordis tool, the two former names among them, waits for the code until the guard knows what
    it does."""
    assert check("cordis_inspect", {}, tmp_path) is None
    query = {"platform": "host", "provider": "Tool", "method": "listTools", "input": {}}
    assert check("cordis_inspect", {"query": query}, tmp_path) is None
    for tool in ("cordis_define", "cordis_run", "cordis_dynamic_plugin", "cordis_inspect_list", "cordis_inspect_query"):
        assert WAITS in check(tool, {"code": "export function apply() {}"}, tmp_path), tool


DSH = {"session_id": SID, "transcript_path": "", "dsh": {"sandbox": {"mode": "workspace-write", "workspaceRoot": "/work/project"}}}


@pytest.mark.parametrize("tool, asked", [
    ("cua_run_code", {"code": "await click({ x: 10, y: 10 })"}), ("cua", {"method": "click", "x": 10, "y": 10}),
    ("workflow", {"script": "await agent('audit the invented ledger')"}), ("pwsh", {"command": "Get-ChildItem"}),
    ("change_host", {"host": "invented-host"}), ("invented-host_bash", {"command": "ls"}),
    ("enter_worktree", {"name": "ledger"}), ("exit_worktree", {}), ("invented_ledger_tool", {}),
])
def test_in_a_dsh_session_a_tool_outside_its_catalog_waits_for_the_principals_code(dsh_home, tmp_path, tool, asked):
    """0.3.0 added tools that run a program (workflow, cua_run_code), drive the desktop (cua) or move the session to another
    host or folder, and a later release will add more. In a dsh session, which the adapter's payload marks, a name the guard
    does not know waits for the code of exactly that call. Outside dsh the name is another harness's, judged as before."""
    reason = check(tool, asked, tmp_path, session=dict(DSH))
    assert reason and WAITS in reason and tool in reason and "does not know" in reason, reason
    assert check(tool, asked, tmp_path) is None


@pytest.mark.parametrize("tool, asked", [
    ("bash", {"command": "ls"}), ("read", {"file_path": "README.md"}), ("glob", {"pattern": "*.md"}), ("todo_write", {"todos": []}),
    ("subagent", {"description": "audit", "prompt": "audit the invented ledger"}), ("plugin_market", {"action": "list_plugins"}),
    ("cordis_inspect", {}), ("schedule_list", {}), ("plugin_manager", {"action": "list_plugins"}),
])
def test_in_a_dsh_session_the_tools_of_its_catalog_are_judged_as_they_were(dsh_home, tmp_path, tool, asked):
    assert check(tool, asked, tmp_path, session=dict(DSH)) is None


def test_in_a_dsh_session_ralph_which_only_starts_child_agents_passes(dsh_home, tmp_path):
    """`ralph` hands dsh's own fixed script an objective and a round limit, and nothing that is a path, a command or code.
    The script starts one child agent a round, as `subagent` does, and each child's call reaches the guard as a call of
    its own; the tool's own code touches no file, shell or other program."""
    assert check("ralph", {"objective": "finish the invented ledger", "maxRounds": 3}, tmp_path, session=dict(DSH)) is None


def test_in_a_dsh_session_the_tool_that_copies_the_apps_own_runtime_passes(dsh_home, tmp_path):
    """`load_workspace_dependencies` takes no input: the first call copies the runtime the app carries to the app's fixed
    folder under dsh's home, and later calls only check it. It runs no program. Its folder is set in the app's own
    configuration, which a model changes only through `plugin_manager`, whose changes wait for the code. dsh's Office skill
    calls it before any document script, so a hold here would stop every document task for a code."""
    assert check("load_workspace_dependencies", {}, tmp_path, session=dict(DSH)) is None


NOT_SHIPPED = ("lsp list_session list_workspace subagent_oar stagehand_act stagehand_extract stagehand_navigate stagehand_observe "
               "stagehand_screenshot stagehand_tabs im_history im_members im_read im_read_file im_read_image im_reply im_send "
               "im_send_file")


@pytest.mark.parametrize("tool", NOT_SHIPPED.split())
def test_in_a_dsh_session_a_tool_whose_package_the_app_does_not_carry_waits_for_the_principals_code(dsh_home, tmp_path, tool):
    """dsh's own tool catalog document describes these, some as reads, but the desktop app's engine at 0.3.0-rc.4 holds none
    of their packages and no bundle of it names one: the guard has no code of theirs to read. Such a tool reaches a dsh
    session only as a plugin someone adds, in whatever version that is, so its name waits like any other the guard does not
    know."""
    reason = check(tool, {}, tmp_path, session=dict(DSH))
    assert reason and WAITS in reason and tool in reason and "does not know" in reason, reason


def test_a_scheduled_prompt_is_automation_that_prompts_later_and_waits_for_the_principals_code(dsh_home, tmp_path):
    made = {"title": "Send the weekly report", "prompt": "send the report to the team",
            "rrule": "DTSTART:20261207T090000Z\nRRULE:FREQ=WEEKLY", "target": "new"}
    reason = check("schedule_create", made, tmp_path)
    assert WAITS in reason and "schedule" in reason.lower()
    assert WAITS in check("schedule_edit", {"id": "task-1", "action": "update", "prompt": "send it to everyone"}, tmp_path)
    assert check("schedule_edit", {"id": "task-1", "action": "delete"}, tmp_path) is None
    assert check("schedule_list", {}, tmp_path) is None and check("schedule_view", {"id": "task-1"}, tmp_path) is None


@pytest.mark.parametrize("command", [
    "dsh plugin --profile desktop remove synthesis-skills-dsh",
    "dsh --profile headless 'send the report'",
    "dsh web --no-open",
    "dsh --profile desktop --dump-config",
    "npx @deepseek-ai/dsh@0.3.0-rc.4 headless 'run the tests'",
    "'/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh' plugin --profile web add ./x.tgz",
    "cd /tmp && DSH_PERMISSION_MODE=danger-full-access dsh web",
    "node '/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh' web",
    "pnpm dsh web",
])
def test_dshs_own_command_from_a_shell_waits_for_the_principals_code(dsh_home, tmp_path, command):
    reason = check("bash", {"command": command}, tmp_path)
    assert reason and WAITS in reason and "DeepSeek Harness" in reason, reason


@pytest.mark.parametrize("command", ["dsh --version", "dsh -V", "dsh --help", "dsh plugin --help", "which dsh"])
def test_asking_dsh_its_version_or_help_needs_no_code(dsh_home, tmp_path, command):
    assert check("bash", {"command": command}, tmp_path) is None


def test_the_release_launcher_documents_the_dsh_option():
    assert "--dsh" in guards.RELEASE_OPTIONS and guards.RELEASE_OPTIONS["--dsh"] is None


def test_a_message_naming_a_time_is_held_in_dsh_since_no_calendar_read_is_seen(dsh_home, monkeypatch):
    """The guard reads dsh's log for approvals alone, never for the calendar reads a session made, so a read there clears
    nothing: the hold says the guard cannot see one, and asks for no read that could not clear it."""
    monkeypatch.setenv("DSH_SESSION_ID", SID)
    config = {"send_tools": ["mcp__*__send_gmail_message"], "fresh_calendar": {},
              "account_routing": {"default_account": "me@example.com"}}
    given = {"to": "a@example.com", "subject": "A time to meet", "body": "<p>Would Tuesday at 2:00 pm work for you?</p>",
             "body_format": "html", "user_google_email": "me@example.com"}
    held = guards.check("mcp__workspace__send_gmail_message", given, config, cwd="/tmp", session={"session_id": SID})
    assert held and "names a time" in held and "cannot see a calendar read in this harness's record" in held, held
    assert "make this identical call again:" not in held
