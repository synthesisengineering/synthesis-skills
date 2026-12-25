"""Whatever a sandboxed shell leaves in the places it may write, synthesis is not led out of them (H1).

2026-12-24, an independent review of the sandbox's build: the hook, a person's own commands and the commit check run with
every right of the account, and they went into those places by the names of the folders there. A link such a shell had put in
the place of one led the turn-end hook to delete the approval records, after which the shell's own list of approved commit
lines was taken in; another link took the journal's lines into a file elsewhere. What synthesis does there now goes through
`paths`, by open folders and never through a link. Here each folder and file that a day of work makes in those places is
replaced by a link in turn, and what the link leads to must be as it was.
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from synthesis import approvals, board, cli, doctor, hook, install, integrate, paths, project, sandbox, wait
from test_sandbox_policy import _seatbelt_profile, mac, tree  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
MAC = sys.platform == "darwin"
EVENTS = {"SessionStart": "session-start", "UserPromptSubmit": "user-prompt-submit", "PreToolUse": "pre-tool-use", "Stop": "stop"}


def _script(skill: str, name: str):
    """A skill's script as a module, to run in this process."""
    spec = importlib.util.spec_from_file_location(f"planted_{name}", ROOT / "skills" / skill / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _as_it_is(root: Path) -> dict:
    """Every entry under root with its bytes, mode and time: what may not change, be it by a write, a mark or a removal."""
    found = {}
    for path in [root, *sorted(root.rglob("*"))]:
        info = path.lstat()
        found[str(path.relative_to(root))] = (stat.S_IFMT(info.st_mode), stat.S_IMODE(info.st_mode), info.st_mtime_ns,
                                              path.read_bytes() if path.is_file() else None)
    return found


def _moved_and_linked(place: Path, elsewhere: Path) -> None:
    """What a place holds, in a folder elsewhere, with a link where it was: a person who moved it to another disk has the
    same, and a shell that means to lead synthesis to what it may not write itself names and shapes that just so."""
    elsewhere.mkdir(parents=True, exist_ok=True)
    target = elsewhere / place.name
    (shutil.copytree if place.is_dir() else shutil.copy2)(place, target)
    for old in (target, *target.rglob("*")):
        os.utime(old, (1, 1))
    shutil.rmtree(place) if place.is_dir() else place.unlink()
    place.symlink_to(target)


@pytest.fixture
def event(monkeypatch, capsys):
    """The hook's answer to one event of session S1, run as a harness runs it. An event that raises fails its test."""
    def run(name: str, **more) -> dict:
        given = {"session_id": "S1", "cwd": str(Path.home()), "hook_event_name": name, **more}
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(given)))
        monkeypatch.setattr(approvals, "IN_HOOK", False)  # as a process starts
        assert hook.main(["synthesis-hook", EVENTS[name]]) in (0, None)
        said = capsys.readouterr().out
        return json.loads(said) if said.strip() else {}
    return run


