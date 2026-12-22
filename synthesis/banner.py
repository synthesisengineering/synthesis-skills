"""One macOS banner that counts the approval asks waiting for the principal, and says nothing else (his ruling of
2026-12-22: about one ask in five ran out of time while he worked in another chat), and when a chat is told of them (`news`).

A banner can be screen-shared, so it names no project, person, repository or chat, and holds no code. It is posted from a
hook event once an ask has been told and unanswered for two minutes, once for each change in the set of asks that have
waited so, and never for an empty set. It makes no sound, so the mute flag has nothing of it to silence, as with the
autopilot's alert, whose banner always posts and whose sound the flag stops.
"""

from __future__ import annotations

import json
import sys
import time

from synthesis import approvals, paths

WAITED = 120  # seconds an ask stands told and unanswered before it is counted
EVERY = 20  # seconds between two looks at the chats' records, which each look reads for the telling
LAST = 3600  # seconds left when a chat is told once more of an ask that still waits
SECONDS = 0.5  # the most a look may take of a hook, and it starts none in a hook that has already run a second


class _Over(BaseException):  # past every `except Exception` in what a look reads
    pass


def _over(signum, frame):
    raise _Over()


def _kept(name: str, judge, busy):
    """What `judge` says of the memory kept under this name, once what it hands back is written in its place (None leaves
    it); `busy` where another hook holds it, since no hook waits for the lock. Memory of no known shape is read as empty."""
    import fcntl
    with open(paths.approvals() / name, "a+", encoding="utf-8") as kept:
        try:
            fcntl.flock(kept, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return busy
        kept.seek(0)
        try:
            seen = json.loads(kept.read() or "{}")
        except ValueError:
            seen = {}
        after, said = judge(seen if isinstance(seen, dict) else {})
        if after is not None:
            kept.seek(0)
            kept.truncate()
            kept.write(json.dumps(after))
            kept.flush()
        return said


def _changed(codes: list) -> int:
    """How many asks have waited, when they are not the ones the last look found; else 0. The asks counted are written down
    before anything is posted, so two hooks at once never post the same banner twice."""
    def judge(seen):
        now, looked = time.time(), seen.get("looked")
        if type(looked) in (float, int) and 0 <= now - looked < EVERY:
            return None, 0
        asked = sorted(row[2] for row in approvals.waiting("", codes) if now - row[3] >= WAITED)
        return {"looked": now, "asked": asked}, len(asked) if asked != seen.get("asked", []) else 0
    return _kept("banner.json", judge, 0)


def news(chat: str, ends: list) -> bool:
    """Whether a chat is to be told of the asks waiting in others, known here by when each ends: they are not the ones it
    was last told of, or one of them has come under its last hour since. Where the memory cannot be read or kept, it is told."""
    def judge(seen):
        now = time.time()
        told = [sorted(ends), sorted(end for end in ends if end - now < LAST)]
        others = {who: was for who, was in seen.items() if type(was) is list and was[:1] and was[0] and max(was[0]) > now}
        return {**others, chat: told}, seen.get(chat) != told
    try:
        return _kept("elsewhere.json", judge, True)
    except (OSError, TypeError, ValueError):
        return True


def look(began: float) -> None:
    """At the end of a hook event that began at `began` (time.monotonic): post the banner where one is due, waiting for
    nothing. With no ask pending this lists two folders and is done. It never costs a hook its answer: it keeps a deadline
    of its own, since a harness may let a call through when its hook runs late."""
    if sys.platform != "darwin" or time.monotonic() - began > 1:
        return
    codes = approvals.pending()
    if not codes:
        return
    import signal
    sys.stdout.flush()  # the event's own answer goes out first
    before = signal.signal(signal.SIGALRM, _over)
    try:
        signal.setitimer(signal.ITIMER_REAL, SECONDS)
        count = _changed(codes)
        if count:
            import subprocess
            said = f"{count} approval ask{'' if count == 1 else 's'} waiting"
            subprocess.Popen(["/usr/bin/osascript", "-e", f'display notification "{said}" with title "Synthesis"'], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except (Exception, _Over):
        pass  # a banner never costs a hook its answer
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
