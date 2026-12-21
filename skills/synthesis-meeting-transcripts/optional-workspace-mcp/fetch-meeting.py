#!/usr/bin/env python3
"""Fetch an AI-generated meeting transcript (Gemini notes + full word-for-word transcript)
from Google Drive via a self-hosted workspace-mcp server, and save to the project's local
transcript archive. Standard library only.

Cross-platform: macOS, Linux, Windows.

Usage:
  fetch-meeting.py [MEETING-NAME] [--date YYYY-MM-DD] [--account EMAIL]
  fetch-meeting.py --window FROM THROUGH        # which docs in the window are saved, and how far the watermark may move
  fetch-meeting.py --staged-filings             # at commit time: every file staged in a source-filings folder is a valid record
  fetch-meeting.py --covers PATH                # at commit time: a valid filing record lists this meeting file's staged bytes

Examples:
  fetch-meeting.py                      # today's standup (default)
  fetch-meeting.py standup              # today's standup
  fetch-meeting.py standup --date 2026-04-21
  fetch-meeting.py "PDE Leadership"     # uses generic_pattern from config
  fetch-meeting.py standup --account me@work.example.com   # override account
  fetch-meeting.py standup --date 2026-04-21 --document-id DOC_ID   # a reviewed document, with no search
  fetch-meeting.py --window 2026-10-01 2026-10-05

Config: reads .agents/meeting-transcripts.yaml starting from CWD and walking up.
Falls back to .claude/meeting-transcripts.yaml for existing projects.

The transcript is chosen by the document's own tab ID (`--transcript-tab-id`, or config
`transcript_tab_id`), else by a tab title (config `transcript_tab_title`, default "Transcript")
that exactly one tab in a complete tab list carries. A tool error is "unknown", never "no
transcript". Exit 0 saved and verified; 1 not found, unknown or incomplete; 2 bad usage.

The search reads names and modified dates, and a shortcut is never taken for a document: exactly one
document must match. `--document-id` reads a reviewed document instead, after checking it against the
saved header and transcript tab. A Google image address that changed is reported apart from changed
notes or speech: Google signs a new address for the same image, and no image is ever compared.

`--staged-filings` and `--covers` are for a transcripts repository's pre-commit hook. They read the git index of the
repository here and nothing else, write nothing, load no config and reach no server; any error exits nonzero.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[2]))  # the plugin root, which holds synthesis/
import mcp_client  # noqa: E402
import verify_transcripts  # noqa: E402
try:
    from synthesis.yamlish import load_mapping  # noqa: E402
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)

DOC_TYPE = "application/vnd.google-apps.document"
SHORTCUT_TYPE = "application/vnd.google-apps.shortcut"
PAGE_SIZE = 100
call = lambda url, account, tool, **args: mcp_client.call_tool(tool, {"user_google_email": account, **args}, url, "fetch-meeting.py")
modified_in = lambda start, through: f'modifiedTime > "{start}T00:00:00" and modifiedTime < "{through + dt.timedelta(days=1)}T00:00:00"'

# --- Config loading (the plugin's YAML reader, synthesis/yamlish.py) ---


def find_config() -> Path:
    """Walk up from CWD looking for meeting-transcripts.yaml config."""
    d = Path.cwd().resolve()
    while d != d.parent:
        for config_dir in (".agents", ".claude"):
            candidate = d / config_dir / "meeting-transcripts.yaml"
            if candidate.exists():
                return candidate
        d = d.parent
    raise FileNotFoundError(
        "No .agents/meeting-transcripts.yaml or .claude/meeting-transcripts.yaml "
        "found in current tree. "
        "See synthesis-meeting-transcripts/references/setup.md for the schema."
    )


def load_config(path: Path) -> dict:
    cfg = load_mapping(path.read_text(encoding="utf-8"), str(path))
    required = ["workspace", "google_account", "transcripts_path", "transcripts_repo"]
    missing = [k for k in required if not cfg.get(k)]
    if missing:
        raise ValueError(f"Config {path} missing required keys: {missing}; see references/setup.md")
    cfg["transcripts_repo"] = str(Path(cfg["transcripts_repo"]).expanduser())
    return cfg


def resolve_pattern(cfg: dict, meeting: str) -> str:
    """Look up meeting_patterns[name], else substitute into generic_pattern."""
    patterns = cfg.get("meeting_patterns") or {}
    if meeting in patterns:
        return patterns[meeting]
    generic = cfg.get("generic_pattern") or 'name contains "{{name}}" and name contains "Notes by Gemini"'
    return generic.replace("{{name}}", meeting)


def slugify(name: str) -> str:
    s = re.sub(r"[^\w\s-]", "", name.lower()).strip()
    return re.sub(r"[\s_-]+", "-", s)


def server_reachable(url: str) -> bool:
    try:
        with mcp_client.OPENER.open(urllib.request.Request(url.rsplit("/mcp", 1)[0] + "/health"), timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


# --- Tabs: chosen by stable ID; every way of not finding one has its own reason (IR-57) ---------


def tab_inventory(text: str, file_id: str) -> tuple:
    """(tabs, complete) from inspect_doc_structure's JSON. Unparseable is not "no tabs"."""
    head = f"Document structure analysis for {file_id}:"
    body = text.split(head, 1)[1] if head in text else text
    body = body.rsplit("\n\nLink: ", 1)[0].strip()
    try:
        document = mcp_client.strict_json(body)
    except ValueError:
        return None, False
    if not isinstance(document, dict) or not isinstance(document.get("tabs"), list):
        return None, False
    complete = document.get("tabsComplete", True) is True and document.get("truncated", False) is False \
        and not document.get("nextPageToken")
    tabs, pending = [], list(document["tabs"])
    while pending:
        tab = pending.pop(0)
        tab_id = tab.get("tab_id", tab.get("tabId")) if isinstance(tab, dict) else None
        if not isinstance(tab_id, str) or not tab_id or any(t["tab_id"] == tab_id for t in tabs) or len(tabs) > 1000:
            raise ValueError("missing or duplicate tab ID")
        tabs.append({"tab_id": tab_id, "title": str(tab.get("title", ""))})
        pending.extend(tab.get("child_tabs", tab.get("childTabs", [])) or [])
    return tabs, complete


