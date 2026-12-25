#!/usr/bin/env python3
"""Install, check or retire the local catch-all cleanup LaunchAgent."""
import argparse
import contextlib
import json
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from platform import system
from xml.parsers.expat import ExpatError

sys.dont_write_bytecode = True
LABEL = "com.synthesis.inbox-cleanup.catchall-purge"
SCRIPTS = Path("skills/synthesis-inbox-cleanup/scripts")
PROGRAM = "icloud_catchall_alias_purge.py"
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
SETTLE = 30  # seconds launchd has to finish taking a job out; it ends one that runs on, by default within a few


class AgentError(ValueError):
    """The proposed registration cannot be verified or changed."""


LAUNCH_ERRORS = (OSError, AgentError, subprocess.SubprocessError)


def valid(value):
    return bool(value) and all(c.isprintable() for c in str(value))


def locations(given):
    if system() != "Darwin":
        raise AgentError("this launch agent requires macOS")
    if given is None:
        import pwd
        given = pwd.getpwuid(os.getuid()).pw_dir  # locate the runtime before importing its account-home check
    home = Path(given)
    if not valid(given) or not home.is_absolute():
        raise AgentError("the account home must be an absolute path without control characters")
    runtime = home / ".synthesis" / "v5"
    if "SYNTHESIS_HOME" in os.environ and os.environ["SYNTHESIS_HOME"] != str(runtime):
        raise AgentError("SYNTHESIS_HOME differs from the selected account's runtime")
    current = runtime / "current"
    release = current.resolve(strict=True)
    if release.parent != (runtime / "releases").resolve(strict=True) or (runtime / "releases").is_symlink():
        raise AgentError("the current runtime must name a release in its releases directory")
    installed = release / SCRIPTS / "catchall_purge_agent.py"
    if not installed.is_file() or installed.is_symlink() or Path(__file__).resolve() != installed:
        raise AgentError("run the installer from the selected account's current sealed runtime")
    return home, runtime


@contextlib.contextmanager
def home_environment(home, runtime):
    values = {"HOME": str(home), "SYNTHESIS_HOME": str(runtime)}
    previous = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def readable_policy(codex, paths):
    """The sandbox inventory accepts missing settings. A malformed or unreadable input cannot establish a seal."""
    def optional_text(path):
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            if path.is_symlink():
                raise AgentError(f"the sandbox policy cannot be read at {path}")
            return None

    for folder in paths.claude_dirs(paths.config(), strict=True):
        settings = optional_text(folder / "settings.json")
        if settings is not None:
            obj = json.loads(settings)
            permissions = obj.get("permissions", {}) if isinstance(obj, dict) else None
            areas = permissions.get("additionalDirectories", []) if isinstance(permissions, dict) else None
            if not isinstance(areas, list) or not all(isinstance(a, str) and a for a in areas):
                raise AgentError("the sandbox cannot determine the Claude Code writable directories")
    settings = optional_text(paths.codex_home() / "config.toml")
    if settings is not None:
        projects = codex.read_toml(settings, strict=True).get("projects", {})
        if not isinstance(projects, dict) or not all(isinstance(value, dict) for value in projects.values()):
            raise AgentError("the sandbox cannot determine the Codex trusted projects")


