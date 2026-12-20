"""Exercise the Friday and weekend ritual through its command, using invented browser reads."""
from datetime import date
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

from synthesis import tab_use

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "weekly_tabs.py"
FRIDAY = "2026-12-04"


def native_id(identity):
    window, tab_id = identity.removeprefix("w").split("/")
    return int(window) * 100 + int(tab_id)


@pytest.fixture(autouse=True)
def completed_browser_work(monkeypatch):
    """The completed tabs in the saved-link tests have real releases in the isolated local board."""
    monkeypatch.setenv("SYNTHESIS_HOST", "desk")
    with tab_use.ledger(write=True) as db:
        for browser in ("chrome", "safari"):
            scope = tab_use.scope_id(browser, "Work")
            for number in (101, 102, 103, 201, 202, 203, 204, 304):
                key = tab_use.target("fixture-run", number)
                tab_use.change(db, "opened", scope, key, "original-chat", "task")
                tab_use.change(db, "finish", scope, key, "original-chat", "task")


def run(browser="chrome", profile="Work", ritual="day-end", day=FRIDAY, workspace="office", **files):
    args = [sys.executable, str(SCRIPT), "--workspace", workspace, "--browser", browser, "--profile", profile,
            "--ritual", ritual, "--day", day]
    for name, path in files.items():
        args.extend(["--" + name, str(path)])
    return subprocess.run(args, text=True, capture_output=True, env={**os.environ, "SYNTHESIS_HOST": "desk"})


def output(**kwargs):
    result = run(**kwargs)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def read_for(scope, tabs, **extra):
    return dict(scope=scope, verified_profile=scope["profile"], observed_on=FRIDAY, all_normal_windows=True,
                window_tabs={"normal": [t["id"] for t in tabs], "popup": []},
                tab_count=len(tabs), tabs=tabs) | extra


def tab(identity, status="completed", **changes):
    item = dict(id=identity, profile="Work", private=False, status=status, protected=False, in_use=False, useful=False,
                native=dict(kind="browser.tabs", instance="fixture-run", id=native_id(identity)),
                completion="The owner accepted the issue.", url="https://example.org/ticket",
                current_url="https://example.org/ticket")
    for flag in ("active", "pinned", "audible", "unsaved", "sensitive", "handed_off", "uploading", "downloading", "in_call"):
        item[flag] = False
    return dict(item, **changes)


@pytest.mark.parametrize("browser", ["chrome", "safari"])
def test_review_saves_then_closes_only_completed_tabs_and_asks_one_at_a_time(tmp_path, browser):
    scope = output(browser=browser)["scope"]
    todo = [tab("w1/1", "unclear"), tab("w1/2", "draft"), tab("w2/1", useful=True),
            tab("w2/2", "active"), tab("w2/3", "unclear"), tab("w2/4", protected=True)]
    path = tmp_path / "profile.json"

    def step(**extra):
        write(path, read_for(scope, todo, **extra))
        return output(browser=browser, read=path)

    assert step() == dict(scope=scope, friday=FRIDAY, action="save", tab="w2/1")
    useful = todo[2]
    useful["saved"] = dict(scope=dict(scope, profile="Other"), url=useful["url"], location="work note", read_back=True)
    assert step()["action"] == "verify-save"
    useful["saved"]["scope"] = scope
    useful["saved"]["url"] = "https://example.org/other"
    assert step()["action"] == "verify-save"
    useful["saved"]["url"] = useful["url"]
    useful["current_url"] = "https://example.org/new-draft"
    assert step()["action"] == "inspect"
    useful["current_url"] = useful["url"]
    assert step() == dict(scope=scope, friday=FRIDAY, action="reserve", tab="w2/1")
    todo.pop(2)  # simulated readback after closing exactly the reviewed tab
    assert step() == dict(scope=scope, friday=FRIDAY, action="ask", tab="w1/1")
    todo[0]["status"] = "keep"
    assert step() == dict(scope=scope, friday=FRIDAY, action="ask", tab="w2/3")
    todo[3]["status"] = "keep"
    assert step()["action"] == "verify-profile"
    receipt = step(final_read=True)
    assert receipt == dict(scope=scope, friday=FRIDAY, action="complete", reviewed=5, popup_tabs_reviewed=0)
    saved = write(tmp_path / "receipt.json", receipt)
    assert output(browser=browser, ritual="day-start", day="2026-12-05", receipt=saved)["action"] == "already-complete"
    assert output(browser=browser, day="2026-12-11", receipt=saved)["action"] == "inventory"
    assert run(browser=browser, profile="Home", receipt=saved).returncode == 2
    assert run(browser=browser, workspace="another", receipt=saved).returncode == 2
    assert run(browser="safari" if browser == "chrome" else "chrome", receipt=saved).returncode == 2


