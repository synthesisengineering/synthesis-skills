"""Three rules for the whole test run, core and skills alike.

An interpreter may keep its compiled code under one folder of the person's own instead of beside each source file:
Apple's Python does, under ~/Library/Caches. The installer compiles a runtime where the interpreter that installs
looks for compiled code, and a test's runtime lives in a temporary folder, so under such an interpreter every test
that installs would leave compiled files for a path that no longer exists in the person's cache. This run keeps its
compiled code under a temporary folder of its own instead: this process, and each one started with its environment.

A rituals state folder named in the shell that starts the run is the person's own, with their config in it. No
test reads it: the name is taken out before each test, and a test that needs one names its own (2026-11-13, a
review: sixteen core tests failed under such a shell, and a skill's test read the config it found there).

The system starts no second sandbox inside a first, and a self-hosted Mac's runner is inside one. A test that starts a
sandbox of its own asks for `need_sandbox`; a job there leaves those tests to a job on GitHub's machine that runs only
them (SYNTHESIS_SANDBOX_TESTS), and a browser test starts Chrome's headless shell there without the shell's own
(`headless_shell_flags`). Both go by the kernel's answer (2026-12-20: 17 browser tests failed inside that sandbox, 46
sandbox tests could not start and four skipped themselves).
"""
import json
import os
import re
import sys
from pathlib import Path

import pytest


@pytest.fixture
def recipient_check_files(tmp_path):
    """Supply synthetic editorial readings to tests that exercise a later stage of a send."""
    from synthesis.recipient_review import Draft, OPENING

    def capture(recipients, text, attachment=None, prior=None, routing=None):
        if not recipients or not text.strip() or "\0" in text:
            return (None, None)
        current = {"body": text, "recipients": {who: list(prior or []) for who in recipients}, **(routing or {})}
        if attachment:
            current["attachment_names"] = [attachment["name"]]
        word = re.search(r"\w+", Draft(current).opening[1]).group(0)  # the opening's first word, for a reader new to it
        current["introduction"] = {**{key: [word] for key in OPENING}, "names": {}}
        draft = Draft(current)
        reading = {key: {"answer": "The fixture message's own words.", "quote": word} for key in OPENING}
        reading.update(action={"answer": "No separate action specified.", "quote": None},
                       event_status={"answer": "No event specified.", "quote": None},
                       usable={"answer": "It tells of no work done for them.", "quote": None},
                       names={"answer": "No name is new here.", "defined": {}}, example={"answer": "None.", "quote": None})
        evidence = {"draft_sha256": draft.digest, "readings": {
            who: {"view_sha256": view["view_sha256"], "verdict": "ready",
                  "reading": {key: reading[key] for key in view["questions"]}}
            for who, view in ((who, draft.reader_view(who)) for who in recipients)}}
        paths = (tmp_path / "current-draft.json", tmp_path / "recipient-readings.json")
        for path, data in zip(paths, (current, evidence)):
            path.write_text(json.dumps(data), encoding="utf-8")
        return tuple(str(path) for path in paths)

    return capture


def in_a_sandbox():
    """The kernel's answer for this run: True inside the operating system's sandbox, False outside, None where it cannot
    be asked (macOS answers). Where the run was started proves nothing."""
    from synthesis import sandbox
    return sandbox.in_sandbox()


@pytest.fixture
def need_sandbox():
    """For a test that starts a sandbox of its own or runs `ps` (setuid: refused inside one by default): inside one already it skips, and fails where CI requires the sandbox."""
    if in_a_sandbox() is True:
        why = "this run is already inside a sandbox, and the system starts no second one"
        if os.environ.get("SYNTHESIS_REQUIRE_SANDBOX") == "1":
            pytest.fail(f"SYNTHESIS_REQUIRE_SANDBOX=1 but {why}")
        pytest.skip(why)


@pytest.fixture
def headless_shell_flags():
    """What a browser test adds as it starts Chrome's headless shell: --no-sandbox inside a sandbox, where the shell's
    own would be a second one, and nothing anywhere else. Never on GitHub's machines, whatever the kernel answers there."""
    return ["--no-sandbox"] if in_a_sandbox() is True and os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted" else []


