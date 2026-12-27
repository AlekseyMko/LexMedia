"""The music folders as albums: which tiles, in which order, with which cover and words."""
import io
import os
import re
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import category_paths, languages
from .translations import HELPER

ALBUMS = "plugin://script.lexmedia/albums"
STATION = "plugin://script.lexmedia/station"
AUDIO = (".mp3", ".m4a", ".flac", ".ogg", ".opus", ".wav", ".wma", ".aac", ".ape", ".wv")
SHARES = ("smb", "nfs", "sftp")
SORTS = ("name", "date")
RADIO_SORTS = ("name", "number", "played")
TEXT = HELPER["music"]["TEXT"]
LIBRARIES = (("cartoons", "hide_cartoons", "Movie", "NotifyAll(script.lexmedia,switch_library|cartoons)"),
             ("movies", "hide_movies", "Movie", "NotifyAll(script.lexmedia,switch_library|movies)"),
             ("music", "hide_music", "MusicNote", "NotifyAll(script.lexmedia,switch|music)"),
             ("radio", "hide_radio", "Radio","NotifyAll(script.lexmedia,switch|radio)"),
             ("shows", "hide_series", "Tv", "NotifyAll(script.lexmedia,switch_library|shows)"))
LIBRARY_PLACES = {"movies": (0, 1), "music": (2,), "radio": (3,), "series": (4,)}
CARD_WIDTHS = {1: 177.3, 2: 216, 3: 274, 4: 274, 5: 370.7}
TITLE_LINES = {1: 2, 2: 2, 3: 1, 4: 1, 5: 1}
SLEEP_MINUTES = (15, 30, 45, 60, 90)
SLEEP_ALARM = "lm_sleep"


def sleep_alarm(minutes, token=""):
    callback = f"sleep_end|{token}" if token else "sleep_end"
    return f"AlarmClock({SLEEP_ALARM},NotifyAll(script.lexmedia,{callback}),{minutes}:00,silent)"


def texts(language):
    return languages.said(TEXT, language)


def counted(number, say, key):
    return say[key][languages.plural_index(say.language, number)].format(number)


def duration(clock, say):
    """Kodi's 54:55:12 or 37:05 in words, rounded to minutes."""
    parts = [int(part) for part in clock.split(":")] if re.fullmatch(r"\d+(:\d+)+", clock) else []
    seconds = 0
    for part in parts:
        seconds = seconds * 60 + part
    minutes = (seconds + 30) // 60
    if not minutes:
        return ""
    return say["hours"].format(*divmod(minutes, 60)) if minutes >= 60 else say["minutes"].format(minutes)


def facts(year, tracks, clock, say):
    return " · ".join(part for part in (year if year not in ("", "0") else "", counted(tracks, say, "tracks") if tracks else "", duration(clock, say)) if part)


def slash(path):
    ending = category_paths.separator(path)
    if ending == "\\":
        return path.rstrip("/\\") + ending
    return path if path.endswith(ending) else path + ending


def folder_chain(path, roots):
    """The folders from the music root down to this one, the way the Folders tab passes through them; none outside the roots."""
    path = slash(path)
    root = max((slash(root) for root in roots if path.startswith(slash(root))), key=len, default="")
    if not root:
        return []
    chain = [root]
    between = category_paths.separator(path)
    for part in path[len(root):].strip(between).split(between) if path != root else []:
        chain.append(chain[-1] + part + between)
    return chain


def on_share(path):
    """Behind ? # and | an address keeps passwords and keys, but on a share they are letters of a name like others."""
    return path.partition("://")[0].lower() in SHARES


def path_title(path):
    if "://" not in path:
        folder = path.rstrip("/\\")
        return os.path.basename(folder) or folder
    try:
        parts = urlsplit(path.split("|", 1)[0])
        if parts.scheme in ("multipath", "stack"):
            return parts.scheme
        folder = path.partition("://")[2].partition("/")[2] if on_share(path) else parts.path
        return folder.rstrip("/").rsplit("/", 1)[-1] or parts.hostname or parts.scheme
    except ValueError:
        return ""


