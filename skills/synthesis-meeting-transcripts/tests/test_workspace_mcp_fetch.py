"""The optional workspace-mcp fetch (E20 to E22) and its MCP client. Synthetic documents and a
local stand-in server only; nothing reaches Google."""

from __future__ import annotations

import importlib.util
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading

import pytest

FOLDER = Path(__file__).resolve().parents[1] / "optional-workspace-mcp"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


MCP = load("mcp_client", FOLDER / "mcp_client.py")
FM = load("workspace_mcp_fetch_meeting", FOLDER / "fetch-meeting.py")
DIALOGUE = "".join(f"00:{m:02d}:00\n**Ana Ruiz:** point {m}.\n**Ben Ode:** reply {m}.\n" for m in range(12))


def structure(file_id, tabs, **extra):
    return f"Document structure analysis for {file_id}:\n\n" + json.dumps({"tabs": tabs, **extra}) + "\n\nLink: https://docs.example.invalid"


class FakeDrive:
    """Answers the three workspace-mcp tools the fetch uses."""

    def __init__(self, tabs, texts, *, errors=(), listing=""):
        self.tabs, self.texts, self.errors, self.listing, self.calls = tabs, texts, set(errors), listing, []

    def __call__(self, tool, arguments, url=None, client_name=None):
        self.calls.append((tool, arguments))
        if tool in self.errors:
            raise ValueError("MCP tool returned an error; source coverage unknown")
        if tool == "search_drive_files":  # a listing per query, or one listing for every query
            return self.listing(arguments["query"]) if callable(self.listing) else self.listing
        if tool == "inspect_doc_structure":
            return self.tabs if isinstance(self.tabs, str) else structure(arguments["document_id"], self.tabs)
        if tool == "get_doc_as_markdown":
            return self.texts[arguments["tab_id"]]
        raise AssertionError(tool)


TABS = [{"tab_id": "t.notes", "title": "Notes"}, {"tab_id": "t.k2", "title": "Transcript"}]
TEXTS = {"t.notes": "Summary of the meeting.", "t.k2": DIALOGUE}


def fetch(monkeypatch, drive, tab_id=None, title=None):
    monkeypatch.setattr(FM.mcp_client, "call_tool", drive)
    return FM.fetch_document("http://localhost:1/mcp", "reader@example.invalid", "doc1", tab_id, title)


# --- E20: the transcript is chosen by stable tab ID; every failure has its own reason ----------


def test_e20_transcript_is_chosen_by_tab_id_not_title_or_order(monkeypatch):
    tabs = [{"tab_id": "t.k2", "title": "Notes"}, {"tab_id": "t.notes", "title": "Transcript"}]
    result = fetch(monkeypatch, FakeDrive(tabs, {"t.k2": DIALOGUE, "t.notes": "Summary."}), tab_id="t.k2")
    assert result["status"] == "transcript" and result["transcript_tab_id"] == "t.k2"
    assert result["transcript"] == DIALOGUE and "Summary." in result["notes"]


def test_e20_a_title_selects_only_when_one_tab_in_a_complete_list_carries_it(monkeypatch):
    assert fetch(monkeypatch, FakeDrive(TABS, TEXTS))["transcript_tab_id"] == "t.k2"  # default title
    twins = TABS + [{"tab_id": "t.k3", "title": "Transcript"}]
    result = fetch(monkeypatch, FakeDrive(twins, {**TEXTS, "t.k3": DIALOGUE}))
    assert (result["status"], result["reason"]) == ("unknown", "transcript-tab-title-not-unique")


@pytest.mark.parametrize("case,status,reason", [
    ("missing", "no-source", "transcript-tab-absent"),
    ("empty", "no-source", "transcript-tab-empty"),
    ("incomplete", "unknown", "tab-inventory-incomplete"),
    ("unparseable", "unknown", "tab-inventory-unavailable"),
    ("duplicate-id", "unknown", "tab-inventory-unavailable"),
])
def test_e20_empty_missing_incomplete_and_unreadable_tab_lists_have_their_own_reasons(monkeypatch, case, status, reason):
    tabs, texts = list(TABS), dict(TEXTS)
    if case == "missing":
        tabs = TABS[:1]
    if case == "empty":
        texts["t.k2"] = "   \n"
    if case == "incomplete":
        tabs = structure("doc1", TABS, truncated=True)
    if case == "unparseable":
        tabs = "Summary text only, no structure"
    if case == "duplicate-id":
        tabs = TABS + [{"tab_id": "t.k2", "title": "Copy"}]
    result = fetch(monkeypatch, FakeDrive(tabs, texts), tab_id="t.k2" if case == "missing" else None)
    assert (result["status"], result["reason"]) == (status, reason)


def test_e20_nested_tabs_are_found(monkeypatch):
    tabs = [{"tab_id": "t.notes", "title": "Notes", "child_tabs": [{"tab_id": "t.k2", "title": "Transcript"}]}]
    assert fetch(monkeypatch, FakeDrive(tabs, TEXTS), tab_id="t.k2")["status"] == "transcript"


# --- E21: an error is "unknown", never "no transcript" ---------------------------------------


@pytest.mark.parametrize("tool", ["inspect_doc_structure", "get_doc_as_markdown"])
def test_e21_a_tool_error_is_unknown_never_no_transcript(monkeypatch, tool):
    result = fetch(monkeypatch, FakeDrive(TABS, TEXTS, errors=[tool]))
    assert result["status"] == "unknown" and result["reason"] == "tool-error"


@pytest.mark.parametrize("bad", [
    {"isError": True, "content": []},
    {"result": {"error": {"code": 401}}},
    {"result": {"content": [{"type": "image", "data": "x"}]}},
    {"content": [{"type": "text", "text": '{"isError":true,"content":[]}'}]},
    {"isError": "true", "content": [{"type": "text", "text": "wrong"}]},
])
def test_e21_outer_and_nested_tool_errors_refuse(bad):
    with pytest.raises(ValueError):
        MCP.call_tool_text(bad)


def test_envelopes_unwrap_to_text_and_document_json_stays_text():
    raw = json.dumps({"tabs": TABS})
    assert MCP.call_tool_text({"result": {"content": [{"type": "text", "text": raw}]}}) == raw
    nested = json.dumps({"result": {"content": [{"type": "text", "text": "verbatim"}]}})
    assert MCP.call_tool_text({"result": {"content": [{"type": "text", "text": nested}]}}) == "verbatim"
    deep = {"content": [{"type": "text", "text": "a"}]}
    for _ in range(14):
        deep = {"result": deep}
    with pytest.raises(ValueError):
        MCP.call_tool_text(deep)


def test_event_stream_skips_notifications_and_refuses_ambiguity():
    stream = 'data: {"method":"progress"}\n\ndata: {"id":2,"result":{"content":[]}}\n\n'
    assert MCP.parse_sse(stream)["id"] == 2
    for bad, expected in ((stream + stream, 2), ('{"id":true,"result":{}}', 1), ('{"id":1,"id":2,"result":{}}', 2)):
        with pytest.raises(ValueError):
            MCP.parse_sse(bad, expected_id=expected)


# --- E22: the window lists every doc, saved or not, and the bookmark stops before the unsaved ---


EDT = FM.dt.timezone(FM.dt.timedelta(hours=-4))
RUN = FM.dt.datetime(2026, 10, 8, 11, 23, tzinfo=EDT)  # the 2026-10-08 report: two meetings began at 11:00
LATER = FM.dt.datetime(2026, 10, 13, 9, 0, tzinfo=EDT)  # long after every window below


def row(doc_id, modified, kind="application/vnd.google-apps.document", created=None, title="Standup"):
    return (f'- Name: "{title} {doc_id} - Notes by Gemini" (ID: {doc_id}, Type: {kind}, Size: 10, '
            f"Created: {created or modified}, Modified: {modified}, Last Edited By: Fixture <f@example.invalid>) Link: x\n")


def config(tmp_path):
    return {"workspace": "example", "google_account": "reader@example.invalid", "transcripts_repo": str(tmp_path / "repo"),
            "transcripts_path": "transcripts", "meeting_patterns": {"standup": 'name contains "Standup"'}}


def run_window(monkeypatch, cfg, listing, start, through, now):
    drive = FakeDrive(TABS, TEXTS, listing=listing)
    monkeypatch.setattr(FM.mcp_client, "call_tool", drive)
    return FM.window("http://localhost:1/mcp", cfg, cfg["google_account"], start, through, now=now), drive


def test_e22_an_unsaved_doc_is_named_and_the_bookmark_stops_before_it(monkeypatch, tmp_path):
    cfg = config(tmp_path)
    meetings = Path(cfg["transcripts_repo"]) / "transcripts" / "meetings"
    meetings.mkdir(parents=True)
    (meetings / "standup-2026-10-01.md").write_text("**Source ID:** google-drive:docA\n")
    (meetings / "standup-2026-10-03.md").write_text("**Google Doc:** https://docs.google.com/document/d/docC/edit\n")
    listing = row("docA", "2026-10-01T15:00:00Z") + row("docB", "2026-10-02T15:00:00Z") + row("docC", "2026-10-03T15:00:00Z")
    listing += row("sheet", "2026-10-02T09:00:00Z", kind="application/vnd.google-apps.spreadsheet")
    result, _ = run_window(monkeypatch, cfg, listing, FM.dt.date(2026, 10, 1), FM.dt.date(2026, 10, 3), LATER)
    assert [d["id"] for d in result["documents"]] == ["docA", "docB", "docC"]
    assert result["unsaved"] == ["docB"]
    assert result["advance_through"] == "2026-10-02T10:59:59-04:00"  # one second before docB, with its offset


