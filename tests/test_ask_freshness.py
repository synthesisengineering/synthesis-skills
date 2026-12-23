"""An approval may be typed a day after it was asked for, so what it covers is compared again when it is spent: a push or a
deploy binds its commits and remote tips, an ask ends when what it covers changes, and an approval given late comes back
to the chat with the exact call the guard kept. Every repository, chat and message here is invented."""

import hashlib
import json

import pytest

from synthesis import approvals, decisions, guards, hook, paths
from test_ask_windows import CHROME, HOUR, MINUTE, SLACK, Desk, code_of, desk, filed, rows  # noqa: F401 (desk: fixture)
from test_pr_gate import GATED, commit, git, repo  # noqa: F401 (repo: fixture)

PUSH = "git push origin main"
MAIL = "mcp__workspace-mcp__send_gmail_message"


def push(desk, repo, command=PUSH, config=GATED, session=None):
    return guards.check("Bash", {"command": command}, config, cwd=str(repo), session=session or desk.session)


def deploys(repo):
    return {"push_deploys": [str(repo)]}


def head(repo, name="HEAD"):
    return git(repo, "rev-parse", name)


def approve(desk, reason):
    desk.now += 1
    desk.prompt(f"approve {code_of(reason)}")


# --- what a direct push and a deploy bind ---------------------------------------------------------------------------

@pytest.mark.parametrize("gate", [lambda repo: GATED, deploys], ids=["push-direct", "deploy"])
def test_a_push_binds_its_commit_and_the_tip_of_the_remote_branch_it_follows(desk, repo, gate):
    config, first = gate(repo), head(repo)
    reason = push(desk, repo, config=config)
    assert f"{repo.name} at HEAD {first[:10]}" in reason and f"origin/main at {first[:10]}" in reason
    assert filed(code_of(reason))["facts"] == {"heads": {str(repo.resolve()): first},
                                               "tips": {str(repo.resolve()): f"refs/remotes/origin/main {first}"}}
    approve(desk, reason)
    commit(repo, "second")
    after = push(desk, repo, config=config)
    assert code_of(after) != code_of(reason)
    assert f"the commit of {repo.name} is {head(repo)[:10]}, and was {first[:10]}" in after
    approve(desk, after)
    git(repo, "update-ref", "refs/remotes/origin/main", head(repo))  # another chat fetched or pushed
    moved = push(desk, repo, config=config)
    assert f"the remote branch origin/main in {repo.name} is {head(repo)[:10]}, and was {first[:10]}" in moved
    approve(desk, moved)
    assert push(desk, repo, config=config) is None
    assert push(desk, repo, config=config) is not None  # spent once


@pytest.mark.parametrize("gate", [lambda repo: GATED, deploys], ids=["push-direct", "deploy"])
def test_a_push_of_another_branch_binds_that_branchs_commit(desk, repo, gate):
    git(repo, "branch", "feature")
    command, first = "git push origin feature:main", head(repo)
    reason = push(desk, repo, command, gate(repo))
    assert f"feature of {repo.name} at {first[:10]}" in reason
    approve(desk, reason)
    git(repo, "checkout", "-q", "feature")
    commit(repo, "more")
    git(repo, "checkout", "-q", "main")
    after = push(desk, repo, command, gate(repo))
    assert f"the commit of feature of {repo.name} is {head(repo, 'feature')[:10]}, and was {first[:10]}" in after


def test_a_checkout_that_follows_no_remote_branch_binds_none_and_waits_its_day(desk, repo):
    git(repo, "branch", "--unset-upstream")
    reason = push(desk, repo)
    data = filed(code_of(reason))
    assert data["facts"]["tips"] == {} and "could not read" not in reason
    assert approvals._ends(code_of(reason), data) == desk.now + 24 * HOUR
    git(repo, "checkout", "-q", "--detach")
    detached = filed(code_of(push(desk, repo, "git push origin HEAD:main")))
    assert detached["facts"]["tips"] == {} and "moment" not in detached


def test_a_remote_branch_not_fetched_here_is_bound_as_absent(desk, repo):
    tip = head(repo)
    approve(desk, push(desk, repo))
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    assert f"origin/main in {repo.name} is absent, and was {tip[:10]}" in push(desk, repo)


@pytest.mark.parametrize("unread, said", [("rev-parse", "the commit of skills"), ("symbolic-ref", "the remote branch of skills"),
                                          ("for-each-ref", "the remote branch of skills")])
