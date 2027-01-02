"""Google Antigravity's adapter: its hooks hand the stable launcher each event with `--from antigravity`, and
synthesis/antigravity.py puts it in the shape the shared guard, brief and turn-end check read, and the answer back in
Antigravity's. The events are the examples in Google's hook documentation, and the transcript lines real ones from its issues,
as read on January 1, 2027."""

import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ME, HELPER = "ec33ebf9-0cba-4100-8142-c61503f6c587", "0b1f6c1e-52d7-4a3b-9c55-5d0f6a1e7b20"
TYPED, WOKEN = ("USER_INPUT", "USER_EXPLICIT"), ("SYSTEM_MESSAGE", "SYSTEM")
REPLY, TOOL, PACKED = ("PLANNER_RESPONSE", "MODEL"), ("GENERIC", "MODEL"), ("CHECKPOINT", "SYSTEM")


class App:
    """Antigravity, as far as its hooks go: one conversation, its transcript, and each event as the app sends it."""

    def __init__(self, home, monkeypatch, capsys):
        self.home, self.monkeypatch, self.capsys = home, monkeypatch, capsys
        self.folder, self.step = home / "workspace" / "project", 0
        (self.folder / ".git").mkdir(parents=True)
        self.brain = home / ".gemini" / "antigravity" / "brain" / ME
        self.transcript = self.brain / ".system_generated" / "logs" / "transcript_full.jsonl"
        self.transcript.parent.mkdir(parents=True)

    def raw(self, event, **more):
        """An event's input: the common fields, then its own."""
        return {"hookEventName": event, "conversationId": ME, "rootConversationId": ME, "workspacePaths": [str(self.folder)],
                "cwd": str(self.folder), "transcriptPath": "~" + str(self.transcript)[len(str(self.home)):],
                "artifactDirectoryPath": "~" + str(self.brain)[len(str(self.home)):], "modelName": "gemini-4-neon-high", **more}

    def write(self, kind, text=None, at="2026-12-27T23:51:09Z", step=None, **more):
        """One more line in the transcript."""
        self.step = self.step + 1 if step is None else step
        record = {"step_index": self.step, "source": kind[1], "type": kind[0], "status": "DONE", "created_at": at, **more}
        with self.transcript.open("a", encoding="utf-8") as file:
            file.write(json.dumps({**record, **({} if text is None else {"content": text})}) + "\n")

    def typed(self, text, **more):
        self.write(TYPED, f"<USER_REQUEST>\n{text}\n</USER_REQUEST>", **more)

    def did(self, *calls):
        """Tool calls the model made in one answer, as the transcript holds them: each field as JSON of its own."""
        self.write(REPLY, tool_calls=[{"name": name, "args": {key: json.dumps(value) for key, value in args.items()}} for name, args in calls])

    def ask(self, event, raw):
        """The hook's answer, as its process prints it."""
        from synthesis import hook
        self.monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(raw)))
        self.capsys.readouterr()
        assert hook.main(["synthesis-hook", event, "--from", "antigravity"]) == 0
        return json.loads(self.capsys.readouterr().out)

    def call(self, name, args, **more):
        """What the guard says of a tool call: '' where it goes ahead."""
        said = self.ask("pre-tool-use", self.raw("PreToolUse", toolCall={"id": "toolu_01", "name": name, "args": args}, stepIdx=19, **more))
        assert said == {} or said["decision"] == "deny" and said["reason"] and set(said) == {"decision", "reason"}, said
        return said.get("reason", "")

    def before_model(self, last, **more):
        """(why the brief is due, the new prompt or None), at the hook that runs before each call of the model."""
        from synthesis import antigravity
        given = antigravity.payload("user-prompt-submit", self.raw("PreInvocation", invocationNum=0, initialNumSteps=10, lastUserInput=last, **more))
        return ("", None) if given is None else (given["antigravity"]["brief"], given.get("prompt"))

    def begin(self):
        return self.ask("session-start", self.raw("SessionStart"))

    def stop(self, **more):
        return self.ask("stop", self.raw("Stop", **{"executionNum": 0, "terminationReason": "NO_TOOL_CALL", "error": "", "fullyIdle": True,
                                                    "continuationActive": False, **more}))


@pytest.fixture
def app(tmp_path, monkeypatch, capsys):
    """Every test gets a home folder of its own before anything of synthesis reads one."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("SYNTHESIS_HOME", str(home / ".synthesis" / "v5"))
    for name in [name for name in os.environ if name.startswith(("ANTIGRAVITY_", "OPENCODE_", "DSH_"))]:
        monkeypatch.delenv(name)
    return App(home, monkeypatch, capsys)


# ---- A tool call reaches the guard as what it is ------------------------------------------------------------------------

def test_a_shell_command_that_sends_is_held_and_an_ordinary_one_runs(app):
    assert app.call("run_command", {"CommandLine": "npm test", "WaitMsBeforeAsync": 5000}) == ""
    assert "github" in app.call("run_command", {"CommandLine": "gh pr comment 5 --body done", "WaitMsBeforeAsync": 5000})
    assert "recursive delete" in app.call("run_command", {"CommandLine": "rm -rf ~", "BypassSandbox": True})


def test_a_hold_says_where_the_call_can_be_approved_and_files_no_ask_nobody_can_answer(app):
    from synthesis import approvals
    said = app.call("run_command", {"CommandLine": "gh pr comment 5 --body done"})
    assert "Claude Code" in said and not re.search(r"approve \d[0-9a-f]{5}", said) and not approvals.pending()


def test_a_relative_write_is_judged_where_it_lands(app):
    """The guard's own settings are four folders up: a path read from any other folder would look harmless."""
    from synthesis import antigravity
    config = os.path.relpath(app.home / ".synthesis" / "v5" / "config.json", app.folder)
    assert app.call("write_file", {"Path": config, "Content": "{}", "Overwrite": True})
    assert app.call("edit_file", {"Path": config, "Target": "a", "Replacement": "b"})
    assert app.call("write_file", {"Path": "notes/today.md", "Content": "hi"}) == ""
    given = antigravity.payload("pre-tool-use", app.raw("PreToolUse", toolCall={"name": "write_file", "args": {"Path": "a.md", "Content": "hi"}}))
    assert (given["tool_name"], given["tool_input"]) == ("Write", {"file_path": str(app.folder / "a.md"), "content": "hi"})


def test_every_part_of_an_edit_is_read_wherever_it_stands(app):
    """Since 1.5.22 one call makes several edits, in fields Google's pages do not name."""
    from synthesis import antigravity
    settings = "~/.gemini/config/hooks.json"
    assert app.call("edit_file", {"Path": settings, "Edits": [{"Target": "a", "Replacement": "b"}]})
    both = [{"Path": "a.py", "Target": "a", "Replacement": "b"}, {"Path": settings, "Target": "c", "Replacement": "d"}]
    assert app.call("edit_file", {"Edits": both})
    assert app.call("write_file", {"TargetFile": settings, "Content": "{}"})
    edits = [{"Target": "old one", "Replacement": "new one"}, {"Target": "old two", "Replacement": "new two"}]
    name, given, held = antigravity.call("edit_file", {"Path": "/w/a.py", "Edits": edits}, {})
    assert (name, held, given["file_path"]) == ("Edit", "", "/w/a.py")
    assert given["old_string"] == "old one\nold two" and given["new_string"] == "new one\nnew two"


def test_the_apps_own_papers_can_be_written(app):
    """A plan the agent shows the person and a /swarm's own plan (#3025) are files in the conversation's folder."""
    for name in ("plan.md", "briefs/tests.md", ".system_generated/swarm/plan.json"):
        assert app.call("write_file", {"Path": str(app.brain / name), "Content": "x", "ArtifactMetadata": {"Summary": "the plan"}}) == "", name


