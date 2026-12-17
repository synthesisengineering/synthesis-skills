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
        if write:
            db.execute("CREATE TABLE IF NOT EXISTS tabs (scope TEXT, tab TEXT, opener TEXT, closer TEXT DEFAULT '', "
                       "closed INTEGER DEFAULT 0, PRIMARY KEY(scope, tab))")
            db.execute("CREATE INDEX IF NOT EXISTS native_tab ON tabs(tab) WHERE tab<>''")
            db.execute("CREATE TABLE IF NOT EXISTS use (scope TEXT, tab TEXT, session TEXT, task TEXT, "
                       "PRIMARY KEY(scope, tab, session, task))")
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


def change(db, action, scope, tab, me, task):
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
    elif action == "retire":
        if not row or (row[1] or row[0]) != me or status(db, *key)["state"] not in ("released", "closing"):
            raise ValueError("only your pending review or close can be retired after a restart")
        db.execute("UPDATE tabs SET closer='', closed=? WHERE scope=? AND tab=?", (RETIRED, *key))
    elif action in ("cancel", "closed"):
        if not row or row[1] != me:
            raise ValueError("only the session that reserved this close can finish it")
        db.execute("UPDATE tabs SET closer='', closed=? WHERE scope=? AND tab=?", (int(action == "closed"), *key))
    else:
        raise ValueError("unknown tab action")
    return status(db, *key)


def command(args):
    if args.action == "instance":
        return {"instance": browser_instance(args.browser)}
    me = paths.session_id()
    native = {os.environ[name] for name in ("CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "DSH_SESSION_ID", "MUSE_SESSION_ID")
              if os.environ.get(name)}
    if native != {me} or not me or (args.session and args.session != me):
        raise ValueError("tab coordination needs one unambiguous native chat identity")
    if os.environ.get("CODEX_THREAD_ID") == me:
        me = paths.codex_root(me) or me  # the parent chat can answer when its helper exits
    if args.tab is not None and args.action in ("opened", "hold", "keep", "reserve"):
        if browser_instance(args.browser) != args.instance:
            raise ValueError("the browser lifetime changed; read the tab again or hold the profile")
    if args.action == "retire" and browser_instance(args.browser) == args.instance:
        raise ValueError("the recorded browser is still running; verify the actual tab")
    with ledger(args.action not in ("mine", "status")) as db:
        if args.action == "mine":
            return owned(db, me)
        scope = scope_id(args.browser, args.profile)
        tab = target(args.instance, args.tab)
        if args.action == "status":
            return status(db, scope, tab)
        return change(db, args.action, scope, tab, me, args.task)
