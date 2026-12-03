"""Patterns used by short-lived hook processes."""

import re


class LazyPattern:
    """Compile on first use and keep the compiled pattern's bound methods for later calls."""

    def __init__(self, pattern: str, flags: int = 0):
        self.pattern, self._flags = pattern, flags

    def __getattr__(self, name: str):  # only a name it does not hold yet
        compiled = re.compile(self.pattern, self._flags)
        vars(self).update((n, getattr(compiled, n)) for n in ("search", "match", "fullmatch", "finditer", "findall", "sub", "subn", "split",
                                                                "flags", "groups", "groupindex"))
        return getattr(compiled, name)