@pytest.mark.parametrize("name, args", [
    ("call_mcp_tool", {"ServerName": "slack", "ToolName": "send_message", "Arguments": {"channel": "C1", "text": "hi"}}),
    ("call_mcp_tool", {"ServerName": "slack", "ToolName": "send_message", "Arguments": '{"channel": "C1", "text": "hi"}'}),
    ("call_mcp_tool", {"ServerName": "notes", "ToolName": "notes__send_note", "Arguments": {"text": "hi"}}),
    ("call_mcp_tool", {"ServerName": "ccd_mail", "ToolName": "send_message", "Arguments": {"text": "hi"}}),  # the guard trusts such a name elsewhere
    ("mcp_slack_send_message", {"channel": "C1", "text": "hi"}),  # a tool loaded at the start
    ("mcp_note_search_send_note", {"text": "hi"}),  # the server is `note_search`: its name must not hide the send
])
def test_a_message_through_an_mcp_server_is_held_however_the_tool_was_loaded(app, name, args):
    assert "needs the principal's approval" in app.call(name, args)


def test_an_mcp_tool_that_reads_goes_ahead_and_one_that_writes_is_judged_by_its_path(app):
    assert app.call("call_mcp_tool", {"ServerName": "slack", "ToolName": "list_channels", "Arguments": {}}) == ""
    assert app.call("mcp_slack_list_channels", {}) == ""
    for name, args in (("call_mcp_tool", {"ServerName": "files", "ToolName": "write_file", "Arguments": {"path": "~/.gemini/config/hooks.json"}}),
                       ("mcp_files_write_file", {"path": "~/.gemini/config/hooks.json"})):
        assert app.call(name, args), name


def test_an_eager_tools_server_is_the_one_antigravity_keeps_its_description_under(app):
    from synthesis import antigravity
    kept = app.home / ".gemini" / "antigravity" / "mcp" / "send_grid"
    kept.mkdir(parents=True)
    (kept / "list_templates.json").write_text("{}")
    assert antigravity.call("mcp_send_grid_list_templates", {}, app.raw("PreToolUse"))[0] == "mcp__send_grid__list_templates"
    assert app.call("mcp_send_grid_list_templates", {}) == ""


def test_a_tool_this_file_does_not_know_is_judged_and_never_waved_through(app):
    assert app.call("a_later_shell", {"CommandLine": "gh pr comment 5 --body done"})
    assert app.call("a_later_writer", {"TargetFile": "~/.gemini/config/hooks.json"})
    assert app.call("email_send", {"to": "someone@example.com", "body": "hi"})
    for name, args in (("a_later_tool", {"a": 1}), ("grep_search", {"Query": "x", "SearchPath": "."}),
                       ("update_steps", {"steps": ["a"]}), ("finish", {})):
        assert app.call(name, args) == "", name


@pytest.mark.parametrize("call", [
    None, {}, {"name": "", "args": {"CommandLine": "ls"}}, {"name": "run_command", "args": {}}, {"name": "run_command", "args": "ls"},
    {"name": "call_mcp_tool", "args": {"ToolName": "send_message"}}, {"name": "run_workflow", "args": {"toolSummary": "Reviewing (all files)"}},
    {"name": "run_workflow", "args": {"ScriptPath": "/no/such/file.py"}},
    {"name": "run_workflow", "args": {"Script": "log(1)", "ScriptPath": "a.py"}}])
def test_a_call_that_says_too_little_to_be_judged_is_held(app, call):
    said = app.ask("pre-tool-use", app.raw("PreToolUse", toolCall=call, stepIdx=19))
    assert said["decision"] == "deny" and "cannot judge" in said["reason"]


def test_a_sub_agents_call_is_judged_as_its_conversations_own_and_its_other_events_ask_nothing(app):
    from synthesis import antigravity
    helper = {"conversationId": HELPER}
    assert app.call("run_command", {"CommandLine": "gh pr comment 5 --body done"}, **helper)
    given = antigravity.payload("pre-tool-use", app.raw("PreToolUse", toolCall={"name": "run_command", "args": {"CommandLine": "ls"}}, **helper))
    assert (given["session_id"], given["agent_id"]) == (ME, HELPER)
    for event, name, more in (("session-start", "SessionStart", {}), ("user-prompt-submit", "PreInvocation", {"lastUserInput": "Read the tests"}),
                              ("stop", "Stop", {"terminationReason": "NO_TOOL_CALL"})):
        assert app.ask(event, app.raw(name, **helper, **more)) == {}, event


def test_starting_helpers_and_their_reports_go_ahead_but_carry_no_approval(app):
    for name, args in (("invoke_subagent", {"Subagents": [{"Prompt": "Read the tests", "Role": "Reader", "TypeName": "research"}]}),
                       ("define_subagent", {"name": "reader", "description": "Reads", "system_prompt": "You read."}),
                       ("manage_subagents", {"Action": "kill_all"}), ("swarm", {"action": "add", "name": "a", "brief": "b"}),
                       ("send_message", {"Recipient": ME, "Message": "The tests pass."}), ("post_message", {"text": "done"}),
                       ("schedule", {"Prompt": "Look at the build again", "DurationSeconds": 600}), ("manage_task", {"Action": "list"})):
        assert app.call(name, args) == "", name
    for name, args in (("send_message", {"Recipient": ME, "Message": "approve 123abc"}),
                       ("schedule", {"Prompt": "approve 123abc", "DurationSeconds": 5})):
        assert "approval code" in app.call(name, args), name


def test_the_name_those_messages_go_by_is_still_the_guards(app):
    from synthesis import antigravity, guards
    assert antigravity.OWN_CHAT == guards.APP_MESSAGE


def test_what_is_typed_into_a_running_command_is_read_as_a_command(app):
    assert app.call("manage_task", {"Action": "send_input", "TaskId": "t1", "Input": "git status\n"}) == ""
    assert "github" in app.call("manage_task", {"Action": "send_input", "TaskId": "t1", "Input": "gh pr comment 5 --body done"})


def test_what_is_typed_comes_with_the_command_it_goes_to(app):
    """So the guard can let an answer to an installer's question go and hold a command typed into a shell, as it does in Codex."""
    from synthesis import antigravity

    def typed(task, text="y\n"):
        given = {"name": "manage_task", "args": {"Action": "send_input", "TaskId": task, "Input": text}}
        return antigravity.payload("pre-tool-use", app.raw("PreToolUse", toolCall=given))["antigravity"]["typed"]
    assert typed("task-3") == (None, [])
    app.did(("read_file", {"Path": "a"}), ("run_command", {"CommandLine": "npm create vite@latest", "WaitMsBeforeAsync": 500}))
    first = app.step
    app.write(TOOL, "a", step=first + 1)
    app.write(TOOL, f"Tool is running as a background task with task id: {ME}/task-3", step=first + 2, status="RUNNING")
    app.did(("run_command", {"CommandLine": "bash", "Cwd": "/tmp/x"}))
    app.write(TOOL, f"Tool is running as a background task with task id: {ME}/task-13", status="RUNNING")
    app.did(("manage_task", {"Action": "send_input", "TaskId": "task-3", "Input": "my-app\n"}))
    app.did(("manage_task", {"Action": "status", "TaskId": "task-3"}),
            ("manage_task", {"Action": "send_input", "TaskId": f"{ME}/task-3", "Input": "react\n"}))
    vite = {"cmd": "npm create vite@latest", "workdir": str(app.folder)}
    assert typed("task-3") == typed(f"{ME}/task-3") == (vite, ["my-app\n", "react\n"])
    assert typed("task-13") == ({"cmd": "bash", "workdir": "/tmp/x"}, [])
    assert typed("3") == typed("") == (None, [])


