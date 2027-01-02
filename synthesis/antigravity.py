"""Google Antigravity, the desktop app and its `agy` command, as the hook reads it. One entry in ~/.gemini/config/hooks.json
(`hooks_entry`) hands the stable hook launcher each of the four events with `--from antigravity`. `payload` turns one into
what Claude Code sends, so that one guard judges one set of names, and `answer` turns the hook's answer into Antigravity's.
Read on January 1, 2027 in Google's documentation, changelog and issues (app 2.43.1, command 1.6.7), and, for the tools no page
describes, in what the app's own file says of them to its model. No part of it had run under either when it was written.

The events:
- SessionStart, once for a new conversation, is session-start. None comes after a resume, a /clear or a compaction.
- PreInvocation, before every call of the model, is user-prompt-submit where a new prompt came. It also says when the brief is
  due again (`antigravity.brief`): after a compaction, and in a conversation that no SessionStart began. Antigravity marks
  none of these, so `_news` finds them in the transcript.
- PreToolUse is pre-tool-use, for a sub-agent's call too, but for one that `alone` finds. Stop is stop, where the model ended its own turn.
- A sub-agent's other events, and a Stop for another reason (an error, a limit, /compact), ask nothing of us.

How each tool reaches the guard (`call`):
- `read_file`, `search_web`, `read_url_content`, `list_resources` and `read_resource` do not: no harness's hook is asked about
  what only reads.
- `run_command` as Bash. Its `BypassSandbox` is left out: a command that needs the network runs so, by Antigravity's own
  question to the person, and a hold on it would stop every one, since no code counts there.
- `manage_task`, where it types into a running command, as Codex's write_stdin, with the command and what was typed into it
  before (`antigravity.typed`), which the guard finds in Codex's own record (`_typed`).
- `write_file` and `edit_file` as Write and Edit of an absolute path, with every other string in the call as what they write.
  One that names several files is a patch of them all; one that names none is an unknown tool.
- `call_mcp_tool`, and `mcp_<server>_<tool>` for a tool loaded at the start, as mcp__<server>__<tool> with its own input.
- `run_workflow` as the Python it runs: the text in the call, or the file it names. What a script does through `call_tool` comes
  to the hook as a call of its own, by the app's instructions for one.
- `send_message`, `post_message` and `schedule` as the desktop app's message to a chat of its own. They leave words for this
  app's conversations, where the same guard judges each call, so what is refused is an approval code among them.
- `ask_question` as AskUserQuestion, whose choices may not answer for the person.
- A browser's step (`webview_browser`, a tool with `browser` in its name, a DevTools or Playwright server's) as a batch of Claude
  in Chrome's: the page, then each press, key, text and address in the call. No hook is told the page, so it is the last one the
  agent opened by its address (`_page`), as for any driven browser whose results do not show theirs. Where it opened none, a
  press waits, and `answer` says to open the page first.
- `desktop`, which works other apps on the person's screen, as the Claude app's computer use, whose messaging apps the guard knows.
- What starts or steers a sub-agent, and every name this file does not know, as mcp__antigravity__<name>: a connector's tool
  that may act, judged by its name and the paths in it. One that carries a command line is judged as Bash.
- A call that names no tool, command, server, program or app is held, since nothing could judge it (`antigravity.held`).

The transcript's format is undocumented, so a record counts only where it reads as expected. What does not (no file, half a
line, no time, another shape) is passed over: a prompt is then known by `lastUserInput` alone, a compaction is not seen, and
the turn-end check has no reply to read.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex

from synthesis import jsonc
from synthesis.patterns import LazyPattern

NAME = "antigravity"
OLDEST = {"app": "2.41.1", "agy": "1.6.1"}  # what it is for, and later: some releases before took a hook's `{}` as a refusal
EVENTS = {"session-start": "SessionStart", "user-prompt-submit": "UserPromptSubmit", "pre-tool-use": "PreToolUse", "stop": "Stop"}
READERS = frozenset(("read_file", "search_web", "read_url_content", "list_resources", "read_resource"))
MESSAGES = frozenset(("send_message", "post_message", "schedule"))
OWN_CHAT = "mcp__ccd_session_mgmt__send_message"  # guards.APP_MESSAGE, by its name, so that only a call loads the guard
COMMANDS = ("CommandLine", "Command", "command", "cmd")  # where a call keeps its command line: the first is documented
TRUSTED = LazyPattern(r"(?i)ccd_|codex_app|claude-in-chrome|claude_browser")  # servers the guard knows by name as another app's own
HELD = "Antigravity's call names no {}, so the synthesis guard cannot judge it, and it is held."
LOOKS = frozenset("bind_app focus_app ax_snapshot window_screenshot screenshot scroll ax_scroll hover move wait open_file".split())  # of `desktop`
WRITES = {"type": "type", "ax_type": "type", "ax_set_value": "type", "key": "key", "ax_key": "key"}  # its others may press something
PRESSES = LazyPattern(  # in its script; what it types may hold a line break, which presses Return, unless it is one plain string
    r"(?i)\.\s*(?:press|select|key|\w*click|drag|menu|paste)\s*\(|\bconfirm\s*[:}]"
    r"|\.\s*type\s*\(\s*(?!(['\"`])(?:(?!\1|\$\{)[^\\\n]|\\[^nr])*\1\s*[,)])")
BINDS = LazyPattern(r"(?:bindApp|focusApp)\s*\(\s*['\"`]([^'\"`]+)")  # an app its script names
BROWSERS = LazyPattern(  # an app that shows pages
    r"(?i)browser|chrom(?:e|ium)|safari|firefox|vivaldi|\b(?:edge|edgemac|opera|brave|arc|orion|zen|dia)\b")
ACTS = LazyPattern(r"(?i)\.\s*(?:(?:dbl)?click|tap|press\w*|type|fill\w*|insertText|selectOption|(?:un)?check|set(?:Input)?Files|dragTo|down|up"
                   r"|callTool)\s*\(")  # what a script of `webview_browser` may do to its page
GOTO = LazyPattern(r"\.goto\s*\(\s*['\"`]([^'\"`$]+)['\"`]")  # a page it opens by its address
TASK = LazyPattern(r"background task with task id: (\S+)")  # in the result of a command that runs on, as the app's own script reads it
STRAYS = LazyPattern(r"(?i)\.\s*(?:goBack|goForward|newPage|pages|close|bringToFront|goto)\s*\(")  # one it does not name, once GOTO's are out
VERBS = {**dict.fromkeys(("back", "forward", "activate_tab", "close_tab", "select_page", "close_page"), "go_back"),
         "reload": "snapshot"}  # a step to a page the call does not name, and one that stays, by the words the guard knows
UNSEEN = "a page the record does not show"  # guards.UNKNOWN_PAGE
OPEN_IT = ("The synthesis guard cannot tell which page this browser shows, and on a messaging site this step could send, so it is held. "
           "Open the page by its address with the browser's own tool, then make this call again: it is judged by that page.")
NO_APP = ("The synthesis guard cannot tell which app this works, and in a messaging app it could send, so it is held. Bind the app by its name "
          "first, or name it in `apps`, then make this call again.")
TERMINAL = "This works a terminal's window, where the synthesis guard cannot read the command, so it is held: give the command to run_command."
UNREAD = ("The synthesis guard cannot judge a workflow whose program it cannot read, so it is held: give run_workflow the whole script in `Script`, "
          "or its file's full path in `ScriptPath`, and not both.")
ALONE = ("This starts a helper that runs without the synthesis guard, so it is held: {} sets `inheritCustomizations`, which leaves out the person's "
         "hooks. Use another helper, or ask the person whether that line can go.")
BEGUN = {"typed": "", "packed": "", "said": "", "ahead": False}  # a conversation that SessionStart began, before its first prompt
TAIL = 4_000_000  # bytes read from a transcript's end
LONGEST = 48_000  # bytes: Antigravity cuts a text for the model at 49,152, its own words around it among them (seen in agy 1.6.7)


def payload(event: str, raw: dict) -> dict | None:
    """The event as Claude Code would send it, with Antigravity's own facts under `antigravity`, or None where it asks nothing of
    us. There, `held` is why a call is held whatever the guard says, `typed` the command that a call types into, and `brief` why
    the brief is due ('resume' or 'compact'). A `prompt` is there only where a new one came."""
    own = str(raw.get("conversationId") or "")
    root, facts = str(raw.get("rootConversationId") or own), {**raw, "held": "", "brief": ""}
    given = {"session_id": root, "transcript_path": _path(raw.get("transcriptPath")), "cwd": _folder(raw),
             "hook_event_name": EVENTS.get(event, event), NAME: facts}
    if event == "pre-tool-use":
        asked = raw.get("toolCall") if isinstance(raw.get("toolCall"), dict) else {}
        name, args = str(asked.get("name") or ""), asked.get("args")
        if name in READERS:
            return None
        args = args if isinstance(args, dict) else {"arguments": args} if args else {}
        tool, tool_input, facts["held"] = call(name, args, raw)
        facts.update({"typed": _typed(tool_input["session_id"], raw)} if tool == "write_stdin" else {})
        return {**given, "tool_name": tool, "tool_input": tool_input, "tool_use_id": str(asked.get("id") or ""),
                **({"agent_id": own} if own != root else {})}
    if event not in EVENTS or not root or own != root:
        return None
    if event == "session-start":
        _keep(root, _seen(root) or BEGUN)
        return given
    if event == "stop":
        return None if raw.get("terminationReason") != "NO_TOOL_CALL" else {
            **given, "stop_hook_active": raw.get("continuationActive") is True, "last_assistant_message": _reply(given["transcript_path"]),
            **({"background_tasks": [{"status": "running"}]} if raw.get("fullyIdle") is False else {})}
    facts["brief"], prompt = _news(root, given["transcript_path"], str(raw.get("lastUserInput") or ""))
    return None if prompt is None and not facts["brief"] else {**given, **({} if prompt is None else {"prompt": prompt})}


def answer(event: str, out: dict, raw: dict) -> dict:
    """The hook's answer in Antigravity's words: a refusal, text for the model, or the reply sent back; `{}` is no opinion.
    Never `allow`, which one release took as leave to skip its own question (#1329), nor `terminate`, which can loop without
    end (#2738). A note for the person (`systemMessage`) has no place in Antigravity's answers."""
    said = out.get("hookSpecificOutput") or {}
    if event == "pre-tool-use":
        why = str(said.get("permissionDecisionReason") or "")
        return {"decision": "deny", "reason": OPEN_IT if UNSEEN in why else why} if said.get("permissionDecision") == "deny" else {}
    if event == "stop":
        return {"decision": "continue", "reason": str(out.get("reason") or "")} if out.get("decision") == "block" else {}
    text = str(said.get("additionalContext") or out.get("reason") or "").encode("utf-8", "replace")[:LONGEST].decode("utf-8", "ignore")
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]} if text else {}


