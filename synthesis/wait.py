"""Waiting for an expected event is a task (2026-11-11): `synthesis wait` blocks until the event or its bound, and
while it runs it holds a record on the board. A seat told to expect something ended its turn with nothing armed,
since a board message reaches a session only when a prompt is submitted; its first watcher then read the inbox,
which marks what it prints, and waited half an hour on mail addressed to a project its session was not bound to.

    synthesis wait message [--from <session|short|project:id>[@<Mac>]] [--for 30m] [--every 2s]
    synthesis wait file <path> [--for 30m] [--every 2s]
    synthesis wait run [--every 30s] [--for 30m] -- <command>
    synthesis wait checks <the address of a pull request or a run on GitHub> [--for 3h] [--every 30s]
    synthesis wait note "<what>" --by "<what will wake this seat>" [--for 30m]
    synthesis wait clear ["<what>"]
    synthesis wait list
    synthesis wait none "<why no answer is awaited>"

A wait prints one line when its event happens and exits 0; at its bound it exits 3 and says nothing arrived, so
silence cannot look like success; 2 for a bound it cannot read, one over twelve hours or a command that cannot
be started. A message is named by its sender and never printed: the seat reads it with `synthesis inbox`, which
is what marks it read. `checks` starts again, by itself and for as long as its bound allows, each job GitHub gave no
machine, so nobody is asked about a retry; it exits 1 when a check failed, and names it. `none` arms nothing: it is
the statement, kept on the board with its reason, that a message this seat sent awaits no answer.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path

from synthesis import board, paths

MAX_SECONDS = 12 * 3600
GRACE = 2  # the seconds a process that was asked to end has before it is killed
EDGE = 0.25  # the seconds before its bound from which a wait for a message or a file looks every 0.05 s


def span(text: str) -> float:
    """The seconds in "45s", "30m" or "2h" (a bare number is seconds), at most twelve hours."""
    found = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([smh]?)", str(text).strip().lower())
    seconds = float(found[1]) * {"": 1, "s": 1, "m": 60, "h": 3600}[found[2]] if found else 0
    if not 0 < seconds <= MAX_SECONDS:
        raise ValueError(f"{text!r} is not a bound this can keep: give seconds, minutes or hours (45s, 30m, 2h), at most 12h")
    return seconds


def said(seconds: float) -> str:
    hours, minutes, rest = int(seconds) // 3600, int(seconds) % 3600 // 60, int(seconds) % 60
    return " ".join([f"{hours} h"] * bool(hours) + [f"{minutes} min"] * bool(minutes) + [f"{rest} s"] * bool(rest or seconds < 60))


def _folder(session_id: str) -> Path:
    return paths.board() / "waits" / board._session_file(session_id).stem


def record(session_id: str, what: str, until: float, *, pid: int = 0, by: str = "", sender: str = "", every: float = 0) -> Path:
    """One wait a session holds: what is awaited, until when, and the process that watches with how often it looks
    (both 0 for a watcher the harness holds, which `by` names)."""
    path = _folder(session_id) / f"{time.time_ns()}-{pid}.json"
    paths.write_json(path, {"session": session_id, "what": what, "since": time.time(), "until": until, "pid": pid, "by": by, "from": sender,
                            "every": every})
    return path


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass  # it exists and is someone else's
    return True


def held(session_id: str = "", over: list | None = None) -> list[dict]:
    """The waits still held, of one session or of all: inside their bound and, where a process watches, that process
    alive. A record alone proves nothing. Read only: the file of each one that is over is added to `over`. Each carries
    its file, as `record`."""
    root = _folder(session_id) if session_id else paths.board() / "waits"
    found = []
    for file in sorted(root.rglob("*.json")) if root.is_dir() else []:
        entry = paths.read_json(file)
        if session_id and entry.get("session", session_id) != session_id:
            continue  # another session's, whose id shares this folder's name: not this one's to count or to remove
        if entry.get("until", 0) > time.time() and (not entry.get("pid") or _alive(int(entry["pid"]))):
            found.append({**entry, "record": file})
        elif over is not None:
            over.append(file)
    return found


def live(session_id: str = "") -> list[dict]:
    """`held`, with each record that is over removed."""
    over: list = []
    found = held(session_id, over)
    for file in over:
        with suppress(OSError):  # one that cannot be taken away counts no more for that: it is over
            paths.remove(file)
    return found


def sent_by(message: dict, sender: str) -> bool:
    """Whether a message is from the sender a wait names: a session id, its short name or project:<id>, on any Mac, or with
    `@<Mac>` on that one alone (`@<Mac>` by itself: any chat there)."""
    author, _, mac = str(message.get("from", "")).partition("@")
    name, _, there = sender.partition("@")
    if there and there.lower() != mac.lower():
        return False
    if name.startswith("project:"):
        far = message.get("far")
        works_on = far.get("project") if mac and isinstance(far, dict) else getattr(board.load(author), "project", "")
        return works_on == name[len("project:"):]
    return not name or name in (author, board.short_name(author))


def unread(session_id: str, sender: str = "") -> list[dict]:
    me = board.load(session_id)
    return [m for m in board.inbox(session_id, me.project if me else "") if sent_by(m, sender)]


def watching(session_id: str, sender: str, held: list | None = None, far: dict | None = None) -> str:
    """What a live watcher of that session does with a message this sender's would end, said with how often it looks
    (2026-11-12: "within seconds" was printed for one that looked every five minutes); "" when it has none. `held` is
    the waits as they stood before the message was sent: a watcher that has taken it since is still the one that will.
    `far` is what a message from another Mac says of its sender."""
    waits = [w for w in held if w.get("session", session_id) == session_id] if held is not None else live(session_id)
    every = min((w["every"] for w in waits if w.get("every") and w["what"].startswith("a message")
                 and sent_by({"from": sender, "far": far}, w.get("from", ""))), default=0)
    return "it is watching and " + ("wakes within seconds" if every < 10 else f"checks every {said(every)}") if every else ""


def unwoken(sender: str, session_id: str, why: str) -> None:
    """Tell a sandboxed session, which left its wake to a hook and went on, that it failed, and why."""
    board.notify(sender, session_id, f"Your wake did not reach this session ({why}). It reads your message at its next prompt.")


def _idle(session_id: str) -> Path:
    """The mark of the watcher an idle Claude Code chat last left (`idle`), in `state/`, where no sandboxed shell writes."""
    return paths.state() / "idle" / board._session_file(session_id).name


def watched(session_id: str) -> bool:
    """Whether a message wakes a Claude Code chat however long it has been quiet: the watcher it left runs, or began the turn it is in."""
    mark, seat = paths.read_json(_idle(session_id)), board.load(session_id)
    pid, woke = mark.get("pid"), mark.get("woke", 0)
    return bool(pid) and _alive(int(pid)) or bool(seat) and seat.ended < woke > time.time() - board.STALE_SECONDS


def idle(session_id: str, opened: bool = False, every: float = 15.0, settle: float = 2.0) -> int:
    """Wait beside an idle Claude Code chat for a wake, since no command wakes one from outside: the background half of its turn's
    end, and of its start where its app has just `opened` it (hooks.json, `asyncRewake`), whose exit of 2 wakes it with what stands
    on stderr. 0 where there is no more to wait for: a turn began, whose end leaves a watcher of its own, a later one took over, or
    the chat was closed. A wake left for it (`board.claim_wake`) is seen at once, or within two seconds where no system call tells."""
    import select
    mark, me, began, parent, left = _idle(session_id), os.getpid(), time.time(), os.getppid(), board._wake(session_id)
    paths.write_json(mark, {"pid": me, "at": began})
    with paths.within(left) as folder:
        told = select.kqueue() if hasattr(select, "kqueue") else None
        if told:
            told.control([select.kevent(folder, select.KQ_FILTER_VNODE, select.KQ_EV_ADD | select.KQ_EV_CLEAR, select.KQ_NOTE_WRITE)], 0)
        time.sleep(settle)  # that the turn ended is recorded first (`hook.stop`)
        while True:
            seat = board.load(session_id)
            if paths.read_json(mark).get("pid") != me or os.getppid() != parent or (seat and seat.prompted > began):
                return 0
            goes_on = seat and not opened and seat.prompted > seat.ended  # a reply sent back: that turn's end leaves another watcher
            if not goes_on and paths.remove(left) and unread(session_id):
                paths.write_json(mark, {"woke": time.time()})
                print(board.NUDGE, file=sys.stderr)
                return 2
            if told:
                told.control(None, 1, every)
            else:
                time.sleep(min(every, 2))


def _rewoken(session_id: str, seconds: float = 3.0) -> str:
    """What becomes of the wake left for a Claude Code chat: its watcher takes it away at once, or, where the chat is in a turn,
    the watcher that turn's end leaves."""
    left, mark, ends = board._wake(session_id), paths.read_json(_idle(session_id)), time.monotonic() + seconds
    while left.exists() and mark.get("pid") and _alive(int(mark["pid"])) and time.monotonic() < ends:
        time.sleep(0.05)
    if not left.exists():
        return "woken through its own harness"
    me = board.load(session_id)
    if me and max(me.prompted, mark.get("woke", 0)) > me.ended:
        return "it is in a turn, and is woken when that ends"
    return "it reads it when its app opens it again, or at its next prompt: no watcher runs for it now"  # and its wake stays till then