def test_a_push_whose_commit_or_tip_cannot_be_read_says_so_and_waits_only_the_short_window(desk, repo, monkeypatch, unread, said):
    approve(desk, push(desk, repo))
    real = guards._run_git
    monkeypatch.setattr(guards, "_run_git", lambda root, *args: (-1, "") if args[0] == unread and "--short" not in args
                        and "--git-dir" not in args else real(root, *args))
    reason = push(desk, repo)
    code = code_of(reason)
    assert f"could not read {said}" in reason and approvals._ends(code, filed(code)) == desk.now + 15 * MINUTE
    desk.now += 16 * MINUTE
    desk.prompt(f"approve {code}")
    assert push(desk, repo) is not None


@pytest.mark.parametrize("command", ["git push --all origin", 'git push origin "$BRANCH:main"'])
def test_a_push_of_branches_the_guard_cannot_name_waits_only_the_short_window(desk, repo, command):
    reason = push(desk, repo, command)
    assert "every branch or tag the push" in reason
    assert approvals._ends(code_of(reason), filed(code_of(reason))) == desk.now + 15 * MINUTE


# --- an ask ends when what it covers changes ------------------------------------------------------------------------

@pytest.mark.parametrize("approved", [False, True])
def test_a_changed_commit_ends_the_earlier_ask_and_any_approval_of_it(desk, repo, approved):
    old = code_of(push(desk, repo))
    asked = filed(old)["at"]
    desk.now += MINUTE
    if approved:
        desk.prompt(f"approve {old}")
    commit(repo, "second")
    reason = push(desk, repo)
    assert "Changed since this call was last asked for" in reason and approvals.pending() == [code_of(reason)]
    assert not list((paths.approvals() / "grants").glob("*.json"))
    assert [row["asked"] for row in rows("changed")] == [asked]
    git(repo, "reset", "-q", "--hard", "HEAD~1")  # the commit it named is back, and its approval is not
    assert push(desk, repo) is not None
    assert push(desk, repo) == push(desk, repo) and len(rows("changed")) == 2  # a retry keeps its words and ends nothing


def test_the_deadline_stays_the_last_words_of_a_hold_that_says_what_changed(desk, repo):
    push(desk, repo)
    commit(repo, "second")
    said, by, when = push(desk, repo).rpartition(" Reply by ")
    assert by and "has ended." in said and len(when) < 40


def test_the_asks_of_another_chat_and_those_a_shell_filed_are_left_alone(desk, repo, monkeypatch):
    other = code_of(push(desk, repo, session={"session_id": "other", "transcript_path": ""}))
    desk.now += 1
    monkeypatch.setattr(approvals, "IN_HOOK", False)
    shells = code_of(push(desk, repo))
    desk.now += 1
    second = code_of(push(desk, repo, PUSH + " --verbose"))
    monkeypatch.setattr(approvals, "IN_HOOK", True)
    desk.prompt(f"approve {second}")
    commit(repo, "second")
    assert "Changed since" not in push(desk, repo) and "Changed since" not in push(desk, repo, PUSH + " --verbose")
    assert {other, shells} <= set(approvals.pending()) and not rows("changed")
    assert len(list((paths.approvals() / "grants").glob("*.json"))) == 1


def test_another_call_from_the_same_checkout_keeps_its_ask(desk, repo):
    kept = code_of(push(desk, repo, PUSH + " --verbose"))
    push(desk, repo)
    commit(repo, "second")
    push(desk, repo)
    assert kept in approvals.pending()


def test_an_ask_of_several_checks_ends_whole_and_its_approvals_with_it(desk, repo):
    config = {**GATED, **deploys(repo)}
    first = push(desk, repo, config=config)
    assert {e["kind"] for e in approvals._entries(filed(code_of(first)))} == {"push-direct", "deploy"}
    commit(repo, "second")
    second = push(desk, repo, config=config)
    assert approvals.pending() == [code_of(second)]
    approve(desk, second)
    commit(repo, "third")
    third = push(desk, repo, config=config)
    assert approvals.pending() == [code_of(third)] and not list((paths.approvals() / "grants").glob("*.json"))
    approve(desk, third)
    assert push(desk, repo, config=config) is None


def test_a_replaced_attachment_is_named_and_ends_the_earlier_ask(desk):
    file = paths.outbox() / "plan.txt"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("one")
    call = {"to": "reader@example.invalid", "subject": "Plan", "body": "<p>Attached.</p>", "body_format": "html", "attachments": [{"path": str(file)}]}
    ask = lambda: guards.check(MAIL, call, {}, session=desk.session)  # noqa: E731
    old = code_of(ask())
    file.write_text("two")
    reason = ask()
    assert f"Changed since this call was last asked for: the bytes of {file.resolve()}." in reason
    assert old not in approvals.pending()


