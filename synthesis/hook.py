"""Hook entry point for every harness: `python3 -S <plugin>/synthesis/hook.py <event> [<its plugin folder, at session start>]
[--from <harness>]`. With `--from`, the harness's own module puts its event in Claude Code's shape and the answer back in its own.

session-start: register the session and re-inject the active project's brief
(also after compaction, R1.2). user-prompt-submit: grant typed approvals, deliver
board messages, brief a session whose project changed since its last brief
(Muse runs session-start only when a session is created), and say how long ago
the last turn ended after a pause. pre-tool-use: run the guards (R3). stop:
record the turn's end, check the reply and the autopilot run. idle: Claude
Code's own, started in the background at a turn's end, to wake the chat for a
message. Each event reads one JSON payload on stdin and, idle aside, must finish
fast (R8.1), so modules load only for the event that needs them.
"""

import contextlib
import json
import os
import re
import sys
import time

BEGAN = time.monotonic()  # near this process's start: each harness's 5 seconds began just before it

if __package__ in (None, ""):  # run as a file with -S: make the package importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _defuse(text):
    """Hook text never holds the approval phrase itself, so no harness can record our words, or words an
    agent put in a board message or a reply, as a prompt the principal typed (R3.0)."""
    import re
    return re.sub(r"(?i)\b(approve|reject|withdraw)\s+(\d[0-9a-f]{5})\b", r"\1 code \2", text)


ASKED = []  # with `--from`, until the answer is out: the harness's module, the event and its payload as the harness sent it
BRIEF = []  # the brief of a chat whose harness tells of a resume or a compaction only now: it goes ahead of what this event brings


def _say(out):
    """Print the one answer to an event, in the shape of the harness that asked."""
    if ASKED:
        module, event, raw = ASKED
        ASKED.clear()
        out = module.answer(event, out, raw)
    print(json.dumps(out), flush=True)
    return 0


def _emit(event, context="", deny="", message=""):
    context, deny = _defuse("\n\n".join(filter(None, [*BRIEF, context]))), _defuse(deny)
    BRIEF.clear()
    if deny:
        return _say({"hookSpecificOutput": {
            "hookEventName": event, "permissionDecision": "deny", "permissionDecisionReason": deny}})
    return _say({"hookSpecificOutput": {"hookEventName": event, "additionalContext": context},
                 **({"systemMessage": _defuse(message)} if message else {})}) if context else 0


def _newer_plugin_note(plugin: str) -> str:
    """Once per version: the harness loaded a plugin newer than the installed runtime, which a session start never
    installs (the principal's sandbox rulings of 2026-11-15). Names both versions and the line that installs it."""
    from pathlib import Path
    from synthesis import install, paths
    have, offered = install.version(paths.home() / "current"), install.version(Path(plugin)) if plugin else ()
    if not have or not offered or offered <= have:
        return ""
    tag, seen = "v" + ".".join(map(str, offered)), paths.state() / "newer-plugin.json"
    if paths.read_json(seen).get("version") == tag:
        return ""
    paths.write_json(seen, {"version": tag, "at": time.time()})
    return (f"The harness loaded synthesis {tag[1:]}, newer than the installed runtime {'.'.join(map(str, have))}, and a "
            f"session start never installs it. To install it, run `~/.synthesis/v5/bin/synthesis-release --install-only "
            f"--tag {tag}`, which verifies the tag is on GitHub's main and stable and no older than the runtime, then "
            "installs it from a fresh clone.")


def _upgrade_note(session_id, me) -> str:
    """Once per release, tell a session that last saw an older runtime what changed (Rajiv, 2026-10-06). A
    session recorded before 5.0.3 carries no version; if it started before this release was installed it is
    told too, with this release's notes, since what it started on is unknown (2026-10-07, synthesis-movement)."""
    from synthesis import __version__, board, paths
    from synthesis.install import version_tuple as number
    if me is None or me.version == __version__:
        return ""
    seen = me.version
    try:
        board.touch(session_id, version=__version__)
    except OSError:
        return ""  # said once, so never where that it was said cannot be kept
    try:
        older = bool(me.started) and me.started < (paths.home() / "current" / "HASH").stat().st_mtime
    except OSError:
        older = False
    if not seen and not older:
        return ""  # a session that began on this release has nothing to catch up on
    if seen and number(seen) > number(__version__):  # a deliberate rollback: say so plainly, no changelog
        return f"synthesis was rolled back from {seen} to {__version__}; hooks and guards now run {__version__}."
    log = paths.home() / "current" / "CHANGELOG.md"
    text = log.read_text(encoding="utf-8") if log.is_file() else ""
    sections = [s.strip() for s in re.split(r"(?m)^(?=## \[)", text) if (m := re.match(r"## \[([\d.]+)\]", s))
                and (number(seen) if seen else number(__version__)[:2] + (number(__version__)[2] - 1,)) < number(m.group(1))
                <= number(__version__)]
    was = f"from {seen} " if seen else ""
    loaded = f"{seen}'s" if seen else "from the release this session started on, which was not recorded"
    return (
        f"synthesis was upgraded {was}to {__version__} since this session last saw it. Hooks and guards already "
        f"run {__version__}; skill text loaded earlier in this conversation is {loaded}. Before relying on a skill the "
        "changes below name, re-read its SKILL.md, or run the synthesis-checkpoint skill in refresh-and-report mode for a "
        "full pass; restarting the app reloads everything.\n\n" + ("\n\n".join(sections) or "(no changelog found)")[:3000])


