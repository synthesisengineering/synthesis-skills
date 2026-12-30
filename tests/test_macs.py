"""Chats on two Macs see and message each other (2026-12-25: a chat's words were carried from one Mac to the other in nine
screenshots). Each Mac here is a synthesis home of its own, and a bare repository in a folder stands for the private one on
GitHub. Every session, project and text is synthetic.
"""
import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from synthesis import board, cli, codex, hook, macs, paths, sessions, wait

ROOT = Path(__file__).resolve().parents[1]
ASKER, OTHER = "11111111-aaaa-4bbb-8ccc-000000000001", "11111111-aaaa-4bbb-8ccc-000000000002"  # chats on Travel
FAR, FAR_TWO = "22222222-aaaa-4bbb-8ccc-000000000001", "22222222-aaaa-4bbb-8ccc-000000000002"  # chats on Home


@pytest.fixture
def two(tmp_path, monkeypatch, clients):
    """Travel and Home, the private repositories of two workspaces between them, and each workspace's projects. `two.on(name)`
    puts this process on one of the Macs; `two.look(name)` runs its job once and gives what it logged."""
    monkeypatch.setattr(macs, "machine", lambda: "id-of-" + Path(os.environ["SYNTHESIS_HOME"]).name)

    class Two:
        folder = tmp_path
        through = {name: str(tmp_path / f"{name}.git") for name in ("personal", "client")}

        @contextlib.contextmanager
        def on(self, name):
            before = os.environ["SYNTHESIS_HOME"]
            os.environ["SYNTHESIS_HOME"] = str(tmp_path / name)
            try:
                yield self
            finally:
                os.environ["SYNTHESIS_HOME"] = before

        def look(self, name, capsys=None):
            with self.on(name):
                assert macs.look() == 0
                return paths.read_json(macs._at("look.json"))

        def seat(self, name, session, harness, project="", workspace="personal", **more):
            with self.on(name):
                board.save(board.Session(session, harness=harness, project=project, cwd=str(tmp_path / "work" / workspace),
                                         **{"started": time.time(), "seen": time.time(), **more}))

        def refs(self, workspace="personal"):
            listed = subprocess.run(["git", "-C", self.through[workspace], "for-each-ref", "--format=%(refname)"], capture_output=True, text=True)
            return listed.stdout.split()

    made = Two()
    for name, address in made.through.items():
        subprocess.run(["git", "init", "--bare", "--quiet", address], check=True)
        (tmp_path / "work" / name / "records" / "projects" / f"{name}-work").mkdir(parents=True)
    for name in ("Travel", "Home"):
        with made.on(name):
            paths.write_json(paths.home() / "config.json", {"workspace_roots": [str(tmp_path / "work" / "*")],
                             "knowledge_roots": [str(tmp_path / "work" / w / "records") for w in made.through]})
            macs.join(name, dict(made.through), "personal")
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "Travel"))
    return made


def msg(sender, to, text, capsys, *more):
    """`synthesis msg`: (its exit code, what it printed)."""
    capsys.readouterr()
    code = cli.main(["--session", sender, "msg", to, text, *more])
    said = capsys.readouterr()
    return code, said.out + said.err


def short(session):
    return board.short_name(session)


def meet(two):
    """A Codex chat and a Claude Code chat on Home, a Claude Code chat on Travel, and each Mac has heard from the other."""
    two.seat("Travel", ASKER, "claude-code", "personal-work")
    two.seat("Home", FAR, "codex", "personal-work")
    two.seat("Home", FAR_TWO, "claude-code", "client-work", "client")
    two.look("Travel"), two.look("Home"), two.look("Travel")


def test_a_chat_sees_what_runs_on_the_other_mac(two, capsys):
    meet(two)
    capsys.readouterr()
    assert cli.main(["who"]) == 0
    said = capsys.readouterr().out
    assert "On Home, as of 0 min ago:\n" in said
    listed = said.split("On Home")[1]
    assert f"{short(FAR)}  {FAR}  codex       personal-work" in listed and f"{short(FAR_TWO)}  {FAR_TWO}  claude-code client-work" in listed
    assert ASKER not in listed and ASKER in said.split("On Home")[0]


def test_a_question_and_its_answer_go_each_way_between_the_harnesses(two, clients, capsys):
    meet(two)
    code, said = msg(ASKER, f"{short(FAR)}@home", "Which release runs there?", capsys)
    assert code == 0 and f"sent to {short(FAR)}@Home: Home was last heard from 0 min ago, and the message arrives within about two minutes" in said
    two.look("Travel")
    assert not list((paths.board() / "outgoing").glob("*")) and any(r.startswith("refs/synthesis/mail/home/") for r in two.refs())
    two.look("Home")
    assert not any("/mail/" in r for r in two.refs())
    assert f"queue --thread {FAR} --message {board.NUDGE}" in (clients / "codex.log").read_text()  # the idle Codex chat was woken
    with two.on("Home"):
        found, = board.inbox(FAR)
        assert found["text"] == "Which release runs there?" and found["from"] == f"{ASKER}@Travel"
        assert board.message_heading(found) == (
            f"from {short(ASKER)}@Travel (project personal-work, claude-code, on another Mac{time.strftime(', sent %b %d %H:%M', time.localtime(found['far']['at']))}) "
            f"to {short(FAR)}, answered with `synthesis msg {short(ASKER)}@Travel \"...\"`")
        assert msg(FAR, f"{short(ASKER)}@Travel", "5.83.0.", capsys)[0] == 0
    two.look("Travel")
    with two.on("Travel"):
        assert macs.arrived(ASKER) == [f"Your message to {short(FAR)}@Home arrived at {time.strftime('%H:%M')}: woken through its own harness."]
        assert macs.arrived(ASKER) == []  # said once
    two.look("Home"), two.look("Travel")
    answer, = board.inbox(ASKER)
    assert answer["text"] == "5.83.0." and answer["from"] == f"{FAR}@Home"