# ---- A tool call, by the names and the fields the guard reads -----------------------------------------------------------

def call(name: str, args: dict, raw: dict) -> tuple:
    """(the name, the input, why it is held: '' where the guard decides) of one of Antigravity's calls, as the guard judges it."""
    own, line = f"mcp__{NAME}__{name}", next((args[k] for k in COMMANDS if isinstance(args.get(k), str) and args[k].strip()), "")
    if not name:
        return "", args, HELD.format("tool")
    there = {"workdir": _path(args["Cwd"])} if isinstance(args.get("Cwd"), str) and args["Cwd"] else {}
    if name == "run_command":
        return ("Bash", {"command": line, **there}, "") if line else (own, args, HELD.format("command line"))
    if name == "manage_task" and args.get("Input"):
        return "write_stdin", {"session_id": str(args.get("TaskId") or ""), "chars": str(args["Input"])}, ""
    if name in ("write_file", "edit_file"):
        return _written(name, args, _folder(raw))
    served = _served(name, args, raw)
    if served:
        if not all(isinstance(part, str) and part for part in served[:2]):
            return own, args, HELD.format("server and tool")
        return _browser(name, args, raw) or (_mcp(*served[:2]), served[2], "")
    if name in MESSAGES:
        return OWN_CHAT, args, ""
    if name == "ask_question":
        asked = args.get("questions") if isinstance(args.get("questions"), list) else [args.get("questions")]
        return "AskUserQuestion", {"questions": [q if isinstance(q, dict) else {"question": str(q)} for q in asked if q]}, ""
    if name == "run_workflow":
        program = _program(args.get("Script"), args.get("ScriptPath"), _folder(raw))
        helper = alone(program + _head(os.path.join(_folder(raw), _path(args.get("ScriptPath")))), _places(raw))
        return (own, args, ALONE.format(helper)) if helper else ("Bash", {"command": program, **there}, "") if program else (own, args, UNREAD)
    helper = alone(json.dumps(args["TypeName"]), _places(raw)) if args.get("TypeName") else ""
    if helper:
        return own, args, ALONE.format(helper)
    if name == "desktop":
        return _desktop(args, raw)
    if "browser" in name:  # or what starts the browser's own sub-agent
        return _browser(name, args, raw) or (own if _driver(name, args, raw) else f"mcp__{NAME}__invoke_subagent", args, "")
    if name == "generate_image":  # the pictures it is given are read, where the guard takes a field named for a path as one to write
        return own, {"Images" if key == "ImagePaths" else key: value for key, value in args.items()}, ""
    return ("Bash", {"command": line}, "") if line else (own, args, "")


