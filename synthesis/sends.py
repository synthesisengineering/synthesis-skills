"""Outgoing messages in every channel (Rajiv, 2026-10-13): "Shouldn't it apply to all communications sent
for me / on my behalf, regardless of communications channel?" A call is a send by what it does, not by a
list of tool names: a connector tool whose name delivers words, or a shell command that posts. The send
window lets signed Ragbot sends go without a per-message code for a while, and the ledger lists the day's
sends for the daily plan's "On your behalf"."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import time
import unicodedata
import urllib.parse

from synthesis import paths
from synthesis.patterns import LazyPattern

MAX_HOURS = 12  # Rajiv's ruling, 2026-10-13
# A window holds its planned sends and closes after the last (2026-10-27: one ran on for hours past them).
MAX_SENDS = 50
READS = {"get", "list", "read", "search", "fetch", "query", "find", "lookup", "inspect", "describe", "view", "show",
         "download", "export", "check", "count", "preview", "resolve", "debug"}
SAYS = {"send", "reply", "forward", "comment", "post", "publish", "share", "invite", "respond", "mention", "schedule",
        "submit", "draft", "announce", "notify", "remind"}
WRITES = {"create", "add", "edit", "update", "manage", "set", "put", "patch", "upsert", "write"}
SAID = {"comment", "message", "issue", "page", "post", "reply", "review", "draft", "event", "invite", "email", "mail",
        "reaction", "canvas", "envelope", "request", "ticket", "thread", "announcement", "story", "access", "permission"}
PREPOSITIONS = {"to", "on", "in", "for", "from", "with", "by", "of", "into", "as", "at"}
NOT_PEOPLE = ["mcp__ccd_*", "mcp__*__*session*"]  # agents talking to agents
ALSO_SENDS = ["mcp__*execute_zapier_write_action*", "mcp__*manage_out_of_office*",
              "mcp__*move[_-]event*"]  # moving a meeting notifies its guests; "move" is no saying verb (2026-11-11)
# An edit to a document, sheet or deck others read is published in the principal's name: on 2026-10-27 an agent
# added a line to an agenda seven colleagues read, with no code (the principal had approved it in chat).
DOCUMENT_EDITS = ["mcp__*__modify_doc_text", "mcp__*__batch_update_doc", "mcp__*__insert_doc_elements",
                  "mcp__*__insert_doc_image", "mcp__*__find_and_replace_doc", "mcp__*__update_doc_headers_footers",
                  "mcp__*__update_paragraph_style", "mcp__*__create_table_with_data", "mcp__*__manage_doc_tab",
                  "mcp__*__modify_sheet_values", "mcp__*__append_table_rows", "mcp__*__format_sheet_range",
                  "mcp__*__manage_sheet_tab", "mcp__*__batch_update_presentation", "mcp__*__update_drive_file"]
GITHUB_TOOLS = ["mcp__github__*", "mcp__*[_-]github__*"]  # as each harness names a server, a plugin's or an app's
CHANNELS = [("imessage", "messages"), ("messages_send", "messages"), ("slack", "slack"), ("jira", "jira"), ("confluence", "confluence"), ("github", "github"),
            ("bitbucket", "bitbucket"), ("notion", "notion"), ("gmail", "email"), ("mail", "email"),
            ("event", "calendar"), ("calendar", "calendar"), ("document_comment", "docs"),
            ("spreadsheet_comment", "docs"), ("presentation_comment", "docs"), ("drive", "docs"), ("_doc", "docs"),
            ("paragraph", "docs"), ("table", "docs"), ("sheet", "docs"), ("presentation", "docs")]
# (channel, pattern over the command's words) for programs that post; `curl` and its kin are judged by method and host
# Global options may sit between a program and its subcommand: `bkt -c work pr edit` posted unseen (2026-10-14).
OPTS = r"(?:\s+-\S+(?:\s+(?!-)\S+)?)*"
COMMANDS = [
    ("github", rf"gh{OPTS}\s+(?:pr|issue)\s+(?:comment|create|edit|review)\b|gh{OPTS}\s+(?:pr|issue)\s+close\b.*(?:\s-c\b|\s--comment\b)"),
    ("bitbucket", rf"bkt{OPTS}\s+pr\s+(?:comment|create|edit|approve|decline|reopen|request-changes)\b"),
    ("gitlab", rf"glab{OPTS}\s+(?:mr|issue)\s+(?:note|comment|create|update)\b"),
    ("jira", r"(?:jira|acli)\b.*\b(?:comment|create|edit)\b"),
]  # an osascript send is read by the guard's reading of its script (`guards.osa_send`), across its lines
API = {"gh": "github", "bkt": "bitbucket", "glab": "gitlab"}
WEB = {"curl", "wget", "http", "https", "xh", "xhs"}
LOCAL = LazyPattern(r"(?:localhost|127\.0\.0\.1|\[?::1\]?|[\w.-]+\.localhost|[\w.-]+\.test)\.?$", re.I)  # any case, a trailing dot


def _words(name: str) -> list:
    return [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)]


def matches(tool: str, globs) -> bool:
    """Whether a tool's name fits one of these globs as any harness spells it (A15, 2026-11-18): Codex's hook writes each
    character of an MCP server's name that is no letter, digit or _ as _ (`mcp__workspace_mcp__send_message`), Claude
    Code keeps the server's own (`mcp__workspace-mcp__send_message`). Each glob is matched as written against the name
    and, where its server's part (between `mcp__` and the next `__`) holds `_`, the name with that part's `_` read as `-`
    (review round 1 of 5.26.1: a glob rewritten for both let `mcp__relay-*` exempt a server named `relay`)."""
    server, sep, name = tool[len("mcp__"):].partition("__") if tool.startswith("mcp__") else ("", "", "")
    names = [tool] + ([f"mcp__{server.replace('_', '-')}__{name}"] if sep and "_" in server else [])
    return any(fnmatch.fnmatchcase(spelled, g) for spelled in names for g in globs)


def says(tool: str, config: dict) -> bool:
    """True when a connector tool delivers words to people: a saying verb (send, comment, post...), or a
    writing verb whose object is something people read (create an issue, update a page)."""
    if matches(tool, NOT_PEOPLE + list(config.get("not_send_tools", []))):
        return False
    if matches(tool, ALSO_SENDS + DOCUMENT_EDITS):
        return True
    words = _words(tool.rsplit("__", 1)[-1])
    verbs = [i for i, w in enumerate(words) if w in READS | SAYS | WRITES]
    if not verbs or words[verbs[0]] in READS:
        return False
    if any(w in SAYS for w in words[verbs[0]:]):
        return True
    thing = []
    for w in words[verbs[0] + 1:]:
        if w in PREPOSITIONS:
            break
        thing.append(w)
    head = thing[-1] if thing else ""
    return words[verbs[0]] in WRITES and (head in SAID or (head.endswith("s") and head[:-1] in SAID))


def channel(tool: str, tool_input: dict) -> str:
    name = tool.lower()
    found = next((c for key, c in CHANNELS if key in name), "")
    if not found and any(k in tool_input for k in ("to", "cc", "bcc")):
        found = "email"
    return found or ("chat" if name.endswith("send_message") else "other")


def listed(config: dict, key: str) -> list:
    """What a setting that exempts something lists; nothing where it is no list: "me/*" alone, read letter by letter, fits all."""
    return [v for v in config[key] if isinstance(v, str)] if isinstance(config.get(key), list) else []


def own_repo(repo: str, config: dict) -> bool:
    return bool(repo) and any(fnmatch.fnmatchcase(repo.lower(), p.lower()) for p in listed(config, "own_repos"))


def gh_repos(words: list, given=()) -> list:
    """The repositories a `gh` command names: with `-R`, by the address of a pull request or an issue, as `owner/name#12`, or in
    the line's `GH_REPO` (`given`). gh goes by these, and by the remote of the folder it runs in only where there is none."""
    said = [b for a, b in zip(words, words[1:]) if a in ("-R", "--repo")] + [m[1] or m[2] for m in (re.fullmatch(
        r"(?:--repo=|-R=?)(.+)|(https?://[^/\s]+/[\w.-]+/[\w.-]+/(?:pull|issues)/\d\S*|[\w.-]+/[\w.-]+#\d+)", b)
        for a, b in zip(words, words[1:]) if a not in ("-b", "--body", "-t", "--title")) if m]
    return [re.sub(r"(?i)^(?:https?://)?(?:www\.)?github\.com/|(?:/(?:pull|issues)/.*|#\d+|\.git/?)$", "", name) for name in [*said, *given]]


def tool_repo(tool: str, tool_input: dict, config: dict) -> str:
    """The repository a call of a GitHub tool names, by `owner` and `repo` or whole, as Codex's GitHub app does (2026-12-24:
    33 codes in ten days went to pull requests in the principal's own); "" for two names that differ, for one that is no
    owner/name, and for every other tool, whose words go to people whatever repository it is given beside them. A GitHub
    tool is one of a server or app whose own name is GitHub's (GITHUB_TOOLS), or that the settings' `github_tools` list."""
    owner, repo = tool_input.get("owner"), tool_input.get("repo")
    named = [f"{owner}/{repo}" if isinstance(owner, str) and isinstance(repo, str) else ""] if owner or repo else []
    named += [str(tool_input[k]) for k in ("repository_full_name", "repo_full_name") if tool_input.get(k)]
    known = matches(tool.lower(), GITHUB_TOOLS) or matches(tool, listed(config, "github_tools"))
    return named[0] if known and len({n.lower() for n in named}) == 1 and re.fullmatch(r"[\w.-]+/(?!\.\.?$)[\w.-]+", named[0]) else ""