@pytest.mark.parametrize(("day", "ritual", "action"), [
    ("2026-12-03", "weekly-review", "not-due"), (FRIDAY, "day-start", "not-due"), (FRIDAY, "day-end", "inventory"),
    ("2026-12-05", "day-sweep", "inventory"), ("2026-12-06", "day-start", "inventory"),
    ("2026-12-07", "day-end", "not-due")])
def test_friday_close_and_weekend_catch_up(day, ritual, action):
    assert output(day=day, ritual=ritual)["action"] == action


@pytest.mark.parametrize("browser", ["chrome", "safari"])
def test_weekly_review_includes_popups_and_weekend_needs_the_new_receipt(tmp_path, browser):
    scope = output(browser=browser)["scope"]
    path = tmp_path / "review"
    normal, popup = tab("w1/1", "draft"), tab("w2/1", "active")
    data = read_for(scope, [normal], final_read=True)
    del data["window_tabs"]
    assert run(browser=browser, read=write(path, data)).returncode == 2
    data["window_tabs"] = dict(normal=["w1/1"], popup=["w2/1"])
    assert run(browser=browser, read=write(path, data)).returncode == 2
    duplicate = json.dumps(data).replace('"popup": ["w2/1"]', '"popup": ["w2/1"], "popup": []')
    path.write_text(duplicate, encoding="utf-8")
    assert "twice" in run(browser=browser, read=path).stderr
    data.update(tabs=[normal, popup], tab_count=2)
    receipt = output(browser=browser, read=write(path, data))
    assert receipt == dict(scope=scope, friday=FRIDAY, action="complete", reviewed=2, popup_tabs_reviewed=1)
    weekend = dict(browser=browser, ritual="day-start", day="2026-12-05")
    assert output(**weekend, receipt=write(path, receipt))["action"] == "already-complete"
    del receipt["popup_tabs_reviewed"]
    assert output(**weekend, receipt=write(path, receipt))["action"] == "inventory"
    for count in (-1, 3, True):
        assert output(**weekend, receipt=write(path, dict(receipt, popup_tabs_reviewed=count)))["action"] == "inventory"


def test_incomplete_or_mixed_inventory_cannot_issue_a_close(tmp_path):
    scope = output()["scope"]
    valid = tab("w1/2")
    for other in (tab("w1/2"), tab("w2/1", profile="Home"), tab("w2/1", private=True)):
        data = read_for(scope, [valid, other])
        result = run(read=write(tmp_path / "read", data))
        assert result.returncode == 2 and not result.stdout
    for change in ({"all_normal_windows": False}, {"tab_count": 0}, {"verified_profile": "Home"},
                   {"observed_on": "2026-12-03"}, {"scope": dict(scope, host="another-device")}):
        data = dict(read_for(scope, [valid]), **change)
        result = run(read=write(tmp_path / "read", data))
        assert result.returncode == 2 and not result.stdout
    assert output(read=write(tmp_path / "read", read_for(scope, [valid])))["action"] == "inspect"
    control = tab("w2/1", status="keep")
    assert output(read=write(tmp_path / "read", read_for(scope, [valid, control])))["action"] == "reserve"
    for change in ({"completion": ""}, {"useful": None}, {"protected": None}):
        data = read_for(scope, [dict(valid, **change)])
        assert output(read=write(tmp_path / "read", data))["action"] == "ask"


def test_normal_ritual_entry_points_link_the_profile_workflow():
    for name in ("day-start", "day-end", "procedure"):
        page = SKILL / "references" / (name + ".md")
        assert "(weekly-and-longer.md#friday-browser-tab-review)" in page.read_text(encoding="utf-8")
    assert "## Friday browser-tab review" in (SKILL / "references" / "weekly-and-longer.md").read_text(encoding="utf-8")


def test_an_unverified_save_does_not_block_another_finished_tab(tmp_path):
    scope = output()["scope"]
    items = [tab("w1/1", useful=True, saved={}), tab("w1/2", "unclear"), tab("w1/3")]
    result = output(read=write(tmp_path / "read", read_for(scope, items)))
    assert (result["action"], result["tab"]) == ("reserve", "w1/3")


