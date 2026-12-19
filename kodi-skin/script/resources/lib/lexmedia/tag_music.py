import os
from collections import defaultdict
from urllib.parse import urlencode, urlsplit, parse_qsl

from . import music

GROUPS = ("artists", "albums", "tracks", "genres")
SONGS = "plugin://script.lexmedia/tagtracks"
SONG_FIELDS = ["file", "title", "artist", "albumartist", "album", "albumid", "genre", "track", "disc", "duration", "year", "thumbnail", "dateadded"]


def address(group, **filters):
    base = SONGS if group == "tracks" else music.ALBUMS
    return base + "?" + urlencode({"group": group, **filters})


def options(path):
    return dict(parse_qsl(urlsplit(path).query))


def fields(options):
    return SONG_FIELDS + [field for group, field in (("artists", "artistid"), ("genres", "genreid")) if group in options or options.get("group") == group]


def source_relative(path, root):
    if "://" in path or "://" in root:
        base = music.slash(root)
        return path[len(base):].split("/") if path.startswith(base) else []
    try:
        return os.path.relpath(path, root).split(os.sep)
    except ValueError:
        return []


def scoped_songs(songs, root):
    roots = music.as_roots(root)
    paths, seen = [], set()
    for song in sorted(songs, key=lambda row: row.get("file", "")):
        path = song.get("file", "")
        if not path or not (os.path.isabs(path) or "://" in path):
            continue
        if "://" not in path:
            path = os.path.normpath(path)
        relatives = (source_relative(path, place) for place in roots)
        if roots and not any(relative and not any(part.startswith(".") for part in relative)
                             and relative[0].casefold() != "radio" for relative in relatives):
            continue
        if path in seen:
            continue
        paths.append(song)
        seen.add(path)
    return paths


def song_groups(song, group):
    if group == "artists":
        return list(zip(song.get("artistid", []), song.get("artist", [])))
    if group == "albums":
        return [(song.get("albumid"), song.get("album"))]
    if group == "genres":
        return list(zip(song.get("genreid", []), song.get("genre", [])))
    return []


def selected(songs, filters):
    for group in ("artists", "albums", "genres"):
        if group in filters:
            songs = [song for song in songs if any(str(key) == filters[group] for key, _ in song_groups(song, group))]
    return songs


def entries(songs, group):
    found = defaultdict(list)
    for song in songs:
        for key, name in song_groups(song, group):
            if key and name:
                found[key, name].append(song)
    return sorted(((key, name, tracks) for (key, name), tracks in found.items()), key=lambda row: row[1].casefold())


def sorted_tracks(songs, order, album=False):
    field, descending = music.sort_of(order)
    if album:
        return sorted(songs, key=lambda song: (song.get("disc", 0), song.get("track", 0), song.get("title", "").casefold()))
    return sorted(songs, key=lambda song: song.get("dateadded", "") if field == "date" else song.get("title", "").casefold(), reverse=descending)
