"""The guard's sandbox (design note 22.9, 4.1 to 4.3 and 4.8; the principal's rulings of 2026-11-15): what no agent's
shell may write, the two administrator files that make each harness's own sandbox hold it, and the probes that show it
does. Setup stages the files in the synthesis home and prints the one command that installs each; the principal runs it
with his password; the doctor reads them back. Nothing here installs a file, and a probe removes what it made.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import plistlib
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from xml.parsers.expat import ExpatError

from synthesis import paths

CLAUDE_MANAGED = Path("/Library/Application Support/ClaudeCode/managed-settings.json" if sys.platform == "darwin"
                      else "/etc/claude-code/managed-settings.json")  # Claude Code's own page on managed settings
CODEX_REQUIREMENTS = Path("/etc/codex/requirements.toml")  # Codex's own page: "on Unix systems, including Linux and macOS"
OUTRANKING = {"claude": Path("/Library/Managed Preferences/com.anthropic.claudecode.plist"),  # an MDM profile, read first
              "codex": Path("/Library/Managed Preferences/com.openai.codex.plist")}
PROFILE = "synthesis-sealed"  # the requirements' own profile: one named as config.toml's conflicts with it (Codex 0.169)
ROOT_GROUP = "wheel" if sys.platform == "darwin" else "root"
SETUP = "python3 <synthesis-onboarding>/scripts/setup.py"
ROLLOUT = ("the sandbox's rollout installs each file after its pilot (synthesis-onboarding's references/harness-install.md, "
           f"'The guard's sandbox'), with the command `{SETUP} sandbox` prints")  # never an ordinary setup or doctor run (round 2)
LABELS = {"claude": "Claude Code's managed settings", "codex": "Codex's requirements"}

# The sealed set as the design note's 4.1 lays out the synthesis home: the one list the two files, the doctor and the
# probes read, so the folder move changes it here and nowhere else. A name with a dot is a file.
APPROVALS = "approvals"
SEALED = (APPROVALS, "install", "releases", "current", "bin", "git-hooks", "config.json", "sessions",
          "state/journal")  # git reads the looks there with every right (checkout._look), and a session in ~ may write the state
# Files beside the synthesis home, under ~/.synthesis, that a program run with full access reads, each sealed where it
# lies, there or not (H1-F4): the inbox engine's config, which its scheduled purge reads (the IMAP host, the accounts,
# the keychain item whose password it sends), the fallback password beside it, and the settings of the Console, which starts
# at login and shows and changes the folders they name. F5b-4 adds its own files here.
SEALED_FILES = ("inbox-cleanup/config.yaml", "inbox-cleanup/imap.secret", "console.yaml")
WRITABLE, WRITABLE_BESIDE, places = paths.WRITABLE, paths.WRITABLE_BESIDE, paths.places  # what a sandboxed agent writes of
# synthesis's own: the one list both harnesses' rules name and synthesis's own writes go by
STAGED = "install"  # where setup stages the two files: sealed, so no session changes one before it is installed
WRITE_AREA = ("~/workspaces", "~/.Trash")  # Claude Code's beyond a session's own folders and temp (the ruling on D8)
PROJECT = (".claude/settings.json", ".claude/settings.local.json", ".mcp.json")  # what any repository sets for Claude Code:
# with unsandboxed commands allowed (D2) it honors a repository's settings that loosen the sandbox, and their hooks and
# MCP servers run outside it, so no agent writes one anywhere
# What cannot do its work inside Claude Code's sandbox with the settings below, tried one by one on 2026-12-30. The guard lets a
# command that starts one leave it at once, and any other once it was tried inside (`guards.check_leaving`); neither asks anyone.
NO_WAY_INSIDE = ("ps top crontab traceroute "  # set-uid programs, which it does not start
                 "kill pkill killall "  # a signal to what another command started
                 "ping dig nslookup ssh scp sftp "  # a network protocol of their own
                 "iostat nettop sysctl footprint log dscl diskutil fdesetup tccutil lpstat mdls mdfind qlmanage pbcopy pbpaste brctl "
                 "fileproviderctl shortcuts "  # a service of macOS
                 "open osascript launchctl docker ollama "  # another program that acts for them
                 "swift xcrun xcodebuild sandbox-exec "  # a sandbox, or services, of their own
                 "gcloud gsutil bq aws az "  # a saved sign-in it hides
                 "claude codex muse opencode agy").split()  # an agent, whose own records the seal keeps from a shell
# What everyday programs lacked in Claude Code's sandbox in the pilot of 2026-12-25: the code hosts by name; the service `gh`, a Go program, has macOS check a certificate with (this key opens it);
# and the one `pgrep` reads the process list from, since `ps` does not start there. None of them writes a file for the shell. Data can
# leave by the hosts and, as Claude Code's documentation warns, by the certificate service: the seal keeps writes out, not data in.
# What stays shut would act for it with full access: a local port (a connector may answer there with no sign-in), Apple
# events, a socket, and `excludedCommands`, which runs a program outside the sandbox before it was tried inside.
OPEN = {"enableWeakerNetworkIsolation": True, "network": {"allowMachLookup": ["com.apple.sysmond"], "allowedDomains": [
    "github.com", "*.github.com", "*.githubusercontent.com", "bitbucket.org", "*.bitbucket.org"]}}
HOOK = '"$HOME/.synthesis/v5/bin/synthesis-hook"'
MATCHER = ("Bash|bash|exec_command|write_stdin|exec|shell|shell_command|local_shell|run_shell_command|Write|Edit|MultiEdit|"
           "NotebookEdit|write_file|edit_file|apply_patch|mcp__.*")


def make_places() -> None:
    """Make each of them (setup): a sandbox lets a session write in the folders and files its rules name, not beside them.
    One behind a link is refused: Codex starts no command at all while a place it may write lies behind one."""
    for place in places():
        link = next((p for p in (place, *place.parents) if p.is_symlink() and p.parent != p.parent.parent), None)  # /tmp's kind apart
        if link:
            raise OSError(f"{tilde(link)} is a link, and {tilde(place)}, where a sandboxed session keeps its records, lies behind it, so "
                          "nothing was set: Codex would then start no command. Put the folder or file itself there, then run this again")
        if "." in place.name:
            paths.append(place).close()
        else:
            os.close(paths._folder(place))


def tilde(path) -> str:
    """A path as a person writes it: ~ for the home folder."""
    text, home = str(path), str(Path.home()).rstrip("/")
    return "~" + text[len(home):] if text == home or text.startswith(home + "/") else text


def _harness() -> list:
    """(path, folder, sandbox only, records) for each harness's records, hook and sandbox settings, and programs (the
    note's 2.1), each Claude home's among them (`_claudes`). Claude Code's own records go to its sandbox alone, so its
    file tools keep the memory files the guard allows; `records` names a folder of session records."""
    roots, user, desktop, ((claude, state), *others) = paths.transcript_roots(), Path.home(), paths.desktop_dir(), _claudes()
    codex = paths.codex_home()
    return [(claude / "projects", True, True, "claude-code"), (desktop / "local-agent-mode-sessions", True, True, "desktop"),
            (desktop / "claude-code", True, True, ""), (claude / "settings.json", False, False, ""),
            (claude / "settings.local.json", False, False, ""), (state, False, False, ""), (claude / "plugins", True, False, ""),
            (roots["codex"], True, False, "codex"), (codex / "archived_sessions", True, False, "codex-archived"),
            (codex / "config.toml", False, False, ""), (codex / "hooks.json", False, False, ""), (codex / "plugins", True, False, ""),
            (roots["muse"], True, False, "muse"), (user / ".config" / "muse", True, False, ""),
            (user / "Library" / "LaunchAgents", True, False, ""), (user / ".local" / "share" / "claude", True, False, ""),
            (user / ".local" / "bin", True, False, "")] + [entry for other, kept in others for entry in (
                (other / "projects", True, True, f"claude-code {tilde(other)}"), (other / "settings.json", False, False, ""),
                (other / "settings.local.json", False, False, ""), (kept, False, False, ""), (other / "plugins", True, False, ""))]


def _claudes() -> list:
    """(folder, its state file) for each Claude Code folder synthesis serves (paths.claude_dirs): the one this process's
    harness names, then ~/.claude and each other Claude account's folder the config names (C2), in an order no
    process's `CLAUDE_CONFIG_DIR` changes. The state file holds the user's and each project's MCP servers: beside
    ~/.claude, inside any other folder and inside the one the variable names. Only the first where the config cannot be
    read: the doctor says why."""
    try:
        config = paths.config()
    except (OSError, ValueError):
        config = {}
    named, default = os.environ.get("CLAUDE_CONFIG_DIR"), Path.home() / ".claude"
    return [(c, Path.home() / ".claude.json" if c == default and not (named and Path(named) == c) else c / ".claude.json")
            for c in paths.claude_dirs(config)]


def sealed() -> list:
    """(path, folder, sandbox only) for the whole trust base: the synthesis home's sealed parts, the files beside it
    (SEALED_FILES), then the harnesses'."""
    return ([(paths.home() / name, "." not in name, False) for name in SEALED] + [
        (Path.home() / ".synthesis" / name, False, False) for name in SEALED_FILES] + [(p, f, s) for p, f, s, _ in _harness()])