def definition(home, runtime):
    try:
        from synthesis import codex, install, paths, sandbox
    except ImportError as exc:
        raise AgentError(f"the installed synthesis runtime could not load the scheduling checks ({exc})") from exc
    readable_policy(codex, paths)
    pin = install.pinned(runtime)
    if not valid(pin) or not os.path.isabs(pin) or install.interpreter_problems(pin):
        raise AgentError("the runtime has no verified pinned interpreter")
    program = runtime / "current" / SCRIPTS / PROGRAM
    config = home / ".synthesis" / "inbox-cleanup" / "config.yaml"
    logdir = home / "Library" / "Logs" / "synthesis-inbox-cleanup"
    logfile = logdir / "catchall-purge.log"
    agent = home / "Library" / "LaunchAgents" / (LABEL + ".plist")
    if not all(p.is_file() and not p.is_symlink() for p in (program, program.with_name("_lib.py"), config)):
        raise AgentError("the current runtime program, engine and sealed config must be regular files")
    for path in (program, program.with_name("_lib.py"), config, config.with_name("imap.secret"), logdir, logfile, agent):
        if not valid(path) or sandbox.writable(path) is not False:
            raise AgentError(f"the sandbox cannot establish a sealed path for {path}")
    if logdir.is_symlink() or (logdir.exists() and not logdir.is_dir()) or logfile.is_symlink() or (
            logfile.exists() and not logfile.is_file()):
        raise AgentError("the launch agent needs a regular log in its private log directory")
    return {
        "Label": LABEL, "ProgramArguments": [pin, "-I", "-S", "-B", str(program), "--apply"],
        "EnvironmentVariables": {"SYNTHESIS_HOME": str(runtime), "SYNTHESIS_INBOX_CONFIG": str(config), "PATH": SYSTEM_PATH},
        "StandardOutPath": str(logfile), "StandardErrorPath": str(logfile), "RunAtLoad": True,
        "StartInterval": 600, "ProcessType": "Background",
    }


def _launchctl(words):
    return subprocess.run(["/bin/launchctl", *words], capture_output=True, text=True, timeout=20)


def _program(words, environment):
    return subprocess.run(words, env=environment, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)


def usable(wanted):
    """The job's own program, started as launchd will start it, reads its config and stops before any sign-in."""
    done = _program([*wanted["ProgramArguments"], "--check"], wanted["EnvironmentVariables"])
    if done.returncode:
        raise AgentError("the purge cannot run with this config: " + " ".join(done.stderr.split())[:300])


def name_others(own):
    """Say which other launch agent runs this purge, by its own words or through a script it starts: two of them do the work twice."""
    def start(file):
        with open(file, "rb") as stream:
            return stream.read(1 << 20)
    for path in sorted(own.parent.glob("*.plist")):
        try:
            spec = plistlib.loads(path.read_bytes()) if path != own else None
            words = [str(word) for word in [spec.get("Program", ""), *spec.get("ProgramArguments", [])]] if isinstance(spec, dict) else []
            texts = [" ".join(words).encode(), *(start(word) for word in words if os.path.isabs(word) and os.path.isfile(word))]
        except (OSError, ValueError, TypeError, ExpatError):
            continue
        if any(PROGRAM.encode() in text for text in texts):
            print(f"note: {path} starts this purge too; take that one out once this one has run")


def registered(target):
    result = _launchctl(["print", target])
    if result.returncode == 0:
        return result.stdout
    if result.returncode == 113 or "could not find service" in result.stderr.lower():
        return None
    raise AgentError("launchctl could not determine whether the agent is loaded")


def verify_registration(report, spec, path):
    if report is None:
        raise AgentError("launchd has not loaded the agent")
    if not isinstance(spec, dict) or spec.get("Label") != LABEL:
        raise AgentError("the plist must name this launch agent")
    args = spec.get("ProgramArguments", [])
    if not isinstance(args, list) or not all(isinstance(arg, str) and valid(arg) for arg in args):
        raise AgentError("the plist has unreadable program arguments")
    program = spec.get("Program", args[0] if args else None)
    if not isinstance(program, str) or not valid(program) or not os.path.isabs(program):
        raise AgentError("the plist must specify an absolute program")
    lines = report.splitlines()
    if lines and lines[0].strip().endswith(" = {"):
        lines = lines[1:]  # launchctl wraps the job fields inside its service target
    def depth(line):
        return len(line) - len(line.lstrip(" \t"))
    level = min((depth(line) for line in lines if " = " in line), default=-1)
    fields = [(i, line[level:]) for i, line in enumerate(lines) if depth(line) == level]
    def values(key):
        return [line[len(key) + 3:] for _, line in fields if line.startswith(key + " = ")]
    if values("program") != [program]:
        raise AgentError("the loaded program differs from the plist or could not be read")
    blocks = [i for i, line in fields if line == "arguments = {"]
    actual = []
    if blocks:
        end = next((i for i, line in fields if i > blocks[0] and line == "}"), None)
        if len(blocks) != 1 or end is None:
            raise AgentError("the loaded program arguments could not be read")
        rows = lines[blocks[0] + 1:end]
        if rows:
            margin = depth(rows[0])
            if margin <= level or not all(row.startswith(rows[0][:margin]) for row in rows):
                raise AgentError("the loaded program arguments could not be read")
            actual = [row[margin:] for row in rows]
    if actual != args and not (not args and actual == [program]):
        raise AgentError("the loaded program arguments differ from the plist")
    if values("path") != [str(path)]:
        raise AgentError("the loaded definition could not be verified at its plist path")
    if "StartInterval" in spec:
        expected = spec["StartInterval"]
        if type(expected) is not int or expected <= 0:
            raise AgentError("the plist must specify a positive integer StartInterval")
        intervals = values("run interval")
        seconds = re.fullmatch(r"([0-9]{1,10})(?: seconds?)?", intervals[0]) if len(intervals) == 1 else None
        if seconds is None:
            raise AgentError("the loaded StartInterval could not be read")
        if int(seconds[1]) != expected:
            raise AgentError(f"the loaded StartInterval is {seconds[1]} seconds, the plist specifies {expected}")


