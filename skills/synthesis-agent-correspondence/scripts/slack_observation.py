"""Read a private capture of Slack Web API responses. Nothing here calls Slack.

The authenticated transport must capture auth.test, the allocation responses, each conversations.history
or conversations.replies request/response, files.info request/response pairs, and the corresponding
private downloads. It owns their provenance. A successful comparison never grants permission to send.
"""

import base64
import hashlib
import re
from decimal import Decimal


def _ok(response):
    if not isinstance(response, dict) or response.get("ok") is not True:
        raise ValueError("unsuccessful Slack response")
    return response


def _text(row, key):
    value = row[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(key)
    return value


def _timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,6})?", value):
        raise ValueError("Slack timestamp")
    return Decimal(value)


def _file_readbacks(captures, allocated, actor):
    files = {}
    created = {}
    for call in captures:
        info = _ok(call["response"])["file"]
        file_id = _text(info, "id")
        if file_id != _text(call["request"], "file") or file_id not in allocated or file_id in files:
            raise ValueError("file readback identity")
        if _text(info, "user") != actor or info.get("mode") != "hosted" or info.get("is_external") is not False:
            raise ValueError("file owner or type")
        download = call["download"]
        # Slack's redirected CDN URL is not the identity. Bind the original request to the file response.
        url = _text(download, "url")
        if download.get("status") != 200 or not url.startswith("https://") or url not in (info.get("url_private_download"), info.get("url_private")):
            raise ValueError("file download source")
        encoded = download["content_base64"]
        if not isinstance(encoded, str):
            raise ValueError("file download bytes")
        content = base64.b64decode(encoded, validate=True)
        if type(info["size"]) is not int or len(content) != info["size"]:
            raise ValueError("incomplete file download")
        files[file_id] = {"id": file_id, "name": _text(info, "name"), "title": _text(info, "title"),
                          "size": len(content), "sha256": hashlib.sha256(content).hexdigest(), "content_base64": encoded}
        created[file_id] = info.get("created")
    if set(files) != set(allocated):
        raise ValueError("missing file readback")
    return files, created


def _body(message):
    text = message["text"]
    if (not isinstance(text, str) or message.get("attachments") or message.get("subtype") not in (None, "file_share")
            or message.get("reply_broadcast") or message.get("hidden")):
        raise ValueError("unsupported Slack message")
    if not message.get("blocks"):
        return text
    # Slack can return its own rendering alongside text. Only accept a rendering whose entire content agrees.
    blocks = message["blocks"]
    if len(blocks) != 1 or blocks[0]["type"] != "rich_text" or set(blocks[0]) - {"type", "block_id", "elements"}:
        raise ValueError("unverified message blocks")
    sections = []
    for section in blocks[0]["elements"]:
        if section["type"] != "rich_text_section" or set(section) != {"type", "elements"}:
            raise ValueError("unverified message section")
        spans = []
        for span in section["elements"]:
            if span["type"] == "text" and set(span) == {"type", "text"}:
                spans.append(span["text"])
            elif span["type"] == "link" and not set(span) - {"type", "url", "text"}:
                url = _text(span, "url")
                spans.append("<" + url + ("|" + span["text"] if "text" in span else "") + ">")
            else:
                raise ValueError("unverified message formatting")
        sections.append("".join(spans))
    if "\n".join(sections) != text:
        raise ValueError("Slack text and rendered blocks differ")
    return text


def _posts(pages, channel, thread, known_ts, allocated, created):
    if not isinstance(pages, list) or not pages:
        raise ValueError("missing conversation read")
    method = "conversations.replies" if thread else "conversations.history"
    seen_cursors, matches = set(), {}
    cursor, scope = "", None
    for call in pages:
        request, response = call["request"], _ok(call["response"])
        if call["method"] != method or request.get("channel") != channel or request.get("ts", "") != thread:
            raise ValueError("wrong conversation read")
        if set(request) - {"channel", "ts", "cursor", "limit", "oldest", "latest", "inclusive", "include_all_metadata"}:
            raise ValueError("unverified conversation filter")
        if cursor in seen_cursors or cursor is None or request.get("cursor", "") != cursor:
            raise ValueError("broken conversation pagination")
        seen_cursors.add(cursor)
        args = {k: v for k, v in request.items() if k != "cursor"}
        if scope is not None and args != scope:
            raise ValueError("conversation scope changed")
        scope = args
        if not known_ts:
            if request.get("latest") or response.get("is_limited"):
                raise ValueError("incomplete conversation window")
            if request.get("oldest"):
                if not all(type(t) is int and t >= 0 for t in created.values()):
                    raise ValueError("unknown file creation time")
                lower, earliest = _timestamp(request["oldest"]), min(created.values())
                if lower > earliest or (lower == earliest and request.get("inclusive") is not True):
                    raise ValueError("search starts after file creation")
        messages = response["messages"]
        if not isinstance(messages, list):
            raise ValueError("missing conversation messages")
        for message in messages:
            ts = _text(message, "ts")
            _timestamp(ts)
            parent = message.get("thread_ts", "")
            if ts == thread:
                continue
            if ("" if parent == ts else parent) != thread:
                if thread:
                    raise ValueError("reply is missing its requested parent")
                continue
            refs = message.get("files", [])
            if not isinstance(refs, list) or (not refs and message.get("subtype") == "file_share"):
                raise ValueError("incomplete file share")
            ids = [_text(f, "id") for f in refs]
            correlated = ts == known_ts if known_ts else not allocated.isdisjoint(ids)
            if correlated:
                if ts in matches or message.get("type") != "message" or message.get("channel", channel) != channel:
                    raise ValueError("ambiguous conversation message")
                matches[ts] = (message, ids)
        metadata = response.get("response_metadata", {})
        cursor = metadata.get("next_cursor", "")
        if not isinstance(cursor, str):
            raise ValueError("invalid next cursor")
        if not cursor:
            if not known_ts and (response.get("has_more", False) is not False or
                                 ("next_cursor" not in metadata and response.get("has_more") is not False)):
                raise ValueError("unverified final page")
            cursor = None
    if not known_ts and cursor is not None:
        raise ValueError("missing conversation page")
    return matches


