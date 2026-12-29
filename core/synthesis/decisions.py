"""Prepare an exact decision without invoking the proposed tool. Only the installed hook issues its code."""

from __future__ import annotations

import json
import os
import re
import shlex
import time

from synthesis import approvals, paths
from synthesis.patterns import LazyPattern

FIELDS = {"tool", "input", "recommend", "why", "if_approved", "if_rejected"}
LIMIT = 128 * 1024
REPLY = r"\b(?:reply|respond|type|say)\s+(?:with\s+)?"
# Told to prepare every guarded step first, chats asked the guard ahead of steps that needed no code, three calls for one
# (December 28, 2026). The hold a step itself meets is the ask.
GUIDE = ("Make the step you were asked for. What needs no code runs; what needs the principal's is held before anything "
         "runs, and that hold is the ask. Never preview a step to find out which. Ask once: show the exact action and the "
         "deadline, say 'I recommend approving/rejecting because …', 'If you approve …' and 'If you reject …', and offer both "
         "approve and reject with the same code, free text only. No preliminary yes. One delivery takes one code: put every "
         "step of it in one call (one browser batch, one script), and show the whole. Only for a step you can't make yet, use "
         "synthesis approvals prepare with a private JSON file (tool, input, recommend, why, if_approved, if_rejected), then "
         "its review command. Withdraw an ask as soon as it no longer applies: that review command with withdraw in place of review.")
# In a DeepSeek chat, whose sandbox refuses the write a preparation makes, the guard's hold is the ask (C9), and the call
# comes first: told to run no command first, a model made no call and wrote a hold of its own (2026-12-21).
DSH_GUIDE = ("Ask once. In this DeepSeek chat, make the call the principal asked for and let the guard decide whether it "
             "needs a code. A hold, its code and its deadline exist only in the tool result the guard returns to that call: "
             "never write a hold, a code or a deadline of your own. The hold gives the exact command or message, the code, "
             "both typed choices (approve or reject followed by the code) and the reply deadline. Make that hold your reply "
             "as it stands, with all four, and say 'I recommend approving/rejecting because …', 'If you approve …' and 'If "
             "you reject …'. Run nothing between the hold and that reply, synthesis approvals prepare included: DeepSeek's "
             "sandbox refuses the write it makes. No preliminary yes.")

# A question that asks the principal's leave and holds no approval to type. Each held its chat until they gave the yes it
# recommended itself (December 28, 2026). `said` is the one that puts no question mark.
LEAVE = LazyPattern(
    r"\b(?:(?:may|shall|should|can|could) i (?!(?:have|get|see|ask|assume|trust|count|help|expect|know|confirm|be)\b)"
    r"|(?:do|would|did) you (?:want|like|prefer|need) me to\b|do you (?:approve|authorize)\b|do i have your (?:go-ahead|ok(?:ay)?|permission|approval|yes)\b"
    r"|ok(?:ay)? (?:if i|for me to|to (?:go ahead|proceed|continue|start))\b)|(?P<said>\bsay (?:go|yes|ok(?:ay)?|the word|so)\b[^.?!]{0,60}?\bi(?:['’]ll| will)\b"
    r"|\b(?:on|with) your (?:go(?:-ahead)?|word|ok(?:ay)?|yes),? i(?:['’]ll| will)\b)|(?:^|[,;:(—–-])\W*(?:(?:you|so|and|then) )?want me to\b", re.I)
WHAT = LazyPattern(r"\b(?:what|which|who|whom|whose|where|when|how|why|whether)\b[^,;:.?!]*$", re.I)  # before it: a question of fact or taste
OTHER = LazyPattern(  # a second thing to choose, not the first left undone
    r"\bor\b(?! (?:not|no|hold|wait|leave|skip|stop|reject|cancel|so|more|less|should i (?:not|wait|hold|leave|stop|skip)|is (?:it|this|that|now))\b)", re.I)
THEIRS = LazyPattern(  # it says why the answer is theirs: their name, the public, money, an account, no way back, their own data, or their being there
    r"\b(?:in|under) your (?:own )?name\b|\bon your behalf\b|\bpublic(?:ly)?\b|\b(?:App Store|TestFlight|to Apple)\b|[$€£] ?\d|\bwhen you(?:['’]re| are)\b"
    r"|\b(?:publish|pay|buy|purchase|spend|subscribe|refund|delete|erase|destroy)\b"
    r"|\byour (?:[\w'’-]+ ){0,4}?(?:accounts?|passwords?|profile|developer team|contacts|address book|photos|inbox|mailbox|i?phone)\b|\bpermanently\b|\b(?:can(?:['’]t|not)|never) be (?:undone|restored|taken back)\b"
    r"|\b(?:\d[\d,]*|these|those|all|the) (?:[\w'’-]+ ){0,2}?(?:contacts|people|photos|reminders)\b|\b\d[\d,]* (?:[\w'’-]+ ){0,2}?(?:notes|cards)\b", re.I)