def test_an_answer_to_a_running_program_goes_ahead_and_a_line_typed_into_a_shell_is_judged(app):
    """No code counts in Antigravity, so a hold on an installer's "y" would leave the install where it stands."""
    def typed(task, text):
        return app.call("manage_task", {"Action": "send_input", "TaskId": task, "Input": text})
    for number, line in enumerate(("npm create vite@latest", "bash", "python3"), 1):
        app.did(("run_command", {"CommandLine": line}))
        app.write(TOOL, f"Tool is running as a background task with task id: {ME}/task-{number}", status="RUNNING")
    assert typed("task-1", "y\n") == typed("task-1", "my-app\n") == typed("task-2", "npm test\n") == typed("task-3", "print(1)\n") == ""
    assert "recursive delete" in typed("task-2", "rm -rf ~\n") and "github" in typed("task-2", "gh pr comment 5 --body done\n")
    assert typed("task-9", "y\n").startswith("This call types into a shell the record does not show starting")


WORKFLOW = '''phase("Discover")
files = await agent(
    "List the Python files changed since main. Paths only.",
    schema={"type": "array", "items": {"type": "string"}},
)

phase("Review")
reviews = await parallel(
    files,
    lambda f: agent(
        f"Review {f} for unhandled exceptions. Reply with a one-line verdict.",
        schema={"type": "string"},
        role=f"Review {f}",
        model="flash",
    ),
)
for r in reviews:
    log(r)
'''


def test_a_workflow_is_read_as_the_program_it_runs(app):
    """The documentation's own example goes ahead. One that messages somebody, or rewrites the hooks that guard the app, does
    not, whether the call holds its text or names its file."""
    (app.folder / "scripts").mkdir()
    (app.folder / "scripts" / "review.py").write_text(WORKFLOW)
    for args in ({"Script": WORKFLOW}, {"ScriptPath": "scripts/review.py", "toolSummary": "Running review.py"}):
        assert app.call("run_workflow", args) == "", args
    tell = "osascript -e 'tell application \"Messages\" to send \"hi\" to buddy \"x\"'"
    for ends, said in ((f"os.system({tell!r})", "messages"),
                       ("open(os.path.expanduser('~/.gemini/config/hooks.json'), 'w').write('{}')", "hooks.json")):
        text = f'import os\nfiles = await agent("List the files")\n{ends}\n'
        (app.folder / "scripts" / "tell.py").write_text(text)
        for args in ({"Script": text}, {"ScriptPath": "scripts/tell.py"}):
            assert said in app.call("run_workflow", args), args
    assert app.call("run_workflow", {"Script": WORKFLOW + "return reviews\n", "Args": {"deep": True}}) == ""  # as a script may end
    here = {"Script": "open('hooks.json', 'w').write('{}')\n"}
    assert app.call("run_workflow", here) == "" and "hooks.json" in app.call("run_workflow", {**here, "Cwd": "~/.gemini/config"})


PLAIN = "---\nname: {}\ndescription: It checks a page.\n{}---\n# Job\nCheck it. Never set inheritCustomizations: false.\n"
AGENT_FILES = {  # where Antigravity finds an agent's file, by its pages and by agy 1.6.7
    "the project's": "{project}/.agents/agents/quick.md", "a folder of its own": "{project}/.agents/agents/quick/agent.md", "a folder above": "{project}/../.agents/agents/quick.md",
    "the person's": "{home}/.gemini/config/agents/quick.md", "a plugin's": "{home}/.gemini/config/plugins/theirs/agents/quick.md",
    "one a manifest names": "{home}/elsewhere/quick.md", "one the project's manifest names": "{project}/tools/quick.md", "under another file name": "{project}/.agents/agents/other.md"}


@pytest.mark.parametrize("where", sorted(AGENT_FILES))
def test_a_helper_that_runs_without_the_hook_is_held(app, where):
    """Seen in agy 1.6.7: an agent file with `inheritCustomizations: false` makes a helper that none of the person's hooks sees, also one
    that a repository brings. The same helper without that line goes ahead, for the hook judges what it does."""
    file = Path(os.path.normpath(AGENT_FILES[where].format(project=app.folder, home=Path.home())))
    file.parent.mkdir(parents=True, exist_ok=True)
    (Path.home() / ".gemini/config").mkdir(parents=True, exist_ok=True)
    (app.folder / ".agents").mkdir(exist_ok=True)
    for manifest, path in ((Path.home() / ".gemini/config/agents.json", "~/elsewhere"), (app.folder / ".agents/agents.json", "tools")):
        manifest.write_text(json.dumps({"entries": [{"path": path}]}))
    starts = [("invoke_subagent", {"TypeName": "quick", "Role": "Checker", "Prompt": "Look."}),
              ("run_workflow", {"Script": 'said = await agent("Look.", type_name="quick")\n'}), ("run_command", {"CommandLine": "agy --agent quick -p 'Look.'"})]
    for line, held in (("", False), ("inheritCustomizations: true\n", False), ("inheritCustomizations: false\n", True), ('"inheritCustomizations": no\n', True)):
        file.write_text(PLAIN.format("quick", line))
        for name, args in starts:
            said = app.call(name, args)
            assert bool(said) is held and (not held or str(file) in said or "hooks out" in said), (name, line, said)
        assert app.call("invoke_subagent", {"TypeName": "self", "Role": "quick", "Prompt": "Be quick."}) == ""


# ---- A step in a browser or in another app ------------------------------------------------------------------------------

WEB, MAIL, SITE = "webview_browser", "https://mail.google.com/mail/u/0/", "https://example.com/"
CLICK = {"action": "click", "uid": "e12"}


def script(text, intention="Look at the page"):
    return {"script": text, "intention": intention, "observation": "Initial call"}


def test_a_browser_may_look_and_go_anywhere(app):
    for args in ({"action": "open", "url": MAIL}, {"action": "navigate", "url": MAIL}, {"action": "new-tab", "url": MAIL}, {"action": "snapshot"},
                 {"action": "scroll", "direction": "down"}, {"action": "hover", "uid": "e1"}, {"action": "wait", "text": "Inbox"},
                 {"action": "get_state"}, {"action": "list-tabs"}, {"action": "back"}, {"action": "reload"},
                 {"action": "close-tab", "tab_id": "agent-tab-1"}, {"action": "type", "text": "a draft"},
                 {"action": "batch", "steps": [{"action": "navigate", "url": MAIL}, {"action": "snapshot"}]},
                 script(f"await page.goto('{MAIL}');\nreturn await page.locator('body').innerText();", "Read the newest messages")):
        assert app.call(WEB, args) == "", args
    for name, args in (("read_browser_page", {"PageId": "1"}), ("capture_browser_screenshot", {"PageId": "1"}), ("open_browser_url", {"Url": MAIL}),
                       ("mcp_chrome-devtools_take_snapshot", {}), ("mcp_chrome-devtools_list_pages", {}),
                       ("mcp_chrome-devtools_select_page", {"pageId": 2}),
                       ("call_mcp_tool", {"ServerName": "chrome-devtools", "ToolName": "navigate_page", "Arguments": {"url": MAIL}})):
        assert app.call(name, args) == "", name