def _texts(value, key: str = ""):
    """(its field, the text) of every string in a call, however deep it stands."""
    if isinstance(value, str):
        yield key, value
    for name, part in value.items() if isinstance(value, dict) else ((key, part) for part in value) if isinstance(value, list) else ():
        yield from _texts(part, str(name))


def _written(name: str, args: dict, folder: str) -> tuple:
    """A file tool's call by the guard's names. One call may hold several edits, in fields no page names, so each string is read
    wherever it stands: a field named for a path or a file is where it writes, `Target` what it replaces, all else what it writes."""
    found = [(key, key.lower().endswith(("path", "file")), text) for key, text in _texts(args)]
    files = list(dict.fromkeys(os.path.join(folder, os.path.expanduser(text)) for _, is_file, text in found if is_file and text))
    words = "\n".join(text for key, is_file, text in found if not is_file and key != "Target")
    if len(files) > 1:
        return "apply_patch", {"input": "\n".join([f"*** Update File: {file}" for file in files] + ["+" + line for line in words.splitlines()])}, ""
    if not files:
        return f"mcp__{NAME}__{name}", args, ""
    if name == "write_file":
        return "Write", {"file_path": files[0], "content": words}, ""
    return "Edit", {"file_path": files[0], "old_string": "\n".join(text for key, _, text in found if key == "Target"), "new_string": words}, ""


def _mcp(server: str, tool: str) -> str:
    """An MCP tool as every harness names it. The guard cuts a name at its last `__`, so none stays in the tool's own part, and
    it lets some servers' tools go by their name, as another app's own: here such a name is only what a person called a server."""
    return f"mcp__{NAME + '_' if TRUSTED.match(server) else ''}{server}__{re.sub('_{2,}', '_', tool)}"