CARRIES = LazyPattern(  # an approval to type, or the offer of synthesis's own update, which installs on their yes
    r"\bsynthesis \d+\.\d+\.\d+ is out\b|\bapprove\b(?: followed by)?(?: the)?(?: code)?\W{0,6}(?:\d[0-9a-f]{5}\b|v?\d+\.\d+|[a-z]{1,3}\d+\b)", re.I)
HELD = LazyPattern(r"\b(?:send|post|share|deploy|install|submit|grant)\b", re.I)  # what the guard may hold for a code


def asks_leave(text, whole=""):
    """The first question of a text that asks the principal's leave; "" for none. One is asked as it should be where the text
    (`whole`, with what was taken out of it) holds an approval to type, and where it offers two things or says why it is theirs."""
    if CARRIES.search(whole or text):
        return ""
    for part in re.split(r"(?<=[.!?])\s+|\s*\n\s*", re.sub(r"\]\([^)\s]*\)|[*_`]", lambda m: m[0][:1].strip("*_`"), text)):
        found = LEAVE.search(part) if len(part) < 800 else None
        if found and (found["said"] or "?" in part[found.end():]) and not (
                WHAT.search(part[:found.start()]) or OTHER.search(part[found.end():]) or THEIRS.search(part)):
            return " ".join(part.split())[:160]
    return ""


def _once(session_id):
    """Whether this chat's question goes back: once after each prompt, and never where that cannot be kept."""
    from synthesis import board
    try:
        file, me = paths.board() / "leave" / board._session_file(session_id).name, board.load(session_id)
        if not session_id or float(paths.read_json(file).get("at") or 0) > (me.prompted if me else 0):
            return False
        paths.write_json(file, {"at": time.time()})
        return True
    except Exception:
        return False


def leave(text, session, whole=""):
    """What sends such a question back, from a reply or a question card: asked again in the same turn, it passes."""
    asked = asks_leave(text, whole)
    if not asked or not _once(paths.session_id(session)):
        return ""
    guide = DSH_GUIDE if paths.harness(session) == "dsh" else GUIDE
    return (f"This asks the principal's leave (\"{asked}\") with no code for them to type, so nothing but your question holds it. "
            "If you recommend it, do it now and say so in one line. Ask them only for a message in their name, something public, money, an "
            "account or a permission, something that can't be undone or changes their own data in bulk, a choice between outcomes that only "
            "they can make, or what your own instructions say to ask first, and then say which it is." + (" For what the guard holds: " + guide if HELD.search(asked) else ""))


def _said(reply):
    """A reply without what it quotes of earlier decisions, and with the words the person is asked to type."""
    from synthesis.reply_check import QUOTED
    def quoted(match):
        prefix = reply[max(0, match.start() - 64):match.start()].lower().replace("*", "")
        if re.search(REPLY + r"$", prefix) or (re.search(r"\bor\s+$", prefix) and
                re.match(r".(?:approve|reject)\s", match[0], re.I)):
            return match[0][1:-1]
        return " "
    return QUOTED.sub(quoted, reply)


def reply_leave(reply, session):
    from synthesis.reply_check import FENCED, MARKS, STAGED
    return leave(MARKS.sub("", _said(FENCED.sub(" ", STAGED.sub(" ", reply)))), session, reply)


def reply_problem(reply, session):
    return problem(_said(reply), session)


