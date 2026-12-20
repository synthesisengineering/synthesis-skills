"""Private, machine-local declarations of which work still needs a browser tab."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys

from synthesis import board, paths, rituals

RETIRED = 2  # The browser restarted. The page's fate is unknown.


def browser_instance(browser):
    """Identify a single local Mac browser process without opening it or reading its windows."""
    app = {"chrome": "Google Chrome", "safari": "Safari"}.get(browser)
    if not app or sys.platform != "darwin":
        raise ValueError("a verified browser lifetime is unavailable here; take a profile hold")
    uid = str(os.getuid())
    opts = dict(capture_output=True, text=True, timeout=5, env={"LC_ALL": "C", "TZ": "UTC"})
    lookup = subprocess.run(["/usr/bin/pgrep", "-x", "-u", uid, app], **opts)
    pids = lookup.stdout.split()
    if lookup.returncode or not pids or not all(pid.isdecimal() for pid in pids):
        raise ValueError("cannot find the main browser process; take a profile hold")
    proc = subprocess.run(["/bin/ps", "-ww", "-p", ",".join(pids), "-o", "uid=", "-o", "pid=",
                           "-o", "lstart=", "-o", "comm="], **opts)
    matches = []
    for line in proc.stdout.splitlines():
        fields = line.split(None, 7)
        if (len(fields) == 8 and fields[0] == uid and fields[1] in pids
                and fields[7].endswith(f"/{app}.app/Contents/MacOS/{app}")):
            matches.append(" ".join(fields[1:7]))
    if proc.returncode or len(matches) != 1:
        raise ValueError("cannot identify one running browser lifetime; take a profile hold")
    return hashlib.sha256(matches[0].encode()).hexdigest()


def scope_id(browser, profile):
    if browser not in ("chrome", "safari") or not isinstance(profile, str) or not profile.strip():
        raise ValueError("a verified browser and profile are required")
    # Projects sharing a profile must see each other's holds. Store no account name or page address.
    device = json.dumps([rituals.host(), browser], ensure_ascii=False).encode()
    return hashlib.sha256(device).hexdigest() + "." + hashlib.sha256(profile.encode()).hexdigest()


def target(instance, tab):
    if instance is None and tab is None:
        return ""  # a tool unable to identify its tab can still protect the whole profile
    if not (isinstance(instance, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", instance)
            and type(tab) is int and 0 < tab < 2**31):
        raise ValueError("use the common browser lifetime and a native browser.tabs ID together")
    return f"{instance}/{tab}"


@contextmanager
def ledger(write=False):
    path = paths.board() / "browser-tabs" / "usage.sqlite3"
    if write:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = sqlite3.connect(path)
    else:
        try:
            path.stat()
        except FileNotFoundError:
            yield None
            return
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if write and not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reservations'").fetchone():
            db.execute("CREATE TABLE IF NOT EXISTS tabs (scope TEXT, tab TEXT, opener TEXT, closer TEXT DEFAULT '', "
                       "closed INTEGER DEFAULT 0, PRIMARY KEY(scope, tab))")
            db.execute("CREATE INDEX IF NOT EXISTS native_tab ON tabs(tab) WHERE tab<>''")
            db.execute("CREATE TABLE IF NOT EXISTS use (scope TEXT, tab TEXT, session TEXT, task TEXT, "
                       "PRIMARY KEY(scope, tab, session, task))")
            db.execute("CREATE TABLE IF NOT EXISTS creating (session TEXT, agent TEXT, call TEXT, name TEXT, "
                       "stamp TEXT, instance TEXT, PRIMARY KEY(session, agent, call))")
            db.execute("CREATE TABLE IF NOT EXISTS reservations (scope TEXT, tab TEXT, read_id TEXT, PRIMARY KEY(scope, tab))")
            db.commit()  # rejecting the first operation must not roll back the schema
            db.execute("BEGIN IMMEDIATE")
        yield db
        if write:
            db.commit()
    finally:
        db.close()


def owned(db, me):
    if db is None:
        return []
    # A reader may finish after the opener has left. Recover that review from the
    # same snapshot as the holds, without taking a reservation or exposing the reader.
    rows = db.execute("SELECT scope, tab, task, 'using' FROM use WHERE session=? UNION ALL "
                      "SELECT scope, tab, NULL, 'closing' FROM tabs WHERE closer=? UNION ALL "
                      "SELECT scope, tab, NULL, 'review' FROM tabs AS t "
                      "WHERE opener=? AND tab<>'' AND closer='' AND closed=0 AND NOT EXISTS "
                      "(SELECT 1 FROM use AS u WHERE u.scope=t.scope AND u.tab IN ('',t.tab)) "
                      "ORDER BY 1, 2, 3", (me, me, me))
    return [dict(scope=scope, tab=tab, task=task, action=action) for scope, tab, task, action in rows]


def other_profile(db, scope, tab):
    """A different spelling for a profile must not create a second owner of the same physical tab."""
    return tab and db.execute("SELECT 1 FROM tabs WHERE tab=? AND scope<>? AND scope LIKE ? LIMIT 1",
                              (tab, scope, scope.partition(".")[0] + ".%")).fetchone()


def status(db, scope, tab):
    if db is None:
        return {"state": "unknown"}
    if other_profile(db, scope, tab):
        return {"state": "profile-mismatch"}
    row = db.execute("SELECT opener, closer, closed FROM tabs WHERE scope=? AND tab=?", (scope, tab)).fetchone()
    holders = db.execute("SELECT DISTINCT session FROM use WHERE scope=? AND tab IN ('', ?) ORDER BY session",
                         (scope, tab)).fetchall()
    # An empty opener is a borrowed tab. NULL means a holder handed the page to the person.
    if holders:
        result = {"state": "held", "owners": [board.short_name(owner) for owner, in holders]}
        if row and row[0] is None:
            result["kept"] = True
        return result
    if row is None:
        return {"state": "unknown"}
    opener, closer, closed = row
    if opener is None:
        return {"state": "kept"}
    if closer:
        return {"state": "closing", "owners": [board.short_name(closer)]}
    if closed == RETIRED:
        return {"state": "retired"}
    return {"state": "closed" if closed else "released" if opener else "borrowed"}


def change(db, action, scope, tab, me, task, *, read_id=None):
    if not me:
        raise ValueError("an owning harness session is required")
    if not tab and action not in ("hold", "finish"):
        raise ValueError("this operation needs the exact tab")
    if action in ("opened", "hold", "finish", "keep"):
        if not isinstance(task, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task):
            raise ValueError("give the task's opaque reference; keep its description in the project")
    elif task is not None:
        raise ValueError("only opened, hold, finish and keep take a task reference")
    key = (scope, tab)
    if other_profile(db, *key):
        raise ValueError("this native tab is recorded under a different profile; verify its scope")
    row = db.execute("SELECT opener, closer, closed FROM tabs WHERE scope=? AND tab=?", key).fetchone()
    if action in ("opened", "hold"):
        if row and (row[1] or row[2]):
            raise ValueError("a close is reserved or the browser confirmed this tab closed")
        if not tab and db.execute("SELECT 1 FROM tabs WHERE scope=? AND closer<>'' LIMIT 1", (scope,)).fetchone():
            raise ValueError("a close is reserved in this profile; re-read it before taking a profile hold")
        if action == "opened" and row and row[0] != me:
            raise ValueError("an existing or borrowed tab cannot be claimed as newly opened")
        db.execute("INSERT OR IGNORE INTO tabs(scope,tab,opener) VALUES(?,?,?)", (*key, me if action == "opened" else ""))
        db.execute("INSERT OR IGNORE INTO use VALUES(?,?,?,?)", (*key, me, task))
    elif action in ("finish", "keep"):
        if action == "keep" and (not row or row[1] or row[2]):
            raise ValueError("a handoff requires an open tab with an active task")
        changed = db.execute("DELETE FROM use WHERE scope=? AND tab=? AND session=? AND task=?", (*key, me, task))
        if not changed.rowcount:
            raise ValueError("this session has no such active task on this tab or profile")
        if action == "keep":
            db.execute("UPDATE tabs SET opener=NULL WHERE scope=? AND tab=?", key)
    elif action == "reserve":
        if not row or (row[1] != me and status(db, *key)["state"] != "released"):
            raise ValueError("only an agent-opened tab released by every holder can be reserved")
        db.execute("UPDATE tabs SET closer=? WHERE scope=? AND tab=?", (me, *key))
        read_id = os.urandom(16).hex()
        db.execute("INSERT OR REPLACE INTO reservations VALUES(?,?,?)", (*key, read_id))
        return dict(status(db, *key), read_id=read_id)
    elif action == "retire":
        if not row or (row[1] or row[0]) != me or status(db, *key)["state"] not in ("released", "closing"):
            raise ValueError("only your pending review or close can be retired after a restart")
        db.execute("UPDATE tabs SET closer='', closed=? WHERE scope=? AND tab=?", (RETIRED, *key))
    elif action in ("cancel", "closed"):
        if not row or row[1] != me:
            raise ValueError("only the session that reserved this close can finish it")
        if action == "closed" and not (isinstance(read_id, str) and db.execute(
                "SELECT 1 FROM reservations WHERE scope=? AND tab=? AND read_id=?", (*key, read_id)).fetchone()):
            raise ValueError("the reservation changed or is missing; reserve again and take a fresh read")
        db.execute("UPDATE tabs SET closer='', closed=? WHERE scope=? AND tab=?", (int(action == "closed"), *key))
    else:
        raise ValueError("unknown tab action")
    if action in ("cancel", "closed", "retire"):
        db.execute("DELETE FROM reservations WHERE scope=? AND tab=?", key)
    return status(db, *key)


CREATE_TOOLS = ("tabs_create", "tabs_create_mcp")
BATCH = "browser_batch"
STEP = re.compile(r"\[([a-z_]+)(?::[a-z_]+)?\] ")  # a batch step's own part opens with its tool's name
UNCERTAIN = "Chrome registration needs a verified local profile and creation result. Check the tab manually. Keep it open if unsure."
REGISTERED = "New Chrome tabs recorded. Read synthesis tabs mine before finishing the task. Keep needed pages open."


def _creates(given):
    """Whether a batch holds a step that creates a tab."""
    steps = given.get("actions") if isinstance(given, dict) else None
    return isinstance(steps, list) and any(isinstance(s, dict) and s.get("name") in CREATE_TOOLS for s in steps)


def _batch_created(given, result):
    """The tabs a batch created, read by position. The bridge writes one text part for each step, opening with the
    step's own tool name in brackets, then the tab context (1,843 of 1,844 clean batch results in 60 days of records).
    A page's words sit inside a reading step's own part, so a creating step's part holds the extension's words alone.
    A result that reads any other way records nothing."""
    steps = given.get("actions") if isinstance(given, dict) else None
    content = result.get("content")
    if result.get("is_error") or not isinstance(steps, list) or not isinstance(content, list):
        return ()
    names = [s.get("name") if isinstance(s, dict) else None for s in steps]
    texts = [str(p.get("text", "")) for p in content if isinstance(p, dict) and p.get("type") == "text"]
    last = re.match(r"\r?\n\r?\nTab Context:\r?\n- Executed on tabId: ([1-9][0-9]{0,9})(?:\r?\n|$)", texts[-1]) if texts else None
    own = [(m[1], text) for text in texts[:-1] for m in (STEP.match(text),) if m]
    if not last or [name for name, _ in own] != names:
        return ()
    found = [re.fullmatch(r"\[[a-z_]+\] Created new tab\. Tab ID: ([1-9][0-9]{0,9})", text)
             for name, text in own if name in CREATE_TOOLS]
    numbers = tuple(int(m[1]) for m in found if m)
    if not found or len(numbers) != len(found) or len(set(numbers)) != len(numbers):
        return ()
    return numbers if names[-1] not in CREATE_TOOLS or int(last[1]) == numbers[-1] else ()


def _created(record, expected):
    """Read one bounded transcript tail for all calls. Require an ordered pair, never quoted page content. Claude Code
    records the extension's words and its tab context as two text parts: they are read as written, with nothing between.
    Each call's answer is the numbers of the tabs it created: none when its result shows no creation to trust."""
    from synthesis import guards
    calls = {key: [] for key in expected}
    for line in guards._tail(record):
        if '"tool_result"' not in line and '"tool_use"' not in line:
            continue
        try:
            entry = json.loads(line)
            content = entry["message"]["content"]
        except (KeyError, ValueError, TypeError):
            continue
        for b in content if isinstance(content, list) else ():
            if not isinstance(b, dict):
                continue
            if entry.get("type") == "assistant" and b.get("type") == "tool_use" and b.get("id") in calls:
                calls[b["id"]].append((b.get("name"), b.get("input")))
            if entry.get("type") == "user" and b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                calls[b["tool_use_id"]].append(b)
    results = {}
    for key, pair in calls.items():
        if not any(isinstance(item, dict) for item in pair):
            continue
        results[key] = ()
        if (len(pair) != 2 or not isinstance(pair[0], tuple) or pair[0][0] != guards.BROWSER + expected[key]
                or not isinstance(pair[1], dict)):
            continue
        if expected[key] == BATCH:
            results[key] = _batch_created(pair[0][1], pair[1])
            continue
        match = re.match(r"Created new tab\. Tab ID: ([1-9][0-9]{0,9})\r?\n\r?\nTab Context:\r?\n"
                         r"- Executed on tabId: \1(?:\r?\n|$)", guards._said(pair[1], ""))
        if match and not pair[1].get("is_error"):
            results[key] = (int(match[1]),)
    return results


