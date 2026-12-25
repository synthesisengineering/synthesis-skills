"""The board's small tables (`synthesis/tables.py`): JSON on the disk, SQL in memory, and no SQLite file opened where a
sandboxed agent's shell writes, since what lies beside such a file is obeyed by whoever opens it."""

import contextlib
import json
import os
import sqlite3
import struct
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from synthesis import paths, tables

SCHEMA = "CREATE TABLE t (name TEXT PRIMARY KEY, n INTEGER); CREATE TABLE u (word TEXT);"


@pytest.fixture
def kept():
    """Where a record is kept: in the board, whose folder is there."""
    paths.board().mkdir(parents=True)
    return paths.board() / "record.json"


def _rows(path):
    with tables.opened(path, SCHEMA) as db:
        return None if db is None else db.execute("SELECT * FROM t ORDER BY name").fetchall()


def _older(path, rows=(("one", 1),)):
    """The record as a release before 5.78.0 left it."""
    old = path.with_suffix(".sqlite3")
    with contextlib.closing(sqlite3.connect(old)) as db, db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO t VALUES (?, ?)", rows)
    return old


def test_what_was_changed_is_kept_whole_and_read_back(kept):
    with tables.opened(kept, SCHEMA, write=True) as db:
        db.execute("INSERT INTO t VALUES ('ünï', 1)")
        db.execute("INSERT INTO t VALUES ('two', NULL)")
    with tables.opened(kept, SCHEMA, write=True) as db:
        db.execute("UPDATE t SET n = 2 WHERE name = 'two'")
        db.execute("INSERT INTO u VALUES ('x')")
    assert _rows(kept) == [("two", 2), ("ünï", 1)]
    assert json.loads(kept.read_text()) == {"t": [["ünï", 1], ["two", 2]], "u": [["x"]]}
    assert kept.stat().st_mode & 0o777 == 0o600 and kept.with_suffix(".lock").stat().st_mode & 0o777 == 0o600


def test_a_read_makes_nothing_and_says_where_nothing_was_ever_kept(kept):
    assert _rows(kept) is None and tables.found(kept) is None and not list(kept.parent.iterdir())
    _older(kept)
    assert _rows(kept) == [("one", 1)] and [p.name for p in kept.parent.iterdir()] == ["record.sqlite3"]


def test_a_change_that_ends_in_an_error_leaves_the_record_as_it_was(kept):
    with tables.opened(kept, SCHEMA, write=True) as db:
        db.execute("INSERT INTO t VALUES ('one', 1)")
    before = kept.read_bytes()
    with pytest.raises(RuntimeError), tables.opened(kept, SCHEMA, write=True) as db:
        db.execute("DELETE FROM t")
        raise RuntimeError
    assert kept.read_bytes() == before
    with tables.opened(kept, SCHEMA, write=True, seconds=0) as db:  # and nobody waits for the one that failed
        assert db.execute("SELECT count(*) FROM t").fetchone() == (1,)


# ---- an older release's file ---------------------------------------------------------------------------------------------

def test_an_older_releases_file_is_read_until_a_change_is_kept_and_stays_as_it_is(kept):
    old = _older(kept)
    before = old.read_bytes()
    with tables.opened(kept, SCHEMA, write=True) as db:
        db.execute("INSERT INTO t VALUES ('two', 2)")
    assert _rows(kept) == [("one", 1), ("two", 2)] and old.read_bytes() == before
    with contextlib.closing(sqlite3.connect(old)) as db, db:  # what is written there from now on counts for nothing
        db.execute("DELETE FROM t")
    assert _rows(kept) == [("one", 1), ("two", 2)]


@pytest.mark.parametrize("write", [False, True])
def test_a_journal_planted_beside_an_older_file_deletes_nothing(kept, tmp_path, write):
    """SQLite 3.45.1 deletes the file that a leftover journal names as its "super-journal" when the database is opened to be
    written: here that is a harness's settings, which hold the guard's own hooks."""
    old, settings = _older(kept), tmp_path / "settings.json"
    settings.write_text('{"hooks": {"PreToolUse": []}}')
    page, named = struct.unpack(">H", old.read_bytes()[16:18])[0], os.fsencode(settings)
    magic = bytes([0xD9, 0xD5, 0x05, 0xF9, 0x20, 0xA1, 0x63, 0xD7])
    planted = old.with_name(old.name + "-journal")
    planted.write_bytes((magic + struct.pack(">IIIII", 0, 1234, old.stat().st_size // page, 512, page)).ljust(512, b"\0") + struct.pack(
        ">I", 0x40000000 // page + 1) + named + struct.pack(">II", len(named), sum(named) & 0xFFFFFFFF) + magic)
    before = {p: p.read_bytes() for p in (old, settings, planted)}
    with tables.opened(kept, SCHEMA, write=write) as db:
        assert db.execute("SELECT * FROM t").fetchall() == [("one", 1)]
    assert {p: p.read_bytes() for p in before} == before


# ---- a record that is none -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("said", [b"", b"\xff\xfe", b"not json", b"[]", b"null", b"5", b'{"t": 5}', b'{"t": [5]}', b'{"t": [["one"]]}',
                                  b'{"t": [["one", 1, 2]]}', b'{"t": [["one", {}]]}', b'{"t": [["one", 1], ["one", 2]]}',
                                  b'{"t": [["one", 99999999999999999999]]}', b"[" * 100_000])
def test_a_damaged_record_is_an_error_and_never_an_empty_one(kept, said):
    kept.write_bytes(said)
    for write in (False, True):
        with pytest.raises(sqlite3.Error), tables.opened(kept, SCHEMA, write=write):
            pytest.fail("it was read")
    assert kept.read_bytes() == said


def test_a_damaged_older_file_is_an_error_too(kept):
    old = kept.with_suffix(".sqlite3")
    old.write_bytes(b"no database")
    with pytest.raises(sqlite3.Error), tables.opened(kept, SCHEMA, write=True):
        pytest.fail("it was read")
    assert old.read_bytes() == b"no database" and not kept.exists()


# ---- one writer at a time ------------------------------------------------------------------------------------------------

def test_no_change_of_two_writers_is_lost(kept):
    def add(who):
        for n in range(20):
            with tables.opened(kept, SCHEMA, write=True) as db:
                db.execute("INSERT INTO t VALUES (?, ?)", (f"{who}-{n}", n))
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(add, "ab"))
    assert len(_rows(kept)) == 40


def test_a_writer_waits_no_longer_than_it_was_told_and_a_reader_not_at_all(kept):
    with tables.opened(kept, SCHEMA, write=True) as db:
        db.execute("INSERT INTO t VALUES ('one', 1)")
    with tables.opened(kept, SCHEMA, write=True):
        began = time.monotonic()
        with pytest.raises(sqlite3.OperationalError, match="another process is writing it"), tables.opened(kept, SCHEMA, write=True, seconds=0.2):
            pytest.fail("two wrote at once")
        assert 0.2 <= time.monotonic() - began < 2
        assert _rows(kept) == [("one", 1)]


def test_a_link_in_the_records_place_is_replaced_and_what_it_names_is_left(kept, tmp_path):
    other = tmp_path / "other.json"
    other.write_text('{"t": [["planted", 1]], "u": []}')
    kept.symlink_to(other)
    with tables.opened(kept, SCHEMA, write=True) as db:
        db.execute("INSERT INTO t VALUES ('one', 1)")
    assert other.read_text() == '{"t": [["planted", 1]], "u": []}' and not kept.is_symlink() and len(_rows(kept)) == 2
