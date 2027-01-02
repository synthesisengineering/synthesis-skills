import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Every test gets its own synthesis state and no inherited harness identity."""
    home = tmp_path / "synthesis-home"
    monkeypatch.setenv("SYNTHESIS_HOME", str(home))
    for key in ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "CLAUDECODE", "CODEX_THREAD_ID", "MUSE_SESSION_ID",
                "MUSE_PLUGIN_ROOT", "OPENCODE_SESSION_ID", "OPENCODE_CONFIG_DIR", "ANTIGRAVITY_ROOT_CONVERSATION_ID", "ANTIGRAVITY_CONVERSATION_ID"):
        monkeypatch.delenv(key, raising=False)
    for key in ("SYNTHESIS_OPENCODE_BIN", "SYNTHESIS_AGY_BIN"):  # never this Mac's own, whose settings lie in the home folder
        monkeypatch.setenv(key, "")
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("[user]\n\temail = test@example.com\n\tname = test\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gitconfig))  # no machine-wide hooks or identity
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for key, folder in (("CLAUDE_CONFIG_DIR", "claude"), ("CODEX_HOME", "codex"), ("XDG_DATA_HOME", "xdg"),
                        ("SYNTHESIS_CLAUDE_DESKTOP_DIR", "claude-desktop")):
        monkeypatch.setenv(key, str(tmp_path / "harness" / folder))  # never this Mac's own session transcripts
    from synthesis import approvals, guards
    monkeypatch.setattr(approvals, "IN_HOOK", True)  # a test judges where the hook does; one that stands for a shell says so
    # Each test starts with what a new process holds of a call, never what the test before it left (2026-12-24: the archive's
    # reader of shell lines needed an entry only a judged call made, and its tests passed in a run and failed alone).
    UNJUDGED.update({} if UNJUDGED else copy.deepcopy(guards._CALL))
    monkeypatch.setattr(guards, "_CALL", copy.deepcopy(UNJUDGED))
    return home


UNJUDGED = {}  # guards._CALL as the module makes it, kept from before the first test


@pytest.fixture
def clients(tmp_path, monkeypatch):
    """Stand-ins for the commands that wake a Codex and a Muse session, where the doctor's finder looks first, in a run that
    counts as outside any sandbox, as a self-hosted CI job is not. Each writes its arguments to `<name>.log`, a line a run,
    and fails with the text of `<name>.fails` where that file is there."""
    from synthesis import doctor, sandbox
    folder = tmp_path / "clients"
    folder.mkdir()
    for name in ("codex", "muse"):
        (folder / name).write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$0.log"\n[ ! -f "$0.fails" ] || { cat "$0.fails" >&2; exit 1; }\n')
        (folder / name).chmod(0o755)
        monkeypatch.setenv(doctor.CLIENT_ENV[name], str(folder / name))
    monkeypatch.setattr(sandbox, "in_sandbox", lambda: False)
    return folder


@pytest.fixture(autouse=True)
def no_tag_check_reaches_github(monkeypatch):
    """The PR gate's tag check asks GitHub's https URL of a gated repository (H1-F8), and no test reaches the network: the
    URL is a closed port on this machine, so the call fails at once, as a call to a repository that cannot be asked
    fails. A test that needs GitHub's answer mocks it (test_guard_git_runs_nothing.py)."""
    from synthesis import guards
    monkeypatch.setattr(guards, "TAGS_ASKED", "https://127.0.0.1:1/{}.git", raising=False)


EARLY = {"compared": 0, "early": 0, "late": 0, "differed": 0}  # over the whole run, for its last lines
WHOLE_READING_SECONDS = 20.0