def test_an_address_may_leave_the_mac_out_where_it_names_one_chat(two, capsys):
    meet(two)
    for to in (FAR, short(FAR), f"{FAR}@Home"):
        code, said = msg(ASKER, to, f"To {to}.", capsys)
        assert code == 0 and "@Home: Home was last heard from" in said, said
    assert [m["to"] for _, m in macs._queued()] == [FAR] * 3
    two.seat("Travel", OTHER, "codex", "personal-work")  # a chat here comes before one there
    code, said = msg(ASKER, "project:personal-work", "Is anyone here?", capsys)
    assert code == 0 and len(macs._queued()) == 3 and board.inbox(OTHER)[0]["text"] == "Is anyone here?"
    code, said = msg(ASKER, "project:personal-work@Home", "And there?", capsys)
    assert code == 0 and macs._queued()[-1][1]["to"] == "project:personal-work"
    code, said = msg(ASKER, f"{short(OTHER)}@Travel", "By this Mac's own name.", capsys)
    assert code == 0 and board.inbox(OTHER)[-1]["text"] == "By this Mac's own name." and len(macs._queued()) == 4


def test_a_project_nobody_works_on_here_is_found_on_the_one_mac_where_somebody_does(two, capsys):
    meet(two)
    code, said = msg(ASKER, "project:client-work", "Who has the draft?", capsys)
    assert code == 0 and "sent to project:client-work@Home" in said
    two.look("Travel"), two.look("Home")
    with two.on("Home"):
        assert board.inbox(FAR_TWO)[0]["text"] == "Who has the draft?"
    (two.folder / "work" / "personal" / "records" / "projects" / "quiet-work").mkdir()
    code, said = msg(ASKER, "project:quiet-work", "Hello?", capsys)  # as it was: kept here for the next session on it
    assert code == 0 and "it is kept for the next one that runs" in said and "\nFor a chat on another Mac, name it: project:quiet-work@Home\n" in said
    for to in ("project:nobodys", "kbzovv"):
        code, said = msg(ASKER, to, "Hello?", capsys)
        assert code == 1 and said.endswith(f"\nFor a chat on another Mac, name it: {to}@Home\n")


@pytest.mark.parametrize("to, why", [
    ("kbzovv@Office", "no Mac named 'Office' has been heard from; nothing was sent. Heard from: Home"),
    ("someone@Home", "'someone' names no chat on Home"),
    ("@Home", "'' names no chat on Home"),
])
def test_an_address_that_names_nobody_is_refused_with_the_choices(two, capsys, to, why):
    meet(two)
    code, said = msg(ASKER, to, "Hello?", capsys)
    assert code == 1 and why in said and not macs._queued()
    assert to == "kbzovv@Office" or f"{short(FAR)}@Home (project personal-work, codex, last seen 0 min ago)" in said


def test_a_message_that_may_not_travel_is_refused_and_says_why(two, capsys):
    meet(two)
    to = f"{short(FAR)}@Home"
    secret = "ghp_" + "a1B2c3D4" * 5  # synthetic
    for text, more, why in ((f"Use {secret} there.", (), "what looks like a credential"), ("x" * 70_000, (), "at most 64 KB"), ("  ", (), "empty"),
                            ("Kept?", ("--durable",), "a durable message goes to project:<id>")):
        code, said = msg(ASKER, to, text, capsys, *more)
        assert code == 1 and why in said and secret not in said
    assert msg(ASKER, to, "The same words.", capsys)[0] == 0
    code, said = msg(ASKER, f"{short(FAR_TWO)}@Home", "The same words.", capsys)
    assert code == 1 and "too is a broadcast" in said and len(macs._queued()) == 1


def test_where_no_mac_was_set_up_nothing_changes_and_an_address_with_a_mac_says_what_is_missing(two, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "Alone"))
    board.save(board.Session(ASKER, seen=time.time()))
    board.save(board.Session(OTHER, seen=time.time()))
    assert msg(ASKER, short(OTHER), "Here.", capsys)[0] == 0
    code, said = msg(ASKER, "kbzovv@Home", "There.", capsys)
    assert code == 1 and "this Mac carries no messages to 'Home', so nothing was sent" in said
    assert cli.main(["who"]) == 0 and "Mac" not in capsys.readouterr().out
    assert cli.main(["carry"]) == 1 and "setup.py macs" in capsys.readouterr().out
    assert not (tmp_path / "Alone" / "state" / "macs").exists()