def problem(question, session, options=None):
    """Flag a premature consent question. This presentation check grants no authority."""
    guide = DSH_GUIDE if paths.harness(session) == "dsh" else GUIDE
    text = re.sub(r"[*_\x60]", "", question).lower()
    ask = re.search(r"\b(?:(?:may|can|should|shall) i (?:send|post|share|publish|deploy|install|update|apply|change|"
                    r"run|open|push|merge|enable|disable|register|wake|ask|remove|submit|grant|allow)|"
                    r"(?:do|would|will) you (?:approve|authorize)|please (?:approve|authorize))\b", text)
    choices = [(verb, code) for verb, group in re.findall(rf"\b(approve|reject)\s+({approvals.CODE_LIST})", text)
               for code in re.findall(approvals.ONE, group)]
    if options and re.search(rf"\b(?:approve|reject)\s+{approvals.ONE}", str(options), re.I):
        return "Do not prefill a decision or put an approval code in a button. " + guide
    # A made-up passphrase is another consent request, even without a question mark.
    action = r"(?:send|post|share|publish|deploy|install|apply|grant|submit|wake|push|merge|enable|disable)"
    request = re.search(REPLY + rf"""["'“‘]?(?:yes\b.{{0,120}}?\b)?{action}\b""", text)
    labels = [str(o.get("label", "") if isinstance(o, dict) else o).strip().lower() for o in options or ()]
    alternative = (any(re.match(action + r"\b", s) for s in labels)
                   and any(re.match(r"(?:hold|skip|cancel|reject|no|don't|don’t)\b", s) for s in labels))
    if not choices and (request or alternative) and "no synthesis code required" not in text:
        return guide + " Do not substitute a custom reply or button for the decision."
    if not (ask or choices or request or alternative):
        return ""
    if choices:
        yes = {c for verb, c in choices if verb == "approve"}
        no = {c for verb, c in choices if verb == "reject"}
        if options or yes != no:
            return "Give both typed choices with the same code in a blank field. " + guide
        if any(not approvals.reply_deadline(c, paths.session_id(session)) for c in yes):
            return ("Check the outstanding decision in this chat. A code shown has no current reply window here."
                    + (" " + guide if guide is DSH_GUIDE else ""))  # in dsh, one no call returned, as on 2026-12-21
    elif ask and not (request or alternative):  # once a prompt, as `leave`, and never one that offers two things to choose from
        return guide + " If it needs no code and you recommend it, do it now, and say so in one line." if (
            HELD.search(ask[0]) and "no synthesis code" not in text and not OTHER.search(text[ask.end():].partition("?")[0])
            and _once(paths.session_id(session))) else ""
    if not (re.search(r"\brecommend (?:approv(?:al|ing|e)|reject(?:ion|ing)?)\b.{0,240}\bbecause\s+\w", text)
            and all(re.search(r"\bif you " + verb + r"\b[,: ]+\s*\w", text) for verb in ("approve", "reject"))):
        return "Explain both outcomes and give your recommendation with a reason. " + guide
    return ""


def card(given, session):
    for item in given.get("questions", []):
        title = str(item.get("title") or item.get("question") or "")
        issue = leave(title, session, str(item)) or problem(title, session, item.get("options"))
        if issue:
            return issue
    return None


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON field")
    return dict(pairs)


def validate(data, session):
    if (not isinstance(data, dict) or set(data) != FIELDS or not isinstance(data["input"], dict)
            or not all(isinstance(data[k], str) and data[k].strip() and data[k].isprintable() for k in FIELDS - {"input"})
            or not re.fullmatch(r"[\w.-]+", data["tool"]) or data["recommend"] not in ("approve", "reject")
            or data["if_approved"].strip().casefold() == data["if_rejected"].strip().casefold()
            or len(json.dumps(data, allow_nan=False)) > LIMIT):
        raise ValueError("provide tool, input, recommend (approve or reject), why, if_approved and if_rejected as distinct outcomes")
    tool = data["tool"]
    if tool.startswith("mcp__"):
        from synthesis import sends
        harness = sends.sending_harness(session)
        if harness in sends.HOOKS:
            if problem := sends.connector_name_problem(tool, harness):
                raise ValueError("The proposed action " + problem)
        elif tool.startswith(sends.APPS):
            raise ValueError("Check the connector name in the Codex chat that will make the call.")
    return data