def select_transcript(tabs, complete: bool, tab_id: str | None = None, title: str | None = None) -> dict:
    """Which tab holds the transcript. status: transcript, no-source or unknown, with a reason."""
    if tabs is None:
        return {"status": "unknown", "reason": "tab-inventory-unavailable"}
    if not complete:
        return {"status": "unknown", "reason": "tab-inventory-incomplete"}
    if tab_id:
        chosen = [t for t in tabs if t["tab_id"] == tab_id]
    else:
        chosen = [t for t in tabs if t["title"] == (title or "Transcript")]
        if len(chosen) > 1:
            return {"status": "unknown", "reason": "transcript-tab-title-not-unique"}
    if not chosen:
        return {"status": "no-source", "reason": "transcript-tab-absent"}  # only a complete inventory can say this
    return {"status": "transcript", "reason": None, "transcript_tab_id": chosen[0]["tab_id"]}


def fetch_document(url: str, account: str, file_id: str, tab_id: str | None, title: str | None) -> dict:
    try:
        structure = call(url, account, "inspect_doc_structure", document_id=file_id)
        try:
            tabs, complete = tab_inventory(structure, file_id)
        except ValueError as exc:
            return {"status": "unknown", "reason": "tab-inventory-unavailable", "detail": str(exc)}
        result = select_transcript(tabs, complete, tab_id, title)
        if result["status"] == "unknown":
            return result
        texts = {t["tab_id"]: call(url, account, "get_doc_as_markdown", document_id=file_id, tab_id=t["tab_id"],
                                   include_comments=False) for t in tabs}
    except ValueError as exc:  # an error is "unknown", never "no transcript"
        return {"status": "unknown", "reason": "tool-error", "detail": str(exc)}
    chosen = result.get("transcript_tab_id")
    result["notes"] = "\n\n".join(f"### {t['title']}\n\n{texts[t['tab_id']]}" for t in tabs if t["tab_id"] != chosen)
    result["transcript"] = texts.get(chosen, "")
    if result["status"] == "transcript" and not result["transcript"].strip():
        result.update(status="no-source", reason="transcript-tab-empty")
    return result


# --- The window: every source doc, saved or not (IR-55) ---------------------------------------


ROW = re.compile(r'Name: "(?P<name>[^"\n]*)" \(ID: (?P<id>[A-Za-z0-9_-]+)(?:, Type: (?P<type>[^,)]+))?'
                 r'(?:[^)\n]*?Created: (?P<created>[0-9T:.+\-Z]+))?(?:[^)\n]*?Modified: (?P<modified>[0-9T:.+\-Z]+))?')
MARGIN_HOURS = 2  # this check reads Drive, never a calendar; on 2026-10-08 it passed two meetings still under way


GOOGLE_DOC_REFERENCE = re.compile(
    r"(?<![\w./-])(?:google-drive:|(?:https?://docs\.google\.com)?/document/(?:u/\d+/)?d/)([A-Za-z0-9_-]+)", re.I)
SOURCE_ROW = re.compile(r"^[ \t]*(?:>[ \t]*)?(?:\*\*)?Sources?:(?:\*\*)?[ \t]*", re.I)
LABELED_GOOGLE_ID = re.compile(
    r'\b(?:(?:Gemini(?: notes?)?|Google) doc(?:ument)?(?: "[^"\n]+",? (?:Google )?Drive)?(?: ID)?|Google Drive ID)'
    r"[ \t]*:?[ \t]*`([A-Za-z0-9_-]+)`", re.I)
TAB_LINE = re.compile(r"^[ \t>]*\**Transcript tab ID:?\**:?[ \t]*`?([A-Za-z0-9._-]+)`?[ \t]*$", re.I)
# Google signs a new address for the same Docs image from time to time, so an address is no part of what a document says.
IMAGE_LINK = re.compile(r"https?://(?:(?:[A-Za-z0-9-]+\.)*googleusercontent\.com|docs\.google\.com/docs-images-rt)/[^\s)\"'<>]*")
plain = lambda text: IMAGE_LINK.sub("google-image", text.replace("\r\n", "\n"))


def candidates(listing: str) -> tuple:
    """The search's rows as (documents, shortcuts). A shortcut is a pointer whose target the search does not show, so it
    never stands for a document. A row whose type the listing leaves out counts as a document."""
    kinds = {m["id"]: m["type"] for m in ROW.finditer(listing)}
    ids = sorted(set(re.findall(r"ID:\s*([A-Za-z0-9_-]+)", listing)))
    return [i for i in ids if kinds.get(i) in (None, DOC_TYPE)], [i for i in ids if kinds.get(i) == SHORTCUT_TYPE]


def reviewed_document(out_file: Path, file_id: str, tab_id) -> tuple:
    """(the transcript tab the saved headers name for this document, why a reviewed ID is refused). Only saved text is checked."""
    tabs = set()
    for path, lines, ids in filed_headers(out_file.parent):
        if file_id in ids:
            tabs.update(tab for line in lines for tab in TAB_LINE.findall(line) if tab.casefold() != "none")
        elif path == out_file and ids:
            return None, f"{out_file.name} names another Google document ({', '.join(sorted(ids))})"
    if len(tabs) > 1:
        return None, f"the saved headers name {len(tabs)} transcript tabs for this document"
    saved = next(iter(tabs), None)
    if saved and tab_id and saved != tab_id:
        return None, f"the saved header names transcript tab {saved}, not {tab_id}"
    return saved, None


