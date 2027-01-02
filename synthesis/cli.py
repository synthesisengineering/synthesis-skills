"""The `synthesis` command: board, projects, approvals and health in one small CLI."""

from __future__ import annotations

import argparse
import errno
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from synthesis import __version__, board, paths, project


def _session(args) -> str:
    given, own = getattr(args, "session", ""), paths.session_id()
    if given and own and given != own:  # a shell acts only as the session it belongs to
        sys.exit(f"refused: this shell belongs to session {own}; it cannot act as {given}")
    session_id = given or own
    if not session_id:
        sys.exit("no session id: pass --session or run inside a harness session")
    return session_id


def cmd_tabs(args) -> int:
    import sqlite3
    from synthesis import tab_use
    try:
        result = tab_use.command(args)
    except (ValueError, OSError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        refused = args.action not in ("instance", "mine", "status") and isinstance(exc, PermissionError) and str(
            exc.filename or "").startswith(str(paths.board()))  # the board's record, never a --read inventory
        print(f"tab coordination: the tab record cannot be written from this chat ({_refusal(exc)}), "
              "so nothing was recorded" if refused else f"tab coordination: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


def _refusal(exc: OSError) -> str:
    """Why a write of synthesis's own state was refused, as the person in the chat needs it (2026-12-21: in a DeepSeek
    chat's shell, whose sandbox keeps the synthesis home read-only, resume ended in a traceback and tabs in sqlite's
    words). The sandbox is named where the kernel says this process is inside one and the refusal is one it gives:
    Seatbelt's EPERM (a file's own mode gives EACCES)."""
    from synthesis import sandbox
    return "its sandbox keeps it read-only" if exc.errno == errno.EPERM and sandbox.in_sandbox() else f"the system refused the write: {exc}"


def cmd_claim(args) -> int:
    from synthesis import checkout
    sid = _session(args)
    try:
        session = board.claim(sid, args.paths, take_stale=args.take, project=args.project, goal=args.goal,
                              harness=paths.harness(), root=paths.root_session(sid))
    except board.ClaimConflict as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print("claimed:\n  " + "\n  ".join(session.claims))
    claimed = [board.as_claim(p) for p in args.paths]
    try:
        found = checkout.dirty_under(claimed)  # someone's uncommitted work already here (2026-10-20)
    except checkout.Unreadable as exc:
        found = []
        print(f"note: {exc}, so whether anyone's uncommitted work is already here cannot be said", file=sys.stderr)
    checkout.snapshot_paths(claimed, "claim", sid)
    for f in found[:10]:
        last = checkout.last_claimant(f, exclude=sid)
        print(f"note: {f} already has uncommitted changes" + (f", last claimed by {last['session']} (project "
              f"{last.get('project') or '-'})" if last else ", under no recorded claim")
              + "; keep them: edit around them, commit them with yours, or ask their owner on the board")
    return 0


def cmd_release(args) -> int:
    """Releasing leaves no uncommitted work behind unowned (IR-07; 2026-10-20). A close commits the session's
    completed, claimed work, every hook running (a checkpoint, R15), or hands work in progress, uncommitted, to a named
    session or project, which is told what it now holds."""
    from synthesis import checkout, integrate
    sid = _session(args)
    me = board.load(sid)
    held = getattr(me, "claims", [])
    wanted = {board.normalize(p) for p in args.paths}
    going = [c for c in held if not args.paths or c in wanted or c.removesuffix("/**") in wanted]
    try:
        changed = checkout.dirty_by_repo(going)
    except checkout.Unreadable as exc:  # what nobody could read is never released as clean
        print(f"refused: {exc}, so the uncommitted work under these claims cannot be told; nothing was released",
              file=sys.stderr)
        return 1
    left_dirty = [os.path.join(repo, rel) for repo, files in sorted(changed.items()) for rel in files]
    shots = checkout.snapshot_paths(going, "release", sid)
    for repo, files in sorted(changed.items()) if changed and not args.hand_to else ():
        sha, why = integrate.checkpoint(repo, files, args.message, sid)
        if why:
            print(f"refused: {why}\nNothing was released: commit the work, or hand it on with "
                  "`synthesis release --hand-to <session|project:id> ...`.", file=sys.stderr)
            return 1
        print(f"{repo}: committed {len(files)} file(s) at {sha[:12]}" + integrate.unpublished(repo))
    if left_dirty and args.hand_to:
        board.message(args.hand_to, sid, "Handing you uncommitted changes I leave in: " + ", ".join(left_dirty[:10])
                      + (f" (snapshot {shots[0][:10]}; `synthesis journal <path>` says whether each was kept, and "
                         "`--show` gives back what was)" if shots else "")
                      + ". They are yours to commit or carry on.")
    before = len(held)
    left = len(getattr(board.release(sid, args.paths or None), "claims", []))
    print(f"released {before - left} claim(s)" if before > left or not args.paths else "no claim matched: nothing released")
    return 0 if before > left or not args.paths else 1


def cmd_journal(args) -> int:
    from synthesis import checkout
    if args.show:
        sys.stdout.flush()
        sys.stdout.buffer.write(checkout.show(args.show, args.path))  # byte for byte: a binary file, CRLF line ends
        sys.stdout.buffer.flush()
        return 0
    for row in checkout.journal(args.path)[:args.limit]:
        left = row.get("left", [])
        print(f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(row['at']))}  {row['sha'][:10] or 'none kept':<10}  "
              f"{row['reason']:<14} {row.get('session', '')[:8]:<8}  {row['repo']}: {', '.join(row['files'][:4])}"
              + (f" and {len(row['files']) - 4} more" if len(row["files"]) > 4 else "")
              + (f"; {row.get('left_count', len(left))} not kept (past a limit, unreadable, or holding a credential): "
                 f"{', '.join(left[:4])}" if left else "")
              + ("; untracked files not looked at" if row.get("tracked_only") else ""))
    return 0


def cmd_index(args) -> int:
    from synthesis import checkout
    try:
        print(checkout.index_set(args.project, args.field, args.value, paths.session_id()))
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_who(args) -> int:
    """The seats that can be reached, with their claims; --all adds the stale ones. A seat that holds a live wait is
    reachable for the wait's whole bound (2026-11-12: nine hours into a wait this list left it out), and its row says
    until when it waits; STALE stays what it was, a seat quiet past the threshold, whose claims no longer block. The chats
    of the person's other Macs follow, as each Mac last listed them (`macs`)."""
    from synthesis import macs, wait
    now = time.time()
    found = board.sessions()
    for name in board.NEWER:
        print(f"note: session file {name} was written by a newer synthesis (schema above {board.SCHEMA}); "
              "update this plugin to read it fully, and never edit the file by hand")
    for s in sorted(found, key=lambda s: -s.seen):
        until = max((w["until"] for w in wait.live(s.session)), default=0)
        if s.stale and not until and not args.all:
            continue
        age = int((now - s.seen) / 60)
        print(f"{s.short or '-':<7} {s.session}  {s.harness:<11} {s.project or '-':<34} {age:>4} min ago{'  STALE' if s.stale else ''}"
              + (f"  waiting until {time.strftime('%H:%M', time.localtime(until))}" if until else "")
              + (f"  in session {s.root}" if s.root else ""))
        for c in s.claims:
            print(f"    {c}")
    for line in macs.rows():
        print(line)
    return 0