@pytest.fixture
def browser_tool_prints():
    """What Claude in Chrome's page-script tool prints for a script's result, as a function of that result.

    Read in the extension's versions 1.0.94 to 1.0.122 and seen live on 2026-12-23. It judges each string alone: one
    that looks like a key, or holds `=` with `;` or `&`, comes back as [BLOCKED: ...], and one over 1,000 characters is
    cut. Of a list it keeps the first 100 items, of an object five levels, and of the whole 51,200 characters. A script
    that returned its report as one JSON string lost all past the first 1,000."""
    withheld = (("Cookie/query string data", lambda s: "=" in s and (";" in s or "&" in s)),
                ("JWT token", re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+").fullmatch),
                ("Base64 encoded data", re.compile(r"[A-Za-z0-9+/]{20,}={0,2}").fullmatch),
                ("Hex credential", re.compile(r"[a-fA-F0-9]{32,}").fullmatch))
    key = re.compile(r"password|token|secret|api[_-]?key|auth|credential|private[_-]?key|access[_-]?key|bearer|session", re.I)

    def cut(text, limit, mark):
        units = text.encode("utf-16-le", "surrogatepass")  # the page counts UTF-16 units
        return text if len(units) <= 2 * limit else units[:2 * limit].decode("utf-16-le", "replace") + mark

    def kept(value, depth=0):
        if depth > 5:
            return "[TRUNCATED: Max depth exceeded]"
        if isinstance(value, str):
            why = next((says for says, judge in withheld if judge(value)), None)
            return f"[BLOCKED: {why}]" if why else cut(value, 1000, "[TRUNCATED: a string stops at 1,000 characters]")
        if isinstance(value, dict):
            return {name: "[BLOCKED: Sensitive key]" if key.search(name) else kept(item, depth + 1) for name, item in value.items()}
        if isinstance(value, list):
            more = [f"[TRUNCATED: {len(value) - 100} more items]"] if len(value) > 100 else []
            return [kept(item, depth + 1) for item in value[:100]] + more
        return value

    def printed(value):
        text = kept(value) if isinstance(value, str) else json.dumps(kept(value), indent=2, ensure_ascii=False)
        return cut(text, 51200, "\n[OUTPUT TRUNCATED: Exceeded 50KB limit]")

    return printed


def the_sandbox_job_loads(path) -> bool:
    """Whether the job that runs only the sandbox tests loads this file: one that names the fixture, or any of a skill that does."""
    root = Path(__file__).resolve().parent
    folder, *rest = Path(path).resolve().relative_to(root).parts
    files = (root / folder / rest[0]).rglob("*.py") if folder == "skills" else [path]
    return any("need_sandbox" in Path(file).read_text(encoding="utf-8") for file in files)


def pytest_collection_modifyitems(config, items):
    """SYNTHESIS_SANDBOX_TESTS=elsewhere leaves out the tests that ask for need_sandbox and =only runs no others, so two
    jobs that say one each run every test once. The run's last lines say how many, and the kernel's answer."""
    where = os.environ.get("SYNTHESIS_SANDBOX_TESTS", "")
    if where not in ("", "only", "elsewhere"):
        raise pytest.UsageError(f"SYNTHESIS_SANDBOX_TESTS is {where!r}: say only or elsewhere, or leave it unset")
    if not where:
        return
    kept, left = [], []
    for item in items:
        (kept if ("need_sandbox" in getattr(item, "fixturenames", ())) == (where == "only") else left).append(item)
    lost = [item.nodeid for item in left if where == "elsewhere" and not the_sandbox_job_loads(item.path)]
    if lost:
        raise pytest.UsageError("no job would run " + ", ".join(lost[:5]) + ": the job that runs the sandbox tests loads the files that "
                                "name need_sandbox, and this one takes it through a fixture of another file. Name it in the test's own")
    items[:] = kept
    config.hook.pytest_deselected(items=left)
    count = f"only these {len(kept)} run here" if where == "only" else f"{len(left)} left to the job that runs only them"
    kernel = {True: "is inside a sandbox", False: "is in no sandbox"}.get(in_a_sandbox(), "cannot be asked about a sandbox")
    config.sandbox_tests_line = f"sandbox tests: {count}; the kernel says this run {kernel}"


def pytest_terminal_summary(terminalreporter, config):
    if getattr(config, "sandbox_tests_line", ""):
        terminalreporter.write_line(config.sandbox_tests_line)


@pytest.fixture(autouse=True)
def no_rituals_folder_from_the_shell(monkeypatch):
    monkeypatch.delenv("RITUAL_STATE_DIR", raising=False)


@pytest.fixture(autouse=True)
def no_synthesis_home_of_this_mac(tmp_path, monkeypatch):
    """No test, a skill's included, reads this Mac's synthesis home: its config names the person's sessions repos, which
    hold every Mac's ritual history since 5.20.0, and seven ritual tests read it there once the hourly sync had written
    it (5.20.1). The core's tests set the same folder; a skill's own test may set another."""
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "synthesis-home"))
    monkeypatch.setenv("SYNTHESIS_WORKSPACES", str(tmp_path / "workspaces"))  # nor its workspaces' ritual settings (5.28.1)