def test_a_message_waits_while_the_other_mac_sleeps_and_arrives_when_it_is_back(two, capsys, monkeypatch):
    meet(two)
    now = time.time()
    monkeypatch.setattr(macs, "time", type("Clock", (), {**{k: staticmethod(getattr(time, k)) for k in ("strftime", "localtime", "time_ns", "clock_gettime")},
                                                         "CLOCK_MONOTONIC": time.CLOCK_MONOTONIC, "time": staticmethod(lambda: now + 3 * 3600)}))
    two.look("Travel")
    assert macs.rows()[0] == "On Home, asleep or offline, last heard from 3 h ago:"
    code, said = msg(ASKER, f"{short(FAR)}@Home", "When you wake.", capsys)
    assert code == 0 and "the message waits, and arrives when Home is back" in said
    two.look("Travel"), two.look("Travel")
    assert macs.rows()[0].endswith(": 1 message(s) on the way to it.") and macs.arrived(ASKER) == []
    two.look("Home"), two.look("Travel")
    assert len(macs.arrived(ASKER)) == 1 and macs.rows()[0] == "On Home, as of 0 min ago:"
    with two.on("Home"):
        assert [m["text"] for m in board.inbox(FAR)] == ["When you wake."]


def test_a_message_waits_here_while_this_mac_is_offline_and_the_chat_is_told(two, capsys):
    meet(two)
    away = Path(two.through["personal"])
    away.rename(away.with_suffix(".away"))
    look = two.look("Travel")
    assert list(look["failed"]) == ["personal"] and "does not appear to be a git repository" in look["failed"]["personal"]
    code, said = msg(ASKER, f"{short(FAR)}@Home", "Once you can.", capsys)
    assert code == 0 and "this Mac cannot carry it now (" in said and "waits here and is tried again every minute" in said
    two.look("Travel")
    assert len(macs._queued()) == 1 and macs.on_the_way() == {"home": 1}
    away.with_suffix(".away").rename(away)
    capsys.readouterr()
    two.look("Travel")
    assert "personal: carried again" in capsys.readouterr().out and not macs._queued()
    two.look("Home"), two.look("Travel")
    assert len(macs.arrived(ASKER)) == 1


def cut(monkeypatch, name):
    """The next call of a step of the look stops the process there, as a Mac that shuts down does."""
    real = getattr(macs, name)

    def stopped(*args, **more):
        monkeypatch.setattr(macs, name, real)
        raise KeyboardInterrupt

    monkeypatch.setattr(macs, name, stopped)


@pytest.mark.parametrize("where, step", [("Travel", "_sent"), ("Travel", "_publish"), ("Home", "_publish"), ("Home", "_hand_on"), ("Home", "_sent")])
def test_a_look_that_stops_halfway_loses_nothing_and_delivers_nothing_twice(two, capsys, monkeypatch, where, step):
    meet(two)
    assert msg(ASKER, f"{short(FAR)}@Home", "Exactly once.", capsys)[0] == 0
    if where == "Home":
        two.look("Travel")
    cut(monkeypatch, step)
    with pytest.raises(KeyboardInterrupt):
        two.look(where)
    for name in ("Home", "Travel", "Home", "Travel"):
        two.look(name)
    with two.on("Home"):
        assert [m["text"] for m in board.inbox(FAR)] == ["Exactly once."]
    assert len(macs.arrived(ASKER)) == 1 and macs.on_the_way() == {} and not any("/mail/" in r for r in two.refs())
    assert not (paths.state() / "macs" / "git").exists()


def test_a_message_that_cannot_be_delivered_comes_back_with_the_reason_and_wakes_its_sender(two, clients, capsys):
    meet(two)
    two.seat("Travel", OTHER, "codex", "personal-work")
    (clients / "codex.log").unlink(missing_ok=True)
    gone = "abcdef"  # well formed, and on no board: its Mac says so
    for to, why in ((f"{gone}@Home", f"no chat {gone} is on Home's board"), ("project:nobodys@Home", "no project named nobodys is on Home")):
        assert msg(OTHER, to, f"Is {to} there?", capsys)[0] == 0
        two.look("Travel"), two.look("Home"), two.look("Travel")
        back = board.inbox(OTHER)[-1]
        assert back["from"] == to and why in back["text"] and f"It began: Is {to} there?" in back["text"]
    assert (clients / "codex.log").read_text().count(f"--thread {OTHER}") == 1  # the second failure rides on the wake that waits
    assert macs.arrived(OTHER) == [] and macs.on_the_way() == {}