def session_start(payload, plugin=""):
    context, newer = _brief(payload, plugin)
    return _emit("SessionStart", context=context, message=newer)


def _brief(payload, plugin="") -> tuple:
    """(what a chat is told at its start, the part of it that the person is shown)."""
    from synthesis import autopilot, board, paths, project

    session_id = paths.session_id(payload)
    if not session_id:
        return "", ""
    known = board.load(session_id)
    session = board.touched(session_id, harness=paths.harness(payload), cwd=payload.get("cwd") or None,
                            briefed=known.project if known else "")
    unbound_dsh = session.harness == "dsh" and not session.project
    notes = [time.strftime("Local time: %A %Y-%m-%d %H:%M %Z (%z), from the session-start hook.")]
    why = ""
    try:
        board.save(session)
    except OSError as exc:  # it costs the session its record, never its start
        why = f"synthesis cannot keep this session's record ({exc})"
    if paths.links():
        why = ("a link stands where synthesis keeps a folder or file of its own, and it writes nothing through one: "
               + ", ".join(map(str, paths.links())))
    if why:
        notes.append(f"Tell the principal: {why}. Claims, messages and marks kept there are refused until it is put right; "
                     "`synthesis doctor` names each.")
    notes += [n for n in [_upgrade_note(session_id, known)] if n]
    project_dir = project.find(session.project) if session.project else None
    notes += [project.brief(project_dir, session_id)] if project_dir else []
    run = autopilot.brief(payload)
    try:  # one ritual line: last close, streak, workdays never closed, weekly review owed (R5.1)
        from synthesis import rituals
        line = "" if unbound_dsh else rituals.session_line(str(payload.get("cwd") or os.getcwd()))
    except Exception:
        line = ""  # a ritual line must never cost a session its start
    notes += [n for n in (run, line) if n]
    if (paths.board() / "browser-tabs").is_dir():
        import sqlite3
        from synthesis import tab_use
        recovered = _chrome_tabs(payload)
        if recovered:
            notes.append(recovered)
        try:
            with tab_use.ledger() as db:
                if tab_use.owned(db, session_id):
                    notes.append("This chat has browser work recorded. Read synthesis tabs mine at its task checkpoint.")
        except (OSError, sqlite3.Error):
            notes.append("Browser tab ownership could not be read. Keep tabs open until it is available.")
    try:  # uncommitted work in this checkout stays recoverable from the start of the session (2026-10-20)
        from synthesis import checkout
        checkout.snapshot(checkout.repo_of(str(payload.get("cwd") or os.getcwd())), "session start", session_id,
                          untracked=False)  # inside the hook's budget: tracked changes alone
    except Exception:
        pass  # a snapshot must never cost a session its start
    try:  # messages another Mac's handoff carried in the project's records: a count and a pointer, never their words
        notes += project.carried_note(session.project, project_dir) if project_dir else []
    except OSError:
        pass  # a project's inbox must never cost a session its start
    unread = [] if unbound_dsh else board.inbox(session_id, session.project)
    notes += [f"{len(unread)} unread board message(s): run `synthesis inbox`."] if unread else []
    kept = [] if session.project or session.harness in ("codex", "dsh") else board.waiting(session_id)
    notes += [f"This session is bound to no project, so mail addressed to one does not reach it. Mail it has not read is "
              f"waiting for: {', '.join(kept[:8])}{f' and {len(kept) - 8} more' if len(kept) > 8 else ''}. If this session works on one of them, `synthesis resume "
              f"{kept[0]}` binds it and delivers the mail."] if kept else []
    _ran(payload, "session_start")  # this hook is running: struck before the note is read, so a harness's own start does not name it
    guard_note = _unguarded_note()
    if unbound_dsh and guard_note:
        guard_note = "Synthesis has a hook warning on this Mac. Details are available in the local Synthesis doctor."
    notes += [n for n in (_window_note(session.harness, session.project), guard_note) if n]
    if session.harness == "claude-code":
        from synthesis import sandbox
        notes += [n for n in [sandbox.leaving_note()] if n]
    from synthesis import approvals
    if not approvals.shut(payload):  # a DeepSeek chat, bound or not, is told to ask with the guard's hold alone (C9)
        from synthesis import decisions
        notes.append(decisions.DSH_GUIDE if session.harness == "dsh" else decisions.GUIDE)
    newer = _newer_plugin_note(plugin)
    try:  # the day's check for a newer release (A88), which no hook waits for: a prompt the person types carries the offer
        from synthesis import update
        update.look()
    except Exception:
        pass  # a check must never cost a session its start
    return "\n\n".join(notes + ([newer] if newer else [])), newer


HARNESSES = {"codex hook trust": "Codex", "muse hook approval": "Muse"}


