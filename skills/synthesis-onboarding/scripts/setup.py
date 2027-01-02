"""Set up synthesis on this Mac: the plugin in each harness, the runtime, Codex's settings,
and optionally a workspace's repositories or an organization's configuration.

    python3 setup.py                     # interactive: everything, asking what it cannot detect
    python3 setup.py plugin [--clients claude,codex,muse,opencode,antigravity] [--ref stable|main|vX.Y.Z]
    python3 setup.py plugin --collections writing[,engineering]   # those collections, the core and its guard; again adds
    python3 setup.py workspace [--kb URL|PATH] [--workspace NAME]   # new Mac: clone repos.yaml
    python3 setup.py org --org-repo URL [--personal-source PATH]
    python3 setup.py sandbox-pilot [--start]  # check this Claude Code profile. Only --start opens a session.
    python3 setup.py sandbox [--dry-run]  # stage the guard's two administrator files; prints the command for each
    python3 setup.py dsh [--remove] [--dry-run]   # synthesis's adapter into DeepSeek Harness, only when asked (C9)
    python3 setup.py macs --name Home [--through WORKSPACE=URL,...] [--remove]   # chats on your Macs see and message each other
    python3 setup.py codex-hooks --plugin-root PATH   # the guard's hooks declared in Codex's own hooks.json (a release's)
    python3 setup.py uninstall [--dry-run]

Every step is safe to rerun: finished work is reported, not redone. Questions go to the
terminal even when stdin is a pipe (`curl ... | sh`); with no terminal, each question
names the flag to pass instead. Nothing here approves a harness's hook trust: that stays
the person's decision in Codex's /hooks and `muse plugins approve`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
try:
    from synthesis import codex, doctor, dsh, install, paths, sandbox  # noqa: E402  (the plugin's own core: listings, CLI finder, TOML reader)
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)

PLUGIN, MARKETPLACE, SOURCE = "synthesis-skills", doctor.MARKETPLACE, "synthesisengineering/synthesis-skills"
CODEX_DOC_BYTES = 98_304
LIST_TIMEOUT = 60  # one plugin listing; Codex's whole listing, which may fetch its remote catalog, gets five times this
HOOKS_BEGIN, HOOKS_END = "# synthesis-setup:begin hooks-feature", "# synthesis-setup:end hooks-feature"
BOARD_BEGIN, BOARD_END = "# synthesis-setup:begin board-writable", "# synthesis-setup:end board-writable"
PROFILE = "synthesis"  # the Codex permissions profile setup writes: the one in use, plus the board and the outbox
OWNED_BUNDLE_ROOTS = (Path.home() / ".cache" / "synthesis" / "muse-bundle",)
NAMES = {"claude": "Claude Code", "codex": "Codex", "muse": "Muse", "opencode": "OpenCode", "antigravity": "Antigravity"}
FOLDERS = ("opencode", "antigravity")  # they load the plugin from a folder their settings name (folders.py), with no command of theirs
RESTART = ("Now quit and reopen each of these apps that you use, Claude Code, Codex, Muse, OpenCode and Antigravity (you can "
           "resume your conversation): a restart is what loads new skills and hooks.")
SEEN = {}  # {harness: {plugin: entry}} of the collections the last listing of the whole set there showed beside it (C8)
STARTER = "synthesis-skills-starter"  # the plugin directory's starter edition (C11), as its list's manifest names it
DIRECTORY_LIST = "skills/synthesis-skills-manager/assets/directory-package.json"


class SetupError(Exception):
    pass


# ---- asking the person -----------------------------------------------------------

def _terminal():
    """stdin when it is a terminal, else the controlling terminal (stdin is busy under `curl | sh`)."""
    if sys.stdin.isatty():
        return sys.stdin, False
    try:
        return open("/dev/tty", "r", encoding="utf-8"), True
    except OSError:
        return None, False


def can_ask() -> bool:
    stream, opened = _terminal()
    if opened:
        stream.close()
    return stream is not None


def ask(question: str, flag: str, default: str = "") -> str:
    stream, opened = _terminal()
    if stream is None:
        raise SetupError(f"no terminal to ask '{question}'; pass {flag}")
    print(f"{question}{f' [{default}]' if default else ''}: ", end="", flush=True)
    try:
        answer = stream.readline()
    finally:
        if opened:
            stream.close()
    if answer == "":
        raise SetupError(f"no answer; pass {flag}")
    return answer.strip() or default


def choose(question: str, options: list, flag: str) -> str:
    print(question + "".join(f"\n  {i}. {o}" for i, o in enumerate(options, 1)), flush=True)
    answer = ask(f"Choice 1-{len(options)}", flag)
    if not answer.isdigit() or not 1 <= int(answer) <= len(options):
        raise SetupError(f"choose 1-{len(options)}, or pass {flag}")
    return options[int(answer) - 1]


def confirm(question: str, flag: str, default: bool = True) -> bool:
    answer = ask(f"{question} ({'Y/n' if default else 'y/N'})", flag).lower()
    return default if not answer else answer in ("y", "yes")


def run(argv: list, timeout: float = 300, cwd=None, env=None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, cwd=cwd, env=env,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:  # 124 for a limit reached, as `timeout` exits; 127 for one that did not start
        return subprocess.CompletedProcess(argv, 124 if isinstance(exc, subprocess.TimeoutExpired) else 127, "", str(exc))


_json = doctor.json_in  # the JSON a command printed, read past any words before it


def _tail(proc) -> str:
    lines = (proc.stderr or proc.stdout or "").strip().splitlines()
    return lines[-1] if lines else f"exit {proc.returncode}"


# ---- the plugin, with each harness's own commands --------------------------------

def muse_record(binary: str):
    data = _json(run([binary, "plugins", "list", "--json"], 60).stdout)
    if not isinstance(data, dict) or not isinstance(data.get("plugins"), list):
        raise SetupError("Muse's plugin list is unreadable; refusing to guess whether synthesis is installed")
    records = [p.get("record") for p in data["plugins"] if isinstance(p, dict) and isinstance(p.get("record"), dict)]
    SEEN["muse"] = {str(r.get("id")): r for r in records if r.get("id") in collection_plugins()}
    return next((r for r in records if r.get("id") == PLUGIN), None)


def collection_plugins() -> set:
    """The collections' own plugin names, from the collections file: Muse names no marketplace for a plugin installed
    from a folder, so its records are known as the collections' by these names, never by how a name starts (review
    round 1 of C8, N4). The core's alone where the file cannot be read, so the guard is still known."""
    try:
        spec = json.loads((REPO / "skills" / "synthesis-skills-manager" / "assets" / "collections.json").read_text("utf-8"))
        return {str(entry["name"]) for entry in spec["collections"].values()} | {doctor.CORE}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {doctor.CORE}


def plugin_entry(client: str, binary: str):
    """The installed plugin's entry (enabled or not), None when absent. Unreadable listings raise. What the same
    listings show of the collections is kept in SEEN, for the guard runs once in a harness (C8)."""
    if client == "muse":
        return muse_record(binary)
    if client in FOLDERS:
        import folders
        return folders.MODULES[client].installed()
    # Codex is asked for the plugin's own marketplace first: its whole listing fetches the remote catalog again when
    # its copy is old (52 s on 2026-11-13), and an update, which is every release, need not wait on that. What the
    # marketplace does not show, and a build that does not know the option, are asked of the whole listing, with
    # time for the fetch: absent is said only from there, and a copy installed from another marketplace is found.
    codex_home, SEEN[client] = paths.codex_home(), {}
    asks = [(doctor.LISTINGS[client], LIST_TIMEOUT)] + ([(doctor.CODEX_WHOLE, 5 * LIST_TIMEOUT)] if client == "codex" else [])
    for ask, limit in asks:
        proc = run([binary, *ask], limit)
        if proc.returncode == 124:  # a listing past its limit says nothing, and the next one is not started after it
            raise SetupError(f"{client}: `{' '.join(ask)}` did not answer within {limit:g} s; refusing to guess whether synthesis is installed")
        data = _json(proc.stdout)
        found = {} if data is None else doctor.claude_entries(data) if client == "claude" else doctor.codex_entries(data, codex_home)
        SEEN[client].update({name: e for name, e in found.items() if name != PLUGIN})
        entry = found.get(PLUGIN)
        if entry:
            return entry
    if data is None:  # some builds print text; never crash on it, never take it for "absent"
        raise SetupError(f"{client} printed no plugin list ({_tail(proc)}); refusing to guess whether synthesis is installed")
    return None


def configured_ref(client: str):
    """The git ref the harness's synthesis marketplace tracks, or None when unknown: Claude Code's in the folder it is
    run with, which CLAUDE_CONFIG_DIR names for another Claude account's seat (C2)."""
    try:
        if client == "claude":
            known = json.loads((Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "plugins" / "known_marketplaces.json").read_text())
            source = (known.get(MARKETPLACE) or {}).get("source") or {}
            return source.get("ref") if source.get("repo") == SOURCE else None
        config = doctor.read_toml((paths.codex_home() / "config.toml").read_text(encoding="utf-8"))
        return ((config.get("marketplaces") or {}).get(MARKETPLACE) or {}).get("ref")
    except (OSError, ValueError, AttributeError):
        return None


def _add_marketplace(client: str, binary: str, ref: str) -> list:
    if client == "claude":
        return [binary, "plugin", "marketplace", "add", f"{SOURCE}@{ref}"]
    return [binary, "plugin", "marketplace", "add", SOURCE, "--ref", ref, "--json"]


def _release_pin(ref) -> tuple:
    """A version tag selects one release. A channel name or an unreadable ref supplies no version."""
    return install.version_tuple(ref[1:]) if isinstance(ref, str) and ref.startswith("v") else ()


def check_codex_pin(ref: str, collections: bool) -> None:
    """Stop before changing the shared runtime when the effective Codex ref selects the old hook layout."""
    requested = "" if collections else ref  # a collections install keeps a whole plugin it finds on its existing ref
    target = requested or configured_ref("codex")
    version = _release_pin(target)
    if version and version < (5, 41, 0):  # v5.41.0 first declared no plugin hooks in .codex-plugin/plugin.json
        binary = doctor.find_client("codex")
        if binary and (requested or plugin_entry("codex", binary)):  # a new whole install with no explicit ref selects stable
            raise SetupError(f"Codex marketplace pin {target} predates v5.41.0, the first release with the hook layout "
                             "this setup requires. Setup stopped before changing the runtime, plugin or guard. To follow "
                             "current releases, pass `plugin --clients codex --ref stable --dry-run` to your onboarding "
                             "command (from a source checkout: `sh onboard.sh plugin --clients codex --ref stable --dry-run`). "
                             "Review the preview, then remove --dry-run to apply it.")


def install_plugin(client: str, binary: str, ref: str = "", source: Path = REPO, dry_run: bool = False, at: str = "HEAD", chosen=None) -> str:
    """Install or update the plugin. Without an explicit ref an existing marketplace keeps its
    ref, so an update never downgrades an install that follows a newer channel. Muse and the apps in FOLDERS take their
    copy from `source` as it stands `at` a commit, and the latter with the `chosen` collections alone, where any are."""
    if client == "muse":
        return install_muse(binary, source, at, dry_run)
    if client in FOLDERS:
        import folders
        return folders.install(client, binary, source, at, dry_run, chosen)
    SEEN.pop(client, None)  # what this listing shows, never an earlier one's
    entry, current = plugin_entry(client, binary), configured_ref(client)
    target = ref or (current if entry else "stable")
    if not entry:
        no_second_guard(client)
    plugin = f"{PLUGIN}@{MARKETPLACE}"
    if client == "codex" and entry and entry.get("id") not in ("", None, plugin):
        raise SetupError(f"codex: {PLUGIN} is installed from another marketplace ({entry['id']}), and nothing was added beside it. "
                         f"Remove that copy (`codex plugin remove {entry['id']}`) and run this again, or keep it and update it there")
    verb = "install" if client == "claude" else "add"
    if entry and (not ref or ref == current):
        # Codex installs from its marketplace snapshot: without the upgrade first, `add`
        # reinstalls the previous release while reporting success.
        steps = ([[binary, "plugin", "marketplace", "update", MARKETPLACE], [binary, "plugin", "update", plugin]]
                 if client == "claude" else
                 [[binary, "plugin", "marketplace", "upgrade", MARKETPLACE, "--json"], [binary, "plugin", "add", plugin]])
        action = "updated"
    else:
        steps = [_add_marketplace(client, binary, ref or "stable"), [binary, "plugin", verb, plugin]]
        if current and ref and current != ref:  # the marketplace is on another ref: remove, then add on this one
            steps.insert(0, [binary, "plugin", "marketplace", "remove", MARKETPLACE])
        action = "installed" if not entry else f"moved to {ref}"
    if dry_run:
        return f"{client}: would run " + "; ".join(" ".join(s[1:]) for s in steps)
    for step in steps:
        proc = run(step)
        if proc.returncode and "already" in (proc.stdout + proc.stderr).lower() and "marketplace" in step:
            run([binary, "plugin", "marketplace", "remove", MARKETPLACE])  # added earlier on another ref
            proc = run(step)
        if proc.returncode and not ("already" in (proc.stdout + proc.stderr).lower() and step[2] == verb):
            raise SetupError(f"{client}: `{' '.join(step[1:])}` failed: {_tail(proc)}")
    entry = plugin_entry(client, binary)
    if not entry:
        raise SetupError(f"{client}: the plugin list does not show {PLUGIN} after install")
    if client == "codex" and _release_pin(target):
        if entry.get("version") != target[1:]:
            raise SetupError(f"codex: the marketplace selected {target}, but Codex lists {PLUGIN} version "
                             f"{entry.get('version') or 'unknown'} after installation. Check the marketplace upgrade before "
                             "rerunning setup. The existing hook declaration was kept.")
        if entry.get("path"):
            manifest = paths.read_json(Path(entry["path"]) / ".codex-plugin" / "plugin.json")
            if manifest.get("name") != PLUGIN or manifest.get("version") != target[1:]:
                raise SetupError(f"codex: the installed manifest does not identify {PLUGIN} {target[1:]} as the "
                                 f"marketplace requested. Check the plugin installation for {target} and run setup again. "
                                 "The existing hook declaration was kept.")
    state = "" if entry.get("enabled") else " but disabled: enable it in the harness's plugin settings"
    return f"{client}: {action} {PLUGIN} {entry.get('version', '')}{state}"


def no_second_guard(client: str) -> None:
    """Refuse the whole set where the harness's listing just showed the collections' core, whose hooks are the guard's
    too: both would run every hook, and a call both copies judge is held even once approved (C8)."""
    if doctor.CORE in SEEN.get(client, {}):
        held = sorted(name[len(PLUGIN) + 1:] for name in SEEN[client] if name != doctor.CORE)
        raise SetupError(f"{client}: {doctor.CORE}, the guard of the synthesis collections, is installed here, and the whole "
                         "set beside it would run every hook twice, so nothing was installed: update the collections with "
                         f"`setup.py plugin --collections {','.join(held) or 'core'}`, or remove them first")


def held_skills(collections, source: Path = REPO) -> set:
    """The skills an install from this source holds: every one for the whole set (None), or the core's and those of
    the collections named."""
    build = collections_builder()
    spec, names = build.read_spec(source), set()
    waiting, keep = spec.get("awaiting_room") or {}, None if collections is None else {spec["core"], *collections}
    for page in (source / "skills").glob("*/SKILL.md"):
        name = page.parent.name
        homes = build.category(page.read_text("utf-8", "replace")) + ([waiting[name]] if name in waiting else [])
        if keep is None or keep & set(homes):
            names.add(name)
    return names


