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
COVERS = ("folder.jpg", "cover.jpg", "cover.jpeg", "folder.png", "cover.png")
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


def path_title(path):
    if "://" not in path:
        folder = path.rstrip("/\\")
        return os.path.basename(folder) or folder
    try:
        parts = urlsplit(path.split("|", 1)[0])
        if parts.scheme in ("multipath", "stack"):
            return parts.scheme
        return parts.path.rstrip("/").rsplit("/", 1)[-1] or parts.hostname or parts.scheme
    except ValueError:
        return ""


def session_safe(path):
    if "://" not in path:
        return True
    try:
        decoded = unquote(path)
        parts = urlsplit(decoded)
        return parts.scheme not in ("multipath", "stack") and "@" not in parts.netloc and not any(marker in decoded for marker in ("?", "#", "|"))
    except ValueError:
        return False


def is_audio(name):
    return name.lower().endswith(AUDIO)


def local_roots(roots):
    return tuple(sorted({os.path.normpath(root) for root in ((roots,) if isinstance(roots, str) else roots)
                         if isinstance(root, str) and os.path.isabs(root) and "://" not in root
                         and not root.startswith(("//", "\\\\"))}))


class LocalAccess:
    def __init__(self, roots=(), active=lambda: False, verify=None):
        self.roots = local_roots(roots)
        self.active = active
        self.verify = verify if verify is not None else active

    def allowed(self, path):
        if not self.roots or not local_roots((path,)) or not self.active():
            return False
        if os.pardir in path.replace(os.altsep or os.sep, os.sep).split(os.sep):
            return False
        path = os.path.normpath(path)
        for root in self.roots:
            try:
                if os.path.commonpath((root, path)) != root:
                    continue
            except ValueError:
                continue
            return os.path.realpath(path) == path
        return False


NO_ACCESS = LocalAccess()


def entries(folder, access):
    if not access.allowed(folder):
        return []
    try:
        with os.scandir(folder) as found:
            entries = []
            for entry in found:
                if not access.active():
                    return []
                if not entry.name.startswith(".") and not entry.is_symlink():
                    entries.append(entry)
            return entries
    except OSError:
        return []


def contents(folder, access=NO_ACCESS):
    """(names of the tracks, names of the folders that lead to tracks)"""
    found = sorted(entries(folder, access), key=lambda entry: entry.name.casefold())
    tracks = [entry.name for entry in found if entry.is_file(follow_symlinks=False) and is_audio(entry.name)]
    folders = [entry.name for entry in found if entry.is_dir(follow_symlinks=False) and has_tracks(entry.path, access)]
    return (tracks, folders) if access.active() else ([], [])


def walk_tracks(folder, access, exclude_radio=False):
    pending = [folder]
    while pending and access.active():
        place = pending.pop()
        found = sorted(entries(place, access), key=lambda entry: entry.name)
        for entry in found:
            if not access.active():
                return
            if entry.is_file(follow_symlinks=False) and is_audio(entry.name):
                yield entry.path
        pending.extend(entry.path for entry in reversed(found)
                       if entry.is_dir(follow_symlinks=False) and not (exclude_radio and place == folder and entry.name == "Radio"))


def has_tracks(folder, access=NO_ACCESS):
    return next(walk_tracks(folder, access), None) is not None


def embedded(file):
    return f"image://music@{quote(file, safe='')}/"


def cover(folder, tracks=(), folders=(), picture=lambda files: "", access=NO_ACCESS):
    """The folder's own picture, else one that is inside a track, else the one of its first folder."""
    for name in COVERS:
        file = os.path.join(folder, name)
        if access.allowed(file) and os.path.isfile(file):
            return file
    if tracks:
        files = [file for name in tracks if access.allowed(file := os.path.join(folder, name))]
        return picture(files) if files else ""
    if folders:
        inside = os.path.join(folder, folders[0])
        return cover(inside, *contents(inside, access), picture, access)
    return ""


def file_stamp(file, access):
    if not access.allowed(file):
        return 0
    try:
        return os.stat(file).st_mtime
    except OSError:
        return 0


def address(folder, tracks):
    """A folder of folders is a grid of its own; one with tracks is Kodi's own listing, which plays and marks by itself."""
    return slash(folder) if tracks else f"{ALBUMS}?path={quote(slash(folder), safe='')}"


class NoTags:
    """Where tags cannot be read, a tile counts its tracks and shows the folder's picture or none."""
    artist = picture = staticmethod(lambda files: "")


def tile(folder, say, albums=NoTags, label=None, mixed=False, access=NO_ACCESS):
    tracks, folders = contents(folder, access)
    files = [os.path.join(folder, name) for name in tracks]
    added = file_stamp(folder, access)
    return {"label": label or path_title(folder), "path": address(folder, tracks), "cover": cover(folder, tracks, folders, albums.picture, access),
            "subtitle": ((not mixed and albums.artist(files)) or counted(len(tracks), say, "tracks")) if tracks else counted(len(folders), say, "folders"),
            "added": added}