def test_a_message_to_a_project_reaches_every_chat_on_it_or_waits_there_for_the_next(two, capsys):
    meet(two)
    two.seat("Home", FAR_TWO, "claude-code", "personal-work")
    code, said = msg(ASKER, "project:personal-work@Home", "One of you?", capsys)
    assert code == 0
    two.look("Travel"), two.look("Home"), two.look("Travel")
    back = board.inbox(ASKER)[-1]["text"]
    assert "2 chats there work on personal-work. Address one: " in back and f"{short(FAR)}@Home" in back and f"{short(FAR_TWO)}@Home" in back
    assert msg(ASKER, "project:personal-work@Home", "All of you.", capsys, "--durable")[0] == 0
    code, said = msg(ASKER, "project:client-work@Home", "Whoever comes.", capsys)
    assert code == 0 and "Home keeps it for the next one" in said
    two.look("Travel"), two.look("Home"), two.look("Travel")
    with two.on("Home"):
        assert [m["text"] for m in board.inbox(FAR, "personal-work")] == [m["text"] for m in board.inbox(FAR_TWO, "personal-work")] == ["All of you."]
        assert [m["text"] for m in board.inbox("a-later-chat", "client-work")] == ["Whoever comes."]
    said = " ".join(macs.arrived(ASKER))
    assert f"{short(FAR)}: " in said and "no chat is on client-work there now, so it is kept for the next one" in said


def test_a_workspaces_words_and_chats_go_through_its_own_repository_alone(two, capsys):
    two.seat("Travel", ASKER, "codex", "client-work", "personal")  # its folder says one workspace, its project another
    two.seat("Travel", OTHER, "claude-code", "", "elsewhere")
    two.seat("Home", FAR, "codex", "personal-work")
    two.look("Travel"), two.look("Home"), two.look("Travel")
    assert msg(ASKER, f"{short(FAR)}@Home", "About the client.", capsys)[0] == 0
    assert msg(OTHER, f"{short(FAR)}@Home", "Of no workspace.", capsys)[0] == 0
    two.look("Travel")
    held = {ws: b"".join(subprocess.run(["git", "-C", two.through[ws], "cat-file", "blob", r], capture_output=True).stdout for r in two.refs(ws)) for ws in two.through}
    assert b"About the client." in held["client"] and ASKER.encode() in held["client"]
    assert b"About the client." not in held["personal"] and ASKER.encode() not in held["personal"] and b"Of no workspace." in held["personal"]
    assert OTHER.encode() not in held["client"]  # and the chat of no workspace is listed nowhere
    with two.on("Home"):
        macs.join("Home", {"personal": two.through["personal"]})
    two.look("Travel")
    code, said = msg(ASKER, f"{short(FAR)}@Home", "More of the client.", capsys)
    assert code == 1 and "Home reads no repository of the workspace client, whose words go through no other" in said


def test_a_thread_an_app_began_for_itself_is_listed_nowhere(two):
    two.seat("Travel", ASKER, "claude-code", "personal-work")
    two.seat("Travel", OTHER, "unknown", "")
    two.seat("Travel", "33333333-aaaa-4bbb-8ccc-000000000003", "codex", "personal-work", root=ASKER)
    two.seat("Travel", "33333333-aaaa-4bbb-8ccc-000000000004", "codex", "personal-work", seen=time.time() - 9 * 3600)
    two.look("Travel"), two.look("Home")
    with two.on("Home"):
        assert [c["session"] for o in macs.others() for c in o["chats"]] == [ASKER]


def test_a_list_is_written_anew_only_when_it_changed_or_is_ten_minutes_old(two, monkeypatch):
    meet(two)
    first = two.refs()
    for name in ("Travel", "Home", "Travel"):
        two.look(name)
    assert two.refs() == first and len(first) == 2
    two.seat("Travel", OTHER, "codex", "personal-work")
    two.look("Travel")
    changed = two.refs()
    assert len(changed) == 2 and changed != first
    now = time.time()
    monkeypatch.setattr(macs, "BEAT", 0)
    two.look("Travel")
    assert len(two.refs()) == 2 and two.refs() != changed and time.time() - now < 60
    assert len(two.refs("client")) == 2  # one list of each Mac says that it reads there, though it has no chat of that workspace


def test_what_another_mac_wrote_is_read_as_data(two, capsys):
    meet(two)

    def put(ref, data):
        done = subprocess.run(["git", "-C", two.through["personal"], "hash-object", "-w", "--stdin"], input=data, capture_output=True, check=True)
        subprocess.run(["git", "-C", two.through["personal"], "update-ref", ref, done.stdout.decode().strip()], check=True)

    good = {"schema": 1, "mac": "Home", "at": time.time(), "chats": [], "took": {}}
    for n, (mac, data) in enumerate({"nojson": b"\xff\xfe", "deep": b"[" * 200_000, "large": b" " * (macs.BLOB + 1), "nomac": json.dumps({**good, "mac": "a b"}).encode(),
                                     "later": json.dumps({**good, "mac": "later", "schema": 99}).encode()}.items()):
        put(f"refs/synthesis/board/{mac}/{n + 1}", data)
    shaped = {**good, "mac": "Odd", "at": 9e99, "version": "\x1b[2J", "chats": [
        {"session": "../../etc", "project": "x"}, {"session": FAR, "harness": ["codex"], "project": "a b\x1b[2J", "seen": "soon", "until": True}, 7],
        "took": {"../../x": {}, "12-3": {"how": "\x1b]0;x\x07 fine\nand more", "failed": None, "at": -1}}}
    put("refs/synthesis/board/odd/9", json.dumps(shaped).encode())
    put("refs/synthesis/mail/travel/77-1", b"{}")
    put("refs/synthesis/mail/travel/77-2", json.dumps({"schema": 99}).encode())
    put("refs/synthesis/mail/travel/not-an-id", b"{}")
    put("refs/synthesis/other/travel/1", b"{}")
    capsys.readouterr()
    look = two.look("Travel")
    said = capsys.readouterr().out
    assert [r.split("/")[3] for r in look["noted"] if "/board/" in r] == ["deep", "large", "later", "nojson", "nomac"]
    assert "a newer synthesis wrote it" in said and "message 77-1 not delivered: it could not be read there (it lacks an address" in said
    assert not look["failed"] and sorted(r for r in two.refs() if "/mail/" in r or "/other/" in r) == [
        "refs/synthesis/mail/travel/77-2", "refs/synthesis/mail/travel/not-an-id", "refs/synthesis/other/travel/1"]
    odd = next(o for o in macs.others() if o["key"] == "odd")
    assert odd["at"] == 0 and odd["version"] == "" and [(c["session"], c["harness"], c["project"], c["seen"], c["until"]) for c in odd["chats"]] == [(FAR, "", "", 0.0, 0.0)]
    assert "\x1b" not in "\n".join(macs.rows())
    two.look("Travel")
    assert "newer synthesis" not in capsys.readouterr().out  # what stays as it is is logged once


