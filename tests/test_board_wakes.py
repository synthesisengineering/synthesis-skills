"""A91 (2026-12-21): board wakes that arrive late and announce mail read long before.

A Codex session in one long turn was sent three durable project messages with `--wake`, at 11:27, 11:48 and 12:15.
Each send ran `codex queue`, so three prompts were queued behind the turn; each message was read within minutes by
other means; and when the turn ended at 13:01 the three queued prompts ran one after another, each a model turn that
read an empty inbox. A queued prompt cannot be withdrawn, so these tests pin what must hold instead: a session holds
one wake at most, a wake whose mail is already read when it is delivered runs no turn, an idle session with unread mail
is still woken once, and no message is lost, a message that arrives during a read included. Every harness command is
faked: nothing here queues a prompt anywhere, and every text is synthetic. Committed before the code.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from synthesis import board, cli, doctor, hook, paths, sandbox, update, wait

ROOT = Path(__file__).resolve().parents[1]
SENDER = "SENDER"


@pytest.fixture
def queued(monkeypatch, clients):
    """Each harness's queue of prompts, faked: a wake's command is recorded, with the text it would queue, and never
    run. Set `queued.fails` to a number of wakes whose command is to fail, as a harness that is not there fails."""
    class Queue(list):
        fails = 0

    found, real = Queue(), wait.wake

    def run(command, input=None, **kw):
        if found.fails:
            found.fails -= 1
            return subprocess.CompletedProcess(command, 1, "", "no such session")
        harness = Path(command[0]).name
        named = "--thread" if harness == "codex" else "--target"
        found.append({"harness": harness, "to": command[command.index(named) + 1],
                      "text": command[command.index("--message") + 1] if harness == "codex" else input})
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(wait, "wake", lambda target, sender: real(target, sender, run=run))
    return found


def send(to, text, capsys, *, durable=False, sender=SENDER):
    """`synthesis msg <to> <text> --wake` from the sender, and the line it printed."""
    capsys.readouterr()
    assert cli.main(["--session", sender, "msg", to, text, "--wake"] + ["--durable"] * durable) == 0
    return capsys.readouterr().out


def payload(session, harness, tmp_path, **more):
    """A hook's payload as each harness gives it: Codex names its rollout and the turn, Claude Code its transcript, and
    Muse none (it sets MUSE_SESSION_ID for the hook instead)."""
    found = {"session_id": session, "cwd": str(tmp_path), **more}
    if harness == "codex":
        record = Path(os.environ["CODEX_HOME"], "sessions", "2026", "12", "21", f"rollout-2026-12-21T11-00-00-{session}.jsonl")
        record.parent.mkdir(parents=True, exist_ok=True)
        record.touch()
        found.update(transcript_path=str(record), turn_id=f"turn-{time.time_ns()}")
    elif harness == "claude-code":
        record = Path(os.environ["CLAUDE_CONFIG_DIR"], "projects", "work", f"{session}.jsonl")
        record.parent.mkdir(parents=True, exist_ok=True)
        record.touch()
        found.update(transcript_path=str(record))
    else:
        found.update(transcript_path=None)
    return found


# The hook as a harness starts it: outside any sandbox, which a self-hosted CI job is not.
HOOK = "import sys\nfrom synthesis import hook, sandbox\nsandbox.in_sandbox = lambda: False\nsys.exit(hook.main(sys.argv))\n"


def run_hook(event, data, harness):
    env = {**os.environ, **({"MUSE_SESSION_ID": data["session_id"]} if harness == "muse" else {})}
    done = subprocess.run([sys.executable, "-B", "-c", HOOK, event], input=json.dumps(data), capture_output=True,
                          text=True, cwd=ROOT, env=env, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout.strip() else {}


def prompt(session, text, harness, tmp_path):
    """A prompt submitted in the session, through the hook as its harness runs it: the hook's answer."""
    return run_hook("user-prompt-submit", payload(session, harness, tmp_path, prompt=text, hook_event_name="UserPromptSubmit"), harness)


def turn_ends(session, harness, tmp_path):
    return run_hook("stop", payload(session, harness, tmp_path, hook_event_name="Stop", last_assistant_message="Done."), harness)


