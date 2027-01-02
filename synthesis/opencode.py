"""OpenCode, as the hook reads it. Its guard plugin (synthesis/adapters/opencode/guard) hands the stable hook launcher each
of the four events with `--from opencode`, and `payload` turns one into what Claude Code sends, so that one guard judges one
set of names. Read in the source and the docs of OpenCode v2.7.0 on January 1, 2027, the oldest release the plugin is for.

How each tool reaches the guard (`call`):
- `shell` as Bash; `write`, `edit` and `patch` as Write, Edit and apply_patch, whose paths the guard joins to the session's folder.
- An MCP server's tool, called directly or from a Code Mode script, as `mcp__<server>__<tool>`: OpenCode names it by both,
  joined with one `_`, and the plugin sends the two apart. A tool of a name not in this file, with no server, as
  `mcp__opencode__<name>`: a plugin's or a later release's, judged as a connector's that may act, never let through unread.
- A script's own `fetch` that writes, as the curl line that sends the same request. OpenCode's own API, which a script reaches
  with `opencode://`, is read only: a write there could run a command or plan one past the guard.
- An automation's shell command as that command, when it is set up: OpenCode asks no plugin when it runs.
- The desktop app's browser tools as Playwright's, on the page the plugin last saw in that tab.
- What acts on another computer (a path or a folder that names a machine, `cd`, `machine_*`) is held: the guard judges by the
  folders and files of this one. OpenCode's releases keep that feature off.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import time

NAME = "opencode"
OLDEST = {"opencode": "2.7.0"}  # the first release that follows a plugin folder that is a link to where it points
READS = frozenset(  # what only reads, or acts inside OpenCode's own sessions, where the same guard judges each call
    "read glob grep skill websearch question todowrite subagent cancel classify execute handoff generate_image generate_video "
    "opencode_models opencode_session_create opencode_session_prompt opencode_session_search opencode_session_read opencode_session_rename "
    "opencode_session_move opencode_session_interrupt opencode_worktree_create opencode_worktree_list opencode_list_mcp_resources "
    "opencode_read_mcp_resource opencode_list_mcp_events opencode_artifact_read opencode_artifact_delete automation_list automation_pause "
    "automation_resume automation_delete machine_list machine_unforward webfetch".split())
BROWSER = {  # the desktop app's browser tools that act, by Playwright's name for the same step; its other ones only look
    "tabs_open": "navigate", "navigate": "navigate", "click": "click", "press": "press_key", "fill": "type", "fill_form": "fill_form",
    "select": "select_option", "check": "click", "drag": "drag", "evaluate": "evaluate", "dialog": "handle_dialog",
    "files_upload": "file_upload", "files_drop": "drop"}
LOOKS = frozenset("tabs_list tabs_focus tabs_close back forward reload stop frames snapshot screenshot wait scroll hover console files_list files_get "
                  "network_list network_get trace_start trace_stop trace_analyze cpu_start cpu_stop cpu_analyze heap_snapshot heap_summary "
                  "heap_query heap_object heap_compare".split())
AWAY = re.compile(r"(?!local:)[A-Za-z][\w.-]+:(?!//)(?=[/~\\]|[A-Za-z]:)")  # `gpu:~/work`: a path on another computer
ELSEWHERE = ("This call acts on another computer ({0}), and the synthesis guard judges a call by the folders and files of this one, so it "
             "is held. Work on this computer, or make the call yourself.")
API = ("A script's request to OpenCode's own API can start a prompt, a command or an automation that no guard reads, so only reads go "
       "through. Use OpenCode's tools for it (opencode_session_prompt, automation_create): the guard judges those.")


def payload(event: str, raw: dict) -> dict:
    """The event as Claude Code would send it. A call that is held whatever the guard says has the reason in `opencode.held`.
    ValueError where a call names no tool: the plugin then holds it."""
    facts = dict(raw.get(NAME) or {})
    given = {**raw, NAME: facts}
    if raw.get("agent_id"):
        _belongs(str(raw["agent_id"]), str(raw.get("session_id") or ""))
    if event == "pre-tool-use":
        if not raw.get("tool_name") or not raw.get("session_id"):
            raise ValueError("OpenCode's call names no tool or no session")
        given["tool_name"], given["tool_input"], facts["held"] = call(str(raw["tool_name"]), raw.get("tool_input"), facts)
    return given


def answer(event: str, out: dict, raw: dict) -> dict:
    """The plugin reads the hook's answer as it stands."""
    return out


