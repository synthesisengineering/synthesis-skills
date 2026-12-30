"""One decision per action. Only disposable hooks and synthetic providers are used here."""

import json
import re
import shlex
import time

import pytest

from synthesis import approvals, board, cli, decisions, guards, hook, paths, reply_check, sends

TOOL = "mcp__codex_app__send_message_to_thread"
GIVEN = {"threadId": "sibling", "hostId": "peer", "prompt": "Check the three fixtures."}
NOTE = {"tool": TOOL, "input": GIVEN, "recommend": "approve", "why": "the other chat can verify its copy.",
        "if_approved": "the peer receives one check request.", "if_rejected": "the check stays local."}


def prepare(tmp_path, session, data=NOTE):
    source = tmp_path / "draft.json"
    source.write_text(json.dumps(data))
    return decisions.prepare(source, session)


def shown(line, session, **kwargs):
    return guards.check("Bash", {"command": line}, {}, session=session, **kwargs)


def code(reason):
    return re.search(r"the code (\d[0-9a-f]{5})\b", reason)[1]


def test_only_the_hook_can_preview_and_a_single_answer_covers_the_identical_message(
        tmp_path, compiled_runtime, principal, sender_session, capsys, monkeypatch):
    file = tmp_path / "input.json"
    file.write_text(json.dumps(NOTE))
    command = shlex.join([str(paths.home() / "bin/synthesis"), "approvals", "prepare", str(file)])
    assert shown(command, sender_session) is None
    with monkeypatch.context() as shell:
        shell.setattr(approvals, "IN_HOOK", False)
        assert cli._main(["approvals", "prepare", str(file)]) == 0
        line = capsys.readouterr().out.strip()
        assert cli._main(shlex.split(line)[1:]) == 1
        assert "Nothing ran" in capsys.readouterr().err
        assert "could not be verified" in shown(line, sender_session)
    assert not approvals.pending()
    first = shown(line, sender_session)
    assert first.startswith("Preview only") and "reject" in first and first.count("Reply by") == 1
    assert all(NOTE[key] in first for key in ("why", "if_approved", "if_rejected"))
    assert json.loads(first.splitlines()[5]) == GIVEN and "I recommend approving because" in first
    original = approvals.reply_deadline(code(first), "S-principal")
    assert original in first and not (paths.approvals() / "sends").exists()
    assert shown(line, sender_session) == first
    assert approvals.pending() == [code(first)]
    assert not principal(first, "yes")
    assert principal(first)
    assert "already exists" in shown(line, sender_session)
    assert guards.check(TOOL, dict(GIVEN, hostId="another"), {}, session=sender_session)
    assert guards.check(TOOL, dict(GIVEN, prompt="Something else."), {}, session=sender_session)
    assert guards.check(TOOL, GIVEN, {}, session=sender_session) is None
    assert guards.check(TOOL, GIVEN, {}, session=sender_session)


def test_system_command_has_one_decision_for_all_checks_and_decline_cancels_every_part(
        tmp_path, compiled_runtime, sender_session, principal):
    given = {"cmd": "synthesis install /tmp/plugin; wrangler pages deploy dist"}
    line = prepare(tmp_path, sender_session, dict(NOTE, tool="exec_command", input=given, recommend="reject",
                   why="deployment would publish an unverified build.", if_approved="the build goes live.",
                   if_rejected="the tested build stays live."))
    first = shown(line, sender_session)
    assert "I recommend rejecting because" in first and given["cmd"] in first
    key = code(first)
    assert paths.read_json(approvals._request_file(key))["also"]
    assert code(guards.check("exec_command", given, {}, session=sender_session)) == key
    hook.user_prompt_submit({**sender_session, "prompt": "**" + chr(96) + f"reject {key}" + chr(96) + "**"})
    assert approvals.outstanding(sender_session) == [(key, "Rejected before dispatch", None, "")]
    assert not principal(first)
    assert code(guards.check("exec_command", given, {}, session=sender_session)) != key