def _origin(cwd: str) -> str:
    """owner/repo of the GitHub remote a `gh` command in cwd acts on, read the judging path's one way (gitrun)."""
    import subprocess
    from synthesis import gitrun
    try:
        url = gitrun.run(cwd, "remote", "get-url", "origin", timeout=5, text=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    found = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?$", url)
    return found.group(1) if found else ""


# A61 (2026-12-02): a write to a calendar's web API may take people off a meeting, delete one or put one on today, which
# the principal's rulings of 2026-12-02 and the same-day rule keep for a code of its own; as the "web" channel a send
# window covered it. A host or path that names a calendar or CalDAV, or a path step that names events, meetings,
# bookings, appointments or attendees, as Google Calendar, Microsoft Graph, CalDAV and Calendly name theirs, is a calendar.
CALENDAR_PATH = LazyPattern(r"calend|caldav|(?:^|/)(?:[\w.-]*_)?(?:events?|meetings?|bookings?|appointments?|attendees?)(?:/|$)", re.I)
# A61's review round 1: curl's short options run together (`-sX DELETE`, `-sd '{…}'`) went unread, and so did a post to
# an address the shell fills in, so either went with no code. Each client's options that take an argument are set aside
# as it reads them: a short one ends its cluster, the rest of the cluster or the next word its argument.
TAKES = {"curl": frozenset("AbcCdDeEFhHKmoPQrtTuUwxXyYz"), "wget": frozenset("OoaeitTwUPQlARDXIB"), "http": frozenset("aAopsP")}
LONG_TAKES = {"curl": {"--url", "--config", "--oauth2-bearer", "--aws-sigv4", "--proxy", "--proxy-user", "--cert", "--key",
                       "--pass", "--cacert", "--capath", "--connect-timeout", "--max-time", "--retry", "--retry-delay",
                       "--limit-rate", "--resolve", "--connect-to", "--interface", "--unix-socket", "--variable",
                       "--dump-header", "--trace", "--trace-ascii", "--netrc-file", "--url-query", "--proxy-header",
                       "--output-dir", "--stderr", "--form-string"},
              "wget": {"--method", "--post-data", "--post-file", "--body-data", "--body-file", "--header", "--user", "--password",
                       "--output-document", "--output-file", "--user-agent", "--referer", "--input-file", "--directory-prefix"},
              "http": {"--auth", "--auth-type", "--output", "--print", "--style", "--session", "--session-read-only", "--cert",
                       "--cert-key", "--verify", "--proxy", "--timeout", "--max-redirects", "--pretty", "--format-options",
                       "--history-print", "--default-scheme", "--boundary", "--ssl", "--ciphers", "--raw", "--bearer",
                       "--http-version", "--resolve", "--interface", "--unix-socket", "--max-headers", "--response-charset",
                       "--response-mime", "--cert-key-pass"}}
CALENDAR_HOST = LazyPattern(r"calend|caldav|(?:^|\.)(?:googleapis\.com|graph\.microsoft\.com|outlook\.office(?:365)?\.com|"
                           r"calendly\.com|cal\.com|icloud\.com|zoom\.us)$", re.I)  # a host whose unread path may be a calendar's
HTTPIE = ("http", "https", "xh", "xhs")
KEYS = {"curl": frozenset("HuU"), "http": frozenset("a")}  # the options that hold a header or a sign-in, short and long
LONG_KEYS = frozenset({"--header", "--proxy-header", "--user", "--proxy-user", "--password", "--auth", "--oauth2-bearer", "--bearer"})
LOOKUPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lookups.txt")  # made by synthesis-skills-manager's build_lookups.py
FILLED_IN = LazyPattern(r"\$\((?:[^()]|\([^()]*\))*\)|`[^`]*`|\$\{[^{}]*\}|\$\w+|(?:\$\(|`)[^:/?#]*")  # by the shell; one cut short ends the row


def _web_parts(words: list) -> tuple:
    """(method, whether it hands over a body, the addresses it names, whether a word is left that may be one more, the
    places of the words that hold a header or a sign-in) of a curl, wget, HTTPie or xh call. An address is a word with a
    scheme, an HTTPie address on this machine (`:3000/x`), HTTPie's or xh's first word after its method, and any word the
    shell fills in that is no option's argument and no field. curl's -G sends its data in the address, as a read; its -T
    puts a file there."""
    from synthesis import guards
    head = os.path.basename(words[0])
    kind = "http" if head in HTTPIE else head
    long_takes = LONG_TAKES.get(kind, set()) | (guards.ADDRESSLESS if kind != "http" else set())
    method, body, get, aims, left, keys, i = "", False, False, [], False, set(), 1
    while i < len(words):
        word, after = words[i], words[i + 1] if i + 1 < len(words) else ""
        if re.match(r"-[^-]", word):
            for j, letter in enumerate(word[1:], 2):
                get = get or kind == "curl" and letter == "G"
                if letter in TAKES.get(kind, ()):
                    value, i = (word[j:], i) if word[j:] else (after, i + 1)
                    keys |= {i} if letter in KEYS.get(kind, ()) else set()
                    method = value if kind == "curl" and letter == "X" else method or "PUT" if kind == "curl" and letter == "T" else method
                    body = body or kind == "curl" and letter in "dFT"
                    break
        elif word.startswith("--"):
            name, eq, value = word.partition("=")
            if name in long_takes and not eq:
                value, i = after, i + 1
            keys |= {i} if name in LONG_KEYS else set()
            method = value if name in ("--request", "--method") else method or "PUT" if name == "--upload-file" else method
            body = body or kind != "http" and (name in guards.BODIES - {"--json"} or re.match(r"--(?:data|form)", name) is not None
                                                or name == "--json" and kind == "curl") or name == "--raw" and kind == "http"
            get = get or name == "--get"
            aims += [value] if name == "--url" else []
        elif kind == "http" and not method and word.upper() in ("GET", "HEAD", "OPTIONS") + guards.WRITE_METHODS and not any(
                re.match(r"(?i)[a-z][\w+.-]*://|:", a) or "$" not in a and re.search(r"/|[A-Za-z].*\.|\.[A-Za-z]", a) for a in aims):
            method, aims = word, []  # what came before it was an option's argument the tables do not name
        elif kind == "http" and aims and re.match(r"[\w.\[\]-]+(?::=|==|=|:|@)", word):  # a field, a header or a query
            body = body or not re.match(r"[\w.\[\]-]+(?:==|:(?!=))", word)
            keys |= {i} if re.match(r"[\w.\[\]-]+:(?!=)", word) else set()
        elif re.match(r"(?i)[a-z][\w+.-]*://", word) or re.search(r"[$`]", word) or kind == "http" and not aims:
            aims.append(word)
        else:
            left = True
        i += 1
    return (method or ("GET" if get else "")), body and not (get and not method), aims, left, keys


def _names_calendar(part) -> bool:
    return bool(re.search(r"calend|caldav", part.hostname or "", re.I) or CALENDAR_PATH.search(part.path))


def _looks_up(aim: str, config: dict) -> bool:
    """Whether a POST to this address only looks something up, by what its service publishes (LOOKUPS) or the principal
    says (`lookups`, each `POST https://host/path`): the same host and path, `{name}` standing for one part of the path,
    which the shell may fill in. An entry whose last part is all `{name}` names no operation, so no whole site and no folder
    of one is listed, and the setting frees no address that names a calendar."""
    part = urllib.parse.urlsplit(FILLED_IN.sub("\0", aim))
    if part.scheme != "https":
        return False
    with open(LOOKUPS, encoding="utf-8") as table:
        entries = ["POST " + line.strip() for line in table if line[:1] != "#"]
    entries += [] if _names_calendar(part) else listed(config, "lookups")
    named = [re.fullmatch(r"POST https://([^/?#\s]+)(/[^?#\s]*)", entry) for entry in entries]
    return any(m and m[1].lower() == part.netloc.lower() and re.sub(r"\{[^{}/]*\}", "", m[2].rstrip("/").rpartition("/")[2])
               and re.fullmatch("[^/]+".join(map(re.escape, re.split(r"\{[^{}/]*\}", m[2]))), part.path) for m in named)


def _web_call(words: list, config: dict) -> str:
    """'calendar', 'web' or '' for a curl, wget, HTTPie or xh call: '' when it writes nothing, only looks something up, or
    writes only to this machine; 'calendar' when an address it writes to names a calendar's web API, or is one the guard
    cannot read (a variable the line does not set, a config file it cannot read), which may be a calendar's (A61)."""
    from synthesis import guards
    method, body, aims, left, _ = _web_parts(words)
    if not (body or method.upper() in guards.WRITE_METHODS):
        return ""
    if (method or "POST").upper() == "POST" and aims and not left and all(_looks_up(aim, config) for aim in aims):
        return ""  # a POST only because its question doesn't fit in an address (2026-12-31)
    parts, unread = [], False
    for aim in aims:
        part = urllib.parse.urlsplit(aim if re.match(r"(?i)[a-z][\w+.-]*://", aim) else "http://" + ("localhost" if aim[:1] == ":" else "") + aim)
        host = re.split(r"[$`]", part.netloc)[0].rsplit("@", 1)[-1]
        if not re.search(r"[$`]", aim) or host and not re.search(r"[$`]", part.netloc.split(":")[0]):
            parts.append(part)  # its host written out, whatever the shell fills in after it
            unread = unread or bool(re.search(r"[$`]", aim)) and bool(CALENDAR_HOST.search(part.hostname or ""))
        elif "WORKSPACE_MCP" not in aim:  # this machine's MCP server is judged by its calls (_check_mcp)
            unread = True
    if not unread and all(LOCAL.match(p.hostname or "") for p in parts):
        return ""
    return "calendar" if unread or any(map(_names_calendar, parts)) else "web"


API_VALUED = frozenset({"-X", "--method", "-H", "--header", "-f", "--raw-field", "-F", "--field", "-d", "--input", "-P", "--param", "-q", "--jq",
                        "-t", "--template", "--hostname", "-p", "--preview", "--cache", "-c", "--context", "--format", "-w", "--workspace"})
PIPELINE = LazyPattern(r"/?(?:2\.0/)?repositories/([^/\s]+/[^/\s?]+)/pipelines/?(?:\?\S*)?")  # where a POST starts a run
PIPELINE_STOP = LazyPattern(r"/?(?:2\.0/)?repositories/[^/\s]+/[^/\s]+/pipelines/[^/\s]+/stopPipeline/?")
PIPELINES_ON = LazyPattern(r"/?(?:2\.0/)?repositories/[^/\s]+/[^/\s]+/pipelines_config/?")
LIVE = frozenset("production prod live".split())
REACHES = LIVE | frozenset("promote promotion traffic rollback rollout revert release deploy deployment publish cutover launch migrate migration "
                           "migrations apply destroy delete purge teardown restore".split())  # what the public or colleagues use changes
STAYS = frozenset("preview staging stage dev development qa uat sandbox nonprod preprod check checks plan dry simulate rehearse rehearsal inspect "
                  "status prepare".split())  # and what keeps such a word from it: `rollback-preview`, `deploy-staging`, `check-release`
CHECKS = STAYS & frozenset("check checks plan dry simulate rehearse rehearsal inspect status prepare".split())


def _api_call(words: list) -> tuple:
    """(method, path, body) of a host's API call (`bkt api <path> --method POST -d '{...}'`), the body as the line writes
    it or None. A method the shell fills in may be any, so it counts as a write; one with fields or a body is a POST."""
    rest, method, path, body, fields = list(words[words.index("api") + 1:]), "", "", None, False
    while rest:
        word = rest.pop(0)
        if word[:1] != "-":
            path = path or word
            continue
        name, given, value = word.partition("=") if word.startswith("--") else (word[:2], word[2:], word[2:].lstrip("="))
        if name not in API_VALUED:
            continue
        value = value if given else rest.pop(0) if rest else ""
        method = value.upper() if name in ("-X", "--method") else method
        body = value if name in ("-d", "--input") else body
        fields = fields or name in ("-f", "--raw-field", "-F", "--field")
    return method or ("POST" if fields or body is not None else "GET"), path, body


def _reaches(name: str) -> bool:
    """Whether a pipeline's or a variable's name says that it changes what the public or colleagues use. Production counts
    unless the name opens with a check (`inspect-prod`) or says it is not that (`non-prod`); a site named for a status or for
    developers is one people use (the review of 5.84.0: `plan-apply-prod` and `deploy-status-page` ran unasked)."""
    name = re.sub(r"(?i)(?<![a-z])(?:non|pre)[-_ ](?:production|prod|live)(?![a-z])", "staging", name)
    words = _words(re.sub(r"(?i)(?<![a-z])(?:dev|status)[-_ ](?=(?:portal|page|site|docs|hub|center|blog)(?![a-z]))", "", name))
    said = set(words)
    acts = said & {"and", "then"} or "apply" in said and not said & (STAYS - CHECKS)
    if said & LIVE:
        return bool(acts) or words[0] not in CHECKS
    return bool(said & (REACHES - LIVE)) and bool(acts or not said & STAYS)


def pipeline_run(words: list, cwd: str, written=frozenset()) -> dict | str | None:
    """The pipeline a `bkt api` call starts on Bitbucket: {"repo", "name", "reaches": whether by its name, its branch or a
    value it is handed it changes what the public or colleagues use, "request": the text it hands over}; why its request
    cannot be read, as text; None for any other command. Test and build runs waited as a post to colleagues did, since
    every write to that API counted as words in the principal's name (2026-12-28)."""
    if os.path.basename(words[0]) != "bkt" or not re.match(rf"bkt{OPTS}\s+api\b", " ".join(["bkt"] + words[1:])):
        return None
    method, path, body = _api_call(words)
    at = PIPELINE.fullmatch(path)
    if not at or method in ("GET", "HEAD"):
        return None
    if body is None:
        return "it hands over no request with `-d`"
    try:
        commands, rest = _substitutions(body)
    except ValueError as exc:
        return f"its request cannot be read ({exc})"
    cat = CAT.fullmatch(commands[0]) if len(commands) == 1 and not rest.strip() else None
    if commands and not cat:
        return f"its request comes from a command ({commands[0].strip()[:60]}) whose output is not known"
    if cat:
        file = paths.real(os.path.join(cwd, os.path.expanduser(cat.group(2))))
        if "$" in cat.group(2) or not os.path.isfile(file):
            return f"its request comes from {cat.group(2)}, which is not there to read"
        if file in written:
            return f"it writes {cat.group(2)} and hands it over in one command"
        with open(file, encoding="utf-8", errors="replace") as handle:
            rest = handle.read(1_048_576)
    try:
        request = json.loads(rest)
        target, handed = request.get("target") or {}, [(str(v.get("key") or ""), str(v.get("value") or "")) for v in request.get("variables") or []]
        name, kind = (target.get("selector") or {}).get("pattern") or "", (target.get("selector") or {}).get("type") or ""
        branch = target.get("ref_name") or ""
    except (ValueError, AttributeError, TypeError, RecursionError):
        return "its request is not the JSON of a pipeline run"
    if any(value.strip().lower() in LIVE or set(_words(key)) & LIVE and set(_words(key)) & (REACHES - LIVE) and value.strip().lower() not in (
            "", "0", "false", "no", "off") for key, value in handed) or kind == "tags" or target.get("ref_type") == "tag":  # a tag's run is a release's
        reaches = True
    elif name and kind not in ("branches", "default"):
        reaches = _reaches(str(name))
    else:  # a branch's own pipeline, as a push to it starts
        reaches = "pullrequest" not in str(target.get("type")) and bool(re.fullmatch(r"main|master|trunk|live|(?:prod|release)\b.*|production", str(name or branch), re.I))
    return {"repo": at[1].lower(), "name": str(name or branch or "its default pipeline"), "reaches": reaches, "request": rest}


def command_send(words: list, cwd: str, config: dict, given=()) -> str | None:
    """The channel a shell command posts to, or None. Own repositories (`own_repos`) are not sends."""
    head = os.path.basename(words[0])
    line = " ".join([head] + words[1:])
    if {"-h", "--help"} & set(words[1:]):
        return None  # help prints and posts nothing (2026-10-13: `bkt pr edit --help` asked for a code)
    if head in WEB:
        return _web_call(words, config) or None
    if head in ("osascript", "osacompile"):
        from synthesis import guards
        return guards.osa_send(words, cwd)
    if head in API and re.match(rf"{head}{OPTS}\s+api\b", line):
        method, path, body = _api_call(words)
        if method in ("GET", "HEAD") or ("graphql" in words and "mutation" not in line):
            return None
        if head == "bkt" and (PIPELINE.fullmatch(path) or PIPELINE_STOP.fullmatch(path) or PIPELINES_ON.fullmatch(path) and re.fullmatch(
                r'\s*\{\s*"enabled"\s*:\s*true\s*\}\s*', body or "")):
            return None  # it runs, stops or allows tests and builds and says nothing to anyone; one that reaches production is a deploy
        repo = "/".join(path.lstrip("/").split("/")[1:3]) if re.match(r"/?repos/", path) else ""
        return None if head == "gh" and own_repo(repo, config) else API[head]
    found = next((c for c, p in COMMANDS + [(c, p) for c, p in config.get("send_commands", [])] if re.match(p, line)), None)
    if found == "github":
        if all(own_repo(repo, config) for repo in gh_repos(words, given) or [_origin(cwd)]):
            return None
    return found


APPLIED = ("the hook opens it once the session's own record shows the code typed (at its next tool call or the turn's end), "
           "so no command runs again")  # what a request the hook applies says (design 2.3)


def window_request(window: dict) -> str:
    """Stage a window in the shell, or present its full scope from the hook."""
    from synthesis import approvals
    if not approvals.IN_HOOK:
        return _review_command(approvals.stage_send("send-window", window))
    channels = ", ".join(c if re.fullmatch(r"[A-Za-z0-9_-]+", c) else _shown(c) for c in window["channels"])
    scope = f"{window['sends']} sends in {window['hours']:g} h, {channels or 'no channels'}" + (
        f", project {_shown(window['project'])}" if window["project"] else "")
    code = approvals.request("send-window", window, f"open a send window: {scope}")
    return (f"Opening a send window ({scope}) lets signed Ragbot sends go without a per-message code until it ends. "
            f"Show the principal that scope and ask them to type {approvals.how(code)}; {APPLIED}.")


def asked(hours, channels: str, project: str, count=0) -> dict:
    """A window request in one form, so the guard and the command bind the same approval."""
    try:
        hours = float(hours)
    except ValueError:
        hours = 0.0
    count = int(count) if str(count).isdigit() else 0
    return {"hours": hours, "channels": sorted({c.strip() for c in str(channels).split(",") if c.strip()}),
            "project": str(project), "sends": count}


def _review_command(reference: str) -> str:
    """A staging reference identifies input. Only the hook's subsequent preview asks the principal for a code."""
    import shlex
    command = shlex.join([str(paths.home() / "bin/synthesis"), "sends", "review", reference])
    return "Request the guard's exact preview in this chat before asking the principal for consent:\n" + command


def review_proposal(reference: str, session_id: str, *, transcript_path: str = "") -> str:
    from synthesis import approvals
    data = approvals.staged_send(reference, session_id)
    if data["kind"] not in approvals.SEALED_SENDS:
        raise ValueError("use approvals review for a single action")
    if data["kind"] == "send-window":
        window = data["subject"]
        if (not isinstance(window, dict) or set(window) != {"hours", "sends", "channels", "project"}
                or type(window["hours"]) not in (int, float) or type(window["sends"]) is not int
                or not isinstance(window["channels"], list) or not all(isinstance(c, str) for c in window["channels"])
                or not isinstance(window["project"], str)):
            raise ValueError("the staged window has an invalid scope")
        check_window(window["hours"], window["channels"], window["sends"])
        return window_request(window)
    batch = data.get("batch")
    if batch_digest(batch) != data["subject"]:
        raise ValueError("the staged batch differs from the prepared contents; prepare it again")
    origin = {"session_id": session_id, "transcript_path": transcript_path}
    return batch_request(_reviewable(batch, origin), "the staged batch")


CAT = LazyPattern(r"\s*cat\s+(['\"]?)([^'\"\s]+)\1\s*")


def _substitutions(word: str) -> tuple[list, str]:
    """The commands substituted into a word ($(...) and backticks), and the word without them."""
    from synthesis.guards import _close
    inner, rest, i = [], [], 0
    while i < len(word):
        if word.startswith("$(", i) or word[i] == "`":
            start = i + (2 if word[i] == "$" else 1)
            end = _close(word, start, "(" if word[i] == "$" else "`")
            inner.append(word[start:end - 1])
            i = end
        else:
            rest.append(word[i])
            i += 1
    return inner, "".join(rest)


def _strings(value) -> list:
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    return [s for v in value for s in _strings(v)] if isinstance(value, list) else [value] if isinstance(value, str) else []


def _readable(text: str) -> str:
    """JSON is read as the strings it carries, so an escaped emoji is the emoji and its layout is not prose."""
    if text.strip()[:1] in ("{", "["):
        try:
            return "\n\n".join(_strings(json.loads(text)))
        except ValueError:
            pass
    return text


def message_text(words: list, cwd: str, written: set = frozenset()) -> tuple[str, str]:
    """(text, problem): the message a posting command sends, which the register scan reads: its text words, every
    body it reads from a file (--body-file, gh's -F, --input, @file, $(cat file)) and every heredoc a substituted
    command reads. Options, URLs, file names and the code around a heredoc are not the message (2026-10-13), nor is what a
    web call's header or sign-in takes from a command: a key, which is not to be put in the line instead (2026-12-31)."""
    from synthesis import guards
    flags = {"--body-file", "--input"} | ({"-F"} if os.path.basename(words[0]) == "gh" and words[1:2] in (["pr"], ["issue"]) else set())
    names, parts, takes, keys = [], [], False, _web_parts(words)[-1] if os.path.basename(words[0]) in WEB else ()
    for i, word in enumerate(words[1:], 1):
        if takes:  # the file a body flag names
            names.append(word)
            takes = False
            continue
        if word in flags:
            takes = True
            continue
        at = re.match(r"(?:[\w.-]+=)?@([^@\s]+)$", word)
        if at:
            names.append(at.group(1))
            continue
        try:
            commands, word = _substitutions(word)
            for inner in () if i in keys else commands:
                cat, heredocs = CAT.fullmatch(inner), [t[1] for t in guards._lex(inner) if t[0] == "in"]
                if not (cat or heredocs):
                    return "", (f"its body comes from a command ({inner.strip()[:60]}) whose output the guard cannot "
                                "read; put the text inline, in a heredoc, or in a file")
                names, parts = names + ([cat.group(2)] if cat else []), parts + heredocs
        except guards.Unreadable as exc:
            return "", f"its text cannot be read ({exc})"
        word = word.partition("=")[2] if word.startswith("-") else word  # --body=text keeps its text
        if word and (any(c.isspace() for c in word) or not ("/" in word or os.path.exists(os.path.join(cwd, word)))):
            parts.append(word)
    texts = []
    for name in names:
        path = paths.real(os.path.join(cwd, os.path.expanduser(name)))
        if name == "-" or "$" in name or not os.path.isfile(path):
            return "", f"its body comes from {name}, which the guard cannot read to check"
        if path in written:
            return "", (f"it writes {name} and posts it in one command, so the guard would check the old contents; "
                        "write the file in one command and post it in the next")
        with open(path, encoding="utf-8", errors="replace") as handle:
            texts.append(handle.read(1_048_576))
    return "\n\n".join(_readable(t) for t in parts + texts), ""


# --- the window ---------------------------------------------------------------------------------


def _window_file():
    return paths.approvals() / "sends" / "window.json"


def _closed_file():
    return paths.requests() / "sends-closed.mark"  # where every harness lets a shell write, and never taken for a request


def _closed() -> float:
    """When `synthesis sends close` last ended the window and the batches: a mark a shell writes beside its state, which
    only ends what opened before it (a mark dated ahead is no mark), so a shell can end a window early and never extend one."""
    try:
        at = float(paths.read_json(_closed_file()).get("at") or 0)
    except (TypeError, ValueError):
        return 0.0
    return at if at <= time.time() else 0.0


def close_mark() -> None:
    paths.write_json(_closed_file(), {"at": time.time()})


def window() -> dict:
    """The open window, or {}: one that has run out, or that a close mark ended, is closed."""
    data = paths.read_json(_window_file())
    return data if data and float(data.get("until", 0)) > time.time() and float(data.get("opened", 0)) > _closed() else {}


def check_window(hours: float, channels: list, count: int) -> None:
    if not 0 < hours <= MAX_HOURS:
        raise ValueError(f"a send window lasts more than 0 and at most {MAX_HOURS} hours")
    if not 0 < count <= MAX_SENDS:
        raise ValueError(f"name the sends it is for (--sends, 1 to {MAX_SENDS}): it closes after the last")
    if not channels:
        raise ValueError("name the channels it covers (for example slack,jira,bitbucket), or all")


def open_window(hours: float, channels: list, project: str = "", count: int = 0) -> dict:
    check_window(hours, channels, count)
    data = {"opened": time.time(), "until": time.time() + hours * 3600, "channels": sorted(set(channels)),
            "project": project, "sends": count}
    paths.write_json(_window_file(), data)
    return data


def close_window() -> bool:
    try:
        _window_file().unlink()
        return True
    except FileNotFoundError:
        return False


def spent(w: dict, gone: bool = False) -> int:
    """Sends the window has let through since it opened (it may span midnight); with `gone`, only those whose call was
    let through as well (a send logged before 5.23.1 carries no id and counts as gone)."""
    days = {time.strftime("%Y-%m-%d", time.localtime(w["opened"])), time.strftime("%Y-%m-%d")}
    settled = {r.get("of") for d in days for r in _rows(d) if r.get("how") == "settled"} if gone else set()
    return sum(1 for d in days for e in ledger(d) if e.get("how") == "window" and e.get("at", 0) >= w["opened"]
               and (not gone or not e.get("id") or e["id"] in settled))


def settle(mark: str = "") -> None:
    """After a send the window let through: once its last planned send has gone, it closes. A send counted but still
    being judged keeps it open, so one then held leaves its send to the window (review round 3 of the spend order,
    finding 4)."""
    if mark:
        _note(mark, "settled")
    w = window()
    if w and spent(w, gone=True) >= w.get("sends", 0):
        close_window()


class _SenderContext(dict):
    """Session facts recovered from a matching, one-use ticket in the sealed folder."""


def _send_context(session: dict | None) -> dict:
    """The sending session when it is eligible for an existing approval. Unknown origins hold."""
    from synthesis import approvals
    if not isinstance(session, dict) or not (approvals.IN_HOOK or isinstance(session, _SenderContext)):
        return {}
    me = session.get("session_id")
    if not isinstance(me, str) or not me or approvals.shut(session):
        return {}
    if "dsh" in session or os.environ.get("DSH_SESSION_ID") == me:
        from synthesis import dsh
        facts = session.get("dsh")
        sandbox = facts.get("sandbox") if isinstance(facts, dict) else None
        if (os.environ.get("DSH_SESSION_ID") != me or os.environ.get("DSH_PROFILE") not in dsh.PROFILES or
                not isinstance(sandbox, dict) or sandbox.get("mode") not in ("read-only", "workspace-write")):
            return {}
        root, extra = sandbox.get("workspaceRoot"), sandbox.get("additionalWritableRoots")
        if not isinstance(root, str) or not os.path.isabs(root) or not isinstance(extra, list) or any(
                not isinstance(folder, str) or not os.path.isabs(folder) for folder in extra):
            return {}
        try:
            record = dsh.record(me)
            if not record:
                return {}
            header, events = dsh.read(record)
            if dsh.refusal(header, [event for _, event in events], session):
                return {}
            if (header.get("isSeeded") or facts.get("parent_session")) and not dsh._typed(header, events):
                return {}
        except (OSError, ValueError):
            return {}
        return {"session_id": me, "transcript_path": record, "dsh": {"sandbox": sandbox, "parent_session": facts.get("parent_session", "")}}
    note, registration = _session_registration(me)
    if isinstance(session, _SenderContext):
        origin, issued = session.get("origin"), session.get("issued_record")
        if origin not in ("claude-code", "codex") or not isinstance(issued, str) or not os.path.isabs(issued):
            return {}
        # The issuing hook can already know a newer record than the last registered one. Only a
        # registration replaced after this ticket was issued can supersede the hook's own path.
        previous = session.get("issued_registration")
        record = ""
        if isinstance(previous, list) and registration is not None:
            if registration == previous:
                record = issued if _regular_record(issued) else ""
            else:
                candidate = note.get("path")
                if _regular_record(candidate) and _native_origin(candidate, note.get("folders")) == origin:
                    record = candidate
        return {**session, "transcript_path": record}
    record = approvals.transcript(session)
    if not _regular_record(record):
        return {}
    roots = {**paths.transcript_roots(), "codex-archived": paths.codex_home() / "archived_sessions",
             "desktop": paths.desktop_dir() / "local-agent-mode-sessions"}
    if note.get("path") == record and isinstance(note.get("folders"), dict):
        roots = note["folders"]
    origin = _native_origin(record, roots)
    return {"session_id": me, "transcript_path": record, "issued_record": record,
            "issued_registration": registration, "origin": origin} if origin else {}


def _session_registration(me: str) -> tuple:
    """Read a native registration and its identity from the same atomic replacement."""
    if not re.fullmatch(r"[\w.-]+", me):
        return {}, None
    try:
        with (paths.approvals() / "records" / f"{me}.json").open(encoding="utf-8") as stream:
            note = json.load(stream)
            info = os.fstat(stream.fileno())
    except FileNotFoundError:
        return {}, []  # the first registration after issuance supersedes this known absence
    except (OSError, ValueError):
        return {}, None
    if not isinstance(note, dict) or not isinstance(note.get("path"), str):
        return {}, None
    return note, [info.st_dev, info.st_ino, info.st_mtime_ns]


def _regular_record(record) -> bool:
    return isinstance(record, str) and os.path.isabs(record) and os.path.isfile(record) and not os.path.islink(record)


def _native_origin(record: str, roots) -> str:
    from synthesis import approvals
    origins = set()
    for name, folder in roots.items() if isinstance(roots, dict) else ():
        if approvals._kept_by_a_harness(record, {name: folder}):
            origins.add("claude-code" if name == "desktop" or name.startswith("claude-code ") else
                        "codex" if name == "codex-archived" else name)
    return origins.pop() if len(origins) == 1 and origins <= {"claude-code", "codex"} else ""


def covered(chan: str, texts: list, project: str, config: dict, session: dict | None = None) -> str:
    """Why the open window covers this send, or "" when it does not (a window with no planned sends covers none)."""
    w = window()
    if not w or not _send_context(session) or spent(w) >= w.get("sends", 0):
        return ""
    marks = [m for m in config.get("send_window_signatures", []) if any(re.search(m, t) for t in texts)]
    if w and ("all" in w["channels"] or chan in w["channels"]) and (not w.get("project") or w["project"] == project) and marks:
        return f"the send window open until {time.strftime('%H:%M', time.localtime(w['until']))}"
    return ""


def describe(w: dict) -> str:
    scope = ", ".join(w["channels"]) + (f"; project {w['project']}" if w.get("project") else "")
    left = max(w.get("sends", 0) - spent(w), 0)
    return (f"Send window open until {time.strftime('%H:%M', time.localtime(w['until']))} ({scope}), {left} of "
            f"{w.get('sends', 0)} sends left: signed Ragbot sends go without a per-message code and are logged; the "
            "last planned send closes it, and `synthesis sends close` ends it sooner.")


# --- batches ------------------------------------------------------------------------------------
# 2026-11-14: drafts in the principal's own words, read and approved in one sitting. One code for a batch's digest lets
# each entry go once, exactly as written, within 12 hours, from a session on its project. Binding each text and
# recipient is stronger than a window, so a batch may carry what a window must not: the principal's own words.

# A page whose address names one conversation: (site, and every host under it; the path that names it; channel, as the
# guard names the site's pages). An encrypted chat's path and a plain one's are two conversations (2026-11-14: every
# chat facebook.com lists links to /messages/e2ee/t/<id>/), and so are the two sites'. LinkedIn's thread/new is an empty
# draft, no conversation (A96: a live one reads /messaging/thread/2-<letters, digits and =>/).
CONVERSATIONS = (("facebook.com", r"/messages/(?:e2ee/)?t/[\w.-]+", "messenger"),
                 ("messenger.com", r"/(?:e2ee/)?t/[\w.-]+", "messenger"),
                 ("linkedin.com", r"/messaging/thread/(?!new$)[\w=-]+", "linkedin"))
HANDLE = LazyPattern(r"\+[1-9][0-9]{6,14}|[^\s@,]+@[^\s@,]+\.[^\s@,]+")  # what messages_send.py takes: +<country code><number>, or an address
KINDS = ('none of the four kinds: a connector call {"tool", "input"} (with "file" too, for a Slack post that shares one), a '
         'browser send {"channel", "to", "text"}, and a '
         'messages send by --to {"channel": "messages", "to", "text"} or by --members {"channel": "messages", "members", '
         '"service", "chat", "text"}, each with nothing else')
# A Slack post with its file (A70, 2026-12-24): four of them took the principal two codes each, one for the bytes and one
# for the call that shares them, though he had read the words, the place and the file together. An entry for that call may
# name its file: one code then covers the bytes, bound by their SHA-256, and the post. The connector's slot is asked for
# after the approval, so none expires while he reads, and one that fails is replaced on the same code: nothing is shared
# before the call.
SHARES, SLOTS = "slack_complete_file_upload", "slack_get_file_upload_url"
SLOT = LazyPattern(r"File ID: (F[A-Z0-9]+)\s+Upload URL: (https://files\.slack\.com/upload/v1/[^\s\"\\]+)")  # its answer
ONE_CODE = (f" One code can cover a file and its Slack post: `synthesis sends batch` with an entry of the connector's {SHARES}, "
            'its input without file_id, and "file": the file\'s absolute path (synthesis-message-guard, references/procedure.md).')
# What a browser entry's send reads of the page, shared by the read-only check (`synthesis sends composer-check`) and
# the send script, so a live read shows exactly what a send reads. The box is the one contenteditable textbox labelled
# `Write to ...` or for a message, with the placeholder `Aa`, or a Lexical editor (the coordinator's live read of
# 2026-11-14: `Write to <Name>`, `Aa`, Lexical, in no form); the composer around it is its nearest ancestor that holds
# a control labelled for sending or for a file or attachment. Outside the box, in the composer or in any other child of
# its parent (in plain mode the composer is that parent's only child, live 2026-11-15), staged counts media, an svg
# outside a control (a file's icon) and a control labelled to remove, close, cancel, delete or discard (the third
# round, #6); marks count text that opens with `Replying to`, `Edit`, `Editing`, `Cancel reply` or `Cancel edit`, a
# control labelled for a reply or an edit, a quotation, and a heading outside the composer (inside it only by those
# words: it always holds a hidden `Compose` heading). Inline counts images in the box. On LinkedIn (A96, live 2026-12-23)
# the box, `Write a message…`, sits in a form, which is the composer: staged counts what its attachment list holds too,
# not the icons of its drop zone; any heading in it is a mark; a button is named by its label or its words, and a word
# that names a removal, a reply or an edit counts where the name opens with it, since `Attach a file to your conversation
# with <Name>` holds the person's name; each line of the words is a paragraph of the box, and an empty one a blank line.
_BOX = ("const linked = /(^|\\.)linkedin\\.com\\.?$/i.test(location.hostname); "
         "const boxes = [...document.querySelectorAll('[contenteditable=\"true\"][role=\"textbox\"]')]; "
         "const fits = b => /^write to|message/i.test(b.getAttribute('aria-label') || '') || "
         "b.getAttribute('aria-placeholder') === 'Aa' || b.hasAttribute('data-lexical-editor'); "
         "const found = boxes.filter(fits); const box = found.length === 1 ? found[0] : null; "
         "let area = box && (linked ? box.closest('form') : box.parentElement); while (!linked && area && ![...area."
         "querySelectorAll('[aria-label*=\"send\" i], [aria-label*=\"file\" i], [aria-label*=\"attach\" i]')].some(e => !box.contains(e))) area = area.parentElement; ")
_READ = (_BOX + "const label = e => e.getAttribute('aria-label') || linked && /^button$/i.test(e.tagName) && e.innerText || ''; "
         "const near = area ? [...(linked ? area : area.parentElement || area).querySelectorAll('*')].filter(e => !box.contains(e) "
         "&& !e.contains(box) && !(linked && e.closest('[class*=\"drag-and-drop\"]'))) : null; "
         "const staged = near && near.filter(e => /^(img|video|audio|canvas|object|embed|iframe|picture)$/i.test(e.tagName) || "
         "/^svg$/i.test(e.tagName) && !e.closest('[role=\"button\"], [role=\"link\"], button, a') || "
         "linked && e.parentElement.closest('[class*=\"attachment-list\"]') || (linked ? /^\\s*(remove|close|cancel|delete|discard|"
         "dismiss)\\b/i : /remove|close|cancel|delete|discard/i).test(label(e))).length; "
         "const marks = near && near.filter(e => /^\\s*(replying to|edit(ing)?|cancel (reply|edit))\\b/i.test(e.innerText || '') || "
         "(linked ? /^\\s*(reply|edit)(ing)?\\b/i : /reply|edit/i).test(label(e)) || e.tagName === 'BLOCKQUOTE' || (linked || !area.contains(e)) "
         "&& (e.getAttribute('role') === 'heading' || /^H[1-6]$/.test(e.tagName))).length; "
         "const inline = box && box.querySelectorAll('img, svg, picture, canvas, video, [role=\"img\"]').length; "
         "const lines = linked && box ? [...box.childNodes] : []; const words = !box ? null : !linked ? box.innerText.replace("
         "/\\n$/, '') : lines.length && lines.every(p => p.tagName === 'P') ? lines.map(p => p.innerText.replace(/\\n$/, '')).join("
         "'\\n') : null; ")
# Each script here returns an object, never one string of JSON: the browser tool judges each string alone, and it keeps
# back one that holds `=` (a LinkedIn conversation's address ends in it) with `;` or `&`, so a reply's own words could
# take the whole report with them.
COMPOSER_MARK = "synthesis-composer-7"
COMPOSER_CHECK = ("(() => { " + _READ + "return {check: '" + COMPOSER_MARK + "', url: location.href, box: "
                  "found.length > 1 ? 'ambiguous' : box ? 'found' : 'none', text: box ? box.innerText : null, words, focused: !!box && "
                  "box.contains(document.activeElement), staged: !box ? null : area ? staged : 'unknown', marks: !box ? null : "
                  "area ? marks : 'unknown', inline: box ? inline : null, boxes: boxes.length}; })()")
# LinkedIn loads a conversation with the cursor outside its box, and a send step holds no click (A96, live 2026-12-23):
# this waits up to ten seconds for the one box and puts the cursor in it. It types, clicks and sends nothing.
COMPOSER_FOCUS = ("await (async () => { const end = Date.now() + 10000; for (;;) { " + _BOX + "const ready = !!(box && area); if (ready) "
                  "box.focus(); if (ready || Date.now() > end) return {focus: '" + COMPOSER_MARK + "', url: location.href, "
                  "box: ready ? 'found' : 'none', focused: ready && box.contains(document.activeElement)}; "
                  "await new Promise(done => setTimeout(done, 250)); } })()")
# SHA-256 of a text's UTF-8, synchronous (crypto.subtle answers later, and the send must be one run).
_SHA = ("const sha = s => { const K = [], H = [], b = [...new TextEncoder().encode(s)], n = b.length * 8; "
        "for (let p = 2, c = 0; c < 64; p++) { let prime = true; for (let d = 2; d * d <= p; d++) if (p % d === 0) { prime = false; "
        "break; } if (prime) { if (c < 8) H[c] = Math.pow(p, 1 / 2) * 2 ** 32 | 0; K[c++] = Math.pow(p, 1 / 3) * 2 ** 32 | 0; } } "
        "b.push(128); while (b.length % 64 !== 56) b.push(0); for (let i = 7; i >= 0; i--) b.push(i > 3 ? 0 : n >>> i * 8 & 255); "
        "const r = (x, k) => x >>> k | x << 32 - k; for (let o = 0; o < b.length; o += 64) { const w = [], v = H.slice(); "
        "for (let i = 0; i < 64; i++) { w[i] = i < 16 ? b[o + 4 * i] << 24 | b[o + 4 * i + 1] << 16 | b[o + 4 * i + 2] << 8 | "
        "b[o + 4 * i + 3] : (r(w[i - 2], 17) ^ r(w[i - 2], 19) ^ w[i - 2] >>> 10) + w[i - 7] + (r(w[i - 15], 7) ^ "
        "r(w[i - 15], 18) ^ w[i - 15] >>> 3) + w[i - 16] | 0; const t = v[7] + (r(v[4], 6) ^ r(v[4], 11) ^ r(v[4], 25)) + "
        "(v[4] & v[5] ^ ~v[4] & v[6]) + K[i] + w[i] | 0, u = (r(v[0], 2) ^ r(v[0], 13) ^ r(v[0], 22)) + (v[0] & v[1] ^ "
        "v[0] & v[2] ^ v[1] & v[2]) | 0; v.pop(); v.unshift(t + u | 0); v[4] = v[4] + t | 0; } "
        "for (let i = 0; i < 8; i++) H[i] = H[i] + v[i] | 0; } return H.map(x => (x >>> 0).toString(16).padStart(8, '0')).join(''); }; ")
# A browser entry's send (the third round of 5.24.0's review, #1, #2, #3 and #6): one synchronous run that reads the
# composer, compares its words to the entry's by digest, and clicks the one control named `Press enter to send` or
# `Send` only when the page is the entry's conversation, its words are the entry's and nothing is staged or marked, so no
# typist, other session or later script acts between the read and the send. It runs last in the send step.
SEND_MARK = "synthesis-send-2"
SEND_SCRIPT = ("(() => { const want = __WANT__; " + _READ + _SHA + "const host = location.hostname.replace(/\\.$/, ''); "
               "const site = " + json.dumps([site for site, _, _ in CONVERSATIONS]) + ".find(s => host === s || host.endsWith('.' + s)); "
               "const here = site ? site + location.pathname.replace(/\\/+$/, '') : ''; "
               "const same = words !== null && sha(words) === want.digest; const controls = area ? [...area.querySelectorAll(linked ? "
               "'button' : '[aria-label]')].filter(e => !box.contains(e) && !e.disabled && /^(press enter to send|send)$/i.test("
               "label(e).trim())) : []; const sent = here === want.to && same && staged === 0 && marks === 0 && inline === 0 && "
               "controls.length === 1; if (sent) controls[0].click(); return {send: '" + SEND_MARK + "', url: "
               "location.href, conversation: here === want.to, box: found.length > 1 ? 'ambiguous' : box ? 'found' : 'none', "
               "words: same, staged, marks, inline, controls: controls.length, sent, after: box ? box.innerText : null}; })()")
ADDRESS_KEYS = ("to", "cc", "bcc", "channel", "channel_id", "chat_id", "space_id", "space_name", "thread_id", "thread_ts",
                "user_id", "recipient", "recipients", "issueIdOrKey", "owner", "repo", "pull_number", "issue_number")


def conversation(address: str) -> tuple | None:
    """(channel, site and path) of an address that names one conversation, its trailing slash, query and fragment left
    off; None for any other."""
    try:
        url = urllib.parse.urlsplit(address.strip() if "://" in address else "//" + address.strip())
        host, path = (url.hostname or "").rstrip("."), url.path.rstrip("/")
    except ValueError:
        return None
    return next(((chan, site + path) for site, pattern, chan in CONVERSATIONS
                 if (host == site or host.endswith("." + site)) and re.fullmatch(pattern, path, re.ASCII)), None)


def _unique(pairs: list) -> dict:
    keys = [k for k, _ in pairs]
    twice = next((k for k in keys if keys.count(k) > 1), None)
    if twice is not None:
        raise ValueError(f"the key {twice!r} is given twice")
    return dict(pairs)


def _no_number(name: str):
    raise ValueError(f"{name} is no number JSON has")


def read_batch(file: str) -> dict:
    """The batch a file holds, after every check a batch passes; ValueError says what is wrong. A key given twice and a
    number JSON does not have are refused: what the principal reads must be what the digest binds."""
    with open(file, encoding="utf-8") as handle:
        text = handle.read(1_048_577)
    try:
        if len(text) > 1_048_576:
            raise ValueError("it is larger than 1 MB")
        return _reviewable(_bound(json.loads(text, object_pairs_hook=_unique, parse_constant=_no_number)))
    except ValueError as exc:
        raise ValueError(f"{_shown(file)} is no batch: {exc}") from None


def _bound(batch):
    """The batch with each file an entry names by its path bound as it is now: its real path, its size and its SHA-256."""
    from synthesis import guards
    for entry in batch["entries"] if isinstance(batch, dict) and isinstance(batch.get("entries"), list) else []:
        if isinstance(entry, dict) and isinstance(entry.get("file"), str) and os.path.isabs(os.path.expanduser(entry["file"])):
            path = os.path.realpath(os.path.expanduser(entry["file"]))
            try:
                entry["file"] = {"path": path, "bytes": os.path.getsize(path),
                                 "sha256": guards._sha256(path, time.monotonic() + guards.HASH_SECONDS)}
            except OSError as exc:
                raise ValueError(f"the file {_shown(path)} cannot be read ({exc})") from None
    return batch


def _changed(file: dict) -> str:
    """Why the file an entry binds is not there as it was bound, by its size and its SHA-256; "" while it is."""
    from synthesis import guards
    try:
        same = os.path.getsize(file["path"]) == file["bytes"] and (
            guards._sha256(file["path"], time.monotonic() + guards.HASH_SECONDS) == file["sha256"])
    except OSError as exc:
        return f"names the file {_shown(file['path'])}, which cannot be read ({exc})"
    return "" if same else f"names the file {_shown(file['path'])}, whose bytes changed since it was bound"


def _reviewable(batch, origin: dict | None = None) -> dict:
    batch = checked(batch)
    harness = sending_harness(origin) if any(entry.get("channel") != "messages" for entry in batch["entries"]) else ""
    for n, entry in enumerate(batch["entries"], 1):
        if "tool" in entry:
            problem = connector_name_problem(entry["tool"], harness) or _unspendable(entry["tool"], entry["input"]) or (
                "file" in entry and _changed(entry["file"]))
        else:  # a browser entry's one step is a browser_batch, which no other harness has: opened there, it never goes (A96)
            problem = "" if entry["channel"] == "messages" or harness in ("claude-code", "unknown") else (
                "goes by one browser_batch, which only Claude Code's browser tools have: from this session make that reply alone, "
                "for its own code, or prepare the batch in a Claude Code session")
        if problem:
            raise ValueError(f"entry {n} {problem}")
    return batch


def checked(batch) -> dict:
    """The batch itself when it has the one shape a batch takes; else ValueError, naming what is wrong."""
    if not isinstance(batch, dict) or set(batch) != {"batch", "project", "entries"}:
        raise ValueError('a batch is {"batch": <name>, "project": <project>, "entries": [...]}, with nothing else')
    if not all(isinstance(batch[k], str) and batch[k].strip() for k in ("batch", "project")):
        raise ValueError("a batch names itself and the project whose sessions send it")
    entries = batch["entries"]
    if not isinstance(entries, list) or not 0 < len(entries) <= MAX_SENDS:
        raise ValueError(f"a batch holds 1 to {MAX_SENDS} entries")
    hidden = _controls(batch)  # the review of 5.23.0: an escape code hid words in the listing, a carriage return overprinted
    if hidden:
        raise ValueError(f"it holds a control character other than a newline, or half of a surrogate pair ({_shown(hidden)[:80]}), "
                         "which no listing shows")
    seen = {}
    for n, entry in enumerate(entries, 1):
        problem = _entry_problem(entry)
        if problem or entries.index(entry) < n - 1:
            raise ValueError(f"entry {n} {problem or f'repeats entry {entries.index(entry) + 1}'}")
        where = _conversation_of(entry)
        if where in seen:  # four entries that read as four people were one conversation (the same review)
            raise ValueError(f"entry {n} goes to the conversation of entry {seen[where]}: one entry for each conversation")
        seen.update({where: n} if where else {})
    return batch


def _conversation_of(entry: dict):
    """The conversation an entry goes to, one entry each: a Messenger address, a handle or a chat; for a connector call,
    its tool's channel and the recipient fields it names (the review of 5.24.0), or None where it names none."""
    if "tool" not in entry:
        return entry["channel"], entry.get("chat") or entry.get("to")
    named = {k: entry["input"][k] for k in ADDRESS_KEYS if k in entry["input"]}
    named.update({"file": entry["file"]["sha256"]} if "file" in entry else {})  # two files may go to one place
    return (channel(entry["tool"], entry["input"]), json.dumps(named, sort_keys=True)) if named else None


def _controls(value) -> str:
    """The first string of a JSON value, a key included, that holds a control character other than a newline or half of
    a surrogate pair (a JSON escape can hold one); else ""."""
    if isinstance(value, dict):
        return next((s for k, v in value.items() for s in (_controls(k), _controls(v)) if s), "")
    if isinstance(value, list):
        return next((s for v in value for s in [_controls(v)] if s), "")
    return value if isinstance(value, str) and any(unicodedata.category(c) in ("Cc", "Cs") and c != "\n" for c in value) else ""


# Characters of a kind that draws (letters, marks, symbols) that render as nothing or as a plain space: fillers, blanks,
# joiners and selectors (the review of 5.24.0: variation selectors, U+034F, U+115F and U+3164 printed as is; its third
# round: U+1D159 and U+16FE4).
INVISIBLE = ((0x034F, 0x034F), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x2800, 0x2800), (0x3164, 0x3164),
             (0xFE00, 0xFE0F), (0xFFA0, 0xFFA0), (0x16FE4, 0x16FE4), (0x1D159, 0x1D159), (0xE0100, 0xE01EF))