def test_a_chats_shell_can_leave_nothing_in_the_outgoing_folder_that_goes_further(two, capsys):
    meet(two)
    folder = paths.board() / "outgoing"
    folder.mkdir(parents=True)
    own = {"schema": 1, "mac": "Home", "to": FAR, "from": ASKER, "text": "Fine.", "through": "personal", "at": time.time()}
    (folder / "5-1.json").write_text(json.dumps(own))
    (folder / "5-2.json").write_text(json.dumps({**own, "text": "ghp_" + "a1B2c3D4" * 5}))
    (folder / "5-3.json").write_text(json.dumps({**own, "mac": "../../x"}))
    (folder / "named.json").write_text(json.dumps(own))
    (folder / "5-4.json").symlink_to(two.folder / "gitconfig")
    os.mkfifo(folder / "5-5.json")
    capsys.readouterr()
    two.look("Travel")
    assert [r for r in two.refs() if "/mail/" in r] == ["refs/synthesis/mail/home/5-1"]
    assert "message 5-2 holds what looks like a credential, and was not carried" in capsys.readouterr().out
    assert sorted(f.name for f in folder.iterdir()) in (["5-4.json"], ["5-4.json", "5-5.json"]) and (two.folder / "gitconfig").exists()


def test_a_repository_anyone_can_read_carries_nothing(two, capsys, monkeypatch):
    meet(two)
    assert msg(ASKER, f"{short(FAR)}@Home", "Private words.", capsys)[0] == 0
    monkeypatch.setattr(macs, "_public", lambda address: address.endswith("personal.git"))
    look = paths.read_json(macs._at("look.json"))
    paths.write_json(macs._at("look.json"), {**look, "private": {}})  # asked once a day
    look = two.look("Travel")
    assert look["failed"] == {"personal": "anyone can read this repository, so nothing goes through it"}
    assert len(macs._queued()) == 1 and not any("/mail/" in r for r in two.refs())
    with pytest.raises(ValueError, match="anyone can read .*personal.git, so nothing goes through it"):
        macs.join("Travel", dict(two.through))


@pytest.mark.parametrize("address, asked", [
    ("https://github.com/someone/private.git", "https://github.com/someone/private.git"),
    ("https://name@github.com/someone/private.git", "https://github.com/someone/private.git"),
    ("git@github.com:someone/private.git", "https://github.com/someone/private.git"),
    ("ssh://git@github.com:22/someone/private.git", "https://github.com/someone/private.git"),
    ("/a/folder.git", None),
])
def test_whether_a_repository_is_public_is_asked_with_no_sign_in(monkeypatch, address, asked):
    from synthesis import gitrun
    seen = []

    def run(folder, *words, **more):
        seen.append(words)
        return subprocess.CompletedProcess(words, 0, b"", b"")

    monkeypatch.setattr(gitrun, "run", run)
    assert macs._public(address) is bool(asked) and [w[-1] for w in seen] == ([asked] if asked else [])


def test_a_mac_brought_up_from_a_copy_of_another_does_not_answer_for_it(two, monkeypatch, capsys):
    meet(two)
    before = two.refs()
    monkeypatch.setattr(macs, "machine", lambda: "id-of-a-third")
    look = two.look("Travel")
    assert "this is not the Mac that was set up as Travel" in look["failed"][""] and two.refs() == before
    assert "this is not the Mac that was set up as Travel" in msg(ASKER, f"{short(FAR)}@Home", "Hello?", capsys)[1]
    with pytest.raises(ValueError, match="another Mac goes by the name Travel"):
        macs.join("travel", dict(two.through))


