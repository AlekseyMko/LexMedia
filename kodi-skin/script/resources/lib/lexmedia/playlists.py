"""Kodi's playlists: which files are shown, the lines of an .m3u, and the rows of a playlist's page."""
import ntpath
import posixpath

from . import languages, music, titles
from .category_paths import separator
from .text import readable
from .translations import HELPER

SUFFIXES = (".m3u", ".m3u8", ".xsp")
FORBIDDEN = '/\\:*?"<>|'
TEXT = HELPER["playlists"]["TEXT"]


def texts(language):
    return languages.said(TEXT, language)


def listed(names):
    found = [{"file": name, "name": readable(name.rsplit(".", 1)[0]), "smart": name.endswith(".xsp")} for name in names if name.endswith(SUFFIXES)]
    return sorted(found, key=lambda one: one["name"].casefold())


def lines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def lone(text):
    """(name, line) of a playlist with one entry, None for any other. Kodi passes over every comment and over directives that it does not know."""
    name, found = "", []
    for line in map(str.strip, lines(text)):
        if line.startswith("#EXTINF:"):
            name = line.partition(",")[2]
        elif line and not line.startswith("#"):
            found.append((name, line))
    return found[0] if len(found) == 1 else None


def whole(folder, line):
    """The address a line stands for, as Kodi's CUtil::GetQualifiedFilename finds it: a relative one is a place beside the playlist, with the slashes of its folder."""
    if "://" in line or line[1:2] == ":" or line.startswith("\\\\"):
        return line
    if separator(folder) == "\\":
        return ntpath.normpath(f"{folder}\\{line}")
    return line if line.startswith("/") else posixpath.normpath(f"{folder}/{line}".replace("\\", "/"))


def editable_entries(text):
    entries, pending, header = [], "", False
    for line in lines(text):
        if not line.strip():
            continue
        if line == "#EXTM3U" and not (header or pending or entries):
            header = True
        elif line.startswith("#EXTINF:") and not pending:
            pending = line
        elif line.startswith("#") or line != line.strip() or "\x00" in line:
            raise ValueError("Unsupported playlist directive or path")
        else:
            entries.append(f"{pending}\n{line}" if pending else line)
            pending = ""
    if pending:
        raise ValueError("Missing playlist entry")
    return entries


def text(entries):
    return "#EXTM3U\n" + "".join(f"{entry}\n" for entry in entries)


def moved(entries, at, step):
    to = at + step
    if not 0 <= at < len(entries) or not 0 <= to < len(entries):
        return list(entries)
    out = list(entries)
    out[at], out[to] = out[to], out[at]
    return out


def removed(entries, at):
    return [entry for number, entry in enumerate(entries) if number != at]


def safe_name(name):
    return "".join(one for one in name if one not in FORBIDDEN).strip()


def card(one, count, language):
    """The row of the Playlists tab: a smart playlist says what it is, a plain one how many items it holds."""
    say = texts(language)
    return {"name": one["name"], "file": one["file"], "smart": "1" if one["smart"] else "",
            "subtitle": say["smart"] if one["smart"] else music.counted(count, say, "items"), "count": str(count)}


def facts(count, smart, music_files, language):
    """The line beside the cover of a playlist."""
    say = music.texts(language) if music_files else texts(language)
    held = music.counted(count, say, "tracks" if music_files else "items") if count else ""
    return " · ".join(part for part in (held, texts(language)["smart"] if smart else "") if part)


def span(seconds, language):
    return titles.length(seconds, titles.texts(language))


def row(item, language):
    """A row of the page: title, `subtitle · duration`, the picture and, when the item is in the library, what the item menu needs."""
    kind = item.get("type") or ""
    seconds = item.get("runtime") or item.get("duration") or 0
    if kind == "episode":
        lead = " ".join(part for part in (item.get("showtitle"), titles.episode_code(item.get("season"), item.get("episode"), language)) if part)
    elif item.get("artist"):
        lead = ", ".join(item["artist"]) if isinstance(item["artist"], list) else str(item["artist"])
    else:
        lead = str(item.get("year") or "")
    art = item.get("art") or {}
    picture = art.get("poster") or art.get("thumb") or item.get("thumbnail") or ""
    return {"name": item.get("title") or item.get("label") or "", "subtitle": " · ".join(part for part in (lead, span(seconds, language)) if part),
            "thumb": picture, "file": item.get("file") or "", "kind": kind if kind in ("movie", "episode") else "", "ident": str(item.get("id") or "")}