BLANK_NAMES = LazyPattern(r"\b(?:BLANK|FILLER|JOINER|SUBJOINER|CONJOINER|SELECTOR)\b")  # round 4, #8: U+13441, U+2D7F, U+1BC9D...


def _escaped(text: str) -> str:
    """A text as a listing prints it: a letter, mark, digit, punctuation or symbol, a plain space or a line break as it
    is, unless it is one of the blanks above or its name says it is a blank, filler, joiner, subjoiner, conjoiner or
    selector; every other character as its code (the third round)."""
    return "".join(c if c in " \n" or unicodedata.category(c)[0] in "LMNPS" and not any(low <= ord(c) <= high for low, high in INVISIBLE)
                   and not BLANK_NAMES.search(unicodedata.name(c, "")) else f"\\u{ord(c):04x}" if ord(c) <= 0xFFFF else f"\\U{ord(c):08x}"
                   for c in text)


def _shown(text: str) -> str:
    """A text as a listing shows it: quoted as JSON, each control, format (zero-width, direction) or line-separator
    character written as its code, so nothing in it hides or moves what is around it."""
    return _escaped(json.dumps(text, ensure_ascii=False))


def _file_problem(tool: str, given: dict, file) -> str:
    """Why a connector entry that names a file is no Slack post with its file; "" when it is one."""
    if not tool.endswith("__" + SHARES):
        return f"names a file, which only a {SHARES} call shares from a batch: make that call alone, for its own code"
    if not (isinstance(file, dict) and set(file) == {"path", "bytes", "sha256"} and isinstance(file["path"], str)
            and os.path.isabs(file["path"]) and type(file["bytes"]) is int and re.fullmatch(r"[0-9a-f]{64}", str(file["sha256"]))):
        return 'names its file as no "file": "<its absolute path>"'
    if not file["bytes"]:
        return f"names the empty file {_shown(file['path'])}, for which Slack gives no slot"
    return "" if {"channel_id"} <= set(given) <= {"channel_id", "initial_comment", "title", "thread_ts"} and all(
            isinstance(v, str) for v in given.values()) else (
        "is no post with its file: its input names the conversation (channel_id) and what is shown there (initial_comment, "
        "title, thread_ts), and no file_id, since the slot is asked for after the approval")


