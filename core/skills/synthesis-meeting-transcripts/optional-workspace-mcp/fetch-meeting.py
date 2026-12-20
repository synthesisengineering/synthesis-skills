#!/usr/bin/env python3
"""Fetch an AI-generated meeting transcript (Gemini notes + full word-for-word transcript)
from Google Drive via a self-hosted workspace-mcp server, and save to the project's local
transcript archive. Standard library only.

Cross-platform: macOS, Linux, Windows.

Usage:
  fetch-meeting.py [MEETING-NAME] [--date YYYY-MM-DD] [--account EMAIL]
  fetch-meeting.py --window FROM THROUGH        # which docs in the window are saved, and how far the watermark may move

Examples:
  fetch-meeting.py                      # today's standup (default)
  fetch-meeting.py standup              # today's standup
  fetch-meeting.py standup --date 2026-04-21
  fetch-meeting.py "PDE Leadership"     # uses generic_pattern from config
  fetch-meeting.py standup --account me@work.example.com   # override account
  fetch-meeting.py --window 2026-10-01 2026-10-05

Config: reads .agents/meeting-transcripts.yaml starting from CWD and walking up.
Falls back to .claude/meeting-transcripts.yaml for existing projects.

The transcript is chosen by the document's own tab ID (`--transcript-tab-id`, or config
`transcript_tab_id`), else by a tab title (config `transcript_tab_title`, default "Transcript")
that exactly one tab in a complete tab list carries. A tool error is "unknown", never "no
transcript". Exit 0 saved and verified; 1 not found, unknown or incomplete; 2 bad usage.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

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


def filed_headers(meetings: Path):
    """Yield the active records, their source lines and every Google document they name."""
    for path in sorted(meetings.glob("*.md")) if meetings.is_dir() else []:
        if re.search(r"\.old-\d{14}\.md$", path.name):
            continue  # a retained export is not the active meeting record
        with path.open(encoding="utf-8", errors="replace") as stream:
            header = stream.read(4000)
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
        yield path, lines, ids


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


def read_filing(path):
    try:
        data = verify_transcripts.read_exact(path)
    except FileNotFoundError:
        return None, None
    note = json.loads(data)
    if not isinstance(note, dict) or not isinstance(note.get("files"), dict) or not 0 < len(note["files"]) <= 10000:
        raise ValueError("unreadable Google filing record; restore its reviewed copy")
    return note, hashlib.sha256(data).hexdigest()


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


def filed_elsewhere(target, account, file_id, snapshot, source, manifest, replaces, reviewed_snapshot=None, check_only=False):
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
    sections = {}
    if manifest:
        # A row for reviewed sections names this fetch by the digest in its source snapshot line.
        expected, ranges = verify_transcripts.saved_file_hashes(manifest, sections=sections, source_sha256=snapshot)
        if set(expected) != set(paths):
            return dict(report, reason="reviewed file list differs from the current meeting set")
        if reviewed_snapshot is not None and reviewed_snapshot != snapshot:
            return dict(report, reason="source differs from the reviewed snapshot")
        archived = reviewed_snapshot is not None
    else:
        if prior is None:
            return dict(report, reason="no reviewed filing record")
        if prior.get("coverage") != "full-v1":
            return dict(report, reason="verify all source lines before renewing this earlier filing")
        if prior.get("source") != file_id or prior.get("account") != account or prior.get("snapshot") != snapshot:
            return dict(report, reason="source differs from the reviewed filing")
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
            return dict(report, reason="conflicting source snapshot in a meeting header")
        if not stamps and not archived:
            return dict(report, reason="a meeting lacks the current source snapshot")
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
                "source_ranges": {Path(p).name: r for p, r in ranges.items()},
                "files": {Path(p).name: digest for p, digest in expected.items()}}
        reviewed = {Path(p).name: dict(primary_sections=found[0][0], **(
            {"introduction_sha256": found[0][1]} if found[0][1] else {})) for p, found in sections.items() if found[0]}
        if reviewed:
            note["sections"] = reviewed
        if archived:
            note["archived_snapshot"] = True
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


def matches_export(path, account, file_id, selected, snapshot, title=None):
    """Reproduce an ordinary export with its original fetch date. Never rewrite that date just to repeat a read."""
    text = verify_transcripts.read_exact(path).decode("utf-8")
    header = text.partition("\n\n---\n\n")[0]
    try:
        fetched = dt.date.fromisoformat(header.rpartition(" — ")[2])
    except ValueError:
        return False
    heading = title or header.partition("\n")[0]
    expected = export_text(heading, account, file_id, selected, snapshot, fetched)
    return heading.startswith("# ") and text == verify_transcripts.redact_image_keys(expected)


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
        current = (note.get("snapshot") == digest if note is not None else
                   matches_export(path, account, doc_id, selected, digest))
        item["source_check"] = "verified" if current else "changed"
        return current

    saved = saved_ids(Path(cfg["transcripts_repo"]) / cfg["transcripts_path"] / "meetings", account, docs, recheck=recheck)
    for doc_id, item in docs.items():
        item["saved"] = saved.get(doc_id)
        if item["saved"]:
            item.setdefault("source_check", "local-only")
        elif item.get("source_check") == "verified":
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
            "review_required": review, "undeclared": [d for d in listed if d["pattern"] not in patterns],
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


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("meeting", nargs="?", default="standup", help="Meeting name (default: standup)")
    p.add_argument("--date", default=None, help="YYYY-MM-DD (default: today)")
    p.add_argument("--account", default=None, help="Override google_account from config")
    p.add_argument("--transcript-tab-id", help="the document's own stable tab ID, never a title match")
    p.add_argument("--window", nargs=2, metavar=("FROM", "THROUGH"),
                   help="list the window and recheck declared filings against their Google document contents")
    p.add_argument("--force", action="store_true", help="Replace a saved transcript (the old one is kept as .old-*.md)")
    p.add_argument("--record-filing", metavar="MANIFEST", help="register the exact saved-manifest from the reviewed filing")
    p.add_argument("--check-filing", metavar="MANIFEST", help="run the registration's checks on a saved-manifest and record nothing")
    p.add_argument("--reviewed-snapshot", metavar="SHA256", help="bind an older archive to the reviewed source snapshot")
    p.add_argument("--replace-filing", metavar="SHA256", help="expected digest of the filing being deliberately amended")
    p.add_argument("--port", type=int, default=int(os.environ.get("WORKSPACE_MCP_PORT", 8765)))
    args = p.parse_args(argv)
    if args.replace_filing and (not args.record_filing or not re.fullmatch("[0-9a-f]{64}", args.replace_filing)):
        p.error("--replace-filing requires --record-filing and the previous receipt's SHA-256")
    if args.check_filing and (args.record_filing or args.replace_filing):
        p.error("--check-filing records nothing, so it takes neither --record-filing nor --replace-filing")
    if args.reviewed_snapshot is not None and (not (args.record_filing or args.check_filing)
                                               or not re.fullmatch("[0-9a-f]{64}", args.reviewed_snapshot)):
        p.error("--reviewed-snapshot requires --record-filing and the reviewed source SHA-256")
    if (args.record_filing or args.check_filing) and (args.window or args.force):
        p.error("--record-filing requires a named fetch without --force")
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
    pattern = resolve_pattern(cfg, args.meeting)
    query = f"{pattern} and {modified_in(start, start)}"
    print(f"Searching Drive ({account}) for: {args.meeting} on {target_date}")
    print(f"  Pattern: {pattern}")
    try:
        search = call(mcp_url, account, "search_drive_files", query=query, page_size=5)
    except ValueError as exc:
        print(f"ERROR: search failed, coverage unknown: {exc}", file=sys.stderr)
        return 1
    ids = sorted(set(re.findall(r"ID:\s*([A-Za-z0-9_-]+)", search)))
    if len(ids) != 1:
        print(f"{'No matching doc' if not ids else 'More than one doc'} found for '{args.meeting}' on {target_date} "
              f"in {account}'s Drive: {', '.join(ids) or 'none'}", file=sys.stderr)
        print(f"Query tried: {query}", file=sys.stderr)
        return 1
    file_id = ids[0]
    print(f"Found doc: {file_id}")
    selected = fetch_document(mcp_url, account, file_id, args.transcript_tab_id or cfg.get("transcript_tab_id"),
                              cfg.get("transcript_tab_title"))
    if selected["status"] == "unknown":
        print(json.dumps({k: v for k, v in selected.items() if k not in ("notes", "transcript")}), file=sys.stderr)
        return 1
    if selected["status"] == "no-source":
        print(f"WARNING: {selected['reason']}; the saved notes are not primary transcript evidence.", file=sys.stderr)
    human = f"{start.strftime('%A')}, {start.strftime('%B')} {start.day}, {start.year}"
    snapshot, title = source_digest(selected), f"# {args.meeting.title()} — {human}"
    out_file = Path(cfg["transcripts_repo"]) / cfg["transcripts_path"] / "meetings" / f"{slugify(args.meeting)}-{target_date}.md"
    try:
        filed = filed_elsewhere(out_file, account, file_id, snapshot, selected["transcript"],
                                args.record_filing or args.check_filing, args.replace_filing, args.reviewed_snapshot,
                                check_only=bool(args.check_filing))
        if filed is not None:
            print(json.dumps(filed))
            return 0 if filed["verification"] in ("already-filed", "checked-only") else 1
        if not out_file.exists() or not matches_export(out_file, account, file_id, selected, snapshot, title):
            save(out_file, export_text(title, account, file_id, selected, snapshot, dt.date.today()), args.force)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    audit = verify_transcripts.audit_files([out_file], source_transcript=selected["transcript"] or None)[0]
    print(json.dumps({"saved": str(out_file), "verification": audit["status"]}))
    return 0 if audit["status"] in ("OK", "OK (no-source-transcript)") else 1


if __name__ == "__main__":
    sys.exit(main())