def starter_replaced(binary: str, held: set, dry_run: bool = False) -> list:
    """The plugin directory's starter edition holds only skills synthesis carries, so beside them each loads twice
    (C11). Codex is asked only when its cache holds a copy, and the whole listing decides: a copy is removed when synthesis
    holds every skill in it, and kept otherwise, with the skills that keep it and the way to replace it."""
    home = paths.codex_home()
    if not any((home / "plugins" / "cache").glob(f"*/{STARTER}/*")):
        return []
    listing = _parsed(binary, doctor.CODEX_WHOLE, 5 * LIST_TIMEOUT)
    if listing is None:
        raise SetupError(f"codex: `{' '.join(doctor.CODEX_WHOLE)}` printed no plugin list, so whether the starter edition is "
                         "installed beside synthesis is unknown")
    items = [item for item in listing.get("installed") or [] if isinstance(item, dict)]
    if any(str(item.get("name") or str(item.get("pluginId", "")).split("@")[0]) == PLUGIN for item in items):
        held = held | {page.parent.name for page in (REPO / "skills").glob("*/SKILL.md")}  # the whole set holds them all
    lines = []
    for item in items:
        plugin_id = str(item.get("pluginId") or "")
        if plugin_id.split("@")[0] != STARTER:
            continue
        folder = home / "plugins" / "cache" / plugin_id.partition("@")[2] / STARTER / str(item.get("version") or "-")
        skills = {page.parent.name for page in folder.glob("skills/*/SKILL.md")} or set(starter_skills())
        rest, twice = sorted(skills - held), len(skills & held)
        if rest:
            lines.append(f"codex: the starter edition ({plugin_id}) stays: {_listed(rest)} {'is' if len(rest) == 1 else 'are'} "
                         f"in no collection installed here, and its other {twice} skills now load twice; add the collections "
                         f"that hold the rest with --collections, or remove it: `codex plugin remove {plugin_id}`")
        elif dry_run:
            lines.append(f"codex: would remove the starter edition ({plugin_id}): synthesis holds all {twice} of its skills")
        else:
            proc = run([binary, "plugin", "remove", plugin_id])
            if proc.returncode:
                raise SetupError(f"codex: `plugin remove {plugin_id}` failed: {_tail(proc)}; until it is removed, "
                                 f"{twice} skills load twice")
            lines.append(f"codex: removed the starter edition ({plugin_id}): synthesis holds all {twice} of its skills, "
                         "which beside it would load twice")
    return lines


def starter_skills() -> list:
    """The starter edition's skills as this source lists them, for a copy whose folder Codex does not show."""
    try:
        return list(json.loads((REPO / DIRECTORY_LIST).read_text("utf-8"))["skills"])
    except (OSError, ValueError, KeyError, TypeError):
        return []