def test_e22_a_blockquote_source_line_marks_its_doc_saved(monkeypatch, tmp_path):
    """2026-10-07: archives also name the doc on a provenance line, `> Source: Gemini doc `<id>``. The window
    read only the header and link forms, called those docs unsaved and held the watermark back."""
    cfg = config(tmp_path)
    meetings = Path(cfg["transcripts_repo"]) / "transcripts" / "meetings"
    meetings.mkdir(parents=True)
    (meetings / "standup-2026-10-01.md").write_text(
        "# Standup — 2026-10-01\n\n> Source: Gemini doc `1Doc_A-x` — tabs Notes (`t.n1`), Transcript (`t.k2`).\n")
    (meetings / "weekly-2026-10-03.md").write_text(
        '# Weekly\n\n> Source: Gemini notes doc "Weekly - Notes by Gemini", Drive ID `docC` (host\'s meeting).\n')
    (meetings / "notes.md").write_text("# Notes\n\n> Fetched: by `docB`, which is not its source.\nSource: `docB`\n")
    listing = row("1Doc_A-x", "2026-10-01T15:00:00Z") + row("docB", "2026-10-02T15:00:00Z") + row("docC", "2026-10-03T15:00:00Z")
    result, _ = run_window(monkeypatch, cfg, listing, FM.dt.date(2026, 10, 1), FM.dt.date(2026, 10, 3), LATER)
    assert {d["id"]: d["saved"] for d in result["documents"]} == {
        "1Doc_A-x": "standup-2026-10-01.md", "docB": None, "docC": "weekly-2026-10-03.md"}
    assert result["unsaved"] == ["docB"] and result["advance_through"] == "2026-10-02T10:59:59-04:00"


@pytest.mark.parametrize("sources", [
    "https://docs.google.com/document/d/docA/edit and Plaud `docB`",
    "Plaud `docB` and https://docs.google.com/document/d/docA/edit",
    "Plaud `docB` and Gemini doc `docA`",
    'Gemini notes doc "Standup", Drive ID `docA` and Plaud `docB`',
    "Plaud `docB`; Google Drive ID `docA`",
])
def test_mixed_sources_keep_the_google_document_and_leave_foreign_ids_unsaved(monkeypatch, tmp_path, sources):
    cfg = config(tmp_path)
    meetings = Path(cfg["transcripts_repo"]) / "transcripts" / "meetings"
    meetings.mkdir(parents=True)
    (meetings / "joined.md").write_text(f"# Standup\n\n> Source: {sources}\n", encoding="utf-8")
    listing = row("docA", "2026-10-01T15:00:00Z") + row("docB", "2026-10-02T15:00:00Z")
    result, _ = run_window(monkeypatch, cfg, listing, FM.dt.date(2026, 10, 1), FM.dt.date(2026, 10, 2), LATER)
    assert {doc["id"]: doc["saved"] for doc in result["documents"]} == {"docA": "joined.md", "docB": None}
    assert result["unsaved"] == ["docB"]
    assert result["advance_through"] == "2026-10-02T10:59:59-04:00"


@pytest.mark.parametrize("front_matter", ["---\n---\n", "---\nformat: meeting\n---\n"])
def test_combined_meeting_retains_each_google_source_but_ignores_transcript_citations(tmp_path, front_matter):
    note = tmp_path / "combined.md"
    note.write_text(
        "# Combined\n\n> Sources: Gemini doc `alpha`, Google Doc `beta` and Plaud `gamma`.\n"
        "**Google Doc:** https://docs.google.com/document/u/1/d/delta/edit\n"
        "> Source: https://calendar.example.invalid/document/d/unrelated/edit\n\n"
        "## Verbatim transcript\n\nReader: https://docs.google.com/document/d/discussion/edit\n",
        encoding="utf-8",
    )
    second = tmp_path / "second.md"
    second.write_text(f"{front_matter}# Second\n\n## Meeting details\n"
                      "**Google Doc:** /document/d/epsilon/edit\n\n---\n\n"
                      "Speaker: https://docs.google.com/document/d/shared-in-conversation/edit\n", encoding="utf-8")
    assert FM.saved_ids(tmp_path) == {
        "alpha": note.name, "beta": note.name, "delta": note.name, "epsilon": second.name,
    }


def test_e22_a_full_search_page_is_bounded_and_never_advances(monkeypatch, tmp_path):
    cfg = config(tmp_path)
    listing = "".join(row(f"doc{i}", f"2026-10-01T{i % 24:02d}:00:00Z") for i in range(FM.PAGE_SIZE))
    result, _ = run_window(monkeypatch, cfg, listing, FM.dt.date(2026, 10, 1), FM.dt.date(2026, 10, 1), LATER)
    assert result["bounded_patterns"] == ["standup", "(undeclared)"] and result["advance_through"] is None


@pytest.mark.parametrize("tail", ["nextPageToken: page-2\n",
                                  "WARNING: Google Drive did not search every corpus (incompleteSearch), so these results...\n"])
def test_e22_a_next_page_token_or_an_incomplete_search_is_bounded_too(monkeypatch, tmp_path, tail):
    """A short page with a token, or Drive's incompleteSearch flag, hides docs as surely as a full page."""
    cfg = config(tmp_path)
    result, _ = run_window(monkeypatch, cfg, row("docA", "2026-10-01T15:00:00Z") + tail,
                           FM.dt.date(2026, 10, 1), FM.dt.date(2026, 10, 1), LATER)
    assert "standup" in result["bounded_patterns"] and result["advance_through"] is None


def test_e22_all_saved_advances_to_the_window_end(monkeypatch, tmp_path):
    cfg = config(tmp_path)
    meetings = Path(cfg["transcripts_repo"]) / "transcripts" / "meetings"
    meetings.mkdir(parents=True)
    (meetings / "a.md").write_text("**Source ID:** google-drive:docA\n")
    result, _ = run_window(monkeypatch, cfg, row("docA", "2026-10-01T15:00:00Z"), FM.dt.date(2026, 10, 1), FM.dt.date(2026, 10, 1), LATER)
    assert result["unsaved"] == [] and result["advance_through"] == "2026-10-01T19:59:59-04:00"  # 23:59:59 UTC


# --- E28: the bookmark never passes the run, or a meeting not yet ended or saved (2026-10-08) ---


def test_e28_the_bookmark_stays_behind_the_run_while_meetings_may_be_under_way(monkeypatch, tmp_path):
    """At 11:23 the check offered 23:59:59 while two 11:00 meetings ran; neither had a notes doc Drive could list."""
    cfg = config(tmp_path)
    meetings = Path(cfg["transcripts_repo"]) / "transcripts" / "meetings"
    meetings.mkdir(parents=True)
    (meetings / "standup-2026-10-08.md").write_text("**Source ID:** google-drive:docA\n")
    listing = row("docA", "2026-10-08T13:40:00Z", created="2026-10-08T13:00:00Z")  # 09:00-09:30 EDT, saved
    result, _ = run_window(monkeypatch, cfg, listing, FM.dt.date(2026, 10, 8), FM.dt.date(2026, 10, 8), RUN)
    assert result["advance_through"] == "2026-10-08T09:23:00-04:00"  # the run less the stated margin
    assert result["advance_reason"].startswith(f"{FM.MARGIN_HOURS} hours before the run")
    assert result["unsaved"] == [] and result["checked_at"] == "2026-10-08T11:23:00-04:00"
    assert FM.dt.datetime.fromisoformat(result["advance_through"]) < FM.dt.datetime(2026, 10, 8, 11, 0, tzinfo=EDT)


def test_e28_an_unsaved_meeting_holds_the_bookmark_before_its_doc_was_created(monkeypatch, tmp_path):
    """A doc created when note-taking began and still being written: the bookmark stops before it was created, not at
    its last edit."""
    cfg = config(tmp_path)
    listing = row("docB", "2026-10-02T15:30:00Z", created="2026-10-02T14:00:00Z")
    result, _ = run_window(monkeypatch, cfg, listing, FM.dt.date(2026, 10, 1), FM.dt.date(2026, 10, 3), LATER)
    assert result["unsaved"] == ["docB"] and result["advance_through"] == "2026-10-02T09:59:59-04:00"
    assert result["advance_reason"] == "just before unsaved doc docB was created"


def test_e28_a_suggestion_names_its_offset_so_a_bookmark_reads_it_as_meant(monkeypatch, tmp_path):
    """The bookmark reads a time without an offset as local, and Python 3.9 cannot read a trailing Z."""
    cfg = config(tmp_path)
    for listing in (row("docB", "2026-10-02T15:00:00.000Z"), ""):
        result, _ = run_window(monkeypatch, cfg, listing, FM.dt.date(2026, 10, 1), FM.dt.date(2026, 10, 3), LATER)
        moment = FM.dt.datetime.fromisoformat(result["advance_through"])
        assert moment.tzinfo is not None and not result["advance_through"].endswith("Z")


# --- E29: only the declared patterns are searched, and the output says so every time -----------


def test_e29_the_output_names_the_patterns_it_searched_and_lists_undeclared_notes_docs(monkeypatch, tmp_path):
    cfg = config(tmp_path)
    cfg["meeting_patterns"]["retro"] = 'name contains "Retro"'
    meetings = Path(cfg["transcripts_repo"]) / "transcripts" / "meetings"
    meetings.mkdir(parents=True)
    (meetings / "standup-2026-10-01.md").write_text("**Source ID:** google-drive:docA\n")
    standup = row("docA", "2026-10-01T15:00:00Z")
    planning = row("docX", "2026-10-01T16:00:00Z", title="Planning")  # a recurring meeting nobody declared
    by_query = lambda query: standup if "Standup" in query else standup + planning if "Notes by Gemini" in query else ""
    result, drive = run_window(monkeypatch, cfg, by_query, FM.dt.date(2026, 10, 1), FM.dt.date(2026, 10, 1), LATER)
    assert result["searched"] == cfg["meeting_patterns"]
    assert result["scope"].startswith("Only these patterns were searched: standup, retro. A doc none of them matches")
    assert "advance_through does not cover it" in result["scope"]
    assert [d["id"] for d in result["documents"]] == ["docA"] and result["unsaved"] == []
    assert [(d["id"], d["saved"]) for d in result["undeclared"]] == [("docX", None)]
    assert result["advance_through"] == "2026-10-01T19:59:59-04:00"  # an undeclared doc is reported, not a hold
    assert len([tool for tool, _ in drive.calls if tool == "search_drive_files"]) == 3