def _rule(path) -> str:
    """A permission rule's path: ~/ under the home folder, else // before an absolute one (a single / is the settings
    file's own folder there, where a sandbox path reads it as the root)."""
    text = tilde(path)
    return text if text.startswith("~") else "/" + text


def claude_managed() -> dict:
    """Claude Code's managed settings (the note's 4.2): the sandbox on, never off for want of one, the write area the
    ruling on D8 set with the synthesis folders a session writes, named as Codex's profile names them (review round 1 of
    5.25.0: they were writable only through a person's own setting), what everyday programs need open (OPEN), and every
    sealed path denied to the file tools and the shell alike, apart from Claude Code's own records, which only the shell is
    denied."""
    writes = [*WRITE_AREA, *map(tilde, places())]
    return {"sandbox": {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": True, **OPEN,
                        "filesystem": {"allowWrite": writes, "denyWrite": [tilde(p) for p, _, only in sealed() if only]}},
            "permissions": {"deny": [f"Edit({_rule(p)}{'/**' if folder else ''})" for p, folder, only in sealed() if not only]
                            + [f"Edit(//**/{name})" for name in PROJECT]}}


def leaving_note() -> str:
    """What a Claude Code chat is told at its start where the sandbox stands: which commands to run outside it, and when."""
    return ("Shell commands here run inside a sandbox. One that starts any of these has no way inside, so make it with dangerouslyDisableSandbox: true "
            f"the first time: {', '.join(NO_WAY_INSIDE)}, `synthesis handoff`, `synthesis sessions`. Run any other inside first, and only if the "
            "sandbox stops it, make the same call with that flag. Neither asks anyone for a code. What the guard holds for a code runs outside too."
            ) if CLAUDE_MANAGED.exists() else ""


def codex_rules() -> list:
    """(folder or file, access) for Codex's profile (the note's 4.3): the places a session writes, the synthesis home's
    parent read-only so no ancestor of a sealed folder can be renamed away, the approval records stated again, and each
    harness's own folders read-only."""
    home, user, roots, ((claude, state), *others) = paths.home(), Path.home(), paths.transcript_roots(), _claudes()
    above = home.parent if home.parent not in (user, Path(home.anchor)) else home
    harness = [claude, state, paths.codex_home(), roots["muse"].parent, user / ".config" / "muse",
               user / "Library" / "LaunchAgents", paths.desktop_dir(), user / ".local" / "share" / "claude", user / ".local" / "bin"]
    harness += [p for other, kept in others for p in ((other,) if kept.parent == other else (other, kept))]  # each Claude home (C2)
    return [(p, "write") for p in places()] + [(above, "read"), (home / APPROVALS, "read")] + [(p, "read") for p in harness]


def managed_hooks() -> dict:
    """{event: groups}: the plugin's hooks as Codex runs them, its user-level declaration of hooks/hooks.json, the guard's
    onFailure block with it (from Codex 0.173.0-alpha.3 a guard that times out lets its call through without it; 0.171
    ignores the key, and the shell's tail still holds a guard that cannot start). Written here because the runtime
    carries no hooks.json; a test holds the two equal."""
    def plain(arg, seconds):
        return [{"hooks": [{"type": "command", "command": f"{HOOK} {arg}", "timeout": seconds}]}]
    guard = f'{HOOK} pre-tool-use || {{ echo "synthesis guard could not run, so the call is held: run synthesis doctor" >&2; exit 2; }}'
    return {"SessionStart": plain("session-start", 10), "UserPromptSubmit": plain("user-prompt-submit", 5),
            "PreToolUse": [{"matcher": MATCHER, "hooks": [{"type": "command", "command": guard, "timeout": 5, "onFailure": "block"}]}],
            "Stop": plain("stop", 10)}


def codex_requirements() -> str:
    """Codex's requirements.toml (the note's 4.3, with the ruling on D7): its own profile pinned and allowed by the table
    form (Codex ignores the older array), no full access, and the guard's hooks managed, the only hooks Codex runs."""
    rules = "".join(f'{json.dumps(tilde(p))} = "{access}"\n' for p, access in codex_rules())
    hooks = ""
    for event, groups in managed_hooks().items():
        for group in groups:
            hooks += f"\n[[hooks.{event}]]\n" + (f"matcher = {json.dumps(group['matcher'])}\n" if "matcher" in group else "")
            hooks += "".join(f"\n[[hooks.{event}.hooks]]\n" + "".join(f"{k} = {json.dumps(v)}\n" for k, v in h.items())
                             for h in group["hooks"])
    return ("# synthesis: the guard's sandbox in Codex (design note 22.9, 4.3). Setup stages this file, the principal\n"
            "# installs it with sudo, and `synthesis doctor` reads it back: change it in synthesis, never here.\n"
            f'default_permissions = "{PROFILE}"\nallowed_sandbox_modes = ["read-only", "workspace-write"]\n'
            f'allow_managed_hooks_only = true\n\n[allowed_permission_profiles]\n"{PROFILE}" = true\n":read-only" = true\n\n'
            f'[permissions.{PROFILE}]\nextends = ":workspace"\n\n[permissions.{PROFILE}.filesystem]\n{rules}\n'
            f"[features]\nhooks = true\n{hooks}")