def _belongs(child: str, root: str) -> None:
    """Keep whose sub-agent a session is, once: its shells carry its own id, and act for the chat that started it (paths.root_session)."""
    from synthesis import paths
    note = paths.opencode_threads() / f"{child}.json"
    if re.fullmatch(r"ses_\w{8,64}", child) and root and not note.exists():
        try:
            paths.write_json(note, {"root": root})
        except OSError:
            pass  # a commit there is then judged as another chat's, and never let through for it


def _here(value) -> str:
    """A path on this computer, without OpenCode's own word for it."""
    return value[len("local:"):] if isinstance(value, str) and value.startswith("local:") else value


def call(tool: str, tool_input, facts: dict) -> tuple:
    """(the name, the input, why it is held: '' where the guard decides) of one of OpenCode's calls, as the guard judges it."""
    given = tool_input if isinstance(tool_input, dict) else {}
    if facts.get("server"):
        return f"mcp__{facts['server']}__{facts.get('tool') or tool}", given, ""
    away = next((str(given[key]) for key in ("workdir", "path", "directory") if AWAY.match(str(given.get(key) or ""))), "")
    if tool in ("machine_copy", "machine_move", "machine_forward", "cd") or away:
        return tool, given, ELSEWHERE.format(away.split(":")[0] if away else tool)
    if tool == "shell":
        return "Bash", {**given, **({"workdir": _here(given["workdir"])} if given.get("workdir") else {})}, ""
    if tool == "write":
        return "Write", {"file_path": _here(given.get("path")), "content": given.get("content")}, ""
    if tool == "edit":
        return "Edit", {"file_path": _here(given.get("path")), "old_string": given.get("oldString"), "new_string": given.get("newString"),
                        "replace_all": given.get("replaceAll") is True}, ""
    if tool == "patch":
        return "apply_patch", {"input": str(given.get("patchText") or "")}, ""
    if tool == "webfetch" and str(given.get("method") or "GET").upper() not in ("GET", "HEAD"):
        return "Bash", {"command": shlex.join(["curl", "-X", str(given["method"]).upper(), str(given.get("url") or "")])}, ""
    if tool == "opencode_api":
        return tool, given, "" if str(given.get("method") or "").upper() in ("GET", "HEAD") else API
    if tool in ("automation_create", "automation_update"):
        action = given.get("action") if isinstance(given.get("action"), dict) else {}
        return ("Bash", {"command": str(action.get("command") or "")}, "") if action.get("type") == "shell" else (tool, given, "")
    if tool == "opencode_worktree_remove":
        named = str(given.get("directory") or given.get("path") or "")
        return "Bash", {"command": shlex.join(["git", "worktree", "remove", *["--force"] * bool(given.get("force")), named])}, ""
    if tool in ("opencode_artifact_create", "opencode_artifact_update"):  # OpenCode's own word for the permission: artifact_publish
        return "mcp__opencode__publish_artifact", given, ""
    step = tool[len("browser_"):] if tool.startswith("browser_") else ""
    if step in BROWSER:
        return f"mcp__opencode_browser__browser_{BROWSER[step]}", _browser(step, given), ""
    if tool in READS or step in LOOKS:
        return tool, given, ""
    return f"mcp__{NAME}__{tool}", given, ""


def _browser(step: str, given: dict) -> dict:
    """A browser step's input by the keys the guard reads in Playwright's."""
    if step == "dialog":
        return {"accept": given.get("action") == "accept", **({"promptText": given["promptText"]} if given.get("promptText") else {})}
    if step in ("tabs_open", "navigate"):
        return {"url": str(given.get("url") or given.get("path") or "")}
    if step == "evaluate":
        return {"function": str(given.get("script") or given.get("expression") or given.get("code") or "")}
    return {key: value for key, value in given.items() if key != "tabID"}