def cmd_carry(args) -> int:
    """One look at the repositories that carry chat lists and messages between the person's Macs: what its schedule runs."""
    from synthesis import macs
    return macs.look()


def cmd_wake(args) -> int:
    """Wake an idle session for mail it has not read. A hook runs this too, `--asked-by` the sandboxed session that left the wake."""
    from synthesis import macs, wait
    me = args.asked_by or _session(args)
    try:
        if "@" in macs.here(args.to):
            raise board.AddressError("a chat on another Mac is woken there by the message itself, when it arrives")
        target = board.resolve(macs.here(args.to), exclude=me)
        how = wait.wake(target, me, outside=bool(args.asked_by)) if wait.unread(target.session) else "it has no unread message"
    except (OSError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        if args.asked_by:  # started by a hook, where no one reads what it prints
            wait.unwoken(me, args.to, str(exc))
        return 1
    print(f"{args.to}: {how}")
    return 0


def cmd_msg(args) -> int:
    """Send, and say what will deliver it (2026-11-11: mail to a project no session was bound to sat unseen)."""
    from synthesis import macs, wait
    me = _session(args)
    before = wait.live()  # who watches, read before sending: a watcher may take the message and go before we ask
    try:
        to, there = macs.route(args.to, me, args.text)
        if there:  # its chat is on another Mac
            print(f"sent to {there['said']}@{there['name']}: {macs.send(to, there, me, args.text, args.durable)}.")
            return 0
        sent = board.message(to, me, args.text, durable=args.durable)
    except (OSError, ValueError) as exc:
        print(f"refused: {exc}" + (macs.elsewhere(args.to) if isinstance(exc, board.NobodyHere) else ""), file=sys.stderr)
        return 1
    try:
        posted, target = board.delivery(sent, to, me, args.text, durable=args.durable)
    except (OSError, ValueError, TypeError) as exc:
        print(f"Delivery unverified ({sent.name}). Check the destination inbox before retrying. {exc}", file=sys.stderr)
        return 1
    reached, name = posted.get("session"), to[len("project:"):]

    def nudged(seat) -> str:
        try:
            return wait.wake(seat, me)
        except OSError as exc:  # the message is delivered all the same
            return f"it could not be woken ({exc})"
    how = (wait.watching(reached, me, before) or "it reads it at its next prompt" + (f"; {nudged(target)}" if args.wake else "") if target
           else f"it is kept for every session that works on {name}" if args.durable
           else f"no session is bound to {name} now: it is kept for the next one that runs `synthesis resume {name}`")
    if args.wake and not reached:  # a kept message names no one session: each live session on the project is nudged, once
        how += "".join(f"; {s.short}: {wait.watching(s.session, me, before) or nudged(s)}" for s in board.sessions()
                       if s.project == name and s.awake and s.session != me)
    print(f"sent to {args.to}: {how}" + ("" if reached else macs.elsewhere(to)))
    if posted.get("assignment"):
        print(f"Assignment receipt {sent.name} in {args.to}.")
    return 0


def cmd_assignment(args) -> int:
    from synthesis import assignments
    me = _session(args)
    try:
        if args.action == "expect":
            assignments.expect(me, args.to, args.notice)
        elif args.action == "hold":
            assignments.hold(me, args.to, args.notice, args.reason or "")
        result = assignments.status(me, args.to, args.notice)
    except (OSError, ValueError) as exc:
        print(f"assignment: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result))
    return int(args.action == "status" and result["receipt"] is None)


def cmd_worktree(args) -> int:
    from synthesis import worktree
    return worktree.main((["--session", args.session] if args.session else []) + args.rest)


def cmd_inbox(args) -> int:
    session_id = _session(args)
    me = board.load(session_id)
    others: list = []
    unread = board.inbox(session_id, me.project if me else "", recent_hours=args.recent, others=others)
    folder = project.find(me.project) if me and me.project else None
    messages, unreadable = board.carried(me.project, folder) if folder else ([], [])
    refused = (unread or messages) and not args.peek and board.marking_refused(session_id, me.project if messages else "")
    if refused:  # shown now, a message would stay unread and be shown again: none is shown until it can be marked
        print(f"inbox: {len(unread) + len(messages)} message(s) wait and none is shown: the read record cannot be written "
              f"from this chat ({_refusal(refused)}), so a message shown now would stay unread and be shown again. Run "
              "`synthesis inbox` where the board can be written, or `synthesis inbox --peek` to read without marking.",
              file=sys.stderr)
        return 2
    for m in unread:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(m['at']))
        print(f"--- {when} {board.message_heading(m)}\n{m['text']}", flush=True)
        if not args.peek:
            board.mark_read_messages(session_id, [m])
    for m in messages[:20]:  # another Mac's handoff carried these in the project's records: the file's own words, quoted,
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(m["at"])) if m["at"] else "at a time it does not give"
        print(f"--- carried in {me.project}'s records ({m['file']}), from {m['from']} by its own header, {when}")
        quoted = "\n".join(f"    > {line}" for line in (m["text"].splitlines() or [""]))
        print(quoted, flush=True)
        if not args.peek:
            board.mark_carried(me.project, [m["id"]])
    if len(messages) > 20:
        print(f"{len(messages) - 20} more carried message(s): run `synthesis inbox` again")
    for line in [*others, *unreadable]:
        print(f"not read as a message: {line}", file=sys.stderr)
    return 0


