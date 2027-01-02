"""The plugin in OpenCode and in Google Antigravity, which have no command that installs one from a folder and keeps it in step.

Both load one copy of the release (paths.plugin_copy), and setup names it in each one's own settings:
- OpenCode: a link for the guard and one for the skills in its plugins folder, two lines in opencode.json and one value of its
  background service, so that no repository's settings turn either off.
- Antigravity: a line in plugins.json, and the guard as an entry in hooks.json.
synthesis/opencode.py and synthesis/antigravity.py say what that is, once, for setup and the doctor alike. Every other byte of those
files stays, and a copy of each goes to the backups before it changes. Called from setup.py; see its usage.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
import setup
try:
    from synthesis import antigravity, opencode, paths
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)

MODULES = {"opencode": opencode, "antigravity": antigravity}


def install(client: str, binary: str, source: Path, ref: str = "HEAD", dry_run: bool = False, chosen=None) -> str:
    """Write the release's copy and name it in the app's settings. With `chosen` the copy holds the core's skills and those of
    these collections. An install keeps its shape, also when a release updates it: a copy with the whole set has every
    collection, and one with fewer skills keeps to the collections chosen before. An app that is too old for the guard is
    refused, since some releases would then refuse every call."""
    module, copy, name = MODULES[client], paths.plugin_copy(), setup.NAMES[client]
    here = setup.doctor.app_versions(client, binary)
    old = [f"{what} {version or '(it names no version)'} is older than {module.OLDEST[what]}" for what, version, enough in here if not enough]
    if len(old) == len(here):
        raise setup.SetupError(f"{client}: {' and '.join(old) or 'no app was found'}: update {name}, then run this again")
    before, held, said = module.installed(), _held(copy), ""
    if held == "whole" and chosen is not None:
        chosen, said = None, ". It holds the whole set, which has every collection, so --collections added nothing here"
    elif held == "some" and chosen is None:
        chosen = setup.recorded_collections(setup.collections_builder().read_spec(setup.REPO))
    if dry_run:
        return f"{client}: would write the release to {copy} and name it in {name}'s settings{said}"
    setup.export_tree(source, copy, ref)
    if chosen is not None:
        keep = setup.held_skills(chosen, copy)
        for folder in (copy / "skills").iterdir():
            if folder.name not in keep:
                shutil.rmtree(folder)
    note = (_opencode if client == "opencode" else _antigravity)(binary, True)
    entry = module.installed()
    if not entry or entry["problem"]:
        raise setup.SetupError(f"{client}: {setup.PLUGIN} is not in place after the install: {(entry or {}).get('problem') or 'nothing is there'}")
    return (f"{client}: {'updated' if before else 'installed'} {setup.PLUGIN} {entry['version']}" + note + said
            + "".join(f". {part}, so update it: until then the guard may refuse every call there" for part in old))


def _held(copy: Path) -> str:
    """What the copy there holds: 'whole' where it has each skill its release lists (Muse's manifest names them all), else 'some', or ''."""
    try:
        listed = json.loads((copy / ".muse-plugin" / "plugin.json").read_text("utf-8"))["capabilities"]["skills"]
        return "whole" if all((copy / skill["path"]).is_file() for skill in listed) else "some"
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def take(client: str, binary, dry_run: bool = False) -> list:
    """Take out what `install` named, then the release's copy once neither app uses it."""
    module, copy = MODULES[client], paths.plugin_copy()
    if not module.installed():
        return [f"{client}: {setup.PLUGIN} not installed"]
    if not dry_run:
        (_opencode if client == "opencode" else _antigravity)(binary, False)
        if not any(other.installed() for other in MODULES.values()):
            shutil.rmtree(copy, ignore_errors=True)
    return [f"{client}: {'would remove' if dry_run else 'removed'} {setup.PLUGIN}"]


def _write(client: str, edits: list) -> None:
    """Change each (file, the edit that gives its new text), all of them or none."""
    writes = []
    for path, edit in edits:
        try:
            text = path.read_bytes().decode("utf-8") if path.exists() else None
            new = edit(text or "")
        except ValueError as exc:
            raise setup.SetupError(f"{client}: {path} was left as it is, and nothing was installed: {exc}") from None
        if new != (text or ""):
            writes.append((path, new if new.strip() not in ("", "{}") else None, f"{client}-{path.name}", text))
    setup._write_all([w for w in writes if w[1] is not None or w[3] is not None], what=client)


def _opencode(binary, on: bool) -> str:
    """The settings first and the links last, or the other way round: the links are what OpenCode loads."""
    note = ""
    if not on:
        for link in opencode.links():
            link.unlink(missing_ok=True)
    elif any(os.path.lexists(link) and not link.is_symlink() for link in opencode.links()):
        raise setup.SetupError(f"opencode: {' or '.join(map(str, opencode.links()))} is a folder that setup did not make: move it, then run this again")
    _write("opencode", [(paths.opencode_dir("config") / "opencode.json", lambda text: opencode.settings(text, on))])
    if binary:
        ask = [binary, "service"]
        now = setup.run([*ask, "get", "env", opencode.LATE], 60)
        want = opencode.late(now.stdout.strip(), on) if not now.returncode else ""
        if now.returncode or want != now.stdout.strip():
            done = now if now.returncode else setup.run([*ask, *(["set", "env", opencode.LATE, want] if want else ["unset", "env", opencode.LATE])], 60)
            if done.returncode:
                raise setup.SetupError(f"opencode: the value its background service starts with could not be changed: {setup._tail(done)}")
            note = ". Its background service was stopped for that, and starts at the next use"
    for link, target in opencode.links().items() if on else ():
        link.parent.mkdir(parents=True, exist_ok=True)
        if os.path.realpath(link) != os.path.realpath(target):
            link.unlink(missing_ok=True)
            link.symlink_to(target)
    if binary and not note:
        reload(binary)
    return note


def reload(binary: str) -> None:
    """Have OpenCode's background service, where it runs, take the files in that are there now. A chat at work goes on."""
    if setup.run([binary, "service", "status"], 30).stdout.startswith("http"):
        setup.run([binary, "reload"], 60)


def _antigravity(binary, on: bool) -> str:
    folder, home = paths.antigravity_config(), str(paths.plugin_copy().parent)
    _write("antigravity", [
        (folder / "plugins.json", lambda text: antigravity.listed(text, home) if on else antigravity.unlisted(text, home)),
        (folder / "hooks.json", lambda text: antigravity.merged(text, antigravity.hooks_entry()) if on else antigravity.without(text))])
    return ""