def _ran(payload: dict, event: str) -> None:
    """A hook that runs is one its harness has approved: strike its own event from what the doctor saw not running
    there under this release, and no other (2026-11-13, a review: a start hook that ran was taken for proof that
    the guard runs). What was seen under another release is the doctor's to look at again. The harness is the one
    in whose own folder of session records the payload's transcript is a file, read past any link: never the
    environment's, since the doctor's self-test runs this hook from whatever shell the doctor is in, and never a
    path that only looks like a record (measured 2026-11-13 on 35 Codex sessions: each one's record was at least a
    second old when its first hook ran). Muse hands its hooks no transcript, so only the doctor's next look clears
    Muse; in Claude Code, which asks for no approval, nothing is read. The strike is this process's own word, made
    once the handler has answered and only where the note is free: a note someone holds is left for the hook's
    next call, and whoever runs this hook by hand with a real record's path strikes too, until the doctor's next
    look, which reads the harness's own trust, writes what it sees."""
    try:
        from synthesis import __version__, paths
        where = payload.get("transcript_path")
        where = os.path.realpath(where) if isinstance(where, str) and where else ""
        for name, harness in paths.HOOK_APPROVALS.items() if where and os.path.isfile(where) else ():
            if where.startswith(os.path.realpath(paths.transcript_roots()[harness]) + os.sep) and event in paths.waits().get(name, {}).get("waiting", ()):
                paths.note_wait(name, lambda old: {**old, "waiting": [e for e in old["waiting"] if e != event],
                                                   "struck": {**old["struck"], event: time.time()}}
                                if old and old["version"] == __version__ and event in old["waiting"] else None, wait=False)
    except Exception:
        pass  # a note must never cost a hook its answer


def _unguarded_note() -> str:
    """What was last seen of the hooks in Codex and in Muse, where not all is well: the hooks that were not running
    when the doctor looked and have not run since, with the doctor's own line for what mends it (an approval, or a
    plugin that registers no hooks), and a harness nothing has looked at since this release replaced the one it was
    seen under (a harness can ask for its approval again when the plugin changes)."""
    try:
        from synthesis import __version__, paths
        said, stale = [], []
        for name, entry in paths.waits().items():
            hooks, one = [e.replace("_", "-") for e in entry["waiting"]], len(entry["waiting"]) == 1
            when, since = time.strftime("%a %H:%M", time.localtime(entry["at"])), f"{'has' if one else 'have'} not been seen to run since"
            listed = f"its {' and '.join(filter(None, [', '.join(hooks[:-1]), hooks[-1]]))} hook{'' if one else 's'}" if hooks else ""
            if entry["version"] != __version__:
                stale.append(HARNESSES[name])
            elif hooks and entry["untold"]:
                said.append(f"{HARNESSES[name]}: the doctor could not tell whether its hooks run when it looked ({when}: {entry['said']}), "
                            f"and {listed} {since}.")
            elif hooks:
                said.append(f"{HARNESSES[name]}: {listed} {'was' if one else 'were'} not running when the doctor looked ({when}) and {since}"
                            + f" (the doctor's line then: {entry['said']})" * bool(entry["said"]) + ".")
            if hooks and entry["version"] == __version__ and "pre-tool-use" in hooks:
                said[-1] += " Nothing is known to guard a send or a deploy made from there."
        said += ["A harness's hook approval is the person's to give in that harness: tell them what waits, and give none yourself."] * bool(said)
        return " ".join(said + [f"Whether {' and '.join(stale)} run{'s' * (len(stale) == 1)} synthesis's hooks has not been checked since "
                                f"synthesis changed to {__version__}: `synthesis doctor` checks it."] * bool(stale))
    except Exception:
        return ""  # a note must never cost a session its start


def _window_note(harness: str, project: str) -> str:
    from synthesis import sends
    window = sends.window()
    if window and harness == "dsh" and (not project or window.get("project", "") not in ("", project)):
        return "A Synthesis send window is open. Its details are available locally."
    return sends.describe(window) if window else ""


AWAY = 600  # seconds: a pause after which what was in flight may have ended