def session_safe(path):
    """Whether an address holds no password or key."""
    if "://" not in path:
        return True
    try:
        decoded = unquote(path)
        parts = urlsplit(decoded)
        return parts.scheme not in ("multipath", "stack") and "@" not in parts.netloc and (
            on_share(decoded) or not any(marker in decoded for marker in ("?", "#", "|")))
    except ValueError:
        return False


def is_audio(name):
    return name.lower().endswith(AUDIO)


def local_roots(roots):
    return tuple(sorted({os.path.normpath(root) for root in ((roots,) if isinstance(roots, str) else roots)
                         if isinstance(root, str) and os.path.isabs(root) and "://" not in root
                         and not root.startswith(("//", "\\\\"))}))


def arranged(tiles, field, descending):
    """By name the order is the one the tiles were made in."""
    if field == "date":
        return sorted(tiles, key=lambda row: row["changed"], reverse=descending)
    return tiles[::-1] if descending else tiles


def as_roots(roots):
    return (roots,) if isinstance(roots, str) else tuple(roots)


def source_roots(value, sources):
    return (slash(value),) if value else tuple(dict.fromkeys(slash(source["file"]) for source in sources if source.get("file")))


def roots_of(value, music_roots=()):
    """The chosen station songs folder, or Radio subfolders of configured music sources."""
    return (slash(value),) if value else tuple(slash(slash(root) + "Radio") for root in as_roots(music_roots))


def songs_folder(name, overrides, roots=(), native=lambda folder: False, fallback=True):
    """The folder chosen for the station, else the one named like it in the first root that has songs, else in the first root."""
    if name in overrides:
        places = [slash(overrides[name])]
    elif not name or name in (".", "..") or "/" in name or "\\" in name:
        return ""
    else:
        places = [slash(os.path.join(root, name)) for root in as_roots(roots)]
    return next((place for place in places if native(place)), places[0] if places and fallback else "")


def station_of(path, overrides, roots=()):
    """The station whose songs folder a path is or lies in, or a station page's own address; nothing for any other folder."""
    if path.startswith(STATION):
        return parse_qs(urlsplit(path).query).get("name", [""])[0]
    inside_path = slash(path)
    for name, folder in overrides.items():
        if inside_path.startswith(slash(folder)):
            return name
    for root in as_roots(roots):
        if inside_path.startswith(slash(root)) and inside_path != slash(root):
            return inside_path[len(slash(root)):].split(category_paths.separator(path))[0]
    return ""


def station_page(name, overrides, roots=(), native=lambda folder: False):
    """The folder of the station's songs when it holds some, else the page of the station alone."""
    folder = songs_folder(name, overrides, roots, native, fallback=False)
    return folder or f"{STATION}?name={quote(name, safe='')}"


def folder_of(path):
    """The folder a page address stands for; nothing for a list of the skin's own without one."""
    if path.startswith(ALBUMS):
        found = parse_qs(urlsplit(path).query).get("path", [""])[0]
        return slash(found) if found else ""
    return slash(path)


def row(label, icon="", choice="", chosen=False, detail=""):
    return {"label": label, "glyph": icon, "choice": choice, "chosen": chosen, "detail": detail}


def sort_of(value):
    """"date,desc" as kept in the skin's settings."""
    field, _, way = value.partition(",")
    return (field if field in SORTS else "name"), way == "desc"


def libraries_in_order(text):
    from . import order
    return [LIBRARIES[place] for name in order.read(text) for place in LIBRARY_PLACES[name]]


