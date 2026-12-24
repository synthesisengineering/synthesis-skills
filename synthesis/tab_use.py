"""Private, machine-local declarations of which work still needs a browser tab."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
import re
import sqlite3
import struct
import subprocess
import sys
import time

from synthesis import board, paths, rituals

RETIRED = 2  # The browser restarted. The page's fate is unknown.


def browser_instance(browser):
    """Identify a single local Mac browser process without opening it or reading its windows."""
    app = {"chrome": "Google Chrome", "safari": "Safari"}.get(browser)
    if not app or sys.platform != "darwin":
        raise ValueError("a verified browser lifetime is unavailable here; take a profile hold")
    uid = str(os.getuid())
    opts = dict(capture_output=True, text=True, timeout=5, env={"LC_ALL": "C", "TZ": "UTC"})
    matches = []
    try:
        lookup = subprocess.run(["/usr/bin/pgrep", "-x", "-u", uid, app], **opts)
        pids = lookup.stdout.split()
        if lookup.returncode > 1:  # it could not list the processes, which is not that there is none
            raise PermissionError(lookup.stderr)
        if lookup.returncode or not pids or not all(pid.isdecimal() for pid in pids):
            raise ValueError("cannot find the main browser process; take a profile hold")
        proc = subprocess.run(["/bin/ps", "-ww", "-p", ",".join(pids), "-o", "uid=", "-o", "pid=",
                               "-o", "lstart=", "-o", "comm="], **opts)
        for line in proc.stdout.splitlines():
            fields = line.split(None, 7)
            if (len(fields) == 8 and fields[0] == uid and fields[1] in pids
                    and fields[7].endswith(f"/{app}.app/Contents/MacOS/{app}")):
                matches.append(" ".join(fields[1:7]))
        failed = proc.returncode
    except PermissionError:  # a harness's sandbox runs no process lister: Chrome's own lock names its process (`<host>-<pid>`)
        try:
            lock = os.readlink(os.path.expanduser("~/Library/Application Support/Google/Chrome/SingletonLock")) if browser == "chrome" else ""
            failed, matches = 0, [_launched(int(lock.rpartition("-")[2]), app)]
        except (OSError, ValueError):
            failed = 1
    if failed or len(matches) != 1:
        raise ValueError("cannot identify one running browser lifetime; take a profile hold")
    return hashlib.sha256(matches[0].encode()).hexdigest()


def _launched(pid, app):
    """`<pid> <start>` of this account's process that runs `app`, worded as `ps` words them, so a chat inside a sandbox and
    one outside name the same lifetime; a ValueError where that process runs something else or has ended. The kernel is
    asked for the one process by its number (kern.proc.pid.<pid>), which both harnesses' sandboxes allow."""
    import ctypes  # 5 ms the hook, which loads this module, never needs
    asked, size, told = (ctypes.c_int * 4)(1, 14, 1, pid), ctypes.c_size_t(648), ctypes.create_string_buffer(648)  # its answer: a kinfo_proc
    if (ctypes.CDLL(None).sysctl(asked, 4, told, ctypes.byref(size), None, 0) or size.value != 648
            or told.raw[243:260].split(b"\0")[0] != app.encode() or struct.unpack_from("<I", told, 392)[0] != os.getuid()):
        raise ValueError(f"process {pid} is not this account's {app}")
    began = time.gmtime(struct.unpack_from("<q", told)[0])
    return f"{pid} {time.strftime('%a %b', began)} {began.tm_mday} {time.strftime('%H:%M:%S %Y', began)}"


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


def record():
    return paths.board() / "browser-tabs" / "usage.sqlite3"


@contextmanager
def ledger(write=False):
    path = record()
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
BATCH, GO, CLOSE, LIST = "browser_batch", "navigate", "tabs_close_mcp", "tabs_context_mcp"
STEP = re.compile(r"\[([a-z_]+)(?::[a-z_]+)?\] ")  # a batch step's own part opens with its tool's name
# The extension's own words, as its results read in the records: the tab context after a call's words, a close, a group
# that is gone, the tab a navigation opened, and the group a navigation that names no tab calls for first.
RAN = re.compile(r"\r?\n\r?\nTab Context:\r?\n- Executed on tabId: ([1-9][0-9]{0,9})(?:\r?\n|$)")
LEFT = re.compile(r"\r?\n\r?\nTab Context:\r?\n- Available tabs:")
CLOSED = re.compile(r"Closed tab ([1-9][0-9]{0,9})\. (?:Group is now empty \(auto-removed\)\.|[1-9][0-9]* tab\(s\) remain\.)")
GONE = ("This session's tab group no longer exists. Its tabs were closed or moved out of the group, and a moved tab may "
        "still be open. Use createIfEmpty: true to create a new group.")