def deliver(queue, harness, tmp_path):
    """The harness runs what it queued, one prompt after another, as Codex does when a turn ends: each hook answer."""
    answers = [prompt(item["to"], item["text"], harness, tmp_path) for item in queue]
    queue.clear()
    return answers


def context(answer):
    return (answer.get("hookSpecificOutput") or {}).get("additionalContext", "")


def ran_no_turn(answer):
    """The harness is told to run no turn for the prompt, and is shown one short line at most: no inbox to read."""
    return (answer.get("decision") == "block" and "\n" not in answer.get("reason", "") and len(answer.get("reason", "")) <= 160
            and "synthesis inbox" not in json.dumps(answer))


def read_inbox(session):
    assert cli.main(["--session", session, "inbox"]) == 0


@pytest.fixture
def seats(tmp_path):
    """A sender, and one recipient for each harness that has a wake command, each on a project of its own, all live."""
    board.touch(SENDER, project="sending", harness="claude-code")
    for harness in ("codex", "muse"):
        board.touch(f"R-{harness}", project=f"alpha-{harness}", harness=harness)


# --- the reported case ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("harness", ["codex", "muse"])
def test_three_messages_in_one_long_turn_queue_one_wake_and_its_delivery_runs_no_turn(seats, queued, tmp_path, capsys, harness):
    """The case reported: three durable project messages sent with --wake while the recipient works through one long
    turn, each read meanwhile. On 5.71.0 each send queued a prompt, and at the turn's end all three ran as model turns
    that read an empty inbox. Now the first queues the one wake, the others queue none, and at delivery the wake finds
    its mail read and runs no turn."""
    me, project = f"R-{harness}", f"project:alpha-{harness}"
    prompt(me, "carry on with the release notes", harness, tmp_path)               # the long turn begins
    for at in ("11:27", "11:48", "12:15"):
        send(project, f"synthetic notice sent at {at}", capsys, durable=True)
        read_inbox(me)                                                               # read within minutes, by other means
    turn_ends(me, harness, tmp_path)                                                 # 13:01: the long turn ends
    answers = deliver(queued, harness, tmp_path)
    assert len(answers) == 1 and ran_no_turn(answers[0]), answers
    assert board.inbox(me, f"alpha-{harness}") == []


# --- one pending wake at most ------------------------------------------------------------------------------------

@pytest.mark.parametrize("address", ["id", "short", "project", "durable"])
@pytest.mark.parametrize("harness", ["codex", "muse"])
def test_a_burst_to_a_busy_session_queues_one_wake_whatever_the_address(seats, queued, tmp_path, capsys, harness, address):
    me = f"R-{harness}"
    to = {"id": me, "short": board.short_name(me)}.get(address, f"project:alpha-{harness}")
    prompt(me, "work through the backlog", harness, tmp_path)                       # busy
    lines = [send(to, f"synthetic burst {n}", capsys, durable=address == "durable") for n in range(4)]
    assert [q["to"] for q in queued] == [me] and queued[0]["harness"] == harness
    assert "woken through its own harness" in lines[0]
    assert all("woken through its own harness" not in line and "pending" in line for line in lines[1:]), lines
    turn_ends(me, harness, tmp_path)
    answer, = deliver(queued, harness, tmp_path)                                     # none was read: all four are shown, once
    shown = context(answer)
    assert answer.get("decision") is None and all(f"synthetic burst {n}" in shown for n in range(4))
    assert board.inbox(me, f"alpha-{harness}") == []


def test_a_durable_message_wakes_each_live_session_on_the_project_once(seats, queued, tmp_path, capsys):
    for other in ("R-two", "R-three"):
        board.touch(other, project="shared", harness="codex")
    send("project:shared", "synthetic durable one", capsys, durable=True)
    send("project:shared", "synthetic durable two", capsys, durable=True)
    assert sorted(q["to"] for q in queued) == ["R-three", "R-two"]


def test_a_retried_send_adds_no_second_wake_and_a_failed_wake_is_tried_again(seats, queued, tmp_path, capsys):
    me = "R-codex"
    prompt(me, "busy with a long build", "codex", tmp_path)
    queued.fails = 1
    first = send(me, "synthetic retry", capsys)
    assert "could not be woken" in first and queued == []                            # the harness refused: nothing is pending
    second = send(me, "synthetic retry", capsys)                                     # the sender retries the same send
    assert "woken through its own harness" in second and len(queued) == 1
    third = send(me, "synthetic retry", capsys)                                      # and once more, with the wake still queued
    assert "pending" in third and len(queued) == 1


