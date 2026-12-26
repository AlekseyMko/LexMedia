"""Fills the numbers of the hand-written windows.

{{72}}        dp, written in the units of the windows
[[expr]]      the value as it is (ids, conditions)
<repeat d="1..5"> ... </repeat>            the body once per value, with the name bound
<repeat a,b="(1,'x'),(2,'y')"> ... </repeat>   the same for tuples
<set name="w" value="poster_width(d)"/>    binds a name for the rest of the body
"""
import re
from functools import cache

SCALE = 1.5
TAG = re.compile(r"<repeat\s+([\w,]+)=\"([^\"]*)\">|</repeat>|<set\s+name=\"(\w+)\"\s+value=\"([^\"]*)\"\s*/>|\{\{(.+?)\}\}|\[\[(?!\[)(.+?)\]\]",
                 re.DOTALL)
RANGE = re.compile(r"^\s*(\d+)\.\.(\d+)\s*$")


class TemplateError(ValueError):
    pass


def units(dp):
    pixels = dp * SCALE
    return f"{int(pixels * 2 + (0.5 if pixels >= 0 else -0.5)) / 2:g}"


def values(text, names):
    span = RANGE.match(text)
    if span:
        return list(range(int(span[1]), int(span[2]) + 1))
    found = evaluate(text, names)
    if not isinstance(found, tuple | list | range):
        raise TemplateError(f"{text!r} is not a list of values")
    return list(found)


@cache
def compiled(expression):
    return compile(expression.lstrip(" \t"), "<template>", "eval")


def evaluate(expression, names):
    try:
        return eval(compiled(expression), {"__builtins__": {}}, names)
    except Exception as problem:
        raise TemplateError(f"{expression!r}: {problem}") from problem


def closing(text, start):
    depth = 1
    for tag in TAG.finditer(text, start):
        if tag[1]:
            depth += 1
        elif tag[0] == "</repeat>":
            depth -= 1
            if depth == 0:
                return tag
    raise TemplateError("repeat without its end")


def fill(text, names):
    out, at, names = [], 0, dict(names)
    while tag := TAG.search(text, at):
        out.append(text[at:tag.start()])
        at = tag.end()
        if tag[0] == "</repeat>":
            raise TemplateError("end of a repeat that was not opened")
        if tag[1]:
            end = closing(text, at)
            keys = tag[1].split(",")
            for value in values(tag[2], names):
                bound = dict(zip(keys, value, strict=True)) if len(keys) > 1 else {keys[0]: value}
                out.append(fill(text[at:end.start()], names | bound))
            at = end.end()
        elif tag[3]:
            names[tag[3]] = evaluate(tag[4], names)
        elif tag[5]:
            out.append(units(evaluate(tag[5], names)))
        else:
            out.append(str(evaluate(tag[6], names)))
    out.append(text[at:])
    return "".join(out)
