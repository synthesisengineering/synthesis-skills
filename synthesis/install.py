"""Install the v5 runtime at one stable path, and keep it current (R7.1, R7.5).

Hooks call ~/.synthesis/v5/bin/synthesis-hook, whose command text never
changes between releases, so a harness deleting an old plugin folder never
breaks a running task (Codex still asks for its hook approval again after each
release: it ties the approval to the installed plugin's contents). At each
session start the hook passes the plugin folder the harness loaded, the harness's
own plugin cache, which the guard does not protect: a session start installs from
it only into a home no runtime has been in (the first install), and never replaces
or reinstalls one (the principal's sandbox rulings of 2026-11-15). An explicit
install (setup, release, `synthesis install`, which waits for the principal's
code) installs whatever it is given, beside the old one, and `current` switches
atomically; one that would change nothing, `current` already that release to the
byte with everything install writes beside it, says so and asks for no code (A48).

Run: python3 -S <plugin>/synthesis/install.py [plugin root] [--git-hooks]   (the bootstrap: a first install only)
     python3 -S <plugin>/synthesis/install.py uninstall [--dry-run]

`--git-hooks` points the global core.hooksPath at the v5 commit check after
recording the value it replaces; uninstall restores that value unless the user
changed it since, and removes only files install wrote that are still unedited.
"""

from __future__ import annotations

import ast
import contextlib
import fcntl
import glob
import hashlib
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from synthesis import paths  # noqa: E402

GIT_HOOKS = ("pre-commit", "pre-merge-commit", "commit-msg")
DAY_END = ("day-end", "day-end-nudge.sh")  # the rituals' launcher and nudge ride every release into bin/
# Scripts run outside a session (scheduled sweeps, autopilot wakes and backstops) need a stable path too.
STABLE_SKILL_SCRIPTS = ("synthesis-inbox-cleanup", "synthesis-autopilot", "synthesis-promotion-gate", "synthesis-daily-rituals",
                        "synthesis-chief-of-staff",  # the holds ledger's reader, which the same-day guard asks
                        "synthesis-kb-edit",  # the phrase scan a knowledge base's own git hooks run (sharing-standard.md)
                        "synthesis-meeting-transcripts",  # the fetcher a day-end runs from a plugin copy (2026-11-15)
                        "synthesis-message-exports",  # the importer and the one-chat page reader, run the same way
                        "synthesis-local-messaging",  # the day-end's messages read, which moves its watermark
                        "synthesis-context-lifecycle",  # the day-end's records gate (context_doctor.py)
                        "synthesis-slack-sync",  # the rituals' Slack step: its workspace map, preflight and thread checker
                        "synthesis-bitbucket",  # pr_queue.py, which the rituals' pr_queue_scan.py loads from beside its skill
                        "synthesis-meeting-prep",  # readiness.py, whose records every ritual keeps beside the inventory
                        "synthesis-voice-learning",  # the harvester, which reads the sealed send records (voice_harvest.py)
                        "synthesis-skills-manager", "synthesis-onboarding")  # the release tool and its imports, run from here
# Every skill runs the runtime's copy, the only one the guard trusts (guards._shipped). The release tool and what it
# imports ride along for the release launcher and are never the plugin's own: release.py, setup.py and workspace.py
# write the trust base itself, so they wait for the code.
# Every entry point runs one interpreter, pinned at install (review round 1 of 5.23.1, P1, P3 and A4). `python3` from
# PATH let one file named python3 in a folder this user writes, earlier on PATH, replace the guard, and the interpreter's
# own start-up (a .pth file, usercustomize, PYTHONPATH, Apple's compiled-code folder, DEVELOPER_DIR, DYLD_*) ran code
# placed outside the runtime first. So the launchers in the protected bin/ and git-hooks/ run the interpreter named by
# its real path, accepted only when it and every folder above it are owned by root and writable by neither this user
# nor its groups, with -I -S, through `env -i` and only the variables named here: those the runtime was measured to
# read (every entry point run once), the harnesses' own and git's for the commit check. PATH starts with the system's
# folders, so no tool the runtime starts (git, ps, ioreg) is one placed earlier on it.
PYTHONS = ("/Library/Frameworks/Python.framework/Versions/Current/bin/python3",  # python.org's
           "/Library/Developer/CommandLineTools/usr/bin/python3", "/Applications/Xcode.app/Contents/Developer/usr/bin/python3",
           "/usr/bin/python3", "/usr/local/bin/python3")  # the real file behind each; Apple's /usr/bin shim runs xcrun
FRAMEWORKS = "/Library/Frameworks/Python.framework/Versions/*/bin/python3"  # python.org's, each version in its own folder
TESTED = (3, 15)  # the newest Python the checks test (ci.yml's matrix, which a test reads): a newer one is never pinned
KEPT = ("HOME", "USER", "LOGNAME", "TMPDIR", "TMP", "TEMP", "LANG", "LANGUAGE", "LC_ALL", "LC_CTYPE", "LC_MESSAGES", "COLUMNS",
        "LINES", "TERM", "TZ", "SSH_AUTH_SOCK", "GH_TOKEN", "GITHUB_TOKEN", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY",
        "https_proxy", "http_proxy", "no_proxy", "SYNTHESIS_HOME", "SYNTHESIS_SESSION", "SYNTHESIS_HOST", "SYNTHESIS_CLAUDE_BIN",
        "SYNTHESIS_CODEX_BIN", "SYNTHESIS_MUSE_BIN", "SYNTHESIS_CLAUDE_DESKTOP_DIR", "RITUAL_STATE_DIR", "CLAUDECODE",
        "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CONFIG_DIR", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR", "CODEX_HOME",
        "CODEX_THREAD_ID", "MUSE_SESSION_ID", "MUSE_PLUGIN_ROOT", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME",
        "XDG_CACHE_HOME", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "CDPATH", "OLDPWD",  # the last two: where a cd may land
        "SYNTHESIS_JUDGE_RUN",  # the judge's marker (judge.MARKER): a turn hook inside the judge's own run judges nothing
        "SYNTHESIS_WORKSPACES", "WORKSPACE_MCP_PORT",  # the send routes' workspaces root and the local MCP server's port
        "DSH_HOME", "DSH_SESSION_ID", "DSH_SHELL", "DSH_PROFILE", "SYNTHESIS_DSH_BIN",  # DeepSeek Harness's, its adapter sets (C9)
        "OPENCODE_SESSION_ID", "OPENCODE_CONFIG_DIR", "SYNTHESIS_OPENCODE_BIN", "ANTIGRAVITY_ROOT_CONVERSATION_ID",
        "ANTIGRAVITY_CONVERSATION_ID", "SYNTHESIS_AGY_BIN",
        "HOMEBREW_PREFIX", "HOMEBREW_CELLAR", "PYENV_ROOT", "RBENV_ROOT", "NODENV_ROOT", "ASDF_DATA_DIR", "JENV_ROOT", "PLENV_ROOT",
        "GOENV_ROOT")  # where the guard finds a command its installer keeps as a script (22.32: guards.BREWS and SHIM_ROOTS)
GIT_KEPT = ("SYNTHESIS_GIT_HOOK", "GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH", "GIT_PREFIX", "GIT_REFLOG_ACTION", "GIT_AUTHOR_NAME",
            "GIT_AUTHOR_EMAIL", "GIT_AUTHOR_DATE", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_COMMITTER_DATE",
            "GIT_NO_REPLACE_OBJECTS")  # what git hands the commit check about the commit it makes
SAFE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
# Apple's /usr/bin/git is a shim that runs the git it finds through `xcrun_db`, a file in this user's own temporary
# folder that holds each tool's path (review round 2), so the launchers put the real git's folder first on PATH,
# chosen and checked as the interpreter is. On Linux /usr/bin/git is git itself.
GITS = ("/Library/Developer/CommandLineTools/usr/bin/git", "/Applications/Xcode.app/Contents/Developer/usr/bin/git",
        "/usr/bin/git", "/usr/local/bin/git")