def test_permission_and_interpreter_preview_is_one_write_decision_and_tracks_identity(
        tmp_path, compiled_runtime, sender_session, principal):
    import os
    import sys

    folder = tmp_path / "project"
    folder.mkdir()
    alias = folder / "python3"
    alias.symlink_to(os.path.realpath(sys.executable))
    name = shlex.quote(str(alias))
    given = {"cmd": f"chmod +x {name} && {name} -c 'print(1)'"}
    data = dict(NOTE, tool="exec_command", input=given, recommend="reject",
                why="the interpreter's permissions would change before starting it.",
                if_approved="the command can change the mode and start the interpreter.",
                if_rejected="the interpreter's permissions stay as they are.")
    line = prepare(tmp_path, sender_session, data)
    first = shown(line, sender_session)
    assert first.count("Reply by") == 1 and "cannot verify the code that will run" in first, first
    assert "If it only reads" not in first and "If you reject" in first and "I recommend rejecting" in first
    assert principal(first)
    assert guards.check("exec_command", given, {}, session=sender_session) is None
    second = shown(prepare(tmp_path, sender_session, data), sender_session)
    assert code(second) != code(first) and principal(second)
    replacement = folder / "changed"
    replacement.write_bytes(b"\x7fELF" + bytes(60))
    alias.rename(folder / "before")
    alias.symlink_to(replacement)
    later = guards.check("exec_command", given, {}, session=sender_session)
    assert later and code(later) != code(second)


def test_foreign_chat_wrong_folder_expiry_and_tampering_cannot_issue_a_code(
        tmp_path, compiled_runtime, sender_session, monkeypatch):
    line = prepare(tmp_path, sender_session)
    assert "could not be verified" in shown(line, {"session_id": "another"})
    assert "original working directory" in shown(line, sender_session, cwd=str(tmp_path))
    ref = shlex.split(line)[-1]
    with pytest.raises(ValueError):
        sends.review_proposal(ref, "S-principal")
    file = paths.requests() / (ref + ".send-draft")
    assert file.stat().st_mode & 0o077 == 0
    saved = file.read_bytes()
    file.write_bytes(saved.replace(b"sibling", b"stranger"))
    assert "could not be verified" in shown(line, sender_session)
    file.write_bytes(saved)
    later = time.time() + approvals.START_SECONDS + 2
    monkeypatch.setattr(approvals.time, "time", lambda: later)
    assert "could not be verified" in shown(line, sender_session)
    assert not approvals.pending()


@pytest.mark.parametrize("key", sorted(decisions.FIELDS))
def test_the_action_recommendation_reason_and_both_outcomes_are_required(tmp_path, sender_session, key):
    with pytest.raises(ValueError):
        prepare(tmp_path, sender_session, {k: v for k, v in NOTE.items() if k != key})
    with pytest.raises(ValueError):
        prepare(tmp_path, sender_session, dict(NOTE, if_rejected=NOTE["if_approved"]))
    assert not approvals.pending()


def test_a_hard_hold_and_a_read_create_no_pending_approval(tmp_path, compiled_runtime, sender_session):
    for cmd, fragment in [("pwd", "No Synthesis code required"),
                          ("rm -rf ~", "Resolve the hold")]:
        line = prepare(tmp_path, sender_session, dict(NOTE, tool="Bash", input={"command": cmd}))
        assert fragment in shown(line, sender_session)
    assert not approvals.pending()


@pytest.mark.parametrize("tool", ["request_user_input_async", "request_user_input", "AskUserQuestion"])
def test_the_first_question_includes_the_decision_and_both_outcomes(tool, sender_session):
    def ask(title, choices=None):
        item = {"question" if tool == "AskUserQuestion" else "title": title, "options": choices or []}
        return guards.check(tool, {"questions": [item]}, {}, session=sender_session)
    assert "Ask once" in ask("May I send this message to the other chat?", ["Yes", "No"])
    assert ask("May I install the reviewed update?") is None  # it went back once: asked again after the same prompt, it is asked
    assert ask("Which account should I select?", ["Work", "Personal"]) is None
    reason = guards.check(TOOL, GIVEN, {}, session=sender_session)
    key = code(reason)
    decision = f"Type approve {key} or reject {key}. "
    advice = "I recommend approving because the peer can verify its copy. "
    yes, no = "If you approve, the peer receives one request. ", "If you reject, the check stays local."
    for part in (advice, yes, no):
        assert ask(decision + (advice + yes + no).replace(part, ""))
    all_text = decision + advice + yes + no
    assert ask(all_text) is None
    assert ask(all_text, ["Yes", "No"])
    assert ask(all_text.replace("reject " + key, "reject 9ccccc"))
    assert ask("May I install the reviewed update? No Synthesis code required. " + advice + yes + no) is None
    assert approvals.pending() == [key]
    assert decisions.problem(all_text, {"session_id": "another"})
    hook.user_prompt_submit({**sender_session, "prompt": f"reject {key}"})
    assert ask(all_text)