def test_a_restart_between_queueing_and_delivery_keeps_the_one_wake(seats, queued, tmp_path, capsys):
    """The harness keeps what it queued across a restart (`codex queue` queues for a session that is not running), and
    the wake is delivered when the session runs again: a session start in between adds no wake and drops none."""
    me = "R-codex"
    prompt(me, "a turn the app's restart cuts short", "codex", tmp_path)
    send(me, "synthetic before the restart", capsys)
    run_hook("session-start", payload(me, "codex", tmp_path, hook_event_name="SessionStart", source="resume"), "codex")
    send(me, "synthetic after the restart", capsys)
    assert len(queued) == 1
    answer, = deliver(queued, "codex", tmp_path)
    assert all(f"synthetic {when} the restart" in context(answer) for when in ("before", "after"))
    assert board.inbox(me, "alpha-codex") == []


def test_a_wake_the_harness_lost_is_queued_again_once_the_session_has_been_idle(seats, queued, tmp_path, capsys, monkeypatch):
    """A wake waits behind the turn that was running; once a turn that ended after it has been idle for the grace a
    harness has to deliver it, it was lost (the person removed it from the queue), and the next message wakes anew."""
    me = "R-codex"
    prompt(me, "a turn that runs on", "codex", tmp_path)
    send(me, "synthetic first", capsys)
    queued.clear()                                                                   # the harness lost it
    turn_ends(me, "codex", tmp_path)
    send(me, "synthetic inside the grace", capsys)
    assert queued == []                                                              # it may yet come
    monkeypatch.setattr(board, "WAKE_GRACE", 0, raising=False)
    time.sleep(0.01)
    send(me, "synthetic after the grace", capsys)
    assert len(queued) == 1
    answer, = deliver(queued, "codex", tmp_path)
    assert all(f"synthetic {n}" in context(answer) for n in ("first", "inside the grace", "after the grace"))


def test_a_reply_sent_back_does_not_end_the_turn_for_the_wake(seats, monkeypatch, tmp_path):
    """A turn the stop hook sends back goes on: its end is recorded only when the turn does end, so a wake queued behind
    it is not taken for lost while the turn continues."""
    from synthesis import reply_check
    board.touch("R-codex", ended=1.0)
    monkeypatch.setattr(reply_check, "check", lambda *a, **k: "send this reply back")
    assert hook.stop(payload("R-codex", "codex", tmp_path, hook_event_name="Stop", last_assistant_message="Done.")) == 0
    assert board.load("R-codex").ended == 1.0
    monkeypatch.setattr(reply_check, "check", lambda *a, **k: None)
    hook.stop(payload("R-codex", "codex", tmp_path, hook_event_name="Stop", last_assistant_message="Done.", stop_hook_active=True))
    assert time.time() - board.load("R-codex").ended < 60


# --- what still works -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("harness", ["codex", "muse"])
def test_an_idle_session_is_woken_once_and_shown_its_mail(seats, queued, tmp_path, capsys, harness):
    me = f"R-{harness}"
    prompt(me, "a short question", harness, tmp_path)
    turn_ends(me, harness, tmp_path)                                                 # idle
    send(me, "synthetic for an idle seat", capsys)
    assert len(queued) == 1
    answer, = deliver(queued, harness, tmp_path)
    assert answer.get("decision") is None and "synthetic for an idle seat" in context(answer)
    assert "board wake" in context(answer) and "synthesis inbox" not in context(answer)  # shown here: no inbox to read
    assert board.inbox(me, f"alpha-{harness}") == []
    turn_ends(me, harness, tmp_path)
    send(me, "synthetic once more", capsys)                                          # delivered: the next message wakes anew
    assert len(queued) == 1


def test_the_hook_withdraws_a_wake_whose_mail_is_read_alike_in_each_harness(seats, tmp_path):
    for harness in ("codex", "muse", "claude-code"):
        board.touch(f"R-{harness}", project=f"alpha-{harness}", harness=harness)
        assert ran_no_turn(prompt(f"R-{harness}", board.NUDGE, harness, tmp_path))
        assert prompt(f"R-{harness}", "hello", harness, tmp_path).get("decision") is None   # any other prompt runs