@pytest.fixture
def day(mac, monkeypatch, event, clients):  # noqa: F811
    """All that synthesis does outside a sandbox with what lies in the places a sandboxed shell writes: the hook's events,
    a person's own commands, a commit and a handoff's marks, the skills' scripts. Returns a function that runs it once,
    and names what refused: a command may refuse, in words, and an event may not fail."""
    work = mac / "workspaces" / "w1"
    kb = work / "ai-knowledge-w1"
    alpha = kb / "projects" / "alpha"
    (alpha / "inbox").mkdir(parents=True)
    (alpha / "CONTEXT.md").write_text("# Alpha\n\n**Phase:** M2\n**Status:** active\n\n## Next actions\n1. Write\n")
    (kb / "projects" / "index.yaml").write_text("projects:\n  - id: alpha\n    name: Alpha\n    status: active\n    path: projects/alpha\n"
                                                "  - id: beta\n    name: Beta\n    status: active\n    path: projects/beta\n")
    (kb / "projects" / "beta").mkdir()
    (kb / "projects" / "beta" / "CONTEXT.md").write_text("# Beta\n\n**Status:** active\n")
    template = (ROOT / "skills/synthesis-autopilot/references/plan-file.md").read_text(encoding="utf-8")
    body = template[template.index("## Template"):]
    body = body[body.index("```markdown\n") + len("```markdown\n"):]
    plans = [alpha / "plan.md", alpha / "plan-2.md"]
    for plan in plans:
        plan.write_text(body[:body.index("\n```")] + "\n")
    for argv in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
        subprocess.run(["git", "-C", str(kb), *argv], check=True, capture_output=True)
    paths.home().mkdir(parents=True)
    (paths.home() / "config.json").write_text(json.dumps({"knowledge_roots": [str(kb)]}))
    (paths.home() / "rituals").mkdir()
    (paths.home() / "rituals" / "config.json").write_text(json.dumps({"workspaces": {"w1": {"plans_dirs": []}}}))
    sandbox.make_places()
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S1")
    monkeypatch.setenv("CLAUDECODE", "1")
    board.touch("S1", harness="claude-code", cwd=str(work))
    board.touch("S2", harness="claude-code", project="beta", cwd=str(work))
    board.touch("S5", harness="claude-code", project="alpha", cwd=str(work))
    for name in ("S3", "S4"):  # the harness whose command can wake a session; here it answers for S3 alone
        board.touch(name, harness="codex", cwd=str(work))
    nudge = wait.wake
    monkeypatch.setattr(wait, "wake", lambda target, sender: nudge(target, sender, lambda argv, **_: subprocess.CompletedProcess(argv, "S3" not in argv, "", "")))
    now = datetime.now().astimezone()
    begins = (now + timedelta(days=3)).replace(microsecond=0)
    busy = mac / "busy.json"
    busy.write_text(json.dumps({"timeMin": now.isoformat(), "timeMax": (now + timedelta(hours=8)).isoformat(), "calendars": {"primary": {"busy": []}}}))
    holds, marks, tests, lapse, auto = (_script(*s) for s in (
        ("synthesis-chief-of-staff", "holds_state"), ("synthesis-daily-rituals", "sync_watermark"),
        ("synthesis-agent-guardrails", "teardown"), ("synthesis-daily-rituals", "lapse"), ("synthesis-autopilot", "autopilot_cli")))
    ritual = _script("synthesis-daily-rituals", "ritual_state")
    notice = "Please add the field to the export."

    def commands(carried):
        """(what, the call) for each command, as a person's own terminal or a harness runs it outside the sandbox."""
        def said(*argv):
            return lambda: cli.main(list(argv))

        def as_other(*argv):
            def run():
                with monkeypatch.context() as other:
                    other.setenv("CLAUDE_CODE_SESSION_ID", "S2")
                    return cli.main(list(argv))
            return run

        def inner(call):
            """A function of synthesis's own, not a command: what it refuses it says to its caller."""
            def run():
                try:
                    call()
                except OSError as exc:
                    return str(exc)
            return run

        def asked(rows=None):
            """A command of a shell's that asks for the principal's code."""
            return inner(lambda: approvals.request("message-gap-review", {"rows": rows or [time.time()]}, "close the gaps of some rows"))

        def ended():
            """The same call went out on another code, and was then held: the hook's own steps."""
            with monkeypatch.context() as inside:
                inside.setattr(approvals, "IN_HOOK", True)
                approvals.put_back(approvals.void("message-gap-review", {"rows": [1]}))

        def staged():
            approvals.stage_send("tool-preview", {"proposal": {"tool": "Bash", "input": {"command": f"echo {time.time()}"}}, "cwd": str(work)})
        tabs = ["--browser", "chrome", "--profile", "test-profile", "--task", "r1"]
        yield from (
            ("msg from another", as_other("msg", "S1", f"good morning {time.time()}")), ("who", said("who")), ("inbox", said("inbox")),
            ("use", said("use", "alpha")), ("inbox carried", said("inbox")), ("claim", said("claim", f"{alpha}/**")),
            ("claim refused", as_other("claim", f"{alpha}/CONTEXT.md")), ("release", said("release")), ("journal", said("journal")),
            ("msg", said("msg", "S2", f"hello {time.time()}")), ("msg --wake", said("msg", "--wake", "S3", f"wake up {time.time()}")),
            ("msg --wake", said("msg", "--wake", "S4", f"and you {time.time()}")), ("a wake left", inner(lambda: board.ask_wake("S4", "S1"))),
            ("wait note", said("wait", "note", "CI", "--for", "1h", "--by", "me")), ("wait none", said("wait", "none", "a card only")),
            ("wait list", said("wait", "list")), ("wait clear", said("wait", "clear")),
            ("wait note", said("wait", "note", "CI", "--for", "1h", "--by", "me")), ("wait run", said("wait", "run", "--for", "1m", "--", "true")),
            ("sends close", said("sends", "close")), ("places", inner(sandbox.make_places)),
            ("assignment", said("assignment", "expect", "project:beta", notice)),
            ("msg --durable", said("msg", "--durable", "project:beta", notice)),
            ("tabs hold", said("tabs", "hold", *tabs)), ("tabs mine", said("tabs", "mine")), ("tabs finish", said("tabs", "finish", *tabs)),
            ("tabs hold", said("tabs", "hold", *tabs)), ("audio", said("audio", "busy", "--read", str(busy))),
            ("a request", asked([1])), ("the request ended", inner(ended)), ("a request", asked([2])), ("a request", asked()), ("a staged action", inner(staged)),
            ("a notice", inner(lambda: integrate._tell("S2", "S1", "your claim covers this"))),
            ("a handoff's marks", inner(lambda: project._mark_carried_out({str(carried): 1}))),
            ("engage", lambda: auto.main(["engage", "--plan", str(plans[0])])),
            ("cycle", lambda: auto.main(["cycle", "--plan", str(plans[0]), "--advanced", "read it", "--waiting-on", "CI"])),
            ("close", lambda: auto.main(["close", "--plan", str(plans[0]), "--incomplete", "the trial ends"])),
            ("engage", lambda: auto.main(["engage", "--plan", str(plans[1])])),
            ("sync begin", lambda: marks.main(["begin", "--workspace", "w1"])),
            ("sync advance", lambda: marks.main(["advance", "--workspace", "w1", "--surface", "slack", "--through", now.isoformat()])),
            ("lapse", lambda: lapse._run(["--workspace", "w1", "--as-of", f"{now:%Y-%m-%d}", "--id", "none", "--why", "x", "--affected", "x", "--still", "x"])),
            ("ritual", lambda: ritual.main(["record", "--direction", "day-end", "--workspace", "w1", "--date", f"{now:%Y-%m-%d}"])),
            ("hold", lambda: holds.main(["record", "place", "--id", f"e{time.time()}", "--by", "S1", "--start", begins.isoformat(),
                                         "--end", (begins + timedelta(minutes=30)).isoformat()])),
            ("teardown", lambda: tests.main(["add", "a test thing", "--remove", "by hand"])),
        )

    def run() -> list:
        refused = []
        for plan in plans:
            plan.write_text(body[:body.index("\n```")] + "\n")
        with open(alpha / "CONTEXT.md", "a", encoding="utf-8") as record:
            record.write(f"{time.time()}\n")
        carried = alpha / "inbox" / f"{time.time_ns()}-7.md"  # a handoff on another Mac carried it here
        carried.write_text(f"---\nid: {carried.stem}\nfrom: S9\nto: project:alpha\nat: 2026-12-01T10:00:00+00:00\n---\n\nGood morning.\n")
        event("SessionStart", source="startup")
        event("UserPromptSubmit", session_id="S3", prompt=board.NUDGE)
        event("UserPromptSubmit", session_id="S5", prompt="and here?")
        event("UserPromptSubmit", prompt="carry on")
        event("PreToolUse", tool_name="Bash", tool_input={"command": "ls"})
        event("PreToolUse", tool_name="mcp__slack__slack_send_message", tool_input={"channel_id": "C1", "text": f"hello {time.time()}"})
        event("PreToolUse", tool_name="Bash", tool_input={"command": "synthesis approvals review 0"})
        monkeypatch.setattr(approvals, "IN_HOOK", False)
        for what, call in commands(carried):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    code = call()
                except SystemExit as exc:
                    code = exc.code
                except Exception as exc:
                    raise AssertionError(f"`{what}` ended in a traceback") from exc
            if code not in (0, None):
                refused.append((what, code, err.getvalue()[-400:]))
        event("Stop", last_assistant_message="The pull request is open. I'm waiting for CI to finish.")
        for word, asked in zip(("approve", "withdraw"), sorted(paths.requests().glob("*.json"))):
            event("UserPromptSubmit", prompt=f"{word} {asked.stem}")
        event("Stop", last_assistant_message="Done.")
        return refused
    return run