@pytest.fixture(autouse=True)
def early_answers(monkeypatch):
    """Every program a test has the guard read that is found to hold no write is read again with the early answer off
    (guards.EARLY_ANSWER), under a time limit of its own, and the test fails at its end if the whole reading says
    anything else. The two must agree, or the early answer lets through what the guard's reader would hold. What
    differs is collected, never raised inside the guard's call, where a caller may catch it. The second reading leaves
    the call as it found it: its memory is a copy, and the call's deadline moves by what the reading took."""
    from synthesis import guards
    differ = []

    def watch(read):
        def reading(*args, **more):
            found = read(*args, **more)
            if not guards.EARLY_ANSWER or tuple(found) != (False, False):
                return found
            kept, began = dict(guards._CALL), guards.time.monotonic()
            until = began + WHOLE_READING_SECONDS
            whole = {**more, "until": until} if len(args) < 8 else more
            guards._CALL.update({k: v.copy() if isinstance(v, (dict, list, set)) else v for k, v in kept.items()}, until=until)
            guards.EARLY_ANSWER = False
            EARLY["compared"] += 1
            EARLY["early"] += found is guards.NOTHING
            try:
                again = read(*args[:7], *([until] if len(args) > 7 else []), **whole)
            except TimeoutError:
                again = None
                EARLY["late"] += 1
            except RecursionError:
                again = "too deep to follow"
            finally:
                guards.EARLY_ANSWER = True
                guards._CALL.clear()
                guards._CALL.update(kept)
                if isinstance(kept.get("until"), float):
                    guards._CALL["until"] += guards.time.monotonic() - began
            if again is not None and again != (False, False):
                EARLY["differed"] += 1
                differ.append(f"the whole reading says {again!r} of: {args[0][:2000]}")
            return found
        return reading
    monkeypatch.setattr(guards, "_python_writes", watch(guards._python_writes))
    yield SimpleNamespace(watch=watch, differ=differ, counts=EARLY)
    assert not differ, "an early answer the whole reading does not give (make `quiet` in guards._python_writes stricter):\n" + "\n---\n".join(differ)


def pytest_terminal_summary(terminalreporter):
    if EARLY["compared"]:
        terminalreporter.write_line("programs read again whole: {compared}, {early} of them answered early; {differed} differed, {late} ran out of "
                                    "time".format(**EARLY))


@pytest.fixture
def github_tags(monkeypatch):
    """GitHub's answer to the tag check, from local bare repositories: after `serve("<owner>/<repo>", <bare>)`, the tag
    check's https call for that gated repository answers with the version tags the bare one holds; it asks GitHub
    (H1-F8), which no test reaches. Every other call runs as it would."""
    served, real = {}, subprocess.run

    def run(argv, *rest, **kw):
        url = next((str(a) for a in argv if str(a).startswith("https://")), "") if "ls-remote" in argv else ""
        bare = served.get(url.split("/", 3)[-1][:-len(".git")].lower()) if url.endswith(".git") else None
        if bare is None:
            return real(argv, *rest, **kw)
        return real(["git", "ls-remote", "--tags", "--refs", str(bare), "refs/tags/v*"], capture_output=True, text=kw.get("text", False),
                    timeout=30, stdin=subprocess.DEVNULL)
    monkeypatch.setattr(subprocess, "run", run)
    return lambda repo, bare: served.__setitem__(repo.lower(), bare)


PACE_WORK_MS = 7.0  # what `_work` takes on the principal's Mac under Python 3.12 (9.3 under Apple's 3.9), 2026-11-12


def _work() -> None:
    """A fixed piece of ordinary work for `pace`: text built, written as JSON and read back, searched and split."""
    lines = [f"line {i} of ordinary tool output" for i in range(20_000)]
    json.loads(json.dumps(lines))
    re.findall(r"\bline (\d+) of\b", "\n".join(lines))
    sum(len(line.split()) for line in lines)


@pytest.fixture
def pace():
    """How many times slower than the principal's Mac this machine is running Python at this moment; never under 1.

    A test that holds a piece of work to a time writes the bound for that Mac and multiplies it by this:
    `assert took < 0.2 * pace`. There the bound is as written. On a shared runner, several times slower and no two
    alike, it stretches by what the same fixed work takes on that runner now, so the test still fails for work that
    got slower and no longer for a machine that is."""
    def once() -> float:
        began = time.perf_counter()
        _work()
        return time.perf_counter() - began
    return max(1.0, min(once() for _ in range(3)) * 1000 / PACE_WORK_MS)


# Runs a call as the interpreter would and writes down, for each import statement the call's own code runs (its
# script or its `-c` program, and the synthesis modules), which module asked for what. At a module's top or inside a
# function is the same to it: what runs is recorded, and what never runs is not.
_ASKED = r'''
import builtins, json, runpy, sys
asked, real, call = {}, builtins.__import__, sys.argv[1:]
def traced(name, globals=None, locals=None, fromlist=(), level=0):
    who = (globals or {}).get("__name__") or ""
    if not level and (who == "__main__" or who.split(".")[0] == "synthesis"):
        asked.setdefault(name, who)
    return real(name, globals, locals, fromlist, level)
builtins.__import__ = traced
try:
    if call[0] == "-c":
        sys.argv = ["-c"] + call[2:]
        exec(compile(call[1], "<the caller>", "exec"), {"__name__": "__main__"})
    else:
        sys.argv = call
        runpy.run_path(call[0], run_name="__main__")
except SystemExit:
    pass
finally:
    builtins.__import__ = real
    print("\nasked " + json.dumps(asked), file=sys.stderr)
'''


