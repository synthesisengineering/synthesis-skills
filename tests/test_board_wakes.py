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

from synthesis import board, cli, hook, paths, wait

ROOT = Path(__file__).resolve().parents[1]
SENDER = "SENDER"


@pytest.fixture
def queued(monkeypatch):
    """Each harness's queue of prompts, faked: a wake's command is recorded, with the text it would queue, and never
    run. Set `queued.fails` to a number of wakes whose command is to fail, as a harness that is not there fails."""
    class Queue(list):
        fails = 0

    found, real = Queue(), wait.wake

    def run(command, input=None, **kw):
        if found.fails:
            found.fails -= 1
            return subprocess.CompletedProcess(command, 1, "", "no such session")
        named = "--thread" if command[0] == "codex" else "--target"
        found.append({"harness": command[0], "to": command[command.index(named) + 1],
                      "text": command[command.index("--message") + 1] if command[0] == "codex" else input})
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(wait, "wake", lambda target: real(target, run=run))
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


def run_hook(event, data, harness):
    env = {**os.environ, **({"MUSE_SESSION_ID": data["session_id"]} if harness == "muse" else {})}
    done = subprocess.run([sys.executable, "-B", "-m", "synthesis.hook", event], input=json.dumps(data), capture_output=True,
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