@pytest.mark.parametrize("phrase", [
    "Reply **send the assessment** to deliver the exact text below, or **hold the assessment** to keep it private.",
    "Please reply with “post the report” or “hold the report”.",
    "Type ‘install the update’ to continue or ‘skip it’ to leave this device alone.",
    "Respond with `publish the build` or `cancel`.",
    "Say yes to send this to the other chat.",
])
def test_action_phrases_cannot_substitute_for_the_decision(phrase, sender_session):
    for text in (phrase, "I recommend approving because the copy is ready. "
                 "If you approve, it goes out. If you reject, it stays here. " + phrase):
        assert "Ask once" in decisions.problem(text, sender_session)
        assert "Ask once" in guards.check("request_user_input_async", {"questions": [{"title": text}]},
                                          {}, session=sender_session)
    assert not approvals.pending()


ASKS_LEAVE = """
Should I also fix the footer?
The page is ready. May I run the read-only check once more?
Want me to keep going with step 3?
Shall I tidy the notes of the two tests?
Both halves are in place: want me to join them?
Do you want me to write the exact list next?
Would you like me to rename the two files?
Do you approve merging the branch into the private main?
Is it OK if I restart the test server?
The list is ready. OK to proceed?
Do I have your go-ahead to start the rehearsal?
Say go and I'll start the second half.
Both parts are written. **Shall I archive the old notes?**
The tests pass. Can I merge it now, or wait?
If the tests pass, should I merge it?
May I [copy the patch](/a/patch.diff) to the other Mac? No Synthesis code required. I recommend approving because it is tested. If you approve, it is copied. If you reject, it stays here.
"""
ASKS_AS_IT_SHOULD = """
Should I publish 1.4.0 once its checks pass? Type `approve 1.4.0`.
Do you approve the move? Type approve B7 when you have read it.
Should I use the blue one or the green one?
Which account should I select?
What should I call the new folder, and when should I start?
Is there anything you want me to change in it?
What do you want me to look at first?
Can you click Allow in the window that just opened?
Can I assume the meeting is still at 3?
Should I expect a second invoice?
Should I delete the old backups?
Want me to buy the yearly plan for $49?
May I post this reply under your name?
Shall I create the store entry under your company's developer account?
May I sign the app for your phone with your existing developer team?
Should I publish the three notes?
Do you approve or reject the TestFlight upload?
May I try the repair once more when you're at the other Mac?
Shall I write the list to your contacts?
Shall I write the changes for these four people?
If you say yes to both lists, I'll make a backup and then write 110 notes.
The build passed, and I'll say so when it's done.
If it asks whether you trust the folder, say yes.
Say done once you have signed in, and I'll read the page.
The note says “Should I call you?” and nobody answered it.
> May I come by at three?
Can we tell which readers it helped?
The page tells a reader how I should be reached.
"""


@pytest.mark.parametrize("text", ASKS_LEAVE.strip().splitlines())
def test_a_question_that_asks_leave_with_no_approval_to_type_goes_back_once(text, sender_session, capsys):
    """The chats asked for a yes they recommended themselves, with no code in it, and stood still until it came."""
    board.touch("S-principal", harness="codex")

    def card():
        return guards.check("request_user_input_async", {"questions": [{"title": text, "options": ["Do it once", "Hold it here"]}]}, {}, session=sender_session)
    first = card()
    assert "If you recommend it, do it now and say so in one line" in first and first.endswith("and then say which it is.")
    assert card() is None  # asked again, it passes,
    hook.stop({**sender_session, "last_assistant_message": text})  # in the reply of the same turn too
    assert "do it now" not in capsys.readouterr().out
    hook.user_prompt_submit({**sender_session, "prompt": "go on with the list"})
    capsys.readouterr()
    hook.stop({**sender_session, "last_assistant_message": text})  # and after the next prompt it goes back once more
    assert "do it now and say so in one line" in json.loads(capsys.readouterr().out)["reason"]
    hook.stop({**sender_session, "last_assistant_message": text, "stop_hook_active": True})
    assert not capsys.readouterr().out


@pytest.mark.parametrize("text", ASKS_AS_IT_SHOULD.strip().splitlines())
def test_a_question_that_is_theirs_to_answer_passes_the_first_time(text, sender_session):
    assert not decisions.reply_leave(text, sender_session)
    assert text[0] == ">" or "“" in text or not decisions.leave(text, sender_session, text)


