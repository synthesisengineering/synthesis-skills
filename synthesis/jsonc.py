"""Change one entry of a settings file that is someone else's, and leave every other byte as it was: their spacing, their comments,
their trailing commas. Setup writes synthesis's entries so in OpenCode's opencode.json and in Antigravity's hooks.json and
plugins.json. Each change is read back before it is returned: a file that would not then hold exactly what was meant is refused."""

from __future__ import annotations

import json
import re

WORD = r'"(?:\\.|[^"\\])*"'


def _plain(text: str) -> str:
    """The text as JSON's own reader takes it: each comment and trailing comma is turned into spaces, so every place in it stays."""
    def blank(found):
        return found[0] if found[0][0] == '"' else re.sub(r"[^\n]", " ", found[0])
    return re.sub(WORD + r"|,(?=\s*[}\]])", blank, re.sub(WORD + r"|//[^\n]*|/\*.*?\*/", blank, text, flags=re.S))


def read(text: str) -> dict:
    """What the file holds, {} for a blank one. ValueError, in words for the person, where that is no JSON object."""
    try:
        whole = json.loads(_plain(text)) if text.strip() else {}
    except (ValueError, RecursionError):
        whole = None
    if not isinstance(whole, dict):
        raise ValueError("the file holds no JSON object")
    return whole


def put(text: str, name: str, value) -> str:
    """The file with this value under `name`, and unchanged where it is there."""
    whole = read(text)
    if whole.get(name) == value:
        return text
    text = take(text, name) if text.strip() else "{}\n"
    return _meant(_insert(text, _plain(text).index("{"), value, name), {**whole, name: value})


def take(text: str, name: str) -> str:
    """The file with nothing under `name`."""
    whole = read(text)
    while name in read(text):
        at = _plain(text).index("{")
        text = _cut(text, at, next(i for i, part in enumerate(_parts(text, at)) if part[0] == name))
    return _meant(text, {key: value for key, value in whole.items() if key != name})


def add(text: str, name: str, items: list) -> str:
    """The file with each of these in its list `name`: one that is missing goes to the list's end."""
    there = _list(text, name)
    for item in [item for item in items if item not in there]:
        text = put(text, name, []) if name not in read(text) else text
        text = _insert(text, _opens(text, name), item, flat=True)
    return _meant(text, {**read(text), name: there + [item for item in items if item not in there]})


def drop(text: str, name: str, ours) -> str:
    """The file with each item that `ours` picks out of its list `name`, and with no such list where nothing else was in it."""
    there = _list(text, name)
    left = [item for item in there if not ours(item)]
    if not left and there:
        return take(text, name)
    for at in reversed([i for i, item in enumerate(there) if ours(item)]):
        text = _cut(text, _opens(text, name), at)
    return _meant(text, {**read(text), **({name: left} if there else {})})


def _meant(text: str, whole: dict) -> str:
    if read(text) != whole:
        raise ValueError("the file is written in a way that setup does not change")
    return text


def _list(text: str, name: str) -> list:
    found = read(text).get(name, [])
    if not isinstance(found, list):
        raise ValueError(f"its `{name}` is no list")
    return found


def _opens(text: str, name: str) -> int:
    """Where the value of the file's member `name` begins: the last of that name, which is the one JSON's readers take."""
    return [part[2] for part in _parts(text, _plain(text).index("{")) if part[0] == name][-1]


def _parts(text: str, at: int) -> list:
    """(its name, where it starts, where its value starts, where it ends) of each member of the object, or item of the list, that
    opens at `at`. An item has no name."""
    plain, decode, space, parts, end = _plain(text), json.JSONDecoder().raw_decode, re.compile(r"[\s,:]*"), [], at + 1
    while True:
        start = value = space.match(plain, end).end()
        name = None
        if plain[start] in "}]":
            return parts
        if plain[at] == "{":
            name, end = decode(plain, start)
            value = space.match(plain, end).end()
        end = decode(plain, value)[1]
        parts.append((name, start, value, end))


def _margin(text: str, at: int) -> str:
    """The line break and the indentation of the line that `at` is on."""
    line = text[text.rfind("\n", 0, at) + 1:at]
    return ("\r\n" if "\r\n" in text else "\n") + line[:len(line) - len(line.lstrip(" \t"))]


def _insert(text: str, at: int, value, name: str = "", flat: bool = False) -> str:
    """The text with one more member, or item, at the end of what opens at `at`, spaced as its last one is."""
    parts, unit = _parts(text, at), re.search(r"\n([ \t]+)", text)
    unit = unit[1] if unit else "  "
    before = text[:parts[-1][1]] if parts else ""
    space = before[len(before.rstrip()):] if parts else _margin(text, at) + unit
    ours = json.dumps(value, ensure_ascii=False, indent=None if flat or "\n" not in space else unit)
    ours = (json.dumps(name) + ": ") * bool(name) + ours.replace("\n", ("\r\n" if "\r\n" in text else "\n") + space.rpartition("\n")[2])
    if parts:
        return text[:parts[-1][3]] + "," + (space or " ") + ours + text[parts[-1][3]:]
    return text[:at + 1] + space + ours + _margin(text, at) + text[at + 1:]


def _cut(text: str, at: int, which: int) -> str:
    """The text without one member, or item, of what opens at `at`: what `_insert` put there, and the comma before it."""
    parts = _parts(text, at)
    start, end = parts[which][1], parts[which][3]
    if which:
        begins = parts[which - 1][3]
        comma = _plain(text).index(",", begins)
        return text[:begins] + (text[begins:comma] + text[comma + 1:start]).rstrip() + text[end:]  # a comment between the two stays
    if parts[1:]:
        return text[:start] + text[parts[1][1]:]
    return text[:at + 1] + text[end + len(_margin(text, at)) * text.startswith(_margin(text, at), end):]