def test_e29_with_no_declared_patterns_the_generic_search_is_named(monkeypatch, tmp_path):
    cfg = config(tmp_path)
    del cfg["meeting_patterns"]
    result, drive = run_window(monkeypatch, cfg, row("docA", "2026-10-01T15:00:00Z"), FM.dt.date(2026, 10, 1),
                               FM.dt.date(2026, 10, 1), LATER)
    assert result["scope"].startswith("Only these patterns were searched: (generic).") and result["undeclared"] == []
    assert list(result["searched"]) == ["(generic)"] and len(drive.calls) == 1


def test_e29_the_command_prints_the_scope_on_every_window_run(monkeypatch, tmp_path, capsys):
    drive = FakeDrive(TABS, TEXTS, listing=row("doc1", "2026-10-05T15:00:00Z"))
    assert run_main(monkeypatch, tmp_path, drive, "--window", "2026-10-05", "2026-10-05") == 1  # doc1 is unsaved
    printed = json.loads(capsys.readouterr().out)
    assert printed["scope"].startswith("Only these patterns were searched: standup.") and printed["unsaved"] == ["doc1"]


# --- the whole fetch: find, select, save, verify -----------------------------------------------


CONFIG = """# synthetic
workspace: example
google_account: reader@example.invalid
transcripts_repo: {repo}
transcripts_path: transcripts
meeting_patterns:
  standup: 'name contains "Standup" and name contains "Notes by Gemini"'
generic_pattern: 'name contains "{{{{name}}}}"'  # comment
"""


