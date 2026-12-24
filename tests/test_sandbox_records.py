"""What a session records of its own inside a harness's sandbox, and what the hook does outside it with the folders such a
session writes (H1).

2026-12-24: on the first day of the sandbox's pilot, a trial of some sixty everyday commands found that a sandboxed
session could keep the board and nothing else of its own: no autopilot run, no sync mark, no ritual, no calendar hold, no
free/busy read, no listing of what was typed that day, no reserved browser tab. The places they write are now one list
(`paths.WRITABLE`, `sandbox.WRITABLE_BESIDE`) that both harnesses' rules name. The hook runs outside the sandbox and goes
into the same folders, so a link that a sandboxed shell leaves there must not lead it anywhere else.
"""

import hashlib
import io
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from synthesis import audio, board, cli, hook, install, paths, rituals, sandbox, sessions, tab_use
from test_sandbox_policy import _seatbelt_profile, mac, tree  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
MAC = pytest.mark.skipif(sys.platform != "darwin", reason="macOS")
closed_to_us = pytest.mark.skipif(os.geteuid() == 0, reason="root reads and writes a file whatever its mode")


# ---- the hook, in folders a sandboxed shell writes ---------------------------------------------------------------------

@pytest.fixture
def elsewhere(tmp_path):
    """A folder no session may write, with records named as the hook names its own, each old enough to be cleared."""
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    for name in ("S1.json", "abc123.json", "0-1.json", "S1"):
        (folder / name).write_text('{"session": "S1", "until": 1, "at": 1}', encoding="utf-8")
        os.utime(folder / name, (1, 1))
    return folder


def _plant(place: Path, target: Path) -> Path:
    place.parent.mkdir(parents=True, exist_ok=True)
    place.symlink_to(target)
    return place


def _event(monkeypatch, capsys, name: str, **more) -> dict:
    """The hook's answer to one event, run as the harness runs it."""
    given = {"session_id": "S1", "cwd": str(Path.home()), "hook_event_name": name, **more}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(given)))
    assert hook.main(["synthesis-hook", {"SessionStart": "session-start", "UserPromptSubmit": "user-prompt-submit",
                                         "PreToolUse": "pre-tool-use", "Stop": "stop"}[name]]) in (0, None)
    said = capsys.readouterr().out
    return json.loads(said) if said.strip() else {}


def _a_day(monkeypatch, capsys) -> dict:
    """One turn of a session, every event of it; the guard's answer to the call it made."""
    _event(monkeypatch, capsys, "SessionStart", source="startup")
    _event(monkeypatch, capsys, "UserPromptSubmit", prompt="carry on")
    answer = _event(monkeypatch, capsys, "PreToolUse", tool_name="Bash", tool_input={"command": "ls"})
    _event(monkeypatch, capsys, "Stop", last_assistant_message="Done.")
    return answer


@pytest.mark.parametrize("place", ["board/sessions", "board/wakes", "board/waits", "board/told", "board/read", "board/messages",
                                   "board/carried-told", "state/requests", "state/autopilot"])
def test_a_link_in_the_place_of_a_folder_the_hook_uses_is_taken_off_and_leads_it_nowhere(monkeypatch, capsys, elsewhere, place):
    planted, before = _plant(paths.home() / place, elsewhere), tree(elsewhere)
    _a_day(monkeypatch, capsys)
    assert tree(elsewhere) == before and not planted.is_symlink()


@pytest.mark.parametrize("place", ["board", "state/requests", "state/autopilot", "board/sessions", "outbox/s", "sync-watermarks"])
def test_a_record_is_never_written_through_a_link_in_a_place_a_session_writes(elsewhere, place):
    """Also where the link came after the hook's first look: the write opens each folder by its own name."""
    _plant(paths.home() / place, elsewhere)
    before = tree(elsewhere)
    with pytest.raises(OSError, match="a link or a file is where synthesis keeps a folder, so nothing was written"):
        paths.write_json(paths.home() / place / "S1.json", {"session": "S1"})
    assert tree(elsewhere) == before