def _parted(name: str, raw: dict) -> tuple:
    """(server, tool) of `mcp_<server>_<tool>`, each of which may hold a `_`: the pair that Antigravity keeps the tool's
    description under (`<app data>/mcp/<server>/<tool>.json`), else the first that sends, so that no server's name hides a
    send, else the first."""
    from synthesis import sends
    pairs = [(name[4:at], name[at + 1:]) for at in range(5, len(name) - 1) if name[at] == "_"]
    folder = os.path.join(os.path.dirname(os.path.dirname(_path(raw.get("artifactDirectoryPath")))), "mcp")
    kept = [pair for pair in pairs if os.path.isfile(os.path.join(folder, pair[0], f"{pair[1]}.json"))]
    return (kept or [pair for pair in pairs if sends.says(_mcp(*pair), {})] or pairs or [(NAME, name[4:])])[0]


def _served(name: str, args: dict, raw: dict):
    """(server, tool, its input) of a call to an MCP server's tool, or None for a tool of the app's own."""
    if name.startswith("mcp_"):
        return (*_parted(name, raw), args)
    if name != "call_mcp_tool":
        return None
    given = args.get("Arguments")
    try:
        given = json.loads(given) if isinstance(given, str) else given
    except (ValueError, RecursionError):
        pass  # judged as the words it is
    return args.get("ServerName"), args.get("ToolName"), given if isinstance(given, dict) else {"arguments": given} if given else {}


def _program(script, path, folder: str) -> str:
    """The shell line that runs a workflow, given as its text or as its file, never both; '' where neither can be read."""
    script, path, end = (value if isinstance(value, str) and value.strip() else "" for value in (script, path, "WORKFLOW"))
    file = os.path.join(folder, os.path.expanduser(path))
    if bool(script) == bool(path) or path and not os.path.isfile(file):
        return ""
    while end in script:
        end += "_"
    return f"python3 - <<'{end}'\n{script}\n{end}" if script else shlex.join(["python3", file])


# ---- A step on the person's screen: in a browser, or in another app -----------------------------------------------------

def _driver(name: str, args: dict, raw: dict):
    """(the tool, its fields) of a call that works a browser, the app's own or a server's, else None. What starts the browser's
    own sub-agent works none itself: that one's calls come here too."""
    from synthesis import guards
    server, tool, given = _served(name, args, raw) or ("", name, args)
    works = guards.driven_tool(_mcp(str(server), str(tool))) if server else "browser" in name and "agent" not in name
    return (str(tool), given) if works else None


def _moves(tool: str, args: dict) -> list:
    """(what, with what) for each thing a browser's tool does there, in order: 'go' to an address ('' where the call names none),
    'type', 'key', 'upload', 'read' for a page's script that only reads, or 'press' for all else, with the script that does it.
    What only looks is none. `webview_browser` says it in `action`, with more in a batch's `steps`, or writes it as a `script`,
    which reaches the page only through the app's own calls; an older tool and a server's say it in their name."""
    from synthesis import guards
    own, given, moves = tool == "webview_browser", {key.lower(): value for key, value in args.items()}, []
    if own and isinstance(given.get("script"), str):
        first, *rest = GOTO.split(given["script"])  # so a press is judged on the page that the script had opened by then
        for page, part in zip(["", *rest[::2]], [first, *rest[1::2]]):
            moves += [("go", page)] * bool(page) + [("go", "")] * bool(STRAYS.search(part))
            moves += [("press", guards.SERVER_CODE + part)] * bool(ACTS.search(part))
        return moves + [("upload", text) for _, text in _texts(given.get("upload_files"))]
    for step in given["steps"] if own and isinstance(given.get("steps"), list) else [given]:
        step = {key.lower(): value for key, value in step.items()} if isinstance(step, dict) else {}
        verb = str(step.get("action") or "").replace("-", "_") if own else re.sub(r"(?:^|(?<=_))browser_", "", tool)
        kind, fields = guards.driven_tool(f"mcp__{NAME}__browser_{VERBS.get(verb, verb)}"), list(_texts(step))
        words = " ".join(text for key, text in fields if key in ("text", "value", "key", "keys"))
        code = " ".join(text for key, text in fields if key in ("function", "code", "expression", "script", "javascript"))
        url = str(step.get("url") or "")
        if kind == "navigate":
            moves.append(("go", url) if guards._script_address(url) is None else ("press", url))  # a javascript: address runs where it is
        elif kind in ("type", "form", "key"):
            moves.append(("key" if kind == "key" else "type", words))
        elif kind == "upload":
            moves += [("upload", text) for key, text in fields if re.search(r"(?i)path|file", key)]
        elif kind != "read":
            moves.append(("press" if not code or guards._script_acts(code) or guards._unread_script(code) else "read", code))
    return moves