def wake(target, sender: str = "", run=subprocess.run, outside: bool = False) -> str:
    """Nudge an idle session through its own harness, where a command can: the text is fixed and points at the inbox. A
    harness runs what it queued only when the turn running ends and cannot take it back, so a seat holds one wake
    (`board.claim_wake`), and the prompt hook runs no turn for one whose mail was read by then (A91). A sandbox keeps a
    shell out of the harness's own folder, which its command writes in, so from there the wake is left for the next hook
    (2026-12-25, a Claude Code session in the sandbox could wake no Codex one). The run a hook starts, `outside`, takes the
    harness's command only from where one installs itself, never from PATH, and tells the sender of a wake that failed; one on
    another Mac learns it from that Mac's list (`macs`). A Claude Code chat wakes by its own watcher (`idle`), where it has one."""
    from synthesis import doctor, sandbox
    words, fed = {"codex": (["queue", "--thread", target.session, "--message", board.NUDGE], None),
                  "muse": (["session-message", "send", "--target", target.session], board.NUDGE)}.get(target.harness, (None, None))
    watched = target.harness == "claude-code" and _idle(target.session).exists()
    if not (words or watched) or target.session.startswith("-"):  # an id the board holds is never read as an option
        return (f"no command wakes a{'n' * (target.harness[:1] in ('a', 'o'))} {target.harness} session from outside it" if target.harness else
                "no command wakes a session of an unknown harness from outside it")
    inside, left = not outside and sandbox.in_sandbox(), "a hook wakes it from outside this sandbox, at the latest when this turn ends"
    if inside:
        board.ask_wake(target.session, sender)
        return left
    pending = board.claim_wake(target.session)
    if pending:
        return f"a wake queued for it at {time.strftime('%H:%M', time.localtime(pending))} is still pending, and delivers this too"
    if watched:
        return _rewoken(target.session)
    try:  # found as the doctor finds it: Codex lies inside its app, on no PATH
        command = doctor.find_client(target.harness, **({"which": lambda name: None} if outside else {}))
        done = run([command, *words], input=fed, capture_output=True, text=True, timeout=30) if command else None
        if done and done.returncode == 0:
            return "woken through its own harness"
        failed = " ".join((done.stderr or "").split())[-300:] or f"exit {done.returncode}" if done else f"no {target.harness} command found"
    except (OSError, subprocess.SubprocessError) as exc:
        failed = type(exc).__name__
    paths.remove(board._wake(target.session))  # nothing was queued, so the next message tries again
    if outside and sender and "@" not in sender:
        unwoken(sender, target.session, failed)
    elif inside is None:  # not macOS, where no system call tells: a sandbox may be why it failed
        board.ask_wake(target.session, sender)
        return f"it could not be woken from here ({failed}); {left}"
    return f"it could not be woken ({failed})"