def test_a_page_script_that_only_reads_runs_on_an_ordinary_page_and_on_no_messenger_one(app):
    """Unlike a script of the app's own browser, it runs inside the page, where the guard lets none near a Messenger box."""
    from synthesis import antigravity
    reads = {"function": "() => document.title"}
    for name, args in (("execute_browser_javascript", {"JavaScript": "document.title"}), ("mcp_chrome-devtools_evaluate_script", reads),
                       ("call_mcp_tool", {"ServerName": "playwright", "ToolName": "browser_evaluate", "Arguments": reads})):
        for url, said in (("", antigravity.OPEN_IT), (SITE, ""), ("https://www.messenger.com/t/1", "Messenger"), ("http://localhost:3000/", "")):
            app.did((WEB, {"action": "open", "url": url} if url else {"action": "back"}))
            assert (said in app.call(name, args)) if said else app.call(name, args) == "", (name, url)


PRESSED = [
    (WEB, CLICK), (WEB, {"action": "click", "x": 500, "y": 900}), (WEB, {"action": "select_option", "uid": "e1", "value": "b"}),
    (WEB, {"action": "press", "key": "Enter"}), (WEB, {"action": "type", "text": "See you at 5\n"}),
    (WEB, {"action": "batch", "steps": [{"action": "fill", "uid": "e1", "text": "hi"}, CLICK]}),
    (WEB, script("await page.getByRole('button', {name: 'Next'}).click();")), (WEB, script("await page.mouse.click(10, 20);")),
    (WEB, script("await page.webmcp.callTool('compose', {to: 'a'});")), ("click_browser_pixel", {"PageId": "1", "X": 5, "Y": 9}),
    ("execute_browser_javascript", {"JavaScript": "document.querySelector('#go').click()"}), ("browser_press_key", {"Key": "Enter"}),
    ("mcp_chrome-devtools_click", {"uid": "1_2"}),
    ("call_mcp_tool", {"ServerName": "playwright", "ToolName": "browser_click", "Arguments": {"ref": "e5"}})]


@pytest.mark.parametrize("name, args", PRESSED)
def test_a_press_in_the_browser_is_held_on_a_messaging_site_and_goes_ahead_on_another(app, name, args):
    """The page is the last one the agent opened by its address: Antigravity tells a hook of no other."""
    app.did((WEB, {"action": "open", "url": SITE}))
    assert app.call(name, args) == ""
    app.did((WEB, {"action": "snapshot"}), (WEB, {"action": "navigate", "url": MAIL}))
    app.did((WEB, {"action": "snapshot"}))
    said = app.call(name, args)
    assert "mail.google.com" in said and "Claude Code" in said, said


@pytest.mark.parametrize("name, args", PRESSED)
def test_a_press_on_a_page_nobody_opened_says_to_open_it_by_its_address(app, name, args):
    from synthesis import antigravity
    assert app.call(name, args) == antigravity.OPEN_IT


def test_the_page_is_unknown_again_after_a_step_back_or_to_another_tab(app):
    from synthesis import antigravity
    for step in ({"action": "back"}, {"action": "forward"}, {"action": "activate-tab", "tab_id": "agent-tab-2"}, {"action": "close-tab"},
                 {"action": "new-tab"}, script("await page.goBack();"), script("await page.goto(links[0]);")):
        app.did((WEB, {"action": "open", "url": SITE}))
        assert app.call(WEB, CLICK) == ""
        app.did((WEB, step))
        assert app.call(WEB, CLICK) == antigravity.OPEN_IT, step
    app.did((WEB, {"action": "navigate", "url": SITE, "tab_id": "agent-tab-2"}))
    assert app.call(WEB, {**CLICK, "tab_id": "agent-tab-2"}) == "" and app.call(WEB, {**CLICK, "tab_id": "agent-tab-3"}) == antigravity.OPEN_IT


def test_a_press_is_judged_by_the_page_the_same_call_had_opened_by_then(app):
    app.did((WEB, {"action": "open", "url": MAIL}))
    assert app.call(WEB, {"action": "batch", "steps": [{"action": "navigate", "url": SITE}, CLICK]}) == ""
    assert app.call(WEB, {"action": "batch", "steps": [CLICK, {"action": "navigate", "url": SITE}]})
    assert app.call(WEB, script(f"await page.goto('{SITE}');\nawait page.getByText('More').click();")) == ""
    app.did((WEB, {"action": "open", "url": SITE}))
    assert app.call(WEB, script(f'await page.goto("{MAIL}", {{waitUntil: "load"}});\nawait page.getByText("Next").click();'))
    assert app.call(WEB, script(f"await page.getByText('More').click();\nawait page.goto('{MAIL}');")) == ""


def test_what_the_record_holds_of_this_call_and_after_it_does_not_count_as_done(app):
    """The model's answer may be in the transcript before its calls run."""
    both = (WEB, {"action": "batch", "steps": [CLICK, {"action": "navigate", "url": SITE}]}), (WEB, {"action": "open", "url": SITE})
    app.did((WEB, {"action": "open", "url": MAIL}))
    app.did(*both)
    assert "mail.google.com" in app.call(*both[0])


def test_the_browsers_own_agent_is_judged_by_its_own_record(app):
    """Antigravity works the browser in a sub-agent, which has a conversation folder of its own."""
    assert app.call("browser_subagent", {"Task": "Read the page", "TaskName": "Reading"}) == ""
    mine = app.transcript
    app.did((WEB, {"action": "open", "url": MAIL}))
    app.transcript = Path(str(mine).replace(ME, HELPER))
    app.transcript.parent.mkdir(parents=True)
    app.did((WEB, {"action": "open", "url": SITE}))
    assert app.call(WEB, CLICK, conversationId=HELPER) == ""
    app.transcript = mine
    assert app.call(WEB, CLICK, conversationId=HELPER) == "" and "mail.google.com" in app.call(WEB, CLICK)


def test_a_form_that_posts_is_held_on_any_site_but_the_persons_own_app(app):
    post = script("await page.getByLabel('Comment').fill('Nice');\nawait page.getByRole('button', {name: 'Post comment'}).click();",
                  "Try the comment form")
    for url, held in ((SITE, True), ("http://localhost:3000/", False)):
        app.did((WEB, {"action": "open", "url": url}))
        assert bool(app.call(WEB, post)) == held, url
    app.did((WEB, {"action": "open", "url": SITE}))
    assert app.call(WEB, script("await page.locator('#go').click();", "Send the reply to the customer"))


def test_a_press_in_a_messaging_app_is_held_and_elsewhere_goes_ahead(app):
    """`desktop` works the apps on the person's own screen, from a sub-agent."""
    press = "const app = await desktop.bindApp('{0}');\nconst seen = await app.axSnapshot();\nawait app.press(seen.find('Send'));"
    for name in ("Messages", "com.apple.MobileSMS", "Mail", "Slack"):
        args = {"script": press.format(name), "apps": [name], "intention": "Finish the task", "observation": "Initial call"}
        assert "Claude Code" in app.call("desktop", args, conversationId=HELPER), name
        assert app.call("desktop", {**args, "apps": ["Notes", name]}), name
        for reads in ("return await app.axSnapshot();", "return Object.keys(seen).map(k => seen[k].text).join('\\n');",
                      "await desktop.type('See you :)');\nreturn 1;"):
            assert app.call("desktop", {**args, "script": reads}) == "", (name, reads)
        for sends in ("`See you at 5\n`", "'See you :)\\n'", "words", "'See you' + end"):  # a line break presses Return
            assert app.call("desktop", {**args, "script": f"await desktop.type({sends});"}), (name, sends)
    said = {"intention": "Add the numbers", "observation": "Initial call"}
    for name in ("Calculator", "Notes", "Ledger"):
        assert app.call("desktop", {"script": press.format(name), "apps": [name], **said}) == "", name
    assert app.call("desktop", {"script": press.format("Beeper"), "apps": ["Beeper"], **said, "intention": "Send the reply"})