def export_tree(source: Path, dest: Path, ref: str = "HEAD") -> None:
    """Replace dest with the tree at `ref` (a working copy when source is not a git checkout)."""
    staging = dest.with_name(f".{dest.name}.{os.getpid()}")
    shutil.rmtree(staging, ignore_errors=True)
    if (source / ".git").exists():
        archive = subprocess.run(["git", "-C", str(source), "archive", "--format=tar", ref], capture_output=True)
        if archive.returncode:
            raise SetupError(f"cannot export {ref}: {archive.stderr.decode(errors='replace').strip()}")
        import io
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            for member in tar.getmembers():
                if member.name.startswith("/") or ".." in Path(member.name).parts or member.issym() or member.islnk():
                    raise SetupError(f"unsafe path in the release archive: {member.name}")
            tar.extractall(staging, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    else:
        shutil.copytree(source, staging, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    old = dest.with_name(f".{dest.name}.old.{os.getpid()}")
    if dest.exists():
        os.rename(dest, old)
    os.rename(staging, dest)
    shutil.rmtree(old, ignore_errors=True)


def muse_trust(binary: str, name: str) -> str:
    """Read Muse's decision after installation. Never request trust on an incomplete inspection."""
    proc = run([binary, "plugins", "inspect", name, "--json"], LIST_TIMEOUT)
    report = _json(proc.stdout) if not proc.returncode else None
    unknown = "Muse hook trust unverified. Run `synthesis doctor` on this Mac before relying on the hooks."
    if not isinstance(report, dict) or report.get("valid") is not True:
        return unknown
    record = report.get("record")
    if not isinstance(record, dict) or record.get("id") != name or record.get("enabled") is not True:
        return unknown
    check = doctor.check_muse_approval(report)
    if doctor.waits_on_person(check):
        return (f"Review each pending hook in Muse under `/plugins` > Installed > {name} > Runtime. "
                f"`muse plugins approve {name}` grants all current capabilities at once. "
                "Start a new Muse session after approval.")
    return check.detail if check.status == "ok" and report.get("active") is True else unknown


def install_muse(binary: str, source: Path, ref: str = "HEAD", dry_run: bool = False) -> str:
    """Muse installs from a local bundle and records its absolute path; later runs refresh the
    bundle in place and use `update`, because a second `install` from another path is refused."""
    help_text = run([binary, "plugins", "--help"], 30).stdout
    if not all(re.search(rf"(?m)^\s+{verb}\b", help_text) for verb in ("list", "install", "update")):
        raise SetupError("muse: this build's `plugins` command lacks list, install or update; update Muse first")
    SEEN.pop("muse", None)  # what this listing shows, never an earlier one's
    record, ours = muse_record(binary), [install._home() / "muse-bundle"] + list(OWNED_BUNDLE_ROOTS)
    if not record:
        no_second_guard("muse")
    bundle = Path(str((record.get("source") or {}).get("path") or "")) if record else ours[0]
    if record and not bundle.is_absolute():
        raise SetupError(f"muse: the recorded bundle path {bundle} is not absolute; remove the plugin and rerun")
    if record and not any(bundle == r or r in bundle.parents for r in ours):
        raise SetupError(f"muse: {PLUGIN} is installed from {bundle}, which setup does not own; "
                         f"remove it with `muse plugins remove {PLUGIN}` and rerun")
    step = [binary, "plugins", "update", PLUGIN, "--json"] if record else \
        [binary, "plugins", "install", str(bundle), "--json"]
    if dry_run:
        return f"muse: would refresh {bundle} and run {' '.join(step[1:])}"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    export_tree(source, bundle, ref)
    proc = run(step)
    if proc.returncode:
        raise SetupError(f"muse: `{' '.join(step[1:])}` failed: {_tail(proc)}")
    return f"muse: {'updated' if record else 'installed'} {PLUGIN} from {bundle}. {muse_trust(binary, PLUGIN)}"


# ---- Codex settings: only the keys setup owns, after a backup ----------------------

def _top_level_end(lines: list) -> int:
    return next((i for i, line in enumerate(lines) if re.match(r"^\s*\[", line)), len(lines))


def _key_line(lines: list, table: str, key: str):
    """The line setting `key` in [table], under its header or as a dotted key before any header, or None."""
    current = ""
    for i, line in enumerate(lines):
        header = re.match(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$", line)
        if header:
            current = header.group(1).strip()
        elif (current == table and re.match(rf"^\s*{key}\s*=", line)) or (
                not current and re.match(rf"^\s*{table}\.{key}\s*=", line)):
            return i
    return None


def codex_overlay(text: str, seal: bool = False) -> tuple:
    """(new text, notes). Hooks on unless the person set them off; instruction bytes at least
    98,304; CLAUDE.md as a fallback instruction name when the key is absent; the synthesis board and outbox,
    and no other synthesis folder, writable from Codex's sandbox (5.1.18); in the profile Codex reads, what the guard
    trusts read-only to its shells (the guard's sandbox, design note 22.9, 4.3), only with `seal`, which `setup.py sandbox`
    passes: whether Codex runs its hooks inside its sandbox is what that step tests first. Nothing else changes."""
    config, lines, notes, add_top = doctor.read_toml(text), text.splitlines(), [], []
    limit = config.get("project_doc_max_bytes")
    if isinstance(limit, int) and not isinstance(limit, bool) and limit < CODEX_DOC_BYTES:
        top = _top_level_end(lines)
        lines[:top] = [f"project_doc_max_bytes = {CODEX_DOC_BYTES}" if re.match(r"^\s*project_doc_max_bytes\s*=", line)
                       else line for line in lines[:top]]
        notes.append(f"raised project_doc_max_bytes from {limit:,} to {CODEX_DOC_BYTES:,}")
    elif limit is None:
        add_top.append(f"project_doc_max_bytes = {CODEX_DOC_BYTES}")
        notes.append(f"set project_doc_max_bytes = {CODEX_DOC_BYTES:,}")
    fallbacks = config.get("project_doc_fallback_filenames")
    if fallbacks is None:
        add_top.append('project_doc_fallback_filenames = ["CLAUDE.md"]')
        notes.append("set project_doc_fallback_filenames to CLAUDE.md")
    elif "CLAUDE.md" not in str(fallbacks):
        notes.append("project_doc_fallback_filenames lacks CLAUDE.md (left as you set it)")
    if add_top:
        top = _top_level_end(lines)
        lines[top:top] = add_top + ([""] if top < len(lines) else [])
    hooks = (config.get("features") or {}).get("hooks")
    if hooks is False:
        notes.append("kept [features] hooks = false, so no synthesis guard runs in Codex")
    elif hooks is not True:
        start = next((i for i, line in enumerate(lines) if line.strip() == "[features]"), None)
        if start is None:
            lines += ["", HOOKS_BEGIN, "[features]", "hooks = true", HOOKS_END]
        else:
            end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\s*\[", lines[i])), len(lines))
            lines[end:end] = [HOOKS_BEGIN, "hooks = true", HOOKS_END]
        notes.append("enabled [features] hooks")
    for what, folder, so in (("board", str(paths.board()), "claim files and post"),
                             ("outbox", str(paths.outbox()), "stage a file they attach")):
        found, unsandboxed = doctor.codex_write_roots(config)
        if not unsandboxed and not any(paths.inside(os.path.realpath(folder), os.path.realpath(os.path.expanduser(r)))
                                       for r in found):
            edited = (_legacy_grant if config.get("sandbox_mode") is not None else _profile_grant)(lines, config, folder)
            notes.append(f"let Codex's sandbox write the synthesis {what} ({folder}), so its sessions can {so}"
                         if edited else f"Codex's sandbox settings are written in a form setup does not edit: grant {folder}")
            config = doctor.read_toml("\n".join(lines))  # the next folder joins what this one wrote
    if config.get("sandbox_mode") is None and not doctor.codex_write_roots(config)[1]:  # the older settings have no read
        notes += _seal(lines, config, seal)                                              # rule: the doctor names them
    return "\n".join(lines).strip("\n") + "\n", notes


def _seal(lines: list, config: dict, reads: bool = True) -> list:
    """The guard's sandbox in the profile Codex reads: each folder of sandbox.codex_rules with its access, the read-only
    ones only with `reads` (setup.py sandbox's step). A rule of the person's own for one of them is named and left."""
    have, added, theirs = sandbox.profile_rules(config)[0], [], []
    for folder, access in [(f, a) for f, a in sandbox.codex_rules() if reads or a == "write"]:
        found = have.get(os.path.realpath(folder))
        if found is None:
            if not _profile_grant(lines, config, str(folder), access):
                return [f"Codex's sandbox settings are written in a form setup does not edit: keep {sandbox.tilde(folder)} and "
                        "the rest of what the guard trusts read-only there yourself"]
            added.append((folder, access))
            config = doctor.read_toml("\n".join(lines))
        elif not sandbox.holds(found, access):
            theirs.append(f"your profile gives {sandbox.tilde(folder)} \"{found}\" where the guard's sandbox needs \"{access}\": "
                          "change that rule, then run this again")
    said = [f"made {', '.join(sandbox.tilde(f) for f, a in added if a == 'read')} read-only to Codex's sandbox"] * any(
        a == "read" for _, a in added) + [f"let it write {', '.join(sandbox.tilde(f) for f, a in added if a == 'write')}"] * any(
        a == "write" for _, a in added)
    sealing = any(a == "read" for _, a in added)
    return ([" and ".join(said) + (", so no Codex shell changes what the guard trusts" if sealing else
                                   ", where a Codex session keeps its own records and files the requests the principal answers")
            ] if said else []) + theirs


def _profile_grant(lines: list, config: dict, folder: str, access: str = "write") -> bool:
    """Codex's permission profiles (0.166): the person's own default profile gains the folder; a built-in or no
    choice is replaced by PROFILE, which extends it with the folder, so nothing else changes."""
    chosen = config.get("default_permissions")
    name = chosen if isinstance(chosen, str) and not chosen.startswith(":") else PROFILE
    profile, header = (config.get("permissions") or {}).get(name), f"[permissions.{name}.filesystem]"
    at = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if at is None and profile is not None and (not isinstance(profile, dict) or "filesystem" in profile):
        return False  # written inline or as dotted keys
    rule = f'{json.dumps(folder)} = "{access}"'
    if at is not None:
        lines[at + 1:at + 1] = [rule]
    elif profile is None:
        base = chosen if isinstance(chosen, str) and chosen.startswith(":") else ":workspace"
        lines += ["", BOARD_BEGIN, f"[permissions.{name}]", f'extends = "{base}"', header, rule, BOARD_END]
    else:
        lines += ["", BOARD_BEGIN, header, rule, BOARD_END]
    if name != chosen:
        line = f'default_permissions = "{name}"  # synthesis setup: {chosen or ":workspace"} plus the folders its sessions write'
        at = _key_line(lines, "", "default_permissions")
        if at is None:
            top = _top_level_end(lines)
            while top and lines[top - 1].lstrip().startswith("#"):  # above the comments that open the first table
                top -= 1
            lines[top:top] = [line, ""]
        else:
            lines[at] = line
    return True


def _legacy_grant(lines: list, config: dict, folder: str) -> bool:
    """The older [sandbox_workspace_write] writable_roots, which Codex reads instead while `sandbox_mode` is set."""
    table, entry = config.get("sandbox_workspace_write"), json.dumps(folder)  # a TOML basic string
    if table is not None and not isinstance(table, dict):
        return False
    at = _key_line(lines, "sandbox_workspace_write", "writable_roots")
    header = next((i for i, line in enumerate(lines) if line.strip() == "[sandbox_workspace_write]"), None)
    if at is not None:
        lines[at] = re.sub(r"=\s*\[", f"= [{entry}, ", lines[at], count=1)
    elif header is not None:
        lines[header + 1:header + 1] = [BOARD_BEGIN, f"writable_roots = [{entry}]", BOARD_END]
    elif table is not None:  # the table exists only as dotted keys at the top
        top = _top_level_end(lines)
        lines[top:top] = [f"sandbox_workspace_write.writable_roots = [{entry}]"]
    else:
        lines += ["", BOARD_BEGIN, "[sandbox_workspace_write]", f"writable_roots = [{entry}]", BOARD_END]
    return True


_UNREAD = object()  # _replace's `expected` when the caller read nothing to hold the file to


def _replace(path: Path, text, backup: str, expected=_UNREAD):
    """Write a harness's file whole, or remove it for None, after copying the old one to the synthesis backups as
    `backup`.<time>; returns that copy, None for a new file. A symlink is written through to its target, the file keeps
    its mode (a new one is 0600: config.toml holds connector tokens), and no temporary file outlives a failure. With
    `expected` (the text read before the edit, None for no file), a file changed since is left as it is and refused:
    Codex may have recorded an approval meanwhile (review round 1 of 5.21.0)."""
    target = Path(os.path.realpath(path))
    if expected is not _UNREAD and (target.read_bytes().decode("utf-8") if target.exists() else None) != expected:
        raise SetupError(f"{path} changed while setup was editing it, so it was left as it is: run this again")
    copy = install._home() / "backups" / f"{backup}.{time.strftime('%Y%m%dT%H%M%S')}" if target.exists() else None
    if copy:
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, copy)
    if text is None:
        target.unlink()
        return copy
    mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else 0o600
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    tmp.unlink(missing_ok=True)
    try:
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.chmod(tmp, mode)  # what the umask took off
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return copy


def _restore(path: Path, copy) -> None:
    """Put back a file `_replace` wrote: from its backup copy, or gone where it was new."""
    target = Path(os.path.realpath(path))
    if copy:
        shutil.copy2(copy, target)
    else:
        target.unlink(missing_ok=True)


def _write_all(writes: list, then=None, what: str = "codex hooks") -> None:
    """Make each (path, text or None, backup name, text read before) in order, then call `then`. When any of it fails,
    every file written is put back and SetupError raised, so no stop midway leaves the files half changed (review round
    1 of 5.21.0)."""
    done = []
    try:
        for path, text, backup, expected in writes:
            done.append((path, _replace(path, text, backup, expected)))
        if then:
            then()
    except (OSError, SetupError) as exc:
        for path, copy in reversed(done):
            _restore(path, copy)
        raise SetupError(f"{what}: {exc}; each file setup had written was put back") from None


def _toml_problem(text: str) -> str:
    """Why Codex would refuse this config.toml, or '': the strict reader, and Python's own tomllib where it has one
    (3.11+, the whole grammar; Apple's 3.9 has only the strict reader)."""
    try:
        doctor.read_toml(text, strict=True)
        import tomllib
        tomllib.loads(text)
    except ImportError:
        return ""
    except ValueError as exc:
        return str(exc)
    return ""


DONE = {"raised": "raise", "set": "set", "kept": "keep", "enabled": "enable", "let": "let", "made": "make"}


def _tense(note: str, dry_run: bool) -> str:
    """A note of codex_overlay's in the run's tense: what was done, or for a dry run what would be done, its first verb in
    the base form; a note that is no action as it is (review round 1 of H1-F6, F6: "would enabled", "would made")."""
    verb, _, rest = note.partition(" ")
    return f"would {DONE[verb]} {rest}" if dry_run and verb in DONE else note


def configure_codex(dry_run: bool = False, seal: bool = False) -> list:
    return _codex_config(lambda text: codex_overlay(text, seal), dry_run)


def _codex_config(edit, dry_run: bool) -> list:
    """Codex's config.toml as `edit` makes it, which gives the new text and its notes for the present one."""
    path = paths.codex_home() / "config.toml"
    raw = path.read_bytes().decode("utf-8") if path.exists() else None
    text = (raw or "").replace("\r\n", "\n")
    problem = _toml_problem(text)
    if problem:  # nothing written into a file Codex cannot read (review round 1 of 5.21.0)
        raise SetupError(f"codex config: {path} does not parse ({problem}), so it was left as it is")
    new, notes = edit(text)
    if not dry_run:
        _places_made("codex config")  # Codex's sandbox may write inside each, never create it
    if new == (text if text.endswith("\n") else text + "\n") or dry_run:
        return [f"codex config: {_tense(n, dry_run)}" for n in notes] or ["codex config: already set"]
    backup = _replace(path, new, "codex-config.toml", raw)
    return [f"codex config: {n}" for n in notes + ([f"backed up the previous file to {backup}"] if backup else [])]


def _places_made(step: str) -> None:
    try:
        sandbox.make_places()
    except OSError as exc:
        raise SetupError(f"{step}: {exc}") from None


def codex_places(dry_run: bool = False) -> list:
    """A release's part in Codex's sandbox: where setup let it write the board, it may write each place a session of this
    release keeps its own records in, or they are refused until someone runs setup again (H1). Nothing else of the config
    changes, and one that names no board is the person's own, and is left. A place behind a link is said and nothing is
    granted, which the doctor names too: the release's hooks are declared all the same."""
    found, unsandboxed = doctor.codex_write_roots(sandbox.codex_config())
    if unsandboxed or not any(paths.inside(str(paths.board()), r) for r in found):
        return []

    def granted(text: str) -> tuple:
        lines, config = text.splitlines(), doctor.read_toml(text)
        notes = _seal(lines, config, False) if config.get("sandbox_mode") is None else []
        return "\n".join(lines).strip("\n") + "\n", notes
    try:
        return _codex_config(granted, dry_run)
    except SetupError as exc:
        return [str(exc)]


# ---- the guard's hooks in Codex's own hooks file, the only copy Codex runs (A47) -------------------------------------
# Codex ties its approval of a plugin's hooks to the plugin's files, so after every release it ran none of the plugin's
# hooks until the person approved them again. The plugin's Codex manifest declares no hooks (`"hooks": {}`), so Codex
# loads none of the plugin's, and setup declares the four in Codex's own hooks.json, beside config.toml, for every
# Codex install: Codex trusts a hook declared there by its declaration alone, and all four run one stable path, so one
# approval lasts through every release that leaves the declaration, and how Codex hashes it, as they are. What that
# gives up is Codex's second look at a hook whose code changed, which protects someone installing another's plugin.


def _hashes(event: str, groups: list, version: str = "") -> list:
    """Codex's trust hash of each hook in these groups, as the Codex of `version` computes it, or, where that is not
    known, as Codex computes it on each side of the release that began to hash onFailure (A54): a change that keeps
    every one keeps Codex's approval."""
    return [doctor.codex_hook_hash(event, group.get("matcher"), hook, hashed_as) for hashed_as in (
        [version] if version else [doctor.BEFORE_ON_FAILURE, doctor.ON_FAILURE_FROM]) for group in groups
        for hook in group.get("hooks") or []]


def _codex_state(text: str, config_file: Path) -> dict:
    """The hook state config.toml holds, for setup to edit. SetupError for a file Codex would refuse, and for state held
    as an inline table (`hooks = {...}`, `state = {...}`), which setup does not edit."""
    problem = _toml_problem(text)
    if problem:
        raise SetupError(f"codex hooks: {config_file} does not parse ({problem})")
    hooks = doctor.read_toml(text, strict=True).get("hooks", {})
    state = hooks.get("state", {}) if isinstance(hooks, dict) else None
    if not isinstance(state, dict):
        raise SetupError(f"codex hooks: {config_file} holds Codex's hook state as an inline table (`hooks = {{...}}` or "
                         "`state = {...}`), a form setup does not edit")
    return state


OLD_SWITCH_MARK = "# synthesis-setup: codex-user-hooks"  # the mark 5.40.0 wrote on its own lines


def _without_plugin_state(text: str, *, marked_only: bool = False) -> tuple:
    """(config.toml's text without what it keeps for the plugin's own copies of the hooks, the keys taken out): each
    `[hooks.state."<whole set's or core's id>:hooks/hooks.json:<event>:<group>:<hook>"]` table with its keys and the blank
    lines in it (an older setup's marked switches among them), and each line that sets such a key's state otherwise (a
    dotted key, or a key under [hooks] or [hooks.state]). A comment stays where it was, and a multi-line value is read
    past, never taken for a header. On uninstall only the earlier installer's marked false switches and its then-empty
    marked headers go. Lines end at line feeds alone, so each keeps its own ending."""
    lines, gone, keys = text.split("\n"), set(), set()
    table, owned, value, owning = [], False, None, False
    marked_headers, kept_headers = {}, set()

    def ours(path) -> bool:
        return path is not None and len(path) >= 3 and path[:2] == ["hooks", "state"] and path[2].startswith(doctor.PLUGIN_COPIES)
    for i, line in enumerate(lines):
        if value is not None:  # the rest of a multi-line value goes with the line that opened it
            value += "\n" + line
            gone |= {i} if owning else set()
            value = None if codex._closed(value) else value
            continue
        stripped = line.rstrip("\r").strip()
        if stripped.startswith("#") or not stripped and (marked_only or i == len(lines) - 1 or not owned):
            continue  # a comment, a blank line outside the copies' tables, and the end of the file stay
        if not stripped:
            gone.add(i)
            continue
        if stripped.startswith("["):
            body = stripped[2:] if stripped.startswith("[[") else stripped[1:]
            end = codex._find(body, "]")
            table = None if stripped.startswith("[[") else codex._key_parts(body[:end]) if end >= 0 else []
            owned = ours(table)
            if marked_only:
                if owned and len(table) == 3 and body[end + 1:].strip() == OLD_SWITCH_MARK:
                    marked_headers[table[2]] = i
            elif owned:
                gone.add(i)
                keys.add(table[2])
            continue
        eq = codex._find(stripped, "=")
        path = table + codex._key_parts(stripped[:eq]) if eq > 0 and table is not None else None
        raw = stripped[eq + 1:].strip() if eq > 0 else ""
        owning = owned or ours(path)
        if marked_only:
            flag, _, comment = raw.partition("#")
            owning = (owned and len(table) == 3 and path == table + ["enabled"]
                      and flag.strip() == "false" and "#" + comment == OLD_SWITCH_MARK)
            if owned and not owning:
                kept_headers.add(table[2])
        if owning:
            gone.add(i)
            keys.add(table[2] if owned else path[2])
        value = raw if eq > 0 and not codex._closed(raw) else None
    gone.update(marked_headers[k] for k in keys if k in marked_headers and k not in kept_headers)
    kept = [line for i, line in enumerate(lines) if i not in gone]
    if not marked_only and gone and kept[-2:] == ["", ""] and lines[-2:] != ["", ""]:
        kept.pop()  # the blank line that stood before a table that ended the file
    return "\n".join(kept), sorted(keys)


def _text_of(path: Path):
    """A file's text as written, or None where there is none to read."""
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, ValueError):
        return None


def _pruned(value):
    """A parsed config with every table that holds nothing taken out, at any depth."""
    if not isinstance(value, dict):
        return value
    return {key: inner for key, inner in ((key, _pruned(inner)) for key, inner in value.items()) if inner != {}}


def _plugin_state_out(text: str, config_file: Path, *, marked_only: bool = False) -> tuple:
    """(config.toml's text with synthesis's state for the plugin's copies taken out, the keys taken), read back before
    anything is written: refused, changing nothing, where the edit would leave a file Codex refuses or change anything
    else (review round 1 of 5.21.0: what setup composes is checked before it reaches Codex)."""
    new, keys = _without_plugin_state(text, marked_only=marked_only)
    if new == text:
        return text, []
    problem = _toml_problem(new)
    expected = json.loads(json.dumps(doctor.read_toml(text, strict=True)))
    state = (expected.get("hooks") or {}).get("state") or {}
    for key in keys:
        if marked_only:
            state[key].pop("enabled")
        else:
            state.pop(key, None)
    if problem or _pruned(doctor.read_toml(new, strict=True)) != _pruned(expected):
        raise SetupError(f"codex hooks: setup could not take synthesis's entries for the plugin's copies out of {config_file} "
                         f"without changing anything else ({problem or 'another value would change'})")
    return new, keys


def runtime_runs() -> bool:
    """Whether the stable hook every declaration runs is in place, a file this user can run: an installed runtime's."""
    hook = Path(doctor.STABLE_HOOK.replace("$HOME", str(Path.home())))
    return hook.is_file() and os.access(hook, os.X_OK)


def _copies_out(home: Path, dry_run: bool = False) -> list:
    """Take out of config.toml what synthesis keeps there for the plugin's own copies of the hooks, and move the
    fingerprint Codex pinned for them to the backups: what nothing reads once Codex loads none of the plugin's hooks
    (A47). It comes after the declaration, which stands whatever happens here (review round 1 of A47, S3): a config.toml
    setup cannot read, or cannot edit without changing anything else, is left as it is, a write that fails puts back what
    it wrote, and a note says which; its reason stays in setup's record for the doctor to name until a cleanup goes
    through (review round 2 of A47)."""
    config_file, would, why, notes = home / "config.toml", "would " if dry_run else "", "", []
    try:
        text = config_file.read_bytes().decode("utf-8") if config_file.exists() else None
        _codex_state(text or "", config_file)
        config, taken = _plugin_state_out(text or "", config_file)
    except (OSError, ValueError) as exc:  # a file setup cannot read as text
        why = f"setup cannot read {config_file} ({exc})"
    except SetupError as exc:
        why = str(exc)[len("codex hooks: "):]
    if not why:
        pinned = [(path, pin) for path, pin in ((path, _text_of(path)) for path in dict.fromkeys(
            codex.codex_trust_baseline(place, plugin) for place in (home, Path(os.path.realpath(home)))
            for plugin in doctor.PLUGIN_IDS)) if pin is not None]
        notes = [f"codex hooks: {would}take {len(taken)} of synthesis's entries for the plugin's own copies of its "
                 f"hooks out of {config_file}: Codex loads none of the plugin's hooks, so nothing reads them"] if taken else []
        notes += [f"codex hooks: {would}move the fingerprint Codex pinned for the plugin's copies ({path}) to the "
                  "backups" for path, _ in pinned]
        try:
            _write_all([] if dry_run else ([(config_file, config, "codex-config.toml", text)] if taken else []) + [
                (path, None, f"codex-hook-trust-{path.name[:12]}", content) for path, content in pinned])
        except SetupError as exc:
            why = str(exc)[len("codex hooks: "):]
    records, key = paths.read_json(paths.codex_hooks_record()), doctor.codex_hooks_key(home)
    if not dry_run and key in records and records[key].get("cleanup", "") != why:
        records[key] = {k: v for k, v in {**records[key], "cleanup": why}.items() if k != "cleanup" or why}
        try:
            paths.write_json(paths.codex_hooks_record(), records)
        except OSError:
            pass  # the note below says it all the same; the doctor then names the next run as what clears them
    return [f"codex hooks: {why}, so setup left {config_file} as it is, with what synthesis kept there for the "
            f"plugin's old copies, which nothing reads; the declaration in {home / 'hooks.json'} stands"] if why else notes


def _codex_hook_file(file: Path) -> tuple:
    """Read the person's current hook declarations, including when a preview cannot know the incoming plugin."""
    try:
        raw = file.read_bytes().decode("utf-8") if file.exists() else None  # keep the original line endings
        data = json.loads(raw) if raw is not None else {"hooks": {}}
        problem = doctor.codex_hooks_problem(data)
    except ValueError as exc:
        data, problem = None, str(exc)
    if problem:
        raise SetupError(f"codex hooks: Codex would not read {file} ({problem}), so nothing was changed")
    return raw, data


def codex_hooks(plugin_root, dry_run: bool = False, version: str = "", cleanup: bool = True) -> list:
    """Declare the guard's four hooks in Codex's own hooks.json as the plugin at `plugin_root` declares them, or keep a
    declaration made earlier in step with it; then take out of config.toml what synthesis keeps there for the plugin's
    own copies, which Codex no longer loads (A47), and move aside the fingerprint Codex pinned for them (_copies_out).
    Setup knows its own groups by its record (paths.codex_hooks_record). A declaration of the person's that runs as the
    plugin's is kept as written and not doubled; one of theirs that does not is kept as written with setup's beside it,
    named. Nothing else of the person's, and no approval Codex holds for a user-level hook, is changed. A hooks.json Codex
    would not read, a plugin whose Codex manifest still loads its copies (review round 1 of A47, S2: a marketplace pinned
    to an earlier release keeps one; declaring beside them would run each twice) and the runtime missing (its stable hook
    is what each declaration runs) each stop it before anything is written, and a write of the declaration that fails
    puts it back. What the cleanup cannot do leaves the declaration standing, and a note says so (S3); `cleanup` False
    leaves it to a later run. `version` is the Codex's own, by which it hashes a declaration (A54); '' where it is not
    known."""
    home = paths.codex_home()
    file, key = home / "hooks.json", doctor.codex_hooks_key(home)
    raw, data = _codex_hook_file(file)
    wanted = doctor.codex_user_declaration(paths.read_json(Path(plugin_root) / "hooks" / "hooks.json"))
    if not wanted:
        raise SetupError(f"codex hooks: {plugin_root} has no hooks/hooks.json to declare, so nothing was changed")
    manifest = paths.read_json(Path(plugin_root) / ".codex-plugin" / "plugin.json")
    if manifest.get("hooks") != {}:  # a caller naming a folder, including codex-hooks --dry-run, knows the manifest to check
        name = manifest.get("name") or PLUGIN
        ref, market = (configured_ref("codex"), MARKETPLACE) if name == PLUGIN else (None, doctor.COLLECTIONS)
        raise SetupError(f"codex hooks: the plugin Codex holds ({name} {manifest.get('version') or 'of no version'}, "
                         f"in {plugin_root}) still has Codex load its own copies of the guard's hooks (its "
                         ".codex-plugin/plugin.json does not declare `\"hooks\": {}`), and declaring them in hooks.json "
                         "too would run each twice, so nothing was changed and config.toml keeps what synthesis kept "
                         "there for those copies. " + (
                             f"Codex's synthesis marketplace is pinned to {ref}: run this again with --ref stable to "
                             "move it to a release whose plugin declares none" if _release_pin(ref) or re.fullmatch(r"[0-9a-f]{40}", str(ref or ""))
                             else "That plugin predates this release: once its marketplace serves this release, "
                             f"`codex plugin marketplace upgrade {market}` and `codex plugin add {name}@{market}` bring "
                             "it current; then run this again"))
    hook = Path(doctor.STABLE_HOOK.replace("$HOME", str(Path.home())))  # the path the declaration runs, as sh finds it
    if not dry_run and not runtime_runs():  # R2-2 of 5.21.0: it would hold every call
        raise SetupError(f"codex hooks: the synthesis runtime is not installed yet ({hook} is missing), and a declaration "
                         "that runs it would hold every guarded call in Codex; install it first: nothing was changed")
    records = paths.read_json(paths.codex_hooks_record())
    record = records.get(key) or {}
    recorded, events, before = record.get("groups") or {}, data.setdefault("hooks", {}), json.dumps(data)
    done, dropped, kept, short, twice, same, changed, wrote = [], [], [], [], [], [], [], {}
    for event in dict.fromkeys([*wanted, *recorded]):
        current = events.get(event, [])
        mine = [i for i, group in enumerate(current) if group in recorded.get(event, [])]
        own = [g for i, g in enumerate(current) if i not in mine and any(doctor.calls_stable_hook(event, h.get("command"))
                                                                           for h in g.get("hooks", []))]
        if event in wanted and own and not mine and doctor.codex_covers(own, wanted[event]):
            kept.append(event)  # the person's own runs as the plugin's: kept as written, not declared twice
            continue
        (twice if mine else short).extend([event] if event in wanted and own else [])
        if [current[i] for i in mine] != wanted.get(event, []):
            rest = [group for i, group in enumerate(current) if i not in mine]
            at = mine[0] if mine else len(rest)  # where setup's own stood, so the keys of the person's after it hold
            events[event] = rest[:at] + wanted.get(event, []) + rest[at:]
            (dropped if not wanted.get(event) else done if not mine else same if _hashes(
                event, [current[i] for i in mine], version) == _hashes(event, wanted[event], version) else changed).append(event)
            if not events[event]:
                del events[event]
        if event in wanted:
            wrote[event] = wanted[event]
    after = {**records, key: {"groups": wrote, "created": record.get("created", raw is None)}} if wrote else {
        k: v for k, v in records.items() if k != key}
    would = "would " if dry_run else ""
    held = ("where the guard runs twice, a call both copies judge is held even once approved, since one spends the approval "
            "and the other asks again")  # R2-8 of 5.21.0: in Codex a hold from either stops the call
    notes = [f"codex hooks: {would}declare {', '.join(done)} in {file}; approve them once in Codex's Settings > Hooks (/hooks "
             "in its terminal), and Codex asks again only when a release changes one or an upgrade changes how it hashes "
             "one"] if done else []
    notes += [f"codex hooks: {would}take {', '.join(dropped)} out of {file}: the plugin no longer declares it"] if dropped else []
    notes += [f"codex hooks: {', '.join(kept)} already declared in {file} by you, kept as written"] if kept else []
    notes += [f"codex hooks: your own {', '.join(short)} in {file} does not run as the plugin's (the same group and "
              f"command), so setup {would}declare its own beside it; {held}: edit yours to match it or remove it, then run "
              "this again"] if short else []
    notes += [f"codex hooks: {', '.join(twice)} declared in {file} by setup and by you, so each runs twice once both are "
              f"approved; {held}: remove yours, then run this again"] if twice else []
    notes += [f"codex hooks: {would}bring {', '.join(changed)} in {file} in step with the plugin; Codex hashes the change, so "
              "approve them once again in its Settings > Hooks"] if changed else []
    notes += [f"codex hooks: {would}bring {', '.join(same)} in {file} in step with the plugin; Codex hashes them as before, so "
              "an approval it holds for them stays"] if same else []
    out = json.dumps(data, indent=2, ensure_ascii=False) + "\n"  # a CRLF file stays CRLF (R2-9 of 5.21.0)
    writes = [(file, out.replace("\n", "\r\n") if "\r\n" in (raw or "") else out, "codex-hooks.json", raw)] if json.dumps(
        data) != before else []
    if not dry_run:  # the declaration on its own, then the cleanup, which never takes it back (S3)
        _write_all(writes, (lambda: paths.write_json(paths.codex_hooks_record(), after)) if after != records else None)
    return (notes + (_copies_out(home, dry_run) if cleanup else [])) or [f"codex hooks: already declared in {file}"]


def remove_codex_hooks(dry_run: bool = False) -> list:
    """Take out of Codex's own hooks.json the groups setup declared there (its record), and the file where setup made it
    and nothing else is left in it. Also take out the earlier installer's marked switches in config.toml. The person's own
    hooks, settings and approvals stay."""
    home = paths.codex_home()
    file, key = home / "hooks.json", doctor.codex_hooks_key(home)
    records = paths.read_json(paths.codex_hooks_record())
    record = records.get(key)
    config = home / "config.toml"
    text = _text_of(config)
    writes, notes = [], []
    if text is None and config.exists():
        raise SetupError(f"codex hooks: setup cannot read {config} to check for its earlier switches")
    if text and OLD_SWITCH_MARK in text:
        _codex_state(text, config)
        updated, switches = _plugin_state_out(text, config, marked_only=True)
        if switches:
            writes.append((config, updated, "codex-config.toml", text))
            notes.append(f"codex hooks: {'would remove' if dry_run else 'removed'} {len(switches)} marked installer switches from {config}")
    if not record:
        if writes and not dry_run:
            _write_all(writes)
        return ["codex hooks: none declared by setup"] + notes
    raw = file.read_bytes().decode("utf-8") if file.exists() else None
    try:
        data = json.loads(raw) if raw is not None else {"hooks": {}}
        problem = doctor.codex_hooks_problem(data)
    except ValueError as exc:
        data, problem = None, str(exc)
    if problem:
        raise SetupError(f"codex hooks: Codex would not read {file} ({problem}), so nothing was changed")
    events, done = data.setdefault("hooks", {}), []
    for event, groups in (record.get("groups") or {}).items():
        rest = [group for group in events.get(event, []) if group not in groups]
        if len(rest) != len(events.get(event, [])):
            done.append(event)
            events[event] = rest
            if not rest:
                del events[event]
    gone = data == {"hooks": {}} and record.get("created") and raw is not None and not file.is_symlink()
    out = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if done:
        writes.append((file, None if gone else out.replace("\n", "\r\n") if "\r\n" in raw else out, "codex-hooks.json", raw))
    if not dry_run:
        _write_all(writes, lambda: paths.write_json(paths.codex_hooks_record(), {k: v for k, v in records.items() if k != key}))
    would = "would " if dry_run else ""
    return [f"codex hooks: {would}take {', '.join(done)} out of {file}" + (", the file setup made with them" if gone else "")
            if done else f"codex hooks: {file} holds none of setup's declarations now; {would}forget its record of them"] + notes


def configure_claude(dry_run: bool = False) -> list:
    """Claude Code deletes a transcript idle past `cleanupPeriodDays`, 30 when unset; unset becomes 3,650 so the
    record outlives every export interval. A value the person set is theirs and stays."""
    path = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        return [f"claude settings: {path} does not parse, so it was left as it is"]
    if "cleanupPeriodDays" in data or dry_run:
        return [f"claude settings: transcripts kept {data['cleanupPeriodDays']} days, as set" if "cleanupPeriodDays" in data
                else "claude settings: would keep transcripts 3,650 days instead of Claude Code's 30"]
    _replace(path, json.dumps({**data, "cleanupPeriodDays": 3650}, indent=2) + "\n", "claude-settings.json")
    return ["claude settings: transcripts kept 3,650 days instead of Claude Code's 30"]


# ---- collections: the skills a person picks, the core and the guard (ruling C8, 2026-11-20) ------------------------
# "Someone may want only the synthesis writing skills. However, core/shared skills and guards required by the writing
# skills should also be installed. It should also make it easy for the user to add other synthesis skills collections
# later." Setup builds the five collections from this checkout with the skills manager's build, the folders a release
# publishes as the collections branch, the core carrying the whole set's guard: its hooks and the runtime they run. It
# installs the core and the collections picked in each harness with the harness's own commands, from that folder of its
# own, the core first, so a harness whose core does not install gets no collection. The choice is recorded: a later run
# keeps it, and --collections adds to it.

def collections_builder():
    """The skills manager's build of the five collections (build_collections.py), from this checkout."""
    scripts = str(REPO / "skills" / "synthesis-skills-manager" / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import build_collections
    return build_collections


def collections_folder() -> Path:
    """The collections setup built: the marketplace each harness installs them from, setup's own to replace. It is inside
    the sealed install folder, since Claude Code reads the core's hooks there in place: the guard refuses a file tool's
    write there, and the guard's sandbox denies it, as for the whole set's copy (review round 1 of C8, B2)."""
    return paths.install_dir() / "collections"


def collections_record() -> Path:
    return paths.install_dir() / "collections.json"


def _listed(names: list) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def chosen_collections(asked: str, spec: dict) -> list:
    """The collections --collections names, in the collections file's order; SetupError naming every collection when a
    name is none of them, or no name is given, before anything changes."""
    names = collections_builder().order(spec)
    picked = [name.strip() for name in asked.split(",") if name.strip()]
    unknown = [name for name in picked if name not in names]
    if unknown or not picked:
        said = f"no collection is named {', '.join(unknown)}" if unknown else "--collections names no collection"
        raise SetupError(f"{said}; the collections are {_listed(names)}")
    return [name for name in names if name in picked]


def recorded_collections(spec: dict) -> list:
    """The collections chosen before, in the collections file's order; [] where none were."""
    kept = paths.read_json(collections_record()).get("collections") or []
    return [name for name in collections_builder().order(spec) if name in kept]


def collections_wanted(asked: str, command: str) -> tuple:
    """(the collections file, the collections to install, in its order) for a plugin run: those --collections names and
    those chosen before, or those chosen before alone, since an install keeps its shape; () for the whole set, which
    stays the default. SetupError for a name that is no collection, or for --collections with another command."""
    if asked and command not in ("all", "plugin"):
        raise SetupError(f"--collections goes with setup.py plugin or the full install, not {command}")
    if command not in ("all", "plugin") or not (asked or collections_record().exists()):
        return ()
    build = collections_builder()
    try:
        spec = build.read_spec(REPO)
    except build.Unreadable as exc:
        raise SetupError(f"collections: their file cannot be read ({exc})") from None
    chosen = set(chosen_collections(asked, spec) if asked else []) | set(recorded_collections(spec))
    return (spec, [name for name in build.order(spec) if name in chosen]) if chosen else ()


def built_collections(spec: dict) -> tuple:
    """({path: bytes}, {path: git's mode}, version) of the five collections, built in memory from the files this
    checkout's git tracks and checked; SetupError for a build that fails its check, or whose core does not carry the
    guard, so nothing is installed from it."""
    build = collections_builder()
    if not (REPO / ".git").exists():
        raise SetupError(f"collections: they are built from the files git tracks in a checkout of synthesis-skills, and "
                         f"{REPO} is not one, so none was installed")
    try:
        files, modes = build.build(REPO)
        found = build.verify(REPO, files)
    except build.Unreadable as exc:
        raise SetupError(f"collections: they cannot be built ({exc}), so none was installed") from None
    if found:
        raise SetupError(f"collections: they fail {len(found)} check{'s' * (len(found) > 1)}, so none was installed: "
                         + "; ".join(found[:4]))
    missing = unguarded(files, spec["core"])
    if missing:
        raise SetupError(f"collections: the core this checkout builds carries no guard ({missing}), so no collection was "
                         "installed")
    return files, modes, json.loads(files[f"{spec['core']}/.codex-plugin/plugin.json"])["version"]


def unguarded(files: dict, core: str) -> str:
    """What of the guard the built core lacks, '' when it carries it all: Claude Code's and Codex's hooks.json, the hooks
    its Muse manifest registers and the scripts they run, and the runtime's hook entry."""
    hooks = (json.loads(files.get(f"{core}/.muse-plugin/plugin.json", b"{}")).get("capabilities") or {}).get("hooks")
    scripts = [part for hook in hooks or [] for part in hook.get("command") or [] if part.startswith(".muse-plugin/")]
    return next((f"{core}/{path} is missing" for path in ["hooks/hooks.json", *scripts, "synthesis/hook.py"]
                 if f"{core}/{path}" not in files), "" if hooks else f"{core}/.muse-plugin/plugin.json registers no hooks")


def place_collections(built: tuple, spec: dict, dry_run: bool = False) -> list:
    """Write the built collections into setup's folder, whole or not at all: staged beside it, then swapped in. A folder
    that already holds exactly these files is left as it is."""
    files, modes, version = built
    folder = collections_folder()
    said = (f"the {len(spec['collections'])} collections, version {version}, in {folder}; the core carries the guard: the "
            "whole set's hooks and the runtime they run")
    on_disk = {path.relative_to(folder).as_posix(): path for path in folder.rglob("*") if path.is_file()} if folder.is_dir() else {}
    if set(on_disk) == set(files) and all(on_disk[path].read_bytes() == data for path, data in files.items()):
        return [f"collections: current, {said}"]
    if dry_run:
        return [f"collections: would build {said}"]
    folder.parent.mkdir(parents=True, exist_ok=True)
    staging, old = folder.with_name(f".{folder.name}.{os.getpid()}"), folder.with_name(f".{folder.name}.old.{os.getpid()}")
    shutil.rmtree(staging, ignore_errors=True)
    try:
        for path, data in files.items():
            (staging / path).parent.mkdir(parents=True, exist_ok=True)
            (staging / path).write_bytes(data)
            (staging / path).chmod(0o755 if modes.get(path) == "100755" else 0o644)
        if folder.exists():
            os.rename(folder, old)
        try:
            os.rename(staging, folder)
        except OSError:
            if old.exists() and not os.path.lexists(folder):
                os.rename(old, folder)  # the folder each harness reads stays as it was
            raise
        shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return [f"collections: built {said}"]


def _parsed(binary: str, ask: list, limit: float):
    """A listing's JSON, None for one that prints none; SetupError for one that does not answer in time."""
    proc = run([binary, *ask], limit)
    if proc.returncode == 124:
        raise SetupError(f"`{' '.join(ask)}` did not answer within {limit:g} s; refusing to guess what is installed")
    return _json(proc.stdout)


def holdings(client: str, binary: str) -> tuple:
    """(the whole set's entry or None, {plugin: entry} of each collection installed from the collections' marketplace) in
    one harness; unreadable listings raise. Codex is asked for the whole set's marketplace and the collections', never
    the whole listing, unless neither shows the guard: absent is said only from there, where a fork's copy shows too."""
    if client != "codex":
        whole = plugin_entry(client, binary)
        return whole, dict(SEEN.get(client, {}))
    home = paths.codex_home()
    mine, theirs = _parsed(binary, doctor.LISTINGS["codex"], LIST_TIMEOUT), _parsed(binary, doctor.CORE_LISTINGS["codex"], LIST_TIMEOUT)
    whole, held = doctor.codex_entry(mine, home), doctor.codex_entries(theirs, home, whole=False)
    if mine is None or theirs is None or not whole and doctor.CORE not in held:
        every = _parsed(binary, doctor.CODEX_WHOLE, 5 * LIST_TIMEOUT)
        if every is None:
            raise SetupError("codex printed no plugin list; refusing to guess what is installed")
        whole, held = doctor.codex_entry(every, home), doctor.codex_entries(every, home, whole=False)
    return whole, held


def _marketplace(client: str, binary: str, market: str, folder: Path) -> tuple:
    """(the steps that put the collections' marketplace on setup's folder, whether it was elsewhere before): an update
    where it is there already, else an add, after removing one of that name from another source."""
    listed = _parsed(binary, ["plugin", "marketplace", "list", "--json"], LIST_TIMEOUT)
    markets = listed if client == "claude" else (listed or {}).get("marketplaces") if isinstance(listed, dict) else None
    if not isinstance(markets, list):
        raise SetupError(f"{client}: its marketplace list is unreadable; refusing to guess where {market} comes from")
    ours = next((m for m in markets if isinstance(m, dict) and m.get("name") == market), None) or {}
    source = ours.get("path") or ours.get("root") or (ours.get("marketplaceSource") or {}).get("source") or ""
    if ours and os.path.realpath(str(source)) == os.path.realpath(folder):
        return ([[binary, "plugin", "marketplace", "update", market]] if client == "claude" else []), False
    return ([[binary, "plugin", "marketplace", "remove", market]] if ours else []) + [
        [binary, "plugin", "marketplace", "add", str(folder), *(["--json"] if client == "codex" else [])]], bool(ours)


def install_collections(client: str, binary: str, spec: dict, chosen: list, version: str, dry_run: bool = False) -> list:
    """The core and the collections chosen in one harness, with its own commands, from setup's folder: the core first,
    so a harness whose core does not install gets no collection. Collections it holds already stay, and are brought up
    to the folder (Claude Code reads a folder marketplace's plugin in place; Codex copies one at each add; Muse records
    each bundle's folder and is updated from it). A harness that holds the whole set has every collection: it is
    updated as the whole set; one with the whole set and the core both is refused, and so is a core installed but
    disabled, before anything is installed beside a guard that does not run (review round 1 of C8, B4)."""
    entries, folder, market = spec["collections"], collections_folder(), spec["marketplace"]["name"]
    core = entries[spec["core"]]["name"]
    whole, held = holdings(client, binary)
    if whole and held:
        raise SetupError(f"{client}: holds the whole set, {PLUGIN}, and {', '.join(sorted(held))} too, so every hook runs "
                         "twice there: remove the collections or the whole set, then run this again")
    if whole:
        remove = {"claude": f"claude plugin uninstall {PLUGIN}@{MARKETPLACE} --yes", "codex": f"codex plugin remove {whole.get('id') or PLUGIN}",
                  "muse": f"muse plugins remove {PLUGIN}"}[client]
        return [install_plugin(client, binary, dry_run=dry_run),
                f"{client}: holds the whole set, {PLUGIN}, which has every collection and the guard, so --collections added "
                f"nothing here; to keep only the collections, remove it (`{remove}`) and run this again"]
    if (held.get(core) or {}).get("enabled") is False:
        raise SetupError(off(client, core, market, "so its hooks, the guard, do not run there, and no collection was added "
                                                   "beside it"))
    dirs = {entries[name]["name"]: name for name in collections_builder().order(spec)}
    wanted = [plugin for plugin, name in dirs.items() if plugin == core or name in chosen or plugin in held]
    if client == "muse":
        steps, moved = _muse_collection_steps(binary, wanted, held, dirs, folder, core), False
    else:
        steps, moved = _marketplace(client, binary, market, folder)
        for plugin in wanted:
            there = str((held.get(plugin) or {}).get("path") or "")
            if client == "codex" or moved or plugin not in held:  # Codex copies a local marketplace's plugin at each add
                steps.append([binary, "plugin", "install" if client == "claude" else "add", f"{plugin}@{market}"])
            elif os.path.realpath(there) != os.path.realpath(folder / dirs[plugin]):  # a copy, not read in place
                steps.append([binary, "plugin", "update", f"{plugin}@{market}"])
    if dry_run:
        return [f"{client}: would run " + "; ".join(" ".join(step[1:]) for step in steps)]
    for step in steps:
        proc = run(step)
        if proc.returncode:
            alone = any(part.startswith(core) or part == str(folder / dirs[core]) for part in step[2:])
            raise SetupError(f"{client}: `{' '.join(step[1:])}` failed: {_tail(proc)}" + (
                "; no collection was installed without it" if alone else ""))
    after = holdings(client, binary)[1]
    if core not in after:
        raise SetupError(f"{client}: the plugin list does not show {core} after install, so the guard is not in place")
    if after[core].get("enabled") is False:
        raise SetupError(off(client, core, market, "after install, so its hooks, the guard, do not run there"))
    groups = (("installed", [p for p in wanted if moved or p not in held]),
              ("updated", [p for p in wanted if not moved and p in held and held[p].get("version") != version]),
              ("current", [p for p in wanted if not moved and p in held and held[p].get("version") == version]))
    down = [p for p in wanted if p in after and after[p].get("enabled") is False]
    return [f"{client}: " + "; ".join(f"{verb} {', '.join(group)}" for verb, group in groups if group) + f" (from {folder}); "
            f"{core} carries the guard" + (f"; disabled, so enable it in the harness's plugin settings: {', '.join(down)}" if down else "")
            + (f". {muse_trust(binary, core)}" if client == "muse" else "")]


def off(client: str, core: str, market: str, why: str) -> str:
    """The refusal for a core installed but disabled, naming how each harness turns it back on."""
    enable = {"claude": f"enable it with `claude plugin enable {core}@{market}`",
              "codex": f"set `enabled = true` under `[plugins.\"{core}@{market}\"]` in {paths.codex_home() / 'config.toml'}",
              "muse": "enable it in Muse's plugin settings"}[client]
    return f"{client}: {core} is installed but disabled {why}: {enable}, then run this again"


def _muse_collection_steps(binary: str, wanted: list, held: dict, dirs: dict, folder: Path, core: str) -> list:
    """Muse installs each collection from its own folder, which it records: an install for a new one, an update for one
    installed from setup's folder. Those installed from anywhere else are refused together, with the commands that remove
    them, the core last, so following them never leaves a collection without its guard (review round 1 of C8, N1)."""
    help_text = run([binary, "plugins", "--help"], 30).stdout
    if not all(re.search(rf"(?m)^\s+{verb}\b", help_text) for verb in ("list", "install", "update")):
        raise SetupError("muse: this build's `plugins` command lacks list, install or update; update Muse first")
    steps, foreign = [], {}
    for plugin in wanted:
        bundle, record = folder / dirs[plugin], held.get(plugin)
        source = str(((record or {}).get("source") or {}).get("path") or "")
        if record and os.path.realpath(source) != os.path.realpath(bundle):
            foreign[plugin] = source or "a marketplace"
        steps.append([binary, "plugins", "update", plugin, "--json"] if record else [binary, "plugins", "install", str(bundle), "--json"])
    if foreign:
        names = sorted(foreign, key=lambda plugin: plugin == core)
        raise SetupError(f"muse: {_listed(names)} {'is' if len(names) == 1 else 'are'} installed from folders setup does not "
                         f"own ({', '.join(f'{p} from {foreign[p]}' for p in names)}); remove {'it' if len(names) == 1 else 'them'} "
                         f"with {', then '.join(f'`muse plugins remove {p}`' for p in names)}, and run this again")
    return steps


def remove_collections(client: str, binary: str, dry_run: bool = False) -> list:
    """Take the collections out of one harness, the core last, and their marketplace with them: the listing plugin_entry
    just read shows them, and Codex's own marketplace where that listing did not."""
    held = dict(SEEN.get(client, {}))
    if client == "codex" and not held:
        listed = _parsed(binary, doctor.CORE_LISTINGS["codex"], LIST_TIMEOUT)
        if listed is None:  # what cannot be read may hold the core (review round 1 of C8, N6)
            raise SetupError(f"codex: `{' '.join(doctor.CORE_LISTINGS['codex'])}` printed no list, so whether {doctor.CORE} is "
                             "installed there cannot be told")
        held = doctor.codex_entries(listed, paths.codex_home(), whole=False)
    if not held:
        return []
    market, gone = doctor.COLLECTIONS, sorted(held, key=lambda plugin: (plugin == doctor.CORE, plugin))
    steps = [{"claude": [binary, "plugin", "uninstall", f"{p}@{market}", "--yes"], "codex": [binary, "plugin", "remove",
              f"{p}@{market}", "--json"], "muse": [binary, "plugins", "remove", p, "--json"]}[client] for p in gone]
    steps += [[binary, "plugin", "marketplace", "remove", market]] if client != "muse" else []
    for step in [] if dry_run else steps:
        proc = run(step)
        if proc.returncode and "marketplace" not in step:
            raise SetupError(f"{client}: `{' '.join(step[1:])}` failed: {_tail(proc)}")
    return [f"{client}: {'would remove' if dry_run else 'removed'} {', '.join(gone)}"]


# ---- the guard's sandbox: the two administrator files, staged (design note 22.9, 4.2 and 4.3) ----------------------

def _pilot_storage(root: Path) -> None:
    """Test folder and file creation by the launching process. Never open a transcript or remove someone else's files."""
    if not root.is_absolute() or not root.parent.is_dir() or root.is_symlink():
        raise OSError("invalid transcript root")
    made = None
    if not root.exists():
        root.mkdir(mode=0o700)
        made = root.stat()
    try:
        probe = Path(tempfile.mkdtemp(prefix=".synthesis-pilot-", dir=root))
        try:
            with tempfile.NamedTemporaryFile(dir=probe) as handle:
                handle.write(b"test")
                handle.flush()
        finally:
            probe.rmdir()
    finally:
        if made and os.path.samestat(made, root.lstat()):
            root.rmdir()  # only our still-empty folder in a new profile


def sandbox_pilot(start: bool) -> int:
    """Check the active seat here. A check made from another shell cannot authorize a launch."""
    binary = doctor.find_client("claude")
    if not binary:
        raise SetupError("Claude Code is unavailable here. Use the terminal and profile for the pilot.")
    paths.claude_dirs(paths.config(), strict=True)
    settings = sandbox.expected("claude")
    issues = []
    status = run([binary, "auth", "status", "--json"], 15)
    account = _json(status.stdout)
    if status.returncode or not isinstance(account, dict) or account.get("loggedIn") is not True:
        issues.append("Claude Code could not confirm sign-in here")
    try:
        _pilot_storage(paths.transcript_roots()["claude-code"])
    except OSError:
        issues.append("this process could not verify writing and removing a probe in the active transcript folder")
    if start and not (sys.stdin.isatty() and sys.stdout.isatty()):
        issues.append("the pilot needs an interactive terminal")
    if issues:
        raise SetupError(". ".join(issues) + ". Check the active Claude profile in the terminal where you will work. "
                         "Keep the trial checkout and sandbox protections in place. No pilot started.")
    if not start:
        print("Claude Code confirmed sign-in and the transcript folder probe passed here. No pilot started.")
        return 0
    return subprocess.run([binary, "--settings", settings]).returncode


def stage_sandbox(clients: list, dry_run: bool = False, seal: bool = False) -> list:
    """Stage each administrator file of the guard's sandbox for the harnesses named: the exact bytes, in the synthesis
    home's sealed install folder, and the one command that installs it, which the principal runs with his password (his
    ruling of 2026-11-15). Setup installs neither; it says what is installed and whether it holds the keys. Only
    `setup.py sandbox` passes `seal`, which makes Codex's profile read-only where the guard's records are: the rollout's
    step 2, after its test that Codex runs its hooks inside its sandbox (review round 1 of 5.25.0, finding 1). Nothing
    is staged while a Claude folder the config names cannot be read: the file would leave it unsealed (C2, B1)."""
    try:
        paths.claude_dirs(paths.config(), strict=True)
    except (OSError, ValueError) as exc:
        raise SetupError(f"sandbox: nothing staged, since the Claude folders {paths.config_file()} names cannot be read ({exc}): fix "
                         "it, then run this again") from None
    lines = configure_codex(dry_run, seal=True) if seal and "codex" in clients else []
    if not dry_run:
        _places_made("sandbox")  # on a Mac without Codex too
    for name in (n for n in ("claude", "codex") if n in clients):
        label, copy, there = sandbox.LABELS[name], sandbox.staged(name), sandbox.target(name)
        if dry_run:
            lines.append(f"sandbox: would stage {label} in {sandbox.tilde(copy)}" + (f"; installing it takes `{sandbox.install_command(name)}`"
                         if seal else f", for the rollout: {sandbox.ROLLOUT}"))
            continue
        copy.parent.mkdir(parents=True, exist_ok=True)
        tmp = copy.with_name(f".{copy.name}.{os.getpid()}.tmp")
        try:  # read by everyone, as the installed copy is
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644), "w", encoding="utf-8") as handle:
                handle.write(sandbox.expected(name))
            os.chmod(tmp, 0o644)
            os.replace(tmp, copy)
        finally:
            tmp.unlink(missing_ok=True)
        state, problems = sandbox.judge(name)
        lines.append(f"sandbox: {label} installed at {there}, holding the keys" if state == "installed" and not problems else
                     f"sandbox: {label} installed at {there}, but: " + "; ".join(problems) if state == "installed" else
                     f"sandbox: staged {label} in {sandbox.tilde(copy)}; to install it, run: {sandbox.install_command(name)}" if seal else
                     f"sandbox: staged {label} in {sandbox.tilde(copy)}, for the rollout: {sandbox.ROLLOUT}")  # review round 2
    return lines


# ---- runtime, CLI and first config ----------------------------------------------

def install_runtime(git_hooks: bool, session: dict | None = None) -> list:
    """Over an installed runtime the install spends the principal's code, read in `session`'s record (--session names it
    from his own terminal, where no harness gives one; review round 2 of 22.18, K2), wherever it would change anything:
    over the very release it installs it changes nothing, asks none and says so (A48). A first install needs none."""
    lines = [install.install(REPO, git_hooks=git_hooks, session=session)]
    if git_hooks:
        lines.append(install.register_git_hooks())
    link, target = Path.home() / ".local" / "bin" / "synthesis", install._home() / "bin" / "synthesis"
    if link.is_file() and not link.is_symlink() and "generated by synthesis-onboarding" in link.read_text("utf-8", "replace"):
        lines.append(f"archived the 4.x synthesis command to {workspace_archive([link])}")  # it drove the retired board
    if not os.path.lexists(link):
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)
        lines.append(f"linked {link} -> {target}")
    elif os.path.realpath(link) != os.path.realpath(target):
        lines.append(f"{link} belongs to another install; run {target}, or put {target.parent} first on PATH")
    return lines