OPENED = re.compile(r"Opened in tab ([1-9][0-9]{0,9})\. Close it with tabs_close_mcp when you're done\.")
FRONT = re.compile(r"\r?\nTab context \(from front-loaded tabs_context_mcp\):\r?\n([^\r\n]+)\r?\n"
                   r"Tabs in this group were opened for this task and are yours to clean up[^\r\n]*")
REUSED = (None,)  # a navigation that names no tab went to one its group already had, so it opened none
NEWTAB = "chrome://newtab/"  # the page of a tab the extension opened and nothing has used yet, as its listing gives it
GROUP = re.compile(r'tabGroupId\\*"\s*:\s*([0-9]+)')  # a group's number wherever a result holds it, quoted to any depth
UNCERTAIN = "Chrome registration needs a verified local profile and creation result. Check the tab manually. Keep it open if unsure."
REGISTERED = "New Chrome tabs recorded. Read synthesis tabs mine before finishing the task. Keep needed pages open."
AWAITED = ("A reserved close awaits a group listing. After the close result arrives, call tabs_context_mcp once, outside a "
           "batch and without createIfEmpty. Chrome's own results then confirm the close.")
CONFIRMED = "Chrome's close result and a later group listing confirm the reserved tab closed. The close is recorded."
UNCONFIRMED = ("Chrome's own results do not confirm a reserved close. The reservation stands. Inspect the tab, or confirm "
               "its absence with a complete read.")


def _texts(result):
    """A result's text parts, as the extension wrote them."""
    content = result.get("content")
    return [str(p.get("text", "")) for p in content if isinstance(p, dict) and p.get("type") == "text"] if isinstance(content, list) else []


def _group(text):
    """(the tab numbers, the object) of a group listing as the extension writes it, in JSON. None for any other text."""
    try:
        group = json.loads(text)
        numbers = [tab["tabId"] for tab in group["availableTabs"]]
    except (ValueError, KeyError, TypeError):
        return None
    whole = type(group.get("tabGroupId")) is int and numbers and all(type(n) is int for n in numbers)
    return (numbers, group) if whole else None


def _went(given, result):
    """The tab a navigation on its own opened, from the words the extension adds after its tab context. With newTab it
    names the tab it opened. Naming no tab, it lists the group it called for first and says the group's tabs were opened
    for this task: a group of that one tab with no selected tab is one this call made (in the records every such
    listing, 210 of 210, was of a group not seen before, and every one with a selected tab, 61 of 61, of a group already
    there). A group already there makes the navigation REUSED. A result that reads any other way records nothing."""
    texts = _texts(result)
    ran = RAN.match(texts[1]) if len(texts) > 2 and texts[0].startswith("Navigated to ") and not result.get("is_error") else None
    if not ran:
        return ()
    if given.get("newTab") is True:
        said = [m for m in map(OPENED.fullmatch, texts[2:]) if m]
        return (int(ran[1]),) if len(said) == 1 and said[0][1] == ran[1] else ()
    said = [m for m in map(FRONT.fullmatch, texts[2:]) if m]
    group = _group(said[0][1]) if len(said) == 1 else None
    if not group:
        return ()
    if "selectedTabId" in group[1] or len(group[0]) != 1:
        return REUSED
    return (int(ran[1]),) if group[0] == [int(ran[1])] else ()


def _closed(given, result):
    """The tab a close call closed: the extension's words for the very tab the call named, then the tabs left."""
    texts = _texts(result)
    said = CLOSED.fullmatch(texts[0]) if len(texts) > 1 and LEFT.match(texts[1]) and not result.get("is_error") else None
    return (int(said[1]),) if said and type(given.get("tabId")) is int and int(said[1]) == given["tabId"] else ()


def _listed(result):
    """The tabs a listing of the chat's own group holds: the numbers in the extension's JSON and in the tab context
    after it, or none where it says the group no longer exists. () for a result that reads any other way."""
    texts = _texts(result)
    if result.get("is_error") or not texts:
        return ()
    if texts[0] == GONE:
        return frozenset()
    group = _group(texts[0])
    if not group or len(texts) < 2 or not LEFT.match(texts[1]):
        return ()
    return frozenset(group[0]) | {int(n) for n in re.findall(r"tabId ([1-9][0-9]{0,9}):", texts[1])}