def _entry_problem(entry) -> str:
    keys = set(entry) if isinstance(entry, dict) else set()
    if keys - {"file"} == {"tool", "input"} and isinstance(entry["tool"], str) and entry["tool"] and isinstance(entry["input"], dict):
        from synthesis import guards
        tool = entry["tool"]
        return ("names a tool whose name holds more than letters, digits and _ . : - (the listing prints a name as it is)"
                if not re.fullmatch(r"[A-Za-z0-9_.:-]+", tool, re.ASCII) else
                _file_problem(tool, entry["input"], entry["file"]) if "file" in keys else
                f"names {tool}, whose sends a batch binds as a browser entry or not at all" if guards.desktop_tool(tool)
                or guards.driven_tool(tool) or guards.shell_tool(tool) or guards.file_tool(tool) else  # a driven browser's too (A14)
                f"names {tool}, the messages sender's: its sends take the messages kinds, which no photo goes with"
                if tool in ("imessage_send", "messages_send") else  # the send path takes no such call from a batch (2026-11-19)
                "carries what its connector fetches or reads as the call runs (a url, a path, an attachment), which a batch "
                "never binds: make that call alone, for its own code" if guards._fetches(entry["input"]) else
                "names a file on this disk by reference, whose bytes a batch never binds: make that call alone, for its own "
                "code" if guards._file_refs(entry["input"]) else "")
    if keys not in ({"channel", "to", "text"}, {"channel", "members", "service", "chat", "text"}) or not (
            isinstance(entry["text"], str) and entry["text"].strip() and isinstance(entry["channel"], str)):
        return f"is {KINDS}"
    if "members" in keys:  # the chat messages_send.py reaches by --members, as its own approval names it
        members = entry["members"]
        return "" if (entry["channel"] == "messages" and isinstance(members, list) and members
                      and all(isinstance(m, str) and HANDLE.fullmatch(m) for m in members) and len(set(members)) == len(members)
                      and entry["service"] in ("iMessage", "SMS") and isinstance(entry["chat"], str) and entry["chat"].strip()) else (
            "names a chat by --members: each member's handle once, its service (iMessage or SMS) and its chat id")
    if entry["channel"] == "messages":
        return "" if isinstance(entry["to"], str) and HANDLE.fullmatch(entry["to"]) else (
            "names no handle --to takes: +<country code><number> or an address")
    return "" if isinstance(entry["to"], str) and conversation(entry["to"]) == (entry["channel"], entry["to"]) else (
        "names no conversation in the one form the guard compares, for its channel: facebook.com/messages/t/<id>, "
        "facebook.com/messages/e2ee/t/<id>, messenger.com/t/<id> or messenger.com/e2ee/t/<id>, channel messenger, or "
        "linkedin.com/messaging/thread/<id>, channel linkedin")


