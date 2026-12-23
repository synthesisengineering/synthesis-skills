"""How long an ask waits for its answer, how long an approval waits for its action, and the rows each leaves. An ordinary
ask waits a day; one tied to the moment waits 15 minutes from its telling; an approved action starts within 15 minutes.
Every chat and message here is invented."""

import json
import os
import time
from datetime import datetime, timezone

import pytest

from synthesis import approvals, cli, guards, hook, paths

MINUTE, HOUR = 60, 3600
SLACK = "mcp__stubslack__slack_send_message"
CHROME = "mcp__claude-in-chrome__computer"
CLICK = {"action": "left_click", "tabId": 1, "coordinate": [5, 5], "action_summary": "Sends the reply"}


class Desk:
    """One Claude Code chat, its record and a clock every part of synthesis reads."""

    def __init__(self, monkeypatch, name="asker"):
        self.now, self.name = time.time(), name
        monkeypatch.setattr(time, "time", lambda: self.now)
        write = paths.write_json

        def stamped(path, data, **how):  # a record written now is as old as this clock says, whatever the disk's says
            write(path, data, **how)
            os.utime(path, (self.now, self.now))
        monkeypatch.setattr(paths, "write_json", stamped)
        self.record = paths.transcript_roots()["claude-code"] / f"{name}.jsonl"
        self.record.parent.mkdir(parents=True, exist_ok=True)
        self.record.touch()
        self.session = {"session_id": name, "transcript_path": str(self.record)}
        self.prompt("begin", recorded=False)

    def line(self, line, when=None):
        stamp = datetime.fromtimestamp(self.now if when is None else when, timezone.utc).isoformat()
        with self.record.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"timestamp": stamp, **line}) + "\n")

    def tell(self, code, when=None):
        self.line({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": f"This waits for you. Please type approve {code}."}]}}, when)

    def prompt(self, text, recorded=True, when=None):
        if recorded:
            self.line({"type": "user", "sessionId": self.name, "origin": {"kind": "human"},
                       "message": {"role": "user", "content": text}}, when)
        hook.user_prompt_submit({**self.session, "prompt": text})

    def send(self, message="Receipt one"):
        return guards.check(SLACK, {"channel_id": "fixture", "message": message}, {}, session=self.session)

    def click(self):
        return guards.check(CHROME, CLICK, {}, session=self.session)


@pytest.fixture
def desk(monkeypatch):
    return Desk(monkeypatch)


def code_of(reason):
    assert reason and "the code " in reason, reason
    return reason.split("the code ")[1][:6]


def filed(code):
    return paths.read_json(approvals._request_file(code))


def rows(*states):
    path = paths.approvals() / "outcomes.jsonl"
    found = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    return [row for row in found if not states or row["outcome"] in states]


# --- an ordinary ask waits a day ------------------------------------------------------------------------------------

@pytest.mark.parametrize("waited", [16 * MINUTE, 23 * HOUR])
def test_an_ordinary_ask_is_granted_all_day_and_lets_one_call_through(desk, waited):
    code = code_of(desk.send())
    desk.tell(code)
    desk.now += waited
    desk.prompt(f"approve {code}")
    assert desk.send("Receipt two") is not None  # the exact action alone
    assert desk.send() is None
    assert desk.send() is not None  # spent once


def test_an_ordinary_ask_answered_after_a_day_is_not_granted(desk, capsys):
    code = code_of(desk.send())
    desk.tell(code)
    desk.now += 24 * HOUR + 1
    capsys.readouterr()
    desk.prompt(f"approve {code}")
    assert "Approved by the principal" not in capsys.readouterr().out
    assert code_of(desk.send()) != code


@pytest.mark.parametrize("delivered, counts", [(14 * MINUTE, True), (16 * MINUTE, False)])
def test_the_grace_for_a_reply_typed_in_time_stays_fifteen_minutes(desk, delivered, counts):
    code = code_of(desk.send())
    end = desk.now + approvals.REPLY_SECONDS
    desk.now = end + delivered
    desk.prompt(f"approve {code}", when=end - 30)
    assert (desk.send() is None) is counts


def test_the_same_call_keeps_its_code_and_its_deadline_all_day_and_gets_a_new_one_after(desk):
    first = desk.send()
    code, by = code_of(first), datetime.fromtimestamp(desk.now + 24 * HOUR).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    assert f"Reply by {by}" in first
    desk.now += 23 * HOUR
    assert desk.send() == first and approvals.reply_deadline(code, desk.name) == by
    assert [(c, state) for c, state, *_ in approvals.outstanding(desk.session)] == [(code, "Reply by")]
    desk.now += HOUR + 1
    assert approvals.reply_deadline(code, desk.name) == "" and code_of(desk.send()) != code


def test_a_request_and_the_mark_of_an_answered_one_outlive_later_holds_until_the_day_is_over(desk):
    waits, spent = code_of(desk.send()), code_of(desk.send("Receipt two"))
    desk.now += 1
    desk.prompt(f"reject {spent}")
    desk.now += 23 * HOUR
    desk.send("Receipt three")  # each hold clears what has ended
    assert waits in approvals.pending() and (paths.approvals() / "answered" / f"{spent}.json").exists()
    desk.now += 2 * HOUR
    desk.send("Receipt four")
    assert waits not in approvals.pending() and not (paths.approvals() / "answered" / f"{spent}.json").exists()


# --- the start window -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("answered_after", [MINUTE, 23 * HOUR + 55 * MINUTE])
@pytest.mark.parametrize("started_after, runs", [(14 * MINUTE, True), (16 * MINUTE, False)])
def test_an_approved_action_starts_within_fifteen_minutes_of_the_typing(desk, answered_after, started_after, runs):
    code = code_of(desk.send())
    desk.now += answered_after
    desk.prompt(f"approve {code}")
    desk.now += started_after
    assert (desk.send() is None) is runs


def test_a_standing_approval_is_read_for_fifteen_minutes(desk):
    with approvals.issuing(desk.session):
        code = approvals.request("sessions-lost", "claude-code S9", "accept one as lost")
    desk.now += 5 * HOUR
    desk.prompt(f"approve {code}")
    assert approvals.granted("sessions-lost", "claude-code S9", desk.session)
    desk.now += 16 * MINUTE
    assert not approvals.granted("sessions-lost", "claude-code S9", desk.session)


def test_a_command_that_reads_his_prompt_itself_keeps_both_windows(desk):
    """`answered`, where no prompt hook runs: a code typed hours after the filing counts for 15 minutes; past them the
    ask ends, so the retry gets a code that can count instead of one whose first typing is too old for the rest of its day."""
    def ask():
        with approvals.issuing(desk.session):
            return approvals.request("install", {"step": "x"}, "install x")

    def type_it(code):
        desk.line({"type": "user", "sessionId": desk.name, "origin": {"kind": "human"},
                   "message": {"role": "user", "content": f"approve {code}"}})
    code = ask()
    desk.now += 5 * HOUR
    type_it(code)
    desk.now += 16 * MINUTE
    assert not approvals.answered("install", {"step": "x"}, desk.session)
    fresh = ask()
    assert fresh != code
    desk.now += 5 * HOUR
    type_it(fresh)
    desk.now += MINUTE
    assert approvals.answered("install", {"step": "x"}, desk.session)
    assert not approvals.answered("install", {"step": "x"}, desk.session)
    assert [row["outcome"] for row in rows("granted", "used")] == ["granted", "granted", "used"]


# --- an ask tied to the moment --------------------------------------------------------------------------------------

@pytest.mark.parametrize("told_after, answered_after, counts", [
    (0, 14 * MINUTE, True), (0, 16 * MINUTE, False),
    (10 * MINUTE, 14 * MINUTE, True), (10 * MINUTE, 16 * MINUTE, False),  # counted from the telling
    (16 * MINUTE, MINUTE, False),  # told too late to count
])
def test_a_browser_step_waits_fifteen_minutes_from_its_telling(desk, told_after, answered_after, counts):
    code = code_of(desk.click())
    desk.now += told_after
    desk.tell(code)
    desk.now += answered_after
    desk.prompt(f"approve {code}")
    assert (desk.click() is None) is counts


@pytest.mark.parametrize("answered_after, counts", [(14 * MINUTE, True), (16 * MINUTE, False)])
def test_a_moment_tied_ask_whose_telling_is_not_shown_ends_fifteen_minutes_after_its_filing(desk, answered_after, counts):
    code = code_of(desk.click())
    desk.now += answered_after
    desk.prompt(f"approve {code}")
    assert (desk.click() is None) is counts


def test_no_moment_tied_ask_lives_past_thirty_minutes_whatever_its_request_says(desk):
    code = code_of(desk.click())
    asked, file = filed(code)["at"], approvals._request_file(code)
    for told in (asked + 14 * MINUTE, asked + 16 * MINUTE, asked + 90 * MINUTE, asked - 90 * MINUTE, True, "soon", None):
        ends = approvals._ends(code, {**filed(code), "told": told})
        assert ends == asked + (29 if told == asked + 14 * MINUTE else 15) * MINUTE
    paths.write_json(file, {**filed(code), "at": "soon"})
    assert approvals._ends(code, filed(code)) == 0.0 and approvals.reply_deadline(code, desk.name) == ""


@pytest.mark.parametrize("kind", ["send-time", "send-same-day", "deploy-rapid", "typed", "typed-input", "tunnel", "temporary-address"])
def test_each_kind_tied_to_the_moment_ends_in_fifteen_minutes(desk, kind):
    with approvals.issuing(desk.session):
        code = approvals.request(kind, {"x": 1}, "one")
        desk.now += 16 * MINUTE
        desk.prompt(f"approve {code}")
        assert not approvals.consume(kind, {"x": 1}, desk.session) and approvals.request(kind, {"x": 1}, "one") != code


@pytest.mark.parametrize("kind", ["send", "deploy", "runtime", "config", "send-calendar", "protected-read"])
def test_an_ordinary_kind_waits_its_day(desk, kind):
    with approvals.issuing(desk.session):
        code = approvals.request(kind, {"x": 1}, "a browser step, typed now")  # the agent's words mark nothing
        assert approvals._ends(code, filed(code)) == desk.now + 24 * HOUR


@pytest.mark.parametrize("tool, given", [
    (CHROME, CLICK),
    ("mcp__plugin_playwright_playwright__browser_run_code_unsafe", {"filename": "steps.js"}),
    ("mcp__plugin_playwright_playwright__browser_file_upload", {"paths": ["/tmp/a.txt"]}),
    ("mcp__computer-use__app_key", {"app": "Messages", "text": "return"}),
])
def test_every_browser_step_that_waits_is_marked(desk, tool, given):
    code = code_of(guards.check(tool, given, {}, session=desk.session))
    assert filed(code)["kind"] == "send" and approvals._ends(code, filed(code)) == desk.now + 15 * MINUTE
    assert approvals._ends(code_of(desk.send()), filed(code_of(desk.send()))) == desk.now + 24 * HOUR  # the mark ends with the check


def test_an_ask_of_several_kinds_is_tied_to_the_moment_when_one_is(desk):
    with approvals.issuing(desk.session):
        for kinds, waits in ((("deploy", "runtime"), 24 * HOUR), (("deploy", "tunnel"), 15 * MINUTE), (("tunnel", "deploy"), 15 * MINUTE)):
            with approvals.one_code() as call:
                for kind in kinds:
                    approvals.request(kind, {"for": kinds}, "one")
            assert approvals._ends(call["code"], filed(call["code"])) == desk.now + waits
        desk.now += 16 * MINUTE
        desk.prompt(f"approve {call['code']}")
        assert not approvals.consume("deploy", {"for": kinds}, desk.session)


def test_a_mark_stays_with_what_is_left_of_an_ask_answered_in_part(desk):
    with approvals.issuing(desk.session):
        with approvals.one_code() as call:
            approvals.request("tunnel", "one", "one")
            approvals.request("install", "two", "two")
        desk.now += MINUTE
        desk.line({"type": "user", "sessionId": desk.name, "origin": {"kind": "human"},
                   "message": {"role": "user", "content": f"approve {call['code']}"}})
        assert approvals.answered("tunnel", "one", desk.session)
        left = filed(call["code"])
        assert left["kind"] == "install" and approvals._ends(call["code"], left) == left["at"] + 15 * MINUTE


def test_a_shells_request_for_a_browser_step_without_the_mark_lets_nothing_through(desk, monkeypatch):
    """A shell writes its own requests, so one may name a browser step and leave the mark out: his code for it, typed
    hours later, gives no grant that step takes."""
    subject = {"tool": CHROME, "input": CLICK}
    asked = code_of(desk.click())
    assert filed(asked)["digest"] == approvals.digest("send", subject)
    monkeypatch.setattr(approvals, "IN_HOOK", False)
    with approvals.issuing(desk.session):
        planted = approvals.request("send", subject, "a reply")
    monkeypatch.setattr(approvals, "IN_HOOK", True)
    desk.now += 5 * HOUR
    desk.prompt(f"approve {planted}")
    assert approvals.grant("send", subject, desk.session)
    assert desk.click() is not None and not approvals.grant("send", subject, desk.session)


# --- the telling, kept with the request ----------------------------------------------------------------------------

def test_the_first_telling_is_kept_by_the_next_prompt_in_any_chat_and_no_later_mention_moves_it(desk, monkeypatch):
    code = code_of(desk.click())
    desk.now += MINUTE
    first = desk.now
    desk.tell(code)
    desk.now += MINUTE
    hook.user_prompt_submit({"session_id": "elsewhere", "transcript_path": "", "prompt": "carry on"})
    kept = filed(code)["told"]
    assert abs(kept - first) < 0.001
    desk.now += 10 * MINUTE
    desk.tell(code)
    desk.prompt("carry on")
    assert filed(code)["told"] == kept and approvals._ends(code, filed(code)) == kept + 15 * MINUTE
    desk.record.unlink()  # and it is read from the request, not from the chat's record again
    assert approvals.told(code, filed(code)) == kept
    assert len(rows("told")) == 1


def test_a_record_that_shows_no_telling_is_read_on_from_where_the_last_read_ended(desk):
    code = code_of(desk.send())
    desk.line({"type": "progress", "text": "x" * approvals.TOLD_STEP})
    desk.prompt("carry on")
    assert filed(code)["read_to"] == desk.record.stat().st_size and "told" not in filed(code)
    desk.tell(code)
    assert approvals.told(code, filed(code)) > 0
    with desk.record.open("r+", encoding="utf-8") as out:  # what was read holds the code now: it is not read again
        out.write(json.dumps({"type": "assistant", "message": {"content": f"approve {code}"}, "timestamp": "2026-01-01T00:00:00+00:00"}))
    assert abs(approvals.told(code, filed(code)) - desk.now) < 1


def test_a_time_of_telling_is_never_written_over_a_request_answered_meanwhile(desk, monkeypatch):
    code = code_of(desk.send())
    desk.tell(code)
    real = approvals.told

    def answered_meanwhile(*args):
        when = real(*args)
        approvals._request_file(code).unlink()
        return when
    monkeypatch.setattr(approvals, "told", answered_meanwhile)
    approvals.keep_tellings([code])
    assert code not in approvals.pending() and not rows("told")


# --- an ask that ended stays ended ---------------------------------------------------------------------------------

@pytest.mark.parametrize("word", ["withdraw", "reject"])
@pytest.mark.parametrize("approved_first", [False, True])
def test_a_withdrawn_or_rejected_ask_stays_ended_all_day(desk, word, approved_first):
    code = code_of(desk.send())
    desk.now += MINUTE
    if approved_first:
        desk.prompt(f"approve {code}")
    desk.prompt(f"{word} {code}")
    for wait in (MINUTE, 40 * MINUTE, 20 * HOUR):
        desk.now += wait
        desk.prompt(f"approve {code}")
        assert code not in approvals.pending() and code_of(desk.send()) != code
    assert rows("rejected", "withdrawn")[0]["outcome"] == ("rejected" if word == "reject" else "withdrawn")


# --- the rows and what is counted from them ------------------------------------------------------------------------

def test_each_change_of_state_leaves_a_row_with_its_kind_and_times_and_no_text(desk):
    code = code_of(desk.send())
    desk.now += MINUTE
    desk.tell(code)
    desk.now += MINUTE
    desk.prompt(f"approve {code}")
    desk.now += MINUTE
    assert desk.send() is None
    found = rows()
    assert [row["outcome"] for row in found] == ["asked", "told", "granted", "used"]
    assert len({(row["session"], row["asked"]) for row in found}) == 1 and all(row["kinds"] == ["send"] for row in found)
    assert abs(found[2]["typed"] - found[1]["told"] - MINUTE) < 0.001 and abs(found[3]["at"] - found[3]["typed"] - MINUTE) < 0.001
    allowed = {"outcome", "kinds", "session", "asked", "told", "typed", "at", "shell"}
    assert all(set(row) <= allowed for row in found)
    said = json.dumps(found)
    assert code not in said and "Receipt" not in said and "fixture" not in said and "slack" not in said


def test_a_use_taken_back_with_its_held_call_is_not_counted(desk):
    code = code_of(desk.send())
    desk.now += MINUTE
    desk.prompt(f"approve {code}")
    guards.hook_answers()
    assert desk.send() is None
    guards.answered(False)  # another check held the call: the grant goes back
    assert [row["outcome"] for row in rows("used", "returned")] == ["used", "returned"]
    desk.now += 16 * MINUTE
    assert "Approved and never used: 1 of 1." in approvals.stats()


def test_an_ask_ended_by_a_change_leaves_its_row_from_a_request_or_a_grant(desk):
    waiting = code_of(desk.send())
    desk.now += 1
    given = code_of(desk.send("Receipt two"))
    desk.now += MINUTE
    desk.prompt(f"approve {given}")
    subject = {"tool": SLACK, "input": {"channel_id": "fixture", "message": "Receipt two"}}
    approvals.changed(filed(waiting))
    approvals.changed(json.dumps(approvals.grant("send", subject, desk.session)).encode())
    approvals.changed(b"no record")
    approvals.changed({})
    asked = {row["asked"] for row in rows("asked")}
    assert len(asked) == 2 and {row["asked"] for row in rows("changed")} == asked
    assert "Receipt" not in json.dumps(rows()) and "  changed: 2" in approvals.stats()


def test_the_statistics_are_counted_from_the_rows_alone(desk, capsys):
    """Six asks: four approved (after 1, 2, 3 and 20 minutes; three used, after 1, 2 and 5 minutes), one rejected after
    4 minutes and one that ran out of its day."""
    def row(n, state, kind="send", **times):
        at = desk.now - 10 * HOUR + n
        return {"outcome": state, "kinds": [kind], "session": "asker", "asked": at, "at": at + times.pop("after", 0), "told": 0.0,
                **{k: at + v for k, v in times.items()}}
    lines = []
    for n, (answer, use) in enumerate([(1, 1), (2, 2), (3, 5), (20, None)]):
        lines += [row(n, "asked"), row(n, "told", told=0), row(n, "granted", told=0, typed=answer * MINUTE)]
        lines += [row(n, "used", typed=answer * MINUTE, after=(answer + use) * MINUTE)] if use else []
    lines += [row(4, "asked", "deploy"), row(4, "rejected", "deploy", told=0, typed=4 * MINUTE)]
    lines += [row(5, "asked", "deploy"), row(5, "expired", "deploy", told=0)]
    lines += [row(6, "asked"), row(6, "expired")]  # a hold he was never asked about
    lines += [row(7, "granted", told=0, typed=MINUTE)]  # filed before the rows of use began: no word on its use
    lines += [row(8, "asked", "temporary-address"), row(8, "granted", "temporary-address", told=0, typed=MINUTE)]  # nothing spends it
    log = paths.approvals() / "outcomes.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("".join(json.dumps(line) + "\n" for line in lines) + "{broken\n[]\n" + json.dumps({"outcome": "used"}) + "\n")
    assert cli.main(["approvals", "stats"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Requests settled in the last 30 day(s): 9. The principal was asked 8; 1 hold(s) show no ask in the chat's record.",
        "  granted: 6", "  expired: 1", "  rejected: 1",
        "Ran out of time: 1 of 8 (12%).",
        "  deploy: asked 2, ran out of time 1", "  send: asked 5, ran out of time 0", "  temporary-address: asked 1, ran out of time 0",
        "Answered in a median 2.0 min; 86% within 15 min.",
        "Used a median 2.0 min after the approval; 67% within 3 min.",
        "Approved and never used: 1 of 4."]
    assert approvals.stats(0.1)[0].startswith("Requests settled in the last 0.1 day(s): 0.")


# --- what a prompt says, and what the live requests cost -----------------------------------------------------------

def test_a_code_that_matches_nothing_is_answered_with_both_windows(desk, capsys):
    capsys.readouterr()
    desk.prompt("approve 0abcde")
    assert "It may have expired (an ask waits a day, one tied to the moment 15 minutes)" in capsys.readouterr().out


def test_a_hundred_live_requests_cost_a_call_little(desk, pace, capsys):
    """A guarded call lists the live requests and opens none; a hold reads each once or twice; a prompt reads each, and
    its chat's record on from where the last prompt's reading ended."""
    for n in range(100):
        code_of(desk.send(f"Receipt {n}"))
    desk.now += 20 * MINUTE

    def fastest(run):
        took = []
        for _ in range(5):
            began = time.perf_counter()
            run()
            took.append((time.perf_counter() - began) * 1000)
        return min(took)
    with approvals.issuing(desk.session):
        cost = {"list": fastest(approvals.pending), "hold": fastest(lambda: approvals.request("deploy", "x", "x")),
                "prompt": fastest(lambda: approvals.waiting("elsewhere", approvals.keep_tellings(approvals.pending())))}
    with capsys.disabled():
        print(f"\n100 live requests, ms: {({k: round(v, 1) for k, v in cost.items()})}")
    assert cost["list"] < 5 * pace and cost["hold"] < 40 * pace and cost["prompt"] < 60 * pace, cost