def run_main(monkeypatch, tmp_path, drive, *argv):
    (tmp_path / ".agents").mkdir(exist_ok=True)
    (tmp_path / ".agents" / "meeting-transcripts.yaml").write_text(CONFIG.format(repo=tmp_path / "repo"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(FM, "server_reachable", lambda url: True)
    monkeypatch.setattr(FM.mcp_client, "call_tool", drive)
    return FM.main(list(argv))


def test_fetch_saves_both_halves_and_verifies_them(monkeypatch, tmp_path, capsys):
    drive = FakeDrive(TABS, TEXTS, listing=row("doc1", "2026-10-05T15:00:00Z"))
    assert run_main(monkeypatch, tmp_path, drive, "standup", "--date", "2026-10-05") == 0
    saved = tmp_path / "repo" / "transcripts" / "meetings" / "standup-2026-10-05.md"
    text = saved.read_text()
    assert "**Source ID:** google-drive:doc1" in text and "**Transcript tab ID:** t.k2" in text
    assert "## Verbatim transcript" in text and DIALOGUE in text
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["verification"] == "OK"
    search = next(args for tool, args in drive.calls if tool == "search_drive_files")
    assert 'name contains "Standup"' in search["query"] and 'modifiedTime > "2026-10-05T00:00:00"' in search["query"]


def test_fetch_of_a_doc_without_a_transcript_tab_saves_the_no_source_marker(monkeypatch, tmp_path):
    drive = FakeDrive(TABS[:1], TEXTS, listing=row("doc1", "2026-10-05T15:00:00Z"))
    assert run_main(monkeypatch, tmp_path, drive, "standup", "--date", "2026-10-05") == 0
    text = (tmp_path / "repo" / "transcripts" / "meetings" / "standup-2026-10-05.md").read_text()
    assert "<!-- VERIFIER: no-source-transcript --> transcript-tab-absent" in text


def test_fetch_refuses_on_unknown_and_on_two_matching_docs(monkeypatch, tmp_path):
    drive = FakeDrive(TABS, TEXTS, errors=["inspect_doc_structure"], listing=row("doc1", "2026-10-05T15:00:00Z"))
    assert run_main(monkeypatch, tmp_path, drive, "standup", "--date", "2026-10-05") == 1
    assert not (tmp_path / "repo" / "transcripts" / "meetings" / "standup-2026-10-05.md").exists()
    two = FakeDrive(TABS, TEXTS, listing=row("doc1", "2026-10-05T15:00:00Z") + row("doc2", "2026-10-05T16:00:00Z"))
    assert run_main(monkeypatch, tmp_path, two, "standup", "--date", "2026-10-05") == 1


@pytest.mark.parametrize("registered", [False, True])
@pytest.mark.parametrize("case", ["same", "note", "turn", "tab", "unavailable"])
def test_repeat_window_checks_the_declared_source_once(monkeypatch, tmp_path, capsys, registered, case):
    first = row("doc1", "2026-10-05T15:00:00Z")
    drive = FakeDrive(TABS, TEXTS, listing=first)
    args = ("standup", "--date", "2026-10-05")
    assert run_main(monkeypatch, tmp_path, drive, *args) == 0
    folder = tmp_path / "repo/transcripts/meetings"
    original, = folder.iterdir()
    if registered:
        stamp, = [s for s in original.read_text().splitlines() if s.startswith("**Source snapshot:**")]
        front = f"> Sources: Gemini doc `doc1` and Plaud recording `rec1`\n{stamp}\n---\n## Verbatim transcript\n"
        split = DIALOGUE.index("00:06:00")
        original.rename(folder / "early.md")
        (folder / "early.md").write_text(front + DIALOGUE[:split])
        (folder / "late.md").write_text(front + DIALOGUE[split:])
        manifest = tmp_path / "saved.json"
        manifest.write_text(json.dumps([{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                                        for p in folder.iterdir()]))
        assert run_main(monkeypatch, tmp_path, drive, *args, "--record-filing", str(manifest)) == 0
    capsys.readouterr()
    before = {p: p.read_bytes() for p in folder.parent.rglob("*") if p.is_file()}
    tabs, texts = list(TABS), dict(TEXTS)
    if case == "note":
        texts["t.notes"] += " Amendment."
    elif case == "turn":
        texts["t.k2"] = DIALOGUE.replace("reply 1.", "reply one.")
    elif case == "tab":
        tabs[1] = {"tab_id": "t.new", "title": "Transcript"}
        texts["t.new"] = DIALOGUE
    check = FakeDrive(tabs, texts, errors=["inspect_doc_structure"] if case == "unavailable" else [], listing=first)
    rc = run_main(monkeypatch, tmp_path, check, "--window", "2026-10-05", "2026-10-05")
    result = json.loads(capsys.readouterr().out)
    assert rc == int(case != "same")
    assert result["unsaved"] == ([] if case == "same" else ["doc1"])
    assert [a["document_id"] for name, a in check.calls if name == "inspect_doc_structure"] == ["doc1"]
    assert (result["advance_through"] is None) == (case == "unavailable")
    assert result["documents"][0]["source_check"] == {"same": "verified", "unavailable": "unknown"}.get(case, "changed")
    assert "point 1." not in json.dumps(result) and "Summary of the meeting." not in json.dumps(result)
    assert {p: p.read_bytes() for p in folder.parent.rglob("*") if p.is_file()} == before


def test_repeat_window_keeps_local_edits_open_and_skips_undeclared_contents(monkeypatch, tmp_path, capsys):
    doc1, doc2 = (row(name, "2026-10-05T15:00:00Z") for name in ("doc1", "doc2"))
    for meeting, listing in (("standup", doc1), ("other", doc2)):
        assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, TEXTS, listing=listing), meeting, "--date", "2026-10-05") == 0
    capsys.readouterr()
    saved = tmp_path / "repo/transcripts/meetings/standup-2026-10-05.md"
    saved.write_text(saved.read_text().replace("point 1.", "point 77."))
    check = FakeDrive(TABS, TEXTS, listing=lambda query: doc1 if "Standup" in query else doc1 + doc2)
    rc = run_main(monkeypatch, tmp_path, check, "--window", "2026-10-05", "2026-10-05")
    report = json.loads(capsys.readouterr().out)
    assert rc == 1 and report["unsaved"] == ["doc1"]
    assert [item["id"] for item in report["undeclared"]] == ["doc2"]
    assert {a["document_id"] for name, a in check.calls if name != "search_drive_files"} == {"doc1"}
    assert "point 77." in saved.read_text()


def test_repeat_window_retains_the_original_fetch_date_and_account(monkeypatch, tmp_path, capsys):
    drive = FakeDrive(TABS, TEXTS, listing=row("doc1", "2026-10-05T15:00:00Z"))
    args = ("standup", "--date", "2026-10-05")
    assert run_main(monkeypatch, tmp_path, drive, *args) == 0
    saved = tmp_path / "repo/transcripts/meetings/standup-2026-10-05.md"
    prior = (FM.dt.date.today() - FM.dt.timedelta(days=1)).isoformat()
    saved.write_text(saved.read_text().replace(" — " + FM.dt.date.today().isoformat(), " — " + prior))
    original, written = saved.read_bytes(), saved.stat().st_mtime_ns
    assert prior.encode() in original
    for options in ([], ["--force"]):
        assert run_main(monkeypatch, tmp_path, drive, *args, *options) == 0
        assert (saved.read_bytes(), saved.stat().st_mtime_ns) == (original, written)
    assert run_main(monkeypatch, tmp_path, drive, *args, "--account", "other@example.invalid", "--force") == 1
    assert list(saved.parent.iterdir()) == [saved] and saved.read_bytes() == original


def test_repeat_window_separates_header_matches_from_verified_exports(monkeypatch, tmp_path, capsys):
    first = row("doc1", "2026-10-05T15:00:00Z")
    drive = FakeDrive(TABS[:1], TEXTS, listing=first)
    assert run_main(monkeypatch, tmp_path, drive, "standup", "--date", "2026-10-05") == 0
    capsys.readouterr()
    old = tmp_path / "repo/transcripts/meetings/earlier.md"
    old.write_text("> Sources: Gemini doc `doc2` and Plaud recording `rec1`\n")
    drive.listing += row("doc2", "2026-10-05T15:30:00Z")
    drive.calls.clear()
    day = FM.dt.date(2026, 10, 5)
    result = FM.window("offline", config(tmp_path), "reader@example.invalid", day, day, now=LATER)
    assert [(d["id"], d["source_check"]) for d in result["documents"]] == [
        ("doc1", "verified"), ("doc2", "local-only")]
    assert result["review_required"] == ["doc2"]
    assert [a["document_id"] for name, a in drive.calls if name == "inspect_doc_structure"] == ["doc1"]
    assert run_main(monkeypatch, tmp_path, drive, "--window", str(day), str(day)) == 1
    assert json.loads(capsys.readouterr().out)["review_required"] == ["doc2"]
    drive.tabs = TABS
    assert FM.window("offline", config(tmp_path), "reader@example.invalid", day, day, now=LATER)["unsaved"] == ["doc1"]


def test_a_changed_refetch_keeps_the_old_copy(monkeypatch, tmp_path):
    drive = FakeDrive(TABS, TEXTS, listing=row("doc1", "2026-10-05T15:00:00Z"))
    assert run_main(monkeypatch, tmp_path, drive, "standup", "--date", "2026-10-05") == 0
    changed = FakeDrive(TABS, {**TEXTS, "t.notes": "Regenerated summary."}, listing=row("doc1", "2026-10-05T15:00:00Z"))
    assert run_main(monkeypatch, tmp_path, changed, "standup", "--date", "2026-10-05") == 1  # exists, differs
    assert run_main(monkeypatch, tmp_path, changed, "standup", "--date", "2026-10-05", "--force") == 0
    assert len(list((tmp_path / "repo" / "transcripts" / "meetings").glob("standup-2026-10-05.old-*.md"))) == 1


@pytest.mark.parametrize("filename", ["joined.md", "standup-2026-10-05.md"])
@pytest.mark.parametrize("option", [[], ["--force"]])
def test_named_fetch_keeps_an_existing_joined_record(monkeypatch, tmp_path, capsys, filename, option):
    meetings = tmp_path / "repo/transcripts/meetings"
    meetings.mkdir(parents=True)
    joined = meetings / filename
    original = "> Sources: Gemini doc `doc1` and Plaud recording `rec1`\n---\n## Verbatim transcript\n" + DIALOGUE
    joined.write_text(original)
    drive = FakeDrive(TABS, TEXTS, listing=row("doc1", "2026-10-05T15:00:00Z"))
    assert run_main(monkeypatch, tmp_path, drive, "standup", "--date", "2026-10-05", *option) == 1
    report = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert report["verification"] == "reconcile-source" and report["canonical_files"] == [str(joined)]
    assert list(meetings.iterdir()) == [joined] and joined.read_text() == original


def test_older_meeting_can_register_the_reviewed_snapshot_without_rewriting_it(monkeypatch, tmp_path, capsys):
    words = "00:04:00\nAda: What time?\nRay: At noon.\nAda: See you then."
    drive = FakeDrive(TABS, {**TEXTS, "t.k2": words}, listing=row("doc1", "2026-10-05T15:00:00Z"))
    meetings = tmp_path / "repo/transcripts/meetings"
    meetings.mkdir(parents=True)
    record = meetings / "short.md"
    manifest = tmp_path / "saved.json"
    original = ("> Sources: Gemini doc `doc1` and Plaud recording `rec1`\n---\n"
                "## Verbatim transcript — primary source\n" + words + "\n## Generated notes\nA short exchange.\n")

    def review(text):
        record.write_text(text)
        manifest.write_text(json.dumps([{"path": str(record), "sha256": hashlib.sha256(record.read_bytes()).hexdigest()}]))

    def fetch(*options):
        rc = run_main(monkeypatch, tmp_path, drive, "standup", "--date", "2026-10-05", *options)
        return rc, json.loads(capsys.readouterr().out.splitlines()[-1])

    review(original)
    rc, report = fetch()
    assert rc == 1 and report["reason"] == "no reviewed filing record"
    receipt = Path(report["filing_record"])
    digest = report["source_snapshot"].split("sha256:")[-1]
    register = ("--record-filing", str(manifest), "--reviewed-snapshot")
    assert fetch(*register[:-1])[0] == 1 and fetch(*register, "0" * 64)[0] == 1
    # A matching filename cannot stand in for the provider identity on an older file.
    record = record.rename(meetings / "standup-2026-10-05.md")
    review(original.replace("doc1", "another"))
    assert fetch(*register, digest)[0] == 1 and not receipt.exists()
    record = record.rename(meetings / "short.md")
    for bad in (original.replace("noon", "midnight"), original.replace("Ray: At noon.\n", ""),
                original.replace("---", "**Source snapshot:** google-drive:doc1 sha256:" + "0" * 64 + "\n---")):
        review(bad)
        assert fetch(*register, digest)[0] == 1 and not receipt.exists()
    review(original)
    assert fetch(*register, digest)[0] == 0
    before = receipt.read_bytes()
    assert fetch()[1]["verification"] == "already-filed"
    assert record.read_text() == original and receipt.read_bytes() == before
    record.write_text(original.replace("noon", "midnight"))
    assert fetch()[0] == 1 and receipt.read_bytes() == before
    record.write_text(original)
    drive = FakeDrive(TABS, {**TEXTS, "t.k2": words, "t.notes": "Revised."}, listing=drive.listing)
    assert fetch()[0] == 1 and receipt.read_bytes() == before


def test_named_fetch_recognizes_both_filed_portions_and_a_changed_source(monkeypatch, tmp_path, capsys):
    drive = FakeDrive(TABS, TEXTS, listing=row("doc1", "2026-10-05T15:00:00Z"))
    args = ("standup", "--date", "2026-10-05")
    assert run_main(monkeypatch, tmp_path, drive, *args) == 0
    meetings = tmp_path / "repo/transcripts/meetings"
    initial, = meetings.iterdir()
    snapshot, = [line for line in initial.read_text().splitlines() if line.startswith("**Source snapshot:**")]
    one, two = meetings / "first.md", meetings / "second.md"
    initial.rename(one)
    middle = DIALOGUE.index("00:06:00")
    for path, part in ((one, DIALOGUE[:middle]), (two, DIALOGUE[middle:])):
        path.write_text("# Two sources\n> Sources: Gemini doc `doc1` and Plaud recording `rec1`\n"
                        + snapshot + "\n---\n## Verbatim transcript\n" + part)
    before = {p: p.read_bytes() for p in meetings.iterdir()}
    assert run_main(monkeypatch, tmp_path, drive, *args) == 1
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["reason"] == "no reviewed filing record"
    manifest = tmp_path / "saved.json"
    manifest.write_text(json.dumps([{"path": str(p), "sha256": hashlib.sha256(data).hexdigest()}
                                    for p, data in before.items()]))
    assert run_main(monkeypatch, tmp_path, drive, *args, "--record-filing", str(manifest)) == 0
    assert run_main(monkeypatch, tmp_path, drive, *args) == 0
    report = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert report["verification"] == "already-filed" and report["canonical_files"] == [str(one), str(two)]
    changed = FakeDrive(TABS, {**TEXTS, "t.notes": "A changed provider note."}, listing=drive.listing)
    assert run_main(monkeypatch, tmp_path, changed, *args, "--force") == 1
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["verification"] == "reconcile-source"
    assert {p: p.read_bytes() for p in meetings.iterdir()} == before
    two.write_text(snapshot + "\n---\nOnly notes, no recorded turns.\n")
    assert run_main(monkeypatch, tmp_path, drive, *args) == 1
    assert "digest mismatch" in json.loads(capsys.readouterr().out.splitlines()[-1])["reason"]


def test_two_importers_recognize_an_interruption_and_a_recorder_only_passage(monkeypatch, tmp_path, capsys):
    """Both sources span two conversations. Only the recorder heard part of the first meeting after it resumed."""
    opening = "00:00:15\nAda: Is the hall available?\nRay: The hall is free."
    interruption = "00:02:15\nLou: Is the box ready?\nPat: Yes, it is."
    extra = "00:03:15\nAda: We have six chairs."
    end = "00:05:15\nRay: Let us take the hall.\nAda: Agreed."
    day = FM.dt.date(2026, 10, 5)
    document = "\n".join((opening, interruption, end))
    drive = FakeDrive(TABS, {"t.notes": "Room and box", "t.k2": document}, listing=row("doc1", "2026-10-05T15:00:00Z"))
    recording = tmp_path / "recording.txt"
    spoken = "\n".join((opening, interruption, extra, end))
    recording.write_text(spoken)
    folder = tmp_path / "repo/transcripts/meetings"
    folder.mkdir(parents=True)
    main, short = folder / "morning.md", folder / "interruption.md"
    header = "> Sources: Gemini doc `doc1` and Plaud recording `rec1`\n---\n"
    main.write_text(header + "## Full transcript\n" + "\n".join((opening, extra, end)) + "\n## Generated notes\nRoom.\n")
    short.write_text(header + "## Transcript (verbatim)\n" + interruption + "\n## Tool notes\nBox.\n")
    originals = {p: p.read_bytes() for p in (main, short)}

    def manifest(name, resumed):
        path = tmp_path / name
        path.write_text(json.dumps([{"path": str(p), "sha256": hashlib.sha256(data).hexdigest(),
                                     "source_ranges": [[1, 3, 1], resumed] if p == main else [[4, 6, 1]]}
                                    for p, data in originals.items()]))
        return str(path)

    google = manifest("google.json", [7, 9, 6])
    recorder = manifest("recorder.json", [7, 11, 4])

    def fetch(*options):
        rc = run_main(monkeypatch, tmp_path, drive, "standup", "--date", day.isoformat(), *options)
        return rc, json.loads(capsys.readouterr().out.splitlines()[-1])

    def check_recording():
        return FM.verify_transcripts.main(["--json", "--saved-manifest", recorder, "--source-transcript", str(recording)])

    rc, review = fetch()
    assert rc == 1 and review["reason"] == "no reviewed filing record"
    snapshot = review["source_snapshot"].split("sha256:")[-1]
    rc, report = fetch("--record-filing", google, "--reviewed-snapshot", snapshot)
    assert rc == 0 and report["file_verdicts"] == ["OK", "OK"]
    receipt = Path(report["filing_record"])
    saved = receipt.read_bytes()
    for _ in range(2):
        rc, report = fetch()
        assert rc == 0 and report["verification"] == "already-filed"
        assert {Path(p) for p in report["canonical_files"]} == set(originals)
        assert check_recording() == 0
    recording.write_text(spoken.replace("six", "ten"))
    assert check_recording() != 0 and fetch()[0] == 0
    recording.write_text(spoken)
    assert check_recording() == 0
    held = short.rename(tmp_path / "held.md")
    assert fetch()[0] == 1 and check_recording() != 0
    cfg = config(tmp_path)
    assert FM.window("offline", cfg, cfg["google_account"], day, day, now=LATER)["unsaved"] == ["doc1"]
    held.rename(short)
    assert fetch()[0] == 0 and check_recording() == 0
    assert FM.window("offline", cfg, cfg["google_account"], day, day, now=LATER)["unsaved"] == []
    assert receipt.read_bytes() == saved and {p: p.read_bytes() for p in folder.iterdir()} == originals


def test_first_filing_needs_every_source_line_once_and_retains_reviewed_intervals(tmp_path):
    meetings = tmp_path / "meetings"
    meetings.mkdir()
    target = meetings / "ordinary.md"
    snapshot = "a" * 64
    source = DIALOGUE + "00:40:00\n**Pia:** Use the east gate.\n**Bo:** I have the key."
    other = "00:39:00\n**Pia:** A recorder supplied this exchange.\n"
    head = f"> Sources: Gemini doc `doc1` and Plaud recording `rec1`\n**Source snapshot:** google-drive:doc1 sha256:{snapshot}\n---\n## Verbatim transcript\n"
    manifest = tmp_path / "set.json"
    paths = [meetings / "morning.md", meetings / "brief.md"]
    def check(*parts, ranges=None):
        rows = []
        for path, body in zip(paths, parts):
            path.write_text(head + body + "\n## Generated notes\nA summary.\n")
            rows.append({"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        if ranges is not None:
            rows[-1]["source_ranges"] = ranges
        manifest.write_text(json.dumps(rows))
        return get(manifest)
    def get(review=None, replaces=None):
        return FM.filed_elsewhere(target, "sample", "doc1", snapshot, source, review, replaces)
    path = FM.filing_path(meetings, "sample", "doc1")
    short = source[len(DIALOGUE):]
    for parts in ((DIALOGUE,), (DIALOGUE, DIALOGUE), (DIALOGUE.replace("point", "claim", 1), short),
                  (DIALOGUE, other + short)):
        assert check(*parts)["verification"] == "reconcile-source"
        assert not path.exists()
    for ranges in ([], [[37, 39, 1]], [[37, 38, 3]], [[37, 39, 3], [37, 39, 3]],
                   [[37, 39, True]], [[37, 39, 0]], [[37, 39, 5000]], [[39, 37, 3]], [[37, 40, 3]]):
        assert check(DIALOGUE, other + short, ranges=ranges)["verification"] == "reconcile-source"
        assert not path.exists()
    result = check(DIALOGUE, other + short, ranges=[[37, 39, 3]])
    assert result["verification"] == "already-filed"
    before = path.read_bytes()
    assert get()["verification"] == "already-filed" and path.read_bytes() == before
    assert FM.saved_ids(meetings, "sample")["doc1"] in {p.name for p in paths}
    prior = json.loads(before)
    prior.pop("coverage")
    path.write_text(json.dumps(prior))
    assert "doc1" not in FM.saved_ids(meetings, "sample")
    assert get()["verification"] == "reconcile-source"
    assert get(manifest, hashlib.sha256(path.read_bytes()).hexdigest())["verification"] == "already-filed"


def test_filed_set_survives_missing_and_edited_meetings(monkeypatch, tmp_path, capsys):
    brief = "00:40:00\n**Ada:** Use the east gate.\n**Bo:** I have the key."
    drive = FakeDrive(TABS, {**TEXTS, "t.k2": DIALOGUE + brief}, listing=row("doc1", "2026-10-05T15:00:00Z"))
    args = ("standup", "--date", "2026-10-05")
    def fetch(*options):
        rc = run_main(monkeypatch, tmp_path, drive, *args, *options)
        return rc, json.loads(capsys.readouterr().out.splitlines()[-1])
    def sweep():
        rc = run_main(monkeypatch, tmp_path, drive, "--window", "2026-10-05", "2026-10-05")
        return rc, json.loads(capsys.readouterr().out)["unsaved"]
    assert fetch()[0] == 0
    meetings = tmp_path / "repo/transcripts/meetings"
    raw, = meetings.iterdir()
    snapshot, = [line for line in raw.read_text().splitlines() if line.startswith("**Source snapshot:**")]
    raw.rename(tmp_path / "original.md")
    one, two = meetings / "first.md", meetings / "brief.md"
    head = f"> Sources: Gemini doc `doc1`\n{snapshot}\n---\n## Verbatim transcript\n"
    one.write_text(head + DIALOGUE)
    two.write_text(head + brief)
    manifest = tmp_path / "saved.json"
    def record_expected(*paths):
        manifest.write_text(json.dumps([{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                                        for p in paths]))
    record_expected(one, two)
    assert sweep() == (1, ["doc1"])
    rc, report = fetch("--record-filing", str(manifest))
    assert rc == 0 and report["file_verdicts"] == ["OK", "OK"]
    receipt = Path(report["filing_record"])
    prior = receipt.read_bytes()
    assert fetch()[0] == 0 and sweep() == (0, [])
    one.write_text(one.read_text().replace("point 1.", "point X."))
    assert fetch("--force")[0] == 1 and receipt.read_bytes() == prior
    assert sweep() == (1, ["doc1"])
    record_expected(one, two)
    # Recomputing a manifest, even with the right receipt, cannot approve changed speech.
    assert fetch("--record-filing", str(manifest), "--replace-filing", hashlib.sha256(prior).hexdigest())[0] == 1
    assert receipt.read_bytes() == prior
    one.write_text(head + DIALOGUE + "## Generated notes\nReviewed after the meeting.\n")
    record_expected(one, two)
    assert run_main(monkeypatch, tmp_path, drive, *args, "--record-filing", str(manifest)) == 1
    assert "review the current receipt" in capsys.readouterr().err
    assert receipt.read_bytes() == prior
    one.write_text(head + DIALOGUE)
    two.rename(tmp_path / "temporarily-absent.md")
    rc, report = fetch()
    assert rc == 1 and report["missing"] == ["brief.md"]
    assert sweep() == (1, ["doc1"])
    one.rename(tmp_path / "also-absent.md")
    rc, report = fetch("--force")
    assert rc == 1 and report["missing"] == ["brief.md", "first.md"]
    assert list(meetings.iterdir()) == [] and receipt.read_bytes() == prior
    (tmp_path / "also-absent.md").rename(one)
    (tmp_path / "temporarily-absent.md").rename(two)
    unexpected = meetings / "extra.md"
    unexpected.write_text(head + DIALOGUE)
    assert fetch()[1]["unexpected"] == ["extra.md"]
    record_expected(one, two, unexpected)
    assert fetch("--record-filing", str(manifest), "--replace-filing", hashlib.sha256(prior).hexdigest())[0] == 1
    assert receipt.read_bytes() == prior
    middle = DIALOGUE.index("00:06:00")
    one.write_text(head + DIALOGUE[:middle])
    unexpected.write_text(head + DIALOGUE[middle:])
    record_expected(one, two, unexpected)
    rc, updated = fetch("--record-filing", str(manifest), "--replace-filing", hashlib.sha256(prior).hexdigest())
    assert rc == 0 and updated["filing_sha256"] != hashlib.sha256(prior).hexdigest()
    assert fetch()[1]["canonical_files"] == [str(two), str(unexpected), str(one)]


def test_only_one_concurrent_filing_wins(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    path = tmp_path / "filing.json"
    barrier = Barrier(2)
    def publish(name):
        barrier.wait()
        try:
            return FM.record_filing(path, {"files": {name: hashlib.sha256(name.encode()).hexdigest()}}, None)
        except (FileExistsError, ValueError):
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        written = list(pool.map(publish, ["first.md", "second.md"]))
    assert [v for v in written if v] == [hashlib.sha256(path.read_bytes()).hexdigest()]
    assert {p.name for p in tmp_path.iterdir()} == {"filing.json", ".filing.lock"}


def test_an_interrupted_filing_preserves_the_previous_receipt(tmp_path):
    from unittest.mock import patch
    path = tmp_path / "source" / "filing.json"
    old = {"files": {"one.md": "1" * 64}}
    new = {"files": {"two.md": "2" * 64}}
    revision = FM.record_filing(path, old, None)
    with patch.object(FM.os, "replace", side_effect=OSError("interrupted")):
        with pytest.raises(OSError, match="interrupted"):
            FM.record_filing(path, new, revision)
    assert FM.read_filing(path) == (old, revision)
    assert set(p.name for p in path.parent.iterdir()) == {path.name, ".filing.lock"}
    assert FM.record_filing(path, new, revision) != revision


def test_window_does_not_count_a_retained_backup_as_the_filed_copy(tmp_path):
    (tmp_path / "meeting.old-20261005163300.md").write_text("**Source ID:** google-drive:prior\n")
    (tmp_path / "active.md").write_text("**Source ID:** google-drive:active\n")
    assert FM.saved_ids(tmp_path) == {"active": "active.md"}


def test_config_reader_handles_the_documented_schema(tmp_path):
    path = tmp_path / "meeting-transcripts.yaml"
    path.write_text(CONFIG.format(repo="/abs/repo"), encoding="utf-8")
    data = FM.load_config(path)
    assert data["meeting_patterns"]["standup"] == 'name contains "Standup" and name contains "Notes by Gemini"'
    assert data["generic_pattern"] == 'name contains "{{name}}"'


# --- the MCP client against a local stand-in server --------------------------------------------


class Server(BaseHTTPRequestHandler):
    reply = None

    def log_message(self, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if request.get("method") == "initialize":
            body = {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": MCP.PROTOCOL_VERSION,
                                                           "capabilities": {"tools": {}}, "serverInfo": {"name": "x", "version": "1"}}}
            self.send_response(200)
            self.send_header("mcp-session-id", "session-1")
            self.send_header("Content-Type", "application/json")
            data = json.dumps(body).encode()
        elif request.get("method") == "notifications/initialized":
            self.send_response(202)
            data = b""
        else:
            status, data = Server.reply
            self.send_response(status)
            self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/mcp"
    httpd.shutdown()


def test_client_calls_a_tool_through_a_session(server):
    Server.reply = (200, b'data: {"method":"progress"}\n\ndata: {"jsonrpc":"2.0","id":2,"result":{"content":[{"type":"text","text":"hello"}]}}\n\n')
    assert MCP.call_tool("search_drive_files", {"query": "x"}, server) == "hello"


@pytest.mark.parametrize("reply", [(401, b"not authenticated"), (200, b"x" * (MCP.MAX_RESPONSE_BYTES + 1)),
                                   (200, b'data: {"jsonrpc":"2.0","id":2,"result":{"isError":true,"content":[]}}\n\n')])
def test_client_http_errors_oversize_and_tool_errors_are_unknown(server, reply):
    Server.reply = reply
    with pytest.raises(ValueError):
        MCP.call_tool("get_doc_as_markdown", {}, server)


def test_saving_a_transcript_redacts_docs_image_keys(tmp_path):
    out = tmp_path / "meetings" / "planning-2026-10-05.md"
    FM.save(out, "Notes ![](https://lh7-rt.googleusercontent.com/docsz/AD_4nX?key=k3yV4lue)\n", force=False)
    assert out.read_text(encoding="utf-8") == "Notes ![](https://lh7-rt.googleusercontent.com/docsz/AD_4nX?key=REDACTED)\n"


# --- reviewed filings (1.10.0): context, sections, and the check that records nothing -------------


def reviewed_filing(monkeypatch, tmp_path, capsys, transcript, saved_text):
    """An older meeting file that names `doc1`, and a way to run the named fetch on it."""
    drive = FakeDrive(TABS, {**TEXTS, "t.k2": transcript}, listing=row("doc1", "2026-10-05T15:00:00Z"))
    meetings = tmp_path / "repo/transcripts/meetings"
    meetings.mkdir(parents=True)
    record, manifest = meetings / "planning.md", tmp_path / "saved.json"
    record.write_text(saved_text, encoding="utf-8")

    def fetch(*options):
        rc = run_main(monkeypatch, tmp_path, drive, "standup", "--date", "2026-10-05", *options)
        printed = capsys.readouterr()
        last = printed.out.splitlines()[-1]
        return rc, json.loads(last) if last.startswith("{") else {"error": printed.err.strip()}  # a manifest it cannot read

    def review(**fields):
        manifest.write_text(json.dumps([dict(path=str(record), sha256=hashlib.sha256(record.read_bytes()).hexdigest(), **fields)]))
        return str(manifest)

    rc, report = fetch()
    assert rc == 1 and report["reason"] == "no reviewed filing record"
    return record, fetch, review, Path(report["filing_record"]), report["source_snapshot"].split("sha256:")[-1]


def tree(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


PLAIN = "\ufffc\nPlanning call - Transcript\n00:04:00\nAda: What time?\nRay: At noon.\nAda: See you then.\nMeeting ended after 00:05:10"
RENDERED = ("Oct 5, 2026\n# Planning call - Transcript\n### 00:04:00\n**Ada: **What time?\n**Ray: **At noon.\n"
            "**Ada: **See you then.\nMeeting ended after 00:05:10")
OLDER = "# Planning call\n\n> Sources: Gemini doc `doc1`\n\n---\n\n## Transcript\n\n" + PLAIN + "\n\n## Generated notes\nA short exchange.\n"


def test_check_filing_runs_the_checks_of_a_registration_and_writes_nothing(monkeypatch, tmp_path, capsys):
    record, fetch, review, receipt, digest = reviewed_filing(monkeypatch, tmp_path, capsys, RENDERED, OLDER)
    rows = dict(source_ranges=[[2, 7, 2]], source_context=[[1, 1]])
    before = tree(tmp_path / "repo")
    rc, report = fetch("--check-filing", review(**rows), "--reviewed-snapshot", digest)
    assert rc == 0 and report["verification"] == "checked-only" and report["file_verdicts"] == ["OK"]
    assert report["filing_sha256"] is None and not receipt.exists() and not receipt.parent.exists()
    assert tree(tmp_path / "repo") == before
    # A check that fails says where to look, by line number, and still writes nothing.
    rc, report = fetch("--check-filing", review(source_ranges=[[2, 7, 2]]), "--reviewed-snapshot", digest)
    assert rc == 1 and report["file_verdicts"] == ["INCOMPLETE"] and report["verification"] == "reconcile-source"
    assert report["file_reasons"] == ["1 source line(s) unaccounted for. The saved set does not cover the full source transcript"]
    assert tree(tmp_path / "repo") == before
    for bad in (["--record-filing", review(**rows)], ["--replace-filing", "0" * 64], ["--force"], ["--window", "2026-10-05", "2026-10-05"]):
        with pytest.raises(SystemExit):
            run_main(monkeypatch, tmp_path, FakeDrive(TABS, TEXTS), "standup", "--check-filing", review(**rows), *bad)
    capsys.readouterr()
    assert tree(tmp_path / "repo") == before
    # Once a filing is registered, a later check leaves its receipt as it is.
    assert fetch("--record-filing", review(**rows), "--reviewed-snapshot", digest)[0] == 0
    registered = tree(tmp_path / "repo")
    assert receipt.exists() and fetch("--check-filing", review(**rows), "--reviewed-snapshot", digest)[0] == 0
    assert tree(tmp_path / "repo") == registered


def test_a_plain_saved_copy_registers_against_the_markdown_the_fetch_reads(monkeypatch, tmp_path, capsys):
    record, fetch, review, receipt, digest = reviewed_filing(monkeypatch, tmp_path, capsys, RENDERED, OLDER)
    register = lambda **rows: fetch("--record-filing", review(**rows), "--reviewed-snapshot", digest)
    # Without the reviewed rows the export has no single placement, and its date line is unaccounted for.
    rc, report = register()
    assert rc == 1 and report["file_reasons"][0].startswith("no single placement of this export") and not receipt.exists()
    # A second account belongs to the joint check of all recordings, never to one source.
    rc, report = register(source_ranges=[[2, 7, 2]], second_account=[[1, 1]])
    assert rc == 1 and report["file_reasons"] == ["second_account needs the joint check with --also-source"]
    # A line of speech is no context.
    rc, report = register(source_ranges=[[2, 5, 2], [7, 7, 7]], source_context=[[1, 1], [6, 6]])
    assert rc == 1 and report["file_reasons"] == ["source_context lists a turn or a time from source line 6 to 6"]
    assert not receipt.exists()
    rc, report = register(source_ranges=[[2, 7, 2]], source_context=[[1, 1]])
    assert rc == 0 and report["verification"] == "already-filed"
    note = json.loads(receipt.read_text())
    assert note["source_ranges"] == {"planning.md": {"source_ranges": [[2, 7, 2]], "source_context": [[1, 1]]}}
    assert note["coverage"] == "full-v1" and "sections" not in note
    kept = receipt.read_bytes()
    # The repeat read verifies the same reviewed rows, so a changed word, name or time reopens the filing.
    assert fetch() == (0, dict(report, filing_sha256=hashlib.sha256(kept).hexdigest()))
    original = record.read_text(encoding="utf-8")
    for old, new in (("At noon.", "At one."), ("Ray: At", "Roy: At"), ("00:04:00", "00:14:00"), ("Ada: See you then.\n", "")):
        record.write_text(original.replace(old, new, 1), encoding="utf-8")
        assert fetch()[0] == 1 and receipt.read_bytes() == kept, old
    record.write_text(original, encoding="utf-8")
    assert fetch()[0] == 0
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, {**TEXTS, "t.k2": RENDERED}, listing=row("doc1", "2026-10-05T15:00:00Z")),
                    "--window", "2026-10-05", "2026-10-05") == 0
    assert json.loads(capsys.readouterr().out)["unsaved"] == []


# The meeting transcript stops inside a turn that a second recorder completes, and the file writes the turn once.
SHARED_TURN, REST = "At noon, by the clock tower", " near the station."


def test_a_turn_the_document_holds_whole_on_a_line_a_recorder_completes_registers(monkeypatch, tmp_path, capsys):
    """1.13.0: the joint check passed such a filing, and the named fetch, which reads the document alone, refused it."""
    transcript = RENDERED.replace("**Ray: **At noon.", f"**Ray: **{SHARED_TURN}")
    record, fetch, review, receipt, digest = reviewed_filing(
        monkeypatch, tmp_path, capsys, transcript, OLDER.replace("Ray: At noon.", f"Ray: {SHARED_TURN}{REST}"))
    rows = dict(source_ranges=[[2, 4, 2], [6, 7, 6]], split_turns=[[5, 5]], source_context=[[1, 1]])
    rc, report = fetch("--check-filing", review(**rows), "--reviewed-snapshot", digest)
    assert rc == 0 and report["verification"] == "checked-only" and report["file_verdicts"] == ["OK"], report
    assert not receipt.exists()
    rc, report = fetch("--record-filing", review(**rows), "--reviewed-snapshot", digest)
    assert rc == 0 and report["verification"] == "already-filed"
    assert json.loads(receipt.read_text())["source_ranges"] == {"planning.md": rows}
    kept = receipt.read_bytes()
    # The repeat read checks the turn the same way, so a changed word in it reopens the filing.
    assert fetch()[0] == 0
    original = record.read_text(encoding="utf-8")
    for old, new in (("clock tower", "clock house"), ("by the clock", "by clock"), (f"Ray: {SHARED_TURN}", f"Roy: {SHARED_TURN}")):
        record.write_text(original.replace(old, new, 1), encoding="utf-8")
        assert fetch()[0] == 1 and receipt.read_bytes() == kept, old
    record.write_text(original, encoding="utf-8")
    assert fetch()[0] == 0


def test_the_named_fetch_refuses_a_turn_whose_rest_another_recording_carries(monkeypatch, tmp_path, capsys):
    """The document holds the whole turn and the file only its beginning: the rest is on another export's line, which
    only the joint check reads."""
    transcript = RENDERED.replace("**Ray: **At noon.", f"**Ray: **{SHARED_TURN}{REST}")
    record, fetch, review, receipt, digest = reviewed_filing(
        monkeypatch, tmp_path, capsys, transcript, OLDER.replace("Ray: At noon.", f"Ray: {SHARED_TURN}"))
    rows = dict(source_ranges=[[2, 4, 2], [6, 7, 6]], split_turns=[[5, 5]], source_context=[[1, 1]])
    rc, report = fetch("--check-filing", review(**rows), "--reviewed-snapshot", digest)
    assert rc == 1 and report["verification"] == "reconcile-source" and report["file_reasons"] == [
        "split_turns lists source line 5, and 3 word(s) of it are on no saved line it lists: they need the joint check with --also-source"]
    # The beginning of the turn with a word changed, or with another speaker.
    for saved in (OLDER.replace("Ray: At noon.", "Ray: At noon, by the old clock tower near the station."),
                  OLDER.replace("Ray: At noon.", f"Roy: {SHARED_TURN}{REST} Or later.")):
        record.write_text(saved, encoding="utf-8")
        rc, report = fetch("--check-filing", review(**rows), "--reviewed-snapshot", digest)
        assert rc == 1 and report["file_reasons"][0].startswith("split_turns lists source line 5 and saved line 5, which differ in the "), report
    assert not receipt.exists()


def test_reviewed_sections_register_for_the_google_source_of_an_older_filing(monkeypatch, tmp_path, capsys):
    heads = ["## Opening session", "## Closing session"]
    saved = ("# Planning call\n\n> Sources: Gemini doc `doc1` and a second recorder\n**Date:** 2026-10-05\n"
             "Two recordings captured this call.\n\n" + heads[0] + "\n\n" + PLAIN.partition("\n")[2].rpartition("\n")[0]
             + "\n\n" + heads[1] + "\n\n[00:10] Ada: Back again.\n[00:12] Ray: Bye for now.\n\n## Generated notes\n- none\n")
    record, fetch, review, receipt, digest = reviewed_filing(monkeypatch, tmp_path, capsys, RENDERED, saved)
    intro = hashlib.sha256(saved[:saved.index(heads[0])].encode()).hexdigest()
    rows = dict(primary_sections=heads, introduction_sha256=intro, source_sha256=digest,
                source_ranges=[[2, 6, 1]], source_context=[[1, 1], [7, 7]])
    register = lambda **change: fetch("--record-filing", review(**dict(rows, **change)), "--reviewed-snapshot", digest)
    # The row names this fetch by the digest in its source snapshot line.
    rc, report = register(source_sha256="0" * 64)
    assert rc == 1 and report == {"error": "ERROR: primary_sections needs source_sha256 equal to the SHA-256 of this row's export"}
    rc, report = register(primary_sections=heads[:1])
    assert rc == 1 and report == {"error": "ERROR: primary_sections needs two to 32 distinct ## headings"} and not receipt.exists()
    rc, report = register(introduction_sha256="0" * 64)
    assert rc == 1 and report["file_reasons"] == ["no verbatim section the check can read"] and not receipt.exists()
    rc, report = register()
    assert rc == 0 and report["file_verdicts"] == ["OK"]
    note = json.loads(receipt.read_text())
    assert note["sections"] == {"planning.md": {"primary_sections": heads, "introduction_sha256": intro}}
    assert note["source_ranges"]["planning.md"]["source_context"] == [[1, 1], [7, 7]]
    kept = receipt.read_bytes()
    assert fetch()[1]["verification"] == "already-filed"
    # A heading the review never listed, or a changed word, reopens the filing on the repeat read.
    for old, new in (("\n\n" + heads[1], "\n\n## Aside\n\nRay: A hidden turn.\n\n" + heads[1]), ("At noon.", "At one.")):
        record.write_text(saved.replace(old, new, 1), encoding="utf-8")
        assert fetch()[0] == 1 and receipt.read_bytes() == kept
    record.write_text(saved, encoding="utf-8")
    assert fetch()[0] == 0
    # A record whose sections were removed no longer verifies: the file has no single speech heading.
    stripped = json.loads(kept)
    del stripped["sections"]
    receipt.write_text(json.dumps(stripped))
    assert fetch()[0] == 1
    receipt.write_bytes(kept)
    assert fetch()[0] == 0


def test_a_google_document_with_no_speech_registers_as_reviewed_context(monkeypatch, tmp_path, capsys):
    heads = ["## Opening session", "## Closing session"]
    empty = "\ufffc\nUntitled recording\nOct 5, 2026\nRecording ended after 00:00:04"
    saved = ("# Planning call\n\n> Sources: Gemini doc `doc1` and a second recorder\n\n" + heads[0]
             + "\n\n[00:04] Ada: What time?\n[00:06] Ray: At noon.\n\n" + heads[1]
             + "\n\n[00:10] Ada: Back again.\n[00:12] Ray: Bye for now.\n\n## Generated notes\n- none\n")
    record, fetch, review, receipt, digest = reviewed_filing(monkeypatch, tmp_path, capsys, empty, saved)
    rows = dict(primary_sections=heads, source_sha256=digest, source_ranges=[], source_context=[[2, 4]])
    register = lambda **change: fetch("--record-filing", review(**dict(rows, **change)), "--reviewed-snapshot", digest)
    rc, report = register(source_context=[[2, 3]])
    assert rc == 1 and report["file_reasons"][0].startswith("1 source line(s) unaccounted for") and not receipt.exists()
    del rows["source_context"]
    rc, report = register()
    assert rc == 1 and report["error"].startswith("ERROR: primary_sections needs source_ranges, or for an export with no speech")
    rows["source_context"] = [[2, 4]]
    assert register()[0] == 0 and fetch()[1]["verification"] == "already-filed"
    assert json.loads(receipt.read_text())["source_ranges"] == {"planning.md": {"source_ranges": [], "source_context": [[2, 4]]}}
    # Speech that appears in the document later is a changed source, and the filing reopens.
    spoken = FakeDrive(TABS, {**TEXTS, "t.k2": empty + "\nAda: One more thing."}, listing=row("doc1", "2026-10-05T15:00:00Z"))
    assert run_main(monkeypatch, tmp_path, spoken, "standup", "--date", "2026-10-05") == 1
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["reason"] == "source differs from the reviewed filing"


# --- 1.11.0: a shortcut is no document, a reviewed document ID, an image address apart from notes and speech -----

SHORTCUT = "application/vnd.google-apps.shortcut"
MEETINGS = "repo/transcripts/meetings"
NAMED = ("standup", "--date", "2026-10-05")
LISTED = row("doc1", "2026-10-05T15:00:00Z")
IMAGE = "![](https://lh7-rt.googleusercontent.com/docsz/AD_4nX{token}?key={key})"
PICTURED = {"t.notes": "Summary of the meeting.\n\n" + IMAGE.format(token="first", key="k1"), "t.k2": DIALOGUE}
RESIGNED = {**PICTURED, "t.notes": "Summary of the meeting.\n\n" + IMAGE.format(token="second", key="k2")}
last_line = lambda capsys: json.loads(capsys.readouterr().out.splitlines()[-1])


def test_named_fetch_sets_a_shortcut_aside_and_reads_the_one_document(monkeypatch, tmp_path, capsys):
    """An operations owner, 2026-12-20: five named fetches returned a document and a shortcut and stopped as two documents."""
    listing = LISTED + row("link1", "2026-10-05T15:00:00Z", kind=SHORTCUT)
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, TEXTS, listing=listing), *NAMED) == 0
    assert "Found doc: doc1 (1 shortcut(s) with a matching name set aside: link1)" in capsys.readouterr().out
    assert "**Source ID:** google-drive:doc1" in (tmp_path / MEETINGS / "standup-2026-10-05.md").read_text()


@pytest.mark.parametrize("listing,word", [
    (row("link1", "2026-10-05T15:00:00Z", kind=SHORTCUT), "No matching doc"),  # a shortcut alone
    (LISTED + row("doc2", "2026-10-05T16:00:00Z") + row("link1", "2026-10-05T15:00:00Z", kind=SHORTCUT), "More than one doc"),
    (LISTED + "nextPageToken: more\n", "More than one doc"),  # one page cannot show there is only one
])
def test_named_fetch_keeps_an_ambiguous_match_open(monkeypatch, tmp_path, capsys, listing, word):
    drive = FakeDrive(TABS, TEXTS, listing=listing)
    assert run_main(monkeypatch, tmp_path, drive, *NAMED) == 1
    err = capsys.readouterr().err
    assert word in err and "--document-id" in err
    assert not (tmp_path / MEETINGS).exists() and [tool for tool, _ in drive.calls] == ["search_drive_files"]


def test_a_reviewed_document_id_reads_that_document_with_no_search(monkeypatch, tmp_path, capsys):
    """The same owner: a shortcut alone matched, because the document had a later modified date. A reviewed ID reads it."""
    drive = FakeDrive(TABS, TEXTS, listing=LISTED + row("doc2", "2026-10-05T16:00:00Z"))
    assert run_main(monkeypatch, tmp_path, drive, *NAMED, "--document-id", "doc2") == 0
    assert "search_drive_files" not in [tool for tool, _ in drive.calls]
    assert {a["document_id"] for tool, a in drive.calls if tool == "inspect_doc_structure"} == {"doc2"}
    assert "**Source ID:** google-drive:doc2" in (tmp_path / MEETINGS / "standup-2026-10-05.md").read_text()
    assert last_line(capsys)["verification"] == "OK"
    for bad in (["--document-id", "not an id"], ["--document-id", "doc2", "--window", "2026-10-05", "2026-10-05"]):
        with pytest.raises(SystemExit):
            run_main(monkeypatch, tmp_path, drive, "standup", *bad)


def test_a_reviewed_document_id_is_checked_against_the_saved_header_and_tab(monkeypatch, tmp_path, capsys):
    reviewed = (*NAMED, "--document-id")
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, TEXTS), *reviewed, "doc1") == 0
    saved = tmp_path / MEETINGS / "standup-2026-10-05.md"
    before = saved.read_bytes()
    capsys.readouterr()
    # The saved meeting names doc1 and its transcript tab. Another document or another tab is refused before any read.
    for options, word in ((["doc2"], "names another Google document (doc1)"),
                          (["doc1", "--transcript-tab-id", "t.notes"], "names transcript tab t.k2, not t.notes")):
        refused = FakeDrive(TABS, TEXTS)
        assert run_main(monkeypatch, tmp_path, refused, *reviewed, *options) == 1
        assert word in capsys.readouterr().err and refused.calls == [] and saved.read_bytes() == before
    # The saved tab ID finds the transcript, whatever the tab is now called.
    retitled = [TABS[0], {"tab_id": "t.k2", "title": "Recording"}]
    assert run_main(monkeypatch, tmp_path, FakeDrive(retitled, TEXTS), *reviewed, "doc1") == 0
    assert last_line(capsys)["verification"] == "OK" and saved.read_bytes() == before
    # A document that no longer holds the saved tab is not the saved meeting's source.
    gone = [TABS[0], {"tab_id": "t.new", "title": "Transcript"}]
    assert run_main(monkeypatch, tmp_path, FakeDrive(gone, {**TEXTS, "t.new": DIALOGUE}), *reviewed, "doc1") == 1
    assert "which the reviewed document does not hold" in capsys.readouterr().err and saved.read_bytes() == before