@pytest.mark.parametrize("browser", ["chrome", "safari"])
def test_an_old_completed_task_can_still_have_a_tab_in_use(tmp_path, browser):
    scope = output(browser=browser)["scope"]
    monitor = tab("w3/4", in_use=True, last_used="2026-11-01")
    path = tmp_path / "profile.json"

    def step():
        write(path, read_for(scope, [monitor, tab("w1/2", "draft")], final_read=True))
        return output(browser=browser, read=path)["action"]

    assert step() == "complete"  # reviewed and kept while another chat needs it
    del monitor["in_use"]
    assert step() == "ask"
    monitor["in_use"] = False  # the owner finished and the fresh read confirms the tab is free
    assert step() == "reserve"


@pytest.mark.parametrize("browser", ["chrome", "safari"])
def test_explicit_handoff_is_kept_when_another_workspace_finishes(tmp_path, browser):
    scope = output(browser=browser, workspace="elsewhere")["scope"]
    profile = tab_use.scope_id(browser, "Work")
    key = tab_use.target("fixture-run", 101)
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "hold", profile, key, "original-chat", "review")
        tab_use.change(db, "hold", profile, key, "second-chat", "verify")
        tab_use.change(db, "keep", profile, key, "original-chat", "review")
        tab_use.change(db, "finish", profile, key, "second-chat", "verify")
    # Same page in two tabs. Only the disposable copy is eligible.
    path = write(tmp_path / "read", read_for(scope, [tab("w1/1"), tab("w1/2")]))
    result = output(browser=browser, workspace="elsewhere", read=path)
    assert (result["action"], result["tab"]) == ("reserve", "w1/2")


@pytest.mark.parametrize("field", ["active", "pinned", "audible", "unsaved", "sensitive", "handed_off"])
def test_live_protection_wins_over_stale_completion(tmp_path, field):
    scope = output()["scope"]
    item = tab("w1/1", **{field: True})
    path = write(tmp_path / "read", read_for(scope, [item]))
    assert output(read=path)["action"] == "verify-profile"


def test_owner_answer_drives_review_across_workspaces_and_provider_id_changes(tmp_path):
    scope = output(workspace="second-project")["scope"]
    item = tab("w1/1")  # same browser profile, another project
    path = tmp_path / "read"

    def step():
        return output(workspace="second-project", read=write(path, read_for(scope, [item, tab("w1/2", "draft")])))

    key, profile = tab_use.target("fixture-run", 101), tab_use.scope_id("chrome", "Work")
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "hold", profile, key, "another-chat", "reading")
    reply = step()
    assert reply["action"] == "check-owner" and len(reply["owners"]) == 1
    item["in_use"] = True  # copying an old hold into the inventory is not today's answer
    assert step()["action"] == "check-owner"
    item["current_use_evidence"] = "The owner confirmed the running comparison during this pass."
    assert step()["action"] == "verify-profile"
    item.pop("current_use_evidence")
    item["in_use"] = False
    item["asked_owners"] = reply["owners"]
    assert step()["action"] == "await-owner"
    item["owner_unreachable"] = True
    assert step()["action"] == "ask"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "finish", profile, key, "another-chat", "reading")
    assert step()["action"] == "reserve"
    item["native"]["instance"] = "reopened-browser"
    assert step()["action"] == "ask"
    item["native"] = dict(kind="window-position", id=101)
    assert step()["action"] == "ask"
    del item["native"]
    assert step()["action"] == "ask"


def test_an_unmapped_tool_holds_the_profile_and_a_duplicate_native_id_refuses(tmp_path):
    profile = tab_use.scope_id("chrome", "Work")
    key = tab_use.target("fixture-run", 101)
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "hold", profile, "", "ui-chat", "reading")
    scope = output()["scope"]
    item = tab("w1/1")
    path = tmp_path / "read"
    assert output(read=write(path, read_for(scope, [item])))["action"] == "check-owner"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "finish", profile, "", "ui-chat", "reading")
        assert tab_use.status(db, profile, key)["state"] == "released"
    result = run(read=write(path, read_for(scope, [item, dict(item, id="different-ui-handle")])))
    assert result.returncode == 2 and "physical tab" in result.stderr


