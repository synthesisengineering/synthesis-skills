"""Python source for inspection, with the interpreter's spelling of identifier tokens."""
import ast
import io
import keyword
import token
import tokenize
import unicodedata


def _name_end(text, pos):
    while pos < len(text) and ("_" + text[pos]).isidentifier():
        pos += 1
    return pos


def _field_names(tree):
    # A template's recorded expression spelling and a constant's value are data.
    return {value for node in ast.walk(tree) if not isinstance(node, ast.Constant)
            for field, value in ast.iter_fields(node) if field != "str" and isinstance(value, str)}


def _field_has_lexical_change(literal, tree):
    """Ask Python which changed spellings are identifiers, including in older formatted-string grammars."""
    from itertools import count
    original, marked_names = _field_names(tree), set()
    candidates = (f"_synthesis_field_name_{n}" for n in count())
    parts = []
    pos = last = 0
    while pos < len(literal):
        if not literal[pos].isidentifier():
            pos += 1
            continue
        end = _name_end(literal, pos + 1)
        name = literal[pos:end]
        if not unicodedata.is_normalized("NFKC", name):
            mark = next(name for name in candidates if name not in original)
            marked_names.add(mark)
            parts.extend((literal[last:pos], mark))
            last = end
        pos = end
    if not parts:
        return False
    # Parsing the marked text classifies each occurrence without executing the expression.
    marked = ast.parse("".join([*parts, literal[last:]]), mode="eval")
    return not marked_names.isdisjoint(_field_names(marked))


def _formatted(literal):
    """Keep the literal's values, including the original text of a debug expression."""
    if unicodedata.is_normalized("NFKC", literal):
        return literal
    tree = ast.parse(literal, mode="eval")
    if not _field_has_lexical_change(literal, tree):
        return literal
    if type(tree.body).__name__ == "TemplateStr":
        # Template interpolation exposes its original expression spelling as data.
        raise ValueError("a template records the original spelling of its expression")
    rendered = ast.unparse(tree)
    if ast.dump(ast.parse(rendered, mode="eval")) != ast.dump(tree):
        raise ValueError("the formatted literal's values changed")
    return rendered


def identifiers(text):
    """Return an inspection view and a reason when a faithful reading cannot be established."""
    if unicodedata.is_normalized("NFKC", text):
        return text, ""
    lines = text.split("\n")
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)

    parts = []
    used = 0
    nesting = 0
    literal_start = 0

    def replace(start, end, new):
        nonlocal used
        if new != text[start:end]:
            parts.extend((text[used:start], new))
            used = end

    try:
        for word in tokenize.generate_tokens(io.StringIO(text).readline):
            start = starts[word.start[0] - 1] + word.start[1]
            end = starts[word.end[0] - 1] + word.end[1]
            kind = token.tok_name[word.type]
            if kind in ("FSTRING_START", "TSTRING_START"):
                if not nesting:
                    literal_start = start
                nesting += 1
            elif kind in ("FSTRING_END", "TSTRING_END"):
                nesting -= 1
                if not nesting:
                    replace(literal_start, end, _formatted(text[literal_start:end]))
            elif not nesting and start >= used:
                if kind == "STRING" and word.string.lower().startswith(("f", "rf")):
                    replace(start, end, _formatted(word.string))  # one token before Python 3.12
                elif kind in ("NAME", "ERRORTOKEN") and word.string[:1].isidentifier():
                    # The tokenizer before 3.12 splits some XID_Continue characters off a valid name.
                    end = _name_end(text, end)
                    name = text[start:end]
                    if name.isidentifier() and not name.isascii():
                        normalized = unicodedata.normalize("NFKC", name)
                        # A keyword spelled with compatibility characters is an identifier, never keyword syntax.
                        if not keyword.iskeyword(normalized):
                            replace(start, end, normalized)
        if not parts:
            return text, ""
        view = "".join([*parts, text[used:]])
        if ast.dump(ast.parse(view)) == ast.dump(ast.parse(text)):
            return view, ""
    except (SyntaxError, ValueError, tokenize.TokenError, RecursionError):
        pass
    return None, "contains Python names whose spelling and literal values this interpreter could not verify"