NO_PYTHON = (f"synthesis: no final release of Python 3.9 to {TESTED[0]}.{TESTED[1]} owned by root, with every folder above it, and "
             "writable by neither this user nor its groups was found, so nothing runs; install python.org's Python or Apple's "
             "Command Line Tools, then run the plugin's install again")
ENTRY_POINTS = ("synthesis-hook", "synthesis", "synthesis-release")  # in bin/; the git hooks' are in git-hooks/
# Import the hook so the interpreter uses the installer's checked bytecode on every event.
ENTRY = {"synthesis-hook": "-c 'import sys; sys.path.insert(0, sys.argv.pop(1)); "
                           "from synthesis.hook import main; sys.exit(main(sys.argv))' {runtime}",
         "synthesis-release": "{runtime}/skills/synthesis-skills-manager/scripts/release.py",
         "synthesis": "-c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from synthesis.cli import main; sys.exit(main())' "
                      "{runtime}", "git-hook": "{runtime}/synthesis/commit_check.py"}


def interpreter_problems(path: str) -> list:
    """Why `path` may not be the pinned interpreter: [] when it is its own real path, an executable regular file, and it
    and every folder above it are owned by root and writable by neither this user nor any of its groups."""
    if not os.path.isabs(path) or os.path.realpath(path) != path:
        return [f"{path} is not an absolute real path"]
    problems, spot = [], path
    while True:
        try:
            owner = os.lstat(spot).st_uid
        except OSError as exc:
            return [f"{spot}: {exc.strerror}"]
        problems += [f"{spot} is not owned by root"] if owner else [f"{spot} is writable by this user or its groups"] * os.access(spot, os.W_OK)
        if spot == os.path.dirname(spot):
            break
        spot = os.path.dirname(spot)
    return problems or ([] if os.path.isfile(path) and os.access(path, os.X_OK) else [f"{path} is not an executable file"])


def pinned_python(candidates=None) -> str:
    """The interpreter to pin: of this one, the system's own (`PYTHONS`) and each of python.org's versions, each by its
    real path, those `interpreter_problems` accepts that are not Apple's /usr/bin shim (it finds the interpreter it runs
    through the xcrun cache, a file this user writes: review round 3, M3; the real interpreter behind it is a candidate of
    its own), the newest final release from 3.9 to `TESTED`, as each says run isolated with no environment, the first of
    two the same (A5: the hooks follow the Mac's newest Python); '' for none."""
    found = []
    for candidate in ([sys.executable, *PYTHONS, *sorted(glob.glob(FRAMEWORKS))] if candidates is None else candidates):
        real = os.path.realpath(candidate) if candidate else ""
        if real and not interpreter_problems(real) and not (sys.platform == "darwin" and real.startswith("/usr/bin/")):
            found += [(said, real) for said in [final_version(real)] if said and (3, 9) <= said <= TESTED]
    return max(found, key=lambda f: f[0])[1] if found else ""


def final_version(real: str):
    """(major, minor) the interpreter at `real` says it is, run isolated with no environment, when it is a final release;
    None for a pre-release or one that does not answer."""
    try:
        said = subprocess.run([real, "-I", "-S", "-c", "import sys; v = sys.version_info; print(v[0], v[1], v[3])"],
                              env={}, capture_output=True, text=True, timeout=30).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return None
    return (int(said[0]), int(said[1])) if len(said) == 3 and said[0].isdigit() and said[1].isdigit() and said[2] == "final" else None


def pinned_git() -> str:
    """The git the launchers put first on PATH: the first of `GITS` that is its own real path, owned by root with every
    folder above it and writable by neither this user nor its groups, and is not Apple's /usr/bin shim; '' for none."""
    for candidate in GITS:
        real = os.path.realpath(candidate)
        if not interpreter_problems(real) and not (sys.platform == "darwin" and real.startswith("/usr/bin/")):
            return real
    return ""


def _launcher_path() -> str:
    git = pinned_git()
    return (os.path.dirname(git) + ":" if git else "") + SAFE_PATH


def launcher_text(python: str, target: str, git_hook: bool = False, home: Path = None) -> str:
    """A launcher that runs `target` (shell words) with the pinned `python`, isolated, with only the named variables
    that are set (one left unset stays unset), its own synthesis home whatever the caller exports (review round 2,
    N2), and the real git first on PATH; with no interpreter, one that refuses."""
    if not python:
        return f"#!/bin/sh\necho {shlex.quote(NO_PYTHON)} >&2\nexit 2\n"
    kept = " ".join(f'${{{name}+"{name}=${name}"}}' for name in KEPT + (GIT_KEPT if git_hook else ()))
    hook = ' SYNTHESIS_GIT_HOOK="$(basename "$0")"' if git_hook else ""
    own = f" SYNTHESIS_HOME={shlex.quote(str(home))}" if home else ""
    path = _launcher_path()
    return (f"#!/bin/sh\n# A synthesis entry point: the interpreter pinned at install, isolated, with a fixed environment.\n"
            f"exec /usr/bin/env -i {kept}{hook}{own} PATH=\"{path}${{PATH:+:$PATH}}\" {shlex.quote(python)} -I -S {target} \"$@\"\n")


def launcher(home: Path, python: str, name: str) -> str:
    """The text install writes for the entry point `name` (bin/<name>, or a git hook) of the synthesis home `home`."""
    entry = ENTRY["git-hook" if name in GIT_HOOKS else name]
    return launcher_text(python, entry.format(runtime=shlex.quote(str(Path(home) / "current"))), name in GIT_HOOKS, home)


def refresh_launchers(home: Path) -> list:
    """Every launcher rewritten that differs from what this runtime writes, for the interpreter it pins (re-pinned when
    that one may no longer run the guard): a Mac moved to a release by an older release's session start kept the older
    launchers (review round 2, N4). Returns the names it rewrote. The release before calls it too, from its installer,
    once `current` leads here: its `REFRESH`, in a process of its own, under that installer's install lock (so this never
    takes the lock), with -I -S and no environment, as `refresh_launchers(Path(home))` (A55). Its name and its one
    argument are a contract with that installer, held by a frozen copy of the call (tests/test_installed_runtime_finishes.py)."""
    python = pinned(home)
    python = python if python and not interpreter_problems(python) else pinned_python()
    stale = []
    for name in (*ENTRY_POINTS, *GIT_HOOKS):
        path = Path(home) / ("git-hooks" if name in GIT_HOOKS else "bin") / name
        text = launcher(home, python, name)
        if not _written(path, text):  # its text, and a regular file of its own that runs (review round 1 of A48, finding 3)
            _write_exec(path, text)
            stale.append(name)
    if stale:
        _compile(Path(home) / "current" / "synthesis")
    return stale


def pinned(home: Path) -> str:
    """The interpreter the installed hook launcher runs, '' when it names none."""
    try:
        line = (Path(home) / "bin" / "synthesis-hook").read_text(encoding="utf-8").splitlines()[-1]
        words = shlex.split(line)
    except (OSError, ValueError, IndexError):
        return ""
    return words[words.index("-I") - 1] if words[:1] == ["exec"] and "-I" in words else ""


def _project_alias(name: str, pin: str) -> tuple:
    """Read the project's choice, before the system folders the launcher added. Never run the alias."""
    if os.path.basename(name) not in ("python", "python3", f"python3.{sys.version_info.minor}"):
        raise ValueError("name a Python alias matching the installed interpreter")
    search = os.environ.get("PATH", "")
    prefix = _launcher_path() + ":"
    if "/" not in name and not search.startswith(prefix):
        raise ValueError("cannot verify the project's original search path")
    for folder in ([""] if "/" in name else search[len(prefix):].split(os.pathsep)):
        path = Path.cwd() / folder / name
        try:
            entry = path.lstat()
        except FileNotFoundError:
            continue
        if ".." in path.parts or os.path.realpath(path) != pin or not os.path.samefile(path, pin):
            raise ValueError("the project alias does not select the pinned Python")
        # Even an alias of the same binary can choose a different environment before any Python code runs.
        if path.parent.parent.name in (".venv", "venv"):
            raise ValueError("cannot use a project virtual environment as a base interpreter")
        for setting in (path.parent / "pyvenv.cfg", path.parent.parent / "pyvenv.cfg", path.parent / "activate",
                        path.with_suffix("._pth"), Path(str(path) + "._pth")):
            try:
                setting.lstat()
            except FileNotFoundError:
                continue
            raise ValueError("the alias has its own startup settings. Use the project's approval path")
        return path, entry.st_dev, entry.st_ino, entry.st_ctime_ns
    raise ValueError("the project's Python was not found")


