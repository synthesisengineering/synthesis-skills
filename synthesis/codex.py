"""What synthesis reads of Codex's own files, light enough for a hook to load: how a hook's command runs the stable
hook, Codex's trust hash for a hook and the hooks.json it reads, the user-level declaration setup's `--codex-user-hooks`
writes there, and the TOML subset Codex's config needs. The doctor and setup read Codex's files with it, and the hook
decides with it whether the plugin's own copy of a hook stands down in Codex (A41)."""

import hashlib
import json
import os
import re
import shlex
from pathlib import Path

STABLE_HOOK = "$HOME/.synthesis/v5/bin/synthesis-hook"
EVENTS = {"SessionStart": "session-start", "UserPromptSubmit": "user-prompt-submit",
          "PreToolUse": "pre-tool-use", "Stop": "stop"}
PLUGIN_FOLDER = '"${CLAUDE_PLUGIN_ROOT}"'  # what only the plugin's own copy of a hook names after its event (A41)
VERSION = r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"  # a Codex version, as `codex --version` prints it
ON_FAILURE_FROM = "0.173.0-alpha.3"  # the first Codex whose trust hash covers a hook's onFailure (codex-rs PR 62831, A54)
BEFORE_ON_FAILURE = "0.173.0-alpha.2"  # the last Codex whose trust hash leaves it out, as every Codex before it does


STABLE_SPELLINGS = tuple(f"{q}{home}/.synthesis/v5/bin/synthesis-hook{q}" for home in ("$HOME", "${HOME}") for q in ('"', "")) + (
    "~/.synthesis/v5/bin/synthesis-hook",)  # the ways sh finds the stable hook: $HOME bare or in double quotes, ~ bare


def stable_rest(command):
    """The words after the stable hook when a command runs it as its program, else None: its path first, after `exec` or
    not, spelled as sh finds it. sh expands neither ~ in quotes nor $HOME in single quotes, so those name no hook (review
    round 2 of 5.21.0: both were taken for a call)."""
    text = str(command or "").lstrip()
    text = text[4:].lstrip() if text.startswith("exec") and text[4:5].isspace() else text
    for spelled in STABLE_SPELLINGS:
        after = text[len(spelled):len(spelled) + 1]
        if text.startswith(spelled) and (not after or after.isspace()):
            try:
                return shlex.split(text[len(spelled):])
            except ValueError:
                return None
    return None


def calls_stable_hook(event: str, command) -> bool:
    """Whether a hook's command runs the stable hook as its program, with this event's own argument (stable_rest). A
    line that only names it is no declaration (review round 1 of 5.21.0), nor is a path sh never finds (round 2)."""
    rest = stable_rest(command)
    return rest is not None and rest[:1] == [EVENTS.get(event)]