def first_config(interactive: bool) -> list:
    """For a fresh config only: a short interview for the two keys most people set first."""
    path = install._home() / "config.json"
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [f"config: {path} unreadable; fix it before sending anything (the send guard blocks until then)"]
    if config or not interactive:
        return ["config: sends and drafts ask for your approval of the exact text; deploys need it too"]
    roots = ask("Knowledge repositories, comma-separated (blank finds ~/workspaces/*/ai-knowledge-*)", "--no-input")
    phrases = ask("Words or phrases never to send, comma-separated (blank for none)", "--no-input")
    if roots:
        config["knowledge_roots"] = [r.strip().replace(str(Path.home()), "~", 1) for r in roots.split(",") if r.strip()]
    if phrases:
        config["forbidden_phrases"] = [{"name": p.strip(), "pattern": re.escape(p.strip()), "why": "set at setup"}
                                       for p in phrases.split(",") if p.strip()]
    path.write_text(json.dumps(config, indent=1) + "\n", encoding="utf-8")
    return [f"config: wrote {', '.join(config) or 'defaults'} to {path}"]


# ---- the day-end launcher and weekday nudge ---------------------------------------

LAUNCHCTL = "launchctl"
NUDGE_LABEL = "com.synthesis.day-end-nudge"
HOMES = ("SYNTHESIS_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_DATA_HOME", "SYNTHESIS_CLAUDE_DESKTOP_DIR")  # the runtime's folder, and where each harness keeps transcripts