def _python_program() -> str:
    """Ask the OS which program is running, independently of Python's argv[0]."""
    if sys.platform == "darwin":
        import ctypes
        buf = ctypes.create_string_buffer(4096)
        size = ctypes.c_uint32(len(buf))
        if not ctypes.CDLL(None)._NSGetExecutablePath(buf, ctypes.byref(size)):
            return os.fsdecode(buf.value)
    elif sys.platform.startswith("linux"):
        return "/proc/self/exe"
    raise ValueError("the running program cannot be verified on this host")


def verify_project_python(name: str) -> None:
    """Only run in the already isolated CLI when the project selects this very interpreter and environment."""
    home = paths.home()
    pin = pinned(home)
    if (not pin or interpreter_problems(pin) or sys.executable != pin or not sys.flags.isolated or not sys.flags.no_site
            or not (3, 9) <= sys.version_info[:2] <= TESTED or sys.version_info.releaselevel != "final"
            or (sys.platform == "darwin" and pin.startswith("/usr/bin/"))
            or not _written(home / "bin" / "synthesis", launcher(home, pin, "synthesis"))):
        raise ValueError("the installed Python launcher and its isolation could not be verified")
    chosen = _project_alias(name, pin)
    base = Path(pin).parent.parent
    actual = _python_program()
    program = pin
    if sys.platform == "darwin" and not os.path.samefile(actual, pin):
        program = str(base / "Resources/Python.app/Contents/MacOS/Python")
    if interpreter_problems(program) or not os.path.samefile(actual, program):
        raise ValueError("the running program differs from the installed Python")
    if (not all(os.path.samefile(p, base) for p in (sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix))
            or not sys.path or not os.path.samefile(sys.path[0], home / "current")
            or any(not paths.inside(os.path.realpath(p), str(base)) for p in sys.path[1:])):
        raise ValueError("the running Python environment differs from the project's base interpreter")
    if _project_alias(name, pin) != chosen:
        raise ValueError("the project's Python changed during launch")


def _home() -> Path:
    return paths.home()


def _files(root: Path) -> list:
    """(relative path, file) for every file an install copies, in order: every file in the runtime package and the folders
    in it (compiled code and hidden names left out, a link to a folder not followed), the stable skill scripts and the
    CHANGELOG. Each is hashed and copied (review round 1 of 22.18, H2: a package folder added to `synthesis/` was copied
    and not hashed)."""
    root, found = Path(root), []
    for folder, dirs, names in os.walk(root / "synthesis"):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__" and not d.startswith("."))
        found += [(Path(folder, n).relative_to(root).as_posix(), Path(folder, n)) for n in sorted(names) if not n.startswith(".")]
    return found + list(_stable_skill_files(root)) + [("CHANGELOG.md", root / "CHANGELOG.md")] * (root / "CHANGELOG.md").is_file()


def _read(path: Path) -> bytes:
    """A regular file's bytes, opened without waiting; OSError for anything else, so a FIFO stops no install or guard."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"{path} is not a regular file")
        chunks = [os.read(fd, 1 << 20)]
        while chunks[-1]:
            chunks.append(os.read(fd, 1 << 20))
        return b"".join(chunks)
    finally:
        os.close(fd)


def package_digest(plugin_root: Path) -> str:
    """The sha256 of every file an install copies, each by its relative path and its length: what the principal's code for
    an install binds and, cut to 16 characters, the release's name."""
    digest = hashlib.sha256()
    for rel, path in _files(plugin_root):
        data = _read(path)
        digest.update(f"{rel}\0{len(data)}\0".encode() + data)
    return digest.hexdigest()


def package_hash(plugin_root: Path) -> str:
    return package_digest(plugin_root)[:16]


class Unapproved(Exception):
    """A change of an installed runtime the principal's code does not approve; the message says how it is approved."""


def subject(action: str, home, digest: str = "", git_hooks: bool = False, versions: tuple = ("", "")) -> dict:
    """What the principal's code for a change of the runtime binds: the change ("install", "rollback" for a release older
    than the running one, named to him as a downgrade, or "uninstall"), the home, every byte the install takes (the
    digest of its staged copy), whether git's hooks follow, and the versions it goes from and to. The hook asks for it;
    the install or uninstall itself spends it."""
    return {"action": action, "home": os.path.realpath(home), "digest": digest, "git_hooks": bool(git_hooks),
            "from": versions[0], "to": versions[1]}


def change(home, staged: Path, source, digest: str, git_hooks: bool = False) -> tuple:
    """(the subject, the words for the principal) of installing a staged copy (or a folder, for the hook) into a home."""
    have, take = version(Path(home) / "current"), version(staged)
    back = bool(have and take and take < have)
    said = (f"rolls the synthesis runtime under {home} back from {'.'.join(map(str, have))} to {'.'.join(map(str, take))}, a "
            f"downgrade, installing from {source}" if back else f"installs a synthesis runtime from {source} into {home}")
    return (subject("rollback" if back else "install", home, digest, git_hooks, (".".join(map(str, have)), ".".join(map(str, take)))),
            said + (", and points git's global hooks at its commit check" if git_hooks else ""))


RELEASE_GRANT_SECONDS = 2 * 3600  # a release installs after it builds, pushes, publishes its notes and opens the tap's PR
RELEASE_URL = "https://github.com/synthesisengineering/synthesis-skills.git"  # the remote that vouches for a release's tag


def _grant_file(home: Path, version: str) -> Path:
    key = hashlib.sha256((os.path.realpath(home) + "\0" + version).encode("utf-8")).hexdigest()[:32]
    return paths.approvals() / "release-grants" / f"{key}.json"


def grant_release(version: str, line: str = "") -> Path:
    """The hook's grant of one install, with no code, of the release `v<version>` into this home, written when the guard
    lets the release launcher's line through (the principal's ruling of 2026-11-15: a release installs from the protected
    tool with no code). It replaces trusting the process's main program and the interpreter's flags, which a program in
    the same process can set (review round 2 of 22.18, K1). `install` spends it (`_spend_release`)."""
    path = _grant_file(_home(), version)
    paths.write_json(path, {"home": os.path.realpath(_home()), "version": version, "tag": f"v{version}", "at": time.time(),
                            "line": line[:300]})
    return path