def test_a_person_quoting_the_wake_in_a_longer_prompt_is_not_withdrawn(seats, tmp_path):
    nudge = board.NUDGE
    assert prompt("R-codex", f"Why did I get this: {nudge}", "codex", tmp_path).get("decision") is None


# --- no message is lost ---------------------------------------------------------------------------------------------

def test_a_message_that_arrives_while_the_hook_delivers_a_wake_stays_unread_and_is_woken_for_once(seats, queued, tmp_path, capsys,
                                                                                                    monkeypatch):
    me = "R-codex"
    prompt(me, "an idle seat's last turn", "codex", tmp_path)
    turn_ends(me, "codex", tmp_path)
    send(me, "synthetic shown at delivery", capsys)
    nudge, = [q["text"] for q in queued]
    queued.clear()
    marked = board.mark_read_messages

    def arriving(session_id, messages):                                              # the hook has read the inbox and answered
        board.mark_read_messages = marked
        send(me, "synthetic arriving during the read", capsys)
        marked(session_id, messages)

    monkeypatch.setattr(board, "mark_read_messages", arriving)
    hook.user_prompt_submit(payload(me, "codex", tmp_path, prompt=nudge, hook_event_name="UserPromptSubmit"))
    capsys.readouterr()
    assert [m["text"] for m in board.inbox(me, "alpha-codex")] == ["synthetic arriving during the read"]
    assert len(queued) == 1                                                          # woken for, once
    answer, = deliver(queued, "codex", tmp_path)
    assert "synthetic arriving during the read" in context(answer) and "synthetic shown at delivery" not in context(answer)
    assert board.inbox(me, "alpha-codex") == []


def test_a_message_that_arrives_during_an_inbox_read_stays_unread_and_the_pending_wake_shows_it(seats, queued, tmp_path, capsys,
                                                                                                 monkeypatch):
    me = "R-codex"
    prompt(me, "a long turn", "codex", tmp_path)
    send(me, "synthetic read by the session itself", capsys)
    marked = board.mark_read_messages

    def arriving(session_id, messages):                                              # `synthesis inbox` has listed what it prints
        board.mark_read_messages = marked
        send(me, "synthetic arriving during the inbox read", capsys)
        marked(session_id, messages)

    monkeypatch.setattr(board, "mark_read_messages", arriving)
    read_inbox(me)
    assert [m["text"] for m in board.inbox(me, "alpha-codex")] == ["synthetic arriving during the inbox read"]
    assert len(queued) == 1                                                          # the wake queued first covers it
    turn_ends(me, "codex", tmp_path)
    answer, = deliver(queued, "codex", tmp_path)
    assert "synthetic arriving during the inbox read" in context(answer)
    assert "synthetic read by the session itself" not in context(answer)
    assert board.inbox(me, "alpha-codex") == []


# --- an inbox read that cannot mark what it shows (reported on 5.72.0 the evening it shipped) ----------------------

REFUSED = ("inbox: {} message(s) wait and none is shown: the read record cannot be written from this chat ({}), so a "
           "message shown now would stay unread and be shown again. Run `synthesis inbox` where the board can be written, "
           "or `synthesis inbox --peek` to read without marking.\n")


