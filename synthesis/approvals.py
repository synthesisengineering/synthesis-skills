"""Approvals that only the principal can grant, bound to the exact thing approved (R3.0-R3.2).

When a guard blocks a send or a deploy it files a request under a random six-character
code, so nobody can know the code before the request exists. The principal types
"approve <code>" (or several codes after the one word) and the UserPromptSubmit hook
records a grant for each. The agent runs as the same
OS user and can write that grant itself, or feed the hook a made-up prompt (M5,
2026-10-05), so a grant alone never lets a call through: the harness's own record of the
session must also hold that prompt, typed by the principal after the request was filed.
Tool output, hook text, compaction summaries and other sessions' messages never count; in a Codex question card's
reply only the principal's typed answer does (CARD), and in Codex a typed code only in a turn he began (TYPED_TURNS).
A verified grant lets exactly one matching call through and expires.

Every record here is sealed (the guard's sandbox, the principal's rulings of 2026-11-15): only the hook writes the
approvals folder, and each harness's sandbox keeps every shell out of it. A shell files its requests beside its working
state, where they grant nothing until the principal types the code; the hook grants them, named as a shell's, and itself
applies what a typed code approves whose effect is a sealed record (EFFECTS). A process that cannot write the folder
spends nothing, and says why.
"""

from __future__ import annotations

import _thread
import contextlib
import hashlib
import json
import os
import re
import time
from pathlib import Path

from synthesis import paths
from synthesis.patterns import LazyPattern

START_SECONDS = 15 * 60  # from the principal's typing to the action's start; and how long an ask tied to the moment waits
REPLY_SECONDS = 24 * 3600  # from an ordinary ask's filing to its answer (the principal's ruling of 2026-12-22)
# The kinds tied to the moment, beside every ask filed for a browser or computer-use step (`of_the_moment`).
MOMENT = frozenset({"send-time", "send-same-day", "deploy-rapid", "typed", "typed-input", "tunnel", "temporary-address"})
STANDING = frozenset({"temporary-address", "sessions-lost", "message-gap-review"})  # read by `granted` and never spent
ONE = r"\d[0-9a-f]{5}\b"  # the shape request() issues: no English word fits
GAP = "[ \\t\\u00a0\\u1680\\u2000-\\u200a\\u202f\\u205f\\u3000]"  # a space inside a line; a line break is not one
NOT = r"(?:n['’]t|\b(?:not|never|no|cannot|dont|cant|wont))"  # "don't approve ...": group 1 of CODE when it stands before
# The word, then on its own line the codes it approves, separated by spaces, commas or "and". The first thing that
# is not a code ends the list: "approve code <code>", the form hook text is rewritten to, approves nothing
# (hook._defuse), and neither does pasted context that opens the next line with a code. A negation before the
# word, across any space, line break or removed block, is part of the match so that it can be refused.
CODE_LIST = rf"{ONE}(?:(?:{GAP}*,{GAP}*(?:and{GAP}+)?|{GAP}+and{GAP}+|{GAP}+){ONE})*"
CODE = LazyPattern(rf"(?:({NOT})[\s/]+)?\bapprove{GAP}+({CODE_LIST})", re.IGNORECASE)
# A harness wraps what it inserts into a prompt in a pair of tags: a closing tag, or the start of an opening one.
TAG = LazyPattern(r"<(?:(/)([^\W\d][\w.:-]*)\s*>|([^\W\d][\w.:-]*)(?=[\s/>]))")
CUT = " / "  # stands where a wrapped block was: it ends a list and parts the word from a code
NOT_TYPED = ("isMeta", "isSidechain", "isCompactSummary", "isVisibleInTranscriptOnly", "isSynthetic", "toolUseResult")


class Unverified(PermissionError):
    """A grant exists, but the harness's record does not show the principal typing it."""


class Uncounted(OSError):
    """A record that is there and carries no approval, said whole: a DeepSeek Harness log this Python cannot decode, or a
    session whose shells could write what an approval rests on (synthesis/dsh.py)."""


class Sealed(PermissionError):
    """This process cannot write the sealed approvals folder: a shell the harness's sandbox confines, which files
    requests and spends nothing."""


def _sealed(exc: OSError) -> Sealed:
    return Sealed(f"This process cannot write {paths.approvals()}, the sealed approvals folder ({exc.strerror or exc}): a shell the "
                  "sandbox confines files requests and spends none. The hook spends a guarded call's approval as the call is made; "
                  "a command that spends its own, such as an install or `config apply`, runs outside the sandbox.")


IN_HOOK = False  # set by the hook process (hook.main): a request it files is sealed, anyone else's goes to state/requests
SHELL = " (a request a shell command filed, in its own words)"  # how a grant of one is named to the principal
# What a typed code approves whose effect is a sealed record: the hook applies it once the session's record shows the
# code typed (hook.apply_effects), since a shell can no longer write the record itself (design 2.3).
EFFECTS = frozenset({"disclosure-line", "send-window", "send-batch"})
SEALED_SENDS = frozenset({"send-window", "send-batch"})
PROPOSALS = SEALED_SENDS | {"tool-preview"}
FACTS = ("files", "heads", "tips")  # what a call's subject binds beside the call itself: its files' bytes, commits, remote tips
CALL_LIMIT = 8 << 10  # the most of an asked call's JSON kept with its request, in bytes; past it, its SHA-256 and size