def root_tiles(say, albums=NoTags, root=(), access=NO_ACCESS):
    roots = as_roots(root)
    direct = access.active()
    rows = []
    for folder in roots:
        if not access.allowed(folder) or not os.path.isdir(folder):
            rows.append({"label": path_title(folder), "path": slash(folder), "cover": "", "subtitle": "", "added": 0})
            continue
        tracks, names = contents(folder, access)
        if tracks:
            rows.append(tile(folder, say, albums, access=access))
        rows.extend(tile(os.path.join(folder, name), say, albums, access=access) for name in names if name != "Radio")
        recordings = os.path.join(folder, "Radio")
        if "Radio" in names:
            rows.extend(tile(os.path.join(recordings, name), say, albums, say["recording"].format(name), True, access)
                        for name in contents(recordings, access)[1])
    if direct and not access.verify():
        return root_tiles(say, root=roots)
    return sorted(rows, key=lambda row: row["label"].casefold())


def nested_tiles(folder, say, albums=NoTags, access=NO_ACCESS):
    tiles = [tile(os.path.join(folder, name), say, albums, access=access) for name in contents(folder, access)[1]]
    return tiles if access.verify() else []


def arranged(tiles, field, descending):
    """By name the order is the one the tiles were made in."""
    rows = sorted(tiles, key=lambda row: row["added"]) if field == "date" else list(tiles)
    return rows[::-1] if descending else rows


def album(files, read):
    """(artist, picture) from a few of the tracks: the artist when the first, the middle and the last agree, the first picture found inside."""
    found = [(file, *read(file)) for file in dict.fromkeys((files[0], files[len(files) // 2], files[-1]))]
    artists = {artist for _, artist, _ in found}
    return artists.pop() if len(artists) == 1 else "", next((embedded(file) for file, _, inside in found if inside), "")


def as_roots(roots):
    return (roots,) if isinstance(roots, str) else tuple(roots)


def source_roots(value, sources):
    return (slash(value),) if value else tuple(dict.fromkeys(slash(source["file"]) for source in sources if source.get("file")))


def roots_of(value, music_roots=()):
    """The chosen station songs folder, or Radio subfolders of configured music sources."""
    return (slash(value),) if value else tuple(slash(slash(root) + "Radio") for root in as_roots(music_roots))


def has_songs(tracks, folders):
    return bool(tracks) or bool(folders)


def holds_songs(folder, access=NO_ACCESS):
    return has_songs(*contents(folder, access))


def songs_folder(name, overrides, roots=(), access=NO_ACCESS, native=lambda folder: False, fallback=True):
    """The folder chosen for the station, else the one named like it in the first root that has songs, else in the first root."""
    if name in overrides:
        places = [slash(overrides[name])]
    elif not name or name in (".", "..") or "/" in name or "\\" in name:
        return ""
    else:
        places = [slash(os.path.join(root, name)) for root in as_roots(roots)]
    return next((place for place in places if holds_songs(place, access) or native(place)), places[0] if places and fallback else "")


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


def station_page(name, overrides, roots=(), access=NO_ACCESS, native=lambda folder: False):
    """The folder of the station's songs when it holds some, else the page of the station alone."""
    folder = songs_folder(name, overrides, roots, access, native, fallback=False)
    return folder or f"{STATION}?name={quote(name, safe='')}"


def changed_covers(known, covers, stamp):
    """The picture files the record knows whose time has changed since."""
    return [file for file in covers if file in known and known[file] != stamp(file)]


def own_songs(root=(), access=NO_ACCESS):
    """Music from configured sources, excluding radio recordings."""
    seen, out = set(), []
    for place in as_roots(root):
        names_seen = set()
        for file in walk_tracks(place, access, exclude_radio=True):
            song = os.path.splitext(os.path.basename(file))[0].casefold()
            if song in names_seen:
                continue
            names_seen.add(song)
            identity = os.path.normcase(os.path.normpath(file))
            if identity not in seen:
                seen.add(identity)
                out.append(file)
    return out if access.verify() else []


def folder_songs(folder, access=NO_ACCESS):
    """Every song below a folder, files before folders, each sorted by name."""
    out = list(walk_tracks(folder, access))
    return out if access.verify() else []


def folder_of(path):
    """The folder a tile or a page address stands for; the inverse of `address`."""
    if path.startswith(ALBUMS):
        found = parse_qs(urlsplit(path).query).get("path", [""])[0]
        return slash(found) if found else ""
    return slash(path)


def row(label, icon="", choice="", chosen=False):
    return {"label": label, "icon": icon, "choice": choice, "chosen": chosen}


def sort_of(value):
    """"date,desc" as kept in the skin's settings."""
    field, _, way = value.partition(",")
    return (field if field in SORTS else "name"), way == "desc"


def libraries_in_order(text):
    from . import order
    return [LIBRARIES[place] for name in order.read(text) for place in LIBRARY_PLACES[name]]


def sheet(kind, say, sort="", station="", asleep=0, hidden=lambda flag: False, arrangement="", place=0, override=False, tab="", current="music", groups=(), manage=""):
    """(title, rows) of a side sheet."""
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
    if kind == "now":
        return station, [*([row(say["about"], "Info", "page")] if station else
                           [row(say["album"], "Album", "folder"), row(say["file"], "Info", "run:Action(Info)")]), row(say["timer"], "Timer", "open:sleep")]
    if kind == "track":
        return "", [row(say["play"], "PlayArrow", "queue:play"), row(say["next"], "QueuePlayNext", "queue:next"), row(say["add"], "PlaylistAdd", "queue:end")]
    rows = [row(say["refresh"], "Refresh", "refresh")]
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