def action(words):
    result = _launchctl(words)
    if result.returncode:
        raise AgentError(f"launchctl {words[0]} failed (exit {result.returncode})")


def unload(target):
    """Take the loaded job out and wait until launchd lists it no more. While a run of the job is ending, launchd answers 36 (still in
    progress) or nothing in time, and removes the job a moment later: taken for a failure, that left no schedule at all."""
    try:
        code = _launchctl(["bootout", target]).returncode
    except subprocess.TimeoutExpired:
        code = 36
    if code not in (0, 3, 36, 113):  # 3 and 113: there is no such job any more
        raise AgentError(f"launchctl bootout failed (exit {code})")
    until = time.monotonic() + SETTLE
    while registered(target) is not None:
        if time.monotonic() > until:
            raise AgentError("launchd still lists the job it was asked to take out and may yet remove it: run check in a minute, and "
                             "install again if it says that launchd has not loaded the agent")
        time.sleep(0.2)


def stage_plist(path, content, purpose):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + "." + purpose + ".", delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
    return staged


def verify_or_reload_previous(path, domain, previous, current):
    target = f"{domain}/{LABEL}"
    if current is None:
        try:
            action(["bootstrap", domain, str(path)])
        except LAUNCH_ERRORS:
            current = registered(target)  # launchd can have loaded it before its reply timed out
            if current is None:
                raise
        else:
            current = registered(target)
    verify_registration(current, previous, path)


def restore_registration(path, domain, wanted, previous, recovery):
    """Recover the prior file and loaded state, including a bootstrap whose reply timed out."""
    target = f"{domain}/{LABEL}"
    if recovery is not None:
        os.replace(recovery, path)
    current = registered(target)
    if current is not None:
        try:
            verify_registration(current, wanted, path)
        except AgentError:
            if previous is not None:  # with none before it, what is loaded is this attempt, whatever launchd says of it
                verify_registration(current, previous, path)
                return  # launchd already reports the restored job
        unload(target)  # the attempted replacement actually loaded
    if previous is not None:
        verify_or_reload_previous(path, domain, previous, None)
    elif registered(target) is not None:
        raise AgentError("the previously inactive registration is still loaded")
    elif recovery is None:
        path.unlink(missing_ok=True)