def _browser(name: str, args: dict, raw: dict):
    """What a call does in a browser, as a batch of Claude in Chrome's, or None where it works none or only looks there. The batch
    opens only a page on which the call acts, since the guard judges each act in it by all of its pages."""
    from synthesis import guards
    driver = _driver(name, args, raw)
    moves = _moves(*driver) if driver else []
    page, shown, said, steps = moves and _page(driver[1].get("tab_id"), raw) or UNSEEN, "", _said(args), []
    for what, text in moves:
        if what == "go":
            page = text or UNSEEN
            continue
        if page != shown:
            steps, shown = steps + [_go(page)], page
        if what == "read" and page != UNSEEN:
            steps.append({"action": "javascript_exec", "text": text})
            continue
        if what == "press" and guards.SCRIPT_SENDS.search(text) and not guards.SCRIPT_ROUTINE.search(text) and not guards._local(page):
            said = said + [{**PRESS, "action_summary": "Sends by a page script"}]
        steps += [*said, PRESS if what in ("press", "read") else {"action": what, "text": text}]
        said = []
    return _batch(steps or [_go(page)]) if moves else None


PRESS = {"action": "left_click"}  # with nothing said of it, the guard takes it for a send wherever a message may go out


def _said(args: dict) -> list:
    """A press for each thing a call says it does, since that may be to send, in an app or on a page the guard does not know."""
    return [{**PRESS, "action_summary": args[key]} for key in ("intention", "toolAction") if isinstance(args.get(key), str)]


def _go(page: str) -> dict:
    return {"url": page}


def _batch(steps: list) -> tuple:
    return f"mcp__{NAME}_browser__browser_batch", {"actions": [
        {"name": "navigate" if "url" in s else "javascript_tool" if s["action"] == "javascript_exec" else "computer", "input": s} for s in steps]}, ""


def _page(tab, raw: dict) -> str:
    """The page this browser shows: the last address the agent opened in this tab (its own, where a call names none), or '' where it
    opened none, or went back or to another tab since. Where a press led on from there is not seen."""
    for name, args in _calls(raw):
        driver = _driver(name, args, raw)
        for what, url in reversed(_moves(*driver)) if driver else ():
            if what == "go" and (not url or driver[1].get("tab_id") == tab):
                return url
    return ""


def _apps(args: dict) -> list:
    """The apps a call of `desktop` names, in its fields or in its script."""
    return [text for key, text in _texts(args) if key in ("app", "apps")] + BINDS.findall(str(args.get("script") or ""))


def _bound(args: dict) -> list:
    """The app that an earlier call of `desktop` left in use: the last it named, or any that its script did, since a script may choose."""
    return _apps(args) if "script" in args else _apps(args)[-1:]


def _desktop(args: dict, raw: dict) -> tuple:
    """What `desktop` does in the apps it acts on. A script lists them all; a single action goes to the one bound before it, here or
    in an earlier call. Of several, a messaging app counts first, then a browser, since there a press may send."""
    from synthesis import guards
    own, script, apps, moves = f"mcp__{NAME}__desktop", args.get("script"), [], []
    if isinstance(script, str):
        apps = _apps(args)
        moves = [PRESS] if PRESSES.search(script) else [{"action": "type"}] * bool(re.search(r"\.\s*(?:type|setValue)\s*\(", script))
    else:
        bound = []
        for step in args["actions"] if isinstance(args.get("actions"), list) else [args]:
            step = step if isinstance(step, dict) else {}
            verb, bound = str(step.get("action") or ""), _apps(step) or bound
            if verb not in LOOKS:
                bound = bound or next(filter(None, (_bound(made) for name, made in _calls(raw) if name == "desktop")), [])
                words = str(step.get("text") or step.get("keys") or "") + "\n" * (step.get("confirm") is True)
                apps, moves = apps + bound, moves + [{"action": WRITES[verb], "text": words} if verb in WRITES else PRESS]
    if not moves:
        return own, args, ""
    if not apps or any(name in app.lower() for app in apps for name in guards.TERMINALS):
        return own, args, TERMINAL if apps else NO_APP
    app = min(apps, key=lambda app: 0 if guards._bundle(app, guards.MESSAGING_APPS) else 1 if BROWSERS.search(app) else 2)
    if BROWSERS.search(app):
        return _batch([_go(UNSEEN), *_said(args), *moves])
    return "mcp__computer-use__app_batch", {"app": app, "actions": [*_said(args), *moves]}, ""


def _path(value) -> str:
    return os.path.expanduser(value) if isinstance(value, str) else ""


def _places(raw: dict) -> list:
    """The folders a conversation has open, the agent's own first."""
    opened = raw.get("workspacePaths") if isinstance(raw.get("workspacePaths"), list) else []
    return [place for place in map(_path, (raw.get("cwd"), *opened)) if place]


def _folder(raw: dict) -> str:
    """The folder a call runs in: the agent's own, else the conversation's first, else the `scratch` folder that Antigravity makes
    for a conversation that has none."""
    own = _path(raw.get("artifactDirectoryPath"))
    return next(iter(_places(raw)), own and os.path.join(own, "scratch"))