def test_what_a_reply_shows_of_a_draft_or_a_program_asks_nothing(sender_session):
    for reply in ("The draft:\n\nBEGIN\nShall I come by at three?\nEND", "```text\nMay I go on?\n```\nThat is what it prints."):
        assert not decisions.reply_leave(reply, sender_session)
    assert decisions.reply_leave("The draft:\n\nBEGIN\nSee you at three.\nEND\n\nShall I shorten it?", sender_session)


def test_a_question_that_asks_leave_costs_nothing_where_its_answer_cannot_be_kept(sender_session, monkeypatch):
    question = "Should I also fix the footer?"
    with monkeypatch.context() as nameless:
        nameless.setattr(paths, "session_id", lambda payload=None: "")
        assert not decisions.leave(question, {})
    monkeypatch.setattr(paths, "write_json", lambda *given, **named: 1 / 0)
    assert not decisions.leave(question, sender_session) and not reply_check.check({**sender_session, "last_assistant_message": question}, {})


def test_a_guarded_action_asked_for_in_plain_words_is_told_of_its_code(sender_session):
    said = decisions.leave("May I send this note to the other chat?", sender_session)
    assert "For what the guard holds: " + decisions.GUIDE in said
    assert not decisions.problem("May I send this note to the other chat?", sender_session)  # once after each prompt
    assert decisions.GUIDE in decisions.problem("May I send this note to the other chat?", {"session_id": "third"})
    assert not decisions.problem("Should I share the summary with the whole team or only with Dana?", {"session_id": "fourth"})  # theirs to choose
    assert decisions.GUIDE not in decisions.leave("May I rename it?", {"session_id": "another"})


def test_choices_about_the_work_do_not_request_action_authority(sender_session):
    for choices in (["Send it", "Hold it"], [{"label": "Deploy", "description": "This version"}, {"label": "Skip"}]):
        assert "Ask once" in decisions.problem("Which option?", sender_session, choices)
        assert "both outcomes" in decisions.problem("No Synthesis code required.", sender_session, choices)
    for text in ("Reply with the date or time of the meeting.",
                 "The team can send the assessment or hold the assessment.",
                 "Which version should we check first, draft or final?",
                 "The build passed. Please review the results.",
                 "This command prints the word install or update."):
        assert not decisions.problem(text, sender_session)


@pytest.mark.parametrize("message", [
    "May I send the message as written?",
    "Reply with “send the assessment” to deliver it or “hold the assessment” to keep it private.",
    "Type ‘install the update’ to continue or ‘skip it’ to leave this device alone.",
])
def test_stop_catches_an_ordinary_preliminary_question_once(sender_session, capsys, message):
    payload = {**sender_session, "last_assistant_message": message}
    hook.stop(payload)
    assert "Ask once" in json.loads(capsys.readouterr().out)["reason"]
    hook.stop({**payload, "stop_hook_active": True})
    assert not capsys.readouterr().out


def test_stop_does_not_treat_a_quoted_example_as_a_decision(sender_session, capsys):
    for example in ("Example from the earlier turn, “May I send the message?”",
                    "The instruction was “Type ‘install the update’ to continue.”",
                    "The options were ‘send the assessment’ and ‘hold the assessment’."):
        hook.stop({**sender_session, "last_assistant_message": example})
        assert not capsys.readouterr().out


def test_a_real_hook_returns_a_denial_with_a_preview_and_never_grants_it(
        compiled_runtime, tmp_path, sender_session, capsys):
    line = prepare(tmp_path, sender_session)
    hook.pre_tool_use({**sender_session, "tool_name": "Bash", "tool_input": {"command": line}})
    result = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert result["permissionDecision"] == "deny"
    text = result["permissionDecisionReason"]
    assert "Preview only" in text and text.count("Reply by") == 1 and "Check the three fixtures." in text
    assert not approvals.typed_codes(text) and approvals.pending() == [code(text)]
    assert approvals.withdraw_from_prompt(text, "", "S-principal", "", False) == []
    assert code(guards.check(TOOL, GIVEN, {}, session=sender_session)) == code(text)


def test_prepare_rejects_duplicate_fields_without_filing(tmp_path, sender_session):
    file = tmp_path / "duplicate.json"
    file.write_text('{"tool":"Bash",' + json.dumps(NOTE)[1:])
    with pytest.raises(ValueError, match="duplicate"):
        decisions.prepare(file, sender_session)
    assert not approvals.pending()


@pytest.mark.parametrize("prompt", ["don't reject {}", "reject {}?", "she said reject {}", "> reject {}",
                                    "reject {} and approve something", "reject {} unless I reply"])