def _first(given, result, new):
    """The first tab of a group that a listing made, where its call asked for a group if the chat had none. `result` is
    a listing `_listed` accepts and `new` the group numbers no earlier result in the record holds. The group is one this
    call made when it holds one tab, at the browser's new-tab page, names no selected tab and has a number in `new`. In
    the records all 175 such listings met each test, and all 30 of a group already there named a selected tab."""
    numbers, group = _group(_texts(result)[0])
    made = (given.get("createIfEmpty") is True and len(numbers) == 1 and "selectedTabId" not in group
            and group["availableTabs"][0].get("url") == NEWTAB and str(group["tabGroupId"]) in new)
    return tuple(numbers) if made else ()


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
    if result.get("is_error") or not isinstance(steps, list):
        return ()
    names = [s.get("name") if isinstance(s, dict) else None for s in steps]
    texts = _texts(result)
    last = RAN.match(texts[-1]) if texts else None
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
    Each call's answer is what its own result shows and where the call stands in the record. A creating call shows the
    numbers of the tabs it created: none when its result shows no creation to trust. A close shows the tab it closed and
    a listing the tabs its group holds, then the first tab of a group it made. A listing stands where it was called, and
    any other call where it was answered."""
    from synthesis import guards
    calls, asked, answered, groups, new = {key: [] for key in expected}, {}, {}, set(), {}
    for at, line in enumerate(guards._tail(record)):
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
                asked[b["id"]] = at
            if entry.get("type") == "user" and b.get("type") == "tool_result":
                here = set(GROUP.findall(guards._said(b, ""))) if "tabGroupId" in line else set()
                if b.get("tool_use_id") in calls:
                    calls[b["tool_use_id"]].append(b)
                    answered[b["tool_use_id"]] = at
                    new[b["tool_use_id"]] = here - groups  # the group numbers this result is the first to hold
                groups |= here
    results = {}
    for key, pair in calls.items():
        if not any(isinstance(item, dict) for item in pair):
            continue
        kind, found, first = expected[key], (), ()
        if (len(pair) == 2 and isinstance(pair[0], tuple) and pair[0][0] == guards.BROWSER + kind
                and isinstance(pair[1], dict)):
            given, result = pair[0][1], pair[1]
            if kind == BATCH:
                found = _batch_created(given, result)
            elif kind == LIST:
                found = _listed(result)
                first = _first(given, result, new[key]) if found and isinstance(given, dict) else ()
            elif kind in (GO, CLOSE):
                found = (_went if kind == GO else _closed)(given, result) if isinstance(given, dict) else ()
            else:
                match = re.match(r"Created new tab\. Tab ID: ([1-9][0-9]{0,9})\r?\n\r?\nTab Context:\r?\n"
                                 r"- Executed on tabId: \1(?:\r?\n|$)", guards._said(result, ""))
                if match and not result.get("is_error"):
                    found = (int(match[1]),)
        results[key] = found, (asked if kind == LIST else answered).get(key, 0), first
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


def _reserved(db, scope, tab, me):
    """The identifier of this chat's own close reservation on a tab, if it holds one."""
    row = db.execute("SELECT r.read_id FROM tabs AS t JOIN reservations AS r ON r.scope=t.scope AND r.tab=t.tab "
                     "WHERE t.scope=? AND t.tab=? AND t.closer=?", (scope, tab, me)).fetchone()
    return row and row[0]