def source_text(selected: dict) -> str:
    """The digest of what the document says, its Google image addresses set aside."""
    said = {key: plain(value) if key in ("notes", "transcript") else value for key, value in selected.items()}
    return hashlib.sha256(json.dumps(said, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def image_links(text: str) -> list:
    """Each Google image address as a short digest, its access key left out: a key is never kept."""
    return [hashlib.sha256(address.encode("utf-8")).hexdigest()[:16]
            for address in IMAGE_LINK.findall(verify_transcripts.redact_image_keys(text))]


def images_now(selected: dict, kept: list) -> dict:
    """The document's image addresses, and how many of them `kept` does not hold. A changed key alone counts as none."""
    now, left, changed = image_links(selected["notes"] + "\n" + selected["transcript"]), list(kept), 0
    for link in now:
        if link in left:
            left.remove(link)
        else:
            changed += 1
    return {"in_source": len(now), "changed": changed}


def earlier_read(paths, selected: dict):
    """What the saved copies show about a read whose digest differs from the document now: the image count when the
    document has a Google image address and the copies hold its notes word for word apart from such addresses; else None."""
    notes = plain(verify_transcripts.redact_image_keys(selected["notes"])).strip()
    saved = [verify_transcripts.read_exact(Path(path)).decode("utf-8", "replace") for path in paths]
    found = images_now(selected, [link for text in saved for link in image_links(text)])
    held = not notes or any(notes in plain(text) for text in saved)
    return found if found["in_source"] and held else None


def header_ids(text: str) -> tuple:
    """(source lines, every Google document they name) of a meeting file's header, read as a text file reads: its first
    4000 characters, the front matter, and the lines up to the first heading that is not a metadata heading."""
    header = text.replace("\r\n", "\n").replace("\r", "\n")[:4000]
    if header.startswith("---\n"):
        header = header.removeprefix("---").replace("\n---\n", "\n", 1)  # retain the metadata and following header
    lines, ids = [], set()
    for line in header.splitlines():
        if line.strip() == "---":
            break
        heading = re.match(r"^#{2,6}[ \t]+(.+)", line)
        if heading and heading[1].strip().casefold() not in {"source", "sources", "provenance", "metadata", "meeting details"}:
            break
        lines.append(line)
        ids.update(GOOGLE_DOC_REFERENCE.findall(line))
        if SOURCE_ROW.match(line):
            ids.update(LABELED_GOOGLE_ID.findall(line))
    return lines, ids


def filed_headers(meetings: Path):
    """Yield the active records, their source lines and every Google document they name."""
    for path in sorted(meetings.glob("*.md")) if meetings.is_dir() else []:
        if re.search(r"\.old-\d{14}\.md$", path.name):
            continue  # a retained export is not the active meeting record
        with path.open(encoding="utf-8", errors="replace") as stream:
            yield (path, *header_ids(stream.read(4000)))


def saved_ids(meetings: Path, account=None, document_ids=None, *, recheck=None) -> dict:
    indexed = {}
    for path, lines, ids in filed_headers(meetings):
        if document_ids is not None:
            ids = ids.intersection(document_ids)
        for doc_id in ids:
            indexed.setdefault(doc_id, []).append((path, lines))
    found = {}
    for doc_id, members in indexed.items():
        if account is not None:
            note, _ = read_filing(filing_path(meetings, account, doc_id))
            if note is not None:
                if (note.get("coverage") != "full-v1" or note.get("account") != account or note.get("source") != doc_id
                        or note["files"].keys() != {p.name for p, _ in members}):
                    continue
            elif len(members) > 1 or any(any(line.startswith("**Source snapshot:**") for line in lines)
                                          and not ordinary_export(lines, doc_id, account) for _, lines in members):
                continue
            if recheck and (note is not None or ordinary_export(members[0][1], doc_id, account)):
                if not recheck(doc_id, members[0][0], note):
                    continue
            if note is not None and any(hashlib.sha256(verify_transcripts.read_exact(p)).hexdigest() != note["files"][p.name]
                                        for p, _ in members):
                continue
        found[doc_id] = members[0][0].name
    return found


def ordinary_export(lines, file_id, account):
    fields = [line for line in lines if line.strip() and not line.startswith("# ") and not re.fullmatch(
        rf"\*\*Source snapshot:\*\* google-drive:{re.escape(file_id)} sha256:[0-9a-f]{{64}}", line)]
    ordinary = ["**Source:** Gemini meeting notes + full transcript",
                f"**Google Doc:** https://docs.google.com/document/d/{file_id}/edit",
                f"**Source ID:** google-drive:{file_id}"]
    return (len(fields) == 5 and fields[:3] == ordinary and fields[3].startswith("**Transcript tab ID:** ")
            and fields[4].startswith(f"**Fetched via:** workspace-mcp ({account}) — "))


def filing_path(meetings, account, file_id):
    key = hashlib.sha256(json.dumps([account, file_id]).encode()).hexdigest()
    return meetings.parent / "source-filings" / "google-drive" / (key + ".json")


def parse_filing(data: bytes) -> dict:
    note = json.loads(data)
    if not isinstance(note, dict) or not isinstance(note.get("files"), dict) or not 0 < len(note["files"]) <= 10000:
        raise ValueError("unreadable Google filing record; restore its reviewed copy")
    return note


def read_filing(path):
    try:
        data = verify_transcripts.read_exact(path)
    except FileNotFoundError:
        return None, None
    return parse_filing(data), hashlib.sha256(data).hexdigest()


def record_filing(path, note, replaces):
    """Publish a complete reviewed set. Concurrent or stale amendments cannot replace it."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Keep one lock inode. The OS releases the lock even if the process dies during a save.
    with (path.parent / ".filing.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        prior, revision = read_filing(path)
        if prior == note:
            return revision
        if revision != replaces:
            raise ValueError("filing changed; review the current receipt before replacing it")
        data = (json.dumps(note, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        staged = tempfile.NamedTemporaryFile(prefix=".filing-", suffix=".tmp", dir=path.parent, delete=False)
        try:
            with staged:
                staged.write(data)
                staged.flush()
                os.fsync(staged.fileno())
            os.replace(staged.name, path)
        finally:
            Path(staged.name).unlink(missing_ok=True)
        return hashlib.sha256(data).hexdigest()


def filed_elsewhere(target, account, file_id, snapshot, source, manifest, replaces, reviewed_snapshot=None, check_only=False,
                    selected=None):
    selected = selected or {"notes": "", "transcript": source}
    paths, identified = {}, set()
    for path, lines, ids in filed_headers(target.parent):
        if file_id in ids or path == target:
            paths[str(path.absolute())] = lines
        if file_id in ids:
            identified.add(str(path.absolute()))
    record = filing_path(target.parent, account, file_id)
    prior, revision = read_filing(record)
    if prior is None and not manifest:
        if not paths or (list(paths) == [str(target.absolute())] and ordinary_export(next(iter(paths.values())), file_id, account)):
            return None
    receipt = f"**Source snapshot:** google-drive:{file_id} sha256:{snapshot}"
    report = {"verification": "reconcile-source", "canonical_files": list(paths), "source_snapshot": receipt,
              "filing_record": str(record), "filing_sha256": revision, "file_verdicts": []}
    sections, known, superseded = {}, {snapshot}, set()

    def earlier(reason):
        """A read with another digest is this document when the saved copies show that only image addresses changed."""
        shown = earlier_read(paths, selected)
        if shown is None:
            return dict(report, reason=reason)
        report.setdefault("image_links", shown)  # reported at every check until a registration records the document as it is

    if manifest:
        # A row for reviewed sections names this fetch by the digest in its source snapshot line.
        expected, ranges = verify_transcripts.saved_file_hashes(manifest, sections=sections, source_sha256=snapshot)
        if set(expected) != set(paths):
            return dict(report, reason="reviewed file list differs from the current meeting set")
        if reviewed_snapshot is not None and reviewed_snapshot != snapshot:
            refused = earlier("source differs from the reviewed snapshot")
            if refused:
                return refused
        archived = reviewed_snapshot is not None
    else:
        if prior is None:
            return dict(report, reason="no reviewed filing record")
        if prior.get("coverage") != "full-v1":
            return dict(report, reason="verify all source lines before renewing this earlier filing")
        if prior.get("source") != file_id or prior.get("account") != account:
            return dict(report, reason="source differs from the reviewed filing")
        if prior.get("snapshot") != snapshot:
            if prior.get("text") != source_text(selected):
                return dict(report, reason="source differs from the reviewed filing")
            links = prior.get("image_links")
            report["image_links"] = images_now(selected, links if isinstance(links, list) else [])
        stamped = prior.get("earlier_snapshots")
        known.update([prior.get("snapshot"), *(stamped if isinstance(stamped, list) else [])])
        archived = prior.get("archived_snapshot") is True
        names = {Path(p).name for p in paths}
        if set(prior["files"]) != names:
            return dict(report, reason="filed meeting set changed", missing=sorted(prior["files"].keys() - names),
                        unexpected=sorted(names - prior["files"].keys()))
        expected = {p: prior["files"][Path(p).name] for p in paths}
        spans = prior.get("source_ranges", {})
        if not isinstance(spans, dict) or spans.keys() - names:
            return dict(report, reason="invalid source ranges in the filing")
        ranges = {p: spans[Path(p).name] for p in paths if Path(p).name in spans}
        kept = prior.get("sections", {})
        if not isinstance(kept, dict) or kept.keys() - names:
            return dict(report, reason="invalid sections in the filing")
        sections = {p: ((kept[Path(p).name]["primary_sections"], kept[Path(p).name].get("introduction_sha256"))
                        if Path(p).name in kept else None, set()) for p in paths}
    # A reviewed filing can carry the source snapshot for an older archive. A filename
    # match alone cannot identify the document, and an existing snapshot must agree.
    if archived and (not source or identified != set(paths)):
        return dict(report, reason="archived filings require a transcript and its document ID on every meeting")
    for lines in paths.values():
        stamps = [line for line in lines if line.startswith(f"**Source snapshot:** google-drive:{file_id} ")]
        if stamps and stamps != [receipt]:
            digest = stamps[0].removeprefix(f"**Source snapshot:** google-drive:{file_id} sha256:")
            if len(stamps) > 1 or not re.fullmatch("[0-9a-f]{64}", digest):
                return dict(report, reason="conflicting source snapshot in a meeting header")
            if digest not in known:
                superseded.add(digest)  # the stamp of an earlier read: the file is evidence and is never rewritten
        if not stamps and not archived:
            return dict(report, reason="a meeting lacks the current source snapshot")
    if superseded:
        refused = earlier("conflicting source snapshot in a meeting header")
        if refused:
            return refused
    try:
        checked = verify_transcripts.audit_files([Path(p) for p in paths], expected_hashes=expected,
                                                 source_transcript=source or None, source_ranges=ranges, sections=sections)
    except (OSError, ValueError) as exc:
        return dict(report, reason=str(exc))
    report["file_verdicts"] = [row["status"] for row in checked]
    accepted = {"OK"} if source else {"OK", "OK (no-source-transcript)"}
    if not all(status in accepted for status in report["file_verdicts"]):
        # What to look at, by line number. Never the words.
        return dict(report, reason="a filed transcript needs source verification",
                    file_reasons=[row.get("reason", "") for row in checked])
    if manifest and check_only:
        return dict(report, verification="checked-only")  # the checks of a registration, and nothing written
    if manifest:
        note = {"account": account, "source": file_id, "snapshot": snapshot, "coverage": "full-v1",
                "text": source_text(selected), "image_links": image_links(selected["notes"] + "\n" + selected["transcript"]),
                "source_ranges": {Path(p).name: r for p, r in ranges.items()},
                "files": {Path(p).name: digest for p, digest in expected.items()}}
        reviewed = {Path(p).name: dict(primary_sections=found[0][0], **(
            {"introduction_sha256": found[0][1]} if found[0][1] else {})) for p, found in sections.items() if found[0]}
        if reviewed:
            note["sections"] = reviewed
        if archived:
            note["archived_snapshot"] = True
        if superseded:
            note["earlier_snapshots"] = sorted(superseded)
        report["filing_sha256"] = record_filing(record, note, replaces)
    return dict(report, verification="already-filed")


def source_digest(selected):
    return hashlib.sha256(json.dumps(selected, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def export_text(title, account, file_id, selected, snapshot, fetched):
    if selected["status"] == "no-source":
        body = ("⚠️ summary-only — no verbatim transcript in the document.\n\n<!-- VERIFIER: no-source-transcript --> "
                f"{selected['reason']}\n\n## Tool notes — lossy derivative\n\n{selected['notes']}")
    else:
        body = f"## Tool notes — lossy derivative\n\n{selected['notes']}\n\n## Verbatim transcript\n\n{selected['transcript']}"
    return (f"{title}\n\n"
            f"**Source:** Gemini meeting notes + full transcript\n"
            f"**Google Doc:** https://docs.google.com/document/d/{file_id}/edit\n"
            f"**Source ID:** google-drive:{file_id}\n"
            f"**Source snapshot:** google-drive:{file_id} sha256:{snapshot}\n"
            f"**Transcript tab ID:** {selected.get('transcript_tab_id') or 'none'}\n"
            f"**Fetched via:** workspace-mcp ({account}) — {fetched}\n\n---\n\n{body}")


def saved_export(path, account, file_id, selected, snapshot, title=None) -> str:
    """How a saved ordinary export stands beside the document now: `same`, `image-links` (only Google image addresses, and
    so the snapshot line, differ) or `differs`. Reproduces the export with its original fetch date and never rewrites it."""
    text = verify_transcripts.read_exact(path).decode("utf-8")
    header = text.partition("\n\n---\n\n")[0]
    try:
        fetched = dt.date.fromisoformat(header.rpartition(" — ")[2])
    except ValueError:
        return "differs"
    heading = title or header.partition("\n")[0]
    if not heading.startswith("# "):
        return "differs"
    expected = verify_transcripts.redact_image_keys(export_text(heading, account, file_id, selected, snapshot, fetched))
    if text == expected:
        return "same"
    stamp = re.compile(rf"^\*\*Source snapshot:\*\* google-drive:{re.escape(file_id)} sha256:[0-9a-f]{{64}}$", re.M)
    apart = lambda copy: stamp.sub("", plain(copy), count=1)
    return "image-links" if IMAGE_LINK.search(expected) and apart(text) == apart(expected) else "differs"


def window(url: str, cfg: dict, account: str, start: dt.date, through: dt.date, now: dt.datetime | None = None) -> dict:
    """The window's docs, saved or not, by declared pattern and as `undeclared`, and the earliest moment that holds the bookmark."""
    now = (now or dt.datetime.now().astimezone()).replace(microsecond=0)
    generic = resolve_pattern(cfg, "Notes by Gemini")
    patterns = cfg.get("meeting_patterns") or {"(generic)": generic}
    docs, bounded = {}, []
    for name, pattern in list(patterns.items()) + ([("(undeclared)", generic)] if "(generic)" not in patterns else []):
        text = call(url, account, "search_drive_files", query=f"{pattern} and {modified_in(start, through)}",
                    page_size=PAGE_SIZE, detailed=True)
        rows = [m.groupdict() for m in ROW.finditer(text)]
        if len(rows) >= PAGE_SIZE or "nextPageToken:" in text or "incompleteSearch" in text:
            bounded.append(name)  # more may exist: the listing cannot be called complete
        for row in rows:
            if row["type"] in (None, DOC_TYPE):
                docs.setdefault(row["id"], {**row, "pattern": name})
    def recheck(doc_id, path, note):
        item = docs[doc_id]
        if item["pattern"] not in patterns:
            return True  # inventory only, no content read outside the declared patterns
        selected = fetch_document(url, account, doc_id, cfg.get("transcript_tab_id"), cfg.get("transcript_tab_title"))
        if selected["status"] == "unknown":
            item["source_check"] = "unknown"
            item["source_reason"] = selected["reason"]
            return False
        digest = source_digest(selected)
        if note is None:
            state = saved_export(path, account, doc_id, selected, digest)
        else:
            state = ("same" if note.get("snapshot") == digest else
                     "image-links" if note.get("text") == source_text(selected) else "differs")
        item["source_check"] = {"same": "verified", "image-links": "image-links-changed"}.get(state, "changed")
        return state != "differs"

    saved = saved_ids(Path(cfg["transcripts_repo"]) / cfg["transcripts_path"] / "meetings", account, docs, recheck=recheck)
    for doc_id, item in docs.items():
        item["saved"] = saved.get(doc_id)
        if item["saved"]:
            item.setdefault("source_check", "local-only")
        elif item.get("source_check") in ("verified", "image-links-changed"):
            item["source_check"] = "changed"  # a filed portion failed its local digest check
    listed = sorted(docs.values(), key=lambda d: d["modified"] or "")
    review = [d["id"] for d in listed if d["pattern"] in patterns and d.get("source_check") == "local-only"]
    unsaved = [d for d in listed if not d["saved"] and d["pattern"] in patterns]
    holds = [(dt.datetime.combine(through, dt.time(23, 59, 59), dt.timezone.utc), "the window's end, in UTC as Drive reads it"),
             (now - dt.timedelta(hours=MARGIN_HOURS), f"{MARGIN_HOURS} hours before the run: a meeting under way may have no doc yet")]
    holds += [(dt.datetime.fromisoformat(d["created"].replace("Z", "+00:00")) - dt.timedelta(seconds=1),
               f"just before unsaved doc {d['id']} was created") for d in unsaved if d["created"]]
    at, why = min(holds) if not set(bounded) & set(patterns) and all(d["created"] for d in unsaved) else (
        None, "a declared search may hide more docs, or an unsaved doc has no creation time")
    if any(d.get("source_check") == "unknown" for d in unsaved):
        at, why = None, "a declared document could not be verified against its source"
    return {"from": start.isoformat(), "through": through.isoformat(), "checked_at": now.isoformat(), "searched": patterns,
            "scope": f"Only these patterns were searched: {', '.join(patterns)}. A doc none of them matches is not in `documents` "
                     "and advance_through does not cover it; `undeclared` lists the Gemini notes docs no declared pattern found.",
            "documents": [d for d in listed if d["pattern"] in patterns], "unsaved": [d["id"] for d in unsaved],
            "review_required": review,
            "image_links_changed": [d["id"] for d in listed if d.get("source_check") == "image-links-changed"],
            "undeclared": [d for d in listed if d["pattern"] not in patterns],
            "bounded_patterns": bounded,
            "advance_through": at and at.astimezone(now.tzinfo).replace(microsecond=0).isoformat(), "advance_reason": why,
            "note": "the search shows what Drive returned; it cannot prove the listing complete"}


def save(out_file: Path, text: str, force: bool) -> None:
    text = verify_transcripts.redact_image_keys(text)  # an image's access key never reaches the repository
    if out_file.exists():
        if out_file.read_text(encoding="utf-8") == text:
            return
        if not force:
            raise FileExistsError(f"{out_file} exists with different content; use --force to replace it")
        out_file.rename(out_file.with_name(f"{out_file.stem}.old-{dt.datetime.now():%Y%m%d%H%M%S}.md"))
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(text, encoding="utf-8")


# --- At commit time: filing records and meeting files as the git index holds them ------------


RECORD_PATH = re.compile(r"(?:(.+)/)?source-filings/[^/]+/[0-9a-f]{64}\.json")
MEETING_PATH = re.compile(r"(?:(.+)/)?meetings/([^/]+\.md)")
PLAIN_NAME = re.compile(r"[^/\\\x00-\x1f\x7f]+\.md")
HEX64 = re.compile(r"[0-9a-f]{64}")


def git(*args, data=None) -> bytes:
    """git in the repository here with the environment as it is, so that during a commit it reads the index being
    committed (`git commit -o <paths>` names a temporary one in GIT_INDEX_FILE)."""
    done = subprocess.run(["git", *args], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode:
        raise OSError(f"git {args[0]} exited {done.returncode}: {' '.join(done.stderr.decode('utf-8', 'replace').split())[:200]}")
    return done.stdout


def index_entries() -> dict:
    """{path: blob ID} of each regular file the git index holds; a symlink or a conflicted entry is no file."""
    entries = {}
    for entry in filter(None, git("ls-files", "--stage", "-z").split(b"\0")):
        meta, path = entry.split(b"\t", 1)
        mode, oid, stage = meta.split()
        if mode in (b"100644", b"100755") and stage == b"0":
            entries[path.decode("utf-8", "surrogateescape")] = oid
    return entries


def index_bytes(entries: dict, paths) -> dict:
    """The bytes the index holds at each path, read with one `git cat-file --batch`."""
    paths = list(paths)
    out, at, held = git("cat-file", "--batch", data=b"".join(entries[p] + b"\n" for p in paths)), 0, {}
    for path in paths:
        end = out.index(b"\n", at)
        fields = out[at:end].split()
        if len(fields) != 3 or fields[1] != b"blob":
            raise ValueError("the index names an object git cannot read as a file")
        at = end + 1 + int(fields[2])
        held[path], at = out[end + 1:at], at + 1
    return held


def filing_refusal(record: str, data: bytes, entries: dict):
    """Why the record at `record`, holding `data`, is no filing of meeting files in the index, in plain words that quote
    no file; None when it is one. The importer writes a record only after every file it lists passed against the source."""
    try:
        note = parse_filing(data)
    except (ValueError, RecursionError):
        return "not a filing record's JSON object with 1 to 10000 listed files"
    account, source, files = note.get("account"), note.get("source"), note["files"]
    if not isinstance(account, str) or not account or not isinstance(source, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", source):
        return "the record needs an account and a Google document ID as its source"
    meetings = PurePosixPath(RECORD_PATH.fullmatch(record)[1] or "") / "meetings"
    if str(filing_path(meetings, account, source)) != record:
        return "the record's name is not the digest of its account and source"
    if not isinstance(note.get("snapshot"), str) or not HEX64.fullmatch(note["snapshot"]):
        return "the snapshot is not 64 lowercase hexadecimal digits"
    if note.get("coverage") != "full-v1":
        return "the coverage is not full-v1"
    if not all(PLAIN_NAME.fullmatch(name) and isinstance(digest, str) and HEX64.fullmatch(digest) for name, digest in files.items()):
        return "a listed file is not a plain .md file name with a 64-digit SHA-256"
    paths = {name: str(meetings / name) for name in sorted(files)}
    absent = [path for path in paths.values() if path not in entries]
    if absent:
        return f"{absent[0]}, which the record lists, is not in the index"
    held = index_bytes(entries, paths.values())
    for name, path in paths.items():
        if hashlib.sha256(held[path]).hexdigest() != files[name]:
            return f"{path} in the index is not the file the record lists"
        if source not in header_ids(held[path].decode("utf-8", "replace"))[1]:
            return f"the header of {path} does not name the record's document"
    return None


def staged_refusals() -> list:
    """(path, reason) for each file staged in this commit in a source-filings folder that is not a valid filing record."""
    staged = [path.decode("utf-8", "surrogateescape") for path in
              git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").split(b"\0") if path]
    staged = [path for path in staged if "source-filings" in path.split("/")[:-1]]
    entries = index_entries() if staged else {}
    held = index_bytes(entries, [path for path in staged if RECORD_PATH.fullmatch(path) and path in entries])
    refusals = []
    for path in staged:
        if path in held:
            why = filing_refusal(path, held[path], entries)
        elif re.fullmatch(r"\.filing(?:\.lock|-.*\.tmp)", PurePosixPath(path).name):
            why = "the importer's lock or temporary file is never committed; ignore .filing.lock and .filing-*.tmp"
        else:
            why = "not a filing record, a regular file named <provider>/<64 lowercase hexadecimal digits>.json"
        if why:
            refusals.append((path, why))
    return refusals


def coverage_refusal(meeting: str):
    """Why no valid filing record in the index lists this meeting file's bytes there; None when one does. Every record in
    its tree that lists the file must be valid, so a record that disagrees with the file keeps it blocked."""
    found = MEETING_PATH.fullmatch(meeting)
    if not found:
        return "not a meeting file, <folder>/meetings/<name>.md from the repository's root"
    entries = index_entries()
    if meeting not in entries:
        return "the index holds no such regular file"
    records = sorted(path for path in entries if (shape := RECORD_PATH.fullmatch(path)) and shape[1] == found[1])
    held, listing = index_bytes(entries, records), []
    for record in records:
        try:
            if found[2] in parse_filing(held[record])["files"]:
                listing.append(record)
        except (ValueError, RecursionError):
            return f"{record} is not a filing record's JSON object"
    for record in listing:
        why = filing_refusal(record, held[record], entries)  # its listed bytes are this file's bytes in the index
        if why:
            return f"{record}: {why}"
    return None if listing else "no filing record in the index lists this file"


def commit_check(covers) -> int:
    """--staged-filings (covers None) or --covers PATH: one line for each refusal, and 1 when there is any or git fails."""
    try:
        refusals = staged_refusals() if covers is None else [(covers, why) for why in [coverage_refusal(covers)] if why]
    except (OSError, ValueError, RecursionError) as exc:
        print(f"FILING-RECORD: the git index could not be read, so nothing passes: {exc}", file=sys.stderr)
        return 1
    for path, why in refusals:
        print(f"FILING-RECORD: {path}: {why}", file=sys.stdout if covers is None else sys.stderr)
    return 1 if refusals else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("meeting", nargs="?", default="standup", help="Meeting name (default: standup)")
    p.add_argument("--date", default=None, help="YYYY-MM-DD (default: today)")
    p.add_argument("--account", default=None, help="Override google_account from config")
    p.add_argument("--transcript-tab-id", help="the document's own stable tab ID, never a title match")
    p.add_argument("--document-id", metavar="ID", help="read this reviewed Google document, with no search by name and date, "
                   "after checking it against the saved header and transcript tab")
    p.add_argument("--window", nargs=2, metavar=("FROM", "THROUGH"),
                   help="list the window and recheck declared filings against their Google document contents")
    p.add_argument("--force", action="store_true", help="Replace a saved transcript (the old one is kept as .old-*.md)")
    p.add_argument("--record-filing", metavar="MANIFEST", help="register the exact saved-manifest from the reviewed filing")
    p.add_argument("--check-filing", metavar="MANIFEST", help="run the registration's checks on a saved-manifest and record nothing")
    p.add_argument("--reviewed-snapshot", metavar="SHA256", help="bind an older archive to the reviewed source snapshot")
    p.add_argument("--replace-filing", metavar="SHA256", help="expected digest of the filing being deliberately amended")
    p.add_argument("--port", type=int, default=int(os.environ.get("WORKSPACE_MCP_PORT", 8765)))
    commit = p.add_mutually_exclusive_group()
    commit.add_argument("--staged-filings", action="store_true", help="at commit time, from the git index alone: refuse any "
                        "file staged in a source-filings folder that is not a filing record valid for the meetings it lists")
    commit.add_argument("--covers", metavar="PATH", help="at commit time, from the git index alone: exit 0 only when a valid "
                        "filing record lists the bytes of this meeting file (from the repository's root)")
    args = p.parse_args(argv)
    if args.staged_filings or args.covers is not None:  # before any config or server: the index is all they read
        if {**vars(args), "staged_filings": False, "covers": None} != vars(p.parse_args([])):
            p.error("--staged-filings and --covers read the git index alone and take no other option")
        return commit_check(args.covers)
    if args.replace_filing and (not args.record_filing or not re.fullmatch("[0-9a-f]{64}", args.replace_filing)):
        p.error("--replace-filing requires --record-filing and the previous receipt's SHA-256")
    if args.check_filing and (args.record_filing or args.replace_filing):
        p.error("--check-filing records nothing, so it takes neither --record-filing nor --replace-filing")
    if args.reviewed_snapshot is not None and (not (args.record_filing or args.check_filing)
                                               or not re.fullmatch("[0-9a-f]{64}", args.reviewed_snapshot)):
        p.error("--reviewed-snapshot requires --record-filing and the reviewed source SHA-256")
    if (args.record_filing or args.check_filing) and (args.window or args.force):
        p.error("--record-filing requires a named fetch without --force")
    if args.document_id and (args.window or not re.fullmatch("[A-Za-z0-9_-]+", args.document_id)):
        p.error("--document-id takes one Google document ID for a named fetch")
    try:
        cfg = load_config(find_config())
    except (FileNotFoundError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    account = args.account or cfg["google_account"]
    mcp_url = f"http://localhost:{args.port}/mcp"
    if not server_reachable(mcp_url):
        print(f"ERROR: workspace-mcp not reachable at {mcp_url}", file=sys.stderr)
        print("       Run bash \"$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/start.sh\" or verify server status.", file=sys.stderr)
        return 1

    if args.window:
        try:
            listing = window(mcp_url, cfg, account, dt.date.fromisoformat(args.window[0]), dt.date.fromisoformat(args.window[1]))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(json.dumps({"coverage": "unknown", "reason": str(exc)}))
            return 1
        print(json.dumps(listing, indent=2))
        return 1 if listing["unsaved"] or listing["review_required"] or not listing["advance_through"] else 0

    target_date = args.date or dt.date.today().isoformat()
    start = dt.date.fromisoformat(target_date)
    out_file = Path(cfg["transcripts_repo"]) / cfg["transcripts_path"] / "meetings" / f"{slugify(args.meeting)}-{target_date}.md"
    tab_id, saved_tab = args.transcript_tab_id or cfg.get("transcript_tab_id"), None
    if args.document_id:
        file_id = args.document_id
        saved_tab, refusal = reviewed_document(out_file, file_id, args.transcript_tab_id)
        if refusal:
            print(f"ERROR: the reviewed document ID does not match what is saved: {refusal}", file=sys.stderr)
            return 1
        tab_id = args.transcript_tab_id or saved_tab or tab_id
        print(f"Reading the reviewed document {file_id} ({account}) for: {args.meeting} on {target_date}")
    else:
        pattern = resolve_pattern(cfg, args.meeting)
        query = f"{pattern} and {modified_in(start, start)}"
        print(f"Searching Drive ({account}) for: {args.meeting} on {target_date}")
        print(f"  Pattern: {pattern}")
        try:
            search = call(mcp_url, account, "search_drive_files", query=query, page_size=5)
        except ValueError as exc:
            print(f"ERROR: search failed, coverage unknown: {exc}", file=sys.stderr)
            return 1
        documents, shortcuts = candidates(search)
        aside = f" ({len(shortcuts)} shortcut(s) with a matching name set aside: {', '.join(shortcuts)})" if shortcuts else ""
        more = "nextPageToken:" in search or "incompleteSearch" in search  # one page cannot show there is only one
        if len(documents) != 1 or more:
            print(f"{'No matching doc' if not documents else 'More than one doc'} found for '{args.meeting}' on {target_date} "
                  f"in {account}'s Drive: {', '.join(documents) or 'none'}{', and the search has more' if more else ''}{aside}",
                  file=sys.stderr)
            print(f"Query tried: {query}", file=sys.stderr)
            print("The search reads names and modified dates, and it does not show what a shortcut points at. "
                  "To read one document, review it and pass --document-id ID.", file=sys.stderr)
            return 1
        file_id = documents[0]
        print(f"Found doc: {file_id}{aside}")
    selected = fetch_document(mcp_url, account, file_id, tab_id, cfg.get("transcript_tab_title"))
    if selected["status"] == "unknown":
        print(json.dumps({k: v for k, v in selected.items() if k not in ("notes", "transcript")}), file=sys.stderr)
        return 1
    if saved_tab and selected.get("transcript_tab_id") != saved_tab:
        print(f"ERROR: the saved header names transcript tab {saved_tab}, which the reviewed document does not hold",
              file=sys.stderr)
        return 1
    if selected["status"] == "no-source":
        print(f"WARNING: {selected['reason']}; the saved notes are not primary transcript evidence.", file=sys.stderr)
    human = f"{start.strftime('%A')}, {start.strftime('%B')} {start.day}, {start.year}"
    snapshot, title = source_digest(selected), f"# {args.meeting.title()} — {human}"
    try:
        filed = filed_elsewhere(out_file, account, file_id, snapshot, selected["transcript"],
                                args.record_filing or args.check_filing, args.replace_filing, args.reviewed_snapshot,
                                check_only=bool(args.check_filing), selected=selected)
        if filed is not None:
            print(json.dumps(filed))
            return 0 if filed["verification"] in ("already-filed", "checked-only") else 1
        state = saved_export(out_file, account, file_id, selected, snapshot, title) if out_file.exists() else "absent"
        if state in ("absent", "differs") or (state == "image-links" and args.force):
            save(out_file, export_text(title, account, file_id, selected, snapshot, dt.date.today()), args.force)
            state = "same"
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    audit = verify_transcripts.audit_files([out_file], source_transcript=selected["transcript"] or None)[0]
    told = {"saved": str(out_file), "verification": audit["status"]}
    if state == "image-links":  # the saved copy is evidence and stays as it is; the difference is told at every read
        told["image_links"] = images_now(selected, image_links(out_file.read_text(encoding="utf-8")))
    print(json.dumps(told))
    return 0 if audit["status"] in ("OK", "OK (no-source-transcript)") else 1


if __name__ == "__main__":
    sys.exit(main())