@pytest.fixture
def compiled_runtime(isolated_home):
    """The runtime as the installer leaves it in a home: copied, and compiled for the interpreter that installed it."""
    from synthesis import install
    install.install(Path(__file__).resolve().parents[1])
    return isolated_home / "current"


@pytest.fixture
def clean_checkouts(isolated_home, tmp_path):
    """What a publish's clean checkout holds on disk whenever a commit is judged in it, oldest first: [its files]. A pre-commit
    hook in synthesis's own hooks folder writes it down, in front of the commit check where that is installed: a hook anywhere
    else would be the repository's own, which may read any file."""
    from synthesis import checkout
    hooks, log = isolated_home / "git-hooks", tmp_path / "on-disk"
    hook, behind = hooks / "pre-commit", hooks / "behind" / "pre-commit"  # the check reads the event off its launcher's name
    behind.parent.mkdir(parents=True)
    log.mkdir()
    if hook.exists():
        hook.rename(behind)
    hook.write_text(f"""#!/bin/sh
n=$(ls '{log}' | wc -l | tr -d ' ')
{{ printf '%s\\0' "$(pwd -P)"; find . -name .git -prune -o '(' -type f -o -type l ')' -print0; }} > '{log}'/"$n"
[ ! -x '{behind}' ] || exec '{behind}' "$@"
""", encoding="utf-8")
    hook.chmod(0o755)
    subprocess.run(["git", "config", "--file", os.environ["GIT_CONFIG_GLOBAL"], "core.hooksPath", str(hooks)], check=True)

    def read() -> list:
        runs = [at.read_text(encoding="utf-8").split("\0")[:-1] for at in sorted(log.iterdir(), key=lambda at: int(at.name))]
        return [{name[2:] for name in names} for top, *names in runs if os.path.basename(top).startswith(checkout.INTEGRATION)]
    return read


@pytest.fixture
def slow_disk(tmp_path, monkeypatch):
    """A busy Mac, where git takes ten seconds for each file it writes into a checkout or takes out of one, and is stopped once
    that passes the limit its caller gave it: sixty files take ten minutes. Returns the folder temporary ones are made in."""
    temporary, run = tmp_path / "temporary", subprocess.run
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))

    def files() -> int:
        count = 0
        for _, folders, names in os.walk(tmp_path):
            folders[:] = [name for name in folders if not name.endswith(".git") and name != "synthesis-home"]
            count += len(names)
        return count

    def paced(command, *args, timeout=None, **kwargs):
        before = files()
        done = run(command, *args, timeout=timeout, **kwargs)
        if timeout and abs(files() - before) * 10 > timeout:
            raise subprocess.TimeoutExpired(command, timeout)
        return done
    monkeypatch.setattr(subprocess, "run", paced)
    return temporary