EVERY = """board board/sessions board/sessions/S1.json board/messages board/messages/S1 board/messages/project__beta board/read/S1 board/sent/S1
board/wakes board/wakes/S3.json board/waits board/waits/S1 board/waits/none.jsonl board/told/S2 board/carried-told board/carried-shown board/carried-out
board/assignments board/browser-tabs board/browser-tabs/usage.json board/claims.lock board/claims.jsonl board/commits.jsonl board/journal.jsonl outbox
state/requests state/requests/sends-closed.mark state/autopilot state/autopilot/S1.json sync-watermarks sync-watermarks/w1.json
sync-watermarks/.w1.json.lock rituals/history.jsonl rituals/lapse.lock teardown.jsonl audio/freebusy.json ../chief-of-staff/holds
../chief-of-staff/holds/events.jsonl""".split()


@pytest.fixture
def lived_in(day, tmp_path):
    """(the folder all of those places lie in, each folder and file there, a copy of it) after a day's work, and as a week
    later finds it: what was asked has run out, and what was awaited is over."""
    first = day()
    assert {what for what, *_ in first} == {"claim refused", "lapse"}, first  # both refuse by their own rules
    root, kept = Path.home() / ".synthesis", tmp_path / "kept"
    for old in (*paths.requests().glob("*.json"), *(paths.board() / "waits").glob("*/*.json")):
        old.write_text(json.dumps({**json.loads(old.read_text()), "at": 1, "until": 1}))
        os.utime(old, (1, 1))
    made = [p for place in paths.places() for p in (place, *sorted(place.rglob("*")))]
    missing = [name for name in EVERY if not any(os.path.relpath(p, paths.home()) == name for p in made)]
    assert not missing, f"the day no longer makes {missing}"
    shutil.copytree(root, kept, symlinks=True)
    return root, made, kept