def _away_note(me, now=None) -> str:
    """How long ago this session's last turn ended, once that is ten minutes or more. An agent cannot perceive a pause,
    and after an idle compaction its summary reads as current though written long before it took effect (2026-11-05:
    a summary of a conversation whose last turn ended at 11:52, written at 12:46, took effect at 14:14). A turn the
    person interrupts records no end, so the note then counts from the turn before it."""
    ended = me.ended if me else 0.0
    now = time.time() if now is None else now
    if not ended or now - ended < AWAY:
        return ""
    minutes = int((now - ended) // 60)
    hours, days = minutes // 60, minutes // 1440
    span = (f"{minutes} min" if minutes < 60 else f"{hours} h {minutes % 60} min" if hours < 24
            else f"{days} day{'s' * (days > 1)} {hours % 24} h")
    when = time.strftime("%H:%M" if time.localtime(ended)[:3] == time.localtime(now)[:3] else "%A %Y-%m-%d %H:%M",
                         time.localtime(ended))
    return (f"It is {time.strftime('%H:%M', time.localtime(now))}; this session's last turn ended at {when}, {span} "
            "ago. What the conversation says is in flight (background tasks, CI runs, deploys, replies awaited) is as "
            "of then: check each before relying on it or reporting it.")


def _carried_since(session_id: str, me) -> list:
    """Messages another Mac's handoff carried in the bound project's records that arrived since this session was last
    told (a pull after it bound): a count and a pointer, once for each new message, never their words (5.20.0)."""
    try:
        from synthesis import board, paths, project
        folder = project.find(me.project) if me and me.project else None
        ids = board.carried_ids(me.project, folder) if folder else []
        told = paths.board() / "carried-told" / board._session_file(session_id).name
        known = set(paths.read_json(told).get("ids") or [])
        if not set(ids) - known:
            return []
        paths.write_json(told, {"ids": sorted(known | set(ids))})
        return [f"{len(ids)} message(s) carried in this project's records that this Mac has not shown: `synthesis inbox` "
                "shows them, each as the file's own words"]
    except (OSError, ValueError):
        return []  # a project's inbox must never cost a prompt


def _elsewhere_note(session_id: str, codes) -> str:
    """One line, once for each change (`banner.news`), when an ask the principal has not answered has waited two minutes in
    another chat, the time in which two asks in three are answered: which chats and how long each has, never a code or what is asked,
    which stay in the chat that asked (2026-12-22: about one ask in five ran out of time, half as he typed elsewhere)."""
    from synthesis import approvals, banner, board
    now, chats = time.time(), {}
    for session, _, _, told, until in approvals.waiting(session_id, codes) if session_id and codes else []:
        other = board.load(session)
        if now - told >= 120 and not (other and other.root == session_id):  # a thread this chat spawned asks through it
            chats.setdefault(session, (other, []))[1].append(until)

    def name(other) -> str:
        return f"{other.project or 'no project'} in {other.harness or 'a chat'}" if other else "a chat off the board"
    if not (chats and banner.news(session_id, [end for _, ends in chats.values() for end in ends])):
        return ""

    def left(seconds: float) -> str:
        return f"{int(seconds // 3600)} h" if seconds >= 7200 else f"{max(1, int(seconds // 60))} min"
    parts = [f"{name(other)} ({len(ends)} ask(s), {left(min(ends) - now)} left)" for other, ends in chats.values()]
    return ("The principal has approval asks waiting in other chats: " + "; ".join(parts) + ". Say so in one line at the "
            "start of your reply. Each is answered in the chat that asked, where its code counts.") if parts else ""


def _sits_here(harness: str, record: str, turn: str) -> bool:
    """Whether a person is at the chat a prompt came to, to be offered an update (A88): Codex names what began the turn, and
    starts most threads for itself; Claude Code says how it was started, and `claude -p` and the SDKs have nobody to ask. A
    DeepSeek chat and an Antigravity one are left out: their sandboxes refuse an install's writes."""
    from synthesis import approvals
    return harness in ("muse", "opencode") or (harness == "codex" and approvals.began(record, turn) in approvals.TYPED_TURNS) or (
        harness == "claude-code" and not os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"))


WOKEN = "A board wake came after its mail was read, so no turn runs for it."


def user_prompt_submit(payload):
    """Grant approvals the principal typed, brief a session whose project changed, deliver board messages, and run no turn
    for a wake whose mail was read once it was queued (A91: the harness cannot take a queued prompt back)."""
    from synthesis import approvals, board, finish, paths

    prompt, turn, shut = str(payload.get("prompt") or payload.get("user_prompt") or ""), str(payload.get("turn_id") or ""), ""
    if paths.harness(payload) == "dsh":  # what the principal typed among the messages dsh claimed, and why none may grant (C9)
        from synthesis import dsh
        prompt, shut = dsh.typed_text(payload.get("messages")), dsh.uncounted(payload)
    approvals.remember(paths.session_id(payload), str(payload.get("transcript_path") or ""))  # where the CLI finds it later
    waiting, harness, record = set(approvals.pending()), paths.harness(payload), approvals.transcript(payload)
    shut = approvals.shut(payload) or shut  # where a typed code grants nothing, and why
    told = approvals.keep_tellings(waiting)  # when each chat told the principal of its ask, kept with it before any answer counts
    codex = harness == "codex" or bool(turn)  # Codex alone names a turn, which a typed code counts by (A39)
    explanations = []
    withdrawals = [] if shut else approvals.withdraw_from_prompt(prompt, record, paths.session_id(payload), turn, codex)
    notes = list(withdrawals)
    notes += [] if shut else [f"Approved by the principal: {s}" for s in approvals.grant_from_prompt(
        prompt, record, paths.session_id(payload), turn, codex, held=explanations, dsh=harness == "dsh")]
    notes += explanations
    notes += [f"Not granted: {shut}"] if shut and approvals.typed_codes(prompt) else []
    try:  # where the harness recorded the prompt before this hook ran; else at the turn's next tool call or its end
        notes += [f"Took effect: {s}" for s in apply_effects(payload)]
    except Exception:
        pass
    # A typed code that matched nothing is said aloud, so no one assumes it took (2026-10-13)
    typed = [] if shut else approvals.counted(prompt, record, turn, codex)
    carded = {c for _, _, said in approvals.card_answers(prompt) for c in approvals.mentioned(said)}
    turned = set() if shut or not codex else set(approvals.typed_codes(prompt)) - set(typed)  # in a turn he did not begin
    anew = f"Check whether the action ran; if it did not, {approvals.AGAIN}" if harness == "dsh" else ""
    notes += [f"Not granted: no pending request has the code {c}. It may have expired (an ask waits a day, one tied to the moment "
              f"15 minutes), ended when what it covers changed, been used or been mistyped. {anew or 'Check the outcome before requesting a new preview.'}" for c in [*typed, *sorted(turned)] if c not in waiting]
    session_id = paths.session_id(payload)
    missed = {c: approvals.reply_deadline(c, session_id) for c in ([] if shut or withdrawals else approvals.mentioned(prompt))
              if c in waiting and c not in typed}
    notes += [f"Not granted: no current reply window verified here for {c}. Do not re-enter it. " + (anew or "Check for a "
              "timely answer and verify the outcome before requesting a fresh preview.") for c, when in missed.items() if not when]
    recovery = [f"{c} (reply by {when})" for c, when in missed.items() if when and c in turned]
    if recovery:
        notes.append("Keep the pending previews in this chat. Present them together in one confirmation card with an "
                     "empty answer field. Show the original full preview for each of these codes: " + ", ".join(recovery) +
                     ". The principal can type the codes there while this turn continues. Omit selectable answers.")
    notes += [(f"Not granted: the pending code {c} was typed in a turn begun by {approvals.begun_by(approvals.began(record, turn))}. "
               "Codex did not identify the person who submitted this particular message (A39).") if c in turned else
              (f"Not granted: the pending code {c} is in the message, but not as a plain approval in the principal's own "
               "words: the word approve with the code right after it on its line, nothing before the word in its sentence "
               "but yes, ok or please, and in its paragraph no question, condition or change (if, unless, once, after, "
               "before, until, but, except), quotation, negation or tagged block (R10). If the principal meant it, ask "
               "them to type the word and the code alone.") if c not in carded
              else (f"Not granted: the pending code {c} is in a question card's answer, but it counts there only typed by the "
                    "principal right after the word approve, in an answer to a card this session's record shows asking, none "
                    "of whose options carries the code (a picked option is the agent's words), given in the turn that asked "
                    "it or in one a card's answer began (R12). Ask them to type the word and the code in the card's answer "
                    "or the main chat.")
              for c, when in missed.items() if when]
    me = board.load(session_id) if session_id else None
    project_id = me.project if me else ""
    shown, woke = [], False
    if session_id:
        woke = board.woken(session_id, prompt)  # a wake being delivered: its record goes before the inbox is read
        unread = board.inbox(session_id, project_id)
        wakes = prompt.lstrip().startswith(board.AUTOPILOT_WAKE)
        idle = WOKEN if woke else finish.idle(prompt) if wakes else ""  # its mail was read after it was queued (A91), or its run waits for him
        if idle and not unread and not notes:
            told = "\n\n".join([*BRIEF, idle + " Answer this prompt in one short line and run nothing."])
            BRIEF.clear()
            return _say({"decision": "block", "reason": idle, "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": told}})
        if me:
            with contextlib.suppress(OSError):  # a board that takes no write costs a prompt nothing; a session's start names it
                board.touch(session_id, prompted=time.time())  # a turn begins: a wake queued from now on waits behind it
        if (paths.state() / "macs" / "told").is_dir():  # what became of its messages to chats on the other Macs
            from synthesis import macs
            notes += macs.arrived(session_id)
        notes += [n for n in [_away_note(me), _upgrade_note(session_id, me)] if n]
        if me and me.project and me.project != me.briefed:  # after `synthesis use`, once
            from synthesis import project
            found = project.find(me.project)
            notes += [project.brief(found, session_id)] if found else []
            with contextlib.suppress(OSError):
                board.touch(session_id, briefed=me.project)
        if unread and harness == "dsh" and not project_id:
            notes.append(f"{len(unread)} local board message(s) await project selection.")
            unread = []  # leave the messages on the board until this chat is bound
        for m in unread[:5]:
            if len(m["text"]) > 1500:  # a condition at the end can change this request or the ones after it
                break
            notes.append(f"Board message {board.message_heading(m)}:\n{m['text']}")
            shown.append(m)
        if len(unread) > len(shown):
            reason = "The next message needs a full read. " if len(shown) < 5 else ""
            notes.append(f"{reason}{len(unread) - len(shown)} more unread: run `synthesis inbox` before acting.")
        elif woke:  # what the wake's own words ask for is done here
            notes.append("This prompt is a board wake, and " + ("every unread message is shown above: there is nothing more to read."
                         if shown else "its mail was already read: answer it in one short line and run nothing."))
        notes += _carried_since(session_id, me)
    try:  # said where the principal types: a wake or a helper's report is not his prompt, and would use the telling up
        his = (not woke and not prompt.lstrip().startswith(board.AUTOPILOT_WAKE)
               and approvals.typed_text(prompt).replace(approvals.CUT, "").strip())
        notes += [n for n in [his and _elsewhere_note(session_id, told)] if n]
        seated = his and (harness == "dsh" or _sits_here(harness, record, turn))
        notes += [n for n in [finish.prompted(session_id, approvals.typed_text(prompt) if seated else "")] if n]
        if his and _sits_here(harness, record, turn):
            from synthesis import update
            notes += [n for n in [update.offer(session_id)] if n]
    except Exception:
        pass  # what waits in other chats, or an update, must never cost a prompt
    notes += [n for n in [_window_note(harness, project_id)] if n]  # every session sees an open window
    result = _emit("UserPromptSubmit", context="\n\n".join(notes))
    if shown:
        sys.stdout.flush()
        with contextlib.suppress(OSError):  # shown again at the next prompt, never lost
            board.mark_read_messages(session_id, shown)
    return result


GUARD_SECONDS = 4.0  # the guard's own deadline, under the 5 seconds each harness gives the hook


class _Late(BaseException):  # past every `except Exception` in the guard's own work, so its deadline holds
    pass


def _late(signum, frame):
    raise _Late()


def _chrome_tabs(payload, config=None, tool=""):
    """Registration never grants permission to use a browser or close a tab."""
    from synthesis import paths
    uses = None
    if tool:
        from synthesis import tab_use
        uses = tab_use.chrome_uses(payload, config, tool)
    try:
        if not tool and (not (paths.board() / "browser-tabs").is_dir() or paths.harness(payload) != "claude-code"):
            return ""
        from synthesis import tab_use
        return tab_use.chrome_receipts(payload, paths.config() if config is None else config, tool, uses)
    except Exception:
        if uses:
            raise  # a reader must acquire a hold before a competing close can proceed
        return "Browser registration unavailable. Keep uncertain tabs open and check synthesis tabs mine."


def pre_tool_use(payload, began=None):
    """Guard one call, within GUARD_SECONDS of `began` (by default the hook process's start when it runs as the hook,
    else now): past it the call is held, so a guard slowed by a cold repository read or a lock answers, closed, before
    a harness gives up on it (Codex and Muse let a call through on their timeout). The deadline stops git and any other
    process the guard started, and the answer is printed once it is cancelled (review round 2 of 5.21.0)."""
    import signal

    began = (BEGAN if __name__ == "__main__" else time.monotonic()) if began is None else began
    tab_note = ""
    late = (f"synthesis guard did not answer within {GUARD_SECONDS:g} seconds, so the call is held: try it again, and "
            "run synthesis doctor if it keeps happening")
    before = signal.signal(signal.SIGALRM, _late)
    signal.setitimer(signal.ITIMER_REAL, max(0.01, GUARD_SECONDS - (time.monotonic() - began)))
    try:
        try:
            from synthesis import approvals, guards, paths  # the guard's own module loads inside its deadline too

            guards.hook_answers()  # this call's records wait for this answer
            try:
                apply_effects(payload)  # what a code typed this turn approved, before the call it was typed for is judged
            except Exception:
                pass  # tried again at the next hook event; the call is judged all the same
            tool = str(payload.get("tool_name", ""))
            tool_input = payload.get("tool_input") or {}
            try:
                config, unreadable = paths.config(), None
                paths.keep_homes(config)  # the Claude folders it names, for a call judged while it cannot be read (C2)
                paths.keep_trusted(config)  # and the files it names that a guard reads where they stand (H9)
            except (OSError, ValueError) as exc:
                config, unreadable = paths.homes_unread(), exc
            if unreadable is not None and not guards.file_tool(tool):  # held: a shell, a send, a browser, and every MCP tool
                # but one whose name says it only reads, whose server writes past every sandbox (H7); anything else passes
                reason = (f"synthesis guard config is unreadable ({unreadable}); fix {paths.config_file()}"
                          if guards.guarded(tool, tool_input) else "")
            else:  # a file tool is judged without the config it cannot read: the folders and settings it guards need none (22.20),
                # the other Claude folders those the last config read in full named, and each ~/.claude* (`paths.homes_unread`)
                try:
                    reason = _noted(payload, "held") or guards.check(tool, tool_input, config, cwd=str(payload.get("cwd") or "") or None, session=payload)
                    if not reason and (tool.startswith(guards.BROWSER) or
                                       tool == "Bash" and "synthesis tabs" in str(tool_input.get("command", ""))):
                        try:
                            tab_note = _chrome_tabs(payload, config, tool)
                        except ValueError as exc:
                            reason = f"Chrome could not protect this page before use. {exc}"
                except approvals.Unverified as exc:
                    reason = str(exc)
                except Exception as exc:  # a guard that can't decide must not wave the call through
                    reason = f"synthesis guard failed ({type(exc).__name__}: {exc}); blocked rather than allowed"
                if reason and guards.ASKS_CODE.search(reason):
                    harness, turn = paths.harness(payload), str(payload.get("turn_id") or "")
                    reminder = (" Ask once with both typed choices, approve and reject followed by the same code. "
                                "Explain both consequences and recommend a choice with a reason. No buttons."
                                + DSH_HOLD * (harness == "dsh"))
                    before_time, split, deadline = reason.rpartition(" Reply by ")
                    if not reason.startswith("Preview only."):
                        reason = before_time + reminder + split + deadline if split else reason + reminder
                    if (harness == "codex" or turn) and approvals.began(approvals.transcript(payload), turn) not in approvals.TYPED_TURNS:
                        reason += " Show the exact preview now in a confirmation card with an empty answer field. Its typed answer can be counted while this turn continues."
        except _Late:
            reason = late
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
    except _Late:  # the alarm landed as the deadline was being taken down: held, as at the deadline (review round 5)
        reason = late
    except BaseException:  # an interrupt: this call's records are settled as held before it goes on
        _answer(False)
        raise
    finally:
        signal.signal(signal.SIGALRM, before)
    reason = reason or _astray(payload)
    try:
        # A held call ran nothing: its records are undone and its grants go back. An answer later than this may reach a
        # harness after its 5 seconds, when it lets the call through, so then its records stand and its grants stay spent.
        _answer(not reason or time.monotonic() - began > GUARD_SECONDS + 0.5)
    except Exception as exc:  # a record that cannot be written holds the call, and the answer still goes out
        reason = reason or f"synthesis guard could not record this call ({type(exc).__name__}: {exc}); blocked rather than allowed"
    return _emit("PreToolUse", deny=reason or "", context=tab_note) if reason or tab_note else 0


def _noted(payload, what: str) -> str:
    """What the harness's own module says beside the event: why it is `held` whatever the guard would say, or why the `brief` is due."""
    from synthesis import paths
    return str(next((payload[h][what] for h in paths.TRANSLATED if isinstance(payload.get(h), dict) and payload[h].get(what)), ""))


def _astray(payload) -> str:
    """Why one call of a turn that has worked for hours and closed nothing is held (`finish.running`), where the guard let it
    go. Every other call pays for one look at a file's time. A helper agent's call is never held for it, and nothing that
    fails here holds one."""
    try:
        from synthesis import paths
        session_id = paths.session_id(payload)
        asks = str(payload.get("tool_name") or "").startswith(("AskUserQuestion", "request_user_input"))
        if payload.get("agent_id") or paths.turn_moment(session_id).stat().st_mtime > time.time() and not asks:
            return ""
        from synthesis import finish
        said = finish.running(session_id, asks)
        return said and f"Nothing ran: {said} This call is held once, for that alone: made again, it runs."
    except Exception:  # most often no moment is kept
        return ""


def _answer(allowed):
    """Settle the records of the call this hook's check judged, if the guard's module ever loaded."""
    judged = sys.modules.get("synthesis.guards")
    if judged is not None and hasattr(judged, "answered"):
        judged.answered(allowed)


def stop(payload):
    """Apply what a code typed this turn approved, revise the reply once if it defers work or quotes words with no
    source (S15), hold a stopped project to its stop (`finish`), then let an autopilot run that owns a plan continue to
    its next item (R6). A turn that ends shows the person their project's line where it is news."""
    try:
        apply_effects(payload)
    except Exception:
        pass  # a sealed record that cannot be written now is tried again at the next hook event, until its code expires
    reason = None
    try:
        from synthesis import autopilot, finish, paths, reply_check
        config = paths.config()
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in paths.session_id(payload))
        marker = paths.approvals() / "stop" / f"{safe}.json" if safe else None
        previous = paths.read_json(marker) if marker is not None and payload.get("stop_hook_active") else {}
        last, stopped = previous.get("by", ""), bool(previous.get("finish"))
        watched = previous.get("handoff", {})
        handoff, watch = "", {}
        blockers = []
        reply = str(payload.get("last_assistant_message") or "")
        if safe and (watched or (paths.board() / "assignments").is_dir() or "for " in reply.lower()):
            from synthesis import assignments
            try:
                handoff, watch = assignments.turn_notice(paths.session_id(payload), reply, watched, blockers)
            except (OSError, ValueError) as exc:
                blockers.clear()
                handoff, watch = f"The assignment receipt could not be verified ({exc}).", {"unverified": True}
        reason, note, by = None, None, ""
        if handoff and not watched:
            reason = (handoff + " Check the request and standing routing instructions. If assignment was authorized, "
                      "use the ordinary durable send and cite its verified receipt. Identify any delivery blocker in "
                      "the reply. For a review-only draft, say it is for the principal's review.")
            by = "handoff"
        elif last != "reply":  # the reply this check already sent back is never sent back twice
            from synthesis import decisions
            reason = reply_check.check({**payload, "stop_hook_active": False}, config) or decisions.reply_problem(reply, payload)
            by = "reply" if reason else ""
        if not reason:
            reason = finish.turn_end(payload, stopped)
            by = "finish" if reason else ""
        if not reason:
            reason, note = autopilot.evaluate(payload, config)
            by = "autopilot" if reason else ""
            if reason:
                finish.running(paths.session_id(payload))  # the turn goes on, and its time with it
        line = "" if reason else finish.shown(paths.session_id(payload))
        if marker is not None and (by or marker.exists()):
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(json.dumps({"by": by, "handoff": watch, "finish": stopped or by == "finish"}), encoding="utf-8")
    except Exception:
        reason = None
        return 0  # fail open: a turn-end check that fails closed loops forever
    finally:
        try:  # the turn's end, for the next prompt's time-away note and a wake queued behind it; a turn sent back goes on
            from synthesis import board, paths
            if not reason and paths.session_id(payload):
                board.touch(paths.session_id(payload), ended=time.time())
            if paths.read_json(paths.state() / "update.json").get("to") == paths.session_id(payload):  # its turn is to offer an update
                from synthesis import update
                update.told(paths.session_id(payload), str(payload.get("last_assistant_message") or ""), ended=not reason)
        except Exception:
            pass  # a note's bookkeeping never costs a turn its end
    result = {"decision": "block", "reason": _defuse(reason)} if reason else {}
    visible = "\n".join(message for message in (handoff if watched else "", note, line, _chrome_tabs(payload)) if message)
    if visible:
        result["systemMessage"] = _defuse(visible)
    if result:
        _say(result)
    if blockers and not reason:
        try:
            assignments.reported(paths.session_id(payload), blockers)
        except (OSError, ValueError):
            pass  # The warning remains due if the ledger changed or could not be updated.
    return 0


