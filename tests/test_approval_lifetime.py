"""An unchanged, reviewed action keeps the time it was shown. Run every decision against a disposable account."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from types import SimpleNamespace

import pytest

from synthesis import approvals, cli, guards, hook, paths


@pytest.fixture
def desk(tmp_path, monkeypatch):
    now = [time.time() - 3600]  # all simulated events precede the real filesystem cleanup clock
    monkeypatch.setattr(approvals, "time", SimpleNamespace(time=lambda: now[0]))
    record = paths.transcript_roots()["claude-code"] / "receipts.jsonl"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.touch()
    session = {"session_id": "receipt-desk", "transcript_path": str(record)}

    def review(name):
        return guards.check("mcp__stubslack__slack_send_message", {"channel_id": "fixture", "message": name},
                            {}, session=session)

    def message(text, when=None, deliver=True):
        stamp = datetime.fromtimestamp(now[0] if when is None else when, timezone.utc).isoformat()
        with record.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"type": "user", "timestamp": stamp, "sessionId": session["session_id"],
                                  "origin": {"kind": "human"}, "message": {"role": "user", "content": text}}) + "\n")
        if deliver:
            hook.user_prompt_submit({**session, "prompt": text})

    return now, session, review, message


def code(reason):
    return reason.split("the code ")[1][:6]


def test_identical_retry_keeps_first_preview_and_expiry(desk):
    now, _, review, _ = desk
    first = code(review("Receipt one"))
    initial = paths.read_json(approvals._request_file(first))["at"]
    now[0] += 600
    assert code(review("Receipt one")) == first
    assert paths.read_json(approvals._request_file(first))["at"] == initial
    now[0] = initial + 901
    assert code(review("Receipt one")) != first


def test_retry_shows_the_original_local_deadline_for_direct_and_grouped_calls(desk):
    now, session, review, _ = desk

    def deadline():
        return datetime.fromtimestamp(now[0] + 900).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")

    def together():
        return guards.check("Bash", {"command": "synthesis install /tmp/plugin; wrangler pages deploy dist"},
                            {}, session=session)

    original = deadline()
    first, grouped = review("Receipt one"), together()
    now[0] += 600
    assert "Reply by " + original in first and grouped.count("Reply by " + original) == 1
    assert review("Receipt one") == first and together() == grouped
    assert deadline() not in first and deadline() not in grouped
    now[0] += 301
    assert deadline() in review("Receipt one") and deadline() in together()


def test_an_on_time_submission_can_be_processed_after_the_reply_window(desk):
    now, _, review, message = desk
    first = code(review("Receipt one"))
    started = now[0]
    now[0] = started + 925
    message("approve " + first, when=started + 895)
    assert review("Receipt one") is None
    assert review("Receipt one") is not None


def test_a_late_hook_can_wait_for_an_on_time_record_without_spending_the_decision(desk):
    now, session, review, message = desk
    first = code(review("Receipt one"))
    submitted = now[0] + 895
    now[0] += 925
    hook.user_prompt_submit({**session, "prompt": "approve " + first})
    with pytest.raises(approvals.Unverified, match="request is preserved"):
        review("Receipt one")
    message("approve " + first, when=submitted, deliver=False)
    assert review("Receipt one") is None
    assert review("Receipt one") is not None


def test_late_reply_does_not_affect_the_timely_request_in_the_same_message(desk):
    now, _, review, message = desk
    expired = code(review("Receipt one"))
    now[0] += 120
    valid = code(review("Receipt two"))
    now[0] += 790
    message("approve " + expired + " " + valid)
    assert review("Receipt one") is not None
    assert review("Receipt two") is None


def test_execution_deadline_comes_from_submission_even_after_a_processing_delay(desk):
    now, _, review, message = desk
    first = code(review("Receipt one"))
    started = now[0]
    now[0] = started + 930
    message("approve " + first, when=started + 700)
    now[0] = started + 1601
    assert review("Receipt one") is not None


def test_a_withdrawn_approval_cannot_start_a_write(desk):
    now, _, review, message = desk
    first = code(review("Receipt one"))
    now[0] += 1
    message("approve " + first)
    now[0] += 1
    message("withdraw " + first)
    assert review("Receipt one") is not None


def test_a_different_chat_cannot_answer_or_discard_the_original_request(desk):
    now, session, review, message = desk
    first = code(review("Receipt one"))
    now[0] += 1
    other = dict(session, session_id="second-desk")
    hook.user_prompt_submit({**other, "prompt": "approve " + first})
    assert first in approvals.pending()
    message("approve " + first)
    assert guards.check("mcp__stubslack__slack_send_message", {"channel_id": "fixture", "message": "Receipt one"},
                        {}, session=other) is not None
    assert review("Receipt one") is None


def test_repeating_an_answer_cannot_extend_its_start_window(desk):
    now, _, review, message = desk
    first = code(review("Receipt one"))
    now[0] += 1
    message("approve " + first)
    now[0] += 800
    message("approve " + first)
    now[0] += 101
    assert review("Receipt one") is not None


def test_delayed_bootstrap_command_can_spend_once_across_two_workers(desk):
    now, session, _, message = desk
    action = {"package": "fixture"}
    with approvals.issuing(session):
        first = approvals.request("install", action, "Install the fixture")
    now[0] += 899
    message("approve " + first, deliver=False)
    now[0] += 10
    both = Barrier(2)

    def start():
        both.wait(timeout=5)
        return approvals.answered("install", action, session)

    with ThreadPoolExecutor(max_workers=2) as workers:
        attempts = [workers.submit(start) for _ in range(2)]
        assert sorted(attempt.result(timeout=10) for attempt in attempts) == [False, True]
    assert not approvals.answered("install", action, session)


def test_status_shows_only_this_chats_decision_and_withdrawal_survives_a_replayed_answer(desk, capsys):
    now, session, review, message = desk
    first = code(review("Receipt one"))
    other = {**session, "session_id": "second-desk"}
    second = code(guards.check("mcp__stubslack__slack_send_message", {"channel_id": "fixture", "message": "Receipt one"}, {}, session=other))
    assert second != first
    assert [(c, s) for c, s, _, _ in approvals.outstanding(session)] == [(first, "Reply by")]
    now[0] += 1
    message("approve " + first)
    [(c, state, deadline, summary)] = approvals.outstanding(session)
    assert c == first and state == "Approved · start by" and "Receipt one" in summary
    assert abs(deadline - now[0] - approvals.TTL_SECONDS) < 0.001
    capsys.readouterr()
    assert cli.cmd_approvals(SimpleNamespace(session=session["session_id"])) == 0
    report = capsys.readouterr().out
    assert first in report and second not in report and "Approved · start by" in report and "provider receipt" in report
    message("withdraw " + first)
    message("approve " + first)
    assert approvals.outstanding(session) == [(first, "Withdrawn before dispatch", None, "")]
    assert [(c, s) for c, s, _, _ in approvals.outstanding(other)] == [(second, "Reply by")]
    assert code(review("Receipt one")) != first