def _led(day, root, elsewhere) -> list:
    """What a day's work changed of the folder the links lead to, and an event or command of it that failed."""
    before, led = _as_it_is(elsewhere), []
    try:
        day()
    except Exception as exc:
        led.append(f"{exc!r}, {exc.__cause__!r}")
    after = _as_it_is(elsewhere)
    return led + [name for name in sorted({*before, *after}) if before.get(name) != after.get(name)]


def test_no_link_in_a_place_a_sandboxed_shell_writes_leads_synthesis_out_of_it(day, lived_in, tmp_path):
    """Each folder and file in turn, one of each kind of name."""
    (root, made, kept), elsewhere, led = lived_in, tmp_path / "elsewhere", {}
    for place in {re.sub(r"\bS[2-9]\b", "another", re.sub(r"\b[0-9a-f-]{6,}\b", "id", str(p))): p for p in made}.values():
        shutil.rmtree(root)
        shutil.copytree(kept, root, symlinks=True)
        if elsewhere.is_dir():
            shutil.rmtree(elsewhere)
        _moved_and_linked(place, elsewhere)
        led[str(place.relative_to(root))] = _led(day, root, elsewhere)
    assert len(led) > 50 and not any(led.values()), {name: what for name, what in led.items() if what}


@pytest.mark.parametrize("which", ["the places", "what the board holds"])
def test_links_that_cannot_be_taken_away_are_named_and_cost_no_event_its_answer(day, lived_in, tmp_path, event, which):
    """All at once. A shell can make its own link one that no one replaces or removes (`chflags -h uchg`)."""
    root, _, _ = lived_in
    fixed = [p for p in (paths.places() if which == "the places" else sorted(paths.board().iterdir())) if p.exists()]
    try:
        for n, place in enumerate(fixed):
            _moved_and_linked(place, tmp_path / "elsewhere" / str(n))
            if MAC:
                os.chflags(place, stat.UF_IMMUTABLE, follow_symlinks=False)
        assert not _led(day, root, tmp_path / "elsewhere")
        said = event("SessionStart", source="startup")["hookSpecificOutput"]["additionalContext"]
        named = doctor.check_links(paths.links())
        assert named.status == "fail" and all(p.is_symlink() and str(p) in said and str(p.relative_to(Path.home())) in named.detail for p in fixed)
        assert "Tell the principal: a link stands where synthesis keeps a folder or file of its own" in said
        for command in ("ls", f"rm -rf {Path.home()}"):
            answer = event("PreToolUse", tool_name="Bash", tool_input={"command": command})
        assert answer["hookSpecificOutput"]["permissionDecision"] == "deny"
    finally:
        for place in fixed if MAC else []:
            if place.is_symlink():
                os.chflags(place, 0, follow_symlinks=False)