def test_a_changed_image_address_is_told_apart_from_changed_notes_and_speech(monkeypatch, tmp_path, capsys):
    """The same owner: 18 image addresses in the notes of five documents had changed, and two filings failed the whole
    snapshot check. Google signs a new address for the same image. The saved copy is evidence and stays as it is."""
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, PICTURED, listing=LISTED), *NAMED) == 0
    saved = tmp_path / MEETINGS / "standup-2026-10-05.md"
    before = saved.read_bytes()
    assert b"key=REDACTED" in before and b"key=k1" not in before and "image_links" not in last_line(capsys)
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, RESIGNED, listing=LISTED), *NAMED) == 0
    told = last_line(capsys)
    assert told["verification"] == "OK" and told["image_links"] == {"in_source": 1, "changed": 1}
    # A new key on the same address changes the digest too. No key is kept, so there is none to count it by.
    rekeyed = {**PICTURED, "t.notes": PICTURED["t.notes"].replace("key=k1", "key=k9")}
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, rekeyed, listing=LISTED), *NAMED) == 0
    assert last_line(capsys)["image_links"] == {"in_source": 1, "changed": 0}
    # Changed notes, a changed word of speech and a removed image are no image address: the fetch stops, as before.
    for texts in ({**RESIGNED, "t.notes": RESIGNED["t.notes"].replace("Summary", "Amended summary")},
                  {**RESIGNED, "t.k2": DIALOGUE.replace("reply 1.", "reply one.")},
                  {**PICTURED, "t.notes": "Summary of the meeting."}):
        assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, texts, listing=LISTED), *NAMED) == 1
        assert "exists with different content" in capsys.readouterr().err
    assert saved.read_bytes() == before and list(saved.parent.iterdir()) == [saved]