def sheet(kind, say, sort="", station="", asleep=0, hidden=lambda flag: False, arrangement="", place=0, override=False, tab="", current="music", groups=(), manage="", tracks=False, visuals=None):
    """(title, rows) of a side sheet. tracks: the page is that of all tracks, which can go into the queue. visuals: what area_music.visualisations tells."""
    queue = [row(say["next"], "QueuePlayNext", "queue:next"), row(say["add"], "PlaylistAdd", "queue:end")]
    if kind == "tab":
        return say["browse"], [row(name, choice=f"tab:{group}", chosen=group == tab) for group, name in (*groups, ("playlists", say["playlists"]))]
    if kind == "station":
        return station, [row(say["songs_folder"], "Folder", "station:folder"), *([row(say["automatic"], "Refresh", "station:auto")] if override else [])]
    if kind == "queue":
        return "", [row(say["remove"], "PlaylistRemove", f"queue:remove:{place}")]
    if kind == "library":
        return say["library"], [row(say[name], icon, f"run:{action}", name == current)
                                for name, flag, icon, action in libraries_in_order(arrangement) if not hidden(flag)]
    if kind == "radio_sort":
        field, _, way = sort.partition(",")
        descending = way == "desc"
        return say["sort"], [row(say["ascending"], "ArrowUp", "radio:asc", not descending), row(say["descending"], "ArrowDown", "radio:desc", descending),
                             *(row(say[name], "", f"radio_by:{name}", field == name) for name in RADIO_SORTS)]
    if kind == "sort":
        field, descending = sort_of(sort)
        return say["sort"], [row(say["ascending"], "ArrowUp", "way:asc", not descending), row(say["descending"], "ArrowDown", "way:desc", descending),
                             *(row(say[name], "", f"sort:{name}", field == name) for name in SORTS)]
    if kind == "sleep":
        return say["timer"], [row(say["off"], "", "sleep:0", not asleep), *(row(counted(minutes, say, "sleep"),"", f"sleep:{minutes}", minutes == asleep) for minutes in SLEEP_MINUTES)]
    if kind == "visual":
        current = visuals["current"]
        return visuals["title"], [row(say["off"], "", "visual:", not current), *(row(name, "", f"visual:{addon}", addon == current) for addon, name in visuals["held"]),
                                  *([row(visuals["configure"], "Settings", "visual_settings")] if visuals["configure"] else []),
                                  *([row(visuals["more"], "Add", "open:visual_more")] if visuals["to_get"] else [])]
    if kind == "visual_more":
        return visuals["title"], [row(name, "", f"visual_get:{addon}") for addon, name in visuals["to_get"]]
    if kind == "now":
        visual = [row(visuals["title"], "GraphicEq", "open:visual", detail=dict(visuals["held"]).get(visuals["current"], say["off"]))] if visuals and (visuals["held"] or visuals["to_get"]) else []
        return station, [*([row(say["about"], "Info", "page")] if station else
                           [row(say["album"], "Album", "folder"), row(say["file"], "Info", "info")]), *visual, row(say["timer"], "Timer", "open:sleep")]
    if kind == "track":
        return "", [row(say["play"], "PlayArrow", "queue:play"), *queue]
    rows = [*(queue if tracks else []), row(say["refresh"], "Refresh", "refresh")]
    if kind == "more":
        rows.append(row(manage, "Edit", "run:NotifyAll(script.lexmedia,manage_libraries)"))
    return "", rows


def blurred(data, width=64, height=36, opacity=0.22):
    """The cover behind the playing track: shrunk to a few cells, blurred, at 22 % over the theme's background."""
    from PIL import Image, ImageFilter
    image = Image.open(io.BytesIO(data)).convert("RGB")
    scale = max(width / image.width, height / image.height)
    image = image.resize((max(width, round(image.width * scale)), max(height, round(image.height * scale))), Image.BOX)
    left, top = (image.width - width) // 2, (image.height - height) // 2
    image = image.crop((left, top, left + width, top + height)).filter(ImageFilter.GaussianBlur(5)).resize((width * 8, height * 8), Image.BICUBIC)
    image.putalpha(round(255 * opacity))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