def _head(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            return file.read(200_000)
    except OSError:
        return ""


def alone(said: str, places: list) -> str:
    """The file of a helper that these words name in quotes and that runs without our hook, or '': an agent file that sets
    `inheritCustomizations` to anything but true. It looks where Antigravity does: in the settings of the person and of each project,
    in their plugins, and in the folders that their manifests name."""
    from glob import escape, glob
    from pathlib import Path
    from synthesis import paths
    roots = [str(paths.antigravity_config()), *(os.path.join(up, own) for place in places for up in (place, *Path(place).parents)
                                                for own in (".agents", ".agent", "_agents"))]
    roots += [os.path.join(base, _path(text)) for root in roots for base in (root, os.path.dirname(root)) for name in ("agents.json", "plugins.json")
              for key, text in _texts(paths.read_json(Path(root, name))) if key == "path"]
    for file in (file for root in dict.fromkeys(roots) for inside in ("", "agents", "*/agents", "plugins/*/agents") for ends in ("*.md", "*/agent.md")
                 for file in glob(os.path.join(escape(root), inside, ends))):
        front = re.match(r"\ufeff?---.*?\n---", _head(file), re.S)
        if front and re.search(r"(?i)\binheritCustomizations[\"']?\s*:(?!\s*[\"']?true\b)", front[0]):
            names = [Path(file).parent.name if file.endswith("/agent.md") else Path(file).stem, *re.findall(r"(?m)^\s*name\s*:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", front[0])]
            if re.search(rf"[\"'](?:[\w.-]+:)?(?:{'|'.join(map(re.escape, names))})[\"']", said):
                return file
    return ""


# ---- What Antigravity does not hand over, from its transcript -----------------------------------------------------------

def _records(path: str, *kinds: str):
    """A transcript's records of these kinds, newest first, from its last 4 MB. Nothing in it raises: a file that is missing or
    can't be read gives none, and a line that is no whole record is passed over."""
    try:
        with open(path, "rb") as file:
            size = file.seek(0, os.SEEK_END)
            file.seek(max(0, size - TAIL))
            lines = file.read().split(b"\n")[size > TAIL:]  # the first of a cut file is the end of a line
    except (OSError, ValueError):
        return
    wanted = [f'"{kind}"'.encode() for kind in kinds]
    for line in reversed(lines):
        if any(kind in line for kind in wanted):
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict) and record.get("type") in kinds:
                yield record


def _when(record: dict) -> str:
    """A record's place in time, to compare as text: its second, then its step. A step number alone is not enough, since they
    begin again after a restart (#2909); '' for a record with neither."""
    at, step = record.get("created_at"), record.get("step_index")
    return f"{at.rstrip('Z')} {step:09d}" if isinstance(at, str) and at and isinstance(step, int) else ""


def _own(raw: dict) -> str:
    """The transcript of the conversation that acts: a sub-agent has one of its own, under its own id. '' where the path names none."""
    own = str(raw.get("conversationId") or "")
    path = _path(raw.get("transcriptPath")).replace(str(raw.get("rootConversationId") or own), own)
    return path if own and own in path else ""


def _made(record: dict) -> list:
    """(the tool, its fields) of each call in one answer of the model, which writes each field as JSON of its own."""
    def read(value):
        try:
            return json.loads(value) if isinstance(value, str) else value
        except (ValueError, RecursionError):
            return value
    return [(str(one.get("name") or ""), {key: read(value) for key, value in one["args"].items()}) if isinstance(one, dict) and isinstance(
        one.get("args"), dict) else ("", {}) for one in (record["tool_calls"] if isinstance(record.get("tool_calls"), list) else [])]


def _calls(raw: dict):
    """(the tool, its fields) of each call this conversation made before this one, newest first."""
    asked = raw.get("toolCall") if isinstance(raw.get("toolCall"), dict) else {}
    this, newest = (str(asked.get("name") or ""), asked.get("args")), True
    for record in _records(_own(raw), "PLANNER_RESPONSE"):
        made = _made(record)
        yield from reversed(made[:made.index(this)] if newest and this in made else made)  # this one may be there already, and those after it
        newest = newest and not made


def _typed(task: str, raw: dict) -> tuple:
    """(the running command this task is, {"cmd", "workdir"}, or None; what was typed into it since, oldest first), as
    guards._typed_session gives them for Codex. A command that runs on has a result that names its task, and a result stands as
    many steps after the model's answer as its call has in it. An id may come with its conversation before it or without."""
    def mine(other) -> bool:
        return bool(task) and isinstance(other, str) and (f"/{other}".endswith(f"/{task}") or f"/{task}".endswith(f"/{other}"))
    typed, at = [], 0
    for record in _records(_own(raw), "PLANNER_RESPONSE", "GENERIC", "RUN_COMMAND"):
        step, found = record.get("step_index"), TASK.search(str(record.get("content") or ""))
        if not isinstance(step, int):
            continue
        if record["type"] != "PLANNER_RESPONSE":
            at = at or (step if found and record.get("status") == "RUNNING" and mine(found[1]) else 0)
            continue
        made = _made(record)
        typed[:0] = [str(args["Input"]) for name, args in made if name == "manage_task" and args.get("Input") and mine(args.get("TaskId"))]
        name, args = made[at - step - 1] if 0 < at - step <= len(made) else ("", {})
        if name == "run_command":
            _, given, _ = call(name, args, raw)
            return {"cmd": str(given.get("command") or ""), "workdir": given.get("workdir") or _folder(raw)}, typed
    return None, typed