def cmd_sends(args) -> int:
    """The send window, batches and the day's send ledger. A window or a batch opens only on the principal's code for
    exactly it: this command files the request, which grants nothing, and the hook opens it once the session's own
    record shows him typing the code (the guard's sandbox: a shell writes nothing sealed). `close` ends both early."""
    from synthesis import sends
    if args.action == "review":
        print("The installed guard presents this review before the command runs. Run the exact launcher line "
              "printed by sends batch or sends open in the originating chat.", file=sys.stderr)
        return 2
    if args.filed_body is not None and args.action != "checked-draft":
        print("--filed-body requires checked-draft and current recipient readings", file=sys.stderr)
        return 2
    if args.action in ("reader-view", "checked-draft"):
        from synthesis.recipient_review import Draft, load_capture
        try:
            if args.action == "reader-view" and (not args.reader or args.readings):
                raise ValueError("reader-view requires --reader and the current draft")
            if args.action == "checked-draft" and (not args.readings or args.reader):
                raise ValueError("checked-draft requires --readings and the current draft")
            draft = Draft(load_capture(args.file))
            if args.action == "reader-view":
                output = draft.reader_view(args.reader)
            else:
                output = draft.checked(load_capture(args.readings), filed_body=args.filed_body)
            print(json.dumps(output, ensure_ascii=False))
            return 0
        except (OSError, ValueError, RecursionError) as exc:
            print(f"reader check: {exc}", file=sys.stderr)
            return 2
    if args.reader or args.readings:
        print("reader options require reader-view or checked-draft", file=sys.stderr)
        return 2
    if args.action == "upload":  # the bytes of a file approved with its post, on the go the hook filed for this line (A70)
        try:
            print(sends.upload(args.file))
            return 0
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            print(f"Nothing was shared: {exc}", file=sys.stderr)
            return 2
    if args.file and args.action != "batch":  # the review of 5.23.0: `sends open -- -h` took -h as a file and opened
        print("a file goes only with `synthesis sends batch`", file=sys.stderr)
        return 2
    if args.action == "batch":
        return _batch(args)
    if args.action in ("composer-check", "composer-focus"):  # what a browser entry's send reads of the page; the cursor put in its box
        print(sends.COMPOSER_CHECK if args.action == "composer-check" else sends.COMPOSER_FOCUS)
        return 0
    if args.action == "script":  # the page script that sends one browser entry, last in its send step
        prefix, _, number = args.entry.partition(":")
        found = [d for d in sends.batches() if prefix and d["digest"].startswith(prefix.lower())] if number.isdigit() else []
        entries = found[0]["entries"] if len(found) == 1 else []
        entry = entries[int(number) - 1] if 0 < (int(number) if number.isdigit() else 0) <= len(entries) else {}
        if not sends.conversation(str(entry.get("to") or "")):
            print("name a Messenger or LinkedIn entry of one open batch: --entry <digest prefix>:<its number in the listing>", file=sys.stderr)
            return 2
        print(sends.send_script(entry))
        return 0
    if args.action == "open":
        window = sends.asked(args.hours, args.channels, args.project, args.sends)
        try:
            sends.check_window(window["hours"], window["channels"], window["sends"])
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2
        from synthesis import approvals
        with approvals.issuing({"session_id": _session(args)}):
            print(sends.window_request(window))
    elif args.action == "close":  # the principal's stop: the window and every open batch, by a mark beside the state
        was, ended = sends.window(), len(sends.batches())
        sends.close_mark()
        print("send window closed" if was else "no send window was open")
        print(f"{ended} batch{'es' if ended != 1 else ''} ended" if ended else "no batch was open")
    elif args.action == "status":
        print(sends.describe(sends.window()) if sends.window() else "no send window is open")
        print("\n".join(sends.describe_batch(b) for b in sends.batches()) or "no batch is open")
    else:
        for e in sends.ledger(args.date or time.strftime("%Y-%m-%d")):  # a browser send step by what its script did
            said = {False: "not sent (its send script declined): ", None: "unconfirmed (no report from its send script yet): "}.get(
                e.get("sent"), "") if "sent" in e else ""
            print(f"{time.strftime('%H:%M', time.localtime(e['at']))}  {e['channel']:<10} {e['how']:<8} {said}{e['summary']}")
    return 0


def _batch(args) -> int:
    """`synthesis sends batch <file>` prints what the principal approves (with --show every text too, asking nothing)
    and files the request for exactly the digest of the file as it reads it, carrying the batch: the hook opens it on his
    code, typed in the session's own record, so the file no longer matters once it is read (the guard's sandbox)."""
    from synthesis import sends
    try:
        batch = sends.read_batch(args.file)
    except (OSError, ValueError) as exc:
        print(f"This batch can't open: {exc}", file=sys.stderr)
        return 2
    if args.show:
        print(sends.batch_listing(batch, show=True))
    else:
        from synthesis import approvals
        with approvals.issuing({"session_id": _session(args)}):
            print(sends.batch_request(batch, args.file))
    return 0


def cmd_use(args) -> int:
    if project.find(args.project) is None:
        print(f"no single project named {args.project} under {[str(r) for r in project.roots()]}", file=sys.stderr)
        return 1
    board.touch(_session(args), project=args.project, harness=paths.harness())
    print("\n".join([f"active project: {args.project}"] + project.carried_note(args.project, project.find(args.project))))
    return 0


def cmd_finish(args) -> int:
    from synthesis import finish
    return finish.command(args.project, args.said)


def cmd_brief(args) -> int:
    session = board.load(_session(args)) if not args.project else None
    name = args.project or (session.project if session else "")
    project_dir = project.find(name) if name else None
    if project_dir is None:
        print("no active project; run `synthesis use <project>`", file=sys.stderr)
        return 1
    print(project.brief(project_dir, paths.session_id()))
    problems = project.check(project_dir)
    if problems:
        print("\nRecord problems:\n- " + "\n- ".join(problems))
    return 0


def cmd_resume(args) -> int:
    session_id = getattr(args, "session", "") or paths.session_id()
    try:
        print(project.resume(args.project, session_id, switch=args.switch, refresh=args.refresh))
    except project.Unbound as exc:  # the brief was read; the binding was refused
        print(exc.brief)
        print(f"Nothing was bound: the board cannot be written from this chat ({_refusal(exc.why)}), so it still has this "
              f"session {f'working {exc.was}' if exc.was else 'bound to no project'}. The brief above is shown for "
              "reading only.", file=sys.stderr)
        return 1
    return 0


def cmd_handoff(args) -> int:
    if args.writer_id:
        print(project.writer_id(_session(args)))
        return 0
    if args.records:
        ok, lines = project.publish_records(_session(args), args.records, args.message)
        print("\n".join(lines))
        return 0 if ok else 1
    lines = project.handoff(_session(args), args.message)
    print("\n".join(lines))
    return 0 if lines and lines[-1].startswith("READY") else 1


