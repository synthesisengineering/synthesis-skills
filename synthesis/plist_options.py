"""Which ordinary plutil operands name outputs. The input is already split into shell words."""
from __future__ import annotations

import os
import re

from synthesis import shell_patterns

ARGUMENTS = {
    "-convert": 1, "-extract": 2, "-type": 1, "-create": 1, "-remove": 1, "-insert": 1, "-replace": 1,
    "-expect": 1, "-o": 1, "-e": 1, "-bool": 1, "-integer": 1, "-float": 1, "-string": 1, "-date": 1,
    "-data": 1, "-xml": 1, "-json": 1,
}
VERBS = {"-p", "-lint", "-help", "-convert", "-extract", "-type", "-create", "-remove", "-insert", "-replace"}
FLAGS = {"-s", "-r", "-n", "-append", "-array", "-dictionary"}
VALUES = {"-bool", "-integer", "-float", "-string", "-date", "-data", "-xml", "-json", "-array", "-dictionary"}


def outputs(words):
    """Return concrete output operands, [] for a read, or None when the operand roles are uncertain."""
    if len(words) > 256:
        return None
    verb, settings, files, literal, i = None, {}, [], False, 1
    while i < len(words):
        word = words[i]
        if not word:
            return None
        if re.search(r"[$`]", word):  # a file where no option can be: none holds a `/`, and the last word of `plutil -p "$f"`
            spelled = re.sub(r"\$\([^()]*\)|`[^`]*`|\$\{[^}]*\}", "", word)  # could be one with no value after it
            if "/" not in spelled and not (verb in ("-p", "-lint") and i == len(words) - 1):
                return None
            files.append(word)
            i += 1
            continue
        if not literal and word == "--":
            literal = True
        elif literal or not word.startswith("-") or word == "-":
            files.append(word)
        else:
            if word not in VERBS and word not in FLAGS and word not in ARGUMENTS:
                return None
            count = ARGUMENTS.get(word, 0)
            args = words[i + 1:i + 1 + count]
            if len(args) != count or any(not value or re.search(r"[$`]", value) for value in args):
                return None
            if word == "-expect" and args[0].startswith("-"):
                return None
            if word in VERBS:
                if verb is not None or any(value.startswith("-") for value in args):
                    return None
                verb = word
            if word in settings:
                return None
            settings[word] = args
            i += count
        i += 1
    if (VALUES & settings.keys() or "-append" in settings) and verb not in ("-replace", "-insert"):
        return None
    if "-expect" in settings and verb not in ("-type", "-extract"):
        return None
    if "-e" in settings:
        if verb != "-convert" or "-o" in settings:
            return None
        ext = settings["-e"][0]
        if not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*", ext):
            return None
        return [shell_patterns.derived(f, os.path.splitext(f)[0] + "." + ext) for f in files if f != "-"]
    if "-o" in settings:
        if verb not in ("-type", "-convert", "-extract", "-insert", "-replace", "-remove"):
            return None
        out = settings["-o"][0]
        return [] if out == "-" else [out]
    if verb in (None, "-p", "-lint", "-help", "-type") or (verb == "-extract" and settings[verb][1] == "raw"):
        return []
    if verb == "-create" and files:
        return [f for f in files if f != "-"]  # the empty plist for '-' is written to standard output
    return [f for f in files if f != "-"] if files and "-" not in files else None