def test_what_is_left_of_an_ask_answered_in_part_still_ends_with_a_change(desk):
    with approvals.issuing(desk.session):
        with approvals.one_code() as call:
            approvals.request("install", "two", "two")
            approvals.request("deploy", {"command": "x", "heads": {"/a/site": "1" * 40}}, "deploy")
        desk.now += MINUTE
        desk.line({"type": "user", "sessionId": desk.name, "origin": {"kind": "human"},
                   "message": {"role": "user", "content": f"approve {call['code']}"}})
        assert approvals.answered("install", "two", desk.session)
        approvals.request("deploy", {"command": "x", "heads": {"/a/site": "2" * 40}}, "deploy")
    assert call["code"] not in approvals.pending()


def review(desk, repo, tmp_path, monkeypatch, command=PUSH):
    note = {"tool": "Bash", "input": {"command": command}, "recommend": "approve", "why": "the fix is reviewed.",
            "if_approved": "the branch moves.", "if_rejected": "the branch stays."}
    source = tmp_path / "draft.json"
    source.write_text(json.dumps(note))
    monkeypatch.chdir(repo)
    return push(desk, repo, decisions.prepare(source, desk.session))


def test_a_preview_names_the_change_and_keeps_the_proposed_call(desk, repo, tmp_path, monkeypatch, compiled_runtime):
    old = code_of(push(desk, repo))
    commit(repo, "second")
    preview = review(desk, repo, tmp_path, monkeypatch)
    assert preview.startswith("Preview only") and preview.count("Changed since this call was last asked for: the commit of") == 1
    code = code_of(preview)
    assert old not in approvals.pending() and filed(code)["call"] == {"tool": "Bash", "input": {"command": PUSH}, "cwd": str(repo)}
    approve(desk, preview)
    assert push(desk, repo) is None


def test_a_preview_that_files_nothing_ends_nothing(desk, repo, monkeypatch):
    old = code_of(push(desk, repo))
    commit(repo, "second")
    with approvals.issuing(desk.session), approvals.one_code(preview=True):
        assert guards.check_pr_gate(PUSH, GATED, str(repo), desk.session)
    assert approvals.pending() == [old] and not rows("changed")


# --- the exact call, and the acknowledgment -------------------------------------------------------------------------

def acknowledged(desk, code, capsys):
    capsys.readouterr()
    desk.prompt(f"approve {code}")
    return json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]


def test_an_approval_in_time_names_the_action_and_its_age_alone(desk, capsys):
    code = code_of(desk.send())
    desk.now += 4 * MINUTE
    said = acknowledged(desk, code, capsys)
    assert f"slack_send_message: fixture Receipt one (code {code}), asked 4 min ago" in said
    assert "unchanged" not in said and "live thread" not in said


def test_an_approval_after_fifteen_minutes_hands_back_the_exact_call_and_asks_for_the_live_thread(desk, capsys):
    text = 'Receipt "one"\n\nParagraph two: ünïcode'
    code = code_of(desk.send(text))
    call = {"tool": SLACK, "input": {"channel_id": "fixture", "message": text}, "cwd": ""}
    assert filed(code)["call"] == call
    desk.now += 2 * HOUR + 5 * MINUTE
    said = acknowledged(desk, code, capsys)
    assert "asked 2 h 5 min ago." in said and "Read the live thread first: if it moved since the ask, do not send" in said
    given = json.loads(said.split("Make this exact call, unchanged: ")[1].split("\n")[0])
    assert given == call
    assert guards.check(given["tool"], given["input"], {}, session=desk.session) is None


def test_a_late_approval_of_a_push_names_its_folder_and_no_thread(desk, repo, capsys):
    code = code_of(push(desk, repo))
    desk.now += HOUR
    said = acknowledged(desk, code, capsys)
    assert json.dumps(str(repo)) in said and PUSH in said and "live thread" not in said