def test_finish_one_task_never_counts_as_the_friday_review(tmp_path):
    today = date.today().isoformat()
    options = dict(ritual="task-complete", day=today)
    result = output(**options)
    assert result["action"] == "read-tab" and "friday" not in result
    scope, path = result["scope"], tmp_path / "read"
    for batch in ([], [tab("w1/1"), tab("w1/2")]):
        data = read_for(scope, batch, observed_on=today)
        assert run(read=write(path, data), **options).returncode == 2
    assert run(receipt=write(path, dict(scope=scope, action="complete", reviewed=10)), **options).returncode == 2
    data = read_for(scope, [tab("w1/1")], observed_on="2000-01-01")
    assert run(read=write(path, data), **options).returncode == 2


@pytest.mark.parametrize("browser", ["chrome", "safari"])
@pytest.mark.parametrize("harness", ["CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "MUSE_SESSION_ID", "DSH_SESSION_ID"])
def test_task_completion_only_rechecks_the_openers_released_tab(tmp_path, monkeypatch, browser, harness):
    for key in ("SYNTHESIS_SESSION", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "MUSE_SESSION_ID", "DSH_SESSION_ID"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv(harness, "original-chat")
    monkeypatch.setattr(tab_use, "browser_instance", lambda name: "fixture-run" if name == browser else "")
    review = runpy.run_path(str(SCRIPT))["review"]
    today = date.today()
    args = ("office", browser, "Work", "task-complete", today)
    scope = review(*args)["scope"]
    profile, target = tab_use.scope_id(browser, "Work"), "fixture-run/101"
    fields = ("active", "pinned", "audible", "unsaved", "sensitive", "handed_off", "uploading", "downloading", "in_call")
    item = tab("w1/1", **dict.fromkeys(fields, False))

    def step(page=item):
        data = read_for(scope, [page], observed_on=today.isoformat(), all_normal_windows=False)
        del data["window_tabs"]
        return review(*args, inventory=write(tmp_path / "read", data))["action"]

    assert step() == "reserve"
    assert step(dict(item, useful=True)) == "save"
    assert step(dict(item, native={"kind": "provider", "id": 101})) == "keep"
    assert step(dict(item, native={"kind": "browser.tabs", "instance": "restored", "id": 101})) == "keep"
    assert step(dict(item, current_url="https://example.org/different")) == "inspect"
    assert step({k: v for k, v in item.items() if k != "unsaved"}) == "keep"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "hold", profile, "", "second-chat", "read")
    assert step() == "keep"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "finish", profile, "", "second-chat", "read")
    monkeypatch.setenv(harness, "second-chat")
    assert step() == "keep"
    monkeypatch.setenv(harness, "original-chat")
    with tab_use.ledger(write=True) as db:
        reserved = tab_use.change(db, "reserve", profile, target, "original-chat", None)
    assert step() == "inspect"  # a read taken before the reservation cannot confirm it
    item["read_id"] = reserved["read_id"]
    assert step() == "close"
    for field in fields:
        assert step(dict(item, **{field: True})) == "cancel"
    assert step(dict(item, useful=True)) == "cancel"
    assert step(dict(item, current_url="https://example.org/new")) == "cancel"
    monkeypatch.setenv(harness, "second-chat")
    assert step() == "keep"
    monkeypatch.setenv(harness, "original-chat")
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "cancel", profile, target, "original-chat", None)
        fresh = tab_use.change(db, "reserve", profile, target, "original-chat", None)
    assert fresh["read_id"] != item["read_id"] and step() == "inspect"
    item["read_id"] = fresh["read_id"]
    monkeypatch.setattr(tab_use, "browser_instance", lambda _: "other-lifetime")
    assert step() == "retire"
    with tab_use.ledger() as db:
        assert tab_use.status(db, profile, target)["state"] == "closing"  # the checker never closes a tab