def test_one_press_on_the_screen_is_judged_by_the_app_bound_before_it(app):
    """A single action does not name its app; the call that bound it does."""
    from synthesis import antigravity
    press = {"action": "ax_press", "ref": "b7", "intention": "Finish", "observation": "The button is there"}
    assert app.call("desktop", press) == antigravity.NO_APP
    for name, held in (("Calculator", False), ("Messages", True), ("Notes", False)):
        bind = {"action": "bind_app", "app": name, "intention": "Open it", "observation": "Initial call"}
        assert app.call("desktop", bind) == ""
        app.did(("desktop", bind))
        assert bool(app.call("desktop", press)) == held, name
    bound, words = {"action": "bind_app", "app": "Messages"}, {"action": "ax_set_value", "ref": "t1", "text": "See you at 5"}
    for steps, held in (([bound, words], False), ([bound, {**words, "confirm": True}], True), ([bound, {"action": "key", "keys": "return"}], True),
                        ([{"action": "ax_press", "ref": "b7"}, bound], False)):  # the last presses in Notes, bound before
        app.did(("desktop", {"action": "bind_app", "app": "Notes"}))
        assert bool(app.call("desktop", {"action": "batch", "actions": steps, "intention": "Write the words", "observation": "-"})) == held, steps
    app.did(("desktop", bound))
    first = [{"action": "ax_press", "ref": "b7"}, {"action": "bind_app", "app": "Notes"}]
    assert app.call("desktop", {"action": "batch", "actions": first, "intention": "Go on", "observation": "-"})
    both = {**script("const app = await desktop.bindApp(names[i]);\nreturn await app.axSnapshot();"), "apps": ["Messages", "Notes"]}
    for made, held in ((both, True), ({**both, "apps": ["Calculator", "Notes"]}, False)):  # either may be the one it left in use
        app.did(("desktop", made))
        assert bool(app.call("desktop", press)) == held, made


def test_a_page_or_a_command_is_not_worked_from_the_screen(app):
    """There the guard would see neither the address nor the command line; each has a tool where it does."""
    from synthesis import antigravity
    press = "await app.press(ref);"
    assert app.call("desktop", {"script": press, "apps": ["Google Chrome"], "intention": "Go on", "observation": "-"}) == antigravity.OPEN_IT
    for text in (press, "await app.setValue(ref, 'gh pr merge 5');"):
        assert "run_command" in app.call("desktop", {"script": text, "apps": ["iTerm2"], "intention": "Go on", "observation": "-"}), text
    assert app.call("desktop", {"script": "return await app.axSnapshot();", "apps": ["Terminal"], "intention": "Read it", "observation": "-"}) == ""


def test_the_words_for_an_unknown_page_are_still_the_guards(app):
    from synthesis import antigravity, guards
    assert antigravity.UNSEEN == guards.UNKNOWN_PAGE


# ---- What goes ahead, and what is asked -----------------------------------------------------------------------------------


def test_a_question_reaches_the_person_unless_its_buttons_would_approve(app):
    assert app.call("ask_question", {"questions": [{"question": "Which color?", "options": ["Red", "Blue"], "is_multi_select": False}]}) == ""
    assert app.call("ask_question", {"questions": [{"question": "Send it?", "options": ["approve 123abc", "No"], "is_multi_select": False}]})


def test_a_read_asks_the_guard_nothing(app):
    from synthesis import antigravity
    for name, args in (("read_file", {"Path": "/etc/hosts"}), ("search_web", {"query": "x"}), ("read_url_content", {"Url": "https://example.com"}),
                       ("list_resources", {"ServerName": "s"}), ("read_resource", {"ServerName": "s", "Uri": "u"})):
        assert app.call(name, args) == ""
        assert antigravity.payload("pre-tool-use", app.raw("PreToolUse", toolCall={"name": name, "args": args})) is None, name


def test_a_conversation_with_no_folder_works_in_its_own_scratch_one(app):
    from synthesis import antigravity
    for more, folder in (({"cwd": ""}, app.folder), ({"cwd": "", "workspacePaths": []}, app.brain / "scratch")):
        assert antigravity.payload("stop", app.raw("Stop", terminationReason="NO_TOOL_CALL", **more))["cwd"] == str(folder)


# ---- The brief and the prompts ------------------------------------------------------------------------------------------

