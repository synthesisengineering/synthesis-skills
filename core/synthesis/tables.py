"""Small tables on the board, kept as JSON and worked on with SQL in memory.

They were SQLite files until 5.78.0. A sandboxed agent writes on the board, and a program that opens such a file from
outside the sandbox does what the files beside it say: SQLite 3.45.1 deletes whatever file a planted `-journal` names, with
every right of the program that opened it (2026-12-24, a review). No SQLite is ever opened there now but an older release's
own file, once, to read it alone."""

from __future__ import annotations

import contextlib
import json
import time
from pathlib import Path

from synthesis import paths

OLD = (".sqlite3", ".sqlite")  # where a release before 5.78.0 kept the same tables, read until a change is kept here


def found(path: Path) -> Path | None:
    """The file these tables are in, or None where nothing was ever kept."""
    return next((p for p in (path, *map(path.with_suffix, OLD)) if p.is_file()), None)


@contextlib.contextmanager
def opened(path: Path, schema: str, write: bool = False, seconds: float = 5):
    """The tables of `path`, which `schema` makes, as a database in memory: None where there are none and none is written.
    With `write`, one process at a time, and what was changed is kept whole once the work ends without an error. A file
    that holds no such tables is an sqlite3.Error, never read as empty."""
    if not (write or found(path)):
        yield None
        return
    import sqlite3  # here alone: a turn's end loads this module where most chats have nothing kept
    with _alone(path, seconds) if write else contextlib.nullcontext(), contextlib.closing(sqlite3.connect(":memory:")) as db:
        db.executescript(schema)
        names, kept = _names(db), found(path)
        try:
            held = _older(kept, names) if kept and kept.suffix in OLD else json.loads(kept.read_text(encoding="utf-8")) if kept else {}
            for name, row in [(name, row) for name in names for row in held.get(name) or ()]:
                db.execute(f"INSERT INTO {name} VALUES ({','.join('?' * len(row))})", row)
        except (AttributeError, OverflowError, RecursionError, TypeError, ValueError) as exc:
            raise sqlite3.DatabaseError(f"{kept} holds no such tables ({exc})") from None
        db.commit()
        yield db
        db.commit()
        if write:
            rows = {name: [tuple(row) for row in db.execute(f"SELECT * FROM {name}")] for name in names}
            paths.write_bytes(path, json.dumps(rows).encode(), 0o600)


def _names(db) -> list:
    return [name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]


def _older(path: Path, names: list) -> dict:
    """The rows of an older release's file, read as it lies: by no journal or log beside it, and with no lock."""
    import sqlite3
    with contextlib.closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        return {name: db.execute(f"SELECT * FROM {name}").fetchall() for name in _names(db) if name in names}


@contextlib.contextmanager
def _alone(path: Path, seconds: float):
    """One writer of these tables at a time, waited for at most `seconds`."""
    import fcntl
    import sqlite3
    ends = time.monotonic() + seconds
    with paths.append(path.with_suffix(".lock"), 0o600) as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > ends:
                    raise sqlite3.OperationalError("another process is writing it") from None
                time.sleep(0.02)
        yield
