"""A55: the release's closing check is the installed runtime's doctor, run through the launcher its install wrote.

A release runs the installed runtime's release tool, the release before the one it installs, and it ran its own doctor
in its own process: the older doctor judged the new install by its older rules, the older `waits_on_person` among them
(5.41.0 carries A54's fix to the Codex trust hash, and 5.40.0's doctor, run by 5.41.0's release, would report the Codex
guard trusted while Codex skips it). Now the release runs `<home>/bin/synthesis doctor --json` in a process of its own,
prints that doctor's checks with its own `doctor.report`, and counts as waiting on the person what that doctor says
waits (each check's `waits_on_person`; for an install of an older tag, which names none, its own rule). A doctor that
cannot start, does not finish, or prints no report it can read leaves the release not complete, on one line saying why.
"""

import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "skills" / "synthesis-onboarding" / "scripts", Path(__file__).resolve().parents[1] / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import release  # noqa: E402
from synthesis import doctor, install, paths  # noqa: E402

TRUST = "needs /hooks approval: pre_tool_use:0:0 untrusted"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "account"))
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "account" / ".synthesis" / "v5"))
    for key in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID", "SYNTHESIS_SESSION"):
        monkeypatch.delenv(key, raising=False)
    return paths.home()


def launcher(home: Path, printed: str = "", code: int = 0, said: str = "", sleep: int = 0) -> Path:
    """The home's `bin/synthesis`, stood in for: asked exactly `doctor --json`, it says `said` on stderr, prints `printed`
    and exits with `code`; with `sleep`, it only sleeps that long. Asked anything else, it exits 64 and prints nothing."""
    path, out, err = home / "bin" / "synthesis", home / "printed.txt", home / "said.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(printed, encoding="utf-8")
    err.write_text(said + "\n" * bool(said), encoding="utf-8")
    path.write_text("#!/bin/sh\n[ \"$*\" = \"doctor --json\" ] || exit 64\n" + (f"exec sleep {sleep}\n" if sleep else "")
                    + f"cat '{err}' >&2\ncat '{out}'\nexit {code}\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def report(*checks, field: bool = True) -> str:
    """What `synthesis doctor --json` prints for `checks`, each (status, name, detail[, waits]): with `field`, each with the
    installed doctor's `waits_on_person` (`waits`, else the doctor's own rule), else none, as a doctor before A55 prints."""
    rows = []
    for status, name, detail, *waits in checks:
        rows.append({"status": status, "name": name, "detail": detail, **({"waits_on_person": waits[0] if waits else
                     doctor.waits_on_person(doctor.Check(status, name, detail))} if field else {})})
    return json.dumps({"healthy": not any(row["status"] == "fail" for row in rows), "ms": 812, "checks": rows}, indent=1)


def rows(lines: list) -> list:
    """The report's lines after its summary, as `doctor.report` prints them, before any waiting line."""
    return [line for line in lines[1:] if not line.startswith("waiting on your approval")]


def waiting(lines: list) -> list:
    return [line for line in lines if line.startswith("waiting on your approval")]


# ---- the verdict, from the installed doctor's report -------------------------------------------------------------------

def test_a_healthy_installed_doctor_is_a_healthy_release_and_its_checks_are_printed(home):
    checks = [("ok", "runtime", "current -> ~/.synthesis/v5/releases/0123456789abcdef"), ("warn", "config", "missing")]
    launcher(home, report(*checks))
    healthy, lines = release.installed_doctor(home)
    assert healthy, lines
    assert lines[0].startswith("synthesis doctor: healthy (1 ok, 1 warn, 0 unknown, 0 fail, 0 info) in "), lines
    assert rows(lines) == doctor.report([doctor.Check(*c) for c in checks], 0).splitlines()[1:] and waiting(lines) == []


def test_a_failing_check_leaves_the_release_not_complete(home):
    launcher(home, report(("fail", "hook script", "~/.synthesis/v5/bin/synthesis-hook differs from what install writes; run "
                                                  "install"), ("ok", "runtime", "current")), code=1)
    healthy, lines = release.installed_doctor(home)
    assert not healthy and lines[0].startswith("synthesis doctor: 1 problem (") and waiting(lines) == []
    assert rows(lines)[0].split()[:3] == ["fail", "hook", "script"]


def test_a_check_failing_only_on_what_the_person_approves_in_a_harness_waits_and_does_not_hold_the_release(home):
    launcher(home, report(("fail", "codex hook trust", TRUST), ("ok", "runtime", "current")), code=1)
    healthy, lines = release.installed_doctor(home)
    assert healthy and waiting(lines) == [f"waiting on your approval (codex hook trust): {TRUST}"], lines
    assert lines[0].startswith("synthesis doctor: 1 problem (")  # the installed doctor's own report, as it said it


def test_what_waits_is_what_the_installed_doctor_says_not_this_tools_older_rule(home):
    """A newer doctor may wait on an approval this tool's rule does not know, and may no longer count one this tool's rule
    still would (A54's change to the Codex trust line is of that kind): its own word decides. Only a failing line waits."""
    newer = "approve the adapter in DeepSeek Harness: pre-tool-use"
    assert not doctor.waits_on_person(doctor.Check("fail", "dsh hook approval", newer))
    assert doctor.waits_on_person(doctor.Check("fail", "codex hook trust", TRUST))
    launcher(home, report(("fail", "dsh hook approval", newer, True), ("warn", "muse hook approval", "x", True)), code=1)
    healthy, lines = release.installed_doctor(home)
    assert healthy and waiting(lines) == [f"waiting on your approval (dsh hook approval): {newer}"], lines
    launcher(home, report(("fail", "codex hook trust", TRUST, False)), code=1)
    healthy, lines = release.installed_doctor(home)
    assert not healthy and waiting(lines) == [], lines


def test_an_install_of_an_older_tag_whose_doctor_names_no_waiting_is_judged_by_this_tools_own_rule(home):
    """Each of its cases through a whole release: test_skills_manager_release.py's approval test."""
    launcher(home, report(("fail", "codex hook trust", TRUST), ("ok", "runtime", "current"), field=False), code=1)
    healthy, lines = release.installed_doctor(home)
    assert healthy and waiting(lines) == [f"waiting on your approval (codex hook trust): {TRUST}"], lines
    launcher(home, report(("fail", "codex hook trust", "the installed plugin has no hooks/hooks.json"), field=False), code=1)
    healthy, lines = release.installed_doctor(home)
    assert not healthy and waiting(lines) == [], lines


# ---- fail closed: no verdict is no healthy release, said on one line ------------------------------------------------------

def _one_line(home, *said, seconds: float = 0) -> str:
    healthy, lines = release.installed_doctor(home, seconds=seconds or release.DOCTOR_SECONDS)
    assert not healthy and len(lines) == 1, lines
    assert lines[0].startswith(f"doctor: {doctor._short(home / 'bin' / 'synthesis')} doctor --json "), lines
    assert all(part in lines[0] for part in said), lines
    return lines[0]


def test_a_doctor_that_exits_with_no_report_leaves_the_release_not_complete(home):
    launcher(home, "", code=1, said="ImportError: cannot import name 'waits_on_person' from 'synthesis.doctor'")
    _one_line(home, "exited 1", "no report", "ImportError: cannot import name")
    launcher(home, "", code=0)
    _one_line(home, "exited 0", "no report")


@pytest.mark.parametrize("printed, why", [
    ('{"healthy": true, "ms": 3, "checks": [{"status": "ok", "name": "runtime"', "no report"),  # cut short
    ('{"healthy": true, "ms": 3}', "no checks"),
    ('{"healthy": true, "ms": 3, "checks": []}', "no checks"),
    ('{"healthy": true, "ms": 3, "checks": "runtime ok"}', "no checks"),
    ('[{"status": "ok", "name": "runtime", "detail": "current"}]', "no report"),  # a list where the report is an object
    ('{"checks": [{"status": "ok", "name": "runtime"}]}', "a check it cannot read"),  # no detail
    ('{"checks": [{"status": "ok", "name": "runtime", "detail": 3}]}', "a check it cannot read"),
    ('{"checks": [{"status": "passed", "name": "runtime", "detail": "current"}]}', "a check it cannot read"),  # a status it does not know
    ('{"checks": [{"status": "fail", "name": "codex hook trust", "detail": "x", "waits_on_person": "yes"}]}', "a check it cannot read"),
    ('{"checks": ["ok runtime current"]}', "a check it cannot read"),
])
def test_a_report_that_cannot_be_read_leaves_the_release_not_complete(home, printed, why):
    launcher(home, printed, code=0)
    _one_line(home, why)


@pytest.mark.parametrize("checks, code", [
    ([("fail", "hook script", "~/.synthesis/v5/bin/synthesis-hook differs from what install writes; run install")], 0),
    ([("fail", "codex hook trust", TRUST), ("ok", "runtime", "current")], 0),  # a wait fails the doctor all the same
    ([("ok", "runtime", "current")], 1),
    ([("ok", "runtime", "current")], 2),
    ([("fail", "hook script", "differs; run install")], 2),
], ids=["a failing check, exit 0", "only a wait, exit 0", "none failing, exit 1", "none failing, exit 2", "a failing check, exit 2"])
def test_a_report_its_own_exit_does_not_agree_with_leaves_the_release_not_complete(home, checks, code):
    """The doctor exits 1 where a check fails and 0 where none does (review round 1 of A55, finding 4): a report that reads
    but disagrees with the exit the doctor made gives no verdict, on its line."""
    launcher(home, report(*checks), code=code)
    expected = 1 if any(status == "fail" for status, *_ in checks) else 0
    _one_line(home, f"exited {code}", f"where the doctor exits {expected}")


def test_a_doctor_that_does_not_finish_leaves_the_release_not_complete(home):
    launcher(home, report(("ok", "runtime", "current")), sleep=30)
    _one_line(home, "did not finish within 2 s", seconds=2)


def test_release_timeout_closes_the_doctors_three_probe_groups(home, tmp_path):
    """Listings, version probes and app-server queries each own a group, separate from the doctor."""
    stop = tmp_path / "fixture-stop"
    probe = tmp_path / "probe"
    probe.write_text(f"""#!{sys.executable}
import json, os, subprocess, sys, time
from pathlib import Path
root = Path(__file__).parent
if sys.argv[1] == "worker":
    while not (root / "fixture-stop").exists():
        time.sleep(.03)
    sys.exit(0)
worker = subprocess.Popen([sys.executable, __file__, "worker"])
(root / (sys.argv[1] + '.json')).write_text(json.dumps([os.getpid(), worker.pid]))
worker.wait()
""", encoding="utf-8")
    probe.chmod(0o755)
    command = home / "bin" / "synthesis"
    command.parent.mkdir(parents=True, exist_ok=True)
    fixture = tmp_path / "doctor-fixture.py"
    fixture.write_text(f"""import sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, {str(ROOT)!r})
from synthesis import doctor
def checks(latest_ref=""):
    with ThreadPoolExecutor(max_workers=2) as pool:
        pool.submit(doctor._version_probe, {str(probe)!r}, 45)
        pool.submit(doctor.app_server_query, {str(probe)!r}, "skills/list", {{}}, 45)
        doctor._finish(doctor._start([{str(probe)!r}, 'listing']), timeout=45)
    return []
doctor.run_checks = checks
sys.exit(doctor.main(sys.argv[2:]))
""", encoding="utf-8")
    command.write_text(install.launcher_text(sys.executable, shlex.quote(str(fixture)), home=home), encoding="utf-8")
    command.chmod(0o755)
    outsider = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        _one_line(home, "did not finish within 12 s", seconds=12)
        pids = [pid for name in ("listing", "--version", "app-server")
                for pid in json.loads((tmp_path / (name + ".json")).read_text())]
        for pid in pids:
            with pytest.raises(ProcessLookupError):
                for _ in range(50):
                    os.kill(pid, 0)
                    time.sleep(.02)
        assert outsider.poll() is None
    finally:
        stop.touch()  # also closes all fixture workers when this regression runs on the old release
        outsider.terminate()
        outsider.wait(timeout=5)


def test_a_launcher_that_is_not_there_leaves_the_release_not_complete(home):
    _one_line(home, "could not start")


def test_the_closing_check_runs_the_homes_own_launcher_with_exactly_those_words(home):
    """What runs is the launcher install wrote, which runs the installed runtime's own code, never this process's doctor."""
    ran = []

    def run(argv, timeout, **kwargs):
        ran.append((argv, timeout))
        return subprocess.CompletedProcess(argv, 0, report(("ok", "runtime", "current")), "")
    assert release.installed_doctor(home, run=run)[0]
    assert ran == [([str(home / "bin" / "synthesis"), "doctor", "--json"], release.DOCTOR_SECONDS)]


# ---- in the release: the verdict decides whether it is complete ------------------------------------------------------------

@pytest.fixture
def staged(tmp_path, home, monkeypatch):
    """Every stage before the closing check stood in for, as the release's other tests stand them in: the clone is v5.1.0."""
    clone = tmp_path / "clone"
    clone.mkdir()
    monkeypatch.setattr(release, "preflight", lambda repo, **k: ("5.1.0", "a" * 40, []))
    monkeypatch.setattr(release, "fresh_clone", lambda sha, **k: clone)
    monkeypatch.setattr(release, "manifest_version", lambda repo: ("5.1.0", "the manifests agree"))
    monkeypatch.setattr(release, "runtime_listing", lambda clone, sha: {})
    monkeypatch.setattr(release, "hold_train", lambda repo, session, version: "train")
    monkeypatch.setattr(release.board, "release", lambda session, paths: None)
    monkeypatch.setattr(release, "publish", lambda repo, version, dry_run: ["pushed"])
    monkeypatch.setattr(release, "github_release", lambda repo, version, dry_run: ["github"])
    monkeypatch.setattr(release, "homebrew_formula", lambda repo, version, dry_run: (["tap: nothing to move"], None))
    monkeypatch.setattr(release, "install_and_verify", lambda *a: (["installed"], {"codex": tmp_path}, ["codex"]))
    monkeypatch.setattr(release, "clone_problems", lambda *a: [])
    monkeypatch.setattr(release.install, "install", lambda source, **k: "synthesis runtime 0123456789abcdef at current")
    # Since A47 the release declares Codex's hooks after the runtime's install, from the folder it verified (here a
    # stand-in with no hooks.json); this test is the closing check's, so that step is stood in for as declared
    monkeypatch.setattr(release, "installed_codex_hooks", lambda home, root: (True, ["codex hooks: already declared"]))
    monkeypatch.setattr(release.doctor, "run_checks", lambda *a, **k: pytest.fail("the release ran its own doctor in its own process"))
    return tmp_path


@pytest.mark.parametrize("printed, code, complete, waits", [
    (report(("fail", "codex hook trust", TRUST), ("ok", "runtime", "current")), 1, True, True),
    (report(("fail", "codex hook trust", TRUST, False), ("ok", "runtime", "current")), 1, False, False),
    (report(("ok", "runtime", "current")), 0, True, False),
    ("Traceback (most recent call last):\n", 1, False, False),
], ids=["what waits on the person", "the installed doctor's own word", "healthy", "no report"])
def test_the_release_is_complete_only_on_the_installed_doctors_verdict(staged, home, capsys, printed, code, complete, waits):
    launcher(home, printed, code=code)
    assert release.main(["--repo-root", str(staged), "--session", "s1"]) == (0 if complete else 1)
    out = capsys.readouterr().out
    assert ("release complete: v5.1.0" if complete else "release NOT complete: v5.1.0") in out
    assert (f"waiting on your approval (codex hook trust): {TRUST}" in out) == waits
    assert out.index("synthesis runtime 0123456789abcdef") < out.index("doctor")  # after the runtime it installed