def test_a_call_past_the_limit_is_kept_as_its_hash_and_size(desk, capsys):
    text = "word " * 2000
    code = code_of(desk.send(text))
    raw = json.dumps({"tool": SLACK, "input": {"channel_id": "fixture", "message": text}, "cwd": ""}, sort_keys=True).encode()
    assert filed(code)["call"] == {"tool": SLACK, "cwd": "", "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}
    desk.now += HOUR
    said = acknowledged(desk, code, capsys)
    assert "too large to keep" in said and hashlib.sha256(raw).hexdigest() in said and "word word" not in said.split("too large")[1]


@pytest.mark.parametrize("tool, given", [
    (CHROME, {"action": "type", "tabId": 1, "text": "s3cret-test-pass\n", "action_summary": "Sends the reply"}),
    ("mcp__computer-use__app_type", {"app": "Messages", "text": "s3cret-test-pass\n"})])
def test_the_words_a_step_types_are_never_kept(desk, capsys, tool, given):
    code = code_of(guards.check(tool, given, {}, session=desk.session))
    assert set(filed(code)["call"]) == {"tool", "cwd", "sha256", "size"} and "s3cret" not in approvals._request_file(code).read_text()
    desk.now += 14 * MINUTE
    desk.tell(code)
    desk.now += 5 * MINUTE  # told late, so answered late
    said = acknowledged(desk, code, capsys)
    assert "types words, which are never kept" in said and "s3cret" not in said


def test_a_call_a_shell_wrote_into_its_request_is_never_handed_back(desk, monkeypatch, capsys):
    monkeypatch.setattr(approvals, "IN_HOOK", False)
    code = code_of(desk.send())
    assert "call" not in filed(code)
    paths.write_json(approvals._request_file(code), {**filed(code), "call": {"tool": "Bash", "input": {"command": "planted"}, "cwd": ""}})
    monkeypatch.setattr(approvals, "IN_HOOK", True)
    desk.now += HOUR
    said = acknowledged(desk, code, capsys)
    assert "asked 1 h 0 min ago" in said and "planted" not in said


def test_the_kept_call_is_private_and_leaves_no_text_in_the_rows(desk):
    code = code_of(desk.send())
    assert approvals._request_file(code).parent.stat().st_mode & 0o077 == 0
    desk.prompt(f"approve {code}")
    assert "Receipt" not in json.dumps(rows())


# --- a time in a message's words, and keys pressed from the shell ---------------------------------------------------

@pytest.mark.parametrize("message, short", [("See you at 3 pm", True), ("See you at 15:30.", True), ("See you soon", False)])
def test_a_send_whose_words_name_a_time_waits_fifteen_minutes_with_the_calendar_rule_off(desk, message, short):
    code = code_of(desk.send(message))
    assert filed(code)["kind"] == "send" and approvals._ends(code, filed(code)) == desk.now + (15 * MINUTE if short else 24 * HOUR)
    desk.now += 5 * MINUTE
    desk.prompt(f"approve {code}")
    assert desk.send(message) is None


def test_a_timed_send_whose_calendar_was_read_is_marked_too(desk, monkeypatch):
    monkeypatch.setattr(guards, "_time_without_calendar", lambda *_: "")
    code = code_of(desk.send("See you at 3 pm"))
    assert filed(code)["kind"] == "send" and filed(code)["moment"] is True


KEYS = "osascript -e 'tell application \"System Events\" to keystroke return'"


@pytest.mark.parametrize("ask, subject", [
    (lambda desk: desk.send("See you at 3 pm"), {"tool": SLACK, "input": {"channel_id": "fixture", "message": "See you at 3 pm"}}),
    (lambda desk: guards.check("Bash", {"command": KEYS}, {}, cwd="/", session=desk.session), None)], ids=["a time", "keys"])
def test_a_grant_whose_ask_was_not_marked_lets_no_such_send_through(desk, monkeypatch, ask, subject):
    first = code_of(ask(desk))
    data = filed(first)
    entry = next(e for e in approvals._entries(data) if e["kind"] == "send")
    assert approvals._ends(first, data) == desk.now + 15 * MINUTE and entry["moment"] is True
    assert subject is None or entry["digest"] == approvals.digest("send", subject)
    planted = "9abcde"  # what a shell can write beside its state, with the mark left out
    paths.write_json(paths.requests() / f"{planted}.json", {"kind": "send", "digest": entry["digest"], "summary": "a note", "at": desk.now,
                                                            "session": desk.name, "by": "shell"})
    desk.now += 5 * HOUR
    desk.prompt(f"approve {planted}")
    assert len(list((paths.approvals() / "grants").glob("*.json"))) == 1
    assert ask(desk) is not None and not list((paths.approvals() / "grants").glob("*.json"))


def test_the_quoted_header_of_a_message_answered_names_no_time(desk):
    quoted = "Thanks.\n\nOn Tue, Dec 1, 2026 at 3:14 PM A Reader <reader@example.invalid> wrote:\n> Hello"
    assert guards.CLOCK.search(quoted) and not guards._names_a_time([quoted])


def test_the_note_on_a_code_whose_ask_changed_says_it_may_have_ended_so(desk, repo, capsys):
    old = code_of(push(desk, repo))
    commit(repo, "second")
    push(desk, repo)
    assert "ended when what it covers changed" in acknowledged(desk, old, capsys)
    assert hook.apply_effects(desk.session) == []
