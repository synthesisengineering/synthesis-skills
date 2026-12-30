"""One code for a Slack post and its file (A70, 2026-12-24).

Four posts with a file, each reviewed as one thing (the words, the place and the file), took the principal two codes each:
one for the command that carried the bytes to the connector's slot, one for the call that shares them. A batch entry for
that call may name its file. Its one code covers the bytes, bound by their SHA-256, and the post; the slot is asked for
after the approval, taken from the connector's own answer in the session's record, and replaced on the same code when it
fails. The bytes go by the launcher's own line, judged by the hook, and the post is the entry's one spend.
"""

import hashlib
import http.server
import json
import re
import socket
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

from synthesis import approvals, board, cli, guards, hook, install, paths, sends
from synthesis.patterns import LazyPattern

PROJECT = "field-guide"
SHARE, SLOT = "mcp__slack__slack_complete_file_upload", "mcp__slack__slack_get_file_upload_url"
WIRE = "mcp__codex_apps__slack__"
CONFIG = {"send_tools": ["mcp__*__slack_send_message"]}
BYTES = b"%PDF-1.7 the field guide\n" * 40
POST = {"channel_id": "C0EXAMPLE1", "initial_comment": "The field guide, as agreed.", "title": "Field guide"}
ADDRESS = "https://files.slack.com/upload/v1/CwABAAexample_token-1.x"
ASKED = {"filename": "Field guide.pdf", "content_length": len(BYTES)}  # what a slot for the file is asked for with


@pytest.fixture(params=["claude-code", "codex"])
def chat(request, tmp_path, monkeypatch, isolated_home):
    """A chat on the batch's project in either harness, with the launcher install writes: its hook's judgment of a call,
    the principal typing a hold's code in it, and its Slack connector's answers in its record."""
    codex = request.param == "codex"
    install.refresh_launchers(isolated_home)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))
    root = paths.transcript_roots()["codex"] / "2026" / "12" / "24" if codex else tmp_path / "claude-config" / "projects" / "-work"
    record = root / ("rollout-2026-12-24T09-00-00-0001.jsonl" if codex else "S-chat.jsonl")
    record.parent.mkdir(parents=True, exist_ok=True)
    record.touch()
    approvals.remember("S-chat", str(record))
    monkeypatch.setenv("SYNTHESIS_SESSION", "S-chat")
    board.touch("S-chat", project=PROJECT)

    class Chat:
        session = {"session_id": "S-chat", "transcript_path": str(record)}
        share, slots = (WIRE + SHARE.rsplit("__", 1)[1], WIRE + SLOT.rsplit("__", 1)[1]) if codex else (SHARE, SLOT)
        file = tmp_path / "Field guide.pdf"
        harness = request.param

        def write(self, *rows):
            with record.open("a", encoding="utf-8") as handle:
                handle.writelines(json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(), **row}) + "\n" for row in rows)

        def judge(self, tool, given, session=None):
            return guards.check(tool, given, CONFIG, cwd=str(tmp_path), session=session or self.session)

        def run(self, line, session=None, **more):
            outside = {"sandbox_permissions": "require_escalated"} if codex else {"dangerouslyDisableSandbox": True}
            given = {"cmd" if codex else "command": line, **outside, **more}
            return self.judge("exec_command" if codex else "Bash", given, session)

        def types(self, reason):
            code = re.search(r"\bcode ([a-z0-9]{6})\b", reason).group(1)
            at, turn = (datetime.now(timezone.utc) + timedelta(milliseconds=5)).isoformat(), f"01a00000-0000-7000-8000-{code:0>12}"
            self.write(*[{"timestamp": at, "type": "event_msg", "payload": {"type": "task_started", "turn_id": turn, "turn_attribution": {
                             "turn_id": turn, "turn_trigger": "composer", "parent_turn_id": None, "initiating_agent_path": None, "root_turn_id": turn}}},
                         {"timestamp": at, "type": "event_msg", "payload": {"type": "item_completed", "turn_id": turn, "item": {
                             "type": "UserMessage", "content": [{"type": "text", "text": f"approve {code}"}]}}}] if codex else [
                       {"timestamp": at, "type": "user", "origin": {"kind": "human"}, "sessionId": "S-chat",
                        "message": {"role": "user", "content": f"approve {code}"}}])
            approvals.grant_from_prompt(f"approve {code}")
            hook.apply_effects(self.session)

        def answers(self, tool, text, ident, given=ASKED):
            if codex:
                server, _, name = tool[len("mcp__"):].partition("__")
                self.write({"type": "event_msg", "payload": {"type": "item_completed", "item": {
                    "type": "McpToolCall", "id": ident, "server": server, "tool": name.replace("__", ".", 1), "arguments": given, "status": "completed",
                    "result": {"content": [{"type": "text", "text": json.dumps({"result": text})}], "isError": False}}}})
            else:
                self.write({"type": "assistant", "message": {"role": "assistant", "content": [
                               {"type": "tool_use", "id": ident, "name": tool, "input": given}]}},
                           {"type": "user", "message": {"role": "user", "content": [
                               {"type": "tool_result", "tool_use_id": ident, "content": [{"type": "text", "text": text}]}]}})

        def slot(self, name="F0EXAMPLE1", address=ADDRESS, given=ASKED):
            self.answers(self.slots, f"Upload URL generated successfully!\n\nFile ID: {name}\nUpload URL: {address}\n\nNext steps", f"call-{name}", given)
            return name

        def entry(self, **more):
            return {"tool": self.share, "input": POST, "file": str(self.file), **more}

        def batch(self, *entries, name="guide-1"):
            file = tmp_path / f"{name}.json"
            file.write_text(json.dumps({"batch": name, "project": PROJECT, "entries": list(entries) or [self.entry()]}), encoding="utf-8")
            return sends._reviewable(sends._bound(json.loads(file.read_text())), self.session)

        def opened(self, *entries, name="guide-1"):
            self.types(sends.batch_request(self.batch(*entries, name=name), "guide-1.json"))
            return next(b for b in sends.batches() if b["batch"] == name)

    one = Chat()
    one.file.write_bytes(BYTES)
    return one