def cmd_sessions(args) -> int:
    """Export and read the agent session transcripts kept under the synthesis home (sessions.py)."""
    from synthesis import sessions
    kinds = tuple(k for k in (args.kinds or "").split(",") if k)

    def out(rec: dict, line: str) -> None:
        print(json.dumps(rec, ensure_ascii=False, default=str) if args.json else line)

    recover = args.resume_request is not None or args.verify_resume is not None
    if recover and (args.action != "workspace" or not args.json or args.resume_request == "" or args.verify_resume == ""):
        print("Recovery requires sessions workspace THREAD --json and a citation or receipt.", file=sys.stderr)
        return 2
    if args.compare is not None and args.action != "workspace":
        print("--compare is available with sessions workspace.", file=sys.stderr)
        return 2
    if args.show_directories and args.compare is None:
        print("--show-directories needs sessions workspace --compare BEFORE AFTER.", file=sys.stderr)
        return 2
    if args.action == "export" and args.lost:
        try:
            print(sessions.lost(args.lost))
        except (ValueError, PermissionError) as exc:  # not one the stamp names, or still there; or the principal's code is needed, or is not theirs
            print(exc, file=sys.stderr)
            return 1 if isinstance(exc, ValueError) else 2
    elif args.action == "export":
        report = sessions.export(0 if args.all else args.days, args.session or "", rebuild=args.rebuild, scheduled=args.scheduled)
        print("\n".join(report[:1] + report[1:][-50:] + [f"{len(report)} line(s)"]) if report else "nothing new to export")
        if args.scheduled:  # the hourly job also fetches; a fetch that fails is the doctor's to say, not the copy's
            print("\n".join(sessions.fetch()))
        if any("not exported" in line or "not copied" in line for line in report):  # 2026-11-12: every copy was refused, and it exited 0
            stamp = sessions.root() / ".state" / "export.json"  # left before this is said, unless the archive itself could not be written
            print(next((line for line in report if line.startswith("not exported")), f"{paths.read_json(stamp).get('failed')} transcript(s) "
                  f"could not be copied: `synthesis doctor` says how each is cleared, and {stamp} names each with why"), file=sys.stderr)
            return 1
    elif args.action == "sync":
        report = sessions.sync(args.workspace, push=not args.no_push)
        print("\n".join(report) or "no sessions repo configured (config sessions_repos)")
        return 1 if any(line.startswith("FAILED") for line in report) else 0
    elif args.action == "list":
        for m in sessions.catalog(args.workspace, args.project)[:args.limit]:
            out(m, f"{m.get('last', '')[:16]}  {m.get('harness', '?'):11s} {m.get('session', '?')}  {m.get('records', 0)} records  "
                   f"{','.join(m.get('projects', [])) or '-'}  {m.get('folder')}")
    elif args.action in ("show", "workspace"):
        if args.action == "workspace" and not args.target:
            print("Name a session id or its unique prefix.", file=sys.stderr)
            return 2
        try:
            found = sessions.workspace_archives(args.target) if args.action == "workspace" else sessions.find(args.target)
        except (OSError, ValueError) as exc:
            print(f"Cannot read session archives: {exc}", file=sys.stderr)
            return 2 if args.compare is not None or recover else 1
        if len(found) != 1:
            print(f"{len(found)} sessions match {args.target!r}; give more of the id", file=sys.stderr)
            return 2 if args.compare is not None or recover else 1
        if args.action == "workspace":
            try:
                thread, archives = found[0]
                if recover and args.target != thread:
                    raise ValueError("Recovery requires the exact logical thread id.")
                rows = sessions.in_time([row for archive in archives for row in sessions.workspace_history(archive, thread)])
                if recover:
                    info = sessions.workspace_recovery(thread, archives, rows, before=args.resume_request, receipt=args.verify_resume)
                    out(info, "")
                    return {"prepared": 0, "match": 0, "different": 1, "incomplete": 2}[info["result"]]
            except (OSError, ValueError) as exc:
                print(f"Cannot read workspace history: {exc}", file=sys.stderr)
                return 2 if args.compare is not None or recover else 1
            if args.compare is not None:
                try:
                    comparison = sessions.workspace_comparison(rows, *args.compare, show_directories=args.show_directories)
                except ValueError as exc:
                    print(exc, file=sys.stderr)
                    return 2
                result = comparison["result"]
                detail = [f"{key.title()} {', '.join(comparison[key])}." for key in ("compared", "changed", "missing") if comparison[key]]
                if args.show_directories:
                    detail.extend(f"{label} directory: {json.dumps(path)}." for label, path in
                                  (("Earlier", comparison["directories"]["before"]), ("Later", comparison["directories"]["after"])))
                refs = [str(ref) if "#" in str(ref) else f"#{ref}" for ref in args.compare]
                out(comparison, f"{comparison['harness']} {comparison['session']} {refs[0]} to {refs[1]} "
                    f"({result}). " + " ".join(detail))
                return {"match": 0, "different": 1, "incomplete": 2}[result]
            if not rows:
                print("This session archive contains no recorded workspace evidence.", file=sys.stderr)
                if archives[0].get("harness") == "claude-code":
                    print("The Mac that has the original Claude transcript can rebuild this session's export "
                          "with synthesis sessions export --rebuild --session <session-id>.", file=sys.stderr)
                return 1
            for row in rows:
                event = next((f" {key}={row[key]}" for key in ("turn_id", "event_id") if key in row), "")
                out(row, f"{row['harness']} {row['session']} #{row['seq']}  {row.get('at', 'time unrecorded')}  "
                    f"{row['source']}{event}  {json.dumps(row['workspace'], ensure_ascii=False)}")
            if all(row["source"] == "session_start" for row in rows):
                print("Only the session-start directory was recorded. Turn workspace history is unavailable.", file=sys.stderr)
            return 0
        rows = (sessions.around(found[0]["folder"], args.seq) if args.seq is not None else
                sessions.in_time(sessions.records(found[0]["folder"], kinds, whole=args.whole)))
        if args.seq is not None and not rows:  # said, never shown as a record with no words
            print(sessions.no_record(found[0], args.seq), file=sys.stderr)
            return 1
        who = f"[{found[0].get('harness')} {sessions.short(str(found[0].get('session')))}] "  # no line begins with a bare `#<seq>`
        for rec in rows:
            out(rec, who + sessions.render(rec, 0 if args.whole or rec.get("seq") == args.seq else args.width))
        if args.seq is not None and sessions.given_here(found[0], args.seq):  # a number this Mac gave, said as that
            print(sessions.given_here(found[0], args.seq), file=sys.stderr)
    elif args.action == "prompts":
        if not args.workspace:
            print("name the workspace whose prompts to list: --workspace <name>", file=sys.stderr)
            return 2
        day = (args.date or time.strftime("%Y-%m-%d"))[:10]
        try:  # a day is written one way on every Python (3.11 and later also read 20261030 and 2026-W44-5 as dates); a time may follow it
            sound = datetime.strptime(day, "%Y-%m-%d").date().isoformat() == day and bool(datetime.fromisoformat(args.date or day))
        except ValueError:
            sound = False
        if not sound:
            print(f"--date {args.date!r} is not a day: write it YYYY-MM-DD", file=sys.stderr)
            return 2
        found, late = sessions.typed(args.workspace, day)
        if late:  # everything typed that day is listed, or nothing is said
            print(f"the archive is not current, so what was typed on {day} cannot all be listed: {late[0]}"
                  + (f" (and {len(late) - 1} more)" if len(late) > 1 else "")
                  + ("" if late[0].startswith("not exported") else ". `synthesis doctor` says how each is cleared"), file=sys.stderr)
            return 2
        roots = [r and os.path.realpath(os.path.expanduser(r)) for r in args.records]  # each as the walk reads it; an empty name is no folder
        try:
            left = sessions.uncited(found, roots) if roots else found
        except (OSError, RecursionError) as error:  # read as an empty folder, it left every prompt open and no word of why
            where, why = getattr(error, "filename", None) or ", ".join(roots) or chr(34) * 2, getattr(error, "strerror", None) or error
            print(f"{where} cannot be read as records ({why}), so no record was checked and nothing is "
                  "said of what is open: give --records folders that are there, with records that can be read", file=sys.stderr)
            return 2
        known = sessions.catalog() if left else []
        names = {session: sessions.short(session, known) for session in {str(p["session"]) for p in left}}
        named = [f"{p['harness']} {names[str(p['session'])]} --seq {p['seq']}" for p in left]  # what `show` takes, and no citation
        where = f" under {', '.join(roots)}"
        if args.json:
            print(json.dumps({"workspace": args.workspace, "date": day, "prompts": len(found), "records": roots,
                              "open" if roots else "listed": named}))  # with no records, nothing was held against any: it lists
        else:
            for name, p in zip(named, left):
                print(f"{name}  {p['at'][11:16]}  {sessions.worded(p['text'], args.width)}")
            print(f"{len(found)} prompts on {day} in {args.workspace}" + (f", so nothing to cite{where}" if roots else "") if not (roots and found) else
                  f"all {len(found)} prompts on {day} in {args.workspace} are cited by a record{where}" if not left else
                  f"{len(left)} of {len(found)} prompts on {day} in {args.workspace} {'is' if len(left) == 1 else 'are'} cited by no record{where}")
        return 1 if roots and left else 0
    else:  # recent, search: each record under as much of its session's id as names it and opens it
        rows = (sessions.recent(args.project, args.workspace, args.limit) if args.action == "recent" else
                sessions.search(args.target, args.workspace, args.project, kinds)[:args.limit])
        known = sessions.catalog() if rows else []
        names = {session: sessions.short(session, known) for session in {str(r.get("session")) for r in rows}}
        for rec in rows:
            out(rec, f"[{rec.get('harness')} {names[str(rec.get('session'))]}] {sessions.render(rec, args.width)}")
    return 0


