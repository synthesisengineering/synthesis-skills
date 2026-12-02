# SPDX-License-Identifier: Apache-2.0
"""The tool calls a Codex code-mode script makes, each argument read from the script's own literals.

Codex runs a code-mode script (its `exec` tool) as JavaScript, and a call the script makes is recorded only as an
event once it ran: a call the send guard held leaves no event, only the script's text and its output. So the version
of a message the principal was shown is the argument in that text. This reads it as JavaScript would and guesses
nothing: an argument counts only when the script's literals settle it whole (strings, templates, numbers, true,
false, null, arrays, objects, `+` of strings, `.join` and `.trim` of literals, and names bound once to such values and
never assigned or changed again). Anything only running the script would settle (a file it reads, a function's
result, a loop's value, a parameter, a spread) gives no argument and says why. Measured on this Mac's Codex
records (2026-12-02): about a quarter of the held sends' scripts pass their argument as literals; the rest read
it from a file or build it as the script runs, and a held version of those is taken from the call that went once
approved (voice_harvest.py), never from here.
"""

from __future__ import annotations

import re

PUNCT = ("...", "=>", "===", "!==", "**=", "&&=", "||=", "??=", "==", "!=", "+=", "-=", "*=", "/=", "%=", "&&", "||",
         "??", "?.", "++", "--", "**")
ASSIGNS = {"=", "+=", "-=", "*=", "/=", "%=", "**=", "&&=", "||=", "??=", "++", "--"}
MUTATORS = {"push", "pop", "shift", "unshift", "splice", "assign", "set", "delete", "fill", "sort", "reverse", "copyWithin"}
NAME = re.compile(r"[A-Za-z_$][\w$]*")
NUMBER = re.compile(r"0[xX][0-9a-fA-F_]+|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d+)?")
SIMPLE = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v"}
BEFORE_REGEX = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw", "yield", "await"}
ENDS = {("punct", ";"), ("punct", ","), ("punct", "}"), ("punct", ")"), ("end", "")}
DECLARES = {"const", "let", "var"}
CALLED = re.compile(r"tools(?:\.([A-Za-z_$][\w$]*)|\[\s*['\"]([^'\"]+)['\"]\s*\])\s*\(")


class Unread(ValueError):
    """What the script's text alone does not settle."""


def _escape(text: str, i: int) -> tuple:
    """(what the escape whose letter is at text[i] stands for, where reading goes on), as JavaScript reads it."""
    c = text[i:i + 1]
    try:
        if c in SIMPLE:
            return SIMPLE[c], i + 1
        if c == "0" and not text[i + 1:i + 2].isdigit():
            return "\0", i + 1
        if c == "x":
            return chr(int(text[i + 1:i + 3], 16)), i + 3
        if c == "u" and text[i + 1:i + 2] == "{":
            end = text.index("}", i)
            return chr(int(text[i + 2:end], 16)), end + 1
        if c == "u":
            first = int(text[i + 1:i + 5], 16)
            if 0xD800 <= first < 0xDC00 and text[i + 5:i + 7] == "\\u":  # a surrogate pair is one character
                second = int(text[i + 7:i + 11], 16)
                if 0xDC00 <= second < 0xE000:
                    return chr(0x10000 + ((first - 0xD800) << 10) + (second - 0xDC00)), i + 11
            return chr(first), i + 5
    except ValueError:
        raise Unread("an escape that is not one") from None
    if c == "\r":  # a backslash before a line's end joins the lines
        return "", i + (2 if text[i + 1:i + 2] == "\n" else 1)
    if c in ("\n", "\u2028", "\u2029"):
        return "", i + 1
    if not c or c.isdigit():
        raise Unread("an octal escape")
    return c, i + 1


def _regex_here(out: list) -> bool:
    """Whether a slash opens a regular expression: where a value is expected, as JavaScript reads it."""
    if not out:
        return True
    kind, raw = out[-1]
    return raw in BEFORE_REGEX if kind == "name" else kind == "punct" and raw not in (")", "]", "}")