def test_an_ambiguous_rejection_cancels_nothing(prompt, sender_session):
    key = code(guards.check(TOOL, GIVEN, {}, session=sender_session))
    hook.user_prompt_submit({**sender_session, "prompt": prompt.format(key)})
    hook.user_prompt_submit({"session_id": "other", "prompt": f"reject {key}"})
    assert approvals.pending() == [key]


def test_both_choices_must_cover_every_current_code(sender_session):
    first, second = (code(guards.check(TOOL, dict(GIVEN, prompt=text), {}, session=sender_session))
                     for text in ("Prepare the change.", "Open the review."))
    def check(yes, no):
        return decisions.reply_problem(
            f"Type `approve {yes}` or `reject {no}`. I recommend approving because both are ready. "
            "If you approve, both proceed. If you reject, both stay local.", sender_session)
    pair = f"{first} {second}"
    assert not check(pair, pair)
    assert check(pair, first) and check(first, pair)
    assert check(pair, pair + " 9abcde")
    hook.user_prompt_submit({**sender_session, "prompt": f"reject {second}"})
    assert check(pair, pair)


@pytest.mark.parametrize("separator", [" ", ", ", " and "])
def test_one_refusal_covers_the_pending_step_and_unused_grant_only(sender_session, principal, separator):
    requests = [guards.check(TOOL, dict(GIVEN, prompt=text), {}, session=sender_session)
                for text in ("Prepare the change.", "Open the review.", "Unrelated.")]
    first, second, keep = map(code, requests)
    assert principal(requests[0])
    pair = first + separator + second
    for text in (f"> reject {pair}", f"reject {pair}?", f"reject {pair} unless ready",
                 f"reject {pair} bad-code", f"reject {first}\n{second}"):
        assert approvals.withdraw_from_prompt(text, "", "S-principal", "", False) == []
    prompt = f"**`reject {pair} {first.upper()}`**"
    assert not approvals.typed_codes(prompt)
    result = approvals.withdraw_from_prompt(prompt, "", "S-principal", "", False)
    assert len(result) == 2 and all(f"Rejected {key} before dispatch" in msg for key, msg in zip((first, second), result))
    assert approvals.pending() == [keep]
    assert guards.check(TOOL, dict(GIVEN, prompt="Prepare the change."), {}, session=sender_session)
    assert not principal(requests[1])


def test_a_refusal_cannot_undo_dispatch_or_cancel_another_chats_step(sender_session, principal):
    sent = guards.check(TOOL, GIVEN, {}, session=sender_session)
    assert principal(sent) and guards.check(TOOL, GIVEN, {}, session=sender_session) is None
    here = code(guards.check(TOOL, dict(GIVEN, prompt="Next step."), {}, session=sender_session))
    there = code(guards.check(TOOL, dict(GIVEN, prompt="Other chat."), {}, session={"session_id": "other"}))
    group = f"reject {code(sent)} {there} {here}"
    notes = approvals.withdraw_from_prompt(group, "", sender_session["session_id"], "", False)
    assert len(notes) == 3 and all("Check the provider receipt" in msg for msg in notes[:2])
    assert f"Rejected {here} before dispatch" in notes[2]
    assert approvals.pending() == [there]
    assert "already recorded" in approvals.withdraw_from_prompt(group, "", sender_session["session_id"], "", False)[2]


def test_an_unused_grant_can_be_rejected_before_execution(sender_session, principal):
    first = guards.check(TOOL, GIVEN, {}, session=sender_session)
    assert principal(first)
    hook.user_prompt_submit({**sender_session, "prompt": f"reject {code(first)}"})
    assert guards.check(TOOL, GIVEN, {}, session=sender_session)
    assert not (paths.approvals() / "sends").exists()


