"""Cross-chat tab use in an isolated board, through the ordinary CLI."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import sqlite3
import threading
from types import SimpleNamespace

import pytest

from synthesis import cli, paths, tab_use


IDS = ("CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "DSH_SESSION_ID")
PROFILE = ["--browser", "chrome", "--profile", "test-profile"]
TAB = PROFILE + ["--instance", "browser-run", "--tab", "81"]


@pytest.fixture
def call(monkeypatch, capsys):
    monkeypatch.setattr(tab_use, "browser_instance", lambda browser: "browser-run")
    def run(harness, action, args=TAB, task=None, error=False):
        for key in (*IDS, "SYNTHESIS_SESSION", "MUSE_SESSION_ID"):
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setenv(harness, harness + "-chat")
        code = cli.main(["tabs", action, *args, *(["--task", task] if task else [])])
        out = capsys.readouterr()
        if error:
            assert code == 2 and out.err and not out.out
            return out.err
        assert code == 0, out.err
        return json.loads(out.out)
    return run


def test_a_refusal_on_an_empty_board_leaves_a_readable_empty_ledger(call):
    call(IDS[0], "reserve", error=True)
    assert call(IDS[0], "mine", []) == []
    assert call(IDS[1], "status") == {"state": "unknown"}


def final_read(tmp_path, reservation, *, browser="chrome", numbers=(93,), **changes):
    scope = dict(workspace="sample", host=tab_use.rituals.host(), profile="test-profile", browser=browser)
    tabs = [dict(id=f"window/{i}", profile=scope["profile"], private=False,
                 native=dict(kind="browser.tabs", instance="browser-run", id=n)) for i, n in enumerate(numbers)]
    data = dict(scope=scope, verified_profile=scope["profile"], observed_on=date.today().isoformat(),
                all_normal_windows=True, final_read=True, read_id=reservation["read_id"],
                window_tabs={"normal": [t["id"] for t in tabs], "popup": []},
                control_id=93, tab_count=len(tabs), tabs=tabs)
    path = tmp_path / "browser-read.json"
    path.write_text(json.dumps({**data, **changes}), encoding="utf-8")
    return ["--read", str(path)]


def test_three_harnesses_share_one_tab_and_only_its_last_task_releases_it(call, tmp_path):
    codex, claude, dsh = IDS
    assert call(codex, "opened", task="r1")["state"] == "held"
    call(claude, "hold", task="r2")
    call(claude, "hold", task="r3")
    call(codex, "finish", task="r1")
    assert len(call(claude, "mine", [])) == 2
    assert call(codex, "mine", []) == []
    assert "no such active task" in call(dsh, "finish", task="r2", error=True)
    assert "released by every holder" in call(dsh, "reserve", error=True)
    call(claude, "finish", task="r2")
    assert call(dsh, "status")["state"] == "held"
    call(claude, "finish", task="r3")
    assert call(dsh, "reserve")["state"] == "closing"
    assert call(dsh, "mine", [])[0]["action"] == "closing"
    call(codex, "hold", task="next", error=True)
    call(codex, "hold", PROFILE, "unmapped", error=True)
    call(claude, "closed", error=True)
    call(dsh, "cancel")
    call(codex, "hold", task="next")
    call(codex, "finish", task="next")
    reserved = call(dsh, "reserve")
    assert call(dsh, "closed", TAB + final_read(tmp_path, reserved))["state"] == "closed"
    call(claude, "opened", task="reused", error=True)
    assert call(claude, "status", PROFILE + ["--instance", "new-run", "--tab", "81"])["state"] == "unknown"
    assert "lifetime changed" in call(claude, "opened", PROFILE + ["--instance", "old-run", "--tab", "81"],
                                      task="stale", error=True)


def test_borrowed_and_unknown_tabs_and_other_profiles(call):
    codex, claude, dsh = IDS
    assert call(dsh, "status")["state"] == "unknown"
    call(codex, "hold", task="borrowed")
    alias = ["--browser", "chrome", "--profile", "same-window-other-label", "--instance", "browser-run", "--tab", "81"]
    assert call(dsh, "status", alias) == {"state": "profile-mismatch"}
    assert "different profile" in call(dsh, "opened", alias, "capture", error=True)
    assert "borrowed" in call(codex, "opened", task="borrowed", error=True)
    assert call(codex, "finish", task="borrowed")["state"] == "borrowed"
    call(codex, "reserve", error=True)
    call(claude, "hold", PROFILE, "fallback")
    assert call(dsh, "status")["state"] == "held"
    assert call(dsh, "status", ["--browser", "chrome", "--profile", "other"])["state"] == "unknown"
    call(claude, "finish", PROFILE, "fallback")
    assert call(dsh, "status")["state"] == "borrowed"


@pytest.mark.parametrize("borrow", [TAB, PROFILE])
def test_opener_recovers_review_after_another_chats_last_use(call, borrow, tmp_path):
    opener, reader, closer = IDS
    call(opener, "opened", task="sample")
    call(reader, "hold", borrow, "research")
    call(opener, "finish", task="sample")
    assert call(opener, "mine", []) == []
    call(reader, "finish", borrow, "research")
    assert call(reader, "mine", []) == []
    pending, = call(opener, "mine", [])
    assert pending == dict(scope=tab_use.scope_id("chrome", "test-profile"), tab="browser-run/81",
                           task=None, action="review")
    assert call(opener, "status")["state"] == "released"
    call(closer, "reserve")
    assert call(opener, "mine", []) == []
    assert call(closer, "mine", [])[0]["action"] == "closing"
    call(closer, "cancel")
    assert call(opener, "mine", []) == [pending]
    call(reader, "hold", task="read-again")
    assert call(opener, "mine", []) == []
    call(reader, "finish", task="read-again")
    reserved = call(opener, "reserve")
    call(opener, "closed", TAB + final_read(tmp_path, reserved))
    assert call(opener, "mine", []) == []


@pytest.mark.parametrize("browser", ["chrome", "safari"])
def test_close_needs_a_complete_new_read_after_the_last_reservation(call, browser, tmp_path, monkeypatch):
    owner, reader, other = IDS
    args = ["--browser", browser, *TAB[2:]]
    call(owner, "opened", args, "temporary")
    call(owner, "finish", args, "temporary")
    old = call(owner, "reserve", args)
    call(owner, "closed", args, error=True)
    fresh = call(owner, "reserve", args)
    call(owner, "closed", args + final_read(tmp_path, old, browser=browser), error=True)
    for changes in (dict(numbers=(81, 93)), dict(numbers=()), dict(numbers=(92,)),
                    dict(numbers=(93, 93)), dict(numbers=(93, True)), dict(tab_count=True), dict(tab_count=3),
                    dict(all_normal_windows=False), dict(final_read=False), dict(verified_profile="another"),
                    dict(observed_on="2001-01-01"), dict(scope={}), dict(control_id=True)):
        call(owner, "closed", args + final_read(tmp_path, fresh, browser=browser, **changes), error=True)
    for change in ({"private": True}, {"profile": "different"}, {"native": {"kind": "ui"}},
                   {"native": {"kind": "browser.tabs", "instance": "other", "id": 92}}):
        read = final_read(tmp_path, fresh, browser=browser, numbers=(93, 92))
        record = json.loads((tmp_path / "browser-read.json").read_text(encoding="utf-8"))
        record["tabs"][1].update(change)
        (tmp_path / "browser-read.json").write_text(json.dumps(record), encoding="utf-8")
        call(owner, "closed", args + read, error=True)
    valid = args + final_read(tmp_path, fresh, browser=browser)
    call(other, "closed", valid, error=True)
    call(reader, "hold", args, "other", error=True)
    assert call(owner, "mine", [])[0]["action"] == "closing"
    monkeypatch.setattr(tab_use, "browser_instance", lambda _: "new-run")
    call(owner, "closed", valid, error=True)
    assert call(owner, "retire", args)["state"] == "retired"


@pytest.mark.parametrize("browser", ["chrome", "safari"])
def test_a_normal_window_control_cannot_prove_a_popup_disappeared(call, browser, tmp_path):
    owner = IDS[0]
    args = ["--browser", browser, *TAB[2:]]
    call(owner, "opened", args, "temporary")
    call(owner, "finish", args, "temporary")
    reservation = call(owner, "reserve", args)

    def confirm(windows, numbers=(93,), error=True):
        read = final_read(tmp_path, reservation, browser=browser, numbers=numbers, window_tabs=windows)
        return call(owner, "closed", args + read, error=error)

    normal = ["window/0"]
    live = dict(normal=normal, popup=["window/1"])
    for windows in (None, dict(normal=normal), dict(normal=normal, popup=None), live,
                    dict(normal=normal, popup=normal), dict(normal=[], popup=[]),
                    dict(normal=normal, popup=[{}]), dict(normal=normal, popup=[], unknown=[])):
        assert "popup" in confirm(windows)
    assert "still present" in confirm(live, (93, 81))
    assert call(owner, "mine", [])[0]["action"] == "closing"
    assert confirm(live, (93, 82), error=False) == {"state": "closed"}


def test_already_gone_never_transfers_authority_to_a_replacement(call, tmp_path):
    owner, reader, other = IDS
    replacement = TAB[:-1] + ["93"]
    call(owner, "opened", task="sample")
    call(reader, "hold", TAB, "in-use")
    call(owner, "finish", task="sample")
    call(owner, "reserve", error=True)
    call(reader, "finish", TAB, "in-use")
    reservation = call(owner, "reserve")
    call(other, "hold", replacement, "reader")
    args = TAB + final_read(tmp_path, reservation)
    assert call(owner, "closed", args) == {"state": "closed"}
    call(owner, "closed", args, error=True)
    assert call(owner, "mine", []) == []
    assert call(other, "finish", replacement, "reader")["state"] == "borrowed"
    call(owner, "reserve", replacement, error=True)


@pytest.mark.parametrize("closing", [False, True])
def test_retiring_a_previous_lifetime_never_claims_or_closes_a_restored_tab(call, monkeypatch, closing):
    opener, reader, other = IDS
    call(opener, "opened", task="original")
    call(reader, "hold", task="share")
    call(opener, "finish", task="original")
    monkeypatch.setattr(tab_use, "browser_instance", lambda browser: "restarted")
    assert "pending" in call(opener, "retire", error=True)
    call(reader, "finish", task="share")
    monkeypatch.setattr(tab_use, "browser_instance", lambda browser: "browser-run")
    owner = reader if closing else opener
    if closing:
        call(reader, "reserve")
    assert "still running" in call(owner, "retire", error=True)
    monkeypatch.setattr(tab_use, "browser_instance", lambda browser: "restarted")
    restored = PROFILE + ["--instance", "restarted", "--tab", "81"]
    assert call(other, "status", restored)["state"] == "unknown"
    call(other, "hold", restored, "restored")
    assert "pending" in call(other, "retire", error=True)
    assert call(owner, "retire") == {"state": "retired"}
    assert call(owner, "mine", []) == call(opener, "mine", []) == []
    assert call(other, "status", restored)["state"] == "held"
    assert call(other, "finish", restored, "restored")["state"] == "borrowed"
    call(owner, "reserve", restored, error=True)


def test_no_review_for_other_chats_borrowed_or_deliberately_kept_tabs(call):
    owner, peer, other = IDS
    call(owner, "hold", task="existing")
    call(owner, "finish", task="existing")
    assert call(owner, "mine", []) == []
    tab = TAB[:-1] + ["82"]
    call(peer, "opened", tab, "own")
    call(peer, "finish", tab, "own")
    assert call(owner, "mine", []) == call(other, "mine", []) == []
    assert call(peer, "mine", [])[0]["tab"] == "browser-run/82"
    call(peer, "hold", tab, "handoff")
    call(peer, "keep", tab, "handoff")
    assert call(peer, "mine", []) == []


def test_hand_to_person_survives_last_reader_and_interrupted_chat(call):
    owner, reader, outsider = IDS
    call(owner, "opened", task="deliver")
    call(reader, "hold", task="check")
    call(outsider, "keep", task="deliver", error=True)
    call(owner, "keep", task="wrong-task", error=True)
    call(owner, "keep", PROFILE, "deliver", error=True)
    assert call(reader, "status").get("kept") is None
    result = call(owner, "keep", task="deliver")
    assert result["state"] == "held" and result["kept"] and len(result["owners"]) == 1
    assert call(owner, "mine", []) == []
    assert call(reader, "finish", task="check") == {"state": "kept"}
    assert call(outsider, "status") == {"state": "kept"}
    call(owner, "opened", task="retry", error=True)
    call(owner, "reserve", error=True)
    call(outsider, "hold", task="inspect")
    assert call(outsider, "finish", task="inspect") == {"state": "kept"}
    call(outsider, "reserve", error=True)
    assert call(owner, "status", PROFILE + ["--instance", "new-run", "--tab", "81"])["state"] == "unknown"


def test_helper_holds_are_answerable_by_its_native_parent(call, monkeypatch):
    monkeypatch.setattr(paths, "codex_root", lambda thread: "actual-parent")
    call("CODEX_THREAD_ID", "opened", task="helper-task")
    with tab_use.ledger() as db:
        assert tab_use.owned(db, "actual-parent")[0]["task"] == "helper-task"
        assert tab_use.owned(db, "CODEX_THREAD_ID-chat") == []


def test_unreadable_state_cannot_authorize_a_close(tmp_path):
    folder = paths.board() / "browser-tabs"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "usage.sqlite3").write_bytes(b"damaged fixture")
    with pytest.raises(sqlite3.DatabaseError), tab_use.ledger() as db:
        tab_use.status(db, "scope", "run/1")


def test_an_enclosing_chat_cannot_be_mistaken_for_the_one_using_the_tab(monkeypatch, capsys):
    monkeypatch.setenv("CODEX_THREAD_ID", "enclosing")
    monkeypatch.setenv("DSH_SESSION_ID", "current")
    assert cli.main(["tabs", "hold", *PROFILE, "--task", "ambiguous"]) == 2
    assert "one unambiguous native chat" in capsys.readouterr().err
    assert not (paths.board() / "browser-tabs").exists()


def test_hold_and_close_race_has_one_winner():
    key = ("scope", "run/4")
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "opened", *key, "owner", "watch")
        tab_use.change(db, "finish", *key, "owner", "watch")
    start = threading.Barrier(2)

    def race(action):
        start.wait(timeout=5)
        try:
            with tab_use.ledger(write=True) as db:
                return tab_use.change(db, action, *key, action, "wait" if action == "hold" else None)["state"]
        except ValueError:
            return "refused"

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(race, ("hold", "reserve")))
    assert result in (["held", "refused"], ["refused", "closing"])


def test_browser_lifetime_uses_only_one_matching_executable_and_launch_time(monkeypatch):
    monkeypatch.setattr(tab_use.sys, "platform", "darwin")
    uid = tab_use.os.getuid()
    line = f"{uid} 321 Fri Dec 4 17:47:56 2026 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    lines = [line]

    def run(argv, **kwargs):
        assert kwargs["env"] == {"LC_ALL": "C", "TZ": "UTC"}
        if argv[0] == "/usr/bin/pgrep":
            assert argv[1:] == ["-x", "-u", str(uid), "Google Chrome"]
            return SimpleNamespace(returncode=0, stdout="321\n322\n")
        assert argv == ["/bin/ps", "-ww", "-p", "321,322", "-o", "uid=", "-o", "pid=", "-o", "lstart=", "-o", "comm="]
        return SimpleNamespace(returncode=0, stdout="\n".join(lines))

    monkeypatch.setattr(tab_use.subprocess, "run", run)
    first = tab_use.browser_instance("chrome")
    assert first == tab_use.browser_instance("chrome")
    lines[:] = [line.replace("17:47", "18:47")]
    assert first != tab_use.browser_instance("chrome")
    lines.append(line.replace("321", "322"))
    with pytest.raises(ValueError, match="one running browser"):
        tab_use.browser_instance("chrome")
    lines[:] = [line.replace("/Google Chrome.app/", "/Another.app/")]
    with pytest.raises(ValueError, match="one running browser"):
        tab_use.browser_instance("chrome")


def test_startup_reminds_only_the_actual_holder_after_an_interruption(tmp_path, capsys):
    from synthesis import hook
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "opened", "scope", "run/23", "owner", "case-123")
    for session in ("peer", "owner"):
        assert hook.session_start({"session_id": session, "cwd": str(tmp_path), "source": "compact"}) == 0
        note = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
        assert ("synthesis tabs mine" in note) == (session == "owner")
        assert "case-123" not in note
