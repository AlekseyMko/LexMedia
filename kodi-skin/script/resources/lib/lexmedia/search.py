"""The results of the search in one list, grouped by kind as the chips over them."""
import os

from . import languages

from . import music
from .translations import HELPER

KINDS = ("movies", "shows", "episodes", "albums", "songs", "people", "stations")
TEXT = HELPER["search"]["TEXT"]
LIMIT = {"movies": 15, "shows": 10, "episodes": 8, "albums": 6, "songs": 8, "people": 6, "stations": 6}
ROWS = 48


def texts(language):
    return languages.said(TEXT, language)


def fold(text):
    return text.casefold().replace("ё", "е")


def rank(query, text):
    """Lower is better, None does not match: the whole name, its beginning, the beginning of a word, anywhere in it."""
    query, text = fold(query).strip(), fold(text)
    if not query or query not in text:
        return None
    if text == query:
        return 0
    if text.startswith(query):
        return 1
    return 2 if any(word.startswith(query) for word in text.replace("-", " ").split()) else 3


def best(query, found, names):
    """`names` gives every text of an item that may match."""
    ranked = []
    for order, item in enumerate(found):
        ranks = [score for name in names(item) if name and (score := rank(query, name)) is not None]
        if ranks:
            ranked.append((min(ranks), order, item))
    return [item for _, _, item in sorted(ranked, key=lambda entry: entry[:2])]


def people(query, films):
    """Names of the casts that match, with a portrait, the most filmed first."""
    found = {}
    for film in films:
        for person in film.get("cast", []):
            if rank(query, person["name"]) is not None:
                held = found.setdefault(person["name"], {"name": person["name"], "thumbnail": "", "films": 0})
                held["films"] += 1
                held["thumbnail"] = held["thumbnail"] or person.get("thumbnail", "")
    ordered = sorted(found.values(), key=lambda person: (rank(query, person["name"]), -person["films"], person["name"]))
    return ordered


def grouped(found, only=""):
    """(kind, first of its kind, item) of every row. `only` is the chosen chip."""
    out = []
    for kind in KINDS:
        if only and kind != only:
            continue
        limit = ROWS if only else LIMIT[kind]
        out += [(kind, number == 0, item) for number, item in enumerate(found.get(kind, [])[:limit])]
    return out[:ROWS]


def present(found):
    return [kind for kind in KINDS if found.get(kind)]


def song_of(file):
    """Artist and title from a name such as `03. Artist - Title.mp3`."""
    name = os.path.splitext(os.path.basename(file))[0]
    artist, dash, title = name.partition(" - ")
    number, dot, rest = artist.partition(". ")
    if dot and number.isdigit():
        artist = rest
    return {"title": title if dash else name, "artist": artist if dash else "", "file": file, "folder": os.path.basename(os.path.dirname(file))}


def music_files(query, root, access=music.NO_ACCESS):
    """Albums and songs whose names match in the configured music folders."""
    songs = [{**song_of(file), "thumbnail": music.embedded(file)} for file in music.own_songs(root, access)]
    folders = {os.path.dirname(song["file"]) for song in songs} - {place.rstrip("/\\") for place in music.as_roots(root)}
    albums = [{"title": os.path.basename(folder), "folder": folder} for folder in sorted(folders)]
    return (best(query, albums, lambda album: (album["title"],)),
            best(query, songs, lambda song: (song["title"], song["artist"], f"{song['artist']} {song['title']}")))


def indexed_music(query, songs):
    from . import tag_music
    albums = [{"title": title, "path": tag_music.address("tracks", albums=key, title=title),
               "folders": {os.path.dirname(song["file"]) for song in tracks},
               "thumbnail": next((song["thumbnail"] for song in tracks if song.get("thumbnail")), "")}
              for key, title, tracks in tag_music.entries(songs, "albums")]
    rows = [{"title": song.get("title", ""), "artist": ", ".join(song.get("artist", [])), "folder": song.get("album", ""),
             "file": song["file"], "thumbnail": song.get("thumbnail", "")} for song in songs]
    return (best(query, albums, lambda album: (album["title"],)),
            best(query, rows, lambda song: (song["title"], song["artist"], f"{song['artist']} {song['title']}")))