def _spend_release(home: Path, version: str, plugin_root: Path, staging: Path) -> bool:
    """Spend the hook's grant of installing `v<version>` into `home`, once, and only from the release tool's fresh clone
    in the protected releases folder, at its tag `v<version>`, whose staged copy holds exactly the files of that tag's
    tree: the bytes the grant names are the tag's. The clone is held to its remote, not to itself (combined review round
    1 of 22.8 with 22.18, C8: a harness command the release ran committed in it and moved its tag): HEAD must be the
    commit `RELEASE_URL`'s tag names, and its tracked tree clean. The tag is asked of `RELEASE_URL` itself from the root
    folder, which no user can make a repository of, so no config of the clone's sends it elsewhere (round 2, R2-1).
    False, spending nothing, where any of that does not hold."""
    path, clone = _grant_file(home, version), os.path.realpath(plugin_root)
    data = paths.read_json(path)
    if (data.get("home") != os.path.realpath(home) or data.get("version") != version or time.time() - float(data.get("at") or 0) >
            RELEASE_GRANT_SECONDS or not os.path.basename(clone).startswith(".clone-") or os.path.dirname(clone) != os.path.realpath(home / "releases")):
        return False
    env = {**{k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_COMMON_DIR")},  # no repository but the one named
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}

    def git(*args, where: str = clone) -> str | None:  # its output, None where it failed
        done = subprocess.run(["git", "--no-replace-objects", "-C", where, "-c", "core.hooksPath=/dev/null", *args],
                              capture_output=True, text=True, env=env, timeout=120)
        return done.stdout if done.returncode == 0 else None
    tag = f"refs/tags/v{version}"
    head, served = (git("rev-parse", "--verify", "HEAD^{commit}") or "").strip(), git("ls-remote", RELEASE_URL, tag, tag + "^{}", where="/") or ""
    named = {ref: oid for oid, _, ref in (row.partition("\t") for row in served.splitlines())}
    if not head or (named.get(tag + "^{}") or named.get(tag)) != head or git("status", "--porcelain", "--untracked-files=no") != "":
        return False
    try:  # the skills the tag carries, as its own install.py declares them (A16)
        names = carried_in(git("show", f"{head}:synthesis/install.py") or "", f"v{version}'s synthesis/install.py")
    except Refused:
        return False
    tree = {rel: meta.split()[2] for meta, _, rel in (entry.partition("\t") for entry in (git("ls-tree", "-r", "-z", head) or "").split("\0"))
            if rel and meta.split()[1:2] == ["blob"] and takes(rel, names)}
    if not tree or _differences(staging, tree):
        return False
    try:
        os.replace(path, path.with_suffix(".spent"))  # once: another caller that took it first leaves nothing here
    except FileNotFoundError:
        return False
    path.with_suffix(".spent").unlink(missing_ok=True)
    return True


def approval(wanted: dict, said: str, session: dict | None) -> None:
    """Spend the principal's code for this change of an installed runtime, or file the request and raise Unapproved with
    what the hook says, so the change waits however the CLI was started (review round 1 of 22.18, H1). Where no runtime
    ran the prompt hook to make a grant, the session's own record showing the code typed after the request is enough."""
    from synthesis import approvals
    try:
        if approvals.consume("runtime", wanted, session) or approvals.answered("runtime", wanted, session):
            return
    except (approvals.Unverified, approvals.Sealed) as exc:  # sealed: a shell the sandbox confines installs nothing
        raise Unapproved(str(exc)) from None
    code = approvals.request("runtime", wanted, f"the synthesis runtime: {said[:150]}")
    raise Unapproved(f"This {said}. That runtime is what the guard runs, so it changes only on the principal's word: show "
                     f"them this exact install and ask them to type {approvals.how(code)}; then run the identical command "
                     "again, with the folder it installs from left as it is now." + ("" if paths.session_id(session) else
                     " This shell names no session: pass --session with the one the principal types it in.") + ("" if paths.moved() else
                     " The release running now answers \"Not granted\" when the code is typed, as it reads no request a shell files; "
                     "that is expected, and the identical command run again reads the code."))


# What install and uninstall call, bound when this module loads: a program in the same process that puts a function of
# its own in `install.approval` (by name, or by a name built at run time) changes neither (review round 2 of 22.18, K1).
# Code in that process can still rewrite these, or the runtime's files themselves; only the guard's reading of it, and
# the sandbox, hold such a program.
_approve, _released = approval, _spend_release


def carried_in(text: str, where: str = "synthesis/install.py") -> tuple:
    """The skills a plugin's runtime carries, as its install.py binds them to STABLE_SKILL_SCRIPTS, read as data and never
    run: an install takes what the release it installs declares, not the running installer's own list, which the release
    tool runs (A16: 5.25.1 carried synthesis-slack-sync, and the 5.25.0 installer that released it left it out). Refused
    unless the name is bound once, at the top, to a literal tuple of distinct skill folder names."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        raise Refused(f"{where} does not parse ({exc}), so what its runtime carries cannot be read and nothing was installed")
    stores = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "STABLE_SKILL_SCRIPTS" and not isinstance(n.ctx, ast.Load)]
    top = [n for n in tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1 and n.targets[0] in stores]
    try:
        names = ast.literal_eval(top[0].value) if len(stores) == 1 and len(top) == 1 else None
    except ValueError:
        names = None
    if not (isinstance(names, tuple) and names and len(set(names)) == len(names)
            and all(isinstance(n, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]*", n) for n in names)):
        raise Refused(f"{where} binds no single literal tuple of skill folder names to STABLE_SKILL_SCRIPTS, so what its "
                      "runtime carries cannot be read and nothing was installed")
    return names


def carried(plugin_root: Path) -> tuple:
    """`carried_in` for the install.py of the plugin at `plugin_root`; () where it has none, which is no runtime to install
    (install refuses it, and the doctor fails it, before anything would be copied)."""
    source = Path(plugin_root) / "synthesis" / "install.py"
    return carried_in(_read(source).decode("utf-8", "replace"), str(source)) if source.is_file() else ()


def _stable_skill_files(plugin_root: Path):
    """Each carried skill's scripts/ folder, and its Python and shell scripts anywhere else (a skill may keep code beside
    SKILL.md or in a folder of its own, as the meeting skill keeps its fetcher and server kit), never its tests: the
    copies a skill runs, inside the release the guard trusts (guards._shipped). The skills are the ones the plugin
    declares (`carried`)."""
    for name in carried(plugin_root):
        skill = Path(plugin_root) / "skills" / name
        for path in sorted(skill.rglob("*")) if skill.is_dir() else []:
            parts = path.relative_to(skill).parts
            if (path.is_file() and not path.name.startswith("test_") and not {"tests", "__pycache__"} & set(parts)
                    and (parts[0] == "scripts" or path.suffix in (".py", ".sh"))):
                yield f"skills/{name}/{'/'.join(parts)}", path


def version_tuple(text: str) -> tuple:
    return tuple(int(p) for p in text.split(".")) if re.fullmatch(r"\d+\.\d+\.\d+", text or "") else ()


def version(root: Path) -> tuple:
    """The release number in <root>/synthesis/__init__.py, as a comparable tuple; () if unreadable."""
    try:
        text = (Path(root) / "synthesis" / "__init__.py").read_text(encoding="utf-8")
    except OSError:
        return ()
    return version_tuple("".join(re.findall(r'__version__ = "([\d.]+)"', text)[:1]))


def current_hash() -> str:
    try:
        return (_home() / "current" / "HASH").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def _written(path: Path, text: str) -> bool:
    """Whether `path` is what `_write_exec` leaves there: a regular file of its own, no link, executable as written (0755),
    holding `text` (review round 1 of A48, finding 3: a hook launcher with its exec bit gone, or a link to a file of the
    same text elsewhere, read as written, while every tool call it guards was held)."""
    try:
        found = os.lstat(path)
        return stat.S_ISREG(found.st_mode) and stat.S_IMODE(found.st_mode) == 0o755 and _read(path) == text.encode("utf-8")
    except OSError:
        return False


def _write_exec(path: Path, text: str) -> None:
    if _written(path, text):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    if os.path.lexists(tmp):
        tmp.unlink()  # a leftover, never written through
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(0o755)
    os.replace(tmp, path)


COMPILED = ("import importlib.util as u, pathlib, sys\n"  # run by the pinned interpreter: every module compiled, by hash
            "def ok(s):\n    c = pathlib.Path(u.cache_from_source(str(s))).read_bytes()\n"
            "    return c[:4] == u.MAGIC_NUMBER and c[4] & 1 and c[8:16] == u.source_hash(s.read_bytes())\n"
            "sys.exit(0 if all(ok(s) for s in pathlib.Path(sys.argv[1]).glob('*.py')) else 1)")
COMPILE = ("import compileall, py_compile, sys\ncompileall.compile_dir(sys.argv[1], maxlevels=0, quiet=2, "
           "invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)")
REFRESH = ("import pathlib, sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, str(pathlib.Path(sys.argv[1]).parent))\n"
           "from synthesis import install\ninstall.refresh_launchers(pathlib.Path(sys.argv[2]))")  # the package's own, for that home


def _pinned_run(package: Path, code: str, *args: str) -> str:
    """Run `code` on the runtime package, and `args`, with the interpreter its launchers pin, as they run it (-I -S, where
    no folder of compiled code but the package's own applies): '' where it ran and exited 0, else why not, its last line
    on stderr where it said one (A55's review round 1: a release's launchers that fell back said nothing of it)."""
    python = pinned(Path(package).parent.parent)
    if not python:
        return "no launcher here pins an interpreter"
    try:
        done = subprocess.run([python, "-I", "-S", "-c", code, str(package), *args], env={}, capture_output=True, timeout=300)
    except subprocess.TimeoutExpired as exc:
        return f"it did not end within {exc.timeout:g} s"
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc) or type(exc).__name__
    said = done.stderr.decode("utf-8", "replace").strip().splitlines()
    return "" if done.returncode == 0 else (said[-1].strip()[:200] if said else f"it exited {done.returncode}")


def _compiled(package: Path) -> bool:
    """Whether the pinned interpreter would load every module of the runtime from compiled code beside its source,
    made from the source that is there now."""
    return not _pinned_run(package, COMPILED)


def _compile(package: Path) -> None:
    """Compiles the runtime once, for the interpreter the launchers pin, beside its source, where an isolated run
    looks. A hook is a new process on every tool call, and a caller told to write no bytecode caches nothing it
    compiles: the guards were compiled from their source each time, 72 ms for a shell command's check where 33 ms is
    what it takes (2026-11-12). Each compiled file carries its source's hash and is checked against it when loaded,
    since by date and size a file of the next release could pass for the one before it. A runtime already compiled
    is left as it is. Nothing here stops an install: whatever goes wrong leaves the runtime as it was, slower and whole."""
    if not _compiled(package):
        _pinned_run(package, COMPILE)


class Refused(RuntimeError):
    """An install that would put bytes other than the ones expected in the runtime's place, or that nothing could run."""


def takes(rel: str, names: tuple) -> bool:
    """Whether the runtime takes this file of a plugin (by its path in the plugin) when it installs: what `_files` copies,
    a carried skill's files by the rule `_stable_skill_files` walks them with, of the skills `names` the plugin declares
    (`carried_in`)."""
    parts, inner = rel.split("/"), rel.split("/")[2:]
    return (parts[0] == "synthesis" and len(parts) > 1 and not any(p == "__pycache__" or p.startswith(".") for p in parts[1:])) or (
        rel == "CHANGELOG.md") or (bool(inner) and parts[0] == "skills" and parts[1] in names and not inner[-1].startswith(
            "test_") and not {"tests", "__pycache__"} & set(inner) and (inner[0] == "scripts" or Path(inner[-1]).suffix in (".py", ".sh")))


def _blob(path: Path) -> str:
    data = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _differences(folder: Path, expected: dict) -> list:
    """Each file of a staged or installed release that is not the expected blob, missing or extra. A link, to a file or to
    a folder, and anything else that is no folder count among its files (review round 1 of A48, finding 3: a link to a
    folder was passed over, and so was all it led to); only a regular file is read, and nothing else is the blob expected."""
    found = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if (p.is_symlink() or not p.is_dir())
             and "__pycache__" not in p.parts and p.relative_to(folder).as_posix() not in ("HASH", "SOURCE")}
    return ([f"differs {rel}" for rel in sorted(set(found) & set(expected)) if (_blob(found[rel]) if found[rel].is_symlink() or
             stat.S_ISREG(found[rel].lstat().st_mode) else None) != expected[rel]]
            + [f"missing {rel}" for rel in sorted(set(expected) - set(found))] + [f"extra {rel}" for rel in sorted(set(found) - set(expected))])