def _unspendable(tool: str, given: dict) -> str:
    """Why the send path would hold a connector entry a batch had opened, judged with the principal's settings as it will
    judge the call: words a rule refuses, a meeting put on today (review round 1 of 5.27.1, finding 4), people taken off
    one or an event deleted (the principal's rulings of 2026-12-02), a calendar written through Zapier (A61); "" for none.
    Asked as a batch is read from its file, so no listing or opening of a stored batch files a request."""
    from synthesis import guards
    try:
        config = paths.config()
    except paths.Unreadable as exc:
        return f"cannot be judged, since the guard's settings cannot be read ({exc})"
    words = {k: v for k, v in config.items() if k != "temporary_addresses"}  # an address's own code is asked as it goes
    problems, today = guards.message_problems(tool, given, words), guards._invited_today(tool, given, config)
    return (f"can't go out as written: {'; '.join(problems[:3])}" if problems else today if isinstance(today, str) else
            "puts a meeting on today, which takes a code of its own" if today else
            "may take people off a meeting, which takes a code of its own" if guards._removes(tool, given) else
            "deletes an event, which takes a code of its own" if guards._deletes(tool, given) else
            "writes to a calendar through Zapier, which takes a code of its own" if guards._zapier_calendar(tool, given) else "")


# A25 (2026-11-20): Codex's code mode listed a tool of its apps connector as mcp__codex_apps__slack_slack_send_message, a
# batch took that spelling and the principal granted it, and Codex's hook named the call
# mcp__codex_apps__slack__slack_send_message: the entry went unspent and the call waited for its own code. Each harness's
# hook names a call its own way, so a connector entry is refused as the batch is read unless its tool is named as the hook
# of the session sending it names the call. A spend still compares the name exactly: no spelling stands for another.
APPS = "mcp__codex_apps__"  # Codex's apps connector: each tool under its app's name, mcp__codex_apps__<app>__<tool>
HOOKS = {"claude-code": "Claude Code", "codex": "Codex"}  # the harnesses whose hooks' names for a call are known