def _homes() -> str:
    """The start of a scheduled job's line: each of HOMES this install was made with, set after the login shell's
    own. A job that carried none ran this install's command on the default home (2026-11-12, a second review)."""
    return "".join(f"export {name}={shlex.quote(os.environ[name])}; " for name in HOMES if os.environ.get(name))


def _job_log(label: str) -> str:
    """The file a scheduled job writes to, in the account's own Logs folder, made here since launchd makes none. launchd
    opens it with the account's full access, through any link, so it lies where no sandboxed shell can write; /tmp,
    where both jobs wrote until 2026-12-24, is a place where one can (H1)."""
    folder = Path.home() / "Library" / "Logs" / "synthesis"
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder / f"{label}.log")


def _load(plist: Path) -> None:
    """Hand launchd a schedule, in place of an older one under the same label. One whose run is still ending gives its
    label back a moment after it was asked to (`bootstrap` answers 5 or 37 meanwhile)."""
    domain = f"gui/{os.getuid()}"
    run([LAUNCHCTL, "bootout", f"{domain}/{plist.stem}"], 30)
    for wait in (0.5, 1, 2, 0):
        loaded = run([LAUNCHCTL, "bootstrap", domain, str(plist)], 30)
        if loaded.returncode not in (5, 37):
            break
        time.sleep(wait)
    if loaded.returncode:
        raise SetupError(f"launchctl could not load {plist}: {_tail(loaded)}")