def tokens(text: str) -> list:
    """(kind, value) for each token: name, number, string, template (its parts: text and ${...} sources), regex, punct."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end < 0:
                raise Unread("a comment left open")
            i = end + 2
        elif c in "'\"":
            chars, i = [], i + 1
            while i < n and text[i] != c:
                if text[i] == "\\":
                    ch, i = _escape(text, i + 1)
                    chars.append(ch)
                elif text[i] in "\r\n":
                    raise Unread("a line break in a quoted string")
                else:
                    chars.append(text[i])
                    i += 1
            if i >= n:
                raise Unread("a string left open")
            out.append(("string", "".join(chars)))
            i += 1
        elif c == "`":
            parts, chars, i = [], [], i + 1
            while i < n and text[i] != "`":
                if text[i] == "\\":
                    ch, i = _escape(text, i + 1)
                    chars.append(ch)
                elif text.startswith("${", i):
                    parts.append(("text", "".join(chars)))
                    chars, depth, start, i = [], 1, i + 2, i + 2
                    while i < n and depth:  # the expression's own braces and strings are passed over whole
                        if text[i] in "'\"`":
                            quote, i = text[i], i + 1
                            while i < n and text[i] != quote:
                                i += 2 if text[i] == "\\" else 1
                        elif text[i] == "{":
                            depth += 1
                        elif text[i] == "}":
                            depth -= 1
                        i += 1
                    parts.append(("source", text[start:i - 1]))
                elif text[i] == "\r":  # a template reads each line end as \n
                    chars.append("\n")
                    i += 2 if text[i + 1:i + 2] == "\n" else 1
                else:
                    chars.append(text[i])
                    i += 1
            if i >= n:
                raise Unread("a template left open")
            parts.append(("text", "".join(chars)))
            out.append(("template", parts))
            i += 1
        elif c == "/" and _regex_here(out):  # a regular expression: read whole, never as quotes
            i, klass = i + 1, False
            while i < n and (klass or text[i] != "/"):
                if text[i] in "\r\n":
                    raise Unread("a regular expression left open")
                klass = (klass and text[i] != "]") or text[i] == "["
                i += 2 if text[i] == "\\" else 1
            i += 1
            while i < n and (text[i].isalnum() or text[i] == "_"):
                i += 1
            out.append(("regex", ""))
        elif c.isdigit() or (c == "." and text[i + 1:i + 2].isdigit()):
            found = NUMBER.match(text, i)
            out.append(("number", found.group(0)))
            i = found.end()
        elif NAME.match(text, i):
            found = NAME.match(text, i)
            out.append(("name", found.group(0)))
            i = found.end()
        else:
            mark = next((p for p in PUNCT if text.startswith(p, i)), c)
            out.append(("punct", mark))
            i += len(mark)
    return out


def _number(raw: str):
    raw = raw.replace("_", "")
    value = float(int(raw, 16)) if raw.lower().startswith("0x") else float(raw)
    return int(value) if value.is_integer() and abs(value) < 2 ** 53 else value


def _shown(value) -> str:
    """A value as JavaScript writes it into a string."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, (list, dict)):
        raise Unread("an array or object written into a string")
    return str(value)