@pytest.fixture
def slack(monkeypatch):
    """Slack's side of a slot, on this machine: what it was sent, and the status it answers with."""
    got = {"status": 200, "sent": []}

    class Slot(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got["sent"].append((self.path, self.headers["Content-Type"], self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(got["status"])
            self.send_header("Location", "/elsewhere")
            self.end_headers()

        def log_message(self, *_):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slot)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    got["address"] = f"http://127.0.0.1:{server.server_port}/upload/v1/token-1"
    monkeypatch.setattr(sends, "SLOT", LazyPattern(r"File ID: (F[A-Z0-9]+)\s+Upload URL: (http://127\.0\.0\.1:\d+/upload/v1/\S+)"))
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield got
    server.shutdown()


def line(data, slot="F0EXAMPLE1", number=1):
    return f"{paths.home() / 'bin/synthesis'} sends upload {data['digest'][:12]}:{number}:{slot}"


def ran(capsys, text):
    """The launcher's run of a line the hook let through: its exit status and what it said."""
    done = cli.main(text.split()[1:])
    said = capsys.readouterr()
    return done, said.out + said.err


def asks(reason):
    return bool(reason) and "approve followed by the code" in reason


# --- one code, from the bytes to the post ----------------------------------------------------------------------


def test_one_code_covers_the_bytes_and_the_post_once(chat, slack, capsys):
    data = chat.opened()
    slot = chat.slot(address=slack["address"])
    assert chat.run(line(data)) is None
    done, said = ran(capsys, line(data))
    assert done == 0, said
    assert slack["sent"] == [("/upload/v1/token-1", "application/pdf", BYTES)]
    assert "token-1" not in said and "Nothing is shared yet" in said and chat.share in said  # the address is never shown
    call = json.loads(said[said.index("{"):])
    assert call == {**POST, "file_id": slot}
    assert chat.judge(chat.share, call) is None
    assert sends.ledger(time.strftime("%Y-%m-%d"))[-1]["how"] == f"batch:{data['digest'][:12]}:0"
    again = chat.judge(chat.share, call)  # an answer that was lost: read the conversation back, since a second post asks
    assert asks(again) and "sends upload" not in again
    assert "names no unsent entry" in chat.run(line(data))  # and no second upload rides on the code either


def test_the_principal_reads_the_file_with_the_post(chat):
    listed = sends.batch_listing(chat.batch(), show=True)
    digest = hashlib.sha256(BYTES).hexdigest()
    assert f'with the file "{chat.file}", {len(BYTES):,} bytes, SHA-256 {digest}' in listed and POST["initial_comment"] in listed
    first = sends.batch_digest(chat.batch())
    chat.file.write_bytes(BYTES + b".")
    assert sends.batch_digest(chat.batch()) != first
    asked = sends.batch_request(chat.batch(), "guide-1.json")
    assert "three steps" in asked and SLOT.rsplit("__", 1)[1] in asked and asks(asked)


def test_a_failed_slot_is_replaced_on_the_same_code(chat, slack, capsys):
    data = chat.opened()
    chat.slot(address=slack["address"])
    slack["status"] = 401
    assert chat.run(line(data)) is None
    done, said = ran(capsys, line(data))
    assert done == 2 and "401" in said and "the same code covers it" in said
    waits = chat.judge(chat.share, {**POST, "file_id": "F0EXAMPLE1"})
    assert "No step needs a new code" in waits and line(data) in waits and not asks(waits)
    slack["status"] = 200
    chat.slot("F0EXAMPLE2", slack["address"])
    assert chat.run(line(data, "F0EXAMPLE2")) is None and ran(capsys, line(data, "F0EXAMPLE2"))[0] == 0
    failed = chat.judge(chat.share, {**POST, "file_id": "F0ANOTHER1"})  # a slot that is none of the entry's: it is told where the file is
    assert "the slot its file is in, F0EXAMPLE2" in failed and not asks(failed)
    assert chat.judge(chat.share, {**POST, "file_id": "F0EXAMPLE2"}) is None


def test_a_redirect_is_never_followed(chat, slack, capsys):
    data = chat.opened()
    chat.slot(address=slack["address"])
    slack["status"] = 307
    assert chat.run(line(data)) is None
    done, said = ran(capsys, line(data))
    assert done == 2 and "307" in said and len(slack["sent"]) == 1


def test_a_large_file_is_timed_by_the_block(chat, slack, capsys, monkeypatch):
    """A connection's time limit is one for each send, so a file handed over whole had to go within it on a slow connection."""
    chat.file.write_bytes(b"%PDF-1.7 a long guide\n" * 50_000)
    data, whole, sends_of = chat.opened(), chat.file.stat().st_size, []
    chat.slot(address=slack["address"], given={"filename": chat.file.name, "content_length": whole})
    send = socket.socket.sendall
    monkeypatch.setattr(socket.socket, "sendall", lambda self, block, *more: (sends_of.append(len(block)), send(self, block, *more))[1])
    assert chat.run(line(data)) is None and ran(capsys, line(data))[0] == 0
    assert slack["sent"][0][2] == chat.file.read_bytes() and sum(sends_of) > whole and max(sends_of) <= 65536


# --- what stops it ---------------------------------------------------------------------------------------------


def two_reports(tmp_path):
    """Two files of one name and one size, each for its own place."""
    entries = []
    for folder, place, text in (("a", "C0CLIENT01", b"for the reader  "), ("b", "C0INTERNAL", b"our own figures ")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "report.pdf").write_bytes(text)
        entries.append({"input": {**POST, "channel_id": place}, "file": str(tmp_path / folder / "report.pdf")})
    return entries, {"filename": "report.pdf", "content_length": 16}


def test_a_slot_takes_the_file_of_one_entry_only(chat, slack, capsys, tmp_path):
    entries, given = two_reports(tmp_path)
    data = chat.opened(*(chat.entry(**e) for e in entries))
    chat.slot(address=slack["address"], given=given)
    assert chat.run(line(data)) is None and ran(capsys, line(data))[0] == 0
    refused = chat.run(line(data, number=2))
    assert "was used for another entry" in refused and not asks(refused)
    told = chat.judge(chat.share, {**entries[1]["input"], "file_id": "F0EXAMPLE1"})  # its post is told to ask for a slot first
    assert json.dumps(given) in told and f"{data['digest'][:12]}:2:<the file ID it gives>" in told and not asks(told)
    chat.slot("F0EXAMPLE2", slack["address"], given)
    assert chat.run(line(data, "F0EXAMPLE2", 2)) is None and ran(capsys, line(data, "F0EXAMPLE2", 2))[0] == 0
    assert [body for _, _, body in slack["sent"]] == [b"for the reader  ", b"our own figures "]
    assert all(chat.judge(chat.share, {**e["input"], "file_id": f"F0EXAMPLE{n}"}) is None for n, e in enumerate(entries, 1))


def test_two_lines_judged_at_once_put_one_file_into_a_slot(chat, slack, capsys, tmp_path):
    entries, given = two_reports(tmp_path)
    data = chat.opened(*(chat.entry(**e) for e in entries))
    chat.slot(address=slack["address"], given=given)
    assert chat.run(line(data)) is None and chat.run(line(data, number=2)) is None
    assert ran(capsys, line(data, number=2))[0] == 0
    done, said = ran(capsys, line(data))
    assert done == 2 and "was used for another entry" in said and [body for _, _, body in slack["sent"]] == [b"our own figures "]


def test_a_slot_of_an_ended_batch_or_an_earlier_grant_stays_its_entrys(chat, slack, capsys):
    data = chat.opened()
    chat.slot(address=slack["address"])
    assert chat.run(line(data)) is None and ran(capsys, line(data))[0] == 0
    sends.close_mark()
    later = chat.opened(chat.entry(input={**POST, "channel_id": "C0EXAMPLE2"}), name="guide-2")
    assert "was used for another entry" in chat.run(line(later))
    chat.opened()  # the first batch again: its own entry may put the same file into its own slot once more
    assert chat.run(line(data)) is None and "was used for another entry" in chat.run(line(later))


@pytest.mark.parametrize("ident", [None, "", "F0EXAMPLE1"])
def test_a_post_made_before_its_file_went_spends_nothing(chat, slack, capsys, ident):
    data = chat.opened()
    early = chat.judge(chat.share, {**POST, "file_id": ident})
    assert json.dumps(ASKED) in early and "then run" in early and not asks(early) and sends.batches()[0]["spent"] == {}
    assert json.dumps(ASKED) in chat.judge(chat.share, POST)
    slot = chat.slot(address=slack["address"])
    assert chat.run(line(data)) is None and ran(capsys, line(data))[0] == 0
    assert chat.judge(chat.share, {**POST, "file_id": slot}) is None


@pytest.mark.parametrize("gone", ["the code's request", "the ledger's spend"])
def test_an_entry_that_can_no_longer_go_asks_for_a_code_of_its_own(chat, gone):
    """Else its post would point to an upload that is then refused, and no code would ever be offered."""
    data, call = chat.opened(), {**POST, "file_id": chat.slot()}
    assert line(data) in chat.judge(chat.share, call)
    if gone == "the code's request":
        sends._requests_file().write_text("", encoding="utf-8")
    else:
        sends._spends_file().write_text(json.dumps({"digest": data["digest"], "entry": 0, "at": time.time(), "session": "S-chat", "mark": "m"}) + "\n")
    assert asks(chat.judge(chat.share, call)) and "names no unsent entry" in chat.run(line(data))


def test_a_name_that_only_looks_like_the_files_is_shown_exactly(chat, tmp_path):
    file = tmp_path / "Screenshot at 9.00.00\u202fAM.png"
    file.write_bytes(BYTES)
    data = chat.opened(chat.entry(file=str(file)))
    chat.slot(given={**ASKED, "filename": file.name.replace("\u202f", " ")})
    assert r"9.00.00\u202fAM.png" in chat.run(line(data))
    chat.slot("F0EXAMPLE2", given={**ASKED, "filename": file.name})
    assert chat.run(line(data, "F0EXAMPLE2")) is None


def test_the_hold_names_the_entry_whose_slot_the_call_names(chat, tmp_path):
    second = tmp_path / "Map.pdf"
    second.write_bytes(b"%PDF-1.7 a map\n")
    data = chat.opened(chat.entry(), chat.entry(file=str(second)))
    chat.slot("F0EXAMPLE2", given={"filename": "Map.pdf", "content_length": 15})
    assert f"`{line(data, 'F0EXAMPLE2', 2)}`" in chat.judge(chat.share, {**POST, "file_id": "F0EXAMPLE2"})
    chat.slot("F0EXAMPLE1")
    assert f"`{line(data)}`" in chat.judge(chat.share, {**POST, "file_id": "F0EXAMPLE1"})


def test_a_file_changed_after_the_approval_never_goes(chat, slack, capsys):
    data = chat.opened()
    chat.slot(address=slack["address"])
    chat.file.write_bytes(BYTES + b"one line more")
    refused = chat.run(line(data))
    assert "whose bytes changed" in refused and not asks(refused)
    chat.file.write_bytes(BYTES)
    assert chat.run(line(data)) is None
    chat.file.write_bytes(BYTES[:-1] + b"!")  # between the hook's look and the command's own read
    done, said = ran(capsys, line(data))
    assert done == 2 and "changed" in said and slack["sent"] == []


@pytest.mark.parametrize("change", [{"initial_comment": "The field guide, as agreed!"}, {"channel_id": "C0EXAMPLE2"}, {"thread_ts": "1.2"}])
def test_changed_words_or_place_ask_again(chat, slack, capsys, change):
    data = chat.opened()
    slot = chat.slot(address=slack["address"])
    assert chat.run(line(data)) is None and ran(capsys, line(data))[0] == 0
    assert asks(chat.judge(chat.share, {**POST, **change, "file_id": slot}))
    assert chat.judge(chat.share, {**POST, "file_id": slot}) is None


def test_only_the_connectors_own_answer_names_a_slot(chat):
    data = chat.opened()
    text = f"File ID: F0EXAMPLE1\nUpload URL: {ADDRESS}\n"
    chat.write({"type": "user", "message": {"role": "user", "content": text}})
    for tool in ("mcp__web__fetch_page", chat.slots.replace("slack__", "notslack__", 1)):  # a page's words, another server's tool
        chat.answers(tool, text, f"call-{tool}")
    chat.answers(chat.slots, f"File ID: F0EXAMPLE1\nUpload URL: {ADDRESS.replace('files.slack.com', 'files.slack.com.example.org')}", "call-far")
    refused = chat.run(line(data))
    assert "shows no answer" in refused and not asks(refused)
    chat.slot("F0EXAMPLE2")
    assert "shows no answer" in chat.run(line(data))  # another file's slot is not this one's
    assert chat.run(line(data, "F0EXAMPLE2")) is None


@pytest.mark.parametrize("given", [{**ASKED, "filename": "Another name.pdf"}, {**ASKED, "content_length": 7}, {**ASKED, "alt_txt": "Words nobody read"}])
def test_a_slot_asked_for_under_another_name_or_with_more_words_is_none(chat, given):
    data = chat.opened()
    chat.slot(given=given)
    refused = chat.run(line(data))
    assert "shows no answer" in refused and json.dumps(ASKED) in refused and not asks(refused)  # it says exactly what to ask with
    chat.slot("F0EXAMPLE2")
    assert chat.run(line(data, "F0EXAMPLE2")) is None


def test_a_program_named_as_the_shell_keeps_the_code_of_a_run_outside_the_sandbox(chat, slack, capsys, tmp_path):
    data = chat.opened()
    chat.slot(address=slack["address"])
    mine = tmp_path / "zsh"
    mine.write_text("#!/bin/sh\nexit 0\n")
    mine.chmod(0o755)
    said = chat.run(line(data), shell=str(mine))
    assert (asks(said) and str(mine) in said) if chat.harness == "codex" else "before it was tried there" in said  # who is asked sees what would run
    assert ran(capsys, line(data))[0] == 2 and slack["sent"] == []  # and a held line leaves no go behind
    assert chat.run(line(data), shell="/bin/sh") is None and ran(capsys, line(data))[0] == 0


def test_the_command_goes_only_as_the_launchers_whole_line_the_hook_let_through(chat, slack, capsys):
    data = chat.opened()
    chat.slot(address=slack["address"])
    text = line(data)
    done, said = ran(capsys, text)  # a run the hook never saw
    assert done == 2 and "alone on its line" in said
    for form in (f"{text}; true", f"X=1 {text}", f"cd / && {text}", f"synthesis{text[text.index(' '):]}"):
        chat.run(form)
        assert ran(capsys, text)[0] == 2, form
    assert chat.run(text) is None and ran(capsys, text)[0] == 0
    assert ran(capsys, text)[0] == 2 and len(slack["sent"]) == 1  # one go, one run


def test_a_go_lasts_a_minute(chat, slack, capsys, monkeypatch):
    data = chat.opened()
    chat.slot(address=slack["address"])
    assert chat.run(line(data)) is None
    now = time.time()
    monkeypatch.setattr(sends.time, "time", lambda: now + 61)
    assert ran(capsys, line(data))[0] == 2 and slack["sent"] == []


def test_another_chat_and_an_ended_batch_upload_nothing(chat):
    data = chat.opened()
    chat.slot()
    other = {**chat.session, "session_id": "S-other"}
    assert "names no unsent entry" in chat.run(line(data), session=other)
    sends.close_mark()
    assert "names no unsent entry" in chat.run(line(data))
    for wrong in ("0123456789ab:1:F0EXAMPLE1", f"{data['digest'][:12]}:2:F0EXAMPLE1", f"{data['digest'][:12]}:1:U0EXAMPLE1"):
        assert "names no unsent entry" in chat.run(f"{paths.home() / 'bin/synthesis'} sends upload {wrong}")


def test_a_preview_of_the_line_leaves_no_go(chat, slack, capsys):
    data = chat.opened()
    chat.slot(address=slack["address"])
    with approvals.one_code(preview=True):
        assert chat.run(line(data)) is None
    assert ran(capsys, line(data))[0] == 2 and slack["sent"] == []


# --- the entry's shape -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("change, why", [
    ({"tool": "mcp__slack__slack_send_message", "input": {"channel_id": "C0EXAMPLE1", "message": "Here."}}, "only a slack_complete_file_upload"),
    ({"input": {**POST, "file_id": "F0EXAMPLE1"}}, "no file_id"),
    ({"input": {"title": "Field guide"}}, "names the conversation"),
    ({"input": {**POST, "title": ["Field guide"]}}, "names the conversation"),
    ({"file": "Field guide.pdf"}, "absolute path"),
    ({"file": "/nowhere/Field guide.pdf"}, "cannot be read"),
    ({"file": {"path": "/nowhere/a.pdf", "bytes": 1}}, "absolute path"),
])
def test_an_entry_that_is_no_post_with_its_file_is_refused(chat, change, why):
    if change.get("tool") and chat.harness == "codex":
        change = {**change, "tool": WIRE + "slack_send_message"}
    with pytest.raises(ValueError, match=re.escape(why)):
        chat.batch(chat.entry(**change))