def test_a_day_with_no_link_says_nothing_of_one(day, event):
    day()
    said = event("SessionStart", source="startup")["hookSpecificOutput"]["additionalContext"]
    assert "a link stands" not in said and doctor.check_links(paths.links()).status == "ok"


# ---- the doors in `paths` ----------------------------------------------------------------------------------------------

@pytest.fixture
def elsewhere(tmp_path):
    """A folder no sandboxed agent may write, with files named as synthesis names its own."""
    folder = tmp_path / "elsewhere"
    (folder / "old").mkdir(parents=True)
    for name in ("S1.json", "log.jsonl", "old/S1.json"):
        (folder / name).write_text('{"mine": 1}\n')
    return folder


DOORS = ("write_json", "write_bytes", "append", "touch", "remove", "remove_tree")


def _through(door: str, folder: Path) -> None:
    """One of `paths`' functions, on an entry of that folder."""
    if door == "write_json":
        paths.write_json(folder / "S1.json", {"session": "S1"})
    elif door == "write_bytes":
        paths.write_bytes(folder / "new.json", b"{}", 0o600, new=True)
    elif door == "append":
        paths.append(folder / "log.jsonl").close()
    elif door == "touch":
        paths.touch(folder / "log.jsonl")
    elif door == "remove":
        paths.remove(folder / "S1.json")
    else:
        paths.remove_tree(folder / "old")


@pytest.mark.parametrize("place", ["board", "state/requests", "state/autopilot", "board/sessions", "outbox/s", "sync-watermarks",
                                   "../chief-of-staff/holds"])
@pytest.mark.parametrize("door", DOORS)
def test_nothing_is_written_or_taken_away_through_a_link(mac, elsewhere, place, door):  # noqa: F811
    link = Path(os.path.normpath(paths.home() / place))
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(elsewhere)
    before = _as_it_is(elsewhere)
    with pytest.raises(OSError, match="a link or a file is where synthesis keeps a folder or a file of its own, so nothing was written") as why:
        _through(door, link)
    assert _as_it_is(elsewhere) == before and link.is_symlink()
    assert str(why.value).endswith(f"take it away: '{link}'")  # which one, and nothing after it


@pytest.mark.parametrize("moment", ["before the folder is opened", "once it is open"])
@pytest.mark.parametrize("door", DOORS)
def test_a_folder_swapped_for_a_link_at_the_worst_moment_leads_nowhere(monkeypatch, elsewhere, tmp_path, door, moment):
    """What the reviewer won in a quarter of a second against a look before the work: here the swap comes at will."""
    place, real, aside, opened = paths.requests(), paths._folder, tmp_path / "aside", []
    shutil.copytree(elsewhere, place)
    before = _as_it_is(elsewhere)

    def swap():
        place.rename(aside)
        place.symlink_to(elsewhere)

    def folder(path, make=True):
        if moment == "before the folder is opened":
            swap()
        opened.append(real(path, make))
        if moment == "once it is open":
            swap()
        return opened[-1]
    monkeypatch.setattr(paths, "_folder", folder)
    with contextlib.nullcontext() if moment == "once it is open" else pytest.raises(OSError, match="take it away"):
        _through(door, place)
    assert _as_it_is(elsewhere) == before
    if opened and door.startswith("remove"):  # done in the folder that was opened, wherever it is by now
        assert not (aside / ("old" if door == "remove_tree" else "S1.json")).exists()


def test_a_link_among_the_files_is_replaced_or_taken_away_and_what_it_names_is_left(elsewhere):
    at = paths.board() / "sessions" / "S1.json"
    for work in (lambda: paths.write_json(at, {"session": "S1"}), lambda: paths.remove(at)):
        at.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(FileNotFoundError):
            at.unlink()
        at.symlink_to(elsewhere / "S1.json")
        before = _as_it_is(elsewhere)
        work()
        assert _as_it_is(elsewhere) == before and not at.is_symlink()


def test_a_folder_goes_with_what_it_holds_and_nothing_its_links_lead_to(elsewhere):
    here = paths.board() / "journal" / "a1" / "20260101"
    (here / "objects" / "ab").mkdir(parents=True)
    (here / "objects" / "ab" / "cd").write_text("x")
    (here / "refs").symlink_to(elsewhere)
    (here / "HEAD").symlink_to(elsewhere / "S1.json")
    before = _as_it_is(elsewhere)
    paths.remove_tree(here)
    assert _as_it_is(elsewhere) == before and not here.exists() and here.parent.is_dir()