def _chrome_route(payload, config):
    """Bind a verified extension selection, its local profile and the agent's own record."""
    from synthesis import guards
    found = guards._browser_workspace(config, payload.get("cwd") or "", payload)
    if not found:
        return None
    meta = found[1]
    profile, device = meta.get("local_tab_profile"), meta.get("device")
    if not isinstance(profile, str) or not profile.strip() or not device:
        return None
    spaces = config["browser_routing"]["workspaces"]
    for route in spaces.values():
        if isinstance(route, dict) and route.get("local_tab_profile"):
            if (route.get("device") == device) != (route["local_tab_profile"] == profile):
                return None
    held, home = guards._seat("tabs_create_mcp", {}, spaces, found, config, payload)
    if held:
        return None
    me, agent = paths.session_id(payload), payload.get("agent_id") or ""
    selection = guards._selection(home)
    current = paths.read_json(selection)
    if not (me and current.get("session") == me and current.get("agent", "") == agent and current.get("confirmed")
            and current.get("device") == device and current.get("call") and current.get("home", "") == home):
        return None
    main = payload.get("transcript_path") or ""
    root = os.path.join(home, "projects") if home else paths.transcript_roots()["claude-code"]
    if not paths.inside(paths.resolved(main), paths.resolved(root)) or os.path.basename(main) != f"{me}.jsonl":
        return None
    record, held = guards._own_record(payload, home)
    if held or not record:
        return None
    scope = scope_id("chrome", profile)
    stamp = json.dumps([current, scope, os.path.realpath(record)], sort_keys=True)
    return record, scope, hashlib.sha256(stamp.encode()).hexdigest(), selection, current