DSH_HOLD = (" In this DeepSeek chat, make this hold your reply now, as it stands: the exact command or message it holds, the "
            "code, both typed choices and the deadline. Run no command before it, `synthesis approvals prepare` included: "
            "DeepSeek's sandbox refuses the write it makes, and this hold is already the ask.")


def apply_effects(payload) -> list:
    """What a typed code approved whose effect is a sealed record (a commit line, a send window, a batch: approvals.EFFECTS),
    applied by the hook once the session's own record shows the principal typing it, since a shell can no longer write
    the record itself (the guard's sandbox, design 2.3): at the prompt where the harness recorded it before this hook,
    else at the turn's next tool call or its end. Returns what took effect; one that fails is tried again later."""
    from synthesis import approvals
    done = []
    for path, data, shown in approvals.ready(payload):
        try:
            said = approvals.apply(path, data, shown, approvals.transcript(payload), EFFECT[data["kind"]])
        except Exception:
            continue
        done += [said] if said else []
    return done


def _line(grant: dict) -> str:
    from synthesis import commit_check, paths
    store = paths.line_allowances()
    paths.write_json(store, {"lines": {**commit_check.read_allowances(store), grant["subject"]["fp"]: time.strftime("%Y-%m-%d")}})
    return f"the commit line is approved ({grant['summary']}); commit again"