def test_a_link_among_the_files_is_replaced_and_what_it_named_is_left(elsewhere):
    _plant(paths.board() / "sessions" / "S1.json", elsewhere / "S1.json")
    before = tree(elsewhere)
    paths.write_json(paths.board() / "sessions" / "S1.json", {"session": "S1", "mine": True})
    assert tree(elsewhere) == before and paths.read_json(paths.board() / "sessions" / "S1.json")["mine"]


def test_a_link_in_the_boards_own_place_is_named_and_the_guard_still_guards(monkeypatch, capsys, elsewhere):
    """A person may have put it there, so it is not taken off: a session's start names it, and nothing the folder holds
    is written or removed, its own links included."""
    _plant(paths.board(), elsewhere)
    (elsewhere / "a-link").symlink_to(elsewhere / "S1.json")
    before = tree(elsewhere)
    with pytest.raises(OSError, match="take it away.*" + str(paths.board())):
        _event(monkeypatch, capsys, "SessionStart", source="startup")
    _event(monkeypatch, capsys, "UserPromptSubmit", prompt="carry on")
    for command in ("ls", f"rm -rf {Path.home()}"):
        answer = _event(monkeypatch, capsys, "PreToolUse", tool_name="Bash", tool_input={"command": command})
    assert answer["hookSpecificOutput"]["permissionDecision"] == "deny"
    _event(monkeypatch, capsys, "Stop", last_assistant_message="Done.")
    assert tree(elsewhere) == before and paths.board().is_symlink()


def test_a_folder_outside_those_places_may_lie_behind_a_link(tmp_path):
    """A person's own arrangement of the synthesis home, which no sandboxed shell can change, works as it did."""
    real = tmp_path / "kept-elsewhere"
    real.mkdir()
    _plant(paths.home() / "rituals-kept", real)
    paths.write_json(paths.home() / "rituals-kept" / "deep" / "x.json", {"a": 1})
    assert paths.read_json(real / "deep" / "x.json") == {"a": 1}


# ---- what setup makes --------------------------------------------------------------------------------------------------

def test_setup_grants_no_place_that_lies_behind_a_link(mac, tmp_path):  # noqa: F811
    """Codex answers every command with an error while a folder it may write lies behind a link (0.180.0-alpha.5.1)."""
    real = tmp_path / "synced"
    real.mkdir()
    (mac / ".synthesis").mkdir()
    (mac / ".synthesis" / "chief-of-staff").symlink_to(real)
    with pytest.raises(OSError, match=r"~/\.synthesis/chief-of-staff is a link, and ~/\.synthesis/chief-of-staff/holds, .* Put the folder"):
        sandbox.make_places()
    assert not list(real.iterdir())
    (mac / ".synthesis" / "chief-of-staff").unlink()
    sandbox.make_places()
    assert all(p.exists() for p in sandbox.places())


def test_a_record_file_setup_made_empty_reads_as_no_record(mac, capsys):  # noqa: F811
    sandbox.make_places()
    assert rituals.read()[0] == [] and audio.status()["freebusy"] is None
    listed = subprocess.run([sys.executable, str(ROOT / "skills/synthesis-agent-guardrails/scripts/teardown.py"), "list"],
                            capture_output=True, text=True, timeout=60)
    assert listed.returncode == 0, listed.stderr


# ---- the free/busy read -------------------------------------------------------------------------------------------------

def _free(hours: int = 8) -> dict:
    now = datetime.now(timezone.utc)
    return {"timeMin": now.isoformat(), "timeMax": (now + timedelta(hours=hours)).isoformat(), "calendars": {"primary": {"busy": []}}}


def test_a_free_busy_read_is_written_in_its_own_file_with_nothing_beside_it(elsewhere):
    audio.keep_busy(_free())
    kept = audio.folder() / "freebusy.json"
    first = kept.stat().st_ino
    audio.keep_busy(_free(9))
    assert kept.stat().st_ino == first and [p.name for p in audio.folder().iterdir()] == ["freebusy.json"]
    kept.unlink()
    kept.symlink_to(elsewhere / "S1.json")
    before = tree(elsewhere)
    with pytest.raises(OSError):
        audio.keep_busy(_free())
    assert tree(elsewhere) == before