def _staged(attempt, capture, actor, team):
    """Check one accepted byte upload and the exact unsent share prepared by its transport."""
    if attempt.get("phase") != "before-dispatch" or attempt.get("ts") is not None:
        return {"service": "slack", "phase": "unconfirmed"}
    if set(capture) != {"phase", "auth", "allocation", "upload", "prepared_completion"}:
        raise ValueError("incomplete or ambiguous pre-share capture")
    allocation, upload, share = capture["allocation"], capture["upload"], capture["prepared_completion"]
    request, receipt = allocation["request"], _ok(allocation["response"])
    share_fields = {"file_id", "title", "channel_id", "thread_ts", "initial_comment"}
    if set(request) != {"filename", "content_length"} or set(share) - share_fields:
        raise ValueError("unsupported file or share fields")
    if set(receipt) != {"ok", "file_id", "upload_url_sha256"} or set(upload) != {"url_sha256", "status", "content_base64"}:
        raise ValueError("supply the upload evidence with signed URLs removed")
    file_id = _text(receipt, "file_id")
    if attempt.get("allocated_file_ids") != [file_id] or _text(share, "file_id") != file_id:
        raise ValueError("prepared share uses a different allocation")
    # Both digests are captured by the transport at the respective calls. The signed URL stays out of the record.
    destination = _text(receipt, "upload_url_sha256")
    if (not re.fullmatch("[0-9a-f]{64}", destination) or destination != _text(upload, "url_sha256")
            or type(upload.get("status")) is not int or upload["status"] != 200):
        raise ValueError("upload did not succeed at the allocated URL")
    encoded = _text(upload, "content_base64")
    body = base64.b64decode(encoded, validate=True)
    size = request["content_length"]
    if type(size) is not int or size <= 0 or size != len(body):
        raise ValueError("uploaded bytes differ from the allocation length")
    name = _text(request, "filename")
    item = {"id": file_id, "name": name, "title": share.get("title", name), "size": size,
            "sha256": hashlib.sha256(body).hexdigest(), "content_base64": encoded}
    return {"service": "slack", "phase": "staged", "team": team, "actor": actor,
            "channel": _text(share, "channel_id"), "thread_ts": share.get("thread_ts", ""),
            "text": share.get("initial_comment", ""), "files": [item]}


def observe(review, attempt, capture):
    """Build a staged or delivered observation from the authenticated transport's private capture."""
    auth = _ok(capture["auth"])
    actor, team = _text(auth, "user_id"), _text(auth, "team_id")
    if capture.get("phase") == "staged":
        return _staged(attempt, capture, actor, team)
    if capture.get("phase", "delivered") != "delivered":
        raise ValueError("unknown provider observation phase")
    slots = [_text(_ok(result), "file_id") for result in capture["allocations"]]
    if not slots or len(set(slots)) != len(slots) or slots != attempt["allocated_file_ids"]:
        raise ValueError("allocation receipt differs")
    channel, thread = _text(review, "channel"), review["thread_ts"]
    if thread:
        _timestamp(thread)
    known_ts = attempt.get("ts")
    if known_ts:
        _timestamp(known_ts)
    files, created = _file_readbacks(capture["files"], slots, actor)
    matches = _posts(capture["pages"], channel, thread, known_ts, set(slots), created)
    if len(matches) != 1:
        return {"service": "slack", "phase": "unconfirmed"}
    ts, (message, ids) = next(iter(matches.items()))
    if ids != slots or message.get("user") != actor or message.get("team", team) != team:
        return {"service": "slack", "phase": "unconfirmed"}
    for posted in message["files"]:
        if any(key in posted and posted[key] != files[posted["id"]][key] for key in ("name", "title", "size")):
            raise ValueError("posted file and file readback differ")
    result = {"service": "slack", "phase": "delivered", "team": team, "actor": actor, "channel": channel,
              "thread_ts": thread, "ts": ts, "text": _body(message), "files": [files[f] for f in ids]}
    if not known_ts:
        result.update(matching_post_ids=[ts], search_complete=True)
    return result