def _unlike(release: Path, wanted: str, listing: dict) -> list:
    """What makes `release`, the folder of the release named `wanted`, other than the staged copy `listing` describes (each
    file's blob id): a link, or anything but a folder, in its name; a HASH that names another release; a file missing,
    extra or different. [] where it is that copy; OSError where a file in it cannot be read."""
    if release.is_symlink() or not release.is_dir():
        return [f"{release} is no folder of its own"]
    named = _read(release / "HASH").decode("utf-8", "replace").strip() if os.path.lexists(release / "HASH") else ""
    return [f"{release / 'HASH'} does not name {wanted}"] * (named != wanted) + _differences(release, listing)


def _previous_bridges(home: Path) -> list:
    """Interrupted repairs' own directories. Both regular markers are written to the stage before its bridge is copied."""
    previous = []
    for folder in (home / "releases").glob(".bridge.*"):
        if not re.fullmatch(r"\.bridge\.[0-9]+\.[0-9a-f]{8}", folder.name) or folder.is_symlink() or not folder.is_dir():
            continue
        markers = [folder / name for name in ("HASH", "SOURCE")]
        if all(not marker.is_symlink() and marker.is_file() for marker in markers):
            previous.append(folder)
    return previous


def _leads(home: Path, release: Path) -> bool:
    """Whether `current` is the link an install makes to `release`: one that names that folder itself."""
    try:
        return (home / "current").is_symlink() and os.readlink(home / "current") == str(release)
    except OSError:
        return False


@contextlib.contextmanager
def _install_lock(home: Path):
    """One install at a time in a synthesis home, from its floor check to the switch of `current`, so an install of an
    older release that overlaps a release cannot put the older runtime back (review round 3 of 5.23.1, M2). Another
    install is waited for up to two minutes. flock takes a file opened only to read, and the guard lets a program that
    only reads run with no code, so the lock file is one this user may only write: no such program can open it."""
    (home / "releases").mkdir(parents=True, exist_ok=True)
    fd = os.open(home / "releases" / ".install.lock", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o200)
    try:
        os.fchmod(fd, 0o200)  # one an earlier build left readable
        deadline = time.monotonic() + 120
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise Refused("another install has held this synthesis home for two minutes; run this again once it ends")
                time.sleep(0.2)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


TRACES = ("releases", "current", "bin", "git-hooks", "state", "board", "sessions")


def traces(home: Path) -> list:
    """What in a synthesis home shows a runtime was installed there: its own folders, or the state, board or archive its
    sessions wrote. Uninstall keeps the state, the board and the archive, and the guard refuses to remove them, so a home
    a runtime has left, by uninstall or by any other route, still shows it (review round 2 of 5.23.1, N6). A releases
    folder that holds only the release tool's fresh clone, a staged copy or install's lock (hidden names) holds no
    release: a first install from the release tool makes those before any runtime is there."""
    def shows(path: Path) -> bool:
        if path.name != "releases" or path.is_symlink() or not path.is_dir():
            return os.path.lexists(path)
        return any(not entry.name.startswith(".") for entry in path.iterdir())
    return [name for name in TRACES if shows(Path(home) / name)]


def _stage(plugin_root: Path, home: Path) -> Path:
    """A copy of every file an install takes, made in the protected releases folder, where no agent writes: what is
    hashed, checked and installed is this copy, never the folder as it stands a moment later (review round 1 of 22.18)."""
    import secrets
    staging = home / "releases" / f".stage.{os.getpid()}.{secrets.token_hex(4)}"
    try:
        for rel, path in _files(plugin_root):
            (staging / rel).parent.mkdir(parents=True, exist_ok=True)
            (staging / rel).write_bytes(_read(path))
            (staging / rel).chmod(stat.S_IMODE(os.stat(path).st_mode) | 0o600)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return staging