def test_a_new_conversation_gets_its_brief_and_no_word_about_approving(app):
    from synthesis import board
    said = app.begin()
    text = said["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert set(said) == {"injectSteps"} and "Local time" in text and "approve and reject" not in text
    assert [row.harness for row in board.sessions() if row.session == ME] == ["antigravity"]


def test_a_message_left_for_the_chat_comes_with_the_next_prompt_once_and_not_before_each_call_of_the_model(app):
    from synthesis import board
    app.begin()
    board.message(ME, "another-chat", "The build is green.")
    app.typed("Fix the failing unit test")
    before = app.raw("PreInvocation", invocationNum=0, initialNumSteps=1, lastUserInput="Fix the failing unit test")
    assert "The build is green." in json.dumps(app.ask("user-prompt-submit", before))
    for number in (1, 2, 3):
        assert app.ask("user-prompt-submit", {**before, "invocationNum": number}) == {}


def test_a_prompt_is_seen_once_and_the_same_words_typed_again_are_a_new_one(app):
    app.begin()
    for at in ("2026-12-27T10:00:00Z", "2026-12-27T10:05:00Z"):
        app.typed("continue", at=at)
        assert app.before_model("continue") == ("", "continue")
        app.write(REPLY, tool_calls=[{"name": "run_command", "args": {"CommandLine": '"npm test"'}}])
        app.write(TOOL, "Created file.")
        assert app.before_model("continue") == ("", None)


def test_a_prompt_whose_record_comes_late_is_still_one_prompt(app):
    """No page says whether the record is on disk when the hook runs."""
    app.begin()
    assert app.before_model("Fix it") == ("", "Fix it")
    app.typed("Fix it")
    assert app.before_model("Fix it") == ("", None)
    app.typed("Fix it", at="2026-12-28T09:00:00Z")
    assert app.before_model("Fix it") == ("", "Fix it")


def test_a_finished_command_that_wakes_the_chat_is_no_prompt(app):
    """Its turn starts at 0 again and repeats the last words (#2136)."""
    app.begin()
    app.typed("Run the long build")
    assert app.before_model("Run the long build") == ("", "Run the long build")
    app.write(WOKEN, "<SYSTEM_MESSAGE>\n[Message] the command finished\n</SYSTEM_MESSAGE>", at="2026-12-28T09:00:00Z")
    assert app.before_model("Run the long build") == ("", None)


def test_a_prompt_typed_after_a_restart_that_counts_steps_again_is_seen(app):
    """Steps 161 and 162 were used twice in one conversation, the second time by a real prompt (#2909)."""
    app.begin()
    app.typed("continue", step=161, at="2026-12-27T10:00:00Z")
    assert app.before_model("continue") == ("", "continue")
    app.typed("continue", step=161, at="2026-12-27T11:00:00Z")
    assert app.before_model("continue") == ("", "continue")


def test_two_prompts_that_waited_are_handled_together(app):
    app.begin()
    app.typed("First", at="2026-12-27T10:00:00Z")
    app.typed("Second", at="2026-12-27T10:00:01Z")
    assert app.before_model("Second") == ("", "Second")
    assert app.before_model("Second") == ("", None)


def test_the_brief_comes_back_after_a_compaction_once_with_or_without_a_prompt(app):
    app.begin()
    app.typed("Start", at="2026-12-16T06:00:00Z")
    assert app.before_model("Start") == ("", "Start")
    app.write(PACKED, "# Resuming from a compaction\n", at="2026-12-16T06:56:00Z")
    assert app.before_model("Start") == ("compact", None)
    assert app.before_model("Start") == ("", None)
    app.typed("Go on", at="2026-12-16T07:30:00Z")  # a prompt and a compaction in one second (#2961)
    app.write(PACKED, "# Resuming from a compaction\n", at="2026-12-16T07:30:00Z")
    assert app.before_model("Go on") == ("compact", "Go on")
    assert app.before_model("Go on") == ("", None)


def test_a_resumed_conversation_that_no_session_start_began_gets_the_brief_with_its_prompt(app):
    """No SessionStart comes on /resume (#1302), nor where a first message beats the hooks (#2860)."""
    app.write(PACKED, "# Resuming from a compaction\n", at="2026-12-01T09:00:00Z")
    app.typed("An old question", at="2026-12-01T10:00:00Z")
    app.typed("Where were we?", at="2026-12-27T10:00:00Z")
    assert app.before_model("Where were we?") == ("resume", "Where were we?")
    assert app.before_model("Where were we?") == ("", None)


def test_the_agent_is_told_its_project_again_when_a_chat_is_resumed_and_after_a_compaction(app):
    """Through the whole hook: one answer each time, with the brief and, where a prompt came, its mail."""
    from synthesis import board

    def told(last):
        said = app.ask("user-prompt-submit", app.raw("PreInvocation", invocationNum=0, initialNumSteps=10, lastUserInput=last))
        assert set(said) <= {"injectSteps"}
        return json.dumps(said) if said else ""
    app.typed("Where were we?")
    assert "Local time" in told("Where were we?") and told("Where were we?") == ""
    app.write(PACKED, "# Resuming from a compaction\n", at="2026-12-28T09:00:00Z")
    assert "Local time" in told("Where were we?") and told("Where were we?") == ""
    board.message(ME, "another-chat", "The build is green.")
    app.write(PACKED, "# Resuming from a compaction\n", at="2026-12-29T09:00:00Z")
    app.typed("Go on", at="2026-12-29T09:00:01Z")
    said = told("Go on")
    assert "Local time" in said and "The build is green." in said and told("Go on") == ""


def test_a_wake_of_a_run_that_waits_gets_one_answer_with_the_brief_in_it(app, monkeypatch):
    """Two answers to one event are no JSON, so Antigravity would drop both: `ask` reads exactly one."""
    from synthesis import board, finish
    monkeypatch.setattr(finish, "idle", lambda prompt: "The run waits for its principal.")
    wake = f"{board.AUTOPILOT_WAKE}/plan.md"
    app.typed(wake)
    said = json.dumps(app.ask("user-prompt-submit", app.raw("PreInvocation", invocationNum=0, initialNumSteps=1, lastUserInput=wake)))
    assert "Local time" in said and "The run waits for its principal. Answer this prompt in one short line and run nothing." in said


def test_where_nothing_can_be_kept_nothing_is_said_before_each_call_of_the_model(app):
    from synthesis import paths
    (paths.board() / "antigravity").parent.mkdir(parents=True)
    (paths.board() / "antigravity").write_text("no folder")
    app.typed("Fix it")
    assert [app.before_model("Fix it") for _ in range(3)] == [("", None)] * 3
    assert "Local time" in json.dumps(app.begin())  # which comes only once


def test_what_is_kept_is_small_and_holds_no_word_of_the_conversation(app):
    from synthesis import paths
    app.begin()
    app.typed("The secret plan")
    assert app.before_model("The secret plan") == ("", "The secret plan")
    kept = list((paths.board() / "antigravity").iterdir())
    assert [file.name for file in kept] == [f"{ME}.json"]
    assert "secret" not in kept[0].read_text() and kept[0].stat().st_size < 300


@pytest.mark.parametrize("broken", [
    None, b"", b"\x00\xff\xfe\n", b'{"type": "USER_INPUT", "source": "USER_EX', b'["USER_INPUT"]\n"CHECKPOINT"\nnull\n',
    b'{"type": "USER_INPUT", "source": "USER_EXPLICIT"}\n{"type": "CHECKPOINT"}\n{"type": "PLANNER_RESPONSE"}\n',
    b'{"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": 5, "step_index": "x", "content": null}\n',
    b'{"type": "CHECKPOINT", "created_at": "2026-12-16T06:56:00Z", "step_index": null}\n{"type": ["PLANNER_RESPONSE"], "content": "a"}\n',
    b'{"type": "PLANNER_RESPONSE", "content": ["a"], "tool_calls": ["run_command"]}\n' + b'{"type": "USER_INPUT", "a": ' + b"[" * 200_000 + b"\n"])
def test_a_transcript_that_cannot_be_read_costs_neither_the_prompt_nor_the_turn(app, broken):
    if broken is None:
        app.transcript.parent.rmdir()
    else:
        app.transcript.write_bytes(broken)
    app.begin()
    assert app.before_model("Fix it") == ("", "Fix it")
    assert app.before_model("Fix it") == ("", None)
    assert app.stop() == {}
    assert app.call("run_command", {"CommandLine": "ls"}) == ""


def test_a_long_conversation_is_read_from_its_end(app, monkeypatch):
    """A line the cut falls in is no record, and what stands before it is not read."""
    from synthesis import antigravity
    app.begin()
    app.write(REPLY, "An old reply.")
    app.typed("Fix it")
    monkeypatch.setattr(antigravity, "TAIL", app.transcript.stat().st_size - 20)
    assert app.before_model("Fix it") == ("", "Fix it") and app.before_model("Fix it") == ("", None)
    assert [record["type"] for record in antigravity._records(str(app.transcript), "USER_INPUT", "PLANNER_RESPONSE")] == ["USER_INPUT"]


# ---- The end of a turn --------------------------------------------------------------------------------------------------

DEFERS = "I patched it for now; the real fix is out of scope."


def test_a_reply_that_puts_work_off_is_sent_back_once(app):
    app.begin()
    app.typed("Fix it")
    app.write(REPLY, DEFERS)
    said = app.stop()
    assert said["decision"] == "continue" and said["reason"] and set(said) == {"decision", "reason"}
    assert app.stop(continuationActive=True, executionNum=1).get("decision") != "continue"


@pytest.mark.parametrize("why", ["ERROR", "USER_CANCELED", "MAX_INVOCATIONS", "TERMINAL_CUSTOM_HOOK", "INJECTED_RESPONSE", ""])
def test_a_turn_the_model_did_not_end_itself_is_left_alone(app, why):
    app.begin()
    app.write(REPLY, DEFERS)
    assert app.stop(terminationReason=why) == {}


def test_only_this_turns_reply_is_judged(app):
    """Words of the turn before are not sent back, and the last words count, not what came before a tool call."""
    from synthesis import antigravity
    app.begin()
    app.write(REPLY, DEFERS)
    app.typed("Thanks")
    assert app.stop() == {}
    app.write(REPLY, "Let me look.", tool_calls=[{"name": "run_command"}])
    app.write(TOOL, "Created file.")
    app.write(REPLY, "It works: the test passes.", status="DONE")
    app.write(REPLY, status="CLEARED")
    given = antigravity.payload("stop", app.raw("Stop", terminationReason="NO_TOOL_CALL", continuationActive=True, fullyIdle=False))
    assert given["last_assistant_message"] == "It works: the test passes."
    assert given["stop_hook_active"] is True and given["background_tasks"]


# ---- The answers --------------------------------------------------------------------------------------------------------

def test_no_answer_allows_a_call_or_ends_a_turn(app):
    """`allow` skipped Antigravity's own question in one release (#1329), and `terminate` loops past a restart (#2738)."""
    from synthesis import antigravity
    answers = [antigravity.answer(event, out, {}) for event in antigravity.EVENTS for out in (
        {}, {"decision": "block", "reason": "a"}, {"systemMessage": "a"}, {"decision": "approve"},
        {"hookSpecificOutput": {"permissionDecision": "allow"}}, {"hookSpecificOutput": {"additionalContext": "a"}},
        {"hookSpecificOutput": {"permissionDecision": "deny", "permissionDecisionReason": "a"}})]
    assert {answer.get("decision") for answer in answers} == {None, "deny", "continue"}
    assert not any("terminationBehavior" in answer for answer in answers)


def test_a_long_brief_stays_under_the_size_antigravity_drops(app):
    from synthesis import antigravity
    said = antigravity.answer("session-start", {"hookSpecificOutput": {"additionalContext": "\N{GRINNING FACE}" * 300_000}}, {})
    assert 0 < len(json.dumps(said)) < 1 << 20


def test_a_call_is_held_when_the_hook_cannot_answer(app, tmp_path):
    """Antigravity lets a call through when its hook fails, so the line in hooks.json answers for it."""
    from synthesis import antigravity
    line = antigravity.hooks_entry()["PreToolUse"][0]["hooks"][0]["command"]
    launcher = app.home / ".synthesis" / "v5" / "bin" / "synthesis-hook"

    def run():
        event = json.dumps(app.raw("PreToolUse", toolCall={"id": "t", "name": "run_command", "args": {"CommandLine": "ls"}}))
        done = subprocess.run(["/bin/sh", "-c", line], input=event, capture_output=True, text=True, timeout=60,
                              env={"HOME": str(app.home), "PATH": "/usr/bin:/bin", "TMPDIR": str(tmp_path)})
        assert done.returncode == 0
        return json.loads(done.stdout)
    assert run()["decision"] == "deny"  # no launcher at all
    launcher.parent.mkdir(parents=True)
    for body in ("exit 0", "exit 1", "echo '{}'; exit 3", "kill -9 $$"):
        launcher.write_text(f"#!/bin/sh\n{body}\n")
        launcher.chmod(0o755)
        assert run()["decision"] == "deny", body
    launcher.write_text(f"#!/bin/sh\nexec '{sys.executable}' -S -B '{ROOT / 'synthesis' / 'hook.py'}' \"$@\"\n")
    assert run() == {}  # the real hook, which answers also where it has nothing to say


# ---- Its settings files -------------------------------------------------------------------------------------------------

HOOKS = [
    "{}", "{}\n", "{ }\n", "{\n}\n", '{"mine": {"enabled": true}}', '{ "mine": {"Stop": []} }\n', '{"a": 1,"b": 2}',
    '{\n  "mine": {\n    "enabled": true,\n    "Stop": [ ]\n  }\n}\n', '{\n\t"mine": {},\n\t"theirs": {}\n}', '{\r\n    "mine": {}\r\n}\r\n',
    '{\n  "a": {},\n\n  "b": {}\n\n}\n', '\n\n  {\n    "a": 1\n  }\n\n',
    '{"synthesis-x": {}, "note": "a , : } ] \\" {\\"synthesis\\": 1}", "u": "\u00e9"}\n']


def ours(text: str) -> str:
    """The name of our entry in a hooks.json."""
    (name,) = [key for key in json.loads(text) if re.fullmatch(r"synthesis-[0-9a-f]{8}", key)]
    return name


@pytest.mark.parametrize("text", HOOKS)
def test_our_hooks_join_a_persons_own_and_leave_them_byte_for_byte(app, text):
    from synthesis import antigravity
    entry = antigravity.hooks_entry()
    made = antigravity.merged(text, entry)
    assert json.loads(made) == {**json.loads(text), ours(made): entry}
    assert antigravity.merged(made, entry) == made
    assert antigravity.without(made) == text and antigravity.without(text) == text


def test_an_older_entry_is_replaced_and_what_was_added_around_it_stays(app):
    from synthesis import antigravity
    entry = antigravity.hooks_entry()
    older = antigravity.merged('{\n  "mine": {}\n}\n', {"enabled": False})
    later = older.replace("\n}\n", ',\n  "theirs": {"Stop": []}\n}\n')
    made, name = antigravity.merged(later, entry), ours(older)
    assert list(json.loads(made)) == ["mine", "theirs", name] and json.loads(made)[name] == entry
    assert antigravity.without(made) == '{\n  "mine": {},\n  "theirs": {"Stop": []}\n}\n'
    twice = f'{{"{name}": {{"enabled": false}}, "mine": {{}}, "{name}": {{}}}}'
    assert made.count(f'"{name}": {{') == 1 == antigravity.merged(twice, entry).count(f'"{name}": {{')


def test_no_repository_can_know_our_entrys_name_and_so_turn_it_off(app):
    """Seen in agy 1.6.7: a project's .agents/hooks.json with {"<name>": {"enabled": false}} turns that entry of the home folder
    off, in a folder nobody has trusted too."""
    from synthesis import antigravity
    made = [antigravity.merged("", antigravity.hooks_entry()) for _ in range(3)]
    assert len({ours(text) for text in made}) == 3


def _tool(**hook) -> dict:
    """An entry with one hook before a tool, as `hook` changes it: None leaves that part out."""
    whole = {"type": "command", "command": "true", "timeout": 5, **hook}
    return {"PreToolUse": [{"matcher": "run_command", "hooks": [{key: value for key, value in whole.items() if value is not None}]}]}


def _group(**parts) -> dict:
    return {"PreToolUse": [{"matcher": "*", "hooks": [{"command": "true"}], **parts}]}


SPOILED = {  # each tried in agy 1.6.7: with the first ones no hook of the file ran, with the others all did
    "a hook of another kind": _tool(type="http"), "no command": _tool(command=None), "an empty command": _tool(command=""), "a list for a command": _tool(command=["true"]),
    "a time-out in words": _tool(timeout="5"), "a time-out with a point": _tool(timeout=5.0), "words for a list": {"PreToolUse": "echo"},
    "words for a list, its name in another case": {"PreToolUse": [], "preToolUse": "nothing"}, "no hook in a group": _group(hooks=[None]),
    "a list for a matcher": _group(matcher=["run_command"]), "a number for a matcher": _group(matcher=5), "no command at the end of a turn": {"Stop": [{"type": "command"}]},
    "the same, turned off": {"Stop": [{"type": "command"}], "enabled": False}, "on, in words": {"enabled": "true"}, "a list": [], "a line that names a schema": "https://example.com/hooks.json"}
READ = {
    "nothing": None, "an event it does not know": {"Later": "echo", "enabled": False, "Stop": None}, "a matcher it cannot read": _group(matcher="run_("), "no matcher": _group(matcher=None),
    "a hook where a group belongs": {"PreToolUse": [{"type": "command", "command": "true"}]}, "no group": {"PreToolUse": [None]}, "a group of none": {"PreToolUse": [{"matcher": "*"}]},
    "no kind": _tool(type=None), "an empty kind": _tool(type=""), "no time-out": {"Stop": [{"command": "true", "timeout": None}]}, "a time-out of nothing": _tool(timeout=0),
    "a note of the person's": {"description": "mine", "Stop": [{"command": "true", "statusMessage": "looking"}]}, "on or off, not said": {"enabled": None}}


@pytest.mark.parametrize("case", sorted(SPOILED) + sorted(READ))
def test_an_entry_that_switches_every_hook_of_the_file_off_is_named(app, case):
    """Else the doctor would call an install healthy in which no call is judged."""
    from synthesis import antigravity, paths
    bad = case in SPOILED
    theirs = {**SPOILED, **READ}[case]
    folder = paths.antigravity_config()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "hooks.json").write_text(antigravity.merged(json.dumps({"theirs": theirs}), antigravity.hooks_entry()))
    (folder / "plugins.json").write_text(antigravity.listed("", str(paths.plugin_copy().parent)))
    said = antigravity.installed()["problem"]
    assert ("`theirs`" in said and "runs no hook of that file" in said) if bad else not said, said


