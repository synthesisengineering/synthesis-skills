"""Read shell filename patterns as data. No part of a pattern is evaluated by a shell."""
from __future__ import annotations

import os
import re
import time


class Unresolved(ValueError):
    """The shell may select names that cannot be enumerated within the guard's limits."""


class Selected(str):
    """A decoded filename whose wildcard characters are literal data."""


class LiteralTilde(str):
    """A word whose first tilde was quoted, so it does not denote a directory expansion."""


def has_wildcard(text):
    return "*" in text or "?" in text or "[" in text


def selected(text):
    return Selected(text) if has_wildcard(text) else text


def derived(source, text):
    """Keep a selected filename concrete when a caller extracts or substitutes part of it."""
    return selected(text) if isinstance(source, Selected) else text


class Reading(str):
    """One shell interpretation of the original command, keeping its exact characters."""

    def __new__(cls, text, literal=False):
        value = super().__new__(cls, text)
        value.literal = literal
        return value

    def __eq__(self, other):
        return type(other) is type(self) and str.__eq__(self, other) and self.literal == other.literal

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        # Several consumers deduplicate readings by key. Each shell interpretation must survive.
        return hash((type(self), str.__hash__(self), self.literal))


class Word(str):
    """The decoded word and its per-character quoting. Any Unicode character remains ordinary data."""

    def __new__(cls, chars, unsupported=False, scripts=()):
        value = super().__new__(cls, "".join(c for c, quoted in chars))
        value.chars = tuple(chars)
        value.unsupported = unsupported
        value.scripts = tuple(scripts)
        return value


class BasicWord(Word):
    """An ordinary wildcard expression with literal punctuation in some of its segments."""


def basic_reading(text, chars):
    """How ordinary shell wildcards read a word when extended operators are literal."""
    if not any(quoted and c in "*?[" for c, quoted in chars):
        return text
    if not any(not quoted and c in "*?[" for c, quoted in chars):
        return selected(text)
    return BasicWord([(c, quoted or c in "()|<>~#^") for c, quoted in chars])


def decoded(parts, text):
    """Retain the quote information that affects ordinary wildcard matching after shell decoding."""
    if not any(isinstance(part, Selected) for part in parts):
        return text
    if not any(has_wildcard(part) for part in parts if not isinstance(part, Selected)):
        return selected(text)
    if len(text) != sum(map(len, parts)):
        return text  # brace expansion changed the word; its normal shell readings still apply
    if len(text) > 4096:
        return BasicWord([(c, True) for c in text[:4096]], unsupported=True)
    quoting = (isinstance(part, Selected) for part in parts for _ in part)
    return basic_reading(text, tuple(zip(text, quoting)))


class _Characters(list):
    """Keep enough decoded characters to inspect a path, even when a shell word is much longer."""

    overflow = False

    def append(self, value):
        if len(self) < 4096:
            super().append(value)
        else:
            self.overflow = True

    def take(self, text, start, end, quoted):
        stop = min(end, start + 4096 - len(self))
        self.extend((text[k], quoted) for k in range(start, stop))
        self.overflow |= stop < end


def possible(text):
    # Ordinary *, ? and bracket globs already reach the file checks. Explicit bracket selections
    # are also read in argument position, where the shell can hand an interpreter the matched files.
    return ("(" in text or "[" in text or ("<" in text and "-" in text) or "***" in text
            or "^" in text or bool(re.search(r"[\w)?*\]](?:#|~[^/\s])", text)))


def number_end(text, i):
    end = i + 1
    while end < len(text) and "0" <= text[end] <= "9":
        end += 1
    if end >= len(text) or text[end] != "-":
        return i
    end += 1
    while end < len(text) and "0" <= text[end] <= "9":
        end += 1
    return end + 1 if end < len(text) and text[end] == ">" else i