def _signal(proc: subprocess.Popen, sig: int) -> bool:
    """Send a signal to each process of the group a try ran in; whether a process is left in it."""
    proc.poll()  # once collected, the try's own first process is no longer one that is left
    try:
        os.killpg(proc.pid, sig)
    except ProcessLookupError:
        return False
    except PermissionError:  # one of them runs as another user: the others got the signal
        pass
    return True


def _stop(proc: subprocess.Popen) -> None:
    """End what is left of the group a try ran in: each process is asked to end, and what is still there GRACE seconds
    later is killed. A process that moved itself to another group or session, as a daemon does, has left the try."""
    left, ends = _signal(proc, signal.SIGTERM), time.monotonic() + GRACE
    while left and time.monotonic() < ends:
        time.sleep(0.05)
        left = _signal(proc, 0)
    if left:
        _signal(proc, signal.SIGKILL)
    proc.wait()


def attempt(command: list[str], until: float) -> bool:
    """One try of a command: whether it exits 0 by `until`. It runs in a session of its own, so all it starts is one
    process group, and unless it succeeds in time that group is stopped with it: at the bound, when the try fails, and
    when this wait is itself told to end (2026-11-12: a worker a check had started ran on after the bound)."""
    quits = (signal.SIGTERM, signal.SIGHUP) if threading.current_thread() is threading.main_thread() else ()
    kept = {s: signal.signal(s, lambda number, frame: sys.exit(128 + number)) for s in quits if signal.getsignal(s) == signal.SIG_DFL}
    proc, done = None, False
    try:
        proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)  # a watcher is unattended: a try reads nothing from the terminal it was started in
        done = proc.wait(timeout=until - time.time()) == 0 and time.time() <= until
    except subprocess.TimeoutExpired:
        pass
    except OSError as exc:  # nothing started, so the wait refuses the command, in plain words only where they are true of what is there
        looked = [command[0]] if os.path.dirname(command[0]) else [os.path.join(d, command[0]) for d in os.get_exec_path() if command[0]]
        found = shutil.which(command[0], os.F_OK) or any(map(os.path.isdir, looked))  # a file by the name, or a folder where it was looked for
        missing = isinstance(exc, (FileNotFoundError, NotADirectoryError))  # a path through a file, or a PATH that ends with one, finds nothing
        plain = not shutil.which(command[0]) and ("is not executable" if found else missing and "was not found")
        raise ValueError(f"`{' '.join(command)}` could not be started: its program {command[0]!r} {plain or f'cannot be run ({exc.strerror})'}")
    finally:
        if proc and not done:
            _stop(proc)
        for s, handler in kept.items():
            signal.signal(s, handler)
    return done