def config_change(file: str) -> dict:
    """What applying a settings file changes in the guard's own settings: {"subject": what the principal's code binds
    (the file, every byte it holds and the settings it replaces), "data": its settings, "said": each key that changes,
    old and new}. ValueError for a file that holds no JSON object. The guard asks it of the same line (the sandbox)."""
    import hashlib
    from synthesis import install
    real = os.path.realpath(os.path.expanduser(file))
    try:
        if os.stat(real).st_size > 1 << 20:
            raise ValueError("it is larger than a megabyte")
        raw = install._read(Path(real))  # a regular file, opened without waiting: the guard asks this of an agent's path
        data = json.loads(raw)
    except (OSError, ValueError) as exc:
        data, why = None, f" ({exc})"
    else:
        why = ""
    if not isinstance(data, dict):
        raise ValueError(f"{file} holds no JSON object of settings{why}")
    try:
        now = paths.config_file().read_bytes()
    except FileNotFoundError:
        now = b""
    try:
        old = paths.config()
    except paths.Unreadable:  # a file of settings is how an unreadable one is mended
        old = {}
    said = [f"  {key}: {json.dumps(old[key])[:200] if key in old else '(not set)'} -> "
            f"{json.dumps(data[key])[:200] if key in data else '(removed)'}" for key in sorted(set(old) | set(data)) if old.get(key, KeyError) != data.get(key, KeyError)]
    return {"subject": {"file": real, "to": hashlib.sha256(raw).hexdigest(), "from": hashlib.sha256(now).hexdigest()},
            "data": data, "said": "\n".join(said)}


def cmd_config(args) -> int:
    """`synthesis config apply <file>`: the guard's own settings change only on the principal's code for exactly that
    file's content, and only outside the sandbox, since config.json is sealed (the guard's sandbox, design 2.3). The
    change is shown key by key; a file changed after his code is another change."""
    from synthesis import approvals
    try:
        change = config_change(args.file)
    except ValueError as exc:
        print(f"This settings file can't be applied: {exc}", file=sys.stderr)
        return 2
    if not change["said"]:
        print(f"{paths.config_file()} already holds these settings")
        return 0
    session = _shell(args)
    try:
        if approvals.consume("config", change["subject"], session) or approvals.answered("config", change["subject"], session):
            paths.write_json(paths.config_file(), change["data"])
            print(f"{paths.config_file()} changed:\n{change['said']}")
            return 0
    except (approvals.Unverified, approvals.Sealed) as exc:
        print(exc)
        return 2
    code = approvals.request("config", change["subject"], f"change the guard's settings from {change['subject']['file']}"[:160])
    print(f"This changes {paths.config_file()}, the guard's own settings, which changes what every approval means:\n"
          f"{change['said']}\nShow the principal this change and ask them to type {approvals.how(code)}; then run the identical "
          "command again outside the sandbox (config.json is sealed), with the file as it is now.")
    return 2


def cmd_searches(args) -> int:
    """The web searches a session has made, its sub-agents' included, against the principal's budget a session (config
    `search_budget`), with each of --agents N research agents' share of what is left, rounded down: run before a fan-out,
    the share goes in each brief (BACKLOG B5; 2026-09-23: six research agents each took the session's budget for its
    own). Exit 1 refuses the fan-out: a share under one search, or a budget against a count the records cannot tell."""
    from synthesis import sessions
    session, budget, config = args.session or paths.session_id(), paths.config().get("search_budget"), paths.config_file()
    if not session or args.agents < 1 or not (budget is None or type(budget) is int and budget >= 0):
        print("no session id: pass --session or run inside a harness session" if not session else
              "--agents is how many research agents would be dispatched: 1 or more" if args.agents < 1 else
              f"search_budget in {config} is {json.dumps(budget)}, not a whole number of web searches: the principal sets it",
              file=sys.stderr)
        return 2
    found, n = sessions.searches(session), args.agents
    used, named = found["count"], f"session {session}" + (f" ({found['harness']})" if found["harness"] else "")
    print(f"{named}: cannot tell how many web searches it made: {found['why']}" if used is None else
          f"{named}: {used} web search{'' if used == 1 else 'es'} made, read from its record and {found['agents']} of its sub-agents'")
    if budget is None:
        print(f"no search budget is set: the principal sets search_budget, the web searches a session may make, in {config}")
        return 0
    if used is None:
        print(f"budget: {budget} web searches a session; how many are used cannot be told")
        print(f"refused: the searches made cannot be told, so no share of the {budget} can be given: dispatch research agents "
              "that make no web search, or ask the principal", file=sys.stderr)
        return 1
    left = max(0, budget - used)
    print(f"budget: {budget} web searches a session; {used} used, {left} left")
    print(f"share: {left // n} web search{'' if left // n == 1 else 'es'} for each of {n} agent{'' if n == 1 else 's'}")
    if left // n:
        return 0
    print(f"refused: none of the session's {budget} web searches is left: ask the principal to raise search_budget before "
          "dispatching research agents" if not left else f"refused: {left} web search{'' if left == 1 else 'es'} left, under one "
          f"for each of {n} agents: dispatch at most {left} research agents, or ask the principal to raise search_budget", file=sys.stderr)
    return 1


def _asks(action: str, days: float) -> int:
    """`approvals waiting`: what the principal has been asked in every chat and has not answered, by chat, kind and
    time, never a code or a summary. `approvals stats`: what became of the requests settled in the last `days`."""
    from synthesis import approvals
    blocked = approvals.unreadable()
    if blocked:
        print(f"synthesis cannot read its approval state from inside this sandbox ({blocked}).", file=sys.stderr)
        return 1
    if action == "stats":
        print("\n".join(approvals.stats(days)))
        return 0
    rows = approvals.waiting()
    for sid, kinds, _, when, until in rows:
        chat = board.load(sid)
        print("  ".join((f"{chat.project or 'no project'} ({chat.harness or 'unknown'})" if chat else sid[:8], ", ".join(kinds),
                         "told " + time.strftime("%Y-%m-%d %H:%M", time.localtime(when)),
                         "reply by " + time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(until)))))
    print("Each is answered in the chat that asked, where its code counts." if rows else "No approval ask is waiting in any chat.")
    return 0