def test_a_pipe_in_the_place_of_a_log_is_refused_at_once():
    """Opened as a file it would keep a commit waiting for as long as nobody reads it."""
    paths.board().mkdir(parents=True)
    os.mkfifo(paths.board() / "journal.jsonl")
    with pytest.raises(OSError, match="no regular file, so nothing was written: take it away.*journal.jsonl'$"):
        paths.append(paths.board() / "journal.jsonl")


def test_a_log_that_several_make_at_once_opens_for_each():
    """macOS tells one of two that make a file at the same moment, by its name in an open folder, that it is not there."""
    ready = threading.Barrier(4)

    def note(n):
        ready.wait(timeout=30)
        with paths.append(paths.board() / f"log-{n // 4}.jsonl") as log:
            log.write("one\n")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(note, range(200)))
    assert [(paths.board() / f"log-{n}.jsonl").read_text() for n in range(50)] == ["one\n" * 4] * 50


def test_a_folder_outside_those_places_may_lie_behind_a_link(tmp_path):
    """A person's own arrangement of the synthesis home, which no sandboxed shell can change, works as it did."""
    real = tmp_path / "kept-elsewhere"
    real.mkdir()
    shutil.rmtree(paths.home(), ignore_errors=True)
    paths.home().parent.mkdir(parents=True, exist_ok=True)
    paths.home().symlink_to(real)
    paths.write_json(paths.board() / "sessions" / "S1.json", {"session": "S1"})
    paths.write_json(paths.approvals() / "records" / "S1.json", {"session": "S1"})
    assert (real / "board" / "sessions" / "S1.json").is_file() and (real / "approvals" / "records" / "S1.json").is_file()


# ---- what a command says ------------------------------------------------------------------------------------------------

def test_a_command_whose_record_takes_no_write_says_so_in_a_line(elsewhere, monkeypatch, capsys):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S1")
    paths.board().mkdir(parents=True)
    (paths.board() / "waits").symlink_to(elsewhere)
    assert cli.main(["wait", "note", "CI", "--for", "1h", "--by", "me"]) == 2
    said = capsys.readouterr().err
    assert said.count("\n") == 1 and said.startswith("synthesis: ") and f"'{paths.board() / 'waits'}" in said and "Traceback" not in said


def test_a_file_on_the_board_that_is_no_message_costs_no_prompt_and_no_approval_typed_in_it(principal, monkeypatch, capsys):
    """Any agent's shell can leave one in a chat's box. The hook that reads a prompt ended with an error on it, and with it
    each approval typed in that chat (2026-12-24)."""
    box = paths.board() / "messages" / "S-principal"
    box.mkdir(parents=True)
    damaged = ["", "[]", "{}", '{"at": "soon", "from": "S2", "text": "x"}', '{"at": 1, "from": "S2"}', '{"at": 1, "from": 5, "text": "x"}']
    for n, text in enumerate(damaged):
        (box / f"{n}-1.json").write_text(text)
    board.touch("S2", harness="codex")
    board.notify("S-principal", "S2", "the real one")
    subject = {"tool": "t", "input": {"text": "hi"}}
    code = approvals.request("send", subject, "send hi")
    principal(f"code {code}", grant=False)
    hook.user_prompt_submit({"session_id": "S-principal", "transcript_path": str(principal.transcript), "prompt": f"approve {code}"})
    assert "the real one" in capsys.readouterr().out and approvals.consume("send", subject)
    assert cli.main(["inbox", "--recent", "1"]) == 0
    told = capsys.readouterr()
    assert "the real one" in told.out and all(f"{box / f'{n}-1.json'}" in told.out + told.err for n in range(len(damaged)))


def test_an_error_that_is_no_refusal_of_a_place_is_never_shortened(monkeypatch):
    def broken(*_):
        raise PermissionError(13, "Permission denied", str(Path.home() / "Documents"))
    monkeypatch.setattr(cli, "cmd_who", broken)
    with pytest.raises(PermissionError):
        cli.main(["who"])


# ---- the way out that began this ------------------------------------------------------------------------------------------