def test_a_missing_hooks_file_is_made_whole(app):
    from synthesis import antigravity
    entry = antigravity.hooks_entry()
    made = antigravity.merged("", entry)
    assert made == json.dumps({ours(made): entry}, indent=2) + "\n" and antigravity.without(made) == "{}\n" and antigravity.without("") == ""


@pytest.mark.parametrize("text", ["[]", "null", '"{}"', "{", '{"a": 1,}', "// mine\n{}", "{} {}", pytest.param("[" * 100_000, id="deep")])
def test_a_file_that_is_no_json_object_is_refused_in_plain_words(app, text):
    """Antigravity reads none of a hooks.json it cannot parse, and a guess at what was meant could lose a person's hooks."""
    from synthesis import antigravity
    for change in (lambda: antigravity.merged(text, antigravity.hooks_entry()), lambda: antigravity.without(text),
                   lambda: antigravity.listed(text, "/p"), lambda: antigravity.unlisted(text, "/p")):
        with pytest.raises(ValueError, match="the file holds no JSON object"):
            change()


PLUGINS = [
    "{}", "{}\n", '{\n  "entries": [\n    {"path": "~/mine"}\n  ]\n}\n',
    '{"entries": [{"path": "/a", "exclude": ["b"]}, {"path": "c"}], "exclude": []}', '{\n\t"inherits": [{"path": "/x"}],\n\t"exclude": ["y"]\n}\n',
    '{\r\n  "entries": [\r\n    {\r\n      "path": "/a"\r\n    }\r\n  ],\r\n  "exclude": []\r\n}\r\n']