@pytest.mark.parametrize("browser", ["chrome", "safari"])
@pytest.mark.parametrize("harness", ["CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "MUSE_SESSION_ID", "DSH_SESSION_ID"])
@pytest.mark.parametrize("ritual,day", [("day-end", FRIDAY), ("day-start", "2026-12-05")])
def test_weekly_reviewer_can_resume_its_own_reservation_across_workspaces(tmp_path, monkeypatch, browser, harness, ritual, day):
    for key in ("SYNTHESIS_SESSION", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "MUSE_SESSION_ID", "DSH_SESSION_ID"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv(harness, "reviewing-chat")
    monkeypatch.setattr(tab_use, "browser_instance", lambda name: "fixture-run" if name == browser else "")
    script = runpy.run_path(str(SCRIPT))
    review = script["review"]

    clock = date.fromisoformat(day)

    class Today(date):
        @classmethod
        def today(cls):
            return clock

    monkeypatch.setitem(review.__globals__, "date", Today)
    when = Today.today()
    args = ("second-workspace", browser, "Work", ritual, when)
    scope = review(*args)["scope"]
    profile, target = tab_use.scope_id(browser, "Work"), "fixture-run/101"
    item = tab("w1/1", **dict.fromkeys(script["PROTECTION"], False))
    ordinary = tab("w1/2", status="draft")
    windows = {"normal": [ordinary["id"]], "popup": [item["id"]]}

    def step(page=item, others=()):
        layout = dict(windows, normal=[ordinary["id"], *(t["id"] for t in others)])
        data = read_for(scope, [ordinary, *others, page], observed_on=day, window_tabs=layout, final_read=True)
        return review(*args, inventory=write(tmp_path / "read", data))["action"]

    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "hold", profile, target, "reader", "verify")
    assert step() == "check-owner"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "finish", profile, target, "reader", "verify")
    first = step()
    with tab_use.ledger(write=True) as db:
        reservation = tab_use.change(db, "reserve", profile, target, "reviewing-chat", None)
    interrupted = step()
    item["read_id"] = reservation["read_id"]
    assert (first, interrupted, step()) == ("reserve", "inspect", "close")
    assert step(others=[tab("w1/3", useful=True)]) == "close"
    for field in script["PROTECTION"]:
        assert step(dict(item, **{field: True})) == "cancel"
        assert step({k: v for k, v in item.items() if k != field}) == "cancel"
    assert step(dict(item, current_url="https://example.org/changed")) == "cancel"
    assert step(dict(item, status="draft")) == "cancel"
    assert step(dict(item, useful=True)) == "cancel"
    live = ordinary.pop("native")
    assert step() == "cancel"
    ordinary["native"] = dict(live, instance="another-lifetime")
    assert step() == "cancel"
    ordinary["native"] = live
    monkeypatch.setenv(harness, "original-chat")
    assert step() == "check-owner"
    monkeypatch.setenv(harness, "reviewing-chat")
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "cancel", profile, target, "reviewing-chat", None)
    assert step({k: v for k, v in item.items() if k != "unsaved"}) == "inspect"
    with tab_use.ledger(write=True) as db:
        fresh = tab_use.change(db, "reserve", profile, target, "reviewing-chat", None)
    assert fresh["read_id"] != item["read_id"] and step() == "inspect"
    item["read_id"] = fresh["read_id"]
    assert step() == "close"
    clock = date(2026, 12, 6)
    assert step() == "inspect"
    clock = when
    monkeypatch.setattr(tab_use, "browser_instance", lambda _: "restored-browser")
    assert step() == "retire"
    with tab_use.ledger() as db:
        assert tab_use.status(db, profile, target)["state"] == "closing"  # no automatic release or browser write


@pytest.mark.parametrize("browser", ["chrome", "safari"])
def test_weekly_receipt_waits_for_its_interrupted_close_after_the_popup_is_gone(tmp_path, monkeypatch, browser):
    for name in ("SYNTHESIS_SESSION", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "MUSE_SESSION_ID", "DSH_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CODEX_THREAD_ID", "reviewer")
    monkeypatch.setattr(tab_use, "browser_instance", lambda _: "fixture-run")
    review = runpy.run_path(str(SCRIPT))["review"]
    args = ("sibling", browser, "Work", "day-start", date(2026, 12, 5))
    scope = review(*args)["scope"]
    profile, target = tab_use.scope_id(browser, "Work"), "fixture-run/101"
    with tab_use.ledger(write=True) as db:
        held = tab_use.change(db, "reserve", profile, target, "reviewer", None)
    data = read_for(scope, [tab("w1/2", status="draft")], observed_on="2026-12-05", final_read=True)
    path = write(tmp_path / "read", data)
    result = review(*args, inventory=path)
    assert result["action"] == "verify-close" and result["native"] == tab("w1/1")["native"]
    assert "read_id" not in result
    with tab_use.ledger() as db:
        assert tab_use.status(db, profile, target)["state"] == "closing"
    # The normal command must first confirm the new read against the reserved identity.
    from types import SimpleNamespace
    data.update(observed_on=date.today().isoformat(), read_id=held["read_id"], control_id=102)
    options = SimpleNamespace(action="closed", browser=browser, profile="Work", instance="fixture-run",
                              tab=101, task=None, session="", read=write(tmp_path / "final", data))
    assert tab_use.command(options) == {"state": "closed"}
    assert review(*args, inventory=path)["action"] == "complete"