def _watch(session_id: str, what: str, until: float, seconds: float, every: float, ready, sender: str = "", edge: float = EDGE) -> int:
    """Look every `every` seconds until a look finds the event or the bound comes. What a look that ends after the bound
    finds came too late (2026-11-12: mail that came 1.01 s into a wait of 1 s was reported as arrived), so from `edge`
    seconds before the bound, where a sleep that ends a little late still ends inside it, a look is made every 0.05 s."""
    held = record(session_id, what, until, pid=os.getpid(), sender=sender, every=every)
    try:
        while True:
            line, now = ready(), time.time()
            if line and now <= until:
                print(line)
                return 0
            if now >= until:
                print(f"nothing arrived in {said(seconds)}: still waiting for {what}", file=sys.stderr)
                return 3
            left = until - now
            time.sleep(max(0.05, min(every, left - edge)) if left > edge else min(every, left, 0.05))
    finally:
        paths.remove(held)


CHECKED = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/(?:(pull)/|actions/runs/)(\d+)\b")
UNSERVED = "not acquired by Runner"  # GitHub's own words on a job it had no machine for


def _gh(*words: str) -> str:
    """What `gh` prints; ValueError with its own last words where it fails."""
    try:
        done = subprocess.run(["gh", *words], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        if done.returncode == 0:
            return done.stdout
        said = (done.stderr or "").strip().splitlines()[-1:] or [f"exit {done.returncode}"]
    except (OSError, subprocess.SubprocessError) as exc:
        said = [f"{type(exc).__name__}: {exc}"]
    raise ValueError(f"gh {' '.join(words[:3])}: {said[0]}"[:300])


def checks(address: str, gh=_gh):
    """(a look at the checks of a pull request or a run, which says how they ended and nothing while they go on; the list
    it adds each failed one to). A job that GitHub had no machine for ran nothing and says nothing against the code: when
    nothing else failed, that look starts it again. It is the answer every principal gives (2026-12-26: his chats had
    asked him several times a day). A job a person or a newer push canceled stays so."""
    found = CHECKED.match(address)
    if not found:
        raise ValueError("give the address of a pull request or of a run: https://github.com/<owner>/<repository>/pull/<number>, or "
                         ".../actions/runs/<number>")
    repo, pull, number = found.groups()
    failed, again = [], []

    def read(*words: str):
        return json.loads(gh(*words) or "null") or {}

    def look() -> str:
        runs, others = [number], []
        if pull:
            view = read("pr", "view", number, "-R", repo, "--json", "state,statusCheckRollup")
            rows = view.get("statusCheckRollup") or []
            runs = sorted({key[1] for row in rows for key in [re.search(r"/actions/runs/(\d+)", str(row.get("detailsUrl") or ""))] if key})
            others = [(str(row.get("context") or row.get("name")), str(row.get("state") or row.get("conclusion") or "").upper())
                      for row in rows if "/actions/runs/" not in str(row.get("detailsUrl") or "")]
            if not rows or any(state in ("", "PENDING", "EXPECTED") for _, state in others):
                return ""
        views = {run: read("run", "view", run, "-R", repo, "--json", "status,jobs") for run in runs}
        if any(view.get("status") != "completed" for view in views.values()):
            return ""
        bad = [name for name, state in others if state not in ("SUCCESS", "NEUTRAL", "SKIPPED")]
        waits = {}
        for run, view in views.items():
            missed = [job for job in view.get("jobs") or [] if job.get("conclusion") not in ("success", "skipped", "neutral")]
            idle = [job for job in missed if job.get("conclusion") == "cancelled" and not job.get("steps") and any(
                UNSERVED in str(note.get("message")) for note in read("api", f"repos/{repo}/check-runs/{job['databaseId']}/annotations"))]
            rest = [job for job in missed if job not in idle and not (idle and job.get("name") == "ci")]  # `ci` only says what the others did
            bad += [str(job.get("name")) for job in rest]
            waits.update({run: idle} if idle else {})
        if bad or not waits:
            failed.extend(bad)
            return (f"{len(bad)} check(s) failed: " + ", ".join(bad[:8]) if bad else "every check passed") + (
                f" ({len(again)} job(s) GitHub had no machine for were started again)" if again else "")
        for run, idle in waits.items():
            gh("run", "rerun", run, "-R", repo, "--failed")
            again.extend(idle)
            print(f"{time.strftime('%H:%M')} GitHub had no machine for {', '.join(str(job.get('name')) for job in idle)}: started again", flush=True)
        return ""
    return look, failed


def main(argv: list[str], session_id: str) -> int:
    command = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser(prog="synthesis wait", description=__doc__.split("\n\n")[0])
    p.add_argument("kind", choices=["message", "file", "run", "checks", "note", "clear", "list", "none"])
    p.add_argument("target", nargs="?", default="")
    p.add_argument("--from", dest="sender", default="")
    p.add_argument("--for", dest="bound", default="")
    p.add_argument("--every", default="")
    p.add_argument("--by", default="")
    args = p.parse_args(argv[:argv.index("--")] if "--" in argv else argv)
    if args.kind == "list":
        for w in live():
            print(f"{board.short_name(w['session'])}  {w['what']}  since {time.strftime('%H:%M', time.localtime(w['since']))} "
                  f"until {time.strftime('%H:%M', time.localtime(w['until']))}  ({'woken by ' + w['by'] if w.get('by') else 'a watcher is running'})")
        return 0
    if args.kind == "none":  # the seat's own statement, which the turn-end check reads after a message to a person
        why = "".join(ch if ch.isprintable() else "?" for ch in " ".join(args.target.split()))  # nothing a terminal would obey
        if not why or len(why) > 300:
            print('say why no answer is awaited, in a sentence of 300 characters at most: synthesis wait none "<why>"', file=sys.stderr)
            return 2
        try:
            listed = paths.board() / "waits" / "none.jsonl"
            if listed.is_file() and listed.stat().st_size > 1 << 20:  # the check reads the last 64 KB: older statements are not kept
                kept = listed.read_bytes()[-65000:]
                paths.write_bytes(listed, kept[kept.find(b"\n") + 1:])
            with paths.append(listed) as log:
                log.write(json.dumps({"session": session_id, "at": time.time(), "why": why}) + "\n")
        except OSError as exc:
            print(f"{paths.board() / 'waits' / 'none.jsonl'} cannot be written ({exc.strerror or exc}), so nothing is stated", file=sys.stderr)
            return 1
        print(f"noted: no answer is awaited ({why})")
        return 0
    if args.kind == "clear":  # a note has no process whose end takes it down: its own seat does, and a watcher's record is not a note
        gone = [w for w in live(session_id) if w["session"] == session_id and not w.get("pid") and args.target in ("", w["what"])]
        for w in gone:
            paths.remove(w["record"])
        print("\n".join(f"cleared: {w['what']}" for w in gone) or "this session holds no note" + f" {args.target!r}" * bool(args.target))
        return 0
    try:  # `span` refuses a bound it cannot keep and `attempt` a command it cannot start: each says why, and the wait exits 2
        seconds = span(args.bound or ("3h" if args.kind == "checks" else "30m"))
        every = span(args.every or ("30s" if args.kind in ("run", "checks") else "2s"))
        until = time.time() + seconds
        if args.kind == "run" and command:
            tries, shown = [], f"`{' '.join(command)}`"

            def ready():  # a try has only the time left: none starts when none is left, and none counts after the bound
                tries.append(until > time.time() and attempt(command, until))
                return f"{shown} exited 0 after {len(tries)} tr{'y' if len(tries) == 1 else 'ies'}" if tries[-1] else ""
            return _watch(session_id, f"{shown} to succeed", until, seconds, every, ready, edge=0)  # a try takes time: none starts on the bound's edge
        if args.kind == "checks":
            look, failed = checks(args.target)
            missed = []

            def ready():  # GitHub, or the way to it, may be out for a while: only a fourth look in a row that cannot be read ends the wait
                try:
                    line = look()
                except ValueError as exc:
                    missed.append(exc)
                    if len(missed) < 4:
                        return ""
                    raise
                missed.clear()
                return line
            return _watch(session_id, f"the checks of {args.target}", until, seconds, every, ready, edge=0) or int(bool(failed))
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.kind == "note":
        if not args.target or not args.by:
            print("a note says what is awaited and, with --by, what will wake this seat", file=sys.stderr)
            return 2
        record(session_id, args.target, until, by=args.by)
        print(f"noted: {args.target}, for {said(seconds)}, woken by {args.by}")
        return 0
    if args.kind == "message":
        if "@" in args.sender:  # this Mac's own name is no part of a sender here
            from synthesis import macs
            args.sender = macs.here(args.sender)
        me = board.load(session_id)
        if not (me and me.project):
            print("this session is bound to no project: only mail addressed to its id or short name reaches it "
                  "(`synthesis resume <project>` binds it)", file=sys.stderr)

        def ready():
            found = unread(session_id, args.sender)
            names = ", ".join(dict.fromkeys(board.author(m["from"]) for m in found))
            return f"message from {names} ({len(found)} unread): run `synthesis inbox` to read" if found else ""
        return _watch(session_id, "a message" + (f" from {args.sender}" if args.sender else ""), until, seconds, every, ready, args.sender)
    if args.kind == "file" and args.target:
        path = Path(args.target).expanduser()
        before = path.stat().st_mtime_ns if path.exists() else None
        return _watch(session_id, f"the file {path}", until, seconds, every,
                      lambda: f"{path} {'appeared' if before is None else 'changed'}" if path.exists() and path.stat().st_mtime_ns != before else "")
    print("give the file to wait for, or the command after `--`", file=sys.stderr)
    return 2