def test_window_counts_a_meeting_saved_when_only_an_image_address_changed(monkeypatch, tmp_path, capsys):
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, PICTURED, listing=LISTED), *NAMED) == 0
    capsys.readouterr()
    window = ("--window", "2026-10-05", "2026-10-05")
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, RESIGNED, listing=LISTED), *window) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["unsaved"] == [] and result["review_required"] == [] and result["image_links_changed"] == ["doc1"]
    assert result["documents"][0]["source_check"] == "image-links-changed"
    amended = {**RESIGNED, "t.notes": RESIGNED["t.notes"] + " Amendment."}
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, amended, listing=LISTED), *window) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["unsaved"] == ["doc1"] and result["image_links_changed"] == []
    assert result["documents"][0]["source_check"] == "changed"


def test_a_registered_filing_reports_a_changed_image_address_and_stays_filed(monkeypatch, tmp_path, capsys):
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, PICTURED, listing=LISTED), *NAMED) == 0
    meetings = tmp_path / MEETINGS
    initial, = meetings.iterdir()
    stamp, = [line for line in initial.read_text().splitlines() if line.startswith("**Source snapshot:**")]
    one, two = meetings / "first.md", meetings / "second.md"
    initial.rename(one)
    middle = DIALOGUE.index("00:06:00")
    for path, part in ((one, DIALOGUE[:middle]), (two, DIALOGUE[middle:])):
        path.write_text("# Two sources\n> Sources: Gemini doc `doc1` and Plaud recording `rec1`\n"
                        + stamp + "\n---\n## Verbatim transcript\n" + part)
    manifest = tmp_path / "saved.json"
    manifest.write_text(json.dumps([{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in (one, two)]))
    capsys.readouterr()
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, PICTURED, listing=LISTED), *NAMED, "--record-filing", str(manifest)) == 0
    registered = last_line(capsys)
    note = json.loads(Path(registered["filing_record"]).read_text())
    assert "image_links" not in registered and len(note["text"]) == 64 and len(note["image_links"]) == 1
    assert "earlier_snapshots" not in note and "googleusercontent" not in json.dumps(note)
    before = tree(tmp_path / "repo")
    # Google signs a new address: the filing stays filed, the difference is told at every read, and nothing is rewritten.
    for _ in range(2):
        assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, RESIGNED, listing=LISTED), *NAMED) == 0
        report = last_line(capsys)
        assert report["verification"] == "already-filed" and report["image_links"] == {"in_source": 1, "changed": 1}
    # Changed notes or speech are no image address.
    for texts in ({**RESIGNED, "t.notes": RESIGNED["t.notes"] + " Amendment."},
                  {**RESIGNED, "t.k2": DIALOGUE.replace("reply 1.", "reply one.")}):
        assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, texts, listing=LISTED), *NAMED) == 1
        report = last_line(capsys)
        assert report["verification"] == "reconcile-source" and report["reason"] == "source differs from the reviewed filing"
    # The window reads the same record.
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, RESIGNED, listing=LISTED), "--window", "2026-10-05", "2026-10-05") == 0
    assert json.loads(capsys.readouterr().out)["image_links_changed"] == ["doc1"]
    assert tree(tmp_path / "repo") == before


