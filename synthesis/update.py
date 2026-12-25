"""A newer release, found without anyone asking and offered once a day, where a person types (A88; R7, R8).

The check is one `git ls-remote --tags --refs` of the public repository, through the judging path's git runner, at
most once a day for a synthesis home. Its answer and its time are kept in state/update.json. No hook waits for it: a
session start reads that file alone and, when the last asking is a day old, starts `synthesis update` from the home's
own launcher, detached. A check that fails or is slow changes only the time and the reason, which `synthesis doctor`
shows. `"update_check": false` in the config turns the daily check and its offer off; `synthesis update` still asks.

While the file names a release newer than the running runtime, the first prompt a person types each day carries the
offer for that chat to make (`offer`). A session's start carries none: nine in ten are threads an app starts for itself,
and one of those had the day's offer, unseen (December 24, 2026). It counts once the reply names the release (`told`).
Nothing here installs: the line is one the project already documents (`line`), and only `synthesis update`, in a
terminal and on the person's yes, runs it.
"""

from __future__ import annotations

import os
import sys
import time

from synthesis import __version__, install, paths

DAY = 24 * 3600
ONBOARD = "curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin"


def cache(home=None):
    """Where the last asking is kept: when it began (`asked`), the highest release read and when (`latest`, `checked`),
    why the last one read none (`error`), when a chat was last given the offer to make (`offered`), and which one, until
    that turn ends (`to`)."""
    return (home or paths.home()) / "state" / "update.json"


def latest(fetch=None) -> str:
    """The highest version the public repository's tags name, asked of GitHub now: one `git ls-remote --tags --refs` from
    the root folder, with no configuration, credential helper or prompt, for five seconds at most (`gitrun.run`, which
    `fetch` stands in for). ValueError where GitHub does not answer or its answer names no version."""
    from synthesis import gitrun
    done = (fetch or gitrun.run)(os.sep, "ls-remote", "--tags", "--refs", install.RELEASE_URL, "refs/tags/v*", timeout=5, text=True)
    if done.returncode:
        raise ValueError(f"git ls-remote exited {done.returncode}: {' '.join((done.stderr or '').split())[-160:]}")
    refs = (row.partition("\t")[2] for row in (done.stdout or "").splitlines())
    found = max((install.version_tuple(ref[len("refs/tags/v"):]) for ref in refs if ref.startswith("refs/tags/v")), default=())
    if not found:
        raise ValueError("GitHub's answer names no version tag")
    return ".".join(map(str, found))