def _nudge_plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{NUDGE_LABEL}.plist"


def register_day_end(agent: str = "auto", load: bool = True) -> list:
    """Link ~/.local/bin/day-end to the installed launcher, remember which agent it opens, and
    schedule the weekday 16:55 nudge as a LaunchAgent that runs the installed nudge script."""
    import plistlib
    home = install._home()
    launcher, nudge = home / "bin" / "day-end", home / "bin" / "day-end-nudge.sh"
    if not (launcher.is_file() and nudge.is_file()):
        raise SetupError("the day-end launcher is not installed; run setup.py plugin (or start a session) first")
    link, plist, lines = Path.home() / ".local" / "bin" / "day-end", _nudge_plist(), []
    if os.path.lexists(link) and not link.is_symlink():
        raise SetupError(f"{link} is a file, not a link; refusing to replace it")
    (home / "agent-cli").write_text(agent + "\n", encoding="utf-8")
    if os.path.realpath(link) != os.path.realpath(launcher):
        link.unlink(missing_ok=True)  # a link to elsewhere, or nothing: a file was refused above
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(launcher)
        lines.append(f"linked {link} -> {launcher} (opens {agent})")
    template = REPO / "skills" / "synthesis-daily-rituals" / "scripts" / f"{NUDGE_LABEL}.plist"
    spec = plistlib.loads(template.read_bytes())
    spec["ProgramArguments"] = ["/bin/bash", "-lc", f'{_homes()}exec "{nudge}"']  # a login shell, for the user's PATH
    spec["StandardErrorPath"] = _job_log(NUDGE_LABEL)
    if plist.exists() and not install.runs_only(plist, nudge):
        lines.append(f"archived the previous nudge schedule to {workspace_archive([plist])}")
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps(spec))
    if load:
        _load(plist)
    return lines + [f"nudge scheduled for weekdays at 16:55 ({plist}{'' if load else ', not loaded'})"]


def unregister_day_end(dry_run: bool = False) -> list:
    """Remove only a nudge schedule and a day-end link that point at this install's copies."""
    home, lines = install._home(), []
    plist, link = _nudge_plist(), Path.home() / ".local" / "bin" / "day-end"
    if plist.exists() and install.runs_only(plist, home / "bin" / "day-end-nudge.sh"):
        if not dry_run:
            run([LAUNCHCTL, "bootout", f"gui/{os.getuid()}/{NUDGE_LABEL}"], 30)
            plist.unlink()
        lines.append(f"{'would remove' if dry_run else 'removed'} the nudge schedule {plist}")
    elif plist.exists():
        lines.append(f"{'would keep' if dry_run else 'kept'} {plist}: its command is not this install's nudge")
    if link.is_symlink() and os.path.realpath(link) == os.path.realpath(home / "bin" / "day-end"):
        if not dry_run:
            link.unlink()
        lines.append(f"{'would remove' if dry_run else 'removed'} {link}")
    elif os.path.lexists(link):
        lines.append(f"{'would keep' if dry_run else 'kept'} {link}: it is not a link to this install's launcher")
    return lines


# ---- the hourly copy of session transcripts ---------------------------------------

EXPORT_LABEL = "com.synthesis.sessions-export"


def _export_plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{EXPORT_LABEL}.plist"


def register_sessions_export(load: bool = True) -> list:
    """Schedule, every hour and at login, the copy of every harness's session transcripts into the archive and of
    each workspace's conversation into its sessions repo (2026-11-11: until then a transcript was copied only when
    some session ran resume, handoff or a ritual). The job runs with the homes this install was made with."""
    import plistlib
    command, plist = install._home() / "bin" / "synthesis", _export_plist()
    if not command.is_file():
        raise SetupError("the synthesis command is not installed; run setup.py plugin (or start a session) first")
    log = _job_log(EXPORT_LABEL)
    spec = {"Label": EXPORT_LABEL, "StartInterval": 3600, "RunAtLoad": True, "ProcessType": "Background",
            "StandardOutPath": log, "StandardErrorPath": log,  # a login shell, for the user's PATH and git credentials
            "ProgramArguments": ["/bin/bash", "-lc",  # `--scheduled`: the run marks itself, and the doctor knows the schedule by it
                                 f'{_homes()}"{command}" sessions export --all --scheduled; "{command}" sessions sync']}
    lines = []
    if plist.exists() and not install.runs_only(plist, command):  # one label holds one schedule: another install's copy stops here
        lines.append(f"archived another install's export schedule to {workspace_archive([plist])}")
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps(spec))
    if load:
        _load(plist)
    return lines + [f"session transcripts copied every hour and at login ({plist}{'' if load else ', not loaded'}; it writes {log})"]


def unregister_sessions_export(dry_run: bool = False) -> list:
    """Remove only an export schedule whose every command is this install's."""
    plist = _export_plist()
    if plist.exists() and install.runs_only(plist, install._home() / "bin" / "synthesis"):
        if not dry_run:
            run([LAUNCHCTL, "bootout", f"gui/{os.getuid()}/{EXPORT_LABEL}"], 30)
            plist.unlink()
        return [f"{'would remove' if dry_run else 'removed'} the export schedule {plist}"]
    return [f"{'would keep' if dry_run else 'kept'} {plist}: its command is not this install's"] if plist.exists() else []


# ---- messages between the person's Macs ---------------------------------------------

CARRY_LABEL = "com.synthesis.carry"


def _carry_plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{CARRY_LABEL}.plist"


def _kept_in() -> dict:
    """{workspace: the address of the private repository its conversations are kept in} (config `sessions_repos`)."""
    from synthesis import sessions
    asked = {ws: run(["git", "-C", str(folder), "remote", "get-url", "origin"], 30) for ws, folder in sessions.repos().items()}
    return {ws: done.stdout.strip() for ws, done in asked.items() if not done.returncode and done.stdout.strip()}


def register_macs(name: str = "", through: str = "", load: bool = True, dry_run: bool = False, limit: float = 45) -> list:
    """Let the chats on this Mac and on the person's other Macs see and message each other (`synthesis/macs.py`): keep this
    Mac's name and the private repositories that carry for each workspace, once each has answered, then look there once a
    minute, and at once when a chat leaves a message. The lines end with what the first look found, so what cannot work is
    said now, not by a message that never arrives. With no name and no repositories given, those it has: the schedule anew."""
    import plistlib
    from synthesis import macs
    command, plist, had = install._home() / "bin" / "synthesis", _carry_plist(), macs.setting()
    if not command.is_file():
        raise SetupError("the synthesis command is not installed; run setup.py plugin (or start a session) first")
    name, given = name or had.get("name", ""), {ws.strip(): url.strip() for ws, _, url in (pair.partition("=") for pair in through.split(",")
                                                                                            if pair.strip())}
    asked = given or had.get("through") or _kept_in()
    if not name or not asked:
        raise SetupError("macs: give this Mac the name you call it by, as in --name Home" if not name else "macs: no private repository is "
                         "known that could carry the messages: --through <workspace>=<its address>, the same ones on each Mac")
    listed = ", ".join(f"{ws} ({url})" for ws, url in asked.items())
    if dry_run:
        return [f"macs: would call this Mac {name}, carry its chats' messages through {listed}, and look there once a minute ({plist})"]
    macs.join(name, asked, "" if given else had.get("first", ""))
    outgoing, lines = paths.board() / "outgoing", []
    with paths.within(outgoing / "-"):  # launchd watches a folder that is there
        pass
    log = _job_log(CARRY_LABEL)
    spec = {"Label": CARRY_LABEL, "ProgramArguments": [str(command), "carry"], "RunAtLoad": True, "StartInterval": 60, "WatchPaths": [str(outgoing)],
            "StandardOutPath": log, "StandardErrorPath": log, "EnvironmentVariables": {
                "PATH": ":".join([*map(os.path.expanduser, paths.PROGRAM_DIRS), install.SAFE_PATH]),  # git's sign-in helpers lie there
                **{key: os.environ[key] for key in HOMES if os.environ.get(key)}}}
    if plist.exists() and not install.runs_only(plist, command):
        lines.append(f"archived another install's schedule to {workspace_archive([plist])}")
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps(spec))
    lines.append(f"macs: this Mac is {name} to the others. Its chats' messages go through {listed}. It looks there once a minute, and at once "
                 f"when a chat sends one ({plist}{'' if load else ', not loaded'}; it writes {log})")
    if not load:
        return lines
    began = time.time()  # what another schedule began before this is no look with this setting
    _load(plist)
    while (look := paths.read_json(macs._at("look.json"))).get("at", 0) < began:
        if time.time() - began > limit:
            raise SetupError(f"macs: the schedule is loaded, and no look has finished in {limit:.0f} seconds: read {log}")
        time.sleep(0.2)
    if look.get("failed"):
        raise SetupError("macs: the schedule runs, and its first look failed, which it tries again every minute: "
                         + "; ".join(f"{ws}: {why}".lstrip(": ") for ws, why in look["failed"].items()))
    return lines + ["macs: the first look read every one of them.", *macs.rows()]


def unregister_macs(dry_run: bool = False) -> list:
    """Stop this install's own schedule, carry what is left, then take away this Mac's lists and its setting."""
    from synthesis import macs
    plist, own, lines = _carry_plist(), macs.setting(), []
    if plist.exists() and install.runs_only(plist, install._home() / "bin" / "synthesis"):
        if not dry_run:
            run([LAUNCHCTL, "bootout", f"gui/{os.getuid()}/{CARRY_LABEL}"], 30)
            plist.unlink()
        lines.append(f"{'would remove' if dry_run else 'removed'} the schedule of messages between Macs {plist}")
    elif plist.exists():
        lines.append(f"{'would keep' if dry_run else 'kept'} {plist}: its command is not this install's")
    left = macs.leave() if own and not dry_run else []
    return lines + ([f"{'would take' if dry_run else 'took'} {own['name']} off the other Macs' lists"] if own else []) + left


def workspace_archive(paths: list) -> Path:
    import workspace
    return workspace._archive(paths)


# ---- the command line -----------------------------------------------------------

def no_harness(clients: list) -> str:
    """Said before anything changes: a runtime that no harness uses helps no one (2026-10-30)."""
    names = [NAMES[c] for c in clients]
    listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]
    return (f"no {listed} on this Mac, so there is nothing to install into yet. Install one (the Claude desktop app, "
            "https://claude.com/download, includes Claude Code), then run this command again.")


def _step(lines: list, step) -> bool:
    """One step of setup: its lines, or its refusal, into `lines`; False when it refused."""
    try:
        lines += step()
    except SetupError as exc:
        lines.append(str(exc))
        return False
    return True


def setup_plugins(clients: list, ref: str, dry_run: bool, collections=None) -> tuple:
    """Each harness's plugin, then its settings. In Codex, after the install, the guard's hooks are declared in Codex's own
    hooks.json against the folder Codex now holds (A47), by the hash of the version that Codex says it is (A54; a dry run
    asks it nothing). A refusal of that step hides neither the install's line nor Codex's settings (review round 1 of
    5.21.0). `collections` ((spec, chosen, built) from main): those collections and the core in place of the whole set,
    from the folder setup builds them into first (C8)."""
    lines, failed = [], False
    if collections:
        spec, chosen, built = collections
        if not _step(lines, lambda: place_collections(built, spec, dry_run)):
            return lines, True
        kept = recorded_collections(spec)
        if chosen != kept:  # the choice lasts: a later run keeps it, and --collections adds to it
            if not dry_run:
                paths.write_json(collections_record(), {"collections": chosen})
            lines.append(f"collections: would record {', '.join(chosen)} in {collections_record()}" if dry_run else
                         f"collections: chose {_listed(chosen)}, recorded in {collections_record()}: a later setup.py plugin "
                         "keeps them, and --collections adds more")
        lines += ["collections: --ref picks the whole set's release; the collections are this checkout's"] if ref else []
    for client in clients:
        binary = doctor.find_client(client)
        if not binary:
            lines.append(f"{client}: not found on this Mac; skipped")
            continue
        if not dry_run:  # the harness's own commands fetch the plugin: up to a minute with nothing printed
            print(f"{client}: installing {'the synthesis collections' if collections else PLUGIN}"
                  f"{'' if client in FOLDERS else f' with {binary}'} ...", flush=True)
        installed = _step(lines, (lambda: install_collections(client, binary, spec, chosen, built[2], dry_run)) if collections and client not in FOLDERS
                          else (lambda: [install_plugin(client, binary, ref, dry_run=dry_run, chosen=chosen if collections else None)]))
        declared = not (installed and client == "codex") or _step(lines, lambda: _installed_codex_hooks(binary, ref, dry_run, bool(collections)))
        settings = not installed or _step(lines, lambda: configure_codex(dry_run) if client == "codex" else
                                          configure_claude(dry_run) if client == "claude" else [])
        replaced = not (installed and client == "codex") or _step(
            lines, lambda: starter_replaced(binary, held_skills(chosen if collections else None), dry_run))
        failed = failed or not (installed and declared and settings and replaced)
    return lines, failed


def _installed_codex_hooks(binary: str, ref: str, dry_run: bool, collections: bool) -> list:
    if not dry_run:
        folder = guard_folder(binary, collections)
        if not folder:
            raise SetupError("codex hooks: Codex did not identify a readable installed plugin folder. No hooks were "
                             "declared or removed. Check `codex plugin list --json` and run setup again.")
        return codex_hooks(folder, version=doctor.codex_version(binary))
    entry = plugin_entry("codex", binary)
    if collections and not entry:  # the verified local core is built with this checkout's hooks
        return codex_hooks(REPO, dry_run=True)
    current = configured_ref("codex") if entry else None
    target = (ref if not collections else "") or (current if entry else "stable")
    pinned = _release_pin(target)
    if pinned and target == current and entry and entry.get("path") and entry.get("version") == target[1:]:
        folder = Path(entry["path"])
        manifest = paths.read_json(folder / ".codex-plugin" / "plugin.json")
        if manifest.get("name") == PLUGIN and manifest.get("version") == target[1:]:
            return codex_hooks(folder, dry_run=True)
    _codex_hook_file(paths.codex_home() / "hooks.json")
    which = f"tag {target} selects version {target[1:]}, but its hook declarations are unverified" if pinned else (
        f"the version and hook declarations that {target or 'the existing marketplace ref (unknown)'} will supply are unknown")
    return [f"codex hooks: {which} until Codex fetches the plugin. Setup will check the installed manifest and hooks "
            "before changing the existing declaration. To fetch and verify, run the same setup without --dry-run."]