@pytest.mark.parametrize("browser", ["chrome", "safari"])
@pytest.mark.parametrize("harness", ["CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "MUSE_SESSION_ID", "DSH_SESSION_ID"])
def test_browser_closed_first_across_workspaces(tmp_path, monkeypatch, browser, harness):
    """The original chat can finish before a second reader lets go and the tab disappears."""
    from types import SimpleNamespace
    for key in ("SYNTHESIS_SESSION", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "MUSE_SESSION_ID", "DSH_SESSION_ID"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv(harness, "reviewer")
    monkeypatch.setattr(tab_use, "browser_instance", lambda _: "live")
    review = runpy.run_path(str(SCRIPT))["review"]

    class Saturday(date):
        @classmethod
        def today(cls):
            return date(2026, 12, 5)

    monkeypatch.setitem(review.__globals__, "date", Saturday)
    args = ("second-workspace", browser, "Work", "day-start", Saturday.today())
    scope = review(*args)["scope"]
    profile = tab_use.scope_id(browser, "Work")
    original, control, popup = (tab(t, status="draft") for t in ("w1/1", "w1/2", "w2/1"))
    for t in (original, control, popup):
        t["native"]["instance"] = "live"
    data = read_for(scope, [control, popup], observed_on="2026-12-05", final_read=True,
                    window_tabs={"normal": [control["id"]], "popup": [popup["id"]]})

    def step():
        return review(*args, inventory=write(tmp_path / "read", data))

    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "opened", profile, "live/101", "opener", "finished")
        tab_use.change(db, "hold", profile, "live/101", "reader", "borrowed")
        tab_use.change(db, "finish", profile, "live/101", "opener", "finished")
        # Disappeared tabs from another profile or lifetime, borrowed tabs and handoffs stay untouched.
        for other, key, start, finish in ((tab_use.scope_id(browser, "Other"), "live/96", "opened", "finish"),
                                          (profile, "earlier/97", "opened", "finish"),
                                          (profile, "live/98", "hold", "finish"),
                                          (profile, "live/99", "opened", "keep")):
            tab_use.change(db, start, other, key, "opener", "task")
            tab_use.change(db, finish, other, key, "opener", "task")
    assert step()["action"] == "complete"  # another holder still has the task
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "hold", profile, "", "reader", "profile")
        tab_use.change(db, "finish", profile, "live/101", "reader", "borrowed")
    assert step()["action"] == "complete"
    with tab_use.ledger(write=True) as db:
        tab_use.change(db, "finish", profile, "", "reader", "profile")
    result = step()
    assert result == dict(scope=scope, friday=FRIDAY, action="reserve-missing", native=original["native"])
    with tab_use.ledger(write=True) as db:
        assert tab_use.status(db, profile, "live/101") == {"state": "released"}
        # Discovery does not reserve a tab. A new holder can still arrive.
        tab_use.change(db, "hold", profile, "live/101", "reader", "returned")
        with pytest.raises(ValueError, match="released"):
            tab_use.change(db, "reserve", profile, "live/101", "reviewer", None)
        tab_use.change(db, "finish", profile, "live/101", "reader", "returned")
        reservation = tab_use.change(db, "reserve", profile, "live/101", "reviewer", None)
    assert step()["action"] == "verify-close"
    # A stale inventory and a reappearing target cannot confirm the close.
    data.update(observed_on=date.today().isoformat(), control_id=102)
    options = SimpleNamespace(action="closed", browser=browser, profile="Work", instance="live",
                              tab=101, task=None, session="", read=write(tmp_path / "final", data))
    with pytest.raises(ValueError, match="reservation"):
        tab_use.command(options)
    data["read_id"] = reservation["read_id"]
    visible = read_for(scope, [original, control], observed_on=data["observed_on"], control_id=102,
                       read_id=data["read_id"], final_read=True)
    write(options.read, visible)
    with pytest.raises(ValueError, match="still present"):
        tab_use.command(options)
    write(options.read, data)
    assert tab_use.command(options) == {"state": "closed"}
    data["observed_on"] = "2026-12-05"
    assert step()["action"] == "complete"
    with tab_use.ledger() as db:
        assert not any(row["tab"] == "live/101" for row in tab_use.owned(db, "opener"))
        assert tab_use.status(db, profile, "live/98")["state"] == "borrowed"
        assert tab_use.status(db, profile, "live/99")["state"] == "kept"
        assert tab_use.status(db, profile, "earlier/97")["state"] == "released"
        assert tab_use.status(db, tab_use.scope_id(browser, "Other"), "live/96")["state"] == "released"


def test_missing_tab_requires_one_live_inventory_and_a_control(monkeypatch):
    profile = tab_use.scope_id("chrome", "Work")
    with tab_use.ledger() as db:
        for keys in (set(), {""}, {"fixture-run/102", ""}, {"fixture-run/102", "another/103"}):
            assert tab_use.missing_release(db, profile, keys, "chrome") is None
        monkeypatch.setattr(tab_use, "browser_instance", lambda _: "restarted")
        with pytest.raises(ValueError, match="restarted"):
            tab_use.missing_release(db, profile, {"fixture-run/102"}, "chrome")
        # The browser process changed between reads. No tab has been reserved or retired.
        assert tab_use.status(db, profile, "fixture-run/101") == {"state": "released"}


@pytest.fixture
def client_check(tmp_path, monkeypatch, capsys):
    """Run the CLI with an isolated chat, board, extension record and simulated Mac process."""
    from synthesis import board, paths
    seats = {"codex": "CODEX_THREAD_ID", "claude-code": "CLAUDE_CODE_SESSION_ID",
             "muse": "MUSE_SESSION_ID", "dsh": "DSH_SESSION_ID"}
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "extension-home"))
    monkeypatch.setattr(tab_use, "browser_instance", lambda _: "fixture-run")

    def check(client, data=None, *, workspace="office", browser="chrome", profile="Work", compare=None, error=None):
        for name in ("SYNTHESIS_SESSION", "CLAUDECODE", *seats.values()):
            monkeypatch.delenv(name, raising=False)
        session = client + "-chat"
        monkeypatch.setenv(seats[client], session)
        root = Path(os.environ["SYNTHESIS_WORKSPACES"]) / workspace
        board.touch(session, cwd=str(root / "subject"))
        args = [str(SCRIPT), "--workspace", workspace, "--profile", profile, "--browser", browser,
                "--ritual", "client-check"]
        if data is not None:
            args.extend(["--read", str(write(tmp_path / "private", data))])
        if compare is not None:
            args.extend(["--compare", str(write(tmp_path / "peer", compare))])
        monkeypatch.setattr(sys, "argv", args)
        with pytest.raises(SystemExit) as done:
            runpy.run_path(str(SCRIPT), run_name="__main__")
        stdout, stderr = capsys.readouterr()
        if error:
            assert done.value.code == 2 and error in stderr and not stdout
            return
        assert done.value.code == 0, stderr
        result = json.loads(stdout)
        assert result["action"] == "client-check" and result["client"] == client
        return result

    return check