def chrome_uses(payload, config, tool):
    """Protect page calls on verified local devices. Listing tabs never borrows the list."""
    from synthesis import guards
    if not tool.startswith(guards.BROWSER):
        return {}
    steps = guards._browser_inputs(tool[len(guards.BROWSER):], payload.get("tool_input") or {})
    uses = {}
    for name, given in steps:
        reading = name in guards.READS or name == "computer" and given.get("action") == "screenshot"
        if not (reading or name in guards.PUTS or name in ("computer", "navigate", "resize_window",
                                                           "read_network_requests", "read_console_messages", "gif_creator")):
            continue
        number = given.get("tabId")
        if type(number) is not int or not 0 < number < 2**31:
            number = None
        uses[number] = reading and uses.get(number, True)
    if uses:
        found = guards._browser_workspace(config, payload.get("cwd") or "", payload)
        if not found or not found[1].get("local_tab_profile"):
            return {}
    return uses


def _task(db, me, agent, scope, tab):
    """One hold per active reader. A late finish cannot release the same reader's next visit."""
    prefix = "chrome-" + hashlib.sha256(json.dumps([me, agent]).encode()).hexdigest()[:24] + "-"
    active = db.execute("SELECT task FROM use WHERE session=? AND scope=? AND tab=? AND task GLOB ?",
                        (me, scope, tab, prefix + "*")).fetchone()
    return active[0] if active else prefix + os.urandom(12).hex()