def sending_harness(origin: dict | None = None) -> str:
    """Use the originating chat's record for a preview. Only shell preparation may fall back to its environment."""
    from synthesis import approvals
    record = approvals.transcript(origin if origin is not None else {"session_id": paths.session_id()})
    return paths.harness({"transcript_path": record}, use_environment=origin is None)


def hook_names(tool: str, harness: str) -> list:
    """The names this harness's hook gives the call an entry's tool names: [tool] when it is one, else the one it is
    written for, each one it may be written for, or none. Claude Code hands its hooks the name it gives the model; Codex's
    (`guards._mcp_name`) writes each mark of a name but _ as _, a tool's . as __, and puts a tool of its apps connector
    under its app, which only the app's own name tells apart where a listing joined the two with one _."""
    if harness != "codex":
        return [tool] if harness == "claude-code" and not tool.startswith(APPS) else []  # Codex's connector is Codex's alone
    from synthesis import guards
    server, under, name = tool[len("mcp__"):].partition("__") if tool.startswith("mcp__") else ("", "", "")
    named = guards._mcp_name(server, name) if under else ""
    if not named.startswith(APPS) or "__" in named[len(APPS):]:
        return [named] if named else []
    rest = named[len(APPS):]
    return [APPS + rest[:i] + "_" + rest[i:] for i, mark in enumerate(rest) if mark == "_" and 0 < i < len(rest) - 1]


def connector_name_problem(tool: str, harness: str) -> str:
    """Check the spelling before requesting a single or batch decision. Never guess the app boundary or
    treat a listed name as an alias when spending a grant."""
    names, who = hook_names(tool, harness), HOOKS.get(harness, "")
    if not who:
        return ("names a connector's tool, and this command runs in no Claude Code or Codex session, whose hook's name for the "
                "call could be checked: run `synthesis sends batch` in the session that will send the batch")
    said = (f"it names that call {names[0]}, the name to write" if len(names) == 1 else
            f"it names a tool of the apps connector mcp__codex_apps__<app>__<tool>, so the name to write is one of "
            f"{', '.join(names[:-1])} or {names[-1]}: the one whose <app> is the app's own name, as Codex lists its namespace "
            "(mcp__codex_apps__<app>)" if names else
            "it names a connector's tool mcp__<server>__<tool>, and a tool of the apps connector mcp__codex_apps__<app>__<tool>"
            if harness == "codex" else "mcp__codex_apps__ is Codex's apps connector, which Claude Code has none of: write the "
            "name this session's own tool list gives")
    return "" if names == [tool] else f"names {tool}, a name {who}'s hook never gives a call: {said}"


