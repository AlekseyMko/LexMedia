import os
import posixpath
from collections import defaultdict
from urllib.parse import urlencode, urlsplit, parse_qsl

from . import category_paths, music

GROUPS = ("artists", "albums", "tracks", "genres")
FILTERS = ("artists", "albums", "genres")
SONGS = "plugin://script.lexmedia/tagtracks"
# Kodi takes seconds per thousand songs for a song's album artist, so it comes from the song's album. Media servers keep pictures on
# songs rather than albums, so the song's own picture stays and the album's is only a fallback.
SONG_FIELDS = ["file", "title", "artist", "album", "albumid", "genre", "track", "disc", "duration", "year", "thumbnail", "dateadded"]
ALBUM_FIELDS = ["thumbnail", "displayartist"]
# Kodi leaves out songs without an artist only when the artist is asked too.
DATE_FIELDS = ["file", "artist", "album", "albumid", "dateadded"]
# What Kodi calls the lists of the whole library, and the field each is sorted by.
KODI_LISTS = {"artists": ("AudioLibrary.GetArtists", "artist"), "albums": ("AudioLibrary.GetAlbums", "album"), "tracks": ("AudioLibrary.GetSongs", "title")}
# What a card needs from its songs.
CARD_FIELDS = {"artists": ["artist", "artistid", "albumid", "dateadded"], "albums": ["artist", "album", "albumid", "dateadded"], "genres": ["artist", "genre", "genreid", "albumid", "dateadded"]}
# The role of the artists of a song. Its name differs: Jellyfin for Kodi 2.2.0 leaves it as "Composer".
ARTIST_ROLE = 1
# The artist of songs without an artist tag. Kodi gives this name with the artists, but not with the songs.
NO_ARTIST = "[Missing Tag]"
BLOCK = 5000
SINGLE_ROUNDS = 2
# Pictures are asked song by song for up to this part of the library, and read with the whole library for more.
SINGLE_SHARE = 0.01
# A list shows this many cards or tracks; "Load more" shows the next ones, "Back" the previous ones. Pictures are asked only for what a page shows.
PAGE = 500
TURN = "plugin://script.lexmedia/turn"


def address(group, **filters):
    base = SONGS if group == "tracks" else music.ALBUMS
    return base + "?" + urlencode({"group": group, **filters})


def options(path):
    return dict(parse_qsl(urlsplit(path).query))


def fields(options, pictures=True):
    return [field for field in SONG_FIELDS if pictures or field != "thumbnail"] + [field for group, field in (("artists", "artistid"), ("genres", "genreid")) if group in options or options.get("group") == group]