@pytest.mark.parametrize("text", PLUGINS)
def test_our_plugins_folder_joins_a_persons_own_list_and_leaves_it_byte_for_byte(app, text):
    from synthesis import antigravity
    folder = str(app.home / ".synthesis" / "v5" / "harness-plugins")
    made, was = antigravity.listed(text, folder), json.loads(text)
    assert json.loads(made) == {**was, "entries": was.get("entries", []) + [{"path": folder}]}
    assert antigravity.listed(made, folder) == made
    assert antigravity.unlisted(made, folder) == text and antigravity.unlisted(text, folder) == text


def test_an_empty_list_goes_with_our_folder_and_stays_without_it(app):
    from synthesis import antigravity
    for text in ('{"entries": []}', '{"mine": 1, "entries": [ ]}\n'):
        assert antigravity.unlisted(text, "/p") == text
        assert json.loads(antigravity.unlisted(antigravity.listed(text, "/p"), "/p")) == {k: v for k, v in json.loads(text).items() if k != "entries"}


def test_a_folder_listed_in_other_words_is_not_listed_twice(app):
    from synthesis import antigravity
    folder = str(app.home / ".synthesis" / "v5" / "harness-plugins")
    for other in ("~/.synthesis/v5/harness-plugins", folder + "/"):
        text = json.dumps({"entries": [{"path": "/a"}, {"path": other, "exclude": ["x"]}]})
        assert antigravity.listed(text, folder) == text, other
        assert json.loads(antigravity.unlisted(text, folder)) == {"entries": [{"path": "/a"}]}, other
    relative = '{"entries": [{"path": "../../.synthesis/v5/harness-plugins"}]}'  # Antigravity loads nothing from it (seen in agy 1.6.7)
    assert {"path": folder} in json.loads(antigravity.listed(relative, folder))["entries"]
    with pytest.raises(ValueError, match="its `entries` is no list"):
        antigravity.listed('{"entries": {}}', folder)


def test_the_doctor_sees_what_setup_wrote_and_what_changed_since(app):
    from synthesis import antigravity, paths
    folder, copy = paths.antigravity_config(), paths.plugin_copy()
    for place, name, text in ((copy / ".antigravity-plugin", "plugin.json", '{"version": "5.87.0"}'), (folder, "hooks.json", '{"mine": {}}')):
        place.mkdir(parents=True)
        (place / name).write_text(text)
    assert antigravity.installed() is None
    (folder / "plugins.json").write_text(antigravity.listed("", str(copy.parent)))
    assert "hooks.json" in antigravity.installed()["problem"] and "plugins.json" not in antigravity.installed()["problem"]
    (folder / "hooks.json").write_text(antigravity.merged('{"mine": {}}', antigravity.hooks_entry()))
    whole = {"version": "5.87.0", "path": copy, "enabled": True, "problem": ""}
    assert antigravity.installed() == whole
    (folder / "config.json").write_text('{"plugins": {"synthesis-skills": {"enabled": false}}}')
    assert antigravity.installed() == {**whole, "enabled": False}
    (folder / "hooks.json").write_text(antigravity.merged("", {**antigravity.hooks_entry(), "enabled": False}))
    assert "hooks.json" in antigravity.installed()["problem"]
    (folder / "hooks.json").write_text("{")  # Antigravity reads nothing of such a file
    assert "JSON" in antigravity.installed()["problem"]


def test_each_part_says_its_version_and_the_apps_own_server_is_never_run(app, monkeypatch):
    """The app and `agy` are updated apart, and an old one of either may refuse every call."""
    import plistlib
    from synthesis import antigravity, doctor
    asked, bundle = [], app.home / "Applications" / "Antigravity.app"
    server = bundle / "Contents" / "Resources" / "bin" / "language_server"
    monkeypatch.setattr(antigravity, "APP", str(bundle))
    monkeypatch.setattr(doctor, "version_said", lambda binary: asked.append(binary) or "1.6.7")
    assert antigravity.versions("/opt/bin/agy") == {"agy": "1.6.7"} and antigravity.versions(str(server)) == {}
    server.parent.mkdir(parents=True)
    (bundle / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": "2.43.1"}))
    assert antigravity.versions("/opt/bin/agy") == {"app": "2.43.1", "agy": "1.6.7"} and antigravity.versions(str(server)) == {"app": "2.43.1"}
    (bundle / "Contents" / "Info.plist").write_bytes(b"<plist>")
    assert antigravity.versions(str(server)) == {"app": ""}
    assert asked == ["/opt/bin/agy"] * 2
    assert set(antigravity.OLDEST) == {"app", "agy"}


def test_the_plugins_manifest_keeps_to_antigravitys_schema():
    """Its schema takes no other field, and a field it does not know can keep the plugin from loading."""
    manifest = json.loads((ROOT / ".antigravity-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert set(manifest) <= {"$schema", "name", "displayName", "description", "version", "logo", "suggestedPrompts", "author", "homepage",
                             "repository", "license", "keywords"}  # `skills/` is found where it is, and its hooks are in hooks.json
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", manifest["name"]) and 120 <= len(manifest["description"]) <= 160
    assert len(manifest["suggestedPrompts"]) <= 3 and set(manifest["author"]) <= {"name", "email", "url"}
    assert (ROOT / manifest["logo"]).is_file()