def batch_digest(batch: dict) -> str:
    """SHA-256 of the batch's canonical JSON: every field, in a form its layout in the file does not change."""
    return hashlib.sha256(json.dumps(batch, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def batch_request(batch: dict, file: str) -> str:
    """File the request for a batch, carrying the batch itself (the hook opens it from the request, so the file no longer
    matters), and say what to show the principal."""
    from synthesis import approvals
    digest, count = batch_digest(batch), len(batch["entries"])
    if not approvals.IN_HOOK:
        reference = approvals.stage_send("send-batch", digest, batch)
        return f"Prepared {count} sends from {_shown(file)}, digest {digest}.\n" + _review_command(reference)
    summary = f"open batch {_shown(batch['batch'])}: {count} sends, digest {digest[:12]}, project {_shown(batch['project'])}"
    code = approvals.request("send-batch", digest, summary, carry={"batch": batch})
    return (f"Opening batch {digest[:12]} ({count} send{'s' if count != 1 else ''} from {_shown(file)}) lets each entry below go once, "
            f"exactly as written, within {MAX_HOURS} hours, from the session the principal types the code in. Show the principal "
            f"this whole list as it stands (each text quoted, every hidden character as its code) and ask them to type "
            f"{approvals.how(code)} to open exactly it; {APPLIED}." + (
                " Each Messenger or LinkedIn entry then goes as one browser_batch on a tab this session made with tabs_create and "
                "navigated to its conversation: a navigate to that address on the tab, on LinkedIn the script `synthesis sends "
                "composer-focus` prints, its words typed there (shift+Return for a line break), and last the page script `synthesis "
                "sends script --entry <digest prefix>:<its number>` prints, which sends only those words; a Return there, or a click "
                "with no summary or one that says it sends, waits for its own code."
                if any(e.get("channel") in ("messenger", "linkedin") for e in batch["entries"]) else "") + (
                f" An entry with a file then goes in three steps, on this code alone: ask its connector for a slot of its own ({SLOTS}, with "
                f"the file's name and size); run `{paths.home() / 'bin/synthesis'} sends upload <digest prefix>:<its number>:<the file ID>` "
                "alone on the line and outside the harness's sandbox, with no second code; make the call that prints. A slot that expired or "
                "failed is replaced by a new one." if any("file" in e for e in batch["entries"]) else "") + f"\n{batch_listing(batch, show=True)}")


def batch_listing(batch: dict, show: bool = False) -> str:
    """What the principal approves: the digest, the count and each entry's channel and recipient; with `show` (and in
    the hold), each entry's text in full, quoted with every hidden character as its code (a connector call's whole input)."""
    lines = [f"Batch {_shown(batch['batch'])} for project {_shown(batch['project'])}: {len(batch['entries'])} sends, digest "
             f"{batch_digest(batch)}"]
    for n, e in enumerate(batch["entries"], 1):
        if "tool" in e:
            to = ", ".join(f"{k} {_shown(e['input'][k])}" for k in ADDRESS_KEYS if k in e["input"]) or "recipients in its input"
            lines += [f"{n:>3}. {channel(e['tool'], e['input'])} by {e['tool']}: {to}" + (
                f"; with the file {_shown(e['file']['path'])}, {e['file']['bytes']:,} bytes, SHA-256 {e['file']['sha256']}" if "file" in e else "")]
        else:
            lines += [f"{n:>3}. {e['channel']} " + (f"by {e['service']} to chat {_shown(e['chat'])}, members "
                                                    f"{', '.join(map(_shown, e['members']))}" if "members" in e else f"to {_shown(e['to'])}")]
        shown = _escaped(json.dumps(e["input"], ensure_ascii=False, indent=2, sort_keys=True)) if "tool" in e else _shown(e["text"])
        lines += ["\n".join("       " + line for line in shown.split("\n"))] if show else []
    return "\n".join(lines)


def _batch_file(digest: str):
    return paths.approvals() / "sends" / "batches" / f"{digest}.json"


def _whole(data: dict, file) -> bool:
    """Batch state as its grant wrote it: its digest is its file's name and the hash of the batch it holds, its spent
    marks name its own entries, and it lasts at most 12 hours from its grant. Anything else (edited, extended, another
    shape, unreadable) is no batch, and its sends fall back to the code per call."""
    try:
        batch = checked({k: data[k] for k in ("batch", "project", "entries")})
        return (batch_digest(batch) == data["digest"] == file.stem and isinstance(data["spent"], dict)
                and set(data["spent"]) <= {str(i) for i in range(len(batch["entries"]))}
                and all(isinstance(data[k], str) and data[k] for k in ("session", "code"))
                and float(data["asked"]) <= float(data["granted"]) and 0 <= float(data["until"]) - float(data["granted"]) <= MAX_HOURS * 3600)
    except (KeyError, TypeError, ValueError):
        return False


def batches() -> list:
    """The open batches: whole, granted, and neither past their 12 hours nor ended by a close mark."""
    found, closed = [], _closed()
    for file in sorted(_batch_file("").parent.glob("*.json")):
        data = paths.read_json(file)
        if _whole(data, file) and closed < float(data["granted"]) <= time.time() < float(data["until"]):
            found.append(data)
    return found


def open_batch(batch: dict, grant: dict, session_id: str) -> dict:
    """Copy a batch the principal granted into the sealed records, as the hook applies his code: its entries, digest and
    project, the grant's time, the session he typed the code in and the code (each spend finds them in that session's
    record again), and each entry's spent mark. A batch granted again keeps what it already sent; one whose earlier state
    cannot be read is refused, since which of its entries went cannot be told."""
    from synthesis import approvals
    digest, now = batch_digest(checked(batch)), time.time()
    file = _batch_file(digest)
    with approvals.alone():
        earlier = paths.read_json(file) if file.exists() else {"spent": {}}
        if file.exists() and not _whole(earlier, file):
            raise ValueError(f"an earlier grant of batch {digest[:12]} left state that cannot be read ({file}), so which of "
                             "its entries went cannot be told: it is not opened again")
        typed = min(now, float(grant.get("at") or now))  # a spend needs the code typed in the last 12 hours (round 4's notes)
        data = {**batch, "digest": digest, "granted": now, "until": typed + MAX_HOURS * 3600, "spent": earlier["spent"], "slots": earlier.get("slots") or {},
                "session": session_id, "code": str(grant.get("code") or ""), "asked": float(grant.get("asked") or now)}
        paths.write_json(file, data)
        for old in file.parent.glob("*.json"):  # bounded: a batch's record outlives its 12 hours by a month
            if old != file and now - old.stat().st_mtime > 30 * 86400:
                old.unlink()
    return data


def describe_batch(data: dict) -> str:
    done = {int(i) for i in data["spent"]} | {i for d, i in _spends(net=True) if d == data["digest"]}  # the ledger's spends count too
    return (f"Batch {data['digest'][:12]} ({_shown(data['batch'])}, project {_shown(data['project'])}) open until "
            f"{time.strftime('%H:%M', time.localtime(data['until']))}: {len(data['entries']) - len(done)} of "
            f"{len(data['entries'])} entries left, each sent once as written; `synthesis sends close` ends it sooner.")


def _placed(data: dict, i: int) -> dict:
    """An entry as its call must be: a post with its file names the slot its bytes went into, and is no call's before they did."""
    entry, slot = data["entries"][i], (data.get("uploaded") or {}).get(str(i))
    return entry if "file" not in entry else {**entry, "input": {**entry["input"], "file_id": slot}} if slot else {**entry, "tool": ""}


def _mark(digest: str, key: str, name: str, value) -> None:
    """Note one thing in a batch's state, read again under the lock, so a spend made meanwhile stays."""
    from synthesis import approvals
    with approvals.alone():
        data = paths.read_json(_batch_file(digest))
        data.setdefault(key, {})[name] = value
        paths.write_json(_batch_file(digest), data)


def _slot(entry: dict) -> tuple:
    """The tool an entry's connector gives a slot by, and the whole input that asks one for the file the entry binds."""
    return entry["tool"][:-len(SHARES)] + SLOTS, {"filename": os.path.basename(entry["file"]["path"]), "content_length": entry["file"]["bytes"]}


def _can_go(data: dict, i: int, session: dict | None) -> bool:
    """Whether an open batch's entry can still go: unsent in its state and the ledger, its code typed in this session's record."""
    return str(i) not in data["spent"] and (data["digest"], i) not in _spends(net=True) and _backed(data, session)


def _taken(slot: str, digest: str, entry: int) -> bool:
    """Whether a slot was used for another entry, of this batch or any other, ended ones too: two entries whose files share a
    name and a size would else put one's bytes under the other's post (A70's review)."""
    states = map(paths.read_json, _batch_file("").parent.glob("*.json"))
    return any((d.get("digest"), d["slots"][slot]) != (digest, entry) for d in states if slot in (d.get("slots") or {}))


def hand_over(reference: str, session: dict | None, after) -> str | None:
    """The hook's answer to `synthesis sends upload <digest prefix>:<entry>:<file ID>`, alone on its line. None: the bytes the
    principal approved with their post may go, within a minute, into the slot this session's own record shows the entry's
    connector gave for that file's name and size. Anything else says why nothing goes; the post stays the one spend."""
    from synthesis import guards
    named, origin = re.fullmatch(r"([0-9a-f]{8,64}):([1-9]\d?):(F[A-Z0-9]{6,20})", reference, re.ASCII), _send_context(session)
    data = next((d for d in batches() if d["session"] == origin["session_id"] and d["digest"].startswith(named[1])), {}) if named and origin else {}
    i = int(named[2]) - 1 if data else 0
    entry = data["entries"][i] if data and i < len(data["entries"]) else {}
    if "file" not in entry or not _can_go(data, i, session):
        return ("Nothing was uploaded: this names no unsent entry with a file of a batch open in this chat. Name it as `synthesis sends "
                "status` and the listing do: <digest prefix>:<its number>:<the file ID its slot has>.")
    tool, asked = _slot(entry)
    if not guards.slot_address(origin["transcript_path"], tool, asked, named[3]):
        return (f"Nothing was uploaded: this chat's own record shows no answer of {tool} that gives the file ID {named[3]} for exactly "
                f"{json.dumps(asked)}. Call it with exactly that input in this chat itself, since a sub-agent's answer is in its own "
                "record, then run this line with the ID it gives.")
    if _taken(named[3], data["digest"], i):
        return f"Nothing was uploaded: the slot {named[3]} was used for another entry. Ask {tool} for one of this entry's own; the same code covers it."
    problem = _changed(entry["file"])
    if problem:
        return f"Nothing was uploaded: the entry {problem}. Restore that file, or show the principal the new one in a new batch."
    after(lambda: _mark(data["digest"], "goes", reference, {"at": time.time(), "entry": i, "slot": named[3], "record": origin["transcript_path"]}))
    return None


def _put(address: str, body: bytes, kind: str) -> None:
    """Post a file's bytes to a slot, following no redirect; ValueError where Slack did not take them. The address is the
    slot's secret, so nothing said here holds it."""
    import http.client
    import io
    import urllib.error
    import urllib.request
    from synthesis import judge

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_):
            return None
    ask = urllib.request.Request(address, data=io.BytesIO(body), method="POST", headers={"Content-Type": kind, "Content-Length": str(len(body))})
    try:
        with urllib.request.build_opener(Stay, urllib.request.HTTPSHandler(context=judge._tls())).open(ask, timeout=100) as answer:  # for each block
            code = answer.status
    except urllib.error.HTTPError as exc:
        code = exc.code
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError(f"the file did not go ({type(getattr(exc, 'reason', exc)).__name__}): run the line outside the harness's sandbox, "
                         "which may have no network, or once more where the connection broke") from None
    if code != 200:
        raise ValueError(f"Slack answered {code}, as it does for an expired slot or another size: ask for a new slot; the same code covers it")


def upload(reference: str) -> str:
    """Take the go the hook noted for this line, put the approved bytes into the slot and note it for the entry's call. The
    bytes are read once: what is compared with the approval is what is sent."""
    import mimetypes
    from synthesis import approvals, guards
    with approvals.alone():
        data = next((d for d in batches() if reference in (d.get("goes") or {})), {})
        go = data["goes"].pop(reference) if data else {"at": 0}
        late = not 0 <= time.time() - go["at"] < TICKET_SECONDS
        taken = not late and _taken(go["slot"], data["digest"], go["entry"])  # two lines judged at once: the first to come here has it
        if data:
            data["slots"] = {**(data.get("slots") or {}), **({} if late or taken else {go["slot"]: go["entry"]})}
            paths.write_json(_batch_file(data["digest"]), data)
    if late:
        raise ValueError("the guard let no such upload go in the last minute: run this command alone on its line, in the chat that opened the batch")
    if taken:
        raise ValueError(f"the slot {go['slot']} was used for another entry: ask for one of this entry's own")
    entry = data["entries"][go["entry"]]
    (tool, asked), file = _slot(entry), entry["file"]
    with open(file["path"], "rb") as handle:
        body = handle.read(file["bytes"] + 1)
    if hashlib.sha256(body).hexdigest() != file["sha256"]:
        raise ValueError("the file changed since the principal approved it")
    _put(guards.slot_address(go["record"], tool, asked, go["slot"]), body, mimetypes.guess_type(asked["filename"])[0] or "application/octet-stream")
    _mark(data["digest"], "uploaded", str(go["entry"]), go["slot"])
    return (f"Uploaded {asked['filename']} ({len(body):,} bytes) into slot {go['slot']}. Nothing is shared yet: make this call, which goes "
            f"on the same code, then read the conversation and the file back.\n{entry['tool']}\n"
            f"{json.dumps({**entry['input'], 'file_id': go['slot']}, ensure_ascii=False, indent=2)}")


def unplaced(tool: str, given: dict, session: dict | None) -> str:
    """What an unsent entry of this session's open batch still needs before this call of its post: the upload into the slot the
    call names, where that is the entry's own; else the slot its file is in, or a slot first. "" where no entry is this post."""
    from synthesis import guards
    me, words, ident = _send_context(session), {k: v for k, v in given.items() if k != "file_id"}, str(given.get("file_id"))
    said, lead, tail = "", "The principal has approved this post, and its file is not in that slot yet: ", ". No step needs a new code."
    for d, i, e in ((d, i, e) for d in batches() if me and d["session"] == me["session_id"] for i, e in enumerate(d["entries"])):
        if "file" not in e or e["tool"] != tool or not _same(e["input"], words) or not _can_go(d, i, session):
            continue
        (maker, asked), placed = _slot(e), (d.get("uploaded") or {}).get(str(i))
        line = f"run `{paths.home() / 'bin/synthesis'} sends upload {d['digest'][:12]}:{i + 1}:"
        then = "` alone on its line, outside the harness's sandbox, then make the call it prints"
        if guards.slot_address(me["transcript_path"], maker, asked, ident) and not _taken(ident, d["digest"], i):
            return f"{lead}{line}{ident}{then}{tail}"
        said = said or (f"make this call with the slot its file is in, {placed}" if placed else
                        f"call {maker} with exactly {json.dumps(asked)}, then {line}<the file ID it gives>{then}")
    return said and lead + said + tail


def batch_spend(match, session: dict | None = None, spend: bool = True, after=None) -> str:
    """The first unspent entry `match` accepts, of an open batch this session's granted command opened, as the ledger
    names it (batch:<digest prefix>:<index>), marked spent unless `spend` is false; "" for none. Each time, the session's
    own record must show the principal typing the batch's code (state alone is never a grant), and an entry the spends
    ledger holds is spent whatever its state says (the review of 5.23.0). The caller holds approvals.alone(). The spend is
    written at once, and `after` (the guard's `_after`) is given its undo, so a call then held gives the entry back
    (review round 7, #3); a call left with no answer keeps it."""
    me, ledger = str((session or {}).get("session_id") or ""), None  # the session the guard is told, never the environment's
    live = batches() if me else []
    if not live or not _send_context(session):
        return ""
    for data in live:
        for i, entry in enumerate(data["entries"] if data["session"] == me else []):
            if str(i) in data["spent"] or not match(_placed(data, i)):
                continue
            ledger = _spends(net=True) if ledger is None else ledger
            if (data["digest"], i) in ledger or not _backed(data, session):
                continue
            if spend:
                from synthesis import approvals
                if approvals.previewing():
                    raise ValueError("An approved batch already covers this action. Check its receipt before proceeding.")
                mark = os.urandom(8).hex()
                with _spends_file().open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps({"digest": data["digest"], "entry": i, "at": time.time(), "session": me, "mark": mark}) + "\n")
                data["spent"][str(i)] = {"at": time.time(), "session": me, "mark": mark}
                paths.write_json(_batch_file(data["digest"]), data)
                if after:
                    after(undo=lambda digest=data["digest"], i=i, mark=mark: batch_unspend(digest, i, mark))
            return f"batch:{data['digest'][:12]}:{i}"
    return ""


def batch_unspend(digest: str, entry: int, mark: str) -> None:
    """Give back an entry whose call was held: an "undone" line in the spends ledger, and the batch's spent mark taken back
    while it is still that spend's."""
    with _spends_file().open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"undone": mark, "digest": digest, "entry": entry, "at": time.time()}) + "\n")
    data = paths.read_json(_batch_file(digest))
    if isinstance(data.get("spent"), dict) and (data["spent"].get(str(entry)) or {}).get("mark") == mark:
        data["spent"].pop(str(entry))
        paths.write_json(_batch_file(digest), data)


def _spends_file():
    return paths.approvals() / "sends" / "batch-spends.jsonl"


def _spends(net: bool = False) -> set:
    """(digest, entry) of every spend the append-only ledger holds, each state's spent marks yielding to it; with `net`, less
    a spend an "undone" line gave back (its call held), as a spend is decided."""
    rows = []
    for line in _spends_file().read_text(encoding="utf-8").splitlines() if _spends_file().is_file() else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    undone = {row.get("undone") for row in rows if isinstance(row, dict) and row.get("undone")}
    found = set()
    for row in rows:
        try:
            if not row.get("undone") and not (net and row.get("mark") and row["mark"] in undone):
                found.add((str(row["digest"]), int(row["entry"])))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return found


def _requests_file():
    return paths.approvals() / "sends" / "batch-requests.jsonl"


def filed(digest: str, code: str, at: float) -> None:
    """The hook's record that this code was filed for this batch's digest at `at`, written as it applies the code: what
    ties them at each spend, which batch state alone never does."""
    _requests_file().parent.mkdir(parents=True, exist_ok=True)
    with _requests_file().open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"digest": digest, "code": code, "at": at}) + "\n")