def _window(grant: dict) -> str:
    from synthesis import sends
    asked = grant["subject"]
    return "the send window it approved is open. " + sends.describe(sends.open_window(asked["hours"], asked["channels"],
                                                                                         asked["project"], asked["sends"]))


def _batch(grant: dict) -> str:
    from synthesis import sends
    batch = sends.checked(grant["batch"])
    if sends.batch_digest(batch) != grant["subject"]:
        raise ValueError("the batch the request carries is not the one its code was filed for")
    sends.filed(grant["subject"], grant["code"], float(grant["asked"]))
    return "the batch it approved is open. " + sends.describe_batch(sends.open_batch(batch, grant, grant["session"]))


EFFECT = {"disclosure-line": _line, "send-window": _window, "send-batch": _batch}


def _asked_wakes() -> None:
    """Start each wake a sandboxed session left (`board.ask_wake`), since no sandbox holds a hook: eight at a time, each mark
    read by its name alone, as two session ids, and with no wait for what it starts. The folder is opened through no link
    and 64 of its entries are looked at, so nothing that a sandboxed shell leaves there keeps a hook waiting."""
    from synthesis import paths
    folder, asked = paths.board() / "asked-wakes", []
    with contextlib.suppress(OSError), paths.within(folder / "-", make=False) as held, os.scandir(held) as found:
        asked = [entry.name for _, entry in zip(range(64), found) if entry.is_file(follow_symlinks=False)][:8]
    if not asked:
        return
    from synthesis import sandbox, update, wait
    if sandbox.in_sandbox():
        return  # `synthesis doctor` runs this hook from the shell it is in: the wake is left for one that no sandbox holds
    for mark in asked:
        target, _, sender = mark.partition("@")
        with contextlib.suppress(OSError):
            if paths.remove(folder / mark) and sender[:1].isalnum() and target[:1].isalnum():  # two hooks may take one: one wake is held
                try:
                    update._start("wake", target, f"--asked-by={sender}")
                except OSError as exc:  # this home has no launcher
                    wait.unwoken(sender, target, str(exc))