def test_a_first_check_accepts_an_earlier_stamp_only_when_the_saved_copy_shows_why(monkeypatch, tmp_path, capsys):
    """A header's stamp is the digest of an earlier read. Once an address changed, no read gives that digest again."""
    assert run_main(monkeypatch, tmp_path, FakeDrive(TABS, PICTURED, listing=LISTED), *NAMED) == 0
    meetings = tmp_path / MEETINGS
    initial, = meetings.iterdir()
    record = initial.rename(meetings / "kept.md")
    manifest = tmp_path / "saved.json"
    manifest.write_text(json.dumps([{"path": str(record), "sha256": hashlib.sha256(record.read_bytes()).hexdigest()}]))
    before = tree(tmp_path / "repo")
    capsys.readouterr()

    def check(texts, *options):
        return run_main(monkeypatch, tmp_path, FakeDrive(TABS, texts, listing=LISTED), *NAMED, *options), last_line(capsys)

    rc, report = check(RESIGNED, "--check-filing", str(manifest))
    assert rc == 0 and report["verification"] == "checked-only" and report["image_links"] == {"in_source": 1, "changed": 1}
    # Notes that changed, or a document with no image address to explain the other digest, keep the conflict.
    for texts in ({**RESIGNED, "t.notes": RESIGNED["t.notes"].replace("Summary", "Amended summary")}, TEXTS):
        rc, report = check(texts, "--check-filing", str(manifest))
        assert rc == 1 and report["reason"] == "conflicting source snapshot in a meeting header"
    assert tree(tmp_path / "repo") == before
    # Registration records the earlier stamp: the reviewed difference is told once, and the record then stands.
    rc, report = check(RESIGNED, "--record-filing", str(manifest))
    assert rc == 0 and report["image_links"] == {"in_source": 1, "changed": 1}
    note = json.loads(Path(report["filing_record"]).read_text())
    assert len(note["earlier_snapshots"]) == 1 and note["earlier_snapshots"][0] in record.read_text()
    rc, report = check(RESIGNED)
    assert rc == 0 and report["verification"] == "already-filed" and "image_links" not in report
    assert record.read_bytes() == before["transcripts/meetings/kept.md"]