def test_client_check_reads_the_guard_selection_without_confirming_it(client_check):
    from synthesis import guards, paths
    check = client_check
    root = str(Path(os.environ["SYNTHESIS_WORKSPACES"]) / "office")
    route = {"device": "local-extension"}
    config = {"browser_routing": {"workspaces": {root: route}}}
    paths.write_json(paths.config_file(), config)
    assert check("claude-code")["route"] == "device-only"
    route["local_tab_profile"] = "Work"
    paths.write_json(paths.config_file(), config)
    assert check("codex")["route"] == "explicit-client"
    assert check("claude-code", profile="Other")["hold"] == "wait"
    projects = paths.transcript_roots()["claude-code"]
    projects.mkdir(parents=True)
    record = projects / "claude-code-chat.jsonl"
    record.touch()
    paths.write_json(paths.approvals() / "records" / "claude-code-chat.json",
                     {"path": str(record), "folders": {"claude-code": str(projects)}})
    selection = guards._selection("")
    saved = {"device": route["device"], "session": "claude-code-chat", "call": "selected", "confirmed": True}
    for change in ({"confirmed": False}, {"session": "another"}, {"agent": "helper"}, {"device": "other"}):
        paths.write_json(selection, dict(saved, **change))
        assert check("claude-code")["route"] == "selection-unverified"
        assert paths.read_json(selection) == dict(saved, **change)
    paths.write_json(selection, saved)
    result = check("claude-code")
    assert result["route"] == "selection-confirmed"
    data = read_for(result["scope"], [tab("w1/1")], observed_on=date.today().isoformat())
    assert check("claude-code", data)["hold"] == "check-mine"
    config["browser_routing"]["workspaces"][root + "-two"] = dict(route, device="other")
    paths.write_json(paths.config_file(), config)
    assert check("claude-code", data)["hold"] == "explicit-tab"
    assert paths.read_json(selection) == saved