@pytest.fixture(autouse=True)
def no_desktop_sessions_of_this_mac(tmp_path, monkeypatch):
    """No test, a skill's included, reads the desktop app's agent-mode sessions of the Mac it runs on (the review of
    5.18.0: only the core's tests named a folder of their own)."""
    monkeypatch.setenv("SYNTHESIS_CLAUDE_DESKTOP_DIR", str(tmp_path / "harness" / "claude-desktop"))


@pytest.fixture(autouse=True)
def no_deepseek_harness_of_this_mac(tmp_path, monkeypatch):
    """No test, a skill's included, runs this Mac's DeepSeek Harness command or reads its home (C9): the doctor runs
    `dsh --version` wherever it finds dsh, and the desktop app carries one. A test that needs dsh names its own."""
    monkeypatch.setenv("SYNTHESIS_DSH_BIN", "")
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "harness" / "dsh"))
    for key in ("DSH_SESSION_ID", "DSH_SHELL", "DSH_PROFILE", "DSH_PROFILE_DIR"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def no_administrator_files_of_this_mac(tmp_path, monkeypatch):
    """No test, a skill's included, reads in its own process the two files an administrator installs for Claude Code and
    Codex: each stands at one place for the whole Mac, outside every home. A Mac that runs the CI jobs got both on
    2026-12-26, and seven of the doctor's tests found Codex's hooks managed there. A test that needs one names its own."""
    from synthesis import sandbox
    for name in ("CLAUDE_MANAGED", "CODEX_REQUIREMENTS"):
        monkeypatch.setattr(sandbox, name, tmp_path / "administrator" / getattr(sandbox, name).name)


@pytest.fixture(autouse=True)
def no_synthesis_launcher_of_this_mac(monkeypatch):
    """No test finds the Mac's own synthesis launcher on PATH (`~/.local/bin/synthesis`, a link into its home's `bin/`):
    the guard looks a command up there since 22.32, and that launcher is no test home's own, so a test that judged
    `synthesis` by name judged this Mac's runtime instead (the merge of 22.32 into release/next, 2026-11-16: the batch
    tests among them). A folder on PATH that holds a `synthesis` program is left off; a test that needs one puts its own
    first."""
    found = [os.path.join(d, "synthesis") for d in os.environ.get("PATH", "").split(os.pathsep)]
    monkeypatch.setenv("PATH", os.pathsep.join(os.path.dirname(f) for f in found if not (os.path.isfile(f) and os.access(f, os.X_OK))))


@pytest.fixture(scope="session", autouse=True)
def compiled_code_stays_in_the_run(tmp_path_factory):
    if not sys.pycache_prefix:  # beside the source: a test's files are in its own temporary folder already
        yield
        return
    folder, before, named = str(tmp_path_factory.mktemp("compiled")), sys.pycache_prefix, os.environ.get("PYTHONPYCACHEPREFIX")
    sys.pycache_prefix = os.environ["PYTHONPYCACHEPREFIX"] = folder
    yield
    sys.pycache_prefix = before
    if named is None:
        os.environ.pop("PYTHONPYCACHEPREFIX", None)
    else:
        os.environ["PYTHONPYCACHEPREFIX"] = named


@pytest.fixture
def sender_process(monkeypatch, request):
    """The in-process sender tests supply the process observations normally read from the OS.
    The system-process tests keep the host process table. Each test owns its command line.
    """
    from synthesis import sends

    shell, harness = 4300, 4200
    table = {shell: (harness, "Tue Dec 1 09:00:01 2026", "zsh"), harness: (1, "Tue Dec 1 09:00:00 2026", "claude")}
    process = {"line": ""}
    monkeypatch.setattr(sends, "_own_line", lambda: process["line"])
    if "system_processes" not in request.fixturenames:
        monkeypatch.setattr(os, "getppid", lambda: shell)
        monkeypatch.setattr(sends, "_table", lambda: dict(table))
    return process