def _bracket_end(text, i):
    """A bracket class can itself contain a closing bracket and nested POSIX class names."""
    j = i + 1
    if text[j:j + 1] in ("!", "^"):
        j += 1
    if text[j:j + 1] == "]":
        j += 1
    quote = ""
    # Only bounded components can be matched. Limit lookahead when a word has unmatched '['.
    limit = min(len(text), i + 1024)
    while j < limit:
        if quote and text[j] == quote:
            quote = ""
            j += 1
        elif quote:
            j += 2 if quote == '"' and text[j] == "\\" else 1
        elif text[j] in "'\"":
            quote, j = text[j], j + 1
        elif text.startswith(("[:", "[.", "[="), j):
            end = text.find(text[j + 1] + "]", j + 2, limit)
            if end < 0:
                break
            j = end + 2
        elif text[j] == "]":
            return j + 1
        elif text[j] == "\\":
            j += 2
        else:
            if text[j] in " \t\r\n/":
                break
            j += 1
    return -1 if j >= limit and limit < len(text) else i


# What a variable gives, written with a pattern or an index of its own (`${path##*/}`, `${names[0]}`): no file's name.
EXPANSION = r"\$\{(?:\([@fkvou]+\))?[\w#!@*][^{}()<>|;&$`'\"\\\s]*\}"  # with zsh's flags that split, list or sort a
# value; its others may run the value (`e`), name another variable (`P`) or make the value a pattern (`~`)