@pytest.mark.parametrize("browser", ["chrome", "safari"])
@pytest.mark.parametrize("second", ["claude-code", "muse", "dsh"])
def test_compare_client_inventories_across_workspaces(client_check, browser, second):
    check = client_check
    first = check("codex", browser=browser)["scope"]
    options = dict(workspace="studio", browser=browser)
    here = check(second, **options)["scope"]
    draft, popup = tab("w1/1", "draft", unsaved=True), tab("w2/1", handed_off=True)
    read = read_for(first, [draft, popup], observed_on=date.today().isoformat(),
                    window_tabs={"normal": ["w1/1"], "popup": ["w2/1"]}, final_read=True)
    other = check("codex", read, browser=browser)
    assert set(other) == {"action", "client", "route", "hold", "views", "comparison"}
    assert other["comparison"] == "unpaired"
    assert all(len(v) == 64 for v in other["views"].values())
    # New handles and list order, same physical draft and popup. No pages, titles, handles or task IDs travel.
    local = dict(read, scope=here, tabs=[dict(popup, id="pop"), dict(draft, id="doc")],
                 window_tabs={"normal": ["doc"], "popup": ["pop"]})
    result = check(second, local, **options, compare=other)
    assert result["comparison"] == "same-native-tabs" and result["hold"] == "explicit-tab"
    check(second, local, **options, compare=result, error="another client")
    check(second, read, **options, error="verified profile")
    check(second, dict(local, verified_profile="Other"), **options, error="verified profile")
    check(second, dict(local, window_tabs={"normal": ["doc"]}), **options, error="popup")
    check(second, dict(local, observed_on="2000-01-01"), **options, error="verified profile")
    # Neither equal addresses nor identical provider handles can stand in for a missing or replaced native ID.
    for change in (dict(window_tabs={"normal": ["pop"], "popup": ["doc"]}),
                   dict(tabs=[local["tabs"][1]], tab_count=1, window_tabs={"normal": ["doc"], "popup": []}),
                   dict(tabs=[dict(popup, id="pop", native=tab("w2/2")["native"]), local["tabs"][1]])):
        held = check(second, dict(local, **change), **options, compare=other)
        assert held["comparison"] == "different-or-incomplete" and held["hold"] == "profile"
    local["tabs"][0]["native"] = {"kind": "provider", "id": 201}
    assert check(second, local, **options, compare=other)["reason"] == "missing-native-id"
    local["tabs"][0]["native"] = dict(popup["native"], instance="restarted")
    assert check(second, local, **options, compare=other)["reason"] == "changed-lifetime"
    with tab_use.ledger() as db:
        assert tab_use.status(db, tab_use.scope_id(browser, "Work"), "fixture-run/201") == {"state": "released"}


def test_client_check_never_completes_an_interrupted_close(client_check):
    check = client_check
    scope = check("codex")["scope"]
    data = read_for(scope, [tab("w1/2", "draft")], observed_on=date.today().isoformat(), final_read=True)
    peer = check("muse", data)
    assert check("codex", data, compare=peer)["comparison"] == "no-live-popup"
    profile = tab_use.scope_id("chrome", "Work")
    with tab_use.ledger(write=True) as db:
        saved = tab_use.change(db, "reserve", profile, "fixture-run/101", "codex-chat", None)
    result = check("codex", data, compare=peer)
    assert result["hold"] == "wait" and result["reason"] == "pending-close" and "views" not in result
    with tab_use.ledger() as db:
        assert tab_use.review_access(db, profile, "fixture-run/101", weekly=True) == ("closing", saved["read_id"])