def chrome_receipts(payload, config, tool="", uses=None):
    """Observe only after the call passes the guard. A pending creation confers no ownership. The extension says a tab
    missing from a chat's group may still be open, so a listing alone never confirms a close. A close is confirmed for
    the chat that reserved that tab, never for a helper: the extension's own result names the tab it closed, and a
    listing called after that result no longer holds it, both in the browser lifetime the tab was recorded in. A
    listing that asks for a group if the chat has none is read as a creation too: for the first tab of a group it made."""
    from synthesis import guards
    name = tool[len(guards.BROWSER):] if tool.startswith(guards.BROWSER) else ""
    given = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    me, agent = paths.session_id(payload), payload.get("agent_id") or ""
    with ledger() as db:
        waiting = db is not None and db.execute("SELECT 1 FROM sqlite_master WHERE name='creating'").fetchone()
        rows = db.execute("SELECT call, name, stamp, instance FROM creating WHERE session=? AND agent=?",
                          (me, agent)).fetchall() if waiting else []
        closing = waiting and me and name == CLOSE and not agent and db.execute(
            "SELECT 1 FROM tabs WHERE closer=? LIMIT 1", (me,)).fetchone()
    awaits = name == LIST and any(row[1] == CLOSE for row in rows)  # the listing a reserved close waits for
    begin = bool(name in CREATE_TOOLS or name == BATCH and _creates(given) or closing or awaits
                 or name == LIST and given.get("createIfEmpty") is True  # it may make the first tab of a new group
                 or name == GO and uses and given.get("url") not in ("back", "forward")  # a local profile's page call
                 and (given.get("newTab") is True or given.get("tabId") is None))
    if not (begin or rows or uses):
        return ""
    route = _chrome_route(payload, config)
    if not route:
        if uses:
            raise ValueError("Verify the selected local Chrome profile before using the page")
        return UNCONFIRMED if closing else UNCERTAIN if rows or name != LIST else ""  # a listing alone says nothing
    record, scope, stamp, selection, current = route
    results = _created(record, {row[0]: row[1] for row in rows}) if rows else {}
    instance = browser_instance("chrome")
    notices, closes, listed = set(), [], []
    drop = "DELETE FROM creating WHERE session=? AND agent=? AND call=? AND stamp=? AND instance=?"
    with ledger(write=True) as db:
        if paths.read_json(selection) != current:
            if uses:
                raise ValueError("Chrome selection changed before registration. Select the profile again")
            return UNCERTAIN
        for call, kind, original, run in rows:
            found, at, first = results.get(call, (None, 0, ())) if original == stamp and instance == run else ((), 0, ())
            if found is None and tool:  # its result is not in the record yet
                notices.update(() if kind in (CLOSE, LIST) else (UNCERTAIN,))
                continue
            if kind == CLOSE and found:  # its row waits for a listing called after its result
                closes.append((call, original, run, found[0], at))
                continue
            if not db.execute(drop, (me, agent, call, original, run)).rowcount:
                continue
            if kind in (CLOSE, LIST):
                listed += [(at, found)] if isinstance(found, frozenset) else []
                notices.update((UNCONFIRMED,) if kind == CLOSE else ())
                found = first or REUSED  # a listing records the first tab of a group it made, and says nothing otherwise
            # A batch can create several. No trusted number records nothing, and a reused tab was not created.
            for number in () if found == REUSED else found or (0,):
                try:
                    tab = target(run, number)
                    if db.execute("SELECT 1 FROM tabs WHERE scope=? AND tab=?", (scope, tab)).fetchone():
                        notices.add(UNCERTAIN)
                        continue
                    change(db, "opened", scope, tab, me, _task(db, me, agent, scope, tab))
                    notices.add(REGISTERED)
                except ValueError:
                    notices.add(UNCERTAIN)
        for call, original, run, number, at in closes:
            tab = f"{run}/{number}"
            read_id, later = _reserved(db, scope, tab, me), [tabs for where, tabs in listed if where > at]
            if read_id and not later:
                notices.update(() if name == LIST else (AWAITED,))  # the listing this call makes is read at the next event
                continue
            db.execute(drop, (me, agent, call, original, run))  # a reservation this chat no longer holds ends the wait
            try:
                if read_id and not any(number in tabs for tabs in later):
                    change(db, "closed", scope, tab, me, None, read_id=read_id)
                    notices.add(CONFIRMED)
                elif read_id:  # a later listing still holds the tab
                    notices.add(UNCONFIRMED)
            except ValueError:
                notices.add(UNCONFIRMED)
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
        if closing:  # a close is followed only on the very tab this chat reserved
            begin = type(given.get("tabId")) is int and bool(_reserved(db, scope, f"{instance}/{given['tabId']}", me))
        if begin:
            key = payload.get("tool_use_id") or ""
            if re.fullmatch(r"[A-Za-z0-9_-]{1,160}", key):
                db.execute("INSERT OR IGNORE INTO creating VALUES(?,?,?,?,?,?)", (me, agent, key, name, stamp, instance))
                notices.update((AWAITED,) if closing else ())
            elif name != LIST or awaits:  # a listing alone says nothing
                notices.add(UNCONFIRMED if closing or awaits else UNCERTAIN)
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
