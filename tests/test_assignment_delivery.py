"""A77: the originating chat needs evidence in the addressed project's inbox."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from synthesis import assignments, board, paths


ROOT = Path(__file__).resolve().parents[1]
TARGET = "project:layout"
NOTICE = "Please review brief layout-17, revision 3, in the shared project records."


def command(session, *args):
    return subprocess.run([sys.executable, "-B", "-m", "synthesis", *args], cwd=ROOT,
                          env={**os.environ, "SYNTHESIS_SESSION": session}, capture_output=True, text=True, timeout=15)


def stop(session, harness, reply, repeated=False, *, cwd=ROOT):
    identity = {"CODEX_THREAD_ID": session} if harness == "codex" else {"CLAUDE_CODE_SESSION_ID": session, "CLAUDECODE": "1"}
    payload = {"hook_event_name": "Stop", "session_id": session, "cwd": str(cwd),
               "last_assistant_message": reply, "stop_hook_active": repeated}
    result = subprocess.run([sys.executable, "-BS", str(ROOT / "synthesis" / "hook.py"), "stop"],
                            input=json.dumps(payload), env={**os.environ, **identity},
                            cwd=cwd, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout) if result.stdout.strip() else {}


@pytest.fixture
def seats(tmp_path):
    for session, project in (("issue", "editing"), ("accept", "layout"), ("unrelated", "indexing")):
        board.touch(session, project=project)
    paths.write_json(paths.config_file(), {"knowledge_roots": [str(tmp_path / "knowledge")]})


@pytest.mark.parametrize("address", ["short", "full", "project", "durable"])
def test_wake_is_addressed_to_the_verified_destination(seats, monkeypatch, capsys, address):
    from synthesis import cli, wait
    woken = []
    monkeypatch.setattr(wait, "wake", lambda seat, sender: woken.append(seat.session) or "test wake")
    target = {"short": board.short_name("accept"), "full": "accept"}.get(address, TARGET)
    flags = ["--durable"] if address == "durable" else []
    assert cli.main(["--session", "issue", "msg", target, NOTICE, "--wake", *flags]) == 0
    assert woken == ["accept"] and "sent to " in capsys.readouterr().out
    receipt, = board.inbox("accept", "layout")
    assert receipt["to"] == target and receipt["text"] == NOTICE
    assert receipt.get("session") == (None if flags else "accept")


@pytest.mark.parametrize("change", ["missing", "malformed", "session", "target", "text", "sender", "durable", "box"])
def test_an_unverified_message_neither_claims_delivery_nor_wakes_another_chat(seats, monkeypatch, capsys, change):
    from synthesis import cli, wait
    original = board.message
    writes, wakes = [], []
    monkeypatch.setattr(wait, "wake", lambda seat, sender: wakes.append(seat.session) or "test wake")

    def altered(*args, **kwargs):
        file = original(*args, **kwargs)
        writes.append(file)
        if change == "missing":
            return file.with_name("111-22.json")
        if change == "malformed":
            file.write_text("[", encoding="utf-8")
        else:
            data = paths.read_json(file)
            if change == "box":
                file = board._box("unrelated") / file.name
            else:
                key = {"sender": "from", "target": "to"}.get(change, change)
                data[key] = True if change == "durable" else "unrelated"
            paths.write_json(file, data)
        return file

    monkeypatch.setattr(board, "message", altered)
    assert cli.main(["--session", "issue", "msg", board.short_name("accept"), NOTICE, "--wake"]) != 0
    result = capsys.readouterr()
    assert len(writes) == 1 and wakes == [] and not result.out
    assert "unverified" in result.err and "before retrying" in result.err and NOTICE not in result.err


def test_a_project_reassignment_between_write_and_wake_is_reported(seats, monkeypatch, capsys):
    from synthesis import cli, wait
    original = board.message
    monkeypatch.setattr(wait, "wake", lambda seat, sender: pytest.fail("woke a different project"))

    def moved(*args, **kwargs):
        file = original(*args, **kwargs)
        board.touch("accept", project="moved")
        return file

    monkeypatch.setattr(board, "message", moved)
    assert cli.main(["--session", "issue", "msg", TARGET, NOTICE, "--wake"]) != 0
    result = capsys.readouterr()
    stored, = board.inbox("accept")
    assert stored["id"] in result.err and "unverified" in result.err and not result.out


@pytest.mark.parametrize("harness", ["codex", "claude-code"])
def test_saving_a_brief_requires_delivery_only_for_an_authorized_assignment(seats, tmp_path, harness):
    (tmp_path / "layout.md").write_text("Review the spacing.", encoding="utf-8")
    assert stop("issue", harness, "The draft is ready for your review.").get("decision") is None
    expected = command("issue", "assignment", "expect", TARGET, NOTICE)
    assert expected.returncode == 0, expected.stderr
    assert command("accept", "inbox", "--peek").stdout == ""
    held = stop("issue", harness, "I saved the brief.")
    assert held["decision"] == "block" and TARGET in held["reason"]
    second = stop("issue", harness, "I saved the brief.", repeated=True)
    assert second.get("decision") is None and TARGET in second["systemMessage"]
    assert "receipt" in second["systemMessage"]
    assert stop("unrelated", harness, "The review is complete.").get("decision") is None


@pytest.mark.parametrize("harness", ["codex", "claude-code"])
def test_saved_for_project_without_registering_or_sending(seats, tmp_path, harness):
    project = tmp_path / "knowledge" / "projects" / "layout"
    project.mkdir(parents=True)
    (tmp_path / "AGENTS.md").write_text("Report spacing defects to the Layout project.")
    (tmp_path / "brief.md").write_text("The four spacing examples are ready.")
    first = stop("issue", harness, "I saved the four examples for the Layout project.", cwd=tmp_path)
    assert first["decision"] == "block" and TARGET in first["reason"]
    second = stop("issue", harness, "I saved the examples.", repeated=True, cwd=tmp_path)
    assert second.get("decision") is None and TARGET in second["systemMessage"]
    assert "receipt" in second["systemMessage"]
    assert not board.inbox("accept", "layout")
    assert not assignments._file("issue").exists()
    assert stop("issue", harness, "I saved the draft for the Layout project for your review.", cwd=tmp_path) == {}


@pytest.mark.parametrize("harness", ["codex", "claude-code"])
def test_real_readback_after_unsent_warning_clears_it(seats, tmp_path, harness):
    (tmp_path / "knowledge" / "projects" / "layout").mkdir(parents=True)
    assert stop("issue", harness, "I prepared the brief for project:layout.")["decision"] == "block"
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    assert command("issue", "msg", "--durable", TARGET, NOTICE).returncode == 0
    receipt = json.loads(command("issue", "assignment", "status", TARGET, NOTICE).stdout)["receipt"]
    assert stop("issue", harness, f"Delivered to {TARGET}. Its receipt is {receipt}.", repeated=True) == {}
    assert len(board.inbox("accept", "layout")) == 1


@pytest.mark.parametrize("harness", ["codex", "claude-code"])
@pytest.mark.parametrize("reply", [
    "I saved a brief for project:layout. I prepared a brief for project:indexing.",
    "I prepared briefs for project:layout and project:indexing.",
    "I saved the briefs for the Layout project and the Indexing project.",
])
def test_one_inbox_cannot_clear_another_projects_missing_handoff(seats, tmp_path, harness, reply):
    for project in ("layout", "indexing"):
        (tmp_path / "knowledge" / "projects" / project).mkdir(parents=True)
    (tmp_path / "brief.md").write_text("Check spacing and indexing.", encoding="utf-8")
    first = stop("issue", harness, reply, cwd=tmp_path)
    assert first["decision"] == "block" and TARGET in first["reason"]
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    assert command("issue", "msg", "--durable", TARGET, NOTICE).returncode == 0
    receipt = json.loads(command("issue", "assignment", "status", TARGET, NOTICE).stdout)["receipt"]
    second = stop("issue", harness, f"Delivered the first. Receipt {receipt}.", repeated=True, cwd=tmp_path)
    assert "project:indexing" in second.get("systemMessage", "")
    assert TARGET not in second["systemMessage"] and "decision" not in second
    assert "project:indexing" in first["reason"]
    assert len(board.inbox("accept", "layout")) == 1 and not board.inbox("unrelated", "indexing")


@pytest.mark.parametrize("harness", ["codex", "claude-code"])
def test_registered_and_unregistered_handoffs_survive_the_same_stop(seats, tmp_path, harness):
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    held = stop("issue", harness, "I also prepared a brief for project:indexing.", cwd=tmp_path)
    assert TARGET in held["reason"]
    assert command("issue", "msg", "--durable", TARGET, NOTICE).returncode == 0
    repeated = stop("issue", harness, "The first project has its copy.", repeated=True, cwd=tmp_path)
    assert "project:indexing" in repeated.get("systemMessage", "")
    assert TARGET not in repeated["systemMessage"] and "decision" not in repeated


@pytest.mark.parametrize("harness", ["codex", "claude-code"])
def test_independent_receipts_can_clear_both_handoffs_in_either_order(seats, tmp_path, harness):
    initial = ("I prepared a brief for `project:layout`, project:indexing, and project:layout. "
               "I also saved a draft for project:review for your review. I saved a note for project:editing.")
    first = stop("issue", harness, initial, cwd=tmp_path)
    assert first["decision"] == "block"
    assert first["reason"].count(TARGET) == first["reason"].count("project:indexing") == 1
    assert "project:review" not in first["reason"] and "project:editing" not in first["reason"]
    receipts = []
    for target in ("project:indexing", TARGET):
        notice = f"Check the example for {target}."
        assert command("issue", "assignment", "expect", target, notice).returncode == 0
        assert command("issue", "msg", "--durable", target, notice).returncode == 0
        status = json.loads(command("issue", "assignment", "status", target, notice).stdout)
        assert status["stage"] == "delivered" and status["acknowledgment"] is None
        receipts.append(status["receipt"])
    assert len(set(receipts)) == 2
    assert stop("issue", harness, "Both receipts " + ", ".join(receipts), repeated=True, cwd=tmp_path) == {}


def test_a_stale_second_receipt_cannot_share_the_first_projects_new_delivery(seats, tmp_path):
    other = "project:indexing"
    old = "Review the original index."
    assert command("issue", "assignment", "expect", other, old).returncode == 0
    assert command("issue", "msg", "--durable", other, old).returncode == 0
    before = json.loads(command("issue", "assignment", "status", other, old).stdout)["receipt"]
    held = stop("issue", "codex", "I saved new briefs for project:layout and project:indexing.", cwd=tmp_path)
    assert held["decision"] == "block"
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    assert command("issue", "msg", "--durable", TARGET, NOTICE).returncode == 0
    fresh = json.loads(command("issue", "assignment", "status", TARGET, NOTICE).stdout)["receipt"]
    second = stop("issue", "codex", f"Receipts {fresh}, {before}.", repeated=True, cwd=tmp_path)
    assert other in second["systemMessage"] and TARGET not in second["systemMessage"]
    assert "decision" not in second


def test_old_receipt_for_the_same_project_cannot_clear_a_new_unsent_brief(seats, tmp_path):
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    assert command("issue", "msg", "--durable", TARGET, NOTICE).returncode == 0
    old = json.loads(command("issue", "assignment", "status", TARGET, NOTICE).stdout)["receipt"]
    assert stop("issue", "codex", "I saved a new brief for project:layout.")["decision"] == "block"
    second = stop("issue", "codex", f"The receipt is {old}.", repeated=True)
    assert TARGET in second["systemMessage"] and len(board.inbox("accept", "layout")) == 1


@pytest.mark.parametrize("harness", ["codex", "claude-code"])
def test_wrong_destination_and_refused_delivery_remain_open(seats, harness):
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    refused = command("issue", "msg", "--durable", "project:indexing", NOTICE)
    assert refused.returncode != 0 and command("unrelated", "inbox", "--peek").stdout == ""
    assert command("issue", "msg", TARGET, NOTICE).returncode != 0
    assert TARGET in stop("issue", harness, "The handoff is ready.")["reason"]
    assert command("issue", "assignment", "status", TARGET, NOTICE).returncode == 1
    missing = "project:absent"
    assert command("issue", "assignment", "expect", missing, "Separate task 18.").returncode == 0
    assert command("issue", "msg", "--durable", missing, "Separate task 18.").returncode != 0
    hold = command("issue", "assignment", "hold", missing, "Separate task 18.", "--reason", "Recipient project is unavailable.")
    assert hold.returncode == 0 and "Recipient project is unavailable." in hold.stdout
    status = command("issue", "assignment", "status", missing, "Separate task 18.")
    assert status.returncode == 1 and json.loads(status.stdout)["stage"] == "blocked"
    assert missing not in stop("issue", harness, "Recipient project is unavailable.")["reason"]


@pytest.mark.parametrize("harness", ["codex", "claude-code"])
def test_held_assignment_reports_the_refusal_before_going_quiet(seats, harness):
    reason = "The receiving project refused the message."
    assignments.expect("issue", TARGET, NOTICE)
    assignments.hold("issue", TARGET, NOTICE, reason)
    assert assignments.status("issue", TARGET, NOTICE)["stage"] == "blocked"
    first = stop("issue", harness, "I saved the brief.")
    assert first["decision"] == "block" and TARGET in first["reason"] and reason in first["reason"]
    second = stop("issue", harness, "I saved the brief.", repeated=True)
    assert second.get("decision") is None and TARGET in second["systemMessage"] and reason in second["systemMessage"]
    assert stop("issue", harness, "The print order is ready.") == {}
    status = assignments.status("issue", TARGET, NOTICE)
    assert status["stage"] == "blocked" and status["reason"] == reason and not status["receipt"]
    assert not board.inbox("accept", "layout")
    changed = "The destination inbox is unavailable."
    assignments.hold("issue", TARGET, NOTICE, changed)
    assert changed in stop("issue", harness, reason)["reason"]
    assert stop("issue", harness, "Unsent to project:layout. " + changed, repeated=True) == {}
    assert stop("issue", harness, "The print order is ready.") == {}
    assert changed in stop("issue", harness, "I saved the brief for project:layout.")["reason"]
    assert command("issue", "msg", "--durable", TARGET, NOTICE).returncode == 0
    assert stop("issue", harness, "The handoff is complete.", repeated=True) == {}
    assert len(board.inbox("accept", "layout")) == 1


@pytest.mark.parametrize("harness", ["codex", "claude-code"])
def test_receipt_and_later_owner_acknowledgment_are_distinct(seats, harness):
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    sent = command("issue", "msg", "--durable", TARGET, NOTICE)
    assert sent.returncode == 0, sent.stderr
    status = json.loads(command("issue", "assignment", "status", TARGET, NOTICE).stdout)
    receipt = status["receipt"]
    assert status["stage"] == "delivered" and receipt in sent.stdout and status["acknowledgment"] is None
    assert stop("issue", harness, "The project has the assignment.").get("decision") is None
    assert receipt in command("accept", "inbox").stdout
    assert json.loads(command("issue", "assignment", "status", TARGET, NOTICE).stdout)["acknowledgment"] is None
    response = "Acknowledged assignment " + receipt + "\nI will check the spacing."
    assert command("unrelated", "msg", "issue", response).returncode != 0
    assert command("accept", "msg", "issue", response).returncode == 0
    status = json.loads(command("issue", "assignment", "status", TARGET, NOTICE).stdout)
    assert status["stage"] == "acknowledged" and status["acknowledgment"]["from"] == "accept"
    assert status["acknowledgment"]["project"] == "layout" and "verified" not in status


def test_simultaneous_retries_create_one_receipt_and_one_exact_message(seats):
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        sends = list(pool.map(lambda _: command("issue", "msg", "--durable", TARGET, NOTICE), range(2)))
    assert all(item.returncode == 0 for item in sends), [item.stderr for item in sends]
    inbox = board.inbox("accept", "layout")
    assert len(inbox) == 1 and inbox[0]["text"] == NOTICE
    assert all(inbox[0]["id"] in item.stdout for item in sends)
    assert command("issue", "assignment", "status", TARGET, NOTICE + " Changed.").returncode != 0
    assert command("unrelated", "assignment", "status", TARGET, NOTICE).returncode != 0


def test_retry_recovers_a_delivery_interrupted_before_the_sender_saved_its_receipt(seats, monkeypatch):
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    publish = assignments._post_once

    def interrupted(file, message):
        publish(file, message)
        raise OSError("interrupted after the destination write")

    with monkeypatch.context() as patch:
        patch.setattr(assignments, "_post_once", interrupted)
        with pytest.raises(OSError, match="interrupted"):
            board.message(TARGET, "issue", NOTICE, durable=True)
    receipt = json.loads(command("issue", "assignment", "status", TARGET, NOTICE).stdout)["receipt"]
    assert receipt in command("issue", "msg", "--durable", TARGET, NOTICE).stdout
    assert [message["id"] for message in board.inbox("accept", "layout")] == [receipt]


def test_reporting_a_hold_cannot_silence_a_changed_reason_or_other_assignment(seats):
    assignments.expect("issue", TARGET, NOTICE)
    assignments.hold("issue", TARGET, NOTICE, "No address.")
    reports = []
    assert assignments.turn_notice("issue", "No address.", {}, reports)[0] == ""
    assert len(reports) == 1
    assignments.hold("issue", TARGET, NOTICE, "Sender is offline.")
    assignments.expect("issue", TARGET, "Different notice.")
    assignments.hold("issue", TARGET, "Different notice.", "No address.")
    assignments.reported("issue", reports)
    warning, _ = assignments.turn_notice("issue", "I saved the brief.", {}, [])
    assert "Sender is offline." in warning and "No address." in warning
    assert not board.inbox("accept", "layout")


def test_missing_or_changed_delivered_evidence_holds_a_retry(seats, tmp_path):
    assert command("issue", "assignment", "expect", TARGET, NOTICE).returncode == 0
    assert command("issue", "msg", "--durable", TARGET, NOTICE).returncode == 0
    record, = (paths.board() / "messages" / "project__layout").glob("*.json")
    saved = tmp_path / "retained-message.json"
    record.rename(saved)
    for replacement in (None, {"from": "issue", "to": TARGET, "text": "another notice", "durable": True}):
        if replacement:
            paths.write_json(record, replacement)
        assert command("issue", "assignment", "status", TARGET, NOTICE).returncode != 0
        assert command("issue", "msg", "--durable", TARGET, NOTICE).returncode != 0
        if replacement is None:
            assert not record.exists()
        else:
            assert paths.read_json(record) == replacement
