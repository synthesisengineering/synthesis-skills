#!/usr/bin/env python3
"""Review a single finished task or a Friday profile. Browser actions use the normal browser UI."""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True  # the installed bundle is verified against its release
source = Path(__file__).resolve().parents[3]
installed = Path(os.environ.get("SYNTHESIS_HOME") or Path.home() / ".synthesis" / "v5") / "current"
for root in (source, installed):
    if (root / "synthesis" / "rituals.py").is_file():
        sys.path.insert(0, str(root))
        break
try:
    from synthesis import rituals, sends, tab_use  # noqa: E402
except ImportError as exc:
    print(f"Weekly tab review needs the synthesis runtime, which cannot be imported ({exc}). Install the core with this collection or run from the full checkout.", file=sys.stderr)
    sys.exit(2)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def read_record(path):
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream, object_pairs_hook=sends._unique, parse_constant=sends._no_number)
    if not isinstance(value, dict):
        raise ValueError("expected a profile review object")
    return value


PROTECTION = ("active", "pinned", "audible", "unsaved", "sensitive", "handed_off", "uploading", "downloading", "in_call")


def next_step(tab, scope, use, *, own_close=False):
    status = tab.get("status")
    if status in ("keep", "active", "draft") or tab.get("protected") is True:
        return "keep"
    if use["state"] == "kept" or use.get("kept"):
        return "keep"
    if any(tab.get(flag, False) is not False for flag in PROTECTION):
        return "keep"
    if use["state"] == "held" or use["state"] == "closing" and not own_close:
        if tab.get("in_use") is True and text(tab.get("current_use_evidence")):
            return "keep"
        if tab.get("asked_owners") == use["owners"]:
            return "ask" if tab.get("owner_unreachable") is True else "await-owner"
        return "check-owner"
    if tab.get("in_use") is True:
        return "keep"
    if (status != "completed" or not text(tab.get("completion"))
            or tab.get("in_use") is not False or tab.get("protected") is not False):
        return "ask"
    if use["state"] != "released" and not (own_close and use["state"] == "closing"):
        return "ask"
    url = tab.get("url")
    if not text(url) or tab.get("current_url") != url:
        return "inspect"
    if tab.get("useful") is False:
        return "close"
    if tab.get("useful") is not True:
        return "ask"
    saved = tab.get("saved")
    if saved is None:
        return "save"
    if (isinstance(saved, dict) and saved.get("url") == url and saved.get("scope") == scope
            and text(saved.get("location")) and saved.get("read_back") is True):
        return "close"
    return "verify-save"


def review_step(db, tab, scope, profile_key, key, use, day, single):
    safe = all(tab.get(flag) is False for flag in PROTECTION)
    if not single and use["state"] != "closing":
        step = next_step(tab, scope, use)
        if step == "close":
            return "reserve" if safe else "inspect"
        return step
    if not key or use["state"] not in ("released", "closing"):
        return "keep"
    state, read_id = tab_use.review_access(db, profile_key, key, weekly=not single)
    if state == "keep" and not single:
        return next_step(tab, scope, use)  # a different chat owns this reservation
    if state in ("keep", "cancel"):
        return state
    if day != date.today():
        return "inspect"
    if tab_use.browser_instance(scope["browser"]) != key.partition("/")[0]:
        return "retire"
    # Evaluate content with exclusive access, or before requesting it. Never
    # turn a different chat's reservation into permission to close this page.
    step = next_step(tab, scope, use, own_close=state == "closing") if safe else "keep"
    if state == "review":
        return "reserve" if step == "close" else step
    if step != "close":
        return "cancel"
    return "close" if read_id and tab.get("read_id") == read_id else "inspect"


