"""The item menu: the entries that apply to an item, in the order of the original, and what each does."""
import re

from . import languages
from .translations import HELPER

TEXT = HELPER["menu"]["TEXT"]

SETTERS = {"movie": ("VideoLibrary.SetMovieDetails", "movieid"), "episode": ("VideoLibrary.SetEpisodeDetails", "episodeid"),
           "tvshow": ("VideoLibrary.SetTVShowDetails", "tvshowid"), "season": ("VideoLibrary.SetSeasonDetails", "seasonid")}
STARS = 5
DISC = re.compile(r"[/\\](video_ts|bdmv)[/\\]|\.(ifo|bdmv)$", re.IGNORECASE)


def texts(language):
    return languages.said(TEXT, language)


def entries(item, kind, place="", allow_delete=True):
    """`place` is `page` for the three dots of a page, whose other buttons already do some of it, or `home` for a card of Continue Watching."""
    started = bool(item.get("resume", {}).get("position"))
    out = []
    if kind in ("movie", "episode"):
        out += ["beginning"] if started else []
        out += ["play"] if not started and place != "page" else []
    if kind in ("tvshow", "season") and place == "page" and item.get("started"):
        out.append("beginning")
    if kind == "set" and place != "page":
        out.append("play")
    if kind == "set" or place != "page":
        out.append("unwatched" if item.get("playcount") else "watched")
    if kind in ("movie", "episode", "tvshow", "season"):
        out.append("rate")
    if started and kind in ("movie", "episode"):
        out.append("forget")
    if kind == "episode":
        out.append("series")
    if place == "home":
        out.append("details")
    if kind in ("tvshow", "season") or kind == "set" and place != "page":
        out.append("shuffle")
    if kind == "movie" and item.get("trailer"):
        out.append("trailer")
    if kind in ("movie", "episode", "tvshow", "season"):
        out.append("addto")
    if kind == "movie" and item.get("setid", 0) > 0:
        out.append("removeset")
    if kind in ("movie", "episode"):
        out.append("file")
    if kind in ("movie", "episode", "tvshow", "season"):
        out.append("edit")
    if kind in ("movie", "tvshow"):
        out += ["quicktag", "match"]
    if allow_delete and kind in ("movie", "episode"):
        out.append("delete")
    return out


def rated(value, step):
    return max(0, min(STARS * 2, value + step))


def stars(value):
    """Five icon names: a whole star for two points, a half for one."""
    return ["Star" if value >= 2 * at + 2 else "StarHalf" if value == 2 * at + 1 else "StarBorder" for at in range(STARS)]


def rating_call(kind, number, value):
    method, key = SETTERS[kind]
    return method, {key: number, "userrating": value}


def collection_call(number, name):
    return "VideoLibrary.SetMovieDetails", {"movieid": number, "set": name}


def watched_call(kind, number, watched):
    method = {"movie": "VideoLibrary.SetMovieDetails", "episode": "VideoLibrary.SetEpisodeDetails"}[kind]
    return method, {f"{kind}id": number, "playcount": int(watched), "resume": {"position": 0, "total": 0}}


def forget_call(kind, number):
    method = {"movie": "VideoLibrary.SetMovieDetails", "episode": "VideoLibrary.SetEpisodeDetails"}[kind]
    return method, {f"{kind}id": number, "resume": {"position": 0, "total": 0}}


def remove_call(kind, number):
    return {"movie": "VideoLibrary.RemoveMovie", "episode": "VideoLibrary.RemoveEpisode"}[kind], {f"{kind}id": number}


def deletable(path):
    """Only a plain file can go. A stack has more files than one, and of a disc only its small index would go."""
    return bool(path) and "://" not in path and not DISC.search(path)


def size(number, language):
    say = texts(language)
    units = say["units"]
    step = 0
    while number >= 1024 and step < len(units) - 1:
        number, step = number / 1024, step + 1
    text = f"{number:.1f}" if step > 2 else f"{number:.0f}"
    return f"{text.replace('.', say['point'])} {units[step]}"