@pytest.fixture
def hook_budget(compiled_runtime):
    """Holds one hook call, as a fresh interpreter runs it from the installed runtime, to the hook budget on
    whatever machine runs the test. Returns what the call printed the first time it ran.

    The budget is 50 ms on the principal's Mac, where the doctor's self-test holds it. A shared runner is several
    times slower and no two are alike (2026-11-12: a fixed 150 ms failed on a runner whose fastest run took 156 ms).
    A bare interpreter start is no steadier a unit: the guard hook took 2.2 times one on one machine and 7.1 times
    one on another, where a process starts in 3 ms. So the unit is what a fresh interpreter takes to load the
    standard-library modules the call needs, timed beside the call, round by round, so both meet the same machine at
    the same moment; the fastest round is each one's own cost. The call may take twice that: its own code may cost as
    much again as the library it stands on. Measured on ten interpreters and machines (Python 3.9 to 3.15, macOS and
    Linux, one of them emulated), the guard hook took 1.1 to 1.5 times. With its runtime not compiled it took 2.7
    times on this Mac and under 2 where starting a process costs more than compiling does, so a call that loads the
    runtime is first held to a runtime that is compiled: the installer's own check, asked directly.

    Every run here is told to write no bytecode, as a session's hooks are: a process that may write it compiles the
    runtime at its first call, and the budget would then time compiled code whatever the installer had left. One
    start before them, free to write, lets an interpreter that keeps compiled code in a folder of its own keep the
    standard library's there.

    One block of rounds does not always hold a quiet run of the call: other work on the machine stretches the
    longer run more (2026-11-13: on a runner whose whole job ran at half its usual speed, the guard hook's fastest
    of fifteen read 92 ms beside 45 for its modules, with nothing in the hook changed). So a call that is over is
    timed for a second block and a third, every round counted, and fails only if its fastest run of them all is over.

    The test names the modules, and they are exactly what the call's own code imports while it runs, at a module's
    top or inside a function: one more is paid on every call, so it is taken out of the call's path or named in the
    test, where a reviewer sees it. A module named that nothing of the call's own imports is refused too, since the
    allowance is measured from what is named."""
    from synthesis import install
    python = install.pinned(compiled_runtime.parent) or sys.executable  # as the launchers run it: pinned, -I -S (5.24.0)

    def hold(call: list, needs: tuple, rounds: int = 15, **run) -> str:
        quiet = {**run, "env": {**run.get("env", os.environ), "PYTHONDONTWRITEBYTECODE": "1"}}
        first = subprocess.run([python, "-I", "-S", "-B", "-c", _ASKED, *call], capture_output=True, text=True, **quiet)
        asked = json.loads(first.stderr.rsplit("\nasked ", 1)[1])
        script = "the caller" if call[0] == "-c" else Path(call[0]).name
        unnamed = sorted(name for name in asked if name.split(".")[0] != "synthesis" and name not in needs)
        assert not unnamed, ("; ".join(f"{asked[name].replace('__main__', script)} imports {name} while the call runs"
                                       for name in unnamed)
                             + ": every call pays for it, so take it out of the call's path or name it in the test's needs")
        idle = sorted(set(needs) - set(asked))
        assert not idle, f"{', '.join(idle)} is named as a need and nothing of the call's own imports it: take it out"
        if "synthesis" in asked:
            assert install._compiled(compiled_runtime / "synthesis"), (
                "the runtime is not compiled for this interpreter, so every call compiles it from its source: the "
                "installer's compile step, or what became of what it wrote, is at fault")

        def once(args: list, **how) -> float:
            began = time.perf_counter()
            subprocess.run([python, "-I", "-S", "-B", *args], capture_output=True, text=True, check=True, **how)
            return time.perf_counter() - began
        floor = ["-c", "import " + ", ".join(needs)]
        once(floor, env={key: value for key, value in os.environ.items() if key != "PYTHONDONTWRITEBYTECODE"})
        took = []
        for _ in range(3):  # a call over its allowance is timed for two more blocks of rounds before it is called slow
            took += [(once(floor, env=quiet["env"]), once(call, **quiet)) for _ in range(rounds)]
            least, cost = (min(column) * 1000 for column in zip(*took))
            if cost < 2 * least:
                break
        assert cost < 2 * least, f"the call took {cost:.0f} ms; its standard-library modules alone load in {least:.0f} ms here"
        return first.stdout
    return hold


@pytest.fixture
def write_config(isolated_home):
    def write(data: dict):
        isolated_home.mkdir(parents=True, exist_ok=True)
        (isolated_home / "config.json").write_text(json.dumps(data), encoding="utf-8")
    return write


@pytest.fixture
def principal(tmp_path, monkeypatch):
    """The principal's side of an approval: they type "approve <code>" in this session, which the harness
    records in its transcript (Claude Code's format here), and the prompt hook grants it. A script run from a
    harness shell finds the session's transcript where the prompt hook recorded it (5.22.1), as here."""
    record = tmp_path / "claude-config" / "projects" / "-work" / "S-principal.jsonl"
    record.parent.mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))
    monkeypatch.setenv("SYNTHESIS_SESSION", "S-principal")
    from synthesis import approvals
    approvals.remember("S-principal", str(record))  # as the prompt hook records it, with the folders its environment names

    def approve(reason: str, prompt: str = "approve {code}", grant: bool = True):
        from synthesis import approvals
        code = re.search(r"\bcode ([a-z0-9]{6})\b", reason).group(1)
        when = (datetime.now(timezone.utc) + timedelta(milliseconds=5)).isoformat()
        with record.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "timestamp": when, "origin": {"kind": "human"}, "sessionId": "S-principal",
                                     "message": {"role": "user", "content": prompt.format(code=code)}}) + "\n")
        return approvals.grant_from_prompt(prompt.format(code=code)) if grant else code

    approve.transcript = record
    return approve


@pytest.fixture
def sender_session(principal):
    """The existing test client's session, before it has approved any individual send."""
    principal.transcript.touch()
    return {"session_id": principal.transcript.stem, "transcript_path": str(principal.transcript)}
