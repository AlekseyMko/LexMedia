"""LexMedia(<command>,<value>,...) in a window, a timer or a key -> the call of Kodi that wakes the script add-on.

The add-on is a service that listens (script/resources/lib/lexmedia/listener.py). RunScript would start an interpreter for every call,
and Kodi 21.3 dies when three of them start or end together.
"""
import re

ADDON = "script.lexmedia"
START = re.compile(r"\bLexMedia\(")
BETWEEN = "|"
BETWEEN_FILLED = "\ufdd0"  # Unicode never gives this code to a character, so no name holds it
FILLED = re.compile(r"\$\w+\[[^$]*\]")
RAW = re.compile(r"^\$(INFO|VAR)\[")


class CallError(ValueError):
    pass


def parts(text, at):
    """The values from `at` to the closing bracket, and the place after it. Commas inside brackets belong to a value."""
    found, depth, begin = [], 0, at
    for place in range(at, len(text)):
        char = text[place]
        if char in "([":
            depth += 1
        elif char == "," and depth == 0:
            found.append(text[begin:place])
            begin = place + 1
        elif char in ")]":
            if depth == 0:
                return [*found, text[begin:place]], place + 1
            depth -= 1
    raise CallError(f"no end: {text[at:at + 60]!r}")


def escaped(value):
    """A value Kodi fills in comes between quotes, so its commas, brackets, quotes and spaces reach the add-on as they are. The add-on takes the
    quotes off, but only around a whole value."""
    if "$" in value and not FILLED.fullmatch(value):
        raise CallError(f"a value of Kodi with something beside it: {value!r}")
    return RAW.sub(r"$ESC\1[", value)


def written(text):
    out, at = [], 0
    while found := START.search(text, at):
        values, end = parts(text, found.end())
        if wrong := [value for value in values if BETWEEN in value]:
            raise CallError(f"{BETWEEN!r} inside a value: {wrong[0]!r}")
        between = BETWEEN_FILLED if any("$" in value for value in values) else BETWEEN
        out += [text[at:found.start()], f"NotifyAll({ADDON},{between.join(escaped(value) for value in values)})"]
        at = end
    return "".join(out) + text[at:]