# The messages sender's session (the third round, #5): it named its own (`--session`), and a link or runpy kept another
# session's name. Now each run of the sender a command the guard lets through makes (its program resolved as the write
# rules resolve one) files a ticket for the session its hook names, bound to that run: the sender's real file, its
# arguments and its real folder. The sender's own guard call hands over its run and takes only a ticket of the same
# run filed in the last minute (round 4, #6, #11 and #12: any command naming the file filed one, any run took it, and a
# line of two sends had one); a run the guard did not see, or one two sessions' tickets fit, finds none.
TICKET_SECONDS = 60


def _ticket_file(name: str):
    return paths.approvals() / "sends" / "sender" / f"{name}.json"


def _run_key(run) -> str:
    """The digest of a sender's run: its file and folder as the file system resolves them, and its arguments."""
    try:
        return hashlib.sha256(json.dumps([os.path.realpath(str(run["program"])), [str(a) for a in run["argv"]],
                                          os.path.realpath(str(run["cwd"]))]).encode("utf-8")).hexdigest()
    except (KeyError, TypeError):
        return ""


# Round 5, #4: a ticket filed for a run that never ran (`false && python3 messages_send.py ...`) was taken by an identical
# run the guard never saw (another session's runpy). A ticket now names the harness whose hook filed it (its nearest
# ancestor that is no shell, interpreter or the hook's launcher) and the command line its run's process shows; only a
# process of that harness whose own command line, as the system shows it, ends so takes it.
NOT_HARNESS = LazyPattern(r"-?(?:sh|bash|zsh|dash|fish|ksh|tcsh|csh)|env|python[\d.]*|synthesis-hook", re.I)
SHARED = LazyPattern(r"login|sshd.*|tmux.*|screen|launchd|systemd|init|Terminal|iTerm2?|Code( Helper.*)?|gnome-terminal.*|konsole|xterm"
                    r"|alacritty|kitty|wezterm.*|ghostty", re.I)  # above every program a terminal, a remote login or a multiplexer runs


def _table() -> dict:
    """{pid: (parent pid, start, name)} of every process, as `ps` reports them; {} when it cannot say."""
    import subprocess  # here, not on every call's path
    try:
        shown = subprocess.run(["/bin/ps", "-A", "-o", "pid=,ppid=,lstart=,comm="], capture_output=True, text=True, timeout=10,
                               env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}).stdout  # the system's, whatever PATH finds first (round 6, #2)
    except (OSError, subprocess.SubprocessError):
        return {}
    rows = (row.split(None, 7) for row in shown.splitlines())
    return {int(r[0]): (int(r[1]), " ".join(r[2:7]), os.path.basename(r[7].strip())) for r in rows if len(r) == 8 and r[0].isdigit() and r[1].isdigit()}


def _ancestors() -> set:
    """{(pid, start)} of this process's ancestors."""
    table, found, pid = _table(), set(), os.getppid()
    while pid > 1 and pid in table and (pid, table[pid][1]) not in found:
        found, pid = found | {(pid, table[pid][1])}, table[pid][0]
    return found


def _harness() -> list:
    """[pid, start] of this process's nearest ancestor that is no shell, interpreter or the hook's launcher, when that is a
    harness of the session's own; [] when it is a process every program of a terminal shares (a login, a multiplexer), or
    there are shells alone up to the system's first process: then no ticket is filed and each send waits (review round 7,
    #2, as ruled: two sessions under one such process took each other's tickets)."""
    table, pid = _table(), os.getppid()
    while pid > 1 and pid in table:
        if not NOT_HARNESS.fullmatch(table[pid][2]):
            return [] if SHARED.fullmatch(table[pid][2]) else [pid, table[pid][1]]
        pid = table[pid][0]
    return []


def _own_line() -> str:
    """This process's command line as the system shows it: what a run puts in `sys.argv` changes nothing in it."""
    import subprocess
    try:
        return subprocess.run(["/bin/ps", "-o", "command=", "-p", str(os.getpid())], capture_output=True, text=True, timeout=10,
                              env={"PATH": "/usr/bin:/bin", "LC_ALL": "en_US.UTF-8"}).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def sender_ticket(session: dict | None, run: dict) -> None:
    from synthesis import approvals
    key = _run_key(run)
    if key:
        # An unverified run can share its program, arguments and process ancestor with a verified
        # one. Leave its presence visible so neither run can take the other one's authority.
        origin = _send_context(session)
        me = session.get("session_id") if isinstance(session, dict) else ""
        calendar = {}
        if (approvals.IN_HOOK and isinstance(session, dict) and isinstance(me, str) and re.fullmatch(r"[\w.-]+", me)
                and session.get("hook_event_name") == "PreToolUse"
                and not session.get("agent_id") and paths.harness(session) == "muse"
                and all(isinstance(session.get(k), str) and session[k] for k in ("tool_use_id", "tool_name"))):
            calendar = {k: session[k] for k in ("tool_use_id", "tool_name")}
        paths.write_json(_ticket_file(f"{key[:16]}-{os.urandom(6).hex()}"), {"at": time.time(), "context": origin,
                         "session": str(me or ""), "run": key,
                         "line": str(run.get("line") or ""), "harness": _harness(), **calendar})


def ticket(run: dict | None) -> dict | None:
    """The session of a ticket this run's command filed in the last minute, taken (one ticket, one run) by a process of the
    harness whose hook filed it whose own command line is that command's run; None for none, or when the fresh tickets
    this process may take name more than one session or Muse call. A Muse hook also binds its native call ID and tool
    name for the calendar check. The caller holds approvals.alone(); stale tickets go as they are passed."""
    key, fresh, mine = _run_key(run) if run else "", [], None
    for file in _ticket_file("x").parent.glob("*.json"):
        data = paths.read_json(file)
        if time.time() - float(data.get("at") or 0) > TICKET_SECONDS:
            file.unlink(missing_ok=True)
        elif key and data.get("run") == key:
            mine = mine or (_ancestors(), _own_line())
            if data.get("harness") and tuple(data["harness"]) in mine[0] and data.get("line") and mine[1].endswith(" " + str(data["line"])):
                fresh.append((file, data))
    if not fresh:
        return None
    file, first = fresh[0]
    fields = ("session", "context", "tool_use_id", "tool_name")
    if any(data.get(key) != first.get(key) for _, data in fresh for key in fields):
        return None
    me, origin = first.get("session"), first.get("context")
    context = {}
    if isinstance(me, str) and me and isinstance(origin, dict) and origin.get("session_id") == me:
        context = _send_context(_SenderContext(origin))
    file.unlink(missing_ok=True)
    if context:
        return _SenderContext(context)
    call, tool = first.get("tool_use_id"), first.get("tool_name")
    if isinstance(me, str) and me and isinstance(call, str) and call and isinstance(tool, str) and tool:
        return {"session_id": me, "tool_use_id": call, "tool_name": tool}
    return None


def _backed(data: dict, session: dict | None) -> bool:
    """Whether the principal typed this batch's code in the granting session's own record, after that code was first
    filed for this batch's digest (the request the hook recorded when it opened the batch), within its last 12 hours. A code typed for anything else
    backs nothing (the review of 5.24.0), and no line of the record stands in for the request: the agent writes those
    (its third round: its own sentence naming the digest and a code tied them; repeating both held a granted batch)."""
    from synthesis import approvals
    filed = []
    for line in _requests_file().read_text(encoding="utf-8").splitlines() if _requests_file().is_file() else []:
        try:
            row = json.loads(line)
            filed += [float(row["at"])] if (row["digest"], row["code"]) == (data["digest"], data["code"]) else []
        except (ValueError, KeyError, TypeError):
            continue
    try:
        record = session.get("transcript_path") if isinstance(session, _SenderContext) else approvals.transcript(session)
        return bool(filed and record) and approvals.typed(record, data["code"], max(min(filed), float(data["asked"]),
                                                                                    time.time() - MAX_HOURS * 3600), data["session"], session=session)
    except OSError:
        return False


def _plain(value):
    """A value with each string's line endings written one way: the one difference an entry overlooks."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value.replace("\r\n", "\n").replace("\r", "\n") if isinstance(value, str) else value


def _same(one, other) -> bool:
    """Equal as JSON after _plain: true is not 1, and 1 is not 1.0."""
    return json.dumps(_plain(one), sort_keys=True, ensure_ascii=False) == json.dumps(_plain(other), sort_keys=True, ensure_ascii=False)


def call_entry(entry: dict, tool: str, tool_input: dict) -> bool:
    """Whether a call is exactly this entry: a connector call by its tool and whole input; the messages sender's
    (messages_send.py asks the guard itself) as its own approval names it, `--to` (imessage_send) by the handle and text,
    `--members` (messages_send) by the sorted members, service, text and chat; a photo beside them is no entry's."""
    if "tool" in entry:
        return entry["tool"] == tool and _same(entry["input"], tool_input)
    wanted = ({"to": entry["to"], "text": entry["text"]} if "to" in entry else
              {"to": sorted(entry["members"]), "service": entry["service"], "text": entry["text"], "chat": entry["chat"]})
    return entry["channel"] == "messages" and tool == ("imessage_send" if "to" in entry else "messages_send") and _same(wanted, tool_input)


def send_script(entry: dict) -> str:
    """The page script that sends a browser entry: the shipped send script, holding the entry's conversation and the
    SHA-256 of its words (each line ending written as \\n), as `synthesis sends script` prints it and the guard compares it."""
    digest = hashlib.sha256(_plain(entry["text"]).encode("utf-8")).hexdigest()
    return SEND_SCRIPT.replace("__WANT__", json.dumps({"to": entry["to"], "digest": digest}))


# --- the ledger ---------------------------------------------------------------------------------


def log(chan: str, tool: str, summary: str, how: str, session: dict | None = None, check: dict | None = None) -> str:
    """One line per send the guard let through, for the daily plan's "On your behalf". Returns its mark (the day and
    its id), for `undo` when the call it belongs to is then held. `check` names where the send's own report will be (a
    browser send step's record and call), which the ledger reads for whether it sent."""
    import uuid
    from synthesis import approvals
    if approvals.previewing():
        raise ValueError("Check the active send authorization and receipt before proceeding. Nothing was sent.")
    day = time.strftime("%Y-%m-%d")
    entry = {"id": uuid.uuid4().hex, "at": time.time(), "channel": chan, "tool": tool, "summary": summary[:200], "how": how,
             "session": paths.session_id(session) if session else os.environ.get("SYNTHESIS_SESSION", ""), **({"check": check} if check else {})}
    target = paths.approvals() / "sends" / f"{day}.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return f"{day}/{entry['id']}"


def undo(mark: str) -> None:
    """A send counted at once (a window's planned send) whose call was then held: it did not go. The ledger only grows,
    so a line says so, and `ledger` leaves both out (review round 2 of the spend order, finding 1)."""
    _note(mark, "undone")


def _note(mark: str, how: str) -> None:
    """A line about the send `mark` names: "undone" (its call was held) or "settled" (its call was let through)."""
    day, _, ident = mark.partition("/")
    target = paths.approvals() / "sends" / f"{day}.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": time.time(), "how": how, "of": ident}) + "\n")


def _rows(day: str) -> list:
    target = paths.approvals() / "sends" / f"{day}.jsonl"
    return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line] if target.is_file() else []


def ledger(day: str) -> list:
    """The sends of a day that went: a send its call's hold undid is left out, and so are the lines about sends; a
    browser send step's line says whether its send script clicked (`sent`: true or false), from the script's own
    report in the session's record, or None while no report is there (round 4's notes: the line named a message the
    script then declined to send)."""
    rows = _rows(day)
    undone = {r.get("of") for r in rows if r.get("how") == "undone"}
    kept = [r for r in rows if r.get("how") not in ("undone", "settled") and not (r.get("id") and r["id"] in undone)]
    return [{**row, "sent": _reported(row["check"])} if isinstance(row.get("check"), dict) else row for row in kept]


def _reported(check: dict):
    """Whether the send script's report, in the result of the call `check` names (or the first after its time), says it
    sent; None when no report is there."""
    from synthesis import guards
    call, since = str(check.get("call") or ""), float(check.get("since") or 0)
    for line in guards._tail(str(check.get("record") or "")):
        if SEND_MARK not in line or (not call and guards._when(line) < since - 1):
            continue
        for kind, ident, _, text in guards._line_events(line):
            found = re.search(SEND_MARK + r'[^{}]*?\\*"sent\\*"\s*:\s*(true|false)', text) if kind == "result" and ident in (call or ident,) else None
            if found:
                return found[1] == "true"
    return None