def review(workspace, browser, profile, ritual, day, receipt=None, inventory=None):
    if not text(workspace) or not text(profile):
        raise ValueError("a named workspace and browser profile are required")
    scope = {"workspace": workspace, "browser": browser, "profile": profile, "host": rituals.host()}
    single = ritual == "task-complete"
    out = {"scope": scope}
    if single:
        if receipt is not None or day != date.today():
            raise ValueError("a finished task needs today's live read and cannot use a weekly receipt")
    else:
        out["friday"] = friday = rituals.friday(day).isoformat()
        if day.weekday() < 4 or (day.weekday() == 4 and ritual != "day-end"):
            return dict(out, action="not-due")
    if receipt:
        prior = read_record(receipt)
        if prior.get("scope") != scope:
            raise ValueError("the receipt belongs to another workspace, browser, profile or machine")
        if (prior.get("friday") == friday and prior.get("action") == "complete"
                and type(prior.get("reviewed")) is int and type(prior.get("popup_tabs_reviewed")) is int
                and 0 <= prior["popup_tabs_reviewed"] <= prior["reviewed"]):
            return dict(out, action="already-complete")
    if not inventory:
        return dict(out, action="read-tab" if single else "inventory")
    data = read_record(inventory)
    if (data.get("scope") != scope or data.get("verified_profile") != profile
            or data.get("observed_on") != day.isoformat() or (not single and data.get("all_normal_windows") is not True)):
        raise ValueError("a current complete read of this verified profile's ordinary windows is required")
    tabs = tab_use.inventory(data, profile, single=single)
    if single and len(tabs) != 1:
        raise ValueError("task completion reviews exactly one tab")
    choices = []
    profile_key = tab_use.scope_id(browser, profile)
    with tab_use.ledger() as db:
        keys = {key for _, key in tabs}
        if not single:
            missing = tab_use.unconfirmed_close(db, profile_key, keys)
            if missing:
                return dict(out, action="verify-close", native=missing)
        # Confirming a close needs a different known tab and one lifetime across the whole profile.
        confirmable = len(keys) > 1 and "" not in keys and len({k.partition("/")[0] for k in keys}) == 1
        for tab, key in tabs:
            use = tab_use.status(db, profile_key, key)
            action = review_step(db, tab, scope, profile_key, key, use, day, single)
            if not single and not confirmable and action in ("reserve", "close"):
                action = "cancel" if action == "close" else "inspect"
            if single or (use["state"] == "closing" and action in ("close", "inspect", "cancel", "retire")):
                return dict(out, action=action, tab=tab["id"])
            if action != "keep":
                owners = {"owners": use["owners"]} if action in ("check-owner", "await-owner") else {}
                choices.append((action, tab["id"], owners))
        if not single and not choices and day == date.today():
            absent = tab_use.missing_release(db, profile_key, keys, browser)
            if absent:
                return dict(out, action="reserve-missing", native=absent)
    if choices:
        order = ("save", "reserve", "verify-save", "inspect", "check-owner", "ask", "await-owner")
        action, tab_id, owners = min(choices, key=lambda choice: order.index(choice[0]))
        return dict(out, action=action, tab=tab_id, **owners)
    if data.get("final_read") is not True:
        return dict(out, action="verify-profile")
    return dict(out, action="complete", reviewed=len(tabs), popup_tabs_reviewed=len(data["window_tabs"]["popup"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--browser", required=True, choices=("chrome", "safari"))
    parser.add_argument("--profile", required=True)
    parser.add_argument("--ritual", required=True, choices=("day-start", "day-end", "day-sweep", "midday", "weekly-review",
                                                           "task-complete"))
    parser.add_argument("--day", type=date.fromisoformat, default=date.today(), help="local day (defaults to today)")
    parser.add_argument("--receipt", type=Path, help="a completed profile review saved in the workspace")
    parser.add_argument("--read", type=Path, help="the live profile inventory read for this pass")
    args = parser.parse_args()
    try:
        result = review(args.workspace, args.browser, args.profile, args.ritual, args.day, args.receipt, args.read)
    except (OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f"tab review: {exc}\n")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