def install(plugin_root: Path, first_only: bool = False, git_hooks: bool = False, session: dict | None = None,
            expected: dict = None) -> str:
    """Install the plugin's runtime if it differs from the current one, from a copy staged and hashed under the home's
    protected releases folder. Returns a one-line report.

    first_only (the session-start hook and the first-install bootstrap): install only into a home no runtime has been
    in. The folder a harness passes is its own plugin cache, which the guard does not protect, so an installed runtime,
    or one that was removed, is never replaced from it (the principal's sandbox rulings of 2026-11-15). A home that
    shows a runtime but has none whole is refused (RuntimeError), loudly, rather than kept. Into a home that shows a
    runtime, every other install spends the principal's code for exactly the staged copy, or raises Unapproved and
    nothing moves, whoever calls it (review round 4 of 5.23.1, Q4); one that would change nothing there
    (`_would_change`) returns saying so, with no code, writing only compiled code a cleaning took away (A48). The release
    launcher's install needs no code: it spends the one grant the hook wrote for its line, of that tag's fresh clone
    (`_spend_release`; review round 2 of 22.18, K1).
    A release older than the running one is a rollback, which always needs the code (round 1, A1). One install at a
    time in a home, from that check to the switch of
    `current` (round 3, M2). `expected` ({path: blob id}, every file the runtime takes, as the release read it from its
    fresh clone): the staged copy must hold exactly those bytes, or nothing moves (A3). git_hooks binds that the caller
    points git's hooks at it."""
    plugin_root = Path(plugin_root).resolve()
    if not (plugin_root / "synthesis" / "hook.py").is_file():
        if expected is not None:  # a release's install that cannot happen stops it (review round 2, N8: a clone gone)
            raise Refused(f"{plugin_root} holds no synthesis runtime, so the runtime was not installed")
        return f"not a synthesis plugin: {plugin_root}"
    home = _home()
    found = traces(home)
    if first_only and found and current_hash() and os.access(home / "bin" / "synthesis-hook", os.X_OK):
        _compile(home / "current" / "synthesis")  # an older release's installer made the switch, or the interpreter changed
        return f"synthesis runtime kept at {current_hash()}: a session start installs only into a home no runtime has been in"
    if first_only and found:
        raise RuntimeError(f"{home} holds {', '.join(found)}, left by a runtime installed there, so a session start does not "
                           f"install one from {plugin_root}, the harness's own folder. Install it from your own terminal: "
                           "setup.py, or `synthesis install` with no folder where the runtime is still there")
    shut = _unwritable(home)
    if shut:  # a shell a harness's sandbox confines: install nothing rather than half (the guard's sandbox, design 4.5)
        raise Refused(f"this process cannot write {shut}, part of the sealed runtime, which a harness's sandbox keeps every "
                      "shell out of, so nothing was installed: install from outside the sandbox, as the release launcher does")
    python = pinned_python()
    if not python:  # nothing could run the guard: install nothing (review round 3 of 5.23.1, M3)
        raise Refused(NO_PYTHON)
    with _install_lock(home):
        wanted, changed, ours = _install_locked(plugin_root, home, python, found, git_hooks, session, expected)
    _compile(home / "current" / "synthesis")  # compiled code a cleaning took away is put back, as a session start puts it back
    if not changed:
        return f"synthesis runtime {wanted} unchanged, and no code asked: the release this installs is already at {home / 'current'}"
    copies = {}
    for name in DAY_END:  # from the release as installed, never from the folder after its check
        source = Path(os.path.realpath(home / "current")) / "skills" / "synthesis-daily-rituals" / "scripts" / name
        if source.is_file():
            copies[name] = source.read_text(encoding="utf-8")
            _write_exec(home / "bin" / name, copies[name])
    record = _registrations(home)
    if copies and record.get("copies") != {n: _sha(v) for n, v in copies.items()}:  # so uninstall can tell edits
        record["copies"] = {n: _sha(v) for n, v in copies.items()}
        paths.write_json(home / "install" / "registrations.json", record)
    config = home / "config.json"
    if not config.exists():
        config.write_text("{}\n", encoding="utf-8")
    said = f"synthesis runtime {wanted} at {home / 'current'}"
    if ours:  # and the step that mends it with no code, where `synthesis install` asks one (A55's review round 1, finding 1);
        # never the release launcher's --install-only, which the guard grants only where the launchers are the installed
        # runtime's own, so in this state it waits for a code too (round 2, open-list A)
        said += (f"; its launchers are this installer's, not the release's own, whose refresh_launchers could not write them "
                 f"({ours}): a session start writes the release's own with no code")
    return said


def _unwritable(home: Path) -> str:
    """The first folder of the sealed runtime an install writes that this process cannot, with why; '' for none. Each is
    tried by making a file in it and removing it, or the folder itself where it is not there yet, since a sandbox's rules
    show only when a write is made; nothing is left, so a refused install leaves no trace of a runtime (`traces`)."""
    for folder in (home / "releases", home / "bin", home / "approvals"):
        probe, made = folder / f".probe.{os.getpid()}", not folder.is_dir()
        try:
            folder.mkdir(parents=True) if made else probe.touch()
            folder.rmdir() if made else probe.unlink()
        except OSError as exc:
            return f"{folder} ({exc.strerror or exc})"
    return ""


def _install_locked(plugin_root: Path, home: Path, python: str, found: list, git_hooks: bool, session, expected) -> tuple:
    """The install under its lock: stage, check the copy against `expected`, spend the principal's code where it is
    needed (the change is read against the runtime running now, which no other install can move meanwhile), switch
    `current`, and write the launchers. Returns (the release's name, whether anything was to change, why the launchers are
    this module's rather than the release's own, '' where they are its own): over an installed runtime that the install
    would leave exactly as it is, nothing is spent and nothing written (A48). A folder of the release's name that is not
    the staged copy is never reused: it goes to the archive and the staged copy takes its name,
    `current` leading to a whole copy of the release at every step (review round 1 of A48, finding 2). The launchers are
    then the release's own: written with this module's text for the interpreter it pins, then by the release's own
    `refresh_launchers`, run for this home in a process of its own (`REFRESH`), which keeps that interpreter (A55: the
    release tool is the release before the one it installs, so its text stayed until a session start, and the new
    doctor failed the launchers meanwhile). Where that run fails, this module's text is written over what it wrote."""
    staging, bridge = _stage(plugin_root, home), None
    try:
        wrong = _differences(staging, expected) if expected is not None else []
        if wrong:
            raise Refused(f"the staged runtime is not the release's bytes ({'; '.join(wrong[:4])}), so current did not move")
        digest = package_digest(staging)
        wanted = digest[:16]
        listing = {p.relative_to(staging).as_posix(): _blob(p) for p in staging.rglob("*") if p.is_file()}
        previous = _previous_bridges(home)
        if found and not previous and not _would_change(home, listing, wanted, python, git_hooks):
            return wanted, False, ""
        if found:
            wanted_change, said = change(home, staging, plugin_root, digest, git_hooks)
            if previous:
                said += f" and archives {len(previous)} temporary runtime {'copy' if len(previous) == 1 else 'copies'} from interrupted repairs"
            if wanted_change["action"] == "rollback" or not _released(home, wanted_change["to"], plugin_root, staging):
                _approve(wanted_change, said, session or {"session_id": paths.session_id()})
        release = home / "releases" / wanted
        (staging / "HASH").write_text(wanted + "\n", encoding="utf-8")
        (staging / "SOURCE").write_text(f"{plugin_root}\n{time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n", encoding="utf-8")
        try:
            unlike = _unlike(release, wanted, listing) if os.path.lexists(release) else []
        except OSError as exc:
            unlike = [f"{release} cannot be read ({exc})"]
        archive = home / "archive"
        if unlike or previous:
            if archive.is_symlink() or (archive.exists() and not archive.is_dir()):
                raise Refused(f"{archive} must be a directory of its own to preserve the old runtime. The current runtime is unchanged")
            archive.mkdir(exist_ok=True)
        if unlike:  # reused as it was, the code bought nothing: the folder is kept in the archive, and the copy takes its name
            if paths.inside(os.path.realpath(home / "current"), os.path.realpath(release)):  # into it: first a whole copy
                bridge = home / "releases" / f".bridge.{os.getpid()}.{os.urandom(4).hex()}"
                shutil.copytree(staging, bridge)
                if _differences(bridge, listing):
                    raise Refused(f"the copy of the staged runtime at {bridge} is not its bytes, so current did not move")
                link = home / f".current.{os.getpid()}"
                link.symlink_to(bridge)
                os.replace(link, home / "current")
            aside = archive / f"release-{wanted}-{time.strftime('%Y%m%dT%H%M%S')}-{os.getpid()}-{os.urandom(3).hex()}"
            os.replace(release, aside)
        if not os.path.lexists(release):
            os.replace(staging, release)
        if not _leads(home, release):
            link = home / f".current.{os.getpid()}"
            link.symlink_to(release)
            _move_records(home)
            os.replace(link, home / "current")  # atomic switch: a running hook sees old or new, never neither
        else:
            _move_records(home)  # this release runs already: they belong where it reads them
        if bridge:  # `current` leads to the release now
            shutil.rmtree(bridge, ignore_errors=True)
        current = os.path.realpath(home / "current")
        for old in previous:
            if not paths.inside(current, str(old.resolve())):
                os.rename(old, archive / f"interrupted-{old.name[1:]}-{os.urandom(6).hex()}")
    except BaseException:
        if bridge and os.path.realpath(home / "current") != os.path.realpath(bridge):
            shutil.rmtree(bridge, ignore_errors=True)  # a copy `current` never came to lead to; one it leads to stays
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    for name in (*ENTRY_POINTS, *GIT_HOOKS):  # before compiling: the compile runs the interpreter the hook launcher names
        _write_exec(home / ("git-hooks" if name in GIT_HOOKS else "bin") / name, launcher(home, python, name))
    ours = _pinned_run(home / "current" / "synthesis", REFRESH, str(home))  # then as the release itself writes them (A55)
    if ours:  # it cannot (before 5.24.0; a run that failed or did not end): ours, over whatever it wrote, and why
        refresh_launchers(home)
    return wanted, True, ours