def _brace_words(chars, room=64):
    """The words a word's braces make before a shell looks for files, in its order, each character keeping its quoting.
    Braces with neither a list nor a range in them are text (git's `HEAD^{commit}`: most words held as a file pattern in
    two weeks of December 2026). No words when a range, a brace left open or more than `room` keep them from being told."""
    at = 0
    while True:
        start = next((i for i in range(at, len(chars)) if chars[i] in (("{", False), ("}", False))), None)
        if start is None:
            return [chars]
        depth, cuts, end = 0, [start], start
        for end in range(start, len(chars)):
            depth += (chars[end] == ("{", False)) - (chars[end] == ("}", False))
            cuts += [end] if depth == 1 and chars[end] == (",", False) else []
            if not 0 < depth <= 24:
                break
        if depth or len(cuts) > room or (len(cuts) == 1 and ".." in "".join(c for c, _ in chars[start:end])):
            return []
        if len(cuts) > 1:
            made = [_brace_words(chars[:start] + chars[a + 1:b] + chars[end + 1:], room // len(cuts)) for a, b in zip(cuts, cuts[1:] + [end])]
            return [word for words in made for word in words] if all(made) else []
        chars[start], chars[end], at = ("{", True), ("}", True), start + 1


def scan(text, start, argument, close):
    """Read a word containing filename syntax, preserving quoted sections and shell boundaries: where it ends, and the
    words its brace lists make of it. Ordinary shell words, control structures and substitutions go through the existing
    lexer."""
    if start == len(text) or text[start] in " \t\r\n;&|>)#":
        return None
    if text[start] == "(" and (not argument or text.startswith("()", start)):
        return None
    if text[start] == "'":
        end = text.find("'", start + 1)
        if end < 0 or end + 1 == len(text) or text[end + 1] in " \t\r\n;&|)>":
            return None  # the usual lexer already reads a completely quoted word
    active = unsupported = braces = False
    chars, scripts = _Characters(), []
    quote, level, i = "", 0, start
    while i < len(text):
        c = text[i]
        if quote != "'" and (text.startswith("$(", i) or c == chr(96) or (not quote and text.startswith(("<(", ">("), i))):
            body = i + (1 if c == chr(96) else 2)
            end = close(text, body, chr(96) if c == chr(96) else "(")
            scripts.append(text[body:end - 1])
            chars.take(text, i, end, True)
            unsupported, i = True, end
            continue
        if quote:
            if c == quote:
                quote = ""
            elif c == "\\" and quote == '"' and text[i + 1:i + 2] in ('"', "\\", "$", chr(96), "\n"):
                i += 1
                if text[i] != "\n":
                    chars.append((text[i], True))
            else:
                unsupported |= quote == '"' and c in ("$", chr(96))
                chars.append((c, True))
            i += 1
            continue
        if c in "'\"":
            quote, i = c, i + 1
            continue
        given = c == "$" and re.compile(EXPANSION).match(text, i)
        if given:
            chars.take(text, i, given.end(), True)
            unsupported, i = True, given.end()
            continue
        if c == "\\" and i + 1 < len(text):
            if text[i + 1] != "\n":
                chars.append((text[i + 1], True))
            i += 2
            continue
        if c == "(":
            if text.startswith("()", i) or (i > start and text[i - 1] in "$<>") or (i > start and text[i - 1] == "=" and (not argument or i == start + 1)):
                if active:
                    unsupported = True
                else:
                    return None
            if level >= 24:
                # The lexer must keep the whole word together. Matching will report the limit.
                unsupported = True
            level += 1
            active = True
        elif c == ")":
            if not level:
                break
            level -= 1
        elif c == "<":
            end = number_end(text, i)
            if end == i:
                if not level:
                    break
                unsupported = True
            else:
                unsupported |= end - i > 128
                chars.take(text, i, end, False)
                active, i = True, end
                continue
        elif not level and c in " \t\r\n;&|>":
            break
        elif c == "[":
            end = -1 if chars.overflow else _bracket_end(text, i)
            if end < 0:
                active = unsupported = True
            elif end != i and not (text.startswith("[[", i) and text[i + 2:i + 3].isspace()):
                inside = ""
                while i < end:
                    c = text[i]
                    if inside and c == inside:
                        inside, i = "", i + 1
                        continue
                    if not inside and c in "'\"":
                        inside, i = c, i + 1
                        continue
                    escaped = (c == "\\" and i + 1 < end and inside != "'" and
                               (not inside or text[i + 1] in ('"', "\\", "$", chr(96), "\n")))
                    i += escaped
                    if not (escaped and text[i] == "\n"):
                        chars.append((text[i], bool(inside) or escaped or text[i] in "()|"))
                    unsupported |= not escaped and inside != "'" and c in ("$", chr(96))
                    braces |= not escaped and not inside and c in "{}"  # `[!{a,b}]` is `[!a]` and `[!b]`
                    i += 1
                active = True
                continue
        elif c in "#~^" and ((c == "#" and i > start) or
                              (c == "^" and i + 1 < len(text) and text[i + 1] not in " \t\r\n;&|)>") or
                              (c == "~" and i > start and text[i - 1] != "/")):
            active = True
        elif c in "$" + chr(96):
            # The regular shell reading still inspects any substitutions.
            unsupported = True
        elif c in ";&>" and level:
            return None
        elif c == "/" and level:
            if not (chars and chars[-1] == ("(", False) and text[i + 1:i + 2] == ")"):
                unsupported = True
        elif c in "{}":
            braces = True  # a list of its own words, each a name or a pattern
        chars.append((c, False))
        i += 1
    if (not active and text.find("***", start, i) < 0) or quote or level or not chars:
        return None
    made = [] if not braces or unsupported or chars.overflow else _brace_words(list(chars))
    return i, [Word(word, scripts=scripts) for word in made] or [Word(chars, unsupported or braces or chars.overflow, scripts)]


def components(word):
    if word.unsupported:
        raise Unresolved("filename syntax outside the supported grammar")
    parts, part, depth = [], [], 0
    for char, quoted in word.chars:
        if char == os.sep and not depth:
            if part:
                parts.append(part)
            part = []
        else:
            part.append((char, quoted))
            if not quoted:
                depth += (char == "(") - (char == ")")
    if part:
        parts.append(part)
    return [Component(part) for part in parts]


def _named_class(name, c):
    if name == "ascii":
        return c.isascii()
    if not c.isascii():
        return None  # locale-dependent: either membership is possible
    test = ASCII_CLASSES.get(name)
    return test(c) if test else None


ASCII_CLASSES = {
    "alnum": str.isalnum, "alpha": str.isalpha, "blank": lambda c: c in " \t",
    "cntrl": lambda c: ord(c) < 32 or ord(c) == 127, "digit": str.isdigit,
    "graph": lambda c: c.isprintable() and not c.isspace(), "lower": str.islower,
    "print": str.isprintable, "punct": lambda c: c.isprintable() and not c.isspace() and not c.isalnum(),
    "space": str.isspace, "upper": str.isupper, "xdigit": lambda c: c in "0123456789abcdefABCDEF",
}


def _member(member, char):
    if member[0] == "named":
        return _named_class(member[1], char)
    if member[0] == "range":
        return member[1] <= char <= member[2] if char.isascii() else None
    return char == member[1]


def _class(chars, i):
    at = i + 1
    negate = at < len(chars) and chars[at] in (("!", False), ("^", False))
    at += negate
    members = []
    while at < len(chars):
        c, quoted = chars[at]
        if c == "]" and not quoted and members:
            return ("class", negate, tuple(members)), at + 1
        if chars[at:at + 2] in ([("[", False), (".", False)], [("[", False), ("=", False)]):
            raise Unresolved("locale-dependent collation in a filename class")
        if chars[at:at + 2] == [("[", False), (":", False)]:
            end = at + 2
            while end + 1 < len(chars) and chars[end:end + 2] != [(":", False), ("]", False)]:
                end += 1
            if end + 1 >= len(chars):
                raise Unresolved("incomplete character class")
            members.append(("named", "".join(x for x, _ in chars[at + 2:end])))
            at = end + 2
        elif at + 2 < len(chars) and chars[at + 1] == ("-", False) and chars[at + 2] != ("]", False):
            members.append(("range", c, chars[at + 2][0]))
            at += 3
        else:
            members.append(("char", c))
            at += 1
    return ("lit", "["), i + 1


class Component:
    """A bounded expression for one pathname component."""

    def __init__(self, chars):
        self.text = "".join(c for c, quoted in chars)
        self.dot = self.text.startswith(".")
        self.literal = all(quoted or c not in "*?[<(~^#" for c, quoted in chars)
        self.recursive = self.text in ("**", "***") and all(not q for c, q in chars)
        if self.literal:
            return
        if len(chars) > 256:
            raise Unresolved("too many filename pattern characters")
        self.tree, end = self._parse(chars, 0, 0)
        if end != len(chars):
            raise Unresolved("unbalanced filename group")

    def _parse(self, chars, i, depth):
        if depth > 24:
            raise Unresolved("too many nested filename groups")
        sequence, branches = [], []
        while i < len(chars):
            c, quoted = chars[i]
            if not quoted and c in "#~^":
                if c == "#" and sequence:
                    twice = chars[i + 1:i + 2] == [("#", False)]
                    sequence[-1] = ("repeat", "+" if twice else "*", sequence[-1])
                    i += 1 + twice
                    continue
                if c == "^" and i + 1 < len(chars):
                    if depth:
                        raise Unresolved("a nested filename exclusion")
                    if ("^", False) in chars[i + 1:]:  # an exclusion within one (git's `HEAD^^`): any rest of the name covers it
                        sequence.append(("star",))
                        i = len(chars)
                    else:
                        sub, i = self._parse(chars, i + 1, 0)
                        sequence.append(("repeat", "!", sub))
                    branches.append(("seq", tuple(sequence)))
                    return ("or", tuple(branches)), i
                if c == "~" and sequence:
                    # With EXTENDED_GLOB the following pattern excludes names. For the guard
                    # keeping every positive match covers all possible exclusions.
                    if depth:
                        raise Unresolved("a filename exclusion inside a group")
                    branches.append(("seq", tuple(sequence)))
                    return ("or", tuple(branches)), len(chars)
            if not quoted and c in "|)" and depth:
                branches.append(("seq", tuple(sequence)))
                sequence = []
                i += 1
                if c == ")":
                    return ("or", tuple(branches)), i
                continue
            if not quoted and c == "(":
                previous = chars[i - 1] if i else None
                modifier = previous[0] if previous and not previous[1] and previous[0] in "@!+?*" and sequence else ""
                begin = i
                sub, i = self._parse(chars, i + 1, depth + 1)
                if i == len(chars) and depth == 0 and len(sub[1]) == 1:
                    qualifiers = "".join(v for v, q in chars[begin + 1:i - 1])
                    # The same final group can be a filter on the matches of its prefix.
                    # Qualifiers that calculate, transform or insert names cannot be enumerated here.
                    if qualifiers and (any(x in qualifiers for x in (":", "+", "e", "P")) or qualifiers.startswith("#")):
                        raise Unresolved("filename qualifier may change the names")
                    if qualifiers and not any(k in qualifiers for k in ("(", ")", "|", "~")):
                        self.dot = True  # qualifier options may enable matching dotfiles
                        sub = ("or", (sub, ("seq", ())))
                if modifier:
                    ordinary = ("seq", (sequence.pop(), sub))
                    other = sub if modifier == "@" else ("repeat", modifier, sub)
                    atom = ("or", (ordinary, other))
                else:
                    atom = sub
            elif not quoted and c == "[":
                atom, i = _class(chars, i)
            elif not quoted and c == "<":
                end = i + 1
                while end < len(chars) and chars[end] != (">", False):
                    end += 1
                raw = "".join(ch for ch, q in chars[i + 1:end])
                if end == len(chars) or not re.fullmatch(r"[0-9]*-[0-9]*", raw):
                    raise Unresolved("number range outside the supported grammar")
                low, high = raw.split("-")
                atom, i = ("number", int(low or 0), int(high) if high else None), end + 1
            else:
                if not quoted and c == "#" and not sequence:
                    raise Unresolved("filename repetition without an atom")
                atom = ("star",) if not quoted and c == "*" else ("one",) if not quoted and c == "?" else ("lit", c)
                i += 1
            sequence.append(atom)
        if depth:
            raise Unresolved("unclosed filename group")
        branches.append(("seq", tuple(sequence)))
        return ("or", tuple(branches)), i

    def matches(self, name, until):
        running = 0
        n = len(name)
        memo = {}

        def spend(amount):
            nonlocal running
            running += amount
            if running > 32768 or time.monotonic() > until:
                raise Unresolved("too many filename matching states")

        def ends(node, at):
            # Alternative shell interpretations can share a subtree. Hashing its contents for
            # every lookup would revisit both branches before the work counter ever ran.
            key = (id(node), at)
            if key not in memo:
                memo[key] = evaluate(node, at)
            return memo[key]

        def evaluate(node, at):
            spend(1)
            kind = node[0]
            if kind == "lit":
                return {at + 1} if at < n and name[at] == node[1] else set()
            if kind == "one":
                return {at + 1} if at < n else set()
            if kind == "star":
                return set(range(at, n + 1))
            if kind == "seq":
                positions = {at}
                for item in node[1]:
                    after = set()
                    for p in positions:
                        values = ends(item, p)
                        spend(len(values))
                        after.update(values)
                    positions = after
                    if not positions:
                        break
                return positions
            if kind == "or":
                return {end for item in node[1] for end in ends(item, at)}
            if kind == "class":
                if at == n:
                    return set()
                c = name[at]
                choices = [_member(m, c) for m in node[2]]
                if True in choices:
                    matches = not node[1]
                else:
                    matches = None in choices or node[1]
                return {at + 1} if matches else set()
            if kind == "number":
                result, number = set(), 0
                for end in range(at, n):
                    if not "0" <= name[end] <= "9":
                        break
                    number = number * 10 + ord(name[end]) - ord("0")
                    if node[2] is not None and number > node[2]:
                        break
                    if number >= node[1]:
                        result.add(end + 1)
                return result
            modifier, item = node[1:]
            one = ends(item, at)
            if modifier == "!":
                return set(range(at, n + 1)) - one
            if modifier == "?":
                return one | {at}
            result = set(one)
            pending = list(one)
            while pending:
                extra = ends(item, pending.pop()) - result
                result.update(extra)
                pending.extend(extra)
            return result | {at} if modifier == "*" else result

        try:
            return n in ends(self.tree, 0)
        finally:
            memo.clear()