def digest(kind: str, subject) -> str:
    canonical = subject if isinstance(subject, str) else json.dumps(subject, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(f"{kind}\0{canonical}".encode("utf-8")).hexdigest()


def _dir(name: str) -> Path:
    return paths.approvals() / name


def _folders() -> tuple:
    """Where requests wait: the hook's, sealed, first, then those a shell filed."""
    return _dir("requests"), paths.requests()


def hooks(code: str) -> bool:
    """Whether the hook filed this code: its first digit is 0 to 4, a shell's 5 to 9 (`_new_code`)."""
    return code[:1] in "01234"


def _request_file(code: str) -> Path:
    """The pending request of this code: the hook's sealed one wherever one is filed under it, else, for a code of a
    shell's shape alone, the one beside the state. A shell can read the hook's codes and write its own folder, so a file
    there under a code of the hook's is never read, even once the hook's request has expired (review round 1 of 5.25.0,
    finding 2); a release before this one drew a hook code's first digit from 0 to 9."""
    sealed = _dir("requests") / f"{code}.json"
    return sealed if hooks(code) or sealed.exists() else paths.requests() / f"{code}.json"


def _tied(data: dict) -> bool:
    """Whether an ask is tied to the moment: one of its kinds is, or the guard marked it so when it was filed."""
    return any(e["kind"] in MOMENT or e.get("moment") for e in _entries(data))


def _ends(code: str, data: dict) -> float:
    """When an ask's time to answer ends: a day from its filing; for one tied to the moment 15 minutes from its telling,
    or from its filing where no telling within 15 minutes of that can be read. 0.0 where it names no time of filing."""
    asked = data.get("at")
    if type(asked) not in (float, int):
        return 0.0
    if not _tied(data):
        return asked + REPLY_SECONDS
    when = told(code, data)
    return (max(asked, when) if when <= asked + START_SECONDS else asked) + START_SECONDS


def _until(decision: dict) -> float:
    """When the ask a typed code answered ended, as its decision recorded it; the short window where it names none."""
    asked, until = float(decision.get("asked", 0)), decision.get("until")
    return until if type(until) in (float, int) and asked <= until <= asked + REPLY_SECONDS else asked + START_SECONDS


def _lapses(decision: dict) -> float:
    """When a decision whose typing no record shows ends: with its ask, or 15 minutes after the hook received it."""
    at = decision.get("at")
    return min(_until(decision), at + START_SECONDS) if type(at) in (float, int) else _until(decision)


def reply_deadline(code: str, session_id: str) -> str:
    """Display only. Retaining a request to verify delayed evidence does not reopen it for replies."""
    from datetime import datetime
    data = paths.read_json(_request_file(code))
    asked, ends = data.get("at"), _ends(code, data)
    if (not _owned(data, session_id) or not ends or not 0 < asked <= time.time() <= ends
            or (_dir("answered") / f"{code}.json").exists()):
        return ""
    return datetime.fromtimestamp(ends).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


def how(code: str) -> str:
    """What the principal types, worded so that tool output or hook text repeating it never holds the phrase."""
    when = reply_deadline(code, _issuer()) if not CALL and re.fullmatch(ONE, code) else ""
    return f"approve followed by the code {code}" + (f" (Reply by {when})" if when else "")


_ISSUER = _thread._local()


@contextlib.contextmanager
def issuing(session):
    """A native hook carries its chat in the payload. A command normally gets it from its environment."""
    previous, asking = getattr(_ISSUER, "session", ""), getattr(_ISSUER, "payload", None)
    _ISSUER.session, _ISSUER.payload = paths.session_id(session) or previous, session or asking
    try:
        yield
    finally:
        _ISSUER.session, _ISSUER.payload = previous, asking


@contextlib.contextmanager
def of_the_moment():
    """Every request filed inside is tied to the moment, and every grant spent inside must come from one that was: the
    guard's browser and computer-use checks run inside it, so the tool decides the mark and never the agent's words."""
    previous = getattr(_ISSUER, "moment", False)
    _ISSUER.moment = True
    try:
        yield
    finally:
        _ISSUER.moment = previous


@contextlib.contextmanager
def judging(tool: str, given, cwd: str | None, types: bool, proposed: bool = False):
    """The call the guard judges, which each request the hook files inside keeps (`_kept_call`): the outermost, or the one a
    review proposes. `types`: a browser or computer-use step or terminal input, whose words, a password among them, are
    never stored."""
    previous = getattr(_ISSUER, "call", None)
    _ISSUER.call = previous if previous and not proposed else ({"tool": tool, "input": given, "cwd": cwd or ""}, types)
    try:
        yield
    finally:
        _ISSUER.call = previous


def _kept_call(entries: list) -> dict:
    """The exact call a request asks for, kept with it; its SHA-256 and size where it is past CALL_LIMIT or types words into
    a page, an app or a terminal. Nothing for what the hook applies itself (EFFECTS): there the call judged was the
    review's, and no call follows the approval."""
    call, types = getattr(_ISSUER, "call", None) or (None, False)
    if not IN_HOOK or not call or all(e["kind"] in EFFECTS for e in entries):
        return {}
    types = types or any(e["kind"] in ("typed", "typed-input") for e in entries)
    raw = _call_text(call).encode("utf-8", "surrogatepass")
    return {"call": call if len(raw) <= CALL_LIMIT and not types else {"tool": call["tool"], "cwd": call["cwd"],
                                                         "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}}


def _call_text(call: dict) -> str:
    return json.dumps(call, sort_keys=True, ensure_ascii=False)


def _issuer() -> str:
    return getattr(_ISSUER, "session", "") or paths.session_id()


def _owned(data, session_id):
    return not data.get("session") or data["session"] == session_id


def stage_send(kind: str, subject, batch=None) -> str:
    """Save input for a review. Only the installed hook issues a decision code."""
    me = _issuer()
    if not me or kind not in PROPOSALS:
        raise ValueError("prepare an action, send batch or window in its originating chat")
    folder = paths.requests()
    now = time.time()
    for old in folder.glob("*.send-draft"):
        with contextlib.suppress(OSError):
            if old.lstat().st_mtime < now - START_SECONDS:
                paths.remove(old)
    reference = digest(kind, [me, subject])
    data = {"at": now, "kind": kind, "session": me, "subject": subject}
    if batch is not None:
        data["batch"] = batch
    # A preview can include the complete private message. Only its owner may read the staged copy.
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    paths.write_bytes(folder / (reference + ".send-draft"), text.encode(), 0o600)
    return reference


def staged_send(reference: str, session_id: str) -> dict:
    """Read one short-lived shell proposal for the hook. Only its exact contents can be offered for human approval."""
    import stat
    if not IN_HOOK or not session_id or not re.fullmatch(r"[0-9a-f]{64}", reference):
        raise ValueError("a review needs its original chat and the reference from the preparation command")
    file = paths.requests() / (reference + ".send-draft")
    try:
        with os.fdopen(os.open(file, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as source:
            info = os.fstat(source.fileno())
            # A batch permits one Mi of characters. Each can take up to twelve bytes of JSON Unicode escapes.
            limit = 16 * 1024 * 1024
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise ValueError
            raw = source.read(limit + 1)
        if len(raw) > limit:
            raise ValueError
        data = json.loads(raw)
        if (not isinstance(data, dict) or data.get("kind") not in PROPOSALS or data.get("session") != session_id
                or not 0 <= time.time() - float(data["at"]) < START_SECONDS
                or digest(data["kind"], [session_id, data["subject"]]) != reference):
            raise ValueError
    except (KeyError, OSError, TypeError, ValueError, RecursionError):
        raise ValueError("the staged send scope could not be verified; prepare it again in this chat") from None
    return data


def _decision_file(folder, key, me):
    """Two chats reviewing identical bytes have independent decisions. Old records carry their owner inside."""
    old = _dir(folder) / f"{key}.json"
    if not me:
        return old
    scoped = _dir(folder) / f"{key}.{hashlib.sha256(me.encode()).hexdigest()}.json"
    if not scoped.exists() and old.exists() and _owned(paths.read_json(old), me):
        return old
    return scoped


def pending() -> list[str]:
    """The codes of requests waiting for the principal, the hook's and the shells'."""
    return list(dict.fromkeys(p.stem for folder in _folders() for p in folder.glob("*.json") if _request_file(p.stem) == p))


def request(kind: str, subject, summary: str, carry: dict | None = None, *, moment: bool = False) -> str:
    """File a pending request and return the code the principal types. A retry keeps the code the principal
    was already shown. Inside `one_code` the request joins the call's, filed together under one code when it ends. A
    request of a kind in EFFECTS carries its subject, and `carry` what else the hook needs to apply it. `moment` ties
    it to the moment whatever its kind; `consume` is then given it too. One whose subject binds FACTS keeps them, and the
    key of the call without them, so that a later ask of the same call finds it once they change (`_end_changed`)."""
    facts = {k: dict(subject[k]) for k in FACTS if k in subject} if isinstance(subject, dict) else {}
    entry = {"kind": kind, "digest": digest(kind, subject), "summary": summary,
             **({"moment": True} if moment or kind in MOMENT or getattr(_ISSUER, "moment", False) else {}),
             **({"key": digest("", {k: v for k, v in subject.items() if k not in FACTS}), "facts": facts} if facts else {}),
             **({"subject": subject, **(carry or {})} if kind in EFFECTS else {})}
    if CALL:
        CALL[0]["entries"] += [] if any(e["digest"] == entry["digest"] for e in CALL[0]["entries"]) else [entry]
        CALL[0]["shown"] = CALL[0]["shown"] or _new_code()  # made on the first request: a call that asks none pays nothing
        return CALL[0]["shown"]
    return _file([entry], _new_code())


def _new_code() -> str:
    """A leading digit keeps every code apart from English words, and says who filed it (`hooks`)."""
    import secrets
    return str(secrets.randbelow(5) + 5 * (not IN_HOOK)) + secrets.token_hex(3)[:5]


def _file(entries: list, code: str) -> str:
    if shut(getattr(_ISSUER, "payload", None)):  # no code counts in this chat: an ask nobody could answer is not filed
        return code
    # Shells use their own request folder. Only the hook can write the sealed lock.
    with alone() if IN_HOOK else contextlib.nullcontext():
        return _file_request(entries, code)


def _file_request(entries: list, code: str) -> str:
    """File these requests under the code a pending request of exactly these already has (a retry), else under `code`.
    Never a code that carries anything else: a code the principal was shown names exactly what it grants (the
    integration review of 5.24.1, finding 1: a later call's requests joined a code shown for fewer). The hook files in
    the sealed folder; any other process beside its state, marked as a shell's, under a code of a shell's shape."""
    _expire()
    folder, keys = _dir("requests") if IN_HOOK else paths.requests(), sorted(e["digest"] for e in entries)
    now, me = time.time(), _issuer()
    for path in folder.glob("*.json"):
        data = paths.read_json(path)
        if (hooks(path.stem) is IN_HOOK and _owned(data, me) and
                sorted(e["digest"] for e in _entries(data)) == keys and
                float(data.get("at", 0)) <= now <= _ends(path.stem, data) and not (_dir("answered") / path.name).exists()):
            if me and not data.get("session"):
                paths.write_json(path, {**data, "session": me})
            return path.stem  # an unchanged retry keeps the original presentation time and preview
    while (folder / f"{code}.json").exists() or (_dir("answered") / f"{code}.json").exists():
        code = _new_code()
    since = _end_changed(entries, me) if IN_HOOK and me else ""
    filed = {**entries[0], "at": now, "session": me, **_record_end(me), **({"also": entries[1:]} if entries[1:] else {}),
             **({} if IN_HOOK else {"by": "shell"}), **_kept_call(entries), **({"since": since} if since else {})}
    if IN_HOOK:  # a request can hold a whole private message
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)
    paths.write_json(folder / f"{code}.json", filed)
    _row(filed, "asked")
    return code


def _end_changed(entries: list, me: str) -> str:
    """End this chat's asks, waiting or approved and unused, of the calls these entries ask for whose files, commits or
    remote tips have changed since, and say what changed since the newest of them. One of another chat, or one a shell
    filed, is left alone; a code that carried other requests beside such a one ends whole."""
    fresh, ended = {e["key"]: e["facts"] for e in entries if e.get("key")}, []
    for path in [p for name in ("requests", "effects", "grants") for p in _dir(name).glob("*.json")] if fresh else []:
        data = paths.read_json(path)
        if data.get("session") != me or data.get("shell") or data.get("by") == "shell":
            continue
        moved = [_moved(e["facts"], fresh[e["key"]]) for e in _entries(data)
                 if e.get("key") in fresh and e.get("facts") != fresh[e["key"]]]
        if moved:
            path.unlink(missing_ok=True)
            changed(data)
            ended.append((float(data.get("asked") or data.get("at") or 0), moved[0]))
    return max(ended)[1] if ended else ""


def _moved(old, new: dict) -> str:
    """What differs between the facts two asks of one call bound: which file's bytes, which commit, which remote tip."""
    said, old = [], old if isinstance(old, dict) else {}
    for name in FACTS:
        was, now = (side.get(name) if isinstance(side.get(name), dict) else {} for side in (old, new))
        for item in sorted(k for k in {*was, *now} if was.get(k) != now.get(k)):
            (ref, before), (there, after) = (str(side.get(item) or "").rpartition(" ")[::2] for side in (was, now))
            branch = (there or ref).replace("refs/remotes/", "", 1)
            what = (f"the remote branch {branch or 'tip'} in {short(item)}" if name == "tips" else f"the commit of {short(item)}")
            said.append(f"the bytes of {item}" if name == "files" else
                        f"{what} is {after[:10] or 'not readable'}, and was {before[:10] or 'not readable'}")
    return "; ".join(said[:6]) + (f"; and {len(said) - 6} more" if len(said) > 6 else "")


def short(place: str) -> str:
    """A checkout by its folder's name; `<branch> of <folder>` for a branch a push names there."""
    branch, sep, root = place.rpartition(" of /")
    return f"{branch} of {os.path.basename(root)}" if sep else os.path.basename(place)


def since_then(code: str) -> str:
    """For the hold of a request that replaced an ask of the same call: what changed; "" where it replaced none."""
    moved = paths.read_json(_request_file(code)).get("since")
    return f" Changed since this call was last asked for: {moved}. That ask, and any approval of it, has ended." if moved else ""


CALL: list = []  # while one call is judged (`one_code`): {"shown": the code its requests said, "entries": them, "code"}


@contextlib.contextmanager
def one_code(*, preview=False):
    """Every request filed inside joins the call's, so a call several checks hold asks the principal once (A5,
    2026-11-17). They are filed when it ends, and `code` is then the one they share, which replaces the `shown` one in
    what the call says; a call judged inside another joins the outer one's."""
    if CALL:
        yield CALL[0]
        return
    call = {"shown": "", "entries": [], "code": "", "preview": preview}
    CALL.append(call)
    try:
        yield call
    finally:
        CALL.clear()
        if call["entries"] and (not preview or call.get("present")):
            call["code"] = _file(call["entries"], call["shown"])


def previewing() -> bool:
    return bool(CALL and CALL[0].get("preview"))


def _entries(data: dict) -> list:
    """The requests one code carries: the first, then those listed beside it."""
    also = data.get("also") if isinstance(data.get("also"), list) else []
    return [e for e in [data, *also] if isinstance(e, dict) and isinstance(e.get("digest"), str) and e.get("kind")]


def _expire() -> None:
    """Remove records after their useful life (R8.3): a request at the end of its own window, a grant 15 minutes after it
    was made. A process that cannot write the sealed folder drops only the requests beside its state."""
    now, asks, spent = time.time(), _folders(), _dir("answered")
    for path in (p for folder in (*asks, _dir("grants"), _dir("effects"), spent) for p in folder.glob("*.json")):
        try:
            modified = path.stat().st_mtime
            if modified >= now - START_SECONDS:  # nothing ends sooner
                continue
            # A spent code stays reserved for as long as any request could wait, so no ended ask outlives its mark.
            if path.parent == spent and modified >= now - REPLY_SECONDS - 2 * START_SECONDS:
                continue
            data = paths.read_json(path) if path.parent in asks else {}
            # Retain an elapsed preview long enough for an on-time native reply to reach the hook.
            # Its original deadline still governs new answers.
            if data and float(data.get("at", 0)) <= now <= _ends(path.stem, data) + START_SECONDS:
                continue
            unanswered = path.parent in asks and not (spent / path.name).exists()
            if paths.remove(path):
                _outcome(path.stem, data if unanswered else {}, "expired")  # no answer came in its time: logged once it is gone
        except OSError:
            pass


TOLD_REACH = 8 << 20  # how far past a request's filing its chat's record is read for the agent naming its code
TO_PRINCIPAL = ("request_user_input", "request_user_input_async", "send_message_to_user_async")  # Codex: a card, a message


def _record_end(session_id: str) -> dict:
    """Where the asking chat's record ended when its request was filed: `told` reads on from there."""
    try:
        record = transcript({"session_id": session_id}) if session_id else ""
        return {"record_end": os.path.getsize(record)} if record else {}
    except OSError:
        return {}


def _said(record: dict) -> list:
    """The texts of a record line in which the agent speaks to the principal: its own message, or a question card it
    raised (Claude Code's assistant entry; Codex's assistant message item, its request for the principal's input and
    its message to them); never a tool's output, a hook's words, a subagent's or a message between agents."""
    body = record.get("payload") if isinstance(record.get("payload"), dict) else {}
    if record.get("type") == "assistant" and not record.get("isSidechain"):
        content = (record.get("message") or {}).get("content")
        blocks = content if isinstance(content, list) else [{"type": "text", "text": content}]
        return [str(b.get("text") or "") if b.get("type") == "text" else json.dumps(b.get("input"))
                for b in blocks if isinstance(b, dict) and (b.get("type") == "text" or b.get("name") == "AskUserQuestion")]
    if record.get("type") != "response_item":
        return []
    if body.get("type") == "function_call" and body.get("name") in TO_PRINCIPAL:
        return [str(body.get("arguments") or "")]
    content = body.get("content") if body.get("type") == "message" and body.get("role") == "assistant" else None
    return [str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "output_text"] if isinstance(
        content, list) else []


def told(code: str, data: dict, reached: list | None = None) -> float:
    """When the asking chat's own record first shows its agent naming this request's code to the principal: as the request
    keeps it (`keep_tellings`), else read on from where the record ended when the request was filed, or from where an
    earlier read ended (`read_to`); 0.0 where the TOLD_REACH bytes after the filing show none, the request names
    no position, or the record cannot be read. A hold the agent answered by another route was never an ask. Claude
    Code's and Codex's records are read; a chat in another harness shows no telling here. `reached` is given where the
    last whole line read ends."""
    if type(data.get("told")) in (float, int) and data["told"] > 0:
        return data["told"]
    filed, session, start = data.get("record_end"), str(data.get("session") or ""), data.get("read_to")
    if type(filed) is not int or filed < 0 or not session:
        return 0.0
    start = start if type(start) is int and start > filed else filed
    try:
        with open(transcript({"session_id": session}), "rb") as handle:
            handle.seek(max(0, start - 1))
            after = handle.read(max(0, filed + TOLD_REACH - start) + 1)
    except OSError:
        return 0.0
    if reached is not None:
        reached.append(max(start, max(0, start - 1) + after.rfind(b"\n") + 1))
    for line in after.split(b"\n")[1 if start else 0:] if code.encode() in after else []:  # a line the position cuts is not read
        if code.encode() in line:
            try:
                if any(code in text for text in _said(json.loads(line))):
                    return (_stamps(line.decode("utf-8", "replace")) or [float(data.get("at") or 0)])[0]
            except (ValueError, TypeError, AttributeError):
                continue
    return 0.0


TOLD_STEP = 1 << 16  # a request keeps how far its chat's record was read once this much more held no telling


def keep_tellings(codes) -> list:
    """Keep with each waiting request when its chat told the principal of it, the first time a prompt's hook finds that in
    the chat's record, so that no later mention of the code moves it and no later event reads for it again; where the
    record shows none yet, how far it was read. Only a request still there, unchanged and unanswered, is written.
    Returns the codes whose chats have told him."""
    known = []
    for code in codes:
        with contextlib.suppress(Exception):  # a time that cannot be kept is read again when it is needed
            file, reached = _request_file(code), []
            data = paths.read_json(file)
            when = told(code, data, reached)
            known += [code] if when else []
            if data.get("told") or not when and not (reached and reached[0] - max(data["record_end"], data.get("read_to", 0)) >= TOLD_STEP):
                continue
            with alone():
                if paths.read_json(file) == data and not (_dir("answered") / file.name).exists():
                    paths.write_json(file, {**data, **({"told": when} if when else {"read_to": reached[0]})})
                    if when:
                        _row(data, "told", told=when)
    return known


def waiting(me: str = "", codes=None) -> list:
    """What the principal has been asked and has not answered, in every chat but `me`: (session, kinds, asked, told,
    reply-by), the one that ends soonest first. No code and no summary leaves here: a code counts only in its own chat,
    and a summary is that chat's own text, which may be another workspace's."""
    now, rows = time.time(), []
    for code in pending() if codes is None else codes:
        data = paths.read_json(_request_file(code))
        session, asked = str(data.get("session") or ""), data.get("at")
        if (not session or session == me or type(asked) not in (float, int) or not asked <= now <= (ends := _ends(code, data))
                or (_dir("answered") / f"{code}.json").exists()):
            continue
        when = told(code, data)
        if when:
            rows.append((session, sorted({e["kind"] for e in _entries(data)}), asked, when, ends))
    return sorted(rows, key=lambda row: row[4])


def _row(data: dict, state: str, **times) -> None:
    """One line in outcomes.jsonl when a request (or the grant made of it) changes state: the state, its kinds, its chat
    and its times, never its code, its summary or any text of what it asks. An ask's rows share its chat and the time it
    was filed. A shell the sandbox confines cannot write it, and leaves none."""
    with contextlib.suppress(Exception):  # a count never costs a decision
        asked = data["asked"] if "asked" in data else data["at"]
        kinds = sorted({e["kind"] for e in _entries(data)})
        if not kinds or type(asked) not in (float, int):
            return
        row = {"outcome": state, "kinds": kinds, "session": data.get("session", ""), "asked": asked, "told": 0.0,
               "at": time.time(), **times, **({"shell": True} if data.get("by") == "shell" or data.get("shell") else {})}
        with open(_dir("outcomes.jsonl"), "a", encoding="utf-8") as log:
            log.write(json.dumps(row) + "\n")


def _outcome(code: str, data: dict, outcome: str, typed: float = 0.0) -> None:
    """The row of a request settled, after the row of its telling where no prompt's hook had kept one. `stats` counts them,
    so the share of asks that ran out of time is read from the guard's own record (until 5.74.0 an expired request left
    none). A reply typed after the window is `late`; one that comes when the window and its 15 minutes' grace are over
    finds no request to answer, and its request is counted `expired`."""
    when = told(code, data) if _entries(data) else 0.0
    if when and not data.get("told"):
        _row(data, "told", told=when)
    _row(data, outcome, told=when, **({"typed": typed} if typed else {}))


def changed(data) -> None:
    """The row of an ask, waiting or approved, that ended because what it depends on changed: `data` is the request's record
    or its grant's, as an object or as the bytes of its file. It writes the row alone; the caller ends the ask."""
    with contextlib.suppress(ValueError, TypeError):
        _row(data if isinstance(data, dict) else json.loads(data), "changed")


def _asks_since(since: float) -> list:
    """Each ask settled since then, joined from its rows: its kinds, when it was told, typed and used, and how it ended."""
    asks: dict = {}
    with contextlib.suppress(OSError), open(_dir("outcomes.jsonl"), encoding="utf-8") as log:
        for line in log:
            with contextlib.suppress(ValueError, TypeError, KeyError, AttributeError):
                row = json.loads(line)
                state, at, asked, kinds = row["outcome"], float(row["at"]), float(row["asked"]), set(row["kinds"])
                when, typed = float(row.get("told") or 0), float(row.get("typed") or 0)
                ask = asks.setdefault((row.get("session"), asked), {"asked": asked, "kinds": set(), "told": 0.0, "typed": 0.0,
                                                                    "used": 0.0, "filed": False, "end": "", "at": 0.0})
                ask["kinds"] |= kinds
                ask["told"] = ask["told"] or when
                if state == "asked":
                    ask["filed"] = True
                elif state in ("used", "returned"):  # returned: the call it let through was held by another check
                    ask["used"], ask["typed"] = (ask["used"] or at) if state == "used" else 0.0, typed or ask["typed"]
                elif state != "told":
                    ask.update(end=state, at=at, typed=ask["typed"] or typed)
    return [ask for ask in asks.values() if ask["end"] and ask["at"] >= since and ask["asked"] > 0]


def _spread(times: list, bound: float) -> tuple:
    """(the median of these times, in minutes; the share of them within `bound` seconds, in percent)."""
    times, half = sorted(times), len(times) // 2
    return (times[half] + times[-half - 1]) / 120, 100 * sum(1 for t in times if t <= bound) / len(times)


def stats(days: float = 30.0) -> list:
    """What became of the requests settled in the last `days`, as lines to print: how many the principal was asked, how
    each ended, how many ran out of time, by kind, how long an answer took, how long an approved action took to start,
    and how many approvals were never used. An approval whose filing left no row (one before the rows of use began, or a
    confined shell's) or that no action spends (STANDING) is left out of the last two."""
    settled, lost = _asks_since(time.time() - days * 86400), ("expired", "late")
    asks = [a for a in settled if a["told"] or a["end"] != "expired"]  # he was told, or he answered
    missed = [a for a in asks if a["end"] in lost]
    waits = [max(0.0, a["typed"] - (a["told"] or a["asked"])) for a in asks if a["end"] not in lost + ("withdrawn", "delayed") and a["typed"]]
    due = [a for a in asks if a["filed"] and a["kinds"] - STANDING and (a["used"] or a["end"] in ("granted", "delayed")
                                                                       and time.time() > a["typed"] + START_SECONDS)]
    starts = [max(0.0, a["used"] - a["typed"]) for a in due if a["used"]]
    said = [f"Requests settled in the last {days:g} day(s): {len(settled)}. The principal was asked {len(asks)}; "
            f"{len(settled) - len(asks)} hold(s) show no ask in the chat's record."]
    said += [f"  {name}: {count}" for name in ("granted", "expired", "late", "rejected", "withdrawn", "changed", "delayed")
             for count in [sum(1 for a in asks if a["end"] == name)] if count]
    if asks:
        said.append(f"Ran out of time: {len(missed)} of {len(asks)} ({100 * len(missed) / len(asks):.0f}%).")
        said += [f"  {kind}: asked {len(of)}, ran out of time {sum(1 for a in of if a['end'] in lost)}"
                 for kind in sorted({k for a in asks for k in a["kinds"]}) for of in [[a for a in asks if kind in a["kinds"]]]]
    if waits:
        said.append("Answered in a median {:.1f} min; {:.0f}% within 15 min.".format(*_spread(waits, 900)))
    if starts:
        said.append("Used a median {:.1f} min after the approval; {:.0f}% within 3 min.".format(*_spread(starts, 180)))
    if due:
        said.append(f"Approved and never used: {len(due) - len(starts)} of {len(due)}.")
    return said


def typed_text(prompt: str) -> str:
    """The prompt without the blocks a harness wrapped into it, such as a background task's report (2026-10-20: a
    helper's report quoting the guard reached this hook as a prompt). What a wrapper holds can carry the wrapper's
    own closing tag (in a comment, a quoted report, on purpose), so no pairing of tags says where a block ends:
    everything from a name's first opening tag to its last closing tag goes, and a mark stands where it was so no
    list runs across it. One pass over the tags, so a long prompt cannot stall the hook (2026-11-11: removing
    blocks one pattern match at a time took seconds on 300,000 characters)."""
    prompt, first, last = prompt or "", {}, {}
    for tag in TAG.finditer(prompt):
        if tag[3]:
            first.setdefault(tag[3].lower(), tag.start())
        elif tag[2].lower() in first:
            last[tag[2].lower()] = tag.end()
    kept, at = [], 0
    for start, end in sorted((first[name], end) for name, end in last.items()):
        if start >= at:
            kept.append(prompt[at:start])
        at = max(at, end)
    return CUT.join(kept + [prompt[at:]])


# R10 (2026-11-27): the principal asked for a review before approving a send, naming its displayed code in the question,
# and the question granted it. A list now counts only on a line that is a plain approval: since the line's last sentence
# end, nothing before its first approve but yes, ok, please and the like, a list's mark or markup; no quotation open
# before it and no quoted line; and no question mark and no word that makes it conditional, changes it or puts it off
# where it bears on the line: in its paragraph, or for a list's item in the item and the lines before the list, since
# each item answers its own question. Several codes after one approve, and several approvals on one line, still count.
PLAIN = LazyPattern(r"(?:[\s*_~`/\u2022\u00b7.,:;!()\[\]\u2013\u2014-]|<[^<>\n]*>|\d{1,3}[.)]|(?:yes|yeah|yep|yup|ok|okay|"
                   r"sure|please|pls|fine|good|great|perfect|thanks|thank you|alright|all right|go ahead|looks good|"
                   r"lgtm|confirmed|also|and|no|i|hereby)\b)*", re.IGNORECASE)
DOUBT = LazyPattern(r"[?\uff1f]|\b(?:if|unless|but|except|once|when|whenever|after|before|until|till|provided|providing|"
                   r"assuming|pending|whether|though|although|however|instead|otherwise|wait|hold|later|first|yet|maybe|"
                   r"perhaps|should|would|could|might|reject|withdraw)\b", re.IGNORECASE)
ENDS = LazyPattern(r"[.!?;:](?=\s)")  # where a sentence ends inside a line
QUOTES = ("\u201c\u201d", "\u00ab\u00bb", "\u2018\u2019")  # an opening mark with no closing one after it: a quotation is open
ITEM = LazyPattern(r"(?m)^[ \t]*(?:\d{1,3}[.)]|[-*\u2022])[ \t]")  # a line that starts a list's item


def typed_codes(prompt: str) -> list[str]:
    """The codes the principal approved in what they typed. One "approve" may carry several (2026-11-11: nine were
    typed after the word and eight were passed over). A negation before the word approves nothing, and neither does a
    line that is no plain approval (R10): the line's first approve decides for the line. Each line and paragraph is
    found once, and what a paragraph's words say is read once, so a long prompt is read in one pass."""
    text, found, plain, seen = typed_text(prompt), [], {}, {}
    ends = [m.start() for m in re.finditer("\n", text)] + [len(text)]
    tops = [m.end() for m in re.finditer(r"\n[ \t\u00a0]*\n", text)] + [len(text) + 1]  # where each later paragraph starts
    line = para = 0
    for m in CODE.finditer(text):
        while ends[line] < m.start():
            line += 1
        begin = ends[line - 1] + 1 if line else 0
        if begin not in plain:
            while tops[para] <= m.start():
                para += 1
            span = (tops[para - 1] if para else 0, min(tops[para], len(text)), begin, ends[line])
            plain[begin] = not m[1] and _plain(text[begin:m.start()]) and not _doubted(text, span, seen)
        found += re.findall(ONE, m[2], re.IGNORECASE) if plain[begin] and not m[1] else []
    return list(dict.fromkeys(code.lower() for code in found))


def _plain(lead: str) -> bool:
    """Whether what stands before a line's first approve leaves the line a plain approval (R10): no quoted line, no
    quotation left open, and since the line's last sentence end only yes, ok, please and the like, a list's mark or markup."""
    if lead.lstrip().startswith(">") or lead.count('"') % 2 or any(lead.count(a) > lead.count(b) for a, b in QUOTES):
        return False
    return bool(PLAIN.fullmatch(lead[max((e.end() for e in ENDS.finditer(lead)), default=0):]))


def _doubted(text: str, span: tuple, seen: dict) -> bool:
    """Whether a question mark or a doubting word bears on the line `span` names (its paragraph's top and bottom, its own
    start and end): anywhere in the paragraph, or for a list's item in the item and the lines before the list. What a
    paragraph says, and what the lines before its list say, is read once (`seen`)."""
    top, bottom, begin, end = span
    if top not in seen:
        first = ITEM.search(text, top, bottom)
        seen[top] = (bool(DOUBT.search(text, top, bottom)), bool(first and DOUBT.search(text, top, first.start())))
    if not ITEM.match(text, begin):
        return seen[top][0]
    after = ITEM.search(text, end + 1, bottom)
    return seen[top][1] or bool(DOUBT.search(text, begin, after.start() if after else bottom))


# A Codex question card's answer reaches the prompt hook, and the session's record, inside one block its client writes:
# a JSON list of {"questionItemId", "question", "answer"} (Codex 0.162, 2026-11-19). `typed_text` drops the block whole,
# since the question is the agent's words. The answer is the principal's (Rajiv, 2026-11-19: "allow approval codes from
# inside cards as well as long as the approval code is sent by me"): a code in it counts when the record shows the call
# that asked and none of the options that call offered carries the code, since a picked option is the agent's words. A
# reply counts only standing alone, and only in the turn that asked its question or in one a card's answer began (R12,
# 2026-11-29): the prompt hook reads the turn from its payload and the check at the spend from the record's message, and
# each finds where the question was asked and how that turn began in the record. The check had asked instead for the id
# of the client that sent the message, and Codex's iPhone app sends a card's answer with none, so a genuine answer was
# granted, then refused. An automation's heartbeat, whose words an agent sets (review round 1 of 5.27.1, finding 1), a
# command line's prompt and an app's tool each open a turn of their own, which counts for nothing.
CARD = "send_user_message_question_reply"
CARD_TURN = "send_user_message_async_question"  # what Codex records as beginning a turn that a card's answer began
CARD_REACH = 64 << 20  # how far back the record is read for an asking call or a turn's start: one before counts for nothing
CARDS: dict = {}  # the last answer read, by prompt and record as it stood: the hook asks for it twice
# A39 (2026-12-01): in Codex a typed code counts only in a turn the principal began. Codex begins turns for more than his
# typing (`codex queue` from any shell, `codex exec`, an automation's heartbeat, an app's tool, a plugin's suggestion, its
# reviewer, another agent), and records what began each before the prompt hook runs: the `task_started` event's
# `turn_attribution` names the trigger, and the parent turn and agent of one an agent began. Read on the principal's Mac,
# these three alone are his typing; `queue` is his queued follow-up and `codex queue` alike, and a client id proves
# nothing. Any other trigger, one synthesis does not know, and a start that names none (an older Codex's) grant nothing.
TYPED_TURNS = ("composer", "remote_ios", CARD_TURN)  # typed in the Codex app or its iPhone app, or a card's answer
AGENT = "agent"  # what `began` says of a turn another agent began, under whatever trigger its root turn carries
BEGUN_BY = {"queue": "a queued message, which `codex queue` run from any shell makes too", "exec": "`codex exec`, a command line "
            "any script can run", "automation_heartbeat_scheduled": "an automation's heartbeat", "app_tool_send_message":
            "an app's tool", "plugin_suggestion_connected": "a plugin's suggestion", "guardian_review": "Codex's reviewer",
            AGENT: "another agent"}
BEGUN: dict = {}  # the last turn's start read, by record as it stood: each hook asks for it more than once


def card_answers(prompt: str) -> list:
    """(the asking call's id, the question's place in it, the answer) for each answer in a question card's reply, read as
    the client writes it: the whole text is the one block, and all between its tags one JSON list, so a question that
    quotes a tag stays inside its own string. A block inside other text, or a reply of any other shape, gives none."""
    text = (prompt or "").strip()
    if not (text.startswith(f"<{CARD}>") and text.endswith(f"</{CARD}>")):
        return []
    try:
        items = json.loads(text[len(CARD) + 2:-len(CARD) - 3])
    except ValueError:
        return []
    found = []
    for item in items if isinstance(items, list) and items else [None]:
        try:
            name, call, at = json.loads(item["questionItemId"])
        except (TypeError, KeyError, ValueError):
            return []
        if not (name in ("request_user_input", "request_user_input_async") and isinstance(call, str) and type(at) is int and at >= 0
                and isinstance(item.get("answer"), str)):
            return []
        found.append((call, at, item["answer"]))
    return found


def _offered(transcript_path: str, call: str, at: int, turn: str) -> list | None:
    """The options offered with the question an answer is to, read from the record's request for it, each as its text;
    None when the record, read back CARD_REACH from its end, does not show that request, or shows it made in a turn other
    than `turn`, the one the answer came in, when no card's answer began that one (R12)."""
    begun = ""
    try:
        for line in _lines_back(transcript_path, stop=max(0, os.path.getsize(transcript_path) - CARD_REACH)):
            if turn in line and "task_started" in line and not begun:  # a later turn starts after the question was asked
                body = json.loads(line).get("payload") or {}
                said = body.get("turn_attribution") if body.get("type") == "task_started" and body.get("turn_id") == turn else {}
                begun = str(said.get("turn_trigger") or "") if isinstance(said, dict) else ""
            if call in line and "request_user_input" in line:
                body = json.loads(line).get("payload") or {}
                if (body.get("type") == "function_call" and body.get("call_id") == call
                        and body.get("name") in ("request_user_input", "request_user_input_async")):
                    made = (body.get("internal_chat_message_metadata_passthrough") or {}).get("turn_id")
                    offered = json.loads(body.get("arguments") or "{}")["questions"][at].get("options") or []
                    return ([o if isinstance(o, str) else json.dumps(o) for o in offered] if isinstance(offered, list)
                            and (made == turn or begun == CARD_TURN) else None)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        return None
    return None


def card_codes(prompt: str, transcript_path: str, turn: str) -> list[str]:
    """The codes the principal typed into question cards' answers (CARD): none from an answer whose asking call the
    record does not show, nor one that any option it offered carries, nor one that came in `turn` (the prompt hook's
    payload names it, the record's message for the check at the spend) when that turn neither asked the question nor was
    begun by a card's answer (R12)."""
    if f"<{CARD}>" not in (prompt or "") or not turn or not transcript_path or not os.path.isfile(transcript_path):
        return []
    state = os.stat(transcript_path)
    key = (prompt, transcript_path, turn, state.st_size, state.st_mtime_ns)
    if key not in CARDS:
        codes = []
        for call, at, answer in card_answers(prompt):
            offered = _offered(transcript_path, call, at, turn)
            codes += [c for c in typed_codes(answer) if offered is not None and not any(c in o.lower() for o in offered)
                      and c in prompt.lower()]  # as typed: no client escapes a letter or a digit
        CARDS.clear()
        CARDS[key] = list(dict.fromkeys(codes))
    return CARDS[key]


def began(transcript_path: str, turn: str) -> str:
    """What began `turn`, as its start in the record says (A39): the trigger Codex names; AGENT for one another agent
    began (its start names an agent, or a parent turn under the principal's trigger); "" where the record, read back
    CARD_REACH from its end, shows no start of the turn that names a trigger."""
    try:
        state = os.stat(transcript_path) if turn and transcript_path else None
    except OSError:
        state = None
    key = (transcript_path, turn, state.st_size, state.st_mtime_ns) if state else None
    if key and key not in BEGUN:
        found = ""
        try:
            for line in _lines_back(transcript_path, stop=max(0, state.st_size - CARD_REACH)):
                body = json.loads(line).get("payload") or {} if turn in line and "task_started" in line else {}
                if body.get("type") == "task_started" and body.get("turn_id") == turn:
                    said = body.get("turn_attribution") if isinstance(body.get("turn_attribution"), dict) else {}
                    found = str(said.get("turn_trigger") or "")
                    found = AGENT if found and (said.get("initiating_agent_path") or said.get("parent_turn_id") and found in TYPED_TURNS) else found
                    break
        except (OSError, ValueError, TypeError, AttributeError):
            found = ""
        BEGUN.clear()
        BEGUN[key] = found
    return BEGUN[key] if key else ""


def begun_by(trigger: str) -> str:
    """What began a turn, in words, for the note on a code typed in a turn the principal did not begin (A39)."""
    return (BEGUN_BY.get(trigger) or f"`{trigger}`, which synthesis does not know as the principal's typing" if trigger
            else "nothing the record shows: it holds no start of the turn that names its trigger")


def counted(prompt: str, transcript_path: str, turn: str, codex: bool) -> list[str]:
    """The codes a prompt grants: typed as a plain approval (`typed_codes`), in Codex only in a turn the principal began
    (`began`, A39), and typed into a question card's answer by that answer's own rule (`card_codes`, R12)."""
    typed = typed_codes(prompt)
    typed = typed if not (codex and typed) or began(transcript_path, turn) in TYPED_TURNS else []
    return list(dict.fromkeys(typed + card_codes(prompt, transcript_path, turn)))


def mentioned(prompt: str) -> list[str]:
    """Every word shaped like a code anywhere in the message, tags and wrapped blocks included: it grants nothing,
    and it lets the hook name a pending code that was in the message and did not take."""
    return list(dict.fromkeys(code.lower() for code in re.findall(rf"\b{ONE}", prompt or "", re.IGNORECASE)))


def withdraw_from_prompt(prompt, record, me, turn, codex):
    """Withdraw only an exact, affirmative instruction in this chat, before dispatch."""
    if not me or not ("withdraw" in prompt.lower() or "reject" in prompt.lower()):
        return []
    decision = rf"(?P<bold>\*\*)?(?P<tick>\x60)?(withdraw|reject){GAP}+({CODE_LIST})(?(tick)\x60)(?(bold)\*\*)"
    match = re.fullmatch(decision, prompt.strip(), re.IGNORECASE)
    if match and codex and began(record, turn) not in TYPED_TURNS:
        return ["The chat cannot identify who sent that withdrawal. Hold the action while the principal confirms it in a free-text card showing the original preview."]
    if not match and record and turn:
        answers = card_answers(prompt)
        if len(answers) == 1:
            call, at, text = answers[0]
            match = re.fullmatch(decision, text.strip(), re.IGNORECASE)
            if match and _offered(record, call, at, turn) != []:
                return []  # cancellation cards, like the preferred approval card, ask for free text
    if not match:
        return []
    codes = dict.fromkeys(re.findall(ONE, match[4].lower()))
    with alone():
        return [_withdraw_one(code, me, match[3].lower() == "reject") for code in codes]


def age(since: float) -> str:
    """How long ago, in minutes, or in hours from two of them on."""
    minutes = max(0, int((time.time() - since) // 60))
    return f"{minutes // 60} h" if minutes >= 120 else f"{minutes} min"


def withdraw_asks(me: str, keys=None) -> list:
    """Withdraw a chat's own asks: each request of its that can still be answered and each approval not yet used, or only
    those of the action whose requests have exactly these digests (for a request that binds FACTS, the key of its call,
    so that an ask is found after they change). A line for each says its kind and age, never its code."""
    asks, granted, said = {}, {}, []
    with alone():
        for code in pending():
            data = paths.read_json(_request_file(code))
            if me and data.get("session") == me and reply_deadline(code, me):
                asks[code] = (_entries(data), data["at"], "waiting")
        for path in (p for folder in ("grants", "effects") for p in sorted(_dir(folder).glob("*.json"))):
            data = paths.read_json(path)
            if me and data.get("session") == me and not _withdrawn(data):
                granted.setdefault(data["code"], []).append(data)
        asks.update((code, (each, float(each[0].get("asked") or 0), "approved, not used")) for code, each in granted.items())
        for code, (entries, asked, state) in asks.items():
            has = {e.get("key") or e.get("digest") for e in entries}
            if keys is None or keys and (has <= keys if code in granted else has == keys):  # a part of an approval may be used
                _withdraw_one(code, me, reject=False)
                said.append(f"{', '.join(sorted({str(e.get('kind')) for e in entries}))}, asked {age(asked)} ago ({state})")
    return said


def _withdraw_one(code, me, reject):
    """Under the dispatch lock, report the outcome of each code independently."""
    marker = _dir("answered") / f"{code}.json"
    request_file = _request_file(code)
    pending_data, prior = paths.read_json(request_file), paths.read_json(marker)
    files = [path for folder in ("grants", "effects") for path in _dir(folder).glob("*.json")
             if (data := paths.read_json(path)).get("code") == code and data.get("session") == me]
    if pending_data.get("session") == me:
        files.append(request_file)
        _outcome(code, pending_data, "rejected" if reject else "withdrawn", time.time())
    elif files:  # approved and not yet used
        _row(paths.read_json(files[0]), "rejected" if reject else "withdrawn")
    if not files:
        if prior.get("session") == me:
            if prior.get("withdrawn"):
                return f"Withdrawal of {code} was already recorded."
            # A guard can still return an unused reservation. A dispatched action may already have run.
            paths.write_json(marker, {"session": me, "withdrawn": True, "check_dispatch": True, "left": []})
        return f"No action is waiting on {code} in this chat. Check the provider receipt if it already started."
    paths.write_json(marker, {"session": me, "withdrawn": True, "rejected": reject, "left": []})
    for file in files:
        paths.remove(file)
    if reject:
        return f"Rejected {code} before dispatch. Do not retry or request the same action again."
    return f"Withdrew approval {code} before dispatch."


def grant_from_prompt(prompt: str, transcript_path: str = "", session_id: str = "", turn: str = "", codex: bool = False,
                      held: list | None = None, dsh: bool = False) -> list[str]:
    """Grant every pending request whose code the prompt carries, each with where the session's record ended when the
    principal typed, so that finding his prompt reads only from there, and the session it was typed in; a card's answer,
    and in Codex a typed code, by the turn the harness says it came in (`turn`, R12 and A39: `counted`). A request of a
    kind in EFFECTS waits in effects/ for the hook to apply it. Returns the summaries granted, a shell's named as one. In
    dsh, which records a prompt only after this hook has read it, a code that reaches it past its deadline expires (`again`)."""
    said, me = [], session_id or paths.session_id()
    try:
        ended = {"record_at": os.path.getsize(transcript_path)} if transcript_path and os.path.isfile(transcript_path) else {}
    except OSError:
        ended = {}
    codes = counted(prompt, transcript_path, turn, codex)
    if not codes:
        return []
    with alone():
        for code in codes:
            said += _receive(code, me, transcript_path, ended, held, dsh)
    return said


def _acknowledged(data: dict, now: float, shell: bool) -> tuple:
    """(how long ago the approved action was asked for; past 15 minutes, what the chat does first and the exact call the
    guard kept with the ask, so that nothing rests on the chat's memory of it). A shell's own words are never repeated as it."""
    age = max(0, int(now - float(data.get("at", now))) // 60)
    asked = f", asked {f'{age // 60} h {age % 60} min' if age >= 60 else f'{age} min' if age else 'less than a minute'} ago"
    if now - float(data.get("at", now)) <= START_SECONDS:
        return asked, ""
    call = data.get("call") if not shell and isinstance(data.get("call"), dict) else {}
    then = (" Read the live thread first: if it moved since the ask, do not send, and come back with the difference."
            if any(e["kind"].split("-")[0] == "send" for e in _entries(data)) else "")
    if "input" in call:
        then += f" Make this exact call, unchanged: {_call_text(call)}"
    elif call:
        then += (f" The call to {call.get('tool')} was too large to keep, or types words, which are never kept ({call.get('size')} bytes of JSON, SHA-256 {call.get('sha256')}): "
                 "make it unchanged from the preview shown with the ask.")
    return asked, then


def _receive(code, me, transcript_path, ended, held, dsh=False):
    """Receive each reply independently. Only the harness record can authorize dispatch."""
    now = time.time()
    pending_file = _request_file(code)
    data = paths.read_json(pending_file)
    answered_file = _dir("answered") / f"{code}.json"
    prior = paths.read_json(answered_file)
    if (prior and (not prior.get("left") or not _owned(prior, me))) or not _owned(data, me):
        if held is not None and data and not _owned(data, me):
            held.append("That request belongs to another chat. Its original preview is still available there.")
        return []
    asked, ends = float(data.get("at", 0)), _ends(code, data)
    if data and (not asked <= now < ends + START_SECONDS or dsh and now >= ends):
        if held is not None:
            held.append(again(code) if dsh else f"Code {code} has expired. A new preview is required.")
        if dsh:  # no record of it can be on time, so the code is spent and its request goes, as an expired one does
            _outcome(code, data, "late", now)
            paths.write_json(answered_file, {"session": me, "left": []})
            _drop(pending_file)
        return []
    shell, said = pending_file.parent == paths.requests(), []
    late, typed = now >= ends, now
    decision = {"code": code, "asked": asked, "until": ends, "at": now, "session": me, "shell": shell, **ended,
                **({"moment": True} if _tied(data) else {})}
    verified, (age, then) = not late, _acknowledged(data, now, shell) if held is not None else ("", "")
    if data and late:
        decision["delayed"] = True
        shown, _, reason = _backing(decision, {"session_id": me, "transcript_path": transcript_path})
        verified, typed = bool(shown), shown[0] if shown else now
        if not verified and held is not None:
            held.append(f"Code {code}: {reason}. Only a recorded on-time submission can be used.")
        if reason == EXPIRED:
            _outcome(code, data, "late", now)
            paths.write_json(answered_file, {"session": me, "left": []})
            _drop(pending_file)
            return []
    for entry in _entries(data):
        if prior and entry["digest"] not in prior["left"]:
            continue
        if shell and entry["kind"] in SEALED_SENDS:
            if held is not None:
                held.append("This send scope needs a preview from the installed guard. Prepare it again in this chat.")
            continue
        effect = entry["kind"] in EFFECTS and digest(entry["kind"], entry.get("subject")) == entry["digest"]
        target = _decision_file("effects" if effect else "grants", entry["digest"], me)
        if target.exists():
            previous = paths.read_json(target)
            if not _owned(previous, me) or (not verified and not (
                    _same_decision(previous, me, entry["kind"], entry["digest"]) and
                    now > _until(previous) + START_SECONDS)):
                continue  # a delayed reply can replace only a decision past both possible windows
        paths.write_json(target, {**(entry if effect else {}), "kind": entry["kind"], "digest": entry["digest"],
                                  "summary": entry.get("summary", ""), **{k: entry[k] for k in ("key", "facts") if k in entry},
                                  **decision})
        if verified:
            label = f" (code {code})" if held is not None else ""
            said.append(entry.get("summary", "") + SHELL * shell + label + age)
    if said and then:
        said[-1] += "." + then
    _outcome(code, data, "granted" if verified else "delayed", typed)
    paths.write_json(answered_file, {"left": [], "session": me})
    _drop(pending_file)
    return said


def _drop(pending: Path) -> None:
    """Take an answered request away. Its answer is on record already, so a folder it cannot be taken from (a shell writes
    there, and can put a link in its place) costs the answer nothing: the code is spent, whatever still lies there."""
    with contextlib.suppress(OSError):
        paths.remove(pending)


def transcript(session: dict | None) -> str:
    """The harness's record of this session: the hook payload's transcript_path, else the path the prompt hook recorded
    for this session's id in the state folder, where it lies inside the folders recorded beside it. Never one found
    through folders the caller's environment names, which an agent's own command sets (review of 5.22.1, finding 13;
    round 4 of 5.23.1's approval fix, finding 1: a program pointed the path at a record it wrote, and a script's own
    check read the principal's prompt there). A session no prompt of the principal's reached has none."""
    given = str((session or {}).get("transcript_path") or "")
    sid = paths.session_id(session)
    if given or not re.fullmatch(r"[\w.-]+", sid):
        return given
    if paths.harness(session) == "dsh":  # dsh hands its hooks no log path: the log is found by the session's id (C9)
        from synthesis import dsh
        return dsh.record(sid)
    record = paths.read_json(_dir("records") / f"{sid}.json") or ({} if paths.moved() else paths.read_json(
        paths.state() / "transcripts" / f"{sid}.json"))  # until the move, where the release running keeps it (install)
    recorded = str(record.get("path") or "")
    folders = record["folders"] if "folders" in record else _account_folders()  # a note 5.23's prompt hook wrote names none
    return recorded if os.path.isfile(recorded) and _kept_by_a_harness(recorded, folders) else ""


def _account_folders() -> dict:
    """Each harness's folders under the account's own home, where a note 5.23's prompt hook wrote may lie (A9), and the
    records of each other Claude account's folder the config names (C2), its `~/` read as that home too; none for an
    account the user database does not know (the integration review of 5.24.1)."""
    try:
        home = paths.account_home()
    except KeyError:
        return {}
    return {"claude-code": home / ".claude" / "projects", "codex": home / ".codex" / "sessions", "codex-archived": home /
            ".codex" / "archived_sessions", "muse": home / ".local" / "share" / "muse" / "sessions",
            "desktop": home / "Library" / "Application Support" / "Claude" / "local-agent-mode-sessions", **_homes_records(home)}


def _homes_records(home=None) -> dict:
    """{a name: the records folder} of each other Claude account's folder the config names, `~/` read as `home` (default:
    this home); none where the config cannot be read."""
    try:
        return {f"claude-code {other}": other / "projects" for other in paths.claude_homes(paths.config(), home)}
    except (OSError, ValueError):
        return {}


def remember(session_id: str, transcript_path: str) -> None:
    """Record where the harness keeps a session's transcript, as its prompt hook names it, for a command that session
    runs, with the folders each harness keeps its records in as this process's environment names them, and those of
    each Claude home the config names (C2). The prompt hook records them: the harness starts it, with the harness's own
    environment, which no agent's command sets, while a check a script enters runs inside the agent's command, which
    can name any folder as a harness's for itself. The sealed approvals folder holds them, which only the hook writes."""
    if re.fullmatch(r"[\w.-]+", str(session_id or "")) and transcript_path and os.path.isabs(str(transcript_path)):
        record = {"path": str(transcript_path), "folders": {**{name: str(root) for name, root in paths.transcript_roots().items()},
                                                            "codex-archived": str(paths.codex_home() / "archived_sessions"),  # as sessions.natives reads them
                                                            "desktop": str(paths.desktop_dir() / "local-agent-mode-sessions"),
                                                            **{name: str(root) for name, root in _homes_records().items()}}}
        if paths.read_json(_dir("records") / f"{session_id}.json") != record:
            paths.write_json(_dir("records") / f"{session_id}.json", record)


def _kept_by_a_harness(path: str, folders) -> bool:
    """Whether a path, where it really leads, lies inside one of the folders the prompt hook recorded: a harness's own,
    or, under the desktop app's, an agent-mode session's records (`<account>/<org>/local_<session>/.claude/projects`),
    never another file of that session. A note 5.23's prompt hook wrote names none: `transcript` reads it against each
    harness's folders under the account's own home, which no variable a command sets can move (A9)."""
    real = os.path.realpath(path)
    for name, root in folders.items() if isinstance(folders, dict) else ():
        base = os.path.realpath(str(root))
        below = os.path.relpath(paths.spelled(real), paths.spelled(base)).split(os.sep) if paths.inside(real, base) and real != base else []
        if below and (name != "desktop" or (len(below) > 5 and below[2].startswith("local_") and below[3:5] == [".claude", "projects"])):
            return True
    return False


def _prompt(record: dict, session_id: str) -> tuple[float, list]:
    """(time, its blocks of text) when a transcript line is a prompt the principal typed, else (0, []).
    Claude Code: a user entry, or a prompt typed while the agent worked, from a human; never meta, a
    subagent's, a compaction summary or a tool result. Codex: the user's own message item, never a tool
    output or a hook's prompt. Muse: a chat intent accepted on this session's main surface. Each block is
    read by itself, and a block marked as not the principal's is left out as a whole record would be."""
    body = record.get("payload") if isinstance(record.get("payload"), dict) else {}
    item, queued = body.get("item") or {}, record.get("attachment") or {}
    if record.get("type") == "user":
        entry, content = record, (record.get("message") or {}).get("content")
    elif record.get("type") == "attachment" and queued.get("type") == "queued_command" and queued.get("commandMode") == "prompt":
        entry, content = queued, queued.get("prompt")
    elif record.get("type") == "event_msg" and (body.get("type") == "user_message" or item.get("type") == "UserMessage"):
        entry, content = record, body.get("message") if body.get("type") == "user_message" else item.get("content")
    elif (record.get("payload_type") == "runtime.user_intent.accepted" and body.get("surface") == "main"
          and (body.get("semantic_kind") or {}).get("kind") == "chat" and body.get("source_session_id") in (None, session_id)):
        entry, content = record, body.get("refill_blocks")
    else:
        return 0.0, []
    blocks = [{"text": b} if isinstance(b, str) else b for b in (content if isinstance(content, list) else [content])]
    blocks = [b for b in blocks if isinstance(b, dict)]

    def machine(part: dict) -> bool:
        origin = part.get("origin")
        return any(part.get(k) for k in NOT_TYPED) or (isinstance(origin, dict) and origin.get("kind") != "human")
    if ((session_id and record.get("sessionId") and record["sessionId"] != session_id)
            or machine(entry) or any(b.get("type") == "tool_result" for b in blocks)):
        return 0.0, []
    texts = [str(b.get("text") or "") for b in blocks if not machine(b)]
    stamp = record.get("timestamp") or record.get("recorded_at")
    if isinstance(stamp, (int, float)):
        return stamp / 1e6, texts  # Muse records microseconds
    from datetime import datetime
    return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp(), texts


STAMP = LazyPattern(r'"(?:timestamp|recorded_at)"\s*:\s*(?:"([^"]{10,40})"|(\d{10,19}))')
OLD_RUN, SLACK_SECONDS = 200, 600  # with no position: this many lines in a row, older than the window by this much, end it
MARGIN = 16 << 20  # read this far before the position the grant records: the prompt line may be written before the hook runs


def _stamps(line: str) -> list:
    """Every time a record line carries, as seconds, nested ones included: ISO times, and numbers read by their length
    (seconds, milliseconds, Muse's microseconds, nanoseconds)."""
    from datetime import datetime
    found = []
    for iso, number in STAMP.findall(line):
        try:
            found.append(int(number) / 10 ** (3 * min(3, max(0, (len(number) - 9) // 3))) if number
                         else datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())
        except (ValueError, OverflowError):
            continue
    return found


def _lines_back(transcript_path: str, block: int = 1 << 20, stop: int = 0):
    """A record's lines from its end back to the line that holds the byte `stop`, newest first, that line whole even when
    it began before `stop` (review round 2 of the spend order, finding 3: a prompt line longer than the margin was cut).
    A line longer than a block is kept as its pieces and joined once, so reading it costs its length, not its square."""
    with open(transcript_path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        at, tail = handle.tell(), []  # tail: the pieces of the line being read backward, the latest piece first
        while at > stop:
            step = min(block, at - stop)
            at -= step
            handle.seek(at)
            data = handle.read(step)
            if b"\n" not in data:
                tail.append(data)
                continue
            lines = data.split(b"\n")
            newest = lines[-1] + b"".join(reversed(tail))
            if newest.strip():
                yield newest.decode("utf-8", "replace")
            for raw in reversed(lines[1:-1]):
                if raw.strip():
                    yield raw.decode("utf-8", "replace")
            tail = [lines[0]]
        while 0 < at <= stop:  # the line holding `stop` may have begun before it: read back to its start
            step = min(block, at)
            at -= step
            handle.seek(at)
            data = handle.read(step)
            cut = data.rfind(b"\n")
            tail.append(data[cut + 1:])
            if cut >= 0:
                break
        rest = b"".join(reversed(tail))
        if rest.strip():
            yield rest.decode("utf-8", "replace")


def typed(transcript_path: str, code: str, since: float, session_id: str = "", start=None, session: dict | None = None) -> bool:
    """Whether the harness's record shows the principal typing approve <code> after `since` (`showing`)."""
    return showing(transcript_path, code, since, session_id, start, session=session) is not None


def showing(transcript_path: str, code: str, since: float, session_id: str = "", start=None, why: list | None = None,
            session: dict | None = None, until: float | None = None) -> tuple | None:
    """(when, the SHA-256 of its line) of the prompt in the harness's record that shows the principal typing approve
    <code> after `since`, in Codex in a turn he began (A39: what began each other turn it shows the code typed in goes
    into `why`); None for none. The record is read from its end:
    back to MARGIN before `start`, where the record ended when the prompt hook granted, and the whole line there (a
    forged position can only hide a prompt, never add one), and with no position, only as far as the approval window, a run of lines all older than it
    ending the search (2026-11-15: a Codex record of 1.9 GB took 4.6 s to read from its start, past the hook's 4 s; then
    a compaction block of older lines written after a prompt ended the window's search before it)."""
    if not code:
        return None
    if re.fullmatch(r"session(?:\.v\d+)?\.jsonl(?:\.zstd)?", os.path.basename(transcript_path)):
        from synthesis import dsh
        if dsh.owns(transcript_path):  # a DeepSeek Harness log: read whole, with the session it is judged in (C9)
            return dsh.showing(transcript_path, code, since, session, until=until)
    size = os.path.getsize(transcript_path)
    bounded = isinstance(start, int) and not isinstance(start, bool) and 0 <= start <= size
    hit, old, first = re.compile(re.escape(code), re.IGNORECASE), 0, None
    for line in _lines_back(transcript_path, stop=max(0, start - MARGIN) if bounded else 0):
        if hit.search(line):
            try:
                record = json.loads(line)
                when, texts = _prompt(record, session_id)
                body = record.get("payload") if isinstance(record.get("payload"), dict) else {}
                turn = str(body.get("turn_id") or "") if isinstance(body.get("item"), dict) else ""  # the turn it came in (R12)
                codex = record.get("type") == "event_msg"  # a Codex message, which counts by its turn (A39)
            except (ValueError, TypeError, AttributeError):
                when, texts, turn, codex = 0.0, [], "", False
            for text in texts if when > since and (until is None or when <= until) else []:
                if code in counted(text, transcript_path, turn, codex):
                    if first is None or when < first[0]:
                        first = when, hashlib.sha256(line.encode("utf-8", "replace")).hexdigest()
                    if until is None:
                        return first
                if why is not None and codex and code in typed_codes(text):
                    why.append(began(transcript_path, turn))
        stamps = [] if bounded else _stamps(line)
        if stamps:
            old = old + 1 if max(stamps) < since - SLACK_SECONDS else 0
            if old >= OLD_RUN:
                break
    return first


def grant(kind: str, subject, session: dict | None = None) -> dict:
    """The live grant of exactly this subject as recorded (its code, and when it was asked for); {} for none. Spends
    nothing: a batch keeps its code, so each of its sends can find the principal typing it again."""
    me = paths.session_id(session) or _issuer()
    data = paths.read_json(_decision_file("grants", digest(kind, subject), me))
    return data if _owned(data, me) else {}


NO_CODES = {  # a harness where no code counts: its name, and why
    "muse": ("Muse", "its sandbox is not shown to keep its shells out of the sealed approvals folder (the principal's ruling of 2026-11-15)"),
    "opencode": ("OpenCode", "it runs an agent's commands with the person's own full access and no sandbox, so one could write an approval itself"),
    "antigravity": ("Antigravity", "it records a prompt that a program sends as it records one a person types")}


def shut(session: dict | None) -> str:
    """Why no code counts in this session's harness, as its chat is told, or '' where one does: a grant typed elsewhere, or
    there, lets nothing through in one."""
    name, muse, payload = paths.harness(session), os.environ.get("MUSE_SESSION_ID"), session or {}
    # A nested harness may inherit another's variables. A matching Muse session id is decisive;
    # the plugin marker with no record and no Muse id leaves the origin ambiguous.
    if name not in NO_CODES and (muse and (paths.session_id(session) == muse or not (payload.get("session_id") or payload.get("transcript_path")))
                                 or not muse and os.environ.get("MUSE_PLUGIN_ROOT") and not payload.get("transcript_path")):
        name = "muse"
    label, why = NO_CODES.get(name, ("", ""))
    return label and (f"No approval code counts in {label}: {why}. Tell the principal what is waiting: they can do it "
                      "themselves, or approve it in a chat of Claude Code, Codex or DeepSeek Harness.")


def unasked(reason: str, session: dict | None) -> str:
    """A hold as its chat is told it: where no code counts, all it says before the sentence that asks for one, and why none does."""
    closed, before = shut(session), re.match(r"(?s).*[.)](?=\s+[A-Z])", reason.partition("approve followed by the code ")[0])
    return f"{before[0] if before else 'This call waits for the principal.'} {closed}" if closed else reason


def granted(kind: str, subject, session: dict | None = None, why: list | None = None) -> bool:
    """A live grant of exactly this subject that the principal's own prompt backs. Spends nothing, so a shell may ask it:
    it holds until it expires, for an approval of a thing (an address, an accepted loss, a review) that is the same
    whenever it is read, or that each call it lets through still waits on on its own. With `why`, a grant there that the
    record does not back adds the reason to it."""
    data = grant(kind, subject, session)
    if data.get("kind") != kind or time.time() - float(data.get("at", 0)) > START_SECONDS or shut(session):
        return False
    shown, _, problem = _backing(data, session)
    if why is not None and not shown:
        why.append(problem)
    return bool(shown)


def answered(kind: str, subject, session: dict | None = None) -> bool:
    """True once where the session's own record shows the principal typing the code of the request for exactly this
    subject after it was filed, though no prompt hook made a grant of it: a command that checks its own approval (the
    CLI's install and uninstall) reads that record itself, so a runtime can be approved while none runs the hook. The
    request is spent. A typed code answers each request it carried when first answered, once: a shell writes the time a
    request of its own says it was filed, so one planted under the code again after he typed it would count his prompt
    again (review round 1 of 5.25.0, its note on finding 2). The sealed folder keeps what is left."""
    key, record, me = digest(kind, subject), transcript(session), paths.session_id(session) or _issuer()
    for code in pending() if record and not shut(session) else []:
        file, spent = _request_file(code), paths.read_json(_dir("answered") / f"{code}.json")
        data = paths.read_json(file)
        if not _owned(data, me) or key not in [e["digest"] for e in _entries(data)] or (
                spent and (not _owned(spent, me) or key not in spent.get("left", []))):
            continue
        try:
            decision = {"asked": data.get("at", 0), "until": _ends(code, data), "code": code, "session": me}
            shown, _, problem = _backing(decision, session)
            if not shown:
                if problem == EXPIRED and not spent and time.time() <= decision["until"]:
                    # Typed, and its 15 minutes to start are over. The first typing decides, so no later one could count:
                    # the ask ends here, and the retry files a new one instead of meeting this one until its day is over.
                    with contextlib.suppress(OSError):
                        first = showing(record, code, float(decision["asked"]), me, session=session, until=time.time())
                        if paths.remove(file):
                            _outcome(code, data, "granted", first[0] if first else 0.0)
                continue
            with alone():
                if paths.read_json(file) != data or paths.read_json(_dir("answered") / f"{code}.json") != spent or time.time() > shown[0] + START_SECONDS:
                    continue
                if not spent:
                    _outcome(code, data, "granted", shown[0])
                rest = [e for e in _entries(data) if e["digest"] != key]  # the code's other requests stay for their own checks
                paths.write_json(_dir("answered") / f"{code}.json", {"session": me, "left": [e["digest"] for e in rest if not spent or
                                                                              e["digest"] in spent.get("left", [])]})
                if rest:
                    paths.write_json(file, {**rest[0], "also": rest[1:], "session": me, **({"moment": True} if _tied(data) else {}),
                                            **{k: data[k] for k in ("at", "record_end", "read_to", "told", "by", "call", "since") if k in data}})
                else:
                    paths.remove(file)
                _row({**data, "kind": kind, "also": []}, "used", typed=shown[0])
                return True
        except PermissionError as exc:
            raise _sealed(exc) from None
        except OSError:
            return False
    return False


def void(kind: str, subject) -> list:
    """Spend a grant of exactly this subject, and drop a request for one that still waits, using neither: the same
    thing went out on another code, so a second copy has to be shown again (2026-11-13: a message released by the
    code for a time in its words left the ordinary grant live, and an identical call went a second time on it).
    Returns what it removed, (file, bytes) each, for a call that is then held to put back. A request carried beside
    others takes its code with it: that code was shown granting it (the integration review of 5.24.1)."""
    key = digest(kind, subject)
    me = _issuer()
    grant_file = _decision_file("grants", key, me)
    files = [grant_file] if _owned(paths.read_json(grant_file), me) else []
    files.extend(p for folder in _folders() for p in folder.glob("*.json") if _owned(data := paths.read_json(p), me)
                 and any(e["digest"] == key for e in _entries(data)))
    removed = []
    for path in files:
        try:
            held = path.read_bytes()
            if not paths.remove(path):
                continue
        except FileNotFoundError:
            continue
        except PermissionError as exc:
            raise _sealed(exc) from None
        removed.append((path, held))
    return removed


@contextlib.contextmanager
def alone():
    """One decision at a time for a thing that can go on either of two codes: the code that lets it go spends the
    other before an identical call, judged at the same moment, is looked at (2026-11-13, a review: between the two
    steps a second copy went on the other code). Taken again inside itself by the thread that holds it, it does not
    lock again: the lock belongs to the open file, so a second one would wait for good (review round 4, finding 5);
    another thread waits for it like another process (round 5, finding 2)."""
    me = _thread.get_ident()
    if _ALONE[0] and _ALONE[1] == me:
        _ALONE[0] += 1
        try:
            yield
        finally:
            _ALONE[0] -= 1
        return
    import fcntl
    held = _dir("lock")  # beside the folders: a spent or expired approval leaves no file in them
    try:
        held.parent.mkdir(parents=True, exist_ok=True)
        handle = open(held, "a")
    except PermissionError as exc:
        raise _sealed(exc) from None
    with handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        _ALONE[0], _ALONE[1] = 1, me
        try:
            yield
        finally:
            _ALONE[0], _ALONE[1] = 0, None


_ALONE = [0, None]  # how many times the thread `_ALONE[1]` holds the lock of `alone`


SPENT: list = []  # (grant file, the bytes it held) each grant this call used, for the hook to give back if the call is held


def put_back(items: list) -> None:
    """Put each (file, bytes) back whole, never over a file now in its place: written beside it first, then linked in,
    so an identical call never finds it half written (review round 2 of the spend order, finding 2)."""
    for path, data in items:
        try:
            paths.write_bytes(Path(path), data, 0o600, new=True)
        except OSError:
            continue  # a newer file of the same thing is in place, or the folder is gone: nothing to put back
        if Path(path).parent == _dir("grants"):
            _row(paths.read_json(path), "returned")  # the call was held after all: its use is taken back


def _spend(path: Path) -> bytes | None:
    """Take a grant once: the bytes it held, or None where another caller took it first."""
    spent = path.with_suffix(".spent")
    try:
        os.replace(path, spent)
    except FileNotFoundError:
        return None
    except PermissionError as exc:
        raise _sealed(exc) from None
    try:
        return spent.read_bytes()
    except OSError:
        return b""
    finally:
        spent.unlink(missing_ok=True)


def _same_decision(data, me, kind, key):
    return (me and data.get("session") == me and data.get("kind") == kind and data.get("digest") == key
            and type(data.get("asked")) in (float, int) and data["asked"] > 0 and not _withdrawn(data))


def consume(kind: str, subject, session: dict | None = None, *, moment: bool = False) -> bool:
    """True once for a live grant of exactly this subject that the principal's own prompt backs. The
    grant is read before it is spent, so a deadline that ends the read leaves it for the identical retry (2026-11-15:
    two grants were spent, then the read ran past the hook's 4 s); a grant that does not hold, or that the record does
    not back, is spent all the same, and for the latter the request is filed again and this raises."""
    me = paths.session_id(session) or _issuer()
    key = digest(kind, subject)
    path = _decision_file("grants", key, me)
    if previewing():
        if path.exists() and not CALL[0].get("lookup"):  # a withdrawal only asks which digests the call has
            # A late answer may have reached the hook before the native record. Reading it never spends a decision.
            data = paths.read_json(path)
            if (not _same_decision(data, me, kind, key) or time.time() <= _lapses(data)
                    or _backing(data, session)[2] != EXPIRED):
                raise ValueError("A decision already exists. Check synthesis approvals and the result before any retry.")
        return False
    try:
        before = path.read_bytes()
    except FileNotFoundError:
        return False
    if shut(session):
        return False
    try:
        data = json.loads(before)
    except ValueError:
        data = {}
    data = data if isinstance(data, dict) else {}
    if not _owned(data, me):
        return False
    # A browser or computer-use step, and any call given as tied to the moment, takes only a grant whose ask was marked so: a
    # shell writes its own requests, and one that names such a step without the mark must not give it a day.
    fits = data.get("kind") == kind and (_tied(data) or not (moment or getattr(_ISSUER, "moment", False)))
    shown, record, problem = _backing(data, session) if fits else (None, "", EXPIRED)
    with alone():
        try:
            if path.read_bytes() != before:
                current = paths.read_json(path)
                if not re.fullmatch(ONE, str(current.get("code") or "")):
                    _spend(path)  # a malformed replacement cannot be a newer live decision
                return False
        except FileNotFoundError:
            return False
        if not shown and problem == AWAITING and not _withdrawn(data):
            raise Unverified(f"Code {data['code']} is held while its native submission time is being recorded. The exact request is preserved.")
        if _spend(path) != before or _withdrawn(data):
            return False
        if shown:
            if time.time() > shown[0] + START_SECONDS:
                return False
            SPENT.append((path, before))
            _ledger(data, record, shown)
            _row(data, "used", typed=shown[0])
            for call in CALL:  # known to the call it was typed for: that one goes as it is
                call["spent"] = True
            return True
        if problem == EXPIRED:
            return False
    raise Unverified(unbacked(problem, request(kind, subject, str(data.get("summary", "")), moment=moment)))


EXPIRED = "the reply or its last-start deadline expired"
AWAITING = "awaiting the native submission record"


def _withdrawn(data):
    code = str(data.get("code") or "")
    return not re.fullmatch(ONE, code) or paths.read_json(_dir("answered") / f"{code}.json").get("withdrawn") is True


def _backing(data: dict, session: dict | None) -> tuple:
    """(where the session's own record shows the principal typing this grant's code since it was asked for, or None;
    the record; why it does not, or '')."""
    record, asked, until, now, turns = transcript(session), float(data.get("asked", 0)), _until(data), time.time(), []
    if (not _owned(data, paths.session_id(session) or _issuer()) or not asked <= now <= until + START_SECONDS
            or not re.fullmatch(ONE, str(data.get("code") or "")) or _withdrawn(data)):
        return None, record, EXPIRED
    try:
        shown = showing(record, str(data.get("code", "")), asked, paths.session_id(session), data.get("record_at"), turns,
                        session, until=now + 1) if record else None
    except Uncounted as exc:
        return None, record, str(exc)
    except OSError as exc:
        return None, record, f"the session's transcript could not be read ({exc})"
    # Native records can round their time to a whole second. Use the first qualifying record, including on retry.
    now = time.time()
    if not shown and data.get("delayed") and now <= until + START_SECONDS:
        return None, record, AWAITING
    if (shown and (shown[0] > until or not -1 <= now - shown[0] <= START_SECONDS)) or (not shown and now > _lapses(data)):
        return None, record, EXPIRED
    return shown, record, "" if shown else (f"{record} shows its code typed only in a turn begun by {begun_by(turns[0])}, and in "
                                            "Codex a typed approval counts only in a turn the principal began (A39)" if turns
                                            else f"{record} shows no prompt from the principal with its code since it was asked for"
                                            if record else "the harness gave no transcript for this session, and only that "
                                            "record can show who typed it")


def unbacked(problem: str, code: str) -> str:
    return (f"An approval for this call was recorded, but {problem}. Approvals come only from the principal's own prompt, "
            f"so it was not used. Show them the exact call again and ask them to type {how(code)}.")


# How a DeepSeek chat gets a fresh code: from the call itself, since its sandbox refuses a preparation's write (C9).
AGAIN = ("run the identical call once more, and only once: the guard holds it again with a fresh code and a fresh "
         "deadline. Make that new hold your reply, as it stands.")


def again(code: str) -> str:
    return (f"Code {code} expired and was not used: it reached this chat after its reply deadline, and a late code "
            f"approves nothing. Now {AGAIN}")


def unreadable() -> str:
    """The first approval folder or record this process cannot read, and why; '' where it can read them all. A shell
    that a harness's sandbox keeps out of them cannot say what waits in its chat, and must never say nothing does."""
    for folder in (*_folders(), _dir("grants"), _dir("effects"), _dir("answered")):
        try:
            for name in [n for n in os.listdir(folder) if n.endswith(".json")]:
                with contextlib.suppress(FileNotFoundError):  # one taken while this looked
                    open(folder / name, "rb").close()
        except FileNotFoundError:
            continue
        except OSError as exc:
            return f"{exc.filename or folder}: {exc.strerror or exc}"
    return ""


def outstanding(session: dict) -> list:
    """Current decisions visible in the issuing session. Every timestamp is a deadline, never a delivery receipt."""
    me, now, rows = paths.session_id(session), time.time(), []
    for code in sorted(pending()):
        file = _request_file(code)
        data = paths.read_json(file)
        if data.get("session", "") != me:
            continue
        deadline = _ends(code, data)
        state = "Reply by" if now <= deadline else "Reply deadline passed"
        source = SHELL if file.parent == paths.requests() else ""
        rows.extend((code, state, deadline, entry.get("summary", "") + source) for entry in _entries(data)
                    if not (source and entry["kind"] in SEALED_SENDS))
    for folder in ("grants", "effects", "answered"):
        for file in sorted(_dir(folder).glob("*.json")):
            data = paths.read_json(file)
            if data.get("session") != me:
                continue
            if folder == "answered":
                if data.get("withdrawn") and file.stat().st_mtime >= now - 2 * START_SECONDS:  # kept a day, news for half an hour
                    state = ("Withdrawal recorded · check provider receipt" if data.get("check_dispatch") else
                             "Rejected before dispatch" if data.get("rejected") else "Withdrawn before dispatch")
                    rows.append((file.stem, state, None, ""))
                continue
            if _withdrawn(data):
                continue
            if folder == "effects" and data.get("kind") in SEALED_SENDS and data.get("shell") is not False:
                rows.append((str(data.get("code", file.stem)), "Needs a fresh guard preview", None, ""))
                continue
            shown, _, reason = _backing(data, session) if not shut(session) else (None, "", "")
            if shown:
                state, deadline = "Approved · start by", shown[0] + START_SECONDS
            else:
                state = "Approval expired" if reason == EXPIRED else "Awaiting native confirmation · reply by"
                deadline = None if reason == EXPIRED else _until(data)
            rows.append((data.get("code", ""), state, deadline, data.get("summary", "") + SHELL * bool(data.get("shell"))))
    return rows


def _ledger(data: dict, record: str, shown: tuple) -> None:
    """One line in granted.jsonl for each typed code the hook spends: the code, what it granted, when the principal typed
    it, and the record and line that showed it."""
    row = {"code": data.get("code"), "kind": data.get("kind"), "digest": data.get("digest"), "summary": data.get("summary"),
           "typed": shown[0], "record": record, "line": shown[1], "at": time.time(), "session": data.get("session", ""),
           **({"shell": True} if data.get("shell") else {})}
    with open(_dir("granted.jsonl"), "a", encoding="utf-8") as log:
        log.write(json.dumps(row, ensure_ascii=False) + "\n")


def ready(session: dict | None) -> list:
    """(file, grant, (when, line)) for each grant waiting in effects/ that this session's own record shows the principal
    typing, oldest first: the hook applies each (hook.apply_effects). Nothing where no code counts."""
    found, me = [], paths.session_id(session)
    waiting = sorted(_dir("effects").glob("*.json"), key=lambda p: p.stat().st_mtime) if _dir("effects").is_dir() else []
    record = transcript(session) if waiting and not shut(session) else ""
    for path in waiting if record else []:
        data = paths.read_json(path)
        if (data.get("session") != me or data.get("kind") not in EFFECTS or time.time() - float(data.get("at", 0)) > START_SECONDS
                or (data["kind"] in SEALED_SENDS and data.get("shell") is not False)
                or digest(data["kind"], data.get("subject")) != data.get("digest")
                or path != _decision_file("effects", data["digest"], me)):
            continue
        shown, _, _ = _backing(data, session)
        found += [(path, data, shown)] if shown else []
    return found


def apply(path: Path, data: dict, shown: tuple, record: str, effect) -> str:
    """Spend one waiting effect grant and apply it (`effect(data)`, what it says it did); one another hook took first is
    left alone, and one whose effect fails is put back for the next hook event to try again."""
    with alone():
        if paths.read_json(path) != data or _withdrawn(data) or time.time() > shown[0] + START_SECONDS:
            return ""
        before = _spend(path)
        if before is None:
            return ""
    try:
        said = effect({**data, "at": min(data["at"], shown[0])})  # a scoped allowance uses the verified submission time
    except BaseException:  # a deadline too: the grant stays for the next hook event
        put_back([(path, before)])
        raise
    _ledger(data, record, shown)
    _row(data, "used", typed=shown[0])
    return said