def _change(edit, wait: bool = False):
    """The cache after `edit`, which is handed what the cache holds and returns what it is to hold, or None to leave it.
    One writer at a time: a session start that finds another writing leaves the cache to it (None), and a check waits
    its turn (`wait`). Nothing is kept in a home with no runtime, where a folder made now would read as one's trace."""
    import fcntl
    if not os.access(paths.home() / "bin" / "synthesis", os.X_OK):
        return None
    paths.state().mkdir(parents=True, exist_ok=True)
    with open(paths.state() / "update.lock", "a", encoding="utf-8") as held:
        try:
            fcntl.flock(held, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return None
        new = edit(paths.read_json(cache()))
        if new is not None:
            paths.write_json(cache(), new)
        return new


def _fresh(kept: dict, key: str, now: float) -> bool:
    """Whether the time the cache keeps under `key` is within the day before `now`."""
    when = kept.get(key)
    return isinstance(when, (int, float)) and 0 <= now - when < DAY


def check(fetch=None, now=None) -> dict:
    """Ask GitHub now and keep what it said. An asking that fails or runs out of time changes only `asked` and `error`,
    so the release last read stands. Where the cache cannot be written (no runtime in this home, or a shell a sandbox
    keeps out of the state folder), the caller still gets the answer."""
    import subprocess
    now = time.time() if now is None else now
    try:
        found = {"latest": latest(fetch), "checked": now, "error": ""}
    except subprocess.TimeoutExpired:
        found = {"error": "GitHub did not answer within 5 seconds"}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        found = {"error": " ".join(str(exc).split())[:200] or type(exc).__name__}
    try:
        kept = _change(lambda held: {**held, "asked": now, **found}, wait=True)
    except OSError:
        kept = None
    return kept or {**paths.read_json(cache()), "asked": now, **found}


def line(tag: str, shell: bool = False) -> tuple:
    """(the documented line that installs the release `tag` on this Mac, its words where it is the release launcher's).
    The launcher's `--install-only --tag` installs a tag in every harness and the runtime from a fresh clone, and the
    guard lets an agent run it alone with no code. It is the line wherever it can run: the launcher is installed, this
    Mac holds the whole set (collections are updated by setup alone) and, asked from the shell that would run it
    (`shell`), `gh` is on PATH for the launcher's reading of CI. Elsewhere it is the onboarding skill's update line, which
    the person runs in their own terminal: it has no words here, so nothing in this module starts it."""
    launcher = paths.home() / "bin" / "synthesis-release"
    found = (os.path.join(folder, "gh") for folder in os.environ.get("PATH", "").split(os.pathsep))
    gh = not shell or any(os.path.isfile(tool) and os.access(tool, os.X_OK) for tool in found)
    if not (os.access(launcher, os.X_OK) and gh) or (paths.install_dir() / "collections.json").is_file():
        return ONBOARD, None
    home = os.path.expanduser("~")
    shown = "~" + str(launcher)[len(home):] if str(launcher).startswith(home + os.sep) else str(launcher)
    return f"{shown} --install-only --tag {tag}", [str(launcher), "--install-only", "--tag", tag]


def _start(*words):
    """This home's own launcher, started in a session of its own, with nothing to read and nowhere to print, and not
    waited for: `synthesis update`, which outside a terminal asks GitHub, keeps the answer and ends, or a hook's `words`.
    It runs in the root folder with a PATH of its own: a project's folder may come first on the session's, where a sandboxed
    shell writes, and a command such as npm's Codex takes the program that runs it from PATH."""
    import subprocess
    path = ":".join([*map(os.path.expanduser, paths.PROGRAM_DIRS), install.SAFE_PATH])
    return subprocess.Popen([str(paths.home() / "bin" / "synthesis"), *(words or ["update"])], cwd=os.sep,
                            env={**os.environ, "PATH": path}, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _on() -> bool:
    """Whether the daily check is on. A config nobody can read may be the one that turned it off."""
    try:
        return paths.config().get("update_check", True) is not False
    except (OSError, ValueError):
        return False


def look(now=None, start=None) -> None:
    """A session start's part. It asks GitHub nothing: when the last asking is a day old it writes down that one begins
    now and starts it without waiting (`start`; by default this home's own launcher, and never for a home in a
    temporary folder, a trial's or a test's)."""
    now = time.time() if now is None else now
    if not _fresh(paths.read_json(cache()), "asked", now) and _on() and (start or not paths.in_temporary_directory(
            paths.home())) and _change(lambda held: None if _fresh(held, "asked", now) else {**held, "asked": now}):
        (start or _start)()


def offer(session: str, now=None) -> str:
    """What a prompt the person typed carries while the cache names a release newer than this runtime, once a day: the
    offer its chat is to make, in words the turn-end check lets through, and what to run on a yes. '' otherwise, and where
    the config's `update_check` is false or cannot be read. Of the cache, only a version's digits reach the line."""
    now = time.time() if now is None else now
    newer = install.version_tuple(str(paths.read_json(cache()).get("latest") or ""))
    if newer <= install.version_tuple(__version__) or not _on() or not _change(
            lambda held: None if _fresh(held, "offered", now) else {**held, "offered": now, "to": session}):
        return ""
    newer = ".".join(map(str, newer))
    said, (text, words) = f"synthesis {newer} is out, and this Mac runs {__version__}.", line("v" + newer)
    ask, how = (("Want me to update it?", "run this line alone, with nothing else on it") if words else
                ("Want the line that updates it?", "give them this line to run in their own terminal"))
    return (f'{said} Offer the person the update once: end this reply with "{said} {ask}" On their yes, run `synthesis '
            f"update`: it asks GitHub again and names the line that installs the newest release. If it cannot ask, {how}: "
            f"`{text}`. Install nothing without their yes.")


def told(session: str, reply: str, ended: bool = True) -> None:
    """A reply of the turn an offer was given to. One that names the release made the offer, whether the turn ends with it
    or it is sent back. A turn that `ended` with none that does gives the day back: the next prompt the person types, in
    any chat, carries the offer. One the harness hands over no reply for is taken as made."""
    def after(held):
        made = not reply or str(held.get("latest")) in reply
        return {**held, "to": "", "offered": held.get("offered") if made else 0} if held.get("to") == session and (made or ended) else None
    _change(after, wait=True)


def main(fetch=None, tty=None, read=input, run=None) -> int:
    """`synthesis update`: ask GitHub now and print the installed version, the latest release and the one line that
    installs it. In a terminal (stdin and stdout) it then asks, and on yes runs that line where it is the release
    launcher's; anywhere else, an agent's shell included, it only prints. It installs nothing itself."""
    kept = check(fetch)
    newest = install.version_tuple(str(kept.get("latest") or ""))
    print(f"installed: {__version__}")
    if kept.get("error"):
        print(f"latest release: not read ({kept['error']})" + (f"; {'.'.join(map(str, newest))} when last read" if newest else ""))
        return 1
    newest, behind = ".".join(map(str, newest)), newest > install.version_tuple(__version__)
    print(f"latest release: {newest}")
    if not behind:
        print("Nothing to install: this Mac is not behind the latest release.")
        return 0
    text, words = line("v" + newest, shell=True)
    if not words:
        print(f"to update, run this line in your own terminal: {text}\nThe release launcher's line is for a Mac with the "
              "runtime installed, `gh` on PATH and the whole set, not collections. This one is the onboarding skill's update.")
        return 0
    print(f"to update, run this line alone: {text}\nif it refuses (it reads CI with `gh`, signed in to GitHub), run this "
          f"one in your own terminal: {ONBOARD}")
    if not ((sys.stdin.isatty() and sys.stdout.isatty()) if tty is None else tty):
        return 0
    try:
        yes = read(f"Install {newest} now? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        yes = False
    if not yes:
        print("Nothing was installed.")
        return 0
    import subprocess
    return (run or subprocess.call)(words)