def chrome_receipts(payload, config, tool="", uses=None):
    """Observe only after the call passes the guard. A pending creation confers no ownership."""
    from synthesis import guards
    name = tool.removeprefix(guards.BROWSER)
    begin = tool.startswith(guards.BROWSER) and (name in CREATE_TOOLS
                                                 or name == BATCH and _creates(payload.get("tool_input")))
    me, agent = paths.session_id(payload), payload.get("agent_id") or ""
    with ledger() as db:
        waiting = db is not None and db.execute("SELECT 1 FROM sqlite_master WHERE name='creating'").fetchone()
        rows = db.execute("SELECT call, name, stamp, instance FROM creating WHERE session=? AND agent=?",
                          (me, agent)).fetchall() if waiting else []
    if not (begin or rows or uses):
        return ""
    route = _chrome_route(payload, config)
    if not route:
        if uses:
            raise ValueError("Verify the selected local Chrome profile before using the page")
        return UNCERTAIN
    record, scope, stamp, selection, current = route
    results = _created(record, {row[0]: row[1] for row in rows}) if rows else {}
    instance = browser_instance("chrome")
    notices = set()
    with ledger(write=True) as db:
        if paths.read_json(selection) != current:
            if uses:
                raise ValueError("Chrome selection changed before registration. Select the profile again")
            return UNCERTAIN
        for call, _, original, run in rows:
            found = results.get(call) if original == stamp and instance == run else ()
            if found is None:
                notices.add(UNCERTAIN)
                if tool:
                    continue
            if not db.execute("DELETE FROM creating WHERE session=? AND agent=? AND call=? AND stamp=? AND instance=?",
                              (me, agent, call, original, run)).rowcount:
                continue
            for number in found or (0,):  # a batch can create several; no trusted number records nothing
                try:
                    tab = target(run, number)
                    if db.execute("SELECT 1 FROM tabs WHERE scope=? AND tab=?", (scope, tab)).fetchone():
                        notices.add(UNCERTAIN)
                        continue
                    change(db, "opened", scope, tab, me, _task(db, me, agent, scope, tab))
                    notices.add(REGISTERED)
                except ValueError:
                    notices.add(UNCERTAIN)
        for number, reading in (uses or {}).items():
            tab = target(instance, number) if number else ""
            # The reserving chat must still inspect this exact page before closing it.
            if tab and reading and not agent and db.execute(
                    "SELECT 1 FROM tabs WHERE scope=? AND tab=? AND closer=?", (scope, tab, me)).fetchone():
                notices.add("This tab is reserved for your final check. Cancel the reservation to resume work.")
                continue
            before = db.total_changes
            change(db, "hold", scope, tab, me, _task(db, me, agent, scope, tab))
            if db.total_changes > before and REGISTERED not in notices:
                notices.add("Chrome use recorded. Check synthesis tabs mine when finished.")
            if not tab:
                notices.add("The hold covers the whole profile because the page could not be identified.")
        if begin:
            key = payload.get("tool_use_id") or ""
            if re.fullmatch(r"[A-Za-z0-9_-]{1,160}", key):
                db.execute("INSERT OR IGNORE INTO creating VALUES(?,?,?,?,?,?)", (me, agent, key, name, stamp, instance))
            else:
                notices.add(UNCERTAIN)
    return " ".join(sorted(notices))