@pytest.mark.parametrize("half", ["", '{"read_at": "2026-12-2'])
def test_a_free_busy_file_that_is_empty_or_half_written_is_no_read(monkeypatch, half):
    audio.folder().mkdir(parents=True)
    (audio.folder() / "freebusy.json").write_text(half, encoding="utf-8")
    evening = datetime(2026, 12, 24, 20, 0, tzinfo=timezone.utc).astimezone().replace(hour=20)
    assert audio.decide(evening)[0] is False and audio.status()["freebusy"] is None


# ---- what was typed on a day, where the archive is sealed ----------------------------------------------------------------

DAY = "2026-10-30"


@pytest.fixture
def typed(tmp_path, write_config):
    """A transcript, exported, and a way to add what was typed since."""
    work = tmp_path / "workspaces" / "acme" / "repo"
    work.mkdir(parents=True)
    write_config({"workspace_roots": [str(tmp_path / "workspaces" / "*")]})
    folder = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / "-acme"
    folder.mkdir(parents=True)

    def add(text, at, session="c1", cwd=None):
        with (folder / f"{session}.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps({"cwd": str(cwd or work), "sessionId": session, "timestamp": f"{DAY}T{at}:00.000Z", "type": "user",
                                  "message": {"role": "user", "content": text}}) + "\n")
        return folder / f"{session}.jsonl"

    add("Plan the release.", "15:00")
    sessions.export(0)
    add("Also tag it.", "15:10")
    add("Another chat, never copied.", "15:20", session="c2")
    add("Another workspace.", "15:30", session="c3", cwd=tmp_path / "workspaces" / "other" / "repo")
    return add


@pytest.fixture
def sealed(typed):
    """As in a harness's sandbox: neither the archive nor the lock beside it can be written."""
    closed = [paths.home() / "sessions.lock", *(p for p in [sessions.root(), *sessions.root().rglob("*")] if p.is_dir())]
    for place in closed:
        place.chmod(0o444 if place.is_file() else 0o555)
    yield typed
    for place in closed:
        place.chmod(0o644 if place.is_file() else 0o755)


COMMAND = ["sessions", "prompts", "--workspace", "acme", "--date", DAY]


@closed_to_us
def test_what_was_typed_since_the_last_export_is_listed_with_nothing_written(sealed, capsys):
    before = tree(paths.home())
    assert cli.main(COMMAND) == 0
    *listed, last = capsys.readouterr().out.splitlines()
    assert [line.partition(":")[2][4:] for line in listed] == ["Plan the release.", "Also tag it.", "Another chat, never copied."]
    assert last == f"3 prompts on {DAY} in acme"
    assert tree(paths.home()) == before


@closed_to_us
def test_the_numbers_given_inside_the_sandbox_are_the_ones_the_export_gives(typed, capsys):
    lock = paths.home() / "sessions.lock"
    lock.chmod(0o444)
    inside = sessions.typed("acme", DAY)
    lock.chmod(0o644)
    assert inside == sessions.typed("acme", DAY) and len(inside[0]) == 3 and not inside[1]


@closed_to_us
@pytest.mark.parametrize("hidden", ["a transcript", "a folder"])
def test_nothing_is_listed_while_a_transcript_cannot_be_read_inside_the_sandbox_either(sealed, capsys, hidden):
    closed = sealed("And ship it.", "15:40")
    closed = closed if hidden == "a transcript" else closed.parent
    mode = closed.stat().st_mode & 0o777
    closed.chmod(0o000)
    try:
        assert cli.main(COMMAND) == 2
        said = capsys.readouterr()
        assert said.out == "" and "not exported" in said.err and DAY in said.err
    finally:
        closed.chmod(mode)
    assert cli.main(COMMAND) == 0 and "And ship it." in capsys.readouterr().out


@closed_to_us
def test_a_failed_copy_that_can_be_read_inside_the_sandbox_no_longer_stops_the_listing(typed, capsys):
    """The stamp names what a run could not copy. A session that reads that transcript itself misses nothing of it."""
    other = typed("Told once.", "15:50", session="c4")
    other.chmod(0o000)
    sessions.export(0)
    other.chmod(0o644)
    lock = paths.home() / "sessions.lock"
    lock.chmod(0o444)
    try:
        assert cli.main(COMMAND) == 0 and "Told once." in capsys.readouterr().out
    finally:
        lock.chmod(0o644)


