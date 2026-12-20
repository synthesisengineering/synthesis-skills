"""Install the Calendar Sync desktop app and CLI for the current user, from a pinned product release."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.client
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

VERSION = "0.1.0"
CLI = "synthesis-calendar-sync"
GUI = CLI + "-desktop"
APP = "Synthesis Calendar.app"
BASE = "https://github.com/synthesisengineering/synthesis-calendar-sync/releases/download"
MAX_ARCHIVE = 384 * 1024 * 1024


class InstallError(ValueError):
    pass


def run(argv: list) -> None:
    try:
        subprocess.run(argv, check=True, timeout=300)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise InstallError("Calendar Sync's platform installer did not finish successfully") from exc


def target() -> tuple[str, str]:
    system, machine = platform.system(), platform.machine().lower()
    arch = {"x86_64": "x86_64", "amd64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}.get(machine)
    if arch and system == "Darwin":
        return arch + "-apple-darwin", ".zip"
    if arch and system == "Linux":
        return arch + "-unknown-linux-gnu", ".tar.gz"
    if arch in ("x86_64", "aarch64") and system == "Windows":
        return "x86_64-pc-windows-msvc", "-setup.exe"  # the Windows ARM64 desktop supports x64 emulation
    raise InstallError(f"Calendar Sync has no release for {system} {machine}")


def checksum(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(256 * 1024), b""):
            value.update(block)
    return value.hexdigest()


class SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise InstallError("Calendar Sync download redirected outside HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, dest: Path, limit: int) -> None:
    opener = urllib.request.build_opener(SecureRedirect())
    for attempt in range(3):
        try:
            with opener.open(url, timeout=30) as source, dest.open("wb") as out:
                count = 0
                for block in iter(lambda: source.read(256 * 1024), b""):
                    count += len(block)
                    if count > limit:
                        raise InstallError("Calendar Sync release file exceeds its size limit")
                    out.write(block)
            return
        except urllib.error.HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                raise InstallError(f"Calendar Sync release download returned HTTP {exc.code} for {url}") from exc
        except (OSError, http.client.HTTPException) as exc:
            if attempt == 2:
                raise InstallError(f"Calendar Sync download could not finish: {exc}") from exc
        time.sleep(1 << attempt)


def download(folder: Path, stem: str, suffix: str) -> tuple[Path, str]:
    base = f"{BASE}/v{VERSION}/"
    manifest = folder / (stem + ".sha256")
    fetch(base + manifest.name, manifest, 32 * 1024)
    asset = folder / (stem + suffix)
    matches = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        found = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]([^/\\]+)", line)
        if found and found[2] == asset.name:
            matches.append(found[1].lower())
    if len(matches) != 1:
        raise InstallError(f"The release must list exactly one SHA256 for {asset.name}")
    fetch(base + asset.name, asset, MAX_ARCHIVE)
    if checksum(asset) != matches[0]:
        raise InstallError("Calendar Sync release checksum differs from its manifest")
    return asset, matches[0]


def member(name: str, roots: set[str]) -> PurePosixPath:
    clean = PurePosixPath(name)
    if (not clean.parts or clean.parts[0] not in roots or ".." in clean.parts or "\\" in name
            or any(ord(c) < 32 for c in name)):
        raise InstallError("Unexpected path in the Calendar Sync archive")
    return clean


def extract(asset: Path, stage: Path, stem: str, suffix: str) -> Path:
    total = 0
    if suffix == ".zip":
        with zipfile.ZipFile(asset) as archive:
            for item in archive.infolist():
                member(item.filename, {APP, "__MACOSX"})
                mode = stat.S_IFMT(item.external_attr >> 16)
                total += item.file_size
                if mode not in (0, stat.S_IFREG, stat.S_IFDIR) or total > MAX_ARCHIVE:
                    raise InstallError("Unexpected entry in the Calendar Sync app archive")
        # Preserve the signed app's resource forks and extended attributes.
        run(["/usr/bin/ditto", "-x", "-k", str(asset), str(stage)])
        return stage / APP
    with tarfile.open(asset, "r:gz") as archive:
        for item in archive:
            path = stage / member(item.name, {stem})
            total += item.size
            if total > MAX_ARCHIVE or not (item.isdir() or item.isfile()):
                raise InstallError("Unexpected entry in the Calendar Sync Linux archive")
            if item.isdir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(item) as src, path.open("xb") as out:
                    shutil.copyfileobj(src, out)
                path.chmod(0o755 if item.mode & 0o111 else 0o644)
    return stage / stem


def fingerprint(root: Path) -> str:
    """Include all names, bytes and symlink targets before reusing or removing a managed installation."""
    value = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            content = "link:" + os.readlink(path)
        elif path.is_file():
            content = checksum(path)
        elif path.is_dir():
            content = "dir"
        else:
            raise InstallError(f"Unexpected item under the managed Calendar Sync folder: {rel}")
        value.update(json.dumps([rel, stat.S_IMODE(path.lstat().st_mode), content], ensure_ascii=True).encode("ascii"))
    return value.hexdigest()


def save(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as out:
        tmp = Path(out.name)
        try:
            json.dump(record, out, sort_keys=True)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def load(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError("expected a record")
        if "enabled" in value and type(value["enabled"]) is not bool:
            raise ValueError("invalid preference")
        return value
    except (ValueError, UnicodeError) as exc:
        raise InstallError(f"Calendar Sync installation record is unreadable: {path}") from exc


@contextlib.contextmanager
def locked(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "calendar-sync.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            if handle.tell() == 0:
                handle.write(b" ")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield


def layout(target_name: str) -> tuple[Path, dict, list]:
    user = Path.home()
    if target_name.endswith("msvc"):
        local = Path(os.environ.get("LOCALAPPDATA") or user / "AppData/Local")
        app = local / "Programs/Synthesis Calendar"
        return app, {}, [app, local / "Programs/Synthesis Calendar Sync"]
    commands = user / ".local/bin"
    if target_name.endswith("darwin"):
        lib = user / "Library/Application Support/Synthesis Work/Programs/Calendar Sync"
        app = user / "Applications" / APP
        links = {app: ".", commands / CLI: f"Contents/MacOS/{CLI}"}
        candidates = [folder / title for folder in (app.parent, Path("/Applications"))
                      for title in (APP, "Synthesis Calendar Sync.app")]
        return lib, links, candidates
    data = Path(os.environ.get("XDG_DATA_HOME") or user / ".local/share")
    if not data.is_absolute():
        raise InstallError("Calendar Sync requires an absolute XDG_DATA_HOME")
    lib = data / "synthesis-work/programs/calendar-sync"
    links = {commands / CLI: f"bin/{CLI}", commands / GUI: f"bin/{GUI}",
             data / "applications/org.synthesiswork.CalendarSync.desktop": "launcher.desktop",
             data / "icons/hicolor/256x256/apps/org.synthesiswork.CalendarSync.png": "calendar-sync.png"}
    return lib, links, [data / CLI]


def binaries(root: Path, name: str) -> list[Path]:
    if name.endswith("darwin"):
        return [root / "Contents/MacOS" / v for v in (CLI, GUI)]
    if name.endswith("msvc"):
        return [root / (v + ".exe") for v in (CLI, GUI)]
    return [root / "bin" / v for v in (CLI, GUI)]


def independent(paths: list, name: str) -> bool:
    for path in paths:
        if name.endswith("linux-gnu"):
            pair = [path / CLI, path / GUI]
        else:
            pair = binaries(path, name)
        if path.exists() or path.is_symlink():
            if all(p.is_file() for p in pair):
                return True
            raise InstallError(f"Calendar Sync found an existing, incomplete installation at {path}")
    found = shutil.which(CLI)
    if found:
        command = Path(found).resolve()
        sibling = command.with_name(GUI + (".exe" if name.endswith("msvc") else ""))
        if not sibling.is_file():
            raise InstallError(f"Another installation owns {command}; its desktop app is missing")
        return True
    return False


def version_dir(base: Path, version: str, name: str) -> Path:
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise InstallError("Invalid version in the Calendar Sync installation record")
    suffix = ".app" if name.endswith("darwin") else ""
    return base / f"{CLI}-{version}-{name}{suffix}"


def desktop_line(path: Path) -> str:
    text = str(path)
    if any(c in text for c in "\r\n\0"):
        raise InstallError("Calendar Sync cannot make a desktop shortcut for this path")
    for char in ('\\', '"', '`', '$'):
        text = text.replace(char, '\\' + char)
    return 'Exec="' + text.replace('%', '%%') + '"'


def links_ready(links: dict, current: Path, old: Path | None, apply=False) -> bool:
    done = True
    for link, rel in links.items():
        dest = current / rel
        actual = Path(os.readlink(link)) if link.is_symlink() else None
        if actual == dest:
            continue
        if os.path.lexists(link) and not (old is not None and actual == old / rel):
            raise InstallError(f"Calendar Sync cannot replace a shortcut owned by another installation: {link}")
        done = False
        if apply:
            link.parent.mkdir(parents=True, exist_ok=True)
            if actual is None:
                link.symlink_to(dest)
                continue
            with tempfile.TemporaryDirectory(dir=link.parent, prefix=".calendar-link-") as tmp:
                new_link = Path(tmp) / "link"
                new_link.symlink_to(dest)
                if not link.is_symlink() or Path(os.readlink(link)) != actual:
                    raise InstallError(f"Calendar Sync shortcut changed during installation: {link}")
                os.replace(new_link, link)
    return done


def ensure(record_path: Path, selected: bool | None = None, dry_run: bool = False) -> str:
    if dry_run:
        return reconcile(record_path, selected, True)
    with locked(record_path.parent):
        return reconcile(record_path, selected, False)


def reconcile(record_path: Path, selected: bool | None, dry_run: bool) -> str:
    record = load(record_path)
    enabled = record.get("enabled", True) if selected is None else selected
    if not enabled:
        if selected is False and not dry_run:
            save(record_path, {**record, "enabled": False})
        return "Calendar Sync: skipped by your installation preference."
    name, suffix = target()
    base, links, candidates = layout(name)
    owned = record.get("target")
    if owned and (owned != name or record.get("base") != str(base)):
        raise InstallError("Calendar Sync's managed install belongs to another OS, architecture or user location")
    if not owned and independent(candidates, name):
        if selected is True and not dry_run and not record.get("enabled", True):
            save(record_path, {**record, "enabled": True})
        return "Calendar Sync: kept your independently installed app and CLI."
    windows = name.endswith("msvc")
    root = base if windows else version_dir(base, VERSION, name)
    old = (base if windows else version_dir(base, record["version"], name)) if owned and record.get("version") else None
    if old and record.get("phase") == "ready" and os.path.lexists(old):
        if not old.is_dir() or old.is_symlink() or fingerprint(old) != record.get("fingerprint"):
            raise InstallError(f"Calendar Sync keeps the managed folder that changed independently: {old}")
        if old.name == root.name and record["version"] == VERSION and links_ready(links, root, old):
            if selected is True and not dry_run and not record.get("enabled", True):
                save(record_path, {**record, "enabled": True})
            return f"Calendar Sync {VERSION}: desktop app and CLI are installed."
        if tuple(map(int, record["version"].split("."))) > tuple(map(int, VERSION.split("."))):
            return f"Calendar Sync: kept the newer managed release {record['version']}."
    if not windows:
        links_ready(links, root, old)
    if dry_run:
        return f"Calendar Sync: would install the desktop app and CLI {VERSION} for {name} in your account (skip with --no-calendar-sync)."
    stem = f"{CLI}-{VERSION}-{name}"
    pending = {**record, "enabled": True, "target": name, "base": str(base), "phase": "installing"}
    with tempfile.TemporaryDirectory(prefix="synthesis-calendar-download-") as tmp:
        asset, digest = download(Path(tmp), stem, suffix)
        if windows:
            save(record_path, pending)
            run([str(asset), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", f"/DIR={root}"])
        else:
            base.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=base, prefix=".calendar-stage-") as folder:
                try:
                    payload = extract(asset, Path(folder), stem, suffix)
                except (tarfile.TarError, zipfile.BadZipFile) as exc:
                    raise InstallError("Calendar Sync release archive is unreadable") from exc
                if not all(p.is_file() and not p.is_symlink() for p in binaries(payload, name)):
                    raise InstallError("The Calendar Sync archive must include the desktop app and CLI")
                if suffix == ".tar.gz":
                    text = (payload / "calendar-sync.desktop").read_text(encoding="utf-8").splitlines()
                    if sum(line.startswith("Exec=") for line in text) != 1:
                        raise InstallError("Calendar Sync archive lacks its desktop launcher")
                    (payload / "launcher.desktop").write_text("\n".join(
                        desktop_line(root / "bin" / GUI) if line.startswith("Exec=") else line for line in text
                    ) + "\n", encoding="utf-8")
                staged = fingerprint(payload)
                if os.path.lexists(root) and (root.is_symlink() or not root.is_dir() or fingerprint(root) != staged):
                    raise InstallError(f"Calendar Sync keeps the different files already at {root}")
                pending.update(proposed_version=VERSION, proposed_fingerprint=staged)
                save(record_path, pending)
                if not root.exists():
                    payload.rename(root)
            links_ready(links, root, old, apply=True)
        if not all(p.is_file() and not p.is_symlink() for p in binaries(root, name)):
            raise InstallError("Calendar Sync could not verify the installed desktop app and CLI")
        signature = fingerprint(root)
        releases = {} if windows else record.get("releases", {})
        save(record_path, {"enabled": True, "target": name, "base": str(base), "phase": "ready", "version": VERSION,
                           "fingerprint": signature, "release_sha256": digest, "releases": {**releases, VERSION: signature}})
    return f"Calendar Sync {VERSION}: installed the desktop app and CLI for your account."


def remove(record_path: Path, dry_run=False) -> str:
    if not record_path.exists():
        return "Calendar Sync: no ecosystem-managed installation to remove."
    guard = contextlib.nullcontext() if dry_run else locked(record_path.parent)
    with guard:
        record = load(record_path)
        if not record.get("target"):
            return "Calendar Sync: no ecosystem-managed installation to remove."
        name = target()[0]
        base, links, _ = layout(name)
        if name != record["target"] or str(base) != record.get("base"):
            raise InstallError("Calendar Sync's installation record belongs to another location")
        windows = name.endswith("msvc")
        releases = dict(record.get("releases", {}))
        if record.get("phase") == "installing":
            if not windows and record.get("proposed_fingerprint"):
                releases[record["proposed_version"]] = record["proposed_fingerprint"]
            elif base.exists():
                raise InstallError("Calendar Sync installation was interrupted. Rerun onboarding to verify the installed files.")
        roots = []
        for version, digest in releases.items():
            root = base if windows else version_dir(base, version, name)
            if not os.path.lexists(root):
                continue
            if root.is_symlink() or not root.is_dir() or fingerprint(root) != digest:
                raise InstallError(f"Calendar Sync keeps the managed folder that changed independently: {root}")
            roots.append(root)
        if dry_run:
            return "Calendar Sync: would remove the managed app and CLI and keep your calendar settings."
        if windows and roots:
            uninstallers = list(base.glob("unins[0-9][0-9][0-9].exe"))
            if len(uninstallers) != 1:
                raise InstallError("Could not identify the managed Windows uninstaller")
            run([str(uninstallers[0]), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
            if any(p.exists() for p in binaries(base, name)):
                raise InstallError("Windows still has the registered Calendar Sync executables")
        else:
            definitions = [Path.home() / "Library/LaunchAgents/org.synthesiswork.calendar-sync.plist",
                           Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user/synthesis-calendar-sync.service"]
            for root in roots:
                cli = binaries(root, name)[0]
                if any(p.is_file() and str(cli) in p.read_text(encoding="utf-8") for p in definitions):
                    run([str(cli), "service", "uninstall"])
            for link, rel in links.items():
                if link.is_symlink() and any(Path(os.readlink(link)) == root / rel for root in roots):
                    link.unlink()
            for root in roots:
                shutil.rmtree(root)  # computed release directory, with its entire saved fingerprint verified above
        record_path.unlink()
        return "Calendar Sync: removed the managed app and CLI. Your calendar settings are preserved."


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args(argv)
    state = Path(os.environ.get("SYNTHESIS_HOME") or Path.home() / ".synthesis/v5") / "install/calendar-sync.json"
    try:
        print(remove(state, args.dry_run) if args.remove else ensure(state, True, args.dry_run))
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