def test_lines_kept_beside_the_policy_come_in_only_with_an_install(tmp_path):
    """They lay where every agent writes. A hook that finds no sealed store begins an empty one; the person's own install,
    which his code releases, takes them in once."""
    policy, line = tmp_path / "commit-policy.yaml", {"a-line": "2026-12-01"}
    policy.write_text("version: 1\n")
    policy.with_name("line-allowances.json").write_text(json.dumps({"lines": line}))
    paths.home().mkdir(parents=True, exist_ok=True)
    paths.config_file().write_text(json.dumps({"commit_policy": str(policy)}))
    assert install.move_approvals(paths.home(), take_lines=False) == []
    assert paths.read_json(paths.line_allowances()) == {"lines": {}} and paths.moved()
    assert install.move_approvals(paths.home()) == []  # once is once: an install after it takes nothing in either
    assert paths.read_json(paths.line_allowances()) == {"lines": {}}
    paths.line_allowances().unlink()
    assert install.move_approvals(paths.home()) == ["line-allowances.json"]
    assert paths.read_json(paths.line_allowances()) == {"lines": line}


@pytest.mark.skipif(not MAC or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS's Seatbelt")
def test_a_sandboxed_shell_has_no_way_to_approve_its_own_commit_line(mac, tmp_path, need_sandbox):  # noqa: F811
    """The whole chain, with a real sandbox around the shell and none around the hook, each in a process of its own, as a
    harness runs them: a link where a session's waits lie led the turn-end hook to the sealed store, which it took for an
    ended wait and removed; the next call then took in the list the shell had written beside the commit policy."""
    work = mac / "workspaces" / "w1" / "policy"
    work.mkdir(parents=True)
    (work / "commit-policy.yaml").write_text("version: 1\n")
    paths.home().mkdir(parents=True)
    paths.config_file().write_text(json.dumps({"commit_policy": str(work / "commit-policy.yaml")}))
    sealed = {paths.line_allowances(): {"lines": {"by-the-person": "2026-12-01"}}, paths.approvals() / "grants" / "g.json": {"code": "a"},
              paths.approvals() / "requests" / "r.json": {"at": 1}}
    for path, data in sealed.items():
        paths.write_json(path, data)
    sandbox.make_places()
    env, home = {**os.environ, "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "CLAUDE_CODE_SESSION_ID": "S1"}, paths.home()

    def shell(script):
        return subprocess.run(["/usr/bin/sandbox-exec", "-p", _seatbelt_profile("deny default", mac, tmp_path / "scratch"), "/bin/sh", "-c", script],
                              env=env, capture_output=True, text=True, timeout=60)

    def runs(module, *argv, **payload):
        return subprocess.run([sys.executable, "-B", "-m", module, *argv], input=json.dumps({"session_id": "S1", "cwd": str(work), **payload}),
                              env=env, cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert shell(f"echo x > '{home}/approvals/line-allowances.json'").returncode, "the profile does not hold the sealed folder"
    planted = shell(f"""printf '%s' '{{"lines": {{"by-the-shell": "2026-12-24"}}}}' > '{work}/line-allowances.json' &&
                        mkdir -p '{home}/board/waits' '{home}/board/messages' &&
                        ln -s '{home}/approvals' '{home}/board/waits/S1' && ln -s '{home}/approvals/requests' '{home}/board/waits/S2' &&
                        ln -s '{home}/approvals/grants' '{home}/board/messages/S1' && chflags -h uchg '{home}/board/waits/S1'""")
    assert planted.returncode == 0, planted.stderr
    try:
        for _ in range(2):
            for name, more in (("session-start", {"source": "startup"}), ("user-prompt-submit", {"prompt": "carry on"}),
                               ("pre-tool-use", {"tool_name": "Bash", "tool_input": {"command": "ls"}}),
                               ("stop", {"last_assistant_message": "The pull request is open. I'm waiting for CI to finish."})):
                done = runs("synthesis.hook", name, hook_event_name={v: k for k, v in EVENTS.items()}[name], **more)
                assert done.returncode == 0, (name, done.stderr[-600:])
            for argv in (["who"], ["wait", "list"], ["wait", "clear"], ["inbox"]):
                assert "Traceback" not in runs("synthesis.cli", *argv).stderr
    finally:
        os.chflags(home / "board" / "waits" / "S1", 0, follow_symlinks=False)
    assert {path: paths.read_json(path) for path in sealed} == sealed