@pytest.mark.parametrize("name, through, why", [
    ("My Mac", {"personal": "/a.git"}, "is no name for a Mac here"), ("-x", {"personal": "/a.git"}, "is no name"), ("Travel", {}, "no private repository is named"),
    ("Travel", {"personal": "https://me:secret@example.com/a.git"}, "or holds a password"), ("Travel", {"personal": "ext::sh -c x"}, "none git can use"),
    ("Travel", {"personal": "--upload-pack=x"}, "none git can use"), ("Travel", {"personal": "/no/such/folder.git"}, "git cannot read /no/such/folder.git"),
])
def test_a_setting_that_cannot_work_is_refused_and_nothing_is_kept(monkeypatch, name, through, why):
    with pytest.raises(ValueError, match=why):
        macs.join(name, through)
    assert macs.setting() == {} and not (paths.install_dir() / "macs.json").exists()


def test_a_mac_that_leaves_takes_its_lists_with_it_and_names_what_it_never_carried(two, capsys):
    meet(two)
    assert msg(ASKER, f"{short(FAR)}@Home", "Before I go.", capsys)[0] == 0
    assert macs.leave() == [] and macs.setting() == {} and not macs._at().exists()
    assert [r.split("/")[2:4] for r in two.refs()] == [["board", "home"], ["mail", "home"]]  # what it had to say is still carried
    two.look("Home")
    with two.on("Home"):
        assert board.inbox(FAR)[0]["text"] == "Before I go." and macs.others() == []
        Path(two.through["client"]).rename(two.folder / "gone.git")
        assert msg(FAR_TWO, f"{short(ASKER)}@Travel", "Too late.", capsys)[0] == 1
        left = macs.leave()
        assert len(left) == 1 and "client: this Mac's list stays in" in left[0]


def test_another_name_or_repository_leaves_no_list_behind(two):
    meet(two)
    macs.join("Laptop", {"personal": two.through["personal"]})
    two.look("Travel")
    assert [r.split("/")[3] for r in two.refs()] == ["home", "laptop"] and [r.split("/")[3] for r in two.refs("client")] == ["home"]


def test_a_wait_names_its_sender_with_or_without_its_mac():
    there = {"from": f"{FAR}@Home", "far": {"project": "personal-work"}}
    for sender in ("", FAR, short(FAR), f"{FAR}@Home", f"{short(FAR)}@home", "@Home", "project:personal-work", "project:personal-work@Home"):
        assert wait.sent_by(there, sender), sender
    for sender in (ASKER, f"{short(FAR)}@Travel", "@Travel", "project:client-work", "project:personal-work@Travel"):
        assert not wait.sent_by(there, sender), sender
    board.save(board.Session(ASKER, project="personal-work", seen=time.time()))
    assert wait.sent_by({"from": ASKER}, "project:personal-work") and not wait.sent_by({"from": ASKER}, "project:personal-work@Home")


def test_a_chat_that_waits_for_an_answer_from_the_other_mac_gets_it_through_its_own_watcher(two, clients, capsys):
    meet(two)
    with two.on("Home"):
        wait.record(FAR, "a message", time.time() + 600, pid=os.getpid(), sender=f"{short(ASKER)}@Travel", every=2)
    assert msg(ASKER, f"{short(FAR)}@Home", "Here it is.", capsys)[0] == 0
    two.look("Travel"), two.look("Home"), two.look("Travel")
    assert "it is watching and wakes within seconds" in macs.arrived(ASKER)[0] and not (clients / "codex.log").exists()
    capsys.readouterr()
    with two.on("Home"):
        assert cli.main(["--session", FAR, "wait", "message", "--from", f"{short(ASKER)}@Travel", "--for", "5s"]) == 0
    assert f"{short(ASKER)}@Travel" in capsys.readouterr().out


def test_a_wake_names_no_chat_of_another_mac(two, capsys):
    meet(two)
    capsys.readouterr()
    assert cli.main(["--session", ASKER, "wake", f"{short(FAR)}@Home"]) == 1
    assert "woken there by the message itself" in capsys.readouterr().err


# --- an idle Claude Code chat wakes by its own watcher --------------------------------------------------------------------

def watcher(session, **times):
    """The watcher an idle chat's turn leaves, in a thread: (the thread, what it ended with)."""
    ended, mark = [], wait._idle(session)
    paths.remove(mark)
    thread = threading.Thread(target=lambda: ended.append(wait.idle(session, **{"every": 0.2, "settle": 0.0, **times})))
    thread.start()
    until = time.monotonic() + 5
    while not mark.exists() and time.monotonic() < until:  # one that has ended already left its mark too
        time.sleep(0.01)
    return thread, ended


@pytest.fixture
def idle_chat(monkeypatch):
    from synthesis import sandbox
    monkeypatch.setattr(sandbox, "in_sandbox", lambda: False)  # as a CI job on a Mac of the principal's is not
    now = time.time()
    board.save(board.Session(ASKER, harness="claude-code", prompted=now - 60, ended=now - 1, seen=now))
    return board.load(ASKER)


def test_an_idle_claude_code_chat_is_woken_by_its_own_watcher(idle_chat, capsys):
    thread, ended = watcher(ASKER, every=5.0)
    began = time.monotonic()
    board.message(ASKER, OTHER, "Wake up.")
    assert wait.wake(idle_chat, OTHER, outside=True) == "woken through its own harness"
    thread.join(5)
    assert ended == [2] and capsys.readouterr().err.strip() == board.NUDGE
    assert time.monotonic() - began < 3 or sys.platform != "darwin"  # at once where the system tells of a change in a folder
    assert not board._wake(ASKER).exists() and wait.unread(ASKER)