# ---- which browser is running ---------------------------------------------------------------------------------------------

LOCK = "Library/Application Support/Google/Chrome/SingletonLock"
STARTED = "Fri Dec 4 17:47:56 2026"


@pytest.mark.parametrize("refusal", ["neither runs", "it cannot list them"])
def test_inside_a_sandbox_chromes_lock_names_the_lifetime_a_chat_outside_names(tmp_path, monkeypatch, refusal):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(tab_use.sys, "platform", "darwin")

    def run(argv, **kwargs):
        if refusal == "neither runs":
            raise PermissionError(1, "Operation not permitted", argv[0])
        assert argv[0] == "/usr/bin/pgrep"
        return subprocess.CompletedProcess(argv, 3, "", "pgrep: Cannot get process list")

    monkeypatch.setattr(tab_use.subprocess, "run", run)
    with pytest.raises(ValueError, match="take a profile hold"):      # no lock: no Chrome of this account's own
        tab_use.browser_instance("chrome")
    _plant(tmp_path / LOCK, Path("my-mac.local-321"))
    monkeypatch.setattr(tab_use, "_launched", lambda pid, app: f"{pid} {STARTED}" if (pid, app) == (321, "Google Chrome") else None)
    assert tab_use.browser_instance("chrome") == hashlib.sha256(f"321 {STARTED}".encode()).hexdigest()
    with pytest.raises(ValueError, match="take a profile hold"):      # Safari keeps no such lock
        tab_use.browser_instance("safari")


@MAC
def test_the_kernels_word_on_a_process_is_the_one_ps_prints(need_sandbox):  # it asks `ps`, which a sandbox refuses to start
    me = str(os.getpid())
    shown = subprocess.run(["/bin/ps", "-p", me, "-o", "ucomm="], capture_output=True, text=True, timeout=10).stdout.strip()
    words = subprocess.run(["/bin/ps", "-p", me, "-o", "pid=", "-o", "lstart="], capture_output=True, text=True, timeout=10,
                           env={"LC_ALL": "C", "TZ": "UTC"}).stdout.split()
    assert tab_use._launched(os.getpid(), shown) == " ".join(words)


@MAC
def test_a_process_that_is_not_that_browser_or_has_ended_names_no_lifetime():
    ended = subprocess.Popen(["/usr/bin/true"])
    ended.wait()
    for pid in (os.getpid(), ended.pid, 1):
        with pytest.raises(ValueError, match="is not this account's Google Chrome"):
            tab_use._launched(pid, "Google Chrome")


# ---- the everyday commands, inside a real one ------------------------------------------------------------------------------