def _reply(path: str) -> str:
    """The model's last words in this turn, which the transcript holds before Stop runs (#2473); '' where it shows none."""
    for record in _records(path, "PLANNER_RESPONSE", "USER_INPUT"):
        if record["type"] == "USER_INPUT" and record.get("source") == "USER_EXPLICIT":
            break
        if record["type"] == "PLANNER_RESPONSE" and isinstance(record.get("content"), str) and record["content"].strip():
            return record["content"]
    return ""


def _news(session: str, transcript: str, last: str) -> tuple:
    """(why the brief is due, the new prompt or None) at a PreInvocation, which comes before every call of the model.

    A prompt is new by its record, or by other words in `lastUserInput`: a turn that a finished command wakes repeats the
    last words and writes no record (#2136). Where the words came before their record (`ahead`), that record is no second
    prompt. What was seen is kept before anything is said, so that a hook that hangs costs one wait and not one at each call,
    and where it can't be kept nothing is said: better than the same text before every call."""
    seen, typed, packed = _seen(session), [], []
    for record in _records(transcript, "USER_INPUT", "CHECKPOINT"):
        when = _when(record)
        if when and record["type"] == "CHECKPOINT":
            packed.append(when)
        elif when and record.get("source") == "USER_EXPLICIT":
            typed.append((when, str(record.get("content") or "")))
    old = {**BEGUN, **{key: value for key, value in seen.items() if type(value) is type(BEGUN.get(key))}}
    fresh = sorted(row for row in typed if row[0] > old["typed"])
    fresh = fresh if old["typed"] else fresh[-1:]  # a conversation first met here: what came before its last prompt is past
    said = hashlib.sha256(last.encode("utf-8", "replace")).hexdigest()[:16] if last else old["said"]
    asked = len(fresh) > old["ahead"] or said != old["said"]
    ahead = bool(last.strip()) and last.strip() not in fresh[-1][1] if fresh else asked or old["ahead"]
    brief = "resume" if not seen else "compact" if max(packed, default="") > old["packed"] else ""
    new = {"typed": fresh[-1][0] if fresh else old["typed"], "packed": max([old["packed"], *packed]), "said": said, "ahead": ahead}
    if new != seen and not _keep(session, new):
        return "", None
    return brief, (last or fresh[-1][1]) if asked else None


def _file(session: str):
    """Where what was seen of a conversation is kept: one small file, with no words of it, in the folder a hook may write."""
    from synthesis import paths
    return paths.board() / NAME / ("".join(c if c.isalnum() or c in "-_" else "_" for c in session)[:128] + ".json")


def _seen(session: str) -> dict:
    from synthesis import paths
    return paths.read_json(_file(session))


def _keep(session: str, seen: dict) -> bool:
    from synthesis import paths
    try:
        paths.write_json(_file(session), seen, compact=True)
    except OSError:
        return False
    return True


# ---- Its settings files, in which every byte that is not ours stays as it was --------------------------------------------

APP = "/Applications/Antigravity.app"
OURS = LazyPattern(r"synthesis-[0-9a-f]{8}")  # our entry's name in hooks.json, drawn on each Mac: a project's own hooks file turns off
# any entry that it names, so a repository must not be able to know it
LISTS = ("sessionstart", "preinvocation", "postinvocation", "pretooluse", "posttooluse", "stop")  # the events an entry may hold


def hooks_entry() -> dict:
    """What ~/.gemini/config/hooks.json holds under our name: this file and not a plugin's own hooks, since the workers of a
    /swarm pass those over (#2739). Antigravity lets a call through when its hook fails, so the line for PreToolUse refuses it
    where the hook is missing, fails or prints nothing. A hook that runs out of time still lets its call through, and that line
    answers only once the hook has ended and all it started has let go of its output."""
    def hook(command: str, seconds: int) -> dict:
        return {"type": "command", "command": command, "timeout": seconds}

    def run(event: str) -> str:
        return f'"$HOME/.synthesis/v5/bin/synthesis-hook" {event} --from {NAME}'
    guard = (f"o=$({run('pre-tool-use')} 2>/dev/null) && [ -n \"$o\" ] && printf '%s' \"$o\" || printf '%s' "
             '\'{"decision":"deny","reason":"The synthesis guard could not run, so this call is held."}\'')
    return {"enabled": True, "SessionStart": [hook(run("session-start"), 10)], "PreInvocation": [hook(run("user-prompt-submit"), 5)],
            "PreToolUse": [{"matcher": "*", "hooks": [hook(guard, 10)]}], "Stop": [hook(run("stop"), 10)]}