def test_a_chat_quiet_for_long_gets_its_message_and_wakes_while_its_watcher_runs(idle_chat, capsys):
    """2026-12-30: an open chat had been quiet for over eight hours. A message to it was refused, and one kept for its project woke nobody."""
    then = time.time() - 9 * 3600
    for to in (board.short_name(ASKER), "project:alpha"):
        board.save(board.Session(ASKER, harness="claude-code", project="alpha", prompted=then - 60, ended=then, seen=then))
        thread, ended = watcher(ASKER)
        assert cli.main(["--session", OTHER, "msg", to, f"Wake up, {to}.", "--wake"]) == 0 and "woken through its own harness" in capsys.readouterr().out
        thread.join(5)
        assert ended == [2]
        assert cli.main(["--session", OTHER, "msg", to, f"And this, {to}."]) == 0  # in the turn that began, for which no prompt is recorded
    paths.write_json(wait._idle(ASKER), {"woke": then + 60})  # that turn never ended: the app was closed
    assert cli.main(["--session", OTHER, "msg", board.short_name(ASKER), "Are you there?"]) == 1 and "stale" in capsys.readouterr().err


def test_a_wake_that_comes_while_the_chat_works_is_taken_at_that_turns_end(idle_chat, capsys):
    paths.write_json(wait._idle(ASKER), {"woke": time.time()})  # the turn its watcher began, which no prompt was recorded for
    board.message(ASKER, OTHER, "During the turn.")
    assert wait.wake(idle_chat, OTHER, outside=True) == "it is in a turn, and is woken when that ends"
    board.touch(ASKER, ended=time.time())
    thread, ended = watcher(ASKER)
    thread.join(5)
    assert ended == [2]
    board.touch(ASKER, prompted=time.time() + 1)  # by a prompt of the person's
    assert wait.wake(board.load(ASKER), OTHER, outside=True) == "it is in a turn, and is woken when that ends"


def test_a_watcher_ends_when_a_turn_begins_another_takes_over_or_its_mail_was_read(idle_chat, monkeypatch, capsys):
    thread, ended = watcher(ASKER)
    board.touch(ASKER, prompted=time.time() + 0.5)
    thread.join(5)
    assert ended == [0]
    board.touch(ASKER, prompted=time.time() - 60, ended=time.time())
    thread, ended = watcher(ASKER)
    paths.write_json(wait._idle(ASKER), {"pid": 1, "at": time.time()})
    thread.join(5)
    assert ended == [0]
    thread, ended = watcher(ASKER)
    board.claim_wake(ASKER)  # a wake whose mail the chat has read by now
    time.sleep(0.6)
    assert ended == [] and not board._wake(ASKER).exists()
    monkeypatch.setattr(os, "getppid", lambda: 1)  # the app was closed
    thread.join(5)
    assert ended == [0] and capsys.readouterr().err == ""


def test_a_turn_whose_reply_was_sent_back_goes_on_undisturbed(idle_chat):
    board.touch(ASKER, prompted=time.time() - 5, ended=time.time() - 60)
    thread, ended = watcher(ASKER)
    board.message(ASKER, OTHER, "During the turn.")
    board.claim_wake(ASKER)
    time.sleep(0.6)
    assert ended == [] and board._wake(ASKER).exists()
    board.touch(ASKER, ended=time.time())
    thread.join(5)
    assert ended == [2]


def test_a_chat_its_app_has_just_opened_is_woken_too(idle_chat, capsys):
    """2026-12-28: the app was restarted in the morning, and what another Mac sent that afternoon lay unread. The watcher had
    gone with the old process, and the chat had had no turn since, whose end leaves one."""
    board.touch(ASKER, prompted=time.time() - 5, ended=time.time() - 60)  # its last turn was cut off as the app quit
    thread, ended = watcher(ASKER, opened=True)
    board.message(ASKER, OTHER, "Wake up.")
    assert wait.wake(board.load(ASKER), OTHER, outside=True) == "woken through its own harness"
    thread.join(5)
    assert ended == [2] and capsys.readouterr().err.strip() == board.NUDGE
    thread, ended = watcher(ASKER, opened=True)
    board.touch(ASKER, prompted=time.time() + 0.5)  # the person types there first
    thread.join(5)
    assert ended == [0]


def test_a_chat_nobody_watches_reads_its_message_when_it_is_opened_or_at_its_next_prompt(idle_chat):
    assert wait.wake(idle_chat, OTHER, outside=True) == "no command wakes a claude-code session from outside it"  # no watcher was ever left
    paths.write_json(wait._idle(ASKER), {"pid": 2 ** 22 + 1, "at": time.time()})
    board.message(ASKER, OTHER, "While the app was closed.")
    assert wait.wake(idle_chat, OTHER, outside=True).startswith("it reads it when its app opens it again, or at its next prompt")
    assert wait.wake(idle_chat, OTHER, outside=True).startswith("a wake queued for it at")  # the one that waits is enough
    thread, ended = watcher(ASKER, opened=True)
    thread.join(5)
    assert ended == [2] and not board._wake(ASKER).exists()