def install(path, domain, wanted, preview, yes):
    content = plistlib.dumps(wanted)
    if not preview and not yes:
        raise AgentError("install requires --yes; use --dry-run to view the proposed plist")
    usable(wanted)
    print(content.decode(), end="")
    if preview:
        return
    try:
        old = path.read_bytes()
    except FileNotFoundError:
        old = None
    target = f"{domain}/{LABEL}"
    loaded = registered(target)
    previous = None
    if loaded is not None:
        if old is None:
            raise AgentError("the loaded agent has no previous plist to restore: run uninstall --yes first, then install")
        try:
            previous = plistlib.loads(old)
        except (ValueError, plistlib.InvalidFileException, ExpatError):
            raise AgentError("the previous plist could not be read for recovery") from None
        verify_registration(loaded, previous, path)
    logdir = Path(wanted["StandardOutPath"]).parent
    logdir.mkdir(parents=True, exist_ok=True, mode=0o700)
    logdir.chmod(0o700)
    path.parent.mkdir(parents=True, exist_ok=True)
    recovery = stage_plist(path, old, "previous") if old is not None else None
    try:
        if recovery is not None and recovery.read_bytes() != old:
            raise AgentError("the previous plist could not be saved correctly")
        staged = stage_plist(path, content, "new")
    except (OSError, AgentError):
        if recovery is not None:
            recovery.unlink(missing_ok=True)
        raise
    try:
        if loaded is not None:
            try:
                unload(target)
            except LAUNCH_ERRORS as failed:
                try:
                    verify_or_reload_previous(path, domain, previous, registered(target))
                except LAUNCH_ERRORS as restore:
                    raise AgentError(f"{failed}. Recovery copy at {recovery}. The previous registration could not be verified: {restore}") from None
                recovery.unlink()
                raise
        try:
            os.replace(staged, path)
            action(["bootstrap", domain, str(path)])
            verify_registration(registered(target), wanted, path)
        except LAUNCH_ERRORS as failed:
            try:
                restore_registration(path, domain, wanted, previous, recovery)
            except LAUNCH_ERRORS as restore:
                saved = recovery if recovery is not None and recovery.exists() else path
                raise AgentError(f"{failed}; inspect {saved}; previous state could not be verified: {restore}") from None
            raise
        if recovery is not None:
            recovery.unlink()
    finally:
        staged.unlink(missing_ok=True)
    name_others(path)


def check(path, domain, wanted):
    with path.open("rb") as stream:
        actual = plistlib.load(stream)
    if not isinstance(actual, dict):
        raise AgentError("the installed plist is not a dictionary")
    different = sorted(key for key in set(actual) | set(wanted) if actual.get(key) != wanted.get(key))
    for key in different:
        print(f"changed plist key: {key}")
    if different:
        raise AgentError("the installed plist differs from the current sealed schedule")
    verify_registration(registered(f"{domain}/{LABEL}"), wanted, path)
    usable(wanted)
    print(f"ok {LABEL} runs the pinned interpreter on the runtime's copy and reads the sealed config")
    name_others(path)


def uninstall(path, domain, home, yes):
    if not yes:
        raise AgentError("uninstall requires --yes")
    target = f"{domain}/{LABEL}"
    trash = home / ".Trash"
    if trash.is_symlink():
        raise AgentError("the account Trash must be its own directory")
    if registered(target) is not None:
        unload(target)
        print("took the loaded schedule out")
    if path.exists():
        trash.mkdir(mode=0o700, exist_ok=True)
        destination = trash / path.name
        if os.path.lexists(destination):
            destination = trash / f"{path.name}.{time.time_ns()}"
        path.rename(destination)
        print(f"moved {path.name} to the account Trash")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("install", "check", "uninstall"):
        command = commands.add_parser(name)
        command.add_argument("--home", type=str, help="absolute account home (default: the system account home)")
        if name != "check":
            command.add_argument("--yes", action="store_true", help="confirm changing this local schedule")
        if name == "install":
            command.add_argument("--dry-run", action="store_true", help="print the verified plist without loading or writing it")
    args = parser.parse_args(argv)
    try:
        home, runtime = locations(args.home)
        sys.path.insert(0, str(runtime / "current"))
        from synthesis import paths
        if args.home is None and paths.account_home() != home:
            raise AgentError("the runtime could not establish the system account home")
        domain = f"gui/{os.getuid()}"
        plist = home / "Library" / "LaunchAgents" / (LABEL + ".plist")
        if plist.parent.is_symlink() or plist.is_symlink() or (plist.exists() and not plist.is_file()):
            raise AgentError("the installed plist must be a regular file in the account's LaunchAgents directory")
        with home_environment(home, runtime):
            if args.command == "uninstall":
                uninstall(plist, domain, home, args.yes)
            else:
                wanted = definition(home, runtime)
                if args.command == "check":
                    check(plist, domain, wanted)
                else:
                    install(plist, domain, wanted, args.dry_run, args.yes)
    except (OSError, ValueError, RuntimeError, ImportError, plistlib.InvalidFileException, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