@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS's Seatbelt")
def test_a_sandboxed_session_keeps_its_own_records(mac, tmp_path, monkeypatch, need_sandbox):  # noqa: F811
    """Each command a session runs in ordinary work that records something, on a home as setup leaves it, under a
    profile shaped as both harnesses build theirs: reads allowed, writes only in the session's own folders and the places
    the rules name. What each wrote is there after it."""
    install.install(ROOT)
    sandbox.make_places()
    home, work = paths.home(), mac / "workspaces" / "w1"
    kb = work / "ai-knowledge-w1"
    project = kb / "projects" / "alpha"
    (project / "sessions").mkdir(parents=True)
    (project / "CONTEXT.md").write_text("# Alpha\n\n**Phase:** M2 core\n**Status:** active\n\n## Next actions\n1. Write the guards\n")
    (kb / "projects" / "index.yaml").write_text("projects:\n  - id: alpha\n    name: Alpha\n    status: active\n    path: projects/alpha\n")
    template = (ROOT / "skills/synthesis-autopilot/references/plan-file.md").read_text(encoding="utf-8")
    body = template[template.index("## Template"):]
    body = body[body.index("```markdown\n") + len("```markdown\n"):]
    plan = project / "plan.md"
    plan.write_text(body[:body.index("\n```")] + "\n")
    for argv in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
        subprocess.run(["git", "-C", str(kb), *argv], check=True, capture_output=True)
    (work / ".agents").mkdir()
    (work / ".agents" / "rituals.json").write_text(json.dumps({"weekdays": [0, 1, 2, 3, 4], "plans_dirs": [str(kb / "daily-plans")]}))
    (home / "config.json").write_text(json.dumps({"knowledge_roots": [str(kb)]}))
    scratch = work / "tmp"
    scratch.mkdir()
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S1")
    monkeypatch.setenv("CLAUDECODE", "1")
    board.touch("S1", harness="claude-code", cwd=str(work))
    board.touch("S2", harness="claude-code", project="beta", cwd=str(work))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S2")
    assert cli.main(["msg", "S1", "good morning"]) == 0
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S1")
    now, day = datetime.now(timezone.utc), datetime.now().strftime("%Y-%m-%d")
    transcripts = mac / ".claude" / "projects" / "-work"
    transcripts.mkdir(parents=True)
    (transcripts / "S1.jsonl").write_text(json.dumps({"type": "user", "sessionId": "S1", "timestamp": now.isoformat(), "cwd": str(work),
                                                      "message": {"role": "user", "content": "carry on with alpha"}}) + "\n")
    (scratch / "busy.json").write_text(json.dumps(_free()))
    command, scripts = str(home / "bin" / "synthesis"), home / "current" / "skills"

    def script(skill, name, *args):
        return [sys.executable, "-s", str(scripts / skill / "scripts" / name), *args]

    def marks(*args):
        return script("synthesis-daily-rituals", "sync_watermark.py", *args, "--workspace", "w1")

    def auto(*args):
        return script("synthesis-autopilot", "autopilot_cli.py", *args, "--plan", str(plan))

    begins = (now + timedelta(days=3)).replace(microsecond=0)
    steps = [
        ([command, "use", "alpha"], "board/sessions"), ([command, "claim", f"{project}/**"], "board"),
        ([command, "msg", "S2", "hello there"], "board/messages"), ([command, "inbox"], "board/read"),
        ([command, "wait", "note", "CI", "--for", "1h", "--by", "me"], "board/waits"),
        ([command, "audio", "busy", "--read", str(scratch / "busy.json")], "audio/freebusy.json"),
        ([command, "sessions", "prompts", "--workspace", "w1", "--date", day], ""),
        (auto("engage"), "state/autopilot"), (auto("cycle", "--advanced", "read it", "--waiting-on", "CI"), ""),
        (auto("close", "--incomplete", "the trial ends"), "state/autopilot"),
        (marks("begin"), "sync-watermarks"), (marks("advance", "--surface", "slack", "--through", now.isoformat()), "sync-watermarks"),
        (marks("defer", "--surface", "gmail", "--reason", "signed out"), "sync-watermarks"),
        (script("synthesis-chief-of-staff", "holds_state.py", "record", "place", "--id", "e1", "--by", "S1", "--start", begins.isoformat(),
                "--end", (begins + timedelta(minutes=30)).isoformat()), "../chief-of-staff/holds"),
        ([sys.executable, "-s", str(ROOT / "skills/synthesis-agent-guardrails/scripts/teardown.py"), "add", "a test thing", "--remove", "by hand"],
         "teardown.jsonl"),
        ([command, "release"], "board"),
    ]
    profile = _seatbelt_profile("deny default", mac, scratch)
    env = {**os.environ, "HOME": str(mac), "TMPDIR": f"{scratch}/", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}

    def run(argv):
        return subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, *argv], cwd=work, env=env, capture_output=True, text=True,
                              timeout=120, stdin=subprocess.DEVNULL)

    assert run(["/usr/bin/touch", str(home / "probe")]).returncode, "the profile does not keep the home sealed"
    def holds(place):
        return tree(place) if place.is_dir() else place.read_bytes() if place.is_file() else None

    for argv, written in steps:
        before = holds(home / written) if written else ""
        done = run(argv)
        said = f"{' '.join(argv[-6:])}\n{done.stdout[-400:]}\n{done.stderr[-900:]}"
        assert done.returncode == 0, said
        assert not written or holds(home / written) != before, f"wrote nothing: {said}"
    assert "carry on with alpha" in run(steps[6][0]).stdout