def cmd_approvals(args) -> int:
    """Show this chat's outstanding decisions without consuming them or contacting a provider."""
    from synthesis import approvals
    if getattr(args, "action", "") in ("waiting", "stats"):
        return _asks(args.action, args.days)
    session = _shell(args)
    if getattr(args, "action", ""):
        if args.action != "prepare" or not args.file:
            print("Nothing ran. Prepare a private JSON file first. Only the installed hook can review it or withdraw an ask, from "
                  f"the complete command on a line of its own, which starts with {paths.home() / 'bin/synthesis'}.", file=sys.stderr)
            return 1
        if paths.harness() == "dsh":  # its sandbox refuses the write a preparation makes, and the guard's hold is the ask (C9)
            print("Nothing ran. A DeepSeek chat prepares nothing: make the call the principal asked for, and when the guard "
                  "holds it, make that hold your reply as it stands.", file=sys.stderr)
            return 1
        from synthesis import decisions
        try:
            print(decisions.prepare(args.file, session))
        except (OSError, TypeError, ValueError, RecursionError) as exc:
            print(f"Could not prepare this decision. {exc}", file=sys.stderr)
            return 1
        return 0
    blocked = approvals.unreadable()
    if blocked or not session["session_id"]:  # never "nothing outstanding" where what waits cannot be read
        print(f"synthesis cannot read its approval state from inside this sandbox ({blocked}), so whether a hold waits in "
              "this chat is not known here. Show the principal the hold a call returned, as it stands, until its deadline."
              if blocked else "This shell names no chat, so which approvals are its chat's is not known here.", file=sys.stderr)
        return 1
    rows = approvals.outstanding(session)
    for code, state, deadline, summary in rows:
        when = time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(deadline)) if deadline else ""
        print("  ".join(part for part in (code, state, when, summary) if part))
    if rows:
        print("To decline before dispatch, type reject followed by the code in this chat. You can also type withdraw followed by the code. Use the provider receipt to confirm delivery.")
        if paths.harness() != "dsh" and not approvals.shut(None):  # a chat that can preview no action withdraws none so
            print(f"An ask that no longer applies: run its review command with withdraw in place of review. For all of them: {paths.home() / 'bin/synthesis'} approvals withdraw --all")
    else:
        print("No outstanding approvals in this chat.")
    return 0


def _shell(args) -> dict:
    """The session this shell belongs to, which only it may act as; empty where it names none."""
    given, own = getattr(args, "session", ""), paths.session_id()
    if given and own and given != own:
        sys.exit(f"refused: this shell belongs to session {own}; it cannot act as {given}")
    return {"session_id": given or own}


def cmd_install(args) -> int:
    """Replacing an installed runtime spends the principal's code for exactly what is installed, however this command was
    started (review round 1 of 22.18): a script, another program or a job reaches this check as the hook's never does."""
    from synthesis import install
    plugin = Path(args.plugin) if args.plugin else Path(__file__).resolve().parents[1]
    try:
        print(install.install(plugin, first_only=args.first, git_hooks=args.git_hooks, session=_shell(args)))
        if args.git_hooks:
            print(install.register_git_hooks())
    except install.Unapproved as exc:
        print(exc, file=sys.stderr)
        return 2
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"install failed: {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_uninstall(args) -> int:
    from synthesis import install
    try:
        print("\n".join(install.uninstall(dry_run=args.dry_run, session=_shell(args))))
    except install.InUse as exc:  # Codex's own hooks still run it (review round 2 of 5.21.0)
        print(f"stopped: {exc}")
        return 1
    except install.Unapproved as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


def cmd_doctor(args) -> int:
    from synthesis import doctor
    return doctor.main(args.rest)


def cmd_review(args) -> int:
    from synthesis import review
    return review.main(["--json"] * args.json + ["--fetch"] * args.fetch)


def cmd_version(args) -> int:
    print(__version__)
    return 0


def cmd_update(args) -> int:
    from synthesis import update
    return update.main()


def add_candidate(sub, *, check_python: bool) -> None:
    """Both the Autopilot helper and the installed launcher use the same read-only project command."""
    s = sub.add_parser("candidate", help="review a whole project backlog before a build, without starting a run")
    if check_python:
        s.add_argument("--project-python", required=True, action="append",
                       help="verify this Python name or path against the running launcher")
    s.add_argument("--backlog", required=True)
    s.add_argument("--include", nargs="+", help="compare the proposed outcome IDs with all compatible work")
    s.add_argument("--tree", default="", help="exact source tree for reuse and daily planning")
    s.add_argument("--reason", default="", help="why a third candidate cannot share an earlier cut or wait")
    s.set_defaults(fn=cmd_candidate)