def _would_change(home: Path, listing: dict, wanted: str, python: str, git_hooks: bool) -> list:
    """What installing the staged copy (`listing`, each file's blob id) would change in `home`, [] for nothing (A48: setup
    run from the installed runtime asked a code to install that runtime over itself). `wanted` is the copy's digest,
    computed from its own bytes, never a hash its source names. Nothing changes only where `current` is the link to
    `releases/<wanted>`, a folder of its own whose HASH names it and whose files are exactly the staged copy's (`_unlike`);
    every launcher and day-end copy is already what install writes, a regular executable file of its own holding the
    text for the interpreter `python` it would pin (`_written`), and the copies' record says so; no record waits to move;
    the config is there; and, where git's hooks are asked for, git's global hooks path is the commit check's folder. What
    cannot be read is a change, so that install asks as before."""
    release = home / "releases" / wanted
    try:
        if not _leads(home, release):
            return [f"current is not the link to {release}"]
        found = _unlike(release, wanted, listing)
        scripts = release / "skills" / "synthesis-daily-rituals" / "scripts"
        copies = {name: (scripts / name).read_text(encoding="utf-8") for name in DAY_END if (scripts / name).is_file()}
        writes = {**{home / ("git-hooks" if name in GIT_HOOKS else "bin") / name: launcher(home, python, name)
                     for name in (*ENTRY_POINTS, *GIT_HOOKS)}, **{home / "bin" / name: text for name, text in copies.items()}}
        found += [f"{path} is not what install writes" for path, text in writes.items() if not _written(path, text)]
        found += ["the record of the day-end copies differs"] * bool(
            copies and _registrations(home).get("copies") != {name: _sha(text) for name, text in copies.items()})
        found += [f"{home / 'state' / name} waits to move to the board" for name in paths.old_board()]
        found += [f"the sealed records wait to move into {home / 'approvals'}"] * (not paths.moved(home))
        found += [f"{home / 'config.json'} is not there"] * (not (home / "config.json").exists())
        if git_hooks and hooks_path_values() != [str(home / "git-hooks")]:
            found.append(f"git's global hooks path is not {home / 'git-hooks'}")
    except (OSError, UnicodeDecodeError, RuntimeError, subprocess.SubprocessError) as exc:
        return [f"what {home} holds cannot be read ({exc})"]
    return found


def _move_records(home: Path) -> None:
    """The board and the sealed records into the places this release reads, just before its switch and never sooner:
    until then the release running reads them where it keeps them, and an install that waits for the principal's code
    moves nothing (review round 1 of 5.25.0, finding 3). Never blocks an install; the doctor names what is left."""
    try:
        move_board(home)
        move_approvals(home)
    except OSError as exc:
        print(f"synthesis: the board or the approvals could not be moved out of {home / 'state'}: {exc}", file=sys.stderr)


def move_board(home: Path) -> list:
    """The board lives in board/ since 5.1.18: the one folder a sandboxed agent may write (Codex's writable root),
    so approvals and send windows stay out of its reach. What a release before wrote into state/ (all of it the
    first time; later, anything a process still on it wrote) is merged in by every install and by the first hook
    that finds it, because the older release's own session-start hook can switch to this one without moving
    anything. Free names move; a session in both places keeps both copies' claims; a log's lines are appended;
    any other copy already in board/ wins and the old one goes to the archive. Nothing is deleted."""
    stamp, moved = time.strftime("%Y%m%dT%H%M%S"), []
    for name in paths.BOARD_FILES:
        old = home / "state" / name
        if os.path.lexists(old):
            _merge(old, home / "board" / name, home / "archive" / f"board-{stamp}" / name)
            moved.append(name)
    return moved


def move_approvals(home: Path, take_lines: bool = True) -> list:
    """The sealed records live in approvals/ and install/ since the guard's sandbox (the principal's rulings of
    2026-11-15), where only the hook and the installer write. What a release before kept in state/, and the approved
    commit lines the config placed beside the commit policy, move there once (`paths.moved`): by the first install to switch
    or hook to find them. After that a file in an old place is a shell's and stays where it is. The approved lines, which
    lay where an agent writes, come in with `take_lines` alone, at an install the principal approved: the hook begins their
    store empty, and each line is asked for again. Nothing is deleted: a name already taken in the new place keeps it, and
    the old copy goes to the archive. Returns what moved."""
    home = Path(home)
    if paths.moved(home):
        return []
    try:
        old = paths.old_line_allowances(paths.config()) if take_lines else None
    except (OSError, ValueError):
        old = None
    lines, stamp, moved = paths.read_json(old).get("lines") if old else None, time.strftime("%Y%m%dT%H%M%S"), []
    for name in [n for n in (*paths.MOVED, "codex-user-hooks.json") if os.path.lexists(home / "state" / n)]:
        new = home / "install" / name if name == "codex-user-hooks.json" else home / "approvals" / paths.MOVED[name]
        _merge(home / "state" / name, new, home / "archive" / f"approvals-{stamp}" / name)
        moved.append(name)
    if os.path.lexists(home / "registrations.json"):  # install's own record, kept in the home's root before
        _merge(home / "registrations.json", home / "install" / "registrations.json", home / "archive" / f"approvals-{stamp}" / "registrations.json")
        moved.append("registrations.json")
    paths.write_json(home / "approvals" / "line-allowances.json", {"lines": lines if isinstance(lines, dict) else {}})
    return moved + ["line-allowances.json"] * bool(lines)


def _merge(old: Path, new: Path, archive: Path) -> None:
    if not os.path.lexists(new):
        with paths.within(new) as folder:
            os.rename(old, new.name, dst_dir_fd=folder)
        return
    if old.is_dir() and not old.is_symlink():
        for child in sorted(old.iterdir()):
            _merge(child, new / child.name, archive / child.name)
        old.rmdir()
        return
    if old.suffix == ".jsonl":
        with paths.append(new) as log:
            log.write(old.read_text(encoding="utf-8"))
    elif old.suffix == ".json" and new.parent.name == "sessions":
        a, b = paths.read_json(old), paths.read_json(new)
        newer, older = (b, a) if b.get("seen", 0) >= a.get("seen", 0) else (a, b)
        merged = {**older, **{k: v for k, v in newer.items() if v}}  # a fresh copy's empty field never erases a set one
        merged["started"] = min([s for s in (a.get("started"), b.get("started")) if s] or [0])
        for key in ("claims", "ceded"):  # a claim in either copy is kept: over-claiming blocks, under-claiming collides
            merged[key] = sorted(set(a.get(key) or []) | set(b.get(key) or []))
        paths.write_json(new, merged)
    archive.parent.mkdir(parents=True, exist_ok=True)
    os.rename(old, archive)


# ---- a LaunchAgent's own command: the setup asks before it replaces or removes a schedule, the doctor before it calls one healthy ----