def prepare(filename, session):
    import stat
    with os.fdopen(os.open(filename, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("use a private regular file")
        raw = source.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("proposal is too large to review")
    data = validate(json.loads(raw, object_pairs_hook=_unique), session)
    with approvals.issuing(session):
        reference = approvals.stage_send("tool-preview", {"proposal": data, "cwd": os.path.realpath(os.getcwd())})
    return shlex.join([str(paths.home() / "bin/synthesis"), "approvals", "review", reference])


def _handed(tool, given, session):
    """The input this hook gets when the call is made. Codex hands a shell call's command and folder alone (its exec_command.rs,
    0.180), and a code-mode call's text, so what the call says of the sandbox, its reason and its shell reach no check: a
    preview judged with them asked for a code the action itself never waits for (December 23 and 24, 2026: 64 of the
    principal's 209 codes)."""
    from synthesis import guards
    if paths.harness(session) != "codex" or not guards.shell_tool(tool):
        return given
    return {key: value for key, value in given.items() if key in ("command", "cmd", "workdir", "cwd", "input", "code")}


def _proposal(reference, cwd, session):
    """The action a chat prepared, read as the hook reads it for a review or a withdrawal: that chat's own, in its folder."""
    from synthesis import guards
    sid = str(session.get("session_id") or "")
    if approvals.CALL or not sid or approvals._muse(session):
        raise ValueError("a preview needs the original chat in a harness that can approve")
    staged = approvals.staged_send(reference, sid)
    if staged["kind"] != "tool-preview" or staged["subject"]["cwd"] != os.path.realpath(cwd):
        raise ValueError("review the original action in its original working directory")
    data = validate(staged["subject"]["proposal"], session)
    tool, given = data["tool"], data["input"]
    if (not (guards.shell_tool(tool) or guards.file_tool(tool) or tool.startswith("mcp__")
             or tool in guards.DSH_CHANGES or tool in guards.HARNESS_SENDS or tool == "run_code")
            or tool == guards.BROWSER + "select_browser" or guards.desktop_tool(tool).startswith("request_")
            or tool in guards.STDIN_TOOLS or guards.code_mode_script(tool, given, session)):
        raise ValueError("use a supported shell, file, connector or message action")
    if guards.shell_tool(tool):
        command = guards.shell_command(given)
        if not command or guards._runs_review(command, cwd):
            raise ValueError("review one action, never another review command")
    return sid, data


def withdraw(reference, config, cwd, session):
    """The outer call always stops. End this chat's own asks of one prepared action, or all of them (`--all`): it files
    nothing, grants nothing and shows no code."""
    from synthesis import guards
    sid, keys, blocked = str(session.get("session_id") or ""), None, approvals.unreadable()
    if approvals.CALL or not sid or not approvals.IN_HOOK or approvals._muse(session) or paths.harness(session) == "dsh":
        raise ValueError("a withdrawal needs the original chat in a harness that can preview")
    if blocked:
        raise ValueError(f"what waits cannot be read ({blocked})")
    if reference != "--all":
        sid, data = _proposal(reference, cwd, session)
        with approvals.one_code(preview=True) as call:
            call["lookup"] = True
            if data["tool"] not in guards.HARNESS_SENDS:
                guards._check(data["tool"], _handed(data["tool"], data["input"], session), config, cwd, session)
        keys = {entry.get("key") or entry["digest"] for entry in call["entries"]}  # the call, whatever its files hold now
    said = approvals.withdraw_asks(sid, keys)
    if not said:
        return "Nothing ran. " + ("No ask waits in this chat." if keys is None else "No ask of that action, as it stands now, waits "
                                  "in this chat. If the files or state it rests on changed, withdraw --all ends every ask of this chat.")
    return "Nothing ran. Withdrawn, and granted nothing:\n" + "\n".join(said) + "\nDo not ask for the same action again under a new code."


def review(reference, config, cwd, session):
    """The outer call always stops. Inspect the proposed inputs without running them or reserving a grant."""
    from synthesis import guards
    sid, data = _proposal(reference, cwd, session)
    tool, given = data["tool"], data["input"]
    if tool in guards.HARNESS_SENDS:  # never an ask the live call would not make: the hook is not called for it
        reason = guards.review_chat_text(given) if tool == "SendMessage" else None
        return ("No action taken. " + reason if reason else
                f"No Synthesis code required: this hook is not called for {tool}. Nothing ran. The harness may ask its own permission.")
    handed = _handed(tool, given, session)
    with approvals.judging(tool, handed, cwd, guards._types(tool), proposed=True), approvals.one_code(preview=True) as call:
        reason = guards._check(tool, handed, config, cwd, session)
        if not reason:
            return ("No Synthesis code required by this hook. Nothing ran. Run it now as written, report it in one line, and don't "
                    "preview a step like it again: a step that needs a code is held when you make it. Ask first only for what is the person's to decide: a message in "
                    "their name, something public, money, an account or a permission, what can't be undone, a choice between outcomes.")
        phrase = approvals.how(call["shown"])
        if not call["entries"] or phrase not in reason:
            return "No action taken. Resolve the hold before requesting consent. " + reason
        if any(entry["kind"] in approvals.EFFECTS for entry in call["entries"]):
            raise ValueError("use the original scope review command")
        call["present"] = True
    code = call["code"]
    when = approvals.reply_deadline(code, sid)
    if not when:
        raise ValueError("no current decision verified")
    return (f"Preview only. Nothing ran. Ask once. Reply by {when}. Type approve followed by the code {code} "
            f"or reject followed by the same code in an empty field.\n"
            f"I recommend {'approving' if data['recommend'] == 'approve' else 'rejecting'} because {data['why']}\n"
            f"If you approve, {data['if_approved']}\nIf you reject, {data['if_rejected']}\n"
            f"Exact {tool} input in {cwd}\n"
            f"{json.dumps(given, ensure_ascii=False, allow_nan=False)}\n"
            f"Guard checks\n{reason.replace(phrase, 'the same decision code')}{approvals.since_then(code)}")