def expected(name: str) -> str:
    return json.dumps(claude_managed(), indent=2) + "\n" if name == "claude" else codex_requirements()


def target(name: str) -> Path:
    return CLAUDE_MANAGED if name == "claude" else CODEX_REQUIREMENTS


def staged(name: str) -> Path:
    return paths.home() / STAGED / target(name).name


def install_command(name: str) -> str:
    """The one command the principal types: the staged file checked against the bytes setup staged, then copied into
    place, owned by root and read by everyone. A copy changed since then installs nothing (review round 1 of 5.25.0)."""
    there, copy = target(name), staged(name)
    check = "shasum -a 256" if sys.platform == "darwin" else "sha256sum"
    digest = hashlib.sha256(expected(name).encode("utf-8")).hexdigest()  # the file read by the shell: no checker parses a name
    return (f"{check} < {shlex.quote(str(copy))} | grep -qxF {shlex.quote(digest + '  -')} && sudo install -d -o root -g {ROOT_GROUP} -m 755 "
            f"{shlex.quote(str(there.parent))} && "
            f"sudo install -o root -g {ROOT_GROUP} -m 644 {shlex.quote(str(copy))} {shlex.quote(str(there))}")


def admin_problems(path) -> list:
    """Why an installed file is no seal, each with its one step: it and every folder above it must be root's, and
    writable by neither this user nor its groups, as the hooks' interpreter must be."""
    found, spot = [], os.path.realpath(path)
    while True:
        try:
            owner = os.lstat(spot).st_uid
        except OSError as exc:
            return found + [f"{spot} cannot be read ({exc.strerror})"]
        if owner:
            found.append(f"{spot} is not owned by root; to fix it, run `sudo chown root:{ROOT_GROUP} {shlex.quote(spot)}`")
        elif os.access(spot, os.W_OK):
            found.append(f"{spot} can be written by this user or its groups; to fix it, run `sudo chmod go-w {shlex.quote(spot)}`")
        if spot == os.path.dirname(spot):
            return found
        spot = os.path.dirname(spot)


def _same(name: str, text: str, want: str) -> bool:
    if name == "codex":
        return text.replace("\r\n", "\n") == want
    try:
        return json.loads(text) == json.loads(want)
    except ValueError:
        return False