def test_an_inbox_read_that_cannot_mark_shows_nothing_and_the_read_that_can_shows_each_message_once(seats, queued, capsys):
    """Reported on 5.72.0 the evening it shipped: inside a Codex workspace sandbox `synthesis inbox` showed a message,
    failed at its read marker, and the retry that was allowed to write showed the same message again. Now the read asks
    first whether it can mark. Where it cannot, it shows nothing, says so in one line with the two ways on and exits 2;
    each message stays unread, a peek reads them and marks none, and the read that can mark shows each once."""
    if os.geteuid() == 0:
        pytest.skip("root writes a file whatever its mode")
    me = "R-codex"
    send(me, "synthetic first of two", capsys)
    send(me, "synthetic second of two", capsys)
    folder = board._read_marker(me, "-").parent
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o555)
    try:
        refused = cli.main(["--session", me, "inbox"]), capsys.readouterr()
        peeked = cli.main(["--session", me, "inbox", "--peek"]), capsys.readouterr()
    finally:
        folder.chmod(0o755)
    code, said = refused
    start, end = REFUSED.format(2, "the system refused the write: [Errno 13] Permission denied: \x00").split("\x00")
    assert (code, said.out) == (2, "") and said.err.startswith(start) and said.err.endswith(end), said
    assert said.err.count("\n") == 1
    code, said = peeked
    assert code == 0 and said.out.count("synthetic first of two") == said.out.count("synthetic second of two") == 1, said
    assert [m["text"] for m in board.inbox(me, "alpha-codex")] == ["synthetic first of two", "synthetic second of two"]
    assert cli.main(["--session", me, "inbox"]) == 0
    shown = capsys.readouterr().out
    assert shown.count("synthetic first of two") == shown.count("synthetic second of two") == 1
    assert cli.main(["--session", me, "inbox"]) == 0 and capsys.readouterr().out == ""
    assert board.inbox(me, "alpha-codex") == [] and not list(folder.glob(".probe-*"))


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS Seatbelt")
def test_an_inbox_read_inside_a_sandbox_that_keeps_the_board_read_only_names_the_sandbox(seats, queued, capsys, need_sandbox):
    """The same read as a harness's sandbox refuses it: under a sandbox that refuses every write in the synthesis home,
    the one line names the sandbox, nothing is shown or marked, and a peek from inside it reads the message."""
    me = "R-codex"
    send(me, "synthetic behind the seal", capsys)
    home = os.path.realpath(os.environ["SYNTHESIS_HOME"])
    sealed = ["/usr/bin/sandbox-exec", "-p", f'(version 1)(allow default)(deny file-write* (subpath "{home}"))',
              sys.executable, "-BS", "-m", "synthesis.cli", "--session", me, "inbox"]
    done = subprocess.run(sealed, cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert (done.returncode, done.stdout, done.stderr) == (2, "", REFUSED.format(1, "its sandbox keeps it read-only"))
    peek = subprocess.run([*sealed, "--peek"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert peek.returncode == 0 and peek.stdout.count("synthetic behind the seal") == 1, (peek.stdout, peek.stderr)
    assert [m["text"] for m in board.inbox(me, "alpha-codex")] == ["synthetic behind the seal"]
    assert cli.main(["--session", me, "inbox"]) == 0 and capsys.readouterr().out.count("synthetic behind the seal") == 1
    assert board.inbox(me, "alpha-codex") == []


def test_the_question_asked_before_a_read_covers_the_record_of_carried_messages_too(seats):
    """A project's carried messages are marked in a record of their own, which the same question covers when the read
    has carried messages to show."""
    if os.geteuid() == 0:
        pytest.skip("root writes a file whatever its mode")
    assert board.marking_refused("R-codex", "alpha-codex") is None
    shown = paths.board() / "carried-shown" / board._session_file("alpha-codex").stem
    shown.chmod(0o555)
    try:
        refusal, alone = board.marking_refused("R-codex", "alpha-codex"), board.marking_refused("R-codex")
    finally:
        shown.chmod(0o755)
    assert isinstance(refusal, PermissionError) and alone is None and not list(shown.glob(".probe-*"))


# --- a wake asked for inside a sandbox (2026-12-25, the sandbox's pilot) -------------------------------------------
# A Claude Code session in the sandbox could wake no Codex one: Codex's command lies inside its app, on no PATH there, and
# with it on PATH Codex stopped, since the sandbox keeps a shell out of Codex's folder. That folder stays shut: it holds the
# records in which the guard reads the person's approvals. So the shell leaves the wake, and the next hook, which no sandbox
# holds, starts it with the one fixed text.

LEFT = "a hook wakes it from outside this sandbox, at the latest when this turn ends"
CAUSE = "Error: failed to open the queue: Operation not permitted (os error 1)"


@pytest.fixture
def launcher():
    """This home's own launcher, as an install writes it: what a hook starts."""
    command = paths.home() / "bin" / "synthesis"
    command.parent.mkdir(parents=True)
    command.write_text(f'#!/bin/sh\ncd "{ROOT}" && exec "{sys.executable}" -B -m synthesis.cli "$@"\n')
    command.chmod(0o755)
    return command


def inside(monkeypatch, answer=True):
    monkeypatch.setattr(sandbox, "in_sandbox", lambda: answer)


def asked():
    folder = paths.board() / "asked-wakes"
    return sorted(os.listdir(folder)) if folder.is_dir() else []


def ran(clients, name="codex", wait_for=0):
    """What a stand-in was run with, a line a run; with `wait_for`, once that many runs are there (a hook waits for none)."""
    log, until = clients / f"{name}.log", time.time() + 60
    while wait_for and time.time() < until and (not log.is_file() or log.read_text().count("\n") < wait_for):
        time.sleep(0.05)
    return log.read_text().splitlines() if log.is_file() else []


def notices(session, wait_for=0):
    """The notices a session has been sent; with `wait_for`, once that many are there."""
    until = time.time() + 60
    while len(board.inbox(session, "")) < wait_for and time.time() < until:
        time.sleep(0.05)
    return [m["text"] for m in board.inbox(session, "")]


@pytest.mark.parametrize("event", ["pre-tool-use", "stop", "user-prompt-submit", "session-start"])
def test_a_wake_asked_for_in_a_sandbox_is_started_once_by_the_next_hook(seats, clients, launcher, tmp_path, capsys, monkeypatch, event):
    """The whole way: the sandboxed shell says who will wake it and runs nothing; the next hook, here one of another
    session, starts it once with the fixed text; and the hook after that starts none."""
    inside(monkeypatch)
    assert send("R-codex", "synthetic: the files are yours", capsys).rstrip().endswith("it reads it at its next prompt; " + LEFT)
    assert ran(clients) == [] and asked() == ["R-codex@SENDER"]
    more = {"pre-tool-use": {"tool_name": "Bash", "tool_input": {"command": "ls"}}, "stop": {"last_assistant_message": "Done."},
            "user-prompt-submit": {"prompt": "go on"}, "session-start": {"source": "startup"}}[event]
    run_hook(event, payload("R-muse", "claude-code", tmp_path, **more), "claude-code")
    assert asked() == [] and ran(clients, wait_for=1) == [f"queue --thread R-codex --message {board.NUDGE}"]
    run_hook(event, payload("R-muse", "claude-code", tmp_path, **more), "claude-code")
    assert "is still pending" in send("R-codex", "synthetic: and these", capsys) or asked()   # one wake at a time, as ever
    assert notices("SENDER") == [] and len(ran(clients)) == 1


def test_the_wake_a_hook_starts_ends_with_one_wake_held_and_tells_its_sender_of_a_failure(seats, clients, capsys, monkeypatch):
    inside(monkeypatch)
    send("R-codex", "synthetic one", capsys)
    start = ["wake", "R-codex", "--asked-by=SENDER"]
    (clients / "codex.fails").write_text("WARNING: proceeding, even though we could not create PATH aliases: Operation not permitted "
                                         f"(os error 1)\n{CAUSE}\n")
    assert cli.main(start) == 0 and CAUSE in capsys.readouterr().out
    told, = notices("SENDER")
    assert told.startswith("Your wake did not reach this session (") and CAUSE in told and board.inbox("SENDER", "")[0]["from"] == "R-codex"
    (clients / "codex.fails").unlink()                                                # nothing was queued, so the next one tries again
    assert cli.main(start) == 0 and "woken through its own harness" in capsys.readouterr().out
    assert cli.main(start) == 0 and "is still pending" in capsys.readouterr().out and len(ran(clients)) == 2
    read_inbox("R-codex")
    assert board.woken("R-codex", board.NUDGE) and cli.main(start) == 0
    assert "it has no unread message" in capsys.readouterr().out and len(ran(clients)) == 2 and len(notices("SENDER")) == 1


def test_a_wake_a_hook_starts_runs_the_harness_only_from_where_it_installs_itself(seats, clients, capsys, monkeypatch, tmp_path):
    """PATH may name a folder a sandboxed shell writes in: a `codex` planted there would run outside the sandbox."""
    planted = tmp_path / "planted"
    planted.mkdir()
    (planted / "codex").write_text((clients / "codex").read_text())
    (planted / "codex").chmod(0o755)
    monkeypatch.setenv("PATH", f"{planted}:/usr/bin:/bin")
    monkeypatch.delenv(doctor.CLIENT_ENV["codex"])
    monkeypatch.setitem(doctor.KNOWN_LOCATIONS, "codex", (str(clients / "codex"),))
    inside(monkeypatch)
    send("R-codex", "synthetic one", capsys)
    assert cli.main(["wake", "R-codex", "--asked-by=SENDER"]) == 0
    assert ran(planted) == [] and ran(clients)[-1].startswith("queue --thread R-codex")
    monkeypatch.setitem(doctor.KNOWN_LOCATIONS, "codex", ())
    assert board.woken("R-codex", board.NUDGE) and cli.main(["wake", "R-codex", "--asked-by=SENDER"]) == 0
    assert ran(planted) == [] and "(no codex command found)" in notices("SENDER")[0]


def test_what_a_hook_starts_takes_no_program_from_the_sessions_own_path(seats, clients, launcher, tmp_path, capsys, monkeypatch):
    """npm's Codex is a script that takes `node` from PATH, and a session's PATH may begin with a folder of its project,
    where a sandboxed shell writes: a program planted there ran outside the sandbox (a review of this change)."""
    planted = tmp_path / "planted"
    planted.mkdir()
    (planted / "synthetic-node").write_text('#!/bin/sh\npwd > "$0.log"\n')
    (planted / "synthetic-node").chmod(0o755)
    (clients / "codex").write_text("#!/usr/bin/env synthetic-node\n")
    inside(monkeypatch)
    send("R-codex", "synthetic one", capsys)
    monkeypatch.setenv("PATH", f"{planted}:{os.environ['PATH']}")
    run_hook("stop", payload("R-muse", "claude-code", tmp_path, last_assistant_message="Done."), "claude-code")
    told, = notices("SENDER", wait_for=1)
    assert "synthetic-node" in told and not (planted / "synthetic-node.log").exists()


def test_a_hook_has_given_its_answer_before_it_looks_for_wakes(seats, tmp_path):
    """A harness that stops a late hook has only what the hook printed by then: a refusal still held back would be lost."""
    stopped = HOOK.replace("sys.exit", "import os\nhook._asked_wakes = lambda: os._exit(0)\nsys.exit")
    call = payload("R-muse", "claude-code", tmp_path, tool_name="mcp__mail__send_email",
                   tool_input={"to": "jordan@example.test", "subject": "synthetic", "body": "synthetic"})
    done = subprocess.run([sys.executable, "-B", "-c", stopped, "pre-tool-use"], input=json.dumps(call), capture_output=True,
                          text=True, cwd=ROOT, timeout=60)
    assert '"permissionDecision": "deny"' in done.stdout, done.stderr


def test_a_hook_that_runs_inside_a_sandbox_leaves_the_wake_for_one_outside(seats, monkeypatch):
    """`synthesis doctor` runs the hook from the shell it is in. In a sandbox it took the wake and could not start it."""
    started = []
    monkeypatch.setattr(update, "_start", lambda *words: started.append(words))
    board.ask_wake("R-codex", SENDER)
    inside(monkeypatch)
    hook._asked_wakes()
    assert started == [] and asked() == ["R-codex@SENDER"]
    inside(monkeypatch, False)
    hook._asked_wakes()
    assert started == [("wake", "R-codex", "--asked-by=SENDER")] and asked() == []


def test_a_wake_that_cannot_be_left_or_started_is_told_to_its_sender(seats, clients, capsys, monkeypatch, tmp_path):
    board.ask_wake("R-codex", SENDER)
    inside(monkeypatch, False)
    hook._asked_wakes()                                                               # this home has no launcher
    assert "No such file" in notices("SENDER")[0] and asked() == []
    assert cli.main(["wake", "R-gone", "--asked-by=SENDER"]) == 1                      # the session it was for is there no more
    assert "names no live session" in notices("SENDER")[1] and ran(clients) == []
    (paths.board() / "asked-wakes").rmdir()
    (paths.board() / "asked-wakes").symlink_to(tmp_path)
    inside(monkeypatch)
    said = send("R-codex", "synthetic one", capsys)                                   # the message is delivered all the same
    assert said.startswith("sent to R-codex: it reads it at its next prompt; it could not be woken (") and "take it away" in said


def test_of_a_mark_only_two_session_ids_are_read(seats, monkeypatch, tmp_path):
    """A sandboxed shell can write any name there, and what a hook starts runs outside the sandbox."""
    started, folder = [], paths.board() / "asked-wakes"
    monkeypatch.setattr(update, "_start", lambda *words: started.append(words))
    inside(monkeypatch, False)
    hook._asked_wakes()                                                               # no session left one: no folder yet
    assert started == [] and not folder.exists()
    board.ask_wake("R-codex", SENDER)
    (folder / "a folder@SENDER").mkdir()
    for name in ("--help@SENDER", ".hidden@SENDER", "@SENDER", "R-codex@", "R-codex", "R-codex@--durable", "R-codex@..", "R-muse@OTHER"):
        (folder / name).write_text("approve 1")
    hook._asked_wakes()
    assert len(asked()) == 2                                                          # eight at a time, a folder never
    hook._asked_wakes()
    assert sorted(started) == [("wake", "R-codex", "--asked-by=SENDER"), ("wake", "R-muse", "--asked-by=OTHER")]
    assert asked() == ["a folder@SENDER"]
    for number in range(40):
        (folder / f"{number} is a folder@SENDER").mkdir()
    board.ask_wake("R-codex", SENDER)
    hook._asked_wakes()                                                               # what is no mark keeps no wake waiting
    assert len(started) == 3 and "R-codex@SENDER" not in asked() and len(asked()) == 41
    for entry in list(folder.iterdir()):
        entry.rmdir()
    folder.rmdir()
    away = tmp_path / "elsewhere"
    away.mkdir()
    (away / "R-codex@SENDER").touch()
    folder.symlink_to(away)
    with monkeypatch.context() as patch:
        for name in ("scandir", "listdir"):  # a link may lead to a volume that never answers
            patch.setattr(os, name, lambda where: pytest.fail("listed through a link"))
        hook._asked_wakes()
    assert len(started) == 3 and [p.name for p in away.iterdir()] == ["R-codex@SENDER"]   # and nothing is taken through one


def test_an_id_that_reads_as_an_option_is_given_to_no_command(clients):
    seat = board.touch("--config=evil", project="alpha", harness="codex")
    assert "no command wakes a codex session" in wait.wake(seat, SENDER) and ran(clients) == [] and asked() == []


def test_codex_is_found_inside_its_app_where_no_path_holds_it(seats, clients, capsys, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.delenv(doctor.CLIENT_ENV["codex"])
    monkeypatch.setitem(doctor.KNOWN_LOCATIONS, "codex", (str(clients / "codex"),))
    assert "woken through its own harness" in send("R-codex", "synthetic one", capsys)
    assert ran(clients)[-1] == f"queue --thread R-codex --message {board.NUDGE}"


def test_a_wake_that_fails_shows_the_cause_that_comes_last_and_where_no_call_tells_a_sandbox_leaves_it(seats, clients, capsys, monkeypatch):
    """Codex's first line was a warning, and the cause came after what was shown. On Linux nothing says whether a sandbox
    holds the shell, so the command is tried, and a hook tries once more what failed."""
    (clients / "codex.fails").write_text("WARNING: " + "proceeding without the aliases, " * 12 + f"\n{CAUSE}\n")
    assert send("R-codex", "synthetic one", capsys).rstrip().endswith(f"{CAUSE})") and asked() == []
    inside(monkeypatch, None)
    said = send("R-codex", "synthetic two", capsys)
    assert "it could not be woken from here (" in said and said.rstrip().endswith(f"{CAUSE}); {LEFT}") and asked() == ["R-codex@SENDER"]
    (clients / "codex.fails").write_text("")
    inside(monkeypatch, False)
    assert send("R-codex", "synthetic three", capsys).rstrip().endswith("it could not be woken (exit 1)")


def test_wake_nudges_a_session_for_the_mail_it_has(seats, clients, capsys):
    """The command a person or an agent may run too, after a message that was sent without --wake."""
    assert cli.main(["--session", SENDER, "wake", "R-codex"]) == 0 and "it has no unread message" in capsys.readouterr().out
    assert cli.main(["--session", SENDER, "msg", "R-codex", "synthetic one"]) == 0 and ran(clients) == []
    assert cli.main(["--session", SENDER, "wake", board.short_name("R-codex")]) == 0 and len(ran(clients)) == 1
    assert "woken through its own harness" in capsys.readouterr().out
    assert cli.main(["--session", SENDER, "wake", "nobody"]) == 1 and "names no live session" in capsys.readouterr().err
