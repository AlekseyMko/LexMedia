"""The rows of the filter panel, page by page, and what a press does to what is chosen."""
from . import languages, library
from .text import without_prefix
from .translations import HELPER

TEXT = HELPER["filter_rows"]["TEXT"]
PAGES = ("genre", "year", "mpaa", "tag", "title", "rating", "dateadded", "lastplayed")
VALUE_PAGES = ("genre", "year", "mpaa", "tag")
EXCLUDABLE = ("genre", "mpaa", "tag")
SEARCH_FROM = 15


def texts(language):
    return languages.said(TEXT, language)


def row(key, label, value="", kind="", checked=False):
    return {"key": key, "label": label, "value": value, "kind": kind, "checked": checked}


def window_label(say, key):
    days = without_prefix(key, "!")
    if days == "365":
        return say["olderyear" if key.startswith("!") else "lastyear"]
    return say["older" if key.startswith("!") else "last"].format(days)


def range_label(say, held):
    low, high = held.get("from", ""), held.get("to", "")
    if low and high:
        return say["range"].format(low, high)
    return say["atleast"].format(low) if low else say["atmost"].format(high)


def held_label(name, chosen, say):
    """What the root row of a page shows of its value."""
    held = chosen.get(name)
    if not library.wanted(name, held or ({} if name in ("title", "rating") else [])):
        return ""
    if name == "title":
        return f"{say[held.get('op') or 'contains']}: {held['text']}"
    if name == "rating":
        return range_label(say, held)
    if name in library.DATES:
        return window_label(say, held)
    return say["excluded" if name in chosen.get("exclude", []) else "selected"].format(len(held))


def root(chosen, offered, say):
    out = [row("clear", say["clear"], kind="clear")] if library.count(chosen) else []
    out.append(row("unwatched", say["unwatched"], say[chosen.get("unwatched", "")], "step"))
    for name in PAGES:
        if offered.get(name):
            out.append(row(name, say[name], held_label(name, chosen, say), "page"))
    return out


def values(name, chosen, offered, say, query=""):
    held = chosen.get(name, [])
    out = [row("", say["all"], kind="all", checked=not held)]
    if name in EXCLUDABLE:
        out.append(row("", say["exclude"], kind="exclude", checked=name in chosen.get("exclude", [])))
    if len(offered[name]) > SEARCH_FROM:
        out.append(row("", query or say["search"], kind="search"))
    shown = [one for one in offered[name] if query.casefold() in one.casefold()]
    return out + [row(one, without_prefix(one, "Rated "), kind="value", checked=one in held) for one in shown]


def number_page(name, chosen, say):
    held = chosen.get(name, {})
    return [row("", say["all"], kind="all", checked=not library.wanted(name, held)),
            row("from", say["from"], held.get("from", ""), "number"), row("to", say["to"], held.get("to", ""), "number")]


def date_page(name, chosen, say):
    held = chosen.get(name, "")
    keys = [*library.WINDOWS, *("!" + one for one in library.WINDOWS)]
    return [row("", say["all"], kind="all", checked=not held)] + [row(key, window_label(say, key), kind="window", checked=held == key) for key in keys]


def text_page(name, chosen, say):
    held = chosen.get(name, {})
    mode = held.get("op") or "contains"
    return ([row("", say["all"], kind="all", checked=not held.get("text")), row("text", held.get("text") or say["hint"], kind="text")]
            + [row(one, say[one], kind="match", checked=one == mode) for one in library.MATCHES])


def page(name, chosen, offered, say, query=""):
    if name == "title":
        return text_page(name, chosen, say)
    if name == "rating":
        return number_page(name, chosen, say)
    if name in library.DATES:
        return date_page(name, chosen, say)
    return values(name, chosen, offered, say, query)


def excluded(chosen, name, on):
    held = [one for one in chosen.get("exclude", []) if one != name]
    return {**chosen, "exclude": [*held, name] if on else held}


def pressed(chosen, name, pressed_row, entered=""):
    """What is chosen after a press on a row that changes it. `entered` is what a dialog asked for a row of kind number or text."""
    kind, key = pressed_row["kind"], pressed_row["key"]
    if kind == "clear":
        return {}
    if kind == "step":
        return library.stepped(chosen, key, 1)
    if kind == "all":
        return library.cleaned({other: value for other, value in chosen.items() if other != name})
    if kind == "value":
        return library.toggled(chosen, name, key)
    if kind == "exclude":
        return excluded(chosen, name, name not in chosen.get("exclude", []))
    if kind == "window":
        return {**chosen, name: key}
    if kind == "match":
        return {**chosen, name: {**chosen.get(name, {}), "op": key}}
    if kind in ("text", "number") and entered:
        field = "text" if kind == "text" else key
        return {**chosen, name: {**chosen.get(name, {}), field: entered}}
    return chosen
