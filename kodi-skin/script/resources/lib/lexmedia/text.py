import re
from urllib.parse import quote, unquote


def without_prefix(text, prefix):
    """Kodi 21 for Windows embeds Python 3.8, which has no str.removeprefix."""
    return text[len(prefix):] if text.startswith(prefix) else text


def natural(text):
    """The key that sorts "Part 2" before "Part 10"."""
    return [int(part) if at % 2 else part for at, part in enumerate(re.split("([0-9]+)", text.casefold()))]


def quoted(text):
    """One value of a builtin. Kodi reads \\" as a quote inside the value, so a folder such as C:\\Music\\ would swallow the values after it."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def raw(text):
    """A name that is not UTF-8 as the bytes the disk has, any other as it is."""
    try:
        text.encode()
    except UnicodeEncodeError:
        return text.encode("utf-8", "surrogateescape")
    return text


def readable(text):
    """A name to look at. Such bytes are read as Latin-1, as Kodi does in its own lists."""
    return re.sub("[\udc80-\udcff]", lambda odd: chr(ord(odd[0]) - 0xDC00), text)


def as_json(text):
    """JSON of a file of ours: a name that is not UTF-8 stands there as an escape, which JSON reads back."""
    return text.encode("utf-8", "backslashreplace")


def in_address(text):
    """A name as a part of an address, the bytes of one that is not UTF-8 too."""
    return quote(text, safe="", errors="surrogateescape")


def from_address(text):
    return unquote(text, errors="surrogateescape")