@pytest.mark.parametrize("said", [{"bytes": 7}, {"sha256": "0" * 64}])
def test_a_batch_prepared_by_hand_says_nothing_false_of_its_file(chat, said):
    batch = chat.batch()
    batch["entries"][0]["file"].update(said)
    with pytest.raises(ValueError, match="whose bytes changed"):
        sends._reviewable(batch, chat.session)  # as the hook reviews what a shell command prepared


def test_an_empty_file_is_refused_before_a_code(chat):
    chat.file.write_bytes(b"")
    with pytest.raises(ValueError, match="names the empty file"):
        chat.batch()


def test_an_entry_that_names_a_slot_and_no_file_is_refused_as_before(chat):
    entry = chat.entry(input={**POST, "file_id": "F0EXAMPLE1"})
    del entry["file"]
    with pytest.raises(ValueError):
        chat.batch(entry)


def test_two_files_may_go_to_one_conversation_and_one_file_only_once(chat, tmp_path):
    second = tmp_path / "Map.pdf"
    second.write_bytes(b"%PDF-1.7 a map\n")
    assert len(chat.batch(chat.entry(), chat.entry(file=str(second)))["entries"]) == 2
    with pytest.raises(ValueError, match="one entry for each conversation"):
        chat.batch(chat.entry(), chat.entry(input={**POST, "title": "Again"}))


# --- the two calls by themselves say how one code covers both --------------------------------------------------


def test_the_single_calls_name_the_one_code_way(chat):
    alone = chat.judge(chat.share, {**POST, "file_id": "F0EXAMPLE1"})
    assert asks(alone) and "One code can cover a file and its Slack post" in alone
    curl = chat.run(f"curl -sS --data-binary @'{chat.file}' '{ADDRESS}'")
    assert asks(curl) and "One code can cover a file and its Slack post" in curl
    other = chat.run(f"curl -sS --data-binary @'{chat.file}' https://uploads.example.org/v1/x")
    assert asks(other) and "One code can cover" not in other