def test_a_reviewed_snapshot_from_before_an_address_changed_still_binds_the_archive(monkeypatch, tmp_path, capsys):
    words = "00:04:00\nAda: What time?\nRay: At noon.\nAda: See you then."
    meetings = tmp_path / MEETINGS
    meetings.mkdir(parents=True)
    record, manifest = meetings / "short.md", tmp_path / "saved.json"
    record.write_text("> Sources: Gemini doc `doc1` and Plaud recording `rec1`\n---\n## Verbatim transcript — primary source\n"
                      + words + "\n## Generated notes\n### Notes\n\nSummary of the meeting.\n\n"
                      + IMAGE.format(token="first", key="REDACTED") + "\n")
    manifest.write_text(json.dumps([{"path": str(record), "sha256": hashlib.sha256(record.read_bytes()).hexdigest()}]))

    def fetch(texts, *options):
        drive = FakeDrive(TABS, {**texts, "t.k2": words}, listing=LISTED)
        return run_main(monkeypatch, tmp_path, drive, *NAMED, *options), last_line(capsys)

    reviewed = ("--check-filing", str(manifest), "--reviewed-snapshot", fetch(PICTURED)[1]["source_snapshot"].split("sha256:")[-1])
    assert fetch(PICTURED, *reviewed)[0] == 0
    # The address changed after the review, and the saved notes show that nothing else did.
    rc, report = fetch(RESIGNED, *reviewed)
    assert rc == 0 and report["verification"] == "checked-only" and report["image_links"] == {"in_source": 1, "changed": 1}
    # Changed notes are another source than the one reviewed.
    rc, report = fetch({**RESIGNED, "t.notes": RESIGNED["t.notes"].replace("Summary", "Amended summary")}, *reviewed)
    assert rc == 1 and report["reason"] == "source differs from the reviewed snapshot"