def native_session(session=""):
    me = paths.session_id()
    native = {os.environ[name] for name in ("CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "DSH_SESSION_ID", "MUSE_SESSION_ID")
              if os.environ.get(name)}
    if native != {me} or not me or (session and session != me):
        raise ValueError("tab coordination needs one unambiguous native chat identity")
    if os.environ.get("CODEX_THREAD_ID") == me:
        me = paths.codex_root(me) or me  # the parent chat can answer when its helper exits
    return me


def unconfirmed_close(db, scope, visible):
    """A missing tab cannot discharge this reviewer's interrupted close."""
    if db is not None:
        rows = db.execute("SELECT tab, closer FROM tabs WHERE scope=? AND closer<>'' ORDER BY tab", (scope,))
        for tab, closer in rows:
            if tab not in visible and closer == native_session():
                instance, number = tab.split("/")
                return {"kind": "browser.tabs", "instance": instance, "id": int(number)}


def missing_release(db, scope, visible, browser):
    """A tab can disappear before anyone reserves it. Only a fresh reservation can confirm that."""
    if db is None or not visible or "" in visible:
        return
    runs = {key.partition("/")[0] for key in visible}
    if len(runs) != 1:
        return
    instance = runs.pop()
    rows = db.execute("SELECT t.tab FROM tabs AS t WHERE scope=? AND tab GLOB ? AND opener<>'' "
                      "AND closer='' AND closed=0 AND NOT EXISTS "
                      "(SELECT 1 FROM use AS u WHERE u.scope=t.scope AND u.tab IN ('',t.tab)) ORDER BY t.tab",
                      (scope, instance + "/*"))
    for tab, in rows:
        if tab not in visible:
            if browser_instance(browser) != instance:
                raise ValueError("the browser restarted; read the profile again")
            return {"kind": "browser.tabs", "instance": instance, "id": int(tab.split("/")[1])}


def review_access(db, scope, tab, *, weekly):
    """Only the weekly reviewer can check its own reservation for a different opener."""
    me = native_session()
    opener, closer = db.execute("SELECT opener, closer FROM tabs WHERE scope=? AND tab=?", (scope, tab)).fetchone()
    if (closer and closer != me) or (opener != me and not (weekly and closer == me)):
        return "keep", None
    if not closer:
        return "review", None
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reservations'").fetchone():
        row = db.execute("SELECT read_id FROM reservations WHERE scope=? AND tab=?", (scope, tab)).fetchone()
        if row:
            return "closing", row[0]
    return "cancel", None  # interrupted reservation predating the independent read


def inventory(data, profile, *, single=False):
    """Share the identity checks between ritual review and close confirmation."""
    tabs = data.get("tabs")
    if not isinstance(tabs, list) or type(data.get("tab_count")) is not int or len(tabs) != data["tab_count"]:
        raise ValueError("tab count does not match the profile inventory")
    ids, keys, checked = set(), set(), []
    for tab in tabs:
        if (not isinstance(tab, dict) or not isinstance(tab.get("id"), str) or not tab["id"].strip()
                or tab["id"] in ids or tab.get("profile") != profile or tab.get("private") is not False):
            raise ValueError("every ordinary tab needs a unique window/tab identity in the verified profile")
        ids.add(tab["id"])
        native = tab.get("native", {})
        if not isinstance(native, dict):
            raise ValueError("expected a browser tab identity object")
        key = target(native.get("instance"), native.get("id")) if native.get("kind") == "browser.tabs" else ""
        if key and key in keys:
            raise ValueError("two inventory entries identify the same physical tab")
        keys.add(key)
        checked.append((tab, key))
    if not single:
        windows = data.get("window_tabs")
        if (not isinstance(windows, dict) or set(windows) != {"normal", "popup"}
                or not all(isinstance(group, list) for group in windows.values())):
            raise ValueError("read both normal and popup windows in the verified profile")
        observed = windows["normal"] + windows["popup"]
        if len(observed) != len(ids) or not all(isinstance(i, str) for i in observed) or set(observed) != ids:
            raise ValueError("normal and popup window reads must account for every tab exactly once")
    return checked


def _absence(args):
    """Check the final read outside the write lock. The transaction checks the reservation again."""
    from datetime import date
    from synthesis import sends
    if not args.read:
        raise ValueError("closed needs --read with a new inventory after the close")
    with args.read.open(encoding="utf-8") as stream:
        data = json.load(stream, object_pairs_hook=sends._unique, parse_constant=sends._no_number)
    scope = data.get("scope") if isinstance(data, dict) else None
    if (not isinstance(scope, dict) or scope.get("host") != rituals.host() or scope.get("browser") != args.browser
            or scope.get("profile") != args.profile or data.get("verified_profile") != args.profile
            or data.get("observed_on") != date.today().isoformat() or data.get("all_normal_windows") is not True
            or data.get("final_read") is not True):
        raise ValueError("a complete final read of this machine's verified profile is required")
    live = {key for _, key in inventory(data, args.profile)}
    if not all(key.partition("/")[0] == args.instance for key in live):
        raise ValueError("every remaining tab needs a native identity in this browser lifetime")
    if target(args.instance, args.tab) in live:
        raise ValueError("the reserved tab is still present; inspect it before taking further action")
    if target(args.instance, data.get("control_id")) not in live:
        raise ValueError("the final read must show a different known tab in the same profile")
    if browser_instance(args.browser) != args.instance:
        raise ValueError("the browser restarted; retire the old identity instead")
    return data.get("read_id")


def command(args):
    if args.read and args.action != "closed":
        raise ValueError("only closed uses a final inventory")
    if args.action == "instance":
        return {"instance": browser_instance(args.browser)}
    me = native_session(args.session)
    if args.tab is not None and args.action in ("opened", "hold", "keep", "reserve"):
        if browser_instance(args.browser) != args.instance:
            raise ValueError("the browser lifetime changed; read the tab again or hold the profile")
    if args.action == "retire" and browser_instance(args.browser) == args.instance:
        raise ValueError("the recorded browser is still running; verify the actual tab")
    read_id = _absence(args) if args.action == "closed" else None
    with ledger(args.action not in ("mine", "status")) as db:
        if args.action == "mine":
            return owned(db, me)
        scope = scope_id(args.browser, args.profile)
        tab = target(args.instance, args.tab)
        if args.action == "status":
            return status(db, scope, tab)
        return change(db, args.action, scope, tab, me, args.task, read_id=read_id)