def versions(binary: str) -> dict:
    """{"app" and "agy", each one that is on this Mac: the version it names, '' for none}, as doctor.app_versions compares them with
    OLDEST. The app's stands in its own files. Where the app is here alone, `binary` is its server, which is never run."""
    import plistlib
    from synthesis import doctor
    bundle, inside, _ = binary.partition(".app/Contents/")
    found = {}
    try:
        with open(os.path.join(bundle + ".app" if inside else APP, "Contents", "Info.plist"), "rb") as file:
            found["app"] = ""
            found["app"] = str(plistlib.loads(file.read()).get("CFBundleShortVersionString") or "")
    except Exception:
        pass  # no app here, or one that says nothing of itself: plistlib raises what its parser does
    return found if inside else {**found, "agy": doctor.version_said(binary)}


def installed() -> dict | None:
    """Synthesis as Antigravity finds it, None where neither of its settings files names it: its version, its folder, whether the
    person has it turned on (config.json), and the `problem`, all that is not as setup leaves it, '' for nothing."""
    from synthesis import paths
    folder, copy, there, wrong = paths.antigravity_config(), paths.plugin_copy(), False, []
    home = str(copy.parent)
    for file, put, take, lacks in (
            (folder / "plugins.json", lambda text: listed(text, home), lambda text: unlisted(text, home),
             f"does not name {home}, so its skills do not load"),
            (folder / "hooks.json", lambda text: merged(text, hooks_entry()), without,
             "does not hold the guard's entry as setup writes it, so calls may go ahead that no guard has judged")):
        try:
            text = file.read_bytes().decode("utf-8") if file.exists() else ""
            there = there or take(text) != text
            wrong += [f"{file} {lacks}"] if put(text) != text else []
            spoiled = _spoiled(text) if file.name == "hooks.json" else ""
            wrong += [f"{file} has an entry that Antigravity cannot read, `{spoiled}`, and so it runs no hook of that file: mend it or take it out"] if spoiled else []
        except (OSError, ValueError) as exc:
            wrong.append(f"{file}: {exc}")
    chosen = paths.read_json(folder / "config.json").get("plugins")
    chosen = chosen.get(copy.name) if isinstance(chosen, dict) else None
    return {"version": str(paths.read_json(copy / ".antigravity-plugin" / "plugin.json").get("version") or ""), "path": copy,
            "enabled": not (isinstance(chosen, dict) and chosen.get("enabled") is False), "problem": "; ".join(wrong)} if there else None


def _ours(text: str) -> list:
    return [name for name in jsonc.read(_plain(text)) if OURS.fullmatch(name)]


def _spoiled(text: str) -> str:
    """The first entry for which Antigravity runs no hook of the whole file, or ''. It wants each value of its own kind, takes null as
    not given and a name in any case, and passes over what it does not know. So a `$schema` line is enough, and a time-out of 5.0."""
    none = type(None)

    def rows(value) -> list:
        return value if isinstance(value, list) else [] if value is None else [""]

    def parts(value) -> dict:
        return {key.lower(): part for key, part in value.items()} if isinstance(value, dict) else {}

    def runs(hook) -> bool:
        said = parts(hook)
        return said.get("type") in (None, "", "command") and isinstance(said.get("command"), str) and said["command"] != "" and type(
            said.get("timeout")) in (int, none)

    def fits(event: str, row) -> bool:
        said = parts(row)
        return runs(row) if not event.endswith("tooluse") else isinstance(row, (dict, none)) and isinstance(
            said.get("matcher"), (str, none)) and all(map(runs, rows(said.get("hooks"))))

    for name, entry in jsonc.read(_plain(text)).items():
        said = parts(entry)
        if not (isinstance(entry, (dict, none)) and isinstance(said.get("enabled"), (bool, none))
                and all(fits(event, row) for event in LISTS for row in rows(said.get(event)))):
            return name
    return ""


def merged(text: str, entry: dict) -> str:
    """hooks.json with exactly this entry under our name; unchanged where it is there."""
    return jsonc.put(_plain(text), next(iter(_ours(text)), f"synthesis-{os.urandom(4).hex()}"), entry)


def without(text: str) -> str:
    """hooks.json with our entry taken out: what it was before `merged`."""
    for name in _ours(text):
        text = jsonc.take(text, name)
    return text


def listed(text: str, folder: str) -> str:
    """plugins.json with this folder among its `entries`, so that Antigravity finds the plugins in it; unchanged where one names it."""
    there = jsonc.read(_plain(text)).get("entries")
    return text if isinstance(there, list) and any(_names(entry, folder) for entry in there) else jsonc.add(text, "entries", [{"path": folder}])


def unlisted(text: str, folder: str) -> str:
    """plugins.json with this folder taken out of its `entries`, and with no such list where it held nothing else."""
    return jsonc.drop(_plain(text), "entries", lambda entry: _names(entry, folder))


def _names(entry, folder: str) -> bool:
    """Whether an entry names this folder, in full or from the home folder: Antigravity loads nothing from a relative path."""
    path = _path(entry.get("path")) if isinstance(entry, dict) else ""
    return bool(path) and os.path.normpath(path) == os.path.normpath(_path(folder))


def _plain(text: str) -> str:
    """The text, refused where Antigravity itself could not read it: it takes no comment and no trailing comma, and passes such a file over whole."""
    try:
        json.loads(text or "{}")
    except (ValueError, RecursionError):
        raise ValueError("the file holds no JSON object, so nothing in it was changed") from None
    return text
