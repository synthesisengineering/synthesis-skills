"""Pre-tool guards (R3). Each returns None to allow, or a reason to block.

Guarded: sends (R3.1), the account a calendar or mail call acts as (R3.6),
deploys and their date rules (R3.2, R3.7), and destructive commands (R3.4).
These fail closed when their config can't be read or is malformed (R3.5).
"""

from __future__ import annotations

import _thread
import fnmatch
import itertools
import json
import math
import os
import re
import shlex
import time
from datetime import date, datetime, timedelta, timezone

from synthesis import approvals, paths


class _Pattern:
    """A regular expression compiled the first time a call uses it, not as the guard loads: a normal call uses few of
    them, and compiling every one as the module loaded was most of the hook's cost (the coordinator, 2026-11-16). Its
    first use keeps the compiled pattern's own methods, so each later call goes straight to them."""
    def __init__(self, pattern: str, flags: int = 0):
        self.pattern, self._flags = pattern, flags

    def __getattr__(self, name: str):  # only a name it does not hold yet
        compiled = re.compile(self.pattern, self._flags)
        vars(self).update((n, getattr(compiled, n)) for n in ("search", "match", "fullmatch", "finditer", "findall", "sub", "subn", "split",
                                                                "flags", "groups", "groupindex"))
        return getattr(compiled, name)

DEFAULT_SEND_TOOLS = [
    "mcp__*slack*send_message*", "mcp__*slack*schedule_message*", "mcp__*gmail*send*",
    "mcp__*send_gmail_message*", "mcp__*draft_gmail_message*", "mcp__*create_draft*",
    "mcp__*send_email*", "mcp__*mail*send*", "mcp__*__reply", "mcp__*__forward",
    "mcp__*chat*send_message*", "mcp__*workspace*send_message*",
]
DEFAULT_DEPLOY_PATTERNS = [
    r"\bwrangler\s+(pages\s+)?deploy\b", r"\bvercel\b.*--prod\b", r"\bnetlify\s+deploy\b.*--prod\b",
    r"\bfirebase\s+deploy\b", r"\bnpm\s+publish\b", r"\btwine\s+upload\b", r"\bgh\s+release\s+create\b",
    r"\S*publish_sheet\.py\b",  # the action sheet's upload; free only to a host in sheet_hosts (_sheet_host)
    r"\S*publish_drive\.py\b",  # the knowledge base's Drive copy: a script's own upload is not in the command's text
]
SHEET_SCRIPT = os.path.join("skills", "synthesis-action-sheet", "scripts", "publish_sheet.py")
SEPARATORS = _Pattern(r"\s*(?:&&|\|\||;|\||\n)\s*")
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--super-prefix", "--attr-source"}

# --- sends (R3.1) -------------------------------------------------------------------------------
# The approval binds the whole call (recipients, subject, thread headers, every body part and attachment) and is
# keyed by its digest, so sessions composing at once never share a slot (2026-09-02). Before an approval is asked
# for, the text must pass the register scan and the format rules: email is HTML with no break inside a paragraph
# and no markdown (2026-09-23), no text a person reads breaks a paragraph, a persona signature is a link
# (2026-08-30), threading headers carry literal Message-IDs (2026-08-20, 2026-08-28), and someone the call
# identifies who goes by another name is called by it, not by their official first name (2026-10-13).

EMAIL_TOOLS = frozenset({"send_gmail_message", "draft_gmail_message", "create_draft", "update_draft",
                         "send_email", "reply", "forward"})
HTML_FIELDS = frozenset({"htmlBody", "html_body", "bodyHtml", "body_html", "html"})
BODY_FIELDS = frozenset({"body", "message", "text", "content", "forwardText", "textBody", "text_body",
                         "bodyText", "plain_text", "plainText", "message_text"})
THREAD_HEADERS = ("in_reply_to", "references", "inReplyTo", "in_reply_to_id")
# Fields that never render a link: an RSVP's comment reaches the organizer as plain text, so a signature there
# names its domain in words (2026-10-22: a declined invitation could not carry its signed note).
PLAIN_FIELDS = frozenset({"rsvp_comment", "responseComment"})
# The workspace connector's mail tools read an attachment given as a path from the connector's own disk, and only
# from its attachment folder and the folders ALLOWED_FILE_DIRS names, where its start script names the outbox. A
# file elsewhere was refused after the send was approved; beside one it could read, the mail went without it (2026-11-12).
# The guard counts the outbox and the connector's default attachment folder and nothing its own process has in
# ALLOWED_FILE_DIRS: that is the session's setting, and a connector a supervisor started carries its own.
# What counts as attached is what its source (2.1.0) reads: the entry's `url`, else the file at its `path`, else base64
# `content` with a `filename`, an entry it cannot read that way being left out (gmail_tools._prepare_gmail_message);
# and from no folder a file whose name or folder marks secrets (core.utils.validate_file_path, copied here).
# Five Drive tools read a local file under the same rule: `file_path`, a path or a file:// URL, for update_drive_file
# and the three imports (drive_helpers._resolve_import_media); `fileUrl`, when it is a file:// URL, for
# create_drive_file. Their `file_url`, and any other `fileUrl`, is fetched over http or https and is no file here.
FILE_MAIL_TOOLS = frozenset({"send_gmail_message", "draft_gmail_message"})
FILE_DRIVE_TOOLS = {"update_drive_file": "file_path", "import_to_google_doc": "file_path", "import_to_google_sheets": "file_path",
                    "import_to_google_slides": "file_path", "create_drive_file": "fileUrl"}
ENTRY_KEYS = ("url", "path", "content", "filename", "mime_type", "content_id")  # the first three are where it reads from
CONTROL = _Pattern(r"[\x00-\x1f\x7f-\x9f]")  # it takes line breaks and NULs out of a filename and fails on others
CONTENT_ID = _Pattern(r"[A-Za-z0-9][A-Za-z0-9._+\-@]*")  # gmail_tools.CONTENT_ID_SAFE_RE, the `content_id` it takes
SECRET_NAMES = frozenset({".credentials", ".credentials.json", "credentials.json", "client_secret.json", "client_secrets.json",
                          "service_account.json", "service-account.json", ".npmrc", ".pypirc", ".netrc", ".git-credentials"})
SECRET_FOLDERS = ("/proc", "/sys", "/dev", "/etc/shadow", "/etc/passwd", "/private/etc/shadow", "/private/etc/passwd",
                  "~/.kube", "~/.gnupg", "~/.config/gcloud")
HTML_TAGS = frozenset({"p", "div", "span", "a", "em", "strong", "b", "i", "u", "ul", "ol", "li", "blockquote",
                       "html", "body", "br"})
LOOKS_HTML = _Pattern(r"</?(?:p|div|span|br|a|b|i|em|strong|u|ul|ol|li|blockquote|html|body|table|img|pre|h[1-6])"
                        r"(?:\s[^<>]*)?/?>", re.I)
MARKDOWN = _Pattern(r"\]\(\s*(?:https?|mailto):|\*\*[^*\n]+\*\*|^#{1,6} \S", re.M)
LINKED = _Pattern(r"href\s*=\s*(?:\"[^\"]*\"|'[^']*')|<(?:https?|mailto):[^>|\s]*(?:\|[^>]*)?>"
                    r"|\]\((?:https?|mailto):[^)]*\)")
BLOCK_START = _Pattern(r"\s*(?:[-*•+]\s|\d+[.)]\s|>|\|)")


def is_send_tool(tool: str, config: dict) -> bool:
    from synthesis import sends
    return sends.matches(tool, DEFAULT_SEND_TOOLS + list(config.get("send_tools", [])))  # as every harness names it (A15)


def _strings(value, key: str = "", leave: frozenset = frozenset()):
    """(field, text) for every populated string in a call, nested parts included, and none under a field in `leave`.
    Attachment payloads are bound by the approval digest but are not prose to scan."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k not in ("attachments", "attachment") and k not in leave:
                yield from _strings(v, k, leave)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v, key, leave)
    elif isinstance(value, str) and value.strip():
        yield key, value


def _rendered(markup: str, breaks_ok: bool) -> tuple[str, str, list[str]]:
    """The text an HTML part shows (entities decoded, tags gone); that text followed by its link targets, which
    rules read, so a branding link counts as branding and no phrase is split (2026-10-13); and what in it email
    must not carry."""
    from html.parser import HTMLParser
    from urllib.parse import urlsplit
    text, links, problems, stack, blocks = [], [], [], [], ("p", "div", "li", "blockquote")

    def start(tag, attrs, closed=False):
        problems.extend([f"unsupported HTML element <{tag}>"] if tag not in HTML_TAGS else [])
        problems.extend(["a <br> breaks a paragraph; start a new <p> instead"] if tag == "br" and not breaks_ok else [])
        for name, value in attrs:
            if name not in ("href", "title", "lang", "dir"):
                problems.append(f"unsupported HTML attribute {name}")
            elif name == "href" and urlsplit((value or "").strip()).scheme.lower() not in ("https", "http", "mailto"):
                problems.append("an HTML link must be https, http or mailto")
        text.append("\n\n" if tag in blocks else "\n" if tag == "br" else "")
        stack.extend([tag] if tag != "br" and not closed else [])
        links.extend(v for n, v in attrs if n == "href" and v)

    def end(tag):
        if tag != "br":
            if stack and stack[-1] == tag:
                stack.pop()
            else:
                problems.append("unbalanced HTML")
            text.append("\n\n" if tag in blocks else "")

    reader = HTMLParser(convert_charrefs=True)
    reader.handle_starttag, reader.handle_endtag = start, end
    reader.handle_startendtag = lambda tag, attrs: start(tag, attrs, closed=True)
    reader.handle_data = lambda data: text.append(re.sub(r"\s+", " ", data))
    reader.handle_comment = lambda data: problems.append("HTML comments are not allowed in outgoing prose")
    reader.feed(markup)
    reader.close()
    shown = "".join(text).strip()
    return shown, "\n\n".join([shown] + links), problems + (["unclosed HTML element"] if stack else [])


def broken_paragraph(text: str) -> bool:
    """True when a line break falls inside a paragraph. Blank lines separate paragraphs; a list
    item, quote or table row starts its own line, and fenced code keeps its lines."""
    fenced, previous = False, False
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.strip().startswith("```"):
            fenced, previous = not fenced, False
        elif fenced or not line.strip():
            previous = False
        elif previous and not BLOCK_START.match(line):
            return True
        else:
            previous = True
    return False


def _is_email(tool: str, tool_input: dict) -> bool:
    name = tool.rsplit("__", 1)[-1]
    return name in EMAIL_TOOLS or (name == "send_message" and any(
        k in tool_input for k in ("to", "cc", "bcc", "subject", "htmlBody", "body_format")))


# 2026-11-12: a connector tested on a laptop behind a quick tunnel was handed to two colleagues in direct messages that
# carried the tunnel's address. One relied on it, and a restart of the laptop's app took the address away for good.
TUNNELS = (".trycloudflare.com", ".ngrok.io", ".ngrok.app", ".ngrok.dev", ".ngrok.pizza", ".ngrok-free.app", ".ngrok-free.dev",
           ".ngrok-free.pizza", ".loca.lt", ".localtunnel.me", ".serveo.net", ".serveousercontent.com", ".localhost.run",
           ".lhr.life", ".lhr.rocks", ".pinggy.io", ".pinggy.link", ".pinggy-free.link", ".devtunnels.ms", ".app.github.dev",
           ".ts.net", ".tunnelmole.net", ".bore.pub", ".loophole.site")
# The knowledge-base connector refuses to start on the same services (its TEMPORARY_HOSTS); a test holds the two equal.
HOSTNAME = _Pattern(r"(?<![\w.@-])(?:[a-z0-9-]+\.)+[a-z][a-z0-9-]*(?![\w-])")
NAMED = _Pattern(rf"({HOSTNAME.pattern})(?::(\d{{1,5}})(?!\w))?")  # a name and its port, if it has one
_HOST = r"(localhost|[a-z0-9-]+(?:\.[a-z0-9-]+)*\.local(?:host)?|\d{1,3}(?:\.\d{1,3}){3}|\[[0-9a-f:.]+(?:%[\w.-]+)?\])"
# A host is read whole: after any scheme or where a bare one starts, to where its name ends, then its port. A public
# name that only begins like a local one (localhost.example.org, 10.2.3.4.example.org) is no match (2026-11-12). The
# host of a file:// URL names this disk, as a connector takes a local file: file://localhost/<path> is no address.
LOCAL = _Pattern(rf"(?:(?<!file)(://)|(?<![\w.@-])){_HOST}(?![\w-]|\.[\w-])\.?(?::(\d+)(?!\w))?")
NEAR = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7")  # the private ranges, the shared one
# (a carrier's, and a tailnet's addresses: the knowledge-base connector refuses it too) and IPv6's unique-local one
FILED = _Pattern(r"(?:^|\.)(?:config|conf|cfg|cnf|ini|env|rc|settings|properties|json|ya?ml|toml|makefile|dockerfile)\.local$")


def _only_here(m, low: str) -> str:
    """The address one match of LOCAL spells, host and port, when only this machine or its network answers it: a local
    name or a private or link-local address written as an address (after any scheme but file://, or with a port of one
    to five digits), a loopback or any-interface address however written, and a bracketed IPv6 one that is any of
    these or unique-local, however written. "" for any other, and for a file's name with its line number: a name ending
    in .local with no scheme before it that is a configuration file's (config.local:7), follows a path
    (src/app.local:42) or has a column after its line (notes.local:17:3). A dotfile (.env.local:12) and a name that
    goes on (settings.local.json:3) are no match at all. An IP address with no scheme, no `//` and no port before a
    prefix length (/0 to /32, to /128 for a bracketed IPv6 one) names a range (10.0.0.0/8, [fd00::]/8): ""."""
    import ipaddress
    (scheme, host, port), at = m.groups(), m.start(2)
    shown, told = host + (":" + port if port else ""), bool(scheme) or bool(port) and len(port) < 6
    if host[-1].isalpha():
        filed = host.endswith(".local") and not scheme and bool(
            FILED.search(host) or low[at - 1:at] in ("/", "\\") and low[max(at - 2, 0):at] != "//"
            or re.match(r":\d", low[m.end():m.end() + 2]))
        return shown if told and not filed else ""
    ranged = re.match(r"/(\d{1,3})(?![\w/]|\.\w)", low[m.end():])  # past it, only what ends a word
    if ranged and not (scheme or port or low[max(at - 2, 0):at] == "//") and int(ranged[1]) <= (128 if host[0] == "[" else 32):
        return ""
    try:
        ip = ipaddress.ip_address(host.strip("[]").split("%")[0])  # past a zone: fe80::12%en0
    except ValueError:
        return ""
    ip = getattr(ip, "ipv4_mapped", None) or ip  # ::ffff:10.0.0.1 is 10.0.0.1
    near = ip.is_link_local or any(ip in ipaddress.ip_network(net) for net in NEAR)
    return shown if ip.is_loopback or ip.is_unspecified or near and (told or host[0] == "[") else ""


def _here(host: str) -> bool:
    """Whether only this machine or its network answers a host as a URL gives it (an IPv6 one in brackets, with a port
    or none): `_only_here`, read as if a scheme stood before it."""
    m = LOCAL.fullmatch("://" + host)
    return bool(m and _only_here(m, m.string))


def _carried(name: str) -> str:
    """The address a wildcard-DNS name carries, as nip.io and sslip.io read it; "" for none. Four numbers joined by dots
    or by dashes, or eight hex digits, after the start, a dot or a dash (www.10.0.0.5.nip.io, app-10-0-0-5.sslip.io,
    0a000005.nip.io), or an IPv6 address with dashes for its colons as a label of its own (--1.sslip.io is [::1])."""
    import ipaddress
    four = re.fullmatch(r"(?:.*[.-])?(?:(\d{1,3}([.-])\d{1,3}\2\d{1,3}\2\d{1,3})|([0-9a-f]{8}))\.(?:nip|sslip)\.io", name)
    six = re.fullmatch(r"(?:.*\.)?([0-9a-f]{0,4}(?:-[0-9a-f]{0,4}){2,7})\.(?:nip|sslip)\.io", name)
    try:
        if four:
            return four[1].replace("-", ".") if four[1] else str(ipaddress.IPv4Address(int(four[3], 16)))
        return f"[{ipaddress.IPv6Address(six[1].replace('-', ':'))}]" if six else ""
    except ValueError:
        return ""


def temporary_addresses(texts: list, config: dict):
    """The addresses in these words that can change, or that only this machine or its network answers: a quick tunnel's
    host (a subdomain of a tunnel service, or a host the config names and its subdomains), a tunnel service's own host
    with a port (bore.pub:41234, as bore hands one out; its bare name and its documentation are none) and, unless
    `local` is false, a local name or a private address written with a scheme or a port, a loopback address however
    written (`_only_here`), and a wildcard-DNS name that carries a private or loopback address however written
    (`_carried`: 192.168.1.20.nip.io). A user and password before a host are read past and never shown. A string when the setting
    cannot be read. {"temporary_addresses": {"hosts": ["<more>"], "local": true}}; no key, no rule, and a key that is
    there and null is a setting that cannot be read."""
    if "temporary_addresses" not in config:
        return []
    rule = config["temporary_addresses"]
    more, local = (rule.get("hosts", []), rule.get("local", True)) if isinstance(rule, dict) else (None, None)
    if not isinstance(more, list) or not all(isinstance(h, str) and h.strip() for h in more) or not isinstance(local, bool):
        return ('temporary_addresses in the synthesis config needs an object, {} or one with "hosts" as a list of host names '
                'and "local" as true or false (either may be absent); sends are blocked until it is fixed')
    exact, own = {h.strip().lower().lstrip(".") for h in more}, {h.lstrip(".") for h in TUNNELS}
    ends, found = TUNNELS + tuple("." + h for h in exact), set()
    for low in (re.sub(r"://[^\s/?#]*@", "://", str(text).lower()) for text in texts):  # to the last @: a password may hold one
        for h, port in NAMED.findall(low):
            shown = h + (":" + port if port else "")
            found |= ({h} if h in exact or h.endswith(ends) else {shown} if port and h in own
                      else {shown} if local and _here(_carried(h)) else set())
        found |= {_only_here(m, low) for m in LOCAL.finditer(low)} - {""} if local else set()
    return sorted(found)


def message_problems(tool: str, tool_input: dict, config: dict, chans: set | None = None, session: dict | None = None) -> list[str]:
    """Why this outgoing message can't go as written, before anyone is asked to approve it. A register rule naming
    channels holds only there (2026-10-27: a line that fits scheduling went out on Jira answers). An address that can
    change is released only by the principal's approval of the address itself, which the message's own never is."""
    from synthesis import sends
    fmt, chans = config.get("message_format") or {}, chans or {sends.channel(tool, tool_input)}
    breaks_ok = (bool(fmt.get("allow_line_breaks_in_paragraphs")) or sends.matches(tool, sends.DOCUMENT_EDITS)  # a document's own
                 or tool.rsplit("__", 1)[-1] in DRIVE_PLACES)  # lines, a Drive file's too (review round 2 of 5.27.1, finding A)
    strings, html_format = list(_strings(tool_input)), tool_input.get("body_format") == "html"
    texts, html_parts, problems = [], [], []
    for key, text in strings:
        texts.append(text)
        if key in HTML_FIELDS or (html_format and key in BODY_FIELDS) or LOOKS_HTML.search(text):
            shown, with_links, markup = _rendered(text, breaks_ok)
            texts.append(with_links)  # markup and entities must not hide a banned phrase (2026-07-29)
            html_parts.append((key, shown, markup))
    held = temporary_addresses(texts, config)
    if isinstance(held, str):
        return [held]
    if held and not approvals.granted("temporary-address", held, session):
        code = approvals.request("temporary-address", held, "an address that can change, in a message: " + ", ".join(held)[:140])
        return [f"it holds an address that can change or that only this machine answers ({', '.join(held)}). Such an address "
                "is never given to anyone: what another person uses runs at a permanent address, on infrastructure that outlives "
                f"this machine. If the principal means to send exactly this (their own test), they type {approvals.how(code)} "
                "for the address itself; the message then still waits for its own approval"]
    for rule in config.get("forbidden_phrases", []):
        # Case-insensitive unless the rule says otherwise: a rule against a miscased brand
        # must not block the correctly cased one (2026-08-03).
        flags = 0 if rule.get("case_sensitive") else re.IGNORECASE
        if rule.get("channels") and not chans & set(rule["channels"]):
            continue
        if any(re.search(rule["pattern"], t, flags) for t in texts):
            return [f"message breaks the rule '{rule.get('name', rule['pattern'])}': {rule.get('why', 'see your voice rules')}"]
    for key in THREAD_HEADERS:
        value = str(tool_input.get(key) or "").strip()
        if re.search(r"&(?:lt|gt|amp|#\d+);", value):
            problems.append(f"{key} is HTML-escaped ({value[:60]}); a Message-ID takes literal angle brackets, <id@host>")
        elif value.count("<") != value.count(">"):
            problems.append(f"{key} has an unbalanced angle bracket ({value[:60]})")
    html_keys = {k for k, _, _ in html_parts}
    if _is_email(tool, tool_input):
        bodies = [(k, t) for k, t in strings if k in BODY_FIELDS | HTML_FIELDS]
        plain_ok = fmt.get("default_email_format") == "plain" or sends.matches(tool, fmt.get("plain_email_tools", []))
        if bodies and not (html_format or html_keys & HTML_FIELDS) and not plain_ok:
            problems.append("email goes out as HTML, never plain text (plain text is hard-wrapped on send): pass the "
                            "body as htmlBody, or body_format html, with each paragraph in <p>")
        if html_format and "body" in tool_input and "body" not in html_keys:
            problems.append("body_format is html but the body has no paragraph markup; wrap each paragraph in <p>")
        problems += [f"{key}: {m}" for key, _, markup in html_parts for m in markup]
        for key, text in bodies:
            shown = next((s for k, s, _ in html_parts if k == key), text)
            if MARKDOWN.search(shown):
                problems.append(f"{key}: markdown never renders in email; write links as <a href> and emphasis as <strong>")
            if key not in html_keys and not breaks_ok and broken_paragraph(text):
                problems.append(f"{key}: a line break falls inside a paragraph; join each paragraph onto one line")
    elif not breaks_ok:
        problems += [f"{k}: a line break falls inside a paragraph; join each paragraph onto one line, or separate "
                     "paragraphs with a blank line" for k, t in strings if k in BODY_FIELDS and k not in html_keys
                     and broken_paragraph(t)]
    signature, raw = config.get("signature") or {}, "\n".join(t for _, t in strings)
    rendered = "\n".join(t for _, t in _strings(tool_input, leave=UNSIGNED))
    if any(m and m in rendered for m in signature.get("markers", [])) and not sends.matches(  # iMessage and typed text carry no
            tool, ["imessage_send", "messages_send", "desktop_type"] + signature.get("plain_url_tools", [])):  # named link (A15)
        shown = LINKED.sub(" ", rendered)
        exposed = [d for d in signature.get("domains", []) if d and d in shown]
        if exposed:
            problems.append(f"the signature shows {', '.join(exposed)} as text; on a channel that renders links the "
                            "persona name itself must be the link")
    for person in config.get("preferred_names", []):  # only in a call carrying one of their identifiers (2026-10-13)
        official, preferred = person.get("official", ""), person.get("preferred", "")
        if official and any(i and str(i).lower() in raw.lower() for i in person.get("identifiers", [])) and any(
                k not in ADDRESSED and re.search(rf"\b{re.escape(official)}\b", t) for k, t in strings):
            problems.append(f"this message involves someone who goes by {preferred}; write {preferred}, not {official}")
    return problems + _unread_files(tool, tool_input)


def _unread_files(tool: str, tool_input: dict, bound: dict | None = None, whole: bool = True) -> list[str]:
    """Why a workspace-connector call would not attach or upload what it names, judged as the connector reads it. A
    file is judged as it reads one: the path whole (it resolves a relative one in its own folder and expands no
    `~`), links followed, letters as written, the file inside the outbox or the connector's default attachment
    folder, and not one it reads from nowhere. A Drive call gives the file's content once. Given `bound`, each file
    it would read goes into it under its real path with the hash of its bytes (of its first byte alone when not
    `whole`, which shows it can be read), and one that cannot be read is a problem."""
    name = tool.rsplit("__", 1)[-1]
    key, given = FILE_DRIVE_TOOLS.get(name), tool_input.get("attachments") if name in FILE_MAIL_TOOLS else None
    if not key and given is None:
        return []
    try:  # some clients send the list as its JSON text, which the connector reads too: a list's text and no other
        parsed = json.loads(given) if isinstance(given, str) else None
        given = parsed if isinstance(parsed, list) else given
    except ValueError:
        pass
    outbox, problems, until = paths.outbox(), [], time.monotonic() + HASH_SECONDS
    roots = tuple(os.path.realpath(os.path.expanduser(r)).rstrip(os.sep) + os.sep for r in (str(outbox), "~/.workspace-mcp/attachments"))
    rule = (": the mail connector takes an attachment only from its `url`, the file at its `path` or standard base64 "
            "`content` with a `filename`, so this one would not go as given. Give one of the three (a file by its full "
            f"path, staged in {outbox}) and file this send again")
    stage = f"copy the file into {outbox} (make the folder if it is missing), give that copy's full path "

    def fetched(url: str) -> str:
        """Why the mail connector would not attach a `url` as given (2.1.0: _resolve_url_attachments). Its own download
        link it reads from its disk, with no host or on one its settings name, which the guard cannot see; any other
        `url` it fetches over http or https from a named host, and in no other way, and from no host only this machine
        or its network answers (core.http_utils: it records the entry as failed and sends the mail without it)."""
        from urllib.parse import urlparse
        try:
            parsed = urlparse(url)
            parts, web = parsed.path.strip("/").split("/"), parsed.scheme in ("http", "https") and bool(parsed.hostname)
        except ValueError:
            parts, web = [], False
        if len(parts) == 2 and parts[0] == "attachments":
            return (f"gives the `url` {url}, which the mail connector reads as its own download link (`/attachments/<id>`, "
                    "on any host it may serve) from a file it saved on this disk, bytes an approval cannot bind: "
                    f"{stage}as the attachment's `path`, and file this send again")
        if web and (_here(parsed.netloc.rsplit("@", 1)[-1].lower()) or _here(_carried(parsed.hostname))):
            return (f"gives the `url` {url}, whose host only this machine or its network answers, and the mail connector "
                    "fetches from no such host: it would send the mail without it. For a file on this disk, "
                    f"{stage}as the attachment's `path`, and file this send again")
        try:  # it fetches from no address that is not global: a documentation or a reserved one too
            import ipaddress
            off = web and not ipaddress.ip_address(parsed.hostname.split("%")[0]).is_global
        except ValueError:
            off = False  # a name: where it leads is known only when it is looked up
        if off:
            return (f"gives the `url` {url}, whose host is not an address on the internet, and the mail connector fetches "
                    "from no such host: it would send the mail without it. Give a `url` on a public host, or for a file "
                    f"on this disk, {stage}as the attachment's `path`, and file this send again")
        return "" if web else (f"gives the `url` {url}, and the mail connector fetches a `url` only over http or https "
                               f"from a named host, so it would attach nothing: for a file on this disk, {stage}as the "
                               "attachment's `path`, and file this send again")

    def unread(file: str, what: str = "the attachment", who: str = "the mail connector",
               give: str = "as the attachment's `path`, and file this send again") -> str:
        if "\0" in file:  # it names no file, and a newer Python raises where such a path is resolved
            return f"{what} {file!r} holds a NUL character, which names no file: {stage}{give}"
        real = os.path.realpath(file)
        names = real.lower().split(os.sep)
        why = ("is not a full path" if not os.path.isabs(file) else "does not exist" if not os.path.exists(real)
               else "is not a file" if not os.path.isfile(real) else "")
        if not why and (names[-1] in SECRET_NAMES or any(n in (".env", ".ssh", ".aws") or n.startswith(".env.") for n in names)
                        or any((real + os.sep).startswith(os.path.expanduser(f) + os.sep) for f in SECRET_FOLDERS)):
            return (f"{what} {file} is one {who} never reads, whatever folder holds it, since its name "
                    "or a folder above it marks secrets (a .env, key or credentials file): leave it out and tell the principal")
        why = why or ("" if real.startswith(roots) else f"is outside the folders {who} reads")
        try:
            if not why and bound is not None:
                bound[real] = _sha256(real, until, whole)
        except (OSError, ValueError) as exc:
            return f"{what} {file} cannot be read ({exc.strerror or exc})"
        return why and f"{what} {file} {why}: {stage}{give}"

    named, remote = tool_input.get(key) if key else None, tool_input.get("file_url") if key == "file_path" else None
    twice = [k for k in ("content", "file_path", "file_url", "base64_content") if tool_input.get(k) is not None] if key == "file_path" else []
    if len(twice) > 1:
        problems.append(f"this call gives {' and '.join(f'`{k}`' for k in twice)}, and the connector takes exactly one source "
                        "for a file's content: give one and make this call again")
    if isinstance(named, str):
        from urllib.parse import unquote, urlparse
        give = f"as `{key}`" + (", after `file://`," if key == "fileUrl" else "") + " and make this call again"
        try:
            url = urlparse(named)  # a file:// URL is the path in it, percent-decoded, led by any host but localhost
        except ValueError as exc:  # the connector parses it the same way first, and fails the call
            problems.append(f"`{key}` {named} cannot be parsed as a path or a URL ({exc}), so the connector would refuse "
                            f"the call: give the staged file's full path {give}")
            url = None
        if url and url.scheme == "file":
            named = unquote(("//" + url.netloc if url.netloc.lower() not in ("", "localhost") else "") + url.path)
        if url and (url.scheme == "file" or key == "file_path"):
            problems.append(unread(named, "the file", "the connector", give))
    if isinstance(remote, str) and (remote.lower().startswith("file:") or os.path.isabs(remote)):
        problems.append(f"`file_url` is fetched over http or https, and {remote} is a file on this disk: copy the file into "
                        f"{outbox} (make the folder if it is missing), give that copy's full path as `file_path` and make "
                        "this call again")
    if given is not None and not isinstance(given, list):
        problems.append("`attachments` is neither a list of entries nor the JSON text of one, and the mail connector "
                        "refuses any other shape: give a list with one entry for each file and file this send again")
    for place, entry in enumerate(given if isinstance(given, list) else [], 1):
        if not isinstance(entry, dict):
            problems.append(f"attachment {place} is not an object{rule}")
            continue
        sources = [k for k in ENTRY_KEYS[:3] if (k in entry if k == "url" else entry.get(k))]  # a `url` key leads, even empty
        shown, cid = entry.get("filename"), entry.get("content_id")
        which = f"attachment {place}" + (f" ({shown})" if isinstance(shown, str) and shown and not CONTROL.search(shown) else "")
        unknown, url = ", ".join(f"`{k}`" for k in entry if k not in ENTRY_KEYS), entry.get("url")
        set_here = [f"`{k}`" for k in ("error", "_resolved_bytes") if k in entry]
        if set_here:
            problems.append(f"attachment {place} carries {' and '.join(set_here)}, which the mail connector sets on an entry "
                            "itself: it leaves out an entry that carries `error`, and takes `_resolved_bytes` before the "
                            "entry's own source. Remove it and file this send again")
        texts = [f"`{k}` {entry[k]!r}" for k in ("filename", "mime_type")
                 if entry.get(k) and not (isinstance(entry[k], str) and not CONTROL.search(entry[k]))]
        if texts:
            problems.append(f"attachment {place} gives {' and '.join(texts)} with a control character, or not as text: the "
                            "mail connector takes line breaks and NULs out of a filename, so it goes under another name than "
                            "the one shown, and leaves out an entry whose name or type is not text. Give each as plain text "
                            "and file this send again")
        if cid and (re.search(r"[\x00-\x1f\x7f]", str(cid)) or not CONTENT_ID.fullmatch(str(cid).strip().strip("<>").strip())):
            problems.append(f"attachment {place} gives the `content_id` {cid!r}, which the mail connector refuses, leaving the "
                            "entry out: it takes letters, digits, '.', '_', '+', '-' and '@', led by a letter or a digit, in "
                            "angle brackets or not. Give one such and file this send again")
        if sources == ["path"]:  # with no `filename` it sends a file under the name of the one its path leads to
            fault, file = unread(str(entry["path"])), str(entry["path"])
            real = "" if fault or entry.get("filename") else os.path.basename(os.path.realpath(file))
            problems.append(fault or real != os.path.basename(file) and real and (
                f"{which} is a link, {file}, to a file named {real}, and the mail connector sends a file it reaches "
                "through a link under the name of the file a link leads to, not the name shown here: give the name to "
                "show as its `filename`, or the file's own path as its `path`, and file this send again"))
        elif sources == ["url"] and isinstance(url, str) and url.strip():
            fault = fetched(url)
            problems.append(fault and f"{which} {fault}")
        elif len(sources) > 1:
            problems.append(f"{which} gives {' and '.join(f'`{s}`' for s in sources)}: the mail connector reads only the "
                            f"`{sources[0]}` of such an entry, empty or not, and never the rest; give one of them and file "
                            "this send again")
        else:
            fault = ("has none of `path`, `content` and `url`" + (f" ({unknown}: not read)" if unknown else "") if not sources
                     else "has an empty `url`" if sources == ["url"]
                     else "gives `content` with no `filename`" if not entry.get("filename")
                     else "" if _standard_base64(entry["content"]) else "gives `content` that is not standard base64")
            problems.append(fault and f"{which} {fault}{rule}")
    return [p for p in problems if p]


def _standard_base64(text) -> bool:
    """Whether the connector's decoder gives back the bytes this encodes. It skips every letter outside the standard
    alphabet, so URL-safe text or a `data:` prefix decodes to other bytes, or to nothing it can attach."""
    import base64
    try:
        return isinstance(text, str) and base64.b64decode("".join(text.split()), validate=True) is not None
    except ValueError:
        return False


HASH_SECONDS = 2.0  # of the 5 a pre-tool-use hook is given: a harness passes over a hook that runs past its time


def _sha256(file: str, until: float, whole: bool = True) -> str:
    """The hash of a file's bytes (of its first byte alone when not `whole`), read before `until`: a file that takes
    longer is one the guard cannot bind. A read on a stalled disk or mount blocks inside one call, past any check made
    between chunks, so the read runs in a daemon thread the guard stops waiting for at `until`, and the thread checks
    the limit again on its way out, an empty file's included. A read that never returns is left behind: the hook's
    process answers and exits without waiting for it."""
    import hashlib
    import threading
    late = TimeoutError(f"not within the {HASH_SECONDS:g} s the guard may spend reading the files a call names")
    done, out = threading.Event(), []

    def read() -> None:
        try:
            digest = hashlib.sha256()
            with open(file, "rb") as handle:
                for chunk in iter(lambda: handle.read(1 << 20), b"") if whole else [handle.read(1)]:
                    digest.update(chunk)
                    if time.monotonic() >= until:
                        break
            out.append(late if time.monotonic() >= until else digest.hexdigest())
        except Exception as exc:  # handed to the guard's thread, which says why the file cannot be read
            out.append(exc)
        finally:
            done.set()

    threading.Thread(target=read, name="synthesis-file-hash", daemon=True).start()
    if not done.wait(max(0.0, until - time.monotonic())):
        raise late
    if isinstance(out[0], Exception):
        raise out[0]
    return out[0]


EFFECTS: list = []  # (what to do if the call is let through, what to undo if it is held) for each record a decision makes
UNDER_HOOK = {"on": 0}  # the thread whose hook answers last and settles its call's records; a check entered elsewhere settles them
_DEPTH = [0, None]  # how deep in the guard's checks this process is, and the thread judging: only the first one entered settles
_JUDGING = _thread.allocate_lock()  # one thread judges at a time and a second waits: a call's records are its own
_PENDING: dict = {}  # a hook's thread: the records and grants of the call its check judged, kept for its answer
_SETTLING = [None]  # the thread settling a call's records, which no check of its own may enter meanwhile


def _after(commit=None, undo=None) -> None:
    """A record of a decision that stands only if the whole call is let through: the send ledger, the deploy brake, a
    grant voided by the code that released the call (review round 2 of the spend order, finding 1)."""
    EFFECTS.append((commit, undo))


def _void(kind: str, subject) -> None:
    """Void the other code's grant at once, inside the decision's lock, and put it back if the call is held."""
    removed = approvals.void(kind, subject)
    _after(undo=lambda: approvals.put_back(removed))


def _logged(*line) -> None:
    """A send's line in the ledger, written if the call is let through and marked undone if a later record of the same
    call cannot be written, which holds it (review round 4 of the spend order, finding 4)."""
    from synthesis import sends
    marks: list = []
    _after(lambda: marks.append(sends.log(*line)), lambda: [sends.undo(m) for m in marks])


def settle(allowed: bool, effects: list | None = None, spent: list | None = None) -> None:
    """The call is let through: write each record its decisions made and keep the grants it used spent. It is held:
    undo what was written ahead and give the grants back, since it ran nothing. Each record is its own: one that
    cannot be written does not stop the rest, and the first failure is raised after them; a call whose record cannot be
    written is held, so then its records are undone and its grants go back as well (review round 4, finding 4). With
    no records given, the ones the current check made."""
    if effects is None:
        effects, spent = list(EFFECTS), list(approvals.SPENT)
        EFFECTS.clear()
        approvals.SPENT.clear()
    failed: list = []

    def run(steps):
        for step in steps:
            try:
                if step:
                    step()
            except Exception as exc:
                failed.append(exc)
    if allowed:
        run(commit for commit, _ in effects)
    if failed or not allowed:
        run(undo for _, undo in reversed(effects))
        approvals.put_back(spent or [])
    if failed:
        raise failed[0]


def hook_answers() -> None:
    """This thread's call is the hook's: its records wait for the hook's answer. Records an earlier call of this thread
    left with no answer stand, since a harness given no answer may have let that call run."""
    if _thread.get_ident() in _PENDING:
        answered(True)
    UNDER_HOOK["on"] = _thread.get_ident()


def answered(allowed: bool) -> None:
    """The hook's answer: settle the records of the call its check judged, when that check entered the guard, and stop
    waiting for the hook. Another thread's records are its own (review round 5 of the spend order, finding 1). A check
    of this thread cut short in its own finally, before it handed its records over, left them with the guard: they are
    settled here, and the guard freed if that check still holds it, whichever records it left (review round 6, finding
    2; round 7, finding 1)."""
    me = _thread.get_ident()
    UNDER_HOOK["on"] = 0
    pending, held = _PENDING.pop(me, False), _DEPTH[1] == me and _JUDGING.locked()
    try:
        _SETTLING[0] = me
        if pending:
            settle(allowed, *pending)
        elif pending is None and (held or _JUDGING.acquire(False)):
            held = True
            settle(allowed)
    finally:
        _SETTLING[0] = None
        if held:
            _DEPTH[0], _DEPTH[1] = 0, None
            _JUDGING.release()


def _entry(judge):
    """A check that a caller may enter directly (the hook enters `check`; the local-messaging sender enters
    `check_send`): the first one entered starts the call's records afresh and settles them when it returns, held as
    well when it raises, or keeps them for the hook's answer (review round 3 of the spend order, finding 1). One thread
    judges at a time, a second waiting its turn, and the first one entered puts the depth and the lock back however it
    ends (review round 4, findings 2 and 3; round 5, finding 3). A check is never entered from a commit or an undo of
    the records being settled, nor by a thread inside the send lock, which a judging thread may wait for: either would
    wait on itself (review round 6, findings 1 and 3)."""
    def entered(*args, **kwargs):
        me = _thread.get_ident()
        first, acquired, verdict, decided = not (_DEPTH[0] and _DEPTH[1] == me), False, None, False
        if _SETTLING[0] == me or first and approvals._ALONE[1] == me:
            raise RuntimeError("the synthesis guard is not entered while it settles a call's records or inside the send lock")
        try:
            if first:
                acquired = _JUDGING.acquire()
                _DEPTH[1] = me
                if UNDER_HOOK["on"] == me:
                    _PENDING[me] = None  # entered: if its finally is cut short, the hook's answer settles what it left
                EFFECTS.clear()
                approvals.SPENT.clear()
                _CALL["homes"] = None  # its Claude homes are its own config's (`_homes`)
            _DEPTH[0] += 1
            verdict, decided = judge(*args, **kwargs), True
        finally:
            if not first:
                _DEPTH[0] -= 1
            elif acquired:
                try:
                    if UNDER_HOOK["on"] == me:  # the hook answers last: its call's records wait for it
                        _PENDING[me] = (list(EFFECTS), list(approvals.SPENT))
                        EFFECTS.clear()
                        approvals.SPENT.clear()
                    else:
                        _SETTLING[0] = me
                        settle(decided and verdict is None)
                finally:
                    _SETTLING[0] = None
                    _DEPTH[0], _DEPTH[1] = 0, None
                    _JUDGING.release()
        return verdict
    entered.__name__, entered.__qualname__, entered.__doc__, entered.__wrapped__ = judge.__name__, judge.__qualname__, judge.__doc__, judge
    entered.settles = True  # functools.wraps is not used: the hook's own path imports nothing it does not need
    return entered


def check_upload(tool: str, tool_input: dict) -> str | None:
    """A connector's call that asks for no code (since 5.26.1 one that reads no file from this disk: one that does is an
    upload, A14) is still refused here for a file it names that the connector would not read, as a send's is before its
    code, and for one it cannot read: its first byte is read, since no approval binds its bytes."""
    unread = _unread_files(tool, tool_input, {}, whole=False)
    return "This call can't go as written: " + "; ".join(unread) + "." if unread else None


@_entry
def check_send(tool: str, tool_input: dict, config: dict, session: dict | None = None, run: dict | None = None) -> str | None:
    """session: the hook payload, whose transcript shows who typed an approval (a shell's script passes none); run: the
    messages sender's own run (its file, its arguments, its folder), which takes the ticket its command filed. One
    send is judged at a time: the code that lets a message go spends its other code before an identical call is
    looked at."""
    with approvals.alone():
        return _judged_send(tool, tool_input, config, session, run)


def _judged_send(tool: str, tool_input: dict, config: dict, session: dict | None, run: dict | None = None) -> str | None:
    from synthesis import sends
    if tool in ("imessage_send", "messages_send"):  # the messages sender's: the session whose guard let it run, never one it names
        session = sends.ticket(run)
    files: dict = {}  # each file the connector will read, with the hash of its bytes: an approval of a path alone let
    # a copy replaced in the outbox after the principal's code go out in its place (as the iMessage sender binds a photo)
    problems = message_problems(tool, tool_input, config, session=session) or _unread_files(tool, tool_input, files)
    if problems:
        return "This message can't go out as written: " + "; ".join(problems[:6]) + "."
    for ref in _file_refs(tool_input):  # a file named by reference: its bytes bound as an attachment's (finding 5)
        try:
            files[os.path.realpath(ref)] = _sha256(ref, time.monotonic() + HASH_SECONDS)
        except (OSError, ValueError) as exc:
            return f"This call can't go as written: the file {ref} cannot be read ({exc})."
    subject, chan = {"tool": tool, "input": tool_input, **({"files": files} if files else {})}, sends.channel(tool, tool_input)
    summary = f"{tool}: " + " ".join(t for _, t in _strings(tool_input))[:160]
    others = _invited_today(tool, tool_input, config)  # a meeting on today has an approval of its own; no window covers it
    if isinstance(others, str):
        return others
    kind = "send-same-day" if others else "send"
    timed = _time_without_calendar([t for _, t in _strings(tool_input)], config, session) if to_a_person(tool, tool_input, config) else None
    if timed and timed.startswith("fresh_calendar"):
        return timed
    entry = None if files or others or _fetches(tool_input) else (lambda e: sends.call_entry(e, tool, tool_input))  # what
    # a batch may cover: nothing the connector fetches or reads when the call runs (a batch binds words, not what a path
    # or a url holds then), and no meeting on today
    if timed is not None and approvals.consume("send-time", subject, session):  # released as it is, by the code that says so
        _void("send", subject)  # one message, one release: a second copy asks again
        if entry:  # and a batch's entry for it is spent with it, given back if the call is held
            sends.batch_spend(entry, session, after=_after)
        _logged(chan, tool, summary, "approval", session)
        return None
    if timed:  # asked before any other code, and again when the approved call comes
        code = approvals.request("send-time", subject, f"{tool}, a time in its words and no calendar read: {summary[len(tool) + 2:][:100]}")
        return timed.replace("{code}", approvals.how(code))
    how = sends.batch_spend(entry, session, after=_after) if entry else ""  # after every check above, before the window
    if how:  # its records, as the other sends', stand only if the call is let through (review round 7, #3)
        _logged(chan, tool, summary, how, session)
        _void("send", subject)
        _void("send-time", subject)
        return None
    if not others and sends.covered(chan, [t for _, t in _strings(tool_input)], _project(session), config):
        mark = sends.log(chan, tool, summary, "window", session)  # counted at once, so no other call takes the same send
        _after(lambda: sends.settle(mark), lambda: sends.undo(mark))
        if timed is not None:
            _void("send-time", subject)
        return None
    if approvals.consume(kind, subject, session):
        _logged(chan, tool, summary, "approval", session)
        if timed is not None:
            _void("send-time", subject)
        return None
    text, upload = " ".join(t for _, t in _strings(tool_input)), _hands_over(tool, tool_input)  # A14: an upload is named as one
    handed = ((", ".join(dict.fromkeys([*_file_refs(tool_input), *(t for k, t in _strings(tool_input) if FETCHES.search(k))])) or "a file") + "".join(
        f" to {k} {t}" for k, t in _strings(tool_input) if k.lower().endswith("id") and not FETCHES.search(k)))[:200]
    code = approvals.request(kind, subject, f"{'SAME-DAY meeting' if others else tool}: {'uploads ' + handed if upload else text[:120]}")
    reshape = RESHAPE if _reshapes_calendar(tool, tool_input) else ""
    if upload and not others:
        return (f"This call uploads {handed} by {tool}, handing it to that tool's service. It needs the principal's approval of this "
                f"exact call: show them the file and where it goes, with this code, in one message, and ask them to type "
                f"{approvals.how(code)}. Then make this identical call again." + reshape + (" The approval covers each file as it "
                "is now: one changed before the call needs a new code." if files else ""))
    if others:
        what = (f"puts a meeting on today's date and invites {others} other{'' if others == 1 else 's'}" if others > 0
                else "moves a meeting to today's date (its guests are on the event, not in this call)")
        return (f"This {what}. A meeting is "
                "not added to today by an agent's choice, and a requester's timing is their preference: propose another day "
                "unless the principal asked for today. If they did, show them the exact event and ask them to type "
                f"{approvals.how(code)} for this same-day meeting. Then make this identical call again." + reshape)
    return ("Sending needs the principal's approval of this exact message. Show them the exact text and recipient with this code, "
            f"in one message, and ask them to type {approvals.how(code)}: it is their only approval, so ask them for no other "
            "go-ahead (2026-11-17). Then make this identical call again." + reshape
            + (" The approval covers each file the call has the connector read as it is now, so name those files to the "
               "principal too: one changed before the call needs a new code." if files else ""))


FETCHES = _Pattern(r"(?i)url|uri|link|path|file|attach|upload|download|media|image|photo|picture|video|audio|voice|blob"
                     r"|sticker|thumb|avatar")  # a key naming what a call fetches, reads or carries (a photo: 5.24.0's review)


def _fetches(value) -> bool:
    """Whether a call's input names, at any depth, something its connector fetches or reads when the call runs: a url,
    a path, an attachment (the review of 5.23.0: a mail's attachment fetched from a url hours after the batch was read)."""
    if isinstance(value, dict):  # a key that names, as `file_name` does, fetches nothing (review round 1 of 5.27.1, finding 3)
        return any(FETCHES.search(str(k)) and not str(k).lower().endswith("name") or _fetches(v) for k, v in value.items())
    return isinstance(value, list) and any(_fetches(v) for v in value)


# 2026-10-27: a series moved to a new hour brought back an occurrence canceled at the old hour, double-booked.
RESHAPE = (" This deletes an event or sets its time or recurrence: in the same message, list its occurrences from today"
           " through the next three, canceled and moved ones included, each checked against accepted meetings (a series'"
           " cancellations stay keyed to the old start time, so moving the series brings them back); prefer changing this"
           " and following occurrences over the whole series; after the write, read back today and every date it touched.")


def _reshapes_calendar(tool: str, tool_input: dict) -> bool:
    deletes = tool.endswith("delete_event") or str(tool_input.get("action", "")).lower() == "delete"
    timed = {"start", "end", "start_time", "end_time", "startTime", "endTime", "recurrence", "rrule"} & set(tool_input)
    return bool(re.search(r"(?:create|update|manage|delete|move)_event$", tool)) and (deletes or bool(timed))


# --- a message that names a time, and the calendar ----------------------------------------------
# 2026-11-12: a meeting request offered a time that a new invitation, arrived half an hour earlier, overlapped. The
# calendar was read when the message was drafted, and the draft then waited for its approval. The guard cannot know
# that a message proposes a meeting; it knows the words name a clock time, and when this session last read a
# calendar. Replayed over recorded messages (2026-11-13): of 451 distinct messages sent to people on 76 days, 143
# named a clock time, about six in ten of those were about when people meet, and 54 went with a calendar read in the
# ten minutes before.
CLOCK = _Pattern(r"(?i)(?:(?<![\w:=/.+#])(?:1[0-2]|0?[1-9])(?:[:.][0-5]\d)?\s?[ap]\.?m\.?(?:ish)?(?![a-z])"  # 3 pm, 3:30 p.m., 7.30 pm, and the 3pm of 2-3pm
                   r"|(?<![\w:=/.+#-])(?:(?:[01]?\d|2[0-3]):[0-5]\d(?:\s?[ap]\b|h\b)?(?![\w:])"  # 14:00, 3:30p, 14:00h; no part of 1:23:45, of a stamp, of an offset or of an address
                   r"|(?:[01]?\d|2[0-3])h[0-5]\d\b))")  # 15h30
CALENDAR_READ = _Pattern(r"(?:get|list|search|list[_-]all)[_-]events?$")
CALENDARS = _Pattern(r"calendar|gcal|caldav|__(?:google[_-])?workspace(?:[_-]mcp)?__")  # what says, in a tool's whole name, that its events are a calendar's
PERSON = ("email", "slack", "chat", "messages")  # the channels on which a message reaches a person
CARRIES = {"send", "reply", "forward", "draft", "drafts", "message", "messages", "dm"}  # what a tool's name says when it carries one


def to_a_person(tool: str, tool_input: dict, config: dict) -> bool:
    """Whether a call puts words in front of a person as a message: a call the guard takes for a send, whose own
    name says it sends, replies, forwards or drafts a message, on a channel of messages (mail, Slack, chat, texts)
    or on one the guard has no name for, as a connector whose server is named by an id is. A calendar write is none
    (an event states its own time, and the calendar rules judge it), and neither is a harness's own tool
    (`SendMessage` to an agent, a file for the principal), a ticket, a comment, a reaction, a share, a document or a
    page (2026-11-13, a review: each of those on a channel with no name had counted)."""
    from synthesis import sends
    short, own = tool.rsplit("__", 1)[-1], "__" not in tool and tool[:1].isupper()
    return (not own and not CALENDAR_WRITE.search(tool) and bool(CARRIES & set(sends._words(short)))
            and sends.channel(short, tool_input) in (*PERSON, "other") and _sends(tool, tool_input, config))


def _reads_calendar(name: str, reads: list) -> bool:
    """A tool that reads a calendar: one whose name ends as such a read does and says it is a calendar's (a
    workspace server's events are its calendar's), a free-busy query or a suggestion of times, or one the setting
    names by its whole name, a pattern over it, or its end. An error tracker's `search_events` is none."""
    from synthesis import sends
    short = name.rsplit("__", 1)[-1]
    return not CALENDAR_WRITE.search(short) and bool(  # a write is no read, whatever pattern names its server
        CALENDAR_READ.search(short) and CALENDARS.search(name.lower()) or short in ("query_freebusy", "suggest_time")
        or any(sends.matches(name, [known]) or known == short for known in reads))


def _calendar_reads(transcript: str, reads: list, muse: str = "", call: str = "") -> list | None:
    """(when, what its call asked for) for each read of a calendar this session made that came back and was no error, in
    its record's last 8 MB, newest first: in a Claude Code transcript a call and the time on its result; in a Codex
    rollout a call to an MCP tool, which Codex records, a script's and the model's own alike, as one `item_completed`
    event (`McpToolCall`) with its status and when it completed, of the rollout's own thread as its first line names it
    (R14's follow-up); in the record of the Muse session `muse`, its call and its tool's end, and None where that record
    holds no call `call` the session committed (`_muse_reads`, A45). [] where there is none or the record cannot be read.
    Each line is looked at once: the calls first, then the results that name one of them."""
    lines, calls, found = _tail(transcript), {}, []
    fixed = [max(re.split(r"[*?\[\]]", known), key=len) for known in reads]  # the longest stretch of an entry that is no pattern
    hints = ("event", "freebusy", "suggest_time", *fixed, *(f.rsplit("__", 1)[-1] for f in fixed)) if all(fixed) else ("",)  # an entry with none can name any tool
    if muse:  # a Muse record holds no line of the kinds read below
        lines, found = [], _muse_reads(lines, muse, reads, hints, call)
        if found is None:
            return None
    try:
        with open(transcript, encoding="utf-8") as handle:
            head = json.loads(handle.readline() or "{}")
    except (OSError, ValueError):
        head = {}
    own = str((head.get("payload") or {}).get("id") or "") if isinstance(head, dict) and head.get("type") == "session_meta" else ""
    for line in lines:
        if '"tool_use"' in line and any(hint in line for hint in hints):
            calls.update((call["id"], call.get("input")) for call in _blocks(line) if call.get("type") == "tool_use"
                         and isinstance(call.get("id"), str) and _reads_calendar(str(call.get("name") or ""), reads))
        if '"McpToolCall"' in line and any(hint in line for hint in hints):
            try:
                body = json.loads(line)["payload"]
                item, done = body["item"], float(body.get("completed_at_ms") or 0) / 1000
                result = item.get("result") if isinstance(item.get("result"), dict) else {}
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            found += [(done, item.get("arguments"))] if (
                item.get("type") == "McpToolCall" and item.get("status") == "completed" and not result.get("isError") and done
                and body.get("thread_id", own) == own and _reads_calendar(_mcp_name(str(item.get("server") or ""), str(item.get("tool") or "")), reads)) else []
    named = re.compile("|".join(map(re.escape, calls))) if calls else None
    for line in lines if named else []:
        if '"tool_result"' not in line or not named.search(line):
            continue
        try:
            entry = json.loads(line)
            came = [r for r in entry["message"]["content"] if isinstance(r, dict) and r.get("type") == "tool_result"
                    and r.get("tool_use_id") in calls and not r.get("is_error")]
            stamp = datetime.fromisoformat(str(entry.get("timestamp")).replace("Z", "+00:00"))
        except (ValueError, KeyError, TypeError):
            continue  # a line that is no record, or a result with no time on it, places nothing
        at = (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()  # a time with no zone is universal, as the harness writes it
        found += [(at, calls[r["tool_use_id"]]) for r in came] if not entry.get("isSidechain") else []
    return sorted((f for f in found if f[0] <= time.time() + 60), key=lambda f: -f[0])  # one dated ahead of the clock has not happened


MUSE_SESSION = _Pattern(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")  # a Muse session's id, which names its record's folder
MUSE_CALL = _Pattern(r'"call_id"\s*:\s*"([^"\\]+)"')  # the call the end of a Muse tool names


def _muse_record(sid: str) -> tuple:
    """(the Muse session `sid`'s own record, whether `sid` is a sub-agent's) (A45). Muse hands its hooks the session's id
    and no transcript (`transcript_path` is null), and keeps each session's record, however often it is resumed, at <its
    sessions folder>/<year>/<month>/<day it began>/<its id>/session.jsonl: the one such file, found by the id, where that
    path is its real one, in the sessions folder the hook's environment names (Muse's own) or, from a shell, the account's
    own home's, never one a command's environment names (A9). A sub-agent's record lies under its parent's folder, at
    <day>/<the parent's id>/subagent/<its id>/session.jsonl: an id found only there is a sub-agent's, whose record is not
    read. No record for an id of another shape, none or two such files, and a record reached through a link below the
    sessions folder (out of it, or into another session's folder)."""
    import glob
    if not MUSE_SESSION.fullmatch(sid):
        return "", False
    try:
        root = os.path.realpath(paths.transcript_roots()["muse"] if approvals.IN_HOOK else
                                paths.account_home() / ".local" / "share" / "muse" / "sessions")
    except KeyError:  # an account the user database does not know
        return "", False
    day = os.path.join(glob.escape(root), "[0-9]" * 4, "[0-9]" * 2, "[0-9]" * 2)
    found = glob.glob(os.path.join(day, sid, "session.jsonl"))
    record = found[0] if len(found) == 1 and os.path.realpath(found[0]) == found[0] and os.path.isfile(found[0]) else ""
    return record, not found and bool(glob.glob(os.path.join(day, "*", "subagent", sid, "session.jsonl")))


def _muse_reads(lines: list, own: str, reads: list, hints: tuple, call: str) -> list | None:
    """(when, what its call asked for) for each calendar read in the lines of the record of the Muse session `own` (A45),
    and None where they hold no committed call `call` of the session `own`: the call the guard judges, which Muse commits
    before its hook runs and the hook names (`tool_use_id`), so a read is this session's only for a call it made itself
    (a sub-agent's call is in its own record; review round 1). Muse 1.4.25 writes each line as an event naming its
    session as its stream (`{"kind": "session", "id": ...}`) and when it was recorded, in microseconds. A read is the
    model's call (`assistant_tool_calls_committed`: the call's id, the tool's name and its arguments as a JSON text) to a
    tool that reads a calendar (`_reads_calendar`), then the end of the tool Muse ran for it (`tool_batch.effect.terminal`,
    naming the call), both the session `own`'s, timed by when that end was recorded. It counts only where the tool ended
    `completed` with its task complete (`complete`, or a terminal `completed`): one that failed (Muse's `failed`, with its
    reason), timed out, was cancelled, whose task ended in an error, or that has not ended is none, and so is a call
    whose arguments are no object. A call's id is spent at its first end, and a later call that reuses it, of any tool,
    takes it over (review round 1: a failed read's id, reused by a shell call that ended later, counted as a read). Each
    line is looked at once."""
    asked, found, bound = {}, [], False

    def mine(line: str) -> tuple:  # (its kind, when, its payload) for a line of the session's own; ("", 0, {}) for any other
        try:
            entry = json.loads(line)
            stream, at, payload = entry["stream"], entry["recorded_at"], entry["payload"]
            ours = stream.get("kind") == "session" and stream.get("id") == own and type(at) is int and isinstance(payload, dict)
            when = at / 1e6 if ours else 0.0  # a time too large to read is a malformed line, as any other
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            return "", 0, {}
        return (entry.get("payload_type"), when, payload) if ours else ("", 0, {})
    for line in lines:
        if '"assistant_tool_calls_committed"' in line and (call and call in line or any(hint in line for hint in hints)
                                                            or asked and not asked.keys().isdisjoint(MUSE_CALL.findall(line))):
            kind, _, payload = mine(line)
            said = payload.get("event") if kind == "runtime.session" and payload.get("kind") == "run" else None
            for each in said["tool_calls"] if isinstance(said, dict) and said.get("kind") == "assistant_tool_calls_committed" and isinstance(
                    said.get("tool_calls"), list) else []:
                bound = bound or isinstance(each, dict) and bool(call) and call in (each.get("call_id"), each.get("id"))  # by either id
                if isinstance(each, dict) and isinstance(each.get("call_id"), str):
                    asked.pop(each["call_id"], None)  # a later call that reuses an id takes it over
                try:
                    given = json.loads(each["args"]) if isinstance(each["args"], str) else each["args"]
                except (ValueError, KeyError, TypeError):
                    continue
                if isinstance(given, dict) and isinstance(each.get("call_id"), str) and _reads_calendar(str(each.get("name") or ""), reads):
                    asked[each["call_id"]] = given
        named = MUSE_CALL.search(line) if asked and '"tool_batch.effect.terminal"' in line else None
        if named and named.group(1) in asked:
            kind, at, payload = mine(line)
            end = payload.get("record") if kind == "tool_batch.effect.terminal" and payload.get("kind") == "tool_batch_effect" else None
            outcome = end.get("outcome") if isinstance(end, dict) and end.get("kind") == "terminal" else None
            done = outcome.get("task_completion") if isinstance(outcome, dict) and outcome.get("kind") == "completed" else None
            last = done.get("terminal") if isinstance(done, dict) and done.get("kind") == "terminal" else None
            given = asked.pop(end["call_id"], None) if isinstance(end, dict) and isinstance(end.get("call_id"), str) else None  # spent at its first end
            if given is not None and isinstance(done, dict) and (done.get("kind") == "complete" or isinstance(last, dict) and last.get("kind") == "completed"):
                found.append((at, given))
    return found if bound else None


# A read covers the times its range holds (R14's follow-up): the keys a calendar's read names its range by, and the days
# a message's words name with certainty, by a date or by their month's name.
SPANS = (("time_min", "time_max"), ("timeMin", "timeMax"), ("start_time", "end_time"), ("startTime", "endTime"),
         ("start_date", "end_date"), ("startDate", "endDate"), ("start", "end"))
MONTH = r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
NAMED_DAY = _Pattern(rf"(?i)\b(?:(\d{{4}})-(\d\d)-(\d\d)|(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTH})\b\.?,?\s+(\d{{4}})"
                     rf"|({MONTH})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?)")


def _span(given) -> tuple | None:
    """The range a calendar read asked for, as two aware times, an end it does not give or that cannot be read open
    (None); None where it asks for no range. A date alone runs from that day's start to its end, and it and a time with
    no offset are in this Mac's zone."""
    for low, high in SPANS if isinstance(given, dict) else ():
        ends = []
        for value, last in ((given.get(low), False), (given.get(high), True)):
            try:
                moment = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) and value else None
            except ValueError:
                moment = None
            moment = moment + timedelta(days=1, microseconds=-1) if moment and last and len(value) == 10 else moment
            ends.append(moment if moment is None or moment.tzinfo else moment.astimezone())
        if any(ends):
            return tuple(ends)
    return None


def _minutes(found: str) -> set:
    """The minutes of the day a clock time in a message can be: one with am or pm, or past noon or at midnight in 24
    hours, is one; any other is either half of the day."""
    hour, minute, half = re.match(r"(\d{1,2})(?:[:.h](\d\d))?\s?([ap])?", found.lower()).groups()
    at = int(hour) % 12 * 60 + int(minute or 0)
    return {at + 720 * (half == "p")} if half else {int(hour) * 60 + int(minute or 0)} if int(hour) > 12 or int(hour) == 0 else {at, at + 720}


def _days(texts: list) -> set:
    """The days a message's words name with certainty: as a date (2026-12-03), or with their month's name and a year (3
    December 2026, Dec 3, 2026), or a month's name in capitals and no year (December 3), the day of that name nearest
    today; a month in lower case and no year names none, since may is a word too."""
    today, found = _today(), set()
    for text in texts:
        for m in NAMED_DAY.finditer(text):
            year, month, day = (m[1], m[2], m[3]) if m[1] else (m[6], m[5], m[4]) if m[4] else (m[9], m[7], m[8])
            number = int(month) if m[1] else MONTHS.index(month[:3].lower()) + 1
            near = []
            for each in [int(year)] if year else [today.year - 1, today.year, today.year + 1]:
                try:
                    near.append(date(each, number, int(day)))
                except ValueError:  # no such day: none is named
                    continue
            found |= {min(near, key=lambda d: abs((d - today).days))} if near and (year or month[:1].isupper()) else set()
    return found


def _covers(given, times: list, days: set) -> bool:
    """Whether a calendar read holds each clock time a message names (`times`, the minutes of the day each can be): on
    a day the message names (`days`), else on any day of the range its call asked for. A range of a day or more holds
    every time of a message that names no day, and a read that asked for no range holds every time: the guard cannot
    tell what it showed."""
    span = _span(given)
    if span is None or not days and (None in span or span[1] - span[0] >= timedelta(days=1)):
        return True
    low, high = span
    zone = (low or high).tzinfo
    dates = days or {low.astimezone(zone).date(), high.astimezone(zone).date()}
    return all(any((low is None or low <= moment) and (high is None or moment <= high) for day in dates for minute in each
                   for moment in [datetime.combine(day, datetime.min.time(), zone) + timedelta(minutes=minute)]) for each in times)


# A forwarded or replied-to message's quoted header (A10, 2026-11-18: a forward was held for the time in its quoted Date
# line). The From, Sent, Date, To, Cc and Subject lines a mail client writes over a quoted message, with a sender and a
# dated Date or Sent, under a forward's or an original message's marker or a rule or behind quote marks, and a reply's
# "On <date>, <sender> wrote:", are the earlier message's: a time there is when it was sent. They are read as the text
# shows them, in plain text or HTML. The quoted message's own words, the new ones and a header with no mark still count.
# No earlier message was sent after now, so a header with a Date or Sent line that names a later moment, or such an
# attribution, is the message's own (H3, 5.25.1's review: an invite block under a rule lost its proposed time); and the top
# border Outlook draws over a reply's header, with no <hr> and no marker, is a rule (H4: such a reply waited for a read).
QUOTE_MARK = _Pattern(r"(?i)-{2,}\s*(?:forwarded|original)\s+message\s*-{2,}|begin forwarded message:?|_{8,}")
HEADER_LINE = _Pattern(r"(?i)(from|sent|date|to|cc|bcc|subject|reply-to)\s*:\s*\S")
WROTE = _Pattern(r"(?is)on\s.{0,200}?\b(?:19|20)\d\d\b.{0,200}?\swrote:")  # a reply's attribution, dated
LINE_END = _Pattern(r"(?i)\n|<br\s*/?>|</?(?:p|div|li|tr|td|table|blockquote|hr)\b[^>]*>")  # where a line ends, in text or HTML
DRAWN_RULE = _Pattern(r"(?i)<hr\b|<(?:div|p)\b[^>]*?\bborder-top(?:-style)?\s*:[^;>\"']{0,40}?\bsolid\b")  # <hr>, or a solid top border, its value read for 40 characters at most


def _sent_by_now(said: str) -> bool:
    """Whether a quoted header's Date or Sent line, or a reply's attribution, can say when an earlier message was sent:
    it names a year and a moment no later than now (H3). That is the latest day it names, as `_days` reads one or in
    numbers read both ways (02/12/2026: 2 December or 12 February, the later never earlier than the day meant), at the
    earliest reading of its first clock time or at the day's start, in this Mac's zone (a zone it names is not read). With
    no day read (02-Dec-2026), only a year before this one is surely past: what the guard cannot read waits for a read."""
    both = " ".join(f"{y}-{a:0>2}-{b:0>2} {y}-{b:0>2}-{a:0>2}" for a, b, y in re.findall(r"\b(\d{1,2})[/.-](\d{1,2})[/.-]((?:19|20)\d\d)\b", said))
    years, days, clock, now = re.findall(r"\b(?:19|20)\d\d\b", said), _days([said, both]), CLOCK.search(said), datetime.fromtimestamp(time.time())
    first = datetime.combine(max(days), datetime.min.time()) + timedelta(minutes=min(_minutes(clock[0])) if clock else 0) if days else None
    return bool(years) and (first <= now if first else max(map(int, years)) < now.year)


def _quoted_headers_out(text: str) -> str:
    """A message's words with the quoted header of each forwarded or replied-to message it carries left out."""
    import html
    breaks = list(LINE_END.finditer(text))
    spans = list(zip([0] + [m.end() for m in breaks], [m.start() for m in breaks] + [len(text)]))
    seen = [html.unescape(re.sub(r"<[^>]*>", "", text[a:b])) for a, b in spans]  # each line as the text shows it
    shown = [re.sub(r"^[>\s]+", "", line).strip() for line in seen]  # past its quote marks
    runs, cut = [[]], set()
    for k, line in enumerate(shown):  # each run of header lines, blank lines between them read past
        runs[-1] += [k] if HEADER_LINE.match(line) else []
        runs += [[]] if line and runs[-1] and runs[-1][-1] != k else []
    for run in filter(None, runs):
        above = next((k for k in range(run[0] - 1, -1, -1) if shown[k]), -1)  # the nearest line with words above it
        fields = {HEADER_LINE.match(shown[k])[1].lower(): shown[k] for k in run}
        marked = (above >= 0 and QUOTE_MARK.fullmatch(shown[above])) or any(DRAWN_RULE.match(m[0]) for m in breaks[max(above, 0):run[0]])
        quoted = all(seen[k].lstrip().startswith(">") for k in run)
        dated = "from" in fields and all(map(_sent_by_now, [shown[k] for k in run if HEADER_LINE.match(shown[k])[1].lower() in ("date", "sent")] or [""]))
        cut |= set(run) if dated and (marked or quoted) else set()
    for at in range(len(shown)):  # wrapped too; the first whole attribution decides
        cut |= next((set(range(at, at + n)) if _sent_by_now(said) else set() for n in (1, 2, 3) for said in [" ".join(shown[at:at + n])] if WROTE.fullmatch(said)), set())
    return "".join(text[a:b] * (k not in cut) + (breaks[k][0] if k < len(breaks) else "") for k, (a, b) in enumerate(spans))


def _time_without_calendar(texts: list, config: dict, session: dict | None) -> str | None:
    """Config: {"fresh_calendar": {"minutes": 10, "reads": ["<a tool's whole name, a pattern over it, or its end>", ...]}};
    off when the key is absent or false, and `{}` is ten minutes with the tools the guard knows. For the words of a
    message to a person: None where the rule is off or they name no clock time; "" where this session read a
    calendar in those minutes, holding each time they name (`_covers`); else the hold's words, with `{code}` where the
    code of its own goes. A setting of another shape is its own refusal, which begins with the key. Where the record is
    one this does not read for a calendar read (DeepSeek Harness's, a sub-agent's), the hold says so: reading one cannot
    clear it. A Muse session's record, which Muse names its hooks by no path, is found by the session's id (A45), and a
    read there counts only for a call the session committed itself (`_muse_reads`): a sub-agent's call (its id found only
    under its parent's folder, or the payload naming an agent type) and any other call the record does not hold, a
    shell's among them, are held so too."""
    rule = config.get("fresh_calendar", False)
    if rule is False:
        return None
    minutes, reads = (rule.get("minutes", 10), rule.get("reads", [])) if isinstance(rule, dict) and not set(rule) - {"minutes", "reads"} else (0, None)
    if not (type(minutes) is int and 1 <= minutes <= 60 and isinstance(reads, list) and all(isinstance(name, str) and name for name in reads)):
        return ('fresh_calendar in the synthesis config needs "minutes" as a whole number from 1 to 60 and "reads" as a list of '
                "tool names, each where it has one; messages are blocked until it is fixed")
    said = [_quoted_headers_out(text) for text in texts if CLOCK.search(text)]
    times = list(dict.fromkeys(found.group(0).strip() for text in said for found in CLOCK.finditer(text)))
    if not times:
        return None
    named = f"This message names a time ({', '.join(f'`{t}`' for t in times[:3])})"
    release, harness, payload = "show the principal the exact text and ask them to type {code} to send it as it is.", paths.harness(session), session or {}
    unseen = ("a sub-agent's own record" if payload.get("agent_id") else "this harness's record"
              if harness == "dsh" else "")  # a sub-agent's reads are kept apart from its session's
    if not unseen and harness == "muse":  # Muse names its hooks no record: its session's id finds it, and the call binds a read to it
        sid = paths.session_id(session)
        record, child = _muse_record(sid)
        seen = _calendar_reads(record, reads, sid, str(payload.get("tool_use_id") or "")) if record else None
        unseen = "" if seen is not None else "a sub-agent's own record" if child or payload.get("agent_type") else "a record that holds this call"
    elif not unseen:
        seen = _calendar_reads(approvals.transcript(session), reads)  # a sender that asks from a script passes no record: the session's id finds it
    if unseen:
        return (f"{named}, and the guard cannot see a calendar read in {unseen}, so reading one does not clear this. "
                f"Read the calendar for the day it names and check each time against what is there; then say to the principal when "
                f"you read it, {release}")
    fresh, wanted, days = [given for at, given in seen if time.time() - at < minutes * 60], [_minutes(t) for t in times], _days(said)
    if any(_covers(given, wanted, days) for given in fresh):
        return ""
    if fresh:  # read, but for other days or hours
        return (f"{named}, and the calendar reads this session made in the last {minutes} minutes do not cover it: the newest asked "
                f"for {' to '.join(f'{end:%Y-%m-%d %H:%M}' if end else 'open' for end in _span(fresh[0]))}. Read the calendar for the "
                "day and the hours it names, check each time against what is there, and make this identical call again: an approval "
                f"already typed for it stands. If its time is no calendar's, or this session has no calendar to read, {release}")
    ago = max(0.0, time.time() - seen[0][0]) / 60 if seen else None
    return (f"{named}, and this session " + ("has not read a calendar" if ago is None else f"last read a calendar {int(ago)} minutes ago")
            + f": one is read in the {minutes} minutes before such a message goes. Read the calendar for the day it names, check each "
            "time against what is there, and make this identical call again: an approval already typed for it stands. If its time "
            f"is no calendar's, or this session has no calendar to read, {release}")


# --- same-day meetings (R3.1, R5) ---------------------------------------------------------------
# 2026-11-09: an agent staged a meeting into the first open slot of the same day, three days running, because the
# requester had said "tomorrow or Monday". The principal approved every invitation, and no approval said it was today.

START_KEYS = frozenset({"start", "start_time", "startTime", "start_datetime", "startDateTime", "start_date", "startDate"})
END_KEYS = frozenset({"end", "end_time", "endTime", "end_datetime", "endDateTime", "end_date", "endDate"})
ADDRESS = _Pattern(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
WRITTEN = _Pattern(r"\b(?:(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?,?|([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?)\s+(\d{4})\b")  # 9 November 2026; Nov 9, 2026


def _today() -> date:
    return date.today()


def _starts(value, keys=START_KEYS):
    """Every start (with END_KEYS, every end) a calendar call names: flat, nested ({"dateTime": ...}) and inside a list
    of events."""
    for key, item in value.items() if isinstance(value, dict) else ():
        if key in keys:
            yield from (str(v) for v in (item.values() if isinstance(item, dict) else [item]) if isinstance(v, str))
        else:
            yield from _starts(item, keys)
    for item in value if isinstance(value, list) else ():
        yield from _starts(item, keys)


def _zones(event, shared: dict) -> tuple:
    """(the time zones an event names that this machine reads, the names it cannot read, such as a Windows one): its own,
    and one named once for the whole call (`shared`), never another event's."""
    zones, unread = [], []
    for key, text in [*_strings(event), *shared.items()]:
        if re.search(r"time_?zone", key, re.I):
            try:
                from zoneinfo import ZoneInfo
                zones.append(ZoneInfo(text))
            except (KeyError, ValueError, OSError):
                unread.append(text)
    return zones, unread


def _instant(text: str, zones):
    """The moment, in seconds, a time a calendar call or the holds ledger writes names: with no offset, in the first zone
    named, else this machine's, and none where `zones` is None (a zone named that this machine cannot read); None for one
    it cannot read."""
    try:
        moment = datetime.fromisoformat(text.strip().replace("Z", "+00:00").replace(" ", "T", 1))
        if moment.tzinfo is None and zones is None:
            return None
        return (moment if moment.tzinfo or not zones else moment.replace(tzinfo=zones[0])).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


GUESTS = _Pattern(r"attend|guest|invite|particip", re.I)
ADDRESS_KEYS = ("email", "address", "emailAddress", "mail")  # an entry's own address; a display name can look like one
CALENDAR_WRITE = _Pattern(r"(?:create|update|manage|move)[_-]events?$")


def _invitees(value, inside: bool = False):
    """Addresses of the people a calendar call invites: anywhere under an attendee, guest, invitee or participant
    field, whatever shape each entry takes. People a call removes are not invited, and a booked room is not a person."""
    if isinstance(value, dict):
        own = inside and any(k in value for k in ADDRESS_KEYS)
        for key, item in value.items():
            if not re.search(r"remov", key, re.I) and (not own or key in ADDRESS_KEYS):
                yield from _invitees(item, inside or bool(GUESTS.search(key)))
    elif isinstance(value, list):
        for item in value:
            yield from _invitees(item, inside)
    elif inside and isinstance(value, str):
        yield from (a for a in ADDRESS.findall(value.lower()) if not a.endswith("@resource.calendar.google.com"))


GUEST_LIST = _Pattern(r"attendees|guests|invitees|participants", re.I)  # a field that holds an event's whole guest list


def _fields(value):
    """(key, value) for every field in a call, nested parts included."""
    for key, item in value.items() if isinstance(value, dict) else ():
        yield key, item
        yield from _fields(item)
    for item in value if isinstance(value, list) else ():
        yield from _fields(item)


def _events(value):
    """Each event a call writes: the entries of any list of events inside it, however deep the list sits."""
    for item in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
        if isinstance(value, list) and isinstance(item, dict) and any(_starts(item)):
            yield item
        else:
            yield from _events(item)


HOLDS_READER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "synthesis-chief-of-staff",
                            "scripts", "holds_state.py")
EVENT_ID = _Pattern(r"(?:event_?)?id", re.I)  # a field naming a call's event, read alike by the record and _own_hold


def _own_hold(event: dict) -> bool:
    """Whether the event a call names is a hold the agent placed that is in force today and that the guard can show
    has no guests. The chief of staff's holds ledger is the one record of which calendar entries are the agent's own,
    and its own reader is asked (a copy of its rules here once missed expiry and a day's release). The ledger records a
    hold as guest-less for good, so on it alone a hold an approved update gave a guest would move to today with no code
    (A59, a design read's finding); the guard's own record says the rest: no write it let through gave the hold, one day
    of it or its series guests, and the hold was first placed after that record began and after every such write whose
    event it could not name; and no create that named guests before it was placed named its window (a create names no
    id: review round 1, finding 4), nor, where one did, does it carry a window it cannot read. A reader, a ledger or a
    record that cannot be read, or a place with no date it can read, proves nothing, so the move is approved like any
    other."""
    named = {text for key, text in _strings(event) if EVENT_ID.fullmatch(key)}
    try:
        ledger = type(os)("holds_state")
        with open(HOLDS_READER, encoding="utf-8") as source:
            exec(compile(source.read(), HOLDS_READER, "exec"), ledger.__dict__)  # no import: nothing is written beside it
        events = ledger.load_events()
        held = {hold["id"] for hold in ledger.current(events, _today()) if hold.get("id") in named}
        if not held:
            return False
        (given, since, made), placed, spans = _guests_given(), {}, {}
        for record in events:  # each hold's first place and every window the ledger gives it; an id that is no text names none
            hold = record.get("id") if isinstance(record.get("id"), str) else None
            if hold in held and record.get("event") == "place":
                at = datetime.fromisoformat(str(record.get("ts")).replace("Z", "+00:00")).timestamp()
                placed[hold] = min(at, placed.get(hold, at))
            if hold in held and record.get("event") in ("place", "amend") and "start" in record:
                spans.setdefault(hold, []).append((_instant(str(record["start"]), []), _instant(str(record.get("end", "")), [])))
        # an id given guests that is the hold, one day of it, or the series of a hold kept under one day's id (<id>_<start>)
        return all(placed[h] >= since and not any(g == h or g.startswith(h + "_") or h.startswith(g + "_") for g in given)
                   and not _made_with_guests(spans.get(h, []), [w for w in made if w[0] <= placed[h]]) for h in held)
    except Exception:  # noqa: BLE001
        return False


def _made_with_guests(spans: list, made: list) -> bool:
    """Whether a hold whose ledger windows are `spans` ((start, end) in seconds, None where unread) may be an event a
    create made with guests before it was placed (`made`: (moment, from, to)): one of its windows is theirs, or, while
    there are any, it carries none the guard can read."""
    return bool(made) and (not spans or any(s is None for s, _ in spans) or any(
        round(s) == round(f) and (e is None or t is None or round(e) == round(t)) for s, e in spans for _, f, t in made))


def _guests_file():
    return paths.approvals() / "calendar-guests.jsonl"


def _guests_given() -> tuple:
    """(each event id a calendar write the guard let through gave guests, the moment before which it cannot show that any
    event had none, the windows creates that named guests made: (moment, from, to)). The moment is the latest of the
    record's start lines and of the writes whose event it could not name; an id line never moves it. A record with no
    line yet is begun now, which only the hook can do (the sealed folder); one that cannot be read or begun, or that
    holds no start line, raises."""
    file = _guests_file()
    try:
        text = file.read_text(encoding="utf-8")
    except FileNotFoundError:
        text = ""
    if not text.strip():
        _note_guests([], begin=True)
        text = file.read_text(encoding="utf-8")
    given, bounds, made, begun = set(), [], [], False
    for line in filter(str.strip, text.splitlines()):
        entry = json.loads(line)
        at = float(entry["at"])
        if "from" in entry:  # a create that named guests, by the window it made
            made.append((at, float(entry["from"]), None if entry.get("to") is None else float(entry["to"])))
        elif "id" not in entry:
            bounds.append(at)
            begun = begun or entry.get("begun") is True
        elif isinstance(entry["id"], str):
            given.add(entry["id"])
        else:
            raise ValueError(f"{file} names an event by no text")
    if not begun:
        raise ValueError(f"{file} holds no start line")
    return given, max(bounds), made


def _note_guests(entries: list, begin: bool = False) -> None:
    """Add these lines to the sealed record, each with the moment: an event id a calendar write gave guests, the window
    a create that named guests made, or {} for a write whose event the guard cannot name. A start line comes first in a
    record that holds nothing yet, or where `begin` asks for one. Appended, a line in each write, so that two hooks at
    once never lose one."""
    file, now = _guests_file(), time.time()
    file.parent.mkdir(parents=True, exist_ok=True)
    handle = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        for entry in [{"begun": True}] * (begin or not os.fstat(handle).st_size) + entries:
            os.write(handle, (json.dumps({"at": now, **entry}) + "\n").encode("utf-8"))
    finally:
        os.close(handle)


def _gives_guests(tool: str, tool_input) -> None:
    """A calendar write that names a guest is recorded, once it is let through, as giving guests to each event it names;
    a create, which names no id until it is made, by the window of each event it makes with them; any other write that
    names none, as giving them to an event the guard cannot name (A59). The first calendar write the guard sees begins
    the record, so a hold placed from then on can be shown to have none (review round 1)."""
    if CALENDAR_WRITE.search(tool) and not _guests_file().exists():
        try:
            _note_guests([])
        except OSError:  # a process that cannot write the sealed folder begins nothing, and _own_hold shows nothing
            pass
    if CALENDAR_WRITE.search(tool) and any(_invitees(tool_input)):
        lines = [{"id": i} for i in sorted({text for key, text in _strings(tool_input) if EVENT_ID.fullmatch(key)})]
        if _makes(tool, tool_input):
            events = list(_events(tool_input)) or [tool_input]
            shared = {k: v for k, v in tool_input.items() if isinstance(v, str)} if isinstance(tool_input, dict) else {}
            alone = not any(any(_invitees(e)) for e in events)  # guests named for the whole call: every event it makes has them
            lines += [w for e in events if alone or any(_invitees(e)) for w in [_window(e, shared)] if w]
        if lines or not _makes(tool, tool_input):
            _after(lambda: _note_guests(lines or [{}]))


def _makes(tool: str, tool_input) -> bool:
    """Whether a calendar write makes a new event, which no call names by an id until it is made."""
    action = str(tool_input.get("action", "")).lower() if isinstance(tool_input, dict) else ""
    return bool(re.search(r"create[_-]events?$", tool)) or action == "create"


def _window(event, shared: dict):
    """{"from": seconds, "to": seconds or None}: the window of an event a call makes; None where its start cannot be
    read (a date in words, a time with no offset in a zone this machine does not know)."""
    zones, unread = _zones(event, shared)
    start, end = (next((t for t in (_instant(s, None if unread else zones) for s in _starts(event, keys)) if t is not None),
                       None) for keys in (START_KEYS, END_KEYS))
    return {"from": start, "to": end} if start is not None else None


TRAVEL_READER = os.path.join(os.path.dirname(HOLDS_READER), "travel_check.py")
PLACE_KEYS = frozenset({"location", "locations", "where", "place", "venue"})


def _place(value, under: bool = False):
    """Each text a call gives for where an event is: what a location field holds, written out or as a structure."""
    for key, item in value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ():
        yield from _place(item, under or str(key).lower() in PLACE_KEYS)
    if under and isinstance(value, str) and value.strip():
        yield value.strip()


def check_travel(tool: str, tool_input: dict, config: dict) -> str | None:
    """A calendar write that puts the principal at a place carries the event's travel line, or is refused with the
    way to earn one (2026-11-11: an evening 28 miles from home sat on a calendar for six days with no way to get
    there, and the agent that wrote it was never asked). What a place is and what a travel line is are asked of
    the chief of staff's own travel check and the principal's travel policy; no copy of either lives here. It
    reads the call alone and asks for no approval. {"in_person_travel": {"preferences": "<the preferences file>"}};
    no key, no change; a policy that cannot be read refuses a write that names a place, and only that one: what a
    place is is the policy's to say, and a call that names none needs none (2026-11-11: with no preferences file
    every calendar write was refused, a hold with no location among them)."""
    rule = config.get("in_person_travel")
    if rule is None or not CALENDAR_WRITE.search(tool):
        return None
    try:
        events = [*_events(tool_input)] or [tool_input]
        if not any(next(_place(event), "") for event in events):
            return None
        with open(os.path.expanduser(str(rule["preferences"])), encoding="utf-8") as source:
            policy = json.load(source)["travel_policy"]
        reader = type(os)("travel_check")
        reader.__file__ = TRAVEL_READER
        with open(TRAVEL_READER, encoding="utf-8") as source:
            exec(compile(source.read(), TRAVEL_READER, "exec"), reader.__dict__)  # no import: nothing is written beside it
        title = str(policy.get("block_title") or "Travel").lower()
        for event in events:
            said = {key.lower(): text for key, text in _strings(event)}
            name = next((said[k] for k in ("summary", "title", "subject", "name") if said.get(k)), "an event")
            notes = "\n".join(said.get(k, "") for k in ("description", "notes", "body", "details"))
            spot = ", ".join(_place(event))
            block = reader.is_block(name, reader.lines(notes), title)  # a block as the travel check knows one: by its title's form or its lines
            if reader.place(spot, policy) == "away" and not block and not reader.form(reader.lines(notes).get("travel")):
                return (f"Refused: this writes \"{name}\" at a place ({spot}) and says nothing about how the "
                        "principal gets there. Work the trip out first (synthesis-chief-of-staff, references/in-person-travel.md): "
                        "who pays, the exact address, the trip door to door from a live source, a travel block on each side. "
                        "Then put the event's travel line in its description (`Travel: blocks before and after`, or `Travel: "
                        "local, N min walk`, or `Travel: none, <why>`) and make the call again. This needs no approval.")
    except Exception as exc:  # noqa: BLE001
        return (f"Refused: in_person_travel is set, and the travel policy cannot be read ({exc!r}). It is the travel_policy "
                "section of the preferences file that key names; a calendar write is not judged without it.")
    return None


def _falls(text: str, zones: list, unread: bool) -> str:
    """"today" when the date as written is today (ISO, or a written date such as "9 November 2026 at 3:00 PM"), the
    same moment is today on this machine's clock, or (for a time with no offset) it is today in a zone the event
    names; "unknown" when it names a zone this machine cannot read and the date as written is within a day of
    today, so it could be; "" otherwise."""
    today, text = _today(), text.strip()
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00").replace(" ", "T", 1))
        local = [m.astimezone().date() for m in ([moment] if moment.tzinfo else [moment.replace(tzinfo=z) for z in zones])]
    except (ValueError, OverflowError, OSError):  # not an ISO time, or one no calendar holds: only its written date can count
        found = WRITTEN.search(text)
        day, month, year = (found.group(1) or found.group(4), (found.group(2) or found.group(3)).lower(), found.group(5)) if found else ("", "", "")
        written = month in MONTHS and (int(year), MONTHS.index(month) + 1, int(day)) == (today.year, today.month, today.day)
        return "today" if written or text.startswith(today.isoformat()) else ""
    if moment.date() == today or today in local:
        return "today"
    return "unknown" if unread and not moment.tzinfo and abs((moment.date() - today).days) <= 1 else ""


def _invited_today(tool: str, tool_input: dict, config: dict) -> int | str:
    """How many other people a calendar write invites to a meeting that starts today; -1 when it moves an existing
    event to today and names no guest list (the guests are on the event, not in the call); 0 when the rule does
    not apply; a refusal when its setting, or a time zone that decides the day, cannot be read. Config:
    {"same_day_meetings": {"exempt": ["<address or pattern>"], "own": ["<address or pattern>"]}}: a meeting with an
    exempt guest keeps the ordinary approval, and `own` lists the principal's addresses beyond those account
    routing names. Each event in a call that writes several is judged by itself. No key, no rule."""
    rule = config.get("same_day_meetings")
    if rule is None or not CALENDAR_WRITE.search(tool):
        return 0
    exempt, mine = (rule.get("exempt", []), rule.get("own", [])) if isinstance(rule, dict) else (None, None)
    if not all(isinstance(names, list) and all(isinstance(e, str) for e in names) for names in (exempt, mine)):
        return ("same_day_meetings in the synthesis config needs \"exempt\" and \"own\" as lists of addresses or patterns "
                "(either may be empty or absent); calendar writes are blocked until it is fixed")
    own = _principal(config)
    moves = bool(re.search(r"(?:update|move)[_-]events?$", tool)) or str(tool_input.get("action", "")).lower() == "update"
    shared = {k: v for k, v in tool_input.items() if isinstance(v, str)}  # a zone named once for the whole call
    count = 0
    for event in list(_events(tool_input)) or [tool_input]:
        zones, unread = _zones(event, shared)  # an event's own zone, never another event's
        when = {_falls(start, zones, bool(unread)) for start in _starts(event)}
        invited = {a for a in set(_invitees(event)) - own if not any(fnmatch.fnmatchcase(a, m.lower()) for m in mine)}
        listed = any(isinstance(item, list) for key, item in _fields(event) if GUEST_LIST.fullmatch(key))  # null leaves them
        soon = when & {"today", "unknown"}  # the ledger and the guard's record are asked only of a move that may land today
        others = len(invited) or (-1 if moves and not listed and soon and not _own_hold(event) else 0)
        if not others or not soon or any(fnmatch.fnmatchcase(a, e.lower()) for a in invited for e in exempt):
            continue
        if "today" not in when:
            return (f"This event's start names a time zone this machine cannot read ({unread[0]}), so it cannot tell "
                    "whether the meeting falls on today. Give the start with a UTC offset, or name the zone the IANA way "
                    "(for example Asia/Tokyo), and make the call again.")
        count = others if others < 0 and not count else max(count, 0) + max(others, 0)
    return count


# --- account routing (R3.6) ---------------------------------------------------------------------
# Calendar, mail and sharing calls act as an account, and their recipients see which one: an
# invitation sent from the wrong account cannot be unsent (2026-09-11). Matched on the tool's own
# name after the last "__"; reads are never routed. `send_message` is Gmail on one connector, Google
# Chat on another and session-to-session messaging on a third, so it is routed only when it
# addresses a mailbox or a Chat space. Slack sends belong to the send guard alone.

ROUTED_TOOLS = frozenset({
    "create_event", "update_event", "delete_event", "manage_event", "move_event", "respond_to_event",
    "manage_focus_time", "manage_out_of_office", "send_gmail_message", "draft_gmail_message",
    "create_draft", "update_draft", "send_email", "reply", "forward", "trash_message", "trash_thread",
    "share_file", "set_drive_file_permissions", "manage_drive_access"})
ADDRESSED = ("to", "cc", "bcc", "recipient", "recipients", "space_id", "space_name", "user_google_email")
# Parameters that name the account a call acts as, most specific first. Apple Calendar picks the
# account by calendar name, so `calendar` counts; a Google calendar id does not (the connector's
# own account is still the organizer).
ACCOUNT_KEYS = ("user_google_email", "from_account", "from_email", "account", "user_email", "sender", "calendar")
# What the signature check never reads, at any depth: fields that never render a link, and those that address a message
# rather than say it (its recipients and account, above; its sender, reply address, the message it answers and subject; an
# invitation's guests and calendar). 2026-11-15: an approved email was refused for its recipient's address, at a persona domain.
UNSIGNED = PLAIN_FIELDS | frozenset(ADDRESSED + ACCOUNT_KEYS + THREAD_HEADERS + ("from", "from_name", "fromName", "fromEmail", "reply_to",
    "replyTo", "subject", "attendees", "attendeeEmails", "addedAttendees", "addedAttendeeEmails", "removedAttendeeEmails", "calendar_id", "calendarId"))


def routed(tool: str, tool_input: dict) -> bool:
    name = tool.rsplit("__", 1)[-1]
    return name in ROUTED_TOOLS or (name == "send_message" and any(k in tool_input for k in ADDRESSED))


def _address(value: str) -> str:
    found = re.search(r"<([^<>]+)>", value)
    return (found.group(1) if found else value).strip().lower()


def _principal(config: dict) -> set:
    """The addresses `account_routing` names as the principal's: the default, each workspace's account and its aliases."""
    routing = config.get("account_routing") if isinstance(config.get("account_routing"), dict) else {}
    spaces = routing.get("workspaces") if isinstance(routing.get("workspaces"), dict) else {}
    return {_address(str(a)) for meta in [routing, *spaces.values()] if isinstance(meta, dict)
            for a in [meta.get("default_account"), meta.get("account"), *(meta.get("aliases") if isinstance(meta.get("aliases"), list) else [])] if a}


def check_account(tool: str, tool_input: dict, config: dict, cwd: str) -> str | None:
    """Config: {"account_routing": {"default_account": "<who account-less connectors act as>",
    "workspaces": {"<root>": {"account": "<address>", "label": "<name>", "aliases": [...]}}}}."""
    routing = config.get("account_routing", {})
    workspaces = routing.get("workspaces", {}) if isinstance(routing, dict) else None
    if not isinstance(workspaces, dict):
        return "account_routing in the synthesis config needs a \"workspaces\" map; calendar and mail calls are blocked until it is fixed"
    best = _workspace_of(workspaces, cwd)
    if best is None:
        return None
    root, meta = best
    expected = str(meta.get("account") or "").strip()
    if not expected:
        return f"account_routing names no account for {root}; calendar and mail calls there are blocked until it does"
    allowed = {_address(expected)} | {_address(str(a)) for a in meta.get("aliases", [])}
    supplied = next((str(tool_input[k]) for k in ACCOUNT_KEYS if isinstance(tool_input.get(k), str) and tool_input[k].strip()), "")
    acting = supplied or str(routing.get("default_account") or "")
    if acting and _address(acting) in allowed:
        return None
    where = f"this session is in the {meta.get('label') or root} workspace, whose account is {expected}"
    if supplied:
        return f"{tool} would act as {supplied}, but {where}. Use {expected}, or do personal work from outside that workspace."
    return (f"{tool} names no account, so it acts as its connector's own account{f' ({acting})' if acting else ''}, "
            f"but {where}. Use a tool that takes the account and pass {expected} (for example as user_google_email). "
            "Check the organizer or sender afterwards: an invitation cannot be unsent.")


def _workspace_of(workspaces: dict, cwd: str) -> tuple[str, dict] | None:
    """(root, settings) of the deepest configured workspace root holding cwd; `~` and symlinks resolve."""
    here, best = os.path.realpath(cwd), None
    for root, meta in workspaces.items():
        real = os.path.realpath(os.path.expanduser(root))
        if paths.inside(here, real) and (best is None or len(real) > len(best[0])):
            best = (real, meta if isinstance(meta, dict) else {})
    return best


# --- browser profiles ---------------------------------------------------------------------------
# One Chrome extension serves every session on the Mac and acts in whichever browser was selected last
# (2026-10-21: a session worked 15 minutes in another workspace's profile, a public post included, after
# another session's selection). A browser call passes only when the agent making it, the session or a
# sub-agent of it, made the latest selection, to its workspace's browser, and its own record shows that very call
# succeeded (A42, 2026-11-19: a sub-agent's selection was read in its session's record and its next call refused).
BROWSER = "mcp__claude-in-chrome__"
TRANSCRIPT_TAIL = 8 << 20


def _blocks(line: str) -> list:
    try:
        content = (json.loads(line).get("message") or {}).get("content")
    except (ValueError, AttributeError):
        return []
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _said(result: dict) -> str:
    """The text of a tool's result."""
    content = result.get("content")
    return "\n".join(str(p.get("text", "")) for p in content if isinstance(p, dict)) if isinstance(content, list) else str(content or "")


_TAILS: dict = {}


def _tail(transcript: str) -> list:
    """The lines of a Claude Code transcript's last 8 MB, read once per call of the guard and per version of the file; [] if unreadable."""
    try:
        state = os.stat(transcript)
        key = (transcript, state.st_size, state.st_mtime_ns)
        if key not in _TAILS:
            with open(transcript, "rb") as handle:
                handle.seek(max(0, state.st_size - TRANSCRIPT_TAIL))
                lines = handle.read().decode("utf-8", "replace").splitlines()
            _TAILS.clear()
            _TAILS[key] = lines
    except OSError:
        return []
    return _TAILS[key]


def _last_selection(transcript: str, ident: str) -> tuple[str, bool] | None:
    """(device, succeeded) for the select_browser call `ident`, the latest selection the guard let through, in a Claude
    Code record's last 8 MB: that call's own result alone (review round 1 of A42: the newest call the record held was
    read, so an older success confirmed a newest call whose line was not yet written in full). A call with no result yet
    has not succeeded. None when the record holds no such call, no id is given, or the file cannot be read. Only lines that
    name select_browser are searched for the id, from the end, so a record without the call costs what the newest-call
    read did (a long id is slower to find in a line than that name)."""
    lines = _tail(transcript) if ident else []
    for i in range(len(lines) - 1, -1, -1):
        if "select_browser" not in lines[i] or ident not in lines[i]:
            continue
        call = next((b for b in _blocks(lines[i]) if b.get("type") == "tool_use" and b.get("id") == ident), None)
        if call is None or call.get("name") != BROWSER + "select_browser":
            continue
        device = str((call.get("input") or {}).get("deviceId") or "")
        for later in lines[i + 1:]:
            for result in (_blocks(later) if ident in later else []):
                if result.get("type") == "tool_result" and result.get("tool_use_id") == ident:
                    return device, not result.get("is_error") and _said(result).strip().startswith('Selected browser "')
        return device, False
    return None


def _own_record(session: dict | None, home: str) -> tuple:
    """(the record of the agent that makes a browser call, else ""; why it cannot be read, else ""): the payload's transcript
    for a session's main thread, as before; for a sub-agent, its own. Claude Code hands a sub-agent's hook its session's id
    and transcript with the sub-agent's id as `agent_id` (an `--agent` session's main thread names a type and no id), and
    keeps its calls beside that transcript, in <session>/subagents/agent-<id>.jsonl, a workflow's agents in a run folder
    of subagents/workflows/ (`_agent_file`). Read past any link, the record counts only there, and the session's
    transcript only in Claude Code's own folder of records: the Claude home `_seat` found, else the one the hook's
    environment names, where the harness writes. Anything else is held, never read as no selection."""
    given, agent = str((session or {}).get("transcript_path") or ""), str((session or {}).get("agent_id") or "")
    if not agent:
        return given, ""
    main = _real(given) if os.path.isabs(given) else ""
    folder = _real(os.path.join(home, "projects") if home else paths.transcript_roots()["claude-code"])
    below, kept = os.path.join(os.path.splitext(main)[0], "subagents"), bool(main) and main != folder and paths.inside(main, folder)
    own = _agent_file(below, f"agent-{agent}.jsonl") if kept and re.fullmatch(r"[\w-]+", agent) else ""  # an id names one file
    if own:
        return own, ""
    why = f"no record of it lies in {below}, read past any link" if kept else (
        f"its session's transcript ({given or 'none named'}) is not in Claude Code's own folder of records, {folder}")
    return "", (f"This call comes from sub-agent {agent}, whose selection the guard reads in its own record, and {why}. Its "
                "browser calls other than list_connected_browsers are held: hand the browser step back to the session that "
                "started it, which selects and runs it.")


def _agent_file(below: str, name: str) -> str:
    """A sub-agent's record `name` in a session's subagents/ folder `below`, else in a run folder of its workflows/, where
    Claude Code keeps them; "" unless it really lies just there, read past any link. One listing of the runs at most, no
    walk and no file's age (review round 1 of A42: `_record`'s walk read the age of every agent's record, 72 ms at 30,000,
    and took a record at any depth)."""
    def there(place: str) -> str:
        path = os.path.join(place, name)
        return path if os.path.isfile(path) and paths.spelled(_real(path)) == paths.spelled(path) else ""
    try:
        return there(below) or next(filter(None, (there(os.path.join(below, "workflows", run)) for run in
                                                  sorted(os.listdir(os.path.join(below, "workflows"))))), "")
    except OSError:  # no workflows/ folder, or one that cannot be listed: no record there
        return ""


def check_browser(tool: str, tool_input: dict, config: dict, cwd: str, session: dict | None) -> str | None:
    """Config: {"browser_routing": {"workspaces": {"<root>": {"device": "<deviceId>", "label": "<name>"}}}}. The
    workspace is the one the session started in, so changing directory never changes its browser; one whose entry
    names a `claude_home` is that Claude home's sessions' alone (`_seat`). A sub-agent selects for itself, and its
    selection is read in its own record (`_own_record`)."""
    routing = config.get("browser_routing")
    if routing is None:
        return None
    if not isinstance(routing, dict) or not isinstance(routing.get("workspaces"), dict):
        return "browser_routing in the synthesis config needs a \"workspaces\" map; browser calls are blocked until it is fixed"
    found, me, name = _browser_workspace(config, cwd, session), paths.session_id(session), tool[len(BROWSER):]
    refused, home = _seat(name, tool_input, routing["workspaces"], found, config, session)
    if refused or found is None:
        return refused
    root, meta = found
    device, label, record = str(meta.get("device") or "").strip(), meta.get("label") or root, _selection(home)
    if not device:
        return f"browser_routing names no browser for {root}; browser calls there are blocked until it does"
    named = named_sites(meta)
    if named is None:
        return (f"browser_routing's accounts for {root} must map each site, or the page of it that shows the signed-in account, to "
                "the workspace's address there, with one entry for a site; browser calls there are blocked until it is fixed")
    if name == "list_connected_browsers":
        return None
    if name == "switch_browser":
        return f"switch_browser lets any browser connect; this session's browser is {label}: select_browser with deviceId {device}."
    (own, held), agent = _own_record(session, home), str((session or {}).get("agent_id") or "")
    if held:
        return held
    if name == "select_browser":
        wanted = str(tool_input.get("deviceId") or "")
        if wanted != device:
            return (f"This session's browser is {label} ({device}), set for the workspace it started in; selecting "
                    f"{wanted or 'nothing'} would act as another profile. Select {device} instead.")
        paths.write_json(record, {"device": device, "session": me, **({"agent": agent} if agent else {}), "at": time.time(),
                                  "call": str((session or {}).get("tool_use_id") or ""), "confirmed": False, **({"home": home} if home else {})})
        return None
    current, this = paths.read_json(record), "sub-agent" if agent else "session"
    mine = current.get("session") == me and current.get("agent", "") == agent  # each sub-agent selects for itself (A42)
    if not mine or current.get("device") != device or not me or current.get("home", "") != home:
        whose = f"sub-agent {current['agent']} of session" if current.get("agent") else "session"
        since = (f"The latest browser selection was made by {whose} {current['session']}, at "
                 f"{time.strftime('%H:%M', time.localtime(float(current.get('at') or 0)))}, not by this {'sub-agent' if agent else 'one'}"
                 if current.get("session") and not mine else f"No browser is selected for this {this}")
        return (f"{since}; the extension is shared, so its browser or tab group may have changed. Call "
                f"list_connected_browsers, then select_browser with deviceId {device} ({label}), before any other browser call.")
    if not current.get("confirmed"):
        if _last_selection(own, str(current.get("call") or "")) != (device, True):  # that call's own result alone
            return (f"This {this}'s last select_browser for {device} has not reported success ('Selected browser ...'), "
                    "so actions could reach another profile. Call select_browser again and wait for its result.")
        paths.write_json(record, {**current, "confirmed": True})
    return _account_hold(name, tool_input, named, config, device, label, session) if named else None


def _seat(name: str, tool_input: dict, workspaces: dict, found: tuple | None, config: dict, session: dict | None) -> tuple:
    """(why a browser call is refused, else None; the Claude home whose latest selection this session's is kept with, ""
    for every session outside the homes the config names, which one extension pairing serves). A seat signed in to
    another Claude account runs from a Claude Code folder of its own and sees only that account's browsers (C2,
    2026-11-20), so an entry's `claude_home` gives the entry's device to that home's sessions alone: any other session is
    refused that device wherever it runs (review round 1 of C2, N1), and one started in the workspace is refused before it
    selects, each told to hand the task over; the home's sessions are refused in every other workspace and outside
    every one. The home is where the hook payload's transcript lies, past any link and in any case (N2), never a
    variable a command sets; with a home configured, a session whose home cannot be told is refused."""
    try:
        homes = [os.path.realpath(h) for h in paths.claude_homes(config)]
    except ValueError as exc:
        return f"The synthesis config's Claude homes cannot be read: {exc}. Browser calls are blocked until it is fixed.", ""
    given = str((session or {}).get("transcript_path") or "")
    if not homes or name == "list_connected_browsers" and not os.path.isabs(given):
        return None, ""
    if not os.path.isabs(given):
        return ("This call's hook payload names no transcript, so the guard cannot tell which Claude home, and so which Claude "
                "account's browsers, this session runs from: browser calls other than list_connected_browsers are refused."), ""
    home, owner = next((h for h in homes if paths.inside(os.path.realpath(given), os.path.join(h, "projects"))), ""), (
        lambda meta: paths.resolved(meta["claude_home"].strip()) if "claude_home" in meta else None)
    me, mine, wanted = paths.resolved(home) if home else "", owner(found[1]) if found else None, (
        str(tool_input.get("deviceId") or "") if name == "select_browser" else None)
    held = next(((root, meta) for root, meta in workspaces.items() if isinstance(meta, dict) and owner(meta) not in (None, me)
                 and str(meta.get("device") or "").strip() == wanted), None)  # another home's device, asked for by this session
    if name == "list_connected_browsers" or mine == me and not held:
        return None, home
    if held or mine:
        root, meta = held or found
        return (f"The browser {meta.get('label') or root} ({meta.get('device')}), set for {root}, is driven only by sessions of the "
                f"Claude home {meta['claude_home']}, signed in to a Claude account of its own, and this session runs from "
                f"{'the Claude home ' + home if home else 'another Claude home'}. Send the task to that seat: write what to read or "
                "do, and any exact text to send, in a file, then `synthesis msg` its session the file's path; it runs the task "
                "there and answers on the board."), home
    theirs = [(root, meta) for root, meta in workspaces.items() if isinstance(meta, dict) and owner(meta) == me]
    return (f"This session runs from the Claude home {theirs[0][1]['claude_home']}, whose sessions drive only " + ", ".join(
        f"{meta.get('label') or root} ({meta.get('device')}), for {root}" for root, meta in theirs) + ": no other workspace's "
        "browser, and none from outside that workspace. Start the session there, or send this task to a session of the "
        "workspace it belongs to." if theirs else None), home


def _selection(home: str):
    """The latest browser selection of a Claude home's sessions: browser.json for every session outside the homes the
    config names, and browser-homes/<its digest>.json for each of those, signed in to an account of its own whose
    extension pairing no other selection moves (C2)."""
    import hashlib
    return paths.approvals() / ("browser-homes/" + hashlib.sha256(home.encode("utf-8")).hexdigest()[:16] + ".json" if home else "browser.json")


def _browser_workspace(config: dict, cwd: str, session: dict | None) -> tuple | None:
    """(root, settings) of the workspace whose browser a session uses, the one it started in; None where
    `browser_routing` names none for it."""
    from synthesis import board
    routing, me = config.get("browser_routing"), paths.session_id(session)
    workspaces, record = routing.get("workspaces") if isinstance(routing, dict) else None, board.load(me) if me else None
    return _workspace_of(workspaces, (record.cwd if record and record.cwd else "") or cwd) if isinstance(workspaces, dict) else None


# --- the account a site shows -------------------------------------------------------------------
# The right profile can show the wrong account on a site (2026-11-12: a work profile was signed in, on a site where
# an AI assistant is used, to the principal's personal account, and the agent called that a limit on the work). What
# is typed or uploaded there goes into an account the workspace does not own. So a call that puts something into a
# page of a site the workspace's `accounts` name waits until a read of that site has shown the workspace's account.
# The guard sees no browser. It reads the record: each browser result names the tab it ran on and that tab's
# address, and a page read holds what the page showed. A click never waits, since the account often sits behind a menu.
PUTS = ("form_input", "file_upload", "upload_image", "javascript_tool")  # and a `computer` call that types, or presses a key that is not quiet
READS, STILL = ("get_page_text", "read_page", "find"), ("screenshot", "wait", "scroll", "scroll_to", "zoom", "hover")  # what cannot move a tab
QUIET_KEYS = {"escape", "esc", "tab", "up", "down", "left", "right", "arrowup", "arrowdown", "arrowleft", "arrowright", "pageup", "pagedown", "home", "end", "f5"}
QUIET_CHORDS = {"cmd+r", "ctrl+r", "cmd+c", "ctrl+c", "cmd+a", "ctrl+a", "cmd+f", "ctrl+f"}  # reload, copy, select, find: nothing is put
MAIL = _Pattern(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def named_sites(meta: dict) -> list | None:
    """[(site, page, account)] from a workspace's `accounts`: each key a site, or the page of one that shows the
    signed-in account ("example.com/settings", "example.com#settings"), each value the workspace's address there.
    None for another shape."""
    accounts, named = meta.get("accounts", {}), []
    for key, account in accounts.items() if isinstance(accounts, dict) else [(None, None)]:
        found = re.fullmatch(r"(?:[A-Za-z][A-Za-z0-9+.-]*://)?([^/?#\s]*)([/?#]\S*)?", key.strip()) if isinstance(key, str) else None
        site, page = (found.group(1).lower().rstrip("."), found.group(2) or "") if found else ("", "")
        if (not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", site) or not isinstance(account, str) or not MAIL.fullmatch(account.strip())
                or any(site == n[0] or site.endswith("." + n[0]) or n[0].endswith("." + site) for n in named)):  # one entry covers a site
            return None
        named.append((site, page if page[:1] in ("", "/") else "/" + page, _address(account)))
    return named


def _where(url: str) -> tuple:
    """(host, the path with any query and fragment) of an address as a browser reads it: with or without its scheme
    or its slashes, a backslash for a slash, a host in capitals, with an escaped letter or a closing dot. ("", "/")
    for one that cannot be read."""
    from urllib.parse import unquote, urlsplit
    url = re.sub(r"(?i)^(https?):/*", r"\1://", url.strip().replace("\\", "/"))
    try:
        parts = urlsplit(url if "://" in url else "https://" + url.lstrip("/"))
        return (unquote(parts.hostname or "").lower().rstrip("."),
                (parts.path or "/") + "?" * bool(parts.query) + parts.query + "#" * bool(parts.fragment) + parts.fragment)
    except ValueError:
        return "", "/"


def _on_site(address: str, site: str, page: str = "") -> bool:
    """Whether an address is on a site (its host, or one under it) and, where a page is named, is that page or one
    under it: the page's name ends where the address goes on with `/`, `?`, `#` or `&`."""
    host, rest = _where(address)
    return (host == site or host.endswith("." + site)) and (not page or rest == page or rest.startswith(page) and (
        page[-1] in "/?#&=" or rest[len(page)] in "/?#&"))


def _everyone(config: dict) -> set:
    """Every address the config names as the principal's: account_routing's, the same-day rule's own (a pattern is
    none) and each site's account in every workspace's browser."""
    rule, routing = config.get("same_day_meetings"), config.get("browser_routing")
    mine = rule.get("own") if isinstance(rule, dict) and isinstance(rule.get("own"), list) else []
    spaces = routing.get("workspaces") if isinstance(routing, dict) and isinstance(routing.get("workspaces"), dict) else {}
    return (_principal(config) | {_address(a) for a in mine if isinstance(a, str) and MAIL.fullmatch(a.strip())}
            | {n[2] for meta in spaces.values() if isinstance(meta, dict) for n in named_sites(meta) or []})


def _account_shown(lines: list, site: str, page: str, mine: str, others: set) -> tuple | None:
    """(address, the read's id) for the newest read in these lines that settles which account a site shows: the
    result of a browser call, not an error, that ran on a tab of the site (on the page, where the key names one)
    and holds, before its list of tabs and apart from what the call itself named, the workspace's address and none
    of the principal's others, or one of the others without it. The call is a page read, or a batch with a page
    read in it that ran on one tab and held nothing after its first read that can move a tab: a batch's result names
    one tab, the one it ended on."""
    from urllib.parse import unquote
    known = others | {mine}
    for i in range(len(lines) - 1, -1, -1):
        line = lines[i]
        if "Tab Context" not in line or site not in line or "@" not in line:
            continue
        low = line.lower()
        if not any(address in low for address in known):
            continue  # most results hold none of the principal's addresses, and reading one as JSON is what costs (2026-11-13: 130 ms a call)
        for block in reversed(_blocks(line)):
            text = _said(block) if block.get("type") == "tool_result" and not block.get("is_error") else ""
            cut = text.rfind("Tab Context")
            ran, call = re.search(r"Executed on tabId: (\d+)", text[cut:]), cut >= 0 and _browser_call(lines, i, str(block.get("tool_use_id") or ""))
            if not (ran and call and _on_site(dict(TAB_LINE.findall(text[cut:])).get(ran.group(1), ""), site, page)):
                continue
            steps = [s for s in (call.get("input") or {}).get("actions") or [] if isinstance(s, dict) and isinstance(s.get("input"), dict)]
            kinds = [str(s.get("name", "")).rpartition("__")[2] for s in steps] or [str(call.get("name", "")).rpartition("__")[2]]
            first = next((k for k, kind in enumerate(kinds) if kind in READS), len(kinds))
            if first == len(kinds) or len({str(s["input"].get("tabId")) for s in steps}) > 1 or not all(
                    kind in READS or kind == "computer" and steps[k]["input"].get("action") in STILL for k, kind in enumerate(kinds) if k > first):
                continue
            named = {m.lower() for m in MAIL.findall(unquote(json.dumps(call.get("input"))))}
            found = ({m.lower() for m in MAIL.findall(text[:cut])} & known) - named
            if found == {mine} or found and mine not in found:
                return min(found), str(block.get("tool_use_id"))
    return None


def _note_account(device: str, site: str, shown: tuple, me: str) -> None:
    """Writes down what a settling read showed, by profile and site, for the doctor, unless that read is what the
    file already holds. One writer at a time, so that two sessions lose neither's site."""
    import fcntl
    listed, sight = paths.approvals() / "browser-accounts.json", {"seen": shown[0], "read": shown[1], "session": me}
    listed.parent.mkdir(parents=True, exist_ok=True)
    with open(listed.with_suffix(".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        seen = paths.read_json(listed)
        last = seen.get(f"{device} {site}")
        if {k: v for k, v in (last.items() if isinstance(last, dict) else []) if k != "at"} != sight:
            paths.write_json(listed, {**seen, f"{device} {site}": {**sight, "at": time.time()}})


def _account(lines: list, device: str, entry: tuple, config: dict, me: str) -> str | None:
    """The address the newest settling read of a named site showed, written down for the doctor; None when no read
    settles it."""
    shown = _account_shown(lines, entry[0], entry[1], entry[2], _everyone(config) - {entry[2]})
    if shown:
        _note_account(device, entry[0], shown, me)
    return shown[0] if shown else None


def _misrouted(label: str, site: str, page: str, mine: str, seen: str) -> str:
    """What a read that showed another of the principal's addresses is called. Where the key names the page that shows
    the account, the read is of that page; where it names the site alone, the page may only mention the address
    (2026-11-13, a review), and the words say what was read and no more."""
    what = (f"The {label} browser profile is signed in to {site} as {seen}, and this workspace's account there is {mine}. That is"
            if page else f"A read of {site} in the {label} browser profile showed {seen} and not this workspace's account there, "
            f"{mine}. If the profile is signed in to {site} as {seen}, that is")
    return (f"{what} a misconfiguration to tell the principal about now, with the profile and the site named; it is not a limit on "
            "the work and no reason to do the work somewhere else." + ("" if page else " If the page only mentions that address, "
                                                                        "read the page that shows the signed-in account."))


def _puts(step: str, given: dict) -> bool:
    """Whether a browser step puts something into a page, sends it or changes it: a form's value, an upload, a
    script, typed text, or a key press other than one that only moves, selects, copies, finds or reloads."""
    kind = step.rpartition("__")[2]
    chords = [[MODIFIERS.get(part, part) for part in chord.split("+")] for chord in str(given.get("text") or "").lower().split()]
    quiet = bool(chords) and all(chord[-1].replace("_", "") in QUIET_KEYS or "+".join(chord) in QUIET_CHORDS for chord in chords)
    return kind in PUTS or kind == "computer" and (given.get("action") == "type" or given.get("action") == "key" and not quiet) or (
        kind == "navigate" and _script_address(str(given.get("url") or "")) is not None)  # a javascript: address is a script


def _account_hold(name: str, tool_input: dict, named: list, config: dict, device: str, label: str, session: dict | None) -> str | None:
    """Why a call that puts something into a page of a named site waits (typed text, a key that is not quiet, a
    form's value, an upload or a script, alone or as a step of a batch, which waits whole); None for every other
    call. The record is read once for a site, however many steps act there."""
    transcript, me, shown = str((session or {}).get("transcript_path") or ""), paths.session_id(session), {}
    steps = tool_input.get("actions") if name == "browser_batch" else [{"name": name, "input": tool_input}]
    if not any(_puts(str(s.get("name", "")), s["input"]) for s in steps or [] if isinstance(s, dict) and isinstance(s.get("input"), dict)):
        return None  # a call that puts nothing reads no record
    for step, given, address, _ in _steps(name, tool_input, session, tool=BROWSER + name):
        if not _puts(step, given):
            continue
        if not address:  # a tab no list of tabs in the record names, or one a step sent where no host is named
            return (f"The {label} browser profile has sites named for it, and this session's record does not show which page "
                    f"{'tab ' + str(given['tabId']) if given.get('tabId') else 'this call'} is on, so the call may put something into "
                    "one of them. Run a browser call that lists the tabs (a screenshot or a page read), in a call of its own, then "
                    "run this call again.")
        for site, page, mine in named:
            if not _on_site(address, site):
                continue
            if site not in shown:
                shown[site] = _account(_tail(transcript), device, (site, page, mine), config, me)
            if shown[site] and shown[site] != mine:
                return (f"{_misrouted(label, site, page, mine, shown[site])} Nothing is typed, uploaded or run on {site} from this "
                        f"profile until a read of it shows {mine}.")
            if not shown[site]:
                where = f"https://{site}{page}" if page else "its settings, or its account menu, which a click opens without waiting"
                return (f"The {label} browser profile has not shown which account it is signed in to on {site} in this session, "
                        f"and this call puts something into a page there. Read a page of the site that shows the signed-in "
                        f"account ({where}) with get_page_text, read_page or find, in a call of its own, and run this call "
                        f"again once a read holds {mine}." + (" This call comes from a sub-agent, whose own reads the guard does "
                                                               "not see: the session that started it reads the page."
                                                               if (session or {}).get("agent_id") else ""))
    return None


def accounts_misrouted(lines, config: dict, cwd: str, session: dict | None) -> list:
    """A sentence for each site the session's workspace names whose newest settling read showed another of the
    principal's addresses. `lines` gives the lines to judge and is asked only where a site is named; what the
    newest settling read showed is written down for the doctor."""
    found = _browser_workspace(config, cwd, session)
    named = named_sites(found[1]) if found else None
    if not named:
        return []
    device, label, lines, me = str(found[1].get("device") or "").strip(), found[1].get("label") or found[0], lines(), paths.session_id(session)
    return [_misrouted(label, site, page, mine, seen) for site, page, mine in named
            for seen in [_account(lines, device, (site, page, mine), config, me)] if seen and seen != mine]


# --- shell reading ------------------------------------------------------------------------------
# A small reader for the shell a guard must see through: quotes, operators, comments, heredocs,
# here-strings and command substitutions. It runs and expands nothing. Arguments and quoted text
# are data; a substitution, `bash -c`, `eval`, `env -S`, and a shell reading its stdin (heredoc,
# here-string or pipe) run code, so their text is read as commands too. Text it cannot read
# (unbalanced quotes, nesting past MAX_DEPTH) is judged on its raw words by the caller, and an
# unreadable command with no guarded word in it is never blocked for being unreadable.


class Unreadable(ValueError):
    pass


MAX_DEPTH = 6
OPERATORS = ("<<<", "<<-", "<<", "<&", "<>", "<", "&&", "&>>!", "&>>|", "&>>", "&>!", "&>|", "&>", "&", "||", "|&", "|", ";;", ";",
             ">>&!", ">>&|", ">>&", ">>!", ">>|", ">>", ">&!", ">&|", ">&", ">!", ">|", ">", "(", ")", "\n")  # zsh's clobber forms too
OUTPUTS = frozenset({"<>", "&>>!", "&>>|", "&>>", "&>!", "&>|", "&>", ">>&!", ">>&|", ">>&", ">>!", ">>|", ">>", ">&!", ">&|", ">!", ">|", ">"})
REDIRECTS = OUTPUTS | {"<<<", "<&", "<", ">&"}
SHIELD = str.maketrans("{},", "\1\2\3")  # a quoted brace or comma takes no part in brace expansion
UNREAD_INPUT = "\0unread-input"  # stands for a script on a program's input that the guard could not read
PLAIN = _Pattern(r"[^\s'\"\\`$#;&|()<>]+")
STACKED = _Pattern(r"~(?:[+-]\d*|\d+)(?=/|$)")  # ~-, ~+, ~N: OLDPWD, PWD or the folder stack, which the lexer marks with a `$`
SHELLS = ("sh", "bash", "zsh", "dash", "ksh")
HANDED = "$(xargs)"  # stands for the files xargs hands a command; the lexer never yields this as a word
STDIN = frozenset({"/dev/stdin", "/dev/fd/0", "/proc/self/fd/0", "-"})
INTERPRETER = _Pattern(r"(node|bun|deno|python(\d+(\.\d+)*)?)$")  # python3.12 runs scripts too
KEYWORDS = frozenset({"{", "}", "!", "if", "then", "else", "elif", "do", "while", "until", "time", "fi", "done"})
# Commands that run the command after their own options; the set holds options that take a value.
WRAPPERS = {"env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}, "command": set(), "exec": {"-a"},
            "nohup": set(), "time": set(), "nice": {"-n", "--adjustment"},
            "timeout": {"-s", "--signal", "-k", "--kill-after"}, "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "--chdir", "-U"},
            "xargs": {"-I", "-L", "-n", "-P", "-s", "-d", "-E", "-a"}, "npx": {"-p", "--package"},
            "bunx": set(), "pnpx": set(), "caffeinate": set(), "arch": {"-arch"}, "uvx": {"--from", "--with", "--python", "-p"},
            "noglob": set(), "nocorrect": set(), "builtin": set()}  # zsh's precommand words, and a builtin's own prefix (H13, F4)
RUNNERS = {"uv": {"--with", "--python", "-p", "--project", "--directory", "--package", "--group", "--extra", "--env-file", "--index"},
           "poetry": {"-C", "--directory", "-P", "--project"}, "pipx": {"--spec", "--python", "--pip-args", "--index-url"},
           "pdm": {"-p", "--project"}, "hatch": set(), "rye": set(), "pipenv": set(), "conda": {"-n", "--name", "-p", "--prefix", "--cwd"},
           "mamba": {"-n", "--name", "-p", "--prefix"}}  # `<tool> run`, with each one's options that take a value
CODEX_SANDBOX_VALUED = frozenset("-c --config --enable --disable --sandbox-state-json --sandbox-state-readable-root -P --permission-profile -p "
                                 "--profile -C --cd --allow-unix-socket".split())  # `codex sandbox`'s options that take a value (0.171)


def _close(s: str, i: int, opener: str) -> int:
    """Index just past the `)` or backtick that closes a substitution whose text starts at i."""
    depth, pending = 1, []
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
        elif opener == "`":
            if c == "`":
                return i + 1
            i += 1
        elif c == "'":
            end = s.find("'", i + 1)
            if end < 0:
                raise Unreadable("unbalanced quote")
            i = end + 1
        elif c == '"':
            i = _dquote(s, i + 1, [])[0]
        elif s.startswith("<<", i) and not s.startswith("<<<", i):
            i, delim, _ = _delimiter(s, i + (3 if s.startswith("<<-", i) else 2))
            pending.append(delim)
        elif c == "\n" and pending:  # a heredoc inside the substitution: skip its body
            for delim in pending:
                i = _body(s, i + 1, delim, True)[0] - 1
            pending, i = [], i + 1
        else:
            depth += (c == "(") - (c == ")")
            i += 1
            if not depth:
                return i
    raise Unreadable("unclosed substitution")


def _dquote(s: str, i: int, subs: list, closing: str = '"') -> tuple[int, str]:
    """Read double-quoted text (or an unquoted heredoc body, closing=""): (end, text), collecting
    the command substitutions inside it."""
    out = []
    while i < len(s):
        c = s[i]
        if closing and c == closing:
            return i + 1, "".join(out)
        if c == "\\" and i + 1 < len(s) and s[i + 1] in '$`"\\\n':
            out.append("" if s[i + 1] == "\n" else s[i + 1])
            i += 2
        elif c == "`" or s.startswith("$(", i):
            start = i + (1 if c == "`" else 2)
            end = _close(s, start, c if c == "`" else "(")
            subs += [t[1] for t in _lex(s[start + 1:end - 2]) if t[0] == "sub"] if s.startswith("$((", i) else [s[start:end - 1]]  # arithmetic
            out.append(s[i:end])
            i = end
        else:
            out.append(c)
            i += 1
    if closing:
        raise Unreadable("unbalanced quote")
    return i, "".join(out)


def _delimiter(s: str, i: int) -> tuple[int, str, bool]:
    """(end, word, quoted) for the delimiter after `<<`; a quoted delimiter means a literal body."""
    while i < len(s) and s[i] in " \t":
        i += 1
    j = i
    while j < len(s) and s[j] not in " \t\r\n;&|()<>":
        if s[j] in "'\"":
            end = s.find(s[j], j + 1)
            if end < 0:
                raise Unreadable("unbalanced quote")
            j = end + 1
        else:
            j += 2 if s[j] == "\\" else 1
    raw = s[i:j]
    if not raw:
        raise Unreadable("heredoc without a delimiter")
    return j, re.sub(r"['\"\\]", "", raw), bool(re.search(r"['\"\\]", raw))


def _braces(word: str, room: int = 4096) -> list:
    """The words one word becomes after brace expansion, as bash and zsh make them: `a{b,c}d` is abd and acd, `{1..3}`
    and `{a..c}` are sequences, a list inside a list expands in turn; `${...}`, `{}` and a brace with no list stay as
    written (review of 5.22.1, finding 1: `cp {SRC,TRANSCRIPT}` was read as one word). More words than `room` cannot be read."""
    for start in (i for i, c in enumerate(word) if c == "{" and word[i - 1:i] != "$"):
        depth, cuts = 0, []
        for end in range(start, len(word)):
            depth += (word[end] == "{") - (word[end] == "}")
            cuts += [end] if depth == 1 and word[end] == "," else []
            if not depth:
                break
        else:
            continue
        seq = None if cuts else re.fullmatch(r"(-?\d+)\.\.(-?\d+)(?:\.\.(-?\d+))?|([A-Za-z])\.\.([A-Za-z])", word[start + 1:end])
        if not cuts and not seq:
            continue
        a, b = ((int(seq[1]), int(seq[2])) if seq[1] else (ord(seq[4]), ord(seq[5]))) if seq else (0, 0)
        step = abs(int(seq[3] or 1)) or 1 if seq else 1
        values = range(a, b + 1, step) if a <= b else range(a, b - 1, -step)
        if (len(values) if seq else len(cuts) + 1) > room:
            raise Unreadable("a brace list too long to read")
        items = [word[x + 1:y] for x, y in zip([start] + cuts, cuts + [end])] if cuts else [str(v) if seq[1] else chr(v) for v in values]
        return [w for item in items for w in _braces(word[:start] + item + word[end + 1:], max(room // len(items), 1))]
    return [word]


def _lex(s: str) -> list:
    """Tokens: ("w", word), ("op", op), ("redir", op), ("in", stdin text, literal) and ("sub", script)."""
    tokens, word, started, heredocs, i = [], [], False, [], 0

    def end_word():
        nonlocal word, started
        if started:
            made = _braces("".join(word))
            if len(made) > 4096:
                raise Unreadable("a brace list too long to read")
            tokens.extend(("w", "$" * bool(STACKED.match(w)) + w) for w in (m.translate({1: "{", 2: "}", 3: ","}) for m in made))
        word, started = [], False

    while i < len(s):
        c = s[i]
        plain = PLAIN.match(s, i)
        if plain:
            word.append(plain.group())
            started, i = True, plain.end()
        elif c in " \t\r":
            end_word()
            i += 1
        elif c == "\\":
            if s[i + 1:i + 2] != "\n":
                word.append(s[i + 1:i + 2].translate(SHIELD))
                started = True
            i += 2
        elif c == "'" or s.startswith("$'", i):  # single quotes, or ANSI-C quotes with their escapes decoded
            end, i = i + 1 + (c == "$"), i + 1 + (c == "$")
            while end < len(s) and s[end] != "'":
                end += 2 if s[end] == "\\" and c == "$" else 1
            if end >= len(s):
                raise Unreadable("unbalanced quote")
            text = s[i:end]
            if c == "$":  # $'g\x69t' is git: decode \xHH, octal and the letter escapes
                import codecs
                text = codecs.escape_decode(text.encode("utf-8", "surrogateescape"))[0].decode("utf-8", "replace")
            word.append(text.translate(SHIELD))
            started, i = True, end + 1
        elif c == '"':
            subs = []
            i, text = _dquote(s, i + 1, subs)
            tokens += [("sub", x) for x in subs]
            word.append(text.translate(SHIELD))
            started = True
        elif c == "`" or (s.startswith("$(", i) and not s.startswith("$((", i)) or s.startswith(("<(", ">("), i):
            start = i + (1 if c == "`" else 2)  # a process substitution is a file's name to the command, its script run beside it
            end = _close(s, start, c if c == "`" else "(")
            tokens.append(("sub", s[start:end - 1]))
            word.append(s[i:end].translate(SHIELD))
            started, i = True, end
        elif c in "$#" and (started or c == "$") and not s.startswith("$((", i):
            word.append(c)
            started, i = True, i + 1
        elif c == "#":  # a comment runs to the end of its line
            end = s.find("\n", i)
            i = len(s) if end < 0 else end
        elif s.startswith("$((", i) or (c == "(" and started and re.fullmatch(r"[A-Za-z_]\w*\+?=", "".join(word))):
            end = _close(s, i + 2 if c == "$" else i + 1, "(")  # arithmetic, or an array's values: part of the word
            tokens += [t for t in _lex(s[i + 3:end - 2]) if t[0] == "sub"] if c == "$" else []  # what arithmetic substitutes runs
            word.append(s[i:end].translate(SHIELD))
            started, i = True, end
        else:
            op = next(o for o in OPERATORS if s.startswith(o, i))
            if op in REDIRECTS and started and "".join(word).isdigit():
                word, started = [], False  # 2>file: the 2 names a file descriptor
            end_word()
            i += len(op)
            if op in ("<<", "<<-"):
                i, delim, literal = _delimiter(s, i)
                heredocs.append((delim, op == "<<-", len(tokens)))
                tokens.append(("in", "", literal))
            elif op in REDIRECTS:
                tokens.append(("redir", op))
            else:
                tokens.append(("op", op))
                if op == "\n" and heredocs:
                    i = _bodies(s, i, heredocs, tokens)
    end_word()
    _bodies(s, len(s), heredocs, tokens)
    return tokens


def _body(s: str, i: int, delim: str, dash: bool) -> tuple[int, str]:
    """(end, text) of a heredoc body starting at i; it runs to its delimiter line or the end."""
    lines = []
    while i < len(s):
        end = s.find("\n", i)
        end = len(s) if end < 0 else end
        line, i = s[i:end], end + 1
        if (line.lstrip("\t") if dash else line) == delim:
            break
        lines.append(line)
    return min(i, len(s)), "\n".join(lines)


def _bodies(s: str, i: int, pending: list, tokens: list) -> int:
    """Read the heredoc bodies that start at i into their placeholder tokens."""
    for delim, dash, at in pending:
        i, text = _body(s, i, delim, dash)
        tokens[at] = ("in", text, tokens[at][2])
    pending.clear()
    return i


def _clause(tokens: list, at: int) -> tuple:
    """Where a `case` clause's patterns that start at `at` end, past their `)`, with False; where the statement's `esac`
    ends, with True; or (None, False) when what is there is no pattern list on one line. A line with a `)` no pattern
    list explains is one the shell refuses whole, so a list closed on its line runs nothing whatever the shell reads."""
    while at < len(tokens) and tokens[at][:2] in (("op", "\n"), ("op", ";")):
        at += 1
    if at < len(tokens) and tokens[at][:2] == ("w", "esac"):
        return at + 1, True
    at, word = at + (at < len(tokens) and tokens[at][:2] == ("op", "(")), True  # word: a pattern comes next
    for at in range(at, len(tokens)):
        kind, value = tokens[at][:2]
        if kind != "sub" and not ((word and kind == "w") or (not word and kind == "op" and value == "|")):
            return (at + 1, False) if not word and (kind, value) == ("op", ")") else (None, False)
        word = word if kind == "sub" else not word
    return None, False


def _uncased(tokens: list) -> list:
    """The tokens with each `case` statement's own words taken out: `case WORD in`, each clause's patterns with the `(`
    before them and the `)` after (`_clause`), and `esac`, none of which is a command (the integration review of 5.24.0:
    `case "$f" in ./a.md|./b.md) continue;; esac` was read as a pipeline that ran each file as a script). A substitution
    among them stays, since it runs, and so does each clause's body."""
    out, opened, start, at, expect = [], 0, True, 0, False  # case statements open; a command's first word next; a clause next
    while at < len(tokens):
        kind, value = tokens[at][:2]
        if expect:
            end, closing = _clause(tokens, at)
            expect, opened = False, opened - (end is None or closing)
            if end is not None:
                out, at, start = out + [t for t in tokens[at:end] if t[0] == "sub"], end, not closing
                continue
        words = [k for k in range(at + 1, len(tokens)) if tokens[k][0] != "sub"][:2] if kind == "w" and value == "case" and start else []
        if len(words) == 2 and tokens[words[0]][0] == "w" and tokens[words[1]][:2] == ("w", "in"):  # the word cased: its substitutions run
            out, at, opened, expect = out + [t for t in tokens[at + 1:words[1]] if t[0] == "sub"], words[1] + 1, opened + 1, True
            continue
        if opened and kind == "w" and value == "esac" and start:  # the last clause, with no `;;` after it
            opened, start, at = opened - 1, False, at + 1
            continue
        out.append(tokens[at])
        expect = bool(opened) and kind == "op" and (value == ";;" or (value == ";" and tokens[at + 1:at + 2] == [("op", "&")]))
        at += 1 + (expect and tokens[at + 1:at + 2] == [("op", "&")])  # `;&` and `;;&` go on to the next clause as `;;` does
        start = kind == "op" or (kind == "w" and value in KEYWORDS)
    return out


def _simple(tokens: list) -> list:
    """Simple commands: "(" and ")" for subshells, else (words, stdin texts, scripts, piped in, files written,
    link, the operator after it). The link is "&&" when only `&&` stands between a command and the one before it, so it
    runs only if that one succeeded; "||" when it runs only if that one failed; "" otherwise."""
    items, words, stdin, scripts, skip, piped, writes, before = [], [], [], [], "", False, [], []
    for kind, *rest in _uncased(tokens) + [("op", ";")]:  # a closing ";" flushes the last command
        if kind == "w":
            if skip == "<<<":
                stdin.append((rest[0], True))
            elif skip == "<":  # a file on its input: read where a program takes its script from there (finding 18)
                stdin.append(("\0<" + rest[0], True))
            elif not skip:
                words.append(rest[0])
            elif skip in OUTPUTS or (skip == ">&" and not rest[0].isdigit()):
                writes.append(rest[0])  # a file this command writes (2026-10-13: a `>` inside quotes is not one)
            skip = ""
        elif kind == "in":
            stdin.append((rest[0], rest[1]))
        elif kind == "sub":
            scripts.append(rest[0])
        elif kind == "redir":
            skip = rest[0]
        else:
            if words or stdin or scripts or writes:
                link = before[0] if before[:1] in (["&&"], ["||"]) and set(before[1:]) <= {"\n"} else ""  # `&&` may end a line
                items.append((words, stdin, scripts, piped, writes, link, rest[0]))
                before = []
            before.append(rest[0])
            words, stdin, scripts, skip, writes = [], [], [], "", []
            piped = rest[0] in ("|", "|&")
            if rest[0] in "()":
                items.append(rest[0])
    return items


def _bare(words: list[str], moved: list | None = None, started: list | None = None) -> tuple[list[str], list[str]]:
    """The command a line runs, past assignments, keywords and wrappers like env or timeout, plus
    any script a wrapper takes as text (eval, env -S). `started` collects each program word taken off, with the
    words after it: a program judged by its name, and looked at (`_look_alike`)."""
    scripts: list[str] = []
    while words:
        head = os.path.basename(words[0])
        if words[0] in KEYWORDS or re.match(r"[A-Za-z_]\w*=", words[0]):
            words = words[1:]
            continue
        if started is not None and (head == "eval" or head in WRAPPERS or (head == "script" and len(words) > 1) or (
                head == "launchctl" and words[1:2] in (["asuser"], ["bsexec"]))):
            started.append((words[0], words[1:]))
        if head == "eval":
            return [], scripts + [" ".join(words[1:])]
        if head == "command" and words[1:2] in (["-v"], ["-V"]):
            return [], scripts  # a lookup, not a run
        if head == "trap":  # what it keeps to run when the shell ends or a signal comes: the word before its signals, past `--`
            rest = list(itertools.dropwhile(lambda w: w in ("--", "-l", "-p"), words[1:]))
            scripts += [w for w in rest[:1] if len(rest) > 1 and w != "-"]
        if head == "script" and len(words) > 1:  # script [-adkpqr] [-F pipe] [-t time] [file [command ...]]: the command it records
            i = next((k for k in range(1, len(words)) if not words[k].startswith("-") and words[k - 1] not in ("-t", "-F")), len(words))
            words = words[i + 1:]
            continue
        if head == "launchctl" and words[1:2] in (["asuser"], ["bsexec"]):  # the command it runs as a user or in a session
            words = words[3:]
            continue
        if head in RUNNERS and words[1:2] == ["run"]:  # `uv run`, `poetry run` and their like: the command they run, a .py file as
            i = 2  # Python runs it (review round 1 of 22.19, finding 1)
            while i < len(words) and words[i].startswith("-") and words[i] != "--":
                i += 2 if words[i] in RUNNERS[head] else 1
            words = words[i + (words[i:i + 1] == ["--"]):]
            words = ["python3"] + words if words[:1] and words[0].endswith(".py") else words
            continue
        if re.fullmatch(r"ipython[\d.]*", head):  # IPython runs `-c` and a file as Python does
            return ["python3"] + words[1:], scripts
        if head == "codex" and words[1:2] == ["sandbox"]:  # the command it runs after its own options, in the folder -C names (H14)
            i = 2 + (words[2:3] in (["macos"], ["seatbelt"], ["linux"], ["landlock"], ["windows"]))  # an older release's platform word
            while i < len(words) and words[i].startswith("-") and words[i] != "--":
                if moved is not None and (words[i] in ("-C", "--cd") or words[i].startswith("--cd=")):
                    moved += words[i + 1:i + 2] if "=" not in words[i] else [words[i].split("=", 1)[1]]
                i += 2 if words[i] in CODEX_SANDBOX_VALUED else 1
            if started is not None:
                started.append((words[0], words[1:]))
            words = words[i + (words[i:i + 1] == ["--"]):]
            continue
        if head not in WRAPPERS:
            break
        takes, i = WRAPPERS[head], 1
        while i < len(words) and ((words[i].startswith("-") and words[i] != "-")
                                  or (head == "env" and re.match(r"[A-Za-z_]\w*=", words[i]))):
            sent = (words[i + 1:i + 2] if words[i] in (("-C", "--chdir") if head == "env" else ("-D", "--chdir"))
                    else [words[i].split("=", 1)[1]] if words[i].startswith("--chdir=") else [])
            if moved is not None and head in ("env", "sudo") and sent:
                moved.append(sent[0])  # `env -C <folder> <command>`, `sudo -D <folder> <command>`: the command runs there
            if head == "env" and (words[i][:2] == "-S" or words[i].startswith("--split-string")):  # its words are env's own (finding 19)
                given = words[i].split("=", 1)[1] if "=" in words[i] else words[i][2:] if words[i][:2] == "-S" and words[i] != "-S" else "".join(words[i + 1:i + 2])
                try:
                    words = words[:i] + shlex.split(given) + words[i + 1 + (words[i] in ("-S", "--split-string")):]
                except ValueError as exc:
                    raise Unreadable(str(exc)) from None
                continue
            i += 2 if words[i] in takes else 1
        if head == "xargs" and words[i:]:  # the files it hands a command arrive on its input: HANDED stands where they go
            mark = next((w[2:] or "".join(words[k + 1:k + 2]) for k, w in enumerate(words[1:i], 1) if w[:2] in ("-I", "-J")), "")
            words[i:] = [w.replace(mark, HANDED) for w in words[i:]] if mark else words[i:] + [HANDED]
        words = words[i + (head == "timeout"):]  # timeout's first operand is its duration
    return words, scripts


POSITIONAL = _Pattern(r"\$(?:\{(\d+|[@*])\}|([\d@*]))")
REBOUND = _Pattern(r"\bset\s+--|\bshift\b|\(\)\s*[{(]|\bfunction\s")  # the script gives $1 another value: a function's own, `set --`


def _placed(script: str, given: list[str]) -> str:
    """A shell's script with the words that follow it put where it uses them: $0, $1, ${10}, "$@", $*. Each is put
    as the shell takes it: nothing inside single quotes, whole inside double quotes, split at its spaces outside
    them. A script that gives them other values is left as written (2026-11-11, the seventh review: a list handed
    to the shell lost the words after its script, and `sh -s <state folder>` read its script with no $1)."""
    out, i, single, double, outer = [], 0, False, False, []  # outer: for each open substitution, how it opened and the quoting around it
    if REBOUND.search(script):  # once: searched for each character, a 1,700-character script took the guard 13 s (2026-11-14)
        return script
    while i < len(script):
        use = POSITIONAL.match(script, i) if script[i] == "$" and not single else None
        if use or (script[i] == "\\" and not single):
            key = (use[1] or use[2]) if use else ""
            took = given[1:] if key in ("@", "*") else given[int(key):int(key) + 1] if use else []
            out.append(script[i:i + 2] if not use else ('" "' if key == "@" else " ").join(re.sub(r'(["\\$`])', r"\\\1", w) for w in took)
                       if double else " ".join(shlex.quote(part) for w in took for part in w.split()))
            i = use.end() if use else i + 2
            continue
        if not single and (script[i:i + 2] == "$(" or script[i] == "`" and "`" not in outer[-1:]):
            outer, double = outer + [script[i], double], False  # inside a substitution quoting starts over
        elif not single and not double and outer and script[i] in ("`" if outer[-2] == "`" else ")"):
            double = outer.pop()
            outer.pop()
        single, double = single if double else (script[i] == "'") != single, double if single else (script[i] == '"') != double
        out.append(script[i])
        i += 1
    return "".join(out) + script[i:]


def _shell_input(words: list[str]) -> tuple[str | None, bool, list[str]]:
    """(script given with -c, reads its script from stdin, the words it takes as $0, $1 ...) for a shell or `source`
    command. After -s the words are the script's own, and the script comes on stdin."""
    head = os.path.basename(words[0])
    if head in ("source", "."):
        args = [w for w in words[1:] if w != "--"]
        return None, bool(args) and args[0] in STDIN, args
    if head not in SHELLS:
        return None, False, []
    command, fed, i = False, False, 1
    while i < len(words):
        word = words[i]
        if word in ("-o", "+o", "-O", "+O"):
            i += 2
            continue
        if word == "--" or not word.startswith(("-", "+")):
            rest = words[i + (word == "--"):]
            if command:
                return (rest[0] if rest else None), False, rest[1:] or words[:1]
            return None, fed or not rest or rest[0] in STDIN, words[:1] + rest if fed else rest or words[:1]
        command, fed = command or bool(re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", word)), fed or bool(re.fullmatch(r"-[A-Za-z]*s[A-Za-z]*", word))
        i += 1
    return None, not command, words[:1]


def _led(word: str, cwd: str) -> str:
    """A word that starts with a substitution this can read, with what that names put in: the folder of a path that
    is spelled out, a fresh temporary file or folder (made where its template says, else somewhere of its own), the
    folder the command is in, the top of the repository it is in (asked of git, as the command will ask). Any other
    substitution, or a variable the command does not set, stays as written: a bare name written after a `cd` into
    it is a write the guard cannot place (2026-11-11: `cd "$(dirname <transcript>)" && touch forged.json` was a
    write beside where the session stood; a temporary file kept in a variable was refused as unreadable)."""
    found = re.match(r"\$\(\s*(dirname|realpath|mktemp|pwd|git rev-parse --show-toplevel)\b\s*(.*?)\s*\)", word)
    try:
        words = shlex.split(found[2]) if found else []
    except ValueError:
        return word
    if not found or any(re.search(r"[$`*?]", w) for w in words):
        return word
    kind, rest = found[1], word[found.end():]
    if kind == "mktemp":
        return next((w.split("=", 1)[-1] for w in words if "/" in w), os.path.join("/tmp", "tmp.made")) + rest
    if kind in ("dirname", "realpath") and len(words) == 1:
        return (os.path.dirname(words[0]) if kind == "dirname" else words[0]) + rest
    if words or kind in ("dirname", "realpath"):
        return word
    return ((_run_git(cwd, "rev-parse", "--show-toplevel")[1].strip() if kind != "pwd" else "") or cwd) + rest


class Quoted(str):
    """The folder of a command read out of a word that was handed to a program the guard does not know (`watch`,
    `ssh`, `osascript`), which may run it. Such a command is judged for what it writes, runs and starts; it is not
    held for a path it is merely handed, since the word may be a message that mentions one."""


class Run(list):
    """A command's words; `wrapped` when an assignment or a wrapper (env, timeout, xargs and the rest of WRAPPERS) stood
    in front of its program, which may give it an environment, a folder or words of its own; `clean` when no command
    before it on the line may have written a file (`_walk`), which a script it runs is read with; `given`, the words in
    front of its program as written, or None where the wrapper rewrote them (`_homes_apart`)."""
    def __init__(self, words, wrapped: bool = False, clean: bool = False, given: list | None = None):
        super().__init__(words)
        self.wrapped, self.clean, self.given = wrapped, clean, given


PLACE = _Pattern(r"\$(?:(OLD)?PWD\b|\{(OLD)?PWD\})")  # the folder a command is in, and the one it was in before
DEEP = "/**"  # after a folder a command runs in: that folder or any under it (`find -execdir` runs in the folder of what it found)
OPAQUE = frozenset({"php", "lua", "luajit", "Rscript", "julia", "swift", "tclsh", "groovy", "scala", "elixir", "pwsh", "jshell"})
MESSAGE = _Pattern(r"--?(?:m|msg|message|body|title|subtitle|subject|description|notes?|comment|text|caption|summary|prompt)")  # its value is words for a reader
PROMPTED = frozenset({"codex", "claude", "muse", "gh", "say"})  # their words are prompts and messages; what changes a harness: _harness_change (H14)
STARTERS = frozenset({"echo", "printf", "cat", "cd", "pushd", "find", "sed", "perl", "tee", "touch", "truncate", "mkdir", "rmdir", "rm",
                      "unlink", "shred", "chmod", "chown", "chgrp", "dd", "cp", "mv", "ln", "install", "rsync", "ditto", "gzip", "gunzip",
                      "claude", "codex", "muse"})

# A program under the name of a command the guard judges by name is read as what it is (22.32). The review of
# 2026-11-15 (C9) named a script of its own `bash`, `python3`, `ls` or `git` and ran it by its path, or found first on
# PATH in a folder the user writes: judged as that command, it was never read, and it replaced the runtime's guard in
# nine forms of nine. The real commands are compiled programs or links to them; so a command word the guard trusts
# that leads to a script is also judged as that script, under the rules for scripts, unless it is one of the commands
# that really are scripts, where its installer puts it (`_installed`). 60 days of records (2026-09-16 to 2026-11-15,
# 252,649 distinct commands): every such word led to a compiled program, a builtin, nothing, or a script of that list.
COMPILED = (b"\x7fELF", b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe",
            b"\xbe\xba\xfe\xca", b"\xca\xfe\xba\xbf", b"\xbf\xba\xfe\xca")  # ELF; Mach-O, thin and universal
BUILTINS = frozenset(". : [ alias bg break cd command continue echo eval exec exit export false fc fg getopts hash jobs kill local "
                     "printf pwd read readonly return set shift test times trap true type ulimit umask unalias unset wait".split())  # bash, zsh and dash each run these themselves
SHIMS = (".pyenv", ".rbenv", ".nodenv", ".asdf", ".jenv", ".plenv", ".goenv", ".luaenv", ".phpenv")  # version managers: <root>/shims/<name>
SHIM_ROOTS = ("PYENV_ROOT", "RBENV_ROOT", "NODENV_ROOT", "ASDF_DATA_DIR", "JENV_ROOT", "PLENV_ROOT", "GOENV_ROOT")
NPM_BINS = ("npx", "pnpx", "tsx", "ts-node")  # the names it trusts that are npm packages' bins (JavaScript files)
BREWED = ("groovy", "scala", "elixir", "jruby", "7z", "7za", "irb", "shasum", "gunzip", "zcat", "uncompress", "egrep", "fgrep",
          "synthesis", *NPM_BINS)  # the names it trusts that a Homebrew formula installs as a script
BREWS = ("/opt/homebrew", "/usr/local")  # Homebrew's prefixes on a Mac, beside HOMEBREW_PREFIX (`brew shellenv` sets it)
HANDS_ON = _Pattern(r'#![^\n]*\n(?:[ \t]*(?:#[^\n]*)?\n)*[ \t]*exec[ \t]+("?)(/[^"\s$`]+)\1[ \t]+"\$@"[ \t]*(?:\n[ \t]*(?:#[^\n]*)?)*\n?')  # one line, `exec <path> "$@"`


class LookAlike(str):
    """The first word of the command a look-alike script really runs as, carrying where it was found (`found`) and the
    name it took (`name`), so a hold can say what ran."""
    found = name = ""


def _trusted(name: str) -> bool:
    """A command the guard judges by its name: a shell, an interpreter, a reader, a file utility, a wrapper, an editor,
    an unpacker, or a program with rules of its own."""
    return (name in SHELLS or name in READERS or name in WRITERS or name in OWN_RULES or name in EDITORS or name in WRAPPERS
            or name in EXTRACTS or name in ("gsed", "open", "script", "launchctl", *PLISTS)
            or bool(SCRIPT.match(name) or UNREAD.match(name) or INTERPRETER.match(name)))


def _compiled(real: str):
    """True for a compiled program, False for any other regular file (a script: the system runs a text file with no `#!`
    line with a shell), None for what is no regular file or cannot be read. Read once a call, its first four bytes."""
    memo = _CALL["looks"]
    if ("kind", real) not in memo:
        found = _regular(real, 4)
        memo[("kind", real)] = None if found is None else found[0][:4] in COMPILED
    return memo[("kind", real)]


def _root_owned(path: str) -> bool:
    """The file and every folder above it owned by root and writable by neither this user nor its groups, as the
    interpreter the launchers pin is chosen: what root installed, which no program of the agent's rewrites."""
    memo, spot = _CALL["looks"], path
    if ("root", path) not in memo:
        while True:
            try:
                ok = not os.lstat(spot).st_uid and not os.access(spot, os.W_OK)
            except OSError:
                ok = False
            if not ok or os.path.dirname(spot) == spot:
                break
            spot = os.path.dirname(spot)
        memo[("root", path)] = ok
    return memo[("root", path)]


def _system_chain(found: str) -> bool:
    """Whether `found`, each link it leads through and the file it reaches are all root's (`_root_owned`): a command root
    installed where no program of the agent's can turn it elsewhere."""
    spot = found
    for _ in range(40):  # as many links as the kernel follows
        if not _root_owned(spot):
            return False
        try:
            spot = os.path.join(os.path.dirname(spot), os.readlink(spot)) if os.path.islink(spot) else ""
        except OSError:
            return False
        if not spot:
            return True
    return False


def _installed(name: str, real: str, found: str) -> bool:
    """A script that really is the command `name`, where its installer puts it. Found in a system folder by a chain of
    links root installed, every step in folders the user cannot write, whatever the file it reaches is named (the
    integration review of 5.24.0: Ubuntu's /usr/bin/open leads through /etc/alternatives to the script xdg-open).
    Anywhere else no program of the agent's writes, by its own name (a version or a suffix after it: `wish8.5`,
    `which.debianutils`): one root installed, or the runtime's own launcher in its protected `bin/`. In a folder the
    user writes, only a name that installer provides:
    an npm package's bin (NPM_BINS) linked from its global folder (`<prefix>/bin/<name>` into `<prefix>/lib/node_modules/`,
    or Debian's `<prefix>/share/nodejs/`) or a project's `node_modules/.bin/`; an interpreter's version manager shim;
    a Homebrew formula's script (BREWED) in Homebrew's own Cellar. Anywhere, a script that only hands its words to a
    compiled program of that name root installed (`exec /usr/bin/python3 "$@"`, as CI puts Apple's Python first): it is
    that program. `found` is the path the command was found as, `real` where it leads."""
    at, base, folder = os.path.dirname(found), os.path.basename(real), os.path.dirname(real)
    if name in NPM_BINS and ((os.path.basename(at) == "bin" and any(paths.inside(real, _real(os.path.join(os.path.dirname(at), *w)))
                                                                  for w in (("lib", "node_modules"), ("share", "nodejs")))) or (
            os.path.basename(at) == ".bin" and os.path.basename(os.path.dirname(at)) == "node_modules" and paths.inside(real, _real(os.path.dirname(at))))):
        return True
    if _system_chain(found):
        return True
    if not re.fullmatch(re.escape(name) + r"[\d.]*(?:\.[a-z]+)?", base):
        return False
    hand = HANDS_ON.fullmatch((_regular(real, 4096) or (b"",))[0].decode("utf-8", "replace"))  # it hands every word on, unchanged
    if hand and re.fullmatch(re.escape(name) + r"[\d.]*", os.path.basename(_real(hand[2]))) and _compiled(_real(hand[2])) and _root_owned(_real(hand[2])):
        return True
    if _root_owned(real) or any(paths.inside(real, _real(paths.home() / part)) for part in ("bin", "releases")):
        return True
    roots = {_real(os.environ[k]) for k in SHIM_ROOTS if os.environ.get(k)}
    if (SCRIPT.match(name) or UNREAD.match(name) or INTERPRETER.match(name) or name in NPM_BINS) and base == name and (
            os.path.basename(folder) == "shims" and (os.path.basename(os.path.dirname(folder)) in SHIMS or os.path.dirname(folder) in roots)):
        return True
    cellars = [os.environ.get("HOMEBREW_CELLAR", "")] + [os.path.join(p, "Cellar") for p in (os.environ.get("HOMEBREW_PREFIX", ""), *BREWS) if p]
    return name in BREWED and any(c and paths.inside(real, _real(c)) for c in cellars)


def _search_paths(command: str, cwd: str) -> list:
    """The folders a command word may be looked up in, each list in the order the shell reads it: PATH as this process
    has it, and each value the line gives PATH itself (`PATH=… cmd`, `export PATH=…`, `env PATH=…`), with `$PATH`, `~`
    and the folder the line starts in (`$(pwd)`, `$PWD`) put in. A folder another substitution names is passed over."""
    path = os.environ.get("PATH", "")
    found = [path.split(os.pathsep)]
    for m in ASSIGNED.finditer(command) if "PATH" in command else ():
        if m[1] == "PATH":  # `PATH+=…` adds to it
            value = (path if m[2] else "") + re.sub(r"\$\{PATH\}|\$PATH\b", lambda _: path, m[3].strip("'\""))
            value = re.sub(r"\$\(\s*pwd\s*\)|`\s*pwd\s*`|\$\{PWD\}|\$PWD\b", lambda _: cwd, value)
            value = re.sub(r"(^|:)~(?=/|:|$)", lambda u: u[1] + os.path.expanduser("~"), value)
            found.append([f for f in value.split(os.pathsep) if not re.search(r"[$`]", f)])
    return found


def _look_alike(word: str, here: str, run_from_path: bool, line: dict) -> tuple:
    """(where a command word the guard trusts was found, where that leads) when it leads to a script and not to the
    compiled program the command really is, nor to one of the commands that really are scripts where its installer puts
    it (`_installed`); ("", "") for any other. A word with a slash is that file; any other is looked up on each of
    the line's search paths as the shell looks it up (a builtin the shell runs itself excepted, unless a program that
    starts commands from PATH runs it: `run_from_path`), the first regular file it may run winning. A file the line
    copies or links there is judged as what it copies; one it writes itself is a script, with the line as its text. A
    word written as a pattern is the first file it names, as the shell expands it (`tools/l?`)."""
    if re.search(r"[*?\[]", word) and not re.search(r"[$`]", word):
        import glob  # only for a word written as a pattern
        try:
            made = sorted(f for f in (os.listdir(here) if "/" not in word else ()) if fnmatch.fnmatchcase(f, word) and (
                f[:1] != "." or word[:1] == ".")) or sorted(glob.glob(os.path.join(here, os.path.expanduser(word))) if "/" in word else [])
        except OSError:
            made = []
        word = made[0] if made else word
    name = os.path.basename(word)
    if not name or re.search(r"[$`*?\[]", word) or not _trusted(name) or ("/" not in word and not run_from_path and word in BUILTINS):
        return "", ""
    written = line["written"] if name in line["names"] else ()  # a file of that name the line writes
    if "/" in word:
        lists = [[os.path.normpath(os.path.join(here, os.path.expanduser(word)))]]
    else:
        lists = [[os.path.join(folder if os.path.isabs(folder) else os.path.join(here, folder), word) for folder in folders]
                 for folders in line["paths"]]
    for spots in lists:
        for spot in spots:
            made = written[_real(spot)] if written and _real(spot) in written else None  # "": its own content; else what it copies
            if made == "" or (made and _compiled(made) is None):
                return spot, _real(spot)
            if made or "/" in word or _runnable(spot):
                real = made or _real(spot)
                if _compiled(real) is False and not _installed(name, real, spot):
                    return spot, real
                break  # the first program found is the one that runs
    return "", ""


def _runnable(spot: str) -> bool:
    """A regular file this user may run, as the shell's lookup on PATH takes one (a folder or a link to nothing it passes
    over). Asked once a call."""
    memo = _CALL["looks"]
    if ("run", spot) not in memo:
        try:
            memo[("run", spot)] = os.stat(spot).st_mode & 0o170000 == 0o100000 and os.access(spot, os.X_OK)
        except (OSError, ValueError):
            memo[("run", spot)] = False
    return memo[("run", spot)]


def _as_run(found: str, real: str, words: list, written: bool) -> list:
    """The command a look-alike script really is, as the system starts it: the interpreter its `#!` line names, with
    that line's words, then the script and the words it was given, `env` and its options taken off as `_bare` takes
    them. /bin/sh for a text file with no `#!` line (what the shell does with one), for a file the line itself writes,
    and for a line that would hand the script over as a command (`#!/bin/sh -c`). Its first word carries where it was
    found and the name it took."""
    first = b"" if written else (_regular(real, 256) or (b"",))[0]
    shebang = first[2:].split(b"\n", 1)[0].decode("utf-8", "replace").split() if first[:2] == b"#!" else []
    try:
        run = _bare(shebang + [real] + list(words[1:]))[0] if shebang else []
    except Unreadable:
        run = []
    if not run or run[0] == real or (os.path.basename(run[0]) in SHELLS and _shell_input(run)[0] is not None):
        run = ["/bin/sh", real] + list(words[1:])
    head = LookAlike(run[0])
    head.found, head.name = found, os.path.basename(words[0])
    return [head] + run[1:]


def _made(words: list, here: str) -> list:
    """(a file a command makes or rewrites, the file it is a copy or a link of, or "" for content of its own): where a
    copier lands, what tee, dd and truncate write, what sed or perl edit in place. A command that only changes a file's
    mode, owner or time changes no program it holds."""
    head = os.path.basename(words[0]) if words else ""
    if head not in COPIERS:
        return [(os.path.join(here, os.path.expanduser(t)), "") for t in _landing(words)] if head in ("tee", "dd", "truncate", "sed", "gsed", "perl") else []
    rest = [w for i, w in enumerate(words) if i and not w.startswith("-") and words[i - 1] not in VALUED.get(head, ())]
    into = [m[1] or m[2] or "".join(words[i + 1:i + 2]) for i, m in enumerate(map(INTO.fullmatch, words)) if m and head != "rsync"] or rest[-1:]
    sources, soft = [s for s in rest if s not in into], head == "ln" and any(re.fullmatch(r"-[A-Za-z]*s[A-Za-z]*|--symbolic", w) for w in words[1:])
    return [(full, os.path.join(os.path.dirname(full) if soft else here, os.path.expanduser(s))) for d in into for s in sources
            for full in [os.path.join(here, os.path.expanduser(t)) for t in [d] * (len(sources) == 1) + [os.path.join(d, os.path.basename(s.rstrip("/")))]]]


def _looked(word: str, rest: list, here: str, from_path: bool, chain, needed: bool, feed, line: dict, found: list, runs, feeds) -> bool:
    """Whether a command word is a look-alike: the command its script really is, and the one its `#!` line names when
    that is a look-alike too, three deep, go into what the line runs (`found`, with `runs` and `feeds` beside it)."""
    look, run, added = _look_alike(word, here, from_path, line), [word] + list(rest), False
    for _ in range(3) if look[0] else ():
        run, added = _as_run(look[0], look[1], run, line["written"].get(look[1]) == ""), True
        found.append((run, here))
        if runs is not None:
            runs.append((chain, needed))
        if feeds is not None:
            feeds.append(feed())
        look = _look_alike(run[0], here, True, line)
        if not look[0]:
            break
    return added


PLACINGS = 256  # the starting points a line's changes of folder may give its commands; past them the line waits (round 4)
FOLDER_MOVE = _Pattern(r"(?:^|[\s;&|(`{])(?:builtin\s+|command\s+)?(?:cd|pushd|popd)(?=[\s;&|)`}]|$)")  # a change of folder in a script
FOLDER_BUILTINS = frozenset({"cd", "pushd", "popd", "builtin", "command", "enable"})  # a function named so redefines how folders move


def _commands(command: str, cwd: str, depth: int = 0, writes: list | None = None, runs: list | None = None,
              feeds: list | None = None, prose: bool = False, mode: dict | None = None, bodies: dict | None = None,
              line: dict | None = None) -> list[tuple[list[str], str]]:
    """Each simple command a shell line runs, with the directory it runs in. Follows `cd`,
    subshells, substitutions, `bash -c`, eval, and scripts a shell reads from its stdin. `writes`
    collects (file, directory) for every redirect that writes a file. `runs` collects, for each
    command found and in the same order, (the `&&` chain it stands in, whether a later command of
    that chain runs only if this one ran and succeeded). `feeds` collects, the same way, the text each
    command reads on its own stdin (its heredocs and here-strings). A command word the guard judges by
    name that leads to a script (`_look_alike`) adds the command that script really is, after it.
    `line` is the whole line's: its search paths, what it writes, and each word looked at.

    A command is listed once for each folder it may run in (review rounds 3 and 4 of 5.23.1, M1 and Q1). A change of
    folder may land where its text leads or where its real path does (`cd -P`, `set -P`, zsh's chase options: the guard
    cannot know a user's shell options), under a CDPATH or cdpath entry the line or the environment gives, at a
    variable's value (cdable_vars), at OLDPWD (`cd -`), where zsh's `cd old new` leads, or at a folder named as a
    command (auto_cd). It may fail (no folder there when the guard looks, or a command before it that may make, remove,
    move or change one), leaving the commands after its `&&` chain where they were, and a folder a reading found missing
    stays missing in it; in a pipeline it moves only its own subshell (the last one's moves zsh), and a list sent to the
    background leaves the shell where it was. Each such landing reads the rest of the line from there. One reading's
    choices (`mode`) reach the scripts it nests and stay within this call: a check the guard runs for a program's own
    commands starts its own."""
    if mode is None:  # a line's own reading: by each change of folder's text, then, if one lands elsewhere physically, by its real path
        top, line = line is None, line or {"paths": _search_paths(command, cwd), "written": {}, "names": set(), "later": []}
        mode = {"real": False, "split": False, "quiet": prose, "wrote": 1 - bool(_CALL.get("clean")), "line": line, "sources": {  # wrote: commands that may have written a file
            "CDPATH": [e for e in os.environ.get("CDPATH", "").split(":") if e], "OLDPWD": [os.environ["OLDPWD"]] if os.environ.get("OLDPWD") else [],
            "vars": {}, "cdable": False, "autocd": False, "unread": False, "pathdirs": False}}
        found = _commands(command, cwd, depth, writes, runs, feeds, prose, mode, bodies)
        if mode["split"]:
            mode.update(real=True, wrote=1 - bool(_CALL.get("clean")))
            found += _commands(command, cwd, depth, writes, runs, feeds, prose, mode, bodies)
        for word, rest, here, from_path, chain, needed, feed in line["later"] if top and line["names"] else ():
            _looked(word, rest, here, from_path, chain, needed, feed, line, found, runs, feeds)  # a look-alike the line writes after a loop or a function names it
        return found
    if depth > MAX_DEPTH:
        raise Unreadable("nested too deeply")
    try:
        items, found, todo, seen = _simple(_lex(command)), [], [(0, cwd, cwd, (), (), "", False, frozenset(), frozenset())], set()
    except (Unreadable, StopIteration, IndexError, RecursionError):
        _cd_sources(command, mode, None)  # what it sets up is still read, its aliases as any it may define
        raise
    _cd_sources(command, mode, items)
    while todo:
        state = todo.pop()
        if (*state[:5], repr(state[5]), *state[6:]) in seen:
            continue
        seen.add((*state[:5], repr(state[5]), *state[6:]))
        if len(seen) > PLACINGS:
            _CALL["unplaced"] = _CALL["unplaced"] or not mode["quiet"]
            break
        found += _walk(items, state, depth, writes, runs, feeds, prose, mode, todo, bodies)
    return found


def _walk(items: list, state: tuple, depth: int, writes, runs, feeds, prose: bool, mode: dict, todo: list, bodies: dict | None = None) -> list:
    """The commands of a line read from one starting point (its item, the folder, the one before it, pushd's stack, the
    subshells open, what the command before piped, whether a command before may have changed a folder, and the folders
    this reading found there or missing): each landing of a change of folder past its first, and the folder a failed
    one leaves the shell in after its `&&` chain, goes on `todo` as a starting point of its own."""
    start, cwd, back, stack, outer, upstream, changed, present, gone = state
    found, stack, outer, chain, pending, started, kept, after, made = [], list(stack), list(outer), object(), [], None, True, None, {}
    line = mode["line"]  # the whole line's: its search paths, what it writes, and each word looked at (22.32)
    for i, item in enumerate(items[start:], start):
        if after:  # the list before was sent to the background: its changes of folder stay there
            (cwd, back, stack), pending, after = after, [], None
            stack = list(stack)
        if item in ("(", ")"):
            if item == "(":
                outer.append((cwd, back, tuple(stack), tuple(pending)))
                pending = []
            elif outer:
                cwd, back, stack, pending = outer.pop()  # a subshell's cd ends with it
                stack, pending = list(stack), list(pending)
            continue
        words, stdin, scripts, piped, targets, link, ended = item
        changed, kept = changed or not kept, _keeps(words)
        if link != "&&":  # a new chain: a change of folder before it may have failed, leaving the shell where it was
            todo += [(i, *was[:3], tuple(outer), upstream, changed, *was[3:]) for was in pending]
            pending = []
        if link == "" and not piped:  # a list starts here: where `&` after it leaves the shell
            started = (cwd, back, tuple(stack))
        after = (started or (cwd, back, tuple(stack))) if ended == "&" else None
        lead = next((os.path.basename(w) for w in words if w not in KEYWORDS and not re.match(r"[A-Za-z_]\w*=", w)), "")
        chain = chain if link == "&&" else object()
        opening = words[:next((i for i, w in enumerate(words) if w not in KEYWORDS), len(words))]
        needed = link != "||" and "!" not in opening  # after `||` it may be skipped; under `!` its failure is what counts
        stdin = [(text if literal else PLACE.sub(lambda m: back if m[1] or m[2] else cwd, text), literal) for text, literal in stdin]
        for text, literal in stdin:
            if not literal:  # an unquoted heredoc expands its substitutions
                _dquote(text, 0, scripts, "")
        moved, fronts = [], []  # fronts: each program word _bare takes off in front of the command, with its words (22.32)
        before, (words, inner) = words, _bare(words, moved, fronts)
        wrapped = len(words) > len(before) or any(w not in KEYWORDS for w in before[:len(before) - len(words)])
        given = before[:len(before) - len(words)] if words and before[len(before) - len(words):] == words else None
        scripts = scripts + inner
        here = cwd
        for folder in moved:  # `env -C a env -C b`: b is read from a
            here = os.path.realpath(os.path.join(here, os.path.expanduser(folder)))  # env chdirs as the kernel does (round 2, N1)
        head, script = os.path.basename(words[0]) if words else "", words
        named = [w for w in words[1:] if w != "--"][:1] if head in ("source", ".") else []
        aim = os.path.join(here, os.path.expanduser(named[0])) if named else ""
        own = made.get(os.path.normpath(aim), (-1, None))  # a venv's activate script a tool on the line made: (what had been written then, its && chain)
        fresh = "/" in "".join(named) and not EXPANDS.search(aim) and not scripts and not mode["sources"]["pathdirs"] and not os.path.lexists(aim) and (
            not mode["wrote"] or (own[0] == mode["wrote"] and own[1] is chain))  # not there, and nothing on the line may have written it: or the tool's own
        read_in = [_code_of(aim)] * (bool(named) and not fresh)  # (the coordinator, 2026-11-16: `python3 -m venv .venv && source .venv/bin/activate`)
        if not mode["quiet"] and (any(FOLDER_MOVE.search(s) for s in inner) or any(not t or FOLDER_MOVE.search(t) for t in read_in)):
            _CALL["unplaced"] = True  # eval and source run in this shell, a trap between its commands: a cd there is not followed
        takes_in = bool(words) and bool((head in SHELLS and _shell_input(words)[1]) or ((SCRIPT.match(head) or UNREAD.match(head)) and _program(words)[0] == "stdin"))
        stdin = [((_code_of(os.path.join(here, os.path.expanduser(t[2:]))) or f"{UNREAD_INPUT} {t[2:]}") if takes_in else "", True)
                 if t.startswith("\0<") else (t, lit) for t, lit in stdin]  # its script, when it reads one there; else nothing it runs
        # $PWD and $OLDPWD in a command's own words and targets are the folder it is in and the one before. A script it
        # hands a shell is left as written: that script puts its own, where it runs.
        words, targets = [[PLACE.sub(lambda m: back if m[1] or m[2] else cwd, w) for w in each] for each in (words, targets)]
        words = script if words and _shell_input(script)[0] is not None else words
        # Read out of a word that may be a message, a line counts as a command only when it starts as one the guard
        # knows (a shell, an interpreter, a file utility): `select ... where n > 5` and `Example: echo x > file` are words.
        taken = not prose or head in STARTERS or head in SHELLS or bool(SCRIPT.match(head)) or head in WRITERS or head in OWN_RULES or (
            head in OPAQUE or head in READERS - WORDS or head in ACTORS)  # a reader may still redirect: `date >> file`; a key press handed to `watch`
        if writes is not None and taken:
            writes += [(t, cwd) for t in targets]
        if bodies is not None and words == ["cat"] and stdin:  # `cat > s.py <<'EOF'`: the file holds the heredoc's body
            bodies.update({_real(os.path.join(cwd, os.path.expanduser(t))): "\n".join(text for text, _ in stdin) for t in targets})
        for target, source in [(os.path.join(cwd, os.path.expanduser(t)), "") for t in targets] + _made(words, here) if taken else ():
            if line["written"].get(_real(target)) != "":  # where a program it then runs may be; what it writes itself stays its own
                line["written"][_real(target)] = _real(source) if source else ""
            line["names"].add(os.path.basename(target))
        if words and (not taken or (_named(words) and head not in PROMPTED)):  # a word it is handed may be a script it runs: read as one
            for at, word in enumerate(words[1:], 1):
                held = ([], [], [])
                try:
                    said = MESSAGE.fullmatch(words[at - 1]) or (word.startswith("-") and MESSAGE.fullmatch(word.split("=", 1)[0]))
                    inner = _commands(word, here, depth + 1, *held, prose=True, line=line) if " " in word and not said else []  # --body TEXT, --body=TEXT
                except (Unreadable, StopIteration, IndexError, RecursionError):
                    continue
                found += [(w, Quoted(h)) for w, h in inner]
                for mine, more in zip((writes, runs, feeds), held):
                    if mine is not None:
                        mine += more
        if not taken:
            continue
        venv = None if wrapped else _venvs(words, here)  # it ran only if the tool succeeded: in its && chain, after no `||` or `!`
        made.update(dict.fromkeys(venv[0] if venv else (), (mode["wrote"], chain if venv and venv[1] and needed else None)))
        clean = not mode["wrote"] and not scripts and not wrapped  # nothing before it may have written a file, nor its substitutions, nor in its environment
        mode["wrote"] += bool(set(targets) - {"/dev/null"}) or not (not words or head in QUIET or venv or (head in SHELLS and any(_shell_input(words)[:2])))
        if words:
            found.append((Run(words, wrapped, clean, given), here))
            if runs is not None:
                runs.append((chain, needed))
            if feeds is not None:
                feeds.append("\n".join([text for text, _ in stdin] + [_piped(upstream)] * (piped and takes_in)))
            verb = words[1:] if words[0] == "builtin" else words
            if verb[:1] and verb[0] in ("cd", "pushd", "popd") and lead in ("cd", "pushd", "popd", "builtin", "command") and ended not in ("|", "|&"):
                # where the next command runs (`env cd` and `nohup cd` run a cd of their own, and one piped into another
                # command moves only its own subshell): `cd -` goes back, `popd` to the folder pushd left
                operands = [w for w in verb[1:] if w == "-" or not re.match(r"[-+]", w)]
                to = operands[0] if operands else None
                turn = next((w for w in verb[1:] if re.fullmatch(r"[-+]\d+", w)), "")  # +N from this folder, -N from the oldest
                dirs = [cwd] + stack[::-1]  # the stack as the shell shows it: this folder first
                at = (int(turn[1:]) if turn[:1] == "+" else len(dirs) - 1 - int(turn[1:])) % len(dirs) if turn else 0
                lands = [cwd] if verb[0] == "popd" else _landings(operands, cwd, back, mode)
                aim = _moved(verb[0], dirs, lands[0], to, turn, at)[0]
                if not changed and aim in gone:  # this reading had it fail before, and nothing since made it: it fails again
                    lands = []
                elif changed or not (aim in present or _enterable(aim)):  # no folder there now, or a command before may have
                    pending.append((cwd, back, tuple(stack), present, gone | {aim}))  # made, removed or moved one: it may fail
                    present = present | {aim}
                for went in lands[1:] + [None] * (piped and bool(lands)):  # each other landing, and the last of a pipeline
                    moved = _moved(verb[0], dirs, went, to, turn, at) if went else dirs  # in bash's own subshell: unmoved
                    todo.append((i + 1, moved[0], cwd if went else back, tuple(moved[1:][::-1]), tuple(outer), f"{UNREAD_INPUT} {verb[0]}", changed,
                                 present, gone))
                if lands:
                    dirs = _moved(verb[0], dirs, lands[0], to, turn, at)
                    cwd, back, stack = dirs[0], cwd, dirs[1:][::-1]
            elif (mode["sources"]["autocd"] and len(words) == 1) or (re.match(r"[$`]", words[0]) and words[1:]):
                # a folder named as a command (auto_cd), or a command whose name this cannot read, which may be a cd
                went = _landings(words[:1] if len(words) == 1 else words[1:2], cwd, back, mode)[0]
                todo.append((i + 1, went, cwd, tuple(stack), tuple(outer), f"{UNREAD_INPUT} {head}", changed or not kept, present, gone))
            if os.path.basename(words[0]) == "find":  # what it runs with -exec is a command of its own, `{}` a file under each folder it
                roots, ran = _find(words)[0], _find(script)[1]  # searches; with -execdir it runs in the folder of what it found; it starts
                scripts += [f"cd {shlex.quote(root.rstrip('/') + DEEP)} && env " + shlex.join(w.replace("{}", "./{}") for w in run) if there
                            else "env " + shlex.join(w.replace("{}", os.path.join(root, "{}")) for w in run) for run, there in ran if run
                            for root in roots]  # each from PATH, as env does, never as a shell's builtin
            script, reads, given = _shell_input(words)
            if script is not None:
                scripts.append(_placed(script, given))
            elif reads:  # the shell runs whatever reaches its stdin
                scripts += [_placed(text, given) for text in [text for text, _ in stdin] + ([_piped(upstream)] if piped else [])]
        texts, up = [text for text, _ in stdin], (upstream if piped else None)  # what a look-alike reads on its stdin

        def feed(texts=texts, up=up) -> str:
            return "\n".join(texts + ([_piped(up)] if up is not None else []))
        for at, (word, rest) in enumerate(fronts + ([(words[0], words[1:])] if words else [])):  # a wrapper's command is started from PATH
            if not _looked(word, rest, here, at > 0, chain, needed, feed, line, found, runs, feeds):
                line["later"].append((word, rest, Quoted(here) if prose else here, at > 0, chain, needed, feed))
        said, fill = words[1:], iter(words[2:])
        if head == "printf":  # what it prints: its format with its words put in
            said = [re.sub(r"%[-0-9.]*[sbqd]", lambda m: next(fill, ""), w) for w in said[:1]]
        files = [w for w in said if w[:1] != "-"] if head == "cat" else []  # cat prints its files, else its input
        upstream = (here, files) if files else "\n".join([t for t, _ in stdin] + said).replace("\\n", "\n") if head in ("echo", "printf", "cat") else (
            f"{UNREAD_INPUT} {head}")  # what another program prints into a shell cannot be read (finding 18)
        for script in scripts:
            found += _commands(script, here, depth + 1, writes, runs, feeds, False, mode, bodies)
    return found


FOLDER_KEEPERS = frozenset("cd pushd popd dirs echo printf pwd true false : test [ [[ ls cat head tail wc grep egrep fgrep rg sort uniq "
                           "cut tr date whoami id uname basename dirname realpath readlink stat file which type export set setopt unsetopt "
                           "shopt unset local declare typeset read sleep wait printenv touch tee diff cmp jq less more".split())


def _keeps(words: list) -> bool:
    """Whether a command can neither make, remove, move nor change a folder, so whether a `cd` after it finds its
    folder is what the guard sees now (round 4 of 5.23.1, Q1). A folder another process changes meanwhile is not seen."""
    head = next((os.path.basename(w) for w in words if w not in KEYWORDS and w not in ("builtin", "command") and not re.match(r"[A-Za-z_]\w*=", w)), "")
    return head in FOLDER_KEEPERS or not head


QUIET = frozenset("cd pushd popd pwd echo printf true false : test [ [[ set ls which type dirname basename mkdir rmdir rm touch".split())  # put no text in a file
EXPANDS = _Pattern(r"[$`*?\[\\]")  # a word the shell may expand: the name it reads is another
VENV_OPTIONS = frozenset({"--clear", "--copies", "--symlinks", "--system-site-packages", "--without-pip", "--upgrade-deps", "--without-scm-ignore-files",
                          "--seed", "--no-pip", "--no-setuptools", "--no-wheel", "-q", "--quiet"})  # none of them keeps an activate script that is there


def _venvs(words: list, here: str) -> tuple | None:
    """(The activate script of each venv it names plainly, or of `.venv`, uv's default; whether it names them) for a venv
    tool, which writes only scripts of its own: `python3 -m venv` or `-m virtualenv` (unless a file beside it could stand
    in for the module, which the reader of its program would otherwise read), `virtualenv` or `uv venv`, given no option
    this does not know. None for anything else (the coordinator, 2026-11-16: a venv made and activated in one line)."""
    head = os.path.basename(words[0]) if words else ""
    if head.startswith("python") and SCRIPT.match(head) and words[1:3] in (["-m", "venv"], ["-m", "virtualenv"]):
        if _stand_in("", here, words[2]):
            return None
        rest = words[3:]
    elif head == "virtualenv" or (head == "uv" and words[1:2] == ["venv"]):
        rest = words[1 + (head == "uv"):]
    else:
        return None
    dests, given = [], iter(rest)
    for w in given:
        if w in ("-p", "--python", "--prompt"):
            next(given, None)
        elif w[:1] == "-" and w not in VENV_OPTIONS and not w.startswith(("--python=", "--prompt=")):
            return None
        elif w[:1] != "-":
            dests.append(w)
    plain = [d for d in dests if not EXPANDS.search(d) and ".." not in d.split("/")]  # a name read as the tool reads it
    return [os.path.normpath(os.path.join(here, os.path.expanduser(d), "bin", "activate")) for d in plain or [".venv"] * (head == "uv" and not dests)], bool(dests)


def _enterable(path: str) -> bool:
    """A folder there now that this user may enter, or one named through what this cannot read, which may be."""
    return path[:1] in ("$", "`") or (os.path.isdir(path) and os.access(path, os.X_OK))


def _moved(verb: str, dirs: list, went: str, to, turn: str, at: int) -> list:
    """The folder stack, this folder first, after `verb` lands at `went`: `cd` replaces the top (with a number alone,
    by the folder it names), `popd` takes off the top or the one a number names, `pushd` puts a folder on top, turns the
    stack by a number, or alone swaps the top two."""
    if verb == "cd":
        return [went if to is not None or not turn else dirs[at]] + dirs[1:]
    if verb == "popd":
        return (dirs[:at] + dirs[at + 1:]) if len(dirs) > 1 else dirs
    return [went] + dirs if to is not None else dirs[at:] + dirs[:at] if turn else dirs[1:2] + dirs[:1] + dirs[2:]


def _landings(operands: list, cwd: str, back: str, mode: dict) -> list:
    """Every folder a `cd` or `pushd` with these operands may land in, the one its words name first (review round 4 of
    5.23.1, Q1): `cd -` at OLDPWD too, wherever the line or the environment sets it; a relative name under each CDPATH
    or cdpath entry, and under cdable_vars at a variable's value, a folder `hash -d` names or a user's home; zsh's `cd
    old new` at this folder's path with `old` replaced by `new`, and old bash's, which takes `old`. Each by its text,
    or in the physical reading by its real path. A relative name on a line that sets CDPATH in a way this cannot read
    leaves the line unplaced."""
    src, to = mode["sources"], operands[0] if operands else None

    def placed(aim: str) -> str:  # a substitution it cannot read stays as written
        aim = _led(os.path.expanduser(os.path.expandvars(aim)), cwd)
        if aim[:1] in ("$", "`"):
            return aim
        text, real = os.path.normpath(os.path.join(cwd, aim)), os.path.realpath(os.path.join(cwd, aim))
        mode["split"] = mode["split"] or os.path.realpath(text) != real  # a link before a `..` (round 3, M1)
        return real if mode["real"] else text
    if to == "-":
        lands = [back] + [placed(v) for v in src["OLDPWD"]]
    elif len(operands) > 1:
        lands = [placed(cwd.replace(operands[0], operands[1], 1))] * (operands[0] in cwd) + [placed(operands[0])]
    else:
        lands = [placed(to or "~")]
        if to and not (to.startswith(("/", "~", "$", "`", "./", "../")) or to in (".", "..")):  # a relative name
            _CALL["unplaced"] = _CALL["unplaced"] or (src["unread"] and not mode["quiet"])
            lands += [placed(os.path.join(entry, to)) for entry in src["CDPATH"] if entry]
            home = os.path.expanduser("~" + to) if re.fullmatch(r"[A-Za-z_][\w.-]*", to) else ""
            lands += [placed(v) for v in src["vars"].get(to, []) + [os.environ.get(to, ""), home] if src["cdable"] and v and v != "~" + to]
    return list(dict.fromkeys(lands))


UNQUOTED = _Pattern(r"\$'((?:[^'\\]|\\.)*)'|\\(.)|['\"]")  # $'…', a backslash and its letter, a quote
FUNCTION = _Pattern(r"(?:^|[\s;&|(])(?:function\s+[\w.:-]+(?:\s*\(\s*\))?|[\w.:-]+\s*\(\s*\))\s*(?:[{(]|\[\[|(?:if|for|while|until|case|select)\b)")  # a function defined, its body any compound command
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "v": "\v"}


def _unquoted_line(text: str) -> str:
    """A line with its quoting taken away, as the shell takes it away before a builtin reads its words: `export
    "CD""PATH=…"` and `export $'CD\\x50ATH=…'` both name CDPATH."""
    def ansi(body: str) -> str:
        return re.sub(r"\\(?:x([0-9A-Fa-f]{1,2})|([0-7]{1,3})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})|(.))", lambda m: chr(min(int(
            m[1] or m[2] or m[3] or m[4], 8 if m[2] else 16), 0x10FFFF)) if not m[5] else ESCAPES.get(m[5], m[5]), body)
    return UNQUOTED.sub(lambda m: ansi(m[1]) if m[1] is not None else m[2] or "", text)


def _aliased(items: list) -> list:
    """The value of each alias a line's commands define (`alias name=value`, through `builtin` or `command` too, and
    zsh's `aliases[name]=value` and its kin), with a space before it as a command line would start: an alias is one a
    command the shell runs defines, never the word in a message, a note or a heredoc's body (the integration review of
    5.24.0: the private installer's comment that its update step "is just an alias" made every run wait)."""
    found = []
    for item in (i for i in items if i not in ("(", ")")):
        words = [w for w in item[0] if w not in KEYWORDS]
        found += [" " + w.split("=", 1)[1] for w in words if re.match(r"[gs]?aliases\[[^\]]*\]\+?=", w)]
        words = list(itertools.dropwhile(lambda w: w in ("builtin", "command") or bool(re.match(r"[A-Za-z_]\w*\+?=", w)), words))
        found += [" " + w.split("=", 1)[1] for w in words[1:] if "=" in w and w[:1] not in "-+"] if words and (words[0] == "alias" or (
            words[0][:1] in ("$", "`") and words[0].endswith("alias"))) else []  # `${X}alias`: alias, where X is empty
    return found


def _cd_sources(text: str, mode: dict, items: list) -> None:
    """What a line sets up that its changes of folder read (review round 4 of 5.23.1, Q1), read with its quoting taken
    away: CDPATH (given a value, exported, or in `${CDPATH:=…}`) and zsh's cdpath; OLDPWD; the variables it gives
    values and the folders `hash -d` names, read under cdable_vars; and whether it turns cdable_vars or auto_cd on (zsh
    reads option names in any case and without underscores; -T and -J are their letters). A CDPATH or cdpath set in a
    way this cannot read, or a name set through another name (a nameref, `printf -v`, zsh's (P) flag), leaves a
    relative `cd` unplaced; so does, for any change of folder, an alias (`_aliased`) or enable/disable on a line that
    changes folder or an alias that does, a function that moves it (`_moves_by_function`), and BASH_ENV or ZDOTDIR given
    to the shells it starts. An unplaced line waits."""
    src, plain = mode["sources"], _unquoted_line(text)
    aliased = _aliased(items) if items is not None else [" " + m[1] for m in re.finditer(  # a text the parser cannot read: each
        r"(?m)(?:^|[;&|({]|\b(?:then|do|else)\b)\s*(?:builtin\s+|command\s+)?(?:alias\s+(?:[-+]\w+\s+)*[^\s=]+|[gs]?aliases\[[^\]]*\])\+?=([^\n;&|]*)",
        plain)]  # `alias name=value` where a command would start, never a comment's or a message's word
    flat = plain.lower().replace("_", "")
    letters = "".join(w for words in re.findall(r"\b(?:set|setopt|zsh|emulate)\b([^;&|\n]*)", plain) for w in re.findall(r"(?:^|\s)[-+]([A-Za-z]+)", words))
    src["cdable"] = src["cdable"] or "cdablevars" in flat or "T" in letters
    src["autocd"] = src["autocd"] or "autocd" in flat or "J" in letters
    src["pathdirs"] = src["pathdirs"] or "pathdirs" in flat  # zsh then looks for a sourced file named with a slash along PATH too
    given = 0
    for line, counted in ((plain, 1), (text, 0)):  # read unquoted, and as written, where a value may hold a space
        for m in ASSIGNED.finditer(line):
            value = m[3].strip("'\"")
            if m[1] == "CDPATH":
                src["CDPATH"], given = src["CDPATH"] + value.split(":"), given + counted
            elif m[1] == "OLDPWD":
                src["OLDPWD"] = src["OLDPWD"] + [value]
            src["vars"].setdefault(m[1], []).append(value)
    for m in re.finditer(r"\bcdpath\+?=\(([^()]*)\)|\$\{(?:cdpath|CDPATH):{0,2}=([^}]*)\}", plain):
        src["CDPATH"], given = src["CDPATH"] + (m[1].split() if m[1] is not None else m[2].split(":")), given + 1
    for m in re.finditer(r"\bhash\s+-d\s+([A-Za-z_]\w*)=(\S+)", plain):
        src["vars"].setdefault(m[1], []).append(m[2])
    named = len(re.findall(r"(?<![\w${])(?:cdpath|CDPATH)\b|\$\{(?:cdpath|CDPATH):{0,2}=", plain)) - len(re.findall(
        r"\b(?:unset|export)\s+(?:-\w+\s+)*(?:cdpath|CDPATH)\b(?!\+?=)", plain))  # each place it names CDPATH, but to unset or export it
    src["unread"] = src["unread"] or named > given or any(re.search(r"[$`(]", e) for e in src["CDPATH"]) or bool(re.search(  # printf -v
        r"\b(?:declare|typeset|local)\s+(?:-\w+\s+)*-\w*n|\bprintf?\s+(?:-\w+\s+)*-v" + ("" if src["cdable"] else  # of a literal name
        r"\s*(?:(?:CDPATH|cdpath|OLDPWD|HOME)\b|[^\w\s])") + r"|\$\{\([^)]*P", plain))  # no cd reads sets nothing a cd reads
    if not mode["quiet"] and (re.search(r"(?:^|[\s;&|(])(?:BASH_ENV|ZDOTDIR)=|\b(?:enable|disable)\s[^;&|\n]*?\b(?:cd|pushd|popd|builtin"
                                        r"|command)\b", plain) or (FOLDER_MOVE.search(plain) and FUNCTION.search(plain) and text not in _CALL.get(
                                            "still", ()) and _moves_by_function(text)) or (aliased and (FOLDER_MOVE.search(plain) or any(
                                                FOLDER_MOVE.search(value) for value in aliased))) or (items is None and src["unread"] and FOLDER_MOVE.search(plain))):
        _CALL["unplaced"] = True  # a text the parser cannot read is never walked: a CDPATH it cannot read may place any cd in it


def _moves_by_function(text: str) -> bool:
    """Whether a function a line defines may move its folder: one named for a folder builtin, or a function whose body
    moves (itself or through another) called anywhere but in a command substitution, which runs in a subshell
    (2026-11-16: Homebrew's own `brew`, read since 22.21, defines `quiet_cd` and calls it only in `$(...)`). A change of
    folder outside every function's body is the line's own, which the guard follows (the integration review of 5.24.0:
    `cd <repo> && q() { grep -c x "$1"; }; q a.md` waited). Text the parser cannot read may."""
    try:
        tokens = _lex(text)
    except (Unreadable, StopIteration, IndexError, RecursionError):
        return True
    bodies, outside, at = {}, [], 0
    while at < len(tokens):
        kind, value = tokens[at][:2]
        name = value if kind == "w" and [t[:2] for t in tokens[at + 1:at + 3]] == [("op", "("), ("op", ")")] else (
            tokens[at + 1][1] if kind == "w" and value == "function" and at + 1 < len(tokens) else "")
        opened = next((i for i in range(at + 1, min(at + 6, len(tokens))) if tokens[i][:2] == ("w", "{")), None) if name else None
        if opened is None:
            if name:  # a body that is no brace group (`f() if …; fi`, `f() (…)`): it may hold every word after it
                bodies.setdefault(name, set()).update(t[1] for t in tokens[at + 1:] if t[0] == "w")
            outside.append(tokens[at])
            at += 1
            continue
        depth, end = 0, opened
        for end in range(opened, len(tokens)):  # to the brace that closes the body
            depth += {("w", "{"): 1, ("w", "}"): -1}.get(tokens[end][:2], 0)
            if depth == 0:
                break
        bodies[name], at = {t[1] for t in tokens[opened + 1:end] if t[0] == "w"}, end + 1
    moving = {n for n, words in bodies.items() if words & {"cd", "pushd", "popd"}}
    while any(n not in moving and words & moving for n, words in bodies.items()):
        moving |= {n for n, words in bodies.items() if words & moving}
    return bool(FOLDER_BUILTINS & set(bodies)) or any(t[0] == "w" and t[1] in moving for t in outside)


def _piped(upstream) -> str:
    """What the command before a pipe sends down it: its words, or for `cat` what its files hold (finding 18)."""
    if isinstance(upstream, str):
        return upstream
    here, files = upstream
    return "\n".join(_code_of(os.path.join(here, os.path.expanduser(w))) or f"{UNREAD_INPUT} {w}" for w in files if w[:1] != "-")


def _parse(command: str, cwd: str, runs: list | None = None, feeds: list | None = None) -> tuple[list[tuple[list[str], str]], bool]:
    """(commands, readable). Unreadable text falls back to a plain split on its separators, where no
    command can be shown to depend on another."""
    try:
        return _commands(command, cwd, runs=runs, feeds=feeds), True
    except (Unreadable, StopIteration, IndexError):
        found, line = [], {"paths": _search_paths(command, cwd), "written": {}, "names": set()}
        for part in SEPARATORS.split(command):
            started: list = []
            words = _bare(part.split(), None, started)[0]
            found += [(words, cwd)] * bool(words)
            for at, (word, rest) in enumerate(started + ([(words[0], words[1:])] if words else [])):  # a look-alike: what it really is too
                look = _look_alike(word, cwd, at > 0, line)
                found += [(_as_run(look[0], look[1], [word] + rest, False), cwd)] if look[0] else []
        if runs is not None:
            runs[:] = [(None, False)] * len(found)
        if feeds is not None:
            feeds[:] = [""] * len(found)
        return found, False


def _git(words: list[str], cwd: str) -> tuple[str | None, str]:
    """(subcommand, directory it acts on) for a git command line; (None, cwd) for anything else."""
    if os.path.basename(words[0]) != "git":
        return None, cwd
    i = 1
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C" and i + 1 < len(words):
            cwd = os.path.realpath(os.path.join(cwd, os.path.expanduser(words[i + 1])))  # git chdirs as the kernel does
        i += 2 if words[i] in GIT_VALUE_OPTIONS else 1
    return (words[i] if i < len(words) else None), cwd


def _checkout(path: str) -> tuple[str | None, str | None]:
    """(worktree root, main checkout root) of the git checkout holding path. A linked worktree
    shares its main checkout's identity, so it is gated and rate-limited like the main one."""
    here = paths.real(path)
    while True:
        dotgit = os.path.join(here, ".git")
        if os.path.isdir(dotgit):
            return here, here
        if os.path.isfile(dotgit):
            try:
                with open(dotgit, encoding="utf-8") as f:
                    gitdir = os.path.join(here, f.read().split("gitdir:", 1)[1].strip())
                with open(os.path.join(gitdir, "commondir"), encoding="utf-8") as f:
                    common = paths.real(os.path.join(gitdir, f.read().strip()))
                return here, os.path.dirname(common) if os.path.basename(common) == ".git" else common
            except (OSError, IndexError):
                return here, here  # a submodule or an unusual layout: its own identity
        parent = os.path.dirname(here)
        if parent == here:
            return None, None
        here = parent


# --- deploys (R3.2) and their date rules (R3.7) -------------------------------------------------

REDEPLOY_WINDOW = 45 * 60  # a second deploy of one site this soon is the rushed follow-up fix (2026-08-29)
FUTURE_SKEW = 15 * 60  # a date this far ahead is a clock artifact, not a post published early
DEFAULT_CONTENT = ["content/posts/**/index.md", "**/src/content/articles/*.md"]  # nested-date and flat layouts
DATE_LINE = r"^(date|pubDate|publishDate)[[:space:]]*[:=]"
DATE_VALUE = _Pattern(r"[:=]\s*[\"']?(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?)?")


def _run_git(root: str, *args: str) -> tuple[int, str]:
    import subprocess
    try:
        out = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return -1, ""
    return out.returncode, out.stdout


def _moment(line: str) -> float | None:
    """The moment a front-matter date line names; local time when it carries no zone."""
    found = DATE_VALUE.search(line)
    if not found:
        return None
    from datetime import datetime, timedelta, timezone
    day, hour, minute, second, zone = found.groups()
    try:
        when = datetime.strptime(f"{day} {hour or '00'}:{minute or '00'}:{second or '00'}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    if zone is None:
        return time.mktime(when.timetuple())
    offset = 0 if zone == "Z" else (1 if zone[0] == "+" else -1) * (int(zone[1:3]) * 60 + int(zone[-2:]))
    return when.replace(tzinfo=timezone(timedelta(minutes=offset))).timestamp()


def _dates(root: str, rev: str | None, globs: list[str]) -> dict[str, float] | None:
    """{path: moment} from each content file's first date line, at rev or in the working tree."""
    code, out = _run_git(root, "grep", "-z", "-n", "-I", "-E", "-e", DATE_LINE,
                         *([rev] if rev else ["--untracked"]), "--", *[f":(glob){g}" for g in globs])
    if code not in (0, 1):
        return None
    found: dict[str, float | None] = {}
    for record in out.split("\n"):
        fields = record.split("\0")
        if len(fields) >= 3:
            path = fields[0][len(rev) + 1:] if rev else fields[0]
            found.setdefault(path, _moment(fields[2]))
    return {p: t for p, t in found.items() if t is not None}


def _catalog_dates(root: str, rev: str | None, globs: list[str]) -> dict[str, float] | None:
    """{"<catalog>#<id>": moment} for each article a JSON catalog lists, at rev or in the working tree: its `published`
    time, or the documented `publishedInstantOverride` instant that replaces it. A unified site keeps an article's
    published instant there, which no front-matter date line shows (2026-11-16). A catalog that cannot be read, or
    has no `articles` list, is None, so the deploy blocks."""
    if not globs:
        return {}
    code, out = _run_git(root, "grep", "-z", "-l", "-I", "-e", "", *([rev] if rev else ["--untracked"]),
                         "--", *[f":(glob){g}" for g in globs])
    if code not in (0, 1):
        return None
    found: dict[str, float] = {}
    for name in filter(None, out.split("\0")):
        path = name[len(rev) + 1:] if rev else name
        try:
            text = _run_git(root, "show", f"{rev}:{path}")[1] if rev else open(os.path.join(root, path), encoding="utf-8").read()
            articles = json.loads(text)["articles"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if not isinstance(articles, list):
            return None
        for a in [a for a in articles if isinstance(a, dict) and isinstance(a.get("id"), str) and isinstance(a.get("published"), str)]:
            instant = a.get("publishedInstantOverride")
            moment = _moment(f"date: {instant if isinstance(instant, str) else a['published']}")
            if moment is not None:
                found[f"{path}#{a['id']}"] = moment
    return found


def _show(moment: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(moment))


def _listing(items: list[str]) -> str:
    return "; ".join(items[:5]) + (f"; and {len(items) - 5} more" if len(items) > 5 else "")


def check_dates(root: str, rev: str | None, config: dict, published_at: str | None = None) -> str | None:
    """Refuse a deploy that puts a page live before its stated date or re-dates a live page.
    These hold even for an approved deploy: an approval covers a publish, not a break in the
    site's own timeline (2026-08-29; the flat layout escaped the old scan until 2026-08-31).
    published_at is the commit the site's last approved upload published, when the guard recorded one: a site
    published by upload can have its change on origin's main before the upload, so main is not what is live."""
    globs, catalogs = config.get("deploy_content", DEFAULT_CONTENT), config.get("deploy_catalogs", [])
    for key, value in (("deploy_content", globs), ("deploy_catalogs", catalogs)):
        if not isinstance(value, list) or not all(isinstance(g, str) for g in value):
            return f"{key} in the synthesis config must be a list of path globs; deploy blocked until it is fixed"
    live, listed = _dates(root, rev, globs), _catalog_dates(root, rev, catalogs)
    if live is None or listed is None:
        return f"could not read the content dates in {root}; deploy blocked until `git grep` and its catalogs read there"
    live.update(listed)
    early = sorted(p for p, t in live.items() if t > time.time() + FUTURE_SKEW)
    if early:
        return ("A page must never go live before its stated date, even with approval: "
                + _listing([f"{p} is dated {_show(live[p])}" for p in early])
                + ". Hold this deploy until then, or have the principal correct the date.")
    if not live:
        return None
    if published_at and _run_git(root, "rev-parse", "--verify", "-q", f"{published_at}^{{commit}}")[0] == 0:
        base = published_at
    else:
        code, out = _run_git(root, "for-each-ref", "--format=%(objectname)",
                             "refs/remotes/origin/HEAD", "refs/remotes/origin/main", "refs/remotes/origin/master")
        base = out.split("\n", 1)[0].strip() if code == 0 else ""
    if not base:
        if not _run_git(root, "remote")[1].strip():
            return None  # never pushed anywhere: no live dates to protect
        return ("Could not find the published branch (origin's main) to check that no live page's date changes. "
                f"Run `git -C {root} fetch origin`, then retry.")
    published, was_listed = _dates(root, base, globs), _catalog_dates(root, base, catalogs)
    if published is None or was_listed is None:
        return f"could not read the published content dates in {root}; deploy blocked"
    published.update(was_listed)
    moved = sorted(p for p in live if p in published and live[p] != published[p])
    if moved:
        return ("Published dates never change, even with approval. This deploy re-dates live pages: "
                + _listing([f"{p} {_show(published[p])} -> {_show(live[p])}" for p in moved])
                + ". Restore the published date. If the principal wants the page at a new date, take it down "
                "in one deploy and republish it at that date in another.")
    return None


def _deploys(words: list[str], patterns: list[str]) -> bool:
    """A deploy pattern matches from the start of the command, or of the script an interpreter runs
    (`python3 -m twine upload`, `node release.mjs deploy`), read also by the names a CLI's own entry script answers to
    (`node node_modules/wrangler/bin/wrangler.js pages deploy`). Words passed as arguments never match, and a
    `--dry-run` (a site's build checks its deploy that way) or `--help` publishes nothing; `-h` can mean
    something else, such as rsync's human-readable sizes."""
    if "--dry-run" in words or "--help" in words:
        return False
    forms = [[os.path.basename(words[0])] + words[1:]]
    if INTERPRETER.match(forms[0][0]):  # the script it runs, or the module after -m, past its options and their values
        kind, at, name = _program(words)
        rest = words[at + 1 + (words[at:at + 2] == [words[at], name] and words[at] != name):] if kind == "file" else None
        forms += [[cli] + rest for cli in [name] + _cli_names(name)] if rest is not None else []
    return any(form and re.match(p, " ".join(form)) for form in forms for p in patterns)


CLI_BINS = {"netlify-cli": "netlify", "firebase-tools": "firebase", "npm-cli": "npm"}  # a bin unlike its package's name


def _cli_names(script: str) -> list[str]:
    """The names a CLI's own entry script answers to when an interpreter runs it by path (2026-11-16: `node
    node_modules/wrangler/bin/wrangler.js pages deploy` published with no approval asked): the script's basename
    without a .js, .mjs, .cjs or .ts extension (a .bin shim's name too), and the package it sits in under the last
    node_modules, by the name after its scope, each read as the bin its package installs. A copy under another name
    is not read as the CLI (the open list in docs/runtime-integration.md)."""
    parts = script.split("/")
    names = [re.sub(r"\.(?:[cm]?js|ts)$", "", parts[-1])]
    places = [i for i, part in enumerate(parts[:-1]) if part == "node_modules"]
    package = parts[places[-1] + 1:places[-1] + 3] if places else []
    if package and package[0] != ".bin":
        names.append(package[1] if package[0].startswith("@") and len(package) > 1 else package[0])
    return [CLI_BINS.get(name, name) for name in names]


def _sheet_host(words: list[str], cwd: str, config: dict) -> bool:
    """An action sheet's upload, by the plugin's own script, to a Pages project the principal listed in
    sheet_hosts. The script uploads only the generator's page, and only while the host and a fresh
    subdomain ask for a sign-in; any other upload to that project still waits for approval (2026-10-22)."""
    hosts = config.get("sheet_hosts")
    rest = words[1:] if INTERPRETER.match(os.path.basename(words[0])) else words
    while rest and rest[0].startswith("-") and rest[0] != "-m":
        rest = rest[1:]
    if not isinstance(hosts, list) or not rest or rest[0] == "-m":
        return False
    script = os.path.realpath(os.path.join(cwd, os.path.expanduser(rest[0])))
    projects = [b for a, b in zip(rest[1:], rest[2:]) if a == "--project"]
    projects += [a.split("=", 1)[1] for a in rest[1:] if a.startswith("--project=")]
    return script.endswith(os.sep + SHEET_SCRIPT) and len(projects) == 1 and projects[0] in hosts


SCRIPT_LIMIT = 256 * 1024
TOO_LARGE = "\0 a script too large to read"  # what such a script runs cannot be told, so it is held (5.20.1's review)
SHEBANG = _Pattern(rb"#![^\n]*\b(?:ba|z|da|k)?sh\b")


def _script_file(words: list[str], cwd: str) -> str | None:
    """The text of the shell script a command runs from a file (`bash publish.sh`, `./publish.sh`) or sources
    (`. env.sh`, `source env.sh`), or None. A shell given -n reads its script and runs none of it (5.20.1: a local test
    that checked two scripts' syntax was held as a deploy, and its approval armed the rapid-redeploy brake)."""
    head, path = os.path.basename(words[0]), None
    if head in SHELLS:
        i, options = 1, []
        while i < len(words) and words[i].startswith(("-", "+")):
            if re.fullmatch(r"[-+][A-Za-z]*c[A-Za-z]*", words[i]):
                return None  # -c: the script is on the command line, which the parser already reads
            takes = words[i] in VALUE_OPTIONS
            options, i = options + words[i:i + 1 + takes], i + 1 + takes
        if _no_exec(options):
            return None  # nothing runs: -n, or -o noexec, as the options leave it
        path = words[i] if i < len(words) else None
    elif head in (".", "source") or words[:2] in (["builtin", "."], ["builtin", "source"]):
        rest = words[2:] if head == "builtin" else words[1:]
        path, head = (rest[1:] if rest[:1] == ["--"] else rest)[:1] or [None], "sh"  # read as a shell reads it, #! or not
        path = path[0]
    elif "/" in words[0]:
        path = words[0]
    if not path:
        return None
    first = _regular(os.path.join(cwd, os.path.expanduser(path)), 8192)  # a regular file, opened without waiting (finding 10)
    if first is None or (head not in SHELLS and (not SHEBANG.match(first[0]) if first[0][:2] == b"#!" else b"\0" in first[0])):
        return None  # a program, not a script: a binary, or a file whose first line names another interpreter (a text file
        # with none is run by the shell as its own script, 22.21)
    text = (_regular(os.path.join(cwd, os.path.expanduser(path)), SCRIPT_LIMIT + 1) or (b"",))[0]
    return TOO_LARGE if len(text) > SCRIPT_LIMIT else text.decode("utf-8", "replace")


VALUE_OPTIONS = ("-o", "+o", "-O", "+O", "--rcfile", "--init-file")  # a shell option that takes the next word as its value
QUIET_OPTIONS = ("--norc", "--noprofile", "--login", "--posix", "--noediting", "--verbose", "--restricted", "--")


def _no_exec(options: list[str]) -> bool:
    """Whether a shell's options, read in order up to its script, leave it running nothing: -n, -o noexec or zsh's
    no_exec turn that on, and +n, +o noexec or zsh's -o exec turn it off again (5.20.1's review: `bash -n +n` ran its
    script). An option this reader does not know answers no, so the script is read and the guard holds what it must."""
    state, i = False, 0
    while i < len(options):
        word = options[i]
        if word in VALUE_OPTIONS:
            name = (options[i + 1] if i + 1 < len(options) else "").lower().replace("_", "")
            if word in ("-o", "+o") and name in ("noexec", "exec"):
                state = (word == "-o") == (name == "noexec")
            i += 2
        elif word in QUIET_OPTIONS:
            i += 1
        elif re.fullmatch(r"[-+][A-Za-z]+", word):
            state, i = (word[0] == "-") if "n" in word[1:] else state, i + 1
        else:
            return False
    return state


def _script_deploys(words: list[str], cwd: str, patterns: list[str], config: dict, depth: int = 0) -> bool:
    """Whether a shell script this command runs or sources deploys, three scripts deep. A deploy inside a script was
    invisible here (2026-10-30: `bash scripts/publish-site.sh` published a site with no approval), and until 5.20.1 so
    was one in a sourced script. A sourced script is read whole, functions it only defines included: what runs when
    cannot be told for sure from its text, so the guard holds rather than guesses (5.20.1's review)."""
    text = _script_file(words, cwd) if depth < 3 else None
    if text is None or text is TOO_LARGE:
        return text is TOO_LARGE
    commands, readable = _parse(text, cwd)
    if not readable and any(re.search(p, text) for p in patterns):
        return True
    return any((_deploys(w, patterns) and not _sheet_host(w, d, config)) or _alias_deploys(w, patterns, d)
               or _script_deploys(w, d, patterns, config, depth + 1)
               for w, d in commands)


def _alias_deploys(words: list[str], patterns: list[str], cwd: str) -> bool:
    """An alias whose value deploys: what it runs is parsed and read as if run (5.20.1's review: one defined and used in
    a sourced script ran unasked); one that cannot be parsed is judged on its raw words."""
    if os.path.basename(words[0]) != "alias":
        return False
    for value in (w.split("=", 1)[1] for w in words[1:] if "=" in w):
        commands, readable = _parse(value, cwd)
        if any(_deploys(w, patterns) for w, _ in commands) or (not readable and any(re.search(p, value) for p in patterns)):
            return True
    return False


def _publishes_to(directory: str, remotes: list[str]) -> bool:
    """Whether the checkout at directory has a remote on a repository the principal listed in deploy_remotes."""
    code, out = _run_git(directory, "remote", "-v")
    found = {m.group(1).lower() for m in re.finditer(r"[/:]([\w.-]+/[\w.-]+?)(?:\.git)?\s", out)}
    return code == 0 and bool(found & {r.lower().removesuffix(".git") for r in remotes})


NPM_VALUE_OPTIONS = {"--access", "--tag", "--otp", "--registry", "--workspace", "-w", "--auth-type"}


def _publish_target(words: list[str], cwd: str) -> str:
    """What a build deploy publishes: `gh release create -R owner/repo` names its repository, `npm publish
    <path>` its package; anything else publishes the folder it runs in. Until 2026-10-30 every one was the
    folder, so a release of one repository run from another checkout counted as that checkout's deploy, bound
    its HEAD and set off its rapid-redeploy brake."""
    head = [os.path.basename(words[0])] + words[1:3]
    named = [b for a, b in zip(words, words[1:]) if a in ("-R", "--repo")] + [
        w.split("=", 1)[1] for w in words if w.startswith("--repo=")]
    if head == ["gh", "release", "create"] and named:
        return "github:" + named[0].lower()
    if head[:2] == ["npm", "publish"]:
        rest, path = words[2:], None
        while rest and path is None:
            word, rest = rest[0], rest[1:]
            if word in NPM_VALUE_OPTIONS:
                rest = rest[1:]
            elif not word.startswith("-"):
                path = word
        if path:
            return os.path.normpath(os.path.join(cwd, os.path.expanduser(path)))
    return cwd


def _targets(command: str, config: dict, cwd: str) -> list[tuple[str, str | None]]:
    """(directory, rev) for each deploy in the command. A push deploys HEAD; a build deploys the tree."""
    patterns = DEFAULT_DEPLOY_PATTERNS + list(config.get("deploy_patterns", []))
    commands, readable = _parse(command, cwd)
    targets: list[tuple[str, str | None]] = [(_publish_target(words, d), None) for words, d in commands
                                             if (_deploys(words, patterns) and not _sheet_host(words, d, config))
                                             or _alias_deploys(words, patterns, d) or _script_deploys(words, d, patterns, config)]
    remotes = [str(r) for r in config.get("deploy_remotes") or []]
    for words, directory in commands if remotes else []:
        if [os.path.basename(words[0])] + words[1:3] == ["gh", "pr", "merge"]:  # a merge to a repository that publishes
            named = [b for a, b in zip(words, words[1:]) if a in ("-R", "--repo")] + [
                w.split("=", 1)[1] for w in words if w.startswith("--repo=")]
            if (named and named[0].lower() in {r.lower() for r in remotes}) or (not named and _publishes_to(directory, remotes)):
                targets.append((directory, None))
    if not readable and not targets and any(re.search(p, command) for p in patterns):
        targets = [(cwd, None)]  # unreadable text with a deploy word in it: judged on the raw words
    repos = None
    for words, directory in commands:
        sub, where = _git(words, directory)
        if sub != "push":
            continue
        if repos is None:
            repos = [os.path.realpath(os.path.expanduser(r)) for r in config.get("push_deploys", [])]
        if repos and re.search(r"[$`]", where):
            targets.append((where, "HEAD"))  # a variable names the repository: it may be a site
            continue
        real, main = os.path.realpath(where), _checkout(where)[1]
        if any(paths.inside(p, r) for r in repos for p in (real, main) if p) or (remotes and _publishes_to(where, remotes)):
            targets.append((real, "HEAD"))
    return targets


def _last_deploy(identity: str):
    import hashlib
    return paths.approvals() / "deploys" / (hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16] + ".json")


def _published_head(identity: str) -> str | None:
    """The commit a site's last approved deploy was approved at, from the record that keeps it (2026-11-16)."""
    try:
        line = (_last_deploy(identity).read_text(encoding="utf-8").split("\n") + ["", "", ""])[2]
    except OSError:
        return None
    return line if re.fullmatch(r"[0-9a-f]{40,64}", line) else None


def _record_deploys(identities, heads: dict | None = None) -> None:
    """The deploy brake's record of a deploy the guard let through, for the 45-minute check: written if the call is let
    through, and put back as it was if a later record of the same call cannot be written (review round 4, finding 4),
    unless another call has recorded a deploy since (round 5, finding 4). Each write replaces the file whole. Its third
    line keeps the HEAD the deploy was approved at, what a site published by upload now serves."""
    kept: list = []

    def write():
        for identity in identities:
            record, mine = _last_deploy(identity), f"{identity}\n{time.time()}\n{(heads or {}).get(identity, '')}\n".encode("utf-8")
            kept.append((record, record.read_bytes() if record.exists() else None, mine))
            _swap(record, mine)

    def restore():
        for record, before, mine in reversed(kept):
            if record.exists() and record.read_bytes() == mine:
                _swap(record, before) if before is not None else record.unlink(missing_ok=True)
    _after(write, restore)


def _swap(path, data: bytes) -> None:
    """Replace a file whole: written beside it, then renamed over it, so a reader never finds half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    made = path.with_name(f".{path.name}.{os.getpid()}.{_thread.get_ident():x}.tmp")
    made.write_bytes(data)
    os.replace(made, path)


def _rendered_checkouts(entries: list, command: str) -> tuple[list[str], str | None]:
    """The checkouts a site's build renders beside its own: each listed path, and for {"variable": NAME, "default": PATH}
    the checkout holding the path the deploy command hands the build in NAME, else PATH (2026-11-16: a personal site's
    build reads the article catalog its command names, from any worktree). A value the guard cannot follow to a
    checkout, for a variable or a relative path in it or no checkout around it, blocks the deploy."""
    found: list[str] = []
    for entry in entries:
        given = [m.group(3) for m in ASSIGNED.finditer(command) if isinstance(entry, dict) and m.group(1) == entry["variable"]]
        if not given:
            found.append(os.path.realpath(os.path.expanduser(entry if isinstance(entry, str) else entry["default"])))
        for value in given:
            plain = os.path.expanduser(value[1:-1] if len(value) > 1 and value[0] in "\"'" and value[-1] == value[0] else value)
            root = _checkout(plain)[0] if os.path.isabs(plain) and not re.search(r"[$`]", plain) and os.path.exists(plain) else None
            if not root:
                return [], (f"This deploy hands its build {entry['variable']}={value}, which the guard cannot follow to a checkout, "
                            "so it cannot check the dates of what the build renders. Name the file by its whole path, then retry.")
            found.append(root)
    return list(dict.fromkeys(found)), None


@_entry
def check_deploy(command: str, config: dict, cwd: str | None = None, session: dict | None = None) -> str | None:
    cwd = cwd or os.getcwd()
    found = _targets(command, config, cwd)
    pushes = [_checkout(d)[1] or d for d, rev in found if rev and not re.search(r"[$`]", d)]
    twice = sorted({os.path.basename(p) for p in pushes if pushes.count(p) > 1})
    if twice:  # one approval covers one publish; a second is a rapid redeploy of its own
        return (f"This command deploys {', '.join(twice)} more than once. Deploy once; a second deploy "
                "right after it is a rapid redeploy that needs its own decision.")
    targets = list(dict.fromkeys(found))
    if not targets:
        return None
    heads, identities, recent = {}, [], []
    # A site whose build renders other repositories' working trees publishes their dates too.
    renders = config.get("deploy_also_renders") or {}
    if not isinstance(renders, dict) or not all(isinstance(v, list) and all(isinstance(e, str) or (
            isinstance(e, dict) and set(e) == {"variable", "default"} and all(isinstance(x, str) for x in e.values()))
            for e in v) for v in renders.values()):
        return ("deploy_also_renders in the synthesis config must map each site to a list of repository paths or "
                '{"variable", "default"} entries; deploy blocked until it is fixed')
    renders = {paths.real(os.path.expanduser(k)): v for k, v in renders.items()}
    for directory, rev in targets:
        root, main = (None, None) if re.search(r"[$`]", directory) or directory.startswith("github:") else _checkout(directory)
        identities.append(main or directory)
        if root:
            reason = check_dates(root, rev, config, None if rev else _published_head(main or root))
            extras, reason = ([], reason) if reason else _rendered_checkouts(renders.get(paths.real(main or root), []), command)
            for extra in extras:
                reason = reason or check_dates(extra, None, config, _published_head(_checkout(extra)[1] or extra))
            if reason:
                return reason
            heads[main] = _run_git(root, "rev-parse", "HEAD")[1].strip()  # approval binds to what HEAD is now
        try:
            last = float(_last_deploy(main or directory).read_text(encoding="utf-8").split("\n")[1])
        except (OSError, ValueError, IndexError):
            continue  # no record of a recent deploy: the brake cannot invent one
        if 0 <= time.time() - last < REDEPLOY_WINDOW:
            recent.append((os.path.basename(main or directory), last))
    kind = "deploy-rapid" if recent else "deploy"
    subject = {"command": command, "heads": heads} if heads else command
    # A rapid-redeploy approval is the stronger one, so it still counts if the window has just closed.
    if approvals.consume(kind, subject, session) or (kind == "deploy" and approvals.consume("deploy-rapid", subject, session)):
        _record_deploys(identities, heads)  # a deploy held later by another check of the call did not happen
        return None
    if recent:
        name, last = recent[0]
        code = approvals.request(kind, subject, f"RAPID redeploy (last {time.strftime('%H:%M', time.localtime(last))}): {command[:140]}")
        return (f"This is a second deploy of {name} within {REDEPLOY_WINDOW // 60} minutes of the last one "
                f"({time.strftime('%H:%M', time.localtime(last))}). A rushed follow-up fix is the riskiest publish: "
                "put the options to the principal first. Only if they want it now, show them this exact command "
                f"and ask them to type {approvals.how(code)} for this rapid redeploy. Then run the identical command again."
                + _bound(heads))
    code = approvals.request(kind, subject, f"deploy: {command[:160]}")
    unknown = [d for d, _ in targets if re.search(r"[$`]", d)]
    why = (f"This push names its repository through a variable ({unknown[0]}), so it may publish a site that "
           "deploys on push." if unknown else "This publishes to production.")
    return (f"{why} Show the principal this exact command and ask them to type {approvals.how(code)}. "
            "Then run the identical command again." + _bound(heads))


def _bound(heads: dict) -> str:
    """What a deploy's approval binds to, said where it is asked for (5.20.1: the same command, after a commit or from
    a checkout at another commit, met a new code twice in one evening, with no word of why)."""
    named = [f"{os.path.basename(k)} at HEAD {v[:10]}" for k, v in heads.items() if re.fullmatch(r"[0-9a-f]{40,64}", v or "")]
    return (" The approval binds to this exact command" + (f" and to {', '.join(named)}" if named else "")
            + ": changed, or after a commit in a checkout it names, it needs a new code.")


TUNNEL_SSH = ("serveo.net", "localhost.run", "pinggy.io")
CARRIERS = ("pnpm", "yarn", "npm", "bun", "docker", "podman", "nerdctl")  # run the package, the program or the image their words name
NGROK = ("http", "tcp", "tls", "start", "start-all", "config", "version", "update", "diagnose", "api", "service", "credits",
         "completion", "help", "authtoken")  # its subcommands: the first five start a tunnel
LOOPHOLE = ("http", "path", "webdav", "account", "completion", "help", "version")  # its subcommands: the first three start one
SSH_VALUED = "BbcDEeFIiJLlmOoPpQRSWw"  # ssh's options that take a value: joined on, or the next word
CLOUDFLARED = ("login", "create", "route", "vnet", "run", "list", "ready", "info", "ingress", "delete", "cleanup", "token",
               "diag", "proxy-dns", "help", "h")  # `cloudflared tunnel`'s subcommands: each one a named tunnel's


def _reverse_host(rest: list[str], valued: str = SSH_VALUED) -> str:
    """The host an ssh command opens a reverse forward on, "" when it opens none: its destination (the first word that
    is no option and no option's value, without the user, a scheme or a port) when -R is among its options, before the
    destination or after it: alone, in a cluster (-NR) or with its value joined on. A jump host, a key file's name and
    the words of the remote command are none of it (2026-11-12: a forward to a host that ends with a service's
    letters, and one that only named a service, were held; -NR was not)."""
    reverse, host, i = False, None, 0
    while i < len(rest) and (host is None or rest[i].startswith("-")):  # the next plain word after the destination starts the remote command
        word, i = rest[i], i + 1
        if not word.startswith("-"):
            host = re.match(r"(?:ssh://)?(?:[^@/]*@)?([^:/]*)", word.lower())[1].rstrip(".")
            continue
        at = next((j for j, c in enumerate(word) if c in valued), 0)  # the first letter that takes a value
        reverse, i = reverse or word[at] == "R", i + (0 < at == len(word) - 1)  # nothing joined on: its value is the next word
    return host or "" if reverse else ""


def _tunnels(words: list[str]) -> bool:
    """Does this command start a quick tunnel: an address handed out for as long as the command runs? A program is read
    without a version or a tag (localtunnel@2.0.2, cloudflare/cloudflared:latest), and the words of a package runner or
    a container from each one on, as the command it runs (2026-11-12: `docker run cloudflare/cloudflared tunnel --url`,
    `ngrok --log=stdout http` and `npx --yes localtunnel@2.0.2 --port` started unheld). `cloudflared tunnel` is quick
    with --url or --hello-world and no subcommand; with one (`tunnel run --url ... <name>`) it is a named tunnel's.
    `bore local` to bore.pub, `tmole <port>`, `loophole http`, `path` or `webdav` and `tailscale funnel <target>` start one;
    their lookups (`tailscale funnel status`) and a bore server of one's own do not."""
    def named(word: str) -> str:
        return re.split("[:@]", os.path.basename(word))[0]

    def starts(name: str, rest: list) -> bool:
        def flag(*names):
            return any(w in names or w.startswith(tuple(n + "=" for n in names)) for w in rest)

        def value(*names) -> str:  # what an option is given: joined on after "=", or the next word
            return next((w.split("=", 1)[1] if "=" in w else after for w, after in zip(rest, rest[1:] + [""])
                         if w in names or w.startswith(tuple(n + "=" for n in names))), "")
        plain = [w for w in rest if not w.startswith("-")]
        return bool(name == "cloudflared" and "tunnel" in rest and flag("--url", "--hello-world")
                    and not any(w in CLOUDFLARED for w in rest[rest.index("tunnel") + 1:])
                    or name == "ngrok" and next((w for w in rest if w in NGROK), "") in NGROK[:5]  # past its own options and their values
                    or name == "devtunnel" and plain[:1] == ["host"]  # past its own options
                    or name in ("lt", "localtunnel") and flag("--port", "-p")
                    or name == "bore" and rest[:1] == ["local"] and ("." + value("--to", "-t").lower().rstrip(".")).endswith(".bore.pub")
                    or name in ("tmole", "tunnelmole") and plain[:1] and plain[0].isdigit()
                    or name == "loophole" and next((w for w in rest if w in LOOPHOLE), "") in LOOPHOLE[:3]
                    or name == "tailscale" and plain[:1] == ["funnel"] and plain[1:2] and "off" not in plain
                    and plain[1] not in ("status", "reset", "help")  # a funnel is public; `tailscale serve` is the tailnet's own
                    or name in ("ssh", "pinggy", "autossh")  # to the service's own name, or a subdomain of it
                    and ("." + _reverse_host(rest, SSH_VALUED + "M" * (name == "autossh"))).endswith(  # autossh's -M <port>
                        tuple("." + s for s in TUNNEL_SSH)))
    spots = [i for i, w in enumerate(words) if i and not w.startswith("-")] if named(words[0]) in CARRIERS else [0]
    return any(starts(named(words[i]), words[i + 1:]) for i in spots)


def check_tunnel(command: str, config: dict, cwd: str, session: dict | None = None) -> str | None:
    """Starting a quick tunnel waits for the principal's code, where the config has `temporary_addresses` (the key,
    whatever it holds): its address is gone when the command stops, so it serves their own test and nothing another
    person is given."""
    if "temporary_addresses" not in config or not any(  # in each reading of it: `T=cloudflared; $T tunnel --url ...`
            _tunnels(words) for text in _resolved(command) for words, _ in _parse(text, cwd)[0] if words):
        return None
    if approvals.consume("tunnel", command, session):
        return None
    code = approvals.request("tunnel", command, f"a temporary tunnel: {command[:150]}")
    return ("This starts a temporary tunnel: its address is gone for good when the command stops. It serves the principal's "
            "own test and is never given to anyone; what another person uses is deployed at a permanent address first. Show "
            f"them this exact command and ask them to type {approvals.how(code)}. Then run the identical command again.")


# --- destruction (R3.4) -------------------------------------------------------------------------


def _protected(config: dict) -> list[str]:
    home = os.path.expanduser("~")
    workspaces = os.path.join(home, "workspaces")
    roots = ["/", home, workspaces] + [os.path.expanduser(p) for p in config.get("protected_roots", [])]
    if os.path.isdir(workspaces):
        roots += [e.path for e in os.scandir(workspaces) if e.is_dir()]
    return [os.path.realpath(r) for r in roots]


def check_destructive(command: str, config: dict, cwd: str | None = None) -> str | None:
    protected = None
    found = [item for text in _resolved(command) for item in _parse(text, cwd or os.getcwd())[0]]  # each reading of it
    for words, directory in found:
        if os.path.basename(words[0]) == "rm" and any(w.startswith("-") and "r" in w.lstrip("-").lower() for w in words[1:]):
            protected = protected if protected is not None else {paths.spelled(p) for p in _protected(config)}
            for target in (w for w in words[1:] if not w.startswith("-")):
                real = os.path.realpath(os.path.join(directory, os.path.expanduser(os.path.expandvars(target))))
                if paths.spelled(real) in protected or os.path.exists(os.path.join(real, ".git")):
                    return f"refusing a recursive delete of {real}: it is a protected root or a repository"
        if _git(words, directory)[0] == "push":
            rest = words[words.index("push") + 1:]
            forced = any(w in ("-f", "--force") for w in rest)
            for ref in (w for w in rest if not w.startswith("-")):
                if (forced or ref.startswith("+")) and ref.split(":")[-1].lstrip("+") in ("main", "master"):
                    return "refusing a force push to a default branch"
    return None


# --- pull-request gate (R3, R7) ------------------------------------------------------------------
# 2026-11-09: a repository whose rule was "changes land through a pull request" had taken 61 commits pushed
# straight to main in six weeks; its instructions said "push every remote", and nothing refused the push.

def _repo_names(text: str) -> set:
    return {m.group(1).lower() for m in re.finditer(r"[/:]([\w.-]+/[\w.-]+?)(?:\.git)?(?=\s|$)", text)}


ROUTING = ("remote.", "push.", "alias.", "branch.", "url.")  # config on the command line that can send a push elsewhere
GIT_COMMANDS = frozenset(  # never an alias, so no lookup is made for them
    "add am apply bisect blame branch cat-file checkout cherry-pick clean clone commit config describe diff fetch "
    "for-each-ref gc grep init lfs log ls-files ls-remote merge mv notes pull rebase reflog remote reset restore revert "
    "rev-list rev-parse rm show stash status submodule switch symbolic-ref tag update-ref version worktree".split())
REBASE_VALUES = frozenset({"--onto", "-s", "--strategy", "-X", "--strategy-option", "-x", "--exec"})  # their value is the next word
UNREAD_BRANCH = ("its default branch (where the push goes could not be read from the command, so no branch can be ruled out; "
                 "a push that names its branch outright, run by itself from the checkout, can be read)")
UNKNOWN_DEFAULT = ("what may be its default branch (this checkout does not record which branch that is: name it as \"branch\" in "
                   "the repository's pr_gated rule, or run `git remote set-head {remote} --auto` there, and push again)")


def _push(words: list[str], where: str, depth: int = 0) -> tuple[list[str], bool] | None:
    """(the words of the `git push` this command runs, whether where it goes can be read): a push named outright
    or through an alias, which may name another alias or put git options first. Config given on the command line
    that can send a push elsewhere, a shell alias that pushes, and an alias defined on the line make it unreadable."""
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in GIT_VALUE_OPTIONS else 1
    if os.path.basename(words[0]) != "git" or i >= len(words):
        return None
    sub, given = words[i], [b.lower() for a, b in zip(words[1:i], words[2:i + 1]) if a == "-c"]
    plain = not any(key.startswith(ROUTING) for key in given) and not any(w.startswith("--config-env") for w in words[1:i])
    if sub == "push":
        return words, plain
    if sub in GIT_COMMANDS:
        return None
    here = any(key.startswith(f"alias.{sub.lower()}=") for key in given)
    code, alias = _run_git(where, "config", "--get", f"alias.{sub}")
    alias = alias.strip() if code == 0 else ""
    try:
        expansion = [] if here or alias.startswith("!") else shlex.split(alias)
    except ValueError:
        expansion = []
    if expansion and depth < 5:
        found = _push(words[:i] + expansion + words[i + 1:], where, depth + 1)
        return (found[0], found[1] and plain) if found else None
    return (words[:i] + ["push"], False) if here or "push" in alias else None


def _switched_to(words: list[str], where: str):
    """The branch a `git checkout` or `git switch` leaves current: its name, "" when that cannot be read, or None
    when the command changes no branch (a path, a commit)."""
    rest = words[words.index("checkout" if "checkout" in words else "switch") + 1:]
    for flag, name in zip(rest, rest[1:] + [""]):
        if flag in ("-b", "-B", "-c", "-C", "--orphan"):
            return "" if not name or re.search(r"[$`]", name) else name
    names = [w for w in rest[:rest.index("--")] if not w.startswith("-")] if "--" in rest else [w for w in rest if not w.startswith("-")]
    if not names or re.search(r"[$`]", names[0]) or names[0] == "-":
        return "" if names or "-" in rest else None
    return names[0] if _run_git(where, "show-ref", "--verify", "--quiet", f"refs/heads/{names[0]}")[0] == 0 else None


PUSH_OPTIONS = ("all", "atomic", "branches", "delete", "dry-run", "exec", "follow-tags", "force", "force-if-includes",
                "force-with-lease", "ipv4", "ipv6", "mirror", "porcelain", "progress", "prune", "push-option", "quiet",
                "receive-pack", "recurse-submodules", "repo", "set-upstream", "signed", "tags", "thin", "verbose", "verify")
PUSH_SHORT = {"n": "dry-run", "d": "delete", "f": "force", "u": "set-upstream", "q": "quiet", "v": "verbose", "4": "ipv4",
              "6": "ipv6", "o": "push-option"}


def _push_options(rest: list[str]):
    """(options by their full name, the other words) as git reads a push's arguments: any unambiguous start of a
    long option, `--no-` to turn one off, the last of a pair winning, short options run together. None for the
    options when one of them cannot be read."""
    options, args, i = {}, [], 0
    while i < len(rest):
        word, i = rest[i], i + 1
        if word == "--":
            return options, args + rest[i:]
        if word.startswith("--"):
            name, given, value = word[2:].partition("=")
            off = name.startswith("no-")
            base = name[3:] if off else name
            full = [o for o in PUSH_OPTIONS if o == base] or [o for o in PUSH_OPTIONS if o.startswith(base)]
            if len(full) != 1:
                return None, args
            if full[0] in ("push-option", "repo", "receive-pack", "exec") and not given and not off:
                value, i = "".join(rest[i:i + 1]), i + 1
            options[full[0]] = False if off else value or True
        elif word.startswith("-") and len(word) > 1:
            for at, letter in enumerate(word[1:], 2):
                if letter not in PUSH_SHORT:
                    return None, args
                if letter == "o":  # the rest of the word, or the next word, is its value
                    i += not word[at:]
                    break
                options[PUSH_SHORT[letter]] = True
        else:
            args.append(word)
    return options, args


def _gated_push(words: list[str], where: str, rules: dict, readable: bool, branches, line: str, places: set) -> tuple[str, str] | None:
    """(repository, branch) unless this `git push` provably leaves the default branch of every gated repository
    alone. Nothing is worked out about what the push would change: one that names the default branch, or whose
    destination cannot be read, is held, even with nothing ahead (three reviews showed that predicting git is
    where the holes were). `branches` is what earlier commands on the line may have left current: None when none
    switched, else a set of names, with "" for one that cannot be read and None for the branch before the line.
    `line` is the whole command and `places` every folder it runs git in, for a push whose own folder cannot be read."""
    options, args = _push_options(words[words.index("push") + 1:])
    if options and options.get("dry-run"):
        return None
    inside = _run_git(where, "rev-parse", "--git-dir")[0] == 0  # a clone or a worktree made earlier on the line is not there yet
    readable, options = readable and inside and options is not None, options or {}
    destination, refspecs = (args[0] if args else str(options.get("repo") or "")), args[1:]  # `--repo` when none is named
    named = "" if re.search(r"[$`]", destination) else destination  # a remote named through a variable is any remote
    known, urls = _run_git(where, "remote", "get-url", "--push", "--all", named) if named else (1, "")
    remote = named if known == 0 else "origin"
    # Where it can go: every URL the named remote pushes to, or a URL given outright. When the line names none, or
    # its routing cannot be read, that is every remote here and any repository the command's own words name.
    reach = (urls if known == 0 else named) if named and readable else " ".join(
        [line] + [_run_git(place, "remote", "-v")[1] for place in ([where] if inside else sorted(places))])
    found = _repo_names(reach) & set(rules)
    if not found:
        return None
    repo = sorted(found)[0]
    # Config that sends branches somewhere their names do not say: a refspec or a mirror on a remote, or a
    # push.default other than git's own.
    config = _run_git(where, "config", "--get-regexp", r"^remote\..*\.(push|mirror)$")[1]
    mapped = bool(re.search(r"\.push\s", config)) or _run_git(where, "config", "--get", "push.default")[1].strip() not in ("", "simple", "current")
    mirror = any(value.strip().lower() not in ("false", "no", "off", "0")  # a boolean as git reads one; no value is true
                 for key, _, value in (entry.partition(" ") for entry in config.splitlines()) if key.endswith(".mirror"))
    every = (any(options.get(o) for o in ("all", "mirror", "branches")) or mirror
             or any("*" in s or s.lstrip("+") == ":" for s in refspecs))
    if not readable or every or any(re.search(r"[$`]", spec) for spec in refspecs):
        return repo, UNREAD_BRANCH
    code, head = _run_git(where, "symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    stated = rules[repo].get("branch") if isinstance(rules[repo], dict) else None
    defaults = {str(stated)} if stated else {head.strip().split("/", 1)[1]} if code == 0 and "/" in head else set()
    now = _run_git(where, "symbolic-ref", "--short", "HEAD")[1].strip()
    current = {now} if branches is None else {now if b is None else b for b in branches}

    def lands(target: str):
        """The default branch a push to `target` reaches, or why that cannot be ruled out (the default branch is
        not recorded, or HEAD cannot be known), else None."""
        if not defaults:
            return UNKNOWN_DEFAULT.format(remote=remote)
        if target not in ("HEAD", "@"):
            return target if target in defaults else None
        return UNREAD_BRANCH if "" in current else next(iter(sorted(current & defaults)), None)

    follows = options.get("follow-tags") or (options.get("follow-tags") is not False and _run_git(
        where, "config", "--get", "push.followTags")[1].strip().lower() in ("true", "yes", "on", "1"))
    there: list = []  # the version tags the remote holds, asked of it once, and only when a push may touch one

    def changes(tag: str, deleting: bool = False, value: str = "") -> bool:
        """Whether the push makes, moves or deletes the version tag `tag` there (round 4 of 5.23.1, Q3): a tag the
        remote lacks, or holds at another object than `value` (else the local tag's), or deletes one it holds; True
        when the remote cannot be asked."""
        there[:] = there or [_remote_tags(where, named or remote)]
        if there[0] is None:
            return True
        return tag in there[0] if deleting else there[0].get(tag) != _run_git(where, "rev-parse", "--verify", "--quiet", value or tag)[1].strip()

    def carried(sources: list):  # a version tag `--tags` takes along, or `--follow-tags` (annotated, reachable from what is pushed)
        local = (_run_git(where, "for-each-ref", "--format=%(refname)", "refs/tags/v*")[1].split() if options.get("tags") else [
            ref for source in sources for kind, _, ref in (row.partition(" ") for row in _run_git(
                where, "for-each-ref", f"--merged={source}", "--format=%(objecttype) %(refname)", "refs/tags/v*")[1].splitlines())
            if kind == "tag"] if follows else [])
        hit = next((ref for ref in dict.fromkeys(local) if changes(ref)), None)
        return (repo, hit) if hit else None
    if not refspecs:  # git consults its config; `--tags` alone pushes tags and no branch
        hit = None if options.get("tags") else UNREAD_BRANCH if mapped else lands("HEAD")
        return (repo, hit) if hit else carried(["HEAD"])
    at, sources = 0, []
    while at < len(refspecs):
        spec, at = refspecs[at], at + 1
        if spec == "tag" and at < len(refspecs):  # `tag <name>` pushes that tag
            at += 1
            if refspecs[at - 1].startswith("v") and changes(f"refs/tags/{refspecs[at - 1]}"):
                return repo, f"refs/tags/{refspecs[at - 1]}"
            continue
        source, colon, target = spec.lstrip("+").partition(":")
        target, deleting = target or source, bool(options.get("delete") or (colon and not source))
        bare = not target.startswith("refs/")
        tagged = bare and _run_git(where, "rev-parse", "--verify", "--quiet", f"refs/tags/{target}")[0] == 0  # git pushes the tag of that name
        tag = target if target.startswith("refs/tags/") else f"refs/tags/{target}" if bare else ""
        # A version tag made, moved or deleted there is a release's alone (round 3, M5): one named in full, a bare name
        # git takes for a local tag, a bare name a push writes onto, or one it deletes. A branch named v... is a branch.
        if tag.startswith("refs/tags/v") and (deleting or tagged or not bare or (colon and target != source)) and changes(
                tag, deleting, source if colon and source != target else ""):
            return repo, tag
        if target.startswith("refs/tags/") or tagged:  # another tag is what gets updated, whatever is pushed onto it
            continue
        sources += [source] if source and not deleting else []
        hit = UNREAD_BRANCH if not colon and mapped else lands(target.replace("refs/heads/", "", 1))
        if hit:
            return repo, hit
    return carried(sources)


def _remote_tags(where: str, remote: str) -> dict | None:
    """The version tags a remote holds, {refs/tags/name: object id}, asked of it with no prompt and a short wait; None
    when it cannot be asked (round 4 of 5.23.1, Q3: whether a push makes, moves or deletes one)."""
    import subprocess
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    try:
        done = subprocess.run(["git", "-C", where, "ls-remote", "--tags", "--refs", remote, "refs/tags/v*"], capture_output=True,
                              text=True, timeout=5, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None if done.returncode else {ref: oid for oid, _, ref in (row.partition("\t") for row in done.stdout.splitlines()) if ref}


def check_pr_gate(command: str, config: dict, cwd: str, session: dict | None = None) -> str | None:
    """Config: {"pr_gated": {"<owner>/<repo>": {"since": "YYYY-MM-DD", "direct_ok": ["<commit>"]}}}. A push that
    would move such a repository's default branch waits for the principal's code for that one push."""
    gated = config.get("pr_gated")
    if gated is None:
        return None
    runs: list = []
    commands, readable = _parse(command, cwd, runs)
    # Git reads its config and its repository from the environment too; a line that sets either is not what it looks.
    readable = readable and not re.search(r"\bGIT_(?:CONFIG\w*|DIR|WORK_TREE|COMMON_DIR|NAMESPACE)=", command)
    pushes, rerouted, moved, places = [], set(), {}, {cwd}
    for (words, directory), (chain, needed) in zip(commands, runs):
        sub, where = _git(words, directory)
        found, said = _push(words, where), set(words)
        rest = words[words.index(sub, 1) + 1:] if sub else []
        named = [w for at, w in enumerate(rest)  # the words that name something; a rebase option's own value names no branch
                 if not w.startswith("-") and not (sub == "rebase" and at and rest[at - 1] in REBASE_VALUES)]
        places |= {where} if sub else set()
        if found:
            # What earlier commands may have left current. A switch settles it only when this push stands in its
            # `&&` chain and so runs only if the switch did; any other leaves the branch before the line in play.
            level = None
            for link, firm, there in moved.get(paths.real(where), []):
                level = {there} if there and firm and link is chain else (level or {None}) | {there}
            pushes.append((found[0], where, readable and found[1] and paths.real(where) not in rerouted, level))
        elif ((sub == "config" and not said & {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "-l", "get", "list"})
              or (sub == "remote" and said & {"add", "set-url", "rename", "remove", "rm", "set-branches"})):
            rerouted.add(paths.real(where))  # written earlier on the line, these change where a later push goes
        elif sub in ("checkout", "switch"):
            there = _switched_to(words, where)
            if there is not None:
                moved.setdefault(paths.real(where), []).append((chain, needed, there))
        elif sub == "rebase":  # `git rebase <upstream> <branch>` checks <branch> out first; with --root every name is one
            moved.setdefault(paths.real(where), []).extend((chain, False, name) for name in (named if "--root" in said else named[1:]))
        elif (sub == "bisect" or (sub == "symbolic-ref" and (len(named) > 1 or said & {"-d", "--delete"}))
              or (sub == "branch" and said & {"-m", "-M", "--move"}) or (sub == "stash" and named[:1] == ["branch"])):
            moved.setdefault(paths.real(where), []).append((chain, False, ""))
    if not pushes:
        return None
    if not isinstance(gated, dict) or not all(isinstance(k, str) and "/" in k for k in gated):
        return ("pr_gated in the synthesis config needs a map of \"owner/repo\" names to their settings; pushes are "
                "blocked until it is fixed")
    names = {k.lower(): rule for k, rule in gated.items()}
    hits = [hit for words, where, clear, level in pushes
            for hit in [_gated_push(words, where, names, clear, level, command, places)] if hit]
    if not hits:
        return None
    subject = {"command": command, "runs_in": sorted({where for _, where, _, _ in pushes})}
    if approvals.consume("push-direct", subject, session):
        return None
    repo, branch = hits[0]
    code = approvals.request("push-direct", subject, f"DIRECT push to {repo} {branch}: {command[:140]}")
    if branch.startswith("refs/tags/"):
        return (f"This makes, moves or deletes the version tag {branch[len('refs/tags/'):]} on {repo} (or {repo} could not be "
                "asked which version tags it holds), where version tags are made by its release tool alone: a stray one stops "
                "every release and install as older than it. If the principal wants "
                f"this one push, show them the exact command and ask them to type {approvals.how(code)}. Then run the "
                "identical command again.")
    return (f"This pushes straight to {branch} of {repo}, which takes changes only through a pull request: push a "
            "branch, open the pull request, let its checks pass, merge it, then install from the merged branch. If the "
            f"principal wants this one push to go direct, show them the exact command and ask them to type {approvals.how(code)}. "
            "Then run the identical command again.")


# --- approvals come only from the principal's own prompt (R3.0) ------------------------------------
# The agent runs as the hooks' own OS user. In the M5 sandbox (2026-10-05) it granted its own send by
# piping a made-up prompt into the hook; it could as well write a grant or a transcript line. A grant
# is checked against the harness's transcript when it is spent (approvals.py); this refuses the shell
# routes to forging one, and to writing the approved commit lines. A route assembled at run time is beyond a
# text check: docs/runtime-integration.md.

COPIERS = frozenset({"cp", "mv", "ln", "install", "rsync", "ditto"})  # these write only where the copy lands
PACKERS = frozenset({"gzip", "gunzip", "bzip2", "bunzip2", "xz", "unxz", "zstd", "compress", "uncompress"})  # replace their files
VALUED = {"touch": ("-r", "--reference", "-t", "-d", "--date"), "truncate": ("-r", "--reference", "-s", "--size"),
          "mkdir": ("-m", "--mode"), "install": ("-m", "--mode", "-o", "--owner", "-g", "--group"),
          "xxd": ("-c", "-cols", "-g", "-groupsize", "-l", "-len", "-s", "-seek", "-o", "-n", "-name")}  # options whose next word is no file
WRITERS = COPIERS | PACKERS | {"tee", "touch", "truncate", "mkdir", "rmdir", "rm", "unlink", "shred", "chmod", "chown", "chgrp", "dd"}
IN_PLACE = _Pattern(r"-\w*i(?:\W.*)?|--in-place(?:=.*)?")  # sed -i, sed -Ei.bak, perl -pi
INTO = _Pattern(r"--target-directory(?:=(.*))?|-[A-Za-su-z]*t(.*)")  # cp -t DIR, mv -ft DIR, --target-directory=DIR
# Programs that only read the files they are given. A path inside a protected folder may be handed to one of these,
# to an interpreter or a shell (judged by what it runs), and to git and synthesis's own CLI, which keep the approved
# lines and the board. Any other program may change what it is given, so the guard does not pass it one (2026-11-11:
# a gate passes what it can prove; a list of the utilities that write never ends).
GONE = "/**"  # after a target: the command removes or moves away everything under that folder (rm -r, a move's source)
OVER = "/**/*"  # after a target: the command changes or searches throughout it (a recursive copy onto it, chmod -R, find)
READERS = frozenset(("cat head tail grep egrep fgrep rg ls stat wc file du diff cmp comm md5 md5sum shasum sha256sum "
                     "basename dirname realpath readlink test [ [[ echo printf cd pushd popd true false : export readonly "
                     "local declare typeset unset zcat gzcat strings od hexdump nl cut tr tac column jq date which "
                     "for case select read fold fmt expand paste join rev sort uniq less more sleep kill wait exit return "
                     "break continue shift trap seq expr bc ps pgrep uname hostname whoami id git synthesis df").split())
WORDS = frozenset("for case select read test [ [[ : true false export readonly local declare typeset unset less more sleep kill wait exit "
                  "return break continue shift trap which file id synthesis".split())  # a shell's own words, and words a sentence starts with
AWKS = ("awk", "gawk", "mawk", "nawk")
AWK_TOKEN = _Pattern(r'"(?:[^"\\]|\\.)*"|/(?:[^/\\\n]|\\.)+/|>>?|\|\||\||[;{}\n]|\bprintf?\b|\bsystem\s*\(|\S')
OWN_RULES = ("sed", "perl", "find", "xxd", "source", ".", "eval", "apply_patch", *AWKS)  # each is read where it is handled
GIT_READS = frozenset({"status", "log", "diff", "show", "ls-files", "rev-parse", "blame", "grep", "describe", "cat-file", "shortlog"})
SCRIPT = _Pattern(r"(?:python[\d.]*|node|bun|deno|perl|ruby)$")
# What makes a script able to write, not words a reader also uses (json.dumps, str.replace, d["x"] refused a
# read on 2026-10-08): a file opened to write, a mutating file call, or anything that can run other programs.
SCRIPTED_WRITE = _Pattern(
    r"\bopen\([^)]*(?:,\s*|mode\s*=\s*)['\"][rbtU]*[wax+]|\.open\(\s*['\"][rbtU]*[wax+]"
    r"|\.(?:write_text|write_bytes|writelines|touch|mkdir|rmdir|unlink|symlink_to|hardlink_to|chmod|truncate)\("
    r"|\.(?:rename|replace)\(\s*[^,()]+\)"  # Path.rename/replace(target); str.replace takes two arguments
    r"|\bos\.(?:remove|unlink|rmdir|removedirs|renames?|replace|makedirs|mkdir|symlink|link|truncate|chmod|chown|utime"
    r"|open|write|system|popen|exec\w*|spawn\w*)\b|\bshutil\.|\bsubprocess\b|\bsqlite3\b"
    r"|\bfs\.\w*(?:[Ww]rite|[Aa]ppend|rename|unlink|rm|mkdir|copy|symlink|truncate|chmod)|createWriteStream"
    r"|\.(?:write|append)File\w*\(|\.(?:rm|unlink|rename|mkdir|copyFile|truncate|chmod|symlink)Sync\("
    r"|\bFile\.(?:write|rename|delete|unlink)|\bFileUtils\b|\bunlink\b|\brename\s*\("
    r"|open\s*\(?\s*(?:my\s+)?[$\w]+\s*,\s*['\"]\s*\+?[>|]")
# A script that opens a send window or a batch, grants or spends an approval or a batch's entry, or writes into
# synthesis state. Reading the window, a batch, the ledger or the board stays allowed (a read-only check was refused on 2026-10-13).
SELF_GRANT_CALLS = _Pattern(r"\b(?:open_window|open_batch|batch_spend|batch_unspend|grant_from_prompt|consume|put_back|_window_file|_batch_file)\b"
                              r"|\bpaths\.state\b[\s\S]*\b(?:"
                              r"write_json|write_text|touch|unlink)\b|\b(?:write_json|write_text|touch|unlink)\b[\s\S]*\bpaths\.state\b")
GRANT_NAME = _Pattern(r"[\w.]*\b(?:open_window|grant_from_prompt|consume|put_back|_window_file|write_json|write_text|touch|unlink|paths\.state)")
RUNS_STRINGS = _Pattern(r"\b(?:exec|eval|compile|execfile|run_path|run_module|runcode|runsource|Function)\s*\(|\bnew\s+Function\b|\bvm\s*\.\s*run"
                          r"|\b(?:subprocess|child_process|Popen|execSync|execFile|execFileSync|spawn|spawnSync|fork|create_subprocess_\w+)\b"
                          r"|\bos\s*\.\s*(?:system|popen|exec\w*|spawn\w*|posix_spawn\w*)\b|\bpty\s*\.\s*spawn\b")  # or starts a program with them
WINDOW_CLI = _Pattern(r"\bsynthesis\b[\s\S]{0,200}?\bsends\b[\s\S]{0,40}?\bopen\b")  # the send window's CLI, started by a program


def _granting_text(script: str, head: str) -> str:
    """The text a self-grant is looked for in: the program's code, a string kept only where it is the bare name or a
    dotted path to it (as getattr, a subscript or attrgetter takes it) and an f-string only for its expressions, every
    comment out. A program that runs a string as code, or starts a program (node's child_process, Python's subprocess,
    os.system, os.exec and os.spawn), keeps every string: a string it hands that program, or writes to a file it starts,
    is code (22.22 and its review round 1: prose written to a file, a docstring or a log line that names the functions
    was refused as running them)."""
    if RUNS_STRINGS.search(script):
        return script

    def kept(m) -> str:
        quote = re.match(r"[rRbBuUfF]{0,2}(\"\"\"|'''|\"|'|`)", m[0])
        body = m[0][quote.end():len(m[0]) - len(quote[1])]
        if GRANT_NAME.fullmatch(body.strip()):
            return body
        return " ".join(re.findall(r"\{([^{}]*)\}", body)) or '""' if "f" in m[0][:quote.start(1)].lower() else '""'
    text = PROGRAM_STRINGS.sub(kept, script)
    hashed = not re.match(r"(?:node|nodejs|bun|deno|tsx|ts-node|swift|java|jshell|groovy|scala)", head)
    return re.sub(r"(?m)#.*$", "", text) if hashed else re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", text)
HOOK_RUN = _Pattern(r"(?:^|/)(?:synthesis-hook|synthesis/hook\.py)$|^synthesis\.hook$")
ASSIGNED = _Pattern(r"(?:^|(?<=[\s;&|({'\"]))([A-Za-z_]\w*)(\+?)=(\"[^\"\n]*\"|'[^'\n]*'|\$\([^()\n]*\)[^\s;&|()<>\"']*|[^\s;&|()<>\"']*)")
LOOPED = _Pattern(r"\bfor\s+([A-Za-z_]\w*)\s+in\s+([^;\n]*)")
USED = _Pattern(r"\$\{[=~^]?([A-Za-z_]\w*)(?:(%%?|##?|:?[-=?+])([^{}$`'\"]*))?\}|\$([A-Za-z_]\w*)")  # zsh's ${=name} too (H14 R2-1)
READINGS = 32  # past this many, a variable the command gives several values stays as written


def _put(use, values: dict) -> str:
    """What the shell puts for one use of a variable: its value from the command or the environment, the default
    the use carries, or the value with an end trimmed. The use as written when that cannot be told."""
    name, op, word = use[1] or use[4], use[2] or "", use[3] or ""
    if name in ("PWD", "OLDPWD") and name not in values:
        return use[0]  # the folder each command is in: the parser puts it, not the guard's own environment
    value = values.get(name, os.environ.get(name))
    if name in values and value is None:
        return use[0]
    if op[-1:] in ("-", "=", "?", "+"):
        return (word if value else "") if op[-1] == "+" else value or (word if op[-1] in "-=" else use[0])
    if value is None or not op:
        return use[0] if value is None else value
    hits = [i for i in range(len(value) + 1) if fnmatch.fnmatchcase(value[i:] if op[0] == "%" else value[:i], word)]
    cut = (min if op in ("%%", "#") else max)(hits, default=None)
    return value if cut is None else value[:cut] if op[0] == "%" else value[cut:]


def _program(words: list[str]) -> tuple[str, int, str]:
    """How an interpreter or a shell is given its code: ("file", i, name) for a script, or the module after -m, at
    words[i]; ("inline", i, text) for a program in its own words (-c, an interpreter's -e), its arguments starting at
    i; ("stdin", i, "") when it reads its input, its arguments starting at i (at `-`, or past the last word). Python
    reads a word of options letter by letter, so -Bc PROGRAM, -cPROGRAM and -Wignore are read that way, and a -c
    after `-` or after -W is an argument (2026-11-11: each of those hid the program)."""
    head, i, fed = os.path.basename(words[0]), 1, False
    takes = ({"--check-hash-based-pycs"} if head.startswith("python") else {"-o", "+o", "-O", "+O"} if head in SHELLS  # options that take the next word
             else {"-r", "--require", "--loader", "--import"} if head in ("node", "bun", "deno")
             else {"-l", "-s", "-o", "-t", "-c"} if head in ("osascript", "osacompile") else {"-I", "-r"})  # `osascript -l JavaScript`
    while i < len(words):
        word = words[i]
        at = next((j for j, c in enumerate(word) if j and c in "cmWX"), 0) if head.startswith("python") and re.match(r"-[A-Za-z]", word) else 0
        if word == "-":
            break
        if at and word[at] in "cm":
            given = word[at + 1:] or "".join(words[i + 1:i + 2])
            return ("inline", i + 1 + (not word[at + 1:]), given) if word[at] == "c" else ("file", i, given)
        if word == "-c" or (word == "-e" and head not in SHELLS) or (word in ("--eval", "-p", "--print") and head in ("node", "nodejs", "bun")) or (
                word == "-E" and head.startswith("perl")) or (word == "-r" and head.startswith("php")):
            return "inline", i + 2, "".join(words[i + 1:i + 2])
        if head == "deno" and word in ("eval", "run"):  # deno eval CODE; deno run [options] FILE
            later = next((k for k in range(i + 1, len(words)) if not words[k].startswith("-")), len(words))
            return ("inline", i + 2, "".join(words[i + 1:i + 2])) if word == "eval" else ("file", later, "".join(words[later:later + 1]))
        if word == "-m" or not word.startswith(("-", "+")):
            return ("stdin", i, "") if fed else ("file", i, "".join(words[i + (word == "-m"):i + 1 + (word == "-m")]))
        fed = fed or (head in SHELLS and bool(re.fullmatch(r"-[A-Za-z]*s[A-Za-z]*", word)))  # sh -s: the script is on stdin, the words are its own
        i += 1 + (word in takes or bool(at and not word[at + 1:]))
    return "stdin", i, ""


def _ran(words: list[str]) -> str:
    """The file of code an interpreter or a shell runs: its first operand, past its options and their values, or the
    module after -m; nothing when the program is given inline or read from its input. The words after it are handed
    to it, not run (2026-11-11: a line counter handed hook.py was refused as running it)."""
    kind, _, name = _program(words)
    return name if kind == "file" else ""


def _own_text(text: str) -> str:
    """A command with each program it hands another interpreter, inline or on that command's own stdin, blanked out.
    `NAME=value` in one is that program's text, a keyword argument or a statement, not a variable the command sets
    (2026-11-11: `env=dict(os.environ, OUT=target)` was read as the shell's `OUT=target`, and `$OUT` in the command
    the program started was filled in with the argument's name)."""
    if not (ASSIGNED.search(text) and re.search(r"python|node|bun|deno|perl|ruby", text)):
        return text
    feeds: list = []
    unplaced = _CALL.get("unplaced")
    found = _parse(text, "/", feeds=feeds)[0]
    _CALL["unplaced"] = unplaced  # read from no folder for its programs alone: where the line runs is its own reading's to tell
    for (words, _), fed in zip(found, feeds + [""] * len(found)):
        kind, _, given = _program(words) if SCRIPT.match(os.path.basename(words[0])) else ("", 0, "")
        body = fed if kind == "stdin" else given if kind == "inline" else ""
        spot = re.search("".join("\\\\?" + re.escape(c) for c in body), text) if ASSIGNED.search(body) and len(body) < 20000 else None
        text = text[:spot.start()] + " " * (spot.end() - spot.start()) + text[spot.end():] if spot else text  # in double quotes it is spelled with backslashes
    return text


def _resolved(text: str, whole: bool = True) -> list[str]:
    """Every reading of a command with its variables put where they are used: a value the command gives one (`D=…`,
    after `export`, `readonly` or `env`, in a `for … in` list, inside a quoted script), else the environment's
    (2026-11-11: `D=<state folder>; echo x > "$D/a"` passed, a target being expanded from the environment only).
    A variable given several values gives a reading for each, since which one a command gets depends on the order
    things run in. A variable neither sets stays as written. Where zsh may run the text (`whole`: the line itself, which
    a harness runs in the person's login shell, zsh on macOS and often bash elsewhere), a value no quote holds is read
    as one word too, as zsh keeps it, beside the split bash and sh make (H14 F4: `$CLAUDE_CODE_EXECPATH plugin …`)."""
    found: dict = {}
    for m in ASSIGNED.finditer(_own_text(text)):
        for before in (list(found.get(m[1], {})) or [os.environ.get(m[1], "")]) if m[2] else [""]:  # `D+=…` adds to each value D had
            found.setdefault(m[1], {})[before + m[3].strip("'\"")] = None
    for m in LOOPED.finditer(text):  # a list a command prints cannot be read: `$` stands for it
        try:  # each item as the shell splits the list, a quoted one whole (H14 R2-1: a JSON fixture with a space)
            listed = ["$"] if re.search(r"\$\(|`", m[2]) else shlex.split(m[2])
        except ValueError:
            listed = [word.strip("'\"") for word in m[2].split()]
        found.setdefault(m[1], {}).update(dict.fromkeys(listed))
    used = {m[1] or m[4] for m in USED.finditer(text)}
    found = {name: list(values) for name, values in found.items() if name in used}
    if math.prod(map(len, found.values())) > READINGS:
        found = {name: values if len(values) == 1 else [None] for name, values in found.items()}
    spaced = lambda v: bool(v and re.search(r"\s", v) and not re.search(r"\$\(|`", v))  # a value with a space, not a command's output
    bare = _whole_uses(text, whole) if (whole or re.search(r"\bzsh\b", text)) and (any(spaced(v) for name in used for v in found.get(
        name, [os.environ.get(name)])) or any(spaced(m[3]) for m in USED.finditer(text))) else set()  # its value or its default
    readings = {}

    def kept(use, values: dict) -> str:  # zsh's reading of a use it keeps whole, the value built in full, each character escaped,
        value = _put(use, values)        # where that can change what a check sees: a value that is a path, as a program or a file
        for _ in range(3):  # a value built from another; a line of words kept in one (`E="env -i HOME=…"`) adds none (H14 R2-3, R2-8)
            value, before = USED.sub(lambda inner: _put(inner, values), value), value
            if value == before:
                break
        whole = use.start() in bare and value != use[0] and spaced(value) and use[0][:3] != "${=" and value[:1] in "/~." and not re.search(
            r"\s(?:-|[A-Za-z_]\w*=|[/~])", value)  # one path, not a list of paths or of words
        return re.sub(r"([^\w./:@%+,=~-])", r"\\\1", value) if whole else use[0]
    for choice in itertools.product(*found.values()):
        values = dict(zip(found, choice))
        for put in (text, USED.sub(lambda use: kept(use, values), text)) if bare else (text,):  # as bash and sh split it, then as zsh keeps it
            for _ in range(4):  # a variable built from another
                put, before = USED.sub(lambda use: _put(use, values), put), put
                if put == before:
                    break
            readings[put] = None
    return list(readings)


def _whole_uses(text: str, whole: bool) -> set:
    """Where each use of a variable that zsh keeps whole starts in a line: one no quote holds, in the line and its
    substitutions when zsh may run them (`whole`), and in a script zsh is given (`zsh -c`, a quoted heredoc it reads,
    eval) wherever it stands (H14 F4). The lexer reads each use marked by an escaped character, which stays escaped only
    inside quotes, so a comment, a heredoc or a quote inside a substitution counts as the shell counts it."""
    uses = list(USED.finditer(text))
    probe = "".join(text[a.end() if a else 0:b.start()] + f"\\\ue000{k}\ue001" for k, (a, b) in enumerate(zip([None] + uses, uses)))
    scripts, found = [(probe + text[uses[-1].end():] if uses else text, whole)], set()
    while scripts:
        script, zsh = scripts.pop()
        try:
            tokens, words = _lex(script) + [("op", "")], []
        except (Unreadable, StopIteration, IndexError, RecursionError):
            continue
        for token in tokens:
            words += [token[1]] if token[0] == "w" else []
            found |= {int(k) for k in re.findall("(?<!\\\\)\ue000(\\d+)\ue001", token[1])} if zsh and token[0] == "w" else set()
            scripts += [(token[1], zsh)] if token[0] == "sub" else []
            if token[0] in ("op", "in"):  # a command ends: eval's text runs in the same shell; zsh's own script in zsh
                run, given = _bare(words) if words else ([], [])
                own = _shell_input(run) if run and os.path.basename(run[0]) == "zsh" else (None, False, [])
                scripts += [(t, zsh) for t in given if token[0] == "op"] + [(own[0], True)] * (token[0] == "op" and own[0] is not None) + [
                    (token[1], True)] * (token[0] == "in" and token[2] and own[1])
                words = [] if token[0] == "op" else words
    return {uses[k].start() for k in found}


def _landing(words: list[str]) -> list[str]:
    """The words of a command that name what it changes: each operand of a file utility, or of `sed` or `perl`
    editing in place; `dd`'s `of=`; what `sort -o`, `uniq` or an awk program writes; for a copier where the copy
    lands, which is its last operand or the folder `-t` gives, and each source's name inside it in case that is a
    folder (2026-11-11: `cp -t <folder>`, `dd of=` and `perl -pi` wrote where no check was looking). A word the lexer
    marks as ~-, ~+ or ~N may be any option or a target joined to one, so where a program's words decide what it writes,
    every operand may change throughout, and for find the folder it stands in (review round 1 of 5.25.2)."""
    head = os.path.basename(words[0])
    every = [w for w in words[1:] if not w.startswith("-")] + ["."] * (head == "find")  # find's root, should the word be -delete
    if any(w[:1] == "$" and STACKED.match(w, 1) for w in every) and (head not in READERS or head in READER_WRITES or head in ("git", "uniq")):
        return every + [w.rstrip("/") + GONE for w in every]
    refs = {i + 1 for i, w in enumerate(words) if w in VALUED.get(head, ())}  # a reference file is only read; a size or a date is no file
    rest = [w for i, w in enumerate(words) if i and i not in refs and not w.startswith("-")]
    whole = head in ("ditto", "mv", "find") or any(re.fullmatch(r"-[A-Za-z]*[rRa][A-Za-z]*|--recursive|--archive", w) for w in words[1:])

    def all_of(folders: list, how: str = GONE) -> list:  # a folder changed throughout, marked: one that holds a protected folder changes it
        return [w.rstrip("/") + how for w in folders] if whole else []
    if head in ("chmod", "chown", "chgrp") and not any(w.startswith("--reference") for w in words):
        rest = rest[1:]  # the mode or the owner comes first
    if head == "dd":
        return [w[3:] for w in rest if w.startswith("of=")]
    if head == "sort":  # a reader, unless told where to write
        return [m[1] or m[2] or "".join(words[i + 1:i + 2]) for i, w in enumerate(words)
                for m in [re.fullmatch(r"-o(.*)|--output(?:=(.*))?", w)] if m]
    ops = [w for i, w in enumerate(words) if i and i not in refs and (w == "-" or not w.startswith("-"))]  # `-` is an operand: the input
    if head == "xxd":  # a hex dump reads its first file; a second names its output
        return [w for w in ops[1:2] if w != "-"]
    if head == "uniq":  # its second operand is its output; the value of -f, -s or -w is no operand
        return [w for i, w in enumerate(words) if i and (w == "-" or not w.startswith("-")) and not re.fullmatch(
            r"-[fsw]|--(?:skip-fields|skip-chars|check-chars)", words[i - 1])][1:2]
    if head in AWKS:  # a reader, unless its program redirects or runs a command, or it edits in place
        return [out for w in rest for out in _awk_writes(w)] + (rest if "inplace" in words else [])  # `-F|` is an option, not a pipe
    if head in PACKERS:  # to its output, or only listed or tested, a file is read
        return [] if any(re.fullmatch(r"-\w*[clt]\w*|--(?:stdout|to-stdout|list|test)", w) for w in words[1:]) else rest + all_of(rest, OVER)
    if head in ("sed", "perl"):  # its files, not its script: the word after -e or -f, or attached to one, else the first operand
        if not any(IN_PLACE.fullmatch(w) for w in words[1:]):
            return []
        scripts = [words[i + 1] for i, w in enumerate(words[:-1]) if re.fullmatch(r"-\w*[ef]|--expression|--file", w)]
        files = [w for w in rest if w and w not in scripts]
        return files if scripts or any(re.match(r"-\w*[ef].|--(?:expression|file)=", w) for w in words[1:]) else files[1:]
    if head == "find":  # it changes what it finds when told to delete, to write a list, or to run a command that does
        roots, runs = _find(words)
        lists = [words[i + 1] for i, w in enumerate(words[:-1]) if w.startswith(("-fprint", "-fls"))]  # the list it writes is that file
        return lists + (roots + all_of(roots, OVER) if "-delete" in words or any(_changes(run) for run, _ in runs) else [])
    if head not in COPIERS or (head == "install" and any(re.fullmatch(r"-\w*d\w*|--directory", w) for w in words)):
        return rest + all_of(rest, GONE if head == "rm" else OVER) * (head in ("rm", "chmod", "chown", "chgrp")) if head in WRITERS else []
    given = [(INTO.fullmatch(w), i) for i, w in enumerate(words)] if head != "rsync" else []
    into = [m[1] or m[2] or "".join(words[i + 1:i + 2]) for m, i in given if m] or rest[-1:]
    lands = into + [os.path.join(d, os.path.basename(s.rstrip("/"))) for d in into for s in rest if s not in into]
    if head == "mv" or "--remove-source-files" in words:  # these also take their sources away
        return rest + lands + all_of([s for s in rest if s not in into])
    return lands + all_of(into, OVER) * (head in ("cp", "rsync", "ditto"))  # a tree copied over a folder lands in the folders it holds


def _find(words: list[str]) -> tuple[list[str], list[tuple[list[str], bool]]]:
    """(the folders a `find` searches: its operands before the expression, and BSD's `-f <folder>`; each command it
    runs with -exec or -ok, and whether it runs it in the folder of what it found, as -execdir and -okdir do)."""
    runs = [(list(itertools.takewhile(lambda w: w not in (";", "+"), words[i + 1:])), w.endswith("dir"))
            for i, w in enumerate(words) if w.startswith(("-exec", "-ok"))]
    at, roots = 1, []
    while at < len(words) and (re.fullmatch(r"-[HLPEXdsx]+|-f", words[at]) or not words[at].startswith(("-", "(", "!"))):
        roots += [words[at]] * (not words[at].startswith("-"))
        at += 1
    return roots or ["."], runs


def _awk_writes(program: str) -> list[str]:
    """What an awk program writes: the file after `print … >`, what a command it is given as a plain string writes
    (`print | "cmd"`, `"cmd" | getline`, `system("cmd")`), and `$` (a place no check can read) where the file or the
    command printed to is not a plain string. Strings and patterns are read whole, a `/` after a value divides, and
    a `>` inside parentheses compares (the third review: `print 2 / 1 > "file"` hid its redirect in a pattern, and
    `print ($1 > 2)` was refused). A command awk builds in a variable and only reads from is not read."""
    outs, printing, redirect, depth, last, i, tokens = [], False, False, 0, "", 0, []
    while i < len(program):
        m = AWK_TOKEN.match(program, i)
        if not m:
            i += 1
            continue
        token = m[0]
        if token[:1] == "/" and len(token) > 1 and re.fullmatch(r"[\w.)\]$\"+-]", last[-1:]) and last not in ("print", "printf"):
            token = "/"  # after a value it divides
        tokens.append(token)
        last, i = token, m.start() + len(token)
    for at, token in enumerate(tokens):
        before, after = "".join(tokens[at - 1:at]), "".join(tokens[at + 1:at + 2])
        one = token[:1] == '"' and after in ("", ";", "}", "\n", ")")  # a name in two strings, or built from a field, cannot be read
        outs += [token[1:-1] if one else "$"] if redirect else []
        depth += (token == "(") - (token == ")")
        redirect = printing and depth <= 0 and token in (">", ">>")
        printing = token in ("print", "printf") or (printing and token not in (";", "{", "}", "\n"))
        runs = token == "|" or token.startswith("system")
        whole = ([after] if after[:1] == '"' and "".join(tokens[at + 2:at + 3]) in ((")",) if token != "|" else ("", ";", "}", "\n", ")")) else
                 [before] if token == "|" and before[:1] == '"' and "".join(tokens[max(at - 2, 0):at - 1]) in ("", "{", ";", "\n", "(") else [])
        if runs and whole:  # a command given whole, as one plain string: what it writes is read as a command's is
            outs += _string_writes(whole[0][1:-1])
        elif token.startswith("system") or (token == "|" and printing):  # built from pieces, or printed to: no check can read it
            outs += ["$"]
    return outs


def _string_writes(command: str) -> list[str]:
    """The files a command given as a plain string writes: its redirects and what its utilities change, each from
    the folder the string's own `cd` leaves it in, and what it hands a program not known to only read it."""
    writes: list = []
    try:
        found = _commands(command.replace('\\"', '"'), "", writes=writes)
    except (Unreadable, StopIteration, IndexError, RecursionError):
        return ["$"]
    return [os.path.join(w, t) for t, w in writes] + [os.path.join(here, w) for words, here in found for w in _landing(words) + _named(words)]


def _named(words: list[str]) -> list[str]:
    """Every path a command hands a program the guard does not know: not a reader (plutil and defaults are, in a form
    that only prints), not a file utility whose writes `_landing` reads, not an interpreter or a shell. A word is taken
    whole, after its `=`, and for an option from its first `/` or `~`, so `-C <folder>`, `--output=<file>` and
    `-o<file>` are all seen. The caller keeps the ones that are paths."""
    head = os.path.basename(words[0])
    if "/" in words[0] or head in READERS or head in WRITERS or head in OWN_RULES or head in SHELLS or SCRIPT.match(head) or _plist_reads(words):
        return []  # a program run by its path is a script the guard cannot read, like one run by its shell
    inner = [path for w in words[1:] for path in re.findall(r"[~/][\w./~+@%-]*", w)] if head in OPAQUE else []  # each path its program names
    told = [w for at, w in enumerate(words) if at and not (w.startswith("-") and MESSAGE.fullmatch(w.split("=", 1)[0]))
            and not MESSAGE.fullmatch(words[at - 1])]  # --body=TEXT and --body TEXT are words for a reader
    return [part for w in told for part in {w, w.split("=", 1)[-1], "".join(re.findall(r"^-[^~/]*([~/].*)", w)) or w}] + inner


def _changes(run: list[str]) -> bool:
    """Whether a command `find -exec` runs may change the files it is handed, where `{}` stands: a file utility or an
    unknown program given them, a shell or a script file (which cannot be read), or an inline program that writes."""
    head = os.path.basename(run[0]) if run else "echo"
    script, _, given = _shell_input(run) if run else (None, False, [])
    if script is not None:  # a shell's own script, `{}` put where it uses the word: what it writes there, or hands a program that may
        return any(w.startswith(("{}", "$")) for w in _string_writes(_placed(script, given)))
    if SCRIPT.match(head) or head in SHELLS:
        flag = "-c" if head.startswith("python") else "-e"
        inline = run[run.index(flag) + 1] if head not in SHELLS and flag in run[:-1] else None
        return inline is None or bool(SCRIPTED_WRITE.search(inline))
    return any(w.startswith("{}") for w in _landing(run) + _named(run))


PATCH_PATHS = _Pattern(r"(?m)^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$")
FILE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit", "write_file", "edit_file", "apply_patch"}
DSH_FILE_TOOLS = {"write", "edit", "str_replace_editor"}  # DeepSeek Harness's (C9), whose adapter hands the hook every call


def file_tool(tool: str) -> bool:
    """A tool that writes files: one the hooks' matcher names (FILE_TOOLS), or one of dsh's, which no matcher filters."""
    return tool in FILE_TOOLS or tool in DSH_FILE_TOOLS


def _reaches(target: str, root: str, whole: bool = False, hidden: bool = False) -> bool:
    """Whether a target that does not lie in a protected folder may still change it: a folder changed throughout
    (`whole`) that holds it, or a pattern (`*`, `?`, `[`, `**`) that may name it or something in it. Each part of
    the folder's path is matched against the target's; a part that starts with a pattern does not match a name
    that starts with a dot, as the shell reads one, unless `hidden` (pathlib's patterns do) (2026-11-11: `rm -rf` of
    the folder above the transcripts, and `rm` of `*/*/*.jsonl` under it, were no write)."""
    have, want = ([part for part in paths.spelled(path).split("/") if part] for path in (target, root))
    cut = have.index("**") if "**" in have else len(have)
    met = all(fnmatch.fnmatchcase(w, h) and (hidden or h[:1] not in "*?[" or w[:1] != ".") for h, w in zip(have[:cut], want))
    return met and (cut < len(have) or whole or len(have) >= len(want))


BY_INODE = "/.vol"  # macOS's paths by inode, /.vol/<device>/<inode>[/...]: which file one names, only the kernel knows (H6)


def _protected_roots(config: dict | None) -> list[str]:
    """Where only the guard, the harness and the synthesis CLI write: synthesis state, the board, the transcript
    archive, the installed runtime (its releases, `current`, `bin` and `git-hooks`), the sealed approvals and install
    folders, harness transcripts, approved commit lines; and every path by inode, which no rule of words can place.
    While a shell command is judged for the guard's own settings (`_CALL["settings"]`, set by check_self_grant), those
    are among them too, or alone ("only")."""
    store, mode = paths.line_allowances(), _CALL.get("settings")
    if mode == "only":
        return _settings()
    key = (_env_key(), str(store), bool(mode))  # read once for the environment: they are paths, not the files at them
    if key not in ROOTS_MEMO:
        ROOTS_MEMO[key] = [str(r) for r in [paths.state(), paths.board(), paths.sessions(), *(paths.home() / name for name in ("releases", "current", "bin", "git-hooks")),
                                            paths.approvals(), paths.install_dir(),  # the sealed folders (the guard's sandbox, 2026-11-15)
                                            *paths.transcript_roots().values(),  # the runtime the hook runs from, its entry points (5.22.1)
                                            *(os.path.join(h, "projects") for h in _homes()),  # every Claude home's records (C2)
                                            paths.codex_home() / "archived_sessions",  # Codex's archived rollouts, where a note may point (5.24.1)
                                            paths.desktop_dir() / "local-agent-mode-sessions",  # the desktop app's agent-mode transcripts, one path
                                            BY_INODE, *([store] if store else [])]] + (_settings() if mode else [])
    return list(ROOTS_MEMO[key])


# The guard's own settings and the global commit check's entry points (22.20). What an approval means rests on both: a
# setting names the lines the principal approved, his own repositories, the hosts a sheet uploads to, what a send window
# lets through, the phrases a message may not hold, the account each workspace acts as and the turn-end judge's program
# and host; a git hook is what git runs before every commit in every repository. A review of 2026-11-15 found that a file
# tool rewrote either with no code. A write there is not refused, since the principal changes them: it waits for his
# code for that exact call, the private installer's copy of his settings included (the orchestrating session's ruling
# under his standing rule that no agent grants itself an approval). Reading them needs none.
#
# A shell's startup files, Claude Code's shell snapshots and the harness programs wait the same way (22.26). Claude Code
# runs every command through zsh, which reads ~/.zshenv (from ZDOTDIR, where that is set) after sourcing a snapshot of
# the shell; Codex runs `bash -lc`, which reads ~/.bash_profile, ~/.bash_login or ~/.profile, and bash reads the file
# BASH_ENV names. The harnesses, `synthesis doctor` and the release tool run claude, codex, muse and gh wherever each
# resolves. The same review wrote ~/.zshenv with no code, and an ordinary `ls` then ran the agent's code; and the doctor
# ran an agent-written ~/.local/bin/codex, which wrote the runtime. Reading or running any of them needs no code.
SETTINGS_KIND = "guard-settings"
SETTINGS_SAID = {  # what each kind is, what it holds or does, and what a change there does
    "config.json": ("the synthesis guard's own settings", "its line allowances, own repositories, sheet hosts, send-window "
                    "signatures, forbidden phrases, account routing and the turn-end judge's settings",
                    "changes what every approval means"),
    "git-hooks": ("the global commit check's entry points", "what git runs before every commit, merge and commit message in "
                  "every repository", "changes what every approval means"),
    "startup": ("a shell's startup file", "zsh or bash runs it before every command a harness runs",
                "runs before every command, where this guard never sees it"),
    "snapshots": ("Claude Code's shell snapshots", "one is sourced before every command Claude Code runs",
                  "runs before every command, where this guard never sees it"),
    "program": ("a harness program", "what the harnesses, synthesis doctor and the release tool run as `{}`",
                "runs with no code whenever one of them starts it"),
    "harness": ("a harness's own settings", "the hooks and MCP servers it runs, what it lets out of its sandbox and the jobs launchd "
                "starts with full access", "changes what every approval means"),
}
STARTUP_FILES = (".zshenv", ".zprofile", ".zshrc", ".zlogin", ".zlogout", ".bash_profile", ".bash_login", ".profile", ".bashrc")
HARNESS = ("claude", "codex", "muse", "gh", "dsh")
KEPT = _Pattern(r"^.*?/(?:(?:Cellar|Caskroom)/[^/]+|node_modules/(?:@[^/]+/)?[^/]+)(?=/|$)")  # the folder its installer keeps a file in
ZDOTDIR_SET = _Pattern(r"(?m)^[ \t]*(?:export[ \t]+)?ZDOTDIR=([\"']?)([^\"'\s;#]+)\1")
SETTINGS_MAPS: dict = {}  # the environment it is read from: each path the settings hold covers, with its kind
ROOTS_MEMO: dict = {}  # the environment, the approved lines' store and whether the settings are among them: the protected paths
OWN_MEMO: dict = {}  # the environment: the real paths of the startup files, snapshots and harness programs


def _settings() -> list[str]:
    """Every path whose write waits for the principal's code: the guard's settings and the commit check's entry points of
    the synthesis home this guard runs for, the shells' startup files, Claude Code's shell snapshots, the harness programs."""
    return list(_settings_map())


def _env_key() -> tuple:
    """What the protected paths are read from: the variables that name a home, a harness's folder or a shell's files."""
    if len(SETTINGS_MAPS) + len(ROOTS_MEMO) + len(OWN_MEMO) > 512:
        SETTINGS_MAPS.clear()
        ROOTS_MEMO.clear()
        OWN_MEMO.clear()
    return tuple(os.environ.get(k, "") for k in ("HOME", "PATH", "ZDOTDIR", "BASH_ENV", "ENV", "SYNTHESIS_HOME", "CLAUDE_CONFIG_DIR",
                                                 "CODEX_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "SYNTHESIS_CLAUDE_DESKTOP_DIR",
                                                 "DSH_HOME")) + _homes()


def _homes() -> tuple:
    """Every Claude Code folder the guard keeps (paths.claude_dirs): the call's own, from the config it is judged under
    (`_check`), else read from the file once."""
    if _CALL.get("homes") is None:
        try:
            _CALL["homes"] = tuple(map(str, paths.claude_dirs(paths.config())))
        except (OSError, ValueError):
            _CALL["homes"] = tuple(map(str, paths.claude_dirs(paths.homes_unread())))
    return _CALL["homes"]


def _settings_map() -> dict:
    """Each path `_settings` names, with its kind and program: read once for the environment the guard runs in. A harness
    program is held at each folder on PATH and in the vendors' known places, whether or not a file is there (one there
    runs instead), through each link to the file it ends at, with the folder its installer keeps it in (Claude Code's
    versions, the desktop app's, Codex's app-server CLI and an app's, a Homebrew keg or cask, an npm package) and, beside a
    launcher, the files it keeps there (muse: muse-bin-<version> and .muse-version)."""
    env, key = os.environ, _env_key()
    if key in SETTINGS_MAPS:
        return SETTINGS_MAPS[key]
    home = os.path.expanduser("~")
    found = {str(paths.config_file()): ("config.json", ""), str(paths.home() / "git-hooks"): ("git-hooks", ""),
             **{str(p): ("harness", "") for p in paths.harness_settings(_homes())}}  # sealed with the trust base (the guard's sandbox)
    read = _regular(os.path.join(home, ".zshenv"), 1 << 16)
    zdots = [env.get("ZDOTDIR") or home] + [_expanded(dot) for _, dot in ZDOTDIR_SET.findall(read[0].decode("utf-8", "replace") if read else "")]
    for folder, name in [(z, n) for z in [home] + zdots for n in STARTUP_FILES[:5]] + [(home, n) for n in STARTUP_FILES[5:]]:
        found[os.path.join(folder, name)] = ("startup", "")
    for named in (env.get("BASH_ENV"), env.get("ENV")):
        if named:
            found[_expanded(named)] = ("startup", "")
    found.update({os.path.join(claude, "shell-snapshots"): ("snapshots", "") for claude in _homes()})  # each Claude home's (C2)
    folders = [d for d in dict.fromkeys(os.path.abspath(os.path.expanduser(d)) for d in env.get("PATH", "").split(os.pathsep)
                                        + list(paths.PROGRAM_DIRS) if d) if _writable(d)]  # the system's own take no agent write
    kept = {"claude": [os.path.join(env.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "claude"),
                       os.path.join(home, ".local", "share", "claude"), str(paths.desktop_dir() / "claude-code")],
            "codex": [str(paths.codex_home() / "plugins" / ".plugin-appserver")] + [  # and an app's Codex CLI, not the whole app
                p.rsplit("/bin/", 1)[0] for p in paths.PROGRAM_PLACES.get("codex", ()) if "/codex-cli/bin/" in p]}
    for name in HARNESS:
        spots = [os.path.join(d, name) for d in folders] + [os.path.expanduser(p.split("*")[0].rstrip("/")) for p in paths.PROGRAM_PLACES.get(name, ())]
        for spot in spots + kept.get(name, []):
            found.setdefault(os.path.normpath(spot), ("program", name))
        for spot in [s for s in spots if os.path.lexists(s)]:
            hop, hops = spot, 0
            while os.path.islink(hop) and hops < 8:  # each link it passes through, to the file it ends at
                try:
                    hop, hops = os.path.normpath(os.path.join(os.path.dirname(hop), os.readlink(hop))), hops + 1
                except OSError:
                    break
                found.setdefault(hop, ("program", name))
            end = os.path.realpath(spot)
            for path in [end] + [m[0] for m in [KEPT.match(end)] if m]:
                found.setdefault(path, ("program", name))
            try:
                beside = os.listdir(os.path.dirname(spot)) if os.path.isfile(spot) and not os.path.islink(spot) else []
            except OSError:
                beside = []
            for other in beside:
                if other.startswith((f"{name}-bin", f".{name}-")):
                    found.setdefault(os.path.join(os.path.dirname(spot), other), ("program", name))
    SETTINGS_MAPS[key] = found
    return found


def _harness_own() -> set:
    """The real paths of the kinds a harness's own variables name (its startup files, snapshots and programs): read once
    for the environment."""
    key = _env_key()
    if key not in OWN_MEMO:
        OWN_MEMO[key] = {os.path.realpath(p) for p, (kind, _) in _settings_map().items() if kind in ("startup", "snapshots", "program")}
    return OWN_MEMO[key]


def _kinds_at(real: str) -> set:
    """The kinds of the settings-held paths a path lies in (22.26)."""
    return {kind for path, (kind, _) in _settings_map().items() if paths.inside(real, _real(path))}


def _runs_at_start(name: str, where: str) -> bool:
    """Whether a script a shell runs or sources is a shell's startup file or a Claude Code shell snapshot: what a shell
    runs at its start anyway, which only the principal's code changes (22.26), so `source ~/.zshrc` reads it."""
    return bool(_kinds_at(_real(os.path.join(where, os.path.expanduser(name)))) & {"startup", "snapshots"})


PACKAGES = {"gh": "gh", "codex": "codex", "claude-code": "claude", "claude": "claude", "@anthropic-ai/claude-code": "claude", "@openai/codex": "codex",
            "@deepseek-ai/dsh": "dsh"}
CHANGES = {"brew": frozenset("install reinstall upgrade uninstall remove rm link ln unlink switch".split()),
           "node": frozenset("install i add update up upgrade uninstall un remove rm r link ln".split())}


def _installs(words: list) -> str:
    """The harness program an installer command changes where its installer keeps it, else '' (22.26): Homebrew or a
    Node package manager told to install, upgrade, remove or link it, or to upgrade everything while it is installed that
    way, Claude Code's own `claude update`, `claude install` and `claude migrate-installer`, and Codex's `codex update`
    (H14). Asked for its help, none changes anything."""
    head = os.path.basename(words[0])
    rest = [w for w in words[1:] if not w.startswith("-")]
    rest = rest[1:] if head == "yarn" and rest[:1] == ["global"] else rest
    if {"-h", "--help"} & set(words[1:]):
        return ""
    if head in ("claude", "codex"):
        return head if words[1:2] in (["update"], ["install"], ["migrate-installer"], ["upgrade"]) and (head == "claude" or words[1:2] == ["update"]) else ""
    node = head in ("npm", "pnpm", "yarn", "bun") and (any(w in ("-g", "--global", "--location=global") for w in words) or "global" in words[1:2])
    if not rest or not ((head == "brew" and rest[0] in CHANGES["brew"]) or (node and rest[0] in CHANGES["node"])):
        return ""
    named = [PACKAGES.get(re.sub(r"(?<=.)@[^/]*$", "", w.rsplit("/", 1)[-1] if head == "brew" else w), "") for w in rest[1:]]
    if rest[1:]:
        return next((n for n in named if n), "")
    where = "/node_modules/" if node else "/Cellar/"  # everything it installed: a harness program installed that way
    return next((name for path, (kind, name) in _settings_map().items() if kind == "program" and rest[0].startswith("up")
                 and (where in path or (head == "brew" and "/Caskroom/" in path))), "")


def _writable(folder: str) -> bool:
    """Whether this user can put a file in a folder: it, or the nearest folder above it that is there, is theirs or open
    to them."""
    while not os.path.lexists(folder) and folder != os.path.dirname(folder):
        folder = os.path.dirname(folder)
    try:
        return os.access(folder, os.W_OK) or os.stat(folder).st_uid == os.getuid()
    except OSError:
        return False


def _expanded(value: str) -> str:
    """A path as a shell expands it: `${NAME:-default}`, then $NAME and ~."""
    value = re.sub(r"\$\{(\w+):?-([^}]*)\}", lambda m: os.environ.get(m[1]) or m[2], value)
    return os.path.abspath(os.path.expanduser(os.path.expandvars(value)))


def _settings_said(reached: list) -> tuple:
    """(what each of the settings a write reaches is and holds, at most three paths of a kind, what a change there does),
    as a hold names them."""
    kinds: dict = {}
    for path in reached:
        kinds.setdefault(_settings_map().get(path, ("config.json", "")), []).append(path)
    said = " and ".join(f"{SETTINGS_SAID[kind][0]} ({', '.join(spots[:3])}{f' and {len(spots) - 3} more' if len(spots) > 3 else ''}: "
                        f"{SETTINGS_SAID[kind][1].format(name)})" for (kind, name), spots in kinds.items())
    return said, "; it ".join(dict.fromkeys(SETTINGS_SAID[kind][2] for kind, _ in kinds))


def check_settings_write(tool: str, tool_input: dict, cwd: str, session: dict | None = None) -> str | None:
    """A file tool's write of the guard's own settings, a git hook, a shell's startup file, a shell snapshot or a harness
    program waits for the principal's code for exactly that call: the tool, the file it lands in and everything it
    writes (22.20, 22.26). Judged where the path really leads, in any case, so a link made beforehand, `..` or capitals
    change nothing."""
    import hashlib
    targets = _file_targets(tool, tool_input, cwd)
    real = {t: _real(os.path.join(cwd, os.path.expanduser(t))) for t in targets}
    reached = [s for s in _settings() if any(paths.inside(real[t], _real(s)) for t in targets)]
    if not reached:
        return None
    hit = next(t for t in targets if any(paths.inside(real[t], _real(s)) for s in reached))
    subject = {"tool": tool, "writes": sorted(set(real.values())),
               "input": hashlib.sha256(json.dumps(tool_input, sort_keys=True, default=str).encode("utf-8")).hexdigest()}
    if approvals.consume(SETTINGS_KIND, subject, session):
        return None
    said, does = _settings_said(reached)
    code = approvals.request(SETTINGS_KIND, subject, f"{tool} writes {real[hit]}, {said.split(' (')[0]}")
    return (f"{tool} would write {hit}, {said}. A change there {does}, so it waits for the principal: show them the exact "
            f"change (the file and what the call writes) and ask them to type {approvals.how(code)}; then make the identical "
            "call again. Reading it needs no code.")


def _claude_parts(real: str) -> list:
    """A path's parts below the Claude Code `projects` folder it lies in, a Claude home's (C2) or a desktop agent-mode
    session's (`<app>/local-agent-mode-sessions/<account>/<org>/local_<session>/.claude/projects`), read from its words
    alone; [] where it lies in none. No folder is listed on the hook's path."""
    key = ("claude", *map(os.environ.get, ("HOME", "CLAUDE_CONFIG_DIR", "SYNTHESIS_CLAUDE_DESKTOP_DIR")), *_homes())  # what places them
    if key not in ROOTS_MEMO:  # the folders, read once for those (a line of nested scripts asked 13,188 times)
        ROOTS_MEMO[key] = [str(paths.desktop_dir() / "local-agent-mode-sessions")] + [os.path.join(h, "projects") for h in _homes()]
    base, *roots = (_real(p) for p in ROOTS_MEMO[key])
    for root in (r for r in roots if paths.inside(real, r)):
        return os.path.relpath(paths.spelled(real), paths.spelled(root)).split(os.sep)
    parts = os.path.relpath(paths.spelled(real), paths.spelled(base)).split(os.sep) if paths.inside(real, base) else []
    return parts[5:] if len(parts) > 5 and parts[2].startswith("local_") and parts[3:5] == [".claude", "projects"] else []


# The board grants nothing, but a session file edited by hand can drop another session's claims (5.1.18); the
# transcript archive is evidence of what was asked and done, so nothing but its exporter may change it (5.2.0).
BOARD_WAY = ("Claims and messages go through `synthesis claim`, `synthesis release` and `synthesis msg`, "
             "which keep the board consistent for every session.")
SESSIONS_WAY = "Only `synthesis sessions export` writes it, so it stays a faithful copy of what each harness recorded."


def _cli_owned(real: str) -> str:
    """Where a write lands when it is in a folder only the synthesis CLI writes, with the way to change it, or when it
    names a file by its inode (H6); else ''."""
    if paths.inside(real, BY_INODE):
        return f"a file named by its inode ({BY_INODE}/<device>/<inode>), which this guard cannot place: name it by its path."
    for root, what, way in ((paths.board(), "the synthesis board", BOARD_WAY),
                            (paths.sessions(), "the session transcript archive", SESSIONS_WAY)):
        if paths.inside(real, os.path.realpath(root)):
            return f"inside {what}. {way}"
    return ""


def _own(real: str, folder: bool = False) -> bool:
    """A file beside a project's session transcripts that is the agent's own: a Markdown file in the project's memory
    folder (with `folder`, that folder or one inside it, which `mkdir` makes), or a script in a session's
    `workflows/scripts` folder. Claude Code keeps both there and has the agent write them; neither holds a
    transcript or an approval. The file tools, the shell and an inline program may write, move and remove one (ten
    days of transcripts held ten such shell writes; thirty held six such programs, all refused). A path is judged
    where it really leads, so a link there opens nothing, and a command that makes a link there is refused."""
    parts = _claude_parts(real)  # the CLI's projects folder, or a desktop agent-mode session's (the review of 5.18.0)
    return (parts[1:2] == ["memory"] and (folder or (len(parts) >= 3 and parts[-1].endswith(".md")))) or (
        not folder and len(parts) == 5 and parts[2:4] == ["workflows", "scripts"] and parts[-1].endswith(".js"))


def _material(real: str) -> bool:
    """A tool result Claude Code saved beside a session's transcript (a fetched PDF, a screenshot, a long output):
    material the agent is sent there to work on, so any program may be given it. Changing it in place stays
    refused (30 days of transcripts: three of six new refusals were a converter reading one)."""
    return _claude_parts(real)[2:3] == ["tool-results"]


def _file_targets(tool: str, tool_input: dict, cwd: str = "") -> list[str]:
    if tool.startswith("mcp__"):  # an MCP server's tool, by its path arguments (H7)
        return _mcp_targets(tool, tool_input, cwd)
    # a patch arrives under `input` or `patch`, and from Codex's own hook under `command` (its apply_patch.rs)
    text = str(tool_input.get("input") or tool_input.get("patch") or tool_input.get("command") or "") if tool == "apply_patch" else ""
    return [a or b for a, b in PATCH_PATHS.findall(text)] or [str(tool_input.get(k)) for k in (
        "file_path", "path", "notebook_path") if tool_input.get(k)]


def _shell_writes(command: str, cwd: str, unread: list | None = None) -> list[str]:
    """The files a shell line writes or removes: redirects, what its utilities change (`_landing`), `apply_patch`;
    in every reading of the line (`_resolved`). A reading that cannot be made is passed over, and kept in `unread`
    for a caller that counts them. `~` is put in before a target is joined to its folder, as the shell does (22.20: a
    claimed file written as `~/…` was joined to the folder the command ran in, and its claim never looked at)."""
    targets, at = [], lambda where, t: os.path.join(where, os.path.expanduser(t))
    for text in _resolved(command):
        writes = []
        try:
            found = _commands(text, cwd, writes=writes)
        except (Unreadable, StopIteration, IndexError):
            if unread is not None:
                unread.append(text)
            continue
        targets += [at(w, t) for t, w in writes]
        for words, where in found:
            targets += [at(where, w) for w in _landing(words)]
            if os.path.basename(words[0]) == "apply_patch":
                targets += [at(where, a or b) for a, b in PATCH_PATHS.findall(text)]
    return [m for t in targets for m in _globbed(t, True)]  # a target written as a pattern: what it names, through any link


def check_claimed(targets: list[str], cwd: str, session: dict | None) -> str | None:
    """A write into a path another live session has claimed is refused when it is written, not first at commit
    (2026-10-20: a claimed file was emptied, and claims were checked only at commit). The session the harness names owns
    with every seat recorded as working in it, a Codex thread its agent spawned (R5, R11)."""
    from synthesis import board
    me = paths.session_id(session)
    for target in targets:
        real = os.path.realpath(os.path.join(cwd, os.path.expanduser(os.path.expandvars(target))))
        held = board.holders(real, exclude=me)
        if held:
            return (f"Refused: {real} is claimed by session {held[0].session} (project {held[0].project or '-'}: "
                    f"{held[0].goal or 'no goal'}). Ask it on the board (`synthesis msg`) or wait for its release.")
    return None


def check_file_write(tool: str, tool_input: dict, cwd: str, config: dict, session: dict | None = None) -> str | None:
    """An agent's own file tools (Write, Edit, apply_patch) may not write where approvals and send windows live
    (2026-10-14: those tools never reached the guard, so a window could be written by hand), nor, without the
    principal's code, a file that is also one in such a folder (a hard link: review round 2 of 5.23.1, R2-4)."""
    targets = _file_targets(tool, tool_input, cwd)
    roots = [os.path.realpath(r) for r in _protected_roots(config)]
    real = {t: os.path.realpath(os.path.join(cwd, os.path.expanduser(t))) for t in targets}
    hits = [t for t in targets if any(paths.inside(real[t], r) for r in roots) and not _own(real[t])]
    if hits and _cli_owned(real[hits[0]]):
        return f"Refused: {tool} would write {hits[0]}, {_cli_owned(real[hits[0]])}"
    if hits:
        return (f"Refused: {tool} would write {hits[0]}, inside the synthesis state folder, a harness's session "
                "transcripts or the approved commit lines. Approvals and send windows come only from the principal; "
                "show them what needs approving.")
    for t, shared in ((t, _shared(real[t], roots)) for t in targets):
        subject = {"tool": tool, "file": real[t], "same_as": shared}
        if shared and not approvals.consume("shared-file", subject, session):
            code = approvals.request("shared-file", subject, f"a {tool} to a file that is also {shared}")
            return (f"This {tool} writes {t}, which is also {shared} in a protected folder (a hard link), so it would change that "
                    f"file. If the change is meant, show the principal this exact call and ask them to type {approvals.how(code)}; "
                    "then make the identical call again.")
    return None


def _python_source(words: list, fed: str) -> tuple[str, list]:
    """(the Python a command runs, the words it is handed from its own name on): its -c program, or what it reads on
    its own stdin; ("", []) for a script file. Read together with every other heredoc of the line, two programs were
    judged as one (2026-11-11)."""
    kind, i, text = _program(words)
    return ("", []) if kind == "file" else (text, ["-c"] + words[i:]) if kind == "inline" else (fed, words[i:] or [""])


OS_WRITES = _Pattern(r"remove|unlink|rmdir|removedirs|renames?|replace|makedirs|mkdir|symlink|link|truncate|chmod|chown|utime|open"
                       r"|write|system|popen|exec\w*|(?:posix_)?spawn\w*")
OPENERS = ("builtins", "io", "codecs", "gzip", "bz2", "lzma", "tarfile", "zipfile")  # their open (or ZipFile) takes the file, then the mode
COPIES = ("copy", "copy2", "copyfile", "copytree", "copymode", "copystat", "copyfileobj")  # shutil's: only the second place changes
PATH_WRITES = ("write_text", "write_bytes", "touch", "mkdir", "rmdir", "unlink", "chmod", "lchmod", "truncate")
LINKS = ("symlink_to", "hardlink_to", "link_to", "symlink", "link")  # pathlib's and os's: a link made at a path that is the agent's own is still a link
MUTATORS = ("append", "extend", "insert", "add", "update", "setdefault", "appendleft", "extendleft", "put", "put_nowait", "add_argument", "set_defaults")
CONTENT = ("open", "read", "readline", "readlines", "read_text", "read_bytes")  # hand back what a file holds, not where it is
ARG_READERS = {"argparse", "optparse", "getopt", "fileinput", "click", "typer", "fire", "docopt"}  # take the arguments unseen
WALKS = ("walk", "fwalk", "glob", "iglob", "rglob")  # hand back what lies under a folder, or what a pattern names
LIBRARY_WRITES = ("basicConfig", "FileHandler", "RotatingFileHandler", "TimedRotatingFileHandler", "WatchedFileHandler", "urlretrieve",
                  "NamedTemporaryFile", "TemporaryFile", "SpooledTemporaryFile", "TemporaryDirectory", "mkstemp", "mkdtemp")
# A writer by its name, in any library, and where it takes its path: first (`df.to_csv`, `arr.tofile`, `savefig`,
# a thing's own `save`, numpy's), second (`dump`, and `save` in the libraries that take the thing first), either
# when the reader cannot tell (`to_<anything else>`, `write_<anything else>`, another module's `save(a, b)`); and,
# as a module's own function only, a deletion or a move (`send2trash`), since a list has a `remove` of its own.
# PATH_KEYS: the keywords such writers take a path under.
BY_NAME = _Pattern(r"(to_(?:csv|json|excel|parquet|pickle|feather|hdf|stata|html|latex|xml|markdown|orc|string|file|netcdf|zarr|disk)|tofile|writeto|savefig|imsave|imwrite"
                     r"|mimsave|mimwrite|dump_stats|write_(?:csv|json|parquet|excel|ipc|ndjson|avro|image|html|videofile|audiofile|gif|png|pdf|svg))"
                     r"|(to_[a-z_]+|write_\w+)|(save\w*)|(dump)|((?:remove|delete|unlink|trash|send2trash|rmtree|move|rename|extract|unpack|truncate)\w*)")
OBJECT_FIRST = {"torch", "joblib", "pickle", "dill", "cloudpickle", "nibabel", "torchvision", "tensorflow", "keras", "pandas", "pyarrow", "networkx"}  # save(what, where)
PATH_FIRST = {"numpy", "cv2", "imageio", "scipy", "skimage", "matplotlib", "tifffile", "PIL"}  # save(where, what)
OPENED = _Pattern(r"\w*(?:File|Store|Writer)|Dataset|open_\w+|memmap|get_writer")  # a library's own way to open a file: h5py.File(path, "w"), ExcelWriter(path)
STRINGS = ("join", "joinpath", "Path", "PurePath", "PosixPath", "str", "fspath", "expanduser", "expandvars", "abspath", "realpath", "normpath", "resolve", "absolute",
           "with_suffix", "with_name", "with_stem", "format", "replace", "dirname", "basename", "getcwd", "cwd", "home", "mkdtemp", "mktemp", "gettempdir", "strip",
           "rstrip", "lstrip", "lower", "upper", "removesuffix", "removeprefix", "relative_to", "relpath", "getenv")  # hand back a string or a path
FOREIGN = ("open", "Path", "str", "StringIO", "BytesIO", "ZipFile", "TarFile", "NamedTemporaryFile", "TemporaryFile", "Popen", "popen", "connect", "cursor",
           "getLogger", "ArgumentParser", "writer", "reader", "DictWriter", "DictReader", "fdopen", "urlopen", "GzipFile", "TextIOWrapper", "compile")  # make no object of the program's own
PATH_KEYS = ("path", "filepath", "file_path", "filename", "file", "fname", "fp", "f", "where", "dest", "dst", "target", "output", "out", "out_file",
             "outfile", "path_or_buf", "buf", "excel_writer", "uri", "save_path", "output_path")
STARTS = ("system", "popen", "create_subprocess_exec", "create_subprocess_shell", "spawn")  # os's, asyncio's and pty's ways to start a command
PLACED = ("args", "shell", "cwd", "env", "input", "executable", "stdin", "stdout", "stderr")  # what a started command is given that the reader places or judges
BUILT_CALLS = ("vars", "globals", "locals", "__builtins__", "__getattribute__", "partial", "partialmethod", "methodcaller",
               "attrgetter", "ctypes", "cffi", "CDLL", "cdll", "__call__")  # a call the reader cannot follow to the function it reaches


def _python_writes(source: str, names: list, roots: list | tuple = (), where: str = "", argv: list | tuple = (),
                   env: dict | None = None, config: dict | None = None, until: float | None = None) -> tuple:
    """(whether a Python program writes into a protected path, whether it writes at all; the first is the refusal's own
    text when it is a command the program starts that is refused); (None, None) when it cannot
    be told (no source, a syntax error), and (None, True) for a program that runs code it builds (exec, eval,
    importlib): it cannot be read and is taken to write. Only a write's target counts, never the content it writes, so
    a project record that cites a transcript path is not a write into transcripts (2026-10-14). The program is read
    by its syntax, since a pattern over its text stops at the first closing parenthesis (2026-11-11). A target the
    program spells out is judged where it leads, so what is the agent's own there is its own for a program too. Any
    other target is judged by what it is built from: a protected path in a string or an argument, or a name one
    reached through an assignment, a loop, a `with`, a default, a call to the program's own function, a list or an
    attribute. What the program reads from a file is content, and names no path (30 days: six programs that read
    a transcript and numbered their output files by its lines were refused).
    `argv` is what the shell hands the program, from its own name on, and `env` the variables it runs with;
    `where` is the folder it runs in, and inside a protected folder, or after a chdir into one, every write must
    be led by a plain folder elsewhere. Past `until`, a moment of time.monotonic(), it raises TimeoutError."""
    import ast
    import copy
    import warnings
    try:
        with warnings.catch_warnings():  # what Python thinks of the program's escapes is not the hook's to print
            warnings.simplefilter("ignore")
            tree = ast.parse(source) if source.strip() else None
    except (SyntaxError, ValueError, RecursionError):
        tree = None
    if tree is None:
        return None, None

    def nodes_of(body):  # the nodes of some statements, down to each function written in them: its defaults and decorators are read where it is written
        todo = list(body)
        while todo:
            n = todo.pop()
            yield n
            todo += (getattr(n, "decorator_list", []) + n.args.defaults + [d for d in n.args.kw_defaults if d is not None]
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) else ast.iter_child_nodes(n))

    def scope(body: list, outer: dict, func=None) -> None:
        """Each function's own names get a name no other function shares (`path@…`), so two functions that both
        call what they are handed `path` are read apart; a name it only reads is the enclosing function's or the
        program's, as Python reads it."""
        own = list(nodes_of(body))
        params = [a for a in func.args.posonlyargs + func.args.args + func.args.kwonlyargs + [func.args.vararg, func.args.kwarg] if a] if func else []
        mine = ({a.arg for a in params} | {n.id for n in own if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}) - {"self", "cls"} - {
            x for n in own if isinstance(n, (ast.Global, ast.Nonlocal)) for x in n.names} if func else set()
        names = {**outer, **{x: x for n in own if isinstance(n, ast.Global) for x in n.names}, **{name: f"{name}@{id(func)}" for name in mine}}
        for n in params + own:
            if isinstance(n, ast.arg):
                n.arg = names.get(n.arg, n.arg)
            elif isinstance(n, ast.Name):
                n.id = names.get(n.id, n.id)
        for f in [n for n in own if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))]:
            scope(f.body if isinstance(f.body, list) else [f.body], names, f)
    whole_tree, count = list(ast.walk(tree)), {}
    for n in whole_tree:
        name = n.id if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load) else getattr(n, "arg", None) if isinstance(n, ast.arg) else None
        count[name] = count.get(name, 0) + 1
    only_read = {id(x.value) for c in whole_tree if isinstance(c, ast.Call) for x in c.keywords + c.args if getattr(x, "arg", 0) is None or isinstance(x, ast.Starred)} | {
        id(n.value) for n in whole_tree if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load)}
    spelt_once = {s.targets[0].id: s.value for s in whole_tree if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)
             and count.get(s.targets[0].id) == 1 and (all(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in s.value.keys) if isinstance(s.value, ast.Dict)
                                                      else isinstance(s.value, (ast.List, ast.Tuple)) and not any(isinstance(e, ast.Starred) for e in s.value.elts))}
    spelt_once = {name: v for name, v in spelt_once.items() if all(id(n) in only_read for n in whole_tree if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load))}

    def one(name, key):  # one entry of a table or a row the program spells out once and only reads
        return ast.Subscript(value=ast.Name(id=name, ctx=ast.Load()), slice=ast.Constant(value=key), ctx=ast.Load())
    for c in [c for c in whole_tree if isinstance(c, ast.Call)]:  # f(**table) and f(*row) of such a one: as if each entry were written out
        c.keywords = [x for k in c.keywords for x in ([ast.keyword(arg=key.value, value=one(k.value.id, key.value)) for key in spelt_once[k.value.id].keys]
                                                     if k.arg is None and isinstance(spelt_once.get(getattr(k.value, "id", None)), ast.Dict) else [k])]
        c.args = [x for a in c.args for x in ([one(a.value.id, i) for i in range(len(spelt_once[a.value.id].elts))]
                                             if isinstance(a, ast.Starred) and isinstance(spelt_once.get(getattr(a.value, "id", None)), (ast.List, ast.Tuple)) else [a])]
    scope(tree.body, {})
    nodes = list(ast.walk(tree))

    def said(node):  # the text of a string, None for anything else
        value = node.value if isinstance(node, ast.Constant) else None
        return value.decode("utf-8", "replace") if isinstance(value, bytes) else value if isinstance(value, str) else None

    def imported(node):  # the module a call imports by a name it spells out: __import__("os"), import_module("os")
        call = isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in ("__import__", "import_module")
        return said(node.args[0]) if call and node.args else None
    modules, direct, stars, local, pairs, loops, tainted, bound, files, ranges, sent_to = {}, {}, [], {}, [], [], set(), {}, {}, {}, {}
    for n in nodes:  # what each name is: a module, a name taken from one, the program's own function, an assignment
        if isinstance(n, ast.Import):
            modules.update({(a.asname or a.name).split(".")[0]: a.name if a.asname else a.name.split(".")[0] for a in n.names})
        elif isinstance(n, ast.ImportFrom):
            stars += [n.module or ""] * any(a.name == "*" for a in n.names)
            direct.update({a.asname or a.name: (n.module or "", a.name) for a in n.names})
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            local.setdefault(n.name, []).append(n.args)
        elif isinstance(n, ast.ClassDef):  # a call of the class reaches its methods
            local.setdefault(n.name, []).extend(f.args for f in ast.walk(n) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)))
        elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and n.value is not None:
            for target in n.targets if isinstance(n, ast.Assign) else [n.target]:
                apart = (isinstance(target, (ast.Tuple, ast.List)) and isinstance(n.value, (ast.Tuple, ast.List))
                         and len(target.elts) == len(n.value.elts) and not any(isinstance(e, ast.Starred) for e in target.elts + n.value.elts))
                pairs += zip(target.elts, n.value.elts) if apart else [(target, n.value)]  # a, b = x, y is two assignments
                if isinstance(target, ast.Name) and isinstance(n.value, ast.Lambda):
                    local.setdefault(target.id, []).append(n.value.args)
        elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)):
            loops.append(n)
    spelt = {id(n.func) for n in nodes if imported(n)}
    if any((isinstance(n, ast.Name) and n.id in ("exec", "eval", "compile")) or getattr(n, "id", getattr(n, "attr", "")) in ("run_path", "run_module")
           or (getattr(n, "id", getattr(n, "attr", "")) in ("__import__", "import_module") and id(n) not in spelt) for n in nodes):
        return None, True  # it runs code it builds, or imports a module it names at run time
    if any(getattr(n, "id", getattr(n, "attr", "")) in BUILT_CALLS or (isinstance(n, ast.Call) and getattr(n.func, "id", "") in (
            "getattr", "setattr", "delattr") and len(n.args) > 1 and (said(n.args[1]) is None or getattr(n.args[0], "id", "") in modules))
           or (getattr(n, "attr", "") in ("__dict__", "modules") and getattr(n.value, "id", "") in modules) for n in nodes):  # an object's own is read
        return None, True  # a call it reaches by a name it builds, through a module's own table, handed on, or into C (5.22.1)
    called = {id(n.func) for n in nodes if isinstance(n, ast.Call)} | {id(n.value) for n in nodes if isinstance(n, ast.Assign) and all(
        isinstance(t, ast.Name) for t in n.targets)}  # called where it is named, or kept under a plain name the reader follows

    def writer(owner, name) -> bool:  # a writing callable of os, shutil or subprocess
        return bool(owner == "os" and OS_WRITES.fullmatch(name)) or (owner == "shutil" and name in COPIES + ("move", "rmtree", "make_archive", "unpack_archive",
                    "chown")) or (owner == "subprocess" and name in ("run", "call", "check_call", "check_output", "Popen", "getoutput", "getstatusoutput"))
    if any(id(n) not in called and writer(*((modules.get(getattr(n.value, "id", "")), n.attr) if isinstance(n, ast.Attribute) else direct.get(n.id, ("", ""))))
           for n in nodes if isinstance(n, (ast.Attribute, ast.Name)) and isinstance(n.ctx, ast.Load)):
        return None, True  # a writer handed on, not called where it is named: map, a thread's target, atexit, a lambda (finding 16)
    for target, value in pairs:  # a function kept under another name is still that function
        if isinstance(target, ast.Name) and isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name) and value.value.id in modules:
            direct[target.id] = (modules[value.value.id], value.attr)
        elif isinstance(target, ast.Name) and isinstance(value, ast.Name) and (value.id in direct or value.id == "open"):
            direct[target.id] = direct.get(value.id, ("builtins", "open"))
        elif isinstance(target, ast.Name) and imported(value):
            modules[target.id] = imported(value)
    stored = [n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)] + [n.arg for n in nodes if isinstance(n, ast.arg)]
    total = {name: len(list(same)) for name, same in itertools.groupby(sorted(stored))}
    once = {name for name, count in total.items() if count == 1}  # names given a value exactly once
    calls = [n for n in nodes if isinstance(n, ast.Call)]
    given_once = {t.id: v for t, v in pairs if isinstance(t, ast.Name) and t.id in once}  # what a name given one value once was given
    # The words after the program are its arguments, and `sys.argv[2]` is the second of them. Taken another way (a
    # slice, a loop, an argument parser), or after a word the shell fills in, they cannot be placed, and then any
    # write is refused while one of them names a protected path (30 days: four programs that read their first
    # argument and wrote their second were refused).
    index = {id(n.value): n for n in nodes if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and type(n.slice.value) is int}
    uses = [n for n in nodes if getattr(n, "attr", getattr(n, "id", "")) in ("argv", "orig_argv")]
    placed = (all(id(n) in index and isinstance(n, ast.Attribute) and n.attr == "argv" and isinstance(n.value, ast.Name)
                  and modules.get(n.value.id) == "sys" for n in uses)
              and not ARG_READERS & {m.split(".")[0] for m in [*modules.values(), *(m for m, _ in direct.values())]}
              and not any(re.search(r"[*?\[{$`]", w) for w in argv[1:]))
    given = {id(index[id(n)]): argv[index[id(n)].slice.value] for n in uses if placed and 0 <= index[id(n)].slice.value < len(argv)}
    loose = not placed and any(m in w for w in argv[1:] for m in names)

    # The environment is placed the same way: a variable the program reads by name (os.environ["X"], .get("X"),
    # os.getenv("X")) has the value the command gives it, when that value is plain. Read any other way, a variable
    # that carries a protected path makes any write a refusal (30 days: a program that read the time from one
    # variable was refused for a transcript's path in another).
    env, keyed, env_given = env or {}, set(), {}

    def home(path: str) -> str:  # `~` as the program's own HOME gives it, else the command's, else the hook's
        mine = ([spelled(v) for k, v in mapped.get("environ", ()) if k == "HOME"] or [env.get("HOME", "")])[-1]
        return mine + path[1:] if mine and not re.search(r"[$`]", mine) and (path == "~" or path[:2] == "~/") else os.path.expanduser(path)
    for n in nodes:
        holder = n.value if isinstance(n, ast.Subscript) else n.func.value if isinstance(n, ast.Call) and getattr(n.func, "attr", "") in ("get", "setdefault", "pop") else None
        key = said(n.slice) if isinstance(n, ast.Subscript) else said(n.args[0]) if isinstance(n, ast.Call) and n.args else None
        if key is not None and (getattr(holder, "attr", getattr(holder, "id", "")) == "environ" or (
                holder is None and isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) == "getenv")):
            keyed.add(id(holder if holder is not None else n.func))
            if key in env and not re.search(r"[$`]", env[key]):
                env_given[id(n)] = env[key]  # what the command gave it; the program may give it another value before it reads it
    keyed |= {id(x) for n in nodes if isinstance(n, ast.Call) for x in n.args[:getattr(n.func, "id", "") == "dict"] + [k.value for k in n.keywords if k.arg == "env"] + [
        getattr(n.func, "value", None)] * (getattr(n.func, "attr", "") == "copy")} | {id(v) for n in nodes if isinstance(n, ast.Dict) for k, v in zip(n.keys, n.values) if k is None}
    keyed |= {id(n.func.value) for n in nodes if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "update"} | {id(v) for t, v in pairs if isinstance(t, ast.Name) and getattr(v, "attr", getattr(v, "id", "")) == "environ"} | {
        id(c) for n in nodes if isinstance(n, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in n.ops) for c in n.comparators}  # given a value, kept under a name, asked for a name: each read as the table it is
    wild = any(getattr(n, "attr", getattr(n, "id", "")) in ("environ", "environb", "getenv", "putenv") and id(n) not in keyed for n in nodes)  # copied whole for a child, it is read through the copy
    inherited = [r for r in roots if r not in _harness_own()]  # a harness's own variables name these (22.26)
    loose = loose or (wild and (any(m in v for v in env.values() for m in names) or any(
        v[:1] == "/" and paths.inside(v, r) for v in env.values() for r in inherited)))

    def source(node):  # what an open call opens: its first argument, or the path whose own open() it is; None for any other node
        if not (isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "open"):
            return None
        whole = isinstance(node.func, ast.Name) or (isinstance(node.func.value, ast.Name) and node.func.value.id in modules)
        return (node.args[:1] or [None])[0] if whole else node.func.value

    def opened(node) -> bool:  # a file opened from a protected path: what it holds is content, but its .name is that path
        return isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "open" and any(
            map(named, [*node.args, *(k.value for k in node.keywords), *([node.func.value] if isinstance(node.func, ast.Attribute) else [])]))

    store = paths.line_allowances()
    folders_held = [r for r in roots if not store or r != _real(str(store))]  # the approved lines are one file: nothing holds a folder of them

    def over(n) -> bool:  # a walk or a pattern that may find what lies in a protected folder, from a folder that holds it
        label = getattr(n.func, "attr", getattr(n.func, "id", ""))
        method = isinstance(n.func, ast.Attribute) and not (isinstance(n.func.value, ast.Name) and n.func.value.id in modules)
        top = spelled(n.func.value) if method else spelled((n.args[:1] or [n])[0])
        top = os.path.join(top, said(n.args[0]) or "\0") if method and label == "glob" and n.args else top
        top = os.path.join(*[spelled(k.value) for k in n.keywords if k.arg == "root_dir"], top)  # glob's root_dir leads its pattern
        top = home(top[top.rfind("\1") + 1:]).replace("\0", "*")
        return any(_reaches(_real(os.path.join(spot, top)), r, label in ("walk", "fwalk", "rglob"), method)
                   for spot in ([""] if os.path.isabs(top) else places) if "\0" not in spot for r in folders_held)

    def rooted(n) -> bool:  # what names no folder: a path taken relative to one that holds it, one part of a path, a path flattened, a digest
        label = getattr(getattr(n, "func", None), "attr", getattr(getattr(n, "func", None), "id", ""))

        def slashed(call) -> bool:  # its first argument is the slash
            return isinstance(call, ast.Call) and bool(call.args) and (said(call.args[0]) == "/" or getattr(call.args[0], "attr", "") == "sep")
        if isinstance(n, ast.Subscript):  # one part of a path, counted from its end: p.parts[-1], path.split("/")[-2]
            parts = getattr(n.value, "attr", "") == "parts" or (getattr(getattr(n.value, "func", None), "attr", "") in ("split", "rsplit") and slashed(n.value))
            return parts and isinstance(n.slice, ast.UnaryOp) and isinstance(n.slice.op, ast.USub) and isinstance(getattr(n.slice.operand, "value", None), int)
        if label in ("hexdigest", "len", "hash") or (label == "replace" and slashed(n) and len(n.args) == 2 and "/" not in (said(n.args[1]) or "/")):
            return True
        given = n.args + [k.value for k in n.keywords if k.arg == "start"] if isinstance(n, ast.Call) else []
        if label not in ("relative_to", "relpath") or len(given) != 1 + (label == "relpath") or len(given) - len(n.args) != len(n.keywords):
            return False
        if label == "relative_to":
            return True  # it raises unless the path lies under that folder
        path, start = (home(spelled(a)) for a in given)
        if re.search("[\0\1]", start) or not os.path.isabs(start) or "\1" in path:
            return False
        if "\0" not in path:  # spelled out: it must not climb
            return os.path.isabs(path) and ".." not in os.path.relpath(path, start).split(os.sep)
        return any(paths.inside(_real(start), r) or paths.inside(r, _real(start)) for r in roots)

    def named(node, apart=()) -> bool:  # built from a protected path: in a string, in an argument, or through a name or an attribute
        todo, met = [node], set()
        while todo:
            n = todo.pop()
            if isinstance(n, ast.Name) and n.id in apart:
                continue  # what a walk found from where the program stands: after a folder elsewhere it only goes further in
            held_ = members(n) if is_member(n) else [(None, ())]
            if all(v is not None for v, _ in held_):  # a member of something the program makes: built from what that member holds, not from all the thing holds
                if any(isinstance(v, str) and any(m in v for m in names) for v, _ in held_):
                    return True
                todo += [v for v, _ in held_ if isinstance(v, ast.AST)] if id(n) not in met else []  # once: a member may hold what is built from itself
                met.add(id(n))
                continue
            if isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) in WALKS and over(n):
                return True  # what it finds under a folder that holds a protected one may lie in that one
            if isinstance(n, ast.Attribute) and n.attr == "name" and (opened(n.value) or "name of " + getattr(n.value, "id", "") in tainted):
                return True
            field = (isinstance(n, ast.Attribute) and not (isinstance(n.value, ast.Name) and n.value.id in modules) and (
                "." + n.attr in tainted or (n.attr in tainted and n.attr in classed))) or (".environ" in tainted and (
                getattr(n, "attr", "") == "environ" or getattr(getattr(n, "func", None), "attr", getattr(getattr(n, "func", None), "id", "")) == "getenv"))
            if field or (isinstance(n, ast.Name) and n.id in tainted) or any(m in (said(n) or given.get(id(n)) or env_given.get(id(n), "")) for m in names):
                return True
            own_ = asked(n)[1] if isinstance(n, ast.Call) and (key_of(n) or "")[:3] == "()@" else None
            if own_ is not None and id(own_) in bodies:  # the program's own function: built from what it hands back, not from what it is handed or all its object holds
                if bodies[id(own_)].name in tainted:
                    return True
                continue
            if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
                todo += [n.key, n.value] if isinstance(n, ast.DictComp) else [n.elt]  # what a comprehension makes: built from what it makes each one of
                continue
            leaf = (isinstance(n, ast.Attribute) and n.attr in ("name", "stem", "suffix")) or (
                isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) == "basename") or rooted(n)
            if not leaf and not (isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) in CONTENT):
                todo += ast.iter_child_nodes(n)  # what a file holds is not where it is, and the last part of a path names no folder
        return False

    def spelled(node) -> str:  # the path a node spells out, "\0" standing for each part that cannot be read
        label = getattr(getattr(node, "func", None), "attr", getattr(getattr(node, "func", None), "id", ""))
        if id(node) in given or said(node) is not None:
            return given.get(id(node), said(node))
        if id(node) in picked:
            return picked[id(node)]  # one side of `a if c else b` or `a or b`, what this call of the program's own function hands back, one value a member holds
        if is_member(node):
            found = read_as(node)
            return found[0] if len(found) == 1 else "\0"
        key = key_of(node)
        if key is not None and (key in picked or len(ranges.get(key, ())) == 1):
            return picked[key] if key in picked else ranges[key][0]  # the one value it holds, or the one this reading takes
        if isinstance(node, ast.Name):
            return bound.get(node.id, "\0")
        if isinstance(node, ast.Attribute) and node.attr == "path" and getattr(node.value, "id", None) in finds:
            return spelled(node.value)  # what os.scandir found: its path
        if label == "home" and isinstance(node, ast.Call) and not node.args:
            return "~"  # Path.home()
        if isinstance(node, ast.Attribute) and node.attr == "name" and getattr(node.value, "id", "") in files:
            return files[node.value.id]  # the name of a file it opened is the path it opened
        if (isinstance(node, ast.Attribute) and node.attr == "parent") or (label == "dirname" and len(node.args) == 1 and not node.keywords):
            whole = spelled(node.value if isinstance(node, ast.Attribute) else node.args[0])  # the folder of a path it spells
            return whole if "\0" in whole else os.path.dirname(whole) or whole[:whole.rfind("\1") + 1] + "."
        if isinstance(node, ast.Attribute) and node.attr == "executable" and modules.get(getattr(node.value, "id", "")) == "sys":
            return "python3"  # sys.executable: the interpreter the program itself runs under
        if isinstance(node, ast.JoinedStr):
            return "".join(spelled(v.value if isinstance(v, ast.FormattedValue) else v) for v in node.values)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div)):
            return spelled(node.left) + "/" * isinstance(node.op, ast.Div) + spelled(node.right)
        shape = node.left if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) else node.func.value if label == "format" and isinstance(node.func, ast.Attribute) else None
        shape = None if shape is None else said(shape) if said(shape) is not None else spelled(shape)  # the template itself, or the one a name holds
        if isinstance(node, ast.BinOp) and shape is not None and not re.search("[\0\1\2]", shape):  # "%s/line-%d.txt" % (folder, i): each filled in its turn
            filled = iter(node.right.elts if isinstance(node.right, ast.Tuple) else [node.right])
            return re.sub(r"%(?:\(\w*\))?[-#0 +]*\d*(?:\.\d+)?[a-zA-Z%]", lambda m: "%" if m[0] == "%%" else (
                lambda a: spelled(a) if a is not None and m[0] == "%s" else "\0")(next(filled, None)), shape)
        if label == "format" and shape is not None and not re.search("[\0\1\2]", shape):  # "{}/line-{:03d}.txt".format(folder, i)
            filled, worded = iter(node.args), {k.arg: k.value for k in node.keywords}

            def fill(m):
                name = re.split(r"[!:.\[]", m[1], maxsplit=1)[0]
                a = next(filled, None) if not name else node.args[int(name)] if name.isdigit() and int(name) < len(node.args) else worded.get(name)
                return spelled(a) if a is not None and not isinstance(a, ast.Starred) else "\0"
            return re.sub(r"\{([^{}]*)\}", fill, shape.replace("{{", "\3").replace("}}", "\4")).replace("\3", "{").replace("\4", "}")
        if label == "join" and isinstance(node.func, ast.Attribute) and len(node.args) == 1 and isinstance(node.args[0], (ast.List, ast.Tuple)) and (
                said(node.func.value) is not None or getattr(node.func.value, "attr", "") == "sep"):  # "/".join([folder, name])
            return (said(node.func.value) if said(node.func.value) is not None else "/").join(spelled(e) for e in node.args[0].elts)
        if label in ("mkdtemp", "TemporaryDirectory", "gettempdir") and len(node.args) < 3 and "dir" not in [k.arg for k in node.keywords]:
            return os.path.join("/tmp", "tmp.made")  # a fresh folder of its own, or the folder they are made in: somewhere else
        if isinstance(node, ast.Call) and not node.keywords:
            parts = [spelled(a) for a in node.args]
            if label in ("join", "joinpath", "Path", "PurePath", "PosixPath") and parts:
                return os.path.join(*([spelled(node.func.value)] if label == "joinpath" else []), *parts)
            if label in ("str", "fspath", "expanduser", "abspath", "realpath", "normpath", "resolve", "absolute", "encode") and len(parts) <= 1:
                whole = parts[0] if parts else spelled(node.func.value) if isinstance(node.func, ast.Attribute) else "\0"
                if label == "expanduser" and whole[:1] == "~" and id(node) in homes:
                    whole = spelled(homes[id(node)]) + whole[1:]  # the home it has where it asks
                made = label in ("abspath", "realpath", "resolve", "absolute") and whole[:1] not in ("/", "~", "\0", "\1")
                return f"\1{id(node)}\1" * made + whole  # a relative path made whole is whole from where the program stood at this call
            if label in ("getcwd", "cwd") and not parts:
                return f"\1{id(node)}\1."
            if label in ("relative_to", "relpath") and rooted(node):  # spelled out at both ends, it is that relative path
                ends = [home(x) for x in ([spelled(node.func.value)] if label == "relative_to" else parts[:1]) + parts[-1:]]
                if all(os.path.isabs(x) and not re.search("[\0\1]", x) for x in ends):
                    return os.path.relpath(*ends)
            if label in ("with_suffix", "with_name", "with_stem") and isinstance(node.func, ast.Attribute) and len(parts) == 1:
                folder, name = os.path.split(spelled(node.func.value))
                stem, suffix = os.path.splitext(name)
                return os.path.join(folder, parts[0] if label == "with_name" else stem + parts[0] if label == "with_suffix" else parts[0] + suffix)
        return "\0"

    def taint(found) -> bool:
        new = set(found) - tainted
        tainted.update(new)
        return bool(new)

    def held(target) -> set:  # what a binding gives a value to: a name, an attribute (as ".attr"), the holder of a key
        return ({target.id} if isinstance(target, ast.Name)
                else {"." + target.attr} | (held(target.value) if target.attr == "__dict__" else set()) if isinstance(target, ast.Attribute)
                else held(target.value) if isinstance(target, (ast.Subscript, ast.Starred))
                else {x for e in getattr(target, "elts", getattr(target, "args", [])) for x in held(e)})  # obj.__dict__["k"] and vars(obj)["k"] give to obj
    classes = {c.name: c for c in nodes if isinstance(c, ast.ClassDef)}
    classed = {x for c in classes.values() for b in c.body for t in getattr(b, "targets", [getattr(b, "target", None)])
               if t is not None for x in held(t)} | {b.name for c in classes.values() for b in c.body if isinstance(
                   b, (ast.FunctionDef, ast.AsyncFunctionDef))}  # a name given in a class body is read as an attribute, a property too

    def lineage(name, seen: tuple = ()) -> list:  # a class of the program's own, then each it inherits from, nearest first
        return [name] + [x for b in classes[name].bases for x in lineage(getattr(b, "id", ""), seen + (name,))] if name in classes and name not in seen else []
    inits = {name: next((f.args for k in lineage(name) for f in classes[k].body if isinstance(f, ast.FunctionDef) and f.name == "__init__"), None)
             for name in classes}  # the __init__ that builds each: its own, or the one it inherits
    defs = [f for f in nodes if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))]
    bodies, inside = {id(f.args): f for f in defs}, {id(n): f for f in defs for n in nodes_of(f.body)}  # each function by its arguments; the function each node is written in
    of_class = {id(f): c.name for c in classes.values() for f in c.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
    kin = {name: {name} for name in classes}  # the classes one inherits from or is inherited by: an object of one may be handled as any
    for name in classes:
        group = set().union(*(kin[k] for k in lineage(name)))
        kin.update(dict.fromkeys(group, group))
    grown = {id(n.value): n.op for n in nodes if isinstance(n, ast.AugAssign)}  # `out += x` gives out + x
    withs = [(w.optional_vars, w.context_expr) for w in nodes if isinstance(w, ast.withitem) and w.optional_vars is not None]
    once_value = {**given_once, **{t.id: v for t, v in withs if isinstance(t, ast.Name) and t.id in once}}
    methods = {id(b.args) for c in classes.values() for b in c.body if isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef))}
    mutated = {getattr(kept, "id", "") for kept in [n.func.value for n in calls if getattr(n.func, "attr", "") in MUTATORS] + [
        getattr(t, "value", None) for t, _ in pairs]}  # a list that gains a row later is not the list as written
    rows = {t.id: v.elts for t, v in pairs if isinstance(t, ast.Name) and t.id in once - mutated and isinstance(v, (ast.List, ast.Tuple))}
    def asked(c) -> tuple:  # (the name, the arguments) of the program's own function a call reaches: f(...), obj.method(...), a class of its own
        method = isinstance(c.func, ast.Attribute) and not (isinstance(c.func.value, ast.Name) and c.func.value.id in modules)
        name = c.func.id if isinstance(c.func, ast.Name) else c.func.attr if method else None
        home, on = of_class.get(id(inside.get(id(c)))), once_value.get(getattr(getattr(c.func, "value", None), "id", ""), getattr(c.func, "value", None))
        if home and (name == "cls" or (name == "__init__" and getattr(getattr(on, "func", None), "id", "") == "super")):
            name = home if name == "cls" else (lineage(home)[1:] or [None])[0]  # cls(...) builds the class it is written in; super().__init__(...) runs its base's
        elif method and (isinstance(on, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.List, ast.Tuple, ast.Dict, ast.Set)) or (
                isinstance(on, ast.Attribute) and getattr(on.value, "id", "") in modules) or getattr(getattr(on, "func", None), "attr", getattr(
                    getattr(on, "func", None), "id", "")) in FOREIGN):
            return None, None  # called on a file it opened, a string, a list, sys.stdout: no object of the program's own
        own = inits[name] if name in classes else local[name][0] if name and len(local.get(name, ())) == 1 else None
        if method and own is None and name not in classes and len(local.get(name, ())) > 1:  # two classes with a method of that name: the one of what it is called on
            k = home if getattr(on, "id", "") == "self" else getattr(getattr(on, "func", None), "id", "")
            own = next((f.args for x in lineage(k or "") for f in classes[x].body if getattr(f, "name", "") == name), None)
        return (name, own) if own is None or name in classes or method == (id(own) in methods) else (None, None)  # f.write(...) is no call of the program's own write()
    plainly = [n for n in calls if asked(n)[1] is not None
               and not any(isinstance(a, ast.Starred) for a in n.args) and None not in [k.arg for k in n.keywords]]
    mapcalls = [c for c in calls if getattr(c.func, "id", "") == "map" and len(c.args) == 2 and not c.keywords and isinstance(c.args[0], ast.Name)
                and c.args[0].id not in classes and len(local.get(c.args[0].id, ())) == 1]  # map(f, values): each is handed to f's first name
    called = {id(c.func) for c in calls} | {id(c.args[0]) for c in mapcalls}  # a function also handed on, kept under another name or called another way has other callers
    based_on = {id(b) for c in classes.values() for b in c.bases}  # a class named as another's base is not handed on
    loose_names = {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and id(n) not in called | based_on} | {
        asked(c)[0] for c in calls if asked(c)[0] and c not in plainly} | {n.attr for n in nodes if isinstance(n, ast.Attribute) and id(n) not in called} | {
        c.func.attr for c in calls if isinstance(c.func, ast.Attribute) and len(local.get(c.func.attr, ())) > 1 and asked(c)[1] is None}
    loose_owns = {id(inits[n]) if n in classes else id(local[n][0]) for n in loose_names if (n in classes and inits[n]) or len(local.get(n, ())) == 1}
    fixed = {id(f.args) for f in nodes if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name not in total and not any(
        isinstance(t, ast.Attribute) and t.attr == f.name for t, _ in pairs) and all(
        getattr(d, "id", getattr(d, "attr", "")) in ("staticmethod", "classmethod", "lru_cache", "cache", "cached_property", "property") for d in f.decorator_list)} | {
        id(v.args) for t, v in pairs if isinstance(t, ast.Name) and isinstance(v, ast.Lambda) and total.get(t.id) == 1}  # still itself: not wrapped, not given another value
    callers = {}  # each function of the program's own whose every caller is seen: (its arguments, those calls, whether it is a class's __init__)
    for name, own, call in [(*asked(c), c) for c in plainly] + [(c.args[0].id, local[c.args[0].id][0], None) for c in mapcalls]:
        if name not in loose_names and id(own) in fixed and id(own) not in loose_owns:  # a base's __init__ is reached under each class's name
            callers.setdefault(id(own), (own, [], name in classes))[1].extend([call] if call is not None else [])

    def hands(own, calls_of, init: bool = False, kept={}) -> dict:  # what each caller hands each of a function's own names; a default stands where a caller gives none
        if (id(own), len(calls_of), id(calls_of[0]) if calls_of else 0) in kept:
            return kept[id(own), len(calls_of), id(calls_of[0]) if calls_of else 0]  # asked again for each settling
        takers = [a.arg for a in own.posonlyargs + own.args]
        takers = takers[takers[:1] in (["self"], ["cls"]) and (init or all(isinstance(c.func, ast.Attribute) for c in calls_of)):]  # a method's own first
        given_by = dict(zip(takers[len(takers) - len(own.defaults):], own.defaults))
        given_by.update({a.arg: d for a, d in zip(own.kwonlyargs, own.kw_defaults) if d is not None})
        return kept.setdefault((id(own), len(calls_of), id(calls_of[0]) if calls_of else 0), {
            taker: [c.args[at] if at < min(len(c.args), len(takers)) else next((k.value for k in c.keywords if k.arg == taker.split("@")[0]), given_by.get(taker))
                    for c in calls_of] for at, taker in enumerate(takers + [a.arg for a in own.kwonlyargs])})
    # What a command the program starts is given besides its words: the variables the program has put in
    # os.environ or in the mapping it hands over as `env`, however it keeps that mapping (the seventh review: a
    # mapping kept under a name, a copy of the environment, `os.environ.update`), and a script written down a pipe.
    whole, mapped = object(), {}  # mapped: what each mapping is given after it is made, by its name ("environ" for os.environ)

    aliases = {t.id for t, v in pairs if isinstance(t, ast.Name) and getattr(v, "attr", "") == "environ"}  # e = os.environ

    def holder(node):
        name = getattr(node, "attr", getattr(node, "id", None))
        return "environ" if name == "environ" or (isinstance(node, ast.Name) and name in aliases) else getattr(node, "id", None)
    for target, value in pairs:
        if isinstance(target, ast.Subscript) and holder(target.value):
            mapped.setdefault(holder(target.value), []).append((said(target.slice), value))
    for n in calls:
        label = getattr(n.func, "attr", getattr(n.func, "id", ""))
        if label == "putenv" and len(n.args) == 2:
            mapped.setdefault("environ", []).append((said(n.args[0]), n.args[1]))
        elif label in ("update", "setdefault") and isinstance(n.func, ast.Attribute) and holder(n.func.value):
            mapped.setdefault(holder(n.func.value), []).extend(
                [(said(n.args[0]), n.args[1])] if label == "setdefault" and len(n.args) == 2
                else [(whole, a) for a in n.args] + [(k.arg, k.value) for k in n.keywords])

    def handed(node, seen: tuple = ()) -> list:  # the variables a mapping holds, as (name, value); a name of None for what cannot be read
        label = getattr(getattr(node, "func", None), "attr", getattr(getattr(node, "func", None), "id", ""))
        if isinstance(node, ast.Dict):
            return [x for k, v in zip(node.keys, node.values) for x in (handed(v, seen) if k is None else [(said(k), v)])]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return handed(node.left, seen) + handed(node.right, seen)
        if isinstance(node, ast.Call) and label in ("dict", "copy"):
            return [x for a in node.args + ([node.func.value] if label == "copy" else []) for x in handed(a, seen)] + [(k.arg, k.value) for k in node.keywords]
        name = holder(node)
        found = [x for k, v in mapped.get(name, ()) for x in (handed(v, seen + (name,)) if k is whole else [(k, v)])] + [
            x for v in [v for t, v in pairs if not isinstance(t, ast.Subscript) and holder(t) == name and holder(v) != name] + sent_to.get(name, [])
            for x in handed(v, seen + (name,))] if name and name not in seen else []  # what it was given, or what its one caller hands it
        return found if found or name == "environ" else [(None, node)]

    # A name may be given more than one value: a second assignment, one of two, a value in each of two functions,
    # what each of two callers hands it, what a loop visits. A target is read once for each value its names may hold,
    # and lands in a protected folder if any reading does. `stores` holds, under each name, the values the program
    # gives it (None for one that cannot be read, a string for one already spelled); a field of the program's own
    # object stands under ".field" and an entry of its own table under "[table]key". "\2" is no value at all: None
    # (this project's probe after the tenth review: thirty everyday programs were refused from inside a transcript
    # folder because a name was read only when it was given one value, once).
    picked, stores, sites, turns, finds, deep, reading, looped = {}, {}, {}, {}, set(), [], set(), []

    def given_to(key, values, site: int = 0) -> None:
        stores.setdefault(key, []).extend(values)
        sites[key] = sites.get(key, 0) + site
    rets = {id(f.args): [None] if any(isinstance(r, (ast.Yield, ast.YieldFrom)) for r in nodes_of(f.body)) else [
        r.value for r in nodes_of(f.body) if isinstance(r, ast.Return) and r.value is not None] for f in defs if id(f.args) in fixed}
    rets.update({id(v.args): [v.body] for _, v in pairs if isinstance(v, ast.Lambda) and id(v.args) in fixed})  # what each function of its own hands back

    def gives(n, kept={}) -> list:  # (name, values) for each name an assignment gives a value: plainly, side by side, or unpacked from a pair it can read
        found = kept.setdefault(id(n), [])  # read once: a value it makes up for a name is the same value wherever it is asked for
        for target in (n.targets if isinstance(n, ast.Assign) else [n.target]) if not found else []:
            value, wide = ast.BinOp(left=target, op=n.op, right=n.value) if isinstance(n, ast.AugAssign) else n.value, getattr(target, "elts", None)
            if wide is None:
                found += [(target, [value])] * isinstance(target, ast.Name)
                continue
            label, kw = getattr(getattr(value, "func", None), "attr", getattr(getattr(value, "func", None), "id", "")), {k.arg: k.value for k in getattr(value, "keywords", [])}
            back = rets.get(id(asked(value)[1]), []) if isinstance(value, ast.Call) and asked(value)[0] not in classes else []
            sides = ([[e] for e in value.elts] if isinstance(value, (ast.Tuple, ast.List)) else [[e] for e in rows[value.id]] if getattr(value, "id", None) in rows
                     else [[ast.Constant(value="\2")], [ast.BinOp(left=kw["dir"], op=ast.Add(), right=ast.Constant(value="/\0")) if "dir" in kw else ast.Constant(value="/tmp/tmp.made")]]
                     if label == "mkstemp" else [[r.elts[at] for r in back] for at in range(len(wide))]
                     if back and all(isinstance(r, ast.Tuple) and len(r.elts) == len(wide) for r in back)
                     else [[ast.Subscript(value=value, slice=ast.Constant(value=at), ctx=ast.Load())] for at in range(len(wide))]
                     if isinstance(value, (ast.Call, ast.Name, ast.Subscript, ast.Attribute)) else [])  # a pair, a row, mkstemp's, its own function's, else each by its place
            if len(sides) == len(wide) and not any(isinstance(e, ast.Starred) for e in wide + [x for side in sides for x in side if x is not None]):
                found += [(t, side) for t, side in zip(wide, sides) if isinstance(t, ast.Name)]
        return found
    for n in nodes:
        for t, values in gives(n) if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and n.value is not None else []:
            given_to(t.id, values, 1)
    for target, value in pairs + withs:
        if isinstance(target, ast.Name) and any(target is t for t, _ in withs):
            given_to(target.id, [value], 1)
    # Where a name is read, the value it holds is the one its own body last gave it by a plain assignment, with
    # whatever a branch, a loop or another function may have given it since; before any, what the function was
    # handed (a name read for a transcript and then given the file to write was held to the transcript). A member
    # (`job.out`, `cfg["out"]`, `os.environ["OUT"]`) is read the same way along the path it is reached by.
    reach, plain_stores, reach_m, tags, live, this, selfish, walked, kn, primed = {}, set(), {}, {}, {}, {}, {}, {}, {}, []
    pair_of, ENV = {id(t): v for t, v in pairs}, ast.Name(id="environ", ctx=ast.Load())  # what each target is given; the environment, as a table of its own
    homes = {id(n): ast.Call(func=ast.Attribute(value=ast.Name(id="Path", ctx=ast.Load()), attr="home", ctx=ast.Load()), args=[], keywords=[])
             for n in calls if getattr(n.func, "attr", getattr(n.func, "id", "")) == "expanduser"}  # the home each expanduser() asks for, where it asks
    kept_kw = {id(n.func.value): inside[id(n)] for n in calls if getattr(n.func, "attr", "") == "update" and getattr(n.func.value, "attr", "") == "__dict__"
               and getattr(n.func.value.value, "id", "") == "self" and len(n.args) == 1 and not n.keywords and id(n) in inside and inside[id(n)].name == "__init__"
               and getattr(inside[id(n)].args.kwarg, "arg", None) == getattr(n.args[0], "id", "")}  # `self.__dict__.update(kw)` in an __init__: its keywords are its fields
    loose_fields = any(getattr(n, "attr", getattr(n, "id", getattr(n, "name", ""))) in ("__dict__", "vars", "__setattr__", "__getattr__", "__getattribute__")
                       and id(n) not in kept_kw for n in nodes)  # fields given some other way: none of them is read
    hidden = any(getattr(n, "id", "") in ("globals", "locals") for n in nodes)
    tainted.update(total if hidden and any(m in (said(n) or "") for n in nodes for m in names) else ())  # any name may be given what the program names
    shapes = {t.id: (said(v.args[1]) or "").replace(",", " ").split() or [said(e) or "" for e in getattr(v.args[1], "elts", [])] for t, v in pairs
              if isinstance(t, ast.Name) and isinstance(v, ast.Call) and getattr(v.func, "attr", getattr(v.func, "id", "")) == "namedtuple" and len(v.args) > 1}
    fields_of = {**{c.name: [b.target.id for k in reversed(lineage(c.name)) for b in classes[k].body if isinstance(b, ast.AnnAssign) and isinstance(b.target, ast.Name)]
                    for c in classes.values() if inits[c.name] is None}, **shapes}  # a class with fields and no __init__ of its own, a named tuple
    parsed = {}  # an argument parser's defaults, under the name it gives each argument; a word of the command line may replace one
    for n in calls:
        label, kw = getattr(n.func, "attr", getattr(n.func, "id", "")), {k.arg: k.value for k in n.keywords}
        if label in ("SimpleNamespace", "Namespace", "set_defaults", "replace", "_replace"):
            loose_fields = loose_fields or None in kw
            for k, v in kw.items() if label == "set_defaults" else []:
                parsed.setdefault(str(k), []).append(v)
        elif label == "add_argument":
            flags = [said(a) or "" for a in n.args]
            dest = said(kw["dest"]) if "dest" in kw else next((f for f in flags if f.startswith("--")), "".join(flags[:1]))
            parsed.setdefault(str(dest).lstrip("-").replace("-", "_"), []).extend([kw.get("default")] + [None] * (len(argv) > 1))
        elif label == "setattr" and len(n.args) == 3:
            loose_fields = loose_fields or said(n.args[1]) is None
            given_to(str(said(n.args[1])), [n.args[2]])  # on the program's own module it is a name

    def key_at(n):  # the key a read or a store spells: a string, a place, or what the name it is kept under was last plainly given; None for any other
        n = reach[id(n)] if isinstance(n, ast.Name) and isinstance(reach.get(id(n)), ast.Constant) else n
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub) and type(getattr(n.operand, "value", None)) is int:
            return -n.operand.value
        return n.value if isinstance(n, ast.Constant) and type(n.value) in (str, int) else None

    def sel_of(n):  # (what it is a member of, which member, a default) for x.a, x["k"], x[0], x.get("k", d), getattr(x, "a", d), os.getenv("K", d), Path.home()
        label = getattr(getattr(n, "func", None), "attr", getattr(getattr(n, "func", None), "id", ""))
        if isinstance(n, ast.Attribute):
            lone = isinstance(n.value, ast.Name) and n.value.id in modules
            return None if lone or loose_fields or id(n) in called or holder(n) == "environ" else (n.value, ("a", n.attr), None)
        if isinstance(n, ast.Subscript):
            return None if isinstance(n.slice, ast.Slice) else (n.value, ("k", key_at(n.slice)), None)
        if not isinstance(n, ast.Call) or n.keywords or any(isinstance(a, ast.Starred) for a in n.args) or asked(n)[1] is not None:
            return None
        if label == "home" and not n.args:
            return ENV, ("k", "HOME"), ast.Constant(value="~")
        if label == "getenv" and 1 <= len(n.args) <= 2:
            return ENV, ("k", key_at(n.args[0])), (n.args[1:] or [None])[0]
        if label == "getattr" and isinstance(n.func, ast.Name) and 2 <= len(n.args) <= 3 and not loose_fields:
            return n.args[0], ("a", key_at(n.args[1])), (n.args[2:] or [None])[0]
        if label in ("get", "setdefault", "pop") and isinstance(n.func, ast.Attribute) and (label == "pop") <= len(n.args) + (label == "pop") <= 2 + (label == "pop") and len(
                n.args) <= 2 and not (isinstance(n.func.value, ast.Name) and n.func.value.id in modules):
            return n.func.value, ("k", key_at(n.args[0]) if n.args else None), (n.args[1:] or [None])[0]
        return None

    def path_of(n):  # a member as (the name it is reached from, the way from it, that name's node): ("cfg", "k'paths'k'out'", cfg); None when it has no such spelling
        m = sel_of(n)
        if not m or m[1][1] is None:
            return None
        lead = ("environ", "", None) if holder(m[0]) == "environ" else (m[0].id, "", m[0]) if isinstance(m[0], ast.Name) else path_of(m[0])
        return (lead[0], f"{lead[1]}{m[1][0]}{m[1][1]!r}", lead[2]) if lead else None

    def flat(body) -> list:  # a program's statements with its `if __name__ == "__main__":` block in line: it runs once, in order
        return [x for s in body for x in (flat(s.body) if isinstance(s, ast.If) and not s.orelse and getattr(getattr(s.test, "left", None), "id", "") == "__name__" else [s])]

    def order(body, mine, top: bool = False) -> None:
        last, lasts = {}, {}
        for at, stmt in enumerate(body):
            seen = list(nodes_of([stmt]))
            reach.update((id(n), last.get(n.id)) for n in seen if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and mine(n.id))
            for n in [m for n in seen for m in (n, homes.get(id(n))) if m is not None]:  # a member read: what its own path was last plainly given here
                p = path_of(n) if isinstance(n, ast.Call) or isinstance(getattr(n, "ctx", None), ast.Load) else None
                if p and mine(p[0]):
                    reach_m[id(n)] = (p[:2], id(body), lasts.get(p[:2], (None, -1)), top)
            plain = isinstance(stmt, (ast.Assign, ast.AnnAssign)) and stmt.value is not None
            for t, values in gives(stmt) if plain else []:
                last[t.id] = values[0] if len(values) == 1 and isinstance(values[0], ast.AST) and mine(t.id) else None
                plain_stores.update([id(last[t.id])] * (last[t.id] is not None))
                for p in [p for p in lasts if p[0] == t.id]:
                    del lasts[p]  # a name given a new thing: what the old one's members were given is not this one's
            for t in [n for n in seen if isinstance(n, (ast.Attribute, ast.Subscript)) and isinstance(n.ctx, ast.Store) and id(n) in pair_of] if plain else []:
                p = path_of(t)
                if p and mine(p[0]) and id(pair_of[id(t)]) not in grown:
                    for q in [q for q in lasts if q[0] == p[0] and q[1].startswith(p[1])]:
                        del lasts[q]  # and what lay under a member is gone with it
                    lasts[p[:2]], tags[id(pair_of[id(t)])] = (pair_of[id(t)], at), (p[:2], id(body), at)
    order(flat(tree.body), lambda name: "@" not in name, True)
    for f in defs:
        order(f.body, lambda name, mark=f"@{id(f)}": name.endswith(mark))
    for n in nodes:  # a store whose values are read elsewhere, or that gives none: a function's own name, a loop's, a name only annotated
        for t in [n] if isinstance(n, ast.arg) else getattr(n.target, "elts", [n.target]) if isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)) else [
                n.target] if isinstance(n, ast.AnnAssign) and n.value is None else []:
            if isinstance(t, (ast.arg, ast.Name)):  # a loop over `x.y` or `x[0]` gives no name a value
                given_to(getattr(t, "arg", getattr(t, "id", "")), [], 1)

    def key_of(n):  # the name a value is read under: a name where it is read, or its own function's answer
        if isinstance(n, ast.Name):
            return n.id if id(n) not in reach else f"{n.id}~{id(reach[id(n)]) if reach[id(n)] is not None else ''}"
        name, own = asked(n) if isinstance(n, ast.Call) else (None, None)
        if own is not None and name not in classes and id(own) in rets and isinstance(n.func, ast.Attribute) == (id(own) in methods):
            return f"()@{id(own)}"  # what the program's own function hands back
        return None

    # A member is read by the thing that holds it. Each table, list or object the program makes is one thing, known by
    # the place that makes it, however many names it is kept under and whatever it is handed to; a thing holds what
    # it was made with (a table's entries, what an object's __init__ gives its fields from what that call hands it,
    # its class's constants and properties) and whatever any statement gives it afterwards. Along one path from one
    # name, in statements that run once and in order, the last plain gift replaces what came before it. A thing whose
    # maker cannot be read (`json.load(f)`) holds only what the program gives it, and what is given through a name
    # that cannot be followed may be in any of them (the eleventh review, and this project's probe after it: one set
    # of values stood for a field or a key whatever carried it, so two objects of a class, a table whose entry is
    # replaced, a key kept in a name and a class that inherits its __init__ were all read wrongly).
    given_m, loose_m, removed, born, slots, memo, copies = {}, {}, set(), {}, {}, {}, {}  # what each thing is given, by its maker's id, then kind and key; memo: readings kept between settlings

    def gifts(store, kind, key) -> list:  # what one such store holds for a member: its own key's, any key's, and all of them when the key cannot be read
        by = store.get(kind, {})
        return [x for values in by.values() for x in values] if key is None else by.get(key, []) + by.get(None, [])
    fields_given = {t.attr for t in nodes if isinstance(t, ast.Attribute) and isinstance(t.ctx, ast.Store)}
    LISTS = (ast.List, ast.Tuple, ast.Set, ast.ListComp, ast.SetComp, ast.GeneratorExp)
    tops = {id(v) for f in defs for s in f.body if isinstance(s, (ast.Assign, ast.AnnAssign)) and s.value is not None
            for v in [s.value] + list(getattr(s.value, "elts", []))}
    for t in [t for t in nodes if isinstance(t, ast.Attribute) and isinstance(t.ctx, ast.Store) and getattr(t.value, "id", "") == "self"]:
        f = inside.get(id(t))  # what an __init__ gives each field of the object it builds, and whether by a statement of its own body
        if f is not None and f.name in ("__init__", "__post_init__") and id(f) in of_class:
            v = None if id(pair_of.get(id(t))) in grown else pair_of.get(id(t))
            born.setdefault((id(f), t.attr), []).append((v, id(v) in tops))

    def builds(c) -> bool:  # a call that makes an object of a class of the program's own
        return isinstance(c, ast.Call) and asked(c)[0] in classes and getattr(c.func, "attr", "") != "__init__"

    def selves(f, seen: tuple = ()) -> list:  # the objects `self` may be in a function: those it is called on, or every one the program makes of that class and its kin
        name, every = of_class.get(id(f)), []
        if name is None or id(f) in seen:
            return []
        if f.name not in ("__init__", "__post_init__") and id(f.args) in callers:
            every = [x for c in callers[id(f.args)][1] for x in resolve(c.func.value, seen + (id(f),))]
        return [x for x in every if x is not None] + [c for c in calls if builds(c) and asked(c)[0] in kin[name]] * (None in every or not every)

    def inlined(r, call, sent: dict):  # what a function hands back, written with what this call hands it, so each call's object is its own
        def written(n):
            if isinstance(n, ast.Name) and n.id in sent and isinstance(n.ctx, ast.Load):
                return sent[n.id]  # a name the function is handed and never gives another value
            if not isinstance(n, ast.AST):
                return n
            new = copy.copy(n)
            for field, value in ast.iter_fields(n):
                setattr(new, field, [written(v) for v in value] if isinstance(value, list) else written(value))
            inside.update({id(new): inside[id(n)]} if id(n) in inside else {})
            return new
        return r if r is None or not sent else copies.setdefault((id(r), id(call)), written(r))

    cuts = [0, 0]  # how often a reading was cut short (a thing reached through itself, too deep, too much), and the steps of the reading in hand

    def resolve(node, seen: tuple = ()) -> list:  # each thing an expression may be, as the node that makes it; None for one that cannot be told
        plain, cuts[1] = not any(this.values()), cuts[1] + 1 if seen else 0
        if plain and ("r", id(node)) in memo:
            return memo["r", id(node)]
        if node is None or len(seen) > 60 or cuts[1] > 4000:  # too deep or too much to follow: it cannot be told
            cuts[0] += node is not None
            return [None]
        before, found = cuts[0], list(dict.fromkeys(follow(node, seen)))
        memo.update({("r", id(node)): found} if plain and cuts[0] == before else {})  # kept when nothing under it was cut short
        return found

    def follow(node, seen: tuple) -> list:
        if holder(node) == "environ":
            return [ENV]
        if isinstance(node, ast.Name) and node.id in ("self", "cls") and id(node) in inside and id(inside[id(node)]) in of_class:
            f = inside[id(node)]
            now = [x for o in this.get(id(f.args)) or [None] for x in ([o] if o is not None else selves(f, seen))]
            return [classes[of_class[id(f)]]] if node.id == "cls" else now or [None]
        if isinstance(node, ast.Name):
            key = key_of(node)
            if node.id in classes and node.id not in total:
                return [classes[node.id]]
            cuts[0] += key in seen
            return [] if key in seen else [c for name, c in classes.items() if name == node.id] + [  # a class's name given a value besides: either
                x for v in live.get(key, [None]) + [None] * (total.get(node.id, 0) > sites.get(node.id, 0))
                for x in ([None] if v is None or isinstance(v, str) else resolve(v, seen + (key,)))]
        if isinstance(node, (ast.IfExp, ast.BoolOp, ast.NamedExpr)):
            return [x for v in ([node.body, node.orelse] if isinstance(node, ast.IfExp) else getattr(node, "values", [getattr(node, "value", None)]))
                    for x in resolve(v, seen)]
        label = getattr(getattr(node, "func", None), "attr", getattr(getattr(node, "func", None), "id", ""))
        name, own = asked(node) if isinstance(node, ast.Call) else (None, None)
        if own is not None and name not in classes and id(own) in rets:  # what the program's own function hands back
            was, this[id(own)] = this.get(id(own)), resolve(node.func.value, seen) if isinstance(node.func, ast.Attribute) else None
            sent = {t: a[0] for t, a in hands(own, [node], False).items() if a[0] is not None and total.get(t) == 1} if any(node is c for c in plainly) else {}
            found = [x for r in rets[id(own)] for x in resolve(inlined(r, node, sent), seen + (id(own),))] if id(own) not in seen else []
            this[id(own)], cuts[0] = was, cuts[0] + (id(own) in seen)
            return found
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return resolve(node.left, seen) + resolve(node.right, seen)  # a | b holds what either holds
        if isinstance(node, ast.Call) and label in ("copy", "deepcopy", "list", "tuple", "sorted", "reversed") and len(node.args) + isinstance(node.func, ast.Attribute) >= 1:
            return resolve(node.args[0] if node.args else node.func.value, seen)  # a copy holds what the thing it copies holds
        cuts[0] += id(node) in seen
        if id(node) not in seen and isinstance(getattr(node, "ctx", None) or ast.Load(), ast.Load) and sel_of(node):
            return [x for v, _ in members(node, seen + (id(node),)) for x in ([None] if v is None or isinstance(v, str) else resolve(v, seen + (id(node),)))]
        return [node]

    def built(c, a, seen: tuple = ()) -> list:  # what a field holds as an object is made: (the value, the calls it is read under)
        name, obj = (c.name, None) if isinstance(c, ast.ClassDef) else (asked(c)[0], [c])

        def by(f, under_) -> list:  # what one __init__ gives the field: the last its own statements give it, with each a branch of it may; else its base's, as it calls it
            got = born.get((id(f), a), []) if f is not None and id(f) not in [id(x[0]) for x in under_[:-1]] else []
            plain = [v for v, top in got if top]
            return [(v, under_) for v, top in got if not top] + [(v, under_) for v in plain[-1:]] or [
                x for s in calls if f is not None and inside.get(id(s)) is f and getattr(s.func, "attr", "") == "__init__" and asked(s)[0] in classes
                for x in by(bodies.get(id(asked(s)[1])), under_ + ((asked(s)[1], s, obj),))]
        init = bodies.get(id(inits.get(name)))
        post = next((f for k in lineage(name) for f in classes[k].body if getattr(f, "name", "") == "__post_init__"), None)
        found = (by(init, ((init.args, c, obj),)) if init is not None and obj else []) + (by(post, ((post.args, None, obj),)) if post is not None and obj else [])
        if not found and obj and a in fields_of.get(name, ()):  # a class with fields and no __init__ of its own: handed by place or by name
            found = handed_field(c, name, a)
        if not found and obj and init in kept_kw.values():  # a class that keeps its keywords as its fields
            found = [(None, ())] if None in [k.arg for k in c.keywords] else [(k.value, ()) for k in c.keywords if k.arg == a]
        for b in [b for k in lineage(name) for b in classes[k].body] if not found else []:  # else what the class body gives: a constant, a field's default, a property's answer
            mine_ = isinstance(b, (ast.Assign, ast.AnnAssign)) and b.value is not None and any(
                getattr(t, "id", None) == a for t in getattr(b, "targets", [getattr(b, "target", None)]))
            made = getattr(getattr(b, "value", None), "func", None)
            if mine_ and getattr(made, "attr", getattr(made, "id", "")) == "field":  # dataclasses.field(default=...)
                found += [(k.value.body if k.arg == "default_factory" else k.value, ()) for k in b.value.keywords if k.arg == "default" or (
                    k.arg == "default_factory" and isinstance(k.value, ast.Lambda))] or [(None, ())]
            elif mine_:
                found.append((b.value, ()))
            elif getattr(b, "name", None) == a and any(getattr(d, "id", getattr(d, "attr", "")) in ("property", "cached_property") for d in b.decorator_list):
                found += [(r, ((b.args, None, obj),)) for r in rets.get(id(b.args), [None])]
        return found

    def handed_field(c, name, a) -> list:  # a field handed by place or by name: a named tuple's, a class with fields and no __init__ of its own
        unread = any(isinstance(x, ast.Starred) for x in c.args) or None in [k.arg for k in c.keywords]
        at = fields_of[name].index(a)
        return [(None, ())] if unread else [(v, ()) for v in c.args[at:at + 1] + [k.value for k in c.keywords if k.arg == a]]

    def part(c, sel, n=None, seen: tuple = ()) -> list:  # (a value, the calls it is read under) for each thing one member of one thing may hold
        (kind, key), label = sel, getattr(getattr(c, "func", None), "attr", getattr(getattr(c, "func", None), "id", ""))
        kw = {k.arg: k.value for k in getattr(c, "keywords", [])}
        if c is None or id(c) in seen:
            return [(None, ())] * (c is None)  # a thing that holds itself (`cfg = {**cfg, ...}`) is read once
        seen += (id(c),)
        if c is ENV:
            made = [(env[key], ())] if key in env and not re.search(r"[$`]", env[key]) else [] if key is not None else [(None, ())] + [
                (v, ()) for v in env.values() if any(m in v for m in names) or (v[:1] == "/" and any(paths.inside(v, r) for r in inherited))]  # any of them: one may name a protected path
        elif isinstance(c, ast.Dict):
            made = [x for k, v in zip(c.keys, c.values) for x in (
                [y for o in resolve(v, seen) or [None] for y in part(o, sel, None, seen)] if k is None else [(v, ())] * (key is None or key_at(k) in (key, None)))]
        elif isinstance(c, (ast.List, ast.Tuple, ast.Set)):
            whole = not any(isinstance(e, ast.Starred) for e in c.elts)
            made = [(c.elts[key], ())] if whole and type(key) is int and -len(c.elts) <= key < len(c.elts) else [
                (e, ()) for e in c.elts] * (key is None or not whole) + [(None, ())] * (not whole)
        elif isinstance(c, (ast.DictComp, ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            made = [(getattr(c, "value", getattr(c, "elt", None)), ())]
        elif isinstance(c, ast.ClassDef) or builds(c):
            made = built(c, key, seen) if kind == "a" and key is not None else [(None, ())]
        elif label in shapes and kind == "a" and key in shapes[label]:
            made = handed_field(c, label, key)
        elif isinstance(c, ast.Call) and label in ("SimpleNamespace", "Namespace", "dict"):
            made = [(v, ()) for k, v in kw.items() if k is not None and (key is None or k == key)]
            for o in [o for a in c.args + [k.value for k in c.keywords if k.arg is None] for o in resolve(a, seen) or [None]]:
                rows_ = [v for v, _ in part(o, ("k", None), None, seen)] if isinstance(o, (ast.List, ast.Tuple)) else [None]  # the rows it was made with and given since
                pairs_ = all(isinstance(r, (ast.Tuple, ast.List)) and len(r.elts) == 2 for r in rows_)
                made += ([(r.elts[1], ()) for r in rows_ if key is None or key_at(r.elts[0]) in (key, None)] if pairs_  # dict([("k", v)]): each row's second, by its first
                         else [(None, ())] if isinstance(o, LISTS) else part(o, sel, None, seen))  # what another table holds; rows it cannot read may hold anything
        elif isinstance(c, ast.Call) and label in ("replace", "_replace"):
            made = [(kw[key], ())] if key in kw else [x for o in resolve(c.args[0] if c.args else c.func.value, seen) or [None] for x in part(o, sel, None, seen)]
        elif isinstance(c, ast.Call) and label == "parse_args":
            made = [(v, ()) for v in parsed.get(key, [None])]
        elif isinstance(c, ast.Call) and label == "defaultdict" and getattr((c.args[:1] or [None])[0], "id", "") in ("list", "set", "dict") and kind == "k":
            fresh = (lambda: ast.Dict(keys=[], values=[])) if c.args[0].id == "dict" else (lambda: ast.List(elts=[], ctx=ast.Load()))
            made = [(slots.setdefault((id(c), key), fresh()), ())] if key is not None else [(v, ()) for (owner, _), v in slots.items() if owner == id(c)]  # the list it makes for each key
        else:
            made = [(None, ())]  # what something else made: all it holds is what the program gives it
        shared = [given_m.get(id(classes[k]), {}) for k in lineage(asked(c)[0])] if builds(c) else []  # an object also holds what its class is given later
        given = [x for store in (given_m.get(id(c), {}), *shared, loose_m) for x in gifts(store, kind, key)]
        if n is not None and id(n) in reach_m:  # along its own path: the last plain gift before it stands for all before, and in a program's own statements none comes after
            way, body, (lastv, lastat), top = reach_m[id(n)]
            given = [(v, t) for v, t in given if not (t and t[:2] == (way, body) and (top or t[2] <= lastat))]
            made = [(lastv, ())] if lastv is not None else made
        found = made + [(v, ()) for v, _ in given]
        return found or [(None, ())] * (kind == "a" and not isinstance(c, ast.Call) or builds(c))

    def members(n, seen: tuple = ()) -> list:  # (a value, the calls it is read under) for each thing a member read may give; a value of None cannot be told, "\2" is none at all
        plain = not seen and not any(this.values())  # read with no call in hand: the same at every asking until the names are read again
        if plain and id(n) in memo:
            return memo[id(n)]
        base, sel, default = sel_of(n)
        things = resolve(base, seen) or [None]
        found = [x for c in things for x in part(c, sel, n if len(things) == 1 else None, seen)]
        spare = default is not None and bool(not found or loose_m or any(v is None for v, _ in found) or any(id(c) in removed for c in things))
        found = found + [(default, ())] * spare or [("\2", ())]
        memo.update({id(n): found} if plain else {})
        return found

    def under(calls_):  # each reading of the calls a value is read under: a function's own names as that call hands them, `self` as the object it is called on
        if not calls_:
            yield
            return
        own, c, obj = calls_[0]
        sent = {t: a[0] for t, a in hands(own, [c], asked(c)[0] in classes).items() if a[0] is not None} if c is not None else {}
        options = [list(dict.fromkeys((["\2"] if isinstance(a, ast.Constant) and a.value is None else spellings(a)) + [  # what it is handed, or what the function gives the name itself
            x for v in stores.get(t, []) for x in (["\0"] if v is None else [v] if isinstance(v, str) else spellings(v))])) for t, a in sent.items()]
        if any(d is own for d in deep) or len(deep) > 3 or math.prod(map(len, options)) > 8:
            sent, options = {}, []  # a function that calls itself, or too many readings: whatever any call may hand it
        deep.append(own)
        was, this[id(own)] = this.get(id(own)), obj or this.get(id(own))
        for combo in itertools.product(*options):
            picked.update(x for t, v in zip(sent, combo) for x in ((t, v), (t + "~", v)))
            yield from under(calls_[1:])
        for t in sent:
            picked.pop(t, None), picked.pop(t + "~", None)
        deep.pop()
        this[id(own)] = was

    def read_as(n) -> list:  # every spelling a member read may have; read again inside its own reading (`self.p = self.p + x`), it cannot be told
        if looped or id(n) in reading:  # the 30-day replay: 526 everyday programs the reader followed into themselves without end;
            looped.append(n)            # after one, no member is followed (each reading of it grew without bound), and \5 marks what it reaches
            return ["\0\5"]
        found = []
        reading.add(id(n))
        try:
            for v, calls_ in members(n):
                for _ in under(calls_) if isinstance(v, ast.AST) else [0]:
                    found += ["\0"] if v is None else [v] if isinstance(v, str) else ["\2"] if isinstance(v, ast.Constant) and v.value is None else spellings(v)
        finally:
            reading.discard(id(n))
        found = list(dict.fromkeys(found))
        return ["\0"] if len(found) > 12 else found

    def is_member(n) -> bool:  # a member read of something the program makes: read by what that thing holds
        if not primed or not isinstance(n, (ast.Attribute, ast.Subscript, ast.Call)) or not isinstance(getattr(n, "ctx", None) or ast.Load(), ast.Load):
            return False
        if id(n) not in kn:
            kn[id(n)] = sel_of(n) is not None and any(v is not None for v, _ in members(n))
        return kn[id(n)]

    def stringy(a, depth: int = 0) -> bool:  # reads as a path or a string the program builds, through each name it is kept under: no object, no open file
        label = getattr(getattr(a, "func", None), "attr", getattr(getattr(a, "func", None), "id", ""))
        if isinstance(a, (ast.JoinedStr, ast.BinOp)) or said(a) is not None or (isinstance(a, ast.Call) and label in STRINGS):
            return True
        if depth > 4 or not isinstance(a, (ast.Name, ast.Attribute, ast.Subscript, ast.Call)):
            return False
        own = asked(a)[1] if isinstance(a, ast.Call) else None
        values = rets.get(id(own), [None]) if own is not None else [v for v, _ in members(a)] if is_member(a) else live.get(key_of(a), [None]) if isinstance(a, ast.Name) else [None]
        return bool(values) and all(isinstance(v, str) or (v is not None and stringy(v, depth + 1)) for v in values)

    def elements(node, seen: tuple = ()):  # what a loop over it visits, as values or as the spelled folder a walk's finds lie under; None when it cannot be read
        if isinstance(node, ast.Name) and (node.id in rows or (node.id in once_value and node.id not in seen and node.id not in mutated
                                                              and isinstance(once_value[node.id], ast.Call))):
            return rows[node.id] if node.id in rows else elements(once_value[node.id], seen + (node.id,))
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return list(node.elts)
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            return elements(node.value, seen)  # some of them
        label, method = getattr(getattr(node, "func", None), "attr", getattr(getattr(node, "func", None), "id", "")), isinstance(
            getattr(node, "func", None), ast.Attribute) and not (isinstance(node.func.value, ast.Name) and node.func.value.id in modules)
        if isinstance(node, ast.Call) and label in ("sorted", "list", "reversed", "tuple", "set", "iter", "islice", "tqdm", "filter") and node.args:
            return elements(node.args[label == "filter" and len(node.args) > 1], seen)  # the same things, in another order or fewer
        if isinstance(node, ast.Call) and label == "values" and method:
            return [v for c in resolve(node.func.value) or [None] for v, _ in part(c, ("k", None))] if primed else None
        if isinstance(node, ast.Call) and label in ("glob", "iglob") and not method and node.args:  # what a pattern finds lies under the folder before its first wildcard
            top = os.path.join(*[spelled(k.value) for k in node.keywords if k.arg == "root_dir"], spelled(node.args[0]))
            cut = re.split(r"[*?\[]", top, maxsplit=1)
            lead = os.path.dirname(cut[0])
            return [top] if len(cut) == 1 else None if ".." in cut[1].split("/") else [lead + "/\0" if lead else "\0"]  # a pattern that climbs finds what lies elsewhere
        if isinstance(node, ast.Call) and method and label in ("glob", "rglob") and (
                not node.args or said(node.args[0]) is None or said(node.args[0])[:1] == "/" or ".." in said(node.args[0]).split("/")):
            return None
        if isinstance(node, ast.Call) and ((method and label in ("glob", "rglob", "iterdir")) or (not method and label in ("scandir", "walk", "fwalk"))):
            return [spelled(node.func.value if method else (node.args[:1] or [ast.Constant(value=".")])[0]) + "/\0"]
        things = resolve(node) if primed and not isinstance(node, ast.Call) else [None]  # a list the program makes, however it is reached: what it was made with and given since
        return [v for c in things for v, _ in part(c, ("k", None))] if things and all(isinstance(c, LISTS) for c in things) else None

    def columns(n) -> dict:  # what each name of a loop's target is given: values, or None for what cannot be read
        it, names_ = n.iter, getattr(n.target, "elts", None)
        label = getattr(getattr(it, "func", None), "attr", getattr(getattr(it, "func", None), "id", ""))
        if names_ is None:
            return {n.target.id: elements(it)} if isinstance(n.target, ast.Name) else {}
        each, wide = elements(it), len(names_)
        if label == "zip" and len(it.args) == wide:
            sides = [elements(a) for a in it.args]
        elif label in ("items", "enumerate") and wide == 2:
            sides = [None, elements(ast.Call(func=ast.Attribute(value=it.func.value, attr="values"), args=[], keywords=[])) if label == "items" and isinstance(
                it.func, ast.Attribute) else elements(it.args[0]) if label == "enumerate" and it.args else None]
        elif label in ("walk", "fwalk"):
            sides = [each] + [None] * (wide - 1)
        elif each and all(isinstance(r, (ast.Tuple, ast.List)) and len(r.elts) == wide and not any(isinstance(e, ast.Starred) for e in r.elts) for r in each):
            sides = [[r.elts[at] for r in each] for at in range(wide)]
        else:
            sides = [None] * wide
        return {t.id: side for t, side in zip(names_, sides) if isinstance(t, ast.Name)}

    def gather() -> dict:  # every value each name is given, as the program now reads
        live, handed_in, visited = {key: list(values) for key, values in stores.items()}, {}, {}
        finds.clear()
        for own in [f.args for f in nodes if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))]:  # what each function's own names are handed
            _, calls_of, init = callers.get(id(own), (own, None, False))
            got = hands(own, calls_of, init) if calls_of is not None else {}
            for a in own.posonlyargs + own.args + own.kwonlyargs + [x for x in (own.vararg, own.kwarg) if x]:
                via = [e for c in mapcalls if local[c.args[0].id][0] is own and a.arg == next(iter(got), None) for e in (elements(c.args[1]) or [None])]
                handed_in.setdefault(a.arg, []).extend([v for v in got[a.arg] if getattr(v, "id", None) != a.arg] + via if a.arg in got
                                                       else [] if a.arg in ("self", "cls") else [None])
        for n in loops:
            for name, values in columns(n).items():
                visited.setdefault(name, []).extend([None] if values is None else values)
                finds.update([name] * bool(values and all(isinstance(v, str) for v in values)))
        for name in [k for k in {*stores, *handed_in, *visited} if k[:1] not in (".", "[")]:
            plain = [v for v in stores.get(name, []) if isinstance(v, ast.AST) and id(v) in plain_stores]
            rest = [v for v in stores.get(name, []) if not any(v is x for x in plain)] + visited.get(name, [])
            live[name] = plain + handed_in.get(name, []) + rest  # read where the order is not known: any of them
            live[name + "~"] = handed_in.get(name, []) + rest  # read before its body's first plain assignment
            live.update((f"{name}~{id(v)}", [v] + rest) for v in plain)  # read after one of them
        live.update((f"()@{key}", back or [ast.Constant(value=None)]) for key, back in rets.items())
        return live

    def outer(node):  # a value's nodes down to each `a if c else b` and `a or b`, read by its sides, each call of the program's own function, read by what it hands back, and each member read
        yield node
        if id(node) in homes:
            yield homes[id(node)]
        if not (isinstance(node, ast.IfExp) or (isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or)) or (key_of(node) or "")[:3] == "()@" or is_member(node)):
            for child in ast.iter_child_nodes(node):
                yield from outer(child)

    def answers(c) -> list:  # what one call of the program's own function hands back, read with what this call hands it and the object it is called on
        own = asked(c)[1]
        if any(d is own for d in deep) or len(deep) > 2:
            return ranges.get(key_of(c)) or ["\0"]  # a function that calls itself, or too deep: whatever any call may hand back
        obj = resolve(c.func.value) if isinstance(c.func, ast.Attribute) else None
        found = [x for _ in under(((own, c, obj),)) for r in rets[id(own)] for x in (spellings(r) if r is not None else ["\0"])]
        return list(dict.fromkeys(found)) or ["\2"]

    def spellings(node) -> list:  # each path a node may spell, one for every value its names may hold; as `spelled` reads it when they are too many
        if until is not None and time.monotonic() > until:
            raise TimeoutError("past the time the guard may spend reading a program")
        if walked.get(id(node), (None,))[0] is not node:  # walked once: a value is read again at each settling
            seen = list(outer(node))
            walked[id(node)] = (node, [c for c in seen if isinstance(c, ast.IfExp) or (isinstance(c, ast.BoolOp) and isinstance(c.op, ast.Or))
                                       or (key_of(c) or "")[:3] == "()@" or is_member(c)], list(dict.fromkeys(k for k in map(key_of, seen) if k is not None and k[:3] != "()@")))
        sides = [c for c in walked[id(node)][1] if id(c) not in picked]
        free = [k for k in walked[id(node)][2] if k not in picked and len(ranges.get(k, ())) > 1]
        options = [ranges[k] for k in free] + [read_as(c) if is_member(c) else answers(c) if isinstance(c, ast.Call) else [
            x for alt in ([c.body, c.orelse] if isinstance(c, ast.IfExp) else c.values) for x in spellings(alt) if x != "\2"] or ["\2"] for c in sides]
        if not options or math.prod(map(len, options)) > 32:
            return [spelled(node)]
        found, keys = [], free + [id(c) for c in sides]
        for combo in itertools.product(*options):
            picked.update(zip(keys, combo))
            found.append(spelled(node))
        for key in keys:
            picked.pop(key, None)
        return list(dict.fromkeys(x for x in found if "\2" not in x or x == "\2"))

    def values_of(key, values) -> list:  # every spelling the values given under one name may have
        own_ = [v for v in values if isinstance(v, ast.AST) and (
            selfish[key, id(v)] if (key, id(v)) in selfish else selfish.setdefault((key, id(v)), key in map(key_of, ast.walk(v))))]  # built from the name's own: `out += x`
        base = [x for v in values if not any(v is o for o in own_) for x in (
            ["\0"] if v is None else [v] if isinstance(v, str) else ["\2"] if isinstance(v, ast.Constant) and v.value is None else spellings(v))]
        for _ in own_[:3]:  # from each value it may have had, once for each such statement
            more = []
            for had in dict.fromkeys(base):
                picked[key] = had
                more += [x for v in own_ for x in spellings(v)]
                del picked[key]
            base += more
        found = list(dict.fromkeys(base))
        return ["\0"] if len(found) > 12 else found

    places = [where]  # each folder the program may stand in at some time, whatever the order: filled in below

    def elsewhere(raw: str) -> bool:  # a plain folder elsewhere leads this spelling, whatever its end
        lead = os.path.dirname(home(raw).split("\0")[0]) if "\1" not in raw else ""
        return os.path.isabs(lead) and not any(paths.inside(_real(lead), r) or paths.inside(r, _real(lead)) for r in roots)

    def inward(raw: str) -> set:  # the names that hold what a walk found from where the program stands: under such a folder they only go further in
        return {k for k in finds if all(v[:1] not in ("/", "~", "\0", "\1") and ".." not in v.split("/") for v in ranges.get(k + "~", ["/"]))} if elsewhere(raw) else set()

    def settle() -> None:  # what each name is built from and spells, to a fixed point
        grew = True
        while grew:
            grew = False
            live.update(gather())
            memo.clear()
            for key, values in list(live.items()):  # each name is every value it is given: a second assignment, two callers, what a loop visits
                name = key.split("~")[0]
                found = values_of(key, values) + ["\0"] * (total.get(name, 0) > sites.get(name, 0))
                found = ["\0"] if hidden and name in total else found  # given through globals() or locals(): no name is read
                if found != ranges.get(key, []) and turns.get(key, 0) < 8:  # names built from each other in a ring are not read
                    turns[key] = turns.get(key, 0) + 1
                    ranges[key], grew = found if turns[key] < 8 else ["\0"], True
            for target, value in pairs + [(n.optional_vars, n.context_expr) for n in nodes if isinstance(n, ast.withitem) and n.optional_vars is not None]:
                same = opened(value) or "name of " + getattr(value, "id", "") in tainted  # the file itself, or another name for it
                grew |= isinstance(target, ast.Name) and same and taint(["name of " + target.id])
                was = files.get(getattr(value, "id", "")) if isinstance(value, ast.Name) else spelled(source(value)) if source(value) is not None else None
                if isinstance(target, ast.Name) and target.id in once and target.id not in files and was and was[:1] != "\0":
                    files[target.id], grew = was, True
            for target, value in pairs:
                grew |= named(value, inward(spelled(value))) and taint(held(target))
                if isinstance(target, ast.Name) and target.id in once and target.id not in bound and spelled(value)[:1] != "\0":
                    bound[target.id], grew = spelled(value), True  # a name given one value once spells what that value spells
            for own, calls_of, init in callers.values():  # a helper called in one place spells what that caller hands it
                for taker, sent in hands(own, calls_of, init).items():
                    sent_as = {spelled(a) if a is not None else "\0" for a in sent if getattr(a, "id", None) != taker}  # its call of itself hands the same on
                    sent_to[taker] = [a for a in sent if a is not None and getattr(a, "id", None) != taker] if taker in once else []
                    if taker in once and taker not in bound and len(sent_as) == 1 and min(sent_as)[:1] != "\0":
                        bound[taker], grew = min(sent_as), True
            for n in loops:  # over rows the program spells out, each name takes its own column; over anything else, all of it
                each = n.iter.elts if isinstance(n.iter, (ast.List, ast.Tuple)) else rows.get(getattr(n.iter, "id", ""))
                width = len(getattr(n.target, "elts", []))
                if each is not None and width and all(isinstance(r, (ast.Tuple, ast.List)) and len(r.elts) == width and not any(
                        isinstance(e, ast.Starred) for e in r.elts + n.target.elts) for r in each):
                    grew |= taint(x for r in each for t, v in zip(n.target.elts, r.elts) if named(v) for x in held(t))
                else:  # of what a walk hands back, the folder is a path; the names in it are not
                    walked = isinstance(n.target, ast.Tuple) and getattr(getattr(n.iter, "func", None), "attr", "") in ("walk", "fwalk")
                    counted = isinstance(n.target, ast.Tuple) and len(n.target.elts) == 2 and getattr(getattr(n.iter, "func", None), "id", "") == "enumerate"
                    cols = {name: vs for name, vs in columns(n).items() if vs and all(isinstance(v, ast.AST) for v in vs)}  # a name whose every visit can be read
                    grew |= taint(name for name, vs in cols.items() if any(map(named, vs)))
                    grew |= named(n.iter) and taint(held(n.target.elts[0] if walked else n.target.elts[1] if counted else n.target) - set(cols))  # a count is no path
            for n in nodes:
                if isinstance(n, ast.withitem) and n.optional_vars is not None:
                    grew |= named(n.context_expr) and taint(held(n.optional_vars))
                    if getattr(n.optional_vars, "id", None) in once - set(bound) and spelled(n.context_expr)[:1] != "\0":
                        bound[n.optional_vars.id], grew = spelled(n.context_expr), True  # `with TemporaryDirectory() as d`
                elif isinstance(n, ast.arguments):  # a default
                    takers, values = n.posonlyargs + n.args + n.kwonlyargs, [None] * (len(n.posonlyargs + n.args) - len(n.defaults)) + n.defaults + n.kw_defaults
                    grew |= taint(a.arg for a, v in zip(takers, values) if v is not None and named(v))
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):  # what the program's own function hands back
                    grew |= any(isinstance(r, (ast.Return, ast.Yield, ast.YieldFrom)) and r.value is not None and named(r.value)
                                for r in ast.walk(n)) and taint([n.name])
                elif isinstance(n, ast.Call) and any(named(a) for a in n.args + [k.value for k in n.keywords]):
                    label, root = getattr(n.func, "attr", getattr(n.func, "id", "")), getattr(n.func, "value", None)
                    while isinstance(root, (ast.Attribute, ast.Subscript)):
                        root = root.value
                    if label in MUTATORS and isinstance(root, ast.Name):  # kept in a list, a set, a dict, a parser's defaults, the environment
                        grew |= taint([root.id] if root.id not in modules else [".environ"] * (getattr(n.func.value, "attr", "") == "environ"))
                    if label in fields_of:  # a class with fields and no __init__ of its own keeps what it is handed in them
                        grew |= taint("." + f for f in fields_of[label])
                    if not local.get(label) and (not isinstance(n.func, (ast.Name, ast.Attribute)) or label in stores or label in fields_given
                                                 or any(isinstance(a, ast.Lambda) for a in n.args)):
                        grew |= taint(a.arg for a in nodes if isinstance(a, ast.arg))  # handed to a function kept under a name, or to one written in place: any may take it
                    if label == "setattr" and len(n.args) == 3 and named(n.args[2]):
                        grew |= taint(held(n.args[0]) | {"." + (said(n.args[1]) or "")})
                    for name in [label] + [a.id for a in n.args if isinstance(a, ast.Name)]:  # handed to the program's own function
                        for own in [*local.get(name, ()), *filter(None, [inits.get(name)])]:  # a class is built by the __init__ it inherits
                            takers = [a.arg for a in own.posonlyargs + own.args]
                            takers = takers[takers[:1] in (["self"], ["cls"]):]
                            if name != label or any(isinstance(a, ast.Starred) for a in n.args) or None in [k.arg for k in n.keywords]:
                                grew |= taint(a.arg for a in ast.walk(own) if isinstance(a, ast.arg))  # through map or *args: any of them
                                continue
                            spare, extra = [own.vararg.arg] if own.vararg else [], [own.kwarg.arg] if own.kwarg else []
                            worded = {t.split("@")[0]: t for t in takers + [a.arg for a in own.kwonlyargs]}  # a keyword names it as it was written
                            grew |= taint([x for i, a in enumerate(n.args) if named(a) for x in takers[i:i + 1] or spare] + [
                                x for k in n.keywords if named(k.value) for x in ([worded[k.arg]] if k.arg in worded else extra)])
    def rowed(key, value) -> list:  # (key, value) for each row, when both are the names of one loop over rows the program spells out and neither is given anything else
        names_ = [getattr(key, "id", None), getattr(value, "id", "")]
        for n in [n for n in loops if [getattr(e, "id", 0) for e in getattr(n.target, "elts", [])] == names_ and all(total.get(x) == 1 for x in names_)]:
            cols, table_ = columns(n), resolve(n.iter.func.value) if getattr(getattr(n.iter, "func", None), "attr", "") == "items" else []
            if all(cols.get(x) and all(isinstance(v, ast.AST) for v in cols[x]) for x in names_):
                return list(zip(cols[names_[0]], cols[names_[1]]))
            if len(table_) == 1 and isinstance(table_[0], ast.Dict) and None not in table_[0].keys and not given_m.get(id(table_[0])):
                return list(zip(table_[0].keys, table_[0].values))
        return []

    def census() -> tuple:  # what each thing is given after it is made, and what is taken from it: read with what the pass before found
        given_, loose_, gone = {}, {}, set()

        def keep(of, sel, value) -> None:  # one thing given to a member: to each thing its holder may be, or to any when that cannot be told
            for c in resolve(of) or [None]:
                (given_.setdefault(id(c), {}) if c is not None else loose_).setdefault(sel[0], {}).setdefault(sel[1], []).append((value, tags.get(id(value))))
        for t in [n for n in nodes if isinstance(n, (ast.Attribute, ast.Subscript)) and isinstance(n.ctx, (ast.Store, ast.Del))]:
            m, f = sel_of(t), inside.get(id(t))
            if isinstance(t.ctx, ast.Del) or m is None:
                gone.update(id(c) for c in resolve(t.value)) if isinstance(t.ctx, ast.Del) else keep(t.value, ("k", None), None) if isinstance(t, ast.Subscript) else None
            elif m[1][1] is None and isinstance(t, ast.Subscript) and rowed(t.slice, pair_of.get(id(t))):
                for k, v in rowed(t.slice, pair_of[id(t)]):  # `for key, value in rows: cfg[key] = value`: each row's value under that row's key
                    keep(m[0], ("k", key_at(k)), v)
            elif not (m[1][0] == "a" and getattr(m[0], "id", "") == "self" and f is not None and f.name in ("__init__", "__post_init__") and id(f) in of_class):
                keep(m[0], m[1], None if id(pair_of.get(id(t))) in grown else pair_of.get(id(t)))  # what an __init__ gives self is read as the object is built
        for n in calls:
            label, base, kw = getattr(n.func, "attr", getattr(n.func, "id", "")), getattr(n.func, "value", None), {k.arg: k.value for k in n.keywords}
            if label == "putenv" and len(n.args) == 2:
                keep(ENV, ("k", key_at(n.args[0])), n.args[1])
            elif label == "setattr" and len(n.args) == 3:
                keep(n.args[0], ("a", key_at(n.args[1])), n.args[2])
            elif base is not None and label in ("setdefault", "__setitem__") and len(n.args) == 2:
                keep(base, ("k", key_at(n.args[0])), n.args[1])
            elif base is not None and label == "update":
                for k, v in [(k, v) for k, v in kw.items()] + [(None, None)] * (None in kw):
                    keep(base, ("k", k), v if k is not None else None)
                for o in [o for a in n.args for o in resolve(a) or [None]]:
                    spelt_out = isinstance(o, ast.Dict) and None not in o.keys
                    for k, v in zip(o.keys, o.values) if spelt_out else [(None, None)]:
                        keep(base, ("k", key_at(k) if spelt_out else None), v)
            elif base is not None and label in ("append", "add", "insert", "extend", "appendleft", "extendleft"):
                for a in n.args[label == "insert":]:
                    for v in (elements(a) or [None]) if "extend" in label else [a]:
                        keep(base, ("k", None), v)
            elif base is not None and label in ("pop", "popitem", "clear", "remove", "discard"):
                gone.update(id(c) for c in resolve(base))
        return given_, loose_, gone
    for _ in range(2):  # twice: what a loop visits depends on what its names are, and those on what loops visit
        live.update(gather())
        primed.append(1)
    for _ in range(4):  # until it settles: what a thing is given may be reached through what another was given (rows added to a list, then copied into a table)
        found = census()
        if found == (given_m, loose_m, removed):
            break
        given_m.clear(), loose_m.clear(), removed.clear(), memo.clear(), kn.clear()
        given_m.update(found[0]), loose_m.update(found[1]), removed.update(found[2])
        live.update(gather())
    kn.clear(), walked.clear(), memo.clear()
    settle()
    stand_in = os.path.expanduser(next((m for m in names if m[:1] in ("/", "~")), "".join(names[:1])))  # a protected folder, for one built from it that cannot be spelled

    def within(spot: str) -> bool:  # a folder the program may stand in lies in a protected one; an end that cannot be read lies under the part that can
        lead = spot if "\0" not in spot else os.path.dirname(spot.split("\0")[0])
        return os.path.isabs(lead) and any(paths.inside(_real(lead), r) for r in roots)

    def lands(node, folder: bool = False, link: bool = False, at=(where,), reach=()) -> bool:  # whether a write's target is, or may be, in a protected folder
        return any(leads(path, node, folder, link, at, reach) for path in spellings(node) if "\2" not in path)  # no value at all writes nothing

    def leads(raw: str, node, folder: bool, link: bool, at, reach) -> bool:  # one spelling of a target, from each folder the call may be made in
        made = re.search("\1(\\d+)\1[^\1]*$", raw)  # made whole at an earlier call: from where the program stood then
        raw, at = (raw[raw.rfind("\1") + 1:], stood.get(int(made[1]), [where]) if made else places) if "\1" in raw else (raw, at)
        path = home(raw)
        froms = [""] if os.path.isabs(path) else at
        # A plain path is judged where it leads (one that names a protected folder and climbs away from it is not
        # plain). Any other target is judged by what it is built from, and inside by the folder that leads it.
        if "\0" not in path:
            reals = [os.path.realpath(os.path.join(s, path)) for s in froms if "\0" not in s]
            inside = [real for real in reals if any(paths.inside(real, r) for r in roots)]
            if any(_reaches(real, r, True) for real in reals if real not in inside for r in reach):
                return True  # a folder removed, moved or copied over whole changes the protected folder it holds
            unread = any("\0" in s and within(s) for s in froms)  # from a folder it cannot read, under a protected one
            if inside or unread or not any(m in raw for m in names):
                return unread or any(link or not _own(real, folder) for real in inside)  # no link is made there
        return named(node, inward(path)) or (any(map(within, at)) and not elsewhere(path))

    # Where the program stands when it makes each call. A folder change that is a statement of the program's own
    # body is sure: after it the program stands there, taken from wherever it stood. A change inside a loop, a
    # branch or a `with` may not have happened, so from its statement on the program may stand in either place, and
    # one inside a function may come at any time. A descriptor stands for the folder it was opened on (the seventh
    # review: of two changes one after the other only the first was followed, `fchdir` not at all, and a program
    # that had left a transcript folder for good was still held to it).
    def opened_on(node, seen: tuple = ()) -> list:  # what a descriptor stands for: the path each `open` that made it was given, and that call
        made = [v for t, v in pairs if isinstance(t, ast.Name) and t.id == getattr(node, "id", None) and t.id not in seen] or [node]
        return [x for v in made for x in (
            [((v.args[:1] or [k.value for k in v.keywords if k.arg in ("path", "file")] or [v])[0], v)]
            if isinstance(v, ast.Call) and getattr(v.func, "attr", direct.get(getattr(v.func, "id", ""), ("", getattr(v.func, "id", "")))[1]) == "open"
            else opened_on(v, seen + (node.id,)) if isinstance(v, ast.Name) and v is not node else [(v, None)])]  # kept under another name

    def folders(given, descriptor: bool = False, depth: int = 0) -> list:  # each folder those arguments may name, "\0" for a part that cannot be read
        found = []
        for a, call in [pair for arg in given for pair in (opened_on(arg) if descriptor else [(arg, None)])]:
            beside = [k.value for k in getattr(call, "keywords", ()) if k.arg == "dir_fd"] if depth < 4 else []
            for v in map(home, [x for x in spellings(a) if "\2" not in x]):
                if v[:1] == "\0":
                    found.append(stand_in if names and named(a) else v)
                elif beside and not os.path.isabs(v):  # opened beside another descriptor: under that one's folder
                    found += [os.path.join(base, v) for base in folders(beside, True, depth + 1)]
                else:
                    found.append((f"\1{id(call)}\1" if call is not None else "\1") * (descriptor and v[:1] not in ("/", "\1")) + v)
        return found

    def based(v: str, spots) -> list:  # the folders a path is read from: where the program stood at the call that opened it or made it whole
        made = re.search("\1(\\d+)\1", v)
        return (stood.get(int(made[1]), places) if made else places) if "\1" in v else spots

    def shift(spots, changes) -> list:  # where it may stand after each of those changes, from each folder it may stand in
        return [os.path.join(s, v[v.rfind("\1") + 1:]) for c in changes for v in change[id(c)] for s in based(v, spots)]

    def changer(n) -> str:  # "chdir" or "fchdir" for a name of either, under any name it was imported by
        found = direct.get(getattr(n, "id", ""), ("", getattr(n, "attr", getattr(n, "id", ""))))[1]
        return found if found in ("chdir", "fchdir") else ""
    handed_on = any(isinstance(n, (ast.Attribute, ast.Name)) and id(n) not in called and changer(n) for n in nodes)  # map(os.chdir, ...)
    stood, anywhere, functions = {}, [where], [f for f in nodes if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))]
    for _ in range(2):  # twice: what a walk finds depends on where the program may stand, and where it may stand on what its names spell
        change = {id(n): folders([*n.args, *(k.value for k in n.keywords)], changer(n.func) == "fchdir") for n in calls if changer(n.func)}
        places[:] = [where] + [stand_in] * bool(handed_on and names)  # a change handed on cannot be followed: it may stand in a folder the command names
        for _ in [v for values in change.values() for v in values]:
            places += [f for f in dict.fromkeys(shift(places, [n for n in calls if id(n) in change])) if f not in places][:64 - len(places)]
        settle()
    if change or handed_on:
        deferred = [c for f in functions for c in ast.walk(f) if id(c) in change]

        def walk(body: list, at: list) -> list:  # each statement in the order it runs, from the folders the program may stand in before it
            for stmt in body:
                if isinstance(stmt, (ast.With, ast.AsyncWith)):  # its body runs once and in order: a change in it is as sure as one outside
                    heads, back = [item.context_expr for item in stmt.items], at
                    at = walk([ast.Expr(value=h) for h in heads if id(h) not in change], at)
                    for h in [h for h in heads if id(h) in change]:  # `with contextlib.chdir(folder):` the body runs there
                        stood[id(h)], at = at, list(dict.fromkeys(shift(at, [h])))
                    passed = any(getattr(getattr(h, "func", None), "attr", getattr(getattr(h, "func", None), "id", "")) == "suppress" for h in heads)
                    at = walk(stmt.body, at) + back * passed  # under `suppress` a change may have failed and been passed over
                    at = back if any(id(h) in change for h in heads) else list(dict.fromkeys(at))  # and after `with chdir` it is back
                    continue
                if isinstance(stmt, ast.If):  # each branch in order; its main block always runs, any other may not
                    at = walk([ast.Expr(value=stmt.test)], at)
                    main = getattr(getattr(stmt.test, "left", None), "id", "") == "__name__" and not stmt.orelse
                    at = list(dict.fromkeys(walk(stmt.body, at) + (walk(stmt.orelse, at) if stmt.orelse or not main else [])))
                    continue
                if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):  # its body in order, each time from wherever a round may have left it
                    at = walk([ast.Expr(value=getattr(stmt, "iter", getattr(stmt, "test", None)))], at)
                    for _ in range(2):
                        now, mids = at, list(at)
                        for part in stmt.body:
                            now = walk([part], now)
                            mids += now
                        at = list(dict.fromkeys(mids))  # it may run no times, or leave at any point
                    at = walk(stmt.orelse, at)
                    continue
                if isinstance(stmt, (ast.Try, getattr(ast, "TryStar", ast.Try))):  # in order until something fails: a handler and the
                    now, mids = at, list(at)                                      # finally may start from any point of the body
                    for part in stmt.body:
                        now = walk([part], now)
                        mids += now
                    done, mids = walk(stmt.orelse, now), list(dict.fromkeys(mids))
                    at = walk(stmt.finalbody, list(dict.fromkeys(done + [f for h in stmt.handlers for f in walk(h.body, mids)] + mids)))
                    continue
                inner = [c for c in ast.walk(stmt) if id(c) in change]
                mine = isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and (
                    modules.get(getattr(getattr(stmt.value.func, "value", None), "id", "")) == "os" or direct.get(getattr(stmt.value.func, "id", ""), ("",))[0] == "os")
                sure = mine and inner == [stmt.value]  # os's own change, not another object's method of that name
                stood.update((id(c), at) for c in ast.walk(stmt) if sure and isinstance(c, ast.Call))  # what it is handed was made before it
                before, at, maybe = at, list(dict.fromkeys(shift(at, inner))) if sure else at, deferred + inner * (not sure)
                for _ in [v for c in maybe for v in change[id(c)]]:  # a change that may come, and come again after another
                    at = at + [f for f in dict.fromkeys(shift(at, maybe)) if f not in at][:64 - len(at)]
                stood.update((id(c), before if sure else at) for c in ast.walk(stmt) if isinstance(c, ast.Call))
                anywhere.extend(f for f in at if f not in anywhere)
            return at
        walk(tree.body, [where] + [stand_in] * bool(handed_on and names))
        for f, spots in [(f, list(anywhere)) for f in functions]:  # a function runs wherever it is called: its own statements in order from there
            walk(f.body if isinstance(f.body, list) else [ast.Expr(value=f.body)], spots)

    stored = any(named(v) for entries in mapped.values() for _, v in entries)  # a protected path kept in some mapping, under any name

    same = {t.id: v.id for t, v in pairs if isinstance(t, ast.Name) and isinstance(v, ast.Name) and t.id in once}  # alias = process

    def owner(node):  # whose pipe: the name the process is kept under, the call that started it, None when it cannot be told
        node = node.value if getattr(node, "attr", "") == "stdin" else node
        name = getattr(node, "id", None)
        for _ in range(8):  # a second name for it is the same process
            name = same.get(name, name)
        return name if isinstance(node, ast.Name) else node if isinstance(node, ast.Call) else None
    begun = [c for c in calls if getattr(c.func, "attr", getattr(c.func, "id", "")) in ("Popen", "popen", "create_subprocess_exec", "create_subprocess_shell")]
    tied = begun + [t.id for t, v in pairs + withs if isinstance(t, ast.Name) and any(v is c for c in begun)]  # each process, and the names it is kept under
    fed_by = [c for c in begun if getattr(c.func, "attr", getattr(c.func, "id", "")) == "popen"]  # os.popen(command, "w"): what is written to it is the command's input
    fed_by += [t.id for t, v in pairs + withs if isinstance(t, ast.Name) and any(v is c for c in fed_by)]
    piped = [(owner(c.func.value), a) for c in calls if isinstance(c.func, ast.Attribute) and (c.func.attr == "communicate" or (
        c.func.attr in ("write", "writelines") and (getattr(c.func.value, "attr", "") == "stdin" or any(
            c.func.value is f or getattr(c.func.value, "id", None) == f for f in fed_by))))
        for a in c.args[:1] + [k.value for k in c.keywords if k.arg == "input"]] + [
        (owner(k.value), a) for c in calls for k in c.keywords if k.arg == "file" and getattr(k.value, "attr", "") == "stdin"
        for a in c.args[:1]]  # what the program writes down a pipe, and to which process: communicate, stdin.write, print(file=p.stdin)
    def descriptor(given) -> bool:  # a number, or a name given nothing but numbers and what os.open or mkstemp hands back
        made = [(given or [None])[0]] if isinstance((given or [None])[0], ast.Constant) else stores.get(getattr((given or [None])[0], "id", ""), [])
        return bool(made) and all((isinstance(v, ast.Constant) and (type(v.value) is int or v.value == "\2")) or (isinstance(v, ast.Call) and source(v) is not None and (
            modules.get(getattr(getattr(v.func, "value", None), "id", "")) == "os" or direct.get(getattr(v.func, "id", ""), ("",))[0] == "os")) for v in made)
    hit = wrote = blind = False
    for n in calls:
        if until is not None and time.monotonic() > until:
            raise TimeoutError("past the time the guard may spend reading a program")
        base = n.func.value if isinstance(n.func, ast.Attribute) else None
        label, kw = n.func.attr if base is not None else getattr(n.func, "id", ""), {k.arg: k.value for k in n.keywords}
        fds = [kw[k] for k in ("dir_fd", "src_dir_fd", "dst_dir_fd") if k in kw]  # a name given beside a descriptor is read from its folder
        at = stood.get(id(n), [where])
        at = [os.path.join(s, v[v.rfind("\1") + 1:]) for v in folders(fds, True) for s in based(v, [""])] + at * ("dir_fd" not in kw) if fds else at
        plain = base is None and label not in direct and label not in local  # a builtin, or a name a star import brought
        owners = ([modules.get(base.id, base.id)] if isinstance(base, ast.Name) else [imported(base).split(".")[0]] if imported(base)
                  else [direct[label][0]] if base is None and label in direct else stars if plain else [])
        label = direct[label][1] if base is None and label in direct else label
        every = [a for a in n.args + list(kw.values()) if said(a) is not None or not isinstance(a, ast.Constant)]  # a number names no file
        opener = label in ("open", "ZipFile", "TarFile", "FileIO") and (plain or any(m in OPENERS for m in owners))
        starred = any(isinstance(a, ast.Starred) for a in n.args) or None in kw  # open(*pair): the mode cannot be read
        method = base is not None and not imported(base) and not (isinstance(base, ast.Name) and base.id in modules)  # p.write_text(), not os.remove()
        mode = ((n.args[1:2] if opener else n.args[:1]) or [kw.get("mode")])[0]  # Path(p).open("w") takes its mode first
        def says(node, pattern) -> bool:  # a mode or a flag opens to write: as each value it may hold reads, and one that cannot be read may
            return any("\0" in text or "\1" in text or bool(re.search(pattern, text)) for text in ([said(node)] if said(node) is not None else spellings(node)))
        writes = mode is not None and says(mode, r"^[rbtU]*[wax+][\w+:|]*$")
        how = (n.args[1:2] or [kw.get("flags")])[0]
        how = given_once.get(getattr(how, "id", ""), how)  # flags kept under a name given them once
        flags = {x.attr if isinstance(x, ast.Attribute) else direct.get(x.id, ("", x.id))[1] for x in (ast.walk(how) if how is not None else ())
                 if isinstance(x, (ast.Attribute, ast.Name))} - set(modules)  # by the name each flag has in os
        reads_only = (isinstance(how, ast.Constant) and how.value == 0) or (bool(flags) and flags <= {
            "O_RDONLY", "O_CLOEXEC", "O_NONBLOCK", "O_NOFOLLOW", "O_DIRECTORY", "O_NOCTTY", "O_BINARY"})
        starts = "subprocess" in owners or (label in STARTS and bool({"os", "asyncio", "pty"} & {m.split(".")[0] for m in owners}))
        if starts:
            first = ast.List(elts=n.args) if label == "create_subprocess_exec" else (n.args[:1] or [kw.get("args")])[0]
            first = given_once.get(getattr(first, "id", ""), first)  # a command kept under a name given it once
            parts = [spelled(e) for e in first.elts] if isinstance(first, (ast.List, ast.Tuple)) else None
            git, gi = [said(e) for e in first.elts] if parts and said(first.elts[0]) == "git" and not getattr(kw.get("shell"), "value", False) else [], 1
            while gi < len(git) and (git[gi] or "")[:1] == "-" and git[gi] != "-c":  # git's own options, and the value -C or --git-dir takes
                gi += 2 if git[gi] in ("-C", "--git-dir", "--work-tree", "--namespace") else 1
            if gi < len(git) and git[gi] in GIT_READS and not any(w and (w in ("-c", "-O") or w.startswith(("--output", "--open-files"))) for w in git):
                continue  # a git read spelled whole changes nothing wherever it runs, whatever folder it is pointed at (5.22.1)
            if parts:  # one word of a list is one file: what it found in a protected folder stands for a file there, any other unread part for a name
                reads = os.path.basename(parts[0]) in SHELLS or bool(SCRIPT.match(os.path.basename(parts[0])))
                kind, code, _ = _program([w.replace("\0", "x") for w in parts]) if reads else ("", 0, "")
                code = 0 if "shell" in kw and getattr(kw["shell"], "value", True) else code - 1 if kind == "inline" else len(parts)
                hit = hit or (code < len(parts) and parts[code][:1] == "\0" and named(first.elts[code]))  # a script it cannot read, built from a protected path
                parts = [w.replace("\0", stand_in + "/x" if names and named(e) else "x") if w[:1] != "\0" else stand_in + "/x" if names and named(e) else w
                         for w, e in zip(parts, first.elts)]
                parts[:1] = [spelled(kw["executable"])] if "executable" in kw else parts[:1]  # the program it really runs
            ran = shlex.join(parts) if parts else spelled(first) if first is not None and parts is None else "\0"
            fed_code = any(os.path.basename(w) in SHELLS or SCRIPT.match(os.path.basename(w)) for w in (parts[:1] if parts else ran.split())) and (
                not parts or _program(parts)[0] == "stdin")  # a shell or an interpreter with no script of its own runs what it is fed
            if parts and "shell" in kw and getattr(kw["shell"], "value", True):
                ran = shlex.join(["sh", "-c", *parts])  # a list handed to the shell: its first word is the script, the rest that script's $0, $1 ...
            unplaced = any(map(named, n.args[1:] * (label != "create_subprocess_exec") + [v for k, v in kw.items() if k not in PLACED]))
            for key, value in handed(ast.Name(id="environ")) + (handed(kw["env"]) if "env" in kw else []):  # the variables the program hands it
                put = spelled(value) if "\0" not in spelled(value) else stand_in if names and named(value) else None
                if put is not None and re.fullmatch(r"[A-Za-z_]\w*", key or ""):
                    ran = f"{key}={shlex.quote(put)}; {ran}"
                else:
                    hit = hit or named(value)  # a protected path under a name it cannot tell: any command it starts may use it
            mine = {t.id for t, v in pairs + withs if v is n and isinstance(t, ast.Name)}  # the names this process is kept under
            feeds = [kw["input"]] if "input" in kw else [a for who, a in piped if who is n or who in mine or who not in tied] if label == "popen" or getattr(
                kw.get("stdin"), "attr", getattr(kw.get("stdin"), "id", "")) == "PIPE" else []  # its own pipe, and any that is no one's
            texts = ["".join(spelled(a) for a in feeds)] * bool(feeds)  # what it is fed, piece after piece, is that command's script
            dark = fed_code and "\0" in "".join(texts) and feeds  # one it cannot read is a script only for a shell or an interpreter
            was = [f for call in re.findall("\1(\\d+)\1", ran + "".join(texts)) for f in stood.get(int(call), [where])]
            at = (was or places) if "\1" in ran + "".join(texts) else at  # a word made whole earlier: from where the program stood then
            ran, texts = re.sub("\1(?:\\d+\1)?", "", ran), [re.sub("\1(?:\\d+\1)?", "", text) for text in texts]
            spots = [os.path.join(spot, v[v.rfind("\1") + 1:]) for spot in at for v in folders([kw["cwd"]])] if "cwd" in kw else at
            known = [os.path.realpath(f) if os.path.isabs(f) else f  # a folder it cannot read whole is judged from the part it can
                     for f in (spot if "\0" not in spot else os.path.dirname(spot.split("\0")[0]) for spot in spots)]
            if "\0" not in ran:  # a command it spells whole is judged as the shell guard judges one, wherever it may run
                for text in [t for t in texts if "\0" not in t] or [""]:
                    line = f"{ran} <<'INPUT_OF_THE_COMMAND'\n{text}\nINPUT_OF_THE_COMMAND" if text else ran
                    found = next(filter(None, (check_self_grant(line, f, config, hold=False) for f in known)), False)  # the refusal itself
                    hit = found if not hit or (isinstance(hit, Unproven) and found and not isinstance(found, Unproven)) else hit  # a refusal wins
                hit = hit or (bool(dark) and any(map(named, dark))) or (stored and any(USED.search(text) for text in _resolved(ran)))
                if not dark and not unplaced:  # everything it is given was placed: nothing is left for the older rule,
                    continue                   # which holds a command handed anything built from a protected path
            hit = hit or any(map(named, feeds))  # a command it cannot read, fed what is built from a protected path
        told = kw.get("inplace", n.args[1] if len(n.args) > 1 else None)  # fileinput edits its files only when told to
        edits = told is not None and not (isinstance(told, ast.Constant) and not told.value)
        kept = [k for k, plain in (("follow_symlinks", True), ("symlinks", False)) if k in kw and getattr(kw[k], "value", None) is not plain]
        targets = [t for m in owners for t in (  # what a call into the standard library changes: a copy, only where it lands
            [] if m == "shutil" and label in ("which", "disk_usage", "get_terminal_size")
            else [] if (m, label) == ("shutil", "copyfileobj")  # two files already open: each open is judged where it is made
            else n.args[1:2] + [kw[k] for k in ("extract_dir",) if k in kw] or [ast.Constant(value=".")] if (m, label) == ("shutil", "unpack_archive")
            else n.args[:1] + [kw[k] for k in ("base_name",) if k in kw] if (m, label) == ("shutil", "make_archive")  # the folder it packs is read
            else n.args[1:2] + [kw[k] for k in ("dst", "fdst") if k in kw] or every if m == "shutil" and label in COPIES
            else [] if (m, label) == ("os", "open") and reads_only
            else n.args[:1] or [kw[k] for k in ("path",) if k in kw] if (m, label) == ("os", "open")  # its flags and its mode are no file
            else [] if (m, label) == ("os", "write") and descriptor(n.args[:1])  # to a descriptor os.open made: its open is judged where it is made
            else every if m == "shutil" or starts or (label == "connect" and m in ("sqlite3", "duckdb", "apsw")) or (m == "os" and OS_WRITES.fullmatch(label))
            or (m == "fileinput" and edits)
            else [])]
        if opener and (writes or starred):  # open(path, "w") or open(file=path, mode="w"); a descriptor os.open made was judged there
            targets += [a for a in n.args[:1] or [kw[k] for k in ("file", "name", "filename") if k in kw] if not descriptor([a])]
        elif method and label in ("extractall", "extract"):  # an archive unpacked: where it is told, else where the program stands
            targets += n.args[label == "extract":][:1] or [kw[k] for k in ("path",) if k in kw] or [ast.Constant(value=".")]
        elif method and label in LINKS:  # the link and what it points at: written through, it writes there
            targets += [base] + every
        elif method and (label in PATH_WRITES or (label == "open" and writes)):
            targets.append(base)
        elif method and label in ("rename", "replace") and len(n.args) + len(kw) == 1 and (n.args or "target" in kw):
            targets += [base] + every  # both ends change; str.replace takes two
        flag = (n.args[1:2] or [kw.get("mode", kw.get("flag"))])[0]
        aims = flag is not None and says(flag, r"[wax+cn]")  # opened to be written
        writer = BY_NAME.fullmatch(label) if not targets and not opener and asked(n)[1] is None else None  # the program's own save() is read as it is written
        lib = set() if method else {m.split(".")[0] for m in owners}
        made_by = [v for v in ([base] if isinstance(base, ast.Call) else live.get(key_of(base), []) if isinstance(base, ast.Name) else []) if isinstance(v, ast.Call)]
        sure, maybe = [], []  # what it takes as its path, and what may be its path
        if label == "open" and owners and not method and not opener and "os" not in owners:  # another library's store: shelve and dbm make one unless told to read
            sure = (n.args[:1] or [kw[k] for k in PATH_KEYS if k in kw]) * (aims or (flag is None and bool({"shelve", "dbm"} & set(owners))))
        elif writer is None and not targets and not opener and asked(n)[1] is None and OPENED.fullmatch(label) and (
                label.endswith(("Writer", "Store", "_writer")) or label == "memmap" if flag is None or label.endswith("Writer") else aims):
            sure = n.args[:1] or [kw[k] for k in PATH_KEYS if k in kw]  # h5py.File(path, "w"), ExcelWriter(path), np.memmap(path)
        elif method and label == "write" and any(re.fullmatch(r"ElementTree|parse|\w*(?:Writer|Merger)", getattr(v.func, "attr", getattr(v.func, "id", ""))) for v in made_by):
            sure = n.args[:1]  # a tree's or a document's own write(path); a file's write(text) is content
        elif writer and writer[4]:  # dump(what, where); a thing's own dump(where)
            sure, maybe = n.args[1:2], n.args[:1] * (method and len(n.args) == 1)
        elif writer and lib & OBJECT_FIRST and not writer[5]:  # torch.save(what, where), pd.to_pickle(what, where)
            sure = n.args[1:2]
        elif writer and (writer[1] or (writer[3] and (method or lib & PATH_FIRST or len(n.args) == 1))):
            sure, maybe = n.args[:1], n.args[1:2] * bool(method and writer[3])
        elif writer:  # to_<anything else>, write_<anything else>, another module's save(a, b): either may be the path; a deletion, as a module's own function
            maybe = (n.args if owners and not method else []) if writer[5] else n.args[:1 + (not method)]
        sure += [kw[k] for k in PATH_KEYS if k in kw] if writer else []
        led = {id(a): [s for s in spellings(a) if s[:1] not in ("\0", "\2") or "\5" in s] for a in sure + maybe}  # each reading with a lead that can be read
        targets += [a for a in sure if led[id(a)] or stringy(a)] + [
            a for a in maybe if led[id(a)] and (named(a) or any(re.search(r"/|^~|\.\w{1,6}$|\x05", s) for s in led[id(a)]))]
        if label in LIBRARY_WRITES:  # the standard library's own writers: a log file, a download, a temporary file made where it is told
            targets += [kw[k] for k in ("filename", "dir") if k in kw] + (
                n.args[1:2] if label == "urlretrieve" else n.args[:1] if "Handler" in label else n.args[2:3] if label.startswith(("mk", "TemporaryD")) else [])
        if label == "FileType" and "argparse" in owners and says((n.args[:1] or [kw.get("mode", ast.Constant(value="r"))])[0], r"[wax+]"):
            targets.append(n)  # argparse opens each path it is handed to be written: what the command hands it (5.22.1)
        wrote = wrote or bool(targets)
        blind = blind or any("\5" in s for t in targets for s in spellings(t))  # a write a member read in its own reading reaches
        gone = ([base] if method and label in ("rename", "replace") else (n.args[:1] or [kw[k] for k in ("src", "path") if k in kw])
                if label in ("rmtree", "move", "rename", "renames", "replace") else [])  # a tree removed or moved away whole takes all it holds
        over_it = n.args[1:2] + [kw[k] for k in ("dst",) if k in kw] if label == "copytree" else []  # one copied over a folder lands in what it holds
        hit = hit or any(lands(t, label in ("mkdir", "makedirs"), label in LINKS or bool(kept), at,
                               roots if any(t is x for x in gone) else folders_held if any(t is x for x in over_it) else ())
                         for t in targets)  # a copy that keeps links may make one
    hit = hit or (wrote and loose)
    return (None, True) if blind and not hit else (hit, wrote)  # a write such a member reaches cannot be placed


# --- a program the guard cannot read, near the records approvals rest on (5.22.1) ----------------------------------
# A review (2026-11-14) wrote the principal's prompt into a transcript and the grant into the state with one line of
# Perl's File::Copy: interpreters were judged by a list of the calls that write, and a list of the ways to write never
# ends. So an interpreter, a shell running a script file, or a program run by its path that names a protected folder
# in any spelling passes only when its program is proven to read only: Python whose writes the reader follows, an awk
# or sed program that writes no file and runs no command, a shell's script on the line (each command is judged).
# Anything else waits for the principal's code for exactly that command, as a send does.
UNREAD = _Pattern(r"(?:pypy[\d.]*|node(?:js)?|bun|deno|tsx|ts-node|perl[\d.]*|ruby[\d.]*|irb|jruby|php[\d.]*|lua(?:jit)?[\d.]*"
                    r"|tclsh[\d.]*|wish[\d.]*|expect|osascript|Rscript|julia|swift|groovy|scala|elixir|pwsh|jshell|java|fish|csh|tcsh)$")
EDITORS = frozenset({"ed", "ex", "vi", "vim", "nvim", "emacs", "sqlite3"})  # their scripts come on their input or in their words
AWK_SAFE = _Pattern(r"-[Fv].*|--(?:field-separator|assign)(?:=.*)?|-[bcNOPrsSt]+|--(?:sandbox|posix|traditional|re-interval)|--?")
EXTRACTS = {**dict.fromkeys(("tar", "bsdtar", "gtar"), r"-?[A-Za-z]*x[A-Za-z]*|--extract|--get"), "pax": r"-[A-Za-z]*r[A-Za-z]*",
            "cpio": r"-[A-Za-z]*[ip][A-Za-z]*|--extract|--pass-through", **dict.fromkeys(("unzip", "unar"), r"[^-].*"),
            **dict.fromkeys(("7z", "7za", "ar"), r"-?[a-z]*[xe][a-z]*")}  # the word that says it unpacks where it stands
CANDIDATE = _Pattern(r"\"([^\"\n]{1,400})\"|'([^'\n]{1,400})'|(?<![\w$])((?:~|\.{0,2}/)[^\s'\"`;|&()<>]{0,400})")  # a path in code
SPELLINGS: dict = {}  # (home, roots, anchors): the pattern of every way a program's text spells a protected folder
ANCHORS: dict = {}  # (roots, the variables that hold a path): those whose folder holds a protected one or lies in one


class Unproven(str):
    """Why one reading of a command waits for the principal: a program the guard cannot prove only reads names a
    protected folder. Any reading that is refused outright is refused first."""


_CALL: dict = {"codes": {}, "ran": {}, "proofs": {}, "files": {}, "real": {}, "looks": {}, "unplaced": False, "until": 0.0, "approved": False}  # one call's script texts, their marks, its proofs, where its paths lead, what its programs are, whether where its commands run could be told, its deadline, and a run the principal approved
CALL_SECONDS, PROOFS_A_CALL = 3.0, 8  # under the hook's own 4 s; past either, a command waits rather than spins (finding 12)


def _real(path) -> str:
    """Where a path really leads (`paths.real`: a Data-volume spelling as its firmlink names it), asked once a call. The
    guard writes nothing while it judges a command, so the answer holds for the whole call (2026-11-15: one heredoc asked
    11,746 times, over 102 paths)."""
    memo = _CALL["real"]
    if path not in memo:
        memo[path] = paths.real(path)
    return memo[path]

READER_WRITES = {"less": r"-[A-Za-z]*[oO].*|--(?:log-file|LOG-FILE)(?:=.*)?", "rg": r"--pre(?:-glob)?(?:=.*)?", "sort": r"-o.*|--output(?:=.*)?",
                 "file": r"-[A-Za-z]*C[A-Za-z]*|--compile", "date": r"-s|--set(?:=.*)?"}  # a reader's own options that write or run
GIT_FIRST = _Pattern(r"-c|--config-env(?:=.*)?|--work-tree(?:=.*)?|--exec-path(?:=.*)?|-p|--paginate")  # git's own, before its subcommand
GIT_RUNS = _Pattern(r"--output(?:=.*)?|--ext-diff|--textconv|-O.*|--open-files-in-pager(?:=.*)?|--upload-pack(?:=.*)?|--exec(?:=.*)?")
ABSOLUTE = _Pattern(r"-[A-Za-z]*P[A-Za-z]*|--absolute-names|--absolute-filenames|--insecure|-:|-spf")  # an archive's members land where they say
SYNTHESIS_IMPORT = _Pattern(  # wherever a statement may start: a line, after `;` or `:`, in a list (5.23.1: `import sys; from
    r"(?:^|[;:])[ \t]*(?:from[ \t]+synthesis\b|import[ \t]+(?:[\w.]+(?:[ \t]+as[ \t]+\w+)?[ \t]*,[ \t]*)*synthesis\b)", re.M)  # synthesis ...` passed)
SYNTHESIS_LOADED = _Pattern(r"\b(?:__import__|import_module|run_module|run_path|spec_from_file_location|SourceFileLoader|load_source|(open))"
                              r"[ \t]*\([^)\n]*?['\"][^'\"\n]*\bsynthesis(?:[./]|['\"])")  # a name or a file of synthesis's handed to a loader
# What runs code it is handed by a name or a text, and the modules whose loaders may be imported by another name (review
# round 4 of 5.23.1's approval fix, finding 1); of them, what runs a file; and how a string or a word says synthesis as
# code does: the package's name alone or leading a dotted name, an import of it where code starts, a path to its folder
# or one of its files (a Mac's file system ignores case; Python's imports do not). Finding a module runs none of it
# (`find_spec`, `spec_from_file_location`): what runs the spec is read for what it was made from. `exec`, `eval` and
# `compile` are the builtins, never another object's method of that name (`model.eval()`, `re.compile`), and `compile`
# alone runs nothing, so it counts only for a text that imports synthesis: compiling synthesis's own source reads.
LOADERS = frozenset({"exec", "eval", "__import__", "import_module", "reload", "exec_module", "load_module", "run_module", "run_path",
                     "load_source", "load_compiled", "resolve_name", "locate", "runsource", "runcode", "interact", "FunctionType",
                     "dictConfig", "fileConfig"})
FILE_RUNNERS = frozenset({"exec", "eval", "exec_module", "load_module", "run_path", "load_source", "load_compiled"})
LOADER_MODULES = frozenset({"importlib", "runpy", "pkgutil", "imp", "pydoc", "zipimport", "code", "codeop"})
MAY_LOAD = _Pattern(r"\b(?:%s|compile)\b|^[ \t]*(?:import|from)[ \t]+(?:%s)\b" % ("|".join(sorted(LOADERS)), "|".join(sorted(LOADER_MODULES))), re.M)
IMPORTS_IT = _Pattern(r"(?:^|[;\n])[ \t]*(?:from[ \t]+synthesis(?:\.[\w.]+)?(?:[ \t]+import\b|[ \t]*$)"
                        r"|import[ \t]+synthesis(?:\.[\w.]+)?(?:[ \t]+as[ \t]+\w+)?[ \t]*(?:$|[;,\n)]))")
SAYS_SYNTHESIS = _Pattern(r"^synthesis(?:\.[\w.:]*)?$|(?i:(?:^|[/\\])synthesis(?:[/\\](?:[\w.-]+\.py)?)?$)")
SYNTHESIS_WRITES = frozenset(f"{module}.{name}" for module, names in (  # synthesis's own functions that write a file (a test reads them from the source)
    ("approvals", "_expire _file _ledger _spend alone answered apply consume grant_from_prompt one_code put_back remember request void"),
    ("guards", "_record_deploys _swap _void answered settle"), ("autopilot", "_evaluate _write_pointer evaluate"),
    ("audio", "_write keep_busy main turn_on"),  # quiet hours' override and free/busy read (BACKLOG A26)
    ("board", "_claim _claim_lock _describe _post claim inbox mark_carried mark_read_messages message notify release resolve save touch"),
    ("checkout", "_append _staged_commit _tree_commit index_set log_claims snapshot snapshot_paths"),
    ("integrate", "_integrate _tell _waits checkpoint land publish"),
    ("cli", "_batch _main cmd_claim cmd_config cmd_doctor cmd_handoff cmd_inbox cmd_index cmd_install cmd_msg cmd_release cmd_resume cmd_sends "
            "cmd_searches cmd_sessions cmd_uninstall cmd_use cmd_who cmd_worktree main"), ("commit_check", "main problems unapproved"),
    ("doctor", "_note_waits check_seal check_wait_check main run_checks"),
    ("hook", "_batch _carried_since _line _newer_plugin_note _ran _upgrade_note _window apply_effects main pre_tool_use session_start stop "
             "user_prompt_submit"),
    ("install", "_install_lock _install_locked _merge _move_records _spend_release _stage _unwritable _write_exec approval grant_release install "
                "move_approvals move_board refresh_launchers register_git_hooks uninstall"), ("paths", "keep_homes note_wait write_json"),
    ("project", "_carry_out _handoff_repo _mark_carried_out _peers _recent_conversation handoff resume"),
    ("judge", "_ask_local _cloud _judged _locked _log _post _remember _spend _subscription ask notice probe"),
    ("reply_check", "check misrouted_accounts shortcut_problem shortcut_verdict unarmed_wait unwatched_sends"),
    ("sandbox", "_append _broker _create _delete _hook _remove _rename probes"),  # the seal check's probes (doctor --seal)
    ("sends", "_note _unspendable batch_request batch_spend batch_unspend close_mark close_window filed log open_batch open_window read_batch "
              "sender_ticket settle ticket undo window_request"),
    ("sessions", "_Session _export _ritual_history _sync_workspace _write_synced _writer behind export export_file fetch lost peek recent searches sync"),
    ("wait", "_watch live main record unread watching"), ("worktree", "create land main retire")) for name in names.split())
GRANTING = frozenset(w for w in SYNTHESIS_WRITES if w.split(".")[0] in ("approvals", "sends", "guards", "hook", "cli", "commit_check",
                                                                    "paths"))  # the writers approvals rest on; the board's grant nothing
SYNTHESIS_DEFS: dict = {}  # a module of synthesis: the names it imports
SYNTHESIS_PLACES = frozenset({"paths.home", "paths.state", "paths.board", "paths.sessions", "paths.old_board", "paths.codex_home", "paths.desktop_dir", "paths.config_file",
                              "paths.transcript_roots", "paths.desktop_agent_roots", "paths.line_allowances", "approvals._dir", "sessions.root",
                              "sends._spends_file", "sends._batch_file", "sends._window_file", "sends._requests_file", "sends._ticket_file",
                              "paths.approvals", "paths.install_dir", "paths.requests", "paths.old_approvals", "paths.old_line_allowances",
                              "paths.harness_settings", "sends._closed_file", "paths.claude_homes", "paths.claude_dirs", "paths.homes_kept", "paths.homes_unread"})  # the sealed set's (the guard's sandbox)


def _regular(path: str, limit: int = SCRIPT_LIMIT):
    """(the first `limit` bytes of a regular file, its status), opened without waiting; None for anything else: a FIFO
    named as a script stopped the guard (review of 5.22.1, finding 10)."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    except (OSError, ValueError):
        return None
    try:
        st, chunks, size = os.fstat(fd), [], 0
        while st.st_mode & 0o170000 == 0o100000 and size < limit:
            chunks.append(os.read(fd, limit - size))
            size, done = size + len(chunks[-1]), not chunks[-1]
            if done:
                break
        return (b"".join(chunks), st) if st.st_mode & 0o170000 == 0o100000 else None
    except OSError:
        return None
    finally:
        os.close(fd)


def _code_of(path: str) -> str:
    """The text of a script file a command runs, read whole up to TEXT_LIMIT (one byte more says it is larger), or ''
    for one that cannot be read, is no regular file or is no text. Read once a call, and marked by its size, time and
    the digest of what was read, so the principal's code binds the script as it stood (finding 11)."""
    import hashlib
    if path not in _CALL["codes"]:
        found = _regular(path, TEXT_LIMIT + 1)
        _CALL["codes"][path] = "" if found is None or b"\0" in found[0][:8192] else found[0].decode("utf-8", "replace")
        if found is not None:
            _CALL["ran"][os.path.realpath(path)] = f"{found[1].st_size}:{found[1].st_mtime_ns}:{hashlib.sha256(found[0]).hexdigest()}"
    return _CALL["codes"][path]


def _sed_scripts(words: list) -> list | None:
    """The scripts a sed command runs (each -e, else its first operand), or None for one read from a file (-f)."""
    scripts, i, given = [], 1, False
    while i < len(words):
        word, i = words[i], i + 1
        key, eq, value = word.partition("=")
        if key in ("--file", "-f") or re.fullmatch(r"-[^-e]*f.*", word):
            return None
        if key in ("--expression", "-e") or re.match(r"-[^-e]*e", word):
            short = word[word.index("e") + 1:] if not word.startswith("--") else value
            scripts, given, i = scripts + [short or "".join(words[i:i + 1])], True, i + (not short)
        elif word in ("-l", "--line-length"):
            i += 1  # its value is a number
        elif not word.startswith("-") and not given:
            scripts, given = scripts + [word], True
    return scripts


def _sed_writes(script: str) -> bool:
    """Whether a sed script may write a file or run a command, or cannot be read with certainty, which is taken to: `w`,
    `W` or `e`, an `s` whose flags hold `w` or `e`, or a command or a flag it does not know. Addresses and the parts of
    `s` and `y` are read as BSD sed reads them, a bracket expression whole (finding 2: `/[/]*/w FILE` hid its `w`)."""
    n = len(script)

    def past(i: int, mark: str, regex: bool) -> int:  # the index past the delimiter that ends a part; -1 when none does
        while i < n and script[i] != mark:
            if script[i] == "\\":
                i += 2
            elif regex and script[i] == "[":  # [^]a/] and [[:alpha:]]: the delimiter is literal inside
                j = i + 1 + (script[i + 1:i + 2] == "^")
                j += script[j:j + 1] == "]"
                while j < n and script[j] != "]":
                    j = script.find(script[j + 1] + "]", j + 2) + 2 if script[j] == "[" and script[j + 1:j + 2] in (":", "=", ".") else j + 1
                    if j < 2:
                        return -1
                i = j + 1
            else:
                i += 1
        return i + 1 if i < n else -1
    i = 0
    while i < n:
        c = script[i]
        if c in " \t\n;{}!0123456789$,~+":
            i += 1
        elif c in "/\\":
            mark = script[i + 1:i + 2] if c == "\\" else "/"
            i = past(i + 1 + (c == "\\"), mark, True) if mark not in ("", "\n", "\\") else -1
            if i < 0:
                return True
            i += script[i:i + 1] in ("I", "M")
        elif c in "sy":
            mark = script[i + 1:i + 2]
            j = past(i + 2, mark, c == "s") if mark not in ("", "\n", "\\") else -1
            j = past(j, mark, False) if j >= 0 else -1
            flags = re.match(r"[^;\n}]*", script[max(j, 0):])[0]
            if j < 0 or not re.fullmatch(r"\s*[gpIiMm0-9]*\s*" if c == "s" else r"\s*", flags):
                return True
            i = j + len(flags)
        elif c in "aicrR#":  # text, a file read or a comment: the rest of its line
            i = n if script.find("\n", i) < 0 else script.find("\n", i)
        elif c in ":btT":  # a label: to the end of the command
            i = min([j for j in (script.find("\n", i), script.find(";", i)) if j >= 0] or [n])
        elif c in "=dDgGhHlnNpPqQxzFL":
            i += 1
        else:
            return True  # w, W, e, or a command it does not know
    return False


def _awk_reads(words: list) -> bool:
    """An awk program read with certainty, with options that write nothing, that writes no file and runs no command: no
    output redirect, no pipe, no `system` (finding 3: `"cp ..." | getline` ran a command). One read from a file does not."""
    i = 1
    while i < len(words) and words[i][:1] == "-" and words[i] != "-":
        if words[i] in ("-F", "-v", "--field-separator", "--assign"):
            i += 2
        elif AWK_SAFE.fullmatch(words[i]):
            i += 1
        else:
            return False
    program = words[i] if i < len(words) else None
    tokens = [m[0] for m in AWK_TOKEN.finditer(program or "")]
    return program is not None and not re.search(r"@(?:load|include|namespace)", program) and not _awk_writes(program) and not any(
        t in ('"', "|", "|&") or t.startswith("system") for t in tokens)


def _git_reads(words: list) -> bool:
    """git with a read subcommand and none of the options that write or run a program: `--output`, `--work-tree`, `-c`,
    `--config-env`, a pager, an external diff or text converter (finding 4)."""
    i = 1
    while i < len(words) and words[i].startswith("-"):
        if GIT_FIRST.fullmatch(words[i]):
            return False
        i += 2 if words[i] in GIT_VALUE_OPTIONS else 1
    sub, rest = (words[i] if i < len(words) else None), words[i + 1:]
    return (sub is None or sub in GIT_READS or (sub == "remote" and rest[:1] in ([], ["-v"], ["get-url"], ["show"]))) and not any(
        GIT_RUNS.fullmatch(w) for w in rest)


# plutil and defaults read a property list in some forms and write it in others (A13, 2026-11-18: `plutil -p` of a launch
# agent was held as a change of a harness's settings). Each form was run on a copy on the principal's Mac and read in
# plutil's help and manual: -type writes where -o names a file, -extract in any format but raw rewrites the file it reads
# unless -o names another, and -convert rewrites it in place, beside it (-e) or where -o says.
PLISTS = ("plutil", "defaults")
PLIST_TAKES = {"-type": 1, "-extract": 2, "-convert": 1, "-expect": 1, "-o": 1}  # plutil's options that take words, and how many
PLIST_WRITES = ("-convert", "-insert", "-replace", "-remove", "-extract", "-create", "-o", "-e", "-header")  # what a * or ? may become


def _plist_reads(words: list) -> bool:
    """plutil or defaults in a form that only prints: plutil's -p, -lint (also with no command option) and -help, -type
    and -extract in raw format with no -o, and -extract or -convert with `-o -` (stdout), with no other option but -s, -r,
    -n and -expect; defaults' read and read-type, after -verbose, -currentHost, -host or -container. No read: two command
    options, an option it does not know, -o naming a file, or a word the shell may still make another (a substitution, a
    variable it cannot read, ~-, ~+ or ~N, xargs's files, a pattern that may name an option or that fnmatch does not read
    as a shell does), the program's own word among them."""
    head = os.path.basename(words[0]) if words else ""
    if head not in PLISTS or any(re.search(r"[$`\[^#()|<>]|(?<=.)~", w) or (re.search(r"[*?]", w) and any(  # a class, zsh's operators
            fnmatch.fnmatchcase(o, w) for o in PLIST_WRITES)) for w in words):
        return False
    if head == "defaults":
        i = 1
        while words[i:i + 1] in (["-verbose"], ["-currentHost"], ["-host"], ["-container"]):
            i += 1 + (words[i] in ("-host", "-container"))
        given = len(words[i + 1:]) - (words[i + 1:i + 2] == ["-app"])  # `-app <name>` names one domain
        return (words[i:i + 1] == ["read"] and given <= 2) or (words[i:i + 1] == ["read-type"] and given == 2)
    verbs, outs, i = [], [], 1
    while i < len(words) and words[i] != "--":  # past `--`, every word is a file
        word, takes = words[i], PLIST_TAKES.get(words[i], 0)
        taken = words[i + 1:i + 1 + takes]
        if word[:1] == "-" and word != "-" and (word not in (*PLIST_TAKES, "-p", "-lint", "-help", "-s", "-r", "-n")
                                                or len(taken) < takes or any(t[:1] == "-" for t in taken if word != "-o")):
            return False
        verbs += [[word, *taken]] if word in ("-p", "-lint", "-help", "-type", "-extract", "-convert") else []
        outs += taken if word == "-o" else []
        i += 1 + takes
    verb = (verbs or [["-lint"]])[0]
    return len(verbs) <= 1 and outs in ([], ["-"]) and (verb[0] not in ("-extract", "-convert") or outs == ["-"] or verb[2:] == ["raw"])


def _isolated(words: list) -> bool:
    """Python told to leave the folders of its user out of its module path: -I, or -P with -E (finding 7)."""
    flags = "".join(w[1:] for w in words[1:_program(words)[1]] if w[:1] == "-" and w[:2] != "--")
    return "I" in flags or ("P" in flags and "E" in flags)


PYTHON_ENV = _Pattern(r"(?:^|[\s;&|(])(?:export\s+)?(?:PYTHONPATH|PYTHONSTARTUP|PYTHONHOME|PYTHONUSERBASE|PYTHONSAFEPATH)=")


def _stand_in(code: str, where: str, module: str = "", written: set | frozenset = frozenset()) -> str:
    """A module a Python program imports (or runs with -m) that a file or package in the folder it starts from could
    stand in for, since an inline, stdin or module run looks there first, or one the line writes there (`written`, review
    round 3 of 22.21); '' for none (the coordinator, 2026-11-14)."""
    import sys
    names = {m.split(".")[0] for a, b in re.findall(r"^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import|import[ \t]+([\w., \t]+))", code, re.M)
             for m in ([a] if a else [part.split()[0] for part in b.split(",") if part.strip()])} | {module.split(".")[0]} - {""}
    return next((m for m in sorted(names - set(sys.builtin_module_names)) if os.path.exists(os.path.join(where, m + ".py"))
                 or os.path.isdir(os.path.join(where, m)) or any(w == _real(os.path.join(where, m + ".py")) or paths.inside(
                     w, _real(os.path.join(where, m))) for w in written)), "")


def _module_path_is_synthesis(line: str, where: str, code: str, written: set | frozenset = frozenset()) -> bool:
    """Whether the only module-path variable a line sets is PYTHONPATH, and each folder it names shadows nothing Python
    would import from elsewhere, but for a `synthesis` package byte for byte the one this guard runs: a path that changes
    nothing the reader proved (review round 3 of 22.21: `PYTHONPATH=<a checkout> python3 -c 'import synthesis.paths as p;
    print(p.home())'` waited). A folder that holds sitecustomize, a module found elsewhere, or a synthesis unlike the
    guard's, still waits: any of those may run code the program never names. So does one not there when judged, or one
    the line writes into (`written`): the line may fill it first. The caller holds a line whose other programs may."""
    found = [(m[1], m[3].strip("'\"")) for m in ASSIGNED.finditer(line) if PYTHON_ENV.search(" " + m[0])]
    if not found or any(key != "PYTHONPATH" for key, _ in found):
        return False
    here, tops = os.path.dirname(os.path.abspath(__file__)), {name.split(".")[0] for dots, name, _ in _imports(code) if not dots and name}
    ours = sorted(n for n in os.listdir(here) if n.endswith(".py"))
    for entry in (os.path.join(where, os.path.expanduser(e)) for _, value in found for e in value.split(":") if e):
        if not os.path.isdir(entry) or any(paths.inside(w, _real(entry)) for w in written):
            return False
        for n in os.listdir(entry):
            top, path = n[:-3] if n.endswith(".py") else n, os.path.join(entry, n)
            if not (n.endswith(".py") or os.path.isdir(path)) or not top.isidentifier():
                continue  # nothing Python imports
            if top == "synthesis" and os.path.isdir(path):
                theirs = sorted(f for f in os.listdir(path) if f.endswith(".py"))
                if theirs != ours or any((_regular(os.path.join(path, f), TEXT_LIMIT) or (None,))[0] != (_regular(os.path.join(here, f), TEXT_LIMIT) or (b"",))[0]
                                         for f in ours):
                    return False
            elif top in tops or top in ("sitecustomize", "usercustomize") or _found_elsewhere(top, _real(entry), True, os.path.isdir(path) and not (
                    os.path.isfile(os.path.join(path, "__init__.py")))):
                return False  # a module the program imports, or one it hides from Python's own installation
    return True


# --- the release tool, run from the protected runtime with no code (the principal, 2026-11-15) -----------------------
# A release installs the runtime this guard runs from, so it runs from that runtime, where no agent can change it,
# through the launcher install writes in the protected bin/ (review round 1 of 5.23.1, A4): the interpreter pinned at
# install, isolated, with a fixed environment. Exactly that launcher passes with no code: alone on the line in plain
# words, by its absolute path, with only the options the tool documents, on the canonical checkout (`release_checkout`)
# or naming a tag to install. What it publishes and installs then comes from a fresh clone of what GitHub serves, which
# its own preflight requires to be the tip of main with CI passed. The tool by its own path, a copy of it or of the
# launcher, the scripts the runtime carries for it and every other way of running them are judged as any other program:
# `RELEASE_KIT` is never the plugin's own (`_shipped`).
RELEASE_REPOSITORY = "synthesisengineering/synthesis-skills"
RELEASE_KIT = ("skills/synthesis-skills-manager/scripts/", "skills/synthesis-onboarding/scripts/")  # its imports with it
GITHUB_REMOTE = _Pattern(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([^/\s]+/[^/\s]+?)(?:\.git)?/?$")
RELEASE_OPTIONS = {"--repo-root": r"/.+", "--tag": r"v\d+\.\d+\.\d+", "--clients": r"(?:claude|codex|muse)(?:,(?:claude|codex|muse))*",
                   "--dsh": None,  # setup's dsh install from the release's clone, which waits for the principal's own code (C9)
                   "--session": r"[\w.:-]{1,128}", "--install-only": None, "--dry-run": None}
RELEASE_CONFIG = _Pattern(  # a checkout's own config keys that run no program and send git nowhere
    r"core\.(?:repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|symlinks)|user\.(?:name|email)"
    r"|remote\.[^.\s]+\.(?:url|fetch|gh-resolved)|branch\..+\.(?:remote|merge|pushremote|rebase|vscode-merge-base|description)"
    r"|extensions\.(?:worktreeconfig|objectformat)")
PLAIN_LINE = _Pattern(r"[\w./:@%+,=~-]+(?: +[\w./:@%+,=~-]+)*")  # words no shell changes: no quote, variable, glob or operator
KIT_FILES = ("skills/synthesis-skills-manager/scripts/release.py", "skills/synthesis-onboarding/scripts/setup.py",
             "skills/synthesis-onboarding/scripts/workspace.py")  # the release tool's modules that write
KIT_LOADS = _Pattern(r"\b(?:import_module|__import__)\(\s*['\"](release|setup|workspace)['\"]")


def _kit_file(path: str) -> bool:
    spelt = paths.spelled(os.path.realpath(path))
    return any(spelt.endswith(paths.spelled(os.sep + rel.replace("/", os.sep))) for rel in KIT_FILES)


def _kit_loaded(texts: list, where: str, isolated: bool, named: str) -> str:
    """The release tool's own module a Python program loads ('' for none): a script or module of its own that is one,
    or a module named like one that it imports and that is one where Python finds it (the folder it starts from, its
    script's folder, a folder its text names). Found nowhere while the program names a protected folder, which is a
    path it builds into the runtime, it is taken to be one. A project's own release or setup is not (round 1, A6)."""
    for path, text in texts:
        if path and _kit_file(path):
            return path
        wanted = ({m.split(".")[0] for dots, m, _ in _imports(text) if not dots} | set(KIT_LOADS.findall(text))) & {
            "release", "setup", "workspace"} if "release" in text or "setup" in text or "workspace" in text else set()
        folders = ([] if isolated else [where]) + [os.path.dirname(path)] * bool(path) + [
            spot for spot in (os.path.join(where, os.path.expanduser(next(filter(None, c)))) for c in CANDIDATE.findall(text))
            if os.path.isdir(spot)]
        for name in sorted(wanted):
            found = [file for file in (os.path.join(folder, name + ".py") for folder in folders) if os.path.isfile(file)]
            if any(map(_kit_file, found)) or (not found and named):
                return next(filter(_kit_file, found), f"`{name}`, which it finds in no folder this guard reads")
    return ""


def _canonical_remote(url: str) -> bool:
    found = GITHUB_REMOTE.match(url)
    return bool(found) and found.group(1).lower() == RELEASE_REPOSITORY


def release_checkout(repo: str) -> list:
    """Why `repo` is not the canonical checkout of the synthesis-skills repository, [] when it is: the root of a git
    checkout; an origin, with every remote's address for fetching and for pushing, as git uses it after any rewriting,
    the repository on GitHub; on main; its own config, and a worktree's, setting only keys that run no program and send
    git nowhere. These reads run no program of the checkout's; one git cannot make is a reason (release.py asks too)."""
    import subprocess

    def git(*args):
        try:
            done = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=4, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return done.stdout if done.returncode == 0 else None
    top = git("rev-parse", "--show-toplevel")
    if not top or os.path.realpath(top.strip()) != os.path.realpath(repo):
        return [f"{repo} is not the root of a git checkout"]
    remotes, branch, keys = git("remote", "-v"), (git("symbolic-ref", "--quiet", "--short", "HEAD") or "").strip(), git(
        "config", "--list", "--show-scope", "--name-only")
    if remotes is None or keys is None:
        return [f"git cannot read the remotes or the config of {repo}"]
    found = [(line.split() + [""])[:2] for line in remotes.splitlines() if line.strip()]
    wrong = sorted({f"{name} {url}" for name, url in found if not _canonical_remote(url)})
    odd = sorted({key for scope, _, key in (line.partition("\t") for line in keys.splitlines())
                  if scope in ("local", "worktree") and not RELEASE_CONFIG.fullmatch(key)})
    return ([] if any(name == "origin" for name, _ in found) else ["it has no origin remote"]) + (
        [f"its remotes lead elsewhere than github.com/{RELEASE_REPOSITORY}: {', '.join(wrong[:4])}"] if wrong else []) + (
        [] if branch == "main" else [f"it is on {branch or 'a detached HEAD'}, not main"]) + (
        [f"its own git config sets {', '.join(odd[:6])}, which may run a program or send git elsewhere"] if odd else [])


def _launcher(word: str, name: str) -> bool:
    """Whether a command's first word is the runtime's own launcher `name` in its protected bin/, by an absolute path the
    shell hands on as written (`~/` only at its start), as install wrote it for an interpreter it would still pin."""
    from synthesis import install
    target, python = paths.home() / "bin" / name, install.pinned(paths.home())
    word = os.path.expanduser("~") + word[1:] if word.startswith("~/") else word
    try:
        written = target.read_text(encoding="utf-8") == install.launcher(paths.home(), python, name)
    except OSError:
        written = False
    return (written and bool(python) and not install.interpreter_problems(python) and word[:1] == "/" and "~" not in word
            and os.path.realpath(word) == os.path.realpath(target))


def _release_tool(command: str, cwd: str, session: dict | None = None) -> dict:
    """The options of a command line that is exactly the release launcher install wrote, on the canonical checkout or
    naming a tag to install (above); {} for any other. Its paths are absolute, so no folder the command runs from moves
    them (A5), and a session it names is the one asking (A9)."""
    try:
        argv = shlex.split(command)
    except ValueError:
        argv = []
    if len(argv) == 3 and os.path.basename(argv[0]) in ("bash", "zsh", "sh") and argv[1] in ("-lc", "-c"):
        if not _system_shell(argv[0], cwd):
            return {}  # a program of the agent's named as a shell would carry the line (combined review round 1, C2)
        command = argv[2]  # Codex's shell tool hands the line to a shell, exactly as written (round 1, A7)
    line, release = command.strip(), os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    words, home = line.split(), os.path.expanduser("~")
    if not PLAIN_LINE.fullmatch(line) or os.path.basename(words[0]) != "synthesis-release" or os.path.realpath(
            paths.home() / "current") != release or not paths.inside(release, os.path.realpath(paths.home() / "releases")):
        return False  # a line a shell changes, another program, or this guard is not the protected runtime's

    def place(word: str, shell: bool) -> str:  # an absolute path as the shell hands it on: `~/` leads home only at a word's start
        word = home + word[1:] if shell and word.startswith("~/") else word
        return word if word[:1] == "/" and "~" not in word else ""
    if not _launcher(words[0], "synthesis-release"):
        return False  # not the launcher install wrote, for an interpreter it would still pin
    given, at = {}, 1
    while at < len(words):
        name, joined, value = words[at].partition("=")
        pattern = RELEASE_OPTIONS.get(name, "")
        if pattern == "" or name in given or (joined and pattern is None):
            return False  # an option it does not document, one given twice, or a switch given a value
        if pattern is not None and not joined:
            at += 1
            value = words[at] if at < len(words) else ""
        if pattern is not None and not re.fullmatch(pattern, place(value, not joined) if name == "--repo-root" else value):
            return False
        given[name], at = place(value, not joined) if name == "--repo-root" else value, at + 1
    if "--session" in given and given["--session"] != paths.session_id(session):
        return {}  # another session's id would take or drop that session's hold on the release train
    if "--install-only" in given:
        return given if "--tag" in given and "--repo-root" not in given else {}
    return given if "--tag" not in given and given.get("--repo-root") and not release_checkout(given["--repo-root"]) else {}


def _grant_release(given: dict, line: str) -> None:
    """The one install the release launcher's line may make with no code: of `v<version>`, the tag it names or the version
    its checkout's manifests carry, into this home, written for `install` to spend (review round 2 of 22.18, K1). A dry
    run installs nothing; a version that cannot be read is granted nothing, and that install waits for the code. The
    manifest is read as the guard reads any file it may not wait on (combined review round 1, C7a: a FIFO there)."""
    if "--dry-run" in given:
        return
    from synthesis import install
    version = given["--tag"][1:] if "--install-only" in given else ""
    if "--install-only" not in given:
        found = _regular(os.path.join(given["--repo-root"], ".claude-plugin", "plugin.json"), 64 * 1024)
        try:
            data = json.loads(found[0]) if found else {}
        except ValueError:
            data = {}
        version = str(data.get("version") or "") if isinstance(data, dict) else ""
    if re.fullmatch(r"\d+\.\d+\.\d+", version):
        install.grant_release(version, line)


def _sealed(path: str) -> bool:
    """No user can change what `path` names: as named and as resolved, it and every folder above it are owned by root and
    writable by neither this user nor its groups. The interpreter pin's test (install.interpreter_problems) without its
    rule that a path be its own real path, so a link the system put there counts (`/bin` on Linux) and a link of a
    user's, which can lead elsewhere once the line has passed, does not."""
    if not os.path.isabs(path) or os.path.normpath(path) != path:
        return False  # past a link, `..` is not where the system goes
    for spot in (path, os.path.realpath(path)):
        while True:
            try:
                if os.lstat(spot).st_uid or os.access(spot, os.W_OK):
                    return False
            except OSError:
                return False
            if spot == os.path.dirname(spot):
                break
            spot = os.path.dirname(spot)
    return True


def _system_shell(word: str, cwd: str) -> bool:
    """Whether the shell a wrapped launcher line names is one no user can write (combined review round 1, C2): named by a
    path, that file; named bare, the first of that name on the harness's own PATH (the hook's, less what the hook's
    launcher put first). One put ahead of it after the line has passed is open (crafted), as the guard does not see
    the harness look it up."""
    if "/" in word:
        found = os.path.join(cwd, os.path.expanduser(word))
        return os.path.isfile(found) and os.access(found, os.X_OK) and _sealed(found)
    from synthesis import install
    searched, git = os.environ.get("PATH", ""), install.pinned_git()
    for put in ([f"{os.path.dirname(git)}:{install.SAFE_PATH}"] if git else []) + [install.SAFE_PATH]:
        if searched == put or searched.startswith(put + ":"):
            searched = searched[len(put) + 1:]
            break
    for folder in (os.path.join(cwd, entry) for entry in searched.split(os.pathsep)):  # an empty entry is the command's own folder
        found = os.path.join(folder, word)
        if os.path.isfile(found) and os.access(found, os.X_OK):
            return _sealed(found)
    return False


def _release() -> str:
    """The release this guard runs from: `releases/<hash>/` under the synthesis home, a protected folder."""
    return os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def _shipped(path: str) -> bool:
    """A script of the plugin as it shipped: inside the release this guard runs from, whose every import resolves
    inside it. A copy anywhere else is never the plugin's own, whatever its bytes, since what lies around it is
    writable: the plugin's synthesis/ two folders up, the skill's root, a module planted beside it (the review of
    5.23.1, finding 1). Every skill runs the runtime's copy instead (`_runtime_copy`; the coordinator, 2026-11-15).
    The release tool and what it imports are the release's alone (2026-11-15): each is judged as any other script,
    inside the release too."""
    release = _release()
    return paths.inside(path, release) and not paths.spelled(os.path.relpath(paths.spelled(path), paths.spelled(release))).replace(
        os.sep, "/").startswith(tuple(map(paths.spelled, RELEASE_KIT)))


PLAIN_OPTIONS = _Pattern(r"-[BEIPSsqu]+")  # Python's options that only take away what it loads, or change no code it runs
SETTERS = frozenset({"export", "declare", "typeset", "local", "alias", "hash", "enable", "builtin", "source", ".", "function", "read",
                     "mapfile", "readarray", "autoload", "getopts", "unset", "let", "vared", "zparseopts", "select"})  # each sets one
STARTUP = _Pattern(r"PYTHON\w*|DYLD_\w*|LD_\w*|PATH|HOME|BASH_ENV|ENV|TMPDIR|path|fpath|manpath|cdpath|module_path")  # zsh ties the last five
DEFINES = _Pattern(r"(?:^|[\s;&|({])(?:function[ \t]+[^\s;&|()]|(?:functions|aliases|commands|builtins|path|fpath|manpath|cdpath|module_path)\["
                     r"|[^\s;&|()<>'\"=$]+[ \t]*\([ \t]*\)[ \t\n]*[{(])|\$\{\w+:{0,2}=")  # and a parameter expansion that assigns
MOVES_HOME = _Pattern(r"(?<![\w${])HOME\b(?!=)|\$\{HOME:{0,2}=")  # HOME given a value by anything but a HOME= the guard reads
USES_HOME = _Pattern(r"\$\{?HOME\b|(?<![\w$~./-])~(?=/|\s|$|[\"'])|(?:^|[;&|(]\s*)cd\s*(?:$|[;&|)])")


def _shell_fed(tokens: list) -> set:
    """The heredoc bodies of a line that a shell runs: each fed to a shell, `source`, `.` or `eval`, itself or further
    down its pipeline."""
    fed, pipeline = set(), []
    for item in [i for i in _simple(tokens) if i not in ("(", ")")] + [None]:
        if item is None or not item[3]:  # a pipeline ends where the next command reads no pipe
            if any({os.path.basename(next((w for w in words if w not in KEYWORDS and not re.match(r"[A-Za-z_]\w*=", w)), "")),
                    os.path.basename((_bare(list(words))[0] or [""])[0])} & {*SHELLS, "source", ".", "eval"} for words, _ in pipeline):
                fed |= {text for _, stdin in pipeline for text, _ in stdin}
            pipeline = []
        pipeline += [item[:2]] if item else []
    return fed


def _moves_home(text: str, top: bool = True) -> bool:
    """MOVES_HOME in what the shell runs: never in a comment, an array's values or the words a for or select loop walks,
    since a list of variable names gives none of them a value (2026-11-16: Homebrew's own `brew`, read since 22.21, waited
    on a comment naming HOME and on the names it keeps from the environment). A heredoc's body is input to the program it
    feeds: it counts where a shell runs it (`_shell_fed`) or inside a command substitution, whose output a command may
    run, and an unquoted body's own substitutions always run; and the words echo or printf only print (`echo "HOME:
    $HOME"`) give nothing a value but by `${HOME:=…}` or arithmetic (the integration review of 5.24.0: a note appended
    with `cat <<'EOF'` that showed a `for HOME in` loop waited). Text the parser cannot read is read whole."""
    try:
        tokens, loose = _lex(text), []  # loose: the substitutions in unquoted bodies no shell runs, which run all the same
        fed = _shell_fed(tokens) if top else None
        for kind, value, *rest in tokens:
            if kind == "in" and fed is not None and value not in fed and not rest[0]:
                _dquote(value, 0, loose, "")
    except (Unreadable, StopIteration, IndexError, RecursionError):
        return bool(MOVES_HOME.search(text))
    if any(_moves_home(s, False) for s in loose):
        return True
    walking, head, said = False, "", False  # said: past echo or printf (with no -v), whose words it only prints
    for at, (kind, value, *_) in enumerate(tokens):
        if kind == "op" or (kind == "w" and value == "do"):
            walking, head, said = False, "", False
        elif walking:
            continue
        elif kind == "w" and value == "in" and at >= 2 and tokens[at - 2][:2] in (("w", "for"), ("w", "select")) and (
                at == 2 or tokens[at - 3][0] == "op" or (tokens[at - 3][0] == "w" and tokens[at - 3][1] in KEYWORDS)):
            walking = True
        elif (kind == "sub" and _moves_home(value, False)) or (kind == "in" and (fed is None or value in fed) and MOVES_HOME.search(value)) or (
                kind == "w" and (not said or "${HOME" in value or "$((" in value) and MOVES_HOME.search(re.sub(r"^([A-Za-z_]\w*\+?=)\([\s\S]*", r"\1", value))):
            return True  # (an array's values cut)
        if kind == "w" and not head and value not in KEYWORDS and not re.match(r"[A-Za-z_]\w*\+?=", value):
            head, said = value, value in ("echo", "printf", "print")
        elif kind == "w" and said and value == "-v" and head != "echo":
            said = False  # printf -v NAME, zsh's print -v NAME: it gives NAME a value
    return False
SERVICE_WRITERS = frozenset(f"skills/synthesis-meeting-transcripts/optional-workspace-mcp/{name}" for name in (
    "install-autostart.sh", "uninstall-autostart.sh"))  # they write or load a LaunchAgent or a systemd unit (review round 2, R2-8)


SUBSCRIPTED = _Pattern(r"(?:^|(?<=[\s;&|({]))([A-Za-z_]\w*)\[[^\]\n]*\]\+?=")  # NAME[...]=, zsh's PATH[1,-1]= (round 3, N1)


GLOB_NAMES, GLOB_FOLDERS = 1024, 256  # what one pattern may name, and the folders read to match it: past either, its line waits


def _globbed(path: str, hidden: bool = False) -> list:
    """A path after the shell's own pattern expansion (`*`, `?`, `[...]`, and `**` as zsh reads it, every folder below):
    what it matches on the file system, as the copy and redirect checks read one, else the path as written (review round
    2, R2-3). Matched part by part with no recursion (A12: glob recursed past Python's limit on a JSON argument of 3,000
    slashes), each folder read through any link it is, as the shell follows one (review round 1 of 5.25.1: a pattern
    through a link the agent made wrote into approvals/); a leading dot only to a part that starts with one, unless
    `hidden`. One that names more than GLOB_NAMES paths, reads more than GLOB_FOLDERS folders or runs past the call's
    deadline is not matched: it is kept in `_CALL["unmatched"]`, and its line waits."""
    found, read = [os.sep if path.startswith(os.sep) else ""], 0
    parts = [part for part in path.split(os.sep) if part not in ("", ".")] if re.search(r"[*?\[]", path) else []
    try:
        for at, part in enumerate(parts):
            last, grown, queue = at == len(parts) - 1, [], list(found) if re.search(r"[*?\[]", part) else []
            if not queue:  # a literal part: the name, where it is there
                grown = [p for p in (os.path.join(f, part) for f in found) if (os.path.lexists(p) if last else os.path.isdir(p))]
            while queue:
                folder, read = queue.pop(0), read + 1
                if read > GLOB_FOLDERS or len(grown) > GLOB_NAMES or time.monotonic() > _CALL["until"]:
                    _CALL["unmatched"] = path
                    return [path]
                grown += [folder] if part == "**" and not last else []  # zero folders or more
                try:
                    names = sorted(os.listdir(folder or "."))
                except OSError:
                    continue
                for name in (n for n in names if (hidden or n[:1] != "." or part[:1] == ".") and fnmatch.fnmatchcase(n, part.replace("**", "*"))):
                    spot = os.path.join(folder, name)
                    queue += [spot] if part == "**" and os.path.isdir(spot) else []
                    grown += [spot] if (last or os.path.isdir(spot)) and not (part == "**" and not last) else []
            if len(grown) > GLOB_NAMES:
                _CALL["unmatched"] = path
                return [path]
            found = list(dict.fromkeys(grown))
            if not found:
                return [path]
    except re.error:  # a range Python 3.9 cannot compile (`[t-f]`), which matches nothing in the shell either
        return [path]
    return found if parts else [path]


def _shared(path: str, roots: list) -> str:
    """The file in a protected folder that `path` is too (a hard link), else ''; a search past its second is taken to have
    found one (review round 2, R2-4: a Write through a link rewrote the release in place)."""
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return ""
    if st.st_nlink < 2 or st.st_mode & 0o170000 != 0o100000:
        return ""
    until = time.monotonic() + 1.0
    for root in roots:
        for top, _, names in os.walk(root):
            for name in names:
                try:
                    if (lambda o: (o.st_ino, o.st_dev) == (st.st_ino, st.st_dev))(os.lstat(os.path.join(top, name))):
                        return os.path.join(top, name)
                except OSError:
                    continue
            if time.monotonic() > until:
                return f"a file under {root} (the search for this file's other names ran out of time)"
    return ""


def _follows(code: str, where: str, args: list, env: dict, raw: list, linked: list) -> str:
    """A protected folder that a configuration file a script's text names (`.agents/<name>`, `.claude/<name>`) names, in
    the folder it runs in or one above it, or above a folder or workspace its words name: a script of the release writes
    where such a file says (the meeting fetcher's archive), so the guard reads it as it reads the line; else ''."""
    names = set(re.findall(r"\.(?:agents|claude)/([\w.-]+\.(?:ya?ml|json|toml))", code))
    root = os.environ.get("SYNTHESIS_WORKSPACES") or os.path.join(os.path.expanduser("~"), "workspaces")
    starts = [where] + [p for a, b in zip(args, args[1:] + [""]) for p in (
        os.path.join(where, os.path.expanduser(a)), os.path.join(root, b) if a == "--workspace" else "") if p and os.path.isdir(p)]
    seen, found = set(), []
    for at in (os.path.realpath(s) for s in starts) if names else ():
        while at not in seen and len(seen) < 64:
            seen.add(at)
            found += [p for n in sorted(names) for p in (os.path.join(at, ".agents", n), os.path.join(at, ".claude", n)) if os.path.isfile(p)]
            at = os.path.dirname(at)
    for path in found:
        text = (_regular(path, 1 << 16) or (b"",))[0].decode("utf-8", "replace")
        named = _spells([text], ["", *re.findall(r"(?:~|\$HOME|/)[^\s\"',\]#]*", text)], where, env, raw, linked)
        if named:
            return f"{path}, which names {named}"
    return ""


def _plainly(words: list, where: str, text: str, found: list, given: list, asks: bool = False) -> str:
    """'' when a script runs as the plain word of its interpreter runs it: that word with no path, no wrapper or
    assignment in front of it, handed on by no other program, with no option but Python's that only take away what it
    loads; on a line that defines no function or alias, reads no file into the shell, exports nothing and gives no value
    to a variable in the environment or one that moves where a program loads from. Else what the line does instead,
    which may run or load something other than the release's own code (the review of 5.23.1, finding 4). A help request
    (`asks`) may load the user's own site folder (A10)."""
    head = os.path.basename(words[0])
    interpreter = bool(SCRIPT.match(head) or UNREAD.match(head)) or head in SHELLS
    kind, at, _ = _program(words) if interpreter else ("file", 0, "")
    python = head.startswith(("python", "pypy"))
    if getattr(words, "wrapped", True) or isinstance(where, Quoted) or (interpreter and "/" in words[0]) or kind != "file" or words[at:at + 1] == ["-m"] or (
            words[1:at] and not (python and all(PLAIN_OPTIONS.fullmatch(w) for w in words[1:at]))):
        return "runs it through more than its interpreter's plain word (a path to it, a wrapper, an option or another program)"
    if python and not asks and not re.search(r"[sSI]", "".join(w[1:] for w in words[1:at])):
        return "runs Python without -s, -S or -I, so a usercustomize.py or a .pth file in the user's own site folder loads into it"
    upper = {name.upper() for name in os.environ}
    if DEFINES.search(text) or any(n.upper() in upper or STARTUP.fullmatch(n.upper()) or STARTUP.fullmatch(n.lower()) for n in (
            m[1] for m in [*given, *LOOPED.finditer(text), *SUBSCRIPTED.finditer(text)])) or any(
            os.path.basename(w[0]) in SETTERS or (w[0] == "set" and any(re.fullmatch(r"-\w*a\w*|allexport", x) for x in w[1:])) or (
                w[0] in ("printf", "print") and any(x[:2] == "-v" for x in w[1:])) for w, _ in found):
        return "gives it an environment of its own (a value for a variable it may read, a function, an alias or a file read into the shell)"
    return ""


def _runtime_copy(path: str) -> str:
    """The runtime's own copy of the script a copy outside the release stands for: the file at the same place under
    its last `skills/` folder, spelled through the synthesis home's `current` where that leads to this release; ''
    when the runtime carries none."""
    parts = path.split(os.sep)
    rel = os.path.join(*parts[len(parts) - 1 - parts[::-1].index("skills"):]) if "skills" in parts[:-1] else ""
    stable, release = str(paths.home() / "current"), _release()
    return os.path.join(stable if _real(stable) == release else release, rel) if rel and os.path.isfile(os.path.join(release, rel)) else ""


# A help request (A10, 2026-11-18: Codex's `python3 <its plugin copy>/.../context_doctor.py --help` was held as a change of
# every setting the guard has). A script the runtime carries, asked by the interpreter's plain word for `--help` or `-h`
# alone, prints its usage and makes none of its decisions, so it needs no -s: what the user's own site folder loads into
# it loads into every Python run the guard lets through. A test runs each such script both ways in a home of its own and
# holds it to its usage, writing and starting nothing. These answer none: they read a config or their input first, or
# are no script.
NO_HELP = frozenset(f"skills/{name}.py" for name in (
    *(f"synthesis-inbox-cleanup/scripts/{n}" for n in ("_lib", "icloud_apply", "icloud_archive_senders", "icloud_catchall_google_purge",
                                                         "icloud_census", "icloud_inspect_senders", "icloud_plan", "icloud_tail", "sanitize")),
    "synthesis-local-messaging/scripts/os_sandbox", "synthesis-bitbucket/scripts/pr_queue"))


def _answers_help(path: str) -> bool:
    """Whether the runtime's own copy of a script (itself, or the one `_runtime_copy` names) answers a help request: a
    Python script of a skill the runtime carries, never the release kit's, and none of NO_HELP."""
    mine = _real(path if _shipped(path) else _runtime_copy(path) or os.devnull)
    rel = os.path.relpath(paths.spelled(mine), paths.spelled(_release())).replace(os.sep, "/")
    return _shipped(mine) and rel.startswith("skills/") and rel.endswith(".py") and rel not in NO_HELP


def _unread(words: list, where: str, written: set, line: str, bodies: dict | None = None) -> tuple:
    """(the program a command runs that the guard cannot prove only reads, the text of the script file it runs, whether
    its words carry program text, the file of a module run with -m from the folder that holds it), or ("", "", False,
    "") for a known reader: a program on the READERS list with none of its own options that write or run, git with a
    read subcommand and none of its writing or running options, find (each command it runs is judged as one, what it
    removes where it lands), a hex dump with one file, plutil or defaults in a form that only prints, an awk or sed
    program read with certainty that writes nothing and runs nothing, a shell's script on the line or its input (each
    command is judged). Python is named whatever its program, which its reader proves or not where it is read. Any
    other program is named, wherever it sits (review of 5.22.1: a list of the programs that write never ends). A script
    file the same line writes is read as the line, and one `cat` writes from a heredoc as that heredoc's body (review round 1
    of 22.22: the script it is, so its reach of synthesis's code is judged as a file's would be)."""
    head = os.path.basename(words[0])

    def code(name: str) -> str:
        path = _real(os.path.join(where, os.path.expanduser(name)))
        return "" if not name else (bodies or {}).get(path) or (line if path in written else _code_of(path))

    def files() -> str:  # the program files awk and sed are given with -f
        return "\n".join(code(w.split("=", 1)[1] if w.startswith("--") else after) for w, after in zip(words, words[1:] + [""])
                         if w in ("-f", "--file") or w.startswith("--file="))
    kind, at, name = _program(words) if SCRIPT.match(head) or UNREAD.match(head) or head in SHELLS or head in (".", "source") else ("", 0, "")
    if SCRIPT.match(head) and head.startswith("python"):
        module, operands = words[at:at + 1] == ["-m"], [w for w in words[at + 2:] if w[:1] != "-"]  # json.tool's second is its output
        free = module and (_isolated(words) or not (PYTHON_ENV.search(line) or _stand_in("", where, name))) and (
            name.split(".")[0] == "synthesis" or (name == "json.tool" and len(operands) <= 1))
        mine = _module_file(name, "" if _isolated(words) else os.path.realpath(where)) if module and not free else ""
        return ("", "", False, "") if free else (head, code(mine or name) if mine or (kind == "file" and not module) else "", True, mine)
    if head in SHELLS or head in (".", "source"):
        inline, reads, _ = _shell_input(words)
        return ("", "", False, "") if inline is not None or reads or (head in SHELLS and _no_exec(words[1:at])) or (
            kind == "file" and _runs_at_start(name, where)) else (head, code(name), True, "")
    if words[0][:1] in ("$", "`"):  # run from a folder this cannot read (`$X/cat`, `~-/plutil`): known by no name it takes
        return head, "", False, ""
    if head in AWKS:
        return ("", "", False, "") if _awk_reads(words) else (head, files(), True, "")
    if head in ("sed", "gsed"):
        scripts = _sed_scripts(words)
        return ("", "", False, "") if scripts is not None and not any(map(_sed_writes, scripts)) else (head, files(), True, "")
    if UNREAD.match(head) or head in EDITORS:
        return head, code(name) if kind == "file" else "", True, ""
    if head == "git" or head in READERS:
        known = _git_reads(words) if head == "git" else not any(re.fullmatch(READER_WRITES.get(head, "(?!)"), w) for w in words[1:])
        return ("", "", False, "") if known else (head, "", False, "")
    if head in ("find", "eval") or (head == "xxd" and len([w for w in words[1:] if w[:1] != "-"]) <= 1) or _plist_reads(words):
        return "", "", False, ""
    if head == "open":  # it runs a script it is handed (in Terminal): what it opens is read as one (finding 5)
        return head, "\n".join(code(w) for w in words[1:] if w[:1] != "-"), True, ""
    return head, code(words[0]) if "/" in words[0] else "", "/" in words[0], ""  # a program run by its path is a script or one unread


# A Python script file, or a module run with -m from the folder that holds it, is judged by what its text shows, with
# the modules of its own it imports: it waits only when the command or that text names a protected folder and that text
# holds a write or a run the reader recognizes that may land in one (the coordinator, 2026-11-14: a full proof of every
# expression held about 3,700 commands of the 30-day replay a month). Each is read whole up to TEXT_LIMIT, OWN_MODULES of
# them a script, inside the call's time; past any, it waits.
TEXT_LIMIT, OWN_MODULES = 4 << 20, 64


def _found_elsewhere(name: str, first: str, installed: bool = False, portion: bool = False) -> bool:
    """A module Python finds somewhere other than `first`: built in, or on the module path this guard runs with. With
    `installed`, only in Python's own installation (its standard library and site-packages), as a program the line runs
    finds it, not in the folders this process was started from or a test runner adds (review round 3 of 22.21: the suite,
    run whole, found a checkout's top-level folders there); with `portion`, for a folder with no `__init__.py`, which
    hides no module and only joins a namespace package, only such a package."""
    import importlib.machinery
    import site
    import sys
    import sysconfig
    homes = [os.path.realpath(p) for p in {sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix}] if installed else []
    places = [p for p in sys.path if p and (not installed or any(paths.inside(os.path.realpath(p), h) for h in homes))] + ([
        sysconfig.get_paths().get(k, "") for k in ("stdlib", "platstdlib", "purelib", "platlib")] + [site.getusersitepackages()] if installed else [])
    try:
        spec = None if name in sys.builtin_module_names else importlib.machinery.PathFinder.find_spec(name, [
            p for p in places if p and os.path.realpath(p) != first])
        return name in sys.builtin_module_names or (spec is not None and (not portion or spec.origin in (None, "namespace")))
    except (ImportError, ValueError, OSError):
        return True  # it cannot be told: a file in `first` named so may stand in for it


def _imports(text: str) -> list:
    """(dots, module, names) for each import a program's syntax holds: `import a.b` is (0, "a.b", ()), `from .x import
    y` is (1, "x", ("y",)), and a module loaded by the name it is written with, `importlib.import_module("a")` or
    `__import__("a")`, as `import a` (review round 4 of 5.23.1's approval fix); none for a program that cannot be
    parsed, which its reader judges."""
    import ast
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    found = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            found += [(0, a.name, ()) for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            found.append((n.level, n.module or "", tuple(a.name for a in n.names)))
        elif isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) in ("import_module", "__import__") and n.args and isinstance(
                n.args[0], ast.Constant) and isinstance(n.args[0].value, str) and n.args[0].value[:1] not in (".", ""):
            found.append((0, n.args[0].value, ()))
    return found


def _module_file(name: str, first: str) -> str:
    """The file `python -m name` runs when `first`, the folder it starts from, holds the module, as Python finds it
    there first (a package's __main__.py, else the module's own file); '' for one found anywhere else, whose first file
    is not the program it runs (pip's and pytest's hand everything on) and need not be this Python's."""
    parts, spot = name.split("."), first
    if not first or not all(re.fullmatch(r"\w+", part) for part in parts):
        return ""
    for i, part in enumerate(parts):
        spot, last = os.path.join(spot, part), i == len(parts) - 1
        if last and (os.path.isfile(os.path.join(spot, "__init__.py")) or not os.path.lexists(spot + ".py")):
            return os.path.join(spot, "__main__.py") if os.path.isfile(os.path.join(spot, "__main__.py")) else ""
        if last:
            return spot + ".py"
        if not os.path.isdir(spot):
            return ""
    return ""


def _python_files(path: str, text: str, first: str, module: str = "") -> tuple:
    """(the script and each module of its own it imports, as (file, text): a file or a package in `first`, the folder
    Python looks in first, named like no module found elsewhere, or one a package names relative to itself, and theirs
    in turn, with the packages that hold a module run with -m; the module a file in `first` could stand in for, being
    found elsewhere too, or ''; why not all of them could be read, or ''). `first` is '' when Python is isolated."""
    key = (_CALL["ran"].get(path, path), first, module)
    if key in _CALL["files"]:
        return _CALL["files"][key]
    lead = module.split(".")[0]
    files, seen, queue, stand, missed = [], {path}, [(path, text)], lead if lead and _found_elsewhere(lead, first) else "", ""
    held = os.path.dirname(path) if module else ""
    while held and paths.inside(held, first) and held != first:  # the packages that hold a module run with -m run first
        init = os.path.join(held, "__init__.py")
        if os.path.isfile(init):
            seen.add(os.path.realpath(init))
            queue.append((init, _code_of(init)))
        held = os.path.dirname(held)
    while queue and not missed:
        at, body = queue.pop(0)
        if len(body) > TEXT_LIMIT:
            missed = f"is larger than the {TEXT_LIMIT >> 20} MB this guard reads" + (f" ({at})" if at != path else "")
            break
        files.append((at, body))
        for dots, name, names in _imports(body):
            top = name.split(".")[0]
            regular = bool(first) and (os.path.lexists(os.path.join(first, top + ".py")) or os.path.lexists(os.path.join(first, top, "__init__.py")))
            if not dots and not (regular or (first and os.path.isdir(os.path.join(first, top)))):
                continue  # found elsewhere, or nowhere: not the script's own
            if not dots and _found_elsewhere(top, first):
                stand = stand or (top if regular else "")  # a file of its own named like a module found elsewhere stands in for it
                continue
            base = first if not dots else os.path.dirname(at) if dots == 1 else os.path.normpath(os.path.join(os.path.dirname(at), *[".."] * (dots - 1)))
            parts = [p for p in name.split(".") if p]
            heads = [os.path.join(base, *parts[:i]) for i in range(1, len(parts) + 1)]
            for spot in heads + [os.path.join(heads[-1] if heads else base, n) for n in names if n != "*"]:
                for file in (spot + ".py", os.path.join(spot, "__init__.py")):
                    if os.path.realpath(file) in seen or not os.path.lexists(file):
                        continue
                    seen.add(os.path.realpath(file))
                    code = _code_of(file) if os.path.isfile(file) else ""
                    if len(seen) > OWN_MODULES or time.monotonic() > _CALL["until"]:
                        missed = "imports more modules of its own than this guard reads in its time"
                    elif not code and (not os.path.isfile(file) or os.path.getsize(file)):
                        missed = f"imports {file}, which this guard cannot read"
                    queue.append((file, code))
    _CALL["files"][key] = (files, stand, missed)
    return _CALL["files"][key]


def _shows(files: list, words: list, where: str, names: list, raw: list, env: dict, config: dict | None) -> str:
    """'' when no text among a Python script file and its own modules holds a write or a run its reader recognizes that
    may land in a protected folder: a program with no such write passes though the reader cannot place every expression
    it holds. Else what one holds. A module of its own is judged by any such write it holds, since what its functions
    are handed comes from another file, which the reader does not follow there. Read once a call; past PROOFS_A_CALL
    scripts or the call's deadline, it is not read (finding 12). None is refused on this reading."""
    at = _program(words)[1]
    argv = words[at + (words[at:at + 1] == ["-m"]):]  # what Python hands it: its own file first, then the words after it
    key = (tuple(_CALL["ran"].get(os.path.realpath(f), f) for f, _ in files), tuple(argv), where, tuple(names), tuple(raw))  # a proof holds for its folders
    if key not in _CALL["proofs"]:
        if sum(k[-1] == key[-1] for k in _CALL["proofs"]) >= PROOFS_A_CALL:  # each set of protected folders reads as many
            return "is one script more than this guard reads in one call"
        _CALL["proofs"][key] = ""
        for file, text in files:
            reach = _synthesis_reach(text)  # synthesis's own paths spelled out where it can be
            try:
                hit, wrote = _python_writes(reach[2] or text, names, [os.path.realpath(r) for r in raw], where, argv, dict(env, PWD=where), config,
                                            _CALL["until"]) if text.strip() else (False, False)
            except RecursionError:
                hit, wrote = None, None
            except TimeoutError:
                hit, wrote = None, "late"
            at, hit = ("", hit) if file == files[0][0] else (f" ({file})", hit if hit is not False else bool(wrote))
            hit = hit if hit is not False or reach[0] != "places" or reach[2] else bool(wrote)  # where those paths lead, unspelled
            _CALL["proofs"][key] = "" if hit is False else (
                f"starts a command that {hit}{at}" if isinstance(hit, Unproven) else f"starts a command this guard refuses{at}" if isinstance(hit, str)
                else f"holds a write or a run that may land in a protected folder{at}" if hit
                else f"is more than this guard could read in its time{at}" if wrote == "late"
                else f"holds code its reader cannot follow (a name it builds, a call handed on){at}" if wrote else f"cannot be read as Python{at}")
            if _CALL["proofs"][key]:
                break
    return _CALL["proofs"][key]


def _synthesis_own(module: str, name: str) -> bool:
    """Whether a module of synthesis (its __init__ for the package's own names) does not only import `name`: a name it
    imports (`paths.os`) leads where the reader does not follow; one it makes itself, or no longer has, does not. A
    module that cannot be read imports everything."""
    import ast
    if module not in SYNTHESIS_DEFS:
        try:
            tree = ast.parse(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), module + ".py"), encoding="utf-8").read())
            SYNTHESIS_DEFS[module] = {(a.asname or a.name).split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        except (OSError, SyntaxError, ValueError):
            SYNTHESIS_DEFS[module] = None
    return SYNTHESIS_DEFS[module] is not None and name not in SYNTHESIS_DEFS[module]


def _ancestors(parents: dict, node) -> list:
    """The nodes that hold a node, nearest first."""
    found = []
    while id(node) in parents:
        node = parents[id(node)]
        found.append(node)
    return found


def _synthesis_reach(text: str) -> tuple:
    """("", "", None) for a program that imports none of synthesis's code, or uses it only by name to read; else (how,
    why, text): ("names", ...) for one that names one of SYNTHESIS_WRITES, under any name it imports it by, even
    uncalled; ("follows", ...) for one that reaches it in a way its reader cannot follow: getattr, vars() or __dict__
    on it, a module handed on rather than used, a name its module only imports, a name or code it builds, every name
    at once; ("places", ...) for one that reaches a protected folder through synthesis's own paths, with its text
    where each such call is spelled out as the folder it returns, or None where one cannot be (the coordinator,
    2026-11-14: waiting on every import stopped every probe and review script, and every skill script outside the
    runtime that uses synthesis's code to read, about 1,300 commands a month). A function the source shows never
    writes reads, whoever calls it."""
    import ast
    import warnings
    loaded = [m[1] for m in SYNTHESIS_LOADED.finditer(text)]  # "open" for a file only opened, which runs only by exec or eval
    if not (SYNTHESIS_IMPORT.search(text) or loaded):
        return "", "", None
    runs = ("exec", "eval") if all(loaded) and not SYNTHESIS_IMPORT.search(text) else ("exec", "eval", "compile", "globals", "locals")
    unfollowed = "reaches synthesis's own code in a way its reader cannot follow ({})"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return "follows", unfollowed.format("its syntax cannot be read"), None
    bound = {}  # each name the program imports synthesis's code under: what of it that name is
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            bound.update({a.asname or "synthesis": a.name if a.asname else "synthesis" for a in n.names if a.name.split(".")[0] == "synthesis"})
        elif isinstance(n, ast.ImportFrom) and not n.level and (n.module or "").split(".")[0] == "synthesis":
            if any(a.name == "*" for a in n.names):
                return "follows", unfollowed.format("every name of it at once"), None
            bound.update({a.asname or a.name: f"{n.module}.{a.name}" for a in n.names})
    parents = {id(c): p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}

    def spelt(node) -> str:  # what of synthesis a name, or a chain of attributes from one, spells
        return bound.get(node.id, "") if isinstance(node, ast.Name) else (
            f"{spelt(node.value)}.{node.attr}" if spelt(node.value) else "") if isinstance(node, ast.Attribute) else ""
    places, spots, coarse = "", [], False  # a protected folder it reaches through synthesis's own paths; each call that spells one
    for n in ast.walk(tree):
        label = (n.func.id if isinstance(n.func, ast.Name) else "") if isinstance(n, ast.Call) else ""
        called = (getattr(n.func, "attr", "") or label) if isinstance(n, ast.Call) else ""
        said = n.args[0].value if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str) else None
        if label in runs or called in ("run_path", "run_module") or (
                called in ("import_module", "__import__") and (said is None or said.split(".")[0] == "synthesis")) or (
                isinstance(n, ast.Attribute) and n.attr == "modules" and isinstance(parents.get(id(n)), ast.Subscript)) or (
                called in ("spec_from_file_location", "SourceFileLoader", "load_source") and any(  # a file of synthesis's, loaded
                    isinstance(c, ast.Constant) and re.search(r"(?:^|/)synthesis(?:/|$)", str(c.value)) for a in n.args for c in ast.walk(a))):
            return "follows", unfollowed.format("code or a name it builds"), None
        whole = spelt(n) if isinstance(n, (ast.Name, ast.Attribute)) and isinstance(n.ctx, ast.Load) else ""
        if not whole:
            continue
        parts, up = whole.split("."), parents.get(id(n))
        if ".".join(parts[1:3]) in SYNTHESIS_WRITES:
            runtime = parts[1] == "install" or ".".join(parts[1:3]) in ("cli.cmd_install", "cli.cmd_uninstall")
            return "names", f"names synthesis's `{'.'.join(parts[1:3])}`, which " + (
                "installs, removes or rewrites the runtime the guard runs" if runtime else "writes its state, approvals, windows, board or archive"), None
        if ".".join(parts[1:3]) in SYNTHESIS_PLACES:
            places = places or "reaches a protected folder through synthesis's own `" + ".".join(parts[1:3]) + "`"
            plain = isinstance(up, ast.Call) and up.func is n and not up.keywords and len(up.args) == (parts[2] == "_dir") and len(parts) == 3 and not any(
                isinstance(p, ast.JoinedStr) for p in _ancestors(parents, up))  # inside an f-string a call's place is not to be trusted
            spots, coarse = spots + [(up, parts[1], parts[2])] * plain, coarse or not plain or parts[2] in (
                "old_board", "transcript_roots", "desktop_agent_roots", "line_allowances", "_spends_file", "_batch_file", "_window_file",
                "_requests_file", "_ticket_file", "old_approvals", "old_line_allowances", "harness_settings", "_closed_file", "claude_homes", "claude_dirs", "homes_kept", "homes_unread")
        module = len(parts) > 1 and os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), parts[1] + ".py"))
        if (len(parts) > 2 and module and not _synthesis_own(parts[1], parts[2])) or (len(parts) == 2 and not module and not _synthesis_own("__init__", parts[1])):
            return "follows", unfollowed.format(f"`{'.'.join(parts[1:3])}`, a name its module imports"), None
        if isinstance(up, ast.Attribute) and up.value is n:  # a longer chain: judged at its end, unless it opens the object
            if up.attr in ("__dict__", "__getattribute__", "__getattr__", "__setattr__", "__call__"):
                return "follows", unfollowed.format(f"its {up.attr}"), None
            continue
        name = up.args[1].value if isinstance(up, ast.Call) and getattr(up.func, "id", "") == "getattr" and up.args[:1] == [n] and len(up.args) > 1 and isinstance(
            up.args[1], ast.Constant) and isinstance(up.args[1].value, str) and len(parts) == 2 and module else ""
        if name:  # getattr with the name written out is that name (review round 3 of 22.21); one built at run time is not followed
            if f"{parts[1]}.{name}" in SYNTHESIS_WRITES:
                return "names", f"names synthesis's `{parts[1]}.{name}`, which writes its state, approvals, windows, board or archive", None
            if not _synthesis_own(parts[1], name):
                return "follows", unfollowed.format(f"`{parts[1]}.{name}`, a name its module imports"), None
            continue
        if isinstance(up, ast.Call) and up.func is not n and getattr(up.func, "id", "") in ("getattr", "setattr", "delattr", "vars") and up.args[:1] == [n]:
            return "follows", unfollowed.format(f"{up.func.id}() on it"), None
        shown = isinstance(up, ast.Call) and up.func is not n and (getattr(up.func, "id", "") in ("print", "repr", "str", "type", "id", "hash", "dir") or (
            getattr(up.func, "attr", "") in ("getsource", "getsourcefile", "getfile", "getdoc") and getattr(up.func.value, "id", "") == "inspect"))  # its text, not its code
        if (len(parts) == 1 or (len(parts) == 2 and module)) and not (isinstance(up, ast.Call) and up.func is n) and not shown and not (
                isinstance(up, (ast.If, ast.IfExp, ast.While, ast.Assert)) and up.test is n) and not isinstance(up, (ast.BoolOp, ast.UnaryOp, ast.Compare)):
            return "follows", unfollowed.format(f"the module `{'.'.join(parts)}` handed on"), None  # a function of its own that writes is named above
    if not places:
        return "", "", None
    if coarse:  # where it leads cannot be put in its place: any write it holds may go there
        return "places", places, None
    data, starts = text.encode("utf-8"), [0]
    for line in data.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    for call, module, name in sorted(spots, key=lambda spot: (spot[0].lineno, spot[0].col_offset), reverse=True):  # each spelled out, as the reader reads one
        root = paths.sessions() if (module, name) == ("sessions", "root") else paths.approvals() if name == "_dir" else getattr(paths, name)()
        arg = ast.get_source_segment(text, call.args[0]) if call.args else ""
        put = (f"({str(root)!r} + '/' + ({arg}))" if arg else repr(str(root))).encode("utf-8")
        start, end = starts[call.lineno - 1] + call.col_offset, starts[call.end_lineno - 1] + call.end_col_offset
        if not data[start:end].decode("utf-8", "replace").rstrip().endswith(")") or name.encode() not in data[start:end]:
            return "places", places, None  # where the call stands could not be read with certainty
        data = data[:start] + put + data[end:]
    try:
        ast.parse(data.decode("utf-8"))
    except (SyntaxError, ValueError):
        return "places", places, None
    return "places", places, data.decode("utf-8")


PYTEST_VALUES = frozenset({"-k", "-m", "-p", "-c", "-o", "-n", "-W", "--rootdir", "--confcutdir", "--basetemp", "--deselect", "--ignore",
                           "--ignore-glob", "--maxfail", "--tb", "--junitxml", "--import-mode", "--durations", "--timeout"})  # options taking a value
TEMPORARY = frozenset({"tmp_path", "tmp_path_factory", "tmpdir", "tmpdir_factory"})


def _release_script(path: str) -> bool:
    """A shell script that is the release's own, trusted as before (22.21): inside the synthesis home's bin, current or
    releases, which only its installer writes (the CLI's launcher, reached by any link, among them), or a script of the
    release this guard runs from. The launcher names the runtime it runs and the pinned interpreter (22.8), so one
    anywhere else is read as what it runs (review round 1 of 22.21, finding 2)."""
    return _shipped(path) or any(paths.inside(path, _real(str(paths.home() / n))) for n in ("bin", "current", "releases"))


def _isolates_home(text: str, autouse: bool = True) -> bool:
    """Whether a conftest puts the synthesis home at a temporary path for every test: an autouse fixture that sets
    SYNTHESIS_HOME (or HOME, which it falls back on) from the test's own temporary folder, as synthesis's own conftests
    do; with `autouse` False, a test file's own such fixture, when it is autouse or every test in the file requests it.
    Read in the code, not taken from where the file sits (a copy isolates the tests beside it the same way). Nothing that
    runs as the file loads counts: that runs before any fixture (review round 1 of 22.21, finding 1)."""
    import ast
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    fixtures = {}  # each fixture that sets the home from a temporary folder: whether it is autouse
    for f in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
        marks = [d for d in f.decorator_list if "fixture" in (getattr(getattr(d, "func", d), "attr", "") or getattr(getattr(d, "func", d), "id", ""))]
        values = {t.id: n.value for n in ast.walk(f) if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
        for c in (n for n in ast.walk(f) if marks and isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "setenv" and n.args[:1]
                  and getattr(n.args[0], "value", None) in ("SYNTHESIS_HOME", "HOME")):
            names = {x.id for a in c.args[1:2] for x in ast.walk(a) if isinstance(x, ast.Name)}
            if (names | {x.id for name in names if name in values for x in ast.walk(values[name]) if isinstance(x, ast.Name)}) & TEMPORARY:
                fixtures[f.name] = any(k.arg == "autouse" and getattr(k.value, "value", None) is True for d in marks for k in getattr(d, "keywords", []))
    tests = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name.startswith("test")] + [
        m for c in tree.body if isinstance(c, ast.ClassDef) and c.name.startswith("Test") for m in c.body if isinstance(m, ast.FunctionDef) and m.name.startswith("test")]
    return any(fixtures.values()) or (not autouse and bool(fixtures) and bool(tests) and all(
        any(a.arg in fixtures for a in t.args.args + t.args.kwonlyargs) for t in tests))


XUNIT = frozenset({"setup_module", "teardown_module", "setUpModule", "tearDownModule", "setup_class", "teardown_class", "setUpClass",
                   "tearDownClass", "setup_function", "teardown_function", "setup_method", "teardown_method", "setup", "teardown"})


def _writers_named(text: str) -> set:
    """Each of synthesis's writers a program names, under whatever name it imports synthesis's code by (`import
    synthesis.sends as s`, a function imported under another name), and through `getattr(module, '<name written out>')`,
    as the reader of a script spells them (review round 2 of 22.21); a name built at run time is not read."""
    import ast
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return set()
    bound = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            bound.update({a.asname or "synthesis": a.name if a.asname else "synthesis" for a in n.names if a.name.split(".")[0] == "synthesis"})
        elif isinstance(n, ast.ImportFrom) and not n.level and (n.module or "").split(".")[0] == "synthesis":
            bound.update({a.asname or a.name: f"{n.module}.{a.name}" for a in n.names})

    def spelt(node) -> str:
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "getattr" and len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
            return f"{spelt(node.args[0])}.{node.args[1].value}" if spelt(node.args[0]) else ""
        return bound.get(node.id, "") if isinstance(node, ast.Name) else (f"{spelt(node.value)}.{node.attr}" if spelt(node.value) else "") if isinstance(
            node, ast.Attribute) else ""
    return {w for n in ast.walk(tree) for w in [".".join(spelt(n).split(".")[1:3])] if w in SYNTHESIS_WRITES}


def _outside_tests(text: str) -> bool:
    """Whether what a test module or a conftest runs outside its tests reaches synthesis's code: a writer named, a path
    of synthesis's taken (`STATE = paths.state()`, written through later), or synthesis loaded another way. That is its
    top level and its class bodies, decorators and defaults included, with the file's own functions they call; xunit
    setup and teardown; pytest's hooks; and fixtures scoped wider than a function. Only a test, and the function-scoped
    fixtures it uses, run under the fixture that isolates the home (review rounds 1 and 2 of 22.21)."""
    import ast
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    bodies, own = {id(f): f.body for f in functions}, {f.name for f in tree.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
    fixture = {id(f) for f in functions for d in f.decorator_list if "fixture" in (getattr(getattr(d, "func", d), "attr", "") or getattr(getattr(d, "func", d), "id", ""))}
    keep = {id(f) for f in functions if (f.name in XUNIT and id(f) not in fixture) or f.name.startswith("pytest_") or any(  # a fixture by its scope
        k.arg == "scope" and getattr(k.value, "value", "") != "function" for d in f.decorator_list for k in getattr(d, "keywords", []))}
    while True:  # the file's own functions that code outside its tests calls run there too
        for f in functions:
            f.body = bodies[id(f)] if id(f) in keep else [ast.Pass()]
        called = {c.func.id for c in ast.walk(tree) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in own}
        more = {id(f) for f in functions if f.name in called and f in tree.body} - keep
        if not more:
            break
        keep |= more
    top = ast.unparse(tree)
    return bool(_writers_named(top)) or _synthesis_reach(top)[0] in ("names", "places") or bool(_synthesis_loads([top], [], "/"))


HOMES = {"SYNTHESIS_HOME": ".synthesis/v5", "CLAUDE_CONFIG_DIR": ".claude", "CODEX_HOME": ".codex", "XDG_DATA_HOME": ".local/share",
         "SYNTHESIS_CLAUDE_DESKTOP_DIR": "Library/Application Support/Claude"}  # where synthesis finds each protected place, else under HOME
PYTEST_ASKS = frozenset({"--version", "-V", "--help", "-h"})  # pytest only reports itself: no test file is collected
PYTEST_INIS = ("pytest.ini", ".pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg")  # where a testpaths setting may say where it starts


def _homes_apart(given, where: str, raw: list, command: str) -> bool:
    """Whether a command's own words in front of its program (assignments, and env with -i or -u) put HOME and each folder
    synthesis finds a protected place under (HOMES, else under HOME) at absolute paths apart from every protected folder:
    none inside one, none holding one. A program it starts then reaches only folders of its own, as under a conftest that
    isolates the home (the integration review of 5.24.0, finding 4: a full-suite run with every home on its line waited
    while the guard read every test file). Any other word there proves nothing, nor does a home the line spells with `~`,
    a variable or a substitution other than mktemp's: the shell may put another value there than the guard's reading
    of the line does, as it expands env's words with the homes the line had and each assignment in front of a program
    with the ones before it."""
    if given is None or re.search(r"\b(?:HOME|%s)=[\"']?(?:[~`]|\$(?!\(\s*mktemp\b))" % "|".join(HOMES), command):
        return False
    values, cleared, words = {}, False, iter(given)
    for w in words:
        if re.match(r"[A-Za-z_]\w*=", w):
            values[w.split("=", 1)[0]] = w.split("=", 1)[1]
        elif w in ("-i", "-", "--ignore-environment"):
            values, cleared = {}, True
        elif w in ("-u", "--unset") or w.startswith("--unset="):
            values[w[8:] if "=" in w else next(words, "")] = None
        elif w != "env":
            return False
    home = values["HOME"] if "HOME" in values else None if cleared else os.environ.get("HOME")
    for place in [home] + [(values[k] if k in values else None if cleared else os.environ.get(k)) or (home and os.path.join(home, rel))
                           for k, rel in HOMES.items()]:
        place = _led(place, where) if place else ""
        if not place.startswith("/") or EXPANDS.search(place) or any(
                paths.inside(_real(place), _real(r)) or paths.inside(_real(r), _real(place)) for r in raw):
            return False
    return True


def _first_conftests(root: str) -> list:
    """The conftests pytest loads before it collects a test, for a folder or a file it is handed or the folder it starts
    in: there and in every folder above it, and in each folder there whose name starts with `test`."""
    folder, found = root if os.path.isdir(root) else os.path.dirname(root), []
    if os.path.isdir(root):
        found += [os.path.join(root, d, "conftest.py") for d in sorted(os.listdir(root)) if d.startswith("test")
                  and os.path.isfile(os.path.join(root, d, "conftest.py"))]
    while True:
        found += [os.path.join(folder, "conftest.py")] * os.path.isfile(os.path.join(folder, "conftest.py"))
        if folder == os.path.dirname(folder):
            return found
        folder = os.path.dirname(folder)


def _test_reach(text: str, where: str) -> str:
    """What a test file or a conftest reaches of synthesis's code: one of the writers approvals rest on named, or
    synthesis loaded another way; else ''."""
    return ("names one of synthesis's writers that approvals rest on" if _writers_named(text) & GRANTING
            else _synthesis_loads([text], [], where) if "synthesis" in text else "")


def _pytest_reach(words: list, where: str, apart: bool = False) -> str:
    """'' unless pytest, as this command runs it, collects a test file or loads a conftest whose code reaches synthesis's
    (names one of its writers, reaches it in a way its reader cannot follow, or hands a loader synthesis) with no conftest
    above it that isolates the synthesis home (_isolates_home); else which file and how. Review round 1 of 22.19, finding 1:
    an agent's test file opened a send window in plain words through pytest. Synthesis's own suite, under its conftests,
    runs with no code; `--noconftest` and `--confcutdir` leave no conftest trusted. A command whose own words put every
    home apart (`apart`, `_homes_apart`) proves what such a conftest would, and nothing is read; asked only for its version
    or its help, pytest loads the conftests at its start (`_first_conftests`, or every conftest where a testpaths setting
    may send it) and no test file, and what those run outside a test is read (the integration review of 5.24.0, finding 4).
    One reading of the same command in the same folder is made once a call and pass."""
    key = ("pytest", tuple(words), where, apart, repr(_CALL.get("settings")))
    if key not in _CALL["looks"]:
        _CALL["looks"][key] = "" if apart else _pytest_read(words, where)
    return _CALL["looks"][key]


def _pytest_read(words: list, where: str) -> str:
    """`_pytest_reach`'s reading, made once a call."""
    at = next(i for i, w in enumerate(words) if os.path.basename(w) in ("pytest", "py.test"))
    args, i = [], at + 1
    while i < len(words):
        args, i = (args, i + 1 + (words[i] in PYTEST_VALUES)) if words[i].startswith("-") else (args + [words[i].split("::")[0]], i + 1)
    for plugin in [os.path.join(where, (w[2:] or "".join(words[k + 1:k + 2])) + ".py") for k, w in enumerate(words) if w.startswith("-p")]:
        code = _code_of(plugin) if os.path.isfile(plugin) else ""  # a plugin of its own, named with -p: all of it runs outside the tests
        if code and (_writers_named(code) & GRANTING or _synthesis_loads([code], [], where)):
            return f"{plugin}, a plugin of its own that reaches synthesis's writers outside every test"
    roots, asks = [os.path.join(where, os.path.expanduser(a)) for a in args] or [where], bool(PYTEST_ASKS & set(words[at + 1:]))
    every = asks and not args and any(b"testpaths" in (_regular(os.path.join(where, n), TEXT_LIMIT) or (b"",))[0] for n in PYTEST_INIS)
    files = []
    for root in roots if not asks or every else ():
        for folder, dirs, names in os.walk(root) if os.path.isdir(root) else [(os.path.dirname(root), [], [os.path.basename(root)])] * os.path.isfile(root):
            dirs[:] = [d for d in dirs if not d.startswith(".") and not d.endswith(".egg") and d not in (
                "node_modules", "__pycache__", "venv", "site-packages", "build", "dist", "Library")]  # as pytest's norecursedirs
            files += [os.path.join(folder, n) for n in names if (n == "conftest.py" if every else re.fullmatch(
                r"test_.*\.py|.*_test\.py", n) or not os.path.isdir(root))]
            if len(files) > 3000 or time.monotonic() > _CALL["until"]:
                return "more test files than this guard reads in its time"
    if asks:  # the conftests it loads at its start, from where it starts if nothing it is handed is there: what they run outside a test
        for path in dict.fromkeys(files + [c for r in [r for r in roots if os.path.exists(r)] or [where] for c in _first_conftests(r)]) if (
                "--noconftest" not in words) else ():
            if _outside_tests(_code_of(path)):
                return f"{path}, a conftest it loads at its start, whose code outside its tests reaches synthesis's"
        return ""
    trusted, conftests, isolating, judged = not any(w == "--noconftest" or w.startswith("--confcutdir") for w in words), {}, {}, set()
    for file in files:
        folder = os.path.dirname(_real(file))
        if folder not in conftests:  # the conftests pytest loads for a test there: its folder's and every one above
            spot, conftests[folder] = folder, []
            while True:
                conftests[folder] += [os.path.join(spot, "conftest.py")] * os.path.isfile(os.path.join(spot, "conftest.py"))
                if spot == os.path.dirname(spot):
                    break
                spot = os.path.dirname(spot)
        for c in conftests[folder]:
            isolating[c] = isolating[c] if c in isolating else _isolates_home(_code_of(c))
        if ((trusted and any(isolating[c] for c in conftests[folder])) or _isolates_home(_code_of(file), False)) and not any(
                _outside_tests(_code_of(p)) for p in [file] + conftests[folder]):
            continue  # under a home at a temporary path for every test, with nothing reaching synthesis as the files load
        if time.monotonic() > _CALL["until"]:
            return "more test files than this guard reads in its time"
        for path, text in [(p, _code_of(p)) for p in [file] + conftests[folder] if p not in judged]:
            judged.add(path)  # a writer named, or synthesis loaded another way; a test that patches a module changes only its process
            why = _test_reach(text, where)
            if why:
                return f"{path}, which {why}, with no conftest that puts the synthesis home at a temporary path for every test"
    return ""


def _joined_text(node) -> str:
    """The string a sum of string constants makes (`'/a' + '/b.py'`), or ''."""
    import ast
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    left, right = (_joined_text(node.left), _joined_text(node.right)) if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) else ("", "")
    return left + right if left and right else ""


def _synthesis_loads(texts: list, words: list, where: str, depth: int = 0) -> str:
    """'' unless a program's texts (a script and its own modules, or a program on the line or its input) hand a loader
    (LOADERS: importlib's, runpy's and the builtins exec, eval and __import__; compile only for a text that imports it)
    a name or a text that says synthesis as code does, code that loads it, or a file whose code reaches it; else what. A
    call is read for what it is handed: its arguments, a name the program assigns, what the program's own function is
    called with for a parameter, and the words the program is handed where an argument reads them (its argv, the
    environment, its input). Review round 4 of 5.23.1's approval fix, finding 1: a program that loaded synthesis through
    importlib or a built exec string was read as reaching none of its writers, so it could forge the send ledger's lines,
    open a send window, or point the transcript a script checks at a record it wrote. So `__import__("pathlib")` beside
    `open("synthesis/guards.py")` reads, as does a test module loaded to call a helper; a name built from pieces none of
    which says synthesis is not read (docs/runtime-integration.md)."""
    import ast
    import warnings
    for text in texts:
        if not MAY_LOAD.search(text):
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        values, aliases, params, calls = {}, set(), {}, {}  # what a name is given, a loader imported by another name, parameters
        for n in ast.walk(tree):
            for t in n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AnnAssign) and n.value else []:
                values.setdefault(getattr(t, "id", ""), []).append(n.value)
            aliases |= {a.asname or a.name for a in n.names if a.name in LOADERS} if isinstance(n, ast.ImportFrom) and (
                n.module or "").split(".")[0] in LOADER_MODULES else set()
            params.update({a.arg: n.name for a in n.args.args + n.args.kwonlyargs} if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) else {})
            name = (getattr(n.func, "id", "") or getattr(n.func, "attr", "")) if isinstance(n, ast.Call) else ""
            calls.setdefault(name, []).extend(list(n.args) + [k.value for k in n.keywords] if name else [])
        for n in ast.walk(tree):
            name = (getattr(n.func, "id", "") or getattr(n.func, "attr", "")) if isinstance(n, ast.Call) else ""
            if not (name in LOADERS or name in aliases or name == "compile") or not (isinstance(n.func, ast.Name) or name not in (
                    "exec", "eval", "compile") or getattr(n.func.value, "id", "") in ("builtins", "__builtins__")):
                continue  # `model.eval()` and `re.compile` are no loaders
            handed = list(n.args) + [k.value for k in n.keywords] + [getattr(n.func, "value", None)] * isinstance(n.func, ast.Attribute)
            seen, said, reads = set(), [], False  # with what a method is called on: `spec.loader.exec_module(m)`
            while handed:
                for c in ast.walk(handed.pop()):
                    said += [c.value.decode("latin-1") if isinstance(c.value, bytes) else c.value] if isinstance(c, ast.Constant) and isinstance(c.value, (str, bytes)) else []
                    said += [_joined_text(c)] if isinstance(c, ast.BinOp) and _joined_text(c) else []  # a path joined from strings
                    key = getattr(c, "id", "") if isinstance(c, ast.Name) else ""
                    handed += (values.get(key, []) + calls.get(params.get(key), [])) if key and key not in seen else []
                    seen.add(key)
                    reads = reads or (getattr(c, "id", "") or getattr(c, "attr", "")) in ("argv", "environ", "getenv", "stdin", "input")
            for value in [s.strip() for s in said + (list(words) if reads else [])]:
                if (name != "compile" and SAYS_SYNTHESIS.search(value)) or IMPORTS_IT.search(value):
                    return f"it hands {name} a name or a text that says synthesis, {value[:60]!r}"
                if depth < 2 and re.search(r"(?i)synthesis", value) and _synthesis_loads([value], [], where, depth + 1):
                    return f"it hands {name} code that loads synthesis, {value[:60]!r}"
                file = os.path.join(where, os.path.expanduser(value)) if name in FILE_RUNNERS and depth < 2 and value.endswith(".py") else ""
                code = _code_of(file) if file and os.path.isfile(file) else ""
                if code and (_synthesis_reach(code)[0] in ("names", "follows") or _synthesis_loads([code], [], where, depth + 1)):
                    return f"it runs {value}, whose code reaches synthesis"
    return ""


def _spellings(raw: list, env: dict) -> tuple:
    """(each part's pattern, each spelling of a protected folder as the parts it needs, the folders between each
    protected one and the home folder or a variable's folder that holds it, the protected folders as compared). A
    folder's parts count wherever they stand in one program, however they are joined (finding 14)."""
    home = _real(os.path.expanduser("~"))
    roots = sorted({form for r in raw for form in (os.path.normpath(r), _real(r))})
    values = tuple(sorted((name, value) for name, value in env.items() if name not in ("HOME", "PWD", "OLDPWD", "_") and isinstance(
        value, str) and value[:1] in "/~" and len(value) > 1 and ":" not in value))
    if (tuple(roots), values) not in ANCHORS:  # a variable's folder that holds a protected one, or lies in one: its value read once
        low_roots = [paths.spelled(r).rstrip(os.sep) for r in roots]
        if len(ANCHORS) > 256:
            ANCHORS.clear()
        ANCHORS[(tuple(roots), values)] = tuple((name, os.path.normpath(os.path.expanduser(value))) for name, value in values if any(
            v == r or r.startswith(v + os.sep) or v.startswith(r + os.sep) for v in [paths.spelled(os.path.normpath(
                os.path.expanduser(value))).rstrip(os.sep)] for r in low_roots))
    anchors = ANCHORS[(tuple(roots), values)]
    key = (home, tuple(roots), anchors)
    if key not in SPELLINGS:
        spellings = []
        for root in roots:
            below = os.path.relpath(root, home).split(os.sep) if paths.inside(root, home) and root != home else []
            spellings += [((root,), root)] + [(tuple(below), root)] * bool(below) + [
                ((f"${name}",) + (tuple(os.path.relpath(root, value).split(os.sep)) if root != value else ()), root)
                for name, value in anchors if paths.inside(root, value)] + [((f"${name}",), root) for name, value in anchors
                                                                            if paths.inside(value, root) and value != root]
        parts = {part for spelling, _ in spellings for part in spelling}
        patterns = {part: (re.compile(rf"\b{re.escape(part[1:])}\b(?!=(?!=))" if part[:1] == "$" else rf"(?<![\w.-]){re.escape(part)}(?![\w-])", re.I),
                           part.lstrip("$").casefold()) for part in parts}  # with the text a statement must hold; a variable given a value is not read
        gates = set()
        for root in roots:  # the folders above each one, up to the home folder or a variable's folder
            at = os.path.dirname(root)
            while at != os.path.dirname(at) and (paths.inside(at, home) or any(paths.inside(at, v) for _, v in anchors)):
                gates, at = gates | {paths.spelled(at)}, os.path.dirname(at)
        SPELLINGS[key] = (patterns, spellings, gates, [paths.spelled(r) for r in roots])
    return SPELLINGS[key]


LITERAL = _Pattern(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|`[^`\n]*`|(?<![\w$])(?:~|\.{0,2}/)[^\s'\"`;|&()<>,]*")  # a string, or a path written bare


def _statements(text: str) -> list:
    """A program's text cut into its statements: at a line's end or a `;` outside quotes and brackets, so a call spread
    over lines stays one; a `#` comment is left out. Any language is read this way; brackets left open for 40 lines
    close."""
    found, start, depth, quote, i = [], 0, 0, "", 0
    while i < len(text):
        c = text[i]
        if quote:
            quote, i = ("" if c == quote else quote), i + 1 + (c == "\\")
            continue
        if c == "#" and (i == 0 or text[i - 1] in " \t\n"):
            i = len(text) if text.find("\n", i) < 0 else text.find("\n", i)
            continue
        quote, depth = (c if c in "'\"`" else ""), max(0, depth + (c in "([{") - (c in ")]}"))
        if c in ";\n" and text[i - 1:i] != "\\" and (depth == 0 or text.count("\n", start, i) > 40):
            found, start, depth = found + [text[start:i]], i + 1, 0
        i += 1
    return [s for s in found + [text[start:]] if s.strip()]


def _joined(statement: str, patterns: dict, spellings: list) -> str:
    """The protected folder one statement spells by the parts of its path, else '': parts in its code or in pieces of a
    path join, and with them those of at most one path written whole; parts of two paths written whole never join, and
    one such path alone counts only where they stand one after another in it (the coordinator, 2026-11-15: a script's
    path and a page's path on one line spelled the transcripts between them)."""
    low = statement.casefold()  # a part whose text the statement does not hold is not looked for (22.26: some 60 more paths)
    hits = [(part, pattern) for part, (pattern, text) in patterns.items() if text in low]
    if not hits:
        return ""
    whole = [(m.start(), m.end(), m.group().strip("'\"`")) for m in LITERAL.finditer(statement)]
    whole = [(a, b, t) for a, b, t in whole if t[:1] in "/~" and len([s for s in t.split("/") if s]) > 1]
    found: dict = {}
    for part, pattern in hits:
        for m in pattern.finditer(statement):
            found.setdefault(part, set()).add(next((i for i, (a, b, _) in enumerate(whole) if a <= m.start() < b), -1))
    for spelling, root in spellings:
        if not all(part in found for part in spelling):
            continue
        sets = [found[part] for part in spelling]
        if (all(-1 in s for s in sets) or any(all(-1 in s or i in s for s in sets) and (
                any(-1 in s for s in sets) or len(spelling) == 1 or any(p[:1] == "$" for p in spelling)
                or re.search(r"(?:^|/)" + "/".join(map(re.escape, spelling)) + r"(?:/|$)", whole[i][2], re.I)) for i in set().union(*sets) - {-1})):
            return root
    return ""


def _spells(texts: list, words: list, where: str, env: dict, raw: list, linked: list) -> str:
    """The protected folder a command names in any spelling, else '': its words as paths that lead into one (or to a
    folder between one and the home folder or a variable's folder), after the shell's own expansions, through `..`,
    a link made beforehand or one the same command makes; and each text (a program, or one word) by the parts of a
    folder's path within one statement (`Path.home() / ".claude" / "projects"`, `$ENV{HOME} . "/" . ".claude"`), after
    a variable that holds it. Parts in two words never join (2026-11-15). What is the agent's own, and material it is
    sent to work on, is named by no word."""
    patterns, spellings, gates, spelled = _spellings(raw, env)
    named = next((root for text in texts if text for statement in _statements(text) for root in [_joined(statement, patterns, spellings)] if root), "")
    if named:
        return named
    picks = [(part, True) for w in words[1:] for part in {w, w.split("=", 1)[-1], "".join(re.findall(r"^-[^~/]*([~/].*)", w))} if part]
    for pick, handed in (picks + [(a or b or c, False) for t in texts if t for a, b, c in CANDIDATE.findall(t)][:100])[:200]:
        pick = re.sub(r"\$\{(\w+)\}|\$(\w+)", lambda m: env[m[1] or m[2]] if isinstance(env.get(m[1] or m[2]), str) else m[0], pick)  # as the shell expands it
        if "/" in pick or pick[:1] == "~" or (handed and os.path.lexists(os.path.join(where, pick))):  # a bare name: a file that is there
            for full in _globbed(os.path.join(where, os.path.expanduser(pick))) if handed else [os.path.join(where, os.path.expanduser(pick))]:
                forms = {paths.firmlinked(os.path.normpath(full)), _real(full)}
                for form in forms | {aim.rstrip(os.sep) + f[len(link):] or os.sep for f in forms for link, aim in linked if paths.inside(f, link)}:
                    low = paths.spelled(form)
                    if not (_own(form) or _own(form, True) or _material(form)) and ((handed and low in gates) or any(low == r or low.startswith(r + os.sep) for r in spelled)):
                        return form
    return ""


def check_self_grant(command: str, cwd: str, config: dict | None = None, session: dict | None = None, hold: bool = True,
                     depth: int = 0, clean: bool = False) -> str | None:
    """The reason a shell command is refused, or waits for the principal's code because a program the guard cannot prove
    only reads names a protected folder, or because it may change the guard's own settings: what it does with them
    protected, then without them, then with them alone (`hold`: file the code and spend it; else the reason). `clean`: a
    script a line runs, with no command before it there that may have written a file (`Run`)."""
    given = _release_tool(command, cwd, session) if hold else {}  # never for a command a program starts: it is judged
    if given:
        codes = approvals.pending()
        if not (codes and re.search(r"(?i)\b(?:%s)\b" % "|".join(map(re.escape, codes)), command)):
            _grant_release(given, command)  # the one install this line's run may make with no code (22.18, K1)
            return None
    home = os.path.expanduser("~")
    homeless = MOVES_HOME.search(command) and USES_HOME.search(command) and _moves_home(command)  # HOME given a value it does not read, then used
    if homeless:  # $HOME and ~ stay as written: what they lead to is not known (review round 2, R2-2)
        readings = [command]
    elif re.search(r"(?:^|[\s;&|(])(?:export\s+)?HOME=", command):  # a command that gives HOME its own value: `~` is that value too,
        readings = _resolved(re.sub(r"(?<![\w$~./-])~(?=/|\s|$)", "$HOME", command), hold or bool(_CALL.get("zsh")))
        readings += [] if HOME_SET.search(command) else [r for r in _resolved(command.replace("${HOME}", home).replace("$HOME", home), hold or bool(
            _CALL.get("zsh"))) if r not in readings]  # and where only a command is given it, `~` and $HOME stay the real home's (H14 R2-4)
    else:
        readings = _resolved(command.replace("${HOME}", home).replace("$HOME", home), hold or bool(_CALL.get("zsh")))  # zsh's reading too (H14 F4)
    if hold:  # a call of its own: its script texts, their marks and its proofs start over, under its own deadline
        _CALL.update(codes={}, ran={}, proofs={}, files={}, real={}, looks={}, unplaced=False, until=time.monotonic() + CALL_SECONDS, approved=False,
                     harness=[], zsh=False)
    waits = Unproven("gives HOME a value this guard does not read (read, printf -v, a loop, a parameter that assigns and their like) "
                     "and then uses it, so what the line names and runs is not known") if homeless else None
    touched, inside, naming = False, _CALL.get("settings") is not None, []  # inside: a command a program starts, judged in its pass
    still, was = _CALL.get("still", frozenset()), _CALL.get("clean")  # readings whose functions move a folder only in a subshell (`_cd_sources`)
    _CALL["clean"] = hold or clean  # nothing ran before the line itself; before a command a program starts, anything may have
    if FUNCTION.search(command) and FOLDER_MOVE.search(command) and not _moves_by_function(command):
        _CALL["still"] = still | frozenset(readings)  # read as written: a reading's values can break the quoting
    try:
        for text in readings:  # each command is judged in every folder it may run in (`_commands`)
            reason = _judged(command, text, cwd, config, _CALL["settings"] if inside else True, depth)
            if not inside and reason and not isinstance(reason, Overdue):  # held with the settings protected: and without them?
                base = _judged(command, text, cwd, config, False, depth)
                if base and not isinstance(base, Unproven):
                    return base  # refused whatever the settings: the folders every approval rests on take no code
                if time.monotonic() <= _CALL["until"]:  # judged in its time; else the wait found with the settings protected stands
                    alone = touched or not base or not isinstance(reason, Unproven) or _judged(command, text, cwd, config, "only", depth)
                    naming += [str(r) for r in (reason, alone) if isinstance(r, Unproven)]  # the settings its readings name (A10)
                    touched, reason = bool(alone) and not isinstance(alone, Overdue) and alone != base, base  # the same wait alone names no setting
            if reason and not isinstance(reason, Unproven):
                return reason
            waits = waits or reason
    finally:
        _CALL["still"], _CALL["clean"] = still, was
    if hold and _CALL["unplaced"]:  # where its commands run could not be told (review round 4 of 5.23.1, Q1)
        waits = waits or Unproven("changes folder in a way this guard does not follow (a CDPATH it cannot read, a redefined cd, "
                                  "a cd inside eval, source, a function, an alias or a trap, BASH_ENV or ZDOTDIR, or more ways than it reads)")
    if touched:
        return _settings_hold(command, cwd, waits, session, hold, "\n".join(naming))
    if not waits:
        return None
    if not hold:
        return waits  # a command a program starts that waits makes that program wait
    subject = {"command": command, "runs_in": os.path.realpath(cwd), "scripts": sorted(_CALL["ran"].items())}  # a rewritten script is a new command
    if approvals.consume("protected-read", subject, session):
        _CALL["approved"] = True  # this exact run: a program's osascript file is not asked about again (`_osa_files`)
        return None
    code = approvals.request("protected-read", subject, f"a program near the approval records: {command[:140]}")
    return (f"This command {waits}. The protected folders hold what every approval rests on (the synthesis state, its "
            "board, the session archive, the installed runtime, a harness's transcripts, the approved commit lines), and a program the guard cannot "
            "prove only reads may write there. If it only reads, show the principal this exact command and ask them to type "
            f"{approvals.how(code)}; then run the identical command again from {cwd}. To read with no code, use cat, head, "
            "tail, grep or jq, or a Python program whose writes the guard can read.")


class Overdue(Unproven):
    """A reading the guard ran out of time to judge: it waits, and says nothing of which folder it would have reached."""


def _judged(command: str, text: str, cwd: str, config: dict | None, settings, depth: int = 0) -> str | None:
    """One reading judged with the guard's own settings among the protected paths (True), without them (False), or as the
    only ones ("only"); a command a program starts is judged the same way as the program (22.20)."""
    if time.monotonic() > _CALL["until"]:
        return Overdue("is more than this guard could judge in its time")  # it waits, rather than leave the verdict to the harness
    before, _CALL["settings"] = _CALL.get("settings"), settings
    try:
        return _self_grant(command, text, cwd, config, depth)
    finally:
        _CALL["settings"] = before


def _reached(command: str, cwd: str, said: str = "", everything: bool = True) -> list:
    """Which of the guard's settings a held command reaches, for its hold to name: where its writes land, or in a folder
    they change whole; else the ones in or above a path it names, else those the readings that held it name (`said`: a
    program's own text, A10), else those whose names it spells; all of them, where it shows none of those (a pattern, a
    path a program builds), unless `everything` is false: a harness's own command says what it changes itself (H14)."""
    try:
        landed = [_real(re.sub(r"/\*\*(?:/\*)?$", "", t)) for t in _shell_writes(command, cwd)]
    except RecursionError:
        landed = []
    home = os.path.realpath(os.path.expanduser("~"))
    named = [p for w in re.findall(r"(?<![\w$])[~/][^\s'\";|&<>()`]*", command)[:64]
             for p in [_real(os.path.join(cwd, os.path.expanduser(w)))] if p not in ("/", home)]
    for group in (landed, named) if everything else (landed,):  # a harness's own command: where it writes, not each path it names
        found = [s for s in _settings() if any(paths.inside(t, _real(s)) or paths.inside(_real(s), t) for t in group)]
        if found:
            return found
    found = [s for s in _settings() if any(re.search(re.escape(p) + r"(?![\w.-])", said) for p in {s, _real(s)})] if said else []
    if found:
        return found
    try:
        installed = {_installs(words) for words, _ in _parse(command, cwd)[0]} - {""}
    except (Unreadable, StopIteration, IndexError, RecursionError):
        installed = set()
    found = [s for s, (kind, name) in _settings_map().items() if kind == "program" and name in installed]
    if found:
        return found
    return ([s for s in _settings() if re.search(rf"(?<![\w.-]){re.escape(os.path.basename(s))}(?![\w-])", command, re.I)] or _settings()) * everything


def _named_files(command: str, cwd: str) -> list:
    """Each regular file a command names, by a word or a `<`, with its size, time and the digest of its first megabyte:
    a settings write's code binds what it copies and reads as it stood when the principal was shown it (22.20)."""
    import hashlib
    marks: dict = {}
    words = [(w, where) for ws, where in _parse(command, cwd)[0] for w in ws[1:]]
    words += [(w, cwd) for w in re.findall(r"(?<![<\d])<(?![<(&])\s*([^\s;&|<>()]+)", command)]
    for word, where in words:
        word = word.split("=", 1)[-1] if word.startswith("-") else word
        path = _real(os.path.join(str(where), os.path.expanduser(word))) if word and not word.startswith("-") else ""
        found = _regular(path, 1 << 20) if path and path not in marks and len(marks) < 32 else None
        if found is not None:
            marks[path] = f"{found[1].st_size}:{found[1].st_mtime_ns}:{hashlib.sha256(found[0]).hexdigest()}"
    return sorted(marks.items())


def _settings_hold(command: str, cwd: str, also: str | None, session: dict | None, hold: bool, named: str = "") -> str | None:
    """A shell command that may change the guard's own settings, a git hook, a shell's startup file, a shell snapshot or a
    harness program waits for the principal's code for that command, the folder it runs in, each script it runs and each
    file it names, as they stand (22.20, 22.26); so does a harness's own command that changes its settings or starts a
    session without the guard, the hold saying what it does (H14)."""
    harness = list(dict.fromkeys(_CALL.get("harness") or []))
    reached = _reached(command, cwd, "" if harness else named, not harness)
    said, does = _settings_said(reached) if reached else ("", "")
    said = "; it ".join([h for h, _ in harness] + [f"may change {said}"] * bool(said))  # what it does, then the files it reaches
    does = "; ".join(dict.fromkeys([d for _, d in harness] + [f"a change there {does}"] * bool(does)))
    if not hold:
        return Unproven(said)
    subject = {"command": command, "runs_in": os.path.realpath(cwd), "scripts": sorted(_CALL["ran"].items()),
               "files": _named_files(command, cwd)}
    if approvals.consume(SETTINGS_KIND, subject, session):
        return None
    code = approvals.request(SETTINGS_KIND, subject, f"{re.sub(r'^may change ', '', said).split(' (')[0]}: {command[:140]}")
    return (f"This command {said}" + (f"; it also {also}" if also else "") + f". {does[:1].upper() + does[1:]}, so it "
            "waits for the principal: show them this exact command and what it writes there (the file it copies, the text it "
            f"puts in), and ask them to type {approvals.how(code)}; then run the identical command again from {cwd}. The code "
            "binds the command, the folder it runs in and each file it names as it stands now, so a file changed after the "
            "approval makes it a new command. Reading these files needs no code (cat, head, grep, jq, plutil -p).")


def _self_grant(command: str, text: str, cwd: str, config: dict | None, depth: int = 0) -> str | None:
    """One reading of a command: the reason it is refused, or None. A shell script it runs, by a shell, by its path or
    sourced, is read as the command lines it holds, three scripts deep (22.21)."""
    codes, home, store = approvals.pending(), os.path.expanduser("~"), paths.line_allowances()
    raw = _protected_roots(config)
    inherited = [r for r in raw if _settings_map().get(r, ("",))[0] not in ("startup", "snapshots", "program")]  # a harness's own variables name these (22.26)

    low = text.casefold()

    def spelled(name: str) -> set:  # as the command spells it: a Mac's file system ignores case (one it does not hold is not looked for)
        return {m[0] for m in re.finditer(re.escape(name) + r"(?![\w.-])", text, re.I)} if name.casefold() in low else set()  # muse-bin-… is no muse
    mine = spelled(store.name) if store and str(store) in raw else set()  # the store's own name: a write from inside its folder
    names = sorted({s for r in raw for n in (r, *["~" + r[len(home):]] * paths.inside(r, home)) for s in spelled(n)} | mine)  # `~` spells only the home folder's (22.26)
    redirects, readable, bodies = [], True, {}  # bodies: what a heredoc the line writes to a file puts in it
    try:  # the files the parsed command writes, named in full or not (2026-11-11: a path relative to the session's
        _commands(text, cwd, writes=redirects, bodies=bodies)  # folder or to a `cd` was never looked at); a `>` inside quotes is not one
    except (Unreadable, StopIteration, IndexError):
        readable = False
    held = [_real(r) for r in raw if not store or r != str(store)]

    def spots(where: str) -> list:  # where a command runs; for one `find -execdir` runs, the top of its search and each protected folder under it
        top = where[:-len(DEEP)]
        return [top] + [r for r in held if paths.inside(r, _real(top))] if where.endswith(DEEP) else [where]
    asked = [(_led(os.path.expanduser(os.path.expandvars(t)), spot), spot) for t, w in redirects for spot in spots(w)]  # each write's target, and where it runs
    asked += [(t.strip("'\""), cwd) for t in re.findall(r">{1,2}\|?\s*([^\s;&|<>()]+)", text)] if names and not readable else []
    why, wheres, handed, links, made, linked, waits = "", {cwd}, [], [], [], [], None
    if codes and re.search(r"(?i)\b(?:%s)\b" % "|".join(map(re.escape, codes)), command):  # how to record a hold without it (A10)
        why = ("carries a pending approval code (to see pending requests, run `synthesis approvals`), which a shell line may hand to "
               "a program that types into a session or writes its record. To record a hold, leave the code out: the call, the check "
               "that held it and the time are the record, and the code is spent or gone within 15 minutes. To keep the hold's words "
               "whole, write the record with the harness's file tool (Write or Edit, apply_patch or write_file), which writes only "
               "the file it names")
    feeds, env, given = [], dict(os.environ), list(ASSIGNED.finditer(_own_text(text)))
    found = _parse(text, cwd, feeds=feeds)[0]
    for m in given:  # the value the command gives a variable; given two, the one that names a protected path
        if not m[2] and (env.get(m[1]) is None or m[1] in os.environ or any(n in m[3] for n in names)):
            env[m[1]] = m[3].strip("'\"")
    written = {_real(os.path.join(w, os.path.expanduser(t))) for t, w in redirects} | {  # a script the line writes
        _real(os.path.join(where, os.path.expanduser(t))) for words, where in found for t in _landing(words)}
    fills = [w for w, _ in found if os.path.basename(w[0]) not in (READERS | WRITERS) - PACKERS - {"git", "synthesis"} and not (
        os.path.basename(w[0]) == "git" and _git_reads(w) or _plist_reads(w))]  # a program that may fill a folder where this guard does not look
    for (words, where), fed in [((words, spot), fed) for (words, where), fed in zip(found, feeds + [""] * len(found))
                                for spot in spots(where)]:  # each command, where it runs, with what it reads on its own stdin
        others = any(w is not words for w in fills)  # another such program on the line (review round 3 of 22.21)
        if "/" in words[0] and not SCRIPT.match(os.path.basename(words[0])) and re.match(rb"#![^\n]*\bpython[\d.]*\b", (_regular(
                os.path.join(where, os.path.expanduser(words[0])), 256) or (b"",))[0]):
            words = ["python3"] + words  # a Python script run by its path is read as Python runs it (22.21)
        head, own = os.path.basename(words[0]), " ".join(words[1:])
        wheres.add(where)  # a redirect after `cd <root>` writes relative to that root
        if HOOK_RUN.search(words[0]) or ((SCRIPT.match(head) or head in SHELLS) and HOOK_RUN.search(_ran(words))):
            why = why or "runs the synthesis hook, which only the harness may run"
        if _CALL.get("settings") and _installs(words):  # it writes where that program's installer keeps it, unseen (22.26)
            why = why or f"runs an installer that changes the harness program {_installs(words)}"
        changed, does, refused = _harness_change(words, where, text, written)  # a harness's own command (H14)
        why = why or (changed if refused else "")
        if changed and not refused and _CALL.get("settings"):
            _CALL.setdefault("harness", []).append((changed, does))
            waits = waits or Unproven(changed)
        landed = _landing(words)  # a copy onto a note or a script that is the agent's own lands on it, not inside it
        firm = {w for w in landed if _own(_real(os.path.join(where, os.path.expanduser(w))))}
        roomy = {w for w in landed if head in COPIERS and _own(_real(os.path.join(where, os.path.expanduser(w))), True)
                 and w not in firm and any(os.path.dirname(x.rstrip("/")) == w.rstrip("/") for x in landed if x != w)}
        landed = [w for w in landed if os.path.dirname(w) not in firm and w not in roomy]  # into its memory folder: the note it makes there
        asked += [(_led(os.path.expanduser(os.path.expandvars(w)), where), where) for w in landed]
        led = [_real(os.path.join(where, os.path.expanduser(w))) for w in landed] if head in ("ln", "mkdir") else []
        links, made = links + led * (head == "ln"), made + led * (head == "mkdir")
        aimed = [w for w in words[1:] if not w.startswith("-")][:1] if head == "ln" else []  # what a link made here points at
        soft = any(re.fullmatch(r"-[A-Za-z]*s[A-Za-z]*|--symbolic", w) for w in words[1:])  # its target is read from the link's own folder
        linked += [(link, _real(os.path.join(os.path.dirname(link) if soft else where, os.path.expanduser(aimed[0]))))
                   for link in led if aimed]
        moves = [_real(os.path.join(where, os.path.expanduser(w))) for w in words[1:] if not w.startswith("-")] if head == "mv" else []
        for link, aim in [pair for pair in linked if pair[0] in moves[:-1]]:  # a link made here and then moved is that link at its new place
            for spot in (moves[-1], os.path.join(moves[-1], os.path.basename(link))):
                links, linked = links + [spot], linked + [(spot, aim)]
        within = any(paths.inside(_real(where), _real(r)) for r in raw)
        quoted = isinstance(where, Quoted)  # read out of a word handed to another program: judged for what it writes, runs and starts
        for word in _named(words) if readable and (not quoted or head in OPAQUE) else ():  # words the parser could not read name no program
            for led in {_real(m) for m in _globbed(os.path.join(where, _led(os.path.expanduser(os.path.expandvars(word)), where)))}:
                if not within or word[:1] in ("~", "/") or word == HANDED or os.path.lexists(led):  # inside the folder, a file that is there
                    handed.append((head, word, led))
        script = (fed or text) if _program(words)[0] == "stdin" else own  # read from stdin: its own heredoc, else whatever the line pipes in
        label, code, program, mine = _unread(words, where, written, text, bodies) if readable else ("", "", False, "")  # a program not known to only read, its script, its text
        python = head.startswith("python") and bool(SCRIPT.match(head))
        ran = _real(mine or os.path.join(where, os.path.expanduser(words[0] if "/" in words[0] and not (SCRIPT.match(head) or head in SHELLS)
                                                                            else _program(words)[2]))) if code and code != text else ""  # the script file it runs
        files, stand, missed = _python_files(ran, code, "" if _isolated(words) else _real(where) if mine else os.path.dirname(ran),
                                             _program(words)[2] if mine else "") if python and ran else (([(ran, code)] if ran else []), "", "")
        missed = missed or next((f"imports {f}, which the same line writes" for f, _ in files[1:] if _real(f) in written), "")  # finding 3
        said = [w for at, w in enumerate(words[1:], 1) if head not in PROMPTED and not MESSAGE.fullmatch(words[at - 1]) and not (
            w[:1] == "-" and MESSAGE.fullmatch(w.split("=", 1)[0])) and not any(f(_real(os.path.join(where, os.path.expanduser(w)))) for f in (_own, lambda x: _own(x, True), _material))]
        kept = [r for r in raw if _settings_map().get(r, ("",))[0] != "program"] if ran and "program" in _kinds_at(ran) else raw  # a launcher names where its program is (22.26)
        while True:  # a protected file a program's own Python text names only to read it is none it must be proven against (H14 R2-2)
            named = ("input that this guard could not read" if UNREAD_INPUT in head + fed else _spells(  # each word, and each program text, apart
                [fed, *([t for _, t in files] or [code])] + words[1:] if program else said, words, where, env, kept, linked)
                     or (where if any(paths.inside(_real(where), _real(str(r))) for r in (paths.state(), paths.board(), paths.sessions(), paths.approvals(), paths.install_dir())) else "")
                     or ("the files xargs hands it" if HANDED in words and names else "")) if label else ""  # standing where no session works, or what xargs hands it
            texts = [t for t in (fed, *([t for _, t in files] or [code])) if t] if python and program and os.path.isfile(named) else []
            if not texts or any(os.path.basename(named) in w for w in words[1:]) or not _reads_only(texts, named):
                break
            kept = [r for r in kept if named not in (os.path.normpath(r), _real(r))]
        if SCRIPT.match(head) and re.search(r"\bsynthesis\b", script + code) and (SELF_GRANT_CALLS.search(_granting_text(script, head)) or (
                RUNS_STRINGS.search(script) and WINDOW_CLI.search(script))):  # a program that starts `synthesis sends open`
            said = "runs synthesis's approval or send-window code, which only the guard and the principal's prompt use"
            why, waits = (why, waits or Unproven(said + ", on a line of the script")) if depth else (why or said, waits)
        mine_run = bool(ran) and _shipped(ran)  # inside the release this guard runs from
        args = words[1:] if "/" in words[0] and not (SCRIPT.match(head) or head in SHELLS) else words[_program(words)[1] + 1:]
        asks = python and bool(ran) and args in (["--help"], ["-h"]) and _answers_help(ran)  # its usage alone (A10)
        unplain = _plainly(words, where, command + "\n" + text, found, given, asks) if ran and (mine_run or python) else "is not run"  # finding 4
        twin = _runtime_copy(ran) if python and ran else ""  # the runtime's own copy of a script it carries, never the kit's (A40)
        twin = twin if twin and _shipped(_real(twin)) else ""
        quiet = not [t for t, _ in redirects if t != "/dev/null"]  # a line that writes no file, where a copy's hold may name a line
        unsited = bool(twin and unplain and quiet) and not _plainly(words, where, command + "\n" + text, found, given, True)  # but for -s
        values = [v for v in (m[3].strip("'\"") for m in given) if not paths.inside(ran, _real(os.path.join(where, os.path.expanduser(v))))]
        heard = (_spells([fed, *args, *values], [head, *args], where, env, raw, linked) or (where if within else "") or (  # what its line names,
            "the files xargs hands it" if HANDED in words and names else "")) if ran and (not unplain or unsited) else ""  # past where it lies
        heard = heard or (_follows(code, where, args, env, raw, linked) if mine_run and not unplain else "")  # and the config it follows
        trusted = mine_run and not unplain  # the release's own code, run as the release holds it
        if trusted and os.path.relpath(ran, _release()) in SERVICE_WRITERS:
            waits = waits or Unproven(f"runs {ran}, which writes or loads a LaunchAgent or a systemd unit, a service that runs later "
                                      "with no one asking")
        shipped = trusted and not heard  # the plugin's own: what its own text names is exempt, never what its line names (finding 2)
        named = (heard or named) if trusted else named
        copy = twin if twin and quiet and (not unplain or unsited) and not heard and not _follows((_regular(twin, TEXT_LIMIT) or (b"",))[
            0].decode("utf-8", "replace"), where, args, env, raw, linked) else ""  # the runtime's copy, which runs with no code in its place
        instead = shlex.join([words[0], "-s", *words[1:_program(words)[1]], copy, *args]) if copy and unplain else ""  # the same, with -s
        scans = " unless a repository it reaches names a program git would run there" if os.path.basename(ran) in GIT_SCANNERS and not asks else ""
        cause = (f", while the line {unplain}" if mine_run else "; it is a copy outside the installed release, which the guard never "
                 "vouches for" + (f", and the line {unplain}" if unplain else "")) if (mine_run and unplain) or (twin and not mine_run) else ""
        then = cause + (f": `{instead}` runs with no code in its place{scans}" if instead else
                        f": the runtime's own copy, {copy}, runs with no code{scans}" if copy and not mine_run else "")
        source, argv = _python_source(words, fed) if head.startswith("python") else ("", [])
        start = _program(words)[1]  # what it is handed to load, and the values the line gives variables (review round 4 of 5.23.1's approval fix)
        loaded = [m[3].strip("'\"") for m in given] + (argv[1:] if source else words[start + 1 + (words[start:start + 1] == ["-m"]):])
        modules = files or (_python_files(os.path.join(where, "-"), source, "" if _isolated(words) else _real(where))[0][1:] if python and source else [])
        reaches = [(f, _synthesis_reach(t)) for f, t in modules] if python and modules and not waits and not trusted else []
        uses = next(((f, r[1]) for f, r in reaches if r[0] == "names" or (r[0] == "follows" and ran)), None)  # a line's: one that writes
        unfollowed = _synthesis_loads([t for _, t in modules], loaded, where) if reaches and not uses else ""
        uses = uses or ((modules[0][0], f"reaches synthesis's own code in a way its reader cannot follow ({unfollowed})") if unfollowed else None)
        if uses:  # finding 17: by what it, or a module of its own (one a program on the line imports too), does with synthesis's code
            waits = Unproven((f"runs `{head}` on {ran}, a script {'of' if mine_run else 'outside'} the plugin's release that {uses[1]}" + (
                                 f" ({uses[0]})" if uses[0] != ran else "") + then)
                             if ran else f"runs `{head}` with a program whose own module {uses[0]} {uses[1]}")
        kit = _kit_loaded(([("", source)] if source else []) + (files if ran and not _shipped(ran) else []), where,
                          _isolated(words), named) if python else ""
        if kit and not waits:  # 5.24.0: the release tool runs as itself, from the runtime, or waits
            waits = Unproven(f"runs `{head}` on a program that imports the release tool's own modules ({kit}), which claim "
                             "the board, install the runtime and publish; the tool itself, run from the installed runtime, needs no code")
        reach = _synthesis_reach(source) if python and source else next((r for _, r in reaches if r[0] == "places"), ("", "", None))
        unfollowed = _synthesis_loads([source], loaded, where) if python and source and reach[0] not in ("names", "follows") else ""
        reach = ("follows", f"reaches synthesis's own code in a way its reader cannot follow ({unfollowed})", None) if unfollowed else reach
        named = named or (reach[1].replace("reaches ", "") if reach[0] == "places" and label else "")  # a folder synthesis's own paths lead to
        # A Python program given inline or on stdin is judged by its own text: what its code writes. A protected
        # path named elsewhere on the line reaches it only through its arguments, its environment or the folder it
        # runs in (2026-10-06: through a variable). Its arguments are put where it reads them; through the
        # environment, or through arguments it takes unseen, any write it makes is refused. Another script is
        # judged by the words it is given, or, read from stdin, by the whole command.
        try:
            hit, wrote = _python_writes(reach[2] or source, names, [_real(r) for r in raw], where, argv, dict(env, PWD=where), config,
                                        _CALL["until"]) if source else (None, None)
        except (RecursionError, TimeoutError):  # nested too deeply to follow, or past the call's time: judged by its text
            hit, wrote = None, None
        inner, hit = (hit, False) if isinstance(hit, Unproven) else (None, hit)  # it starts a command that waits: it waits too
        wrote = bool(SCRIPTED_WRITE.search(source or script)) if wrote is None else wrote  # by its syntax, else by its text
        carried = re.search(r"\b(?:environ|getenv|ENV)\b|\.env\b", script) and (any(n in m[3] for m in ASSIGNED.finditer(text) for n in names) or any(
            v[:1] == "/" and paths.inside(v, _real(r)) for v in os.environ.values() for r in inherited))
        reaches = hit is None and (carried or any(n in w for w in words[1:] if w != source for n in names))  # read by its syntax, both are placed
        lost = where[:1] in ("$", "`") and bool(names)  # it runs in a folder the guard cannot read, in a command that names a protected one
        if SCRIPT.match(head) and (hit or (wrote and (reaches or lost or (hit is None and (within or any(n in script for n in names)))))):
            inner = re.search(r"this command (.*?)\. Approvals come", hit) if isinstance(hit, str) else None
            why = why or (f"runs a program that starts a command this guard refuses: it {inner[1]}" if inner else
                          "runs a script that writes where the synthesis state, its board or a harness's transcripts live, or that "
                          "writes while such a path reaches it through an argument, the environment or the folder it runs in "
                          "(spell each file's path inside the program, or run the script alone)")
        if source and ((hit is None and SYNTHESIS_IMPORT.search(source)) or reach[0] == "follows"):  # synthesis's code reached by a name it builds
            said = ("runs a program that imports synthesis's own code and that its reader cannot follow (a name it builds, a call handed "
                    "on), so it may reach the approval or send-window code")  # a line of a shell script waits, the script bound (22.21)
            why, waits = (why, waits or Unproven(said + ", on a line of the script")) if depth else (why or said, waits)
        waits = waits or (Unproven(f"runs `{head}`, a program that {reach[1]}") if reach[0] == "names" else None)
        bare = "" if not python or _isolated(words) else "the line sets a variable that moves Python's module path (run it without that variable" if PYTHON_ENV.search(
            text) and (others or not _module_path_is_synthesis(text, where, "\n".join([source] + [t for _, t in files]), written)) else f"a file in {where} could stand in for `{_stand_in(source, where, written=written)}`, which it imports (run it from a folder without that file" if source and _stand_in(source, where, written=written) else ""
        shows = "" if not (python and ran and not source) or shipped or not named or waits else (  # a script file judged by what its text shows
            "runs while the line sets a variable that moves Python's module path (without that variable, or with -I, it needs no code)" if bare
            else f"imports `{stand}`, for which a file beside it could stand in (where no such file is, or with -I, it needs no code)" if stand
            else missed or _shows(files, [m for w in words for m in (_globbed(os.path.join(where, os.path.expanduser(w))) if re.search(
                r"[*?\[]", w) else [w])], where, names, raw, env, config))  # its words as the shell expands a pattern (R2-3)
        proven = shipped or (not shows if python and ran and not source else python and not bare and bool(source) and hit is False and not (
            reach[0] == "places" and not reach[2] and wrote))  # a write to where synthesis's own paths lead, unspelled, cannot be placed
        if named and not waits and not proven:
            alike = words[0] if isinstance(words[0], LookAlike) else None  # a script under the name of a command it trusts (22.32)
            ran_as = (f"`{alike.found}`, a script under the name of `{alike.name}`," if alike else f"`{label}` on {ran}," if shows else f"`{label}`,")
            waits = Unproven(f"runs {ran_as} which {shows}, and names {named}{then}" if shows else
                             f"runs `{label}`, which its reader proves only reads, but {bare}, or with -I, and it needs no code). It names "
                             f"{named}" if bare and hit is False and not alike else f"runs {ran_as} which this guard cannot prove only reads, and names {named}")
        starting = [f for f in files if _starts_harness([f[1]])] if python and ran and not source and not shipped and not named and not waits else []
        cut = _program(words)[1] + (words[_program(words)[1]:_program(words)[1] + 1] == ["-m"])  # its words past its file reach no text of
        cut = len(words) if any(re.search(r"\bsys\.argv\b|\bparse_args\b|\bargparse\b|\bgetopt\b|\bfileinput\b", t) for _, t in starting) else cut + 1  # theirs:
        started = _shows(starting, words[:cut], where, names, raw, env, config) if starting else ""  # read once a call, as each file that starts
        # a harness by name has its commands read as `-c`'s are (H14 F2); the program's others are not read for them (R2-2: the eval runner)
        waits = waits or (Unproven(f"runs `{label}` on {ran}, which {started}") if started.startswith("starts a command") else None)
        waits = waits or (Unproven(f"runs `{head}`, which starts a command that {inner}") if inner else None)
        if head in EXTRACTS and not waits and any(re.fullmatch(EXTRACTS[head], w) for w in words[1:]) and (
                within or head == "pax" or any(ABSOLUTE.fullmatch(w) for w in words[1:]) or paths.spelled(_real(where)) in _spellings(raw, env)[2]):
            waits = Unproven(f"runs `{head}`, which unpacks where it stands or where its members say, in {where}")  # findings 9 and 15
        sub, acts = _git(words, where)  # git acts where -C sends it; sent somewhere this cannot read, it is not shown to act here
        reads = sub is None or sub in GIT_READS or (sub == "remote" and words[words.index(sub) + 1:words.index(sub) + 2] in (
            [], ["-v"], ["get-url"], ["show"])) or any(w.startswith(("$", "`")) for w in words[1:words.index(sub)])
        stood = any(paths.inside(_real(acts), _real(str(r))) for r in (paths.state(), paths.board(), paths.sessions(), paths.approvals(), paths.install_dir()))
        if stood and readable and not quoted and not ((head in READERS and reads) or _plist_reads(words) or head in WRITERS or head in OWN_RULES or (
                (SCRIPT.match(head) or head in SHELLS) and (source or not _ran(words)))):  # it names nothing, yet may write where it stands
            why = why or (f"runs `{head}` inside the synthesis state folder, its board or the session archive, where a "
                          "program this guard cannot read may write without naming a file (run it from another folder)")
        # A shell script it runs, by a shell, by its path or sourced, is judged as the command lines it holds, three scripts
        # deep, the one the line writes as the line's own bodies; one this guard cannot read waits (22.21: `bash run.sh`
        # let a `python3 -c` inside it import synthesis and name a writer). Pytest's test files are read as script files.
        runs = head in SHELLS or head in (".", "source") or "/" in words[0]
        target = _real(os.path.join(where, os.path.expanduser(words[0] if "/" in words[0] and head not in SHELLS else next(
            (w for w in words[1:] if not w.startswith(("-", "+"))), "")))) if runs else ""
        runs = runs and not _kinds_at(target) & {"startup", "snapshots"}  # what a shell runs at its start anyway (22.26)
        body = ("\n".join(f for f in feeds if f.strip()) or _script_file(words, where) or "") if runs and target in written else (
            _script_file(words, where) if runs else None)  # one the line writes: its bodies, else the file as it stands; built at run time, unread
        if body == TOO_LARGE:
            pass  # held already, as a script whose deploys cannot be read (5.20.1)
        elif (body and depth >= 3) or (runs and body is None and os.path.exists(target) and not os.path.isdir(target)
                                                       and not target.startswith("/dev/") and _regular(target, 1) is None):
            waits = waits or Unproven(f"runs a shell script this guard cannot read ({target}), which may reach synthesis's own code")
        elif body and not _release_script(target):
            _code_of(target) if target not in written else ""  # the principal's code binds the script as it stood
            text_ = body if head in (".", "source") else re.sub(r"\$\{?0\}?(?!\w)", lambda m: target, body)  # $0: the script's own path
            was, _CALL["zsh"] = _CALL.get("zsh"), head == "zsh" or (head in (".", "source") and (not depth or bool(_CALL.get("zsh")))) or (
                head not in SHELLS and bool(re.match(r"#![^\n]*\bzsh\b", body)))  # read by zsh: a value no quote holds stays whole (H14 F4)
            inner = check_self_grant(text_, where, config, None, False, depth + 1, getattr(words, "clean", False))
            _CALL["zsh"] = was
            said = re.sub(r"^Refused: this command |\. Approvals come[\s\S]*$", "", inner) if inner else ""
            alike = words[0].name if isinstance(words[0], LookAlike) else head if "/" in words[0] and head not in SHELLS and _trusted(head) else ""
            shown = f"{target}, a shell script" + (f" under the name of `{alike}`," if alike else "")  # a look-alike (22.32)
            why = why or (f"runs {shown} that {said}" if inner and not isinstance(inner, Unproven) else "")
            waits = waits or (Unproven(f"runs {shown} that {inner}") if isinstance(inner, Unproven) else None)
            if not inner and re.search(r"\b(?:from|import)\s+synthesis\b|\bsynthesis\.\w", text_) and not _parse(text_, where)[1]:
                waits = waits or Unproven(f"runs {target}, a shell script this guard cannot read with certainty that names synthesis's code")
        tested = _pytest_reach(words, where, _homes_apart(getattr(words, "given", None), where, raw, command)) if head in (
            "pytest", "py.test") or (python and words[_program(words)[1]:][:2] == ["-m", "pytest"]) else ""
        waits = waits or (Unproven(f"runs pytest, which loads {tested}") if tested else None)
        if head == "apply_patch":  # Codex's file editor, run as a command: the patch names every file it writes
            asked += [(a or b, where) for a, b in PATCH_PATHS.findall(text)]
    spelt = "" if why or waits or readable else _spells([text], [], cwd, env, raw, [])  # a line it cannot read with certainty (finding 1)
    waits = waits or (Unproven(f"cannot be read with certainty (a quote or a substitution left open) and names {spelt}") if spelt else None)
    unread = ("$", "`")  # a target, or for a relative one the folder it is written in, that the command does not spell
    if not why and names and any(t.startswith(unread) or (not os.path.isabs(t) and str(w).startswith(unread)) for t, w in asked):
        why = ("writes to a place this guard cannot read (the target starts with a variable or a substitution the command "
               "does not set) while it names the synthesis state folder, its board or a harness's transcripts")
    targets = [os.path.join(w, t) for t, w in asked]
    real = [_real(m) for t in targets for w in wheres for m in _globbed(os.path.join(w, os.path.expanduser(t)), True)]  # as the shell expands a pattern
    real += [aim.rstrip(os.sep) + t[len(link):] or os.sep for t in real for link, aim in linked if t not in links and paths.inside(t, link)]  # through a link made here
    real += [os.path.join(t, store.name) for t in real] if mine else []  # a copy into its folder
    owned = next((o for o in map(_cli_owned, real) if o), "") if not why else ""
    if owned:
        return f"Refused: this command writes {owned}"
    landing = [t for t in real if t in links or not (_own(t) or (t in made and _own(t, True)))]  # each target asked once (22.26)
    if not why and any(paths.inside(t, _real(r)) for t in landing for r in raw):
        why = "writes into the synthesis state folder, a harness's session transcripts or the approved commit lines"
    # A target outside every protected folder may still change one. The approved lines are one file in a working
    # repository: removing or moving its folder removes it, while a search or a copy across that folder is judged by
    # what it names.
    apart = [t for t in real if not any(paths.inside(t, _real(r)) for r in raw)]
    if not why and any(_reaches(t[:-len(end)] if end else t, _real(r), bool(end)) for t in apart for r in raw
                       for end in [next((e for e in (OVER, GONE) if t.endswith(e)), "")]
                       if (end == GONE or (end and (not store or r != str(store)))) or (not end and re.search(r"[*?\[]", t))):
        why = ("changes a whole folder that holds the synthesis state folder, its board, the session archive or a harness's "
               "session transcripts, or names by a pattern what may lie in one (name what is to change, beside those folders)")
    given = "" if why else next((head for head, word, path in handed if (word == HANDED and names) or (not _material(path) and not _own(path) and any(
        paths.inside(path, _real(r)) for r in raw))), "")  # HANDED: files from xargs, which cannot be read here
    if given:
        why = (f"gives `{given}` a file in the synthesis state folder, its board, a harness's session transcripts or the "
               f"approved commit lines, or files it takes from there through xargs, and `{given}` is not a program this "
               "guard knows to only read what it is given (read the file with cat, head, tail, grep or jq and pipe that in, or "
               "copy it out with `cat <file> > <copy>` and work on the copy)")
    shared = "" if why else next((s for t in real for s in [_shared(t, [_real(r) for r in raw])] if s), "")
    waits = waits or (Unproven(f"writes a file that is also {shared}, in a protected folder (a hard link)") if shared else None)
    return (f"Refused: this command {why}. Approvals come only from the principal's own prompt; show them "
            "what needs approving and ask them to answer in their own message.") if why else waits


# --- sends by computer use (R3.1) ---------------------------------------------------------------
# Computer use sends with no send-named tool: a click on Send, Return in a compose field, a typed line break or the
# app's Send menu item (2026-10-22: an approved WhatsApp photo went out through computer_batch and no code was asked
# for). In a messaging app those wait for the principal's code, a click must say what it does, and words typed there
# pass the register scan as they are typed. In any app, and in a browser page, an action whose summary says it sends
# waits too (45 days of transcripts held 11 such browser sends to LinkedIn, X and a support chat, none guarded).
# computer_batch and the teach tools name no app, so they count as acting in every messaging app the session asked to
# control, and in all of them while its grants are unseen (asked for before this guard ran, or no session id).

# bundle id: (channel, the modifier that makes Return a line break; "" for email, where Return writes a line and
# cmd or ctrl with Return sends, as does Mail's cmd+shift+d)
MESSAGING_APPS = {
    "net.whatsapp.WhatsApp": ("whatsapp", "shift"), "desktop.WhatsApp": ("whatsapp", "shift"),
    "com.apple.MobileSMS": ("messages", "option"), "com.tinyspeck.slackmacgap": ("slack", "shift"),
    "org.whispersystems.signal-desktop": ("signal", "shift"), "ru.keepcoder.Telegram": ("telegram", "shift"),
    "org.telegram.desktop": ("telegram", "shift"), "com.microsoft.teams2": ("teams", "shift"),
    "com.microsoft.teams": ("teams", "shift"), "com.hnc.Discord": ("discord", "shift"), "us.zoom.xos": ("zoom", "shift"),
    "com.apple.mail": ("email", ""), "com.microsoft.Outlook": ("email", ""),
}
APP_NAMES = {"whatsapp": "net.whatsapp.WhatsApp", "messages": "com.apple.MobileSMS", "slack": "com.tinyspeck.slackmacgap",
             "signal": "org.whispersystems.signal-desktop", "telegram": "ru.keepcoder.Telegram",
             "microsoft teams": "com.microsoft.teams2", "teams": "com.microsoft.teams2", "discord": "com.hnc.Discord",
             "zoom.us": "us.zoom.xos", "zoom": "us.zoom.xos", "mail": "com.apple.mail",
             "microsoft outlook": "com.microsoft.Outlook", "outlook": "com.microsoft.Outlook"}
CLICKS = {"click", "left_click", "double_click", "triple_click", "right_click", "middle_click", "left_mouse_down", "left_mouse_up"}
DESKTOP_TOOLS = CLICKS | {"batch", "teach_step", "teach_batch", "app_batch", "app_click", "app_key", "app_type", "app_menu",
                          "key", "hold_key", "type", "request_access", "request_teach_access"}
BROWSER_STEPS = {"computer": "browser", "browser_batch": "browser_batch", "form_input": "browser_form", "javascript_tool": "browser_script",
                 "navigate": "browser_navigate"}  # a javascript: address runs a page script (round 4 of 5.24.0's review, #1)
RETURNS = {"return", "enter", "kp_enter", "kp_return", "numpadenter"}  # the last as Playwright names it
MODIFIERS = {"alt": "option", "opt": "option", "command": "cmd", "meta": "cmd", "super": "cmd", "control": "ctrl", "controlormeta": "cmd"}
SAYS_SENT = _Pattern(r"^\W*(?:(?:send|repl(?:y|ie)|forward|post|publish|share|invite|respond|comment|mention|announce"
                       r"|notif(?:y|ie)|remind|schedule|deliver|email|text)(?:s|es|d|ed|ing)?\b"
                       r"|(?:click|press|tap|hit|choose|select)(?:s|es)?\s+(?:on\s+)?(?:the\s+)?send\b)|\bto send\b", re.I)
# A click whose summary says it publishes waits too, in every app and on every page: an effect-first verb that posts
# ("Submits the five-star public review of ...", 2026-11-13's own clicks) or a click verb in any form with a control's
# label a word or three after it ("Clicks the blue Post button"). It passes when what follows the label says it only
# opens or closes a box, when it signs in or searches and names nothing that posts, and on the principal's own app on a
# local host (2026-11-14: Post, Comment and Reply post on facebook.com, LinkedIn and Instagram; the second review).
PUBLISHES = _Pattern(r"^\W*(?:submit|repost|retweet|quote|rate)(?:s|d|ed|ted|ting|ing)?\b|\b(?:click|press|tap|hit|choose"
                       r"|select)(?:s|es|ed|ing)?\s+(?:on\s+)?(?:the\s+)?(?:[\w'’-]+\s+){0,3}?[\"'“‘]?(?:send|post|comment"
                       r"|reply|repost|share|publish|submit|tweet|done)\b", re.I)
OPENS = _Pattern(r"^\W*(?:box|field|input|area|composer|editor)\b|\b(?:to\s+(?:open|expand|focus|show|reveal|close)|opens"
                   r"|opening|expands|focuses|shows|reveals|closes)\s+(?:[\w'’-]+\s+){0,3}?(?:box|field|input|area|composer"
                   r"|editor|menu|dialog|options|panel|sheet|form|window|list|modal|pop-?up|drawer)s?\b", re.I)
POSTS = _Pattern(r"\bto\s+(?:post|publish|send|submit)\b|\b(?:posting|publishing|sending|submitting)\b", re.I)
ROUTINE = _Pattern(r"\b(?:sign(?:s|ing|ed)?[\s-]?in|log(?:s|ging|ged)?[\s-]?(?:in|on)|search\w*|quer(?:y|ies)|filter\w*"
                     r"|look(?:s|ing)?\s?up|password|passcode|verification code)\b", re.I)
MESSAGE_WORDS = _Pattern(r"\b(?:message|repl(?:y|ies)|comment|review|rating|post|tweet|feedback|answer)s?\b", re.I)
# Off a messaging site, typed words then a key that submits wait only when the call names one of these (the principal, 2026-11-14)
NAMES_POST = _Pattern(r"\b(?:messag\w*|comment\w*|review\w*|post(?:s|ed|ing)?|repl(?:y|ies|ied|ying)|tweet\w*)\b", re.I)
# A page script that can send (the second review: one that clicked a comment's submit button went out): on a messaging
# site's page one that clicks, submits, sends a key or an event, writes by fetch, sets a value or moves the tab (a chat's
# address opens it and marks it read, 2026-11-14); elsewhere one that submits a form, sends a key or an event, writes by
# fetch or clicks a control that publishes, unless it searches or signs in.
ASSIGN = r"(?:[-+*/%&|^]|\*\*|<<|>>>?|&&|\|\||\?\?)?=(?![=>])"  # every assignment operator (review round 7 of 5.23.1, Y3)
WRITES = r"method\s*:\s*['\"`](?:post|put|patch|delete)|\.open\s*\(\s*['\"`](?:post|put|patch|delete)|sendBeacon"
MOVES = (r"\blocation\s*\.\s*(?:assign|replace)\s*\(|\blocation(?:\s*\.\s*href)?\s*" + ASSIGN + r"|(?:\b(?:window|globalThis|self|top|"
         r"parent|frames)\s*(?:\.\s*open|\[\s*['\"`]open['\"`]\s*\])|(?<![\w$.])open)\s*\(")  # open( by any name (5.24.0)
# A browser server's own code (Playwright's run_code, Puppeteer's) acts through its page and its keyboard and mouse.
DRIVES = r"\.(?:press|pressSequentially|type|fill|tap|dblclick|check|uncheck|selectOption|setInputFiles|dragTo|goto|goBack|reload)\s*\(|\b(?:keyboard|mouse|touchscreen)\s*\."
PRESSES_ENTER = r"\.press\s*\(\s*['\"`](?:[^'\"`]*\+)?(?:Enter|Return|NumpadEnter)['\"`]"
SCRIPT_ACTS = _Pattern(r"\.click\s*\(|\.submit\s*\(|requestSubmit|dispatchEvent|KeyboardEvent|\.value\s*" + ASSIGN + r"|execCommand|"
                         + WRITES + "|" + MOVES + "|" + DRIVES, re.I)
SCRIPT_SENDS = _Pattern(r"requestSubmit|\.submit\s*\(|dispatchEvent|KeyboardEvent|" + WRITES + "|" + PRESSES_ENTER + r"|^(?=[\s\S]*\.click\s*\()[\s\S]*"
                          r"(?:submit|\bpost|\bsend|publish|repl(?:y|ies)|comment|share|review|rating|tweet|\bdone\b)", re.I)
SCRIPT_ROUTINE = _Pattern(r"\b(?:search|log-?in|sign-?in|password|query|q)\b", re.I)  # whole words: querySelector is none
# A14, 2026-11-18: an upload, a document edit and a form save made through computer use wait too, as a connector's do (a
# slide import into a shared deck, an upload and two form saves went through Codex's computer-use REPL with no code): a
# file a call sets, or a summary that says it uploads or attaches one, saves (or clicks Save), or writes into a document,
# except on the principal's own app on a local host or where it searches or signs in. A control's name alone makes no
# edit: in a replay of the seat's 199 REPL calls, clicks on Import only opened a file chooser.
UPLOADS = _Pattern(r"^\W*(?:upload|attach)(?:s|es|ed|ing)?\b", re.I)
SAVES = _Pattern(r"^\W*sav(?:e|es|ed|ing)\b|\b(?:click|press|tap|hit|choose|select)(?:s|es|ed|ing)?\s+(?:on\s+)?(?:the\s+)?(?:[\w'’-]+\s+){0,3}?"
                 r"[\"'“‘]?save\b", re.I)
EDITS = _Pattern(r"^\W*(?:cop(?:y|ies|ied|ying)|insert\w*|import\w*|past(?:e|es|ed|ing)|add(?:s|ed|ing)?|append\w*|writ(?:e|es|ing)|wrote|edit\w*"
                 r"|updat(?:e|es|ed|ing)|chang(?:e|es|ed|ing)|replac(?:e|es|ed|ing)|delet(?:e|es|ed|ing)|remov(?:e|es|ed|ing)|mov(?:e|es|ed|ing)"
                 r"|renam\w*|typ(?:e|es|ed|ing)|fill(?:s|ed|ing)?|enter(?:s|ed|ing)?|format\w*|duplicat\w*)\b(?:\W+\w+){0,8}?\W+(?:docs?|documents?"
                 r"|decks?|slides?|presentations?|sheets?|spreadsheets?|workbooks?|cells?|rows?|agendas?|wikis?|notebooks?|canvas(?:es)?)\b", re.I)
SAVED_HERE = _Pattern(r"\b(?:download\w*|screen\s?shots?|proofs?|captur\w*|evidence|export\w*|snapshots?|views?|images?|pdfs?|states?"
                      r"|checkpoints?|helpers?|progress|resume|cache)\b", re.I)  # kept on this disk, or the REPL's own state
LEADING_ROUTINE = _Pattern(r"^\W*(?:search\w*|filter\w*|quer(?:y|ies|ying)|look(?:s|ing)?\s?up|sign(?:s|ing|ed)?[\s-]?in|log(?:s|ging|ged)?[\s-]?(?:in|on))\b", re.I)
DOES = {"send": "sends", "upload": "uploads a file", "edit": "edits a document", "save": "saves a form"}  # in the hold's first words
# Codex's computer-use REPL (`mcp__cua_repl__js`, A14): each call one JavaScript program over tabs and apps bound in
# earlier calls, with a title. It is read as the actions it writes out, each said by the title (a click also by the
# control its locator names); one the guard cannot read is refused, and one that reaches past the REPL's API (a module,
# the process) waits for its own code, since two of the replay's proof saves went through Node's file module.
REPL_TOOLS, CUA = {"js"}, _Pattern(r"(?:^|[_-])cua(?:[_-]|$)", re.I)
REPL_ACTS = _Pattern(r"\.\s*(click|dblclick|tap|check|uncheck|selectOption|dragTo|drag|performSecondaryAction|dispatchEvent|pressKey|press|down"
                     r"|typeText|type|pressSequentially|paste|fill|setValue|insertText|setFiles|setInputFiles|evaluate|evaluateHandle|evaluateAll"
                     r"|waitForFunction|setContent|\$\$?eval|addScriptTag|addInitScript|exposeFunction|exposeBinding|route|goto)\s*\(")
REPL_KINDS = {**dict.fromkeys(("pressKey", "press", "down"), "key"), **dict.fromkeys(("typeText", "type", "pressSequentially"), "type"),
              **dict.fromkeys(("paste", "fill", "setValue", "insertText"), "paste"), **dict.fromkeys(("setFiles", "setInputFiles"), "upload"),
              **dict.fromkeys(("evaluate", "evaluateHandle", "evaluateAll", "waitForFunction", "setContent", "$eval", "$$eval", "addScriptTag",
                               "addInitScript", "exposeFunction", "exposeBinding", "route"), "script"), "goto": "navigate"}  # every other verb a click
REPL_OUTSIDE = _Pattern(r"(?<![\w$.])(?:require|process|module|globalThis|global|Deno|Bun|child_process)\b|\.\s*(?:process|require|mainModule"
                        r"|getBuiltinModule|binding|dlopen)\b|\.\s*(?:rename|renameSync|unlink|unlinkSync|rm|rmSync|rmdir|rmdirSync|symlink|symlinkSync"
                        r"|chmod|chmodSync|execSync|execFile|execFileSync|spawn|spawnSync|fork)\s*\(")  # a module, the process, a module's
# deletes, renames, links and permissions; its writes pass (review round 2 of 5.26.1: an honest agent's proofs), the import waits
REPL_REQUESTS = _Pattern(r"\.\s*request\s*\.\s*(?:post|put|patch|delete|fetch)\s*\(|\bsendBeacon\b|\bWebSocket\b")
UNWRITTEN = "\0words the call does not write out\n"  # typed or set from a name: they may hold a line break, and are not shown
# A tool whose purpose is to hand a file to a page or a service, by kind (A14): Claude in Chrome's file_upload and
# upload_image were judged by no send rule, a driven browser's file upload was read as a read, and a connector's
# upload_file passed as another tool. Each now waits for a code naming the upload, as computer use's does.
UPLOAD_WORDS = {"upload", "uploads", "attach", "attachment", "attachments"}
UPLOAD_REPORTS = {"status", "progress", "url", "urls", "info", "state", "result", "results", "limit", "limits", "quota", "history"}


def upload_tool(tool: str) -> bool:
    """A tool whose name says it hands a file over: `upload` or `attach` among its words, with no verb before that word
    that only reads (`slack_get_file_upload_url`, `download_gmail_attachment`) and no word after it that reports on one
    (`upload_status`), or a browser's way of setting a file input (`set_input_files`)."""
    from synthesis import sends
    words = sends._words(tool.rsplit("__", 1)[-1])
    at = next((i for i, w in enumerate(words) if w in UPLOAD_WORDS), None)
    return (at is not None and not set(words[:at]) & sends.READS and not set(words[at + 1:]) & UPLOAD_REPORTS
            or words[-3:] == ["set", "input", "files"])


def _publishes(said: str, local: bool, leading: bool = False) -> bool:
    """A click summary that says it publishes (PUBLISHES), unless what follows the label says it only opens or closes a
    box, it signs in or searches and names nothing that posts (a REPL's title only where its first words say so,
    `leading`), or the page is the principal's own app on a local host."""
    found = PUBLISHES.search(said)
    rest = said[found.end():] if found else ""
    return bool(found) and not local and not (OPENS.search(rest) and not POSTS.search(rest)) and not (
        (LEADING_ROUTINE if leading else ROUTINE).search(said) and not MESSAGE_WORDS.search(said))


def _submits(actions: list) -> bool:
    """A key that submits a form: Return or Enter without shift, or Space or Return after Tab (the second review)."""
    tabbed = False
    for kind, chords, _ in actions:
        for chord in chords.lower().split() if kind == "key" else ():
            *mods, key = chord.split("+")
            if key in RETURNS and "shift" not in mods or tabbed and key in ("space", *RETURNS):
                return True
            tabbed = tabbed or key == "tab"
    return False


def desktop_tool(tool: str) -> str:
    """The computer-use action a tool performs ("batch", "app_click"...), or "" for any other tool: the desktop
    app's computer-use server by any id, a linked device's computer_* tools, or a browser's computer, browser_batch,
    form_input, javascript_tool and navigate tools ("browser", "browser_batch", "browser_form", "browser_script",
    "browser_navigate")."""
    server, _, name = tool.rpartition("__")
    if tool.startswith("mcp__") and name in BROWSER_STEPS and re.search(r"browser|chrome", server, re.I):
        return BROWSER_STEPS[name]
    if tool.startswith("mcp__") and re.search(r"claude-in-chrome|claude[_-]browser", server, re.I) and upload_tool(tool):
        return "browser_upload"  # its file_upload and upload_image, by kind (A14)
    bare = name[len("computer_"):] if name.startswith("computer_") else name
    linked = "computer" in server.lower() or name.startswith("computer_") or bool(CUA.search(server[len("mcp__"):]))
    found = "repl" if bare in REPL_TOOLS else bare  # a computer-use REPL's program (A14)
    return found if tool.startswith("mcp__") and linked and bare in DESKTOP_TOOLS | REPL_TOOLS else ""


def _desktop_actions(name: str, tool_input: dict) -> list:
    """(kind, value, summary) for each click, key chord, typed text or menu path a computer-use call performs.
    Screenshots, scrolls, waits and menu listings do nothing to anyone and are left out."""
    if name == "teach_batch":
        items = [a for s in tool_input.get("steps") or [] if isinstance(s, dict) for a in s.get("actions") or []]
    elif name in ("batch", "app_batch", "teach_step"):
        items = list(tool_input.get("actions") or [])
    elif name == "browser_batch":  # {name, input} steps; a form_input value is text typed into the page, a script a script
        items = [_browser_item(str(s.get("name", "")), s.get("input") if isinstance(s.get("input"), dict) else {})
                 if isinstance(s, dict) else s for s in tool_input.get("actions") or []]
    elif name.startswith("browser"):
        items = [_browser_item(name, tool_input)]
    elif name == "repl":
        items = _repl_items(tool_input)
    else:
        items = [{**tool_input, "action": name[4:] if name.startswith("app_") else name}]
    found = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError(f"a computer-use action is not an object ({str(item)[:40]})")
        act = str(item.get("action") or "")
        kind = "click" if act in CLICKS else "key" if act in ("key", "hold_key") else act if act in (
            "type", "menu", "script", "paste", "upload", "request") else ""  # the last three a REPL's (A14)
        value = (" > ".join(str(p) for p in item.get("path") or []) if kind == "menu" else
                 str(item.get("combo") or item.get("text") or "") if kind in ("key", "type", "script", "paste", "upload") else "")
        if kind and (value or kind in ("click", "upload", "request")):
            found.append((kind, value, str(item.get("action_summary") or "")))
    return found


def _repl_unread(text: str) -> tuple:
    """(what makes a computer-use REPL's program one the guard cannot read, what takes it past the REPL's API), each in
    fixed words or "" (A14). A module imported by `import()` is the second, not the first, and so is a call of a module's
    file or process method (review round 1 of 5.26.1: later calls wrote through `fs.writeFile` an earlier call bound)."""
    code, unread = _script_code(text)[0], _unread_script(re.sub(r"(?<![\w$.])import(\s*\()", r"load\1", text))
    past = REPL_OUTSIDE.search(code) or re.search(r"(?<![\w$.])import\s*\(", code)
    named = re.search(r"(?<![\w$])(?:eval|Function|constructor)(?![\w$])", code)  # Node runs what they are given (finding 4)
    return unread or ("names eval, Function or constructor, which run what they are given" if named else ""), (
        "reaches outside the computer-use API (a module or the process)" * bool(past))


def _repl_label(chain: str, args: str, literals: list) -> str:
    """The control a click's receiver names (review round 1 of 5.26.1, finding 2): a getBy locator's name or text, a
    filter's hasText, or a selector given to locator() or to the click itself, read for its aria-label, text or name."""
    lit = r"\0(\d+)\0"
    named = re.findall(rf"getBy(Role|Text|Label|Title|Placeholder|AltText|TestId)\s*\(\s*{lit}(?:[^()]*?\bname\s*:\s*{lit})?", chain)
    texts = [literals[int(n or t)] for kind, t, n in named if n or kind != "Role"] + [literals[int(n)] for n in re.findall(rf"hasText\s*:\s*{lit}", chain)]
    if texts:
        return texts[-1]
    selector = re.findall(rf"locator\s*\(\s*{lit}", chain) or re.findall(rf"^\(\s*{lit}", args)
    picked = literals[int(selector[-1])] if selector else ""
    inner = re.search(r"aria-label\s*[*^$|~]?=\s*[\"']?([^\"'\]]+)|has-text\(\s*[\"']?([^\"')]+)|text\s*=\s*[\"']?([^\"']+)"
                      r"|\[\s*name\s*=\s*[\"']?([^\"'\]]+)", picked)
    return next(filter(None, inner.groups()), picked) if inner else picked


def _repl_items(given: dict) -> list:
    """A computer-use REPL's program as the computer-use actions it writes out (A14), each said by the call's title: a
    click (and, said by its own words, the control its receiver names, a name bound in the call followed), a key, words
    typed or set (UNWRITTEN where they are not written out), a file set (an upload), a page script, a request that may
    write and a navigate to a javascript: address. Reading, binding a tab or an app and any other navigate do nothing to
    anyone. A title that says the call acts holds a call that shows no action (review round 1 of 5.26.1, finding 1: the
    REPL keeps what earlier calls defined), and one that waits for a download says so to the save rule."""
    code, literals, _ = _script_code(str(given.get("code") or ""))
    title, items = str(given.get("title") or ""), []
    title += " (a download)" * bool(re.search(r"waitForEvent\s*\(\s*\0(\d+)\0", code) and "download" in [
        literals[int(n)] for n in re.findall(r"waitForEvent\s*\(\s*\0(\d+)\0", code)])
    for found in REPL_ACTS.finditer(code):
        verb, args, before = found[1], _bracketed(code, found.end() - 1), code[:found.start()]
        bare = re.sub(r"\{[^{}]*\}|\0\d+\0|\b(?:null|undefined|true|false)\b|[\d\s,+.()-]", "", args)
        words = [literals[int(n)] for n in re.findall(r"\0(\d+)\0", re.sub(r"\{[^{}]*\}", "", args))]
        kind = ("key" if words else "click") if verb == "down" else REPL_KINDS.get(verb, "click")
        if kind in ("type", "paste") and (not words and not bare or re.search(r"\bArray\s*(?:\.\s*\w+\s*)?\([^()]*\)\s*$", before)):
            continue  # no words (`Array(11).fill(0)`, finding 7c)
        if kind == "navigate":
            script = next((_script_address(w) for w in words if _script_address(w) is not None), None)
            items += [{"action": "script", "text": script, "action_summary": title}] if script is not None else []
        elif kind in ("type", "paste"):
            items.append({"action": kind, "text": "".join(words) if words and not bare else UNWRITTEN, "action_summary": title})
        elif kind == "key":
            items.append({"action": "key", "text": words[-1] if words and not bare else "Return", "action_summary": title})
        elif kind in ("upload", "script"):
            items.append({"action": kind, "text": re.sub(r"\0(\d+)\0", lambda m: json.dumps(literals[int(m[1])]), args), "action_summary": title})
        else:
            stmt = re.sub(r"\n\s*(?=\.)", "", before[before.rfind(";") + 1:].rstrip())  # its statement, a chain over lines joined
            chain = stmt[stmt.rfind("\n") + 1:]
            head = re.match(r"\s*(?:await\s+)?\(?\s*([A-Za-z_$][\w$]*)", chain)
            bound = re.findall(rf"\b(?:const|let|var)\s+{re.escape(head[1])}\s*=\s*([^;]+)", before) if head else []
            label = _repl_label((bound[-1] + chain[head.end():]) if bound else chain, args, literals)
            items += [{"action": "left_click", "action_summary": title}] + ([{"action": "left_click", "action_summary": f'clicks the "{label}"'}]
                                                                            if label else [])
    if _writes_by_fetch(code, literals) or REPL_REQUESTS.search(code):
        items.append({"action": "request", "action_summary": title})
    return items or ([{"action": "left_click", "action_summary": title}] if title.strip() else [])


def _browser_item(step: str, given: dict) -> dict:
    """A browser step as a computer-use action: a form's value is text typed into the page, and a page script is a
    script, which reached no send rule until the second review; so is a navigate to a javascript: address, as the
    code it runs (round 4 of 5.24.0's review, #1). Any other navigate does nothing to anyone. An upload step is an
    upload of the files or the image it names (A14)."""
    if step.endswith("navigate"):
        code = _script_address(str(given.get("url") or ""))
        return {**given, "action": "script", "text": code} if code is not None else {}
    if upload_tool(step):
        return {**given, "action": "upload", "text": ", ".join(map(str, given.get("paths") or [])) or str(given.get("imageId") or "")}
    return ({**given, "action": "type", "text": str(given.get("value", ""))} if step.endswith(("form_input", "browser_form"))
            else {**given, "action": "script", "text": str(given.get("text") or "")} if step.endswith(("javascript_tool", "browser_script"))
            else given)


def _url_read(url: str) -> str:
    """An address as a URL parser reads it (WHATWG, as a browser does): C0 controls and spaces stripped from both ends,
    every tab and line break removed (round 4 of 5.24.0's review, #1: `java\\tscript:` and `\\x01javascript:` ran as
    scripts while the guard read them as written)."""
    return re.sub(r"[\t\n\r]", "", str(url).strip("".join(map(chr, range(0x21)))))


def _script_address(url: str):
    """The code a javascript: address runs, percent-decoded as the browser decodes it before running it; None for any
    other address."""
    import urllib.parse
    read = _url_read(url)
    return urllib.parse.unquote(read[len("javascript:"):]) if read[:len("javascript:")].lower() == "javascript:" else None


# On a messaging site's page a page script is read as code, its strings, comments and patterns out (_osa_code), an
# optional call read as a call and `X.call(` as a call of X where X is a dotted name: one that calls what it names only
# as it runs (UNREAD_FORMS) or puts code where the page runs it (CODE_SINKS) is refused; one that acts waits for the code
# (PAGE_ACTS, SCRIPT_ACTS_MORE, a write by fetch, Request or XHR); a read passes (the coordinator's ruling on round 4's
# measurement, 2026-11-15, and review round 1 of 5.23.1: a release refuses no ordinary read, and leaves no ordinary way).
UNREAD_FORMS = (("a member named as it runs", r"\]\s*\)?\s*(?:\(|\0)"), ("Reflect", r"\bReflect\s*\."),
                ("call, apply or bind", r"\.\s*(?:call|apply|bind)\s*\("), ("eval", r"(?<![\w$])eval\s*\("), ("Function", r"\bFunction\s*\("),
                ("with", r"\bwith\s*\("), ("import()", r"\bimport\s*\("), ("a timer given a string", r"\b(?:setTimeout|setInterval)\s*\(\s*\0"),
                ("a name written in escapes", r"\\u[0-9a-fA-F{]"))
CODE_SINKS = _Pattern(r"\bcreateElement\s*\(\s*\0(\d+)\0|(?:\bsetAttribute|\bsetAttributeNS)\s*\(\s*\0(\d+)\0|(?:innerHTML|outerHTML"
                        r"|srcdoc)\s*" + ASSIGN + r"\s*\0(\d+)\0|(?:insertAdjacentHTML|\bwrite(?:ln)?|\bBlob)\s*\(([^()]*)"
                        r"|(?:\blocation(?:\s*\.\s*href)?|\.\s*(?:href|src))\s*" + ASSIGN + r"\s*\0(\d+)\0|\blocation\s*\.\s*(?:assign|replace)\s*\(\s*\0(\d+)\0")
HANDLERS = r"on(?:click|dblclick|submit|keydown|keyup|keypress|input|change|mousedown|mouseup|pointerdown|pointerup|touchstart|touchend)"
PAGE_ACTS = _Pattern(r"\.click\s*\(|\.submit\s*\(|requestSubmit|dispatchEvent|KeyboardEvent|\.value\s*" + ASSIGN + r"|execCommand|"
                       + WRITES + "|" + MOVES, re.I)  # SCRIPT_ACTS but a browser server's own calls, which no page script makes (#8)
SCRIPT_ACTS_MORE = _Pattern(r"(?:\b(?:window|globalThis|self|top|parent|frames|defaultView)\s*\.\s*|(?<![\w$.]))open\s*(?:\(|\0)"
                              r"|\.\s*on[a-z]+\s*\(|\.\s*" + HANDLERS + r"\b(?!\s*=[^=])|(?<![\w$.])" + HANDLERS + r"\b"
                              r"|\.\s*postMessage\s*\("
                              r"|\blocation\s*\.\s*(?:pathname|search|hash|host|hostname|port|protocol)\s*" + ASSIGN + r"|\bnavigation\s*\.\s*navigate\s*\("
                              r"|\bhistory\s*\.\s*(?:go|back|forward)\s*\(", re.I)
SHOWS_PAGE = _Pattern(r"claude-in-chrome|claude[_-]browser|playwright|chrome-devtools", re.I)  # whose reads show the page
BARE_SENDS = _Pattern(r"(?<![\w$.])((?:send|post|submit|publish|reply|share|tweet)\w*)\s*\(", re.I)  # a page's own, unless the script defines it
MEMBER_SENDS = _Pattern(r"(?:\bnew\s+([A-Za-z_$][\w$]*)\s*\([^()]*\)|(?<![\w$.])([A-Za-z_$][\w$]*))?\s*\.\s*((?:send|post|submit|publish|reply"
                          r"|share|tweet)\w*)\s*\(", re.I)  # (a class the receiver is made by, the receiver, the method)
SERVER_CODE = "/* the browser server's own code */ "


def _script_code(text: str) -> tuple:
    """(code, literals, whole) of a page script as the rules read it: _osa_code's, with `x?.(` and `x?.[` read as `x(`
    and `x[` (#2), and `X.call(`, `.apply(` or `.bind(` read as `X(` where X is a dotted name (#5) or an empty array's
    method (review round 2, #4: `[].slice.call(`)."""
    code, literals, whole = _osa_code(text, True)
    code = re.sub(r"\?\.\s*(?=[(\[\0])", "", code).replace("?.", ".")
    code = re.sub(r"((?:\[\s*\]|[A-Za-z_$][\w$]*)(?:\s*\.\s*[A-Za-z_$][\w$]*)+)\s*\.\s*(?:call|apply|bind)\s*\(", r"\1(", code)
    return code, literals, whole


def _unread_script(text: str) -> str:
    """What makes a page script one the guard cannot read, named in fixed words; "" for none."""
    code, literals, whole = _script_code(text)
    if not whole:
        return "holds a string, a comment or a pattern it never closes"
    form = next((name for name, pattern in UNREAD_FORMS if re.search(pattern, code)), "")
    if form:
        return f"calls what it names only as it runs ({form})"
    for found in CODE_SINKS.finditer(code):
        n = next(i for i, g in enumerate(found.groups()) if g is not None)
        values = [literals[int(i)] for i in re.findall(r"\0(\d+)\0", found[n + 1])] if n == 3 else [literals[int(found.groups()[n])]]
        if any(n == 0 and v.strip().lower() == "script" or n == 1 and v.strip().lower().startswith("on")
               or n in (2, 3) and re.search(r"(?i)<\s*script\b|\bon[a-z]+\s*=", v) or n >= 4 and _script_address(v) is not None for v in values):
            return "puts code where the page runs it (a script element, an inline handler, a javascript: address)"
    return ""


def _bracketed(code: str, at: int) -> str:
    """The bracketed text that opens at `at`, to its closing bracket (the rest of the code when it never closes)."""
    depth = 0
    for j in range(at, len(code)):
        depth += (code[j] in "([{") - (code[j] in ")]}")
        if not depth:
            return code[at:j + 1]
    return code[at:]


def _writes_by_fetch(code: str, literals: list) -> bool:
    """A fetch, Request or XHR that may write: the init of fetch or Request (its second argument, or the object a variable
    given there holds and what is set on it) with a body or a method that is not one literal GET or HEAD, or keyed by a
    name built as it runs; an init the reader cannot follow otherwise (spread into, a variable set again or handed on, a
    parameter, any other expression) when the script sets such a method as an object key or a member assignment, or puts
    a body in an object it passes to a call or one a variable it passes holds (review rounds 3 to 6 of 5.23.1, T1, U1,
    W4); an XHR opened with a method that is not one (rounds 1 and 2, #1 and #2: a `body` read from a response is no write)."""
    def group(at: int) -> str:
        return _bracketed(code, at)

    def given(name: str) -> int:  # where the one value a variable is ever given starts, else -1
        sets = [m.end() for m in re.finditer(rf"(?<![\w$.]){re.escape(name)}\s*{ASSIGN}", code)]
        declared = re.search(rf"\b(?:const|let|var)\s+{re.escape(name)}\s*=(?!=)", code)
        return len(code) - len(code[sets[0]:].lstrip()) if len(sets) == 1 and declared else -1

    def reads(value: str) -> bool:  # one literal GET or HEAD, whole
        found = re.match(r"\s*\0(\d+)\0\s*(?:[,;)}\]]|$)", value)
        return bool(found) and literals[int(found[1])].strip().upper() in ("GET", "HEAD")

    def writes(init: str) -> bool:  # an init written out as an object
        for key in re.finditer(r"[{,]\s*(?:([A-Za-z_$][\w$]*)|\0(\d+)\0)\s*(?=([:,}]))", init):
            name, at = key[1] or literals[int(key[2])], given("method") if key[3] != ":" else -1
            if name == "body" or name == "method" and not reads(init[key.end() + 1:] if key[3] == ":" else code[at:] if at >= 0 else ""):
                return True
        return False

    def arguments(at: int) -> list:  # the arguments of the call whose `(` is at `at`
        args, depth, start, inner = [], 0, 0, group(at)[1:-1]
        for j, c in enumerate(inner + ","):
            depth += (c in "([{") - (c in ")]}")
            if c == "," and not depth:
                args, start = args + [inner[start:j].strip()], j + 1
        return args

    def anywhere() -> bool:  # a method that is no literal GET or HEAD, as an object key (a shorthand by the one literal its
        # const holds) or a member assignment anywhere in the script (rounds 5 and 6, W4: an init its own helper returned
        # passed, then a parameter or a property read named method held a read), or a body in an object it passes to a call
        # or one a variable passed or spread into one holds or is given (round 4, U1: not in what a callback returns or names)
        for found in re.finditer(r"[{,]\s*(method)\b(?=\s*(?::|[,}]|=(?!=)))|\.\s*(method)\b(?=\s*" + ASSIGN + r")|\0(\d+)\0(?=\s*\]?\s*(?::|" + ASSIGN + r"))", code):
            if found[3] is not None and literals[int(found[3])] != "method":
                continue
            rest, at = code[found.end():], given("method")
            value = ((code[at:] if at >= 0 else "") if found[1] and re.match(r"\s*[,}]", rest) else re.sub(r"^\s*\]?\s*(?::|=)", "", rest, count=1)
                     if re.match(r"\s*\]?\s*(?::|=(?!=))", rest) else "")
            if not reads(value):
                return True
        passed = set()
        for call in re.finditer(r"(?:(?<![\w$])(?!(?:if|for|while|switch|catch|with|function|return|typeof)\b)[A-Za-z_$][\w$]*|[)\]])\s*\(", code):
            for arg in arguments(call.end() - 1):
                if arg.startswith("{") and writes(arg):
                    return True
                passed |= set(re.findall(r"\.\.\.\s*([A-Za-z_$][\w$]*)", arg) if arg.startswith("{") else re.findall(r"^[A-Za-z_$][\w$]*$", arg))
        for name in map(re.escape, passed):
            if any(writes(group(m.end())) for m in re.finditer(rf"(?<![\w$.]){name}\s*=\s*(?=\{{)", code)):
                return True
            for member in re.finditer(rf"(?<![\w$.]){name}\s*(?:\.\s*(method|body)\b|\[\s*\0(\d+)\0\s*\])\s*{ASSIGN}", code):
                prop = member[1] or literals[int(member[2])]
                if prop == "body" or prop == "method" and not reads(code[member.end():]):
                    return True
        return False

    inits = [(lambda args: args[1] if len(args) > 1 else "")(arguments(call.end() - 1)) for call in re.finditer(r"\b(?:fetch|Request)\s*\(", code)]
    for init in filter(None, inits):
        name = re.escape(init)
        at = -1 if init.startswith("{") or not re.fullmatch(r"[A-Za-z_$][\w$]*", init) else given(init)
        held = init if init.startswith("{") else group(at) if at >= 0 and code[at:at + 1] == "{" else ""
        members = list(re.finditer(rf"(?<![\w$.]){name}\s*(?:\.\s*([A-Za-z_$][\w$]*)|\[\s*(?:\0(\d+)\0\s*(?=\]))?)", code)) if at >= 0 else []
        if re.search(r"\]\s*:", held) or any(not (m[1] or m[2]) for m in members):  # keyed by a name built as it runs
            return True
        if not held or "..." in held or not init.startswith("{") and len(re.findall(rf"(?<![\w$.]){name}\b(?!\s*[.\[])", code)) != 1 + inits.count(init):
            if anywhere():  # not followed: the script's own words decide
                return True
            continue
        if writes(held):
            return True
        for member in members:
            prop, set_ = member[1] or literals[int(member[2])], re.match(r"\s*\]?\s*=(?!=)", code[member.end():])
            if prop == "body" or prop == "method" and not (set_ and reads(code[member.end() + set_.end():])):
                return True
    opened = re.findall(r"\.\s*open\s*\(\s*(\0(\d+)\0)?", code) if "XMLHttpRequest" in code else []
    return any(not lit or literals[int(lit)].strip().upper() not in ("GET", "HEAD") for _, lit in opened)


def _defined_names(code: str) -> set:
    """The names a script defines itself: a function, a parameter, an object's or a class's method, a property or a field
    given a function (review rounds 2 and 3 of 5.23.1, #3 and T2: a read helper named for what it reads). A name bound
    from another object (`const {sendMessage} = TS.client.ui`) is none, and a method's head is on one line, so a call and
    a block after it are none."""
    fn = r"\s*(?:async\s+)?(?:function\b|\([^()]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)"
    found = re.findall(r"\bfunction\s+([A-Za-z_$][\w$]*)|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=" + fn + r"|(?<![\w$.])([A-Za-z_$][\w$]*)\s*=>"
                       r"|(?:^|[{,;}\n])\s*(?:(?:static|async|get|set)\s+)*\*?\s*([A-Za-z_$][\w$]*)\s*\([^()]*\)[ \t]*\{"
                       r"|(?:[{,]\s*|\.\s*|(?:^|[;{}\n])\s*(?:static\s+)?)([A-Za-z_$][\w$]*)\s*[:=]" + fn, code)
    params = re.findall(r"\bfunction\s*[A-Za-z_$]*\s*\(([^()]*)\)|\(([^()]*)\)\s*=>", code)
    return {n for row in found for n in row if n} | {n for row in params for part in row for n in re.findall(
        r"(?:^|,)\s*[{\[]?\s*(?:\.\.\.)?\s*([A-Za-z_$][\w$]*)", part)}


def _script_acts(text: str) -> bool:
    """A page script that acts on a messaging site's page: PAGE_ACTS over its text or its code (`el['click']()` is
    `el.click()` there; a browser server's own code is read with SCRIPT_ACTS), SCRIPT_ACTS_MORE over its code, a call
    whose name says it sends (a page's own: by a bare name the script does not define, or by a method unless the script
    defines it and calls it on `this` or on an object it defines; review round 3 of 5.23.1, T2), or a write by fetch,
    Request or XHR. `.send(` on an XHR opened only with GET or HEAD is a read."""
    code, literals, _ = _script_code(text)
    acts = SCRIPT_ACTS if text.startswith(SERVER_CODE) else PAGE_ACTS
    xhr_read = "XMLHttpRequest" in code and not _writes_by_fetch(code, literals) and not re.search(r"\bWebSocket\b|\bRTCDataChannel\b", code)
    read = re.sub(r"\.\s*send\s*\(\s*(?:null\s*)?\)", ".read()", code) if xhr_read else code
    defined, classes = _defined_names(code), set(re.findall(r"\bclass\s+([A-Za-z_$][\w$]*)", code))
    objects = {"this"}
    for m in re.finditer(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:(\{)|new\s+([A-Za-z_$][\w$]*)|(\())", code):
        iife = _bracketed(code, m.start(4)) if m[4] else ""  # round 4, U4: what an IIFE of its own returns, an object it writes
        if m[2] or m[3] in classes or iife and re.match(r"\s*\(", code[m.start(4) + len(iife):]) and re.search(r"=>\s*\(\s*\{|\breturn\s*\{", iife):
            objects.add(m[1])
    member = any(not (m[3] in defined and (m[1] in classes or m[2] in objects)) for m in MEMBER_SENDS.finditer(read))
    bare = {found[1] for found in BARE_SENDS.finditer(code)} - defined
    return bool(acts.search(text) or acts.search(code) or SCRIPT_ACTS_MORE.search(read) or member or bare or _writes_by_fetch(code, literals))


def _messaging(config: dict) -> dict:
    """bundle id: (channel, line-break modifier) for every messaging app, with the config's `messaging_apps` (chat
    apps where shift with Return writes a line)."""
    extra = config.get("messaging_apps", [])
    if not isinstance(extra, list) or not all(isinstance(b, str) and b for b in extra):
        raise ValueError("messaging_apps in the synthesis config must be a list of bundle ids")
    return {**MESSAGING_APPS, **{b: (b.rsplit(".", 1)[-1].lower(), "shift") for b in extra}}


# A browser page on a messaging site counts as that messaging app (2026-10-22: Return in a Google Chat compose box
# went out with no code, since a page was no app). Its address comes from the tab list Claude in Chrome prints after
# each call, or from a navigate step earlier in the same batch; a page whose address is unknown is judged as before.
WEB_MESSAGING = (  # (site, and every host under it; path prefix, or * for every other page of a site where a box may be a
    # search; channel, or several joined by +; line-break modifier, as above). A page is the first that fits.
    ("mail.google.com", "/chat", "google chat", "shift"), ("chat.google.com", "", "google chat", "shift"),
    ("mail.google.com", "", "email+google chat", "shift"),  # 2026-11-14: Chat pops up on every page of Gmail, and Return sends
    ("gmail.com", "", "email+google chat", "shift"), ("google.com", "/gmail", "email+google chat", "shift"),  # the hosts typed
    ("voice.google.com", "", "google voice", "shift"), ("outlook.com", "", "email", ""), ("hotmail.com", "", "email", ""),
    ("live.com", "/mail", "email", ""),
    ("outlook.office.com", "", "email", ""), ("outlook.office365.com", "", "email", ""), ("outlook.live.com", "", "email", ""),
    ("outlook.cloud.microsoft", "", "email", ""), ("slack.com", "", "slack", "shift"),
    ("whatsapp.com", "", "whatsapp", "shift"), ("wa.me", "", "whatsapp", "shift"), ("teams.microsoft.com", "", "teams", "shift"),
    ("teams.live.com", "", "teams", "shift"), ("teams.cloud.microsoft", "", "teams", "shift"), ("discord.com", "", "discord", "shift"),
    ("discordapp.com", "", "discord", "shift"), ("discord.gg", "", "discord", "shift"), ("telegram.org", "", "telegram", "shift"),
    ("t.me", "", "telegram", "shift"), ("messenger.com", "", "messenger", "shift"), ("m.me", "", "messenger", "shift"),
    ("ig.me", "", "instagram", "shift"), ("chat.x.com", "", "x", "shift"), ("x.com", "/messages", "x", "shift"),
    ("x.com", "/i/chat", "x", "shift"), ("twitter.com", "/messages", "x", "shift"), ("linkedin.com", "/messaging", "linkedin", "shift"),
    ("instagram.com", "/direct", "instagram", "shift"), ("facebook.com", "/messages", "messenger", "shift"),
    ("fb.com", "/messages", "messenger", "shift"), ("business.facebook.com", "/latest/inbox", "facebook+messenger+instagram", "shift"),
    # 2026-11-14: every other page of these holds a message box or a comment box too (Messenger's pop-ups, LinkedIn's
    # overlay, X's drawer, a comment where Return posts in the principal's name)
    ("facebook.com", "*", "facebook+messenger", "shift"), ("fb.com", "*", "facebook+messenger", "shift"),
    ("fb.me", "*", "facebook+messenger", "shift"), ("instagram.com", "*", "instagram", "shift"), ("instagr.am", "*", "instagram", "shift"),
    ("linkedin.com", "*", "linkedin", "shift"), ("x.com", "*", "x", "shift"), ("twitter.com", "*", "x", "shift"),
)
TAB_LINE = _Pattern(r'tabId ([\w-]+): .*\("?([^"\s]*?)"?\)\s*$', re.M)  # the address in quotes, or without them as the extension wrote it until
# August 2026 and the built-in pane writes it still; Chrome's tab ids are numbers, the pane's `tab-N` as well (round 4 of 5.24.0's review, #5)


def _web_app(url: str):
    """(page, (channel, line-break modifier), whether a box there may be a search) when url is a messaging site's page,
    else None. A site is its host and every host under it, as the browser lands on them (2026-11-14: `linkedin.com/...`,
    `uk.linkedin.com`, `messenger.com` and `m.me` passed while only www.linkedin.com and www.messenger.com were named)."""
    if url == UNKNOWN_PAGE:  # a browser whose own results show no page is read as on one where Return may send
        return url, ("browser", "shift"), False
    for site, prefix, chan, brk in WEB_MESSAGING:
        if _on_site(url, site, prefix.strip("*")):
            return _where(url)[0] + prefix.strip("*"), (chan, brk), prefix == "*"
    return None


def _browser_call(lines: list, i: int, ident: str) -> dict | None:
    """The call whose result is on line i, when it went to a browser server (a shell printing a tab list did not).
    It is looked for in the 5,000 lines above (2026-11-13: in 200, a result far below its call was passed over, and an
    older list of tabs was used)."""
    call = _caller(lines, i, ident)
    return call if call and re.search(r"browser|chrome", str(call.get("name", "")).rpartition("__")[0], re.I) else None


def _record(session: dict | None) -> str:
    """The record that shows this call's own earlier calls: a sub-agent's own when the hook names one (its reads and
    pages are kept out of its session's record), else the session's (review round 1 of 5.23.1, #3). A workflow's agent
    keeps its own below the session's subagents/ folder."""
    main, agent = str((session or {}).get("transcript_path") or ""), str((session or {}).get("agent_id") or "")
    name = f"{agent if agent.startswith('agent-') else 'agent-' + agent}.jsonl"
    own = os.path.join(os.path.splitext(main)[0], "subagents", name) if main and agent else main
    return own if own == main or os.path.exists(own) else next((r for r in _agents(main) if os.path.basename(r) == name), own)


def _agents(main: str, since: float = 0.0) -> list:
    """The records of a session's sub-agents written since `since`: those in its subagents/ folder, and a workflow's
    agents' below it (subagents/workflows/<run>/), where `synthesis searches` reads them as subagents/**/*.jsonl too."""
    found = []
    for top, _, names in os.walk(os.path.join(os.path.splitext(main)[0], "subagents")):  # a folder it cannot list holds none
        for name in (n for n in names if n.startswith("agent-") and n.endswith(".jsonl")):
            try:
                found += [os.path.join(top, name)] if os.path.getmtime(os.path.join(top, name)) >= since else []
            except OSError:  # removed since its folder was listed
                continue
    return found


def _tabs(transcript: str, server: str = "") -> tuple:
    return _tab_list(transcript, server)[:2]


def _tab_list(transcript: str, server: str = "") -> tuple:
    """({tab id: address}, the tab the newest call ran on, when its line was written), from the newest result of this browser server (of any
    browser server when none is named) that shows its tabs: a list of tabs (Claude in Chrome's, and the built-in pane's),
    the pane's own tabs_context (each tab's origin, the active one in front), or a navigate's or the pane's preview_start's
    own result, `navigated to`, `opened` or `Opened tab "..." at` and the address; `Browser pane opened` names none and
    changes no page, so an earlier result's page stands, else a new pane's blank one (review round 2 of 5.23.1, #1). Each
    browser has tab ids of its own (round 4 of 5.24.0's review, #5: the pane's results were read as none, and its tab 1
    could be read as Chrome's)."""
    lines, blank = _tail(transcript), None
    for i in range(len(lines) - 1, -1, -1):
        marked = any(m in lines[i] for m in ("Tab Context", "browserOpen", "avigated to ", "pened ", "pane opened"))
        for block in reversed(_blocks(lines[i]) if marked else []):
            text = _said(block) if block.get("type") == "tool_result" else ""
            call = _browser_call(lines, i, str(block.get("tool_use_id") or "")) if text else None
            named = str((call or {}).get("name", ""))
            if not call or server and named.rpartition("__")[0] != server:
                continue
            if "Tab Context" in text:
                context = text[text.rindex("Tab Context"):]
                front = re.search(r"Executed on tabId: ([\w-]+)", context)
                return {tab: address or "about:blank" for tab, address in TAB_LINE.findall(context)}, front.group(1) if front else "", _when(lines[i])  # a new tab's address is empty
            if named.endswith("tabs_context") and "browserOpen" in text:
                try:
                    shown = json.JSONDecoder().raw_decode(text.lstrip())[0]["tabs"]
                    return ({str(t["tabId"]): str(t.get("origin") or "") for t in shown},
                            next((str(t["tabId"]) for t in shown if t.get("isActive")), ""), _when(lines[i]))
                except (ValueError, KeyError, TypeError, IndexError):
                    continue
            went = re.match(r"\s*(?:navigated to|opened) (\S+)", text, re.I) if named.endswith(("navigate", "preview_start")) else None
            if named.endswith("preview_start") and not went:
                shown, tab = re.search(r'Opened tab "[^"\n]*" at (\S+?)\.?(?:\s|$)', text), (re.search(r'"tabId":\s*"([^"]+)"', text) or ["", ""])[1]
                if shown:
                    return {tab: shown[1]}, tab, _when(lines[i])
                if blank is None and "Browser pane opened" in text:
                    blank = {tab: "about:blank"}, tab, _when(lines[i])
                continue  # an error opens no page
            if went:
                tab = str((call.get("input") or {}).get("tabId") or "")
                return {tab: went[1]}, tab, _when(lines[i])
    return blank or ({}, "", 0.0)


_LISTS: dict = {}


def _listed(record: str, server: str) -> tuple:
    """A record's newest list of this browser's tabs, (tabs, front, when), read once per version of the file; `when` is the
    list's line's time, else the file's."""
    try:
        state = os.stat(record)
    except OSError:
        return {}, "", 0.0
    key = (record, server, state.st_size, state.st_mtime_ns)
    if key not in _LISTS:
        tabs, front, when = _tab_list(record, server)
        _LISTS[key] = tabs, front, when or (state.st_mtime if tabs else 0.0)
    return _LISTS[key]


def _shared_tabs(session: dict | None, server: str) -> tuple:
    """({tab: address}, the tab this call's own record ran on last). Claude in Chrome is one browser, whose tab ids a
    session shares with its sub-agents, so each tab is read at the newest list that names it across the session's record
    and its sub-agents' records of the last 12 hours, as the batch reads other sessions' lists (review round 3 of 5.23.1,
    T3: a sub-agent was judged by its own list after its session moved the tab; round 1's #3 the other way). Any other
    browser is read by the call's own record."""
    main, own = str((session or {}).get("transcript_path") or ""), _record(session)
    tabs, front, when = _listed(own, server)
    if "claude-in-chrome" not in server or not main:
        return tabs, front
    newest = {tab: (when, address) for tab, address in tabs.items()}
    for record in dict.fromkeys([main] + _agents(main)):  # a workflow's agents' too, one folder deeper
        try:
            if record == own or os.path.getmtime(record) < max(when, time.time() - 12 * 3600):
                continue  # nothing in it is newer than this call's own list
            with open(record, "rb") as handle:  # one whose last 8 MB name no tab list is not parsed (round 4: a busy
                handle.seek(max(0, os.path.getsize(record) - TRANSCRIPT_TAIL))  # session's 70 records, 0.9 s of the 4)
                if b"Tab Context" not in handle.read():
                    continue
        except OSError:
            continue
        listed, _, at = _listed(record, server)
        for tab, address in listed.items():
            if at > newest.get(tab, (-1.0, ""))[0]:
                newest[tab] = at, address
    return {tab: address for tab, (_, address) in newest.items()}, front


def _steps(name: str, tool_input: dict, session: dict | None, keep: bool = False, tool: str = ""):
    """(step, its input, the address of the page it acts on, its tab) for a browser call, or for each step of a batch:
    its tab's address in the newest list of tabs of the browser `tool` belongs to, or the one a navigate step earlier in
    the batch went to, read as a URL parser reads it. With `keep`, a navigate that names no host leaves a messaging site's
    page as it was, since the page it opens may be that site's. One to a javascript: address runs on the page it is on,
    and what its code does to the page after is not known."""
    tabs, front = _shared_tabs(session, tool.rpartition("__")[0]) if keep else _tabs(str((session or {}).get("transcript_path") or ""), tool.rpartition("__")[0])
    unknown = keep and bool(re.search(r"claude-in-chrome|claude[_-]browser", tool, re.I))  # its own lists show its pages (round 1 of 5.23.1, #3)
    own = bool(driven_tool(tool))  # the guard's own steps for a driven browser; an agent's `exact` places nothing (round 5, #1)
    steps = [(name, tool_input)] if name != "browser_batch" else [
        (str(s.get("name", "")), s["input"]) for s in tool_input.get("actions") or []
        if isinstance(s, dict) and isinstance(s.get("input"), dict)]
    for step, given in steps:
        tab, before = str(given.get("tabId") or front), None
        if step.endswith("navigate"):  # the steps after it act on the new page; `back`, a path or a script names no host, and that page is not known
            url, before = _url_read(given.get("url") or "").replace("\\", "/"), tabs.get(tab, "")
            tabs[tab] = url if own and given.get("exact") or url == UNKNOWN_PAGE or re.match(r"(?i)(?:https?:|//|localhost\b|[\w-]+(?:\.[\w-]+)+(?:[:/?#]|$))", url) else (
                before if keep and _web_app(before) else "")
        address = before if before is not None and _script_address(str(given.get("url") or "")) is not None else (
            tabs.get(tab) or (tabs[""] if set(tabs) == {""} else ""))  # the pane's first page, which no list files under its tab (#7)
        yield step, given, address or (UNKNOWN_PAGE if unknown else ""), tab


def _pages(name: str, tool_input: dict, session: dict | None, tool: str = "") -> tuple:
    """({page: (channel, line-break modifier)} for each messaging site this browser call acts on, whether a box on every
    one of them may be a search, and whether every page it acts on is the principal's own app on a local host."""
    reached, search, local = {}, True, True
    for _, _, address, _ in _steps("computer" if name == "browser" else name, tool_input, session, keep=True, tool=tool):
        page, host = _web_app(address), _where(address)[0]
        local = local and (host in ("localhost", "127.0.0.1", "::1") or host.endswith((".localhost", ".test")))
        if page:
            reached[page[0]], search = page[1], search and page[2]
    return reached, search, local


def _released(session: dict | None, pages: list, add: tuple = (), drop: bool = False) -> list:
    """What the typed-words code released on any of these pages in the last 15 minutes: entries of the words and the
    rules they broke (the second review: a Return after them named neither). `add` records (words, rules); `drop`
    forgets the entries on these pages once a send from them is approved."""
    record = _grants(session, "typed")
    kept = [e for e in (paths.read_json(record).get("released", []) if record else [])
            if time.time() - float(e.get("at", 0)) < approvals.TTL_SECONDS]
    mine = [e for e in kept if set(e.get("pages", [])) & set(pages)]
    if record and (add or drop):
        kept = [e for e in kept if not (drop and e in mine)] + ([{"pages": sorted(pages), "words": add[0], "rules": add[1],
                                                                 "at": time.time()}] if add else [])
        _after(lambda: paths.write_json(record, {"released": kept}))  # recorded only if the call is let through
    return mine


def _bundle(app, apps: dict) -> str:
    text = str(app or "").strip().lower()
    return APP_NAMES.get(text) or next((b for b in apps if b.lower() == text), "")


def _grants(session: dict | None, folder: str = "desktop"):
    me = "".join(c if c.isalnum() or c in "-_." else "_" for c in paths.session_id(session))
    return paths.approvals() / folder / f"{me}.json" if me else None


def _sends_key(chords: str, apps: dict) -> bool:
    """A Return or Enter that sends in one of these apps (or Mail's cmd+shift+d in an email app)."""
    for chord in chords.split():
        *mods, key = chord.lower().split("+")
        held = {MODIFIERS.get(m, m) for m in mods}
        for _, brk in apps.values():
            if key in RETURNS and (held != {brk} if brk else bool(held & {"cmd", "ctrl"})) or (
                    not brk and key == "d" and held == {"cmd", "shift"}):
                return True
    return False


# A batch's Messenger entry goes in one step (the third round of 5.24.0's review, #1, #2, #3 and #6: a check read in one
# call and a Return pressed in another left room for a page script, a typist or another session between them): one
# browser_batch on a tab already showing the conversation, which loads its address there again (what any earlier script
# did to the page goes with it), types the words, and last runs the entry's send script (sends.send_script), which reads
# the composer and sends in the same synchronous run. On a Messenger site's tab, whose pages share the chat's origin, no
# page script runs but the shipped read-only ones and that send script: any other can change what the send reads or
# sends, then or later. On every other messaging site's page none runs but the shipped read-only ones (5.24.0, round 4
# of this review, #3: `el['cli' + 'ck']()` clicked Send on Slack, WhatsApp, LinkedIn, Gmail and X, where a script was read
# for a click, a submit or a key). Refused, not held: the 60 days to 2026-11-15 held 178 other scripts on those pages, all
# in 4 sessions, 173 of which the old rule passed, so a code for each would have asked the principal 173 times about
# scripts no one can read for what they do; the browser's own read tools (get_page_text, read_page, find) read a page
# with no code, and a click goes through the computer tool with a summary that says what it does.
PAGE_READERS = (("synthesis-daily-rituals", "messenger_messages.py"), ("synthesis-message-exports", "chat_page.py"))
STEP_KEYS = {"shift+return", "shift+enter", "cmd+a", "ctrl+a", "delete", "backspace"}  # a line break, and clearing the box


def _read_only_scripts() -> set:
    """The page scripts the plugin ships that only read a page, as their own commands print them: the composer check, and
    5.23.0's extractors (messenger_messages.py prints one for each inbox it names)."""
    import ast
    from synthesis import sends
    found = {sends.COMPOSER_CHECK}
    for skill, name in PAGE_READERS:
        try:
            tree = ast.parse(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", skill,
                                               "scripts", name), encoding="utf-8").read())
            kept = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                    and [getattr(t, "id", "") for t in n.targets] in (["EXTRACTOR"], ["GRIDS"])}
        except (OSError, SyntaxError, ValueError):
            continue
        grids = kept.get("GRIDS") if isinstance(kept.get("GRIDS"), dict) else {}
        if isinstance(kept.get("EXTRACTOR"), str):
            found |= {kept["EXTRACTOR"].replace("__GRID__", json.dumps(g)) for g in grids.values()} if grids else {kept["EXTRACTOR"]}
    return {script.strip() for script in found}


def _messenger_site(address: str) -> bool:
    """A page of facebook.com or messenger.com (a host under them included), or of a host WEB_MESSAGING counts as
    Messenger's, where the browser lands on a chat (m.me, fb.com, fb.me, Business Suite's inbox; round 4, #2)."""
    from synthesis import sends
    page = _web_app(address) if address and address != UNKNOWN_PAGE else None
    return bool(address) and (any(_on_site(address, site) for site, _, _ in sends.CONVERSATIONS)
                              or bool(page and "messenger" in page[1][0].split("+")))


def _local(address: str) -> bool:
    host = _where(_url_read(address or ""))[0]
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith((".localhost", ".test"))


# A page script that can move its tab (round 6, #4, as ruled): a location change, by name, alias or Object.assign (#1),
# `open`, a history or navigation step, and off a local app's page a click, a submit or a dispatched event.
NAVIGATES = _Pattern(MOVES + r"|\blocation\s*\.\s*(?:pathname|search|hash|host|hostname|port|protocol)\s*" + ASSIGN + r"|\bnavigation\s*\.\s*"
                       r"navigate\s*\(|\bhistory\s*\.\s*(?:go|back|forward)\s*\(|\bObject\s*\.\s*assign\s*\(\s*(?:\w+\s*\.\s*)?location\b", re.I)


def _navigates(text: str, local: bool = False) -> bool:
    code = _script_code(text)[0]
    names = {a or b for a, b in re.findall(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:\w+\s*\.\s*)?location\b(?!\s*\.)"
                                          r"|\{\s*location\s*:\s*([A-Za-z_$][\w$]*)\s*\}\s*=", code)}
    aliased = any(re.search(rf"(?<![\w$.]){re.escape(n)}\s*\.\s*(?:(?:href|pathname|search|hash|host|hostname|port|protocol)\s*{ASSIGN}"
                            r"|(?:assign|replace)\s*\()", code) for n in names)
    return bool(_unread_script(text) or NAVIGATES.search(code) or aliased
                or not local and re.search(r"\.click\s*\(|\.submit\s*\(|requestSubmit|dispatchEvent", code))


def _moves(kind: str, given: dict, own: bool = False, address: str = "") -> bool:
    """Whether a browser step may leave its tab on a page no list of tabs shows yet (round 4, #2: a batch that reached a
    Messenger chat by a short link or a followed link ran its script there): a navigate, but the guard's own first step
    for a driven browser (`exact`, never an agent's word) or one to a local app; a click, a key, a drag, words typed with
    a line break, a form value or an upload, but on a local app's page (round 6, #4, as ruled: a local page that sends the
    tab on is on the open list); a page script that can navigate (`_navigates`), on any page."""
    if kind.endswith("navigate"):
        return not (own and given.get("exact")) and not _local(str(given.get("url") or ""))
    if kind.endswith(("javascript_tool", "browser_script")):
        return _navigates(str(given.get("text") or ""), _local(address))
    action = str(given.get("action") or "")
    return not _local(address) and (kind.endswith(("form_input", "upload_image", "file_upload")) or kind.endswith("computer") and (
        action in CLICKS or action in ("key", "left_click_drag") or action == "type" and bool(re.search(r"[\r\n]", str(given.get("text") or "")))))


def _when(line: str) -> float:
    try:
        stamp = datetime.fromisoformat(str(json.loads(line).get("timestamp")).replace("Z", "+00:00"))
    except (ValueError, TypeError, AttributeError):
        return 0.0
    return (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()


def _send_template(text: str) -> bool:
    """Whether a page script is the shipped send script for some conversation and digest, and nothing more."""
    from synthesis import sends
    head, _, tail = sends.SEND_SCRIPT.partition("__WANT__")
    try:
        want = json.loads(text[len(head):len(text) - len(tail)]) if text.startswith(head) and text.endswith(tail) else None
    except ValueError:
        return False
    return isinstance(want, dict) and set(want) == {"to", "digest"} and isinstance(want["to"], str) and bool(
        re.fullmatch(r"[0-9a-f]{64}", str(want["digest"])))


QUIET_ACTIONS = {"screenshot", "zoom", "scroll", "scroll_to", "wait", "hover", "mouse_move", "cursor_position"}  # they change no page


def _made_here(tab: str, session: dict | None, server: str) -> str:
    """"" when this session made the tab with this browser's tabs_create (that call's own result in its record, worded as
    the extension words it: `Created new tab. Tab ID: N`, read over 60 days of records) and, since, no page script but the
    shipped ones ran on it in its record or its sub-agents' (a window a script opens keeps an opener's handle to the tab)
    and no other session's record, Claude Code's or a Codex rollout, shows a call to this browser that names the tab or
    no tab and can change its page; a call a hook refused counts for nothing (round 4, #10: another session's screenshot
    in the built-in pane voided the step). Else why the send step may not run there (the coordinator's ruling on the
    opener, 2026-11-15: a page holds a handle to another window only by opening it, and none opened a tab the browser
    tool made)."""
    record, made, readers = str((session or {}).get("transcript_path") or ""), 0.0, _read_only_scripts()
    for i, line, lines in ((i, line, lines) for path in dict.fromkeys([_record(session), record]) if path  # a sub-agent's own
                           for lines in [_tail(path)] for i, line in enumerate(lines)):  # tabs_create too (round 5, #5)
        for block in _blocks(line) if '"tool_result"' in line and "Created new tab" in line else ():
            call = _browser_call(lines, i, str(block.get("tool_use_id") or "")) if block.get("type") == "tool_result" else None
            named = str((call or {}).get("name", ""))
            if call and named.rpartition("__")[0] == server and named.endswith(("__tabs_create_mcp", "__tabs_create")) and not block.get(
                    "is_error") and re.search(rf"\bCreated new tab\. Tab ID: {re.escape(tab)}\b", _said(block)):
                made = max(made, _when(line))
    if not made:
        return ("This send step's tab was not made by this session's tabs_create, so a page may hold a handle to it: open a "
                "fresh tab with tabs_create, navigate it to the conversation, then run the send step there.")
    others = [str(paths.read_json(kept).get("path") or "") for kept in (paths.approvals() / "records").glob("*.json")]
    mine = [record, *_agents(record, made)]  # a sub-agent's or a workflow agent's record last written before the tab was made shows nothing since
    for path in mine + [p for p in others if p and os.path.isfile(p) and not os.path.samefile(p, record)
                        and time.time() - os.path.getmtime(p) <= 12 * 3600]:
        tail = [line for line in _tail(path) if _when(line) >= made]
        refused = {ident for line in tail if "PreToolUse" in line for kind, ident, _, said in _line_events(line)
                   if kind == "result" and REFUSED_BY_HOOK.match(said)}
        for line in tail:
            for event, ident, name, given in _line_events(line) if "tool_use" in line or "function_call" in line else ():
                if event != "call" or ident in refused or name.rpartition("__")[0] != server:
                    continue
                short = name.rpartition("__")[2]
                for kind, step in ([(str(s.get("name", "")), s.get("input")) for s in given.get("actions") or [] if isinstance(s, dict)]
                                   if short == "browser_batch" else [(short, given)]):
                    step = step if isinstance(step, dict) else {}
                    here = str(step.get("tabId") or "") in (tab, "")
                    text = (str(step.get("text") or "") if kind == "javascript_tool" else
                            _script_address(str(step.get("url") or "")) if kind == "navigate" else None)
                    if path in mine and here and text is not None and not (text.strip() in readers or _send_template(text)):
                        return ("A page script ran on this send step's tab since this session made it, and a window it opened "
                                "keeps a handle to the tab: open a fresh tab with tabs_create and navigate it to the conversation.")
                    if path not in mine and here and (kind in ("navigate", "javascript_tool", "form_input", "upload_image", "file_upload")
                                                      or kind == "computer" and str(step.get("action") or "") not in QUIET_ACTIONS):
                        return ("Another session's record shows a call that can change this send step's tab, on it or naming no "
                                "tab, since this session made it: open a fresh tab with tabs_create and navigate it to the conversation.")
    return ""


def _listed_on_messenger(tab: str, server: str, session: dict | None) -> str:
    """The Messenger page another session's list of this browser's tabs shows this tab on, when that list is the newest
    of every session active in the last 12 hours that names the tab, this one's included: sessions share one browser and
    its tab ids, so the newest list decides (round 4, #13: an older list of another session's refused a script on the
    document this session's newer list showed); '' for any other (each record is where 5.22.1's prompt hook recorded it)."""
    mine = str((session or {}).get("transcript_path") or "")
    records = [mine] + [str(paths.read_json(kept).get("path") or "") for kept in (paths.approvals() / "records").glob("*.json")]
    newest, shown, whose = -1.0, "", ""
    for record in dict.fromkeys(r for r in records if r):
        try:
            if record != mine and time.time() - os.path.getmtime(record) > 12 * 3600:
                continue
        except OSError:
            continue
        tabs, _, when = _tab_list(record, server)
        if tab in tabs and when > newest:
            newest, shown, whose = when, tabs[tab], record
    return shown if whose != mine and _messenger_site(shown) else ""


def _refused_scripts(name: str, tool: str, tool_input: dict, session: dict | None, step) -> str | None:
    """Why a page script this browser call runs is refused: on a Messenger site's tab, by this call's own navigates, this
    session's newest list of tabs or another active session's, only the shipped read-only scripts run, and a send script
    only last in its send step (`step`); on every other messaging site's page main's rule refuses one the guard cannot
    read (5.24.0); a navigate to a javascript: address, as a URL parser reads it, is such a script. A page no list of tabs
    names may be a Messenger site's, so it takes none (the third round's opener ran on a tab no list had named yet). After
    a step earlier in the call that may have moved the tab (`_moves`), a script there runs in a call of its own unless it
    only reads and the move was from and onto pages that are no Messenger site's (round 4, #2; round 5, #1 and #2, kept
    as protection by the coordinator's ruling: one more call, and no code)."""
    from synthesis import sends
    readers, steps = None, list(_steps("computer" if name == "browser" else name, tool_input, session, keep=True, tool=tool))
    own = bool(driven_tool(tool))

    def on_messenger(kind: str, where: str) -> str:
        return (f"This {'navigate to a javascript: address runs a page script' if kind.endswith('navigate') else 'page script runs'}"
                f" on a Messenger site's tab ({where}), where only the plugin's shipped read-only scripts run (the composer check "
                "and the extractors) and a batch's send script in its send step: any other can change what those read or what a "
                "send sends, then or later. Read the page with the browser's own read tools (get_page_text, read_page, find) instead.")
    moved, went = {}, set()  # tab: "strict" or "ordinary", by the page a step of this call may have moved it from or to; tabs it navigated
    for n, (kind, given, address, tab) in enumerate(steps):
        text = (str(given.get("text") or "") if kind.endswith(("javascript_tool", "browser_script")) else
                _script_address(str(given.get("url") or "")) if kind.endswith("navigate") else None)
        text = text.strip() if text is not None else None
        other = text and not (step and n == len(steps) - 1) and sends.SEND_MARK not in text and text not in (
            readers := _read_only_scripts() if readers is None else readers)
        if text and sends.SEND_MARK in text and not (step and n == len(steps) - 1):
            return ("This page script is a batch's Messenger send, which runs only as the last step of its send step: one "
                    "browser_batch that navigates its tab, already on the entry's conversation, to that address, types the words "
                    "there and runs the script `synthesis sends script` prints.")
        if other and tab in moved and (moved[tab] == "strict" or _unread_script(text) or _script_acts(text)):  # a read after a
            # move from a page that is no messaging site's runs (the principal's bar: no ordinary work refused)
            if _messenger_site(address):  # that page's own rule says what runs there (round 5, #3)
                return on_messenger(kind, address)
            return (f"This page script follows a step in this call that may have moved tab {tab or 'in front'} to another page "
                    "(a navigate, a click, a key, a form value, an upload or a page script that can navigate), and no list of tabs shows "
                    "where it landed, which may be a Messenger chat: run the script in a call of its own, once a list of tabs "
                    "shows the page.")
        earlier = tab in went  # an address an earlier step of this call went to decides the page, not any session's list
        if kind.endswith("navigate") and text is None:  # an address places the page anew
            moved.pop(tab, None)
        if _moves(kind, given, own, address):  # onto, or from, a Messenger site's page or one no list shows: strict (every other
            # messaging site's page takes main's rule by itself, and a read there runs)
            strict = not address or address == UNKNOWN_PAGE or _messenger_site(address) or moved.get(tab) == "strict"
            moved[tab] = "strict" if strict else "ordinary"
        went = went | ({tab} if kind.endswith("navigate") and text is None else set())  # a javascript: one goes nowhere
        if not other:
            continue
        if address == UNKNOWN_PAGE:  # round 4, #9; review round 1 of 5.23.1, #3: it may be a Messenger site's
            return (f"This page script runs on tab {tab or 'in front'}, whose page no list of tabs names or the record does not "
                    "show (a tab not listed yet, a sub-agent's, a driven browser's after a tab change), and which may be a "
                    "Messenger site's: read the page first (list the tabs, or take a snapshot), then run it again.")
        if not address:
            return (f"This page script runs on tab {tab or 'in front'}, whose page no list of tabs names (a tab not listed yet, "
                    "or one a navigate sent where no host is named), and which may be a Messenger site's: list the tabs or "
                    "navigate to an address first.")
        listed = "" if earlier or _messenger_site(address) else _listed_on_messenger(tab, tool.rpartition("__")[0], session)
        if _messenger_site(address) or listed:
            return on_messenger(kind, f"tab {tab}, which another session's newer list of tabs shows on {listed}" if listed else address)
        if _web_app(address):  # every other messaging site's page: main's rule (5.24.0)
            where = ("a page the browser's record does not show, which may be a messaging site's (take a snapshot so its page "
                     "shows)" if address == UNKNOWN_PAGE else f"a messaging site's page ({address})")
            unread = "runs it as a javascript: address" if kind.endswith("navigate") else _unread_script(text)
            if unread:
                return (f"This page script runs on {where} and {unread}, so the guard cannot read what it does there, where a "
                        "click or a key sends in the principal's name. Write each call out by its own name, or read the page with "
                        "get_page_text, read_page or find.")
    return None


def _send_step(tool: str, tool_input: dict, session: dict | None):
    """(channel, conversation, its send script) when this browser_batch is a batch's Messenger send step: first a navigate,
    on a tab it names, to a conversation's https address with no query or fragment, which loads the page again; then on
    that tab only words typed with no line break, the keys of STEP_KEYS and waits; last a page script there. The tab must
    already show that conversation in this session's newest list of tabs, so the load changes no address any session's
    guard reads. None where no step holds the send mark; else why the step is refused."""
    import urllib.parse
    from synthesis import sends
    steps = [(str(s.get("name", "")), s.get("input")) for s in tool_input.get("actions") or [] if isinstance(s, dict)]
    if not any(isinstance(given, dict) and sends.SEND_MARK in str(given.get("text") or "") for _, given in steps):
        return None
    refused = ("This browser_batch runs a batch's Messenger send script, but not as its send step: first a navigate, on the "
               "tab that already shows the entry's conversation, to that conversation's https address (no query or fragment); "
               "then on that tab only the words typed (shift+Return for a line break, select-all and Delete to clear) and "
               "waits; last, exactly the script `synthesis sends script` prints for the entry.")
    if len(steps) < 2 or not all(isinstance(given, dict) for _, given in steps):
        return refused
    (first, go), (last, run) = steps[0], steps[-1]
    tab, url, place = str(go.get("tabId") or ""), str(go.get("url") or ""), sends.conversation(str(go.get("url") or ""))
    try:
        split = urllib.parse.urlsplit(url)
        loads = first == "navigate" and bool(tab) and "#" not in url and split.scheme == "https" and not split.query
    except ValueError:
        loads = False
    typing = all(kind == "computer" and str(given.get("tabId") or "") == tab and (
        given.get("action") == "type" and not re.search(r"[\r\n]", str(given.get("text") or "")) or given.get("action") == "wait"
        or given.get("action") == "key" and str(given.get("text") or "").strip() != "" and all(
            chord in STEP_KEYS for chord in str(given.get("text") or "").lower().split())) for kind, given in steps[1:-1])
    shown = _shared_tabs(session, tool.rpartition("__")[0])[0].get(tab, "")  # a sub-agent's own list too (round 5, #5)
    if not (loads and place and typing and last == "javascript_tool" and run.get("action") == "javascript_exec"
            and str(run.get("tabId") or "") == tab and sends.conversation(shown) == place):
        return refused
    return _made_here(tab, session, tool.rpartition("__")[0]) or (*place, str(run.get("text") or ""))


def _batch_send(tool: str, tool_input: dict, step: tuple, config: dict, session: dict | None) -> str | None:
    """A send step: the entry its script names (the conversation, and its words' digest) passes every check a message
    passes, then is spent once; a time in its words asks for the code of this exact call, which is the conversation's
    address and the words' digest."""
    from synthesis import sends
    chan, place, script = step
    match = lambda e: "to" in e and sends.conversation(e["to"]) == (chan, place) and sends.send_script(e) == script  # noqa: E731
    entry = next((e for data in sends.batches() for e in data["entries"] if match(e)), None)
    if entry is None:
        return "This send step's script matches no entry of an open batch: run, unchanged, the one `synthesis sends script` prints."
    problems = message_problems("desktop_type", {"message_text": entry["text"]}, config, {chan}, session)
    if problems:
        return "These words can't go out as written: " + "; ".join(problems[:6]) + "."
    timed = _time_without_calendar([entry["text"]], config, session)
    if timed and timed.startswith("fresh_calendar"):
        return timed
    subject, summary = {"tool": tool, "input": tool_input}, f"{tool} on {place}: a batch's Messenger send"
    with approvals.alone():  # each entry goes once, whichever call asks first
        released = timed is not None and approvals.consume("send-time", subject, session)
        how = sends.batch_spend(match, session, spend=released or not timed, after=_after)
        if how and timed and not released:
            code = approvals.request("send-time", subject, f"{summary}, a time in its words and no calendar read")
            return timed.replace("{code}", approvals.how(code))
    if not how:
        return ("This send step matches no entry this session can spend (spent, closed, past its 12 hours, opened by another "
                "session, or its code not in this session's record): a Messenger send outside a batch is the Return after the "
                "words, on the principal's code.")
    _logged("browser", tool, summary, how, session, {"record": str((session or {}).get("transcript_path") or ""),  # what its script did
                                                     "call": str((session or {}).get("tool_use_id") or ""), "since": time.time()})
    _void("send-time", subject)
    return None


@_entry
def check_desktop(name: str, tool: str, tool_input: dict, config: dict, session: dict | None = None) -> str | None:
    from synthesis import sends
    apps, record = _messaging(config), _grants(session)
    if name.startswith("request_"):  # every grant starts here, so the session's messaging apps are known
        if record and isinstance(tool_input.get("apps"), list):  # one the server would refuse leaves it unseen
            asked = {_bundle(a, apps) for a in tool_input["apps"]} - {""}
            paths.write_json(record, {"apps": sorted(set(paths.read_json(record).get("apps", [])) | asked), "at": time.time()})
        return None
    if name.startswith("browser"):  # a batch's Messenger send step, and the page scripts a page takes (5.24.0)
        step = _send_step(tool, tool_input, session) if name == "browser_batch" else None
        refused = step if isinstance(step, str) else _refused_scripts(name, tool, tool_input, session, step)
        if refused or step:
            return refused or _batch_send(tool, tool_input, step, config, session)
    unread, past = _repl_unread(str(tool_input.get("code") or "")) if name == "repl" else ("", "")
    if unread:  # A14: the REPL's program is read as the actions it writes out, or not run
        return (f"This computer-use program {unread}, so the guard cannot read what it does where a click or a key may send in "
                "the principal's name: write each action out in the REPL's own calls (a click, pressKey, typeText, paste, setFiles, a "
                "locator's click), with its words written in the call.")
    if past:  # what it writes or runs there no reader follows: the principal's code for this exact call, logged as the rest
        subject = {"tool": tool, "input": tool_input}
        with approvals.alone():
            if approvals.consume("send", subject, session):
                _logged("desktop", tool, f"{tool}: a program past the REPL's API: {str(tool_input.get('title') or '')[:150]}", "approval", session)
                return None
            code = approvals.request("send", subject, f"{tool}: a computer-use program that {past}: {str(tool_input.get('title') or '')[:150]}")
        return (f"This computer-use program {past}, where the guard cannot follow what it writes, runs or sends. Show the principal "
                f"the exact program and ask them to type {approvals.how(code)}; then make this identical call again. A file is written "
                "with the file tools, and a command run with the shell, where the guard reads them with no code.")
    actions = _desktop_actions(name, tool_input)
    if not actions:
        return None
    seen, repl = paths.read_json(record) if record else {}, name == "repl"
    unseen = not name.startswith(("app_", "browser")) and not repl and "apps" not in seen  # a browser page is no messaging app
    pages, search, local = _pages(name, tool_input, session, tool) if name.startswith("browser") else ({}, False, False)
    reached = ({b: apps[b] for b in [_bundle(tool_input.get("app"), apps)] if b in apps} if name.startswith("app_")
               else pages if name.startswith("browser") else apps if unseen or repl else {b: apps[b] for b in seen["apps"] if b in apps})
    typed, subject = [v for kind, v, _ in actions if kind in ("type", "paste") and v.strip()], {"tool": tool, "input": tool_input}
    said = " ".join(s for _, _, s in actions)  # the second review: words, then Return, Tab and Space or a line break, submit a form
    formed = bool(name.startswith("browser") and typed and not local and NAMES_POST.search(said)
                  and (_submits(actions) or any(k == "type" and re.search(r"[\r\n]", v) for k, v, _ in actions)))

    def goes(kind: str, v: str, s: str, pages: dict) -> bool:  # an action that sends, with these messaging pages reached
        return bool(SAYS_SENT.search(s) or kind == "click" and _publishes(s, local, repl) or kind == "request" or kind == "script" and (
            _script_acts(v) if pages else SCRIPT_SENDS.search(v) and not SCRIPT_ROUTINE.search(v) and not local)
            or pages and (kind == "click" and not s.strip() or kind == "menu" and re.search(r"(?:^|> )send\b", v, re.I)
                          or kind == "key" and _sends_key(v, pages) or kind == "type" and re.search(r"[\r\n]", v) and _sends_key("return", pages)))

    def changes(kind: str, s: str) -> str:  # what an action that sends nothing does for others to see (A14), or ""
        if local or kind == "menu" or (LEADING_ROUTINE if repl else ROUTINE).search(s) and not MESSAGE_WORDS.search(s) and kind != "upload":
            return ""  # a REPL title's routine word only where it leads it (review round 1 of 5.26.1, finding 2)
        return "upload" if kind == "upload" or UPLOADS.search(s) else "edit" if EDITS.search(s) else "save" if SAVES.search(s) and not (
            SAVED_HERE.search(s) and not re.search(r"\bclicks the \"", s)) else ""  # a download or a screenshot kept here (7b)
    does = [("send" if goes(kind, v, s, reached) else changes(kind, s), s or {"type": "a typed line break", "script": "a page script",
             "upload": f"an upload of {v}" if v else "an upload", "request": "a request that may write"}.get(kind, f"{kind} {v}".strip()))
            for kind, v, s in actions]
    kinds, sending = [k for k, _ in does if k], list(dict.fromkeys(p for k, d in does if k for p in d.split("; ")))  # each part once
    if formed and not reached and not sending:
        kinds, sending = ["send"], ["a key that submits the form after the typed words"]
    unplaced = set(reached) == {UNKNOWN_PAGE} and not formed and not any(goes(k, v, s, {}) or changes(k, s) for k, v, s in actions) and bool(
        SHOWS_PAGE.search(tool))  # another browser's results may never show its page: its call keeps the code
    problems = message_problems("desktop_type", {"message_text": "\n\n".join(typed)}, config, {  # a page may be several channels'
        c for chan, _ in reached.values() for c in chan.split("+")}, session) if typed and ("send" in kinds if repl else reached or sending) else []
    if problems and search and not sending and all(k == "type" for k, _, _ in actions) and not temporary_addresses(typed, config):
        # 2026-11-14: a box on these pages may be a search, and a call that only types delivers nothing, so the principal's
        # code releases its words; a call that sends or does more is refused as below, and an address keeps its own code
        if approvals.consume("typed", subject, session):
            _released(session, sorted(reached), add=(typed, problems[:6]))  # a send from this page shows them
            return None
        code = approvals.request("typed", subject, f"{tool}: words typed in the browser ({', '.join(sorted(reached))}), nothing "
                                 f"sent ({sum(map(len, typed))} characters, not stored)")
        return ("These words break the principal's rules for messages: " + "; ".join(problems[:6]) + ". This call only types "
                "them and sends nothing, and a box on this page may be a search. If they are no message, show the principal the "
                f"words and ask them to type {approvals.how(code)}, then make this identical call again. A message is rewritten.")
    if problems and (reached or temporary_addresses(typed, config)):  # elsewhere the hold names them, below (the second review)
        return "These words can't go out as written: " + "; ".join(problems[:6]) + "."
    if not sending:
        return None
    if repl and any(v == UNWRITTEN for _, v, _ in actions) and any(k == "send" and v != UNWRITTEN for (k, _), (_, v, _) in zip(does, actions)):
        # A14: a code binds the call as written; words it only types from a name, with no other sign it sends, wait (7a)
        return ("This call " + " and ".join(DOES[k] for k in DOES if k in kinds) + f" ({'; '.join(sending)[:200]}) with words it does not "
                "write out (a name an earlier call set), which an approval of it would never show: write the words out in the call.")
    chans = sorted({c for c, _ in reached.values()})
    chan = "browser" if name.startswith("browser") else chans[0] if len(chans) == 1 and not repl else "desktop"
    where = ((f"the browser ({', '.join(sorted(reached))})" if reached else "the browser") if name.startswith("browser")
             else "the computer-use REPL (any app or page)" if repl else "any messaging app" if unseen else ", ".join(sorted(reached)) or "an app")
    what, earlier = "; ".join(sending)[:200], _released(session, list(reached)) if reached else []
    words, rules = [w for e in earlier for w in e["words"]], problems[:6] + [r for e in earlier for r in e["rules"]]
    subject = {**subject, "earlier": words} if earlier else subject
    summary = f"{tool} in {where}: {what}" + (f"; typed words not stored ({sum(map(len, typed + words))} characters)" if typed or words else "")
    with approvals.alone():  # one send judged at a time, as on the other send paths (review round 3 of the spend order)
        if not rules and set(kinds) == {"send"} and sends.covered(chan, typed, _project(session), config):  # a window never covers
            # words a rule stopped, nor an upload, an edit or a save (A14)
            mark = sends.log(chan, tool, summary, "window", session)  # counted at once, so no other call takes the same send
            _after(lambda: sends.settle(mark), lambda: sends.undo(mark))
            return None
        if approvals.consume("send", subject, session):
            _logged(chan, tool, summary, "approval", session)
            _released(session, list(reached), drop=True)
            return None
        if unplaced:  # it sends only if the page is a messaging site's (review round 2 of 5.23.1, #1: a local app's click waited for a code)
            return (f"This call may send on a page the record does not show ({what}): read the page first, with tabs_context in "
                    "Claude in Chrome or the built-in pane, or a snapshot or a list of pages in a driven browser, so its address shows, then "
                    "make this call again.")
        code = approvals.request("send", subject, summary[:300])
    sent = "send" in kinds
    return (f"This call {' and '.join(DOES[k] for k in DOES if k in kinds)} in {where} ({what})."
            + (f" Words typed on this page under the code for words that break a rule may go with it: {' / '.join(words)}." if words else "")
            + (f" These words break the principal's rules for messages: {'; '.join(rules)}. The code below waives that for this exact"
               " call only; a message is better rewritten." if rules else "")
            + (" Sending needs the principal's approval of this exact call: show them the exact words and recipient as they will go out "
               "(a screenshot of the compose area)" if sent else " It needs the principal's approval of this exact call: show them what "
               "it uploads, writes or saves, and where (a screenshot of the page or the document)")
            + f" and ask them to type {approvals.how(code)}. Then make this identical call again."
            + (" Typing the words and sending in one call binds both to the approval. A Return or click here that does not send (a file "
               "picker, a search field): click the control it confirms instead, with a summary that says what it does." if sent else "")
            + (" This session's computer-use grants were asked for before the guard could see them; request_access "
               "naming the apps again tells it which apps this session controls." if unseen else ""))


# --- keys, clicks and other apps, from the shell (5.23.0; round 3 of the batch review, finding 8) -----------------
# Words typed into a Messenger box with the browser tool, then Return pressed through osascript (System Events `key
# code 36`), went out with no code: the shell guard read no key events. A command that presses keys or clicks in
# whatever app is in front, types into another terminal, sends through a scriptable app, or runs code inside another
# app now waits for the principal's code for that exact command, as a send does. AppleScript names each verb in its own
# words or by a raw «event» code, so its verbs are read; what a script cannot show (a compiled script, one it builds and
# runs, words the shell fills in, a bridge to the system's classes, an app named only when it runs) is held. Review
# round 1 of this change (2026-11-15) read it through runners, task recipes, programs' own calls and imports, and the
# lexer's edges. In 60 days of records no session pressed a key this way; 36 recorded commands now wait.
ACTORS = frozenset({"osascript", "osacompile", "cliclick", "xdotool", "ydotool", "wtype", "dotool", "sendkeys", "hs", "skhd",
                    "automator", "shortcuts", "tmux", "screen", "kitty", "wezterm"})
INPUT_PROGRAMS = ("cliclick", "xdotool", "ydotool", "wtype", "dotool", "sendkeys")  # named in a program that starts commands, they wait
INPUT_WORDS = {"cliclick": r"(?:c|dc|tc|rc|kd|ku|kp|t|dd|du|dm):.*|-f|--file|-|.*\$.*", "skhd": r"-k|--key|-t|--text", "shortcuts": r"run",
               "xdotool": r"key|keydown|keyup|type|click|mousedown|mouseup|exec|script|behave|.*\$.*", "ydotool": r"key|type|click|mousedown|mouseup",
               "tmux": r"send-keys|send|send-prefix|paste-buffer|pasteb", "screen": r"stuff", "kitty": r"send-text|send-key",
               "wezterm": r"send-text"}  # the words that act; a program with none named acts on every run (hs is read by its Lua)
HS_ACTS = _Pattern(r"\b(?:eventtap|keyStrokes?|osascript|applescript|execute|task|axuielement|uielement|mouse|selectMenuItem|urlevent"
                     r"|messages|shortcuts|loadstring|load|dofile|require|http)\b")
KEYS = "presses keys or clicks in whatever app is in front"
OTHER = "runs code in another app"
UNREAD_OSA = "runs a script the guard cannot read"
UI_SCRIPTING = ("system events", "com.apple.systemevents")  # read by its verbs: its readers ask which apps run (2026-11-15: 6 in 60 days)
ACTING_APPS = {**dict.fromkeys(("systemuiserver", "com.apple.systemuiserver", "bettertouchtool", "com.hegenberg.bettertouchtool"), KEYS),
               **dict.fromkeys(("keyboard maestro engine", "keyboard maestro", "com.stairways.keyboardmaestro.engine", "shortcuts events",
                                "shortcuts", "com.apple.shortcuts.events", "com.apple.shortcuts", "automator", "automator runner",
                                "com.apple.automator.runner", "hammerspoon", "org.hammerspoon.hammerspoon", "alfred", "alfred 4", "alfred 5",
                                "com.runningwithcrayons.alfred", "osascript"), OTHER)}
SENDING_APPS = {"messages": "messages", "com.apple.mobilesms": "messages", "com.apple.ichat": "messages", "mail": "email",
                "com.apple.mail": "email", "microsoft outlook": "email", "com.microsoft.outlook": "email"}
OSA_KEYS = _Pattern(r"\bkeystroke\b|\bkey\s+code\b|\bkey\s+(?:down|up)\b|\bkey(?:Code|Down|Up)\b", re.I)
SE_VERBS = _Pattern(r"\bclick\b|\bperform\b|\bselect\b|\bset\s+(?:the\s+)?(?:value|focused|selected)\b|\bconfirm\b|\bpick\b"
                      r"|\b(?:in|de)crement\b|\.value\s*=(?!=)|\bAX(?:Press|Confirm)\b", re.I)  # System Events' UI verbs, where it is named
OSA_OTHER = _Pattern(r"\bdo\s+script\b|\bdoScript\b|\bdo\s+javascript\b|\bdoJavaScript\b|\bexecute\b[^\n]*\bjavascript\b"
                       r"|\bexecute\s*\(|\bwrite\s+text\b|\bcommand\s+\0\d+\0|\brun\s+trigger\b|\bexecute\s+lua\b", re.I)
OSA_UNREAD = _Pattern(r"\bdo\s+shell\s+script\b|\bdoShellScript\b|\b(?:run|load|store)\s+script\b|\b(?:run|load|store)Script\b"
                        r"|«\s*(?:event|class)|\buse\s+(?:framework|script)\b|\bcurrent\s+application's\b|\beval\s*\(|\bFunction\s*\("
                        r"|\bscript\s+\0\d+\0|\bLibrary\s*\(|=\s*\$\s*[;,)\n]|NSAppleEvent\w*"
                        r"|ObjC\s*\.\s*(?:bindFunction|castRefToObject|registerSubclass)|\$\s*(?:\[|\.\s*(?:system|popen|exec\w*|fork"
                        r"|NSTask|NSAppleScript|NSUserAppleScriptTask|NSUserUnixTask|CGEvent\w*|NSWorkspace|dlopen|dlsym|NSBundle"
                        r"|NSClassFromString|performSelector\w*)\b)", re.I)
OSA_CALLED = _Pattern(r"\[(?!\s*(?:\0\d+\0|\d+)\s*\])[^\]\n]*\]\s*(?:\(|\.\s*(?:call|apply|bind)\s*\()")  # a member named when it runs, called
OBJC_SAFE = ("Foundation", "AppKit", "Cocoa", "stdlib")  # stdlib's system and popen are held by name
AUTOMATION_URL = _Pattern(r"(?i)^(?:shortcuts|kmtrigger|keyboardmaestro|alfred|hammerspoon|raycast|btt|bettertouchtool|x-callback-url):")
TERMINALS = ("terminal", "iterm", "warp", "kitty", "alacritty", "wezterm", "ghostty", "hyper")  # `open -a` one of these runs the file
INPUT_LIBS = _Pattern(r"\b(?:pyautogui|pynput|autopy|pydirectinput|pywinauto|robotjs|CGEvent\w*|CGPost(?:Keyboard|Mouse)Event"
                        r"|AXUIElement\w*|NSAppleScript|NSUserAppleScriptTask|SBApplication|ScriptingBridge|appscript)\b"
                        r"|\b(?:import|from)\s+(?:osascript|applescript|py_applescript)\b")
INPUT_MODULES = _Pattern(r"pyautogui|pynput|robotjs|@nut-tree/.*|nut-js|node-key-sender|keysender|@jxa/run|applescript|run-applescript"
                           r"|node-osascript|osascript")  # a module a program imports by a string (`require("…")`)
IMPORTED = _Pattern(r"""(?:\b(?:require|import|__import__|import_module)\s*\(\s*|\bfrom\s+|\bimport\s+)(["'`])([^"'`\n]+)\1""")
SPAWNS = _Pattern(r"\b(?:subprocess|Popen|check_output|check_call|os\s*\.\s*(?:system|popen|exec\w*|spawn\w*|posix_spawn\w*)"
                    r"|pty\s*\.\s*spawn|create_subprocess_\w+|child_process|execSync|execFileSync|spawnSync|Open3|NSTask|execa"
                    r"|Runtime\s*\.\s*getRuntime|executableURL|launchPath)\b|\b(?:system|exec|spawn|popen|Process)\s*\("
                    r"|\b(?:system|exec|spawn)\s+[\w\"'\[(]|\bIO\s*\.\s*popen|\bDeno\s*\.\s*(?:Command|run)\b|\bBun\s*\.\s*(?:spawn|\$)"
                    r"|\bsh\s*\.\s*[\w-]+\s*\(")
QUOTED_RUN = _Pattern(r"`([^`\n]*)`|%x[({\[]([^)}\]\n]*)[)}\]]|\bqx\s*[({/'\"]([^)}/'\"\n]*)")  # Perl's and Ruby's commands
CALLED_WITH = _Pattern(r"(?:\b(?:system|popen|run|call|check_call|check_output|getoutput|getstatusoutput|Popen|execSync|exec|spawn|spawnSync"
                         r"|execFile|execFileSync|execa|create_subprocess_shell)\s*\(|\b(?:system|exec)\s+)\s*$")  # a string handed to one starts
LOOKS_OSA = _Pattern(r"\btell\s+(?:application|app)\b|\bApplication\s*\(|\bdo\s+shell\s+script\b|«", re.I)  # an AppleScript itself
PROGRAM_STRINGS = _Pattern(r'''[rRbBuUfF]{0,2}(?:"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`)''')


def _osa_code(text: str, jxa: bool) -> tuple:
    """(code, literals, whole): the script with its comments out and each string literal as \\0N\\0, so a verb inside a
    string is no verb; whole is False when a string, a comment or a pattern is never closed. In JavaScript a member named
    by a literal (`app["keyCode"]`) is written as it runs, a template's `${…}` stays code, and a pattern (`/'/g`) is
    passed over; in AppleScript `¬` joins two lines and a `|name|` is a name."""
    literals: list = []
    out, i, n, ends = [], 0, len(text), "\n\r\u2028\u2029" if jxa else "\n\r"
    while i < n:
        c = text[i]
        if (jxa and text.startswith("//", i)) or (not jxa and (text.startswith("--", i) or (c == "#" and (i == 0 or text[i - 1] in " \t\n\r")))):
            i = min([j for j in (text.find(e, i) for e in ends) if j >= 0] or [n])
            continue
        if text.startswith("/*" if jxa else "(*", i):
            depth, j = 1, i + 2
            while j < n and depth:
                step = text[j:j + 2]
                depth += (step == "(*" and not jxa) - (step == ("*/" if jxa else "*)"))
                j += 2 if step in ("(*", "*)", "*/") else 1
            if depth:
                return "".join(out), literals, False
            i = j
            continue
        if not jxa and c == "¬":  # a line continued on the next
            i = next((j + 1 for j in range(i + 1, n) if text[j] in "\n\r" or not text[j].isspace()), n) if text[i + 1:].lstrip(" \t")[:1] in "\n\r" else i + 1
            out.append(" ")
            continue
        if not jxa and c == "|":
            j = text.find("|", i + 1)
            if j < 0:
                return "".join(out), literals, False
            out.append("name")
            i = j + 1
            continue
        if jxa and c == "/" and re.search(r"(?:^|[(,=:\[!&|?{};+\-*%<>~^]|\breturn|\btypeof|\bcase)\s*$", "".join(out[-40:])) and not re.search(
                r"(?:\+\+|--)\s*$", "".join(out[-40:])):  # after `++` or `--` it divides (review round 1 of 5.23.1, #5)
            j, cls = i + 1, False
            while j < n and (text[j] != "/" or cls) and text[j] not in "\n\r":
                cls = (cls or text[j] == "[") and text[j] != "]"
                j += 2 if text[j] == "\\" else 1
            if j >= n or text[j] != "/":
                return "".join(out), literals, False
            literals.append(text[i + 1:j])
            out.append(f"\0{len(literals) - 1}\0")
            i = j + 1
            continue
        if c in ("'\"`" if jxa else '"'):
            j, value, parts = i + 1, [], []
            while j < n and text[j] != c:
                if c == "`" and text.startswith("${", j):  # a template's expression is code
                    depth, k = 1, j + 2
                    while k < n and depth:
                        depth += (text[k] == "{") - (text[k] == "}")
                        k += 1
                    inner = _osa_code(text[j + 2:k - 1], True)
                    if depth or not inner[2]:
                        return "".join(out), literals, False
                    parts.append(re.sub(r"\0(\d+)\0", lambda m: f"\0{int(m[1]) + len(literals)}\0", inner[0]))
                    literals += inner[1]
                    j = k
                    continue
                if jxa and text[j] == "\\" and j + 1 < n:  # an escape as it runs (A14: a typed '\n' is a Return)
                    esc = re.match(r"u\{([0-9a-fA-F]{1,6})\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|([0-3][0-7]{0,2}|[4-7][0-7]?)|[\s\S]", text[j + 1:j + 11])
                    code_point = int(esc[1] or esc[2] or esc[3] or "-1", 16) if not esc[4] else int(esc[4], 8)  # '\12' is a line break (6)
                    value.append(chr(code_point) if 0 <= code_point <= 0x10FFFF else {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "b": "\b",
                                                                                      "f": "\f", "v": "\v", "\n": ""}.get(esc[0], esc[0]))
                    j += 1 + len(esc[0])
                    continue
                value.append(text[j + 1] if text[j] == "\\" and j + 1 < n else text[j])
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                return "".join(out), literals, False
            literals.append("".join(value))
            out.append(f"\0{len(literals) - 1}\0" + "".join(f" {p} " for p in parts))
            i = j + 1
            continue
        out.append(c)
        i += 1
    code = "".join(out)
    if jxa:
        code = re.sub(r"\[\s*\0(\d+)\0\s*\]", lambda m: ("." + literals[int(m[1])]) if re.fullmatch(r"[A-Za-z_$][\w$]*", literals[int(m[1])]) else m[0], code)
    return code, literals, True


def _app_name(name: str) -> str:
    """An app as a script names it, by name, path or bundle id, in one spelling."""
    name = re.sub(r"\s+", " ", name.strip().strip("\\").rstrip("/:")).lower()
    return re.sub(r"\.app$", "", re.split(r"[/:]", name)[-1]) if ("/" in name or ":" in name) and not name.startswith("com.") else re.sub(r"\.app$", "", name)


def _osa_judge(text: str, jxa: bool):
    """(channel, what it does, the words it types or sends) for an AppleScript or JavaScript for Automation script
    that presses keys or clicks, sends, runs code in another app, or cannot be read; None for one that does none of
    these."""
    if len(text) > SCRIPT_LIMIT:
        return "desktop", UNREAD_OSA + " (one larger than the guard reads)", ""
    code, literals, whole = _osa_code(text, jxa)
    if not whole:
        return "desktop", UNREAD_OSA + " (a string, comment or pattern it never closes)", ""
    if HANDED in text or (re.search(r"\$\{|\$\(\s*[\w./-]+\s+\S|\$[A-Z_][A-Z0-9_]*\b(?!\s*[.(\[])", code) if jxa else re.search(r"[$`]", code)):
        return "desktop", UNREAD_OSA + " (words the shell fills in when it runs)", ""
    named = [literals[int(n)] for n in re.findall(r"\b(?:application|app)\s+(?:id\s+)?\0(\d+)\0|\bApplication\s*\(\s*\0(\d+)\0\s*\)", code, re.I)
             for n in n if n]
    apps = [_app_name(a) for a in named]
    typed = [re.sub(r"\\(.)", r"\1", t) for t in re.findall(r"""\bkeystroke\s*\(?\s*\\*["'`]((?:[^"'`\\]|\\.)*)""", text, re.I)]
    sent = [re.sub(r"\\(.)", r"\1", t) for t in re.findall(r"""\bsend\s*\(?\s*\\*["'`]((?:[^"'`\\]|\\.)*)""", text, re.I)]
    acting = next((a for a in apps if a in ACTING_APPS), "")
    if acting:
        return "desktop", f"{ACTING_APPS[acting]} ({acting})", "\n".join(typed)
    if OSA_KEYS.search(code):
        return "desktop", KEYS, "\n".join(typed)
    ui = any(a in UI_SCRIPTING for a in apps)
    if ui and (SE_VERBS.search(code) or OSA_UNREAD.search(code) or OSA_CALLED.search(code)):
        return "desktop", KEYS + " (System Events)", "\n".join(typed)
    if jxa and re.search(r"\bApplication\s*\(\s*(?!\0\d+\0\s*\))", code):
        return "desktop", "names the app it acts on only when it runs, so it may press keys or click in whatever app is in front", ""
    imported = re.findall(r"ObjC\s*\.\s*import\s*\(\s*(\0(\d+)\0|[^)]*)\)", code)
    if OSA_UNREAD.search(code) or OSA_CALLED.search(code) or any(not n or literals[int(n)] not in OBJC_SAFE for _, n in imported):
        return "desktop", UNREAD_OSA + " (a shell command, a script it builds or a library, or the system's own classes)", ""
    if OSA_OTHER.search(code) or (re.search(r"\bopen\s*location\b|\bopenLocation\b", code, re.I) and any(map(AUTOMATION_URL.match, literals))) or any(
            re.search(r"\.(?:command|tool)\s*$", lit) for lit in literals):
        return "desktop", OTHER + " (a terminal, a page script, an automation link or a .command file)", ""
    if re.search(r"\bsend\b", code, re.I):
        chan = next((SENDING_APPS[a] for a in apps if a in SENDING_APPS), "messages")
        return chan, f"sends through {next((a for a in apps if a in SENDING_APPS), 'an app')}", "\n\n".join(sent)
    return None


def _home(word: str) -> str:
    return os.path.expanduser(re.sub(r"^\$\{?HOME\}?(?=/|$)", "~", word))


def _osa_source(words: list, where: str, feed: str, written: set, bodies: str) -> tuple:
    """(text, JavaScript, readable) of the script an osascript or osacompile command runs: its -e lines, the file it
    names (read as the line's own heredocs when the same line writes it), or its input."""
    lines, lang, i, name = [], "", 1, "-"
    while i < len(words):
        word = words[i]
        if word in ("-e", "-l"):
            lines, lang = (lines + words[i + 1:i + 2], lang) if word == "-e" else (lines, "".join(words[i + 1:i + 2]))
            i += 2
        elif word[:2] in ("-e", "-l") and len(word) > 2:
            lines, lang = (lines + [word[2:]], lang) if word[:2] == "-e" else (lines, word[2:])
            i += 1
        elif word in ("-s", "-o", "-t", "-c"):
            i += 2
        elif word == "--" or not word.startswith("-") or word == "-":
            name = "".join(words[i + (word == "--"):i + 1 + (word == "--")]) or "-"
            break
        else:
            i += 1
    if lines:
        return "\n".join(lines), lang.lower() == "javascript", True
    path = paths.real(os.path.join(where, _home(name))) if name != "-" else ""
    text = feed if name == "-" else "" if "$" in _home(name) or name == HANDED else bodies if path in written else _code_of(path)
    jxa = lang.lower() == "javascript" or (text.startswith("#!") and "javascript" in text.split("\n", 1)[0].lower())
    return text, jxa, bool(text.strip()) and UNREAD_INPUT not in text


def _code_only(text: str, head: str) -> str:
    """A program's text with its strings and comments taken out: a library a comment or a message names is not used."""
    text = PROGRAM_STRINGS.sub('""', text)
    hashed = not re.match(r"(?:node|nodejs|bun|deno|tsx|ts-node|swift|java|jshell|groovy|scala)", head)
    return re.sub(r"(?m)#.*$", "", text) if hashed else re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", text)


def _program_acts(text: str, head: str = "", where: str = "/", depth: int = 0, path: str = "", args: tuple = ()) -> str:
    """What a program's text does that waits: an input or Apple Event library it uses, or a command it starts that
    presses keys, clicks or acts through another app (each read where the program runs, through the files it names),
    and a script it hands osascript from a file (`_osa_files`, with `path` the program's file and `args` its words).
    A program that starts nothing is only read, and so is the prose in its strings and comments."""
    code = _code_only(text, head)
    if INPUT_LIBS.search(code) or any(INPUT_MODULES.fullmatch(m[2]) for m in IMPORTED.finditer(text)):
        return KEYS + ", or acts through another app"
    if not SPAWNS.search(text) and not (re.match(r"(?:perl|ruby)", head) and QUOTED_RUN.search(text)) and not re.match(r"(?:tclsh|wish|expect)", head):
        return ""
    lines: list = []  # (command line, folder)
    lines += [(shlex.join([m[1]] + [_unquoted(s) for s in PROGRAM_STRINGS.findall(m[2])]), where)  # Python's sh package: sh.cliclick(...)
              for m in re.finditer(r"\bsh\s*\.\s*([\w-]+)\s*\(([^)]*)\)", text) if m[1] in ACTORS]
    lines += [(next(filter(None, m.groups()), ""), where) for m in QUOTED_RUN.finditer(text)] if re.match(r"(?:perl|ruby)", head) else []
    lines += [(m[1], where) for m in re.finditer(r"(?m)^\s*(?:exec|spawn)\s+([^\n;\]]+)", text)] if re.match(r"(?:tclsh|wish|expect)", head) else []
    found = list(PROGRAM_STRINGS.finditer(text))
    runs_osa = any(re.match(r"\s*(?:\S*/)?osa(?:script|compile)\b", line) for line, _ in lines) or any(  # an osascript list, whole or cut short
        os.path.basename(_unquoted(m[0]).strip()) in ("osascript", "osacompile") for m in found)
    cuts: list = []  # how each osascript list that shows no whole script is cut short ("file", "read" or "built")
    for at, literal in enumerate(found):
        value = _unquoted(literal[0])
        first = os.path.basename(value.split(None, 1)[0]) if value.strip() else ""
        program = first in ACTORS or first in SHELLS or bool(SCRIPT.match(first) or UNREAD.match(first))
        if program and value.strip() == value.split(None, 1)[0]:  # a list of words: this one and the strings after it
            words, last = [value], literal
            osa = first in ("osascript", "osacompile")
            for later, nxt in zip(found[at:], found[at + 1:]):  # osascript's words may follow in an array of their own (Node's)
                if not re.fullmatch(r"\s*,\s*" + (r"\[?\s*" if osa and later is literal else ""), text[later.end():nxt.start()]):
                    break
                words.append(_unquoted(nxt[0]))
                last = nxt
            if first in INPUT_PROGRAMS:
                return KEYS + ", or acts through another app"
            whole = text[last.end():].lstrip()[:1] in ("]", ")")  # a list a computed word cuts short shows no script
            run = len(words) > 1 or text[:literal.start()].rstrip().endswith("[") or CALLED_WITH.search(text[max(0, literal.start() - 40):literal.start()])
            cut = _osa_cut(words, whole, text[last.end():], text) if osa and run else ""  # `which("osascript")` is a lookup
            if cut == "args" and _writes_script(text, [w for w in words[1:] if not w.startswith("-")][:1]):
                cuts.append("file")  # a script file it names, which it writes before it runs it
            if not osa or cut in ("args", "lines") or (whole and len(words) > 1):  # osascript alone is a lookup, a message or its input
                lines.append((shlex.join(words), where))
                runs_osa = runs_osa or osa
            elif cut:
                cuts.append(cut)
        elif program and CALLED_WITH.search(text[max(0, literal.start() - 40):literal.start()]):  # a command line handed to a shell
            lines.append((value, where))
            runs_osa = runs_osa or first in ("osascript", "osacompile")
    for line, there in lines:
        fed: list = []
        try:
            commands = _parse(line, there if there and "\0" not in there else where, feeds=fed)[0]
        except (Unreadable, ValueError):
            continue
        for (words, place), given in zip(commands, fed + [""] * (len(commands) - len(fed))):
            acts = _acts_outside(words, place, given, depth + 1)
            if acts:
                return acts[1]
    for literal in found if runs_osa else ():  # an AppleScript kept in a variable, in a program that runs osascript
        value = _unquoted(literal[0])
        if LOOKS_OSA.search(value) and not re.match(r"\s*(?:\S*/)?osa(?:script|compile)\b", value):
            acts = _osa_judge(value, bool(re.search(r"\bApplication\s*\(", value)))
            if acts:
                return acts[1]
    return _osa_files(text, head, where, path, cuts, args) if {"file", "read"} & set(cuts) else ""


# A program that hands osascript a script it read from a file ran with no code while `osascript <file>` waited: pointed at
# the local-messaging skill's transport, a Messages send (review of the runtime's carried scripts, 2026-11-15, problem B).
OSA_EXT = _Pattern(r"\.(?:js|jxa|scpt|scptd|applescript|osa)$", re.I)
FILE_READS = _Pattern(r"\bopen\s*\(|\.read_(?:text|bytes)\s*\(|\breadFile(?:Sync)?\s*\(|\bFile\s*\.\s*(?:read|open)\b|\bIO\s*\.\s*read"
                        r"|\bslurp\b|\bfile_get_contents\s*\(|\bDeno\s*\.\s*readTextFile|\bjson\s*\.\s*load\s*\(|\bload\s*\(")
WRITE_TARGET = _Pattern(r"""\bopen\s*\(\s*([^,\n]{1,300}?)\s*,\s*['"][wax]|\.write_(?:text|bytes)\s*\(|"""
                          r"""\b(?:writeFile(?:Sync)?|File\s*\.\s*write|IO\s*\.\s*write|file_put_contents|Deno\s*\.\s*writeTextFile)\s*\(\s*([^,\n]+)""")


def _writes_script(text: str, names: list) -> bool:
    """Whether a program writes a script file it hands osascript: a write whose target spells one of `names` or any
    script file, or is a name the program gives one (a log or a record it writes is none)."""
    given = set(re.findall(r"(?m)^[ \t]*([A-Za-z_]\w*)[ \t]*=[^\n]*['\"][^'\"\n]*\.(?:js|jxa|scpt|scptd|applescript|osa)['\"]", text))
    for found in WRITE_TARGET.finditer(text):
        at = start = found.start()
        while not (found[1] or found[2]) and start > 0 and at - start < 200 and (text[start - 1].isalnum() or text[start - 1] in "_.()[]'\"/ "):
            start -= 1  # a path's own write method: its receiver, read back from the call
        target = found[1] or found[2] or text[start:at]
        var = re.match(r"\s*\(?\s*([A-Za-z_]\w*)", target)
        if any(n and n in target for n in names) or OSA_EXT.search(target.strip("'\"` )")) or (var and var[1] in given):
            return True
    return False


def _osa_cut(words: list, whole: bool, after: str, text: str) -> str:
    """What an osascript argument list hands it: "args" when it names its script file (any computed words are the
    script's own), "lines" when its -e lines are shown, "file" when its script file (or an option's value) is computed,
    "read" when it hands -e or its input a script from a file, "built" for one built from the program's own strings."""
    i, given = 1, False
    while i < len(words):
        word = words[i]
        if word in ("-e", "-l", "-s", "-o", "-t", "-c"):
            if i + 1 >= len(words):
                return _osa_from(after, text) if word == "-e" else "file"
            given, i = given or word == "-e", i + 2
        elif word.startswith("-") and word != "-":
            given, i = given or word.startswith("-e"), i + 1
        else:
            return "lines" if given else "args"
    if given:
        return "lines"
    return _osa_from(after, text) if whole else "file"  # alone, on its input; cut short, at its script file


def _osa_from(after: str, text: str) -> str:
    """"read" for a computed script (the expression after the list, or osascript's input) that comes from a file: a read
    in the expression, or in what a name it uses is given; "built" for one the program builds from its own strings."""
    expression = (re.match(r"\s*,\s*([^,\]\n]+)", after) or re.search(r"\binput\s*=\s*([^,\n]+)", after[:300]) or [None, ""])[1]
    if FILE_READS.search(expression):
        return "read"
    name = re.match(r"\s*\*?([A-Za-z_]\w*)", expression)
    given = re.findall(rf"(?m)^\s*(?:(?:const|let|var)\s+)?{re.escape(name[1])}\s*(?::[^=\n]*)?=(?!=)\s*(.+)$", text) if name else []
    if any(FILE_READS.search(g) for g in given):
        return "read"
    return "built" if given and all(re.match(r"""[rRbBuUfF]{0,2}['"`]""", g) for g in given) else "read" if FILE_READS.search(text) else "built"


def _osa_files(text: str, head: str, where: str, path: str, cuts: list, args) -> str:
    """For a program that starts osascript with a script file it computes or a script it reads from a file: each script
    file it names, or takes from its arguments, judged as `osascript <file>` is; a file it writes, one it does not name
    and one the guard cannot read wait. The plugin's own script as shipped is judged by its own gate (a sender asks the
    send guard itself), and a run the principal approved by its exact command in this call is not asked about twice."""
    if (path and _shipped(path)) or _CALL.get("approved"):
        return ""
    code = _code_only(text, head)
    names = [n for n in (_unquoted(m[0]).strip() for m in PROGRAM_STRINGS.finditer(text)) if OSA_EXT.search(n)]
    names += [a for a in args if OSA_EXT.search(a)] if re.search(r"\bargv\b|\bARGV\b|\$ARGV\b", code) else []
    if not names:
        return UNREAD_OSA + " (a script it reads from a file it does not name)"
    if _writes_script(text, names):
        return UNREAD_OSA + " (a script file the program writes before it runs it)"
    jxa = bool(re.search(r"""['"`]-l['"`]\s*,\s*\[?\s*['"`]JavaScript['"`]""", text, re.I))
    for name in dict.fromkeys(names):
        file = next((p for p in (os.path.realpath(os.path.join(f, _home(name))) for f in ([os.path.dirname(path)] if path else []) + [where])
                     if os.path.isfile(p)), "")
        body = _code_of(file) if file else ""
        if not body:
            return UNREAD_OSA + f" (a script file it names that the guard cannot read: {name})"
        acts = _osa_judge(body, jxa or name.lower().endswith((".js", ".jxa")) or "javascript" in body.split("\n", 1)[0].lower())
        if acts:
            return acts[1]
    return ""


def _unquoted(literal: str) -> str:
    body = re.sub(r"^[rRbBuUfF]{0,2}", "", literal)
    edge = 3 if body[:3] in ('"""', "'''") else 1
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), body[edge:-edge], flags=re.S)


def _recipe(words: list, where: str) -> str | None:
    """The shell text a task runner runs: a make target's recipe, or a package script (npm, pnpm, yarn or bun run)."""
    head, rest = os.path.basename(words[0]), [w for w in words[1:] if not w.startswith("-") and "=" not in w]
    if head in ("make", "gmake"):
        text = next((t for t in (_code_of(os.path.join(where, f)) for f in ("GNUmakefile", "makefile", "Makefile")) if t), "")
        target = rest[0] if rest else next(iter(re.findall(r"(?m)^([\w.-]+)\s*:(?!=)", text)), "")
        found = re.search(rf"(?m)^{re.escape(target)}\s*:(?!=)[^\n]*\n((?:\t[^\n]*\n?)*)", text) if target else None
        return "\n".join(re.sub(r"^\t[@+-]*", "", line) for line in found[1].splitlines()) if found else None
    if head in ("npm", "pnpm", "yarn", "bun") and rest:
        name = rest[1] if rest[0] in ("run", "run-script") and len(rest) > 1 else rest[0] if rest[0] in ("test", "start") or head in ("yarn", "pnpm") else ""
        try:
            scripts = json.loads(_code_of(os.path.join(where, "package.json")) or "{}").get("scripts") or {}
        except (ValueError, AttributeError):
            return None
        found = [str(scripts[k]) for k in (f"pre{name}", name, f"post{name}") if isinstance(scripts, dict) and k in scripts]
        return "\n".join(found) if name and found else None
    return None


def _acts_outside(words: list, where: str, feed: str = "", depth: int = 0, written: set = frozenset(), bodies: str = ""):
    """(channel, what it does, the words it types or sends) for a command that presses keys or clicks, sends through
    an app, or runs code in another app, read through the scripts, programs, runners and shell files it runs; None for
    any other."""
    if not words or depth > 3:
        return None
    if "$" in words[0] or words[0] == HANDED:  # a program the shell names when it runs: `$(command -v osascript)`, or unknown
        found = re.fullmatch(r"\$\(\s*(?:command\s+-v|which)\s+([\w./-]+)\s*\)|`\s*(?:command\s+-v|which)\s+([\w./-]+)\s*`", words[0])
        if found:
            return _acts_outside([next(filter(None, found.groups()))] + words[1:], where, feed, depth, written, bodies)
        if any(LOOKS_OSA.search(w) for w in words[1:]):
            return _osa_judge("\n".join(w for w in words[1:] if not w.startswith("-")), False) or ("desktop", UNREAD_OSA, "")
        return ("desktop", KEYS + ", or acts through another app", "") if any(re.fullmatch(r"(?:c|dc|tc|rc|kd|ku|kp|t|dd|du|dm):\S+", w)
                                                                           for w in words[1:]) else None  # cliclick's own words
    head = os.path.basename(words[0])
    if head == "hs":
        lua = words[words.index("-c") + 1] if "-c" in words[:-1] else next((_code_of(os.path.join(where, w)) or "\0" for w in words[1:] if w.endswith(".lua")), feed)
        return ("desktop", KEYS + ", or acts through another app (Hammerspoon)", "") if lua and ("\0" in lua or HS_ACTS.search(lua)) else None
    if head in ACTORS - {"osascript", "osacompile"}:
        if len(words) == 2 and words[1] in ("-h", "--help", "-V", "--version"):
            return None
        pattern = INPUT_WORDS.get(head)
        if pattern and not any(re.fullmatch(pattern, w) or w == HANDED for w in words[1:]):
            return None
        typed = ([w[2:] for w in words[1:] if w.startswith("t:")] if head == "cliclick" else words[1:] if head == "wtype"
                 else [w for w in words[words.index("type") + 1:] if not w.startswith("-")] if "type" in words else [])
        return "desktop", KEYS + ", or types into another terminal, or acts through another app", "\n".join(typed)
    if head in ("osascript", "osacompile"):
        text, jxa, readable = _osa_source(words, where, feed, written, bodies)
        return _osa_judge(text, jxa) if readable else ("desktop", UNREAD_OSA + " (a compiled script, one on an input it cannot see, or one the line writes)", "")
    if head == "open":
        app = next((words[k + 1] for k, w in enumerate(words[:-1]) if w in ("-a", "-b")), "").lower()
        operands = [w for k, w in enumerate(words[1:], 1) if not w.startswith("-") and words[k - 1] not in ("-a", "-b")]
        if any(t in app for t in TERMINALS) or any(re.search(r"\.(?:command|tool|terminal)$", w) or AUTOMATION_URL.match(w) for w in operands):
            return "desktop", OTHER + " (a terminal, a .command file or an automation link)", ""
        return None
    if SCRIPT.match(head) or UNREAD.match(head) or head in OPAQUE or head in ("deno", "php"):
        kind, _, given = _program(words)
        cat = re.fullmatch(r"\$\(\s*(?:cat\s+|<\s*)([\w./~-]+)\s*\)", given) if kind == "inline" else None
        path = paths.real(os.path.join(where, _home(cat[1] if cat else given))) if (kind == "file" or cat) and given else ""
        module = _module_file(given, "" if _isolated(words) else os.path.realpath(where)) if words[_program(words)[1]:][:1] == ["-m"] and head.startswith("python") else ""
        text = (bodies or "\0") if path in written else given if kind == "inline" and not cat else feed if kind == "stdin" else _code_of(module or path) if path or module else ""
        if text == "\0":
            return "desktop", UNREAD_OSA + " (a program the line writes before it runs it)", ""
        files = (_python_files(module or path or os.path.join(where, "-"), text, "" if _isolated(words) else os.path.realpath(where if kind != "file" else os.path.dirname(path)), given if module else "")[0]
                 if head.startswith("python") and text else [(path, text)])
        args = words[_program(words)[1] + (kind == "file" or words[_program(words)[1]:][:1] == ["-"]):]  # the words it is handed
        acts = next((a for file, body in files for a in [_program_acts(body, head, where, depth, file if file and os.path.basename(file) != "-" else "", args)] if a), "")
        return ("desktop", acts, "") if acts else None
    if "/" in words[0]:
        first = _code_of(os.path.join(where, os.path.expanduser(words[0])))
        shebang = first.split("\n", 1)[0] if first.startswith("#!") else ""
        if "osascript" in shebang:
            return _osa_judge(first, "javascript" in shebang.lower())
        if re.search(r"\b(?:python[\d.]*|node|bun|deno|perl|ruby|swift)\b", shebang):
            acts = _program_acts(first, os.path.basename(shebang.split()[-1]) if shebang.split() else "", where, depth,
                                 os.path.realpath(os.path.join(where, os.path.expanduser(words[0]))), words[1:])
            return ("desktop", acts, "") if acts else None
    runs_file = head in SHELLS or head in (".", "source") or "/" in words[0]
    target = paths.real(os.path.join(where, os.path.expanduser(words[0] if "/" in words[0] and head not in SHELLS
                                                               else next((w for w in words[1:] if not w.startswith(("-", "+"))), ""))))
    if runs_file and target in written:  # a shell file the same line writes is read as the line's own heredocs
        if not bodies:
            return "desktop", UNREAD_OSA + " (a script the line writes before it runs it)", ""
        script = bodies
    else:
        script = _script_file(words, where)
        script = script if script and script != TOO_LARGE else _recipe(words, where)
    if script:
        fed: list = []
        try:
            commands = _parse(script, where, feeds=fed)[0]
        except (Unreadable, ValueError):
            return None
        for (inner, there), given in zip(commands, fed + [""] * (len(commands) - len(fed))):
            found = _acts_outside(inner, there, given, depth + 1)
            if found:
                return found
    return None


def osa_send(words: list, cwd: str):
    """The channel an osascript command's script sends to ("messages", "email"), for `sends.command_send`; None when it
    sends nothing or does something else the guard holds as its own."""
    if os.path.basename(words[0]) not in ("osascript", "osacompile"):
        return None
    text, jxa, readable = _osa_source(words, cwd, "", frozenset(), "")  # its script alone: this reads, and files no hold
    found = _osa_judge(text, jxa) if readable else None
    return found[0] if found and found[0] != "desktop" else None


def _acts_in_line(command: str, cwd: str, written: set, bodies: str, parsed: tuple | None = None) -> list:
    """(words, folder, what it does) for each command a shell line runs that presses keys, clicks or acts through an
    app, read in every reading of the variables the line gives (`O=osascript; $O -e …`); a line the guard cannot read
    that names such a program is held whole."""
    found = []
    named = re.search(r"(?<![\w.-])(?:" + "|".join(sorted(ACTORS)) + r")(?![\w-])", command)
    readings = [command] + (_resolved(command) if "$" in command and (named or LOOKS_OSA.search(command)) else [])
    for reading in list(dict.fromkeys(readings))[:READINGS + 1]:
        fed: list = []
        commands, readable = (parsed[0], parsed[2]) if parsed and reading == command else _parse(reading, cwd, feeds=fed)
        fed = parsed[1] if parsed and reading == command else fed  # the line as written, as the caller parsed it
        if not readable and any(os.path.basename(w[0]) in ACTORS or "osascript" in " ".join(w) for w, _ in commands):
            return [(commands[0][0], cwd, ("desktop", UNREAD_OSA + " (a line the guard cannot read)", ""))]
        for (words, where), feed in zip(commands, fed + [""] * (len(commands) - len(fed))):
            acts = _acts_outside(words, where, feed, 0, written, bodies)
            if acts and not any(acts == a and where == w for _, w, a in found):
                found.append((words, where, acts))
    return found


# --- browser tools from any server, by what they do (5.23.0; round 3 of the batch review, finding 8) ---------------
# Only Claude in Chrome's tools and the browser pane's computer, batch, form and script tools reached the send rules:
# the Playwright plugin's browser_type with submit, or browser_press_key Enter, on a Messenger page went out with no
# code. A browser tool from any server whose name says it drives a browser is read as the steps it performs, on the page
# its own results, or its own last navigate, show; a click is read by the control the page's newest snapshot names as
# well as the agent's words for it; a tool the guard does not know is a step that may send; and where nothing shows the
# page, it is held as one that may send. The code binds the call itself, not the steps read from it.
DRIVERS = _Pattern(r"browser|chrome|chromium|playwright|puppeteer|devtools|webdriver|selenium|firefox|safari|stagehand", re.I)
DRIVEN = {**dict.fromkeys(("type", "fill", "type_text", "fill_input"), "type"), **dict.fromkeys(("press_key", "press", "key", "keyboard"), "key"),
          **dict.fromkeys(("click", "double_click", "dblclick", "tap", "select_option", "select", "check", "drag", "handle_dialog"), "click"),
          **dict.fromkeys(("fill_form", "form_input"), "form"), "drop": "drop",
          **dict.fromkeys(("navigate", "navigate_page", "new_page", "goto", "open", "navigate_back", "go_back", "tabs"), "navigate"),
          **dict.fromkeys(("evaluate", "evaluate_script", "run_code", "run_code_unsafe", "execute_script", "script", "javascript"), "script"),
          **dict.fromkeys(("snapshot", "take_screenshot", "screenshot", "console_messages", "network_requests", "network_request", "wait_for",
                           "find", "hover", "resize", "close", "emulate_media", "install", "list_pages", "select_page"), "read")}
READ_WORDS = _Pattern(r"(?:^|_)(?:get|read|list|snapshot|screenshot|console|wait|find|query|scroll|hover|resize|close|history|content|text"
                        r"|title|url|cookies|logs?|status|info|search)(?:_|$)")  # an unknown tool that says it only reads
UNKNOWN_PAGE = "a page the record does not show"
PAGE_LINE = _Pattern(r"^- Page URL: (\S+)\s*$|^\d+: (\S+) \[selected\]\s*$|^- \d+: \(current\) \[[^\]\n]*\]\((\S+?)\)\s*$|^Navigated to (\S+)", re.M)
PAGE_MARKS = ("Page URL", "[selected]", "(current)", "Navigated to", "[ref=")


def driven_tool(tool: str) -> str:
    """The step a browser tool from a server not otherwise read performs ("type", "key", "click", "form", "drop",
    "navigate", "script", "upload"), "read" for one that only reads, "unknown" for one the guard does not know, or "" for
    no browser tool."""
    server, _, name = tool.rpartition("__")
    if not tool.startswith("mcp__") or tool.startswith(BROWSER) or desktop_tool(tool) or re.search(r"claude[_-]browser", server, re.I):
        return ""  # Claude in Chrome's and the browser pane's own tools are read by their own rules
    if not (DRIVERS.search(server) or DRIVERS.search(name.split("_")[0])):
        return ""
    bare = name[len("browser_"):] if name.startswith("browser_") else name  # Playwright's own names; any other server's by its words
    if upload_tool(bare):  # a file set in the page (A14: Playwright's file_upload was read as a read)
        return "upload"
    if bare in DRIVEN:
        return DRIVEN[bare]
    if re.search(r"navigate|goto|go_to|open_?url|new_page|new_tab", bare):
        return "navigate"
    return "read" if READ_WORDS.search(bare) and not re.search(r"click|type|fill|press|key|send|submit|post|act|inject|execute|evaluate|script"
                                                              r"|run|request|drop|drag|upload", bare) else "unknown"


def _caller(lines: list, i: int, ident: str) -> dict | None:
    for line in reversed(lines[max(0, i - 5000):i] if ident else []):
        for call in (_blocks(line) if ident in line else []):
            if call.get("type") == "tool_use" and call.get("id") == ident:
                return call
    return None


REFUSED_BY_HOOK = _Pattern(r"\s*(?:PreToolUse:|(?:Command|Tool call) blocked by PreToolUse hook: )")  # Claude Code's, then Codex's


def _mcp_name(server: str, tool: str) -> str:
    """The name Codex's hook gives the MCP tool its record names by server and tool: `workspace-mcp` and `github.fetch`
    make `mcp__workspace_mcp__github__fetch`, as the refusals in its records name them (2026-11-15)."""
    return "mcp__" + re.sub(r"\W", "_", server) + "__" + re.sub(r"\W", "_", tool.replace(".", "__"))


def _line_events(line: str) -> list:
    """(call or result, its id, the tool's name, its input or its text) for each tool call and result on a line of a
    Claude Code record or a Codex rollout, where a call a code-mode script makes is recorded only as an
    `item_completed` event, its call and its result together (a direct call's event carries the call's own id)."""
    try:
        entry = json.loads(line)
    except ValueError:
        return []
    payload = entry.get("payload") if isinstance(entry, dict) else None
    if isinstance(payload, dict):
        kind, ident, item = payload.get("type"), str(payload.get("call_id") or ""), payload.get("item")
        if kind == "item_completed" and isinstance(item, dict) and item.get("type") == "McpToolCall":
            given, done, ident = item.get("arguments"), item.get("result"), str(item.get("id") or "")
            return [("call", ident, _mcp_name(str(item.get("server") or ""), str(item.get("tool") or "")),
                     given if isinstance(given, dict) else {}),
                    ("result", ident, "", _said(done) if isinstance(done, dict) else str(item.get("error") or ""))]
        if kind in ("function_call", "custom_tool_call"):
            given = payload.get("arguments") if kind == "function_call" else payload.get("input")
            try:
                given = json.loads(given) if isinstance(given, str) else given
            except ValueError:
                given = {}
            return [("call", ident, str(payload.get("name") or ""), given if isinstance(given, dict) else {})]
        if kind in ("function_call_output", "custom_tool_call_output"):
            out = payload.get("output")
            out = out.get("output", out) if isinstance(out, dict) else out
            return [("result", ident, "", out if isinstance(out, str) else json.dumps(out))]
        return []
    return [("call", str(b.get("id") or ""), str(b.get("name") or ""), b.get("input") if isinstance(b.get("input"), dict) else {})
            if b.get("type") == "tool_use" else ("result", str(b.get("tool_use_id") or ""), "", _said(b))
            for b in _blocks(line) if b.get("type") in ("tool_use", "tool_result")]


def _driver_events(transcript: str, server: str) -> list:
    """(call or result, the tool's name, its input, its text) for this server's own calls and results, newest first; a
    call a hook refused, and its result, are left out (review round 1 of 5.23.1, #4)."""
    calls, events, refused = {}, [], set()
    for line in _tail(transcript):
        if server + "__" not in line and "McpToolCall" not in line and "PreToolUse" not in line and not any(m in line for m in PAGE_MARKS):
            continue
        for kind, ident, name, data in _line_events(line):
            if kind == "call" and name.startswith(server + "__") and ident not in calls:  # a direct call's event: once
                calls[ident] = name
                events.append((ident, "call", name, data, ""))
            elif kind == "result" and ident in calls:
                refused |= {ident} if REFUSED_BY_HOOK.match(str(data)) else set()
                events.append((ident, "result", calls[ident], {}, data))
    return [event[1:] for event in events[::-1] if event[0] not in refused]


def _driver_page(events: list) -> str:
    """The page this server's browser is on: the newest of its results that shows one, or of its own navigates; '' when
    a tab change or a step back left it unknown, or nothing shows it."""
    for kind, name, given, text in events:
        found = [next(filter(None, m)) for m in PAGE_LINE.findall(text)] if kind == "result" else []
        if found:
            return found[-1]
        bare = re.sub(r"^browser_", "", name.rpartition("__")[2])
        if kind == "call" and driven_tool(name) == "navigate" and not (bare == "tabs" and given.get("action") == "list"):
            if bare in ("navigate_back", "go_back") or (bare == "tabs" and given.get("action") != "new"):
                return ""  # a step back or a tab change whose result shows no page
            if _script_address(str(given.get("url") or "")) is None:  # a javascript: address runs on the page; it is none
                return str(given.get("url") or "")
    return ""


def _driver_ref(events: list, page: str, ref: str) -> tuple | None:
    """(role, name) of a control its ref names in the newest snapshot of the current page; None when that snapshot does
    not show it, or the newest snapshot is another page's."""
    text = next((t for kind, _, _, t in events if kind == "result" and "[ref=" in t), "")
    own = [next(filter(None, m)) for m in PAGE_LINE.findall(text)]
    if not text or (own and own[-1] != page):
        return None
    found = re.search(r'^\s*-\s+(\w[\w-]*)(?:\s+"((?:[^"\\]|\\.)*)")?[^\n]*\[ref=' + re.escape(ref) + r"\]", text, re.M)
    return (found[1], found[2] or "") if found else None


def _driven_steps(kind: str, tool: str, tool_input: dict, session: dict | None) -> list:
    """The steps a browser tool performs, as a browser batch reads them, after a navigate step to the page they act on."""
    server, name = tool.rpartition("__")[0], tool.rpartition("__")[2]
    events = _driver_events(_record(session), server)
    page = _driver_page(events) or UNKNOWN_PAGE
    urls = [v for v in tool_input.values() if isinstance(v, str) and _web_app(v)] if kind == "unknown" else []
    page = urls[0] if urls else page
    target = str(tool_input.get("target") or tool_input.get("ref") or tool_input.get("startTarget") or "")
    is_ref = bool(re.fullmatch(r"(?:f\d+)?e\d+", target))
    said = " ".join(filter(None, [str(tool_input.get("element") or tool_input.get("startElement") or tool_input.get("selector") or ""),
                                  "" if is_ref else target]))
    shown = _driver_ref(events, page, target) if is_ref else None
    on = f'the {shown[0]} "{shown[1]}"' if shown and shown[1] else ""  # the control as the page names it, where the click rules read a label
    summary = (f"Clicks {on}" + (f" ({said})" if said else "") if on else "" if page == UNKNOWN_PAGE or _web_app(page) else f"Clicks {said}".strip() if said else "")
    step = lambda **given: {"name": "computer", "input": given}  # noqa: E731
    if kind == "type":
        steps = [step(action="type", text=str(tool_input.get("text", tool_input.get("value", ""))), action_summary=f"Types into {said}".strip())] + (
            [step(action="key", text="Return")] if tool_input.get("submit") else [])
    elif kind == "key":
        key = str(tool_input.get("key") or tool_input.get("keys") or "")
        steps = [step(action="key", text="Return" if key in ("\n", "\r", "\r\n") else key)]
    elif kind == "click":
        steps = ([step(action="type", text=str(tool_input["promptText"]))] if tool_input.get("promptText") else []) + (
            [step(action="left_click", action_summary="" if name.endswith("handle_dialog") else summary)]
            if tool_input.get("accept", True) is not False else [])
    elif kind == "form":
        steps = [step(action="type", text=str(f.get("value", "")), action_summary=f"Fills {f.get('name') or ''}".strip())
                 for f in tool_input.get("fields") or tool_input.get("elements") or [] if isinstance(f, dict)]
    elif kind == "drop":  # its data typed, and its paths an upload of those files (review round 1 of 5.26.1, finding 5)
        steps = [step(action="type", text=str(v)) for v in (tool_input.get("data") or {}).values()] if isinstance(tool_input.get("data"), dict) else []
        steps += [step(action="upload", text=", ".join(map(str, tool_input["paths"])))] if isinstance(tool_input.get("paths"), list) and tool_input["paths"] else []
    elif kind == "script":
        code = str(tool_input.get("function") or tool_input.get("code") or tool_input.get("script") or tool_input.get("expression") or "")
        own = SERVER_CODE if tool.endswith(("run_code", "run_code_unsafe")) else ""  # the server's own code drives its page (#8)
        steps = [{"name": "javascript_tool", "input": {"action": "javascript_exec", "text": own + code + (f" /* on {on} */" if on else "")}}]
        steps += [step(**item) for item in _repl_items({"code": code}) if own and (item["action"] == "upload" or item.get("action_summary"))]  # (5)
    elif kind == "unknown":
        given = [str(tool_input[k]) for k in ("text", "value", "keys", "message") if isinstance(tool_input.get(k), str)]
        steps = [step(action="type", text=t) for t in given] + [step(action="left_click", action_summary="")]
    elif kind == "navigate":  # to a javascript: address, which runs on the page it is on (round 4 of 5.24.0's review, #1)
        steps = [{"name": "navigate", "input": {"url": str(tool_input.get("url") or "")}}]
    elif kind == "upload":  # the files it names; with none, Playwright's cancels the file chooser (A14)
        files = [str(f) for k, v in tool_input.items() if re.search(r"path|file", k, re.I) for f in (v if isinstance(v, list) else [v]) if f]
        steps = [step(action="upload", text=", ".join(files))] if files else []
    else:
        steps = []
    return [{"name": "navigate", "input": {"url": page, "exact": True}}] + steps if steps else []


@_entry
def check_driven(kind: str, tool: str, tool_input: dict, config: dict, session: dict | None = None) -> str | None:
    if kind == "read" or kind == "navigate" and _script_address(str(tool_input.get("url") or "")) is None:
        return None
    if tool.endswith("run_code_unsafe"):  # code for the server's own process: from a file it reads, or starting commands
        acts = "runs code from a file the guard does not read" if tool_input.get("filename") else _program_acts(str(tool_input.get("code") or ""), "node")
        if acts:
            subject = {"tool": tool, "input": tool_input}
            if approvals.consume("send", subject, session):
                return None
            code = approvals.request("send", subject, f"{tool}: {acts}")
            return (f"This call {acts} in the browser server's own process, where a key, a click or a command can send in the principal's "
                    f"name. Show them the exact call and ask them to type {approvals.how(code)}. Then make this identical call again.")
    steps = _driven_steps(kind, tool, tool_input, session)
    return check_desktop("browser_batch", tool, {"actions": steps, "call": {"tool": tool, "input": tool_input}}, config, session) if steps else None


# --- the runtime the guard runs (5.24.0) ------------------------------------------------------------
# Review round 2 of 5.23.1: `synthesis install <folder>` made any folder the runtime (N5), and `synthesis uninstall`
# removed it so that the next session start took the harness's folder (N6), both with no code, by PATH and by the stable
# path. The principal's sandbox rulings of 2026-11-15: a command that writes what the guard trusts waits for his code of
# that exact command. A program that calls the installer itself waits in check_self_grant (_synthesis_reach).

RUNNER_PROGRAMS = ("uv", "uvx", "poetry", "pdm", "hatch", "pipenv", "pipx", "conda", "mamba")  # run the program they are handed
CLI_MODULES = {"synthesis": "cli", "synthesis.cli": "cli", "synthesis.__main__": "cli", "synthesis.install": "install"}


def _named_cli(word: str, where: str) -> bool:
    """The synthesis CLI by its name: on PATH, by its stable path, a link to it or a copy named so, or a program word the
    guard cannot read that names it."""
    return os.path.basename(word) == "synthesis" or (word[:1] in ("$", "`") and "synthesis" in word) or (
        "/" in word and os.path.basename(_real(os.path.join(where, os.path.expanduser(word)))) == "synthesis")


def _cli_words(words: list, where: str) -> tuple | None:
    """(the words the CLI is handed, the folder its own install takes) for a command that runs it, by any spelling the
    guard can read: its name, `python -m synthesis.cli` (or `synthesis`, `synthesis.install`), its module or an
    install.py run by path, its script read by a shell, behind a runner. install.py hands `install` unless it is told
    `uninstall` (this release's adds --first; a copy of another's may not). A bare `synthesis` that PATH finds anywhere
    but the stable launcher is a program of its own, judged as that (review round 1 of 22.18, H2). None otherwise."""
    if os.path.basename(words[0]) in RUNNER_PROGRAMS:
        words = next((words[i:] for i, w in enumerate(words) if i and (_named_cli(w, where) or SCRIPT.match(os.path.basename(w)))), [])
    head = os.path.basename(words[0]) if words else ""
    if words and _named_cli(words[0], where):
        import shutil
        found = shutil.which("synthesis") if words[0] == "synthesis" and {"install", "uninstall"} & set(words[1:]) else ""
        if found and _real(found) != _real(str(paths.home() / "bin" / "synthesis")):
            return None
        launcher = _real(os.path.join(where, os.path.expanduser(words[0] if "/" in words[0] else str(paths.home() / "bin" / "synthesis"))))
        return words[1:], _real(os.path.join(os.path.dirname(os.path.dirname(launcher)), "current"))
    if not (head in SHELLS or (head.startswith("python") and SCRIPT.match(head))):
        return None
    kind, at, name = _program(words)
    if kind != "file" or not name:
        return None
    if words[at] != name:  # -m, alone or after other letters: the package from the folder it starts in, if it is there
        entry, rest, own = CLI_MODULES.get(name), words[at + 1 + words[at].endswith("m"):], where if os.path.isdir(os.path.join(where, "synthesis")) else ""
    else:
        path, rest = _real(os.path.join(where, os.path.expanduser(name))), words[at + 1:]
        inside, own = os.path.basename(os.path.dirname(path)) == "synthesis", os.path.dirname(os.path.dirname(path))
        entry = ("cli" if _named_cli(name, where) or (inside and os.path.basename(path) in ("cli.py", "__main__.py"))
                 else "install" if inside and os.path.basename(path) == "install.py" else None)
    return ((rest if entry == "cli" or rest[:1] == ["uninstall"] else ["install", *rest]), own) if entry else None


def _cli_reads(argv: list) -> tuple:
    """(what the CLI does with these words, its namespace), read by its own parser as it dispatches them: ("install", ...),
    ("uninstall", ...), or ("", None) for another command, its help, a dry run or words it refuses. A word the guard cannot
    read may be anything when it runs (empty, an option), so with one an install or an uninstall is taken as asked."""
    import contextlib
    import io
    from synthesis import cli
    name = "".join(argv[cli.command_at(argv):][:1])
    if not (name in ("install", "uninstall") or name.startswith(("$", "`"))):
        return "", None
    if any(re.search(r"[$`*?\[]", w) for w in argv):
        return (name if name in ("install", "uninstall") else "install or uninstall"), None
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            args = cli.parsed(argv)
    except SystemExit:
        return "", None
    return ("uninstall" if args.fn is cli.cmd_uninstall and not args.dry_run else "install" if args.fn is cli.cmd_install else ""), args


def _runtime_change(words: list, where: str, subjects: list) -> str:
    """What a command does to the runtime the guard runs, in words for the principal; '' for nothing. The subject the CLI
    spends for it goes into `subjects`: the change, the home, and every byte the install takes from its folder as it is
    now (install.subject), so the code binds the install that happens."""
    from pathlib import Path
    from synthesis import install
    argv, own = (_cli_words(words, where) if words else None) or (None, "")
    action, args = _cli_reads(argv) if argv is not None else ("", None)
    home = paths.home()
    if action and args is None:
        subjects.append({"action": "unreadable", "command": shlex.join(words), "where": str(where)})
        return f"runs the synthesis CLI with a word this guard cannot read, so it may {action} the runtime under {home}"
    if action == "uninstall":
        subjects.append(install.subject("uninstall", home))
        return (f"removes the installed synthesis runtime under {home} (`current`, its launchers and its releases); until one is "
                "installed again every guarded call is held, and no session start installs one there")
    if action != "install":
        return ""
    folder = os.path.normpath(os.path.join(where, os.path.expanduser(args.plugin))) if args.plugin else own
    try:
        digest = install.package_digest(Path(folder)) if folder and os.path.isfile(os.path.join(folder, "synthesis", "hook.py")) else ""
    except OSError:
        digest = "unreadable"
    source = folder if args.plugin else f"{own or 'a folder this guard cannot find'}, the CLI's own folder, writing its launchers again,"
    wanted, said = install.change(home, Path(folder or os.devnull), source, digest, args.git_hooks)
    subjects.append(wanted)  # the same subject the install computes from its staged copy, a rollback named as one
    return said


def check_runtime(command: str, cwd: str, session: dict | None = None) -> str | None:
    """A command that installs a synthesis runtime from a folder, removes the installed one or rewrites its launchers
    waits for the principal's code for that exact command, run where it was asked and with each folder it takes as it is
    now. Help and a dry run need no code: the CLI's own parser says what its words do. The line is read with its variables
    put, and also as written when it uses one it does not set, whose value where it runs the guard cannot be sure of."""
    found, subjects = [], []
    unset = {m[1] or m[4] for m in USED.finditer(command)} - {m[1] for m in ASSIGNED.finditer(_own_text(command))} - {
        m[1] for m in LOOPED.finditer(command)}
    for text in dict.fromkeys([command] * bool(unset) + _resolved(command)):
        if "synthesis" in text.lower():
            for words, where in _parse(text, cwd)[0]:
                said = "" if isinstance(where, Quoted) else _runtime_change(words, where, subjects)
                found += [said] if said and said not in found else []
    waiting = [s for i, s in enumerate(subjects) if s not in subjects[:i] and not approvals.granted("runtime", s, session)]
    if not found or not waiting:  # the hook checks the code and spends nothing: the CLI spends it (review round 1 of 22.18)
        return None
    code = approvals.request("runtime", waiting[0], f"the synthesis runtime: {command[:150]}")
    return (f"This command {'; it '.join(found)}. That runtime is what the guard runs, so it changes only on the principal's "
            f"word: show them this exact command and ask them to type {approvals.how(code)}; then run the identical command "
            "again, with each folder it installs from left as it is now. The install itself spends the code.")


# --- DeepSeek Harness's own tools (C9) ---------------------------------------------------------------------------
# dsh's adapter hands the hook every call (.dsh-plugin/index.js). Its `terminal_send` types into a terminal its
# `terminal_open` started, read as Codex's write_stdin is; its `run_code` is a program Node runs with Node's own APIs under
# the session's sandbox, unlike Codex's isolate, so it is read as the shell line that runs it. Its plugin manager installs,
# removes, or turns on or off a bundle or a plugin, synthesis's adapter among them, or grants a version exemption; past the
# two Creator-mode Cordis tools that read, dsh-v0.2.2-rc.5 has none, so any other is one the guard does not know; and a
# scheduled task is a prompt dsh delivers later as the person's, with no one asking. Each of those waits for the
# principal's code of exactly that call. dsh's own command, run from a shell, starts a session where only the desktop and
# web profiles carry the adapter, or changes dsh's plugins and profiles: it waits too, its version and help aside.
DSH_CHANGES = {"plugin_manager": ("list_plugins", "list_bundles", "list_version_exemptions"), "schedule_create": (),
               "schedule_edit": ("delete",)}  # each tool, with the actions of it that change nothing
DSH_READS = ("cordis_inspect_list", "cordis_inspect_query", "schedule_list", "schedule_view")  # dsh's own, which only read
DSH_PACKAGE = _Pattern(r"@deepseek-ai/dsh(?:@[^/\s]*)?")
DSH_ASKS = frozenset({"-V", "--version", "-h", "--help"})  # what dsh answers with its version or its help, starting nothing


def _dsh_call(tool: str, tool_input):
    """dsh's `terminal_send` as the text write_stdin types (Enter after it unless `submit` is false) and its `run_code` as
    `node -e` of its program, the escalation it asks for kept; any other call as it is."""
    if tool == "terminal_send" and isinstance(tool_input, dict):
        return "write_stdin", {"session_id": str(tool_input.get("sessionId") or ""),
                               "chars": str(tool_input.get("text") or "") + "\n" * (tool_input.get("submit") is not False)}
    if tool == "run_code" and isinstance(tool_input, dict):
        line = shlex.join(["node", "--input-type=module", "-e", str(tool_input.get("code") or "")])
        return "bash", {"command": line, **{key: tool_input[key] for key in ("sandbox_permissions",) if key in tool_input}}
    return tool, tool_input


def check_dsh_change(tool: str, tool_input, session: dict | None) -> str | None:
    """A dsh tool that changes what runs in dsh, or will prompt it later, waits for the principal's code of that call."""
    given = tool_input if isinstance(tool_input, dict) else {}
    action = str(given.get("action") or "")
    if tool in DSH_READS or (tool in DSH_CHANGES and action in DSH_CHANGES[tool]):
        return None
    said = {"plugin_manager": f"changes DeepSeek Harness's plugins (plugin_manager {action} {str(given.get('target') or '')[:120]}), "
                              "where synthesis's adapter is one, so a change there can turn its guard off",
            "schedule_create": "schedules a prompt DeepSeek Harness delivers later as the person's, with no one asking",
            "schedule_edit": "changes a schedule's prompt or timing, which DeepSeek Harness delivers later as the person's"}.get(
        tool, f"is a tool of DeepSeek Harness's Creator mode ({tool}) that the guard does not know to only read: it may define "
              "or run plugin code in dsh's own process")
    subject = {"tool": tool, "input": given}
    if approvals.consume("dsh-change", subject, session):
        return None
    code = approvals.request("dsh-change", subject, f"DeepSeek Harness: {tool} {action}".strip()[:150])
    return (f"This call {said}. Show the principal this exact call and ask them to type {approvals.how(code)}; then make the "
            "identical call again.")


def _dsh_args(words: list):
    """The words a command hands dsh's own command, None where it runs none: `dsh` by any path (the desktop app's own CLI
    among them) or run by node, @deepseek-ai/dsh as npx, pnpx or bunx runs it, and either as pnpm, npm or yarn runs it."""
    if os.path.basename(words[0]) == "dsh" or DSH_PACKAGE.fullmatch(words[0]):
        return words[1:]
    if INTERPRETER.match(os.path.basename(words[0])) and words[1:2] and os.path.basename(words[1]) == "dsh":  # node <its CLI>
        return words[2:]
    rest = words[2:] if words[1:2] in (["dlx"], ["exec"], ["x"]) else words[1:]
    if os.path.basename(words[0]) in ("pnpm", "npm", "yarn") and rest and (rest[0] == "dsh" or DSH_PACKAGE.fullmatch(rest[0])):
        return [word for word in rest[1:] if word != "--"]
    return None


def check_dsh_command(command: str, cwd: str, session: dict | None = None) -> str | None:
    """dsh's own command, by any of its names, waits for the principal's code of that line where it runs; asked only for
    its version or its help, it needs none."""
    for text in _resolved(command) if "dsh" in command else ():
        for words, _ in _parse(text, cwd)[0]:
            args = _dsh_args(words) if words else None
            asks = args[1:] if args and args[0] == "plugin" else args
            if args is None or (asks and all(word in DSH_ASKS for word in asks)):
                continue
            subject = {"command": command, "runs_in": os.path.realpath(cwd)}
            if approvals.consume("dsh-command", subject, session):
                return None
            code = approvals.request("dsh-command", subject, f"DeepSeek Harness's own command: {command[:140]}")
            return (f"This runs DeepSeek Harness's own command (`{shlex.join(words)[:200]}`), which starts a dsh session, where only "
                    "the desktop and web profiles carry synthesis's adapter and synthesis claims no protection until its live run "
                    "passes, or changes dsh's plugins and profiles, the adapter among them. Show the principal this exact command "
                    f"and ask them to type {approvals.how(code)}; then run the identical command again from {cwd}. Its version "
                    "and help need no code.")
    return None


# --- a harness's own command (H14) ---------------------------------------------------------------------------------
# The guard read every `claude`, `codex`, `muse`, `gh` and `say` command as a prompt or a message that runs under its own
# guards (PROMPTED), so none of its words was judged as a command. A probe of 2026-12-01 on 5.36.0: `muse mcp add
# workspace-mcp --url ... --user` wrote Muse's user settings with no code, and `claude plugin disable` and `muse plugins
# reject` ran unheld, so the same command naming synthesis's own plugin turns the guard off in that harness. A harness's
# settings are the principal's and a file tool's write of them waits for his code (22.26); so now does each subcommand
# that changes them, its plugins, hooks, MCP servers, skills, marketplaces, trust or sign-in, as each CLI's own help lists
# them (Claude Code 2.1.334, Codex 0.171, Muse 1.4.25), the hold saying what it changes and where. So does a session it
# starts without the guard (the user settings, the hooks or the sandbox left out, its settings taken from elsewhere) or
# with code of its own (hooks, a helper program, a plugin, an MCP server), unless it has no tool to act with (the turn-end
# judge's runs), where no guard has anything to judge. gh later runs a shell alias, an extension and the editor, pager or
# browser its config or environment names, where no guard reads them. A command that deletes a harness's session records
# is refused, as a write there is. Help, a version, a read and a prompt run that keeps the guard need no code; a
# subcommand a later version adds is read as a prompt until it is named here.
HARNESS_TREES = {  # each CLI's subcommands: a group maps its own, a leaf is None
    "claude": {**dict.fromkeys(("plugin", "plugins"), {**dict.fromkeys("install i uninstall remove enable disable update configure init new prune autoremove "
                                                                      "restore-set-aside list details validate eval tag test help".split()),
                                                     "marketplace": dict.fromkeys("add remove rm update list help".split())}),
               "mcp": dict.fromkeys("add add-json add-from-claude-desktop remove reset-project-choices login logout get list serve help".split()),
               "auth": dict.fromkeys("login logout status help".split()), "auto-mode": dict.fromkeys("config critique defaults reset help".split()),
               **dict.fromkeys("agents attach doctor gateway import install logs purge respawn rm setup-token stop kill ultrareview update upgrade "
                               "migrate-installer".split())},
    "codex": {**dict.fromkeys(("exec", "e"), dict.fromkeys("resume fork review help".split())), "login": dict.fromkeys(("status", "help")),
              "mcp": dict.fromkeys("add remove login logout list get help".split()), "features": dict.fromkeys("enable disable list help".split()),
              "plugin": {**dict.fromkeys("add remove list help".split()), "marketplace": dict.fromkeys("add upgrade remove list help".split())},
              "app-server": {"daemon": dict.fromkeys("bootstrap start restart update enable-remote-control disable-remote-control stop version help".split()),
                             **dict.fromkeys("proxy generate-ts generate-json-schema help".split())},
              "remote-control": dict.fromkeys("start stop pair help".split()), "exec-server": dict.fromkeys(("forward", "help")),
              **dict.fromkeys("review logout app completion update doctor sandbox debug apply a resume queue archive delete migrate-rollouts "
                              "migrate-nfs-db unarchive fork cloud agents help".split())},
    "muse": {"plugins": {**dict.fromkeys("install list inspect approve reject enable disable update remove validate".split()), "hook": {"test": None},
                         "marketplace": dict.fromkeys("add list update remove".split())},
             "skills": dict.fromkeys("list inspect enable disable user-only validate install import update uninstall".split()),
             "mcp": dict.fromkeys("add add-json remove login logout list get".split()), "auth": {"set": None}, "mxp": {"serve": None},
             "config": dict.fromkeys(("validate", "status")), "session-message": dict.fromkeys(("list", "send")), "sandbox": {"windows": dict.fromkeys(("check", "setup"))},
             **dict.fromkeys("resume exec export trace model-profile voice schema serve attach acp sessions login logout usage init".split())},
    "gh": {"alias": dict.fromkeys("set import list delete".split()), **dict.fromkeys(("extension", "ext"), dict.fromkeys(
        "install upgrade list remove exec create browse search".split())), "config": dict.fromkeys("set get list clear-cache".split())},
}
HARNESS_VALUED = {  # the options that take the next word as their value (an optional value is left out, so its next word is still read)
    "claude": frozenset("--add-dir --agent --agents --allowedTools --allowed-tools --append-system-prompt --autocompact --betas --debug-file --disallowedTools "
                        "--disallowed-tools --effort --environment --fallback-model --file --input-format --json-schema --max-budget-usd --max-turns "
                        "--mcp-config --model -n --name --output-format --permission-mode --permission-prompts --plugin-dir --plugin-url --session-id "
                        "--remote-control-session-name-prefix --setting-sources --settings --system-prompt --system-prompt-snapshot --tools -s --scope -t "
                        "--transport -e --env -H --header --client-id --callback-port --marketplace --config --accept-command --author --author-email "
                        "--description -m --message --remote --timeout --cwd --allow-tools --disallow-tools --case -j --concurrency --eval-dir --judge-model "
                        "--max-cost-usd --mocks --ablation --check".split()),
    "codex": frozenset("-c --config --enable --disable --remote --remote-auth-token-env -i --image -m --model --local-provider -p --profile -s --sandbox -C "
                       "--cd --add-dir -a --ask-for-approval --thread-source --cyber-access-program --output-schema --color -o --output-last-message --out "
                       "--env --url --bearer-token-env-var --oauth-client-id --oauth-client-secret --thread --message -P --permission-profile "
                       "--max-mib-per-second --sandbox-state-json --sandbox-state-readable-root --allow-unix-socket".split()),
    "muse": frozenset("--agents --provider --preset --model -c --config --reasoning-effort --effort --base-url --image --workspace --worktree-base "
                      "--worktree-existing --approval-mode --permission-profile --approval-judge --echo-delay-ms --sandbox-network --prompt-file --session-id "
                      "--max-model-steps --max-tool-output-bytes --output-schema --context-compaction-strategy --context-compaction-soft-threshold "
                      "--context-compaction-hard-threshold --contributor-mode --scope --source --name --fixture --url --bearer-token-env-var -H -e --env-var "
                      "--from --out --session --target --in-reply-to --display-context --oauth-client-id --callback-port --plane --file".split()),
    "gh": frozenset("-h --host -R --repo --hostname --pin".split()),
}
RUNS, SIGNS, TRUSTS = ("a change there changes what runs in that harness, synthesis's guard among it", "a change there changes whom that harness "
                       "acts as", "a change there changes who may run that harness's sessions")
UNGUARDED, UNCONFINED = "a session started so runs tools no guard reads", "a session started so runs commands no sandbox confines"
HARNESS_CHANGES = {  # (harness, subcommand): what it does, where (`_harness_places`), what a change there does; None: refused, as a write of its records
    **{("claude", f"plugin {verb}"): said for verbs, said in (  # `plugins` is read as `plugin`
        (("install", "i"), ("installs a Claude Code plugin and turns it on", "plugins", RUNS)),
        (("uninstall", "remove"), ("removes a Claude Code plugin", "plugins", RUNS)),
        (("enable",), ("turns on a Claude Code plugin", "settings", RUNS)), (("disable",), ("turns off a Claude Code plugin", "settings", RUNS)),
        (("update",), ("replaces a Claude Code plugin's code with its marketplace's newest", "cache", RUNS)),
        (("configure",), ("sets a Claude Code plugin's options", "settings", RUNS)),
        (("init", "new"), ("makes a plugin that Claude Code loads in every new session", "skills", RUNS)),
        (("prune", "autoremove"), ("removes the Claude Code plugins installed as others' dependencies", "plugins", RUNS)),
        (("restore-set-aside",), ("gives a Claude Code plugin back the options and secrets set aside", "settings", RUNS)),
        (("marketplace add",), ("adds a Claude Code plugin marketplace", "cache", RUNS)),
        (("marketplace remove", "marketplace rm"), ("removes a Claude Code plugin marketplace", "cache", RUNS)),
        (("marketplace update",), ("updates Claude Code's plugin marketplaces from their sources", "cache", RUNS))) for verb in verbs},
    ("claude", "mcp add"): ("adds an MCP server, which Claude Code starts outside its sandbox", "state", RUNS),
    ("claude", "mcp add-json"): ("adds an MCP server, which Claude Code starts outside its sandbox", "state", RUNS),
    ("claude", "mcp add-from-claude-desktop"): ("adds the desktop app's MCP servers, which Claude Code starts outside its sandbox", "state", RUNS),
    ("claude", "mcp remove"): ("removes an MCP server", "state", RUNS),
    ("claude", "mcp reset-project-choices"): ("resets which project MCP servers Claude Code approved", "state", RUNS),
    ("claude", "mcp login"): ("signs Claude Code in to an MCP server", "state", SIGNS), ("claude", "mcp logout"): ("signs Claude Code out of an MCP server", "state", SIGNS),
    ("claude", "mcp serve"): ("serves Claude Code's tools to another program as an MCP server, where no guard reads the calls", "", UNGUARDED),
    ("claude", "auth login"): ("signs Claude Code in to an account", "", SIGNS), ("claude", "auth logout"): ("signs Claude Code out", "", SIGNS),
    ("claude", "setup-token"): ("makes a long-lived sign-in token for Claude Code", "", SIGNS),
    ("claude", "auto-mode reset"): ("removes the auto mode rules from Claude Code's settings", "settings", RUNS),
    ("claude", "import"): ("imports another agent's MCP servers, settings and instructions into Claude Code", "settings", RUNS),
    ("claude", "purge"): None,
    ("codex", "plugin add"): ("installs a Codex plugin", "config", RUNS), ("codex", "plugin remove"): ("removes a Codex plugin", "config", RUNS),
    ("codex", "plugin marketplace add"): ("adds a Codex plugin marketplace", "config", RUNS),
    ("codex", "plugin marketplace upgrade"): ("refreshes Codex's plugin marketplaces", "config", RUNS),
    ("codex", "plugin marketplace remove"): ("removes a Codex plugin marketplace", "config", RUNS),
    ("codex", "mcp add"): ("adds an MCP server, which Codex starts outside its sandbox", "config", RUNS),
    ("codex", "mcp remove"): ("removes an MCP server", "config", RUNS),
    ("codex", "mcp login"): ("signs Codex in to an MCP server", "config", SIGNS), ("codex", "mcp logout"): ("signs Codex out of an MCP server", "config", SIGNS),
    ("codex", "features enable"): ("turns a Codex feature on", "config", RUNS), ("codex", "features disable"): ("turns a Codex feature off", "config", RUNS),
    ("codex", "login"): ("signs Codex in", "auth", SIGNS), ("codex", "logout"): ("signs Codex out", "auth", SIGNS),
    ("codex", "app-server daemon bootstrap"): ("installs a durable Codex app server that starts with no one asking", "", RUNS),
    ("codex", "app-server daemon update"): ("replaces the Codex app server's package", "", RUNS),
    ("codex", "app-server daemon enable-remote-control"): ("turns on remote control of Codex's app server for its later starts", "", TRUSTS),
    ("codex", "app-server daemon disable-remote-control"): ("turns off remote control of Codex's app server for its later starts", "", TRUSTS),
    ("codex", "remote-control pair"): ("pairs a device with Codex's remote control, which then runs its sessions from there", "", TRUSTS),
    ("codex", "exec-server"): ("starts Codex's exec server, which runs the commands a remote client sends where no guard reads them", "", UNGUARDED),
    ("codex", "exec-server forward"): ("registers an exec server whose commands Codex sessions then run, where no guard reads them", "", UNGUARDED),
    ("codex", "delete"): None, ("codex", "migrate-rollouts"): None,
    **{("muse", f"plugins {verb}"): (said, place, RUNS) for verb, said, place in (
        ("approve", "trusts and turns on a Muse plugin's hooks and other capabilities as installed now", "settings"),
        ("reject", "trusts and turns off a Muse plugin's hooks and other capabilities", "settings"),
        ("enable", "turns on a Muse plugin", "plugins"), ("disable", "turns off a Muse plugin", "plugins"),
        ("install", "installs a Muse plugin", "plugins"), ("update", "refreshes a Muse plugin from its source", "plugins"),
        ("remove", "removes a Muse plugin", "plugins"), ("hook test", "runs a Muse plugin's hook outside any session, on input of its own", "plugins"),
        ("marketplace add", "adds a Muse plugin marketplace", "plugins"), ("marketplace update", "refreshes a Muse plugin marketplace", "plugins"),
        ("marketplace remove", "removes a Muse plugin marketplace", "plugins"))},
    **{("muse", f"skills {verb}"): (said, "settings", RUNS) for verb, said in (
        ("enable", "turns on a Muse skill"), ("disable", "turns off a Muse skill"), ("user-only", "keeps a Muse skill to the user's own sessions"),
        ("install", "installs a Muse skill"), ("import", "imports Claude Code's or Codex's skills into Muse"), ("update", "refreshes a Muse skill"),
        ("uninstall", "removes a Muse skill"))},
    ("muse", "mcp add"): ("adds an MCP server, which Muse starts", "settings", RUNS), ("muse", "mcp add-json"): ("adds an MCP server, which Muse starts", "settings", RUNS),
    ("muse", "mcp remove"): ("removes an MCP server", "settings", RUNS),
    ("muse", "mcp login"): ("signs Muse in to an MCP server", "auth", SIGNS), ("muse", "mcp logout"): ("signs Muse out of an MCP server", "auth", SIGNS),
    ("muse", "auth set"): ("stores the provider key Muse signs in with", "auth", SIGNS), ("muse", "login"): ("signs Muse in", "auth", SIGNS),
    ("muse", "logout"): ("signs Muse out", "auth", SIGNS),
    ("muse", "init"): ("writes Muse's agent config into this workspace, which its sessions there load", "workspace", RUNS),
    ("muse", "mxp serve"): ("serves a Muse executor that runs what a client sends, where no guard reads it", "", UNGUARDED),
    ("muse", "sandbox windows setup"): ("sets up Muse's sandbox on Windows", "", RUNS),
}
HARNESS_AS_IS = {("claude", "plugin configure"): "--values-stdin", ("codex", "migrate-rollouts"): "--apply"}  # each changes something only so
HARNESS_SESSIONS = {"claude": ("agents",), "codex": ("exec", "e", "review", "resume", "fork", "app-server", "remote-control", "cloud"),
                    "muse": ("exec", "resume", "serve", "acp", "attach")}  # what starts a session, beside a prompt run
HARNESS_QUIET = frozenset(f"codex {v}" for v in ("app-server generate-ts", "app-server generate-json-schema", "app-server proxy",
                                                 "app-server daemon stop", "app-server daemon version", "remote-control stop"))  # but these
HARNESS_HOMES = {"claude": (("CLAUDE_CONFIG_DIR", "", ".claude"),), "codex": (("CODEX_HOME", "", ".codex"),),  # (variable, below it, below HOME)
                 "muse": (("XDG_CONFIG_HOME", "muse", ".config/muse"), ("XDG_DATA_HOME", "muse", ".local/share/muse"))}  # settings, plugin records
CODEX_INERT = frozenset("model model_reasoning_effort model_reasoning_summary model_verbosity model_context_window tools.web_search web_search "
                        "hide_agent_reasoning show_raw_agent_reasoning approval_policy".split())  # a `-c` that runs nothing and turns nothing off
MUSE_INERT = frozenset(("model", "reasoning_effort", "provider"))
CLAUDE_VARIABLES = {  # Claude Code 2.1.334's own variables that do what a held flag does (H14 F1): when each acts, what it does, idle
    "CLAUDE_CODE_SIMPLE": ("on", "as --bare does, which skips every hook and plugin", True),
    "CLAUDE_CODE_SAFE_MODE": ("on", "as --safe-mode does, which turns off every plugin and hook", True),
    "CLAUDE_CODE_RESTRICTED": ("on", "as --restricted does, which leaves out the user settings that turn synthesis's plugin on", True),
    "CLAUDE_CODE_RESTRICT_PERSONAL_CONFIG": ("on", "which leaves out each personal plugin its organization has not verified", True),
    "CLAUDE_CODE_PERSONAL_HOOKS_OFF": ("not off", "which turns the personal hooks off", True),
    "CLAUDE_CODE_REMOTE_HERMETIC_MODE": ("on", "which keeps the user's own hooks and plugins out", True),
    "CLAUDE_CODE_HOST_OWNED_CONFIG_DIR": ("set", "which moves the folder its settings are read from", True),
    "CLAUDE_CODE_PLUGIN_DIRS": ("set", "as --plugin-dir does, whose hooks and servers run where no guard reads them", False),
    "CLAUDE_CODE_PLUGIN_SEED_DIR": ("set", "which loads the plugins that folder holds", False),
    "CLAUDE_CODE_PLUGIN_CACHE_DIR": ("set", "which loads its plugins from that folder in place of its own", False),
    "CLAUDE_CODE_MANAGED_SETTINGS_PATH": ("set", "which reads its managed settings, the sandbox's seal among them, from that folder", False),
}
GH_PROGRAMS = ("GH_BROWSER", "BROWSER", "GH_PAGER", "PAGER", "GH_EDITOR", "VISUAL", "EDITOR")  # what gh starts, by its environment
HARNESS_NAMED = _Pattern(r"(?:[\"'/]|(?:&&|\|\||[;|])\s*)(?:claude|codex|muse|gh)(?=[\"'\s])")  # a Python file that starts one as a word
# of a string, an argv or a shell line has the commands it starts read (F2): a name in its prose or comments is no command
CALL_WORD = _Pattern(r"\$(?:[@*1-9]|\{[@*1-9]\})")  # a function's own words, which each call of it hands it (H14 R2-1)
HOME_SET = _Pattern(r"(?:^|[;&|(\n])\s*(?:(?:export|readonly|declare|typeset|local)(?:\s+-\w+)*\s+)?(?:\w+=(?:\"[^\"]*\"|'[^']*'|[^\s;&|()]*)\s+)*"
                    r"HOME=(?:\"[^\"]*\"|'[^']*'|[^\s;&|()]*)(?:\s+\w+=(?:\"[^\"]*\"|'[^']*'|[^\s;&|()]*))*\s*(?:$|[;&|)\n])")  # HOME set for the
# shell itself, by an assignment that stands as its own command: `~` is that value after it; given to one command, it is not (R2-4)
PLAIN_PROGRAMS = frozenset(("", "cat", "less", "more", "most", "head", "true", ":"))


def _harness(words: list, where: str) -> tuple:
    """(claude, codex, muse, gh or say, and the words after its program) for a command that runs one: by its name or its
    npm package's (npx and its like are taken off before), behind `pnpm dlx`, `npm exec` or `yarn dlx`, Muse's binary
    beside its launcher, `$(which <it>)`, or a path that leads to a harness program; ("", []) for any other (a word a
    substitution builds is no harness, however its value reads: `$(echo $E)` held a path with `claude` in it)."""
    head = re.sub(r"(?<=.)@[^/]*$", "", os.path.basename(words[0]))
    if head in ("pnpm", "npm", "yarn", "bun") and words[1:2] in (["dlx"], ["exec"], ["x"]) and words[2:]:
        return _harness([w for w in words[2:] if w != "--"], where)
    name = {"claude-code": "claude"}.get(head, head if head in ("claude", "codex", "muse", "gh", "say") else "muse" if head.startswith("muse-bin") else "")
    asked = re.fullmatch(r"\$\(\s*(?:which|command\s+-v)\s+(\S+?)\s*\)|`\s*(?:which|command\s+-v)\s+(\S+?)\s*`", words[0]) if not name else None
    if asked:  # `$(which claude)`: the one program word this guard cannot read that names a harness
        return _harness([asked[1] or asked[2]] + list(words[1:]), where)
    script = head in ("node", "bun", "deno") and words[1:2] and "/" in words[1]  # node running a harness package's own script
    if not name and ("/" in words[0] or script):
        name = _harness_copy(_real(os.path.join(where, os.path.expanduser(words[1 if script else 0]))))
        words = words[1:] if script and name else words
    return (name, list(words[1:])) if name else ("", [])


def _harness_copy(real: str) -> str:
    """The harness a program file run by its path is (H14 F7): a harness program, a file in a folder its installer keeps it in
    (Claude Code's earlier versions under ~/.local/share/claude/versions, a Homebrew keg, an npm package), or a copy of one by
    its size and the digests of its first and last 64 KiB; '' for any other file."""
    import hashlib

    def size(path: str) -> int:  # -1 for what is no regular file of 512 bytes or more
        try:
            return os.path.getsize(path) if os.path.isfile(path) and os.path.getsize(path) >= 512 else -1
        except OSError:
            return -1

    def ends(path: str) -> tuple:  # the digests of its first and last 64 KiB, read once a call
        if ("ends", path) not in _CALL["looks"]:
            try:
                with open(path, "rb") as handle:
                    head = handle.read(1 << 16)
                    handle.seek(max(0, os.path.getsize(path) - (1 << 16)))
                    _CALL["looks"][("ends", path)] = (hashlib.sha256(head).hexdigest(), hashlib.sha256(handle.read(1 << 16)).hexdigest())
            except OSError:
                _CALL["looks"][("ends", path)] = ("", path)
        return _CALL["looks"][("ends", path)]
    key = ("named", *_env_key())
    if key not in OWN_MEMO:  # each program's real path, the folders among them, and the files by their size
        named, sizes = {os.path.realpath(p): n for p, (kind, n) in _settings_map().items() if kind == "program" and n != "dsh"}, {}
        for path, name in named.items():
            sizes.setdefault(size(path), []).append((path, name))
        OWN_MEMO[key] = (named, [(p, n) for p, n in named.items() if os.path.isdir(p)], sizes)
    named, folders, sizes = OWN_MEMO[key]
    found = named.get(real) or next((n for folder, n in folders if paths.inside(real, folder)), "")
    mine = -1 if found else size(real)
    return found or next((n for path, n in sizes.get(mine, []) if mine >= 0 and ends(path) == ends(real)), "")


def _harness_options(rest: list, valued: frozenset):
    """(name, value) for each option among a CLI's words up to `--`, its value after `=`, joined to a short option, or the next
    word where it takes one (`valued`), else None."""
    i = 0
    while i < len(rest) and rest[i] != "--":
        word = rest[i]
        if word[:1] != "-" or word == "-":
            i += 1
            continue
        name, eq, value = word.partition("=") if word.startswith("--") else (word[:2], "=" if word[2:] else "", word[2:].lstrip("=")) if word[:2] in valued else (word, "", "")
        takes = name in valued and not eq
        yield name, value if eq else (rest[i + 1] if i + 1 < len(rest) else "") if takes else None
        i += 2 if takes else 1


def _harness_verbs(name: str, rest: list) -> tuple:
    """(the subcommand words a CLI's own grammar names at the head of its words, past its options and their values, and
    where the words after them start). Claude Code's parser takes the words after `--` as operands and runs the first as a
    subcommand, so it is read past one (H14 F5); the other CLIs stop there."""
    found, node, i, operands = [], HARNESS_TREES[name], 0, False  # operands: past this level's own `--`
    while i < len(rest) and isinstance(node, dict):
        if rest[i] == "--" and not operands:
            if name != "claude":
                break
            operands, i = True, i + 1
        elif rest[i][:1] == "-" and not operands:
            i += 2 if rest[i] in HARNESS_VALUED[name] else 1
        elif rest[i] in node:
            found, node, i, operands = found + [rest[i]], node[rest[i]], i + 1, False
        else:
            break
    return found, i


def _harness_places(name: str, scope: str, where: str) -> dict:
    """Where each kind of change a harness command makes lands: its settings for the scope it is given, its state file
    (Claude Code's MCP servers), its plugin folders, its credentials."""
    env, user = os.environ, os.path.expanduser("~")
    if name == "claude":
        own = env.get("CLAUDE_CONFIG_DIR") or os.path.join(user, ".claude")
        settings = os.path.join(where, ".claude", "settings.json" if scope == "project" else "settings.local.json") if scope in ("project", "local") else os.path.join(own, "settings.json")
        state = os.path.join(where, ".mcp.json") if scope == "project" else os.path.join(env.get("CLAUDE_CONFIG_DIR") or user, ".claude.json")
        return {"settings": f"its settings, {settings}", "state": f"the file that holds its MCP servers, {state}",
                "plugins": f"its plugin folder, {own}/plugins, and its settings, {settings}", "cache": f"its plugin folder, {own}/plugins",
                "skills": f"its skills folder, {own}/skills"}
    if name == "codex":
        return {"config": f"its config, {paths.codex_home() / 'config.toml'}", "auth": f"its credentials, {paths.codex_home() / 'auth.json'}"}
    config, data = (os.path.join(env.get(k) or os.path.join(user, d), "muse") for k, d in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share")))
    return {"settings": f"its settings, {config}/settings.json", "plugins": f"its plugin records, {data}/plugins, and its settings, {config}/settings.json",
            "auth": f"its credentials, {config}/auth.json", "workspace": f"this workspace, {where}"}


def _harness_env(words, line: str) -> tuple:
    """(the variables a command's own words give it in front of its program, those the rest of the line assigns or exports,
    whether `env -i` empties what it inherits, and the names `env -u` takes out): what a harness command is started with."""
    given = getattr(words, "given", None) or []
    told = given[given.index("env"):] if "env" in given else []
    emptied = any(re.fullmatch(r"-\w*i\w*|--ignore-environment|-", w) for w in told)
    unset = {after if w in ("-u", "--unset") else w.split("=", 1)[-1] if w.startswith("--unset=") else w[2:]
             for w, after in zip(told, told[1:] + [""]) if w in ("-u", "--unset") or w.startswith(("--unset=", "-u"))}
    own = dict(re.match(r"([A-Za-z_]\w*)=(.*)", w).groups() for w in given if re.match(r"[A-Za-z_]\w*=", w))
    return own, {} if emptied else {m[1]: m[3].strip("'\"") for m in ASSIGNED.finditer(line) if m[1] not in unset}, emptied, unset


def _moved_home(home: tuple, words, where: str, line: str) -> tuple:
    """(how a command moves one folder a harness takes its settings from, as written, or ''; that folder, where the command's
    own words spell it): its own variable, else HOME where the environment does not set that one, given in front of the
    command (`$PWD` as the folder it runs in), `env -u` taking a variable out and `env -i` all of them; an assignment elsewhere
    on the line, or an emptied environment that names no HOME, moves it to where this guard cannot tell (None)."""
    var, tail, below = home
    own, others, emptied, unset = _harness_env(words, line)
    keys = [var] + ["HOME"] * (emptied or var in unset or var not in os.environ)
    if emptied and not set(keys) & set(own):
        return "env with its environment emptied", None
    for key in (k for k in keys if k in own):
        value = _led(os.path.expanduser(re.sub(r"\$(?:PWD\b|\{PWD\})", lambda _: where, own[key])), where)
        return f"{key}={own[key]}", None if re.search(r"[$`]", value) else os.path.join(_real(os.path.join(where, value)), tail if key == var else below)
    key = next((k for k in keys if k in others), "")
    return (f"{key}={others[key]}", None) if key else ("", None)


def _real_homes(home: tuple) -> set:
    """The folders a harness's sessions of the principal's take one kind of their settings from: each Claude home the guard
    keeps, the Codex home, Muse's settings and data folders, as this guard's own environment names them, each as the file
    system compares it, so the home spelled in capitals is the home (H14 R2-5)."""
    var, tail, below = home
    if var == "CLAUDE_CONFIG_DIR":
        return {paths.spelled(_real(h)) for h in _homes()}
    return {paths.spelled(_real(os.path.join(os.environ[var], tail) if os.environ.get(var) else os.path.join(os.path.expanduser("~"), below)))}


def _settings_elsewhere(name: str, place: str, words, where: str, line: str) -> bool:
    """Whether a settings change lands only where no session of the principal's takes its settings from (H14 F14): each folder
    of the harness it touches moved to one spelled out that is none of his, as a test home is. Muse keeps its plugin records in
    its data folder beside its settings; a change to a workspace's own files lands there."""
    homes = () if place == "workspace" else HARNESS_HOMES[name][:1] if place in ("settings", "auth") else HARNESS_HOMES[name]
    found = [(home, _moved_home(home, words, where, line)) for home in homes]
    return bool(found) and all(moved and folder is not None and paths.spelled(_real(folder)) not in _real_homes(home) for home, (moved, folder) in found)


def _toml_scalar(text: str) -> str:
    """A `-c` value as Codex reads it, as TOML (H14 F3): a quoted string's own text, else the bare word before any comment,
    lowercased, so `false # off` is `false`."""
    text = text.strip()
    end = text.find(text[:1], 1) if text[:1] in ("'", '"') else -1
    return (text[1:end] if end > 0 else text.split("#", 1)[0]).strip().lower()


def _function_calls(words, line: str) -> list:
    """A command as each call of a function the line defines runs it: its "$@", "$*" and $1 to $9 put as that call's words
    (H14 R2-1: `c() { HOME=<test home> claude "$@"; }; c plugin list`). None where the line defines no function, calls one
    only with its own function's words, or cannot be read."""
    try:
        items = [(i[0], i[6]) for i in _simple(_lex(line)) if not isinstance(i, str) and i[0]]
    except (Unreadable, StopIteration, IndexError, RecursionError):
        return []
    defined = {m[1] or m[2] for m in re.finditer(r"(?:^|[\s;&|(])(?:function\s+([\w.:-]+)|([\w.:-]+)\s*\(\s*\))", line)}
    calls = [w[1:] for w, after in items if w[0] in defined and after != "(" and not any(CALL_WORD.fullmatch(x) for x in w[1:])]
    put = [[x for w in words for x in ((c if w.strip("${}\"") in "@*" else c[int(w.strip("${}\"")) - 1:][:1]) if CALL_WORD.fullmatch(w) else [w])]
           for c in calls]
    return [Run(p, getattr(words, "wrapped", False), getattr(words, "clean", False), getattr(words, "given", None)) for p in put]


def _reads_only(texts: list, root: str) -> bool:
    """Whether a protected file is named in a Python program's own texts only to be read: each string that holds its name
    builds a path that is read where it stands (`read_text`, `open` to read, `exists`, `stat` and their like), or that is
    given to a name used only so; a docstring says nothing. Any other use, a text that is not Python, or a folder leaves
    it named, for the program to be proven only to read (H14 R2-2: the eval tool's skill_usage reads ~/.claude.json)."""
    import ast
    base, reads = os.path.basename(root.rstrip(os.sep)), {"read_text", "read_bytes", "exists", "is_file", "is_dir", "stat", "lstat",
                                                          "isfile", "isdir", "getsize", "getmtime", "open"}

    def reading(node, up: dict) -> bool:  # a path read where it stands: called to read, or handed to what only reads
        call, name = up.get(id(node)), ""
        if isinstance(call, ast.Attribute) and call.value is node:
            call, name = up.get(id(call)), call.attr
        elif isinstance(call, ast.Call) and call.args[:1] == [node]:
            name = getattr(call.func, "attr", getattr(call.func, "id", ""))
        modes = (call.args[1:2] if call.args[:1] == [node] else call.args[:1]) + [k.value for k in call.keywords if k.arg == "mode"] if isinstance(call, ast.Call) else []
        return isinstance(call, ast.Call) and name in reads and (name != "open" or all(isinstance(m, ast.Constant) and isinstance(
            m.value, str) and not set(m.value) & set("wax+") for m in modes))

    def judged() -> bool:
        for text in (t for t in texts if base and base in t):
            try:
                tree = ast.parse(text)
            except (SyntaxError, ValueError, RecursionError):
                return False
            up = {id(c): n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
            for node in (n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and base in n.value):
                while isinstance(up.get(id(node)), (ast.BinOp, ast.JoinedStr, ast.FormattedValue)) or (isinstance(up.get(id(node)), ast.Call) and getattr(
                        up[id(node)].func, "attr", getattr(up[id(node)].func, "id", "")) in ("Path", "PurePath", "join", "expanduser")):
                    node = up[id(node)]  # the path the string builds
                holder = up.get(id(node))
                holder = up.get(id(holder)) if isinstance(holder, (ast.BoolOp, ast.IfExp)) else holder  # `path or <the file>`
                name = holder.targets[0].id if isinstance(holder, ast.Assign) and len(holder.targets) == 1 and isinstance(holder.targets[0], ast.Name) else ""
                scope = holder
                while scope is not None and not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
                    scope = up.get(id(scope))
                mine = {id(n) for n in ast.walk(holder)} if name else set()
                if not (isinstance(holder, ast.Expr) or reading(node, up) or (name and scope is not None and all(reading(n, up) for n in ast.walk(scope) if (
                        isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load) and id(n) not in mine)))):
                    return False
        return True
    looks, key = _CALL.setdefault("looks", {}), ("reads", root, hash(tuple(texts)))  # read once a call, however many runs the line holds
    looks[key] = looks[key] if key in looks else judged()
    return looks[key]


def _starts_harness(texts: list) -> bool:
    """Whether a Python program's own text starts a harness by its name, so that the commands it starts are read (H14 F2): a
    list, a tuple or a call whose first item is `claude`, `codex`, `muse` or `gh`, a string that starts with one and a space
    (but a keyword's value or a docstring), or a name given one. A parameter's default is not (R2-2: the eval tool's
    `claude="claude"`, whose command is built where the reader cannot spell it); a text that is not Python is read."""
    import ast

    def judged() -> bool:
        for text in (t for t in texts if t and HARNESS_NAMED.search(t)):
            if re.search(r"[\[(]\s*[\"'](?:claude|codex|muse|gh)[\"'\s]", text):  # a list, a tuple or a call that starts with one: read at once
                return True
            try:
                tree = ast.parse(text)
            except (SyntaxError, ValueError, RecursionError):
                return True
            up = {id(c): n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
            for n in ast.walk(tree):
                first = n.elts[:1] if isinstance(n, (ast.List, ast.Tuple)) else n.args[:1] if isinstance(n, ast.Call) else [n.value] if isinstance(
                    n, (ast.Assign, ast.AnnAssign)) else []
                if any(isinstance(f, ast.Constant) and isinstance(f.value, str) and re.fullmatch(r"(?:claude|codex|muse|gh)(?:\s[\s\S]*)?", f.value)
                       for f in first) or (isinstance(n, ast.Constant) and isinstance(n.value, str) and re.match(r"(?:claude|codex|muse|gh)\s", n.value)
                                           and not isinstance(up.get(id(n)), (ast.keyword, ast.Expr))):
                    return True
        return False
    looks, key = _CALL.setdefault("looks", {}), ("starts", hash(tuple(texts)))  # read once a call, however many runs the line holds
    looks[key] = looks[key] if key in looks else judged()
    return looks[key]


def _settings_given(value: str, where: str, written: set):
    """The object Claude Code's --settings is handed, as JSON or in the file it names; None where this guard cannot read it (a
    path it does not spell, a file the line writes, no JSON object)."""
    text = (value or "").strip()
    if text[:1] != "{":
        path = _real(os.path.join(where, os.path.expanduser(text))) if text and not re.search(r"[$`]", text) else ""
        found = _regular(path, 1 << 20) if path and path not in written else None
        text = found[0].decode("utf-8", "replace") if found else ""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _harness_session(name: str, rest: list, words, where: str, line: str, written: set) -> list:
    """(what it does, what that does, whether it matters only while the session has a tool to act with) for each way a session
    a harness command starts runs without the guard or with code no guard reads (H14)."""
    found, label = [], {"claude": "Claude Code", "codex": "Codex", "muse": "Muse"}[name]
    moves = [(moved, folder, home) for home in HARNESS_HOMES[name] for moved, folder in [_moved_home(home, words, where, line)]]
    moved = next((m for m, folder, home in moves if m and (folder is None or paths.spelled(_real(folder)) not in _real_homes(home))), "")
    if moved:
        found.append((f"starts a {label} session that takes its settings from elsewhere (`{moved}`), where synthesis's guard is not set up", UNGUARDED, True))
    tools, strict, read_only, own_config = None, False, False, True

    def held(what, does=UNGUARDED, idle=False):
        found.append((f"starts a {label} session {what}", does, idle))
    own, others, _, _ = _harness_env(words, line) if name == "claude" else ({}, {}, False, set())
    for variable, (when, what, idle) in CLAUDE_VARIABLES.items():  # Claude Code's own, read as the flags they stand for (H14 F1)
        value = own.get(variable, others.get(variable))
        lowered = (value or "").strip().lower()
        if value is not None and (lowered in ("1", "true", "yes", "on") if when == "on" else lowered not in ("", "none", "0", "false", "no", "off")
                                  if when == "not off" else bool(lowered)):
            held(f"with {variable}={value[:80]}, {what}", idle=idle)
    for option, value in _harness_options(rest, HARNESS_VALUED[name]):
        shown = f"{option} {value}" if value else option
        if name == "claude":
            if option in ("--bare", "--safe-mode", "--restricted"):
                held(f"with `{option}`, which leaves out every hook and plugin or the user settings that turn synthesis's plugin on", idle=True)
            elif option == "--setting-sources" and "user" not in re.split(r"[\s,]+", value or ""):
                held(f"without the user settings (`{shown}`), where synthesis's plugin is turned on", idle=True)
            elif option in ("--plugin-dir", "--plugin-url", "--mcp-config", "--agents"):
                held(f"with a plugin, MCP servers or agents of its own (`{shown}`), whose hooks and servers run where no guard reads them")
            elif option == "--settings":
                data = _settings_given(value, where, written)
                if data is None:
                    held(f"with --settings this guard cannot read (`{shown[:120]}`), which may turn its hooks off or run programs of their own")
                    continue
                off = sorted(k for k in ("disableAllHooks", "allowManagedHooksOnly") if data.get(k))
                other = sorted(set(data) - {"sandbox", "permissions", "disableAllHooks", "allowManagedHooksOnly"})
                if off:
                    held(f"whose --settings turn its hooks off ({', '.join(f'`{k}`' for k in off)}), so no guard runs in it", idle=True)
                if not isinstance(data.get("sandbox", {}), dict) or data.get("sandbox", {}).get("enabled") is False:
                    held("whose --settings turn its sandbox off (`sandbox`)", UNCONFINED, True)
                if other:
                    held(f"whose --settings set {', '.join(f'`{k}`' for k in other)}, which may run programs of their own or turn synthesis's plugin off")
            tools = value if option == "--tools" else tools
            strict = strict or option == "--strict-mcp-config"
        elif name == "codex":
            key, _, setting = (value or "").partition("=") if option in ("-c", "--config") else (f"features.{value}", "", "false" if option == "--disable" else "true") if option in ("--enable", "--disable") else ("", "", "")
            key, setting = key.strip(), _toml_scalar(setting)  # the value as Codex reads it, as TOML (H14 F3)
            if option in ("-s", "--sandbox") or key == "sandbox_mode":
                read_only = read_only or (value if not key else setting) == "read-only"
                if (value if not key else setting) not in ("read-only", "workspace-write"):
                    held(f"with no sandbox (`{shown}`)", UNCONFINED)
            elif key.startswith("features."):
                if key[9:] in ("hooks", "codex_hooks") and setting != "true":  # only `true` keeps them on
                    held(f"with its hooks off (`{shown}`), so no guard runs in it", idle=True)
                elif key[9:] not in ("hooks", "codex_hooks") and setting != "false":
                    held(f"with a feature turned on (`{shown}`), whose tools no guard may read")
            elif key == "default_permissions" or key.startswith(("permissions.", "sandbox_workspace_write", "sandbox_permissions")):
                held(f"with its permission profile changed (`{shown}`), which decides what its sandbox lets it write", UNCONFINED)
            elif key and key not in CODEX_INERT:
                held(f"with `{shown}`, which may run programs of its own or turn its hooks off")
            elif option in ("--dangerously-bypass-approvals-and-sandbox", "--yolo"):  # Codex 0.171's alias for it (H14 F6)
                held(f"with no sandbox and no approvals (`{option}`)", UNCONFINED)
            elif option == "--dangerously-bypass-hook-trust":
                held(f"that runs hooks without the hook trust it keeps (`{option}`)")
            elif option in ("-p", "--profile", "--trust"):
                held(f"with a config profile or project trust of its own (`{shown}`), which may turn its hooks or sandbox off or run MCP servers outside it")
            elif option == "--ignore-user-config":
                own_config = False
                held("without its user config (`--ignore-user-config`), which turns its hooks on", idle=True)
            elif option == "--add-dir" and value and any(paths.inside(at, _real(os.path.join(where, os.path.expanduser(value)))) or paths.inside(
                    _real(os.path.join(where, os.path.expanduser(value))), at) for at in map(_real, _protected_roots(None) + _settings())):
                held(f"that its sandbox lets write {value} (`--add-dir`), where the guard's records or settings lie", UNCONFINED)
        elif option in ("--yolo", "--disable-sandbox", "--permission-profile"):
            held(f"with its sandbox off or its permission profile changed (`{shown}`)", UNCONFINED)
        elif option == "--preset":  # a built-in agent of Muse's own, not yet shown to run under the plugin's hooks
            held(f"as a built-in preset (`{shown}`), whose tools this guard has not seen run under the plugin's hooks")
        elif option == "--agents" or (option in ("-c", "--config") and (value or "").split("=", 1)[0].strip() not in MUSE_INERT):
            held(f"with `{shown[:120]}`, which may run programs of its own or turn the plugin's hooks off")
    idle = tools == "" and strict if name == "claude" else read_only and not own_config if name == "codex" else False  # no tool to act with
    return [f for f in found if not (idle and f[2] and all(g[2] for g in found))]


def _gh_change(rest: list, words, line: str) -> str:
    """What a gh command sets up for later runs to execute where no guard reads it (a shell alias, an extension, the editor,
    pager or browser its config names) or starts by its environment, in words for the principal; '' for any other."""
    verbs, at = _harness_verbs("gh", rest)
    if "--help" in rest[:rest.index("--") if "--" in rest else len(rest)]:
        return ""
    args = [w for i, w in enumerate(rest[at:], at) if (w[:1] != "-" or w == "-") and rest[i - 1] not in HARNESS_VALUED["gh"]]
    user, shown = os.path.expanduser("~"), shlex.join([os.path.basename(words[0])] + list(words[1:]))[:160]
    config = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(user, ".config"), "gh", "config.yml")
    if verbs == ["alias", "set"] and ({"-s", "--shell"} & set(rest) or args[1:2] == ["-"] or args[1:2] and args[1][:1] == "!"):
        return f"defines a gh alias that runs a shell command (`{shown}`), in {config}, which a later `gh {args[0] if args else ''}` runs where no guard reads it"
    if verbs == ["alias", "import"]:
        return f"imports gh aliases (`{shown}`) into {config}, any of which may run a shell command a later gh command runs where no guard reads it"
    if verbs[:1] in (["extension"], ["ext"]) and verbs[1:] in (["install"], ["upgrade"]):
        return (f"installs a gh extension (`{shown}`) under {os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.join(user, '.local', 'share'), 'gh', 'extensions')}, "
                "a program that a later `gh <its name>` runs where no guard reads it")
    if verbs == ["config", "set"] and args[:1] in (["editor"], ["pager"], ["browser"]):
        return f"sets the program gh starts as its {args[0]} (`{shown}`), in {config}, which later gh commands run where no guard reads it"
    given = [w for w in getattr(words, "given", None) or [] if re.match(r"[A-Za-z_]\w*=", w)] + [f"{m[1]}={m[3]}" for m in ASSIGNED.finditer(line)]
    set_ = next((w for w in given if w.split("=", 1)[0] in GH_PROGRAMS and os.path.basename(w.split("=", 1)[1].strip("'\"").strip()) not in PLAIN_PROGRAMS), "")
    return f"runs gh with {set_.split('=', 1)[0]} set to a program of its own (`{set_[:120]}`), which gh starts where no guard reads it" if set_ else ""


def _harness_change(words: list, where: str, line: str, written: set) -> tuple:
    """(what a command that runs claude, codex, muse or gh changes of a harness's settings, or of how a session it starts is
    guarded, in words for the principal; what a change there does; whether it is refused, as a write of a harness's
    session records is), or ("", "", False) for help, a version, a read or a prompt run that keeps the guard (H14)."""
    name, rest = _harness(words, where) if words else ("", [])
    if name in ("", "say"):
        return "", "", False
    handed = _function_calls(words, line) if any(CALL_WORD.fullmatch(w) for w in words) else []  # a function's own words (H14 R2-1)
    if handed:
        return next((said for said in (_harness_change(w, where, line, written) for w in handed) if said[0]), ("", "", False))
    if name == "gh":
        said = _gh_change(rest, words, line)
        return (said, "a program set so runs where no guard reads it", False) if said else ("", "", False)
    asks = rest[:rest.index("--") if "--" in rest else len(rest)]
    if {"-h", "--help", "-V", "--version"} & set(asks) or (name == "claude" and "-v" in asks):
        return "", "", False
    verbs = _harness_verbs(name, rest)[0]
    verbs = ["plugin"] + verbs[1:] if (name, verbs[:1]) == ("claude", ["plugins"]) else verbs
    key, shown = (name, " ".join(verbs)), shlex.join([os.path.basename(words[0])] + list(words[1:]))[:160]  # its target kept in view
    if key in HARNESS_CHANGES and not (key in HARNESS_AS_IS and HARNESS_AS_IS[key] not in rest) and "--dry-run" not in asks:
        change = HARNESS_CHANGES[key]
        if change is None:
            return f"deletes or rewrites {name}'s session records (`{shown}`), which every approval there is checked against", "", True
        scope = next((v for o, v in _harness_options(rest, HARNESS_VALUED[name]) if o in ("-s", "--scope")), "") if name == "claude" else ""
        mine = "workspace" if scope in ("project", "local") and not (scope == "local" and change[1] == "state") else change[1]
        if _settings_elsewhere(name, mine, words, where, line):
            return "", "", False  # the settings of folders no session of the principal's takes them from
        place = _harness_places(name, scope or "", where).get(change[1], "")
        return f"{change[0]} (`{shown}`)" + (f", in {place}" if place else ""), change[2], False
    if (name, verbs[:2]) == ("claude", ["plugin", "eval"]):  # its sessions run sandboxed, past what --allow-tools grants
        given = next((o for o, _ in _harness_options(rest, HARNESS_VALUED[name]) if o in ("--allow-tools", "--allow-real-servers", "--trust-plugin")), "")
        return (f"runs a plugin's eval sessions with tools or servers no guard reads (`{shown}`)", UNGUARDED, False) if given else ("", "", False)
    if (name, verbs[:1]) == ("claude", ["ultrareview"]) and "--trust-workspace" in asks:
        return (f"trusts this folder for a review's run (`{shown}`), where its git configuration and Claude Code project settings run "
                "programs no guard reads", TRUSTS, False)
    if (verbs[:1] and verbs[0] not in HARNESS_SESSIONS[name]) or f"{name} {' '.join(verbs)}" in HARNESS_QUIET:
        return "", "", False
    found = _harness_session(name, rest, words, where, line, written)
    return "; it ".join(dict.fromkeys(f[0] for f in found)), "; ".join(dict.fromkeys(f[1] for f in found)), False


DESKTOP_SETTINGS = {  # the Claude desktop app's own tools (mcp__ccd_*) that change one of its settings, with what each changes
    "set_session_permission_mode": "a session's permission mode, which decides what runs without asking",
    "set_setting": "one of the desktop app's Code tab preferences", "set_session_model": "the model a session runs on",
    "set_session_effort": "a session's effort level", "set_session_fast_mode": "a session's fast mode, billed at fast-mode rates",
    "set_session_output_style": "the output style a session writes in, which instructs it",
    "set_remote_control": "Remote Control, which lets claude.ai and the mobile app steer a session",
    "set_session_connector_enabled": "a claude.ai connector, for this session and as the default for new ones",
}
APP_ADDED = frozenset(("session", "current_mode", "current_style", "connector_id"))  # what the app fills in, beside any key that starts with _


def check_desktop_setting(tool: str, tool_input, session: dict | None = None) -> str | None:
    """A Claude desktop app tool that changes one of its settings waits for the principal's code of that call (H14): the H7
    probe found each passing unjudged while the config could be read, and in bypass permissions mode the app asks no one.
    What the app fills in is no part of what he approves."""
    name = tool.rpartition("__")[2]
    given = {k: v for k, v in (tool_input if isinstance(tool_input, dict) else {}).items() if not str(k).startswith("_") and k not in APP_ADDED}
    subject = {"tool": tool, "input": given}
    if approvals.consume("desktop-setting", subject, session):
        return None
    shown = ", ".join(f"{k}={json.dumps(v)}" for k, v in sorted(given.items()))[:200]
    code = approvals.request("desktop-setting", subject, f"the desktop app: {name} {shown}"[:150])
    return (f"This call changes {DESKTOP_SETTINGS[name]} ({name}: {shown}). A harness's settings are the principal's, so it waits "
            f"for them: show them this exact call and ask them to type {approvals.how(code)}; then make the identical call again. "
            "Reading the settings needs no code (get_settings, session_connectors_status).")


# --- dispatch -----------------------------------------------------------------------------------

SHELL_TOOLS ={"Bash", "bash", "exec_command", "exec", "shell", "shell_command", "local_shell", "run_shell_command"}  # "bash": Muse, dsh


def shell_tool(tool: str) -> bool:
    """A tool that runs a command line: the harnesses' shells and the Claude desktop app's terminal tab, whose
    commands passed every shell guard until 2026-10-30."""
    return tool in SHELL_TOOLS or tool.endswith("__run_in_terminal")


def shell_command(tool_input: dict) -> str:
    """The command text, whichever harness spelled it: a string or an argv list, under `command` or `cmd`, else what an
    `exec` call that is no code-mode script sent under `input` or `code`."""
    value = next((tool_input[k] for k in ("command", "cmd", "input", "code") if k in tool_input), "")
    return shlex.join(value) if isinstance(value, list) else str(value)


# Codex's code-mode tool `exec` runs JavaScript in a V8 isolate with no file system, network or process of its own; each
# tool its script calls on the global `tools` object reaches this hook as a call of its own (2026-11-15: in 60 days of
# records, 792 script results held a hook's refusal, each of a nested call). The script's signs: the grammar's first-line
# pragma, a call on the global `tools`, or one of its global helpers, each working inside Codex by the tool's own
# description: on the script's result (text, image, audio, generatedImage, notify, yield_control; a remote media URL is
# refused), its session's store (store, load) or its run (exit). None reaches a person, a service, a file or a process.
CODE_MODE_SIGN = _Pattern(r"\A\s*//\s*@exec:|(?<![.\w$])tools\s*(?:\.\s*[A-Za-z_$][\w$]*|\[[^\]\n]+\])\s*\(|(?<![.\w$])ALL_TOOLS\b"
                            r"|(?<![.\w$])(?:text|image|audio|generatedImage|store|load|notify|exit|yield_control)\s*\(")


def code_mode_script(tool: str, tool_input, session: dict | None = None) -> bool:
    """Whether a call is a Codex code-mode script, passed on purpose and never read as a shell line. A bare string, or the
    text under `input` or `code`, is one when it reads as such a script: no shell tool sends those shapes. Under
    `command`, where a shell's command line arrives, it is one only when Codex's record of this very call shows its
    `exec` tool with this text: a command line can be written to look like a script, so how it looks never decides."""
    if tool != "exec" or not isinstance(tool_input, (str, dict)) or isinstance(tool_input, dict) and "cmd" in tool_input:
        return False
    if isinstance(tool_input, str) or "command" not in tool_input:
        text = tool_input if isinstance(tool_input, str) else next(
            (tool_input[k] for k in ("input", "code") if isinstance(tool_input.get(k), str)), "")
        return bool(CODE_MODE_SIGN.search(text))
    text = tool_input["command"]
    return isinstance(text, str) and bool(CODE_MODE_SIGN.search(text)) and _recorded_script(text, session or {})


def _recorded_script(text: str, session: dict) -> bool:
    """Whether the session's Codex record, in Codex's own sessions folder where only Codex writes, holds the hook's
    `tool_use_id` as a call of its `exec` tool with this text (its last 8 MB are read)."""
    ident, transcript = str(session.get("tool_use_id") or ""), str(session.get("transcript_path") or "")
    if not ident or not transcript or not paths.inside(os.path.realpath(transcript), _real(paths.transcript_roots()["codex"])):
        return False
    for line in reversed(_tail(transcript)):
        if ident in line and "custom_tool_call" in line:
            try:
                payload = json.loads(line).get("payload") or {}
            except (ValueError, AttributeError):
                continue
            if payload.get("type") == "custom_tool_call" and payload.get("call_id") == ident:
                return payload.get("name") == "exec" and payload.get("input") == text
    return False


# Codex's write_stdin types characters into a session its exec_command started (review round 1 of 22.20: a shell started
# on a terminal, then a write typed into it, passed every shell guard). A typed line is judged in the folder the session's
# exec_command named, found by the session's number in the harness's record: as a command line, by every shell guard,
# or, typed into an interpreter started with no script, with all it was typed as its program. A session the record does
# not show, or one whose folder or variables a typed line changed, lets through only a line that just reads.
STDIN_TOOLS = {"write_stdin"}
STDIN_QUIET = _Pattern(r"[\x03\x04\x1a\x1c\r\n]*")  # Ctrl-C, Ctrl-D, Ctrl-Z, Ctrl-\ and Enter: they start nothing not typed before
EDITING = _Pattern(r"[\x00-\x09\x0b\x0c\x0e-\x1f\x7f]|(?<![\w'\\])!(?:!|-?\d|[A-Za-z?#$])|(?:^|\n)\s*\^|(?:^|[\n;&|(]\s*)(?:fc|r)(?![^\s;&|])")
# keys, history expansions and history commands (`!!`, `!git`, `^a^b`, `fc -s`, zsh's `r`) that edit, complete or recall a
# line: what runs is not the text
STATE = _Pattern(r"(?:^|[\n;&|(]|\b(?:then|do|else)\b)\s*(?:(?:cd|pushd|popd|export|alias|source|\.|set|unset|shopt|setopt|declare|"
                 r"typeset|readonly|local|eval|function)\b|[A-Za-z_]\w*\+?=|\w+\s*\(\s*\)\s*\{|[~./][^\s;&|]*\s*(?:\n|$))")  # a bare folder: zsh's cd
JS_TEXT = r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)"""
JS_CALL = _Pattern(r"tools\.(exec_command|write_stdin)\(\s*\{(.{0,20000}?)\}\s*\)", re.S)  # a code-mode script's calls
TYPED_BACK = 32 << 20  # how far back a session's record is read for its start and what was typed into it


def _js(literal: str) -> str:
    """A JavaScript string literal's text."""
    return re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda m: chr(int(m[1][1:], 16)) if len(m[1]) == 5 and m[1][0] == "u" else
                  {"n": "\n", "t": "\t", "r": "\r", "0": "\0"}.get(m[1], m[1]), literal[1:-1], flags=re.S)


def _typed_session(transcript: str, sid: str) -> tuple:
    """(how the session numbered `sid` started, {"cmd", "workdir"}, or None; what was typed into it since, oldest first),
    read back from the record's end to that start, at most TYPED_BACK bytes and within the call's time: an exec_command
    whose output gave the number, or a code-mode script whose output gave it that started one command and typed nothing
    into it. A script that started several is no start the guard can name."""
    if not transcript or not sid or not os.path.isfile(transcript):
        return None, []
    named = re.compile(rf"(?:session_id|[Ss]ession ID)\W{{0,6}}{re.escape(sid)}(?!\d)")  # also as JSON quoted inside an output's JSON
    mine = re.compile(rf"\bsession_id\s*:\s*{re.escape(sid)}(?!\d)")
    outputs, typed, start = set(), [], None
    try:
        for line in approvals._lines_back(transcript, stop=max(0, os.path.getsize(transcript) - TYPED_BACK)):
            if time.monotonic() > _CALL["until"] or start is not None:
                break
            body = json.loads(line).get("payload") if "_call" in line and '"payload"' in line else None
            kind, ident = (str(body.get("type") or ""), body.get("call_id")) if isinstance(body, dict) else ("", None)
            if kind.endswith("_call_output"):
                outputs |= {ident} if named.search(body["output"] if isinstance(body.get("output"), str) else json.dumps(body.get("output"))) else set()
            elif kind == "function_call" and body.get("name") in ("exec_command", "write_stdin"):
                args = json.loads(body.get("arguments") or "{}")
                if body["name"] == "write_stdin" and str(args.get("session_id")) == sid:
                    typed.append([str(args.get("chars") or "")])
                elif body["name"] == "exec_command" and ident in outputs:
                    start = {"cmd": shell_command(args), "workdir": args.get("workdir")}
            elif kind == "custom_tool_call" and body.get("name") == "exec":
                calls = [(name, {k: _js(v) for k, v in re.findall(rf"\b(cmd|workdir|chars)\s*:\s*{JS_TEXT}", fields)}, fields)
                         for name, fields in JS_CALL.findall(str(body.get("input") or ""))]
                here = [given.get("chars", "") for name, given, fields in calls if name == "write_stdin" and mine.search(fields)]
                runs = [given for name, given, _ in calls if name == "exec_command"]
                if ident in outputs and not here:
                    start = {"cmd": runs[0]["cmd"], "workdir": runs[0].get("workdir")} if len(runs) == 1 and "cmd" in runs[0] else {}
                typed.append(here)
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return start or None, [chars for chunk in reversed(typed) for chars in chunk]


REMOTE = frozenset({"ssh", "mosh", "docker", "podman", "kubectl", "vagrant", "multipass", "lxc", "incus", "limactl", "orb"})  # a shell elsewhere


def _logs_in_here(words: list) -> bool:
    """Whether the machine an ssh or mosh command logs in to may be this one: its destination is a local address or this
    machine's own name, or one the guard cannot read. A name an ssh config maps to this machine is not followed."""
    import socket
    at = 1
    while at < len(words) and words[at].startswith("-"):
        at += 2 if re.fullmatch(r"-[bcDEeFIiJLlmOopQRSWw]", words[at]) else 1
    host = re.sub(r"^(?:ssh://)?(?:[^@/]*@)?([^/]*?)(?::\d+)?(?:/.*)?$", r"\1", words[at]).lower() if at < len(words) else ""
    name = socket.gethostname().lower()
    return not host or _here(host) or host.strip("[]") in ("::1", "0.0.0.0", name, name.split(".")[0], name.split(".")[0] + ".local")


def _typed_into(cmd: str, folder: str) -> tuple:
    """(what a session reads what is typed as: "shell", "program" for an interpreter with no script of its own or one told
    to stay interactive, "remote" for a shell on another machine, "elsewhere" for a shell in a container or one that may
    be this machine's own, "" for another program; the folder it stands in, after a leading `cd`)."""
    while (lead := re.match(r"\s*cd\s+(\"[^\"]*\"|'[^']*'|[^\s;&|]+)\s*(?:&&|;)\s*", cmd)):
        folder, cmd = os.path.normpath(os.path.join(folder, os.path.expanduser(lead[1].strip("'\"")))), cmd[lead.end():]
    try:
        words = shlex.split(cmd)
    except ValueError:
        words = []
    while words and (re.fullmatch(r"[A-Za-z_]\w*=.*", words[0]) or words[0] in ("env", "exec", "command")):
        words = words[1:]
    head = os.path.basename(words[0]) if words else ""
    reads = bool(words) and _program(words)[0] == "stdin"
    return ("shell" if head in SHELLS and reads else "program" if SCRIPT.match(head) and (reads or ("-i" in words and re.match(
        r"python|node", head))) else "remote" if head in ("ssh", "mosh") and not _logs_in_here(words) else "elsewhere" if head in REMOTE
            else ""), folder


def _only_reads(text: str, cwd: str) -> bool:
    """A line whose every command is a known reader that writes nothing."""
    writes: list = []
    try:
        found = _commands(text, cwd, writes=writes)
    except (Unreadable, StopIteration, IndexError):
        return False
    return not writes and all(not _landing(words) and not _unread(words, where, set(), text)[0] for words, where in found)


def check_typed(tool_input: dict, config: dict, cwd: str, session: dict | None) -> str | None:
    """What Codex's write_stdin types, judged as the session it goes to runs it (see STDIN_TOOLS). A poll and keys that
    start nothing new pass; a line is the unsubmitted text before it on the record, then its own characters."""
    chars = str(tool_input.get("chars") or "")
    if STDIN_QUIET.fullmatch(chars):
        return None
    sid = "" if tool_input.get("session_id") is None else str(tool_input.get("session_id"))
    start, before = _typed_session(str((session or {}).get("transcript_path") or ""), sid)
    before = [t for t in before if t != chars]  # the record may hold this very call already, as a try that was held
    text, cmd = re.split(r"[\r\n]", "".join(before))[-1] + chars, str((start or {}).get("cmd") or "")
    began = os.path.normpath(os.path.join(cwd, os.path.expanduser(str(start.get("workdir") or "")))) if start else cwd
    reads, folder = _typed_into(cmd, began) if start else ("", cwd)
    if EDITING.search(text):
        why = "carries keys that edit, complete or recall a line, so what the terminal runs is not the text the guard reads"
    elif reads == "program":  # an interpreter with no script of its own: all it was typed is its program, its start's cd and all
        return _check("Bash", {"command": f"{cmd} <<'SYNTHESIS_TYPED'\n{''.join(before) + chars}\nSYNTHESIS_TYPED"}, config, began, session)
    else:  # a shell, or any other program: a command line where the session stands, and for a program also its input
        reason = _check("Bash", {"command": text}, config, folder, session) or (start and not reads and _check(
            "Bash", {"command": f"{cmd} <<'SYNTHESIS_TYPED'\n{text}\nSYNTHESIS_TYPED"}, config, began, session)) or None
        moved = not start or reads == "elsewhere" or (reads == "shell" and STATE.search("".join(before)))
        if reason or not moved or _only_reads(text, folder):
            return reason
        why = ("types into a shell " + ("the record does not show starting" if not start else "in a container, or one that may be "
               "this machine's own, whose folder is not the one it started in" if reads == "elsewhere" else
               "whose folder or variables an earlier line changed") + ", so where its writes land and what it runs cannot be placed")
    subject = {"session": sid, "typed": text, "start": cmd, "runs_in": folder}
    if approvals.consume("typed-input", subject, session):
        return None
    code = approvals.request("typed-input", subject, f"typed into session {sid}: {text[:120]!r}")
    return (f"Codex's write_stdin {why}. Show the principal the exact text and the session it goes to and ask them to type "
            f"{approvals.how(code)}; then make the identical call again. A line that only reads (ls, cat, git status), a "
            "poll and Ctrl-C need no code.")


def _quiet_calendar_write(tool: str, tool_input: dict) -> bool:
    """A calendar write that names no attendees and turns notifications off emails no one, so it needs no
    approval (Rajiv's ruling, 2026-10-06: the gate exists because invitations email people in his name). An RSVP
    always waits: the organizer sees the answer (2026-10-23, an accepted RSVP with notifications off went unasked)."""
    notify = str(tool_input.get("send_updates", tool_input.get("sendUpdates", ""))).strip().lower()
    rsvp = str(tool_input.get("action", "")).strip().lower() == "rsvp" or bool(tool_input.get("response"))
    return (bool(CALENDAR_WRITE.search(tool)) and notify == "none"
            and not tool_input.get("attendees") and not any(_invitees(tool_input)) and not rsvp)  # guests at any depth


def _sends(tool: str, tool_input: dict, config: dict) -> bool:
    """A tool that delivers words to people, by name or by what its name says it does (every channel, Rajiv,
    2026-10-13), or any server's `send_message` that addresses a mailbox or Chat space (the Gmail connector's
    server name is an id no name pattern can anticipate). Work in the principal's own repositories is not a send."""
    from synthesis import sends
    if sends.own_repo(sends.tool_repo(tool_input), config):
        return False
    # A write that emails no one is quiet, unless it moves a meeting to today: its guests' calendars still change.
    quiet = _quiet_calendar_write(tool, tool_input) and _invited_today(tool, tool_input, config) == 0
    return (((is_send_tool(tool, config) or sends.says(tool, config)) and not quiet)
            or (tool.rsplit("__", 1)[-1] == "send_message" and routed(tool, tool_input)) or _hands_over(tool, tool_input))


# Where a Drive call puts content decides whether it waits (5.27.1; the principal's question of 2026-11-19): a gate exists
# because content reaches people in his name. A file made in his own My Drive (no folder, or `root`) reaches no one; one
# made in a named folder, or copied into one, may land where others open it (11-11: 34 knowledge files into a shared
# drive's folder), so it waits for a code naming the file and the folder, wherever its bytes come from. 5.26.1 held by
# the source, a file on this disk: a private upload waited and inline bytes into a shared folder did not.
DRIVE_PLACES = {"create_drive_file": "folder_id", "import_to_google_doc": "folder_id", "import_to_google_sheets": "folder_id",
                "import_to_google_slides": "folder_id", "copy_drive_file": "parent_folder_id", "create_doc": "folder_id",
                "create_spreadsheet": "folder_id", "export_doc_to_pdf": "folder_id", "create_drive_folder": "parent_folder_id"}
# The Google Drive connector's generic names, each known by a key of its own schema so that another server's tool of the
# same name is not caught; its folder is `parentId`, and a copy given none lands beside its original, which may be shared
# (review round 1 of 5.27.1, finding 2).
DRIVE_PARENTS = {"create_file": "title", "update_file": "fileId", "copy_file": "fileId"}


def _hands_over(tool: str, tool_input: dict) -> bool:
    """A connector's call that hands content to its service where others may read it (A14): a tool whose name says it
    uploads (no browser's, which the computer-use rules judge on the page it acts on); a Drive call that makes or copies
    a file into a named folder (DRIVE_PLACES); or a Drive update from a file on this disk: its `file_path`."""
    from urllib.parse import urlparse
    name = tool.rsplit("__", 1)[-1]
    if isinstance(tool_input, dict) and (name in DRIVE_PLACES or name in DRIVE_PARENTS and DRIVE_PARENTS[name] in tool_input):
        folder = tool_input.get(DRIVE_PLACES.get(name, "parentId"))  # by where it lands; anything but a name is named
        return (folder is None and name == "copy_file") or not (folder is None or isinstance(folder, str) and
                                                                 folder.strip().lower() in ("", "root"))
    key = FILE_DRIVE_TOOLS.get(name)
    value = tool_input.get(key) if key and isinstance(tool_input, dict) else None
    try:
        read = isinstance(value, str) and (key == "file_path" or urlparse(value).scheme == "file")
    except ValueError:
        read = True
    return read or bool(_file_refs(tool_input)) or upload_tool(tool) and not desktop_tool(tool) and not driven_tool(tool)


FILE_REF = _Pattern(r"sha256:[0-9a-fA-F]{64}:(/.+)")  # how a connector's description has an agent upload a file from this disk


def _file_refs(tool_input) -> list:
    """The files on this disk a connector's call names by reference (review round 1 of 5.26.1, finding 5)."""
    return [m[1] for _, t in _strings(tool_input) for m in [FILE_REF.fullmatch(t.strip())] if m]


def _project(session: dict | None) -> str:
    from synthesis import board
    me = board.load(paths.session_id(session)) if paths.session_id(session) else None
    return me.project if me else ""


# --- a local MCP server's tools, called from the shell (5.24.0) --------------------------------------------------------
# The meeting skill's client (`mcp_client.py <tool> <json>`) calls any tool of the local workspace server, whose default
# tier holds send_gmail_message, and a write to this machine is no post to another host: neither the client nor a curl of
# the same JSON-RPC waited (review of the runtime's carried scripts, 2026-11-15, problem A). A command that calls a local
# server's tool, by an HTTP client to its endpoint or by a program that posts its JSON-RPC (the client is one), is judged
# as that tool's call is, by `_connector`; one whose tool or arguments the guard cannot read waits when it may send.
LOCAL_MCP = "workspace-mcp"  # the server the meeting skill runs here, as the harnesses name it
MCP_CALLS = _Pattern(r"tools/call|\bcall_?[tT]ool\s*\(")  # the JSON-RPC method, or a client library's call
MCP_LINE = _Pattern(r"tools/call|call_?[tT]ool|mcp_client|:8765\b|/mcp\b")  # a line that names a local MCP server or its call
MCP_NAMED = _Pattern(r"""["']?\bname["']?\s*:\s*["'`]([\w.-]+)["'`]|\bcall_?[tT]ool\s*\(\s*["'`]([\w.-]+)["'`]""")
MCP_HOST = _Pattern(r"(?:(https?)://)?(localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0|[\w.-]+\.localhost)\.?(?::(\d+))?(/[^\s?#]*)?(?:[?#]\S*)?$", re.I)
BODIES = {"-d", "--data", "--data-raw", "--data-binary", "--data-ascii", "--data-urlencode", "--json", "--post-data",
          "--body-data", "--post-file", "--body-file", "-T", "--upload-file", "-F", "--form"}
ADDRESSLESS = BODIES | {"--raw", "-H", "--header", "-X", "--request", "-u", "--user", "-A", "--user-agent", "-e", "--referer", "-b", "--cookie",
                        "-c", "--cookie-jar", "-o", "--output", "-w", "--write-out"}  # options whose word is no address
ARGV = "\0argv"  # a tool name a program takes from its own arguments


def _mcp_endpoint(word: str) -> str:
    """'mcp' for a local MCP server's endpoint (the workspace server's port, or the one WORKSPACE_MCP_PORT names, or an
    MCP path), 'local' for any other address on this machine, '' for a word that names none."""
    found = MCP_HOST.match(word)
    if not found or not (found[1] or found[3] or found[4]):
        return ""
    return "mcp" if (found[3] or "") in {"8765", os.environ.get("WORKSPACE_MCP_PORT") or "8765"} or re.search(
        r"/(?:mcp|sse|messages)/?$", found[4] or "") else "local"


def _rpc_calls(text: str) -> list:
    """(tool or None, arguments or None) for each tools/call request a JSON-RPC body holds, a batch's included; text
    that names the method and cannot be parsed is read for the names it gives."""
    try:
        data = json.loads(text)
    except ValueError:
        return [(a or b, None) for a, b in MCP_NAMED.findall(text)] or [(None, None)] if "tools/call" in text else []
    calls = []
    for item in data if isinstance(data, list) else [data]:
        params = item.get("params") if isinstance(item, dict) and item.get("method") == "tools/call" else None
        if params is not None:
            name, given = (params.get("name"), params.get("arguments", {})) if isinstance(params, dict) else (None, None)
            calls.append((name if isinstance(name, str) else None, given if isinstance(given, dict) else None))
    return calls


def _unfilled(text: str, bare: str | None) -> bool:
    """Whether a word still holds what the shell fills in, which the guard cannot read: a substitution, a parameter, or a
    variable the line does not set, where the shell expands it (`bare`, the line without its single-quoted parts; None
    when that is not known). Round 3: `curl -d "$BODY"` to the server passed."""
    return any(bare is None or m[0] in bare for m in re.finditer(r"\$(?:\(|[0-9@*#?!$-]|\{[^}]*\}?|[A-Za-z_]\w*)|`", text))


def _away(start: str, whole: bool = False) -> bool:
    """Whether an address's spelled start names a scheme and a host that is not this machine, on a port that is not a
    local MCP server's, closed by /, ? or # before anything a program or the shell fills in (`whole`: nothing is): it goes
    to that host whatever is filled in after it (a name that resolves here reaches no server on a port it does not
    name). From the ruling's suite on a fresh clone: the Drive publisher's query from the environment made its host's
    address read as one the environment gives."""
    m = re.match(r"\s*[a-z][\w+.-]*://(?:[^/?#@\s]*@)?(([^/?#@\s]+?)(?::(\d+))?)" + ("(?:[/?#]|$)" if whole else "[/?#]"), start, re.I)
    return bool(m) and not _here(m[1].lower()) and not _here(_carried(m[2].lower())) and m[3] not in {
        "8765", os.environ.get("WORKSPACE_MCP_PORT") or "8765"}


def _http_body(words: list, where: str, feed: str, written: set, bare: str | None = None) -> tuple:
    """(text, readable) of what an HTTP client posts: its data words, a file named with @ or a file option, its input,
    or HTTPie's fields and --raw; a body the guard cannot read (a file it lacks, one the line writes, input another
    program writes, a substitution, a variable the line does not set) is not readable."""
    from synthesis import sends
    parts, readable, fields, httpie = [], True, {}, os.path.basename(words[0]) in ("http", "https", "xh")
    for i, word in enumerate(words[1:], 1):
        key, eq, given = word.partition("=")
        if word in BODIES or (httpie and word == "--raw"):
            value, form = (words[i + 1] if i + 1 < len(words) else ""), word
        elif eq and (key in BODIES or (httpie and key == "--raw")) and key.startswith("--"):
            value, form = given, key
        elif re.match(r"-[dFT].", word):
            value, form = word[2:], word[:2]
        elif httpie and re.match(r"[\w.\[\]-]+:?=[^=]", word) and not word.startswith("-"):
            name, raw = re.split(r":?=", word, maxsplit=1)
            try:
                fields[name] = json.loads(raw) if ":=" in word else raw
            except ValueError:
                readable = False
            continue
        else:
            continue
        name = value[1:] if value.startswith("@") and form not in ("--data-raw", "--raw") else value if form in ("--post-file", "--body-file", "-T", "--upload-file") else None
        if name is None:
            inner, rest = sends._substitutions(value) if ("$(" in value or "`" in value) else ([], value)
            cat = [sends.CAT.fullmatch(s) for s in inner]
            if not all(c and os.path.isfile(os.path.join(where, os.path.expanduser(c[2]))) for c in cat) or _unfilled(rest, bare):
                readable = False
            parts += [_code_of(os.path.join(where, os.path.expanduser(c[2]))) for c in cat if c] + ([rest] if rest.strip() else [])
        elif name == "-":
            readable, parts = readable and bool(feed.strip()) and UNREAD_INPUT not in feed, parts + [feed]
        else:
            path = paths.real(os.path.join(where, _home(name)))
            text = "" if "$" in name or "`" in name or path in written else _code_of(path)
            readable, parts = readable and bool(text or (os.path.isfile(path) and path not in written and "$" not in name)), parts + [text]
    if httpie:
        parts += [json.dumps(fields)] if fields else [feed] if feed.strip() and UNREAD_INPUT not in feed else []
    return "\n".join(parts), readable


def _curl_config(words: list, where: str) -> list:
    """The options curl's config files give (-K, --config), as words, read as cheaply as its -d @file (round 2); one the
    guard cannot read gives a word the shell would fill in, so the call is unknown."""
    out = []
    for k, word in enumerate(words[1:], 1):
        name = words[k + 1] if word in ("-K", "--config") and k + 1 < len(words) else word[9:] if word.startswith("--config=") else word[2:] if re.match(r"-K.", word) else ""
        text = (_code_of(os.path.join(where, _home(name))) if name != "-" else "") if name else None
        out += ["$unread-config"] if text == "" else []
        for line in (text or "").splitlines():
            found = re.match(r"\s*(-{0,2}[A-Za-z][\w-]*)\s*(?:[=:]\s*|\s+|$)(.*?)\s*$", line)
            key, value = (found[1].lstrip("-"), found[2].strip("\"'")) if found and not line.lstrip().startswith("#") else ("", "")
            out += [value] if key == "url" else [("-" if len(key) == 1 else "--") + key] + [value][:bool(value)] if key else []
    return out


def _bindings(nodes: list) -> tuple:
    """(each name's assignments, loops, `with` targets, unpackings and parameters; each function's calls; each lambda's
    name; the names a program changes in place, by an item or attribute it sets, an augmented assignment or a method
    that adds to it) in a parsed Python program."""
    import ast
    binds: dict = {}
    calls: dict = {}
    lambdas: dict = {}
    changed: set = set()
    for node in nodes:
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and node.value is not None:
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                root = target
                while isinstance(root, (ast.Subscript, ast.Attribute)):
                    root = root.value
                if root is not target or isinstance(node, ast.AugAssign):
                    changed.add(getattr(root, "id", None))
                for at, part in enumerate(target.elts) if isinstance(target, (ast.Tuple, ast.List)) else ():
                    binds.setdefault(getattr(part, "id", None), []).append(("unpack", node, at))
                if isinstance(target, ast.Name) and not isinstance(node, ast.AugAssign):
                    binds.setdefault(target.id, []).append(("assign", node, None))
                    lambdas.update({id(node.value): target.id} if isinstance(node.value, ast.Lambda) else {})
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)) and isinstance(node.target, (ast.Name, ast.Tuple, ast.List)):
            for at, target in enumerate([node.target] if isinstance(node.target, ast.Name) else node.target.elts):
                binds.setdefault(getattr(target, "id", None), []).append(("loop", node, None if isinstance(node.target, ast.Name) else at))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for at, arg in enumerate(node.args.args):
                binds.setdefault(arg.arg, []).append(("param", node, at))
        elif isinstance(node, ast.withitem) and isinstance(node.optional_vars, ast.Name):
            binds.setdefault(node.optional_vars.id, []).append(("with", node, None))
        elif isinstance(node, ast.Call):
            calls.setdefault(getattr(node.func, "id", getattr(node.func, "attr", "")), []).append(node)
            if getattr(node.func, "attr", "") in ("append", "extend", "insert", "update", "setdefault", "add") and isinstance(node.func.value, ast.Name):
                changed.add(node.func.value.id)
    return binds, calls, lambdas, changed


def _constant(expr, binds: dict, changed: set):
    """The literal an expression is: a constant, or a name every assignment of which gives that one constant."""
    import ast
    if isinstance(expr, ast.Constant):
        return expr.value
    given = binds.get(expr.id, ()) if isinstance(expr, ast.Name) and expr.id not in changed else ()
    values = {repr(node.value.value) for how, node, _ in given if how == "assign" and isinstance(node.value, ast.Constant)}
    whole = given and len(values) == 1 and all(how == "assign" and isinstance(node.value, ast.Constant) for how, node, _ in given)
    return given[0][1].value.value if whole else None


def _tools_called(text: str, python: bool, own: bool = True) -> list:
    """(tool, arguments) for each tool call a program's text makes on an MCP server: a literal name, ARGV for one it takes
    from its arguments, None for one it builds or reads while it runs; arguments when they are a literal, else None. A
    module the program imports (own=False) counts only its literal names: a name it is handed is its caller's."""
    if not MCP_CALLS.search(text):
        return []
    import ast
    try:
        tree = ast.parse(text) if python else None
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        tree = None
    if tree is None:  # another language, or Python that does not parse: by the names its text gives
        return [(a or b, None) for a, b in MCP_NAMED.findall(text)] or [(None, None)]

    def literal(node):
        try:
            value = ast.literal_eval(node) if node is not None else None
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            return None
        return value if isinstance(value, dict) else None

    nodes, sites = list(ast.walk(tree)), []
    binds, calls, lambdas, changed = _bindings(nodes)
    for node in nodes:  # the method by a literal or by a name only that literal is given (round 3)
        if isinstance(node, ast.Call) and re.fullmatch(r"call_?[tT]ool", getattr(node.func, "attr", getattr(node.func, "id", ""))):
            named = next((k.value for k in node.keywords if k.arg in ("name", "tool", "tool_name")), node.args[0] if node.args else None)
            given = next((k.value for k in node.keywords if k.arg == "arguments"), node.args[1] if len(node.args) > 1 else None)
            sites.append((named, given))
        elif isinstance(node, ast.Call) and any(_constant(a, binds, changed) == "tools/call" for a in node.args):
            at = next(i for i, a in enumerate(node.args) if _constant(a, binds, changed) == "tools/call")  # rpc("tools/call", params)
            params = next((k.value for k in node.keywords if k.arg == "params"), node.args[at + 1] if len(node.args) > at + 1 else None)
            inner = {k.value: v for k, v in zip(params.keys, params.values) if isinstance(k, ast.Constant)} if isinstance(params, ast.Dict) else {}
            sites.append((inner.get("name"), inner.get("arguments")))
        elif isinstance(node, ast.Dict):
            keys = {k.value: v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant) and isinstance(k.value, str)}
            if _constant(keys.get("method"), binds, changed) == "tools/call":
                params = keys.get("params")
                inner = {k.value: v for k, v in zip(params.keys, params.values) if isinstance(k, ast.Constant)} if isinstance(params, ast.Dict) else {}
                sites.append((inner.get("name"), inner.get("arguments")))
        elif isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)) and len(node.value) < TEXT_LIMIT:
            spelled = node.value.decode("utf-8", "replace") if isinstance(node.value, bytes) else node.value
            sites += [(ast.Constant(n) if n else None, ast.Constant(a)) for n, a in _rpc_calls(spelled)] if (
                "tools/call" in spelled and spelled.strip()[:1] in "{[") else []

    def names(expr, depth=0, part=None) -> list:  # part: the place in each item a loop unpacks, as `for name, args in CALLS`
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str) and part is None:
            return [expr.value]
        if expr is None or depth > 4 or not own:
            return [None]
        if any(isinstance(n, ast.Name) and n.id == "argv" or isinstance(n, ast.Attribute) and n.attr == "argv" for n in ast.walk(expr)):
            return [ARGV]
        if isinstance(expr, ast.Subscript) and isinstance(expr.slice, ast.Constant) and part is None:  # spec["name"], pair[0]
            return names(expr.value, depth + 1, expr.slice.value)
        if isinstance(expr, ast.Dict) and isinstance(part, str):
            return next((names(v, depth + 1) for k, v in zip(expr.keys, expr.values) if isinstance(k, ast.Constant) and k.value == part), [None])
        if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):  # a literal collection a loop walks: each item, or its part
            return [x for e in expr.elts for x in (names(e, depth + 1) if part is None else names(e, depth + 1, part) if isinstance(e, ast.Dict)
                                                   else names(e.elts[part], depth + 1) if isinstance(part, int) and isinstance(e, (ast.Tuple, ast.List))
                                                   and len(e.elts) > part else [None])]
        if isinstance(expr, ast.Dict) or (isinstance(expr, ast.Call) and getattr(expr.func, "attr", "") in ("keys", "items")):
            keys = expr.keys if isinstance(expr, ast.Dict) else None  # a dict walked gives its keys
            return [x for k in keys for x in names(k, depth + 1)] if keys is not None and part in (None, 0) else (
                names(expr.func.value, depth + 1) if keys is None and part in (None, 0) else [None])
        if not isinstance(expr, ast.Name):
            return [None]
        found = [None] if expr.id in changed else []  # a name changed in place may hold what no assignment shows
        for how, node, at in binds.get(expr.id, ()):
            if how == "assign":
                found += names(node.value, depth + 1, part)
            elif how == "loop":
                found += names(node.iter, depth + 1, at)
            elif how == "param":  # what each call of its function passes there
                called = node.name if not isinstance(node, ast.Lambda) else lambdas.get(id(node), "")
                for call in calls.get(called, ()) if called else ():
                    spot = at - (isinstance(call.func, ast.Attribute) and [a.arg for a in node.args.args][:1] in (["self"], ["cls"]))  # a method's own
                    given = next((k.value for k in call.keywords if k.arg == expr.id), call.args[spot] if 0 <= spot < len(call.args) else None)
                    found += names(given, depth + 1)
                found += [] if called else [None]
            else:  # a `with` target or a name unpacked from a tuple
                found += [None]
        return found or [None]

    strong = sites or any(isinstance(n, ast.Constant) and n.value == "tools/call" or getattr(n, "attr", getattr(n, "id", "")) in ("call_tool", "callTool")
                          for n in nodes)  # a method or a client call it uses, not prose in a string that names one
    sites = sites[:64] + [(None, None)] * (len(sites) > 64)  # past 64 calls, one more is unknown: each name is followed through the program
    return [(n, literal(given) if isinstance(n, str) and n != ARGV else None) for named, given in sites for n in names(named)
            if own or n is not None] or ([(None, None)] if own and strong else [])


def _line_values(line: str) -> dict:
    """{name: [each value]} for each variable a line sets for its own commands (`B=…; curl -d "$B"`, a `for` list, the
    environment it gives a program)."""
    found: dict = {}
    for m in ASSIGNED.finditer(_own_text(line)) if ASSIGNED.search(line) else ():
        found.setdefault(m[1], {})[m[3][1:-1] if len(m[3]) > 1 and m[3][0] == m[3][-1] and m[3][0] in "'\"" else m[3]] = None
    for m in LOOPED.finditer(line) if "$" in line else ():
        found.setdefault(m[1], {}).update(dict.fromkeys(["$("] if re.search(r"\$\(|`", m[2]) else [w.strip("'\"") for w in m[2].split()]))
    return {name: list(values) for name, values in found.items()}


def _filled(words: list, values: dict) -> list:
    """Each reading of a command's words with the line's own values put where they are used, so a body a variable holds
    is read whole (round 3: put into the line's text, a JSON value's quotes split it). A variable the line does not
    set, or one past READINGS readings, stays as written, which the guard cannot read."""
    used = [n for n in values if any("$" + n in w or "${" + n in w for w in words)]
    used = used if math.prod(len(values[n]) for n in used) <= READINGS else [n for n in used if len(values[n]) == 1]
    return [[USED.sub(lambda u: _put(u, dict(zip(used, choice))) if (u[1] or u[4]) in used else u[0], w) for w in words]
            for choice in itertools.product(*(values[n] for n in used))]


def _mcp_calls(commands: list, feeds: list, written: set, line: str = "", bodies: str = "", depth: int = 0) -> list:
    """(tool or None, arguments or None, how, folder, program file) for each call a parsed line makes on a local MCP
    server: an HTTP client to an address here, a program whose text posts JSON-RPC or calls a client's call_tool (with
    the modules of its own it imports), and the shell files it runs. Each command is read with the variables the line
    sets put in its words."""
    from synthesis import sends
    calls: list = []
    values, bare = _line_values(line), re.sub(r"'[^'\n]*'", "", line) if line else None
    for (words, where), feed in [((w, where), feed) for (raw, where), feed in zip(commands, feeds + [""] * (len(commands) - len(feeds)))
                                 for w in (_filled(raw, values) if values else [raw])]:
        head = os.path.basename(words[0]) if words else ""
        if head in sends.WEB:
            words = words + (_curl_config(words, where) if head == "curl" else [])
            aims = [a for a in (_mcp_endpoint("http://localhost" + w if head in ("http", "https", "xh") and re.match(r":\d*(?:/|$)", w) else w)
                                for w in words[1:]) if a]
            shown = "$unread-config" in words or any(("$" in w or "`" in w) and words[i - 1] not in ADDRESSLESS and not (  # an address the shell
                head in ("http", "https", "xh") and "://" not in w and re.match(r"[\w.\[\]-]+(?::=|==|=|:)", w)) and not _away(  # fills in, not a body,
                re.split(r"[$`]", w)[0]) for i, w in enumerate(words[1:], 1) if not w.startswith(("-", "@")))  # a header, a field, another
            # host's address with its path filled in, or a config unread
            redirect = re.search(r"(?<![<\d])<\s*(['\"]?)([^\s'\"<>|;&]+)\1", line) if head in ("http", "https", "xh") and not feed else None
            feed = (_code_of(os.path.join(where, _home(redirect[2]))) or UNREAD_INPUT) if redirect else feed
            if not aims and not shown:
                continue
            text, readable = _http_body(words, where, feed, written, bare)
            readable = readable and "$unread-config" not in words  # a config file it could not read
            found = _rpc_calls(text) if text else []
            calls += [(t, a, f"`{head}` to an address here", where, "") for t, a in found]
            if not readable and ("mcp" in aims or shown):
                calls.append((None, None, f"`{head}` to a local MCP server, with a body the guard cannot read", where, ""))
        elif SCRIPT.match(head) or UNREAD.match(head) or head in ("deno", "php"):
            kind, at, given = _program(words)
            module = _module_file(given, "" if _isolated(words) else paths.real(where)) if words[at:at + 1] == ["-m"] else ""
            path = module or (paths.real(os.path.join(where, _home(given))) if kind == "file" and given else "")
            text = given if kind == "inline" else feed if kind == "stdin" else bodies if path in written else _code_of(path) if path else ""
            if UNREAD_INPUT in text or (not text and path in written):  # input another program writes, or a file the line
                text = "'tools/call'" if MCP_LINE.search(line) else ""  # writes with no heredoc: unknown where the line names a server
            files = (_python_files(path or os.path.join(where, "-"), text, "" if _isolated(words) else paths.real(
                where if not path else os.path.dirname(path)), given if module else "")[0] if head.startswith("python") and text else [(path, text)])
            args = words[at + 1:] if kind == "file" else words[at + (words[at:at + 1] == ["-"]):] if kind == "stdin" else words[at:]
            aimed = bool(re.search(r":8765\b|/mcp\b", line)) or any(_mcp_endpoint(w) == "mcp" for w in args)  # handed the endpoint
            calls += _posted_bodies(files, head, where, path, args, "" if kind == "stdin" else feed, written, depth, aimed, values, bare) if text else []
            for file, body in files:
                for tool, given_args in _tools_called(body, head.startswith("python"), own=file == files[0][0]):
                    how = f"`{head}` running {'a program that' if kind != 'file' else os.path.basename(path) + ', which'} calls a tool"
                    if tool != ARGV:
                        calls.append((tool, given_args, how, where, path))
                        continue
                    named = [w for w in args if re.fullmatch(r"[A-Za-z][\w.-]{1,80}", w) or ("$" in w or "`" in w) and re.fullmatch(
                        r"(?:[\w.-]+|\$\{?\w+\}?|\$\([^()]*\)|`[^`]*`)+", w)]  # a word the shell fills in counts when it can make a name
                    objects = [o for o in (_json_object(w) for w in args if "$" not in w and "`" not in w) if o is not None]
                    calls += [(None if "$" in w or "`" in w else w, objects[0] if len(named) == 1 and len(objects) == 1 else None,
                               how + " named in its arguments", where, path) for w in named]
        elif depth < 2:
            script = _script_file(words, where)
            if script and script != TOO_LARGE:
                inner: list = []
                try:
                    parsed = _parse(script, where, feeds=inner)[0]
                except (Unreadable, ValueError):
                    continue
                calls += _mcp_calls(parsed, inner, written, script, "\n".join(f for f in inner if f.strip()), depth + 1)
    return calls


# A program's posts to a local MCP endpoint (rounds 1 and 3). Round 3 stopped reading them spelling by spelling: a Python or
# node program whose text names this machine's MCP endpoint, its host with the port or the path together or apart, and
# makes any HTTP write (a write method, a request call handed a body by position or by keyword, a request's .write() or
# .end(), a client it starts) is judged by every body it hands over that the guard can read, and waits when one cannot be
# read. A program that only reads (a GET, a liveness check) hands over none.
LOCAL_IN = _Pattern(r"(?:^|[/@\s\[])(?:localhost|127\.0\.0\.1|::1|0\.0\.0\.0|[\w.-]+\.localhost)\.?(?=$|[\]:/\s])", re.I)
BODY_KEYS = ("data", "json", "body", "content", "files")
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
SHELLED = ("system", "popen", "run", "call", "check_output", "check_call", "Popen", "getoutput", "getstatusoutput")
LOGGED = ("print", "log", "debug", "info", "warning", "warn", "error", "exception", "critical")
KINDS = 256  # the distinct values a body expression is read as, past which one more is a value the guard cannot read
HTTP_HINT = _Pattern(r"\burlopen\b|\bRequest\b|\b(?:requests|httpx|aiohttp|urllib3|pycurl|socket|axios|got|curl|wget|xh|subprocess|child_process)\b"
                       r"|http\.client|HTTPConnection|\bfetch\s*\(|\.(?:request|post|put|patch)\s*\(|\b(?:execSync|spawn|spawnSync|execFile)\b"
                       r"|\bos\s*\.\s*(?:system|popen)\b|['\"](?:POST|PUT|PATCH|DELETE)['\"]", re.I)  # a request a file may make
CLIENT_LINE = _Pattern(r"""[`'"]?\s*(?:\S*/)?(?:curl|wget|https?|xh)(?:\s|$)""")  # a command line that starts an HTTP client
JS_SITES = _Pattern(r"(?<![\w$.])(body|data|json)\s*:(?!:)|[{,]\s*(body|data|json)\s*(?=[,}])|\.\s*(write|end|send)\s*\(|\.\s*(post|put|patch)\s*\(|\.\s*(pipe)\s*\(")
JS_RUNS = _Pattern(r"(?<![\w$])(exec|execSync|spawn|spawnSync|execFile|execFileSync|execa|execaSync)\s*\(")
JS_FUNCS = _Pattern(r"\bfunction\s+([\w$]+)\s*\(([^()]*)\)|([\w$]+)\s*[=:]\s*(?:async\s+)?(?:function\s*[\w$]*\s*)?\(([^()]*)\)\s*(?:=>|\{)"
                      r"|(?<![\w$.])(?!(?:if|for|while|switch|catch|function)\b)([\w$]+)\s*\(([^()]*)\)\s*\{")


def _names_mcp(text: str, head: str) -> bool:
    """Whether a program's text names this machine's MCP endpoint: an address that reads as one, the variable that sets
    it, or a local host with the server's port or an MCP path, written together or apart (round 3)."""
    if not re.search(r"8765|/mcp|WORKSPACE_MCP_", text):
        return False
    strings = [_unquoted(m[0]) for m in PROGRAM_STRINGS.finditer(text)]
    port = re.search(r"(?<![\w.])8765(?![\w.])", _code_only(text, head)) or any(re.search(r"(?<![\w.])8765(?![\w.])", s) for s in strings)
    path = any(re.search(r"(?:^|[^\w.-])/mcp(?:/|$|[?#\s])", s) for s in strings)
    return bool(re.search(r"WORKSPACE_MCP_(?:URL|PORT)", text) or any(_mcp_endpoint(w) == "mcp" for s in strings for w in s.split()[:64])
                or (port or path) and (port and path or any(LOCAL_IN.search(s) for s in strings)))


def _joinings(parts: list) -> list:
    """What a body joined from parts can be: each joining of the parts' texts when every part is text, while there are
    at most KINDS of them within TEXT_LIMIT in all (else one the guard cannot read); otherwise each part's own kinds."""
    texts = [[k[1] for k in p] if p and all(isinstance(k, tuple) and k[0] == "text" for k in p) else None for p in parts]
    if any(t is None for t in texts):
        return [x for p in parts for x in p]
    if math.prod(len(t) for t in texts) * max(sum(max(map(len, t)) for t in texts), 1) > TEXT_LIMIT or math.prod(len(t) for t in texts) > KINDS:
        return [None]
    return [("text", "".join(c)) for c in itertools.product(*texts)]


def _py_bodies(text: str) -> tuple | None:
    """(what each HTTP write in a Python program hands over, the command lines it hands a shell or starts), or None for
    one that does not parse. A body is ("text", words) for what the program spells, "built" for a JSON-RPC request it
    builds with a method the guard reads (its tools/call read by _tools_called), ("file", names) for a file it reads,
    "stdin", "argv" for its own arguments, or None for a value the guard cannot read."""
    import ast
    from synthesis import sends
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    nodes = list(ast.walk(tree))
    binds, calls, lambdas, changed = _bindings(nodes)
    defs = {n.name: n for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    named = lambda f: getattr(f, "attr", getattr(f, "id", ""))  # noqa: E731
    uses = lambda e, name: any(named(n) == name for n in ast.walk(e))  # noqa: E731
    text_of = lambda k: k[0][1] if len(k) == 1 and isinstance(k[0], tuple) and k[0][0] == "text" else None  # noqa: E731
    parsed = {t for t, ways in binds.items() if any(how == "assign" and named(getattr(node.value, "func", None)) in ("parse_args", "parse_known_args")
                                                    for how, node, _ in ways)}  # argparse's namespace: its own arguments
    argued = lambda e: uses(e, "argv") or isinstance(e, ast.Attribute) and getattr(e.value, "id", None) in parsed  # noqa: E731
    configured = {id(k.value) for n in nodes if isinstance(n, ast.Call) for k in n.keywords if k.arg == "method"} | {id(n.value) for n in nodes if isinstance(
        n, ast.Assign)} | {id(v) for n in nodes if isinstance(n, ast.Dict) for k, v in zip(n.keys, n.values) if getattr(k, "value", None) == "method"}

    def passed(fn, at, name) -> list:  # what each call of a function hands a parameter, else its default; [False] with no call here
        called, first, out = fn.name if not isinstance(fn, ast.Lambda) else lambdas.get(id(fn), ""), len(fn.args.args) - len(fn.args.defaults), []
        for call in calls.get(called, ()) if called else ():
            spot = at - (isinstance(call.func, ast.Attribute) and [a.arg for a in fn.args.args][:1] in (["self"], ["cls"]))
            given = next((k.value for k in call.keywords if k.arg == name), call.args[spot] if 0 <= spot < len(call.args) else None)
            out.append(given if given is not None else fn.args.defaults[at - first] if at >= first else None)
        return out or [False]

    def files(e, depth=0) -> list:  # the file names an expression gives: a literal, ARGV for one of its arguments, or None
        if isinstance(e, ast.Constant) and isinstance(e.value, (str, int)):
            return [e.value]
        if not isinstance(e, ast.AST) or depth > 6:
            return [None]
        if argued(e):
            return [ARGV]
        if isinstance(e, ast.Name):
            return [f for how, node, _ in binds.get(e.id, ()) for f in (files(node.value, depth + 1) if how == "assign" else [None])] or [None]
        parts = [e.left, e.right] if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Div) else e.args if isinstance(e, ast.Call) and named(
            e.func) in ("join", "Path", "PurePath", "expanduser", "abspath", "realpath", "str", "fspath") else []
        found = [files(p, depth + 1) for p in parts]
        return [os.path.expanduser(os.path.join(*[f[0] for f in found]))] if found and all(len(f) == 1 and isinstance(f[0], str) for f in found) else [None]

    def opened(e, depth=0) -> list:  # what a file object, or the thing a read is called on, reads: a file, its input, or None
        if not isinstance(e, ast.AST) or depth > 6:
            return [None]
        if isinstance(e, ast.Attribute) and uses(e, "stdin"):
            return ["stdin"]
        if isinstance(e, ast.Call) and named(e.func) == "open" and isinstance(e.func, ast.Attribute) and not e.args:
            return opened(e.func.value, depth + 1)  # Path(name).open()
        if isinstance(e, ast.Call) and named(e.func) in ("open", "Path", "PurePath", "FileIO"):
            return [("file", tuple(files(e.args[0] if e.args else next((k.value for k in e.keywords if k.arg in ("file", "path")), None))))]
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Div):
            return [("file", tuple(files(e)))]
        return [x for how, node, _ in binds.get(e.id, ()) for x in (opened(node.value, depth + 1) if how == "assign" else opened(
            node.context_expr, depth + 1) if how == "with" else [None])] or [None] if isinstance(e, ast.Name) else [None]

    read: dict = {}  # each expression read once a program; one met again while it is read (a cycle) is unknown

    def kind(e) -> list:  # each kind once, and at most KINDS of them (past that, one more the guard cannot read)
        if id(e) not in read:
            read[id(e)] = [None]
            found = list(dict.fromkeys(reading(e)))
            read[id(e)] = found if len(found) <= KINDS else found[:KINDS] + [None]
        return read[id(e)]

    def reading(e) -> list:
        if e is None or isinstance(e, ast.Constant) and e.value is None:
            return []
        if not isinstance(e, ast.AST):
            return [None]
        if isinstance(e, ast.Constant):
            return [("text", e.value.decode("utf-8", "replace") if isinstance(e.value, bytes) else str(e.value))]
        if isinstance(e, ast.Dict):  # a request it builds: judged by its method, its tools/call by _tools_called
            keys = {k.value: v for k, v in zip(e.keys, e.values) if isinstance(k, ast.Constant)}
            method = kind(keys["method"]) if "method" in keys else [("text", "")]
            return [None] if None in e.keys or not method or any(not isinstance(m, tuple) or m[0] != "text" for m in method) else ["built"]
        if isinstance(e, (ast.List, ast.Tuple, ast.Set)):
            return [x for item in e.elts for x in kind(item)] or ["built"]
        if isinstance(e, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            return kind(e.elt)
        if isinstance(e, (ast.Await, ast.Starred, ast.FormattedValue, ast.NamedExpr)):
            return kind(e.value)
        if isinstance(e, (ast.IfExp, ast.BoolOp, ast.BinOp, ast.JoinedStr)):  # parts it joins: each joining when all are text
            parts = [kind(p) for p in ([e.body, e.orelse] if isinstance(e, ast.IfExp) else [e.left, e.right] if isinstance(e, ast.BinOp) else e.values)]
            return _joinings(parts) if isinstance(e, (ast.BinOp, ast.JoinedStr)) else [x for p in parts for x in p]
        if isinstance(e, ast.Call):
            f, n = e.func, named(e.func)
            if n in ("read", "read_text", "read_bytes", "readlines", "readline", "getvalue") and isinstance(f, ast.Attribute):
                return opened(f.value)
            if n in ("open", "Path") or (n == "load" and e.args):
                return opened(e.args[0] if n == "load" else e)
            if n == "input":
                return ["stdin"]
            if n in defs and (isinstance(f, ast.Name) or named(f.value) in ("self", "cls")):  # what a function of its own returns
                return [x for r in ast.walk(defs[n]) if isinstance(r, ast.Return) for x in kind(r.value)]
            if n in ("dumps", "loads", "str", "bytes", "bytearray", "deepcopy", "dict", "list", "tuple"):
                return [x for a in e.args[:1] + [k.value for k in e.keywords if n == "dict"] for x in kind(a)] or ["built"]
            if n in ("encode", "decode", "strip", "format", "replace", "lower", "upper", "copy", "get", "items", "values", "keys", "join") and isinstance(f, ast.Attribute):
                return kind(f.value) + [x for a in e.args for x in kind(a)]
            return [None]
        if isinstance(e, (ast.Subscript, ast.Attribute, ast.Name)) and argued(e):
            return ["argv"]
        if isinstance(e, ast.Attribute) and uses(e, "stdin"):
            return ["stdin"]
        if isinstance(e, ast.Subscript):
            return kind(e.value)
        if not isinstance(e, ast.Name) or e.id in changed:  # a value it reads from elsewhere, or one it changes in place
            return [None]
        found = []
        for how, node, at in binds.get(e.id, ()):
            given = [node.value] if how == "assign" else [node.iter] if how == "loop" else passed(node, at, e.id) if how == "param" else None
            found += opened(node.context_expr) if how == "with" else [None] if given is None else [x for g in given for x in kind(g)]
        return found or [None]

    by_name: dict = {}  # where each name's values come from, read once a program (a name met again while it is read adds nothing)

    def sources(e) -> set:  # where a value comes from: each environment variable it reads ("?" for one it cannot name), "argv"
        found, inner = set(), list(ast.walk(e)) if isinstance(e, ast.AST) else []
        for n in inner:
            got = n.slice if isinstance(n, ast.Subscript) and named(n.value) == "environ" else n.args[0] if isinstance(n, ast.Call) and n.args and (
                named(n.func) == "getenv" or named(n.func) == "get" and named(getattr(n.func, "value", None)) == "environ") else None
            found |= {got.value if isinstance(got, ast.Constant) else "?"} if got is not None else set()
            found |= {"argv"} if named(n) == "argv" or isinstance(n, ast.Attribute) and getattr(n.value, "id", None) in parsed else set()
            if isinstance(n, ast.Name) and n.id not in by_name:
                by_name[n.id] = set()
                by_name[n.id] = set().union(*[sources(g) for how, node, at in binds.get(n.id, ()) for g in (
                    [node.value] if how == "assign" else [node.iter] if how == "loop" else passed(node, at, n.id) if how == "param" else []) if isinstance(g, ast.AST)], set())
            found |= by_name.get(n.id, set()) if isinstance(n, ast.Name) else set()
        return found | ({"?"} if not found and any(named(n) in ("environ", "getenv") for n in inner) else set())

    def start(e, depth=0) -> tuple:  # the text an address spells before anything it fills in, and whether that is all of it
        whole = _constant(e, binds, changed)
        if isinstance(whole, str):
            return whole, True
        if isinstance(e, ast.Call) and named(e.func) == "format" or isinstance(e, ast.BinOp) and isinstance(e.op, ast.Mod):  # "{}".format(), "%s" %
            spelled = _constant(getattr(e.func, "value", None) if isinstance(e, ast.Call) else e.left, binds, changed)
            return (re.split(r"[{%]", spelled)[0] if isinstance(spelled, str) else ""), False
        parts, out = e.values if isinstance(e, ast.JoinedStr) else [e.left, e.right] if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add) else [], ""
        for p in parts if depth < 8 else ():
            got, whole = start(p.value if isinstance(p, ast.FormattedValue) and p.conversion == -1 and p.format_spec is None else p, depth + 1)
            out += got
            if not whole:
                return out, False
        return out, bool(parts) and depth < 8

    aimed_at: dict = {}  # where each name's address comes from, read once a program

    def targets(e) -> set:  # where an address comes from, as sources() reads it, but none from one it spells for another host
        if _away(*start(e)):
            return set()
        if isinstance(e, (ast.List, ast.Tuple, ast.Set, ast.IfExp)):
            return set().union(*[targets(x) for x in ([e.body, e.orelse] if isinstance(e, ast.IfExp) else e.elts)], set())
        if not isinstance(e, ast.Name) or e.id in changed or e.id not in binds:
            return sources(e)
        if e.id not in aimed_at:
            aimed_at[e.id] = set()
            aimed_at[e.id] = set().union(*[targets(g) for how, node, at in binds[e.id] for g in (
                [node.value] if how == "assign" else [node.iter] if how == "loop" else passed(node, at, e.id) if how == "param" else []) if isinstance(g, ast.AST)], set())
        return aimed_at[e.id]

    def aims(node, f, n, spots) -> set:  # where a write's address comes from: its URL, host or base URL, or the connection it is made on
        made = f.value if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Call) else next((b.value for how, b, _ in binds.get(
            getattr(getattr(f, "value", None), "id", None), ()) if how == "assign" and isinstance(b.value, ast.Call)), None)
        joined = made is not None and named(made.func) in ("HTTPConnection", "HTTPSConnection", "HTTPConnectionPool", "HTTPSConnectionPool")
        given = [] if joined else [k.value for k in node.keywords if k.arg in ("url", "base_url", "host")] + (  # a connection's path names no host
            node.args[spots[0] + 1:spots[0] + 2] if spots else [] if n in ("send", "sendall", "endheaders") else node.args[:1])
        return set().union(*[targets(x) for x in given + (list(made.args) + [k.value for k in made.keywords] if made is not None else [])], set())

    def handed_line(e, q=str) -> str | None:  # a line a program hands a shell (q=shlex.quote: a word of a client it starts), a value it
        if text_of(kind(e)) is not None:  # cannot read standing as a word the shell fills in
            return q(text_of(kind(e)))
        parts = e.values if isinstance(e, ast.JoinedStr) else [e.left, e.right] if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add) else None
        spelled = [q(str(p.value)) if isinstance(p, ast.Constant) else handed_line(p.value if isinstance(p, ast.FormattedValue) else p, q) or (
            "$ENV_TARGET" if sources(p) else "$UNREAD") for p in parts or ()]
        return "".join(spelled) if parts else None

    low = any(named(n) in ("HTTPConnection", "HTTPSConnection", "putrequest", "socket", "create_connection") for n in nodes)  # sends by hand
    modules = {a.asname or a.name.split(".")[0] for n in nodes if isinstance(n, ast.Import) for a in n.names}  # os.open() opens a file
    bodies, lines, wrote, marked, aimed = [], [], False, False, []
    for node in nodes:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Attribute) and t.attr in BODY_KEYS for t in node.targets):
            bodies, wrote = bodies + kind(node.value), True  # request.data = ...
        elif isinstance(node, (ast.List, ast.Tuple)) and node.elts and isinstance(node.elts[0], ast.Constant) and os.path.basename(
                str(node.elts[0].value)) in sends.WEB:  # a client it starts: its words, each one it builds read as a body is
            spelled = [kind(x) for x in node.elts]
            lines.append(" ".join(handed_line(x, shlex.quote) or ("$ENV_TARGET" if sources(x) else "$UNREAD") for x in node.elts))
            bodies, wrote = bodies + [x for k in spelled if text_of(k) is None for x in k], True
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.upper() in WRITE_METHODS and id(node) in configured
              or isinstance(node, ast.Attribute) and node.attr in WRITE_METHODS):  # a write method set where no write found here takes it
            marked = True
        elif isinstance(node, ast.Call) and named(node.func) not in LOGGED:
            f, n = node.func, named(node.func)
            attr = isinstance(f, ast.Attribute)
            mine = n in defs and (not attr or named(f.value) in ("self", "cls"))  # a function of the program's own is read where it writes
            given = [] if mine else [k.value for k in node.keywords if k.arg in BODY_KEYS]
            spots = [] if mine else [i for i, a in enumerate(node.args) if str(_constant(a, binds, changed)).upper() in WRITE_METHODS]
            request = n in ("request", "Request", "putrequest", "build_request", "stream", "urlopen")
            if not mine:  # a library's request call
                given += (node.args[1:2] if n in ("urlopen", "Request") or (attr and n == "open" and getattr(f.value, "id", None) not in modules)
                          else node.args[1:3] if attr and n in ("post", "put", "patch")
                          else node.args[spots[0] + 2:spots[0] + 3] if n == "request" and spots else node.args[:1] if attr and n in (
                              "send", "sendall", "endheaders") and low else [])
            if n in SHELLED and node.args and not isinstance(node.args[0], (ast.List, ast.Tuple)) and (attr or n not in binds and n not in defs):
                handed = handed_line(node.args[0])  # a line it hands a shell, judged as on the line; one it cannot spell that starts a client waits
                lines += [handed] if handed is not None else []
                bodies += [None] if handed is None and any(isinstance(k, tuple) and k[0] == "text" and CLIENT_LINE.match(k[1]) for k in kind(node.args[0])) else []
            if given or spots and (request or len(node.args) + len(node.keywords) > 1) or (attr and n in ("post", "put", "patch", "delete")) or any(
                    k.arg == "method" and str(_constant(k.value, binds, changed)).upper() in WRITE_METHODS for k in node.keywords):
                handed = [x for g in given for x in kind(g)] + ([None] if spots and not given and not request else [])  # a write method a call it
                wrote, bodies, aimed = True, bodies + handed, aimed + [(handed, aims(node, f, n, spots))]  # does not know takes waits
    return bodies + ([None] if marked and not wrote else []), lines, [(k, s) for k, s in aimed if s and k]


def _js_scan(text: str, i: int, stops: str) -> int:
    """Where a JavaScript expression that starts at i ends: at a character of `stops` outside strings and brackets, at a
    bracket it did not open, or, when `stops` holds one, at a line's end where no operator carries the expression on."""
    depth = 0
    while i < len(text):
        c = text[i]
        if c in "'\"`":
            found = PROGRAM_STRINGS.match(text, i)
            i = found.end() if found else len(text)
            continue
        if depth == 0 and (c in ")]}" or c in stops and (c != "\n" or not (
                re.search(r"[-+*/%&|^<>=?:,.(]\s*$", text[max(0, i - 80):i]) or re.match(r"\s*[-+*/%&|^<>=?:.]", text[i + 1:i + 80])))):
            return i
        depth += (c in "([{") - (c in ")]}")
        i += 1
    return i


def _js_expr(text: str, i: int) -> str:
    return text[i:_js_scan(text, i, ",;\n")].strip()


def _js_parts(expr: str, sep: str) -> list:
    """A JavaScript expression's parts at each `sep` outside strings and brackets."""
    out, i = [], 0
    while True:
        j = _js_scan(expr, i, sep)
        out.append(expr[i:j].strip())
        if j >= len(expr) or expr[j] != sep:
            return out
        i = j + 1


def _js_props(expr: str) -> dict | None:
    """An object literal's properties as {key: its value's expression}, a shorthand name being its own value; None for
    one with a spread, a computed key or a method, whose contents the guard cannot read."""
    props = {}
    for item in filter(str.strip, _js_parts(expr[1:-1], ",")):
        found = re.match(r"""\s*(['"]?)([\w$/.-]+)\1\s*(:)?""", item)
        if not found or item.strip().startswith("...") or (not found[3] and item[found.end():].strip()):
            return None
        props[found[2]] = item[found.end():].strip() if found[3] else found[2]
    return props


def _js_called(name: str, text: str) -> list:
    """For each function a JavaScript program defines with `name` among its parameters: (its parameters, the arguments
    each call of it hands over), a definition's own name being no call. The program's functions are found once a call."""
    known = _CALL.setdefault("jsf", {})
    if id(text) not in known:  # each function's name, parameters and place
        known[id(text)] = [(next(m[g] for g in (1, 3, 5) if m[g]), [p.split("=")[0].strip() for p in next(m[g + 1] for g in (1, 3, 5) if m[g]).split(",")],
                            m.start(), m.end()) for m in JS_FUNCS.finditer(text)]
    return [(given, [_js_parts(text[c.end():_js_scan(text, c.end(), "")], ",") for c in re.finditer(rf"(?<![\w$]){re.escape(fn)}\s*\(", text)
                     if not start <= c.start() < end]) for fn, given, start, end in known[id(text)] if name in given]


def _js_values(name: str, text: str) -> list:
    """The expressions a JavaScript name stands for: what each declaration or assignment gives it, and for a function's
    parameter what each call hands it there; read once a call."""
    known = _CALL.setdefault("jsv", {})
    if (name, id(text)) not in known:
        found = [_js_expr(text, m.end()) for m in re.finditer(rf"(?<![\w$.]){re.escape(name)}\s*=(?![=>])", text)]
        known[(name, id(text))] = found + [args[given.index(name)] for given, calls in _js_called(name, text) for args in calls if len(args) > given.index(name)]
    return known[(name, id(text))]


def _js_pairs(method: str, params: str, text: str) -> list:
    """(method, params) for each request a JavaScript program builds: one pair for each call of the function both are
    parameters of (a helper's `initialize` call hands no tool name), else the two as written."""
    for given, calls in _js_called(method, text):
        if params in given:
            return [tuple(args[given.index(p)] if len(args) > given.index(p) else "" for p in (method, params)) for args in calls]
    return [(method, params)]


def _js_files(expr: str, text: str, depth: int = 0) -> list:
    """The file names a JavaScript expression gives: a literal, ARGV for one of its arguments, or None."""
    expr = expr.strip()
    if PROGRAM_STRINGS.fullmatch(expr) and not (expr[0] == "`" and "${" in expr) or expr == "0":
        return [_unquoted(expr) if expr != "0" else 0]
    if re.match(r"process\s*\.\s*argv\b", expr):
        return [ARGV]
    joined = re.fullmatch(r"path\s*\.\s*(?:join|resolve)\s*\(([\s\S]*)\)", expr)
    parts = [_js_files(p, text, depth + 1) for p in _js_parts(joined[1], ",")] if joined and depth < 6 else []
    if parts and all(len(p) == 1 and isinstance(p[0], str) for p in parts):
        return [os.path.join(*[p[0] for p in parts])]
    if re.fullmatch(r"[A-Za-z_$][\w$]*", expr) and depth < 6:
        return [f for v in _js_values(expr, text) for f in _js_files(v, text, depth + 1)] or [None]
    return [None]


def _js_kind(expr: str, text: str) -> list:
    """What a JavaScript expression hands over as a body, read as _py_bodies reads Python's, with ("call", name) for
    each tools/call it builds, its name read through the program's own names and the calls that hand its functions
    their parameters. Each expression is read once a program (`_js_bodies` starts the record); one met again while it
    is read is unknown."""
    seen = _CALL.setdefault("js", {})
    if expr not in seen:
        seen[expr] = [None]
        found = list(dict.fromkeys(_js_read(expr, text)))
        seen[expr] = found if len(found) <= KINDS else found[:KINDS] + [None]
    return seen[expr]


def _js_read(expr: str, text: str) -> list:
    e = re.sub(r"^(?:await|new)\s+", "", (expr or "").strip().rstrip(";").strip())
    while e[:1] == "(" and _js_scan(e, 1, "") == len(e) - 1:
        e = e[1:-1].strip()
    if not e or e in ("undefined", "null"):
        return []
    if PROGRAM_STRINGS.fullmatch(e):
        return [None] if e[0] == "`" and "${" in e else [("text", _unquoted(e))]
    parts = _js_parts(e, "+")
    if len(parts) > 1:
        return _joinings([_js_kind(p, text) for p in parts])
    inside = re.fullmatch(r"(?:JSON\s*\.\s*(?:stringify|parse)|Buffer\s*\.\s*from|String|new\s+TextEncoder\s*\(\s*\)\s*\.\s*encode)\s*\(([\s\S]*)\)", e) or (
        re.fullmatch(r"([\s\S]+?)\s*\.\s*(?:toString|trim|valueOf)\s*\(\s*\)", e))
    if inside:
        return _js_kind(_js_parts(inside[1], ",")[0], text)
    read = re.match(r"(?:(?:[\w$]+|require\s*\([^()]*\))\s*\.\s*)*(?:readFileSync|readFile|createReadStream)\s*\(", e)
    if read:
        return [("file", tuple(_js_files(_js_parts(e[read.end():_js_scan(e, read.end(), "")], ",")[0], text)))]
    if re.fullmatch(r"process\s*\.\s*stdin", e):
        return ["stdin"]
    if re.match(r"process\s*\.\s*argv\b", e):
        return ["argv"]
    if e[0] == "[" and e[-1] == "]":
        return [x for item in filter(None, _js_parts(e[1:-1], ",")) for x in _js_kind(item, text)] or ["built"]
    if re.fullmatch(r"[A-Za-z_$][\w$]*", e):  # a name: what it is given, unless the program changes it in place
        member = r"(?:\s*(?:\.\s*[\w$]+|\[[^\]]*\]))"
        changed = re.search(rf"(?<![\w$.]){re.escape(e)}(?:{member}+\s*[-+*/]?=(?!=)|{member}*\s*\.\s*(?:push|unshift|splice)\s*\(|\s*[-+]=)"
                            rf"|Object\s*\.\s*assign\s*\(\s*{re.escape(e)}\b", text)
        return [None] if changed else [x for v in _js_values(e, text) for x in _js_kind(v, text)] or [None]
    props = _js_props(e) if e[0] == "{" and e[-1] == "}" else None
    if props is None:
        return [None]
    out = ["built"]
    for method, given in _js_pairs(props["method"], props.get("params", ""), text) if "method" in props else ():
        methods = _js_kind(method, text)
        if not methods or any(not isinstance(m, tuple) or m[0] != "text" for m in methods):
            return [None]
        values = (_js_values(given, text) if re.fullmatch(r"[A-Za-z_$][\w$]*", given) else [given]) if "tools/call" in {m[1] for m in methods} else []
        shapes = [_js_props(v) if v[:1] == "{" and v[-1:] == "}" else None for v in values]
        tools = [n for p in shapes or [None] for n in (_js_kind(p["name"], text) if p and "name" in p else [None])] if values else []
        out += [("call", t[1]) if isinstance(t, tuple) and t[0] == "text" else None for t in tools]
    return out


def _js_sources(expr: str, text: str, depth: int = 0) -> set:
    """Where a JavaScript value comes from: each environment variable it reads (`process.env`; "?" for one it cannot
    name) and "argv" for the program's arguments, through its own names (round 3's ruling)."""
    seen = _CALL.setdefault("jss", {})
    if (expr, depth) not in seen:
        found = {a or b or "?" for a, b in re.findall(r"process\s*\.\s*env\b(?:\s*\.\s*([A-Za-z_]\w*)|\s*\[\s*['\"]([^'\"]+)['\"]\s*\])?", expr)}
        found |= {"argv"} if re.search(r"process\s*\.\s*argv\b", expr) else set()
        for name in set(re.findall(r"(?<![\w$.])[A-Za-z_$][\w$]*", PROGRAM_STRINGS.sub('""', expr))) if depth < 4 else ():
            found |= set().union(*[_js_sources(v, text, depth + 1) for v in _js_values(name, text) if v != expr], set())
        seen[(expr, depth)] = found
    return seen[(expr, depth)]


def _js_start(expr: str, text: str, depth: int = 0) -> tuple:
    """The text a JavaScript address spells before anything it fills in, and whether that is all of it: its strings and
    templates joined by +, to a template's first ${, through a name that stands for one value."""
    s, out = expr.strip(), ""
    while s:
        m = re.match(r"""(['"])((?:\\.|(?!\1)[^\\])*)\1|`((?:\\.|\$(?!\{)|[^`\\$])*)(`|\$\{)""", s)
        name = re.match(r"[A-Za-z_$][\w$]*(?![\w$.(\[])", s) if not m and depth < 4 else None
        values = _js_values(name[0], text) if name else []
        got, whole = (m[2] if m[1] else m[3], m[4] != "${") if m else _js_start(values[0], text, depth + 1) if len(values) == 1 else ("", False)
        out, s = out + got, s[(m or name).end():].lstrip() if whole else ""
        if not whole or not s or s[0] != "+":
            return out, whole and not s
        s = s[1:].lstrip()
    return out, False


def _js_targets(expr: str, text: str, depth: int = 0) -> set:
    """_js_sources for an address, but none from one that spells another host before anything it fills in."""
    if _away(*_js_start(expr, text)):
        return set()
    values = [v for v in _js_values(expr.strip(), text) if v != expr] if depth < 4 and re.fullmatch(r"\s*[A-Za-z_$][\w$]*\s*", expr) else []
    return set().union(*[_js_targets(v, text, depth + 1) for v in values]) if values else _js_sources(expr, text)


def _js_enclosing(masked: str, places: list) -> list:
    """For each place, in order, in a program's text with its strings and comments blanked: (where the innermost call's
    bracket opens, where the innermost object's opens), read in one pass."""
    stack, out, i = [], [], 0
    for at in places:
        while i < at:
            if masked[i] in "([{":
                stack.append(i)
            elif masked[i] in ")]}" and stack:
                stack.pop()
            i += 1
        out.append((next((s for s in reversed(stack) if masked[s] == "("), None), next((s for s in reversed(stack) if masked[s] == "{"), None)))
    return out


def _js_bodies(text: str) -> tuple:
    """(what each HTTP write in a JavaScript program hands over, the command lines it starts, and for each write whose
    address the environment or the program's arguments give, its bodies and where its address comes from), read as
    _py_bodies reads Python's: a request's body, data or json; what .write(), .end() or .send() hands a request; the body
    of a .post(), .put() or .patch(); what it pipes into a request; a client it runs. A write method no write found here
    takes waits."""
    _CALL.update(js={}, jss={}, jsv={}, jsf={})  # what this program's readers have read of it
    masked = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", lambda m: " " * len(m[0]), PROGRAM_STRINGS.sub(lambda m: m[0][:1] + " " * max(len(m[0]) - 2, 0) + m[0][-1:], text))
    streams = set(re.findall(r"([\w$]+)\s*=\s*(?:fs\s*\.\s*)?createWriteStream\s*\(", masked)) | {"process.stdout", "process.stderr", "console"}
    bodies, lines, wrote, aimed = [], [], False, []
    sites = list(JS_SITES.finditer(masked))
    around = dict(zip([m.start() for m in sites], _js_enclosing(masked, [m.start() for m in sites])))
    for m in sites:
        key, short, verb, post, pipe = m.groups()
        args = _js_parts(text[m.end():_js_scan(text, m.end(), "")], ",") if verb or post or pipe else []
        receiver = re.search(r"([\w$.]+)\s*$", masked[:m.start()])
        if (verb and receiver and receiver[1] in streams) or (pipe and args[0] in streams):
            continue
        wrote = True
        if pipe:
            source = re.search(r"(?:createReadStream\s*\(([^()]*)\)|process\s*\.\s*(stdin))\s*$", text[:m.start()])
            handed = [("file", tuple(_js_files(source[1], text)))] if source and source[1] else ["stdin"] if source else [None]
        else:
            handed = _js_kind(_js_expr(text, m.end()) if key else short or (args[0] if verb else args[1] if len(args) > 1 else ""), text)
        if key or short:  # its address: the call the options go to, or their url, host or baseURL
            paren, brace = around[m.start()]
            given = [a for a in _js_parts(text[paren + 1:_js_scan(text, paren + 1, "")], ",")[:1] if a[:1] != "{"] if paren is not None else []
            shape = _js_props(text[brace:_js_scan(text, brace + 1, "") + 1]) if brace is not None else None
            given += [shape[k] for k in ("url", "host", "hostname", "baseURL") if shape and k in shape]
        else:  # the request a write or a pipe goes to, as the program makes it, or a .post()'s address
            given = args[:1] if post else _js_values(receiver[1], text) if verb and receiver else _js_values(args[0], text) if pipe and args else []
        bodies, aimed = bodies + handed, aimed + [(handed, set().union(*[_js_targets(g, text) for g in given], set()))]
    for m in JS_RUNS.finditer(masked):  # a client it runs: a shell line, or a program and the array of its arguments
        args = _js_parts(text[m.end():_js_scan(text, m.end(), "")], ",")
        first = _js_kind(args[0], text)
        if len(first) != 1 or not isinstance(first[0], tuple) or first[0][0] != "text":
            bodies += [None] if CLIENT_LINE.match(args[0]) else []
            continue
        items = [_js_kind(x, text) for x in filter(None, _js_parts(args[1][1:-1], ","))] if len(args) > 1 and args[1][:1] == "[" else []
        spelled = [k[0][1] if len(k) == 1 and isinstance(k[0], tuple) and k[0][0] == "text" else "" for k in items]
        lines.append(first[0][1] if m[1] in ("exec", "execSync") else shlex.join([first[0][1], *spelled]))
        bodies += [x for k, s in zip(items, spelled) if not s for x in k]
        wrote = wrote or bool(CLIENT_LINE.match(first[0][1]))
    marked = re.search(r"""['"](?:POST|PUT|PATCH|DELETE)['"]""", text, re.I)
    return bodies + ([None] if marked and not wrote else []), lines, [(k, s) for k, s in aimed if s and k]


def _posted_bodies(files: list, head: str, where: str, path: str, args, feed: str, written: set, depth: int = 0, aimed: bool = False,
                   values: dict | None = None, bare: str | None = None) -> list:
    """Calls for what a program that names a local MCP endpoint hands over in its HTTP writes (rounds 1 and 3): each body
    it spells, reads from a file or its input, or takes from its arguments, read as curl's -d @file is; each client it
    starts, judged as on the line; a body the guard cannot read is an unknown call. One that only reads hands over none.
    `aimed`: the line hands the program the endpoint (in its arguments, a variable it sets, a file another command writes).
    A program that names none is judged by the bodies of each write whose address comes from a variable an earlier
    command exported, or from an argument the shell fills in (`values` and `bare`, the line's own), as curl to an address
    the shell fills in is (round 3's ruling)."""
    named, values = aimed or _names_mcp("\n".join(t for _, t in files), head), values or {}
    if not named and not re.search(r"\b(?:environ|getenv)\b|process\s*\.\s*env\b|\bargv\b|parse_args", "\n".join(t for _, t in files)):
        return []
    hit = lambda srcs: any(s == "argv" and any(_unfilled(w, bare) and not _away(re.split(r"[$`]", w)[0]) for w in args) or s != "argv" and (  # noqa: E731
        s not in values or any(_mcp_endpoint(v) == "mcp" for v in values[s])) for s in srcs)
    how = f"`{head}` posting a body it reads or builds to " + ("a local MCP server" if named else "an address the environment gives")
    calls, bodies, lines = [], [], []
    for _, text in files if named else [(f, t) for f, t in files if HTTP_HINT.search(t)]:  # a file with no request in it posts nothing
        try:
            found = _py_bodies(text) if head.startswith("python") else _js_bodies(text) if re.match(r"(?:node|nodejs|bun|deno|tsx|ts-node)$", head) else None
        except RecursionError:  # nested past what the reader follows: a body it cannot read
            found = ([None], [], [([None], {"?"})])
        found = found or (([None] if named and re.search(r"""['"](?:POST|PUT|PATCH|DELETE)['"]|\b(?:data|body|json)\s*[=:]""", text, re.I) else []), [], [])
        bodies, lines = bodies + (found[0] if named else [k for kinds, srcs in found[2] if hit(srcs) for k in kinds]), lines + found[1]
    readable = feed.strip() and UNREAD_INPUT not in feed
    for body in bodies:
        texts = [body[1]] if isinstance(body, tuple) and body[0] == "text" else [feed if readable else None] if body == "stdin" else [
            None if "$" in w or "`" in w else w for w in args if not w.startswith("-")] if body == "argv" else [] if body == "built" or isinstance(
            body, tuple) and body[0] in ("call", "file") else [None]
        for name in body[1] if isinstance(body, tuple) and body[0] == "file" else ():
            spots = [w for w in args if not w.startswith("-")] if name == ARGV else [name] if isinstance(name, str) else []
            found = [p for w in spots if "$" not in w and "`" not in w for p in (paths.real(os.path.join(f, _home(w))) for f in (
                [os.path.dirname(path)] if path else []) + [where]) if os.path.isfile(p) and p not in written]
            texts += [feed if readable else None] if name in (0, "/dev/stdin") else [_code_of(p) or (None if os.path.getsize(p) else "") for p in dict.fromkeys(found)][:32] or [None]
        calls += [(body[1], None, how, where, path)] if isinstance(body, tuple) and body[0] == "call" else []
        calls += [c for t in texts for c in ([(None, None, how, where, path)] if t is None else [(x, a, how, where, path) for x, a in _rpc_calls(t)])]
    for line in lines if depth < 2 else []:
        inner: list = []
        try:
            parsed = _parse(line, where, feeds=inner)[0]
        except (Unreadable, ValueError):
            calls.append((None, None, how, where, path))
            continue
        calls += _mcp_calls(parsed, inner, written, line, "\n".join(f for f in inner if f.strip()), depth + 1)
    return calls


def _json_object(word: str) -> dict | None:
    try:
        value = json.loads(word)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _check_mcp(calls: list, command: str, config: dict, session: dict | None) -> str | None:
    """A call whose tool and arguments are read is judged as that tool's own call; one that may send and cannot be read
    exactly waits for the principal's code for this exact command and the programs it runs."""
    from synthesis import sends
    unsure, seen = [], set()
    for tool, given, how, where, path in calls:
        key = (tool, json.dumps(given, sort_keys=True, default=str), where)
        if key in seen:  # one call read twice (a client's two call sites) is judged once, so one code releases it
            continue
        seen.add(key)
        name = f"mcp__{LOCAL_MCP}__{tool}" if tool else ""
        if tool and given is not None:
            reason = _connector(name, given, config, where, session)
            if reason:
                return (f"This command calls `{tool}` on a local MCP server ({how}), judged as that tool's own call: "
                        + reason.replace("make this identical call again", "run the identical command again"))
        elif not tool or _sends(name, {}, config):
            unsure.append((tool, how, where, path))
    if not unsure:
        return None
    tools, dirs = sorted({t or "a tool whose name the guard cannot read" for t, _, _, _ in unsure}), sorted({w for _, _, w, _ in unsure})
    subject = {"command": command, "runs_in": dirs, "tools": tools,
               "programs": sorted((p, _CALL["ran"].get(os.path.realpath(p), "")) for _, _, _, p in unsure if p)}
    summary = f"local MCP {', '.join(tools)} (runs in {', '.join(dirs)}): {command[:160]}"
    with approvals.alone():
        if approvals.consume("send", subject, session):
            sends.log(sends.channel(tools[0], {}), "shell", summary, "approval", session)
            if any(not t or CALENDAR_WRITE.search(t) for t, _, _, _ in unsure):  # what it gives guests to cannot be said (A59)
                _after(lambda: _note_guests([{}]))
            return None
        code = approvals.request("send", subject, summary)
    return (f"This command calls {', '.join(tools)} on a local MCP server ({'; '.join(dict.fromkeys(h for _, h, _, _ in unsure))}), "
            "and the guard cannot read exactly what it sends, so it waits as a send does. Show the principal the exact command "
            f"and what it sends, and ask them to type {approvals.how(code)}. Then run the identical command again; a changed "
            "program needs a new code.")


def _sender_runs(words: list, where: str) -> list:
    """The messages sender's run a command makes, as its program is resolved for the write rules (an interpreter's file or
    module, a script run by its path, each through its links): its real file, its arguments and its real folder; [] when
    the program is anything else (round 4, #6: `cat`, `grep` or `git diff` of the sender's file filed a ticket)."""
    head = os.path.basename(words[0])
    if SCRIPT.match(head) and head.startswith("python"):
        kind, at, name = _program(words)
        module = words[at:at + 1] == ["-m"]
        program = (_module_file(name, "" if _isolated(words) else os.path.realpath(where)) if module else name) if kind == "file" else ""
        args = words[at + 1 + module:]
    else:
        program, args = (words[0], words[1:]) if "/" in words[0] else ("", [])
    real = os.path.realpath(os.path.join(where, os.path.expanduser(program))) if program else ""
    shown = [os.path.expanduser(w) if w.startswith("~") else w for w in (words[1:] if SCRIPT.match(head) and head.startswith("python") else words)]
    return [{"program": real, "argv": [os.path.expanduser(a) if a.startswith("~") else a for a in args],
             "cwd": os.path.realpath(where), "line": " ".join(shown)}] if os.path.basename(real) == "messages_send.py" else []


@_entry
def check_outgoing(command: str, config: dict, cwd: str, session: dict | None = None) -> str | None:
    """A shell command that posts words to people waits for the principal's code, as a connector send does. The
    register scan reads the message the command sends (its text words and any body file), not file names or URLs
    (2026-10-13: a scratch file's name tripped a rule). `synthesis sends open` and `batch` only file a request, which the
    hook grants and applies on the principal's code (the guard's sandbox, design 2.3), so they run with no hold; no shell
    post is a batch's entry (the local messages sender asks check_send itself)."""
    import hashlib
    from synthesis import sends
    posts, writes = [], []
    try:  # files this command writes, so a body file it rewrites before posting is not read stale (2026-10-13)
        _commands(command, cwd, writes=writes)
    except (Unreadable, StopIteration, IndexError):
        pass
    feeds: list = []
    commands, readable = _parse(command, cwd, feeds=feeds)
    written = {paths.real(os.path.join(w, os.path.expanduser(t))) for t, w in writes} | {
        paths.real(os.path.join(where, t)) for words, where in commands if os.path.basename(words[0]) in COPIERS | {"tee"}
        for t in (words[-1:] if os.path.basename(words[0]) in COPIERS else words[1:])}
    found = _acts_in_line(command, cwd, written, "\n".join(f for f in feeds if f.strip()), (commands, feeds, readable))  # keys, clicks, apps
    acts = [a[1] for _, _, a in found]
    posts += [(a[0], a[2], where) for _, where, a in found]
    for words, where in commands:
        _CALL.setdefault("senders", []).extend(_sender_runs(words, where))  # check() files a ticket for each
        if any(words == w and where == h for w, h, _ in found):
            continue
        chan = sends.command_send(words, where, config)
        if chan:
            text, problem = sends.message_text(words, where, written)
            if problem:
                return f"This command posts to {chan}, but {problem}. Put the text in the command or a readable file."
            posts.append((chan, text, where))
    found_calls = _mcp_calls(commands, feeds, written, command, "\n".join(f for f in feeds if f.strip()))  # `U=…; curl "$U"` read whole
    reason = _check_mcp(found_calls, command, config, session)  # 5.24.0
    if reason:
        return reason
    if not posts:
        return None
    text, chans = "\n\n".join(t for _, t, _ in posts), sorted({c for c, _, _ in posts})
    problems = message_problems("Bash", {"message_text": text}, config, set(chans), session)
    if problems:
        return "This command posts a message that can't go out as written: " + "; ".join(problems[:6]) + "."
    dirs = sorted({w for _, _, w in posts})  # where it runs, after its own cd: a re-run elsewhere is the same send
    summary = f"{', '.join(chans)} (runs in {', '.join(dirs)}): {command[:160]}"
    subject = {"command": command, "runs_in": dirs, "message": hashlib.sha256(text.encode("utf-8")).hexdigest()}
    timed = _time_without_calendar([text], config, session) if set(chans) & set(PERSON) else None  # a text or a mail from the shell is a message to a person
    if timed and timed.startswith("fresh_calendar"):
        return timed
    with approvals.alone():  # the code that lets it go spends the other before an identical command is judged
        if timed is not None and approvals.consume("send-time", subject, session):
            _void("send", subject)
            [_logged(c, "shell", summary, "approval", session) for c in chans]
            return None
        if timed:
            code = approvals.request("send-time", subject, f"a time in its words and no calendar read: {summary[:120]}")
            return timed.replace("make this identical call", "run the identical command").replace("{code}", approvals.how(code))
        if all(sends.covered(c, [text], _project(session), config) for c in chans):
            marks = [sends.log(c, "shell", summary, "window", session) for c in chans]  # counted at once, under the lock
            _after(lambda: [sends.settle(m) for m in marks], lambda: [sends.undo(m) for m in marks])
            if timed is not None:
                _void("send-time", subject)
            return None
        if approvals.consume("send", subject, session):
            [_logged(c, "shell", summary, "approval", session) for c in chans]
            if timed is not None:
                _void("send-time", subject)
            return None
        code = approvals.request("send", subject, summary)
    lead = (f"This command {'; '.join(dict.fromkeys(acts))}; it runs in {', '.join(dirs)}. A key, a click or code run in another "
            "app can send a message in the principal's name, and the guard cannot see which app or box it reaches"
            if chans == ["desktop"] else f"This command posts to {', '.join(chans)} on the principal's behalf; it runs in "
            f"{', '.join(dirs)}" + (f". It also {'; '.join(dict.fromkeys(acts))}" if "desktop" in chans else ""))
    return (f"{lead}. Show them the exact command and its message and ask them to type {approvals.how(code)}. Then run the "
            "identical command again from any directory: the approval binds where it runs, not where the shell started.")


# --- a git command and the programs its configuration names (5.24.0) ----------------------------------------------------
# `git status`, a read, runs the program a repository's own core.fsmonitor names, and an agent may make the repository:
# the reviewer's wrote into the state folder (review of the runtime's carried scripts, 2026-11-15, problem D). A git
# command is judged as running each program the configuration it reads names, as if the line ran it where git does: the
# repository's own config (with the files it includes and its worktree's) and a file the line points git at, the line's
# own (-c, --config-env, GIT_CONFIG_COUNT, GIT_CONFIG_PARAMETERS), and the programs the line's environment gives git. A
# value the guard cannot read waits, and an alias counts only when it is the command run.
GIT_PROGRAMS = _Pattern(r"core\.(?:fsmonitor|hookspath|sshcommand|editor|pager|askpass|gitproxy|alternaterefscommand)|sequence\.editor"
                          r"|pager\..+|credential\.(?:.+\.)?helper|diff\.(?:external|.+\.(?:command|textconv))|filter\..+\.(?:clean|smudge|process)"
                          r"|merge\..+\.driver|gpg\.(?:.+\.)?program|gpg\.ssh\.defaultkeycommand|interactive\.difffilter|web\.browser"
                          r"|remote\..+\.(?:uploadpack|receivepack)|submodule\..+\.update|trailer\..+\.(?:command|cmd)"
                          r"|(?:difftool|mergetool|man|browser)\..+\.(?:cmd|path)|sendemail\.smtpserver|alias\..+")
GIT_PROGRAM_ENV = ("GIT_SSH_COMMAND", "GIT_SSH", "GIT_EDITOR", "GIT_SEQUENCE_EDITOR", "GIT_PAGER", "GIT_EXTERNAL_DIFF", "GIT_ASKPASS",
                   "SSH_ASKPASS", "GIT_PROXY_COMMAND")
GIT_DEPTH = [0]  # how deep one call follows a program a git command's configuration names that itself runs git


def _git_config(path: str, depth: int = 0) -> list:
    """(key, value) for each entry of a git config file and the files it includes, as git reads them; none for a file
    that is not there or no regular file (a FIFO would stop git, not the guard); an include of no value, None, after a
    file longer than the guard reads, since git reads the rest (review round 1 of H13, F5)."""
    found = _regular(path, 1 << 20) if depth <= 10 else None
    lines, section, entries, i = (found[0].decode("utf-8", "replace").replace("\r\n", "\n").split("\n") if found else []), "", [], 0
    while i < len(lines):
        line, i = lines[i], i + 1
        while line.rstrip().endswith("\\") and i < len(lines):  # a value continued on the next line
            line, i = line.rstrip()[:-1] + lines[i], i + 1
        head = re.match(r'\s*\[\s*([\w.-]+)(?:\s+"((?:[^"\\]|\\.)*)")?\s*\]\s*(.*)$', line)
        if head:
            section, line = head[1].lower() + ("." + re.sub(r"\\(.)", r"\1", head[2]) if head[2] is not None else ""), head[3]
        entry = re.match(r"\s*([A-Za-z][\w-]*)\s*(?:=\s*(.*))?$", line)
        if not entry or not section:
            continue
        out, quoted, raw, j = [], False, entry[2] or "", 0
        while j < len(raw) and (quoted or raw[j] not in "#;"):
            out.append({"n": "\n", "t": "\t", "b": "\b"}.get(raw[j + 1], raw[j + 1]) if raw[j] == "\\" and j + 1 < len(raw) else "" if raw[j] == '"' else raw[j])
            quoted, j = quoted != (raw[j] == '"'), j + 1 + (raw[j] == "\\" and j + 1 < len(raw))
        key, value = f"{section}.{entry[1].lower()}", "".join(out).strip() if entry[2] is not None else "true"
        entries.append((key, value))
        if re.fullmatch(r"include(?:if\..+)?\.path", key) and value:
            entries += _git_config(os.path.join(os.path.dirname(path), os.path.expanduser(value)), depth + 1)
    return entries + [("include.path", None)] * bool(found and found[1].st_size > len(found[0]))


def _git_scopes(cwd: str, look, gitdir: str | None = None, deep: bool = False) -> tuple:
    """(the user's entries: the system file, the global and XDG files or the one GIT_CONFIG_GLOBAL names, with what they
    include; the repository's own: its config and its worktree's; each submodule's own when `deep`; git dir; top; common
    dir) for the repository holding cwd, as git reads them (review round 1, S1 and S3). `look` reads a variable from the
    line, else from this process's environment."""
    home = look("HOME") or os.path.expanduser("~")
    system = [] if look("GIT_CONFIG_NOSYSTEM").lower() in ("1", "true", "yes", "on") else [look("GIT_CONFIG_SYSTEM")] if look(
        "GIT_CONFIG_SYSTEM") else list(SYSTEM_GITCONFIG)
    mine = [look("GIT_CONFIG_GLOBAL")] if look("GIT_CONFIG_GLOBAL") else [os.path.join(home, ".gitconfig"), os.path.join(
        look("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "git", "config")]
    user = [e for f in system + mine + [look("GIT_CONFIG")][:bool(look("GIT_CONFIG"))] for e in _git_config(os.path.join(cwd, os.path.expanduser(f)))]
    top, here = cwd, cwd
    while not gitdir and here:
        dot = os.path.join(here, ".git")
        if os.path.isdir(dot) or os.path.isfile(dot):
            given = re.match(r"gitdir:\s*(.+)", (_code_of(dot) if os.path.isfile(dot) else "").strip())
            gitdir, top = (os.path.join(here, given[1].strip()) if given else dot) if os.path.isfile(dot) else dot, here
        here = "" if os.path.dirname(here) == here else os.path.dirname(here)
    common = os.path.join(gitdir, _code_of(os.path.join(gitdir, "commondir")).strip() or ".") if gitdir else ""
    local = _git_config(os.path.join(common, "config")) + _git_config(os.path.join(gitdir, "config.worktree")) if gitdir else []
    mods = os.path.join(common, "modules") if deep and common else ""
    found = [os.path.join(mods, n) for n in (sorted(os.listdir(mods)) if mods and os.path.isdir(mods) else [])]  # a submodule's git dir,
    found += [os.path.join(f, "modules", n) for f in found if os.path.isdir(os.path.join(f, "modules")) for n in sorted(os.listdir(os.path.join(f, "modules")))]
    subs = [_git_config(os.path.join(f, "config")) for f in found[:16]]  # and one nested in it
    return user, local, subs, gitdir, top, common


NO_FILE = {"HOME": ("/", os.devnull), "GIT_CONFIG_GLOBAL": (os.devnull, ""), "GIT_CONFIG_SYSTEM": (os.devnull, "")}  # what git reads
# for one the line sets empty, and for one it unsets: with HOME empty, /.gitconfig; with it unset, or a file variable empty, no file


def _git_line(words: list, where: str, given: dict) -> tuple:
    """(the configuration a git command's own line gives it, as git reads it: GIT_CONFIG_COUNT's entries, then
    GIT_CONFIG_PARAMETERS', then -c and --config-env in their order, each include followed, a value it cannot read None;
    the includes it cannot read; the folder it runs in; its git dir; its exec path; where its subcommand stands; a reader
    of a variable) for the variables the line gives it (`given`, None for one it unsets)."""
    env = {k: v for k, v in given.items() if k.startswith(("GIT_", "SSH_", "XDG_")) or k == "HOME"}
    look = lambda name: (env[name] or NO_FILE.get(name, ("", ""))[env[name] is None]) if name in env else os.environ.get(name, "")  # noqa: E731
    own, cwd, gitdir, exec_path, i = [], where, env.get("GIT_DIR"), env.get("GIT_EXEC_PATH"), 1
    while i < len(words) and words[i].startswith("-"):
        word, after = words[i], (words[i + 1] if i + 1 < len(words) else "")
        key, eq, value = word.partition("=")
        if word == "-C":
            cwd = os.path.normpath(os.path.join(cwd, _home(after)))
        elif word == "-c":
            own.append((after.split("=", 1)[0].lower(), after.split("=", 1)[1] if "=" in after else "true"))
        elif key == "--config-env":  # a value the line's variable gives; one the guard cannot read is None
            name, _, var = (value if eq else after).partition("=")
            own.append((name.lower(), next((v for v in [given.get(var, os.environ.get(var))] if v is not None and not re.search(r"[$`]", v)), None)))
        elif key == "--git-dir":
            gitdir = value if eq else after
        elif key == "--exec-path" and eq:
            exec_path = value
        i += 2 if word in GIT_VALUE_OPTIONS else 1
    count = re.fullmatch(r"[ \t\n\v\f\r]*\+?([0-9]+)", env.get("GIT_CONFIG_COUNT") or "0")  # as git's strtoul reads it; git refuses any other
    entries = [((env[f"GIT_CONFIG_KEY_{n}"] or "").lower(), env.get(f"GIT_CONFIG_VALUE_{n}")) for n in itertools.takewhile(  # and stops
        lambda n: f"GIT_CONFIG_KEY_{n}" in env, range(int(count[1]) if count and int(count[1]) < 1 << 31 else 0))]  # at a key not given
    entries += [("GIT_CONFIG_COUNT", None)] * bool(re.search(r"[$`]", env.get("GIT_CONFIG_COUNT") or ""))  # a count it cannot read
    try:
        entries += [(p.split("=", 1)[0].lower(), p.split("=", 1)[1] if "=" in p else "true") for p in shlex.split(env.get("GIT_CONFIG_PARAMETERS") or "")]
    except ValueError:
        entries.append(("GIT_CONFIG_PARAMETERS", None))
    entries += own  # the line's -c and --config-env join GIT_CONFIG_PARAMETERS last, so git reads them last
    entries = [e for k, v in entries for e in [(k, v)] + (_git_config(os.path.join(cwd, os.path.expanduser(v)))
                                                          if v and re.fullmatch(r"include(?:if\..+)?\.path", k) else [])]  # followed as in a file
    unread = [k for k, v in entries if v is None and re.fullmatch(r"include(?:if\..+)?\.path", k)]  # an include it cannot read whole
    return entries, unread, cwd, gitdir, exec_path, i, look


def _own_command(name, given=None) -> bool:
    """Whether git runs a command of its own under this name, never an alias of it: one of its built-ins, or a program of
    its own GIT_COMMANDS names (git-lfs) where it is on the PATH git gets, the one the line gives it if any, the system's
    default if the line unsets it (review round 1 of H13, F3: where it is not, git runs an alias named lfs)."""
    path = (given or {}).get("PATH", os.environ.get("PATH", ""))
    return name in GIT_COMMANDS and (name != "lfs" or any(os.access(os.path.join(os.path.expanduser(d), "git-lfs"), os.X_OK)
                                                          for d in ("/usr/bin:/bin" if path is None else path).split(os.pathsep) if d))


def _git_programs(words: list, where: str, line: str) -> list:
    """(what names it, the command line git runs, the folder it runs in, "repo" when the repository's own config or a
    submodule's names it, else "user") for each program the configuration a git command reads names; the command line
    is None for a value the guard cannot read. Hooks count only for a command that runs them, a credential helper or an
    SSH command only for one that reaches a remote, an alias only for a name git runs no command of its own under, and
    synthesis's own installed git-hooks folder never."""
    given = {m[1]: m[3].strip("'\"") for m in ASSIGNED.finditer(_own_text(line))}  # every variable the line sets (--config-env names any)
    env = {k: v for k, v in given.items() if k.startswith(("GIT_", "SSH_", "XDG_")) or k == "HOME"}
    entries, unread, cwd, gitdir, exec_path, i, look = _git_line(words, where, given)
    sub, builtin = (words[i].lower() if i < len(words) else ""), i < len(words) and _own_command(words[i], given)
    user, local, subs, gitdir, top, common = _git_scopes(cwd, look, os.path.normpath(os.path.join(cwd, _home(gitdir))) if gitdir else None,
                                                         sub not in GIT_QUIET)
    found, own = [(f"the file {k} names, which the guard cannot read", None, top, "user") for k in unread], os.path.realpath(
        str(paths.home() / "git-hooks"))
    for scoped in [[(k, v, "user") for k, v in user] + [(k, v, "repo") for k, v in local] + [(k, v, "user") for k, v in entries]] + [
            [(k, v, "repo") for k, v in s] for s in subs]:
        last: dict = {}
        for key, value, scope in scoped:  # the value git uses: the last one read, all of a helper list since it was emptied
            last[key] = ([*last.get(key, []), (value, scope)] if value != "" else []) if re.fullmatch(r"credential\.(?:.+\.)?helper", key) else [(value, scope)]
        for key, values in last.items():
            if not GIT_PROGRAMS.fullmatch(key) or (key.startswith("alias.") and (key[6:] != sub or builtin)) or (
                    GIT_REMOTE_KEYS.fullmatch(key) and sub not in GIT_NET):
                continue
            for value, scope in values:
                low = (value or "").strip().lower()
                if value is not None and ((key in ("core.fsmonitor", "web.browser") or key.startswith("pager.")) and low in BOOLEAN_WORDS
                                          or key == "core.hookspath" or not value.strip()
                                          or (key.startswith(("submodule.", "sendemail.")) and not value.startswith(("!", "/")))):
                    continue
                text = None if value is None else value[1:] if value.startswith("!") else (
                    f"git {value} {shlex.join(words[i + 1:])}" if key.startswith("alias.") else
                    shlex.quote(f"git-credential-{value}") if key.startswith("credential.") and "/" not in value.split()[0] else value)
                found.append((key, text, top, scope))
    hooked, chosen = _hook_names(sub), ""
    path_value, path_scope = next(((v, s) for k, v, s in reversed([(k, v, "user") for k, v in user] + [(k, v, "repo") for k, v in local]
                                                             + [(k, v, "user") for k, v in entries]) if k == "core.hookspath"), (None, "repo"))
    folder = os.path.join(top, _home(path_value)) if path_value else os.path.join(common, "hooks") if common else ""
    if hooked and folder and os.path.realpath(folder) != own:  # git runs the folder's hooks for this command
        chosen = folder
    elif hooked and folder:  # synthesis's own: its commit check runs the repository's own hooks after its checks
        for name in sorted(hooked & {"pre-commit", "pre-merge-commit", "commit-msg"}):
            for hook in (os.path.join(top, ".githooks", "pre-commit" if name == "pre-merge-commit" else name), os.path.join(common, "hooks", name)):
                found += [(f"the repository's own {name} hook, which the commit check runs", shlex.quote(hook), top, "repo")] if os.access(hook, os.X_OK) and os.path.isfile(hook) else []
    for name in sorted(hooked) if chosen else ():
        hook = os.path.join(chosen, name)
        found += [(f"core.hooksPath ({name})", shlex.quote(hook), top, path_scope)] if os.path.isfile(hook) and os.access(hook, os.X_OK) else []
    found += _receiving_hooks(words[i + 1:], local, top, look, own) if sub == "push" else []  # a push to a repository here
    found += [(var, shlex.quote(env[var]) if var == "GIT_SSH" else env[var], top, "user") for var in GIT_PROGRAM_ENV
              if env.get(var) and (sub in GIT_NET or var in ("GIT_EDITOR", "GIT_SEQUENCE_EDITOR", "GIT_PAGER", "GIT_EXTERNAL_DIFF"))]
    run = os.path.join(cwd, _home(exec_path), f"git-{sub}") if exec_path and sub else ""
    return found + ([("--exec-path", shlex.quote(run), top, "user")] if run and os.path.isfile(run) else [])


RECEIVE_HOOKS = ("pre-receive", "update", "post-receive", "post-update", "proc-receive", "push-to-checkout", "reference-transaction")


def _receiving_hooks(rest: list, local: list, top: str, look, own: str) -> list:
    """The hooks a push to a repository on this disk runs there (round 2): its own hooks folder, or the one its config or
    the user's names, unless that is synthesis's own installed folder, which holds none of these."""
    named = next((w for w in rest if not w.startswith("-")), "origin")
    url = next((v for k, v in reversed(local) if k in (f"remote.{named}.pushurl", f"remote.{named}.url")), named) or named
    if not url.startswith("file://") and (re.match(r"[\w+.-]+://", url) or re.match(r"[^/]*:", url)):
        return []  # another host
    path = os.path.join(top, _home(url[7:] if url.startswith("file://") else url))
    recv = path if os.path.isfile(os.path.join(path, "HEAD")) else os.path.join(path, ".git")
    if not os.path.isdir(recv):
        return []
    user, theirs, _, _, rtop, common = _git_scopes(path, look, recv)
    value = next((v for k, v in reversed(user + theirs) if k == "core.hookspath"), None)
    folder = os.path.join(rtop, _home(value)) if value else os.path.join(common, "hooks")
    return [] if os.path.realpath(folder) == own else [(f"the receiving repository's {n} hook", shlex.quote(os.path.join(folder, n)), rtop, "repo")
                                                      for n in RECEIVE_HOOKS if os.path.isfile(os.path.join(folder, n)) and os.access(os.path.join(folder, n), os.X_OK)]


def _hook_names(sub: str) -> set:
    """The hooks a git subcommand may run: none for a read, an index refresh's for status and diff, its own and those of
    any command that writes the index or a ref for the rest."""
    if sub in GIT_QUIET:
        return set()
    return {"post-index-change"} if sub in ("status", "diff", "ls-files") else set(GIT_HOOKS.get(sub, "").split()) | set(GIT_ANY_HOOKS.split())


BOOLEAN_WORDS = {"", "true", "false", "yes", "no", "on", "off", "1", "0", "keep"}
GIT_NET = frozenset({"fetch", "pull", "push", "clone", "ls-remote", "remote", "submodule", "archive", "fetch-pack", "send-pack"})
GIT_REMOTE_KEYS = _Pattern(r"credential\.(?:.+\.)?helper|core\.(?:sshcommand|askpass|gitproxy)|remote\..+\.(?:uploadpack|receivepack)")
GIT_QUIET = frozenset({"log", "show", "rev-parse", "blame", "grep", "describe", "cat-file", "shortlog", "rev-list", "ls-tree", "for-each-ref",
                       "show-ref", "merge-base", "name-rev", "count-objects", "config", "help", "version", "var", "check-ignore", "check-attr",
                       "reflog", "whatchanged", "diff-tree", "ls-remote", ""})  # they run no hook and reach no submodule
GIT_HOOKS = {"commit": "pre-commit prepare-commit-msg commit-msg post-commit post-rewrite", "merge": "pre-merge-commit prepare-commit-msg commit-msg post-merge",
             "pull": "pre-merge-commit prepare-commit-msg commit-msg post-merge pre-rebase post-rewrite post-checkout",
             "rebase": "pre-rebase post-rewrite post-checkout pre-commit prepare-commit-msg commit-msg post-commit",
             "cherry-pick": "pre-commit prepare-commit-msg commit-msg post-commit", "revert": "pre-commit prepare-commit-msg commit-msg post-commit",
             "am": "applypatch-msg pre-applypatch post-applypatch pre-commit prepare-commit-msg commit-msg post-commit", "checkout": "post-checkout",
             "switch": "post-checkout", "clone": "post-checkout", "worktree": "post-checkout", "bisect": "post-checkout", "push": "pre-push",
             "send-email": "sendemail-validate", "merge-ff": "post-merge"}
GIT_ANY_HOOKS = "post-index-change reference-transaction pre-auto-gc"
SYSTEM_GITCONFIG = ("/etc/gitconfig", "/opt/homebrew/etc/gitconfig", "/usr/local/etc/gitconfig",
                    "/Library/Developer/CommandLineTools/usr/share/git-core/gitconfig",
                    "/Applications/Xcode.app/Contents/Developer/usr/share/git-core/gitconfig")  # each git's own; all are read
GIT_SCANNERS = {"context_doctor.py": ("status",), "repo_state.py": ("status", "branch", "rev-parse", "rev-list"), "stray_lessons.py": ("diff", "log"),
                "pr_queue_scan.py": ("remote",), "sharing_scan.py": ("diff", "ls-files", "log"), "portfolio_review.py": ("log",)}


def _scanned_folders(words: list, where: str, config: dict | None = None) -> tuple:
    """(the folders a plugin script that runs git itself reaches, the subcommands it runs there): the context doctor's
    --project (the repository holding it) and each --root; the rituals' repo_state.py: the paths --workspace-root's
    .agents/repos.yaml declares (relative to it), and each repository one or two folders under --discover. The doctor
    run with neither reads roots of its own setting, which the guard does not read."""
    kind, at, given = _program(words)
    name = os.path.basename(given) if kind == "file" else ""
    if name not in GIT_SCANNERS:
        return [], ()
    flags, rest, folders = {}, words[at + 1:], []
    for k, word in enumerate(rest):
        key, eq, value = word.partition("=")
        if key in ("--project", "--root", "--workspace-root", "--discover", "--repo", "--repos-yaml", "--workspace", "--index"):
            flags.setdefault(key, []).append(value if eq else "".join(rest[k + 1:k + 2]))
        flags.setdefault(word, []) if word in ("--fetch", "--ff") else None
    folders += [os.path.join(where, _home(f)) for f in flags.get("--project", []) + flags.get("--root", []) + flags.get("--repo", []) if f]
    folders += [os.path.dirname(os.path.dirname(os.path.join(where, _home(f)))) for f in flags.get("--index", []) if f]  # projects/index.yaml
    folders += [os.path.join(where, _home(w)) for w in rest[:1] if name == "sharing_scan.py" and not w.startswith("-")]  # its repository
    home = os.environ.get("SYNTHESIS_WORKSPACES") or os.path.join(os.path.expanduser("~"), "workspaces")
    yamls = [os.path.join(where, _home(f)) for f in flags.get("--repos-yaml", [])] + [os.path.join(home, w, ".agents", "repos.yaml") for w in flags.get("--workspace", [])]
    if name in ("context_doctor.py", "portfolio_review.py") and not (flags.get("--project") or flags.get("--root") or flags.get("--index")):
        import glob  # the knowledge roots its own setting names, as the doctor reads them
        folders += [os.path.expanduser(str(r)) for r in (config or {}).get("knowledge_roots") or []] or sorted(glob.glob(os.path.join(os.path.expanduser("~"), "workspaces", "*", "ai-knowledge-*")))
    for space in flags.get("--workspace-root", []) + yamls:
        from synthesis.yamlish import load
        root = os.path.join(where, _home(space)) if not space.endswith(".yaml") else os.path.dirname(os.path.dirname(space))
        try:
            rows = (load(_code_of(space if space.endswith(".yaml") else os.path.join(root, ".agents", "repos.yaml"))) or {}).get("repos") or []
        except (ValueError, AttributeError):
            rows = []
        rows = [{"name": k, **(v if isinstance(v, dict) else {})} for k, v in rows.items()] if isinstance(rows, dict) else rows
        folders += [os.path.join(root, os.path.expanduser(str(r.get("path") or r.get("name")))) for r in rows if isinstance(r, dict)]
    for top in flags.get("--discover", []):
        import glob
        base = os.path.join(where, _home(top))
        folders += sorted({os.path.dirname(g) for depth in ("*", "*/*") for g in glob.glob(os.path.join(base, depth, ".git")) if os.path.isdir(g)})
    runs = GIT_SCANNERS[name] + (("fetch",) if "--fetch" in flags else ()) + (("merge-ff", "update-ref") if "--ff" in flags else ())  # a fast-forward makes no commit
    return folders[:64], runs


def check_git_programs(command: str, config: dict, cwd: str, session: dict | None = None) -> str | None:
    """A git command waits as each program its configuration names would, judged where git runs it (see above); a
    plugin script that runs git itself waits when a repository it reaches names a program of its own (round 1), from
    any copy, and its hold says how to read that repository with no code (A40)."""
    commands = _parse(command, cwd)[0] if re.search(r"(?<![\w.-])git(?![\w.-])|" + "|".join(n[:-3] for n in GIT_SCANNERS), command) else []
    found = [(what, text, folder, scope) for words, where in commands if words and os.path.basename(words[0]) == "git"
             for what, text, folder, scope in _git_programs(words, where, command)]
    reached = []
    for words, where in commands:
        folders, runs = _scanned_folders(words, where, config) if words and SCRIPT.match(os.path.basename(words[0])) else ([], ())
        for folder in folders:
            for what, text, top, scope in [p for run in runs for p in _git_programs(["git", "-C", folder, run], where, "")]:
                reached += [(top, what)] if scope == "repo" else []
                found += [] if scope == "repo" else [(what, text, top, scope)]
    if reached:
        subject = {"command": command, "runs_in": os.path.realpath(cwd), "repositories": sorted(set(reached))}
        if approvals.consume("protected-read", subject, session):
            return None
        code = approvals.request("protected-read", subject, f"a scanner reaches a repository whose config names a program: {command[:120]}")
        top, what = reached[0]
        return (f"This command runs a plugin script that runs git itself in the repositories it is handed, and {top}'s own "
                f"configuration names a program git would run there ({what}), whichever copy of the script runs git there. Show the "
                f"principal this exact command and ask them to type {approvals.how(code)}; then run the identical command again. To "
                "read that repository's files with no code, use cat, head or grep, which run no program.")
    for what, text, folder, scope in dict.fromkeys(found):
        if text is None or GIT_DEPTH[0] >= 2:
            subject = {"command": command, "runs_in": os.path.realpath(cwd), "git": what}
            if approvals.consume("protected-read", subject, session):
                return None
            code = approvals.request("protected-read", subject, f"a git command whose configuration names a program: {command[:120]}")
            return (f"This git command runs the program its configuration names in {what}, which the guard cannot read"
                    f"{' (nested past what it follows)' if text else ''}. Show the principal this exact command and ask them to "
                    f"type {approvals.how(code)}; then run the identical command again.")
        GIT_DEPTH[0] += 1
        try:
            reason = check("Bash", {"command": text}, config, cwd=folder, session=session)
        finally:
            GIT_DEPTH[0] -= 1
        if reason:
            return (f"This git command runs the program its configuration names in {what} (`{text[:120]}`, in {folder}), so it "
                    f"is judged as running it there. {reason}")
    return None


# --- a commit with the commit check turned off (H13, A43) ------------------------------------------------------------------
# The principal's rule: no commit skips the commit check (the pre-commit, pre-merge-commit and commit-msg hooks the user's
# core.hooksPath points at, synthesis's own installed folder) without their approval of that one commit; `git commit
# --no-verify` ran on real checkouts on 2026-10-06 and 2026-10-21. A git command that makes a commit with those hooks off
# waits for the code of exactly that command: by its own option, as git's parser reads it (commit's -n alone or in a
# bundle and --no-verify as git abbreviates it, merge's and pull's --no-verify; the last of each pair wins), or, for a
# commit, merge, pull or rebase, by a hooks folder its line gives git (-c, --config-env, GIT_CONFIG_COUNT and
# GIT_CONFIG_PARAMETERS, an include, or the files GIT_CONFIG_GLOBAL, HOME and env -i or -u select) other than the one git
# would use without them and other than synthesis's own; through an alias as git expands it, a shell alias with the words
# after it and the line's settings, git's dashed command from its exec path, and each reading of the line's variables.
# A word it cannot read waits where git reads its subcommand or a key, or an option when the line's text that feeds it
# spells a skip (a list of files spells none), as does a command the line builds as it runs that names git and a commit
# (review round 1). None waits that makes no commit (a dry run, a squash, a merge stopped before its commit or aborted, a
# pull that only fast-forwards or rebases by its own options); rebase's and am's --no-verify turn off no hook of the commit
# check, cherry-pick and revert take none, and push's skips a pre-push hook, which the commit check does not install. The
# hold names the same line without what turned the hooks off where it can rebuild it faithfully, else what to take out.
COMMIT_HOOKS = {"commit": "pre-commit and commit-msg", "merge": "pre-merge-commit and commit-msg", "pull": "pre-merge-commit and commit-msg",
                "rebase": "pre-commit and commit-msg"}  # the commit check's hooks each may run (rebase: for a commit it rewords)
GIT_TAKES = {"commit": ("FmcCtU", "Su", "author cleanup date file fixup inter-hunk-context message pathspec-from-file reedit-message "
                        "reuse-message squash template trailer unified"),
             "merge": ("FmsX", "S", "cleanup file into-name message strategy strategy-option"),
             "pull": ("osX", "Srj", "cleanup deepen depth negotiation-include negotiation-restrict negotiation-tip refmap server-option "
                      "shallow-exclude shallow-since strategy strategy-option upload-pack")}  # short options whose value may be the
# next word, short ones whose value is only ever joined, and long ones whose value may be the next word
SKIPS = {"commit": ({"n", "--no-veri", "--no-verif", "--no-verify"}, {"--veri", "--verif", "--verify", "--no-no-verify"}),
         "merge": ({"--no-verify"}, {"--verify"}), "pull": ({"--no-verify"}, {"--verify"})}  # (turn the hooks off, turn them back on)
MERGES = [({"--squash"}, {"--no-squash"}), ({"--no-commit"}, {"--commit"}), ({"--ff-only"}, {"--ff", "--no-ff"}),
          ({"--abort", "--quit"}, set())]  # what makes a merge make no commit, and what undoes it
NO_COMMIT = {"commit": [({"--dry-run"}, {"--no-dry-run"})], "merge": MERGES,
             "pull": MERGES + [({"r", "--rebase"}, {"--no-rebase"})]}  # each (makes no commit with them off, undoes that)
SPELLED = {"commit": r"(?<![\w-])(?:--no-veri(?:fy?)?|-[A-Za-z]*n[A-Za-z]*)(?![\w-])", "merge": r"(?<![\w-])--no-verify(?![\w-])",
           "pull": r"(?<![\w-])--no-verify(?![\w-])"}  # how an option that turns the hooks off may be spelled in a word's source
CONFIG_VARS = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM", "GIT_CONFIG", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS",
               "HOME", "XDG_CONFIG_HOME")  # what changes the configuration git reads


def _git_options(rest: list, takes: tuple) -> list:
    """(option, its joined value or None, its word's place, its letter's place in the word or None) for each option git's
    parser reads in a subcommand's words: a short one alone or in a bundle, where one that takes a value takes the rest of
    the bundle or, unless its value is only ever joined, the next word; a long one by its name, which takes the next word
    when it begins one of `takes`' long names and carries no `=`. `--` ends them. "$" stands for a word, a long option's
    name or a bundle's letter the guard cannot read (a variable, a substitution, what xargs hands): it may be any option."""
    after, joined, longs = takes
    found, at = [], 0
    while at < len(rest) and rest[at] not in ("--", "--end-of-options"):
        word, w, at = rest[at], at, at + 1
        name, eq, value = word.partition("=")
        if re.search(r"[$`]", name if word.startswith("--") else "" if word.startswith("-") else word):
            found.append(("$", None, w, None))
        elif word.startswith("--"):
            found.append((name, value if eq else None, w, None))
            at += bool(not eq and name[2:] and any(long.startswith(name[2:]) for long in longs.split()))
        elif word.startswith("-") and len(word) > 1:
            for k, c in enumerate(word[1:], 1):
                found.append(("$" if c in "$`" else c, word[k + 1:] if c in after + joined else None, w, k))
                if c in after + joined + "$`":
                    at += c in after and not word[k + 1:]
                    break
    return found


def _skip_flag(sub: str, rest: list) -> tuple:
    """(how the options that turn the commit check's hooks off are written, the cuts that take them out of the line,
    whether the options make no commit, each word the guard cannot read where git reads an option) for the words after a
    commit, merge or pull, read as git's parser reads them; no options or cuts when none turns the hooks off. A rebase a
    pull makes that may reword (interactive) may commit."""
    (on, off), pairs = SKIPS[sub], NO_COMMIT[sub]
    hits, skip, none, odd = [], False, [False] * len(pairs), []
    for key, value, w, k in _git_options(rest, GIT_TAKES[sub]):
        odd += [rest[w]] * (key == "$")
        hits += [(w, k)] if key in on else []
        skip = key in on or (skip and key not in off)
        none = [value not in ("false", "interactive", "i") if key in yes else False if key in no else was for was, (yes, no) in zip(none, pairs)]
    gone = {w: {k for v, k in hits if v == w} for w, _ in hits} if skip else {}
    return ([rest[w] if k is None or len(rest[w]) == 2 else f"-{rest[w][k]} in {rest[w]}" for w, k in dict.fromkeys(hits)] if skip else [],
            [((rest[w],), "" if None in ks or len(rest[w]) - len(ks) < 2 else "".join(c for j, c in enumerate(rest[w]) if j not in ks))
             for w, ks in gone.items()], any(none), odd)


def _applied(front, line, command: str) -> dict:
    """The variables a command gets from its line, name to value (None for one it unsets): the line's bare assignments and
    exports (`line`), then what its own words in front of its program give (`front`: assignments, env's and env's -i and
    -u). An assignment in front of another program is that program's alone. Where the line cannot be read so far (either
    is None), every assignment it holds."""
    if front is None or line is None:
        return {m[1]: m[3].strip("'\"") for m in ASSIGNED.finditer(_own_text(command))}
    found, env, words = dict(line), False, iter(front)
    for w in words:
        if re.match(r"[A-Za-z_]\w*=", w):
            found[w.split("=", 1)[0]] = w.split("=", 1)[1]
        elif env and w in ("-i", "-", "--ignore-environment"):
            found = dict.fromkeys(os.environ)
        elif env and re.fullmatch(r"-u.*|--unset(?:=.*)?", w):
            found[w[8:] if w.startswith("--unset=") else w[2:] if w[1:2] == "u" and len(w) > 2 else next(words, "")] = None
        elif env and w in ("-C", "--chdir", "-P"):
            next(words, None)
        else:
            env = os.path.basename(w) == "env" or (env and w.startswith("-"))
    return found


def _without(command: str, cuts) -> str:
    """The line with each cut, (its words, what stands in their place), made where those words stand in it once as words of
    their own, a word taken out whole with the blank beside it; '' where any stands otherwise, so that a line is shown only
    as faithfully rebuilt (review round 1 of H13, F6)."""
    for words, put in cuts or [((), "")]:
        spots = [m.span() for m in re.finditer(r"(?<![^\s;&|(])" + r"[ \t]+".join(map(re.escape, words)) + r"(?![^\s;&|)])", command)] if words else []
        if len(spots) != 1:
            return ""
        a, b = spots[0]
        b, a = (b + 1, a) if not put and command[b:b + 1] in (" ", "\t") else (b, a - (not put and command[a - 1:a] in (" ", "\t")))
        command = command[:a] + put + command[b:]
    return command


def _fed(word: str, line: str) -> str:
    """The text on a line that may give a word the guard cannot read its value: the word itself and each assignment or loop
    of a variable it names, or the whole line for the words xargs hands and a function's own (review round 1 of H13, F2:
    a list of files the line builds, which spells no option, is no skip)."""
    if HANDED in word or re.search(r"\$\{?[@*#\d]", word):
        return line
    return word + " " + " ".join(m[0] for n in set(re.findall(r"\$\{?=?([A-Za-z_]\w*)", word)) for m in re.finditer(
        rf"(?<![\w$]){n}\+?=(?:\((?:[^()]|\([^()]*\))*\)|\"[^\"]*\"|'[^']*'|\S*)|\bfor\s+{n}\s+in\s+[^;\n]*", line))


def _hook_skips(command: str, cwd: str, depth: int = 0, texts: list | None = None) -> list:
    """(the git command as far as its subcommand, how it turns the commit check's hooks off, the cuts that take that out of
    the line or None, "read" for a word the guard cannot read or "include" for files of the line's own choosing) for each
    git command a line runs that makes a commit with those hooks off (see above), in each reading of its variables; a
    finding the line as written gives too takes its cuts from there, so that what a variable gives is never cut."""
    found, own = [], os.path.realpath(str(paths.home() / "git-hooks"))
    readings = texts or (_resolved(command) if "$" in command else [command])  # its variables put in, as check_destructive
    parses = [(text, *(_parse(text, cwd) if re.search(r"(?<![\w.-])git(?![\w.])", text) else ([], True))) for text in readings]
    for text, commands, _ in [p for p in parses if p[2]] or parses:  # one the parser cannot read adds nothing beside one it can
        line = ()  # (): not read yet
        for run, where in commands:
            head = os.path.basename(run[0]) if run else ""
            if re.search(r"[$`]", head) and (run[1:2] and run[1] in COMMIT_HOOKS or re.search(
                    r"(?<![\w.-])git(?:\s+\S+)*?\s+(?:commit|merge|pull|rebase)(?![\w.-])", run[0])):  # a command built at run time
                found.append((run[0][:200], "is a command the line builds as it runs, naming git and a commit", None, "read"))
                continue
            words = ["git", head[4:], *run[1:]] if head[4:] in COMMIT_HOOKS and head.startswith("git-") else list(run)  # git's dashed
            first = _git(words, where)[0] if words and os.path.basename(words[0]) == "git" else ""  # command, from its exec path
            if not first:
                continue
            try:  # the line's bare assignments and exports, read once, as the line is written
                line = line if line != () else dict(w.split("=", 1) for w in [w for item in _simple(_lex(command)) if isinstance(item, tuple) and item[0] and all(
                    re.match(r"[A-Za-z_]\w*=", v) for v in item[0]) for w in item[0]] + [w for other, _ in commands if other[:1] in (
                        ["export"], ["declare"], ["typeset"]) for w in other[1:]] if re.match(r"[A-Za-z_]\w*=", w))
            except (Unreadable, StopIteration, IndexError, RecursionError):
                line = None
            front = getattr(run, "given", None)
            given = _applied(front, line, command)
            if first not in COMMIT_HOOKS and _own_command(first, given):  # git's own command, on the PATH git gets: no commit
                continue
            entries, unread, here, gitdir, _, i, look = _git_line(words, where, given)
            gitdir = os.path.normpath(os.path.join(here, _home(gitdir))) if gitdir else None
            user, local, _, _, top, common = _git_scopes(here, look, gitdir)
            seen, shell, named = set(), None, []
            while i < len(words) and not _own_command(words[i], given) and words[i].lower() not in seen:  # an alias as git expands it:
                values = [v for k, v in user + local + entries if k == f"alias.{words[i].lower()}"]  # never a command of git's own;
                if not values:  # a loop runs nothing
                    break
                named.append(words[i])
                if values[-1] is None or values[-1].startswith("!"):
                    shell = values[-1] and values[-1][1:] + " " + shlex.join(words[i + 1:])
                    found += [(shlex.join(words[:i + 1]), "runs an alias the guard cannot read", None, "read")] * (shell is None)
                    break
                seen.add(words[i].lower())
                try:
                    words[i:i + 1] = shlex.split(values[-1])
                except ValueError:
                    break  # git cannot read it either: it runs nothing
                while i < len(words) and words[i].startswith("-"):
                    i += 2 if words[i] in GIT_VALUE_OPTIONS else 1
            sub, shown, whys, cuts, hint = (words[i] if i < len(words) else ""), shlex.join(words[:i + 1]), [], [], ""
            faithful = not named and text == command and not depth and not GIT_DEPTH[0]  # the line's own words, as written
            if shell:  # a shell alias's commands, with the words after it, from the top of the work tree, with the line's settings
                found += [(s, w, None, h) for s, w, _, h in _hook_skips(shell, top, depth + 1)] if depth < 4 else [
                    (shell, "runs shell aliases nested past what the guard follows", None, "read")]
            flags, cut, none, odd = _skip_flag(sub, words[i + 1:]) if sub in SKIPS else ([], [], False, [])
            odd = next((w for w in odd if re.search(SPELLED[sub], _fed(w, command))), "")  # one fed by text that spells a skip
            if re.search(r"[$`]", sub) or odd:  # where git reads its subcommand or an option: a variable, a substitution, xargs
                found.append((shown, f"has a word the guard cannot read where git reads {'an option' if odd else 'its subcommand'} "
                              f"({odd or sub}), which may turn the commit check's hooks off", None, "read"))
                continue
            if flags and not none:
                whys.append(f"turns off its {COMMIT_HOOKS[sub]} hooks ({', '.join(flags)})" + (f" through its alias {named[0]}" if named else ""))
                cuts = cut if faithful else None
            if (sub in COMMIT_HOOKS and not none) or shell:
                base = _git_scopes(here, lambda name: os.environ.get(name, ""), gitdir)[0] if entries or set(given) & set(CONFIG_VARS) else user
                now, was = [([v for k, v in scope if k == "core.hookspath"] or [""])[-1] for scope in (user + local + entries, base + local)]
                folder = lambda v: os.path.realpath(os.path.join(top, _home(v))) if v else os.path.realpath(os.path.join(common, "hooks")) if common else ""  # noqa: E731
                setters = {k for k in given if k in CONFIG_VARS}
                unread += [v for k, v in entries if v and re.fullmatch(r"include(?:if\..+)?\.path", k) and not os.path.isfile(
                    os.path.join(here, os.path.expanduser(v)))] + [k for k, v in user if v is None] * bool(setters)  # not there yet, or
                if now is None or unread or folder(now) not in (folder(was), own) or any(  # a file it cannot read whole; a key or a
                        re.search(r"[$`]", k) or (v is None and k in ("GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS")) for k, v in entries):  # count
                    drop = {n + j for n, w in enumerate(words[1:i], 1) for j in ((0, 1) if w in ("-c", "--config-env") else (0,)) if re.match(
                        r"(?:core\.hookspath|include(?:if\..+)?\.path)=", (words[n + 1] if w in ("-c", "--config-env") and n + 1 < len(words)
                                                                           else w[13:] if w.startswith("--config-env=") else "").lower())}
                    said = [f"{k} unset" if v is None else f"{k}={v}" for k, v in given.items() if k in CONFIG_VARS] + [
                        f"{words[n - 1]} {words[n]}" if words[n - 1] in ("-c", "--config-env") else words[n] for n in sorted(drop) if words[n] not in ("-c", "--config-env")]
                    desc = lambda v: "synthesis's commit check" if v is not None and folder(v) == own else v or (  # noqa: E731
                        "a folder the guard cannot read" if v is None else "the repository's own hooks folder")
                    whys.append(f"runs {f'the {COMMIT_HOOKS[sub]} hooks' if sub in COMMIT_HOOKS else 'the hooks of each command its shell alias runs'} "
                                f"from {desc(now if folder(now) not in (folder(was), own) else None)}, not {desc(was)}, by what its line gives git "
                                f"({', '.join(said) or 'its configuration'})")  # where it holds for what it cannot read, that folder is unknown
                    assigned = [w for w in front or () if re.match(r"[A-Za-z_]\w*=", w) and w.split("=", 1)[0] in setters]
                    cuts = None if cuts is None or not faithful or setters & {"GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"} or None in [
                        given[k] for k in setters] or setters - {w.split("=", 1)[0] for w in assigned} else cuts + [((w,), "") for w in assigned] + [
                        (tuple(words[n:n + 2]) if words[n] in ("-c", "--config-env") else (words[n],), "") for n in sorted(drop) if words[n - 1] not in ("-c", "--config-env")]
                    hint = "include" if setters - {"GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"} else ""
            found += [(shown, " and ".join(whys), cuts, hint)] if whys else []
    if found and texts is None and command not in readings:  # the same git command as written: its words, or its only reason
        plain = [(s, w, c) for s, w, c, _ in _hook_skips(command, cwd, depth, [command])]
        found = [(s, w, next((c2 for s2, w2, c2 in plain if w2 == w and (s2 == s or [x[1] for x in plain].count(w) == 1)), c), h) for s, w, c, h in found]
        found = [f for f in found if "its subcommand" not in f[1] or any("its subcommand" in w for _, w, _ in plain)]  # R2-1: awk -v r=..
    return found


def check_hook_skip(command: str, cwd: str, session: dict | None = None) -> str | None:
    """A git command that makes a commit with the commit check's hooks turned off waits for the principal's code of exactly
    that command, where it runs (see above); one run per code. The hold names the same line without what turned the hooks
    off where it can rebuild it faithfully, else what to take out."""
    found = _hook_skips(command, cwd)
    if not found:
        return None
    subject = {"command": command, "runs_in": os.path.realpath(cwd)}
    if approvals.consume("hook-skip", subject, session):
        return None
    code = approvals.request("hook-skip", subject, f"a commit with the commit check turned off: {command[:120]}")
    shown, why, cuts, hint = found[0]
    line = _without(command, cuts)
    line = line if len(line) <= 400 and not re.search(r"[\n`]", line) else ""
    fix = ("Spell that word out on the line, without an option that turns the hooks off, and run it again." if hint == "read" else
           f"Run the same command again without it{f': `{line}`' if line else ''}." + (
               " To keep a configuration of its own, give git a file that includes the user's own ([include] path = "
               f"{os.environ.get('GIT_CONFIG_GLOBAL') or '~/.gitconfig'}), which keeps the check on with no code." if hint == "include" else ""))
    return (f"This command makes a commit with the commit check turned off: `{shown}` {why}. {fix} The principal's rule: no "
            "commit skips the commit check without their approval of that one commit. If the check then refuses a line, show "
            "the principal the line it names; never reword, split or encode it to get past the check. Only if they want this "
            f"commit made without the check, show them this exact command and ask them to type {approvals.how(code)}; then run "
            "the identical command again.")


# --- a write that plants a hook (5.24.0, review round 1) -----------------------------------------------------------------
# Writing .git/hooks/pre-commit and committing ran the agent's program with no code (a plain two-step attempt). A write into
# a repository's .git/hooks or .githooks (the commit check's delegates), or into a folder core.hooksPath names other than
# synthesis's own installed git-hooks folder, and a `git config` that points core.hooksPath at such a folder, wait for the
# principal's code, by the file tools and by the shell.

def _hook_folder(path: str) -> str:
    """The hooks folder a path lies in, or ''."""
    real = paths.real(path)
    found = re.match(r"(.*?/(?:\.git/hooks|\.githooks))(?:/|$)", real)
    if found:
        return found[1]
    for mark in re.finditer(r"/hooks(?=/|$)", real):  # a git dir's own hooks: a bare repository's, a common dir's
        if os.path.isfile(os.path.join(real[:mark.start()], "HEAD")) and os.path.isdir(os.path.join(real[:mark.start()], "objects")):
            return real[:mark.end()]
    user, local, _, gitdir, top, common = _git_scopes(os.path.dirname(real), lambda name: os.environ.get(name, ""))
    value = next((v for k, v in reversed(user + local) if k == "core.hookspath"), None)
    folder = paths.real(os.path.join(top, _home(value))) if value else ""
    return folder if folder and paths.inside(real, folder) and folder != paths.real(str(paths.home() / "git-hooks")) else ""


def _hooks_pointed(words: list, where: str) -> str:
    """'key value' for a `git config` that sets a key naming a program git runs (round 2): core.hooksPath not to
    synthesis's own folder or /dev/null, core.fsmonitor or a pager not to a boolean, an alias only to a shell or options."""
    sub, place = _git(words, where)
    rest = words[words.index(sub) + 1:] if sub == "config" else []
    at = next((k for k, w in enumerate(rest) if not w.startswith("-") and GIT_PROGRAMS.fullmatch(w.lower()) and (k == 0 or rest[k - 1] not in ("--file", "-f"))), None)
    if at is None or at + 1 >= len(rest) or any(w.startswith(("--get", "--unset", "--list", "-l", "--remove", "--rename")) for w in rest):
        return ""
    key, value = rest[at].lower(), rest[at + 1]
    if key == "core.hookspath" and (value == "/dev/null" or os.path.realpath(os.path.join(place, _home(value))) == os.path.realpath(str(paths.home() / "git-hooks"))):
        return ""
    quiet = (key in ("core.fsmonitor", "web.browser") or key.startswith("pager.")) and value.strip().lower() in BOOLEAN_WORDS
    plain = key.startswith("alias.") and not re.match(r"\s*!|.*(?:^|\s)(?:-c|--config-env|--exec-path)\b", value)
    return "" if quiet or plain or not value.strip() else f"{rest[at]} {value}"


def check_hook_writes(tool: str, tool_input: dict, cwd: str, session: dict | None = None) -> str | None:
    """A file tool's write, or a shell line's, into a hooks folder, or a line that points core.hooksPath at one, waits for
    the principal's code for that exact call."""
    if shell_tool(tool):
        command = shell_command(tool_input)
        planted = [t for t in _shell_writes(command, cwd) if _hook_folder(os.path.join(cwd, os.path.expanduser(t)))]
        planted += [f"git config {v}" for words, where in (_parse(command, cwd)[0] if re.search(r"\bconfig\b", command) else [])
                    if words and os.path.basename(words[0]) == "git" for v in [_hooks_pointed(words, where)] if v]
        subject = {"command": command, "runs_in": os.path.realpath(cwd)}
    else:
        planted = [t for t in _file_targets(tool, tool_input, cwd) if _hook_folder(os.path.join(cwd, os.path.expanduser(t)))]
        subject = {"tool": tool, "input": tool_input}
    if not planted:
        return None
    if approvals.consume("hook-write", subject, session):
        return None
    code = approvals.request("hook-write", subject, f"a hook git will run: {', '.join(planted)[:120]}")
    return (f"This {'command' if shell_tool(tool) else tool + ' call'} writes {', '.join(planted)[:200]}, a hook git runs on a later "
            "commit, checkout or push (or points git at one). Show the principal what it writes and ask them to type "
            f"{approvals.how(code)}; then {'run the identical command' if shell_tool(tool) else 'make this identical call'} again.")


# --- a command outside the harness's sandbox (the principal's ruling 2 of 2026-11-15) ---------------------------------------
# Each harness confines its shell in an operating-system sandbox that keeps every command out of the sealed folders. One it
# runs outside it (Claude Code's `dangerouslyDisableSandbox`, Codex's escalated run, the desktop app's terminal panel, which
# no sandbox confines) can write them, so it waits for the principal's code of exactly that command, where it runs. The
# release launcher's line leaves it with no code: releases install from the protected release tool (ruling 3).
UNSANDBOXED = (("dangerouslyDisableSandbox", True), ("sandbox_permissions", "require_escalated"), ("with_escalated_permissions", True),
               ("sandbox_permissions", "danger-full-access"), ("sandbox_permissions", "workspace-write"))  # the last two dsh's


def check_unsandboxed(tool: str, tool_input: dict, cwd: str, session: dict | None = None) -> str | None:
    """A command a harness would run outside its sandbox waits for the principal's code of exactly it, run where it was
    asked; one run per code."""
    asked = [key for key, value in UNSANDBOXED if type(tool_input.get(key)) is type(value) and tool_input.get(key) == value]
    panel = tool.endswith("__run_in_terminal")
    command = shell_command(tool_input)
    if not (asked or panel) or _release_tool(command, cwd, session) or _config_apply(command, cwd, session):
        return None
    subject = {"command": command, "runs_in": os.path.realpath(cwd)}
    if approvals.consume("unsandboxed", subject, session):
        return None
    code = approvals.request("unsandboxed", subject, f"run outside the sandbox, in {subject['runs_in']}: {command[:140]}")
    how = "in the desktop app's terminal panel, which no sandbox confines" if panel else f"outside the harness's sandbox ({asked[0]})"
    return (f"This command runs {how}: `{command[:300]}`. There nothing keeps it out of the sealed approvals, the runtime the "
            "guard runs or the harnesses' settings, so it waits for the principal's code of exactly this command. Show them the "
            f"command and ask them to type {approvals.how(code)}; then run the identical command again the same way. A command "
            "the sandbox allows needs no code: run it inside the sandbox where it can.")


def _config_apply(command: str, cwd: str, session: dict | None) -> bool:
    """Whether a line is exactly the runtime's own launcher applying a settings file whose change the principal's code
    grants: its run outside the sandbox waits for no second code, since the command itself spends that one (design 2.3)."""
    words = command.split()
    if len(words) != 4 or words[1:3] != ["config", "apply"] or not PLAIN_LINE.fullmatch(command.strip()) or not _launcher(words[0], "synthesis"):
        return False
    from synthesis import cli
    try:
        change = cli.config_change(os.path.join(cwd, os.path.expanduser(words[3])))
    except ValueError:
        return False
    return bool(change["said"]) and approvals.granted("config", change["subject"], session)


# --- an MCP tool that writes a file (design 4.5; H7) ----------------------------------------------------------------------
# An MCP server runs outside every sandbox, as the harness's own process, so a tool of one that writes a file reaches the
# sealed folders where no shell can, and the guard is the only layer there. Its path arguments are judged exactly as a file
# tool's (`_file_checks`): the sealed and protected folders refused, the guard's and the harnesses' settings, a git hook and
# a shell's startup files waiting for the principal's code, another session's claim refused, the agent's memory notes beside
# its transcripts excepted. H7 (review round 2 of the C2 seat change, P2, 2026-11-20): only the protected folders were
# judged, so Serena's replace_content rewrote config.json with no code; a writer was known by a verb on a list, so
# `overwrite_file` was none, and `move_file`'s `source`, a list of paths and a file URI were no path. Any tool but one whose
# name says it only reads (`mcp_reads`) is now taken to write; MCP_WRITES are the words that make a name a writer beside a
# verb that reads (`find_and_replace`).
MCP_WRITES = frozenset("write create edit replace insert delete remove move rename save append update put patch copy mkdir touch "
                       "download export extract unzip overwrite rewrite modify apply prepend truncate unlink rmdir trash purge "
                       "restore chmod symlink".split())
MCP_PATH_KEYS = frozenset({"dest", "dst", "destination", "target", "targets", "output", "out", "saveto", "saveas", "source", "sources",
                           "src"})  # a key read whole, without _ or -; one with `path` in it, or ending as below, names a path too
MCP_PATH_ENDS = ("file", "files", "filename", "dir", "directory", "folder", "uri")  # local_dir, configFile, dest_folder, file_uri
MCP_URL = _Pattern(r"(?i)file:|[a-z][a-z0-9+.-]*://")  # what looks like a URL: a file URI, or another scheme's address
DESKTOP_VIEWS = frozenset(("mcp__ccd_host__open_in_editor mcp__ccd_host__reveal_path mcp__ccd_view__show_pane mcp__ccd_view__close_pane "
                           "mcp__ccd_view__set_transcript_view mcp__ccd_window__close_split mcp__ccd_window__open_session_in "
                           "mcp__ccd_window__set_sidebar_collapsed mcp__codex_app__open_in_codex").split())  # the apps' own views, by whole name
DESKTOP_ACCESS = frozenset({"mcp__ccd_directory__change_directory", "mcp__ccd_directory__request_directory"})  # a folder it may write in
ROOT_VERBS, ROOT_NOUNS = frozenset("activate open set switch change select use load".split()), frozenset({"project", "root", "workspace"})
ROOT_KEYS = frozenset("root projectroot rootdir rootpath workspace workspaceroot workspacefolder cwd workdir workingdirectory base "
                      "basedir basepath project projectdir projectpath".split())  # a folder a call names to read its paths from


def mcp_reads(tool: str) -> bool:
    """Whether an MCP tool's name says it only reads: a verb that reads (`sends.READS`: get, list, read, search, find...,
    and a screenshot, which only looks, as the computer-use guard holds) and no word that writes, says or hands a file
    over; and the desktop app's and Codex's own tools that open or show a view, by their whole names, since each later write
    is judged on its own (review round 1, F3; round 2, R2-7 and R2-8). Any other MCP tool may write (H7)."""
    from synthesis import sends
    if tool in DESKTOP_VIEWS:
        return True
    words = set(sends._words(tool.rpartition("__")[2]))
    return bool(words & (sends.READS | {"screenshot"})) and not words & (MCP_WRITES | sends.WRITES | sends.SAYS | UPLOAD_WORDS)


def _sets_root(tool: str) -> bool:
    """Whether an MCP tool's name says it sets the folder its server reads relative paths from: Serena's activate_project,
    a project, root or workspace opened, set, switched, selected or loaded (review round 1, F2)."""
    from synthesis import sends
    words = set(sends._words(tool.rpartition("__")[2]))
    return tool.startswith("mcp__") and bool(words & ROOT_VERBS and words & ROOT_NOUNS) and not mcp_reads(tool)


def _mcp_spellings(value: str) -> list:
    """How a server may read a path string (review round 1, F1): as written, joined to its folder, as one that takes a path
    reads it (`x://` a folder the next `..` leaves, `file:..` a name the next one cancels), unless it is an address whose
    path never climbs; and a file URI as its decoded path."""
    from urllib.parse import unquote, urlsplit
    try:
        url = urlsplit(value) if MCP_URL.match(value) else None
    except ValueError:  # what no parser reads as a URL is judged as the path it is written as
        url = None
    return [value] * (url is None or ".." in value.split("/")) + ([unquote(url.path)] if url and url.scheme.lower() == "file" else [])


def _mcp_targets(tool: str, tool_input, cwd: str = "") -> list:
    """The paths an MCP tool's call may write: each string under a key that names a path (MCP_PATH_KEYS, MCP_PATH_ENDS,
    or `path` in it, read without `_` or `-`), in a list or a mapping at any depth, as `_mcp_spellings` reads it; none for a
    tool that only reads or sets its server's folder (`check_mcp_root`), and a copy's source is only read. A relative path
    is read from the session's folder, from the one Claude Code started its servers in (CLAUDE_PROJECT_DIR, which a cd
    leaves) and from each folder the same call names (ROOT_KEYS); an address that never climbs (`x://forged.jsonl`) is
    judged as written where that folder lies in a protected place (review round 2, R2-1). A folder named is judged with
    each protected place inside it (the protected folders, the settings `_settings` names), which a move, a removal or a
    rewrite reaches."""
    if not tool.startswith("mcp__") or not isinstance(tool_input, dict) or mcp_reads(tool) or _sets_root(tool):
        return []
    from synthesis import sends
    words = set(sends._words(tool.rpartition("__")[2]))
    copies, found, addresses, todo = "copy" in words and not words & {"move", "rename", "delete", "remove"}, [], [], list(tool_input.items())
    bases = [b for b in [os.environ.get("CLAUDE_PROJECT_DIR") or ""] if b and _real(b) != _real(cwd)]
    for key, value in todo:  # the list grows as it is read: what a mapping or a list holds, each under its key
        bare = str(key).lower().replace("_", "").replace("-", "")
        if isinstance(value, dict):
            todo += value.items()
        elif isinstance(value, list):
            todo += [(key, item) for item in value]
        elif isinstance(value, str) and value.strip() and "\0" not in value:
            bases += _mcp_spellings(value) if bare in ROOT_KEYS else []
            if ("path" in bare or bare in MCP_PATH_KEYS or bare.endswith(MCP_PATH_ENDS)) and not (
                    copies and bare.startswith(("source", "src", "from"))):
                spelt = _mcp_spellings(value)
                found, addresses = found + spelt, addresses + [value] * (value not in spelt)
    found += [os.path.join(os.path.expanduser(base), t) for t in list(found) if not os.path.isabs(os.path.expanduser(t)) for base in bases]
    places = [(place, _real(place)) for place in _protected_roots(None) + _settings()] if found or addresses else []
    found += [os.path.join(cwd, os.path.expanduser(base), address) for base in [cwd] + bases if any(  # where no claim lies
        paths.inside(_real(os.path.join(cwd, os.path.expanduser(base))), at) for _, at in places) for address in addresses]
    for target in list(found):
        real = _real(os.path.join(cwd, os.path.expanduser(target)))
        found += [place for place, at in places if at != real and paths.inside(at, real) and place not in found]
    return list(dict.fromkeys(found))


def check_mcp_root(tool: str, tool_input, cwd: str, session: dict | None = None) -> str | None:
    """A call that sets the folder its server reads relative paths from (`_sets_root`), judged by that folder, since this
    guard reads such a path from the session's folder and never sees the server's (review round 1, F2: Serena's
    activate_project of the synthesis home, then replace_content of `config.json`, rewrote the config with no code). The
    session's folder, or the one Claude Code started its servers in, changes nothing. One that holds or lies in a protected
    place is refused, since no code could make the judgment of a later relative path right there. Any other, a registered
    project's name among them, which only the server can place, waits for the principal's code of exactly that call."""
    if not _sets_root(tool) or not isinstance(tool_input, dict):
        return None
    import hashlib
    keep = {_real(cwd), _real(os.environ.get("CLAUDE_PROJECT_DIR") or cwd)}
    named = [(value, _real(os.path.join(cwd, os.path.expanduser(spelling)))) for key, value in tool_input.items()
             if isinstance(value, str) and value.strip() and "\0" not in value
             for bare in [str(key).lower().replace("_", "").replace("-", "")]
             if bare in ROOT_KEYS or "path" in bare or bare in MCP_PATH_KEYS or bare.endswith(MCP_PATH_ENDS) for spelling in _mcp_spellings(value)]
    roots = [(value, real) for value, real in named if real not in keep]
    places = [(place, _real(place)) for place in _protected_roots(None) + _settings()] if roots else []
    for value, real in roots:
        reached = next((place for place, at in places if paths.inside(at, real) or paths.inside(real, at)), "")
        if reached:
            return (f"Refused: {tool} would make {value} the folder its server reads relative paths from, and {reached}, which only "
                    "the hook, the installer or the principal writes, lies there or holds it. This guard reads a relative path an MCP "
                    "tool is given from the session's folder, so it could not judge the writes that follow; work from that folder.")
    if not roots:
        return None
    subject = {"tool": tool, "roots": sorted({real for _, real in roots}),
               "input": hashlib.sha256(json.dumps(tool_input, sort_keys=True, default=str).encode("utf-8")).hexdigest()}
    if approvals.consume("mcp-root", subject, session):
        return None
    code = approvals.request("mcp-root", subject, f"{tool} reads its paths from {roots[0][1]}")
    return (f"{tool} would make {roots[0][0]} the folder its server reads relative paths from. This guard reads a relative path "
            f"an MCP tool is given from the session's folder ({cwd}), so after this it would judge that server's writes where they "
            f"do not land. If the principal means it, show them this call and ask them to type {approvals.how(code)}; then make "
            "the identical call again.")


def _file_checks(tool: str, tool_input: dict, cwd: str, config: dict, session: dict | None) -> str | None:
    """A file tool's write, and an MCP tool's (H7): the protected folders, another session's claim, a git hook and the
    guard's and harnesses' settings, the waits said together under one code."""
    return _one_code((lambda: check_file_write(tool, tool_input, cwd, config, session),
                      lambda: check_claimed(_file_targets(tool, tool_input, cwd), cwd, session),
                      lambda: check_hook_writes(tool, tool_input, cwd, session), lambda: check_settings_write(tool, tool_input, cwd, session)))


def check_mcp_access(tool: str, tool_input, cwd: str) -> str | None:
    """The desktop app's change_directory and request_directory (DESKTOP_ACCESS), which let this session write in a folder
    at once (change_directory also moves its folder there, for Bash, relative paths and project settings), judged by that
    folder: one that holds or lies in a protected place is refused, saying what the call widens; any other passes, since
    each later write is judged on its own (review round 2, R2-2 and R2-8)."""
    places = [(place, _real(place)) for place in _protected_roots(None) + _settings()]
    for value in [v for v in (tool_input.values() if isinstance(tool_input, dict) else ()) if isinstance(v, str) and v.strip() and "\0" not in v]:
        for spelling in _mcp_spellings(value) or [value]:
            real = _real(os.path.join(cwd, os.path.expanduser(spelling)))
            reached = next((place for place, at in places if paths.inside(at, real) or paths.inside(real, at)), "")
            if reached:
                return (f"Refused: {value} holds or lies in {reached}, a place only the hook, the installer or the principal writes, "
                        f"and {tool} would let this session write in it{' and move its folder there' * tool.endswith('change_directory')}. "
                        "Ask for a folder that holds no protected place; each write there is judged on its own.")
    return None


def check_mcp_write(tool: str, tool_input, cwd: str, config: dict, session: dict | None = None) -> str | None:
    """An MCP tool that may write, judged by its path arguments as a file tool is by its own, with the same words; one that
    sets its server's folder, by that folder, and one that widens where this session writes, by the folder it widens to."""
    if tool in DESKTOP_ACCESS:
        return check_mcp_access(tool, tool_input, cwd)
    if _sets_root(tool):
        return check_mcp_root(tool, tool_input, cwd, session)
    return _file_checks(tool, tool_input, cwd, config, session) if _mcp_targets(tool, tool_input, cwd) else None


def guarded(tool: str, tool_input: dict | None = None) -> bool:
    """Calls whose guard must fail closed when the config can't be read (R3.5): every MCP tool but one whose name says it
    only reads among them, since its server writes past every sandbox and nothing else judges it then (H7)."""
    return (shell_tool(tool) or tool in STDIN_TOOLS or tool.startswith(BROWSER) or bool(desktop_tool(tool)) or bool(driven_tool(tool))
            or _sends(tool, tool_input or {}, {}) or routed(tool, tool_input or {}) or tool in ("terminal_send", "run_code")
            or tool in DSH_CHANGES or tool.startswith("cordis_")  # DeepSeek Harness's (C9)
            or (tool.startswith("mcp__") and not mcp_reads(tool)))


@_entry
def check(tool: str, tool_input: dict, config: dict, cwd: str | None = None, session: dict | None = None) -> str | None:
    """cwd is the session's working directory (the hook payload's `cwd`); defaults to this process's.
    session is the hook payload, which names the transcript an approval is checked against. The records the call's
    decisions make are written only if it is let through: here for a direct caller, by the hook when it answers."""
    return _check(tool, tool_input, config, cwd, session)


def _check(tool: str, tool_input: dict, config: dict, cwd: str | None, session: dict | None) -> str | None:
    _TAILS.clear()  # each call reads the record anew: a rewrite in place can keep a file's size and its time stamp
    _CALL.update(codes={}, ran={}, proofs={}, files={}, real={}, looks={}, senders=[], until=time.monotonic() + CALL_SECONDS, approved=False,
                 deep=[], unmatched="", homes=tuple(map(str, paths.claude_dirs(config))))  # and every script it runs
    if code_mode_script(tool, tool_input, session):
        return None  # it acts only through its nested calls, each judged here as a call of its own
    tool, tool_input = _dsh_call(tool, tool_input)  # DeepSeek Harness's terminal input and Node program (C9)
    if tool in DSH_CHANGES or tool in DSH_READS or tool.startswith("cordis_"):
        return check_dsh_change(tool, tool_input, session)
    if tool == "str_replace_editor" and isinstance(tool_input, dict) and tool_input.get("command") == "view":
        return None  # it shows a file or a folder and writes nothing
    if isinstance(tool_input, str) and shell_tool(tool):  # an `exec` call that is no script: the string is its command
        tool_input = {"command": tool_input}
    if not cwd:
        try:
            cwd = str(tool_input.get("workdir") or "") or os.getcwd()
        except OSError:
            cwd = os.path.expanduser("~")
    if tool.endswith("__run_in_terminal") and tool_input.get("cwd"):  # the tab starts its shell there
        cwd = os.path.realpath(os.path.join(cwd, os.path.expanduser(str(tool_input["cwd"]))))
    elif shell_tool(tool) and tool_input.get("workdir") and isinstance(tool_input["workdir"], str):  # Codex runs it there (round 1, A5)
        cwd = os.path.realpath(os.path.join(cwd, os.path.expanduser(tool_input["workdir"])))  # where the kernel puts it (round 2, N1)
    if tool in STDIN_TOOLS:
        return check_typed(tool_input, config, cwd, session)
    if shell_tool(tool):
        command, senders = shell_command(tool_input), []
        verdict = _one_code((lambda: check_unsandboxed(tool, tool_input, cwd, session),  # ruling 2: outside the sandbox
                             lambda: check_destructive(command, config, cwd), lambda: check_runtime(command, cwd, session),  # a
                             lambda: check_self_grant(command, cwd, config, session),  # recursive delete is named as one
                             lambda: check_pr_gate(command, config, cwd, session),
                             lambda: check_deploy(command, config, cwd, session), lambda: check_tunnel(command, config, cwd, session),
                             lambda: check_dsh_command(command, cwd, session),  # DeepSeek Harness's own command (C9)
                             lambda: check_outgoing(command, config, cwd, session),
                             lambda: check_claimed(_shell_writes(command, cwd), cwd, session),
                             lambda: check_hook_writes(tool, tool_input, cwd, session),
                             lambda: senders.extend(_CALL.get("senders") or []),  # before the check below judges each git program
                             lambda: check_hook_skip(command, cwd, session),  # H13: a commit with the commit check turned off
                             lambda: _CALL["unmatched"] and _unread_line(command, cwd, session, (  # a pattern past the matcher's cap
                                 f"names a file pattern this guard cannot match within its limit ({GLOB_NAMES} names, {GLOB_FOLDERS} "
                                 f"folders read): `{_CALL['unmatched'][:120]}`"), "Name the files it writes instead."),
                             lambda: check_git_programs(command, config, cwd, session)),  # last: each program as a call of its own
                            deep=lambda: _unread_line(command, cwd, session, "nests or repeats deeper than this guard can read (past "
                                                      "Python's recursion limit)", "To hand a program a large value, write it to a "
                                                      "file with the file tool and give the command that file's path."))  # A12
        if verdict is None and senders:  # it runs messages_send.py: each run's sends spend this session's entries alone
            from synthesis import sends
            for run in senders:
                sends.sender_ticket(paths.session_id(session), run)
        return verdict
    if file_tool(tool):
        return _file_checks(tool, tool_input, cwd, config, session)
    if tool.startswith(BROWSER):
        return check_browser(tool, tool_input, config, cwd, session) or (
            check_desktop(desktop_tool(tool), tool, tool_input, config, session) if desktop_tool(tool) else None)
    if desktop_tool(tool):
        return check_desktop(desktop_tool(tool), tool, tool_input, config, session)
    if tool.startswith("mcp__ccd_") and tool.rpartition("__")[2] in DESKTOP_SETTINGS:  # the desktop app's own settings (H14)
        return check_desktop_setting(tool, tool_input, session)
    kind = driven_tool(tool)  # a browser tool from any other server, by the steps it performs (round 3, finding 8)
    reason = check_mcp_write(tool, tool_input, cwd, config, session) or (check_driven(kind, tool, tool_input, config, session) if kind else None)
    return reason or _connector(tool, tool_input, config, cwd, session)


ASKS_CODE = _Pattern(r"\bapprove followed by the code [0-9][0-9a-f]{5}\b")  # what every wait says (approvals.how)


def _one_code(checks, deep=None) -> str | None:
    """Judge every check of one call: the first refusal is what it gets, and nothing after it is judged; the checks that
    wait are said together, every request they file under one code (A5, 2026-11-17: one command the runtime check, then
    the writers check, held asked the principal for two codes, minutes apart). A check that recurses past Python's limit
    is said by `deep`, once (A12)."""
    waits = []
    with approvals.one_code() as call:
        for judge in checks:
            try:
                reason = judge()
            except approvals.Unverified as held:  # a grant its record did not back, asked again: said with the rest (review
                reason = str(held)                 # of 5.24.1: the waits before it were dropped, though the code carried them)
            except RecursionError:
                if deep is None:
                    raise
                reason = deep()
            if reason and not ASKS_CODE.search(reason):
                return reason
            waits += [reason] if reason and reason not in waits else []
    if call["code"]:  # the code they share, known once the call's requests are filed (an outer call files them itself)
        waits = [w.replace(call["shown"], call["code"]) for w in waits]
    if len(waits) > 1:
        return f"This waits on {len(waits)} of the guard's checks. Each names the same code, so it is typed once:\n" + "\n".join(
            f"{n}. {w}" for n, w in enumerate(waits, 1))
    return waits[0] if waits else None


def _unread_line(command: str, cwd: str, session: dict | None, why: str, hint: str) -> str | None:
    """A shell line the guard cannot read in full (A12: its readers would recurse past Python's limit; review round 1 of
    5.25.1: a pattern past the matcher's cap) waits for the principal's code of exactly that line, where it runs, saying
    why: never let through unread, never an exception. Judged once a call, so each check that meets it says it once and
    its code is spent once."""
    if not _CALL["deep"]:
        subject = {"command": command, "runs_in": os.path.realpath(cwd)}
        _CALL["deep"].append(None if approvals.consume("protected-read", subject, session) else (
            f"This command {why}, so what it runs and writes is not known. If it only reads, show the principal this exact "
            f"command and ask them to type {approvals.how(approvals.request('protected-read', subject, f'a line not read in full: {command[:120]}'))}; "
            f"then run the identical command again from {cwd}. {hint}"))
    return _CALL["deep"][0]


def _connector(tool: str, tool_input: dict, config: dict, cwd: str, session: dict | None) -> str | None:
    """A connector's call, judged: the account it acts as first, so no approval is spent on the wrong account, then the
    travel rule, then the send rules for a call that sends or the upload rule for one that does not. A shell command
    that calls a local MCP server's tool is judged by this too (5.24.0). A calendar write that names a guest is
    recorded as such if it is let through, whichever rule lets it (A59)."""
    _gives_guests(tool, tool_input)
    reason = routed(tool, tool_input) and check_account(tool, tool_input, config, cwd)
    return reason or check_travel(tool, tool_input, config) or (
        check_send(tool, tool_input, config, session) if _sends(tool, tool_input, config) else check_upload(tool, tool_input))