class _Reader:
    """An expression of literals, read from a list of tokens at a position."""

    def __init__(self, toks: list, known: dict, at: int = 0):
        self.toks, self.known, self.at = toks, known, at

    def peek(self, ahead: int = 0) -> tuple:
        return self.toks[self.at + ahead] if self.at + ahead < len(self.toks) else ("end", "")

    def take(self, kind: str = "", value=None) -> tuple:
        tok = self.peek()
        if (kind and tok[0] != kind) or (value is not None and tok[1] != value):
            raise Unread(f"{tok[0]} where {value or kind} goes")
        self.at += 1
        return tok

    def value(self):
        left = self.term()
        while self.peek() == ("punct", "+"):
            self.take()
            right = self.term()
            numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (left, right))
            if not numbers and not (isinstance(left, str) or isinstance(right, str)):
                raise Unread("a + of values that are no strings")
            left = left + right if numbers else _shown(left) + _shown(right)
        return left

    def _name(self, raw: str):
        if raw not in self.known:
            raise Unread("a name the script does not bind to literals")
        return self.known[raw]

    def _object(self) -> dict:
        found = {}
        while self.peek() != ("punct", "}"):
            kind, key = self.take()
            if kind not in ("name", "string", "number"):
                raise Unread("an object key that is no name or string")
            if kind == "name" and self.peek() in (("punct", ","), ("punct", "}")):  # { body } is { body: body }
                found[key] = self._name(key)
            else:
                self.take("punct", ":")
                found[str(_number(key)) if kind == "number" else key] = self.value()
            if self.peek() == ("punct", ","):
                self.take()
            elif self.peek() != ("punct", "}"):
                raise Unread("an object of more than literals")
        self.take()
        return found

    def _array(self) -> list:
        found = []
        while self.peek() != ("punct", "]"):
            found.append(self.value())
            if self.peek() == ("punct", ","):
                self.take()
            elif self.peek() != ("punct", "]"):
                raise Unread("an array of more than literals")
        self.take()
        return found

    def term(self):
        kind, raw = self.take()
        if kind == "string":
            found = raw
        elif kind == "template":
            found = "".join(part if what == "text" else _shown(evaluate(part, self.known)) for what, part in raw)
        elif kind == "number":
            found = _number(raw)
        elif (kind, raw) == ("punct", "-") and self.peek()[0] == "number":
            found = -_number(self.take()[1])
        elif kind == "name" and raw in ("true", "false", "null"):
            found = {"true": True, "false": False, "null": None}[raw]
        elif kind == "name":
            found = self._name(raw)
        elif (kind, raw) == ("punct", "["):
            found = self._array()
        elif (kind, raw) == ("punct", "{"):
            found = self._object()
        elif (kind, raw) == ("punct", "("):
            found = self.value()
            self.take("punct", ")")
        else:
            raise Unread(f"a {kind} where a literal goes")
        while self.peek() == ("punct", "."):  # the methods whose result the literal alone settles
            self.take()
            method = self.take("name")[1]
            self.take("punct", "(")
            given = []
            while self.peek() != ("punct", ")"):
                given.append(self.value())
                if self.peek() == ("punct", ","):
                    self.take()
            self.take()
            if method == "join" and isinstance(found, list) and len(given) <= 1 and all(isinstance(g, str) for g in given):
                found = (given[0] if given else ",").join(_shown(v) for v in found)
            elif method == "trim" and isinstance(found, str) and not given:
                found = found.strip(" \t\n\r\v\f\u00a0\ufeff\u2028\u2029")
            else:
                raise Unread(f"a call of .{method} on a literal")
        return found


def evaluate(source: str, known: dict):
    """The value of one expression of literals, or Unread."""
    reader = _Reader(tokens(source), known)
    found = reader.value()
    if reader.peek()[0] != "end":
        raise Unread("more than one expression")
    return found


def _skip(toks: list, i: int) -> int:
    """The position past a bracketed group that opens at i."""
    pairs, depth = {"(": ")", "[": "]", "{": "}"}, 0
    opener = toks[i][1]
    for j in range(i, len(toks)):
        if toks[j] == ("punct", opener):
            depth += 1
        elif toks[j] == ("punct", pairs[opener]):
            depth -= 1
            if not depth:
                return j + 1
    return len(toks)


def _declared_item(toks: list, i: int) -> bool:
    """Whether the name at i, after a comma, is a further name of a const, let or var list: `const a = 1, b = 2`."""
    depth = 0
    for j in range(i - 1, -1, -1):
        kind, raw = toks[j]
        if kind == "punct" and raw in (")", "]", "}"):
            depth += 1
        elif kind == "punct" and raw in ("(", "[", "{"):
            depth -= 1
            if depth < 0:
                return False
        elif depth == 0 and (kind == "name" and raw in DECLARES or (kind, raw) == ("punct", ";")):
            return raw in DECLARES
    return False


def _parameters(toks: list, i: int) -> list:
    """The names an arrow function at i takes: the one name before it, or those of the group that closes before it."""
    if i and toks[i - 1][0] == "name":
        return [toks[i - 1][1]]
    depth, j = 0, i - 1
    while j >= 0:
        depth += toks[j] == ("punct", ")")
        depth -= toks[j] == ("punct", "(")
        if not depth:
            break
        j -= 1
    return [raw for kind, raw in toks[max(j, 0):i] if kind == "name"]


