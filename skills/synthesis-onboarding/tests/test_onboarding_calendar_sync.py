"""The normal setup path installs and verifies a matching native desktop app and CLI."""
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

import calendar_sync_install as native
import setup
import workspace

LINUX = "x86_64-unknown-linux-gnu"
MAC = "aarch64-apple-darwin"
WINDOWS = "x86_64-pc-windows-msvc"


def release(name=LINUX, kind=".tar.gz"):
    stem = f"{native.CLI}-{native.VERSION}-{name}"
    buffer = io.BytesIO()
    if kind == ".tar.gz":
        files = {"bin/" + binary: (f"#!/bin/sh\nprintf '%s\\n' '{binary} {native.VERSION}'\n".encode(), 0o755)
                 for binary in (native.CLI, native.GUI)}
        files.update({"calendar-sync.desktop": (b"[Desktop Entry]\nExec=synthesis-calendar-sync-desktop\n", 0o644),
                      "calendar-sync.png": (b"test icon", 0o644), "LICENSE": (b"test license", 0o644)})
        with tarfile.open(fileobj=buffer, mode="w:gz") as out:
            for rel, (content, mode) in files.items():
                item = tarfile.TarInfo(stem + "/" + rel)
                item.size, item.mode = len(content), mode
                out.addfile(item, io.BytesIO(content))
    elif kind == ".zip":
        with zipfile.ZipFile(buffer, "w") as out:
            for binary in (native.CLI, native.GUI):
                item = zipfile.ZipInfo("Synthesis Calendar.app/Contents/MacOS/" + binary)
                item.external_attr = (stat.S_IFREG | 0o755) << 16
                out.writestr(item, "#!/bin/sh\nexit 0\n")
            out.writestr("Synthesis Calendar.app/Contents/Info.plist", "<plist/>")
    else:
        buffer.write(b"synthetic Windows installer for subprocess fixture")
    asset = stem + kind
    data = buffer.getvalue()
    return {asset: data, stem + ".sha256": f"{hashlib.sha256(data).hexdigest()}  {asset}\n".encode()}


def transport(monkeypatch, name=LINUX, kind=".tar.gz"):
    files, seen = release(name, kind), []
    monkeypatch.setattr(native, "target", lambda: (name, kind))
    monkeypatch.setenv("PATH", os.pathsep.join(["/bin", "/usr/bin"]))
    def fetch(url, dest, limit):
        assert url.startswith(native.BASE + "/v" + native.VERSION + "/")
        filename = url.rsplit("/", 1)[-1]
        seen.append(filename)
        assert len(files[filename]) <= limit
        dest.write_bytes(files[filename])
    monkeypatch.setattr(native, "fetch", fetch)
    return files, seen


def ecosystem(monkeypatch):
    monkeypatch.setattr(setup.doctor, "find_client", lambda client: "/bin/true")
    monkeypatch.setattr(setup, "install_runtime", lambda *a: ["runtime ready"])
    monkeypatch.setattr(setup, "setup_plugins", lambda *a: (["plugins ready"], False))
    monkeypatch.setattr(setup, "stage_sandbox", lambda *a, **kw: [])
    monkeypatch.setattr(setup, "first_config", lambda *args: [])
    monkeypatch.setattr(workspace, "add_brief", lambda *args: [])
    return ["--clients", "claude", "--no-input"]


def receipt():
    return setup.paths.install_dir() / "calendar-sync.json"


def test_full_onboarding_installs_the_pair_and_reruns_without_download(monkeypatch):
    _, fetched = transport(monkeypatch)
    args = ecosystem(monkeypatch)
    assert setup.main([*args, "--dry-run"]) == 0
    assert not receipt().exists() and not fetched
    assert setup.main(args) == 0
    base, links, _ = native.layout(LINUX)
    app = native.version_dir(base, native.VERSION, LINUX)
    assert all(link.resolve() == app / rel for link, rel in links.items())
    cli, gui = native.binaries(app, LINUX)
    assert native.VERSION in subprocess.check_output([str(cli), "--version"], text=True)
    assert os.access(gui, os.X_OK)
    assert str(gui) in (app / "launcher.desktop").read_text()
    assert json.loads(receipt().read_text())["release_sha256"]
    assert len(fetched) == 2
    assert setup.main(args) == 0 and len(fetched) == 2
    assert setup.main(["plugin", *args]) == 0 and len(fetched) == 2


def test_persistent_optout_and_runtime_consent(monkeypatch):
    _, fetched = transport(monkeypatch)
    args = ecosystem(monkeypatch)
    assert setup.main([*args, "--no-calendar-sync"]) == 0
    assert setup.main(args) == 0 and not fetched
    def refused(*args):
        raise setup.install.Unapproved("runtime consent required")
    monkeypatch.setattr(setup, "install_runtime", refused)
    monkeypatch.setattr(setup, "runtime_runs", lambda: False)
    assert setup.main([*args, "--calendar-sync"]) == 1 and not fetched
    monkeypatch.setattr(setup, "install_runtime", lambda *args: [])
    assert setup.main([*args, "--calendar-sync"]) == 0 and len(fetched) == 2


def test_integrity_failure_installs_nothing_and_can_be_retried(monkeypatch):
    files, _ = transport(monkeypatch)
    archive = next(name for name in files if name.endswith(".tar.gz"))
    good = files[archive]
    files[archive] = b"incomplete"
    with pytest.raises(native.InstallError, match="checksum"):
        native.ensure(receipt())
    assert not receipt().exists()
    files[archive] = good
    native.ensure(receipt())
    assert json.loads(receipt().read_text())["phase"] == "ready"