def test_a_preview_in_codex_asks_for_nothing_the_call_itself_never_waits_for(tmp_path, compiled_runtime, monkeypatch):
    """Codex hands this hook a shell call's command and folder alone, never what the call says of its sandbox, so the call
    itself never waits for leaving it: a preview that asked for that code cost the principal 64 of them in two days."""
    record = tmp_path / "rollout-chat.jsonl"
    record.write_text("")
    session = {"session_id": "S-codex", "transcript_path": str(record)}
    asked = {"cmd": "gh run rerun 7 --failed", "workdir": str(tmp_path), "sandbox_permissions": "require_escalated",
             "justification": "May I start the failed jobs again?", "prefix_rule": ["gh", "run"], "shell": "/bin/zsh"}
    assert "No Synthesis code required" in shown(prepare(tmp_path, session, dict(NOTE, tool="exec_command", input=asked)), session)
    assert not approvals.pending()
    assert guards.check("Bash", {"command": asked["cmd"]}, {}, str(tmp_path), session) is None  # what Codex hands over
    deploy = dict(asked, cmd="npx wrangler deploy")  # one that waits by a rule of its own still does
    line = prepare(tmp_path, session, dict(NOTE, tool="exec_command", input=deploy))
    said = shown(line, session)
    assert said.startswith("Preview only") and "outside the harness's sandbox" not in said, said
    assert json.loads(said.splitlines()[5]) == deploy  # the whole call is shown
    assert code(guards.check("Bash", {"command": deploy["cmd"]}, {}, str(tmp_path), session)) == code(said)
    assert "Withdrawn" in shown(line.replace("approvals review", "approvals withdraw"), session) and not approvals.pending()
    claude = {"session_id": "S-claude", "transcript_path": str(tmp_path / "chat.jsonl")}  # Claude Code hands the whole call over
    (tmp_path / "chat.jsonl").write_text("{}\n")
    given = {"command": asked["cmd"], "dangerouslyDisableSandbox": True}
    said = shown(prepare(tmp_path, claude, dict(NOTE, tool="Bash", input=given)), claude)
    assert guards.check("Bash", given, {}, session=claude) in said and "tried there" in said and not approvals.pending()


@pytest.mark.parametrize("key", ["input", "code"])
def test_a_preview_of_codexs_code_mode_is_judged_by_its_text_too(tmp_path, compiled_runtime, monkeypatch, key):
    """A preview that says no code is required, where the guard holds the same call, would send a chat to run it."""
    monkeypatch.chdir(tmp_path)  # both are judged in the chat's folder, whose commit a deploy's approval binds where it is a checkout
    record = tmp_path / "rollout-chat.jsonl"
    record.write_text("")
    session, given = {"session_id": "S-codex", "transcript_path": str(record)}, {key: "npx wrangler deploy"}
    said = shown(prepare(tmp_path, session, dict(NOTE, tool="exec", input=given)), session)
    assert "No Synthesis code required" not in said and code(guards.check("exec", given, {}, str(tmp_path), session)) == code(said)


def test_settings_review_covers_the_actual_change_and_invalidates_if_either_file_changes(
        tmp_path, compiled_runtime, principal, sender_session):
    file = tmp_path / "settings.json"
    file.write_text('{"reply_file_links": true}')
    old = paths.config()
    given = {"cmd": f"{paths.home() / 'bin/synthesis'} config apply {file}", "sandbox_permissions": "require_escalated"}
    line = prepare(tmp_path, sender_session, dict(NOTE, tool="exec_command", input=given, why="links should open.",
                   if_approved="the guard checks file links.", if_rejected="link checking stays off."))
    result = shown(line, sender_session)
    assert "reply_file_links" in result and paths.config() == old
    assert principal(result)
    assert guards.check("exec_command", given, {}, session=sender_session) is None
    change = cli.config_change(str(file))["subject"]
    assert approvals.granted("config", change, sender_session)
    file.write_text('{"reply_file_links": false}')
    assert not approvals.granted("config", cli.config_change(str(file))["subject"], sender_session)
    assert guards.check("exec_command", given, {}, session=sender_session)
    assert paths.config() == old


def test_browser_and_native_plugin_change_are_previews_only(tmp_path, sender_session, compiled_runtime):
    steps = [{"name": "navigate", "input": {"url": "https://example.com/review", "tabId": 7}},
             {"name": "form_input", "input": {"ref": "box", "tabId": 7, "value": "Reviewed."}},
             {"name": "computer", "input": {"action": "left_click", "ref": "post", "tabId": 7,
                                            "action_summary": "Presses the Post review button"}}]
    inputs = [("mcp__claude-in-chrome__browser_batch", {"actions": steps}),
              ("plugin_manager", {"action": "disable", "target": "example"})]
    for tool, given in inputs:
        line = prepare(tmp_path, sender_session, dict(NOTE, tool=tool, input=given))
        result = shown(line, sender_session)
        assert result.startswith("Preview only") and code(result) in approvals.pending(), (tool, result)
        assert code(guards.check(tool, given, {}, session=sender_session)) == code(result)
    assert not (paths.approvals() / "sends").exists()