def cmd_candidate(args) -> int:
    if hasattr(args, "project_python"):
        from synthesis import install
        try:
            if len(args.project_python) != 1:
                raise ValueError("select one project interpreter")
            install.verify_project_python(args.project_python[0])
        except (OSError, ValueError, AttributeError) as exc:
            print(f"candidate refused: {exc}", file=sys.stderr)
            return 2
    from synthesis.autopilot import candidate
    result = candidate(Path(args.backlog).expanduser(), args.tree, args.include, args.reason)
    print(json.dumps(result))
    return int(result["decision"] in ("review", "hold", "explain third"))


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="synthesis", description=__doc__)
    p.add_argument("--session", default="", help="session id (default: the harness's own)")
    sub = p.add_subparsers(dest="command", required=True)
    add_candidate(sub, check_python=True)
    s = sub.add_parser("tabs", help="coordinate a browser tab across chats")
    s.add_argument("action", choices=("opened", "hold", "finish", "keep", "status", "reserve", "cancel", "closed", "mine", "instance", "retire"),
                   help="finish releases a task. keep hands the tab to the person. retire ends a pending review or close after restart")
    s.add_argument("--browser", choices=("chrome", "safari"))
    s.add_argument("--profile", help="the verified common browser profile identifier")
    s.add_argument("--instance", help="the verified lifetime of this browser process")
    s.add_argument("--tab", type=int, help="native browser.tabs ID; omit both tab and instance for a profile hold")
    s.add_argument("--task", help="opaque task reference from the owning project's private record")
    s.add_argument("--read", type=Path, help="closed requires a fresh inventory of the verified profile after reservation")
    s.set_defaults(fn=cmd_tabs)
    s = sub.add_parser("claim", help="claim paths for this session")
    s.add_argument("paths", nargs="+")
    s.add_argument("--project", default=None)
    s.add_argument("--goal", default=None)
    s.add_argument("--take", action="store_true", help="take over overlapping stale claims")
    s.set_defaults(fn=cmd_claim)
    s = sub.add_parser("release", help="release some or all claims, committing the completed work under them")
    s.add_argument("paths", nargs="*")
    s.add_argument("--hand-to", default="", help="session or project:<id> that takes over uncommitted changes left")
    s.add_argument("-m", "--message", default="Update project records", help="the message of the commit a close makes")
    s.set_defaults(fn=cmd_release)
    s = sub.add_parser("journal", help="snapshots of uncommitted changes; --show SHA PATH prints a file from one")
    s.add_argument("path", nargs="?", default="")
    s.set_defaults(late="path")
    s.add_argument("--show", default="", metavar="SHA")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_journal)
    s = sub.add_parser("index", help="set one field of one project in the shared project index, committed alone")
    s.add_argument("action", choices=["set"])
    s.add_argument("project")
    s.add_argument("field")
    s.add_argument("value")
    s.set_defaults(fn=cmd_index)
    s = sub.add_parser("who", help="list live sessions and claims, and the chats of the person's other Macs")
    s.add_argument("--all", action="store_true")
    s.set_defaults(fn=cmd_who)
    sub.add_parser("carry", help="look once at the repositories that carry chat lists and messages between the person's Macs, as the "
                   "schedule does").set_defaults(fn=cmd_carry)
    s = sub.add_parser("msg", help="message a session id, short name or project:<id>, with @<Mac> after it for a chat on another Mac")
    s.add_argument("to")
    s.add_argument("text")
    s.add_argument("--durable", action="store_true", help="reach every session that works on the project")
    s.add_argument("--wake", action="store_true", help="also nudge an idle recipient through its own harness, where a command can")
    s.set_defaults(fn=cmd_msg)
    s = sub.add_parser("wake", help="nudge an idle session that has an unread message through its own harness, where a command can")
    s.add_argument("to")
    s.add_argument("--asked-by", default="", help=argparse.SUPPRESS)  # a hook's own, for a wake a sandboxed session left
    s.set_defaults(fn=cmd_wake)
    s = sub.add_parser("assignment", help="track an authorized project handoff and verify its destination receipt")
    s.add_argument("action", choices=("expect", "status", "hold"))
    s.add_argument("to", help="the exact project:<id> addressed by the assignment")
    s.add_argument("notice", help="the exact board message, including its distinct brief reference")
    s.add_argument("--reason", help="the concrete reason delivery is blocked, for hold")
    s.set_defaults(fn=cmd_assignment)
    s = sub.add_parser("worktree", help="create, retire or land a worktree", add_help=False)
    s.add_argument("rest", nargs=argparse.REMAINDER)
    s.set_defaults(fn=cmd_worktree)
    s = sub.add_parser("inbox", help="show and mark unread messages")
    s.add_argument("--recent", type=float, default=0, metavar="HOURS", help="every message from the last HOURS, read or not")
    s.add_argument("--peek", action="store_true", help="show unread messages and mark none")
    sub.add_parser("wait", help="wait for a message, a file or a command, holding a record on the board", add_help=False)
    sub.add_parser("audio", help="whether spoken alerts may play now; audio on --until, off, busy --read", add_help=False)
    s.set_defaults(fn=cmd_inbox)
    s = sub.add_parser("sends", help="open, close or show the send window and batches; list the day's sends")
    s.add_argument("action", choices=["open", "batch", "review", "close", "status", "log", "composer-check", "composer-focus", "script", "upload", "reader-view",
                                      "checked-draft"])
    s.add_argument("file", nargs="?", default="", help="batch file; the current short correspondence draft for a reader check; or upload: "
                   "<digest prefix>:<entry number>:<file ID>, a post with its file of an open batch")
    s.add_argument("--reader", default="", help="reader-view: the recipient whose visible copy is reviewed")
    s.add_argument("--readings", default="", help="checked-draft: the per-recipient findings for this exact draft")
    s.add_argument("--filed-body", help="checked-draft: compare a saved UTF-8 text body with the reviewed copy")
    s.set_defaults(late="file")
    s.add_argument("--show", action="store_true", help="batch: also print every text in full, and open nothing")
    s.add_argument("--entry", default="", help="script: <digest prefix>:<entry number>, a browser entry of an open batch")
    s.add_argument("--hours", type=float, default=0, help="how long the window stays open, at most 12")
    s.add_argument("--channels", default="", help="comma-separated: slack,email,chat,calendar,jira,confluence,"
                   "bitbucket,github,docs,notion,web, or all")
    s.add_argument("--project", default="", help="cover only sends from sessions on this project")
    s.add_argument("--sends", type=int, default=0, help="the planned sends, at most 50: the last one closes the window")
    s.add_argument("--date", default="", help="the ledger's day, YYYY-MM-DD (default today)")
    s.set_defaults(fn=cmd_sends)
    s = sub.add_parser("use", help="set this session's active project")
    s.add_argument("project")
    s.set_defaults(fn=cmd_use)
    s = sub.add_parser("brief", help="print a project's directive and current state")
    s.add_argument("project", nargs="?", default="")
    s.set_defaults(late="project")
    s.set_defaults(fn=cmd_brief)
    s = sub.add_parser("finish", help="a line for each project with an end: its day, steps closed, what shipped, what is next, whether it is stopped")
    s.add_argument("project", nargs="?", default="", help="one project's id, its folder or an unattended run's plan file: also what to do about it")
    s.add_argument("--said", default="", metavar="WORDS", help="the principal's own words, as they typed them in a chat of the project, that "
                   "lift its stop, add a step or move its date")
    s.set_defaults(late="project")
    s.set_defaults(fn=cmd_finish)
    s = sub.add_parser("resume", help="pick up a project: directive, state, next actions and warnings, or the question to ask first")
    s.add_argument("project", help="project id, or the project folder's absolute path")
    s.add_argument("--switch", action="store_true", help="switch this session to the project after the principal agreed")
    s.add_argument("--refresh", action="store_true", help="reread the local checkpoint and Git warnings for an already-bound chat")
    s.set_defaults(fn=cmd_resume)
    s = sub.add_parser("handoff", help="commit and push changes inside this session's claims")
    s.add_argument("-m", "--message", default="Update project records")
    mode = s.add_mutually_exclusive_group()
    mode.add_argument("--writer-id", action="store_true", help="print this chat's local project writer key without publishing")
    mode.add_argument("--records-only", dest="records", nargs="+", metavar="FILE", help="publish selected files of the bound project and keep working here")
    s.set_defaults(fn=cmd_handoff)
    s = sub.add_parser("sessions", help="export, sync, list, show, search agent session transcripts from every harness")
    s.add_argument("action", choices=("export", "sync", "list", "show", "workspace", "recent", "search", "prompts"))
    s.add_argument("target", nargs="?", default="", help="show or workspace: a session id or its start; search: a pattern")
    s.set_defaults(late="target")
    s.add_argument("--all", action="store_true", help="export: every transcript, not only those changed in --days")
    s.add_argument("--scheduled", action="store_true", help=argparse.SUPPRESS)  # the schedule's own run, marked for the doctor
    s.add_argument("--days", type=float, default=2, help="export: transcripts changed in the last N days (default 2)")
    s.add_argument("--session", default="", help="export: only this session")
    s.add_argument("--rebuild", action="store_true", help="export: read every transcript again from its start and keep what the "
                   "archive does not hold, after the numbers it has given; no record it holds is changed")
    s.add_argument("--lost", default="", metavar="SESSION", help="export: accept as lost a transcript that was never copied "
                   "and is gone, as the doctor names it; an agent needs the principal's code")
    s.add_argument("--no-push", action="store_true", help="sync: commit in each sessions repo but do not push")
    s.add_argument("--seq", type=int, help="show: the cited record, whole, and three either side")
    mode = s.add_mutually_exclusive_group()
    mode.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"), help="workspace: compare two record numbers or ARCHIVE#NUMBER citations")
    mode.add_argument("--resume-request", metavar="BEFORE", help="workspace: prepare a private Codex resume request without moving a chat")
    mode.add_argument("--verify-resume", metavar="RECEIPT", help="workspace: compare a fresh Codex turn with a prepared request")
    s.add_argument("--show-directories", action="store_true", help="workspace --compare: include the two recorded directory paths")
    s.add_argument("--date", default="", help="prompts: the day, YYYY-MM-DD (default today)")
    s.add_argument("--records", action="append", default=[], metavar="FOLDER",
                   help="prompts: list only those no text file under this folder cites; repeat for more; exit 1 while any is left")
    s.add_argument("--json", action="store_true", help="list, show, workspace, recent, search: one JSON object per line")
    s.add_argument("--project", default="")
    s.add_argument("--workspace", default="")
    s.add_argument("--kinds", default="", help="user,brief,assistant,reasoning,tool_call,tool_result,system,compaction,meta")
    s.add_argument("--whole", action="store_true", help="show: full tool outputs and injected text from the blobs")
    s.add_argument("--width", type=int, default=600, help="characters shown per record (0: all)")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_sessions)
    s = sub.add_parser("searches", help="count a session's web searches against search_budget, and each agent's share of the rest")
    s.add_argument("--agents", type=int, default=1, help="how many research agents a fan-out would dispatch (default 1)")
    s.add_argument("--session", default=argparse.SUPPRESS, help="the session to count (default: this one)")  # after the command too
    s.set_defaults(fn=cmd_searches)
    s = sub.add_parser("approvals", help="list pending decisions, what waits in every chat (waiting), what became of the "
                       "requests (stats), or prepare a tool preview without running it")
    s.add_argument("action", nargs="?", choices=("prepare", "review", "withdraw", "waiting", "stats"))
    s.add_argument("--all", action="store_true", help="for withdraw: every ask of this chat, answered by the hook")
    s.add_argument("--days", type=float, default=30.0, help="for stats: how many days back (default: 30)")
    s.add_argument("file", nargs="?", help="private JSON file to prepare, or the resulting reference for the hook")
    s.set_defaults(fn=cmd_approvals)
    s = sub.add_parser("config", help="apply a settings file to the guard's own settings, on the principal's code")
    s.add_argument("action", choices=["apply"])
    s.add_argument("file", help="a JSON file holding the whole of the new settings")
    s.set_defaults(fn=cmd_config)
    s = sub.add_parser("install", help="install the runtime from a plugin folder (default: this one)")
    s.add_argument("plugin", nargs="?", default="")
    s.set_defaults(late="plugin")
    s.add_argument("--git-hooks", action="store_true", help="also run the commit check for every repository")
    s.add_argument("--first", action="store_true", help="only into a home no runtime has been in, as the first-install bootstrap does")
    s.set_defaults(fn=cmd_install)
    s = sub.add_parser("uninstall", help="remove what install wrote; keep config and the board")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_uninstall)
    s = sub.add_parser("doctor", help="check the runtime, hooks and each harness's install", add_help=False)
    s.add_argument("rest", nargs=argparse.REMAINDER)
    s.set_defaults(fn=cmd_doctor)
    s = sub.add_parser("review", help="what is wrong on this Mac, in every workspace's repositories, records, claims, schedules and "
                       "install, with a repair plan; it changes nothing and no step runs")
    s.add_argument("--json", action="store_true", help="print the review as one JSON object")
    s.add_argument("--fetch", action="store_true", help="first fetch every repository and read the stable release's version; network")
    s.set_defaults(fn=cmd_review)
    sub.add_parser("version").set_defaults(fn=cmd_version)
    sub.add_parser("update", help="ask GitHub for the latest release and print the line that installs it; in a terminal, "
                   "offer to run that line").set_defaults(fn=cmd_update)
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except paths.Unreadable as exc:  # a command whose reader of the config handles nothing itself: one line, no traceback
        print(f"synthesis: the config cannot be read ({exc}); fix {paths.config_file()}", file=sys.stderr)
        return 2
    except OSError as exc:  # so too where a folder or file of synthesis's own takes no write
        if not any(paths.inside(str(exc.filename or ""), str(place)) for place in paths.places()):
            raise
        print(f"synthesis: {_refusal(exc)}", file=sys.stderr)
        return 2