def _bindings(toks: list) -> tuple:
    """(how many times each name is bound anywhere: declared, destructured, a parameter, a loop's or a catch's
    variable; the names assigned to, counted up or down, or changed in a part after they are bound)."""
    bound, changed = {}, set()

    def bind(name: str) -> None:
        bound[name] = bound.get(name, 0) + 1
    for i, (kind, raw) in enumerate(toks):
        prev = toks[i - 1] if i else ("end", "")
        nxt = toks[i + 1] if i + 1 < len(toks) else ("end", "")
        if kind == "name" and (raw in ("function", "catch") or raw in DECLARES and nxt in (("punct", "{"), ("punct", "["))):
            start = i + 1 + (raw == "function" and nxt[0] == "name")  # a function's parameters, a catch's, a destructuring
            if start < len(toks) and toks[start][0] == "punct" and toks[start][1] in ("(", "[", "{"):
                for name in (t[1] for t in toks[start:_skip(toks, start)] if t[0] == "name"):
                    bind(name)
        elif (kind, raw) == ("punct", "=>"):
            for name in _parameters(toks, i):
                bind(name)
        if kind != "name" or raw in DECLARES or prev in (("punct", "."), ("punct", "?.")):
            continue
        if prev[0] == "name" and prev[1] in DECLARES:  # const x, for (const x of ...)
            bind(raw)
            continue
        j = i + 1  # past each part named after it: .x, ?.x and [ ... ]
        while j < len(toks) and toks[j] in (("punct", "."), ("punct", "?."), ("punct", "[")):
            if toks[j] == ("punct", "["):
                j = _skip(toks, j)
                continue
            if toks[j + 1:j + 2] and toks[j + 1][0] == "name" and toks[j + 1][1] in MUTATORS and toks[j + 2:j + 3] == [("punct", "(")]:
                changed.add(raw)
            j += 2
        assigned = j < len(toks) and toks[j][0] == "punct" and toks[j][1] in ASSIGNS
        if assigned and j == i + 1 and toks[j] == ("punct", "=") and prev == ("punct", ",") and _declared_item(toks, i):
            bind(raw)
        elif assigned or prev in (("punct", "++"), ("punct", "--")):
            changed.add(raw)
    return bound, changed


def calls(script: str, wanted) -> list:
    """(tool, its argument or None, why it could not be read) for each `tools.<name>(...)` or `tools["<name>"](...)` call
    whose name `wanted` accepts, in the script's order. Never raises: a script whose text cannot be read gives each such
    call it names with no argument and the reason, and an argument nested past what the reader follows gives its call
    none."""
    try:
        return _calls(script, wanted)
    except Exception as exc:  # noqa: BLE001  any script at all: what is not read is named, never raised
        names = [m.group(1) or m.group(2) for m in CALLED.finditer(script)]
        return [(name, None, f"the script's text cannot be read: {exc if isinstance(exc, Unread) else type(exc).__name__}")
                for name in names if wanted(name)]


UNREAD = (Unread, ValueError, IndexError, TypeError, RecursionError)  # what a value the reader cannot settle raises


def _calls(script: str, wanted) -> list:
    toks = tokens(script)
    bound, changed = _bindings(toks)
    known, found = {}, []
    for i, (kind, raw) in enumerate(toks):
        if kind == "name" and raw in DECLARES:
            j = i + 1
            while j + 1 < len(toks) and toks[j][0] == "name" and toks[j + 1] == ("punct", "="):  # const a = 1, b = 2
                name, reader = toks[j][1], _Reader(toks, known, j + 2)
                try:
                    value = reader.value()
                    if reader.peek() in ENDS and bound.get(name) == 1 and name not in changed:
                        known[name] = value
                except UNREAD:
                    pass
                j = reader.at
                if toks[j:j + 1] != [("punct", ",")]:
                    break
                j += 1
        if (kind, raw) != ("name", "tools") or i + 3 >= len(toks):
            continue
        if toks[i + 1] == ("punct", ".") and toks[i + 2][0] == "name" and toks[i + 3] == ("punct", "("):
            tool, start = toks[i + 2][1], i + 4
        elif toks[i + 1] == ("punct", "[") and toks[i + 2][0] == "string" and toks[i + 3:i + 5] == [("punct", "]"), ("punct", "(")]:
            tool, start = toks[i + 2][1], i + 5
        else:
            continue
        if not wanted(tool):
            continue
        reader = _Reader(toks, known, start)
        try:
            value = reader.value()
            if reader.peek() != ("punct", ")"):
                raise Unread("more than one argument")
            if not isinstance(value, dict):
                raise Unread("an argument that is no object")
            found.append((tool, value, ""))
        except RecursionError:
            found.append((tool, None, "an argument nested deeper than the reader follows"))
        except UNREAD as exc:
            found.append((tool, None, str(exc) or "an argument that is no literal"))
    return found