def scheduled(plist: Path) -> list:
    """The program of each command a schedule runs, in order: the job's `Program` where it names one, else the first
    word of its arguments, or of each command on the line it hands a login shell. Nothing for a file that cannot be
    read, is cut short, is of another shape or runs no command."""
    import plistlib
    import shlex
    try:
        job = plistlib.loads(plist.read_bytes())
        args = [job["Program"]] if "Program" in job else job["ProgramArguments"]  # launchd runs `Program` when a job names one
        if not (isinstance(args, list) and len(args) == 3 and args[:2] == ["/bin/bash", "-lc"]):
            return args[:1] if isinstance(args, list) else []  # no shell line: the program is the first word
        words = shlex.shlex(args[2].replace("\n", ";"), posix=True, punctuation_chars=True)
        words.whitespace_split, words.commenters = True, ""  # split as a shell does: `#` and `-` stay in their word
        commands = [[]]
        for word in words:
            if word and not word.strip(words.punctuation_chars):  # `;`, `&&` and `|` end a command
                commands.append([])
            else:
                commands[-1].append(word)
        return [" ".join((c[1:] if c[0] == "exec" else c)[:1]) for c in commands if c and c[0] != "export"]  # `export` runs nothing
    except Exception:  # cut short, or of another shape
        return []


def job_logs(plist: Path) -> list:
    """The files launchd opens for what a schedule's run prints, as the schedule names them."""
    import plistlib
    try:
        job = plistlib.loads(plist.read_bytes())
        return [str(job[key]) for key in ("StandardOutPath", "StandardErrorPath") if job.get(key)]
    except Exception:  # not there, cut short, or of another shape
        return []


def runs_only(plist: Path, target: Path) -> bool:
    """Whether a schedule is this install's: the program of every command its line runs is `target`, the whole path.
    One whose command only ends like that path, or hands it to another program as a word, is another's, and so is a
    file that cannot be read (2026-11-12, a second review: a schedule running `echo <target>` was unloaded and
    removed, and the doctor answered ok for a loaded schedule that ran another install's command)."""
    programs = scheduled(plist)
    return bool(programs) and all(program == str(target) for program in programs)


# ---- owned registrations: the global git hooks path, recorded so uninstall can restore it ----

def _git_global(*args):
    return subprocess.run(["git", "config", "--global", *args], capture_output=True, text=True,
                          timeout=15, stdin=subprocess.DEVNULL)


def hooks_path_values() -> list:
    found = _git_global("--get-all", "core.hooksPath")
    if found.returncode not in (0, 1):  # 1 means unset
        raise RuntimeError(f"cannot read the global core.hooksPath: {found.stderr.strip()}")
    return [v for v in found.stdout.splitlines() if v]


def _set_hooks_path(values: list) -> None:
    unset = _git_global("--unset-all", "core.hooksPath")
    if unset.returncode not in (0, 5):  # 5 means it was not set
        raise RuntimeError(f"cannot change core.hooksPath: {unset.stderr.strip()}")
    for value in values:
        if _git_global("--add", "core.hooksPath", value).returncode:
            raise RuntimeError(f"cannot set core.hooksPath to {value}")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _registrations(home: Path) -> dict:
    return paths.read_json(home / "install" / "registrations.json")  # the installer's own record, sealed with it


def register_git_hooks(home: Path = None) -> str:
    """Point the global core.hooksPath at the v5 commit check, recording the value it replaces."""
    home = home or _home()
    target = str(home / "git-hooks")
    before = hooks_path_values()
    if before == [target]:
        return f"core.hooksPath already {target}"
    record = _registrations(home)
    if "git_hooks_path" not in record:  # the value from before our first install is the one to restore
        record["git_hooks_path"] = {"before": before, "installed": target}
        paths.write_json(home / "install" / "registrations.json", record)
    _set_hooks_path([target])
    note = f" (was {', '.join(before)}: git no longer runs hooks from there)" if before else ""
    return f"core.hooksPath -> {target}{note}"


def _owned_files(home: Path) -> list:
    """(path, sha256 of what install wrote) for every file install owns."""
    python = pinned(home)
    files = [(home / "bin" / name, _sha(launcher(home, python, name))) for name in ENTRY_POINTS]
    files += [(home / "bin" / name, sha) for name, sha in (_registrations(home).get("copies") or {}).items()]
    return files + [(home / "git-hooks" / name, _sha(launcher(home, python, name))) for name in GIT_HOOKS]


class InUse(Exception):
    """The runtime stays: something still runs it."""


def uninstall(home: Path = None, dry_run: bool = False, codex_cleared: bool = False, session: dict | None = None) -> list:
    """Remove what install created; restore core.hooksPath; keep anything the user changed. Refuses (InUse), removing
    nothing, while Codex's own hooks.json runs the stable hook: its guard would then hold every guarded call in Codex,
    with nothing there to put the runtime back (review round 2 of 5.21.0). `codex_cleared`: the caller takes all of that
    out first (setup.py uninstall's dry run, which has left its own declarations in place). Where the home shows a
    runtime, a removal spends the principal's code for it, or raises Unapproved and nothing is removed, whoever calls it."""
    from synthesis import doctor
    running = {} if codex_cleared else doctor.codex_user_entries(paths.codex_home())[0]
    if running:
        raise InUse(f"Codex's own {paths.codex_home() / 'hooks.json'} runs the synthesis runtime for {', '.join(running)}, so "
                    "it stays: run setup.py uninstall, which takes out what setup declared there, or remove those hooks, "
                    "then this again; nothing was removed")
    if not dry_run and traces(home or _home()):
        _approve(subject("uninstall", home or _home()), f"removes the installed synthesis runtime under {home or _home()} "
                 "(`current`, its launchers and its releases)", session or {"session_id": paths.session_id()})
    home, report, (verb, kept) = home or _home(), [], ("would remove", "would keep") if dry_run else ("removed", "kept")
    registered = _registrations(home).get("git_hooks_path")
    if registered:
        now = hooks_path_values()
        if now != [registered["installed"]]:
            report.append(f"{kept} core.hooksPath {now or 'unset'}: it changed since install")
        else:
            if not dry_run:
                _set_hooks_path(registered["before"])
            report.append(f"{'would restore' if dry_run else 'restored'} core.hooksPath to "
                          f"{', '.join(registered['before']) or 'unset'}")
    for path, sha in _owned_files(home):
        if path.is_file() and _sha(path.read_text(encoding="utf-8")) != sha:
            report.append(f"{kept} {path}: edited since install")
        elif path.is_file():
            if not dry_run:
                path.unlink()
            report.append(f"{verb} {path}")
    if (home / "current").is_symlink() and not dry_run:
        (home / "current").unlink()
    for release in sorted((home / "releases").glob("*")) if (home / "releases").is_dir() else []:
        if release.name == ".install.lock":
            continue  # install's own lock, removed below
        try:
            whole = not release.name.startswith(".") and package_hash(release) == release.name
        except OSError:  # a file in it that is no regular file, or cannot be read
            whole = False
        if not whole:
            report.append(f"{kept} {release}: its files do not hash to its name (changed since install, or named by an older install)")
            continue
        if not dry_run:
            shutil.rmtree(release)
        report.append(f"{verb} {release}")
    if (home / "releases" / ".install.lock").exists() and not dry_run:  # install's own lock (round 3, M2)
        (home / "releases" / ".install.lock").unlink()
    if (home / "install" / "registrations.json").exists() and not dry_run:
        (home / "install" / "registrations.json").unlink()
    report.append(f"{kept} {home / 'config.json'}, {home / 'state'}, {home / 'approvals'} and {home / 'board'} (your settings, state, "
                  "approvals and board); "
                  "with them there no session start installs a runtime here again, so a harness that still has the plugin "
                  "holds every guarded call until setup.py installs one")
    return report


if __name__ == "__main__":  # the bootstrap hooks.json runs before the stable `synthesis` command exists: a first install only
    from synthesis import cli
    sys.exit(cli.main(sys.argv[1:] if sys.argv[1:2] == ["uninstall"] else ["install", "--first", *sys.argv[1:]]))