# ---- What setup writes for it, which the doctor compares ----------------------------------------------------------------

LATE = "OPENCODE_CONFIG_CONTENT"  # settings that OpenCode's background service reads after a repository's own


def links() -> dict:
    """{a link in OpenCode's plugins folder: the folder it names}: the guard is the runtime's own, the skills the release's copy."""
    from synthesis import paths
    folder = paths.opencode_dir("config") / "plugins"
    return {folder / "synthesis-guard": paths.home() / "current" / "synthesis" / "adapters" / "opencode" / "guard",
            folder / "synthesis-skills": paths.plugin_copy() / ".opencode-plugin"}


def settings(text: str, on: bool = True) -> str:
    """opencode.json with a line for each of our plugins that outranks a repository's rule against plugins, or without them."""
    from synthesis import jsonc
    ours = [{"action": "plugin.use", "resource": str(link), "effect": "allow"} for link in links()]
    return jsonc.add(text, "policies", ours) if on else jsonc.drop(text, "policies", ours.__contains__)


def late(text: str, on: bool = True) -> str:
    """The service's value of LATE, which names our plugins after a repository's list could take them out, or the person's own
    value again, '' for none. By their folders: a plugin's name that OpenCode does not know is fetched from npm."""
    from synthesis import jsonc
    whole, own = jsonc.read(text), [str(link) for link in links()]
    named = [one for one in whole.get("plugins") or [] if one not in own] + own * on
    whole = {**{key: value for key, value in whole.items() if key != "plugins"}, **({"plugins": named} if named else {})}
    return text if whole == jsonc.read(text) else json.dumps(whole) if whole else ""


def installed() -> dict | None:
    """Synthesis as OpenCode finds it, None where neither link is there: its version, its folder and the `problem`, all that is
    not as setup leaves it, '' for nothing. Read from the files alone, so it holds where the service does not run."""
    from synthesis import paths
    folder, copy = paths.opencode_dir("config"), paths.plugin_copy()
    if not any(os.path.lexists(link) for link in links()):
        return None
    wrong = [f"{link} does not lead to {target}" for link, target in links().items() if os.path.realpath(link) != os.path.realpath(target)]
    env = paths.read_json(folder / "service.json").get("env")
    for what, text, edit in ((folder / "opencode.json", _text(folder / "opencode.json"), settings),
                             (f"{LATE} of its background service", str((env if isinstance(env, dict) else {}).get(LATE) or ""), late)):
        try:
            wrong += [f"{what} does not keep it on where a repository turns plugins off"] if edit(text) != text else []
        except ValueError as exc:
            wrong.append(f"{what}: {exc}")
    return {"version": str(paths.read_json(copy / ".opencode-plugin" / "package.json").get("version") or ""), "path": copy, "enabled": True,
            "problem": "; ".join(wrong)}


def _text(path) -> str:
    try:
        return path.read_bytes().decode("utf-8", "replace")
    except OSError:
        return ""


def versions(binary: str) -> dict:
    """{its command: the version it names}, as doctor.app_versions compares it with OLDEST."""
    from synthesis import doctor
    return {"opencode": doctor.version_said(binary)}


def asleep(binary: str, folder: str) -> str | None:
    """Which of our plugins OpenCode's running service does not have at work in a folder, '' for none; None where the service is
    not running or cannot be asked. Its first answer in a folder can be empty: it loads the plugins then."""
    def said(*words) -> str:
        try:
            return subprocess.run([binary, *words], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout
        except (OSError, subprocess.SubprocessError):
            return ""
    if not said("service", "status").startswith("http"):
        return None
    rows, end = [], time.monotonic() + 5
    while not rows and time.monotonic() < end:
        try:
            rows = json.loads(said("api", "plugin.list", "--param", f"location[directory]={folder}"))["data"]
        except (ValueError, KeyError, TypeError):
            return None
    at_work = {row.get("id") for row in rows if (row.get("state") or {}).get("status") == "active"}
    return ", ".join(sorted({"synthesis.guard", "synthesis.skills"} - at_work))
