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
    from synthesis import rituals, tab_use  # noqa: E402
except ImportError as exc:
    print(f"Weekly tab review needs the synthesis runtime, which cannot be imported ({exc}). Install the core with this collection or run from the full checkout.", file=sys.stderr)
    sys.exit(2)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def read_record(path):
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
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


def task_step(db, tab, scope, profile_key, key):
    use = tab_use.status(db, profile_key, key)
    if not key or use["state"] not in ("released", "closing"):
        return "keep"
    state, read_id = tab_use.opener_review(db, profile_key, key)
    if state in ("keep", "cancel"):
        return state
    if tab_use.browser_instance(scope["browser"]) != key.partition("/")[0]:
        return "retire"
    # Evaluate content with exclusive access, or before requesting it. Never
    # turn a different chat's reservation into permission to close this page.
    safe = all(tab.get(flag) is False for flag in PROTECTION)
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
                and type(prior.get("reviewed")) is int and prior["reviewed"] >= 0):
            return dict(out, action="already-complete")
    if not inventory:
        return dict(out, action="read-tab" if single else "inventory")
    data = read_record(inventory)
    if (data.get("scope") != scope or data.get("verified_profile") != profile
            or data.get("observed_on") != day.isoformat() or (not single and data.get("all_normal_windows") is not True)):
        raise ValueError("a current complete read of this verified profile's ordinary windows is required")
    tabs = data.get("tabs")
    if not isinstance(tabs, list) or type(data.get("tab_count")) is not int or len(tabs) != data["tab_count"]:
        raise ValueError("tab count does not match the profile inventory")
    if single and len(tabs) != 1:
        raise ValueError("task completion reviews exactly one tab")
    ids = set()
    choices = []
    profile_key = tab_use.scope_id(browser, profile)
    native_ids = set()
    with tab_use.ledger() as db:
        for tab in tabs:
            if (not isinstance(tab, dict) or not text(tab.get("id")) or tab["id"] in ids
                    or tab.get("profile") != profile or tab.get("private") is not False):
                raise ValueError("every ordinary tab needs a unique window/tab identity in the verified profile")
            ids.add(tab["id"])
            native = tab.get("native") or {}
            if not isinstance(native, dict):
                raise ValueError("expected a browser tab identity object")
            key = tab_use.target(native.get("instance"), native.get("id")) if native.get("kind") == "browser.tabs" else ""
            if single:
                return dict(out, action=task_step(db, tab, scope, profile_key, key), tab=tab["id"])
            if key and key in native_ids:
                raise ValueError("two inventory entries identify the same physical tab")
            native_ids.add(key)
            use = tab_use.status(db, profile_key, key)
            action = next_step(tab, scope, use)
            if action != "keep":
                owners = {"owners": use["owners"]} if action in ("check-owner", "await-owner") else {}
                choices.append((action, tab["id"], owners))
    if choices:
        order = ("save", "close", "verify-save", "inspect", "check-owner", "ask", "await-owner")
        action, tab_id, owners = min(choices, key=lambda choice: order.index(choice[0]))
        return dict(out, action=action, tab=tab_id, **owners)
    if data.get("final_read") is not True:
        return dict(out, action="verify-profile")
    return dict(out, action="complete", reviewed=len(tabs))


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