def idle(payload) -> int:
    """Watch for a wake beside an idle Claude Code chat (`wait.idle`), on a Mac that carries messages to another: 2 wakes it.
    A run with no person at it has nobody to wait for, and a fault here costs the chat nothing."""
    from synthesis import paths
    if not (paths.install_dir() / "macs.json").exists() or os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return 0
    try:
        from synthesis import wait
        return wait.idle(paths.session_id(payload), payload.get("hook_event_name") == "SessionStart")
    except Exception:
        return 0


def _translated(argv, payload):
    """(the arguments without `--from <harness>`, the event as Claude Code would send it, or None where it asks nothing)."""
    at = argv.index("--from")
    name, rest = argv[at + 1], argv[:at] + argv[at + 2:]
    from synthesis import paths
    if name not in paths.TRANSLATED:
        raise SystemExit(f"synthesis has no adapter for {name}")
    import importlib
    module = importlib.import_module(f"synthesis.{name}")
    ASKED[:] = [module, rest[1], payload]
    return rest, module.payload(rest[1], payload)


def main(argv):
    event = argv[1] if len(argv) > 1 else ""
    if os.environ.get("SYNTHESIS_JUDGE_RUN") and event in ("session-start", "user-prompt-submit", "stop", "idle"):
        return 0  # inside the judge's own run (judge.MARKER): nothing to brief, record or judge, so a verdict is never judged; the guard still guards
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        payload = {}
    if "--from" in argv:
        argv, payload = _translated(argv, payload)
        if payload is None:
            return _say({})
    if event == "idle":
        return idle(payload)
    if event == "session-start":
        try:  # the first install only: an installed runtime is replaced only by the release tool, from a verified clone
            from synthesis import install
            if len(argv) > 2 and argv[2]:
                install.install(argv[2], first_only=True)
            if install.current_hash():  # launchers an older release's session start wrote are put right (round 2, N4)
                install.refresh_launchers(install._home())
        except Exception:
            pass  # a failed first install must never block a session; doctor reports it
    from synthesis import approvals, paths
    approvals.IN_HOOK = True  # a request this process files is sealed, and named as the hook's
    if paths.old_board():  # seven lstat calls; true only after an older release wrote the board where it used to be
        try:
            from synthesis import install
            install.move_board(paths.home())
        except Exception:
            pass  # never blocks a call; doctor names what is left
    if paths.old_approvals():  # one lstat once approvals/ is there; true only on the first event after the sandbox's release
        try:
            from synthesis import install
            install.move_approvals(paths.home(), take_lines=False)
        except Exception:
            pass  # never blocks a call; doctor names what is left
    handler = {"session-start": session_start, "user-prompt-submit": user_prompt_submit,
               "pre-tool-use": pre_tool_use, "stop": stop}.get(event)
    if not handler:
        return 0
    due = _noted(payload, "brief")
    if due:
        BRIEF.append(_brief({**payload, "source": due})[0])
    code = handler(payload, argv[2] if len(argv) > 2 else "") if event == "session-start" else handler(payload) if not due or "prompt" in payload else 0
    if BRIEF:
        _emit("UserPromptSubmit")
    if ASKED:  # nothing to say, which some harnesses take only as an answer of their own
        _say({})
    sys.stdout.flush()  # the answer is out before anything else is looked at: a harness may stop a hook that runs late
    _ran(payload, event.replace("-", "_"))  # once it has answered: a handler that fails has not shown that it runs
    _asked_wakes()
    from synthesis import banner
    banner.look(BEGAN)  # the count of asks waiting, where one is due
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