def declare_meanwhile(clients: list, collections: bool) -> list:
    """While the runtime's move waits for the principal's code over a runtime that runs: the guard declared in Codex's own
    hooks.json from the plugin Codex holds, which runs that runtime meanwhile, and nothing else (review round 2 of A47,
    as ruled): no plugin installed in any harness, which would leave it newer than the runtime and have Muse ask for its
    approval again before the code, and no other setting; the run after the code does those. A plugin that still loads
    its own hooks is refused as ever (S2), its copies the guard."""
    binary = doctor.find_client("codex") if "codex" in clients else None
    try:
        folder = guard_folder(binary, collections) if binary else None
        return codex_hooks(folder, version=doctor.codex_version(binary), cleanup=False) if folder else []
    except (SetupError, OSError) as exc:  # said, and the wait after it all the same
        return [f"codex hooks: {exc}" if isinstance(exc, OSError) else str(exc)]


def guard_folder(binary: str, collections: bool):
    """The folder Codex holds the guard's hooks in: the whole set's, or, where the collections are installed in its
    place, their core's; None where it holds neither."""
    whole, held = holdings("codex", binary) if collections else (plugin_entry("codex", binary), {})
    return (whole or {}).get("path") if whole or doctor.CORE not in held else held[doctor.CORE].get("path")


# ---- DeepSeek Harness (C9): synthesis's adapter, installed only when asked ---------------------------------------
# `setup.py dsh` (and a release's --dsh) installs the adapter bundle into dsh's desktop and web profiles with dsh's own
# command, reads the installed bytes back, keeps the adapter's row on in $DSH_HOME/cordis.patch.yml (which outranks each
# profile's own patch, the one dsh's plugin_manager tool writes) and records it all in the sealed install folder; `setup.py
# dsh --remove` reverses both. Each waits for the principal's code. An install's lines say what synthesis claims in
# that dsh, in the doctor's words (dsh.protection, from the doctor's own dsh plugin and dsh record lines).

dsh_version = dsh.version_of
DSH_SKIPPED = ("tests", "__pycache__", ".pytest_cache", "node_modules")


def dsh_files(source: Path) -> dict:
    """{path in the package: the file it is made of} of the adapter bundle from a plugin folder: .dsh-plugin's own files,
    synthesis's skills under skills/, and both licenses; tests, test files and compiled code left out."""
    source, found = Path(source), {}
    if not (source / ".dsh-plugin" / "package.json").is_file() or not (source / "skills").is_dir():
        raise SetupError(f"dsh: {source} holds no .dsh-plugin package or no skills, so it has no adapter to install")
    for base, under in ((source / ".dsh-plugin", ""), (source / "skills", "skills/")):
        for top, dirs, names in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in DSH_SKIPPED)
            for name in sorted(n for n in names if not n.startswith("test_") and n != ".DS_Store" and not n.endswith(".pyc")):
                found[under + os.path.relpath(os.path.join(top, name), base).replace(os.sep, "/")] = os.path.join(top, name)
    return {**found, **{name: str(source / name) for name in ("LICENSE-APACHE", "LICENSE-CC0")}}


def _dsh_archive(files: dict, bundle: dict) -> bytes:
    """Pack exactly the bytes compared with the profiles and presented for approval."""
    import gzip
    import io
    raw, compressed = io.BytesIO(), io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name in sorted(bundle):
            data, entry = bundle[name], tarfile.TarInfo(f"package/{name}")
            entry.size, entry.mtime, entry.mode = len(data), 499162500, 0o755 if os.stat(files[name]).st_mode & 0o111 else 0o644
            entry.uid = entry.gid = 0
            entry.uname = entry.gname = ""
            tar.addfile(entry, io.BytesIO(data))
    with gzip.GzipFile(filename="", mode="wb", fileobj=compressed, mtime=0) as packed:
        packed.write(raw.getvalue())
    return compressed.getvalue()


def _dsh_package_version(bundle: dict) -> str:
    metadata = json.loads(bundle["package.json"])
    version = metadata.get("version") if isinstance(metadata, dict) else None
    if not isinstance(version, str) or not dsh.VERSION.fullmatch(version) or metadata.get("name") != dsh.PACKAGE:
        raise SetupError("dsh: the source must declare the expected adapter name and a release version")
    return version


def dsh_tarball(files: dict, folder: Path, *, bundle=None, archive=None) -> Path:
    """Publish the completed archive at the native dependency path, reusing the reviewed bytes on an install."""
    if bundle is None:
        bundle = {name: Path(path).read_bytes() for name, path in files.items()}
    tarball = folder / f"{dsh.PACKAGE}-{_dsh_package_version(bundle)}.tgz"
    if archive is None:
        archive = _dsh_archive(files, bundle)
    tarball.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=tarball.parent, delete=False) as staged:
        try:
            staged.write(archive)
            staged.flush()
            os.replace(staged.name, tarball)
        finally:
            Path(staged.name).unlink(missing_ok=True)
    return tarball


def dsh_differences(folder: Path, bundle: dict) -> list:
    """How an installed package's files differ from the bundle's: each file that differs, is missing or is extra."""
    found = dsh.package_files(folder)
    return ([f"differs {n}" for n in sorted(set(found) & set(bundle)) if found[n] != bundle[n]] + [f"missing {n}" for n in
            sorted(set(bundle) - set(found))] + [f"extra {n}" for n in sorted(set(found) - set(bundle))])


def _dsh_approve(subject: dict, said: str, session: dict | None) -> None:
    """Spend the principal's code for this change of dsh, or file its request and stop saying how it is given, as
    install.approval does for the runtime."""
    from synthesis import approvals
    try:
        if approvals.consume("dsh-install", subject, session) or approvals.answered("dsh-install", subject, session):
            return
    except (approvals.Unverified, approvals.Sealed) as exc:
        raise SetupError(f"dsh: {exc}") from None
    code = approvals.request("dsh-install", subject, f"DeepSeek Harness: {said[:150]}")
    raise SetupError(f"dsh: this {said}. The adapter runs in DeepSeek Harness's own process with its full authority, so it changes "
                     f"only on the principal's word: show them this exact command and ask them to type {approvals.how(code)}; then "
                     "run the identical command again." + ("" if paths.session_id(session) else " This shell names no session: pass "
                     "--session with the one the principal types it in."))


def _with_block(text: str, path: Path) -> str:
    """The home patch with setup's block, which keeps the adapter's row on: after its rows, or in place of the empty list
    a file holds to have none; as it is where the block is there. A file of any other form is left alone, and setup stops."""
    rows = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if dsh.BLOCK in text or rows == ["[]"]:
        return text if dsh.BLOCK in text else re.sub(r"(?m)^\[\]\s*$\n?", "", text, count=1) + dsh.BLOCK
    if rows and not rows[0].startswith("- "):
        raise SetupError(f"dsh: {path} is no block list of rows setup can add the adapter's to, so nothing was installed; add "
                         f"these lines to its list yourself, then run this again:\n{dsh.BLOCK}")
    return text + ("\n" if text and not text.endswith("\n") else "") + dsh.BLOCK


def _dsh_profile_state(root: Path, tarball: Path, bundle: dict) -> str:
    """Read both the native registration and the installed package; files alone cannot enable it."""
    manifest = paths.read_json(root / "package.json")
    native = manifest.get("dsh")
    profile = native.get("profile") if isinstance(native, dict) else None
    listed = profile.get("bundles") if isinstance(profile, dict) else None
    enabled = isinstance(listed, list) and dsh.PACKAGE in listed
    dependencies = manifest.get("dependencies")
    dependency = dependencies.get(dsh.PACKAGE) if isinstance(dependencies, dict) else None
    package = root / "node_modules" / dsh.PACKAGE
    if not enabled and dependency is None and not os.path.lexists(package):
        return "absent"
    if (enabled and isinstance(dependency, str) and dependency.startswith("file:")
            and (root / dependency[5:]).resolve() == tarball.resolve() and not dsh_differences(package, bundle)):
        return "verified"
    return "needs update"


def _dsh_archive_matches(tarball: Path, archive: bytes) -> bool:
    return (not tarball.is_symlink() and tarball.is_file() and tarball.stat().st_size == len(archive)
            and tarball.read_bytes() == archive)


def install_dsh(source: Path = REPO, dry_run: bool = False, session: dict | None = None) -> list:
    """Finish the requested installation across the existing desktop/web profiles. A verified retry only reads."""
    binary = doctor.find_client("dsh")
    if not binary:
        raise SetupError("dsh: no DeepSeek Harness command here (dsh on PATH, or the desktop app's own CLI), so nothing was installed")
    release, files, folder = dsh.version_of(binary), dsh_files(source), dsh.home()
    if not dsh.inside(release):
        raise SetupError(f"dsh: {binary} is version {release or '(none read)'}, outside the line the adapter is written for "
                         f"({dsh.ENGINES}), so nothing was installed")
    profiles, patch = [p for p in dsh.PROFILES if (folder / "profiles" / p).is_dir()], folder / "cordis.patch.yml"
    if not profiles:
        raise SetupError(f"dsh: neither the desktop nor the web profile is under {folder} yet: open the DeepSeek Harness app or "
                         "run `dsh web` once, then run this again")
    before = patch.read_bytes().decode("utf-8") if patch.is_file() else None
    after, bundle = _with_block(before or "", patch), {name: Path(path).read_bytes() for name, path in files.items()}
    version = _dsh_package_version(bundle)
    many = " and ".join(profiles) + f" profile{'s' * (len(profiles) > 1)}"
    tarball = paths.install_dir() / "dsh" / f"{dsh.PACKAGE}-{version}.tgz"
    wanted = {"home": str(folder), "sessions": str(folder / "sessions"), "profiles": profiles,
              "version": version, "digest": dsh.digest(bundle), "tarball": str(tarball)}
    mine = dsh.installed()
    archive = None
    if before == after and all(mine.get(key) == value for key, value in wanted.items()):
        archive = _dsh_archive(files, bundle)
        if (_dsh_archive_matches(tarball, archive)
                and all(_dsh_profile_state(folder / "profiles" / p, tarball, bundle) == "verified" for p in profiles)):
            return [f"dsh: {dsh.PACKAGE} {version} already verified in the {many}; no installation needed",
                    f"dsh: {_dsh_claim(release, mine)}"]
    if dry_run:
        return [f"dsh: would install {dsh.PACKAGE} {version} into the {many} with `{binary} plugin --profile <profile> "
                f"add {tarball}`", f"dsh: would keep its row on in {patch}, which outranks each profile's own patch",
                f"dsh: {_dsh_claim(release, mine)}"]
    _dsh_approve({"action": "install", "home": os.path.realpath(folder), "profiles": profiles, "version": version,
                  "digest": wanted["digest"]}, f"installs synthesis's adapter {version} into DeepSeek Harness's {many} "
                  f"under {folder}", session)
    with install._install_lock(paths.home()):
        if archive is None:
            archive = _dsh_archive(files, bundle)
        return _finish_dsh_install(binary, files, archive, bundle, wanted, release)


def _finish_dsh_install(binary, files, archive, bundle, wanted, release):
    folder, tarball = Path(wanted["home"]), Path(wanted["tarball"])
    profiles = wanted["profiles"]
    if profiles != [p for p in dsh.PROFILES if (folder / "profiles" / p).is_dir()]:
        raise SetupError("dsh: the set of profiles changed before installation; check the new plan")
    patch = folder / "cordis.patch.yml"
    before = patch.read_bytes().decode("utf-8") if patch.is_file() else None
    after = _with_block(before or "", patch)
    mine = dsh.installed()
    prior = {p: _dsh_profile_state(folder / "profiles" / p, tarball, bundle) for p in profiles}
    if not _dsh_archive_matches(tarball, archive):
        dsh_tarball(files, tarball.parent, bundle=bundle, archive=archive)
    lines, attempted = [], []
    for profile in profiles:
        if prior[profile] == "verified":
            lines.append(f"dsh: {profile} already has the verified {wanted['version']} package")
            continue
        attempted.append(profile)
        done = run([binary, "plugin", "--profile", profile, "add", str(tarball)], timeout=600)
        if done.returncode or _dsh_profile_state(folder / "profiles" / profile, tarball, bundle) != "verified":
            reason = _tail(done) if done.returncode else "the native registration or package differs"
            if not mine and all(s == "absent" for s in prior.values()):
                for undo in reversed(attempted):
                    if _dsh_profile_state(folder / "profiles" / undo, tarball, bundle) != "absent":
                        run([binary, "plugin", "--profile", undo, "remove", dsh.PACKAGE], timeout=600)
            remaining = {p: _dsh_profile_state(folder / "profiles" / p, tarball, bundle) for p in profiles}
            states = ", ".join(f"{p}: {state}" for p, state in remaining.items())
            outcome = "no profile contains the adapter" if all(s == "absent" for s in remaining.values()) else "partial installation"
            raise SetupError(f"dsh: `dsh plugin --profile {profile} add {tarball}` failed ({reason}); {outcome} "
                             f"for {wanted['version']} ({states}). The completion record was not advanced. Run setup again to finish.")
        lines.append(f"dsh: installed {dsh.PACKAGE} {wanted['version']} into the {profile} profile, verified: its files are the bundle's")
    if any(_dsh_profile_state(folder / "profiles" / p, tarball, bundle) != "verified" for p in profiles):
        raise SetupError("dsh: a profile changed during installation; the completion record was not advanced")
    if not _dsh_archive_matches(tarball, archive):
        raise SetupError("dsh: the profile archive changed during installation; the completion record was not advanced")
    if (patch.read_bytes().decode("utf-8") if patch.is_file() else None) != before:
        raise SetupError("dsh: the home patch changed during installation; its owner's edit was kept. Run setup again to finish.")
    if after != before:
        _replace(patch, after, "dsh-home-patch.yml", before)
    record = paths.read_json(paths.install_dir() / "registrations.json")
    made = before is None or (mine.get("home") == str(folder) and mine.get("patch_made") is True and dsh.BLOCK in before)
    paths.write_json(paths.install_dir() / "registrations.json", {**record, "dsh": {**wanted, "patch_made": made}})
    return lines + [f"dsh: its row is kept on in {patch}, which outranks each profile's own patch",
                    f"dsh: {_dsh_claim(release, dsh.installed())}", "dsh: restart the DeepSeek Harness app, and any `dsh web`, to load it"]


def _dsh_claim(release: str, mine: dict) -> str:
    """dsh.protection's sentence for the release dsh said and what setup's record holds, from the doctor's own `dsh plugin`
    and `dsh record` lines, read here as the doctor reads them: setup never says more than the doctor would."""
    profiles = [p for p in mine.get("profiles") or [] if p in dsh.PROFILES]
    read = ([doctor.dsh_plugin(Path(mine.get("home") or dsh.home()), mine, profiles)] if mine else []) + [doctor.dsh_record(paths.home())]
    return dsh.protection(release, profiles, {c.name: c.status for c in read})[1]


def remove_dsh(dry_run: bool = False, session: dict | None = None) -> list:
    """The adapter out of each profile setup installed it into, its row out of the home patch (the file too where setup
    made it and nothing else is left), its tarball and setup's record of it; on the principal's code."""
    mine = dsh.installed()
    if not mine:
        return ["dsh: synthesis's adapter is not installed"]
    folder, profiles = Path(mine.get("home") or dsh.home()), [p for p in mine.get("profiles") or [] if p in dsh.PROFILES]
    patch, binary = folder / "cordis.patch.yml", doctor.find_client("dsh")
    if not binary:
        raise SetupError("dsh: no DeepSeek Harness command here to take the adapter out with, so nothing was removed")
    if dry_run:
        return [f"dsh: would remove {dsh.PACKAGE} from the {p} profile" for p in profiles] + [f"dsh: would take its row out of {patch}"]
    _dsh_approve({"action": "uninstall", "home": os.path.realpath(folder), "profiles": profiles},
                 f"removes synthesis's adapter from DeepSeek Harness's {' and '.join(profiles)} profiles under {folder}", session)
    with install._install_lock(paths.home()):
        if dsh.installed() != mine:
            raise SetupError("dsh: the registered installation changed before removal; check the new plan")
        return _remove_dsh_profiles(profiles, patch, binary, mine)