def command_at(argv: list[str]) -> int:
    """Where the command stands in the CLI's words: the first word that is no option of the CLI's own (`--session` takes
    the next), so a word of a message is never taken for it. The guard finds it the same way."""
    return next((i for i, w in enumerate(argv) if not w.startswith("-") and argv[i - 1:i] != ["--session"]), len(argv))


def parsed(argv: list[str]) -> argparse.Namespace | None:
    """The words as the CLI reads them, argparse's own exit on an error or for help included; None for `wait`, `worktree`,
    `doctor` and `audio`, whose words their own parsers read. The guard reads `install` and `uninstall` with it, so what waits
    for the principal is what would run, and `synthesis sends ...`, so the two never read one command two ways (the
    review of 5.23.0)."""
    split = command_at(argv)
    if "".join(argv[split:split + 1]) in ("wait", "worktree", "doctor", "audio"):
        return None
    made = parser()
    args, rest = made.parse_known_args(argv)
    late = getattr(args, "late", "")  # the one name a command may leave out: after an option, argparse has already taken it as left out
    if len(rest) == 1 and late and getattr(args, late) == "" and not rest[0].startswith("-"):
        setattr(args, late, rest.pop())
    if rest:
        made.error("unrecognized arguments: " + " ".join(rest))
    return args


def _main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    split = command_at(argv)
    name = "".join(argv[split:split + 1])
    if name == "wait":  # its own options, and a command after `--`
        from synthesis import wait
        return wait.main(argv[split + 1:], _session(parser().parse_args(argv[:split] + ["wait"])))
    if name == "audio":  # quiet hours, the override and the free/busy read (BACKLOG A26)
        from synthesis import audio
        return audio.main(argv[split + 1:])
    if name in ("worktree", "doctor"):  # hand everything after it to that command's own parser untouched
        args = parser().parse_args(argv[:split] + [name])
        args.rest = argv[split + 1:]
        return {"worktree": cmd_worktree, "doctor": cmd_doctor}[name](args)
    args = parsed(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