def version_key(version) -> tuple:
    """A Codex version's place among Codex's releases (semver: a pre-release before its release, each of its parts
    compared as a number or as text), from the version alone. ValueError for anything that is none."""
    found = re.fullmatch(VERSION, version) if isinstance(version, str) else None
    if not found:
        raise ValueError(f"{version!r} is no Codex version")
    parts = found.group(4).split(".") if found.group(4) else []
    return (*map(int, found.groups()[:3]), (0, *((0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts)) if parts else (1,))


def hashes_on_failure(version: str) -> bool:
    """Whether the Codex of `version` trusts a hook by a hash that covers its onFailure: from 0.173.0-alpha.3, whose
    discovery keeps the field in the handler it hashes (codex-rs PR 62831); 0.173.0-alpha.2 and every Codex before it
    read no such field and hash the handler without it. ValueError where `version` is none."""
    return version_key(version) >= version_key(ON_FAILURE_FROM)


def codex_hook_hash(event: str, matcher, handler: dict, version: str) -> str:
    """Codex's trust hash for one command handler as the Codex of `version` computes it (codex-rs hooks discovery and
    config fingerprint, 0.160.0 to 0.173.0): sha256 of the canonical JSON of {event_name, matcher, hooks: [normalized
    handler]}, the handler's onFailure in it where that Codex hashes it (hashes_on_failure, A54)."""
    on_failure = hashes_on_failure(version)
    timeout = handler.get("timeout")
    if event in ("SessionEnd", "Interrupt"):
        timeout = min(max(timeout or 1, 1), 3)
    else:
        timeout = max(600 if timeout is None else timeout, 1)
    normalized = {"type": "command", "command": handler.get("command", ""), "timeout": timeout,
                  "async": bool(handler.get("async", False))}
    if handler.get("statusMessage") is not None:
        normalized["statusMessage"] = handler["statusMessage"]
    limit = handler.get("additionalContextLimit")
    if limit is not None and limit != 2500 and event in ("PreToolUse", "PostToolUse", "SessionStart",
                                                         "UserPromptSubmit", "SubagentStart"):
        normalized["additionalContextLimit"] = limit
    if on_failure and handler.get("onFailure") is not None:
        normalized["onFailure"] = handler["onFailure"]
    identity = {"event_name": _snake(event), "hooks": [normalized]}
    if matcher is not None and event not in ("UserPromptSubmit", "Stop", "Interrupt"):
        identity["matcher"] = matcher
    canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


CODEX_HANDLERS = {"command": ("command",), "mcp_tool": ("server", "tool"), "prompt": (), "agent": ()}  # the text each needs


def codex_hooks_problem(data) -> str:
    """Why Codex would read none of a hooks.json, or '': codex-rs reads the whole file or nothing (HooksFile): only
    `hooks` and a `description` at its top, each event a list of groups, a group's matcher text, each of its hooks
    of a type Codex knows with the text that type needs, a whole number of seconds as its timeout and, for a command or
    an MCP tool, an onFailure of continue or block where it names one (0.173.0-alpha.3 reads the field, and refuses the
    file for any other value; Codex before it ignores the field)."""
    events = data.get("hooks", {}) if isinstance(data, dict) else None
    if not isinstance(events, dict) or set(data) - {"hooks", "description"} or not isinstance(data.get("description") or "", str):
        return "its top level must be an object holding `hooks` and at most a `description`"
    for event, groups in events.items():
        for group in groups if isinstance(groups, list) else [None]:
            hooks, matcher = (group.get("hooks", []), group.get("matcher")) if isinstance(group, dict) else (None, None)
            if not isinstance(hooks, list) or not (matcher is None or isinstance(matcher, str)):
                return f"{event} must be a list of groups, each with a text matcher and a list of hooks"
            for hook in hooks:
                kind, timeout = (hook.get("type"), hook.get("timeout")) if isinstance(hook, dict) else (None, None)
                need = CODEX_HANDLERS.get(kind) if isinstance(kind, str) else None
                if need is None or not all(isinstance(hook.get(k), str) for k in need) or not (
                        timeout is None or type(timeout) is int and timeout >= 0) or kind in ("command", "mcp_tool") and \
                        hook.get("onFailure") not in (None, "continue", "block"):
                    return (f"a {event} hook is not one Codex reads (a known type, the text it needs, a whole-number timeout, "
                            "an onFailure of continue or block)")
    return ""


def codex_user_declaration(plugin_hooks: dict) -> dict:
    """{event: groups}: the plugin's hooks as `setup.py plugin --codex-user-hooks` declares them in Codex's own
    hooks.json, every group as the plugin writes it, and each command as the plugin writes it where it runs the stable
    hook as its program (the guard's ends so that one that cannot start or crashes is exit 2 with a reason, 5.21.0), less
    the folder the plugin's own copy names after its event (A41), so the declaration, and Codex's approval of it, stay as
    they were. The plugin's session start runs a wrapper, so that a first run can install the runtime; a user-level hook
    has no folder to name, and setup has installed the runtime by then, so that one is the stable hook alone."""
    return {event: [{**group, "hooks": [{**hook, "command": hook["command"].replace(
        f"{EVENTS[event]} {PLUGIN_FOLDER}", EVENTS[event], 1) if calls_stable_hook(event, hook.get("command"))
        else f'"{STABLE_HOOK}" {EVENTS[event]}'} for hook in group.get("hooks") or []]}
        for group in groups or []] for event, groups in (plugin_hooks.get("hooks") or {}).items() if event in EVENTS}


def _declared(group: dict) -> dict:
    """A group apart from its commands, which _runs_as compares on their own."""
    return {**group, "hooks": [{**hook, "command": ""} for hook in group.get("hooks") or []]}


def _runs_as(group: dict, wanted: dict) -> bool:
    """Whether a user-level group is the plugin's: the same settings, and each command the plugin's own invocation of the
    stable hook with the plugin's words after it, the guard's fail-closed tail included, however the hook's path is
    spelled for sh. By its first words alone, a command that threw the guard's answer away, never reached it or lacked
    the tail (exit 127, which Codex lets through) passed for the guard, and the plugin's copy went off (5.21.0 round 2)."""
    mine, theirs = group.get("hooks") or [], wanted.get("hooks") or []
    rests = [(stable_rest(m.get("command")), stable_rest(t.get("command"))) for m, t in zip(mine, theirs)]
    return _declared(group) == _declared(wanted) and len(mine) == len(theirs) and all(
        own is not None and own == plugin for own, plugin in rests)


def codex_covers(groups: list, wanted: list) -> bool:
    """Whether user-level groups hold every group of the plugin's declaration of an event, apart from how their commands
    name the stable hook: only then may the plugin's own copy be off (review round 1: a narrower one of the person's
    left connector sends unguarded)."""
    return bool(wanted) and all(any(_runs_as(g, w) for g in groups) for w in wanted)


def codex_hooks_key(codex_home: Path) -> str:
    """The path Codex keys a user-level hook's state by: hooks.json in its home's real path (codex-rs config resolves the
    home unless `allow_symlinked_codex_home` keeps it as named)."""
    return str(Path(os.path.realpath(codex_home)) / "hooks.json")


def stands_down(codex_home, plugin_hooks: dict, event: str, version: str) -> bool:
    """Whether the plugin's own copy of `event`'s hook stands down in Codex, judging nothing (A41). Setup's
    `--codex-user-hooks` switches the plugin's copies off, Codex's Hooks panel shows them as something to turn on, and a
    copy turned on there judged each call the user-level copy judged too, so one spent an approval the other asked for
    again. True while each of the plugin's own hooks for the event names its folder, as only its copy does (so a copy
    knows itself), and the declaration it is held to names none, so the copy that covers it never stands down itself;
    Codex reads `<home>/hooks.json`; and for each group of that declaration a group there runs as it (codex_covers),
    each of its hooks enabled and trusted in config.toml's [hooks.state], under every key Codex may keep it by, with the
    trusted_hash the Codex of `version` computes for it now (A54: the session's own, by its rollout). The hook decides by
    this, and the doctor proves the stand-down by it.
    config.toml is read only once a group there runs as the plugin's, and strictly; what cannot be read, or not with
    certainty, is False: the plugin's copy judges. Two judgments are a nuisance; none is a hole."""
    try:
        own = [hook for group in (plugin_hooks.get("hooks") or {}).get(event) or [] for hook in group.get("hooks") or []]
        wanted = codex_user_declaration(plugin_hooks).get(event) or []
        if not own or not wanted or any(PLUGIN_FOLDER not in str(hook.get("command")) for hook in own) or any(
                PLUGIN_FOLDER in str(hook.get("command")) for group in wanted for hook in group.get("hooks") or []):
            return False
        data = json.loads((Path(codex_home) / "hooks.json").read_text(encoding="utf-8"))
        groups = [] if codex_hooks_problem(data) else list(enumerate(data["hooks"].get(event) or []))
        if not all(any(_runs_as(group, w) for _, group in groups) for w in wanted):
            return False  # nothing there runs as the plugin's, which no approval could change
        config = read_toml((Path(codex_home) / "config.toml").read_text(encoding="utf-8"), strict=True)
        table = config.get("hooks", {})
        states = table.get("state", {}) if isinstance(table, dict) else None
        if not isinstance(states, dict):
            return False
        named = str(Path(os.path.abspath(codex_home)) / "hooks.json")  # the home as named, where the setting may keep it so
        keys = {codex_hooks_key(codex_home)} | ({named} if config.get("allow_symlinked_codex_home", False) is not False else set())

        def approved(gi: int, group: dict) -> bool:
            return all(isinstance(state, dict) and state.get("enabled", True) is True and state.get("trusted_hash") ==
                       codex_hook_hash(event, group.get("matcher"), hook, version) for hi, hook in enumerate(group.get("hooks") or [])
                       for state in (states.get(f"{key}:{_snake(event)}:{gi}:{hi}") for key in keys))
        return all(any(_runs_as(group, w) and approved(gi, group) for gi, group in groups) for w in wanted)
    except Exception:  # what cannot be read, or not with certainty, proves nothing
        return False


def _snake(event: str) -> str:
    return "".join("_" + c.lower() if c.isupper() else c for c in event).lstrip("_")


def read_toml(text: str, strict: bool = False) -> dict:
    """The TOML subset Codex's config needs: tables, dotted and quoted keys, strings, integers and
    booleans. Arrays, inline tables, floats and dates are kept as raw text. Standard library only,
    because Apple's Python 3.9 has no tomllib. `strict` raises ValueError naming the first line it cannot place (a
    table header left open or followed by more, a line with no key, a key with no value, a value never closed, a table
    defined twice or after dotted keys made it, a key set twice, a table or key inside a value, an inline table or
    another header's table): Codex refuses such a file whole, and setup writes nothing into it. Lines end at line feeds
    alone, so a U+2028 in a value or a comment stays text (review round 1 of 5.21.0)."""
    root: dict = {}
    table, pending, buffer, made = root, None, "", ({}, {})  # the tables headers made, and the ones dotted keys made
    for number, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r")
        if pending is not None:  # inside a multi-line array or string, kept as raw text
            buffer += "\n" + line
            if _closed(buffer):
                _assign(table, pending, buffer, made if strict else None, number)
                pending = None
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("["):
            double = stripped.startswith("[[")
            body = stripped[2 if double else 1:]
            end = _find(body, "]")
            parts, tail = _key_parts(body[:end] if end >= 0 else body), body[end + 1:].lstrip("]" if double else "").strip()
            table = root
            for part in parts:
                table = table.setdefault(part, {})
                if not isinstance(table, dict):
                    if strict:
                        raise ValueError(f"line {number} makes a table inside a value")
                    table = {}
            if strict and (end < 0 or tail[:1] not in ("", "#") or not double and (id(table) in made[0] or id(table) in made[1])):
                raise ValueError(f"line {number} is a table header Codex cannot read")
            made[0][id(table)] = table
            if double:
                table = {}  # array-of-tables entries are not needed; keep them out of the result
            continue
        eq = _find(stripped, "=")
        if strict and (eq <= 0 or stripped[eq + 1:].strip()[:1] in ("", "#")):
            raise ValueError(f"line {number} holds no key with a value")
        if eq > 0:
            key, raw = _key_parts(stripped[:eq]), stripped[eq + 1:].strip()
            if _closed(raw):
                _assign(table, key, raw, made if strict else None, number)
            else:
                pending, buffer = key, raw
    if strict and pending is not None:
        raise ValueError("a value is never closed")
    return root


def _find(text: str, char: str) -> int:
    """Index of `char` outside quoted strings and comments, or -1."""
    quote, escape = None, False
    for i, c in enumerate(text):
        if quote:
            if escape:
                escape = False
            elif c == "\\" and quote == '"':
                escape = True
            elif c == quote:
                quote = None
        elif c == "#":
            return -1
        elif c in "\"'":
            quote = c
        elif c == char:
            return i
    return -1


def _closed(raw: str) -> bool:
    """Whether a value is complete on the lines read so far (multi-line arrays and strings span lines)."""
    for triple in ('"""', "'''"):
        if raw.startswith(triple):
            return raw.count(triple) >= 2
    depth, quote, escape, comment = 0, None, False, False
    for c in raw:
        if comment:
            comment = c != "\n"
        elif quote:
            if escape:
                escape = False
            elif c == "\\" and quote == '"':
                escape = True
            elif c == quote:
                quote = None
        elif c == "#":
            comment = True
        elif c in "\"'":
            quote = c
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
    return depth <= 0


def _string_end(raw: str) -> int:
    """Index of the quote that closes the string `raw` starts with, or -1."""
    i = 1
    while i < len(raw):
        if raw[0] == '"' and raw[i] == "\\":
            i += 2
            continue
        if raw[i] == raw[0]:
            return i
        i += 1
    return -1


def _string(token: str) -> str:
    if token.startswith("'"):
        return token[1:-1]
    try:
        return json.loads(token)  # TOML basic-string escapes are JSON's, plus two rare ones
    except ValueError:
        return token[1:-1]


def _key_parts(text: str) -> list:
    parts, i = [], 0
    while i < len(text):
        if text[i] in " \t.":
            i += 1
        elif text[i] in "\"'":
            end = _string_end(text[i:])
            end = len(text) - i - 1 if end < 0 else end
            parts.append(_string(text[i:i + end + 1]))
            i += end + 1
        else:
            j = i
            while j < len(text) and text[j] not in " \t.":
                j += 1
            parts.append(text[i:j])
            i = j
    return parts


def _value(raw: str):
    if raw[:3] in ('"""', "'''"):  # multi-line string: its text, minus the newline after the opener
        body = raw[3:raw.rfind(raw[:3])] if raw.count(raw[:3]) >= 2 else raw[3:]
        return body[1:] if body.startswith("\n") else body
    if raw[:1] in "\"'":
        end = _string_end(raw)
        return _string(raw[:end + 1]) if end > 0 else raw
    token = raw.split("#")[0].strip()  # outside a string, '#' starts a comment
    if token in ("true", "false"):
        return token == "true"
    plain = token.replace("_", "")
    if plain.lstrip("+-").isdigit():
        return int(plain)
    return raw


def _assign(table: dict, key: list, raw: str, made=None, number: int = 0) -> None:
    """Set a dotted key. With `made` (the strict reading's tables, by header and by dotted keys), a key set twice, or one
    reaching through a value, an inline table or another header's table, is refused."""
    for part in key[:-1]:
        child = table.setdefault(part, {})
        if made is not None and (not isinstance(child, dict) or id(child) in made[0]):
            raise ValueError(f"line {number} sets a key inside a value or another header's table")
        if not isinstance(child, dict):
            return
        if made is not None:
            made[1][id(child)] = child
        table = child
    if key:
        if made is not None and key[-1] in table:
            raise ValueError(f"line {number} sets a key twice")
        table[key[-1]] = _value(raw)