def _remove_dsh_profiles(profiles, patch, binary, mine):
    for profile in profiles:
        done = run([binary, "plugin", "--profile", profile, "remove", dsh.PACKAGE], timeout=600)
        if done.returncode:
            raise SetupError(f"dsh: `dsh plugin --profile {profile} remove {dsh.PACKAGE}` failed, so its record stays: {_tail(done)}")
    text = patch.read_bytes().decode("utf-8") if patch.is_file() else ""
    left = text.replace(dsh.BLOCK, "")
    if dsh.BLOCK in text and mine.get("patch_made") and not left.strip():
        patch.unlink()
    elif dsh.BLOCK in text:
        patch.write_text(left if [r for r in left.splitlines() if r.strip() and not r.lstrip().startswith("#")] else left + "[]\n",
                         encoding="utf-8")
    for made in (paths.install_dir() / "dsh").glob("*.tgz"):
        made.unlink()
    record = paths.read_json(paths.install_dir() / "registrations.json")
    paths.write_json(paths.install_dir() / "registrations.json", {k: v for k, v in record.items() if k != "dsh"})
    return [f"dsh: removed {dsh.PACKAGE} from the {p} profile" for p in profiles] + [f"dsh: took its row out of {patch}"]


def client_selection(value: str) -> list:
    """Read the complete requested set before setup or release takes any action."""
    if value == "":
        return []
    clients = [name.strip() for name in value.split(",")]
    if any(name not in doctor.HARNESSES for name in clients):
        hint = " For DeepSeek, use setup.py dsh or the release option --dsh." if any(
            name in ("dsh", "deepseek") for name in clients) else ""
        raise argparse.ArgumentTypeError(f"choose from {', '.join(doctor.HARNESSES)}, separated by commas." + hint)
    return list(dict.fromkeys(clients))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="setup.py", description=__doc__.split("\n\n")[0], allow_abbrev=False)
    parser.add_argument("command", nargs="?", default="all", choices=("all", "plugin", "workspace", "org", "uninstall", "sandbox", "dsh",
                                                                    "codex-hooks", "sandbox-pilot", "macs"))
    parser.add_argument("--start", action="store_true", help="sandbox-pilot: check this terminal and start Claude Code here")
    parser.add_argument("--clients", type=client_selection, help=f"default {','.join(doctor.HARNESSES)} (or what the organization asks for)")
    parser.add_argument("--ref", default="", help="marketplace ref: stable (default for new installs), main or vX.Y.Z")
    parser.add_argument("--git-hooks", action="store_true", help="run the commit check for every repository")
    parser.add_argument("--kb", default="", help="knowledge repository URL or path (new Mac)")
    parser.add_argument("--workspace", default="")
    parser.add_argument("--new", default="", metavar="NAME", help="workspace: start a new knowledge repository")
    parser.add_argument("--org-repo", default="")
    parser.add_argument("--personal-source", default="", help="your own instruction file for an organization workspace")
    parser.add_argument("--adopt-workspace-instructions", action="store_true",
                        help="replace existing workspace AGENTS.md/CLAUDE.md after archiving them")
    parser.add_argument("--day-end", nargs="?", const="auto", choices=("auto", "codex", "claude"),
                        help="link ~/.local/bin/day-end and schedule the weekday 16:55 nudge")
    parser.add_argument("--sessions-export", action="store_true",
                        help="copy every harness's session transcripts into the archive and the sessions repos every hour")
    parser.add_argument("--collections", default="", metavar="NAMES",
                        help="plugin: install these collections (core, project-management, engineering, writing, "
                             "chief-of-staff; comma-separated) and the core, which carries the guard, in place of the whole "
                             "set; run again naming another to add it")
    parser.add_argument("--no-launchctl", action="store_true", help="--day-end, --sessions-export, macs: write the schedule without loading it")
    parser.add_argument("--name", default="", help="macs: what the chats on your other Macs call this one, such as Home")
    parser.add_argument("--through", default="", metavar="WORKSPACE=URL,...", help="macs: the private repository that carries each workspace's "
                        "messages, the same ones on each Mac (default: where its conversations are kept, config sessions_repos)")
    parser.add_argument("--no-input", action="store_true", help="never ask; fail naming the flag instead")
    parser.add_argument("--compact-brief", action="store_true",
                        help="add the compaction brief to each synthesis workspace's instructions without asking")
    parser.add_argument("--session", default="", help="the session the principal types an install's or an uninstall's code in, "
                        "where a runtime is already installed (default: this shell's own)")
    parser.add_argument("--remove", action="store_true", help="dsh: take synthesis's adapter out of DeepSeek Harness; macs: turn it off")
    parser.add_argument("--plugin-root", default="", help="codex-hooks: the Codex plugin folder whose hooks/hooks.json it declares")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.start and (args.command != "sandbox-pilot" or args.no_input):
        parser.error("--start is only for an interactive sandbox-pilot")
    if args.command == "sandbox-pilot" and (args.clients not in (None, ["claude"]) or args.workspace):
        parser.error("sandbox-pilot uses Claude Code in the current directory")
    if args.clients == []:
        parser.error("setup requires at least one app when --clients is given")
    if args.command == "dsh" and args.clients is not None:
        parser.error("dsh installs into the initialized desktop and web profiles. Use plugin --clients to select other apps.")
    if args.command == "codex-hooks":  # a release's declaration, made by the runtime it installed, in a process of its own (A56)
        if not args.plugin_root:
            parser.error("codex-hooks names --plugin-root, the Codex plugin folder whose hooks it declares")
        for step in (lambda: codex_hooks(Path(args.plugin_root), args.dry_run), lambda: codex_places(args.dry_run)):
            try:
                said = step()
            except SetupError as exc:
                print(exc)
                return 1
            except (OSError, ValueError) as exc:  # a hooks.json it cannot read or decode: a refusal, said (review round 1, S3)
                print(f"codex hooks: {exc}")
                return 1
            if said:
                print("\n".join(said))
        return 0
    try:  # the collections asked for, checked before anything changes; with none asked for, those chosen before
        picked = collections_wanted(args.collections, args.command)
    except SetupError as exc:
        print(f"stopped: {exc}")
        return 1
    interactive = not args.no_input and can_ask()
    own = paths.session_id()  # a shell acts only as its own session
    if args.session and own and args.session != own:
        print(f"stopped: this shell belongs to session {own}; it cannot act as {args.session}")
        return 1
    session = {"session_id": args.session or own}
    clients = args.clients or list(doctor.HARNESSES)
    failed, scratch = False, Path(tempfile.mkdtemp(prefix="synthesis-dry-run-")) if args.dry_run else None

    def say(lines):  # each step's lines as soon as it finishes, so a long run never looks hung
        print("\n".join(lines), flush=True)
    try:  # a dry run writes only in scratch, which it removes: repositories are read through clones there
        if args.command == "sandbox-pilot":
            if args.dry_run:
                say(["Would check Claude Code sign-in and transcript storage. Dry run: nothing was changed."])
                return 0
            return sandbox_pilot(args.start)
        if args.org_repo and args.command == "all":  # the organization's clients and release, unless given here
            import workspace
            org_clients, org_ref = workspace.org_preferences(args.org_repo, scratch)
            clients, args.ref = (clients if args.clients else org_clients), args.ref or org_ref
        if args.command == "uninstall":
            return _uninstall(clients, args.dry_run, session)
        if args.command == "dsh":  # DeepSeek Harness, only when asked, on the principal's code (C9)
            say(remove_dsh(args.dry_run, session) if args.remove else install_dsh(REPO, args.dry_run, session))
        if args.command == "macs":
            say((unregister_macs(args.dry_run) or ["macs: this Mac carries nothing, so nothing to remove"]) if args.remove else register_macs(
                args.name, args.through, not args.no_launchctl, args.dry_run))
        if args.command == "sandbox":
            say(stage_sandbox([c for c in clients if c in sandbox.LABELS and doctor.find_client(c)], args.dry_run, seal=True)
                or ["sandbox: no Claude Code or Codex on this Mac, so nothing to stage"])
        if args.command in ("all", "plugin"):
            if not any(doctor.find_client(client) for client in clients):
                say([f"stopped: {no_harness(clients)}"])
                return 1
            collections = None
            try:  # these refusals leave every harness and the shared runtime as they are
                if picked:
                    collections = (*picked, built_collections(picked[0]))
                if "codex" in clients:
                    check_codex_pin(args.ref, bool(collections))
            except SetupError as exc:
                say([str(exc)])
                return 1
            if not args.dry_run:  # the runtime first: the hooks setup declares in Codex run it (R2-2 of 5.21.0, A47)
                git_hooks = args.git_hooks or (interactive and args.command == "all" and confirm(
                    "Run the synthesis commit check (secrets, disclosures, other sessions' claims) in every repository?",
                    "--git-hooks", default=True))
                try:
                    say(install_runtime(git_hooks, session))
                except install.Unapproved:  # the move waits for the code: Codex's guard alone is declared, on the runtime
                    if runtime_runs():        # that runs meanwhile (review round 2 of A47), then the wait said as before
                        say(declare_meanwhile(clients, bool(collections)))
                    raise
            plugin_lines, failed = setup_plugins(clients, args.ref, args.dry_run, collections)
            say(plugin_lines)
            say(stage_sandbox([c for c in clients if c in sandbox.LABELS and doctor.find_client(c)], args.dry_run))
            if args.dry_run:
                say([f"runtime: would install it from {REPO} into {install._home()}" + (", with the commit check in every "
                     "repository" if args.git_hooks else "") + (f"; would link day-end ({args.day_end})" if args.day_end else "")
                     + ("; would schedule the hourly copy of session transcripts" if args.sessions_export else "")])
            else:
                say(first_config(interactive and args.command == "all"))
                if args.day_end:
                    say(register_day_end(args.day_end, load=not args.no_launchctl))
                if args.sessions_export:
                    say(register_sessions_export(load=not args.no_launchctl))
        if args.command in ("workspace", "org") or (args.command == "all" and (args.kb or args.org_repo or args.new or (
                interactive and confirm("Bring a workspace's repositories onto this Mac?", "--kb", default=False)))):
            import workspace
            progress = lambda line: print(line, flush=True)  # noqa: E731
            if args.command == "org" or args.org_repo:
                result = workspace.enroll(args.org_repo or ask("Organization config repository URL", "--org-repo"),
                                          progress, args.personal_source, args.adopt_workspace_instructions, scratch)
            elif args.new:
                result = workspace.new_workspace(args.new, args.kb, args.dry_run)
            else:
                result = workspace.bring_workspace(args.kb, args.workspace, progress, args.adopt_workspace_instructions,
                                                   interactive, scratch)
            say(result)
            if isinstance(result, workspace.RestoreReport) and result.incomplete:
                raise SetupError("workspace incomplete. Resolve the repositories named above and rerun the same command.")
        if args.command in ("all", "workspace", "org"):  # what a compaction summary keeps, in every synthesis workspace
            import workspace
            say(workspace.add_brief(interactive, args.compact_brief, args.dry_run))
    except (SetupError, ValueError, OSError, install.Unapproved, install.Refused) as exc:  # a malformed manifest, an unwritable folder, or a
        # change of an installed runtime that waits for the principal's code: say which
        say([f"stopped: {exc}"])
        failed = True
    except KeyboardInterrupt:
        print("\ninterrupted: run the same command again to resume; finished steps are kept", file=sys.stderr)
        return 130
    finally:
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)
    if args.dry_run:
        print("Dry run: nothing was changed.")
    elif not failed and args.command not in ("workspace", "sandbox", "dsh", "macs"):
        print(RESTART)
    return 1 if failed else 0


def _persons_calls() -> list:
    """The events Codex's own hooks.json runs the stable hook for in a group setup did not write: the person's own."""
    home = paths.codex_home()
    found, recorded = doctor.codex_user_entries(home)[0], (paths.read_json(paths.codex_hooks_record()).get(
        doctor.codex_hooks_key(home)) or {}).get("groups") or {}
    return [event for event, hooks in found.items() if any(group not in recorded.get(event, []) for _, group, _ in hooks)]


def _uninstall(clients: list, dry_run: bool, session: dict | None = None) -> int:
    if dsh.installed():  # its adapter runs the runtime that goes below: it goes first, or nothing does (C9)
        print("stopped: nothing was removed, and the runtime stays: synthesis's adapter for DeepSeek Harness runs it, and without "
              "it dsh would hold every tool call; take it out with `setup.py dsh --remove`, then run uninstall again")
        return 1
    theirs = _persons_calls()  # R2-2 of 5.21.0: gone from under them, the runtime's absence holds every guarded call
    if theirs:
        print(f"stopped: nothing was removed, and the runtime stays: your own {', '.join(theirs)} in "
              f"{paths.codex_home() / 'hooks.json'} run it, and without it Codex would hold every guarded call; remove "
              "them, then run uninstall again")
        return 1
    try:  # refuse an unreadable declaration before asking any client to remove its plugin
        planned_hooks = remove_codex_hooks(dry_run=True)
    except SetupError as exc:
        print(f"{exc}\nstopped: nothing was removed, and the runtime stays")
        return 1
    lines = []
    guarded = [c for c in FOLDERS if c not in clients and plugin_entry(c, "")]  # harnesses that may still hold a guard, whose
    for client in clients:                                     # hooks run the runtime: it stays (review round 1 of C8, N6)
        binary = doctor.find_client(client)
        if client in FOLDERS:
            import folders
            guarded += [] if _step(lines, lambda: folders.take(client, binary, dry_run)) else [client]
            continue
        try:
            entry = plugin_entry(client, binary) if binary else None
        except SetupError as exc:  # a list that cannot be read may hold the whole set or the core
            lines.append(str(exc))
            guarded.append(client)
            continue
        if not entry:
            lines.append(f"{client}: {PLUGIN} not installed")
        else:
            step = {"claude": [binary, "plugin", "uninstall", f"{PLUGIN}@{MARKETPLACE}", "--yes"],
                    "codex": [binary, "plugin", "remove", entry.get("id") or f"{PLUGIN}@{MARKETPLACE}", "--json"],  # the copy that is there
                    "muse": [binary, "plugins", "remove", PLUGIN, "--json"]}[client]
            proc = subprocess.CompletedProcess(step, 0, "", "") if dry_run else run(step)
            lines.append(f"{client}: {'would remove' if dry_run else 'removed'} {PLUGIN}" if not proc.returncode
                         else f"{client}: removal failed: {_tail(proc)}")
            if proc.returncode:
                guarded.append(client)
                continue
        try:  # the collections too, the core last: its hooks would hold every guarded call once the runtime is gone
            lines += remove_collections(client, binary, dry_run) if binary else []
        except SetupError as exc:
            lines.append(str(exc))
            guarded.append(client)
    if guarded:
        print("\n".join(lines + [f"stopped: the runtime stays, since what {', '.join(guarded)} {'holds' if len(guarded) == 1 else 'hold'} "
                                 "was not all read and taken out, and a guard left there runs it: without it, every call "
                                 "there would be held; mend that, then run uninstall again"]))
        return 1
    try:  # clients have finished with the shared files; read the current declarations before removing setup's own
        lines += planned_hooks if dry_run else remove_codex_hooks()
    except SetupError as exc:
        print("\n".join(lines + [f"{exc}\nstopped: the runtime stays because Codex cleanup did not finish"]))
        return 1
    for gone in (collections_folder(), collections_record()):  # setup's own build and record of the choice
        if os.path.lexists(gone):
            if not dry_run:
                shutil.rmtree(gone) if gone.is_dir() and not gone.is_symlink() else gone.unlink()
            lines.append(f"{'would remove' if dry_run else 'removed'} {gone}")
    lines += unregister_day_end(dry_run) + unregister_sessions_export(dry_run) + unregister_macs(dry_run)
    try:  # a dry run has left setup's own declarations in place, and checked the person's above
        lines += install.uninstall(dry_run=dry_run, codex_cleared=dry_run, session=session)
    except install.InUse as exc:  # one declared meanwhile
        print("\n".join(lines + [f"stopped: {exc}"]))
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    # workspace imports setup. Share this entry point's SetupError instead of loading the file twice.
    sys.modules["setup"] = sys.modules[__name__]
    sys.exit(main())