def paged(rows, page):
    """The rows of a page, its number, and whether more follow. A list that has become shorter shows its last page."""
    page = min(page, max(1, -(-len(rows) // PAGE)))
    return rows[(page - 1) * PAGE:page * PAGE], page, len(rows) > page * PAGE


def turn_address(page):
    """The step between a page and the one before it. "Load more" and "Back" share it, so Kodi finds "Load more" selected again after "Back"."""
    return f"{TURN}?before={page}"


def list_key(options):
    """One name for a list, whatever order Kodi puts its options in."""
    return urlencode(sorted(options.items()))


def opened_from(inner, outer):
    """Whether a list was opened from another one: it has all its filters and one more."""
    inner, outer = ({kind: options[kind] for kind in FILTERS if kind in options} for options in (inner, outer))
    return outer.items() < inner.items()


def library_size(call):
    """How many songs the library has, None when Kodi does not tell."""
    return call("AudioLibrary.GetSongs", {"properties": [], "limits": {"start": 0, "end": 1}}).get("limits", {}).get("total")


def song_blocks(call, properties, **asked):
    """Kodi's answers with the songs of the library, a block at a time. An answer without `limits` is a call that failed, and the last."""
    start = 0
    while True:
        answer = call("AudioLibrary.GetSongs", {"properties": properties, **asked, "limits": {"start": start, "end": start + BLOCK}})
        yield answer
        end = answer.get("limits", {}).get("end", 0)
        if end <= start or end >= answer["limits"]["total"]:
            return
        start = end


def folders_of(files):
    """The folders of these files as the library may name them: also without doubled slashes, and for an address without its options.
    Kodi cuts an address at its last slash, even one in the options."""
    folders = set()
    for file in files:
        scheme, mark, place = file.partition("://") if "://" in file else ("", "", file)
        for whole in {place, place.partition("?")[0]} if mark else (place,):
            for path in (whole, posixpath.normpath(whole) if mark else os.path.normpath(whole)):
                folders.add(scheme + mark + path[:len(path) - len(category_paths.file_name(path))])
    return folders


def covers(groups, own, others):
    """The picture of each group of songs: the first one their albums have, or else a song's own. `own` asks Kodi for the own pictures of a few
    songs at once (songid: picture), which takes longer than all the rest of a page, so only groups without any album picture need it. A group
    without a picture after its first songs takes that of any other song; `others` gives the pictures of many songs in parts."""
    found = [next((song["thumbnail"] for song in songs if song.get("thumbnail")), "") for songs in groups]
    for at in range(SINGLE_ROUNDS):
        wanted = [(number, songs[at]) for number, songs in enumerate(groups) if not found[number] and at < len(songs)]
        if not wanted:
            return found
        pictures = own([song["songid"] for _, song in wanted])
        for number, song in wanted:
            found[number] = pictures.get(song["songid"], "")
    left = {number: [song["songid"] for song in songs[SINGLE_ROUNDS:]] for number, songs in enumerate(groups) if not found[number] and songs[SINGLE_ROUNDS:]}
    if not left:
        return found
    for pictures in others(list(dict.fromkeys(songid for songids in left.values() for songid in songids))):
        for number, songids in list(left.items()):
            found[number] = next((pictures[songid] for songid in songids if pictures.get(songid)), "")
            if found[number]:
                del left[number]
        if not left:
            break
    return found


def source_relative(path, root):
    if "://" in path or "://" in root:
        base = music.slash(root)
        return path[len(base):].split("/") if path.startswith(base) else []
    try:
        return os.path.relpath(path, root).split(os.sep)
    except ValueError:
        return []


def hidden(path, roots):
    """Whether a song lies in a hidden folder below the music folders. A music folder of its own inside a hidden one shows its songs."""
    inside = [relative for relative in (source_relative(path, place) for place in roots) if relative and relative[0] != os.pardir]
    return bool(inside) and all(any(part.startswith(".") for part in relative) for relative in inside)


def hidden_rule(scope):
    """Kodi's rule for songs that `shown_songs` may leave out as hidden. It also finds those of a music folder that lies in a hidden one."""
    marks = dict.fromkeys([category_paths.separator(root) for root in scope[0]] or ["/"])
    return category_paths.group("or", [{"field": "path", "operator": "contains", "value": f"{mark}."} for mark in marks] + [{"field": "filename", "operator": "startswith", "value": "."}])


def shown_songs(songs, root, left_out=()):
    """(path, song) of library songs without the hidden folders of the music folders, and without the sources left out in Manage Libraries.
    Songs from elsewhere, such as a media server, stay. The songs of a folder stay or go together, but for a file that is hidden itself."""
    roots, stays = music.as_roots(root), {}
    for song in songs:
        path = song.get("file", "")
        if "://" not in path:
            if not os.path.isabs(path):
                continue
            path = os.path.normpath(path)
        name = category_paths.file_name(path)
        place = path if name.startswith(".") else path[:len(path) - len(name)]
        if place not in stays:
            stays[place] = category_paths.in_scope(path, (roots, left_out)) and not hidden(path, roots)
        if stays[place]:
            yield path, song


def scoped_songs(songs, root, left_out=()):
    """The songs of a music list, each once. The parts of a file with a cue sheet share its path and are songs of their own."""
    first = {}
    for path, song in shown_songs(sorted(songs, key=lambda row: (row.get("file", ""), row.get("songid", 0))), root, left_out):
        first.setdefault((path, song.get("disc"), song.get("track"), song.get("title")), song)
    return list(first.values())


def album_index(albums, linked):
    """Albums by number with their artists. Kodi leaves out albums without linked artists when asked for `artist`, so `linked` adds the
    artists to the full list and the others keep the name Kodi shows."""
    out = {album["albumid"]: {**album, "artist": [album["displayartist"]] if album.get("displayartist") else []} for album in albums}
    for album in linked:
        if album["albumid"] in out:
            out[album["albumid"]]["artist"] = album["artist"]
    return out


def with_albums(songs, albums):
    """Songs with the album artist of their album, and its picture when they have none; `albums` by number."""
    out = []
    for song in songs:
        album = albums.get(song.get("albumid"), {})
        out.append({**song, "albumartist": album.get("artist", []), "thumbnail": song.get("thumbnail") or album.get("thumbnail", "")})
    return out


def song_groups(song, group):
    if group == "songs":
        return [(song["songid"], song["title"])]
    if group == "artists":
        return list(zip(song.get("artistid", []), song.get("artist", [])))
    if group == "albums":
        return [(song.get("albumid"), song.get("album"))]
    if group == "genres":
        return list(zip(song.get("genreid", []), song.get("genre", [])))
    return []


def selected(songs, filters):
    for group in FILTERS:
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


def newest_date(songs):
    return max(song.get("dateadded", "") for song in songs)


def album_dates(songs, scope):
    """(albumid, name) of the albums with songs in scope, and the date of the newest of these songs."""
    return {(key, name): newest_date(tracks) for key, name, tracks in entries(scoped_songs(songs, *scope), "albums")}


def newest_albums(dates, count):
    """The newest albums, those of one date by name. The last one's equals in both come too: their order depends on their files."""
    rank = {album: (date, album[1].casefold()) for album, date in dates.items()}
    ranked = sorted(sorted(dates, key=lambda album: rank[album][1]), key=dates.get, reverse=True)
    return ranked[:count] + [album for album in ranked[count:] if rank[album] == rank[ranked[count - 1]]]


def sorted_tracks(songs, order, album=False):
    field, descending = music.sort_of(order)
    if album:
        return sorted(songs, key=lambda song: (song.get("disc", 0), song.get("track", 0), song.get("title", "").casefold()))
    return sorted(songs, key=lambda song: song.get("dateadded", "") if field == "date" else song.get("title", "").casefold(), reverse=descending)