def test_partial_install_recovers_and_uninstall_preserves_user_state(monkeypatch, isolated):
    transport(monkeypatch)
    save_links = native.links_ready
    def interrupt(links, current, old, apply=False):
        if apply:
            raise OSError("fixture interrupted")
        return save_links(links, current, old, apply)
    monkeypatch.setattr(native, "links_ready", interrupt)
    with pytest.raises(OSError, match="interrupted"):
        native.ensure(receipt())
    assert json.loads(receipt().read_text())["phase"] == "installing"
    monkeypatch.setattr(native, "links_ready", save_links)
    native.ensure(receipt())
    data = isolated / "calendar-user-data"
    data.write_text("user preferences")
    _, links, _ = native.layout(LINUX)
    cli_link = isolated / ".local/bin" / native.CLI
    replacement = isolated / "separately-installed-cli"
    replacement.touch()
    cli_link.unlink()
    cli_link.symlink_to(replacement)
    native.remove(receipt(), dry_run=True)
    assert all(link.is_symlink() for link in links)
    native.remove(receipt())
    assert data.read_text() == "user preferences" and cli_link.resolve() == replacement
    assert not receipt().exists() and all(not p.is_symlink() for p in links if p != cli_link)


def test_independent_and_modified_installations_are_preserved(monkeypatch):
    _, seen = transport(monkeypatch)
    _, _, candidates = native.layout(LINUX)
    standalone = candidates[0]
    standalone.mkdir(parents=True)
    for binary in (native.CLI, native.GUI):
        (standalone / binary).write_text(binary)
    assert "independently" in native.ensure(receipt()) and not seen
    assert not receipt().exists()
    standalone.rename(standalone.with_suffix(".saved"))
    native.ensure(receipt())
    base, _, _ = native.layout(LINUX)
    cli = native.binaries(native.version_dir(base, native.VERSION, LINUX), LINUX)[0]
    cli.write_text("user supplied program")
    with pytest.raises(native.InstallError, match="changed independently"):
        native.ensure(receipt())
    with pytest.raises(native.InstallError, match="changed independently"):
        native.remove(receipt())
    assert cli.read_text() == "user supplied program"


@pytest.mark.parametrize("target,suffix", [(MAC, ".app"), (WINDOWS, "")])
@pytest.mark.parametrize("title", ["Synthesis Calendar", "Synthesis Calendar Sync"])
def test_keep_the_independently_installed_desktop_and_cli(monkeypatch, isolated, target, suffix, title):
    monkeypatch.setenv("LOCALAPPDATA", str(isolated / "AppData/Local"))
    _, seen = transport(monkeypatch, target, ".zip" if suffix else "-setup.exe")
    parent = isolated / ("Applications" if suffix else "AppData/Local/Programs")
    original = parent / (title + suffix)
    base, links, candidates = native.layout(target)
    assert original in candidates
    if suffix:
        assert Path("/Applications") / (title + suffix) in candidates
        assert isolated / "Applications/Synthesis Calendar.app" in links
    for binary in native.binaries(original, target):
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.write_bytes(b"independently installed")
    # Do not inspect real system applications.
    local = [p for p in candidates if p.parent == parent]
    monkeypatch.setattr(native, "layout", lambda name: (base, links, local))
    assert "independently" in native.ensure(receipt())
    assert not seen and not receipt().exists()
    assert all(p.read_bytes() == b"independently installed" for p in native.binaries(original, target))


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS unpacks real signed bundles with ditto")
def test_macos_installs_a_finder_app_and_cli_from_a_real_zip(monkeypatch, isolated):
    transport(monkeypatch, MAC, ".zip")
    native.ensure(receipt())
    app = isolated / "Applications" / "Synthesis Calendar.app"
    assert app.resolve().suffix == ".app"
    assert all(os.access(p, os.X_OK) for p in native.binaries(app, MAC))
    assert (isolated / ".local/bin" / native.CLI).resolve() == native.binaries(app.resolve(), MAC)[0]
    native.remove(receipt())
    assert not os.path.lexists(app)


def test_windows_uses_verified_current_user_installer_and_uninstaller(monkeypatch, isolated):
    _, fetched = transport(monkeypatch, WINDOWS, "-setup.exe")
    monkeypatch.setenv("LOCALAPPDATA", str(isolated / "AppData/Local"))
    root, _, _ = native.layout(WINDOWS)
    assert root == isolated / "AppData/Local/Programs/Synthesis Calendar"
    called = []
    def native_exe(args):
        called.append(args)
        if args[0].endswith("-setup.exe"):
            assert args[-1] == "/DIR=" + str(root)
            root.mkdir(parents=True)
            for binary in (*native.binaries(root, WINDOWS), root / "unins000.exe"):
                binary.write_bytes(b"fixture payload")
        else:
            assert args[0] == str(root / "unins000.exe")
            for path in root.iterdir():
                path.unlink()
    monkeypatch.setattr(native, "run", native_exe)
    native.ensure(receipt())
    native.ensure(receipt())
    assert len(fetched) == 2 and len(called) == 1 and "/VERYSILENT" in called[0]
    native.remove(receipt())
    assert len(called) == 2 and not receipt().exists()