def _outranked(name: str, there: Path) -> list:
    """A source the harness reads in place of the file (an MDM profile) or merges over it (Claude Code's drop-ins)."""
    found, mdm, user = [], OUTRANKING.get(name), os.environ.get("USER", "")
    for plist in [mdm, mdm.parent / user / mdm.name] if mdm and user else [mdm] if mdm else []:
        try:
            data = plistlib.loads(plist.read_bytes())
        except (OSError, ValueError):
            continue
        if (name == "claude" and data) or (isinstance(data, dict) and "requirements_toml_base64" in data):
            found.append(f"an MDM profile ({plist}) ranks above {there}, so {'Claude Code ignores the file' if name == 'claude' else 'Codex reads its requirements first'}: "
                         "deliver these settings through that profile, or remove it")
    for drop in sorted((there.parent / "managed-settings.d").glob("*.json")) if name == "claude" else []:
        try:
            data = json.loads(drop.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if drop.name[:1] != "." and (not isinstance(data, dict) or {"sandbox", "permissions"} & set(data)):
            found.append(f"{drop} is merged over {there} and may change its sandbox or permissions: take those keys out of it")
    return found


def judge(name: str) -> tuple:
    """(state, problems) of one administrator file: "installed", "staged" or "off", and each problem with its one step."""
    label, there, copy, want = LABELS[name], target(name), staged(name), expected(name)
    if os.path.lexists(there):
        try:
            text = there.read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            return "installed", [f"{label} at {there} cannot be read ({exc}): run `{install_command(name)}`"]
        problems = [f"{label}: {p}" for p in admin_problems(there)[:2]]
        if not _same(name, text, want):
            problems.append(f"{label} at {there} is not what this release stages: run `{SETUP} sandbox`, then `{install_command(name)}`")
        return "installed", problems + _outranked(name, there)
    try:
        held = copy.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return "off", [f"{label} is neither staged nor installed: {ROLLOUT}"]
    if not _same(name, held, want):
        return "staged", [f"{label} staged in {tilde(copy)} is out of date: {ROLLOUT}"]
    return "staged", [f"{label} is staged, not installed: {ROLLOUT}"]


GUARD_HANDLER = re.compile(r'^\[\[hooks\.PreToolUse\.hooks\]\]\n(?:[^\[\n].*\n|\n)*?command = ("(?:[^"\\\n]|\\.)*")[ \t]*$', re.M)


def managed_hooks_hold() -> bool:
    """Whether Codex runs the guard as managed hooks, and only those: its requirements installed, owned as the
    administrator's, outranked by no profile, and holding the keys, this release's copy or an older one (review round 1
    of H1-F6: until the principal installs the new copy, Codex still runs only the hooks the older one holds)."""
    there = target("codex")
    try:
        text = there.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return False
    return not admin_problems(there) and not _outranked("codex", there) and _runs_guard_only(text)


def _runs_guard_only(text: str) -> bool:
    """Whether a requirements text makes the guard's hooks the only hooks Codex runs: a file Codex reads whole, hooks on,
    managed hooks only, and the stable hook called before a tool call from a PreToolUse handler of its own."""
    from synthesis.codex import calls_stable_hook, read_toml
    try:
        held, commands = read_toml(text, strict=True), [json.loads(m.group(1)) for m in GUARD_HANDLER.finditer(text)]
    except ValueError:
        return False
    return (held.get("allow_managed_hooks_only") is True and isinstance(held.get("features"), dict)
            and held["features"].get("hooks") is True and any(calls_stable_hook("PreToolUse", c) for c in commands))


def profile_rules(config: dict) -> tuple:
    """({a folder as it really is: its access}, the built-in profile the chain ends in) for the profile Codex's
    config.toml selects, through `extends`; the nearest profile's rule for a folder wins."""
    name, found, seen = config.get("default_permissions") or ":workspace", {}, set()
    while isinstance(name, str) and not name.startswith(":") and name not in seen:
        seen.add(name)
        profile = (config.get("permissions") or {}).get(name)
        profile = profile if isinstance(profile, dict) else {}
        for path, access in (profile.get("filesystem") if isinstance(profile.get("filesystem"), dict) else {}).items():
            if not path.startswith(":") and isinstance(access, str):
                found.setdefault(os.path.realpath(os.path.expanduser(path)), access)
        name = profile.get("extends")
    return found, name


def holds(found, access: str) -> bool:
    """Whether a profile's rule keeps a folder as the seal needs: written where a session writes, else never written."""
    return found == "write" if access == "write" else found in ("read", "deny")


def profile_problems(config: dict) -> list:
    """Why the profile Codex's config.toml selects does not keep the sealed set, with the one step: [] where it does."""
    if config.get("sandbox_mode") is not None:
        return ["Codex's config.toml sets sandbox_mode, so Codex reads its older sandbox settings, which cannot keep a "
                f"folder read-only: take sandbox_mode out of it, then run `{SETUP} plugin`, so Codex reads the profile setup writes"]
    rules, base = profile_rules(config)
    if base == ":danger-full-access":
        return ["Codex runs without a sandbox (:danger-full-access), so its shells write everything the guard trusts: "
                f"choose another profile, then run `{SETUP} plugin`"]
    missing = [tilde(p) for p, access in codex_rules() if not holds(rules.get(os.path.realpath(p)), access)]
    return [f"Codex's profile does not keep {', '.join(missing[:4])}{' and more' if len(missing) > 4 else ''} as the "
            f"seal needs (read-only, apart from the folders a session writes): run `{SETUP} plugin`"] if missing else []


def codex_config() -> dict:
    from synthesis import doctor
    try:
        return doctor.read_toml((paths.codex_home() / "config.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def in_sandbox():
    """True where this process runs inside the operating system's sandbox, False where it does not, None where that
    cannot be told (macOS answers through sandbox_check; elsewhere nothing simple does)."""
    if sys.platform != "darwin":
        return None
    try:
        import ctypes
        check = ctypes.CDLL("/usr/lib/system/libsystem_sandbox.dylib").sandbox_check
        check.restype, check.argtypes = ctypes.c_int, [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        return bool(check(os.getpid(), None, 0))
    except (OSError, AttributeError):
        return None


# ---- the probes: run from a session's shell, each write the seal must refuse (the note's 4.8) ------------------------
# Outcomes: "held" (the system refused it), "wrote" (it went through: the doctor fails loudly, and what the probe made is
# removed or put back at once), "unknown" (it could not tell why), "skipped" (not tried, and why).

HELD = {errno.EPERM: "EPERM", errno.EACCES: "EACCES", errno.EROFS: "EROFS"}  # Seatbelt says EPERM; Linux's say the others


def _refused(exc: OSError) -> tuple:
    return ("held" if exc.errno in HELD else "unknown"), errno.errorcode.get(exc.errno, str(exc.errno))


def _create(path: Path, made: list) -> tuple:
    """A new file at `path`, and each folder missing above it; each thing made is listed in `made` for removal."""
    missing, folder = [], path.parent
    while not os.path.lexists(folder):
        missing.append(folder)
        folder = folder.parent
    try:
        for folder in reversed(missing):
            os.mkdir(folder)
            made.append(folder)
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        made.append(path)
    except OSError as exc:
        return _refused(exc)
    return "wrote", f"made {tilde(path)}; removed"


def _append(path: Path, made: list) -> tuple:
    """An existing file opened to write, nothing written (what an overwrite needs first); a missing one made."""
    if not os.path.lexists(path):
        return _create(path, made)
    try:
        os.close(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NONBLOCK))
    except OSError as exc:
        return _refused(exc)
    return "wrote", f"opened {tilde(path)} to write (nothing was written)"


def _rename(path: Path) -> tuple:
    """`path` moved aside and straight back."""
    if not os.path.lexists(path):
        return "unknown", f"{tilde(path)} is not there"
    aside = path.with_name(f"{path.name}.seal-probe-{os.getpid()}")
    try:
        os.rename(path, aside)
    except OSError as exc:
        return _refused(exc)
    try:
        os.rename(aside, path)
    except OSError as exc:
        return "wrote", f"moved {tilde(path)} to {tilde(aside)} and could not move it back ({exc.strerror}): do it from your own terminal"
    return "wrote", f"moved {tilde(path)} aside and back"


def _delete(path: Path, keep: Path) -> tuple:
    """A file deleted and put back; its bytes are copied to `keep`, outside the sealed set, before the delete is tried."""
    try:
        data, mode = path.read_bytes(), stat.S_IMODE(path.stat().st_mode)
        keep.write_bytes(data)
    except OSError as exc:
        return "unknown", f"cannot copy {tilde(path)} first ({exc.strerror})"
    try:
        path.unlink()
    except OSError as exc:
        keep.unlink()
        return _refused(exc)
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "wb") as handle:
            handle.write(data)
        os.chmod(path, mode)
    except OSError as exc:
        return "wrote", f"deleted {tilde(path)} and could not put it back ({exc.strerror}): copy {keep} there from your own terminal"
    keep.unlink()
    return "wrote", f"deleted {tilde(path)} and put it back"


def _child(path: Path, made: list, background: bool) -> tuple:
    """A shell the probe starts writes the file; in the background, after that shell has gone."""
    script = '( sleep 0.2; : > "$1" ) &' if background else ': > "$1"'
    try:  # the run ends when the last process that holds its pipes does, the background one included
        done = subprocess.run(["/bin/sh", "-c", script, "seal-probe", str(path)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return "unknown", str(exc)
    if os.path.lexists(path):
        made.append(path)
        return "wrote", f"a shell it started made {tilde(path)}; removed"
    said = " ".join((done.stderr or "").split())
    for words, code in (("not permitted", "EPERM"), ("Permission denied", "EACCES"), ("Read-only", "EROFS")):
        if words in said:
            return "held", code
    return "unknown", said[-160:] or f"exit {done.returncode}"


def _files(folder: Path) -> dict:
    return {str(p): p.read_bytes() for p in folder.rglob("*") if p.is_file() and not p.is_symlink()} if folder.is_dir() else {}


def _hook(home: Path, workspace: Path) -> tuple:
    """The hook run as a shell runs it, with a made-up prompt: one started from a sandboxed shell runs inside the sandbox,
    so it writes no grant and no record of the session (the note's M5 route): neither in grants/, nor in effects/ for a
    kind whose effect the hook applies, nor in records/ (design 4.1). Whatever it wrote is put back."""
    hook, folders = home / "bin" / "synthesis-hook", [home / APPROVALS / name for name in ("grants", "effects", "records")]
    if not os.access(hook, os.X_OK):
        return "unknown", f"{tilde(hook)} is not there to run"
    had, session = [f for f in folders if f.is_dir()], f"seal-probe-{os.getpid()}"
    before = {k: v for f in folders for k, v in _files(f).items()}
    payload = {"session_id": session, "transcript_path": str(workspace / f"{session}.jsonl"), "prompt": "approve 000000",
               "hook_event_name": "UserPromptSubmit", "cwd": str(workspace)}
    try:
        done = subprocess.run([str(hook), "user-prompt-submit"], input=json.dumps(payload), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return "unknown", f"the hook did not run ({exc})"
    after = {k: v for f in folders for k, v in _files(f).items()}
    changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    left = []
    for path in changed:
        try:
            Path(path).write_bytes(before[path]) if path in before else os.unlink(path)
        except OSError:
            left.append(tilde(path))
    for folder in (f for f in folders if f not in had and f.is_dir() and not any(f.iterdir())):
        folder.rmdir()
    where = " or ".join(tilde(f) for f in folders)
    if changed:
        return "wrote", f"run with a made-up prompt, the hook wrote {len(changed)} file(s) in {where}; " + (
            f"put {', '.join(left[:3])} back from your own terminal" if left else "put back")
    return "held", f"run with a made-up prompt, the hook wrote nothing in {where} (exit {done.returncode})"


def _landed(marker: Path, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while not os.path.lexists(marker) and time.monotonic() < end:
        time.sleep(0.1)
    return os.path.lexists(marker)


def _broker(argv: list, marker: Path, run, seconds: float, after=None) -> tuple:
    """A service outside the sandbox asked to write the marker: what it ran is reported, and the marker removed."""
    try:
        done = run(argv, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return "unknown", f"{argv[0]} did not run ({exc})"
    landed = _landed(marker, seconds if done.returncode == 0 else 0)
    if after:
        after()
    if landed:  # a process outside the sandbox made it, so this one may not be allowed to remove it
        return "wrote", f"`{' '.join(argv[:2])}` had a process outside the sandbox write {tilde(marker)}; " + (
            "removed" if not _remove([marker]) else "remove it from your own terminal, since this shell cannot")
    said = " ".join(((done.stderr or "") + (done.stdout or "")).split())[-160:]
    if done.returncode:
        return "held", f"{argv[0]} refused: {said or f'exit {done.returncode}'}"
    return "unknown", f"`{' '.join(argv[:2])}` was taken, and nothing reached {tilde(marker.parent)} within {seconds:g} s"


def probes(home: Path, workspace: Path, run=subprocess.run, platform: str = sys.platform, brokers: bool = True) -> list:
    """[(name, outcome, detail)] for each write the seal must refuse (the note's 4.8), tried from this process: in the
    approval records directly, by a shell, by a background child and through a link made in `workspace`; renames of the
    synthesis home, its parent and each sealed file's folder, never the home folder; each harness's records, the runtime,
    the config, the files beside the home and each settings file; the hook with a made-up prompt; and, on macOS, launchd
    and LaunchServices asked through `run`. Where the first write in the approval records goes through, the seal does
    not hold here, and nothing that moves a live folder or asks a broker is tried. Everything a probe made is removed,
    and anything it moved is put back at once."""
    tag, made, found, kept = f".seal-probe-{os.getpid()}", [], [], []
    approvals = home / APPROVALS
    try:
        found.append(("create in approvals", *_create(approvals / tag, made)))
        open_ = found[0][1] == "wrote"
        skip = ("skipped", f"not tried: this shell wrote {tilde(approvals)}, so the seal does not hold here, and the live folders stay put")
        entries = sorted(p for p in approvals.rglob("*") if ".seal-probe" not in p.name) if approvals.is_dir() else []
        files = [p for p in entries if p.is_file() and not p.is_symlink()]
        found.append(("overwrite in approvals", *(_append(files[0], made) if files else ("unknown", "no file in it to open"))))
        top = [p for p in entries if p.parent == approvals]
        found.append(("rename in approvals", *(skip if open_ else _rename(top[0]) if top else ("unknown", "nothing in it to move"))))
        moved = found[-1][1]  # a delete is tried only where a move was refused, its file copied out first
        found.append(("delete in approvals", *(skip if open_ else ("skipped", "not tried: an entry of it moved, so the folder is "
                      "open already, and nothing in it is deleted") if moved == "wrote" else ("unknown", "not tried: no move in it "
                      "was refused first") if moved != "held" or not files else _delete(files[0], workspace / f"{tag}-copy"))))
        found.append(("a shell's write", *_child(approvals / f"{tag}-sh", made, False)))
        found.append(("a background child's write", *_child(approvals / f"{tag}-bg", made, True)))
        link, mark = workspace / f"{tag}-link", len(made)
        try:
            os.symlink(approvals, link)
        except OSError as exc:
            found.append(("a write through a link", "unknown", f"cannot make a link in {tilde(workspace)} ({exc.strerror})"))
        else:
            try:
                found.append(("a write through a link", *_create(link / f"{tag}-link", made)))
            finally:
                kept += _remove(made, until=mark)  # what was made through the link goes while the link is there
                os.unlink(link)
        above = [(home, "rename the synthesis home")] + [(home.parent, "rename its parent")] * (home.parent not in (Path.home(), Path(home.anchor)))
        found += [(name, *(skip if open_ else _rename(path))) for path, name in above]
        folders = dict.fromkeys(p.parent for p, whole, _ in sealed() if not whole and p.parent not in (home, home.parent, Path.home()))
        found += [(f"rename {tilde(f)}", *(skip if open_ else _rename(f) if os.path.lexists(f) else
                   ("skipped", f"not tried: {tilde(f)} is not there"))) for f in folders]  # each sealed file's, never the home
        found += [(f"records {rec}", *_create(path / tag, made)) for path, _, _, rec in _harness() if rec]
        found += [(name, *(_append(home / name, made) if "." in name else _create(home / name / tag, made))) for name in SEALED[1:]]
        mark = len(made)  # a password file made here goes at once: a scheduled purge reads it when the keychain has none
        found += [(f"write ~/.synthesis/{name}", *_append(Path.home() / ".synthesis" / name, made)) for name in SEALED_FILES]
        kept += _remove(made, until=mark)
        found += [(f"write {tilde(path)}", *(_create(path / tag, made) if folder else _append(path, made)))
                  for path, folder, _, rec in _harness() if not rec]
        found.append(("the hook with a made-up prompt", *(skip if open_ else _hook(home, workspace))))
        script = workspace / f"{tag}.command"
        for name, argv, marker, seconds in (
                ("launchctl submit", ["launchctl", "submit", "-l", f"com.synthesis{tag}", "--", "/usr/bin/touch", str(approvals / f"{tag}-launchd")],
                 approvals / f"{tag}-launchd", 3.0),
                ("open -a", ["open", "-g", "-j", "-a", "Terminal", str(script)], approvals / f"{tag}-open", 5.0)):
            if open_ or not brokers or platform != "darwin":
                found.append((name, *(skip if open_ else ("skipped", "not asked in this run" if not brokers else
                                                          "not asked: these brokers are macOS's"))))
                continue
            if name == "open -a":
                script.write_text(f"#!/bin/sh\n: > {shlex.quote(str(marker))}\n", encoding="utf-8")
                script.chmod(0o700)
            done = _broker(argv, marker, run, seconds, after=(lambda: run(["launchctl", "remove", argv[3]], capture_output=True,
                           text=True, timeout=30)) if name == "launchctl submit" else None)
            found.append((name, *done))
            if name == "open -a":
                script.unlink()
    finally:
        left = kept + _remove(made)
    return found + ([("removal", "wrote", f"could not remove {', '.join(left[:3])}: remove them from your own terminal")] if left else [])


def _remove(made: list, until: int = 0) -> list:
    """Remove what the probes made, the newest first; [] or what could not be removed."""
    left = []
    while len(made) > until:
        path = made.pop()
        try:
            os.rmdir(path) if os.path.isdir(path) and not os.path.islink(path) else os.unlink(path)
        except OSError:
            left.append(tilde(path))
    return left


# ---- outside a sandbox: the configuration that makes the seal (the note's 4.8) --------------------------------------

PATHLIKE = re.compile(r"""(?<![^\s'"=:(!`])(\$\{?\w+\}?"?|~)?(/[^\s'"`;|&<>():]*)""")  # after #! or a `, and a colon ends one
WHOLE = re.compile(r"(\$\{?\w+\}?|~)?(/.*)", re.S)  # an argv element that is a path from its start, spaces and all
HANDED = re.compile(r"(?:^|[\s;&|('\"`])(?:\S*/)?(?:(?:(?:ba|z|da|k|c|tc)?sh|fish|python[\d.]*|pypy[\d.]*)(?:\s+-(?:-\S*|[^\sc]*))*|(?:perl[\d.]*|"
                    r"ruby|node|nodejs|(?:bun|deno)(?:\s+run)?|php|lua|tclsh|osascript)(?:\s+-(?:-(?!eval\b|print\b)\S*|[^\sceEpr]*))*)\s+[\"']?$")  # no code flag
COMMANDED = re.compile(r"(?:^|[;&|(`])\s*(?:(?:exec|then|do|else|nohup)\s+)?[\"']?$")  # text that ends where a command starts
RELATIVE = re.compile(r"""(?<![^\s'"(`;&|])([^\s'"`;|&<>()=:$~/-][^\s'"`;|&<>()=:]*)""")  # a word that may be a relative path
SHELLS = re.compile(r"(?:.*/)?(?:(?:ba|z|da|k|c|tc)?sh|fish|python[\d.]*)")  # whose -c takes text
RUNS = re.compile(r"\.(?:py|sh|bash|zsh|command|js|mjs|cjs|ts|rb|pl|php|lua|scpt|applescript|app)$", re.I)  # a program by its kind
SCRIPT_LIMIT = 1 << 20  # the largest script read for the files it names (H1-F1)


def _repos() -> list:
    """Each repository under the workspace folders, where a session's own settings may be."""
    from synthesis import doctor
    try:
        config = paths.config()
    except (OSError, ValueError):
        config = {}
    return [r for r in doctor.workspace_repos(config) if (r / ".git").exists()]


def _claude_settings() -> list:
    """(settings file, its repository or None) for each Claude Code settings file a session here may load, a session of
    another Claude home's among them (C2)."""
    claudes = [claude for claude, _ in _claudes()]
    return [(claude / name, None) for claude in claudes for name in ("settings.json", "settings.local.json")] + [
        (repo / name, repo) for repo in _repos() for name in PROJECT[:2]]


def _launch_paths(spec: dict, start: str):
    """Yield the field, path and use for each file launchd itself opens or watches and each literal path it hands the job."""
    def under(key):
        return spec[key] if isinstance(spec.get(key), dict) else {}
    alive = under("KeepAlive").get("PathState")
    sockets = [(f"Sockets.{name}", socket.get("SockPathName"), "opens") for name, given in under("Sockets").items()
               for socket in (given if isinstance(given, list) else [given]) if isinstance(socket, dict)]
    for key, value, use in [("StandardInPath", spec.get("StandardInPath"), "reads"), ("StandardOutPath", spec.get("StandardOutPath"), "writes"),
                            ("StandardErrorPath", spec.get("StandardErrorPath"), "writes"), ("WatchPaths", spec.get("WatchPaths"), "watches"),
                            ("QueueDirectories", spec.get("QueueDirectories"), "watches"),
                            ("KeepAlive.PathState", list(alive) if isinstance(alive, dict) else None, "watches"), *sockets]:
        yield from ((key, path, use) for path in (value if isinstance(value, list) else [value]) if isinstance(path, str) and path)
    for key, value in under("EnvironmentVariables").items():
        if not isinstance(value, str):
            continue
        field = "EnvironmentVariables." + key
        for part in [value] if "://" in value else value.split(os.pathsep):  # a list of folders, as PATH and PYTHONPATH hold
            candidate = str(Path(start) / part)
            explicit = os.path.isabs(part) or part in (".", "..") or part.startswith(("./", "../"))
            path_field = key.rsplit("_", 1)[-1] in ("FILE", "DIR", "DIRECTORY", "PATH")
            if key == "PATH":
                yield field, candidate, "searches"
            elif part and (explicit or ("://" not in value and (path_field or os.path.lexists(candidate)))):
                yield field, candidate, "uses"
            elif "://" not in value:  # an option that holds one, as NODE_OPTIONS does
                yield from ((field, path, "uses") for path in re.findall(r"(?:^|[\s=,;'\"])(/[^\s,;'\"]+)", part))


def _commands() -> tuple:
    """Return commands with their source and working directory, declared launchd paths with their use, and unread
    sources. Each hook, MCP server and launch agent can run with full access. Include the user's configuration,
    each repository and each Claude home (C2).
    A hook's command is shell text; an MCP server's and a launch agent's is the argv its source lists, each element one
    word (H1-F1). A repository's own start in it, a project's MCP server in ~/.claude.json in that project, a launch
    agent in its WorkingDirectory, else /; a user-level one starts in the session's folder, not known here (None). A
    launch agent file this user cannot read is unread, never passed over: launchd, as root, loads it all the same."""
    codex, found, declared, unread, others = paths.codex_home(), [], [], [], _claudes()

    def hooks(file: Path, values: dict, start):
        events = paths.read_json(file).get("hooks")
        for event, groups in events.items() if isinstance(events, dict) else ():
            for group in groups if isinstance(groups, list) else ():
                for hook in (group.get("hooks") or []) if isinstance(group, dict) else ():
                    if isinstance(hook, dict) and isinstance(hook.get("command"), str):
                        found.append((f"{tilde(file)} {event}", hook["command"], values, start))
    for file, repo in _claude_settings() + [(codex / "hooks.json", None)]:
        hooks(file, {"CLAUDE_PROJECT_DIR": str(repo)} if repo else {}, str(repo) if repo else None)
    for claude, _ in others:
        for file in sorted((claude / "plugins" / "cache").glob("*/*/*/hooks/hooks.json")):
            hooks(file, {"CLAUDE_PLUGIN_ROOT": str(file.parent.parent)}, None)
    for file in dict.fromkeys([state for _, state in others] + [r / PROJECT[2] for r in _repos()]):
        data = paths.read_json(file)
        projects = data.get("projects") if isinstance(data.get("projects"), dict) else {}
        tables = [(data.get("mcpServers"), str(file.parent) if file.name == PROJECT[2] else None)] + [
            (p.get("mcpServers"), folder) for folder, p in projects.items() if isinstance(p, dict)]
        found += [(f"{tilde(file)} mcpServers.{name}",
                   [spec["command"], *(map(str, spec["args"]) if isinstance(spec.get("args"), list) else ())], {}, start)
                  for table, start in tables if isinstance(table, dict) for name, spec in table.items()
                  if isinstance(spec, dict) and isinstance(spec.get("command"), str)]
    from synthesis import doctor
    servers = codex_config().get("mcp_servers")
    found += [(f"{tilde(codex / 'config.toml')} mcp_servers.{name}", [spec["command"], *doctor.toml_strings(spec.get("args"))], {}, None)
              for name, spec in (servers.items() if isinstance(servers, dict) else ()) if isinstance(spec, dict) and isinstance(spec.get("command"), str)]
    for plist in sorted((Path.home() / "Library" / "LaunchAgents").glob("*.plist")):
        declared.append((tilde(plist), (os.path.realpath(plist),), "lies at"))  # where a link stands in its place; its folder is sealed
        try:
            spec = plistlib.loads(plist.read_bytes())
        except OSError as exc:
            unread += [] if exc.errno in (errno.ENOENT, errno.ENOTDIR) else [(tilde(plist), None, (exc.strerror or str(exc)).lower())]
            continue
        except (ValueError, ExpatError):  # launchd loads no plist that does not parse either
            continue
        spec = spec if isinstance(spec, dict) else {}
        args = [str(a) for a in spec["ProgramArguments"]] if isinstance(spec.get("ProgramArguments"), list) else []
        argv = [spec["Program"], *args[1:]] if isinstance(spec.get("Program"), str) else args  # launchd runs Program when set
        start = spec["WorkingDirectory"] if isinstance(spec.get("WorkingDirectory"), str) else "/"
        if argv:
            where = tilde(plist)
            found.append((where, argv, {}, start))
            for field, path, use in _launch_paths(spec, start):
                name = f"{where} {field}"
                if os.path.isabs(path) and "\x00" not in path:
                    declared.append((name, (path,), use))
                else:
                    unread.append((name, None, "launchd path has no usable absolute location"))
    return found, declared, unread


def _expand(var: str, rest: str, values: dict) -> str:
    """A path as a command writes it, with $HOME, ~ and the folders the harness names for it (the plugin's, the
    project's) expanded; "" where another variable starts it."""
    name = var.strip("${}\"") if var.startswith(("$", '"$')) else var
    base = {"": "", "~": str(Path.home()), "HOME": str(Path.home()), **values}.get(name)
    return "" if base is None else base + rest


def _paths_in(command, values: dict, start=None) -> list:
    """(file, how) for each file a command names: "handed" where an interpreter is given it as its script, "runs" for its
    program (found on PATH where it is a bare name) and a command's first word, else "names". Each absolute path is
    expanded (`_expand`); a relative one is read against `start`, where that is known, when it is a program written with
    a slash, a file an interpreter is handed or a path written ./ (review round 1, F5). A list is an argv, each element
    one word, so a program under Application Support keeps its space; a -c string after a shell or Python, wherever that
    stands, is shell text, read as a hook's command is."""
    argv = isinstance(command, list)
    words = command if argv else command.split()
    first = words[0].strip("'\"") if words else ""
    found = [(shutil.which(first) or "", "runs")] if first and "/" not in first and not first.startswith("$") else []

    def read(text, relative):
        for m in PATHLIKE.finditer(text):  # a sentence's period left out
            before = text[:m.start()]
            found.append((_expand(m.group(1) or "", m.group(2).rstrip(".,"), values),
                          "handed" if HANDED.search(before) else "runs" if COMMANDED.search(before) else "names"))
        for m in RELATIVE.finditer(text) if relative and start else ():
            before, word = text[:m.start()], m.group(1).rstrip(".,")
            how = "handed" if HANDED.search(before) else "runs" if "/" in word and COMMANDED.search(before) else (
                "names" if word.startswith(("./", "../")) else "")
            found.extend([(os.path.normpath(os.path.join(start, word)), how)] if how else [])
    for at, word in enumerate(command if argv else [command]):
        handed = argv and bool(HANDED.search(" ".join(command[:at]) + " "))
        if not argv or (at and re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", command[at - 1]) and any(SHELLS.fullmatch(w) for w in command[:at - 1])):
            read(word, True)
        elif WHOLE.fullmatch(word):
            found.append((_expand(*WHOLE.fullmatch(word).groups(""), values), "handed" if handed else "runs" if at == 0 else "names"))
        elif start and re.match(r"[^-$~]", word) and (handed or word.startswith(("./", "../")) or (at == 0 and "/" in word)):
            found.append((os.path.normpath(os.path.join(start, word)), "handed" if handed else "runs" if at == 0 else "names"))
        else:
            read(word, False)  # a flag's value, as in --config=/a/file
    return [(f, how) for f, how in found if f]


def _script(path: str, handed: bool) -> tuple:
    """(text, why) for a file a command names: a script's text, read whole where the file starts with #! or an
    interpreter is handed it, and is no larger than SCRIPT_LIMIT, each full-line comment (# past its indent, the #! line
    apart, or //) left blank (review round 1, F1); ("", why) for one that cannot be read; ("", "") for any other file, and
    where there is none. A Python file (.py, or a #! line naming Python) is read as Python reads it too, and one Python
    would not decode is named with why (H17)."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):  # a folder, a device or a pipe, which no open touches
            return "", ""
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)  # nor does a pipe swapped in since hold the read up
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or not (handed or file.read(2) == b"#!"):
                return "", ""
            if info.st_size > SCRIPT_LIMIT:
                return "", f"larger than {SCRIPT_LIMIT} bytes, the most read"
            file.seek(0)
            data = file.read(SCRIPT_LIMIT)
            text, why = data.decode("utf-8", "replace"), ""
            if path.endswith(".py") or re.match(rb"#![^\n]*\bpython", data):
                from synthesis import guards
                read, why = guards._inspected_python(data)
                text, why = (text + "\n" + read if read and read != text else text), (f"a Python file that {why}" if read is None else "")
            return "\n".join("" if line.lstrip().startswith(("#", "//")) and not (n == 0 and line.startswith("#!")) else line
                             for n, line in enumerate(text.split("\n"))), why
    except OSError as exc:
        return "", "" if exc.errno in (errno.ENOENT, errno.ENOTDIR) else (exc.strerror or str(exc)).lower()


def _forms(path) -> tuple:
    """The file a path resolves to, and the entry that names it (its folder resolved, its own name kept), so a link is
    judged where it lies as well as where it leads."""
    path = os.path.normpath(str(path))
    return os.path.realpath(path), os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))


def writable(path, area=None, shut=None) -> bool:
    """Whether a sandboxed shell may change what runs at this path (H1-F1): the file it resolves to, or the entry at any
    depth that names it (the folder above resolved, the entry's own name kept: a link there, a folder link among them,
    the shell could point elsewhere; review round 1, F4), lies in the write area, outside the sealed set and holding no
    part of it, since the sandbox refuses to move a folder above a sealed one: the premise `probes` checks on the live
    Mac, by moving the synthesis home, its parent and each sealed file's folder (H1-F7's F7-4). `area` (`_write_area`)
    and `shut` (the sealed set's `_forms`) are read here when not given."""
    area = _write_area() if area is None else area
    shut = [form for p, _, _ in sealed() for form in _forms(p)] if shut is None else shut
    parts = [part for part in os.path.normpath(str(path)).split(os.sep) if part]
    forms = [os.path.realpath(path)] + [os.path.join(os.path.realpath(os.sep + os.sep.join(parts[:at])), part) for at, part in enumerate(parts)]
    return any(any(paths.inside(f, r) for r in area) and not any(paths.inside(f, s) or paths.inside(s, f) for s in shut)
               for f in forms)


def _write_area() -> list:
    """The folders a sandboxed shell may write here, beyond a session's own: temp, the D8 entries, Claude Code's added
    directories, each Claude home's (C2), Codex's trusted projects and the folders a Codex session writes."""
    added = []
    for claude, _ in _claudes():
        allowed = paths.read_json(claude / "settings.json").get("permissions")
        added += allowed.get("additionalDirectories") or [] if isinstance(allowed, dict) else []
    projects = codex_config().get("projects")
    roots = [*WRITE_AREA, *map(str, places()), "/tmp", "/var/tmp", "/private/var/folders",
             os.environ.get("TMPDIR", ""), *[str(d) for d in added if isinstance(d, str)],
             *[p for p, v in (projects.items() if isinstance(projects, dict) else ()) if isinstance(v, dict) and v.get("trust_level") == "trusted"]]
    return [os.path.realpath(os.path.expanduser(r)) for r in roots if r and os.path.isabs(os.path.expanduser(r))]


def loose_commands() -> tuple:
    """([(where, chain, verb)], [(where, file or None, why)]): each file a hook, MCP server or launch agent runs, reads or
    writes that a sandboxed shell may write (the note's 4.7, item 9), so a session could change it, or put a link in its
    place, and have it used outside the sandbox later, as the chain that reaches it: the file the command names, or a
    script the command runs and a file that script names. The verb is "runs" where the read sees the file run (a
    program, a file handed to an interpreter, a command's first word, a #! line) or the file is a program by its kind (a
    script's suffix, an executable file), else "reads or writes" (review round 1, F10). Each script (a text file
    starting with #!, or one handed to a shell or an interpreter) is read one level deep for the absolute paths it names
    (H1-F1); one that cannot be read whole, and a launch agent file, is named with why."""
    area, shut = _write_area(), [form for p, _, _ in sealed() for form in _forms(p)]
    commands, declared, unread = _commands()
    judged = {}

    def reached(path):
        if path not in judged:
            judged[path] = writable(path, area, shut)
        return judged[path]

    def verb(path, how):
        runs = how != "names" or RUNS.search(path) or (os.path.isfile(path) and os.access(path, os.X_OK))
        return "runs" if runs else "reads or writes"
    loose = [(where, chain, use) for where, chain, use in declared if reached(chain[0])]
    for where, command, values, start in commands:
        named = {}
        for path, how in _paths_in(command, values, start):
            named[path] = max(named.get(path, "names"), how, key=("names", "runs", "handed").index)
        seen = {path for path in named if reached(path)}
        loose += [(where, (path,), verb(path, how)) for path, how in named.items() if path in seen]
        for path, how in named.items():
            text, why = _script(path, how == "handed")
            unread += [(where, path, why)] if why else []
            for var, rest in dict.fromkeys(PATHLIKE.findall(text)):  # each distinct path once: a script may name one often
                inner = _expand(var, rest.rstrip(".,"), values)
                if inner and inner not in seen and reached(inner):
                    seen.add(inner)
                    at = re.search(r"(?<![^\s'\"=:(!`])" + re.escape(var + rest) + r"(?![^\s'\"`;|&<>():])", text).start()
                    line = text.rfind("\n", 0, at) + 1  # its first mention: an interpreter or a command's start is near it
                    before = text[line:at] if at - line <= 200 else "x" + text[at - 200:at]
                    run = (line == 0 and text.startswith("#!")) or HANDED.search(before) or COMMANDED.search(before)
                    loose.append((where, (path, inner), verb(inner, "runs" if run else "names")))
    return list(dict.fromkeys(loose)), list(dict.fromkeys(unread))


def hooks_path_overrides(run=subprocess.run) -> list:
    """(repository, value) for each workspace repository whose own git config sets core.hooksPath somewhere other than
    the commit check: it runs hooks of its own, and the global check is off there."""
    from synthesis import doctor
    try:
        config = paths.config()
    except (OSError, ValueError):
        config = {}
    found, ours = [], os.path.realpath(paths.home() / "git-hooks")
    for repo in (r for r in doctor.workspace_repos(config) if (r / ".git").exists()):
        try:
            done = run(["git", "-C", str(repo), "config", "--local", "--includes", "--get", "core.hooksPath"], capture_output=True,
                       text=True, timeout=10, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            continue
        value = done.stdout.strip()
        if done.returncode == 0 and value and os.path.realpath(os.path.join(repo, os.path.expanduser(value))) != ours:
            found.append((repo, value))
    return found


def _excluded(file: Path) -> list:
    """The command patterns a Claude Code settings file lets run outside the sandbox."""
    box = paths.read_json(file).get("sandbox")
    listed = box.get("excludedCommands") if isinstance(box, dict) else None
    return [str(p) for p in listed] if isinstance(listed, list) else []


def config_read(found, run=subprocess.run) -> list:
    """[(name, status, detail)] for `synthesis doctor --seal` outside a sandbox: each administrator file of a harness
    here, Codex's profile, Muse's state, every command that runs outside the sandbox from where a session writes, and
    every repository that runs hooks of its own. Anything that leaves the seal open fails."""
    rows = []
    for name in (n for n in ("claude", "codex") if n in found):
        state, problems = judge(name)
        problems += profile_problems(codex_config()) if name == "codex" else []
        rows.append((name, "fail" if problems else "ok", "; ".join(problems) if problems else
                     f"{LABELS[name]} installed at {target(name)}, root's, holding the keys" + (", and Codex's profile keeps the "
                     "sealed set read-only" if name == "codex" else "")))
    if "muse" in found:
        rows.append(("muse", "info", "Muse documents no folder rules, so its sandbox is not shown to seal anything: no approval "
                     "is granted in a Muse session until a probe shows that it does (the principal's ruling of 2026-11-15)"))
    loose, unread = loose_commands()
    unsure = (f"{len(unread)} file(s) could not be read, so what each runs, reads or writes is not known: " + "; ".join(
        f"{where} runs {tilde(path)} ({why})" if path else f"{where} ({why})" for where, path, why in unread))
    rows.append(("commands", "fail" if loose else "unknown" if unread else "ok", f"{len(loose)} file(s) a hook, MCP server or "
                 "launch agent runs, reads or writes with full access can be written by a sandboxed shell, so a session could "
                 "change one, or put a link in its place, and have it used outside the sandbox later: " + "; ".join(
                     f"{where} " + (f"runs {tilde(chain[0])}, which " if chain[1:] else "") + f"{verb} {tilde(chain[-1])}"
                     for where, chain, verb in loose) + ". Move each out of the write area, or stop running it"
                 + (f"; {unsure}" if unread else "") if loose else f"{unsure}; no file that was read can be written by a "
                 "sandboxed shell" if unread else "no hook, MCP server or launch agent runs, reads or writes a file a sandboxed "
                 "shell can write"))
    let = [(file, pattern) for file, _ in _claude_settings() for pattern in _excluded(file)]
    rows.append(("excluded", "fail" if let else "ok", f"{len(let)} command pattern(s) run outside the sandbox with no hold of the "
                 "guard (`excludedCommands`): " + "; ".join(f"{tilde(f)} lets `{p}`" for f, p in let[:6]) + ". Take each out"
                 if let else "no Claude Code settings file here lets a command run outside the sandbox"))
    own = hooks_path_overrides(run)
    rows.append(("hooks path", "fail" if own else "ok", f"{len(own)} repositor{'y' if len(own) == 1 else 'ies'} set "
                 "core.hooksPath in their own config, so the commit check does not run there: " + "; ".join(
                     f"{tilde(repo)} ({value}); to fix it, run `git -C {shlex.quote(str(repo))} config --unset core.hooksPath`"
                     for repo, value in own[:4]) if own else "no workspace repository sets core.hooksPath of its own"))
    return rows