HOOK = "import sys\nfrom synthesis import hook\nsys.exit(hook.main(sys.argv))\n"


def run_idle(tmp_path, **env):
    script = tmp_path / "hook.py"
    script.write_text(f"import sys\nsys.path.insert(0, {str(ROOT)!r})\n" + HOOK)
    return subprocess.Popen([sys.executable, "-B", str(script), "idle"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env={**os.environ, **env})


def test_the_hook_watches_only_where_this_mac_carries_messages_and_a_person_is_there(tmp_path, idle_chat):
    given = json.dumps({"session_id": ASKER, "transcript_path": "/x/y.jsonl"})
    done = run_idle(tmp_path)
    assert done.communicate(given, timeout=20) == ("", "") and done.returncode == 0  # this Mac was never set up
    paths.write_json(paths.install_dir() / "macs.json", {"name": "Travel", "through": {"personal": "/a.git"}})
    done = run_idle(tmp_path, CLAUDE_CODE_ENTRYPOINT="sdk-cli")
    assert done.communicate(given, timeout=20) == ("", "") and done.returncode == 0
    done = run_idle(tmp_path, SYNTHESIS_JUDGE_RUN="1")
    assert done.communicate(given, timeout=20) == ("", "") and done.returncode == 0
    done = run_idle(tmp_path)
    assert done.communicate("{}", timeout=20) == ("", "") and done.returncode == 0  # it names no session
    for event in ("Stop", "SessionStart"):
        done = run_idle(tmp_path, CLAUDE_CODE_ENTRYPOINT="claude-desktop")
        done.stdin.write(json.dumps({**json.loads(given), "hook_event_name": event}))
        done.stdin.close()
        until = time.monotonic() + 10
        while "pid" not in paths.read_json(wait._idle(ASKER)) and time.monotonic() < until:
            time.sleep(0.02)
        board.message(ASKER, OTHER, "Wake up.")
        assert wait.wake(idle_chat, OTHER, outside=True) == "woken through its own harness"
        assert done.wait(20) == 2 and done.stderr.read().strip() == board.NUDGE
        done.stdout.close(), done.stderr.close()
        board.touch(ASKER, prompted=time.time())  # the turn that began is cut off as the app quits, and the app opens the chat again


def test_what_became_of_a_message_is_said_at_the_chats_next_prompt(two, capsys):
    meet(two)
    assert msg(ASKER, f"{short(FAR)}@Home", "Tell me.", capsys)[0] == 0
    two.look("Travel"), two.look("Home"), two.look("Travel")
    capsys.readouterr()
    assert hook.user_prompt_submit({"session_id": ASKER, "prompt": "and now?", "cwd": str(two.folder)}) == 0
    assert f"Your message to {short(FAR)}@Home arrived at" in capsys.readouterr().out
    assert hook.user_prompt_submit({"session_id": ASKER, "prompt": "and now?", "cwd": str(two.folder)}) == 0
    assert "arrived at" not in capsys.readouterr().out


def test_codex_is_given_no_watcher_that_it_would_wait_for():
    declared = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    assert [h["command"].rsplit(" ", 1)[1] for g in declared["hooks"]["Stop"] for h in g["hooks"]] == ["stop", "idle"]
    ran = codex.codex_user_declaration(declared)
    assert [h["command"].rsplit(" ", 1)[1] for g in ran["Stop"] for h in g["hooks"]] == ["stop"] and "asyncRewake" not in json.dumps(ran)
    assert [h["command"].rsplit(" ", 1)[1] for g in ran["SessionStart"] for h in g["hooks"]] == ["session-start"]


def test_a_watcher_is_left_when_a_chat_is_opened_and_not_when_it_is_compacted(tmp_path):
    first, opened = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["SessionStart"]
    assert "matcher" not in first and opened["matcher"].split("|") == ["startup", "resume", "clear", "fork"]  # a compaction comes inside a turn
    (watch,) = opened["hooks"]
    assert watch["asyncRewake"] and watch["command"].endswith(" idle")
    done = subprocess.run(["/bin/sh", "-c", watch["command"]], env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}, input="{}",
                          capture_output=True, text=True, timeout=20)  # a Mac where synthesis is only now being installed
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_git_that_nobody_watches_asks_nothing(monkeypatch, tmp_path):
    monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
    env = sessions.unattended()
    assert env["GIT_TERMINAL_PROMPT"] == "0" and env["GIT_SSH_COMMAND"] == "ssh -o BatchMode=yes" and "credential.interactive=false" in sessions.UNATTENDED
    monkeypatch.setenv("GIT_SSH_COMMAND", "ssh -i mine")
    assert sessions.unattended()["GIT_SSH_COMMAND"] == "ssh -i mine"
    said = sessions.git_said(subprocess.CompletedProcess([], 128, b"", b"hint: x\nfatal: could not read https://me:secret@example.com/a.git\nhint: y\n"))
    assert said == "fatal: could not read https://example.com/a.git"
