"""One macOS banner that counts the approval asks waiting for the principal, and says nothing else (his ruling of
2026-12-22: about one ask in five ran out of time while he worked in another chat).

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
SECONDS = 0.5  # the most a look may take of a hook, and it starts none in a hook that has already run a second


class _Over(BaseException):  # past every `except Exception` in what a look reads
    pass


def _over(signum, frame):
    raise _Over()


def _changed(codes: list) -> int:
    """How many asks have waited, when they are not the ones the last look found; else 0. The asks counted are written down
    before anything is posted, under a lock no hook waits for, so two hooks at once never post the same banner twice."""
    import fcntl
    with open(paths.approvals() / "banner.json", "a+", encoding="utf-8") as kept:
        try:
            fcntl.flock(kept, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0
        kept.seek(0)
        try:
            seen = json.loads(kept.read() or "{}")
            looked, before = float(seen.get("looked", 0)), set(seen.get("asked", []))
        except (AttributeError, TypeError, ValueError):
            looked, before = 0.0, set()
        now = time.time()
        if 0 <= now - looked < EVERY:
            return 0
        asked = [row[2] for row in approvals.waiting("", codes) if now - row[3] >= WAITED]
        kept.seek(0)
        kept.truncate()
        kept.write(json.dumps({"looked": now, "asked": asked}))
        kept.flush()
        return len(asked) if set(asked) != before else 0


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
